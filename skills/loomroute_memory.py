"""Local, append-only cross-agent handoff memory. Nothing in a checkpoint grants authority."""

from datetime import datetime, timezone
import hashlib
import json
import ntpath
import os
from pathlib import Path
import re
import shutil
import stat
import uuid


_STORE = "individual/logs/Active_Projects/loomroute-v1"
_TEXT_FIELDS = ("agent", "done", "checked", "next")
_CONFLICT = "Stale revision. Run resume, inspect the latest state, and pass the current revision number."
_CORRUPT = "Corrupted LoomRoute checkpoint record. Inspect the handoff log before continuing."
_SECRET_NAME = re.compile(
    r"(?i)(^\.env(?:\.|$)|^\.git$|^\.ssh$|^\.aws$|^\.netrc$|^\.npmrc$|^id_(?:rsa|ed25519|ecdsa)"
    r"|(?:^|[-_.])(?:secret[s]?|credentials?|tokens?|passwords?|keys?)(?:[-_.]|$)|\.(?:pem|pfx|p12)$)"
)
_SECRET = re.compile(
    r"(?i)(?:\b(?:[\w-]*(?:password|passwd|token|secret|api[-_ ]?key)|authorization)"
    r"""["']?\s*[:=]\s*\S|\bbearer\s+\S+|://[^\s/]+:[^\s/]+@|-----BEGIN [^-]*PRIVATE KEY-----"""
    r"|\b(?:sk-|gh[pousr]_|github_pat_|AKIA|AIza)[\w-]{12,}|\beyJ[\w-]+\.[\w-]+\.[\w-]+"
    r"|\b(?:bot)?[0-9]{6,12}:[A-Za-z0-9_-]{30,})"
)


def _relative(value: str) -> str:
    if not isinstance(value, str) or not value:
        raise ValueError("A relative path is required.")
    parts = value.replace("\\", "/").split("/")
    if any(
        not p
        or ":" in p
        or p in (".", "..")
        or ntpath.isreserved(p)
        or _SECRET_NAME.search(p)
        or _SECRET.search(p)
        for p in parts
    ):
        raise ValueError("Invalid or sensitive file path.")
    return "/".join(parts)


def _check(path: Path, directory=True):
    info = path.lstat()
    if (
        stat.S_ISLNK(info.st_mode)
        or getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
        or not (
            stat.S_ISDIR(info.st_mode)
            if directory
            else stat.S_ISREG(info.st_mode) and info.st_nlink == 1
        )
    ):
        raise ValueError("Path must point directly to a regular folder or file inside the project.")


def _folder(root: Path, relative: str, create=False) -> Path:
    path = root
    _check(path)
    for part in Path(relative).parts:
        path /= part
        if create:
            path.mkdir(exist_ok=True)
        _check(path)
    return path


def _owner(root: Path, owner: str) -> str:
    if owner == ".":
        _check(root)
        return owner
    try:
        folder = _folder(root, _relative(owner))
    except FileNotFoundError:
        raise ValueError("Project folder not found.") from None
    return folder.resolve(strict=True).relative_to(root.resolve(strict=True)).as_posix()


def _key(owner: str) -> str:
    return hashlib.sha256(os.path.normcase(owner).encode("utf-8")).hexdigest()


def _digest(project: Path, relative: str) -> str:
    path = project / relative
    _folder(project, str(Path(relative).parent))
    _check(path, directory=False)
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def _text(value: str) -> str:
    if not isinstance(value, str) or not value.strip() or len(value) > 8192:
        raise ValueError("Expected non-empty text up to 8192 characters.")
    if _SECRET.search(value):
        raise ValueError("Potential secret or credential detected. Remove it before saving.")
    return value.strip()


def _agent(value: str) -> str:
    if not re.fullmatch(r"[\w .+-]{1,64}", _text(value)):
        raise ValueError("Provide a plain agent name in the 'agent' field.")
    return value.strip()


def _validate(data: dict) -> dict:
    if not isinstance(data, dict) or set(data).difference(
        _TEXT_FIELDS, ("revision", "files", "decisions", "blockers")
    ):
        raise ValueError("Unknown fields provided for checkpoint.")
    if type(data.get("revision")) is not int or data["revision"] < 0:
        raise ValueError("Provide the integer 'revision' from resume (use 0 for the first record).")
    result = {name: _text(data.get(name)) for name in _TEXT_FIELDS}
    result["agent"] = _agent(data["agent"])
    for field in ("decisions", "blockers"):
        values = data.get(field, [])
        result[field] = [_text(v) for v in values] if isinstance(values, list) else _text(values)
    files = data.get("files", [])
    if not isinstance(files, list):
        raise ValueError("Field 'files' must be a list of relative paths.")
    result["files"] = list(dict.fromkeys(_relative(f) for f in files))
    return result


def _latest(folder: Path) -> Path | None:
    versions = [item for item in folder.iterdir() if re.fullmatch("[0-9]{12}", item.name)]
    if not versions:
        return None
    latest = max(versions)
    if int(latest.name) != len(versions):
        raise ValueError(_CORRUPT)
    _check(latest)
    return latest


def _read_json(path: Path, expected: str | None = None) -> dict:
    try:
        _check(path, directory=False)
        if path.stat().st_size > 2_000_000:
            raise ValueError(_CORRUPT)
        raw = path.read_bytes()
        if expected is not None and hashlib.sha256(raw).hexdigest() != expected:
            raise ValueError(_CORRUPT)
        value = json.loads(raw)
        if not isinstance(value, dict):
            raise ValueError(_CORRUPT)
        return value
    except (FileNotFoundError, ValueError) as exc:
        raise ValueError(_CORRUPT) from exc


def _summary(version: Path) -> tuple[dict, str]:
    meta = _read_json(version / "summary.json")
    try:
        owner = meta["owner"]
        if owner != ".":
            _relative(owner)
        if (
            version.parent.name != _key(owner)
            or type(meta["revision"]) is not int
            or int(version.name) != meta["revision"]
        ):
            raise ValueError(_CORRUPT)
        stamp = datetime.fromisoformat(meta["updated"])
        if not re.fullmatch("[a-f0-9]{64}", meta["state_sha256"]):
            raise ValueError(_CORRUPT)
        return (
            dict(
                owner=owner,
                updated=stamp.isoformat(),
                revision=meta["revision"],
                agent=_agent(meta["agent"]),
            ),
            meta["state_sha256"],
        )
    except (KeyError, TypeError, ValueError) as exc:
        raise ValueError(_CORRUPT) from exc


def _read(folder: Path, owner: str) -> tuple[dict, dict]:
    version = _latest(folder)
    if version is None:
        return {"owner": owner, "revision": 0}, {}
    meta, checksum = _summary(version)
    body = _read_json(version / "state.json", checksum)
    hashes = body.pop("sha256", None)
    if meta["owner"] != owner or not isinstance(hashes, dict):
        raise ValueError(_CORRUPT)
    body = _validate(dict(body, revision=meta["revision"], agent=meta["agent"]))
    if set(hashes) != set(body["files"]) or any(
        not isinstance(h, str) or not re.fullmatch("[a-f0-9]{64}", h) for h in hashes.values()
    ):
        raise ValueError(_CORRUPT)
    return {**meta, **body}, hashes


def load(root: Path, owner: str) -> dict:
    """Read a single owner's latest checkpoint and detect tracked file changes."""
    owner = _owner(root, owner)
    try:
        folder = _folder(root, f"{_STORE}/{_key(owner)}")
    except FileNotFoundError:
        return {"owner": owner, "revision": 0, "changed": []}
    state, hashes = _read(folder, owner)
    changed = []
    for path, expected in hashes.items():
        try:
            if _digest(root / owner, path) == expected:
                continue
        except (OSError, ValueError):
            pass
        changed.append(path)
    return {**state, "changed": changed}


def recent(root: Path) -> list[dict]:
    """Return metadata for recent checkpoints without reading body text or tracked files."""
    try:
        base = _folder(root, _STORE)
    except FileNotFoundError:
        return []
    rows = []
    for folder in base.iterdir():
        if re.fullmatch("[a-f0-9]{64}", folder.name):
            _check(folder)
            if version := _latest(folder):
                rows.append(_summary(version)[0])
    return sorted(rows, key=lambda row: row["updated"], reverse=True)


def _write(path: Path, value: dict) -> str:
    blob = (json.dumps(value, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    if len(blob) > 2_000_000:
        raise ValueError("Keep checkpoint size under 2 MB.")
    with path.open("xb") as stream:
        stream.write(blob)
        stream.flush()
        os.fsync(stream.fileno())
    return hashlib.sha256(blob).hexdigest()


def save(root: Path, owner: str, data: dict) -> dict:
    """Publish a complete revision atomically while preserving parent ACL inheritance."""
    owner = _owner(root, owner)
    state = _validate(data)
    revision = data["revision"]
    folder = _folder(root, f"{_STORE}/{_key(owner)}", create=True)
    if _read(folder, owner)[0]["revision"] != revision:
        raise ValueError(_CONFLICT)
    try:
        state["sha256"] = {path: _digest(root / owner, path) for path in state["files"]}
    except FileNotFoundError:
        raise ValueError("Every path in 'files' must exist inside the project.") from None
    meta = dict(
        owner=owner,
        agent=state.pop("agent"),
        revision=revision + 1,
        updated=datetime.now(timezone.utc).isoformat(),
    )
    dest = folder / f"{revision + 1:012d}"
    staging = folder / f".tmp-{uuid.uuid4().hex}"
    primary = None
    created = False
    try:
        # Use standard mkdir() instead of tempfile.TemporaryDirectory (0o700)
        # so Windows preserves inherited NTFS permissions across agents/accounts.
        staging.mkdir()
        created = True
        ready = staging / "ready"
        ready.mkdir()
        checksum = _write(ready / "state.json", state)
        _write(ready / "summary.json", {**meta, "state_sha256": checksum})
        # Windows refuses rename onto an existing target; POSIX refuses non-empty target.
        try:
            ready.rename(dest)
        except OSError as exc:
            if dest.exists():
                raise ValueError(_CONFLICT) from exc
            raise
    except BaseException as exc:
        primary = exc
        raise
    finally:
        if created:
            try:
                shutil.rmtree(staging)
            except OSError as cleanup:
                message = f"Failed to remove staging folder {staging}: {cleanup}"
                if primary is not None:
                    primary.add_note(message)
                else:
                    raise OSError(
                        f"Revision {meta['revision']} was already saved. {message}. "
                        "Run resume before saving another checkpoint."
                    ) from cleanup
    return meta
