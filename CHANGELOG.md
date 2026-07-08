# Changelog

All notable changes to the LoomRoute project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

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

[1.1.0]: https://github.com/boriskin35/LoomRoute/compare/v1.0.0...v1.1.0
[1.0.0]: https://github.com/boriskin35/LoomRoute/releases/tag/v1.0.0
