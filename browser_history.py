#!/usr/bin/env python3
"""
browser-history: Unified browsing-history CLI across Chrome, Edge, and Firefox.

Reads history from local SQLite databases (copies them first since browsers
keep them locked while running). Normalizes output across browsers.

Chrome/Edge schema: urls(id, url, title, visit_count, last_visit_time)
                    last_visit_time = microseconds since 1601-01-01 UTC (WebKit)
Firefox schema:     moz_places + moz_historyvisits
                    visit_date = microseconds since 1970-01-01 UTC (PRTime)

Usage:
  browser-history search <term> [--days N] [--browser chrome|edge|firefox|all] [--json]
  browser-history around "<YYYY-MM-DD HH:MM>" [--mins N] [--browser all]
  browser-history recent [N] [--browser all]
  browser-history domain <domain> [--days N]
  browser-history since "<YYYY-MM-DD HH:MM>"
  browser-history profiles
  browser-history --help

Examples:
  browser-history search "hiddenforces" --days 7
  browser-history around "2026-04-16 18:00" --mins 30
  browser-history recent 50 --browser all --json

Written to be used by Claude Code and humans alike. MIT licensed.
"""

import argparse
import json
import os
import platform
import shutil
import sqlite3
import sys
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

# Force UTF-8 output on Windows
if sys.stdout.encoding and sys.stdout.encoding.lower() != "utf-8":
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass


# ---------- Browser path detection ----------

def _windows_paths():
    local = os.environ.get("LOCALAPPDATA", "")
    roaming = os.environ.get("APPDATA", "")
    return {
        "chrome": Path(local) / "Google" / "Chrome" / "User Data",
        "edge": Path(local) / "Microsoft" / "Edge" / "User Data",
        "firefox": Path(roaming) / "Mozilla" / "Firefox" / "Profiles",
    }


def _macos_paths():
    home = Path.home()
    return {
        "chrome": home / "Library" / "Application Support" / "Google" / "Chrome",
        "edge": home / "Library" / "Application Support" / "Microsoft Edge",
        "firefox": home / "Library" / "Application Support" / "Firefox" / "Profiles",
    }


def _linux_paths():
    home = Path.home()
    return {
        "chrome": home / ".config" / "google-chrome",
        "edge": home / ".config" / "microsoft-edge",
        "firefox": home / ".mozilla" / "firefox",
    }


def get_browser_roots():
    system = platform.system().lower()
    if system == "windows":
        return _windows_paths()
    if system == "darwin":
        return _macos_paths()
    return _linux_paths()


def discover_profiles():
    """Return {browser: [(profile_name, history_file_path), ...]}"""
    roots = get_browser_roots()
    result = {"chrome": [], "edge": [], "firefox": []}

    for browser in ("chrome", "edge"):
        root = roots[browser]
        if not root.exists():
            continue
        # Default profile
        default = root / "Default" / "History"
        if default.exists():
            result[browser].append(("Default", default))
        # Other profiles (Profile 1, Profile 2, etc.)
        for entry in sorted(root.glob("Profile *")):
            hist = entry / "History"
            if hist.exists():
                result[browser].append((entry.name, hist))

    # Firefox profiles
    ffroot = roots["firefox"]
    if ffroot.exists():
        for profile in sorted(ffroot.iterdir()):
            places = profile / "places.sqlite"
            if places.exists():
                result["firefox"].append((profile.name, places))

    return result


# ---------- Time conversion ----------

def chrome_time_to_datetime(webkit_time):
    """Chrome/Edge store time as microseconds since 1601-01-01 UTC."""
    if not webkit_time:
        return None
    unix_seconds = (webkit_time / 1_000_000) - 11644473600
    return datetime.fromtimestamp(unix_seconds, tz=timezone.utc)


def firefox_time_to_datetime(prtime):
    """Firefox stores time as microseconds since 1970-01-01 UTC."""
    if not prtime:
        return None
    return datetime.fromtimestamp(prtime / 1_000_000, tz=timezone.utc)


def datetime_to_chrome_time(dt):
    unix_seconds = dt.replace(tzinfo=timezone.utc).timestamp() if dt.tzinfo is None else dt.timestamp()
    return int((unix_seconds + 11644473600) * 1_000_000)


def datetime_to_firefox_time(dt):
    unix_seconds = dt.replace(tzinfo=timezone.utc).timestamp() if dt.tzinfo is None else dt.timestamp()
    return int(unix_seconds * 1_000_000)


def parse_when(s):
    """Parse a datetime string flexibly. Interprets as LOCAL time."""
    formats = [
        "%Y-%m-%d %H:%M:%S",
        "%Y-%m-%d %H:%M",
        "%Y-%m-%d",
        "%Y/%m/%d %H:%M",
        "%Y/%m/%d",
    ]
    for fmt in formats:
        try:
            dt = datetime.strptime(s, fmt)
            # Attach local timezone
            return dt.astimezone()
        except ValueError:
            continue
    raise ValueError(f"Could not parse datetime: {s!r}. Try 'YYYY-MM-DD HH:MM'.")


# ---------- DB reading ----------

def _with_copy(db_path, fn):
    """Copy the DB to a temp location then run fn(connection)."""
    with tempfile.TemporaryDirectory() as td:
        copy = Path(td) / db_path.name
        # Chrome/Edge may have -wal and -shm sibling files; copy them too if present
        for suffix in ("", "-wal", "-shm", "-journal"):
            src = Path(str(db_path) + suffix)
            if src.exists():
                shutil.copy2(src, Path(td) / src.name)
        try:
            conn = sqlite3.connect(f"file:{copy}?mode=ro", uri=True, timeout=5)
            conn.row_factory = sqlite3.Row
            return fn(conn)
        finally:
            try:
                conn.close()
            except Exception:
                pass


def _query_chromium(db_path, where_clauses, params, limit, order_desc=True):
    """Run a query against a Chrome/Edge History DB. Returns list of dicts."""
    def run(conn):
        sql = (
            "SELECT url, title, visit_count, last_visit_time "
            "FROM urls "
        )
        if where_clauses:
            sql += "WHERE " + " AND ".join(where_clauses) + " "
        sql += f"ORDER BY last_visit_time {'DESC' if order_desc else 'ASC'} "
        if limit:
            sql += f"LIMIT {int(limit)}"
        cur = conn.execute(sql, params)
        return [
            {
                "url": r["url"],
                "title": r["title"] or "",
                "visit_count": r["visit_count"],
                "visited_at": chrome_time_to_datetime(r["last_visit_time"]),
            }
            for r in cur.fetchall()
        ]
    return _with_copy(db_path, run)


def _query_firefox(db_path, where_clauses, params, limit, order_desc=True):
    """Firefox joins moz_places with moz_historyvisits for visit times."""
    def run(conn):
        sql = (
            "SELECT p.url AS url, p.title AS title, p.visit_count AS visit_count, "
            "       p.last_visit_date AS last_visit_date "
            "FROM moz_places p "
        )
        if where_clauses:
            sql += "WHERE " + " AND ".join(where_clauses) + " "
        sql += f"ORDER BY p.last_visit_date {'DESC' if order_desc else 'ASC'} "
        if limit:
            sql += f"LIMIT {int(limit)}"
        cur = conn.execute(sql, params)
        return [
            {
                "url": r["url"],
                "title": r["title"] or "",
                "visit_count": r["visit_count"],
                "visited_at": firefox_time_to_datetime(r["last_visit_date"]),
            }
            for r in cur.fetchall()
        ]
    return _with_copy(db_path, run)


# ---------- Query builders (per-browser clauses) ----------

def build_clauses_chromium(term=None, domain=None, since=None, until=None):
    where, params = [], []
    if term:
        where.append("(url LIKE ? OR title LIKE ?)")
        like = f"%{term}%"
        params.extend([like, like])
    if domain:
        where.append("url LIKE ?")
        params.append(f"%{domain}%")
    if since:
        where.append("last_visit_time > ?")
        params.append(datetime_to_chrome_time(since))
    if until:
        where.append("last_visit_time < ?")
        params.append(datetime_to_chrome_time(until))
    return where, params


def build_clauses_firefox(term=None, domain=None, since=None, until=None):
    where, params = [], []
    if term:
        where.append("(p.url LIKE ? OR p.title LIKE ?)")
        like = f"%{term}%"
        params.extend([like, like])
    if domain:
        where.append("p.url LIKE ?")
        params.append(f"%{domain}%")
    if since:
        where.append("p.last_visit_date > ?")
        params.append(datetime_to_firefox_time(since))
    if until:
        where.append("p.last_visit_date < ?")
        params.append(datetime_to_firefox_time(until))
    return where, params


# ---------- Unified query ----------

def query(
    browsers,
    term=None,
    domain=None,
    since=None,
    until=None,
    limit=200,
    order_desc=True,
):
    """Query across browsers. Returns unified sorted list."""
    profiles = discover_profiles()
    all_rows = []

    for browser in browsers:
        for prof_name, db_path in profiles.get(browser, []):
            try:
                if browser in ("chrome", "edge"):
                    where, params = build_clauses_chromium(term, domain, since, until)
                    rows = _query_chromium(db_path, where, params, limit, order_desc)
                else:
                    where, params = build_clauses_firefox(term, domain, since, until)
                    rows = _query_firefox(db_path, where, params, limit, order_desc)
                for r in rows:
                    r["browser"] = browser
                    r["profile"] = prof_name
                all_rows.extend(rows)
            except sqlite3.Error as e:
                print(f"[warn] {browser}/{prof_name}: {e}", file=sys.stderr)

    # Sort unified
    all_rows.sort(
        key=lambda r: r["visited_at"] or datetime.min.replace(tzinfo=timezone.utc),
        reverse=order_desc,
    )
    if limit:
        all_rows = all_rows[:limit]
    return all_rows


# ---------- Output ----------

def format_rows(rows, as_json=False):
    if as_json:
        return json.dumps(
            [
                {
                    "browser": r["browser"],
                    "profile": r["profile"],
                    "visited_at": r["visited_at"].isoformat() if r["visited_at"] else None,
                    "visit_count": r["visit_count"],
                    "title": r["title"],
                    "url": r["url"],
                }
                for r in rows
            ],
            indent=2,
            ensure_ascii=False,
        )

    lines = []
    for r in rows:
        when = r["visited_at"].astimezone().strftime("%Y-%m-%d %H:%M") if r["visited_at"] else "unknown"
        title = (r["title"] or "")[:70]
        lines.append(f"{when}  [{r['browser'][:3]}]  {title}\n  {r['url']}")
    return "\n\n".join(lines) if lines else "(no matches)"


# ---------- CLI ----------

def resolve_browsers(arg):
    if arg == "all":
        return ["chrome", "edge", "firefox"]
    return [arg]


def cmd_search(args):
    since = None
    if args.days:
        since = datetime.now().astimezone() - timedelta(days=args.days)
    rows = query(
        resolve_browsers(args.browser),
        term=args.term,
        since=since,
        limit=args.limit,
    )
    print(format_rows(rows, as_json=args.json))


def cmd_around(args):
    anchor = parse_when(args.when)
    mins = args.mins or 10
    since = anchor - timedelta(minutes=mins)
    until = anchor + timedelta(minutes=mins)
    rows = query(
        resolve_browsers(args.browser),
        since=since,
        until=until,
        limit=args.limit,
        order_desc=False,
    )
    print(format_rows(rows, as_json=args.json))


def cmd_recent(args):
    rows = query(
        resolve_browsers(args.browser),
        limit=args.count,
    )
    print(format_rows(rows, as_json=args.json))


def cmd_domain(args):
    since = None
    if args.days:
        since = datetime.now().astimezone() - timedelta(days=args.days)
    rows = query(
        resolve_browsers(args.browser),
        domain=args.domain,
        since=since,
        limit=args.limit,
    )
    print(format_rows(rows, as_json=args.json))


def cmd_since(args):
    since = parse_when(args.when)
    rows = query(
        resolve_browsers(args.browser),
        since=since,
        limit=args.limit,
    )
    print(format_rows(rows, as_json=args.json))


def cmd_profiles(args):
    profiles = discover_profiles()
    for browser, plist in profiles.items():
        if not plist:
            print(f"{browser}: (not installed or no history)")
            continue
        print(f"{browser}:")
        for name, path in plist:
            print(f"  {name}  ->  {path}")


def build_parser():
    p = argparse.ArgumentParser(
        prog="browser-history",
        description="Query browsing history from Chrome, Edge, and Firefox.",
    )
    sub = p.add_subparsers(dest="command", required=True)

    # Shared args
    def add_shared(sp, default_limit=200):
        sp.add_argument("--browser", choices=["chrome", "edge", "firefox", "all"], default="all")
        sp.add_argument("--limit", type=int, default=default_limit)
        sp.add_argument("--json", action="store_true", help="Output as JSON")

    sp_search = sub.add_parser("search", help="Search URLs and titles")
    sp_search.add_argument("term")
    sp_search.add_argument("--days", type=int, help="Limit to last N days")
    add_shared(sp_search)
    sp_search.set_defaults(func=cmd_search)

    sp_around = sub.add_parser("around", help="Show visits within N minutes of a time")
    sp_around.add_argument("when", help="e.g. '2026-04-16 18:00' (local time)")
    sp_around.add_argument("--mins", type=int, default=10, help="Window in minutes (default 10)")
    add_shared(sp_around, default_limit=500)
    sp_around.set_defaults(func=cmd_around)

    sp_recent = sub.add_parser("recent", help="Show the most recent N visits")
    sp_recent.add_argument("count", nargs="?", type=int, default=30)
    add_shared(sp_recent)
    sp_recent.set_defaults(func=cmd_recent)

    sp_domain = sub.add_parser("domain", help="All visits to a domain")
    sp_domain.add_argument("domain")
    sp_domain.add_argument("--days", type=int)
    add_shared(sp_domain)
    sp_domain.set_defaults(func=cmd_domain)

    sp_since = sub.add_parser("since", help="All visits since a time")
    sp_since.add_argument("when")
    add_shared(sp_since)
    sp_since.set_defaults(func=cmd_since)

    sp_prof = sub.add_parser("profiles", help="List detected browser profiles")
    sp_prof.set_defaults(func=cmd_profiles)

    return p


def main():
    parser = build_parser()
    args = parser.parse_args()
    try:
        args.func(args)
    except ValueError as e:
        print(f"error: {e}", file=sys.stderr)
        sys.exit(2)
    except KeyboardInterrupt:
        sys.exit(130)


if __name__ == "__main__":
    main()
