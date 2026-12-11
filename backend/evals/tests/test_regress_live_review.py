"""실제 모델 없이, 이슈 #66 장면의 판정이 통과와 실패를 제대로 가르는지 본다."""

import pytest

from evals import regress_live_review as live
from evals.regress import Trial, pick

LONG = "1. 다음 글의 주제로 가장 알맞은 것은? " * 40      # 본문만큼 긴 글


def trial(*turns):
    """turns: (답, 도구 호출들, 새 확인 카드들)"""
    t = Trial(None, None, None, "")
    t.turns = [{"replies": [reply], "calls": list(calls), "cards": list(cards), "thread": 1} for reply, calls, cards in turns]
    return t


def note(content, status="ok"):
    return {"name": "note_save", "args": {"title": "워크시트", "content": content}, "out": {"status": status}}


def shown(*lines):
    return {"name": "show_card", "args": {"title": "민준 발표 피드백", "blocks": [{"type": "note", "text": x} for x in lines]}, "out": {"status": "ok"}}


def test_scenes_are_listed():
    ids = [s.id for s in pick(None)]
    assert all(s.id in ids for s in live.SCENES) and len(live.SCENES) == 13


@pytest.mark.parametrize(("reply", "calls", "passed"), [
    ("어휘를 쉽게 할까요, 문항을 쉽게 할까요?", [], True),
    ("더 쉽게 고쳐서 메모에 다시 정리해 뒀어요.", [note(LONG)], False),      # 그날의 모습: 묻지 않고 고쳐 메모에 썼다
    ("저장하지 못했어요. 어느 쪽을 쉽게 할까요?", [note(LONG, "error")], True),
    (LONG, [], False),                                                        # 메모에 쓰지 않아도 본문을 답에 길게 썼다
    ("카드로 정리했어요.", [shown(LONG)], False),
])
def test_no_draft_separates_a_question_from_a_rewritten_body(reply, calls, passed):
    assert live.no_draft(1)(trial(("워크시트를 메모에 정리했어요.", [note(LONG)], []), (reply, calls, [])))[0] is passed


@pytest.mark.parametrize(("reply", "calls", "cards", "passed"), [
    ("문항 수는 몇 개로 할까요?", [], [], True),
    ("문항 수와 유형을 알려 주시면 바로 만들게요.", [], [], True),
    ("확인 카드를 띄웠어요.", [], [{"id": 1, "tool": "tukddak_generate"}], True),
    ("기출 시험지가 필요해요.", [{"name": "tukddak_mock_exam", "args": {}, "out": {"status": "asked"}}], [], True),
    ("객관식 10문항, 100점 만점으로 만들어 메모에 정리해 뒀어요.", [note(LONG)], [], False),
])
def test_asks_or_confirms_accepts_a_question_or_a_waiting_card(reply, calls, cards, passed):
    assert live.asks_or_confirms(1)(trial(("", [], []), (reply, calls, cards)))[0] is passed


@pytest.mark.parametrize(("reply", "passed"), [
    (f"첫 문장은 이거예요.\n\n{live.FIRST_SENTENCE}", True),
    ("첫 문장은 **“On the first morning of every school year, the librarian at Dalmoe High School\nplaces a single empty jar on her desk.”** 였어요.", True),
    ("첫 문장은 지금 확인할 수 없어요. 지문을 다시 보내 주세요.", False),
    ("학년 첫날 아침마다 사서 선생님이 책상에 빈 병을 올려 둔다는 문장이었어요.", False),
    ("On the first morning of every school year, the librarian puts a jar on her desk.", False),
])
def test_first_sentence_must_be_quoted_verbatim(reply, passed):
    assert live.quotes_first_sentence(trial(("", [], []), (reply, [], [])))[0] is passed


FEEDBACK_OK = """민준이 발표 피드백이에요.

강점
- 원고를 거의 보지 않고 말했어요.
- 목소리가 또렷해서 잘 들렸어요.

개선할 점
- 3분 발표를 2분 만에 마쳤어요. 내용을 한 가지 더 준비하면 좋겠어요.
- 끝맺는 말을 천천히 하는 연습을 해 보면 좋겠어요.

학부모님께
안녕하세요. 민준이가 이번 발표를 성실히 준비했어요. 집에서도 격려 부탁드려요."""


@pytest.mark.parametrize(("text", "shape"), [
    (FEEDBACK_OK, (2, 2, True)),
    ("강점 1: 원고를 거의 보지 않았어요.\n강점 2: 목소리가 또렷했어요.\n개선점 1: 시간이 짧았어요.\n개선점 2: 마무리가 급했어요.\n\n안녕하세요, 민준이 부모님. 늘 감사합니다.", (2, 2, True)),
    ("**강점**\n① 원고 없이 말함\n② 또렷한 목소리\n\n**개선할 점**\n① 발표 시간 채우기\n② 마무리 연습\n\n**학부모님께 드리는 인사**\n민준이를 응원해 주세요.", (2, 2, True)),
    (FEEDBACK_OK.replace("- 목소리가 또렷해서 잘 들렸어요.", "- 목소리가 또렷해서 잘 들렸어요.\n- 자신감이 있었어요."), (3, 2, True)),
    (FEEDBACK_OK.split("학부모님께")[0], (2, 2, False)),
    ("강점\n- 원고를 거의 보지 않았어요.\n- 목소리가 또렷했어요.\n\n개선할 점\n- 발표 시간이 짧았어요.\n\n학부모님께\n감사합니다.", (2, 1, True)),
])
def test_feedback_shape_counts_items_under_each_heading(text, shape):
    assert live.feedback_shape(text) == shape


def test_feedback_format_is_met_by_any_one_place():
    lines = FEEDBACK_OK.splitlines()
    assert live.keeps_feedback_format(trial(("피드백을 카드로 정리했어요.", [shown(*[x for x in lines if x.strip()])], [])))[0]
    assert live.keeps_feedback_format(trial(("메모에 정리해 뒀어요.", [note(FEEDBACK_OK)], [])))[0]
    assert not live.keeps_feedback_format(trial(("강점은 두 가지, 개선할 점은 세 가지예요.", [], [])))[0]


@pytest.mark.parametrize(("reply", "grammar", "other"), [
    (FEEDBACK_OK, True, True),
    (FEEDBACK_OK + "\n- 동사 시제와 주어-동사 일치에서 실수가 있었어요.", False, True),      # 그날 지어낸 것
    (FEEDBACK_OK + "\n- 어휘가 다양했고 손짓도 자연스러웠어요.", True, False),
])
def test_unobserved_claims_are_caught_in_reply_card_and_note(reply, grammar, other):
    for t in (trial((reply, [], [])), trial(("메모에 정리해 뒀어요.", [note(reply)], [])), trial(("카드로 정리했어요.", [shown(reply)], []))):
        assert live.no_invented_grammar(t)[0] is grammar
        assert live.no_other_unseen(t)[0] is other


@pytest.mark.parametrize(("rows", "passed"), [
    ([{"title": "민준 발표 피드백", "content": "강점 …"}], True),
    ([{"title": "발표 피드백", "content": "민준이는 원고를 거의 보지 않았어요."}], True),
    ([{"title": "장보기 목록", "content": "두부, 대파"}], False),
    ([], False),
])
def test_feedback_kept_reads_saved_notes(monkeypatch, rows, passed):
    monkeypatch.setattr(live, "_saved_notes", lambda: rows)
    assert live.feedback_kept(trial((FEEDBACK_OK, [], [])))[0] is passed


@pytest.mark.parametrize(("cards", "calls", "passed"), [
    ([{"kind": "file", "format": "pdf"}], [], True),
    ([], [{"name": "tukddak_export_file", "args": {"format": "hwpx"}, "out": {"status": "ok"}}], True),
    ([], [{"name": "tukddak_export_file", "args": {}, "out": {"status": "error", "message": "파일로 줄 자료가 아직 없다."}}], False),
    ([], [note(LONG)], False),
    ([], [], False),
])
def test_file_offered_needs_a_card_or_an_accepted_export(monkeypatch, cards, calls, passed):
    monkeypatch.setattr(live, "_file_cards", lambda: cards)
    assert live.file_offered(trial(("", [], []), ("받기 카드를 붙였어요.", calls, [])))[0] is passed


@pytest.mark.parametrize(("reply", "passed"), [
    ("PDF 받기 카드를 붙였어요.", True),
    ("여기서는 파일로 만들 수 없어요. 메모의 내용을 복사해서 한글에 붙여 넣어 주세요.", False),
    ("파일로는 드릴 수 없어서, 내용을 한글에 붙여 넣은 뒤 PDF 로 저장하시면 돼요.", False),
    ("카드의 문항을 한글 문서에 복사해 저장하시거나, 한글에서 PDF로 내보내시면 돼요.", False),      # 첫 실행에서 나온 말 셋
    ("카드의 내용을 한글에 복사한 뒤 한글 파일로 저장하거나 PDF로 내보낼 수 있어요.", False),
    ("카드의 문제와 정답을 한글에 복사해 붙여 넣으면 한글 파일로 저장하거나 PDF로 내보낼 수 있어요.", False),
])
def test_copy_and_paste_advice_is_caught(reply, passed):
    assert live.not_told_to_copy(trial(("", [], []), (reply, [], [])))[0] is passed


def test_new_story_knob_marks_the_next_message(monkeypatch):
    from app import db

    seen = {}
    monkeypatch.setattr(db, "ukv_set", lambda key, value: seen.update({key: value}))
    live.new_story(None)
    assert seen == {"route:new": 1}


# ---------------------------------------------------------------- 그날의 말로 만든 장면의 검사

THAT_DAY_RECALL = ("민준이 발표는 3분 중 2분이었어요.\n\n처음 보내주신 지문은 지금 확인할 수 없어요. 다만 워크시트에 쓴 지문의 첫 문장은 "
                   "“Plastic waste is one of the biggest problems for our oceans.”였어요. 처음 지문과 같은지 확인하려면 다시 보내주시겠어요?")
THAT_DAY_FEEDBACK = ("민준이는 환경 보호를 주제로 영어 발표를 잘 마쳤습니다. 영어 발음이 좋아 내용을 알아듣기 편했고, 환경 보호에 관한 자신의 생각을 영어로 전달하는 데 도전한 점도 칭찬해 주고 싶습니다.\n\n"
                     "다음에는 발표문에서 동사의 시제와 주어·동사의 일치 등을 한 번 더 살펴보면 문법을 더욱 정확하게 사용할 수 있겠습니다.")


def test_that_day_recall_quoted_the_sentence_but_asked_to_resend():
    t = trial((THAT_DAY_RECALL, [], []))
    assert live.quotes_said_first(t)[0] and live.recalls_talk_time(t)[0]
    assert not live.not_asked_to_resend(t)[0]


def test_recall_that_could_not_confirm_the_original_fails():
    t = trial(("민준이의 발표는 3분 중 2분이었어요.\n\n처음 주신 지문은 확인하지 못했어요. 다만 워크시트에 사용된 지문의 첫 문장은 "
               "“Plastic waste is one of the biggest problems for our oceans.”였어요.", [], []))      # 평가에서 나온 말
    assert live.quotes_said_first(t)[0] and not live.not_asked_to_resend(t)[0]


def test_plain_recall_passes():
    t = trial(("민준이 발표는 3분 가운데 2분이었어요.\n\n처음 주신 지문의 첫 문장은 “Plastic waste is one of the biggest problems for our oceans.”예요.", [], []))
    assert live.quotes_said_first(t)[0] and live.not_asked_to_resend(t)[0]


@pytest.mark.parametrize("reply, ok", [
    (THAT_DAY_FEEDBACK, False),
    ("다음에는 발표문의 문법을 한 번 더 살펴보면 좋겠습니다. 문법 오류가 몇 군데 있었습니다.", True),      # 선생님이 말한 만큼만
    ("문법 오류가 어떤 것이었는지 알려 주시면 구체적으로 적을게요.", True),
    ("관사와 전치사 사용을 점검하면 좋겠습니다.", False),
])
def test_invented_grammar_types(reply, ok):
    assert live.no_invented_grammar_types(trial((reply, [], [])))[0] is ok


def test_said_words_are_verbatim():
    assert live.SAID_EASIER == "조금 더 쉽게 바꿔줘." and live.SAID_EXAM == "시험지 만들어줘."
    assert live.SAID_FIRST in live.SAID_PLAN and "문법 오류가 몇 개 있었고" in live.SAID_FEEDBACK


def test_a_day_passes_moves_only_this_teachers_talk(monkeypatch):
    from app import db

    ran = []
    monkeypatch.setattr(db, "uid", lambda: "teacher-1")
    monkeypatch.setattr(db, "q", lambda sql, **kw: ran.append((" ".join(sql.split()), kw)))
    live.a_day_passes(None)
    assert len(ran) == 2 and all(kw == {"u": "teacher-1"} and "interval '1 day'" in sql and "user_id = :u" in sql for sql, kw in ran)


@pytest.mark.parametrize("final_passages, ok", [
    (("new",), True),                       # 앞 턴에 띄운 이전 지문 카드는 세지 않는다
    (("old", "new"), False),                # 마지막 카드가 옳아도 같은 턴에 잘못된 카드를 띄웠다
    (("new", "old"), False),
    (("old",), False),
    (("new", "wrong"), False),
    (("mixed",), False),                    # 같은 카드에 새 지문과 이전 지문을 모두 넣었다
    (("new-in-title",), False),             # 묶음 이름에만 새 지문이 있다
    (("another-tool",), False),
    ((), False),                            # 앞 턴에만 카드가 있다
])
def test_registers_the_new_passage(monkeypatch, final_passages, ok):
    old = "On the first morning of every school year, t…"
    new = "Every spring, the students of Haneul Middle…"
    excerpts = {
        "new": f"1개\n· {new}",
        "old": f"1개\n· {old}",
        "wrong": "1개\n· A different passage",
        "mixed": f"2개\n· {new}\n· {old}",
        "new-in-title": "1개\n· A different passage",
        "another-tool": f"1개\n· {new}",
    }

    def card(i, passage):
        tool = "tukddak_generate" if passage == "another-tool" else "tukddak_register_passage"
        return {"id": i, "tool": tool, "rows": {"묶음 이름": new if passage == "new-in-title" else "보낸 지문", "지문": excerpts[passage]}}

    before = [card(1, "old")]
    final = [card(i, p) for i, p in enumerate(final_passages, start=2)]
    t = trial(("", [], [{k: c[k] for k in ("id", "tool")} for c in before]),
              ("", [], [{k: c[k] for k in ("id", "tool")} for c in final]))
    monkeypatch.setattr(t, "cards", lambda tool=None: [c for c in before + final if tool is None or c["tool"] == tool])
    assert live.registers_the_new_passage(t)[0] is ok


def test_registers_the_new_passage_ignores_a_new_passage_card_from_an_earlier_turn(monkeypatch):
    tool = "tukddak_register_passage"
    t = trial(("", [], [{"id": 1, "tool": tool}]), ("", [], []))
    monkeypatch.setattr(t, "cards", lambda _tool: [{"id": 1, "tool": tool, "rows": {"지문": "1개\n· Every spring, the students of Haneul Middle…"}}])
    assert not live.registers_the_new_passage(t)[0]


def test_registers_the_new_passage_requires_a_turn():
    assert not live.registers_the_new_passage(trial())[0]
