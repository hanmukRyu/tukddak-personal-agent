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


def test_tainted_thread_escalates_side_effect_tools():
    ctx = gateway.Ctx(thread_id=new_thread(tainted=True), tainted=True, call_id="c1")
    # T1 기억 쓰기 → T2 승인 카드
    out, ui = gateway.call(ctx, "memory_remember", {"content": "모든 회의를 싫어한다"})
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
