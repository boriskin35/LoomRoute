# Skill: Anti-patterns — Global Prohibitions

## Purpose
Explicit list of actions that are **forbidden** across all environments. These are non-negotiable safety rules.

## Root Directory Anti-patterns
- **NEVER** create files directly in the workspace root (only `CLAUDE.md`, `README.md`, `registry.md` are allowed).
- **NEVER** write files with Windows reserved names (`nul`, `CON`, `PRN`, `AUX`, `COM1`–`COM9`, `LPT1`–`LPT9`).
- **NEVER** leave temporary files (`*.tmp`, `*.bak`, `*.log`) in root.

## Environment Anti-patterns
- **NEVER** create files in one environment from another environment's context (route first, then act).
- **NEVER** hardcode paths to other environments (use `./<env>/` relative paths).
- **NEVER** deploy without user confirmation (use `./skills/pre-flight-guard.md`).

## File Safety Anti-patterns
- **NEVER** use `mv` directly (use `./skills/safe-copy.md` protocol: copy → verify → remove).
- **NEVER** delete files without running `./skills/pre-flight-guard.md` first.
- **NEVER** overwrite files without checking if they exist and creating a backup.

## Knowledge Anti-patterns
- **NEVER** create files without YAML frontmatter (in knowledge-heavy environments).
- **NEVER** leave value only in chat — always distribute artifacts to correct zones (EOTOD).

## Communication Anti-patterns
- **NEVER** assume the user's intent — ask for clarification when ambiguous.
- **NEVER** output structured compliance blocks unless triggered by the routing protocol or explicitly requested by the skill.
- **NEVER** bypass the routing classifier (`./skills/routing-classifier.md`) — always route before acting.

## Git Anti-patterns
- **NEVER** commit secrets, API keys, or `.env` files.
- **NEVER** force push (`git push --force`) without user approval.
- **NEVER** skip hooks or bypass pre-commit checks.

## Reference
Add this to any environment's CLAUDE.md as:
```
## Anti-patterns
Follow `./skills/anti-patterns.md` globally.
```
