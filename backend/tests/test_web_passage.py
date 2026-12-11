"""선생님이 말한 범위가 뚝딱에 없을 때: 웹에서 그 지문을 찾아보고, 찾으면 자료함 확인 카드까지 이어 간다.

2026-12-05 밤 stage 에서 있었던 일이다. 선생님이 "워크북 필요햐" → "비상 교과서 3,4과"라고 하자 비서는 뚝딱 범위 찾기를 두 번 부른 뒤
"비상 교과서 3·4과 지문을 뚝딱에서 찾지 못했어요. 지문을 사진이나 파일로 보내 주시거나 붙여 넣어 주시면 …"으로 끝냈다.
그 답을 받은 선생님은 지문을 직접 구해 와야 해서 거기서 멈췄다(32분 뒤에야 모의고사로 바꿔 다시 부탁했다).
- 범위 찾기는 교재를 짚어 말했는데 없을 때도 저장된 범위만 돌려주고 아무 말이 없었다. 비서에게 주는 안내는 "찾지 못했다고 말하고 보내 달라고 한다"였다.
- 웹을 찾는 도구, 주소의 글을 자료로 받는 도구, 자료함 확인 카드는 이미 있었다. 그 셋을 잇는 길이 없었다.

여기서는 가짜 웹(검색 결과와 페이지를 정해 둔 브라우저)과 가짜 모델(지시문대로 하는 일을 규칙으로 흉내 낸 것)로 찾은 경우와 못 찾은 경우를 가른다.
실제 모델이 지시문을 따르는지는 scripts/web_passage_check.py --real-model 과 배포 서버에서 본다.
"""

from __future__ import annotations

import pytest

from app import agent, db, generation, materials
from app.browser import Page, get_browser, set_browser
from evals.tukddak_stub import TEACHER
from tests.conftest import wait_for
from tests.test_generation import tk  # noqa: F401  (가짜 뚝딱과 로그인한 선생님)
from evals import material_samples as samples
from tests.test_materials import call, say, thread_of

BLOG = "https://blog.example.com/visang-english1-lesson3"
WORDS = "https://cafe.example.com/visang-lesson3-words"
OTHER = "https://school.example.com/visang-lesson3-reading"
TITLE = "비상 고2 영어Ⅰ 3과 본문 (Lesson 3. The Power of Small Habits)"
P1 = ("Most people believe that big results require big actions, so they wait for a perfect moment to change everything at once. "
      "However, researchers who study behavior have found that tiny routines, repeated every day, shape our lives far more than rare bursts of effort. "
      "A student who reads ten pages each night finishes more than a dozen books in a year without ever feeling overwhelmed.")
P2 = ("Small habits also change how we see ourselves. Each time you keep a simple promise, such as making your bed or reviewing one page of notes, "
      "you collect a piece of evidence that you are a reliable person. Over time these small pieces of evidence build a new identity, "
      "and the identity makes the next good choice easier. That is why experts advise starting with a habit so small that it is impossible to fail.")
LESSON = f"Lesson 3. The Power of Small Habits\n\n{P1}\n\n{P2}"
VOCAB = "habit 습관\nroutine 일과\nevidence 증거\nidentity 정체성\noverwhelmed 압도된"


class Web:
    """검색어마다 정해 둔 결과를, 주소마다 정해 둔 글을 돌려주는 가짜 웹. 무엇을 찾고 어디를 열었는지 적어 둔다."""
    name, is_fake = "가짜", True

    def __init__(self, results: list[dict], pages: dict[str, tuple[str, str]]) -> None:
        self.results, self.pages, self.searched, self.opened = results, pages, [], []
        self.more: list[str] = []

    def search_with_summary(self, query, limit=5, style="detail"):
        self.searched.append(query)
        return {"summary": "관련 페이지가 있습니다" if self.more else "", "results": self.results, "more": self.more}

    def fetch(self, url, max_chars=8000, search=None, timeout_ms=25000):
        self.opened.append(url)
        if url not in self.pages:
            raise RuntimeError("열리지 않는 주소")
        title, text, *files = self.pages[url]
        return Page(url, title, text, files=files[0] if files else [])


@pytest.fixture
def web():
    old = get_browser()

    def use(results: list[dict], pages: dict[str, tuple[str, str]]) -> Web:
        w = Web(results, pages)
        set_browser(w)
        return w

    yield use
    set_browser(old)


def tools_called(events: list[dict]) -> list[str]:
    return [e["name"] for e in events if e["type"] in ("tool", "approval")]


def answer(events: list[dict]) -> str:
    return next(e["text"] for e in events if e["type"] == "done")


def that_night(tk) -> list[dict]:  # noqa: F811
    """그날 선생님이 한 말 그대로."""
    tk.thread = thread_of(say(tk.c, "워크북 필요햐"))
    return say(tk.c, "비상 교과서 3,4과", thread_id=tk.thread)


# ---------------------------------------------------------------- 찾은 경우: 읽어 온 곳과 지문이 보이고, '넣기'를 눌러야 들어가고, 처음 부탁으로 이어진다

def test_a_range_not_in_tukddak_is_found_on_the_web_and_offered_for_the_library(tk, web):  # noqa: F811
    w = web([{"title": TITLE, "url": BLOG}], {BLOG: (TITLE, LESSON)})
    events = that_night(tk)
    assert tools_called(events) == ["tukddak_find_material", "material_find_on_web", "tukddak_register_passage"], tools_called(events)
    assert w.searched and "비상" in w.searched[0] and w.opened == [BLOG]      # 웹을 찾아봤고, 찾은 그 페이지를 읽었다
    card = next(e["approval"] for e in events if e["type"] == "approval")
    rows = dict(card["rows"])
    assert card["title"] == "뚝딱 자료함에 넣을까요?" and card["labels"] == ["취소", "넣기"]
    assert rows["읽어 온 곳"] == f"{materials._clip(TITLE, 40)} (blog.example.com)"      # 어디서 찾았는지
    assert rows["지문"].startswith("2개\n· Most people believe that big results") and rows["그다음"] == "워크북 만들기 확인 카드를 띄워요"
    assert "선생님 교재의 본문과 같은지" in card["note"]      # 웹의 글은 일부만 실렸거나 다른 판일 수 있다
    assert card["detail"] == {"open": "지문 전체 보기", "sources": [{"name": TITLE, "site": "blog.example.com", "url": BLOG}]}
    # 카드에서 펼치는 지문은 자료함에 들어갈 글 그대로이고(웹에서 실제로 읽은 글), 읽어 온 곳이 함께 적힌다
    shown = tk.c.get(f"/api/approvals/{card['id']}/detail").json()["items"]
    assert [it["text"] for it in shown] == [P1, P2] and all(it["source"]["url"] == BLOG for it in shown)
    assert "찾았어요" in answer(events) and "지문 전체 보기" in answer(events)
    # '넣기'를 누르기 전에는 들어가지 않는다
    before = len(tk.world.user_passage_sources)
    assert tk.c.get("/api/approvals").json()[0]["status"] == "pending" and len(tk.world.user_passage_sources) == before
    assert tk.c.post(f"/api/approvals/{card['id']}/approve").status_code == 200
    nxt = wait_for(lambda: db.one("select meta from messages where thread_id=:t and meta->>'kind'='approval_next'", t=tk.thread), timeout=20)
    assert "이어서 워크북을 만들 내용이에요" in nxt["meta"]["headline"]
    src = tk.world.user_passage_sources[-1]
    assert len(tk.world.user_passage_sources) == before + 1 and src["source_name"] == "비상 교과서 3·4과 본문"
    assert [p["passage_text"] for p in tk.world.user_passages if p["source_id"] == src["id"]] == [P1, P2]      # 읽어 온 글 그대로
    # 넣고 나면 처음 부탁(워크북)의 확인 카드가 이어서 뜬다. 크레딧이 드는 '만들기'는 그 카드에서 따로 누른다
    made = nxt["meta"]["approval"]
    assert made["tool"] == "tukddak_generate" and made["status"] == "pending" and dict(made["rows"])["자료"].startswith("워크북")
    assert tk.world.starts() == []


def test_a_page_without_the_passage_is_passed_over_for_the_next_result(tk, web):  # noqa: F811
    """처음 연 곳이 단어장뿐이면 찾아본 결과의 다른 주소를 열어 본다."""
    w = web([{"title": "비상 3과 단어", "url": WORDS}, {"title": TITLE, "url": OTHER}], {WORDS: ("비상 3과 단어", VOCAB * 3), OTHER: (TITLE, LESSON)})
    events = that_night(tk)
    assert w.opened == [OTHER]      # 제목에 단어라고 적힌 곳은 뒤로 미루고 본문이라고 적힌 곳부터 연다. 거기서 찾았으니 단어장은 열지 않았다
    card = next(e["approval"] for e in events if e["type"] == "approval")
    assert dict(card["rows"])["읽어 온 곳"].endswith("(school.example.com)")
    assert [it["text"] for it in tk.c.get(f"/api/approvals/{card['id']}/detail").json()["items"]] == [P1, P2]
    with db.acting_as(TEACHER):      # 단어장을 연 결과가 그 자리에서 다음 걸음을 알려 준다(지시문에 경우마다 적어 두지 않는다)
        words, _ = call("material_open_url", {"url": WORDS}, tk.thread)
        lesson, _ = call("material_open_url", {"url": OTHER}, tk.thread)
    assert words["english_passages"] == 0 and "다른 주소를 두 곳까지" in words["passage_note"]
    assert lesson["english_passages"] == 2 and "passage_note" not in lesson


def test_a_passage_put_up_as_a_file_is_read_from_the_page_it_hangs_on(tk, web, monkeypatch):  # noqa: F811
    """실제 웹에서는 교과서 본문이 글이 아니라 파일로 올라와 있는 일이 많다(2026-12-06: 블로그 세 곳이 모두 PDF 로만 올려 두었다). 그 파일을 읽는다."""
    files = [{"text": "3과 어휘.hwpx", "url": "https://files.example.com/a/voca.hwpx?sig=1"}, {"text": "3과 본문 해석.hwpx", "url": "https://files.example.com/a/body.hwpx?sig=2"}]
    w = web([{"title": TITLE, "url": BLOG}], {BLOG: (TITLE, "비상 영어Ⅰ 3과 자료입니다. 어휘 정리와 해석 자료를 파일로 올립니다. 필요한 파일을 받아서 출력해 쓰세요.", files)})
    got: list[str] = []
    monkeypatch.setattr(materials, "_download", lambda url: (got.append(url), (samples.hwpx([P1]), "application/hwp+zip"))[1])
    events = that_night(tk)
    assert tools_called(events) == ["tukddak_find_material", "material_find_on_web", "tukddak_register_passage"]      # 페이지 열기와 파일 받기가 도구 한 번 안에서 끝난다
    assert w.opened == [BLOG, BLOG] and got == [files[1]["url"]]      # 본문이 든 파일만 받았다. 받는 주소는 페이지에서 다시 읽은 것이다
    lines = [e["summary"] for e in events if e["type"] == "tool" and e["name"] == "material_find_on_web"]
    assert lines == ["웹에서 찾아 읽었어요 · 영어 지문 1개"], lines
    card = next(e["approval"] for e in events if e["type"] == "approval")
    assert dict(card["rows"])["읽어 온 곳"] == f"{materials._clip(TITLE, 40)} (blog.example.com)\n파일 3과 본문 해석.hwpx"      # 파일이 붙어 있던 페이지와 파일 이름
    assert card["detail"]["sources"] == [{"name": TITLE, "site": "blog.example.com", "url": BLOG, "file": "3과 본문 해석.hwpx"}]
    assert [it["text"] for it in tk.c.get(f"/api/approvals/{card['id']}/detail").json()["items"]] == [P1]
    # 읽어 온 파일은 확인 카드에만 쓰고 선생님이 보낸 기본 자료로 바꾸지 않는다
    with db.acting_as(TEACHER):
        assert materials.latest_ids(tk.thread) == []
        # 그 페이지에 없는 파일을 달라고 하면 붙어 있는 파일의 이름을 알려 준다
        out, _ = call("material_open_url", {"url": BLOG, "file": "4과 본문.pdf"}, tk.thread)
    assert out["status"] == "error" and "3과 어휘.hwpx, 3과 본문 해석.hwpx" in out["message"]


# ---------------------------------------------------------------- 못 찾은 경우: 찾아본 것을 말한 뒤에 보내 달라고 한다

@pytest.mark.parametrize("results, pages, opened", [
    ([], {}, []),                                                                        # 검색에 아무것도 나오지 않았다
    ([{"title": "비상 3과 단어", "url": WORDS}], {WORDS: ("비상 3과 단어", VOCAB * 3)}, [WORDS]),      # 나온 곳에 본문이 없었다
])
def test_when_the_web_has_no_passage_the_teacher_hears_what_was_tried_before_being_asked(tk, web, results, pages, opened):  # noqa: F811
    w = web(results, pages)
    events = that_night(tk)
    assert "material_find_on_web" in tools_called(events) and w.searched and w.opened == opened
    assert not [e for e in events if e["type"] == "approval"]      # 지어낸 지문으로 카드를 띄우지 않는다
    said = answer(events)
    assert "웹에서" in said and "찾아봤" in said, said
    assert said.index("찾아봤") < said.index("사진이나 파일")      # 찾아본 것을 말한 뒤에 부탁한다
    assert "뚝딱에서 찾지 못했어요" not in said
    assert tk.world.user_passage_sources[-1]["source_name"] != "비상 교과서 3·4과 본문"


# ---------------------------------------------------------------- 뚝딱에 있는 범위는 그대로

def test_a_range_that_is_in_tukddak_does_not_go_to_the_web(tk, web):  # noqa: F811
    w = web([{"title": TITLE, "url": BLOG}], {BLOG: (TITLE, LESSON)})
    events = say(tk.c, "3과 워크북 만들어 줘")
    assert tools_called(events) == ["tukddak_overview", "tukddak_generate"] and w.searched == [] and w.opened == []
    assert next(e["approval"] for e in events if e["type"] == "approval")["tool"] == "tukddak_generate"


def test_find_material_says_when_the_named_book_is_not_in_tukddak(tk):  # noqa: F811
    with db.acting_as(TEACHER):
        missing = generation.find_material({"name": "비상", "lesson": "3"})
        assert missing["in_tukddak"] is False and "material_find_on_web" in missing["message"] and "지어내지" in missing["message"]
        assert {c["kind"] for c in missing["candidates"]} <= {"저장한 시험 범위", "지난번에 쓴 범위"}      # 늘 나가는 후보만 남았다
        assert generation.find_material({"year": 2031, "month": 3, "grade": 2})["in_tukddak"] is False      # 뚝딱에 없는 시험
        assert generation.find_material({"name": "수능특강", "lesson": "9"})["in_tukddak"] is False      # 교재는 있어도 그 강이 없다
        for asked in ({"name": "영어Ⅰ", "lesson": "3"}, {"name": "영어Ⅰ"}, {"name": "수능특강", "lesson": "3"}, {"year": 2026, "month": 9, "grade": 2}):
            assert "in_tukddak" not in generation.find_material(asked), asked      # 있는 것에는 붙지 않는다
        for asked in ({"lesson": "3"}, {"lesson": "9"}, {}):
            assert "in_tukddak" not in generation.find_material(asked), asked      # 이름 없이 '3과'만 말하면 지금처럼 저장된 범위에서 짐작한다


def test_mock_exam_without_a_grade_asks_without_searching_then_can_report_a_real_miss(tk, monkeypatch):  # noqa: F811
    lookups = []

    def missing_exam(grade, year, month):
        lookups.append((grade, year, month))
        return None

    monkeypatch.setattr(generation.tukddak, "mock_exam", missing_exam)
    tid = thread_of(say(tk.c, "지문 좀 봐 줘"))
    args = {"year": 2026, "month": 9, "numbers": [30, 31]}
    out, ui = call("tukddak_find_material", args, tid)
    assert lookups == []
    assert out["status"] == "error" and out["needs_grade"] is True
    assert {"in_tukddak", "candidates", "searched"}.isdisjoint(out)
    assert "다시 부른다" in out["message"] and "웹에서 찾지도 않는다" in out["message"] and "한 번만" in out["message"]
    assert "web_lookup" not in out["message"]
    assert ui["status"] == "asked" and ui["summary"] == "모의고사를 찾으려면 학년이 필요해요"

    found, done = call("tukddak_find_material", {**args, "grade": 2}, tid)
    assert lookups == [(2, 2026, 9)]
    assert found["status"] == "ok" and found["in_tukddak"] is False and "material_find_on_web" in found["message"]
    assert done["status"] == "ok" and done["summary"] == "뚝딱에서 범위를 찾아봤어요"
    with db.acting_as(TEACHER):
        rows = db.q("select outcome, detail from audit_log where thread_id=:t and tool='tukddak_find_material' order by id", t=tid)
    assert [row["outcome"] for row in rows] == ["refused", "ok"]
    assert "아직 찾아보지 않았다" in rows[0]["detail"]["reason"]


def test_refusals_without_material_point_to_the_web_first(tk):  # noqa: F811
    for refs in ([], ["ext:00000000-0000-4000-8000-000000000000:0"]):
        out, _ = call("tukddak_generate", {"kind": "workbook", "refs": refs})
        assert out["status"] == "error" and "material_find_on_web" in out["message"], out
        assert out["message"].index("material_find_on_web") < out["message"].index("사진이나 파일")      # 보내 달라는 것은 찾아본 뒤다


# ---------------------------------------------------------------- 확인 카드: 웹에서 온 글만 읽어 온 곳을 적고, 원문은 카드에 싣지 않는다

def test_the_card_names_the_web_page_only_for_web_materials_and_keeps_the_text_out(tk, web):  # noqa: F811
    web([], {BLOG: (TITLE, LESSON)})
    tid = thread_of(say(tk.c, "지문 좀 봐 줘"))
    opened, _ = call("material_open_url", {"url": BLOG}, tid)
    assert (opened["english_passages"], opened["fits_tukddak"]) == (2, 2)
    _, ui = call("tukddak_register_passage", {"attachment_ids": [opened["attachment_id"]]}, tid)
    card = ui["approval"]
    assert P1 not in str(card) and P1[:44] in dict(card["rows"])["지문"]      # 카드에는 첫머리만. 전체는 펼칠 때 받는다
    args = db.one("select args from approvals where id=:i", i=card["id"])["args"]
    assert P1[:30] not in str(args)      # 확인 카드에 원문을 복사해 두지 않는다
    # 선생님이 붙여 넣은 글에는 읽어 온 곳이 없다. 지문 전체 보기는 똑같이 된다
    say(tk.c, P1, thread_id=tid)
    _, pasted = call("tukddak_register_passage", {}, tid)
    assert "읽어 온 곳" not in dict(pasted["approval"]["rows"]) and pasted["approval"]["detail"] == {"open": "지문 전체 보기", "sources": []}
    assert pasted["approval"]["note"] == "뚝딱이 지문을 분석하느라 1분쯤 걸려요."
    assert [it["text"] for it in tk.c.get(f"/api/approvals/{pasted['approval']['id']}/detail").json()["items"]] == [P1]
    # 다른 선생님은 볼 수 없고, 자료를 지우면 보여 주지 않는다. 지문이 없는 카드에는 펼칠 것이 없다
    from evals.tukddak_stub import OTHER as OTHER_TEACHER
    assert tk.login(OTHER_TEACHER).get(f"/api/approvals/{card['id']}/detail").status_code == 404
    assert tk.c.delete(f"/api/attachments/{opened['attachment_id']}").status_code == 200
    assert tk.c.get(f"/api/approvals/{card['id']}/detail").status_code == 410


def test_a_page_that_chops_the_passage_into_pieces_is_not_taken_for_the_lesson():
    """문장마다 해설을 단 글은 본문이 짧은 토막 여럿으로 읽힌다(2026-12-06 stage: 25개 가운데 2개만 넣을 수 있었고 그 둘도 본문의 한 토막이었다)."""
    item = lambda text: {"passage": text, "choices": [], "instruction": "", "number": ""}      # noqa: E731
    whole = {"reading": {"items": [item(P1), item(P2)]}}
    pieces = {"reading": {"items": [item("Nairobi, Kenya is unique because it is the world's only capital with a national park, which attracts many international visitors every year.")] * 23 + [item(P1), item(P2)]}}
    assert materials.passage_counts(whole) == {"english_passages": 2, "fits_tukddak": 2}
    got = materials.passage_counts(pieces)
    assert got["english_passages"] == 25 and got["fits_tukddak"] == 2 and got["in_pieces"] and "확인 카드를 띄우지 않고" in got["pieces_note"]
    from app import gateway

    assert "in_pieces 가 있으면 본문이 토막 난 글이라 본문으로 쓰지 않는다" in gateway.REGISTRY["material_open_url"].description      # 모델은 도구 설명과 결과의 pieces_note 로 안다


# ---------------------------------------------------------------- 웹에서 받은 자료는 영어 본문만 넣는다
# 2026-12-06 에 실제로 받은 블로그 PDF 의 모양: 문장마다 번호와 해석이 붙고, 한 줄에 앞 문장의 해석과 다음 영어 문장이 함께 있다.
HANDOUT = """영어1 비상(홍민표) 03과 본문 해석 ①
When Sports Meets Science
스포츠가 과학을 만날 때
part ①
➊① Human beings are capable of doing amazing things through sports.
① 인간은 스포츠를 통해서 놀라운 것들을 할 수 있습니다. ② Look at sprinters running through the field or baseballs flying into the catcher's glove.
② 경기장을 관통해서 달리는 단거리 주자(sprinter) 또는 포수의 글러브 속으로 날아 들어가는 야구공들을 보세요. ③ The precision and power they show seem like magic.
⑥ 자메이카의 단거리 선수, 우사인 볼트(Usain Bolt)는 2009년에 9.58초를 기록했다. ⑦ Usain Bolt broke the world record for the 100-meter sprint in 2009.
Ⓠ① Underline the two factors that influence sprinters' running speed.
Ⓐ① how hard they hit the ground with their feet, how many steps they take
https://moruhaka.tistory.com
[3] 평화로운 접근법: 나이로비의 사자들 (Lions in Nairobi)
ⓒ 본문에 대한 저작권은 저자와 출판사에 있습니다."""
BODY = """When Sports Meets Science
Human beings are capable of doing amazing things through sports.
Look at sprinters running through the field or baseballs flying into the catcher's glove.
The precision and power they show seem like magic.
Usain Bolt broke the world record for the 100-meter sprint in 2009."""


def test_only_the_english_body_is_kept_from_a_web_handout():
    assert materials.body_only(HANDOUT) == BODY      # 해석, 문장 번호, 이름표, 확인 질문과 답, 블로그 주소, 한국어 제목이 빠진다. 남은 글은 그대로다
    assert materials.body_only(P1) == P1 and materials.body_only(f"{P1}\n\n{P2}") == f"{P1}\n\n{P2}"      # 영어뿐인 글은 건드리지 않는다
    assert materials.body_only('He said, "I ran 100 meters (about 109 yards) in 9.58 seconds."') == 'He said, "I ran 100 meters (about 109 yards) in 9.58 seconds."'


def test_web_passages_go_in_as_english_only_and_page_splits_do_not_drop_whole_sentences():
    long = lambda t: (t + " ") * 3      # noqa: E731
    marked = "part ①\n➊① " + P1 + "\n① 대부분의 사람들은 큰 결과에는 큰 행동이 필요하다고 믿습니다."
    text, why = materials.library_text({"passage": marked, "web": True})
    assert (text, why) == (P1, "")
    assert materials.library_text({"passage": marked})[0] == marked      # 선생님이 보낸 자료는 전처럼 그대로 둔다
    # 여러 쪽에 걸친 본문: 문장의 처음과 끝에 맞게 나뉜 칸은 넣고, 문장 가운데에서 끊긴 칸만 뺀다
    assert materials.library_text({"passage": long(P1), "cut": "end", "web": True})[1] == ""
    assert materials.library_text({"passage": long(P1).strip()[:-40], "cut": "end", "web": True})[1] == "쪽이 잘려 온전하지 않아요"
    assert materials.library_text({"passage": long(P1), "cut": "end"})[1] == "쪽이 잘려 온전하지 않아요"      # 선생님이 보낸 자료의 잘린 지문은 전처럼 뺀다
    assert "잘렸다고 말하지 않는다" in materials._cut_note({"passage": long(P1), "cut": "end"}, True)      # 모델에게도 빠진 글이 없다고 알린다
    assert materials._cut_note({"passage": long(P1), "cut": "end"}, False) == materials._cut_note({"passage": long(P1).strip()[:-40], "cut": "end"}, True) == "쪽이 잘려 온전하지 않다"
    assert materials.library_text({"passage": "② 그들이 보여주는 정확함과 힘은 마법과도 같습니다. " * 6, "web": True}) == ("", "지문이 너무 짧아요")      # 한국어뿐인 칸


def test_a_web_page_with_translations_and_sentence_numbers_is_offered_as_english_only(tk, web):  # noqa: F811
    """찾은 글에 해석과 문장 번호가 붙어 있어도 카드의 '지문 전체 보기'와 자료함에는 영어 본문만 들어간다."""
    handout = (f"part ①\n➊① {P1}\n① 대부분의 사람들은 큰 결과에는 큰 행동이 필요하다고 믿습니다.\n\n"
               f"part ②\n➋① {P2}\n① 작은 습관은 우리가 자신을 보는 방식도 바꿉니다.")
    web([{"title": TITLE, "url": BLOG}], {BLOG: (TITLE, handout)})
    events = that_night(tk)
    card = next(e["approval"] for e in events if e["type"] == "approval")
    assert "영어 본문만" in card["note"]
    assert [it["text"] for it in tk.c.get(f"/api/approvals/{card['id']}/detail").json()["items"]] == [P1, P2]
    with db.acting_as(TEACHER):      # 모델도 카드에 무엇이 올랐는지 안다(카드를 띄운 결과의 prepared)
        told = materials.register_brief(db.one("select args from approvals where id=:i", i=card["id"])["args"])
    assert told["passages_on_card"] == 2 and "english_only" in told and told["skipped"].startswith("없다")
    for must in ("어디서 찾았는지", "지문 전체 보기", "넣기", "이어서 뜬다"):      # 답에서 말할 것도 카드를 띄운 그 결과가 알려 준다
        assert must in told["say"], must
    before = len(tk.world.user_passage_sources)
    assert tk.c.post(f"/api/approvals/{card['id']}/approve").status_code == 200
    wait_for(lambda: len(tk.world.user_passage_sources) == before + 1, timeout=20)
    src = tk.world.user_passage_sources[-1]
    assert [p["passage_text"] for p in tk.world.user_passages if p["source_id"] == src["id"]] == [P1, P2]


def test_two_lessons_that_overflow_one_bundle_are_registered_lesson_by_lesson(tk, web):  # noqa: F811
    """한 묶음에는 지문이 10개까지만 들어간다. 두 과를 한 묶음에 넣으려다 넘치면 뒤의 지문을 버리지 않고 과마다 따로 넣게 한다(2026-12-06 stage: 1·2과 11개 가운데 1개가 빠졌다)."""
    lesson = lambda n, k: "\n\n".join(f"Lesson {n}, part {i + 1} begins here. {P1}" for i in range(k))      # noqa: E731
    one, two = "https://blog.example.com/lesson1", "https://blog.example.com/lesson2"
    web([], {one: ("비상 영어Ⅰ 1과 본문", lesson(1, 4)), two: ("비상 영어Ⅰ 2과 본문", lesson(2, 8))})
    tk.thread = thread_of(say(tk.c, "워크북 필요햐"))
    with db.acting_as(TEACHER):
        ids = [call("material_open_url", {"url": u}, tk.thread)[0]["attachment_id"] for u in (one, two)]
    out, shown = call("tukddak_register_passage", {"attachment_ids": ids, "name": "비상 영어Ⅰ 1·2과 본문", "then_generate": {"kind": "workbook"}}, tk.thread)
    assert out["status"] == "error" and "자료(과)마다 묶음을 따로" in out["message"] and "모두 12개" in out["message"], out
    assert shown["summary"] == "지문이 많아서 과마다 따로 넣어요"
    cards = [call("tukddak_register_passage", {"attachment_ids": [i], "name": f"비상 영어Ⅰ {n}과 본문", "then_generate": {"kind": "workbook"}}, tk.thread)[1]["approval"]
             for n, i in ((1, ids[0]), (2, ids[1]))]
    assert [dict(c["rows"])["지문"].split("\n")[0] for c in cards] == ["4개", "8개"] and all("빠진 지문" not in dict(c["rows"]) for c in cards)      # 빠진 지문 없이 과마다 카드 하나
    assert "과마다 따로" in agent.SYSTEM


def test_the_model_is_told_to_look_on_the_web_before_asking_the_teacher():
    told = agent.SYSTEM if hasattr(agent, "SYSTEM") else ""
    with db.acting_as(TEACHER):
        told = told or agent.build_instructions(None, "비상 교과서 3,4과", None)[0]
    fallback = told.index("- 뚝딱에 없는 범위")
    grade_rule = told[told.index("- 모의고사의 학년이 없어"):fallback]
    assert "needs_grade" in grade_rule and "웹에서 찾지 않는다" in grade_rule and "grade 를 넣어 바로 다시 조회" in grade_rule
    rule = told[fallback:told.index("- 뚝딱에서 이미 만든 문항 고치기")]
    assert "실제 조회를 완료한 결과(status 가 ok)" in rule.splitlines()[0]
    for must in ("material_find_on_web", "tukddak_register_passage", "then_generate", "폴더의 학년", "한 번", "prepared", "무엇을 찾아봤는지", "지어내지 않는다"):
        assert must in rule, must
    assert rule.index("material_find_on_web") < rule.index("사진이나 파일")      # 보내 달라는 것은 찾아본 뒤에 남는 마지막 길이다
    assert "찾지 못했다고 말하고, 그 지문을 사진이나 파일로" not in told      # 예전 안내


def test_short_english_sentences_that_share_a_line_with_their_translation_are_kept():
    """한줄해석 자료는 영어 문장과 그 해석이 한 줄에 있다. 짧은 문장이라고 본문에서 빠지면 안 된다(리뷰: 'I was shocked. 나는 충격을 받았다.'가 통째로 사라졌다)."""
    from app.materials import body_only

    text = ("① Jinho invited me to his magic show the other day. 진호는 지난번에 나를 마술 공연에 초대했다.\n"
            "② I was shocked. 나는 충격을 받았다.\n"
            "③ Why not? 왜 안 되겠는가?\n"
            "④ She smiled.\t그녀는 미소 지었다.\n"
            "3과 본문 The Races 해석\n"
            "정답: B.")
    assert body_only(text).split("\n") == ["Jinho invited me to his magic show the other day.", "I was shocked.", "Why not?", "She smiled."]
