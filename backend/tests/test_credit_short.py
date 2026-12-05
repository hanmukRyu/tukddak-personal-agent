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
    assert len(req["items"]) == 1 and task["outcome"]["charged"] == 20 and tk.world.balance() == 0


def test_workbook_keeps_every_type_when_one_passage_fits(tk):  # noqa: F811
    set_balance(tk, 75)      # 워크북 7개까지: 지문 2개 × 유형 3가지 = 6개(60크레딧)
    got = make(tk, kind="workbook", refs=MOCK)
    rows = dict(got["card"]["rows"])
    assert rows["자료"] == "워크북 6개" and rows["범위"] == "2026년 9월 고2 모의고사 30-31번" and rows["줄인 곳"] == "지문 7개 가운데 2개만"
    assert rows["크레딧"] == "60 (남는 크레딧 15)" and got["card"]["title"] == "60크레딧으로 줄여서 만들까요?"
    fit = db.one("select args from approvals where id=:i", i=got["card"]["id"])["args"]["_fit"]
    assert fit["rest"]["refs"] == generation.plan({"kind": "workbook", "refs": MOCK[2:], "types": ["vocab_test"]})["refs"] and len(fit["rest"]["types"]) == 3


# ---------------------------------------------------------------- 변형문제

def test_variant_shortage_cuts_the_count(tk):  # noqa: F811
    set_balance(tk, 100)      # 등록 지문 변형은 한 문항에 15: 6문항(90)
    got = make(tk, kind="variant", refs=EXT, types=[{"type_id": 12, "count": 20}, {"type_id": 10, "count": 10}], count=30, difficulty="상")
    card, rows = got["card"], dict(got["card"]["rows"])
    assert card["title"] == "90크레딧으로 줄여서 만들까요?" and rows["자료"] == "변형문제 6문항" and rows["줄인 곳"] == "30문항 가운데 6문항만"
    assert rows["유형"] == "빈칸 › 낱말 3 · 어법 › 밑줄 판별(틀린 것) 3" and rows["난이도"] == "상" and rows["크레딧"] == "90 (남는 크레딧 10)"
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
    owned = generation.plan({"kind": "variant", "refs": MOCK[:1], "count": 1, "types": [{"type_id": 12}]})
    first = generation.resolve(owned["refs"])[0]["original_question_id"]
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
    pend = db.ukv_get("charge:pending")
    assert pend["thread_id"] == tk.thread and pend["needed"] == 210 and pend["args"]["refs"] == MOCK and pend["args"]["kind"] == "workbook"


def test_with_charging_on_and_nothing_affordable_only_charging_is_offered(tk, monkeypatch):  # noqa: F811
    keys(monkeypatch, "live_gck_stub")
    set_balance(tk, 5)
    got = make(tk, kind="workbook", refs=MOCK)
    assert got["card"] is None and got["tool"]["card"] == {"kind": "credit_short", "needed": 210, "balance": 5, "short": 205, "charge": True, "asked": "워크북 21개", "none": True}
    assert "아래 카드에서 충전하시면 바로 이어서 준비할게요." in got["given"]["message"] and "뚝딱 웹" not in got["given"]["message"]


# ---------------------------------------------------------------- 도구 줄에는 모델에게 주는 안내가 보이지 않는다

def test_tool_line_never_shows_what_is_written_for_the_model(tk):  # noqa: F811
    tk.fake.script = [call("tukddak_generate", kind="variant", refs=[]), call("tukddak_generate", kind="quiz", refs=EXT), call("no_such_tool"),
                      call("tukddak_generate", refs=EXT), call("calendar_update", event_id="없는 일정", summary="x"), LLMResult("네.")]
    events = [e for e in say(tk.c, "만들어 줘") if e["type"] == "tool"]
    assert [e["status"] for e in events] == ["error"] * 5
    assert [e["summary"] for e in events] == ["만들 지문을 아직 찾지 못했어요", "", "", "", "그 일정을 찾지 못했어요"]
    # 모델은 원인과 다음에 할 일을 그대로 받는다
    told = [json.loads(m["output"])["message"] for m in tk.fake.seen_inputs[-1] if m.get("type") == "function_call_output"]
    assert "tukddak_find_material" in told[0] and "tukddak_mock_exam" in told[1] and "도구 목록" in told[2] and "필수 인자" in told[3] and "calendar_list" in told[4]
    for e in events:
        assert not any(w in e["summary"] for w in ("tukddak_", "calendar_", "refs", "한다.", "않는다", "도구", "인자"))
