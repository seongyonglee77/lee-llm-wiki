import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import check_inbox  # noqa: E402
import duplicates  # noqa: E402
import ingest_batch  # noqa: E402
from llm_wiki_common import file_sha256, write_yaml_md  # noqa: E402

TITLE = "A Fictional Study of Classroom Feedback Practices"
DOI = "10.1234/sample.2024.001"
CARD = f"""---
record_id: paper:2024_Alpha_Classroom-Feedback
title: {TITLE}
doi: {DOI}
summary:
  status: summarized
---
# Quick Card
"""


def lines(*parts):
    return "\n".join(parts) + "\n"


class Library(unittest.TestCase):
    """A temporary DB with one fictional record. PDF text extraction is replaced by a table."""

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        for folder in ("templates", "wiki", "wiki-site", "registry", "indexes", "qc"):
            shutil.copytree(ROOT / folder, self.root / folder)
        shutil.copy(ROOT / "wiki-config.json", self.root / "wiki-config.json")
        for folder in ("inbox", "cards", "sources"):
            (self.root / folder).mkdir()
        (self.root / "cards" / "2024_Alpha_Classroom-Feedback.md").write_text(CARD, encoding="utf-8")
        self.texts = {}
        fake = lambda pdf: {"page1": self.texts.get(Path(pdf).name, ""), "page2": "", "meta_title": "", "reader": "test"}
        for module in (duplicates, check_inbox, ingest_batch):
            patcher = mock.patch.object(module, "quick_text", fake)
            patcher.start()
            self.addCleanup(patcher.stop)

    def tearDown(self):
        self.temp.cleanup()

    def drop(self, name, page1, content=None):
        self.texts[name] = page1
        (self.root / "inbox" / name).write_bytes(content or f"%PDF-1.4 {name}".encode())

    def verdicts(self):
        return {r["file"]: (r["verdict"], r["reason"]) for r in check_inbox.check_inbox(self.root)}


class CheckInboxTests(Library):
    def test_each_kind_of_evidence(self):
        self.drop("doi.pdf", lines("Another running head", f"https://doi.org/{DOI}"))
        self.drop("title.pdf", lines("Journal of Examples", "A Fictional Study of Classroom", "Feedback Practices", "Alex Alpha"))
        self.drop("similar.pdf", lines("A Fictional Study of Classroom Feedback Practice", "Alex Alpha"))
        self.drop("preprint.pdf", lines(TITLE, "doi: 10.5555/preprint.99"))
        self.drop("citing.pdf", lines("A Different Fictional Paper About Peer Review", f"doi: 10.1234/other.1 builds on {DOI}"))
        self.drop("new.pdf", lines("An Unrelated Fictional Paper on Lesson Planning",
                                   f"Earlier work such as {TITLE.lower()} is discussed in this long running sentence of the abstract."))
        self.drop("scan.pdf", "")
        found = self.verdicts()
        self.assertEqual(found["doi.pdf"], ("duplicate", "same_doi"))
        self.assertEqual(found["title.pdf"], ("duplicate", "same_title"))
        self.assertEqual(found["similar.pdf"], ("possible_duplicate", "similar_title"))
        self.assertEqual(found["preprint.pdf"], ("possible_duplicate", "same_title_different_doi"))
        self.assertEqual(found["citing.pdf"], ("possible_duplicate", "existing_doi_among_several_on_first_page"))
        self.assertEqual(found["new.pdf"], ("new", "no_match"))
        self.assertEqual(found["scan.pdf"], ("unreadable", "no_text_before_parsing"))

    def test_identical_file_already_in_papers(self):
        (self.root / "papers").mkdir()
        (self.root / "papers" / "2024_Alpha_Classroom-Feedback.pdf").write_bytes(b"%PDF-1.4 same bytes")
        self.drop("renamed copy.pdf", "", b"%PDF-1.4 same bytes")
        self.assertEqual(self.verdicts()["renamed copy.pdf"], ("duplicate", "identical_file"))

    def test_two_waiting_copies_of_one_new_paper(self):
        page = lines("Another Fictional Paper on Assessment Literacy", "doi: 10.1234/new.7")
        self.drop("a.pdf", page)
        self.drop("b.PDF", page)
        found = check_inbox.check_inbox(self.root)
        self.assertEqual([r["verdict"] for r in found], ["new", "duplicate_in_inbox"])
        self.assertEqual(found[1]["same_as_file"], "a.pdf")

    def test_checking_changes_nothing(self):
        self.drop("doi.pdf", lines(f"doi: {DOI}"))
        snapshot = lambda: sorted((p.relative_to(self.root).as_posix(), p.stat().st_size) for p in self.root.rglob("*"))
        before = snapshot()
        check_inbox.check_inbox(self.root)
        self.assertEqual(snapshot(), before)


class IngestSafetyTests(Library):
    BODY = lines("## Another Fictional Paper on Assessment Literacy Routines", "", "Alex Alpha", "", "2024", "")

    def setUp(self):
        super().setUp()

        def parse(pdf, root, out_dir, write_manifest=False):
            path = out_dir / f"{pdf.stem}.md"
            write_yaml_md(path, {"record_id": f"paper:{pdf.stem}", "stem": pdf.stem}, self.BODY)
            return {"stem": pdf.stem, "source_path": str(path.relative_to(root)), "source_hash": file_sha256(pdf)}

        self.parsed = []

        def counting_parse(pdf, *args, **kwargs):
            self.parsed.append(pdf.name)
            return parse(pdf, *args, **kwargs)

        for name, value in (("parse_pdf", counting_parse),
                            ("verification_result", lambda *a, **k: {"status": "needs_review", "crossref": {"status": "stubbed"}})):
            patcher = mock.patch.object(ingest_batch, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)

    def new_sources(self):
        return sorted(p.name for p in (self.root / "sources").glob("*.md"))

    def test_first_ingest_works_without_papers_and_logs_folders(self):
        shutil.rmtree(self.root / "inbox")
        (self.root / "inbox").mkdir()
        self.assertFalse((self.root / "papers").exists() or (self.root / "logs").exists())
        self.drop("a.pdf", "")
        result = ingest_batch.ingest_batch(self.root)
        self.assertEqual([r["status"] for r in result], ["needs_review"], result)

    def test_same_paper_twice_in_one_batch_makes_one_record(self):
        self.drop("a.pdf", "", b"%PDF-1.4 version a")
        self.drop("b.pdf", "", b"%PDF-1.4 version b")
        result = ingest_batch.ingest_batch(self.root)
        self.assertEqual([r["status"] for r in result], ["needs_review", "duplicate_existing_incomplete"], result)
        self.assertEqual(len(self.new_sources()), 1)
        self.assertTrue((self.root / "inbox" / "b.pdf").exists())

    def test_known_duplicate_is_stopped_before_parsing(self):
        self.drop("again.pdf", lines(f"doi: {DOI}"))
        result = ingest_batch.ingest_batch(self.root)
        self.assertEqual(result[0]["status"], "duplicate_summarized")
        self.assertEqual(self.parsed, [])
        self.assertTrue((self.root / "inbox" / "again.pdf").exists())

    def test_possible_duplicate_is_held_until_the_user_allows_it(self):
        self.drop("similar.pdf", lines("A Fictional Study of Classroom Feedback Practice"))
        held = ingest_batch.ingest_batch(self.root)
        self.assertEqual(held[0]["status"], "possible_duplicate_hold")
        self.assertEqual(self.parsed, [])
        allowed = ingest_batch.ingest_batch(self.root, frozenset({"similar.pdf"}))
        self.assertEqual(allowed[0]["status"], "needs_review", allowed)

    def test_a_failed_move_leaves_nothing_behind(self):
        self.drop("a.pdf", "")
        with mock.patch.object(ingest_batch.shutil, "move", side_effect=OSError("locked")):
            result = ingest_batch.ingest_batch(self.root)
        self.assertEqual(result[0]["status"], "failure")
        self.assertEqual(self.new_sources(), [])
        self.assertTrue((self.root / "inbox" / "a.pdf").exists())


def tiny_pdf(rows):
    """A minimal one-page PDF with real text, so extraction itself can be tested."""
    stream = "BT /F1 12 Tf 72 740 Td 16 TL " + " ".join(f"({row}) Tj T*" for row in rows) + " ET"
    objects = [
        "<< /Type /Catalog /Pages 2 0 R >>",
        "<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F1 5 0 R >> >> /Contents 4 0 R >>",
        f"<< /Length {len(stream)} >>\nstream\n{stream}\nendstream",
        "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    out, offsets = b"%PDF-1.4\n", []
    for number, body in enumerate(objects, 1):
        offsets.append(len(out))
        out += f"{number} 0 obj\n{body}\nendobj\n".encode("latin-1")
    xref = len(out)
    out += f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode()
    out += b"".join(f"{o:010d} 00000 n \n".encode() for o in offsets)
    return out + f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()


class RealPdfTests(unittest.TestCase):
    def test_text_is_read_from_a_real_pdf(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "real.pdf"
            path.write_bytes(tiny_pdf([TITLE, "Alex Alpha", f"doi: {DOI}"]))
            text = duplicates.quick_text(path)
            if not text["reader"]:
                self.skipTest("no PDF text reader installed")
            record = {"record_id": "paper:x", "title": TITLE, "summary_status": "summarized", "doi": DOI,
                      "normalized_title": duplicates.normalized_text(TITLE), "normalized_header_title": ""}
            verdict = duplicates.judge(path, "no-such-hash", text, [record], {})
            self.assertEqual((verdict["verdict"], verdict["reason"]), ("duplicate", "same_doi"), text)


if __name__ == "__main__":
    unittest.main()
