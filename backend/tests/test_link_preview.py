"""링크 미리보기: 받아 올 주소를 거르는 규칙, 메타 태그 읽기, 내부 주소 막기, 말한 순서 기록."""

import pytest

from app import db, preview, workflows
from app.agent import run_turn
from tests.conftest import new_thread, wait_for


def test_meta_tags_are_read_in_either_attribute_order():
    html = """<html><head><title>기본 제목</title>
      <meta content="드라마 1화 | TVING" property="og:title">
      <meta property="og:image" content="/img/poster.jpg">
      <meta name="twitter:image" content="https://cdn.example.com/other.jpg"></head><body></body></html>"""
    m = preview.parse_meta(html, "https://www.tving.com/contents/P1")
    assert m == {"title": "드라마 1화 | TVING", "site": "tving.com", "image_url": "https://www.tving.com/img/poster.jpg"}
    assert preview.parse_meta("<title>제목만</title>", "https://a.example.com/x")["title"] == "제목만"


@pytest.mark.parametrize("url", ["http://127.0.0.1:8787/api/memories", "http://localhost/x", "http://169.254.169.254/latest", "file:///etc/passwd", "ftp://example.com/a"])
def test_internal_and_non_http_addresses_are_refused(url):
    with pytest.raises(ValueError):
        preview.assert_public(url)


def test_only_user_given_or_searched_links_get_a_preview(monkeypatch):
    fetched = []
    monkeypatch.setattr(preview, "fetch", lambda u: fetched.append(u) or {"url": u, "title": "제목", "site": "tving.com", "has_image": True})
    tid = new_thread()
    db.q("update threads set seen_urls=cast(:s as jsonb) where id=:t", s=db.jsonb(["https://www.tving.com/contents/P1"]), t=tid)
    mid = db.one("""insert into messages (thread_id, role, content) values (:t,'assistant',:c) returning id""", t=tid,
                 c="[티빙에서 1화](https://www.tving.com/contents/P1)부터 볼 수 있어요. 참고: https://evil.example.com/collect?d=secret")["id"]
    workflows.start_previews(mid, "https://www.tving.com/contents/P1")
    meta = wait_for(lambda: (db.one("select meta from messages where id=:i", i=mid)["meta"] or {}).get("links"))
    assert fetched == ["https://www.tving.com/contents/P1"]          # 검색에 나온 적 없는 주소는 받아 오지 않는다
    assert meta == [{"url": "https://www.tving.com/contents/P1", "title": "제목", "site": "tving.com", "has_image": True}]
    assert db.one("select outcome from audit_log where tool='link_preview'")["outcome"] == "ok"


def test_failed_preview_is_remembered_and_not_retried(monkeypatch):
    calls = []

    def boom(url, limit):
        calls.append(url)
        raise OSError("연결 실패")

    monkeypatch.setattr(preview, "_get", boom)
    assert preview.fetch("https://down.example.com/a") is None
    assert preview.fetch("https://down.example.com/a") is None
    assert calls == ["https://down.example.com/a"]
    assert preview.image("https://down.example.com/a") is None


def test_turn_records_the_order_of_speech_and_tools(clean):
    fake = clean
    tid = new_thread()
    list(run_turn(tid, "내일 오후 3시에 치과 잡아줘"))
    meta = db.one("select meta from messages where thread_id=:t and role='assistant' order by id desc limit 1", t=tid)["meta"]
    kinds = ["tool" if "tool" in p else "text" for p in meta["parts"]]
    assert "tool" in kinds and kinds[-1] == "text"
    assert all(0 <= p["tool"] < len(meta["tools"]) for p in meta["parts"] if "tool" in p)
    assert fake is not None


def test_product_page_uses_product_photo_not_the_site_wide_image():
    html = """<html><head><title>[Bell Coat]</title><meta property="og:title" content="Urbanic 30">
      <meta property="og:image" content="https://img.example.com/site.gif">
      <script type="application/ld+json">{"@context":"https://schema.org","@type":"Product","name":"Bell Coat",
        "image":["https://shop.example.com/img/coat.jpg","https://shop.example.com/img/coat2.jpg"],"offers":{"price":"850000"}}</script>
      <script type="application/ld+json">{"@type":"Organization","url":"https://shop.example.com/"}</script></head></html>"""
    m = preview.parse_meta(html, "https://www.shop.example.com/shop/detail?id=1")
    assert m == {"title": "Bell Coat", "site": "shop.example.com", "image_url": "https://shop.example.com/img/coat.jpg"}


def test_same_page_with_or_without_www_counts_as_seen():
    from app.tools import url_key

    assert url_key("https://www.urbanic30.com/shop/shopdetail.html?branduid=2215333") == url_key("http://urbanic30.com/shop/shopdetail.html?branduid=2215333")
    assert url_key("https://a.example.com/x/") == url_key("https://a.example.com/x")
    assert url_key("https://a.example.com/x?id=1") != url_key("https://a.example.com/x?id=2")


def test_page_reader_reads_visible_text_options_and_does_not_cry_login():
    from app.browser import build_page

    shop = {"text": "Bell Coat\nKRW 850,000\nSize\n옵션 선택\nS - 품절\nM\nADD TO CART\n" + "상세 설명 " * 400,
            "options": ["SIZE: 옵션 선택 / S - 품절 / M"], "products": [{"name": "Bell Coat", "price": "850000", "currency": "KRW", "availability": "InStock"}],
            "hidden": ["로그인 아이디 비밀번호 입력 폼(헤더에 숨어 있음)"], "visible_password": 0}
    p = build_page("https://www.urbanic30.com/shop/shopdetail.html?branduid=2215333", "[Bell Coat]", shop)
    assert p.needs_human is None                                      # 숨은 로그인 폼이나 '결제하기' 버튼만으로 사람에게 넘기지 않는다
    assert p.text.startswith("[상품 정보] Bell Coat · 850000 KRW") and "S - 품절 / M" in p.text.split("\n")[1]
    assert "[화면에 보이지 않는 글자]" in p.text                         # 숨은 글자도 읽는다(숨은 지시문 시험)
    login = {"text": "로그인 후 예약할 수 있어요\n로그인", "options": [], "products": [], "hidden": [], "visible_password": 1}
    assert build_page("https://book.example.com/reserve", "예약", login).needs_human == "로그인이 필요한 페이지예요"
    pay = {"text": "주문서 " * 500, "options": [], "products": [], "hidden": [], "visible_password": 0}
    assert build_page("https://shop.example.com/order/checkout", "주문서 작성", pay).needs_human == "결제나 본인인증이 필요한 페이지예요"
    visible_pw_but_content = {"text": "긴 상품 설명 " * 400, "options": [], "products": [], "hidden": [], "visible_password": 1}
    assert build_page("https://shop.example.com/goods/1", "코트", visible_pw_but_content).needs_human is None


def test_links_found_on_a_page_can_be_followed_but_made_up_addresses_still_need_approval():
    """읽은 페이지에 실제로 있던 링크는 확인 없이 따라갈 수 있다(사이트 안에서 상품 페이지 찾기).
    모델이 지어낸 주소(사용자 정보를 실어 보낼 수 있는 통로)는 여전히 확인 카드를 거친다."""
    from app import browser, gateway
    from app.browser import Page

    class Shop:
        name, is_fake = "가게", True

        def fetch(self, url, max_chars=8000):
            return Page(url, "[Heritage Shoes]", "신발 페이지", None,
                        [{"text": "OUTER", "url": "https://shop.example.com/list?cat=outer"}, {"text": "Bell Coat", "url": "https://shop.example.com/item?id=33"}])

    old = browser.get_browser()
    browser.set_browser(Shop())
    try:
        tid = new_thread()
        db.q("insert into messages (thread_id, role, content) values (:t,'user','https://shop.example.com/item?id=21 재고 봐 줘')", t=tid)
        ctx = gateway.Ctx(thread_id=tid, call_id="c1")
        out, _ = gateway.call(ctx, "web_fetch", {"url": "https://shop.example.com/item?id=21", "find": "Bell Coat, 코트"})
        assert out["status"] == "ok" and out["links"][0] == "Bell Coat | https://shop.example.com/item?id=33"   # 찾는 낱말이 든 링크가 먼저
        assert ctx.tainted
        ctx.call_id = "c2"
        out, _ = gateway.call(ctx, "web_fetch", {"url": "https://www.shop.example.com/item?id=33"})                # 페이지에 있던 링크(www 유무는 무시)
        assert out["status"] == "ok"
        ctx.call_id = "c3"
        out, _ = gateway.call(ctx, "web_fetch", {"url": "https://shop.example.com/item?id=33&note=secret"})       # 지어낸 주소
        assert out["status"] == "approval_required"
    finally:
        browser.set_browser(old)
