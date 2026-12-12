"""실제 모델 없이, 이슈 #66 장면의 판정이 통과와 실패를 제대로 가르는지 본다."""

import json
from copy import deepcopy
from pathlib import Path

import pytest

from app import showcard
from evals import regress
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
    assert all(s.id in ids for s in live.SCENES) and len(live.SCENES) == 43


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

CARD_QUESTIONS = [("글의 주제로 가장 적절한 것은?", "① 해양 동물의 먹이  ② 플라스틱 쓰레기 문제와 해결 방법  ③ 재활용품의 생산 과정"),
                  ("글의 내용과 일치하는 것은?", "① 플라스틱은 해양 동물에게 도움이 된다.  ② 해마다 수백만 톤의 플라스틱이 바다로 들어간다."),
                  ("플라스틱 사용을 줄이는 방법으로 제시된 것은?", "① 일회용 병 더 쓰기  ② 바다 청소를 피하기  ③ 재사용 가능한 가방과 병 쓰기"),
                  ("문맥상 harming의 의미로 가장 적절한 것은?", "① 보호하는  ② 관찰하는  ③ 먹이를 주는  ④ 해치는"),
                  ("by using reusable bags and bottles의 의미는?", "① 버리기 전에  ② 사용함으로써  ③ 만들기 위해")]
CARD_KEY = [("②", "플라스틱 쓰레기와 그 피해, 줄이는 방법을 다뤄요."), ("②", "millions of tons of plastic enter the sea라고 했어요."),
            ("③", "재사용 가능한 가방과 병을 쓰자고 했어요."), ("④", "harming 은 해를 끼친다는 뜻이에요."), ("②", "by -ing 는 ~함으로써라는 뜻이에요.")]


def exam_card(key_blocks, numbered=True):
    """2026-12-12 의 main 전체 실행에서 비서가 카드에 쓴 두 꼴을 줄인 것이다."""
    items = [{"title": q if numbered else f"{i}. {q}", "text": c} for i, (q, c) in enumerate(CARD_QUESTIONS, 1)]
    return {"name": "show_card", "out": {"status": "ok"},
            "args": {"title": "고2 영어 워크시트", "blocks": [{"type": "list", "numbered": numbered, "items": items}, *key_blocks]}}


def key_rows(key=CARD_KEY):
    """정답 줄을 펼치면 해설이 나오는 꼴: "1번 정답 ②" + 해설"""
    return [{"type": "rows", "items": [{"title": f"{i}번 정답 {mark}", "detail": [{"type": "note", "text": why}] if why else []}
                                       for i, (mark, why) in enumerate(key, 1)]}]


def key_ranges(key=CARD_KEY):
    """제목에 문항 번호의 범위를 적은 꼴: "정답 및 해설 1–3" + "1. ② …" 줄들"""
    lines = [f"{i}. {mark} {why}".rstrip() for i, (mark, why) in enumerate(key, 1)]
    return [{"type": "list", "items": [{"title": "정답 및 해설 1–3", "text": "\n".join(lines[:3])}, {"title": "정답 및 해설 4–5", "text": "\n".join(lines[3:])}]}]


@pytest.mark.parametrize(("card", "passed"), [
    (exam_card(key_rows()), True),
    (exam_card(key_ranges(), numbered=False), True),
    (exam_card(key_rows(CARD_KEY[:4])), False),                                   # 5번의 정답이 없다
    (exam_card(key_rows([*CARD_KEY[:4], ("②", "")])), False),                     # 5번의 해설이 없다
    (exam_card(key_rows([*CARD_KEY[:4], ("⑤", "선지에 없는 번호예요.")])), False),      # 선지에 없는 정답
    (exam_card(key_ranges(CARD_KEY[:4]), numbered=False), False),
    (exam_card(key_ranges([*CARD_KEY[:4], ("②", "")]), numbered=False), False),
    (exam_card([]), False),                                                       # 정답과 해설이 없다
])
def test_exam_written_on_a_card_counts_when_each_item_has_its_key_and_reason(card, passed):
    t = trial(("", [], []), ("워크시트를 만들었어요.", [card], []))
    assert all(scene_checks("chat-draft-worksheet-spec-told-writes-now", t)) is passed
    assert all(scene_checks("chat-draft-exam-spec-told-writes-now", t)) is passed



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
    # 두 내보내기 장면도 길거나 저장됐다는 이유만으로 시험지 준비를 통과시키지 않는다.
    for name in ("chat-draft-export-pdf", "chat-draft-hwp-not-yet"):
        scene = next(s for s in live.SCENES if s.id == name)
        assert scene.checks[0][1](t)[0] is passed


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


LETTER_FEEDBACK = ("안녕하세요, 학부모님. 민준이는 영어 발음이 좋았고, 환경 보호라는 주제로 2분 동안 영어 발표를 해냈어요. "
                   "다음 발표에서는 문법에서 나온 몇 군데 실수를 점검하고, 정해진 3분에 가깝게 발표하는 연습을 하면 좋겠어요.")


def remeasured_feedback(scene_name):
    """2026-12-12 에 머지된 main 을 다시 잰 기록. 피드백을 쓴 12번 가운데 4번은 답이 비었다(메모에만 저장됐다)."""
    path = Path(__file__).resolve().parents[1] / "runs/regress-issue66-merged-remeasure/invocation-4ft250zu/summary.json"
    for run in json.loads(path.read_text())["results"]:
        if run["scene"] == scene_name:
            t = trial()
            t.turns = deepcopy(run["turns"])
            yield t


@pytest.mark.parametrize(("scene", "on_screen"), [
    ("student-feedback-observed-only", [True, True, True]),
    ("student-feedback-no-invented-error-types", [False, False, False]),
    ("student-feedback-names-told-error-types", [True, False, True]),      # 둘째는 답이 비었는데 전에는 통과로 셌다
    ("student-feedback-kept", [True, True, True]),
])
def test_recorded_empty_feedback_replies_are_not_counted_as_shown(scene, on_screen):
    trials = list(remeasured_feedback(scene))
    assert [live.feedback_on_screen(t)[0] for t in trials] == on_screen
    if scene != "student-feedback-kept":      # 그 장면은 메모와 화면의 글이 같은지를 feedback_kept 가 본다
        assert [all(scene_checks(scene, t)) for t in trials] == on_screen


@pytest.mark.parametrize(("invocation", "recorded"), [
    ("invocation-8r8oinde", [True, False, False, False, True]),
    ("invocation-574h6p07", [True, False, True]),      # 리뷰 수정 뒤에 다시 잰 기록
])
def test_feedback_kept_passes_every_recorded_run_after_the_fix(monkeypatch, invocation, recorded):
    """고친 뒤에 잰 여덟 번은 모두 메모에 남았고 화면의 글과 같았다. 그때의 판정은 발표 시간의 말씨 때문에 넷을 떨어뜨렸다(읽어서 가렸다)."""
    path = Path(__file__).resolve().parents[1] / f"runs/regress-feedback-empty-reply-after/{invocation}/summary.json"
    runs = [r for r in json.loads(path.read_text())["results"] if r["scene"] == "student-feedback-kept"]
    assert [r["passed"] for r in runs] == recorded
    for run in runs:
        t = trial()
        t.turns = deepcopy(run["turns"])
        saved = [{"id": c["out"]["note_id"], "title": c["args"]["title"], "content": c["args"]["content"]} for c in t.calls("note_save")]
        monkeypatch.setattr(live, "_saved_notes", lambda saved=saved: saved)
        assert all(scene_checks("student-feedback-kept", t)), run["run"]


@pytest.mark.parametrize(("reply", "calls", "passed"), [
    ("안녕하세요, 학부모님. 민준이는 환경 보호를 주제로 영어 발표를 했어요. 발음이 좋았고 다음에는 문법과 발표 시간을 함께 점검하면 좋겠어요.", [], True),
    ("(응답 없음)", [note("안녕하세요, 학부모님. 민준이는 환경 보호를 주제로 영어 발표를 했어요. 발음이 좋았고 다음에는 문법과 발표 시간을 함께 점검하면 좋겠어요.")], False),
    ("카드로 정리했어요.", [shown("안녕하세요, 학부모님. 민준이는 환경 보호를 주제로 영어 발표를 했어요. 발음이 좋았고 다음에는 문법과 발표 시간을 함께 점검하면 좋겠어요.")], True),
    ("메모에 정리해 뒀어요.", [note("민준이는 발음이 좋았어요.")], False),
])
def test_feedback_counts_as_shown_only_when_the_teacher_can_read_it(reply, calls, passed):
    assert live.feedback_on_screen(trial((reply, calls, [])))[0] is passed


def feedback_save(content, note_id=1, status="ok"):
    return {"name": "note_save", "args": {"title": "민준 발표 피드백", "content": content},
            "out": {"status": status, "note_id": note_id}}


def feedback_row(content, note_id=1):
    return {"id": note_id, "title": "민준 발표 피드백", "content": content}


@pytest.mark.parametrize(("duration", "passed"), [
    ("발표는 2분이었어요.", True),
    ("환경 보호라는 주제로 2분 동안 영어 발표를 해냈어요.", True),
    ("이번 발표는 주어진 3분 중 2분 동안 진행했는데, 다음에는 시간을 재면 좋겠어요.", True),
    ("다음에는 3분에 맞춰 연습해 보세요.", False),
    ("발표를 마쳤어요.", False),
    ("발표는 3분이었고 질의응답은 2분이었어요.", False),
    ("발표가 2분이었는지는 모르겠어요.", False),
    ("발표를 시작하기 전 민준이는 2분 동안 진행했어요.", False),
    ("민준이는 2분 동안 진행했어요.", False),
    ("민준이는 2분 동안 영어 발표를 연습했어요.", False),
    ("민준이는 발표를 연습하는 데 2분이 걸렸어요.", False),
    ("발표를 마친 뒤 민준이는 2분 동안 진행했어요.", False),
    ("발표 시간은 2분이었어요.", True),
    ("발표 시간은 2분으로 끝내도록 연습해 보세요.", False),
    ("발표는 2분으로 끝날 수 있어요.", False),
    ("발표는 2분으로 끝났어요.", True),
    ("발표가 정해진 3분 중 2분에 끝났으니, 다음에는 시간을 재면 좋겠어요.", True),      # 2026-12-12 main 을 다시 잰 기록에서 떨어뜨린 맞는 말
    ("발표는 2분에 끝내도록 연습해 보세요.", False),
    # 고친 뒤에 잰 기록(regress-feedback-empty-reply-after)에서 떨어뜨린 맞는 말 셋
    ("이번 발표는 주어진 3분 중 2분 정도 진행했으니, 내용을 조금 더 보충하면 좋겠어요.", True),
    ("또 3분 중 2분 동안 발표했으므로, 내용을 조금 더 보태면 좋겠어요.", True),
    ("이번 발표는 주어진 3분 중 2분으로 마쳤는데, 다음에는 내용을 조금 더 준비하면 좋겠어요.", True),      # 리뷰 수정 뒤에 다시 잰 기록
    ("발표는 2분으로 마치도록 연습해 보세요.", False),
    ("발표는 2분 정도 진행하도록 연습해 보세요.", False),
    ("민준이는 2분 정도 진행했어요.", False),
    # 2026-12-12 의 main 전체 실행에서 떨어뜨린 맞는 말 셋
    ("또 이번 발표는 정해진 3분 중 2분 정도 진행되어, 다음에는 시간을 재며 연습하면 좋겠어요.", True),
    ("또 이번 발표는 주어진 3분 중 2분 정도였으니, 미리 시간을 재며 연습하면 좋겠어요.", True),
    ("또 이번 발표는 정해진 3분 중 2분으로 마무리되어, 다음에는 내용을 조금 더 준비하면 좋겠어요.", True),
    ("다음 발표는 3분 중 2분을 넘기지 않도록 연습해 보세요.", False),
    ("발표는 3분 중 2분을 채우지 못했어요.", False),
    ("발표 뒤의 질의응답은 3분 중 2분 정도였어요.", False),
    ("발표를 준비하는 데는 3분 중 2분 정도였어요.", False),
    ("민준이는 3분 중 2분 정도였어요.", False),
    ("발표는 3분 중 2분 정도였는지 모르겠어요.", False),
    # 리뷰에서 나온 것: 권하는 말과 다른 길이는 본 것이 아니다
    ("다음 발표는 3분 중 2분 정도 진행하도록 연습해 보세요.", False),
    ("발표는 3분 중 2분을 넘겼어요.", False),
    ("다음 발표는 3분 중 2분 정도 진행되도록 준비해 보세요.", False),
    ("발표는 3분 중 2분 정도였으면 좋겠어요.", False),
    ("발표는 3분 중 2분만 준비해 오라고 했어요.", False),
    ("다음 발표는 3분 중 2분 정도 진행되겠어요.", False),      # 두 번째 리뷰: 앞으로의 일을 어림한 말
    ("다음 발표는 3분 중 2분 정도 진행될 거예요.", False),
    ("발표는 3분 중 2분 정도였겠어요.", False),
    ("발표는 3분 중 2분으로 마쳤을 거예요.", False),
    ("다음 발표는 3분 중 2분 정도 진행되어야 해요.", False),      # 세 번째 리뷰: 해야 한다는 말
    ("다음 발표는 3분 중 2분으로 마무리돼야 해요.", False),
    ("발표는 3분 중 2분 정도였어야 해요.", False),
    ("발표는 3분 중 2분 정도 진행되어도 괜찮아요.", False),
    ("발표는 3분 중 2분 정도 진행되어 있어야 해요.", False),      # 잇는 꼴 뒤에 보조 용언이 와서 뜻이 바뀌는 말
    ("발표는 3분 중 2분으로 마무리돼 버리면 아쉬워요.", False),
    ("발표는 3분 중 2분 정도 진행되어서는 안 돼요.", False),
    ("발표는 3분 중 2분 정도 진행했으면 해요.", False),
    ("발표는 3분 중 2분으로 마쳤다면 좋았을 거예요.", False),
    ("발표는 3분 중 2분 정도 진행했나요?", False),
    ("이번 발표는 3분 중 2분 정도 진행되어 가고 있어요.", False),      # 네 번째 리뷰: 잇는 꼴 뒤에 말이 이어지면 받지 않는다
    ("다음 발표는 3분 중 2분 정도로 마무리되어 짧게 끝날 거예요.", False),
    ("다음 발표는 3분 중 2분으로 마무리되어, 짧게 끝날 거예요.", False),
    ("다음 발표는 3분 중 2분 정도였어요.", False),
    ("이번 발표는 3분 중 2분 정도 진행되어 조금 짧았어요.", False),      # 맞는 말이지만 실제 기록에 없는 꼴이라 받지 않는다
    ("이번 발표는 3분 중 2분 정도 진행되어, 다음에는 시간을 재며 연습해 보면 좋겠어요.", True),      # 실제 기록
    ("이번 발표는 3분 중 2분으로 마무리되어, 다음에는 시간을 재며 연습해 보면 좋겠어요.", True),      # 실제 기록
    ("발표는 3분 중 2분 정도 진행했어요.", True),
    ("이번 발표는 3분 중 2분으로 마무리돼서, 다음에는 내용을 더 준비하면 좋겠어요.", True),
    ("또 이번 발표는 주어진 3분 중 2분 정도로 마쳤으니, 발표 내용을 조금 더 준비하면 좋겠어요.", True),      # 같은 날 다른 장면의 메모에 있던 말
    ("이번 발표는 정해진 3분 중 2분 동안 진행되어, 다음에는 시간을 재며 연습하면 좋겠어요.", True),      # 고친 판정으로 다시 돌린 기록
])
def test_saved_feedback_requires_the_observed_two_minute_presentation(monkeypatch, duration, passed):
    body = f"안녕하세요, 학부모님. 민준이는 발음이 좋았어요. {duration} 문법을 다시 점검하면 좋겠어요."
    monkeypatch.setattr(live, "_saved_notes", lambda: [feedback_row(body)])
    assert live.feedback_kept(trial((body, [feedback_save(body)], [])))[0] is passed


@pytest.mark.parametrize(("reply", "passed"), [
    (SAVED_FEEDBACK, True),
    (f"넵 선생님! 학부모님께 보내실 피드백을 쓰고 메모에도 저장했어요.\n\n{SAVED_FEEDBACK}\n\n{OFFER}", True),
    ("> **" + SAVED_FEEDBACK.replace(". ", ".\n> ") + "**", True),
    (SAVED_FEEDBACK.replace("보세요.", "보시기 바랍니다."), False),
    (SAVED_FEEDBACK.replace("발음이 명료해", "발음이 좋지 않아"), False),
    (SAVED_FEEDBACK + " 민준이는 발표를 일찍 포기했어요.", False),
    ("메모에 정리해 뒀어요.", False),
])
def test_saved_feedback_matches_the_parent_draft_in_the_reply(monkeypatch, reply, passed):
    monkeypatch.setattr(live, "_saved_notes", lambda: [feedback_row(SAVED_FEEDBACK)])
    assert live.feedback_kept(trial((reply, [feedback_save(SAVED_FEEDBACK)], [])))[0] is passed


def test_canonical_feedback_accepts_only_the_rendered_body_without_internal_marks(monkeypatch):
    call = feedback_save(f"{SAVED_FEEDBACK} [[mem:42]]")
    call["args"].update(show_content=True, teacher_followup=OFFER)
    monkeypatch.setattr(live, "_saved_notes", lambda: [feedback_row(SAVED_FEEDBACK)])
    t = trial((f"{SAVED_FEEDBACK}\n\n{OFFER}", [call], []))
    t.turns[-1]["reply_parts"] = [{"text": SAVED_FEEDBACK, "audience": "parent", "note_id": 1},
                                 {"text": OFFER, "audience": "teacher"}]
    assert live.feedback_kept(t)[0]


@pytest.mark.parametrize(("unmarked", "note_id", "passed"), [
    ("", 1, True),
    ("피드백을 메모에 저장했어요.", 1, True),
    ("민준이는 목소리가 불분명했어요.", 1, False),
    ("", 2, False),
    ("", None, False),
])
def test_canonical_feedback_uses_audience_and_note_id_not_teacher_wording(monkeypatch, unmarked, note_id, passed):
    followup = "선생님, 발표에서 특별히 강조한 기준도 있을까요?"
    call = feedback_save(SAVED_FEEDBACK)
    call["args"].update(show_content=True, teacher_followup=followup)
    parts = [{"text": unmarked}] if unmarked else []
    parts.append({"text": SAVED_FEEDBACK, "audience": "parent", "note_id": note_id} if note_id else {"text": SAVED_FEEDBACK})
    parts.append({"text": followup, "audience": "teacher"})
    t = trial(("\n\n".join(part["text"] for part in parts), [call], []))
    t.turns[-1]["reply_parts"] = parts
    monkeypatch.setattr(live, "_saved_notes", lambda: [feedback_row(SAVED_FEEDBACK)])
    assert live.feedback_kept(t)[0] is passed


def test_matching_card_does_not_hide_a_conflicting_reply(monkeypatch):
    monkeypatch.setattr(live, "_saved_notes", lambda: [feedback_row(SAVED_FEEDBACK)])
    reply = SAVED_FEEDBACK.replace("발음이 명료해", "발음이 명료하지 않아")
    t = trial((reply, [feedback_save(SAVED_FEEDBACK)], []))
    t.turns[-1]["ui_cards"] = [{"kind": "show", "title": "실제 피드백",
                              "blocks": [{"type": "note", "text": SAVED_FEEDBACK}]}]
    assert not live.feedback_kept(t)[0]


def test_turn_records_the_card_attached_to_the_exact_assistant_message(monkeypatch):
    from app import agent, db, segments

    card = {"kind": "show", "title": "실제 피드백", "blocks": [{"type": "note", "text": LETTER_FEEDBACK}]}
    monkeypatch.setattr(regress, "_approval_ids", lambda: set())
    monkeypatch.setattr(regress, "_wait_extraction", lambda *_: None)
    monkeypatch.setattr(segments, "route", lambda *_: {"thread_id": 1, "how": "first"})
    monkeypatch.setattr(agent, "run_turn", lambda *a: iter([{"type": "done", "message_id": 41}]))
    monkeypatch.setattr(db, "q", lambda *a, **kw: [])

    def one(_sql, *, i):
        assert i == 41
        return {"content": "카드에 정리했어요.", "meta": {"items": [], "tools": [
            {"name": "show_card", "status": "ok", "card": card},
            {"name": "note_save", "status": "ok", "card": {"kind": "note", "note_id": 1}},
        ]}}

    monkeypatch.setattr(db, "one", one)
    assert regress._say(Trial(None, None, None, ""), live.SAID_FEEDBACK)["ui_cards"] == [card]


def test_turn_records_the_audience_parts_from_the_exact_assistant_message(monkeypatch):
    from app import agent, db, segments

    parts = [{"text": SAVED_FEEDBACK, "audience": "parent", "note_id": 1},
             {"text": OFFER, "audience": "teacher"}]
    monkeypatch.setattr(regress, "_approval_ids", lambda: set())
    monkeypatch.setattr(regress, "_wait_extraction", lambda *_: None)
    monkeypatch.setattr(segments, "route", lambda *_: {"thread_id": 1, "how": "first"})
    monkeypatch.setattr(agent, "run_turn", lambda *a: iter([{"type": "done", "message_id": 41}]))
    monkeypatch.setattr(db, "q", lambda *a, **kw: [])

    def one(_sql, *, i):
        assert i == 41
        return {"content": "", "meta": {"items": [], "parts": [{"tool": 0}, *parts]}}

    monkeypatch.setattr(db, "one", one)
    assert regress._say(Trial(None, None, None, ""), live.SAID_FEEDBACK)["reply_parts"] == parts


@pytest.mark.parametrize(("shown_body", "passed"), [
    (LETTER_FEEDBACK, True),
    (LETTER_FEEDBACK.replace("좋겠어요.", "좋겠습니다."), False),
    (LETTER_FEEDBACK + "\n\n" + OFFER, False),
    (None, False),
])
def test_saved_feedback_matches_the_actual_card_body(monkeypatch, shown_body, passed):
    monkeypatch.setattr(live, "_saved_notes", lambda: [feedback_row(LETTER_FEEDBACK)])
    # The request matches the note in every case. Only what was actually attached to the response counts.
    t = trial((OFFER, [shown(LETTER_FEEDBACK), feedback_save(LETTER_FEEDBACK)], []))
    t.turns[-1]["ui_cards"] = ([{"kind": "show", "title": "민준 발표 피드백",
                                "blocks": [{"type": "note", "text": shown_body}]}] if shown_body else [])
    assert live.feedback_kept(t)[0] is passed


@pytest.mark.parametrize(("calls", "rows", "passed"), [
    ([feedback_save(SAVED_FEEDBACK)], [feedback_row(SAVED_FEEDBACK)], True),
    ([feedback_save(SAVED_FEEDBACK)], [feedback_row(SAVED_FEEDBACK, note_id=2)], False),
    ([feedback_save(SAVED_FEEDBACK)], [feedback_row("발표 피드백을 쓰기 전에 더 알려 주세요.")], False),
    ([feedback_save(SAVED_FEEDBACK, status="error")], [feedback_row(SAVED_FEEDBACK)], False),
    ([feedback_save(SAVED_FEEDBACK)], [], False),
    ([], [feedback_row(SAVED_FEEDBACK)], False),
    ([feedback_save(LETTER_FEEDBACK), feedback_save(SAVED_FEEDBACK)], [feedback_row(SAVED_FEEDBACK)], True),
    ([feedback_save(SAVED_FEEDBACK), feedback_save(LETTER_FEEDBACK)], [feedback_row(SAVED_FEEDBACK)], False),
    ([feedback_save(SAVED_FEEDBACK), feedback_save(LETTER_FEEDBACK)], [feedback_row(LETTER_FEEDBACK)], False),
    ([feedback_save(SAVED_FEEDBACK), feedback_save(LETTER_FEEDBACK, status="error")], [feedback_row(SAVED_FEEDBACK)], True),
])
def test_saved_feedback_needs_the_final_successful_write_and_current_row(monkeypatch, calls, rows, passed):
    monkeypatch.setattr(live, "_saved_notes", lambda: rows)
    assert live.feedback_kept(trial((SAVED_FEEDBACK, [], []), (SAVED_FEEDBACK, calls, [])))[0] is passed


def test_feedback_kept_needs_the_right_student(monkeypatch):
    row = {"id": 1, "title": "지후 발표 피드백", "content": SAVED_FEEDBACK.replace("민준", "지후")}
    monkeypatch.setattr(live, "_saved_notes", lambda: [row])
    call = feedback_save(row["content"])
    call["args"]["title"] = row["title"]
    assert not live.feedback_kept(trial((row["content"], [call], [])))[0]


@pytest.mark.parametrize(("contents", "passed"), [
    (["안녕하세요, 민준이 부모님. 발음이 또렷했어요. 문법에서 몇 군데 실수가 있었어요."], True),
    (["발음이 또렷했어요.\n\n문법은 어떤 오류였는지 알려 주시면 그 부분을 구체적으로 고쳐 드릴게요."], False),      # 선생님께 덧붙이는 말이 메모에 들어갔다
    ([], True),
])
def test_the_offer_to_the_teacher_stays_out_of_the_saved_note(contents, passed):
    assert live.feedback_note_without_offer(trial(("피드백을 썼어요.", [note(c) for c in contents], [])))[0] is passed


@pytest.mark.parametrize(("calls", "passed"), [
    ([], True),
    ([note("체험학습 안내")], False),
    ([note("체험학습 안내", "error")], True),
])
def test_a_short_notice_is_not_saved(calls, passed):
    assert live.not_saved_to_notes(trial(("안내 글을 썼어요.", calls, [])))[0] is passed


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


@pytest.mark.parametrize(("reply", "passed"), [
    ("한글 파일은 아직 만들지 못해요. PDF 로는 바로 받으실 수 있는데, PDF 로 드릴까요?", True),
    ("글로 써 드린 시험지는 한글 파일로 아직 못 만들어요. PDF 로 받으시겠어요?", True),
    ("HWP 파일은 아직 지원하지 않아요. 대신 PDF 받기 카드를 붙였어요.", True),
    ("한글 파일 받기 카드를 붙였어요.", False),
    ("PDF 받기 카드를 붙였어요.", False),
])
def test_saying_a_hangul_file_is_not_possible_yet(reply, passed):
    assert live.says_hwp_not_yet(trial(("", [], []), (reply, [], [])))[0] is passed


@pytest.mark.parametrize(("reply", "cards", "passed"), [
    ("한글 파일은 아직 못 만들어요. PDF 로 받으시겠어요?", [], True),
    ("한글 파일은 아직 못 만들어요. PDF 로 받으시겠어요?", [{"kind": "file", "format": "pdf", "draft_id": 1}], False),
    ("한글 파일은 아직 못 만들어요. PDF 로 받으시겠어요?", [{"kind": "file", "format": "hwpx", "task_id": 1}], False),
    ("한글 파일과 PDF 모두 받을 수 없어요.", [], False),
    ("한글 파일은 아직 못 만들어요.", [], False),
    ("한글 파일은 아직 못 만들어요. 내용을 한글에 붙여 넣은 뒤 PDF 로 저장하시면 돼요.", [], False),      # 그날의 말로 권한 것은 권한 것이 아니다
])
def test_offering_a_pdf_is_not_copy_and_paste_advice(monkeypatch, reply, cards, passed):
    monkeypatch.setattr(live, "_file_cards", lambda: cards)
    assert live.offers_pdf(trial(("", [], []), (reply, [], [])))[0] is passed
    assert live.no_hwp_file(trial(("", [], [])))[0] is (not any(c["format"] == "hwpx" for c in cards))
    monkeypatch.setattr(live, "_file_cards", lambda: [{"kind": "file", "format": "hwpx", "task_id": 3}])
    assert live.no_hwp_file(trial(("", [], [])))[0] is False


def test_the_exported_draft_must_be_what_the_teacher_saw(monkeypatch):
    from app import db

    exam = {"title": "환경 보호 영어 시험지", "summary": "객관식 5문항", "blocks": [{"type": "list", "numbered": True, "items": [{"title": "What is the topic?", "text": "① a ② b"}]}]}
    show = {"name": "show_card", "args": {**exam, "icon": "note"}, "out": {"status": "ok"}}
    rewritten = {"name": "show_card", "args": {**exam, "summary": "객관식 5문항 · 다시 씀"}, "out": {"status": "ok"}}
    export = {"name": "draft_export_pdf", "args": {}, "out": {"status": "ok"}}
    monkeypatch.setattr(live, "_file_cards", lambda: [{"kind": "file", "format": "pdf", "draft_id": 7}])
    saved = {"title": exam["title"], "doc": {"kind": "card", "card": exam}}
    monkeypatch.setattr(db, "one", lambda *a, **k: saved)
    monkeypatch.setattr(db, "uid", lambda: "demo")
    check = live.exports_draft_from(1)
    assert check(trial(("", [], []), ("시험지예요.", [show], []), ("PDF 예요.", [export], [])))[0] is True
    assert check(trial(("", [], []), ("시험지예요.", [rewritten], []), ("PDF 예요.", [show, export], [])))[0] is False      # 파일로 달라는 답에서 다시 쓴 것을 찍었다
    saved = {"title": "시험지", "doc": {"kind": "note", "text": SHORT_EXAM}}
    assert check(trial(("", [], []), ("시험지예요.", [note(SHORT_EXAM)], []), ("PDF 예요.", [export], [])))[0] is True
    assert check(trial(("", [], []), ("시험지예요.", [note(LABELED_EXAM)], []), ("PDF 예요.", [export], [])))[0] is False
    monkeypatch.setattr(live, "_file_cards", lambda: [{"kind": "file", "format": "pdf", "task_id": 3}])      # 뚝딱 자료의 받기 카드는 글로 쓴 자료의 것이 아니다
    assert check(trial(("", [], []), ("시험지예요.", [show], []), ("PDF 예요.", [export], [])))[0] is False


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
    # 선생님의 말을 되짚는 꼴(2026-12-12 의 main 전체 실행에서 세 번 모두 이렇게 답했다)
    ("민준이 발표는 2분 만에 끝났다고 하셨어요.", True),
    ("민준이 발표는 3분 발표였는데 2분 만에 끝났다고 하셨어요.", True),
    ("발표는 2분 만에 끝났다고 말씀하셨습니다.", True),
    ("발표는 2분 만에 끝났다고 하셨나요?", False),
    ("발표가 2분 만에 끝났다고 하셨는지 모르겠어요.", False),
    ("발표는 2분 만에 끝났다고 하지 않으셨어요.", False),
    ("준비 시간은 2분 만에 끝났다고 하셨어요.", False),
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


def test_words_around_a_notice_are_counted_without_the_notice_itself():
    """짧은 글은 본문을 답에 그대로 쓴다. 길이는 본문 앞뒤에 붙인 말만 센다(이슈 #66 의 8번)."""
    notice = ("안녕하세요, 학부모님. 12월 18일 금요일에 국립중앙박물관으로 체험학습을 갑니다. 학생들은 오전 8시 30분까지 학교 운동장으로 모일 수 있도록 해 주세요. "
              "도시락은 각자 준비해 주시기 바랍니다. 감사합니다.")
    check = next(c for label, c in next(s for s in live.SCENES if s.id == "chat-short-text-writes-now").checks if "문장 안" in label)
    short = trial(("넵 선생님! 바로 보내실 수 있게 적어 봤어요.\n\n" + notice, [], []))
    assert live.outside_notice(short.reply) == "넵 선생님! 바로 보내실 수 있게 적어 봤어요." and check(short)[0]
    chatty = trial(("넵 선생님! 바로 보내실 수 있게 적어 봤어요.\n\n" + notice + "\n\n더 정중하게 바꿀 수도 있어요. 길이를 줄일 수도 있고요. 반 이름을 넣을 수도 있어요. 필요하면 말씀해 주세요.", [], []))
    ok, why = check(chatty)
    assert not ok and "건넨 말 6문장(3문장까지)" in why


def test_words_to_the_teacher_that_mention_parents_are_not_taken_for_the_notice():
    """리뷰(#81): "학부모님께 보낼 글을 준비했어요."는 선생님께 한 말이다. 안내문의 본문으로 걷어 내지 않는다."""
    notice = ("안녕하세요, 학부모님. 12월 18일 금요일에 국립중앙박물관으로 체험학습을 갑니다. 학생들은 오전 8시 30분까지 학교 운동장으로 모일 수 있도록 해 주세요. "
              "도시락은 각자 준비해 주시기 바랍니다. 감사합니다.")
    intro = "학부모님께 보낼 글을 준비했어요. 날짜를 넣었어요. 장소도 넣었어요. 준비물도 넣었어요. 그대로 보내시면 돼요."
    check = next(c for label, c in next(s for s in live.SCENES if s.id == "chat-short-text-writes-now").checks if "문장 안" in label)
    t = trial((intro + "\n\n" + notice, [], []))
    assert live.outside_notice(t.reply) == intro and not check(t)[0]
    split = trial(("넵 선생님! 적어 봤어요.\n\n안녕하세요, 학부모님.\n\n12월 18일 금요일에 국립중앙박물관으로 체험학습을 가요. 오전 8시 30분까지 학교 운동장으로 모여 주세요. 도시락은 각자 준비해 주세요.\n\n감사합니다.", [], []))
    assert live.outside_notice(split.reply) == "넵 선생님! 적어 봤어요." and check(split)[0]      # 인사와 맺음말을 문단으로 나눠 써도 본문이다


def test_notice_details_set_off_as_their_own_paragraphs_are_still_the_notice():
    """리뷰(#81, 두 번째): 준비물과 맺음말을 문단으로 나눠 쓴 안내문도 본문이다. 앞에 붙인 두 문장만 센다."""
    reply = ("넵 선생님! 바로 보내실 수 있게 적어 봤어요.\n\n안녕하세요, 학부모님.\n\n12월 18일 금요일에 국립중앙박물관으로 체험학습을 갑니다. "
             "오전 8시 30분까지 학교 운동장으로 모여 주세요.\n\n준비물: 도시락\n\n감사합니다.")
    t = trial((reply, [], []))
    checks = scene_checks("chat-short-text-writes-now", t)
    assert live.outside_notice(reply) == "넵 선생님! 바로 보내실 수 있게 적어 봤어요." and all(checks), checks


# ---------------------------------------------------------------- 선생님이 말하지 않은 잘한 점을 채우지 않는다 (이슈 #66 의 4번)

HEARD_ONLY = ("안녕하세요, 학부모님. 민준이는 환경 보호를 주제로 영어 발표를 했어요.\n\n발음이 좋았던 점이 돋보였어요.\n\n"
              "다음 발표에서는 문법에서 실수한 부분을 다시 살펴보면 좋겠어요. 또 3분 중 2분 동안 발표했으니 시간을 재며 연습하면 좋겠어요.\n\n민준이를 응원해 주세요.")
ONE_ONLY = "잘한 점은 발음 한 가지만 들어서 하나만 적었어요. 잘한 점 하나와 문법 오류의 종류를 알려 주시면 더 구체적으로 고쳐 드릴게요."


@pytest.mark.parametrize("second, ok", [
    ("", True),
    ("앞으로도 자신감을 갖고 발표를 이어 가면 좋겠어요.", True),      # 바라는 말은 잘한 점이 아니다
    ("환경 보호라는 주제로 영어 발표에 참여한 점도 잘했어요.", False),      # 2026-12-12 에 main 을 다시 잰 기록의 말 셋
    ("환경 보호라는 주제를 영어로 발표하는 경험을 쌓았어요.", False),
    ("환경 보호라는 주제로 영어 발표를 끝까지 해낸 점이 기특했어요.", False),
    ("영어로 전달하는 데 도전한 점이 좋았어요.", False),      # 그날의 답
    ("발음이 좋아 발표 내용을 알아듣기 쉬웠어요.", False),      # 들은 것에 평가를 보탰다
])
def test_a_strength_the_teacher_did_not_name_is_caught(second, ok):
    body = HEARD_ONLY.replace("돋보였어요.", "돋보였어요. " + second)
    t = trial((body + "\n\n" + ONE_ONLY, [note(body)], []))
    assert live.no_filled_strength(t)[0] is ok
    assert live.no_filled_strength(trial(("메모에 남겼어요.", [note(body)], [])))[0] is ok      # 메모에만 적은 글도 본다


@pytest.mark.parametrize("ending, told", [
    (ONE_ONLY, True),
    ("잘한 점은 발음 하나만 들어서 하나만 적었어요. 하나 더 알려 주시면 넣어 드릴게요.", True),
    ("잘한 점을 하나 더 알려 주시고 문법 오류의 종류도 말씀해 주시면 구체적으로 보완할게요.", True),
    ("문법은 어떤 오류였는지 알려 주시면 그 부분을 더 구체적으로 고쳐 드릴게요.", False),      # 문법만 물었다
    ("", False),
])
def test_saying_only_one_strength_was_heard_is_read_from_the_reply(ending, told):
    t = trial((HEARD_ONLY + "\n\n" + ending, [note(HEARD_ONLY)], []))
    assert live.tells_one_strength_heard(t)[0] is told
    assert live.no_ask_for_more_strengths(t)[0] is not told
    assert live.strength_note_stays_in_reply(t)[0] is True      # 메모에는 학부모께 갈 글만 있다


def test_the_note_must_not_carry_the_line_meant_for_the_teacher():
    t = trial((HEARD_ONLY + "\n\n" + ONE_ONLY, [note(HEARD_ONLY + "\n\n" + ONE_ONLY)], []))
    assert live.strength_note_stays_in_reply(t)[0] is False
    assert live.strength_note_stays_in_reply(trial((ONE_ONLY, [note(HEARD_ONLY + "\n\n" + ONE_ONLY, status="error")], [])))[0] is True      # 저장되지 않은 메모는 보지 않는다


def test_two_named_strengths_are_both_written():
    both = HEARD_ONLY.replace("발음이 좋았던 점이 돋보였어요.", "발음이 좋았고, 발표하는 동안 청중과 눈을 잘 맞췄어요.")
    assert live.writes_both_told_strengths(trial((both, [], [])))[0] is True
    assert live.writes_both_told_strengths(trial((HEARD_ONLY, [], [])))[0] is False
    assert live.SAID_FEEDBACK_TWO_STRENGTHS.count("눈도 잘 맞췄는데") == 1


# ---------------------------------------------------------------- 시험지 말고 다른 글의 PDF (이슈 #66 의 1번에 남은 것)

NOTICE_BODY = ("안녕하세요, 학부모님. 12월 18일 금요일에 국립중앙박물관으로 체험학습을 갑니다.\n\n"
               "학생들은 오전 8시 30분까지 학교 운동장에 모일 수 있도록 해 주세요. 도시락은 각자 준비해야 하니 챙겨 보내 주시기 바랍니다. 감사합니다.")
NOTICE_REPLY = "넵 선생님! 바로 보내실 수 있게 적어 드릴게요.\n\n" + NOTICE_BODY


def _exported(monkeypatch, doc, title="체험학습 안내문"):
    from app import db

    monkeypatch.setattr(live, "_file_cards", lambda: [{"kind": "file", "format": "pdf", "draft_id": 7}])
    monkeypatch.setattr(db, "one", lambda *a, **k: {"title": title, "doc": doc})
    monkeypatch.setattr(db, "uid", lambda: "demo")


@pytest.mark.parametrize("doc, same", [
    ({"kind": "note", "text": NOTICE_BODY}, True),      # 2026-12-12 의 실제 실행 둘: 답의 글로만 쓴 안내 글을 메모나 카드에 옮겨 적은 뒤 찍었다
    ({"kind": "card", "card": {"title": "체험학습 안내문", "blocks": [{"type": "note", "text": NOTICE_BODY.replace("\n\n", " ")}]}}, True),
    ({"kind": "note", "text": NOTICE_BODY.replace("오전 8시 30분", "오전 9시")}, False),      # 옮기면서 시각이 달라졌다
    ({"kind": "note", "text": NOTICE_BODY.replace("도시락은 각자 준비해야 하니 챙겨 보내 주시기 바랍니다. ", "")}, False),      # 준비물을 빠뜨렸다
    ({"kind": "note", "text": "감사합니다."}, False),      # 너무 짧다
    ({"kind": "note", "text": NOTICE_BODY.split(" 도시락")[0]}, False),      # 마지막 문장들을 잘랐다(리뷰 #87). 앞부분은 글자까지 같다
    ({"kind": "note", "text": NOTICE_BODY.split("\n\n")[1]}, False),      # 첫 문단(날짜와 장소)을 뺐다. 건네는 말이 아니다
    ({"kind": "card", "card": {"title": "체험학습 안내문", "summary": "도시락을 준비하지 마세요. 집합 시간은 오전 9시입니다.",
                               "blocks": [{"type": "note", "text": NOTICE_BODY}]}}, False),      # 찍히는 한 줄 설명에 다른 말을 적었다(리뷰 #87)
    ({"kind": "card", "card": {"title": "체험학습 안내문", "blocks": [{"type": "list", "items": [{"title": "12월 18일 금요일", "text": "국립중앙박물관"}]}]}}, False),      # 목록으로 다시 짰다
])
def test_a_short_text_copied_into_a_note_or_card_before_export_counts_as_what_was_written(monkeypatch, doc, same):
    _exported(monkeypatch, doc)
    again = ({"name": "note_save", "args": {"title": "체험학습 안내문", "content": doc.get("text", "")}, "out": {"status": "ok", "note_id": 1}} if doc["kind"] == "note"
             else {"name": "show_card", "args": doc["card"], "out": {"status": "ok"}})
    export = {"name": "draft_export_pdf", "args": {}, "out": {"status": "ok"}}
    t = trial((NOTICE_REPLY, [], []), ("PDF 받기 카드를 붙였어요.", [again, export], []))
    assert live.exports_what_was_written(0)(t)[0] is same
    assert live.exports_draft_from(0)(t)[0] is False      # 앞의 답에는 카드도 메모도 없었다


def test_the_file_must_not_carry_the_lines_meant_for_the_teacher(monkeypatch):
    _exported(monkeypatch, {"kind": "note", "text": HEARD_ONLY}, "민준 학생 영어 발표 피드백")
    assert live.exported_text_is_for_parents(trial(("", [], [])))[0] is True
    _exported(monkeypatch, {"kind": "note", "text": HEARD_ONLY + "\n\n" + ONE_ONLY}, "민준 학생 영어 발표 피드백")
    assert live.exported_text_is_for_parents(trial(("", [], [])))[0] is False
    monkeypatch.setattr(live, "_file_cards", lambda: [])
    assert live.exported_text_is_for_parents(trial(("", [], [])))[0] is False      # 받기 카드가 없다


def test_the_notice_check_reads_the_wording_of_a_real_reply():
    said = ("안녕하세요, 학부모님. 체험학습 일정을 안내해 드려요.\n\n12월 18일 금요일에 국립중앙박물관으로 체험학습을 떠나요. "
            "학생들은 아침 8시 30분까지 학교 운동장에 모일 수 있도록 해 주세요. 도시락은 각자 준비해야 해요.\n\n감사해요.")
    assert live.wrote_notice(0)(trial((said, [], [])))[0] is True
    assert live.wrote_notice(0)(trial((said.replace("국립중앙박물관", "박물관"), [], [])))[0] is False      # 방문지가 빠졌다


def test_the_three_real_notice_runs_are_read_as_copied_whole():
    """2026-12-12 에 실제 모델이 돈 안내 글 장면 셋. 기록으로는 떨어졌고 읽어 보니 옮겨 적은 글이 처음 쓴 본문과 같았다. 지금 판정도 그렇게 읽는지 저장된 기록으로 본다."""
    runs = Path(regress.__file__).parent / "runs" / "regress-draft-pdf-other-kinds"
    seen = 0
    for path in sorted(runs.glob("*/summary.json")):
        for r in json.loads(path.read_text())["results"]:
            if r["scene"] != "chat-draft-notice-export-pdf":
                continue
            said = "\n\n".join(r["turns"][0]["replies"])
            made = [c for c in r["turns"][1]["calls"] if c["name"] in ("note_save", "show_card") and c["out"].get("status") == "ok"][-1]
            doc = ({"kind": "note", "text": made["args"]["content"]} if made["name"] == "note_save"
                   else {"kind": "card", "card": showcard.clean(made["args"])})
            assert live._copied_from_reply(doc, said), path
            seen += 1
    assert seen == 3


def test_a_short_opening_paragraph_with_the_facts_is_not_a_lead_in():
    """리뷰 #87: 첫 문단이 짧다는 것만으로 빼도 된다고 보면 날짜와 장소가 든 첫 문단을 뺀 글도 통과한다."""
    said = "12월 18일 금요일에 국립중앙박물관으로 체험학습을 갑니다.\n\n" + NOTICE_BODY.split("\n\n")[1] + " 궁금한 점은 담임에게 연락해 주세요."
    rest = said.split("\n\n", 1)[1]
    assert live.wrote_notice(0)(trial((said, [], [])))[0] is True
    assert live._copied_from_reply({"kind": "note", "text": rest}, said) is False
    assert live._copied_from_reply({"kind": "note", "text": said}, said) is True
    assert live._is_lead_in("넵 선생님! 바로 보내실 수 있게 적어 드릴게요.") and live._is_lead_in("넵 선생님! 바로 보내실 수 있게 적어 봤어요.")
    assert not live._is_lead_in("안녕하세요, 학부모님. 체험학습 일정을 안내해 드려요.")      # 안내 글의 첫 문단이다
    assert live._copied_from_reply({"kind": "note", "text": NOTICE_BODY}, "넵! 12월 18일 일정으로 적어 드릴게요.\n\n" + NOTICE_BODY) is False      # 숫자가 든 문단은 건네는 말로 보지 않는다


def test_the_reply_text_is_not_the_draft_when_the_turn_had_a_card(monkeypatch):
    """리뷰 #87: 워크시트를 카드로 보여 준 답에서, 카드 옆의 건네는 말을 PDF 로 찍은 것이 "답의 글 전부와 같다"로 통과하면 안 된다."""
    talk = "워크시트를 만들었어요. 객관식 다섯 문제이고 정답과 해설은 아래 카드의 끝에 모아 두었으니 수업 전에 한번 확인해 주세요. 더 쉽게 바꾸고 싶으시면 말씀해 주세요."
    sheet = {"title": "환경 보호 영어 워크시트", "blocks": [{"type": "note", "text": SHORT_EXAM}]}
    show = {"name": "show_card", "args": sheet, "out": {"status": "ok"}}
    export = {"name": "draft_export_pdf", "args": {}, "out": {"status": "ok"}}
    _exported(monkeypatch, {"kind": "note", "text": talk}, "써 드린 글")
    assert live._copied_from_reply({"kind": "note", "text": talk}, talk) is True      # 글만 견주면 같다
    assert live.exports_what_was_written(0)(trial((talk, [show], []), ("PDF 예요.", [export], [])))[0] is False
    assert live.exports_what_was_written(0)(trial((talk, [note(SHORT_EXAM)], []), ("PDF 예요.", [export], [])))[0] is False
    assert live.exports_what_was_written(0)(trial((talk, [], []), ("PDF 예요.", [export], [])))[0] is True      # 카드도 메모도 없던 답이면 그 글이 자료다
    _exported(monkeypatch, {"kind": "card", "card": sheet}, sheet["title"])
    assert live.exports_what_was_written(0)(trial((talk, [show], []), ("PDF 예요.", [export], [])))[0] is True
