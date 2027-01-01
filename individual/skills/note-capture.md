# Skill: Note Capture

## Purpose
Quickly capture an incoming thought, idea, meeting note, or external link in a structured format.

> **Scope note:** Running `note ...` from the LoomRoute root or inside `individual/` routes directly to `./individual/inbox/`. When invoked from another environment (such as `work/`), the router preserves scope boundaries and returns `clarify` with the project reference — confirm switching to `individual/inbox` (and wait for write approval under read-only mode) before saving.

## Algorithm

### 1. Receive Input
Accept raw text, voice transcript, web link, file, or code snippet.

### 2. Identify the Note Type
- Thought / Idea
- Meeting note
- Reference / Inspiration (link, quote)
- Task / Next action
- Reflection / Log

### 3. Create the Note File
File path format: `./individual/inbox/<YYYY-MM-DD>_<topic-slug>.md`
If that file already exists, append `-2`, `-3`, etc. before `.md` — never overwrite an existing note.

YAML frontmatter:
```yaml
---
date: <YYYY-MM-DD>
tags: []
status: seedling
type: <type from step 2>
---
```

### 4. Populate Content
- Brief summary (1-3 sentences).
- Raw source material (verbatim).
- Any initial connections or next steps.

### 5. Establish Cross-References
Use `[[wiki-style links]]` to connect to relevant notes in the `./individual/notes/` directory.
