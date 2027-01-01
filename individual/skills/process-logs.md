# Skill: Process Logs

## Purpose
Record daily progress, insights, blockers, and human-readable project status logs for continuity across sessions.

## Structure
```
./individual/logs/
├── Daily_Insights/     — daily logs (YYYY-MM-DD.md)
├── Active_Projects/    — project status logs (<owner-slug>.md) + loomroute-v1/ handoff store
└── _README.md          — folder overview
```

## Daily Log Format
File: `./individual/logs/Daily_Insights/<YYYY-MM-DD>.md`

```markdown
---
date: YYYY-MM-DD
updated: YYYY-MM-DD
status: growing
tags:
  type: log
  topic: [personal]
  priority: medium
---

# Daily Log — <YYYY-MM-DD>

## Completed
- [task 1] — outcome

## Insights
- Key observation or decision

## Blockers
- What slowed progress (if any)

## Next
- Planned next steps
```

## Project Log Format (Collision-Free Owner Slug)
To prevent name collisions between identically named folders across different clients or environments (for example, `work/client-a/site` vs `work/client-b/site`), derive the filename from the **full registered owner path**, replacing `/` with `__`:

File: `./individual/logs/Active_Projects/<owner-slug>.md` (example: `work__client-a__site.md`)

```markdown
---
owner: work/client-a/site
date: YYYY-MM-DD
updated: YYYY-MM-DD
status: growing
tags:
  type: log
  topic: [tech]
  priority: medium
---

# Project Log — work/client-a/site

## Current Status
- Stage: ...
- Progress: ...

## Recent Changes
- <YYYY-MM-DD> — summary

## Next Steps
- ...
```

## Rules
- Update `updated` on every edit.
- Use tags from `./individual/skills/tag-vocabulary.md`.
- Never store passwords, API keys, or private credentials in logs.
- Never delete old logs directly — archive them per `./skills/archive-task.md` if retiring a project.
