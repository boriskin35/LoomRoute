# Skill: SAFE_COPY — Safe File & Folder Copy and Move

## Purpose
Copy or move files and directories without data loss, silent overwrites, or accidental removal of excluded data. Direct `mv` / `Move-Item` is **forbidden** for non-trivial migrations.

Use the built-in cross-platform helper **`skills/loomroute_safecopy.py`** (Python 3.13+ stdlib only) instead of hand-written shell copy/diff snippets.

## Three Distinct Modes

| Mode | Deletes Source? | Purpose & Requirements |
|---|---|---|
| **COPY** (`copy`) | **Never** | Copies into a sibling staging path, verifies SHA-256 + empty directories + source stability, then publishes to a new destination |
| **MOVE** (`move`) | Only after all checks pass | One-shot move **after** you already have a verified independent backup and explicit user approval (`--confirm-delete`) |
| **VERIFY-DELETE** (`verify-delete`) | Only after all checks pass | Two-step completion when you already ran `copy`, showed the verified copy to the user, and received explicit approval to remove `source` |

## Mandatory Preconditions
1. `source` exists and is not a symlink, junction, or special file.
2. `source`, `destination`, and `backup` (when used) are completely disjoint — none may be identical to or nested inside another.
3. For `copy` and `move`, `destination` does **not** already exist (no silent merge or overwrite).
4. Every directory in `source` (and `backup`) must be readable — unreadable subdirectories immediately abort the operation.
5. No symlinks, Windows junctions, special files, or Windows reserved names (`CON`, `PRN`, `AUX`, `NUL`, `COM1`..`COM9`, `LPT1`..`LPT9`) exist in `source` or any new `destination` path component.
6. If `source` exceeds **10 MB**, report its size and obtain user confirmation first.
7. Complete `./skills/pre-flight-guard.md` before running **MOVE** or **VERIFY-DELETE**.

## Excluded Paths & Full Backup Policy
By default, `copy` skips `.git/`, `node_modules/`, and `.env` / `.env.*` (keeping `.env.example` and `.env.template`) and refuses if `source` itself is `.git`, `node_modules`, or `.env`.

**Critical rule:** Excluding `.git` or `.env*` from the destination copy NEVER authorizes deleting them from `source`. Before deleting `source`, create a **full independent backup** (with `--include-sensitive`, outside any published Git repository or inside gitignored `./archive/_backups/<YYYY-MM-DD>/`):

```powershell
# 1. Create a full independent backup (includes .git, .env*, etc.; fails on symlinks/unreadable dirs)
python -B -X utf8 skills/loomroute_safecopy.py copy "<source>" "<independent-backup>" --include-sensitive

# 2A. Option A — Two-step workflow (copy -> review & confirm -> verify-delete)
python -B -X utf8 skills/loomroute_safecopy.py copy "<source>" "<destination>"
python -B -X utf8 skills/loomroute_safecopy.py verify-delete "<source>" "<destination>" --backup "<independent-backup>" --confirm-delete

# 2B. Option B — One-shot workflow (when user already approved deletion upfront)
python -B -X utf8 skills/loomroute_safecopy.py move "<source>" "<destination>" --backup "<independent-backup>" --confirm-delete
```

## Known Limitations
- Pre-delete re-verification re-checks **full** `source` (including excluded `.env`/`.git`), **full** `backup`, and `destination` immediately before deletion, narrowing the race window — but cannot eliminate every OS-level concurrent write race. Stop active writers or use an OS snapshot before moving live folders.
- Because `loomroute_safecopy.py` refuses symlinks/junctions during full scans, folders containing symlinks must be backed up and migrated with OS-native archival tools after manual review.
- File permission/ACL preservation is best-effort (`shutil.copystat`).
