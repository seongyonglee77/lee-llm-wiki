import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import release_check  # noqa: E402


class ReleaseCheckTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.write("README.md", "Release: **v1.2.0**\n")
        self.write("docs/changelog.md", "# Log\n\n## 2026-01-01: v1.2.0 something\n")
        self.write("sources/.gitkeep", "")
        self.write("refs.bib", "% generated\n")
        self.write("registry/works.jsonl", "")
        self.write("AGENTS.md", "# Rules\n")

    def tearDown(self):
        self.temp.cleanup()

    def write(self, name, text):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")

    def problems(self, forbidden=None):
        return "\n".join(release_check.audit(self.root, forbidden))

    def test_a_clean_folder_passes(self):
        self.assertEqual(self.problems(), "")

    def test_each_leak_is_reported(self):
        home = "C:" + "\\Users\\" + "Jordan Doe\\notes"
        cases = {
            "sources/paper.md": "full text\n",
            "docs/paper.pdf": "x",
            "docs/a.md": "see " + home + "\\x.md\n",
            "docs/b.md": "write to someone@" + "university.ac.uk\n",
            "docs/c.md": "token ghp_" + "a" * 36 + "\n",
            "docs/d.md": "folder 9_My_Private_DB\n",
        }
        for name, text in cases.items():
            self.write(name, text)
        found = self.problems(["9_My_Private_DB"])
        for expected in ("content file in a data folder: sources/paper.md", "file type that must not be published: docs/paper.pdf",
                         "home folder path: docs/a.md:1", "e-mail address: docs/b.md:1", "looks like a secret: docs/c.md:1",
                         "private word from the forbid file: docs/d.md:1"):
            self.assertIn(expected, found)

    def test_local_install_block_records_and_version_are_checked(self):
        self.write("AGENTS.md", "<!-- " + release_check.INSTALL_MARK + "\n- Windows: DB root `D:/x`\n")
        self.write("refs.bib", "@article{a,\n}\n")
        self.write("README.md", "Release: **v1.1.0**\n")
        found = self.problems()
        for expected in ("Local installation block", "refs.bib contains entries", "version differs"):
            self.assertIn(expected, found)

    def test_site_profile_allows_cards_but_never_full_text(self):
        self.write("cards/2024_Alpha_Study.md", "# Quick Card\n")
        self.write("wiki-site/cards/2024_Alpha_Study.html", '<a href="../wiki/index.html">wiki</a>\n')
        self.assertEqual("\n".join(release_check.audit(self.root, site=True)), "")
        self.write("sources/2024_Alpha_Study.md", "full text\n")
        self.write("wiki-site/wiki/2024_Alpha_Study.html", '<a href="../sources/2024_Alpha_Study.html">text</a>\n')
        found = "\n".join(release_check.audit(self.root, site=True))
        self.assertIn("content file in a data folder: sources/2024_Alpha_Study.md", found)
        self.assertIn("links to unpublished full text", found)

    def test_placeholder_paths_are_allowed(self):
        self.write("docs/e.md", "put it in /home/<name>/wiki or C:\\Users\\<name>\\wiki\n")
        self.assertEqual(self.problems(), "")


if __name__ == "__main__":
    unittest.main()
