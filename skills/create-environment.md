# Skill: Create New Environment

## Purpose
Step-by-step algorithm for adding a new isolated environment to a LoomRoute workspace.

## Algorithm
1. Create the environment folder: `./<environment-name>/` (lowercase letters, digits, `-`, or `_`).
2. Create `./<environment-name>/AGENTS.md` pointing to `../AGENTS.md`, local `CLAUDE.md`, and local `registry.md`.
3. Create `./<environment-name>/CLAUDE.md` (under 70 lines) referencing `../AGENTS.md` and `./<environment-name>/registry.md`, defining the agent role, workflow pattern, ACI rules, and guardrails.
4. Create `./<environment-name>/skills/` for local environment skills.
5. Create `./<environment-name>/registry.md` with the standard 6-column table (`Path | Name | Type | Aliases | Guides | Status`).
6. Register the new environment in the root `./registry.md` 3-column table (`Environment | Purpose | Triggers`).
7. Run `./skills/lint.ps1` (Windows) or `./skills/lint.sh` (macOS/Linux) to verify that routing and structure checks pass with 0 errors.
