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
   - If that destination folder already exists, append `-2`, `-3`, etc. — never overwrite an existing archive.
   - `./archive/` is an explicitly authorized destination under `./skills/pre-flight-guard.md` and is gitignored by default.

3. **Copy, Verify, and Remove Originals (`./skills/safe-copy.md` + `./skills/pre-flight-guard.md`):**
   - Create a verified backup copy in `./archive/_backups/<YYYY-MM-DD>/` (or an external backup path) before removing originals.
   - Run `python -B -X utf8 skills/loomroute_safecopy.py copy` for each file into the new archive folder and verify SHA-256 parity.
   - Show the verified archive path and exact source files to the user, and obtain explicit confirmation before running `move --confirm-delete` or removing the originals from `./<env>/<project>/`.
