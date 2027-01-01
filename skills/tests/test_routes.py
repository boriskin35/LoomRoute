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
        import os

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
        if os.name != "nt":
            # On POSIX, wrong-cased explicit path must NOT silently select work/AppCase
            self.assertEqual(cat.route("inspect work/appcase", self.root)["status"], "clarify")
            # Separate AppCase and appcase folders on Linux must not mix
            (self.root / "work/appcase").mkdir(parents=True)
            reg.write_text(
                reg.read_text(encoding="utf-8")
                + "| appcase | Lower Case App | project | lowerapp | - | active |\n",
                encoding="utf-8",
            )
            cat2 = Catalog(self.root)
            self.assertEqual(cat2.route("work/AppCase", self.root)["target"], "work/AppCase")
            self.assertEqual(cat2.route("work/appcase", self.root)["target"], "work/appcase")
            self.assertEqual(cat2.route("appcase", self.root)["status"], "clarify")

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


if __name__ == "__main__":
    unittest.main()
