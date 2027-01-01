# Skill: ARCHIVE_TASK — Archiving Completed Tasks

## Purpose
Archive `brief.md` and `checks.md` of a completed task into `./archive/` to keep the active project folder clean.

## Algorithm
1. **Verify Readiness:**
   - Every item in `checks.md` must be marked `pass`.
   - If any item is `fail` or unchecked, stop and notify the user.

2. **Define Collision-Safe Destination:**
   - Sources: `./<env>/<project>/brief.md` and `checks.md`
   - Destination: `./archive/<env>/<project>/<YYYY-MM-DD>_<task-name>/`
   - Backup: `./archive/_backups/<YYYY-MM-DD>/<env>-<project>-<task-name>/` (or an external backup path outside any published Git repository)
   - If either folder already exists, append `-2`, `-3`, etc. — never overwrite an existing archive or backup.
   - `./archive/` and `./archive/_backups/` are explicitly authorized destinations under `./skills/pre-flight-guard.md` and are gitignored by default.

3. **Two-Step Verified Transfer (`./skills/safe-copy.md` + `./skills/pre-flight-guard.md`):**
   - For each file (`brief.md`, `checks.md`):
     1. Create an independent backup copy:
        `python -B -X utf8 skills/loomroute_safecopy.py copy "<src>" "<backup>" --include-sensitive`
     2. Copy into the new archive folder and verify SHA-256 parity:
        `python -B -X utf8 skills/loomroute_safecopy.py copy "<src>" "<archive-dest>"`
   - Show the verified archive path and exact source files to the user and wait for explicit approval.
   - Only after approval, remove the verified originals using `verify-delete` (which re-verifies source, archive copy, and backup before deleting):
     `python -B -X utf8 skills/loomroute_safecopy.py verify-delete "<src>" "<archive-dest>" --backup "<backup>" --confirm-delete`
