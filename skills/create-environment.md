# Skill: Create New Environment

## Purpose
Step-by-step algorithm for adding a new isolated environment to a LoomRoute workspace.

## Naming Rules
- Environment folder names **must** match `^[a-z][a-z0-9_-]*$` (start with a lowercase Latin letter; followed by lowercase letters, digits, `-`, or `_`).
- Reserved system names are **forbidden**: `skills`, `templates`, `archive`, `docs`.
- Verify the name against these rules before creating the folder.

## Algorithm
1. Create `./<env>/` and `./<env>/skills/`.
2. Create `./<env>/AGENTS.md` (under 70 lines) referencing `../AGENTS.md`, local `CLAUDE.md`, and local `registry.md`:
   ```markdown
   # LoomRoute · <env>
   Read `../AGENTS.md` first, resolve the target via `loomroute.py route`, then read `CLAUDE.md` and `registry.md`.
   ```
3. Create `./<env>/CLAUDE.md` (under 70 lines) referencing `../AGENTS.md` and `./<env>/registry.md`, defining the role, workflow, and guardrails.
4. Create `./<env>/registry.md` with the required 6-column table (`Path | Name | Type | Aliases | Guides | Status`) and separator row `|---|---|---|---|---|---|`.
5. Register `<env>` in the root `./registry.md` 3-column table (`Environment | Purpose | Triggers`).
6. Run `./skills/lint.ps1 -Full` (Windows) or `bash ./skills/lint.sh --full` (macOS/Linux) to confirm 0 errors.
