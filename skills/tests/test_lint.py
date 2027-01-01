"""Validator tests for real LoomRoute repo (read-only) and minimal synthetic broken states (Z33)."""

import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from loomroute import ROOT
import loomroute_lint as lint


def _write(path: Path, content: str):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def _build_synthetic_workspace(dst: Path) -> Path:
    """Build a minimal synthetic workspace with zero user notes, backups, .env, or node_modules (Z33)."""
    shutil.copytree(
        ROOT / "skills",
        dst / "skills",
        ignore=shutil.ignore_patterns("agents.local.json", "__pycache__", "tests"),
    )
    for rel in ("AGENTS.md", "CLAUDE.md", "registry.md", "CHANGELOG.md", "LICENSE", ".gitignore", ".gitattributes"):
        if (ROOT / rel).is_file():
            shutil.copy2(ROOT / rel, dst / rel)
    _write(dst / "README.md", "# Synthetic LoomRoute\n")
    _write(dst / "templates/brief.template.md", "# Brief\n")
    _write(dst / "templates/brief-lite.template.md", "# Brief Lite\n")
    _write(dst / "templates/checks.template.md", "# Checks\n")
    (dst / "archive").mkdir(exist_ok=True)
    (dst / "docs").mkdir(exist_ok=True)

    # Minimal work environment
    _write(dst / "work/AGENTS.md", "# work\n../AGENTS.md registry.md\n")
    _write(dst / "work/CLAUDE.md", "# work\n../AGENTS.md registry.md\n")
    _write(dst / "work/registry.md", "| Path | Name | Type | Aliases | Guides | Status |\n|---|---|---|---|---|---|\n")
    _write(dst / "work/skills/deploy-vercel.md", "# Deploy Vercel\n")
    _write(dst / "work/skills/deploy-surge.md", "# Deploy Surge\n")

    # Minimal individual environment (matching skills/commands.md references)
    _write(dst / "individual/AGENTS.md", "# individual\n../AGENTS.md registry.md\n")
    _write(dst / "individual/CLAUDE.md", "# individual\n../AGENTS.md registry.md\n")
    _write(
        dst / "individual/registry.md",
        "| Path | Name | Type | Aliases | Guides | Status |\n|---|---|---|---|---|---|\n"
        "| inbox | Inbox | section | inbox | ./skills/note-capture.md | active |\n"
        "| notes | Notes | section | notes | ./skills/tag-vocabulary.md | active |\n"
        "| logs | Logs | section | logs | ./skills/process-logs.md | active |\n",
    )
    (dst / "individual/inbox").mkdir(parents=True)
    (dst / "individual/notes").mkdir(parents=True)
    (dst / "individual/logs/Active_Projects").mkdir(parents=True)
    _write(dst / "individual/skills/note-capture.md", "# Note Capture\n")
    _write(dst / "individual/skills/tag-vocabulary.md", "# Tag Vocabulary\n")
    _write(dst / "individual/skills/process-logs.md", "# Process Logs\n")
    return dst


class LintTest(unittest.TestCase):
    def test_real_loomroute_passes_cleanly(self):
        self.assertEqual(lint.audit(ROOT), [])

    def _copy_workspace(self) -> Path:
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        return _build_synthetic_workspace(Path(temp.name).resolve() / "lr")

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

    def test_z24_detects_unregistered_client_guide(self):
        ws = self._copy_workspace()
        _write(ws / "work/acme/AGENTS.md", "# Client constraints\n")
        reg = ws / "work/registry.md"
        reg.write_text(
            reg.read_text(encoding="utf-8") + "| acme | Acme | client | acme | - | active |\n",
            encoding="utf-8",
        )
        errors = lint.audit(ws)
        self.assertTrue(any("Unregistered client guide: work/acme/AGENTS.md" in e for e in errors))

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

        rev1_state = next((ws / "individual/logs/Active_Projects/loomroute-v1").rglob("000000000001/state.json"))
        orig = rev1_state.read_bytes()
        rev1_state.write_text("{broken", encoding="utf-8")
        self.assertTrue(any("Corrupted" in e for e in lint.audit(ws)))

        rev1_state.write_bytes(orig)
        self.assertEqual(lint.audit(ws), [])
        rev2_dir = next(
            p for p in (ws / "individual/logs/Active_Projects/loomroute-v1").rglob("000000000002") if p.is_dir()
        )
        shutil.rmtree(rev2_dir)
        self.assertTrue(any("Corrupted" in e for e in lint.audit(ws)))

    def test_detects_external_and_broken_symlinks_without_crashing(self):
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
                target.write_bytes(orig)
                self.assertEqual(lint.audit(ws), [])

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

    def test_z34_unreadable_directory_reported_as_incomplete_scan(self):
        ws = self._copy_workspace()
        priv = ws / "docs/private"
        _write(priv / "bad.md", "ok")
        real_walk = os.walk

        def walk_err(top, *args, **kwargs):
            onerror = kwargs.get("onerror")
            if Path(top).resolve() == ws.resolve() and onerror is not None:
                onerror(PermissionError(13, "Permission denied", str(priv)))
            yield from real_walk(top, *args, **kwargs)

        with patch.object(os, "walk", side_effect=walk_err):
            errors = lint.audit(ws)
        self.assertTrue(any("Incomplete scan" in e and "docs/private" in e for e in errors))

    def test_z36_registry_error_still_runs_independent_checks_and_includes_filename(self):
        ws = self._copy_workspace()
        (ws / "work/registry.md").write_bytes(b"\xff\xfeinvalid")
        (ws / "skills/agents.json").write_text('{"agents": {}}', encoding="utf-8")
        errors = lint.audit(ws)
        self.assertTrue(any("registry.md" in e for e in errors))
        self.assertTrue(any("Incomplete audit" in e for e in errors))
        self.assertTrue(any("Invalid agent configuration" in e for e in errors))

    def test_z10_z12_lint_and_launch_are_readonly_and_file_at_heads_gives_clean_error(self):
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
        self.assertTrue(lint.audit(ws))
        with self.assertRaises(ValueError):
            loomroute.plan_launch(ws, ws / "work", None)
        self.assertEqual(snap(), before)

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

    def test_n05_audit_reads_each_checkpoint_revision_once(self):
        import loomroute_memory as memory

        ws = self._copy_workspace()
        payload = {"revision": 0, "agent": "Codex", "done": "v1", "checked": "ok", "next": "n", "files": []}
        memory.save(ws, "work", payload)
        memory.save(ws, "work", {**payload, "revision": 1, "done": "v2"})
        memory.save(ws, "work", {**payload, "revision": 2, "done": "v3"})

        calls = []
        orig_read = memory._read_version

        def counted(*args, **kwargs):
            calls.append(args[0].name)
            return orig_read(*args, **kwargs)

        with patch.object(memory, "_read_version", side_effect=counted):
            self.assertEqual(lint.audit(ws), [])
        self.assertEqual(len(calls), 3)

    def test_n06_os_junk_files_in_root_warn_only_while_stray_files_fail(self):
        ws = self._copy_workspace()
        for junk in (".DS_Store", "Thumbs.db", "Desktop.ini"):
            (ws / junk).write_bytes(b"junk")
        self.assertEqual(lint.audit(ws), [])

        proc = subprocess.run(
            [sys.executable, "-B", "-X", "utf8", str(ws / "skills/loomroute_lint.py")],
            cwd=str(ws),
            capture_output=True,
            text=True,
            encoding="utf-8",
        )
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn("WARNING:", proc.stdout)
        self.assertIn(".DS_Store", proc.stdout)

        (ws / "stray-work.txt").write_text("oops", encoding="utf-8")
        errors = lint.audit(ws)
        self.assertTrue(any("Unexpected file in root: stray-work.txt" in e for e in errors))

    def test_n01_n02_z35_repo_utf8_no_bom_links_and_github_yaml_valid(self):
        # N02: Every text source/doc/config file in the repo is valid UTF-8 with NO BOM
        skip = {".git", "node_modules", "__pycache__"}
        for dirpath, dirnames, filenames in os.walk(ROOT):
            dirnames[:] = [d for d in dirnames if d not in skip]
            for fname in filenames:
                p = Path(dirpath) / fname
                if p.suffix.lower() in {".md", ".py", ".ps1", ".sh", ".json", ".yml", ".yaml"} or fname in {
                    "LICENSE",
                    ".gitignore",
                    ".gitattributes",
                }:
                    raw = p.read_bytes()
                    rel = p.relative_to(ROOT).as_posix()
                    self.assertFalse(raw.startswith(b"\xef\xbb\xbf"), f"UTF-8 BOM found in {rel}")
                    raw.decode("utf-8")

        # N01: Every local relative Markdown link in README/docs/skills resolves to an existing file
        md_roots = [
            ROOT / "README.md",
            ROOT / "README.RU.md",
            *(ROOT / "docs").glob("*.md"),
            *(ROOT / "skills").glob("*.md"),
            *(ROOT / "work/skills").glob("*.md"),
            *(ROOT / "individual/skills").glob("*.md"),
        ]
        link_re = re.compile(r"\]\((\.[^)#]+?)\)")
        for md in md_roots:
            text = md.read_text(encoding="utf-8")
            for target in link_re.findall(text):
                if "<" in target or ">" in target:
                    continue
                resolved = (md.parent / target).resolve()
                self.assertTrue(
                    resolved.exists(),
                    f"Broken relative link '{target}' in {md.relative_to(ROOT).as_posix()}",
                )

        # Z35: Validate .github YAML files if PyYAML is available, and ensure no unquoted colon errors
        gh_dir = ROOT / ".github"
        if gh_dir.is_dir():
            yaml_files = list(gh_dir.rglob("*.yml")) + list(gh_dir.rglob("*.yaml"))
            try:
                import yaml  # type: ignore
            except ImportError:
                yaml = None
            for yf in yaml_files:
                content = yf.read_text(encoding="utf-8")
                self.assertTrue(content.strip(), f"Empty YAML file: {yf}")
                if yaml is not None:
                    parsed = yaml.safe_load(content)
                    self.assertIsInstance(parsed, dict, f"Invalid YAML mapping in {yf}")


if __name__ == "__main__":
    unittest.main()
