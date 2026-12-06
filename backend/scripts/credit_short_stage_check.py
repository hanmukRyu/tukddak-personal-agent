"""배포된 서버에서(실제 뚝딱 stage, 실제 모델) 크레딧 부족 안내가 들어간 뒤의 화면을 확인한다(휴대폰 크기 화면).

    .venv/bin/python scripts/credit_short_stage_check.py --out <폴더>

- 뚝딱 stage 의 테스트 계정으로 로그인한다. 로그인 정보는 Doppler(tukddak/stg_test)에서 읽고 출력하지 않는다.
- 이 계정은 잔액이 많아서(2026-12-06 에 148,040) 크레딧이 모자란 상황을 만들 수 없다. 계정의 잔액을 고치지 않는다.
  그래서 여기서 보는 것은: 새 화면이 올라갔는지, 잔액이 넉넉할 때 확인 카드가 예전 그대로인지(부족 카드와 '줄인 곳'이 붙지 않는다),
  실제 모델이 도구를 불러 실패했을 때 빨간 도구 줄에 모델에게 주는 안내가 보이지 않는지다.
- 부족 안내와 줄인 확인 카드, 충전 권유는 흉내 서버로 본다: scripts/credit_short_check.py (--real-model 을 주면 대화 모델만 진짜로).
- '만들기'는 누르지 않는다(크레딧을 쓰지 않는다). 이 검사가 띄운 확인 카드는 '바꾸기'로 모두 닫는다(모델이 한 번에 여러 장을 띄우기도 한다). 대화에는 말이 남는다.
"""

from __future__ import annotations

import argparse
import os
import re
import sys
from pathlib import Path

import httpx
from playwright.sync_api import Page, sync_playwright

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from scripts.export_stage_check import ok, results, secret  # noqa: E402

DEPLOYED = os.getenv("PA_STAGE_URL", "https://tukddak-personal-agent-1090962180708.asia-northeast3.run.app")
PHONE = {"width": 390, "height": 844}
MODEL_WORDS = ("크레딧이 모자라다", "말한다", "않는다", "tukddak_", "refs", "그대로 말하고", "차감된 것도 없다", "사용자에게")


def send(page: Page, words: str) -> str:
    page.locator("textarea").fill(words)
    page.locator("textarea").press("Enter")
    page.locator(".composer[data-busy='1']").wait_for(timeout=20000)
    page.locator(".composer[data-busy='0']").wait_for(timeout=300000)
    page.wait_for_timeout(1500)
    return page.locator(".msg.assistant").last.inner_text()


def close_cards(page: Page, keep: int) -> None:
    """이 검사가 띄운 확인 카드를 만들지 않고 닫는다. 시작할 때 있던 카드(keep 장)는 건드리지 않는다."""
    pending = page.locator(".card.approval.pending")
    for _ in range(8):
        if pending.count() <= keep:
            return
        pending.last.get_by_role("button", name="바꾸기").click()
        page.locator(".composer[data-busy='0']").wait_for(timeout=120000)
        page.wait_for_timeout(2000)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True, help="화면을 찍어 둘 폴더")
    args = ap.parse_args()
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    email, password = secret("TEST_USER_EMAIL"), secret("TEST_USER_PASSWORD")

    # 새 화면이 올라갔는가: 첫 화면이 가리키는 스크립트에 이번 변경의 글이 있는지 본다
    html = httpx.get(DEPLOYED, timeout=90).text
    js = "".join(httpx.get(DEPLOYED + src, timeout=90).text for src in re.findall(r'src="(/assets/[^"]+\.js)"', html))
    ok("배포된 화면에 이번 변경이 들어 있다(부족 카드의 '부탁하신 자료', '크레딧 충전')", "부탁하신 자료" in js and "크레딧 충전" in js)
    cfg = httpx.get(DEPLOYED + "/api/auth/config", timeout=60).json()
    ok("배포된 서버의 로그인 설정이 비어 있지 않다", bool(cfg.get("supabase_url")))

    with sync_playwright() as pw:
        b = pw.chromium.launch()
        errors: list[str] = []
        page = b.new_context(viewport=PHONE, device_scale_factor=2, locale="ko-KR").new_page()
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.route("**/api/starters/seen", lambda route: route.fulfill(status=200, content_type="application/json", body='{"ok": true}'))
        page.goto(DEPLOYED)
        page.get_by_role("button", name="이메일로 로그인").click(timeout=90000)
        page.fill("#login-email", email)
        page.fill("#login-password", password)
        page.get_by_role("button", name="로그인", exact=True).click()
        page.locator(".composer textarea").wait_for(timeout=60000)

        shop = page.request.get(DEPLOYED + "/api/credits/shop").json()
        ok("배포된 서버는 충전이 꺼져 있다(토스 열쇠를 넣지 않았다)", shop == {"enabled": False}, str(shop))

        pending, lack = page.locator(".card.approval.pending"), page.locator(".card[data-card='credit_short']")
        before, had = lack.count(), pending.count()      # 앞선 사람이 남긴 카드가 있을 수 있다
        answer = send(page, "모의고사 26년 9월 고2 30-36번 지문으로 워크북 만들어줘")
        print(f"  답: {answer!r}", flush=True)
        for _ in range(40):
            if pending.count() > had:
                break
            page.wait_for_timeout(500)
        card = pending.last.inner_text() if pending.count() > had else ""
        ok("잔액이 넉넉하면 부탁한 대로의 확인 카드가 뜬다(워크북, 크레딧은 서버가 계산)", "크레딧으로 만들까요?" in card and "워크북" in card, card or answer)
        ok("그 카드에는 부족 카드와 '줄인 곳'이 붙지 않는다", bool(card) and "줄인 곳" not in card and "줄여서" not in card and lack.count() == before, card)
        page.wait_for_timeout(600)
        page.screenshot(path=str(out / "stage-1-enough-credits.png"))
        close_cards(page, had)      # 만들지 않고 닫는다

        # 실제 모델이 도구를 불러 실패하게 한다: 없는 문항 번호
        answer = send(page, "모의고사 26년 9월 고2 90-95번 지문으로 워크북 만들어줘")
        print(f"  답: {answer!r}", flush=True)
        lines = page.locator(".msg.assistant").last.locator(".tool-lines .err").all_inner_texts()
        print(f"  빨간 도구 줄: {lines}", flush=True)
        bad = [x for x in lines if len(x) > 40 or any(w in x for w in MODEL_WORDS)]
        ok("못 한 일의 빨간 도구 줄에 모델에게 주는 안내가 보이지 않는다(짧은 한 줄이거나 '잘 안 됐어요'만)", bad == [], str(bad))
        close_cards(page, had)
        if not lines:      # 모델이 만들기 도구를 부르지 않고 스스로 못 찾았다고 답했다. 도구가 거절할 부탁으로 한 번 더 본다: 한 번에 만들 수 있는 수(250)를 넘긴다
            answer = send(page, "모의고사 26년 9월 고2 18-45번 지문으로 변형문제 300문제 만들어줘")
            print(f"  답: {answer!r}", flush=True)
            lines = page.locator(".msg.assistant").last.locator(".tool-lines .err").all_inner_texts()
            print(f"  빨간 도구 줄: {lines}", flush=True)
            bad = [x for x in lines if len(x) > 40 or any(w in x for w in MODEL_WORDS)]
            ok("도구가 거절했을 때의 빨간 줄도 짧은 한 줄이다", bad == [], str(bad))
            close_cards(page, had)      # 모델이 수를 줄여 불렀으면 카드가 뜬다(여러 장일 수도 있다). 만들지 않고 닫는다
        if not lines:
            print("NOTE 이번에는 빨간 도구 줄이 나오지 않았다(모델이 도구를 실패 없이 썼거나 부르지 않았다). 이 항목은 이 서버에서 보지 못했다.", flush=True)
        page.wait_for_timeout(800)
        page.screenshot(path=str(out / "stage-2-tool-line.png"))
        ok("이 검사가 띄운 확인 카드를 남기지 않았다", pending.count() <= had, str(pending.count()))
        ok("화면에 스크립트 오류가 없다", errors == [], str(errors[:3]))
        b.close()

    bad_results = [r for r in results if not r[1]]
    print(f"\n{len(results) - len(bad_results)}/{len(results)} 통과")
    print("NOTE 이 계정은 잔액이 많아 크레딧이 모자란 상황(부족 안내, 줄인 확인 카드, 충전 권유)은 이 서버에서 보지 못했다.")
    return 1 if bad_results else 0


if __name__ == "__main__":
    sys.exit(main())
