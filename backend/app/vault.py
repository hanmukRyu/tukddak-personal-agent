"""뚝딱 로그인 토큰 보관함.

로그인할 때 받은 접근 토큰과 갱신 토큰을 선생님별로 암호화해 둔다(connections 표, provider='tukddak').
비서가 선생님을 대신해 뚝딱을 읽거나 자료를 만들 때 여기서 꺼내 쓴다.
- 접근 토큰이 곧 만료되면 갱신 토큰으로 새로 받아 바꿔 둔다. 갱신 토큰은 한 번 쓰면 바뀌므로 한 사용자씩 차례로 갱신한다.
- 갱신에 실패하면(로그아웃됨, 비밀번호 변경 등) 보관한 것을 지우고 LoginExpired 를 낸다. 다시 로그인하면 된다.
- 로그아웃하면 지운다.
- 토큰은 이 파일 밖으로는 뚝딱을 부르는 코드(app/tukddak.py)에만 건넨다. 로그, 감사 기록, 모델에게 가는 내용에 넣지 않는다.
암호화 키는 TOKEN_ENCRYPTION_KEY(Fernet). 키가 없으면 보관하지 않고, 뚝딱에 닿는 기능은 '준비되지 않음'으로 답한다.
"""

from __future__ import annotations

import base64
import json
import logging
import threading
import time

import httpx
from cryptography.fernet import Fernet, InvalidToken

from . import auth, db
from .config import settings

PROVIDER = "tukddak"
REFRESH_EARLY_SEC = 120      # 만료 이만큼 전부터는 새로 받는다(긴 요청 도중에 끊기지 않게)
log = logging.getLogger("uvicorn.error")
_locks: dict[str, threading.Lock] = {}
_locks_guard = threading.Lock()


class NotConnected(Exception):
    """이 사용자의 뚝딱 토큰이 없다(로그인을 끈 서버이거나, 보관 키가 없거나, 로그인한 적이 없다)."""


class LoginExpired(Exception):
    """보관한 토큰이 더는 통하지 않는다. 다시 로그인해야 한다."""


class Unavailable(Exception):
    """뚝딱의 로그인 서버가 잠깐 답하지 않는다. 보관한 토큰은 그대로 있고, 잠시 뒤에 다시 하면 된다."""


def available() -> bool:
    return bool(settings.token_key and auth.cfg.supabase_url)


def _dev_token() -> str | None:
    """로그인을 끈 서버(로컬 개발, 평가)에서 뚝딱을 불러 볼 때 쓰는 토큰. 로그인이 켜진 서버에서는 쓰지 않는다."""
    return settings.tukddak_dev_token if not auth.cfg.required and auth.cfg.supabase_url else None


def _fernet() -> Fernet:
    if not settings.token_key:
        raise NotConnected("TOKEN_ENCRYPTION_KEY 가 없어요")
    return Fernet(settings.token_key.encode())


def _lock(user_id: str) -> threading.Lock:
    with _locks_guard:
        return _locks.setdefault(user_id, threading.Lock())


def _expiry(access_token: str) -> float:
    """토큰에 적힌 만료 시각. 읽지 못하면 곧 만료되는 것으로 본다."""
    try:
        body = access_token.split(".")[1]
        return float(json.loads(base64.urlsafe_b64decode(body + "=" * (-len(body) % 4)))["exp"])
    except Exception:  # noqa: BLE001
        return time.time() + 300


def save(user_id: str, access_token: str, refresh_token: str | None, sid: str = "") -> bool:
    """로그인 직후에 부른다. 보관했으면 True. sid 는 이 토큰을 맡긴 로그인(쿠키)의 번호다."""
    if not available():
        return False
    blob = {"access_token": access_token, "refresh_token": refresh_token or None, "expires_at": _expiry(access_token), "sid": sid}
    db.q(
        """insert into connections (user_id, provider, token_ciphertext, scopes) values (:u,:p,:c,'session')
           on conflict (user_id, provider) do update set token_ciphertext=excluded.token_ciphertext, updated_at=now()""",
        u=user_id, p=PROVIDER, c=_fernet().encrypt(json.dumps(blob).encode()).decode(),
    )
    return True


def _load(user_id: str) -> dict | None:
    row = db.one("select token_ciphertext from connections where user_id=:u and provider=:p", u=user_id, p=PROVIDER)
    if not row:
        return None
    try:
        return json.loads(_fernet().decrypt(row["token_ciphertext"].encode()))
    except InvalidToken:      # 키가 바뀌었다. 읽을 수 없는 것은 없는 것과 같다
        db.q("delete from connections where user_id=:u and provider=:p", u=user_id, p=PROVIDER)
        return None


def connected(user_id: str | None = None) -> bool:
    if _dev_token():
        return True
    if not available():
        return False
    return bool(db.one("select 1 as x from connections where user_id=:u and provider=:p", u=user_id or db.uid(), p=PROVIDER))


def access_token(force_refresh: bool = False, min_ttl: float = REFRESH_EARLY_SEC) -> str:
    """지금 사용자의 접근 토큰. 곧 만료되면 새로 받아 돌려준다.
    force_refresh: 뚝딱이 방금 이 토큰을 거절했다(401). 만료 전이라도 새로 받는다.
    min_ttl: 적어도 이만큼(초)은 더 살아 있는 토큰을 달라(토큰을 쥐고 오래 걸리는 일을 할 때). 모자라면 새로 받는다."""
    user_id = db.uid()
    if _dev_token():
        if force_refresh:
            raise LoginExpired("개발용 뚝딱 토큰이 만료됐어요")
        return _dev_token()
    if not available():
        raise NotConnected("뚝딱 연결이 준비되지 않았어요")
    with _lock(user_id):
        tok = _load(user_id)
        if not tok:
            raise NotConnected("뚝딱에 로그인한 기록이 없어요")
        if not force_refresh and tok["expires_at"] - time.time() > max(min_ttl, REFRESH_EARLY_SEC):
            return tok["access_token"]
        if not tok.get("refresh_token"):
            if not force_refresh and tok["expires_at"] > time.time():
                return tok["access_token"]
            forget(user_id, revoke=False)
            raise LoginExpired("로그인이 만료됐어요")
        return _refresh(user_id, tok)


DEAD = (400, 401, 403)      # 갱신 토큰이 더는 통하지 않는다는 응답. 그 밖의 거절(요청 한도 초과, 서버 오류)은 잠깐의 문제로 본다


def _renew(tok: dict) -> tuple[int, dict]:
    r = httpx.post(f"{auth.cfg.supabase_url}/auth/v1/token", params={"grant_type": "refresh_token"}, timeout=15,
                   headers={"apikey": auth.cfg.supabase_key}, json={"refresh_token": tok["refresh_token"]})
    return r.status_code, (r.json() if r.status_code == 200 else {})


def _refresh(user_id: str, tok: dict) -> str:
    try:
        status, body = _renew(tok)
    except httpx.HTTPError as e:
        if tok["expires_at"] > time.time():       # 잠깐의 통신 오류면 아직 살아 있는 토큰으로 버틴다
            return tok["access_token"]
        raise Unavailable("뚝딱에 닿지 못해 로그인을 이어 가지 못했어요") from e
    if status != 200:
        log.info("tukddak token refresh refused: %s (%s)", status, auth.mask_id(user_id))
        if status in DEAD:                        # 갱신 토큰이 죽었다. 지우고 다시 로그인을 청한다
            forget(user_id, revoke=False)
            raise LoginExpired("로그인이 만료됐어요")
        if tok["expires_at"] > time.time():       # 요청 한도 초과나 서버 오류: 보관한 것은 그대로 두고, 살아 있는 토큰으로 버틴다
            return tok["access_token"]
        raise Unavailable("뚝딱이 지금 로그인을 이어 주지 않아요")
    save(user_id, body["access_token"], body.get("refresh_token") or tok["refresh_token"], tok.get("sid") or "")
    return body["access_token"]


def forget(user_id: str, sid: str | None = None, revoke: bool = True) -> bool:
    """로그아웃. 보관한 토큰을 지우고, 뚝딱 쪽의 그 로그인도 끊는다.
    sid 를 주면 그 로그인이 맡긴 토큰일 때만 지운다. 같은 선생님이 다른 기기에서 다시 로그인해 맡긴 토큰은 그대로 둔다."""
    tok = None
    if available():
        try:
            row = db.one("select token_ciphertext from connections where user_id=:u and provider=:p", u=user_id, p=PROVIDER)
            tok = json.loads(_fernet().decrypt(row["token_ciphertext"].encode())) if row else None
        except Exception:  # noqa: BLE001  (읽을 수 없는 것은 지운다)
            tok = None
    if sid is not None and tok and (tok.get("sid") or "") != sid:
        return False
    db.q("delete from connections where user_id=:u and provider=:p", u=user_id, p=PROVIDER)
    if not (revoke and tok):
        return True
    try:
        access = tok["access_token"]
        if tok["expires_at"] <= time.time() and tok.get("refresh_token"):     # 접근 토큰이 만료됐으면 한 번 새로 받아서 그 로그인을 끊는다
            status, body = _renew(tok)
            access = body.get("access_token") if status == 200 else None
        if access:
            httpx.post(f"{auth.cfg.supabase_url}/auth/v1/logout", params={"scope": "local"}, timeout=10,
                       headers={"apikey": auth.cfg.supabase_key, "authorization": f"Bearer {access}"})
    except httpx.HTTPError:
        pass
    return True
