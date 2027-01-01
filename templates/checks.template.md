# [CHECKS] Verification Checklist: [Task Title]

Fill in every row with the exact check performed, expected vs actual result, and status (`pass`, `fail`, or `skipped`).

## Verification Table

| ID | Action / Command | Expected Result | Actual Result | Status (`pass` / `fail` / `skipped`) | Notes |
|---|---|---|---|---|---|
| 1 | Compare deliverables against "Expected Result" in `brief.md` | Every deliverable matches the brief | | | |
| 2 | Search changed files for placeholder stubs (`TODO`, `FIXME`, empty bodies) | Zero unresolved stubs | | | |
| 3 | Check paths and config references | Relative to workspace root (`./`), no hardcoded personal paths | | | |
| 4 | Run linter / syntax / unit test command (`<command>`) | Exit code 0, zero failures | | | |
| 5 | Verify "Boundaries & Prohibitions" in `brief.md` | No prohibited files or sibling projects modified | | | |

## Status Rules
- **`pass`**: Check executed and verified against the expected result.
- **`fail`**: Check failed — stop archiving/deploying, record the cause in `Notes`, fix the issue, and re-run until `pass`.
- **`skipped`**: Allowed **only** when a check does not apply to the task (or platform) and the reason is explicitly documented in `Notes` and accepted by the user. An empty status or any `fail` blocks archiving and production deployment.
