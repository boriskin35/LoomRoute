# Skill: Tag Vocabulary

## Purpose
Consistent YAML frontmatter schema and controlled tag vocabulary for notes and logs inside `./individual/`.

## Required Frontmatter Schema (for `./individual/notes/`)

```yaml
---
date: YYYY-MM-DD
status: seedling | growing | evergreen
tags:
  type: note
  topic: [tech]
  priority: medium
---
```

- `tags.type`: single value from the **type** vocabulary below (required).
- `tags.topic`: YAML list of 1 or more values from the **topic** vocabulary below (required).
- `tags.priority`: single value from the **priority** vocabulary below (optional, defaults to `medium`).

## Vocabulary Axes

### `type` (Note Type)
| Tag | When to Use |
|---|---|
| `idea` | Idea, thought, rough concept |
| `note` | Processed note, summary, distilled knowledge |
| `task` | Actionable task or next step |
| `meeting` | Meeting notes or transcript summary |
| `reference` | External link, quote, or template reference |
| `reflection` | Personal reflection or journal entry |
| `log` | Daily or project process log |

### `topic` (Topic List)
| Tag | When to Use |
|---|---|
| `clients` | Client projects |
| `creative` | Creative work and content |
| `tech` | Technology, code, tools |
| `business` | Business, strategy, finances |
| `health` | Health, fitness, nutrition |
| `learning` | Learning, books, courses |
| `personal` | Personal, family, relationships |

### `priority` (Optional)
`urgent`, `high`, `medium` (default), `low`.

## Promoting From `inbox/` to `notes/`
When moving a raw captured file from `./individual/inbox/` to `./individual/notes/`:
1. Ensure `tags.type` and `tags.topic` strictly match this vocabulary.
2. Advance `status` from `seedling` to `growing` or `evergreen` as the note matures.
3. Add 1–3 relevant `[[wiki-style links]]` to related notes where useful.
