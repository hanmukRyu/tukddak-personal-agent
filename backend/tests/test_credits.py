"""이 앱에서 크레딧 충전하기: 부족 카드 → 주문 → 승인 → 대화에 결과 → 멈췄던 부탁 이어 가기. 뚝딱은 흉내 서버(evals/tukddak_stub.py)가 맡는다."""

import dataclasses
import json

import httpx
import pytest

from app import credits, db
from evals.tukddak_stub import OTHER
from tests.test_generation import ask, call, say, tk  # noqa: F401  (tk 는 fixture)
from app.llm import LLMResult

PAY = "/functions/v1/payment-confirm"


def keys(monkeypatch, client: str | None, secret: str | None = None) -> None:
    monkeypatch.setattr(credits, "settings", dataclasses.replace(credits.settings, toss_client_key=client, toss_secret_key=secret))


@pytest.fixture
def live(tk, monkeypatch):  # noqa: F811
    keys(monkeypatch, "live_gck_stub")
    return tk


def short_card(tk, **gen) -> dict:  # noqa: F811
    """100문항(1,500크레딧)을 부탁해 잔액 1,240 으로는 모자라게 한다. 서버가 줄여 띄운 확인 카드를 돌려준다(위에 부족 카드가 붙는다: above)."""
    return ask(tk, **{"types": [{"type_id": 12}], "count": 100, **gen})


def paid(tk, pack: str = "pack3000") -> dict:  # noqa: F811
    """팩을 골라 주문하고, 토스가 결제를 마치고 돌려보낸 것처럼 승인을 부른다."""
    o = tk.c.post("/api/credits/orders", json={"pack_id": pack}).json()
    r = tk.c.post("/api/credits/confirm", json={"payment_key": "pay_1", "order_id": o["order_id"], "amount": o["amount"]})
    assert r.status_code == 200, r.text
    return {**r.json(), "order": o}


def pending(tk) -> dict | None:  # noqa: F811
    """크레딧이 모자라 멈춰 둔 부탁(app/credits.py 의 remember)."""
    with db.acting_as(db.one("select user_id from threads where id=:t", t=tk.thread)["user_id"]):
        return db.ukv_get("charge:pending")


def events(tk, kind: str) -> list[dict]:  # noqa: F811
    return [r["meta"] for r in db.q("select meta from messages where meta->>'kind'=:k order by id", k=kind)]


def pay_calls(tk) -> list[dict]:  # noqa: F811
    return [b for _, p, b in tk.world.requests if p == PAY]


# ---------------------------------------------------------------- 꺼져 있을 때

def test_without_a_key_nothing_changes(tk):  # noqa: F811
    card = short_card(tk)
    assert card["above"]["charge"] is False and card["above"]["short"] == 260
    assert "PC 의 뚝딱 웹에서 크레딧을 채워 주세요" in json.loads(tk.fake.seen_inputs[-1][-1]["output"])["prepared"]
    assert tk.c.get("/api/credits/shop").json() == {"enabled": False}
    assert tk.c.post("/api/credits/orders", json={"pack_id": "pack3000"}).status_code == 409


def test_a_test_client_key_without_its_secret_is_off(tk, monkeypatch):  # noqa: F811
    keys(monkeypatch, "test_gck_x")
    assert tk.c.get("/api/credits/shop").json() == {"enabled": False}
    keys(monkeypatch, "test_gck_x", "live_gsk_y")      # 테스트 화면 열쇠에 라이브 비밀 열쇠: 짝이 아니다
    assert tk.c.get("/api/credits/shop").json() == {"enabled": False}


# ---------------------------------------------------------------- 크레딧이 모자랄 때

def test_shortage_shows_a_charge_card_and_tells_the_model(live):
    card = short_card(live)
    assert card["above"] == {"kind": "credit_short", "needed": 1500, "balance": 1240, "short": 260, "charge": True, "asked": "변형문제 100문항"}
    assert card["title"] == "1,230크레딧으로 줄여서 만들까요?" and dict(card["rows"])["줄인 곳"] == "100문항 가운데 82문항만"
    given = json.loads(live.fake.seen_inputs[-1][-1]["output"])
    assert given["status"] == "approval_required" and "ui_card" not in given and "above" not in given
    assert "100문항을 다 만드시려면 크레딧을 충전해 주세요." in given["prepared"] and "뚝딱 웹" not in given["prepared"]
    assert live.world.starts() == [] and live.world.balance() == 1240      # 줄인 카드도 '만들기'를 눌러야 시작된다
    assert pending(live)["args"]["count"] == 100


def test_shop_lists_the_packs_the_key_and_the_balance(live):
    shop = live.c.get("/api/credits/shop").json()
    assert shop["enabled"] and shop["test"] is False and shop["client_key"] == "live_gck_stub" and shop["balance"] == 1240
    assert [(p["id"], p["credits"], p["bonus"], p["price"], p["original"]) for p in shop["packs"]] == [
        ("pack3000", 3000, 0, 30000, 30000), ("pack7000", 7000, 1000, 60000, 70000), ("pack13000", 13000, 3000, 100000, 130000)]
    assert len(shop["customer_key"]) >= 2      # 뚝딱의 사용자 id


def test_the_charge_tool_shows_a_card(live):
    live.fake.script = [call("tukddak_credit_shop"), LLMResult("지금 잔액은 1,240크레딧이에요. 아래에서 충전하실 수 있어요.")]
    tool = [e for e in say(live.c, "크레딧 충전해 줘") if e["type"] == "tool"][0]
    assert tool["status"] == "ok" and tool["card"] == {"kind": "credit_shop", "balance": 1240}
    given = json.loads(live.fake.seen_inputs[-1][-1]["output"])
    assert given["balance"] == 1240 and "ui_card" not in given


# ---------------------------------------------------------------- 충전

def test_charging_adds_credits_and_brings_the_request_back(live):
    short_card(live)
    got = paid(live)
    assert got["status"] == "done" and got["granted"] is True and got["balance"] == 4240 and got["resumed"] is True and got["test"] is False
    assert live.world.balance() == 4240
    sent = pay_calls(live)
    assert sent == [{"paymentKey": "pay_1", "orderId": got["order"]["order_id"], "amount": 30000}]
    assert got["order"]["order_id"].startswith("pack3000-q1_") and got["order"]["order_name"] == "뚝딱 Light (크레딧 3,000개)"
    done = events(live, "charge_done")
    assert len(done) == 1 and done[0]["credits"] == 3000 and done[0]["amount"] == 30000 and done[0]["balance"] == 4240 and done[0]["granted"] is True
    nxt = events(live, "approval_next")
    assert len(nxt) == 1 and nxt[0]["approval"]["title"] == "1,500크레딧으로 만들까요?" and nxt[0]["headline"].endswith("이어서 만들까요?")
    cards = live.c.get("/api/approvals").json()      # 줄여 띄웠던 카드는 닫혔다: 부탁한 대로의 카드 한 장만 남는다
    assert [c["status"] for c in cards] == ["pending", "rejected"] and dict(cards[0]["rows"])["크레딧"] == "1,500 (남는 크레딧 2,740)"
    assert cards[0]["above"] is None and "줄인 곳" not in dict(cards[0]["rows"])
    assert live.world.starts() == []      # 만들기는 선생님이 '만들기'를 눌러야 시작된다
    assert [n["title"] for n in live.c.get("/api/notifications").json() if n["kind"] == "charge"] == ["크레딧을 충전했어요"]


def test_the_amount_comes_from_the_server_not_the_screen(live):
    o = live.c.post("/api/credits/orders", json={"pack_id": "pack13000"}).json()
    assert o["amount"] == 100000
    r = live.c.post("/api/credits/confirm", json={"payment_key": "pay_1", "order_id": o["order_id"], "amount": 1000})
    assert r.status_code == 400 and "금액" in r.json()["detail"]
    assert pay_calls(live) == [] and live.world.balance() == 1240
    # 닫힌 주문은 맞는 금액으로 다시 와도 승인하지 않는다
    again = live.c.post("/api/credits/confirm", json={"payment_key": "pay_1", "order_id": o["order_id"], "amount": 100000}).json()
    assert again["status"] == "failed" and pay_calls(live) == []


def test_an_unknown_pack_or_order_is_refused(live):
    assert live.c.post("/api/credits/orders", json={"pack_id": "pack1"}).status_code == 400
    assert live.c.post("/api/credits/confirm", json={"payment_key": "p", "order_id": "pack3000-q1_1_abc", "amount": 30000}).status_code == 404
    o = live.c.post("/api/credits/orders", json={"pack_id": "pack3000"}).json()
    other = live.login(OTHER)      # 남의 주문은 없는 주문이다
    assert other.post("/api/credits/confirm", json={"payment_key": "p", "order_id": o["order_id"], "amount": 30000}).status_code == 404
    assert pay_calls(live) == []


def test_confirming_twice_charges_once(live):
    first = paid(live)
    again = live.c.post("/api/credits/confirm", json={"payment_key": "pay_1", "order_id": first["order"]["order_id"], "amount": 30000}).json()
    assert again["status"] == "done" and again["balance"] == 4240
    assert len(pay_calls(live)) == 1 and live.world.balance() == 4240 and len(events(live, "charge_done")) <= 1


def test_a_refused_payment_adds_nothing_and_says_so(live):
    short_card(live)
    live.world.pay_error = "REJECT_CARD_COMPANY"
    got = paid(live)
    assert got["status"] == "failed" and "나간 돈은 없어요" in got["message"]
    assert live.world.balance() == 1240 and events(live, "charge_done") == [] and events(live, "approval_next") == []
    assert [n["title"] for n in live.c.get("/api/notifications").json() if n["kind"] == "charge_failed"] == ["결제가 완료되지 않았어요"]


def test_a_lost_reply_is_settled_from_the_payment_record(live):
    short_card(live)
    live.world.pay_lose_reply = True      # 뚝딱이 결제를 기록하고 크레딧도 줬는데 답이 500 으로 왔다
    got = paid(live)
    assert got["status"] == "done" and got["granted"] is True and got["balance"] == 4240 and got["resumed"] is True
    assert len(pay_calls(live)) == 1      # 다시 승인하지 않는다


def test_an_unknown_outcome_is_reported_not_retried(live, monkeypatch):
    from app import tukddak

    def boom(name, body=None, timeout=60.0):
        raise tukddak.TukddakError("NO_REPLY", "뚝딱의 답을 받지 못했어요")
    monkeypatch.setattr(tukddak, "fn", boom)
    got = paid(live)
    assert got["status"] == "uncertain" and "뚝딱의 크레딧 내역" in got["message"]
    done = events(live, "charge_done")
    assert done == [] or done[0]["status"] == "uncertain"      # 대화 구간이 없으면 알림으로만 남는다
    assert [n["title"] for n in live.c.get("/api/notifications").json() if n["kind"] == "charge"] == ["결제를 확인하지 못했어요"]
    again = live.c.post("/api/credits/confirm", json={"payment_key": "pay_1", "order_id": got["order"]["order_id"], "amount": 30000}).json()
    assert again["status"] == "uncertain"


def test_an_order_stuck_mid_confirm_is_looked_up_not_confirmed_again(live):
    """승인하다 서버가 멈춰 주문이 '확인 중'으로 남았다. 다시 열면 뚝딱의 결제 기록에서 찾아 결과를 알린다."""
    short_card(live)
    o = live.c.post("/api/credits/orders", json={"pack_id": "pack3000"}).json()
    db.q("update credit_orders set status='confirming', payment_key='pay_1', claimed_at=now() - interval '10 seconds' where order_id=:o", o=o["order_id"])
    body = {"payment_key": "pay_1", "order_id": o["order_id"], "amount": 30000}
    assert live.c.post("/api/credits/confirm", json=body).json()["status"] == "confirming"      # 방금 시작한 승인은 기다린다
    db.q("update credit_orders set claimed_at=now() - interval '5 minutes' where order_id=:o", o=o["order_id"])
    got = live.c.post("/api/credits/confirm", json=body).json()      # 뚝딱에 기록이 없다: 모른다고 남긴다
    assert got["status"] == "uncertain" and pay_calls(live) == []
    # 뚝딱이 결제를 기록하고 크레딧도 준 뒤에 멈춘 경우
    o2 = live.c.post("/api/credits/orders", json={"pack_id": "pack3000"}).json()
    live.world.payments.append({"id": "p2", "user_id": live.world.ledger[0]["user_id"], "order_id": o2["order_id"], "status": "confirmed",
                                "credits_granted": True, "credits_to_grant": 3000})
    db.q("update credit_orders set status='confirming', payment_key='pay_2', claimed_at=now() - interval '5 minutes' where order_id=:o", o=o2["order_id"])
    got = live.c.post("/api/credits/confirm", json={**body, "order_id": o2["order_id"]}).json()
    assert got["status"] == "done" and got["granted"] is True and pay_calls(live) == []
    assert [m["status"] for m in events(live, "charge_done")] == ["uncertain", "done"]


def test_paid_but_credits_not_yet_in_is_not_called_a_charge(live):
    short_card(live)
    live.world.pay_defer = True
    got = paid(live)
    assert got["status"] == "done" and got["granted"] is False and "크레딧이 아직 들어오지 않았어요" in got["message"]
    done = events(live, "charge_done")
    assert done[0]["granted"] is False and events(live, "approval_next") == []
    assert [n["title"] for n in live.c.get("/api/notifications").json() if n["kind"] == "charge"] == ["결제는 됐는데 크레딧이 아직이에요"]


def test_still_short_after_charging_says_how_much(live):
    live.world.ledger.append({"id": "x", "user_id": live.world.ledger[0]["user_id"], "amount": -1200, "type": "use", "reference_id": None, "description": "시험용"})
    card = short_card(live, count=250)      # 250문항 × 15 = 3,750. 잔액 40
    assert card["above"]["short"] == 3710 and dict(card["rows"])["자료"] == "변형문제 2문항"
    got = paid(live)                        # +3,000 → 3,040. 아직 710 모자라다: 이번 잔액으로 다시 줄인 카드가 뜬다
    assert got["status"] == "done" and got["granted"] is True and got["resumed"] is True
    [nxt] = events(live, "approval_next")
    assert "710크레딧이 모자라요" in nxt["headline"] and "변형문제 202문항(3,030크레딧)을 만들 수 있어요" in nxt["headline"]
    assert nxt["approval"]["above"]["short"] == 710 and nxt["approval"]["title"] == "3,030크레딧으로 줄여서 만들까요?"
    assert [r["status"] for r in db.q("select status from approvals order by id")] == ["rejected", "pending"]
    assert pending(live)["args"]["count"] == 250      # 더 충전하면 다시 이어 준다


def test_a_cancelled_payment_closes_the_order(live):
    o = live.c.post("/api/credits/orders", json={"pack_id": "pack3000"}).json()
    got = live.c.post("/api/credits/fail", json={"order_id": o["order_id"], "code": "PAY_PROCESS_CANCELED", "message": "사용자가 결제를 취소했습니다"}).json()
    assert got["status"] == "failed"
    assert [n["title"] for n in live.c.get("/api/notifications").json() if n["kind"] == "charge_failed"] == ["결제를 취소했어요"]
    late = live.c.post("/api/credits/confirm", json={"payment_key": "pay_1", "order_id": o["order_id"], "amount": 30000}).json()
    assert late["status"] == "failed" and pay_calls(live) == [] and live.world.balance() == 1240


# ---------------------------------------------------------------- 코드 리뷰에서 나온 것 (2026-12-05)

def test_saying_charge_after_the_shortage_card_still_brings_the_request_back(live):
    """부족 카드를 본 선생님이 버튼 대신 "충전해 줘"라고 말해도, 충전 뒤에 멈췄던 부탁의 확인 카드가 돌아온다."""
    short_card(live)
    live.fake.script = [call("tukddak_credit_shop"), LLMResult("아래에서 충전하실 수 있어요.")]
    say(live.c, "크레딧 충전해 줘", live.thread)
    assert pending(live)["args"]["count"] == 100
    got = paid(live)
    assert got["resumed"] is True and len(events(live, "approval_next")) == 1


def test_a_request_made_smaller_is_not_brought_back_after_charging(live):
    """모자라서 줄여 만든 뒤에 충전하면, 처음의 큰 부탁을 다시 띄우지 않는다(같은 자료를 또 만들게 된다)."""
    short_card(live)
    live.fake.script = [call("tukddak_generate", kind="variant", refs=[f"ext:{credits_ext()}:{i}" for i in range(4)], types=[{"type_id": 12}], count=10), LLMResult("10문항으로 줄였어요.")]
    assert [e for e in say(live.c, "10문항만 만들어 줘", live.thread) if e["type"] == "approval"]
    assert pending(live)["args"] is None
    got = paid(live)
    assert got["status"] == "done" and got["granted"] is True and "resumed" not in got and events(live, "approval_next") == []


def credits_ext() -> str:
    from evals.tukddak_stub import EXT_SOURCE

    return EXT_SOURCE


def test_a_stuck_order_is_settled_in_the_background_without_the_screen_asking_again(live):
    """승인하다 서버가 멈춘 주문은 화면이 다시 묻지 않아도(주소의 결제 값은 이미 지워졌다) 스케줄러가 결과를 찾아 대화와 알림에 남긴다."""
    from app import workflows

    short_card(live)
    o = live.c.post("/api/credits/orders", json={"pack_id": "pack3000"}).json()
    live.world.payments.append({"id": "p1", "user_id": live.world.ledger[0]["user_id"], "order_id": o["order_id"], "status": "confirmed",
                                "credits_granted": True, "credits_to_grant": 3000})
    db.q("update credit_orders set status='confirming', payment_key='pay_1', claimed_at=now() - interval '30 seconds' where order_id=:o", o=o["order_id"])
    user = db.one("select user_id from credit_orders where order_id=:o", o=o["order_id"])["user_id"]
    with db.acting_as(user):
        workflows._tick_user(proactive=False)
        assert db.one("select status from credit_orders where order_id=:o", o=o["order_id"])["status"] == "confirming"      # 승인하는 중일 수 있는 동안은 건드리지 않는다
        db.q("update credit_orders set claimed_at=now() - interval '5 minutes' where order_id=:o", o=o["order_id"])
        workflows._tick_user(proactive=False)
        workflows._tick_user(proactive=False)      # 한 번만 남긴다
    assert db.one("select status from credit_orders where order_id=:o", o=o["order_id"])["status"] == "done"
    assert [m["status"] for m in events(live, "charge_done")] == ["done"] and pay_calls(live) == []
    assert [n["title"] for n in live.c.get("/api/notifications").json() if n["kind"] == "charge"] == ["크레딧을 충전했어요"]


def test_fail_on_an_order_that_is_not_open_says_nothing(live):
    """이미 결과가 난 주문이나 없는 주문의 실패 주소를 열어도 "나간 돈은 없어요"라고 남기지 않고, 주소에 실린 글을 알림에 싣지 않는다."""
    got = paid(live)
    r = live.c.post("/api/credits/fail", json={"order_id": got["order"]["order_id"], "code": "X", "message": "아무 글"}).json()
    assert r["status"] == "done" and r["granted"] is True
    assert live.c.post("/api/credits/fail", json={"order_id": "pack3000-q1_1_none", "code": "X", "message": "아무 글"}).json()["status"] == "unknown"
    assert [n for n in live.c.get("/api/notifications").json() if n["kind"] == "charge_failed"] == []
    assert db.one("select status from credit_orders where order_id=:o", o=got["order"]["order_id"])["status"] == "done"


def test_when_tukddak_kept_no_record_the_teacher_is_told_to_ask_now(live, monkeypatch):
    """토스 승인은 됐는데 뚝딱이 결제 기록을 남기지 못했다(sync_status=failed): 기록이 남아 있다고 하지 않고 바로 문의하게 한다. 잔액 0 을 그대로 믿지도 않는다."""
    from app import tukddak

    answers = [{"billing": {"sync_status": "failed", "creditBalance": 0}}, {"billing": {"sync_status": "ok", "creditBalance": 0}}]
    real = tukddak.fn
    monkeypatch.setattr(tukddak, "fn", lambda name, body=None, timeout=60.0: answers.pop(0) if name == "payment-confirm" else real(name, body, timeout))
    got = paid(live)
    assert got["status"] == "done" and got["granted"] is False and "기록이 남지 않아" in got["message"] and got["order"]["order_id"] in got["message"]
    assert "결제 기록은 뚝딱에 남아 있어요" not in got["message"]
    got = paid(live)
    assert got["granted"] is True and got["balance"] == 1240      # 뚝딱이 잔액을 읽지 못해 0 을 줬다. 다시 읽은 값을 쓴다


# ---------------------------------------------------------------- 테스트 열쇠

@pytest.fixture
def toss(monkeypatch):
    """토스의 승인 API 흉내. 받은 요청을 적어 둔다."""
    seen: list[dict] = []
    state = {"status": 200, "body": {"status": "DONE", "method": "카드"}}

    def post(url, **kw):
        seen.append({"url": url, **kw})
        return httpx.Response(state["status"], json=state["body"])
    monkeypatch.setattr(credits.httpx, "post", post)
    return seen, state


def test_test_keys_confirm_with_toss_and_add_no_credits(tk, monkeypatch, toss):  # noqa: F811
    seen, _ = toss
    keys(monkeypatch, "test_gck_docs", "test_gsk_docs")
    short_card(tk)
    assert tk.c.get("/api/credits/shop").json()["test"] is True
    got = paid(tk)
    assert got["status"] == "done" and got["test"] is True and got["granted"] is False and "들어온 크레딧도 없어요" in got["message"]
    assert seen[0]["url"] == credits.TOSS_CONFIRM and seen[0]["auth"] == ("test_gsk_docs", "")
    assert seen[0]["json"] == {"paymentKey": "pay_1", "orderId": got["order"]["order_id"], "amount": 30000}
    assert pay_calls(tk) == [] and tk.world.balance() == 1240      # 뚝딱은 이 결제를 모른다
    done = events(tk, "charge_done")
    assert done[0]["test"] is True and done[0]["granted"] is False and events(tk, "approval_next") == []
    assert [n["title"] for n in tk.c.get("/api/notifications").json() if n["kind"] == "charge"] == ["테스트 결제를 마쳤어요"]


def test_test_keys_report_a_toss_refusal(tk, monkeypatch, toss):  # noqa: F811
    _, state = toss
    state.update(status=400, body={"code": "INVALID_REQUEST", "message": "잘못된 요청입니다."})
    keys(monkeypatch, "test_gck_docs", "test_gsk_docs")
    got = paid(tk)
    assert got["status"] == "failed" and got["message"] == "잘못된 요청입니다."
