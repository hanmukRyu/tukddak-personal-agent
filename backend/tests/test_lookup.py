"""찾아보기 에이전트: 질의 다듬기, 틀린 페이지에서 다시 찾기, 확인한 것과 못 한 것 구분. 모델과 브라우저는 가짜로 고정한다."""

import json
import os
from threading import Event

import pytest

from app import agent, browser, db, gateway, lookup, memory
from app.browser import Page, build_page
from app.llm import LLMResult, ToolCall

from .conftest import new_thread

SHOP = "https://shop.example.com"
WRONG = f"{SHOP}/item?id=21"       # 검색이 "Bell Coat"라며 알려 준 주소(실제로는 더플코트)
OUTER = f"{SHOP}/category/outer"
RIGHT = f"{SHOP}/item?id=33"       # 진짜 Bell Coat


class ScriptBrowser:
    """정해 둔 검색 결과와 페이지만 돌려주고, 무엇을 찾고 열었는지 적어 둔다."""
    name, is_fake = "대본 브라우저", True

    def __init__(self, results: dict[str, list[str]], pages: dict[str, Page]) -> None:
        self.results, self.pages = results, pages
        self.searched: list[str] = []
        self.styles: list[str] = []
        self.fetched: list[tuple[str, str | None]] = []

    def search_with_summary(self, query: str, limit: int = 5, style: str = "detail") -> dict:
        self.searched.append(query)
        self.styles.append(style)
        urls = self.results.get(query, [])
        return {"summary": f"{query} 요약: 16부작이고 11월 29일에 끝났어요.", "results": [{"title": "결과", "url": u, "snippet": ""} for u in urls], "more": []}

    def fetch(self, url: str, max_chars: int = 8000, search: str | None = None, timeout_ms: int = 25000) -> Page:
        self.fetched.append((url, search))
        if search:
            return self.pages[f"{url} ⟶ {search}"]
        return self.pages[url]


def shop_pages() -> dict[str, Page]:
    return {
        WRONG: Page(WRONG, "[Classic Duffle Coat]", "[상품 정보] Classic Duffle Coat · 620000 KRW\n[고를 수 있는 옵션] SIZE: S / M",
                    links=[{"text": "OUTER", "url": OUTER}, {"text": "SHOES", "url": f"{SHOP}/category/shoes"}], has_search=True),
        OUTER: Page(OUTER, "Outer", "Outer\nBell Coat\n850,000\nClassic Duffle Coat\n620,000",
                    links=[{"text": "Bell Coat", "url": RIGHT}, {"text": "Classic Duffle Coat", "url": WRONG}]),
        RIGHT: Page(RIGHT, "[Bell Coat]", "[상품 정보] Bell Coat · 850000 KRW · InStock\n[고를 수 있는 옵션] SIZE: 옵션 선택 / S - 품절 / M\n\nBell Coat\n850,000원"),
        f"{WRONG} ⟶ Bell Coat": Page(f"{SHOP}/search?keyword=Bell+Coat", "검색 결과", "Bell Coat 1개", links=[{"text": "Bell Coat", "url": RIGHT}]),
    }


PLAN_LIVE = {"kind": "live", "query": "Urbanic 30 Bell Coat 공식몰", "restated": "Urbanic 30 Bell Coat S 사이즈 재고",
             "must": [["Bell Coat", "벨 코트", "벨코트"]], "site": ""}
ASKED = "얼바닉 30에 벨코트 스몰사이즈 재고있는지 확인해봐"


def call(name: str, **args) -> LLMResult:
    return LLMResult("", [ToolCall("", name, args)])


@pytest.fixture
def shop():
    b = ScriptBrowser({"Urbanic 30 Bell Coat 공식몰": [WRONG]}, shop_pages())
    browser.set_browser(b)
    yield b
    browser.set_browser(browser.FakeBrowser())


def test_news_is_searched_two_ways_and_both_summaries_are_handed_over(clean, shop, monkeypatch):
    """질의 다듬기: 소식·결과는 받은 말과, 공식 표기·시점을 넣어 다듬은 검색어 두 갈래로 찾아 둘 다 넘긴다(한쪽이 못 찾아도 다른 쪽이 메운다).
    페이지를 열지 않았으니 '확인한 사실'이라고 하지 않는다."""
    shop.results["손흥민 현재 소속팀 2026년 12월"] = ["https://news.example.com/son"]
    clean.json_responses = [{"kind": "fact", "query": "손흥민 현재 소속팀 2026년 12월", "restated": "손흥민의 현재 소속팀", "must": [], "site": ""}]
    # 빈 원문 검색이 먼저 끝나는 분기를 검사한다. 반대 순서는 정상적인 조기 반환이므로
    # 스레드 스케줄에 기대어 두 결과가 언제나 같이 있을 것이라고 가정하지 않는다.
    raw_finished = Event()
    search = lookup._search

    def ordered_search(trail, queries, style, tag=""):
        if tag == "refined":
            assert raw_finished.wait(5)
        result = search(trail, queries, style, tag)
        if not tag:
            raw_finished.set()
        return result

    monkeypatch.setattr(lookup, "_search", ordered_search)
    steps: list[str] = []
    res = lookup.run("쏘니 요새 어느 팀에서 뛰어", emit=steps.append)
    both = ["손흥민 현재 소속팀 2026년 12월", "쏘니 요새 어느 팀에서 뛰어"]      # 두 검색은 동시에 돌아서 어느 쪽이 먼저 적힐지는 정해져 있지 않다
    assert sorted(shop.searched) == both and shop.styles == ["detail", "detail"] and shop.fetched == []
    # 받은 말로는 결과가 없었으니(빈 결과) 다듬은 검색까지 기다려 둘 다 넘긴다
    assert res["refined"] == "손흥민의 현재 소속팀" and sorted(s["query"] for s in res["from_search"]) == both
    assert res["verified"] == [] and res["pages"] == [] and "https://news.example.com/son" in res["seen_urls"]
    assert sorted(steps[:2]) == [f"찾는 중 · {q}" for q in both] and steps[2:] == ["확인 끝 · 검색 결과를 모았어요"]


def test_rewritten_search_starts_as_soon_as_the_query_is_written(clean, shop):
    """다듬은 검색어가 써지는 대로(나머지 계획을 기다리지 않고) 그 검색을 시작한다."""
    seen: list[tuple[str, str]] = []
    text = '{"kind":"live","query":"Urbanic 30 \\"Bell Coat\\" 공식몰","restated":"Urb'
    m = lookup.EARLY_QUERY.search(text)
    assert m and m.group(1) == "live" and json.loads(f'"{m.group(2)}"') == 'Urbanic 30 "Bell Coat" 공식몰'
    assert lookup.EARLY_QUERY.search('{"kind":"live","query":"Urbanic 30 Be') is None      # 아직 다 써지지 않았다
    clean.json_responses = [PLAN_LIVE]
    lookup.plan("벨코트 재고", "지금", lambda kind, q: seen.append((kind, q)))
    assert seen == [("live", "Urbanic 30 Bell Coat 공식몰")]                                  # 한 번만 알린다


def test_falls_back_to_the_question_when_rewriting_fails(clean, shop):
    res = lookup.run("벨코트 재고")       # 가짜 모델이 빈 계획을 돌려준다
    assert shop.searched == ["벨코트 재고"] and res["refined"] == "벨코트 재고" and res["from_search"]


def test_right_page_from_search_is_returned_without_another_model_step(clean, shop):
    """검색이 준 페이지의 제목에 찾던 이름이 있으면 그 페이지의 내용을 바로 돌려준다."""
    shop.results[ASKED] = [RIGHT]
    clean.json_responses = [PLAN_LIVE]
    steps: list[str] = []
    res = lookup.run(ASKED, emit=steps.append)
    assert shop.fetched == [(RIGHT, None)] and clean.seen_inputs == []        # 모델에게 다음 걸음을 묻지 않았다
    assert res["page_url"] == RIGHT and "S - 품절" in res["pages"][0]["content"] and "note" not in res["pages"][0]
    assert sorted(shop.searched) == sorted([ASKED, "Urbanic 30 Bell Coat 공식몰"]) and sorted(shop.styles) == ["detail", "official"]
    assert steps[0] == f"찾는 중 · {ASKED}" and "찾는 중 · Urbanic 30 Bell Coat 공식몰" in steps and steps[-1].startswith("확인 끝")


def test_wrong_page_from_search_is_replaced_by_searching_inside_the_site(clean, shop):
    """질의 다듬기 + 다시 찾기: 받은 말로는 검색 결과가 없어 공식 표기로 다듬은 검색어로 찾고,
    그 검색이 준 주소가 다른 상품이면(제목에 찾던 이름이 없다) 사이트의 검색창으로 찾아 들어가 맞는 상품 페이지를 돌려준다."""
    clean.json_responses = [PLAN_LIVE]
    steps: list[str] = []
    res = lookup.run(ASKED, emit=steps.append)
    assert shop.searched == [ASKED, "Urbanic 30 Bell Coat 공식몰"] and "찾는 중 · Urbanic 30 Bell Coat 공식몰" in steps
    assert shop.fetched == [(WRONG, None), (WRONG, "Bell Coat"), (RIGHT, None)]   # 틀린 상품 → 사이트 검색 → 이름이 맞는 링크
    assert res["page_url"] == RIGHT and res["page_title"] == "[Bell Coat]" and "850,000원" in res["pages"][0]["content"]
    assert [pg["title"] for pg in res["opened"]] == ["[Classic Duffle Coat]", "검색 결과", "[Bell Coat]"]


def test_list_page_that_only_mentions_the_name_is_marked_as_such(clean, shop):
    shop.results = {ASKED: [OUTER]}
    shop.pages[OUTER] = Page(OUTER, "Outer", "Outer\nBell Coat\n850,000\nClassic Duffle Coat\n620,000")   # 이름은 본문에만, 따라갈 링크도 없다
    clean.json_responses = [PLAN_LIVE]
    res = lookup.run(ASKED)
    assert res["page_url"] == OUTER and "목록 페이지" in res["pages"][0]["note"]


def test_resale_site_is_not_taken_for_the_official_shop(clean, shop):
    """리셀 사이트의 상품 페이지는 제목이 맞아도 공식몰의 재고·가격으로 받아들이지 않는다(사용자가 그곳을 물었을 때는 받아들인다)."""
    kream = "https://kream.co.kr/products/1"
    shop.pages[kream] = Page(kream, "Bell Coat | KREAM", "[상품 정보] Bell Coat · 910000 KRW · OutOfStock")
    shop.results[ASKED] = [kream, WRONG]
    clean.json_responses = [{**PLAN_LIVE, "site": "shop.example.com"}]
    res = lookup.run(ASKED)
    assert res["page_url"] == RIGHT and kream not in [u for u, _ in shop.fetched]
    assert lookup.other_seller("https://en.shop.example.com/products/bell-coat", ASKED)          # 한국어로 물었으면 해외몰도 국내 공식몰이 아니다
    assert not lookup.other_seller("https://en.shop.example.com/products/bell-coat", "is the bell coat in stock?")
    usd = Page("https://shop.example.com/product/33", "[Bell Coat]", "[상품 정보] Bell Coat · 763.00 USD · InStock")       # 주소는 같아 보여도 값이 달러면 해외몰
    assert lookup.match(usd, PLAN_LIVE["must"], ASKED) is None and lookup.match(usd, PLAN_LIVE["must"], "bell coat stock?") == "title"
    shop.fetched.clear()
    shop.results["크림에서 벨코트 얼마야"] = [kream]
    clean.json_responses = [PLAN_LIVE]
    assert lookup.run("크림에서 벨코트 얼마야")["page_url"] == kream


@pytest.fixture
def no_search_box(shop):
    """검색창이 없는 사이트: 이름 대조로는 못 찾고, 모델이 카테고리를 골라 들어가야 한다."""
    shop.pages[WRONG].has_search = False
    return shop


def test_model_navigates_the_site_when_name_matching_cannot_find_the_page(clean, no_search_box):
    shop = no_search_box
    clean.json_responses = [PLAN_LIVE]
    clean.script = [
        call("open", url=OUTER, find="Bell Coat"),
        call("open", url=RIGHT),
        call("finish", verified=[{"fact": "Bell Coat S 사이즈는 품절이다", "url": RIGHT, "quote": "S - 품절"},
                                 {"fact": "가격은 850,000원이다", "url": RIGHT, "quote": "850,000원"}], unverified=[], page_url=RIGHT),
    ]
    steps: list[str] = []
    res = lookup.run(ASKED, emit=steps.append)
    assert [u for u, _ in shop.fetched] == [WRONG, OUTER, RIGHT]      # 검색이 준 페이지 → 카테고리 → 맞는 상품
    assert res["page_url"] == RIGHT and res["page_title"] == "[Bell Coat]" and res["pages"] == []
    assert [v["basis"] for v in res["verified"]] == ["페이지에서 직접 확인"] * 2 and res["unverified"] == []
    first = json.loads(clean.seen_inputs[0][0]["content"].split("\n", 1)[1])
    assert first["이미 열어 본 페이지"][0]["title"] == "[Classic Duffle Coat]"    # 모델은 연 페이지가 찾던 것이 아님을 볼 수 있다
    assert sum(s.startswith("페이지 여는 중") for s in steps) == 3 and steps[-1].startswith("확인 끝")


def test_made_up_address_is_not_opened(clean, no_search_box):
    shop = no_search_box
    clean.json_responses = [PLAN_LIVE]
    clean.script = [
        call("open", url=f"{SHOP}/search?keyword=Bell+Coat"),     # 지어낸 주소
        call("open", url=OUTER), call("open", url=RIGHT),
        call("finish", verified=[{"fact": "S 사이즈는 품절이다", "url": RIGHT, "quote": "S - 품절"}], unverified=[], page_url=RIGHT),
    ]
    res = lookup.run(ASKED)
    assert [u for u, _ in shop.fetched] == [WRONG, OUTER, RIGHT]       # 지어낸 주소는 열리지 않았다
    refused = json.loads(clean.seen_inputs[1][-1]["output"])
    assert refused["status"] == "error" and "지어내지" in refused["message"]
    assert res["verified"][0]["url"] == RIGHT


def test_only_facts_seen_on_an_opened_page_count_as_verified(clean, no_search_box):
    """확인한 것과 못 한 것 구분: 인용이 연 페이지에 없거나 본 적 없는 주소를 근거로 든 사실은 '확인하지 못한 것'으로 내린다."""
    clean.json_responses = [PLAN_LIVE]
    report = dict(verified=[{"fact": "가격은 850,000원이다", "url": RIGHT, "quote": "850,000"},
                            {"fact": "M 사이즈도 품절이다", "url": RIGHT, "quote": "M - 품절"},             # 페이지에 없는 글자
                            {"fact": "백화점 매장에는 S 가 있다", "url": "https://dept.example.com/stock", "quote": "S 재고 있음"}],   # 본 적 없는 주소
                  unverified=["재입고 예정일"], page_url=RIGHT)
    clean.script = [call("open", url=OUTER), call("open", url=RIGHT), call("finish", **report), call("finish", **report)]
    res = lookup.run(ASKED)
    assert [v["fact"] for v in res["verified"]] == ["가격은 850,000원이다"]
    assert res["unverified"] == ["재입고 예정일", "확인하지 못함: M 사이즈도 품절이다", "확인하지 못함: 백화점 매장에는 S 가 있다"]
    asked_again = clean.seen_inputs[3][-1]["output"]              # 첫 보고는 되돌려 보내 한 번 고칠 기회를 준다
    assert "M 사이즈도 품절이다" in asked_again and "unverified" in asked_again


def test_stops_searching_when_time_is_up(clean, no_search_box, monkeypatch):
    monkeypatch.setattr(lookup, "BUDGET_SEC", -1)
    monkeypatch.setattr(lookup, "AGENT_MIN_SEC", -1)
    clean.json_responses = [PLAN_LIVE]
    clean.script = [call("finish", verified=[], unverified=["S 사이즈 재고: 맞는 상품 페이지를 찾지 못했어요"], page_url="")]
    res = lookup.run(ASKED)
    assert clean.seen_tools[0] == ["finish"]                      # 시간이 다 되면 더 찾을 도구를 주지 않는다
    assert res["verified"] == [] and res["unverified"] and res["page_url"] == ""


def test_lookup_runs_inside_a_turn_with_progress_audit_and_no_private_context(clean, no_search_box):
    """대화 안에서: 진행 상황이 한 줄씩 나가고, 밖으로 나간 접속이 감사 기록에 남고, 검색 담당은 사용자의 기억을 받지 않는다."""
    memory.remember("사용자의 비밀 프로젝트 이름은 청록이다", "fact", "user_said", None)
    tid = new_thread()
    clean.json_responses = [PLAN_LIVE]
    clean.script = [
        LLMResult("네! 얼바닉30 벨코트 스몰(S) 사이즈 재고 확인해 볼게요.", [ToolCall("", "web_lookup", {"question": "얼바닉30 벨코트 S 사이즈 재고와 가격"})]),
        call("open", url=OUTER), call("open", url=RIGHT),
        call("finish", verified=[{"fact": "S 사이즈는 품절이다", "url": RIGHT, "quote": "S - 품절"}], unverified=[], page_url=RIGHT),
        LLMResult(f"확인해 보니 S 사이즈는 품절이에요.\n\n{RIGHT}"),
    ]
    events = list(agent.run_turn(tid, ASKED))
    kinds = [e["type"] for e in events]
    assert kinds.index("text") < kinds.index("progress") < kinds.index("tool")       # 먼저 말하고 → 찾는 과정이 보이고 → 결과
    lines = [e["text"].split(" · ")[0] for e in events if e["type"] == "progress"]
    assert lines[0] == "찾는 중" and lines.count("찾는 중") == 2 and lines.count("페이지 여는 중") == 3 and lines[-1] == "확인 끝"
    msg = db.one("select meta from messages where thread_id=:t and role='assistant'", t=tid)["meta"]
    assert msg["tools"][0]["name"] == "web_lookup" and len(msg["tools"][0]["steps"]) == 6 and msg["tools"][0]["summary"].startswith("찾아봤어요")
    audit = [a["tool"] for a in db.q("select tool from audit_log where thread_id=:t order by id", t=tid)]
    assert sorted(t for t in audit if t.startswith("lookup_")) == ["lookup_open"] * 3 + ["lookup_search"] * 2
    assert db.one("select tainted from threads where id=:t", t=tid)["tainted"]       # 웹에서 온 내용을 읽은 대화로 표시된다
    # (답을 보낸 뒤 뒤에서 도는 기억 정리는 기억 목록을 받는 것이 맞다. 그 입력은 검색 담당의 것이 아니라서 뺀다.)
    given = json.dumps(clean.seen_inputs[1:4], ensure_ascii=False) + " ".join(x for x in clean.seen_json_inputs if "현재 기억 목록" not in x)
    assert "청록" not in given and "비밀 프로젝트" not in given
    # 대화 모델이 받은 결과에는 확인한 사실과 그 주소가 구분돼 있다
    out = json.loads(clean.seen_inputs[4][-1]["output"])
    assert out["verified"][0]["url"] == RIGHT and out["page_url"] == RIGHT and "steps" not in out and "seen_urls" not in out
    # 확인한 페이지의 주소는 이 대화에서 열 수 있는 주소가 된다(미리보기 카드, 다시 열기)
    ctx = gateway.Ctx(thread_id=tid, tainted=True, call_id="again")
    assert gateway.effective_tier(gateway.REGISTRY["web_fetch"], True, ctx, {"url": RIGHT}) == "T0"
    assert gateway.effective_tier(gateway.REGISTRY["web_fetch"], True, ctx, {"url": RIGHT + "&d=secret"}) == "T2"


def test_login_page_found_by_lookup_is_handed_to_the_user(clean):
    wall = "https://club.example.com/login"
    b = ScriptBrowser({"회원 전용 예약 페이지": [wall]}, {wall: Page(wall, "로그인", "아이디 비밀번호", needs_human="로그인이 필요한 페이지예요")})
    browser.set_browser(b)
    try:
        tid = new_thread()
        clean.json_responses = [{"kind": "live", "query": "", "restated": "회원 전용 예약 페이지", "must": [["회원 전용 예약"]], "site": ""}]
        out, ui = gateway.call(gateway.Ctx(thread_id=tid, call_id="c1"), "web_lookup", {"question": "회원 전용 예약 페이지"})
    finally:
        browser.set_browser(browser.FakeBrowser())
    assert out["needs_human"] and ui["card"]["kind"] == "handoff" and ui["card"]["url"] == wall
    assert db.one("select count(*) c from handoffs where thread_id=:t", t=tid)["c"] == 1


def test_product_page_with_an_open_login_box_is_not_a_login_wall():
    """상품 정보가 읽힌 페이지는 내용이 짧고 로그인 창이 보여도 로그인 벽이 아니다(마뗑킴 상품 페이지에서 실제로 잘못 넘겼다)."""
    got = {"text": "MATIN MAGNETIC FLIP CARD WALLET IN MIX\n58,000\nSOLD OUT\nLog in", "visible_password": 1,
           "products": [{"name": "MATIN MAGNETIC FLIP CARD WALLET IN MIX", "price": "58000", "currency": "KRW", "availability": "OutOfStock"}],
           "options": ["option1: empty / FREE [품절]"], "has_search": True}
    page = build_page("https://matinkim.example.com/product/detail.html?product_no=9693", "MATIN MAGNETIC FLIP CARD WALLET IN MIX - MATINKIM", got)
    assert page.needs_human is None and page.has_search and "OutOfStock" in page.text
    bare = build_page("https://matinkim.example.com/product/detail.html?product_no=1", "MATINKIM", {"text": "Log in", "visible_password": 1})
    assert bare.needs_human                                       # 읽힌 것이 없고 비밀번호 칸만 보이면 로그인 벽이다


def test_long_page_keeps_the_part_that_mentions_what_we_look_for():
    text = "메뉴 " * 2000 + "EMIS FUR BALL CAP-LIGHT GRAY 59,000 KRW " + "기타 " * 2000
    shown = lookup.focus(text, "FUR BALL CAP, 퍼 볼캡", limit=3000)
    assert len(shown) < 3700 and "59,000 KRW" in shown


# ---------------------------------------------------------------- 목록을 묻는 질문: 새로 나온 것, 진행 중인 행사, 최근 공지

HOME = f"{SHOP}/"
NEW = f"{SHOP}/list?sort=regdate"
NOTICE = f"{SHOP}/board/notice"
PLAN_LIST = {"kind": "live", "query": "Maison Example 공식몰 신상품", "restated": "Maison Example 공식몰에 새로 올라온 상품",
             "must": [], "section": ["NEW ARRIVALS", "NEW", "신상품"], "site": "shop.example.com"}
ASKED_LIST = "메종 예시 이번에 새로 나온 거 있어?"
STALE = "Maison Example 공식몰 신상품 요약: 최근 신제품은 Linen Shirt 예요."      # 검색 요약은 공식몰의 예전 화면을 읽고 썼다


def list_pages() -> dict[str, Page]:
    return {
        HOME: Page(HOME, "Maison Example", "CAMPAIGNS\n26 Winter\nAlpine Outdoor\nCollection Pieces (2)",
                   links=[{"text": "NEWS", "url": f"{SHOP}/news"}, {"text": "NEW ARRIVALS", "url": NEW}, {"text": "공지사항", "url": NOTICE},
                          {"text": "NEW ARRIVALS", "url": "https://en.shop.example.com/new"}, {"text": "NEW", "url": "https://other.example.org/new"}]),
        NEW: Page(NEW, "All", "Wool Beanie\nKRW 89,000\nVerse Shirt\nKRW 198,000"),
        NOTICE: Page(NOTICE, "공지사항", "12.03 연말 배송 안내\n11.27 홀리데이 이벤트"),
    }


@pytest.fixture
def mall():
    b = ScriptBrowser({ASKED_LIST: [HOME]}, list_pages())
    b.search_with_summary = lambda q, limit=5, style="detail": (    # 이 사이트의 검색 요약은 예전 화면에서 온 것이다
        b.searched.append(q), b.styles.append(style),
        {"summary": STALE, "results": [{"title": "결과", "url": u, "snippet": ""} for u in b.results.get(q, [])], "more": []})[2]
    browser.set_browser(b)
    yield b
    browser.set_browser(browser.FakeBrowser())


def test_listing_question_is_answered_from_the_list_page_not_from_the_search_summary(clean, mall):
    """찾을 이름이 없는 질문(새로 나온 상품)도 공식 사이트를 열어 목록 페이지의 글자로 답한다.
    목록으로 가는 링크는 모델에게 묻기 전에 미리 열어 두고, 모델은 답이 실린 페이지를 가리키기만 한다."""
    clean.json_responses = [PLAN_LIST]
    clean.script = [call("finish", pages=[NEW, HOME], verified=[], unverified=[], page_url=NEW)]
    steps: list[str] = []
    res = lookup.run(ASKED_LIST, emit=steps.append)
    assert [u for u, _ in mall.fetched] == [HOME, NEW]                       # 첫 화면 → 그 안의 NEW ARRIVALS 링크(NEWS, 해외몰, 다른 사이트의 링크는 따라가지 않는다)
    assert [s for s in steps if s.startswith("페이지 여는 중")] == ["페이지 여는 중 · shop.example.com"] * 2
    assert len(clean.seen_inputs) == 1                                       # 모델은 한 번만 거친다
    first = json.loads(clean.seen_inputs[0][0]["content"].split("\n", 1)[1])
    assert [pg["title"] for pg in first["이미 열어 본 페이지"]] == ["Maison Example", "All"]
    assert [pg["url"] for pg in res["pages"]] == [NEW, HOME] and res["page_url"] == NEW
    assert "Wool Beanie\nKRW 89,000" in res["pages"][0]["content"] and "26 Winter" in res["pages"][1]["content"]
    assert res["from_search"] == []                                         # 예전 화면에서 온 검색 요약은 함께 넘기지 않는다
    assert "페이지 여는 중 · shop.example.com" in steps and steps[-1].startswith("확인 끝")


def test_model_finds_the_list_when_the_menu_goes_by_another_name(clean, mall):
    """메뉴 이름이 짐작과 다르면(신상품이 NOW 인 사이트) 낱말 대조로는 못 찾는다. 모델이 links 를 보고 찾아 들어간다."""
    mall.pages[HOME].links = [{"text": "NOW", "url": NEW}, {"text": "공지사항", "url": NOTICE}]
    clean.json_responses = [PLAN_LIST]
    clean.script = [call("open", url=NEW), call("finish", pages=[NEW], verified=[], unverified=[], page_url=NEW)]
    res = lookup.run(ASKED_LIST)
    assert [u for u, _ in mall.fetched] == [HOME, NEW]
    assert [pg["url"] for pg in res["pages"]] == [NEW] and "Verse Shirt" in res["pages"][0]["content"]


def test_only_pages_that_were_opened_can_be_handed_over(clean, mall):
    """모델이 열어 보지 않은 주소를 '목록이 실린 페이지'라고 해도 넘기지 않는다. 한 번 되묻고, 그래도 그러면 확인하지 못한 것으로 적는다."""
    clean.json_responses = [PLAN_LIST]
    made_up = f"{SHOP}/new-arrivals"
    report = dict(pages=[made_up], verified=[], unverified=[], page_url=made_up)
    clean.script = [call("finish", **report), call("finish", **report)]
    res = lookup.run(ASKED_LIST)
    assert res["pages"] == [] and res["page_url"] == "" and made_up not in [u for u, _ in mall.fetched]
    assert "열어 본 적 없는" in clean.seen_inputs[1][-1]["output"]
    assert res["unverified"] and not any(made_up in u for u in res["unverified"])      # 못 넘겼다고만 적는다. 지어낸 주소를 답 쓰는 쪽에 되넘기지 않는다
    # 직접 확인한 것이 없을 때만 검색이 알려 준 것을 함께 넘긴다(답을 쓰는 담당이 "페이지로 확인한 것은 아니다"라고 밝힌다)
    assert res["from_search"] and {s["summary"] for s in res["from_search"]} == {STALE}


def test_list_links_are_matched_as_whole_words_on_the_same_site(clean):
    page = list_pages()[HOME]
    assert lookup.section_links(page, ["NEW ARRIVALS", "NEW", "신상품"], ASKED_LIST) == [NEW]     # NEWS 는 NEW 가 아니다. 해외몰과 다른 사이트는 뺀다
    assert lookup.section_links(page, ["NOTICE", "공지"], ASKED_LIST) == [NOTICE]                # 한글은 붙여 쓴 말(공지사항) 안에 들어 있어도 된다
    news, ebook = f"{SHOP}/board/news", f"{SHOP}/ebook"
    menu = Page(HOME, "x", "x", links=[{"text": "소식지", "url": ebook}, {"text": "박물관 새 소식", "url": news}])
    assert lookup.section_links(menu, ["소식"], ASKED_LIST) == [news, ebook]                     # 다만 낱말로 떨어져 있는 쪽이 먼저다(소식지는 소식이 아니다)
    assert lookup.section_links(page, [], ASKED_LIST) == []


def test_named_question_still_takes_the_quick_path(clean, shop):
    """한 가지를 짚은 질문은 전과 같다: 제목이 맞는 페이지를 찾으면 모델을 거치지 않는다(section 이 비어 있어도, 들어 있어도)."""
    shop.results[ASKED] = [RIGHT]
    clean.json_responses = [{**PLAN_LIVE, "section": []}]
    res = lookup.run(ASKED)
    assert shop.fetched == [(RIGHT, None)] and clean.seen_inputs == [] and res["page_url"] == RIGHT


def test_tool_tells_the_chat_model_how_to_read_a_handed_over_list(clean, mall):
    """대화 모델이 받는 결과: 목록 페이지에는 '한 가지를 짚은 페이지가 아니라 목록'이라는 표시가 붙고, 함께 온 확인한 사실도 읽으라고 알려 준다."""
    tid = new_thread()
    clean.json_responses = [PLAN_LIST]
    clean.script = [call("finish", pages=[NEW], verified=[{"fact": "이번 시즌은 26 Winter 다", "url": HOME, "quote": "26 Winter"}], unverified=[], page_url=NEW)]
    out, _ui = gateway.call(gateway.Ctx(thread_id=tid, call_id="c1"), "web_lookup", {"question": ASKED_LIST})
    assert "목록" in out["pages"][0]["note"] and out["verified"][0]["basis"] == "페이지에서 직접 확인"
    assert "pages" in out["message"] and "verified" in out["message"] and "from_search" not in out


def test_front_page_is_opened_along_with_the_list_when_search_lands_deeper_in_the_site(clean, mall):
    """검색이 사이트 안쪽 페이지를 알려 줬어도, 목록과 함께 그 사이트의 첫 화면을 열어 둔다(이번 시즌, 진행 중인 행사는 첫 화면에 적혀 있다).
    첫 화면의 주소는 연 페이지의 링크에 있던 것만 쓴다. 해외몰의 첫 화면은 열지 않는다."""
    brand = f"{SHOP}/brand?id=1"
    mall.results[ASKED_LIST] = [brand]
    mall.pages[brand] = Page(brand, "Brand", "Wool Beanie\nKRW 89,000", links=[{"text": "EN", "url": "https://en.shop.example.com/"}, {"text": "Maison Example", "url": HOME},
                                                                              {"text": "NEW ARRIVALS", "url": NEW}])
    clean.json_responses = [PLAN_LIST]
    clean.script = [call("finish", pages=[NEW, HOME], verified=[], unverified=[], page_url=NEW)]
    res = lookup.run(ASKED_LIST)
    assert mall.fetched[0] == (brand, None) and sorted(u for u, _ in mall.fetched[1:]) == sorted([NEW, HOME])
    assert [pg["url"] for pg in res["pages"]] == [NEW, HOME]
    assert lookup.front_page(lookup.Trail(emit=print), Page(f"{SHOP}/x", "x", "x", links=[{"text": "about", "url": f"{SHOP}/about"}]), ASKED_LIST) is None   # 링크에 없으면 지어내지 않는다


def test_model_can_follow_a_menu_link_that_is_shown_only_by_its_text(clean, mall):
    """메뉴가 큰 사이트는 링크가 수백 개라 주소까지 보여 주는 것은 앞의 30개뿐이다. 나머지는 글자만 보여 주고, 모델이 그 글자로 따라갈 수 있다.
    (국립중앙박물관: 링크 274개 가운데 공지 목록으로 가는 '알림'이 80번째 뒤에 있어서, 모델이 길을 보지 못하고 첫 화면만 보고 끝냈다.)"""
    board = f"{SHOP}/board/27"       # 주소에도 '공지'라는 말이 없다
    mall.pages[board] = Page(board, "알림", "12.03 연말 배송 안내\n11.27 홀리데이 이벤트")
    mall.pages[HOME].links = [{"text": f"전시실 {i}", "url": f"{SHOP}/hall/{i}"} for i in range(60)] + [{"text": "알림", "url": board}]
    clean.json_responses = [{**PLAN_LIST, "section": ["NOTICE", "공지사항"]}]        # 이 사이트는 공지를 '알림'이라고 부른다
    clean.script = [call("open", url=HOME, link="없는 메뉴"), call("open", url=HOME, link="알림"),
                    call("finish", pages=[board], verified=[], unverified=[], page_url=board)]
    res = lookup.run(ASKED_LIST)
    first = json.loads(clean.seen_inputs[0][0]["content"].split("\n", 1)[1])["이미 열어 본 페이지"][0]
    assert len(first["links"]) == 30 and board not in " ".join(first["links"])           # 주소는 보이지 않지만
    assert "알림" in first["그 밖의 링크(글자만. open 의 link 로 따라간다)"].split(" · ")          # 글자는 보인다
    assert "링크가 없어요" in json.loads(clean.seen_inputs[1][-1]["output"])["message"]     # 페이지에 없는 글자로는 아무것도 열지 않는다
    assert [u for u, _ in mall.fetched] == [HOME, board]
    assert [pg["url"] for pg in res["pages"]] == [board] and "연말 배송 안내" in res["pages"][0]["content"]


def test_site_that_timed_out_is_not_opened_again(clean, mall):
    """응답하지 않는 사이트를 거듭 여느라 시간을 쓰지 않는다. 시간을 다 주고도 열리지 않았거나 두 번 시간이 초과되면,
    그 사이트의 다른 페이지는 열지 않고 모델에게 그렇게 알려 준다."""
    def fetch(url, max_chars=8000, search=None, timeout_ms=25000):
        mall.fetched.append((url, search))
        if url != HOME:
            raise TimeoutError(f"Page.goto: Timeout {timeout_ms}ms exceeded.")
        return mall.pages[HOME]
    mall.fetch = fetch
    clean.json_responses = [PLAN_LIST]
    clean.script = [call("open", url=NOTICE), call("open", url=f"{SHOP}/news"),
                    call("finish", pages=[HOME], verified=[], unverified=["신상품 목록: 사이트가 응답하지 않았어요"], page_url=HOME)]
    res = lookup.run(ASKED_LIST)
    assert [u for u, _ in mall.fetched] == [HOME, NEW, NOTICE]             # 목록(미리 열기)과 공지에서 시간이 초과된 뒤로는 그 사이트의 다른 페이지를 열지 않았다
    assert "접속 시간이 초과" in json.loads(clean.seen_inputs[2][-1]["output"])["message"]
    assert [pg["url"] for pg in res["pages"]] == [HOME] and res["unverified"]


def test_one_slow_page_in_the_pre_open_batch_does_not_close_the_site(clean, mall):
    """미리 열어 둘 때는 짧게만 기다린다. 그 안에 안 열린 페이지 하나 때문에 사이트 전체를 닫으면, 조금 더 기다리면 열릴 목록 페이지를 못 읽는다."""
    def fetch(url, max_chars=8000, search=None, timeout_ms=25000):
        mall.fetched.append((url, search))
        if url == NEW and timeout_ms < lookup.OPEN_MS:
            raise TimeoutError(f"Page.goto: Timeout {timeout_ms}ms exceeded.")
        return mall.pages[url]
    mall.fetch = fetch
    clean.json_responses = [PLAN_LIST]
    clean.script = [call("open", url=NEW), call("finish", pages=[NEW], verified=[], unverified=[], page_url=NEW)]
    res = lookup.run(ASKED_LIST)
    assert [u for u, _ in mall.fetched] == [HOME, NEW, NEW]                # 미리 열 때 한 번, 모델이 다시 열 때 한 번
    assert [pg["url"] for pg in res["pages"]] == [NEW] and "Verse Shirt" in res["pages"][0]["content"]


def test_front_page_is_this_sites_own_and_keeps_its_slot(clean, mall):
    """첫 화면은 같은 사이트의 것만 연다(www, m 만 다른 주소는 같은 곳이다). 다른 하위 사이트의 첫 화면은 그 사이트의 첫 화면이 아니다.
    목록으로 가는 링크가 여럿이어도 첫 화면을 열 자리 하나는 남긴다. 그리고 미리 연 페이지는 모두 모델에게 보여 준다."""
    t = lookup.Trail(emit=print)
    deep = Page(f"{SHOP}/m/index", "x", "x", links=[{"text": "WORK", "url": "https://work.example.com/"}])
    assert lookup.front_page(t, deep, ASKED_LIST) is None                 # shop.example.com 의 첫 화면이 아니다(얼바닉: work.urbanic30.com 을 열었다)
    www = Page("https://example.com/list", "x", "x", links=[{"text": "home", "url": "https://www.example.com/"}])
    assert lookup.front_page(t, www, ASKED_LIST) == "https://www.example.com/"

    a, b = f"{SHOP}/brand?id=1", f"{SHOP}/brand?id=2"
    n = [f"{SHOP}/list?no={i}" for i in range(3)]
    mall.results[ASKED_LIST] = [a, b]
    mall.pages[a] = Page(a, "Brand A", "A", links=[{"text": "NEW ARRIVALS", "url": n[0]}, {"text": "NEW", "url": n[1]}, {"text": "신상품", "url": n[2]},
                                                   {"text": "Maison Example", "url": HOME}])
    mall.pages[b] = Page(b, "Brand B", "B")
    for i, u in enumerate(n):
        mall.pages[u] = Page(u, f"List {i}", "Wool Beanie\nKRW 89,000")
    mall.search_with_summary = lambda q, limit=5, style="detail": {"summary": STALE, "results": [{"title": "결과", "url": u, "snippet": ""} for u in [a, b]], "more": []}
    clean.json_responses = [PLAN_LIST]
    clean.script = [call("finish", pages=[n[1], HOME], verified=[], unverified=[], page_url=n[1])]
    res = lookup.run(ASKED_LIST)
    assert sorted(u for u, _ in mall.fetched) == sorted([a, b, n[1], n[2], HOME])       # 목록 링크 둘(글자가 짧은 쪽부터)과 첫 화면. 셋째 목록 링크에 첫 화면의 자리를 내주지 않는다
    first = json.loads(clean.seen_inputs[0][0]["content"].split("\n", 1)[1])
    assert sorted(pg["title"] for pg in first["이미 열어 본 페이지"]) == sorted(["Brand A", "Brand B", "List 1", "List 2", "Maison Example"])
    assert [pg["url"] for pg in res["pages"]] == [n[1], HOME]


def test_front_page_is_looked_for_on_every_candidate(clean, mall):
    """먼저 열린 후보(모바일용 페이지)에 첫 화면으로 가는 링크가 없으면 다른 후보의 링크에서 찾는다.
    (얼바닉: 모바일 브랜드 페이지가 먼저 열려 첫 화면을 열지 않았고, 답에서 이번 시즌 컬렉션 이름이 빠졌다. 2026-12-04)"""
    mobile, brand = f"{SHOP}/m/brand?id=1", f"{SHOP}/brand?id=1"
    mall.pages[mobile] = Page(mobile, "Brand (mobile)", "Wool Beanie", links=[{"text": "NEW ARRIVALS", "url": NEW}])
    mall.pages[brand] = Page(brand, "Brand", "Wool Beanie", links=[{"text": "Maison Example", "url": HOME}])
    mall.search_with_summary = lambda q, limit=5, style="detail": {"summary": STALE, "results": [{"title": "결과", "url": u, "snippet": ""} for u in [mobile, brand]], "more": []}
    clean.json_responses = [PLAN_LIST]
    clean.script = [call("finish", pages=[NEW, HOME], verified=[], unverified=[], page_url=NEW)]
    res = lookup.run(ASKED_LIST)
    assert sorted(u for u, _ in mall.fetched) == sorted([mobile, brand, NEW, HOME])
    assert [pg["url"] for pg in res["pages"]] == [NEW, HOME]


def test_logo_link_named_only_by_its_aria_label_is_read_as_a_link():
    """로고만 있는 '홈으로' 링크는 글자도 그림 설명도 없고 aria-label 만 있다. 이것을 링크로 읽어야 그 사이트의 첫 화면을 찾아갈 수 있다.
    (얼바닉: <a href="/" aria-label="홈으로"><img alt=""></a>. 이 링크를 못 읽어서, 검색 결과에 첫 화면 주소가 없던 회차에는 첫 화면을 열지 못했다. 2026-12-04)"""
    sync_api = pytest.importorskip("playwright.sync_api")
    with sync_api.sync_playwright() as p:
        if not os.path.exists(p.chromium.executable_path):
            pytest.skip("chromium 이 없다")
        b = p.chromium.launch(headless=True)
        try:
            page = b.new_page()
            page.route("https://shop.example.com/brand", lambda r: r.fulfill(content_type="text/html; charset=utf-8", body=(
                '<a href="/" aria-label="홈으로"><img src="/logo.png" alt=""></a><a href="/list">NEW ARRIVALS</a><a href="/blank"><img src="/x.png" alt=""></a>')))
            page.goto("https://shop.example.com/brand")
            links = browser.extract(page)["links"]
        finally:
            b.close()
    assert links == [{"text": "홈으로", "url": "https://shop.example.com/"}, {"text": "NEW ARRIVALS", "url": "https://shop.example.com/list"}]   # 이름이 없는 링크는 여전히 뺀다


def test_page_that_replaces_built_in_map_is_still_read():
    """오래된 사이트 가운데는 window.Map 을 제 함수로 바꿔 둔 곳이 있다. 그러면 브라우저가 객체를 돌려주지 못해 페이지 전체를 못 읽었다.
    (국립중앙도서관 공지 목록: 아홉 번 열려다 모두 "'NoneType' object has no attribute 'get'" 로 실패했다. 2026-12-04)"""
    sync_api = pytest.importorskip("playwright.sync_api")
    with sync_api.sync_playwright() as p:
        if not os.path.exists(p.chromium.executable_path):
            pytest.skip("chromium 이 없다")
        b = p.chromium.launch(headless=True)
        try:
            page = b.new_page()
            page.route("https://lib.example.com/notice", lambda r: r.fulfill(content_type="text/html; charset=utf-8", body=(
                '<script>window.Map = function(){ this.map = new Object }</script><p>공지공고목록</p><a href="/notice/1">본관 계단 보수 알림</a>')))
            page.goto("https://lib.example.com/notice")
            got = browser.extract(page)
        finally:
            b.close()
    assert "공지공고목록" in got["text"] and got["links"] == [{"text": "본관 계단 보수 알림", "url": "https://lib.example.com/notice/1"}]


def test_page_that_failed_to_open_is_not_fetched_again(clean, mall):
    """열다가 오류가 난 주소(시간 초과가 아닌 것)는 다시 열어도 같다. 같은 주소를 거듭 여느라 시간을 쓰지 않고, 모델에게는 같은 까닭을 바로 돌려준다."""
    def fetch(url, max_chars=8000, search=None, timeout_ms=25000):
        mall.fetched.append((url, search))
        if url == NEW:
            raise RuntimeError("net::ERR_HTTP2_PROTOCOL_ERROR")
        return mall.pages[url]
    mall.fetch = fetch
    clean.json_responses = [PLAN_LIST]
    clean.script = [call("open", url=NEW), call("finish", pages=[HOME], verified=[], unverified=["신상품 목록을 열지 못했어요"], page_url=HOME)]
    res = lookup.run(ASKED_LIST)
    assert [u for u, _ in mall.fetched] == [HOME, NEW]                     # 미리 열 때 한 번뿐. 모델이 다시 열라고 해도 가져오지 않는다
    assert "ERR_HTTP2_PROTOCOL_ERROR" in json.loads(clean.seen_inputs[1][-1]["output"])["message"]
    assert [pg["url"] for pg in res["pages"]] == [HOME]


def test_site_that_refuses_automated_access_is_not_opened_again(clean, mall):
    """자동 접속을 막는 사이트(Access Denied)는 다른 페이지를 열어도 같다. 한 번 막힌 뒤로는 그 사이트를 더 열지 않고, 못 읽었다고 알린다."""
    mall.pages[HOME] = Page(HOME, "Access Denied", "Access Denied\nYou don't have permission to access this page on this server.")
    clean.json_responses = [PLAN_LIST]
    clean.script = [call("open", url=NEW), call("finish", pages=[], verified=[], unverified=["사이트가 자동 접속을 막아 신상품 목록을 확인하지 못했어요"], page_url="")]
    res = lookup.run(ASKED_LIST, allowed={NEW})                            # 목록 페이지의 주소는 열어도 되는 주소다(사용자가 줬다)
    assert [u for u, _ in mall.fetched] == [HOME]                          # 그래도 막힌 뒤로는 같은 사이트의 목록 페이지를 열지 않았다
    assert "자동 접속을 막" in json.loads(clean.seen_inputs[1][-1]["output"])["message"]
    assert res["pages"] == [] and res["unverified"] and res["from_search"]                # 못 읽었다고 알리고, 검색이 알려 준 것은 '확인한 것이 아니다'와 함께 넘긴다


def test_tool_result_cut_for_the_next_turn_says_it_was_cut():
    """다음 턴으로 넘길 때 긴 찾아보기 결과는 앞부분만 남긴다. 잘렸다는 표시가 없으면 비서는 남은 조각이 전부인 줄 알고
    "확인되지 않았어요"라고 답한다("그중에 제일 싼 건 뭐야?"에 세 번 가운데 두 번 그랬다. 2026-12-04). 잘렸으면 다시 찾아보라고 적어 둔다."""
    from app import agent

    long = json.dumps({"status": "ok", "pages": [{"url": HOME, "content": "가 " * 3000}]}, ensure_ascii=False)
    kept = agent._saved_tool_output("web_lookup", "c1", {}, long)["output"]
    assert len(kept) < len(long) and "다시 찾아" in kept[-80:]
    short = json.dumps({"status": "ok"})
    assert agent._saved_tool_output("web_lookup", "c2", {}, short)["output"] == short    # 짧은 결과는 그대로
