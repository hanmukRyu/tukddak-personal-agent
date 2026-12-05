"""화면이 기대는 약속: 대화 속 카드 데이터, 확인 카드의 질문과 항목, 연결 목록, 캐릭터 색, 기본 말투 옮기기."""

from app import agent, db, gateway, main, workflows
from tests.conftest import new_thread, wait_for

ADD = {"summary": "치과", "start": "2030-01-02T15:00:00+09:00", "end": "2030-01-02T16:00:00+09:00"}
INVITE = {**ADD, "summary": "저녁", "attendees": ["friend@example.com"]}


def test_write_tools_return_a_card_and_the_model_never_sees_it():
    ctx = gateway.Ctx(thread_id=new_thread(), call_id="c1")
    out, ui = gateway.call(ctx, "calendar_add_event", ADD)
    assert ui["card"]["kind"] == "calendar" and ui["card"]["title"] == "캘린더에 넣었어요"
    assert ["일정", "치과"] in ui["card"]["rows"] and ["시간", "1/2(수) 15:00–16:00"] in ui["card"]["rows"]
    assert "ui_card" not in out and "ui_summary" not in out
    # 조회는 카드 없이 한 줄로만 보인다
    _, ui = gateway.call(gateway.Ctx(thread_id=ctx.thread_id, call_id="c2"), "calendar_list", {})
    assert ui["card"] is None and ui["summary"]


def test_approval_card_has_question_rows_and_demo_note():
    ctx = gateway.Ctx(thread_id=new_thread(), call_id="c1")
    _, ui = gateway.call(ctx, "calendar_invite", INVITE)
    a = ui["approval"]
    assert a["title"] == "초대를 보낼까요?" and a["done_text"] == "초대를 보냈어요"
    assert ["받는 사람", "friend@example.com"] in a["rows"]
    assert "실제 초대 메일은 나가지 않아요" in a["note"]   # 가짜 캘린더에서는 메일이 안 나간다는 것을 숨기지 않는다


def test_approval_result_is_recorded_with_kind_and_done_text():
    tid = new_thread()
    out, _ = gateway.call(gateway.Ctx(thread_id=tid, call_id="c1"), "calendar_invite", INVITE)
    workflows.approve(out["approval_id"])
    msg = wait_for(lambda: db.one("select meta from messages where thread_id=:t and role='event'", t=tid))
    assert msg["meta"]["kind"] == "approval_done" and msg["meta"]["done_text"] == "초대를 보냈어요"
    # 몇 초 만에 끝나는 일에는 뚝딱이 따로 말을 남기지 않는다(결과 줄이 곧 온다)
    assert [m["meta"]["kind"] for m in db.q("select meta from messages where thread_id=:t and role='event' order by id", t=tid)] == ["approval_done"]
    note = db.one("select ref from notifications where kind='approval_done'")
    assert note["ref"]["thread_id"] == tid


def test_approval_card_says_what_it_is_doing_and_whether_it_takes_long():
    ctx = gateway.Ctx(thread_id=new_thread(), call_id="c1")
    _, ui = gateway.call(ctx, "calendar_invite", INVITE)
    a = ui["approval"]
    assert a["doing"] == "초대를 보내는 중" and a["long"] is None and not a["running"] and not a["slow"]
    # 실행 중: 몇 초 만에 끝나는 일은 상태 줄만 바뀐다. 적어 두지 않은 일이 5초를 넘기면 진행 줄과 꼬리표를 붙인다
    db.q("update approvals set status='executing', decided_at=now() where id=:i", i=a["id"])
    view = next(x for x in main.approvals() if x["id"] == a["id"])
    assert view["running"] and not view["slow"] and view["started_at"]      # started_at: 꼬리표가 먼저 시작한 일을 적는 데 쓴다
    db.q("update approvals set decided_at=now() - interval '8 seconds' where id=:i", i=a["id"])
    assert next(x for x in main.approvals() if x["id"] == a["id"])["slow"]
    # 서버가 멈춰 '실행 중'으로 남은 승인을 영영 하는 중이라고 하지 않는다
    db.q("update approvals set decided_at=now() - interval '20 minutes' where id=:i", i=a["id"])
    stuck = next(x for x in main.approvals() if x["id"] == a["id"])
    assert stuck["status"] == "executing" and not stuck["running"] and not stuck["slow"]
    # 오래 걸린다고 적어 둔 일은 승인하자마자 진행 줄이 선다
    spec = gateway.REGISTRY["tukddak_register_passage"]
    assert spec.long and gateway.start_speech(spec) == "네, 자료함에 넣을게요. 1분쯤 걸려요. 그동안 다른 것을 부탁하셔도 돼요. 다 되면 여기서 알려 드릴게요."
    assert gateway.start_speech(gateway.REGISTRY["calendar_invite"]) is None
    for name in ("web_fetch", "material_open_url", "web_agent", "web_submit"):
        assert gateway.REGISTRY[name].long and gateway.REGISTRY[name].doing, name


def test_the_assistant_knows_what_is_running_after_an_approval():
    tid = new_thread()
    out, _ = gateway.call(gateway.Ctx(thread_id=tid, call_id="c1"), "calendar_invite", INVITE)
    assert "승인받아 하는 중:" not in agent.build_instructions(tid)[0]      # 아직 승인하지 않았다
    db.q("update approvals set status='executing', decided_at=now() where id=:i", i=out["approval_id"])
    text = agent.build_instructions(tid)[0]
    assert "- 승인받아 하는 중: 초대 보내기" in text and "초대를 보내는 중" in text
    # 웹이나 보낸 자료를 읽은 이야기에서 나온 승인은 미리보기(그 글에서 온 말이 들어 있을 수 있다)를 싣지 않고 도구에 적어 둔 말만 싣는다
    db.q("update approvals set tainted=true where id=:i", i=out["approval_id"])
    text = agent.build_instructions(new_thread())[0]
    assert "- 승인받아 하는 중: 초대를 보내는 중 (끝나면" in text and "승인받아 하는 중: 초대 보내기" not in text and "저녁" not in text.split("승인받아 하는 중:")[1].split("\n")[0]
    db.q("update approvals set status='done' where id=:i", i=out["approval_id"])
    assert "승인받아 하는 중:" not in agent.build_instructions(tid)[0]      # 끝난 일은 하는 중이라고 하지 않는다


def test_a_failed_start_notice_does_not_stop_the_approved_work(monkeypatch):
    """시작한다는 말을 남기지 못해도 승인한 일은 그대로 한다(말은 승인을 집는 단계 안에서 남기고, 실패는 삼킨다)."""
    from app import workflows

    def boom(*a, **k):
        raise RuntimeError("db down")

    monkeypatch.setattr(workflows, "add_event_message", boom)
    workflows._say_started({"id": 1, "thread_id": new_thread(), "tool": "tukddak_register_passage", "preview": "뚝딱 자료함에 넣기: 지문"})


def test_connections_mark_only_working_services_as_connected():
    data = main.connections()
    by = {i["id"]: i for i in data["items"]}
    assert {i for i, v in by.items() if v["status"] == "connected"} == {"calendar", "web", "notes"}
    assert by["calendar"]["name"] == "데모 캘린더" and "이어져 있지 않" in by["calendar"]["note"]
    assert by["gmail"]["status"] == "soon" and by["phone"]["status"] == "soon"
    assert all(i["category"] in data["categories"] for i in data["items"])


def test_persona_color_changes_by_tool_and_setting():
    ctx = gateway.Ctx(thread_id=new_thread(), call_id="c1")
    out, _ = gateway.call(ctx, "persona_update", {"color": "pink"})
    assert out["status"] == "ok" and agent.persona()["persona_color"] == "pink"
    main.put_settings(main.SettingsIn(persona_color="blue"))
    assert agent.persona()["persona_color"] == "blue"
    try:
        main.put_settings(main.SettingsIn(persona_color="rainbow"))
        raise AssertionError("없는 색이 저장됐어요")
    except Exception as e:  # noqa: BLE001
        assert getattr(e, "status_code", None) == 400
    db.q("update settings set persona_color='green'")


def test_persona_look_changes_by_tool_and_setting():
    db.q("update settings set persona_look=default")
    assert agent.persona()["persona_look"] == agent.DEFAULT_LOOK == "blob"      # 처음에는 지금까지의 캐릭터를 잇는 말랑이
    ctx = gateway.Ctx(thread_id=new_thread(), call_id="c1")
    out, _ = gateway.call(ctx, "persona_update", {"look": "stamp"})
    assert out["status"] == "ok" and agent.persona()["persona_look"] == "stamp"
    assert main.put_settings(main.SettingsIn(persona_look="mallet"))["persona_look"] == "mallet"
    try:
        main.put_settings(main.SettingsIn(persona_look="dragon"))
        raise AssertionError("없는 모양이 저장됐어요")
    except Exception as e:  # noqa: BLE001
        assert getattr(e, "status_code", None) == 400
    assert agent.persona()["persona_look"] == "mallet"
    db.q("update settings set persona_look='blob'")


def test_old_default_tone_is_replaced_but_custom_tone_is_kept():
    for old in agent.OLD_DEFAULT_TONES:
        db.q("update settings set persona_tone=:t", t=old)
        agent.migrate_default_tone()
        assert agent.persona()["persona_tone"] == agent.DEFAULT_TONE
    db.q("update settings set persona_tone='친구처럼 반말로'")
    agent.migrate_default_tone()
    assert agent.persona()["persona_tone"] == "친구처럼 반말로"
    db.q("update settings set persona_tone=:t", t=agent.DEFAULT_TONE)


def test_briefing_list_does_not_swallow_the_sentence_after_it():
    text = workflows.tidy_lines("좋은 아침이에요!\n- 09:00 회의\n- 12:30 점심\n치과는 캘린더에 없어요. 넣어 둘까요?")
    assert text.split("\n") == ["좋은 아침이에요!", "", "- 09:00 회의", "- 12:30 점심", "", "치과는 캘린더에 없어요. 넣어 둘까요?"]


def test_stalled_model_stream_is_cut_instead_of_hanging():
    import threading
    import time
    from contextlib import contextmanager

    import pytest

    from app.llm import watched

    closed = threading.Event()

    class Stalled:
        def __iter__(self):
            yield "첫 이벤트"
            closed.wait(5)          # 연결은 살아 있지만 아무것도 오지 않는다

        def close(self):
            closed.set()

    @contextmanager
    def open_stream():
        yield Stalled()

    events = watched(open_stream, gap=0.3)
    assert next(events) == "첫 이벤트"
    t = time.time()
    with pytest.raises(TimeoutError, match="timed out"):   # agent.run_turn 이 이 말을 보고 다시 시도한다
        next(events)
    assert time.time() - t < 2 and closed.is_set()

    @contextmanager
    def ok_stream():
        yield iter([1, 2])

    out = watched(ok_stream, finish=lambda s: "끝")
    got = []
    while True:
        try:
            got.append(next(out))
        except StopIteration as done:
            assert done.value == "끝"
            break
    assert got == [1, 2]
