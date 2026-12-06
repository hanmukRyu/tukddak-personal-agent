"""이 앱에서 뚝딱 크레딧을 충전한다. 설계: docs/superpowers/specs/2026-12-04-credit-charge-design.md

흐름: 화면이 팩을 고른다 → 서버가 주문 번호와 금액을 정해 적는다(create_order) → 화면이 토스 결제위젯으로 결제한다
→ 토스가 화면을 돌려보내면 서버가 승인한다(confirm) → 대화에 결과를 남기고, 크레딧이 모자라 멈췄던 부탁의 확인 카드를 다시 띄운다.

열쇠로 두 방식이 갈린다(settings.toss_client_key).
- 라이브(live_…): 승인과 크레딧 지급을 뚝딱의 payment-confirm 이 한다. 선생님의 토큰으로 부르므로 뚝딱 웹에서 결제한 것과 똑같이 기록된다.
- 테스트(test_…): 이 서버가 테스트 비밀 열쇠로 토스에 직접 승인한다. 뚝딱은 이 결제를 모르므로 크레딧이 들어오지 않는다. 화면과 대화에 그렇다고 적는다.
  뚝딱의 payment-confirm 은 뚝딱의 비밀 열쇠(라이브)로 승인하므로 테스트 결제를 받아 주지 않는다.
열쇠가 없으면 기능 전체가 꺼지고, 크레딧이 모자랄 때는 예전처럼 뚝딱 웹에서 채우라고 안내한다.

지키는 것
- 금액과 주문 번호는 서버가 정한다. 화면이 돌려준 금액은 적어 둔 값과 같은지 견주는 데만 쓴다.
- 한 주문은 한 번만 승인한다(pending → confirming 을 한 번만 차지한다).
- 승인 결과를 모르면 다시 승인하지 않는다. 뚝딱의 결제 기록에서 그 주문을 찾아 보고, 그래도 모르면 모른다고 남긴다.
"""

from __future__ import annotations

import logging
import secrets
import time
from typing import Any

import httpx

from . import db, tukddak
from .config import settings
from .gateway import Ctx, Refused
from .tukddak import LoginExpired, NotConnected, TukddakError

log = logging.getLogger(__name__)

# 뚝딱이 파는 팩. 뚝딱 저장소의 supabase/functions/_shared/plans.ts 와 src/utils/payment.ts 와 같은 값이다(tests/test_tukddak_contract.py 가 견준다).
PACKS: list[dict[str, Any]] = [
    {"id": "pack3000", "credits": 3000, "bonus": 0, "price": 30000, "original": 30000, "order_name": "뚝딱 Light (크레딧 3,000개)"},
    {"id": "pack7000", "credits": 7000, "bonus": 1000, "price": 60000, "original": 70000, "order_name": "뚝딱 Mid (크레딧 7,000개)"},
    {"id": "pack13000", "credits": 13000, "bonus": 3000, "price": 100000, "original": 130000, "order_name": "뚝딱 Pro (크레딧 13,000개)"},
]
PACK = {p["id"]: p for p in PACKS}
TOSS_CONFIRM = "https://api.tosspayments.com/v1/payments/confirm"
PENDING_KEEP_SEC = 3600       # 크레딧이 모자라 멈춘 부탁을 충전 뒤에 이어 주는 시간. 이보다 오래된 부탁은 잊는다
CANCELLED = ("PAY_PROCESS_CANCELED", "USER_CANCEL")
STUCK_SEC = 120               # 승인을 시작하고 이만큼 지나도 결과가 안 적혔으면 승인하다 서버가 멈춘 것이다(승인 한 번은 길어야 1분 안에 끝난다)
UNKNOWN = "결제가 승인됐는지 확인하지 못했어요. 돈이 나갔을 수 있으니, 다시 결제하시기 전에 뚝딱의 크레딧 내역을 먼저 확인해 주세요."


class OrderError(Exception):
    """주문을 받아 줄 수 없다. status 는 화면에 줄 HTTP 상태."""

    def __init__(self, message: str, status: int = 400) -> None:
        super().__init__(message)
        self.status = status


# ---------------------------------------------------------------- 켜져 있는가

def is_test() -> bool:
    return (settings.toss_client_key or "").startswith("test_")


def enabled() -> bool:
    """충전을 받을 수 있는가. 테스트 열쇠로 붙였으면 테스트 비밀 열쇠도 있어야 한다(없으면 승인할 길이 없다)."""
    if not settings.toss_client_key:
        return False
    return not is_test() or (settings.toss_secret_key or "").startswith("test_")


def _balance() -> int | None:
    try:
        return tukddak.balance()["balance"]
    except (NotConnected, LoginExpired, TukddakError):
        return None


def _customer() -> str:
    """토스에 주는 손님 이름. 뚝딱 웹처럼 뚝딱의 사용자 id 를 쓴다. 뚝딱에 이어져 있지 않은 개발 서버(테스트 열쇠)에서는 이 앱의 사용자 id."""
    try:
        return tukddak._subject()
    except Exception:  # noqa: BLE001
        return db.uid()


def shop() -> dict:
    """충전 화면이 처음 읽는 것."""
    if not enabled():
        return {"enabled": False}
    return {"enabled": True, "test": is_test(), "client_key": settings.toss_client_key, "customer_key": _customer(), "packs": PACKS, "balance": _balance()}


# ---------------------------------------------------------------- 충전하러 가기 전에 하던 일

def remember(thread_id: int | None, args: dict | None = None, needed: int = 0) -> str:
    """충전 카드를 띄운 대화 구간과, 크레딧이 모자라 멈춘 부탁(만들기 도구의 인자)을 적어 둔다. 충전이 끝나면 여기서 이어 간다.
    부탁 없이 불리면(충전 카드만 띄웠다) 같은 구간에서 방금 멈춘 부탁은 그대로 둔다: 부족 카드를 본 선생님이 "충전할게"라고 말해도 충전 뒤에 이어 준다.
    돌려주는 것은 이 부탁의 표다. 모자랄 때 함께 띄운 줄인 구성의 확인 카드에 적어 두었다가(generation.short), 충전 뒤에 그 카드를 찾는 데 쓴다."""
    before = _pending()
    key = secrets.token_hex(6)
    if args is None and before and before.get("args") and before.get("thread_id") == thread_id:
        args, needed, key = before["args"], before.get("needed") or 0, before.get("key") or key
    db.ukv_set("charge:pending", {"thread_id": thread_id, "args": args, "needed": int(needed or 0), "key": key, "at": time.time()})
    return key


def settled(thread_id: int | None) -> None:
    """이 구간에서 만들기 계획이 섰다(문항 수를 줄였거나 잔액이 채워졌다). 멈춰 둔 부탁은 잊는다: 남겨 두면 나중에 충전했을 때 이미 만든 자료의 확인 카드가 다시 뜬다."""
    p = _pending()
    if p and p.get("args") and p.get("thread_id") == thread_id:
        db.ukv_set("charge:pending", {**p, "args": None, "needed": 0})


def _pending() -> dict | None:
    p = db.ukv_get("charge:pending")
    return p if isinstance(p, dict) and time.time() - float(p.get("at") or 0) < PENDING_KEEP_SEC else None


# ---------------------------------------------------------------- 주문

def create_order(pack_id: str) -> dict:
    """팩 하나의 주문을 만든다. 주문 번호는 뚝딱 웹과 같은 모양이다(뚝딱의 payment-confirm 이 번호에서 팩과 수량을 읽는다)."""
    if not enabled():
        raise OrderError("이 앱에서는 아직 크레딧을 충전할 수 없어요.", 409)
    pack = PACK.get(pack_id)
    if not pack:
        raise OrderError("없는 상품이에요.")
    order_id = f"{pack_id}-q1_{int(time.time() * 1000)}_{secrets.token_hex(3)}"
    pend = _pending() or {}
    db.q("""insert into credit_orders (user_id, order_id, pack_id, amount, credits, test, thread_id)
            values (:u,:o,:p,:a,:c,:t,:th)""", u=db.uid(), o=order_id, p=pack_id, a=pack["price"], c=pack["credits"], t=is_test(), th=pend.get("thread_id"))
    return {"order_id": order_id, "amount": pack["price"], "order_name": pack["order_name"], "customer_key": _customer()}


def _view(row: dict) -> dict:
    """화면에 주는 주문의 결과."""
    out = {"order_id": row["order_id"], "status": row["status"], "test": row["test"], "credits": row["credits"], "amount": row["amount"]}
    out.update({k: v for k, v in (row.get("result") or {}).items() if k in ("granted", "balance", "message", "resumed")})
    return out


def fail(order_id: str | None, code: str = "", message: str = "") -> dict:
    """토스가 실패나 취소로 돌려보냈다. 주문을 닫고 알림으로만 알린다(돈은 나가지 않았다)."""
    row = db.one("""update credit_orders set status='failed', decided_at=now(), result=cast(:r as jsonb)
                    where order_id=:o and user_id=:u and status='pending' returning *""",
                 o=order_id or "", u=db.uid(), r={"code": code[:80], "message": message[:300]})
    if not row:
        # 닫을 주문이 없다: 없는 주문이거나 이미 결과가 난 주문이다(주소를 다시 열었다, 누가 지어낸 주소를 보냈다). 아무것도 알리지 않고 적혀 있는 결과를 돌려준다.
        # 승인됐을 수 있는 주문에 "나간 돈은 없어요"라고 남기지 않고, 주소에 실려 온 글을 알림에 싣지 않는다.
        seen = db.one("select * from credit_orders where order_id=:o and user_id=:u", o=order_id or "", u=db.uid())
        return _view(seen) if seen else {"order_id": order_id, "status": "unknown"}
    cancelled = code in CANCELLED
    db.notify("charge_failed", "결제를 취소했어요" if cancelled else "결제가 완료되지 않았어요",
              "충전된 것도 나간 돈도 없어요." if cancelled else (message[:120] or "충전된 것도 나간 돈도 없어요. 다시 해 보시겠어요?"), {})
    return _view(row)


# ---------------------------------------------------------------- 승인

def _settle_test(row: dict, payment_key: str) -> dict:
    """테스트 결제: 이 서버가 테스트 비밀 열쇠로 토스에 승인한다. 크레딧은 들어오지 않는다."""
    try:
        r = httpx.post(TOSS_CONFIRM, auth=(settings.toss_secret_key or "", ""), timeout=20,
                       json={"paymentKey": payment_key, "orderId": row["order_id"], "amount": row["amount"]})
    except (httpx.ConnectError, httpx.ConnectTimeout):
        return {"status": "failed", "code": "UNREACHABLE", "message": "토스에 닿지 못해서 결제를 승인하지 못했어요. 나간 돈은 없어요."}
    except httpx.HTTPError:
        return {"status": "uncertain", "code": "NO_REPLY", "message": "토스의 답을 받지 못해서 테스트 결제가 승인됐는지 알 수 없어요."}
    body = r.json() if r.headers.get("content-type", "").startswith("application/json") else {}
    if r.status_code == 200 or body.get("code") == "ALREADY_PROCESSED_PAYMENT":
        return {"status": "done", "granted": False, "balance": _balance(),
                "message": "테스트 결제가 승인됐어요. 테스트라서 실제로 나간 돈도, 들어온 크레딧도 없어요."}
    return {"status": "failed", "code": str(body.get("code") or r.status_code), "message": str(body.get("message") or "토스가 결제를 승인하지 않았어요.")}


def _recorded(order_id: str) -> dict | None:
    """뚝딱의 결제 기록에서 이 주문을 찾는다. 승인 결과를 모를 때만 본다."""
    try:
        rows = tukddak.rows("payments", select="order_id,status,credits_granted,credits_to_grant", order_id=f"eq.{order_id}", limit="1")
    except (NotConnected, LoginExpired, TukddakError):
        return None
    return rows[0] if rows else None


def _settle_live(row: dict, payment_key: str) -> dict:
    """라이브 결제: 뚝딱의 payment-confirm 이 토스 승인, 결제 기록, 크레딧 지급을 한 번에 한다."""
    late = "결제는 됐는데 크레딧이 아직 들어오지 않았어요. 잠시 뒤에도 그대로면 뚝딱에 문의해 주세요. 결제 기록은 뚝딱에 남아 있어요."
    try:
        d = tukddak.fn("payment-confirm", {"paymentKey": payment_key, "orderId": row["order_id"], "amount": row["amount"]}, timeout=40)
    except (NotConnected, LoginExpired):
        return {"status": "failed", "code": "LOGIN", "message": "뚝딱 로그인이 만료돼서 결제를 승인하지 못했어요. 나간 돈은 없어요. 다시 로그인한 뒤 충전해 주세요."}
    except TukddakError as e:
        if e.code == "UNREACHABLE":      # 요청이 뚝딱에 닿지 않았다. 승인된 것이 없다
            return {"status": "failed", "code": e.code, "message": "뚝딱에 닿지 못해서 결제를 승인하지 못했어요. 나간 돈은 없어요."}
        seen = _recorded(row["order_id"])      # 답을 못 받았거나, 뚝딱이 오류로 답했다. 그 사이 승인됐을 수 있으니 기록부터 본다
        if seen:
            ok = bool(seen.get("credits_granted"))
            return {"status": "done", "granted": ok, "balance": _balance(), "message": "" if ok else late}
        if e.code == "NO_REPLY" or e.status >= 500 or e.code == "ALREADY_PROCESSED_PAYMENT":
            return {"status": "uncertain", "code": e.code, "message": UNKNOWN}
        return {"status": "failed", "code": e.code, "message": f"결제가 승인되지 않았어요({e}). 나간 돈은 없어요."}
    billing = d.get("billing") or {}
    ok = billing.get("sync_status") == "ok"
    bal = billing.get("creditBalance")
    if bal is None or (ok and int(bal) < row["credits"]):      # 뚝딱은 잔액을 읽지 못하면 0 을 준다. 방금 충전한 양보다 적은 잔액은 믿지 않고 다시 읽는다
        bal = _balance()
    if billing.get("sync_status") == "failed":      # 토스 승인은 됐는데 뚝딱이 결제 기록을 남기지 못했다. 기다려도 들어오지 않으니 바로 문의하게 한다
        late = "결제는 됐는데 뚝딱에 기록이 남지 않아 크레딧이 들어오지 않았어요. 뚝딱에 문의해 주세요. 주문 번호는 " + row["order_id"] + " 이에요."
    return {"status": "done", "granted": ok, "balance": int(bal) if bal is not None else None, "message": "" if ok else late}


def confirm(order_id: str, payment_key: str, amount: int) -> dict:
    """토스가 결제를 마치고 돌려보낸 주문을 승인한다. 같은 주문으로 다시 불려도 한 번만 승인한다."""
    row = db.one("select * from credit_orders where order_id=:o and user_id=:u", o=order_id, u=db.uid())
    if not row:
        raise OrderError("없는 주문이에요.", 404)
    if int(amount) != row["amount"]:      # 화면이 보낸 금액이 적어 둔 것과 다르다. 승인하지 않는다
        db.q("update credit_orders set status='failed', decided_at=now(), result=cast(:r as jsonb) where id=:i and status='pending'",
             i=row["id"], r={"code": "AMOUNT_MISMATCH"})
        raise OrderError("결제 금액이 주문과 달라서 승인하지 않았어요. 나간 돈은 없어요.")
    claimed = db.one("""update credit_orders set status='confirming', payment_key=:k, claimed_at=now()
                        where id=:i and status='pending' returning *""", k=payment_key, i=row["id"])
    if claimed:
        try:
            out = _settle_test(claimed, payment_key) if claimed["test"] else _settle_live(claimed, payment_key)
        except Exception as e:  # noqa: BLE001  (무슨 일이 있었는지 모른다. 다시 승인하지 않게 닫아 둔다)
            log.exception("charge settle failed")
            out = {"status": "uncertain", "code": type(e).__name__, "message": UNKNOWN}
    else:
        # 이미 승인했거나 승인하는 중이다(새로 고침, 두 번 누름). 승인하다 서버가 멈춘 주문이면(STUCK_SEC) 한 번만 넘겨받아 결과를 찾아 본다. 다시 승인하지는 않는다.
        return _view(_recover(row["id"]) or db.one("select * from credit_orders where id=:i", i=row["id"]))
    return _view(_close(claimed, out))


def _recover(order_pk: int) -> dict | None:
    """승인하다 서버가 멈춰 '확인 중'으로 남은 주문(STUCK_SEC 가 지났다)을 한 번만 넘겨받아, 뚝딱의 결제 기록에서 결과를 찾아 적는다. 다시 승인하지 않는다.
    넘겨받을 주문이 아니면(아직 승인하는 중이거나 이미 결과가 났다) None."""
    claimed = db.one("""update credit_orders set claimed_at=now() where id=:i and status='confirming'
                        and claimed_at < now() - make_interval(secs => :s) returning *""", i=order_pk, s=STUCK_SEC)
    if not claimed:
        return None
    seen = None if claimed["test"] else _recorded(claimed["order_id"])
    if seen:
        ok = bool(seen.get("credits_granted"))
        out = {"status": "done", "granted": ok, "balance": _balance(),
               "message": "" if ok else "결제는 됐는데 크레딧이 아직 들어오지 않았어요. 잠시 뒤에도 그대로면 뚝딱에 문의해 주세요. 결제 기록은 뚝딱에 남아 있어요."}
    else:
        out = {"status": "uncertain", "code": "STUCK", "message": UNKNOWN}
    return _close(claimed, out)


def sweep() -> int:
    """이 사용자의 주문 가운데 승인하다 멈춘 것을 찾아 결과를 남긴다(스케줄러가 돈다). 화면이 같은 주문으로 다시 묻지 않아도
    (결제하고 돌아온 화면은 주소의 결제 값을 바로 지운다) 돈이 나갔을 수 있는 주문이 말없이 '확인 중'으로 남지 않게 한다."""
    n = 0
    for r in db.q("""select id from credit_orders where user_id=:u and status='confirming'
                     and claimed_at < now() - make_interval(secs => :s) order by id limit 5""", u=db.uid(), s=STUCK_SEC):
        try:
            n += 1 if _recover(r["id"]) else 0
        except Exception:  # noqa: BLE001  (한 주문의 오류가 다른 일을 막지 않게. 다음 바퀴에 다시 본다)
            log.exception("charge sweep failed")
    return n


def _close(claimed: dict, out: dict) -> dict:
    """승인의 결과를 주문에 적고 대화에 남긴다. '확인 중'인 주문만 닫는다: 멈춘 줄 알고 넘겨받은 쪽과 늦게 끝난 쪽이 함께 와도 먼저 온 쪽만 적고 알린다."""
    status = out.pop("status")
    done = db.one("""update credit_orders set status=:s, result=cast(:r as jsonb), decided_at=now() where id=:i and status='confirming' returning *""",
                  s=status, r=out, i=claimed["id"])
    if not done:
        return db.one("select * from credit_orders where id=:i", i=claimed["id"])
    try:
        resumed = _announce(done)
        if resumed:
            done = db.one("update credit_orders set result = result || cast(:r as jsonb) where id=:i returning *", r={"resumed": True}, i=done["id"])
    except Exception:  # noqa: BLE001  (결제는 이미 끝났다. 대화에 남기지 못해도 결과는 화면에 돌려준다)
        log.exception("charge announce failed")
    return done


# ---------------------------------------------------------------- 대화에 남기기

def _announce(row: dict) -> bool:
    """충전 결과를 대화와 알림에 남긴다. 크레딧이 들어왔고 멈춰 둔 부탁이 있으면 그 확인 카드를 다시 띄운다(띄웠으면 True)."""
    from .workflows import add_event_message

    res, status = row["result"] or {}, row["status"]
    thread_id = row["thread_id"]
    if thread_id and not db.one("select 1 as x from threads where id=:t and user_id=:u", t=thread_id, u=db.uid()):
        thread_id = None
    if not thread_id:      # 충전 카드를 띄운 구간을 모른다(오래 전에 띄운 카드로 결제했다). 지금 이야기에 남긴다
        from . import segments

        thread_id = (segments.current() or {}).get("id")
    meta = {"kind": "charge_done", "order_id": row["order_id"], "status": status, "test": row["test"], "credits": row["credits"],
            "amount": row["amount"], "granted": bool(res.get("granted")), "balance": res.get("balance"), "note": res.get("message") or ""}
    if status == "done" and res.get("granted"):
        title, body = "크레딧을 충전했어요", f"{row['credits']:,}크레딧이 들어왔어요."
        fact = f"크레딧 {row['credits']}을 충전했다(결제 {row['amount']}원)." + (f" 지금 잔액은 {res['balance']}크레딧이다." if res.get("balance") is not None else "")
    elif status == "done" and row["test"]:
        title, body = "테스트 결제를 마쳤어요", "테스트라서 크레딧은 들어오지 않았어요."
        fact = "테스트 결제를 마쳤다. 테스트 열쇠로 한 결제라 실제로 나간 돈도 들어온 크레딧도 없다. 잔액은 그대로다."
    elif status == "done":
        title, body = "결제는 됐는데 크레딧이 아직이에요", res.get("message") or ""
        fact = f"결제({row['amount']}원)는 승인됐는데 크레딧 {row['credits']}이 아직 들어오지 않았다. 사용자에게 잠시 뒤에도 그대로면 뚝딱에 문의하라고 한다."
    elif status == "uncertain":
        title, body = "결제를 확인하지 못했어요", res.get("message") or ""
        fact = "결제가 승인됐는지 확인하지 못했다. 돈이 나갔을 수 있다. 사용자에게 다시 결제하기 전에 뚝딱의 크레딧 내역을 확인하라고 한다."
    else:
        db.notify("charge_failed", "결제가 완료되지 않았어요", res.get("message") or "", {})
        return False
    add_event_message(thread_id, fact, meta)
    db.notify("charge", title, body, {"thread_id": thread_id} if thread_id else {})
    if not (status == "done" and res.get("granted")):
        return False
    pend = _pending()
    db.ukv_set("charge:pending", None)
    if not thread_id or not pend or not pend.get("args") or pend.get("thread_id") != thread_id:
        return False
    return _resume(thread_id, pend["args"], pend.get("key"))


def _fit_card(thread_id: int, key: str | None) -> dict | None:
    """크레딧이 모자랄 때 그 부탁과 함께 띄운, 줄인 구성의 확인 카드(app/generation.py 의 short). 없으면 None."""
    if not key:
        return None
    return db.one("""select id, status, args from approvals where user_id=:u and thread_id=:t and tool='tukddak_generate'
                     and args->'_fit'->>'pending' = :k order by id desc limit 1""", u=db.uid(), t=thread_id, k=key)


def _resume(thread_id: int, args: dict, key: str | None = None) -> bool:
    """크레딧이 모자라 멈췄던 부탁의 계획을 다시 세워 확인 카드를 띄운다. 만들기는 선생님이 카드의 '만들기'를 눌러야 시작된다.
    모자랄 때 줄인 구성의 확인 카드를 함께 띄웠다면: 아직 누르지 않은 카드는 닫는다(이제 부탁한 대로 만들 수 있다. 두 장이 함께 살아 있으면 같은 자료를 두 번 만들게 된다).
    이미 그 카드로 만들었으면 남은 것만 이어 준다. 남은 것을 한 번의 부탁으로 적을 수 없으면(유형까지 줄였던 워크북) 처음 부탁 그대로 띄우고 그렇다고 적는다."""
    from . import gateway
    from .workflows import add_event_message

    spec = gateway.REGISTRY["tukddak_generate"]
    th = db.one("select tainted from threads where id=:t", t=thread_id)
    ctx = Ctx(thread_id=thread_id, tainted=bool(th and th["tainted"]))

    def replan(fit: dict | None) -> tuple[dict, dict | None, bool]:
        """(계획, 줄인 카드로 이미 만든 것, 남은 것만 잡았는가)"""
        made = fit["args"] if fit and fit["status"] in ("executing", "done") else None
        rest = bool(made and made["_fit"].get("rest"))
        use = made["_fit"]["rest"] if rest else args
        return (spec.prepare(ctx, use) if spec.prepare else use), made, rest

    made, rest = None, False
    try:
        fit = _fit_card(thread_id, key)
        planned, made, rest = replan(fit)
        # 줄인 카드는 새 계획이 선 뒤에 닫는다(계획을 못 세우면 그 카드는 그대로 쓸 수 있어야 한다).
        # 닫지 못했으면 그 사이에 선생님이 그 카드의 '만들기'를 눌렀다: 부탁을 통째로 다시 띄우면 같은 자료를 두 번 만든다. 남은 것으로 다시 잡는다.
        if fit and fit["status"] == "pending" and not gateway.reject_approval(fit["id"]):
            planned, made, rest = replan(_fit_card(thread_id, key))
        appr = gateway.create_approval(ctx, spec, planned, "T3")
        gateway.audit(spec.name, spec.version, "T3", planned, "approval_required", ctx, approval_id=appr["id"])
    except Exception as e:  # noqa: BLE001
        still = isinstance(e, Refused) and "needed" in e.extra
        lack = f"{int(e.extra['needed']) - int(e.extra['balance']):,}" if still else ""
        why = (f"충전했지만 아까 부탁하신 자료에는 아직 {lack}크레딧이 모자라요. 문항 수를 줄이거나 더 충전해 주세요."
               if still else "아까 부탁하신 자료는 다시 준비하지 못했어요. 한 번 더 말씀해 주시면 바로 준비할게요.")
        # 대화에 남기는 글은 다음 답을 쓰는 모델도 읽는다. 거절의 글(화면에 없는 카드를 가리킬 수 있다)을 그대로 옮기지 않고 사실만 적는다.
        fact = f"아직 {lack}크레딧이 모자라다" if still else type(e).__name__
        add_event_message(thread_id, f"충전 뒤에 아까 부탁한 자료의 확인 카드는 띄우지 못했다({fact}).",
                          {"kind": "registered", "headline": why, **({"card": e.extra["ui_card"]} if still and e.extra.get("ui_card") else {})})
        return False
    title = planned.get("title") or "자료"
    if planned.get("_fit"):      # 충전했는데도 모자라서 서버가 다시 줄였다. 카드 위에 얼마나 모자란지가 함께 보인다
        head, fact = planned["_fit"]["say"], f"충전했지만 아직 모자라서 줄인 구성({title})의 확인 카드를 띄웠다"
    elif rest:
        head, fact = f"먼저 만드신 것을 뺀 나머지예요. {title}, 이어서 만들까요?", f"충전 뒤에 아까 부탁한 자료 가운데 아직 만들지 않은 나머지({title})의 확인 카드를 띄웠다"
    elif made:
        unit = "개" if made.get("kind") == "workbook" else "문항"
        head = f"아까 부탁하신 {title}예요. 먼저 만드신 {made.get('total')}{unit}도 다시 들어 있어요. 이어서 만들까요?"
        fact = f"충전 뒤에 아까 부탁한 자료({title})의 확인 카드를 다시 띄웠다. 줄여서 먼저 만든 {made.get('total')}{unit}가 다시 들어 있다"
    else:
        head, fact = f"아까 부탁하신 {title}, 이어서 만들까요?", f"충전 뒤에 아까 부탁한 자료({title})의 만들기 확인 카드를 다시 띄웠다"
    add_event_message(thread_id, f"{fact}(선생님이 '만들기'를 눌러야 시작된다).",
                      {"kind": "approval_next", "approval_id": appr["id"], "approval": appr, "headline": head})
    return True
