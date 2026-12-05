"""뚝딱 담당: 로그인하면 선생님의 뚝딱 사용 기록을 뒤에서 정리해 기억해 둔다. 뚝딱은 흉내 서버(evals/tukddak_stub.py)가 맡는다."""

import dataclasses
import json
import uuid
from types import SimpleNamespace

import pytest
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient

from app import auth, db, generation, main, memory, steward, vault, workflows
from app.llm import LLMResult, ToolCall
from evals.tukddak_stub import NEWBIE, OTHER, TEACHER, VET_A, VET_SOURCE, VETERAN, serve
from tests.conftest import wait_for

FACTS = {      # 흉내 서버의 veteran 기록(_history)에서 손으로 센 값
    "usage:schools": "뚝딱에서 주로 한빛고등학교 2학년(8개), 한빛고등학교 1학년(3개) 자료를 만든다. 지금까지 만든 변형문제와 워크북은 11개다.",
    "usage:mix": "만든 자료는 변형문제 9개, 워크북 2개다.",
    "usage:types:한빛고등학교_2": "한빛고등학교 2학년 변형문제는 빈칸 추론 › 낱말 40%, 어법 › 밑줄 판별(틀린 것) 30%, 글의 순서 › 세 단락 15%, 문장 삽입 15% 순으로 많이 만든다(문항 120개 기준).",
    "usage:style:한빛고등학교_2": "한빛고등학교 2학년 변형문제는 난이도 '중'이 80%, 지문은 그대로 두는 편(100%), 재료는 모의고사 75%·부교재와 등록 지문 25%다.",
    "usage:workbook:한빛고등학교_2": "한빛고등학교 2학년 워크북은 단어장, 빈칸 채우기 유형으로 만든다.",
    "usage:types:한빛고등학교_1": "한빛고등학교 1학년 변형문제는 글의 주제 50%, 글의 제목 50% 순으로 많이 만든다(문항 30개 기준).",
    "usage:style:한빛고등학교_1": "한빛고등학교 1학년 변형문제는 난이도 '하'가 100%, 지문은 많이 바꿔 쓰는 편(100%), 재료는 모두 부교재·등록 지문이다.",
    "usage:size": "변형문제는 한 번에 보통 20문항을 만든다.",
    "usage:rhythm": "자료는 주로 일요일 저녁(18~22시)에 만든다(작업 11건 중 7건이 일요일).",
    "usage:layout": "출력은 A4 2단, 글자 크기 10, 표지 없음, 어휘·출처·정답지 표시로 쓴다.",
    "usage:credits": "최근 30일 동안 자료를 만드는 데 1,785크레딧을 썼다(차감 6번).",
}
CARD = {      # 선생님께 보이는 카드의 값. 위 문장에 있는 숫자 그대로다
    "made": 11, "schools": [["한빛고등학교 2학년", 8], ["한빛고등학교 1학년", 3]], "kinds": [["변형문제", 9], ["워크북", 2]],
    "folders": [
        {"label": "한빛고등학교 2학년", "items": 120,
         "types": [["빈칸 추론 › 낱말", 40], ["어법 › 밑줄 판별(틀린 것)", 30], ["글의 순서 › 세 단락", 15], ["문장 삽입", 15]],
         "difficulty": ["중", 80], "level": {"short": "그대로", "word": "그대로 두는 편", "share": 100},
         "source": "모의고사 75% · 부교재와 등록 지문 25%", "workbook": ["단어장", "빈칸 채우기"]},
        {"label": "한빛고등학교 1학년", "items": 30, "types": [["글의 주제", 50], ["글의 제목", 50]],
         "difficulty": ["하", 100], "level": {"short": "많이 바꿈", "word": "많이 바꿔 쓰는 편", "share": 100}, "source": "모두 부교재·등록 지문"},
    ],
    "later": [], "size": {"variant": 20, "workbook": None}, "rhythm": {"day": "일요일", "band": "저녁", "hours": "18~22시", "total": 11, "on": 7},
    "layout": ["A4", "2단", "글자 크기 10", "표지 없음", "어휘·출처·정답지 표시"],
}
VET_REFS = [f"ext:{VET_SOURCE}:{i}" for i in range(4)]


@pytest.fixture
def tk(monkeypatch, clean):
    server, world = serve(0)
    monkeypatch.setattr(steward, "ENABLED", True)
    monkeypatch.setattr(auth.cfg, "required", True)
    monkeypatch.setattr(auth.cfg, "supabase_url", f"http://127.0.0.1:{server.server_address[1]}")
    monkeypatch.setattr(auth.cfg, "supabase_key", "stub-key")
    monkeypatch.setattr(auth.cfg, "allowed_emails", ())
    monkeypatch.setattr(vault, "settings", dataclasses.replace(vault.settings, token_key=Fernet.generate_key().decode(), tukddak_dev_token=None))
    monkeypatch.setattr(generation, "POLL_SEC", 0.1)
    monkeypatch.setattr(generation, "REFUND_WAIT_SEC", 1)

    def login(user: str) -> TestClient:
        c, s = TestClient(main.app), world.issue(user)
        assert c.post("/api/auth/session", json={"access_token": s["access_token"], "refresh_token": s["refresh_token"]}).status_code == 200
        return c

    yield SimpleNamespace(world=world, fake=clean, login=login)
    wait_for(lambda: not db.q("select 1 as x from tasks where status in ('queued','running')"), timeout=20)
    server.shutdown()


def analyzed(c: TestClient, state: str = "history") -> dict:
    return wait_for(lambda: (u := c.get("/api/usage").json())["state"] == state and u, timeout=20)


def usage_memories(c: TestClient) -> dict[str, dict]:
    return {m["meta"]["usage_key"]: m for m in c.get("/api/memories").json() if m["provenance"] == "usage"}


def rerun(user: str, reason: str = "manual") -> dict:
    with db.acting_as(user):
        return steward.run(reason, force=True)


def say(client: TestClient, text: str, thread_id: int | None = None) -> list[dict]:
    # thread_id 를 주지 않으면 새 이야기로 시작한다(이 파일은 구간을 직접 정한다. 구간을 가리는 일은 test_single_chat.py 가 본다)
    r = client.post("/api/chat", json={"text": text, "thread_id": thread_id, "route": "auto" if thread_id else "new"})
    assert r.status_code == 200, r.text
    return [json.loads(line[6:]) for line in r.text.splitlines() if line.startswith("data: ")]


# ---------------------------------------------------------------- 기록이 있는 선생님

def test_login_analyzes_in_the_background_and_remembers_what_the_records_say(tk):
    c = tk.login(VETERAN)
    assert analyzed(c)["facts"] == len(FACTS)
    got = usage_memories(c)
    assert {k: m["content"] for k, m in got.items()} == FACTS            # 숫자는 모두 뚝딱 기록에서 계산한 그대로다
    assert all(m["kind"] == "preference" and m["provenance"] == "usage" for m in got.values())
    # 선생님께는 한 번 정리해 알린다
    threads = wait_for(lambda: c.get("/api/threads").json())
    assert [t["title"] for t in threads] == ["뚝딱 사용 기록 정리"]
    msg = c.get(f"/api/threads/{threads[0]['id']}/messages").json()[0]
    assert msg["role"] == "assistant" and msg["meta"]["kind"] == "usage_summary" and msg["content"].startswith("선생님, 뚝딱에서 자료를 만드신 기록을 정리해 뒀어요.")
    assert "- 자료는 주로 일요일 저녁(18~22시)에 만드셨어요(작업 11건 중 7건이 일요일)." in msg["content"] and "'나 > 기억'에서 고치거나 지우시면 돼요" in msg["content"]
    note = [n for n in c.get("/api/notifications").json() if n["kind"] == "usage"]
    assert len(note) == 1 and note[0]["ref"]["thread_id"] == threads[0]["id"]
    # 뚝딱에는 읽기만 했다
    assert all(m == "GET" or p.endswith(("/credit-balance", "/data-query", "/auth/v1/token")) for m, p, _ in tk.world.requests), [x[:2] for x in tk.world.requests if x[0] != "GET"]


def test_the_summary_is_a_card_whose_numbers_are_the_computed_ones(tk):
    c = tk.login(VETERAN)
    analyzed(c)
    tid = wait_for(lambda: c.get("/api/threads").json())[0]["id"]
    msg = c.get(f"/api/threads/{tid}/messages").json()[0]
    card = msg["meta"]["card"]
    assert card.pop("v") == 1 and "'나 > 기억'에서 고치거나 지우시면 돼요" in card.pop("closing")
    assert card == CARD                                                   # 카드의 값은 계산한 값 그대로다
    assert not tk.fake.seen_json_inputs                                    # 알리는 글과 카드를 만드는 데 모델을 쓰지 않는다
    # 카드의 숫자는 하나도 빠짐없이 계산한 사실의 문장에 있다. 크레딧은 카드에 넣지 않는다
    with db.acting_as(VETERAN):
        data = steward.profile()["data"]
    said = steward._numbers(" ".join(f["say"] for f in data["facts"]))
    assert steward._numbers(json.dumps(card, ensure_ascii=False)) <= said and "1785" in said and "1785" not in json.dumps(card)
    # 글은 계산해 둔 문장을 그대로 늘어놓은 것이다(대화 기록으로 남고, 카드를 그리지 못하는 화면이 대신 보인다)
    lines = [x[2:] for x in msg["content"].splitlines() if x.startswith("- ")]
    assert lines and set(lines) <= {f["say"] for f in data["facts"]}


def test_a_card_with_a_number_the_records_do_not_say_is_dropped(tk):
    c = tk.login(VETERAN)
    analyzed(c)
    with db.acting_as(VETERAN):
        data = steward.profile()["data"]
    assert steward.summary_card(data)["made"] == 11
    wrong = {**data, "card": {**data["card"], "made": 250}}               # 계산을 고치다가 문장과 카드가 어긋났다
    assert steward.summary_card(wrong) is None                            # 근거 없는 숫자가 든 카드는 버리고 글만 보낸다
    assert steward.summary_card({**data, "card": None}) is None           # 카드 값이 없는 예전 정리도 글만 보낸다


def test_a_teacher_with_few_records_gets_a_card_without_what_cannot_be_said_yet():
    def sheet(i, kind):
        return {"id": f"s{i}", "project_id": "p1", "type": kind, "created_at": f"2026-11-0{i}T10:00:00Z", "section_types": ["vocabulary"] if kind == "workbook" else None}

    raw = {"projects": [{"id": "p1", "school": "한빛고등학교", "grade": 2}], "sheets": [sheet(1, "variation"), sheet(2, "variation"), sheet(3, "workbook"), sheet(4, "workbook")],
           "items": [], "tasks": [], "ledger": [], "layouts": [], "sources": []}
    data = steward.analyze(raw)
    card = steward.summary_card(data)
    assert data["state"] == "history" and card["made"] == 4 and card["kinds"] == [["변형문제", 2], ["워크북", 2]]
    assert card["schools"] == [["한빛고등학교 2학년", 4]]
    # 문항이 모자라 유형과 난이도가 없고, 작업이 적어 요일과 한 번에 만드는 양이 없다. 없는 칸은 만들지 않고 무엇이 빠졌는지만 적는다
    assert "rhythm" not in card and "size" not in card and "layout" not in card
    assert card["later"] == ["유형과 난이도", "한 번에 만드시는 양", "주로 만드시는 요일"]
    assert all("types" not in f and "difficulty" not in f for f in card["folders"])


def test_logging_in_again_does_not_pile_up_and_new_records_update_the_same_lines(tk):
    c = tk.login(VETERAN)
    analyzed(c)
    before = usage_memories(c)
    c2 = tk.login(VETERAN)                                               # 다른 기기에서 다시 로그인
    with db.acting_as(VETERAN):
        assert steward.run("login") == {"ran": False, "why": "same"}       # 기록이 그대로면 다시 읽지 않는다
    assert usage_memories(c2) == before and len(c2.get("/api/threads").json()) == 1 and len(c2.get("/api/memories").json()) == len(FACTS)
    # 뚝딱에서 자료를 하나 더 만들었다(수요일 오전, 2학년 변형문제 30문항)
    sid = str(uuid.uuid4())
    tk.world.worksheet_sheets.append({"id": sid, "project_id": VET_A, "title": "변형 문제 7", "type": None, "deleted_at": None, "created_at": "2026-12-02T01:00:00Z"})
    tk.world.worksheet_sheet_items += [{"id": str(uuid.uuid4()), "sheet_id": sid, "question_type_id": 12, "difficulty": 3, "transform_type": "v1",
                                        "source_year": 2026, "source_month": 9, "source_grade": 2} for _ in range(30)]
    tk.world.background_tasks.append({"id": str(uuid.uuid4()), "user_id": VETERAN, "task_type": "VARIATION_VARIANT", "task_name": "변형 문제 7", "status": "done",
                                      "total_count": 30, "completed_count": 30, "failed_count": 0, "deleted_at": None, "created_at": "2026-12-02T01:00:00Z", "metadata": {}})
    with db.acting_as(VETERAN):
        out = steward.run("login")
    assert out["ran"] and out["announced"] is False                       # 고치기만 하고 다시 알리지는 않는다
    after = usage_memories(c)
    assert {k: m["id"] for k, m in after.items()} == {k: m["id"] for k, m in before.items()}      # 같은 줄을 고쳤다
    assert after["usage:schools"]["content"].startswith("뚝딱에서 주로 한빛고등학교 2학년(9개), 한빛고등학교 1학년(3개)")
    assert "빈칸 추론 › 낱말 52%" in after["usage:types:한빛고등학교_2"]["content"] and "(문항 150개 기준)" in after["usage:types:한빛고등학교_2"]["content"]
    assert after["usage:rhythm"]["content"] == "자료는 주로 일요일 저녁(18~22시)에 만든다(작업 12건 중 7건이 일요일)."
    assert len(c.get("/api/threads").json()) == 1 and len(c.get("/api/memories?include_invalid=true").json()) == len(FACTS)


def test_what_the_teacher_deleted_or_rewrote_is_not_brought_back(tk):
    c = tk.login(VETERAN)
    analyzed(c)
    mem = usage_memories(c)
    assert c.delete(f"/api/memories/{mem['usage:rhythm']['id']}").json() == {"ok": True}
    edited = c.patch(f"/api/memories/{mem['usage:types:한빛고등학교_2']['id']}", json={"content": "한빛고 2학년은 이제 서술형 위주로 만든다"}).json()
    assert rerun(VETERAN)["ran"]
    now = usage_memories(c)
    assert "usage:rhythm" not in now and "usage:types:한빛고등학교_2" not in now and len(now) == len(FACTS) - 2
    kept = [m for m in c.get("/api/memories").json() if m["id"] == edited["id"]][0]
    assert kept["content"] == "한빛고 2학년은 이제 서술형 위주로 만든다" and kept["provenance"] == "user_edited"
    with db.acting_as(VETERAN):
        d = steward.defaults("한빛고등학교_2")
        assert "type_ids" not in d and d["difficulty"] == "중"           # 고친 항목(유형)은 만들기의 기본값으로도 쓰지 않는다. 다른 항목은 그대로
        assert steward.habits()["usual_time"] is None and steward.habits()["usual_variant_count"] == 20


def test_with_memory_off_nothing_is_analyzed_or_stored(tk):
    db.ensure_user(VETERAN)
    db.q("update settings set memory_enabled=false where user_id=:u", u=VETERAN)
    c = tk.login(VETERAN)
    with db.acting_as(VETERAN):
        assert steward.run("login") == {"ran": False, "why": "off"}
        assert steward.defaults("한빛고등학교_2") == {} and steward.habits() is None
    assert c.get("/api/usage").json() == {"state": None} and c.get("/api/memories").json() == [] and c.get("/api/threads").json() == []
    assert not [x for x in tk.world.requests if "worksheet_sheets" in x[1]]


def test_one_teachers_analysis_is_not_visible_to_another(tk):
    v, other = tk.login(VETERAN), tk.login(OTHER)
    analyzed(v)
    analyzed(other, "no_sheets")
    assert usage_memories(other) == {} and all("한빛" not in json.dumps(x, ensure_ascii=False) for x in (
        other.get("/api/memories").json(), other.get("/api/threads").json(), other.get("/api/notifications").json()))
    with db.acting_as(OTHER):
        assert steward.habits() is None and "한빛" not in memory.context_block()[0]
    with db.acting_as(VETERAN):
        block, ids = memory.context_block()
    assert "## 뚝딱 사용 습관" in block and FACTS["usage:size"] in block and len(ids) == len(FACTS)


def test_when_tukddak_cannot_be_read_login_and_chat_still_work(tk):
    tk.world.rest_down = True
    c = tk.login(VETERAN)
    with db.acting_as(VETERAN):
        assert steward.run("login")["why"] == "unreadable"
    tk.fake.script = [LLMResult("안녕하세요, 선생님.")]
    assert say(c, "안녕")[-1]["type"] == "done" and c.get("/api/usage").json() == {"state": None} and c.get("/api/memories").json() == []
    tk.world.rest_down = False                                            # 다음 기회에는 정리된다
    assert rerun(VETERAN)["state"] == "history"


# ---------------------------------------------------------------- 정리한 것이 쓰이는 곳

def test_a_bare_request_is_planned_the_way_this_school_usually_makes_it(tk):
    c = tk.login(VETERAN)
    analyzed(c)
    tk.fake.script = [LLMResult("", [ToolCall("", "tukddak_generate", {"kind": "variant", "refs": VET_REFS})]), LLMResult("평소처럼 잡았어요. 아래에서 확인해 주세요.")]
    events = say(c, "기말 지문으로 변형문제 만들어 줘")                    # 유형도 문항 수도 난이도도 말하지 않았다
    rows = dict(next(e["approval"] for e in events if e["type"] == "approval")["rows"])
    assert rows["넣을 곳"] == "한빛고등학교 2학년" and rows["자료"] == "변형문제 20문항" and rows["난이도"] == "중" and rows["지문"] == "그대로 (V1)"
    assert rows["유형"].split("\n") == ["빈칸 › 낱말 5", "어법 › 밑줄 판별(틀린 것) 5", "순서 › 세 단락 5 · 삽입 5"]
    told = json.loads(tk.fake.seen_inputs[-1][-1]["output"])["prepared"]   # 모델에게는 서버가 무엇을 어떤 근거로 채웠는지 알려 준다
    assert "유형은 이 학교에서 자주 쓰신 조합" in told and "문항 수는 평소 한 번에 만드시던 양(20문항)" in told
    with db.acting_as(VETERAN):
        wb = generation.plan({"kind": "workbook", "refs": VET_REFS[:2]})
        low = generation.plan({"kind": "variant", "refs": VET_REFS, "folder": "한빛고등학교_1"})
    assert [t["section"] for t in wb["types"]] == ["vocab_test", "fill_blank"] and wb["types_guessed"] == "이 학교에서 자주 쓰신 조합"
    assert (low["difficulty"], low["level"], [t["type_id"] for t in low["types"]]) == ("하", "V5", [6, 7])      # 1학년은 1학년대로


def test_the_guessed_count_never_exceeds_what_the_balance_can_pay_for(tk):
    c = tk.login(VETERAN)
    analyzed(c)
    tk.world.ledger.append({"id": "x", "user_id": VETERAN, "amount": -2200, "type": "use", "reference_id": None, "description": "다른 곳에서 씀"})      # 잔액 115
    with db.acting_as(VETERAN):
        p = generation.plan({"kind": "variant", "refs": VET_REFS})
    assert p["total"] == 7 and p["credits"] == 105 and p["balance_after"] == 10
    assert "평소에는 20문항인데" in p["count_guessed"] and "평소에는 20문항인데" in generation.brief_of(p)      # 잔액 때문에 줄였다고 알린다(평소처럼이 아니다)


def test_overlapping_or_interrupted_runs_do_not_leave_two_copies(tk):
    c = tk.login(VETERAN)
    analyzed(c)
    with db.acting_as(VETERAN):
        p = steward.profile()
        steward._sync_memories(p["data"]["facts"], {})                      # 겹쳐 돈 정리: 무엇을 적었는지 모르는 채로 한 번 더
        assert len(steward._active_usage_memories()) == 11
        db.q("update usage_profiles set issued='{}' where user_id=:u", u=VETERAN)      # 줄만 적고 끊긴 정리
    assert rerun(VETERAN)["ran"] and len(usage_memories(c)) == 11
    assert len([t for t in c.get("/api/threads").json() if t["kind"] == "usage"]) == 1          # 알림도 한 번뿐


def test_a_failed_announcement_is_made_at_the_next_chance(tk, monkeypatch):
    real, calls = steward._announce, []

    def flaky(data):
        calls.append(1)
        if len(calls) == 1:
            raise RuntimeError("알리다 끊겼다")
        return real(data)

    monkeypatch.setattr(steward, "_announce", flaky)
    c = tk.login(VETERAN)
    analyzed(c)
    assert not [t for t in c.get("/api/threads").json() if t["kind"] == "usage"]
    assert rerun(VETERAN, "login")["announced"]                           # 다음 로그인
    assert len([t for t in c.get("/api/threads").json() if t["kind"] == "usage"]) == 1
    assert len(usage_memories(c)) == 11


def test_the_time_band_is_only_said_when_it_is_clear_and_the_default_folder_is_the_recent_one(tk, monkeypatch):
    monkeypatch.setattr(steward, "RECENT_FOR_FOLDER", 3)
    c = tk.login(VETERAN)
    analyzed(c)
    with db.acting_as(VETERAN):
        raw = steward.collect()
        sundays = [t for t in raw["tasks"] if steward._kst(t["created_at"]).weekday() == 6]
        for i, t in enumerate(sundays):                                     # 일요일 작업 7건을 오전 2 · 오후 3 · 저녁 2 로 흩는다(한국 시간)
            t["created_at"] = t["created_at"][:11] + f"{(1, 4, 8, 12, 2, 5, 9)[i]:02d}" + t["created_at"][13:]
        latest = sorted((s for s in raw["sheets"] if s["project_id"] != VET_A), key=lambda s: s["created_at"])
        for s in raw["sheets"]:                                             # 요즘은 1학년 폴더에서만 만든다
            if s["project_id"] == VET_A:
                s["created_at"] = "2025-01-01T00:00:00Z"
        out = steward.analyze(raw)
    assert out["rhythm"]["band"] is None and out["rhythm"]["from_hour"] is None
    assert not any(b in next(f["text"] for f in out["facts"] if f["key"] == "usage:rhythm") for b in ("새벽", "오전", "오후", "저녁", "밤"))
    assert out["top_folders"][0] == "한빛고등학교_2" and out["recent_folder"] == "한빛고등학교_1" and latest


def test_suggestions_and_the_chat_are_given_the_habits(tk):
    c = tk.login(VETERAN)
    analyzed(c)
    tk.fake.json_responses.append({"cards": []})
    c.post("/api/cards/generate")
    given = wait_for(lambda: next((json.loads(x) for x in tk.fake.seen_json_inputs if '"habits"' in x), None))["tukddak"]["habits"]
    assert given["usual_time"]["weekday_name"] == "일요일" and given["usual_time"]["band"] == "저녁" and given["usual_variant_count"] == 20
    assert given["main_folders"] == ["한빛고등학교 2학년", "한빛고등학교 1학년"] and FACTS["usage:layout"] in given["notes"]
    tk.fake.script = [LLMResult("", [ToolCall("", "tukddak_habits", {})]), LLMResult("주로 일요일 저녁에 만드셨어요.")]
    say(c, "나 보통 언제 자료 만들어?")
    out = json.loads(tk.fake.seen_inputs[-1][-1]["output"])
    assert out["status"] == "ok" and out["defaults_by_folder"]["한빛고등학교 2학년"]["count"] == 20 and out["usual_time"]["share"] == 64


def test_after_making_something_here_the_record_is_updated_quietly(tk):
    tk.world.item_sec = 0.02
    c = tk.login(VETERAN)
    analyzed(c)
    tk.fake.script = [LLMResult("", [ToolCall("", "tukddak_generate", {"kind": "variant", "refs": VET_REFS, "count": 4})]), LLMResult("아래에서 확인해 주세요.")]
    card = next(e["approval"] for e in say(c, "기말 지문으로 변형문제 4문제 만들어 줘") if e["type"] == "approval")
    c.post(f"/api/approvals/{card['id']}/approve")
    wait_for(lambda: (t := c.get("/api/tasks").json()) and t[0]["status"] == "done", timeout=30)
    wait_for(lambda: usage_memories(c)["usage:schools"]["content"].startswith("뚝딱에서 주로 한빛고등학교 2학년(9개)"), timeout=20)
    assert [t["title"] for t in c.get("/api/threads").json()].count("뚝딱 사용 기록 정리") == 1      # 다시 알리지는 않는다
    assert len([n for n in c.get("/api/notifications").json() if n["kind"] == "usage"]) == 1


def test_reset_forgets_the_analysis_too(tk):
    c = tk.login(VETERAN)
    analyzed(c)
    assert c.post("/api/demo/reset", json={}).json()["ok"]
    assert c.get("/api/usage").json() == {"state": None} and c.get("/api/memories").json() == []
    with db.acting_as(VETERAN):
        assert steward.defaults("한빛고등학교_2") == {}


# ---------------------------------------------------------------- 기록이 거의 없는 선생님

HELLO = "선생님, 반가워요! 오늘부터 선생님 수업 준비를 옆에서 도울 조교"


def test_a_newcomer_is_greeted_warmly_and_not_asked_for_a_school_first(tk):
    c = tk.login(NEWBIE)
    assert analyzed(c, "no_folder")["facts"] == 0
    t = wait_for(lambda: c.get("/api/threads").json())[0]
    text = c.get(f"/api/threads/{t['id']}/messages").json()[0]["content"]
    assert t["title"] == "뚝딱의 첫인사" and text.startswith(HELLO) and "말로만 부탁해 주세요" in text and "가볍게 하나 만들어 보실래요?" in text
    assert not any(w in text for w in ("없어요", "등록", "학교", "학년", "PC"))      # 없는 것을 앞세우지 않고, 학교와 학년은 여기서 묻지 않는다
    assert c.get("/api/cards").json() == [] and c.get("/api/memories").json() == []       # 지어낸 습관도 없다
    assert not any(m in ("POST", "PATCH") and "/rest/v1/" in p for m, p, _ in tk.world.requests)      # 인사만 했다. 뚝딱에 쓴 것이 없다


def test_the_screen_is_told_when_the_first_hello_is_in_the_chat(tk):
    """화면의 첫 인사(자기소개)는 뚝딱 담당의 첫인사가 대화에 있으면 쓰지 않는다. 같은 소개를 두 번 하지 않게, 서버가 그 인사를 남겼는지 알려 준다."""
    c = tk.login(NEWBIE)
    analyzed(c, "no_folder")
    wait_for(lambda: c.get("/api/threads").json())
    assert c.get("/api/status").json()["usage"]["hello"] is True
    v = tk.login(VETERAN)                                                         # 사용 기록을 정리해 알린 것은 첫인사가 아니다
    analyzed(v)
    wait_for(lambda: v.get("/api/threads").json())
    assert v.get("/api/status").json()["usage"]["hello"] is False


def test_the_screen_is_told_to_wait_when_the_hello_is_still_to_come_on_a_later_login(tk, monkeypatch):
    """사용 기록은 정리해 뒀는데 첫인사를 아직 알리지 못한 선생님(알리다 실패했다): 다음 로그인에 그 인사가 온다. 화면이 먼저 제 소개를 쓰지 않게, 정리하는 중이라고 알린다."""
    c = tk.login(NEWBIE)
    analyzed(c, "no_folder")
    wait_for(lambda: c.get("/api/status").json()["usage"]["hello"])
    wait_for(lambda: not c.get("/api/status").json()["usage"]["running"])
    monkeypatch.setattr(workflows.DBOS, "start_workflow", lambda *a, **k: None)      # 정리는 돌리지 않고, 시작할 때 무엇을 알리는지만 본다
    with db.acting_as(NEWBIE):
        workflows.start_usage("login")
        assert not db.ukv_get("usage:running")                                    # 첫인사를 이미 받은 선생님: 기다릴 것이 없다
        db.q("update usage_profiles set announced='{}' where user_id=:u", u=NEWBIE)
        workflows.start_usage("login")
        assert db.ukv_get("usage:running")                                        # 인사가 곧 온다
        db.ukv_set("usage:running", 0)


def test_a_newcomer_can_make_right_away_and_is_asked_the_school_while_waiting(tk):
    tk.world.item_sec = 0.3
    c = tk.login(NEWBIE)
    analyzed(c, "no_folder")
    th = wait_for(lambda: c.get("/api/threads").json())[0]["id"]
    say(c, "9월 고2 모의고사 20~24번으로 변형문제 5문항 만들어 줘", th)
    a = wait_for(lambda: [x for x in c.get("/api/approvals").json() if x["status"] == "pending"])[0]
    rows = dict(a["rows"])
    assert rows["자료"] == "변형문제 5문항" and "넣을 곳" not in rows and a["title"] == "25크레딧으로 만들까요?"      # 학교를 묻지 않고 바로 확인 카드
    assert not any(p["user_id"] == NEWBIE for p in tk.world.projects) and tk.world.starts() == []      # 누르기 전에는 뚝딱에 아무것도 쓰지 않는다
    assert c.post(f"/api/approvals/{a['id']}/approve").status_code == 200
    asked = wait_for(lambda: [m for m in c.get(f"/api/threads/{th}/messages").json() if (m.get("meta") or {}).get("kind") == "ask_school"])
    assert "어느 학교 몇 학년 수업에 쓰실 자료예요?" in asked[0]["content"] and "학교·학년별 폴더에 모아 두거든요" in asked[0]["content"]      # 왜 묻는지와 함께
    temp = [p for p in tk.world.projects if p["user_id"] == NEWBIE]
    assert len(temp) == 1 and temp[0]["school"] is None and len(tk.world.starts()) == 1 and tk.world.starts()[0]["projectId"] == temp[0]["id"]
    say(c, "한빛고 2학년", th)                                                    # 기다리는 동안 답한다
    assert temp[0]["school"] == "한빛고등학교" and temp[0]["school_id"] == 101 and temp[0]["grade"] == "2" and temp[0]["title"] == "한빛고등학교 2학년 대비"
    assert len([p for p in tk.world.projects if p["user_id"] == NEWBIE]) == 1          # 폴더를 따로 또 만들지 않고, 만들던 자리를 그 폴더로 삼는다
    done = wait_for(lambda: (x := c.get("/api/tasks").json()) and x[0]["status"] == "done" and x[0], timeout=40)
    assert done["outcome"]["made"] == 5 and done["outcome"]["folder"] == "한빛고등학교 2학년"
    # 다음에는 다시 묻지 않고 그 폴더에 넣는다
    say(c, "9월 고2 모의고사 20~24번으로 변형문제 5문항 만들어 줘", th)
    b = wait_for(lambda: [x for x in c.get("/api/approvals").json() if x["status"] == "pending"])[0]
    assert dict(b["rows"])["넣을 곳"] == "한빛고등학교 2학년"
    assert len([m for m in c.get(f"/api/threads/{th}/messages").json() if (m.get("meta") or {}).get("kind") == "ask_school"]) == 1


def test_an_unclear_school_name_is_asked_about_and_nothing_is_registered_meanwhile(tk):
    c = tk.login(NEWBIE)
    analyzed(c, "no_folder")
    with db.acting_as(NEWBIE):
        assert generation.set_school({"school": "중앙고", "grade": 2})["status"] == "choose"           # 서울중앙고, 대전중앙고
        assert generation.set_school({"school": "없는고등학교", "grade": 2})["status"] == "not_found"
        assert generation.set_school({"school": "한빛고등학교", "grade": 5})["status"] == "error"
        assert not any(p["user_id"] == NEWBIE for p in tk.world.projects)
        out = generation.set_school({"school": "한빛고등학교", "grade": 1})                              # 정확히 같은 이름이 있으면 그 학교다(한빛여자고등학교가 있어도)
        assert out["status"] == "ok" and out["folder"] == "한빛고등학교 1학년"
        assert generation.set_school({"school": "한빛고등학교", "grade": 1})["already_existed"]           # 같은 폴더를 두 번 만들지 않는다
        assert generation.set_school({"school": "새로생긴고등학교", "grade": 3, "as_typed": True})["status"] == "ok"
    mine = sorted((p["school"], p["grade"], p["school_id"]) for p in tk.world.projects if p["user_id"] == NEWBIE)
    assert mine == [("새로생긴고등학교", "3", None), ("한빛고등학교", "1", 101)]


def test_a_full_name_is_not_swapped_for_a_similar_school_and_many_lookalikes_do_not_hide_the_exact_one(tk):
    tk.world.highschools += [{"id": 400 + i, "name": f"{c}중앙고등학교"} for i, c in enumerate("가나다라마바사아자차카타파하")] + [{"id": 499, "name": "중앙고등학교"}]
    c = tk.login(NEWBIE)
    analyzed(c, "no_folder")
    with db.acting_as(NEWBIE):
        r = generation.resolve_school({"school": "중앙고등학교", "grade": 2})          # 비슷한 이름이 스무 개가 넘어도 정식 이름 그대로인 학교를 찾는다
        assert r["status"] == "ok" and r["school_id"] == 499
        assert generation.resolve_school({"school": "중앙고", "grade": 2})["school_id"] == 499      # 줄여 말해도 정식 이름으로 편 것이 있으면 그 학교다
        r = generation.resolve_school({"school": "빛고등학교", "grade": 2})            # 정식 이름을 말했는데 없으면, 그 글자가 들어간 다른 학교로 넘겨짚지 않는다
        assert r["status"] == "choose" and "한빛고등학교" in r["candidates"]
        r = generation.resolve_school({"school": "빛고등학교", "grade": 2, "as_typed": True})      # 후보에 없다고 하시면 말씀하신 이름 그대로
        assert r["status"] == "ok" and r["school"] == "빛고등학교" and r["school_id"] is None
        assert generation.resolve_school({"school": "한빛여고", "grade": 1})["school"] == "한빛여자고등학교"
    assert not any(p["user_id"] == NEWBIE for p in tk.world.projects)      # 찾기만 했다


def test_registering_a_school_through_a_confirm_card_reports_what_really_happened(tk):
    """웹 내용을 읽은 대화에서는 폴더 등록이 확인 카드를 거친다. 그때도 찾은 학교로만 카드가 뜨고, 승인하면 등록되고 정리가 다시 돈다."""
    c = tk.login(NEWBIE)
    analyzed(c, "no_folder")
    th = wait_for(lambda: c.get("/api/threads").json())[0]["id"]
    db.q("update threads set tainted=true where id=:t", t=th)
    say(c, "중앙고 2학년", th)                                              # 여럿이 걸린다: 카드를 띄우지 않고 여쭤본다
    assert not c.get("/api/approvals").json()
    say(c, "한빛고 2학년", th)
    a = wait_for(lambda: [x for x in c.get("/api/approvals").json() if x["status"] == "pending"])[0]
    assert dict(a["rows"]) == {"학교": "한빛고등학교", "학년": "2학년"} and not any(p["user_id"] == NEWBIE for p in tk.world.projects)
    assert c.post(f"/api/approvals/{a['id']}/approve").status_code == 200
    wait_for(lambda: next(x["status"] for x in c.get("/api/approvals").json() if x["id"] == a["id"]) == "done", timeout=20)
    assert [(p["school"], p["grade"]) for p in tk.world.projects if p["user_id"] == NEWBIE] == [("한빛고등학교", "2")]
    with db.acting_as(NEWBIE):
        wait_for(lambda: steward.profile()["state"] == "no_sheets", timeout=20)      # 뚝딱 담당이 달라진 폴더를 다시 정리했다


def test_the_school_question_is_asked_again_only_after_some_days_without_an_answer(tk, monkeypatch):
    tk.world.item_sec = 0.02
    c = tk.login(NEWBIE)
    analyzed(c, "no_folder")
    th = wait_for(lambda: c.get("/api/threads").json())[0]["id"]

    def make(thread: int | None) -> int:
        out = say(c, "9월 고2 모의고사 20~24번으로 변형문제 5문항 만들어 줘", thread)
        a = wait_for(lambda: [x for x in c.get("/api/approvals").json() if x["status"] == "pending"])[0]
        c.post(f"/api/approvals/{a['id']}/approve")
        wait_for(lambda: not [t for t in c.get("/api/tasks").json() if t["status"] in ("queued", "running")], timeout=30)
        return a["thread_id"]

    asks = lambda t: len([m for m in c.get(f"/api/threads/{t}/messages").json() if (m.get("meta") or {}).get("kind") == "ask_school"])  # noqa: E731
    make(th)
    assert wait_for(lambda: asks(th) == 1)
    other = make(None)                                                      # 답하지 않고 새 대화에서 또 만든다: 곧바로 또 묻지 않는다
    assert other != th and asks(other) == 0 and len([p for p in tk.world.projects if p["user_id"] == NEWBIE]) == 1      # 임시 자리는 하나를 계속 쓴다
    monkeypatch.setattr(generation, "ASK_AGAIN_SEC", 0)                      # 며칠 뒤
    third = make(None)
    assert wait_for(lambda: asks(third) == 1)
    with db.acting_as(NEWBIE):
        assert "처음 온 사람처럼 대하지 않는다" in steward.context_note()      # 여기서 자료를 만들어 온 선생님을 처음 온 사람처럼 대하지 않는다


def test_a_teacher_with_passages_but_nothing_made_is_greeted_with_a_first_material_ready(tk):
    tk.world.item_sec = 0.02
    c = tk.login(TEACHER)
    analyzed(c, "no_sheets")
    t = wait_for(lambda: c.get("/api/threads").json())[0]
    msg = c.get(f"/api/threads/{t['id']}/messages").json()[0]
    assert msg["content"].startswith(HELLO) and "뚝딱고등학교 2학년 폴더와 등록해 두신 '영어Ⅰ 3과 본문' 지문, 잘 봤어요." in msg["content"]
    assert "가볍게 5문항만 만들어 볼까요?" in msg["content"] and "없네요" not in msg["content"]
    a = msg["meta"]["tools"][0]["approval"]                                  # 확인 카드가 인사에 붙어 있다
    rows = dict(a["rows"])
    assert a["title"] == "75크레딧으로 만들까요?" and rows["자료"] == "변형문제 5문항" and rows["넣을 곳"] == "뚝딱고등학교 2학년"
    assert c.get("/api/memories").json() == [] and c.get("/api/cards").json() == [] and tk.world.starts() == []
    assert c.post(f"/api/approvals/{a['id']}/approve").status_code == 200      # 버튼 한 번으로, 같은 대화에서 시작된다
    done = wait_for(lambda: (x := c.get("/api/tasks").json()) and x[0]["status"] == "done" and x[0], timeout=30)
    assert done["thread_id"] == t["id"] and done["outcome"]["made"] == 5
    assert not [m for m in c.get(f"/api/threads/{t['id']}/messages").json() if (m.get("meta") or {}).get("kind") == "ask_school"]      # 폴더가 있으니 학교를 묻지 않는다
    # 첫 자료를 만든 직후에 첫인사를 또 보내지 않는다
    with db.acting_as(TEACHER):
        wait_for(lambda: steward.profile()["state"] == "few", timeout=20)
    assert [x["title"] for x in c.get("/api/threads").json()].count("뚝딱의 첫인사") == 1


def test_a_teacher_with_only_a_folder_is_invited_without_inventing_material(tk):
    c = tk.login(OTHER)                                                  # 1학년 폴더뿐이고, 흉내 서버에는 1학년 모의고사가 없다
    analyzed(c, "no_sheets")
    t = wait_for(lambda: c.get("/api/threads").json())[0]
    msg = c.get(f"/api/threads/{t['id']}/messages").json()[0]
    assert msg["content"].startswith(HELLO) and "다른고등학교 1학년 폴더, 잘 봤어요." in msg["content"] and "쓰실 모의고사나 지문만 알려 주시면" in msg["content"]
    assert not (msg["meta"] or {}).get("tools") and c.get("/api/cards").json() == []


def test_the_first_screen_shows_that_the_records_are_being_read(tk):
    tk.world.item_sec = 0.02
    c = tk.login(VETERAN)
    assert c.get("/api/status").json()["usage"]["running"] is True      # 로그인 직후, 처음 정리하는 동안
    analyzed(c)
    assert wait_for(lambda: c.get("/api/status").json()["usage"]["running"] is False)
    with db.acting_as(VETERAN):
        workflows.start_usage("login")                                   # 다시 로그인하면(이미 정리해 둔 선생님) 다시 띄우지 않는다
    assert c.get("/api/status").json()["usage"]["running"] is False
