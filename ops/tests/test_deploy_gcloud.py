"""Exercise deploy/check offline: real Git, fake gh and gcloud, no DB or network."""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


OPS = Path(__file__).resolve().parents[1]


class DeployTests(unittest.TestCase):
    def setUp(self):
        fixture = tempfile.TemporaryDirectory()
        self.addCleanup(fixture.cleanup)
        self.root = Path(fixture.name)
        self.repo = self.root / "repo"
        self.repo.mkdir()
        (self.repo / "ops").mkdir()
        for source in OPS.glob("*.sh"):
            shutil.copy(source, self.repo / "ops")
        for source in OPS.glob("*.py"):
            shutil.copy(source, self.repo / "ops")
        (self.repo / "frontend/public").mkdir(parents=True)
        (self.repo / "frontend/public/committed.txt").write_text("committed")
        (self.repo / "Dockerfile").write_text("FROM scratch\nCOPY frontend/ /app\n")
        (self.repo / ".gitignore").write_text("/.env\n*.local\n")
        (self.repo / ".env").write_text("SUPABASE_URL=https://example.com\n")
        self.git("init", "-q")
        self.git("add", ".")
        self.git("-c", "user.name=Test", "-c", "user.email=test@example.com", "commit", "-qm", "test")
        self.git("remote", "add", "origin", "https://github.com/example/project.git")
        self.sha = self.git("rev-parse", "HEAD").strip()
        self.bin = self.root / "bin"
        self.bin.mkdir()
        self.snapshot_dir = self.root / "snapshots"
        self.snapshot_dir.mkdir()
        self.env = {
            **os.environ,
            "PATH": f"{self.bin}:{os.environ['PATH']}",
            "MOCK_DIR": str(self.root),
            "TMPDIR": str(self.snapshot_dir),
            "DEPLOY_ENV": "staging",
            "SKIP_CHECKS": "",
            "ALLOW_DIRTY": "",
            "DEPLOY_CHECK_SCRIPT": "",
            "DEPLOY_CHECK_STATE": "",
            "DEPLOY_CHECK_ENV": "",
            "DEPLOY_OPEN_LOGIN": "",
            "DEPLOY_ENV_FILE": "",
            "DEPLOY_CANDIDATE_SHA": "",
        }
        self.stub(
            "gh",
            '''
import json, os, sys
from pathlib import Path
p = Path(os.environ["MOCK_DIR"])
args = sys.argv[1:]
with (p / "gh.log").open("a") as log:
    log.write(" ".join(args) + "\\n")
endpoint = args[1]
if "/check-runs" in endpoint:  # Former command, kept to exercise regressions
    print((p / "legacy_checks.txt").read_text(), end="")
elif "/actions/workflows/checks.yml/runs?" in endpoint:
    print((p / "runs.json").read_text(), end="")
elif "/actions/runs/" in endpoint and "/attempts/" in endpoint:
    attempt = endpoint.split("/actions/runs/", 1)[1].split("/jobs", 1)[0].replace("/", "-")
    print((p / f"jobs-{attempt}.json").read_text(), end="")
else:
    sys.exit(f"unexpected gh endpoint: {endpoint}")
''',
        )
        self.stub(
            "gcloud",
            '''
import json, os, sys
from pathlib import Path
p = Path(os.environ["MOCK_DIR"])
args = sys.argv[3:]
with (p / "gcloud.log").open("a") as log:
    log.write(json.dumps(args) + "\\n")
if args[:2] == ["builds", "submit"]:
    source = Path(args[-1]).resolve()
    info = {
        "source": str(source),
        "files": sorted(str(x.relative_to(source)) for x in source.rglob("*") if x.is_file()),
        "committed": (source / "frontend/public/committed.txt").read_text(),
    }
    (p / "build.json").write_text(json.dumps(info))
    if os.environ.get("MOCK_BUILD_FAILURE"):
        sys.exit(1)
elif args[:3] == ["sql", "users", "list"]:
    print(os.environ.get("MOCK_DB_USER", "agent"))
elif args[:3] == ["sql", "users", "create"] and os.environ.get("MOCK_USER_RACE"):
    sys.exit("user already exists")
elif args[:3] == ["iam", "service-accounts", "create"]:
    if os.environ.get("MOCK_SERVICE_ACCOUNT_EXISTS"):
        sys.exit("service account already exists")
    if os.environ.get("MOCK_CLAIM_ACCOUNT"):
        try:
            (p / "claimed-service-account").touch(exist_ok=False)
        except FileExistsError:
            sys.exit("service account already exists")
elif args[:2] == ["secrets", "create"] and args[2] == os.environ.get("MOCK_EXISTING_SECRET"):
    sys.exit("secret already exists")
elif args[:3] == ["secrets", "versions", "add"]:
    sys.stdin.buffer.read()  # Match --data-file=- without retaining fixture key material.
elif args[:2] == ["projects", "describe"]:
    print("123")
''',
        )
        self.stub("openssl", "print('offline-fixture-private-key')")
        self.runs(self.run_data())
        self.jobs(self.job("backend"), self.job("frontend"))
        (self.root / "legacy_checks.txt").write_text("backend\tcompleted\tsuccess\nfrontend\tcompleted\tsuccess\n")

    def git(self, *args):
        return subprocess.check_output(["git", *args], cwd=self.repo, text=True)

    def stub(self, name, code):
        path = self.bin / name
        path.write_text(f"#!{sys.executable}\n{code}")
        path.chmod(0o755)

    def run_data(self, **overrides):
        return {
            "id": 21,
            "run_number": 31,
            "run_attempt": 2,
            "head_sha": self.sha,
            "head_branch": "main",
            "event": "push",
            "status": "completed",
            "conclusion": "success",
            **overrides,
        }

    def runs(self, *runs):
        (self.root / "runs.json").write_text(json.dumps([{"workflow_runs": list(runs)}]))

    def jobs(self, *jobs, run=21, attempt=2):
        (self.root / f"jobs-{run}-attempts-{attempt}.json").write_text(json.dumps([{"jobs": list(jobs)}]))

    def job(self, name, conclusion="success", **overrides):
        return {"name": name, "head_sha": self.sha, "run_id": 21, "status": "completed", "conclusion": conclusion, **overrides}

    def deploy(self, mode="check", **overrides):
        return subprocess.run(
            ["bash", "ops/deploy-gcloud.sh", mode],
            cwd=self.repo,
            env=self.env | overrides,
            text=True,
            capture_output=True,
            check=False,
        )

    def assert_pass(self, result):
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def assert_blocks(self, result):
        self.assertNotEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertFalse((self.root / "gcloud.log").exists(), "gcloud must not run before preflight passes")

    def test_accepts_same_sha_jobs_on_current_attempt(self):
        self.assert_pass(self.deploy())
        seen = (self.root / "gh.log").read_text()
        self.assertIn(f"head_sha={self.sha}", seen)
        self.assertIn("/actions/runs/21/attempts/2/jobs", seen)
        self.assertFalse((self.root / "gcloud.log").exists())

    def test_accepts_exact_sha_manual_run(self):
        self.runs(self.run_data(event="workflow_dispatch", head_branch="fix/branch"))
        self.assert_pass(self.deploy())

    def test_unrelated_skipped_neutral_missing_and_ambiguous_jobs_block(self):
        backend, frontend = self.job("backend"), self.job("frontend")
        cases = [
            [self.job("unrelated")],
            [self.job("backend", "skipped"), self.job("frontend", "skipped")],
            [backend, self.job("frontend", "neutral")],
            [backend],
            [backend, frontend, frontend],
            [backend, self.job("frontend", head_sha="a" * 40)],
            [backend, self.job("frontend", run_id=22)],
        ]
        for jobs in cases:
            with self.subTest(jobs=jobs):
                self.jobs(*jobs)
                (self.root / "legacy_checks.txt").write_text(
                    "".join(f"{job['name']}\tcompleted\t{job['conclusion']}\n" for job in jobs)
                )
                self.assert_blocks(self.deploy())

    def test_rejects_pr_merge_non_main_push_and_wrong_sha(self):
        for run in [
            self.run_data(event="pull_request", head_branch="feature"),
            self.run_data(head_branch="feature"),
            self.run_data(head_sha="a" * 40),
        ]:
            with self.subTest(run=run):
                self.runs(run)
                self.assert_blocks(self.deploy())

    def test_rejects_older_success_when_newest_run_is_pending(self):
        self.runs(self.run_data(id=22, run_number=32, status="queued", conclusion=None), self.run_data())
        self.assert_blocks(self.deploy())

    def test_does_not_take_jobs_from_older_attempt(self):
        self.jobs(self.job("backend"), self.job("frontend"), attempt=1)
        self.jobs(self.job("frontend"))
        self.assert_blocks(self.deploy())

    def test_setup_blocks_before_first_gcloud_call(self):
        self.runs(self.run_data(conclusion="failure"))
        (self.root / "legacy_checks.txt").write_text("backend\tcompleted\tfailure\n")
        self.assert_blocks(self.deploy("setup"))

    def test_skip_checks_requires_one(self):
        self.runs()
        (self.root / "legacy_checks.txt").write_text("")
        self.assert_blocks(self.deploy(SKIP_CHECKS="0"))
        self.assert_pass(self.deploy(SKIP_CHECKS="1"))

    def test_build_only_uploads_pinned_commit_even_when_dirty_allowed(self):
        (self.repo / "frontend/public/leak.local").write_text("must not upload")
        (self.repo / "frontend/public/not-committed.txt").write_text("must not upload")
        (self.repo / "frontend/public/committed.txt").write_text("dirty")
        self.assert_blocks(self.deploy("deploy", ALLOW_DIRTY="0"))
        self.assert_pass(self.deploy("deploy", ALLOW_DIRTY="1"))
        info = json.loads((self.root / "build.json").read_text())
        self.assertEqual(info["committed"], "committed")
        for path in ("frontend/public/leak.local", "frontend/public/not-committed.txt", ".env"):
            self.assertNotIn(path, info["files"])
        self.assertFalse(Path(info["source"]).exists())
        builds = [json.loads(line) for line in (self.root / "gcloud.log").read_text().splitlines()]
        build, = [args for args in builds if args[:2] == ["builds", "submit"]]
        self.assertTrue(build[build.index("--tag") + 1].endswith(":" + self.sha))

    def test_removes_snapshot_if_build_fails(self):
        result = self.deploy("deploy", MOCK_BUILD_FAILURE="1")
        self.assertNotEqual(result.returncode, 0)
        info = json.loads((self.root / "build.json").read_text())
        self.assertFalse(Path(info["source"]).exists())
        self.assertNotIn('"run", "deploy"', (self.root / "gcloud.log").read_text())

    def approval(self, **overrides):
        script = self.root / "approval.py"
        script.write_text('''
import json, os, sys
from pathlib import Path
p = Path(os.environ["MOCK_DIR"]) / "approval.log"
previous = p.read_text().splitlines() if p.exists() else []
with p.open("a") as out:
    out.write(json.dumps(sys.argv[1:]) + "\\n")
if str(len(previous) + 1) == os.environ.get("MOCK_APPROVAL_FAIL_AT"):
    sys.exit("approved deployment state changed")
''')
        state = self.root / "approval.json"
        state.write_text("{}")
        return {"DEPLOY_CHECK_SCRIPT": str(script), "DEPLOY_CHECK_STATE": str(state),
                "DEPLOY_CHECK_ENV": "prod", **overrides}

    def cloud_calls(self):
        log = self.root / "gcloud.log"
        return [json.loads(line) for line in log.read_text().splitlines()] if log.exists() else []

    def test_setup_requires_bound_approval_before_cloud_mutations(self):
        self.assert_blocks(self.deploy("setup"))

    def test_incomplete_approval_configuration_fails_closed(self):
        args = self.approval()
        for key in ("DEPLOY_CHECK_SCRIPT", "DEPLOY_CHECK_STATE"):
            with self.subTest(missing=key):
                self.assert_blocks(self.deploy("deploy", **(args | {key: ""})))

    def test_approval_change_blocks_before_build(self):
        self.assert_blocks(self.deploy("deploy", **self.approval(MOCK_APPROVAL_FAIL_AT="1")))

    def test_approval_change_during_build_blocks_cloud_run_update(self):
        result = self.deploy("deploy", **self.approval(MOCK_APPROVAL_FAIL_AT="2"))
        self.assertNotEqual(result.returncode, 0, result.stdout + result.stderr)
        calls = self.cloud_calls()
        self.assertTrue(any(c[:2] == ["builds", "submit"] for c in calls))
        self.assertFalse(any(c[:2] == ["run", "deploy"] for c in calls))
        info = json.loads((self.root / "build.json").read_text())
        self.assertFalse(Path(info["source"]).exists())

    def test_setup_refuses_existing_database_user_without_rotating_credentials(self):
        result = self.deploy("setup", **self.approval())
        self.assertNotEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual([c[:3] for c in self.cloud_calls()], [["sql", "users", "list"]])

    def test_setup_user_creation_race_never_rotates_or_publishes_credentials(self):
        result = self.deploy("setup", **self.approval(MOCK_DB_USER="", MOCK_USER_RACE="1"))
        self.assertNotEqual(result.returncode, 0, result.stdout + result.stderr)
        calls = self.cloud_calls()
        self.assertTrue(any(c[:3] == ["sql", "users", "create"] for c in calls))
        self.assertFalse(any(c[:3] == ["sql", "users", "set-password"] for c in calls))
        self.assertFalse(any(c[:2] == ["secrets", "versions"] for c in calls))
        self.assertFalse(any(c[:2] == ["run", "deploy"] for c in calls))

    def test_setup_propagates_environment_and_open_login_to_both_guards(self):
        args = self.approval(MOCK_DB_USER="", DEPLOY_OPEN_LOGIN="1")
        self.assert_pass(self.deploy("setup", **args))
        checks = [json.loads(line) for line in (self.root / "approval.log").read_text().splitlines()]
        self.assertEqual(len(checks), 2)
        for check in checks:
            self.assertEqual(check[:3], ["before", "--env", "prod"])
            self.assertIn("--setup", check)
            self.assertIn("--open-login", check)
            self.assertEqual(check[check.index("--expect-state") + 1], args["DEPLOY_CHECK_STATE"])
        self.assertFalse(any(c[:3] == ["sql", "users", "set-password"] for c in self.cloud_calls()))

    def test_setup_claims_service_target_across_different_instances(self):
        args = self.approval(MOCK_DB_USER="", MOCK_CLAIM_ACCOUNT="1")
        self.assert_pass(self.deploy("setup", INSTANCE="first-db", **args))
        (self.root / "gcloud.log").unlink()
        result = self.deploy("setup", INSTANCE="second-db", **args)
        self.assertNotEqual(result.returncode, 0, result.stdout + result.stderr)
        calls = self.cloud_calls()
        self.assertTrue(any(c[:3] == ["iam", "service-accounts", "create"] for c in calls))
        self.assertFalse(any(c[:3] == ["sql", "users", "create"] for c in calls))
        self.assertFalse(any(c[:2] == ["secrets", "versions"] for c in calls))

    def test_setup_does_not_reuse_an_existing_service_account(self):
        result = self.deploy("setup", **self.approval(MOCK_DB_USER="", MOCK_SERVICE_ACCOUNT_EXISTS="1"))
        self.assertNotEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertFalse(any(c[:2] == ["projects", "add-iam-policy-binding"] for c in self.cloud_calls()))

    def test_setup_never_adds_a_version_to_an_orphaned_connection_secret(self):
        result = self.deploy("setup", **self.approval(
            MOCK_DB_USER="", MOCK_EXISTING_SECRET="tukddak-personal-agent-database-url"))
        self.assertNotEqual(result.returncode, 0, result.stdout + result.stderr)
        calls = self.cloud_calls()
        self.assertTrue(any(c[:2] == ["secrets", "create"] for c in calls))
        self.assertFalse(any(c[:2] == ["secrets", "versions"] for c in calls))
        self.assertFalse(any(c[:2] == ["run", "deploy"] for c in calls))

    def test_setup_refuses_orphaned_session_token_and_seal_secrets(self):
        for suffix in ("session-secret", "token-key", "login-seal-key"):
            with self.subTest(secret=suffix):
                existing = f"tukddak-personal-agent-{suffix}"
                log = self.root / "gcloud.log"
                if log.exists():
                    log.unlink()
                result = self.deploy("setup", **self.approval(MOCK_DB_USER="", MOCK_EXISTING_SECRET=existing))
                self.assertNotEqual(result.returncode, 0, result.stdout + result.stderr)
                calls = self.cloud_calls()
                self.assertTrue(any(c[:3] == ["secrets", "create", existing] for c in calls))
                self.assertFalse(any(c[:3] == ["secrets", "versions", "add"] and existing in c for c in calls))
                self.assertFalse(any(c[:2] == ["run", "deploy"] for c in calls))
