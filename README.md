# LoomRoute: Universal Agentic Context Scaffold v2.0.0

A lightweight, isolated context-routing and cross-agent handoff framework for AI coding agents — both **terminal CLIs** (**Claude Code**, **Codex**, **OpenCode**, **Antigravity CLI**, **Hermes**, **FreeBuff**, or any custom CLI you add) and **GUI editors** (**Cursor**, **Windsurf**, **Antigravity App**, **VS Code**).

LoomRoute starts clean with two default environments (`work` and `individual`) and lets you add any environments you need. It keeps agent context focused, prevents cross-project leaks, and allows switching between different AI agents without losing state.

---

## Bilingual Repository / Двуязычный репозиторий

Documentation files (`README*.md`, `docs/*.md`) are provided in English and Russian. You can remove the language you do not need:
- **English only:** delete `README.RU.md`, `docs/USAGE.RU.md`, `docs/ARCHITECTURE.RU.md`, and `docs/METHOD_KARPATI.RU.md`.
- **Russian only:** delete `README.md`, `docs/USAGE.md`, `docs/ARCHITECTURE.md`, and `docs/METHOD_KARPATI.md`, then rename `*.RU.md` to `*.md`.

> **Important:** Functional files (`AGENTS.md`, `CLAUDE.md`, `registry.md`, `skills/*`, `templates/*`) are in English only. Keep them intact.

---

## What's New in v2.0.0

- **Unified `AGENTS.md` Standard:** Root and per-environment `AGENTS.md` files work across modern CLI tools and editors (with `CLAUDE.md` for Claude Code and `.cursor/rules/loomroute.mdc` for Cursor).
- **Programmatic Router (`skills/loomroute.py`):** Deterministic Python 3.13+ routing (`route`) driven purely by `registry.md` tables — zero hardcoded project names, zero external dependencies.
- **Cross-Agent Handoff Memory (`skills/loomroute_memory.py`):** Append-only local checkpoints (`checkpoint`, `resume`, `recent`) with SHA-256 file change detection, secret filtering, optimistic concurrency, and Windows NTFS ACL inheritance safety across sandboxed accounts.
- **Bring Your Own Agents (`skills/agents.json` + `skills/agents.local.json`):** Launch any configured CLI via `start.ps1` / `start.sh`, auto-detect installed tools (`-List` / `--list`), add custom CLIs without editing code, or print a universal startup prompt (`-Print` / `--print`) for any agent.
- **Automated Validator & Test Suite (`skills/lint.ps1` / `skills/lint.sh`):** Verifies structure, registries, aliases, guides, agent configs, UTF-8 integrity, and runs full regression tests (`-Full` / `--full`).

---

## Quick Start

**Requirements:** Python 3.13+ (standard library only).

1. Clone the repository:
   ```bash
   git clone https://github.com/boriskin35/LoomRoute.git
   cd LoomRoute
   ```
2. Check which CLI agents are available on your machine (or open the folder directly in Cursor / Windsurf / Antigravity App):
   ```powershell
   # Windows PowerShell
   & .\skills\start.ps1 -List
   ```
   ```bash
   # macOS / Linux
   ./skills/start.sh --list
   ```
3. Launch an available agent, or print a universal prompt for any other tool:
   ```powershell
   & .\skills\start.ps1 opencode
   # or for any agent not in agents.json:
   & .\skills\start.ps1 -Print
   ```
4. Verify your workspace:
   ```powershell
   powershell.exe -NoProfile -File .\skills\lint.ps1 -Full
   ```

To connect your own custom CLI agent, copy `skills/agents.local.json.example` to `skills/agents.local.json` and add a 4-line profile. See [docs/USAGE.md](./docs/USAGE.md) for full instructions.

---

## Workspace Structure

- `AGENTS.md` / `CLAUDE.md` — unified root entry point and workspace constitution.
- `.cursor/rules/loomroute.mdc` — automatic entry adapter for Cursor.
- `registry.md` — global table of environments and triggers.
- `skills/` — Python engine (`loomroute.py`, `loomroute_memory.py`, `loomroute_lint.py`), agent profiles (`agents.json`), launchers (`start.ps1` / `start.sh`), linters (`lint.ps1` / `lint.sh`), tests (`tests/`), and global skills.
- `templates/` — Method Karpati templates (`brief`, `brief-lite`, `checks`).
- `work/` — default work environment (projects, code, deployments).
- `individual/` — default personal environment (Second Brain, inbox, notes, process logs, preferences).
- `archive/` — archived completed work packets.

---

## Detailed Documentation

- **Usage Guide (Start Here):** [docs/USAGE.md](./docs/USAGE.md) (Russian: [docs/USAGE.RU.md](./docs/USAGE.RU.md)) — connecting agents, registering projects, handoff workflow, adding environments, migrating from v1.1.0.
- **Architecture:** [docs/ARCHITECTURE.md](./docs/ARCHITECTURE.md) (Russian: [docs/ARCHITECTURE.RU.md](./docs/ARCHITECTURE.RU.md)) — design principles, routing protocol, handoff memory, folder layout.
- **Method Karpati:** [docs/METHOD_KARPATI.md](./docs/METHOD_KARPATI.md) (Russian: [docs/METHOD_KARPATI.RU.md](./docs/METHOD_KARPATI.RU.md)) — work packets (`brief.md` + `checks.md`).
- **Handoff Memory Spec:** [skills/memory.md](./skills/memory.md)
- **Command Catalogue:** [skills/commands.md](./skills/commands.md)
- **Changelog:** [CHANGELOG.md](./CHANGELOG.md)

---

## License

MIT License — see [LICENSE](./LICENSE).
