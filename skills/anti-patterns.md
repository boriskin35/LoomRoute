# Skill: Anti-patterns — Global Prohibitions

## Purpose
Explicit safety boundaries that apply across all LoomRoute environments.

## Root Directory Anti-patterns
- **NEVER** create working files directly in the workspace root (only system files such as `AGENTS.md`, `CLAUDE.md`, `README.md`, `README.RU.md`, `registry.md`, `CHANGELOG.md`, `LICENSE`, `.gitignore`, `.gitattributes` belong in root).
- **NEVER** create files with Windows reserved names (`nul`, `CON`, `PRN`, `AUX`, `COM1`–`COM9`, `LPT1`–`LPT9`).
- **NEVER** leave temporary files (`*.tmp`, `*.bak`, `*.log`) in the root.

## Environment Isolation
- **NEVER** edit files in another environment without routing first via `./skills/loomroute.py route`.
- **NEVER** hardcode absolute machine paths (`C:\...`, `D:\...`, `/Users/...`) in shared rules or skills — use relative `./<env>/...` paths.
- **NEVER** publish or deploy without explicit user confirmation (check `./skills/pre-flight-guard.md`).

## File Safety
- **NEVER** move important files blindly with raw `mv` — follow `./skills/safe-copy.md` (copy -> verify checksum -> remove).
- **NEVER** delete files without checking `./skills/pre-flight-guard.md` and receiving user approval.
- **NEVER** overwrite critical files without a backup or clean Git state.

## Knowledge & Communication
- **NEVER** create permanent notes in `./individual/notes/` without YAML frontmatter (date, status, tags).
- **NEVER** leave durable deliverables only in chat — save them to their target zones per `./skills/eotod.md`.
- **NEVER** guess intent on an ambiguous request — ask one brief clarifying question.
- **NEVER** print raw internal XML tags (`<reasoning>`, `<compliance>`, `<skills_loaded>`) in user replies.

## Git & Secrets
- **NEVER** commit secrets, API keys, `.env` files, or `skills/agents.local.json`.
- **NEVER** store passwords, tokens, or private transcripts in handoff checkpoints (`./skills/memory.md`).
- **NEVER** run `git push --force` without explicit approval or bypass pre-commit checks.
