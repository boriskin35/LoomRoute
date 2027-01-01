# Method Karpati (Work Packets Workflow)

This document explains the **Method Karpati** (Work Packets) workflow used across LoomRoute environments (such as `work/` or custom project environments).

---

## 1. Concept: Brief and Checks

The **Method Karpati** workflow keeps AI agents and developers systematic, minimizing blind guessing and unverified changes.

Each non-trivial task uses two structured files inside the active project folder (`./<env>/<project>/`):
1. **`brief.md` (The Blueprint):** Documents the vision/goal, requirements, expected result, and boundaries/prohibitions before editing code.
2. **`checks.md` (The Verification Table):** A structured table from `./templates/checks.template.md` with columns:
   `ID | Action / Command | Expected Result | Actual Result | Status (pass / fail / skipped) | Notes`.

---

## 2. Step-by-Step Workflow

```
[Start Task]
      │
      ▼
1. Clarify (if needed) ──► 2. Create brief.md & checks.md
                                      │
                                      ▼
3. Implement ──► 4. Run Checks (pass / fail / skipped)
                       │
                       ├─► fail: Fix issue & repeat step 4
                       │
                       └─► all pass (or approved skipped):
                           5. Deploy (if requested) ──► 6. Archive task
```

### Step 0: Clarify Missing Details
If goals, constraints, or acceptance criteria are missing or ambiguous, the agent asks 1–5 targeted questions before modifying files. If the task is already fully specified, the agent proceeds directly without artificial blocking questions.

### Step 1: Writing the Brief
The agent creates `./<env>/<project>/brief.md` from:
- `./templates/brief.template.md` (complex features, integrations, refactoring).
- `./templates/brief-lite.template.md` (smaller tweaks and bug fixes).

Both templates define **Expected Result** and **Boundaries & Prohibitions** so `checks.md` can verify them directly.

### Step 2: Creating the Verification Table
The agent creates `./<env>/<project>/checks.md` from `./templates/checks.template.md`, specifying concrete commands or assertions, expected results, actual results, status, and separate notes.

### Step 3: Execution and Verification
After implementing the changes, the agent runs every check in `checks.md`:
- **`pass`**: Check executed and matched the expected result.
- **`fail`**: Check failed — record the cause in `Notes`, fix the problem, and re-run until `pass`.
- **`skipped`**: Allowed **only** when a check genuinely does not apply (such as a platform-specific check) and the reason is written in `Notes` and accepted by the user.

### Step 4: Deploy (Optional) and Archiving
Neither deployment nor archiving is allowed while any item in `checks.md` is empty or `fail`:
- **If deploying (`deploy vercel` / `deploy surge`):** Run deployment verification **before** archiving `checks.md` (so `checks.md` is still in the project folder), or point the deploy skill to the archived `checks.md` path.
- **Archiving:** Once finished, run the `archive` workflow (`./skills/archive-task.md`) to safely back up, copy, verify, and (after your confirmation) move `brief.md` and `checks.md` into `./archive/`.
