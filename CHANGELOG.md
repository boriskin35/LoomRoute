# Changelog

All notable changes to the LoomRoute project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [2.0.0] - 2026-12-27

### Added
- Unified `AGENTS.md` entry point at root and in each default environment (`work/`, `individual/`), plus `.cursor/rules/loomroute.mdc` adapter for Cursor
- Universal programmatic router and CLI (`skills/loomroute.py`, Python 3.13+ standard library only) with zero hardcoded project names
- Cross-agent append-only handoff memory (`skills/loomroute_memory.py` and `skills/memory.md`) supporting `checkpoint`, `resume`, and `recent`, SHA-256 tracked file change detection, secret filtering, optimistic locking, and Windows NTFS ACL inheritance safety
- Configurable multi-agent support (`skills/agents.json` + gitignored `skills/agents.local.json` and `skills/agents.local.json.example`) with cross-platform launchers (`skills/start.ps1`, `skills/start.sh`) supporting `-List`/`--list`, `-Print`/`--print`, and `-Check`/`--check`
- Universal workspace validator (`skills/loomroute_lint.py`, `skills/lint.ps1`, updated `skills/lint.sh`) and full automated test suite (`skills/tests/test_routes.py`, `test_memory.py`, `test_agents.py`, `test_lint.py`)
- Bilingual step-by-step usage guide (`docs/USAGE.md` and `docs/USAGE.RU.md`)

### Changed
- Standardized root `registry.md` (3-column table) and per-environment `registry.md` (6-column table with `Type`, `Aliases`, `Guides`, and isolation for `product`/`training`/`template` entries)
- Simplified root `CLAUDE.md` into a concise pointer to `AGENTS.md`
- Updated `README.md`, `README.RU.md`, `docs/ARCHITECTURE.md`, `docs/ARCHITECTURE.RU.md`, and core skills to v2.0.0
- Updated `.gitignore` to exclude `skills/agents.local.json`, local handoff memory (`individual/logs/Active_Projects/loomroute-v1/`), and Python bytecode caches

### Removed
- Obsolete `<skills_loaded>` and `<compliance>` XML output blocks from skill files

## [1.1.0] - 2026-07-08

### Added
- Core Context system (`individual/01_Core_Context/`) for user profiles and preferences
- Anti-patterns skill (`skills/anti-patterns.md`) for global safety rules
- EOTOD protocol (`skills/eotod.md`) for end-of-task artifact distribution
- Tag vocabulary (`individual/skills/tag-vocabulary.md`) for consistent note organization
- Process logs (`individual/skills/process-logs.md`) for daily insights and project tracking
- Note capture skill (`individual/skills/note-capture.md`) for quick thought capture

### Changed
- Simplified commands rule according to expert review
- Removed cursor references in architecture documents

## [1.0.0] - 2026-06-28

### Added
- Initial release of LoomRoute framework
- Root constitution (`CLAUDE.md`) with routing agent role
- Environment registry (`registry.md`) for routing map
- Work environment (`work/`) for software engineering projects
- Individual environment (`individual/`) for Second Brain
- Global skills (`skills/`) including routing, troubleshooting, and archiving
- Templates (`templates/`) for briefs and checklists
- Documentation (`docs/`) with architecture and Method Karpati guides
- MIT License

### Changed
- Refactored slash-commands to plain words for IDE compatibility
- Removed personal deploy skills and commands from initial release
- Updated documentation to remove slash command references

## [0.9.0] - 2026-06-27

### Added
- Initial prototype and proof of concept
- Basic routing mechanism
- Work and Individual environment separation

[2.0.0]: https://github.com/boriskin35/LoomRoute/compare/v1.1.0...v2.0.0
[1.1.0]: https://github.com/boriskin35/LoomRoute/compare/v1.0.0...v1.1.0
[1.0.0]: https://github.com/boriskin35/LoomRoute/releases/tag/v1.0.0
