"""목업 페이지(index.html)를 브라우저로 열어 확인하고, 화면을 찍어 shots/ 에 둔다.

쓰는 법(저장소 맨 위에서, Playwright 가 있는 파이썬으로):  python docs/demo/login-typing-mockup/shoot.py
확인하는 것: 스크립트 오류가 없는지, 인사가 실제로 한 글자씩 써지는지, 안 1 에서 카드가 인사 뒤에 나오는지,
쓰는 동안 말풍선과 카드의 자리가 움직이지 않는지, 다 쓴 모양이 지금 화면과 같은지, 화면을 누르면 건너뛰는지, 좁은 화면에서 넘치지 않는지.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

HERE = Path(__file__).resolve().parent
URL = (HERE / "index.html").as_uri()
SHOTS = HERE / "shots"

# 휴대폰 틀 안에서 본 말풍선과 카드의 자리, 써진 글자 수, 카드가 보이는지.
STATE = """(el) => {
  const box = el.getBoundingClientRect()
  const live = [...el.querySelectorAll('.type-live .bubble')]
  const card = el.querySelector('.login-card')
  const top = (e) => Math.round(e.getBoundingClientRect().top - box.top)
  return {
    bubbles: live.map(top),
    chars: live.map((b) => b.textContent.length),
    dots: el.querySelectorAll('.type-live .dots').length,
    caret: el.querySelectorAll('.type-live .caret').length,
    card_top: top(card),
    card_shown: getComputedStyle(card).visibility === 'visible',
  }
}"""

OVERFLOW = """() => {
  const wide = document.documentElement.scrollWidth - document.documentElement.clientWidth
  const out = []
  for (const el of document.querySelectorAll('.phone .card, .phone .bubble, .phone .provider, .phone .login-legal')) {
    if (el.scrollWidth > el.clientWidth + 1) out.push(el.className + ' ' + el.scrollWidth + '>' + el.clientWidth)
  }
  // 로그인 화면은 내용을 아래에 붙여 그린다. 화면이 낮으면 맨 위 말풍선이 위로 넘쳐 잘린다(스크롤로도 닿지 않는다).
  const clipped = [...document.querySelectorAll('.phone .msgs')].filter((m) => {
    const first = m.querySelector('.type-ghost .bubble')
    return m.scrollHeight > m.clientHeight + 1 || first.getBoundingClientRect().top < m.getBoundingClientRect().top + 14
  }).length
  return { page_overflow_px: wide, clipped: out.slice(0, 8), phones_cut_at_top: clipped }
}"""


def main() -> int:
    SHOTS.mkdir(exist_ok=True)
    for old in SHOTS.glob("*.png"):
        old.unlink()
    report: dict = {}
    checks: list[tuple[str, bool]] = []
    with sync_playwright() as p:
        browser = p.chromium.launch()
        errors: list[str] = []
        page = browser.new_page(viewport={"width": 1500, "height": 1000}, device_scale_factor=2)
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
        page.goto(URL)
        page.wait_for_selector(".phone .mascot svg")
        page.locator("#top").screenshot(path=str(SHOTS / "00-한눈에.png"))

        # ---- 직접 보기(안 1): 쓰는 동안 여러 번 재서 차례와 자리를 본다
        t = page.locator("#try")
        t.scroll_into_view_if_needed()
        phone = t.locator(".phone")
        page.locator("#again").click()
        seen: list[dict] = []
        for i in range(60):
            seen.append(phone.evaluate(STATE))
            if i == 1:
                t.screenshot(path=str(SHOTS / "01a-직접-보기-점-세-개.png"))
            if seen[-1]["chars"][:1] and 4 <= seen[-1]["chars"][0] <= 12 and not (SHOTS / "01b-직접-보기-첫-말풍선.png").exists():
                t.screenshot(path=str(SHOTS / "01b-직접-보기-첫-말풍선.png"))
            if len(seen[-1]["chars"]) == 2 and 15 <= seen[-1]["chars"][1] <= 45 and not (SHOTS / "01c-직접-보기-둘째-말풍선.png").exists():
                t.screenshot(path=str(SHOTS / "01c-직접-보기-둘째-말풍선.png"))
            if seen[-1]["card_shown"]:
                break
            page.wait_for_timeout(90)
        page.wait_for_timeout(600)
        t.screenshot(path=str(SHOTS / "01d-직접-보기-다-썼다.png"))
        final = phone.evaluate(STATE)
        status = t.locator(".try-status").inner_text()
        typing = [s for s in seen if not s["card_shown"]]
        first_tops = {s["bubbles"][0] for s in seen if s["bubbles"]}
        second_tops = {s["bubbles"][1] for s in seen if len(s["bubbles"]) > 1}
        # 카드의 자리는 보이지 않는 동안(자리만 잡아 둔 동안)의 것과 다 올라온 뒤의 것을 견준다. 올라오는 0.35초 동안은 6px 아래에서 시작한다.
        report["try_after"] = {"samples": len(seen), "first_bubble_tops": sorted(first_tops), "second_bubble_tops": sorted(second_tops),
                               "card_tops_while_hidden": sorted({s["card_top"] for s in typing}), "final": final, "status": status}
        checks.append(("안 1: 처음에는 점 세 개만 있다", seen[0]["dots"] == 1 and seen[0]["chars"] == [0]))
        checks.append(("안 1: 글자가 하나씩 늘어난다", len({tuple(s["chars"]) for s in typing}) >= 8 and any(s["caret"] for s in typing)))
        checks.append(("안 1: 쓰는 동안 카드가 보이지 않는다", len(typing) >= 8 and all(not s["card_shown"] for s in typing)))
        checks.append(("안 1: 다 쓰면 카드가 보인다", final["card_shown"] and final["dots"] == 0 and final["caret"] == 0))
        checks.append(("안 1: 쓰는 동안 말풍선과 카드의 자리가 움직이지 않는다", len(first_tops) == 1 and len(second_tops) == 1 and {s["card_top"] for s in typing} == {final["card_top"]}))
        checks.append(("안 1: 로그인 카드가 나온 때를 알린다", "로그인 카드가 올라왔습니다" in status))

        # ---- 화면을 눌러 건너뛴다
        page.locator("#again").click()
        page.wait_for_timeout(700)
        mid = phone.evaluate(STATE)
        phone.locator(".app").click(position={"x": 190, "y": 200})
        page.wait_for_timeout(120)
        skipped = phone.evaluate(STATE)
        status = t.locator(".try-status").inner_text()
        report["skip"] = {"before": mid, "after": skipped, "status": status}
        checks.append(("쓰는 도중에 화면을 누르면 바로 다 보인다", not mid["card_shown"] and skipped["card_shown"] and skipped["chars"] == final["chars"] and "건너뛰었습니다" in status))

        # ---- 안 2: 카드는 처음부터 있다
        t.get_by_role("button", name="안 2: 카드는 처음부터").click()
        page.wait_for_timeout(250)
        with_start = t.locator(".phone").evaluate(STATE)
        t.screenshot(path=str(SHOTS / "02a-안2-쓰는-중.png"))
        page.wait_for_timeout(4600)
        with_end = t.locator(".phone").evaluate(STATE)
        report["try_with"] = {"start": with_start, "end": with_end, "status": t.locator(".try-status").inner_text()}
        checks.append(("안 2: 카드는 쓰는 동안에도 보이고 자리가 같다", with_start["card_shown"] and with_start["chars"] != with_end["chars"] and with_start["card_top"] == with_end["card_top"]))

        # ---- 지금: 움직임이 없다
        t.get_by_role("button", name="지금").click()
        page.wait_for_timeout(150)
        now = t.locator(".phone").evaluate(STATE)
        t.screenshot(path=str(SHOTS / "02b-지금.png"))
        report["try_now"] = now
        checks.append(("다 쓴 모양이 지금 화면과 같다(말풍선과 카드의 자리, 글자 수)", now == final and now == with_end))

        # ---- 나란히: 화면에 들어온 뒤에 쓰기 시작하고, 다 쓰면 셋이 같다
        c = page.locator("#compare")
        c.scroll_into_view_if_needed()
        page.locator("#again-all").click()
        page.wait_for_timeout(1500)
        c.screenshot(path=str(SHOTS / "03a-나란히-쓰는-중.png"))
        during = [ph.evaluate(STATE) for ph in c.locator(".phone").all()]
        page.wait_for_timeout(3800)
        c.screenshot(path=str(SHOTS / "03b-나란히-다-썼다.png"))
        after = [ph.evaluate(STATE) for ph in c.locator(".phone").all()]
        report["compare"] = {"during": during, "after": after}
        checks.append(("나란히: 쓰는 중에 지금은 다 보이고, 안 1 은 카드가 없고, 안 2 는 카드가 있다",
                       during[0]["card_shown"] and during[0]["dots"] + during[0]["caret"] == 0 and not during[1]["card_shown"] and during[2]["card_shown"] and during[2]["dots"] + during[2]["caret"] == 1))
        checks.append(("나란히: 다 쓰면 셋이 같다", after[0] == after[1] == after[2]))

        page.locator("#steps").screenshot(path=str(SHOTS / "04-안1-순간별-화면.png"))
        page.locator("#decide").screenshot(path=str(SHOTS / "05-정할-것.png"))
        page.locator("#notes").screenshot(path=str(SHOTS / "06-확인한-것과-가정한-것.png"))
        report["overflow_desktop"] = page.evaluate(OVERFLOW)
        checks.append(("넓은 화면에서 넘치거나 잘리는 것이 없다", report["overflow_desktop"] == {"page_overflow_px": 0, "clipped": [], "phones_cut_at_top": 0}))

        # ---- 휴대폰 폭
        for width in (390, 360):
            small = browser.new_page(viewport={"width": width, "height": 800}, device_scale_factor=2)
            small.on("pageerror", lambda e: errors.append(str(e)))
            small.goto(URL)
            small.wait_for_selector(".phone .mascot svg")
            small.locator("#try").scroll_into_view_if_needed()
            small.wait_for_timeout(4600)
            report[f"overflow_{width}"] = small.evaluate(OVERFLOW)
            checks.append((f"{width}px 에서 넘치거나 잘리는 것이 없다", report[f"overflow_{width}"] == {"page_overflow_px": 0, "clipped": [], "phones_cut_at_top": 0}))
            small.locator("#try .phone").screenshot(path=str(SHOTS / f"07-{width}px-다-썼다.png"))
            small.close()

        # ---- 움직임을 줄인 화면: 처음부터 다 보인다
        calm = browser.new_context(viewport={"width": 1500, "height": 1000}, reduced_motion="reduce").new_page()
        calm.goto(URL)
        calm.wait_for_selector(".phone .mascot svg")
        calm.locator("#try").scroll_into_view_if_needed()
        calm.wait_for_timeout(200)
        reduced = calm.locator("#try .phone").evaluate(STATE)
        report["reduced_motion"] = reduced
        checks.append(("움직임을 줄인 화면에서는 처음부터 다 보인다", reduced["card_shown"] and reduced["chars"] == final["chars"] and reduced["dots"] == 0))

        report["errors"] = errors
        checks.append(("스크립트 오류가 없다", not errors))
        browser.close()

    print(json.dumps(report, ensure_ascii=False, indent=1))
    bad = 0
    for name, ok in checks:
        print(("PASS  " if ok else "FAIL  ") + name)
        bad += not ok
    print(f"{len(checks) - bad}/{len(checks)}")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
