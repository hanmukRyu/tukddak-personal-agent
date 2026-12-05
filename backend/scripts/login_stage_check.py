"""배포된 서버의 로그인 화면을 확인한다: 인사를 한 글자씩 쓰고 다 쓰면 로그인 카드가 올라오는지(휴대폰 크기 화면).

    .venv/bin/python scripts/login_stage_check.py --out <폴더>

- 뚝딱 stage 의 테스트 계정으로 로그인했다가 로그아웃한다. 로그인 정보는 Doppler(tukddak/stg_test)에서 읽고 출력하지 않는다.
- 뚝딱에 쓰는 것도, 계정에 남기는 것도 없다(메시지를 보내지 않는다).
- 화면에서 재는 값은 scripts/login_flow_check.py 의 것과 같다(그쪽은 흉내 서버로 로그인 흐름 전체를 본다).
"""

from __future__ import annotations

import argparse
import os
import sys
import time
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from scripts.export_stage_check import ok, results, secret  # noqa: E402
from scripts.login_flow_check import FULL, GREETING, first_bubble_heights  # noqa: E402

DEPLOYED = os.getenv("PA_STAGE_URL", "https://tukddak-personal-agent-1090962180708.asia-northeast3.run.app")
PHONE = {"width": 390, "height": 844}


def full(s: dict) -> bool:
    return s["card_shown"] and s["chars"] == FULL and s["writing"] == 0


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True, help="화면을 찍어 둘 폴더")
    args = ap.parse_args()
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    email, password = secret("TEST_USER_EMAIL"), secret("TEST_USER_PASSWORD")
    with sync_playwright() as pw:
        b = pw.chromium.launch()
        errors: list[str] = []

        # ---- 처음 연 창: 인사를 쓰고, 다 쓰면 카드가 올라온다
        ctx = b.new_context(viewport=PHONE, device_scale_factor=2, locale="ko-KR")
        page = ctx.new_page()
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.goto(DEPLOYED)
        page.locator(".type-live .bubble").first.wait_for(timeout=60000)      # 쉬고 있던 서버는 깨어나는 데 시간이 걸린다
        began = time.monotonic()
        seen: list[dict] = []
        shot = False
        for _ in range(100):
            seen.append(page.evaluate(GREETING))
            if not shot and len(seen[-1]["chars"]) == 2 and 15 <= seen[-1]["chars"][1] <= 45:
                page.screenshot(path=str(out / "1-typing-greeting.png"))
                shot = True
            if seen[-1]["card_shown"]:
                break
            page.wait_for_timeout(80)
        took = time.monotonic() - began
        page.wait_for_timeout(600)
        end = page.evaluate(GREETING)
        page.screenshot(path=str(out / "2-card-up.png"))
        writing = [s for s in seen if not s["card_shown"]]
        ok("처음 열면 인사를 한 글자씩 쓴다", len({tuple(s["chars"]) for s in writing}) >= 8 and all(s["writing"] == 1 for s in writing), f"{len(writing)}번 쟀다")
        ok("인사를 쓰는 동안에는 로그인 카드가 보이지 않는다", len(writing) >= 8 and not any(s["card_shown"] for s in writing))
        ok("다 쓰면 로그인 카드가 올라온다", full(end), f"인사가 보인 뒤 {took:.1f}초")
        ok("쓰는 동안 말풍선과 카드의 자리가 움직이지 않는다",
           {s["bubbles"][0] for s in seen} == {end["bubbles"][0]} and {s["bubbles"][1] for s in seen if len(s["bubbles"]) > 1} == {end["bubbles"][1]}
           and {s["card_top"] for s in writing} == {end["card_top"]})
        page.reload()
        page.locator(".type-live .bubble").first.wait_for()
        ok("같은 창에서 새로 고치면 인사를 다시 쓰지 않는다", full(page.evaluate(GREETING)))

        # ---- 로그인했다가 로그아웃한다: 대화 화면의 첫인사도 그대로 써지고, 돌아온 로그인 화면은 다시 쓰지 않는다
        page.get_by_role("button", name="이메일로 로그인").click()
        page.fill("#login-email", email)
        page.fill("#login-password", password)
        page.get_by_role("button", name="로그인", exact=True).click()
        page.locator(".composer textarea").wait_for(timeout=60000)
        ok("로그인하면 대화 화면이 열린다", page.locator(".login-card").count() == 0)
        during, final = first_bubble_heights(page)
        if during:
            ok("대화 화면의 첫인사를 쓰는 동안 말풍선이 두 줄로 접히지 않는다", max(during) <= final, f"쓰는 동안 {sorted(during)}, 다 쓴 뒤 {final}")
        else:
            print("NOTE 대화 화면에 첫인사가 뜨지 않아 말풍선 높이는 보지 못했다", flush=True)
        page.screenshot(path=str(out / "3-after-login.png"))
        page.get_by_role("navigation", name="화면 이동").get_by_role("button").nth(3).click()
        page.get_by_role("button", name="로그아웃").click()
        page.locator(".type-live .bubble").first.wait_for()
        ok("로그아웃해서 돌아오면 인사를 다시 쓰지 않는다", full(page.evaluate(GREETING)))
        ctx.close()

        # ---- 새 창: 쓰는 도중에 화면을 누르면 바로 다 보인다
        tap = b.new_context(viewport=PHONE, locale="ko-KR").new_page()
        tap.goto(DEPLOYED)
        tap.locator(".type-live .bubble").first.wait_for()
        tap.wait_for_timeout(400)
        mid = tap.evaluate(GREETING)
        # 카카오 단추가 나올 자리를 두 번 잇달아 누른다. 둘째 누름으로 카카오 로그인 화면으로 넘어가면 안 된다
        spot = tap.evaluate("() => { const r = document.querySelector('.provider.kakao').getBoundingClientRect(); return [r.x + r.width / 2, r.y + r.height / 2] }")
        tap.mouse.dblclick(*spot)
        tap.wait_for_timeout(150)
        try:
            after = tap.evaluate(GREETING)
        except Exception:  # noqa: BLE001  (둘째 누름으로 로그인이 시작돼 화면이 넘어갔다)
            after = {"card_shown": False, "chars": [], "writing": 0}
        ok("쓰는 도중에 화면을 누르면 인사와 로그인 카드가 바로 다 보인다", not mid["card_shown"] and full(after))
        tap.wait_for_timeout(2000)
        ok("건너뛰려고 두 번 누른 둘째 누름으로 로그인이 시작되지 않는다",
           tap.url.rstrip("/") == DEPLOYED.rstrip("/") and tap.locator(".login-card").count() == 1 and "카카오로 계속하기" in tap.locator(".provider.kakao").inner_text(), tap.url)

        # ---- 낮은 화면(360×640)
        low = b.new_context(viewport={"width": 360, "height": 640}, device_scale_factor=2, locale="ko-KR").new_page()
        low.goto(DEPLOYED)
        low.locator(".type-live .bubble").first.wait_for()
        start = low.evaluate(GREETING)
        low.wait_for_timeout(1200)
        low.screenshot(path=str(out / "4-short-screen-typing.png"))
        low.get_by_text("뚝딱 계정으로 로그인").wait_for()
        low.wait_for_timeout(900)
        done = low.evaluate(GREETING)
        low.screenshot(path=str(out / "5-short-screen-card.png"))
        ok("낮은 화면: 쓰는 동안 첫 말풍선이 잘리지 않는다", start["overflow"] > 0 and start["first_in_view"] and start["scroll"] == 0)
        ok("낮은 화면: 다 쓰면 로그인 카드가 끝까지 보이게 내려간다", done["card_shown"] and done["card_in_view"])
        low.locator(".login-msgs").evaluate("(el) => el.scrollTo(0, 0)")
        ok("낮은 화면: 밀어 올리면 첫 말풍선에 닿는다", low.evaluate(GREETING)["first_in_view"])

        ok("화면에 스크립트 오류가 없다", not errors, "; ".join(errors[:3]))
        b.close()
    bad = [name for name, passed, _ in results if not passed]
    print(f"{len(results) - len(bad)}/{len(results)}")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
