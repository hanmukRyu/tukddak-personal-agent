"""로그인: 뚝딱 계정(Supabase Auth)으로 들어온 사람만 API 를 쓰게 한다.

흐름
1. 화면이 뚝딱 Supabase 에서 로그인한다(카카오·네이버·Google·이메일). 받은 access token 을 /api/auth/session 에 보낸다.
2. 서버가 그 토큰을 Supabase 에 물어 본인인지 확인하고, 서명한 세션 쿠키(HttpOnly)를 내려 준다.
3. 그 뒤의 모든 /api 요청은 쿠키로 확인한다. 쿠키가 없거나 깨졌으면 401.

REQUIRE_LOGIN=1 일 때만 켜진다(외부에 여는 서버). 로컬 개발, 테스트, 평가는 꺼 둔 채로 돈다.
로그인한 사람의 id(뚝딱 계정의 id)가 그 사람의 데이터(대화·기억·일정·메모·제안·작업·승인·알림)를 가르는 열쇠다(app/db.py 의 uid).
로그인 때 받은 토큰은 app/vault.py 가 암호화해 보관하고, 비서가 선생님을 대신해 뚝딱을 부를 때 쓴다.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import secrets
import time
from dataclasses import dataclass, field

import httpx

from .config import settings

COOKIE = "pa_session"
SESSION_DAYS = 7
# 로그인 없이 열려 있어야 하는 길: 로그인 자체, 비서가 밖에서 읽는 데모용 웹페이지. 그 밖의 /api, /demo 는 모두 로그인이 필요하다.
OPEN_PREFIXES = ("/api/auth/", "/demo/pages/")


@dataclass
class Config:
    required: bool = settings.require_login
    supabase_url: str = (settings.supabase_url or "").rstrip("/")
    supabase_key: str = settings.supabase_key or ""
    allowed_emails: tuple[str, ...] = settings.login_allowed_emails
    # 쿠키 서명 키. 정해 주지 않으면 서버가 뜰 때 새로 만든다(서버를 다시 켜면 다시 로그인해야 한다).
    secret: str = field(default_factory=lambda: settings.session_secret or secrets.token_urlsafe(32))


cfg = Config()


@dataclass(frozen=True)
class User:
    id: str
    email: str
    sid: str = ""      # 이 로그인(쿠키)의 번호. 같은 사람이 두 기기에서 들어와 있을 때 어느 로그인인지 가린다


class NotAllowed(Exception):
    """뚝딱 계정은 맞지만 이 데모에 들어올 수 있는 계정이 아니다."""


def needs_login(path: str) -> bool:
    if not cfg.required:
        return False
    if path.startswith(OPEN_PREFIXES):
        return False
    return path.startswith(("/api/", "/demo/"))


# ---------------------------------------------------------------- Supabase 에 토큰 확인

def verify_token(access_token: str) -> User | None:
    """Supabase 에 토큰의 주인을 묻는다. 토큰이 틀렸거나 만료됐으면 None."""
    if not access_token or not cfg.supabase_url:
        return None
    try:
        r = httpx.get(f"{cfg.supabase_url}/auth/v1/user", timeout=10,
                      headers={"apikey": cfg.supabase_key, "authorization": f"Bearer {access_token}"})
    except httpx.HTTPError:
        return None
    if r.status_code != 200:
        return None
    body = r.json()
    if not body.get("id"):
        return None
    return User(id=str(body["id"]), email=str(body.get("email") or ""))


def check_allowed(user: User) -> None:
    """LOGIN_ALLOWED_EMAILS 가 있으면 그 주소(또는 '@도메인')만 들인다. 비어 있으면 뚝딱 계정이면 누구나."""
    if not cfg.allowed_emails:
        return
    email = user.email.lower()
    for rule in cfg.allowed_emails:
        if email == rule or (rule.startswith("@") and email.endswith(rule)):
            return
    raise NotAllowed(user.email)


# ---------------------------------------------------------------- 세션 쿠키

def _sign(body: str) -> str:
    return base64.urlsafe_b64encode(hmac.new(cfg.secret.encode(), body.encode(), hashlib.sha256).digest()).decode().rstrip("=")


def make_cookie(user: User, now: float | None = None) -> str:
    payload = {"sub": user.id, "email": user.email, "sid": user.sid, "exp": int((now or time.time()) + SESSION_DAYS * 86400)}
    body = base64.urlsafe_b64encode(json.dumps(payload, separators=(",", ":")).encode()).decode().rstrip("=")
    return f"{body}.{_sign(body)}"


def read_cookie(value: str | None, now: float | None = None) -> User | None:
    """서명이 맞고 만료되지 않은 쿠키만 받아들인다."""
    if not value or "." not in value:
        return None
    body, _, sig = value.rpartition(".")
    if not hmac.compare_digest(sig, _sign(body)):
        return None
    try:
        payload = json.loads(base64.urlsafe_b64decode(body + "=" * (-len(body) % 4)))
    except Exception:  # noqa: BLE001
        return None
    if not isinstance(payload, dict) or payload.get("exp", 0) < (now or time.time()) or not payload.get("sub"):
        return None
    return User(id=str(payload["sub"]), email=str(payload.get("email") or ""), sid=str(payload.get("sid") or ""))


def mask(email: str) -> str:
    """서버 기록에 남길 때는 주소를 가린다(ab***@example.com)."""
    name, _, domain = email.partition("@")
    return f"{name[:2]}***@{domain}" if domain else "***"


def mask_id(user_id: str) -> str:
    """서버 기록에 남길 때는 사용자 id 도 앞부분만 남긴다."""
    return f"{user_id[:8]}…"
