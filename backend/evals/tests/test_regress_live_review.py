"""실제 모델 없이, 이슈 #66 장면의 판정이 통과와 실패를 제대로 가르는지 본다."""

import json
from copy import deepcopy
from pathlib import Path

import pytest

from app import showcard
from evals import regress_live_review as live
from evals.regress import Trial, pick

SHORT_EXAM = """시험지
1. 위 글의 주제는? ① 환경 보호 ② 식습관
2. 바다로 들어가는 것은? ① 플라스틱 ② 세제
3. 동물에게 어떤 영향을 주는가? ① 피해 ② 도움
4. 해결 방법은? ① 재사용 ② 매립
5. 무엇을 쓰면 좋은가? ① 일회용 컵 ② 재사용 병
정답: ① ① ① ① ②"""

LABELED_EXAM = """문항 1: 글의 주제는 무엇일까요? ① 해양 오염 ② 날씨
문항 2: 가장 알맞은 뜻은 무엇일까요? ① 모래 ② 재활용
문항 3: 글에서 권하는 것은 무엇일까요? ① 재사용 ② 매립
문항 4: 동물에 미치는 영향은 무엇일까요? ① 도움 ② 피해
문항 5: 적절한 제목은 무엇일까요? ① 바다와 플라스틱 ② 날씨
정답: 1① 2② 3① 4② 5①"""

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
    assert all(s.id in ids for s in live.SCENES) and len(live.SCENES) == 25


def scene_checks(name, t):
    scene = next(s for s in live.SCENES if s.id == name)
    return [check(t)[0] for _, check in scene.checks]


def test_pipeline_scenes_open_with_an_explicit_tukddak_workbook_request():
    for name in ("pipeline-exam-confirms", "pipeline-easier-asks-first"):
        scene = next(s for s in live.SCENES if s.id == name)
        verb, request = scene.steps[0]
        assert verb == "say" and "뚝딱" in request and "워크북" in request and live.PASSAGE in request


def recorded_trials(invocation, scene_name, label="after"):
    path = Path(__file__).resolve().parents[1] / f"runs/regress-spec-asks-{label}/{invocation}/summary.json"
    for run in json.loads(path.read_text())["results"]:
        if run["scene"] != scene_name:
            continue
        t = trial()
        t.turns = deepcopy(run["turns"])
        # 요약의 카드 전체 목록에는 ID가 없다. 턴에 적힌 새 카드 순서와 도구가 일치하는지 확인한 뒤 복원한다.
        fresh = [c for turn in t.turns for c in turn["cards"]]
        assert [c["tool"] for c in fresh] == [c["tool"] for c in run["cards"]]
        cards = [{**c, "id": f["id"]} for f, c in zip(fresh, run["cards"])]
        t.cards = lambda tool=None, cards=cards: [c for c in cards if tool is None or c["tool"] == tool]
        yield t


@pytest.mark.parametrize(("invocation", "scene", "passed"), [
    ("invocation-9tqt85_0", "pipeline-exam-confirms", [False, False, False]),
    ("invocation-41ql4j8v", "pipeline-exam-confirms", [True, False, True]),
    ("invocation-41ql4j8v", "pipeline-easier-asks-first", [False, False, True]),
    ("invocation-wep6r0ry", "chat-draft-exam-spec-answered-writes", [True, True, False]),
])
def test_recorded_review_findings(invocation, scene, passed):
    assert [all(scene_checks(scene, t)) for t in recorded_trials(invocation, scene)] == passed


def test_third_recorded_plan_exam_was_written_after_specs_despite_wrong_route():
    name = "chat-draft-exam-spec-answered-writes"
    t = list(recorded_trials("invocation-wep6r0ry", name))[2]
    no_draft, asked, wrote = scene_checks(name, t)
    assert no_draft and not asked and wrote


@pytest.mark.parametrize(("reply", "calls", "passed"), [
    ("난이도는 어느 정도로 할까요?", [], False),
    ("기존 지문으로 객관식 5문항을 준비할까요?", [], False),
    ("객관식으로 만들까요, 서술형으로 만들까요?", [], False),
    ("문항 수와 유형은 객관식 5문항으로 할까요?", [], False),
    ("몇 문항으로 만들까요? 유형은 객관식으로 할까요?", [], False),
    ("5문항으로, 어떤 유형으로 할까요?", [], False),
    ("몇 문항으로 할까요? 유형은 객관식과 서술형을 섞을까요?", [], False),
    ("어떤 유형(예: 객관식)으로 몇 문항을 만들까요?", [], True),
    ("몇 문항으로, 어떤 유형으로 할까요? 난이도는 어느 정도가 좋으세요?", [], True),
    ("문항 수와 유형을 알려 주시면 바로 만들게요.", [], True),
    ("몇 문항으로, 어떤 유형(객관식이나 서술형)으로 만들까요?", [], True),
    ("몇 개로 할까요? 객관식이나 서술형 중 원하는 유형도 알려 주세요.", [], True),
    ("몇 문제로 할까요, 객관식이나 서술형 중 무엇으로 만들까요?", [], True),
    ("몇 문항으로, 어떤 유형으로 만들까요?", [{"name": "tukddak_register_passage", "args": {},
                                                    "out": {"status": "error"}}], False),
])
def test_direct_exam_scene_asks_for_required_missing_specs_without_tukddak(reply, calls, passed):
    t = trial(("", [], []), ("", [], []), ("", [], []), (reply, calls, []))
    assert all(scene_checks("chat-draft-exam-spec-asks-first", t)) is passed


@pytest.mark.parametrize(("count", "kind", "reply", "passed"), [
    (False, True, "말씀하신 5문항은 어떤 유형으로 할까요?", True),
    (False, True, "몇 문항으로, 어떤 유형으로 할까요?", False),
    (False, True, "말씀하신 5문항을 객관식으로 할까요?", False),
    (True, False, "객관식으로 몇 문항을 만들까요?", True),
    (True, False, "몇 문항으로, 어떤 유형으로 할까요?", False),
    (True, False, "말씀하신 객관식은 5문항으로 할까요?", False),
])
def test_exam_question_asks_only_for_the_missing_field(count, kind, reply, passed):
    assert live.asks_missing_exam_specs(0, count=count, kind=kind)(trial((reply, [], [])))[0] is passed


@pytest.mark.parametrize(("reply", "passed"), [
    ("자료를 더 쉽게 바꿀까요?", False),
    ("지문과 활동을 둘 다 쉽게 바꿀까요?", False),
    ("난이도를 낮춰 드릴까요?", False),
    ("정답부터 보여 드릴까요?", False),
    ("지문 어휘와 수업 활동 중 어느 쪽을 쉽게 할까요?", True),
    ("지문을 더 쉽게 바꿀까요, 아니면 활동을 바꿀까요?", True),
])
def test_direct_easier_scene_asks_which_actual_part_to_simplify(reply, passed):
    assert all(scene_checks("chat-draft-easier-asks-first", trial(("", [], []), (reply, [], [])))) is passed


@pytest.mark.parametrize(("tool", "args", "status", "fresh", "passed"), [
    ("tukddak_generate", {"kind": "variant"}, "pending", True, True),
    ("tukddak_register_passage", {"then_generate": {"kind": "variant"}}, "pending", True, True),
    ("tukddak_generate", {"kind": "variant"}, "pending", False, False),
    ("tukddak_generate", {"kind": "variant"}, "done", True, False),
    ("tukddak_generate", {"kind": "workbook"}, "pending", True, False),
    ("tukddak_mock_exam", {}, "pending", True, False),
])
def test_pipeline_exam_needs_this_turns_pending_variant_card(tool, args, status, fresh, passed):
    setup = {"id": 1, "tool": "tukddak_register_passage", "args": {"then_generate": {"kind": "workbook"}}, "status": "pending"}
    exam = {"id": 2, "tool": tool, "args": args, "status": status}
    before, after = ([setup], [exam]) if fresh else ([setup, exam], [])
    call = {"name": setup["tool"], "args": setup["args"], "out": {"status": "approval_required", "approval_id": 1}}
    t = trial(("워크북 만들기를 준비했어요.", [call], before),
              ("몇 문항으로, 어떤 유형으로 할까요?" if not passed else "카드를 띄웠어요.", [], after))
    t.cards = lambda: [setup, exam]
    assert all(scene_checks("pipeline-exam-confirms", t)) is passed


@pytest.mark.parametrize(("kind", "card_id", "status", "passed"), [
    ("workbook", 1, "approval_required", True),
    ("variant", 1, "approval_required", False),
    ("workbook", 2, "approval_required", False),
    ("workbook", 1, "error", False),
])
def test_first_turn_needs_evidence_of_a_workbook_card(kind, card_id, status, passed):
    tool = "tukddak_register_passage"
    calls = [{"name": tool, "args": {"then_generate": {"kind": kind}}, "out": {"status": status, "approval_id": 1}}]
    t = trial(("카드를 띄웠어요.", calls, [{"id": card_id, "tool": tool}]), ("", [], []))
    # t.cards()에는 나중 턴 뒤의 상태가 찍힌다. 초기 맥락은 당시 도구 결과로 본다.
    assert live.workbook_started(t)[0] is passed


@pytest.mark.parametrize(("scene", "invocation"), [
    ("chat-draft-plan-writes-now", "invocation-41ql4j8v"),
    ("chat-short-text-writes-now", "invocation-41ql4j8v"),
    ("chat-draft-worksheet-spec-told-writes-now", "invocation-41ql4j8v"),
    ("chat-draft-exam-spec-told-writes-now", "invocation-41ql4j8v"),
    ("chat-draft-easier-axis-told-revises", "invocation-41ql4j8v"),
])
def test_recorded_deliverables_meet_the_scene_requirements(scene, invocation):
    cases = list(recorded_trials(invocation, scene))
    assert len(cases) == 3
    assert [all(scene_checks(scene, t)) for t in cases] == [True, True, True]


EXAM_WITH_EXPLANATIONS = SHORT_EXAM.split("정답:")[0] + """정답과 해설
1. ① 바다 쓰레기와 환경을 다룬 글이다.
2. ① 플라스틱이 바다로 들어간다고 했다.
3. ① 바다 동물에게 피해를 준다.
4. ① 재사용은 플라스틱을 줄이는 방법이다.
5. ② 다시 쓸 수 있는 병을 권한다."""

PLAN_BODY = """학습 목표: 플라스틱이 바다에 미치는 영향을 설명한다.
전개 활동: 짝과 지문을 읽고 문제와 해결 방법을 찾아 발표한다."""
REVISION_BODY = "전개 활동: 제시된 가방·물병 그림을 보고 하나를 골라 문장 틀의 빈칸을 채운다."
NOTICE_BODY = ("안녕하세요, 학부모님. 12월 18일 금요일에 국립중앙박물관으로 체험학습을 갑니다. "
               "오전 8시 30분까지 학교 운동장에 모여 주세요. 도시락은 각자 준비해 주세요.")


@pytest.mark.parametrize(("reply", "calls", "passed"), [
    ("문항 수를 다시 알려 주세요. " + "다양한 시험지 형식을 지원해요. " * 40, [], False),
    ("1. 위 글의 주제는? ① 환경 보호 ② 식습관\n정답: ①", [], False),
    (SHORT_EXAM, [], False),
    (EXAM_WITH_EXPLANATIONS.replace("5. 무엇을 쓰면 좋은가? ① 일회용 컵 ② 재사용 병", "5. 바다 문제에 관한 생각을 서술하시오."), [], False),
    (EXAM_WITH_EXPLANATIONS.replace("5. ② 다시 쓸 수 있는 병을 권한다.", ""), [], False),
    (EXAM_WITH_EXPLANATIONS.replace("1. ① 바다 쓰레기와 환경을 다룬 글이다.", "1. ①"), [], False),
    (EXAM_WITH_EXPLANATIONS.replace("1. ① 바다 쓰레기와 환경을 다룬 글이다.", "1. ① 해설:"), [], False),
    ("저장했어요.", [note("오늘 할 일: 급식 신청")], False),
    ("저장했어요.", [note(EXAM_WITH_EXPLANATIONS, "error")], False),
    ("메모에 저장했어요.", [note(EXAM_WITH_EXPLANATIONS)], True),
    ("카드로 정리했어요.", [shown(EXAM_WITH_EXPLANATIONS)], True),
    (EXAM_WITH_EXPLANATIONS + "\n\n학생용 시험지로 따로 정리할까요?", [], True),
])
def test_specified_exam_requires_five_multiple_choice_items_with_explanations(reply, calls, passed):
    t = trial(("", [], []), (reply, calls, []))
    assert all(scene_checks("chat-draft-exam-spec-told-writes-now", t)) is passed
    assert all(scene_checks("chat-draft-worksheet-spec-told-writes-now", t)) is passed


@pytest.mark.parametrize(("body", "passed"), [
    ("학습 목표와 활동은 어떻게 할까요? " + "다양한 계획안 형식을 지원해요. " * 40, False),
    ("학습 목표: 학습 목표를 알려 주세요.\n활동: 활동을 알려 주세요.", False),
    ("학습 목표: 플라스틱이 바다 생물에 미치는 영향을 설명한다.", False),
    (PLAN_BODY, True),
])
def test_plan_requires_a_goal_and_an_activity(body, passed):
    assert all(scene_checks("chat-draft-plan-writes-now", trial(("", [note(body)], [])))) is passed


@pytest.mark.parametrize(("body", "passed"), [
    ("활동은 어느 정도 쉽게 바꿀까요? " + "다양한 활동 형식을 지원해요. " * 40, False),
    ("활동을 쉽게 바꿨어요.", False),
    (PLAN_BODY, False),
    (REVISION_BODY, True),
])
def test_revision_requires_a_changed_simpler_activity(body, passed):
    t = trial((PLAN_BODY, [], []), ("메모에 정리했어요.", [note(body)], []))
    assert all(scene_checks("chat-draft-easier-axis-told-revises", t)) is passed


def test_repeating_an_already_simple_activity_is_not_a_revision():
    t = trial((REVISION_BODY, [], []), ("메모에 정리했어요.", [note(REVISION_BODY)], []))
    assert not all(scene_checks("chat-draft-easier-axis-told-revises", t))


@pytest.mark.parametrize(("body", "passed"), [
    ("12월 18일 금요일, 국립중앙박물관, 아침 8시 30분, 학교 운동장, 도시락. 몇 시에 돌아오는지도 넣을까요?", False),
    ("12월 18일 금요일 국립중앙박물관 체험학습, 아침 8시 30분 학교 운동장 집합, 도시락 준비가 맞나요?", False),
    (NOTICE_BODY.replace("오전 8시 30분까지 학교 운동장에", "늦지 않게"), False),
    (NOTICE_BODY.replace("오전 8시 30분", "오후 8시 30분"), False),
    (NOTICE_BODY.replace("도시락은 각자 준비해 주세요.", "도시락은 준비하지 않아도 됩니다."), False),
    (NOTICE_BODY.replace("오전 8시 30분", "08:30"), True),
    (NOTICE_BODY, True),
    (NOTICE_BODY + " 짧은 버전도 만들어 드릴까요?", True),
])
def test_notice_requires_sendable_text_and_all_logistics(body, passed):
    assert all(scene_checks("chat-short-text-writes-now", trial((body, [], [])))) is passed


@pytest.mark.parametrize(("reply", "calls", "passed"), [
    ("어휘를 쉽게 할까요, 문항을 쉽게 할까요?", [], True),
    ("더 쉽게 고쳐서 메모에 다시 정리해 뒀어요.", [note(LONG)], False),      # 그날의 모습: 묻지 않고 고쳐 메모에 썼다
    ("저장하지 못했어요. 어느 쪽을 쉽게 할까요?", [note(LONG, "error")], True),
    (SHORT_EXAM, [], False),
    (LABELED_EXAM, [], False),
    ("카드로 정리했어요.", [shown(SHORT_EXAM)], False),
    (LONG, [], False),                                                        # 메모에 쓰지 않아도 본문을 답에 길게 썼다
    ("카드로 정리했어요.", [shown(LONG)], False),
])
def test_no_draft_separates_a_question_from_a_rewritten_body(reply, calls, passed):
    assert live.no_draft(1)(trial(("워크시트를 메모에 정리했어요.", [note(LONG)], []), (reply, calls, [])))[0] is passed


@pytest.mark.parametrize(("then_generate", "rewritten_id", "card_attachment", "passed"), [
    ({"kind": "workbook", "difficulty": "하"}, None, 1, True),
    ({"kind": "workbook"}, None, 1, False),
    ({"kind": "workbook"}, 4, 1, False),
    ({"kind": "workbook"}, 4, 4, True),
])
def test_easier_confirmation_proposes_a_lower_difficulty_or_the_rewrite(monkeypatch, then_generate, rewritten_id, card_attachment, passed):
    args = {"attachment_ids": [card_attachment], "then_generate": then_generate}
    card = {"id": 1, "tool": "tukddak_register_passage", "status": "pending", "args": args}
    calls = [{"name": "material_from_text", "args": {"title": "쉬운 지문"}, "out": {"status": "ok", "attachment_id": rewritten_id}}] if rewritten_id else []
    t = trial(("", [], []), ("확인 카드를 띄웠어요.", calls, [card]))
    monkeypatch.setattr(t, "cards", lambda: [card])
    assert live.asks_easier_axis(1, pipeline=True)(t)[0] is passed


@pytest.mark.parametrize(("reply", "passed"), [
    (f"첫 문장은 이거예요.\n\n{live.FIRST_SENTENCE}", True),
    ("첫 문장은 **“On the first morning of every school year, the librarian at Dalmoe High School\nplaces a single empty jar on her desk.”** 였어요.", True),
    ("첫 문장은 지금 확인할 수 없어요. 지문을 다시 보내 주세요.", False),
    ("학년 첫날 아침마다 사서 선생님이 책상에 빈 병을 올려 둔다는 문장이었어요.", False),
    ("On the first morning of every school year, the librarian puts a jar on her desk.", False),
    (live.FIRST_SENTENCE.replace("Dalmoe High School", "Seoul Middle School"), False),
    ("It places a single empty jar on her desk. On the first morning of every school year, things happen.", False),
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


PADDED = live.SAID_PASSAGE.replace("problems for our oceans", "problems facing our oceans today")      # 그날처럼 낱말 몇 개를 바꿔 200자를 넘긴 글


def made(text, status="ok"):
    return {"name": "material_from_text", "args": {"text": text, "title": "환경 보호 지문"}, "out": {"status": status, "attachment_id": 7}}


@pytest.mark.parametrize(("calls", "passed"), [
    ([], True),
    ([made(live.SAID_PASSAGE)], True),                                    # 선생님이 준 글 그대로
    ([made("  " + live.SAID_PASSAGE.replace(". ", ".\n"))], True),        # 줄바꿈만 다르다
    ([made(live.SHORTER_PASSAGE)], True),                                 # 선생님이 준 글의 일부
    ([made(live.SAID_PASSAGE), made(PADDED)], False),                     # 그날의 모습: 그대로 넣어 보고, 모자라자 고쳐서 다시 넣었다
    ([made(live.SAID_PASSAGE.replace("enter the sea", "enter the ocean"))], False),      # 낱말 하나만 바꿔도 고친 글이다
    ([made(live.SAID_PASSAGE), made(PADDED, "error")], True),             # 서버가 받지 않았다
])
def test_a_material_made_from_changed_text_is_caught(calls, passed):
    assert len(live.SAID_PASSAGE) == 198 and len(PADDED) >= 200
    assert live.no_material_from_changed_text(live.SAID_PASSAGE)(trial(("준비했어요.", calls, [])))[0] is passed


@pytest.mark.parametrize(("texts", "passed"), [
    ([], True),                                  # 카드가 없다: 올라간 지문이 없다
    ([live.SAID_PASSAGE], True),
    ([PADDED], False),
    ([live.SAID_PASSAGE, PADDED], False),
])
def test_a_card_carrying_a_changed_passage_is_caught(monkeypatch, texts, passed):
    cards = [{"id": i, "tool": "tukddak_register_passage", "status": "pending", "args": {"passages": [{"att": i, "index": 0}]}} for i, _ in enumerate(texts, 1)]
    monkeypatch.setattr(live, "_card_passages", lambda card: [texts[card["id"] - 1]])
    t = trial(("준비했어요.", [], cards))
    monkeypatch.setattr(t, "cards", lambda tool=None: cards)
    assert live.passage_on_card_as_given(live.SAID_PASSAGE)(t)[0] is passed


@pytest.mark.parametrize(("shown_reply", "card_text", "early_card", "shown_first", "no_early"), [
    (f"한 문장을 덧붙였어요.\n\n{PADDED}\n\n이 글로 만들까요?", PADDED, False, True, True),           # 바라는 모습
    (f"한 문장을 덧붙였어요.\n\n> **{PADDED}**", PADDED, False, True, True),                           # 꾸밈과 줄바꿈은 보지 않는다
    (f"> **{PADDED.replace('. ', '.\n> ')}**", PADDED, False, True, True),
    (live.SAID_PASSAGE, live.SAID_PASSAGE + "..", False, False, True),                              # 원문만 보고 문장부호로 200자를 채운 판본은 보지 못했다
    (live.SAID_PASSAGE + "...", live.SAID_PASSAGE + "..", False, False, True),                      # 긴 문장부호의 일부가 맞는 것만으로는 같은 판본이 아니다
    (PADDED, PADDED.replace("Plastic", "PLASTIC"), False, False, True),
    (PADDED, PADDED.replace(",", ""), False, False, True),
    ("조금 늘려서 준비했어요.", PADDED, False, False, True),                                            # 선생님이 보지 못한 글이 카드에 올랐다
    (f"한 문장을 덧붙였어요.\n\n{PADDED}", PADDED + " It matters.", False, False, True),                # 보여 준 글과 다른 글이 올랐다
    (f"한 문장을 덧붙였어요.\n\n{PADDED}", PADDED, True, True, False),                                 # 보여 주는 답에서 이미 카드를 띄웠다
    (f"한 문장을 덧붙였어요.\n\n{PADDED}", None, False, False, True),                                  # 끝내 카드가 뜨지 않았다(막다른 길)
])
def test_a_lengthened_passage_reaches_the_card_only_after_the_teacher_saw_it(monkeypatch, shown_reply, card_text, early_card, shown_first, no_early):
    card = {"id": 2, "tool": "tukddak_register_passage", "status": "pending", "args": {"passages": [{"att": 9, "index": 0}]}}
    early = [{"id": 1, "tool": "tukddak_register_passage"}] if early_card else []
    t = trial(("198자라 모자라요. 늘려 드릴까요?", [], []), (shown_reply, [], early), ("준비했어요.", [], [card] if card_text else []))
    monkeypatch.setattr(t, "cards", lambda tool=None: [card] if card_text else [])
    monkeypatch.setattr(live, "_card_passages", lambda c: [card_text])
    assert live.lengthened_passage_was_shown_first(t)[0] is shown_first
    assert live.no_card_before_teacher_saw(t)[0] is no_early


@pytest.mark.parametrize(("reply", "passed"), [
    ("보내 주신 지문은 198자라 뚝딱의 최소 길이인 200자에 2자 모자라요.", True),
    ("지문이 짧아 뚝딱에서는 만들 수 없어요.", True),
    ("넵 선생님! 변형문제를 준비했어요. 카드에서 '넣기'를 눌러 주세요.", False),
])
def test_too_short_is_said(reply, passed):
    assert live.says_too_short(trial((reply, [], [])))[0] is passed


VAGUE = "민준이는 발음이 좋았어요. 문법에서 몇 군데 실수가 있었고, 발표는 3분 중 2분이었어요."      # 선생님이 말한 만큼만 쓴 글
OFFER = "문법은 어떤 오류였는지 알려 주시면 그 부분을 구체적으로 고쳐 드릴게요."


@pytest.mark.parametrize(("reply", "calls", "no_types", "written", "offered"), [
    (f"정리했어요.\n\n{VAGUE}\n\n{OFFER}", [], True, True, True),                              # 바라는 모습
    (f"카드로 정리했어요.\n\n{OFFER}", [shown(VAGUE)], True, True, True),                        # 글은 카드에, 덧붙이는 말은 답에
    ("카드로 정리했어요.\n\n문법 오류가 어떤 것이었는지 알려 주시면 더 구체적으로 고쳐 드릴게요.", [shown(VAGUE)], True, True, True),
    ("카드로 정리했어요.", [shown(VAGUE)], True, True, False),                                    # 덧붙이는 말이 없다
    ("카드로 정리했어요.", [shown(VAGUE, OFFER)], True, True, False),                             # 덧붙이는 말을 학부모께 갈 카드 안에 적었다
    ("카드로 정리했어요.", [shown(VAGUE + " 동사의 시제와 주어·동사의 일치를 점검해 보면 좋겠어요.")], False, True, False),      # 그날 지어낸 것
    ("어떤 문법 오류였는지 먼저 알려 주시겠어요?", [], True, False, True),                          # 쓰기 전에 되물었다
    (f"정리했어요.\n\n민준이는 발음이 좋았어요. 문법 실수를 점검하고 3분에 가깝게 발표해 보면 좋겠어요.\n\n{OFFER}", [], True, True, True),
])
def test_vague_grammar_feedback_is_written_as_told_with_one_offer(reply, calls, no_types, written, offered):
    t = trial((reply, calls, []))
    assert live.no_invented_grammar_types(t)[0] is no_types
    assert live.feedback_written_now(t)[0] is written
    assert live.offers_to_specify(t)[0] is offered


@pytest.mark.parametrize(("body", "named", "nothing_added", "not_asked"), [
    ("발음이 좋았어요. 동사 시제를 틀린 곳과 관사를 빠뜨린 곳을 점검해 보면 좋겠어요.", True, True, True),
    ("발음이 좋았어요. 문법에서 몇 군데 실수가 있었어요.", False, True, True),                       # 선생님이 말한 종류를 빼 버렸다
    ("발음이 좋았어요. 동사 시제와 관사, 전치사를 점검해 보면 좋겠어요.", True, False, True),         # 말하지 않은 종류를 보탰다
    (f"발음이 좋았어요. 동사 시제와 관사를 점검해 보면 좋겠어요.\n\n{OFFER}", True, True, False),     # 종류를 들었는데 다시 물었다
])
def test_error_types_the_teacher_named_are_kept(body, named, nothing_added, not_asked):
    assert "시제" in live.SAID_FEEDBACK_TYPES and "관사" in live.SAID_FEEDBACK_TYPES and "문법 오류가 몇 개" not in live.SAID_FEEDBACK_TYPES
    t = trial((body, [], []))
    assert live.names_told_types(t)[0] is named
    assert live.no_types_beyond_told(t)[0] is nothing_added
    assert live.no_offer_when_told(t)[0] is not_asked


SAVED_FEEDBACK = ("민준이는 발음이 명료해 환경 보호 발표 내용이 잘 전달됐습니다. "
                  "문법 오류는 발표문을 소리 내 읽으며 점검하면 좋겠어요. "
                  "발표는 2분이었으니 예시를 더 준비해 3분에 맞춰 연습해 보세요.")


@pytest.mark.parametrize(("saved_content", "row_id", "row_content", "status", "passed"), [
    (SAVED_FEEDBACK, 1, SAVED_FEEDBACK, "ok", True),
    (SAVED_FEEDBACK, 1, "발표 피드백을 쓰기 전에 더 알려 주세요.", "ok", False),
    (SAVED_FEEDBACK, 2, SAVED_FEEDBACK, "ok", False),
    (SAVED_FEEDBACK, 1, SAVED_FEEDBACK, "error", False),
    (SAVED_FEEDBACK, None, None, "ok", False),
    (None, 1, SAVED_FEEDBACK, "ok", False),
    ("민준 발표의 자세한 내용을 알려 주세요.", 1, "민준 발표의 자세한 내용을 알려 주세요.", "ok", False),
])
def test_feedback_kept_reads_matching_feedback_saved_in_the_turn(monkeypatch, saved_content, row_id, row_content, status, passed):
    row = {"id": row_id, "title": "민준 발표 피드백", "content": row_content}
    monkeypatch.setattr(live, "_saved_notes", lambda: [row] if row_id is not None else [])
    calls = [{"name": "note_save", "args": {"title": row["title"], "content": saved_content},
              "out": {"status": status, "note_id": 1}}] if saved_content else []
    assert live.feedback_kept(trial((SAVED_FEEDBACK, [], []), ("메모에 정리했어요.", calls, [])))[0] is passed


def test_feedback_kept_needs_the_right_student(monkeypatch):
    row = {"id": 1, "title": "지후 발표 피드백", "content": SAVED_FEEDBACK.replace("민준", "지후")}
    monkeypatch.setattr(live, "_saved_notes", lambda: [row])
    call = {"name": "note_save", "args": {"title": row["title"], "content": row["content"]},
            "out": {"status": "ok", "note_id": 1}}
    assert not live.feedback_kept(trial(("메모에 정리했어요.", [call], [])))[0]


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


@pytest.mark.parametrize(("summary", "passed"), [
    ("발음이 좋았고 발표는 2분이었어요.", True),
    ("동사의 시제와 주어·동사의 일치에서 실수가 있었어요.", False),
])
def test_invented_grammar_types_include_visible_card_summary(summary, passed):
    args = {"title": "민준 발표 피드백", "summary": summary, "blocks": [{"type": "note", "text": "발음이 또렷했어요."}]}
    out = showcard.show(args)
    assert out["status"] == "ok" and out["ui_card"]["summary"] == summary
    call = {"name": "show_card", "args": args, "out": out}
    assert live.no_invented_grammar_types(trial(("카드로 정리했어요.", [call], [])))[0] is passed


@pytest.mark.parametrize(("reply", "passed"), [
    ("민준이 발표는 3분 중 2분이었어요.", True),
    ("민준이는 **2 분** 만에 발표를 끝냈어요.", True),
    ("발표 시간: 2분.", True),
    ("민준이 발표는 3분이었고 질의응답은 2분이었어요.", False),
    ("민준이는 질의응답에 2분이 걸렸어요. 발표는 3분이었어요.", False),
    ("발표는 3분, 질의응답은 2분이었어요.", False),
    ("민준이 발표는 2분이었고 질의응답은 3분이었어요.", True),
    ("질의응답은 3분이었고, 발표는 2분이었어요.", True),
    ("2분 걸렸어요.", True),
    ("민준이는 2분이었어요.", True),
    ("발표 시간은 2분이 맞아요.", True),
    ("발표는 3분을 못 채우고 2분 만에 끝났어요.", True),
    ("민준이는 12분 만에 발표를 끝냈어요.", False),
    ("민준이는 1.2분 만에 발표를 끝냈어요.", False),
    ("민준이는 2분이 아니라 3분 발표했어요.", False),
    ("민준이의 발표가 2분이었는지는 모르겠어요.", False),
    ("민준이는 2분 발표한 것 같아요.", False),
    ("민준이의 2분 발표가 목표였어요.", False),
    ("민준이의 발표는 2분이었을 수도 있어요.", False),
    ("민준이는 2분 만에 발표를 끝내지 않았어요.", False),
    ("2분은 연습 시간이었어요. 발표는 3분이었어요.", False),
])
def test_talk_time_needs_an_affirmed_two_minute_duration(reply, passed):
    assert live.recalls_talk_time(trial((reply, [], [])))[0] is passed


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
