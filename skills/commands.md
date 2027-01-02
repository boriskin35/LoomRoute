# LoomRoute Commands

## Purpose
Short commands to automate routine workflows. Type a command word directly in chat without a leading slash.

## Command Catalogue

### System Commands
| Command | Description | Algorithm |
|---|---|---|
| `help` | Display the list of all commands | Output this file |
| `lint` | Validate workspace structure, registries, agents, and tests | Run `./skills/lint.ps1` (Windows) or `./skills/lint.sh` (macOS/Linux) |
| `troubleshoot` | Step-by-step issue troubleshooting | Run `./skills/troubleshoot.md` |
| `anti-patterns` | Show global prohibitions | Output `./skills/anti-patterns.md` |

### Working Packets (Method Karpati)
| Command | Description | Algorithm |
|---|---|---|
| `brief <topic>` | Create a detailed brief for a task | Use `./templates/brief.template.md` |
| `brief-lite <topic>` | Create a simplified brief for small tasks | Use `./templates/brief-lite.template.md` |
| `checks <topic>` | Create a verification checklist | Use `./templates/checks.template.md` |
| `archive` | Archive a completed task | Run `./skills/archive-task.md` |
| `eotod` | Finish task and distribute artifacts | Run `./skills/eotod.md` |

### Work and Projects
| Command | Description | Algorithm |
|---|---|---|
| `review` | Conduct code review | Run `./skills/code-review.md` |
| `deploy vercel` | Deploy project to Vercel | Run `./work/skills/deploy-vercel.md` |
| `deploy surge` | Deploy project to Surge | Run `./work/skills/deploy-surge.md` |

### Notes
| Command | Description | Algorithm |
|---|---|---|
| `note <text>` | Quickly capture a raw note into inbox | Run `./individual/skills/note-capture.md` |
| `inbox` | Show recent raw incoming notes | List contents of `./individual/inbox/` |
| `notes` | Show all notes and ideas (inbox and Second Brain) | List contents of `./individual/inbox/` and `./individual/notes/` with brief summaries |
| `log` | Write a daily log entry | Run `./individual/skills/process-logs.md` |

## Cross-Agent CLI Commands

Keep your current working directory in the LoomRoute root or the active registered project folder, and invoke the router by its path from the LoomRoute root (`python -B -X utf8 "<root>/skills/loomroute.py"`, or `skills/loomroute.py` when already at the root):

- `route "<query>"` — resolve environment, owner, target, and required `read` chain
- `recent` — list recent handoff metadata across projects
- `resume OWNER` — load latest handoff state and detect changed files
- `checkpoint OWNER` — save a new handoff revision (see `./skills/memory.md`)
- `agents` — show built-in and local CLI agent profiles and whether each is installed
- `./skills/start.ps1 <agent>` / `./skills/start.sh <agent>` — launch a configured agent (`-List` / `--list`, `-Print` / `--print`, `-Check` / `--check`)

## Usage Rules
- Triggering a command replaces the task description: do not mix both unless passing arguments.
- Commands run in the context of the active environment resolved via `./registry.md`.
