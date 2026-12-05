"""크레딧이 모자랄 때: 서버가 지금 잔액으로 만들 수 있는 구성을 계산해 확인 카드로 권하고, 충전을 함께 권한다.
무엇을 줄일지와 숫자는 서버(app/generation.py 의 _fit, short)가 정한다. 뚝딱은 흉내 서버(evals/tukddak_stub.py)가 맡는다."""

import dataclasses
import json
import uuid

import pytest

from app import credits, db, generation
from app.llm import LLMResult
from evals.tukddak_stub import TEACHER
from tests.conftest import wait_for
from tests.test_generation import EXT, call, say, tk  # noqa: F401  (tk 는 fixture)

MOCK = [f"q:2-2026-9-{n}" for n in range(30, 37)]      # 2026년 9월 고2 모의고사 30~36번: 지문 7개


def keys(monkeypatch, client: str | None) -> None:
    monkeypatch.setattr(credits, "settings", dataclasses.replace(credits.settings, toss_client_key=client, toss_secret_key=None))


def set_balance(tk, amount: int, user: str = TEACHER) -> None:  # noqa: F811
    tk.world.ledger.append({"id": str(uuid.uuid4()), "user_id": user, "amount": amount - tk.world.balance(user), "type": "use", "reference_id": None, "description": "시험용"})


def pending(tk) -> dict | None:  # noqa: F811
    """크레딧이 모자라 멈춰 둔 부탁(app/credits.py 의 remember)."""
    with db.acting_as(db.one("select user_id from threads where id=:t", t=tk.thread)["user_id"]):
        return db.ukv_get("charge:pending")


def as_teacher():
    """요청 밖에서 뚝딱을 읽을 때: 김 선생님으로 읽는다."""
    return db.acting_as(db.one("select user_id from connections limit 1")["user_id"])


def make(tk, text: str = "만들어 줘", **gen) -> dict:  # noqa: F811
    """만들기 도구를 부른다. 화면 이벤트, 확인 카드(있으면), 모델이 받은 도구 결과를 돌려준다."""
    tk.fake.script = [call("tukddak_generate", **gen), LLMResult("네.")]
    events = say(tk.c, text)
    tk.thread = next(e["thread_id"] for e in events if e["type"] == "thread")
    return {"events": events, "card": next((e["approval"] for e in events if e["type"] == "approval"), None),
            "tool": next((e for e in events if e["type"] == "tool" and e["name"] == "tukddak_generate"), None),
            "given": json.loads(tk.fake.seen_inputs[-1][-1]["output"])}


# ---------------------------------------------------------------- 워크북

def test_workbook_shortage_offers_what_the_balance_can_make(tk):  # noqa: F811
    """2026-12-05 에 있었던 일: 잔액 20 으로 모의고사 지문 7개의 워크북(기본 유형 3가지, 210크레딧)을 부탁했다."""
    set_balance(tk, 20)
    got = make(tk, kind="workbook", refs=MOCK)
    card, rows = got["card"], dict(got["card"]["rows"])
    assert card["title"] == "20크레딧으로 줄여서 만들까요?" and card["labels"] == ["바꾸기", "만들기"] and card["status"] == "pending"
    assert rows["자료"] == "워크북 2개" and rows["범위"] == "2026년 9월 고2 모의고사 30번" and rows["크레딧"] == "20 (남는 크레딧 0)"
    assert rows["줄인 곳"] == "지문 7개 가운데 1개만\n유형 3가지 가운데 2가지만"
    assert card["above"] == {"kind": "credit_short", "needed": 210, "balance": 20, "short": 190, "charge": False, "asked": "워크북 21개"}
    # 모델은 숫자를 받아 적기만 한다: 서버가 계산한 문장을 그대로 말하라고 받았다
    given = got["given"]
    assert given["status"] == "approval_required"
    assert ('"워크북 21개에는 210크레딧이 필요한데 지금 잔액은 20크레딧이라 190크레딧이 모자라요. 지금 잔액으로는 지문 1개에 유형 2가지로 워크북 2개(20크레딧)를 만들 수 있어요. '
            '아래 카드에 그렇게 줄여 뒀어요. 21개를 다 만드시려면 PC 의 뚝딱 웹에서 크레딧을 채워 주세요."') in given["prepared"]
    # 누르기 전에는 아무것도 나가지 않았다
    assert tk.world.starts() == [] and tk.world.balance() == 20
    # '만들기'를 누르면 카드에 적힌 그대로 만들어지고 그만큼만 차감된다
    assert tk.c.post(f"/api/approvals/{card['id']}/approve").json() == {"ok": True}
    task = wait_for(lambda: (t := tk.c.get("/api/tasks").json()) and t[0]["status"] not in ("queued", "running") and t[0], timeout=30)
    [req] = tk.world.starts()
    assert len(req["items"]) == 2 and {i["source_title"] for i in req["items"]} == {"2026년 9월 고2 모의고사 30번 문제"}      # 30번 지문 하나에 유형 두 가지
    assert task["outcome"]["charged"] == 20 and tk.world.balance() == 0


def test_workbook_keeps_every_type_when_one_passage_fits(tk):  # noqa: F811
    set_balance(tk, 75)      # 워크북 7개까지: 지문 2개 × 유형 3가지 = 6개(60크레딧)
    got = make(tk, kind="workbook", refs=MOCK)
    rows = dict(got["card"]["rows"])
    assert rows["자료"] == "워크북 6개" and rows["범위"] == "2026년 9월 고2 모의고사 30-31번" and rows["줄인 곳"] == "지문 7개 가운데 2개만"
    assert rows["크레딧"] == "60 (남는 크레딧 15)" and got["card"]["title"] == "60크레딧으로 줄여서 만들까요?"
    fit = db.one("select args from approvals where id=:i", i=got["card"]["id"])["args"]["_fit"]
    with as_teacher():      # 남은 부탁: 나머지 지문 5개에 유형 세 가지 그대로
        assert fit["rest"]["refs"] == generation.plan({"kind": "workbook", "refs": MOCK[2:], "types": ["vocab_test"]})["refs"] and len(fit["rest"]["types"]) == 3


# ---------------------------------------------------------------- 변형문제

def test_variant_shortage_cuts_the_count(tk):  # noqa: F811
    set_balance(tk, 100)      # 등록 지문 변형은 한 문항에 15: 6문항(90)
    got = make(tk, kind="variant", refs=EXT, types=[{"type_id": 12, "count": 20}, {"type_id": 10, "count": 10}], count=30, difficulty="상")
    card, rows = got["card"], dict(got["card"]["rows"])
    assert card["title"] == "90크레딧으로 줄여서 만들까요?" and rows["자료"] == "변형문제 6문항" and rows["줄인 곳"] == "30문항 가운데 6문항만"
    assert rows["유형"].split("\n") == ["빈칸 › 낱말 4", "어법 › 밑줄 판별(틀린 것) 2"] and rows["난이도"] == "상" and rows["크레딧"] == "90 (남는 크레딧 10)"      # 부탁한 비율(20:10)대로 줄인다
    rest = db.one("select args from approvals where id=:i", i=card["id"])["args"]["_fit"]["rest"]
    assert rest["types"] == [{"type_id": 12, "count": 16}, {"type_id": 10, "count": 8}] and rest["refs"] == EXT      # 남는 부탁: 유형마다 부탁한 수에서 만든 수를 뺀 것
    assert card["above"]["needed"] == 450 and card["above"]["short"] == 350 and card["above"]["asked"] == "변형문제 30문항"
    assert "지금 잔액으로는 변형문제 6문항(90크레딧)을 만들 수 있어요." in got["given"]["prepared"]
    assert tk.c.post(f"/api/approvals/{card['id']}/approve").json() == {"ok": True}
    wait_for(lambda: (t := tk.c.get("/api/tasks").json()) and t[0]["status"] not in ("queued", "running"), timeout=30)
    assert len(tk.world.starts()[0]["items"]) == 6 and tk.world.balance() == 10


def test_variant_drops_types_when_fewer_items_than_types(tk):  # noqa: F811
    set_balance(tk, 12)      # 모의고사 변형은 한 문항에 5: 2문항
    got = make(tk, kind="variant", refs=MOCK, types=[{"type_id": 12}, {"type_id": 10}, {"type_id": 15}], count=21)
    rows = dict(got["card"]["rows"])
    assert rows["자료"] == "변형문제 2문항" and rows["줄인 곳"] == "21문항 가운데 2문항만\n유형 3가지 가운데 2가지만" and rows["크레딧"] == "10 (남는 크레딧 2)"


def test_free_items_from_owned_originals_count_as_affordable(tk, monkeypatch):  # noqa: F811
    """이미 가진 원본에서 만드는 변형은 차감이 없다. 줄인 구성의 크레딧도 실제로 차감될 만큼만 센다."""
    set_balance(tk, 12)
    tk.c.get("/api/me")      # 로그인한 선생님의 연결이 적힌 뒤에 읽는다
    with as_teacher():
        first = generation.resolve(MOCK[:1])[0]["original_question_id"]
    monkeypatch.setattr(generation.tukddak, "owned_originals", lambda ids: {first} & set(ids))
    got = make(tk, kind="variant", refs=MOCK, types=[{"type_id": 12}], count=7)      # 7지문에 하나씩: 30번은 무료, 나머지 6개는 5씩 = 30
    args = db.one("select args from approvals where id=:i", i=got["card"]["id"])["args"]
    assert got["card"]["above"]["needed"] == 30 and args["credits"] <= 12 and args["credits"] == generation._cost(args["charges"])
    assert args["total"] == len(args["slots"]) and args["free_owned"] == args["total"] - sum(args["charges"].values())


# ---------------------------------------------------------------- 하나도 만들 수 없을 때

@pytest.mark.parametrize("gen,balance,needed", [({"kind": "workbook", "refs": MOCK}, 9, 210), ({"kind": "variant", "refs": EXT, "count": 4, "types": [{"type_id": 12}]}, 14, 60),
                                                ({"kind": "variant", "refs": MOCK, "count": 7, "types": [{"type_id": 12}]}, 0, 35)])
def test_below_the_smallest_unit_only_tells_and_points_to_charging(tk, gen, balance, needed):  # noqa: F811
    set_balance(tk, balance)
    got = make(tk, **gen)
    assert got["card"] is None and tk.c.get("/api/approvals").json() == []
    tool = got["tool"]
    assert tool["status"] == "error" and tool["summary"] == "크레딧이 모자라요"
    assert tool["card"]["kind"] == "credit_short" and tool["card"]["none"] is True and tool["card"]["charge"] is False
    assert (tool["card"]["needed"], tool["card"]["balance"], tool["card"]["short"]) == (needed, balance, needed - balance)
    given = got["given"]
    assert given["status"] == "error" and given["needed"] == needed and given["balance"] == balance and "ui_card" not in given
    assert "지금 잔액으로는 만들 수 있는 자료가 없어요. 충전은 PC 의 뚝딱 웹에서 하실 수 있어요." in given["message"]
    assert tk.world.starts() == [] and tk.world.balance() == balance


# ---------------------------------------------------------------- 코드 리뷰에서 나온 것 (2026-12-06)

def test_finding_the_smaller_count_is_quick_for_a_big_request():
    """문항 수를 하나씩 줄여 가며 찾는다. 그때마다 문항을 지문에 다 나눠 보면 250문항에서 28초가 걸렸다(확인 카드가 그만큼 늦게 뜬다)."""
    import time

    out = {"kind": "variant", "refs": [f"ext:s:{i}" for i in range(7)], "total": 250, "_seed": 7,
           "types": [{"type_id": i, "count": n} for i, n in zip((12, 10, 15, 17, 18, 22), (42, 42, 42, 42, 41, 41))]}
    passages = [{"kind": "supplementary", "original_question_id": None} for _ in range(7)]
    started = time.time()
    fit = generation._fit({}, out, passages, set(), 30)
    assert time.time() - started < 2
    assert sum(t["count"] for t in fit["args"]["types"]) == 2 and sum(t["count"] for t in fit["rest"]["types"]) == 248


def test_what_is_left_leaves_out_the_passages_already_used(tk):  # noqa: F811
    """지문마다 한 문항씩인 부탁을 줄였으면, 남는 부탁은 아직 쓰지 않은 지문만 가리킨다(같은 지문에 같은 유형을 또 만들지 않게)."""
    set_balance(tk, 17)      # 모의고사 변형은 한 문항에 5: 3문항
    got = make(tk, kind="variant", refs=MOCK, types=[{"type_id": 12}], count=7)
    args = db.one("select args from approvals where id=:i", i=got["card"]["id"])["args"]
    used = {args["refs"][pi] for pi, _ in args["slots"]}
    rest = args["_fit"]["rest"]
    assert args["total"] == 3 and len(used) == 3 and rest["types"] == [{"type_id": 12, "count": 4}]
    assert len(rest["refs"]) == 4 and not set(rest["refs"]) & used and set(rest["refs"]) | used == set(args["refs"])


def test_an_outage_while_making_it_smaller_is_not_called_a_shortage(tk, monkeypatch):  # noqa: F811
    """줄인 구성을 다시 계산하다가 뚝딱이 답하지 않았다. "지금 잔액으로는 만들 수 있는 자료가 없어요"라고 하지 않는다(20크레딧이면 2개를 만들 수 있다)."""
    set_balance(tk, 20)
    real, calls = generation.plan, []

    def plan(a):
        calls.append(a)
        if len(calls) == 2:
            raise generation.Refused("뚝딱 서버가 지금 답하지 않는다. 사용자에게 잠시 뒤에 다시 해 달라고 한다.", ui_summary="뚝딱 서버가 지금 답하지 않아요")
        return real(a)
    monkeypatch.setattr(generation, "plan", plan)
    got = make(tk, kind="workbook", refs=MOCK)
    assert got["card"] is None and got["tool"]["status"] == "error" and got["tool"]["summary"] == "뚝딱 서버가 지금 답하지 않아요" and "card" not in got["tool"]
    assert "만들 수 있는 자료가 없" not in got["given"]["message"] and "needed" not in got["given"]


# ---------------------------------------------------------------- 크레딧이 차감되지 않는 계정

def test_exempt_account_is_never_short(tk):  # noqa: F811
    set_balance(tk, 0)
    tk.world.exempt_until[TEACHER] = "2999-01-01T00:00:00Z"
    got = make(tk, kind="workbook", refs=MOCK)
    card, rows = got["card"], dict(got["card"]["rows"])
    assert card["title"] == "크레딧 없이 만들까요?" and card["above"] is None and "줄인 곳" not in rows
    assert rows["자료"] == "워크북 21개" and rows["크레딧"] == "0 (크레딧이 차감되지 않는 계정이에요)"
    assert "크레딧이 모자라" not in got["given"].get("prepared", "")


# ---------------------------------------------------------------- 충전을 함께 권한다

def test_with_charging_on_the_card_offers_it_and_remembers_the_whole_request(tk, monkeypatch):  # noqa: F811
    keys(monkeypatch, "live_gck_stub")
    set_balance(tk, 20)
    got = make(tk, kind="workbook", refs=MOCK)
    assert got["card"]["above"]["charge"] is True
    assert "21개를 다 만드시려면 크레딧을 충전해 주세요." in got["given"]["prepared"] and "뚝딱 웹" not in got["given"]["prepared"]
    pend = pending(tk)
    assert pend["thread_id"] == tk.thread and pend["needed"] == 210 and pend["args"]["refs"] == MOCK and pend["args"]["kind"] == "workbook"


def test_with_charging_on_and_nothing_affordable_only_charging_is_offered(tk, monkeypatch):  # noqa: F811
    keys(monkeypatch, "live_gck_stub")
    set_balance(tk, 5)
    got = make(tk, kind="workbook", refs=MOCK)
    assert got["card"] is None and got["tool"]["card"] == {"kind": "credit_short", "needed": 210, "balance": 5, "short": 205, "charge": True, "asked": "워크북 21개", "none": True}
    assert "아래 카드에서 충전하시면 바로 이어서 준비할게요." in got["given"]["message"] and "뚝딱 웹" not in got["given"]["message"]


def charge(tk) -> dict:  # noqa: F811
    """팩을 골라 주문하고, 토스가 결제를 마치고 돌려보낸 것처럼 승인을 부른다(3,000크레딧)."""
    o = tk.c.post("/api/credits/orders", json={"pack_id": "pack3000"}).json()
    return tk.c.post("/api/credits/confirm", json={"payment_key": "pay_1", "order_id": o["order_id"], "amount": o["amount"]}).json()


def nexts() -> list[dict]:
    return [r["meta"] for r in db.q("select meta from messages where meta->>'kind'='approval_next' order by id")]


def press(tk, card: dict) -> dict:  # noqa: F811
    assert tk.c.post(f"/api/approvals/{card['id']}/approve").json() == {"ok": True}
    return wait_for(lambda: (t := tk.c.get("/api/tasks").json()) and t[0]["status"] not in ("queued", "running") and t[0], timeout=30)


def test_charging_after_making_the_smaller_one_brings_back_only_the_rest(tk, monkeypatch):  # noqa: F811
    """줄인 카드로 먼저 만들고 나서 충전했다. 처음 부탁을 통째로 다시 띄우면 같은 문항을 두 번 만들게 된다: 남은 것만 띄운다."""
    keys(monkeypatch, "live_gck_stub")
    set_balance(tk, 50)
    got = make(tk, kind="variant", refs=EXT, types=[{"type_id": 12}], count=5)      # 5문항 × 15 = 75. 잔액 50 으로는 3문항
    assert dict(got["card"]["rows"])["자료"] == "변형문제 3문항"
    assert press(tk, got["card"])["outcome"]["charged"] == 45
    assert charge(tk)["resumed"] is True
    [nxt] = nexts()
    assert nxt["headline"].startswith("먼저 만드신 것을 뺀 나머지예요.") and nxt["headline"].endswith("변형문제 2문항, 이어서 만들까요?") and dict(nxt["approval"]["rows"])["자료"] == "변형문제 2문항"
    assert nxt["approval"]["title"] == "30크레딧으로 만들까요?" and nxt["approval"]["above"] is None
    assert len(tk.world.starts()) == 1      # 남은 것도 '만들기'를 눌러야 시작된다


def test_charging_after_a_workbook_cut_in_types_brings_back_the_whole_request_and_says_so(tk, monkeypatch):  # noqa: F811
    """유형까지 줄였던 워크북은 '남은 것'을 한 번의 부탁으로 적을 수 없다. 처음 부탁 그대로 띄우고, 먼저 만든 것이 다시 들어 있다고 알린다."""
    keys(monkeypatch, "live_gck_stub")
    set_balance(tk, 20)
    got = make(tk, kind="workbook", refs=MOCK)
    press(tk, got["card"])
    assert charge(tk)["resumed"] is True
    [nxt] = nexts()
    assert "먼저 만드신 2개도 다시 들어 있어요" in nxt["headline"] and dict(nxt["approval"]["rows"])["자료"] == "워크북 21개"
    assert nxt["approval"]["title"] == "210크레딧으로 만들까요?"


def test_charging_closes_the_smaller_card_that_was_not_pressed(tk, monkeypatch):  # noqa: F811
    keys(monkeypatch, "live_gck_stub")
    set_balance(tk, 20)
    got = make(tk, kind="workbook", refs=MOCK)
    assert charge(tk)["resumed"] is True
    [nxt] = nexts()
    assert nxt["headline"].endswith("이어서 만들까요?") and "먼저 만드신" not in nxt["headline"] and dict(nxt["approval"]["rows"])["자료"] == "워크북 21개"
    assert [(a["id"], a["status"]) for a in tk.c.get("/api/approvals").json()] == [(nxt["approval"]["id"], "pending"), (got["card"]["id"], "rejected")]      # 줄인 카드는 닫혔다
    tk.c.post(f"/api/approvals/{got['card']['id']}/approve")
    assert tk.world.starts() == []      # 닫힌 카드를 눌러도 시작되지 않는다


def test_when_the_whole_request_cannot_be_planned_after_charging_the_smaller_card_stays(tk, monkeypatch):  # noqa: F811
    """충전은 됐는데 부탁한 대로의 계획을 다시 세우지 못했다(뚝딱이 답하지 않는다). 줄인 카드를 먼저 닫아 버리면 카드가 하나도 남지 않는다."""
    keys(monkeypatch, "live_gck_stub")
    set_balance(tk, 20)
    got = make(tk, kind="workbook", refs=MOCK)

    def down(a):
        raise generation.Refused("뚝딱 서버가 지금 답하지 않는다.", ui_summary="뚝딱 서버가 지금 답하지 않아요")
    monkeypatch.setattr(generation, "plan", down)
    out = charge(tk)
    assert out["status"] == "done" and out["granted"] is True and "resumed" not in out and nexts() == []
    assert [(a["id"], a["status"]) for a in tk.c.get("/api/approvals").json()] == [(got["card"]["id"], "pending")]


def test_pressing_the_smaller_card_while_the_charge_is_settling_does_not_bring_the_whole_request_back(tk, monkeypatch):  # noqa: F811
    """충전을 확인하는 사이에 선생님이 줄인 카드의 '만들기'를 눌렀다. 그 카드를 닫지 못했으면 이미 만들기 시작한 것이다: 부탁을 통째로 다시 띄우지 않는다."""
    from app import gateway

    keys(monkeypatch, "live_gck_stub")
    set_balance(tk, 50)
    got = make(tk, kind="variant", refs=EXT, types=[{"type_id": 12}], count=5)

    def pressed_first(approval_id):      # 닫으려는 순간 이미 '만들기'가 눌려 있었다
        db.q("update approvals set status='executing' where id=:i", i=approval_id)
        return False
    monkeypatch.setattr(gateway, "reject_approval", pressed_first)
    assert charge(tk)["resumed"] is True
    [nxt] = nexts()
    assert nxt["headline"].startswith("먼저 만드신 것을 뺀 나머지예요.") and dict(nxt["approval"]["rows"])["자료"] == "변형문제 2문항"


def test_the_suggestion_card_takes_the_same_road_when_the_balance_fell(tk):  # noqa: F811
    """제안 카드의 '만들기'를 눌렀는데 그 사이 잔액이 줄었다: "문항 수를 줄여서 다시 말씀해 주세요"로 끝내지 않고, 줄인 확인 카드를 그 대화에 띄운다."""
    tk.c.get("/api/me")
    with as_teacher():
        shown = generation.plan({"kind": "workbook", "refs": MOCK})
        set_balance(tk, 20)
        out = generation.accept_card({"id": 1, "title": "워크북", "body": "9월 모의고사 워크북을 만들어 둘까요?", "action": {"args": shown}})
        assert out["started"] is False and tk.world.starts() == []
        row = db.one("select args from approvals where id=:i", i=out["approval_id"])
        msg = db.one("select content, meta from messages where thread_id=:t order by id desc limit 1", t=out["thread_id"])
    assert row["args"]["total"] == 2 and row["args"]["_fit"]["short"] == 190
    assert "190크레딧이 모자라요" in msg["content"] and msg["meta"]["tools"][0]["approval"]["above"]["kind"] == "credit_short"


# ---------------------------------------------------------------- 도구 줄에는 모델에게 주는 안내가 보이지 않는다

def test_tool_line_never_shows_what_is_written_for_the_model(tk):  # noqa: F811
    tk.fake.script = [call("tukddak_generate", kind="variant", refs=[]), call("tukddak_generate", kind="quiz", refs=EXT), call("no_such_tool"),
                      call("tukddak_generate", refs=EXT), call("note_get", note_id=999999), LLMResult("네.")]
    events = [e for e in say(tk.c, "만들어 줘") if e["type"] == "tool"]
    assert [e["status"] for e in events] == ["error"] * 5
    assert [e["summary"] for e in events] == ["만들 지문을 아직 찾지 못했어요", "", "", "", "그 메모를 찾지 못했어요"]
    # 모델은 원인과 다음에 할 일을 그대로 받는다
    told = [json.loads(m["output"])["message"] for m in tk.fake.seen_inputs[-1] if m.get("type") == "function_call_output"]
    assert "tukddak_find_material" in told[0] and "tukddak_mock_exam" in told[1] and "도구 목록" in told[2] and "필수 인자" in told[3] and "메모" in told[4]
    for e in events:
        assert not any(w in e["summary"] for w in ("tukddak_", "calendar_", "refs", "한다.", "않는다", "도구", "인자"))
