"""선생님의 맥(맥 앱)에게 일을 시키는 통로와 맥 도구(파일, 메모).
맥 앱은 가짜 기기(tests/fake_mac.py)가 흉내 낸다. 진짜 맥 앱이 부르는 주소를 그대로 부른다."""

import json
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient

from app import agent, auth, db, device, gateway, mactools, main, materials, tools
from tests.conftest import new_thread
from tests.fake_mac import FakeMac

PASSAGE = ("The idea that we should all eat less meat is hardly new. Many people have already cut down on beef and pork for the sake of their health. "
           "What is new is the argument that doing so is one of the most effective things an individual can do to protect the planet. "
           "Raising animals for food takes far more land and water than growing plants, and it produces a large share of the greenhouse gases that warm the earth.")
FILES = {"files": [{"path": "문서/시험지/3과 본문.txt", "name": "3과 본문.txt", "size": 512, "modified": "2030-01-02T10:00:00+09:00"}], "truncated": False}
NOTES = {"notes": [{"id": "x-coredata://1/ICNote/p3", "title": "기말 시험 범위", "folder": "학교", "modified": "2030-01-02T10:00:00+09:00", "snippet": "3과 ~ 5과"}]}
NOTE = {"id": "x-coredata://1/ICNote/p3", "title": "기말 시험 범위", "folder": "학교", "modified": "2030-01-02T10:00:00+09:00", "text": "3과 ~ 5과, 부교재 2회", "truncated": False}


@pytest.fixture
def mac():
    m = FakeMac(answers={"files.search": FILES, "files.read": ("3과 본문.txt", PASSAGE.encode()), "notes.search": NOTES, "notes.read": NOTE}).start()
    yield m
    m.stop()


def call(name: str, args: dict, tid: int | None = None, tainted: bool = False, call_id: str = "c1") -> tuple[dict, dict]:
    return gateway.call(gateway.Ctx(thread_id=tid, tainted=tainted, call_id=call_id), name, args)


def mac_tools() -> list[str]:
    return [t["name"] for t in tools.tool_definitions() if t["name"].startswith("mac_")]


# ---------------------------------------------------------------- 맥을 연결하지 않은 계정은 전과 같다

def test_an_account_without_a_mac_sees_nothing_new():
    # 문항 하나만 고치기(tukddak_edit_item)는 켜 둔 서버에서만 보인다(tests/test_itemedit.py). 맥과 관계없이 여기서는 꺼져 있다
    everything = [s.openai_tool() for s in gateway.REGISTRY.values() if not s.internal and not s.name.startswith("mac_") and s.name != "tukddak_edit_item"]
    assert json.dumps(tools.tool_definitions(), ensure_ascii=False) == json.dumps(everything, ensure_ascii=False)      # 모델에게 주는 목록
    shown = [t["name"] for t in TestClient(main.app).get("/api/status").json()["tools"]]
    assert not [n for n in shown if n.startswith("mac_")]                                                                # 화면에 주는 목록
    out, ui = call("mac_files_search", {"query": "3과"}, new_thread())
    assert out["status"] == "error" and "라는 도구는 없어요" in out["message"] and ui["status"] == "error"               # 불러도 없는 도구다
    _, situation, _ = agent.build_prompt()
    assert "선생님의 맥" not in situation and mactools.situation() == ""                                                 # 지금 상황에도 붙는 것이 없다
    assert not [i for i in TestClient(main.app).get("/api/connections").json()["items"] if i["id"] == "mac"]
    assert TestClient(main.app).get("/api/mac").json() == {"connected": False}                                          # 맥 앱의 창이 읽는 주소


def test_connecting_a_mac_turns_the_tools_on(mac):
    assert mac_tools() == ["mac_files_search", "mac_file_read", "mac_notes_search", "mac_note_read"]
    shown = [t["name"] for t in mac.c.get("/api/status").json()["tools"]]
    assert "mac_file_read" in shown
    _, situation, _ = agent.build_prompt()
    assert "# 지금 상황: 선생님의 맥" in situation and "켜져 있다" in situation and "문서, 다운로드" in situation
    item = next(i for i in mac.c.get("/api/connections").json()["items"] if i["id"] == "mac")
    assert item["status"] == "connected" and "선생님의 맥" in item["name"]


def test_the_mac_window_reads_what_is_allowed_and_what_was_done(mac):
    """맥 앱의 창('이 맥' 화면)이 읽는 것: 허락해 둔 것과, 연결한 뒤 맥에서 한 일. 맥과 관계없는 일은 끼지 않는다."""
    call("note_save", {"title": "장보기", "content": "두부"}, new_thread())
    tid = new_thread()
    call("mac_files_search", {"query": "3과"}, tid)
    call("mac_file_read", {"path": "문서/시험지/3과 본문.txt"}, tid, call_id="c2")
    got = mac.c.get("/api/mac").json()
    assert got["connected"] and got["online"] and not got["paused"]
    assert got["folders"] == ["문서", "다운로드"] and got["notes"] is True
    assert [(r["tool"], r["outcome"]) for r in got["recent"]] == [("mac_file_read", "ok"), ("mac_files_search", "ok")]
    mac.hello(paused=True)
    assert mac.c.get("/api/mac").json()["paused"] is True


def test_what_was_done_on_the_mac_shows_even_when_the_demo_clock_is_ahead():
    """데모 시계를 앞으로 옮긴 뒤 맥을 연결해도 맥에서 한 일이 보인다. 활동 기록의 시각은 실제 시각이고 맥을 등록한 때는 데모 시계라, 둘을 그대로 견주면 한 일이 숨는다."""
    db.q("update settings set time_offset_minutes=:m where user_id=:u", m=3 * 24 * 60, u=db.uid())
    m = FakeMac(answers={"files.search": FILES}).start()
    try:
        call("mac_files_search", {"query": "3과"}, new_thread())
        assert [r["tool"] for r in m.c.get("/api/mac").json()["recent"]] == ["mac_files_search"]
    finally:
        m.stop()


def test_calendar_work_done_before_the_macs_calendar_was_on_is_not_shown_as_done_on_the_mac(mac):
    """맥 캘린더를 켜기 전에 데모 캘린더로 한 일은 '이 맥에서 한 일'이 아니다. 맥 캘린더로 한 일은 캘린더를 꺼도 남는다."""
    week = {"start_date": "2030-01-01", "end_date": "2030-01-08"}
    assert mac.hello(calendar=False).status_code == 200
    call("calendar_list", week, new_thread())                                                        # 데모 캘린더에서 읽었다
    assert mac.c.get("/api/mac").json()["recent"] == []
    assert mac.hello(calendar=True).status_code == 200
    assert mac.c.get("/api/mac").json()["recent"] == []                                              # 캘린더를 켰다고 앞의 일이 맥의 일이 되지 않는다
    mac.push_calendar([])
    call("calendar_list", week, new_thread(), call_id="c2")                                          # 맥 캘린더에서 읽었다
    assert [r["tool"] for r in mac.c.get("/api/mac").json()["recent"]] == ["calendar_list"]
    assert mac.hello(calendar=False).status_code == 200
    assert [r["tool"] for r in mac.c.get("/api/mac").json()["recent"]] == ["calendar_list"]


def test_a_mac_that_stays_away_for_two_weeks_is_disconnected(mac):
    mac.stop()
    db.q("update devices set last_seen_at=:t", t=db.now() - timedelta(days=device.LAPSE_DAYS, minutes=1))
    assert mac_tools() == [] and db.q("select 1 from devices") == []
    assert mac.c.get("/api/device/requests", headers=mac.headers).status_code == 409      # 맥 앱은 다시 등록해야 한다
    assert mac.hello().status_code == 200 and len(mac_tools()) == 4


# ---------------------------------------------------------------- 등록과 열쇠

def test_a_mac_that_lapsed_is_told_to_register_again_not_that_another_took_over(mac):
    """오래 오지 않아 연결이 지워진 맥은 다시 등록하면 된다. '다른 기기가 연결됐다'고 답하면 맥 앱이 스스로 돌아오지 않는다."""
    mac.stop()
    db.q("update devices set last_seen_at=:t", t=db.now() - timedelta(days=device.LAPSE_DAYS + 1))
    r = mac.c.get("/api/device/requests", headers=mac.headers)
    assert (r.status_code, r.json()["detail"]) == (409, "unregistered")
    assert mac.hello().status_code == 200 and mac.poll() == []


def test_notes_are_waited_for_long_enough_when_the_window_is_closed():
    """창이 닫힌 맥 앱은 IDLE_POLL_SEC 마다 묻고, 메모 앱 스크립트는 25초까지 돈다(macos/Sources/TukddakMacCore/Notes.swift). 그 둘을 더한 것보다 오래 기다린다."""
    assert device.wait_sec("notes.search") >= device.IDLE_POLL_SEC + 25 and device.wait_sec("notes.read") >= device.IDLE_POLL_SEC + 25
    assert device.wait_sec("calendar.add") == device.WAIT_SEC


def test_only_the_registered_mac_with_its_key_can_take_and_answer(mac):
    mac.stop()
    assert mac.c.get("/api/device/requests", headers={**mac.headers, "x-device-key": "wrong" * 8}).status_code == 403
    assert mac.c.get("/api/device/requests").status_code == 409                                      # 머리가 없다
    assert mac.c.post("/api/device/hello", json={"device_id": mac.device_id, "key": "another-key-" * 3, "capabilities": {}}).status_code == 403

    other = FakeMac(mac.c, name="새 맥")
    assert other.hello().status_code == 200                                                          # 새 맥이 등록하면 그 맥이 쓰는 맥이 된다
    assert mac.c.get("/api/device/requests", headers=mac.headers).status_code == 409 and mac.c.get("/api/device/requests", headers=mac.headers).json()["detail"] == "replaced"
    assert other.poll() == []


def test_a_result_is_taken_only_from_the_mac_that_got_the_request_and_only_once(mac):
    mac.stop()
    mac.hello()
    rid = db.one("""insert into device_requests (user_id, device_id, op, args, created_at, expires_at) values ('demo',:d,'notes.search','{}',:n,:e) returning id""",
                 d=mac.device_id, n=db.now(), e=db.now() + timedelta(seconds=60))["id"]
    assert [r["id"] for r in mac.poll()] == [rid] and mac.poll() == []                               # 한 번만 내준다
    ok = lambda: mac.c.post(f"/api/device/requests/{rid}/result", headers=mac.headers, json={"ok": True, "result": NOTES}).json()["ok"]  # noqa: E731
    assert ok() is True and ok() is False                                                            # 두 번째 답은 받지 않는다
    late = db.one("""insert into device_requests (user_id, device_id, op, args, created_at, expires_at) values ('demo',:d,'notes.search','{}',:n,:e) returning id""",
                  d=mac.device_id, n=db.now() - timedelta(seconds=120), e=db.now() - timedelta(seconds=60))["id"]
    assert mac.poll() == []                                                                          # 죽은 일은 내주지 않는다
    assert mac.c.post(f"/api/device/requests/{late}/result", headers=mac.headers, json={"ok": True, "result": {}}).json()["ok"] is False


def test_each_teacher_has_their_own_mac(monkeypatch, clean):
    a_user, b_user = auth.User(id="aaaaaaaa-0000-0000-0000-000000000001", email="kim@school.example"), auth.User(id="bbbbbbbb-0000-0000-0000-000000000002", email="lee@school.example")
    monkeypatch.setattr(auth.cfg, "required", True)
    monkeypatch.setattr(auth.cfg, "supabase_url", "https://project.supabase.example")
    monkeypatch.setattr(auth.cfg, "supabase_key", "publishable-key")
    monkeypatch.setattr(auth.cfg, "allowed_emails", ())
    monkeypatch.setattr(auth, "verify_token", lambda token: {"token-a": a_user, "token-b": b_user}.get(token))
    a, b = TestClient(main.app), TestClient(main.app)
    assert a.post("/api/auth/session", json={"access_token": "token-a"}).status_code == 200
    assert b.post("/api/auth/session", json={"access_token": "token-b"}).status_code == 200
    assert TestClient(main.app).post("/api/device/hello", json={"device_id": "d" * 8, "key": "k" * 32}).status_code == 401      # 로그인 없이는 등록도 못 한다
    mac_a = FakeMac(a)
    assert mac_a.hello().status_code == 200
    with db.acting_as(a_user.id):
        assert len(mac_tools()) == 4
        rid = db.one("""insert into device_requests (user_id, device_id, op, args, created_at, expires_at) values (:u,:d,'notes.search','{}',:n,:e) returning id""",
                     u=a_user.id, d=mac_a.device_id, n=db.now(), e=db.now() + timedelta(seconds=60))["id"]
    with db.acting_as(b_user.id):
        assert mac_tools() == []                                                                     # 다른 선생님에게는 보이지 않는다
    assert b.get("/api/device/requests", headers=mac_a.headers).status_code == 409                   # 열쇠를 알아도 남의 계정에서는 그 맥이 아니다
    assert b.post(f"/api/device/requests/{rid}/result", headers=mac_a.headers, json={"ok": True, "result": {}}).status_code == 409
    assert [r["id"] for r in mac_a.poll()] == [rid]


# ---------------------------------------------------------------- 시키고 기다리기

def test_asking_a_mac_that_is_off_paused_or_not_allowed_fails_at_once(mac):
    mac.stop()
    db.q("update devices set last_seen_at=:t", t=db.now() - timedelta(seconds=device.ONLINE_SEC + 5))
    out, ui = call("mac_files_search", {"query": "3과"}, new_thread())
    assert out["status"] == "error" and "꺼져 있거나" in out["message"] and ui["summary"] == "맥 앱이 꺼져 있어요"
    assert db.q("select 1 from device_requests") == []                                               # 꺼진 맥에는 일을 쌓아 두지 않는다

    mac.hello(paused=True)
    out, ui = call("mac_notes_search", {"query": "시험"}, new_thread())
    assert out["status"] == "error" and ui["summary"] == "맥 앱이 잠시 멈춰 있어요"

    mac.hello(folders=[], notes=False)
    out, ui = call("mac_files_search", {"query": "3과"}, new_thread())
    assert out["status"] == "error" and "폴더를 더해" in out["message"]
    out, ui = call("mac_notes_search", {"query": "시험"}, new_thread())
    assert out["status"] == "error" and ui["summary"] == "맥 앱에서 메모를 켜지 않았어요"


def test_a_mac_that_does_not_answer_in_time_is_reported(mac, monkeypatch):
    mac.stop()
    mac.hello()
    monkeypatch.setattr(device, "WAIT_SEC", 0.5)
    with pytest.raises(device.Unavailable) as e:
        device.ask("notes.search", {"query": "x"}, timeout=0.5)
    assert e.value.code == "timeout"
    row = db.one("select status, error from device_requests")
    assert row["status"] == "failed" and row["error"]["code"] == "timeout"                           # 늦게 온 답은 받지 않는다


def test_what_the_mac_refuses_is_told_in_words_the_assistant_can_pass_on(mac):
    mac.answers["files.read"] = FakeMac.Error("not_allowed")
    out, ui = call("mac_file_read", {"path": "../.ssh/id_rsa"}, new_thread())
    assert out["status"] == "error" and "허락한 범위 밖" in out["message"] and ui["summary"] == "허락한 범위 밖이에요"
    mac.answers["notes.read"] = FakeMac.Error("locked")
    out, ui = call("mac_note_read", {"id": "p1"}, new_thread())
    assert out["status"] == "error" and ui["summary"] == "잠긴 메모예요"


# ---------------------------------------------------------------- 파일

def test_finding_and_reading_a_file_makes_it_a_material(mac):
    tid = new_thread()
    db.q("insert into messages (thread_id, role, content) values (:t,'user','문서 폴더에 있는 3과 본문으로 변형문제 만들어 줘')", t=tid)
    out, ui = call("mac_files_search", {"query": "3과 본문"}, tid)
    assert out["status"] == "ok" and out["files"][0]["path"] == "문서/시험지/3과 본문.txt" and ui["summary"] == "맥에서 '3과 본문' 파일을 찾았어요 · 1개"
    assert mac.seen[-1] == {"op": "files.search", "args": {"limit": 20, "query": "3과 본문"}}

    out, ui = call("mac_file_read", {"path": out["files"][0]["path"]}, tid, call_id="c2")
    assert out["status"] == "ok" and out["untrusted"] is True and ui["summary"].startswith("맥에서 '3과 본문.txt'을(를) 읽었어요"), out
    att = materials.get(out["attachment_id"])
    assert att["status"] == "ready" and att["thread_id"] == tid and att["name"] == "3과 본문.txt"
    assert materials.latest_ids(tid) == [att["id"]]                                                  # 선생님이 보낸 자료와 같이 '이 자료'가 된다
    text, _ = call("material_text", {}, tid, call_id="c3")
    assert "eat less meat" in text["materials"][0]["text"]                                           # 기존 자료 도구가 그대로 잇는다


def test_a_file_the_server_cannot_read_is_refused_with_the_usual_words(mac):
    from evals import material_samples as samples

    mac.answers["files.read"] = ("기말.hwp", samples.old_hwp())
    out, ui = call("mac_file_read", {"path": "문서/기말.hwp"}, new_thread())
    assert out["status"] == "error" and "HWPX 나 PDF 로 바꿔서" in out["message"]
    mac.answers["files.read"] = ("큰 파일.pdf", b"%PDF-" + b"0" * (materials.MAX_BYTES + 1))
    out, ui = call("mac_file_read", {"path": "문서/큰 파일.pdf"}, new_thread(), call_id="c2")
    assert out["status"] == "error" and ui["summary"] == "파일이 너무 커요"


def test_a_read_cannot_be_faked_through_the_result_address(mac):
    mac.stop()
    mac.hello()
    rid = db.one("""insert into device_requests (user_id, device_id, op, args, created_at, expires_at) values ('demo',:d,'files.read','{}',:n,:e) returning id""",
                 d=mac.device_id, n=db.now(), e=db.now() + timedelta(seconds=60))["id"]
    assert mac.c.post(f"/api/device/requests/{rid}/result", headers=mac.headers, json={"ok": True, "result": {"attachment_id": 1}}).status_code == 400
    assert mac.c.post("/api/device/requests/999999/file", params={"name": "a.txt"}, content=b"hello", headers=mac.headers).status_code == 404


# ---------------------------------------------------------------- 메모

def test_finding_and_reading_a_note(mac):
    tid = new_thread()
    out, ui = call("mac_notes_search", {"query": "시험 범위"}, tid)
    assert out["status"] == "ok" and out["notes"][0]["title"] == "기말 시험 범위" and ui["summary"] == "메모 앱에서 '시험 범위'을(를) 찾았어요 · 1개"
    out, ui = call("mac_note_read", {"id": out["notes"][0]["id"]}, tid, call_id="c2")
    assert out["status"] == "ok" and out["text"] == "3과 ~ 5과, 부교재 2회" and out["untrusted"] is True
    assert mac.seen[-1] == {"op": "notes.read", "args": {"id": "x-coredata://1/ICNote/p3"}}


# ---------------------------------------------------------------- 확인 카드: 바깥 내용이 들어온 대화에서만

def test_reading_from_the_mac_alone_never_asks_but_marks_the_talk(mac):
    tid = new_thread()
    for i, (name, args) in enumerate([("mac_notes_search", {"query": "시험"}), ("mac_note_read", {"id": "p3"}),
                                      ("mac_files_search", {"query": "3과"}), ("mac_file_read", {"path": "문서/시험지/3과 본문.txt"}),
                                      ("mac_file_read", {"path": "문서/시험지/3과 본문.txt"})]):
        out, ui = call(name, args, tid, call_id=f"c{i}")
        assert out["status"] == "ok" and ui["type"] == "tool" and ui["tier"] == "T0", (name, out)     # 두 번째 파일에도 카드가 뜨지 않는다
    th = db.one("select tainted, tainted_by_mac_only from threads where id=:t", t=tid)
    assert th == {"tainted": True, "tainted_by_mac_only": True}
    # 맥에서 읽은 것도 믿지 않는 내용이다: 남에게 닿는 행동은 지금의 규칙대로 한 단계 올라간다
    out, ui = call("calendar_invite", {"summary": "저녁", "start": "2030-01-02T18:00:00+09:00", "end": "2030-01-02T19:00:00+09:00", "attendees": ["a@example.com"]},
                   tid, tainted=True, call_id="c9")
    assert ui["approval"]["tier"] == "T3"


@pytest.mark.parametrize("name,args", [("mac_files_search", {"query": "3과"}), ("mac_file_read", {"path": "문서/시험지/3과 본문.txt"}),
                                       ("mac_notes_search", {"query": "시험"}), ("mac_note_read", {"id": "p3"})])
def test_a_talk_that_read_the_web_asks_before_touching_the_mac(mac, name, args):
    tid = new_thread()
    gateway.mark_tainted(tid)                                                                        # 웹에서 읽었거나 채팅에 자료를 보냈다
    out, ui = call(name, args, tid, tainted=True)
    assert out["status"] == "approval_required" and ui["type"] == "approval" and ui["approval"]["tier"] == "T2"
    assert mac.seen == []                                                                            # 승인 전에는 맥에 시키지 않는다


def test_outside_content_after_a_mac_read_brings_the_card_back(mac):
    tid = new_thread()
    assert call("mac_note_read", {"id": "p3"}, tid)[1]["tier"] == "T0"
    gateway.mark_tainted(tid)                                                                        # 그 뒤에 웹을 읽었다
    assert db.one("select tainted_by_mac_only from threads where id=:t", t=tid)["tainted_by_mac_only"] is False
    assert call("mac_note_read", {"id": "p3"}, tid, tainted=True, call_id="c2")[0]["status"] == "approval_required"
    # 거꾸로: 바깥 내용이 먼저 들어온 대화는 맥에서 읽어도 바깥 내용이 든 대화로 남는다
    other = new_thread()
    gateway.mark_tainted(other)
    gateway.mark_tainted(other, "mac")
    assert db.one("select tainted_by_mac_only from threads where id=:t", t=other)["tainted_by_mac_only"] is False


def test_an_approved_read_runs_on_the_mac_and_the_talk_goes_on(mac, clean):
    from app import workflows
    from app.llm import LLMResult
    from tests.conftest import wait_for

    tid = new_thread()
    db.q("insert into messages (thread_id, role, content) values (:t,'user','메모에 적어 둔 시험 범위 알려 줘')", t=tid)
    gateway.mark_tainted(tid)
    out, _ = call("mac_note_read", {"id": "p3"}, tid, tainted=True)
    clean.script = [LLMResult("시험 범위는 3과부터 5과까지예요.", [])]
    workflows.approve(out["approval_id"])
    wait_for(lambda: db.one("select status from approvals where id=:i", i=out["approval_id"])["status"] == "done")
    assert mac.seen[-1]["op"] == "notes.read"
    wait_for(lambda: db.one("select 1 as x from messages where thread_id=:t and role='assistant' and content like '%3과부터 5과%'", t=tid))      # 승인한 결과로 대화가 이어진다
