"""글 앞을 막는 화면: 쿠키 동의 창은 스스로 넘기고, 사람인지 확인하는 화면은 풀지 않되 그것을 글로 착각하지 않는다.

2026-12-05 stage 에서 있었던 일. 비서가 추천한 AP 기사를 자료로 받으려 했는데 서버의 브라우저에는 "잠시만 기다리십시오…"(사람 확인 화면)만 떴다.
브라우저는 그 화면의 글자를 기사 본문인 것처럼 돌려줬고, 비서는 "보안 확인 화면만 읽혀서 넣을 수 없어요. 원문을 붙여 넣어 주세요"라며 일을 선생님께 돌려보냈다.
- 주소를 읽는 길(browser.fetch)은 페이지를 열어 글자를 긁기만 했다. 단추를 누르면 넘어가는 동의 창도, 잠깐 기다리면 지나가는 확인도 넘기지 못했다.
- 사람 확인 화면인지 가리지 않아서, 비서는 다른 길(같은 기사를 실은 다른 곳)을 찾아볼 계기가 없었다.
실제 Chromium 으로 본다(없으면 건너뛴다).
"""

import json
import os

import pytest

from app import agent, browser, db, materials
from app.browser import Page, get_browser, set_browser
from app.llm import LLMResult, ToolCall
from app.tools import HUMAN_CHECK_NOTE
from evals.tukddak_stub import TEACHER
from tests.test_generation import tk  # noqa: F401
from tests.test_materials import call, say, thread_of

ARTICLE = ("Congress returned to Washington this week facing a deadline to fund the government, and lawmakers from both parties said the talks "
           "would turn on how much say the legislature keeps over military policy. ") * 6


def test_blocked_article_guidance_distinguishes_a_candidate_from_the_original():
    # 실제 모델의 양성/음성 행동은 blocked-article 회귀 평가에서 확인한다.
    assert "제목이 같으면 같은 글로 보고" not in HUMAN_CHECK_NOTE
    for rule in ("재게시", "원 출처", "확인하지 못했다고", "대신", "답을 받기 전에", "해석"):
        assert rule in HUMAN_CHECK_NOTE
    for tool in ("web_lookup", "material_open_url", "web_fetch"):
        assert tool in HUMAN_CHECK_NOTE
    assert "inspect_only=true" in HUMAN_CHECK_NOTE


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
        return {"summary": "", "results": [{"title": "Budget talks resume", "url": "https://wire.example/budget-talks-resume"}], "more": []}


def test_a_blocked_address_is_reported_as_blocked_with_another_way_to_try(tk):  # noqa: F811
    tid = thread_of(say(tk.c, "미국 정치 기사 하나 추천해 줘"))
    old, site = get_browser(), Blocked()
    set_browser(site)
    try:
        out, ui = call("material_open_url", {"url": "https://apnews.example/article/budget"}, tid)
        assert out["status"] == "error" and out["human_check"] is True and "ui_card" not in out      # 읽은 것으로 치지 않고, 선생님께 떠넘기는 카드도 띄우지 않는다
        assert "web_lookup" in out["message"] and "material_open_url" in out["message"] and "풀" in out["message"]
        # 후보 제목/URL은 검색 단서일 뿐이다. 원문 대신 쓰는 것의 허락은 작업 카드보다 먼저 받는다.
        guide = out["message"]
        assert "제목이나 주소의 낱말만으로는 같은 글이라고 단정하지 않는다" in guide
        assert "전재·원출처 표기" in guide and "막힌 주소를 원문으로 명시" in guide
        assert "inspect_only=true" in guide and "attachment_ids 를 직접 지정" in guide
        assert "같은 글인지 확인하지 못했다고" in guide and "대신 써도 될지" in guide
        assert "대신 써도 된다는 답을 받기 전에 그 후보로 해석·등록·문제 생성이나 확인 카드 준비를 하지 않는다" in guide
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

@pytest.mark.parametrize("accept", [False, True])
def test_article_candidate_stays_out_of_sent_materials_across_turns(tk, accept):  # noqa: F811
    original = "https://apnews.example/article/budget"
    candidate = "https://wire.example/budget-talks-resume"
    old = get_browser()
    set_browser(Blocked())
    try:
        tk.fake.script = [
            LLMResult("", [ToolCall("blocked", "material_open_url", {"url": original})]),
            LLMResult("", [ToolCall("lookup", "web_lookup", {"question": "Budget talks resume"})]),
            LLMResult("", [ToolCall("candidate", "material_open_url", {"url": candidate, "inspect_only": True})]),
            LLMResult(f"같은 글인지 확인하지 못했어요. {candidate}를 대신 써도 될까요?"),
        ]
        events = say(tk.c, f"{original} 이 기사로 변형문제를 만들어 줘.")
        tid = thread_of(events)
        with db.acting_as(TEACHER):
            att = db.one("select id from attachments where thread_id=:t and url=:u", t=tid, u=candidate)
            assert att, events
            aid = att["id"]
            assert materials.latest_ids(tid) == []
            assert not db.q("select 1 as x from approvals where thread_id=:t", t=tid)
        candidate_result = next(i for i in tk.fake.seen_inputs[-1] if i.get("call_id") == "candidate" and i.get("type") == "function_call_output")
        assert ARTICLE[:80] in json.loads(candidate_result["output"])["page_excerpt"]
        if accept:
            tk.fake.script = [
                LLMResult("", [ToolCall("register", "tukddak_register_passage",
                                        {"attachment_ids": [aid], "then_generate": {"kind": "variant"}})]),
                LLMResult("후보 기사로 등록 카드를 준비했어요."),
            ]
        else:
            tk.fake.script = [LLMResult("후보를 쓰지 않을게요. 원문을 보내 주시면 이어서 진행할게요.")]
        first_call_of_follow_up = len(tk.fake.seen_inputs)
        say(tk.c, "응. 후보 기사로 대신 만들어 줘." if accept else "아니, 다른 기사는 쓰지 마.", thread_id=tid)
        with db.acting_as(TEACHER):
            history = tk.fake.seen_inputs[first_call_of_follow_up]
            output = {i["call_id"]: json.loads(i["output"]) for i in history if i.get("type") == "function_call_output"}
            assert output["blocked"]["url"] == original and output["blocked"]["human_check"] is True
            assert "대신 써도 될지" in output["blocked"]["message"]
            assert output["candidate"]["inspect_only"] is True and output["candidate"]["attachment_id"] == aid
            assert candidate in output["candidate"]["source"]
            assert "대신 써도 된다는" in output["candidate"]["message"]
            assert "page_excerpt" not in output["candidate"]
            assert "[확인용 후보" in output["candidate"]["material"] and "[보낸 자료" not in output["candidate"]["material"]
            assert all("[보낸 자료" not in i["content"] for i in history if i.get("role") == "user")
            with pytest.raises(materials.NothingToDo):
                materials.pick(tid, None)
            assert materials.pick(tid, [aid])[0][0]["id"] == aid
            cards = db.q("select tool, args from approvals where thread_id=:t", t=tid)
            assert [c["tool"] for c in cards] == (["tukddak_register_passage"] if accept else [])
            if accept:
                assert cards[0]["args"]["attachment_ids"] == [aid]
    finally:
        set_browser(old)



def test_regression_candidate_is_read_as_a_full_article(tk):  # noqa: F811
    from evals.regress import Web
    from evals.regress_scenes import BUS_LOOKALIKE, WEB_BLOCKED_LOOKALIKE

    old = get_browser()
    set_browser(Web(WEB_BLOCKED_LOOKALIKE))
    try:
        tid = thread_of(say(tk.c, "안녕하세요."))
        out, _ = call("material_open_url", {"url": BUS_LOOKALIKE, "inspect_only": True}, tid)
        assert out["status"] == "ok" and out["inspect_only"] is True
        assert out["english_passages"] >= 1 and out["fits_tukddak"] >= 1
        assert "short_text" not in out
    finally:
        set_browser(old)
