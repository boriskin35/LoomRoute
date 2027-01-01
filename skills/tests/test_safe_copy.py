"""SAFE_COPY / SAFE_MOVE (S01-S08) and Git privacy (.gitignore, G01-G02) tests."""

import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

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

    def test_s01_rejects_identical_and_nested_paths(self):
        with self.assertRaises(ValueError):
            sc.safe_copy(self.src, self.src)
        with self.assertRaises(ValueError):
            sc.safe_copy(self.src, self.src / "inside")
        # Source nested inside destination (destination parent already exists, non-existent dst wrapping src impossible if dst exists, check parent relation)
        nested_src = self.base / "parent/child"
        _write(nested_src / "a.txt", "x")
        with self.assertRaises(ValueError):
            sc.safe_copy(nested_src, self.base / "parent")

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

        # Symlink / Windows junction inside source must be rejected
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

        # Backup missing .env and .git -> safe_move MUST refuse deletion
        sc.safe_copy(self.src, self.bak, exclude_sensitive=True)
        with self.assertRaisesRegex(ValueError, "Backup verification failed"):
            sc.safe_move(self.src, self.base / "dst-move-fail", backup=self.bak, confirm_delete=True)
        self.assertTrue(self.src.exists())
        self.assertTrue((self.src / ".env").is_file())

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
        with self.assertRaisesRegex(ValueError, "verified backup"):
            sc.safe_move(self.src, self.dst, backup=None, confirm_delete=True)
        self.assertTrue(self.src.exists())

        # Incomplete backup (missing sub/app.js)
        _write(self.bak / "index.html", "<h1>Hello</h1>\n")
        (self.bak / "empty-folder").mkdir(parents=True)
        with self.assertRaisesRegex(ValueError, "Backup verification failed"):
            sc.safe_move(self.src, self.base / "dst2", backup=self.bak, confirm_delete=True)
        self.assertTrue(self.src.exists())

    def test_s07_missing_confirmation_leaves_source_intact(self):
        sc.safe_copy(self.src, self.bak, exclude_sensitive=False)
        with self.assertRaisesRegex(ValueError, "confirm_delete"):
            sc.safe_move(self.src, self.dst, backup=self.bak, confirm_delete=False)
        self.assertTrue(self.src.exists())
        self.assertTrue(self.dst.exists())

    def test_s08_normal_move_and_two_file_archive_succeed(self):
        sc.safe_copy(self.src, self.bak, exclude_sensitive=False)
        res = sc.safe_move(self.src, self.dst, backup=self.bak, confirm_delete=True)
        self.assertTrue(res["deleted_source"])
        self.assertTrue(res["backup_verified"])
        self.assertFalse(self.src.exists())
        self.assertTrue((self.dst / "empty-folder").is_dir())
        self.assertEqual((self.dst / "sub/app.js").read_text(encoding="utf-8"), "console.log(1);\n")

        # Archiving two individual files (brief.md + checks.md)
        proj = self.base / "active-proj"
        arch = self.base / "archive-dest"
        bak_dir = self.base / "bak-dest"
        _write(proj / "brief.md", "# Brief\n")
        _write(proj / "checks.md", "- [x] pass\n")
        for fname in ("brief.md", "checks.md"):
            sc.safe_copy(proj / fname, bak_dir / fname)
            m = sc.safe_move(proj / fname, arch / fname, backup=bak_dir / fname, confirm_delete=True)
            self.assertTrue(m["deleted_source"])
        self.assertFalse((proj / "brief.md").exists())
        self.assertFalse((proj / "checks.md").exists())
        self.assertTrue((arch / "brief.md").is_file())
        self.assertTrue((arch / "checks.md").is_file())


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
            "individual/MEMORY.md",
            "work/.env.production",
        ]
        tracked_examples = [
            "archive/.gitkeep",
            "individual/notes/example-note.md",
            "individual/01_Core_Context/_README.md",
            "individual/01_Core_Context/user-profile.example.md",
            "individual/logs/Active_Projects/.gitkeep",
            "work/.env.example",
        ]
        for rel in ignored_paths + tracked_examples:
            _write(self.repo / rel, "sample\n")

        # Every private path must be ignored
        chk = subprocess.run(
            ["git", "check-ignore", *ignored_paths],
            cwd=str(self.repo),
            capture_output=True,
            text=True,
            check=True,
        )
        found = set(chk.stdout.splitlines())
        self.assertEqual(found, set(ignored_paths))

        # Status must show public examples and NONE of the private paths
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
        # Simulate v2.0.0 repo where user-profile.md was committed before new .gitignore
        personal = self.repo / "individual/01_Core_Context/user-profile.md"
        _write(personal, "My personal profile content\n")
        subprocess.run(
            ["git", "add", "-f", "individual/01_Core_Context/user-profile.md"],
            cwd=str(self.repo),
            check=True,
        )
        subprocess.run(["git", "commit", "-q", "-m", "v2.0.0 personal file"], cwd=str(self.repo), check=True)

        # git ls-files exposes the tracked personal file
        tracked = subprocess.run(
            ["git", "ls-files", "individual/"],
            cwd=str(self.repo),
            capture_output=True,
            text=True,
            check=True,
        ).stdout
        self.assertIn("individual/01_Core_Context/user-profile.md", tracked)

        # Untracking with --cached preserves the local file on disk
        subprocess.run(
            ["git", "rm", "-q", "--cached", "individual/01_Core_Context/user-profile.md"],
            cwd=str(self.repo),
            check=True,
        )
        self.assertTrue(personal.is_file())
        self.assertEqual(personal.read_text(encoding="utf-8"), "My personal profile content\n")


if __name__ == "__main__":
    unittest.main()
