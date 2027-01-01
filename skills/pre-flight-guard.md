# Skill: Pre-flight Guard — Checklist Before Destructive Operations

## Purpose
Verify safety preconditions before any destructive or irreversible operation (deleting, moving, archiving originals, deploying, clearing folders, or hard Git resets).

## Operations Requiring Pre-flight
| Operation Type | Requires Pre-flight |
|---|---|
| Read-only inspection, search, `SAFE_COPY` `copy` into a new folder | No |
| Delete, `SAFE_COPY` `move`, archive removal | Yes |
| Deploy (`surge`, `vercel --prod`) or external publish | Yes |
| Git destructive commands (`git reset --hard`, `git clean`, `git push --force`) | Yes |
| Third-party build/install scripts | Yes |

## Mandatory Checklist
- [ ] **Verified Backup Exists:** Create a complete independent backup outside any published Git repository (or inside gitignored `./archive/_backups/<YYYY-MM-DD>/` with appropriate local OS permissions) using `python -B -X utf8 skills/loomroute_safecopy.py copy "<src>" "<backup>" --include-sensitive` (or an OS-native archive if the folder contains symlinks, which `loomroute_safecopy.py` refuses). Verify you can read/restore from the backup before deleting anything. **Git alone is NOT a sufficient backup** because untracked, ignored (`.env`, local notes), and uncommitted files are not protected by Git. Remember that `.gitignore` alone does not untrack already-committed files or protect against manual `git add -f`.
- [ ] **Exact Paths Verified:** Confirm `source` and `destination` exist (or do not collide) and contain no symlinks, junctions, or Windows reserved names.
- [ ] **Scope & Authorized Destinations:** Confirm the operation stays within the active owner's scope. The only explicitly authorized global destinations outside the active project folder are `./archive/_backups/` (for pre-flight backups) and `./archive/` (for completed work packets under `./skills/archive-task.md`) — never write into sibling projects. System handoff checkpoints (`skills/loomroute.py checkpoint`) are written strictly to the gitignored store `individual/logs/Active_Projects/loomroute-v1/` for the active owner; writing human-readable personal notes or logs in `individual/` requires an explicit `route` transition and user agreement on the summary content.
- [ ] **Secrets & Exclusions Checked:** Never log secret file contents. Confirm excluded files (`.git/`, `.env*`) are preserved in the verified backup before any `move` deletes the source.
- [ ] **Explicit User Approval:** Show the exact files/folders to be modified or deleted and wait for direct confirmation from the user.

## Failure Protocol
If any checklist item is not satisfied or the backup cannot be verified complete, stop immediately, report which check failed, and do not delete or overwrite any files.
