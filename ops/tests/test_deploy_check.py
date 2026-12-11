"""Regression tests for the deployment checker; all external reads use fixtures."""

import contextlib
import copy
import importlib.util
import io
import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
SPEC = importlib.util.spec_from_file_location(
    "deploy_check", ROOT / ".claude/skills/deploy-staging/deploy_check.py"
)
check = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(check)

CANDIDATE = "a" * 40
PREVIOUS = "b" * 40
OLD_REV = "stage-00001"
NEW_REV = "stage-00002"


def revision(name, sha=CANDIDATE, *, ready=True, env=None, digest_image=False):
    image = f"example.invalid/image:{sha}"
    return {
        "metadata": {
            "name": name,
            "creationTimestamp": "2025-01-01T00:00:00Z",
            "annotations": {"client.knative.dev/user-image": image},
        },
        "spec": {"containers": [{
            "image": "example.invalid/image@sha256:1234" if digest_image else image,
            "env": [{"name": k, "value": v} for k, v in (env or {}).items()],
        }]},
        "status": {"conditions": [{"type": "Ready", "status": "True" if ready else "False"}]},
    }


def service(rev, *, created=None, percent=100):
    created = created or rev
    return {
        "spec": {"template": {"spec": created["spec"]}},
        "status": {
            "latestCreatedRevisionName": created["metadata"]["name"],
            "latestReadyRevisionName": rev["metadata"]["name"],
            "conditions": [{"type": "Ready", "status": "True"}],
            "traffic": [{"revisionName": rev["metadata"]["name"], "latestRevision": True, "percent": percent}],
            "url": "https://example.invalid",
        },
    }


class DeployCheckTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.state = Path(tmp.name) / "review.json"
        self.cfg = dict(
            root=str(ROOT), prod_mark="production", default_service="stage",
            default_instance="stage-db", project="test-project", region="test-region",
            service="stage", instance="stage-db",
        )
        self.env = {k: "offline-fixture" for k in check.FROM_ENV_FILE}
        self.env["SUPABASE_URL"] = "https://staging.example.invalid"
        self.old = revision(OLD_REV, env={**self.env, "LOGIN_ALLOWED_EMAILS": ""})
        self.new = revision(NEW_REV, env={**self.env, "LOGIN_ALLOWED_EMAILS": ""})
        self.revlist = [self.old]
        self.describe = {"stage": (service(self.old), "")}
        self.images = {OLD_REV: self.old, NEW_REV: self.new}
        self.main = CANDIDATE
        self.builds = []
        self.errors = {}
        self.git_calls = []
        self.args = SimpleNamespace(
            sha=CANDIDATE, env="staging", open_login=False, setup=False,
            record_state=None, expect_state=None,
        )
        for target, replacement in {
            "read_env": lambda *_: self.env.copy(),
            "git": self.git,
            "run": self.run_command,
            "gcloud_json": self.gcloud,
            "fetch": lambda url: (200, '{"supabase_url":"present","supabase_key":"present"}'),
        }.items():
            mocked = patch.object(check, target, replacement)
            mocked.start()
            self.addCleanup(mocked.stop)
        mocked_env = patch.dict(os.environ, {}, clear=True)
        mocked_env.start()
        self.addCleanup(mocked_env.stop)

    def git(self, *args, **kwargs):
        self.git_calls.append(args)
        if args[:2] == ("rev-parse", "origin/main"):
            return self.main
        return ""

    def run_command(self, *args, check=True):
        if args[:2] == ("git", "fetch") and "fetch" in self.errors:
            if check:
                raise RuntimeError("mock git fetch failure")
            return SimpleNamespace(returncode=1)
        # No Git and no gcloud from tests.
        return SimpleNamespace(returncode=0)

    def gcloud(self, project, *args):
        if args[:3] == ("run", "services", "describe"):
            return self.describe[args[3]]
        if args[:3] == ("run", "revisions", "describe"):
            return self.images[args[3]], ""
        if args[:3] == ("run", "revisions", "list"):
            return (None, self.errors["revisions"]) if "revisions" in self.errors else (self.revlist, "")
        if args[:2] == ("builds", "list"):
            return self.builds, ""
        if args[:2] == ("logging", "read"):
            return ([] if "AuthenticationError" in args[2] or "severity" in args[2] else [{}]), ""
        raise AssertionError(args)

    def call(self, which="before"):
        check.FAILED.clear()
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            getattr(check, which)(self.args, self.cfg)
        return output.getvalue()

    def configure_prod(self):
        self.args.env = "prod"
        self.cfg.update(service="prod", instance="prod-db")
        self.env["SUPABASE_URL"] = "https://production.example.invalid"
        self.describe["prod"] = (service(revision("prod-rev", env=self.env)), "")
        self.images["prod-rev"] = revision("prod-rev", env=self.env)

    def record(self):
        self.args.record_state = str(self.state)
        out = self.call()
        self.assertFalse(check.FAILED, out)
        self.assertTrue(self.state.is_file())
        self.args.record_state = None
        self.args.expect_state = str(self.state)

    def test_prod_allowlist_must_have_an_entry_or_explicit_opt_in(self):
        self.configure_prod()
        for value in ("", " , ", " , ,\t", "teacher@example.invalid"):
            for open_login in (False, True):
                with self.subTest(value=value, open_login=open_login):
                    os.environ["LOGIN_ALLOWED_EMAILS"] = value
                    self.args.open_login = open_login
                    out = self.call()
                    self.assertEqual(
                        bool(check.FAILED), "@" not in value and not open_login, out
                    )
                    self.assertNotIn("teacher@example.invalid", out)

    def test_prod_promotion_uses_serving_revision_image_and_full_traffic(self):
        self.configure_prod()
        os.environ["LOGIN_ALLOWED_EMAILS"] = "teacher@example.invalid"
        self.old = revision(OLD_REV, PREVIOUS, digest_image=True)
        self.images[OLD_REV] = self.old
        self.describe["stage"] = (service(self.old, created=self.new), "")
        out = self.call()
        self.assertNotIn("[OK] stage 에 같은 커밋", out)
        self.assertIn(PREVIOUS[:7], out)
        self.images[OLD_REV] = revision(OLD_REV, digest_image=True)
        self.describe["stage"] = (service(self.old, created=self.new, percent=50), "")
        self.assertNotIn("[OK] stage 에 같은 커밋", self.call())
        self.describe["stage"] = (service(self.old, created=self.new), "")
        self.assertIn("[OK] stage 에 같은 커밋", self.call())
        self.images[OLD_REV]["status"]["conditions"][0]["status"] = "False"
        self.assertNotIn("[OK] stage 에 같은 커밋", self.call())

    def test_env_replacement_reports_removed_names_not_values(self):
        self.old["spec"]["containers"][0]["env"].append({
            "name": "TUKDDAK_WEB_URL", "value": "do-not-print-this-value",
        })
        out = self.call()
        self.assertIn("TUKDDAK_WEB_URL", out)
        self.assertNotIn("do-not-print-this-value", out)
        self.assertNotIn("서버의 설정은 그대로", out)

    def test_replacement_parser_fails_closed_on_runtime_overrides(self):
        script = (ROOT / "ops/deploy-gcloud.sh").read_text()
        names = check.deploy_env_names(script)
        self.assertIn("TOSS_CLIENT_KEY", names)
        self.assertNotIn("LLM_BASE_URL", names)
        with self.assertRaises(RuntimeError):
            check.deploy_env_names(script + '\nenvs="$something"\n')
        with self.assertRaises(RuntimeError):
            check.deploy_env_names(script.replace("LLM_MODEL=$(env_of LLM_MODEL)", "LLM_MODEL=$(env_of LLM_SMALL_MODEL)"))

    def test_revision_list_error_is_not_empty_history(self):
        self.errors["revisions"] = "permission denied"
        for command in ("before", "after"):
            with self.subTest(command=command), self.assertRaisesRegex(RuntimeError, "리비전"):
                self.call(command)

    def test_fetch_failure_never_uses_stale_origin_main(self):
        self.errors["fetch"] = "offline"
        with self.assertRaisesRegex(RuntimeError, "git fetch"):
            self.call()
        self.assertNotIn(("rev-parse", "origin/main"), self.git_calls)

    def test_snapshot_is_private_and_safe_to_revalidate(self):
        os.environ["LOGIN_ALLOWED_EMAILS"] = "teacher@example.invalid"
        self.record()
        self.assertEqual(self.state.stat().st_mode & 0o777, 0o600)
        state = self.state.read_text()
        self.assertNotIn("teacher@example.invalid", state)
        self.assertNotIn("offline-fixture", state)
        self.assertIn(OLD_REV, state)
        current = self.describe["stage"][0]
        current["status"]["conditions"][0]["lastTransitionTime"] = "a different timestamp"
        self.old["metadata"]["creationTimestamp"] = "2025-01-01T00:00:01Z"
        os.environ["DEPLOY_ENV"] = "staging"
        out = self.call()
        self.assertFalse(check.FAILED, out)

    def test_preflight_refuses_state_drift_without_leaking_values(self):
        self.record()
        svc = copy.deepcopy(self.describe["stage"])
        for name, change, reset in (
            ("service traffic", lambda: svc[0]["status"]["traffic"].clear(), lambda: None),
            ("dotenv", lambda: self.env.update(TOSS_CLIENT_KEY="secret-change"), lambda: self.env.update(TOSS_CLIENT_KEY="offline-fixture")),
            ("target", lambda: self.cfg.update(instance="other-db"), lambda: self.cfg.update(instance="stage-db")),
            ("origin/main", lambda: setattr(self, "main", PREVIOUS), lambda: setattr(self, "main", CANDIDATE)),
            ("candidate", lambda: setattr(self.args, "sha", PREVIOUS), lambda: setattr(self.args, "sha", CANDIDATE)),
            ("ongoing build", lambda: self.builds.append({"id": "new-build", "images": ["some/repo/stage:tag"]}), self.builds.clear),
        ):
            with self.subTest(name=name):
                self.describe["stage"] = svc
                change()
                out = self.call()
                self.assertTrue(check.FAILED, out)
                self.assertNotIn("secret-change", out)
                reset()
                svc = (service(self.old), "")

    def test_setup_requires_absence_before_record_and_revalidation(self):
        self.args.setup = True
        self.args.record_state = str(self.state)
        out = self.call()
        self.assertTrue(check.FAILED, out)
        self.assertFalse(self.state.exists())
        self.describe["stage"] = (None, "Cannot find service [stage]")
        self.record()
        self.describe["stage"] = (service(self.old), "")
        out = self.call()
        self.assertTrue(check.FAILED, out)

    def test_after_requires_a_new_revision_even_for_same_sha(self):
        self.record()
        out = self.call("after")
        self.assertTrue(check.FAILED, out)
        self.assertIn("새 리비전", out)
        self.describe["stage"] = (service(self.new), "")
        self.revlist.insert(0, self.new)
        out = self.call("after")
        self.assertFalse(check.FAILED, out)

    def test_after_rejects_wrong_env_on_the_serving_revision(self):
        self.record()
        self.describe["stage"] = (service(self.new), "")
        self.revlist.insert(0, self.new)
        for key in (*check.FROM_ENV_FILE, "LOGIN_ALLOWED_EMAILS"):
            with self.subTest(key=key):
                changed = copy.deepcopy(self.new)
                for env in changed["spec"]["containers"][0]["env"]:
                    if env["name"] == key:
                        env["value"] = "unexpected-value"
                self.images[NEW_REV] = changed
                out = self.call("after")
                self.assertTrue(check.FAILED, out)
                self.assertIn(key, out)
                self.assertNotIn("unexpected-value", out)


if __name__ == "__main__":
    unittest.main()
