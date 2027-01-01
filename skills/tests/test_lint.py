"""Validator tests for real LoomRoute repo and synthetic broken states."""

import json
from pathlib import Path
import shutil
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from loomroute import ROOT
import loomroute_lint as lint


class LintTest(unittest.TestCase):
    def test_real_loomroute_passes_cleanly(self):
        self.assertEqual(lint.audit(ROOT), [])

    def _copy_workspace(self) -> Path:
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        dst = Path(temp.name).resolve() / "lr"
        shutil.copytree(
            ROOT,
            dst,
            ignore=shutil.ignore_patterns(".git", "__pycache__", "agents.local.json", "loomroute-v1"),
        )
        return dst

    def test_detects_stray_root_file(self):
        ws = self._copy_workspace()
        (ws / "random-notes.txt").write_text("oops", encoding="utf-8")
        errors = lint.audit(ws)
        self.assertTrue(any("Unexpected file in root" in e for e in errors))

    def test_detects_unregistered_project_folder(self):
        ws = self._copy_workspace()
        (ws / "work/unlisted-app").mkdir()
        errors = lint.audit(ws)
        self.assertTrue(any("Unregistered folder: work/unlisted-app" in e for e in errors))

    def test_detects_obsolete_xml_compliance_tag(self):
        ws = self._copy_workspace()
        skill = ws / "skills/troubleshoot.md"
        skill.write_text(skill.read_text(encoding="utf-8") + "\n<compliance>\nold\n</compliance>\n", encoding="utf-8")
        errors = lint.audit(ws)
        self.assertTrue(any("Obsolete XML compliance tag" in e for e in errors))

    def test_detects_invalid_agents_json(self):
        ws = self._copy_workspace()
        (ws / "skills/agents.json").write_text(json.dumps({"agents": {"bad": {"mode": "invalid"}}}), encoding="utf-8")
        errors = lint.audit(ws)
        self.assertTrue(any("Invalid agent configuration" in e for e in errors))

    def test_detects_utf8_bom(self):
        ws = self._copy_workspace()
        f = ws / "skills/troubleshoot.md"
        f.write_bytes(b"\xef\xbb\xbf" + f.read_bytes())
        errors = lint.audit(ws)
        self.assertTrue(any("UTF-8 BOM" in e for e in errors))

    def test_detects_corrupt_or_missing_state_json_in_handoff(self):
        import loomroute_memory as memory

        ws = self._copy_workspace()
        memory.save(
            ws,
            ".",
            {
                "revision": 0,
                "agent": "Codex",
                "done": "Saved",
                "checked": "Verified",
                "next": "Next",
                "files": [],
            },
        )
        self.assertEqual(lint.audit(ws), [])
        state_file = next((ws / "individual/logs/Active_Projects/loomroute-v1").rglob("state.json"))
        state_file.write_text("{corrupt", encoding="utf-8")
        self.assertTrue(any("Corrupted" in e for e in lint.audit(ws)))
        state_file.unlink()
        self.assertTrue(any("Corrupted" in e for e in lint.audit(ws)))

    def test_detects_corrupted_old_revision_and_silent_rollback(self):
        import loomroute_memory as memory

        ws = self._copy_workspace()
        base_payload = {
            "agent": "Codex",
            "done": "Saved",
            "checked": "Verified",
            "next": "Next",
            "files": [],
        }
        memory.save(ws, ".", {**base_payload, "revision": 0})
        memory.save(ws, ".", {**base_payload, "revision": 1, "done": "Saved v2"})
        self.assertEqual(lint.audit(ws), [])

        # Corrupt revision 1 while revision 2 is intact
        rev1_state = next((ws / "individual/logs/Active_Projects/loomroute-v1").rglob("000000000001/state.json"))
        orig = rev1_state.read_bytes()
        rev1_state.write_text("{broken", encoding="utf-8")
        self.assertTrue(any("Corrupted" in e for e in lint.audit(ws)))

        # Restore revision 1, then simulate silent rollback by removing revision 2
        rev1_state.write_bytes(orig)
        self.assertEqual(lint.audit(ws), [])
        rev2_dir = next(
            p for p in (ws / "individual/logs/Active_Projects/loomroute-v1").rglob("000000000002") if p.is_dir()
        )
        shutil.rmtree(rev2_dir)
        self.assertTrue(any("Corrupted" in e for e in lint.audit(ws)))

    def test_detects_external_and_broken_symlinks_without_crashing(self):
        import os
        import subprocess

        ws = self._copy_workspace()
        outside = ws.parent / "outside-secret.md"
        outside.write_text("outside", encoding="utf-8")
        ext_link = ws / "docs/external-link.md"
        broken_link = ws / "docs/broken-link.md"
        try:
            ext_link.symlink_to(outside)
            broken_link.symlink_to(ws.parent / "does-not-exist.md")
            errors = lint.audit(ws)
            self.assertTrue(any("external-link.md" in e for e in errors))
            self.assertTrue(any("broken-link.md" in e for e in errors))
            return
        except OSError:
            if os.name != "nt":
                raise

        # On Windows without Developer Mode, test NTFS directory junctions (no elevation needed)
        outside_dir = ws.parent / "outside-dir"
        outside_dir.mkdir()
        (outside_dir / "secret.md").write_text("outside", encoding="utf-8")
        junction = ws / "docs/ext-junction"
        subprocess.run(
            ["cmd.exe", "/c", "mklink", "/J", str(junction), str(outside_dir)],
            capture_output=True,
            check=True,
        )
        errors = lint.audit(ws)
        self.assertTrue(any("ext-junction" in e for e in errors))

    def test_l01_invalid_utf8_in_core_files_reports_clean_error_without_traceback(self):
        import subprocess

        for rel in (
            "CLAUDE.md",
            "work/AGENTS.md",
            "skills/commands.md",
            "templates/checks.template.md",
        ):
            with self.subTest(rel=rel):
                ws = self._copy_workspace()
                target = ws / rel
                orig = target.read_bytes()
                target.write_bytes(b"\xff\xfeinvalid-utf8")
                errors = lint.audit(ws)
                self.assertTrue(any(rel in e for e in errors), f"Expected diagnostic for {rel}, got {errors}")
                # Restore and confirm clean pass again
                target.write_bytes(orig)
                self.assertEqual(lint.audit(ws), [])

        # Verify CLI exits non-zero cleanly without traceback on corrupted root CLAUDE.md
        ws = self._copy_workspace()
        (ws / "CLAUDE.md").write_bytes(b"\xff\xfeinvalid")
        proc = subprocess.run(
            [sys.executable, "-B", "-X", "utf8", str(ws / "skills/loomroute_lint.py")],
            cwd=str(ws),
            capture_output=True,
            text=True,
            encoding="utf-8",
        )
        self.assertNotEqual(proc.returncode, 0)
        self.assertNotIn("Traceback", proc.stderr)
        self.assertIn("CLAUDE.md", proc.stdout)

    def test_l02_empty_table_invalid_header_detected_while_valid_empty_passes(self):
        ws = self._copy_workspace()
        self.assertEqual(lint.audit(ws), [])
        reg = ws / "work/registry.md"
        reg.write_text(
            reg.read_text(encoding="utf-8") + "\n| Path | Wrong | Wrong |\n|---|---|---|\n",
            encoding="utf-8",
        )
        errors = lint.audit(ws)
        self.assertTrue(any("unexpected table header" in e for e in errors))

    def test_z10_z12_lint_and_launch_are_readonly_and_file_at_heads_gives_clean_error(self):
        import subprocess
        from unittest.mock import patch
        import loomroute
        import loomroute_memory as memory

        ws = self._copy_workspace()
        base = ws / "individual/logs/Active_Projects/loomroute-v1"
        payload = {"revision": 0, "agent": "Codex", "done": "v1", "checked": "ok", "next": "n", "files": []}
        memory.save(ws, "work", payload)

        with patch.object(memory, "_write_head", side_effect=OSError("fail head")):
            with self.assertRaises(OSError):
                memory.save(ws, "work", {**payload, "revision": 1, "done": "v2"})

        def snap():
            return {
                p.relative_to(base).as_posix(): p.read_bytes()
                for p in sorted(base.rglob("*"))
                if p.is_file()
            }

        before = snap()
        # Neither lint nor plan_launch may mutate store files or remove .txn
        self.assertTrue(lint.audit(ws))
        with self.assertRaises(ValueError):
            loomroute.plan_launch(ws, ws / "work", None)
        self.assertEqual(snap(), before)

        # Z12: File instead of _heads directory -> CLI exits 1 with diagnostic, no traceback
        shutil.rmtree(base / "_heads")
        (base / "_heads").write_text("file instead of dir", encoding="utf-8")
        proc = subprocess.run(
            [sys.executable, "-B", "-X", "utf8", str(ws / "skills/loomroute_lint.py")],
            cwd=str(ws),
            capture_output=True,
            text=True,
            encoding="utf-8",
        )
        self.assertNotEqual(proc.returncode, 0)
        self.assertNotIn("Traceback", proc.stderr)
        self.assertIn("_heads", proc.stdout)


if __name__ == "__main__":
    unittest.main()
