#!/usr/bin/env bash
# fathom-context.sh - Report what you browsed during a meeting.
#
# Usage:
#   ./fathom-context.sh "<start time>" [duration_minutes]
#
# Examples:
#   ./fathom-context.sh "2026-04-17 15:00" 50
#   ./fathom-context.sh "2026-04-17 15:00"           # defaults to 60 min
#
# Output: one line per unique URL visited during the window, with first-seen
# timestamp. Obvious UI noise (gmail/slack/notion inbox chrome) is filtered.
#
# This is a thin shell wrapper around browser_history.py. It assumes the
# script sits alongside the repo - adjust SCRIPT_PATH if you installed
# browser-history somewhere else.

set -euo pipefail

if [[ $# -lt 1 || "$1" == "-h" || "$1" == "--help" ]]; then
    sed -n '2,15p' "$0"
    exit 0
fi

START="$1"
DURATION_MIN="${2:-60}"

# Resolve the browser_history.py location. Works whether the example was
# cloned as part of the repo or symlinked somewhere else.
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
HIST="${SCRIPT_DIR}/../../browser_history.py"
if [[ ! -f "$HIST" ]]; then
    # Fall back to the Claude Code skills location
    HIST="${HOME}/.claude/skills/browser-history/browser_history.py"
fi
if [[ ! -f "$HIST" ]]; then
    echo "error: could not locate browser_history.py - set HIST env var to override" >&2
    exit 1
fi

# Anchor in the middle of the window; widen --mins to cover both ends.
HALF=$(( DURATION_MIN / 2 ))
# Crude "add HALF minutes to START" in pure bash is painful; instead we
# shift the anchor to start + HALF using python.
ANCHOR=$(python - <<PY
from datetime import datetime, timedelta
formats = ["%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%d"]
s = "$START"
for f in formats:
    try:
        dt = datetime.strptime(s, f)
        break
    except ValueError:
        continue
else:
    raise SystemExit(f"bad start time: {s}")
print((dt + timedelta(minutes=$HALF)).strftime("%Y-%m-%d %H:%M"))
PY
)

ROWS_JSON=$(python "$HIST" around "$ANCHOR" --mins "$HALF" --json)

ROWS_JSON="$ROWS_JSON" python - <<'PY'
import json, os, re, sys
rows = json.loads(os.environ["ROWS_JSON"])

# Deduplicate by URL, keep earliest timestamp
seen = {}
for r in rows:
    u = r["url"]
    if u not in seen or (r["visited_at"] or "") < (seen[u]["visited_at"] or ""):
        seen[u] = r

# Filter noise: common inbox/UI-chrome URLs you didn't "show" a prospect
NOISE = re.compile(
    r"^https?://(mail\.google\.com/mail/u/\d+/#(inbox|search)|"
    r"app\.slack\.com/client|"
    r"www\.notion\.so/[^/]+$|"
    r"app\.fathom\.video/home|"
    r"www\.google\.com/search\?|"
    r"chrome://|"
    r"about:)",
    re.IGNORECASE,
)

rows_sorted = sorted(seen.values(), key=lambda r: r["visited_at"] or "")
for r in rows_sorted:
    if NOISE.search(r["url"]):
        continue
    ts = (r["visited_at"] or "").replace("T", " ")[:16]
    print(f"{ts}  {r['url']}")
PY
