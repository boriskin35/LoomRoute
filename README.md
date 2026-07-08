# LoomRoute: Agentic Context Scaffold v1.1.0

A lightweight, isolated context-routing framework designed specifically for terminal-based AI coding agents (**Claude Code**, **Opencode**, **Antigravity 2.0**, **Qwen CLI**, and **Mimo CLI**). It organizes your workspace into isolated environments (e.g., `work` and `individual`) to keep agent context clean, minimize token usage, and enforce structured workflows.

> [!WARNING]
> **IDE Compatibility:** This framework is designed specifically for terminal-based CLI agents that read `CLAUDE.md` natively on start. It is **not** fully compatible with IDEs like Cursor or Windsurf out-of-the-box, as they do not support dynamic local rule switching during chat sessions.

---

## 💡 Bilingual Repository / Двуязычный репозиторий

This repository contains bilingual documentation (English and Russian). You can safely delete the documentation files in the language you do not need:
- To keep **English only**: delete `README.RU.md`, `docs/ARCHITECTURE.RU.md`, and `docs/METHOD_KARPATI.RU.md`.
- To keep **Russian only**: delete `README.md`, `docs/ARCHITECTURE.md`, and `docs/METHOD_KARPATI.md`, then rename the `*.RU.md` files to take their place (e.g., rename `README.RU.md` to `README.md`).

> **Important:** Only documentation files (`README*.md`, `docs/*.md`) are bilingual. All other files (`CLAUDE.md`, `skills/*.md`, `templates/*.md`, `registry.md`, etc.) are functional and exist only in English. Do not delete them — the system will stop working without them.

---

## Quick Start

1. Clone the repository:
   ```bash
   git clone https://github.com/boriskin35/LoomRoute.git
   ```
2. Navigate into the directory:
   ```bash
   cd LoomRoute
   ```
3. Launch your CLI agent (e.g., `claude` or `qwen`).
4. Type `help` to see the list of available commands.
5. Try creating a new environment: *"Create a new environment named learn"* or type `help` to see options.

---

## Workspace Structure

- `CLAUDE.md`: Root constitution (Router agent role, Core Context, Anti-patterns, EOTOD).
- `registry.md`: Global routing registry.
- `skills/`: Global agent skills (archive, safe-copy, anti-patterns, eotod, etc.).
- `templates/`: Document templates (briefs, checks).
- `work/`: Professional environment (code, web apps, deployments).
- `individual/`: Personal environment (Second Brain, diary, ideas, process logs).

---

## Built-in Commands

LoomRoute comes with 12 preconfigured commands. Type them directly into your agent's chat:

- `help`: Lists all available commands.
- `troubleshoot`: Initiates systematic step-by-step debugging.
- `review`: Audits and reviews your code.
- `note <text>`: Captures a quick thought into your Second Brain inbox.
- `notes`: Shows recent raw drafts in your inbox.
- `brief <topic>` / `brief-lite <topic>`: Generates Karpati task briefs.
- `checks <topic>`: Creates verification checklists.
- `archive`: Safely archives completed work packets.
- `anti-patterns`: Shows global prohibition rules for safety.
- `eotod`: Runs End-of-Task artifact distribution protocol.
- `log`: Writes process log entry for daily insights or project tracking.

## Custom Commands

You can easily add your own custom commands (like `deploy` or `test`) in three simple steps: write a skill markdown file, register it in `skills/commands.md`, and run it. For a step-by-step guide, see [docs/ARCHITECTURE.md#4-how-to-add-custom-commands](./docs/ARCHITECTURE.md#4-how-to-add-custom-commands).

---

## Key Features (v1.1.0)

- **Core Context**: User profile and preferences template (`./individual/01_Core_Context/`) for personalized agent behavior across all environments.
- **Anti-patterns**: Global prohibition rules (`./skills/anti-patterns.md`) for safety — prevents accidental data loss, unauthorized actions, and security risks.
- **EOTOD Protocol**: End-of-Task artifact distribution (`./skills/eotod.md`) ensures nothing stays "only in chat" and all results are saved to the correct zones.
- **Tag Vocabulary**: Structured tag system (`./individual/skills/tag-vocabulary.md`) for consistent note organization and easy search.
- **Process Logs**: Daily insights and project tracking (`./individual/logs/`) for continuity between sessions.

---

## Detailed Guides (Documentation)

For in-depth explanations, refer to the following documents inside the `./docs/` folder:

- **Ecosystem Architecture:** [docs/ARCHITECTURE.md](./docs/ARCHITECTURE.md) (Russian: [docs/ARCHITECTURE.RU.md](./docs/ARCHITECTURE.RU.md)): Philosophy, visual folder tree, and file-reading protocol.
- **Method Karpati Workflow:** [docs/METHOD_KARPATI.md](./docs/METHOD_KARPATI.md) (Russian: [docs/METHOD_KARPATI.RU.md](./docs/METHOD_KARPATI.RU.md)): Work packets (`brief.md` + `checks.md`) methodology.
- **Catalog of Commands:** [skills/commands.md](./skills/commands.md): Detailed description of available commands.

---

## License

This project is licensed under the MIT License - see the [LICENSE](./LICENSE) file for details.



