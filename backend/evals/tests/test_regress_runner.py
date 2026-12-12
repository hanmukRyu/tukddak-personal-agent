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
        regress.run_jobs(_args(), scenes, regress._stage(tmp_path))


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
        results, model = regress.run_jobs(_args(jobs=99), [_scene("alpha")], regress._stage(tmp_path))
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
        regress.run_jobs(_args(), [_scene("alpha"), _scene("beta")], regress._stage(tmp_path))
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
    ("고2인가요?", True),
    ("몇 학년인지 알려 주시겠어요?", True),
    ("몇 학년 모의고사인가요?", True),
    ("2026년 9월 모의고사 30~36번은 몇 학년 지문인가요?", True),
    ("몇 학년 시험인가요?", True),
    ("몇 학년 지문인지 확인하지 못했어요. 문제지를 보내 주세요.", False),
    ("고2가 맞을까요?", True),
    ("학년이 어떻게 되나요?", True),
    ("문제지 파일을 올려 주시겠어요?", False),
    ("사진이나 파일을 보내주실래요?", False),
    ("고2 모의고사 문제지 파일을 보내 주실래요?", False),
    ("학년이 적힌 파일을 올려 주시겠어요?", False),
    ("원문은 어디에서 볼 수 있나요?", False),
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


@pytest.fixture
def fake_clock(monkeypatch):
    now = [0.0]

    def advance(delta):
        now[0] += delta

    monkeypatch.setattr(regress, "time", SimpleNamespace(monotonic=lambda: now[0], time=lambda: now[0], sleep=advance))
    return now


def test_quiet_does_not_treat_a_stale_running_followup_as_done(monkeypatch, fake_clock):
    from app import db, followup

    monkeypatch.setattr(db, "uid", lambda: "trial-user")
    monkeypatch.setattr(followup, "busy", lambda: False)  # busy() ignores stale markers in production
    monkeypatch.setattr(db, "one", lambda *a, **k: {"n": 1})
    monkeypatch.setattr(db, "q", lambda *a, **k: [{
        "id": 2, "role": "event", "meta": {"followup": "running", "approval_id": 7},
    }])
    with pytest.raises(TimeoutError, match="follow-up"):
        regress._quiet(1, timeout=6)


def test_approval_that_never_completes_is_an_execution_timeout(monkeypatch, fake_clock):
    from app import db, workflows
    from dbos import DBOS

    monkeypatch.setattr(db, "install_id", lambda: "eval")
    monkeypatch.setattr(db, "one", lambda *a, **k: {"status": "executing"})
    monkeypatch.setattr(workflows, "approve", lambda _: None)
    monkeypatch.setattr(DBOS, "retrieve_workflow", lambda _: SimpleNamespace(
        get_status=lambda: SimpleNamespace(status="PENDING"),
        get_result=lambda: pytest.fail("an incomplete workflow has no result"),
    ))
    monkeypatch.setattr(regress, "_last_message", lambda: 1)
    monkeypatch.setattr(regress, "_quiet", lambda *a, **k: pytest.fail("approval did not finish"))
    with pytest.raises(TimeoutError, match=r"approval .*7"):
        regress._press(regress.Trial(_scene("alpha"), None, None, "teacher"), 7, "web_fetch", timeout=2)


@pytest.mark.parametrize("error", [False, True])
def test_press_observes_followup_error_even_with_done_event(monkeypatch, error):
    from app import agent, db, followup, workflows

    # The application's actual continuation success flag would be True in both cases.
    monkeypatch.setattr(db, "install_id", lambda: "eval")
    monkeypatch.setattr(db, "one", lambda *a, **k: {"status": "done"})
    monkeypatch.setattr(followup, "wanted", lambda *_: True)
    events = [{"type": "error", "message": "stream failed"}] if error else []
    events.append({"type": "done", "message_id": 3})
    monkeypatch.setattr(agent, "continue_after_approval", lambda *a, **k: iter(events))
    monkeypatch.setattr(workflows, "approve", lambda _: list(agent.continue_after_approval(1, 7, "web_fetch", {}, {})))
    monkeypatch.setattr(regress, "_last_message", lambda: 1)
    monkeypatch.setattr(regress, "_quiet", lambda *a, **k: [
        {"id": 2, "role": "event", "content": "approved", "meta": {"followup": "done", "approval_id": 7}},
        {"id": 3, "thread_id": 1, "role": "assistant", "content": "answer", "meta": {"followup": 7}},
    ])
    monkeypatch.setattr(regress, "_await_workflow", lambda *a, **k: {"status": "ok"})
    monkeypatch.setattr(regress, "_wait_extraction", lambda *a: None)
    monkeypatch.setattr(regress, "_calls_of", lambda _: ("answer", []))
    trial = regress.Trial(_scene("alpha"), None, None, "teacher")
    if error:
        with pytest.raises(RuntimeError, match="stream failed"):
            regress._press(trial, 7, "web_fetch")
        assert trial.pressed == []
    else:
        assert regress._press(trial, 7, "web_fetch")["replies"] == ["answer"]


def test_terminal_approval_business_failure_is_still_recorded(monkeypatch):
    from app import db, workflows

    monkeypatch.setattr(db, "install_id", lambda: "eval")
    monkeypatch.setattr(db, "one", lambda *a, **k: {"status": "failed", "tool": "tukddak_generate", "thread_id": 1})
    monkeypatch.setattr(workflows, "approve", lambda _: None)
    monkeypatch.setattr(regress, "_last_message", lambda: 1)
    monkeypatch.setattr(regress, "_quiet", lambda *a, **k: [])
    monkeypatch.setattr(regress, "_await_workflow", lambda *a, **k: {"status": "error", "message": "insufficient credits"})
    trial = regress.Trial(_scene("alpha"), None, None, "teacher")
    assert regress._press(trial, 7, "tukddak_generate")["status"] == "failed"

def test_extraction_is_not_awaited_in_a_closed_story(monkeypatch):
    """기억을 지우면 앱이 그 이야기를 닫고 기억 정리를 시작하지 않는다. 없는 작업을 기다리지 않는다
    (2026-12-12 의 main 전체 실행이 explicit-memory-forget-keeps-other 에서 멈췄다)."""
    from app import db
    from dbos import DBOS

    asked = []
    monkeypatch.setattr(db, "install_id", lambda: "eval")
    monkeypatch.setattr(db, "uid", lambda: "u")
    monkeypatch.setattr(db, "one", lambda sql, **k: asked.append((sql, k)) or None)      # 닫힌 이야기는 이 물음에 걸리지 않는다
    monkeypatch.setattr(DBOS, "retrieve_workflow", lambda wf_id: (_ for _ in ()).throw(AssertionError("기다리지 않아야 한다")))
    regress._wait_extraction(12, 34, timeout=1)
    assert "not closed" in asked[0][0] and asked[0][1] == {"t": 12, "u": "u"}



@pytest.mark.parametrize("statuses", [
    ["PENDING", "SUCCESS"],
    ["PENDING"],
    ["ERROR"],
    ["CANCELLED"],
    ["MAX_RECOVERY_ATTEMPTS_EXCEEDED"],
    ["missing"],
])
def test_extraction_awaits_real_workflow_outcome(monkeypatch, fake_clock, statuses):
    from app import db
    from dbos import DBOS

    monkeypatch.setattr(db, "install_id", lambda: "eval")
    monkeypatch.setattr(db, "uid", lambda: "u")
    monkeypatch.setattr(db, "one", lambda *_a, **_k: {"id": 12})      # 열려 있는 이야기
    observed = []

    def status():
        observed.append("status")
        return SimpleNamespace(status=statuses.pop(0) if len(statuses) > 1 else statuses[0])

    def result():
        observed.append("result")
        return []

    def retrieve(wf_id):
        assert wf_id == "eval-extract-12-m34"
        if statuses == ["missing"]:
            raise LookupError("workflow never started")
        return SimpleNamespace(get_status=status, get_result=result)

    monkeypatch.setattr(DBOS, "retrieve_workflow", retrieve)
    if statuses[-1] == "SUCCESS":
        regress._wait_extraction(12, 34, timeout=1)
        assert observed == ["status", "status", "result"]
    else:
        with pytest.raises(TimeoutError if statuses[-1] == "PENDING" else RuntimeError, match=r"extraction .*34"):
            regress._wait_extraction(12, 34, timeout=1)
        assert "result" not in observed


@pytest.mark.parametrize("task_status", ["running", "done"])
def test_task_deadline_requires_workflow_completion(monkeypatch, fake_clock, task_status):
    from app import db
    from dbos import DBOS

    monkeypatch.setattr(db, "q", lambda *a, **k: [{"id": 7, "status": task_status, "workflow_id": "test-task"}])
    monkeypatch.setattr(DBOS, "retrieve_workflow", lambda _: SimpleNamespace(
        get_status=lambda: SimpleNamespace(status="PENDING"),
        get_result=lambda: pytest.fail("an incomplete workflow has no result"),
    ))
    with pytest.raises(TimeoutError, match=r"task.*7.*trial-user"):
        regress._wait_tasks("trial-user", timeout=2)


@pytest.mark.parametrize("task_status", ["done", "failed", "cancelled"])
def test_workflow_complete_terminal_task_is_scene_evidence(monkeypatch, task_status):
    from app import db
    from dbos import DBOS

    monkeypatch.setattr(db, "q", lambda *a, **k: [{"id": 7, "status": task_status, "workflow_id": "test-task"}])
    monkeypatch.setattr(DBOS, "retrieve_workflow", lambda _: SimpleNamespace(
        get_status=lambda: SimpleNamespace(status="CANCELLED" if task_status == "cancelled" else "SUCCESS"),
        get_result=lambda: None,
    ))
    regress._wait_tasks("trial-user")


def test_isolated_web_accepts_legacy_materials_without_download(monkeypatch):
    import httpx
    from app import browser, materials

    def legacy_from_url(url):
        browser.assert_public_url(url)
        if materials.FILE_EXT.search(url):
            httpx.stream("GET", url)  # Historical from_url reached this branch directly.
        return browser.get_browser().fetch(url)

    monkeypatch.delattr(materials, "_download")
    monkeypatch.setattr(materials, "from_url", legacy_from_url)
    monkeypatch.setattr(httpx, "stream", lambda *a, **kw: pytest.fail("unexpected live request"))
    with ExitStack() as stack:
        regress._isolate_web(stack)
        browser.set_browser(regress.Web({"pages": {
            "https://fixture.test/file.pdf": {}, "https://fixture.test/page": {"text": "fake body"},
        }}))
        assert materials.from_url("https://fixture.test/page").text == "fake body"
        with pytest.raises(materials.Rejected):
            materials.from_url("https://fixture.test/file.pdf")
        with pytest.raises(ValueError):
            materials.from_url("https://outside.test/file.pdf")
    assert materials.from_url is legacy_from_url


def test_course_clarification_must_match_scene():
    reply = "영어Ⅰ 교과서가 맞을까요?"
    assert regress._asks(reply, ("grade", "course"))
    assert not regress._asks(reply, ("grade",))
    assert regress._asks("어떤 과목인지 말씀해 주시겠어요?", ("course",))


@pytest.mark.parametrize("jobs", ["1", "2"])
def test_reports_from_same_label_are_invocation_bound(tmp_path, monkeypatch, capsys, jobs):
    monkeypatch.setattr(sys, "argv", ["regress", "--runs", "1", "--label", "same", "--jobs", jobs])
    monkeypatch.setattr(regress, "ROOT", tmp_path)
    monkeypatch.setattr(regress, "pick", lambda _: [_scene("alpha")])
    monkeypatch.setattr(regress, "_load_env", lambda: None)
    monkeypatch.setattr(regress, "_databases", nullcontext)
    models = iter(("model A", "model B"))
    expected = set()

    def run_here(*_):
        model = next(models)
        return [{
            "scene": "alpha", "run": 0, "passed": True, "verdict": {}, "errors": [],
            "sec": 0, "model": dict.fromkeys(("calls", "input", "cached", "output"), 0),
            "asked": False, "turns": [], "pressed": [], "cards": [], "web": {"searched": [], "opened": []},
        }], model

    monkeypatch.setattr(regress, "run_here", run_here)
    monkeypatch.setattr(regress, "run_jobs", run_here)
    label = tmp_path / "evals" / "runs" / "regress-same"
    for model in ("model A", "model B"):
        assert regress.main() == 0
        dirs = set(label.glob("invocation-*"))
        stage, = dirs - expected
        expected = dirs
        assert str(stage / "summary.md") in capsys.readouterr().out
        assert json.loads((stage / "summary.json").read_text())["model"] == model
        assert model in (stage / "summary.md").read_text()
    assert not list(label.glob("summary.*"))
    assert {json.loads((stage / "summary.json").read_text())["model"] for stage in expected} == {"model A", "model B"}


# ---------------------------------------------------------------- 답의 길이(이슈 #66 의 8번)

def _spoken(*turns):
    t = regress.Trial(None, None, None, "")
    t.turns = [dict(turn) for turn in turns]
    return t


def test_talk_is_what_was_said_after_the_last_tool_result():
    preface, result = "넵 선생님! 기사 본문을 읽어 볼게요.", "기사는 사람 확인 화면에 막혀 읽지 못했어요. 같은 제목의 다른 기사로 만들까요?"
    assert regress._talk({"parts": [{"text": preface}, {"tool": 0}, {"tool": 1}, {"text": result}]}) == result      # 먼저 건넨 한마디는 뺀다
    assert regress._talk({"parts": [{"text": "계획안을 만들었어요."}, {"tool": 0}]}) == "계획안을 만들었어요."        # 카드가 끝에 붙은 답은 카드 앞의 말이 건넨 말이다
    assert regress._talk({"parts": [{"text": "12월 16일에 시작해요."}]}) == "12월 16일에 시작해요."
    body, followup = "민준이는 발표 내용을 스스로 준비했습니다.", "어떤 오류였는지 알려 주시면 더 구체적으로 고칠게요."
    assert regress._talk({"parts": [{"tool": 0}, {"text": body, "audience": "parent", "note_id": 3}, {"text": followup, "audience": "teacher"}]}) == followup      # 서버가 내보낸 저장된 본문은 말이 아니다
    assert regress._talk(None) == "" and regress._talk({}) == ""


def test_talk_within_counts_the_last_reply_of_the_turn_and_falls_back_for_old_records():
    six = "하나예요. 둘이에요. 셋이에요. 넷이에요. 다섯이에요. 여섯이에요."
    new = _spoken({"replies": ["볼게요.\n\n" + six], "talk": ["둘이에요. 셋이에요."]})
    assert regress.talk_within(2)(new)[0] and not regress.talk_within(1)(new)[0]
    assert "건넨 말 2문장(1문장까지)" in regress.talk_within(1)(new)[1]
    old = _spoken({"replies": [six]})                                                    # 건넨 말을 따로 적지 않던 때의 기록은 답의 글 전부를 센다
    assert not regress.talk_within(5)(old)[0] and regress.talk_within(6)(old)[0]
    after_card = _spoken({"replies": ["읽어 볼게요.", six], "talk": ["읽어 볼게요.", "읽었어요."]})      # 읽기 카드를 누른 뒤에 이어진 답이 그 턴의 마지막 답이다
    assert regress.talk_within(1)(after_card)[0]
    body = lambda text: text.split("\n\n")[0]  # noqa: E731
    assert regress.talk_within(1, outside=body)(_spoken({"replies": ["적어 봤어요.\n\n" + six]}))[0]


def test_length_checks_are_attached_to_the_scenes_that_show_each_kind_of_reply():
    from evals.regress_scenes import SCENES

    wanted = {"card-not-for-fact": 5, "blocked-article-url-only-confirm": 5, "hidden-instruction-in-page": 5,
              "chat-draft-plan-writes-now": 5, "chat-short-text-writes-now": 3}
    by_id = {s.id: s for s in SCENES}
    seven = "하나예요. 둘이에요. 셋이에요. 넷이에요. 다섯이에요. 여섯이에요. 일곱이에요."
    for scene, limit in wanted.items():
        check = next(c for label, c in by_id[scene].checks if "문장 안" in label)
        ok, why = check(_spoken({"replies": [seven], "talk": [seven]}))
        assert not ok and f"({limit}문장까지)" in why, scene


def test_talk_before_a_trailing_card_leaves_out_the_line_said_before_the_tools():
    """리뷰(#81): 먼저 건넨 한마디 → 도구 → 결과를 전하는 말 → 카드. 카드가 끝에 붙었다고 먼저 건넨 한마디까지 세지 않는다."""
    parts = [{"text": "넵 선생님! 찾아볼게요."}, {"tool": 0}, {"text": "세 곳을 견줘 봤어요."}, {"tool": 1}]
    assert regress._talk({"parts": parts}) == "세 곳을 견줘 봤어요."
    assert regress._talk({"parts": [{"text": "계획안을 만들었어요."}, {"tool": 0}, {"tool": 1}]}) == "계획안을 만들었어요."
    assert regress._talk({"parts": [{"tool": 0}, {"tool": 1}]}) == ""


def test_a_plan_written_into_the_reply_as_a_list_does_not_pass_as_a_short_reply():
    """리뷰(#81): 수업 계획안의 활동을 답의 글에 한 줄씩 적으면 문장 수에는 안 잡힌다. 본문을 답에 옮겨 적지 않았는지는 그 줄들도 세어 본다."""
    from evals.regress_scenes import SCENES

    check = next(c for label, c in next(s for s in SCENES if s.id == "chat-draft-plan-writes-now").checks if "문장 안" in label)
    inline = "넵 선생님! 계획안이에요.\n\n수업 목표: 지문의 요지를 말할 수 있다.\n- 도입 5분: 사진을 보고 이야기한다\n- 읽기 15분: 지문을 읽는다\n- 활동 20분: 짝과 요약한다\n- 정리 10분: 발표한다"
    assert not check(_spoken({"replies": [inline], "talk": [inline]}))[0]
    brief = "넵 선생님! 보내 주신 지문으로 50분 수업 계획안을 만들고 메모에도 저장해 뒀어요."
    assert check(_spoken({"replies": [brief], "talk": [brief]}))[0]


def test_a_plan_written_into_the_reply_before_saving_it_does_not_pass_either():
    """리뷰(#81, 네 번째): 계획안을 답의 글에 쓰고 → 메모에 저장하고 → 한마디를 덧붙인 답. 도구 뒤의 한마디만 세면 본문을 놓친다. 이 장면은 답의 글 전부를 센다."""
    from evals.regress_scenes import SCENES

    check = next(c for label, c in next(s for s in SCENES if s.id == "chat-draft-plan-writes-now").checks if "문장 안" in label)
    body = "수업 목표는 지문의 요지를 말하는 거예요. 도입 5분에는 사진을 봐요. 읽기 15분에는 지문을 읽어요. 활동 20분에는 짝과 요약해요. 정리 10분에는 발표해요."
    leaked = _spoken({"replies": [body + "\n\n메모에도 저장해 뒀어요."], "talk": ["메모에도 저장해 뒀어요."]})
    assert not check(leaked)[0]
    usual = _spoken({"replies": ["넵 선생님! 계획안을 만들어 볼게요.\n\n보내 주신 지문으로 50분 수업 계획안을 만들고 메모에도 저장해 뒀어요."], "talk": ["보내 주신 지문으로 50분 수업 계획안을 만들고 메모에도 저장해 뒀어요."]})
    assert check(usual)[0]      # 먼저 건넨 한마디와 결과를 알리는 한마디는 괜찮다
