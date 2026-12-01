import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import project_init  # noqa: E402


class RebindTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        base = Path(self.temp.name).resolve()
        self.old = base / "첫 위치" / "my wiki db"
        self.new = base / "second place" / "wiki-db"
        self.project = base / "paper project"
        self.keep = base / "kept"
        (self.old / "registry").mkdir(parents=True)
        (self.old / "wiki-config.json").write_text("{}", encoding="utf-8")
        shutil.copytree(ROOT / "templates" / "phd-project", self.old / "templates" / "phd-project")

    def tearDown(self):
        self.temp.cleanup()

    def move_db(self):
        self.new.parent.mkdir(parents=True)
        shutil.move(str(self.old), str(self.new))

    def files(self):
        return {p.name: p.read_bytes() for p in self.project.iterdir() if p.is_file()}

    def check_profile(self, profile):
        project_init.apply_plan(self.project, self.old, [], profile)
        notes = self.project / "STATUS.md"
        notes.write_text(notes.read_text(encoding="utf-8") + "\nmy own note\n", encoding="utf-8")
        self.move_db()
        before = self.files()
        preview = project_init.rebind(self.project, self.new, apply=False, backup_root=self.keep)
        self.assertEqual(self.files(), before, "preview must not write")
        self.assertFalse(preview["old_db_still_exists"])
        self.assertIn("AGENTS.md", [c["file"] for c in preview["changes"]])
        result = project_init.rebind(self.project, self.new, apply=True, backup_root=self.keep)
        after = self.files()
        self.assertEqual(after["STATUS.md"], before["STATUS.md"], "unrelated files stay as they were")
        for data in after.values():
            text = data.decode("utf-8")
            for form in (str(self.old), self.old.as_posix(), json.dumps(str(self.old))[1:-1]):
                self.assertNotIn(form, text)
        self.assertEqual((Path(result["previous_files_kept_in"]) / "AGENTS.md").read_bytes(), before["AGENTS.md"])
        again = project_init.rebind(self.project, self.new, apply=True, backup_root=self.keep)
        self.assertEqual(again["changes"], [])
        # The initializer accepts the project again with the new location.
        plan = project_init.build_plan(self.project, self.new, [], profile)
        self.assertEqual(plan["create_files"], [])

    def test_core_project_follows_a_moved_database(self):
        self.check_profile("core")

    def test_literature_project_follows_a_moved_database(self):
        self.check_profile("literature")
        config = json.loads((self.project / "project-config.json").read_text(encoding="utf-8"))
        self.assertEqual(Path(config["db_root"]), self.new)

    def test_a_project_without_a_recorded_database_is_refused(self):
        self.project.mkdir()
        (self.project / "AGENTS.md").write_text("# mine\n", encoding="utf-8")
        with self.assertRaises(project_init.InitError):
            project_init.rebind(self.project, self.old, apply=False)


if __name__ == "__main__":
    unittest.main()
