"""Local, append-only cross-agent handoff memory. Nothing in a checkpoint grants authority.

Storage layout under individual/logs/Active_Projects/loomroute-v1/:
  _heads/<owner_key>.head  - per-owner bounded head pointer (atomic tmp + fsync + replace)
  _heads/<owner_key>.txn   - temporary write-ahead transaction marker during save()
  _heads/<owner_key>.lock  - per-owner OS-locked file (fcntl.flock / msvcrt.locking)
  <owner_key>/<12-digit>/  - immutable append-only revisions (summary.json + state.json)
"""

from contextlib import contextmanager
from datetime import datetime, timezone
import hashlib
import json
import ntpath
import os
from pathlib import Path
import re
import shutil
import stat
import threading
import time
import uuid

if os.name == "nt":
    import msvcrt
else:
    import fcntl


_STORE = "individual/logs/Active_Projects/loomroute-v1"
_HEADS_DIR = "_heads"
_LEGACY_HEADS = ".heads.jsonl"
_SCHEMA_VERSION = 2
_LOCK_TIMEOUT_SEC = 5.0
_READ_RETRY_COUNT = 8
_TEXT_FIELDS = ("agent", "done", "checked", "next")
_CONFLICT = "Stale revision. Run resume, inspect the latest state, and pass the current revision number."
_CORRUPT = "Corrupted LoomRoute checkpoint record. Inspect the handoff log before continuing."
_KEY_RE = re.compile(r"^[a-f0-9]{64}$")
_REV_RE = re.compile(r"^[0-9]{12}$")
_SECRET_NAME = re.compile(
    r"(?i)(^\.env(?:\.|$)|^\.git$|^\.ssh$|^\.aws$|^\.netrc$|^\.npmrc$|^id_(?:rsa|ed25519|ecdsa)"
    r"|(?:^|[-_.])(?:secret[s]?|credentials?|tokens?|passwords?|keys?)(?:[-_.]|$)|\.(?:pem|pfx|p12)$)"
)
_SECRET = re.compile(
    r"(?i)(?:\b(?:[\w-]*(?:password|passwd|secret|api[-_ ]?key)|authorization)"
    r"""["']?\s*[:=]\s*\S|\b[\w-]*token["']?\s*=\s*\S"""
    r"""|\b[\w-]*token["']?\s*:\s*(?:["'][^"']+["']|\S*(?:\d|[_.-])\S*|\S{16,})"""
    r"""|\bbearer\s+\S+|://[^\s/]+:[^\s/]+@|-----BEGIN [^-]*PRIVATE KEY-----"""
    r"|\b(?:sk-|gh[pousr]_|github_pat_|AKIA|AIza)[\w-]{12,}|\beyJ[\w-]+\.[\w-]+\.[\w-]+"
    r"|\b(?:bot)?[0-9]{6,12}:[A-Za-z0-9_-]{30,})"
)

# Per-key in-process locks to complement OS kernel file locks across threads in one process
_THREAD_LOCKS_GUARD = threading.Lock()
_THREAD_LOCKS: dict[str, threading.RLock] = {}


def _get_thread_lock(lock_id: str) -> threading.RLock:
    with _THREAD_LOCKS_GUARD:
        lock = _THREAD_LOCKS.get(lock_id)
        if lock is None:
            lock = threading.RLock()
            _THREAD_LOCKS[lock_id] = lock
        return lock


def _fsync_dir(path: Path) -> None:
    """Best-effort directory fsync on POSIX platforms that support it."""
    if os.name == "nt":
        return
    flags = getattr(os, "O_RDONLY", 0) | getattr(os, "O_DIRECTORY", 0)
    try:
        fd = os.open(path, flags)
    except OSError:
        return
    try:
        os.fsync(fd)
    except OSError:
        pass
    finally:
        os.close(fd)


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
    """Canonical cross-platform owner key (always POSIX slashes, preserving case)."""
    canonical = owner.replace("\\", "/")
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _legacy_win_key(owner: str) -> str:
    """Pre-v2.0.3 Windows key derived from ntpath.normcase (backslashes + lowercase)."""
    win_norm = owner.replace("/", "\\").lower()
    return hashlib.sha256(win_norm.encode("utf-8")).hexdigest()


def _valid_keys(owner: str) -> set[str]:
    return {_key(owner), _legacy_win_key(owner)}


def _has_key_data(base: Path, k: str, legacy_heads: dict[str, dict] | None = None) -> bool:
    if (base / k).exists():
        return True
    hdir = base / _HEADS_DIR
    if hdir.is_dir() and ((hdir / f"{k}.head").exists() or (hdir / f"{k}.txn").exists()):
        return True
    if legacy_heads and k in legacy_heads:
        return True
    return False


def _resolve_owner_key(base: Path, owner: str, legacy_heads: dict[str, dict] | None = None) -> str:
    """Prefer canonical key; fall back to pre-v2.0.3 Windows key if only that history exists."""
    canon = _key(owner)
    legacy = _legacy_win_key(owner)
    if canon == legacy:
        return canon

    has_canon = _has_key_data(base, canon, legacy_heads)
    has_legacy = _has_key_data(base, legacy, legacy_heads)
    if has_canon and has_legacy:
        raise ValueError(
            f"Conflicting checkpoint histories found for '{owner}' (both canonical and legacy Windows keys exist). "
            "Reconcile backups before continuing."
        )
    if has_canon:
        return canon
    if has_legacy:
        return legacy
    return canon


_BINDINGS_FILE = "owner-bindings.json"


def _load_bindings(root: Path, base: Path, legacy_heads: dict[str, dict]) -> dict[str, str]:
    """Load and validate optional local rename bindings: {new_owner: original_owner} (Z16)."""
    path = base / _BINDINGS_FILE
    if not path.exists():
        return {}
    _check(path, directory=False)

    def unique_pairs(pairs):
        out = {}
        for k, v in pairs:
            if k in out:
                raise ValueError(f"Duplicate key in {_BINDINGS_FILE}: {k!r}")
            out[k] = v
        return out

    try:
        mapping = json.loads(path.read_text(encoding="utf-8-sig"), object_pairs_hook=unique_pairs)
    except (OSError, UnicodeDecodeError, ValueError) as exc:
        raise ValueError(f"Invalid {_BINDINGS_FILE}: {exc}") from exc

    if not isinstance(mapping, dict):
        raise ValueError(f"Expected a JSON object in {_BINDINGS_FILE}.")

    seen_old: set[str] = set()
    for new_owner, old_owner in mapping.items():
        if (
            not isinstance(new_owner, str)
            or not isinstance(old_owner, str)
            or _relative(new_owner) != new_owner
            or _relative(old_owner) != old_owner
            or "/" not in new_owner
            or "/" not in old_owner
            or new_owner.split("/")[0] != old_owner.split("/")[0]
            or old_owner in mapping
            or old_owner in seen_old
        ):
            raise ValueError(f"Invalid or overlapping project binding in {_BINDINGS_FILE}: {new_owner} -> {old_owner}")
        if (root / old_owner).exists() or _owner(root, new_owner) != new_owner:
            raise ValueError(
                f"Rename binding requires a retired old folder and a live new folder: {old_owner} -> {new_owner}."
            )
        if any(_has_key_data(base, k, legacy_heads) for k in _valid_keys(new_owner)):
            raise ValueError(f"Cannot combine existing histories for '{new_owner}' and '{old_owner}'.")
        old_key = _resolve_owner_key(base, old_owner, legacy_heads)
        if not (base / old_key / "000000000001").is_dir():
            raise ValueError(f"No original checkpoint history found for '{old_owner}' in {_BINDINGS_FILE}.")
        seen_old.add(old_owner)
    return mapping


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


def _versions(folder: Path) -> list[Path]:
    versions = sorted(
        (item for item in folder.iterdir() if _REV_RE.fullmatch(item.name)),
        key=lambda item: item.name,
    )
    for expected, item in enumerate(versions, 1):
        if int(item.name) != expected:
            raise ValueError(_CORRUPT)
        _check(item)
    return versions


def _read_json_with_hash(path: Path, expected: str | None = None) -> tuple[dict, str]:
    try:
        _check(path, directory=False)
        if path.stat().st_size > 2_000_000:
            raise ValueError(_CORRUPT)
        raw = path.read_bytes()
        digest = hashlib.sha256(raw).hexdigest()
        if expected is not None and digest != expected:
            raise ValueError(_CORRUPT)
        value = json.loads(raw)
        if not isinstance(value, dict):
            raise ValueError(_CORRUPT)
        return value, digest
    except (FileNotFoundError, OSError, ValueError) as exc:
        raise ValueError(_CORRUPT) from exc


def _atomic_write_meta(target: Path, payload: dict) -> None:
    """Atomically write a bounded per-owner metadata file while preserving inherited ACLs."""
    blob = (json.dumps(payload, ensure_ascii=False, separators=(",", ":")) + "\n").encode("utf-8")
    tmp = target.parent / f".tmp-{target.name}-{uuid.uuid4().hex}"
    try:
        with tmp.open("xb") as stream:
            stream.write(blob)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(tmp, target)
        _fsync_dir(target.parent)
    except BaseException:
        try:
            tmp.unlink(missing_ok=True)
        except OSError:
            pass
        raise


def _heads_dir(base: Path, create: bool = False) -> Path | None:
    path = base / _HEADS_DIR
    if not path.exists() and not path.is_symlink():
        if not create:
            return None
        path.mkdir(exist_ok=True)
    _check(path, directory=True)
    return path


def _parse_head_record(path: Path, expected_key: str) -> dict:
    data, _ = _read_json_with_hash(path)
    try:
        key = data["key"]
        rev = data["revision"]
        sha = data["summary_sha256"]
        owner = data.get("owner")
        if (
            not isinstance(key, str)
            or key != expected_key
            or not _KEY_RE.fullmatch(key)
            or type(rev) is not int
            or rev < 1
            or not isinstance(sha, str)
            or not _KEY_RE.fullmatch(sha)
        ):
            raise ValueError(_CORRUPT)
        if owner is not None:
            if not isinstance(owner, str) or (owner != "." and _relative(owner) != owner):
                raise ValueError(_CORRUPT)
            # Verify owner string actually hashes to expected_key (Z11)
            if expected_key not in _valid_keys(owner):
                raise ValueError(_CORRUPT)
        sv = data.get("schema_version")
        if sv is not None and (type(sv) is not int or sv not in (1, 2)):
            raise ValueError(_CORRUPT)
        return {
            "key": key,
            "owner": owner,
            "revision": rev,
            "summary_sha256": sha,
            "schema_version": sv or 1,
        }
    except (KeyError, TypeError, ValueError) as exc:
        raise ValueError(_CORRUPT) from exc


def _read_owner_head(base: Path, owner_key: str) -> dict | None:
    hdir = _heads_dir(base, create=False)
    if hdir is None:
        return None
    path = hdir / f"{owner_key}.head"
    if not path.exists() and not path.is_symlink():
        return None
    return _parse_head_record(path, owner_key)


def _read_owner_txn(base: Path, owner_key: str) -> dict | None:
    hdir = _heads_dir(base, create=False)
    if hdir is None:
        return None
    path = hdir / f"{owner_key}.txn"
    if not path.exists() and not path.is_symlink():
        return None
    return _parse_head_record(path, owner_key)


def _write_head(base: Path, owner: str, owner_key: str, revision: int, summary_sha256: str) -> None:
    hdir = _heads_dir(base, create=True)
    assert hdir is not None
    _atomic_write_meta(
        hdir / f"{owner_key}.head",
        {
            "schema_version": _SCHEMA_VERSION,
            "owner": owner,
            "key": owner_key,
            "revision": revision,
            "summary_sha256": summary_sha256,
        },
    )


def _write_txn(base: Path, owner: str, owner_key: str, revision: int, summary_sha256: str) -> None:
    hdir = _heads_dir(base, create=True)
    assert hdir is not None
    _atomic_write_meta(
        hdir / f"{owner_key}.txn",
        {
            "schema_version": _SCHEMA_VERSION,
            "owner": owner,
            "key": owner_key,
            "revision": revision,
            "summary_sha256": summary_sha256,
        },
    )


def _remove_txn(base: Path, owner_key: str) -> None:
    hdir = _heads_dir(base, create=False)
    if hdir is None:
        return
    path = hdir / f"{owner_key}.txn"
    if path.exists() or path.is_symlink():
        _check(path, directory=False)
        path.unlink()
        _fsync_dir(hdir)


def _parse_legacy_ledger(base: Path) -> tuple[dict[str, dict], list[str]]:
    """Parse v2.0.1 .heads.jsonl per line so a corrupted line does not hide valid entries."""
    ledger = base / _LEGACY_HEADS
    if not ledger.exists() and not ledger.is_symlink():
        return {}, []
    errors: list[str] = []
    heads: dict[str, dict] = {}
    try:
        _check(ledger, directory=False)
        if ledger.stat().st_size > 10_000_000:
            return {}, ["Legacy .heads.jsonl exceeds 10 MB limit."]
        lines = ledger.read_text(encoding="utf-8").splitlines()
    except (OSError, UnicodeDecodeError, ValueError) as exc:
        return {}, [f"Legacy .heads.jsonl unreadable: {exc}"]

    for lineno, line in enumerate(lines, 1):
        if not line.strip():
            continue
        try:
            entry = json.loads(line)
            if not isinstance(entry, dict):
                raise ValueError("not an object")
            key = entry["key"]
            rev = entry["revision"]
            sha = entry["summary_sha256"]
            if (
                not isinstance(key, str)
                or not _KEY_RE.fullmatch(key)
                or type(rev) is not int
                or rev < 1
                or not isinstance(sha, str)
                or not _KEY_RE.fullmatch(sha)
            ):
                raise ValueError("invalid fields")
            prev = heads.get(key)
            if prev is None or rev > prev["revision"]:
                heads[key] = {
                    "key": key,
                    "owner": None,
                    "revision": rev,
                    "summary_sha256": sha,
                    "schema_version": 1,
                }
            elif rev == prev["revision"] and sha != prev["summary_sha256"]:
                errors.append(f"Legacy .heads.jsonl line {lineno}: conflicting hash for {key}")
        except (KeyError, TypeError, ValueError) as exc:
            errors.append(f"Legacy .heads.jsonl line {lineno}: corrupted entry ({exc})")

    return heads, errors


def _acquire_os_lock(fd: int, *, shared: bool) -> bool:
    if os.name == "nt":
        try:
            os.lseek(fd, 0, os.SEEK_SET)
            msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
            return True
        except OSError:
            return False
    mode = (fcntl.LOCK_SH if shared else fcntl.LOCK_EX) | fcntl.LOCK_NB
    try:
        fcntl.flock(fd, mode)
        return True
    except BlockingIOError:
        return False


def _release_os_lock(fd: int) -> None:
    if os.name == "nt":
        try:
            os.lseek(fd, 0, os.SEEK_SET)
            msvcrt.locking(fd, msvcrt.LK_UNLCK, 1)
        except OSError:
            pass
    else:
        try:
            fcntl.flock(fd, fcntl.LOCK_UN)
        except OSError:
            pass


@contextmanager
def _owner_lock(base: Path, owner_key: str, *, shared: bool = False, create: bool = True):
    """Per-owner OS kernel file lock (never stolen by wall-clock age; kernel releases on crash).

    When create=False and the lock file does not exist yet (pure read-only mode on legacy/empty store),
    yields False without creating any file on disk. Otherwise yields True while holding the lock.
    """
    hdir = _heads_dir(base, create=create)
    if hdir is None:
        yield False
        return

    lock_path = hdir / f"{owner_key}.lock"
    if not create and not lock_path.exists() and not lock_path.is_symlink():
        yield False
        return

    if lock_path.exists() or lock_path.is_symlink():
        _check(lock_path, directory=False)

    thread_lock = _get_thread_lock(str(lock_path.resolve(strict=False)))
    deadline = time.monotonic() + _LOCK_TIMEOUT_SEC

    # Acquire in-process thread lock first with timeout
    while not thread_lock.acquire(blocking=False):
        if time.monotonic() >= deadline:
            raise TimeoutError(
                f"Checkpoint store busy for owner key {owner_key}. Retry after the active operation finishes."
            )
        time.sleep(0.01)

    fd: int | None = None
    os_locked = False
    try:
        if create:
            # Open or create lock file without truncating; never unlink while in use
            flags = os.O_RDWR | os.O_CREAT
            fd = os.open(lock_path, flags, 0o666)
            _check(lock_path, directory=False)
            # Ensure at least 1 byte exists for Windows msvcrt byte-range locking
            if os.name == "nt" and os.fstat(fd).st_size == 0:
                os.write(fd, b"\n")
        else:
            # Read-only lock acquisition on an already-existing lock file (zero byte mutations)
            open_flags = os.O_RDWR if os.name == "nt" else os.O_RDONLY
            fd = os.open(lock_path, open_flags)
            _check(lock_path, directory=False)

        while not _acquire_os_lock(fd, shared=shared):
            if time.monotonic() >= deadline:
                raise TimeoutError(
                    f"Checkpoint store busy for owner key {owner_key}. Retry after the active operation finishes."
                )
            time.sleep(0.01)
        os_locked = True
        yield True
    finally:
        if fd is not None:
            if os_locked:
                _release_os_lock(fd)
            try:
                os.close(fd)
            except OSError:
                pass
        thread_lock.release()


def _summary(version: Path) -> tuple[dict, str, str, str | None, int | None]:
    meta, summary_sha = _read_json_with_hash(version / "summary.json")
    try:
        owner = meta["owner"]
        if owner != ".":
            _relative(owner)
        if (
            version.parent.name not in _valid_keys(owner)
            or type(meta["revision"]) is not int
            or int(version.name) != meta["revision"]
        ):
            raise ValueError(_CORRUPT)
        sv = meta.get("schema_version")
        if sv is not None and (type(sv) is not int or sv not in (1, 2)):
            raise ValueError(_CORRUPT)
        stamp = datetime.fromisoformat(meta["updated"])
        if not _KEY_RE.fullmatch(meta["state_sha256"]):
            raise ValueError(_CORRUPT)
        prev_sha = meta.get("prev_sha256")
        if prev_sha is not None and (not isinstance(prev_sha, str) or not _KEY_RE.fullmatch(prev_sha)):
            raise ValueError(_CORRUPT)
        return (
            dict(
                owner=owner,
                updated=stamp.isoformat(),
                revision=meta["revision"],
                agent=_agent(meta["agent"]),
            ),
            meta["state_sha256"],
            summary_sha,
            prev_sha,
            sv,
        )
    except (KeyError, TypeError, ValueError) as exc:
        raise ValueError(_CORRUPT) from exc


def _read_version(
    version: Path, expected_owner: str | None = None
) -> tuple[dict, dict, str, str | None, int | None]:
    meta, checksum, summary_sha, prev_sha, sv = _summary(version)
    if expected_owner is not None and meta["owner"] != expected_owner:
        raise ValueError(_CORRUPT)
    body, _ = _read_json_with_hash(version / "state.json", checksum)
    hashes = body.pop("sha256", None)
    if not isinstance(hashes, dict):
        raise ValueError(_CORRUPT)
    body = _validate(dict(body, revision=meta["revision"], agent=meta["agent"]))
    if set(hashes) != set(body["files"]) or any(
        not isinstance(h, str) or not _KEY_RE.fullmatch(h) for h in hashes.values()
    ):
        raise ValueError(_CORRUPT)
    return {**meta, **body}, hashes, summary_sha, prev_sha, sv


def _read_owner(
    base: Path,
    folder: Path | None,
    owner: str | None,
    owner_key: str,
    *,
    legacy_head: dict | None = None,
    recover: bool = False,
) -> tuple[dict, dict, str | None, bool]:
    """Verify full revision chain, head pointer, and transaction state for a single owner.

    When recover=False (lint, launch preview, verify_store), NEVER modifies any file on disk.
    Returns (state, tracked_hashes, last_summary_sha, recovered_flag).
    """
    head = _read_owner_head(base, owner_key)
    head_from_legacy = False
    if head is None and legacy_head is not None:
        head = legacy_head
        head_from_legacy = True
    txn = _read_owner_txn(base, owner_key)

    versions = _versions(folder) if (folder is not None and folder.exists()) else []
    if not versions:
        if head is not None:
            raise ValueError(_CORRUPT)
        if txn is not None:
            if txn["revision"] == 1:
                if owner is not None and txn.get("owner") is not None and txn["owner"] != owner:
                    raise ValueError(_CORRUPT)
                if recover:
                    _remove_txn(base, owner_key)
                    return {"owner": owner or txn.get("owner") or owner_key, "revision": 0}, {}, None, False
                raise ValueError(
                    f"Interrupted uncommitted checkpoint transaction for {owner or txn.get('owner') or owner_key} "
                    "(revision 1). Run resume to clear stale transaction state."
                )
            raise ValueError(_CORRUPT)
        return {"owner": owner or owner_key, "revision": 0}, {}, None, False

    prev_summary_sha: str | None = None
    last_state: dict = {}
    last_hashes: dict = {}
    last_summary_sha: str | None = None
    summary_by_rev: dict[int, str] = {}
    schema_by_rev: dict[int, int | None] = {}
    has_v2 = False
    resolved_owner = owner

    for idx, version in enumerate(versions, 1):
        state, hashes, summary_sha, recorded_prev, sv = _read_version(version, expected_owner=resolved_owner)
        if resolved_owner is None:
            resolved_owner = state["owner"]
        if sv == 2:
            has_v2 = True
        if idx == 1:
            if recorded_prev is not None:
                raise ValueError(_CORRUPT)
        else:
            if sv in (1, 2):
                if recorded_prev != prev_summary_sha:
                    raise ValueError(_CORRUPT)
            elif recorded_prev is not None and recorded_prev != prev_summary_sha:
                raise ValueError(_CORRUPT)
        prev_summary_sha = summary_sha
        summary_by_rev[idx] = summary_sha
        schema_by_rev[idx] = sv
        last_state = state
        last_hashes = hashes
        last_summary_sha = summary_sha

    # Verify head/txn owner fields match the actual history owner (Z11)
    if head is not None and head.get("owner") is not None and head["owner"] != resolved_owner:
        raise ValueError(_CORRUPT)
    if txn is not None and txn.get("owner") is not None and txn["owner"] != resolved_owner:
        raise ValueError(_CORRUPT)

    last_rev = last_state["revision"]
    recovered = False

    if head is not None:
        h_rev = head["revision"]
        if h_rev in summary_by_rev and summary_by_rev[h_rev] != head["summary_sha256"]:
            raise ValueError(_CORRUPT)

    if txn is not None:
        t_rev = txn["revision"]
        t_sha = txn["summary_sha256"]
        head_rev = head["revision"] if head is not None else 0
        all_prior_legacy = all(schema_by_rev[i] is None for i in range(1, last_rev))

        if (
            last_rev == t_rev
            and last_summary_sha == t_sha
            and head is not None
            and head_rev == t_rev
            and head["summary_sha256"] == t_sha
        ):
            # K05: Revision AND .head are both committed & matched; only removing .txn failed
            if recover:
                _remove_txn(base, owner_key)
                recovered = True
            else:
                raise ValueError(
                    f"Confirmed checkpoint revision {t_rev} for '{resolved_owner}' has a leftover transaction marker. "
                    "Run resume to clean it up."
                )
        elif (
            last_rev == t_rev
            and last_summary_sha == t_sha
            and (head_rev == t_rev - 1 or (head is None and all_prior_legacy))
        ):
            # K06 / M02: Phase C (rename) succeeded, Phase D (.head write) was interrupted (including 2.0.0 upgrade)
            if recover:
                _write_head(base, resolved_owner or last_state["owner"], owner_key, t_rev, t_sha)
                _remove_txn(base, owner_key)
                recovered = True
            else:
                raise ValueError(
                    f"Interrupted checkpoint publish for '{resolved_owner}': revision {t_rev} is on disk "
                    "with pending head update. Run resume to finalize recovery."
                )
        elif last_rev == t_rev - 1 and (head is None or head_rev == last_rev):
            # Interrupted before Phase C (rename); previous revision is intact
            if recover:
                _remove_txn(base, owner_key)
                if head_from_legacy and head is not None:
                    _write_head(
                        base,
                        resolved_owner or last_state["owner"],
                        owner_key,
                        head["revision"],
                        head["summary_sha256"],
                    )
            else:
                raise ValueError(
                    f"Interrupted uncommitted checkpoint transaction for '{resolved_owner}' "
                    f"(revision {t_rev} not published). Run resume to clean up stale transaction marker."
                )
        else:
            raise ValueError(_CORRUPT)
    else:
        if head is not None:
            if last_rev != head["revision"] or last_summary_sha != head["summary_sha256"]:
                raise ValueError(_CORRUPT)
            if head_from_legacy and recover:
                _write_head(
                    base,
                    resolved_owner or last_state["owner"],
                    owner_key,
                    head["revision"],
                    head["summary_sha256"],
                )
        elif has_v2:
            # v2.0.2+ records MUST have an independent per-owner head file
            raise ValueError(_CORRUPT)

    return last_state, last_hashes, last_summary_sha, recovered


def migrate_store(root: Path) -> dict:
    """Safely and idempotently migrate v2.0.1 .heads.jsonl entries into per-owner _heads/<key>.head files.

    Refuses to remove .heads.jsonl if ANY expected history directory is missing, corrupted, or unverified (Z13).
    """
    try:
        base = _folder(root, _STORE)
    except FileNotFoundError:
        return {"migrated": [], "errors": [], "legacy_removed": False}
    except (OSError, ValueError) as exc:
        return {"migrated": [], "errors": [str(exc)], "legacy_removed": False}

    legacy_heads, ledger_errors = _parse_legacy_ledger(base)
    migrated: list[str] = []
    errors = list(ledger_errors)

    for key, lhead in sorted(legacy_heads.items()):
        folder = base / key
        if not folder.exists() or folder.is_symlink():
            errors.append(
                f"Cannot complete migration for {key}: missing checkpoint history directory "
                f"(expected revision {lhead['revision']})."
            )
            continue

        try:
            _check(folder)
            with _owner_lock(base, key, shared=False, create=True):
                existing = _read_owner_head(base, key)
                if existing is not None:
                    # Verify full on-disk chain even when .head already exists (Z13)
                    _read_owner(base, folder, None, key, recover=False)
                    if existing["revision"] < lhead["revision"] or (
                        existing["revision"] == lhead["revision"]
                        and existing["summary_sha256"] != lhead["summary_sha256"]
                    ):
                        errors.append(f"Head mismatch during migration for {key}.")
                    continue

                state, _, _, _ = _read_owner(base, folder, None, key, legacy_head=lhead, recover=False)
                _write_head(base, state["owner"], key, lhead["revision"], lhead["summary_sha256"])
                migrated.append(key)
        except (OSError, TimeoutError, ValueError) as exc:
            errors.append(f"Migration failed for {key}: {exc}")

    legacy_removed = False
    ledger = base / _LEGACY_HEADS
    if ledger.exists() and not errors:
        all_ok = True
        for key in legacy_heads:
            try:
                folder = base / key
                if not folder.exists() or _read_owner_head(base, key) is None:
                    all_ok = False
                    break
                _read_owner(base, folder, None, key, recover=False)
            except (OSError, ValueError):
                all_ok = False
                break
        if all_ok:
            ledger.unlink()
            _fsync_dir(base)
            legacy_removed = True

    return {"migrated": migrated, "errors": errors, "legacy_removed": legacy_removed}


def _collect_all_keys(base: Path) -> tuple[set[str], dict[str, dict], list[str]]:
    keys: set[str] = set()
    errors: list[str] = []

    try:
        base_entries = list(base.iterdir())
    except OSError as exc:
        return set(), {}, [f"Unable to read checkpoint store {base.name}: {exc}"]

    for item in base_entries:
        if _KEY_RE.fullmatch(item.name):
            keys.add(item.name)

    try:
        hdir = _heads_dir(base, create=False)
    except (OSError, ValueError) as exc:
        errors.append(f"Corrupted checkpoint metadata folder '{_HEADS_DIR}': {exc}")
        hdir = None

    if hdir is not None:
        try:
            for item in hdir.iterdir():
                if item.name.endswith(".head") and _KEY_RE.fullmatch(item.name[:-5]):
                    keys.add(item.name[:-5])
                elif item.name.endswith(".txn") and _KEY_RE.fullmatch(item.name[:-4]):
                    keys.add(item.name[:-4])
        except OSError as exc:
            errors.append(f"Unable to read '{_HEADS_DIR}': {exc}")

    legacy_heads, ledger_errors = _parse_legacy_ledger(base)
    keys.update(legacy_heads.keys())
    errors.extend(ledger_errors)
    return keys, legacy_heads, errors


def _best_effort_owner(base: Path, key: str, legacy_heads: dict[str, dict]) -> str | None:
    """Return a readable owner path for diagnostics when available without raising (N08)."""
    for reader in (_read_owner_head, _read_owner_txn):
        try:
            rec = reader(base, key)
            if rec and isinstance(rec.get("owner"), str) and rec["owner"]:
                return rec["owner"]
        except (OSError, ValueError):
            pass
    lhead = legacy_heads.get(key)
    if lhead and isinstance(lhead.get("owner"), str) and lhead["owner"]:
        return lhead["owner"]
    folder = base / key
    try:
        if folder.is_dir() and not folder.is_symlink():
            versions = _versions(folder)
            if versions:
                meta, _, _, _, _ = _summary(versions[-1])
                if isinstance(meta.get("owner"), str) and meta["owner"]:
                    return meta["owner"]
    except (OSError, ValueError):
        pass
    return None


def verify_store(root: Path) -> list[str]:
    """Read-only verification of every owner's full checkpoint history, head pointers, and pending txns."""
    try:
        base = _folder(root, _STORE)
    except FileNotFoundError:
        return []
    except (OSError, ValueError) as exc:
        return [str(exc)]

    keys, legacy_heads, errors = _collect_all_keys(base)
    try:
        _load_bindings(root, base, legacy_heads)
    except (OSError, ValueError) as exc:
        errors.append(str(exc))
    for key in sorted(keys):
        folder = base / key
        try:
            with _owner_lock(base, key, shared=True, create=False):
                if folder.exists() or folder.is_symlink():
                    _check(folder)
                _read_owner(
                    base,
                    folder if folder.exists() else None,
                    None,
                    key,
                    legacy_head=legacy_heads.get(key),
                    recover=False,
                )
        except (OSError, TimeoutError, ValueError) as exc:
            known_owner = _best_effort_owner(base, key, legacy_heads)
            if known_owner:
                errors.append(f"Handoff history error for '{known_owner}' ({key[:12]}): {exc}")
            else:
                errors.append(
                    f"Handoff history error in key {key}: {exc} "
                    f"(inspect individual/logs/Active_Projects/loomroute-v1/{key}/)"
                )

    return errors


def _consistent_snapshot_read(
    base: Path,
    folder: Path,
    owner: str,
    key: str,
    *,
    legacy_head: dict | None,
    recover: bool,
) -> tuple[dict, dict, str | None, bool]:
    """Read owner state under OS lock when available, or retry on concurrent metadata change (Z09)."""
    for attempt in range(_READ_RETRY_COUNT):
        with _owner_lock(base, key, shared=(not recover), create=recover) as locked:
            if locked:
                if folder.exists() or folder.is_symlink():
                    _check(folder)
                return _read_owner(
                    base,
                    folder if folder.exists() else None,
                    owner,
                    key,
                    legacy_head=legacy_head,
                    recover=recover,
                )
            # No lock file existed yet (pure read-only on legacy/empty store): verify stable snapshot
            hdir = base / _HEADS_DIR
            before_lock = (hdir / f"{key}.lock").exists() if hdir.is_dir() else False
            try:
                if folder.exists() or folder.is_symlink():
                    _check(folder)
                res = _read_owner(
                    base,
                    folder if folder.exists() else None,
                    owner,
                    key,
                    legacy_head=legacy_head,
                    recover=False,
                )
                after_lock = (hdir / f"{key}.lock").exists() if hdir.is_dir() else False
                if before_lock == after_lock:
                    return res
            except ValueError:
                after_lock = (hdir / f"{key}.lock").exists() if hdir.is_dir() else False
                if not after_lock or attempt == _READ_RETRY_COUNT - 1:
                    raise
        time.sleep(0.015)

    raise TimeoutError(f"Checkpoint store busy while reading '{owner}'. Retry shortly.")


def load(root: Path, owner: str, *, recover: bool = True) -> dict:
    """Verify full history for one owner and detect tracked file changes.

    Set recover=False for strictly read-only inspection (lint, launch preview) so ZERO disk bytes change (Z10).
    """
    owner = _owner(root, owner)
    try:
        base = _folder(root, _STORE)
    except FileNotFoundError:
        return {"owner": owner, "revision": 0, "changed": []}

    legacy_heads, ledger_errors = _parse_legacy_ledger(base)
    identity = _load_bindings(root, base, legacy_heads).get(owner, owner)
    key = _resolve_owner_key(base, identity, legacy_heads)
    folder = base / key

    # Z14: If legacy .heads.jsonl has corrupted lines and this owner does not yet have an independent .head, refuse
    has_independent_head = False
    try:
        has_independent_head = _read_owner_head(base, key) is not None
    except ValueError:
        # Let _read_owner raise the proper _CORRUPT for this owner's own head
        has_independent_head = True

    if ledger_errors and not has_independent_head:
        raise ValueError(
            f"Legacy .heads.jsonl has corrupted entries; inspect before continuing ({ledger_errors[0]})."
        )

    # Only acquire exclusive lock / create lock file if recover=True AND write recovery/migration is actually needed
    needs_write = False
    if recover:
        hdir = _heads_dir(base, create=False)
        has_txn = hdir is not None and (hdir / f"{key}.txn").exists()
        needs_legacy_mig = key in legacy_heads and not has_independent_head
        needs_write = has_txn or needs_legacy_mig

    state, hashes, _, recovered = _consistent_snapshot_read(
        base,
        folder,
        identity,
        key,
        legacy_head=legacy_heads.get(key),
        recover=needs_write,
    )

    changed = []
    for path, expected in hashes.items():
        try:
            if _digest(root / owner, path) == expected:
                continue
        except (OSError, ValueError):
            pass
        changed.append(path)

    result = {**state, "owner": owner, "changed": changed}
    if recovered:
        result["recovered"] = True
    if ledger_errors:
        result["warnings"] = ledger_errors
    return result


def recent(root: Path) -> list[dict]:
    """Return metadata for recent checkpoints without reading state.json bodies or mutating disk.

    Isolates corrupted or missing owner histories so healthy owners remain visible.
    """
    try:
        base = _folder(root, _STORE)
    except FileNotFoundError:
        return []

    keys, legacy_heads, store_errors = _collect_all_keys(base)
    reverse_bindings: dict[str, str] = {}
    try:
        bindings = _load_bindings(root, base, legacy_heads)
        reverse_bindings = {old: new for new, old in bindings.items()}
    except (OSError, ValueError) as exc:
        store_errors.append(str(exc))
    rows = []

    for err in store_errors:
        rows.append(
            {
                "owner": (
                    _BINDINGS_FILE
                    if _BINDINGS_FILE in err
                    else (_LEGACY_HEADS if ".heads.jsonl" in err else _HEADS_DIR)
                ),
                "agent": "CORRUPTED",
                "revision": -1,
                "updated": "",
                "error": err,
            }
        )

    for key in sorted(keys):
        folder = base / key
        known_owner: str | None = None
        try:
            with _owner_lock(base, key, shared=True, create=False):
                head = _read_owner_head(base, key)
                if head is None:
                    head = legacy_heads.get(key)
                if head and head.get("owner"):
                    known_owner = head["owner"]
                txn = _read_owner_txn(base, key)
                if txn and txn.get("owner") and known_owner is None:
                    known_owner = txn["owner"]

                if not folder.exists():
                    if head is not None:
                        label = head.get("owner") or key
                        rows.append(
                            {
                                "owner": label,
                                "key": key,
                                "agent": "CORRUPTED",
                                "revision": -1,
                                "updated": "",
                                "error": (
                                    f"Missing checkpoint history directory for '{label}' "
                                    f"(key {key[:12]}, expected revision {head['revision']})."
                                ),
                            }
                        )
                    elif txn is not None:
                        label = txn.get("owner") or key
                        rows.append(
                            {
                                "owner": label,
                                "key": key,
                                "agent": "CORRUPTED",
                                "revision": -1,
                                "updated": "",
                                "error": (
                                    f"Pending checkpoint transaction for '{label}' without history directory "
                                    f"(key {key[:12]}, revision {txn['revision']})."
                                ),
                            }
                        )
                    continue

                _check(folder)
                versions = _versions(folder)
                if not versions:
                    if head is not None or txn is not None:
                        raise ValueError(_CORRUPT)
                    continue

                meta, _, summary_sha, _, sv = _summary(versions[-1])
                display_owner = meta["owner"]
                known_owner = display_owner
                if head is not None and head.get("owner") is not None and head["owner"] != display_owner:
                    raise ValueError(_CORRUPT)
                if txn is not None:
                    if txn.get("owner") is not None and txn["owner"] != display_owner:
                        raise ValueError(_CORRUPT)
                    rows.append(
                        {
                            "owner": display_owner,
                            "key": key,
                            "agent": "CORRUPTED",
                            "revision": -1,
                            "updated": "",
                            "error": (
                                f"Interrupted checkpoint transaction for '{display_owner}' "
                                f"(key {key[:12]}, revision {txn['revision']}). "
                                f"Run resume '{display_owner}' to recover."
                            ),
                        }
                    )
                    continue
                if head is not None:
                    if meta["revision"] != head["revision"] or summary_sha != head["summary_sha256"]:
                        raise ValueError(_CORRUPT)
                elif sv == 2:
                    raise ValueError(_CORRUPT)

                rows.append(meta)
        except (OSError, TimeoutError, ValueError) as exc:
            if known_owner is None:
                known_owner = _best_effort_owner(base, key, legacy_heads)
            if known_owner:
                err_msg = f"{exc} (owner: '{known_owner}', key: {key[:12]})"
            else:
                err_msg = (
                    f"{exc} (unidentified store key {key}; inspect "
                    f"individual/logs/Active_Projects/loomroute-v1/{key}/ or match sha256(owner_path))"
                )
            rows.append(
                {
                    "owner": known_owner or key,
                    "key": key,
                    "agent": "CORRUPTED",
                    "revision": -1,
                    "updated": "",
                    "error": err_msg,
                }
            )

    for row in rows:
        if row["owner"] in reverse_bindings:
            row["owner"] = reverse_bindings[row["owner"]]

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
    """Publish a complete revision atomically with per-owner OS locking and write-ahead head transaction."""
    owner = _owner(root, owner)
    state = _validate(data)
    revision = data["revision"]
    base = _folder(root, _STORE, create=True)
    legacy_heads, ledger_errors = _parse_legacy_ledger(base)
    identity = _load_bindings(root, base, legacy_heads).get(owner, owner)
    owner_key = _resolve_owner_key(base, identity, legacy_heads)

    with _owner_lock(base, owner_key, shared=False, create=True):
        legacy_heads, ledger_errors = _parse_legacy_ledger(base)
        existing_head = _read_owner_head(base, owner_key)
        if ledger_errors and existing_head is None:
            raise ValueError(
                f"Legacy .heads.jsonl has corrupted entries; inspect before saving ({ledger_errors[0]})."
            )

        folder = _folder(root, f"{_STORE}/{owner_key}", create=True)
        # Refuse to write over an unrecovered interrupted publish; user must run resume first
        txn = _read_owner_txn(base, owner_key)
        if txn is not None and (folder / f"{txn['revision']:012d}").exists():
            raise ValueError(
                f"Interrupted checkpoint publish detected for revision {txn['revision']}. "
                f"Run resume '{owner}' first to finalize recovery before saving a new checkpoint."
            )

        current_state, _, prev_summary_sha, _ = _read_owner(
            base,
            folder,
            identity,
            owner_key,
            legacy_head=legacy_heads.get(owner_key),
            recover=True,
        )
        if current_state["revision"] != revision:
            raise ValueError(_CONFLICT)

        # K06: Before upgrading a legacy v2.0.0 history (no .head yet) to v2.0.2, pin the verified legacy revision first
        if revision > 0 and prev_summary_sha is not None and _read_owner_head(base, owner_key) is None:
            _write_head(base, identity, owner_key, revision, prev_summary_sha)

        try:
            state["sha256"] = {path: _digest(root / owner, path) for path in state["files"]}
        except FileNotFoundError:
            raise ValueError("Every path in 'files' must exist inside the project.") from None

        meta = dict(
            owner=identity,
            agent=state.pop("agent"),
            revision=revision + 1,
            updated=datetime.now(timezone.utc).isoformat(),
        )
        summary_payload = {
            "schema_version": _SCHEMA_VERSION,
            **meta,
            "prev_sha256": prev_summary_sha,
        }
        dest = folder / f"{revision + 1:012d}"
        staging = folder / f".tmp-{uuid.uuid4().hex}"
        primary: BaseException | None = None
        created = False
        txn_written = False
        published = False
        head_updated = False

        try:
            # Standard mkdir() preserves inherited Windows NTFS ACLs across agents/accounts.
            staging.mkdir()
            created = True
            ready = staging / "ready"
            ready.mkdir()
            checksum = _write(ready / "state.json", state)
            summary_sha = _write(ready / "summary.json", {**summary_payload, "state_sha256": checksum})

            # Write-ahead transaction intent before publishing revision folder
            _write_txn(base, identity, owner_key, meta["revision"], summary_sha)
            txn_written = True

            # Commit point: publish immutable revision folder
            try:
                ready.rename(dest)
                _fsync_dir(folder)
            except OSError as exc:
                if dest.exists():
                    raise ValueError(_CONFLICT) from exc
                raise
            published = True

            # Finalize per-owner independent head pointer, then clear confirmed txn marker
            try:
                _write_head(base, identity, owner_key, meta["revision"], summary_sha)
                head_updated = True
                _remove_txn(base, owner_key)
                txn_written = False
            except BaseException as exc:
                if head_updated:
                    raise OSError(
                        f"Revision {meta['revision']} and its head pointer were saved, "
                        f"but removing the transaction marker failed ({exc}). "
                        f"Run resume '{owner}' to clean it up before saving again."
                    ) from exc
                raise OSError(
                    f"Revision {meta['revision']} was published to disk, but updating head metadata failed ({exc}). "
                    f"Run resume '{owner}' to finalize recovery before saving another checkpoint."
                ) from exc
        except BaseException as exc:
            primary = exc
            if txn_written and not published:
                try:
                    _remove_txn(base, owner_key)
                except OSError as txn_cleanup:
                    exc.add_note(f"Failed to remove uncommitted transaction marker: {txn_cleanup}")
            raise
        finally:
            if created:
                try:
                    shutil.rmtree(staging)
                except OSError as cleanup:
                    message = f"Failed to remove staging folder {staging}: {cleanup}"
                    if primary is not None:
                        primary.add_note(message)
                    elif published and head_updated:
                        raise OSError(
                            f"Revision {meta['revision']} was already saved. {message}. "
                            "Run resume before saving another checkpoint."
                        ) from cleanup
        return {**meta, "owner": owner, "files": state["files"]}
