"""Cross-platform SAFE_COPY / SAFE_MOVE verifier and executor. Python 3.13+, stdlib only."""

import argparse
from dataclasses import dataclass
import hashlib
import json
import ntpath
import os
from pathlib import Path
import shutil
import stat
import sys
import uuid


EXCLUDED_DIRS = {".git", "node_modules"}
ENV_KEEP = {".env.example", ".env.template"}


def _is_link_or_junction(path: Path) -> bool:
    return path.is_symlink() or (hasattr(path, "is_junction") and path.is_junction())


def _is_reserved_name(name: str) -> bool:
    if not name:
        return False
    stem = name.split(".", 1)[0]
    return ntpath.isreserved(name) or ntpath.isreserved(stem)


def _is_excluded_name(name: str, is_dir: bool) -> bool:
    if is_dir and name in EXCLUDED_DIRS:
        return True
    low = name.lower()
    if not is_dir and (low == ".env" or (low.startswith(".env.") and low not in ENV_KEEP)):
        return True
    return False


def _resolve_full(path: Path) -> tuple[Path, list[str]]:
    """Normalize a path completely (including non-existent suffix segments) and return (canonical_path, new_parts)."""
    abs_path = Path(os.path.abspath(path))
    tail: list[str] = []
    cur = abs_path
    while not cur.exists() and not _is_link_or_junction(cur):
        parent = cur.parent
        if parent == cur:
            break
        tail.append(cur.name)
        cur = parent
    if _is_link_or_junction(cur) and not cur.exists():
        raise ValueError(f"Broken symlink or junction in path ancestor: {cur}")
    resolved_ancestor = cur.resolve()
    new_parts = list(reversed(tail))
    full = resolved_ancestor.joinpath(*new_parts) if new_parts else resolved_ancestor
    return full, new_parts


def _check_reserved_new_parts(path: Path, new_parts: list[str], label: str) -> None:
    if _is_reserved_name(path.name):
        raise ValueError(f"Windows reserved name not allowed in {label}: {path.name}")
    for part in new_parts:
        if _is_reserved_name(part):
            raise ValueError(f"Windows reserved name not allowed in {label}: {part}")


def _ensure_disjoint(a: Path, b: Path, label_a: str, label_b: str) -> None:
    if a == b:
        raise ValueError(f"{label_a} and {label_b} paths must not be identical.")
    if a.is_relative_to(b):
        raise ValueError(f"{label_a} must not be inside {label_b}.")
    if b.is_relative_to(a):
        raise ValueError(f"{label_b} must not be inside {label_a}.")
    if a.exists() and b.exists():
        try:
            if os.path.samefile(a, b):
                raise ValueError(f"{label_a} and {label_b} refer to the same physical object.")
        except OSError:
            pass


def _validate_copy_paths(src: Path, dst: Path) -> tuple[Path, Path]:
    # Check Windows reserved names BEFORE os.path.abspath() / .exists()
    # (on Windows, os.path.abspath(".../CON") rewrites to "\\\\.\\CON" and .exists() returns True)
    for label, raw in (("source", src), ("destination", dst)):
        for part in raw.parts:
            if _is_reserved_name(part):
                raise ValueError(f"Windows reserved name not allowed in {label}: {part}")
    if _is_link_or_junction(src):
        raise ValueError(f"Source path must not be a symlink or junction: {src}")
    if not src.exists():
        raise ValueError(f"Source path does not exist: {src}")
    if _is_link_or_junction(dst) or dst.exists():
        raise ValueError(f"Destination already exists (refusing to overwrite or merge): {dst}")

    src_res, _ = _resolve_full(src)
    dst_res, dst_new_parts = _resolve_full(dst)

    _check_reserved_new_parts(src_res, [], "source")
    _check_reserved_new_parts(dst_res, dst_new_parts, "destination")
    _ensure_disjoint(src_res, dst_res, "Source", "destination")
    return src_res, dst_res


def _validate_backup_path(src_res: Path, dst_res: Path, backup: Path | None) -> Path:
    if backup is None:
        raise ValueError("A verified independent backup path is required before deleting source.")
    if _is_link_or_junction(backup):
        raise ValueError(f"Backup path must not be a symlink or junction: {backup}")
    if not backup.exists():
        raise ValueError(f"Backup path does not exist: {backup}")
    bak_res, _ = _resolve_full(backup)
    _ensure_disjoint(src_res, bak_res, "Source", "backup")
    _ensure_disjoint(dst_res, bak_res, "Destination", "backup")

    src_is_file = src_res.is_file()
    bak_is_file = bak_res.is_file()
    if src_is_file != bak_is_file:
        raise ValueError(
            "Backup object type does not match source (file vs directory mismatch)."
        )
    return bak_res


@dataclass(frozen=True)
class TreeInventory:
    kind: str  # "file" or "dir"
    files: dict[str, tuple[str, int]]  # rel_path -> (sha256, size); "." for single file
    empty_dirs: tuple[str, ...]
    excluded: tuple[str, ...]


def _raise_walk_error(err: OSError) -> None:
    target = err.filename or str(err)
    raise PermissionError(f"Unable to read directory during SAFE_COPY scan: {target}") from err


def scan_tree(root: Path, *, exclude_sensitive: bool = True) -> TreeInventory:
    """Scan a directory or file without following symlinks/junctions; abort on any unreadable directory."""
    if _is_link_or_junction(root):
        raise ValueError(f"Symlink or junction not allowed: {root}")
    info = root.lstat()
    if _is_reserved_name(root.name):
        raise ValueError(f"Windows reserved name not allowed: {root.name}")

    if stat.S_ISREG(info.st_mode):
        if exclude_sensitive and _is_excluded_name(root.name, is_dir=False):
            return TreeInventory(kind="file", files={}, empty_dirs=(), excluded=(root.name,))
        with root.open("rb") as stream:
            digest = hashlib.file_digest(stream, "sha256").hexdigest()
        return TreeInventory(
            kind="file",
            files={".": (digest, info.st_size)},
            empty_dirs=(),
            excluded=(),
        )

    if not stat.S_ISDIR(info.st_mode):
        raise ValueError(f"Unsupported special file type: {root}")

    if exclude_sensitive and _is_excluded_name(root.name, is_dir=True):
        raise ValueError(
            f"Source directory '{root.name}' is excluded by SAFE_COPY policy. "
            "Pass --include-sensitive to copy it explicitly."
        )

    files: dict[str, tuple[str, int]] = {}
    empty_dirs: list[str] = []
    excluded: list[str] = []

    for dirpath, dirnames, filenames in os.walk(
        root, topdown=True, followlinks=False, onerror=_raise_walk_error
    ):
        current = Path(dirpath)
        rel_dir = current.relative_to(root).as_posix()

        kept_dirs: list[str] = []
        included_children = 0

        for d in sorted(dirnames):
            full = current / d
            rel = d if rel_dir == "." else f"{rel_dir}/{d}"
            if _is_reserved_name(d):
                raise ValueError(f"Windows reserved directory name not allowed: {rel}")
            if _is_link_or_junction(full):
                raise ValueError(f"Symlink or junction not allowed during SAFE_COPY: {rel}")
            if exclude_sensitive and _is_excluded_name(d, is_dir=True):
                excluded.append(rel + "/")
                continue
            kept_dirs.append(d)
            included_children += 1
        dirnames[:] = kept_dirs

        for f in sorted(filenames):
            full = current / f
            rel = f if rel_dir == "." else f"{rel_dir}/{f}"
            if _is_reserved_name(f):
                raise ValueError(f"Windows reserved filename not allowed: {rel}")
            if _is_link_or_junction(full):
                raise ValueError(f"Symlink or junction not allowed during SAFE_COPY: {rel}")
            st = full.lstat()
            if not stat.S_ISREG(st.st_mode):
                raise ValueError(f"Unsupported special file not allowed during SAFE_COPY: {rel}")
            if exclude_sensitive and _is_excluded_name(f, is_dir=False):
                excluded.append(rel)
                continue
            with full.open("rb") as stream:
                digest = hashlib.file_digest(stream, "sha256").hexdigest()
            files[rel] = (digest, st.st_size)
            included_children += 1

        if rel_dir != "." and included_children == 0:
            empty_dirs.append(rel_dir)

    return TreeInventory(
        kind="dir",
        files=dict(sorted(files.items())),
        empty_dirs=tuple(sorted(empty_dirs)),
        excluded=tuple(sorted(excluded)),
    )


def _inventories_match(a: TreeInventory, b: TreeInventory) -> bool:
    return a.kind == b.kind and a.files == b.files and a.empty_dirs == b.empty_dirs


def _copy_file_synced(src: Path, dst: Path) -> None:
    dst.parent.mkdir(parents=True, exist_ok=True)
    with src.open("rb") as fin, dst.open("xb") as fout:
        shutil.copyfileobj(fin, fout)
        fout.flush()
        os.fsync(fout.fileno())
    try:
        shutil.copystat(src, dst)
    except OSError:
        pass


def _publish_staging(staging: Path, dst: Path, is_file: bool) -> None:
    if _is_link_or_junction(dst) or dst.exists():
        raise ValueError(f"Destination appeared concurrently (refusing to overwrite): {dst}")
    if os.name == "nt":
        # Windows rename refuses an existing file or directory atomically
        staging.rename(dst)
        return
    if is_file:
        # Atomic non-overwriting file publish on POSIX
        os.link(staging, dst)
        staging.unlink()
        return
    # Atomic non-overwriting directory publish on Linux/macOS (refuses even an empty target dir — Z04)
    import ctypes

    libc = ctypes.CDLL(None, use_errno=True)
    src_b = os.fsencode(staging)
    dst_b = os.fsencode(dst)
    if sys.platform.startswith("linux") and hasattr(libc, "renameat2"):
        fn = libc.renameat2
        fn.argtypes = [ctypes.c_int, ctypes.c_char_p, ctypes.c_int, ctypes.c_char_p, ctypes.c_uint]
        fn.restype = ctypes.c_int
        res = fn(-100, src_b, -100, dst_b, 1)  # AT_FDCWD=-100, RENAME_NOREPLACE=1
    elif sys.platform == "darwin" and hasattr(libc, "renamex_np"):
        fn = libc.renamex_np
        fn.argtypes = [ctypes.c_char_p, ctypes.c_char_p, ctypes.c_uint]
        fn.restype = ctypes.c_int
        res = fn(src_b, dst_b, 4)  # RENAME_EXCL=4
    else:
        raise OSError("No exclusive non-overwriting directory rename available on this platform. Source preserved.")
    if res != 0:
        err = ctypes.get_errno()
        raise OSError(err, os.strerror(err), str(dst))


def _backup_is_independent(backup: Path, expected: TreeInventory) -> bool:
    """Verify backup matches full source AND contains no hardlinks sharing inodes with originals (K01)."""
    bak_full = scan_tree(backup, exclude_sensitive=False)
    if not _inventories_match(bak_full, expected):
        return False
    for rel in expected.files:
        item = backup / rel if rel else backup
        if item.lstat().st_nlink != 1:
            return False
    return True


def verify_backup(src: Path, backup: Path) -> bool:
    """Verify that an independent backup matches EVERY item in src (including excluded items) and object type."""
    if _is_link_or_junction(src) or _is_link_or_junction(backup):
        return False
    if not src.exists() or not backup.exists():
        return False
    src_res, _ = _resolve_full(src)
    bak_res, _ = _resolve_full(backup)
    try:
        _ensure_disjoint(src_res, bak_res, "Source", "backup")
    except ValueError:
        return False
    if src_res.is_file() != bak_res.is_file():
        return False
    src_full = scan_tree(src_res, exclude_sensitive=False)
    return _backup_is_independent(bak_res, src_full)


def safe_copy(src: Path, dst: Path, *, exclude_sensitive: bool = True) -> dict:
    """Copy src -> new dst via sibling staging path with full SHA-256 + empty-dir verification. Never deletes src."""
    src_res, dst_res = _validate_copy_paths(src, dst)
    before = scan_tree(src_res, exclude_sensitive=exclude_sensitive)

    if before.kind == "file" and before.excluded:
        raise ValueError(f"Source file is excluded by SAFE_COPY policy: {before.excluded[0]}")

    dst_res.parent.mkdir(parents=True, exist_ok=True)
    staging = dst_res.parent / f".safecopy-tmp-{dst_res.name}-{uuid.uuid4().hex}"
    published = False

    try:
        if before.kind == "file":
            _copy_file_synced(src_res, staging)
        else:
            staging.mkdir(parents=False, exist_ok=False)
            for rel_dir in before.empty_dirs:
                (staging / rel_dir).mkdir(parents=True, exist_ok=True)
            for rel_file in before.files:
                _copy_file_synced(src_res / rel_file, staging / rel_file)

        copied = scan_tree(staging, exclude_sensitive=False)
        after = scan_tree(src_res, exclude_sensitive=exclude_sensitive)

        if not _inventories_match(copied, before):
            raise ValueError("Verification failed: staged copy inventory does not match source.")
        if not _inventories_match(after, before) or after.excluded != before.excluded:
            raise ValueError("Verification failed: source changed during copy.")

        _publish_staging(staging, dst_res, is_file=(before.kind == "file"))
        published = True
    except BaseException as exc:
        if not published and (staging.exists() or _is_link_or_junction(staging)):
            try:
                if staging.is_dir() and not _is_link_or_junction(staging):
                    shutil.rmtree(staging)
                else:
                    staging.unlink(missing_ok=True)
            except OSError as cleanup_err:
                exc.add_note(
                    f"Incomplete staging copy could not be removed automatically at: {staging} ({cleanup_err})"
                )
        raise

    return {
        "mode": "copy",
        "source": str(src_res),
        "destination": str(dst_res),
        "verified": True,
        "deleted_source": False,
        "files_copied": len(before.files),
        "empty_dirs_copied": len(before.empty_dirs),
        "excluded": list(before.excluded),
    }


def _verify_and_remove_source(
    src_res: Path,
    dst_res: Path,
    bak_res: Path,
    before_full: TreeInventory,
    before_copy: TreeInventory,
    *,
    exclude_sensitive: bool,
    pre_delete_hook=None,
) -> None:
    if pre_delete_hook is not None:
        pre_delete_hook()

    # 1. Re-verify FULL source (including excluded .env / .git files!)
    final_src_full = scan_tree(src_res, exclude_sensitive=False)
    if not _inventories_match(final_src_full, before_full):
        raise ValueError("Source changed (including excluded files) before deletion. Refusing to delete source.")

    # 2. Re-verify FULL independent backup (no hardlinks) right before deletion
    if _is_link_or_junction(bak_res) or not bak_res.exists():
        raise ValueError("Backup disappeared before deletion. Refusing to delete source.")
    if bak_res.is_file() != src_res.is_file():
        raise ValueError("Backup object type changed before deletion. Refusing to delete source.")
    if not _backup_is_independent(bak_res, final_src_full):
        raise ValueError(
            "Backup no longer matches full source (or contains hardlinked files) before deletion. Refusing to delete source."
        )

    # 3. Re-verify destination copy matches non-excluded source set
    if _is_link_or_junction(dst_res) or not dst_res.exists():
        raise ValueError("Destination disappeared before deletion. Refusing to delete source.")
    final_dst = scan_tree(dst_res, exclude_sensitive=False)
    if not _inventories_match(final_dst, before_copy):
        raise ValueError("Destination changed before deletion. Refusing to delete source.")

    if src_res.is_file():
        src_res.unlink()
    else:
        shutil.rmtree(src_res)


def safe_move(
    src: Path,
    dst: Path,
    *,
    backup: Path | None = None,
    confirm_delete: bool = False,
    exclude_sensitive: bool = True,
    pre_delete_hook=None,
) -> dict:
    """Validate all 3 disjoint paths and backup BEFORE copying, copy via staging, re-verify all 3, then delete src."""
    if not confirm_delete:
        raise ValueError(
            "SAFE_MOVE requires confirm_delete=True before starting (use 'copy' first if you have not confirmed deletion yet)."
        )

    src_res, dst_res = _validate_copy_paths(src, dst)
    bak_res = _validate_backup_path(src_res, dst_res, backup)

    before_full = scan_tree(src_res, exclude_sensitive=False)
    before_copy = scan_tree(src_res, exclude_sensitive=exclude_sensitive)

    if not _backup_is_independent(bak_res, before_full):
        raise ValueError(
            "Backup verification failed (missing, incomplete, hardlinked, or mismatched). Refusing to copy or delete source."
        )

    result = safe_copy(src_res, dst_res, exclude_sensitive=exclude_sensitive)

    _verify_and_remove_source(
        src_res,
        dst_res,
        bak_res,
        before_full,
        before_copy,
        exclude_sensitive=exclude_sensitive,
        pre_delete_hook=pre_delete_hook,
    )

    result["mode"] = "move"
    result["deleted_source"] = True
    result["backup_verified"] = True
    return result


def finalize_move(
    src: Path,
    dst: Path,
    *,
    backup: Path | None = None,
    confirm_delete: bool = False,
    exclude_sensitive: bool = True,
    pre_delete_hook=None,
) -> dict:
    """Complete a two-step archive/move: re-verify existing copy, independent backup, and source, then delete src."""
    if not confirm_delete:
        raise ValueError("verify-delete requires confirm_delete=True before removing source.")
    if _is_link_or_junction(src) or not src.exists():
        raise ValueError(f"Source path does not exist or is a symlink/junction: {src}")
    if _is_link_or_junction(dst) or not dst.exists():
        raise ValueError(f"Existing destination copy not found or is a symlink/junction: {dst}")

    src_res, _ = _resolve_full(src)
    dst_res, _ = _resolve_full(dst)
    _ensure_disjoint(src_res, dst_res, "Source", "destination")
    bak_res = _validate_backup_path(src_res, dst_res, backup)

    before_full = scan_tree(src_res, exclude_sensitive=False)
    before_copy = scan_tree(src_res, exclude_sensitive=exclude_sensitive)
    if before_copy.kind == "file" and before_copy.excluded:
        raise ValueError(f"Source file is excluded by SAFE_COPY policy: {before_copy.excluded[0]}")

    _verify_and_remove_source(
        src_res,
        dst_res,
        bak_res,
        before_full,
        before_copy,
        exclude_sensitive=exclude_sensitive,
        pre_delete_hook=pre_delete_hook,
    )

    return {
        "mode": "verify-delete",
        "source": str(src_res),
        "destination": str(dst_res),
        "backup": str(bak_res),
        "verified": True,
        "backup_verified": True,
        "deleted_source": True,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="LoomRoute SAFE_COPY / SAFE_MOVE verifier")
    sub = parser.add_subparsers(dest="mode", required=True)

    p_copy = sub.add_parser("copy")
    p_copy.add_argument("source")
    p_copy.add_argument("destination")
    p_copy.add_argument("--include-sensitive", action="store_true")

    p_move = sub.add_parser("move")
    p_move.add_argument("source")
    p_move.add_argument("destination")
    p_move.add_argument("--backup", required=True)
    p_move.add_argument("--confirm-delete", action="store_true")
    p_move.add_argument("--include-sensitive", action="store_true")

    p_fin = sub.add_parser("verify-delete")
    p_fin.add_argument("source")
    p_fin.add_argument("destination")
    p_fin.add_argument("--backup", required=True)
    p_fin.add_argument("--confirm-delete", action="store_true")
    p_fin.add_argument("--include-sensitive", action="store_true")

    args = parser.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")
    try:
        if args.mode == "copy":
            out = safe_copy(
                Path(args.source),
                Path(args.destination),
                exclude_sensitive=not args.include_sensitive,
            )
        elif args.mode == "move":
            out = safe_move(
                Path(args.source),
                Path(args.destination),
                backup=Path(args.backup),
                confirm_delete=args.confirm_delete,
                exclude_sensitive=not args.include_sensitive,
            )
        else:
            out = finalize_move(
                Path(args.source),
                Path(args.destination),
                backup=Path(args.backup),
                confirm_delete=args.confirm_delete,
                exclude_sensitive=not args.include_sensitive,
            )
    except (OSError, ValueError) as exc:
        error = {"error": str(exc)}
        if notes := getattr(exc, "__notes__", None):
            error["details"] = notes
        print(json.dumps(error, ensure_ascii=False))
        return 1
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
