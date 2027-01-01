"""Universal LoomRoute workspace validator. Zero hardcoded user projects."""

import os
from pathlib import Path
import re
import sys

from loomroute import Catalog, ROOT, SYSTEM_DIRS, load_agents, local, under
import loomroute_memory

ALLOWED_ROOT_FILES = {
    "AGENTS.md",
    "CLAUDE.md",
    "README.md",
    "README.RU.md",
    "registry.md",
    "registry.local.md",
    "CHANGELOG.md",
    "LICENSE",
    ".gitignore",
    ".gitattributes",
}

OS_JUNK_FILES = {".DS_Store", "Thumbs.db", "Desktop.ini"}

REQUIRED_CORE_FILES = (
    "AGENTS.md",
    "CLAUDE.md",
    "registry.md",
    "skills/loomroute.py",
    "skills/loomroute_memory.py",
    "skills/loomroute_lint.py",
    "skills/loomroute_safecopy.py",
    "skills/agents.json",
    "skills/start.ps1",
    "skills/start.sh",
    "skills/lint.ps1",
    "skills/lint.sh",
    "skills/routing-classifier.md",
    "skills/memory.md",
    "skills/commands.md",
    "skills/anti-patterns.md",
    "skills/create-environment.md",
    "skills/pre-flight-guard.md",
    "skills/safe-copy.md",
    "skills/archive-task.md",
    "skills/eotod.md",
    "skills/method-karpati.md",
)


def _is_link_or_junction(path: Path) -> bool:
    return path.is_symlink() or (hasattr(path, "is_junction") and path.is_junction())


def _read_text_safe(root: Path, rel: str, problems: list[str]) -> str | None:
    """Safely read a workspace-local UTF-8 text file; record a diagnostic error instead of raising."""
    try:
        p = local(root, rel)
    except (OSError, ValueError) as exc:
        problems.append(str(exc))
        return None
    if _is_link_or_junction(p):
        problems.append(f"Path redirection (symlink/junction) is not allowed: {rel}")
        return None
    if not p.is_file():
        return None
    try:
        raw = p.read_bytes()
    except OSError as exc:
        problems.append(f"Unreadable file {rel}: {exc}")
        return None
    if raw.startswith(b"\xef\xbb\xbf"):
        problems.append(f"UTF-8 BOM found in {rel}")
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        problems.append(f"Invalid UTF-8 in {rel}: {exc}")
        return None


def _safe_walk_markdown(root: Path, problems: list[str]) -> list[Path]:
    """Walk workspace without following symlinks/junctions; report ANY unreadable directory (Z34)."""
    md_files: list[Path] = []
    skip_dirs = {".git", "node_modules", "__pycache__"}

    def on_walk_error(err: OSError) -> None:
        target = err.filename or str(err)
        try:
            rel_err = Path(target).resolve().relative_to(root.resolve()).as_posix()
        except (OSError, ValueError):
            rel_err = str(target)
        problems.append(f"Incomplete scan — unable to read directory {rel_err}: {err.strerror or err}")

    for dirpath, dirnames, filenames in os.walk(
        root, topdown=True, followlinks=False, onerror=on_walk_error
    ):
        current = Path(dirpath)
        kept_dirs: list[str] = []
        for d in sorted(dirnames):
            if d in skip_dirs:
                continue
            full = current / d
            rel = full.relative_to(root).as_posix()
            if _is_link_or_junction(full):
                problems.append(f"Path redirection (symlink/junction) is not allowed: {rel}")
                continue
            kept_dirs.append(d)
        dirnames[:] = kept_dirs

        for f in sorted(filenames):
            full = current / f
            rel = full.relative_to(root).as_posix()
            if _is_link_or_junction(full):
                problems.append(f"Path redirection (symlink/junction) is not allowed: {rel}")
                continue
            if f.endswith(".md"):
                try:
                    local(root, rel)
                    md_files.append(full)
                except (OSError, ValueError) as exc:
                    problems.append(str(exc))

    return md_files


def audit(root: Path) -> list[str]:
    problems: list[str] = []

    # 1. Root cleanliness
    try:
        root_items = list(root.iterdir())
    except OSError as exc:
        return [f"Unable to list workspace root: {exc}"]

    for item in root_items:
        if _is_link_or_junction(item):
            problems.append(f"Path redirection (symlink/junction) is not allowed: {item.name}")
            continue
        if item.is_file() and item.name not in ALLOWED_ROOT_FILES:
            if item.name in OS_JUNK_FILES:
                continue
            problems.append(f"Unexpected file in root: {item.name}")

    # 2. Load catalog & agent profiles independently (Z36: continue independent checks if catalog fails)
    catalog: Catalog | None = None
    try:
        catalog = Catalog(root)
    except (OSError, UnicodeDecodeError, ValueError, TypeError) as exc:
        problems.append(str(exc))
        problems.append("Incomplete audit: catalog-dependent checks were skipped due to registry error.")

    try:
        load_agents(root)
    except (OSError, UnicodeDecodeError, ValueError, TypeError) as exc:
        problems.append(f"Invalid agent configuration: {exc}")

    def require(name: str, folder: bool = False) -> Path | None:
        try:
            p = local(root, name)
            exists = p.is_dir() if folder else p.is_file() and p.stat().st_size > 0
            if exists:
                return p
            problems.append(f"Missing or empty path: {name}")
        except (OSError, ValueError) as exc:
            problems.append(str(exc))
        return None

    def check_unregistered_children(rel: str, ignore=()):
        assert catalog is not None
        base = require(rel, folder=True)
        if not base:
            return
        try:
            entries = list(base.iterdir())
        except OSError as exc:
            problems.append(f"Unable to list {rel}: {exc}")
            return
        for sub in entries:
            if _is_link_or_junction(sub):
                problems.append(f"Path redirection (symlink/junction) is not allowed: {rel}/{sub.name}")
                continue
            if not sub.is_dir() or sub.name.startswith(".") or sub.name in ignore:
                continue
            child = f"{rel}/{sub.name}"
            if not any(under(key, child) for key in catalog.records):
                problems.append(f"Unregistered folder: {child}")

    # 3. Core files (independent of catalog)
    for name in REQUIRED_CORE_FILES:
        require(name)

    # 4. Root CLAUDE.md constraints (independent of catalog)
    raw_root_claude = _read_text_safe(root, "CLAUDE.md", problems)
    if raw_root_claude is not None:
        lines = raw_root_claude.splitlines()
        if len(lines) > 70:
            problems.append(f"Root CLAUDE.md exceeds 70 lines ({len(lines)})")
        for sec in ("## Role", "## Guardrails"):
            if sec not in raw_root_claude:
                problems.append(f"Root CLAUDE.md missing section '{sec}'")

    # 5-8. Catalog-dependent checks (environments, entries, aliases, disambiguations)
    if catalog is not None:
        for p in root_items:
            if _is_link_or_junction(p):
                continue
            if p.is_dir() and not p.name.startswith(".") and p.name not in (SYSTEM_DIRS | set(catalog.env)):
                problems.append(f"Unregistered root environment folder: {p.name}")

        for env in catalog.env:
            for file_name in ("AGENTS.md", "CLAUDE.md", "registry.md"):
                rel_path = f"{env}/{file_name}"
                p = require(rel_path)
                if p and file_name != "registry.md":
                    text = _read_text_safe(root, rel_path, problems)
                    if text is not None:
                        if len(text.splitlines()) > 70:
                            problems.append(f"{rel_path} exceeds 70 lines")
                        if "../AGENTS.md" not in text or "registry.md" not in text:
                            problems.append(f"Missing root/registry pointer in {rel_path}")
            check_unregistered_children(env, ignore=("skills",))

        for key, item in catalog.records.items():
            is_dir = item["type"] != "file"
            base = require(key, folder=is_dir)
            for guide in item["read"]:
                require(guide)
            if base and is_dir:
                # Z24: Check unregistered local guides for project, tool, AND client entries
                if item["type"] in ("tool", "project", "client"):
                    for guide in ("AGENTS.md", "CLAUDE.md"):
                        if (base / guide).is_file() and f"{key}/{guide}" not in item["read"]:
                            problems.append(f"Unregistered {item['type']} guide: {key}/{guide}")
                try:
                    if catalog.active(base) != key:
                        problems.append(f"Active folder mismatch for {key}")
                except (OSError, ValueError) as exc:
                    problems.append(str(exc))

        for word, path in catalog.aliases.items():
            try:
                got = catalog.route(word, root)
                if got.get("target") != path:
                    problems.append(
                        f"Alias routing mismatch: '{word}' -> expected {path}, got {got.get('target')}"
                    )
            except (OSError, ValueError) as exc:
                problems.append(str(exc))

        for word, targets in catalog.choices.items():
            try:
                if set(catalog.route(word, root).get("choices", [])) != set(targets):
                    problems.append(f"Disambiguation mismatch for '{word}'")
            except (OSError, ValueError) as exc:
                problems.append(str(exc))

    # 9. Safe Markdown traversal: UTF-8, no BOM, no obsolete XML compliance tags, no symlinks, no skipped dirs
    for md in _safe_walk_markdown(root, problems):
        rel = md.relative_to(root).as_posix()
        text = _read_text_safe(root, rel, problems)
        if text is None:
            continue
        if "/skills/" in f"/{rel}":
            if re.search(r"(?m)^\s*<(?:skills_loaded|compliance)>", text):
                problems.append(f"Obsolete XML compliance tag in {rel}")

    for name in (
        "CLAUDE.md",
        "skills/commands.md",
        "skills/anti-patterns.md",
        "skills/archive-task.md",
        "skills/method-karpati.md",
        "skills/eotod.md",
    ):
        if require(name) is None:
            continue
        content = _read_text_safe(root, name, problems)
        if content is not None:
            for link in re.findall(r"\./([\w./-]+\.(?:md|ps1|sh|json))\b", content):
                require(link)

    # 10. Verify template path consistency
    checks_text = _read_text_safe(root, "templates/checks.template.md", problems)
    if checks_text is not None and "использование только абсолютных путей" in checks_text:
        problems.append("templates/checks.template.md still demands absolute paths")

    # 11. Full handoff memory integrity (strictly read-only; verify_store checks every revision once — N05)
    try:
        problems.extend(loomroute_memory.verify_store(root))
    except (OSError, TimeoutError, ValueError) as exc:
        problems.append(str(exc))
    if catalog is not None:
        try:
            for meta in loomroute_memory.recent(root):
                if "error" in meta:
                    problems.append(meta["error"])
                    continue
                catalog.owner(meta["owner"])
        except (OSError, TimeoutError, ValueError) as exc:
            problems.append(str(exc))

    return list(dict.fromkeys(problems))


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    for item in sorted(ROOT.iterdir(), key=lambda p: p.name):
        if item.is_file() and item.name in OS_JUNK_FILES:
            print(f"  WARNING: OS metadata file in root (ignored by Git): {item.name}")
    errors = audit(ROOT)
    for error in errors:
        print("  ERROR:", error)
    if errors:
        sys.exit(1)
    current = Catalog(ROOT)
    agents = load_agents(ROOT)
    print(
        f"  OK: {len(current.env)} environments, {len(current.records)} entries, "
        f"{len(current.aliases)} aliases, {len(current.choices)} disambiguations, "
        f"{len(agents)} agent profiles"
    )
