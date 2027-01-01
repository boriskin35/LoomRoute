# LoomRoute v2.0 Usage Guide

This guide explains how to install LoomRoute, connect your own AI agents (CLI tools or IDEs), register projects, hand off work between different agents, and add custom environments.

---

## 1. Requirements

- **Python 3.13 or newer** (standard library only — no `pip install` needed).
- **Windows PowerShell 5.1+** on Windows, or **Bash** on macOS/Linux.
- At least one AI coding agent (CLI or IDE).

---

## 2. Connecting Your AI Agents

LoomRoute does not lock you into a fixed vendor list. It works across three levels so any user can connect the tools they already have.

### Level A: `AGENTS.md`-Compatible Editors (Antigravity App, VS Code, etc.)

1. Open the LoomRoute root folder (or a registered project folder inside it) in your editor.
2. Modern editors automatically read **`AGENTS.md`** at the root.
3. For **Claude Code**, the root `CLAUDE.md` points directly to `AGENTS.md`.

No launcher script is required for GUI editors.

### Level B: Terminal CLI Agents (`start.ps1` / `start.sh`)

Check which built-in CLI agents are currently available in your `PATH`:

```powershell
# Windows PowerShell
& .\skills\start.ps1 -List
```

```bash
# macOS / Linux
./skills/start.sh --list
```

Launch an available agent from the root or from inside any registered project folder:

```powershell
# Windows PowerShell (example: OpenCode, Antigravity CLI, Claude Code, Codex, Hermes, FreeBuff)
& D:\path\to\LoomRoute\skills\start.ps1 opencode
```

```bash
# macOS / Linux
/path/to/LoomRoute/skills/start.sh claude
```

Use `-Check` (PowerShell) or `--check` (Bash) to inspect the resolved owner, latest checkpoint revision, and launch arguments without starting the agent.

#### Adding Your Own CLI Agent (`skills/agents.local.json`)

Built-in presets live in `skills/agents.json`. Never edit built-in scripts to add your own tool — instead, create `skills/agents.local.json` (gitignored, preserved across updates; copy from `skills/agents.local.json.example`):

```json
{
  "agents": {
    "my-agent": {
      "label": "My Custom Agent",
      "command": "my-agent-cli",
      "args": ["--prompt", "{prompt}"],
      "mode": "cli"
    }
  }
}
```

- Check your tool's `--help` to confirm its prompt flag (replace `--prompt` with whatever flag your CLI expects, or use `["{prompt}"]` if it accepts a positional prompt).
- If your CLI does not accept an initial prompt argument on startup, set `"mode": "manual"` — the launcher will start the tool and print the prompt for you to paste.
- You can also override any built-in agent profile (for example, pointing `codex` to a custom executable path) using the same key in `skills/agents.local.json`.

### Level C: Any Other Agent (Universal Prompt)

For any agent not listed in `agents.json` (new tools, web chats, or GUI apps without automatic `AGENTS.md` loading), print the ready-to-paste startup prompt from your current folder:

```powershell
# Windows PowerShell
& .\skills\start.ps1 -Print
```

```bash
# macOS / Linux
./skills/start.sh --print
```

Paste the printed prompt as the first message in your agent chat.

> **Note:** The `--print` prompt references local folder paths and Python commands, so it works in AI agents/IDEs that have access to your local workspace and terminal. If you use a cloud web chat without local access, paste a brief manual summary without private local paths or credentials.

---

## 3. Daily Routing & Project Registry

LoomRoute ships with two clean default environments:
- `work/` — active software, web, bot, and automation projects.
- `individual/` — personal Second Brain (inbox, notes, logs, preferences).

### Adding a Project to `work/`

1. Create your project folder, e.g. `work/my-app/`.
2. Add a row directly under the separator row in `work/registry.md` (with no blank line between the separator and your row; use `-` in `Guides` until you create a local `AGENTS.md`):

```markdown
| Path | Name | Type | Aliases | Guides | Status |
|---|---|---|---|---|---|
| my-app | My App | project | myapp, dashboard | - | active |
```

- **Path:** relative to `work/`.
- **Type:** `project`, `client`, `tool`, `section`, `file`, `product`, `training`, or `template`.
  - Use `product`, `training`, or `template` for standalone repos or reference templates whose internal files must stay isolated from LoomRoute (`Guides` must be `-`).
- **Aliases:** comma-separated short names or trigger phrases.
- **Guides:** comma-separated guide files relative to the project folder (e.g. `AGENTS.md`), or prefixed with `./` to reference a file inside the environment folder (e.g. `./skills/deploy-vercel.md`). Use `-` if none.

### Optional Routing Tables (`Refinements` and `Disambiguations`)

Any environment's `registry.md` can include two optional helper tables below the main `Path` table:

- **Refinements (`Parent | Keywords | Target`)** — route a parent entry (such as a client or multi-repo group) to a specific child project when certain keywords appear (if multiple targets match at once, the router returns `clarify`):
  ```markdown
  | Parent | Keywords | Target |
  |---|---|---|
  | acme | docs, guide | acme/docs |
  | acme | site, web | acme/web |
  ```
- **Disambiguations (`Keywords | Choices`)** — force a `clarify` prompt whenever an ambiguous standalone keyword could mean multiple registered entries:
  ```markdown
  | Keywords | Choices |
  |---|---|
  | release | acme/web, acme/docs |
  ```

### Testing a Route (Read-Only)

```powershell
python -B -X utf8 skills/loomroute.py route "update myapp layout"
```

- `status: "selected"` — returns `owner`, `target`, and the exact `read` chain.
- `status: "clarify"` — multiple candidates matched; the agent must ask you before editing anything.

Quick notes route directly to `individual/inbox` with automatic project references when run from the LoomRoute root (or inside `individual/`). When triggered from another environment such as `work/`, the router preserves `in_scope()` and returns `clarify` with the linked project reference so you can confirm switching to `individual/inbox`:

```powershell
python -B -X utf8 skills/loomroute.py route "note idea for myapp"
```

---

## 4. Handing Off Work Between Agents

When switching from one AI agent to another (for example, from Claude Code to Antigravity or OpenCode), use LoomRoute's local append-only handoff memory:

1. **See recent activity (metadata only):**
   ```powershell
   python -B -X utf8 skills/loomroute.py recent
   ```
2. **Resume a project in the new agent:**
   ```powershell
   python -B -X utf8 skills/loomroute.py resume "work/my-app"
   ```
   Check `revision` and `changed` (the list of tracked files modified or deleted since the last checkpoint).
3. **Save a checkpoint after meaningful edits:**
   Pipe a JSON summary to `checkpoint` with the current `revision` (see [skills/memory.md](../skills/memory.md) for the full PowerShell example).
   - Read-only chats (questions, audits, searches) do not save checkpoints.
   - Checkpoints are stored locally in `individual/logs/Active_Projects/loomroute-v1/` (gitignored). Built-in filtering blocks common secret patterns, not every possible secret — never put credentials or raw transcripts into checkpoints.
   - On Windows, checkpoint staging preserves the parent workspace folder's NTFS permissions (so accounts that already have access to the workspace folder can read each other's handoffs).

---

## 5. Creating a New Environment

You can add as many environments as you need (for example, `learn/`, `clients/`, `research/`).

Ask your agent: *"Create a new environment named learn"* — or follow [skills/create-environment.md](../skills/create-environment.md):

1. Create `./learn/`, `./learn/AGENTS.md`, `./learn/CLAUDE.md`, `./learn/registry.md`, and `./learn/skills/`.
2. Add `learn` to the 3-column table in root `./registry.md`.
3. Run `lint` to confirm the new environment is valid.

---

## 6. Validating Your Workspace (`lint`)

Run the validator after editing registries, agent profiles, or rules:

```powershell
# Windows PowerShell (fast check + routing tests)
powershell.exe -NoProfile -File .\skills\lint.ps1

# Full check (all test suites: routing, memory, Windows ACLs, agents, lint)
powershell.exe -NoProfile -File .\skills\lint.ps1 -Full
```

```bash
# macOS / Linux (use `bash` directly if ZIP extraction stripped execute bits)
bash ./skills/lint.sh
bash ./skills/lint.sh --full
```

---

## 7. Upgrading Safely (from v1.1.0 / v2.0.0 / v2.0.1 / v2.0.2 to v2.0.3)

### Privacy Check When Upgrading from v2.0.0
In v2.0.3, personal Second Brain files (`individual/MEMORY.md`, all non-template files and subdirectories under `individual/01_Core_Context/`, `individual/inbox/`, `individual/notes/`, `individual/logs/Daily_Insights/`, `individual/logs/Active_Projects/`, `/archive/*`), local registry overlays (`registry.local.md`), and generated work packets (`**/brief.md`, `**/checks.md`) are ignored by `.gitignore`, while shared templates stay tracked.

**Important:** `.gitignore` does not untrack files that Git was already tracking:
1. Back up your personal files outside the repository first.
2. Check which personal files are currently tracked by Git:
   ```bash
   git ls-files individual/ archive/
   ```
3. After reviewing the list, stop tracking personal files **without deleting them locally** using `git rm --cached <path>` (only for files you want to keep private).
4. If sensitive data was ever pushed to a public remote repository earlier, rotate any exposed credentials and evaluate Git history cleanup separately — never rewrite history automatically without a verified backup.
5. **Client materials & local registries:** Keep confidential client names in a gitignored `registry.local.md` (same table headers as `registry.md`), always inspect `git status` and `git diff --cached --name-only` before pushing, and keep real client repos in a **private** repository rather than a public fork.

### Memory Migration (v2.0.0 / v2.0.1 / v2.0.2 -> v2.0.3)
- Existing v2.0.0 checkpoints remain readable and automatically pin and chain into v2.0.3 on the next `checkpoint`.
- Existing v2.0.1 `.heads.jsonl` entries migrate safely and idempotently into per-owner `_heads/<key>.head` files.
- Existing pre-v2.0.3 Windows backslash-hashed owner folders remain readable automatically via canonical-key fallback.

### Upgrading from v1.1.0
1. Create a full independent backup of your workspace outside the repository (Git commits do **not** save untracked or ignored files such as `.env`, local notes, or logs).
2. Add the new files: root `AGENTS.md`, per-environment `AGENTS.md`, `skills/loomroute*.py`, `skills/memory.md`, `skills/agents.json`, `skills/agents.local.json.example`, `skills/start.*`, updated `skills/lint.*`, `skills/tests/`, and the updated `.gitignore`.
3. Update root `CLAUDE.md` (pointing to `AGENTS.md`) and every environment's `CLAUDE.md` so each references `../AGENTS.md` and its local `registry.md` (required by the validator).
4. Convert each environment's `registry.md` to the unified 6-column table (`Path | Name | Type | Aliases | Guides | Status`) and root `registry.md` to the 3-column table (`Environment | Purpose | Triggers`).
5. Remove obsolete `<skills_loaded>` and `<compliance>` XML blocks from custom skills.
6. Run `lint.ps1 -Full` (or `bash ./skills/lint.sh --full`) and fix any reported path or alias mismatches.
