"""Worktree and test-DB contracts: disposable Git repositories, no real DB access."""

import importlib.util
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from hashlib import sha256
from pathlib import Path
from unittest.mock import Mock

ROOT = Path(__file__).resolve().parents[2]
HELPER = "backend/tests/worktree_db.py"


class DatabaseNamesTest(unittest.TestCase):
    def setUp(self):
        # Import the helper directly, without the DB-bearing pytest conftest.
        spec = importlib.util.spec_from_file_location("worktree_db", ROOT / HELPER)
        self.helper = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.helper)

    def test_names_separate_paths_and_roles(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            roots = [
                base / "pr-checks", base / "pr_checks", base / "other" / "pr-checks",
                base / ("x" * 45 + "a"), base / ("x" * 45 + "b"),
                base / "foo", base / "foo_dbos",
            ]
            names = [name for root in roots for name in self.helper.database_names(root)]
            self.assertEqual(len(names), len(set(names)))
            for name in names:
                self.assertLessEqual(len(name.encode()), 63)
                self.assertRegex(name, r"^[a-z0-9_]+$")
            roots[0].mkdir()
            alias = base / "alias"
            alias.symlink_to(roots[0], target_is_directory=True)
            self.assertEqual(self.helper.database_names(alias), self.helper.database_names(roots[0]))

    def test_explicit_urls_preserve_query_and_respect_override(self):
        create = Mock()
        app = "postgresql+psycopg://agent@localhost:55432/isolated?sslmode=require&application_name=example"
        system = "postgresql://agent@localhost:55432/isolated_dbos?sslmode=require&application_name=example"
        self.assertEqual(self.helper.test_urls(Path.cwd(), app, None, create), (app, system))
        self.assertEqual(self.helper.test_urls(Path.cwd(), app, "explicit", create), (app, "explicit"))
        create.assert_not_called()

    def test_explicit_url_cannot_silently_route_system_to_app_db(self):
        create = Mock()
        prefix = "postgresql+psycopg://agent@localhost:55432"
        for app in (f"{prefix}/?sslmode=require", f"{prefix}/isolated?dbname=isolated", f"{prefix}/{'x' * 63}"):
            with self.subTest(app=app), self.assertRaisesRegex(ValueError, "TEST_DBOS_URL"):
                self.helper.test_urls(Path.cwd(), app, None, create)
        create.assert_not_called()

    def test_implicit_urls_use_owned_names_and_create_only_app(self):
        create = Mock()
        root = Path.cwd()
        app, system = self.helper.database_names(root)
        self.assertEqual(
            self.helper.test_urls(root, None, None, create),
            (f"postgresql+psycopg://agent@localhost:55432/{app}",
             f"postgresql://agent@localhost:55432/{system}"),
        )
        create.assert_called_once_with(app)


class WorktreeRemovalTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.temp = Path(temp.name).resolve()
        self.repo = self.temp / "repo"
        self.repo.mkdir()
        self.env = {
            key: value for key, value in os.environ.items()
            if not key.startswith("GIT_")
        }
        self.env.update(
            GIT_CONFIG_NOSYSTEM="1",
            GIT_CONFIG_GLOBAL=os.devnull,
            PYTHONPATH=str(self.temp),
            DROP_LOG=str(self.temp / "drop.log"),
        )
        (self.temp / "psycopg.py").write_text(
            "import os\n"
            "from pathlib import Path\n"
            "class Connection:\n"
            "    def __enter__(self): return self\n"
            "    def __exit__(self, *args): pass\n"
            "    def execute(self, query):\n"
            "        with open(os.environ['DROP_LOG'], 'a') as f: f.write(str(query) + '\\n')\n"
            "        assert not Path(os.environ['DROP_TARGET']).exists(), 'DROP before removal'\n"
            "def connect(*args, **kwargs): return Connection()\n"
        )
        paths = [".gitignore", "scripts/worktree.sh"]
        if (ROOT / HELPER).exists():
            paths.append(HELPER)
        for path in paths:
            dst = self.repo / path
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ROOT / path, dst)
        (self.repo / "backend").mkdir(exist_ok=True)
        (self.repo / "backend/placeholder").touch()
        self.git("init", "-q")
        self.git("config", "core.excludesFile", os.devnull)
        self.git("config", "user.name", "Worktree Test")
        self.git("config", "user.email", "worktree@example.test")
        self.git("add", ".")
        self.git("commit", "-qm", "fixture")
        self.git("remote", "add", "origin", str(self.repo))
        venv_bin = self.repo / "backend/.venv/bin"
        venv_bin.mkdir(parents=True)
        (venv_bin / "python").symlink_to(sys.executable)

    def git(self, *args, cwd=None):
        return subprocess.check_output(["git", *args], cwd=cwd or self.repo, env=self.env, text=True)

    def command(self, *args, cwd=None, target="test"):
        return subprocess.run(
            ["bash", str(self.repo / "scripts/worktree.sh"), *args],
            cwd=cwd or self.repo, text=True, capture_output=True,
            env={**self.env, "DROP_TARGET": str(self.repo / ".worktrees" / target)},
        )

    def add_worktree(self, name="test"):
        target = self.repo / ".worktrees" / name
        self.git("worktree", "add", "--detach", str(target))
        return target

    def assert_not_removed(self, target, name="test"):
        result = self.command("rm", name)
        self.assertNotEqual(result.returncode, 0, result.stdout)
        self.assertTrue(target.is_dir())
        self.assertFalse((self.temp / "drop.log").exists())

    def test_new_link_is_ignored_and_rm_drops_only_after_removal(self):
        created = self.command("new", "fix/test", "HEAD")
        self.assertEqual(created.returncode, 0, created.stderr)
        target = self.repo / ".worktrees/test"
        self.assertTrue((target / "backend/.venv").is_symlink())
        self.assertEqual(self.git("status", "--porcelain", cwd=target), "")
        removed = self.command("rm", "test")
        self.assertEqual(removed.returncode, 0, removed.stderr)
        self.assertFalse(target.exists())
        log = (self.temp / "drop.log").read_text()
        ident = sha256(os.fsencode(target)).hexdigest()[:32]
        self.assertIn(f'agent_test_app_{ident}', log)
        self.assertIn(f'agent_test_dbos_{ident}', log)
        self.assertEqual(len(log.splitlines()), 2)
        self.git("show-ref", "--verify", "refs/heads/fix/test")

    def test_locked_and_dirty_worktrees_keep_their_databases(self):
        target = self.add_worktree()
        self.git("worktree", "lock", str(target))
        self.assert_not_removed(target)
        self.git("worktree", "unlock", str(target))
        self.git("config", "status.showUntrackedFiles", "no")
        (target / "dirty").touch()
        self.assert_not_removed(target)

    def test_unregistered_and_symlink_targets_do_not_drop(self):
        unmanaged = self.repo / ".worktrees/test"
        unmanaged.mkdir(parents=True)
        self.assert_not_removed(unmanaged)
        target = self.add_worktree("other")
        unmanaged.rmdir()
        unmanaged.symlink_to(target, target_is_directory=True)
        self.assert_not_removed(unmanaged)
        self.assert_not_removed(target, "../.worktrees/other")


if __name__ == "__main__":
    unittest.main()
