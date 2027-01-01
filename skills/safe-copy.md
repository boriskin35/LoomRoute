# Skill: SAFE_COPY — Safe File & Folder Copy and Move

## Purpose
Copy or move files and directories without data loss, silent overwrites, or accidental removal of excluded data. Direct `mv` / `Move-Item` is **forbidden** for non-trivial migrations.

Use the built-in cross-platform helper **`skills/loomroute_safecopy.py`** (Python 3.13+ stdlib only) instead of hand-written shell copy/diff snippets.

## Two Distinct Modes

| Mode | Deletes Source? | Requirements |
|---|---|---|
| **COPY** (`copy`) | **Never** | Valid non-overlapping paths, non-existent destination, full SHA-256 + empty-dir verification |
| **MOVE** (`move`) | Only after all checks pass | Everything in COPY + verified complete backup + explicit `--confirm-delete` user approval + final pre-delete stability re-check |

## Mandatory Preconditions
1. `source` exists and is not a symlink, junction, or special file.
2. `source` and `destination` are not identical and neither is nested inside the other.
3. `destination` does **not** already exist (no silent merge or overwrite).
4. No symlinks, Windows junctions, special files, or Windows reserved names (`CON`, `PRN`, `AUX`, `NUL`, `COM1`..`COM9`, `LPT1`..`LPT9`) exist inside the copied tree — if found, `loomroute_safecopy.py` stops and reports the path.
5. If `source` exceeds **10 MB**, report its size and obtain user confirmation first.
6. Complete `./skills/pre-flight-guard.md` before running **MOVE**.

## Excluded Paths Policy
By default, `loomroute_safecopy.py` skips `.git/`, `node_modules/`, and `.env` / `.env.*` (keeping `.env.example` and `.env.template`) when copying across projects and reports excluded relative paths without printing their contents.

**Critical rule:** Excluding `.git` or `.env*` from the destination copy NEVER authorizes deleting them from the source! `move` verifies that the provided `--backup` contains a complete, SHA-256-verified copy of **every** item in `source` (including excluded files) before deleting anything.

## Commands

```powershell
# Safe COPY (never deletes source)
python -B -X utf8 skills/loomroute_safecopy.py copy "<source>" "<destination>"

# Safe MOVE (requires verified full backup + explicit user approval)
python -B -X utf8 skills/loomroute_safecopy.py move "<source>" "<destination>" --backup "<verified-backup>" --confirm-delete
```

## Known Limitations
- Pre-delete re-verification narrows the window for concurrent edits, but cannot eliminate every OS-level filesystem race if another process actively writes to `source`; stop active writers or use a stable snapshot before moving live folders.
- File permission/ACL preservation is best-effort (`shutil.copystat`); if strict OS metadata or symlink preservation is required, stop and handle it with OS-native archival tools.
