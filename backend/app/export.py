"""뚝딱에서 만든 자료를 뚝딱이 내보낸 파일 그대로 내준다: PDF 와 한글 파일(.hwpx). 휴대폰에서 바로 받을 수 있게.

뚝딱 웹은 두 파일을 브라우저 안에서만 만든다(서버 기능이 없다). 그래서 이 서버의 Chromium 이 선생님의 뚝딱 로그인으로
뚝딱 웹의 자료 화면을 PC 크기로 열고, 내보내기 메뉴를 그대로 눌러 그 결과를 받아 온다. 이 파일은 문항을 그리지 않는다.
- PDF: 메뉴의 'PDF로 저장 · 인쇄'를 누르면 뚝딱이 인쇄 화면(표지, 머리말, 제본 여백)을 붙이고 window.print() 를 부른다.
  그 순간의 화면을 Chromium 이 PDF 로 찍는다. 선생님이 Chrome 인쇄 창에서 'PDF 로 저장'을 누른 것과 같은 길이다.
- 한글: 메뉴의 '한글 파일로 저장'을 누르면 뚝딱이 파일을 만들어 내려 준다. 그 파일을 그대로 받는다. 뚝딱은 변형문제만 한글 파일로 내보낸다.
- 표지, 정답지, 머리말 같은 모양은 뚝딱이 그 자료에 쓰는 설정을 따른다(저장된 설정, 없으면 뚝딱이 기억한 그 학교 폴더의 직전 설정).
  선생님이 이번 파일만 다르게 달라고 하면("해설지 빼고", "표지 넣어서") 뚝딱의 '디자인 설정' 스위치를 그 브라우저 안에서만 바꾼 뒤 내보낸다.
  쓰기를 막고 있으므로 뚝딱에 저장된 설정은 바뀌지 않는다.

선생님 계정으로 여는 브라우저라서, 화면을 여는 것만으로 선생님의 계정에 생기는 일을 모두 막는다(_Guard).
- 뚝딱 웹은 자료를 열기만 해도 '최근 자료' 표시, 화면 설정 저장, 홈 썸네일, 환영 크레딧 확인, 사용 기록(분석 이벤트)을 보낸다.
  서버가 대신 연 것이 선생님이 한 일로 남으면 안 되므로, 읽기 요청과 화면을 그리는 데 꼭 필요한 호출만 지나가게 한다.
- 로그인 갱신과 로그아웃 요청도 막고, 브라우저에는 접근 토큰만 준다(갱신 토큰은 주지 않는다).
  갱신 토큰은 한 번 쓰면 바뀌어서, 브라우저가 쓰면 이 서버가 보관한 것이 죽는다. 뚝딱 웹의 로그아웃은 선생님의 모든 기기를 끊는다.
여기서 누르는 버튼과 읽는 문구는 뚝딱 웹의 지금 모양이다(공개된 약속이 아니다). 뚝딱이 바꾸면 여기가 깨진다.
그 모양을 아래 '뚝딱 웹의 모양' 절에 모아 두고, tests/test_tukddak_contract.py 가 뚝딱 저장소의 지금 코드와 맞는지 확인한다.
만든 파일은 이 서버 프로세스에만 잠깐 둔다(받기 버튼을 누를 때마다 새로 만든다. 선생님이 뚝딱에서 고친 것이 그대로 담기게).
"""

from __future__ import annotations

import base64
import hashlib
import io
import json
import logging
import os
import re
import threading
import time
import zipfile
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Callable
from urllib.parse import parse_qs, quote, urlparse, urlsplit
from xml.etree import ElementTree

from . import auth, db, vault
from .browser import launch
from .config import settings
from .export_files import ExportFiles

log = logging.getLogger("uvicorn.error")

FORMATS: dict[str, dict[str, str]] = {
    "pdf": {"ext": "pdf", "mime": "application/pdf", "label": "PDF", "fallback": "tukddak.pdf"},
    "hwpx": {"ext": "hwpx", "mime": "application/hwp+zip", "label": "한글 파일", "fallback": "tukddak.hwpx"},
}
KEEP_SEC = 900                                                  # 만든 파일을 이 서버에 두는 시간
TOTAL_SEC = float(os.getenv("EXPORT_TIMEOUT_SEC", "90"))        # 한 번 내보내기의 끝. 이보다 길면 그만두고 말한다
TOKEN_MIN_SEC = 600                                             # 브라우저에 주는 접근 토큰이 적어도 이만큼은 남아 있어야 한다(그 안에 끝난다)
GATE_WAIT_SEC = 60
VIEWPORT = {"width": 1440, "height": 900}                       # 뚝딱 웹은 폭 768px 아래에서 자료 화면을 열지 않는다
_gate = threading.BoundedSemaphore(int(os.getenv("EXPORT_MAX_BROWSERS", "2")))      # 한 번에 띄우는 브라우저 수
_locks: dict[str, tuple[threading.Lock, int]] = {}
_locks_guard = threading.Lock()
_files = ExportFiles(KEEP_SEC)
_ID = re.compile(r"^[A-Za-z0-9_-]{1,64}$")


class ExportError(Exception):
    """파일을 받아 오지 못했다. code 는 까닭의 종류, 글은 선생님에게 그대로 보여 줄 말이다."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code


STATUS = {"NO_MATERIAL": 404, "GONE": 404, "EMPTY": 404, "DOWNLOAD_EXPIRED": 410, "UNSUPPORTED": 422, "LOGIN": 409, "BUSY": 503, "UNREACHABLE": 502, "WEB": 502, "TIMEOUT": 504}

# ---------------------------------------------------------------- 뚝딱 웹의 모양 (근거는 뚝딱 저장소 whip-up 의 파일)

SHEET_PATH = "/worksheet"                                   # src/App.tsx. ?project=<id>&sheet=<id>
LOGIN_PATH = "/login"                                       # 로그인이 통하지 않으면 여기로 보낸다
EXPORT_BUTTON = '[data-coachmark="export-button"]'          # src/pages/material/MaterialExportMenu.tsx
MENU_ITEM = {"pdf": "PDF로 저장", "hwpx": "한글 파일로 저장"}   # src/pages/material/materialHandsOn.ts 의 MATERIAL_UI_LABELS
PRINT_LAYER = ".material-print-layer"                       # src/pages/material/materialPrintStyle.ts 의 PRINT_LAYER_CLASS
PRINT_PAGE = "[data-print-page]"                            # src/pages/material/MaterialPrintLayer.tsx
TOAST = "[data-sonner-toast]"
TITLE_SEEN_KEY = "tukddak.sheetTitleEditSeen.v1"            # src/utils/sheetTitleEditSeen.ts. 처음 여는 자료는 제목이 편집 상태로 열린다. 그것을 끈다
GONE_TEXT = "삭제됐거나 주소가 잘못됐어요"                     # 없는 자료를 열었을 때의 안내(MaterialPage.tsx)
# 버튼을 눌렀을 때 뚝딱이 띄우는 안내(MaterialPage.tsx 의 handleExportPdf, handleExportHwpx 와 src/hooks/useHwpxExport.ts)
RETRY_TOASTS = ("미리보기를 준비하고 있어요", "아직 문제를 불러오는 중이에요")      # 아직 준비가 안 됐다. 조금 뒤에 다시 누른다
WAIT_TOASTS = ("페이지를 나누는 중이에요",)                                       # 끝나는 대로 뚝딱이 스스로 인쇄를 연다. 기다린다
FAIL_TOASTS: tuple[tuple[str, str, str], ...] = (
    ("내보낼 문제가 없어요", "EMPTY", "뚝딱의 이 자료에 내보낼 문제가 없어요."),
    ("내보내기를 지원하지 않아요", "UNSUPPORTED", ""),          # 워크북이 든 자료의 한글 파일. 뚝딱의 문장을 그대로 전한다
    ("내보내지 못했어요", "WEB", ""),                          # 아래 넷은 한글 파일을 만들다 실패했을 때(useHwpxExport.ts). 뚝딱의 문장을 그대로 전한다
    ("한글 템플릿을 불러오지 못했어요", "WEB", ""),
    ("파일을 만들지 못했어요", "WEB", ""),
    ("파일을 다운로드하지 못했어요", "WEB", ""),
)
DESIGN_BUTTON = "디자인 설정"                                # materialHandsOn.ts 의 MATERIAL_UI_LABELS.designSettings. 누르면 aside[aria-label="디자인 설정"] 이 열린다
LOADING = '[data-slot="skeleton"]'                           # 문항을 불러와 쪽을 나누는 동안의 자리 표시(src/components/ui/skeleton.tsx)
SETTINGS_FAILED = "설정을 확인하지 못해 변경 내용을 저장하지 않고 있어요."
SETTINGS_REFUSED = "뚝딱에 저장된 설정을 확인하지 못해 파일을 만들지 않았어요. 다시 받아 주세요."
SETTINGS_TIMEOUT = "뚝딱에 저장된 설정이 준비되지 않아 파일을 만들지 않았어요. 다시 받아 주세요."
COVER_SIGN_ROOT = "/storage/v1/object/sign/uploads/"
COVER_OBJECT = re.compile(r"covers/[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}\.[A-Za-z0-9]{1,12}")
PREVIEW = 'section[aria-label="자료 미리보기"]'
# 그 패널의 스위치(src/pages/material/FirstMaterialDesignPanel.tsx 의 ToggleLine: role=switch, aria-label 이 이름). 왼쪽이 이 앱에서 부르는 이름이다
SWITCHES = {"cover": "표지", "toc": "목차", "dividers": "간지", "answer_sheet": "정답지", "explanation_sheet": "해설지",
            "hwpx_endnotes": "한글 파일에서 정답을 미주로", "difficulty": "난이도", "type": "유형", "source": "출처", "glossary": "어휘 풀이",
            "header": "머리말", "footer": "바닥글", "page_numbers": "쪽수"}
SWITCHES["binding_margin"] = "제본용 여백"                      # 접혀 있는 '고급' 안에 있다
# 그 패널의 나머지 칸. 모두 이름(aria-label)으로 찾는다
TEXTS = {"cover_title": "표지 제목", "cover_subtitle": "표지 부제", "teacher_name": "선생님 이름", "cover_school": "표지 학교명",
         "header_left": "머리말 왼쪽", "header_right": "머리말 오른쪽", "footer_text": "바닥글 문구"}      # 글자 칸(input, textarea)
COVER_TEXTS, TWO_LINES, TEXT_MAX = ("cover_title", "cover_subtitle", "teacher_name", "cover_school"), ("cover_title", "cover_subtitle"), 60
NUMBERS = {"font_size": ("글자 크기", 8.0, 24.0, 0.5), "line_height": ("줄 간격", 1.0, 2.5, 0.05)}      # (이름, 최소, 최대, 눈금). '이름 줄이기/키우기' 단추로 움직인다
CHOICES = {"layout": (("단", "양식"), ("1단", "2단", "모의고사형", "교재형", "학교 시험형")),      # 하나를 고르는 칸: ((화면의 이름들), (고를 수 있는 값))
           "paper": (("용지",), ("A4", "B4")), "theme": (("테마 색",), ("블루", "흑백", "오렌지", "그린")),
           "cover_design": (("표지 디자인",), ("인물형", "그래픽형", "기본형")), "binding": (("제본 방식",), ("단면", "양면"))}
ADVANCED, ADVANCED_BUTTON = ("binding_margin", "binding"), "고급"
NEEDS_COVER = (*COVER_TEXTS, "cover_design")                 # 표지를 넣어야 패널에 나타나는 칸
# materialHwpxExport.ts maps content and typography, not the PDF design; the
# HWPX serializer fixes paper at A4 and normalizePrintSettings caps size at 14 pt.
PDF_ONLY = frozenset(("cover", "toc", "dividers", "header", "footer", "page_numbers", "binding_margin", "binding",
                      "paper", "theme", "header_left", "header_right", "footer_text", *NEEDS_COVER))
HWPX_FONT_MAX = 14.0
HWPX_LAYOUTS = ("1단", "2단")
HWPX_CONTENT_OPTIONS = ("answer_sheet", "explanation_sheet", "hwpx_endnotes")
HWPX_WORKBOOK = "워크북은 아직 한글(.hwpx) 내보내기를 지원하지 않아요. PDF 로 받아 주세요."     # materialHandsOn.ts 의 hwpxUnsupportedMessage
# 화면을 그리는 데 필요한, 읽기만 하는 호출. 여기에 없는 호출은 막는다(뚝딱이 새 호출을 넣으면 내보내기가 실패하고, 그때 로그에 막힌 호출이 남는다).
READ_RPC = {"count_workbook_items_by_sheet", "get_sheet_item_counts"}
READ_FN = {"credit-balance", "data-query"}

INIT_JS = """(() => {
  if (location.origin !== __ORIGIN__) return
  try {
    localStorage.setItem(__KEY__, __SESSION__)
    localStorage.setItem(__SEEN_KEY__, __SEEN__)
  } catch (e) {}
  // 뚝딱이 인쇄를 여는 순간을 잡는다. 인쇄 창은 띄우지 않고, 그때의 화면을 서버가 PDF 로 찍는다.
  window.__paPrint = 0
  window.__paHold = true
  window.print = () => { window.__paPrint += 1 }
  // PDF 로 찍는 동안 브라우저가 내는 '인쇄 끝' 신호를 뚝딱이 듣지 못하게 한다. 들으면 찍히기 전에 인쇄 화면을 걷는다.
  for (const type of ['beforeprint', 'afterprint']) {
    window.addEventListener(type, e => { if (window.__paHold && e.isTrusted) e.stopImmediatePropagation() }, true)
  }
  const add = MediaQueryList.prototype.addEventListener
  MediaQueryList.prototype.addEventListener = function (type, fn, opt) {
    if (type !== 'change' || this.media !== 'print' || typeof fn !== 'function') return add.call(this, type, fn, opt)
    return add.call(this, type, e => { if (!window.__paHold) fn.call(this, e) }, opt)
  }
})()"""

LAYER_READY_JS = """async ([layer, sel]) => {
  const root = document.querySelector(layer)
  if (!root) return 0
  if (document.fonts && document.fonts.ready) await document.fonts.ready
  await Promise.all([...root.querySelectorAll('img')].map(i => i.complete ? null : new Promise(r => { i.onload = i.onerror = r })))
  await new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)))
  return root.querySelectorAll(sel).length
}"""


def _claims(token: str) -> dict:
    try:
        body = token.split(".")[1]
        return json.loads(base64.urlsafe_b64decode(body + "=" * (-len(body) % 4)))
    except Exception:  # noqa: BLE001
        return {}


def _init_js(token: str, sheet_id: str, web: str, supabase_url: str) -> str:
    """뚝딱 웹(supabase-js)이 읽는 자리에 로그인 상태를 넣는다. 접근 토큰만 넣고, 갱신 토큰 자리에는 쓸 수 없는 값을 둔다."""
    c = _claims(token)
    exp = int(c.get("exp") or time.time() + 3600)
    user = {"id": str(c.get("sub") or ""), "aud": c.get("aud") or "authenticated", "role": c.get("role") or "authenticated",
            "email": c.get("email") or "", "phone": c.get("phone") or "", "app_metadata": c.get("app_metadata") or {},
            "user_metadata": c.get("user_metadata") or {}, "is_anonymous": bool(c.get("is_anonymous"))}
    session = {"access_token": token, "token_type": "bearer", "expires_in": max(exp - int(time.time()), 0), "expires_at": exp,
               "refresh_token": "kept-on-server", "user": user}
    key = f"sb-{(urlparse(supabase_url).hostname or '').split('.')[0]}-auth-token"      # supabase-js 의 기본 저장 이름
    js = INIT_JS
    for name, value in (("__ORIGIN__", web), ("__KEY__", key), ("__SESSION__", json.dumps(session)), ("__SEEN_KEY__", TITLE_SEEN_KEY),
                        ("__SEEN__", json.dumps([sheet_id]))):
        js = js.replace(name, json.dumps(value))
    return js


def _origin(url: str) -> str:
    u = urlparse(url)
    return f"{u.scheme}://{u.netloc}"


class _Guard:
    """브라우저에서 나가는 요청을 가린다. 뚝딱 웹의 파일과, 선생님의 자료를 읽는 호출만 지나간다."""

    def __init__(self, web: str, supabase_url: str) -> None:
        self.web, self.api = _origin(web), _origin(supabase_url)
        self.blocked: list[str] = []

    def allows(self, method: str, url: str) -> bool:
        u = urlsplit(url)
        if u.scheme in ("data", "blob", "about"):
            return True
        origin, path, read = f"{u.scheme}://{u.netloc}", u.path, method in ("GET", "HEAD", "OPTIONS")
        if origin == self.api:      # 뚝딱 웹과 API 가 같은 주소인 경우(흉내 서버)에도 API 규칙을 먼저 본다
            if path.startswith("/auth/v1/"):
                return method in ("GET", "OPTIONS") and path == "/auth/v1/user"      # 갱신(/token)과 로그아웃(/logout)은 막는다
            if path.startswith("/rest/v1/rpc/"):
                return method in ("POST", "OPTIONS") and path.removeprefix("/rest/v1/rpc/") in READ_RPC
            if path.startswith("/functions/v1/"):
                return method in ("POST", "OPTIONS") and path.removeprefix("/functions/v1/") in READ_FN               # 사용 기록(track-event) 등은 막는다
            if method == "POST" and path.startswith(COVER_SIGN_ROOT):
                # This single-object operation issues a read URL; uploads and bulk signing are not allowed.
                return bool(COVER_OBJECT.fullmatch(path[len(COVER_SIGN_ROOT):]))
            if path.startswith(("/rest/v1/", "/storage/v1/")):
                return read                                             # 표와 저장소는 읽기만
        if origin == self.web:
            return read
        return False                                                    # 그 밖의 곳(분석 도구 등)으로는 나가지 않는다

    def install(self, context: Any) -> None:
        """Install both routes before creating any page."""
        context.route("**/*", self)
        context.route_web_socket("**/*", self._block_socket)

    def _deny(self, method: str, url: str) -> None:
        u = urlparse(url)
        self.blocked.append(f"{method} {u.netloc}{u.path}")

    def _block_socket(self, socket: Any) -> None:
        self._deny("WEBSOCKET", socket.url)
        socket.close(code=1008, reason="Export browser does not use WebSockets")

    def __call__(self, route: Any) -> None:
        req = route.request
        try:
            if not self.allows(req.method, req.url):
                self._deny(req.method, req.url)
                route.abort()
                return
            if urlparse(req.url).scheme in ("data", "blob", "about"):
                route.continue_()  # Local browser URLs have no network redirect.
                return
            # Chromium does not route redirect hops. Fetch one permitted hop
            # and refuse redirects before handing any response to the browser.
            response = route.fetch(max_redirects=0, timeout=15_000)
            try:
                if 300 <= response.status < 400 and response.status != 304:
                    self._deny("REDIRECT", req.url)
                    route.abort()
                    return
                route.fulfill(response=response)
            finally:
                response.dispose()
        except Exception:  # noqa: BLE001  (including routes closed by the browser deadline)
            try:
                route.abort()
            except Exception:  # noqa: BLE001  (already fulfilled/closed)
                pass


def _toasts(page: Any) -> list[str]:
    try:
        return [t.strip() for t in page.locator(TOAST).all_inner_texts()]
    except Exception:  # noqa: BLE001
        return []


def _press(page: Any, fmt: str) -> bool:
    """내보내기 메뉴를 새로 열고 항목을 누른다. 눌렀으면 True. 닫히는 중인 메뉴의 항목을 누르면 헛클릭이 되므로, 완전히 닫힌 뒤에 연다."""
    items = page.get_by_role("menuitem")
    try:
        if items.count():
            page.keyboard.press("Escape")
            items.first.wait_for(state="hidden", timeout=2000)
        page.locator(EXPORT_BUTTON).click(timeout=4000)
        item = page.get_by_role("menuitem", name=re.compile(re.escape(MENU_ITEM[fmt]))).first
        item.wait_for(state="visible", timeout=3000)
        item.click(timeout=3000)
        items.first.wait_for(state="hidden", timeout=2000)
        return True
    except Exception:  # noqa: BLE001  (메뉴가 열리지 않았다. 닫고 다시 한다)
        try:
            page.keyboard.press("Escape")
        except Exception:  # noqa: BLE001
            pass
        return False


def _refusals(texts: list[str]) -> int:
    return sum(1 for t in texts if any(w in t for w in RETRY_TOASTS))


def _export(page: Any, fmt: str, done: Callable[[], bool], deadline: float, quiet: float) -> None:
    """항목을 누르고 뚝딱이 일을 마칠 때까지 기다린다. 아직 준비가 안 됐다는 안내가 새로 뜨면 조금 뒤에 다시 누른다.
    받아들여진 뒤에는 다시 누르지 않는다(뚝딱이 파일을 만드는 몇 초 동안은 아무 안내가 없다). quiet 초 동안 아무 일이 없을 때만 다시 눌러 본다."""
    while time.monotonic() < deadline:
        before = _refusals(_toasts(page))      # 앞서 뜬 안내는 몇 초 남아 있다. 새로 뜬 것만 센다
        pressed = _press(page, fmt)
        again, refused = time.monotonic() + (quiet if pressed else 1), False
        while time.monotonic() < min(again, deadline):
            if done():
                return
            texts = _toasts(page)
            for text in texts:
                for needle, code, message in FAIL_TOASTS:
                    if needle in text:
                        raise ExportError(code, message or text.split("\n")[0])
            if page.get_by_text(GONE_TEXT).count():
                raise ExportError("GONE", "뚝딱에서 이 자료를 찾지 못했어요. 뚝딱에서 지웠다면 받을 수 없어요.")
            if any(w in t for t in texts for w in WAIT_TOASTS):
                again = deadline
            elif not refused and _refusals(texts) > before:
                again, refused = min(again, time.monotonic() + 1.0), True
            page.wait_for_timeout(150)
    raise ExportError("TIMEOUT", "뚝딱이 파일을 만드는 데 너무 오래 걸려서 그만뒀어요. 잠시 뒤에 다시 받아 주세요.")


def label(key: str) -> str:
    """그 설정을 선생님에게 부르는 이름(뚝딱 화면의 이름)."""
    return SWITCHES.get(key) or TEXTS.get(key) or (NUMBERS[key][0] if key in NUMBERS else CHOICES[key][0][0])


def known(key: str) -> bool:
    return key in SWITCHES or key in TEXTS or key in NUMBERS or key in CHOICES


def options_from(raw: Any) -> dict[str, Any]:
    """이번 파일에만 다르게 할 설정. 요청 본문과 도구 인자에서 정규화할 수 있는 값만 남긴다."""
    out: dict[str, Any] = {}
    get = (lambda k: raw.get(k)) if raw is not None else (lambda k: None)
    for key in SWITCHES:
        v = get(key)
        if isinstance(v, str):
            v = {"1": True, "true": True, "0": False, "false": False}.get(v.lower())
        if isinstance(v, bool):
            out[key] = v
    for key, (_, allowed) in CHOICES.items():
        v = get(key)
        if isinstance(v, str) and v.strip() in allowed:
            out[key] = v.strip()
    for key, (_, low, high, step) in NUMBERS.items():
        v = get(key)
        try:
            n = float(v) if v is not None and not isinstance(v, bool) else None
        except (TypeError, ValueError):
            n = None
        if n is not None and low <= n <= high:
            out[key] = round(round(n / step) * step, 2)      # 뚝딱의 단추가 움직이는 눈금에 맞춘다
    for key in TEXTS:
        v = get(key)
        if isinstance(v, str):
            lines = [line.strip()[:TEXT_MAX] for line in v.replace("\r", "").split("\n")][: 2 if key in TWO_LINES else 1]
            out[key] = "\n".join(lines)
    return out


def validate_options(fmt: str, raw: Any) -> dict[str, Any]:
    """정규화하면서, 요청했지만 실제 파일에 반영되지 않는 옵션은 거절한다."""
    if fmt not in FORMATS:
        raise ExportError("UNSUPPORTED", "PDF 와 한글 파일(.hwpx)로만 받을 수 있어요.")
    raw = {} if raw is None else raw
    if not isinstance(raw, dict):
        raise ExportError("UNSUPPORTED", "파일 설정은 이름과 값으로 보내 주세요.")
    options = options_from(raw)
    if any(not known(k) for k in raw):
        raise ExportError("UNSUPPORTED", "알 수 없는 파일 설정이 있어요.")
    invalid = [label(k) for k, v in raw.items() if v is not None and k not in options]
    if invalid:
        high = 14 if fmt == "hwpx" else 24
        raise ExportError("UNSUPPORTED",
                          f"뚝딱이 받지 않는 값이에요: {', '.join(invalid)}. "
                          f"글자 크기는 8~{high}pt(0.5 단위), 줄 간격은 1.0~2.5로 골라 주세요.")
    if fmt == "hwpx":
        unsupported = [label(k) for k in options if k in PDF_ONLY]
        if unsupported:
            detail = "한글 파일의 용지는 A4로 고정돼 있어요. " if "paper" in options else ""
            raise ExportError("UNSUPPORTED",
                              f"한글 파일에는 {', '.join(unsupported)} 설정을 반영할 수 없어요. {detail}PDF로 받아 주세요.")
        if "font_size" in options and float(raw["font_size"]) > HWPX_FONT_MAX:
            raise ExportError("UNSUPPORTED", f"한글 파일의 글자 크기는 8~{HWPX_FONT_MAX:g}pt로 골라 주세요.")
        if "layout" in options and options["layout"] not in HWPX_LAYOUTS:
            raise ExportError("UNSUPPORTED", "한글 파일의 판형은 1단 또는 2단을 골라 주세요.")
        _confirm_hwpx_options(options)
    elif "hwpx_endnotes" in options:
        raise ExportError("UNSUPPORTED", "정답·해설 미주는 한글 파일에서만 설정할 수 있어요.")
    return options


def _confirm_hwpx_options(options: dict[str, Any], *, check_endnotes: bool = True) -> None:
    # materialHwpxExport.ts builds a separate answer section, but
    # mergeExportPages drops it if includeAnswers is false; endnotes bypass it.
    answer = options.get("answer_sheet")
    explanation = options.get("explanation_sheet")
    endnotes = options.get("hwpx_endnotes")
    if explanation is True and answer is False and endnotes is False:
        raise ExportError("UNSUPPORTED", "한글 파일에 해설을 넣으려면 정답지나 정답·해설 미주를 켜 주세요.")
    if check_endnotes and endnotes is True and answer is False and explanation is False:
        raise ExportError("UNSUPPORTED", "한글 파일의 미주에 넣을 정답지나 해설지를 켜 주세요.")


def describe(options: dict[str, Any]) -> str:
    """ "표지 넣고 · 해설지 빼고 · 2단 · 글자 크기 11 · 표지 제목 '기말 대비'" """
    parts = [f"{SWITCHES[k]} {'넣고' if v else '빼고'}" for k, v in options.items() if k in SWITCHES]
    parts += [str(v) if k in ("layout", "paper") else f"{CHOICES[k][0][0]} {v}" for k, v in options.items() if k in CHOICES]
    parts += [f"{NUMBERS[k][0]} {v:g}" for k, v in options.items() if k in NUMBERS]
    parts += [f"{TEXTS[k]} '{' / '.join(str(v).splitlines())}'" if v else f"{TEXTS[k]} 비우고" for k, v in options.items() if k in TEXTS]
    return " · ".join(parts)


def _control(page: Any, key: str) -> tuple[str, Any]:
    """그 설정을 다루는 화면의 칸. (종류, 찾은 것). 이 자료의 패널에 없으면 찾은 것이 None."""
    panel = page.locator(f'aside[aria-label="{DESIGN_BUTTON}"]')
    if key in SWITCHES:
        found = panel.get_by_role("switch", name=SWITCHES[key], exact=True)
        return "switch", found.first if found.count() else None
    if key in TEXTS:
        found = panel.get_by_role("textbox", name=TEXTS[key], exact=True)
        return "text", found.first if found.count() else None
    if key in NUMBERS:
        found = panel.get_by_role("button", name=f"{NUMBERS[key][0]} 키우기", exact=True)
        return "number", found.first if found.count() else None
    for label in CHOICES[key][0]:
        for role in ("combobox", "radiogroup"):
            found = panel.get_by_role(role, name=label, exact=True)
            if found.count():
                return role, found.first
    return "radiogroup", None


def _states(page: Any, options: dict[str, Any]) -> dict[str, Any]:
    """지금 화면의 설정값. 그 칸이 이 자료에 없으면 None."""
    out: dict[str, Any] = {}
    for key in options:
        kind, c = _control(page, key)
        if c is None:
            out[key] = None
        elif kind == "switch":
            out[key] = {"true": True, "false": False}.get(c.get_attribute("aria-checked"))
        elif kind == "text":
            out[key] = c.input_value()
        elif kind == "number":      # 단추 사이에 적힌 숫자
            out[key] = round(float(c.locator("xpath=preceding-sibling::span[1]").inner_text().strip()), 2)
        elif kind == "combobox":
            out[key] = c.inner_text().strip()
        else:
            on = c.locator('[role="radio"][aria-checked="true"]')
            out[key] = (on.first.get_attribute("aria-label") or on.first.inner_text()).strip() if on.count() else ""
    return out


def _set(page: Any, key: str, now: Any, want: Any) -> None:
    kind, c = _control(page, key)
    name = label(key)
    if kind in ("switch", "text") and c.is_disabled():
        raise ExportError("UNSUPPORTED", f"뚝딱에서 이 자료의 '{name}'은(는) 지금 바꿀 수 없게 돼 있어요.")
    if kind == "switch":
        c.click(timeout=3000)
    elif kind == "text":
        c.fill(want, timeout=3000)
    elif kind == "number":
        step = NUMBERS[key][3]
        clicks = round((want - now) / step)
        button = c if clicks > 0 else page.locator(f'aside[aria-label="{DESIGN_BUTTON}"]').get_by_role("button", name=f"{name} 줄이기", exact=True).first
        for _ in range(abs(clicks)):
            button.click(timeout=3000)
    elif kind == "combobox":
        c.click(timeout=3000)
        page.get_by_role("option", name=want, exact=True).first.click(timeout=3000)
    else:
        item = c.get_by_role("radio", name=want, exact=True)
        if not item.count():
            raise ExportError("UNSUPPORTED", f"뚝딱의 이 자료에서는 {name}을(를) '{want}'(으)로 할 수 없어요.")
        item.first.click(timeout=3000)


def _hwpx_switch_steps(saved: dict[str, bool], requested: dict[str, bool]) -> list[tuple[str, bool]]:
    """Enable content, change endnotes while the switch is active, then disable content."""
    answer, explanation, notes = HWPX_CONTENT_OPTIONS
    target = {**saved, **requested}
    content = (answer, explanation)
    enable = [(key, True) for key in content if target[key] and not saved[key]]
    disable = [(key, False) for key in content if saved[key] and not target[key]]
    if target[notes] == saved[notes]:
        return enable + disable
    if not (saved[answer] or saved[explanation] or enable):
        # A dormant, checked switch is still disabled. Enable an answer
        # section only in the disposable browser, turn notes off, and restore.
        enable.append((answer, True))
        disable.append((answer, False))
    return enable + [(notes, target[notes])] + disable


def _apply(page: Any, options: dict[str, Any], deadline: float) -> None:
    """뚝딱의 '디자인 설정' 패널에서 스위치, 고르는 칸, 숫자, 글자 칸을 원하는 값으로 맞춘다.
    문항과 저장된 설정을 다 불러온 뒤에 한다(먼저 바꾸면 뒤늦게 온 저장값이 덮는다). 스위치부터 맞춘다(표지를 넣어야 표지 제목 칸이 생긴다)."""
    while page.locator(LOADING).count():
        if time.monotonic() > deadline:
            raise ExportError("TIMEOUT", "뚝딱이 문항을 불러오는 데 너무 오래 걸려서 그만뒀어요. 잠시 뒤에 다시 받아 주세요.")
        page.wait_for_timeout(200)
    panel = page.locator(f'aside[aria-label="{DESIGN_BUTTON}"]')
    if not panel.count():
        page.get_by_role("button", name=DESIGN_BUTTON).first.click(timeout=5000)
        panel.wait_for(state="visible", timeout=5000)
    order = [k for group in (SWITCHES, CHOICES, NUMBERS, TEXTS) for k in group if k in options]
    hwpx_switches = {key: options[key] for key in HWPX_CONTENT_OPTIONS if key in options} if "hwpx_endnotes" in options else {}
    if hwpx_switches:
        order = [key for key in order if key not in hwpx_switches]
    for _ in range(4):      # 바꾼 뒤 잠깐 두고 다시 본다. 뒤늦게 온 값이 되돌렸으면 한 번 더 맞춘다
        if hwpx_switches:
            saved = _states(page, dict.fromkeys(HWPX_CONTENT_OPTIONS))
            if any(not isinstance(value, bool) for value in saved.values()):
                raise ExportError("WEB", "뚝딱의 정답지·해설지·미주 설정을 확인하지 못해 한글 파일을 만들지 않았어요.")
            for key, want in _hwpx_switch_steps(saved, hwpx_switches):
                _set(page, key, not want, want)
                page.wait_for_timeout(150)
        for key in order:
            now = _states(page, {key: options[key]})[key]
            if now is None and key in ADVANCED:      # 접혀 있는 '고급' 안의 칸
                more = panel.get_by_role("button", name=ADVANCED_BUTTON, exact=True)
                if more.count():
                    more.first.click(timeout=3000)
                    now = _states(page, {key: options[key]})[key]
            if now is None:
                raise ExportError("UNSUPPORTED", f"뚝딱의 이 자료에는 지금 '{label(key)}' 설정이 없어서 그렇게 내보낼 수 없어요"
                                                 + ("(표지를 넣어야 바꿀 수 있어요)." if key in NEEDS_COVER else "."))
            if now != options[key]:
                _set(page, key, now, options[key])
                page.wait_for_timeout(150)
        page.wait_for_timeout(500)
        if _states(page, options) == options:
            return
    raise ExportError("WEB", "뚝딱의 설정을 바꾸지 못했어요. 잠시 뒤에 다시 받아 주세요.")


def _confirm(page: Any, options: dict[str, Any]) -> None:
    """파일이 만들어진 순간에도 설정이 원하는 값이었는지 본다. 아니면 그 파일을 내주지 않는다(부탁과 다른 모양의 파일이 나가지 않게)."""
    if options and _states(page, options) != options:
        raise ExportError("WEB", "뚝딱의 설정이 바뀌지 않은 채로 파일이 만들어져서 내주지 않았어요. 다시 받아 주세요.")


class _MaterialReadiness:
    """Observe editor reads and denied autosaves, which only run once design hydration commits.

    The toolbar and loading skeleton only report material/items readiness. Never let
    those be the only signal for design, especially the answer/explanation visibility.
    """

    def __init__(self, api: str, project: str, sheet: str, user: str) -> None:
        self.api, self.project, self.sheet, self.user = _origin(api), project, sheet, user
        self.project_ready = self.prefs_ready = self.sheet_ready = self.failed = False
        self.inheriting = self.inherited = False
        self.saved: dict | None = None
        self.initialized: dict | None = None
        self.save_revision = 0

    def _read_kind(self, request: Any) -> str | None:
        u = urlparse(request.url)
        if _origin(request.url) != self.api or request.method != "GET":
            return None
        q = parse_qs(u.query)
        select = (q.get("select", [""])[0]).replace(" ", "")
        if u.path == "/rest/v1/worksheet_sheets" and select == "material_settings":
            if q.get("id") == [f"eq.{self.sheet}"]:
                return "sheet"
            if q.get("id") == [f"neq.{self.sheet}"] and q.get("project_id") == [f"eq.{self.project}"]:
                return "inherit"
        if u.path == "/rest/v1/projects" and q.get("id") == [f"eq.{self.project}"] and "school_id" in select.split(","):
            return "project"
        if u.path == "/rest/v1/user_preferences" and q.get("user_id") == [f"eq.{self.user}"] and select == "key,value":
            return "prefs"
        return None

    def requested(self, request: Any) -> None:
        if self._read_kind(request) == "inherit":
            self.inheriting = True
            # If boot timed out, the editor may have already ignored real remembered settings.
            if not self.prefs_ready:
                self.failed = True
        if request.method != "PATCH" or _origin(request.url) != self.api:
            return
        u = urlparse(request.url)
        if u.path != "/rest/v1/worksheet_sheets":
            return
        q = parse_qs(u.query)
        # The first-material seed write also PATCHes settings but only those still NULL.
        # It is always blocked and is not evidence that inheritance finished.
        if q.get("id") != [f"eq.{self.sheet}"] or q.get("material_settings"):
            return
        try:
            data = request.post_data_json
        except (ValueError, TypeError):
            return
        if isinstance(data, dict) and isinstance(data.get("material_settings"), dict):
            self.initialized = data["material_settings"]
            self.save_revision += 1

    def request_failed(self, request: Any) -> None:
        if self._read_kind(request):
            self.failed = True

    def finished(self, request: Any) -> None:
        which = self._read_kind(request)
        if which is None:
            return
        try:
            response = request.response()
            if response is None or not response.ok:
                self.failed = True
                return
            data = response.json()
            if which == "prefs":
                if not isinstance(data, list):
                    self.failed = True
                elif len(data) < 500:  # userPrefs fetchAllRows reads successive 500-row pages
                    self.prefs_ready = True
                return
            row = (data[0] if data else None) if isinstance(data, list) else data
            if which == "inherit":
                self.inherited = True
            elif which == "project":
                self.project_ready = isinstance(row, dict) and row.get("id") == self.project
                self.failed |= not self.project_ready
            elif isinstance(row, dict) and "material_settings" in row:
                saved = row["material_settings"]
                self.sheet_ready = True
                self.saved = saved if isinstance(saved, dict) else None
            else:
                self.failed = True
        except (TypeError, ValueError):
            self.failed = True

    def view(self, fmt: str) -> dict | None:
        if not self.sheet_ready or not self.project_ready:
            return None
        snapshot = self.saved
        if snapshot is None:
            if not self.prefs_ready or (self.inheriting and not self.inherited):
                return None
            snapshot = self.initialized
        if snapshot is None:
            return None
        value = snapshot.get("view")
        keys = ("showAnswerSheet", "showExplanationSheet", "hwpxAnswerEndnotes") if fmt == "hwpx" else (
            "showAnswerSheet", "showExplanationSheet", "coverEnabled", "coverTemplate", "coverPhotoPath")
        return {key: value[key] for key in keys if isinstance(value, dict) and key in value}


def _open_design(page: Any) -> None:
    panel = page.locator(f'aside[aria-label="{DESIGN_BUTTON}"]')
    if not panel.count():
        page.get_by_role("button", name=DESIGN_BUTTON).first.click(timeout=5000)
        panel.wait_for(state="visible", timeout=5000)


def _expected_hwpx_content(page: Any, options: dict[str, Any]) -> dict[str, Any]:
    requested = {key: options[key] for key in HWPX_CONTENT_OPTIONS if key in options}
    if not requested:
        return {}
    _open_design(page)
    saved = _states(page, dict.fromkeys(HWPX_CONTENT_OPTIONS))
    if any(not isinstance(saved[key], bool) for key in HWPX_CONTENT_OPTIONS):
        raise ExportError("WEB", "뚝딱의 정답지·해설지·미주 설정을 확인하지 못해 한글 파일을 만들지 않았어요.")
    # Keep any setting the teacher didn't ask to change. The renderer omits
    # explanations without an answer section or endnotes even when the switch is still on.
    expected = {**saved, **requested}
    _confirm_hwpx_options(expected, check_endnotes=requested.get("hwpx_endnotes") is True)
    return expected


def _check_settings_read(page: Any, readiness: _MaterialReadiness) -> None:
    if readiness.failed or page.get_by_role("alert").get_by_text(SETTINGS_FAILED, exact=True).count():
        raise ExportError("WEB", SETTINGS_REFUSED)


def _await_header_save(page: Any, readiness: _MaterialReadiness, enabled: bool, deadline: float) -> dict:
    after = readiness.save_revision
    while time.monotonic() < deadline:
        _check_settings_read(page, readiness)
        actual = _states(page, {"header": enabled})["header"]
        snapshot = readiness.initialized
        if actual is enabled and readiness.save_revision > after and isinstance(snapshot, dict):
            view = snapshot.get("view")
            if isinstance(view, dict) and view.get("headerEnabled") is enabled:
                return {**snapshot, "view": {k: v for k, v in view.items() if k != "headerEnabled"}}
        if isinstance(actual, bool) and actual is not enabled:
            _set(page, "header", actual, enabled)
        page.wait_for_timeout(100)
    raise ExportError("TIMEOUT", SETTINGS_TIMEOUT)


def _confirm_saved_design(page: Any, readiness: _MaterialReadiness, deadline: float) -> None:
    # Existing sheets skip the automatic save on load. Toggle an independent
    # switch in this disposable browser and watch the normal autosave attempt:
    # the upstream editor does not dispatch it while settings are unresolved.
    # The guard denies every PATCH, including the revert; no export occurs
    # between these actions. Never derive the original from an unready UI.
    raw = (readiness.saved or {}).get("view")
    header = raw.get("headerEnabled") if isinstance(raw, dict) else None
    original = header if isinstance(header, bool) else True  # upstream schema default
    _open_design(page)
    probe = _await_header_save(page, readiness, not original, deadline)
    restored = _await_header_save(page, readiness, original, deadline)
    if probe != restored:
        raise ExportError("WEB", SETTINGS_REFUSED)


def _ready_settings(page: Any, readiness: _MaterialReadiness, fmt: str, deadline: float, mock: bool = False) -> dict:
    while time.monotonic() < deadline:
        _check_settings_read(page, readiness)
        view = readiness.view(fmt)
        if view is not None and not page.locator(LOADING).count():
            # Check that the editor committed the resolved settings, rather than just
            # fetching them. Do not assume the render follows the network response.
            expected = {key: view[field] for key, field in (
                ("answer_sheet", "showAnswerSheet"), ("explanation_sheet", "showExplanationSheet"),
                ("hwpx_endnotes", "hwpxAnswerEndnotes"), ("cover", "coverEnabled"),
            ) if isinstance(view.get(field), bool)}
            if expected.get("cover") and (design := {"photo": "인물형", "graphic": "그래픽형", "basic": "기본형"}.get(view.get("coverTemplate"))):
                expected["cover_design"] = design
            if expected:
                _open_design(page)
            now = _states(page, expected)
            # 동형모의고사 문제지에는 표지 칸이 없다(뚝딱 웹 FirstMaterialDesignPanel 이 sheet.type 이 mock 이면 '표지 · 목차 · 간지'를 숨긴다).
            # 정답지와 해설지 스위치가 저장된 값대로 떠 있는데 표지 스위치만 없으면, 패널이 덜 뜬 것이 아니라 그 칸이 없는 자료다. 표지는 견주지 않는다.
            # 동형모의고사에만 그렇게 한다. 다른 자료에서 표지 칸이 안 보이면 예전처럼 기다린다.
            rest = {k: v for k, v in expected.items() if k not in ("cover", "cover_design")}
            if mock and "cover" in expected and now.get("cover") is None and rest and all(now.get(k) == v for k, v in rest.items()):
                expected, now = rest, {k: now[k] for k in rest}
                view = {**view, "coverEnabled": False, "coverPhotoPath": None}      # 표지가 없는 자료다. 물려받은 표지 사진도 기다리지 않는다
            if now == expected:
                if readiness.saved is not None:
                    _confirm_saved_design(page, readiness, deadline)
                _check_settings_read(page, readiness)
                _confirm(page, expected)
                return view
        page.wait_for_timeout(100)
    raise ExportError("TIMEOUT", SETTINGS_TIMEOUT)


PHOTO_READY_JS = """([root, origin, path]) => {
  const node = document.querySelector(root)
  return node && [...node.querySelectorAll('img')].some(img => {
    if (!img.currentSrc) return false
    const url = new URL(img.currentSrc)
    return url.origin === origin && url.pathname === path && url.searchParams.has('token')
      && img.complete && img.naturalWidth > 0 && img.naturalHeight > 0 && img.style.position === 'absolute'
  })
}"""


def _cover_photo(page: Any, view: dict) -> str | None:
    photo = view.get("coverPhotoPath")
    if not photo:
        return None
    _open_design(page)
    enabled = _states(page, {"cover": True})["cover"]
    if enabled is False:
        return None
    design = _states(page, {"cover_design": "인물형"})["cover_design"]
    if enabled and design:
        if design != "인물형":
            return None
        if isinstance(photo, str) and COVER_OBJECT.fullmatch(photo):
            return COVER_SIGN_ROOT + photo
    raise ExportError("WEB", "뚝딱에 저장된 표지 사진을 확인하지 못해 PDF 를 만들지 않았어요.")


def _wait_photo(page: Any, api: str, photo: str, root: str, deadline: float) -> None:
    photo_deadline = min(deadline, time.monotonic() + 10)
    while time.monotonic() < photo_deadline:
        if page.evaluate(PHOTO_READY_JS, [root, _origin(api), photo]):
            return
        page.wait_for_timeout(100)
    raise ExportError("WEB", "뚝딱에 저장된 표지 사진을 불러오지 못해 PDF 를 만들지 않았어요.")


def check_hwpx(data: bytes) -> dict:
    """받은 것이 열리는 한글 파일인지 본다: 압축 구조와, 안에 든 문서(XML)가 온전한지. 문단 수를 돌려준다."""
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            if z.testzip() is not None:
                raise ValueError("압축이 깨졌다")
            names = z.namelist()
            sections = sorted(n for n in names if re.fullmatch(r"Contents/section\d+\.xml", n))
            if not names or names[0] != "mimetype" or not z.read("mimetype").startswith(b"application/hwp+zip"):
                raise ValueError("한글 파일 표시(mimetype)가 없다")
            if not sections or not {"Contents/content.hpf", "Contents/header.xml"} <= set(names):
                raise ValueError("문서 본문이 없다")
            paragraphs = 0
            for n in ("Contents/content.hpf", "Contents/header.xml", *sections):
                root = ElementTree.fromstring(z.read(n))
                if n in sections:
                    paragraphs += sum(1 for e in root.iter() if e.tag.endswith("}p"))
            if not paragraphs:
                raise ValueError("본문이 비어 있다")
            return {"sections": len(sections), "paragraphs": paragraphs, "files": len(names)}
    except (zipfile.BadZipFile, KeyError, ValueError, ElementTree.ParseError) as e:
        raise ExportError("WEB", "뚝딱이 내준 한글 파일이 온전하지 않아요. 잠시 뒤에 다시 받아 주세요.") from e


def _run_browser(url: str, sheet_id: str, token: str, fmt: str, step: Callable[[str], None], options: dict[str, Any] | None = None,
                 mock: bool = False) -> dict:
    """뚝딱 웹의 자료 화면을 열어 (부탁이 있으면 설정 스위치를 맞추고) 내보내기를 누르고 파일을 받아 온다. {data, name, pages}."""
    options = options or {}
    from playwright.sync_api import Error as PWError
    from playwright.sync_api import TimeoutError as PWTimeout
    from playwright.sync_api import sync_playwright

    web, api = settings.tukddak_web_url, auth.cfg.supabase_url
    guard = _Guard(web, api)
    project_id = parse_qs(urlparse(url).query).get("project", [""])[0]
    readiness = _MaterialReadiness(api, project_id, sheet_id, str(_claims(token).get("sub") or ""))
    deadline = time.monotonic() + TOTAL_SEC
    try:
        with sync_playwright() as p:
            b = launch(p)
            try:
                ctx = b.new_context(viewport=VIEWPORT, locale="ko-KR", timezone_id="Asia/Seoul", accept_downloads=True, service_workers="block")
                ctx.add_init_script(_init_js(token, sheet_id, _origin(web), api))
                guard.install(ctx)
                page = ctx.new_page()
                page.on("request", readiness.requested)
                page.on("requestfinished", readiness.finished)
                page.on("requestfailed", readiness.request_failed)
                downloads: list[Any] = []
                page.on("download", lambda d: downloads.append(d))
                step("뚝딱 여는 중")
                page.goto(url, wait_until="domcontentloaded", timeout=40000)
                button = page.locator(EXPORT_BUTTON)
                while True:      # 자료 화면이 뜰 때까지. 로그인이 통하지 않으면 뚝딱이 로그인 화면으로 보낸다
                    try:
                        button.wait_for(state="visible", timeout=700)
                        break
                    except PWTimeout:
                        pass
                    if urlparse(page.url).path.startswith(LOGIN_PATH):
                        raise ExportError("LOGIN", login_message())
                    if time.monotonic() > deadline - TOTAL_SEC / 2:
                        raise ExportError("WEB", "뚝딱의 자료 화면이 열리지 않았어요. 잠시 뒤에 다시 받아 주세요.")
                step("문항 불러오는 중")
                resolved = _ready_settings(page, readiness, fmt, deadline, mock)
                hwpx_content = _expected_hwpx_content(page, options) if fmt == "hwpx" else {}
                if options:
                    step("설정 바꾸는 중")
                    _apply(page, options, deadline)
                if fmt == "pdf":
                    photo = _cover_photo(page, resolved)
                    if photo:
                        _wait_photo(page, api, photo, PREVIEW, deadline)
                    _export(page, fmt, lambda: page.evaluate("window.__paPrint > 0"), deadline, quiet=5)
                    step("PDF 로 찍는 중")
                    pages = page.evaluate(LAYER_READY_JS, [PRINT_LAYER, PRINT_PAGE])
                    if not pages:
                        raise ExportError("WEB", "뚝딱의 인쇄 화면이 뜨지 않았어요. 잠시 뒤에 다시 받아 주세요.")
                    if photo:
                        _wait_photo(page, api, photo, f"{PRINT_LAYER} {PRINT_PAGE}", deadline)
                    _confirm(page, options)
                    data = page.pdf(prefer_css_page_size=True)      # 용지와 여백은 뚝딱의 인쇄 화면이 정한 대로(@page)
                    page.evaluate("window.__paHold = false; window.dispatchEvent(new Event('afterprint'))")
                    if not data.startswith(b"%PDF"):
                        raise ExportError("WEB", "PDF 가 온전하지 않아요. 잠시 뒤에 다시 받아 주세요.")
                    return {"data": data, "name": None, "pages": int(pages)}
                _confirm(page, hwpx_content)
                step("한글 파일 만드는 중")
                _export(page, fmt, lambda: bool(downloads), deadline, quiet=30)
                got = downloads[0]
                data = Path(got.path()).read_bytes()
                _confirm(page, {**options, **hwpx_content})
                check_hwpx(data)
                return {"data": data, "name": got.suggested_filename, "pages": None}
            finally:
                b.close()
    except ExportError as e:
        log.info("export %s refused: %s (blocked %d: %s)", fmt, e.code, len(guard.blocked), ", ".join(sorted(set(guard.blocked)))[:600])
        raise
    except PWTimeout as e:
        log.warning("export %s timed out (blocked: %s)", fmt, ", ".join(sorted(set(guard.blocked)))[:600])
        raise ExportError("TIMEOUT", "뚝딱이 답하는 데 너무 오래 걸려서 그만뒀어요. 잠시 뒤에 다시 받아 주세요.") from e
    except PWError as e:
        log.warning("export %s failed in the browser: %s (blocked: %s)", fmt, type(e).__name__, ", ".join(sorted(set(guard.blocked)))[:600])
        raise ExportError("WEB", "뚝딱의 내보내기를 실행하지 못했어요. 잠시 뒤에 다시 받아 주세요.") from e



def _run(url: str, sheet_id: str, token: str, fmt: str, step: Callable[[str], None], options: dict[str, Any] | None = None, mock: bool = False) -> dict:
    from .export_runner import run

    return run(url=url, sheet_id=sheet_id, token=token, fmt=fmt, step=step, options=options, mock=mock,
               web=settings.tukddak_web_url, api=auth.cfg.supabase_url, login_required=auth.cfg.required, timeout=TOTAL_SEC)

# ---------------------------------------------------------------- 어느 자료를, 누가

def login_message() -> str:
    if not auth.cfg.required:
        return "이 서버는 뚝딱에 로그인돼 있지 않아서 파일을 받아 올 수 없어요."
    return "뚝딱 로그인이 만료돼서 파일을 받아 오지 못했어요. '나'에서 로그아웃한 뒤 다시 로그인하고 한 번 더 눌러 주세요."


def target(task_id: int) -> dict:
    """맡긴 일(자료 만들기)이 뚝딱에 남긴 자료. 내 것이 아니거나 만들어진 것이 없으면 NO_MATERIAL."""
    row = db.one("select outcome, input, title from tasks where id=:i and user_id=:u and kind='generation'", i=task_id, u=db.uid())
    out, inp = (row or {}).get("outcome") or {}, (row or {}).get("input") or {}
    sheet, project = str(out.get("sheet_id") or ""), str(inp.get("project_id") or "")
    if not row or not _ID.match(sheet) or not _ID.match(project):
        raise ExportError("NO_MATERIAL", "받을 자료가 없어요.")
    return {"task_id": task_id, "sheet_id": sheet, "project_id": project, "kind": inp.get("kind") or out.get("kind") or "variant",
            "title": out.get("title") or row["title"] or "뚝딱 자료"}


def _token() -> str:
    """브라우저에 줄 접근 토큰. 내보내기가 끝날 때까지 살아 있을 것으로."""
    try:
        return vault.access_token(min_ttl=TOKEN_MIN_SEC)
    except (vault.LoginExpired, vault.NotConnected):
        raise ExportError("LOGIN", login_message()) from None
    except vault.Unavailable:
        raise ExportError("UNREACHABLE", "뚝딱에 잠깐 닿지 못했어요. 잠시 뒤에 다시 받아 주세요.") from None


def check(task_id: int, fmt: str) -> dict:
    """받을 수 있는지 브라우저를 띄우기 전에 본다: 내 자료인지, 뚝딱이 그 형식으로 내보내는지, 뚝딱 로그인이 살아 있는지, 뚝딱에 그 자료가 남아 있는지."""
    from . import tukddak

    if fmt not in FORMATS:
        raise ExportError("UNSUPPORTED", "PDF 와 한글 파일(.hwpx)로만 받을 수 있어요.")
    t = target(task_id)
    if fmt == "hwpx" and t["kind"] == "workbook":
        raise ExportError("UNSUPPORTED", HWPX_WORKBOOK)
    _token()
    try:      # 선생님 토큰으로 한 번 읽어 본다. 뚝딱이 토큰을 거절하면 새로 받아 보고, 그래도 안 되면 로그인 만료다
        found = tukddak.rows("worksheet_sheets", select="id", id=f"eq.{t['sheet_id']}", deleted_at="is.null", limit="1")
    except (tukddak.LoginExpired, tukddak.NotConnected):
        raise ExportError("LOGIN", login_message()) from None
    except tukddak.TukddakError:
        raise ExportError("UNREACHABLE", "뚝딱에 잠깐 닿지 못했어요. 잠시 뒤에 다시 받아 주세요.") from None
    if not found:
        raise ExportError("GONE", "뚝딱에서 이 자료를 찾지 못했어요. 뚝딱에서 지웠다면 받을 수 없어요.")
    return t


def latest_task(thread_id: int | None = None) -> int | None:
    """받을 만한 가장 최근 자료. 지금 대화에서 만든 것이 있으면 그것을 먼저 고른다."""
    row = db.one("""select id from tasks where user_id=:u and kind='generation' and outcome->>'sheet_id' is not null
                    order by case when thread_id = :thread then 0 else 1 end, id desc limit 1""",
                 u=db.uid(), thread=thread_id)
    return row["id"] if row else None


# ---------------------------------------------------------------- 만들기, 잠깐 두기, 내주기

def filename(title: str, fmt: str) -> str:
    return (re.sub(r'[\\/:*?"<>|\s]+', " ", title).strip()[:80] or "뚝딱 자료") + "." + FORMATS[fmt]["ext"]


def disposition(name: str, fmt: str) -> str:
    """받는 파일 이름. 한글 이름은 filename* 로 주고, 그것을 모르는 브라우저에는 영문 이름을 준다."""
    return f"attachment; filename=\"{FORMATS[fmt]['fallback']}\"; filename*=UTF-8''{quote(name)}"


def _key(task_id: int, fmt: str, options: dict[str, Any] | None = None) -> str:
    return hashlib.sha256(f"{db.uid()}\0{task_id}\0{fmt}\0{json.dumps(options or {}, sort_keys=True)}".encode()).hexdigest()[:32]


@contextmanager
def _lock(key: str):
    with _locks_guard:
        lock, count = _locks.get(key) or (threading.Lock(), 0)
        _locks[key] = (lock, count + 1)
    acquired = lock.acquire(timeout=GATE_WAIT_SEC)
    try:
        if not acquired:
            raise ExportError("BUSY", "같은 파일을 이미 만들고 있어요. 잠시 뒤에 다시 받아 주세요.")
        yield
    finally:
        if acquired:
            lock.release()
        with _locks_guard:
            _, count = _locks[key]
            if count == 1:
                del _locks[key]
            else:
                _locks[key] = (lock, count - 1)


def make(task_id: int, fmt: str, step: Callable[[str], None] = lambda s: None, options: dict[str, Any] | None = None) -> dict:
    """뚝딱에서 지금의 자료를 내보내 받아 둔다. {name, pages, bytes, sec, download, made_at}. 안 되면 ExportError.
    options: 이번 파일에만 다르게 할 설정. 말하지 않은 것은 뚝딱이 쓰는 그대로다."""
    t = check(task_id, fmt)
    options = validate_options(fmt, options or {})
    key, asked = _key(task_id, fmt, options), time.monotonic()
    with _lock(key):
        m = _files.recent(key, asked)
        if m:      # 기다리는 사이에 같은 부탁이 먼저 끝났다(버튼을 두 번 눌렀다)
            return m
        if not _gate.acquire(timeout=GATE_WAIT_SEC):
            raise ExportError("BUSY", "지금 다른 파일을 만들고 있어서 바로 하지 못했어요. 잠시 뒤에 다시 받아 주세요.")
        started = time.monotonic()
        try:
            url = f"{settings.tukddak_web_url}{SHEET_PATH}?project={quote(t['project_id'])}&sheet={quote(t['sheet_id'])}"
            got = _run(url, t["sheet_id"], _token(), fmt, step, options, **({"mock": True} if t["kind"] == "mock" else {}))
        finally:
            _gate.release()
        meta = {"name": got["name"] or filename(t["title"], fmt), "pages": got["pages"], "bytes": len(got["data"]),
                "sec": round(time.monotonic() - started, 1)}
        log.info("export %s task=%s: %s bytes, %s pages, %.1fs", fmt, task_id, meta["bytes"], meta["pages"], meta["sec"])
        saved = _files.save((db.uid(), task_id, fmt), key, meta, got["data"])
        try:      # 이 자료를 파일로 받았다고 적어 둔다(첫 화면이 '아직 받지 않은 자료'를 다시 권하지 않게)
            from . import nudges

            nudges.received(task_id)
        except Exception:  # noqa: BLE001  (적지 못해도 파일은 내준다)
            log.warning("export not recorded as received")
        return saved


def fetch(task_id: int, fmt: str, download: str) -> dict:
    """내려 줄 파일. 다른 인스턴스/프로세스, 재시작, 만료 등으로 없으면 다시 만들어야 한다."""
    check(task_id, fmt)
    got = _files.read((db.uid(), task_id, fmt), download)
    if not got:
        raise ExportError("DOWNLOAD_EXPIRED", "받을 파일이 없거나 시간이 지났어요. 자료 화면에서 받기 버튼을 다시 눌러 주세요.")
    return got


def close_exports() -> None:
    _files.close()
