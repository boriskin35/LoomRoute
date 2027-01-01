# Skill: EOTOD — End Of Task, Open Doors

## Purpose
Protocol for wrapping up a task that produced authorized artifacts so nothing valuable stays only in chat.

## When to Use
- An authorized task with files, code, or documents is complete
- User asks to wrap up or save results (`eotod`)
- Before archiving a completed task

> **Read-only guard:** Under root `AGENTS.md`, EOTOD only writes files when the user authorized edits. On read-only inspection or audit tasks, output the summary block in chat without writing files.

## Protocol (3 Steps)

### Step 1: Distribute Artifacts Within Scope
Keep task artifacts inside the active owner folder first:

| Artifact Type | Target Location & Scope Rule |
|---|---|
| Finished code / docs for active project | Inside `./<active-owner>/` |
| Handoff summary between agents | `checkpoint <active-owner>` (see `./skills/memory.md`) |
| Personal note / reusable insight | Re-route from root to `individual/notes` or `individual/inbox` (with user confirmation if switching environments) |
| External document | Ask the user for the exact target path |

### Step 2: Output Summary Block
```markdown
## What Was Saved
- [filename](relative/path) — short description

## Open Doors
- Remaining follow-ups, risks, or next steps
```

### Step 3: Verify
- [ ] All authorized artifacts saved inside the correct owner scope (never in the workspace root)
- [ ] Cross-environment notes routed explicitly rather than written silently from another environment
- [ ] Summary block output to the user
