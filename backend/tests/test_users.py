"""사용자별 데이터 분리: 로그인한 선생님마다 대화, 기억, 일정, 메모, 제안, 작업, 승인, 알림이 나뉜다."""

import json

import pytest
from fastapi.testclient import TestClient

from app import auth, db, main, workflows
from app.llm import LLMResult, ToolCall
from tests.conftest import wait_for

A = auth.User(id="aaaaaaaa-0000-0000-0000-000000000001", email="kim@school.example")
B = auth.User(id="bbbbbbbb-0000-0000-0000-000000000002", email="lee@school.example")
INVITE = {"summary": "학년 회의", "start": "2030-01-02T15:00:00+09:00", "end": "2030-01-02T16:00:00+09:00",
          "attendees": ["friend@example.com"]}


@pytest.fixture
def two(monkeypatch, clean):
    """로그인이 필요한 서버에 두 선생님이 각자 로그인한다."""
    monkeypatch.setattr(auth.cfg, "required", True)
    monkeypatch.setattr(auth.cfg, "supabase_url", "https://project.supabase.example")
    monkeypatch.setattr(auth.cfg, "supabase_key", "publishable-key")
    monkeypatch.setattr(auth.cfg, "allowed_emails", ())
    monkeypatch.setattr(auth, "verify_token", lambda token: {"token-a": A, "token-b": B}.get(token))
    a, b = TestClient(main.app), TestClient(main.app)
    assert a.post("/api/auth/session", json={"access_token": "token-a"}).status_code == 200
    assert b.post("/api/auth/session", json={"access_token": "token-b"}).status_code == 200
    return a, b, clean


def say(client: TestClient, text: str, thread_id: int | None = None) -> list[dict]:
    r = client.post("/api/chat", json={"text": text, "thread_id": thread_id})
    assert r.status_code == 200, r.text
    return [json.loads(line[6:]) for line in r.text.splitlines() if line.startswith("data: ")]


def call(name: str, **args) -> LLMResult:
    return LLMResult("", [ToolCall("", name, args)])


LISTS = ("/api/threads", "/api/memories", "/api/notes", "/api/tasks", "/api/approvals", "/api/cards", "/api/notifications",
         "/api/handoffs", "/api/audit")


def test_a_new_teacher_starts_empty_with_own_settings(two):
    a, b, _ = two
    for path in LISTS:
        assert a.get(path).json() == [], path
    assert a.get("/api/calendar").json()["events"] == []      # 데모용 일정을 심지 않는다
    a.put("/api/settings", json={"persona_name": "모아"})
    assert a.get("/api/settings").json()["persona_name"] == "모아"
    assert b.get("/api/settings").json()["persona_name"] == "뚝딱"
    assert [r["kind"] for r in a.get("/api/routines").json()] == ["morning_briefing"]
    assert a.get("/api/routines").json()[0]["id"] != b.get("/api/routines").json()[0]["id"]


def test_what_one_teacher_does_is_invisible_to_the_other(two):
    a, b, fake = two
    fake.script = [call("memory_remember", content="2학년 3반 담임이다", kind="profile"), LLMResult("기억해 뒀어요."),
                   call("note_save", title="수행평가 준비물", content="- 채점 기준표"), LLMResult("메모해 뒀어요."),
                   call("calendar_add_event", summary="학부모 상담", start="2030-01-02T15:00:00+09:00", end="2030-01-02T16:00:00+09:00"),
                   LLMResult("일정에 넣었어요."),
                   call("calendar_invite", **INVITE), LLMResult("초대 준비했어요.")]
    tid = next(e["thread_id"] for e in say(a, "나 2학년 3반 담임이야") if e["type"] == "thread")
    say(a, "수행평가 준비물 메모해 줘", tid)
    say(a, "학부모 상담 넣어 줘", tid)
    say(a, "학년 회의 초대 보내 줘", tid)
    db.q("insert into proactive_cards (user_id, title, body, dedupe_key) values (:u,'제안','본문','k1')", u=A.id)
    db.q("insert into handoffs (user_id, url, reason) values (:u,'https://example.com','로그인')", u=A.id)
    with db.acting_as(A.id):
        workflows.start_research_task(tid, "교재 비교", "교재 비교", [], ["https://example.com/a"])

    mine = {p: a.get(p).json() for p in LISTS}
    for p in LISTS:
        assert mine[p], f"{p} 에 김 선생님의 것이 있어야 한다"
        assert b.get(p).json() == [], f"{p} 가 이 선생님에게 보이면 안 된다"
    assert len(a.get("/api/calendar?days=3650").json()["events"]) == 1
    assert b.get("/api/calendar?days=3650").json()["events"] == []

    # 번호를 알아도 남의 것은 읽거나 바꾸지 못한다
    aid, task_id, note_id = mine["/api/approvals"][0]["id"], mine["/api/tasks"][0]["id"], mine["/api/notes"][0]["id"]
    mem_id, card_id, event_id = mine["/api/memories"][0]["id"], mine["/api/cards"][0]["id"], a.get("/api/calendar?days=3650").json()["events"][0]["id"]
    assert b.get(f"/api/threads/{tid}/messages").status_code == 404
    assert b.post(f"/api/threads/{tid}/end").status_code == 404
    assert b.post("/api/chat", json={"text": "이어서 말할게", "thread_id": tid}).status_code == 404
    assert b.post(f"/api/approvals/{aid}/approve").status_code == 404
    assert b.post(f"/api/approvals/{aid}/reject").json() == {"ok": False}
    assert b.post(f"/api/tasks/{task_id}/cancel").json() == {"ok": False}
    assert b.delete(f"/api/notes/{note_id}").json() == {"ok": False}
    assert b.delete(f"/api/memories/{mem_id}").json() == {"ok": False}
    assert b.patch(f"/api/memories/{mem_id}", json={"content": "바꿔치기"}).status_code == 404
    assert b.post(f"/api/cards/{card_id}/accept").json() == {}
    assert b.post(f"/api/calendar/events/{event_id}/undo").json() == {"ok": False}
    assert b.put(f"/api/routines/{a.get('/api/routines').json()[0]['id']}", json={"enabled": True}).status_code == 404
    assert [m["content"] for m in a.get(f"/api/threads/{tid}/messages").json() if m["role"] == "user"][-1] == "학년 회의 초대 보내 줘"
    assert a.get("/api/approvals").json()[0]["status"] == "pending"

    # 이 선생님의 비서는 김 선생님의 기억과 메모를 모른 채 말한다
    fake.script = [LLMResult("안녕하세요.")]
    say(b, "안녕")
    from app.agent import build_instructions
    with db.acting_as(B.id):
        text, _ = build_instructions()
    assert "담임" not in text and "수행평가" not in text


def test_approved_action_and_background_work_stay_with_their_owner(two):
    a, b, fake = two
    # 답을 보낸 뒤 뒤에서 도는 기억 정리가 만든 기억도 말한 사람 것으로만 남는다
    fake.json_responses.append({"ops": [{"op": "add", "kind": "preference", "content": "오후 회의를 좋아한다", "target_id": None, "reason": ""}],
                                "summary": "회의 이야기"})
    fake.script = [call("calendar_invite", **INVITE), LLMResult("초대 준비했어요.")]
    say(a, "나는 오후 회의가 좋아. 학년 회의 초대 보내 줘")
    wait_for(lambda: [m["content"] for m in a.get("/api/memories").json()] == ["오후 회의를 좋아한다"])
    assert b.get("/api/memories").json() == []

    aid = a.get("/api/approvals").json()[0]["id"]
    assert a.post(f"/api/approvals/{aid}/approve").json() == {"ok": True}
    wait_for(lambda: a.get("/api/approvals").json()[0]["status"] == "done")
    assert len(a.get("/api/calendar?days=3650").json()["events"]) == 1 and b.get("/api/calendar?days=3650").json()["events"] == []
    # 승인한 일을 끝냈다는 알림은 승인이 done 으로 바뀐 다음 걸음(workflows._report_approval)에서 남는다. 그래서 알림이 올 때까지 기다린다
    # (GitHub 검사에서 done 을 본 바로 뒤에 읽어 ['memory', 'approval'] 만 보고 떨어진 적이 있다. 2026-12-12, PR #87).
    kinds = wait_for(lambda: (seen := [n["kind"] for n in a.get("/api/notifications").json()]) and "approval_done" in seen and seen)
    assert "approval_done" in kinds and "memory" in kinds and b.get("/api/notifications").json() == []


def test_scheduler_runs_each_teachers_routine_as_that_teacher(two):
    a, b, fake = two
    rid = a.get("/api/routines").json()[0]["id"]
    a.put(f"/api/routines/{rid}", json={"enabled": True, "time_of_day": "00:00"})
    db.q("update routines set last_run_date=null where id=:i", i=rid)
    fake.json_responses.append({"text": "선생님, 좋은 아침이에요."})
    for u in (A.id, B.id):
        with db.acting_as(u):
            db.ukv_set("proactive_last", 9e12)      # 이 테스트에서는 제안 만들기를 돌리지 않는다
    workflows.scheduler_tick()
    wait_for(lambda: any(t["kind"] == "briefing" for t in a.get("/api/threads").json()))
    assert b.get("/api/threads").json() == []


def test_reset_clears_only_my_data(two):
    a, b, fake = two
    fake.script = [call("note_save", title="내 메모", content="- 하나"), LLMResult("메모해 뒀어요."),
                   call("note_save", title="이 선생님 메모", content="- 둘"), LLMResult("메모해 뒀어요.")]
    say(a, "메모해 줘")
    say(b, "메모해 줘")
    with db.acting_as(A.id):
        before = db.epoch()
    assert a.post("/api/demo/reset", json={}).json()["ok"]             # 화면의 '모두 지우고 처음부터'가 보내는 그대로
    assert a.get("/api/notes").json() == [] and a.get("/api/threads").json() == []
    assert a.get("/api/calendar?days=30").json()["events"] == [], "로그인한 선생님의 캘린더에는 초기화 때도 데모용 일정을 심지 않는다"
    with db.acting_as(A.id):
        assert db.epoch() == before + 1      # 초기화 전에 끝난 오늘의 아침 브리핑과 워크플로 번호가 겹치지 않는다
    with db.acting_as(B.id):
        assert db.epoch() == 0
    assert [n["title"] for n in b.get("/api/notes").json()] == ["이 선생님 메모"] and len(b.get("/api/threads").json()) == 1
    assert b.get("/api/audit").json(), "다른 사람의 감사 기록은 남는다"


def test_background_work_skips_the_old_shared_user_when_login_is_on(two, monkeypatch):
    """로그인이 켜진 서버에는 예전에 모두가 함께 쓰던 'demo' 한 벌이 남아 있다. 아무도 볼 수 없으니 뒤에서 도는 일도 돌리지 않는다."""
    assert db.one("select 1 as x from settings where user_id='demo'")
    assert sorted(db.user_ids()) == sorted([A.id, B.id]) and sorted(db.user_ids(7)) == sorted([A.id, B.id])
    monkeypatch.setattr(auth.cfg, "required", False)        # 로그인을 끈 서버는 그 한 사용자뿐이고, 오래 켜 두어도 제안이 멈추지 않는다
    db.q("update settings set last_seen_at = now() - interval '30 days' where user_id='demo'")
    assert db.user_ids() == ["demo"] and db.user_ids(7) == ["demo"]


def test_lookup_keeps_its_audit_trail_per_teacher(two):
    """찾아보기는 여러 스레드로 찾는다. 그 스레드에서 남기는 감사 기록(밖으로 나간 접속)도 찾아보라고 한 선생님 것으로 남는다."""
    a, b, fake = two
    fake.script = [call("web_lookup", question="조용한 카페 추천"), LLMResult("찾아봤어요.")]
    say(a, "조용한 카페 찾아 줘")
    mine = [x["tool"] for x in a.get("/api/audit").json()]
    assert "lookup_search" in mine and "web_lookup" in mine, mine
    assert b.get("/api/audit").json() == []


def test_data_access_without_a_user_stops_instead_of_leaking(two):
    """로그인이 필요한 서버에서 사용자를 모르는 채 데이터에 닿으면, 누군가의 것으로 새지 않고 오류로 멈춘다."""
    with pytest.raises(db.NoUser):
        db.uid()
    seen: list = []
    with db.acting_as(A.id):      # 새로 띄운 스레드는 지금 사용자를 이어받는다
        db.spawn(lambda: seen.append(db.uid()), "t").join()
    assert seen == [A.id]
