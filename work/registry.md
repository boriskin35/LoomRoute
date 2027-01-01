# WORK Projects Registry

Register each project folder inside `work/` directly below the table separator row. Paths are relative to `work/`. Aliases are comma-separated. Guides are relative to the entry path (use `-` when none — only list a guide file after creating it).

| Path | Name | Type | Aliases | Guides | Status |
|---|---|---|---|---|---|

<!--
Example row (create `work/my-app/` first, then paste this line directly under the separator row above — with NO blank line between them):
| my-app | My App | project | myapp, dashboard | - | active |
-->

Valid types: `project`, `client`, `tool`, `section`, `file`, `product`, `training`, `template`.
Entries typed `product`, `training`, or `template` keep their own internal instructions isolated (`Guides` must be `-`).
Note: `work/registry.md` is tracked in Git — for confidential client names or private local entries, create a gitignored `work/registry.local.md` (same 6-column header) and review `git status --short` before pushing.
