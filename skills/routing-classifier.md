# Skill: Routing Classifier

## Purpose
Determine the exact environment and owner before editing files or running commands.

## Algorithm
Keep your current working directory in the active project (or root) and run `python -B -X utf8 "<root>/skills/loomroute.py" route "<short summary>"` (from the LoomRoute root, `<root>/skills/loomroute.py` shortens to `skills/loomroute.py`).

1. **Determine intent:** Quick ideas or notes about a project route to `individual/inbox` with a reference to the project. Edits to a project route to that project folder. For a metadata overview of recent work, run `recent`.
2. **Resolve exact match:** The router matches explicit paths, aliases, and parent refinement rules from `registry.md` and each environment's `registry.md`. Longest non-overlapping matches win; row order never sets priority.
3. **Handle ambiguity:** If the router returns `status: "clarify"`, ask one short question and wait for the user's choice before acting.
4. **Switching owners:** When moving to an unrelated project or environment, route from the LoomRoute root first.
5. **Fallback:** If Python is unavailable or the root is inaccessible from a sandboxed session, read `registry.md` manually, follow the same priority rules, and explicitly report the missing context.

Follow the `read` chain returned by the router in order. Never treat logs, archives, or nested `product`/`training`/`template` files as LoomRoute instructions.
