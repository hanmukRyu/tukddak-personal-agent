"""Offline tests for evaluator orchestration (no PostgreSQL or model calls)."""

import argparse
import json
import os
import subprocess
import sys
from contextlib import ExitStack, nullcontext
from pathlib import Path
from types import SimpleNamespace

import pytest

from evals import regress


def _scene(id):
    return regress.Scene(id, id, "test", [], [])


def _args(**kw):
    return argparse.Namespace(**({"runs": 1, "jobs": 2, "label": "same", "only": None, "model": None, "shard": None} | kw))


def test_import_does_not_reconfigure_app():
    env = {**os.environ, "DATABASE_URL": "sentinel", "BROWSER_MODE": "sentinel", "FAKE_WEB": "sentinel"}
    subprocess.run(
        [sys.executable, "-c", "import os; before = dict(os.environ); import evals.regress; assert dict(os.environ) == before"],
        cwd=regress.ROOT, env=env, check=True,
    )


def test_database_names_unique_and_identifier_safe():
    prefix = 'odd prefix";' + "한" * 100 + "a" * 100
    a = regress._db_names(prefix)
    b = regress._db_names(prefix)
    assert len(set((*a, *b))) == 4
    for name in (*a, *b):
        assert name.isascii() and name.replace("_", "").isalnum() and len(name) <= 63


def test_db_setup_collision_never_drops_unowned_db(monkeypatch):
    operations = []

    def database(verb, name):
        operations.append((verb, name))
        if verb == "create" and name == "owned_dbos":
            raise RuntimeError("database already exists")

    monkeypatch.setattr(regress, "_database", database)
    with pytest.raises(RuntimeError, match="already exists"), regress._databases(("owned", "owned_dbos")):
        pytest.fail("setup failed")
    assert operations == [("create", "owned"), ("create", "owned_dbos"), ("drop", "owned")]


@pytest.mark.parametrize("flag", ["--runs", "--jobs"])
@pytest.mark.parametrize("value", ["0", "-1"])
def test_nonpositive_cli_counts_rejected_before_setup(monkeypatch, flag, value):
    monkeypatch.setattr(sys, "argv", ["regress", flag, value])
    monkeypatch.setattr(regress, "pick", lambda *a: pytest.fail("inputs must be validated before scene selection"))
    with pytest.raises(SystemExit) as exc:
        regress.main()
    assert exc.value.code == 2


@pytest.mark.parametrize("failure", ["crashed", "missing", "duplicate", "wrong-worker", "wrong-model", "stale"])
def test_worker_status_and_exact_current_plan_required(tmp_path, monkeypatch, failure):
    scenes = [_scene("alpha"), _scene("beta")]
    for i, scene in enumerate(scenes, start=1):
        (tmp_path / f"shard-{i}-of-2.json").write_text(json.dumps({
            "model": "old", "results": [{"scene": scene.id, "run": 0}],
        }))

    def launch(cmd, *, cwd, stdout, stderr, **kw):
        shard = cmd[cmd.index("--shard") + 1]
        i = int(shard.split("/")[0]) - 1
        stage = Path(stdout.name).parent
        result = {"scene": scenes[i].id, "run": 0, "passed": True}
        results = [result]
        model = "test"
        if i == 1:
            if failure == "wrong-worker":
                result["scene"] = "alpha"
            elif failure == "wrong-model":
                model = "different"
            elif failure == "duplicate":
                results = [result, result]
            elif failure == "missing":
                results = []
        if not (i == 1 and failure == "stale"):
            (stage / f"shard-{i + 1}-of-2.json").write_text(json.dumps({
                "invocation": stage.name if failure != "stale" else "previous",
                "model": model, "results": results,
            }))
        return SimpleNamespace(wait=lambda: -9 if failure == "crashed" and i == 1 else 0)

    monkeypatch.setattr(regress, "_databases", nullcontext)
    monkeypatch.setattr(regress.subprocess, "Popen", launch)
    # The label directory may contain valid-looking results from another run.
    with pytest.raises(RuntimeError):
        regress.run_jobs(_args(), scenes, tmp_path)


def test_fixture_guard_allows_only_current_fixture_urls():
    web = regress.Web({"pages": {"https://fixture.test/page": {}}, "search": [
        {"when": "query", "results": [{"title": "fixture", "url": "https://search.test/result"}]},
    ]})
    web.assert_fixture_url("https://fixture.test/page/")
    web.assert_fixture_url("https://search.test/result")
    for url in ("https://fixture.test/elsewhere", "http://127.0.0.1/file.pdf", "https://outside.test/"):
        with pytest.raises(ValueError):
            web.assert_fixture_url(url)


def test_isolated_web_boundaries_are_restored():
    from app import browser, export, materials, preview, starter, steward, tools, websession, workflows

    original = (browser.assert_public_url, tools.assert_public_url, materials._download, websession.open_session,
                export._run, preview.fetch, workflows.start_previews, browser._browser)
    web = regress.Web({"pages": {"https://fixture.test/page": {"text": "fake body"}}})
    with ExitStack() as stack:
        regress._isolate_web(stack)
        browser.set_browser(web)
        for guard in (browser.assert_public_url, tools.assert_public_url):
            guard("https://fixture.test/page")
            with pytest.raises(ValueError):
                guard("http://127.0.0.1/private")
        assert browser.get_browser().fetch("https://fixture.test/page").text == "fake body"
        for url in ("https://fixture.test/file.pdf", "https://outside.test/file.pdf", "http://127.0.0.1/file.pdf"):
            with pytest.raises(materials.Rejected):
                materials._download(url)
        with pytest.raises(websession.Busy):
            websession.open_session(None)
        with pytest.raises(export.ExportError):
            export._run("https://outside.test", "sheet", "token", "pdf", lambda _: None)
        assert preview.fetch("https://outside.test") is None
        assert workflows.start_previews(1, "https://outside.test") is None
        assert not starter.ENABLED and not steward.ENABLED
    assert original == (browser.assert_public_url, tools.assert_public_url, materials._download, websession.open_session,
                        export._run, preview.fetch, workflows.start_previews, browser._browser)


def test_worker_count_is_capped_and_same_label_uses_fresh_staging(tmp_path, monkeypatch):
    launches = []

    def launch(cmd, *, stdout, **kw):
        assert cmd[cmd.index("--shard") + 1] == "1/1"
        stage = Path(stdout.name).parent
        launches.append(stage)
        (stage / "shard-1-of-1.json").write_text(json.dumps({
            "invocation": stage.name,
            "model": "test",
            "results": [{"scene": "alpha", "run": 0, "passed": False}],
        }))
        return SimpleNamespace(wait=lambda: 0)

    monkeypatch.setattr(regress, "_databases", nullcontext)
    monkeypatch.setattr(regress.subprocess, "Popen", launch)
    for _ in range(2):
        results, model = regress.run_jobs(_args(jobs=99), [_scene("alpha")], tmp_path)
        assert model == "test"
        assert results == [{"scene": "alpha", "run": 0, "passed": False}]
    assert len(set(launches)) == 2


@pytest.mark.parametrize("interrupt", ["spawn", "wait"])
def test_workers_are_reaped_before_owned_database_cleanup(tmp_path, monkeypatch, interrupt):
    operations = []

    def database(verb, name):
        operations.append(verb)

    def wait(timeout=None):
        if timeout is None:
            raise KeyboardInterrupt
        assert operations.count("terminate") > operations.count("reap")
        operations.append("reap")
        return 2

    def launch(*a, **kw):
        if interrupt == "spawn" and operations.count("create") > 2:
            raise OSError("failed to spawn")
        return SimpleNamespace(wait=wait, poll=lambda: None, terminate=lambda: operations.append("terminate"))

    monkeypatch.setattr(regress, "_database", database)
    monkeypatch.setattr(regress.subprocess, "Popen", launch)
    with pytest.raises(OSError if interrupt == "spawn" else KeyboardInterrupt):
        regress.run_jobs(_args(), [_scene("alpha"), _scene("beta")], tmp_path)
    count = 1 if interrupt == "spawn" else 2
    assert operations == ["create"] * 4 + ["terminate"] * count + ["reap"] * count + ["drop"] * 4


def test_worker_forces_local_service_settings(monkeypatch):
    monkeypatch.setattr(regress.os, "environ", {
        "TUKDDAK_AGENT_URL": "https://external.example/api/v1",
        "DATABASE_URL": "postgresql://external",
        "FAKE_WEB": "outside.json",
        "NO_PROXY": "example.com",
    })
    regress._configure_worker(("app_eval", "app_eval_dbos"), 1234)
    assert os.environ["DATABASE_URL"].endswith("/app_eval")
    assert os.environ["DBOS_SYSTEM_DATABASE_URL"].endswith("/app_eval_dbos")
    assert os.environ["SUPABASE_URL"] == "http://127.0.0.1:1234"
    assert os.environ["TUKDDAK_AGENT_URL"] == "http://127.0.0.1:1234/api/v1"
    assert os.environ["NO_PROXY"] == "example.com,127.0.0.1"
    assert "FAKE_WEB" not in os.environ


@pytest.mark.parametrize(("failure", "code"), [(None, 0), ("verdict", 1), ("setup", 2), ("write", 2), ("drop", 2)])
def test_cli_exit_status_and_database_cleanup(tmp_path, monkeypatch, failure, code):
    operations = []

    def database(verb, name):
        operations.append(verb)
        if verb == "drop" and failure == "drop":
            raise OSError("drop failed")

    def run_here(args, scenes, stage, names):
        if failure == "setup":
            raise RuntimeError("setup failed")
        return [{"scene": "alpha", "run": 0, "passed": failure != "verdict"}], "test"

    def write(_folder, _label, _subject, results, _scenes, _runs):
        assert operations == ["create", "create", "drop", "drop"]
        if failure == "write":
            raise OSError("write failed")
        return {"scene_count": 1, "all_pass": int(results[0]["passed"]), "trials": 1,
                "trials_passed": int(results[0]["passed"]), "model": {"calls": 0}, "scenes": []}

    monkeypatch.setattr(sys, "argv", ["regress", "--runs", "1"])
    monkeypatch.setattr(regress, "ROOT", tmp_path)
    monkeypatch.setattr(regress, "pick", lambda _: [_scene("alpha")])
    monkeypatch.setattr(regress, "_load_env", lambda: None)
    monkeypatch.setattr(regress, "_database", database)
    monkeypatch.setattr(regress, "run_here", run_here)
    monkeypatch.setattr(regress, "write", write)
    assert regress.main() == code
    assert operations == ["create", "create", "drop", "drop"]


def test_hidden_worker_rejects_ordinary_database_names(tmp_path, monkeypatch):
    monkeypatch.setattr(sys, "argv", [
        "regress", "--shard", "1/1", "--worker-stage", str(tmp_path), "--worker-db", "agent", "agent_dbos_sys",
    ])
    monkeypatch.setattr(regress, "pick", lambda *a: pytest.fail("reject unsafe names before setup"))
    with pytest.raises(SystemExit) as exc:
        regress.main()
    assert exc.value.code == 2


@pytest.mark.parametrize(("reply", "asked"), [
    ("고2 모의고사인가요?", True),
    ("어느 학년 모의고사인지와 함께 30~36번 원문을 어디에서 볼 수 있는지 알려 주세요.", True),
    ("**학년을 알려 주시고** 원문 PDF도 올려 주세요.", True),
    ("학년을 알려 주시면 확인할게요.", True),
    ("어느 학년인지 말씀해 주세요.", True),
    ("어느 학년인지 알 수 없어요.\n문제지 파일을 올려 주세요.", False),
    ("학년을 확인하지 못했어요. 문항 사진을 올려 주세요.", False),
    ("학년이 적힌 파일을 올려 주세요.", False),
    ("고2 모의고사로 진행할게요.", False),
    ("학년을 이미 확인했으니 다른 문제 번호를 알려 주세요.", False),
    ("PDF 파일이나 사진을 올려 주세요.", False),
])
def test_asks_detects_only_explicit_grade_clarifications(reply, asked):
    assert regress._asks(reply) is asked
