"""첫 화면 제안의 노출·철회를 로컬 Chromium과 모의 API로 검증한다.

frontend에서 npm install, Python 환경에 playwright와 Chromium 설치 후 실행:
    python backend/scripts/starter_regression_check.py [--port 26339]
"""

from __future__ import annotations

import argparse
from urllib.parse import urlsplit

from playwright.sync_api import Page, Route, expect, sync_playwright

from attachment_regression_check import MockAPI, vite


INTRO = {"id": 1, "type": "schedule", "source": "intro", "text": "이번 주 일정 좀 봐 줘"}
PERSONAL = {"id": 2, "type": "deadline", "source": "agent", "text": "성적표 마감 준비를 도와줘"}
CLASS = {"id": 3, "type": "teaching", "source": "agent", "text": "다음 공개 수업 준비를 도와줘"}
PREP = {"id": 4, "type": "prepare", "source": "agent", "text": "채점 자료를 정리해 줘"}


class StarterAPI(MockAPI):
    def __init__(self, page: Page, base: str, items: list[dict], *, hold_intro: bool = False):
        self.items = items
        self.hold_intro = hold_intro
        self.old_intro: Route | None = None
        self.impressions: list[dict] = []
        self.first_screen: list[dict] = []
        super().__init__(page, base)

    def respond(self, route: Route):
        req = route.request
        url = urlsplit(req.url)
        if f"{url.scheme}://{url.netloc}" != self.base:
            return super().respond(route)
        if url.path == "/api/starters":
            return route.fulfill(json={"items": self.items, "pending": self.hold_intro and self.old_intro is None, "welcome": "first"})
        if url.path == "/api/starters/seen":
            body = req.post_data_json
            self.impressions.append(body)
            if self.hold_intro and body["ids"] == [INTRO["id"]]:
                self.old_intro = route
                self.items = [PERSONAL]
                return
            return route.fulfill(json={"view": body.get("view", 202)})
        if url.path == "/api/chat":
            self.first_screen.append(req.post_data_json["first_screen"])
        return super().respond(route)


def refresh(page: Page) -> None:
    with page.expect_response("**/api/starters") as response:
        page.evaluate('document.dispatchEvent(new Event("visibilitychange"))')
    assert response.value.ok


def send_text(page: Page, api: StarterAPI) -> dict:
    page.locator("textarea").fill("안녕하세요")
    with page.expect_response("**/api/chat"):
        page.locator("textarea").press("Enter")
    return api.first_screen[-1]


def stale_seen(page: Page, base: str) -> None:
    api = StarterAPI(page, base, [INTRO], hold_intro=True)
    with page.expect_response("**/api/starters/seen", timeout=10000):
        expect(page.get_by_role("button", name=PERSONAL["text"])).to_be_visible(timeout=8000)
    assert api.impressions == [{"ids": [1]}, {"ids": [2]}], api.impressions
    assert api.old_intro is not None
    with page.expect_response("**/api/starters/seen"):
        api.old_intro.fulfill(json={"view": 101})
    assert send_text(page, api) == {"view": 202, "picked": None, "lead": None}, api.first_screen


def revoke_seen(page: Page, base: str) -> None:
    with page.expect_response("**/api/starters/seen"):
        api = StarterAPI(page, base, [PERSONAL, CLASS])
    # 글을 쓰던 중이라도 서버가 철회한 문구는 남지 않아야 한다.
    page.locator("textarea").fill("아직 쓰는 중")
    api.items = [CLASS]
    refresh(page)
    expect(page.get_by_role("button", name=PERSONAL["text"])).to_have_count(0)
    expect(page.get_by_role("button", name=CLASS["text"])).to_be_visible()
    api.items = [{**INTRO, "id": None}]
    refresh(page)
    expect(page.get_by_role("button", name=CLASS["text"])).to_have_count(0)
    expect(page.get_by_role("button", name=INTRO["text"])).to_be_visible()
    assert send_text(page, api) == {"view": None, "picked": None, "lead": None}, api.first_screen


def partial_visibility(page: Page, base: str) -> None:
    api = StarterAPI(page, base, [PERSONAL, CLASS, PREP])
    list_box = page.locator(".starters")
    # 세로 목록의 일부만 보이면 보이는 두 버튼만 세고, 셋째는 나중에 같은 노출에 추가한다.
    with page.expect_response("**/api/starters/seen"):
        list_box.evaluate("""el => {
          const last = el.lastElementChild
          el.style.height = `${last.getBoundingClientRect().top - el.getBoundingClientRect().top}px`
          el.style.overflow = "hidden"
        }""")
    assert api.impressions == [{"ids": [2, 3]}], api.impressions
    with page.expect_response("**/api/starters/seen"):
        list_box.evaluate('el => { el.style.height = ""; el.style.overflow = "" }')
    assert api.impressions == [{"ids": [2, 3]}, {"ids": [4], "view": 202}], api.impressions
    assert send_text(page, api) == {"view": 202, "picked": None, "lead": None}, api.first_screen


def continuous_visibility(page: Page, base: str) -> None:
    api = StarterAPI(page, base, [PERSONAL])
    expect(page.get_by_role("button", name=PERSONAL["text"])).to_be_visible()

    def visibility(hidden: bool) -> None:
        page.evaluate("""hidden => {
          Object.defineProperty(document, "visibilityState", {value: hidden ? "hidden" : "visible", configurable: true})
          document.dispatchEvent(new Event("visibilitychange"))
        }""", hidden)

    page.wait_for_timeout(1200)
    visibility(True)
    page.wait_for_timeout(1200)
    assert not api.impressions, api.impressions
    visibility(False)
    page.wait_for_timeout(1200)
    assert not api.impressions, api.impressions
    with page.expect_response("**/api/starters/seen"):
        expect(page.get_by_role("button", name=PERSONAL["text"])).to_be_visible()
    assert api.impressions == [{"ids": [2]}], api.impressions


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=26339)
    args = parser.parse_args()
    cases = (stale_seen, revoke_seen, partial_visibility, continuous_visibility)
    passed = 0
    with vite(args.port) as base, sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        try:
            for run in cases:
                # 인사를 한 글자씩 쓰는 동안에는 제안이 아직 없다. 여기서 보는 것은 제안의 노출 기록이라, 움직임을 줄여 곧바로 보이게 한다
                page = browser.new_page(viewport={"width": 1280, "height": 900}, reduced_motion="reduce")
                try:
                    page.set_default_timeout(5000)
                    run(page, base)
                    passed += 1
                    print(f"PASS {run.__name__}", flush=True)
                except Exception as exc:
                    print(f"FAIL {run.__name__}: {exc}", flush=True)
                finally:
                    page.context.close()
        finally:
            browser.close()
    print(f"{passed}/{len(cases)} passed", flush=True)
    raise SystemExit(passed != len(cases))


if __name__ == "__main__":
    main()
