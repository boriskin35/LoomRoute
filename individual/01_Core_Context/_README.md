# Core Context Rules

## Purpose
This folder (`./individual/01_Core_Context/`) stores starter templates (`*.example.md`) and your personal local context files (`*.md`).

## Privacy by Default
- Only `_README.md` and `*.example.md` templates are tracked in Git.
- Copy any `*.example.md` file to the matching `*.md` name (for example, `communication-preferences.example.md` -> `communication-preferences.md`) to personalize it.
- All non-template files and nested subdirectories in this folder (including `.md`, `.txt`, and nested folders) are ignored by `.gitignore` so personal details are not accidentally committed. Still review `git status --short` before pushing.

## Usage (Aligned with Root `AGENTS.md`)
- `communication-preferences.md` (when created) is automatically included by `loomroute.py` when present.
- Read `user-profile.md`, `active-projects.md`, and `tech-stack.md` **only when relevant** to the current task — do not load all personal files blindly into unrelated tasks.

## File Descriptions
- `user-profile.md` (from `user-profile.example.md`) — Professional role, goals, and working style
- `active-projects.md` (from `active-projects.example.md`) — Overview of current priorities
- `communication-preferences.md` (from `communication-preferences.example.md`) — Language, detail level, and tone
- `tech-stack.md` (from `tech-stack.example.md`) — Preferred tools and environments
