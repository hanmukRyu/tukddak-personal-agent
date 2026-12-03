"""로그인 흐름을 처음부터 끝까지 확인한다. 뚝딱의 Supabase 대신 이 스크립트가 띄운 흉내 서버를 쓰므로 실제 계정이 필요 없다.

    .venv/bin/python scripts/login_flow_check.py        # 화면은 frontend/dist 를 쓴다(먼저 npm run build)
    PA_CHECK_PORT=8797 PA_CHECK_STUB_PORT=8798 .venv/bin/python scripts/login_flow_check.py   # 8795 를 다른 서버가 쓰고 있을 때
확인하는 것: 이메일 로그인 → 대화 화면, 브라우저가 뚝딱 쪽 세션을 끊지 않는 것, 로그아웃 → 다시 로그인 화면, 소셜 로그인으로 갔다 돌아오기(PKCE 코드),
쓰는 도중 세션이 사라지면 로그인 화면으로 돌아오기, 허용 목록 밖 계정 거절.
"""

from __future__ import annotations

import base64
import json
import os
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlencode, urlparse

import httpx
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
APP, STUB = int(os.getenv("PA_CHECK_PORT", "8795")), int(os.getenv("PA_CHECK_STUB_PORT", "8796"))   # 다른 서버가 쓰는 포트면 바꿔서 돌린다
PG = "agent@localhost:55432"
USERS = {"teacher@example.com": "u-teacher", "outsider@elsewhere.com": "u-outsider", "kakao-teacher@example.com": "u-kakao"}


def _token(email: str) -> str:
    part = lambda d: base64.urlsafe_b64encode(json.dumps(d).encode()).decode().rstrip("=")  # noqa: E731
    return f"{part({'alg': 'none'})}.{part({'sub': USERS[email], 'email': email, 'exp': int(time.time()) + 3600, 'aud': 'authenticated'})}.stub"


def _session(email: str) -> dict:
    user = {"id": USERS[email], "email": email, "aud": "authenticated", "role": "authenticated", "app_metadata": {}, "user_metadata": {},
            "created_at": "2026-01-01T00:00:00Z"}
    return {"access_token": _token(email), "token_type": "bearer", "expires_in": 3600, "expires_at": int(time.time()) + 3600,
            "refresh_token": "stub-refresh", "user": user}


LOGOUTS: list[str] = []     # 뚝딱(Supabase)에 온 로그아웃 요청


class Stub(BaseHTTPRequestHandler):
    """Supabase Auth 가운데 화면과 서버가 부르는 길만 흉내 낸다."""

    def log_message(self, *a):  # noqa: D401
        pass

    def _send(self, code: int, body: dict | None = None, headers: dict | None = None) -> None:
        self.send_response(code)
        self.send_header("access-control-allow-origin", "*")
        self.send_header("access-control-allow-headers", "*")
        self.send_header("access-control-allow-methods", "GET,POST,OPTIONS")
        for k, v in (headers or {}).items():
            self.send_header(k, v)
        data = json.dumps(body).encode() if body is not None else b""
        self.send_header("content-type", "application/json")
        self.send_header("content-length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_OPTIONS(self):  # noqa: N802
        self._send(204)

    def do_GET(self):  # noqa: N802
        u = urlparse(self.path)
        q = parse_qs(u.query)
        if u.path == "/auth/v1/authorize":      # 소셜 로그인 화면 대신 곧바로 코드와 함께 돌려보낸다
            back = q["redirect_to"][0]
            return self._send(302, None, {"location": f"{back}?{urlencode({'code': 'stub-code-' + q['provider'][0]})}"})
        if u.path == "/auth/v1/user":
            token = self.headers.get("authorization", "")[7:]
            try:      # 토큰에 적힌 사람으로 확인한다(발급한 시각까지 같아야 인정하면, 발급과 확인 사이에 초가 넘어갈 때 로그인이 거절돼 검사가 흔들렸다)
                claims = json.loads(base64.urlsafe_b64decode(token.split(".")[1] + "=="))
            except Exception:  # noqa: BLE001
                claims = {}
            email = claims.get("email")
            if token.endswith(".stub") and email in USERS and claims.get("sub") == USERS[email] and claims.get("exp", 0) > time.time():
                return self._send(200, _session(email)["user"])
            return self._send(401, {"msg": "invalid JWT"})
        self._send(404, {"msg": "not found"})

    def do_POST(self):  # noqa: N802
        u = urlparse(self.path)
        body = json.loads(self.rfile.read(int(self.headers.get("content-length", 0)) or 0) or b"{}")
        grant = parse_qs(u.query).get("grant_type", [""])[0]
        if u.path == "/auth/v1/token" and grant == "password":
            if body.get("email") in USERS and body.get("password") == "right-password":
                return self._send(200, _session(body["email"]))
            return self._send(400, {"code": "invalid_credentials", "msg": "Invalid login credentials"})
        if u.path == "/auth/v1/token" and grant == "pkce":
            if str(body.get("auth_code", "")).startswith("stub-code-") and body.get("code_verifier"):
                return self._send(200, _session("kakao-teacher@example.com"))
            return self._send(400, {"msg": "invalid flow state"})
        if u.path == "/auth/v1/logout":
            LOGOUTS.append(self.headers.get("authorization", "")[-12:])      # 이 요청이 오면 진짜 Supabase 는 그 세션과 갱신 토큰을 끊는다
            return self._send(204)
        self._send(404, {"msg": "not found"})


def start_app(allowed: str = "") -> subprocess.Popen:
    for pid in subprocess.run(["lsof", "-ti", f"tcp:{APP}"], capture_output=True, text=True).stdout.split():
        subprocess.run(["kill", "-9", pid], check=False)
    env = {**os.environ, "REQUIRE_LOGIN": "1", "SUPABASE_URL": f"http://localhost:{STUB}", "SUPABASE_PUBLISHABLE_KEY": "stub-key",
           "LOGIN_ALLOWED_EMAILS": allowed, "LLM_PROVIDER": "fake", "BROWSER_MODE": "fake", "PUBLIC_BASE_URL": f"http://localhost:{APP}",
           "DATABASE_URL": f"postgresql+psycopg://{PG}/agent_eval_8790", "DBOS_SYSTEM_DATABASE_URL": f"postgresql://{PG}/agent_eval_8790_dbos"}
    p = subprocess.Popen([str(ROOT / ".venv/bin/uvicorn"), "app.main:app", "--port", str(APP)], cwd=ROOT, env=env,
                         stdout=open("/tmp/pa-login-check.log", "a"), stderr=subprocess.STDOUT, start_new_session=True)
    for _ in range(80):
        try:
            if httpx.get(f"http://localhost:{APP}/api/auth/config", timeout=2).status_code == 200:
                return p
        except Exception:  # noqa: BLE001
            pass
        time.sleep(0.5)
    raise RuntimeError("서버가 뜨지 않았어요 (/tmp/pa-login-check.log)")


def main() -> None:
    stub = ThreadingHTTPServer(("127.0.0.1", STUB), Stub)
    threading.Thread(target=stub.serve_forever, daemon=True).start()
    results: list[tuple[str, bool, str]] = []
    ok = lambda name, cond, detail="": results.append((name, bool(cond), detail))  # noqa: E731
    base = f"http://localhost:{APP}"
    shots = ROOT.parent / "docs" / "demo" / "login"
    app = start_app()
    try:
        with sync_playwright() as pw:
            b = pw.chromium.launch()
            ctx = b.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2, locale="ko-KR")
            page = ctx.new_page()
            card = page.get_by_text("뚝딱 계정으로 로그인")
            home = page.locator(".welcome-talk")

            page.goto(base, wait_until="networkidle")
            card.wait_for()
            ok("로그인 전에는 로그인 카드가 뜨고 입력창이 잠겨 있다", page.locator("textarea").count() == 0)

            page.get_by_role("button", name="이메일로 로그인").click()
            page.fill("#login-email", "teacher@example.com")
            page.fill("#login-password", "wrong")
            page.get_by_role("button", name="로그인", exact=True).click()
            page.locator(".login-error").wait_for()
            ok("틀린 비밀번호는 이유를 말하고 들이지 않는다", "맞지 않아요" in page.locator(".login-error").inner_text() and not ctx.cookies())

            page.fill("#login-password", "right-password")
            page.get_by_role("button", name="로그인", exact=True).click()
            home.wait_for()
            page.locator(".welcome > small").wait_for(timeout=15000)      # 인사를 다 쓸 때까지
            cookie = next((c for c in ctx.cookies() if c["name"] == "pa_session"), None)
            ok("이메일 로그인 뒤 대화 화면이 열린다", "뚝딱이에요" in home.inner_text() and page.locator("textarea").count() == 1)
            ok("세션 쿠키는 스크립트가 읽지 못한다(HttpOnly)", cookie and cookie["httpOnly"] and cookie["sameSite"] == "Lax", str(cookie and {k: cookie[k] for k in ("httpOnly", "sameSite")}))
            kept = page.evaluate("() => Object.keys(localStorage).filter((k) => k.includes('auth-token') && !k.includes('code-verifier'))")
            ok("뚝딱 토큰을 브라우저 저장소에 남기지 않는다", kept == [], str(kept))
            ok("브라우저가 뚝딱 쪽 로그인을 끊지 않는다(서버가 보관한 토큰이 살아 있어야 한다)", LOGOUTS == [], str(LOGOUTS))
            page.screenshot(path=str(shots / "4-after-login.png"))

            page.get_by_role("navigation", name="화면 이동").get_by_role("button").nth(3).click()
            row = page.get_by_role("button", name="로그아웃")
            row.wait_for()
            ok("나 화면에 로그인한 계정과 로그아웃이 보인다", "teacher@example.com" in row.inner_text())
            page.screenshot(path=str(shots / "5-me-logout.png"))
            row.click()
            card.wait_for()
            ok("로그아웃하면 다시 로그인 카드가 뜨고 API 가 닫힌다", page.request.get(f"{base}/api/status").status == 401)

            page.get_by_role("button", name="카카오로 계속하기").click()
            home.wait_for()
            ok("소셜 로그인으로 갔다가 돌아오면 대화 화면이 열린다", page.request.get(f"{base}/api/auth/config").json()["user"] == {"email": "kakao-teacher@example.com"})
            ok("돌아온 주소에 코드가 남지 않는다", "code=" not in page.url, page.url)
            ok("소셜 로그인 뒤에도 브라우저가 뚝딱 쪽 로그인을 끊지 않는다", LOGOUTS == [], str(LOGOUTS))

            ctx.clear_cookies()
            card.wait_for(timeout=15000)
            ok("쓰는 도중 세션이 사라지면 로그인 화면으로 돌아온다", True)
            b.close()

        os.killpg(app.pid, 15)
        app = start_app(allowed="@example.com")
        with sync_playwright() as pw:
            b = pw.chromium.launch()
            page = b.new_context(viewport={"width": 390, "height": 844}, locale="ko-KR").new_page()
            page.goto(base, wait_until="networkidle")
            page.get_by_role("button", name="이메일로 로그인").click()
            page.fill("#login-email", "outsider@elsewhere.com")
            page.fill("#login-password", "right-password")
            page.get_by_role("button", name="로그인", exact=True).click()
            page.locator(".login-error").wait_for()
            ok("허용 목록 밖 계정은 들이지 않는다", "들어올 수 없어요" in page.locator(".login-error").inner_text() and page.request.get(f"{base}/api/status").status == 401,
               page.locator(".login-error").inner_text())
            b.close()
    finally:
        os.killpg(app.pid, 15)
        stub.shutdown()
    for name, passed, detail in results:
        print(f"{'PASS' if passed else 'FAIL'} {name}" + (f" — {detail}" if detail and not passed else ""))
    sys.exit(0 if all(p for _, p, _ in results) else 1)


if __name__ == "__main__":
    main()
