# Contributing to LoomRoute

Thank you for your interest in improving LoomRoute. Contributions of bug fixes, tests, documentation improvements, and well-scoped features are welcome.

## Core Design Principles

Before proposing changes, keep LoomRoute's core constraints in mind:

1. **Zero external dependencies:** Core scripts (`skills/loomroute.py`, `skills/loomroute_memory.py`, `skills/loomroute_lint.py`) must use the **Python 3.13+ standard library only**.
2. **No hardcoded user projects:** Routing, environments, aliases, and guides must remain data-driven via `registry.md` tables.
3. **Clean workspace root:** Do not add stray files to the repository root; allowed root files are enforced by `skills/loomroute_lint.py`.
4. **Cross-platform parity:** Keep behavior aligned between Windows (`start.ps1`, `lint.ps1`) and macOS/Linux (`start.sh`, `lint.sh`).
5. **UTF-8 without BOM:** All Markdown and source files must be saved as valid UTF-8 without a byte-order mark (BOM).
6. **Honest documentation:** Only list AI agents, flags, and behaviors that are actually implemented and verified.

## Local Development & Verification

1. Fork the repository and create a topic branch from `main`.
2. Make your changes and add or update unit tests in `skills/tests/` where applicable.
3. Run the full validator and test suite before opening a pull request:

```powershell
# Windows PowerShell
powershell.exe -NoProfile -File .\skills\lint.ps1 -Full
```

```bash
# macOS / Linux
./skills/lint.sh --full
```

All checks and tests must pass with zero errors.

## Documentation Updates

LoomRoute provides bilingual user documentation (`README.md` / `README.RU.md`, `docs/*.md` / `docs/*.RU.md`). Functional files (`AGENTS.md`, `CLAUDE.md`, `registry.md`, `skills/*`, `templates/*`) are maintained in English.

If your change alters user-facing behavior, commands, or setup steps, please update the relevant English documentation (and Russian counterpart if you are comfortable writing Russian; otherwise note it in the PR).

## Reporting Issues & Proposing Features

- Use the [Bug Report](https://github.com/boriskin35/LoomRoute/issues/new?template=bug_report.md) template for bugs and include your OS, Python version, agent/editor, and `lint -Full` output.
- Use the [Feature Request](https://github.com/boriskin35/LoomRoute/issues/new?template=feature_request.md) template for new ideas so we can align on scope before writing code.
- Use the [Accessibility Issue](https://github.com/boriskin35/LoomRoute/issues/new?template=accessibility.md) template to report accessibility barriers (see [ACCESSIBILITY.md](./ACCESSIBILITY.md)).

## Pull Request Process

- Keep pull requests focused on one clear change.
- Fill out the PR checklist completely.
- Do not commit personal configs (`skills/agents.local.json`), local handoff logs (`individual/logs/Active_Projects/loomroute-v1/`), or secrets.
