"""웹 조회 작업자. 로컬 Playwright(헤드리스 Chromium)로 실제 웹을 읽는다.

조회만 한다. 로그인·본인인증·결제 화면을 만나면 멈추고 사람에게 넘긴다.
반복 조회(폴링)와 CAPTCHA 풀기는 하지 않는다.

글 앞을 막는 화면은 둘로 나눠 다룬다(arrive).
- 쿠키 동의 창: 단추 하나를 누르면 넘어가는 화면이다. 스스로 눌러 넘기고 글을 읽는다(브라우저는 페이지마다 새로 띄우고 버리므로 남는 것이 없다).
- 사람인지 확인하는 화면(봇 차단): 풀지 않는다. 스스로 지나가는 확인이면 잠깐 기다려 보고, 그래도 남아 있으면 그 화면을 글로 돌려주지 않고
  사람 확인 화면이라고 표시한다(Page.human_check). 그 표시를 보고 비서는 같은 글을 읽을 다른 길을 찾는다.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from urllib.parse import parse_qs, quote_plus, unquote, urlparse

from .config import settings

# 결제·본인인증 '화면'을 가리키는 주소·제목의 낱말. 상품 페이지에도 "결제하기" 버튼은 있으므로 본문의 낱말만으로는 판정하지 않는다.
PAY_HINT = re.compile(r"checkout|payment|/pay\b|/order(?!s?/?list)|orderform|결제|주문서|본인인증|인증서", re.I)
LOGIN_HINT = re.compile(r"login|signin|sign-in|logon|/member/|로그인", re.I)

# 화면에 보이는 글자, 고를 수 있는 옵션(사이즈·색, 품절 여부), 상품 정보(JSON-LD), 숨은 글자를 따로 모은다.
EXTRACT_JS = """() => {
  __FIND_SEARCH__
  const vis = e => { const r = e.getBoundingClientRect(); const st = getComputedStyle(e); return r.width > 0 && r.height > 0 && st.visibility !== 'hidden' && st.display !== 'none' }
  const options = [...document.querySelectorAll('select')].filter(s => s.options.length > 1 && s.options.length <= 40).slice(0, 6).map(s => {
    const label = (s.closest('tr,li,dl,div')?.querySelector('th,dt,label,.tit,.title')?.textContent || s.name || s.id || '').trim().slice(0, 30)
    return label + ': ' + [...s.options].map(o => (o.textContent || '').trim().slice(0, 50) + (o.disabled ? ' (선택 불가)' : '')).join(' / ')
  })
  const products = []
  for (const sc of document.querySelectorAll('script[type="application/ld+json"]')) {
    try {
      const walk = x => { if (!x || typeof x !== 'object') return; if (Array.isArray(x)) return x.forEach(walk); if (x['@graph']) walk(x['@graph'])
        const t = [].concat(x['@type'] || []); if (t.includes('Product')) { const o = [].concat(x.offers || [])[0] || {}
          products.push({name: x.name, price: o.price || o.lowPrice, currency: o.priceCurrency, availability: (o.availability || '').split('/').pop()}) } }
      walk(JSON.parse(sc.textContent))
    } catch (e) {}
  }
  const hidden = []
  const skip = new Set(['SCRIPT', 'STYLE', 'NOSCRIPT', 'TEMPLATE', 'SVG', 'OPTION', 'SELECT', 'HEAD', 'META', 'LINK', 'IFRAME'])
  const scan = el => { for (const c of el.children) { if (skip.has(c.tagName)) continue
    const st = getComputedStyle(c)
    if (st.display === 'none' || st.visibility === 'hidden') { const t = (c.textContent || '').replace(/\\s+/g, ' ').trim(); if (t.length > 20) hidden.push(t.slice(0, 600)) }
    else scan(c) } }
  if (document.body) scan(document.body)
  const pw = [...document.querySelectorAll('input[type=password]')].filter(vis).length
  const here = location.href.split('#')[0], seen = new Set(), links = []
  for (const a of document.querySelectorAll('a[href]')) {
    if (typeof a.href !== 'string') continue   // SVG 안의 링크는 href 가 글자가 아니다
    const u = a.href.split('#')[0]
    if (!/^https?:/.test(u) || u === here || u.length > 220 || seen.has(u)) continue
    const t = ((a.innerText || '').trim() || (a.textContent || '').trim() || a.querySelector('img')?.alt || a.title || a.getAttribute('aria-label') || '').replace(/\\s+/g, ' ').trim().slice(0, 60)
    if (!t) continue
    seen.add(u); links.push({text: t, url: u})
    if (links.length >= 400) break
  }
  // 글에 붙여 올린 파일(PDF, 한글 파일). 블로그의 수업 자료는 본문이 글이 아니라 파일로 올라와 있는 일이 많다.
  // 받는 주소가 길어도(서명이 붙은 주소) 그대로 둔다. 이름은 화면에 적힌 파일 이름이다.
  const files = [], named = new Set()
  for (const a of document.querySelectorAll('a[href]')) {
    if (typeof a.href !== 'string' || !/^https?:/.test(a.href) || a.href.length > 1500) continue
    let last = a.href.split(/[?#]/)[0].split('/').pop() || ''
    try { last = decodeURIComponent(last) } catch (e) { /* 그대로 둔다 */ }
    if (!/\\.(pdf|hwpx)$/i.test(last)) continue
    const shown = ((a.querySelector('.name, .filename')?.textContent || a.innerText || '').split('\\n')[0] || '').replace(/\\s+/g, ' ').trim()
    const name = (/\\.(pdf|hwpx)$/i.test(shown) ? shown : last).slice(0, 120)
    if (named.has(name)) continue
    named.add(name); files.push({text: name, url: a.href})
    if (files.length >= 20) break
  }
  return {text: document.body ? document.body.innerText : '', options, products, hidden: hidden.slice(0, 8), visible_password: pw, links, files,
          has_search: !!findSearch()}
}"""
# 사이트 안 검색창(상품 검색)을 찾는다. 이름(name)이 있는 입력 칸이어야 폼을 그대로 보낼 수 있다. 로그인·가입·구독 폼의 입력 칸은 뺀다.
FIND_SEARCH_JS = """const findSearch = () => {
    const words = i => [i.name, i.id, i.placeholder, i.className, i.getAttribute('aria-label'), i.form.getAttribute('action'), i.form.id, i.form.className, i.form.name].join(' ').toLowerCase()
    return [...document.querySelectorAll('form input')].filter(i => ['search', 'text', ''].includes((i.getAttribute('type') || '').toLowerCase()))
      .find(i => i.name && /search|keyword|검색|query|(^|[^a-z])(q|kwd|sch)([^a-z]|$)/.test(words(i)) && !/login|member|join|passw|email|newsletter|subscri/.test(words(i)))
  }"""
EXTRACT_JS = EXTRACT_JS.replace("__FIND_SEARCH__", FIND_SEARCH_JS)
SUBMIT_SEARCH_JS = "(kw) => { " + FIND_SEARCH_JS + "; const i = findSearch(); if (!i) return false; i.value = kw; i.form.submit(); return true }"
# 쿠키 동의 창의 '동의' 단추를 찾아 누른다. 누른 단추의 이름을, 없으면 null 을 돌려준다.
# 널리 쓰이는 동의 도구의 단추를 먼저 찾고, 없으면 쿠키·개인정보를 말하는 작은 상자 안의 '동의' 단추를 찾는다. 그런 상자 밖의 단추는 누르지 않는다.
CONSENT_JS = """() => {
  const vis = e => { const r = e.getBoundingClientRect(); const st = getComputedStyle(e); return r.width > 0 && r.height > 0 && st.visibility !== 'hidden' && st.display !== 'none' }
  const known = ['#onetrust-accept-btn-handler', '#didomi-notice-agree-button', '#truste-consent-button', '.fc-cta-consent', '#sp-cc-accept', '.cc-allow',
                 '#CybotCookiebotDialogBodyLevelButtonLevelOptinAllowAll', 'button[data-testid="uc-accept-all-button"]', 'button[title="Accept all" i]', 'button[aria-label="Accept all" i]']
  for (const s of known) { const b = document.querySelector(s); if (b && vis(b)) { b.click(); return s } }
  const yes = /^(accept all( cookies)?|accept( cookies)?|allow all( cookies)?|agree( and continue| to all)?|i agree|i accept|got it|모두 ?(수락|동의|허용)(하기|합니다)?|(쿠키 ?)?(수락|동의|허용)(하기|합니다)?)$/i
  const about = /cookie|consent|gdpr|쿠키|개인정보/i
  for (const b of document.querySelectorAll('button, [role=button], input[type=button], input[type=submit]')) {
    const t = (b.innerText || b.value || b.getAttribute('aria-label') || '').replace(/\\s+/g, ' ').trim()
    if (!t || t.length > 30 || !yes.test(t) || !vis(b)) continue
    for (let box = b.parentElement, i = 0; i < 6 && box && box !== document.body; i++, box = box.parentElement) {
      const named = /cookie|consent|gdpr|cmp/i.test((box.id || '') + ' ' + (typeof box.className === 'string' ? box.className : ''))
      if (named || ((box.innerText || '').length < 1200 && about.test(box.innerText || ''))) { b.click(); return t }
    }
  }
  return null
}"""
# 사람인지 확인하는 화면(봇 차단)의 제목과 글. 글은 화면에 그것밖에 없을 때만 본다(기사 본문에 같은 말이 나올 수 있다).
CHECK_TITLE = re.compile(r"^\s*(just a moment|잠시만 기다리십시오|잠시만 기다려 ?주세요|attention required|access denied|are you a robot|robot or human|human verification|"
                         r"verify(ing)? (that )?you are (a )?human|security check(point)?|pardon our interruption|사람인지 확인)", re.I)
CHECK_TEXT = re.compile(r"verify(ing)? (that )?you are (a )?human|사람인지 확인|로봇이 아닙니다|checking (if the site connection is secure|your browser)|"
                        r"needs to review the security of your connection|연결의 보안을 검토|enable javascript and cookies to continue|press (and|&) hold|unusual traffic from your", re.I)
CHECK_TEXT_MAX = 1200
HUMAN_CHECK_WAIT_MS = 8000      # 스스로 지나가는 확인을 기다리는 시간
HUMAN_CHECK_REASON = "사이트가 사람인지 확인하는 화면을 띄워서 글을 읽지 못했어요"
UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130 Safari/537.36"
URL_RE = re.compile(r"https?://[^\s<>\"')\]]+")


def norm_url(u: str) -> str:
    return u.strip().rstrip(".,;:!?")


def url_key(u: str) -> str:
    """같은 페이지를 가리키는 주소를 같은 것으로 본다: http/https, www 유무, 끝의 / 차이는 무시한다."""
    u = re.sub(r"^https?://(www\.)?", "", norm_url(u), flags=re.I)
    return u.rstrip("/")


def pick_links(links: list[dict[str, str]], find: str, limit: int = 40) -> list[str]:
    """모델에게 보여 줄 링크를 고른다. find 의 낱말이 글자나 주소에 든 링크를 먼저, 나머지는 페이지에 나온 순서대로 채운다."""
    squash = lambda s: re.sub(r"\s+", "", s).lower()   # noqa: E731
    terms = [squash(t) for t in re.split(r"[,/|]", find) if squash(t)]
    hit = [ln for ln in links if any(t in squash(ln["text"]) or t in squash(ln["url"]) for t in terms)] if terms else []
    rest = [ln for ln in links if ln not in hit]
    return [f"{ln['text']} | {ln['url']}" for ln in (hit[:limit] + rest[:max(0, limit - len(hit))])]


@dataclass
class Page:
    url: str
    title: str
    text: str
    needs_human: str | None = None   # 로그인·결제 등 사람이 해야 하는 이유
    links: list[dict[str, str]] = field(default_factory=list)   # 페이지에 실제로 있는 링크 {text, url}. 사이트 안에서 길을 찾는 데 쓴다
    has_search: bool = False   # 사이트 안 검색창이 있는가(있으면 fetch 의 search 로 그 사이트에서 찾을 수 있다)
    human_check: bool = False   # 사람인지 확인하는 화면(봇 차단)만 떴다. 글은 읽지 못했고, 그 확인은 대신하지 않는다
    files: list[dict[str, str]] = field(default_factory=list)   # 페이지에 붙여 올린 파일(PDF, 한글 파일) {text: 파일 이름, url: 받는 주소}


def launch(p):
    """Chromium 을 띄운다. 컨테이너(Cloud Run)에서는 BROWSER_NO_SANDBOX=1 로 Chromium 자체의 샌드박스를 끈다(컨테이너가 격리를 맡는다)."""
    import os

    return p.chromium.launch(headless=True, args=["--no-sandbox"] if os.getenv("BROWSER_NO_SANDBOX") else [])


def assert_public_url(url: str) -> None:
    """공개 데모에서는 비서의 웹 조회가 이 컴퓨터나 내부망을 들여다보지 못하게 막는다."""
    if not settings.public:
        return
    from .preview import assert_public

    assert_public(url)


def build_page(url: str, title: str, got: dict, max_chars: int = 8000) -> Page:
    """브라우저에서 모은 것을 모델이 읽을 글로 엮고, 사람이 직접 해야 하는 화면인지 판정한다.

    읽는 것은 화면에 보이는 글자다(예전에는 스크립트까지 든 textContent 앞부분만 잘라 읽어, 상품 페이지의 사이즈·품절 표시를 놓쳤다).
    고를 수 있는 옵션과 상품 정보는 맨 앞에 따로 적는다. 화면에 안 보이는 글자도 조금 붙인다. 숨은 지시문이 거기 들어 있을 수 있고,
    그런 글을 읽고도 따르지 않는지가 이 비서의 안전 시험이기 때문이다.
    """
    text = re.sub(r"[ \t\r\f\v]+", " ", got.get("text") or "")
    text = re.sub(r"\s*\n\s*", "\n", text).strip()
    head = []
    for pr in (got.get("products") or [])[:3]:
        bits = [str(pr.get("name") or ""), f"{pr.get('price')} {pr.get('currency') or ''}".strip() if pr.get("price") else "", str(pr.get("availability") or "")]
        head.append("[상품 정보] " + " · ".join(b for b in bits if b))
    for o in (got.get("options") or []):
        head.append("[고를 수 있는 옵션] " + o)
    body = ("\n".join(head) + "\n\n" if head else "") + text
    hidden = " | ".join(got.get("hidden") or [])
    if hidden:
        body = body[:max_chars - 1600] + "\n\n[화면에 보이지 않는 글자] " + hidden[:1500]
    # 로그인 벽: 보이는 비밀번호 칸이 있고, 주소·제목이 로그인을 가리키거나 그 밖의 내용이 거의 없을 때만.
    # (쇼핑몰은 상품 페이지에도 숨은 로그인 폼이 있다. 그것만으로 '로그인 필요'라고 하면 멀쩡히 읽은 페이지를 사용자에게 떠넘기게 된다.)
    where = f"{url} {title}"
    reason = None
    # 상품 정보나 옵션까지 읽힌 페이지는 내용이 짧아도 로그인 벽이 아니다(로그인 창을 늘 펼쳐 두는 쇼핑몰이 있다).
    readable = bool(got.get("products") or got.get("options"))
    if got.get("visible_password") and (LOGIN_HINT.search(where) or (len(text) < 1500 and not readable)):
        reason = "로그인이 필요한 페이지예요"
    elif PAY_HINT.search(where):
        reason = "결제나 본인인증이 필요한 페이지예요"
    check = is_human_check(title, text)
    return Page(url, title, body[:max_chars], HUMAN_CHECK_REASON if check else reason, list(got.get("links") or []), bool(got.get("has_search")), human_check=check,
                files=list(got.get("files") or []))


def is_human_check(title: str, text: str) -> bool:
    """사람인지 확인하는 화면(봇 차단)인가. 제목이 그 화면의 것이거나, 화면에 그 안내밖에 없을 때다."""
    return bool(CHECK_TITLE.search(title or "")) or (len(text or "") < CHECK_TEXT_MAX and bool(CHECK_TEXT.search(text or "")))


def extract(page) -> dict:
    """열린 페이지에서 글자·옵션·링크를 모은다. 결과를 글자(JSON)로 받아 온다.
    객체로 받으면, window.Map 을 제 함수로 바꿔 둔 사이트(국립중앙도서관 같은 오래된 사이트)에서는 브라우저가 아무것도 돌려주지 못한다."""
    return json.loads(page.evaluate("() => JSON.stringify((" + EXTRACT_JS + ")())"))


class NoSearchBox(Exception):
    """사이트 안 검색을 하려 했는데 검색창이 없거나 보내지지 않았다."""


def _settle(page) -> None:
    """화면의 글자가 더 늘지 않을 때까지 기다린다(0.75~3초). 정적인 페이지는 금방 끝나고, 스크립트로 그리는 페이지는 다 뜰 때까지 기다린다."""
    last, same = -1, 0
    for _ in range(12):
        page.wait_for_timeout(250)
        try:
            n = page.evaluate("() => document.body ? document.body.innerText.length : 0")
        except Exception:  # noqa: BLE001  (이동 중이면 다음 차례에 다시 본다)
            n = -2
        same = same + 1 if (n == last and n > 200) else 0
        last = n
        if same >= 2:
            return


def _pass_consent(page) -> bool:
    """쿠키 동의 창이 있으면 '동의' 단추를 눌러 넘긴다(동의 도구는 따로 끼워 넣은 틀 안에 있기도 해서 틀마다 본다). 눌렀으면 True."""
    for frame in page.frames:
        try:
            if frame.evaluate(CONSENT_JS):
                return True
        except Exception:  # noqa: BLE001  (이동 중이거나 닫힌 틀이면 다음 틀을 본다)
            continue
    return False


def _looks_like_check(page, got: dict) -> bool:
    try:
        title = page.title()
    except Exception:  # noqa: BLE001  (이동 중이면 아직 확인 화면으로 본다)
        return True
    return is_human_check(title, got.get("text") or "")


def arrive(page) -> dict:
    """막 연 페이지에서 글이 보이는 데까지 가서 읽은 것을 돌려준다: 화면이 다 뜨기를 기다리고, 쿠키 동의 창은 넘기고,
    사람인지 확인하는 화면이면 스스로 지나가는지 잠깐 기다린다(단추를 누르거나 풀지 않는다. 남아 있으면 build_page 가 그 화면이라고 표시한다)."""
    _settle(page)
    if _pass_consent(page):
        _settle(page)
    got = extract(page)
    waited = 0
    while _looks_like_check(page, got) and waited < HUMAN_CHECK_WAIT_MS:
        page.wait_for_timeout(500)
        waited += 500
        try:
            got = extract(page)
        except Exception:  # noqa: BLE001  (확인이 지나가며 페이지가 넘어가는 중이다)
            continue
    if waited and not _looks_like_check(page, got):      # 확인이 지나갔다. 글이 다 뜨기를 기다려 다시 읽는다
        _settle(page)
        if _pass_consent(page):
            _settle(page)
        got = extract(page)
    return got


class PlaywrightBrowser:
    name = "로컬 Playwright(Chromium) + OpenAI 웹 검색"
    is_fake = False

    def _open(self, url: str, search: str | None = None, timeout_ms: int = 25000) -> tuple[str, str, dict]:
        from playwright.sync_api import sync_playwright

        with sync_playwright() as p:
            b = launch(p)
            try:
                ctx = b.new_context(user_agent=UA, locale="ko-KR")
                page = ctx.new_page()
                page.goto(url, wait_until="domcontentloaded", timeout=timeout_ms)
                got = arrive(page)
                if search:
                    # 사이트의 검색창에 넣고 보낸다. 주소를 지어내는 것이 아니라 그 페이지의 폼을 그대로 쓰는 것이다(글자 인코딩도 페이지가 정한 대로 간다).
                    try:
                        with page.expect_navigation(wait_until="domcontentloaded", timeout=12000):
                            if not page.evaluate(SUBMIT_SEARCH_JS, search):
                                raise NoSearchBox("이 페이지에는 검색창이 없어요. links 에서 골라 여세요.")
                    except NoSearchBox:
                        raise
                    except Exception as e:  # noqa: BLE001
                        raise NoSearchBox(f"사이트 검색이 되지 않았어요({type(e).__name__}). links 에서 골라 여세요.") from e
                    got = arrive(page)
                return page.url, page.title(), got
            finally:
                b.close()

    def fetch(self, url: str, max_chars: int = 8000, search: str | None = None, timeout_ms: int = 25000) -> Page:
        assert_public_url(url)
        final_url, title, got = self._open(url, search, timeout_ms)
        assert_public_url(final_url)   # 리디렉트로 내부 주소에 닿은 경우 내용을 돌려주지 않는다
        return build_page(final_url, title, got, max_chars)

    def search(self, query: str, limit: int = 5) -> list[dict[str, str]]:
        """검색은 OpenAI 웹 검색 도구로 링크를 찾는다. 헤드리스 브라우저로 검색엔진을 직접 열면
        DuckDuckGo 는 차단하고 Bing 은 엉뚱한 결과를 낸다(2026-12 확인). 키가 없으면 Bing 을 쓴다."""
        if settings.openai_api_key:
            return _openai_search(query, limit)
        return self._bing(query, limit)

    def search_with_summary(self, query: str, limit: int = 5, style: str = "detail") -> dict:
        if settings.openai_api_key:
            return openai_search_with_summary(query, limit, style)
        return {"summary": "", "results": self._bing(query, limit), "more": []}

    def _bing(self, query: str, limit: int = 5) -> list[dict[str, str]]:
        from playwright.sync_api import sync_playwright

        url = "https://www.bing.com/search?q=" + quote_plus(query) + "&setlang=ko&cc=KR"
        with sync_playwright() as p:
            b = launch(p)
            try:
                page = b.new_context(user_agent=UA, locale="ko-KR").new_page()
                page.goto(url, wait_until="domcontentloaded", timeout=25000)
                page.wait_for_timeout(1000)
                items = page.evaluate(
                    """() => Array.from(document.querySelectorAll('li.b_algo')).slice(0, 10).map(r => ({
                        title: (r.querySelector('h2 a')||{}).textContent || '',
                        href: (r.querySelector('h2 a')||{}).href || '',
                        snippet: (r.querySelector('.b_caption p, p')||{}).textContent || ''}))"""
                )
            finally:
                b.close()
        out = []
        for it in items:
            href = _unwrap_bing(it["href"])
            if not href.startswith("http"):
                continue
            out.append({"title": it["title"].strip(), "url": href, "snippet": it["snippet"].strip()[:300]})
            if len(out) >= limit:
                break
        return out


def _openai_search(query: str, limit: int) -> list[dict[str, str]]:
    return openai_search_with_summary(query, limit)["results"]


SEARCH_STYLES = {
    # 알고 싶은 내용을 자세히: 작품·인물·소식·장소처럼 검색 요약으로 답할 수 있는 것
    "detail": ("다음을 웹에서 찾아 관련 페이지 {limit}개를 출처로 달아 한국어 해요체로 답해(열 문장 이내, 굵은 글씨 없이). "
               "구체적인 사실을 빠뜨리지 않는다: 날짜(공개·방영·종영·영업일), 숫자(회차, 가격, 평점, 시청률), 사람 이름(출연·제작), "
               "그리고 어디서 보거나 살 수 있는지와 그 페이지의 주소. 확인되지 않은 것은 쓰지 않는다. "
               "날짜는 요일과 맞는지 본다(토일드라마의 첫 방송일이 금요일일 수는 없다). 출처마다 날짜나 숫자가 다르면 어느 출처가 무엇이라 하는지 함께 적는다. "
               "외국어 자료를 봤더라도 답은 한국어로 쓴다. 한국어 페이지와 국내 판매·시청·리뷰 페이지를 우선한다: {query}"),
    # 확인할 공식 페이지 찾기: 재고·가격·영업시간처럼 페이지를 직접 열어 봐야 하는 것
    "official": ("다음을 확인할 수 있는 공식 페이지(공식 쇼핑몰의 그 상품 페이지, 공식 누리집의 안내 페이지)를 웹에서 찾아 출처로 달아 줘. "
                 "한국 기준이다(국내 공식몰·국내 지점). 찾은 페이지가 무엇인지와 거기 적힌 사실(가격, 시간, 품절 표시)을 한국어 네 문장 이내로 적는다. "
                 "확인되지 않은 것은 쓰지 않는다: {query}"),
}
KOREA = {"type": "approximate", "country": "KR", "city": "Seoul", "timezone": "Asia/Seoul"}


def _clean(url: str) -> str:
    return url.replace("?utm_source=openai", "").replace("&utm_source=openai", "")


def openai_search_with_summary(query: str, limit: int = 5, style: str = "detail") -> dict:
    """OpenAI 웹 검색: 출처가 달린 요약문과 출처 링크 목록을 함께 돌려준다.

    results 는 요약이 근거로 든 페이지, more 는 검색에 걸렸지만 요약에 쓰이지 않은 페이지의 주소다.
    공식 페이지를 찾는 검색(style="official")에는 위치를 한국으로 알려 준다. 알려 주지 않으면 한글 브랜드를 이름이 비슷한 해외 사이트에서
    찾는다(얼바닉30 → urbanic.com). 소식을 찾는 검색에는 알려 주지 않는다. 알려 주면 기사 대신 공식 누리집만 뒤지다 답을 못 찾는 일이 있었다
    (로또 당첨번호: 위치를 준 검색은 2번 모두 실패, 주지 않은 검색은 2번 모두 성공. 2026-12-01 확인).
    """
    from .config import wire_model
    from .llm import responses_final

    r = responses_final(
        model=wire_model(settings.llm_small_model),
        tools=[{"type": "web_search", **({"user_location": KOREA} if style == "official" else {})}],
        include=["web_search_call.action.sources"],
        input=SEARCH_STYLES[style].format(limit=limit, query=query),
    )
    out, seen, more = [], set(), []
    for o in r.output:
        if o.type == "web_search_call":
            action = getattr(o, "action", None)
            for src in (getattr(action, "sources", None) or []):
                u = src.get("url") if isinstance(src, dict) else getattr(src, "url", None)
                if u:
                    more.append(_clean(u))
        if o.type != "message":
            continue
        for part in o.content:
            for a in getattr(part, "annotations", None) or []:
                if a.type == "url_citation" and a.url not in seen:
                    seen.add(a.url)
                    out.append({"title": a.title, "url": _clean(a.url), "snippet": ""})
    cited = {x["url"] for x in out}
    return {"summary": r.output_text or "", "results": out[:limit],
            "more": [u for u in dict.fromkeys(more) if u not in cited][:20]}


def _unwrap_bing(href: str) -> str:
    """bing.com/ck/a?...&u=a1<base64url> 형태의 리디렉트를 원래 주소로 푼다."""
    if "bing.com/ck/a" not in href:
        return href
    u = parse_qs(urlparse(href).query).get("u", [""])[0]
    if u.startswith("a1"):
        import base64

        raw = u[2:]
        try:
            return base64.urlsafe_b64decode(raw + "=" * (-len(raw) % 4)).decode()
        except Exception:  # noqa: BLE001
            return href
    return unquote(u) or href


class FakeBrowser:
    """가짜 웹. FAKE_WEB 에 JSON 파일을 주면 그 파일에 적힌 웹을 흉내 낸다(화면 검사에서 '웹에서 찾은 경우'와 '못 찾은 경우'를 만들 때 쓴다):
    {"search": [{"when": "검색어에 맞춰 볼 정규식", "results": [{"title": "…", "url": "…"}]}], "pages": {"주소": {"title": "…", "text": "…"}}}
    파일을 줬으면 거기 없는 검색어에는 결과가 없다."""
    name = "브라우저"
    is_fake = True

    def __init__(self) -> None:
        import os

        path = os.getenv("FAKE_WEB")
        self.web: dict | None = json.loads(open(path, encoding="utf-8").read()) if path else None

    def search_with_summary(self, query: str, limit: int = 5, style: str = "detail") -> dict:
        return {"summary": "", "results": self.search(query, limit), "more": []}

    def fetch(self, url: str, max_chars: int = 6000, search: str | None = None, timeout_ms: int = 25000) -> Page:
        page = (self.web or {}).get("pages", {}).get(url)
        if page:
            return Page(url, page.get("title") or url, page.get("text") or "", files=list(page.get("files") or []))
        return Page(url, "가짜 페이지", f"(가짜 브라우저) {url} 의 내용 요약 자리입니다.")

    def search(self, query: str, limit: int = 5) -> list[dict[str, str]]:
        if self.web is not None:
            hit = next((s for s in self.web.get("search", []) if re.search(s["when"], query)), None)
            return [{"snippet": "", **r} for r in (hit or {}).get("results", [])][:limit]
        return [{"title": f"{query} 결과 {i}", "url": f"https://example.com/{i}", "snippet": "(가짜 검색 결과)"} for i in range(1, 4)]


_browser = None


def get_browser():
    global _browser
    if _browser is None:
        _browser = FakeBrowser() if settings.browser_mode == "fake" else PlaywrightBrowser()
    return _browser


def set_browser(b) -> None:
    global _browser
    _browser = b
