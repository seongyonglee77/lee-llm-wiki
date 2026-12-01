import shutil
import sys
import json
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from build_indexes import build_indexes  # noqa: E402
from build_synthesis_links import build_synthesis_links  # noqa: E402
from synthesis_map import related_metadata, synthesis_links_for  # noqa: E402


class ZoneTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        (self.root / "registry").mkdir()
        (self.root / "wiki" / "theories").mkdir(parents=True)
        (self.root / "registry" / "synthesis-links.json").write_text(json.dumps({"papers": {
            "paper-a": {"concepts": ["concepts/agency"], "theories": ["theories/sct"], "methods": ["methods/survey"]}}}),
            encoding="utf-8")

    def tearDown(self):
        self.temp.cleanup()

    def test_theory_and_method_links_reach_card_metadata_in_order(self):
        related = related_metadata(self.root, "paper-a")
        self.assertEqual(related["theories"], ["wiki/theories/sct"])
        self.assertEqual(related["methods"], ["wiki/methods/survey"])
        self.assertEqual([i["category"] for i in synthesis_links_for(self.root, "paper-a")], ["concepts", "theories", "methods"])

    def test_reverse_links_are_written_on_theory_pages(self):
        page = self.root / "wiki" / "theories" / "sct.md"
        page.write_text("# Sociocultural theory\n\nWhat it explains.\n", encoding="utf-8")
        self.assertEqual(build_synthesis_links(self.root), 1)
        self.assertIn("[[../paper-a|paper-a]]", page.read_text(encoding="utf-8"))

    def test_an_older_database_gets_the_new_zones_on_rebuild(self):
        shutil.rmtree(self.root / "wiki" / "theories")
        (self.root / "registry" / "works.jsonl").write_text("", encoding="utf-8")
        build_indexes(self.root)
        for zone in ("theories", "methods"):
            self.assertIn("template-wiki-", (self.root / "wiki" / zone / "index.md").read_text(encoding="utf-8"))


class SynthesisLinkTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.root = Path(self.temp_dir.name)
        (self.root / "registry").mkdir()
        (self.root / "registry" / "synthesis-links.json").write_text(
            json.dumps({
                "version": 1,
                "policy": {"mandatory_any_of": ["overviews", "concepts"], "optional": ["projects", "questions"]},
                "papers": {
                    "paper-a": {
                        "overviews": [{"path": "overviews/topic", "label": "Topic", "relation": "anchors the paper"}],
                        "concepts": ["concepts/method"],
                    },
                    "paper-b": {"overviews": ["overviews/topic"]},
                },
            }),
            encoding="utf-8",
        )

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_relationships_are_many_to_many_and_optional_by_category(self):
        paper_a = related_metadata(self.root, "paper-a")
        paper_b = related_metadata(self.root, "paper-b")
        self.assertTrue(paper_a["overviews"] and paper_a["concepts"])
        self.assertEqual(paper_a["projects"], [])
        self.assertTrue(paper_b["overviews"])
        self.assertEqual(paper_b["concepts"], [])

    def test_registry_relationships_have_paths(self):
        links = synthesis_links_for(self.root, "paper-a")
        self.assertTrue(links)
        self.assertTrue(all(item["path"].startswith(("overviews/", "concepts/", "projects/", "questions/")) for item in links))


if __name__ == "__main__":
    unittest.main()
