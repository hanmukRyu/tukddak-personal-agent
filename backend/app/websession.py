"""비서가 직접 조작하는 브라우저. 웹 에이전트(app/webagent.py)가 이것으로 화면을 누르고, 입력하고, 여러 화면을 건너간다.

app/browser.py 의 브라우저는 페이지 하나를 읽고 바로 닫는다(쿠키가 남지 않고, 읽기만 한다). 이 브라우저는 다르다.
- 일하는 동안 살아 있다. 선생님이 직접 해야 하는 화면(캡차, 추가 인증)이나 승인을 기다릴 때도 그 화면 그대로 기다린다.
- 맡긴 계정으로 로그인한 상태일 수 있다(app/sitelogins.py). 그래서 신뢰할 수 없는 페이지를 읽으면서도 무언가를 바꿀 '손'이 있다.

손이 있으므로, 페이지 안의 문장이 승인 없이 부작용을 일으키지 못하게 여기서 코드로 막는다. 모델의 판단에 기대지 않는다.

1. 쓰기 관문. 비서가 누르거나 입력한 화면에서 나가는 요청 가운데 읽기(GET, HEAD, OPTIONS)가 아닌 것은 네트워크에서 끊는다.
   글 올리기, 주문, 삭제, 설정 바꾸기는 모두 이런 요청으로 나가므로, 모델이 속아서 단추를 눌러도 사이트에 닿지 않는다.
   관문이 열리는 때는 셋뿐이다: 선생님이 승인 카드에서 승인한 그 한 번의 제출, 로그인 부품이 로그인 화면을 보낼 때, 선생님이 우리 화면에서 직접 조작할 때.
   비서가 아직 손대지 않은 화면이 스스로 보내는 요청(통계, 목록을 받아 오는 요청)은 그대로 둔다. 새 화면으로 넘어가면 다시 '손대지 않은 화면'이 된다.
2. 사이트 가두기. 맡긴 계정으로 로그인한 브라우저는 그 사이트의 화면 밖으로 가지 못한다(주소창 이동, 링크, 새 창 모두).
   로그인해서 읽은 내용을 다른 곳으로 실어 나를 길을 막는 것이다. 로그인 없이 도는 브라우저는 저장된 로그인이 하나도 없는 새 브라우저다.
   선생님이 로그인 없는 브라우저에서 직접 로그인해 주셨다면, 그 뒤로는 그 사이트 안에만 머문다.
3. 화면을 읽을 때 비밀번호 칸의 값은 읽지 않는다. 비서는 비밀번호 칸에 입력하지도 않는다(채우는 것은 로그인 부품뿐이다).
4. 서비스 워커를 막고, 내려받기와 파일 올리기를 하지 않고, 페이지가 띄우는 확인 창은 닫는다(승인된 제출과 선생님의 조작 때만 받아들인다).

Playwright 의 동기 API 는 만든 스레드에서만 쓸 수 있다. 그래서 브라우저마다 스레드 하나가 그 브라우저를 쥐고, 다른 스레드는 call() 로 일을 맡긴다.
브라우저 상태는 이 서버의 메모리에만 있다. 서버가 내려가면 기다리던 화면은 사라진다(맡긴 계정의 로그인 상태는 DB 에 남아 다음에 이어 쓴다).
"""

from __future__ import annotations

import hashlib
import json
import logging
import queue
import re
import secrets
import threading
import time
from concurrent.futures import Future
from typing import Any, Callable
from urllib.parse import parse_qsl, unquote, urlparse

from . import db, loginbox
from .browser import _settle, launch
from .config import settings

log = logging.getLogger("uvicorn.error")
MAX_SESSIONS = 3            # 동시에 띄워 두는 브라우저 수(Cloud Run 한 인스턴스의 메모리 4Gi 안에서)
MAX_PER_USER = 2            # 그 가운데 한 선생님이 쓸 수 있는 수
IDLE_SEC = 150              # 아무도 쓰지 않으면 닫는다
WAIT_SEC = 35 * 60          # 선생님(직접 하기, 승인)을 기다리는 동안은 이만큼 둔다(승인 카드의 유효 시간 30분보다 조금 길게)
VIEW = {"width": 1100, "height": 800}
HAND_VIEW = {"width": 420, "height": 760}     # 선생님이 휴대폰 폭의 우리 화면에서 직접 볼 때
SAFE = {"GET", "HEAD", "OPTIONS"}
KEYS = {"Enter", "Backspace", "Tab", "Escape", "Delete", "ArrowUp", "ArrowDown", "ArrowLeft", "ArrowRight", "Space"}

# 값을 읽지 않는 칸: 비밀번호, 일회용 번호, 카드 번호. 이름에 pass 가 들어 있을 뿐인 칸(passenger, passport)은 가리지 않는다.
SECRET_JS = r"/passw|passwd|(^|[^a-z])pass([^a-z]|$)|pwd|(^|[^a-z])pw([^a-z]|$)|secret|(^|[^a-z])otp([^a-z]|$)|cvc|cvv|card.?num/i"

# 화면에서 누르거나 입력할 수 있는 것을 찾아 번호를 붙인다(data-td). 비밀번호 칸의 값은 읽지 않는다.
OBSERVE_JS = r"""([start, limit]) => {
  const vis = e => { const r = e.getBoundingClientRect(); if (r.width < 3 || r.height < 3) return false;
    const s = getComputedStyle(e); return s.visibility !== 'hidden' && s.display !== 'none' && s.opacity !== '0'; };
  const secret = e => e.type === 'password' || e.hasAttribute('data-td-secret')
    || SECRET_RE.test(`${e.name || ''} ${e.id || ''} ${e.getAttribute('autocomplete') || ''}`);
  const squash = s => (s || '').replace(/\s+/g, ' ').trim();
  const label = e => squash(e.getAttribute('aria-label') || (e.labels && e.labels[0] && e.labels[0].innerText) || e.placeholder || e.title || e.name || '').slice(0, 40);
  document.querySelectorAll('[data-td]').forEach(e => e.removeAttribute('data-td'));
  const sel = 'input, textarea, select, button, [role=button], [role=tab], [role=menuitem], [role=checkbox], [role=radio], [contenteditable=""], [contenteditable=true], summary, a[href], [role=link], [onclick]';
  const found = [];
  for (const e of document.querySelectorAll(sel)) {
    if (e.disabled || !vis(e)) continue;
    const tag = e.tagName.toLowerCase(), type = (e.getAttribute('type') || '').toLowerCase();
    if (tag === 'input' && (type === 'hidden' || type === 'file')) continue;
    let it;
    if (tag === 'a' || e.getAttribute('role') === 'link') {
      const text = squash(e.innerText || e.getAttribute('aria-label') || (e.querySelector('img') || {}).alt || e.title);
      if (!text) continue;
      it = { kind: 'link', text: text.slice(0, 60), href: (e.href || '').slice(0, 160) };
    } else if (tag === 'select') {
      it = { kind: 'select', text: label(e), value: squash((e.selectedOptions[0] || {}).text), options: [...e.options].slice(0, 15).map(o => squash(o.text)) };
    } else if (type === 'checkbox' || type === 'radio' || ['checkbox', 'radio'].includes(e.getAttribute('role'))) {
      it = { kind: type || e.getAttribute('role'), text: label(e) || squash(e.parentElement && e.parentElement.innerText).slice(0, 40), checked: !!(e.checked || e.getAttribute('aria-checked') === 'true') };
    } else if (tag === 'textarea' || e.isContentEditable || (tag === 'input' && !['submit', 'button', 'image', 'reset'].includes(type))) {
      it = { kind: 'input', text: label(e) };
      if (secret(e)) it.secret = true; else it.value = squash(e.isContentEditable ? e.innerText : e.value).slice(0, 80);
    } else {
      const text = squash(e.innerText || e.value || e.getAttribute('aria-label') || e.title);
      if (!text) continue;
      it = { kind: 'button', text: text.slice(0, 60) };
    }
    found.push([e, it]);
  }
  // 입력칸과 단추를 먼저 싣고, 남는 자리에 링크를 싣는다(링크가 수백 개인 첫 화면에서 검색창이 밀려나지 않게).
  const first = found.filter(([, it]) => it.kind !== 'link'), links = found.filter(([, it]) => it.kind === 'link');
  const picked = first.slice(0, limit).concat(links.slice(0, Math.max(0, limit - Math.min(first.length, limit))));
  const keep = new Set(picked.map(([e]) => e));
  let n = start; const els = [];
  for (const [e, it] of found) { if (!keep.has(e)) continue; e.setAttribute('data-td', String(n)); els.push({ n, ...it }); n++; }
  return { els, more: found.length - els.length, text: document.body ? document.body.innerText : '', title: document.title };
}""".replace("SECRET_RE", SECRET_JS)

# 글자로 누를 것을 찾는다. 딱 맞는 것을 먼저, 없으면 그 글자가 들어 있는 것 가운데 가장 짧은 것을 고른다.
FIND_JS = r"""([q, n]) => {
  const squash = s => (s || '').replace(/\s+/g, ' ').trim();
  const vis = e => { const r = e.getBoundingClientRect(); const s = getComputedStyle(e); return r.width > 2 && r.height > 2 && s.visibility !== 'hidden' && s.display !== 'none'; };
  const want = squash(q).toLowerCase(); if (!want) return false;
  document.querySelectorAll('[data-td="' + n + '"]').forEach(x => x.removeAttribute('data-td'));      // 앞서 글자로 찾으며 붙인 표시를 지운다
  let best = null, bestLen = 1e9;
  for (const e of document.querySelectorAll('a[href], button, input[type=submit], input[type=button], [role=button], [role=link], [role=tab], [role=menuitem], summary, [onclick], label')) {
    if (!vis(e)) continue;
    const t = squash(e.innerText || e.value || e.getAttribute('aria-label') || e.title).toLowerCase();
    if (!t.includes(want)) continue;
    if (t === want) { best = e; break; }
    if (t.length < bestLen) { best = e; bestLen = t.length; }
  }
  if (!best) return false;
  best.setAttribute('data-td', String(n));
  return true;
}"""

# 마지막 제출 단추와, 그 단추가 보낼 내용을 페이지에서 읽는다. 승인 카드에 이것을 그대로 보여 주고, 실행 직전에 다시 읽어 같은지 본다.
READ_SUBMIT_JS = r"""([sel, mark, maxValue, maxFields]) => {
  const e = document.querySelector(sel); if (!e) return null;
  const squash = s => (s || '').replace(/[ \t\r\f\v]+/g, ' ').replace(/\s*\n\s*/g, '\n').trim();
  const one = s => (s || '').replace(/\s+/g, ' ').trim();
  const vis = x => { const r = x.getBoundingClientRect(); const s = getComputedStyle(x); return r.width > 2 && r.height > 2 && s.visibility !== 'hidden' && s.display !== 'none'; };
  const secret = x => x.type === 'password' || x.hasAttribute('data-td-secret') || SECRET_RE.test(`${x.name || ''} ${x.id || ''} ${x.getAttribute('autocomplete') || ''}`);
  const label = x => one(x.getAttribute('aria-label') || (x.labels && x.labels[0] && x.labels[0].innerText) || x.placeholder || x.title || x.name || '').slice(0, 40);
  const form = e.closest('form');
  // 단추가 form 안에 있으면 그 form 이 보내는 칸을 읽는다. form 이 없으면(스크립트로 보내는 화면) 어느 칸이 나갈지 알 수 없으므로 이 화면의 칸을 모두 읽는다.
  const box = form || document.body;
  const shown = form || e.closest('main, [role=main], article, section') || document.body;
  const fields = []; let tooBig = false;
  for (const x of box.querySelectorAll('input, textarea, select, [contenteditable=""], [contenteditable=true]')) {
    const tag = x.tagName.toLowerCase(), type = (x.getAttribute('type') || '').toLowerCase();
    if (['hidden', 'submit', 'button', 'image', 'reset', 'file'].includes(type)) continue;
    const seen = vis(x);
    if (!seen && !(form && x.name)) continue;      // 보이지 않아도 form 이 함께 보내는 칸(편집기가 글을 옮겨 두는 칸 등)은 싣는다
    if (secret(x)) { fields.push([label(x) || '비밀 칸', '(가려 둔 값)']); continue; }
    if (type === 'checkbox' || type === 'radio') { if (x.checked) fields.push([label(x) || one(x.parentElement && x.parentElement.innerText).slice(0, 40) || type, '선택함']); continue; }
    const v = tag === 'select' ? one((x.selectedOptions[0] || {}).text) : (x.isContentEditable ? squash(x.innerText) : squash(x.value));
    if (v.length > maxValue) tooBig = true;
    if (v) fields.push([(label(x) || '입력한 내용') + (seen ? '' : ' (화면에 보이지 않는 칸)'), v.slice(0, maxValue)]);
  }
  if (fields.length > maxFields) tooBig = true;
  if (mark) e.setAttribute('data-td-submit', mark);
  const all = squash(shown.innerText);
  // 카드에 실을 글: 칸 이름, 선택지, 단추 글자인 줄은 뺀다(넣은 값은 위의 칸마다 이미 보인다). 남는 것은 주문할 물건, 가격, 주소 같은 화면의 글이다.
  const names = new Set();
  for (const x of shown.querySelectorAll('label, legend, option, button, [role=button], input[type=submit], input[type=button], summary'))
    for (const line of squash(x.innerText || x.value || '').split('\n')) names.add(line);
  const rest = all.split('\n').filter(line => !names.has(line)).join('\n');
  return { button: one(e.innerText || e.value || e.getAttribute('aria-label') || e.title).slice(0, 60), action: form ? (form.getAttribute('action') || '') : '',
           method: form ? (form.method || 'get').toLowerCase() : '', in_form: !!form, fields, too_big: tooBig, screen: rest.slice(0, 4000), screen_cut: rest.length > 4000, screen_all: all.slice(0, 200000),
           url: location.href.split('#')[0], title: document.title.slice(0, 80) };
}""".replace("SECRET_RE", SECRET_JS)

# 단추가 form 밖에 있을 때, 다른 안쪽 화면(편집기가 든 iframe 등)에 넣어 둔 값도 함께 읽는다.
FRAME_FIELDS_JS = r"""([maxValue]) => {
  const squash = s => (s || '').replace(/[ \t\r\f\v]+/g, ' ').replace(/\s*\n\s*/g, '\n').trim();
  const one = s => (s || '').replace(/\s+/g, ' ').trim();
  const vis = x => { const r = x.getBoundingClientRect(); const s = getComputedStyle(x); return r.width > 2 && r.height > 2 && s.visibility !== 'hidden' && s.display !== 'none'; };
  const secret = x => x.type === 'password' || x.hasAttribute('data-td-secret') || SECRET_RE.test(`${x.name || ''} ${x.id || ''} ${x.getAttribute('autocomplete') || ''}`);
  const label = x => one(x.getAttribute('aria-label') || (x.labels && x.labels[0] && x.labels[0].innerText) || x.placeholder || x.title || x.name || '').slice(0, 40);
  const fields = []; let tooBig = false;
  const editable = document.body && document.body.isContentEditable ? [document.body] : [];
  for (const x of [...editable, ...document.querySelectorAll('input, textarea, select, [contenteditable=""], [contenteditable=true]')]) {
    const tag = x.tagName.toLowerCase(), type = (x.getAttribute('type') || '').toLowerCase();
    if (['hidden', 'submit', 'button', 'image', 'reset', 'file', 'checkbox', 'radio'].includes(type) || !vis(x) || secret(x)) continue;
    const v = tag === 'select' ? one((x.selectedOptions[0] || {}).text) : (x.isContentEditable ? squash(x.innerText) : squash(x.value));
    if (v.length > maxValue) tooBig = true;
    if (v) fields.push([(label(x) || '입력한 내용') + ' (안쪽 화면)', v.slice(0, maxValue)]);
  }
  return { fields, too_big: tooBig };
}""".replace("SECRET_RE", SECRET_JS)

# 승인 카드는 보낼 내용을 잘라 내지 않고 다 보여 준다. 이보다 길거나 칸이 많으면 카드에 다 담을 수 없으므로 보내지 않는다.
SUBMIT_MAX_VALUE = 20000
SUBMIT_MAX_FIELDS = 40

PAY_WORDS = re.compile(r"결제|주문|구매|구입|송금|이체|입금|충전|예매|pay|order|checkout|purchase|buy", re.I)


class Closed(Exception):
    """브라우저가 이미 닫혔다."""


class Busy(Exception):
    """지금은 브라우저를 더 띄울 수 없다."""


def registrable(host: str) -> str:
    """주소의 호스트에서 사이트를 가리는 부분(예: m.shop.example.co.kr → example.co.kr). 공개 접미사 목록 없이 어림한다."""
    host = (host or "").lower().strip(".")
    parts = host.split(".")
    if len(parts) <= 2 or re.fullmatch(r"[\d.]+", host):
        return host
    two = len(parts[-1]) == 2 and parts[-2] in ("co", "or", "go", "ac", "ne", "re", "pe", "com", "net", "org", "edu", "gov")
    return ".".join(parts[-3:] if two else parts[-2:])


def submit_fingerprint(got: dict) -> str:
    blob = json.dumps([got["url"], got["button"], got["action"], got["method"], got["fields"], got["screen_digest"]], ensure_ascii=False)
    return hashlib.sha256(blob.encode()).hexdigest()[:24]


def submit_tier(kind: str, got: dict) -> str:
    """글쓰기처럼 남에게 닿는 행동은 T2, 주문·결제는 T3. 모델이 말한 종류와 코드가 화면에서 본 낱말 가운데 높은 쪽을 따른다."""
    seen = f"{got['button']} {got['title']} {urlparse(got['url']).path} {got['action']}"
    return "T3" if kind == "order" or PAY_WORDS.search(seen) else "T2"


class WebSession:
    def __init__(self, user_id: str, thread_id: int | None, site: loginbox.Site | None, state: dict | None) -> None:
        self.id = secrets.token_urlsafe(18)
        self.user_id, self.thread_id, self.site = user_id, thread_id, site
        self.domains: tuple[str, ...] = site.domains if site else ()     # 비어 있으면 가두지 않는다
        self.state = "agent"            # agent(비서가 조작) | human(선생님이 직접 조작) | closed
        self.waiting = ""               # 선생님을 기다리는 중이면 무엇을: human | approval
        self.run: Any = None            # 멈춰 둔 에이전트의 진행(app/webagent.py 의 Run)
        self.purpose = "agent"          # agent | connect(설정 화면에서 연결할 때 띄운 것)
        self.submit: dict | None = None # 승인을 기다리는 제출(표시와 지문)
        self.blocked: list[dict] = []   # 쓰기 관문이 끊은 요청
        self.left: list[str] = []       # 사이트 밖으로 가려다 막힌 주소
        self.sent: list[dict] = []      # 관문이 열린 동안 나간 쓰기 요청
        self.notices: list[str] = []    # 페이지가 띄운 확인 창의 글
        self.last_used = time.time()
        self.page: Any = None
        self._els: dict[int, Any] = {}
        self._touched = False
        self._writes = 0
        self._popup: Any = None
        self._pin_from = ""
        self._hosts: dict[str, bool] = {}
        self._last_ok = ""              # 마지막으로 있어도 되는 자리에 있던 화면의 주소(밖에 닿았을 때 돌아올 곳)
        self._frame: tuple[float, bytes] | None = None
        self._q: queue.Queue = queue.Queue()
        self._ready = threading.Event()
        self._err: BaseException | None = None
        self._stop = False
        self._save_on_close = True
        self._state0 = state
        self._thread = threading.Thread(target=self._main, name=f"websession-{self.id[:6]}", daemon=True)
        self._thread.start()
        if not self._ready.wait(40) or self._err is not None:
            self._stop = True
            raise RuntimeError(f"브라우저를 띄우지 못했어요({type(self._err).__name__ if self._err else '시간 초과'})")

    # ------------------------------------------------------------ 스레드

    def _main(self) -> None:
        from playwright.sync_api import sync_playwright

        try:
            with db.acting_as(self.user_id), sync_playwright() as p:
                b = launch(p)
                try:
                    # 브라우저가 자기를 무엇이라고 밝히는지(User-Agent 등)는 손대지 않는다. 자동화 브라우저임을 숨기지 않는다.
                    ctx = b.new_context(locale="ko-KR", viewport=VIEW, storage_state=self._state0, service_workers="block", accept_downloads=False)
                    self._state0 = None
                    ctx.route("**/*", self._gate)
                    ctx.route_web_socket("**/*", self._ws)
                    ctx.on("page", self._popup_opened)
                    self.page = ctx.new_page()
                    self.page.on("dialog", self._dialog)
                    self.page.on("domcontentloaded", lambda _p: self._new_document())
                    self._ready.set()
                    while not self._stop:
                        try:
                            fn, box = self._q.get(timeout=0.1)
                        except queue.Empty:
                            if time.time() - self.last_used > (WAIT_SEC if self.waiting else IDLE_SEC):
                                break
                            try:
                                self.page.wait_for_timeout(15)      # 기다리는 동안에도 페이지의 요청이 관문을 지나가게 한다
                            except Exception:  # noqa: BLE001
                                break
                            continue
                        try:
                            box.set_result(fn(self))
                        except BaseException as e:  # noqa: BLE001
                            box.set_exception(e)
                    if self._save_on_close:
                        self._save()
                finally:
                    try:
                        b.close()
                    except Exception:  # noqa: BLE001
                        pass
        except BaseException as e:  # noqa: BLE001
            self._err = e
            self._ready.set()
        finally:
            self.state = "closed"
            with _guard:
                _sessions.pop(self.id, None)
            while True:      # 기다리던 일은 닫혔다고 알려 준다
                try:
                    _fn, box = self._q.get_nowait()
                    box.set_exception(Closed("브라우저가 닫혔어요"))
                except queue.Empty:
                    break

    def call(self, fn: Callable[["WebSession"], Any], timeout: float = 90, touch: bool = True) -> Any:
        """이 브라우저의 스레드에서 fn 을 돌리고 결과를 받는다.
        touch 가 False 면 '쓰고 있다'로 치지 않는다(화면을 보여 주기만 하는 호출. 화면을 열어 둔 채 자리를 비워도 기다리는 시간은 끝나야 한다)."""
        if self.state == "closed" or self._stop:
            raise Closed("브라우저가 닫혔어요")
        if touch:
            self.last_used = time.time()
        box: Future = Future()
        self._q.put((fn, box))
        try:
            return box.result(timeout)
        finally:
            if touch:
                self.last_used = time.time()

    def close(self, save: bool = True) -> None:
        self._save_on_close = save
        self._stop = True

    def _save(self) -> None:
        """맡긴 계정으로 로그인돼 있으면 그 상태를 적어 둔다(다음에 비밀번호 없이 이어 쓴다)."""
        if self.site is None:
            return
        try:
            if self.signed_in():
                from . import sitelogins

                sitelogins.save_session(self.site.key, self.page.context.storage_state())
        except Exception as e:  # noqa: BLE001
            log.info("websession: could not save the session (%s)", type(e).__name__)

    # ------------------------------------------------------------ 관문

    def _can_write(self) -> bool:
        return self._writes > 0 or self.state == "human" or not self._touched

    def _public_host(self, url: str) -> bool:
        host = urlparse(url).hostname or ""
        if host not in self._hosts:
            from .preview import assert_public

            try:
                assert_public(url)
                self._hosts[host] = True
            except Exception:  # noqa: BLE001
                self._hosts[host] = False
        return self._hosts[host]

    def _stray(self, url: str) -> bool:
        """있어서는 안 되는 화면인가: 가둔 브라우저에게는 사이트 밖, 밖에 연 서버에서는 이 컴퓨터와 내부망.
        나가는 요청은 _gate 가 미리 막지만, 서버가 중간에 다른 곳으로 돌려보내는 주소(리디렉트)는 Playwright 가 다시 가로채 주지 않는다.
        그래서 닿은 뒤에 한 번 더 본다. 그런 화면에 닿았으면 그 화면이 보내는 것을 모두 끊고(_gate), 읽지 않고 돌아온다(_come_back)."""
        if not url.startswith(("http://", "https://")):
            return False
        if self.domains and not self._inside(url):
            return True
        return settings.public and not self._public_host(url)

    def _internal(self, url: str) -> bool:
        """밖에 연 서버에서, 이 컴퓨터나 내부망의 주소인가."""
        return settings.public and url.startswith(("http://", "https://")) and not self._public_host(url)

    def _come_back(self) -> None:
        try:
            url = self.page.url
        except Exception:  # noqa: BLE001
            return
        if not self._stray(url):
            return
        self.left.append(url[:200])
        back = self._last_ok or (self.site.home if self.site else "about:blank")
        for to in (back, "about:blank"):
            try:
                self.page.goto(to, wait_until="domcontentloaded", timeout=15000)
                if not self._stray(self.page.url):
                    break
            except Exception:  # noqa: BLE001
                continue
        _settle(self.page)

    def _inside(self, url: str) -> bool:
        host = (urlparse(url).hostname or "").lower()
        return any(host == d or host.endswith("." + d) for d in self.domains)

    def _outside(self, url: str) -> bool:
        """가둔 브라우저가 이 주소의 화면으로 가도 되는가. 사이트 밖이거나, 사이트 안의 주소라도 밖의 주소를 품고 있으면(되돌려 보내는 주소) 막는다."""
        if not self.domains:
            return False
        if not self._inside(url):
            return True
        u = urlparse(url)
        for _k, v in parse_qsl(u.query, keep_blank_values=False) + parse_qsl(u.fragment):
            v = unquote(v).strip()
            if re.match(r"(https?:)?//", v, re.I) and not self._inside(v if "://" in v else "https:" + v):
                return True
        return False

    def _gate(self, route, request) -> None:
        try:
            url = request.url
            if not url.startswith(("http://", "https://")):
                route.continue_()
                return
            if settings.public and not self._public_host(url):      # 밖에 연 서버에서는 이 컴퓨터와 내부망을 들여다보지 못하게 한다
                route.abort("blockedbyclient")
                return
            top = False
            if request.is_navigation_request():
                try:
                    top = request.frame.parent_frame is None
                except Exception:  # noqa: BLE001
                    top = True
            if top and self._outside(url):
                self.left.append(url[:200])
                route.abort("blockedbyclient")
                return
            if not top and self._stray(self.page.url):      # 서버가 돌려보내 닿은 밖의 화면이다. 그 화면이 부르는 것은 아무것도 보내지 않는다
                route.abort("blockedbyclient")
                return
            if not top and settings.public:      # 안쪽 화면(프레임)이 돌려보내기로 내부 주소에 닿았으면, 그 화면이 부르는 것도 보내지 않는다
                try:
                    inner = request.frame.url
                except Exception:  # noqa: BLE001
                    inner = ""
                if self._internal(inner):
                    route.abort("blockedbyclient")
                    return
            if request.method in SAFE:
                route.continue_()
                return
            if self._can_write() or (self.site is not None and any(re.search(p, url) for p in self.site.read_posts)):
                if self._writes > 0 or self.state == "human":
                    self.sent.append({"method": request.method, "url": url.split("?")[0][:160]})
                route.continue_()
                return
            self.blocked.append({"method": request.method, "url": url.split("?")[0][:160]})
            route.abort("blockedbyclient")
        except Exception:  # noqa: BLE001  (판단하지 못한 요청은 보내지 않는다)
            try:
                route.abort("blockedbyclient")
            except Exception:  # noqa: BLE001
                pass

    def _ws(self, ws) -> None:
        """웹소켓도 같은 규칙이다. 받는 것은 그대로 두고, 비서가 손댄 화면이 보내는 것은 끊는다."""
        try:
            if settings.public and not self._public_host(ws.url.replace("ws", "http", 1)):
                ws.close()
                return
            server = ws.connect_to_server()

            def from_page(message) -> None:
                if self._can_write():
                    server.send(message)
                else:
                    self.blocked.append({"method": "WS", "url": ws.url.split("?")[0][:160]})

            ws.on_message(from_page)
        except Exception:  # noqa: BLE001
            pass

    def _new_document(self) -> None:
        self._touched = False
        try:
            url = self.page.url
            if url.startswith("http") and not self._stray(url):
                self._last_ok = url
        except Exception:  # noqa: BLE001
            pass

    def _dialog(self, dialog) -> None:
        try:
            if dialog.type == "beforeunload":      # '이 화면을 떠날까요?'. 떠나는 것은 사이트에 무엇을 남기는 일이 아니다. 닫아 버리면 글을 쓰던 화면에 갇힌다
                dialog.accept()
                return
            self.notices.append(f"페이지가 띄운 창: {dialog.message[:200]}")
            if self._writes > 0 or self.state == "human":
                dialog.accept()
            else:
                dialog.dismiss()
        except Exception:  # noqa: BLE001
            pass

    def _popup_opened(self, page) -> None:
        if self.page is not None and page is not self.page:
            self._popup = page

    def _fold_popup(self) -> None:
        """새 창으로 열린 화면은 닫고, 같은 주소를 지금 창에서 연다(창은 하나만 쓴다)."""
        pop, self._popup = self._popup, None
        if pop is None:
            return
        url = ""
        try:
            pop.wait_for_load_state("domcontentloaded", timeout=5000)
            url = pop.url
        except Exception:  # noqa: BLE001
            pass
        try:
            pop.close()
        except Exception:  # noqa: BLE001
            pass
        if url.startswith(("http://", "https://")):
            self.goto(url)

    # ------------------------------------------------------------ 보기

    def where(self) -> dict:
        try:
            return {"url": self.page.url, "title": self.page.title()[:80]}
        except Exception:  # noqa: BLE001  (이동 중)
            return {"url": self.page.url, "title": ""}

    def signed_in(self) -> bool:
        s = self.site
        if s is None:
            return False
        names = {c["name"] for c in self.page.context.cookies(s.cookie_url)}
        return set(s.cookies) <= names and not s.is_login_page(self.page.url)

    def at_login(self) -> bool:
        return self.site is not None and self.site.is_login_page(self.page.url)

    def login_form_showing(self) -> bool:
        """로그인 화면에 아이디·비밀번호 칸이 보이는가. 보이지 않으면 사이트가 다른 것(캡차, 추가 인증)을 묻고 있는 것이다."""
        try:
            return self.at_login() and self.page.is_visible(self.site.pw_selector)
        except Exception:  # noqa: BLE001  (이동 중)
            return False

    def observe(self, limit: int = 80) -> dict:
        """지금 화면: 주소, 제목, 보이는 글, 번호를 붙인 조작 요소. 안쪽 프레임(네이버 카페·블로그의 본문 등)도 함께 읽는다."""
        self._come_back()
        self._els = {}
        out: dict[str, Any] = {"url": self.page.url, "title": "", "text": "", "els": [], "more": 0}
        n = 1
        frames = [self.page.main_frame] + [f for f in self.page.frames
                                           if f is not self.page.main_frame and f.url.startswith("http") and not self._internal(f.url)][:4]
        for i, f in enumerate(frames):
            try:
                got = f.evaluate(OBSERVE_JS, [n, limit if i == 0 else 25])
            except Exception:  # noqa: BLE001  (이동 중이거나 닫힌 프레임)
                continue
            if i == 0:
                out["title"], out["text"] = got["title"][:80], got["text"]
            elif got["text"].strip():
                out["text"] += "\n\n[안쪽 화면]\n" + got["text"]
            for e in got["els"]:
                self._els[e["n"]] = f
            out["els"] += got["els"]
            out["more"] += got["more"]
            n += len(got["els"])
        return out

    def _target(self, n: int | None, text: str | None):
        """번호나 글자로 고른 요소. (그 요소가 있는 프레임, 요소)를 돌려준다."""
        if n is not None and int(n) in self._els:
            f = self._els[int(n)]
            return f, f.locator(f'[data-td="{int(n)}"]').first
        if text:
            for f in [self.page.main_frame] + [f for f in self.page.frames if f is not self.page.main_frame and not self._internal(f.url)][:4]:
                try:
                    if f.evaluate(FIND_JS, [text, 9000]):
                        return f, f.locator('[data-td="9000"]').first
                except Exception:  # noqa: BLE001
                    continue
        return None

    # ------------------------------------------------------------ 비서의 조작

    def goto(self, url: str) -> str | None:
        if not url.startswith(("http://", "https://")):
            return "http(s) 주소만 열 수 있어요."
        if self._outside(url):
            self.left.append(url[:200])
            return "이 일은 로그인한 사이트 안에서만 한다. 그 주소는 사이트 밖이라 열지 않았다."
        try:
            self.page.goto(url, wait_until="domcontentloaded", timeout=25000)
        except Exception as e:  # noqa: BLE001
            return f"열지 못했다({type(e).__name__})."
        _settle(self.page)
        return None

    def click(self, n: int | None = None, text: str | None = None) -> str | None:
        hit = self._target(n, text)
        if hit is None:
            return "그 번호나 글자의 요소가 지금 화면에 없다. 아래의 지금 화면을 보고 다시 고른다."
        loc = hit[1]
        self._touched = True
        try:
            loc.click(timeout=6000)
        except Exception as e:  # noqa: BLE001
            return f"누르지 못했다({type(e).__name__}). 화면이 바뀌었을 수 있다."
        self.page.wait_for_timeout(350)
        self._fold_popup()
        _settle(self.page)
        return None

    def type(self, n: int, text: str, enter: bool = False) -> str | None:
        hit = self._target(n, None)
        if hit is None:
            return "그 번호의 입력칸이 지금 화면에 없다."
        loc = hit[1]
        try:
            if loc.evaluate("e => e.type === 'password' || e.hasAttribute('data-td-secret')"):
                return "비밀번호 칸은 비서가 채우지 않는다. 로그인은 앱이 맡긴 계정으로 직접 하고, 그 밖의 비밀번호는 ask_human 으로 선생님께 넘긴다."
            self._touched = True
            loc.fill(text, timeout=6000)
            if enter:
                loc.press("Enter", timeout=3000)
                self.page.wait_for_timeout(350)
                self._fold_popup()
        except Exception as e:  # noqa: BLE001
            return f"입력하지 못했다({type(e).__name__}). 입력칸이 맞는지 본다."
        _settle(self.page)
        return None

    def select(self, n: int, option: str) -> str | None:
        hit = self._target(n, None)
        if hit is None:
            return "그 번호의 선택 칸이 지금 화면에 없다."
        loc = hit[1]
        self._touched = True
        try:
            loc.select_option(label=option, timeout=5000)
        except Exception as e:  # noqa: BLE001
            return f"고르지 못했다({type(e).__name__}). options 에 있는 글자 그대로 넣는다."
        _settle(self.page)
        return None

    def scroll(self, down: bool = True) -> str | None:
        self.page.mouse.wheel(0, 700 if down else -700)
        _settle(self.page)
        return None

    def back(self) -> str | None:
        try:
            self.page.go_back(wait_until="domcontentloaded", timeout=15000)
        except Exception as e:  # noqa: BLE001
            return f"돌아가지 못했다({type(e).__name__})."
        _settle(self.page)
        return None

    def take_blocked(self) -> tuple[list[dict], list[str], list[str]]:
        got = (self.blocked, self.left, self.notices)
        self.blocked, self.left, self.notices = [], [], []
        return got

    # ------------------------------------------------------------ 로그인 (로그인 부품에 맡긴다)

    def login(self, sealed: dict, next_url: str) -> str:
        self._writes += 1
        try:
            return loginbox.fill_login(self.page, self.site.key, sealed, self.user_id, next_url)
        finally:
            self._writes -= 1
            self._touched = False

    # ------------------------------------------------------------ 승인받는 제출

    def _read_submit(self, frame, selector: str, mark: str) -> dict | None:
        """마지막 단추가 보낼 내용을 화면에서 읽는다. 승인 카드를 만들 때와 누르기 직전에 똑같이 읽어서 견준다."""
        got = frame.evaluate(READ_SUBMIT_JS, [selector, mark, SUBMIT_MAX_VALUE, SUBMIT_MAX_FIELDS])
        if not got:
            return None
        if not got["in_form"]:      # form 없이 보내는 화면이다. 다른 안쪽 화면(편집기가 든 iframe 등)에 넣어 둔 값도 나갈 수 있으니 함께 싣는다
            for f in [f for f in self.page.frames if f is not frame and f.url.startswith(("http", "about:")) and not self._internal(f.url)][:6]:
                try:
                    more = f.evaluate(FRAME_FIELDS_JS, [SUBMIT_MAX_VALUE])
                except Exception:  # noqa: BLE001  (닫혔거나 읽을 수 없는 화면)
                    continue
                got["fields"] += more["fields"]
                got["too_big"] = got["too_big"] or more["too_big"]
            got["too_big"] = got["too_big"] or len(got["fields"]) > SUBMIT_MAX_FIELDS
        text = got.pop("screen_all")
        got["screen_digest"] = hashlib.sha256(text.encode()).hexdigest()[:24]      # 달라졌는지는 칸 이름까지 든 글 전체로 견준다
        return got

    def prepare_submit(self, n: int | None, text: str | None) -> dict | None:
        hit = self._target(n, text)
        if hit is None:
            return None
        frame, loc = hit
        mark = secrets.token_hex(8)
        try:
            loc.evaluate("(e, m) => e.setAttribute('data-td-pick', m)", mark)
            got = self._read_submit(frame, f'[data-td-pick="{mark}"]', mark)
        except Exception:  # noqa: BLE001
            return None
        if not got:
            return None
        if got.get("too_big"):      # 카드에 다 보여 드릴 수 없는 것은 승인받지 않는다(보이지 않는 부분이 함께 나가면 안 된다)
            return {"too_big": True}
        self.submit = {"mark": mark, "frame": frame, "fingerprint": submit_fingerprint(got)}
        return got

    def do_submit(self, mark: str, fingerprint: str) -> dict:
        """승인된 제출. 화면이 승인 카드에 보여 드린 것과 같은지 다시 읽어 보고, 같을 때만 관문을 열고 그 단추를 누른다."""
        sub = self.submit
        if not sub or sub["mark"] != mark:
            return {"status": "error", "message": "승인을 기다리던 화면이 아니에요. 보내지 않았어요."}
        try:
            got = self._read_submit(sub["frame"], f'[data-td-submit="{mark}"]', "")
        except Exception:  # noqa: BLE001
            got = None
        if not got:
            return {"status": "error", "message": "승인하신 뒤에 화면이 바뀌어서 누를 단추를 찾지 못했어요. 보내지 않았어요."}
        if got.get("too_big") or submit_fingerprint(got) != fingerprint:
            return {"status": "error", "message": "승인하신 뒤에 화면의 내용이 달라졌어요. 보여 드린 것과 다른 것이 나갈 수 있어서 보내지 않았어요."}
        self.submit = None
        self.sent = []
        # 누르기 전에 '손댄 화면'으로 표시해 둔다. 누른 뒤 새 화면으로 넘어가면 _new_document 가 풀어 주고(그 화면은 비서가 아직 손대지 않았다),
        # 넘어가지 않았으면 그대로 남아서 이 화면에서 이어지는 쓰기 요청은 다시 관문을 지나야 한다.
        self._touched = True
        self._writes += 1
        try:
            sub["frame"].locator(f'[data-td-submit="{mark}"]').first.click(timeout=8000)
            try:
                self.page.wait_for_load_state("networkidle", timeout=8000)
            except Exception:  # noqa: BLE001
                pass
            self._fold_popup()
            _settle(self.page)
        except Exception as e:  # noqa: BLE001
            return {"status": "uncertain", "message": f"단추를 누르는 중에 문제가 생겼어요({type(e).__name__}). 보내졌는지 그 사이트에서 확인해 주세요."}
        finally:
            self._writes -= 1
        return {"status": "ok", "sent": self.sent[:5], **self.where()}

    # ------------------------------------------------------------ 선생님이 직접 하기

    def begin_human(self) -> None:
        self.state = "human"
        self._pin_from = registrable(urlparse(self.page.url).hostname or "")
        try:
            self.page.set_viewport_size(HAND_VIEW)
        except Exception:  # noqa: BLE001
            pass

    def end_human(self) -> None:
        self._fold_popup()      # 선생님이 새 창에서 마치셨으면 그 화면에서 이어 간다. 남겨 두면 비서의 다음 누르기가 엉뚱한 창을 가져온다
        self._come_back()
        self.state = "agent"
        self._touched = False
        if not self.domains:      # 로그인 없이 돌던 브라우저에서 선생님이 직접 로그인하셨을 수 있다. 이제부터는 그 사이트 안에만 머문다
            here = registrable(urlparse(self.page.url).hostname or "")
            self.domains = tuple(d for d in dict.fromkeys([self._pin_from, here]) if d)
        try:
            self.page.set_viewport_size(VIEW)
        except Exception:  # noqa: BLE001
            pass

    def live_where(self) -> dict:
        """우리 화면에 보여 줄 지금 주소와 제목. 선생님이 직접 조작하는 동안에만 알려 준다."""
        if self.state != "human":
            return {"url": "", "title": "", "secret": False}
        self._come_back()
        return {**self.where(), "secret": self.focus_secret()}

    def frame_jpeg(self) -> bytes:
        """우리 화면에 보여 줄 그림. 선생님이 직접 조작하는 동안에만 준다(비서가 일하는 동안의 화면은 내보내지 않는다)."""
        if self.state != "human":
            raise PermissionError("지금은 화면을 보여 드릴 수 없어요")
        if self._frame and time.time() - self._frame[0] < 0.25:
            return self._frame[1]
        self._fold_popup()      # 직접 조작하다 새 창이 열렸으면 지금 창으로 가져온다(보여 드리는 창은 하나다)
        self._come_back()
        img = self.page.screenshot(type="jpeg", quality=60)
        self._frame = (time.time(), img)
        return img

    def focus_secret(self) -> bool:
        """지금 글자가 들어갈 칸이 비밀번호 칸인가. 우리 화면이 넣는 글자를 가려서 보여 주는 데 쓴다."""
        for f in self.page.frames[:6]:
            try:
                if f.evaluate("() => { const e = document.activeElement; return !!e && e.type === 'password'; }"):
                    return True
            except Exception:  # noqa: BLE001  (이동 중)
                continue
        return False

    def human_input(self, ev: dict) -> bool:
        """선생님이 우리 화면에서 한 조작을 그대로 옮긴다. 무엇을 눌렀고 무엇을 쳤는지는 어디에도 적지 않는다.
        조작한 뒤 글자가 들어갈 칸이 비밀번호 칸인지를 돌려준다."""
        if self.state != "human":
            raise PermissionError("지금은 직접 조작할 수 없어요")
        kind = ev.get("type")
        if kind == "click":
            self.page.mouse.click(float(ev["x"]), float(ev["y"]))
        elif kind == "text":
            text = str(ev.get("text") or "")[:500]
            if text.isascii():
                self.page.keyboard.type(text, delay=15)
            else:
                self.page.keyboard.insert_text(text)
        elif kind == "key" and ev.get("key") in KEYS:
            self.page.keyboard.press(" " if ev["key"] == "Space" else ev["key"])
        elif kind == "scroll":
            self.page.mouse.wheel(0, max(-1500, min(1500, float(ev.get("dy") or 0))))
        elif kind == "back":
            self.page.go_back(wait_until="domcontentloaded", timeout=10000)
        self.page.wait_for_timeout(120)
        self._fold_popup()
        self._come_back()
        self._frame = None
        return self.focus_secret()


# ---------------------------------------------------------------- 열려 있는 브라우저들

_sessions: dict[str, WebSession] = {}
_guard = threading.Lock()
_opening = 0      # 지금 띄우는 중인 브라우저 수(자리를 미리 잡아 둔다)


def open_session(thread_id: int | None, site: loginbox.Site | None = None, state: dict | None = None) -> WebSession:
    """새 브라우저를 띄운다. site 를 주면 그 사이트 안에 가둔 브라우저이고, state 는 다시 넣을 로그인 상태다.
    한 선생님은 MAX_PER_USER 개까지만 쓴다. 그만큼 이미 있으면 그 선생님을 기다리던 것 가운데 가장 오래된 것을 닫고 띄운다(한 사람이 자리를 다 차지해 남을 막지 않게).
    그래도 자리가 없으면 띄우지 않는다. 남의 브라우저는 일하는 중이거나 그 선생님을 기다리는 중이라서 닫지 않는다."""
    global _opening
    with _guard:
        live = [s for s in _sessions.values() if s.state != "closed" and not s._stop]
        mine = [s for s in live if s.user_id == db.uid()]
        if len(mine) >= MAX_PER_USER or len(live) + _opening >= MAX_SESSIONS:
            waiting = sorted((s for s in mine if s.waiting), key=lambda s: (s.waiting != "human", s.last_used))      # 직접 하기를 기다리던 것부터, 오래된 것부터
            if waiting:
                waiting[0].close(save=False)
                live.remove(waiting[0])
                mine.remove(waiting[0])
        if len(mine) >= MAX_PER_USER or len(live) + _opening >= MAX_SESSIONS:
            raise Busy("지금은 브라우저를 더 띄울 수 없어요. 잠시 뒤에 다시 시켜 주세요.")
        _opening += 1
    try:
        s = WebSession(db.uid(), thread_id, site, state)
        with _guard:
            _sessions[s.id] = s
    finally:
        with _guard:
            _opening -= 1
    return s


def get(session_id: str | None) -> WebSession | None:
    """지금 사용자의 브라우저만 돌려준다."""
    s = _sessions.get(session_id or "")
    return s if s is not None and s.state != "closed" and not s._stop and s.user_id == db.uid() else None


def close_for(user_id: str, site_key: str, purpose: str | None = None) -> None:
    """그 선생님이 그 사이트로 띄워 둔 브라우저를 닫는다. purpose 를 주면 그 쓰임의 것만 닫는다."""
    for s in list(_sessions.values()):
        if s.user_id == user_id and s.site is not None and s.site.key == site_key and (purpose is None or s.purpose == purpose):
            s.close(save=False)


def close_all() -> None:
    for s in list(_sessions.values()):
        s.close()
    for s in list(_sessions.values()):
        s._thread.join(timeout=5)
