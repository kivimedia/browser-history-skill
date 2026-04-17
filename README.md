# browser-history

> Your AI assistant can read your email, your calendar, your files, your GitHub. But the browser tabs you actually live in? Invisible. This fixes that.

A read-only CLI that lets any agent (Claude Code, Cursor, Copilot, or a shell script) answer the single most-asked question in modern knowledge work:

### "What was I looking at when...?"

- "What was that article I read yesterday afternoon before the strategy call?"
- "The prospect asked about pricing at minute 23. What page did I pull up?"
- "Show me every repo I skimmed last week that had something to do with embeddings."
- "I copied a quote from a Substack two hours ago. What was the URL?"

Without this skill, the answer is 10 minutes of guilty scrolling through History and Gmail. With it, the answer is one command.

## Why this matters

Meeting recorders capture what was said. Email clients capture what was sent. Calendars capture what was planned. But the raw research trail, the thing that actually shaped your thinking during a call or a decision, disappears the moment you close the tab.

Your browser knows. It just never told anyone.

This skill gives that knowledge to you and to the agents that work on your behalf. It turns "I think I saw something about this last week" into "here are the 4 pages you visited, in order, with timestamps."

## Install in 30 seconds

Requires Python 3.8 or newer. No pip install, no dependencies, no API keys.

```bash
# Option A: as a Claude Code skill (auto-discovered)
git clone https://github.com/kivimedia/browser-history-skill.git ~/.claude/skills/browser-history

# Option B: anywhere you want
git clone https://github.com/kivimedia/browser-history-skill.git
cd browser-history-skill
python browser_history.py --help
```

Optional shell alias:

```bash
# bash / zsh
alias bhist='python ~/.claude/skills/browser-history/browser_history.py'
```

```powershell
# PowerShell ($PROFILE)
function bhist { python "$env:USERPROFILE\.claude\skills\browser-history\browser_history.py" @args }
```

That's it. Works on Windows, macOS, and Linux. Finds every Chrome, Edge, and Firefox profile on the machine automatically.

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
| `domain <domain>` | All visits to a domain or URL substring |
| `since <time>` | Everything since a given time |
| `profiles` | Enumerate detected browser profiles |

### Global flags

| Flag | Default | Description |
|---|---|---|
| `--browser {chrome,edge,firefox,all}` | `all` | Filter to one browser |
| `--limit N` | varies | Cap the result count |
| `--json` | off | Emit JSON instead of human format |
| `--days N` | - | (search/domain) restrict to last N days |
| `--mins N` | 10 | (around) window size in minutes |

## Safety and privacy (the serious bit)

This skill is built to be boring. Boring is what you want when an agent gets access to your browser history.

**Your data never leaves your machine.**

- Zero network calls. No analytics, no telemetry, no phone-home. You can disconnect from the internet and it still works.
- Nothing is uploaded, logged externally, or cached off-disk.
- Nothing is written to your browser or its profile. Ever.

**Your browser data is never modified.**

- The skill copies each history database to a temp folder, then opens the copy in read-only mode using a SQLite URI with `mode=ro`.
- The temp copy auto-deletes when the command finishes.
- Even if the browser is open with an exclusive lock, the original file is not touched.

**Only history is read. Nothing else.**

- Schema access is limited to `urls` / `moz_places` (the tables that hold URL, title, and visit time).
- Passwords, cookies, autofill, form data, cache, extensions, downloads, and saved pages are never read.

**Injection-safe by construction.**

- All SQL uses parameterized queries with `?` placeholders. User input is never concatenated into a query string.
- Dates are parsed with a fixed list of `strptime` formats and rejected otherwise.
- The `--browser` flag is constrained to an allow-list (`chrome`, `edge`, `firefox`, `all`).
- Numeric flags are cast to `int` before use.
- No shell invocation, no dynamic code evaluation, no subprocess spawning. Anywhere.

If an agent feeds the skill a string like `'; DROP TABLE urls; --`, that string becomes a harmless `LIKE` pattern against a read-only copy of the DB. Worst case: no results.

**Open source. Read the code in one sitting.**

The entire tool is a single ~480-line Python file (`browser_history.py`). No hidden dependencies. No transitive supply-chain surprises. You can audit it in 10 minutes.

## How it works

Browsers store their history in local SQLite files. This tool copies each DB to a temp directory (browsers hold exclusive locks while running), then opens the copy read-only to run the query. Originals are never touched.

| Browser | Location | Schema |
|---|---|---|
| Chrome | `<UserData>/<Profile>/History` | `urls(id, url, title, visit_count, last_visit_time)` using WebKit time (µs since 1601-01-01 UTC) |
| Edge | Same as Chrome (Edge is Chromium) | Same as Chrome |
| Firefox | `<Profile>/places.sqlite` | `moz_places` + `moz_historyvisits` using PRTime (µs since 1970-01-01 UTC) |

Output is normalized across all three so callers never have to care which browser produced a row.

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

Chrome and Edge profiles are discovered automatically (`Default`, `Profile 1`, `Profile 2`, etc.).
Firefox profiles: every subdirectory under the Profiles root that contains a `places.sqlite`.

## The killer use case: meeting recorders

The original reason this skill exists. Map a moment in a call to the page you were on at that moment.

Fathom, Granola, Fireflies, Otter, Gong, Zoom cloud recordings, Loom walkthroughs. They all timestamp what was said, and none of them know what was on your other monitor. This skill closes that loop.

```bash
# The prospect asked about pricing at minute 23 of a call that
# started at 15:00. Find what you pulled up.
python browser_history.py around "2026-04-17 15:23" --mins 2
```

A scripted version lives under [`examples/fathom-context/`](examples/fathom-context/). Point any Fathom MCP server at it and you get a "what did I show them?" report with zero manual timestamp hunting.

## Using with Claude Code, Cursor, or any agent

Drop the folder into `~/.claude/skills/browser-history/` and the Claude skill system surfaces it automatically. For other assistants, point them at `browser_history.py --help` and they can use it as a tool.

Recipes an agent should know:

1. **User references something they saw recently:** `search <term> --days 7`
2. **User mentions a specific time:** `around "<time>" --mins 30`
3. **User asks "what was that site?":** `recent 100`
4. **User wants everything from a source:** `domain example.com --days 30`

## License

MIT. See `LICENSE`.

## Contributing

Issues and PRs welcome. High-value additions:

- Brave support (Chromium-based, likely a one-line path addition)
- Opera, Vivaldi, Arc (Chromium-based)
- Safari (uses `~/Library/Safari/History.db`, different schema, needs its own adapter)
- Relative-time parsing (`yesterday`, `2h ago`, `last Monday`)
- A Fathom MCP wrapper that chains the timestamp lookup automatically

## If this saved you time

If this skill saved you even one "wait, what was that site?" moment, a star on GitHub goes a long way. It tells us to keep building this kind of thing, and it helps other people who need the same fix find it.

[Star on GitHub](https://github.com/kivimedia/browser-history-skill)

Thank you.
