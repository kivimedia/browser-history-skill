# browser-history

> Unified, read-only CLI for querying your local browser history across **Chrome, Edge, and Firefox**. Cross-platform (Windows, macOS, Linux), multi-profile aware, privacy-respecting.

Built for humans and AI assistants (Claude Code, Cursor, etc.) that need to answer questions like:

- *"What article was I reading yesterday afternoon?"*
- *"I saw that URL during my 3pm meeting — what was it?"*
- *"Show me everything I visited on that domain last week."*

## Why

LLM assistants can read your email, your calendar, and your files. But the web pages you're actively researching — the raw context of *what you're learning* — stays invisible. This skill closes that gap by giving any assistant (or you) a clean CLI over your local history DBs.

## Install

No install beyond Python 3.8+. Clone or drop the folder anywhere:

```bash
# Option A — Claude Code skills directory
~/.claude/skills/browser-history/

# Option B — Anywhere on your system
git clone https://github.com/kivimedia/browser-history-skill.git
cd browser-history-skill
python browser_history.py --help
```

Optionally add an alias:

```bash
# bash / zsh
alias bhist='python ~/.claude/skills/browser-history/browser_history.py'
```

```powershell
# PowerShell ($PROFILE)
function bhist { python "$env:USERPROFILE\.claude\skills\browser-history\browser_history.py" @args }
```

## Quick start

```bash
# What was I researching during my 3pm call?
python browser_history.py around "2026-04-16 15:00" --mins 60

# Show every visit that mentioned "hidden forces"
python browser_history.py search "hidden forces" --days 30

# Everything I visited on that Substack today
python browser_history.py domain someauthor.substack.com

# Recent 50 across all browsers, as JSON for piping
python browser_history.py recent 50 --json | jq '.[] | .url'

# List detected browsers and profiles
python browser_history.py profiles
```

## Commands

| Command | What it does |
|---|---|
| `search <term>` | Match URLs or page titles containing the term |
| `around <time>` | Visits within `--mins` minutes of a time (default 10) |
| `recent [N]` | The most recent N visits (default 30) |
| `domain <domain>` | All visits to a domain/substring |
| `since <time>` | Everything since a given time |
| `profiles` | Enumerate detected browser profiles |

### Global flags

| Flag | Default | Description |
|---|---|---|
| `--browser {chrome,edge,firefox,all}` | `all` | Filter to one browser |
| `--limit N` | varies | Cap the result count |
| `--json` | off | Emit JSON instead of human format |
| `--days N` | — | (search/domain) restrict to last N days |
| `--mins N` | 10 | (around) window size in minutes |

## How it works

Browsers keep their history in local SQLite files. This tool copies the DB to a temp directory first (browsers hold exclusive locks while running), then opens the copy **read-only** to run queries. The originals are never touched.

| Browser | Location | Schema |
|---|---|---|
| Chrome | `<UserData>/<Profile>/History` | `urls(id, url, title, visit_count, last_visit_time)` — WebKit time (µs since 1601-01-01 UTC) |
| Edge | Same as Chrome (Edge is Chromium) | Same as Chrome |
| Firefox | `<Profile>/places.sqlite` | `moz_places` + `moz_historyvisits` — PRTime (µs since 1970-01-01 UTC) |

Output is normalized across all three so callers don't have to know which browser produced a row.

## Paths scanned

### Windows
- Chrome: `%LOCALAPPDATA%\Google\Chrome\User Data\<Profile>\History`
- Edge: `%LOCALAPPDATA%\Microsoft\Edge\User Data\<Profile>\History`
- Firefox: `%APPDATA%\Mozilla\Firefox\Profiles\<profile>\places.sqlite`

### macOS
- Chrome: `~/Library/Application Support/Google/Chrome/<Profile>/History`
- Edge: `~/Library/Application Support/Microsoft Edge/<Profile>/History`
- Firefox: `~/Library/Application Support/Firefox/Profiles/<profile>/places.sqlite`

### Linux
- Chrome: `~/.config/google-chrome/<Profile>/History`
- Edge: `~/.config/microsoft-edge/<Profile>/History`
- Firefox: `~/.mozilla/firefox/<profile>/places.sqlite`

Chrome/Edge profiles discovered automatically: `Default`, `Profile 1`, `Profile 2`, …
Firefox profiles: every subdirectory under the Profiles root containing `places.sqlite`.

## Privacy

- **Read-only.** Opens DBs via `sqlite3.connect("file:...?mode=ro", uri=True)`.
- Copies to an auto-cleaning `tempfile.TemporaryDirectory()` so the originals are never touched.
- **No network.** Everything happens locally.
- **No extra data.** Only the history schema is read — never passwords, cookies, autofill, or cache.

## The Fathom / meeting-recorder workflow

The original reason this skill exists: **map a moment in a call to the site you were on at that moment.**

Fathom, Granola, Fireflies, Otter, Gong - all of them timestamp your meetings but have no idea what was on your other monitor. This skill closes that loop.

```bash
# Call started 2026-04-17 15:00 local, you want to know what
# you were showing the prospect at roughly minute 23
python browser_history.py around "2026-04-17 15:23" --mins 2
```

Agent-friendly one-liner for scripting:

```bash
python browser_history.py around "$MEETING_TIME" --mins 3 --json \
  | jq -r '.[] | select(.url | contains("http")) | "\(.visited_at)  \(.url)"'
```

Pair it with a Fathom MCP call (`fathom_get_summary` / `fathom_list_meetings`) and you have a full "what did I show them?" pipeline with zero manual timestamp hunting.

## Using with Claude Code / Cursor / other AI assistants

Drop this folder into `~/.claude/skills/browser-history/` and the Claude skill system will surface it automatically. For other assistants, point them at `browser_history.py --help` and let them use it as a tool.

Typical invocation patterns an assistant should know:

1. **User references something they saw recently** → `search <term> --days 7`
2. **User mentions a specific time** → `around "<time>" --mins 30`
3. **User asks "what was that site?"** → `recent 100 --days 1`
4. **User wants everything from a source** → `domain example.com --days 30`

## License

MIT — see `LICENSE`.

## Contributing

Issues and PRs welcome. Especially useful additions:

- Brave browser support (Chromium-based — likely a one-line path addition)
- Opera / Vivaldi (Chromium-based)
- Safari (uses `~/Library/Safari/History.db` — different schema, would need its own adapter)
- Tor Browser (anonymized by default — skip for privacy reasons)
- Timestamp-relative phrases (`yesterday`, `2h ago`, `last Monday`)
