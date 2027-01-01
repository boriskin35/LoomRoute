# Security Policy

## Supported Versions

Security fixes are provided for the latest release line:

| Version | Supported |
|---|---|
| `2.0.x` | Yes |
| `< 2.0.0` | No |

## Reporting a Vulnerability

Please **do not** open a public GitHub issue for suspected security vulnerabilities.

Instead, report them privately using GitHub's built-in **Private Vulnerability Reporting** feature:

- Go to the repository **Security** tab -> **Advisories** -> **Report a vulnerability**:
  https://github.com/boriskin35/LoomRoute/security/advisories/new

Please include:
- A clear description of the issue and the affected file or command
- Minimal steps to reproduce (without real credentials or private user data)
- The impact and, if possible, a suggested fix

You can expect an initial acknowledgment within 7 days.

## Security Scope & Known Limitations

LoomRoute is a **local workspace routing and context-separation framework**, not an operating-system sandbox.

### In Scope
- Path traversal, symlink/junction escapes, or arbitrary file read/write inside `skills/loomroute.py`, `skills/loomroute_memory.py`, or `skills/loomroute_lint.py`
- Command injection or unsafe argument handling in `skills/start.ps1`, `skills/start.sh`, or `skills/loomroute.py`
- Integrity bypasses, silent corruption, or optimistic-locking regressions in handoff checkpoints (`checkpoint` / `resume`)
- Regressions in built-in secret filename/pattern blocking within `skills/loomroute_memory.py`

### Out of Scope (By Design)
- **OS-level filesystem isolation:** LoomRoute does not restrict operating-system permissions. An AI agent launched from the workspace root can still access sibling folders if it ignores `AGENTS.md` instructions or is explicitly directed there by the user.
- **Multi-tenant confidentiality on shared accounts:** On shared machines where multiple OS accounts have read access to the workspace root, inherited Windows NTFS permissions allow those accounts to read local handoff logs. Use separate OS accounts, separate workspaces, or containers for strict client isolation.
- **100% secret detection guarantee:** Built-in secret filtering in `loomroute_memory.py` is best-effort and cannot recognize every arbitrary secret format. Never store passwords, API keys, or private credentials in handoff summaries or `MEMORY.md`.
