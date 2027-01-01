# LoomRoute

**One clean folder tree on your computer for all your AI assistants.**

Stop losing context, mixing up client or project files, and re-explaining tasks from scratch when one AI hits a usage limit. LoomRoute works with terminal AI agents (**Claude Code**, **Codex**, **OpenCode**, **Antigravity CLI**, **Hermes**, **FreeBuff**, plus custom CLIs like **Qwen CLI**, **Kimi Code**, **DeepSeek Harness**, **MiMo Code**) and **`AGENTS.md`-compatible editors** (**Antigravity App**, **VS Code**).

### 1-Minute Overview

https://github.com/user-attachments/assets/45663fa1-9ee0-4951-96d8-84d45768ec82

---

## Why Use LoomRoute

- **Two spaces out of the box:** starts clean with `work/` (projects) and `individual/` (personal notes and second brain). Add your own environments for clients, video production, websites, learning, or anything else using the built-in guide.
- **Structured project boundaries:** routing selects one active project or client folder and loads only its rules, helping reduce accidental context mix-ups between spaces.
- **Switch AI mid-task without starting over:** after each milestone or before switching tools, the agent saves a short local handoff checkpoint (`checkpoint` / `resume`) with SHA-256 file change detection and secret filtering — open another AI and continue from the last saved revision (LoomRoute does not intercept sudden provider limit cutoffs automatically).
- **100% local, zero dependencies:** plain Markdown + Python 3.13+ standard library only. Works on Windows, macOS, and Linux.

---

## Start in 1 Minute (Let Your AI Install It)

You do not have to configure everything by hand:

1. Copy the repository link: `https://github.com/boriskin35/LoomRoute`
2. Open your AI assistant (`Claude Code`, `Codex`, `Antigravity`, `OpenCode`, etc.).
3. Send this prompt in chat:

```text
Clone https://github.com/boriskin35/LoomRoute into a clean folder on my computer, check my installed AI tools, run the workspace verification check, and help me set up my first environment.
```

Prefer manual installation? See [Manual Setup & CLI](#manual-setup--cli) below.

---

## Hot Commands in Chat (No Slash Needed)

Once LoomRoute is open, type short command words directly in your agent chat to trigger built-in workflows:

| Command | What It Does |
|---|---|
| `help` | Show all available LoomRoute commands |
| `lint` | Check workspace structure, registries, agent profiles, and run tests |
| `brief <topic>` | Create a structured task brief before starting complex work |
| `brief-lite <topic>` | Create a lightweight brief for smaller tasks |
| `checks <topic>` | Create a verification checklist for the task |
| `review` | Run a structured code review |
| `note <text>` | Capture a quick note into `individual/inbox/` |
| `notes` | List recent captured notes |
| `log` | Write a daily process log entry |
| `archive` / `eotod` | Archive a completed task or wrap up and distribute finished files |
| `deploy vercel` / `deploy surge` | Run the project deployment checklist for Vercel or Surge |
| `troubleshoot` / `anti-patterns` | Run step-by-step troubleshooting or view global prohibitions |

Full list and CLI commands (`route`, `recent`, `resume`, `checkpoint`, `agents`): [skills/commands.md](./skills/commands.md).

---

## Bilingual Repository / Двуязычный репозиторий

Documentation files (`README*.md`, `docs/*.md`) are provided in English and Russian (see [README.RU.md](./README.RU.md)). We recommend keeping both sets intact; if you remove one language, also update the cross-language links inside the remaining `README.md`:
- **English only:** delete `README.RU.md`, `docs/USAGE.RU.md`, `docs/ARCHITECTURE.RU.md`, and `docs/METHOD_KARPATI.RU.md`, then remove the `*.RU.md` links in `README.md`.
- **Russian only:** delete `README.md`, `docs/USAGE.md`, `docs/ARCHITECTURE.md`, and `docs/METHOD_KARPATI.md`, rename `*.RU.md` to `*.md`, and update links in the renamed `README.md` from `*.RU.md` to `*.md`.

> **Important:** Functional files (`AGENTS.md`, `CLAUDE.md`, `registry.md`, `skills/*`, `templates/*`) are maintained in English. Keep them intact.

---

## Manual Setup & CLI

**Requirements:** Python 3.13+ (standard library only).

1. Clone the repository:
   ```bash
   git clone https://github.com/boriskin35/LoomRoute.git
   cd LoomRoute
   ```
2. Check which CLI agents are available on your machine (or open the folder directly in Antigravity App / VS Code):
   ```powershell
   # Windows PowerShell
   & .\skills\start.ps1 -List
   ```
   ```bash
   # macOS / Linux (use `bash` if ZIP extraction stripped execute bits)
   bash ./skills/start.sh --list
   ```
3. Launch an available agent, or print a universal startup prompt for any other tool:
   ```powershell
   & .\skills\start.ps1 opencode
   # or for any agent not in agents.json:
   & .\skills\start.ps1 -Print
   ```
4. Verify your workspace and run the full test suite:
   ```powershell
   powershell.exe -NoProfile -File .\skills\lint.ps1 -Full
   ```

To connect a custom CLI agent, copy `skills/agents.local.json.example` to `skills/agents.local.json` and add a 4-line profile. See [docs/USAGE.md](./docs/USAGE.md) for full instructions.

---

## What's Inside (v2.0.3)

- **Unified `AGENTS.md` Standard:** Root and per-environment `AGENTS.md` files work across modern CLI tools and editors (with `CLAUDE.md` pointing Claude Code to `AGENTS.md`).
- **Programmatic Router (`skills/loomroute.py`):** Deterministic Python 3.13+ routing (`route`) driven by `registry.md` + optional gitignored `registry.local.md` tables with unified `in_scope()` enforcement, parent guide inheritance, and case-preserving explicit paths — zero hardcoded project names.
- **Cross-Agent Handoff Memory (`skills/loomroute_memory.py`):** Append-only local checkpoints (`checkpoint`, `resume`, `recent`) with OS kernel locks, full-history hash chains, per-owner isolated head pointers and write-ahead recovery (`_heads/`), cross-platform canonical keys, optional rename bindings (`owner-bindings.json`), SHA-256 tracked file change detection, best-effort secret filtering, and Windows NTFS ACL inheritance compatibility.
- **Verified File Copy/Move Helper (`skills/loomroute_safecopy.py`):** Cross-platform Python stdlib helper with `copy`, `move`, and two-step `verify-delete`, atomic non-overwriting staging publish, empty-directory and SHA-256 verification, symlink/hardlink-backup rejection, backup completeness checks, and pre-delete full-tree stability checks.
- **Bring Your Own Agents (`skills/agents.json` + `skills/agents.local.json`):** Launch configured CLIs via `start.ps1` / `start.sh`, auto-detect installed tools, or print a universal prompt (`-Print` / `--print`).
- **Automated Validator & Tests (`skills/lint.ps1` / `skills/lint.sh`):** Safe symlink-aware validator checking structure, registries, aliases, guides, agent configs, UTF-8 integrity, and full checkpoint history (`-Full` / `--full`), backed by cross-platform GitHub Actions CI.

### Workspace Structure

- `AGENTS.md` / `CLAUDE.md` — unified root entry point and workspace constitution.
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
- **Accessibility Statement:** [.github/ACCESSIBILITY.md](./.github/ACCESSIBILITY.md)
- **Changelog:** [CHANGELOG.md](./CHANGELOG.md)

---

## Security Limitations & Scope

LoomRoute is a **workspace routing and context-separation framework**, not an operating-system sandbox:

- **Not a filesystem sandbox:** Boundaries between environments and projects are organizational rules enforced through `registry.md`, `AGENTS.md`, and Python validation. LoomRoute does not restrict OS-level file permissions.
- **Agent compliance still matters:** The router and handoff engine (`loomroute.py`, `loomroute_memory.py`) reject path escapes, symlinks, and cross-owner checkpoints inside their own tools, but an AI agent launched from the workspace root can still read or edit sibling folders if it ignores instructions or is directed there by the user.
- **Not a multi-tenant confidentiality boundary:** On shared machines or accounts that share access to the workspace folder, inherited Windows NTFS permissions allow those accounts to read handoff logs. For strict client isolation, use separate OS users, separate workspaces, or containers.
- **Best-effort secret filtering:** Checkpoint validation blocks common credential patterns and secret filenames, but cannot guarantee detection of every sensitive value — never place passwords, API keys, or private credentials into handoff summaries.

---

## License

MIT License — see [LICENSE](./LICENSE).
