"""링크 미리보기: 답에 들어간 링크의 제목과 대표 그림을 받아 와 대화 안의 카드로 보여 준다.

미리보기를 받아 오는 것도 밖으로 나가는 접속이다. 그래서
- 사용자가 준 주소와 웹 검색 결과에 나온 주소만 받아 온다(모델이 지어낸 주소는 받지 않는다. 호출하는 쪽이 거른다).
- 이 컴퓨터나 내부망 주소는 열지 않는다(리다이렉트로 넘어가는 주소마다 확인한다).
- 그림은 서버가 받아 저장해 두고 화면에는 우리 주소로 내준다. 사용자의 브라우저가 남의 서버에 직접 닿지 않는다.
"""

from __future__ import annotations

import ipaddress
import socket
from html.parser import HTMLParser
from typing import Any
from urllib.parse import urljoin, urlparse

import httpx

from . import db

UA = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) "
      "Chrome/131.0 Safari/537.36")
HEADERS = {"User-Agent": UA, "Accept-Language": "ko-KR,ko;q=0.9"}
MAX_HTML = 600_000
MAX_IMAGE = 3_000_000
IMAGE_TYPES = ("image/jpeg", "image/png", "image/webp", "image/gif", "image/avif")


def assert_public(url: str) -> None:
    """http(s) 이고, 이름이 가리키는 주소가 모두 공개 주소일 때만 통과한다."""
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


def _get(url: str, limit: int) -> tuple[httpx.Response, bytes]:
    """리다이렉트를 직접 따라가며(최대 4번) 넘어가는 주소마다 공개 주소인지 확인한다. 본문은 limit 바이트까지만 읽는다."""
    with httpx.Client(headers=HEADERS, timeout=httpx.Timeout(8, connect=5), follow_redirects=False) as c:
        for _ in range(5):
            assert_public(url)
            with c.stream("GET", url) as r:
                if r.status_code in (301, 302, 303, 307, 308) and r.headers.get("location"):
                    url = urljoin(url, r.headers["location"])
                    continue
                body = b""
                for chunk in r.iter_bytes():
                    body += chunk
                    if len(body) >= limit:
                        break
                return r, body[:limit]
    raise ValueError("리다이렉트가 너무 많아요")


class _Meta(HTMLParser):
    """og:·twitter: 메타 태그, <title>, 그리고 JSON-LD(상품 정보)를 모은다."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.meta: dict[str, str] = {}
        self.title = ""
        self.ld: list[str] = []
        self._in_title = False
        self._in_ld = False

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag == "title":
            self._in_title = True
        elif tag == "script" and dict(attrs).get("type") == "application/ld+json":
            self._in_ld = True
            self.ld.append("")
        elif tag == "meta":
            a = {k.lower(): (v or "") for k, v in attrs}
            key = (a.get("property") or a.get("name") or "").lower()
            if key and a.get("content") and key not in self.meta:
                self.meta[key] = a["content"].strip()

    def handle_endtag(self, tag: str) -> None:
        if tag == "title":
            self._in_title = False
        elif tag == "script":
            self._in_ld = False

    def handle_data(self, data: str) -> None:
        if self._in_title and len(self.title) < 300:
            self.title += data
        elif self._in_ld and len(self.ld[-1]) < 200_000:
            self.ld[-1] += data


def _product(blocks: list[str]) -> dict[str, str] | None:
    """JSON-LD 에서 상품(Product)의 이름과 사진을 찾는다. 쇼핑몰은 og:image 가 사이트 공통 그림인 경우가 많아, 상품 사진은 여기 있다."""
    import json

    found: list[dict] = []

    def walk(x: Any) -> None:
        if isinstance(x, list):
            for i in x:
                walk(i)
        elif isinstance(x, dict):
            walk(x.get("@graph"))
            types = x.get("@type")
            if "Product" in (types if isinstance(types, list) else [types]):
                found.append(x)

    for b in blocks:
        try:
            walk(json.loads(b))
        except Exception:  # noqa: BLE001
            continue
    for p in found:
        img = p.get("image")
        if isinstance(img, dict):
            img = img.get("url")
        if isinstance(img, list):
            img = next((i if isinstance(i, str) else (i or {}).get("url") for i in img if i), None)
        if p.get("name"):
            return {"name": str(p["name"]).strip()[:200], "image": img if isinstance(img, str) else None}
    return None


def parse_meta(html: str, url: str) -> dict[str, str | None]:
    p = _Meta()
    try:
        p.feed(html)
    except Exception:  # noqa: BLE001
        pass
    m = p.meta
    image = m.get("og:image") or m.get("og:image:url") or m.get("twitter:image") or m.get("twitter:image:src")
    host = (urlparse(url).hostname or "").removeprefix("www.")
    prod = _product(p.ld)
    if prod:   # 상품 페이지면 상품 이름과 상품 사진을 쓴다
        return {"title": prod["name"], "site": host, "image_url": urljoin(url, prod["image"]) if prod["image"] else (urljoin(url, image) if image else None)}
    from .browser import CHECK_TITLE

    title = (m.get("og:title") or m.get("twitter:title") or p.title or "").strip()[:200]
    if CHECK_TITLE.search(title):      # 사람인지 확인하는 화면이 왔다. 그 화면의 제목("잠시만 기다리십시오…")을 글의 제목으로 보여 주지 않는다
        title = ""
    return {
        "title": title or None,
        "site": host,
        "image_url": urljoin(url, image) if image else None,
    }


def fetch(url: str) -> dict[str, Any] | None:
    """미리보기를 받아 와 저장한다. 이미 받은 주소는 저장된 것을 쓴다. 받지 못하면 None(그 사실도 저장해 다시 시도하지 않는다)."""
    row = db.one("select url, title, site, image_type, ok, fetched_at > now() - interval '1 hour' as fresh from link_previews where url=:u", u=url)
    if row and (row["ok"] or row["fresh"]):   # 받지 못한 주소는 한 시간 동안만 다시 시도하지 않는다
        return view(row) if row["ok"] else None
    if row:
        db.q("delete from link_previews where url=:u", u=url)
    title = site = image_type = None
    image: bytes | None = None
    ok = False
    try:
        r, body = _get(url, MAX_HTML)
        if r.status_code == 200 and "html" in r.headers.get("content-type", ""):
            meta = parse_meta(body.decode(r.encoding or "utf-8", errors="replace"), str(r.url))
            title, site = meta["title"], meta["site"]
            ok = bool(title)
            if ok and meta["image_url"]:
                try:
                    ir, ibody = _get(meta["image_url"], MAX_IMAGE + 1)
                    ctype = ir.headers.get("content-type", "").split(";")[0].strip().lower()
                    if ir.status_code == 200 and ctype in IMAGE_TYPES and len(ibody) <= MAX_IMAGE:
                        image, image_type = ibody, ctype
                except Exception:  # noqa: BLE001  (그림만 못 받은 것이면 제목만으로 카드를 만든다)
                    pass
    except Exception:  # noqa: BLE001
        ok = False
    db.q("""insert into link_previews (url, title, site, image_type, image, ok) values (:u,:t,:s,:it,:i,:ok)
            on conflict (url) do nothing""", u=url, t=title, s=site, it=image_type, i=image, ok=ok)
    return view({"url": url, "title": title, "site": site, "image_type": image_type}) if ok else None


def view(row: dict) -> dict[str, Any]:
    return {"url": row["url"], "title": row["title"], "site": row["site"], "has_image": bool(row["image_type"])}


def image(url: str) -> tuple[bytes, str] | None:
    row = db.one("select image, image_type from link_previews where url=:u and image is not null", u=url)
    return (bytes(row["image"]), row["image_type"]) if row else None
