"""목업 페이지(index.html)를 브라우저로 열어 확인하고, 화면을 찍어 shots/ 에 둔다.

쓰는 법(저장소 맨 위에서, Playwright 가 있는 파이썬으로):  python docs/demo/first-screen-starters-mockup/shoot.py
확인하는 것: 스크립트 오류가 없는지, 지금 화면의 버튼이 실제 앱의 글과 같은지, 바꾼 화면에 TED 와 5문항이 없고 시험일과 기록의 문항 수가 있는지,
버튼이 화면 안에 다 보이는지, 버튼의 글과 꼬리표가 서버의 길이 제한 안인지, 넓은 화면과 휴대폰 폭에서 넘치지 않는지.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

HERE = Path(__file__).resolve().parent
URL = (HERE / "index.html").as_uri()
SHOTS = HERE / "shots"
TEXT_MAX, HINT_MAX = 60, 18      # backend/app/starter.py

# 휴대폰마다: 버튼의 꼬리표와 글, 버튼이 채팅 칸 안에 다 보이는지, 버튼 위의 한마디.
PHONES = """() => [...document.querySelectorAll('.phone')].map((ph) => {
  const box = ph.querySelector('.msgs').getBoundingClientRect()
  const buttons = [...ph.querySelectorAll('.starters button')].map((b) => {
    const r = b.getBoundingClientRect(), hint = b.querySelector('small')
    return { hint: hint ? hint.textContent : '', text: [...b.childNodes].filter((n) => n.nodeType === 3).map((n) => n.textContent).join(''),
             in_view: r.top >= box.top - 1 && r.bottom <= box.bottom + 1, cut: b.scrollWidth > b.clientWidth + 1 }
  })
  const lead = ph.querySelector('.welcome-later .bubble')
  const lr = lead && lead.getBoundingClientRect()
  return { buttons, lead: lead ? lead.textContent : '', lead_in_view: !lead || (lr.top >= box.top + 14 && lr.bottom <= box.bottom), title: ph.closest('.shot').querySelector('.head').childNodes[0].textContent }
})"""

OVERFLOW = """() => ({
  page_overflow_px: document.documentElement.scrollWidth - document.documentElement.clientWidth,
  clipped: [...document.querySelectorAll('.phone .card, .phone .bubble, .phone .starters button')]
    .filter((el) => el.scrollWidth > el.clientWidth + 1).map((el) => el.className + ' ' + el.scrollWidth + '>' + el.clientWidth).slice(0, 8),
})"""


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
        page.wait_for_timeout(1500)      # 채팅이 맨 아래로 내려가고 버튼이 다 올라올 때까지
        phones = page.evaluate(PHONES)
        report["phones"] = phones
        by = {ph["title"]: ph for ph in phones}
        texts = lambda t: [b["text"] for b in by[t]["buttons"]]  # noqa: E731
        now, after = texts("지금"), texts("바꾸면")
        checks.append(("지금 화면의 버튼이 실제 앱의 글과 같다",
                       now == ["등록해 둔 지문으로 변형문제 5문항 만들어 줘", "수업 도입부에 쓸 만한 5분 안팎 영어 TED 강연 3개 찾아 줘"]))
        checks.append(("바꾼 화면에는 TED 와 5문항이 없다", not any("TED" in t or "5문항" in t for t in after)))
        checks.append(("바꾼 화면은 시험일을 여쭙고(한마디와 버튼), 문항 수를 기록의 20문항으로 쓴다",
                       "기말고사가 언제예요?" in by["바꾸면"]["lead"] and any("날짜 등록할게" in t for t in after) and any("20문항" in t for t in after)))
        checks.append(("기록이 적은 선생님에게는 5문항으로 돌아간다", any("5문항" in t for t in texts("다. 기록이 적은 선생님"))))
        checks.append(("정말 처음 온 선생님의 화면에는 TED 가 없고 버튼이 세 개다",
                       len(texts("라. 정말 처음 온 선생님")) == 3 and not any("TED" in t for t in texts("라. 정말 처음 온 선생님"))))
        every = [b for ph in phones for b in ph["buttons"]]
        checks.append(("휴대폰마다 버튼이 많아야 세 개다", all(1 <= len(ph["buttons"]) <= 3 for ph in phones)))
        checks.append(("버튼이 모두 화면 안에 다 보인다", all(b["in_view"] and not b["cut"] for b in every)))
        checks.append(("뚝딱의 한마디가 있는 화면에서는 그 말이 잘리지 않고 보인다", sum(1 for ph in phones if ph["lead"]) == 4 and all(ph["lead_in_view"] for ph in phones)))
        checks.append((f"버튼의 글은 {TEXT_MAX}자, 꼬리표는 {HINT_MAX}자 안이다", all(len(b["text"]) <= TEXT_MAX and len(b["hint"]) <= HINT_MAX for b in every)))
        report["longest"] = max((len(b["text"]) for b in every), default=0)

        page.locator("#top").screenshot(path=str(SHOTS / "00-한눈에.png"))
        page.locator("#pair").screenshot(path=str(SHOTS / "01-같은-선생님-지금과-바꾼-뒤.png"))
        for i, name in enumerate(("지금", "바꾸면")):
            page.locator("#pair .phone").nth(i).screenshot(path=str(SHOTS / f"01{'ab'[i]}-{name}.png"))
        page.locator("#states").screenshot(path=str(SHOTS / "02-선생님의-상태가-다르면.png"))
        page.locator("#from").screenshot(path=str(SHOTS / "03-버튼의-글은-어디서-오나.png"))
        page.locator("#order").screenshot(path=str(SHOTS / "04-무엇을-먼저-놓나.png"))
        page.locator("#decide").screenshot(path=str(SHOTS / "05-정할-것.png"))
        page.locator("#notes").screenshot(path=str(SHOTS / "06-확인한-것과-가정한-것.png"))
        report["overflow_desktop"] = page.evaluate(OVERFLOW)
        checks.append(("넓은 화면에서 넘치거나 잘리는 것이 없다", report["overflow_desktop"] == {"page_overflow_px": 0, "clipped": []}))

        for width in (390, 360):
            small = browser.new_page(viewport={"width": width, "height": 800}, device_scale_factor=2)
            small.on("pageerror", lambda e: errors.append(str(e)))
            small.goto(URL)
            small.wait_for_selector(".phone .mascot svg")
            small.wait_for_timeout(1500)
            report[f"overflow_{width}"] = small.evaluate(OVERFLOW)
            seen = small.evaluate(PHONES)
            checks.append((f"{width}px 에서 넘치거나 잘리는 것이 없고 버튼이 다 보인다",
                           report[f"overflow_{width}"] == {"page_overflow_px": 0, "clipped": []} and all(b["in_view"] and not b["cut"] for ph in seen for b in ph["buttons"])))
            small.locator("#pair .phone").nth(1).screenshot(path=str(SHOTS / f"07-{width}px-바꾸면.png"))
            small.close()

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
