"""개발 StrictMode의 첨부 수명주기를 로컬 Chromium과 모의 API로 검증한다.

frontend에서 npm install, Python 환경에서 playwright와 Chromium 설치 후 실행:
    python backend/scripts/attachment_regression_check.py [--port 26319]
"""

from __future__ import annotations

import argparse
from collections import Counter
from contextlib import contextmanager
import json
from pathlib import Path
import subprocess
import tempfile
import time
from urllib.error import URLError
from urllib.parse import parse_qs, urlsplit
from urllib.request import urlopen

from playwright.sync_api import Page, Route, expect, sync_playwright


FRONTEND = Path(__file__).resolve().parents[2] / "frontend"
RETRY_TEXT = "자료를 지우지 못했어요. 다시 시도해 주세요."


@contextmanager
def vite(port: int):
    base = f"http://127.0.0.1:{port}"
    with tempfile.TemporaryFile(mode="w+t") as log:
        proc = subprocess.Popen(
            [str(FRONTEND / "node_modules" / ".bin" / "vite"),
             "--host", "127.0.0.1", "--port", str(port), "--strictPort"],
            cwd=FRONTEND, stdout=log, stderr=subprocess.STDOUT,
        )
        try:
            # 다른 서버의 응답을 준비 완료로 오인하지 않도록 우리 프로세스의 준비 로그도 확인한다.
            for _ in range(150):
                if proc.poll() is not None:
                    break
                log.seek(0)
                if f"{base}/" in log.read():
                    try:
                        with urlopen(base + "/@vite/client", timeout=0.5) as response:
                            if response.status == 200:
                                break
                    except (URLError, TimeoutError):
                        pass
                time.sleep(0.1)
            else:
                raise RuntimeError(f"Vite 시작 시간 초과: {base}")
            if proc.poll() is not None:
                log.seek(0)
                raise RuntimeError(log.read())
            yield base
        finally:
            if proc.poll() is None:
                proc.terminate()
                try:
                    proc.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait()


class MockAPI:
    def __init__(self, page: Page, base: str):
        self.base = base
        self.files: dict[int, dict] = {}
        self.held: dict[str, tuple[Route, int]] = {}
        self.deletes: Counter[int] = Counter()
        self.polls: Counter[int] = Counter()
        self.reject_delete: set[int] = set()
        self.sent: list[int] = []
        self.messages: list[dict] = []
        page.route("**/*", self.respond)
        page.goto(base)
        expect(page.get_by_role("button", name="사진이나 파일 보내기")).to_be_visible()

    def respond(self, route: Route):
        req = route.request
        url = urlsplit(req.url)
        if f"{url.scheme}://{url.netloc}" != self.base:
            return route.abort()
        p = url.path
        if not p.startswith(("/api/", "/demo/")):
            return route.continue_()
        if p.startswith("/demo/"):
            return route.fulfill(status=404, body="")
        if p == "/api/auth/config":
            return route.fulfill(json={"required": False, "user": None})
        if p == "/api/settings":
            return route.fulfill(json={"persona_name": "회귀 테스트"})
        if p in {"/api/status", "/api/calendar"}:
            return route.fulfill(json={})
        if p == "/api/attachments" and req.method == "POST":
            name = parse_qs(url.query)["name"][0]
            if name == "invalid.txt":
                return route.fulfill(status=422, json={"detail": "지원하지 않는 자료예요."})
            aid = len(self.files) + 1
            self.files[aid] = {"id": aid, "name": name, "kind": "text", "status": "ready", "summary": "영어 지문 1개"}
            if name.startswith("delayed"):
                self.held[name] = (route, aid)
                return
            return route.fulfill(json=self.files[aid])
        if p.startswith("/api/attachments/"):
            aid = int(p.rsplit("/", 1)[1])
            data = self.files[aid]
            if req.method == "DELETE":
                self.deletes[aid] += 1
                if aid in self.reject_delete:
                    self.reject_delete.remove(aid)
                    return route.fulfill(status=503, json={"detail": "temporary failure"})
                data["status"] = "deleted"
                return route.fulfill(json={"ok": True})
            self.polls[aid] += 1
            return route.fulfill(json=data)
        if p == "/api/chat":
            chat = json.loads(req.post_data)
            self.sent = chat["attachments"]
            files = [self.files[aid] for aid in self.sent]
            self.messages.append({"id": len(self.messages) + 1, "role": "user", "content": chat["text"],
                                  "meta": {"attachments": files} if files else {}})
            if files:
                card = {"kind": "choices", "title": f'{files[0]["name"]} 선택',
                        "options": [{"key": "solve", "label": "문제 풀기", "prompt": "이 자료로 문제 풀어 줘"}]}
                self.messages.append({"id": len(self.messages) + 1, "role": "assistant", "content": "",
                                      "meta": {"tools": [{"type": "tool", "card": card}]}})
            return route.fulfill(content_type="text/event-stream", body='data: {"type":"thread","thread_id":1}\n\n')
        if p == "/api/chat/messages":      # 채팅은 하나다. 화면은 이 주소 하나로 읽는다
            return route.fulfill(json={"messages": self.messages, "more": False, "state": {"tainted": False},
                                       "refs": {"approvals": [], "tasks": [], "handoffs": []}})
        return route.fulfill(json=[])

    def release(self, name: str) -> int:
        route, aid = self.held.pop(name)
        route.fulfill(json=self.files[aid])
        return aid


def attach(page: Page, name: str):
    with page.expect_request(lambda r: r.method == "POST" and "/api/attachments?" in r.url):
        page.locator("input[data-attach=files]").set_input_files(
            {"name": name, "mimeType": "text/plain", "buffer": b"An example passage."},
        )
    return page.locator(".attach-chip").filter(has_text=name)


def delete_response(page: Page, aid: int):
    return page.expect_response(lambda r: r.request.method == "DELETE" and r.url.endswith(f"/api/attachments/{aid}"))


def strict_mode(page: Page, api: MockAPI):
    expect(attach(page, "ready.txt")).to_have_attribute("data-state", "ready")
    assert api.polls[1] == 1
    expect(attach(page, "invalid.txt")).to_contain_text("지원하지 않는 자료예요.")


def delayed_remove(page: Page, api: MockAPI):
    name = "delayed-remove.txt"
    chip = attach(page, name)
    chip.get_by_role("button", name=f"{name} 빼기").click()
    assert not api.deletes
    with delete_response(page, 1) as deletion:
        api.release(name)
    assert deletion.value.ok
    expect(chip).to_have_count(0)
    assert api.deletes == Counter({1: 1}) and not api.polls


def retry_remove(page: Page, api: MockAPI):
    chip = attach(page, "retry.txt")
    expect(chip).to_have_attribute("data-state", "ready")
    api.reject_delete.add(1)
    with delete_response(page, 1) as failed:
        chip.get_by_role("button", name="retry.txt 빼기").click()
    assert failed.value.status == 503
    expect(chip).to_contain_text(RETRY_TEXT)
    expect(page.get_by_role("button", name="보내기", exact=True)).to_be_disabled()
    with delete_response(page, 1) as success:
        chip.get_by_role("button", name="retry.txt 삭제 다시 시도").click()
    assert success.value.ok
    expect(chip).to_have_count(0)
    assert api.deletes == Counter({1: 2})


def retry_late_remove(page: Page, api: MockAPI):
    name = "delayed-retry.txt"
    chip = attach(page, name)
    chip.get_by_role("button", name=f"{name} 빼기").click()
    api.reject_delete.add(1)
    with delete_response(page, 1) as failed:
        api.release(name)
    assert failed.value.status == 503
    expect(chip).to_contain_text(RETRY_TEXT)
    with delete_response(page, 1) as success:
        chip.get_by_role("button", name=f"{name} 삭제 다시 시도").click()
    assert success.value.ok
    expect(chip).to_have_count(0)
    assert api.deletes == Counter({1: 2}) and not api.polls


def clear_sent(page: Page, api: MockAPI):
    chip = attach(page, "sent.txt")
    expect(chip).to_have_attribute("data-state", "ready")
    with page.expect_response("**/api/chat") as sent:
        page.get_by_role("button", name="보내기", exact=True).click()
    assert sent.value.ok and api.sent == [1]
    expect(chip).to_have_count(0)
    # 읽은 상태로 남긴 미발송 파일의 삭제 요청이 끝났을 때까지, 보낸 ID에는 DELETE가 없어야 한다.
    expect(attach(page, "not-sent.txt")).to_have_attribute("data-state", "ready")
    with delete_response(page, 2) as deletion:
        page.get_by_role("button", name="둘러보기", exact=True).click()
    assert deletion.value.ok
    assert api.deletes == Counter({2: 1})


def unmount_pending(page: Page, api: MockAPI):
    name = "delayed-unmount.txt"
    chip = attach(page, name)
    page.get_by_role("button", name="둘러보기", exact=True).click()
    expect(chip).to_have_count(0)
    with delete_response(page, 1) as deletion:
        api.release(name)
    assert deletion.value.ok
    page.get_by_role("button", name="대화", exact=True).click()
    expect(page.locator(".attach-chip")).to_have_count(0)
    assert api.deletes == Counter({1: 1}) and not api.polls


def retry_sent_remove(page: Page, api: MockAPI):
    chip = attach(page, "sent-retry.txt")
    expect(chip).to_have_attribute("data-state", "ready")
    page.get_by_role("button", name="보내기", exact=True).click()
    page.get_by_role("button", name="sent-retry.txt 보기").click()
    dialog = page.get_by_role("dialog", name="sent-retry.txt")
    dialog.get_by_role("button", name="자료 지우기").click()
    api.reject_delete.add(1)
    with delete_response(page, 1) as failed:
        dialog.get_by_role("button", name="지우기", exact=True).click()
    assert failed.value.status == 503
    expect(dialog).to_contain_text(RETRY_TEXT)
    with delete_response(page, 1) as success:
        dialog.get_by_role("button", name="다시 지우기").click()
    assert success.value.ok
    expect(dialog).to_have_count(0)
    expect(page.get_by_text("지운 자료", exact=True)).to_be_visible()
    assert api.deletes == Counter({1: 2})


def stale_choices(page: Page, api: MockAPI):
    def send_file(name: str):
        expect(attach(page, name)).to_have_attribute("data-state", "ready")
        page.get_by_role("button", name="보내기", exact=True).click()
        return page.locator(".choices-card").filter(has_text=f"{name} 선택").get_by_role("button", name="문제 풀기")

    first = send_file("first.txt")
    expect(first).to_be_enabled()
    page.locator("textarea").fill("자료 없이 새 메시지")
    with page.expect_response("**/api/chat"):
        page.get_by_role("button", name="보내기", exact=True).click()
    expect(first).to_be_enabled()
    assert not api.sent
    second = send_file("second.txt")
    expect(second).to_be_enabled()
    expect(first).to_be_disabled()
    assert api.sent == [2]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=26319)
    args = parser.parse_args()
    cases = (strict_mode, delayed_remove, retry_remove, retry_late_remove,
             clear_sent, unmount_pending, retry_sent_remove, stale_choices)
    errors = 0
    with vite(args.port) as base, sync_playwright() as p:
        browser = p.chromium.launch()
        try:
            for run in cases:
                ctx = browser.new_context(viewport={"width": 390, "height": 844})
                try:
                    page = ctx.new_page()
                    page.set_default_timeout(4000)
                    api = MockAPI(page, base)
                    run(page, api)
                    print(f"PASS {run.__name__}", flush=True)
                except Exception as e:
                    errors += 1
                    print(f"FAIL {run.__name__}: {e}", flush=True)
                finally:
                    ctx.close()
        finally:
            browser.close()
    print(f"{len(cases) - errors}/{len(cases)} passed", flush=True)
    raise SystemExit(bool(errors))


if __name__ == "__main__":
    main()
