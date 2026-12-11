"""기출 한 부로 학교 초기 세팅: 기출을 보낸다 → 확인 카드 한 장 → 폴더를 잡고 뚝딱이 분석한다 → 결과를 먼저 기억한다 → 다음에 만들 때 기본값이 된다.
모델은 가짜(규칙)이고 뚝딱은 흉내 서버다. 가짜 모델은 그림을 읽지 못해서, 사진의 머리말은 파일 이름에 적힌 대로 읽힌다(app/materials_fake.py)."""

import pytest

from app import db, examsetup, gateway, generation, materials, steward
from app.llm import LLMResult
from evals import material_samples as samples
from evals import tukddak_stub as stub
from evals.tukddak_stub import NEWBIE, TEACHER
from tests.conftest import wait_for
from tests.test_generation import EXT, call, tk  # noqa: F401  (가짜 뚝딱과 로그인한 선생님)
from tests.test_materials import say, thread_of, tool, upload

HANBIT = "한빛고등학교_2학년_2026학년도_1학기_기말고사_영어_기출.jpg"
ITEM = [{"number": "1", "instruction": "다음 글의 주제로 가장 적절한 것은?", "passage": "A " * 60, "choices": ["① a", "② b"]}]


def send(tk, text: str, *names: str, script=None, thread_id=None):  # noqa: F811
    files = [upload(tk.c, n, samples.photo(ITEM), "image/jpeg") for n in names]
    tk.fake.script = script if script is not None else [call("tukddak_exam_setup"), LLMResult("한빛고등학교 2학년 기말고사 시험지네요. 아래에서 확인해 주세요.")]
    events = say(tk.c, text, files, thread_id)
    tk.thread = thread_of(events)
    return events, files


def setup_card(tk, *names: str, **kw):  # noqa: F811
    events, _ = send(tk, "우리 학교 지난 기출이야. 세팅 좀 도와줘", *(names or (HANBIT,)), **kw)
    return next(e["approval"] for e in events if e["type"] == "approval")


def run_setup(tk, *names: str) -> dict:  # noqa: F811
    """기출을 보내고 확인 카드의 '맞아요, 시작'을 누른 뒤, 지켜보기가 멈출 때까지 기다린다. 그 작업을 돌려준다."""
    card = setup_card(tk, *names)
    assert tk.c.post(f"/api/approvals/{card['id']}/approve").json() == {"ok": True}
    return wait_for(lambda: (t := [x for x in tk.c.get("/api/tasks").json() if x["kind"] == "exam_setup"]) and (
        t[0]["status"] not in ("queued", "running") or t[0]["input"].get("phase") == "consent") and t[0], timeout=30)


def events_of(tk, kind: str) -> list[dict]:  # noqa: F811
    return [m for m in tk.c.get(f"/api/threads/{tk.thread}/messages").json() if m["role"] == "event" and (m.get("meta") or {}).get("kind") == kind]


def the_setup(tk) -> dict:  # noqa: F811
    [s] = tk.c.get("/api/exam-setups").json()
    return s


# ---------------------------------------------------------------- 분석에서 세팅을 정하는 규칙

def told(tk) -> dict:  # noqa: F811
    """방금 부른 도구가 모델에게 돌려준 결과(화면에 보이는 한 줄과는 따로다)."""
    import json

    return json.loads(tk.fake.seen_inputs[-1][-1]["output"])


def test_types_that_came_up_twice_are_on_and_once_are_shown_off():
    counts, unsupported = examsetup.type_counts(stub.exam_profile(stub.EXAM_TYPES))
    on, weak = examsetup.pick_types(counts)
    by_id = {c["type_id"]: c["count"] for c in counts}
    assert not weak and on == [13, 10, 15, 16, 11, 6, 22]                      # 두 번 넘게 나온 일곱 가지: 빈칸(문장) 4, 어법 3, 순서 3, 삽입 2, 어휘 2, 주제 2, 어순 배열 2
    assert {i for i, n in by_id.items() if n == 1} == {9, 17, 4, 21, 24, 25}  # 한 번 나온 것은 꺼 둔 채 남는다
    assert unsupported == [{"label": "영영풀이", "count": 1}]                   # 뚝딱이 만들지 않는 유형은 따로 적는다


def test_thin_evidence_does_not_narrow_the_types():
    counts, _ = examsetup.type_counts(stub.exam_profile(stub.EXAM_TYPES_SMALL))
    on, weak = examsetup.pick_types(counts)
    assert weak and len(on) == len(counts) == 10      # 유형이 모두 한두 문항이면 모두 켠다
    assert examsetup.pick_types([]) == ([], True)


def test_difficulty_follows_the_crosswalk_and_keeps_both_when_close():
    assert examsetup.pick_difficulties({"중": 19, "하": 6, "상": 0}) == ["상"]      # 가늠한 '중'은 변형문제의 '상'으로 옮긴다
    assert examsetup.pick_difficulties({"중": 7, "하": 5}) == ["상", "하"]          # 비슷하게 갈리면 둘 다 켠다
    assert examsetup.pick_difficulties({"하": 10, "중": 3}) == ["하"]
    assert examsetup.pick_difficulties({"상": 0, "중": 0, "하": 0}) == []           # 가늠이 없으면 정하지 않는다
    assert examsetup.difficulty_counts(stub.exam_profile(stub.EXAM_TYPES_SMALL)) == {"상": 0, "중": 7, "하": 5}


def test_the_crosswalk_is_changed_in_one_place(monkeypatch):
    monkeypatch.setattr(examsetup, "DIFFICULTY_CROSSWALK", {"하": "하", "중": "중", "상": "상"})
    assert examsetup.pick_difficulties({"중": 19, "하": 6}) == ["중"]


def test_partial_reading_is_recognised():
    assert examsetup.partial_of({"questions": [{}] * 25, "partial": None}) is None
    p = examsetup.partial_of({"questions": [{}] * 21, "partial": {"missing_question_count": 4, "expected_question_count": 25, "extracted_question_count": 21,
                                                                 "missing_question_numbers": [15, 16, 17, 18], "consent_allowed": True}})
    assert (p["missing"], p["expected"], p["read"], p["allowed"]) == (4, 25, 21, True)
    assert examsetup.partial_text(p) == "머리말에는 25문항이라고 적혀 있는데 21문항만 읽혔어요. 15~18번이 빠졌어요. 그 쪽이 흐리거나 빠진 것 같아요."


def test_header_is_read_as_written_and_never_guessed():
    h = materials.tidy_header({"part": 1, "school": "한빛 고등학교", "grade": "2학년", "year": "2026학년도", "semester": "1", "exam": "2차 지필평가", "subject": "영어",
                               "question_count": "25"})
    assert (h["school"], h["grade"], h["year"], h["semester"], h["exam"], h["question_count"]) == ("한빛고등학교", 2, 2026, 1, "기말", 25)
    blank = materials.tidy_header({"school": "", "grade": "", "exam": "기말고사"})
    assert blank["school"] == "" and blank["grade"] is None and blank["exam"] == "기말"      # 안 적힌 칸은 비어 있다


def test_a_blank_school_slot_is_not_a_school_name():
    """이름을 적는 칸이 비어 있는 시험지("(   )고등학교")는 학교를 읽지 못한 것이다. 빈칸을 이름으로 삼아 학교 목록을 뒤지지 않는다."""
    from app.materials import tidy_header

    for blank in ("( )고등학교", "()고등학교", "○○고등학교", "____고", "고등학교", "OO여자고등학교".replace("OO", "○○")):
        assert tidy_header({"school": blank, "grade": "2"})["school"] == "", blank
    for name in ("한빛고등학교", "한빛고", "서울여자고등학교", "중앙중학교", "대일외국어고등학교"):
        assert tidy_header({"school": name})["school"] == name, name


def test_photos_of_two_grades_are_split_by_their_headers():
    def att(i, grade=None):
        heads = [materials.tidy_header({"part": 1, "school": "한빛고등학교", "grade": str(grade), "exam": "기말고사"})] if grade else []
        return {"id": i, "kind": "image", "reading": {"exam_headers": heads, "questions": 5}}

    r = examsetup.read([att(1, 1), att(2), att(3, 2), att(4), att(5)])
    assert r["status"] == "mixed" and r["splittable"]
    assert [(g["grade"], g["att_ids"], g["label"]) for g in r["groups"]] == [(1, [1, 2], "사진 1~2번째"), (2, [3, 4, 5], "사진 3~5번째")]
    picked = examsetup.read([att(1, 1), att(2), att(3, 2), att(4), att(5)], grade=2)
    assert picked["status"] == "ok" and picked["att_ids"] == [3, 4, 5] and picked["others"][0]["grade"] == 1
    one_file = {"id": 9, "kind": "pdf", "reading": {"questions": 40, "exam_headers": [materials.tidy_header({"part": 1, "school": "한빛고등학교", "grade": "1", "exam": "기말"}),
                                                                                     materials.tidy_header({"part": 4, "school": "한빛고등학교", "grade": "2", "exam": "기말"})]}}
    assert examsetup.read([one_file])["splittable"] is False      # 한 파일 안에 섞인 것은 쪽을 나눠 올릴 수 없다


# ---------------------------------------------------------------- 기출을 올린 직후: 확인 카드 한 장

def test_sending_an_exam_shows_one_confirm_card_and_does_nothing_yet(tk):  # noqa: F811
    card = setup_card(tk)
    rows = dict(card["rows"])
    assert card["title"] == "이렇게 읽었어요. 맞으면 시작할게요" and card["labels"] == ["고치기", "맞아요, 시작"]
    assert rows["학교"] == "한빛고등학교" and rows["학년"] == "2학년" and rows["시험"] == "2026학년도 1학기 기말고사" and rows["과목"] == "영어"
    assert rows["폴더"] == "새로 만들어요\n한빛고등학교 2학년"
    assert card["note"] == "분석은 보통 3~6분쯤 걸리고 크레딧은 들지 않아요."
    # 버튼을 누르기 전에는 폴더도 올리기도 없다
    assert tk.world.uploads == {} and not tk.world.school_exam_extractions and tk.c.get("/api/tasks").json() == []
    assert [p["school"] for p in tk.world.projects if p["user_id"] == TEACHER] == ["뚝딱고등학교"]


def test_the_card_says_when_the_folder_already_exists(tk):  # noqa: F811
    card = setup_card(tk, "뚝딱고등학교_2학년_2026학년도_1학기_기말고사_기출.jpg")
    assert dict(card["rows"])["폴더"] == "이미 있어요\n그 폴더를 그대로 써요"


def test_fixing_on_the_card_reissues_it_with_the_new_value(tk):  # noqa: F811
    card = setup_card(tk)
    r = tk.c.post(f"/api/approvals/{card['id']}/fix", json={"grade": 1, "exam": "중간"})
    assert r.status_code == 200, r.text
    new = r.json()["approval"]
    rows = dict(new["rows"])
    assert rows["학년"] == "1학년" and rows["시험"] == "2026학년도 1학기 중간고사" and rows["폴더"] == "새로 만들어요\n한빛고등학교 1학년"
    cards = {a["id"]: a["status"] for a in tk.c.get("/api/approvals").json()}
    assert cards[card["id"]] == "rejected" and cards[new["id"]] == "pending"
    assert events_of(tk, "approval_next")[0]["meta"]["approval_id"] == new["id"]
    # 뚝딱의 학교 목록에 없는 이름으로는 고쳐지지 않고, 앞의 카드가 그대로 남는다
    bad = tk.c.post(f"/api/approvals/{new['id']}/fix", json={"school": "없는고등학교"})
    assert bad.status_code == 400 and "찾지 못했어요" in bad.json()["detail"]
    assert {a["id"]: a["status"] for a in tk.c.get("/api/approvals").json()}[new["id"]] == "pending"


def test_closing_the_card_asks_what_was_wrong(tk):  # noqa: F811
    card = setup_card(tk)
    assert tk.c.post(f"/api/approvals/{card['id']}/reject").json() == {"ok": True}
    assert "틀린 곳" in events_of(tk, "approval_changed")[0]["content"] and tk.world.uploads == {}


# ---------------------------------------------------------------- 확인한 뒤: 폴더, 올리기, 분석, 그리고 먼저 기억하기

def test_confirming_registers_the_folder_uploads_and_remembers_without_another_click(tk):  # noqa: F811
    task = run_setup(tk)
    assert task["status"] == "done" and task["title"] == "한빛고등학교 2학년 · 1학기 기말고사"
    # 폴더가 생겼고, 기출은 뚝딱 웹과 같은 자리에 올라갔다
    assert [(p["school"], p["grade"], p["title"]) for p in tk.world.projects if p["user_id"] == TEACHER and p["school"] == "한빛고등학교"] == [("한빛고등학교", "2", "한빛고등학교 2학년 대비")]
    [path] = tk.world.uploads
    assert path.startswith("school-exams/101/2/") and path.endswith(".jpg")
    # 추출 접수는 뚝딱 웹과 같은 모양이고, 주인을 적었다
    [req] = [b for m, p, b in tk.world.requests if p == "/api/v1/school-exam/extract/background"]
    assert set(req) == {"extraction_id", "school_id", "grade", "storage_path", "request"} and (req["school_id"], req["grade"], req["storage_path"]) == (101, "2", path)
    assert req["request"]["input_type"] == "image" and isinstance(req["request"]["content"], str) and set(req["request"]) == {"input_type", "content"}
    assert tk.world.school_exam_extraction_owners == [{"extraction_id": req["extraction_id"], "user_id": TEACHER}]
    [start] = [b for m, p, b in tk.world.requests if p == "/api/v1/school-exam/profile/start"]
    assert start == {"extraction_ids": [req["extraction_id"]], "exam_kind": "기말", "grade": "고2"}
    # 선생님이 아무것도 누르지 않았는데 기억이 남아 있다
    s = the_setup(tk)
    assert s["folder"] == "한빛고등학교 2학년" and s["basis"] == "기출 1부 · 25문항 기준" and not s["weak"] and not s["edited"]
    assert s["difficulties"] == ["상"] and s["difficulty_counts"] == {"상": 0, "중": 19, "하": 6}
    assert [t["type_id"] for t in s["types"] if t["on"]] == [13, 10, 15, 16, 11, 6, 22] and len([t for t in s["types"] if not t["on"]]) == 6
    assert s["why_types"] == ["이 기출에 나온 유형 13가지 가운데 두 번 넘게 나온 7가지예요", "한 번 나온 6가지는 꺼 뒀어요. 누르면 켜져요",
                              "영영풀이 1문항은 뚝딱이 아직 만들지 않는 유형이라 뺐어요"]
    assert s["why_difficulty"][:2] == ["뚝딱이 문항마다 가늠한 난이도: 중 19문항 · 하 6문항 · 상 0문항", "이 가늠의 ‘중’은 뚝딱이 만드는 문제의 ‘상’에 가장 가까워요"]
    # 대화에는 기억했다는 알림과 세팅 카드, 이어서 할 일이 남는다. 이어서 할 일은 기억한 뒤에 나온다
    [done] = events_of(tk, "exam_setup_done")
    assert done["meta"]["setup_id"] == s["id"] and done["meta"]["headline"].startswith("분석이 끝나서 결과를 기억해 뒀어요.")
    assert [o["key"] for o in done["meta"]["card"]["options"]][:2] == ["variant", "mock"]      # 변형문제 다음에 동형모의고사를 권한다
    assert "이미 기억해 뒀다" in done["content"] and "tukddak_generate 를 types 와 difficulty 없이" in done["content"]
    assert events_of(tk, "approval_done")[0]["meta"]["done_text"] == "한빛고등학교 2학년 폴더를 등록하고 기출 분석을 시작했어요"
    with db.acting_as(TEACHER):
        assert db.q("select tool, outcome from audit_log where tool='tukddak_exam_setup' order by id") == [
            {"tool": "tukddak_exam_setup", "outcome": "approval_required"}, {"tool": "tukddak_exam_setup", "outcome": "approved_done"}]


def test_nothing_is_written_to_tukddak_web_type_settings(tk):  # noqa: F811
    before = [dict(p) for p in tk.world.user_preferences]
    run_setup(tk)
    assert tk.world.user_preferences == before      # 뚝딱 웹의 '문제 유형', '자주 쓰는 조합' 설정은 건드리지 않는다


def test_an_existing_folder_is_used_as_it_is(tk):  # noqa: F811
    task = run_setup(tk, "뚝딱고등학교_2학년_2026학년도_1학기_기말고사_기출.jpg")
    assert task["status"] == "done" and len([p for p in tk.world.projects if p["user_id"] == TEACHER]) == 1
    assert events_of(tk, "approval_done")[0]["meta"]["done_text"] == "뚝딱고등학교 2학년 폴더는 이미 있어서 그대로 쓰고, 기출 분석을 시작했어요"
    assert the_setup(tk)["folder"] == "뚝딱고등학교 2학년"


# ---------------------------------------------------------------- 다음에 문제를 부탁했을 때: 기억이 기본값이 된다

def plan(**a) -> dict:
    with db.acting_as(TEACHER):
        return generation.plan({"kind": "variant", "refs": EXT, **a})


def test_later_the_make_card_is_filled_from_the_remembered_setup(tk):  # noqa: F811
    run_setup(tk)
    tk.fake.script = [call("tukddak_generate", kind="variant", refs=EXT, folder="한빛고등학교 2학년"), LLMResult("지난번 기출로 정해 둔 세팅대로 잡았어요.")]
    events = say(tk.c, "한빛고 2학년 3과 본문으로 변형문제 만들어 줘")
    card = next(e["approval"] for e in events if e["type"] == "approval")
    rows = dict(card["rows"])
    assert rows["난이도"] == "상\n기출로 정한 세팅" and rows["유형"].endswith("\n기출로 정한 세팅") and rows["넣을 곳"] == "한빛고등학교 2학년"
    assert "빈칸 › 문장 4" in rows["유형"] and "어순 배열 › 변형 금지" in rows["유형"] and rows["자료"] == "변형문제 28문항"      # 지문 4개 × 유형 7가지
    out = tool(events, "tukddak_generate")
    assert out["type"] == "approval"
    p = plan(folder="한빛고등학교 2학년")
    assert [t["type_id"] for t in p["types"]] == [13, 10, 15, 16, 11, 6, 22] and p["difficulty"] == "상"
    assert "지난번 기출로 정해 둔 세팅대로 잡았다고 말한다" in generation.brief_of(p)


def test_the_card_and_the_brief_name_what_the_setup_is_based_on(tk):  # noqa: F811
    """이슈 #66 의 7번: 기출로 정해 둔 값을 기본값으로 쓸 때마다, 무엇을 보고 정한 값인지 한 줄로 밝힌다."""
    run_setup(tk)
    with db.acting_as(TEACHER):
        folder = next(f for f in generation.folders() if f["label"] == "한빛고등학교 2학년")
        profile = examsetup.defaults(folder["key"])
        day = examsetup.for_folder(folder["key"])["analyzed_at"].astimezone(db.KST)      # 분석이 끝난 날
    assert profile["basis"] == "기출 1부 · 25문항 기준" and profile["weak"] is False and profile["edited"] is False and profile["updated_at"]
    assert profile["analyzed_at"] and profile["line"] == f"기출 1부 · 25문항 기준 · {day.month}월 {day.day}일에 분석"
    p = plan(folder="한빛고등학교 2학년")
    assert dict(generation.rows_of(p))["근거"] == profile["line"] and p["setup_basis"]["setup_id"] == profile["setup_id"]
    brief = generation.brief_of(p)
    assert "그 세팅의 근거는 '기출 1부 · 25문항 기준'이다" in brief and "근거가 적다" not in brief
    # 이번에 유형과 난이도를 모두 말했으면 기출 세팅을 쓰지 않았다. 근거 줄도 없다
    said = plan(folder="한빛고등학교 2학년", types=[{"type_id": 12, "count": 4}], difficulty="중")
    assert "setup_basis" not in said and "근거" not in dict(generation.rows_of(said)) and "근거" not in generation.brief_of(said)
    # 유형만 말했으면 난이도는 기출 세팅에서 온다. 근거 줄이 있다
    half = plan(folder="한빛고등학교 2학년", types=[{"type_id": 12, "count": 4}])
    assert half["difficulty_guessed"] == "기출로 정한 세팅" and dict(generation.rows_of(half))["근거"] == profile["line"]
    # 기출 세팅이 없는 폴더에는 근거 줄이 없다
    other = plan(folder="뚝딱고등학교 2학년")
    assert "setup_basis" not in other and "근거" not in dict(generation.rows_of(other))
    # 선생님이 고친 값이 들어 있으면 그렇다고 적는다
    with db.acting_as(TEACHER):
        examsetup.update(profile["setup_id"], difficulties=["중"])
    edited = plan(folder="한빛고등학교 2학년")
    assert dict(generation.rows_of(edited))["근거"] == f"기출 1부 · 25문항 기준 · {day.month}월 {day.day}일에 분석 · 선생님이 고친 값이 있어요"
    assert "선생님이 고쳐 둔 값이 들어 있다" in generation.brief_of(edited)


def test_the_analysis_date_does_not_move_when_the_teacher_edits_and_reverts(tk):  # noqa: F811
    """리뷰(#84, 첫 번째): 선생님이 값을 고쳤다가 되돌리면 고친 날이 '분석한 날'로 적혔다. 분석한 날은 분석이 끝났을 때만 바뀐다."""
    run_setup(tk)
    with db.acting_as(TEACHER):
        folder = next(f for f in generation.folders() if f["label"] == "한빛고등학교 2학년")
        setup_id = examsetup.defaults(folder["key"])["setup_id"]
        db.q("update exam_setups set analyzed_at = timestamptz '2026-12-10 12:00+09', updated_at = timestamptz '2026-12-10 12:00+09' where id=:i", i=setup_id)
        original = examsetup.get(setup_id)["difficulties"]
        examsetup.update(setup_id, difficulties=["중"])
        assert examsetup.defaults(folder["key"])["line"] == "기출 1부 · 25문항 기준 · 12월 10일에 분석 · 선생님이 고친 값이 있어요"
        examsetup.update(setup_id, difficulties=original)      # 되돌렸다: 고친 값이 없다
        after = examsetup.defaults(folder["key"])
        assert after["line"] == "기출 1부 · 25문항 기준 · 12월 10일에 분석" and after["edited"] is False
        assert after["updated_at"] > after["analyzed_at"]      # 마지막으로 바뀐 때는 따로 남는다
        # 분석한 날을 적어 두기 전에 만든 세팅에는 날짜를 적지 않는다(언제 분석했는지 모른다)
        db.q("update exam_setups set analyzed_at = null where id=:i", i=setup_id)
        assert examsetup.defaults(folder["key"])["line"] == "기출 1부 · 25문항 기준"


def test_a_card_cut_down_for_credits_still_shows_the_basis(tk):  # noqa: F811
    """리뷰(#84, 첫 번째): 크레딧이 모자라 줄인 카드의 답은 정해 둔 한 문장이다. 근거는 카드의 줄에 남는다."""
    from tests.test_credit_short import make, set_balance

    run_setup(tk)
    set_balance(tk, 100)
    got = make(tk, kind="variant", refs=EXT, folder="한빛고등학교 2학년")
    rows = dict(got["card"]["rows"])
    assert "줄인 곳" in rows and rows["근거"].startswith("기출 1부 · 25문항 기준") and rows["난이도"] == "상\n기출로 정한 세팅"


def test_a_cut_down_card_keeps_the_basis_when_only_the_types_came_from_the_setup(tk):  # noqa: F811
    """리뷰(#84, 두 번째): 난이도는 선생님이 말하고 유형만 기출 세팅에서 온 부탁을 크레딧에 맞춰 줄이면, 줄인 계획은 유형을 적어서 다시 세운다.
    그래서 '기출로 정한 세팅' 표시가 사라지고 근거 줄도 함께 빠졌다. 줄인 유형도 기출 세팅에서 온 것이다."""
    from tests.test_credit_short import make, set_balance

    run_setup(tk)
    whole = plan(folder="한빛고등학교 2학년", difficulty="중")
    assert whole["types_guessed"] == "기출로 정한 세팅" and "difficulty_guessed" not in whole and dict(generation.rows_of(whole))["근거"]
    set_balance(tk, 100)
    got = make(tk, kind="variant", refs=EXT, folder="한빛고등학교 2학년", difficulty="중")
    rows = dict(got["card"]["rows"])
    assert "줄인 곳" in rows and rows["난이도"] == "중" and rows["근거"].startswith("기출 1부 · 25문항 기준")
    # 기출 세팅과 관계없는 부탁을 줄인 카드에는 근거 줄이 없다
    plain = make(tk, kind="variant", refs=EXT, folder="한빛고등학교 2학년", types=[{"type_id": 12, "count": 20}], difficulty="중")
    assert "줄인 곳" in dict(plain["card"]["rows"]) and "근거" not in dict(plain["card"]["rows"])


def test_the_suggestion_card_keeps_the_basis_when_it_plans_again(tk):  # noqa: F811
    """리뷰(#84, 세 번째): 제안 카드의 '만들기'는 카드에 보여 준 유형과 난이도를 적어서 계획을 다시 세운다. 그때 근거 줄이 빠졌다.
    그대로 시작할 때도, 잔액이 줄어 줄인 확인 카드를 띄울 때도 근거는 남는다."""
    from tests.test_credit_short import set_balance

    def press(shown: dict) -> dict:
        out = generation.accept_card({"id": 1, "title": "변형문제", "body": "3과 변형문제를 만들어 둘까요?", "action": {"args": shown}})
        return dict(generation.rows_of(db.one("select args from approvals where id=:i", i=out["approval_id"])["args"]))

    run_setup(tk)
    with db.acting_as(TEACHER):
        shown = generation.plan({"kind": "variant", "refs": EXT, "folder": "한빛고등학교 2학년"})
        line = dict(generation.rows_of(shown))["근거"]
        assert press(shown)["근거"] == line                                   # 그대로 시작한다
        set_balance(tk, 100)
        cut = press(shown)
        assert "줄인 곳" in cut and cut["근거"] == line                       # 잔액이 줄어 줄인 카드
        # 제안을 준비한 뒤에 선생님이 세팅을 고쳤다: 카드에 보여 준 값은 이제 그 세팅의 값이 아니다. 지금 세팅의 근거를 대지 않는다
        examsetup.update(shown["setup_basis"]["setup_id"], difficulties=["중"])
        assert "근거" not in press(shown)
        # 리뷰(#84, 네 번째): 난이도 둘을 섞은 카드도 같다. 카드의 난이도 둘을 그대로 다시 넘기는 길이 "기출로 정한 세팅"으로 적혀서 지금 세팅의 근거가 붙었다
        set_balance(tk, 5000)
        examsetup.update(shown["setup_basis"]["setup_id"], difficulties=["상", "하"])
        mixed = generation.plan({"kind": "variant", "refs": EXT, "folder": "한빛고등학교 2학년"})
        assert mixed["difficulties"] == ["상", "하"] and press(mixed)["근거"] == dict(generation.rows_of(mixed))["근거"]
        examsetup.update(shown["setup_basis"]["setup_id"], type_ids=[12])
        assert "근거" not in press(mixed)


def test_what_is_left_after_a_cut_down_card_names_the_basis_only_while_the_setup_is_the_same(tk):  # noqa: F811
    """리뷰(#84, 세 번째): 줄여서 만든 뒤 남은 부탁은 충전한 뒤에 다시 계획한다(만들기 도구의 준비 걸음을 거친다).
    기출 세팅이 그대로면 근거를 밝히고, 그 사이 세팅이 바뀌었으면 옛 값에 새 세팅의 근거를 붙이지 않는다."""
    from tests.test_credit_short import make, set_balance

    run_setup(tk)
    set_balance(tk, 100)
    got = make(tk, kind="variant", refs=EXT, folder="한빛고등학교 2학년", difficulty="중")
    rest = db.one("select args from approvals where id=:i", i=got["card"]["id"])["args"]["_fit"]["rest"]
    set_balance(tk, 5000)
    spec = gateway.REGISTRY["tukddak_generate"]
    with db.acting_as(TEACHER):
        again = spec.prepare(gateway.Ctx(thread_id=tk.thread, call_id="rest-1"), rest)
        assert dict(generation.rows_of(again))["근거"] == dict(got["card"]["rows"])["근거"]
        examsetup.update(again["setup_basis"]["setup_id"], type_ids=[12])      # 세팅이 바뀌었다
        later = spec.prepare(gateway.Ctx(thread_id=tk.thread, call_id="rest-2"), rest)
        assert "setup_basis" not in later and "근거" not in dict(generation.rows_of(later))
        # 모델이 이 값을 지어 넣어도 지금 세팅의 표와 다르면 근거는 붙지 않는다
        forged = spec.prepare(gateway.Ctx(thread_id=tk.thread, call_id="rest-3"), {**rest, "_from_setup": "1@아무 값"})
        assert "setup_basis" not in forged


def test_a_weak_setup_says_so_where_it_is_used(tk):  # noqa: F811
    """근거가 약한 세팅(유형이 모두 한두 문항뿐)을 기본값으로 쓰면 카드와 모델에게 주는 글에 그렇다고 적는다."""
    tk.world.exam_types = stub.EXAM_TYPES_SMALL
    run_setup(tk)
    p = plan(folder="한빛고등학교 2학년")
    assert p["setup_basis"]["weak"] is True and p["setup_basis"]["basis"] == "기출 1부 · 12문항 기준"
    assert dict(generation.rows_of(p))["근거"].endswith("근거가 적어요(나온 유형이 모두 한두 문항씩)")
    brief = generation.brief_of(p)
    assert "근거가 적다는 것을 한마디로 알리고" in brief and "기출을 한 부 더 올려 주시면" in brief


def test_defaults_are_read_in_order_said_then_exam_setup_then_usual(tk, monkeypatch):  # noqa: F811
    monkeypatch.setattr(steward, "defaults", lambda key: {"type_ids": [12, 16], "difficulty": "하"})
    usual = plan()                                                    # 기출 세팅이 없는 폴더: 쓰시던 조합
    assert [t["type_id"] for t in usual["types"]] == [12, 16] and usual["difficulty"] == "하" and usual["types_guessed"] == "이 학교에서 자주 쓰신 조합"
    run_setup(tk)
    mine = plan(folder="한빛고등학교 2학년")                           # 기출 세팅이 쓰시던 조합보다 앞선다
    assert [t["type_id"] for t in mine["types"]] == [13, 10, 15, 16, 11, 6, 22] and mine["difficulty"] == "상"
    assert mine["types_guessed"] == mine["difficulty_guessed"] == "기출로 정한 세팅"
    said = plan(folder="한빛고등학교 2학년", types=[{"type_id": 12, "count": 4}], difficulty="중")      # 이번에 말한 것이 가장 앞선다
    assert [t["type_id"] for t in said["types"]] == [12] and said["difficulty"] == "중" and "types_guessed" not in said and "difficulty_guessed" not in said
    other = plan(folder="뚝딱고등학교 2학년")                           # 다른 학교·학년의 세팅은 쓰지 않는다
    assert [t["type_id"] for t in other["types"]] == [12, 16]


def test_two_difficulties_are_shared_out_across_the_items(tk):  # noqa: F811
    tk.world.exam_types = stub.EXAM_TYPES_SMALL
    run_setup(tk)
    p = plan(folder="한빛고등학교 2학년")
    assert p["difficulties"] == ["상", "하"] and dict(generation.rows_of(p))["난이도"] == "상 · 하\n기출로 정한 세팅"
    with db.acting_as(TEACHER):
        items = generation._variant_items(p, generation.resolve(p["refs"]))
    assert [i["difficulty"] for i in items[:4]] == ["상", "하", "상", "하"]


def test_the_teacher_can_change_or_forget_what_was_remembered(tk):  # noqa: F811
    run_setup(tk)
    s = the_setup(tk)
    on = [t["type_id"] for t in s["types"] if t["on"]]
    changed = tk.c.patch(f"/api/exam-setups/{s['id']}", json={"type_ids": [i for i in on if i != 11] + [17], "difficulties": ["중"]}).json()
    assert changed["edited"] and changed["difficulties"] == ["중"] and 17 in [t["type_id"] for t in changed["types"] if t["on"]]
    p = plan(folder="한빛고등학교 2학년")
    assert 11 not in [t["type_id"] for t in p["types"]] and 17 in [t["type_id"] for t in p["types"]] and p["difficulty"] == "중"
    assert tk.c.patch(f"/api/exam-setups/{s['id']}", json={"type_ids": []}).status_code == 400      # 유형을 모두 끌 수는 없다
    # 말로도 바꾼다
    with db.acting_as(TEACHER):
        out, _ = gateway.call(gateway.Ctx(thread_id=tk.thread, tainted=True, call_id="edit"), "tukddak_exam_setup_edit", {"remove_type_ids": [17], "difficulties": ["상", "하"]})
    assert out["status"] == "ok" and out["difficulties"] == ["상", "하"] and "요약문 완성 › 빈칸 (A)(B)" not in out["types"]
    # 기억에서 지우면 평소 조합으로 돌아간다. 올린 기출과 폴더는 그대로다
    assert tk.c.delete(f"/api/exam-setups/{s['id']}").json() == {"ok": True}
    assert tk.c.get("/api/exam-setups").json() == [] and tk.c.get(f"/api/exam-setups/{s['id']}").status_code == 404
    assert "types_guessed" in plan(folder="한빛고등학교 2학년") and plan(folder="한빛고등학교 2학년")["types_guessed"] != "기출로 정한 세팅"
    assert len(tk.world.uploads) == 1 and any(p["school"] == "한빛고등학교" for p in tk.world.projects)


# ---------------------------------------------------------------- 잘 안 되는 경우 네 가지

def test_when_the_school_is_not_in_the_header_it_asks_instead_of_guessing(tk):  # noqa: F811
    name = "2학년_2026학년도_1학기_기말고사_영어_기출.jpg"
    events, files = send(tk, "세팅 좀 도와줘", name, script=[call("tukddak_exam_setup"), LLMResult("2학년 1학기 기말고사 영어 시험지네요. 어느 학교 시험지예요?")])
    out = tool(events, "tukddak_exam_setup")
    # 화면에는 못 했다는 빨간 줄이 아니라 읽은 것을 알리는 한 줄이 뜨고, 모델에게는 짐작하지 말고 여쭤보라는 안내가 간다
    assert out["type"] == "tool" and out["status"] == "asked" and out["summary"] == "시험지를 읽었어요. 학교 이름은 적혀 있지 않아요"
    given = told(tk)
    assert given["status"] == "error" and given["need"] == "school" and "학교 이름을 머리말에서 읽지 못했다" in given["message"] and "짐작하지 않는다" in given["message"]
    assert "ui_summary" not in given and "ui_asks" not in given
    assert not [e for e in events if e["type"] == "approval"] and tk.world.uploads == {}
    # 선생님이 답하면 뚝딱의 학교 목록에서 찾아 카드를 띄운다
    tk.fake.script = [call("tukddak_exam_setup", school="한빛고"), LLMResult("한빛고등학교로 찾았어요.")]
    card = next(e["approval"] for e in say(tk.c, "한빛고", thread_id=tk.thread) if e["type"] == "approval")
    assert dict(card["rows"])["학교"] == "한빛고등학교\n말씀해 주신 이름으로 찾았어요" and dict(card["rows"])["학년"] == "2학년"


def test_a_school_that_is_not_in_the_list_is_not_matched_to_a_similar_one(tk):  # noqa: F811
    with db.acting_as(TEACHER):
        [att] = [upload(tk.c, "한빛과학고등학교_2학년_1학기_기말고사_기출.jpg", samples.photo(ITEM), "image/jpeg")]
        wait_for(lambda: tk.c.get(f"/api/attachments/{att['id']}").json()["status"] == "ready")
        out, ui = gateway.call(gateway.Ctx(thread_id=None, call_id="x"), "tukddak_exam_setup", {"attachment_ids": [att["id"]]})
    assert out["status"] == "error" and out["school_lookup"] == "not_found" and ui["type"] == "tool"


def test_photos_of_two_grades_get_a_choice_card_and_then_one_grade_at_a_time(tk):  # noqa: F811
    first, second = "한빛고등학교_1학년_2026학년도_1학기_기말고사_기출.jpg", HANBIT
    events, files = send(tk, "우리 학교 지난 기말 기출들이야", first, second, script=[call("tukddak_exam_setup"), LLMResult("시험지 두 부가 섞여 있어요. 어느 학년부터 할까요?")])
    out = tool(events, "tukddak_exam_setup")
    assert out["type"] == "tool" and out["status"] == "ok" and not [e for e in events if e["type"] == "approval"]
    assert out["card"]["kind"] == "choices" and [(o["label"], o["sub"]) for o in out["card"]["options"]] == [("1학년부터", "사진 1장 · 3문항쯤"), ("2학년부터", "사진 1장 · 3문항쯤")]
    tk.fake.script = [call("tukddak_exam_setup", grade=2), LLMResult("2학년부터 할게요.")]
    card = next(e["approval"] for e in say(tk.c, "2학년부터 해 줘", thread_id=tk.thread) if e["type"] == "approval")
    assert dict(card["rows"])["학년"] == "2학년" and dict(card["rows"])["자료"] == "사진 2번째"
    assert tk.c.post(f"/api/approvals/{card['id']}/approve").json() == {"ok": True}
    wait_for(lambda: events_of(tk, "exam_setup_done"), timeout=30)
    assert len(tk.world.uploads) == 1      # 고른 학년의 사진만 올라갔다
    assert events_of(tk, "exam_setup_done")[0]["meta"]["card"]["options"][-1]["label"] == "1학년 시험지도 세팅하기"


def test_when_only_part_was_read_the_teacher_decides(tk):  # noqa: F811
    tk.world.exam_missing = [15, 16, 17, 18]
    task = run_setup(tk)
    assert task["status"] == "running" and task["input"]["phase"] == "consent" and tk.c.get("/api/exam-setups").json() == []      # 멈춰서 기다린다. 기억한 것은 없다
    [asked] = events_of(tk, "exam_setup_partial")
    assert asked["meta"]["headline"] == "머리말에는 25문항이라고 적혀 있는데 21문항만 읽혔어요. 15~18번이 빠졌어요. 그 쪽이 흐리거나 빠진 것 같아요."
    assert [o["label"] for o in asked["meta"]["card"]["options"]] == ["빠진 쪽을 다시 보낼게요", "읽힌 21문항으로 진행"]
    assert not [b for m, p, b in tk.world.requests if p == "/api/v1/school-exam/profile/start"]
    # 읽힌 문항으로 가자고 하면 동의를 적고 분석을 이어 간다
    tk.fake.script = [call("tukddak_exam_setup_partial", decision="proceed"), LLMResult("읽힌 21문항으로 이어 갈게요.")]
    say(tk.c, "읽힌 21문항으로 해 줘", thread_id=tk.thread)
    wait_for(lambda: events_of(tk, "exam_setup_done"), timeout=30)
    [consent] = tk.world.school_exam_partial_consents
    assert (consent["missing_question_count"], consent["expected_question_count"], consent["user_id"]) == (4, 25, TEACHER)
    start = [b for m, p, b in tk.world.requests if p == "/api/v1/school-exam/profile/start"][-1]
    assert start["accepted_partial_extraction_ids"] == start["extraction_ids"]
    s = the_setup(tk)
    assert s["basis"] == "기출 1부 · 25문항 가운데 읽힌 21문항 기준" and s["warnings"] == ["2026학년도 1학기 기말고사의 15~18번은 빠져 있어요. 유형별 문항 수가 실제와 조금 다를 수 있어요."]
    # 지켜보는 시간은 답을 받은 때부터 다시 센다(선생님이 한참 뒤에 답해도 분석을 끝까지 지켜본다)
    assert db.one("select input->>'watch_since' as w from tasks where id=:i", i=task["id"])["w"]


def test_choosing_to_resend_closes_the_run_and_remembers_nothing(tk):  # noqa: F811
    tk.world.exam_missing = [15, 16, 17, 18]
    task = run_setup(tk)
    tk.fake.script = [call("tukddak_exam_setup_partial", decision="resend"), LLMResult("15~18번이 있는 쪽만 다시 보내 주세요.")]
    say(tk.c, "빠진 쪽을 다시 보낼게", thread_id=tk.thread)
    assert [t for t in tk.c.get("/api/tasks").json() if t["id"] == task["id"]][0]["status"] == "cancelled"
    assert tk.c.get("/api/exam-setups").json() == [] and tk.world.school_exam_partial_consents == []


def test_too_much_missing_is_not_offered_as_is(tk):  # noqa: F811
    tk.world.exam_missing, tk.world.exam_consent_allowed = list(range(5, 26)), False
    task = run_setup(tk)
    assert task["status"] == "failed" and "빠진 문항이 많아서" in events_of(tk, "exam_setup_failed")[0]["meta"]["headline"]
    assert tk.c.get("/api/exam-setups").json() == []


def test_one_small_exam_is_remembered_with_a_warning_and_not_narrowed(tk):  # noqa: F811
    tk.world.exam_types = stub.EXAM_TYPES_SMALL
    run_setup(tk, "한빛고등학교_2학년_2026학년도_1학기_중간고사_기출.jpg")
    s = the_setup(tk)
    assert s["weak"] and all(t["on"] for t in s["types"]) and len(s["types"]) == 10 and s["difficulties"] == ["상", "하"]
    assert s["warnings"] == ["12문항짜리 시험 1부라 근거가 적어요. 기출을 한 부 더 올려 주시면 합쳐서 다시 볼게요."]
    assert s["why_types"] == ["나온 유형 10가지가 모두 한두 문항씩이에요", "어느 유형이 이 학교의 습관인지 가리기 일러서 모두 켜 뒀어요"]
    assert s["why_difficulty"][1] == "가늠이 비슷하게 갈려서 상과 하를 함께 켰어요"
    [done] = events_of(tk, "exam_setup_done")
    assert "유형마다 한두 문항뿐이에요" in done["meta"]["headline"] and done["meta"]["card"]["options"][-1]["label"] == "기출 한 부 더 올리기"


def test_a_second_exam_for_the_same_grade_is_analysed_together(tk):  # noqa: F811
    tk.world.exam_types = stub.EXAM_TYPES_SMALL
    run_setup(tk, "한빛고등학교_2학년_2026학년도_1학기_중간고사_기출.jpg")
    first = tk.world.school_exam_extractions[0]["id"]
    tk.world.exam_types = stub.EXAM_TYPES
    card = setup_card(tk, HANBIT)
    assert dict(card["rows"])["기억"] == "기출 1부가 이미 있어요\n이번 기출을 합쳐서 다시 봐요" and dict(card["rows"])["폴더"].startswith("이미 있어요")
    tk.c.post(f"/api/approvals/{card['id']}/approve")
    wait_for(lambda: len(events_of(tk, "exam_setup_done")) == 2, timeout=30)      # 같은 대화에 두 번째 알림이 남는다
    start = [b for m, p, b in tk.world.requests if p == "/api/v1/school-exam/profile/start"][-1]
    assert start["extraction_ids"][0] == first and len(start["extraction_ids"]) == 2
    assert the_setup(tk)["basis"].startswith("기출 2부")


def test_too_few_questions_keeps_the_exam_for_the_next_one(tk):  # noqa: F811
    tk.world.exam_types = stub.EXAM_TYPES_SMALL[:4]      # 6문항
    task = run_setup(tk)
    assert task["status"] == "failed" and tk.c.get("/api/exam-setups").json() == []
    said = events_of(tk, "exam_setup_failed")[0]["meta"]["headline"]
    assert "문항이 10개가 안 돼서" in said and "한 부 더 보내 주시면 합쳐서" in said and "폴더는 등록해 두었어요" in said
    tk.world.exam_types = stub.EXAM_TYPES_SMALL
    card = setup_card(tk, HANBIT)
    assert dict(card["rows"])["기억"].startswith("기출 1부가 이미 있어요")      # 앞서 올린 한 부를 합친다


def test_a_file_that_is_not_an_exam_is_not_set_up(tk):  # noqa: F811
    events, _ = send(tk, "세팅 도와줘", "학부모 안내 공지.jpg", script=[call("tukddak_exam_setup"), LLMResult("시험지가 아닌 것 같아요.")])
    out = tool(events, "tukddak_exam_setup")
    assert out["status"] == "error" and out["summary"] == "문제가 있는 시험지로 읽히지 않았어요" and "시험지로 읽히지 않았다" in told(tk)["message"]


def test_asking_without_a_file_gets_told_to_send_one(tk):  # noqa: F811
    events, _ = send(tk, "학교 세팅 도와줘", script=[call("tukddak_exam_setup"), LLMResult("기출 시험지를 보내 주세요.")])
    out = tool(events, "tukddak_exam_setup")
    assert out["status"] == "asked" and out["summary"] == "기출 시험지를 기다리고 있어요" and "기출 시험지를 아직 받지 못했다" in told(tk)["message"]
    assert not [e for e in events if e["type"] == "approval"]


def test_extraction_failure_is_reported_and_the_folder_stays(tk):  # noqa: F811
    tk.world.exam_fail = "not_an_exam"
    task = run_setup(tk)
    said = events_of(tk, "exam_setup_failed")[0]["meta"]["headline"]
    assert task["status"] == "failed" and "시험지로 읽지 못했어요" in said and "한빛고등학교 2학년 폴더는 등록해 두었어요" in said


def test_the_choice_card_offers_school_setup_only_for_a_school_exam(tk):  # noqa: F811
    with db.acting_as(TEACHER):
        att = upload(tk.c, HANBIT, samples.photo(ITEM), "image/jpeg")
        wait_for(lambda: tk.c.get(f"/api/attachments/{att['id']}").json()["status"] == "ready")
        assert materials.choices(None, [att["id"]])["options"][0] == "기출로 학교 세팅하기"
        mock = upload(tk.c, "시험지.jpg", samples.photo(ITEM), "image/jpeg")
        wait_for(lambda: tk.c.get(f"/api/attachments/{mock['id']}").json()["status"] == "ready")
        assert "기출로 학교 세팅하기" not in materials.choices(None, [mock["id"]])["options"]


def test_a_new_teacher_with_no_folder_gets_the_folder_and_the_setup(tk):  # noqa: F811
    c = tk.login(NEWBIE)
    att = upload(c, HANBIT, samples.photo(ITEM), "image/jpeg")
    tk.fake.script = [call("tukddak_exam_setup"), LLMResult("한빛고등학교 2학년 시험지네요.")]
    events = say(c, "우리 학교 기출이야", [att])
    card = next(e["approval"] for e in events if e["type"] == "approval")
    assert dict(card["rows"])["폴더"] == "새로 만들어요\n한빛고등학교 2학년"
    c.post(f"/api/approvals/{card['id']}/approve")
    wait_for(lambda: c.get("/api/exam-setups").json(), timeout=30)
    assert [p["title"] for p in tk.world.projects if p["user_id"] == NEWBIE] == ["한빛고등학교 2학년 대비"]
    assert tk.c.get("/api/exam-setups").json() == []      # 다른 선생님에게는 보이지 않는다


@pytest.mark.parametrize("pages,ok", [(30, True), (31, False)])
def test_a_pdf_longer_than_tukddak_reads_is_not_sent(tk, monkeypatch, pages, ok):  # noqa: F811
    with db.acting_as(TEACHER):
        att = upload(tk.c, HANBIT, samples.photo(ITEM), "image/jpeg")
        wait_for(lambda: tk.c.get(f"/api/attachments/{att['id']}").json()["status"] == "ready")
        db.q("update attachments set kind='pdf', reading = reading || cast(:x as jsonb) where id=:i", x=db.jsonb({"pages": pages}), i=att["id"])
        out, ui = gateway.call(gateway.Ctx(thread_id=None, call_id=f"p{pages}"), "tukddak_exam_setup", {"attachment_ids": [att["id"]]})
    assert (ui["type"] == "approval") is ok and (ok or "30쪽까지" in out["message"])


# ---------------------------------------------------------------- 코드 리뷰에서 나온 것

def test_a_second_exam_for_the_same_grade_waits_for_the_first(tk):  # noqa: F811
    """앞의 분석이 기억되기 전에 같은 학교·학년의 다음 기출을 시작하면 나중에 끝난 쪽이 앞의 것을 덮어쓴다. 그래서 한 부씩 한다."""
    tk.world.exam_sec = 4
    card = setup_card(tk)
    assert tk.c.post(f"/api/approvals/{card['id']}/approve").json() == {"ok": True}
    wait_for(lambda: [x for x in tk.c.get("/api/tasks").json() if x["kind"] == "exam_setup"])
    events, _ = send(tk, "한 부 더 올릴게", "한빛고등학교_2학년_2026학년도_1학기_중간고사_영어_기출.jpg", thread_id=tk.thread,
                     script=[call("tukddak_exam_setup"), LLMResult("앞의 분석이 끝나면 이어서 볼게요.")])
    out = tool(events, "tukddak_exam_setup")
    assert out["status"] == "asked" and out["summary"] == "이 학년의 기출 분석이 아직 돌고 있어요" and not [e for e in events if e["type"] == "approval"]
    assert "한 부씩 한다" in told(tk)["message"] and len(tk.world.uploads) == 1
    wait_for(lambda: events_of(tk, "exam_setup_done"), timeout=40)
    assert the_setup(tk)["basis"].startswith("기출 1부")


def test_resending_a_file_asks_for_the_whole_file_again(tk):  # noqa: F811
    """파일(PDF, 한글)로 올린 기출에는 쪽을 보탤 수 없다. 앞의 파일과 새 사진을 함께 넣으라고 하면 다음 호출이 거절된다."""
    tk.world.exam_missing = [15, 16, 17, 18]
    task = run_setup(tk)
    with db.acting_as(TEACHER):
        db.q("update tasks set input = input || cast(:p as jsonb) where id=:i", p=db.jsonb({"file_kind": "pdf"}), i=task["id"])
        out, _ = gateway.call(gateway.Ctx(thread_id=tk.thread, tainted=True, call_id="resend"), "tukddak_exam_setup_partial", {"decision": "resend"})
    assert out["status"] == "ok" and "새로 받은 자료의 번호만" in out["message"] and "attachment_ids" not in out
    assert tk.c.get("/api/exam-setups").json() == []


def test_a_card_pressed_later_keeps_both_difficulties(tk):  # noqa: F811
    """제안 카드의 '만들기'는 카드에 보여 준 값으로 계획을 다시 세운다. 난이도 둘이 하나로 줄지 않는다."""
    run_setup(tk)
    p = plan(folder="한빛고등학교 2학년", difficulty="상", _difficulties=["상", "하"])
    assert p["difficulties"] == ["상", "하"] and p["difficulty_guessed"] == "기출로 정한 세팅"
    assert "difficulties" not in plan(folder="한빛고등학교 2학년", difficulty="중")      # 선생님이 이번에 말한 난이도는 그대로 하나다


def test_fixing_the_card_of_a_school_taken_as_typed(tk):  # noqa: F811
    """학교 목록에 없어 말씀하신 이름 그대로 잡은 카드에서, 학교를 건드리지 않고 시험만 고쳐도 다시 준비된다."""
    card = setup_card(tk, script=[call("tukddak_exam_setup", school="새빛국제고등학교", as_typed=True), LLMResult("말씀하신 이름 그대로 잡았어요.")])
    assert dict(card["rows"])["학교"].startswith("새빛국제고등학교")
    assert tk.c.post(f"/api/approvals/{card['id']}/fix", json={"exam": "중간"}).status_code == 200
    [again] = [a for a in tk.c.get("/api/approvals").json() if a["status"] == "pending" and a["tool"] == "tukddak_exam_setup"]
    assert dict(again["rows"])["학교"].startswith("새빛국제고등학교") and "중간고사" in dict(again["rows"])["시험"]


def test_editing_a_setup_that_does_not_exist_touches_nothing(tk):  # noqa: F811
    run_setup(tk)
    with db.acting_as(TEACHER):
        ctx = gateway.Ctx(thread_id=tk.thread, call_id="edit-other")
        out, _ = gateway.call(ctx, "tukddak_exam_setup_edit", {"folder": "한빛고등학교 1학년", "forget": True})
        assert out["status"] == "error" and out["setups"] == ["한빛고등학교 2학년"] and len(tk.c.get("/api/exam-setups").json()) == 1
        out, _ = gateway.call(gateway.Ctx(thread_id=tk.thread, call_id="edit-short"), "tukddak_exam_setup_edit", {"folder": "한빛고 2학년", "difficulties": ["중"]})
        assert out["status"] == "ok" and out["difficulties"] == ["중"]      # 줄여 부른 이름은 알아듣는다


def test_forgetting_by_voice_in_a_chat_with_material_text_needs_a_tap(tk):  # noqa: F811
    """자료에서 읽은 글이 섞인 대화에서는 말로 지우는 것을 확인 카드로 받는다(자료 속 글이 시켜서 지워지지 않게). 유형과 난이도 고치기는 그대로 한다."""
    run_setup(tk)
    with db.acting_as(TEACHER):
        out, ui = gateway.call(gateway.Ctx(thread_id=tk.thread, tainted=True, call_id="forget"), "tukddak_exam_setup_edit", {"forget": True})
    assert out["status"] == "approval_required" and ui["approval"]["title"] == "이 세팅을 기억에서 지울까요?" and len(tk.c.get("/api/exam-setups").json()) == 1
    assert tk.c.post(f"/api/approvals/{ui['approval']['id']}/approve").json() == {"ok": True}
    wait_for(lambda: tk.c.get("/api/exam-setups").json() == [])


def test_declining_the_card_is_not_asked_what_was_wrong(tk):  # noqa: F811
    card = setup_card(tk)
    assert tk.c.post(f"/api/approvals/{card['id']}/reject?declined=true").json()["ok"]
    [closed] = events_of(tk, "approval_changed")
    assert closed["content"].startswith("이 시험지로는 세팅하지 않을게요") and "틀린 곳" not in closed["content"]

