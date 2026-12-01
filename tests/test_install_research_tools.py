import importlib.util
import json
import sys
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("install_research_tools", ROOT / "scripts" / "install_research_tools.py")
installer = importlib.util.module_from_spec(SPEC)
assert SPEC and SPEC.loader
sys.modules["install_research_tools"] = installer
SPEC.loader.exec_module(installer)


class InstallResearchToolsTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.base = Path(self.tmp.name).resolve()
        self.home = self.base / "home"
        self.db = self.base / "my research db"
        self.home.mkdir()
        (self.db / "registry").mkdir(parents=True)
        (self.db / "scripts").mkdir()
        (self.db / "wiki-config.json").write_text("{}", encoding="utf-8")
        (self.db / "scripts" / "db_search.py").write_text("# search\n", encoding="utf-8")
        (self.db / "AGENTS.md").write_text("# Rules\n\nKeep this line.\n", encoding="utf-8")
        for name in installer.ALL_SKILLS:
            folder = self.db / "templates" / "research-skills" / name
            folder.mkdir(parents=True)
            (folder / "SKILL.md").write_text(f"---\nname: {name}\ndescription: d\n---\nDB {{{{DB_ROOT}}}}\n", encoding="utf-8")
        references = self.db / "templates" / "research-skills" / "db-search" / "references"
        references.mkdir()
        (references / "external-search.md").write_text("external\n", encoding="utf-8")

    def tearDown(self):
        self.tmp.cleanup()

    def run_install(self, apply=True, clients=("claude", "codex"), skills=installer.ALL_SKILLS, workspaces=(), **extra):
        return installer.install(self.db, self.home, list(clients), list(skills), list(workspaces), apply=apply, **extra)

    def config(self):
        return json.loads((self.home / ".rch" / "search.json").read_text(encoding="utf-8"))

    def test_preview_writes_nothing(self):
        before = (self.db / "AGENTS.md").read_bytes()
        result = self.run_install(apply=False)
        self.assertFalse(result["applied"])
        self.assertEqual(list(self.home.iterdir()), [])
        self.assertEqual((self.db / "AGENTS.md").read_bytes(), before)

    def test_apply_installs_skills_for_each_client_with_the_database_path(self):
        self.run_install()
        for folder in (self.home / ".claude" / "skills", self.home / ".agents" / "skills"):
            for name in installer.ALL_SKILLS:
                text = (folder / name / "SKILL.md").read_text(encoding="utf-8")
                self.assertIn(self.db.as_posix(), text)
                self.assertNotIn("{{DB_ROOT}}", text)
            self.assertTrue((folder / "db-search" / "references" / "external-search.md").is_file())
        self.assertEqual(self.config()["db_root"], self.db.as_posix())

    def test_path_is_recorded_in_agents_once_per_system(self):
        self.run_install()
        self.run_install()
        text = (self.db / "AGENTS.md").read_text(encoding="utf-8")
        self.assertIn("Keep this line.", text)
        self.assertEqual(text.count(installer.BLOCK_BEGIN), 1)
        self.assertEqual(text.count(f"- {installer.system_label()}: DB root `{self.db.as_posix()}`"), 1)

    def test_lines_for_other_systems_are_kept(self):
        other = f"{installer.BLOCK_BEGIN}\n- OtherOS: DB root `/x`; search config `y`\n{installer.BLOCK_END}\n"
        (self.db / "AGENTS.md").write_text("# Rules\n" + other + "after\n", encoding="utf-8")
        self.run_install()
        text = (self.db / "AGENTS.md").read_text(encoding="utf-8")
        self.assertIn("- OtherOS: DB root `/x`", text)
        self.assertIn(f"- {installer.system_label()}: DB root", text)
        self.assertTrue(text.rstrip().endswith("after"))

    def test_selected_skills_only(self):
        self.run_install(clients=["claude"], skills=["db-search"])
        self.assertEqual([p.name for p in (self.home / ".claude" / "skills").iterdir()], ["db-search"])
        self.assertFalse((self.home / ".agents").exists())

    def test_existing_unmanaged_skill_is_not_replaced_without_force(self):
        target = self.home / ".claude" / "skills" / "db-search"
        target.mkdir(parents=True)
        (target / "SKILL.md").write_text("mine\n", encoding="utf-8")
        result = self.run_install(clients=["claude"], skills=["db-search"])
        self.assertEqual((target / "SKILL.md").read_text(encoding="utf-8"), "mine\n")
        self.assertTrue(any(a["action"].startswith("skipped") for a in result["actions"]))
        self.run_install(clients=["claude"], skills=["db-search"], force=True)
        self.assertIn("name: db-search", (target / "SKILL.md").read_text(encoding="utf-8"))
        self.assertEqual(len(list(target.glob("SKILL.md.*.bak"))), 1)

    def test_existing_legacy_codex_folder_is_updated_in_place(self):
        legacy = self.home / ".codex" / "skills" / "db-search"
        legacy.mkdir(parents=True)
        (legacy / "binding.json").write_text(json.dumps({"managed_by": installer.MANAGED_BY}), encoding="utf-8")
        (legacy / "SKILL.md").write_text("old\n", encoding="utf-8")
        self.run_install(clients=["codex"], skills=["db-search"])
        self.assertIn("name: db-search", (legacy / "SKILL.md").read_text(encoding="utf-8"))
        self.assertFalse((self.home / ".agents" / "skills" / "db-search").exists())

    def test_workspace_is_added_and_other_settings_survive(self):
        research = self.base / "research"
        research.mkdir()
        (self.home / ".rch").mkdir()
        (self.home / ".rch" / "search.json").write_text(
            json.dumps({"exclude": ["secret"], "projects": [{"id": "P-A", "path": "x"}]}), encoding="utf-8"
        )
        self.run_install(workspaces=[("PHD", research)])
        data = self.config()
        self.assertEqual(data["workspaces"], [{"id": "PHD", "path": research.as_posix()}])
        self.assertEqual(data["exclude"], ["secret"])
        self.assertEqual(data["projects"], [{"id": "P-A", "path": "x"}])

    def remember_database(self, folder):
        (self.home / ".rch").mkdir()
        (self.home / ".rch" / "search.json").write_text(json.dumps({"db_root": str(folder)}), encoding="utf-8")

    def test_another_existing_database_needs_force_and_nothing_is_written(self):
        other = self.base / "another db"
        (other / "wiki").mkdir(parents=True)
        (other / "cards").mkdir()
        self.remember_database(other)
        with self.assertRaises(installer.InstallError):
            self.run_install()
        self.assertEqual(list(self.home.rglob("SKILL.md")), [])
        self.assertNotIn("local-install", (self.db / "AGENTS.md").read_text(encoding="utf-8"))
        self.run_install(force=True)
        self.assertEqual(Path(self.config()["db_root"]), self.db)

    def test_a_moved_database_is_picked_up_without_force(self):
        self.remember_database(self.base / "old place that is gone")
        result = self.run_install()
        self.assertEqual(Path(self.config()["db_root"]), self.db)
        self.assertTrue(any("previous database folder not found" in a["action"] for a in result["actions"]))

    def test_home_cannot_be_a_workspace(self):
        with self.assertRaises(installer.InstallError):
            self.run_install(workspaces=[("PHD", self.home)])

    def test_incomplete_database_is_refused(self):
        (self.db / "scripts" / "db_search.py").unlink()
        with self.assertRaises(installer.InstallError):
            self.run_install(apply=False)

    def test_former_skill_name_is_retired_only_when_installer_made_it(self):
        mine = self.home / ".claude" / "skills" / "rch-search"
        mine.mkdir(parents=True)
        (mine / "SKILL.md").write_text("old", encoding="utf-8")
        (mine / "binding.json").write_text(json.dumps({"managed_by": installer.MANAGED_BY}), encoding="utf-8")
        theirs = self.home / ".agents" / "skills" / "rch-search"
        theirs.mkdir(parents=True)
        (theirs / "SKILL.md").write_text("someone else", encoding="utf-8")

        self.run_install(apply=False, skills=["db-search"])
        self.assertTrue(mine.is_dir())

        self.run_install(skills=["db-search"])
        self.assertFalse(mine.exists())
        self.assertTrue((theirs / "SKILL.md").is_file())
        retired = list((self.home / ".rch" / "retired").iterdir())
        self.assertEqual(len(retired), 1)
        self.assertEqual((retired[0] / "SKILL.md").read_text(encoding="utf-8"), "old")

    def test_both_former_names_are_retired_and_a_hand_made_one_stays(self):
        for former in ("db-research", "rch-search"):
            folder = self.home / ".claude" / "skills" / former
            folder.mkdir(parents=True)
            (folder / "SKILL.md").write_text("old", encoding="utf-8")
            (folder / "binding.json").write_text(
                json.dumps({"schema_version": 1, "managed_by": installer.MANAGED_BY}), encoding="utf-8")
        mine = self.home / ".agents" / "skills" / "db-research"
        mine.mkdir(parents=True)
        (mine / "SKILL.md").write_text("hand made", encoding="utf-8")

        self.run_install(clients=["claude", "codex"], skills=["db-search"])

        self.assertEqual([p.name for p in (self.home / ".claude" / "skills").iterdir()], ["db-search"])
        self.assertEqual((mine / "SKILL.md").read_text(encoding="utf-8"), "hand made")
        retired = sorted(p.name for p in (self.home / ".rch" / "retired").iterdir())
        self.assertEqual(len(retired), 2)
        self.assertTrue(any("db-research" in n for n in retired) and any("rch-search" in n for n in retired))

    def test_repository_templates_are_complete(self):
        for name in installer.ALL_SKILLS:
            self.assertIn("SKILL.md", installer.render_source(ROOT / "templates" / "research-skills" / name, "D:/db"))


if __name__ == "__main__":
    unittest.main()
