# Skill: EOTOD — End Of Task, Open Doors

## Purpose
Mandatory protocol for completing any task with artifacts. Guarantees that nothing stays "only in chat" and all results are accessible in the future.

## When to Use
- Task with artifacts (files, code, documents) is completed
- User says "done", "finished", "save it"
- Before archiving a task

## Protocol (3 Steps)

### Step 1: Distribute Artifacts
Place all results into the correct zones:

| Artifact Type | Where to Save |
|---------------|---------------|
| Note / Insight | `./individual/notes/` |
| Working draft | `./individual/inbox/` |
| Finished code/tool | `./work/` or environment-specific folder |
| External document | Ask the user |

### Step 2: Write Summary Block
At the end of the task, output:

```
## What I Saved
- [filename](path) — description
- [filename2](path2) — description

## Open Doors
- Something to do later
- Dependencies or next steps
```

### Step 3: Verify
- [ ] All artifacts saved to files (not only in chat)
- [ ] File paths are correct and lead to the right zones
- [ ] Summary block is output

## Anti-patterns
- NEVER leave valuable data only in chat
- NEVER save to the workspace root (only to zones)
- NEVER skip the summary block when artifacts exist
- NEVER archive without distributing to zones first
