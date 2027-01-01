# Skill: Method Karpati (Work Packets)

## Purpose
A structured workflow for executing non-trivial tasks inside any environment using a clear brief (`brief.md`) and a verifiable acceptance checklist (`checks.md`).

## When to Use
- The task requires multiple steps or touches critical logic.
- Comprehensive result validation is needed before archiving or deploying.
- The user requests a structured implementation plan.

## Template Selection
- **Complex Tasks** (new features, integrations, refactoring): `./templates/brief.template.md`
- **Minor Tasks** (tweaks, small bug fixes): `./templates/brief-lite.template.md`

## Algorithm
0. **Clarify Missing Details (Only When Needed):** If goals, constraints, target files, or acceptance criteria are ambiguous or missing, ask 1–5 targeted clarifying questions before writing files. If the task is already fully specified, state your assumptions briefly and proceed without artificial blocking questions.
1. **Brief:** Create `./<env>/<project>/brief.md` (inside the active owner folder) using `./templates/brief.template.md` or `./templates/brief-lite.template.md`, including a concise 1–3 sentence **Vision / Goal**, **Expected Result**, and **Boundaries & Prohibitions**.
2. **Checklist:** Create `./<env>/<project>/checks.md` using `./templates/checks.template.md` (`ID | Action / Command | Expected Result | Actual Result | Status (pass / fail / skipped) | Notes`).
3. **Implementation & Verification:** Implement the changes and execute every check in `checks.md`:
   - Mark `pass` when actual output matches expected output.
   - Mark `fail` when a check fails, record the cause in `Notes`, fix the issue, and re-run until `pass`.
   - Mark `skipped` **only** when a check does not apply (for example, platform-specific tests) AND the reason is explicitly written in `Notes` and accepted by the user.
4. **Deploy (If Requested) & Archive Order:**
   - Do not declare the task complete, deploy, or archive while any row in `checks.md` is empty or `fail`.
   - If the task includes deployment (`deploy vercel` / `deploy surge`), complete deployment verification **before** archiving `checks.md` (or pass the archived `checks.md` path explicitly to the deploy skill).
   - Once finished, archive `brief.md` and `checks.md` using `./skills/archive-task.md`.
