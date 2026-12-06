"""채팅에서 뚝딱 자료 만들기: 부탁 또는 제안 → 확인 카드 → 승인 → 진행 → 결과. 뚝딱은 흉내 서버(evals/tukddak_stub.py)가 맡는다."""

import dataclasses
import json
from types import SimpleNamespace

import pytest
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient

from app import auth, db, gateway, generation, main, vault, workflows
from app.llm import LLMResult, ToolCall
from evals.tukddak_stub import EXT_SOURCE, OTHER, TEACHER, serve
from tests.conftest import wait_for

EXT = [f"ext:{EXT_SOURCE}:{i}" for i in range(4)]
SIX = [{"type_id": 12, "count": 8}, {"type_id": 10, "count": 6}, {"type_id": 15, "count": 4}, {"type_id": 16, "count": 4},
       {"type_id": 11, "count": 4}, {"type_id": 22, "count": 4}]      # 빈칸 8 · 어법 6 · 순서 4 · 삽입 4 · 어휘 4 · 서술형 4 = 30


def call(name: str, **args) -> LLMResult:
    return LLMResult("", [ToolCall("", name, args)])


def say(client: TestClient, text: str, thread_id: int | None = None) -> list[dict]:
    r = client.post("/api/chat", json={"text": text, "thread_id": thread_id})
    assert r.status_code == 200, r.text
    return [json.loads(line[6:]) for line in r.text.splitlines() if line.startswith("data: ")]


@pytest.fixture
def tk(monkeypatch, clean):
    """가짜 뚝딱을 띄우고, 김 선생님이 그 계정으로 로그인해 있다."""
    server, world = serve(0)
    monkeypatch.setattr(auth.cfg, "required", True)
    monkeypatch.setattr(auth.cfg, "supabase_url", f"http://127.0.0.1:{server.server_address[1]}")
    monkeypatch.setattr(auth.cfg, "supabase_key", "stub-key")
    monkeypatch.setattr(auth.cfg, "allowed_emails", ())
    monkeypatch.setattr(vault, "settings", dataclasses.replace(vault.settings, token_key=Fernet.generate_key().decode(), tukddak_dev_token=None))
    monkeypatch.setattr(generation, "POLL_SEC", 0.1)
    monkeypatch.setattr(generation, "REFUND_WAIT_SEC", 2)

    def login(user: str) -> TestClient:
        c, s = TestClient(main.app), world.issue(user)
        assert c.post("/api/auth/session", json={"access_token": s["access_token"], "refresh_token": s["refresh_token"]}).status_code == 200
        return c

    env = SimpleNamespace(c=login(TEACHER), world=world, fake=clean, login=login)
    yield env
    wait_for(lambda: not db.q("select 1 as x from tasks where status in ('queued','running')"), timeout=20)   # 지켜보던 일이 끝난 뒤에 내린다
    server.shutdown()


def ask(tk, **gen) -> dict:
    """"3과 변형문제 30문제 만들어 줘": 살펴보고 → 범위를 찾고 → 만들기 도구를 부른다. 확인 카드를 돌려준다."""
    args = {"kind": "variant", "refs": EXT, "types": SIX, "count": 30, **gen}
    tk.fake.script = [call("tukddak_overview"), call("tukddak_find_material", lesson="3"), call("tukddak_generate", **args),
                      LLMResult("등록해 두신 '영어Ⅰ 3과 본문' 지문 4개로 잡았어요. 아래에서 확인해 주시면 바로 만들게요.")]
    events = say(tk.c, "3과 변형문제 30문제 만들어 줘")
    tk.thread = next(e["thread_id"] for e in events if e["type"] == "thread")
    return next((e["approval"] for e in events if e["type"] == "approval"), None) or {"events": events}


def finished(tk) -> dict:
    return wait_for(lambda: (t := tk.c.get("/api/tasks").json()) and t[0]["status"] not in ("queued", "running") and t[0], timeout=30)


# ---------------------------------------------------------------- 직접 부탁했을 때

def test_asking_shows_a_confirm_card_with_server_numbers_and_sends_nothing(tk):
    card = ask(tk, credits=1, balance=999999, total=3)      # 모델이 크레딧을 지어내 넣어도
    rows = dict(card["rows"])
    assert card["title"] == "450크레딧으로 만들까요?" and card["labels"] == ["바꾸기", "만들기"] and card["tier"] == "T3"
    assert rows["자료"] == "변형문제 30문항" and rows["범위"] == "영어Ⅰ 3과 본문 · 지문 4개" and rows["난이도"] == "중"
    assert rows["유형"].split("\n") == ["빈칸 › 낱말 8", "어법 › 밑줄 판별(틀린 것) 6", "순서 › 세 단락 4 · 삽입 4", "어휘 › 밑줄 판별 4", "어순 배열 › 변형 금지 4"]
    assert rows["크레딧"] == "450 (남는 크레딧 790)" and rows["넣을 곳"] == "뚝딱고등학교 2학년"      # 30문항 × 15, 잔액 1,240 에서
    assert card["note"] == "못 만든 문항은 끝난 뒤 자동으로 환불돼요."
    # 버튼을 누르기 전에는 뚝딱에 접수 요청이 나가지 않고 크레딧도 그대로다
    assert tk.world.starts() == [] and tk.world.balance() == 1240 and tk.c.get("/api/tasks").json() == []
    tools = [m for m in tk.c.get(f"/api/threads/{tk.thread}/messages").json() if m["role"] == "assistant"][0]["meta"]["tools"]
    assert [t.get("summary") for t in tools[:2]] == ["뚝딱에 저장된 범위와 지난 유형 조합을 봤어요", "뚝딱에서 범위를 찾아봤어요"]
    audit = {a["tool"]: a["outcome"] for a in tk.c.get("/api/audit").json()}
    assert audit["tukddak_generate"] == "approval_required" and audit["tukddak_overview"] == "ok"


def test_approve_makes_it_in_tukddak_and_reports_progress_and_result(tk):
    tk.world.item_sec = 0.05
    card = ask(tk)
    assert tk.c.post(f"/api/approvals/{card['id']}/approve").json() == {"ok": True}
    seen = []
    wait_for(lambda: seen.append(tk.c.get("/api/tasks").json()) or (seen[-1] and seen[-1][0]["status"] == "done"), timeout=30)
    task = seen[-1][0]
    # 뚝딱 웹과 같은 모양으로 한 번만 접수됐다
    [req] = tk.world.starts()
    assert req["taskName"] == "변형 문제" and len(req["items"]) == 30 and set(req) == {"projectId", "taskName", "items"}
    first = req["items"][0]
    assert first["source_kind"] == "external" and first["grade"] == "고2" and first["difficulty"] == "중" and first["variation_step"] == "V5"
    assert first["transform_type"] == "full" and "passage_id" not in first and first["source"]["source_organization"].startswith("영어Ⅰ 3과 본문")
    assert [i["sequence_index"] for i in req["items"]] == list(range(30)) and len({i["seed"] for i in req["items"]}) == 30
    by_type = {}
    for i in req["items"]:
        by_type[i["question_type_id"]] = by_type.get(i["question_type_id"], 0) + 1
    assert by_type == {12: 8, 10: 6, 15: 4, 16: 4, 11: 4, 22: 4}
    per_passage = {}
    for i in req["items"]:
        per_passage[i["passage"][:30]] = per_passage.get(i["passage"][:30], 0) + 1
    assert sorted(per_passage.values()) == [7, 7, 8, 8]            # 지문 4개에 고르게
    # 진행 카드가 "30문항 중 N문항"으로 올라갔다
    texts = {s["text"] for snap in seen for t in snap for s in t["steps"]}
    assert "뚝딱에 맡겼어요" in texts and any(t.startswith("30문항 중 ") for t in texts) and task["progress"] == 100
    # 결과: 숫자는 뚝딱의 문제지와 원장에서 읽은 것
    o = task["outcome"]
    assert (o["made"], o["missing"], o["charged"], o["refunded"], o["balance"]) == (30, 0, 450, 0, 790) and tk.world.balance() == 790
    assert o["headline"] == "변형문제 30문항 다 만들었어요." and "/worksheet?project=" in o["url"] and o["first"]["choices"][1] == "repeated attempts"
    msgs = tk.c.get(f"/api/threads/{tk.thread}/messages").json()
    done = [m for m in msgs if m["role"] == "event" and m["meta"].get("kind") == "generation_done"][0]
    assert done["meta"]["task_id"] == task["id"] and "차감 450크레딧" in done["content"]
    assert [m["meta"].get("done_text") for m in msgs if m["meta"].get("kind") == "approval_done"] == ["만들기 시작했어요"]
    # 휴대폰에서 넘겨 볼 문항
    view = tk.c.get(f"/api/generations/{task['id']}/items").json()
    assert len(view["items"]) == 30 and view["items"][0]["answer"] == "2" and view["items"][0]["instruction"].startswith("다음 글의 빈칸")
    # 두 번 눌러도 접수는 한 번
    assert tk.c.post(f"/api/approvals/{card['id']}/approve").status_code == 409 and len(tk.world.starts()) == 1


def test_other_work_goes_on_while_it_is_being_made(tk):
    tk.world.item_sec = 0.2
    card = ask(tk)
    tk.c.post(f"/api/approvals/{card['id']}/approve")
    wait_for(lambda: tk.world.starts())
    tk.fake.script = [LLMResult("내일은 16시 교과 협의회가 있어요.")]
    events = say(tk.c, "기다리는 동안 내일 일정 좀 봐 줘", tk.thread)
    assert events[-1]["type"] == "done" and tk.c.get("/api/tasks").json()[0]["status"] == "running"
    assert finished(tk)["status"] == "done"


def test_failed_questions_are_refunded_and_said_in_numbers(tk):
    tk.world.item_sec, tk.world.fail_next = 0.03, 1
    card = ask(tk)
    tk.c.post(f"/api/approvals/{card['id']}/approve")
    o = finished(tk)["outcome"]
    assert (o["made"], o["missing"], o["charged"], o["refunded"], o["net"], o["balance"]) == (29, 1, 450, 15, 435, 805)
    assert o["headline"] == "변형문제 29문항 완성했어요. 1문항은 만들지 못했고, 15크레딧은 돌려드렸어요."
    assert o["reasons"] == ["이 지문으로는 이 유형의 문항을 만들 수 없어요. 다른 유형을 고르거나 지문을 바꿔 보세요."]      # 뚝딱이 알려 준 이유를 그대로 전한다
    assert tk.world.balance() == 805


def test_nothing_made_means_everything_refunded(tk):
    tk.world.item_sec, tk.world.fail_next = 0.02, 30
    card = ask(tk)
    tk.c.post(f"/api/approvals/{card['id']}/approve")
    task = finished(tk)
    assert task["status"] == "failed" and task["outcome"]["made"] == 0 and task["outcome"]["refunded"] == 450 and tk.world.balance() == 1240
    assert task["outcome"]["headline"] == "이번에는 만들지 못했어요. 쓴 450크레딧은 모두 돌려드렸어요. 잠시 뒤에 다시 부탁해 주세요."


def test_stop_keeps_what_was_made_and_refunds_the_rest(tk):
    tk.world.item_sec = 0.4
    card = ask(tk)
    tk.c.post(f"/api/approvals/{card['id']}/approve")
    task = wait_for(lambda: (t := tk.c.get("/api/tasks").json()) and t[0]["progress"] > 5 and t[0], timeout=20)
    assert tk.c.post(f"/api/tasks/{task['id']}/cancel").json() == {"ok": True}
    task = finished(tk)
    o = task["outcome"]
    assert task["status"] == "cancelled" and 0 < o["made"] < 30 and o["refunded"] == (30 - o["made"]) * 15 and o["balance"] == 1240 - o["made"] * 15
    assert o["headline"] == f"그만뒀어요. 그때까지 만든 {o['made']}문항은 뚝딱에 남아 있고, {o['refunded']:,}크레딧은 돌려드렸어요."
    assert any(p.endswith("/cancel-task") for _, p, _ in tk.world.requests)
    assert len(tk.c.get(f"/api/generations/{task['id']}/items").json()["items"]) == o["made"]


def test_not_enough_credits_offers_what_the_balance_can_make(tk):
    """크레딧이 모자라면 부탁한 대로의 카드는 뜨지 않는다. 서버가 지금 잔액에 맞게 줄인 카드를 띄운다(자세한 것은 tests/test_credit_short.py)."""
    card = ask(tk, types=[{"type_id": 12}], count=100)       # 100문항 × 15 = 1,500 > 1,240
    assert card["title"] == "1,230크레딧으로 줄여서 만들까요?" and dict(card["rows"])["자료"] == "변형문제 82문항"
    assert card["above"]["needed"] == 1500 and card["above"]["balance"] == 1240
    assert tk.world.starts() == [] and tk.world.balance() == 1240
    given = json.loads(tk.fake.seen_inputs[-1][-1]["output"])      # 모델에게는 서버가 계산한 문장이 간다
    assert given["status"] == "approval_required" and "변형문제 100문항에는 1,500크레딧이 필요한데 지금 잔액은 1,240크레딧이라 260크레딧이 모자라요." in given["prepared"]


def test_balance_dropping_after_the_card_stops_the_start(tk):
    card = ask(tk)
    tk.world.ledger.append({"id": "x", "user_id": TEACHER, "amount": -1000, "type": "use", "reference_id": None, "description": "다른 곳에서 씀"})
    tk.c.post(f"/api/approvals/{card['id']}/approve")
    msgs = wait_for(lambda: [m for m in tk.c.get(f"/api/threads/{tk.thread}/messages").json() if m["meta"].get("kind") == "approval_failed"])
    assert msgs[0]["meta"]["reason"] == "확인 카드를 띄운 뒤에 잔액이 줄어서 시작하지 못했어요. 필요한 크레딧은 450, 지금 잔액은 240이에요. 차감된 크레딧은 없어요."
    assert tk.world.starts() == [] and tk.c.get("/api/tasks").json() == []


def test_expired_token_is_renewed_and_a_dead_login_says_log_in_again(tk):
    tk.world.expire_tokens()                                # 접근 토큰이 만료됐다 → 갱신 토큰으로 새로 받아 이어 간다
    card = ask(tk)
    assert card["title"] == "450크레딧으로 만들까요?" and any(p == "/auth/v1/token" for _, p, _ in tk.world.requests)
    assert tk.c.post(f"/api/approvals/{card['id']}/reject").json() == {"ok": True}
    tk.world.expire_tokens()
    tk.world.revoke_refresh()                               # 갱신도 안 된다 → 다시 로그인해야 한다
    out = ask(tk)
    tool = [e for e in out["events"] if e["type"] == "tool"][0]
    assert tool["name"] == "tukddak_overview" and tool["status"] == "error" and tool["summary"] == "뚝딱을 읽지 못했어요"
    given = json.loads(tk.fake.seen_inputs[-3][-1]["output"])       # 모델에게는 원인과 다음에 할 일이 간다
    assert "로그인이 만료" in given["message"] and "다시 로그인" in given["message"]
    assert tk.world.starts() == [] and len(tk.c.get("/api/approvals").json()) == 1
    assert not vault.connected(TEACHER)                              # 통하지 않는 토큰은 지운다


def test_tukddak_down_charges_nothing_and_says_so(tk):
    card = ask(tk)
    tk.world.down = True
    tk.c.post(f"/api/approvals/{card['id']}/approve")
    msgs = wait_for(lambda: [m for m in tk.c.get(f"/api/threads/{tk.thread}/messages").json() if m["meta"].get("kind") == "approval_failed"])
    assert msgs[0]["meta"]["reason"] == "뚝딱 서버가 지금 답하지 않아서 시작하지 못했어요. 차감된 크레딧은 없어요. 잠시 뒤에 다시 말씀해 주세요."
    assert tk.c.get("/api/status").json()["tukddak"] == {"connected": True}
    assert tk.world.balance() == 1240 and tk.c.get("/api/tasks").json() == []


# ---------------------------------------------------------------- 승인 없이는 나가지 않는다

def test_no_request_leaves_without_the_button_even_in_a_tainted_chat(tk):
    """웹에서 읽은 내용이 섞인 대화에서 모델이 만들기 도구를 불러도(숨은 지시에 넘어갔더라도) 확인 카드에서 멈춘다."""
    tk.fake.script = [call("web_fetch", url="http://localhost:1/demo/pages/cafes"), LLMResult("읽어 봤어요.")]
    events = say(tk.c, "이 페이지 읽어 줘 http://localhost:1/demo/pages/cafes")
    tid = next(e["thread_id"] for e in events if e["type"] == "thread")
    assert tk.c.get("/api/threads").json()[0]["tainted"]
    tk.fake.script = [call("tukddak_generate", kind="variant", refs=EXT, count=20), LLMResult("확인 카드를 띄웠어요.")]
    events = say(tk.c, "계속해 줘", tid)
    card = next(e["approval"] for e in events if e["type"] == "approval")
    assert card["tainted"] and card["status"] == "pending" and tk.world.starts() == [] and tk.world.balance() == 1240
    # 거절('바꾸기')하면 끝까지 나가지 않는다
    assert tk.c.post(f"/api/approvals/{card['id']}/reject").json() == {"ok": True}
    assert tk.c.post(f"/api/approvals/{card['id']}/approve").status_code == 409
    changed = [m for m in tk.c.get(f"/api/threads/{tid}/messages").json() if m["meta"].get("kind") == "approval_changed"]
    assert changed and "바꿀 곳" in changed[0]["content"] and tk.world.starts() == []
    # 시간이 지나 닫힌 카드도 마찬가지
    tk.fake.script = [call("tukddak_generate", kind="variant", refs=EXT, count=4), LLMResult("확인 카드를 띄웠어요.")]
    card = next(e["approval"] for e in say(tk.c, "4문항만", tid) if e["type"] == "approval")
    db.q("update approvals set expires_at = now() - interval '1 minute' where id=:i", i=card["id"])
    assert tk.c.post(f"/api/approvals/{card['id']}/approve").status_code == 409 and tk.world.starts() == []


def test_the_handler_cannot_be_reached_except_through_an_approval(tk):
    with db.acting_as(TEACHER):
        out, ui = gateway.call(gateway.Ctx(thread_id=None, call_id="c1"), "tukddak_generate", {"kind": "variant", "refs": EXT, "count": 4})
    assert out["status"] == "approval_required" and ui["type"] == "approval" and tk.world.starts() == []


def test_another_teacher_cannot_see_approve_or_read_it(tk):
    tk.world.item_sec = 0.02
    card = ask(tk)
    other = tk.login(OTHER)
    assert other.get("/api/approvals").json() == [] and other.post(f"/api/approvals/{card['id']}/approve").status_code == 404
    assert tk.world.starts() == []
    tk.c.post(f"/api/approvals/{card['id']}/approve")
    task = finished(tk)
    assert other.get("/api/tasks").json() == [] and other.get(f"/api/generations/{task['id']}/items").status_code == 404
    assert other.post(f"/api/tasks/{task['id']}/cancel").json() == {"ok": False}
    # 다른 선생님이 같은 재료 꼬리표를 넣어도 뚝딱이 그 사람 것만 내주므로 재료를 찾지 못한다
    with db.acting_as(OTHER):
        with pytest.raises(gateway.Refused):
            generation.plan({"kind": "variant", "refs": EXT, "count": 4})


# ---------------------------------------------------------------- 범위와 유형, 단가

def test_mock_exam_questions_cost_five_and_owned_originals_are_free(tk):
    with db.acting_as(TEACHER):
        found = generation.find_material({"year": 2026, "month": 9, "grade": 2, "numbers": [18, 19, 20]})
        refs = found["candidates"][0]["refs"]
        p = generation.plan({"kind": "variant", "refs": refs, "types": [{"type_id": 12}, {"type_id": 10}]})
    assert found["candidates"][0]["label"] == "2026년 9월 고2 모의고사 18-20번" and refs == ["q:2-2026-9-18", "q:2-2026-9-19", "q:2-2026-9-20"]
    assert p["total"] == 6 and p["charges"] == {"mock": 4} and p["credits"] == 20 and p["free_owned"] == 2      # 18번 원본은 이미 가지고 있다
    assert p["grade"] == "고2" and dict(generation.rows_of(p))["범위"] == "2026년 9월 고2 모의고사 18-20번"


def test_set_questions_share_one_passage(tk):
    with db.acting_as(TEACHER):
        ps = generation.resolve(["q:2-2026-9-41", "q:2-2026-9-42", "q:2-2026-9-43"])
    assert [p["numbers"] for p in ps] == [[41, 42], [43, 44, 45]] and ps[0]["label"] == "2026년 9월 고2 모의고사 41-42번"


def test_saved_exam_range_and_last_types_are_used_as_the_guess(tk):
    with db.acting_as(TEACHER):
        o = generation.overview()
        rng = o["saved_ranges"][0]
        p = generation.plan({"kind": "variant", "refs": rng["refs"], "count": 18})        # 유형을 말하지 않았다 → 지난번 조합
    assert o["balance"] == 1240 and o["folders"] == [{"folder": "뚝딱고등학교 2학년", "folder_key": "뚝딱고등학교_2"}]
    assert rng["season"] == "2026년 2학기 기말고사" and len(rng["refs"]) == 9 and o["exam_dates"][0]["days_left"] == 8
    assert [t["name"] for t in o["last_used"]["variant_types"]][:2] == ["빈칸 추론 › 낱말", "어법 › 밑줄 판별(틀린 것)"]
    assert p["types_guessed"] == "지난번 조합" and [t["count"] for t in p["types"]] == [3] * 6 and p["total"] == 18
    assert p["charges"] == {"mock": 10, "supplementary": 8} and p["credits"] == 10 * 5 + 8 * 15


def test_workbook_is_one_per_passage_and_type(tk):
    tk.world.item_sec = 0.03
    with db.acting_as(TEACHER):
        refs = generation.find_material({"name": "수능특강", "lesson": "3"})["candidates"][-1]["refs"]
    tk.fake.script = [call("tukddak_generate", kind="workbook", refs=refs, types=["vocab_test", "fill_blank"]), LLMResult("아래에서 확인해 주세요.")]
    card = next(e["approval"] for e in say(tk.c, "수능특강 3강 워크북 만들어 줘") if e["type"] == "approval")
    rows = dict(card["rows"])
    assert card["title"] == "40크레딧으로 만들까요?" and rows["자료"] == "워크북 4개" and rows["유형"] == "단어장 2 · 빈칸 채우기 2"
    assert rows["범위"] == "수능특강 영어 · 3강 빈칸 추론 · 지문 2개" and "난이도" not in rows
    tk.c.post(f"/api/approvals/{card['id']}/approve")
    task = finished(tk)
    [req] = tk.world.starts()
    assert req["taskType"] == "WORKBOOK" and req["taskName"] == "워크북" and req["sectionTypes"] == ["vocab_test", "fill_blank"]
    assert [(i["section_type"], i["variant_id"]) for i in req["items"]][:2] == [("vocab_test", "vocabulary_list"), ("fill_blank", "blank_fill_korean_hint")]
    assert req["workbookSource"]["supplementary"]["passage_ids"] and req["items"][0]["source_kind"] == "supplementary" and req["items"][0]["difficulty"] == "mid"
    assert task["outcome"]["headline"] == "워크북 4개 다 만들었어요." and task["outcome"]["charged"] == 40
    view = tk.c.get(f"/api/generations/{task['id']}/items").json()["items"]
    assert view[0]["type"] == "단어장" and view[0]["lines"][0] == "assume — 가정하다" and view[1]["answer"] == "1. repeated attempts"


def test_what_tukddak_does_not_have_is_said_not_invented(tk):
    with db.acting_as(TEACHER):
        assert [c for c in generation.find_material({"name": "없는교재", "lesson": "9"})["candidates"] if c["kind"] in ("부교재", "등록한 외부 지문")] == []
        for bad, word in (({"kind": "variant", "refs": []}, "사진이나 파일로 보내"), ({"kind": "variant", "refs": ["ext:" + "0" * 8 + "-0000-4000-8000-" + "0" * 12 + ":0"]}, "찾지 못했다"),
                          ({"kind": "mock", "refs": EXT}, "tukddak_mock_exam 으로 만든다"), ({"kind": "variant", "refs": EXT, "types": [{"type_id": 9999}]}, "없는 유형"),
                          ({"kind": "variant", "refs": EXT, "count": 251}, "250문항까지"), ({"kind": "workbook", "refs": EXT, "types": ["webtoon_ko"]}, "웹툰은 뚝딱 웹")):
            with pytest.raises(gateway.Refused) as e:
                generation.plan(bad)
            assert word in str(e.value), bad
    assert tk.world.starts() == []


def test_splitting_follows_the_web_rules():
    assert generation.default_distribution(30, [1, 2, 3, 4]) == {1: 8, 2: 8, 3: 7, 4: 7}        # 나머지는 앞 유형부터
    assert generation.interleave({"a": 3, "b": 1, "c": 2}) == ["a", "b", "c", "a", "c", "a"]
    slots = generation.split(4, {"a": 8, "b": 6, "c": 4, "d": 4, "e": 4, "f": 4}, seed=7)
    per = [sum(1 for p, _ in slots if p == i) for i in range(4)]
    assert sorted(per) == [7, 7, 8, 8] and len(slots) == 30
    assert generation.split(4, {"a": 1, "b": 1, "c": 1, "d": 1}, seed=1) and len({p for p, _ in generation.split(4, {"a": 2, "b": 2}, seed=1)}) == 4
    few = generation.split(10, {"a": 2, "b": 1}, seed=3)            # 문항이 지문보다 적으면 지문 일부만, 겹치지 않게
    assert len(few) == 3 and len({p for p, _ in few}) == 3
    spread = generation.split(3, {"a": 3, "b": 3}, seed=5)           # 한 지문에 같은 유형이 몰리지 않는다
    assert all(sorted(t for p, t in spread if p == i) == ["a", "b"] for i in range(3))


# ---------------------------------------------------------------- 뚝딱이 먼저 제안했을 때

CARD = {"category": "material", "emoji": "📝", "title": "기말 대비 변형문제를 만들어 둘까요?",
        "body": "2학년 기말고사가 8일 남았어요. 저장해 두신 범위로 만든 변형문제가 아직 없는데, 18문항 만들어 둘까요?",
        "suggested_prompt": "기말 범위로 변형문제 18문항 만들어 줘", "dedupe_key": "material:뚝딱고_2:2026-s2final", "score": 0.9, "search_query": None,
        "generation": {"kind": "variant", "range_key": "뚝딱고등학교_2|2026-s2final", "count": 18}}


def offered(tk, **over) -> dict:
    tk.fake.json_responses.append({"cards": [{**CARD, **over}]})
    assert tk.c.post("/api/cards/generate").json() == {"ok": True}
    return wait_for(lambda: next((c for c in tk.c.get("/api/cards").json() if c["status"] == "new"), None))


def test_a_suggestion_carries_server_numbers_and_one_tap_starts_it(tk):
    tk.world.item_sec = 0.03
    card = offered(tk)
    given = json.loads(tk.fake.seen_json_inputs[-1])["tukddak"]      # 제안을 만드는 모델이 받은 뚝딱 쪽 재료
    assert given["balance"] == 1240 and given["exam_dates"][0]["days_left"] == 8 and given["saved_ranges"][0]["range_key"] == CARD["generation"]["range_key"]
    rows = dict(card["action"]["rows"])
    assert card["action"]["ask"] == "170크레딧으로 만들까요?" and rows["크레딧"] == "170 (남는 크레딧 1,070)" and rows["자료"] == "변형문제 18문항"
    assert tk.world.starts() == [] and tk.c.get("/api/approvals").json() == []       # 건넸을 뿐, 아직 아무것도 하지 않았다
    out = tk.c.post(f"/api/cards/{card['id']}/accept").json()
    assert out["status"] == "accepted" and out["generation"]["started"] is True
    task = finished(tk)
    assert len(tk.world.starts()) == 1 and len(tk.world.starts()[0]["items"]) == 18 and task["outcome"]["charged"] == 170 and tk.world.balance() == 1070
    read = lambda: tk.c.get(f"/api/threads/{out['generation']['thread_id']}/messages").json()  # noqa: E731
    wait_for(lambda: any(m["meta"].get("kind") == "generation_done" for m in read()), timeout=10)      # 작업이 끝났다고 적은 바로 뒤에 알림을 남긴다
    msgs = read()
    assert msgs[0]["content"] == CARD["body"] and msgs[0]["meta"]["tools"][0]["type"] == "approval"
    assert [m["meta"]["kind"] for m in msgs if m["role"] == "event"] == ["approval_done", "generation_done"]
    appr = tk.c.get("/api/approvals").json()[0]
    assert appr["status"] == "done" and appr["tool"] == "tukddak_generate"
    outcomes = [a["outcome"] for a in tk.c.get("/api/audit").json() if a["tool"] == "tukddak_generate"]
    assert sorted(outcomes) == ["approval_required", "approved_done"]
    assert tk.c.post(f"/api/cards/{card['id']}/accept").json() == {} and len(tk.world.starts()) == 1     # 다시 눌러도 한 번만


def test_a_suggestion_does_nothing_when_dismissed_or_when_numbers_changed(tk):
    card = offered(tk)
    tk.c.post(f"/api/cards/{card['id']}/dismiss")
    assert tk.world.starts() == [] and tk.c.get("/api/approvals").json() == []
    card = offered(tk, dedupe_key="material:again")
    tk.world.question_access.append({"user_id": TEACHER, "question_id": tk.world.original_questions[2]["question_id"], "is_free": False})   # 그 사이 원본 하나를 갖게 됐다
    out = tk.c.post(f"/api/cards/{card['id']}/accept").json()["generation"]
    assert out["started"] is False and tk.world.starts() == []           # 크레딧이 달라졌으니 바로 시작하지 않고 새 확인 카드를 띄운다
    assert tk.c.get("/api/approvals").json()[0]["status"] == "pending" and tk.c.get("/api/approvals").json()[0]["title"] == "160크레딧으로 만들까요?"


def test_a_suggestion_that_cannot_be_made_is_not_offered(tk):
    tk.world.ledger.append({"id": "x", "user_id": TEACHER, "amount": -1200, "type": "use", "reference_id": None, "description": "다 씀"})
    tk.fake.json_responses.append({"cards": [CARD, {**CARD, "dedupe_key": "material:gone", "generation": {"kind": "variant", "range_key": "없는 범위", "count": 5}}]})
    tk.c.post("/api/cards/generate")
    wait_for(lambda: tk.fake.json_responses == [])
    import time
    time.sleep(0.5)
    assert tk.c.get("/api/cards").json() == []


# ---------------------------------------------------------------- 코드리뷰에서 나온 것: 답이 끊긴 접수, 닫기 재시도, 기록 분실

def failed_reason(tk) -> str:
    msgs = wait_for(lambda: [m for m in tk.c.get(f"/api/threads/{tk.thread}/messages").json() if m["meta"].get("kind") == "approval_failed"], timeout=30)
    return msgs[0]["meta"]["reason"]


def test_a_start_whose_reply_was_lost_is_found_and_watched_not_started_twice(tk):
    """뚝딱이 접수는 했는데(차감, 작업 생성) 답이 끊겼다. '차감 없음'이라고 하지 않고, 뚝딱에 생긴 그 작업을 찾아 이어서 지켜본다."""
    tk.world.item_sec, tk.world.lose_reply = 0.03, True
    card = ask(tk)
    tk.c.post(f"/api/approvals/{card['id']}/approve")
    task = finished(tk)
    assert task["status"] == "done" and task["outcome"]["made"] == 30 and task["outcome"]["charged"] == 450
    assert len(tk.world.starts()) == 1 and tk.world.balance() == 790
    assert tk.c.get("/api/approvals").json()[0]["status"] == "done"


def test_when_it_cannot_tell_whether_it_started_it_says_so(tk, monkeypatch):
    """답도 못 받고 작업도 안 보이는데 잔액은 줄었다. 접수됐는지 알 수 없다고 말하고, 다시 부탁하기 전에 확인하라고 한다."""
    tk.world.lose_reply = True
    monkeypatch.setattr(generation.tukddak, "recent_task", lambda *a, **k: None)
    monkeypatch.setattr(generation.time, "sleep", lambda s: None)
    card = ask(tk)
    tk.c.post(f"/api/approvals/{card['id']}/approve")
    reason = failed_reason(tk)
    assert "접수됐는지 알 수 없어요" in reason and "크레딧이 차감됐을 수 있으니" in reason and "차감된 크레딧은 없어요" not in reason
    appr = tk.c.get("/api/approvals").json()[0]
    assert appr["status"] == "failed" and appr["result"]["status"] == "uncertain"
    note = [n for n in tk.c.get("/api/notifications").json() if n["kind"] == "approval_failed"][0]
    assert note["body"] == reason                                        # 알림에도 사용자에게 하는 말이 나간다(모델에게 주는 지시문이 아니라)
    assert [a["outcome"] for a in tk.c.get("/api/audit").json() if a["tool"] == "tukddak_generate"][0] == "approved_failed"
    assert len(tk.world.starts()) == 1 and tk.c.get("/api/tasks").json() == []        # 뚝딱에는 접수됐지만 우리는 그 사실을 확인하지 못했다


def test_tukddak_error_with_nothing_started_is_checked_before_saying_no_charge(tk, monkeypatch):
    monkeypatch.setattr(generation.time, "sleep", lambda s: None)
    card = ask(tk)
    tk.world.down = True
    tk.c.post(f"/api/approvals/{card['id']}/approve")
    assert failed_reason(tk) == "뚝딱 서버가 지금 답하지 않아서 시작하지 못했어요. 차감된 크레딧은 없어요. 잠시 뒤에 다시 말씀해 주세요."
    looked = [p for _, p, _ in tk.world.requests if p.endswith("/background_tasks") or p.endswith("/credit-balance")]
    assert len(looked) >= 4 and tk.world.balance() == 1240              # 작업이 생겼는지와 잔액을 확인한 뒤에 한 말이다
    assert tk.c.get("/api/approvals").json()[0]["status"] == "failed"   # 승인 카드에도 끝내지 못한 것으로 남는다


def test_closing_a_stalled_job_is_retried_until_it_works(tk, monkeypatch):
    monkeypatch.setattr(generation, "STALL_SEC", 0.4)
    tk.world.item_sec, tk.world.cancel_down = 30, 2                      # 진행이 없고, 닫기 요청은 두 번 실패한다
    card = ask(tk)
    tk.c.post(f"/api/approvals/{card['id']}/approve")
    task = finished(tk)
    cancels = [p for _, p, _ in tk.world.requests if p.endswith("/cancel-task")]
    assert len(cancels) == 3 and task["status"] == "failed" and task["outcome"]["stalled"]
    assert task["outcome"]["refunded"] == 450 and tk.world.balance() == 1240


def test_stop_pressed_after_everything_was_made_is_not_reported_as_stopped(tk, monkeypatch):
    tk.world.item_sec = 0.3
    card = ask(tk, types=[{"type_id": 12}], count=4)
    tk.c.post(f"/api/approvals/{card['id']}/approve")
    task = wait_for(lambda: (t := tk.c.get("/api/tasks").json()) and t[0])
    monkeypatch.setattr(generation.tukddak, "cancel", lambda job: {"success": True, "cancelled": False})     # 이미 다 만들어 묶는 중이라 뚝딱이 받지 않았다
    assert tk.c.post(f"/api/tasks/{task['id']}/cancel").json() == {"ok": False}
    task = finished(tk)
    assert task["status"] == "done" and task["outcome"]["headline"] == "변형문제 4문항 다 만들었어요." and not task["outcome"]["cancelled"]


def test_a_missing_job_record_is_not_reported_as_no_charge(tk, monkeypatch):
    monkeypatch.setattr(generation, "MISSING_READS", 3)
    tk.world.item_sec = 30
    card = ask(tk, types=[{"type_id": 12}], count=4)
    tk.c.post(f"/api/approvals/{card['id']}/approve")
    wait_for(lambda: tk.c.get("/api/tasks").json())
    tk.world.background_tasks.clear()                                    # 뚝딱에서 그 작업의 기록이 보이지 않는다
    task = finished(tk)
    assert task["status"] == "failed" and "기록을 찾지 못해" in task["outcome"]["headline"] and "크레딧이 차감됐을 수 있으니" in task["outcome"]["headline"]
    assert task["outcome"]["charged"] == 60 and "차감된 크레딧은 없어요" not in task["outcome"]["headline"]


def test_watching_gives_up_after_a_limit_instead_of_spinning_forever(tk, monkeypatch):
    monkeypatch.setattr(generation, "MAX_WATCH_SEC", 1)
    tk.world.item_sec = 30
    card = ask(tk, types=[{"type_id": 12}], count=4)
    tk.c.post(f"/api/approvals/{card['id']}/approve")
    task = finished(tk)
    assert task["status"] == "failed" and "너무 오래 걸려서 더는 지켜보지 못했어요" in task["result"]
    tk.world.item_sec = 0.001


def test_padded_refs_missing_refs_and_free_failures_read_right(tk):
    tk.world.item_sec, tk.world.fail_next = 0.03, 1
    assert generation.clean_refs(["q:2-2026-09-18", "q:2-2026-9-18", "nonsense"]) == ["q:2-2026-9-18"]
    gone = f"ext:{EXT_SOURCE}:9"
    with db.acting_as(TEACHER):
        p = generation.plan({"kind": "variant", "refs": ["q:2-2026-09-18", gone], "types": [{"type_id": 12}, {"type_id": 10}]})
    rows = dict(generation.rows_of(p))
    assert p["refs"] == ["q:2-2026-9-18"] and p["credits"] == 0 and rows["빠진 지문"] == "1개 (뚝딱에서 찾지 못했어요)"
    card = ask(tk, refs=["q:2-2026-09-18"], types=[{"type_id": 12}, {"type_id": 10}], count=None)
    assert card["title"] == "크레딧 없이 만들까요?"                       # 이미 가진 원본에서 만드는 변형이라 차감이 없다
    tk.c.post(f"/api/approvals/{card['id']}/approve")
    assert finished(tk)["outcome"]["headline"] == "변형문제 1문항 완성했어요. 1문항은 만들지 못했어요."      # 돌려줄 크레딧이 없으면 문장을 여기서 닫는다


def test_a_tukddak_hiccup_while_planning_a_suggestion_keeps_the_other_suggestions(tk, monkeypatch):
    def boom():
        raise generation.TukddakError("UNREACHABLE", "뚝딱에 닿지 못했어요")

    plain = {**CARD, "category": "deadline", "title": "생활기록부 마감을 챙겨 드릴 수 있어요.", "body": "금요일이 마감이에요. 정리해 둘까요?", "dedupe_key": "deadline:x", "generation": None}
    monkeypatch.setattr(generation, "proactive_context", lambda: None)
    monkeypatch.setattr(generation, "saved_ranges", boom)
    tk.fake.json_responses.append({"cards": [CARD, plain]})
    tk.c.post("/api/cards/generate")
    cards = wait_for(lambda: tk.c.get("/api/cards").json())
    assert [c["title"] for c in cards] == [plain["title"]]               # 자료 제안만 빠지고 다른 제안은 그대로 건넨다
