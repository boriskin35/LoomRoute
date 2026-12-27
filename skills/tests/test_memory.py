"""Cross-agent handoff memory tests, including failure handling and Windows ACL inheritance."""

from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import loomroute_memory as memory


class MemoryTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.owner = "work/demo-app"
        self.project = self.root / self.owner
        self.project.mkdir(parents=True)
        self.other = "work/other-app"
        (self.root / self.other).mkdir(parents=True)
        self.logs = self.root / "individual/logs/Active_Projects"
        self.logs.mkdir(parents=True)
        self.file = self.project / "index.html"
        self.file.write_text("v1", encoding="utf-8")
        self.data = dict(
            revision=0,
            agent="OpenCode",
            done="Updated layout",
            checked="Verified manually",
            next="Check mobile view",
            decisions=["Keep existing styles"],
            blockers="Waiting for copy",
            files=["index.html"],
        )

    def save(self, **changes):
        return memory.save(self.root, self.owner, {**self.data, **changes})

    def test_empty_and_legacy_logs_untouched(self):
        old = self.logs / "legacy-project.md"
        old.write_text("keep", encoding="utf-8")
        self.assertEqual(memory.load(self.root, self.owner)["revision"], 0)
        self.assertEqual(memory.recent(self.root), [])
        self.save()
        self.assertEqual(old.read_text(encoding="utf-8"), "keep")

    def test_resume_and_tracked_file_changes(self):
        first = self.save()
        self.assertEqual(first["revision"], 1)
        state = memory.load(self.root, self.owner)
        self.assertEqual(state["changed"], [])
        self.assertEqual(state["done"], self.data["done"])
        self.file.write_text("v2", encoding="utf-8")
        self.assertEqual(memory.load(self.root, self.owner)["changed"], ["index.html"])
        self.file.unlink()
        self.assertEqual(memory.load(self.root, self.owner)["changed"], ["index.html"])

    def test_isolation_history_and_minimal_recent(self):
        self.save()
        snapshot = {p: p.read_bytes() for p in self.logs.rglob("*.json")}
        memory.save(self.root, self.other, {**self.data, "files": [], "done": "Other task"})
        memory.save(self.root, ".", {**self.data, "files": [], "agent": "Codex"})
        self.save(revision=1, agent="Hermes", done="Completed")
        for path, content in snapshot.items():
            self.assertEqual(path.read_bytes(), content)
        recent = memory.recent(self.root)
        self.assertEqual(len(recent), 3)
        self.assertEqual({r["owner"] for r in recent}, {self.owner, self.other, "."})
        for row in recent:
            self.assertEqual(set(row), {"owner", "agent", "revision", "updated"})
        self.assertNotIn("Completed", json.dumps(recent))

    def test_required_fields_and_unknown_keys(self):
        for key in ("agent", "done", "checked", "next", "revision"):
            bad = dict(self.data)
            del bad[key]
            with self.subTest(key=key), self.assertRaises(ValueError):
                memory.save(self.root, self.owner, bad)
        for changes in (
            dict(agent="Bad\nName"),
            dict(checked="   "),
            dict(revision=True),
            dict(revision=-1),
            dict(next=123),
            dict(approved=True),
            dict(files="index.html"),
        ):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                self.save(**changes)

    def test_rejects_escape_and_secret_paths_and_values(self):
        for bad_path in ("../outside", "/etc/passwd", "C:\\tmp", "NUL", ".git/config"):
            with self.subTest(path=bad_path), self.assertRaises(ValueError):
                memory.load(self.root, bad_path)
            with self.subTest(file=bad_path), self.assertRaises(ValueError):
                self.save(files=[bad_path])
        for secret_file in (".env", ".env.local", "credentials.json", "id_rsa", "api_key.txt", "cert.pem"):
            (self.project / secret_file).write_text("placeholder", encoding="utf-8")
            with self.subTest(secret_file=secret_file), self.assertRaises(ValueError):
                self.save(files=[secret_file])
        for secret_val in (
            "password=secret",
            "Authorization: Bearer abc123",
            "api_key = test",
            "-----BEGIN PRIVATE KEY-----",
            "ghp_" + "A" * 36,
            "sk-" + "A" * 30,
        ):
            with self.subTest(secret_val=secret_val), self.assertRaises(ValueError):
                self.save(decisions=[secret_val])

    def test_stale_revision_and_race(self):
        self.save()
        with self.assertRaisesRegex(ValueError, "revision"):
            self.save()

        # Race on revision 1 -> 2
        barrier = threading.Barrier(2)

        def attempt(agent):
            barrier.wait(timeout=10)
            try:
                return self.save(revision=1, agent=agent)["agent"]
            except ValueError as exc:
                self.assertIn("revision", str(exc))
                return None

        with ThreadPoolExecutor(2) as pool:
            winners = [a for a in pool.map(attempt, ["Claude Code", "Codex"]) if a]
        self.assertEqual(len(winners), 1)
        self.assertEqual(memory.load(self.root, self.owner)["revision"], 2)

    def test_fsync_failure_cleans_staging(self):
        self.save()
        with patch.object(os, "fsync", side_effect=OSError("disk flush failed")):
            with self.assertRaises(OSError):
                self.save(revision=1)
        self.assertEqual(list(self.logs.rglob(".tmp-*")), [])
        self.assertEqual(memory.load(self.root, self.owner)["revision"], 1)

    def test_double_failure_preserves_primary_error_and_attaches_cleanup_note(self):
        with (
            patch.object(os, "fsync", side_effect=OSError("primary fsync failure")),
            patch.object(shutil, "rmtree", side_effect=OSError("cleanup permission failure")),
        ):
            with self.assertRaises(OSError) as ctx:
                self.save()
        self.assertIn("primary fsync failure", str(ctx.exception))
        notes = getattr(ctx.exception, "__notes__", [])
        self.assertTrue(any("cleanup permission failure" in n for n in notes))

    def test_post_publish_cleanup_failure_reports_saved_revision(self):
        with patch.object(shutil, "rmtree", side_effect=OSError("staging locked")):
            with self.assertRaises(OSError) as ctx:
                self.save()
        self.assertIn("Revision 1 was already saved", str(ctx.exception))
        self.assertIn("resume", str(ctx.exception))
        self.assertEqual(memory.load(self.root, self.owner)["revision"], 1)

    def test_link_guard(self):
        link = self.project / "linked.txt"
        outside = self.root / "outside.txt"
        outside.write_text("external", encoding="utf-8")
        try:
            link.hardlink_to(outside)
        except OSError as error:
            self.skipTest(str(error))
        with self.assertRaises(ValueError):
            self.save(files=[link.name])

    def test_tampered_record_detected(self):
        self.save()
        record = next(self.logs.rglob("state.json"))
        body = json.loads(record.read_bytes())
        body["next"] = "Tampered instruction"
        record.write_text(json.dumps(body), encoding="utf-8")
        with self.assertRaises(ValueError):
            memory.load(self.root, self.owner)

    def test_staging_cleaned_and_windows_acl_inherited(self):
        self.save()
        self.assertEqual(list(self.logs.rglob(".tmp-*")), [])
        version_dirs = [
            p for p in self.logs.rglob("*") if p.is_dir() and re.fullmatch("[0-9]{12}", p.name)
        ]
        self.assertEqual([p.name for p in version_dirs], ["000000000001"])

        if os.name == "nt":
            version = version_dirs[0]
            control = version.parent / "acl-control"
            control.mkdir()
            (control / "sample.json").write_text("{}", encoding="utf-8")
            script = r"""
$ErrorActionPreference = 'Stop'
$paths = @($env:LR_ACL_CONTROL, ($env:LR_ACL_CONTROL + '/sample.json'),
           $env:LR_ACL_VERSION, ($env:LR_ACL_VERSION + '/summary.json'),
           ($env:LR_ACL_VERSION + '/state.json'))
$result = foreach ($path in $paths) {
    $acl = Get-Acl -LiteralPath $path
    $rules = @($acl.GetAccessRules($true, $true, [System.Security.Principal.SecurityIdentifier]) |
        ForEach-Object {
            "$($_.IdentityReference.Value)|$([int]$_.FileSystemRights)|$($_.AccessControlType)|$($_.InheritanceFlags)|$($_.PropagationFlags)|$($_.IsInherited)"
        } | Sort-Object)
    @{protected=$acl.AreAccessRulesProtected; rules=$rules}
}
[Console]::Write(($result | ConvertTo-Json -Depth 4 -Compress))
"""
            result = subprocess.run(
                ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", script],
                env={
                    **os.environ,
                    "LR_ACL_CONTROL": str(control),
                    "LR_ACL_VERSION": str(version),
                },
                capture_output=True,
                check=True,
            )
            folder, file_acl, actual, summary, state = json.loads(result.stdout)
            for expected, observed in ((folder, actual), (file_acl, summary), (file_acl, state)):
                self.assertFalse(observed["protected"])
                self.assertTrue(observed["rules"])
                self.assertEqual(expected["rules"], observed["rules"])


if __name__ == "__main__":
    unittest.main()
