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


if __name__ == "__main__":
    unittest.main()
