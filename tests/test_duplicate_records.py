import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from build_card import create_or_update_card  # noqa: E402
from ingest_batch import existing_records, summarized_duplicate  # noqa: E402
from llm_wiki_common import read_yaml_md, write_yaml_md  # noqa: E402

CARD = """---
record_id: paper:2024_Alpha_Sample-Study
title: A Fictional Study of Classroom Feedback
doi: 10.1234/sample.2024.001
summary:
  status: unsummarized
---
# Quick Card
"""


class DuplicateRecordTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        (self.root / "cards").mkdir()
        (self.root / "cards" / "2024_Alpha_Sample-Study.md").write_text(CARD, encoding="utf-8")

    def tearDown(self):
        self.temp.cleanup()

    def test_unsummarized_card_still_blocks_a_second_record_with_the_same_doi(self):
        records = existing_records(self.root)
        self.assertEqual([r["summary_status"] for r in records], ["unsummarized"])
        match = summarized_duplicate(Path("again.pdf"), "# Another heading\n\ndoi: 10.1234/sample.2024.001\n", records)
        self.assertIsNotNone(match)
        self.assertEqual(match["record_id"], "paper:2024_Alpha_Sample-Study")

    def test_a_paper_that_only_mentions_the_title_is_not_a_duplicate(self):
        body = ("# A Different Fictional Paper About Peer Review\n\n"
                "Earlier work, A Fictional Study of Classroom Feedback, is discussed here.\n")
        self.assertIsNone(summarized_duplicate(Path("other.pdf"), body, existing_records(self.root)))

    def test_a_freshly_admitted_card_has_no_doi_but_its_source_does(self):
        text = "\n".join([
            "# A Fictional Study of Peer Feedback Routines", "", "Alex Alpha", "", "2024", "",
            "doi: 10.1234/sample.2024.002", "", "## Abstract", "Fictional text.", ""])
        (self.root / "templates").mkdir()
        (self.root / "sources").mkdir()
        (self.root / "templates" / "template-paper-summary.md").write_bytes(
            (ROOT / "templates" / "template-paper-summary.md").read_bytes())
        source = self.root / "sources" / "fresh.md"
        write_yaml_md(source, {"record_id": "paper:fresh", "stem": "fresh"}, text)
        data, _ = read_yaml_md(create_or_update_card(self.root, source))
        self.assertFalse(data.get("doi"))
        match = summarized_duplicate(Path("again.pdf"), text, existing_records(self.root))
        self.assertIsNotNone(match)
        self.assertEqual(match["record_id"], "paper:fresh")


if __name__ == "__main__":
    unittest.main()
