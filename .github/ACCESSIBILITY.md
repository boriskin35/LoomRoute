# Accessibility Statement

LoomRoute is committed to making its documentation, Markdown workflows, and command-line tools usable by everyone, including people who rely on screen readers, keyboard-only navigation, high-contrast themes, and other assistive technologies.

## Goals & Priorities

We aim to keep LoomRoute accessible by default across both documentation and CLI tooling:

- **Accessible documentation:**
  - Use clear, hierarchical Markdown headings (`#`, `##`, `###`) and descriptive link text.
  - Prefer plain text and Markdown over images of text.
  - Provide meaningful alternative text or adjacent text explanations for diagrams and visual assets.
  - Provide full plain-text equivalents (setup steps and command tables) alongside the 1-minute overview video in `README.md` and `README.RU.md`.
  - Use Markdown tables strictly for tabular data with explicit header rows.
- **Accessible CLI tooling:**
  - Support `--help` with clear usage examples across launchers and Python scripts.
  - Provide structured, machine-readable JSON output (`skills/loomroute.py`) for scripts and assistive workflows.
  - Never rely on terminal color alone to indicate status — always pair status with explicit text labels (`OK`, `ERROR`, `WARNING`, `[OK]`, `[not found]`) and standard non-zero exit codes on failure.
  - Write clear error messages explaining what failed and what action to take next.

## Supported Environments

LoomRoute itself is a local Markdown + Python 3.13+ standard-library toolkit tested in:

- **Windows:** PowerShell 5.1 / 7+ and Windows Terminal
- **macOS:** Terminal and standard POSIX shells (`bash`)
- **Linux:** Standard POSIX shells (`bash`)
- **Editors & CLI agents:** `AGENTS.md`-compatible editors (such as VS Code and Antigravity App) and configured CLI agents

## Known Limitations

- **Third-party AI agents and editors:** LoomRoute launches or integrates with external CLI tools and editors (Claude Code, Codex, OpenCode, Antigravity, Hermes, FreeBuff, VS Code). The UI and screen-reader accessibility of those tools is controlled by their respective upstream maintainers.
- **Overview video in README:** The embedded 1-minute overview video in `README.md` and `README.RU.md` currently does not include a separate `.vtt` caption file inside the repository; all commands and concepts shown in the video are documented in full plain text directly below it.
- **ANSI/console colors:** Some launcher and validator scripts use optional console colors alongside explicit text labels (`OK:`, `ERROR:`, `WARNING:`).

## Contributor Requirements

When contributing changes to LoomRoute:

- Keep Markdown structure semantic, concise, and free of images of text.
- Include alt text or a text alternative for any new image, diagram, or video.
- For new CLI commands or flags, provide `--help`, deterministic exit codes, and plain-text or JSON output that does not depend on color alone.
- Run the full validator (`./skills/lint.ps1 -Full` on Windows or `bash ./skills/lint.sh --full` on macOS/Linux) before submitting a pull request.

## Reporting Accessibility Barriers

If you encounter an accessibility barrier in LoomRoute's documentation, scripts, or workflows, please report it using our dedicated **[Accessibility Issue template](https://github.com/boriskin35/LoomRoute/issues/new?template=accessibility.md)**.

Please include:
- The file, command, or workflow where you hit the barrier
- Your operating system, terminal/editor, and assistive technology (if comfortable sharing)
- What happened and what would make it easier to use

We review accessibility reports with care, acknowledge them promptly, and document workarounds whenever an immediate fix is not possible.
