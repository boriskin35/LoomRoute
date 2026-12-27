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


if __name__ == "__main__":
    unittest.main()
