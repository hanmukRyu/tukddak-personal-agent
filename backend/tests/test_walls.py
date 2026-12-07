"""글 앞을 막는 화면: 쿠키 동의 창은 스스로 넘기고, 사람인지 확인하는 화면은 풀지 않되 그것을 글로 착각하지 않는다.

2026-12-05 stage 에서 있었던 일. 비서가 추천한 AP 기사를 자료로 받으려 했는데 서버의 브라우저에는 "잠시만 기다리십시오…"(사람 확인 화면)만 떴다.
브라우저는 그 화면의 글자를 기사 본문인 것처럼 돌려줬고, 비서는 "보안 확인 화면만 읽혀서 넣을 수 없어요. 원문을 붙여 넣어 주세요"라며 일을 선생님께 돌려보냈다.
- 주소를 읽는 길(browser.fetch)은 페이지를 열어 글자를 긁기만 했다. 단추를 누르면 넘어가는 동의 창도, 잠깐 기다리면 지나가는 확인도 넘기지 못했다.
- 사람 확인 화면인지 가리지 않아서, 비서는 다른 길(같은 기사를 실은 다른 곳)을 찾아볼 계기가 없었다.
실제 Chromium 으로 본다(없으면 건너뛴다).
"""

import os

import pytest

from app import agent, browser, db, materials
from app.tools import HUMAN_CHECK_NOTE
from app.browser import Page, get_browser, set_browser
from evals.tukddak_stub import TEACHER
from tests.test_generation import tk  # noqa: F401
from tests.test_materials import call, say, thread_of

ARTICLE = ("Congress returned to Washington this week facing a deadline to fund the government, and lawmakers from both parties said the talks "
           "would turn on how much say the legislature keeps over military policy. ") * 6


def test_blocked_article_guidance_distinguishes_a_candidate_from_the_original():
    # 실제 모델의 양성/음성 행동은 blocked-article 회귀 평가에서 확인한다.
    assert "제목이 같으면 같은 글로 보고" not in HUMAN_CHECK_NOTE
    for rule in ("재게시", "원 출처", "확인하지 못했다", "대신", "확인받기 전에는", "해석"):
        assert rule in HUMAN_CHECK_NOTE
    assert "web_lookup" in HUMAN_CHECK_NOTE and "material_open_url" in HUMAN_CHECK_NOTE

CONSENT = f"""<html><head><title>Budget talks resume | Wire News</title></head><body>
<div id="wall" style="position:fixed;inset:0;background:#fff">
  <div class="cookie-banner"><p>We use cookies to improve your experience. Read our privacy policy.</p>
  <button onclick="window.declined=1">Reject all</button>
  <button id="yes" onclick="document.getElementById('wall').remove(); document.getElementById('story').style.display='block'; window.accepted=1">Accept all</button></div>
</div>
<article id="story" style="display:none"><h1>Budget talks resume</h1><p>{ARTICLE}</p></article></body></html>"""
CHECK = """<html><head><title>잠시만 기다리십시오…</title></head><body><h1>news.example.com</h1>
<p>사람인지 확인하십시오. 이 작업은 몇 초 정도 걸릴 수 있습니다.</p>
<label><input type="checkbox" onclick="window.solved=1"> 사람입니다</label><button onclick="window.solved=1">Verify you are human</button>
<p>news.example.com에서 계속하려면 연결의 보안을 검토해야 합니다.</p></body></html>"""
PASSING = f"""<html><head><title>Just a moment...</title></head><body><p>Checking your browser before accessing news.example.com.</p>
<script>setTimeout(() => {{ document.title = 'Budget talks resume | Wire News'; document.body.innerHTML = '<article><h1>Budget talks resume</h1><p>{ARTICLE}</p></article>' }}, 1500)</script>
</body></html>"""
PLAIN = f"""<html><head><title>How a security check changed air travel | Wire News</title></head><body><article>
<p>Airports ask travellers to verify you are human at automated gates, and cookies are sold in every terminal.</p><p>{ARTICLE}</p>
<button onclick="window.clicked=1">Accept</button></article></body></html>"""


def opened(html: str, then=None):
    """그 페이지를 실제 Chromium 으로 열어, 주소를 읽는 길이 하는 대로 들어간 뒤의 것을 돌려준다: (읽은 것, 만든 Page, 페이지에서 잰 값)."""
    sync_api = pytest.importorskip("playwright.sync_api")
    with sync_api.sync_playwright() as p:
        if not os.path.exists(p.chromium.executable_path):
            pytest.skip("chromium 이 없다")
        b = p.chromium.launch(headless=True)
        try:
            page = b.new_page()
            page.route("https://news.example.com/story", lambda r: r.fulfill(content_type="text/html; charset=utf-8", body=html))
            page.goto("https://news.example.com/story")
            got = browser.arrive(page)
            return got, browser.build_page(page.url, page.title(), got, 24000), page.evaluate(then or "() => null")
        finally:
            b.close()


def test_a_cookie_consent_wall_is_clicked_through_to_the_article():
    got, page, state = opened(CONSENT, "() => ({accepted: window.accepted || 0, declined: window.declined || 0})")
    assert state == {"accepted": 1, "declined": 0}
    assert "Congress returned to Washington" in page.text and not page.needs_human and not page.human_check


def test_a_human_check_is_not_solved_and_not_mistaken_for_the_article(monkeypatch):
    monkeypatch.setattr(browser, "HUMAN_CHECK_WAIT_MS", 1000)
    got, page, solved = opened(CHECK, "() => window.solved || 0")
    assert solved == 0                                   # 확인 단추와 체크 상자는 누르지 않는다
    assert page.human_check and "사람인지 확인" in page.needs_human


def test_a_check_that_passes_by_itself_is_waited_for():
    got, page, _ = opened(PASSING)
    assert not page.human_check and not page.needs_human and "Congress returned to Washington" in page.text


def test_an_ordinary_article_is_left_alone():
    got, page, clicked = opened(PLAIN, "() => window.clicked || 0")
    assert not page.human_check and not page.needs_human and "Airports ask travellers" in page.text
    assert clicked == 0                                  # 동의 창이 아닌 곳의 단추는 누르지 않는다


def test_titles_of_check_screens():
    for title in ("Just a moment...", "잠시만 기다리십시오…", "Attention Required! | Cloudflare", "Access Denied", "Are you a robot?"):
        assert browser.is_human_check(title, "x" * 5000), title
    assert not browser.is_human_check("Senate passes budget | AP News", ARTICLE)


def test_a_check_screen_title_is_not_shown_as_the_link_title():
    from app import preview

    assert preview.parse_meta("<html><head><title>잠시만 기다리십시오…</title></head></html>", "https://apnews.com/article/x")["title"] is None
    assert preview.parse_meta("<html><head><title>Senate passes budget | AP News</title></head></html>", "https://apnews.com/article/x")["title"] == "Senate passes budget | AP News"


class Blocked:
    """사람 확인 화면을 띄우는 사이트와, 같은 기사를 받아 실은 다른 사이트."""
    name, is_fake = "가짜", True

    def __init__(self):
        self.opened: list[str] = []

    def fetch(self, url, max_chars=8000, search=None, timeout_ms=25000):
        self.opened.append(url)
        if "apnews.example" in url:
            return Page(url, "잠시만 기다리십시오…", "사람인지 확인하십시오.", needs_human=browser.HUMAN_CHECK_REASON, human_check=True)
        return Page(url, "Budget talks resume", ARTICLE)

    def search_with_summary(self, query, limit=5, style="detail"):
        return {"summary": "", "results": [], "more": []}


def test_a_blocked_address_is_reported_as_blocked_with_another_way_to_try(tk):  # noqa: F811
    tid = thread_of(say(tk.c, "미국 정치 기사 하나 추천해 줘"))
    old, site = get_browser(), Blocked()
    set_browser(site)
    try:
        out, ui = call("material_open_url", {"url": "https://apnews.example/article/budget"}, tid)
        assert out["status"] == "error" and out["human_check"] is True and "ui_card" not in out      # 읽은 것으로 치지 않고, 선생님께 떠넘기는 카드도 띄우지 않는다
        assert "web_lookup" in out["message"] and "material_open_url" in out["message"] and "풀" in out["message"]
        assert ui["summary"] == "사람인지 확인하는 화면이 떠서 글을 읽지 못했어요"
        with db.acting_as(TEACHER):
            assert db.q("select 1 as x from attachments where thread_id=:t", t=tid) == []                # 확인 화면의 글자가 자료로 남지 않는다
        read, _ = call("web_fetch", {"url": "https://apnews.example/article/budget"}, tid)            # 페이지를 읽는 도구도 확인 화면을 내용으로 넘기지 않는다
        assert read["status"] == "error" and read["human_check"] is True and "ui_card" not in read and "content" not in read
        again, _ = call("material_open_url", {"url": "https://wire.example/budget-talks-resume"}, tid)   # 같은 기사를 실은 다른 곳은 읽힌다
        assert again["status"] == "ok" and again["attachment_id"]
        with db.acting_as(TEACHER):
            assert materials.get(again["attachment_id"])["kind"] == "url"
    finally:
        set_browser(old)
    # 다음 걸음은 막힌 그 자리에서 도구 결과가 알려 준다. 지시문에는 같은 말을 두지 않는다(실제 모델이 그렇게 하는지는 회귀 평가의 blocked-article-other-source 가 본다)
    assert "같은 글을 실은 다른 곳" in out["message"] and "human_check" not in agent.SYSTEM
