# Skill: Agent Code Review

## Purpose
Inspect code for errors, security vulnerabilities, and adherence to workspace standards.

## Default Mode: Read-Only Audit
Under root `AGENTS.md`, `review` is a **read-only inspection** by default:
- Do **not** modify project files or save a `checkpoint` during a review-only request.
- Produce a clear report grouped by severity (critical, important, minor) with exact file paths, line numbers, and concrete recommended fixes.

## Checklist
- [ ] Syntax and automated checks (`lint`, tests, compiler/typecheck where applicable).
- [ ] Security: no hardcoded secrets/API keys, unsafe path handling, or injection vectors.
- [ ] Poka-yoke: clear error messages, validated inputs, and accurate parameter docs.
- [ ] Paths: relative to workspace root (e.g., `./`), avoiding hardcoded personal absolute paths.
- [ ] Cleanliness: no unused imports, dead code, or accidental debug leftovers.
- [ ] Error handling: expected I/O, encoding, and data errors handled cleanly without raw tracebacks.

## Fix Loop (Only When Explicitly Requested)
Enter the edit-and-recheck loop **only** when the user explicitly asks to apply fixes:
1. Apply the agreed fixes inside the authorized owner folder.
2. Re-run the checklist and automated tests (up to 3 iterations).
3. Report what was fixed, what was verified, and any remaining items.
