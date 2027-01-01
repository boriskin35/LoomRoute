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


EXCLUDED_DIRS = {".git", "node_modules"}
ENV_KEEP = {".env.example", ".env.template"}


def _is_link_or_junction(path: Path) -> bool:
    return path.is_symlink() or (hasattr(path, "is_junction") and path.is_junction())


def _is_reserved_name(name: str) -> bool:
    stem = name.split(".", 1)[0]
    return ntpath.isreserved(name) or ntpath.isreserved(stem)


def _is_excluded_name(name: str, is_dir: bool) -> bool:
    if is_dir and name in EXCLUDED_DIRS:
        return True
    low = name.lower()
    if not is_dir and (low == ".env" or (low.startswith(".env.") and low not in ENV_KEEP)):
        return True
    return False


def _validate_target_paths(src: Path, dst: Path) -> tuple[Path, Path]:
    if _is_link_or_junction(src):
        raise ValueError(f"Source path must not be a symlink or junction: {src}")
    if not src.exists():
        raise ValueError(f"Source path does not exist: {src}")
    if _is_link_or_junction(dst) or dst.exists():
        raise ValueError(f"Destination already exists (refusing to overwrite or merge): {dst}")

    src_res = src.resolve()
    dst_parent_res = dst.parent.resolve() if dst.parent.exists() else dst.parent
    dst_res = (dst_parent_res / dst.name) if isinstance(dst_parent_res, Path) else dst.resolve()

    if src_res == dst_res:
        raise ValueError("Source and destination paths must not be identical.")
    if src_res.is_dir():
        try:
            dst_res.relative_to(src_res)
            raise ValueError("Destination must not be nested inside source.")
        except ValueError as exc:
            if "nested" in str(exc):
                raise
        try:
            src_res.relative_to(dst_res)
            raise ValueError("Source must not be nested inside destination.")
        except ValueError as exc:
            if "nested" in str(exc):
                raise
    return src_res, dst


@dataclass(frozen=True)
class TreeInventory:
    files: dict[str, tuple[str, int]]  # rel_path -> (sha256, size)
    empty_dirs: tuple[str, ...]
    excluded: tuple[str, ...]


def scan_tree(root: Path, *, exclude_sensitive: bool = True) -> TreeInventory:
    """Scan a directory or file without following symlinks/junctions; record files, empty dirs, and exclusions."""
    if _is_link_or_junction(root):
        raise ValueError(f"Symlink or junction not allowed: {root}")
    info = root.lstat()
    if stat.S_ISREG(info.st_mode):
        if _is_reserved_name(root.name):
            raise ValueError(f"Windows reserved filename not allowed: {root.name}")
        if exclude_sensitive and _is_excluded_name(root.name, is_dir=False):
            return TreeInventory(files={}, empty_dirs=(), excluded=(root.name,))
        with root.open("rb") as stream:
            digest = hashlib.file_digest(stream, "sha256").hexdigest()
        return TreeInventory(files={root.name: (digest, info.st_size)}, empty_dirs=(), excluded=())
    if not stat.S_ISDIR(info.st_mode):
        raise ValueError(f"Unsupported special file type: {root}")

    files: dict[str, tuple[str, int]] = {}
    empty_dirs: list[str] = []
    excluded: list[str] = []

    for dirpath, dirnames, filenames in os.walk(root, topdown=True, followlinks=False):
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
        files=dict(sorted(files.items())),
        empty_dirs=tuple(sorted(empty_dirs)),
        excluded=tuple(sorted(excluded)),
    )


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


def verify_backup(src: Path, backup: Path) -> bool:
    """Verify that backup contains a complete, hash-verified copy of EVERY item in src (including excluded items)."""
    if not backup.exists() or _is_link_or_junction(backup):
        return False
    src_full = scan_tree(src, exclude_sensitive=False)
    bak_full = scan_tree(backup, exclude_sensitive=False)
    return src_full.files == bak_full.files and src_full.empty_dirs == bak_full.empty_dirs


def safe_copy(src: Path, dst: Path, *, exclude_sensitive: bool = True) -> dict:
    """Copy src -> new dst with full inventory & SHA-256 verification. Never deletes src."""
    src_res, dst_path = _validate_target_paths(src, dst)
    before = scan_tree(src_res, exclude_sensitive=exclude_sensitive)

    if src_res.is_file():
        if before.excluded:
            raise ValueError(f"Source file is excluded by SAFE_COPY policy: {before.excluded[0]}")
        _copy_file_synced(src_res, dst_path)
    else:
        dst_path.mkdir(parents=True, exist_ok=False)
        for rel_dir in before.empty_dirs:
            (dst_path / rel_dir).mkdir(parents=True, exist_ok=True)
        for rel_file in before.files:
            _copy_file_synced(src_res / rel_file, dst_path / rel_file)

    copied = scan_tree(dst_path, exclude_sensitive=False)
    after = scan_tree(src_res, exclude_sensitive=exclude_sensitive)

    if copied.files != before.files or copied.empty_dirs != before.empty_dirs:
        raise ValueError("Verification failed: destination inventory does not match source.")
    if after.files != before.files or after.empty_dirs != before.empty_dirs or after.excluded != before.excluded:
        raise ValueError("Verification failed: source changed during copy.")

    return {
        "mode": "copy",
        "source": str(src_res),
        "destination": str(dst_path),
        "verified": True,
        "deleted_source": False,
        "files_copied": len(before.files),
        "empty_dirs_copied": len(before.empty_dirs),
        "excluded": list(before.excluded),
    }


def safe_move(
    src: Path,
    dst: Path,
    *,
    backup: Path | None = None,
    confirm_delete: bool = False,
    exclude_sensitive: bool = True,
    pre_delete_hook=None,
) -> dict:
    """Copy, verify, check backup completeness, re-verify source stability, and only then delete src."""
    src_res, dst_path = _validate_target_paths(src, dst)
    before = scan_tree(src_res, exclude_sensitive=exclude_sensitive)

    result = safe_copy(src_res, dst_path, exclude_sensitive=exclude_sensitive)

    if not confirm_delete:
        raise ValueError(
            "Copy succeeded and verified, but confirm_delete=True is required before removing source."
        )

    if backup is None:
        raise ValueError("SAFE_MOVE requires a verified backup path before deleting source.")
    if not verify_backup(src_res, backup):
        raise ValueError(
            "Backup verification failed (missing, incomplete, or mismatched). Refusing to delete source."
        )

    if pre_delete_hook is not None:
        pre_delete_hook()

    # Re-verify source immediately before deletion (limits, does not claim to eliminate all OS races)
    final_src = scan_tree(src_res, exclude_sensitive=exclude_sensitive)
    if (
        final_src.files != before.files
        or final_src.empty_dirs != before.empty_dirs
        or final_src.excluded != before.excluded
    ):
        raise ValueError("Source changed after copy/confirmation. Refusing to delete source.")

    final_dst = scan_tree(dst_path, exclude_sensitive=False)
    if final_dst.files != before.files or final_dst.empty_dirs != before.empty_dirs:
        raise ValueError("Destination changed before deletion. Refusing to delete source.")

    if src_res.is_file():
        src_res.unlink()
    else:
        shutil.rmtree(src_res)

    result["mode"] = "move"
    result["deleted_source"] = True
    result["backup_verified"] = True
    return result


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

    args = parser.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")
    try:
        if args.mode == "copy":
            out = safe_copy(
                Path(args.source),
                Path(args.destination),
                exclude_sensitive=not args.include_sensitive,
            )
        else:
            out = safe_move(
                Path(args.source),
                Path(args.destination),
                backup=Path(args.backup),
                confirm_delete=args.confirm_delete,
                exclude_sensitive=not args.include_sensitive,
            )
    except (OSError, ValueError) as exc:
        print(json.dumps({"error": str(exc)}, ensure_ascii=False))
        return 1
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
