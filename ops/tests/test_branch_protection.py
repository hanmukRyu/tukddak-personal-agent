"""ops/branch-protection.sh 를 가짜 gh 로 돌려 본다. 실제 저장소 설정에는 닿지 않는다."""

import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "branch-protection.sh"
FAKE_GH = """#!/usr/bin/env bash
printf '%s\\n' "$*" >> "$GH_LOG"
case "$*" in
  *"-X PUT"*) cat > "$GH_BODY"; echo "걸었다: backend, frontend" ;;
  *"-X DELETE"*) ;;
  *) [ "${GH_PROTECTED:-0}" = 1 ] && echo '{"required_status_checks":{"strict":false,"checks":["backend","frontend"]},"enforce_admins":true}' || { echo '{"message":"Branch not protected"}'; exit 1; } ;;
esac
"""


class BranchProtectionTests(unittest.TestCase):
    def setUp(self):
        fixture = tempfile.TemporaryDirectory()
        self.addCleanup(fixture.cleanup)
        self.root = Path(fixture.name)
        (self.root / "bin").mkdir()
        gh = self.root / "bin" / "gh"
        gh.write_text(FAKE_GH)
        gh.chmod(0o755)
        self.log, self.body = self.root / "gh.log", self.root / "body.json"

    def run_script(self, *args, protected=False):
        env = {**os.environ, "PATH": f"{self.root / 'bin'}:{os.environ['PATH']}", "GH_LOG": str(self.log), "GH_BODY": str(self.body),
               "REPO": "someone/somewhere", "GH_PROTECTED": "1" if protected else "0"}
        return subprocess.run(["bash", str(SCRIPT), *args], capture_output=True, text=True, env=env)

    def calls(self):
        return self.log.read_text().splitlines() if self.log.exists() else []

    def test_default_only_reads(self):
        for args in ((), ("show",)):
            done = self.run_script(*args)
            self.assertEqual(done.returncode, 0, done.stderr)
            self.assertIn("걸려 있지 않다", done.stdout)
            self.assertIn('"context": "backend"', done.stdout)
        self.assertTrue(self.calls())
        self.assertFalse([c for c in self.calls() if "-X" in c], "보여 주기만 할 때는 설정을 바꾸는 요청을 보내지 않는다")
        self.assertFalse(self.body.exists())

    def test_show_prints_what_is_set(self):
        done = self.run_script(protected=True)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertNotIn("걸려 있지 않다", done.stdout)
        self.assertIn("backend", done.stdout.split("apply 를 주면")[0])

    def test_apply_requires_both_checks_for_admins_too(self):
        done = self.run_script("apply", protected=True)
        self.assertEqual(done.returncode, 0, done.stderr)
        sent = json.loads(self.body.read_text())
        self.assertEqual([c["context"] for c in sent["required_status_checks"]["checks"]], ["backend", "frontend"])
        self.assertIs(sent["required_status_checks"]["strict"], False)
        self.assertIs(sent["enforce_admins"], True)
        self.assertIsNone(sent["required_pull_request_reviews"])
        put = [c for c in self.calls() if "-X PUT" in c]
        self.assertEqual(len(put), 1)
        self.assertIn("repos/someone/somewhere/branches/main/protection", put[0])

    def test_remove_and_unknown_word(self):
        self.assertEqual(self.run_script("remove").returncode, 0)
        self.assertEqual(len([c for c in self.calls() if "-X DELETE" in c]), 1)
        self.assertEqual(self.run_script("aply").returncode, 2)
        self.assertEqual(len([c for c in self.calls() if "-X" in c]), 1, "모르는 말에는 아무 요청도 보내지 않는다")

    def test_the_check_names_are_the_job_names_in_the_workflow(self):
        workflow = (SCRIPT.parents[1] / ".github" / "workflows" / "checks.yml").read_text()
        for name in ("backend", "frontend"):
            self.assertIn(f"    name: {name}\n", workflow)


if __name__ == "__main__":
    unittest.main()
