"""Universal LoomRoute router, cross-agent handoff, and agent registry CLI. Python 3.13+, stdlib only."""

import argparse
import json
import ntpath
from pathlib import Path
import re
import shutil
import sys

ROOT = Path(__file__).resolve().parents[1]
EXCLUDED = {"product", "training", "template"}
TYPES = EXCLUDED | {"section", "file", "project", "client", "tool"}
SYSTEM_DIRS = {"skills", "templates", "archive", "docs"}
AGENT_NAME_RE = re.compile(r"^[a-z0-9][a-z0-9._-]{0,31}$")


def norm(value: str) -> str:
    return " ".join(value.casefold().replace("ё", "е").replace("\\", "/").split())


def has(text: str, term: str) -> bool:
    return bool(re.search(r"(?<!\w)" + re.escape(norm(term)) + r"(?!\w)", text))


def split(cell: str) -> list[str]:
    return [s.strip() for s in cell.split(",") if s.strip() and s.strip() != "-"]


def tables(path: Path):
    header = None
    for lineno, line in enumerate(path.read_text(encoding="utf-8-sig").splitlines(), 1):
        if not line.startswith("|"):
            header = None
            continue
        cells = [s.strip() for s in line.strip().strip("|").split("|")]
        if header is None:
            header = cells
        elif all(re.fullmatch("[-:]+", s) for s in cells):
            continue
        elif len(cells) != len(header) or not all(cells):
            raise ValueError(f"{path}:{lineno} — check table columns")
        else:
            yield header[0], cells


def local(root: Path, relative: str) -> Path:
    """Reject absolute, drive-relative, and indirect paths including symlinks and junctions."""
    current = root
    for part in relative.split("/"):
        if not part or part in (".", "..") or ":" in part or ntpath.isreserved(part):
            raise ValueError(f"Invalid path: {relative}")
        current /= part
        if current.is_symlink() or (hasattr(current, "is_junction") and current.is_junction()):
            raise ValueError(f"Path redirection is not allowed: {relative}")
    if not current.resolve().is_relative_to(root):
        raise ValueError(f"Path escapes workspace root: {relative}")
    return current


def under(path: str, parent: str) -> bool:
    return path == parent or path.startswith(parent + "/")


def unique(items) -> list:
    return list(dict.fromkeys(items))


def _resolve_guide(env: str, entry_path: str, guide: str) -> str:
    if guide.startswith("./"):
        return f"{env}/{guide[2:]}"
    return f"{entry_path}/{guide}"


class Catalog:
    def __init__(self, root: Path):
        self.root = Path(root).resolve()
        self.env: dict[str, list[str]] = {}
        self.records: dict[str, dict] = {}
        self.aliases: dict[str, str] = {}
        self.rules: dict[str, list[tuple[list[str], str]]] = {}
        self.choices: dict[str, list[str]] = {}

        for key, row in tables(local(self.root, "registry.md")):
            if key not in ("Environment", "Среда"):
                raise ValueError(f"Unexpected root registry table header: {key}")
            if len(row) != 3:
                raise ValueError("Root registry.md must have 3 columns: Environment | Purpose | Triggers")
            env, _label, hints = row
            if not re.fullmatch(r"[a-z][a-z0-9_-]*", env) or env in self.env or env in SYSTEM_DIRS:
                raise ValueError(f"Invalid environment name: {env}")
            self.env[env] = [env] + split(hints)

            env_registry = local(self.root, f"{env}/registry.md")
            for kind, cells in tables(env_registry):
                if kind in ("Parent", "Клиент"):
                    parent, words, child = cells
                    self.rules.setdefault(f"{env}/{parent}", []).append((split(words), f"{env}/{child}"))
                elif kind in ("Keywords", "Слова"):
                    words, options = cells
                    for w in split(words):
                        if norm(w) in self.choices:
                            raise ValueError(f"Duplicate disambiguation keyword: {w}")
                        self.choices[norm(w)] = [f"{env}/{o}" for o in split(options)]
                elif kind in ("Path", "Путь"):
                    self.register(env, *cells)
                else:
                    raise ValueError(f"Unknown table '{kind}' in {env}/registry.md")

        for parent, rules in self.rules.items():
            if parent not in self.records:
                raise ValueError(f"Unknown refinement parent: {parent}")
            for _, target in rules:
                if target not in self.records or not target.startswith(parent + "/"):
                    raise ValueError(f"Refinement target outside parent: {parent} -> {target}")

        for word, paths in self.choices.items():
            if word in self.aliases or len(set(paths)) < 2 or not all(p in self.records for p in paths):
                raise ValueError(f"Invalid disambiguation rule for '{word}'")

    def register(self, env: str, rel: str, label: str, kind: str, aliases: str, guides: str, state: str):
        path = f"{env}/{rel}"
        local(self.root, path)
        if path in self.records or kind not in TYPES or (kind in EXCLUDED and guides != "-"):
            raise ValueError(f"Invalid entry type, duplicate path, or guides on isolated entry: {path}")
        resolved_guides = [_resolve_guide(env, path, g) for g in split(guides)]
        for g in resolved_guides:
            local(self.root, g)
        self.records[path] = dict(
            type=kind,
            name=label,
            state=state,
            read=resolved_guides,
        )
        terms = split(aliases)
        if kind not in ("section", "template"):
            terms += [label, rel.rsplit("/", 1)[-1]]
        for term in terms:
            word = norm(term)
            if self.aliases.setdefault(word, path) != path:
                raise ValueError(f"Duplicate alias '{word}' for {path} and {self.aliases[word]}")

    def owner(self, raw: str) -> str:
        if raw == ".":
            return raw
        raw = raw.replace("\\", "/")
        if raw not in self.records and raw not in self.env:
            raise ValueError(f"Unknown owner: {raw}")
        if not local(self.root, raw).is_dir():
            raise ValueError(f"Owner folder does not exist: {raw}")
        return raw

    def active(self, cwd: Path) -> str | None:
        resolved = Path(cwd).resolve()
        if not resolved.is_relative_to(self.root):
            return None
        rel = resolved.relative_to(self.root).as_posix()
        parts = rel.split("/")
        if rel == "." or parts[0] in ("skills", "templates", "docs"):
            return "."
        if parts[0] not in self.env or ".git" in parts or "node_modules" in parts:
            return None
        if len(parts) > 1 and parts[1] == "skills":
            return parts[0]
        for key in sorted(self.records, key=len, reverse=True):
            if under(norm(rel), norm(key)):
                return key
        children = [p for p in self.records if under(norm(p), norm(rel))]
        if len(parts) > 1 and len(children) == 1:
            return children[0]
        return parts[0]

    def lookup(self, q: str) -> list[str]:
        """Return longest non-overlapping alias matches."""
        hits = []
        for term, path in self.aliases.items():
            for m in re.finditer(r"(?<!\w)" + re.escape(term) + r"(?!\w)", q):
                hits.append((m.start(), m.end(), path))
        return unique(
            p for a, b, p in hits if not any(x <= a and b <= y and (x, y) != (a, b) for x, y, _ in hits)
        )

    def describe(self, target: str, refs: list[str] | None = None) -> dict:
        env = target.split("/")[0]
        item = self.records.get(target, {})
        owner = env if item.get("type") == "file" else target
        self.owner(owner)
        if not (self.root / target).exists():
            raise ValueError(f"Target does not exist: {target}")

        read = [
            "AGENTS.md",
            "skills/anti-patterns.md",
            "skills/memory.md",
        ]
        prefs = self.root / "individual/01_Core_Context/communication-preferences.md"
        if prefs.is_file():
            read.append("individual/01_Core_Context/communication-preferences.md")

        if env != ".":
            for env_file in (f"{env}/AGENTS.md", f"{env}/CLAUDE.md", f"{env}/registry.md"):
                if (self.root / env_file).is_file():
                    read.append(env_file)

        read += item.get("read", [])
        for f in read:
            if not local(self.root, f).is_file():
                raise ValueError(f"Missing guide file: {f}")

        return dict(
            status="selected",
            environment=env,
            owner=owner,
            target=target,
            kind=item.get("type", "environment" if env != "." else "root"),
            state=item.get("state", ""),
            references=refs or [],
            read=unique(read),
            resume=["resume", owner],
        )

    @staticmethod
    def clarify(choices=()) -> dict:
        return dict(
            status="clarify",
            owner=None,
            choices=sorted(set(choices)),
            message="Please clarify the target environment or project before making changes.",
        )

    def route(self, query: str, cwd: Path) -> dict:
        q = norm(query)
        active = self.active(cwd)
        if not active:
            return self.clarify()

        hits = self.lookup(q)
        if active == "." and Path(cwd).resolve() != self.root and not hits:
            return self.describe(".")

        # Quick note capture shortcut -> individual/inbox (when present)
        note = re.match(
            r"^(?:note\b|capture\s+note\b|save\s+(?:a\s+)?(?:note|idea|thought)\b|"
            r"заметка\s+(?:про|о|для)\b|(?:запиши|сохрани|добавь|запомни)\s+(?:себе\s+)?"
            r"(?:идею|мысль|мысли|заметку)\b)",
            q,
        )
        if note and q not in self.aliases and "individual/inbox" in self.records:
            subject = q[note.end() :].strip()
            refs = [p for p in hits if not p.startswith("individual/")]
            if refs and subject:
                resolved = self.route(subject, self.root)
                if resolved.get("target") in self.records:
                    refs = [resolved["target"]]
            return self.describe("individual/inbox", refs=refs)

        if q in ("log", "logs") and "individual/logs" in self.records:
            return self.describe("individual/logs")

        if (
            q
            in (
                "loomroute",
                "new env",
                "new environment",
                "create environment",
                "create env",
                "новая среда",
                "создай среду",
                "env",
                "environment",
                "lint",
                "audit",
                "help",
            )
            or has(q, "skills/loomroute.py")
            or (has(q, "loomroute") and not hits)
        ):
            return self.describe(".")

        if q in self.env and q not in self.aliases:
            return self.describe(q)

        # Explicit path mentions
        paths = [p for p in self.records if has(q, p)]
        explicit = [p for p in paths if not any(other.startswith(p + "/") for other in paths)]
        explicit_env = [e for e in self.env if q.startswith(e + "/") or q.startswith(e + " ")]

        if explicit:
            extra = [h for h in hits if not any(under(p, h) or under(h, p) for p in explicit)]
            if extra or len(explicit) > 1:
                return self.clarify(explicit + extra)
            hits = explicit
        elif explicit_env and q.startswith(explicit_env[0] + "/"):
            return self.clarify(explicit_env)

        # Ambiguous keywords from registry disambiguation tables
        ambiguous = unique(p for w, options in self.choices.items() if has(q, w) for p in options)

        if explicit_env and not explicit:
            outside = [p for p in hits if p.split("/")[0] not in explicit_env]
            if outside:
                return self.clarify(explicit_env + outside)

        # Refinement rules for matched parent entries (whether parent or child alias matched)
        if hits:
            matched_parents = unique(
                parent
                for h in hits
                for parent in self.rules
                if under(h, parent)
            )
            if len(matched_parents) == 1 and all(under(h, matched_parents[0]) for h in hits):
                parent = matched_parents[0]
                sub = [p for p in hits if p != parent and p.startswith(parent + "/")]
                refinements = unique(
                    dest for words, dest in self.rules[parent] if any(has(q, w) for w in words)
                )
                candidates = sub if explicit else unique(sub + refinements)
                if len(candidates) > 1:
                    return self.clarify(candidates)
                target = candidates[0] if candidates else parent
            elif len(hits) > 1:
                # If one hit is a direct child of another hit, prefer the more specific child
                specific = [p for p in hits if not any(other != p and other.startswith(p + "/") for other in hits)]
                if len(specific) == 1:
                    target = specific[0]
                else:
                    return self.clarify(specific)
            else:
                target = hits[0]
        elif ambiguous:
            if active not in ambiguous:
                return self.clarify(ambiguous)
            target = active
        elif active != "." and (active in self.records or not q or q in ("continue", "resume", "продолжаем")):
            target = active
        else:
            matches = [env for env, words in self.env.items() if any(has(q, w) for w in words)]
            if not matches and active in self.env:
                matches = [active]
            if len(matches) != 1:
                return self.clarify(matches or list(self.env))
            target = matches[0]

        if active != "." and not under(target, active) and not under(active, target):
            return self.clarify([target, active])

        return self.describe(target)


# ---------------------------------------------------------------------------
# Multi-agent configuration & launcher support
# ---------------------------------------------------------------------------


def _validate_agent_profile(name: str, cfg: dict) -> dict:
    if not isinstance(name, str) or not AGENT_NAME_RE.fullmatch(name):
        raise ValueError(f"Invalid agent identifier: {name!r}")
    if not isinstance(cfg, dict):
        raise ValueError(f"Agent '{name}' profile must be a JSON object.")
    command = cfg.get("command")
    args = cfg.get("args", [])
    mode = cfg.get("mode", "cli")
    if not isinstance(command, str) or not command.strip():
        raise ValueError(f"Agent '{name}' must define a non-empty string 'command'.")
    if not isinstance(args, list) or not all(isinstance(a, str) for a in args):
        raise ValueError(f"Agent '{name}' field 'args' must be a list of strings.")
    if mode not in ("cli", "manual"):
        raise ValueError(f"Agent '{name}' field 'mode' must be 'cli' or 'manual'.")
    label = cfg.get("label", name)
    note = cfg.get("note", "")
    if not isinstance(label, str) or not isinstance(note, str):
        raise ValueError(f"Agent '{name}' label and note must be strings.")
    return {
        "name": name,
        "label": label.strip() or name,
        "command": command.strip(),
        "args": args,
        "mode": mode,
        "note": note.strip(),
    }


def load_agents(root: Path) -> dict[str, dict]:
    """Load built-in skills/agents.json merged with optional user skills/agents.local.json."""
    base_path = local(root, "skills/agents.json")
    raw = json.loads(base_path.read_text(encoding="utf-8-sig"))
    if not isinstance(raw, dict) or not isinstance(raw.get("agents"), dict):
        raise ValueError("skills/agents.json must contain an 'agents' object.")
    merged: dict[str, dict] = {}
    for name, cfg in raw["agents"].items():
        profile = _validate_agent_profile(name, cfg)
        profile["source"] = "built-in"
        merged[name] = profile

    local_path = root / "skills/agents.local.json"
    if local_path.exists():
        local(root, "skills/agents.local.json")
        extra = json.loads(local_path.read_text(encoding="utf-8-sig"))
        if not isinstance(extra, dict) or not isinstance(extra.get("agents"), dict):
            raise ValueError("skills/agents.local.json must contain an 'agents' object.")
        for name, cfg in extra["agents"].items():
            profile = _validate_agent_profile(name, cfg)
            profile["source"] = "local"
            merged[name] = profile

    return merged


def list_agents(root: Path) -> list[dict]:
    profiles = load_agents(root)
    rows = []
    for name in sorted(profiles):
        p = profiles[name]
        exe = shutil.which(p["command"])
        rows.append(
            {
                "name": p["name"],
                "label": p["label"],
                "command": p["command"],
                "mode": p["mode"],
                "source": p["source"],
                "installed": bool(exe),
                "executable": exe,
                "note": p["note"],
            }
        )
    return rows


def plan_launch(root: Path, cwd: Path, agent_name: str | None = None) -> dict:
    """Build a launch plan for start.ps1 / start.sh or universal prompt printing."""
    catalog = Catalog(root)
    route = catalog.route("", cwd)
    resolved_cwd = Path(cwd).resolve()
    if route["status"] == "clarify" and resolved_cwd != catalog.root:
        raise ValueError(
            "Current folder is outside LoomRoute or unregistered. "
            "Register it in its environment's registry.md or run from the LoomRoute root."
        )

    owner = route.get("owner") or "."
    import loomroute_memory

    state = loomroute_memory.load(catalog.root, owner)
    revision = state["revision"]
    changed = state.get("changed", [])

    entry = str(catalog.root / "AGENTS.md")
    router = str(catalog.root / "skills" / "loomroute.py")
    prompt = (
        f"LoomRoute. Read {entry} first. Resolve the current folder via "
        f"`python -B -X utf8 \"{router}\" route`. Run `resume` for the selected owner. "
        "Report the scope briefly and wait for instructions. Read-only until asked."
    )

    result = {
        "owner": owner,
        "revision": revision,
        "changed": changed,
        "folder": str(resolved_cwd),
        "entry": entry,
        "router": router,
        "prompt": prompt,
    }

    if agent_name is not None:
        profiles = load_agents(catalog.root)
        key = agent_name.strip().lower()
        if key not in profiles:
            known = ", ".join(sorted(profiles))
            raise ValueError(
                f"Unknown agent '{agent_name}'. Configured agents: {known}. "
                "Add custom CLI agents in skills/agents.local.json."
            )
        profile = profiles[key]
        exe = shutil.which(profile["command"])
        arguments = [a.replace("{prompt}", prompt) for a in profile["args"]]
        result.update(
            {
                "agent": profile["name"],
                "label": profile["label"],
                "command": profile["command"],
                "mode": profile["mode"],
                "source": profile["source"],
                "installed": bool(exe),
                "executable": exe,
                "arguments": arguments,
                "note": profile["note"],
            }
        )

    return result


def run(root: Path, args):
    if args.command == "agents":
        return list_agents(root)
    if args.command == "launch":
        return plan_launch(root, Path.cwd(), None if args.print_prompt else args.agent)

    catalog = Catalog(root)
    if args.command == "route":
        return catalog.route(args.query, Path.cwd())
    if args.command == "recent":
        import loomroute_memory

        return loomroute_memory.recent(root)

    owner = catalog.owner(args.owner)
    active = catalog.active(Path.cwd())
    if active is None or (
        active != "."
        and not under(owner, active)
        and not (active.startswith("individual/") and owner.startswith("individual/"))
    ):
        raise ValueError("Switching to another owner requires routing from the LoomRoute root.")

    import loomroute_memory

    if args.command == "resume":
        return loomroute_memory.load(root, owner)
    data = json.loads(sys.stdin.buffer.read().decode("utf-8-sig"))
    if not isinstance(data, dict):
        raise ValueError("Checkpoint input must be a JSON object.")
    return loomroute_memory.save(root, owner, data)


def main() -> int:
    parser = argparse.ArgumentParser(description="LoomRoute — universal routing, memory, and agent CLI")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("route").add_argument("query", nargs="?", default="")
    commands.add_parser("recent")
    commands.add_parser("agents")
    launch_p = commands.add_parser("launch")
    launch_p.add_argument("agent", nargs="?", default=None)
    launch_p.add_argument("--print", dest="print_prompt", action="store_true")
    for name in ("checkpoint", "resume"):
        p = commands.add_parser(name)
        p.add_argument("owner")

    args = parser.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")
    try:
        answer = run(ROOT, args)
    except (OSError, ValueError, TypeError) as exc:
        error = {"error": str(exc)}
        if notes := getattr(exc, "__notes__", None):
            error["details"] = notes
        print(json.dumps(error, ensure_ascii=False))
        return 1
    print(json.dumps(answer, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
