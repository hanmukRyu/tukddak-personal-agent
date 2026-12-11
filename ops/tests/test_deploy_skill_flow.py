"""Run the actual staging approval CLI and deploy shell against an offline Cloud Run fixture."""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
CHECKER = ROOT / ".claude/skills/deploy-staging/deploy_check.py"
TARGET = {"PROJECT_ID": "offline-project", "REGION": "asia-northeast3",
          "SERVICE": "offline-agent", "INSTANCE": "offline-db"}
STAGE_ENV = {
    "LLM_MODEL": "fixture-model",
    "LLM_SMALL_MODEL": "fixture-small-model",
    "SUPABASE_URL": "https://stage.invalid",
    "SUPABASE_PUBLISHABLE_KEY": "fixture-public-key",
    "TOSS_CLIENT_KEY": "test_new_fixture=value",
}
LOGIN_EMAILS = "first@example.invalid,second@example.invalid"
SERVICE_URL = "https://offline-agent.invalid"
PUBLIC_URL = "https://offline-agent-123.asia-northeast3.run.app"
EXPECTED_ENV = STAGE_ENV | {"REQUIRE_LOGIN": "1", "PUBLIC_BASE_URL": PUBLIC_URL,
                            "BROWSER_MODE": "playwright", "LOGIN_ALLOWED_EMAILS": LOGIN_EMAILS}
EXPECTED_SECRETS = {
    "DATABASE_URL": "offline-agent-database-url:latest",
    "DBOS_SYSTEM_DATABASE_URL": "offline-agent-dbos-url:latest",
    "OPENAI_API_KEY": "tukddak-staging-openai-key:latest",
    "GEMINI_API_KEY": "exam-agent-gemini-key:latest",
    "SESSION_SECRET": "offline-agent-session-secret:latest",
    "TOKEN_ENCRYPTION_KEY": "offline-agent-token-key:latest",
    "LOGIN_SEAL_PRIVATE_KEY": "offline-agent-login-seal-key:latest",
    "TOSS_SECRET_KEY": "offline-agent-toss-secret-key:latest",
}

FAKE_GCLOUD = r'''
import json, os, sys
from pathlib import Path

root = Path(os.environ["FIXTURE_DIR"])
service = os.environ["SERVICE"]
project = os.environ["PROJECT_ID"]
region = f"--region={os.environ['REGION']}"
project_flag, *args = sys.argv[1:]
assert project_flag == f"--project={project}", sys.argv
quiet = args[0] == "--quiet"
if quiet:
    args.pop(0)
else:
    assert args.pop() == "--format=json", sys.argv
with (root / "gcloud.jsonl").open("a") as log:
    log.write(json.dumps(args) + "\n")

state = root / "cloud.json"
cloud = json.loads(state.read_text())
status = cloud["service"]["status"]
result = None
if not quiet and args == ["run", "services", "describe", service, region]:
    result = cloud["service"]
    if (root / "built").exists():
        # The API may reorder equivalent status and alter incidental timestamps.
        status["conditions"].reverse()
        status["conditions"][0]["lastTransitionTime"] = "2021-01-01T00:00:00Z"
        status["traffic"].reverse()
elif not quiet and args == ["run", "revisions", "list", f"--service={service}", region, "--limit=5"]:
    result = list(cloud["revisions"].values())
elif not quiet and args[:3] == ["run", "revisions", "describe"] and args[4:] == [region]:
    result = cloud["revisions"][args[3]]
elif not quiet and (args == ["builds", "list", "--ongoing"] or args[:2] == ["logging", "read"]):
    result = []
elif not quiet and args == ["projects", "describe", project]:
    result = {"projectNumber": "123"}
elif quiet and args[:2] == ["secrets", "describe"]:
    assert args[2] in [f"{service}-{s}" for s in ("token-key", "login-seal-key", "toss-secret-key")]
elif quiet and args == ["projects", "describe", project, "--format=value(projectNumber)"]:
    if os.environ.get("CHANGE_ENV_AFTER_GUARD"):
        env_file = root / "candidate/.env"
        env_file.write_text(env_file.read_text().replace("LLM_MODEL=fixture-model\n", "LLM_MODEL=unapproved-model\n"))
    print("123")
elif quiet and args[:2] == ["builds", "submit"]:
    _, _, tag, image, timeout, source = args
    assert tag == "--tag" and timeout == "--timeout=1800", sys.argv
    assert (Path(source) / "Dockerfile").is_file() and not (Path(source) / ".env").exists()
    (root / "built").write_text(image)
    if os.environ.get("DRIFT_DURING_BUILD"):
        # Same image SHA and same latest-ready name; only the serving target changes.
        status["traffic"][0] = {"revisionName": "competing-revision", "percent": 100}
        state.write_text(json.dumps(cloud))
elif quiet and args[:3] == ["run", "deploy", service]:
    flags = dict(arg.split("=", 1) for arg in args[3:] if "=" in arg)
    assert region in args and flags["--image"] == (root / "built").read_text(), sys.argv
    assert flags["--add-cloudsql-instances"] == f"{project}:{os.environ['REGION']}:{os.environ['INSTANCE']}"
    secrets = dict(entry.split("=", 1) for entry in flags["--set-secrets"].split(","))
    assert secrets["TOSS_SECRET_KEY"] == f"{service}-toss-secret-key:latest"
    prefix, sep, serialized = flags["--set-env-vars"].split("^", 2)
    assert not prefix and sep == "|", sys.argv
    env = dict(entry.split("=", 1) for entry in serialized.split(sep))
    (root / "published.json").write_text(json.dumps({"env": env, "secrets": secrets}))
    entries = [
        {"name": name, "value": value} for name, value in env.items()
    ] + [
        {"name": name, "valueFrom": {"secretKeyRef": {"name": secret, "key": version}}}
        for name, ref in secrets.items() for secret, version in [ref.rsplit(":", 1)]
    ]
    spec = {"containers": [{"image": "offline-image@sha256:" + "f" * 64, "env": entries}]}
    revision = "deployed-revision"
    cloud["revisions"][revision] = {
        "metadata": {"name": revision, "creationTimestamp": "2022-01-01T00:00:00Z",
                     "annotations": {"client.knative.dev/user-image": flags["--image"]}},
        "spec": spec, "status": {"conditions": [{"type": "Ready", "status": "True"}]},
    }
    cloud["service"]["spec"]["template"]["spec"] = spec
    status.update(latestCreatedRevisionName=revision, latestReadyRevisionName=revision)
    state.write_text(json.dumps(cloud))
elif quiet and args == ["run", "services", "describe", service, region, "--format=value(status.url)"]:
    print(status["url"])
else:
    sys.exit(f"unexpected gcloud command: {sys.argv[1:]}")
if not quiet:
    print(json.dumps(result))
'''

# The CLI still parses the real auth/config response shape and checks both
# endpoint statuses, without a real HTTP connection (even on localhost).
OFFLINE_HTTP = '''
import io, urllib.request

def urlopen(url, *args, **kwargs):
    bodies = {
        "https://offline-agent.invalid/api/auth/config":
            b'{"supabase_url":"https://stage.invalid","supabase_key":"fixture-public-key","required":true}',
        "https://offline-agent.invalid/": b"<html>fixture</html>",
    }
    response = io.BytesIO(bodies[url])
    response.status = 200
    return response

urllib.request.urlopen = urlopen
'''


class DeploySkillFlowTests(unittest.TestCase):
    def setUp(self):
        fixture = tempfile.TemporaryDirectory()
        self.addCleanup(fixture.cleanup)
        self.root = Path(fixture.name)
        self.repo = self.root / "candidate"
        self.bin = self.root / "bin"
        self.state = self.root / "approval.json"
        self.bin.mkdir()
        (self.repo / "ops").mkdir(parents=True)
        for name in ("deploy-gcloud.sh", "deploy_config.py"):
            shutil.copyfile(ROOT / "ops" / name, self.repo / "ops" / name)
        (self.repo / "Dockerfile").write_text("FROM scratch\n")
        (self.repo / ".gitignore").write_text("/.env\n")
        (self.repo / ".env").write_text("".join(f"{k}={v}\n" for k, v in STAGE_ENV.items()))
        git = shutil.which("git")
        self.assertIsNotNone(git)
        self.stub("git", f'''
import os, sys
args = sys.argv[1:]
if args[:1] == ["fetch"]:
    sys.exit(0 if args == ["fetch", "origin", "--quiet"] else f"unexpected fetch: {{args}}")
os.execv({git!r}, [{git!r}, *args])
''')
        self.stub("gh", 'raise SystemExit("unexpected GitHub call: this fixture explicitly skips CI")')
        self.stub("gcloud", FAKE_GCLOUD)
        (self.root / "sitecustomize.py").write_text(OFFLINE_HTTP)
        self.env = {
            **TARGET,
            "FIXTURE_DIR": str(self.root),
            "HOME": str(self.root),
            "PATH": f"{self.bin}:{os.environ['PATH']}",
            "PYTHONPATH": str(self.root),
            "TMPDIR": str(self.root),
            "GIT_CONFIG_NOSYSTEM": "1",
            "GIT_ALLOW_PROTOCOL": "",
            "SKIP_CHECKS": "1",  # The dedicated deploy/CI tests exercise the exact-SHA gh gate.
            "DEPLOY_ENV": "staging",
            "LOGIN_ALLOWED_EMAILS": LOGIN_EMAILS,
        }
        self.assert_pass(self.run_cmd("git", "init", "-q"))
        self.assert_pass(self.run_cmd("git", "add", "."))
        self.assert_pass(self.run_cmd("git", "-c", "user.name=Test", "-c", "user.email=test@example.invalid",
                                      "commit", "-qm", "candidate"))
        sha = self.run_cmd("git", "rev-parse", "HEAD")
        self.assert_pass(sha)
        self.assert_pass(self.run_cmd("git", "update-ref", "refs/remotes/origin/main", sha.stdout.strip()))
        self.seed_cloud(sha.stdout.strip())

    def stub(self, name, source):
        script = self.bin / name
        script.write_text(f"#!{sys.executable}\n{source}")
        script.chmod(0o755)

    def seed_cloud(self, sha):
        env = [{"name": k, "value": v} for k, v in (EXPECTED_ENV | {"TOSS_CLIENT_KEY": "test_old_fixture"}).items()]
        for name, ref in EXPECTED_SECRETS.items():
            secret, version = ref.rsplit(":", 1)
            env.append({"name": name, "valueFrom": {"secretKeyRef": {"name": secret, "key": version}}})
        spec = {"containers": [{"image": f"offline-image:{sha}", "env": env}]}
        ready = {"type": "Ready", "status": "True"}
        status = {
            "latestCreatedRevisionName": "old-revision",
            "latestReadyRevisionName": "old-revision",
            "traffic": [
                {"latestRevision": True, "percent": 100},
                {"revisionName": "competing-revision", "tag": "preview", "percent": 0},
            ],
            "conditions": [ready, {"type": "ConfigurationsReady", "status": "True"}],
            "url": SERVICE_URL,
        }
        cloud = {
            "service": {"spec": {"template": {"spec": spec}}, "status": status},
            "revisions": {
                name: {"metadata": {"name": name, "creationTimestamp": timestamp},
                       "spec": spec, "status": {"conditions": [ready]}}
                for name, timestamp in (("old-revision", "2021-01-01T00:00:00Z"),
                                        ("competing-revision", "2020-01-01T00:00:00Z"))
            },
        }
        (self.root / "cloud.json").write_text(json.dumps(cloud))

    def run_cmd(self, *command, **env):
        return subprocess.run(command, cwd=self.repo, env=self.env | env,
                              capture_output=True, text=True, timeout=30)

    def assert_pass(self, result):
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def approve(self, **env):
        result = self.run_cmd(sys.executable, CHECKER, "before", "--env", "staging",
                              "--record-state", self.state, **env)
        self.assert_pass(result)
        self.assertIn("TOSS_CLIENT_KEY", result.stdout)
        self.assertTrue(self.state.is_file())

    def deploy(self, **env):
        return self.run_cmd("bash", "ops/deploy-gcloud.sh", "deploy",
                            DEPLOY_CHECK_SCRIPT=str(CHECKER), DEPLOY_CHECK_STATE=str(self.state),
                            DEPLOY_CHECK_ENV="staging", **env)

    def cloud_calls(self):
        return [json.loads(line)[:2] for line in (self.root / "gcloud.jsonl").read_text().splitlines()]

    def test_approved_same_sha_config_change_passes_after_check_on_new_revision(self):
        self.approve()
        self.assert_pass(self.deploy())
        published = json.loads((self.root / "published.json").read_text())
        self.assertEqual(published, {"env": EXPECTED_ENV, "secrets": EXPECTED_SECRETS})
        result = self.run_cmd(sys.executable, CHECKER, "after", "--env", "staging",
                              "--expect-state", self.state)
        self.assert_pass(result)
        self.assertIn("deployed-revision", result.stdout)

    def test_build_time_serving_revision_change_blocks_cloud_run_deploy(self):
        self.approve()
        result = self.deploy(DRIFT_DURING_BUILD="1")
        self.assertNotEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("검토했던 배포 입력이나 서버 상태가 바뀌었어요", result.stdout)
        calls = self.cloud_calls()
        self.assertIn(["builds", "submit"], calls)
        self.assertNotIn(["run", "deploy"], calls)

    def test_ci_bypass_added_after_approval_blocks_before_build(self):
        self.approve(SKIP_CHECKS="0")
        result = self.deploy(SKIP_CHECKS="1")
        self.assertNotEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("검토했던 배포 입력이나 서버 상태가 바뀌었어요", result.stdout)
        self.assertNotIn(["builds", "submit"], self.cloud_calls())

    def test_env_change_after_last_guard_cannot_publish_unapproved_model(self):
        self.approve()
        result = self.deploy(CHANGE_ENV_AFTER_GUARD="1")
        self.assertIn("LLM_MODEL=unapproved-model\n", (self.repo / ".env").read_text())
        if ["run", "deploy"] in self.cloud_calls():
            published = json.loads((self.root / "published.json").read_text())
            self.assertEqual(published["env"]["LLM_MODEL"], STAGE_ENV["LLM_MODEL"])
        else:
            self.assertNotEqual(result.returncode, 0, result.stdout + result.stderr)
