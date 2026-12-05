"""새로 배포된 화면으로 스스로 바뀌는지를 로컬 Chromium과 모의 API로 검증한다.

서버가 API 응답마다 알리는 빌드 번호가 화면의 것과 달라지면 화면이 새로 고친다. 잃을 것이 있거나 선생님이 쓰고 있는 동안에는 기다린다.
개발 서버의 화면에는 빌드 번호가 없어서, 여기서 첫 문서에 번호를 끼워 넣는다.

frontend에서 npm install, Python 환경에 playwright와 Chromium 설치 후 실행:
    python backend/scripts/reload_regression_check.py [--port 26349]
"""

from __future__ import annotations

import argparse
from urllib.parse import urlsplit

from playwright.sync_api import Page, Route, expect, sync_playwright

from attachment_regression_check import MockAPI, vite


OLD, NEW = "aaaaaaaaaaaa", "bbbbbbbbbbbb"
WAIT_MS = 9000      # 화면이 3초마다 서버를 읽고 5초마다 다시 살핀다. 그 둘이 한 번씩은 지나가는 시간


class Tagged:
    """모의 API 의 답에 서버의 빌드 번호를 싣는다."""

    def __init__(self, route: Route, build: str):
        self.route, self.build = route, build

    @property
    def request(self):
        return self.route.request

    def fulfill(self, **kw):
        return self.route.fulfill(**{**kw, "headers": {**kw.get("headers", {}), "x-web-build": self.build}})

    def continue_(self, **kw):
        return self.route.continue_(**kw)

    def abort(self, *a):
        return self.route.abort(*a)


class DeployAPI(MockAPI):
    def __init__(self, page: Page, base: str, *, server_build: str = OLD, cached_once: bool = False, hold_chat: bool = False):
        self.page_build = OLD               # 브라우저가 받는 화면의 번호
        self.cached_once = cached_once      # 처음 한 번만 예전 화면을 내준다(브라우저가 받아 둔 것). 다시 받으면 새 화면이 온다
        self.server_build = server_build    # 서버가 API 응답에 싣는 번호
        self.loads = 0
        self.hold_chat = hold_chat
        self.chat: Route | None = None
        self.confirms: list[Route] = []     # 결제 승인 요청. 풀어 줄 때까지 답하지 않는다
        super().__init__(page, base)

    def deploy(self, *, page: bool = True) -> None:
        self.server_build = NEW
        if page:
            self.page_build = NEW

    def respond(self, route: Route):
        req = route.request
        url = urlsplit(req.url)
        if f"{url.scheme}://{url.netloc}" == self.base and req.resource_type == "document":
            self.loads += 1
            got = route.fetch()
            body = got.text().replace("<head>", f'<head><meta name="build" content="{self.page_build}">', 1)
            if self.cached_once:
                self.page_build = self.server_build
            return route.fulfill(response=got, body=body)
        if url.path == "/api/credits/confirm":
            self.confirms.append(route)
            return None
        if url.path == "/api/chat" and self.hold_chat and self.chat is None:
            self.chat = route
            return None
        return super().respond(Tagged(route, self.server_build))

    def finish_chat(self) -> None:
        self.chat.fulfill(content_type="text/event-stream", body='data: {"type":"thread","thread_id":1}\n\n',
                          headers={"x-web-build": self.server_build})


def build(page: Page) -> str:
    return page.evaluate('document.querySelector(\'meta[name="build"]\').content')


def becomes(page: Page, want: str) -> None:
    page.wait_for_function(f'document.querySelector(\'meta[name="build"]\')?.content === "{want}"', timeout=WAIT_MS)


def stays(page: Page, want: str) -> None:
    page.wait_for_timeout(WAIT_MS)
    assert build(page) == want, build(page)


def hide(page: Page) -> None:
    page.evaluate("""Object.defineProperty(document, 'visibilityState', { configurable: true, get: () => 'hidden' })
                     document.dispatchEvent(new Event('visibilitychange'))""")


def untouched_screen_reloads(page: Page, base: str) -> None:
    """열어 두기만 한 화면은 새 화면이 나오면 곧 바뀐다."""
    api = DeployAPI(page, base)
    assert build(page) == OLD and api.loads == 1
    api.deploy()
    becomes(page, NEW)
    expect(page.get_by_role("button", name="사진이나 파일 보내기")).to_be_visible()
    stays(page, NEW)
    assert api.loads == 2, api.loads


def stale_page_at_startup_reloads(page: Page, base: str) -> None:
    """브라우저가 받아 둔 예전 화면을 내줬다면, 뜨자마자 새것으로 바꾼다."""
    api = DeployAPI(page, base, server_build=NEW, cached_once=True)
    becomes(page, NEW)
    assert api.loads == 2, api.loads


def typed_text_is_kept(page: Page, base: str) -> None:
    """쓰다 만 글이 있으면 바꾸지 않는다. 보내고 화면을 떠나면 바꾼다."""
    api = DeployAPI(page, base)
    page.locator("textarea").fill("쓰다 만 글")
    api.deploy()
    stays(page, OLD)
    expect(page.locator("textarea")).to_have_value("쓰다 만 글")
    with page.expect_response("**/api/chat"):
        page.locator("textarea").press("Enter")
    stays(page, OLD)      # 방금 화면을 만졌다. 보고 있는 화면을 갑자기 바꾸지 않는다
    hide(page)
    becomes(page, NEW)
    assert api.loads == 2, api.loads


def active_screen_waits(page: Page, base: str) -> None:
    """선생님이 쓰고 있는 화면은 바꾸지 않는다. 화면을 떠나면 바꾼다."""
    api = DeployAPI(page, base)
    page.mouse.click(640, 300)
    api.deploy()
    stays(page, OLD)
    hide(page)
    becomes(page, NEW)


def quiet_screen_reloads(page: Page, base: str) -> None:
    """쓰던 화면도 30초 동안 만지지 않으면 바꾼다."""
    api = DeployAPI(page, base)
    page.mouse.click(640, 300)
    api.deploy()
    page.wait_for_timeout(20_000)
    assert build(page) == OLD
    page.wait_for_function(f'document.querySelector(\'meta[name="build"]\')?.content === "{NEW}"', timeout=25_000)
    assert api.loads == 2, api.loads


def reply_in_progress_waits(page: Page, base: str) -> None:
    """답을 받는 중에는 화면을 떠나 있어도 바꾸지 않는다. 답이 끝나면 바꾼다."""
    api = DeployAPI(page, base, hold_chat=True)
    page.locator("textarea").fill("안녕하세요")
    with page.expect_request("**/api/chat"):
        page.locator("textarea").press("Enter")
    api.deploy()
    hide(page)
    stays(page, OLD)
    api.finish_chat()
    becomes(page, NEW)
    assert api.loads == 2, api.loads


def staged_file_is_kept(page: Page, base: str) -> None:
    """붙여 두고 아직 보내지 않은 파일이 있으면 바꾸지 않는다."""
    api = DeployAPI(page, base)
    page.locator("input[data-attach=files]").set_input_files({"name": "ready.txt", "mimeType": "text/plain", "buffer": b"An example passage."})
    expect(page.locator(".attach-chip").filter(has_text="ready.txt")).to_have_attribute("data-state", "ready")
    api.deploy()
    hide(page)
    stays(page, OLD)
    expect(page.locator(".attach-chip").filter(has_text="ready.txt")).to_be_visible()


def payment_return_is_not_interrupted(page: Page, base: str) -> None:
    """토스에서 결제를 마치고 돌아온 화면이 예전 것이어도, 승인을 다 받고 결과 알림이 내려간 뒤에 바꾼다."""
    api = DeployAPI(page, base)
    page.goto("about:blank")    # 결제하러 토스로 나갔다
    api.server_build = NEW      # 나가 있는 동안 배포됐다. 돌아온 화면은 브라우저가 받아 둔 예전 것이다
    page.goto(base + "/?pay=ok&paymentKey=pk_1&orderId=order_1&amount=9900")
    page.wait_for_timeout(WAIT_MS)
    assert build(page) == OLD and api.loads == 2 and len(api.confirms) == 1, (build(page), api.loads, len(api.confirms))
    assert urlsplit(page.url).query == ""      # 결제 값은 읽자마자 주소에서 지운다
    api.page_build = NEW
    api.confirms[0].fulfill(json={"status": "uncertain", "message": "결제를 확인하는 중이에요."}, headers={"x-web-build": NEW})
    expect(page.get_by_text("결제를 확인하는 중이에요.")).to_be_visible()      # 알림을 읽을 틈이 있다
    page.wait_for_function(f'document.querySelector(\'meta[name="build"]\')?.content === "{NEW}"', timeout=20_000)
    page.wait_for_timeout(3000)
    assert api.loads == 3 and len(api.confirms) == 1, (api.loads, len(api.confirms))      # 승인은 한 번만 물었다


def payment_retry_is_not_interrupted(page: Page, base: str) -> None:
    """승인을 묻다가 서버가 잠깐 못 받아 다시 묻는 틈에도 바꾸지 않는다(결제 값은 이미 주소에서 지웠다)."""
    api = DeployAPI(page, base)
    page.goto("about:blank")
    api.server_build = NEW
    page.goto(base + "/?pay=ok&paymentKey=pk_1&orderId=order_1&amount=9900")
    page.wait_for_timeout(2000)
    assert len(api.confirms) == 1, len(api.confirms)
    api.confirms[0].fulfill(status=503, body="잠시 뒤에", headers={"x-web-build": NEW})
    page.wait_for_timeout(WAIT_MS)
    assert build(page) == OLD and api.loads == 2 and len(api.confirms) == 2, (build(page), api.loads, len(api.confirms))
    api.page_build = NEW
    api.confirms[1].fulfill(json={"status": "done", "granted": True, "credits": 100, "amount": 9900}, headers={"x-web-build": NEW})
    becomes(page, NEW)
    assert api.loads == 3 and len(api.confirms) == 2, (api.loads, len(api.confirms))


def file_chooser_waits(page: Page, base: str) -> None:
    """카메라나 파일 고르는 창이 떠 있는 동안에는 화면이 가려져도 바꾸지 않는다. 고르지 않고 닫으면 바꾼다."""
    api = DeployAPI(page, base)
    page.get_by_role("button", name="사진이나 파일 보내기").click()
    with page.expect_file_chooser():
        page.get_by_role("menuitem", name="사진·파일 고르기").click()
    api.deploy()
    hide(page)
    stays(page, OLD)
    page.locator("input[data-attach=files]").dispatch_event("cancel")
    becomes(page, NEW)
    assert api.loads == 2, api.loads


def rollback_is_ignored(page: Page, base: str) -> None:
    """새 화면을 기다리는 사이에 배포를 되돌렸으면 바꾸지 않는다."""
    api = DeployAPI(page, base)
    page.mouse.click(640, 300)
    api.deploy()
    page.wait_for_timeout(4000)      # 새 화면이 있다는 것을 알았지만, 쓰고 있어서 기다리는 중이다
    api.server_build = api.page_build = OLD
    page.wait_for_timeout(4000)
    hide(page)
    stays(page, OLD)
    assert api.loads == 1, api.loads


def reloads_only_once_when_it_does_not_help(page: Page, base: str) -> None:
    """새로 고쳐도 예전 화면이 오면(중간의 캐시 등) 되풀이하지 않는다."""
    api = DeployAPI(page, base)
    api.deploy(page=False)
    page.wait_for_timeout(WAIT_MS * 2)
    assert api.loads == 2 and build(page) == OLD, (api.loads, build(page))
    expect(page.get_by_role("button", name="사진이나 파일 보내기")).to_be_visible()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=26349)
    args = parser.parse_args()
    cases = (untouched_screen_reloads, stale_page_at_startup_reloads, typed_text_is_kept, active_screen_waits, quiet_screen_reloads,
             reply_in_progress_waits, staged_file_is_kept, file_chooser_waits, payment_return_is_not_interrupted, payment_retry_is_not_interrupted,
             rollback_is_ignored, reloads_only_once_when_it_does_not_help)
    passed = 0
    with vite(args.port) as base, sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        try:
            for run in cases:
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
