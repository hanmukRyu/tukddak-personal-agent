"""봉투를 열고 로그인 화면을 채운다. 이 파일만 개인키를 읽는다. 설명은 __init__.py 에 있다."""

from __future__ import annotations

import base64
import hashlib
import json
import logging
import os
import re
import threading
from typing import Any

from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding, rsa
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from ..config import ROOT, settings
from .sites import Site, site as _site

log = logging.getLogger("uvicorn.error")
KEY_ENV = "LOGIN_SEAL_PRIVATE_KEY"
KEY_FILE = ROOT / ".local-keys" / "login-seal.pem"
ALG = "RSA-OAEP-256+A256GCM"
WAIT_FORM_MS = 9000
WAIT_RESULT_SEC = 12
_lock = threading.Lock()
_key: rsa.RSAPrivateKey | None = None


def _load() -> rsa.RSAPrivateKey | None:
    """개인키. 배포한 서버는 비밀값에서 읽는다. 내 컴퓨터(로그인을 끈 서버)는 처음 한 번 만들어 파일에 둔다.
    밖에 연 서버에 비밀값이 없으면 만들지 않는다: 컨테이너가 내려가면 파일이 사라져, 맡긴 비밀번호를 다시는 열 수 없게 되기 때문이다."""
    global _key
    with _lock:
        if _key is not None:
            return _key
        raw = os.getenv(KEY_ENV)
        if raw:
            pem = raw.encode() if "BEGIN" in raw else base64.b64decode(raw)
        elif settings.public:
            return None
        elif KEY_FILE.exists():
            pem = KEY_FILE.read_bytes()
        else:
            made = rsa.generate_private_key(public_exponent=65537, key_size=3072)
            pem = made.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption())
            KEY_FILE.parent.mkdir(mode=0o700, exist_ok=True)
            fd = os.open(KEY_FILE, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            with os.fdopen(fd, "wb") as f:
                f.write(pem)
        _key = serialization.load_pem_private_key(pem, password=None)   # type: ignore[assignment]
        return _key


def available() -> bool:
    try:
        return _load() is not None
    except Exception:  # noqa: BLE001  (읽을 수 없는 키는 없는 것과 같다)
        return False


def _spki() -> bytes:
    key = _load()
    if key is None:
        raise RuntimeError("로그인 보관이 준비되지 않았어요")
    return key.public_key().public_bytes(serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo)


def bound_to(site_key: str, user_id: str) -> str:
    """봉투가 묶이는 대상. 암호화할 때 함께 넣는 값이라, 다른 선생님이나 다른 사이트의 자리에 옮겨 놓은 봉투는 열리지 않는다."""
    return f"tukddak-login-v1|{site_key}|{user_id}"


def public_key(site_key: str, user_id: str) -> dict[str, str]:
    spki = _spki()
    return {"alg": ALG, "kid": hashlib.sha256(spki).hexdigest()[:16], "spki": base64.b64encode(spki).decode(), "bound_to": bound_to(site_key, user_id)}


def _unseal(envelope: dict[str, Any], site_key: str, user_id: str) -> tuple[str, str]:
    """봉투를 연다. 돌려주는 값은 이 파일 안에서만 쓴다."""
    key = _load()
    if key is None:
        raise ValueError("no key")
    if envelope.get("v") != 1 or envelope.get("kid") != hashlib.sha256(_spki()).hexdigest()[:16]:
        raise ValueError("other key")
    b = lambda k: base64.b64decode(str(envelope[k]))   # noqa: E731
    oaep = padding.OAEP(mgf=padding.MGF1(algorithm=hashes.SHA256()), algorithm=hashes.SHA256(), label=None)
    aes = key.decrypt(b("wk"), oaep)
    plain = AESGCM(aes).decrypt(b("iv"), b("ct"), bound_to(site_key, user_id).encode())
    body = json.loads(plain)
    return str(body["id"]), str(body["pw"])


def verify(envelope: dict[str, Any], site_key: str, user_id: str) -> bool:
    try:
        login_id, pw = _unseal(envelope, site_key, user_id)
        return bool(login_id.strip()) and bool(pw)
    except Exception:  # noqa: BLE001
        return False


def _signed_in(page, s: Site) -> bool:
    names = {c["name"] for c in page.context.cookies(s.cookie_url)}
    return set(s.cookies) <= names


def fill_login(page, site_key: str, envelope: dict[str, Any], user_id: str, next_url: str = "") -> str:
    """그 사이트의 로그인 화면을 열어 맡긴 아이디와 비밀번호를 채우고 보낸다. 결과를 한 낱말로 돌려준다.

    ok               로그인됐다
    challenge        보냈지만 사이트가 무엇인가를 더 묻는다(캡차, 2단계 인증, 새 기기 등록). 선생님이 직접 해야 한다
    bad_credentials  아이디나 비밀번호가 틀렸다고 한다
    unreadable       봉투를 열 수 없다(열쇠가 바뀌었다). 다시 맡겨야 한다
    no_form          로그인 칸을 찾지 못했다(사이트 화면이 바뀌었다)
    error            그 밖의 실패

    page 는 Playwright 의 페이지다. 이 함수를 부르는 쪽이 그 브라우저의 쓰기 관문을 열어 둔다(app/websession.py).
    예외를 밖으로 내지 않는다: 브라우저 도구의 오류 글에는 넣으려던 값이 실릴 수 있다.
    """
    s = _site(site_key)
    if s is None:
        return "error"
    try:
        if not s.is_login_page(page.url):
            page.goto(s.login_address(next_url or s.home), wait_until="domcontentloaded", timeout=25000)
        if _signed_in(page, s) and not s.is_login_page(page.url):
            return "ok"
        if not s.is_login_page(page.url):      # 비밀번호는 정해 둔 로그인 주소에만 넣는다
            return "no_form"
        try:
            page.wait_for_selector(s.pw_selector, state="visible", timeout=WAIT_FORM_MS)
        except Exception:  # noqa: BLE001
            return "challenge" if _text_len(page) > 0 else "no_form"
    except Exception as e:  # noqa: BLE001
        log.info("loginbox: could not open login page (%s)", type(e).__name__)
        return "error"
    try:
        login_id, pw = _unseal(envelope, site_key, user_id)
    except Exception:  # noqa: BLE001
        return "unreadable"
    try:
        page.fill(s.id_selector, login_id, timeout=5000)
        page.fill(s.pw_selector, pw, timeout=5000)
        # 화면을 읽는 코드(app/websession.py 의 관찰)가 이 칸의 값을 절대 읽지 않게 표시해 둔다. '비밀번호 보기' 단추로 칸의 종류가 바뀌어도 남는다.
        page.eval_on_selector(s.pw_selector, "e => e.setAttribute('data-td-secret', '1')")
        page.press(s.pw_selector, "Enter", timeout=5000)
    except Exception as e:  # noqa: BLE001
        log.info("loginbox: could not fill (%s)", type(e).__name__)      # 오류 글은 적지 않는다(값이 실릴 수 있다)
        return "error"
    finally:
        login_id = pw = ""      # noqa: F841
    bad = re.compile(s.bad_login)
    try:
        for i in range(WAIT_RESULT_SEC * 4):
            page.wait_for_timeout(250)
            if _signed_in(page, s) and not s.is_login_page(page.url):
                return "ok"
            if s.is_login_page(page.url) and bad.search(_visible_text(page)):
                _clear(page, s)
                return "bad_credentials"
            # 보낸 지 2초가 지났는데 로그인되지 않았고 비밀번호 칸도 사라졌다: 사이트가 다른 것을 묻고 있다(캡차, 추가 인증)
            if i >= 8 and _text_len(page) > 0 and not _pw_visible(page, s):
                return "challenge"
        return "challenge"
    except Exception as e:  # noqa: BLE001
        log.info("loginbox: lost the page after submit (%s)", type(e).__name__)
        return "error"


def _visible_text(page) -> str:
    try:
        return page.evaluate("() => document.body ? document.body.innerText.slice(0, 4000) : ''")
    except Exception:  # noqa: BLE001  (이동 중)
        return ""


def _text_len(page) -> int:
    return len(_visible_text(page))


def _pw_visible(page, s: Site) -> bool:
    try:
        return page.is_visible(s.pw_selector)
    except Exception:  # noqa: BLE001  (이동 중)
        return True


def _clear(page, s: Site) -> None:
    try:
        page.fill(s.pw_selector, "", timeout=1500)
    except Exception:  # noqa: BLE001
        pass
