"""Regression tests for the deployment checker; all external reads use fixtures."""

import contextlib
import copy
import importlib.util
import io
import os
import subprocess
import sys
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


def revision(name, sha=CANDIDATE, *, ready=True, config=None, digest_image=False):
    image = f"example.invalid/image:{sha}"
    config = config or {"env": {}, "secrets": {}}
    refs = []
    for key, value in config["secrets"].items():
        secret, version = value.rsplit(":", 1)
        refs.append({"name": key, "valueFrom": {"secretKeyRef": {"name": secret, "key": version}}})
    return {
        "metadata": {
            "name": name,
            "creationTimestamp": "2025-01-01T00:00:00Z",
            "annotations": {"client.knative.dev/user-image": image},
        },
        "spec": {"containers": [{
            "image": "example.invalid/image@sha256:1234" if digest_image else image,
            "env": [{"name": k, "value": v} for k, v in config["env"].items()] + refs,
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


def add_secret_mount(rev):
    rev["spec"]["volumes"] = [{
        "name": "service-cert", "secret": {"secretName": "tls-fixture", "items": [{"key": "latest", "path": "cert.pem"}]},
    }]
    rev["spec"]["containers"][0]["volumeMounts"] = [{"name": "service-cert", "mountPath": "/etc/certs"}]


class DeployCheckTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.state = Path(tmp.name) / "review.json"
        root = self.state.with_name("candidate")
        (root / "ops").mkdir(parents=True)
        (root / check.MANIFEST_PATH).write_bytes(check.MANIFEST.read_bytes())
        (root / "ops/deploy-gcloud.sh").write_text(
            'check_approved_state() {\n  true\n}\n'
            'prepare() {\n  check_approved_state\n}\n'
            'deploy() {\n  check_approved_state\n  python3 ops/deploy_config.py env\n}\n'
        )
        self.cfg = dict(
            root=str(root), prod_mark="production", default_service="stage",
            default_project="stage-project", default_region="stage-region",
            default_instance="stage-db", project="test-project", region="test-region",
            service="stage", instance="stage-db",
        )
        self.env = {k: "offline-fixture" for k in check.FROM_ENV_FILE}
        self.env["SUPABASE_URL"] = "https://staging.example.invalid"
        self.old = revision(OLD_REV, config=self.config())
        self.new = revision(NEW_REV, config=self.config())
        self.revlist = [self.old]
        self.describe = {"stage": (service(self.old), "")}
        self.images = {OLD_REV: self.old, NEW_REV: self.new}
        self.main = CANDIDATE
        self.builds = []
        self.errors = {}
        self.git_calls = []
        self.cloud_calls = []
        self.read_paths = []
        self.args = SimpleNamespace(
            sha=CANDIDATE, env="staging", open_login=False, setup=False,
            record_state=None, expect_state=None,
        )
        for target, replacement in {
            "read_env": self.read_env,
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

    def config(self, service="stage", deploy_env="staging"):
        return check.CONFIG["build_config"](
            self.env, service, f"https://{service}-123.test-region.run.app", deploy_env, "",
        )

    def read_env(self, path):
        self.read_paths.append(Path(path))
        return self.env.copy()

    def run_command(self, *args, check=True):
        if args[:2] == ("git", "fetch") and "fetch" in self.errors:
            if check:
                raise RuntimeError("mock git fetch failure")
            return SimpleNamespace(returncode=1)
        # No Git and no gcloud from tests.
        return SimpleNamespace(returncode=0)

    def gcloud(self, project, *args):
        self.cloud_calls.append((project, *args))
        if args[:2] == ("projects", "describe"):
            return {"projectNumber": "123"}, ""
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
        self.images["prod-rev"] = revision("prod-rev", config=self.config("prod", "prod"))
        self.describe["prod"] = (service(self.images["prod-rev"]), "")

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

    def test_manifest_diff_includes_plain_constants_and_secret_refs(self):
        current = self.old["spec"]["containers"][0]["env"]
        next(e for e in current if e["name"] == "REQUIRE_LOGIN")["value"] = "hidden-config"
        next(e for e in current if e["name"] == "GEMINI_API_KEY")["valueFrom"]["secretKeyRef"]["key"] = "42"
        current += [
            {"name": "LEGACY_SECRET", "valueFrom": {"secretKeyRef": {"name": "hidden-legacy", "key": "latest"}}},
        ]
        out = self.call()
        for name in ("REQUIRE_LOGIN", "GEMINI_API_KEY", "LEGACY_SECRET"):
            self.assertIn(name, out)
        self.assertNotIn("hidden-", out)

    def test_prod_promotion_reads_default_stage_coordinates(self):
        self.configure_prod()
        os.environ["LOGIN_ALLOWED_EMAILS"] = "teacher@example.invalid"
        self.call()
        self.assertIn(
            ("stage-project", "run", "services", "describe", "stage", "--region=stage-region"),
            self.cloud_calls,
        )

    def test_revalidation_binds_bypasses_and_pinned_head_and_reads_snapshot(self):
        os.environ["SKIP_CHECKS"] = "1"
        self.args.record_state = str(self.state)
        out = self.call()
        self.assertIn("SKIP_CHECKS", out)
        self.args.record_state = None
        self.args.expect_state = str(self.state)
        frozen = self.state.with_name("frozen.env")
        os.environ["DEPLOY_ENV_FILE"] = str(frozen)
        self.call()
        self.assertFalse(check.FAILED)
        self.assertIn(frozen, self.read_paths)
        os.environ["ALLOW_DIRTY"] = "1"
        self.call()
        self.assertTrue(check.FAILED)
        del os.environ["ALLOW_DIRTY"]
        os.environ["DEPLOY_CANDIDATE_SHA"] = PREVIOUS
        self.call()
        self.assertTrue(check.FAILED)

    def test_guard_rejects_candidate_manifest_not_used_by_checker(self):
        (Path(self.cfg["root"]) / check.MANIFEST_PATH).write_text("# changed candidate module\n")
        self.args.record_state = str(self.state)
        with self.assertRaisesRegex(RuntimeError, "배포 설정 모듈"):
            self.call()
        self.assertFalse(self.state.exists())

    def test_shared_manifest_serializes_env_and_optional_test_secret(self):
        env_file = self.state.with_name("fixture.env")
        env_file.write_text("TOSS_CLIENT_KEY=old\nTOSS_CLIENT_KEY=test_fixture\nTOSS_SECRET_KEY=do-not-emit\n")
        cli = (sys.executable, str(ROOT / "ops/deploy_config.py"))
        args = ("--", str(env_file), "stage", "https://example.invalid", "staging", "first@example.invalid,second@example.invalid")
        actual = subprocess.check_output([*cli, "env", *args], text=True).strip()
        self.assertTrue(actual.startswith("^|^"))
        self.assertIn("|TOSS_CLIENT_KEY=test_fixture|", actual)
        self.assertIn("LOGIN_ALLOWED_EMAILS=first@example.invalid,second@example.invalid", actual)
        bindings = subprocess.check_output([*cli, "secrets", *args], text=True).strip()
        self.assertIn("TOSS_SECRET_KEY=stage-toss-secret-key:latest", bindings)
        self.assertNotIn("do-not-emit", bindings)
        env_file.write_text("TOSS_CLIENT_KEY=live_fixture\n")
        bindings = subprocess.check_output([*cli, "secrets", *args], text=True).strip()
        self.assertNotIn("TOSS_SECRET_KEY", bindings)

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

    def test_after_rejects_wrong_secret_version_or_extra_plain_setting(self):
        self.record()
        self.describe["stage"] = (service(self.new), "")
        self.revlist.insert(0, self.new)
        current = self.new["spec"]["containers"][0]["env"]
        next(e for e in current if e["name"] == "OPENAI_API_KEY")["valueFrom"]["secretKeyRef"]["key"] = "12"
        current.append({"name": "LEGACY_SETTING", "value": "do-not-print"})
        out = self.call("after")
        self.assertTrue(check.FAILED, out)
        self.assertIn("OPENAI_API_KEY", out)
        self.assertIn("LEGACY_SETTING", out)
        self.assertNotIn("do-not-print", out)

    def test_secret_volume_fails_before_recording_and_after_deploy(self):
        self.record()
        add_secret_mount(self.new)
        self.describe["stage"] = (service(self.new), "")
        self.revlist.insert(0, self.new)
        out = self.call("after")
        self.assertTrue(check.FAILED, out)
        self.assertIn("볼륨", out)
        self.args.expect_state = None
        self.args.record_state = str(self.state.with_name("unsafe.json"))
        for svc in (service(self.old, created=self.new), service(self.new, created=self.old)):
            with self.subTest(serving=svc["status"]["latestReadyRevisionName"]):
                self.describe["stage"] = (svc, "")
                out = self.call()
                self.assertTrue(check.FAILED, out)
                self.assertIn("볼륨", out)
                self.assertFalse(Path(self.args.record_state).exists())

    def test_multiple_containers_are_not_projected_as_one(self):
        self.record()
        self.new["spec"]["containers"].append({"name": "sidecar", "image": "example.invalid/sidecar"})
        self.describe["stage"] = (service(self.new), "")
        self.revlist.insert(0, self.new)
        for command in ("before", "after"):
            with self.subTest(command=command):
                out = self.call(command)
                self.assertTrue(check.FAILED, out)
                self.assertIn("컨테이너", out)

    def test_secret_aliases_are_rejected_in_template_or_serving_revision(self):
        self.record()
        self.revlist.insert(0, self.new)
        alias_key = "run.googleapis.com/secrets"
        for where in ("template", "revision"):
            for project in ("123", "456"):
                with self.subTest(where=where, project=project):
                    svc = service(self.new)
                    self.describe["stage"] = (svc, "")
                    if where == "template":
                        svc["spec"]["template"]["metadata"] = {"annotations": {}}
                        annotations = svc["spec"]["template"]["metadata"]["annotations"]
                    else:
                        annotations = self.new["metadata"]["annotations"]
                    target = "hidden-foreign" if project == "456" else "tukddak-staging-openai-key"
                    annotations[alias_key] = f"tukddak-staging-openai-key:projects/{project}/secrets/{target}"
                    for command in ("before", "after"):
                        out = self.call(command)
                        self.assertTrue(check.FAILED, out)
                        self.assertIn("비밀값 별칭", out)
                        self.assertNotIn("hidden-foreign", out)
                    del annotations[alias_key]

    def test_malformed_secret_alias_fails_closed(self):
        self.old["metadata"]["annotations"]["run.googleapis.com/secrets"] = "tukddak-staging-openai-key:malformed"
        out = self.call()
        self.assertTrue(check.FAILED, out)
        self.assertIn("비밀값 별칭", out)

    def test_nondefault_stage_projects_and_regions_get_warning(self):
        self.cfg.update(project="stage-project", region="stage-region")
        self.assertNotIn("대상이 기본 stage 것이 아니에요", self.call())
        for key, override_key, value in (("project", "PROJECT_ID", "other-project"), ("region", "REGION", "other-region")):
            with self.subTest(key=key):
                default = self.cfg[key]
                self.cfg[key] = value
                out = self.call()
                self.assertIn("대상이 기본 stage 것이 아니에요", out)
                self.assertIn(override_key, out)
                self.cfg[key] = default


if __name__ == "__main__":
    unittest.main()
