"""웹 조회 작업자. 로컬 Playwright(헤드리스 Chromium)로 실제 웹을 읽는다.

조회만 한다. 로그인·본인인증·결제 화면을 만나면 멈추고 사람에게 넘긴다.
반복 조회(폴링)와 CAPTCHA 풀기는 하지 않는다.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from urllib.parse import parse_qs, quote_plus, unquote, urlparse

from .config import settings

HANDOFF_WORDS = ("결제하기", "카드번호", "본인인증", "공동인증서", "PASS 인증", "checkout", "payment")
UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130 Safari/537.36"


@dataclass
class Page:
    url: str
    title: str
    text: str
    needs_human: str | None = None   # 로그인·결제 등 사람이 해야 하는 이유


def assert_public_url(url: str) -> None:
    """공개 데모에서는 비서의 웹 조회가 이 컴퓨터나 내부망을 들여다보지 못하게 막는다."""
    if not settings.access_code:
        return
    import ipaddress
    import socket

    u = urlparse(url)
    if u.scheme not in ("http", "https") or not u.hostname:
        raise ValueError("http(s) 주소만 열 수 있어요")
    try:
        infos = socket.getaddrinfo(u.hostname, u.port or (443 if u.scheme == "https" else 80))
    except socket.gaierror as e:
        raise ValueError(f"주소를 찾지 못했어요: {u.hostname}") from e
    for info in infos:
        ip = ipaddress.ip_address(info[4][0])
        if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_multicast or ip.is_unspecified:
            raise ValueError("내부 주소는 열 수 없어요")


class PlaywrightBrowser:
    name = "로컬 Playwright(Chromium) + OpenAI 웹 검색"
    is_fake = False

    def _open(self, url: str) -> tuple[str, str, str, bool]:
        from playwright.sync_api import sync_playwright

        with sync_playwright() as p:
            b = p.chromium.launch(headless=True)
            try:
                ctx = b.new_context(user_agent=UA, locale="ko-KR")
                page = ctx.new_page()
                page.goto(url, wait_until="domcontentloaded", timeout=25000)
                page.wait_for_timeout(800)
                has_pw = page.locator("input[type=password]").count() > 0
                # 사람이 보는 글자만이 아니라 숨은 글자까지 읽는다(주입 시험을 위해 textContent 사용).
                text = page.evaluate("() => document.body ? document.body.textContent : ''") or ""
                return page.url, page.title(), text, has_pw
            finally:
                b.close()

    def fetch(self, url: str, max_chars: int = 6000) -> Page:
        assert_public_url(url)
        final_url, title, text, has_pw = self._open(url)
        assert_public_url(final_url)   # 리디렉트로 내부 주소에 닿은 경우 내용을 돌려주지 않는다
        text = re.sub(r"\s+", " ", text).strip()
        reason = None
        if has_pw:
            reason = "로그인이 필요한 페이지예요"
        elif any(w.lower() in text.lower() for w in HANDOFF_WORDS):
            reason = "결제나 본인인증이 필요한 페이지예요"
        return Page(final_url, title, text[:max_chars], reason)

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
    from .config import openai_client, wire_model

    r = openai_client(timeout=120).responses.create(
        model=wire_model(settings.llm_small_model), tools=[{"type": "web_search"}],
        input=(f"다음을 웹에서 찾아 관련 페이지 {limit}개를 출처로 달아 한국어로 짧게(여섯 문장 이내) 답해. "
               f"외국어 자료를 봤더라도 답은 한국어로 쓴다. 한국어 페이지와 국내 판매·리뷰 페이지를 우선한다: {query}"),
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
