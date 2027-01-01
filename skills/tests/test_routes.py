"""Routing, nested project detection, custom environments, and path safety tests."""

from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from loomroute import Catalog, ROOT


def _write(path: Path, content: str):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


class RealWorkspaceRoutingTest(unittest.TestCase):
    def setUp(self):
        self.catalog = Catalog(ROOT)

    def test_default_environments_loaded(self):
        self.assertTrue({"work", "individual"}.issubset(self.catalog.env))

    def test_root_commands_route_to_root(self):
        for q in ("loomroute", "new environment", "create env", "lint", "help"):
            with self.subTest(q=q):
                res = self.catalog.route(q, ROOT)
                self.assertEqual(res["status"], "selected")
                self.assertEqual(res["owner"], ".")

    def test_empty_or_unmatched_root_route_suggests_environments(self):
        for q in ("", "something completely unregistered"):
            with self.subTest(q=q):
                res = self.catalog.route(q, ROOT)
                self.assertEqual(res["status"], "clarify")
                self.assertEqual(set(res["choices"]), set(self.catalog.env))

    def test_note_shortcut_routes_to_inbox(self):
        res = self.catalog.route("note remember to test mobile layout", ROOT)
        self.assertEqual(res["status"], "selected")
        self.assertEqual(res["target"], "individual/inbox")
        self.assertIn("individual/skills/note-capture.md", res["read"])

    def test_environment_folder_context(self):
        res = self.catalog.route("", ROOT / "work")
        self.assertEqual(res["status"], "selected")
        self.assertEqual(res["owner"], "work")
        self.assertIn("work/CLAUDE.md", res["read"])

    def test_section_folder_context(self):
        res = self.catalog.route("", ROOT / "individual/notes")
        self.assertEqual(res["status"], "selected")
        self.assertEqual(res["owner"], "individual/notes")
        self.assertIn("individual/skills/tag-vocabulary.md", res["read"])


class SyntheticRoutingTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()

        _write(self.root / "AGENTS.md", "# LoomRoute\n")
        _write(self.root / "skills/anti-patterns.md", "# Anti-patterns\n")
        _write(self.root / "skills/memory.md", "# Memory\n")
        _write(
            self.root / "registry.md",
            """# Registry

| Environment | Purpose | Triggers |
|---|---|---|
| work | Projects | work, project, code |
| individual | Second Brain | individual, notes |
| learn | Courses | learn, study, course |
""",
        )

        # work environment with project, parent/children refinements, isolated product, and disambiguation
        _write(self.root / "work/AGENTS.md", "# work\n../AGENTS.md registry.md\n")
        _write(self.root / "work/CLAUDE.md", "# work\n../AGENTS.md registry.md\n")
        _write(self.root / "work/acme/README.md", "# Acme\n")
        _write(self.root / "work/acme/web/AGENTS.md", "# Acme Web\n")
        _write(self.root / "work/acme/docs/README.md", "# Acme Docs\n")
        _write(self.root / "work/vendor-kit/AGENTS.md", "# Vendor internal\n")
        _write(
            self.root / "work/registry.md",
            """# Work Registry

| Path | Name | Type | Aliases | Guides | Status |
|---|---|---|---|---|---|
| acme | Acme Corp | client | acme | - | active |
| acme/web | Acme Website | project | acme web | AGENTS.md | active |
| acme/docs | Acme Docs | project | acme docs | - | active |
| vendor-kit | Vendor Kit | product | vendorkit | - | standalone |

## Refinements

| Parent | Keywords | Target |
|---|---|---|
| acme | docs, manual, guide | acme/docs |
| acme | site, web, website | acme/web |

## Disambiguations

| Keywords | Choices |
|---|---|
| release | acme/web, acme/docs |
""",
        )

        # individual environment
        _write(self.root / "individual/AGENTS.md", "# individual\n../AGENTS.md registry.md\n")
        _write(self.root / "individual/CLAUDE.md", "# individual\n../AGENTS.md registry.md\n")
        _write(self.root / "individual/skills/note-capture.md", "# Note capture\n")
        (self.root / "individual/inbox").mkdir(parents=True)
        _write(
            self.root / "individual/registry.md",
            """# Individual Registry

| Path | Name | Type | Aliases | Guides | Status |
|---|---|---|---|---|---|
| inbox | Inbox | section | inbox | ./skills/note-capture.md | active |
""",
        )

        # custom user-added environment: learn
        _write(self.root / "learn/AGENTS.md", "# learn\n../AGENTS.md registry.md\n")
        _write(self.root / "learn/CLAUDE.md", "# learn\n../AGENTS.md registry.md\n")
        (self.root / "learn/rust-basics").mkdir(parents=True)
        _write(
            self.root / "learn/registry.md",
            """# Learn Registry

| Path | Name | Type | Aliases | Guides | Status |
|---|---|---|---|---|---|
| rust-basics | Rust Basics | project | rust | - | active |
""",
        )

        self.catalog = Catalog(self.root)

    def test_custom_environment_and_project_routing(self):
        res = self.catalog.route("continue rust course", self.root)
        self.assertEqual(res["status"], "selected")
        self.assertEqual(res["environment"], "learn")
        self.assertEqual(res["owner"], "learn/rust-basics")

    def test_parent_refinement_routing(self):
        web = self.catalog.route("check acme site", self.root)
        self.assertEqual(web["target"], "work/acme/web")
        self.assertIn("work/acme/web/AGENTS.md", web["read"])

        docs = self.catalog.route("update acme docs", self.root)
        self.assertEqual(docs["target"], "work/acme/docs")

    def test_ambiguous_parent_refinement_clarifies_regardless_of_row_order(self):
        for query in (
            "acme manual and website",
            "update acme docs and website",
            "update acme website and docs",
        ):
            with self.subTest(query=query):
                res = self.catalog.route(query, self.root)
                self.assertEqual(res["status"], "clarify")
                self.assertEqual(set(res["choices"]), {"work/acme/web", "work/acme/docs"})

    def test_disambiguation_returns_clarify(self):
        res = self.catalog.route("prepare release", self.root)
        self.assertEqual(res["status"], "clarify")
        self.assertEqual(set(res["choices"]), {"work/acme/web", "work/acme/docs"})

    def test_note_shortcut_attaches_project_reference(self):
        res = self.catalog.route("note idea for rust", self.root)
        self.assertEqual(res["status"], "selected")
        self.assertEqual(res["target"], "individual/inbox")
        self.assertEqual(res["references"], ["learn/rust-basics"])

    def test_isolated_product_does_not_load_internal_guides(self):
        res = self.catalog.route("inspect vendorkit", self.root)
        self.assertEqual(res["status"], "selected")
        self.assertEqual(res["kind"], "product")
        self.assertNotIn("work/vendor-kit/AGENTS.md", res["read"])

    def test_cross_owner_request_from_nested_folder_clarifies(self):
        res = self.catalog.route("open rust", self.root / "work/acme/web")
        self.assertEqual(res["status"], "clarify")
        self.assertEqual(set(res["choices"]), {"learn/rust-basics", "work/acme/web"})

    def test_rejects_guides_on_isolated_product(self):
        bad = self.root / "work/registry.md"
        bad.write_text(
            bad.read_text(encoding="utf-8").replace(
                "| vendor-kit | Vendor Kit | product | vendorkit | - | standalone |",
                "| vendor-kit | Vendor Kit | product | vendorkit | AGENTS.md | standalone |",
            ),
            encoding="utf-8",
        )
        with self.assertRaises(ValueError):
            Catalog(self.root)

    def test_cross_environment_shortcuts_respect_scope_boundary(self):
        for cwd, query in (
            (self.root / "work", "individual"),
            (self.root / "work", "note something"),
            (self.root / "individual/inbox", "work"),
            (self.root / "work/acme/web", "work"),
        ):
            with self.subTest(cwd=cwd.name, query=query):
                res = self.catalog.route(query, cwd)
                self.assertEqual(res["status"], "clarify")

    def test_disambiguation_not_overridden_by_unrelated_alias(self):
        conflict = self.catalog.route("rust release", self.root)
        self.assertEqual(conflict["status"], "clarify")
        self.assertEqual(
            set(conflict["choices"]),
            {"learn/rust-basics", "work/acme/web", "work/acme/docs"},
        )
        resolved = self.catalog.route("acme web release", self.root)
        self.assertEqual(resolved["status"], "selected")
        self.assertEqual(resolved["target"], "work/acme/web")

    def test_unregistered_nested_folder_is_not_active(self):
        unknown = self.root / "work/unknown"
        unknown.mkdir(parents=True)
        self.assertIsNone(self.catalog.active(unknown))
        self.assertEqual(self.catalog.route("", unknown)["status"], "clarify")

    def test_nested_project_inherits_parent_guides(self):
        _write(self.root / "work/acme/AGENTS.md", "# Acme Client Rules\n")
        reg = self.root / "work/registry.md"
        reg.write_text(
            reg.read_text(encoding="utf-8").replace(
                "| acme | Acme Corp | client | acme | - | active |",
                "| acme | Acme Corp | client | acme | AGENTS.md | active |",
            ),
            encoding="utf-8",
        )
        cat = Catalog(self.root)
        res = cat.route("check acme site", self.root)
        self.assertEqual(res["target"], "work/acme/web")
        self.assertIn("work/acme/AGENTS.md", res["read"])
        self.assertIn("work/acme/web/AGENTS.md", res["read"])
        self.assertLess(
            res["read"].index("work/acme/AGENTS.md"),
            res["read"].index("work/acme/web/AGENTS.md"),
        )

    def test_file_entry_owner_and_relative_guide_consistent(self):
        # Env-level file (unregistered parent folder) -> owner is environment
        _write(self.root / "work/sample/readme.md", "# Sample\n")
        _write(self.root / "work/sample/guide.md", "# Guide\n")
        # Project-nested file (inside registered work/acme/web) -> owner is work/acme/web (LR-006 / R01)
        _write(self.root / "work/acme/web/spec.md", "# Web Spec\n")
        reg = self.root / "work/registry.md"
        reg.write_text(
            reg.read_text(encoding="utf-8").replace(
                "| vendor-kit | Vendor Kit | product | vendorkit | - | standalone |",
                "| vendor-kit | Vendor Kit | product | vendorkit | - | standalone |\n"
                "| sample/readme.md | Sample Readme | file | samplereadme | guide.md | active |\n"
                "| acme/web/spec.md | Web Spec | file | webspec | - | active |",
            ),
            encoding="utf-8",
        )
        cat = Catalog(self.root)
        # Env-level file
        self.assertEqual(cat.active(self.root / "work/sample"), "work")
        res_env = cat.route("samplereadme", self.root)
        self.assertEqual(res_env["status"], "selected")
        self.assertEqual(res_env["owner"], "work")
        self.assertEqual(res_env["target"], "work/sample/readme.md")
        self.assertIn("work/sample/guide.md", res_env["read"])
        with self.assertRaises(ValueError):
            cat.owner("work/sample/readme.md")

        # Project-nested file from both root AND inside its own project folder
        for cwd in (self.root, self.root / "work/acme/web"):
            for query in ("webspec", "work/acme/web/spec.md"):
                with self.subTest(cwd=cwd.name, query=query):
                    res = cat.route(query, cwd)
                    self.assertEqual(res["status"], "selected")
                    self.assertEqual(res["target"], "work/acme/web/spec.md")
                    self.assertEqual(res["owner"], "work/acme/web")
        with self.assertRaisesRegex(ValueError, "work/acme/web"):
            cat.owner("work/acme/web/spec.md")

    def test_r02_explicit_paths_preserve_case_unicode_and_spaces(self):
        (self.root / "work/AppCase").mkdir(parents=True)
        (self.root / "work/Проект").mkdir(parents=True)
        (self.root / "work/My Space App").mkdir(parents=True)
        reg = self.root / "work/registry.md"
        reg.write_text(
            reg.read_text(encoding="utf-8").replace(
                "| vendor-kit | Vendor Kit | product | vendorkit | - | standalone |",
                "| vendor-kit | Vendor Kit | product | vendorkit | - | standalone |\n"
                "| AppCase | Case App | project | caseapp | - | active |\n"
                "| Проект | Cyrillic Project | project | cyrproj | - | active |\n"
                "| My Space App | Space App | project | spaceapp | - | active |",
            ),
            encoding="utf-8",
        )
        cat = Catalog(self.root)
        self.assertEqual(cat.route("inspect work/AppCase", self.root)["target"], "work/AppCase")
        self.assertEqual(cat.route("work/Проект", self.root)["target"], "work/Проект")
        self.assertEqual(cat.route('open "work/My Space App"', self.root)["target"], "work/My Space App")

    def test_k09_r02_case_sensitive_filesystem_separates_appcase_and_appcase_lower(self):
        import os

        # Detect whether the temp filesystem is genuinely case-sensitive (works on Linux & case-sensitive macOS)
        probe = self.root / "CaseProbeDir"
        probe.mkdir()
        is_case_sensitive = (os.name != "nt") and not (self.root / "caseprobedir").exists()
        probe.rmdir()
        if not is_case_sensitive:
            self.skipTest("Filesystem is case-insensitive")

        (self.root / "work/AppCase").mkdir(parents=True)
        (self.root / "work/appcase").mkdir(parents=True)
        reg = self.root / "work/registry.md"
        reg.write_text(
            reg.read_text(encoding="utf-8").replace(
                "| vendor-kit | Vendor Kit | product | vendorkit | - | standalone |",
                "| vendor-kit | Vendor Kit | product | vendorkit | - | standalone |\n"
                "| AppCase | Case App | project | caseapp | - | active |\n"
                "| appcase | Lower Case App | project | lowerapp | - | active |",
            ),
            encoding="utf-8",
        )
        cat = Catalog(self.root)
        self.assertEqual(cat.route("work/AppCase", self.root)["target"], "work/AppCase")
        self.assertEqual(cat.route("work/appcase", self.root)["target"], "work/appcase")
        self.assertEqual(cat.route("appcase", self.root)["status"], "clarify")
        self.assertEqual(cat.route("inspect work/APPCASE", self.root)["status"], "clarify")

    def test_k08_conflicting_environment_triggers_and_explicit_env_clarify(self):
        # Add diary/personal/ideas triggers matching default registry.md
        reg = self.root / "registry.md"
        reg.write_text(
            reg.read_text(encoding="utf-8").replace(
                "| individual | Second Brain | individual, notes |",
                "| individual | Second Brain | individual, personal, notes, diary, ideas |",
            ),
            encoding="utf-8",
        )
        cat = Catalog(self.root)
        for cwd, query in (
            (self.root / "work/acme/web", "individual diary"),
            (self.root / "work/acme/web", "personal ideas"),
            (self.root, "individual work/acme/web"),
            (self.root / "individual/inbox", "work project"),
        ):
            with self.subTest(cwd=cwd.name, query=query):
                res = cat.route(query, cwd)
                self.assertEqual(res["status"], "clarify")

    def test_z17_indented_tables_strict_separator_and_required_main_table(self):
        # 2-space indented Refinements table loads properly
        reg = self.root / "work/registry.md"
        reg.write_text(
            reg.read_text(encoding="utf-8").replace(
                "| Parent | Keywords | Target |\n|---|---|---|\n| acme | docs, manual, guide | acme/docs |\n| acme | site, web, website | acme/web |",
                "  | Parent | Keywords | Target |\n  |---|---|---|\n  | acme | docs, manual, guide | acme/docs |\n  | acme | site, web, website | acme/web |",
            ),
            encoding="utf-8",
        )
        cat = Catalog(self.root)
        self.assertEqual(cat.route("check acme site", self.root)["target"], "work/acme/web")

        # Single colon ':' separator cell rejected
        bad_sep = self.root / "work/registry.md"
        bad_sep.write_text(bad_sep.read_text(encoding="utf-8").replace("|---|---|---|", "|:|:|:|"), encoding="utf-8")
        with self.assertRaises(ValueError):
            Catalog(self.root)

        # Env registry with heading only (no Path table) rejected
        bad_sep.write_text("# Empty work registry\n", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "missing main registry table"):
            Catalog(self.root)

    def test_z18_table_order_produces_identical_validation(self):
        # Disambiguation keyword 'acme' conflicts with Path entry 'acme' regardless of whether Choices is before or after Path
        reg = self.root / "work/registry.md"
        with_after = reg.read_text(encoding="utf-8").replace(
            "| release | acme/web, acme/docs |",
            "| release | acme/web, acme/docs |\n| acme | acme/web, acme/docs |",
        )
        reg.write_text(with_after, encoding="utf-8")
        with self.assertRaises(ValueError):
            Catalog(self.root)

        # Now put Disambiguations BEFORE Path table -> MUST still fail identically
        parts = with_after.split("## Disambiguations")
        reordered = "## Disambiguations" + parts[1] + "\n" + parts[0]
        reg.write_text(reordered, encoding="utf-8")
        with self.assertRaises(ValueError):
            Catalog(self.root)

    def test_z19_multiple_disambiguations_checked_independently(self):
        (self.root / "work/a1").mkdir()
        (self.root / "work/b1").mkdir()
        (self.root / "work/c1").mkdir()
        reg = self.root / "work/registry.md"
        text = reg.read_text(encoding="utf-8").replace(
            "| vendor-kit | Vendor Kit | product | vendorkit | - | standalone |",
            "| vendor-kit | Vendor Kit | product | vendorkit | - | standalone |\n"
            "| a1 | Alpha One | project | a1 | - | active |\n"
            "| b1 | Beta One | project | b1 | - | active |\n"
            "| c1 | Gamma One | project | c1 | - | active |",
        ).replace(
            "| release | acme/web, acme/docs |",
            "| release | a1, b1 |\n| export | b1, c1 |",
        )
        reg.write_text(text, encoding="utf-8")
        cat = Catalog(self.root)
        # a1 is in release but NOT in export -> MUST clarify
        self.assertEqual(cat.route("a1 release export", self.root)["status"], "clarify")
        # b1 is in BOTH release and export -> resolves cleanly
        self.assertEqual(cat.route("b1 release export", self.root)["target"], "work/b1")

    def test_z20_nested_parent_refinement_and_explicit_parent_conflict(self):
        (self.root / "work/acme/web/final").mkdir(parents=True)
        reg = self.root / "work/registry.md"
        text = reg.read_text(encoding="utf-8").replace(
            "| acme/web | Acme Website | project | acme web | AGENTS.md | active |",
            "| acme/web | Acme Website | project | acme web, beta | AGENTS.md | active |\n"
            "| acme/web/final | Acme Final | project | acme final | - | active |",
        ).replace(
            "| acme | site, web, website | acme/web |",
            "| acme | site, web, website | acme/web |\n| acme/web | contact | acme/web/final |",
        )
        reg.write_text(text, encoding="utf-8")
        cat = Catalog(self.root)
        self.assertEqual(cat.route("beta contact", self.root)["target"], "work/acme/web/final")
        # Explicit parent path + child refinement keyword -> clarify both
        res = cat.route("work/acme site", self.root)
        self.assertEqual(res["status"], "clarify")
        self.assertEqual(set(res["choices"]), {"work/acme", "work/acme/web"})

    def test_z21_z22_markdown_backticks_unknown_path_and_quick_note_paths(self):
        # Z21: Backtick-wrapped unknown path & unknown path + 'loomroute' MUST clarify
        self.assertEqual(self.catalog.route("check `work/acme/missing`", self.root)["status"], "clarify")
        self.assertEqual(self.catalog.route("loomroute work/acme/missing", self.root)["status"], "clarify")

        # Z22: Quick note to explicit section path preserves reference; unknown path clarifies
        (self.root / "work/tasks").mkdir()
        reg = self.root / "work/registry.md"
        reg.write_text(
            reg.read_text(encoding="utf-8").replace(
                "| vendor-kit | Vendor Kit | product | vendorkit | - | standalone |",
                "| vendor-kit | Vendor Kit | product | vendorkit | - | standalone |\n"
                "| tasks | Tasks Section | section | todos | - | active |",
            ),
            encoding="utf-8",
        )
        cat = Catalog(self.root)
        res_ok = cat.route("note work/tasks follow up", self.root)
        self.assertEqual(res_ok["status"], "selected")
        self.assertEqual(res_ok["references"], ["work/tasks"])
        self.assertEqual(cat.route("note work/doesnotexist idea", self.root)["status"], "clarify")

    def test_z23_z24_z25_z26_reserved_folder_missing_env_guide_isolated_child_and_root_cmds(self):
        # Z23: Folder named 'keys' rejected at registration (matches memory secret-name guard)
        (self.root / "work/keys").mkdir()
        reg = self.root / "work/registry.md"
        orig_reg = reg.read_text(encoding="utf-8")
        reg.write_text(
            orig_reg.replace(
                "| vendor-kit | Vendor Kit | product | vendorkit | - | standalone |",
                "| vendor-kit | Vendor Kit | product | vendorkit | - | standalone |\n"
                "| keys | Keys App | project | keysapp | - | active |",
            ),
            encoding="utf-8",
        )
        with self.assertRaisesRegex(ValueError, "reserved sensitive segment"):
            Catalog(self.root)
        reg.write_text(orig_reg, encoding="utf-8")

        # Z25: Child registered inside isolated product rejected
        _write(self.root / "work/vendor-kit/code/AGENTS.md", "# hidden\n")
        reg.write_text(
            orig_reg.replace(
                "| vendor-kit | Vendor Kit | product | vendorkit | - | standalone |",
                "| vendor-kit | Vendor Kit | product | vendorkit | - | standalone |\n"
                "| vendor-kit/code | Vendor Code | project | vcode | AGENTS.md | active |",
            ),
            encoding="utf-8",
        )
        with self.assertRaisesRegex(ValueError, "isolated"):
            Catalog(self.root)
        reg.write_text(orig_reg, encoding="utf-8")

        # Z26: Root system commands & Russian create-environment phrase route to '.'
        cat = Catalog(self.root)
        for q in ("troubleshoot", "anti-patterns", "Создай новую среду с названием demo"):
            with self.subTest(q=q):
                res = cat.route(q, self.root)
                self.assertEqual(res["status"], "selected")
                self.assertEqual(res["owner"], ".")

        # Z24: Missing mandatory work/AGENTS.md fails route/describe
        agents_file = self.root / "work/AGENTS.md"
        saved = agents_file.read_text(encoding="utf-8")
        agents_file.unlink()
        with self.assertRaisesRegex(ValueError, "Missing guide file"):
            cat.route("work", self.root)
        agents_file.write_text(saved, encoding="utf-8")

    def test_r03_quick_note_cross_scope_clarifies_with_project_reference(self):
        res = self.catalog.route("note remember edge case", self.root / "work/acme/web")
        self.assertEqual(res["status"], "clarify")
        self.assertEqual(set(res["choices"]), {"individual/inbox", "work/acme/web"})
        self.assertEqual(res.get("references"), ["work/acme/web"])
        self.assertIn("individual/inbox", res["message"])

    def test_l02_empty_table_with_invalid_header_or_missing_separator_rejected(self):
        reg = self.root / "work/registry.md"
        bad_empty = reg.read_text(encoding="utf-8") + "\n| Path | Wrong | Wrong |\n|---|---|---|\n"
        reg.write_text(bad_empty, encoding="utf-8")
        with self.assertRaises(ValueError):
            Catalog(self.root)

    def test_nonexistent_subpath_returns_clarify(self):
        res = self.catalog.route("work/acme/missing", self.root)
        self.assertEqual(res["status"], "clarify")

    def test_tables_ignore_fenced_code_and_html_comments(self):
        reg = self.root / "work/registry.md"
        reg.write_text(
            reg.read_text(encoding="utf-8")
            + "\n<!--\n| Path | Name | Type | Aliases | Guides | Status |\n|---|---|---|---|---|---|\n| ghost | Ghost | project | ghost | - | active |\n-->\n"
            + "\n```markdown\n| Path | Name | Type | Aliases | Guides | Status |\n|---|---|---|---|---|---|\n| fenced | Fenced | project | fenced | - | active |\n```\n",
            encoding="utf-8",
        )
        cat = Catalog(self.root)
        self.assertNotIn("work/ghost", cat.records)
        self.assertNotIn("work/fenced", cat.records)

    def test_rejects_wrong_registry_column_headers(self):
        reg = self.root / "registry.md"
        reg.write_text(
            reg.read_text(encoding="utf-8").replace(
                "| Environment | Purpose | Triggers |",
                "| Environment | Wrong | Wrong |",
            ),
            encoding="utf-8",
        )
        with self.assertRaises(ValueError):
            Catalog(self.root)

    def test_skills_dir_routes_explicit_query_to_matching_environment(self):
        (self.root / "skills").mkdir(exist_ok=True)
        res = self.catalog.route("project", self.root / "skills")
        self.assertEqual(res["status"], "selected")
        self.assertEqual(res["target"], "work")

    def test_z38_local_registry_overlay_in_root_and_env(self):
        (self.root / "work/vip-client").mkdir(parents=True)
        _write(
            self.root / "work/registry.local.md",
            "| Path | Name | Type | Aliases | Guides | Status |\n"
            "|---|---|---|---|---|---|\n"
            "| vip-client | VIP Client | client | vipclient | - | active |\n",
        )
        (self.root / "private_env/demo").mkdir(parents=True)
        _write(self.root / "private_env/AGENTS.md", "Read ../AGENTS.md and registry.md\n")
        _write(self.root / "private_env/CLAUDE.md", "Read ../AGENTS.md and registry.md\n")
        _write(
            self.root / "private_env/registry.md",
            "| Path | Name | Type | Aliases | Guides | Status |\n"
            "|---|---|---|---|---|---|\n"
            "| demo | Private Demo | project | privdemo | - | active |\n",
        )
        _write(
            self.root / "registry.local.md",
            "| Environment | Purpose | Triggers |\n"
            "|---|---|---|\n"
            "| private_env | Private local env | privenv |\n",
        )
        cat = Catalog(self.root)
        self.assertEqual(cat.route("vipclient", self.root)["target"], "work/vip-client")
        self.assertEqual(cat.route("privdemo", self.root)["target"], "private_env/demo")


if __name__ == "__main__":
    unittest.main()
