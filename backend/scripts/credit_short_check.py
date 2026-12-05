"""크레딧이 모자랄 때의 화면을 실제 브라우저(휴대폰 크기)로 확인한다. 2026-12-05 밤 배포 서버에서 있었던 일을 그대로 따라 한다:
새로 온 선생님(잔액 20)이 "9월 고2 모의고사 30~36번으로 워크북 만들어 줘"라고 한다(지문 7개 × 기본 유형 3가지 = 210크레딧).

뚝딱 대신 흉내 서버(evals/tukddak_stub.py)를 쓰고 대화 모델도 가짜(규칙)다. 여기서 보는 것은 서버가 계산해 화면에 내놓는 것이다:
얼마나 모자란지, 지금 잔액으로 만들 수 있게 줄인 확인 카드, 충전을 권하는 것, 도구 줄에 모델에게 주는 안내가 보이지 않는 것.

    .venv/bin/python scripts/credit_short_check.py        # 화면은 frontend/dist 를 쓴다(먼저 npm run build)
    PA_CHECK_PORT=8811 PA_CHECK_STUB_PORT=8812 .venv/bin/python scripts/credit_short_check.py
    .venv/bin/python scripts/credit_short_check.py --real-model      # 대화 모델만 진짜로 바꿔서 그날의 말 그대로 해 본다(.env 의 모델 키를 쓴다. 뚝딱은 그대로 흉내 서버)
--real-model 에서는 카드와 숫자(서버가 만든다)는 그대로 검사하고, 모델이 쓴 답은 그대로 출력한다. 사람이 읽고 가린다.
실제 결제는 하지 않는다. 충전은 토스가 결제를 마치고 돌려보낸 것처럼 이 앱의 승인 주소를 불러서 흉내 낸다(승인은 흉내 서버의 payment-confirm 이 한다).
화면은 docs/demo/credit-short/ 에 남는다.
"""

from __future__ import annotations

import sys
import uuid
from pathlib import Path

from playwright.sync_api import Page, sync_playwright

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

import generation_flow_check as g  # noqa: E402
from evals.tukddak_stub import NEWBIE, serve  # noqa: E402

SHOTS = ROOT.parent / "docs" / "demo" / "credit-short"
ASK = "9월 고2 모의고사 30~36번으로 워크북 만들어 줘"
# 모델에게 주는 안내에만 나오는 말. 화면 어디에도 보이면 안 된다
MODEL_WORDS = ("크레딧이 모자라다", "말한다", "않는다", "tukddak_", "refs", "그대로 말하고", "차감된 것도 없다")
ok = g.ok


def set_balance(world, amount: int) -> None:
    world.ledger.append({"id": str(uuid.uuid4()), "user_id": NEWBIE, "amount": amount - world.balance(NEWBIE), "type": "use", "reference_id": None, "description": "시험용"})


def last(page: Page) -> str:
    return page.locator(".msg.assistant").last.inner_text()


def leak(page: Page) -> list[str]:
    body = page.locator(".msgs").inner_text()
    return [w for w in MODEL_WORDS if w in body]


def shot(page: Page, name: str) -> None:
    page.wait_for_timeout(700)
    page.screenshot(path=str(SHOTS / name))


def incident(page: Page, world, charge: bool, tag: str) -> None:
    """잔액 20 으로 워크북 21개를 부탁한다."""
    set_balance(world, 20)
    n = len(world.starts())
    g.say(page, ASK)
    pending = page.locator(".card.approval.pending")
    pending.wait_for(timeout=30000)
    lack = page.locator(".card[data-card='credit_short']").last
    lack_text, card, said = lack.inner_text(), pending.inner_text(), last(page)
    ok(f"[{tag}] 얼마나 모자란지 숫자로 보인다: 부탁한 자료, 필요한 크레딧, 지금 잔액",
       "190크레딧이 모자라요" in lack_text and all(w in lack_text for w in ("워크북 21개", "210", "20")), lack_text)
    ok(f"[{tag}] 답도 서버가 계산한 숫자 그대로 말한다",
       "워크북 21개에는 210크레딧이 필요한데 지금 잔액은 20크레딧이라 190크레딧이 모자라요." in said
       and "지문 1개에 유형 2가지로 워크북 2개(20크레딧)를 만들 수 있어요" in said, said)
    ok(f"[{tag}] 지금 잔액으로 만들 수 있게 줄인 확인 카드가 뜬다", "20크레딧으로 줄여서 만들까요?" in card and "워크북 2개" in card and "20 (남는 크레딧 0)" in card, card)
    ok(f"[{tag}] 처음 부탁과 무엇이 다른지 카드에 적혀 있다", "줄인 곳" in card and "지문 7개 가운데 1개만" in card and "유형 3가지 가운데 2가지만" in card, card)
    ok(f"[{tag}] 부족 카드가 확인 카드 바로 위에 있다", lack.bounding_box()["y"] < pending.bounding_box()["y"])
    ok(f"[{tag}] 도구 줄과 답에 모델에게 주는 안내가 보이지 않는다", leak(page) == [] and "잘 안 됐어요" not in page.locator(".msgs").inner_text(), str(leak(page)))
    ok(f"[{tag}] 누르기 전에는 아무것도 만들지 않고 크레딧도 그대로다", len(world.starts()) == n and world.balance(NEWBIE) == 20)
    if charge:
        ok(f"[{tag}] 충전을 함께 권한다: 부족 카드에 '크레딧 충전' 버튼, 답에도 충전 안내",
           lack.get_by_role("button", name="크레딧 충전").count() == 1 and "21개를 다 만드시려면 크레딧을 충전해 주세요." in said and "뚝딱 웹" not in said + lack_text, said)
    else:
        ok(f"[{tag}] 이 앱에서 충전할 수 없으면 버튼 없이 뚝딱 웹을 안내한다",
           lack.get_by_role("button").count() == 0 and "충전은 PC 의 뚝딱 웹에서 할 수 있어요." in lack_text and "PC 의 뚝딱 웹에서 크레딧을 채워 주세요." in said, lack_text)


def send(page: Page, words: str) -> str:
    """실제 모델에게 말하고 답이 끝날 때까지 기다린다. 마지막 답을 돌려준다."""
    page.locator("textarea").fill(words)
    page.locator("textarea").press("Enter")
    page.locator(".composer[data-busy='1']").wait_for(timeout=15000)
    page.locator(".composer[data-busy='0']").wait_for(timeout=240000)
    page.wait_for_timeout(1200)
    return last(page)


def real_incident(page: Page, world, charge: bool, tag: str) -> None:
    """그날 선생님이 한 말 그대로, 실제 모델로. 잔액 20."""
    set_balance(world, 20)
    n = len(world.starts())
    pending, lack = page.locator(".card.approval.pending"), page.locator(".card[data-card='credit_short']")
    said = [send(page, "워크북 필요해"), send(page, "모의고사 26년 9월 30-36번 지문으로 만들어줘")]
    if pending.count() == 0 and lack.count() == 0:      # 모델이 학년을 되물었을 때
        said.append(send(page, "고2예요. 유형은 알아서 해 주세요"))
    for i, text in enumerate(said, 1):
        print(f"  [{tag}] 답 {i}: {text!r}", flush=True)
    ok(f"[{tag}] 줄인 확인 카드와 부족 카드가 함께 뜬다", pending.count() == 1 and lack.count() >= 1, said[-1])
    if pending.count() != 1 or lack.count() < 1:
        return
    card, lack_text, answer = pending.inner_text(), lack.last.inner_text(), said[-1]
    ok(f"[{tag}] 부족 카드: 워크북 21개, 필요 210, 잔액 20, 190 부족", "190크레딧이 모자라요" in lack_text and all(w in lack_text for w in ("워크북 21개", "210", "20")), lack_text)
    ok(f"[{tag}] 확인 카드: 20크레딧으로 워크북 2개, 줄인 곳이 적혀 있다",
       "20크레딧으로 줄여서 만들까요?" in card and "워크북 2개" in card and "지문 7개 가운데 1개만" in card and "유형 3가지 가운데 2가지만" in card, card)
    ok(f"[{tag}] 실제 모델의 답이 서버가 계산한 숫자를 말한다(210, 20, 190, 워크북 2개)", all(w in answer for w in ("210", "190", "2개")), answer)
    ok(f"[{tag}] 답에 서버가 주지 않은 다른 구성이나 숫자를 지어내지 않았다(사람이 위의 답을 읽고 가린다. 여기서는 '범위를 줄여 볼까요'로 끝나지 않는지만 본다)",
       "줄여 볼까요" not in answer and "줄여볼까요" not in answer, answer)
    lines = page.locator(".tool-lines .err").all_inner_texts()
    ok(f"[{tag}] 빨간 도구 줄이 없고, 화면에 모델에게 주는 안내가 보이지 않는다", lines == [] and leak(page) == [], f"{lines} {leak(page)}")
    ok(f"[{tag}] 누르기 전에는 아무것도 만들지 않고 크레딧도 그대로다", len(world.starts()) == n and world.balance(NEWBIE) == 20)
    if charge:
        ok(f"[{tag}] 부족 카드에 '크레딧 충전' 버튼이 있고 답이 충전을 권한다", lack.last.get_by_role("button", name="크레딧 충전").count() == 1 and "충전" in answer, answer)
    else:
        ok(f"[{tag}] 충전 버튼 없이 뚝딱 웹을 안내한다", lack.last.get_by_role("button").count() == 0 and "뚝딱 웹" in lack_text and "뚝딱 웹" in answer, answer)


def real_model() -> None:
    SHOTS.mkdir(parents=True, exist_ok=True)
    stub, world = serve(g.STUB)
    world.item_sec = 0.3
    app = g.start_app(LLM_PROVIDER="openai")
    try:
        with sync_playwright() as pw:
            b = pw.chromium.launch()
            ctx = b.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2, locale="ko-KR")
            page = ctx.new_page()
            g.login(page, "new@example.com", typed=False)
            real_incident(page, world, charge=False, tag="실제 모델, 충전 꺼짐")
            shot(page, "real-1-short-offer.png")
            page.screenshot(path=str(SHOTS / "real-1-short-offer-full.png"), full_page=True)
            app.terminate()
            app.wait(timeout=20)
            app = g.start_app(LLM_PROVIDER="openai", TOSS_CLIENT_KEY="live_gck_stub")
            ctx.clear_cookies()
            g.login(page, "new@example.com", typed=False)
            real_incident(page, world, charge=True, tag="실제 모델, 충전 켜짐")
            shot(page, "real-2-short-offer-with-charge.png")
            b.close()
    finally:
        app.terminate()
        stub.shutdown()
    bad = [r for r in g.results if not r[1]]
    print(f"\n{len(g.results) - len(bad)}/{len(g.results)} 통과")
    sys.exit(1 if bad else 0)


def main() -> None:
    SHOTS.mkdir(parents=True, exist_ok=True)
    stub, world = serve(g.STUB)
    world.item_sec = 0.3
    app = g.start_app()
    try:
        with sync_playwright() as pw:
            b = pw.chromium.launch()
            ctx = b.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2, locale="ko-KR")
            page = ctx.new_page()
            pending = page.locator(".card.approval.pending")

            # ---------------------------------------------------------------- 충전이 꺼져 있을 때(지금의 배포 서버와 같다)
            g.login(page, "new@example.com", typed=False)
            incident(page, world, charge=False, tag="충전 꺼짐")
            shot(page, "1-short-offer.png")
            pending.get_by_role("button", name="만들기").click()
            t = g.wait_done(page, 1)
            [req] = world.starts()
            ok("[충전 꺼짐] '만들기'를 누르면 카드에 적힌 대로 워크북 2개를 만들고 20크레딧만 차감된다",
               t["status"] == "done" and len(req["items"]) == 2 and t["outcome"]["charged"] == 20 and world.balance(NEWBIE) == 0, str(t.get("outcome")))
            shot(page, "2-made.png")

            # 지금 잔액으로 만들 수 있는 것이 없을 때
            set_balance(world, 5)
            g.new_story(page)
            n = len(world.starts())
            g.say(page, ASK)
            none = page.locator(".card[data-card='credit_short']").last
            none.wait_for(timeout=20000)
            text, said = none.inner_text(), last(page)
            ok("[충전 꺼짐] 만들 수 있는 것이 없으면 확인 카드 없이 그렇다고 알리고 뚝딱 웹을 안내한다",
               pending.count() == 0 and "205크레딧이 모자라요" in text and "지금 잔액으로는 만들 수 있는 자료가 없어요." in text and "충전은 PC 의 뚝딱 웹에서" in text
               and "지금 잔액으로는 만들 수 있는 자료가 없어요." in said and len(world.starts()) == n, text + " / " + said)
            ok("[충전 꺼짐] 그때도 모델에게 주는 안내는 보이지 않는다", leak(page) == [], str(leak(page)))
            shot(page, "3-nothing-affordable.png")

            # 다른 실패의 도구 줄: 없는 문항 번호
            g.new_story(page)
            g.say(page, "9월 고2 모의고사 90~95번으로 워크북 만들어 줘")
            page.wait_for_timeout(1500)
            lines = page.locator(".tool-lines .err").all_inner_texts()      # 답은 가짜 모델이 도구의 글을 그대로 읽은 것이라 보지 않는다. 보는 것은 빨간 도구 줄이다
            ok("다른 까닭으로 못 했을 때도 빨간 도구 줄에는 짧은 한 줄만 보인다(모델에게 주는 안내가 없다)",
               lines == ["잘 안 됐어요: 그 범위의 지문을 찾지 못했어요"], str(lines))
            shot(page, "4-other-error-line.png")

            # ---------------------------------------------------------------- 이 앱에서 충전할 수 있을 때
            app.terminate()
            app.wait(timeout=20)
            app = g.start_app(TOSS_CLIENT_KEY="live_gck_stub")      # 라이브 열쇠 모양의 가짜 열쇠: 승인은 흉내 서버(뚝딱의 payment-confirm)가 한다. 토스에는 가지 않는다
            ctx.clear_cookies()
            g.login(page, "new@example.com", typed=False)
            incident(page, world, charge=True, tag="충전 켜짐")
            shot(page, "5-short-offer-with-charge.png")
            fit_id = page.request.get(f"{g.BASE}/api/approvals").json()[0]["id"]
            page.locator(".card[data-card='credit_short']").last.get_by_role("button", name="크레딧 충전").click()
            sheet = page.get_by_role("dialog", name="크레딧 충전")
            sheet.locator(".packs button").first.wait_for(timeout=10000)
            text = sheet.inner_text()
            ok("[충전 켜짐] '크레딧 충전'을 누르면 그 자리에서 충전할 상품이 뜬다(잔액과 모자란 크레딧이 적혀 있다)",
               "지금 잔액 20" in text and "이번 자료에 190이 모자라요" in text and sheet.locator(".packs button").count() == 3 and "결제하기" in text, text)
            shot(page, "6-charge-sheet.png")
            sheet.get_by_role("button", name="닫기").click()

            # 결제는 사람이 한다. 여기서는 토스가 결제를 마치고 돌려보낸 것처럼 승인 주소를 부른다(흉내 서버가 3,000크레딧을 넣는다)
            o = page.request.post(f"{g.BASE}/api/credits/orders", data={"pack_id": "pack3000"}).json()
            done = page.request.post(f"{g.BASE}/api/credits/confirm", data={"payment_key": "pay_check", "order_id": o["order_id"], "amount": o["amount"]}).json()
            page.reload(wait_until="networkidle")
            pending.wait_for(timeout=20000)
            card, body = pending.inner_text(), page.locator(".msgs").inner_text()
            cards = {a["id"]: a["status"] for a in page.request.get(f"{g.BASE}/api/approvals").json()}
            ok("[충전 켜짐] 충전이 끝나면 처음 부탁한 대로의 확인 카드가 돌아온다",
               done.get("status") == "done" and done.get("resumed") is True and "210크레딧으로 만들까요?" in card and "워크북 21개" in card and "줄인 곳" not in card
               and "이어서 만들까요?" in body, card)
            ok("[충전 켜짐] 줄여 띄웠던 카드는 닫히고 그 위의 부족 카드도 사라진다(같은 자료를 두 번 만들지 않게)",
               cards.get(fit_id) == "rejected" and pending.count() == 1 and page.locator(".card[data-card='credit_short']").count() == 0, str(cards))
            ok("[충전 켜짐] 충전한 뒤에도 '만들기'를 누르기 전에는 만들지 않는다", world.balance(NEWBIE) == 3020 and len(world.starts()) == 1)
            shot(page, "7-after-charge.png")
            b.close()
    finally:
        app.terminate()
        stub.shutdown()
    bad = [r for r in g.results if not r[1]]
    print(f"\n{len(g.results) - len(bad)}/{len(g.results)} 통과")
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    real_model() if "--real-model" in sys.argv else main()
