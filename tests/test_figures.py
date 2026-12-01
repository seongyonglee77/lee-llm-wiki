import base64
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import figures  # noqa: E402
import release_check  # noqa: E402
from build_html_site import build  # noqa: E402
from qc_report import qc_report  # noqa: E402

PNG = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhWMjWQAAAABJRU5ErkJggg==")
STEM = "2026_Doe_Invented-Figures"


class FigureTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        for folder in ("cards", "wiki/concepts", "registry", "papers"):
            (self.root / folder).mkdir(parents=True)
        (self.root / "cards" / f"{STEM}.md").write_text(
            "---\ntitle: Invented figures\nauthors:\n  - Doe, Jane\nyear: '2026'\ndoi: 10.0000/example\n---\n# Card\n", encoding="utf-8")
        (self.root / "registry" / "works.jsonl").write_text("", encoding="utf-8")
        self.image = self.root / "in.png"
        self.image.write_bytes(PNG)
        self.entry = figures.add_figure(self.root, STEM, self.image, "Figure 2", page=5, caption="An invented diagram")
        (self.root / "wiki" / "concepts" / "idea.md").write_text(
            "# Idea\n\nText about the idea that is long enough to count as a real synthesis page for the check below.\n"
            f"It goes on for another line so the page is not empty.\n\n![[figure:{self.entry['id']}]]\n", encoding="utf-8")

    def tearDown(self):
        self.temp.cleanup()

    def page(self):
        build(self.root, self.root / "wiki-site", with_sources=False)
        return (self.root / "wiki-site" / "wiki" / "concepts" / "idea.html").read_text(encoding="utf-8")

    def copies(self):
        folder = self.root / "wiki-site" / "figures"
        return sorted(p.name for p in folder.glob("*")) if folder.is_dir() else []

    def clear(self, **changes):
        values = {"license_name": "CC BY 4.0", "evidence": "https://example.org/licence", "by": "JD", **changes}
        return figures.set_rights(self.root, self.entry["id"], "cleared", **values)

    def test_a_new_figure_is_unchecked_and_never_published(self):
        self.assertEqual(self.entry["status"], "unchecked")
        self.assertIn("Doe, Jane (2026). Invented figures. https://doi.org/10.0000/example", self.entry["source"])
        self.assertIn("not published", self.page())
        self.assertEqual(self.copies(), [])

    def test_clearing_needs_a_licence_evidence_and_a_person(self):
        for missing in ({"license_name": ""}, {"license_name": "unknown"}, {"evidence": ""}, {"by": ""}):
            with self.assertRaises(figures.FigureError, msg=str(missing)):
                self.clear(**missing)
        self.assertEqual(figures.load_figures(self.root)[0]["status"], "unchecked")

    def test_only_a_cleared_figure_appears_with_source_and_licence_and_leaves_when_withdrawn(self):
        self.clear(license_url="https://creativecommons.org/licenses/by/4.0/")
        html = self.page()
        self.assertIn("<figure><img", html)
        self.assertIn("Source: Doe, Jane (2026)", html)
        self.assertIn("CC BY 4.0</a>", html)
        self.assertEqual(self.copies(), [f"{self.entry['id']}.png"])
        figures.set_rights(self.root, self.entry["id"], "not_permitted", by="JD")
        self.assertIn("not published", self.page())
        self.assertEqual(self.copies(), [])

    def test_a_changed_image_is_no_longer_publishable(self):
        self.clear()
        (self.root / figures.load_figures(self.root)[0]["file"]).write_bytes(PNG + b"edited")
        self.assertIn("not published", self.page())
        self.assertTrue(any("changed" in item for item in figures.check(self.root)))

    def test_the_site_audit_refuses_images_without_a_cleared_record(self):
        self.clear()
        self.page()
        # This folder has no git ignore rules, so the private originals are listed too: that line must be their only one.
        flagged = [p for p in release_check.audit(self.root, site=True) if "image" in p or "figure" in p]
        self.assertEqual([p for p in flagged if not p.startswith("content file in a data folder: figures/")], [])
        (self.root / "wiki" / "sneaked.png").write_bytes(PNG + b"other")
        (self.root / "wiki-site" / "figures" / "unknown.png").write_bytes(PNG + b"third")
        problems = release_check.audit(self.root, site=True)
        self.assertTrue(any("wiki/sneaked.png" in p for p in problems), problems)
        self.assertTrue(any("wiki-site/figures/unknown.png" in p for p in problems), problems)
        self.assertTrue(any("content file in a data folder: figures/" in p for p in problems), "originals must stay private")

    def test_qc_reports_unknown_references_but_not_figure_links(self):
        page = self.root / "wiki" / "concepts" / "idea.md"
        page.write_text(page.read_text(encoding="utf-8") + "\n![[figure:nothing-here]]\n", encoding="utf-8")
        issues = qc_report(self.root)["issues"]
        self.assertTrue(any(i["type"] == "figure_record" and "nothing-here" in i["message"] for i in issues))
        self.assertFalse([i for i in issues if i["type"] == "broken_wikilink" and "figure" in i["target"]])

    def test_the_same_image_is_recorded_once_and_svg_is_refused(self):
        with self.assertRaises(figures.FigureError):
            figures.add_figure(self.root, STEM, self.image, "Figure 3")
        vector = self.root / "in.svg"
        vector.write_text("<svg/>", encoding="utf-8")
        with self.assertRaises(figures.FigureError):
            figures.add_figure(self.root, STEM, vector, "Figure 4")

    def test_extract_keeps_large_embedded_images_and_skips_icons(self):
        (self.root / "papers" / f"{STEM}.pdf").write_bytes(b"%PDF-1.4 invented")
        big = SimpleNamespace(name="Im1.png", data=PNG + b"big", image=SimpleNamespace(size=(900, 600)))
        icon = SimpleNamespace(name="Im2.png", data=PNG + b"icon", image=SimpleNamespace(size=(40, 40)))
        reader = lambda _path: SimpleNamespace(pages=[SimpleNamespace(images=[big, icon])])
        added = figures.extract(self.root, STEM, reader_factory=reader)
        self.assertEqual([(a["page"], a["status"], a["collected_by"]) for a in added], [(1, "unchecked", "pypdf")])
        self.assertFalse((self.root / "figures" / ".extract").exists())
        self.assertEqual(figures.extract(self.root, STEM, reader_factory=reader), [], "running twice adds nothing")


if __name__ == "__main__":
    unittest.main()
