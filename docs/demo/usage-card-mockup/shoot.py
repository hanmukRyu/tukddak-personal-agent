"""목업 페이지(index.html)를 브라우저로 열어 확인하고, 구역마다 화면을 찍어 shots/ 에 둔다.

쓰는 법(저장소 맨 위에서, Playwright 가 있는 파이썬으로):  python docs/demo/usage-card-mockup/shoot.py
확인하는 것: 스크립트 오류가 없는지, 캐릭터와 진행 표시가 실제로 움직이는지, 휴대폰 폭에서 옆으로 넘치지 않는지,
직접 눌러 보는 화면에서 승인 → 실행 중 → 다른 부탁 → 끝남이 차례로 되는지.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

HERE = Path(__file__).resolve().parent
URL = (HERE / "index.html").as_uri()
SHOTS = HERE / "shots"
SECTIONS = [("top", "00-한눈에"), ("checked", "01-코드에서-확인한-것"), ("usage", "02-사용-기록-카드"), ("usage-sparse", "03-기록이-적을-때와-좁은-화면"),
            ("fork-place", "05-갈림길1-진행-표시의-자리"), ("fork-speech", "06-갈림길2-뚝딱의-말"), ("states", "07-추천-안의-상태별-화면"),
            ("quick", "08-몇-초-만에-끝나는-일"), ("family", "09-뒤에서-도는-일-세-가지"), ("decide", "10-정할-것"), ("notes", "11-확인한-것과-가정한-것")]

MOVING = """() => {
  const snap = () => ({
    mascot: [...document.querySelectorAll('.phone .mascot svg')].map((s) => s.innerHTML.length + ':' + [...s.querySelectorAll('[transform]')].map((e) => e.getAttribute('transform')).join('|')),
    spin: [...document.querySelectorAll('.spin')].map((e) => getComputedStyle(e).transform),
    flow: [...document.querySelectorAll('.bar.flow div')].map((e) => getComputedStyle(e).transform),
    dots: [...document.querySelectorAll('.typing i')].map((e) => getComputedStyle(e).transform + getComputedStyle(e).opacity),
    tag: [...document.querySelectorAll('.doing-tag i')].map((e) => getComputedStyle(e).opacity),
  })
  const a = snap()
  return new Promise((done) => setTimeout(() => {
    const b = snap()
    const moved = (k) => a[k].filter((x, i) => x !== b[k][i]).length + '/' + a[k].length
    done({ mascot: moved('mascot'), spin: moved('spin'), flow: moved('flow'), dots: moved('dots'), tag: moved('tag') })
  }, 430))
}"""

OVERFLOW = """() => {
  const wide = document.documentElement.scrollWidth - document.documentElement.clientWidth
  const out = []
  for (const el of document.querySelectorAll('.phone .card, .phone .bubble, .phone .u-tiles > div, .phone .u-stats > div, .phone .rows > div, .phone .doing, .phone .doing-tag')) {
    if (el.scrollWidth > el.clientWidth + 1) out.push(el.className + ' ' + el.scrollWidth + '>' + el.clientWidth)
  }
  const phones = [...document.querySelectorAll('.phone')].filter((p) => p.getBoundingClientRect().right > document.documentElement.clientWidth + 1).length
  return { page_overflow_px: wide, clipped: out.slice(0, 8), phones_past_edge: phones }
}"""


def main() -> int:
    SHOTS.mkdir(exist_ok=True)
    for old in SHOTS.glob("*.png"):
        old.unlink()
    report: dict = {}
    with sync_playwright() as p:
        browser = p.chromium.launch()
        errors: list[str] = []

        # ---- 넓은 화면: 구역마다 찍는다
        page = browser.new_page(viewport={"width": 1760, "height": 1000}, device_scale_factor=2)
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
        page.goto(URL)
        page.wait_for_selector(".phone .mascot svg")
        page.wait_for_timeout(1200)
        report["phones"] = page.locator(".phone").count()
        report["moving_desktop"] = page.evaluate(MOVING)
        for sid, name in SECTIONS:
            page.locator(f"#{sid}").screenshot(path=str(SHOTS / f"{name}.png"))

        # ---- 직접 눌러 보기: 승인 → 실행 중 → 다른 부탁 → 끝남
        t = page.locator("#try")
        t.scroll_into_view_if_needed()
        steps: dict = {}
        steps["pending_mood"] = t.locator(".mascot").get_attribute("data-state")
        t.screenshot(path=str(SHOTS / "04a-눌러-보기-누르기-전.png"))
        t.locator(".phone .pill.black").click()
        page.wait_for_timeout(450)
        steps["pressed"] = {"mood": t.locator(".mascot").get_attribute("data-state"), "doing": t.locator(".doing").count(), "tag": t.locator(".doing-tag").count(),
                            "speech": t.locator(".phone .bubble", has_text="그동안 다른 것을 부탁하셔도 돼요").count()}
        t.screenshot(path=str(SHOTS / "04b-눌러-보기-누른-직후.png"))
        page.wait_for_timeout(1100)
        steps["running"] = {"mood": t.locator(".mascot").get_attribute("data-state"), "speech": t.locator(".phone .bubble", has_text="그동안 다른 것을 부탁하셔도 돼요").count(),
                            "send_disabled": t.locator(".composer textarea").is_disabled()}
        t.screenshot(path=str(SHOTS / "04c-눌러-보기-실행-중.png"))
        t.locator(".composer textarea").fill("내일 3교시 끝나고 학부모 상담 일정 넣어 줘")
        t.locator(".composer .send").click()
        page.wait_for_timeout(700)
        steps["chatting"] = {"mood": t.locator(".mascot").get_attribute("data-state"), "dots": t.locator(".typing").count(), "tag": t.locator(".doing-tag").count(),
                             "doing_still": t.locator(".doing").count()}
        t.screenshot(path=str(SHOTS / "04d-눌러-보기-다른-부탁에-답하는-중.png"))
        page.wait_for_timeout(1600)
        steps["answered"] = {"mood": t.locator(".mascot").get_attribute("data-state"), "dots": t.locator(".typing").count()}
        t.get_by_role("button", name="화면 새로 고치기").click()
        page.wait_for_timeout(900)
        steps["after_refresh"] = {"doing": t.locator(".doing").count(), "tag": t.locator(".doing-tag").count()}
        page.wait_for_selector("#try .line.green", timeout=20000)
        page.wait_for_timeout(600)
        steps["done"] = {"mood": t.locator(".mascot").get_attribute("data-state"), "doing": t.locator(".doing").count(), "tag": t.locator(".doing-tag").count(),
                         "state": t.locator(".card.approval .state").inner_text(), "line": t.locator(".line.green").inner_text()}
        t.screenshot(path=str(SHOTS / "04e-눌러-보기-끝남.png"))
        # 실패로 끝나는 길
        t.get_by_role("button", name="처음으로").click()
        t.get_by_role("button", name="실패", exact=True).click()
        t.locator(".phone .pill.black").click()
        page.wait_for_selector("#try .line.red", timeout=20000)
        page.wait_for_timeout(600)
        steps["failed"] = {"mood": t.locator(".mascot").get_attribute("data-state"), "state": t.locator(".card.approval .state").inner_text()}
        t.screenshot(path=str(SHOTS / "04f-눌러-보기-실패.png"))
        report["try_it"] = steps
        page.close()

        # ---- 휴대폰 폭: 옆으로 넘치지 않는지
        for width in (390, 360):
            m = browser.new_page(viewport={"width": width, "height": 800}, device_scale_factor=2, is_mobile=True, has_touch=True)
            m.on("pageerror", lambda e: errors.append(str(e)))
            m.goto(URL)
            m.wait_for_selector(".phone .mascot svg")
            m.wait_for_timeout(800)
            report[f"mobile_{width}"] = m.evaluate(OVERFLOW)
            if width == 390:
                report["moving_mobile"] = m.evaluate(MOVING)
                for sid, name in (("usage", "20-휴대폰-폭-사용-기록-카드"), ("states", "21-휴대폰-폭-상태별-화면"), ("try", "22-휴대폰-폭-눌러-보기")):
                    m.locator(f"#{sid}").screenshot(path=str(SHOTS / f"{name}.png"))
            m.close()
        report["errors"] = errors
        browser.close()
    print(json.dumps(report, ensure_ascii=False, indent=1))
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
