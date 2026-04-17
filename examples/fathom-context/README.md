# Fathom Browser Context

> "What was I showing them during that call?"

A worked example of composing `browser_history.py` with a meeting recorder like [Fathom](https://fathom.video), [Granola](https://granola.ai), [Fireflies](https://fireflies.ai), or any tool that gives you meeting start/end timestamps.

## The problem

Your meeting recorder captures *what was said*. It has no idea *what was on your other monitor* - the prospect's homepage you pulled up, the pricing doc you referenced, the GitHub repo you demoed. Two hours later, "send them the thing we looked at around minute 20" requires 15 minutes of memory archaeology.

## The pattern

Any meeting recorder gives you two things you need:

1. A **start timestamp** (and usually end, or duration)
2. Optionally, **highlight timestamps** inside the call (Fathom's "moments", Granola's bookmarks)

Compose that with `browser_history.py around` and you get a timeline of every page you visited during the call - including the ones you opened in a background tab and never brought up out loud.

## One-liner

```bash
# Call was 2026-04-17 15:00 local, ran 50 minutes
./fathom-context.sh "2026-04-17 15:00" 50
```

Output:
```
2026-04-17 15:04  https://acme.com/pricing
2026-04-17 15:12  https://github.com/kivimedia/boards
2026-04-17 15:23  https://linkedin.com/in/acme-ceo
2026-04-17 15:41  https://fathom.video/home
```

## How agents should chain this

When a Claude Code / Cursor / other agent has access to a Fathom MCP server, the full recipe is:

```
1. fathom_list_meetings(date=today)     → find the meeting
2. fathom_get_summary(meeting_id)       → get start_time, highlights[]
3. For each highlight timestamp:
     python browser_history.py around "<highlight_ts>" --mins 3 --json
4. Deduplicate by URL, drop noise (gmail/slack UI pages)
5. Return a clean timeline back to the user
```

The Fathom MCP calls are the variable part (MCP servers differ). The browser query is the primitive this repo provides.

## Script

See [`fathom-context.sh`](fathom-context.sh) for a minimal bash driver. It takes a start time and optional duration, runs a single `around` query wide enough to cover the call, and filters obvious noise.

## Extending

- **Zoom / Google Meet with cloud recording:** works identically - just use the recording's start time.
- **Loom walkthroughs:** same pattern, use the video's recording timestamp.
- **Retroactive "what did I research yesterday between 2-4pm?":** just skip the meeting recorder entirely and query `around` directly.

The skill doesn't know about meetings. It knows about time windows. Meetings are one of many possible time-window sources.
