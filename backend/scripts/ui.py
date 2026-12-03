"""화면을 조작하는 스크립트들이 같이 쓰는 도우미. 화면은 휴대폰 크기를 기준으로 한다.

포트는 환경변수로 바꾼다(외부 데모가 8787 을 쓰는 동안 따로 돌릴 때):
    API_PORT=8788 WEB_PORT=5174 .venv/bin/python scripts/run_scenarios.py
8787 이 아닌 포트에서는 앱 DB 도 agent_dev_<포트> 로 따로 쓴다.
"""

from __future__ import annotations

import os

from playwright.sync_api import Page

API_PORT = int(os.getenv("API_PORT", "8787"))
WEB_PORT = int(os.getenv("WEB_PORT", "5173"))
API = f"http://localhost:{API_PORT}"
WEB = f"http://localhost:{WEB_PORT}"
PG = "agent@localhost:55432"
PHONE = {"width": 390, "height": 844}
MOBILE = dict(viewport=PHONE, device_scale_factor=2, locale="ko-KR", is_mobile=True, has_touch=True)


def use_port_database() -> None:
    """8787 이 아닌 포트에서는 그 포트 전용 DB 를 쓰게 환경변수를 맞춘다. app 을 import 하기 전에 부른다."""
    if API_PORT == 8787:
        return
    name = f"agent_dev_{API_PORT}"
    from sqlalchemy import create_engine, text

    with create_engine(f"postgresql+psycopg://{PG}/agent", isolation_level="AUTOCOMMIT").connect() as c:
        if not c.execute(text("select 1 from pg_database where datname=:n"), {"n": name}).first():
            c.execute(text(f'create database "{name}"'))
    os.environ["DATABASE_URL"] = f"postgresql+psycopg://{PG}/{name}"
    os.environ["DBOS_SYSTEM_DATABASE_URL"] = f"postgresql://{PG}/{name}_dbos"
    os.environ["PUBLIC_BASE_URL"] = API
    os.environ["DEMO_ACCESS_CODE"] = ""


def say(page: Page, text: str, timeout: int = 180_000, settle: int = 1200) -> None:
    """대화 탭에서 한마디 보내고 답이 끝날 때까지 기다린다."""
    box = page.locator(".composer textarea")
    box.fill(text)
    box.press("Enter")
    page.wait_for_function("() => document.querySelector('.composer')?.dataset.busy === '1'", timeout=8000)
    page.wait_for_function("() => document.querySelector('.composer')?.dataset.busy === '0'", timeout=timeout)
    page.wait_for_timeout(settle)


def tab(page: Page, label: str) -> None:
    """아래 탭(대화 · 둘러보기 · 맡긴 일 · 나)으로 간다. 하위 화면에 있으면 먼저 뒤로 나온다."""
    back = page.locator(".sub-head .round-btn").first
    if back.count() and back.is_visible():
        back.click()
        page.wait_for_timeout(250)
    page.locator(f".tabbar button[aria-label='{label}']").click()
    page.wait_for_timeout(500)


def new_story(page: Page) -> None:
    """다음 말을 새 이야기로 시작하게 한다. 채팅은 하나라서 '새 대화' 버튼은 없다. 어느 이야기에 이어지는지는 서버가 가리는데,
    장면을 정해 둔 대로 찍고 검사하려고 이번 한 번만 새 이야기로 정해 둔다(/api/demo/new-story). 대화 탭도 다시 연다."""
    page.request.post(f"{API}/api/demo/new-story")
    tab(page, "나")
    tab(page, "대화")
    page.wait_for_timeout(300)


def inbox(page: Page, chip: str = "진행") -> None:
    """맡긴 일 탭의 진행 · 일정 · 메모."""
    tab(page, "맡긴 일")
    page.locator(".inbox .chips button", has_text=chip).first.click()
    page.wait_for_timeout(600)


def me(page: Page, row: str) -> None:
    """나 탭의 하위 화면(기억 · 연결 · 루틴과 알림 · 활동 기록 · 데모 도구)."""
    tab(page, "나")
    page.locator(".menu button", has_text=row).first.click()
    page.wait_for_timeout(600)


def show_story(page: Page, text: str) -> None:
    """채팅에서 그 글이 들어 있는 메시지가 보이게 올린다(예전의 '대화 목록에서 고르기' 자리)."""
    tab(page, "대화")
    page.locator(".msg-wrap", has_text=text).last.scroll_into_view_if_needed()
    page.wait_for_timeout(800)
