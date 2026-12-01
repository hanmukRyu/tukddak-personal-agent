"""뚝딱 계정 로그인: 로그인 전에는 API 가 아무것도 내주지 않고, 확인된 토큰에만 세션 쿠키를 준다."""

import time

import pytest
from fastapi.testclient import TestClient

from app import auth, main

GOOD = auth.User(id="11111111-2222-3333-4444-555555555555", email="teacher@example.com")


@pytest.fixture
def login_on(monkeypatch):
    """로그인이 필요한 서버로 바꾸고, Supabase 대신 'good-token' 만 알아보는 확인기를 끼운다."""
    monkeypatch.setattr(auth.cfg, "required", True)
    monkeypatch.setattr(auth.cfg, "supabase_url", "https://project.supabase.example")
    monkeypatch.setattr(auth.cfg, "supabase_key", "publishable-key")
    monkeypatch.setattr(auth.cfg, "allowed_emails", ())
    monkeypatch.setattr(auth, "verify_token", lambda token: GOOD if token == "good-token" else None)
    return TestClient(main.app)


def test_everything_is_open_when_login_is_off():
    c = TestClient(main.app)
    assert c.get("/api/status").status_code == 200
    assert c.get("/api/auth/config").json() == {"required": False, "supabase_url": None, "supabase_key": None, "user": None}


def test_api_gives_nothing_before_login(login_on):
    c = login_on
    for path in ("/api/status", "/api/threads", "/api/memories", "/api/calendar", "/api/settings", "/api/audit", "/api/link-previews/image?u=x"):
        r = c.get(path)
        assert r.status_code == 401 and r.json() == {"detail": "로그인이 필요해요"}, path
    assert c.post("/api/chat", json={"text": "안녕"}).status_code == 401
    assert c.post("/api/demo/reset", json={}).status_code == 401
    # 로그인 화면이 쓰는 길과, 비서가 밖에서 읽는 데모용 웹페이지는 열려 있다
    cfg = c.get("/api/auth/config").json()
    assert cfg["required"] and cfg["supabase_url"] == "https://project.supabase.example" and cfg["user"] is None
    assert c.get("/demo/pages/recipe").status_code == 200


def test_only_a_verified_token_gets_a_session(login_on):
    c = login_on
    assert c.post("/api/auth/session", json={"access_token": "made-up"}).status_code == 401
    assert c.get("/api/status").status_code == 401
    r = c.post("/api/auth/session", json={"access_token": "good-token"})
    assert r.status_code == 200 and r.json() == {"user": {"email": "teacher@example.com"}}
    cookie = r.headers["set-cookie"].lower()
    assert "httponly" in cookie and "samesite=lax" in cookie
    assert c.get("/api/status").status_code == 200
    assert c.get("/api/auth/config").json()["user"] == {"email": "teacher@example.com"}
    assert c.post("/api/auth/logout").status_code == 200
    assert c.get("/api/status").status_code == 401


def test_cookie_is_secure_behind_https(login_on):
    r = login_on.post("/api/auth/session", json={"access_token": "good-token"}, headers={"x-forwarded-proto": "https"})
    assert "secure" in r.headers["set-cookie"].lower()


def test_forged_tampered_and_expired_cookies_are_refused(login_on, monkeypatch):
    c = login_on
    good = auth.make_cookie(GOOD)
    body, _, sig = good.rpartition(".")
    other = auth.make_cookie(auth.User(id="someone-else", email="x@example.com")).rpartition(".")[0]
    monkeypatch.setattr(auth.cfg, "secret", "another-server-key")
    forged = auth.make_cookie(GOOD)                       # 다른 키로 서명한 쿠키
    monkeypatch.undo()
    monkeypatch.setattr(auth.cfg, "required", True)
    expired = auth.make_cookie(GOOD, now=time.time() - (auth.SESSION_DAYS + 1) * 86400)
    for bad in (forged, f"{other}.{sig}", body, "", "a.b", expired):
        c.cookies.clear()
        c.cookies.set(auth.COOKIE, bad)
        assert c.get("/api/status").status_code == 401, bad[:20]
    c.cookies.clear()
    c.cookies.set(auth.COOKIE, good)
    assert c.get("/api/status").status_code == 200


def test_allow_list_limits_who_can_enter(login_on, monkeypatch):
    c = login_on
    monkeypatch.setattr(auth.cfg, "allowed_emails", ("boss@school.kr", "@tukddak.com"))
    r = c.post("/api/auth/session", json={"access_token": "good-token"})
    assert r.status_code == 403 and "set-cookie" not in r.headers
    assert c.get("/api/status").status_code == 401
    monkeypatch.setattr(auth.cfg, "allowed_emails", ("@example.com",))
    assert c.post("/api/auth/session", json={"access_token": "good-token"}).status_code == 200


def test_verify_token_asks_supabase_and_trusts_only_a_200(monkeypatch):
    calls = []

    class Reply:
        def __init__(self, code, body):
            self.status_code, self._body = code, body

        def json(self):
            return self._body

    def fake_get(url, **kw):
        calls.append((url, kw["headers"]))
        return Reply(200, {"id": "u1", "email": "a@b.com"}) if kw["headers"]["authorization"] == "Bearer real" else Reply(401, {"msg": "bad jwt"})

    monkeypatch.setattr(auth.cfg, "supabase_url", "https://project.supabase.example")
    monkeypatch.setattr(auth.cfg, "supabase_key", "publishable-key")
    monkeypatch.setattr(auth.httpx, "get", fake_get)
    assert auth.verify_token("real") == auth.User(id="u1", email="a@b.com")
    assert auth.verify_token("fake") is None and auth.verify_token("") is None
    assert calls[0][0] == "https://project.supabase.example/auth/v1/user" and calls[0][1]["apikey"] == "publishable-key"


def test_public_server_blocks_internal_addresses_in_login_mode():
    import dataclasses

    from app import browser

    s = dataclasses.replace(browser.settings, access_code=None, require_login=True)
    assert s.public and not dataclasses.replace(s, require_login=False).public
