"""찾아보기 에이전트: 질의 다듬기, 틀린 페이지에서 다시 찾기, 확인한 것과 못 한 것 구분. 모델과 브라우저는 가짜로 고정한다."""

import json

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


def test_news_is_searched_two_ways_and_both_summaries_are_handed_over(clean, shop):
    """질의 다듬기: 소식·결과는 받은 말과, 공식 표기·시점을 넣어 다듬은 검색어 두 갈래로 찾아 둘 다 넘긴다(한쪽이 못 찾아도 다른 쪽이 메운다).
    페이지를 열지 않았으니 '확인한 사실'이라고 하지 않는다."""
    shop.results["손흥민 현재 소속팀 2026년 12월"] = ["https://news.example.com/son"]
    clean.json_responses = [{"kind": "fact", "query": "손흥민 현재 소속팀 2026년 12월", "restated": "손흥민의 현재 소속팀", "must": [], "site": ""}]
    steps: list[str] = []
    res = lookup.run("쏘니 요새 어느 팀에서 뛰어", emit=steps.append)
    assert shop.searched == ["쏘니 요새 어느 팀에서 뛰어", "손흥민 현재 소속팀 2026년 12월"] and shop.styles == ["detail", "detail"] and shop.fetched == []
    # 받은 말로는 결과가 없었으니(빈 결과) 다듬은 검색까지 기다려 둘 다 넘긴다
    assert res["refined"] == "손흥민의 현재 소속팀" and [s["query"] for s in res["from_search"]] == shop.searched
    assert res["verified"] == [] and res["pages"] == [] and "https://news.example.com/son" in res["seen_urls"]
    assert steps == ["찾는 중 · 쏘니 요새 어느 팀에서 뛰어", "찾는 중 · 손흥민 현재 소속팀 2026년 12월", "확인 끝 · 검색 결과를 모았어요"]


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
    given = json.dumps(clean.seen_inputs[1:4], ensure_ascii=False) + " ".join(clean.seen_json_inputs)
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


# ---------------------------------------------------------------- 검색 서비스가 실패할 때

def test_search_retries_without_source_list_when_the_gateway_rejects_it(monkeypatch):
    """날씨처럼 웹페이지 출처가 없는 답에 출처 목록을 달라고 하면 게이트웨이가 500 을 낸다. 출처 목록 없이 다시 찾는다."""
    from types import SimpleNamespace

    from app import browser, llm

    calls = []

    def fake_final(**kw):
        calls.append("include" in kw)
        if "include" in kw:
            raise RuntimeError("Error code: 500 - An internal error occurred while processing your request.")
        return SimpleNamespace(output=[SimpleNamespace(type="web_search_call", action=None)], output_text="지금 맑고 6°C예요.")

    monkeypatch.setattr(llm, "responses_final", fake_final)
    out = browser.openai_search_with_summary("오포 현재 날씨")
    assert calls == [True, False]
    assert out == {"summary": "지금 맑고 6°C예요.", "results": [], "more": []}


def test_answer_without_links_still_reaches_the_conversation(clean, monkeypatch):
    """출처 주소 없이 요약만 온 검색(날씨)도 찾은 것으로 넘긴다."""
    b = ScriptBrowser({}, {})
    b.search_with_summary = lambda q, limit=5, style="detail": {"summary": "지금 맑고 6°C예요.", "results": [], "more": []}
    monkeypatch.setattr(lookup, "get_browser", lambda: b)
    clean.json_responses.append({"kind": "fact", "query": "오포 현재 날씨", "restated": "오포의 지금 날씨", "must": [], "site": ""})
    res = lookup.run("오포 지금 날씨")
    assert res["from_search"] and "6°C" in res["from_search"][0]["summary"] and res["unverified"] == []


def test_failed_search_is_reported_as_a_failure_not_as_nothing_found(clean, monkeypatch):
    b = ScriptBrowser({}, {})

    def boom(q, limit=5, style="detail"):
        raise RuntimeError("Error code: 500")

    b.search_with_summary = boom
    monkeypatch.setattr(lookup, "get_browser", lambda: b)
    clean.json_responses.append({"kind": "fact", "query": "오포 현재 날씨", "restated": "오포의 지금 날씨", "must": [], "site": ""})
    res = lookup.run("오포 지금 날씨")
    assert res["from_search"] == [] and "검색 서비스 오류" in res["unverified"][0] and "결과가 없었어요" not in res["unverified"][0]
