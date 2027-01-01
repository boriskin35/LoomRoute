# Skill: Note Capture

## Purpose
Quickly capture an incoming thought, idea, meeting note, or external link in a structured format.

> **Scope note:** Running `note ...` from the LoomRoute root or inside `individual/` routes directly to `./individual/inbox/`. When invoked from another environment (such as `work/`), the router preserves scope boundaries and returns `clarify` with the project reference — confirm switching to `individual/inbox` (and wait for write approval under read-only mode) before saving.

## Algorithm

### 1. Receive Input
Accept raw text, voice transcript, web link, file, or code snippet. Never store API keys, passwords, or private credentials in notes.

### 2. Identify the Note Type & Topic
Pick `tags.type` and `tags.topic` from `./individual/skills/tag-vocabulary.md` (`idea`, `note`, `task`, `meeting`, `reference`, `reflection`, `log`).

### 3. Create the Note File
File path format: `./individual/inbox/<YYYY-MM-DD>_<topic-slug>.md`
If that file already exists, append `-2`, `-3`, etc. before `.md` — never overwrite an existing note.

YAML frontmatter (aligned with `./individual/skills/tag-vocabulary.md`):
```yaml
---
date: <YYYY-MM-DD>
status: seedling
tags:
  type: idea
  topic: [personal]
  priority: medium
---
```

### 4. Populate Content
- Brief summary (1–3 sentences).
- Raw source material (verbatim, with secrets removed).
- Initial connections or next steps.

### 5. Promote & Connect
When ready, promote mature notes from `./individual/inbox/` to `./individual/notes/`, updating `status` (`seedling` -> `growing` -> `evergreen`) and adding 1–3 relevant `[[wiki-style links]]`.
