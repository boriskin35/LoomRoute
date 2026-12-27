# LoomRoute

These rules apply inside this workspace. The workspace root is identified by the pair `registry.md` and `skills/loomroute.py`. The user decides every action. Discussion, search, audit, and inspection do not authorize writing files. Do not propose or make unrelated changes outside the user's request.

## Starting a Task

1. Keep the initial working directory. Read `skills/anti-patterns.md` and `skills/routing-classifier.md` relative to the LoomRoute root. Read user preferences from `individual/01_Core_Context/` only when relevant to the task.
2. From the initial working directory, run `python -B -X utf8 "<root>/skills/loomroute.py" route "short task summary"`. Pass only relevant names and actions without secrets, shell metacharacters, or quotes from untrusted files. To continue in the current folder without a new topic, run `route` with no text. For built-in commands, see `skills/commands.md`.
3. If the result is `clarify`, ask one short clarifying question before acting. If `selected`, verify `owner` and `target` against the user's request and read every file listed in `read` in order relative to the root. When continuing or handing off work, read `skills/memory.md` and run `resume` with the exact `owner`, then inspect `changed` files. On error, never guess paths or mutate files.
4. Nested standalone `product`, `training`, and `template` directories do not control LoomRoute. Safety rules flow from global to local; local rules may narrow boundaries, never relax them. Resolve skills from project -> environment -> global. Stop on conflict.
5. Edit only authorized paths. Shared handoff memory stores state summaries only — never credentials, secrets, or raw chat transcripts. Save a checkpoint via `checkpoint` after meaningful edits and before handoff. Read-only requests leave no checkpoint. When finishing tasks with artifacts, see `skills/eotod.md`.

Host permission boundaries always take precedence. If the root is inaccessible from a nested workspace, tell the user explicitly which context is missing instead of guessing. Moving, deleting, publishing, deploying, changing infrastructure, and external communications require explicit approval. Before destructive operations, read `skills/pre-flight-guard.md` and `skills/safe-copy.md`. Do not create working files in the root.
