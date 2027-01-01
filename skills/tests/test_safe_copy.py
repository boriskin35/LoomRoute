"""SAFE_COPY / SAFE_MOVE (S01-S08, K01-K04, Z01-Z07) and Git privacy (.gitignore, G01-G02) tests."""

import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from loomroute import ROOT
import loomroute_safecopy as sc


def _write(path: Path, content: str):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


class SafeCopyTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name).resolve()
        self.src = self.base / "src-proj"
        self.dst = self.base / "dst-proj"
        self.bak = self.base / "backup-proj"
        _write(self.src / "index.html", "<h1>Hello</h1>\n")
        _write(self.src / "sub/app.js", "console.log(1);\n")
        (self.src / "empty-folder").mkdir(parents=True)

    def test_s01_z01_rejects_identical_and_nested_relative_paths_before_mkdir(self):
        with self.assertRaises(ValueError):
            sc.safe_copy(self.src, self.src)
        with self.assertRaises(ValueError):
            sc.safe_copy(self.src, self.src / "inside")
        nested_src = self.base / "parent/child"
        _write(nested_src / "a.txt", "x")
        with self.assertRaises(ValueError):
            sc.safe_copy(nested_src, self.base / "parent")

        # Z01: Relative paths z and z/new/sub where z/new does NOT exist yet
        z_dir = self.base / "z"
        _write(z_dir / "keep.txt", "orig")
        old_cwd = Path.cwd()
        try:
            os.chdir(self.base)
            with self.assertRaises(ValueError):
                sc.safe_copy(Path("z"), Path("z/new/sub"))
        finally:
            os.chdir(old_cwd)
        self.assertFalse((z_dir / "new").exists())
        self.assertEqual([p.name for p in z_dir.iterdir()], ["keep.txt"])

    def test_z02_folder_named_nested_is_allowed(self):
        nested_parent = self.base / "nested-parent"
        x_dir = nested_parent / "x"
        dst_dir = nested_parent / "nested-folder"
        _write(x_dir / "hello.txt", "ok")
        res = sc.safe_copy(x_dir, dst_dir)
        self.assertTrue(res["verified"])
        self.assertEqual((dst_dir / "hello.txt").read_text(encoding="utf-8"), "ok")

    def test_z03_copy_single_file_to_new_name_succeeds(self):
        first = self.base / "first.txt"
        second = self.base / "copy.txt"
        _write(first, "exact bytes\n")
        res = sc.safe_copy(first, second)
        self.assertTrue(res["verified"])
        self.assertEqual(second.read_text(encoding="utf-8"), "exact bytes\n")

    def test_z04_partial_copy_failure_leaves_no_incomplete_destination(self):
        real_copy = sc._copy_file_synced
        calls = {"n": 0}

        def fail_on_second(s: Path, d: Path):
            calls["n"] += 1
            if calls["n"] == 2:
                raise OSError("No space left on device")
            return real_copy(s, d)

        with patch.object(sc, "_copy_file_synced", side_effect=fail_on_second):
            with self.assertRaisesRegex(OSError, "No space"):
                sc.safe_copy(self.src, self.dst)

        # Destination must NOT exist half-copied, and retry must succeed cleanly
        self.assertFalse(self.dst.exists())
        self.assertEqual(list(self.base.glob(".safecopy-tmp-*")), [])
        self.assertTrue(sc.safe_copy(self.src, self.dst)["verified"])

    def test_z05_root_excluded_directories_rejected_unless_include_sensitive(self):
        for name in (".git", "node_modules"):
            root_exc = self.base / name
            _write(root_exc / "data.txt", "internal")
            with self.subTest(name=name):
                with self.assertRaisesRegex(ValueError, "excluded"):
                    sc.safe_copy(root_exc, self.base / f"out-{name}")
                # Explicit --include-sensitive succeeds
                res = sc.safe_copy(root_exc, self.base / f"inc-{name}", exclude_sensitive=False)
                self.assertTrue(res["verified"])

    def test_z06_reserved_windows_names_rejected_in_destination_on_all_os(self):
        with self.assertRaisesRegex(ValueError, "reserved"):
            sc.safe_copy(self.src, self.base / "CON")
        with self.assertRaisesRegex(ValueError, "reserved"):
            sc.safe_copy(self.src, self.base / "NUL" / "sub")
        # Neighboring non-reserved names remain valid
        self.assertTrue(sc.safe_copy(self.src, self.base / "CONSOLE")["verified"])

    def test_k01_rejects_backup_equal_to_source_or_destination_and_file_vs_dir_mismatch(self):
        _write(self.src / ".env", "SECRET=1\n")

        # backup == src
        self.assertFalse(sc.verify_backup(self.src, self.src))
        with self.assertRaises(ValueError):
            sc.safe_move(self.src, self.dst, backup=self.src, confirm_delete=True)
        self.assertTrue((self.src / ".env").is_file())
        self.assertFalse(self.dst.exists())

        # backup nested inside src
        with self.assertRaises(ValueError):
            sc.safe_move(self.src, self.dst, backup=self.src / "sub", confirm_delete=True)
        self.assertTrue((self.src / ".env").is_file())

        # backup == dst
        with self.assertRaises(ValueError):
            sc.safe_move(self.src, self.dst, backup=self.dst, confirm_delete=True)
        self.assertTrue((self.src / ".env").is_file())

        # Single file vs directory containing only that file must NOT match
        single = self.base / "solo.txt"
        dir_with_solo = self.base / "dir-solo"
        _write(single, "same content")
        _write(dir_with_solo / "solo.txt", "same content")
        self.assertFalse(sc.verify_backup(single, dir_with_solo))
        with self.assertRaisesRegex(ValueError, "type does not match"):
            sc.safe_move(single, self.base / "solo-dst.txt", backup=dir_with_solo, confirm_delete=True)
        self.assertTrue(single.is_file())

    def test_k02_unreadable_subdirectory_aborts_copy_verify_and_move(self):
        secret_dir = self.src / "locked"
        _write(secret_dir / "hidden.txt", "data")
        # Create an incomplete backup missing locked/hidden.txt
        _write(self.bak / "index.html", "<h1>Hello</h1>\n")
        _write(self.bak / "sub/app.js", "console.log(1);\n")
        (self.bak / "empty-folder").mkdir(parents=True)

        # Deterministic cross-platform simulation of os.walk calling onerror on an unreadable dir
        real_walk = os.walk

        def walk_with_error(top, *args, **kwargs):
            onerror = kwargs.get("onerror")
            if Path(top).resolve() == self.src.resolve():
                err = PermissionError(13, "Permission denied", str(secret_dir))
                if onerror is not None:
                    onerror(err)
            yield from real_walk(top, *args, **kwargs)

        with patch.object(os, "walk", side_effect=walk_with_error):
            with self.assertRaises(PermissionError):
                sc.safe_copy(self.src, self.dst)
            self.assertFalse(self.dst.exists())
            with self.assertRaises(PermissionError):
                sc.verify_backup(self.src, self.bak)
            with self.assertRaises(PermissionError):
                sc.safe_move(self.src, self.dst, backup=self.bak, confirm_delete=True)
            self.assertTrue((secret_dir / "hidden.txt").is_file())

        # Also test real POSIX chmod 0o000 when running as non-root on Unix
        if os.name != "nt" and getattr(os, "geteuid", lambda: 1)() != 0:
            secret_dir.chmod(0o000)
            try:
                with self.assertRaises(PermissionError):
                    sc.safe_copy(self.src, self.dst)
                self.assertFalse(self.dst.exists())
            finally:
                secret_dir.chmod(0o755)

    def test_k03_modified_excluded_env_or_git_blocks_delete(self):
        _write(self.src / ".env", "KEY=v1\n")
        _write(self.src / ".git/HEAD", "ref: refs/heads/v1\n")
        sc.safe_copy(self.src, self.bak, exclude_sensitive=False)

        def mutate_excluded():
            _write(self.src / ".env", "KEY=v2\n")
            _write(self.src / ".git/HEAD", "ref: refs/heads/v2\n")

        with self.assertRaisesRegex(ValueError, "Source changed"):
            sc.safe_move(
                self.src,
                self.dst,
                backup=self.bak,
                confirm_delete=True,
                pre_delete_hook=mutate_excluded,
            )
        self.assertTrue(self.src.exists())
        self.assertEqual((self.src / ".env").read_text(encoding="utf-8"), "KEY=v2\n")

    def test_k04_deleted_or_degraded_backup_before_delete_blocks_removal(self):
        _write(self.src / ".env", "KEY=v1\n")
        sc.safe_copy(self.src, self.bak, exclude_sensitive=False)

        # Case 1: entire backup disappears before source deletion
        with self.assertRaisesRegex(ValueError, "Backup disappeared"):
            sc.safe_move(
                self.src,
                self.dst,
                backup=self.bak,
                confirm_delete=True,
                pre_delete_hook=lambda: shutil.rmtree(self.bak),
            )
        self.assertTrue((self.src / ".env").is_file())

        # Case 2: only .env inside backup disappears before source deletion
        sc.safe_copy(self.src, self.bak, exclude_sensitive=False)
        dst2 = self.base / "dst-proj-2"
        with self.assertRaisesRegex(ValueError, "Backup no longer matches"):
            sc.safe_move(
                self.src,
                dst2,
                backup=self.bak,
                confirm_delete=True,
                pre_delete_hook=lambda: (self.bak / ".env").unlink(),
            )
        self.assertTrue((self.src / ".env").is_file())

    def test_s02_rejects_existing_destination_without_overwrite(self):
        _write(self.dst / "existing.txt", "keep")
        with self.assertRaises(ValueError):
            sc.safe_copy(self.src, self.dst)
        self.assertEqual((self.dst / "existing.txt").read_text(encoding="utf-8"), "keep")

    def test_s03_verifies_empty_dirs_and_rejects_symlinks_or_junctions(self):
        res = sc.safe_copy(self.src, self.dst)
        self.assertTrue(res["verified"])
        self.assertEqual(res["empty_dirs_copied"], 1)
        self.assertTrue((self.dst / "empty-folder").is_dir())

        outside = self.base / "outside-dir"
        _write(outside / "secret.txt", "nope")
        link_path = self.src / "bad-link"
        created_link = False
        try:
            link_path.symlink_to(outside)
            created_link = True
        except OSError:
            if os.name == "nt":
                subprocess.run(
                    ["cmd.exe", "/c", "mklink", "/J", str(link_path), str(outside)],
                    capture_output=True,
                    check=True,
                )
                created_link = True
        if created_link:
            with self.assertRaises(ValueError):
                sc.safe_copy(self.src, self.base / "dst-with-link")

    def test_s04_excluded_git_and_env_block_delete_unless_in_verified_backup(self):
        _write(self.src / ".git/HEAD", "ref: refs/heads/main\n")
        _write(self.src / ".env", "SECRET=do-not-copy\n")
        _write(self.src / ".env.example", "SECRET=placeholder\n")

        res = sc.safe_copy(self.src, self.dst)
        self.assertTrue(res["verified"])
        self.assertFalse((self.dst / ".git").exists())
        self.assertFalse((self.dst / ".env").exists())
        self.assertTrue((self.dst / ".env.example").is_file())
        self.assertIn(".git/", res["excluded"])
        self.assertIn(".env", res["excluded"])

        sc.safe_copy(self.src, self.bak, exclude_sensitive=True)
        with self.assertRaisesRegex(ValueError, "Backup verification failed"):
            sc.safe_move(self.src, self.base / "dst-move-fail", backup=self.bak, confirm_delete=True)
        self.assertTrue(self.src.exists())
        self.assertTrue((self.src / ".env").is_file())
        self.assertFalse((self.base / "dst-move-fail").exists())

    def test_s05_source_modified_before_delete_blocks_removal(self):
        sc.safe_copy(self.src, self.bak, exclude_sensitive=False)

        def mutate_source():
            _write(self.src / "index.html", "<h1>Changed after copy!</h1>\n")

        with self.assertRaisesRegex(ValueError, "Source changed"):
            sc.safe_move(
                self.src,
                self.dst,
                backup=self.bak,
                confirm_delete=True,
                pre_delete_hook=mutate_source,
            )
        self.assertTrue(self.src.exists())

    def test_s06_incomplete_or_missing_backup_blocks_removal(self):
        with self.assertRaisesRegex(ValueError, "backup"):
            sc.safe_move(self.src, self.dst, backup=None, confirm_delete=True)
        self.assertTrue(self.src.exists())
        self.assertFalse(self.dst.exists())

        _write(self.bak / "index.html", "<h1>Hello</h1>\n")
        (self.bak / "empty-folder").mkdir(parents=True)
        with self.assertRaisesRegex(ValueError, "Backup verification failed"):
            sc.safe_move(self.src, self.base / "dst2", backup=self.bak, confirm_delete=True)
        self.assertTrue(self.src.exists())
        self.assertFalse((self.base / "dst2").exists())

    def test_s07_z07_missing_confirmation_does_not_create_dead_end_and_verify_delete_completes_two_step(self):
        sc.safe_copy(self.src, self.bak, exclude_sensitive=False)
        # move without confirm_delete fails BEFORE creating dst (no dead-end)
        with self.assertRaisesRegex(ValueError, "confirm_delete"):
            sc.safe_move(self.src, self.dst, backup=self.bak, confirm_delete=False)
        self.assertTrue(self.src.exists())
        self.assertFalse(self.dst.exists())

        # Two-step workflow: copy -> user reviews -> verify-delete completes cleanly
        cp = sc.safe_copy(self.src, self.dst)
        self.assertTrue(cp["verified"])
        fin = sc.finalize_move(self.src, self.dst, backup=self.bak, confirm_delete=True)
        self.assertTrue(fin["deleted_source"])
        self.assertTrue(fin["backup_verified"])
        self.assertFalse(self.src.exists())
        self.assertTrue((self.dst / "empty-folder").is_dir())

    def test_s08_normal_move_and_two_file_archive_succeed(self):
        sc.safe_copy(self.src, self.bak, exclude_sensitive=False)
        res = sc.safe_move(self.src, self.dst, backup=self.bak, confirm_delete=True)
        self.assertTrue(res["deleted_source"])
        self.assertTrue(res["backup_verified"])
        self.assertFalse(self.src.exists())
        self.assertTrue((self.dst / "empty-folder").is_dir())
        self.assertEqual((self.dst / "sub/app.js").read_text(encoding="utf-8"), "console.log(1);\n")

        # Archiving two individual files (brief.md + checks.md) using the two-step verify-delete workflow
        proj = self.base / "active-proj"
        arch = self.base / "archive-dest"
        bak_dir = self.base / "bak-dest"
        _write(proj / "brief.md", "# Brief\n")
        _write(proj / "checks.md", "- [x] pass\n")
        for fname in ("brief.md", "checks.md"):
            sc.safe_copy(proj / fname, bak_dir / fname, exclude_sensitive=False)
            sc.safe_copy(proj / fname, arch / fname)
            m = sc.finalize_move(proj / fname, arch / fname, backup=bak_dir / fname, confirm_delete=True)
            self.assertTrue(m["deleted_source"])
        self.assertFalse((proj / "brief.md").exists())
        self.assertFalse((proj / "checks.md").exists())
        self.assertTrue((arch / "brief.md").is_file())
        self.assertTrue((arch / "checks.md").is_file())

    def test_k01_hardlink_backup_rejected_by_verify_move_and_finalize(self):
        bak_hl = self.base / "bak-hardlink"
        bak_hl.mkdir()
        (bak_hl / "sub").mkdir()
        (bak_hl / "empty-folder").mkdir()
        os.link(self.src / "index.html", bak_hl / "index.html")
        os.link(self.src / "sub/app.js", bak_hl / "sub/app.js")

        self.assertFalse(sc.verify_backup(self.src, bak_hl))
        with self.assertRaisesRegex(ValueError, "Backup verification failed"):
            sc.safe_move(self.src, self.dst, backup=bak_hl, confirm_delete=True)
        self.assertTrue(self.src.exists())
        self.assertFalse(self.dst.exists())

        sc.safe_copy(self.src, self.dst)
        with self.assertRaisesRegex(ValueError, "hardlinked|Backup"):
            sc.finalize_move(self.src, self.dst, backup=bak_hl, confirm_delete=True)
        self.assertTrue(self.src.exists())

    def test_z04_publish_staging_refuses_existing_empty_directory(self):
        staging = self.base / "staged-dir"
        staging.mkdir()
        _write(staging / "ok.txt", "data")
        existing_empty = self.base / "existing-empty-dir"
        existing_empty.mkdir()
        with self.assertRaises((OSError, ValueError)):
            sc._publish_staging(staging, existing_empty, is_file=False)
        self.assertTrue(staging.is_dir())
        self.assertTrue(existing_empty.is_dir())
        self.assertEqual(list(existing_empty.iterdir()), [])


class GitPrivacyTest(unittest.TestCase):
    def setUp(self):
        if shutil.which("git") is None:
            self.skipTest("git is not installed in PATH")
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.repo = Path(temp.name).resolve()
        shutil.copy2(ROOT / ".gitignore", self.repo / ".gitignore")
        subprocess.run(["git", "init", "-q"], cwd=str(self.repo), check=True)
        subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=str(self.repo), check=True)
        subprocess.run(["git", "config", "user.name", "Test"], cwd=str(self.repo), check=True)

    def test_g01_backups_personal_archives_logs_and_notes_ignored(self):
        ignored_paths = [
            "archive/_backups/2027-01-01/work/private.txt",
            "archive/individual/notes/brief.md",
            "archive/work/demo/checks.md",
            "individual/logs/Active_Projects/project.md",
            "individual/logs/Active_Projects/loomroute-v1/_heads/abc.head",
            "individual/logs/Daily_Insights/2027-01-01.md",
            "individual/notes/personal.md",
            "individual/inbox/2027-01-01_secret.md",
            "individual/01_Core_Context/user-profile.md",
            "individual/01_Core_Context/private-notes.txt",
            "individual/01_Core_Context/nested/sub-profile.md",
            "individual/MEMORY.md",
            "registry.local.md",
            "work/registry.local.md",
            "work/client-a/brief.md",
            "work/client-a/checks.md",
            "work/.env.production",
        ]
        tracked_examples = [
            "archive/.gitkeep",
            "individual/notes/example-note.md",
            "individual/01_Core_Context/_README.md",
            "individual/01_Core_Context/user-profile.example.md",
            "individual/logs/Active_Projects/.gitkeep",
            "templates/brief.template.md",
            "templates/checks.template.md",
            "work/.env.example",
        ]
        for rel in ignored_paths + tracked_examples:
            _write(self.repo / rel, "sample\n")

        chk = subprocess.run(
            ["git", "check-ignore", *ignored_paths],
            cwd=str(self.repo),
            capture_output=True,
            text=True,
            check=True,
        )
        found = set(chk.stdout.splitlines())
        self.assertEqual(found, set(ignored_paths))

        st = subprocess.run(
            ["git", "status", "--porcelain", "-uall"],
            cwd=str(self.repo),
            capture_output=True,
            text=True,
            check=True,
        ).stdout
        for rel in ignored_paths:
            self.assertNotIn(rel, st)
        for rel in tracked_examples:
            self.assertIn(rel, st)

    def test_g02_upgrade_from_tracked_personal_file_preserves_local_data(self):
        personal = self.repo / "individual/01_Core_Context/user-profile.md"
        _write(personal, "My personal profile content\n")
        subprocess.run(
            ["git", "add", "-f", "individual/01_Core_Context/user-profile.md"],
            cwd=str(self.repo),
            check=True,
        )
        subprocess.run(["git", "commit", "-q", "-m", "v2.0.0 personal file"], cwd=str(self.repo), check=True)

        tracked = subprocess.run(
            ["git", "ls-files", "individual/"],
            cwd=str(self.repo),
            capture_output=True,
            text=True,
            check=True,
        ).stdout
        self.assertIn("individual/01_Core_Context/user-profile.md", tracked)

        subprocess.run(
            ["git", "rm", "-q", "--cached", "individual/01_Core_Context/user-profile.md"],
            cwd=str(self.repo),
            check=True,
        )
        self.assertTrue(personal.is_file())
        self.assertEqual(personal.read_text(encoding="utf-8"), "My personal profile content\n")


if __name__ == "__main__":
    unittest.main()
