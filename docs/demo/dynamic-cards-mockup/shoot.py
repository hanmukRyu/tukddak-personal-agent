"""목업 페이지를 휴대폰 너비로 열어 눌러 보고, 장면마다 캡처를 shots/ 에 남긴다. 모델을 부르지 않는다.

    cd backend && .venv/bin/python ../docs/demo/dynamic-cards-mockup/shoot.py

확인하는 것(하나라도 어긋나면 멈춘다):
- 브라우저 콘솔에 오류가 없다.
- 페이지의 카드가 모두 도구의 인자 규칙에 맞는다(페이지가 스스로 센 수).
- 보내기 버튼을 누르면 다음 말이 나가고, 네 번째 말까지 간다.
- 눌러 보는 줄을 누르면 내용이 펼쳐지고 다시 누르면 접힌다. "모두 보기"를 누르면 숨은 줄이 모두 보인다.
- "아래에서 창이 올라온다"로 바꾸면 줄을 눌렀을 때 창이 뜨고, Esc 로 닫힌다.
- 휴대폰 너비에서 가로로 넘치는 곳이 없다(페이지, 말풍선, 카드, 표).
"""

from __future__ import annotations

from pathlib import Path

from playwright.sync_api import Page, sync_playwright

HERE = Path(__file__).resolve().parent
SHOTS = HERE / "shots"
WIDTH = 430


def overflow(page: Page) -> list[str]:
    """가로로 넘치는 곳. 비어 있으면 통과."""
    return page.evaluate(
        """() => {
          const out = []
          if (document.documentElement.scrollWidth > innerWidth + 1) out.push(`페이지가 ${document.documentElement.scrollWidth - innerWidth}px 넘친다`)
          for (const e of document.querySelectorAll('.phone, .phone .bubble, .phone .card, .phone .dc-table, .phone .dc-row-btn, .phone .dc-detail, .sheet')) {
            if (e.offsetParent === null) continue
            if (e.scrollWidth > e.clientWidth + 1) out.push(`${e.className}: ${e.scrollWidth - e.clientWidth}px 넘친다 (${(e.textContent || '').slice(0, 24)})`)
            const r = e.getBoundingClientRect()
            if (r.right > innerWidth + 1) out.push(`${e.className}: 화면 오른쪽 밖으로 나간다`)
          }
          return out
        }""")


def shot(page: Page, name: str, *selectors: str) -> None:
    """고른 요소들을 한 장에 담는다(문서 좌표로 잘라 낸다)."""
    box = page.evaluate(
        """(sels) => {
          const rs = sels.flatMap((s) => [...document.querySelectorAll(s)]).filter((e) => e.offsetParent !== null).map((e) => e.getBoundingClientRect())
          const x0 = Math.min(...rs.map((r) => r.left)), y0 = Math.min(...rs.map((r) => r.top))
          const x1 = Math.max(...rs.map((r) => r.right)), y1 = Math.max(...rs.map((r) => r.bottom))
          return { x: Math.max(0, x0 - 6) + scrollX, y: Math.max(0, y0 - 6 + scrollY), width: x1 - x0 + 12, height: y1 - y0 + 12 }
        }""", list(selectors))
    page.screenshot(path=str(SHOTS / name), clip=box, full_page=True)
    print(f"  {name}")


def turn(n: int) -> tuple[str, str]:
    """장면 1의 n 번째 말과 그 답."""
    return (f"#flow-after .msgs > .msg:nth-child({2 * n - 1})", f"#flow-after .msgs > .msg:nth-child({2 * n})")


def main() -> None:
    SHOTS.mkdir(exist_ok=True)
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        # 움직임을 줄인 화면으로 연다. 화살표가 도는 중이거나 답을 쓰는 중인 모습이 캡처에 찍히지 않는다.
        page = browser.new_page(viewport={"width": WIDTH, "height": 900}, device_scale_factor=2, reduced_motion="reduce")
        errors: list[str] = []
        page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.goto(HERE.joinpath("index.html").as_uri())
        page.wait_for_selector("#verdict[data-cards]")
        page.evaluate("document.fonts.ready")

        cards, bad = (int(page.get_attribute("#verdict", k)) for k in ("data-cards", "data-bad"))
        assert bad == 0, page.inner_text("#verdict")
        print(f"카드 {cards}장이 인자 규칙에 맞는다")

        flow = page.locator("#flow-after")
        rows = lambda n: page.locator(f"{turn(n)[1]} .dc-row-btn")      # noqa: E731

        # 첫 번째 말: 교재별 카드. 합계 줄을 눌러 펼치고 다시 접는다.
        assert flow.get_attribute("data-shown") == "1"
        shot(page, "flow-1-books.png", *turn(1))
        rows(1).first.click()
        assert rows(1).first.get_attribute("aria-expanded") == "true"
        assert page.locator(f"{turn(1)[1]} .dc-detail:visible").count() == 1
        shot(page, "flow-1-books-open.png", *turn(1))
        rows(1).first.click()
        assert page.locator(f"{turn(1)[1]} .dc-detail:visible").count() == 0

        # 보내기 버튼으로 네 번째 말까지 간다.
        names = {2: "flow-2-list.png", 3: "flow-3-table.png", 4: "flow-4-rows.png"}
        for n in (2, 3, 4):
            flow.locator(".send").click()
            page.wait_for_selector(f"#flow-after[data-shown='{n}']")
            shot(page, names[n], *turn(n))
            if n == 3:
                rows(3).first.click()
                shot(page, "flow-3-table-open.png", *turn(3))
        assert flow.locator(".send").is_disabled()

        # 네 번째 답: 3개만 보이다가 "모두 보기"로 8개가 된다. 한 줄을 눌러 본다.
        assert page.locator(f"{turn(4)[1]} .dc-row:visible").count() == 3
        page.locator(f"{turn(4)[1]} .dc-more").click()
        assert page.locator(f"{turn(4)[1]} .dc-row:visible").count() == 8
        rows(4).nth(3).click()
        shot(page, "flow-4-rows-all.png", *turn(4))
        page.locator(f"{turn(4)[1]} .json-btn").click()
        assert page.locator(f"{turn(4)[1]} .json:visible").count() == 1
        shot(page, "flow-4-rows-json.png", f"{turn(4)[1]} .card-wrap")
        page.locator(f"{turn(4)[1]} .json-btn").click()
        assert not overflow(page), overflow(page)

        # 지금의 답(사람이 쓴 것). 메모 보기를 눌러 펼친다.
        shot(page, "flow-now.png", "#flow-now")
        page.locator("#flow-now .done-card .pill.black").click()
        shot(page, "flow-now-note-open.png", "#flow-now .msgs > .msg:nth-child(6)")

        # 우리 일의 장면과 카드 없는 장면.
        shot(page, "scene-2-compare.png", "#scene-compare")
        shot(page, "scene-3-made.png", "#scene-made")
        page.locator("#scene-made .dc-row-btn").first.click()
        shot(page, "scene-3-made-open.png", "#scene-made")
        shot(page, "scene-4-places.png", "#scene-places")
        page.locator("#scene-places .dc-row-btn").nth(1).click()
        shot(page, "scene-4-places-open.png", "#scene-places")
        shot(page, "scene-5-week.png", "#scene-week")
        shot(page, "scene-6-fact.png", "#scene-fact")
        shot(page, "scene-7-heart.png", "#scene-heart")
        shot(page, "scene-8-did.png", "#scene-did")
        shot(page, "parts.png", "#parts")
        assert not overflow(page), overflow(page)

        # 아래에서 창이 올라오는 쪽.
        page.locator("[data-drill='sheet']").click()
        page.locator("#scene-places").scroll_into_view_if_needed()
        page.locator("#scene-places .dc-row-btn").nth(1).click()
        page.wait_for_selector(".sheet")
        page.wait_for_timeout(300)
        assert not overflow(page), overflow(page)
        page.screenshot(path=str(SHOTS / "sheet.png"))
        print("  sheet.png")
        page.keyboard.press("Escape")
        assert page.locator(".sheet").count() == 0

        # 넓은 화면에서 본 페이지 전체(읽는 사람이 보는 모습).
        wide = browser.new_page(viewport={"width": 1280, "height": 900})
        wide.on("pageerror", lambda e: errors.append(str(e)))
        wide.goto(HERE.joinpath("index.html").as_uri())
        wide.wait_for_selector("#verdict[data-cards]")
        wide.locator("#flow-after .send").click()      # 여기서는 움직임을 줄이지 않았다: 답을 쓰는 점이 보였다가 답으로 바뀐다
        wide.wait_for_selector("#flow-after .typing")
        wide.wait_for_selector("#flow-after[data-shown='2']")
        assert wide.locator("#flow-after .typing").count() == 0
        wide.locator("#flow-after-slot .chip-btn", has_text="끝까지 보기").click()
        assert wide.locator("#flow-after").get_attribute("data-shown") == "4"
        wide.screenshot(path=str(SHOTS / "page-wide.png"), full_page=True)
        print("  page-wide.png")
        assert wide.evaluate("document.documentElement.scrollWidth <= innerWidth + 1"), "넓은 화면에서 페이지가 가로로 넘친다"

        assert not errors, errors
        browser.close()
    print("모두 통과")


if __name__ == "__main__":
    main()
