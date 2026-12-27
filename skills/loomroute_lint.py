"""Universal LoomRoute workspace validator. Zero hardcoded user projects."""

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
    "CHANGELOG.md",
    "LICENSE",
    ".gitignore",
    ".gitattributes",
}

REQUIRED_CORE_FILES = (
    "AGENTS.md",
    "CLAUDE.md",
    "registry.md",
    "skills/loomroute.py",
    "skills/loomroute_memory.py",
    "skills/loomroute_lint.py",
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


def audit(root: Path) -> list[str]:
    problems: list[str] = []

    # 1. Root cleanliness
    for item in root.iterdir():
        if item.is_file() and item.name not in ALLOWED_ROOT_FILES:
            problems.append(f"Unexpected file in root: {item.name}")

    # 2. Load catalog & agent profiles
    try:
        catalog = Catalog(root)
    except (OSError, ValueError, TypeError) as exc:
        return problems + [str(exc)]

    try:
        load_agents(root)
    except (OSError, ValueError, TypeError) as exc:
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
        base = require(rel, folder=True)
        if not base:
            return
        for sub in base.iterdir():
            if not sub.is_dir() or sub.name.startswith(".") or sub.name in ignore:
                continue
            child = f"{rel}/{sub.name}"
            if not any(under(key, child) for key in catalog.records):
                problems.append(f"Unregistered folder: {child}")

    # 3. Root directories must be either system folders or registered environments
    for p in root.iterdir():
        if p.is_dir() and not p.name.startswith(".") and p.name not in (SYSTEM_DIRS | set(catalog.env)):
            problems.append(f"Unregistered root environment folder: {p.name}")

    # 4. Core files
    for name in REQUIRED_CORE_FILES:
        require(name)

    # 5. Root CLAUDE.md constraints
    root_claude = root / "CLAUDE.md"
    if root_claude.is_file():
        lines = root_claude.read_text(encoding="utf-8").splitlines()
        raw = "\n".join(lines)
        if len(lines) > 70:
            problems.append(f"Root CLAUDE.md exceeds 70 lines ({len(lines)})")
        for sec in ("## Role", "## Guardrails"):
            if sec not in raw:
                problems.append(f"Root CLAUDE.md missing section '{sec}'")

    # 6. Environments
    for env in catalog.env:
        for file_name in ("AGENTS.md", "CLAUDE.md", "registry.md"):
            p = require(f"{env}/{file_name}")
            if p and file_name != "registry.md":
                text = p.read_text(encoding="utf-8")
                if len(text.splitlines()) > 70:
                    problems.append(f"{env}/{file_name} exceeds 70 lines")
                if "../AGENTS.md" not in text or "registry.md" not in text:
                    problems.append(f"Missing root/registry pointer in {env}/{file_name}")
        check_unregistered_children(env, ignore=("skills",))

    # 7. Registered entries
    for key, item in catalog.records.items():
        is_dir = item["type"] != "file"
        base = require(key, folder=is_dir)
        for guide in item["read"]:
            require(guide)
        if base and is_dir:
            if item["type"] in ("tool", "project"):
                for guide in ("AGENTS.md", "CLAUDE.md"):
                    if (base / guide).is_file() and f"{key}/{guide}" not in item["read"]:
                        problems.append(f"Unregistered project guide: {key}/{guide}")
            try:
                if catalog.active(base) != key:
                    problems.append(f"Active folder mismatch for {key}")
            except (OSError, ValueError) as exc:
                problems.append(str(exc))

    # 8. Alias and disambiguation routing checks
    for word, path in catalog.aliases.items():
        try:
            got = catalog.route(word, root)
            if got.get("target") != path:
                problems.append(f"Alias routing mismatch: '{word}' -> expected {path}, got {got.get('target')}")
        except (OSError, ValueError) as exc:
            problems.append(str(exc))

    for word, targets in catalog.choices.items():
        if set(catalog.route(word, root).get("choices", [])) != set(targets):
            problems.append(f"Disambiguation mismatch for '{word}'")

    # 9. Markdown checks: relative links, no BOM, no obsolete XML compliance tags
    md_files = [
        p
        for p in root.rglob("*.md")
        if ".git" not in p.parts and "node_modules" not in p.parts
    ]
    for md in md_files:
        raw_bytes = md.read_bytes()
        if raw_bytes.startswith(b"\xef\xbb\xbf"):
            problems.append(f"UTF-8 BOM found in {md.relative_to(root).as_posix()}")
        try:
            text = raw_bytes.decode("utf-8")
        except UnicodeDecodeError:
            problems.append(f"Non-UTF-8 file: {md.relative_to(root).as_posix()}")
            continue
        rel = md.relative_to(root).as_posix()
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
        p = require(name)
        if p:
            content = p.read_text(encoding="utf-8")
            for link in re.findall(r"\./([\w./-]+\.(?:md|ps1|sh|json))\b", content):
                require(link)

    # 10. Verify template path consistency
    checks_tpl = root / "templates/checks.template.md"
    if checks_tpl.is_file() and "использование только абсолютных путей" in checks_tpl.read_text(encoding="utf-8"):
        problems.append("templates/checks.template.md still demands absolute paths")

    # 11. Handoff memory integrity (verify both summary.json and state.json)
    try:
        for meta in loomroute_memory.recent(root):
            owner = catalog.owner(meta["owner"])
            loomroute_memory.load(root, owner)
    except (OSError, ValueError) as exc:
        problems.append(str(exc))

    return list(dict.fromkeys(problems))


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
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
