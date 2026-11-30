"""대표 시나리오를 실제 화면에서 돌려 녹화와 스크린샷을 남긴다.

사용법 (backend 폴더에서, 프론트 dev 서버가 :5173, 백엔드가 :8787 에 떠 있어야 함):
    .venv/bin/python scripts/record_showcase.py
결과: ../docs/demo/showcase/*.png, showcase.webm
"""

from __future__ import annotations

import shutil
import sys
import time
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import httpx
from playwright.sync_api import Page, sync_playwright

OUT = Path(__file__).resolve().parents[2] / "docs" / "demo" / "showcase"
API, WEB = "http://localhost:8787", "http://localhost:5173"
TODAY = datetime.now(ZoneInfo("Asia/Seoul"))
WD = "월화수목금토일"


def day(n: int) -> str:
    d = TODAY + timedelta(days=n)
    return f"{d.month}월 {d.day}일 {WD[d.weekday()]}요일"


def api(method: str, path: str, **kw):
    r = httpx.request(method, API + path, timeout=120, **kw)
    r.raise_for_status()
    return r.json()


def say(page: Page, text: str, timeout: int = 180_000) -> None:
    box = page.locator(".composer textarea")
    box.fill(text)
    page.wait_for_timeout(500)
    box.press("Enter")
    page.wait_for_function("() => document.querySelector('.composer button.primary')?.textContent === '…'", timeout=8000)
    page.wait_for_function("() => document.querySelector('.composer button.primary')?.textContent !== '…'", timeout=timeout)
    page.wait_for_timeout(2500)


def new_chat(page: Page) -> None:
    page.get_by_role("button", name="+ 새 대화").click()
    page.wait_for_timeout(600)


def tab(page: Page, label: str) -> None:
    page.locator("button.tab", has_text=label).first.click()
    page.wait_for_timeout(1200)


def shot(page: Page, name: str) -> None:
    page.screenshot(path=str(OUT / f"{name}.png"))


def end_chat(page: Page) -> None:
    tid = api("GET", "/api/threads")[0]["id"]
    api("POST", f"/api/threads/{tid}/end")
    page.wait_for_timeout(800)


def main() -> None:
    if OUT.exists():
        shutil.rmtree(OUT)
    OUT.mkdir(parents=True)
    sat = (5 - TODAY.weekday()) % 7 or 7
    api("POST", "/api/demo/reset", json={"events": [
        {"summary": "팀 주간 회의", "day": 1, "time": "09:00", "minutes": 60},
        {"summary": "분기 발표 리허설", "day": sat, "time": "14:00", "minutes": 90, "location": "본사 3층 회의실"}]})
    with sync_playwright() as p:
        b = p.chromium.launch(headless=True)
        ctx = b.new_context(viewport={"width": 1440, "height": 900}, locale="ko-KR",
                            record_video_dir=str(OUT / "video"), record_video_size={"width": 1440, "height": 900})
        page = ctx.new_page()
        page.goto(WEB)
        page.wait_for_timeout(1500)

        # 1. 처음 만난 날: 알아 가기 → 이틀 뒤 그 맥락으로 조언 (Dot)
        say(page, "안녕! 오늘 처음 써 보는데, 넌 뭘 할 수 있어?")
        say(page, "나는 스타트업에서 프로덕트 디자이너로 일하고 있어. 요즘 팀장이 새로 와서 좀 힘들어")
        say(page, "새 팀장이 사소한 것까지 다 확인하려고 해서 숨이 막혀. 시안 하나 올릴 때마다 세 번씩 고쳐 오라고 해")
        shot(page, "1a-first-meeting")
        end_chat(page)
        tab(page, "기억")
        shot(page, "1b-what-it-remembered")
        api("POST", "/api/demo/advance", params={"days": 2})
        new_chat(page)
        say(page, "오늘 오후에 팀장이랑 1:1이 있는데, 뭐라고 말하면 좋을까?")
        shot(page, "1c-advice-two-days-later")

        # 2. 친구들의 식이 제한을 기억해 모임 메뉴와 초대 (Muse)
        new_chat(page)
        say(page, "내 친구 얘기 좀 해 줄게. 지수는 채식주의자고, 민호는 갑각류 알레르기가 있어. 둘 다 대학 동기야")
        end_chat(page)
        api("POST", "/api/demo/advance", params={"days": 1})
        new_chat(page)
        say(page, f"{day(sat + 3)} 저녁 7시에 지수랑 민호를 집에 불러서 저녁 먹으려고 해. 메뉴 좀 추천해 줘")
        say(page, "좋아, 그걸로 하자. 둘한테 초대도 보내 줘. jisu@example.com, minho@example.com")
        shot(page, "2a-diet-aware-menu-and-approval")
        page.locator(".msgs .approval").last.get_by_role("button", name="승인").click()
        page.wait_for_timeout(3500)
        tab(page, "일정")
        shot(page, "2b-invite-approved")

        # 3. 여행 코스를 부탁하면 그날 일정 충돌부터 (Muse)
        api("POST", "/api/demo/reset-clock")
        new_chat(page)
        say(page, f"{day(sat)}에 당일치기로 강릉 다녀오려고 해. 코스 좀 짜 줘")
        shot(page, "3a-conflict-first")
        say(page, "아 맞다. 그럼 일요일로 미룰게. 일요일 기준으로 짜 줘")
        shot(page, "3b-course")

        # 4. 요리 계획을 기억했다가 며칠 뒤 먼저 안부 (Dot)
        new_chat(page)
        say(page, f"이번 {day(sat)}에 처음으로 감바스를 만들어 보려고 해. 실패 안 하는 팁 있어?")
        say(page, "오 좋다. 바게트도 사야겠네. 와인은 뭐가 어울려?")
        end_chat(page)
        api("POST", "/api/demo/advance", params={"days": sat + 2})
        new_chat(page)
        say(page, "좋은 아침!")
        shot(page, "4-followup-greeting")

        # 5. 방금 넣은 일정을 '그거'라고만 해도 옮긴다 (피클)
        new_chat(page)
        say(page, f"{day(sat + 4)} 오후 3시에 치과 예약 넣어 줘")
        say(page, "아, 그거 한 시간 뒤로 옮겨 줘")
        say(page, "장소는 강남 연세치과야. 같이 적어 줘")
        tab(page, "일정")
        shot(page, "5-reschedule-in-place")

        # 6. 먼저 건네는 제안 (Dot)
        new_chat(page)
        say(page, "다음 달에 교토로 4박 5일 여행 가. 건축 보는 걸 좋아해서 안도 다다오 건물 위주로 돌아보고 싶어")
        end_chat(page)
        api("POST", "/api/demo/advance", params={"days": 1})
        before = len(api("GET", "/api/cards"))
        api("POST", "/api/cards/generate")
        end = time.time() + 90
        while time.time() < end and len(api("GET", "/api/cards")) == before:
            time.sleep(2)
        tab(page, "제안")
        page.wait_for_timeout(2500)
        shot(page, "6-proactive-card-with-research")

        ctx.close()
        b.close()
    vids = list((OUT / "video").glob("*.webm"))
    if vids:
        vids[0].rename(OUT / "showcase.webm")
        shutil.rmtree(OUT / "video")
    api("POST", "/api/demo/reset-clock")
    print("저장:", OUT)


if __name__ == "__main__":
    sys.exit(main())
