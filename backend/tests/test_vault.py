"""뚝딱 로그인 토큰 보관: 선생님별로 암호화해 두고, 만료되면 갱신하고, 로그아웃하면 지운다. 토큰은 기록에 남지 않는다."""

import base64
import dataclasses
import json
import logging
import time

import pytest
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient

from app import auth, db, main, vault

A = auth.User(id="aaaaaaaa-0000-0000-0000-000000000001", email="kim@school.example")
B = auth.User(id="bbbbbbbb-0000-0000-0000-000000000002", email="lee@school.example")


def jwt(sub: str, ttl: float, mark: str = "") -> str:
    part = lambda d: base64.urlsafe_b64encode(json.dumps(d).encode()).decode().rstrip("=")  # noqa: E731
    return f"{part({'alg': 'HS256'})}.{part({'sub': sub, 'exp': int(time.time() + ttl), 'mark': mark})}.signature-{mark}"


class Reply:
    def __init__(self, code, body=None):
        self.status_code, self._body = code, body or {}

    def json(self):
        return self._body


@pytest.fixture
def keyed(monkeypatch, clean):
    monkeypatch.setattr(vault, "settings", dataclasses.replace(vault.settings, token_key=Fernet.generate_key().decode()))
    monkeypatch.setattr(auth.cfg, "required", True)
    monkeypatch.setattr(auth.cfg, "supabase_url", "https://project.supabase.example")
    monkeypatch.setattr(auth.cfg, "supabase_key", "publishable-key")
    monkeypatch.setattr(auth.cfg, "allowed_emails", ())
    calls: list[tuple[str, dict]] = []
    monkeypatch.setattr(vault.httpx, "post", lambda url, **kw: (calls.append((url, kw)), Reply(204))[1])
    return calls


def test_tokens_are_stored_encrypted_per_teacher(keyed):
    ta, tb = jwt(A.id, 3600, "a"), jwt(B.id, 3600, "b")
    assert vault.save(A.id, ta, "refresh-a") and vault.save(B.id, tb, "refresh-b")
    stored = db.q("select user_id, token_ciphertext from connections where provider='tukddak' order by user_id")
    assert [r["user_id"] for r in stored] == [A.id, B.id]
    for r in stored:
        assert "refresh-" not in r["token_ciphertext"] and ta not in r["token_ciphertext"] and tb not in r["token_ciphertext"]
    with db.acting_as(A.id):
        assert vault.access_token() == ta
    with db.acting_as(B.id):
        assert vault.access_token() == tb
    assert keyed == []      # 아직 살아 있는 토큰은 갱신하지 않는다


def test_expiring_token_is_refreshed_and_rotated(keyed, monkeypatch):
    fresh = jwt(A.id, 3600, "fresh")
    seen = []

    def post(url, **kw):
        seen.append((url, kw))
        return Reply(200, {"access_token": fresh, "refresh_token": "refresh-2"})

    monkeypatch.setattr(vault.httpx, "post", post)
    vault.save(A.id, jwt(A.id, 30, "old"), "refresh-1")
    with db.acting_as(A.id):
        assert vault.access_token() == fresh
        assert vault.access_token() == fresh
    assert len(seen) == 1, "한 번 갱신하면 새 토큰을 보관해 두고 다시 쓴다"
    url, kw = seen[0]
    assert url == "https://project.supabase.example/auth/v1/token" and kw["params"] == {"grant_type": "refresh_token"}
    assert kw["json"] == {"refresh_token": "refresh-1"} and kw["headers"]["apikey"] == "publishable-key"
    monkeypatch.setattr(vault.httpx, "post", lambda url, **kw: (seen.append((url, kw)), Reply(200, {"access_token": jwt(A.id, 3600, "third"), "refresh_token": "refresh-3"}))[1])
    blob = json.loads(vault._fernet().decrypt(db.one("select token_ciphertext from connections where user_id=:u", u=A.id)["token_ciphertext"].encode()))
    assert blob["refresh_token"] == "refresh-2", "갱신 토큰은 쓸 때마다 바뀐다"


def test_refused_refresh_means_login_again(keyed, monkeypatch):
    monkeypatch.setattr(vault.httpx, "post", lambda url, **kw: Reply(400, {"error_code": "refresh_token_not_found"}))
    vault.save(A.id, jwt(A.id, -10, "dead"), "revoked")
    with db.acting_as(A.id):
        with pytest.raises(vault.LoginExpired):
            vault.access_token()
        with pytest.raises(vault.NotConnected):     # 통하지 않는 토큰은 지운다
            vault.access_token()


def test_token_without_refresh_works_until_it_expires(keyed):
    vault.save(A.id, jwt(A.id, 60, "short"), None)
    with db.acting_as(A.id):
        assert vault.access_token()
    vault.save(A.id, jwt(A.id, -1, "gone"), None)
    with db.acting_as(A.id), pytest.raises(vault.LoginExpired):
        vault.access_token()


def test_without_a_key_nothing_is_stored(monkeypatch, clean):
    monkeypatch.setattr(vault, "settings", dataclasses.replace(vault.settings, token_key=None))
    assert vault.save(A.id, jwt(A.id, 3600), "r") is False
    assert db.q("select 1 as x from connections") == []
    with db.acting_as(A.id), pytest.raises(vault.NotConnected):
        vault.access_token()


def test_login_stores_and_logout_removes_without_leaving_traces(keyed, monkeypatch, caplog):
    token = jwt(A.id, 3600, "login")
    monkeypatch.setattr(auth, "verify_token", lambda t: A if t == token else None)
    c = TestClient(main.app)
    with caplog.at_level(logging.DEBUG):
        r = c.post("/api/auth/session", json={"access_token": token, "refresh_token": "refresh-login"})
        assert r.status_code == 200 and token not in r.text and "refresh-login" not in r.text
        assert vault.connected(A.id) and not vault.connected(B.id)
        assert c.post("/api/auth/logout").json() == {"ok": True}
    assert not vault.connected(A.id)
    url, kw = keyed[-1]      # 뚝딱 쪽의 이 로그인만 끊는다
    assert url.endswith("/auth/v1/logout") and kw["params"] == {"scope": "local"} and kw["headers"]["authorization"] == f"Bearer {token}"
    logged = "\n".join(rec.getMessage() for rec in caplog.records)
    assert token not in logged and "refresh-login" not in logged and "signature-login" not in logged
    for table in ("audit_log", "notifications", "messages", "kv"):
        dump = json.dumps(db.q(f"select * from {table}"), default=str)
        assert "refresh-login" not in dump and "signature-login" not in dump, table
