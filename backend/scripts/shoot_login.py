"""로그인 화면을 휴대폰 크기로 찍는다(로그인 필수 모드로 뜬 서버가 있어야 한다).

    BASE=http://localhost:8795 .venv/bin/python scripts/shoot_login.py
결과: docs/demo/login/1-logged-out.png, 2-email-form.png, 3-wrong-password.png 와 소셜 버튼이 보내는 주소.
"""

from __future__ import annotations

import os
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from playwright.sync_api import sync_playwright

OUT = Path(__file__).resolve().parents[2] / "docs" / "demo" / "login"
BASE = os.getenv("BASE", "http://localhost:8795")


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as p:
        b = p.chromium.launch()
        ctx = b.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2, locale="ko-KR")
        page = ctx.new_page()
        calls: list[str] = []
        page.on("request", lambda r: calls.append(f"{r.method} {urlparse(r.url).path}") if "/api/" in r.url else None)
        page.goto(BASE, wait_until="networkidle")
        page.get_by_text("뚝딱 계정으로 로그인").wait_for()      # 인사를 다 쓰면 카드가 나온다
        page.wait_for_timeout(600)      # 카드가 올라오는 움직임이 끝날 때까지
        page.screenshot(path=str(OUT / "1-logged-out.png"))
        print("로그인 전 화면이 부른 API:", sorted(set(calls)))
        print("입력창:", "잠김" if page.locator(".login-composer").count() and not page.locator("textarea").count() else "열림")

        # 소셜 버튼이 어디로 보내는지(실제로 넘어가지는 않고 주소만 본다)
        for label in ("카카오로 계속하기", "네이버로 계속하기", "Google로 계속하기"):
            with page.expect_request(lambda r: "/auth/v1/authorize" in r.url) as info:
                page.route("**/auth/v1/authorize**", lambda route: route.abort())
                page.get_by_role("button", name=label).click()
            q = parse_qs(urlparse(info.value.url).query)
            print(f"{label}: provider={q.get('provider')} redirect_to={q.get('redirect_to')} pkce={'code_challenge' in q}")
            page.goto(BASE, wait_until="networkidle")
            page.get_by_text("뚝딱 계정으로 로그인").wait_for()
        page.unroute("**/auth/v1/authorize**")

        page.get_by_role("button", name="이메일로 로그인").click()
        page.screenshot(path=str(OUT / "2-email-form.png"))
        page.fill("#login-email", "no-such-teacher@example.com")
        page.fill("#login-password", "wrong-password-0000")
        page.get_by_role("button", name="로그인", exact=True).click()
        page.locator(".login-error").wait_for(timeout=15000)
        print("틀린 비밀번호:", page.locator(".login-error").inner_text())
        page.screenshot(path=str(OUT / "3-wrong-password.png"))
        print("쿠키:", [c["name"] for c in ctx.cookies()])
        b.close()


if __name__ == "__main__":
    main()
