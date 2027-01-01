# Changelog

All notable changes to the LoomRoute project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [2.0.2] - 2027-01-01

### Fixed
- **Per-owner transactional handoff memory (LR-001, LR-002, LR-003, LR-009, LR-012 — `skills/loomroute_memory.py`):**
  - Replaced shared `.heads.jsonl` with isolated, bounded per-owner head files (`_heads/<key>.head`), write-ahead transaction markers (`_heads/<key>.txn`), and per-owner lock files (`_heads/<key>.lock`) so corruption or concurrent writes in one owner never block other owners and head metadata never grows unbounded
  - Eliminated the silent-rollback gap when head updates fail after revision publish: `save()` reports a recovery diagnostic, `verify_store()` flags the pending transaction, and `resume` (`load()`) verifies `.txn` against the published revision and atomically finalizes `.head`
  - Enforced non-null `prev_sha256` on revisions `> 1` for schema v1/v2, required `_heads/<key>.head` for schema v2 (`M08`), added idempotent migration (`migrate_store`) from v2.0.0/v2.0.1, and surfaced missing owner history directories in `recent()`
- **Backup & archive privacy (LR-004 — `.gitignore`, `skills/pre-flight-guard.md`, `docs/USAGE*.md`):**
  - Ignored `/archive/*` (keeping `!/archive/.gitkeep`) and `/individual/logs/Active_Projects/*` (keeping `!/individual/logs/Active_Projects/.gitkeep`) so local backups, personal archives, and project logs stay untracked by default
  - Added explicit safe upgrade instructions for checking and untracking already-committed personal files from v2.0.0 without deleting local data
- **Executable SAFE_COPY / SAFE_MOVE verifier (LR-005 — `skills/loomroute_safecopy.py`, `skills/safe-copy.md`, `skills/archive-task.md`):**
  - Separated `copy` (never deletes source) from `move` (requires verified copy + complete SHA-256-verified backup including excluded `.git`/`.env*` + explicit `--confirm-delete` + final pre-delete source stability re-check)
  - Verified empty directories, file types, SHA-256 hashes, and rejected overlapping/existing targets, symlinks/junctions, special files, and Windows reserved names
- **Routing, explicit path case & empty table validation (LR-006, LR-007, LR-008, LR-011 — `skills/loomroute.py`):**
  - Resolved nested `file` owners to their nearest registered parent directory (falling back to environment only when none exists)
  - Extracted explicit paths before `casefold()` to preserve POSIX case, Unicode, and quoted paths with spaces
  - Aligned quick-note cross-scope `clarify` messaging, reference preservation, and EN/RU documentation
  - Validated Markdown table headers and separator rows even when tables have zero data rows
- **Linter error resilience & release packaging (LR-010, LR-013, LR-014 — `skills/loomroute_lint.py`, docs):**
  - Added safe UTF-8 file reading helper in `loomroute_lint.py` so invalid UTF-8 or unreadable files report clean diagnostics and exit code 1 instead of tracebacks
  - Set executable mode (`100755`) on `skills/start.sh` and `skills/lint.sh` and documented `bash ./skills/...` fallback
  - Synchronized EN/RU README, ARCHITECTURE, USAGE, and `skills/memory.md` with v2.0.2 guarantees and honest limits

### Added
- `skills/loomroute_safecopy.py` and full regression test matrix (`skills/tests/test_safe_copy.py` + expanded `test_memory.py`, `test_routes.py`, `test_lint.py`, `test_agents.py`) covering LR-015 (M01–M13, G01–G02, S01–S08, R01–R04, L01–L03)

## [2.0.1] - 2027-01-01

### Fixed
- **Unified scope enforcement (`skills/loomroute.py`):** routed all `route()`, `plan_launch()`, `resume`, and `checkpoint` paths through a single `in_scope()` boundary check so shortcuts (`individual`, `logs`, `note`, etc.) can no longer silently cross environments or disagree with `resume`
- **Routing edge cases (`skills/loomroute.py`):**
  - Inherit registered parent/client guides into nested child projects (`describe()`)
  - Reject unregistered nested folders (`work/unknown/`) in `active()` and `plan_launch()`
  - Prevent unrelated aliases from silently overriding registered disambiguation keywords
  - Align `file` entry ownership with environment owner and fix relative guide resolution for `file` entries
  - Fix root `plan_launch()` prompt, case-sensitive POSIX path matching in `active()`, longest non-overlapping alias selection, and non-existent subpath handling
  - Ignore tables inside Markdown fenced code blocks and HTML comments, and strictly validate all registry column headers
  - Enforce a 2 MB `stdin` limit on `checkpoint` input
- **Handoff history & rollback protection (`skills/loomroute_memory.py`):**
  - Verify every historical revision (`1..N`) and chain revisions via `prev_sha256` with explicit `schema_version`
  - Add append-only `.heads.jsonl` ledger to detect silent rollback or missing latest revisions
  - Isolate corrupted owner errors in `recent()` so healthy owners remain visible
  - Reduce secret filter false positives on plain-English status notes (e.g., `Token: refreshed successfully`) while keeping credential patterns blocked
- **Linter symlink safety (`skills/loomroute_lint.py`):** walk Markdown files with `followlinks=False` and `local()` checks so symlinks/junctions are rejected cleanly instead of reading outside files or crashing on broken links; verify full checkpoint history via `verify_store()`
- **Agent config & launcher validation (`skills/loomroute.py`, `skills/start.sh`):** validate `schemaVersion`, reject unknown profile keys, require `{prompt}` in `cli` mode, and flush stdout/stderr before `os.execv()` in Bash
- **Privacy & safety protocols (`.gitignore`, `skills/`, `individual/`):**
  - Convert tracked personal templates (`MEMORY.md`, `01_Core_Context/*.md`) to `*.example.md` and gitignore user personal notes, diaries, core context files, and `.env.*` variants by default
  - Rewrite `skills/safe-copy.md` with explicit preconditions, exclusions, and SHA-256 verification; update `skills/pre-flight-guard.md` so Git alone is never treated as a sufficient backup; add collision-safe naming in `skills/archive-task.md` and `individual/skills/note-capture.md`; align `individual/01_Core_Context/_README.md` with root `AGENTS.md`

### Added
- Cross-platform GitHub Actions CI workflow (`.github/workflows/ci.yml`) running full lint and tests on Windows, macOS, and Linux
- Regression tests covering routing boundaries, parent guide inheritance, disambiguations, unregistered folders, `file` entries, historical corruption, silent rollback, symlink safety, agent schema validation, and a full end-to-end CLI lifecycle test (`route -> launch -> resume -> checkpoint`)

## [2.0.0] - 2026-12-27

### Added
- Unified `AGENTS.md` entry point at root and in each default environment (`work/`, `individual/`)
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

[2.0.2]: https://github.com/boriskin35/LoomRoute/compare/v2.0.0...v2.0.2
[2.0.0]: https://github.com/boriskin35/LoomRoute/compare/v1.1.0...v2.0.0
[1.1.0]: https://github.com/boriskin35/LoomRoute/compare/v1.0.0...v1.1.0
[1.0.0]: https://github.com/boriskin35/LoomRoute/releases/tag/v1.0.0
