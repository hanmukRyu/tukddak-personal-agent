"""Regression coverage for PR #14's privacy, feedback and eligibility boundaries."""

from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from threading import Event

import pytest

from app import db, generation, memory, starter, vault
from tests.test_starters import cand, clock, items, known_teacher, pick_from, todo, turn_on  # noqa: F401 (on: fixture)


@pytest.mark.parametrize("forget", ["source", "used", "exact", "request_thread"])
def test_forget_removes_thread_derived_suggestions_and_snapshots(on, forget):
    known_teacher()
    marker = "오렌지마커"
    tid = db.one("insert into threads(user_id,title,summary) values(:u,'대화',:s) returning id", u=db.uid(), s=marker)["id"]
    if forget in ("source", "used"):
        mid = memory.remember(marker, "fact", "user_said", tid if forget == "source" else None)["id"]
        if forget == "used":
            db.q("""insert into messages(thread_id,role,content,meta) values(:t,'assistant',:m,cast(:x as jsonb))""",
                 t=tid, m=marker, x=db.jsonb({"used_memories": [{"id": mid}]}))
    c = cand("prepare", f"{marker} 준비물 목록 정리해 줘", [f"talk:{tid}"], key=f"prepare:{marker}")
    assert pick_from(on.fake, [c])["kept"] == 1
    vid = starter.seen([items(on.client)[0]["id"]])
    assert vid is not None
    if forget in ("source", "used"):
        assert on.client.delete(f"/api/memories/{mid}").json()["ok"]
    else:
        memory.forget([], "개인 정보", tid if forget == "request_thread" else None,
                      exact_terms=[marker] if forget == "exact" else None)
    assert marker not in on.client.get("/api/starters").text
    assert marker not in on.client.get("/api/starters/why").text
    assert db.q("select 1 from starters where user_id=:u and source <> 'intro'", u=db.uid()) == []
    assert db.q("select 1 from starter_views where user_id=:u", u=db.uid()) == []


def test_older_card_cannot_restore_deleted_content(on):
    known_teacher()
    marker = "레몬마커"
    mid = memory.remember(marker, "fact", "user_said", None)["id"]
    db.q("""insert into proactive_cards(user_id,category,title,body,score,dedupe_key,suggested_prompt,starter_revision)
            values(:u,'preparation',:m,:m,0.9,'marker',:p,:r)""", u=db.uid(), m=marker, p=f"{marker} 준비물 목록 정리해 줘",
         r=starter.privacy_state()["starter_revision"])
    assert pick_from(on.fake, [])["kept"] == 1
    assert on.client.delete(f"/api/memories/{mid}").json()["ok"]
    pick_from(on.fake, [])
    assert marker not in on.client.get("/api/starters/why").text


def test_deletion_during_model_call_rejects_stale_publish(on, monkeypatch):
    known_teacher()
    ref = todo("레몬마커 자료를 정리한다")
    mid = int(ref[4:])
    c = cand("prepare", "레몬마커 자료 준비물 정리해 줘", [ref])

    def ask(*_):
        assert on.client.delete(f"/api/memories/{mid}").json()["ok"]
        return [c]

    monkeypatch.setattr(starter, "_ask", ask)
    starter.run("test")
    assert "레몬마커" not in on.client.get("/api/starters/why").text
    assert db.q("select 1 from starters where basis @> cast(:r as jsonb)", r=db.jsonb([ref])) == []


def test_publish_and_delete_are_serialized_at_database_write(on, monkeypatch):
    known_teacher()
    ref = todo("저녁 자료 마감 준비")
    c = cand("deadline", "저녁 자료 마감할 시간 찾아 줘", [ref])
    ready, resume, deleting, deleted = Event(), Event(), Event(), Event()
    query = db.q

    def pause_before_write(sql, **params):
        if sql.startswith("insert into starters") and params.get("x") == c["text"]:
            ready.set()
            assert resume.wait(5)
        return query(sql, **params)

    def delete():
        deleting.set()
        assert memory.hard_delete(int(ref[4:]))
        deleted.set()

    monkeypatch.setattr(db, "q", pause_before_write)
    monkeypatch.setattr(starter, "_ask", lambda *_: [c])
    with ThreadPoolExecutor(2) as workers:
        publish = workers.submit(starter.run, "test")
        try:
            assert ready.wait(5)
            purge = workers.submit(delete)
            assert deleting.wait(5)
            assert not deleted.wait(0.25), "deletion passed a publisher holding the write boundary"
        finally:
            resume.set()
        publish.result(timeout=5)
        purge.result(timeout=5)
    assert db.q("select 1 from starters where basis @> cast(:r as jsonb)", r=db.jsonb([ref])) == []
    assert "저녁 자료" not in on.client.get("/api/starters/why").text


def test_memory_off_then_on_rejects_inflight_publish(on, monkeypatch):
    known_teacher()
    c = cand("deadline", "오늘 마감 시간 정리해 줘", [todo()])

    def ask(*_):
        for enabled in (False, True):
            assert on.client.put("/api/settings", json={"memory_enabled": enabled}).status_code == 200
        return [c]

    monkeypatch.setattr(starter, "_ask", ask)
    starter.run("test")
    assert db.q("select 1 from starter_runs") == []


def test_stopping_type_removes_existing_and_default_lines_even_without_refresh(on):
    t = todo()
    c = cand("schedule", "세특 초안 쓸 시간 찾아 줘", [t])
    assert pick_from(on.fake, [c])["kept"] == 1
    card = db.one("""insert into proactive_cards(user_id,category,title,body,score,dedupe_key)
                     values(:u,'schedule_conflict','다른 일정','겹친 일정',0.8,'sched') returning id""", u=db.uid())
    assert any(i["type"] == "schedule" for i in items(on.client))
    assert on.client.post(f"/api/cards/{card['id']}/stop").status_code == 200
    assert all(i["type"] != "schedule" for i in items(on.client))
    on.client.put("/api/settings", json={"memory_enabled": False})
    assert all(i["type"] != "schedule" for i in items(on.client))


def test_open_second_day_view_is_not_counted_until_ten_minutes(on):
    known_teacher()
    t = todo(days=30)
    c = cand("deadline", "마감 자료 일정 찾아 줘", [t])
    pick_from(on.fake, [c])
    sid = items(on.client)[0]["id"]
    assert starter.seen([sid]) is not None
    clock(1)
    assert starter.seen([sid]) is not None
    assert items(on.client)[0]["id"] == sid
    clock(1 + 11 / 1440)
    assert items(on.client) == []
    assert db.one("select status from starters where id=:i", i=sid)["status"] == "worn"


def test_returning_suggestion_ignores_views_from_previous_cooldown(on):
    known_teacher()
    c = cand("deadline", "마감 자료 일정 찾아 줘", [todo(days=90)])
    pick_from(on.fake, [c])
    sid = items(on.client)[0]["id"]
    starter.seen([sid])
    clock(1)
    starter.seen([sid])
    clock(1 + 11 / 1440)
    items(on.client)
    clock(20)
    assert pick_from(on.fake, [c])["kept"] == 1
    assert db.one("select score from starters where status='ready' and source='agent'")["score"] == pytest.approx(0.9)
    assert starter.run("test")["why"] == "same"
    assert items(on.client)


def test_changed_weight_rejudges_cached_text_without_model(on):
    known_teacher()
    c = cand("deadline", "마감 자료 일정 찾아 줘", [todo()], value=0.68)
    assert pick_from(on.fake, [c])["kept"] == 0
    calls = len(on.fake.seen_json_inputs)
    assert starter.first_message("마감 일정을 봐 줘") == "typed_other"
    assert starter.run("typed")["kept"] == 1
    assert items(on.client)[0]["text"] == c["text"]
    assert len(on.fake.seen_json_inputs) == calls


@pytest.mark.parametrize("text", ["영어 말하기 28명 채점할 시간 잡아 줘", "학부모에게 이메일을 발송해 줘", "동형모의고사 만들어 줘",
                                  "학교에 전화 좀 걸어 줘", "학부모에게 메일을 써서 보내 줘", "학부모에게 카카오톡 메시지를 보내 줘"])
def test_candidate_rejects_unsupported_requests_or_uncited_numbers(on, text):
    known_teacher()
    ref = todo("영어 말하기 채점 마감")
    todo("관계없는 조사에 28명이 있다")
    assert pick_from(on.fake, [cand("deadline", text, [ref])])["kept"] == 0


def test_material_thresholds_and_intro_honor_exemption_and_workbook_minimum(on, monkeypatch):
    monkeypatch.setattr(vault, "connected", lambda: True)
    ctx = {"balance": 5, "exempt": False}
    monkeypatch.setattr(generation, "proactive_context", lambda **_: ctx)
    assert starter.run("test", force=True)["ran"]
    assert "workbook" in starter.why()["last_run"]["blocked"]
    assert all(i["type"] != "workbook" for i in items(on.client))
    ctx.update(balance=0, exempt=True)
    assert starter.run("test", force=True)["ran"]
    assert not ({"variant", "workbook"} & starter.why()["last_run"]["blocked"].keys())


def test_seen_merges_later_visible_buttons_with_no_raw_key(on):
    known_teacher()
    t = todo()
    pick_from(on.fake, [cand("deadline", "마감 일정 찾아 줘", [t], key="private:marigold"),
                        cand("schedule", "이번 주 빈 시간 알려 줘", [t])])
    sids = [i["id"] for i in items(on.client)]
    v = on.client.post("/api/starters/seen", json={"ids": sids[:1]}).json()["view"]
    assert v is not None
    assert on.client.post("/api/starters/seen", json={"ids": sids[1:], "view": v}).json()["view"] == v
    assert on.client.post("/api/starters/seen", json={"ids": sids[:1], "view": v}).json()["view"] == v
    row, = db.q("select shown from starter_views")
    assert {s["id"] for s in row["shown"]} == set(sids)
    assert all("key" not in s for s in row["shown"])
    assert on.client.post("/api/starters/seen", json={"ids": sids, "view": 123456}).json()["view"] is None
    clock(11 / 1440)
    next_view = on.client.post("/api/starters/seen", json={"ids": sids[1:], "view": v}).json()["view"]
    assert next_view is not None and next_view != v
    assert [s["id"] for s in db.one("select shown from starter_views where id=:i", i=next_view)["shown"]] == [sids[1]]


def test_proactive_work_that_started_before_forget_cannot_seed_starters(on):
    from app import workflows

    known_teacher()
    marker = "로즈마커"
    mid = memory.remember(marker, "fact", "user_said", None)["id"]
    data = workflows._gather_proactive()
    assert marker in data["memories"]
    assert on.client.delete(f"/api/memories/{mid}").json()["ok"]
    card = {"category": "preparation", "title": marker, "body": marker, "suggested_prompt": f"{marker} 준비물 정리해 줘",
            "score": 0.9, "dedupe_key": marker}
    assert workflows._store_cards([card], data["_starter_revision"]) == 1
    assert pick_from(on.fake, [])["kept"] == 0
    assert marker not in on.client.get("/api/starters/why").text


def test_forgetting_does_not_revoke_another_teachers_suggestions(on):
    with db.acting_as("another-teacher"):
        db.ensure_user("another-teacher")
        known_teacher()
        c = cand("deadline", "마감 자료 일정 찾아 줘", [todo()])
        assert pick_from(on.fake, [c])["kept"] == 1
        another = starter.serve()["items"][0]
        assert starter.seen([another["id"]]) is not None
    assert memory.hard_delete(int(todo()[4:]))
    with db.acting_as("another-teacher"):
        assert starter.serve()["items"][0] == another
        assert db.one("select 1 from starter_views where user_id=:u", u=db.uid())


def test_spawn_does_not_inherit_parent_transaction_connection():
    data = {}
    key = "starter-uncommitted-example"
    with db.transaction():
        db.kv_set(key, 42)
        worker = db.spawn(lambda: data.update(thread_value=db.kv_get(key)), "test-starter-tx")
        worker.join(timeout=5)
        assert not worker.is_alive()
        assert data == {"thread_value": None}
        assert db.kv_get(key) == 42
    assert db.kv_get(key) == 42


def test_schema_removes_unverified_legacy_derivations_once(on):
    marker = "오래된 마커"
    row = db.one("""insert into starters(user_id,batch,type,text,key,created_at)
                   values(:u,'legacy','goal',:m,:m,:n) returning id""", u=db.uid(), m=marker, n=db.now())
    db.q("""insert into starter_runs(user_id,batch,reason,fingerprint,candidates,created_at)
            values(:u,'legacy','test','legacy',cast(:m as jsonb),:n)""",
         u=db.uid(), m=db.jsonb([{"text": marker, "reason": marker}]), n=db.now())
    db.q("""insert into starter_views(user_id,shown,seen_at) values(:u,cast(:s as jsonb),:n)""",
         u=db.uid(), s=db.jsonb([{"id": row["id"], "source": "agent", "type": "goal", "key": marker}]), n=db.now())
    db.q("""insert into proactive_cards(user_id,category,title,body,score,dedupe_key,suggested_prompt)
            values(:u,'goal',:m,:m,0.9,'legacy',:p)""", u=db.uid(), m=marker, p=f"{marker} 준비해 줘")
    db.ukv_set("starter:ran", {"at": 1})
    db.init_schema()
    assert db.q("select 1 from starter_runs") == []
    assert db.q("select 1 from starters where batch='legacy'") == []
    assert db.ukv_get("starter:ran") is None
    assert db.one("select shown from starter_views")["shown"] == [{"id": row["id"], "source": "agent", "type": "goal"}]
    assert db.one("select title, starter_revision from proactive_cards") == {"title": marker, "starter_revision": -1}

    known_teacher()
    c = cand("deadline", "마감 자료 일정 찾아 줘", [todo()])
    assert pick_from(on.fake, [c])["kept"] == 1
    db.init_schema()
    assert [i["text"] for i in items(on.client)] == [c["text"]]


@pytest.mark.parametrize("act", ["reply", "leave"])
def test_late_button_has_its_own_ten_minute_window(on, monkeypatch, act):
    known_teacher()
    monkeypatch.setattr(starter, "request", lambda *_: None)
    now = db.now()
    elapsed = timedelta(0)
    monkeypatch.setattr(db, "now", lambda: now + elapsed)
    t = todo()
    pick_from(on.fake, [cand("deadline", "마감 일정 찾아 줘", [t]), cand("schedule", "이번 주 빈 시간 알려 줘", [t])])
    ids = {s["type"]: s["id"] for s in items(on.client)}
    vid = starter.seen([ids["deadline"]])
    elapsed = timedelta(minutes=9, seconds=59)
    assert starter.seen([ids["schedule"]], vid) == vid
    elapsed = timedelta(minutes=10, seconds=1)
    assert starter.seen([ids["schedule"]], vid) == vid
    views = starter._views()
    scores = starter.standing(views, db.now())
    assert scores["deadline"]["passes"] == 1
    assert scores["schedule"]["passes"] == 0
    assert len(starter._recent_misses(views, db.now())) == 1
    if act == "reply":
        assert starter.first_message("캘린더 빈 시간 찾아 줘", view=vid) == "typed_same"
        assert db.one("select outcome from starter_views where id=:i", i=vid)["outcome"] == "typed_same"
    else:
        elapsed = timedelta(minutes=19, seconds=59)
        assert starter.standing(views, db.now())["schedule"]["passes"] == 1
        assert len(starter._recent_misses(views, db.now())) == 2
    row = db.one("select shown from starter_views where id=:i", i=vid)
    assert row["shown"][1]["seen_at"] == (now + timedelta(minutes=9, seconds=59)).isoformat()


def test_revoked_card_dedupe_key_is_not_sent_to_proactive_model(on):
    from app import workflows

    marker = "보라마커"
    mid = memory.remember(marker, "fact", "user_said", None)["id"]

    def store(key):
        return workflows._store_cards([{"category": "preparation", "title": key, "body": key, "score": 0.9,
                                        "dedupe_key": key, "suggested_prompt": None}], starter.privacy_state()["starter_revision"])

    assert store(marker) == 1
    assert marker in workflows._gather_proactive()["recent_keys"]
    assert memory.hard_delete(mid)
    assert store("현재 범위") == 1
    assert workflows._gather_proactive()["recent_keys"] == ["현재 범위"]


def test_pick_during_model_call_prevents_duplicate_publication(on, monkeypatch):
    known_teacher()
    c = cand("deadline", "다음 주 업무 마감 일정 찾아 줘", [todo()])
    assert pick_from(on.fake, [c])["kept"] == 1
    sid = items(on.client)[0]["id"]
    vid = starter.seen([sid])
    monkeypatch.setattr(starter, "request", lambda *_: None)
    paused, completed = Event(), Event()

    def ask(*_):
        paused.set()
        assert completed.wait(5)
        return [c]

    monkeypatch.setattr(starter, "_ask", ask)
    with ThreadPoolExecutor(1) as pool:
        pending = pool.submit(starter.run, "test", True)
        assert paused.wait(5)
        try:
            assert starter.first_message(c["text"], view=vid, picked=sid) == "picked"
        finally:
            completed.set()
        result = pending.result(5)
    assert db.q("select status from starters where text=:s", s=c["text"]) == [{"status": "picked"}]
    assert result["why"] == "feedback_changed" and result["again"]
