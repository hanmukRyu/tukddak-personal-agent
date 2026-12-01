"""웹 조회 작업자. 로컬 Playwright(헤드리스 Chromium)로 실제 웹을 읽는다.

조회만 한다. 로그인·본인인증·결제 화면을 만나면 멈추고 사람에게 넘긴다.
반복 조회(폴링)와 CAPTCHA 풀기는 하지 않는다.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from urllib.parse import parse_qs, quote_plus, unquote, urlparse

from .config import settings

# 결제·본인인증 '화면'을 가리키는 주소·제목의 낱말. 상품 페이지에도 "결제하기" 버튼은 있으므로 본문의 낱말만으로는 판정하지 않는다.
PAY_HINT = re.compile(r"checkout|payment|/pay\b|/order(?!s?/?list)|orderform|결제|주문서|본인인증|인증서", re.I)
LOGIN_HINT = re.compile(r"login|signin|sign-in|logon|/member/|로그인", re.I)

# 화면에 보이는 글자, 고를 수 있는 옵션(사이즈·색, 품절 여부), 상품 정보(JSON-LD), 숨은 글자를 따로 모은다.
EXTRACT_JS = """() => {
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
    const u = a.href.split('#')[0]
    if (!/^https?:/.test(u) || u === here || u.length > 220 || seen.has(u)) continue
    const t = ((a.innerText || '').trim() || (a.textContent || '').trim() || a.querySelector('img')?.alt || a.title || '').replace(/\\s+/g, ' ').trim().slice(0, 60)
    if (!t) continue
    seen.add(u); links.push({text: t, url: u})
    if (links.length >= 400) break
  }
  return {text: document.body ? document.body.innerText : '', options, products, hidden: hidden.slice(0, 8), visible_password: pw, links}
}"""
UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130 Safari/537.36"


@dataclass
class Page:
    url: str
    title: str
    text: str
    needs_human: str | None = None   # 로그인·결제 등 사람이 해야 하는 이유
    links: list[dict[str, str]] = field(default_factory=list)   # 페이지에 실제로 있는 링크 {text, url}. 사이트 안에서 길을 찾는 데 쓴다


def assert_public_url(url: str) -> None:
    """공개 데모에서는 비서의 웹 조회가 이 컴퓨터나 내부망을 들여다보지 못하게 막는다."""
    if not settings.access_code:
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
    if got.get("visible_password") and (LOGIN_HINT.search(where) or len(text) < 1500):
        reason = "로그인이 필요한 페이지예요"
    elif PAY_HINT.search(where):
        reason = "결제나 본인인증이 필요한 페이지예요"
    return Page(url, title, body[:max_chars], reason, list(got.get("links") or []))


class PlaywrightBrowser:
    name = "로컬 Playwright(Chromium) + OpenAI 웹 검색"
    is_fake = False

    def _open(self, url: str) -> tuple[str, str, dict]:
        from playwright.sync_api import sync_playwright

        with sync_playwright() as p:
            b = p.chromium.launch(headless=True)
            try:
                ctx = b.new_context(user_agent=UA, locale="ko-KR")
                page = ctx.new_page()
                page.goto(url, wait_until="domcontentloaded", timeout=25000)
                page.wait_for_timeout(1500)
                return page.url, page.title(), page.evaluate(EXTRACT_JS)
            finally:
                b.close()

    def fetch(self, url: str, max_chars: int = 8000) -> Page:
        assert_public_url(url)
        final_url, title, got = self._open(url)
        assert_public_url(final_url)   # 리디렉트로 내부 주소에 닿은 경우 내용을 돌려주지 않는다
        return build_page(final_url, title, got, max_chars)

    def search(self, query: str, limit: int = 5) -> list[dict[str, str]]:
        """검색은 OpenAI 웹 검색 도구로 링크를 찾는다. 헤드리스 브라우저로 검색엔진을 직접 열면
        DuckDuckGo 는 차단하고 Bing 은 엉뚱한 결과를 낸다(2026-12 확인). 키가 없으면 Bing 을 쓴다."""
        if settings.openai_api_key:
            return _openai_search(query, limit)
        return self._bing(query, limit)

    def search_with_summary(self, query: str, limit: int = 5) -> dict:
        if settings.openai_api_key:
            return openai_search_with_summary(query, limit)
        return {"summary": "", "results": self._bing(query, limit)}

    def _bing(self, query: str, limit: int = 5) -> list[dict[str, str]]:
        from playwright.sync_api import sync_playwright

        url = "https://www.bing.com/search?q=" + quote_plus(query) + "&setlang=ko&cc=KR"
        with sync_playwright() as p:
            b = p.chromium.launch(headless=True)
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


def openai_search_with_summary(query: str, limit: int = 5) -> dict:
    """OpenAI 웹 검색: 출처가 달린 요약문과 출처 링크 목록을 함께 돌려준다."""
    from .config import wire_model
    from .llm import responses_final

    r = responses_final(
        model=wire_model(settings.llm_small_model), tools=[{"type": "web_search"}],
        input=(f"다음을 웹에서 찾아 관련 페이지 {limit}개를 출처로 달아 한국어 해요체로 답해(열 문장 이내, 굵은 글씨 없이). "
               "구체적인 사실을 빠뜨리지 않는다: 날짜(공개·방영·종영·영업일), 숫자(회차, 가격, 평점, 시청률), 사람 이름(출연·제작), "
               "그리고 어디서 보거나 살 수 있는지와 그 페이지의 주소. 확인되지 않은 것은 쓰지 않는다. "
               f"외국어 자료를 봤더라도 답은 한국어로 쓴다. 한국어 페이지와 국내 판매·시청·리뷰 페이지를 우선한다: {query}"),
    )
    out, seen = [], set()
    for o in r.output:
        if o.type != "message":
            continue
        for part in o.content:
            for a in getattr(part, "annotations", None) or []:
                if a.type == "url_citation" and a.url not in seen:
                    seen.add(a.url)
                    url = a.url.replace("?utm_source=openai", "").replace("&utm_source=openai", "")
                    out.append({"title": a.title, "url": url, "snippet": ""})
    return {"summary": r.output_text or "", "results": out[:limit]}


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
    name = "브라우저"
    is_fake = True

    def search_with_summary(self, query: str, limit: int = 5) -> dict:
        return {"summary": "", "results": self.search(query, limit)}

    def fetch(self, url: str, max_chars: int = 6000) -> Page:
        return Page(url, "가짜 페이지", f"(가짜 브라우저) {url} 의 내용 요약 자리입니다.")

    def search(self, query: str, limit: int = 5) -> list[dict[str, str]]:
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
