# LoomRoute v2.0 Architecture

This document explains the design principles, deterministic routing engine, cross-agent handoff memory, configurable agent launcher, and directory layout of **LoomRoute v2.0**.

---

## 1. Design Philosophy: Separated Contexts & Zero Hardcoding

AI coding agents degrade as workspaces grow: unrelated rules compete for attention, cross-project paths leak into edits, and switching from one agent to another loses state.

LoomRoute v2.0 addresses this with three layers:
1. **Logically separated environments** (`work/`, `individual/`, plus any user-added environments) — each has its own rules, local skills, and `registry.md`.
2. **Data-driven programmatic routing** (`skills/loomroute.py`) — the engine contains zero hardcoded project names; all environments, projects, aliases, refinements, and disambiguations live in Markdown tables (`registry.md`).
3. **Append-only local handoff memory** (`skills/loomroute_memory.py`) — agents save compact state summaries and file checksums so another agent can take over cleanly without reading raw chat transcripts.

### Key Rules
- The root directory is an infrastructure and routing layer only — never store working files in root.
- `individual/` is a peer environment, not the workspace root.
- Standalone entries typed `product`, `training`, or `template` stay isolated (`Guides` must be `-`) so nested repositories never hijack LoomRoute rules.

---

## 2. Startup & Routing Protocol

```
[User Request or Folder Open]
         |
         v
1. AGENTS.md (Root)  <-- CLAUDE.md (Claude Code)
         |
         v
2. python skills/loomroute.py route "<summary>"
   - Reads root registry.md + each environment's registry.md
   - Resolves cwd, explicit paths, longest-match aliases, refinements, disambiguations
   - Returns status: "selected" (owner, target, read[]) OR "clarify" (choices[])
         |
         v
3. Load `read[]` in order -> run `resume OWNER` -> execute within the selected owner's scope by protocol
         |
         v
4. After meaningful edits -> save `checkpoint OWNER` (skipped on read-only tasks)
```

---

## 3. Multi-Agent Architecture

LoomRoute separates **rule discovery** from **CLI launching**:

- **Rule discovery (universal):** Root and per-environment `AGENTS.md` + `CLAUDE.md`.
- **CLI profiles (`skills/agents.json` + gitignored `skills/agents.local.json`):** Stores command names, prompt argument templates (`{prompt}`), and launch mode (`cli` vs `manual`).
- **Thin OS wrappers (`skills/start.ps1`, `skills/start.sh`):** Delegate agent discovery (`agents`), launch planning (`launch`), and universal prompt printing (`launch --print`) to `skills/loomroute.py` so Windows, macOS, and Linux behave identically without duplicating logic.

---

## 4. Handoff Memory Design (`skills/loomroute_memory.py`)

- Stored under `individual/logs/Active_Projects/loomroute-v1/<sha256(owner)>/<12-digit-revision>/` (gitignored).
- Each revision contains `summary.json` (metadata + `state_sha256`) and `state.json` (summary + SHA-256 of tracked files).
- **Atomic publishing with NTFS inheritance:** Writes both JSON files with `fsync` inside a `.tmp-<uuid>` staging folder created via normal `mkdir()` (preserving Windows NTFS permission inheritance across sandboxed accounts — note that any account with access to the shared workspace folder can read inherited checkpoint files), then atomically renames `ready` to the next 12-digit revision number.
- **Engine-level safety guards:** Rejects symlinks, junctions, hardlinks, path escapes, secret filenames, and common credential patterns inside checkpoint commands; enforces optimistic locking via `revision`. These checks protect the memory engine itself and do not replace OS-level sandboxing for the AI agent process.

---

## 5. Directory Layout

```
./
├── AGENTS.md                         <- Unified workspace entry point
├── CLAUDE.md                         <- Claude Code pointer to AGENTS.md
├── registry.md                       <- Global environments & triggers table
├── README.md / README.RU.md          <- Overview & quick start (EN / RU)
├── CHANGELOG.md                      <- Release history
├── docs/
│   ├── USAGE.md / USAGE.RU.md        <- Step-by-step user guide (EN / RU)
│   ├── ARCHITECTURE.md / .RU.md      <- Architecture reference (EN / RU)
│   └── METHOD_KARPATI.md / .RU.md    <- Work packets workflow (EN / RU)
├── skills/
│   ├── loomroute.py                  <- Router, handoff CLI, agent manager
│   ├── loomroute_memory.py           <- Append-only handoff memory engine
│   ├── loomroute_lint.py             <- Universal workspace validator
│   ├── agents.json                   <- Built-in CLI agent profiles
│   ├── agents.local.json.example     <- Template for user-local agent profiles
│   ├── start.ps1 / start.sh          <- Cross-platform CLI launchers
│   ├── lint.ps1 / lint.sh            <- Cross-platform validator & test runners
│   ├── tests/                        <- Automated unit & regression tests
│   └── *.md                          <- Global skills (memory, commands, safety)
├── templates/                        <- Brief & checklist templates
├── archive/                          <- Archived tasks
├── work/                             <- Default work environment
│   ├── AGENTS.md / CLAUDE.md
│   ├── registry.md                   <- Unified 6-column project registry
│   └── skills/
└── individual/                       <- Default personal environment (Second Brain)
    ├── AGENTS.md / CLAUDE.md
    ├── registry.md                   <- Unified 6-column section registry
    ├── MEMORY.md
    ├── 01_Core_Context/
    ├── inbox/ notes/ projects/ logs/ archive/ templates/
    └── skills/
```

---

## 6. Adding Custom Commands

1. Create a Markdown skill file in `./skills/<name>.md` (global) or `./<env>/skills/<name>.md` (environment-scoped).
2. Register the plain-word command in `./skills/commands.md`.
3. Run `./skills/lint.ps1` (or `./skills/lint.sh`) to verify links and formatting.

Commands remain **slash-free** plain words (e.g. `help`, `lint`, `troubleshoot`) so terminal clients and IDE chat interfaces never intercept them as built-in slash commands.
