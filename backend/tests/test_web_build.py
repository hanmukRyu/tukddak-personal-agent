"""열어 둔 화면이 새로 배포된 화면으로 바뀌게 하는 약속: 서버가 지금 내주는 화면의 빌드 번호를 API 응답마다 알리고,
화면의 첫 문서(index.html)는 브라우저가 올 때마다 새것인지 묻게 한다."""

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app import auth, main, webbuild

PAGE = '<!doctype html><html><head><meta name="build" content="0123abcd4567"></head><body><script src="/assets/index-aaaa.js"></script></body></html>'


@pytest.fixture
def dist(tmp_path):
    (tmp_path / "assets").mkdir()
    (tmp_path / "index.html").write_text(PAGE, encoding="utf-8")
    (tmp_path / "assets" / "index-aaaa.js").write_text("console.log(1)", encoding="utf-8")
    return tmp_path


def test_build_id_is_read_from_the_built_page(dist, tmp_path_factory):
    assert webbuild.build_id(dist) == "0123abcd4567"
    # 빌드 번호가 없는 화면(예전 빌드)이나 아직 빌드하지 않은 폴더에서는 번호가 없다
    (dist / "index.html").write_text("<!doctype html><html><head></head></html>", encoding="utf-8")
    assert webbuild.build_id(dist) is None
    assert webbuild.build_id(tmp_path_factory.mktemp("empty")) is None


def test_every_api_answer_carries_the_build_id(monkeypatch):
    monkeypatch.setattr(main, "WEB_BUILD", "0123abcd4567")
    c = TestClient(main.app)
    assert c.get("/api/auth/config").headers["x-web-build"] == "0123abcd4567"
    assert c.get("/api/status").headers["x-web-build"] == "0123abcd4567"


def test_a_refused_answer_carries_it_too(monkeypatch):
    """로그인이 끝난 화면도 새 화면으로 바뀔 수 있어야 한다."""
    monkeypatch.setattr(main, "WEB_BUILD", "0123abcd4567")
    monkeypatch.setattr(auth.cfg, "required", True)
    r = TestClient(main.app).get("/api/status")
    assert r.status_code == 401 and r.headers["x-web-build"] == "0123abcd4567"


def test_no_header_without_a_build_id(monkeypatch):
    monkeypatch.setattr(main, "WEB_BUILD", None)
    assert "x-web-build" not in TestClient(main.app).get("/api/auth/config").headers


def test_the_page_is_always_rechecked_and_assets_are_kept(dist):
    app = FastAPI()
    webbuild.mount(app, dist)
    c = TestClient(app)
    page = c.get("/")
    assert page.status_code == 200 and page.headers["cache-control"] == "no-cache"
    assert c.get("/index.html").headers["cache-control"] == "no-cache"
    # 다시 물었을 때 그대로면 304 로 답하고, 그 답도 다음에 또 묻게 한다
    again = c.get("/", headers={"if-none-match": page.headers["etag"]})
    assert again.status_code == 304 and again.headers["cache-control"] == "no-cache"
    # 이름에 내용의 해시가 든 파일은 내용이 바뀌면 이름도 바뀐다. 오래 두고 쓰게 한다
    assert c.get("/assets/index-aaaa.js").headers["cache-control"] == "public, max-age=31536000, immutable"
