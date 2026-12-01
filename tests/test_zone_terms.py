import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import zone_terms  # noqa: E402
from build_indexes import build_indexes  # noqa: E402
from build_synthesis_links import build_synthesis_links  # noqa: E402
from qc_report import qc_report  # noqa: E402
from sync_related_metadata import sync_card  # noqa: E402

DEFINITION = "A made-up definition that is long enough to explain what the term is for."
SOURCE = "---\nstem: {stem}\n---\nThe study draws on activity theory. We ran semi-structured interviews with teachers.\n"


class ZoneTermTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        for name in ("cards", "sources", "wiki/theories", "wiki/methods", "registry"):
            (self.root / name).mkdir(parents=True)
        (self.root / "registry" / "works.jsonl").write_text("", encoding="utf-8")
        for zone in ("theories", "methods"):
            (self.root / "wiki" / zone / "index.md").write_text(f"# {zone.title()}\n\nMy own introduction.\n", encoding="utf-8")
        for stem in ("paper-a", "paper-b"):
            (self.root / "sources" / f"{stem}.md").write_text(SOURCE.format(stem=stem), encoding="utf-8")
            self.card(stem)

    def tearDown(self):
        self.temp.cleanup()

    def card(self, stem, status="open"):
        (self.root / "cards" / f"{stem}.md").write_text(
            f"---\nstem: {stem}\nrecord_id: paper:{stem}\ntitle: {stem}\nmetadata_status: {status}\n"
            "summary:\n  status: summarized\nrelated:\n  theories: []\n---\n# Deep Summary\n", encoding="utf-8")

    def item(self, name="Activity Theory", quote="The study draws on activity theory.", **extra):
        return {"name": name, "how_used": f"Uses {name}.", "quote": quote, "definition": DEFINITION, **extra}

    def entry(self, stem, **extra):
        base = {"stem": stem, "theories": [self.item()],
                "methods": [self.item("Semi-Structured Interviews", "We ran semi-structured interviews with teachers.")]}
        base.update(extra)
        return base

    def test_the_same_name_or_alias_reuses_one_page(self):
        zone_terms.create_page(self.root, "theories", "Activity Theory", DEFINITION, ["Cultural-Historical Activity Theory"])
        terms = zone_terms.load_terms(self.root, "theories")
        for name in ("activity theory", "Activity Theories", "Cultural historical activity theory"):
            self.assertEqual(zone_terms.find_term(terms, name)["slug"], "activity-theory", name)
        self.assertIsNone(zone_terms.find_term(terms, "Teacher Agency"))

    def test_a_new_name_needs_a_definition_and_lists_what_exists(self):
        zone_terms.create_page(self.root, "theories", "Activity Theory", DEFINITION, [])
        evidence = {"theories": [self.item("Teacher Agency", definition="")], "methods_none_reason": "Conceptual paper."}
        with self.assertRaisesRegex(ValueError, "new theory.*Activity Theory"):
            zone_terms.validate_terms(self.root, evidence, SOURCE)

    def test_apply_previews_then_writes_pages_lists_and_reverse_links(self):
        rows = [self.entry("paper-a"), self.entry("paper-b", methods=[], methods_none_reason="Conceptual paper.")]
        preview = zone_terms.apply_file(self.root, rows, {}, write=False)
        self.assertEqual(preview["new_names"]["theories"], ["Activity Theory"])
        self.assertFalse((self.root / "wiki" / "theories" / "activity-theory.md").exists())
        done = zone_terms.apply_file(self.root, rows, {}, write=True)
        self.assertEqual((done["written"], done["pages_created"]), (True, 2))
        build_synthesis_links(self.root)
        build_indexes(self.root)
        page = (self.root / "wiki" / "theories" / "activity-theory.md").read_text(encoding="utf-8")
        self.assertIn("[[../paper-a|paper-a]] — Uses Activity Theory.", page)
        index = (self.root / "wiki" / "theories" / "index.md").read_text(encoding="utf-8")
        self.assertIn("My own introduction.", index)
        self.assertIn("- [[activity-theory|Activity Theory]] — 2 paper(s)", index)
        self.assertEqual(index.count("[[activity-theory"), 1)
        build_indexes(self.root)  # a second rebuild changes nothing
        self.assertEqual(index, (self.root / "wiki" / "theories" / "index.md").read_text(encoding="utf-8"))
        self.assertEqual(zone_terms.missing_entries(self.root), [])

    def test_one_bad_quote_stops_the_whole_batch(self):
        bad = self.entry("paper-b", theories=[self.item(quote="A sentence that is not in the paper.")])
        result = zone_terms.apply_file(self.root, [self.entry("paper-a"), bad], {}, write=True)
        self.assertFalse(result["written"])
        self.assertIn("paper-b", result["problems"][0])
        self.assertFalse((self.root / "registry" / "synthesis-links.json").exists())

    def test_earlier_curated_links_are_kept_when_tagging_later(self):
        zone_terms.create_page(self.root, "theories", "Activity Theory", DEFINITION, [])
        (self.root / "registry" / "synthesis-links.json").write_text(json.dumps({"papers": {"paper-a": {
            "concepts": ["concepts/agency"],
            "theories": [{"path": "theories/activity-theory", "label": "Activity Theory", "relation": "My own wording."}]}}}),
            encoding="utf-8")
        zone_terms.apply_file(self.root, [self.entry("paper-a")], {}, write=True)
        record = zone_terms.read_links(self.root)["papers"]["paper-a"]
        self.assertEqual(record["concepts"], ["concepts/agency"])
        self.assertEqual([r["relation"] for r in record["theories"]], ["My own wording."])

    def test_a_locked_card_is_never_rewritten(self):
        self.card("paper-a", status="locked")
        zone_terms.apply_file(self.root, [self.entry("paper-a")], {}, write=True)
        card = self.root / "cards" / "paper-a.md"
        before = card.read_bytes()
        self.assertFalse(sync_card(self.root, card))
        self.assertEqual(card.read_bytes(), before)
        self.assertTrue(sync_card(self.root, self.root / "cards" / "paper-b.md"))

    def test_qc_reports_missing_entries_and_double_pages(self):
        zone_terms.create_page(self.root, "theories", "Activity Theory", DEFINITION, [])
        zone_terms.create_page(self.root, "theories", "CHAT", DEFINITION, ["activity theory"])
        kinds = [(i["type"], i.get("zone")) for i in qc_report(self.root, write=False)["issues"]]
        self.assertIn(("theory_method_missing", "theories"), kinds)
        self.assertIn(("theory_method_missing", "methods"), kinds)
        self.assertIn(("duplicate_zone_term", "theories"), kinds)


if __name__ == "__main__":
    unittest.main()
