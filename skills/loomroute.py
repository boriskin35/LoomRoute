"""Universal LoomRoute router, cross-agent handoff, and agent registry CLI. Python 3.13+, stdlib only."""

import argparse
import json
import ntpath
import os
from pathlib import Path
import re
import shutil
import sys

ROOT = Path(__file__).resolve().parents[1]
EXCLUDED = {"product", "training", "template"}
TYPES = EXCLUDED | {"section", "file", "project", "client", "tool"}
SYSTEM_DIRS = {"skills", "templates", "archive", "docs"}
AGENT_NAME_RE = re.compile(r"^[a-z0-9][a-z0-9._-]{0,31}$")
AGENT_PROFILE_KEYS = {"label", "command", "args", "mode", "note"}
SUPPORTED_AGENT_SCHEMA = 1
MAX_STDIN_BYTES = 2_000_000

# Mirrors loomroute_memory._SECRET_NAME so incompatible project folder names fail at registration (Z23)
_MEMORY_RESERVED_SEGMENT = re.compile(
    r"(?i)(^\.env(?:\.|$)|^\.git$|^\.ssh$|^\.aws$|^\.netrc$|^\.npmrc$|^id_(?:rsa|ed25519|ecdsa)"
    r"|(?:^|[-_.])(?:secret[s]?|credentials?|tokens?|passwords?|keys?)(?:[-_.]|$)|\.(?:pem|pfx|p12)$)"
)

ROOT_HEADERS = {
    ("Environment", "Purpose", "Triggers"),
    ("Среда", "Назначение", "Общие слова"),
}
ENTRY_HEADERS = {
    ("Path", "Name", "Type", "Aliases", "Guides", "Status"),
    ("Путь", "Объект", "Тип", "Псевдонимы", "Инструкции", "Статус"),
}
REFINEMENT_HEADERS = {
    ("Parent", "Keywords", "Target"),
    ("Клиент", "Слова", "Цель"),
}
DISAMBIGUATION_HEADERS = {
    ("Keywords", "Choices"),
    ("Слова", "Варианты"),
}


def norm(value: str) -> str:
    return " ".join(value.casefold().replace("ё", "е").replace("\\", "/").split())


def _path_key(value: str) -> str:
    posix = value.replace("\\", "/")
    return posix.casefold() if os.name == "nt" else posix


def has(text: str, term: str) -> bool:
    return bool(re.search(r"(?<!\w)" + re.escape(norm(term)) + r"(?!\w)", text))


def split(cell: str) -> list[str]:
    return [s.strip() for s in cell.split(",") if s.strip() and s.strip() != "-"]


def _is_separator_cell(cell: str) -> bool:
    return bool(re.fullmatch(r":?-{3,}:?", cell))


def parse_tables(path: Path):
    """Parse Markdown tables outside fenced code blocks and HTML comments.

    Supports up to 3 leading spaces before '|' (Z17), enforces strict separator cells
    (':?-{3,}:?'), yields empty tables for header validation, and includes file/line context.
    """
    header: tuple[str, ...] | None = None
    header_lineno = 0
    has_separator = False
    rows: list[tuple[list[str], int]] = []
    in_fence = False
    in_comment = False

    def flush():
        nonlocal header, header_lineno, has_separator, rows
        if header is not None:
            if not has_separator:
                raise ValueError(f"{path}:{header_lineno} — expected Markdown table separator row")
            out = (header, header_lineno, rows)
            header = None
            header_lineno = 0
            has_separator = False
            rows = []
            return out
        return None

    try:
        lines = path.read_text(encoding="utf-8-sig").splitlines()
    except (OSError, UnicodeDecodeError) as exc:
        raise ValueError(f"{path}: unable to read UTF-8 registry ({exc})") from exc

    for lineno, raw in enumerate(lines, 1):
        stripped = raw.strip()

        if in_comment:
            if "-->" in stripped:
                in_comment = False
            if (tbl := flush()) is not None:
                yield tbl
            continue
        if stripped.startswith("<!--"):
            if "-->" not in stripped[4:]:
                in_comment = True
            if (tbl := flush()) is not None:
                yield tbl
            continue

        if stripped.startswith("```") or stripped.startswith("~~~"):
            in_fence = not in_fence
            if (tbl := flush()) is not None:
                yield tbl
            continue
        if in_fence:
            continue

        lstripped = raw.lstrip(" ")
        indent = len(raw) - len(lstripped)
        if not lstripped.startswith("|") or indent > 3:
            if (tbl := flush()) is not None:
                yield tbl
            continue

        cells = [s.strip() for s in lstripped.strip().strip("|").split("|")]
        if header is None:
            header = tuple(cells)
            header_lineno = lineno
            has_separator = False
            rows = []
        elif not has_separator:
            if len(cells) == len(header) and all(_is_separator_cell(s) for s in cells):
                has_separator = True
            else:
                raise ValueError(f"{path}:{lineno} — expected Markdown table separator row (e.g. |---|---|)")
        elif len(cells) != len(header) or not all(cells):
            raise ValueError(f"{path}:{lineno} — check table columns")
        else:
            rows.append((cells, lineno))

    if (tbl := flush()) is not None:
        yield tbl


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


def _resolve_guide(env: str, entry_path: str, guide: str, kind: str) -> str:
    if guide.startswith("./"):
        return f"{env}/{guide[2:]}"
    if kind == "file":
        parent = entry_path.rsplit("/", 1)[0]
        return f"{parent}/{guide}"
    return f"{entry_path}/{guide}"


def _json_loads_no_duplicates(raw_text: str, filename: str) -> object:
    """Parse JSON while rejecting duplicate object keys inside the same file (Z32)."""

    def check_pairs(pairs):
        obj = {}
        for k, v in pairs:
            if k in obj:
                raise ValueError(f"{filename}: duplicate JSON key {k!r}")
            obj[k] = v
        return obj

    return json.loads(raw_text, object_pairs_hook=check_pairs)


class Catalog:
    def __init__(self, root: Path):
        self.root = Path(root).resolve()
        self.env: dict[str, list[str]] = {}
        self.records: dict[str, dict] = {}
        self.aliases: dict[str, str] = {}
        self._explicit_aliases: set[str] = set()
        self._auto_aliases: set[str] = set()
        self._alias_source: dict[str, str] = {}
        self.rules: dict[str, list[tuple[list[str], str]]] = {}
        self.choices: dict[str, list[str]] = {}

        root_reg = local(self.root, "registry.md")
        root_local_reg = local(self.root, "registry.local.md")
        root_files = [root_reg] + ([root_local_reg] if root_local_reg.exists() else [])
        pending_refinements: list[tuple[str, str, list[str], str, Path, int]] = []
        pending_choices: list[tuple[str, list[str], list[str], Path, int]] = []

        import loomroute_memory

        # Pass 1: Read root registry (+ optional gitignored registry.local.md) and collect all environment tables (Z18, Z38)
        for reg_file in root_files:
            has_root_table = False
            for header, header_lineno, rows in parse_tables(reg_file):
                if header not in ROOT_HEADERS:
                    raise ValueError(
                        f"{reg_file}:{header_lineno} — root {reg_file.name} header must be "
                        "Environment | Purpose | Triggers"
                    )
                has_root_table = True
                for row, lineno in rows:
                    env, _label, hints = row
                    if not re.fullmatch(r"[a-z][a-z0-9_-]*", env) or env in self.env or env in SYSTEM_DIRS:
                        raise ValueError(f"{reg_file}:{lineno} — invalid environment name: {env}")
                    try:
                        loomroute_memory._relative(env)
                    except ValueError as exc:
                        raise ValueError(
                            f"{reg_file}:{lineno} — environment name '{env}' is reserved by handoff memory rules"
                        ) from exc
                    self.env[env] = [env] + split(hints)

                    env_registry = local(self.root, f"{env}/registry.md")
                    env_local_registry = local(self.root, f"{env}/registry.local.md")
                    env_files = [env_registry] + ([env_local_registry] if env_local_registry.exists() else [])
                    has_main_table = False
                    for env_file in env_files:
                        for env_header, env_hlineno, env_rows in parse_tables(env_file):
                            if env_header in ENTRY_HEADERS:
                                if env_file == env_registry:
                                    has_main_table = True
                                for cells, row_lineno in env_rows:
                                    self.register(env, *cells, source_loc=f"{env_file}:{row_lineno}")
                            elif env_header in REFINEMENT_HEADERS:
                                for cells, row_lineno in env_rows:
                                    parent, words, child = cells
                                    pending_refinements.append(
                                        (env, f"{env}/{parent}", split(words), f"{env}/{child}", env_file, row_lineno)
                                    )
                            elif env_header in DISAMBIGUATION_HEADERS:
                                for cells, row_lineno in env_rows:
                                    words, options = cells
                                    pending_choices.append(
                                        (env, split(words), [f"{env}/{o}" for o in split(options)], env_file, row_lineno)
                                    )
                            else:
                                raise ValueError(
                                    f"{env_file}:{env_hlineno} — unexpected table header {list(env_header)}"
                                )
                    if not has_main_table:
                        raise ValueError(
                            f"{env_registry} — missing main registry table (Path | Name | Type | Aliases | Guides | Status)"
                        )
            if reg_file == root_reg and not has_root_table:
                raise ValueError(f"{root_reg}:1 — missing main root registry table (Environment | Purpose | Triggers)")

        if not self.env:
            raise ValueError(f"{root_reg}: must register at least one environment.")

        # Pass 2: Enforce isolation for descendants/guides of product/training/template (Z25)
        isolated_paths = [p for p, rec in self.records.items() if rec["type"] in EXCLUDED]
        for path, rec in self.records.items():
            for iso in isolated_paths:
                if path != iso and path.startswith(iso + "/"):
                    raise ValueError(
                        f"Cannot register entry '{path}' inside isolated {self.records[iso]['type']} '{iso}'."
                    )
                for guide in rec["read"]:
                    if under(guide, iso):
                        raise ValueError(
                            f"Guide '{guide}' for '{path}' must not point inside isolated entry '{iso}'."
                        )

        # Pass 3: Apply refinements & disambiguations independent of table order (Z18)
        for _env, parent, words, target, reg_path, lineno in pending_refinements:
            if parent not in self.records:
                raise ValueError(f"{reg_path}:{lineno} — unknown refinement parent: {parent}")
            if target not in self.records or not target.startswith(parent + "/"):
                raise ValueError(f"{reg_path}:{lineno} — refinement target outside parent: {parent} -> {target}")
            self.rules.setdefault(parent, []).append((words, target))

        explicit_choice_words: set[str] = set()
        for _env, words, paths, reg_path, lineno in pending_choices:
            for w in words:
                nw = norm(w)
                if nw in explicit_choice_words:
                    raise ValueError(f"{reg_path}:{lineno} — duplicate disambiguation keyword: {w}")
                if nw in self.aliases:
                    raise ValueError(
                        f"{reg_path}:{lineno} — invalid disambiguation rule for '{w}': "
                        f"conflicts with alias for {self.aliases[nw]}"
                    )
                if len(set(paths)) < 2 or not all(p in self.records for p in paths):
                    raise ValueError(f"{reg_path}:{lineno} — invalid disambiguation rule for '{w}'")
                explicit_choice_words.add(nw)
                self.choices[nw] = paths

    def register(
        self,
        env: str,
        rel: str,
        label: str,
        kind: str,
        aliases: str,
        guides: str,
        state: str,
        *,
        source_loc: str = "",
    ):
        loc_prefix = f"{source_loc} — " if source_loc else ""
        path = f"{env}/{rel}"
        local(self.root, path)
        if path in self.records or kind not in TYPES or (kind in EXCLUDED and guides != "-"):
            raise ValueError(f"{loc_prefix}Invalid entry type, duplicate path, or guides on isolated entry: {path}")

        # Z23: Validate owner-capable directory path segments against handoff memory secret-name policy
        if kind != "file":
            for seg in path.split("/"):
                if _MEMORY_RESERVED_SEGMENT.search(seg):
                    raise ValueError(
                        f"{loc_prefix}Entry path '{path}' uses reserved sensitive segment '{seg}' "
                        "which is rejected by handoff memory. Rename the folder."
                    )

        resolved_guides = [_resolve_guide(env, path, g, kind) for g in split(guides)]
        for g in resolved_guides:
            local(self.root, g)
        self.records[path] = dict(
            type=kind,
            name=label,
            state=state,
            read=resolved_guides,
            loc=source_loc,
        )

        explicit_terms = split(aliases)
        auto_terms = [label, rel.rsplit("/", 1)[-1]] if kind not in ("section", "template") else []

        for term in explicit_terms:
            word = norm(term)
            if word in self.aliases and self.aliases[word] != path:
                prev_loc = self._alias_source.get(word, "")
                hint = f" (previously defined at {prev_loc})" if prev_loc else ""
                raise ValueError(
                    f"{loc_prefix}Duplicate alias '{word}' for {path} and {self.aliases[word]}{hint}"
                )
            self.aliases[word] = path
            self._explicit_aliases.add(word)
            self._auto_aliases.discard(word)
            self._alias_source[word] = source_loc or path

        for term in auto_terms:
            word = norm(term)
            if word in self.choices:
                if path not in self.choices[word]:
                    self.choices[word].append(path)
                continue
            existing = self.aliases.get(word)
            if existing is None:
                self.aliases[word] = path
                self._auto_aliases.add(word)
                self._alias_source[word] = source_loc or path
            elif existing != path:
                if word in self._auto_aliases:
                    del self.aliases[word]
                    self._auto_aliases.discard(word)
                    self.choices[word] = [existing, path]
                else:
                    prev_loc = self._alias_source.get(word, "")
                    hint = f" (previously defined at {prev_loc})" if prev_loc else ""
                    raise ValueError(
                        f"{loc_prefix}Duplicate alias '{word}' for {path} and {existing}{hint}"
                    )

    def target_owner(self, target: str) -> str:
        """Resolve the directory owner for any target (files inherit nearest registered parent directory)."""
        if target == ".":
            return "."
        item = self.records.get(target, {})
        if item.get("type") == "file":
            parents = [
                p
                for p in sorted(self.records, key=len, reverse=True)
                if p != target
                and target.startswith(p + "/")
                and self.records[p]["type"] != "file"
            ]
            return parents[0] if parents else target.split("/")[0]
        return target

    def owner(self, raw: str) -> str:
        if raw == ".":
            return raw
        raw = raw.replace("\\", "/")
        if raw not in self.records and raw not in self.env:
            raise ValueError(f"Unknown owner: {raw}")
        if raw in self.records and self.records[raw]["type"] == "file":
            suggested = self.target_owner(raw)
            raise ValueError(f"File entry cannot be an owner (use owner '{suggested}'): {raw}")
        if not local(self.root, raw).is_dir():
            raise ValueError(f"Owner folder does not exist: {raw}")
        return raw

    @staticmethod
    def in_scope(active: str | None, owner: str) -> bool:
        """Single source of truth for scope enforcement across route, launch, resume, and checkpoint."""
        if active is None:
            return False
        if active == ".":
            return True
        return under(owner, active)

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
        if len(parts) == 1 or (len(parts) > 1 and parts[1] == "skills"):
            return parts[0]
        rel_key = _path_key(rel)
        for key in sorted(self.records, key=len, reverse=True):
            if self.records[key]["type"] != "file" and under(rel_key, _path_key(key)):
                return key
        if any(
            self.records[p]["type"] == "file" and under(_path_key(p), rel_key)
            for p in self.records
        ):
            return parts[0]
        return None

    def _extract_explicit_paths(self, raw_query: str) -> tuple[list[str], list[str]]:
        """Extract explicit paths from raw query BEFORE casefolding, supporting quotes and Markdown backticks (Z21)."""
        record_by_key = {_path_key(p): p for p in self.records}
        env_by_key = {_path_key(e): e for e in self.env}

        candidates: list[str] = []
        # 1. Backtick-wrapped and quote-wrapped spans (may contain spaces)
        for m in re.finditer(r"""(`|["'])(.+?)\1""", raw_query):
            val = m.group(2).strip().replace("\\", "/")
            if "/" in val:
                candidates.append(val)
        remainder = re.sub(r"""(`|["'])(.+?)\1""", " ", raw_query)
        # 2. Unquoted whitespace-separated tokens
        for tok in remainder.split():
            cleaned = tok.strip(".,;:!?()[]<>\"'`").replace("\\", "/")
            if "/" in cleaned:
                candidates.append(cleaned)

        matched: list[str] = []
        unknown_envs: list[str] = []
        for cand in unique(candidates):
            norm_cand = cand.strip("/")
            if not norm_cand or "/" not in norm_cand:
                continue
            top = norm_cand.split("/", 1)[0]
            top_key = _path_key(top)
            if top_key not in env_by_key:
                continue
            ckey = _path_key(norm_cand)
            if ckey in record_by_key:
                matched.append(record_by_key[ckey])
            else:
                unknown_envs.append(env_by_key[top_key])

        explicit = [p for p in unique(matched) if not any(other.startswith(p + "/") for other in matched)]
        return explicit, unique(unknown_envs)

    def lookup(self, q: str) -> list[str]:
        """Return longest non-overlapping alias matches."""
        hits = []
        for term, path in self.aliases.items():
            for m in re.finditer(r"(?<!\w)" + re.escape(term) + r"(?!\w)", q):
                hits.append((m.start(), m.end(), path))
        hits.sort(key=lambda item: (-(item[1] - item[0]), item[0], item[2]))
        chosen: list[tuple[int, int, str]] = []
        for a, b, path in hits:
            if any(not (b <= x or y <= a) for x, y, _ in chosen):
                continue
            chosen.append((a, b, path))
        return unique(path for _, _, path in chosen)

    def describe(self, target: str, refs: list[str] | None = None) -> dict:
        env = target.split("/")[0]
        item = self.records.get(target, {})
        kind = item.get("type", "environment" if env != "." else "root")
        owner = self.target_owner(target)
        self.owner(owner)

        target_path = local(self.root, target) if target != "." else self.root
        if kind == "file":
            if not target_path.is_file():
                raise ValueError(f"Registered file target does not exist: {target}")
        elif not target_path.is_dir():
            raise ValueError(f"Target directory does not exist: {target}")

        read = [
            "AGENTS.md",
            "skills/anti-patterns.md",
            "skills/memory.md",
        ]
        prefs = self.root / "individual/01_Core_Context/communication-preferences.md"
        if prefs.is_file():
            read.append("individual/01_Core_Context/communication-preferences.md")

        # Z24: Environment AGENTS.md, CLAUDE.md, and registry.md are mandatory when routing into an environment
        if env != ".":
            for env_file in (f"{env}/AGENTS.md", f"{env}/CLAUDE.md", f"{env}/registry.md"):
                read.append(env_file)

        # Inherit registered guides from parent entries (outermost -> innermost)
        if target != ".":
            ancestors = [
                p
                for p in sorted(self.records, key=len)
                if p != target
                and target.startswith(p + "/")
                and self.records[p]["type"] not in EXCLUDED
            ]
            for anc in ancestors:
                read += self.records[anc].get("read", [])

        read += item.get("read", [])
        for f in read:
            if not local(self.root, f).is_file():
                raise ValueError(f"Missing guide file: {f}")

        return dict(
            status="selected",
            environment=env,
            owner=owner,
            target=target,
            kind=kind,
            state=item.get("state", ""),
            references=refs or [],
            read=unique(read),
            resume=["resume", owner],
        )

    @staticmethod
    def clarify(choices=(), *, message: str | None = None, refs: list[str] | None = None) -> dict:
        out = dict(
            status="clarify",
            owner=None,
            choices=sorted(set(choices)),
            message=message or "Please clarify the target environment or project before making changes.",
        )
        if refs:
            out["references"] = unique(refs)
        return out

    def _finalize(
        self,
        active: str,
        target: str,
        refs: list[str] | None = None,
        *,
        scope_message: str | None = None,
    ) -> dict:
        owner = self.target_owner(target)
        if not self.in_scope(active, owner):
            return self.clarify([target, active], message=scope_message, refs=refs)
        return self.describe(target, refs=refs)

    def _strip_explicit_paths(self, raw_query: str) -> str:
        """Remove explicit env/... path tokens before checking standalone environment triggers."""
        env_keys = {_path_key(e) for e in self.env}
        cleaned = re.sub(
            r"""(`|["'])(.+?)\1""",
            lambda m: " " if "/" in m.group(2).replace("\\", "/") and _path_key(m.group(2).replace("\\", "/").strip("/").split("/", 1)[0]) in env_keys else m.group(0),
            raw_query,
        )
        out_tokens = []
        for tok in cleaned.split():
            cand = tok.strip(".,;:!?()[]<>\"'`").replace("\\", "/").strip("/")
            if "/" in cand and _path_key(cand.split("/", 1)[0]) in env_keys:
                continue
            out_tokens.append(tok)
        return norm(" ".join(out_tokens))

    def route(self, query: str, cwd: Path) -> dict:
        q = norm(query)
        active = self.active(cwd)
        if not active:
            return self.clarify()

        hits = self.lookup(q)
        if active == "." and Path(cwd).resolve() != self.root and not q:
            return self._finalize(active, ".")

        # Quick note capture shortcut -> individual/inbox (Z22: resolve explicit paths in subject first)
        note = re.match(
            r"^(?:note\b|capture\s+note\b|save\s+(?:a\s+)?(?:note|idea|thought)\b|"
            r"заметка\s+(?:про|о|для)\b|(?:запиши|сохрани|добавь|запомни)\s+(?:себе\s+)?"
            r"(?:идею|мысль|мысли|заметку)\b)",
            q,
        )
        if note and q not in self.aliases and "individual/inbox" in self.records:
            # Extract raw subject preserving original case for explicit path resolution
            raw_note = re.match(
                r"^\s*(?:note\b|capture\s+note\b|save\s+(?:a\s+)?(?:note|idea|thought)\b|"
                r"заметка\s+(?:про|о|для)\b|(?:запиши|сохрани|добавь|запомни)\s+(?:себе\s+)?"
                r"(?:идею|мысль|мысли|заметку)\b)",
                query,
                flags=re.IGNORECASE,
            )
            raw_subject = query[raw_note.end() :].strip() if raw_note else ""
            subj_explicit, subj_unknown_envs = self._extract_explicit_paths(raw_subject)
            if subj_unknown_envs:
                return self.clarify(
                    subj_unknown_envs,
                    message="Note subject contains an unrecognized or wrong-cased path; clarify before saving.",
                )
            refs: list[str] = []
            if subj_explicit:
                refs = [p for p in subj_explicit if not p.startswith("individual/")]
            elif raw_subject:
                subj_hits = [p for p in self.lookup(norm(raw_subject)) if not p.startswith("individual/")]
                if subj_hits:
                    resolved = self.route(raw_subject, self.root)
                    if resolved.get("status") == "clarify":
                        return self.clarify(
                            resolved.get("choices", []),
                            message="Note subject matches multiple projects; clarify which project to reference.",
                        )
                    if resolved.get("target") in self.records and not resolved["target"].startswith("individual/"):
                        refs = [resolved["target"]]
                    else:
                        refs = subj_hits
            if not refs and active != "." and not active.startswith("individual"):
                refs = [active]
            return self._finalize(
                active,
                "individual/inbox",
                refs=refs,
                scope_message=(
                    "Quick note targets 'individual/inbox' outside the current scope. "
                    "Confirm switching to 'individual/inbox' or run from the LoomRoute root "
                    "to save the note with project references."
                ),
            )

        # Explicit path extraction BEFORE root-command shortcuts (Z21: unknown path beats generic 'loomroute')
        explicit, unknown_envs = self._extract_explicit_paths(query)
        if unknown_envs:
            return self.clarify(unknown_envs)

        if q in ("log", "logs") and "individual/logs" in self.records:
            return self._finalize(active, "individual/logs")

        # Root/system commands (Z26: align troubleshoot, anti-patterns, create-environment phrases)
        if not explicit and (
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
                "troubleshoot",
                "anti-patterns",
                "antipatterns",
            )
            or has(q, "skills/loomroute.py")
            or (
                not hits
                and (
                    has(q, "loomroute")
                    or has(q, "new environment")
                    or has(q, "create environment")
                    or has(q, "новая среда")
                    or has(q, "новую среду")
                    or has(q, "создай среду")
                )
            )
        ):
            return self._finalize(active, ".")

        if q in self.env and q not in self.aliases:
            return self._finalize(active, q)

        explicit_env = [e for e in self.env if q.startswith(e + "/") or q.startswith(e + " ")]

        # K08: Detect explicit environment names mentioned outside explicit paths (e.g. "individual work/one")
        q_without_paths = self._strip_explicit_paths(query)
        named_envs = [e for e in self.env if has(q_without_paths, e)]

        if explicit:
            extra = [h for h in hits if not any(under(p, h) or under(h, p) for p in explicit)]
            explicit_top_envs = {p.split("/")[0] for p in explicit}
            conflicting_envs = [e for e in named_envs if e not in explicit_top_envs]
            if extra or len(explicit) > 1 or conflicting_envs:
                return self.clarify(explicit + extra + conflicting_envs)
            hits = explicit
        elif explicit_env and q.startswith(explicit_env[0] + "/"):
            return self.clarify(explicit_env)

        # Per-keyword disambiguation groups (Z19: check EACH triggered keyword independently)
        ambiguous_groups = [options for w, options in self.choices.items() if has(q, w)]
        ambiguous = unique(p for group in ambiguous_groups for p in group)

        if named_envs and not explicit:
            outside = [p for p in hits if p.split("/")[0] not in named_envs]
            if outside:
                return self.clarify(named_envs + outside)

        # Z19: Every triggered disambiguation keyword must be compatible with hits
        if hits and ambiguous_groups:
            for group in ambiguous_groups:
                if not all(any(under(h, opt) for opt in group) for h in hits):
                    return self.clarify(unique(hits + ambiguous))

        # Refinement rules for matched parent entries (Z20: pick deepest matching parent; check explicit parent conflict)
        if hits:
            matched_parents = unique(
                parent
                for h in hits
                for parent in self.rules
                if under(h, parent)
            )
            deepest_parent = max(matched_parents, key=len) if matched_parents else None
            if deepest_parent is not None and all(under(h, deepest_parent) for h in hits):
                parent = deepest_parent
                sub = [p for p in hits if p != parent and p.startswith(parent + "/")]
                refinements = unique(
                    dest for words, dest in self.rules[parent] if any(has(q, w) for w in words)
                )
                if explicit and explicit == [parent] and refinements:
                    # Explicit parent path + child refinement keyword -> clarify both (Z20)
                    return self.clarify(unique([parent] + refinements))
                candidates = sub if explicit else unique(sub + refinements)
                if len(candidates) > 1:
                    return self.clarify(candidates)
                target = candidates[0] if candidates else parent
            elif len(hits) > 1:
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
        else:
            # K08: Check environment triggers BEFORE falling back to active folder
            is_continue = not q or q in ("continue", "resume", "продолжаем")
            env_matches = [] if is_continue else [
                env for env, words in self.env.items() if any(has(q, w) for w in words)
            ]
            active_env = active.split("/")[0] if active != "." else "."
            conflicting_env_matches = [e for e in env_matches if e != active_env]

            if active != "." and conflicting_env_matches:
                return self.clarify(unique(conflicting_env_matches + [active]))
            if active != "." and (active in self.records or is_continue):
                target = active
            else:
                if not env_matches and active in self.env:
                    env_matches = [active]
                if len(env_matches) != 1:
                    return self.clarify(env_matches or list(self.env))
                target = env_matches[0]

        return self._finalize(active, target)


# ---------------------------------------------------------------------------
# Multi-agent configuration & launcher support
# ---------------------------------------------------------------------------


def _validate_agent_file(raw: object, filename: str, *, require_non_empty: bool = False) -> dict:
    if not isinstance(raw, dict) or not isinstance(raw.get("agents"), dict):
        raise ValueError(f"{filename} must contain an 'agents' object.")
    if "schemaVersion" in raw:
        ver = raw["schemaVersion"]
        if type(ver) is not int or ver != SUPPORTED_AGENT_SCHEMA:
            raise ValueError(
                f"{filename}: unsupported schemaVersion {ver!r} (expected {SUPPORTED_AGENT_SCHEMA})."
            )
    if require_non_empty and not raw["agents"]:
        raise ValueError(f"{filename}: built-in 'agents' object must not be empty.")
    return raw["agents"]


def _validate_agent_profile(name: str, cfg: dict) -> dict:
    if not isinstance(name, str) or not AGENT_NAME_RE.fullmatch(name):
        raise ValueError(f"Invalid agent identifier: {name!r}")
    if not isinstance(cfg, dict):
        raise ValueError(f"Agent '{name}' profile must be a JSON object.")
    unknown = set(cfg) - AGENT_PROFILE_KEYS
    if unknown:
        raise ValueError(f"Agent '{name}' has unknown profile field(s): {sorted(unknown)}")
    command = cfg.get("command")
    args = cfg.get("args", [])
    mode = cfg.get("mode", "cli")
    if not isinstance(command, str) or not command.strip():
        raise ValueError(f"Agent '{name}' must define a non-empty string 'command'.")
    if not isinstance(args, list) or not all(isinstance(a, str) for a in args):
        raise ValueError(f"Agent '{name}' field 'args' must be a list of strings.")
    if mode not in ("cli", "manual"):
        raise ValueError(f"Agent '{name}' field 'mode' must be 'cli' or 'manual'.")
    if mode == "cli" and not any("{prompt}" in a for a in args):
        raise ValueError(
            f"Agent '{name}' in 'cli' mode must include '{{prompt}}' in 'args' "
            "(use mode 'manual' if the CLI does not accept an initial prompt)."
        )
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
    base_agents = _validate_agent_file(
        _json_loads_no_duplicates(base_path.read_text(encoding="utf-8-sig"), "skills/agents.json"),
        "skills/agents.json",
        require_non_empty=True,
    )
    merged: dict[str, dict] = {}
    for name, cfg in base_agents.items():
        profile = _validate_agent_profile(name, cfg)
        profile["source"] = "built-in"
        merged[name] = profile

    local_path = root / "skills/agents.local.json"
    if local_path.exists():
        local(root, "skills/agents.local.json")
        extra_agents = _validate_agent_file(
            _json_loads_no_duplicates(
                local_path.read_text(encoding="utf-8-sig"), "skills/agents.local.json"
            ),
            "skills/agents.local.json",
        )
        for name, cfg in extra_agents.items():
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
    """Build a read-only launch plan for start.ps1 / start.sh or universal prompt printing."""
    catalog = Catalog(root)
    resolved_cwd = Path(cwd).resolve()
    active = catalog.active(resolved_cwd)
    if active is None:
        raise ValueError(
            "Current folder is outside LoomRoute or unregistered. "
            "Register it in its environment's registry.md or run from the LoomRoute root."
        )

    # Z24: Verify mandatory guides exist for the active owner before building a launch plan
    catalog.describe(active)

    owner = active
    import loomroute_memory

    state = loomroute_memory.load(catalog.root, owner, recover=False)
    revision = state["revision"]
    changed = state.get("changed", [])

    entry = str(catalog.root / "AGENTS.md")
    router = str(catalog.root / "skills" / "loomroute.py")
    py_exe = sys.executable or "python"
    if owner == ".":
        prompt = (
            f"LoomRoute. Read {entry} first. You are at the LoomRoute root (owner '.'). "
            f'Use `"{py_exe}" -B -X utf8 "{router}" route "<task>"` when the user gives a task, '
            "or `resume '.'` for root workspace work. Report the scope briefly and wait for instructions. "
            "Read-only until asked."
        )
    else:
        prompt = (
            f"LoomRoute. Read {entry} first. Resolve the current folder via "
            f'`"{py_exe}" -B -X utf8 "{router}" route`. Run `resume` for the selected owner. '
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
    if not catalog.in_scope(active, owner):
        raise ValueError("Switching to another owner requires routing from the LoomRoute root.")

    import loomroute_memory

    if args.command == "resume":
        return loomroute_memory.load(root, owner)
    raw = sys.stdin.buffer.read(MAX_STDIN_BYTES + 1)
    if len(raw) > MAX_STDIN_BYTES:
        raise ValueError("Checkpoint input exceeds 2 MB limit.")
    data = json.loads(raw.decode("utf-8-sig"))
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
    except (OSError, TimeoutError, ValueError, TypeError) as exc:
        error = {"error": str(exc)}
        if notes := getattr(exc, "__notes__", None):
            error["details"] = notes
        print(json.dumps(error, ensure_ascii=False))
        return 1
    print(json.dumps(answer, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
