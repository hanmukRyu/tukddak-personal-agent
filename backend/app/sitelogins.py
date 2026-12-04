"""맡긴 사이트 계정 보관함. 선생님이 설정 화면에서 맡긴 계정(네이버부터)과, 그 계정으로 로그인한 브라우저 상태를 선생님별로 둔다.

- 아이디와 비밀번호는 화면이 암호화한 봉투로만 받는다. 이 파일은 봉투를 열지 못한다(여는 것은 app/loginbox 뿐이다).
- 로그인된 브라우저 상태(쿠키 등)는 서버 키(Fernet)로 암호화해 둔다. 새 브라우저에 다시 넣으면 비밀번호 없이 이어 쓴다.
  서버가 다시 떠도 남는다. 사이트가 그 로그인을 끊었으면 봉투로 다시 로그인한다(app/webagent.py).
- 끊으면 행을 지운다. 봉투와 브라우저 상태가 함께 사라지고, 그 계정으로 열려 있던 브라우저도 닫는다.
- 봉투, 브라우저 상태, 아이디는 로그·감사 기록·모델에게 가는 내용에 넣지 않는다.
암호화 키는 TOKEN_ENCRYPTION_KEY 다. 내 컴퓨터(밖에 열지 않은 서버)에 그 값이 없으면 저장소 밖으로 나가지 않는 파일(.local-keys/)에 하나 만들어 쓴다.
"""

from __future__ import annotations

import json
import os
import threading
from typing import Any

from cryptography.fernet import Fernet, InvalidToken

from . import db, loginbox
from .config import ROOT, settings

KEY_FILE = ROOT / ".local-keys" / "session.key"
_lock = threading.Lock()
_fernet_cached: Fernet | None = None


def _fernet() -> Fernet | None:
    global _fernet_cached
    with _lock:
        if _fernet_cached is not None:
            return _fernet_cached
        key = settings.token_key
        if not key:
            if settings.public:
                return None
            if not KEY_FILE.exists():
                KEY_FILE.parent.mkdir(mode=0o700, exist_ok=True)
                fd = os.open(KEY_FILE, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
                with os.fdopen(fd, "wb") as f:
                    f.write(Fernet.generate_key())
            key = KEY_FILE.read_text().strip()
        _fernet_cached = Fernet(key.encode())
        return _fernet_cached


def available() -> bool:
    try:
        return loginbox.available() and _fernet() is not None
    except Exception:  # noqa: BLE001  (키가 잘못됐거나 키 파일을 만들 수 없다. 맡기기만 끄고 다른 화면은 그대로 둔다)
        return False


def mask(label: str) -> str:
    """화면에 보여 줄 가린 아이디. 화면이 이미 가려서 보내지만, 통째로 왔더라도 앞 두 글자만 남긴다."""
    head = "".join(ch for ch in str(label or "").strip()[:2] if ch != "*")
    return (head or "") + "****"


def save(site_key: str, label: str, sealed: dict[str, Any]) -> None:
    """맡기기. 같은 사이트에 이미 맡긴 것이 있으면 바꾼다(예전 브라우저 상태는 버린다)."""
    db.q(
        """insert into site_logins (user_id, site, label, sealed) values (:u,:s,:l,cast(:e as jsonb))
           on conflict (user_id, site) do update set label=excluded.label, sealed=excluded.sealed, session_ciphertext=null,
             status='new', last_login_at=null, updated_at=now()""",
        u=db.uid(), s=site_key, l=mask(label), e=db.jsonb(sealed),
    )


def get(site_key: str) -> dict | None:
    return db.one("select site, label, sealed, status, last_login_at, created_at from site_logins where user_id=:u and site=:s", u=db.uid(), s=site_key)


def connected(site_key: str) -> bool:
    return bool(db.one("select 1 as x from site_logins where user_id=:u and site=:s", u=db.uid(), s=site_key))


def listing() -> list[dict]:
    rows = {r["site"]: r for r in db.q("select site, label, status, last_login_at, created_at from site_logins where user_id=:u", u=db.uid())}
    out = []
    for s in loginbox.sites():
        r = rows.get(s.key)
        out.append({"site": s.key, "name": s.name, "connected": bool(r), "label": r["label"] if r else "", "status": r["status"] if r else "",
                    "last_login_at": r["last_login_at"].isoformat() if r and r["last_login_at"] else None})
    return out


def set_status(site_key: str, status: str) -> None:
    db.q("update site_logins set status=:st, updated_at=now() where user_id=:u and site=:s", st=status, u=db.uid(), s=site_key)


def save_session(site_key: str, state: dict, logged_in_now: bool = False) -> None:
    """로그인된 브라우저 상태를 암호화해 둔다. 이미 끊은 계정이면 아무것도 하지 않는다."""
    f = _fernet()
    if f is None:
        return
    db.q(
        "update site_logins set session_ciphertext=:c, status='ok', updated_at=now()"
        + (", last_login_at=now()" if logged_in_now else "") + " where user_id=:u and site=:s",
        c=f.encrypt(json.dumps(state).encode()).decode(), u=db.uid(), s=site_key,
    )


def load_session(site_key: str) -> dict | None:
    row = db.one("select session_ciphertext from site_logins where user_id=:u and site=:s", u=db.uid(), s=site_key)
    f = _fernet()
    if not row or not row["session_ciphertext"] or f is None:
        return None
    try:
        return json.loads(f.decrypt(row["session_ciphertext"].encode()))
    except InvalidToken:      # 키가 바뀌었다. 읽을 수 없는 것은 없는 것과 같다(봉투로 다시 로그인한다)
        db.q("update site_logins set session_ciphertext=null where user_id=:u and site=:s", u=db.uid(), s=site_key)
        return None


def forget(site_key: str) -> bool:
    """연결 끊기. 봉투와 브라우저 상태를 지우고, 그 계정으로 열려 있던 브라우저를 닫는다(닫을 때 상태를 다시 적지 않는다)."""
    from . import websession

    rows = db.q("delete from site_logins where user_id=:u and site=:s returning site", u=db.uid(), s=site_key)
    websession.close_for(db.uid(), site_key)
    return bool(rows)
