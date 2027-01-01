"""Local, append-only cross-agent handoff memory. Nothing in a checkpoint grants authority.

Storage layout under individual/logs/Active_Projects/loomroute-v1/:
  _heads/<owner_key>.head  - per-owner bounded head pointer (atomic tmp + fsync + replace)
  _heads/<owner_key>.txn   - temporary write-ahead transaction marker during save()
  _heads/<owner_key>.lock  - per-owner exclusive lock file during save()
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
import time
import uuid


_STORE = "individual/logs/Active_Projects/loomroute-v1"
_HEADS_DIR = "_heads"
_LEGACY_HEADS = ".heads.jsonl"
_SCHEMA_VERSION = 2
_LOCK_TIMEOUT_SEC = 5.0
_STALE_LOCK_SEC = 60.0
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
    if not path.exists():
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
            key != expected_key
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
    if not path.exists():
        return None
    return _parse_head_record(path, owner_key)


def _read_owner_txn(base: Path, owner_key: str) -> dict | None:
    hdir = _heads_dir(base, create=False)
    if hdir is None:
        return None
    path = hdir / f"{owner_key}.txn"
    if not path.exists():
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
    if path.exists():
        _check(path, directory=False)
        path.unlink()
        _fsync_dir(hdir)


def _parse_legacy_ledger(base: Path) -> tuple[dict[str, dict], list[str]]:
    """Parse v2.0.1 .heads.jsonl per line so a corrupted line does not hide valid entries."""
    ledger = base / _LEGACY_HEADS
    if not ledger.exists():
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


def _pid_is_dead(pid: int) -> bool:
    if pid <= 0:
        return True
    if os.name == "nt":
        return False
    try:
        os.kill(pid, 0)
        return False
    except ProcessLookupError:
        return True
    except PermissionError:
        return False


@contextmanager
def _owner_lock(base: Path, owner_key: str):
    """Per-owner exclusive lock file with stale-lock recovery. Does not block other owners."""
    hdir = _heads_dir(base, create=True)
    assert hdir is not None
    lock_path = hdir / f"{owner_key}.lock"
    deadline = time.monotonic() + _LOCK_TIMEOUT_SEC
    acquired = False

    while True:
        try:
            fd = os.open(lock_path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            try:
                payload = json.dumps({"pid": os.getpid(), "ts": time.time()}).encode("utf-8")
                os.write(fd, payload)
            except BaseException:
                os.close(fd)
                lock_path.unlink(missing_ok=True)
                raise
            os.close(fd)
            acquired = True
            break
        except FileExistsError:
            # Check for stale lock from a crashed process
            try:
                info = json.loads(lock_path.read_text(encoding="utf-8"))
                age = time.time() - float(info.get("ts", 0))
                pid = int(info.get("pid", 0))
                if age > _STALE_LOCK_SEC or _pid_is_dead(pid):
                    lock_path.unlink(missing_ok=True)
                    continue
            except (OSError, TypeError, ValueError):
                try:
                    if time.time() - lock_path.stat().st_mtime > _STALE_LOCK_SEC:
                        lock_path.unlink(missing_ok=True)
                        continue
                except OSError:
                    continue

            if time.monotonic() >= deadline:
                raise OSError(
                    f"Timed out waiting for checkpoint lock on owner key {owner_key}. "
                    "Retry after the concurrent writer completes."
                )
            time.sleep(0.02)

    try:
        yield
    finally:
        if acquired:
            try:
                lock_path.unlink(missing_ok=True)
            except OSError:
                pass


def _summary(version: Path) -> tuple[dict, str, str, str | None, int | None]:
    meta, summary_sha = _read_json_with_hash(version / "summary.json")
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


def _read_version(version: Path, expected_owner: str | None = None) -> tuple[dict, dict, str, str | None, int | None]:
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
                if recover:
                    _remove_txn(base, owner_key)
                    return {"owner": owner or txn.get("owner") or owner_key, "revision": 0}, {}, None, False
                raise ValueError(
                    f"Interrupted uncommitted checkpoint transaction for {owner or owner_key} (revision 1). "
                    "Run resume to clear stale transaction state."
                )
            raise ValueError(_CORRUPT)
        return {"owner": owner or owner_key, "revision": 0}, {}, None, False

    prev_summary_sha: str | None = None
    last_state: dict = {}
    last_hashes: dict = {}
    last_summary_sha: str | None = None
    summary_by_rev: dict[int, str] = {}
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
        last_state = state
        last_hashes = hashes
        last_summary_sha = summary_sha

    last_rev = last_state["revision"]
    recovered = False

    # Validate any historical head alignment first
    if head is not None:
        h_rev = head["revision"]
        if h_rev in summary_by_rev and summary_by_rev[h_rev] != head["summary_sha256"]:
            raise ValueError(_CORRUPT)

    if txn is not None:
        t_rev = txn["revision"]
        t_sha = txn["summary_sha256"]
        head_rev = head["revision"] if head is not None else 0

        if last_rev == t_rev and last_summary_sha == t_sha and head_rev == t_rev - 1:
            # Phase C (rename) succeeded, Phase D (head update) was interrupted
            if recover:
                _write_head(base, resolved_owner or last_state["owner"], owner_key, t_rev, t_sha)
                _remove_txn(base, owner_key)
                recovered = True
            else:
                raise ValueError(
                    f"Interrupted checkpoint publish for '{last_state['owner']}': revision {t_rev} is on disk "
                    "with pending head update. Run resume to finalize recovery."
                )
        elif last_rev == t_rev - 1 and (head is None or head_rev == last_rev):
            # Interrupted before Phase C (rename); previous revision is intact
            if recover:
                _remove_txn(base, owner_key)
                if head_from_legacy and head is not None:
                    _write_head(base, resolved_owner or last_state["owner"], owner_key, head["revision"], head["summary_sha256"])
            else:
                raise ValueError(
                    f"Interrupted uncommitted checkpoint transaction for '{last_state['owner']}' "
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
            # v2.0.2 records MUST have an independent per-owner head file
            raise ValueError(_CORRUPT)

    return last_state, last_hashes, last_summary_sha, recovered


def migrate_store(root: Path) -> dict:
    """Safely and idempotently migrate v2.0.1 .heads.jsonl entries into per-owner _heads/<key>.head files.

    Does not delete .heads.jsonl until every valid entry is verified in _heads/ and no parse errors exist.
    """
    try:
        base = _folder(root, _STORE)
    except FileNotFoundError:
        return {"migrated": [], "errors": [], "legacy_removed": False}

    legacy_heads, ledger_errors = _parse_legacy_ledger(base)
    migrated: list[str] = []
    errors = list(ledger_errors)

    for key, lhead in sorted(legacy_heads.items()):
        existing = None
        try:
            existing = _read_owner_head(base, key)
        except ValueError as exc:
            errors.append(f"Corrupted per-owner head for {key}: {exc}")
            continue
        if existing is not None:
            if existing["revision"] < lhead["revision"] or (
                existing["revision"] == lhead["revision"]
                and existing["summary_sha256"] != lhead["summary_sha256"]
            ):
                errors.append(f"Head mismatch during migration for {key}.")
            continue

        folder = base / key
        owner_name = None
        try:
            if folder.exists():
                _check(folder)
                state, _, _, _ = _read_owner(base, folder, None, key, legacy_head=lhead, recover=False)
                owner_name = state["owner"]
            _write_head(base, owner_name or ".", key, lhead["revision"], lhead["summary_sha256"])
            # Preserve None owner when directory was already missing so recent() does not invent an owner
            if owner_name is None:
                hdir = _heads_dir(base, create=True)
                assert hdir is not None
                _atomic_write_meta(
                    hdir / f"{key}.head",
                    {
                        "schema_version": 1,
                        "owner": None,
                        "key": key,
                        "revision": lhead["revision"],
                        "summary_sha256": lhead["summary_sha256"],
                    },
                )
            migrated.append(key)
        except (OSError, ValueError) as exc:
            errors.append(f"Migration failed for {key}: {exc}")

    legacy_removed = False
    ledger = base / _LEGACY_HEADS
    if ledger.exists() and not errors:
        # Confirm every key in legacy_heads now has a readable per-owner head
        all_ok = True
        for key in legacy_heads:
            try:
                if _read_owner_head(base, key) is None:
                    all_ok = False
                    break
            except ValueError:
                all_ok = False
                break
        if all_ok:
            ledger.unlink()
            _fsync_dir(base)
            legacy_removed = True

    return {"migrated": migrated, "errors": errors, "legacy_removed": legacy_removed}


def _collect_all_keys(base: Path) -> tuple[set[str], dict[str, dict], list[str]]:
    keys: set[str] = set()
    for item in base.iterdir():
        if _KEY_RE.fullmatch(item.name):
            keys.add(item.name)

    hdir = _heads_dir(base, create=False)
    if hdir is not None:
        for item in hdir.iterdir():
            if item.name.endswith(".head") and _KEY_RE.fullmatch(item.name[:-5]):
                keys.add(item.name[:-5])
            elif item.name.endswith(".txn") and _KEY_RE.fullmatch(item.name[:-4]):
                keys.add(item.name[:-4])

    legacy_heads, ledger_errors = _parse_legacy_ledger(base)
    keys.update(legacy_heads.keys())
    return keys, legacy_heads, ledger_errors


def verify_store(root: Path) -> list[str]:
    """Verify every owner's full checkpoint history, independent head pointers, and pending transactions."""
    try:
        base = _folder(root, _STORE)
    except FileNotFoundError:
        return []
    except (OSError, ValueError) as exc:
        return [str(exc)]

    keys, legacy_heads, errors = _collect_all_keys(base)
    for key in sorted(keys):
        folder = base / key
        try:
            if folder.exists():
                _check(folder)
            _read_owner(
                base,
                folder if folder.exists() else None,
                None,
                key,
                legacy_head=legacy_heads.get(key),
                recover=False,
            )
        except (OSError, ValueError) as exc:
            errors.append(f"Handoff history error in {key}: {exc}")

    return errors


def load(root: Path, owner: str) -> dict:
    """Verify full history for one owner, finalize any safe pending head recovery, and detect file changes."""
    owner = _owner(root, owner)
    key = _key(owner)
    try:
        base = _folder(root, _STORE)
    except FileNotFoundError:
        return {"owner": owner, "revision": 0, "changed": []}

    legacy_heads, _ = _parse_legacy_ledger(base)
    folder = base / key
    if folder.exists():
        _check(folder)

    # Lock only when recovery or legacy migration might write metadata
    needs_lock = (
        _heads_dir(base, create=False) is not None
        and (
            (base / _HEADS_DIR / f"{key}.txn").exists()
            or (key in legacy_heads and not (base / _HEADS_DIR / f"{key}.head").exists())
        )
    ) or (key in legacy_heads and _heads_dir(base, create=False) is None)

    if needs_lock:
        with _owner_lock(base, key):
            state, hashes, _, recovered = _read_owner(
                base,
                folder if folder.exists() else None,
                owner,
                key,
                legacy_head=legacy_heads.get(key),
                recover=True,
            )
    else:
        state, hashes, _, recovered = _read_owner(
            base,
            folder if folder.exists() else None,
            owner,
            key,
            legacy_head=legacy_heads.get(key),
            recover=False,
        )

    changed = []
    for path, expected in hashes.items():
        try:
            if _digest(root / owner, path) == expected:
                continue
        except (OSError, ValueError):
            pass
        changed.append(path)

    result = {**state, "changed": changed}
    if recovered:
        result["recovered"] = True
    return result


def recent(root: Path) -> list[dict]:
    """Return metadata for recent checkpoints without reading state.json bodies.

    Isolates corrupted or missing owner histories so healthy owners remain visible.
    """
    try:
        base = _folder(root, _STORE)
    except FileNotFoundError:
        return []

    keys, legacy_heads, _ = _collect_all_keys(base)
    rows = []

    for key in sorted(keys):
        folder = base / key
        try:
            head = _read_owner_head(base, key)
            if head is None:
                head = legacy_heads.get(key)
            txn = _read_owner_txn(base, key)

            if not folder.exists():
                if head is not None:
                    rows.append(
                        {
                            "owner": head.get("owner") or key,
                            "agent": "CORRUPTED",
                            "revision": -1,
                            "updated": "",
                            "error": f"Missing checkpoint history directory for expected revision {head['revision']}.",
                        }
                    )
                elif txn is not None:
                    rows.append(
                        {
                            "owner": txn.get("owner") or key,
                            "agent": "CORRUPTED",
                            "revision": -1,
                            "updated": "",
                            "error": f"Pending checkpoint transaction without history directory (revision {txn['revision']}).",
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
            if txn is not None:
                raise ValueError(
                    f"Interrupted checkpoint transaction (revision {txn['revision']}). Run resume to recover."
                )
            if head is not None:
                if meta["revision"] != head["revision"] or summary_sha != head["summary_sha256"]:
                    raise ValueError(_CORRUPT)
            elif sv == 2:
                raise ValueError(_CORRUPT)

            rows.append(meta)
        except (OSError, ValueError) as exc:
            rows.append(
                {
                    "owner": key,
                    "agent": "CORRUPTED",
                    "revision": -1,
                    "updated": "",
                    "error": str(exc),
                }
            )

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
    """Publish a complete revision atomically with per-owner locking and write-ahead head transaction."""
    owner = _owner(root, owner)
    state = _validate(data)
    revision = data["revision"]
    base = _folder(root, _STORE, create=True)
    owner_key = _key(owner)

    with _owner_lock(base, owner_key):
        legacy_heads, _ = _parse_legacy_ledger(base)
        folder = _folder(root, f"{_STORE}/{owner_key}", create=True)
        # Refuse to write over an unrecovered interrupted publish; clear only uncommitted stale txn
        txn = _read_owner_txn(base, owner_key)
        if txn is not None and (folder / f"{txn['revision']:012d}").exists():
            raise ValueError(
                f"Interrupted checkpoint publish detected for revision {txn['revision']}. "
                "Run resume first to finalize recovery before saving a new checkpoint."
            )
        current_state, _, prev_summary_sha, _ = _read_owner(
            base,
            folder,
            owner,
            owner_key,
            legacy_head=legacy_heads.get(owner_key),
            recover=True,
        )
        if current_state["revision"] != revision:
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
            _write_txn(base, owner, owner_key, meta["revision"], summary_sha)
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

            # Finalize per-owner independent head pointer, then clear txn marker
            try:
                _write_head(base, owner, owner_key, meta["revision"], summary_sha)
                head_updated = True
                _remove_txn(base, owner_key)
                txn_written = False
            except BaseException as exc:
                raise OSError(
                    f"Revision {meta['revision']} was published to disk, but updating head metadata failed ({exc}). "
                    "Run resume to finalize recovery before saving another checkpoint."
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
        return meta
