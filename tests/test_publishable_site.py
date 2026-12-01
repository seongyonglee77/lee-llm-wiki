import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from build_html_site import build  # noqa: E402


class PublishableSiteTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name).resolve()
        for folder, text in (("wiki", "# Paper\n\n- [[../sources/p|parsed source]]\n- [[../cards/p|summary card]]\n"),
                             ("cards", "# Quick Card\n"), ("sources", "# Full text of another author\nSECRET-SENTENCE\n")):
            (self.root / folder).mkdir()
            (self.root / folder / "p.md").write_text(text, encoding="utf-8")

    def tearDown(self):
        self.temp.cleanup()

    def pages(self):
        return {p.relative_to(self.root).as_posix(): p.read_text(encoding="utf-8") for p in (self.root / "wiki-site").rglob("*.html")}

    def test_publishable_site_has_no_full_text_and_no_link_to_it(self):
        build(self.root, self.root / "wiki-site")
        self.assertIn("wiki-site/sources/p.html", self.pages())
        build(self.root, self.root / "wiki-site", with_sources=False)
        pages = self.pages()
        self.assertNotIn("wiki-site/sources/p.html", pages)
        self.assertFalse(any("SECRET-SENTENCE" in text for text in pages.values()))
        self.assertFalse(any('sources/p.html' in text for text in pages.values()))
        self.assertIn("parsed source (not published)", pages["wiki-site/wiki/p.html"])
        self.assertIn('href="../cards/p.html"', pages["wiki-site/wiki/p.html"])


if __name__ == "__main__":
    unittest.main()
