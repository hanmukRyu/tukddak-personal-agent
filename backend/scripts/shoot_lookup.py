"""찾아보기(검색 에이전트)가 화면에서 어떻게 보이는지 휴대폰 크기로 찍는다: 찾는 동안의 단계, 끝난 답, 펼친 과정.

    API_PORT=8788 WEB_PORT=5174 .venv/bin/python scripts/shoot_lookup.py                   # 로컬 dev 서버
    BASE=https://<외부 주소> SESSION_SECRET_FILE=/tmp/pa-session-secret.txt .venv/bin/python scripts/shoot_lookup.py  # 외부 데모(로그인으로 연 서버)
    BASE=https://<외부 주소> CODE_FILE=/tmp/pa-share-code.txt .venv/bin/python scripts/shoot_lookup.py  # 외부 데모(예전 방식: 접속 암호)
결과: docs/demo/lookup/<이름>-1-searching.png, -2-answer.png, -3-steps.png 와 걸린 시간.
"""

from __future__ import annotations

import os
import sys
import time
from pathlib import Path

from playwright.sync_api import sync_playwright

sys.path.insert(0, str(Path(__file__).resolve().parent))

from ui import MOBILE, WEB  # noqa: E402

OUT = Path(__file__).resolve().parents[2] / "docs" / "demo" / "lookup"
BASE = os.getenv("BASE", WEB)
QUESTIONS = [("bell-coat", "얼바닉 30에 벨코트 스몰사이즈 재고있는지 확인해봐"), ("100-days", "100일의 거짓말 보고싶다")]


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    prefix = os.getenv("PREFIX", "")
    extra: dict = {}
    if os.getenv("CODE_FILE"):       # 예전 방식(접속 암호)으로 연 서버
        extra["http_credentials"] = {"username": "demo", "password": Path(os.environ["CODE_FILE"]).read_text().strip()}
    if os.getenv("CODE_FILE") or os.getenv("SESSION_SECRET_FILE"):
        extra["extra_http_headers"] = {"ngrok-skip-browser-warning": "1"}
    with sync_playwright() as p:
        b = p.chromium.launch(headless=True)
        ctx = b.new_context(**MOBILE, **extra)
        if os.getenv("SESSION_SECRET_FILE"):   # 로그인으로 연 서버: 서버의 서명 키로 점검용 세션을 만들어 들어간다(키를 가진 운영자만 가능)
            sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
            from app import auth

            auth.cfg.secret = Path(os.environ["SESSION_SECRET_FILE"]).read_text().strip()
            ctx.add_cookies([{"name": auth.COOKIE, "value": auth.make_cookie(auth.User(id="operator-check", email="operator-check@local")), "url": BASE}])
        page = ctx.new_page()
        page.goto(BASE, wait_until="domcontentloaded")
        page.wait_for_selector(".composer textarea", timeout=20000)
        for name, q in QUESTIONS:
            page.request.post(f"{BASE}/api/demo/new-story")      # 다음 말을 새 이야기로 시작한다
            page.wait_for_timeout(400)
            box = page.locator(".composer textarea")
            box.fill(q)
            t0 = time.time()
            box.press("Enter")
            page.wait_for_selector(".msg.assistant .bubble:not(.typing)", timeout=20000)
            first = time.time() - t0
            try:   # 찾는 단계가 두 줄 이상 보일 때 한 장
                page.wait_for_function("() => document.querySelectorAll('.tool-lines.steps.running div').length >= 2", timeout=30000)
                page.screenshot(path=str(OUT / f"{prefix}{name}-1-searching.png"))
            except Exception:  # noqa: BLE001
                print("  (찾는 단계를 화면에서 잡지 못했어요)")
            page.wait_for_function("() => document.querySelector('.composer')?.dataset.busy === '0'", timeout=120000)
            total = time.time() - t0
            page.wait_for_timeout(6000)   # 링크 미리보기 카드가 붙기를 기다린다
            page.screenshot(path=str(OUT / f"{prefix}{name}-2-answer.png"))
            toggle = page.locator(".steps-toggle").last
            if toggle.count():
                toggle.click()
                page.wait_for_timeout(400)
                page.screenshot(path=str(OUT / f"{prefix}{name}-3-steps.png"))
            answer = " ¶ ".join(page.locator(".msg.assistant").last.locator(".bubble").all_inner_texts())
            cards = page.locator(".msg.assistant").last.locator(".link-card").count()
            print(f"{q}\n  첫 말풍선 {first:.1f}초 · 답 끝 {total:.1f}초 · 미리보기 카드 {cards}개\n  {answer[:400]}", flush=True)
        b.close()


if __name__ == "__main__":
    main()
