import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import health_check  # noqa: E402


def snapshot(root: Path) -> dict:
    return {p.relative_to(root).as_posix(): p.read_bytes() for p in root.rglob("*")
            if p.is_file() and ".git" not in p.parts and not p.relative_to(root).as_posix().startswith("logs/checks/")}


class HealthCheckTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name) / "wiki root \ud55c\uae00"
        for folder in ("inbox", "sources", "cards", "wiki", "registry"):
            (self.root / folder).mkdir(parents=True)
        (self.root / "wiki-config.json").write_text("{}", encoding="utf-8")
        (self.root / "registry" / "works.jsonl").write_text("", encoding="utf-8")

    def tearDown(self):
        self.temp.cleanup()

    def test_full_check_writes_only_its_report(self):
        before = snapshot(self.root)
        self.assertEqual(health_check.main(["--root", str(self.root), "--full"]), 0)
        self.assertEqual(snapshot(self.root), before, "qc/ and everything else stay untouched")
        self.assertEqual(len(list((self.root / "logs" / "checks").glob("*_full.md"))), 1)

    def test_backups_under_logs_are_not_checked_as_wiki_pages(self):
        backup = self.root / "logs" / "backup-20260101" / "wiki"
        backup.mkdir(parents=True)
        (backup / "index.md").write_text(chr(10).join(["# Old", "", "[[concepts/index|Concepts]]", ""]), encoding="utf-8")
        issues = health_check.qc_report(self.root, write=False)["issues"]
        self.assertEqual([i for i in issues if i["type"] == "broken_wikilink"], [])

    @unittest.skipUnless(shutil.which("git"), "git is not installed")
    def test_tracked_full_text_with_a_remote_is_reported_as_high(self):
        (self.root / "sources" / "paper.md").write_text("full text", encoding="utf-8")
        for command in (["init", "-q"], ["add", "-f", "sources/paper.md"], ["remote", "add", "origin", "https://example.org/x.git"]):
            subprocess.run(["git", "-C", str(self.root), *command], check=True, capture_output=True)
        text, attention = health_check.run(self.root, full=False)
        self.assertTrue(attention)
        self.assertIn("**HIGH:** git tracks 1", text)
        self.assertIn("A remote is configured", text)

    def test_a_folder_that_is_not_a_wiki_is_refused(self):
        with tempfile.TemporaryDirectory() as other:
            self.assertEqual(health_check.main(["--root", other, "--quick"]), 2)


if __name__ == "__main__":
    unittest.main()
