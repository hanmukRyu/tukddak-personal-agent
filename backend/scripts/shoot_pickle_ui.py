"""새 화면(대화 · 둘러보기 · 맡긴 일 · 나)을 휴대폰 크기(폭 390px)로 찍어 docs/demo/pickle-ui/ 에 남긴다.

실제 모델로 대화를 돌린다. 백엔드와 프론트 dev 서버가 떠 있어야 한다(포트는 API_PORT, WEB_PORT).
    API_PORT=8788 WEB_PORT=5174 .venv/bin/python scripts/shoot_pickle_ui.py
앱 DB 를 초기화하므로 외부 데모가 쓰는 포트(8787)에서는 돌리지 않는 편이 좋다.
"""

from __future__ import annotations

import sys
import time
from pathlib import Path

import httpx
from playwright.sync_api import Page, sync_playwright

sys.path.insert(0, str(Path(__file__).resolve().parent))

from ui import API, MOBILE, WEB, inbox, me, new_story, say, tab  # noqa: E402

OUT = Path(__file__).resolve().parents[2] / "docs" / "demo" / "pickle-ui"


def api(method: str, path: str, **kw):
    r = httpx.request(method, API + path, timeout=120, **kw)
    r.raise_for_status()
    return r.json()


def shot(page: Page, name: str) -> None:
    page.wait_for_timeout(400)
    page.screenshot(path=str(OUT / f"{name}.png"))
    print("찍음:", name, flush=True)


def transcript() -> None:
    for t in reversed(api("GET", "/api/threads")):
        print(f"\n## {t['title']}")
        for m in api("GET", f"/api/threads/{t['id']}/messages"):
            who = {"user": "나", "assistant": "비서", "event": "(앱)"}[m["role"]]
            print(f"{who}: {m['content'][:300]}")


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    for f in OUT.glob("*.png"):
        f.unlink()
    api("POST", "/api/demo/reset", json={"events": [
        {"summary": "주간 회의", "day": 1, "time": "08:30"},
        {"summary": "지수·민호와 저녁", "day": 2, "time": "19:00", "minutes": 120, "location": "우리 집"},
        {"summary": "민지 결혼식", "day": 4, "time": "12:30", "minutes": 120, "location": "더채플앳청담"}]})
    for content, kind, extra in [
        ("지수는 채식주의자다", "person", {"person": "지수"}), ("민호는 갑각류 알레르기가 있다", "person", {"person": "민호"}),
        ("아침 9시 전 회의를 싫어한다", "preference", {}), ("올해 안에 10km 마라톤 완주가 목표다", "goal", {}),
    ]:
        api("POST", "/api/memories", json={"content": content, "kind": kind, **extra})

    with sync_playwright() as p:
        b = p.chromium.launch(headless=True)
        page = b.new_context(**MOBILE).new_page()
        page.goto(WEB)
        page.wait_for_timeout(1500)
        shot(page, "01-chat-welcome")

        # 대화: 일정 넣기(바로 한 일 카드), 초대(확인 카드 → 승인)
        say(page, "내일 오후 3시에 치과 잡아줘")
        shot(page, "02-chat-done-card")
        say(page, "이번 주 토요일 저녁 7시에 민지랑 저녁 먹기로 했어. minji@example.com 으로 초대 보내 줘. 두 시간으로")
        shot(page, "03-chat-approval-card")
        page.locator(".msgs .approval").last.get_by_role("button", name="승인").click()
        page.wait_for_timeout(4000)
        shot(page, "04-chat-approved")

        # 대화: 시간이 걸리는 조사(진행 카드 → 결과)
        new_story(page)
        say(page, "다음 달 제주 2박 3일 숙소 후보 조사해 줘. 조용한 곳, 1박 20만 원 이하. 시간 걸려도 괜찮아")
        end = time.time() + 120
        while time.time() < end and api("GET", "/api/tasks")[0]["progress"] < 35:
            time.sleep(2)
        shot(page, "05-chat-task-running")
        tab(page, "맡긴 일")
        shot(page, "06-inbox-running")
        end = time.time() + 300
        while time.time() < end and api("GET", "/api/tasks")[0]["status"] in ("queued", "running"):
            time.sleep(3)
        tab(page, "대화")
        page.wait_for_timeout(4500)
        shot(page, "07-chat-task-done")

        # 둘러보기: 먼저 건네는 제안 → 받기
        api("POST", "/api/cards/generate")
        end = time.time() + 120
        while time.time() < end and not api("GET", "/api/cards"):
            time.sleep(3)
        time.sleep(10)   # 미리 찾아본 내용이 붙기를 기다린다
        tab(page, "둘러보기")
        shot(page, "08-explore")
        cards = page.locator(".explore .suggest").first.locator(".suggest-main")
        if cards.count():
            cards.first.click()
            shot(page, "09-explore-open")
            page.get_by_role("button", name="좋아요, 해 주세요").click()
            page.wait_for_function("() => document.querySelector('.composer')?.dataset.busy === '1'", timeout=8000)
            page.wait_for_function("() => document.querySelector('.composer')?.dataset.busy === '0'", timeout=180_000)
            page.wait_for_timeout(1500)
            shot(page, "10-chat-after-accept")

        inbox(page, "일정")
        shot(page, "11-inbox-calendar")
        tab(page, "나")
        shot(page, "12-me")
        me(page, "연결")
        shot(page, "13-connections")
        page.locator(".service", has_text="데모 캘린더").click()
        shot(page, "14-connections-note")
        me(page, "기억")
        shot(page, "15-memory")

        # 캐릭터 색을 바꾸면 말풍선과 배경이 따라 바뀐다
        tab(page, "나")
        page.locator(".profile").click()
        page.wait_for_timeout(500)
        page.get_by_role("button", name="분홍", exact=True).click()
        page.wait_for_timeout(900)
        shot(page, "16-persona-pink")
        tab(page, "대화")
        page.wait_for_timeout(600)
        shot(page, "17-chat-pink")
        api("PUT", "/api/settings", json={"persona_color": "green"})
        b.close()
    transcript()
    print("\n저장:", OUT)


if __name__ == "__main__":
    sys.exit(main())
