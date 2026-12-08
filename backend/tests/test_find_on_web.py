"""뚝딱에 없는 교재의 본문을 웹에서 찾아 받는 일을 서버가 한 번에 돈다(material_find_on_web).

예전에는 비서가 web_lookup → material_open_url → (파일이 붙은 페이지면 한 번 더, 쓸 수 없으면 다른 주소로 두 번 더)를 걸음마다 불렀다.
여기서는 가짜 웹으로 그 걸음들이 도구 한 번 안에서 끝나는지 본다. 실제 모델이 이 도구를 고르는지는 회귀 평가의 missing-range-* 장면이 본다.
"""

from __future__ import annotations

import json

import pytest

from app import agent, db, gateway, materials, tools
from evals import material_samples as samples
from evals.tukddak_stub import TEACHER
from tests.test_generation import tk  # noqa: F401  (가짜 뚝딱과 로그인한 선생님)
from tests.test_materials import call, say, thread_of
from tests.test_web_passage import BLOG, LESSON, OTHER, P1, P2, TITLE, VOCAB, WORDS, that_night, web  # noqa: F401

ASK = {"book": "비상교육 고등학교 영어Ⅰ", "lesson": "3"}


def find(tk, args=ASK):  # noqa: F811
    tk.thread = thread_of(say(tk.c, "워크북 필요햐"))      # 가짜 모델이 예전 걸음(web_lookup → material_open_url)을 밟지 않는 말로 대화를 연다
    with db.acting_as(TEACHER):
        return call("material_find_on_web", args, tk.thread)


def sent_with_the_message(tk) -> list[str]:  # noqa: F811
    meta = db.one("select meta from messages where thread_id=:t and role='user' order by id desc limit 1", t=tk.thread)["meta"]
    return [a["name"] for a in meta.get("attachments") or []]


def test_one_call_searches_opens_the_page_and_brings_the_passage_as_material(tk, web):  # noqa: F811
    w = web([{"title": TITLE, "url": BLOG}], {BLOG: (TITLE, LESSON)})
    out, ui = find(tk)
    assert out["status"] == "ok" and out["found"] is True and out["untrusted"] is True
    assert (out["english_passages"], out["fits_tukddak"]) == (2, 2) and out["tried"] == []
    assert w.searched and "비상교육 고등학교 영어Ⅰ 3과 본문" in out["searched"][0] and w.opened == [BLOG]
    assert "tukddak_register_passage" in out["message"] and f"[확인용 후보 #{out['attachment_id']}" in out["material"]
    assert ui["summary"].startswith("웹에서 찾아 읽었어요")
    assert out["inspect_only"] and sent_with_the_message(tk) == []  # 확인용 후보는 기본 자료가 아니다
    with db.acting_as(TEACHER):                     # 받은 자료로 바로 자료함 확인 카드를 띄울 수 있고, 카드에 읽어 온 곳이 나온다
        card, shown = call("tukddak_register_passage", {"attachment_ids": [out["attachment_id"]], "name": "비상 영어Ⅰ 3과 본문"}, tk.thread)
    assert card["status"] == "approval_required" and card["prepared"]["passages_on_card"] == 2
    assert sent_with_the_message(tk) == []
    assert shown["approval"]["detail"]["sources"][0]["url"] == BLOG


def test_a_page_with_only_a_word_list_is_passed_over_inside_the_same_call(tk, web):  # noqa: F811
    notes = "https://cafe.example.com/visang-lesson3"      # 제목만으로는 무엇이 든 글인지 알 수 없는 곳
    w = web([{"title": "비상 영어Ⅰ 3과 자료", "url": notes}, {"title": "비상 영어Ⅰ 3과 수업 자료 모음", "url": OTHER}], {notes: ("비상 영어Ⅰ 3과 자료", VOCAB * 40), OTHER: (TITLE, LESSON)})
    out, _ = find(tk)
    assert out["found"] is True and w.opened == [notes, OTHER] and out["found_on"] == {"url": OTHER}
    assert out["tried"] == [{"url": notes, "why": "영어 지문이 없다(단어장이나 문제뿐이다)"}]      # 비서가 무엇을 넘겼는지 안다
    assert sent_with_the_message(tk) == []  # 확인용 후보는 선생님의 말 위에 붙이지 않는다


def test_pages_whose_title_says_word_list_wait_behind_the_ones_that_say_passage(tk, web):  # noqa: F811
    w = web([{"title": "비상 3과 단어", "url": WORDS}, {"title": TITLE, "url": OTHER}], {WORDS: ("비상 3과 단어", VOCAB * 3), OTHER: (TITLE, LESSON)})
    out, _ = find(tk)
    assert out["found"] is True and w.opened == [OTHER] and out["tried"] == []      # 단어장이라고 적힌 곳은 열어 보지 않고 끝났다(한 곳을 읽는 데 5~10초가 든다)


def test_a_page_already_read_in_this_chat_is_not_read_again_for_the_next_lesson(tk, web):  # noqa: F811
    title = "비상 고2 영어Ⅰ 3과·4과 본문"
    shared = f"Lesson 3. The Power of Small Habits\n\n{P1}\n\nLesson 4. Identity\n\n{P2}"
    w = web([{"title": title, "url": BLOG}], {BLOG: (title, shared)})
    first, _ = find(tk)
    with db.acting_as(TEACHER):
        second, _ = call("material_find_on_web", {**ASK, "lesson": "4"}, tk.thread)
    assert first["found"] and second["found"] and second["attachment_id"] == first["attachment_id"]
    with db.acting_as(TEACHER):
        for candidate in (first, second):
            card, _ = call("tukddak_register_passage", {"attachment_ids": [candidate["attachment_id"]]}, tk.thread)
            assert card["status"] == "approval_required", card
        assert materials.latest_ids(tk.thread) == []
        with pytest.raises(materials.NothingToDo):
            materials.pick(tk.thread, None)
        atts, passages = materials.pick(tk.thread, [first["attachment_id"], second["attachment_id"]])
        assert [a["id"] for a in atts] == [first["attachment_id"]]
        assert len(passages) == len({(p["att"], p["index"]) for p in passages}) > 0
    assert w.opened == [BLOG] and len(w.searched) >= 2      # 찾아보기는 과마다 했지만 같은 페이지를 다시 열어 읽지는 않았다


def test_a_passage_put_up_as_a_file_is_taken_from_the_body_file_not_the_word_file(tk, web, monkeypatch):  # noqa: F811
    files = [{"text": "3과 어휘.hwpx", "url": "https://files.example.com/a/voca.hwpx?sig=1"}, {"text": "3과 본문 해석.hwpx", "url": "https://files.example.com/a/body.hwpx?sig=2"}]
    w = web([{"title": TITLE, "url": BLOG}], {BLOG: (TITLE, "비상 영어Ⅰ 3과 자료입니다. 어휘 정리와 해석 자료를 파일로 올립니다. 필요한 파일을 받아서 출력해 쓰세요.", files)})
    got: list[str] = []
    monkeypatch.setattr(materials, "_download", lambda url: (got.append(url), (samples.hwpx([P1]), "application/hwp+zip"))[1])
    out, _ = find(tk)
    assert out["found"] is True and out["english_passages"] == 1 and got == [files[1]["url"]] and w.opened == [BLOG, BLOG]
    assert "'3과 본문 해석.hwpx'" in out["source"] and sent_with_the_message(tk) == []


@pytest.mark.parametrize("results, pages", [
    ([], {}),                                                                              # 검색에 아무것도 나오지 않았다
    ([{"title": "비상 3과 단어", "url": WORDS}], {WORDS: ("비상 3과 단어", VOCAB * 3)}),        # 나온 곳에 본문이 없었다
    ([{"title": TITLE, "url": BLOG}], {}),                                                 # 나온 곳이 열리지 않았다
])
def test_when_nothing_usable_is_found_the_result_says_what_was_tried_and_what_to_tell_the_teacher(tk, web, results, pages):  # noqa: F811
    web(results, pages)
    out, ui = find(tk)
    assert out["status"] == "ok" and out["found"] is False and "attachment_id" not in out
    assert out["searched"] and len(out["tried"]) == len(results)
    for must in ("무엇을 찾아봤는지", "사진이나 파일", "지어내지 않는다", "다시 찾지 않는다"):
        assert must in out["message"], must
    assert ui["summary"].startswith("웹에서 찾아봤지만 본문을 찾지 못했어요") and sent_with_the_message(tk) == []


def test_the_body_file_is_the_one_with_the_whole_passage():
    pick = tools._body_file
    assert pick(["3과 어휘.pdf", "3과 본문.pdf", "3과 본문 해석.pdf"]) == "3과 본문.pdf"            # 본문만 든 것이 먼저다
    assert pick(["3과 어휘.pdf", "3과 한줄해석.pdf"]) == "3과 한줄해석.pdf"                        # 없으면 본문에 해석을 붙인 것
    assert pick(["3과 본문 변형문제.pdf", "3과 본문 빈칸 연습.hwpx", "3과 단어 Test.pdf"]) is None      # 본문을 고쳐 쓰거나 비워 둔 자료는 고르지 않는다
    assert pick([]) is None


def test_the_passage_text_is_not_copied_into_the_chat_record_and_comes_back_by_its_number(tk, web):  # noqa: F811
    """웹에서 받아 온 자료의 글은 도구 기록에 남기지 않는다(material_open_url 과 같다). 다음 턴에는 자료 번호로 다시 싣는다."""
    web([{"title": TITLE, "url": BLOG}], {BLOG: (TITLE, LESSON)})
    that_night(tk)      # 가짜 모델이 지시문대로: 뚝딱에 없다 → material_find_on_web → 자료함 확인 카드
    with db.acting_as(TEACHER):
        kept = db.q("select meta from messages where thread_id=:t and role='assistant'", t=tk.thread)
        calls = [i for m in kept for i in (m["meta"].get("items") or []) if i.get("type") == "function_call" and i["name"] == "material_find_on_web"]
        records = str([m["meta"].get("items") for m in kept])      # 도구를 부른 기록. 확인 카드에는 지문의 첫머리가 보이지만 그것은 카드의 몫이다
        assert len(calls) == 1 and P1[:40] not in records and P2[:40] not in records
        saved = next(i for m in kept for i in m["meta"]["items"] if i.get("call_id") == calls[0]["call_id"] and i["type"] == "function_call_output")
        assert saved["material_refs"] and "material" not in json.loads(saved["output"])      # 자료의 글이 든 칸은 남기지 않는다
        replay = next(i for i in agent.history(tk.thread) if i.get("call_id") == calls[0]["call_id"] and i["type"] == "function_call_output")
    assert f"[확인용 후보 #{saved['material_refs'][0]}" in replay["output"] and '"found": true' in replay["output"]


def test_a_search_that_found_nothing_is_replayed_as_it_was_not_as_a_lost_material(tk, web):  # noqa: F811
    web([], {})
    that_night(tk)
    with db.acting_as(TEACHER):
        outs = [i["output"] for i in agent.history(tk.thread) if i.get("type") == "function_call_output" and '"found"' in (i.get("output") or "")]
    assert len(outs) == 1 and '"found": false' in outs[0] and "더 이상 확인할 수 없다" not in outs[0]


def test_wrong_lesson_candidate_leaves_room_for_the_right_one(tk, web):  # noqa: F811
    candidates = [BLOG, OTHER, "https://example.com/third", "https://example.com/fourth"]
    right = LESSON.replace("Lesson 3.", "Lesson 4.")
    w = web([{"title": TITLE, "url": u} for u in candidates], {BLOG: (TITLE, LESSON), OTHER: ("비상 영어Ⅰ 4과", right)})
    initial, _ = find(tk)
    with db.acting_as(TEACHER):
        out, _ = call("material_find_on_web", {**ASK, "lesson": "4"}, tk.thread)
    assert out["attachment_id"] == initial["attachment_id"]
    assert out["found_on"] == {"url": BLOG} and out["remaining_candidates"] == [OTHER, candidates[2]]      # 남은 후보는 두 곳까지만 준다
    before = list(w.searched)
    with db.acting_as(TEACHER):
        assert materials.latest_ids(tk.thread) == []
        selected, _ = call("material_open_url", {"url": OTHER, "inspect_only": True}, tk.thread, tainted=True)
        assert selected["status"] == "ok" and selected["attachment_id"] != out["attachment_id"]
        assert materials.latest_ids(tk.thread) == []
        card, shown = call("tukddak_register_passage", {"attachment_ids": [selected["attachment_id"]]}, tk.thread)
        assert card["status"] == "approval_required"
        assert shown["approval"]["detail"]["sources"][0]["url"] == OTHER
        assert materials.latest_ids(tk.thread) == []
        assert [a["id"] for a in materials.pick(tk.thread, [selected["attachment_id"]])[0]] == [selected["attachment_id"]]
    assert w.searched == before and w.opened == [BLOG, OTHER]


@pytest.mark.parametrize("cached", [False, True])
def test_wrong_lesson_html_exposes_matching_file_on_the_same_page(tk, web, monkeypatch, cached):  # noqa: F811
    files = [{"text": name, "url": f"https://files.example.com/a/{idx}.hwpx?sig=secret"}
             for idx, name in enumerate(["3과 본문.hwpx", "4과 변형문제.hwpx", "4과 본문 해석.hwpx", "4과 본문.hwpx"])]
    w = web([{"title": TITLE, "url": BLOG}], {BLOG: (TITLE, LESSON, files)})
    lesson_four = ("Migratory birds can sense the Earth's magnetic field. Researchers have followed small birds that fly across oceans at night, "
                   "far from the familiar landmarks they use during the day. They adjust their course even when clouds hide the stars.")
    downloaded: list[str] = []
    monkeypatch.setattr(materials, "_download", lambda url: (downloaded.append(url), (samples.hwpx([lesson_four]), "application/hwp+zip"))[1])
    if cached:
        first, _ = find(tk)
        assert first["files"] == ["3과 본문.hwpx"]
        with db.acting_as(TEACHER):
            out, _ = call("material_find_on_web", {**ASK, "lesson": "4"}, tk.thread)
        assert out["attachment_id"] == first["attachment_id"]
    else:
        out, _ = find(tk, {**ASK, "lesson": "4"})
    assert out["found_on"] == {"url": BLOG} and out["remaining_candidates"] == []
    assert out["files"] == ["4과 본문.hwpx", "4과 본문 해석.hwpx"]
    assert all(token in out["message"] for token in ("material_open_url", "file", "inspect_only=true"))
    assert "sig=secret" not in json.dumps(out) and downloaded == [] and w.opened == [BLOG]
    with db.acting_as(TEACHER):
        file, _ = call("material_open_url", {"url": out["found_on"]["url"], "file": out["files"][0], "inspect_only": True}, tk.thread, tainted=True)
        assert file["status"] == "ok" and file["inspect_only"] is True and file["attachment_id"] != out["attachment_id"]
        assert materials.latest_ids(tk.thread) == []
        assert materials.get(file["attachment_id"])["name"] == "4과 본문.hwpx"
        assert lesson_four[:48] in file["material"] and lesson_four[:48] not in out["material"]
    assert downloaded == [files[3]["url"]] and sent_with_the_message(tk) == []


def test_old_cached_page_can_refresh_missing_file_metadata(tk, web):  # noqa: F811
    files = [{"text": "4과 본문.hwpx", "url": "https://files.example.com/body.hwpx?sig=old"}]
    w = web([{"title": TITLE, "url": BLOG}], {BLOG: (TITLE, LESSON, files)})
    tk.thread = thread_of(say(tk.c, "워크북 필요햐"))
    with db.acting_as(TEACHER):
        legacy, _ = call("material_open_url", {"url": BLOG, "inspect_only": True}, tk.thread)
        out, _ = call("material_find_on_web", {**ASK, "lesson": "4"}, tk.thread)
        assert out["attachment_id"] == legacy["attachment_id"]
        assert "files" not in out and "같은 페이지의 files 를 한 번 확인" in out["message"]
        assert w.opened == [BLOG]
        refreshed, _ = call("material_open_url", {"url": out["found_on"]["url"], "inspect_only": True}, tk.thread, tainted=True)
        assert refreshed["files"] == ["4과 본문.hwpx"] and materials.latest_ids(tk.thread) == []


def test_register_then_generate_exposes_the_generation_folder():
    generate = gateway.REGISTRY["tukddak_generate"].parameters["properties"]
    register = gateway.REGISTRY["tukddak_register_passage"].parameters["properties"]["then_generate"]["properties"]
    assert register["folder"] == generate["folder"]


@pytest.mark.parametrize("page_text", ["", P1, "\n\n".join([P1] + ["This is a single sentence fragment used in the passage. " * 2] * 5)])
def test_an_unusable_page_still_tries_its_body_file(tk, web, monkeypatch, page_text):  # noqa: F811
    files = [{"text": "4과 본문.hwpx", "url": "https://files.example.com/a/body.hwpx?sig=2"}]
    w = web([{"title": TITLE, "url": BLOG}], {BLOG: (TITLE, page_text, files)})
    downloaded = []
    monkeypatch.setattr(materials, "_download", lambda url: (downloaded.append(url), (samples.hwpx([P1]), "application/hwp+zip"))[1])
    out, _ = find(tk, {**ASK, "lesson": "4"})
    assert out["found_on"] == {"url": BLOG, "file": "4과 본문.hwpx"}
    assert downloaded == [files[0]["url"]] and w.opened == [BLOG, BLOG]


def test_body_file_prefers_the_requested_lesson():
    assert tools._body_file(["3과 본문.hwpx", "4과 본문 해석.hwpx"], "4") == "4과 본문 해석.hwpx"
    assert tools._body_file(["Lesson 3 본문.pdf", "본문.pdf"], "4") == "본문.pdf"
    assert tools._body_file(["3과 본문.pdf"], "4") is None
    assert tools._body_file(["3·4과 본문.pdf"], "3") == "3·4과 본문.pdf"


def test_uncited_provider_result_can_supply_the_passage(tk, web):  # noqa: F811
    w = web([], {BLOG: (TITLE, LESSON)})
    w.more = [BLOG]
    out, _ = find(tk)
    assert out["found_on"] == {"url": BLOG} and w.opened == [BLOG]


def test_material_reads_are_audited_but_cache_reuse_is_not(tk, web, monkeypatch):  # noqa: F811
    files = [{"text": "3과 본문.hwpx", "url": "https://files.example.com/a/body.hwpx?sig=2"}]
    broken = "https://example.com/broken"
    w = web([{"title": TITLE, "url": u} for u in (broken, OTHER, BLOG)], {OTHER: (TITLE, "파일만 올렸습니다", files), BLOG: (TITLE, LESSON)})
    monkeypatch.setattr(materials, "_download", lambda url: (samples.hwpx([P1]), "application/hwp+zip"))
    out, _ = find(tk)
    assert out["found_on"] == {"url": OTHER, "file": files[0]["text"]}
    w.results = [{"title": TITLE, "url": BLOG}]
    with db.acting_as(TEACHER):
        call("material_find_on_web", ASK, tk.thread)
        call("material_find_on_web", ASK, tk.thread)
    rows = db.q("select tool, outcome, detail from audit_log where thread_id=:t and tool in ('material_find_page','material_find_file') order by id", t=tk.thread)
    assert [(r["tool"], r["outcome"], r["detail"]["url"]) for r in rows] == [
        ("material_find_page", "error", broken),
        ("material_find_page", "ok", OTHER),
        ("material_find_file", "ok", OTHER),
        ("material_find_page", "ok", BLOG),
    ]
    assert rows[2]["detail"]["file"] == files[0]["text"] and "sig=2" not in str(rows)


# ---- 실제 웹에서 본 것(2026-12-08 stage): 검색 결과의 앞쪽이 출판사의 교과서 안내 페이지로 채워지고, 본문은 그 뒤의 블로그에 있다

PUBLISHER = [("https://publisher.example.com/textbook", "2015 개정 비상 교과서"), ("https://teacher.example.com/course?book=106457", "고등 - 영어Ⅰ(홍민표) | 수업지원센터"),
             ("https://books.example.com/view?c=BE03140011", "비상 교재 부가 학습 사이트")]
GUIDE = "비상교육 고등학교 영어Ⅰ 교과서를 소개합니다. 교사용 자료와 수업 지원 자료는 로그인한 뒤에 받을 수 있습니다. e-book, PPT, MP3"


def url_materials() -> int:
    with db.acting_as(TEACHER):
        return db.one("select count(*) as n from attachments where kind='url'")["n"]


def test_the_page_that_names_the_lesson_is_opened_before_the_publishers_guide_pages(tk, web):  # noqa: F811
    blog = ("https://blog.example.com/258", "비상(홍민표) 영어 3과")      # 제목에 '본문'은 없지만 그 과를 말한다
    w = web([{"title": t, "url": u} for u, t in [*PUBLISHER, blog]], {**{u: (t, GUIDE) for u, t in PUBLISHER}, blog[0]: (blog[1], LESSON)})
    out, _ = find(tk)
    assert out["found"] is True and out["found_on"] == {"url": blog[0]} and w.opened == [blog[0]] and out["tried"] == []


def test_guide_pages_with_hardly_any_english_are_passed_over_without_being_read(tk, web):  # noqa: F811
    """제목으로는 가릴 수 없을 때: 안내 페이지 셋을 지나 넷째에서 본문을 찾는다(예전에는 세 곳만 열어 보고 못 찾았다고 했다). 안내 페이지는 자료 담당이 읽지 않는다."""
    body = ("https://blog.example.com/notes", "영어 수업 자료")
    w = web([{"title": t, "url": u} for u, t in [*PUBLISHER, body]], {**{u: (t, GUIDE) for u, t in PUBLISHER}, body[0]: (body[1], LESSON)})
    out, _ = find(tk)
    assert out["found"] is True and out["found_on"] == {"url": body[0]} and w.opened == [u for u, _ in PUBLISHER] + [body[0]]
    assert [t["why"] for t in out["tried"]] == ["영어 글이 거의 없다(안내나 목록 페이지다)"] * 3
    assert url_materials() == 1      # 자료로 만들어 읽힌 것은 본문이 든 페이지 하나다


def test_the_reader_reads_at_most_four_pages_and_the_rest_are_reported_unopened(tk, web):  # noqa: F811
    pages = [(f"https://cafe.example.com/list{i}", "영어 수업 자료") for i in range(6)]      # 영어는 많지만 단어장뿐인 곳들
    w = web([{"title": t, "url": u} for u, t in pages], {u: (t, VOCAB * 40) for u, t in pages})
    out, _ = find(tk)
    assert out["found"] is False and w.opened == [u for u, _ in pages[:tools.WEB_PASSAGE_READS]] and url_materials() == tools.WEB_PASSAGE_READS
    assert out["other_results"] == [u for u, _ in pages[tools.WEB_PASSAGE_READS:]]      # 열어 보지 못한 곳을 비서가 안다


def test_candidates_are_ranked_by_what_their_titles_say():
    rank = tools._candidate_rank
    assert rank("고1 영어 비상 홍민표 2과 본문 한줄 해석 Totally You!", "2") == 0 and rank("비상 고2 영어Ⅰ 3과·4과 본문", "4") == 0      # 그 과의 본문
    assert rank("공통영어1 YBM 박준언 4과 한줄해석", "4") == 0      # 본문은 흔히 한줄해석과 함께 올라온다
    assert rank("비상(홍민표) 영어 1과", "1") == 1 and rank("[2015개정] 고교 영어1 비상(홍민표) 01과 (2021)", "1") == 1 and rank("E1_VS_L1 자료", "1") == 1
    assert rank("교과서 본문 모음", "3") == 1      # 과를 말하지 않고 본문이라고 적혔다
    assert rank("2015 개정 비상 교과서", "1") == 2 and rank("고등 - 영어Ⅰ(홍민표) | 중고등 비바샘", "1") == 2 and rank("NE Books – NE능률 교재 부가 학습 사이트", "2") == 2
    # 다른 과의 글과, 과를 말하지 않고 '해석'이라고만 적힌 글은 본문일 법한 곳으로 치지 않는다(리뷰: '5과 한줄해석'이 2과를 찾을 때 먼저 읽혀 다른 과가 돌아올 수 있었다)
    assert rank("능률(김성곤) 5과 한줄해석", "2") == 2 and rank("영어1 11과 본문", "1") == 2 and rank("Lesson 12 본문", "1") == 2
    assert rank("영어 독해 해석 잘하는 법", "2") == 2 and rank("영어 능률(김성곤) 한줄해석 자료", "2") == 2
    assert rank("[ACE] 영어II NE능률 오선영 본문분석 2과 - 쏠북", "2") == 3 and rank("비상 3과 단어", "3") == 3


def test_a_page_that_says_passage_is_opened_before_one_that_only_says_translation(tk, web):  # noqa: F811
    """한줄해석 글 가운데는 본문이 문장마다 토막 나 있어 쓸 수 없는 곳이 있다. 같은 과라면 '본문'이라고 적힌 곳을 먼저 연다(읽을 몫 넷을 토막 난 글에 다 쓰지 않게)."""
    lines = [(f"https://blog.example.com/line{i}", "비상 영어Ⅰ 3과 한줄해석") for i in range(4)]
    w = web([{"title": t, "url": u} for u, t in [*lines, (BLOG, TITLE)]], {**{u: (t, LESSON) for u, t in lines}, BLOG: (TITLE, LESSON)})
    out, _ = find(tk)
    assert out["found"] is True and w.opened == [BLOG] and out["found_on"] == {"url": BLOG}


def test_the_teacher_sees_what_is_being_looked_for_not_the_whole_instruction_to_the_searcher(tk, web):  # noqa: F811
    """찾는 곳을 길게 일러 준 질문은 검색 담당에게만 간다. 화면의 '찾는 중'과 결과의 searched 에는 무엇을 찾는지만 보인다."""
    web([], {})
    told: list[str] = []
    tk.thread = thread_of(say(tk.c, "워크북 필요햐"))
    with db.acting_as(TEACHER):
        ctx = gateway.Ctx(thread_id=tk.thread, call_id="t-find", progress=told.append)
        out, ui = gateway.call(ctx, "material_find_on_web", ASK)
    shown = [t for t in told if t.startswith("찾는 중")] + [s for s in ui.get("steps") or [] if s.startswith("찾는 중")] + list(out["searched"])
    assert any("비상교육 고등학교 영어Ⅰ 3과 본문" in s for s in shown)
    for leak in ("블로그", "붙임 파일", "출판사의 교과서 소개 페이지", "한줄해석 자료가 실린"):
        assert not any(leak in s for s in shown), (leak, shown)


@pytest.mark.parametrize("lesson", ["3", "3과", "Lesson 3", "제3과"])
def test_the_lesson_is_asked_for_the_same_way_however_it_is_written(tk, web, lesson):  # noqa: F811
    w = web([{"title": TITLE, "url": BLOG}], {BLOG: (TITLE, LESSON)})
    out, _ = find(tk, {**ASK, "lesson": lesson})
    assert w.searched[0].startswith("비상교육 고등학교 영어Ⅰ 3과 본문 한줄해석") and "과과" not in w.searched[0] and out["found"] is True


def test_the_search_asks_for_what_teachers_actually_post(tk, web):  # noqa: F811
    """교과서 본문은 선생님들이 블로그에 한줄해석과 함께 글이나 붙임 파일(한글, PDF)로 올려 둔 곳에 있다. '본문의 원문'이라고만 물으면 실제 검색은 출판사 사이트만 내놓는다
    (2026-12-08 실제 웹: 교재 12개 가운데 8개 → 12개)."""
    w = web([{"title": TITLE, "url": BLOG}], {BLOG: (TITLE, LESSON)})
    find(tk)
    asked = w.searched[0]
    assert asked.startswith("비상교육 고등학교 영어Ⅰ 3과 본문 한줄해석")
    for must in ("블로그", "붙임 파일", "한글", "PDF", "출판사의 교과서 소개 페이지"):
        assert must in asked, must


# ---- 찾은 본문이 선생님이 말한 교재의 것인지(2026-12-08 stage: 고등학교 동아 5과를 찾는데 중학교 2학년 교과서의 파일을, 영어Ⅱ 를 찾는데 공통영어1 의 파일을 가져왔다.
# 비서가 알아채고 남은 주소를 하나씩 열다가 2~4분이 걸렸고 한 번은 도구 횟수 상한에 걸려 말없이 끝났다)

def test_a_page_whose_title_names_another_book_is_not_opened(tk, web):  # noqa: F811
    theirs = "https://cafe.example.com/chunjae-english1-lesson3"
    w = web([{"title": "천재 영어Ⅰ 3과 본문 한줄해석", "url": theirs}, {"title": TITLE, "url": BLOG}], {theirs: ("천재 영어Ⅰ 3과 본문 한줄해석", LESSON), BLOG: (TITLE, LESSON)})
    out, _ = find(tk)
    assert out["found"] is True and out["found_on"] == {"url": BLOG} and w.opened == [BLOG]      # 다른 출판사의 글은 읽는 데 시간을 쓰지 않는다
    assert out["tried"] == [{"url": theirs, "why": "제목이 다른 교재다(천재)"}] and theirs not in out["remaining_candidates"]
    assert out["book_check"] == "same" and "book_check 가 same" in out["message"]


def test_a_passage_from_another_book_is_passed_over_after_reading_and_the_next_place_is_read(tk, web, monkeypatch):  # noqa: F811
    first = "https://cafe.example.com/english1-lesson3"      # 제목만으로는 어느 출판사인지 알 수 없는 곳. 읽어 보니 다른 교재다
    w = web([{"title": "고2 영어Ⅰ 3과 본문", "url": first}, {"title": "영어Ⅰ 3과 본문 해석", "url": OTHER}],
            {first: ("고2 영어Ⅰ 3과 본문", LESSON), OTHER: ("영어Ⅰ 3과 본문 해석", LESSON)})
    asked: list[list[str]] = []

    def judge(book, labels, small=False):
        asked.append(labels)
        if len(asked) == 2:      # 첫 판정은 제목들, 둘째가 처음 읽어 온 자료다
            return [{"verdict": "different", "seen_as": "천재 영어Ⅰ(이재영) 3과"}]
        return [{"verdict": "unsure", "seen_as": ""} for _ in labels]

    monkeypatch.setattr(tools, "_book_check", judge)
    out, _ = find(tk)
    assert out["found"] is True and out["found_on"] == {"url": OTHER} and w.opened == [first, OTHER]
    assert out["tried"] == [{"url": first, "why": "다른 교재다(천재 영어Ⅰ(이재영) 3과)"}]
    assert out["book_check"] == "unverified" and "seen_as" not in out      # 가리지 못한 것은 가리지 못했다고 돌려준다
    assert "어느 교재의 본문으로 보이는지" in out["message"]


def test_when_only_other_books_are_found_nothing_is_brought_and_the_result_says_which_book_it_was(tk, web):  # noqa: F811
    theirs = "https://cafe.example.com/chunjae-english1-lesson3"
    w = web([{"title": "천재 영어Ⅰ 3과 본문 한줄해석", "url": theirs}], {theirs: ("천재 영어Ⅰ 3과 본문 한줄해석", LESSON)})
    out, _ = find(tk)
    assert out["found"] is False and "attachment_id" not in out and w.opened == []
    assert out["tried"] == [{"url": theirs, "why": "제목이 다른 교재다(천재)"}]
    assert "어느 교재의 것이 있었는지" in out["message"] and "다시 열어 보지 않는다" in out["message"]


def test_a_file_named_for_another_book_is_not_downloaded_when_the_page_has_one_for_this_book(tk, web, monkeypatch):  # noqa: F811
    files = [{"text": "천재 3과 본문.hwpx", "url": "https://files.example.com/a/chunjae.hwpx?sig=1"}, {"text": "3과 본문 해석.hwpx", "url": "https://files.example.com/a/body.hwpx?sig=2"}]
    web([{"title": "영어Ⅰ 3과 자료 모음", "url": BLOG}], {BLOG: ("영어Ⅰ 3과 자료 모음", "출판사별 3과 자료입니다. 필요한 파일을 받아서 출력해 쓰세요.", files)})
    got: list[str] = []
    monkeypatch.setattr(materials, "_download", lambda url: (got.append(url), (samples.hwpx([P1]), "application/hwp+zip"))[1])
    out, _ = find(tk)
    assert out["found"] is True and got == [files[1]["url"]] and out["found_on"] == {"url": BLOG, "file": "3과 본문 해석.hwpx"}


def test_when_every_attached_file_is_for_another_book_the_page_is_passed_over(tk, web, monkeypatch):  # noqa: F811
    files = [{"text": "천재 3과 본문.hwpx", "url": "https://files.example.com/a/chunjae.hwpx?sig=1"}]
    web([{"title": "영어Ⅰ 3과 자료 모음", "url": BLOG}], {BLOG: ("영어Ⅰ 3과 자료 모음", "3과 자료입니다. 필요한 파일을 받아서 출력해 쓰세요.", files)})
    got: list[str] = []
    monkeypatch.setattr(materials, "_download", lambda url: (got.append(url), (samples.hwpx([P1]), "application/hwp+zip"))[1])
    out, _ = find(tk)
    assert out["found"] is False and got == [] and out["tried"] == [{"url": BLOG, "why": "붙은 파일이 다른 교재다(천재)"}]


def test_book_check_leaves_what_it_cannot_judge_as_unsure(monkeypatch):
    from app import llm

    unsure = {"verdict": "unsure", "seen_as": ""}
    book = "비상교육 고등학교 영어Ⅰ"
    assert tools._book_check(book, []) == [] and tools._book_check("", ["천재 3과"]) == [unsure]
    assert tools._book_check(book, ["", "천재 영어Ⅰ 3과", "3과 본문"]) == [unsure, {"verdict": "different", "seen_as": "천재"}, unsure]
    answers = [{"verdicts": [{"n": 7, "verdict": "different", "seen_as": "x"}, {"n": 1, "verdict": "maybe", "seen_as": "y"}]},      # 없는 번호와 없는 판정
               ["different"], {"verdicts": ["different"]}, {"verdicts": "different"}]                                               # 모양이 다른 답
    monkeypatch.setattr(llm.FakeLLM, "complete_json", lambda self, **kw: answers.pop(0) if answers else (_ for _ in ()).throw(RuntimeError("모델이 답하지 않았다")))
    for _ in range(5):      # 판정이 실패해도 찾은 본문을 버리지 않는다
        assert tools._book_check(book, ["천재 영어Ⅰ 3과"]) == [unsure]
    assert answers == []


def test_book_check_does_not_wait_for_a_model_that_stalls(monkeypatch):
    import threading

    from app import llm

    release = threading.Event()
    monkeypatch.setattr(tools, "BOOK_CHECK_TIMEOUT", 0.2)
    monkeypatch.setattr(llm.FakeLLM, "complete_json", lambda self, **kw: (release.wait(10), {"verdicts": [{"n": 1, "verdict": "different", "seen_as": "천재"}]})[1])
    try:
        assert tools._book_check("비상교육 고등학교 영어Ⅰ", ["천재 영어Ⅰ 3과"]) == [{"verdict": "unsure", "seen_as": ""}]
    finally:
        release.set()


def test_a_page_that_names_the_book_is_read_before_one_that_does_not(tk, web):  # noqa: F811
    plain = "https://cafe.example.com/english1-lesson3"      # 제목이 교재를 말하지 않는다. 먼저 읽으면 가리지 못한 채로 돌려주게 된다
    w = web([{"title": "고2 영어Ⅰ 3과 본문", "url": plain}, {"title": TITLE, "url": BLOG}], {plain: ("고2 영어Ⅰ 3과 본문", LESSON), BLOG: (TITLE, LESSON)})
    out, _ = find(tk)
    assert out["found_on"] == {"url": BLOG} and w.opened == [BLOG] and out["book_check"] == "same" and out["remaining_candidates"] == [plain]


def test_when_the_file_read_turns_out_to_be_another_book_the_next_file_on_the_same_page_is_read(tk, web, monkeypatch):  # noqa: F811
    files = [{"text": "3과 본문.hwpx", "url": "https://files.example.com/a/first.hwpx?sig=1"}, {"text": "3과 본문 해석.hwpx", "url": "https://files.example.com/a/second.hwpx?sig=2"}]
    web([{"title": "영어Ⅰ 3과 자료 모음", "url": BLOG}], {BLOG: ("영어Ⅰ 3과 자료 모음", "3과 자료입니다. 필요한 파일을 받아서 출력해 쓰세요.", files)})
    got: list[str] = []
    monkeypatch.setattr(materials, "_download", lambda url: (got.append(url), (samples.hwpx([P1 if "first" in url else P2]), "application/hwp+zip"))[1])
    asked: list[list[str]] = []

    def judge(book, labels, small=False):      # 제목들, 파일 이름들, 첫 파일(다른 교재), 둘째 파일
        asked.append(labels)
        return [{"verdict": "different" if len(asked) == 3 else "unsure", "seen_as": "중2 동아(윤정미)" if len(asked) == 3 else ""} for _ in labels]

    monkeypatch.setattr(tools, "_book_check", judge)
    out, _ = find(tk)
    assert got == [files[0]["url"], files[1]["url"]] and out["found_on"] == {"url": BLOG, "file": "3과 본문 해석.hwpx"}
    assert out["tried"] == [{"url": BLOG, "file": "3과 본문.hwpx", "why": "다른 교재다(중2 동아(윤정미))"}]


def test_passages_on_the_page_are_kept_when_every_attached_file_is_for_another_book(tk, web, monkeypatch):  # noqa: F811
    files = [{"text": "천재 3과 본문.hwpx", "url": "https://files.example.com/a/chunjae.hwpx?sig=1"}]
    web([{"title": TITLE, "url": BLOG}], {BLOG: (TITLE, LESSON, files)})
    monkeypatch.setattr(materials, "passage_counts", lambda att: {"english_passages": 2, "fits_tukddak": 1})      # 페이지의 글은 일부만 넣을 수 있다
    monkeypatch.setattr(materials, "_download", lambda url: pytest.fail("다른 교재의 파일을 받았다"))
    out, _ = find(tk)
    assert out["found"] is True and out["found_on"] == {"url": BLOG} and out["fits_tukddak"] == 1      # 페이지에서 읽힌 지문이 버려지지 않았다
    assert "files" not in out and "일부만" in out["message"]                                             # 다른 교재의 파일은 후보로도 내놓지 않는다


def test_a_file_named_for_another_book_is_not_offered_beside_the_page_that_was_picked(tk, web, monkeypatch):  # noqa: F811
    files = [{"text": "천재 3과 본문.hwpx", "url": "https://files.example.com/a/chunjae.hwpx?sig=1"}, {"text": "3과 본문 해석.hwpx", "url": "https://files.example.com/a/body.hwpx?sig=2"}]
    web([{"title": TITLE, "url": BLOG}], {BLOG: (TITLE, LESSON, files)})
    out, _ = find(tk)
    assert out["found_on"] == {"url": BLOG} and out["files"] == ["3과 본문 해석.hwpx"]
