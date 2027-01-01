"""Tests for configurable multi-agent profiles (agents.json + agents.local.json) and launchers."""

import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from loomroute import Catalog, ROOT, list_agents, load_agents, plan_launch
import loomroute_memory as memory


class AgentsConfigTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        shutil.copytree(
            ROOT / "skills",
            self.root / "skills",
            ignore=shutil.ignore_patterns("agents.local.json", "__pycache__"),
        )
        shutil.copy2(ROOT / "AGENTS.md", self.root / "AGENTS.md")
        shutil.copy2(ROOT / "registry.md", self.root / "registry.md")
        for env in Catalog(ROOT).env:
            shutil.copytree(
                ROOT / env,
                self.root / env,
                ignore=shutil.ignore_patterns("loomroute-v1", ".git", "node_modules"),
            )

    def test_builtin_agents_load(self):
        profiles = load_agents(self.root)
        for expected in ("claude", "codex", "opencode", "agy", "hermes", "freebuff"):
            self.assertIn(expected, profiles)
            self.assertEqual(profiles[expected]["source"], "built-in")

    def test_local_override_adds_custom_agent_and_overrides_builtin(self):
        local_cfg = {
            "agents": {
                "openclaw": {
                    "label": "OpenClaw CLI",
                    "command": "openclaw",
                    "args": ["--prompt", "{prompt}"],
                    "mode": "cli",
                },
                "codex": {
                    "label": "Custom Codex",
                    "command": "codex-custom",
                    "args": ["{prompt}"],
                    "mode": "cli",
                },
            }
        }
        (self.root / "skills/agents.local.json").write_text(
            json.dumps(local_cfg), encoding="utf-8"
        )
        profiles = load_agents(self.root)
        self.assertIn("openclaw", profiles)
        self.assertEqual(profiles["openclaw"]["source"], "local")
        self.assertEqual(profiles["codex"]["command"], "codex-custom")
        self.assertEqual(profiles["codex"]["source"], "local")

        plan = plan_launch(self.root, self.root / "work", "openclaw")
        self.assertEqual(plan["agent"], "openclaw")
        self.assertEqual(plan["owner"], "work")
        self.assertEqual(plan["arguments"][0], "--prompt")
        self.assertIn("LoomRoute.", plan["arguments"][1])

    def test_universal_print_plan_without_agent(self):
        plan = plan_launch(self.root, self.root / "work", None)
        self.assertEqual(plan["owner"], "work")
        self.assertNotIn("agent", plan)
        self.assertIn("AGENTS.md", plan["prompt"])

    def test_unknown_agent_raises_clear_error(self):
        with self.assertRaisesRegex(ValueError, "agents.local.json"):
            plan_launch(self.root, self.root, "nonexistent-agent")

    def test_invalid_local_schema_rejected(self):
        for bad_cfg in (
            {"agents": {"bad": {"command": "", "mode": "cli"}}},
            {"schemaVersion": 999, "agents": {"ok": {"command": "x", "args": ["{prompt}"], "mode": "cli"}}},
            {"agents": {"bad": {"command": "x", "args": ["{prompt}"], "mode": "cli", "unknown": 1}}},
            {"agents": {"bad": {"command": "x", "args": ["--no-prompt"], "mode": "cli"}}},
        ):
            with self.subTest(bad_cfg=bad_cfg):
                (self.root / "skills/agents.local.json").write_text(
                    json.dumps(bad_cfg), encoding="utf-8"
                )
                with self.assertRaises(ValueError):
                    load_agents(self.root)

    def test_launch_rejects_unregistered_folder(self):
        unregistered = self.root / "work/unregistered-app"
        unregistered.mkdir(parents=True)
        with self.assertRaisesRegex(ValueError, "unregistered"):
            plan_launch(self.root, unregistered, "codex")

    def test_root_launch_prompt_avoids_empty_route_contradiction(self):
        plan = plan_launch(self.root, self.root, "codex")
        self.assertEqual(plan["owner"], ".")
        self.assertIn('route "<task>"', plan["prompt"])

    def test_end_to_end_cli_lifecycle_and_scope_consistency(self):
        router = str(self.root / "skills/loomroute.py")
        env = dict(os.environ)

        def cli(cwd: Path, *cmd_args: str, stdin_text: str | None = None):
            return subprocess.run(
                [sys.executable, "-B", "-X", "utf8", router, *cmd_args],
                cwd=str(cwd),
                input=stdin_text,
                capture_output=True,
                text=True,
                encoding="utf-8",
                env=env,
            )

        # 1. Route from work/
        r1 = cli(self.root / "work", "route")
        self.assertEqual(r1.returncode, 0, r1.stdout + r1.stderr)
        routed = json.loads(r1.stdout)
        self.assertEqual(routed["status"], "selected")
        self.assertEqual(routed["owner"], "work")

        # 2. Cross-env route and cross-env resume both blocked from work/
        r_cross = cli(self.root / "work", "route", "individual")
        self.assertEqual(r_cross.returncode, 0)
        self.assertEqual(json.loads(r_cross.stdout)["status"], "clarify")
        res_cross = cli(self.root / "work", "resume", "individual")
        self.assertNotEqual(res_cross.returncode, 0)

        # 3. Launch plan -> resume (rev 0) -> checkpoint (rev 1) -> edit -> resume detects change
        launch = cli(self.root / "work", "launch", "--print")
        self.assertEqual(launch.returncode, 0, launch.stdout + launch.stderr)
        self.assertEqual(json.loads(launch.stdout)["owner"], "work")

        res0 = cli(self.root / "work", "resume", "work")
        self.assertEqual(res0.returncode, 0)
        self.assertEqual(json.loads(res0.stdout)["revision"], 0)

        tracked = self.root / "work/notes.txt"
        tracked.write_text("v1", encoding="utf-8")
        payload = json.dumps(
            {
                "revision": 0,
                "agent": "Codex",
                "done": "Created notes",
                "checked": "Verified file exists",
                "next": "Review notes",
                "files": ["notes.txt"],
            }
        )
        cp = cli(self.root / "work", "checkpoint", "work", stdin_text=payload)
        self.assertEqual(cp.returncode, 0, cp.stdout + cp.stderr)
        self.assertEqual(json.loads(cp.stdout)["revision"], 1)

        tracked.write_text("v2", encoding="utf-8")
        res1 = cli(self.root / "work", "resume", "work")
        self.assertEqual(res1.returncode, 0)
        state = json.loads(res1.stdout)
        self.assertEqual(state["revision"], 1)
        self.assertEqual(state["changed"], ["notes.txt"])

    def test_list_agents_reports_structure(self):
        rows = list_agents(self.root)
        self.assertGreaterEqual(len(rows), 6)
        for row in rows:
            self.assertIn("installed", row)
            self.assertIsInstance(row["installed"], bool)

    def test_launch_from_root_loads_root_checkpoint_revision(self):
        initial = plan_launch(self.root, self.root, "codex")
        self.assertEqual(initial["owner"], ".")
        self.assertEqual(initial["revision"], 0)
        memory.save(
            self.root,
            ".",
            {
                "revision": 0,
                "agent": "Codex",
                "done": "Root update",
                "checked": "Verified",
                "next": "Continue",
                "files": ["AGENTS.md"],
            },
        )
        after = plan_launch(self.root, self.root, "codex")
        self.assertEqual(after["owner"], ".")
        self.assertEqual(after["revision"], 1)
        self.assertEqual(after["changed"], [])

    def test_start_sh_inline_python_blocks_compile_cleanly(self):
        script = (ROOT / "skills/start.sh").read_text(encoding="utf-8")
        blocks = re.findall(r'-c \'\n(.*?)\n\'', script, flags=re.S)
        self.assertEqual(len(blocks), 3, "Expected 3 inline Python blocks in skills/start.sh")
        for idx, code in enumerate(blocks, 1):
            compile(code, f"skills/start.sh#block{idx}", "exec")

    @unittest.skipUnless(os.name == "nt", "Windows PowerShell launcher test")
    def test_start_ps1_list_and_check_modes(self):
        list_proc = subprocess.run(
            ["powershell.exe", "-NoProfile", "-File", str(self.root / "skills/start.ps1"), "-List"],
            cwd=str(self.root),
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=True,
        )
        self.assertIn("Configured LoomRoute CLI agents", list_proc.stdout)
        self.assertIn("claude", list_proc.stdout)

        check_proc = subprocess.run(
            ["powershell.exe", "-NoProfile", "-File", str(self.root / "skills/start.ps1"), "opencode", "-Check"],
            cwd=str(self.root / "work"),
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=True,
        )
        payload = json.loads(check_proc.stdout)
        self.assertEqual(payload["agent"], "opencode")
        self.assertEqual(payload["owner"], "work")

        print_proc = subprocess.run(
            ["powershell.exe", "-NoProfile", "-File", str(self.root / "skills/start.ps1"), "-Print"],
            cwd=str(self.root / "work"),
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=True,
        )
        self.assertIn("Paste this into any AI agent chat", print_proc.stdout)


if __name__ == "__main__":
    unittest.main()
