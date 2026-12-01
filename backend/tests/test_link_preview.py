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
