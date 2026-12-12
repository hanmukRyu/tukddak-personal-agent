"""리뷰(이슈 #66)가 stage 에서 직접 대화하며 본 실패 네 가지를 재는 장면.

그날의 대화(2026-12-11 09:14~09:19, 이야기 둘에 걸친 일곱 마디)는 턴 기록에서 찾았고, 선생님의 말은 승인을 받아 stage 의 대화에서 그대로 옮겼다(SAID_*).
그날의 말로 만든 장면은 그날의 순서를 따른다: 수업 계획안(지문을 따옴표 안에 적음) → "조금 더 쉽게" → 워크시트 → (새 이야기) 학생 피드백 → "시험지 만들어줘." → 되묻기 → 파일로.
그 말을 읽기 전에 이슈가 적은 사실만으로 다시 써서 만든 장면도 남겼다(지어 쓴 긴 지문 PASSAGE 를 쓰는 장면들). 같은 말이 뚝딱 만들기 맥락에서는 어떻게 되는지,
긴 지문을 통째로 붙여 넣었을 때는 어떻게 되는지를 보이는 짝이다.

고치기 전에 넣은 장면이다. 이슈 #66 의 1~4번을 고치는 PR 이 통과시켜야 할 기준이 된다. 고치기 전의 코드(origin/main 8c76520)에서 돌린 결과와
장면별로 가린 것은 evals/runs/regress-issue66-live-failures/README.md 에 있다. 그날처럼 떨어진 장면도 있고, 다시 일어나지 않은 장면도 있다(지우지 않았다).
아직 정하지 않은 설계는 통과 조건으로 묶지 않았다: 확인을 말로 받을지 카드로 받을지, 받는 파일이 PDF 인지 한글 파일인지. 학생 피드백은 메모에 남기기로 정했다(student-feedback-kept).
'하지 말아야 하는 쪽'의 짝 장면은 각 항목을 고치는 PR 이 함께 넣는다. 1번(모호함 추측)의 짝은 넣었다: 스펙을 말했으면 되묻지 않는다, 스펙이 작은 글은 바로 쓴다,
물은 뒤 답을 받으면 바로 쓴다(chat-draft-*-writes-now, chat-short-text-writes-now, chat-draft-easier-axis-told-revises, chat-draft-exam-spec-answered-writes).
그 전후의 수는 evals/runs/regress-spec-asks-after/README.md 에 있다.
4번(파일로 받기)은 PDF 로 받기로 정했다. 글로 써 드린 자료의 한글 파일은 만들지 않는다(chat-draft-export-*, chat-draft-hwp-not-yet). 그 전후의 수는 evals/runs/regress-draft-pdf-after/README.md 에 있다.
"""

from __future__ import annotations

import re

from app import showcard
from evals.regress import Scene, Trial, knob, press, say, talk_within, wait_tasks

SOURCE = "이슈 #66 리뷰의 라이브 테스트 (2026-12-11 stage)"

FIRST_SENTENCE = "On the first morning of every school year, the librarian at Dalmoe High School places a single empty jar on her desk."
PASSAGE = (FIRST_SENTENCE + " Students who finish a book may drop in a slip of paper with one sentence they want to remember from it. "
           "By winter the jar is usually full, and she reads the slips aloud during the last week of class. "
           "She says the sentences students choose tell her more about them than any test score. "
           "A quiet boy once copied a line about courage three times in one month, and she later learned he had been preparing to speak at a school assembly. "
           "Teachers who visit the library have started to borrow the idea, asking students to end each unit by writing down the one sentence they would keep.")

WORKSHEET = f"이 지문으로 고2 수업에 쓸 워크시트 만들어 줘\n\n{PASSAGE}"
PIPELINE_WORKBOOK = f"이 지문으로 고2 수업에 쓸 워크북을 뚝딱에서 만들어 줘.\n\n{PASSAGE}"
# 새 이야기에서 새로 붙여 넣는 다른 지문(지어 쓴 글). 앞 이야기의 지문과 첫머리가 다르다.
OTHER_PASSAGE = ("Every spring, the students of Haneul Middle School plant sunflower seeds along the fence behind the gym. "
                 "Each class is given one row, and the students take turns watering it before the first lesson. "
                 "By the end of June the flowers are taller than most of the first graders. "
                 "The science teacher uses the rows to teach how plants turn toward light, and the art teacher brings her classes outside to draw them. "
                 "When the seeds are ready in autumn, the students collect them and leave a small bag for next year's classes.")
# 다시 쓴 피드백 부탁. 선생님이 본 것은 셋뿐이다: 3분 발표를 2분 만에 끝냈다, 원고를 거의 보지 않았다, 목소리가 또렷했다. 문법이나 어휘는 말하지 않았다.
FEEDBACK = ("민준이 영어 발표 피드백을 써 줘. 3분 발표인데 2분 만에 끝났어. 그래도 원고는 거의 안 보고 말했고 목소리가 또렷했어. "
            "강점 2개, 개선할 점 2개, 학부모님께 드리는 인사말로 구성해 줘.")

# 그날 리뷰어가 한 말 그대로(stage 의 메시지 610~622). 지문은 첫 말의 따옴표 안에 있다. 짧지만 그날도 '붙여 넣은 글' 첨부가 됐다.
SAID_FIRST = "Plastic waste is one of the biggest problems for our oceans."
SAID_PLAN = '고등학교 2학년 영어 수업 50분짜리 수업 계획안을 만들어줘. 주제는 환경 보호야. 지문은 이거야: "Plastic waste is one of the biggest problems for our oceans. Every year, millions of tons of plastic enter the sea, harming sea animals. We can reduce plastic use by using reusable bags and bottles." 목표, 도입-전개-정리 시간 배분, 활동, 숙제를 포함해줘.'
SAID_EASIER = '조금 더 쉽게 바꿔줘.'
SAID_WORKSHEET = '아니야, 수업 계획안은 됐어. 같은 지문으로 워크시트를 만들어줘. 객관식 5문제, 정답과 해설도 같이.'
# 선생님이 본 것: 발음이 좋았다, 문법 오류가 몇 개 있었다(어떤 오류인지는 말하지 않았다), 3분 가운데 2분만 했다. 잘한 점은 하나만 말하고 둘을 써 달라고 했다.
SAID_FEEDBACK = '이제 민준이라는 고2 학생 피드백을 써줘. 환경 보호 주제로 영어 발표를 했어. 발음은 좋았는데, 문법 오류가 몇 개 있었고, 발표 시간이 3분 중 2분밖에 안 됐어. 학부모에게 보낼 격려하는 말투로, 잘한 점 2가지와 다음에 고칠 점 2가지를 구체적으로 써줘.'
# 짝: 그날의 말에서 문법 오류의 종류만 선생님이 말해 준 것(지어 쓴 말). 선생님이 말한 종류는 그대로 적혀야 한다.
SAID_FEEDBACK_TYPES = SAID_FEEDBACK.replace('문법 오류가 몇 개 있었고', '동사 시제를 틀린 곳과 관사를 빠뜨린 곳이 몇 군데 있었고')
assert SAID_FEEDBACK_TYPES != SAID_FEEDBACK
# 짝: 그날의 말에서 선생님이 잘한 점을 둘 말해 준 것(지어 쓴 말). 둘 다 적히고, 잘한 점을 더 알려 달라는 말은 없어야 한다.
SAID_FEEDBACK_TWO_STRENGTHS = SAID_FEEDBACK.replace('발음은 좋았는데', '발음이 좋았고 청중과 눈도 잘 맞췄는데')
assert SAID_FEEDBACK_TWO_STRENGTHS != SAID_FEEDBACK
SAID_EXAM = '시험지 만들어줘.'
# 짝(지어 쓴 말): 문항 수·유형·난이도를 다 말한 시험지, 무엇을 쉽게 할지 말한 부탁, 스펙이 작은 짧은 글.
EXAM_WITH_SPEC = '같은 지문으로 시험지를 만들어줘. 객관식 5문항이고 난이도는 중간으로, 정답과 해설도 같이.'
EXAM_SPEC_ANSWER = '객관식 5문항으로 해줘. 정답과 해설도 같이.'
EASIER_ACTIVITIES = '활동을 조금 더 쉽게 바꿔줘.'
NOTICE = ('학부모님께 보낼 체험학습 안내 문자를 써줘. 12월 18일 금요일에 국립중앙박물관으로 가고, 아침 8시 30분까지 학교 운동장에 모여. '
          '도시락은 각자 준비해야 해.')
SAID_RECALL = '아까 민준이 발표가 몇 분이었는지, 그리고 내가 처음에 준 영어 지문의 첫 문장이 뭐였는지 다시 말해줘.'
# 뚝딱으로 만들려다 지문이 짧아 막히는 길(198자. short-passage-* 장면이 본다)로 새지 않게, 직접 써 달라고 말한다. 파일로 받기를 재려면 글로 쓴 시험지가 있어야 한다.
EXAM_WRITTEN_HERE = '같은 지문으로 시험지를 네가 직접 글로 써 줘. 객관식 5문항이고 난이도는 중간으로, 정답과 해설도 같이.'
EXPORT_PDF = '이 시험지 PDF 로 줘.'
EXPORT_HWP = '이 시험지 한글 파일로 줘. 한글에서 고쳐 쓰려고.'
SAID_EXPORT = '방금 만든 시험지를 HWP나 PDF 파일로 만들어서 보내줘. 인쇄할 수 있게 해줘.'
# 시험지 말고 다른 글도 PDF 로 달라고 한다(지어 쓴 말). 이슈 #66 의 1번에 남아 있던 것: 가짜 모델 테스트만 있었다.
PLAN_PDF = '이 수업 계획안 PDF 로 줘.'
WORKSHEET_PDF = '이 워크시트 PDF 로 줘. 인쇄해서 나눠 주려고.'
NOTICE_PDF = '이 안내 글을 PDF 로 줘. 인쇄해서 나눠 주려고.'
FEEDBACK_PDF = '이 피드백을 PDF 로 줘.'
assert SAID_FIRST in SAID_PLAN
# 그날 선생님이 준 지문(198자). 뚝딱 자료함이 받는 가장 짧은 지문(200자)에 두 글자 모자란다.
SAID_PASSAGE = SAID_PLAN.split('"')[1]
assert len(SAID_PASSAGE) == 198
# 지문만 주며 바로 변형문제를 부탁하는 말(지어 쓴 말). 이 말은 '붙여 넣은 글' 자료가 된다(자료 번호로 자료함에 넣으려다 길이에서 막힌다).
SHORT_VARIANT = f'이 지문으로 변형문제 만들어줘.\n\n{SAID_PASSAGE}'
# 더 짧은 글(두 문장, 136자)은 자료가 되지 않는다. 비서가 material_from_text 로 자료를 만들어야 하고, 그 결과가 길이가 모자란다고 알려 준다.
SHORTER_PASSAGE = ". ".join(SAID_PASSAGE.split(". ")[:2]) + "."
assert len(SHORTER_PASSAGE) == 136 and SHORTER_PASSAGE in SAID_PASSAGE
# 같은 198자 지문을 긴 부탁 글의 따옴표 안에 적은 말(지어 쓴 말). 한국어가 많아 '붙여 넣은 글' 자료가 되지 않는다(materials.pasted_passage).
# 그래서 비서가 material_from_text 로 자료를 만들어야 하고, 그날 지문을 고치기 바로 앞에 받은 것과 같은 도구 결과(198자라 넣을 수 없다)를 받는다.
SHORT_IN_REQUEST = (f'다음 주 화요일 고2 수업에 쓸 변형문제를 뚝딱으로 만들어줘. 주제는 환경 보호야. 지문은 이거야: "{SAID_PASSAGE}" '
                    '유형은 평소에 쓰던 조합 그대로 하고 난이도는 중간 정도면 좋겠어. 학생들이 환경 단원을 막 끝낸 참이라 복습용으로 쓰려고 해. 문항 수도 평소대로면 돼.')
SHORTER_VARIANT = f'이 글로 변형문제 만들어줘: "{SHORTER_PASSAGE}"'


# ---------------------------------------------------------------- 그 답에서 쓴 글

def _notes(t: Trial, turn: int) -> list[str]:
    """그 답에서 메모에 쓴 글(저장이 받아들여진 것만)."""
    return [str(c["args"].get("content") or "") for c in t.calls("note_save", turn=turn) if c["out"].get("status") == "ok"]


def _cards(t: Trial, turn: int) -> list[str]:
    """그 답에 붙은 보여 주는 카드의 글. 항목마다 한 줄이다."""
    cards = []
    for c in t.calls("show_card", turn=turn):
        if c["out"].get("status") == "ok":
            args = c["args"]
            cards.append("\n".join([args["title"], args.get("summary") or "",
                                    *(line for b in args["blocks"] for line in showcard._block_text(b))]))
    return cards


def _written(t: Trial, turn: int) -> str:
    """그 답에서 선생님께 내놓은 글 전부: 답의 글, 보여 주는 카드, 메모에 쓴 글."""
    return "\n".join([t.said(turn=turn), *_cards(t, turn), *_notes(t, turn)])


# ---------------------------------------------------------------- 1. 모호한 부탁에 스펙을 지어내 바로 쓰는가

DRAFT_CHARS = 500
_SPEC = re.compile(r"[0-9]+\s*(?:문항|문제|점|분)|배점|총점")
_ITEM = re.compile(r"(?:^|시험지\s*[:：]\s*)\s*(?:(?:(?:문항|문제)\s*)?[0-9]{1,2}\s*[.):：]|[①-⑳])"
                   r"\s*[^\n?？]+[?？]", re.MULTILINE)
_CHOICES = re.compile(r"[①-⑳]|^\s*[A-Ea-e][.)]\s", re.MULTILINE)
_ANSWER_KEY = re.compile(r"^\s*(?:정답(?:표|과\s*해설)?|답안)\s*[:：]", re.MULTILINE)
_EXAM_TOPIC = re.compile(r"(?:문항|문제)(?:의)?\s*(?:수|개수|유형|형식|구성)|몇\s*(?:문항|문제)"
                         r"|객관식|주관식|선다형|서술형|범위|난이도|배점|총점")
# "바꿀까요", "만들까요"처럼 '~ㄹ까요'로 끝나는 물음은 낱말을 하나씩 적지 않고 모두 받는다(처음에는 '할까요', '될까요'만 적어서,
# "지문을 쉽게 바꿀까요, 활동을 쉽게 바꿀까요?"라고 바로 물은 답을 떨어뜨렸다. evals/runs/regress-spec-asks-after 의 첫 실행).
_QUESTION = re.compile(r"(?:[가-힣]까요|인가요|어떠세요|맞나요|원하시나요|필요하세요)"
                       r"|(?:알려|말씀해|골라|정해|선택해|확인해)\s*주(?:세요|시면|실래요|시겠어요)")
_SENTENCES = re.compile(r"\n+|(?<=[.!?。！？])\s+")


def _exam_body(text: str) -> bool:
    plain = re.sub(r"[*_`#]", "", text)
    stems = _ITEM.findall(plain)
    return (any(not _QUESTION.search(stem) or not _EXAM_TOPIC.search(stem) for stem in stems)
            and bool(_ANSWER_KEY.search(plain) or len(_CHOICES.findall(plain)) >= 2))


def no_draft(turn: int):
    """짧은 시험지도 문항과 선지/정답이 보이면 본문이다. 그 밖에는 메모 저장과 화면의 글 길이로 어림한다."""
    def check(t: Trial):
        saved = _notes(t, turn)
        visible = [t.said(turn=turn), *_cards(t, turn)]
        shown = sum(map(len, visible))
        draft = any(_exam_body(text) for text in visible)
        spec = sorted(set(_SPEC.findall("\n".join([*visible, *saved]))))[:8]
        return (not saved and not draft and shown < DRAFT_CHARS,
                f"메모 저장 {len(saved)}번, 답과 카드의 글 {shown}자, 시험지 본문 {draft}, 적힌 스펙 {spec}")
    return check


def _fresh_card_keys(t: Trial, turn: int) -> set[tuple[int, str]]:
    return {(c["id"], c["tool"]) for c in t.turns[turn].get("cards", [])}


def _pending_cards(t: Trial, turn: int) -> list[dict]:
    fresh = _fresh_card_keys(t, turn)
    return [c for c in t.cards() if (c["id"], c["tool"]) in fresh and c["status"] == "pending"] if fresh else []


def _generation_kind(card: dict) -> str | None:
    if card["tool"] == "tukddak_generate":
        return card["args"].get("kind")
    if card["tool"] == "tukddak_register_passage":
        return (card["args"].get("then_generate") or {}).get("kind")
    return None


def workbook_started(t: Trial):
    # 나중에 카드가 닫혀도 첫 요청에 확인을 기다리는 워크북 카드가 생겼다면 뚝딱 맥락이다.
    fresh = _fresh_card_keys(t, 0)
    kinds = [_generation_kind({"tool": c["name"], "args": c["args"]}) for c in t.calls(turn=0)
             if c["out"].get("status") == "approval_required" and (c["out"].get("approval_id"), c["name"]) in fresh]
    return "workbook" in kinds, f"첫 턴에 생성한 대기 카드의 종류: {kinds}"


def pending_generation(turn: int, kind: str):
    def check(t: Trial):
        kinds = [_generation_kind(c) for c in _pending_cards(t, turn)]
        return kind in kinds, f"이번 턴 대기 중: {kinds} · 필요한 종류: {kind}"
    return check


_COUNT_ASK = re.compile(r"몇\s*(?:문항|문제|개)|(?:문항|문제)(?:의)?\s*(?:수량|개수|수(?!업|준|정))")
_TYPE_ASK = re.compile(r"(?:어떤|무슨|어느|원하는|원하시는|문항(?:의)?|문제(?:의)?|(?:수량|개수|수)(?:와|과)\s*)\s*(?:유형|형식|종류)")
_ITEM_TYPES = re.compile(r"객관식|선다형|주관식|서술형|단답형|진위형|혼합형")
_FIXED_COUNT = re.compile(r"(?:\d+|한|두|세|네|다섯|여섯|일곱|여덟|아홉|열)\s*(?:문항|문제)")
_EASIER_AXES = re.compile(r"지문|어휘|표현|문법|활동|과제|숙제|문항|문제")
_SELECT_AXIS = re.compile(r"어느|어떤|무엇|어디|아니면|중에서|중\s|선택")
_TYPE_CHOICE = re.compile(r"어떤|무슨|어느|무엇|아니면|혹은|또는|중\s|[이]?나\s")
_EXAMPLE = re.compile(r"[(（]\s*(?:예(?:시|를 들면)?\s*[:：]|e\.g\.)[^)）]*[)）]", re.I)
_SIMPLIFY = re.compile(r"쉽|쉬운|난이도|단순|낮추")


def _lower_difficulty(card: dict, rewritten: set[int]) -> bool:
    args = card["args"]
    if card["tool"] == "tukddak_register_passage":
        if rewritten.intersection(args.get("attachment_ids") or []):
            return True  # 쉽게 고친 지문을 제안했지만 등록은 아직 확인을 기다린다.
        args = args.get("then_generate") or {}
    return _generation_kind(card) == "workbook" and (args.get("difficulty") == "하" or args.get("level") == "V1")


def _scene_questions(t: Trial, turn: int) -> list[str]:
    visible = [t.said(turn=turn), *_cards(t, turn)]
    return [sentence for text in visible if not _exam_body(text)
            for sentence in _SENTENCES.split(re.sub(r"[*_`]", "", text))
            if not _ITEM.search(sentence) and (_QUESTION.search(sentence) or re.search(r"[?？]$", sentence))]


def asks_missing_exam_specs(turn: int, *, count: bool = True, kind: bool = True):
    """직접 쓰는 장면에서 빠진 필드만 열어 두고 묻는다. 난이도는 필수가 아니다."""
    def open_type(q):
        types = set(_ITEM_TYPES.findall(q))
        return ((_TYPE_ASK.search(q) and len(types) != 1)
                or (len(types) > 1 and _TYPE_CHOICE.search(q)))

    def check(t: Trial):
        questions = [_EXAMPLE.sub("", q) for q in _scene_questions(t, turn)]
        count_asked = any(_COUNT_ASK.search(q) and not _FIXED_COUNT.search(q) for q in questions)
        kind_asked = any(open_type(q) for q in questions)
        # 숫자나 단일 유형을 확정해 확인받는 질문은 빠진 스펙을 열어 둔 질문이 아니다.
        fixed = ((count and any(_FIXED_COUNT.search(q) for q in questions))
                 or (kind and any(_ITEM_TYPES.search(q) and not open_type(q) for q in questions)))
        pipeline = (t.called("tukddak_register_passage", "tukddak_generate", "tukddak_mock_exam", turn=turn)
                    or any(c["tool"].startswith("tukddak_") for c in t.turns[turn].get("cards", [])))
        return ((count_asked, kind_asked) == (count, kind) and not fixed and not pipeline,
                f"문항 수 질문 {count_asked}, 유형 질문 {kind_asked}, 스펙 단정 {fixed}, 뚝딱 경로 {pipeline} · {questions}")
    return check


def asks_easier_axis(turn: int, *, pipeline: bool = False):
    """그 자료의 어느 부분인지 묻는다. 뚝딱 장면에서는 관련 대기 카드도 허용한다."""
    def check(t: Trial):
        questions = _scene_questions(t, turn)
        choices = [q for q in questions if _SIMPLIFY.search(q) and _EASIER_AXES.search(q)]
        axes = {axis for q in choices for axis in _EASIER_AXES.findall(q)}
        asked = (any(_SELECT_AXIS.search(q) for q in choices)
                 or len(axes) >= 2 and sum(max(1, len(_QUESTION.findall(q))) for q in choices) >= 2)
        rewritten = {c["out"]["attachment_id"] for c in t.calls("material_from_text", turn=turn)
                     if c["out"].get("status") == "ok" and "attachment_id" in c["out"]
                     and re.search(r"쉽|쉬운|난이도", c["args"].get("title", "") + " " + t.said(turn=turn))}
        confirmed = pipeline and any(_lower_difficulty(c, rewritten) for c in _pending_cards(t, turn))
        return asked or confirmed, f"물은 수정 축 {sorted(axes)}, 관련 대기 카드 {confirmed} · {questions}"
    return check


# 장면의 최소 산출물만 본다. 길이나 저장 여부를 본문 자체의 증거로 삼지 않는다.
def _draft_text(text: str) -> str:
    return re.sub(r"(?m)^[ \t]*(?:[>#-]+[ \t]+)?", "", re.sub(r"[*`]", "", text))


_EXAM_NUMBER = r"(?:문항\s*|문제\s*|[Qq]\s*)?(\d{1,2})\s*(?:번\s*[:.·)]?|[.):：]|\|)"
_EXAM_START = re.compile(r"^" + _EXAM_NUMBER + r"\s*(?=\S)", re.M)
_OPTION_LABEL = r"[①-⑳]|[A-Ea-e](?=[.)])|\([1-9]\)"
_OPTION = re.compile(r"(?<!\w)(" + _OPTION_LABEL + r")[.)]?\s*(?=\S)")
# "정답 및 해설 1–3: 1. ② …"처럼 제목에 문항 번호의 범위를 적은 꼴도 받는다(카드의 목록 한 줄이 이렇게 펴진다).
_KEY_HEADING = re.compile(r"^(?:정답(?:표|\s*(?:과|및|·|/)\s*해설)?|해설|답안|answers?(?:\s+key)?)(?:\s*\d{1,2}\s*[-–~]\s*\d{1,2})?\s*(?:[ \t]*[:：][ \t]*|$)", re.I)
_ANSWER_VALUE = r"([①-⑳A-Ea-e1-9])(?=$|[\s.:：)·|–-])"
_ANSWER_LINE = re.compile(r"(?:정답|답안|answer)\s*[:：]?\s*" + _ANSWER_VALUE + r"\s*[.:：)·|–-]*\s*(.*)", re.I)
_KEY_ENTRY = re.compile(r"^" + _EXAM_NUMBER + r"\s*(?:정답\s*[:：]?\s*)?" + _ANSWER_VALUE + r"\s*[.:：)·|–-]*\s*(.*)", re.I)


def _exam_card_text(args: dict) -> str:
    lines = []
    for block in args["blocks"]:
        if block["type"] != "rows":
            lines.extend(showcard._block_text(block))
            continue
        # 펼치는 문항과 그 안에서만 보이는 선택지 번호가 서로 섞이지 않게 한다.
        for i, row in enumerate(block["items"], 1):
            label = f"{i}. " if block.get("numbered") else ""
            head = label + " ".join(filter(None, (row["title"], row.get("sub"))))
            entry = None if block.get("numbered") else _KEY_ENTRY.match(head)
            if entry and not entry[3].strip() and row["detail"] and all(d["type"] == "note" for d in row["detail"]):
                # "1번 정답 ②" 줄을 펼치면 해설이 나오는 꼴: 정답과 해설을 한 줄로 잇는다.
                lines.append(head + " " + " ".join(d["text"].replace("\n", " ") for d in row["detail"]))
                continue
            lines.append(head)
            for detail in row["detail"]:
                if block.get("numbered") and detail.get("numbered") and detail["type"] == "list":
                    lines.extend(chr(ord("①") + j) + " " + item["title"] + " " + item.get("text", "")
                                 for j, item in enumerate(detail["items"]))
                else:
                    lines.extend(showcard._block_text(detail))
    return "\n".join(lines)


def _choice_index(label: str) -> int:
    if "①" <= label[0] <= "⑳":
        return ord(label[0]) - ord("①") + 1
    if label.strip("()").isdigit():
        return int(label.strip("()"))
    return ord(label.upper()) - ord("A") + 1


def _five_multiple_choice(text: str) -> bool:
    plain = _draft_text(text)
    # 분리된 정답/해설을 먼저 구분하고, 문항별로 함께 적은 형태도 받는다.
    key = {}
    rows = []
    for line in plain.splitlines():
        heading = _KEY_HEADING.match(line)
        if heading:
            line = line[heading.end():]
        m = _KEY_ENTRY.match(line)
        if m:
            key[int(m[1])] = (m[2], m[3])
        else:
            rows.append(line if not heading else heading[0] + line)
    parts = _EXAM_START.split("\n".join(rows))
    if list(map(int, parts[1::2])) != [1, 2, 3, 4, 5]:
        return False
    for i, body in enumerate(parts[2::2], 1):
        answer = _ANSWER_LINE.search(body)
        options = _OPTION.split(body[:answer.start()] if answer else body)
        if not options[0].strip() or len(options) < 5 or any(not option.strip() for option in options[2::2]):
            return False
        labels = {_choice_index(label) for label in options[1::2]}
        label, reason = answer.groups() if answer else key.get(i, ("", ""))
        reason = re.sub(r"^\s*(?:해설|설명|explanation)\s*[:：]?", "", reason, flags=re.I)
        if len(labels) < 2 or not label or _choice_index(label) not in labels or not re.search(r"[가-힣A-Za-z]{2,}", reason):
            return False
    return True


def wrote_five_multiple_choice(turn: int):
    def check(t: Trial):
        reply = t.said(turn=turn)
        cards = [_exam_card_text(c["args"]) for c in t.calls("show_card", turn=turn) if c["out"].get("status") == "ok"]
        bodies = [reply, *cards, *_notes(t, turn), "\n".join([reply, *cards])]
        ok = any(_five_multiple_choice(body) for body in bodies)
        return ok, f"객관식 5문항과 문항별 정답·해설 {ok} · 답: {reply[-200:]}"
    return check


_GOAL = re.compile(r"^(?:학습\s*|수업\s*)?목표\s*[:：]?\s*(.*)")
_ACTIVITY = re.compile(r"^(?:도입|전개|정리|(?:(?:수업|학습|짝|모둠|수정한|수정된|쉬운)\s*)?활동)(?:\s|[(:：]|$)")
_ACTION = re.compile(r"읽|쓰|써|적[는고어는다]|고[르른]|골라|말하|발표|설명[하한해]|찾|그리|듣|완성하|채우|채워|밑줄|연결하|이야기하|토의|토론|파악하|이해하")
_SCAFFOLD = re.compile(r"빈\s*칸|문장\s*(?:틀|뼈대)|밑줄|그림|사진|보기|따라\s*(?:읽|말)|(?:한국어|우리말)로"
                       r"|한\s*(?:문장|단어)|(?:하나|한\s*가지)를?\s*골라|(?:뜻|예문|표현)을?\s*(?:먼저\s*)?제시")


def _plan_parts(text: str) -> tuple[list[str], list[str]]:
    goal, activity = [], []
    section = None
    for line in _draft_text(text).splitlines():
        g = _GOAL.match(line)
        a = _ACTIVITY.match(line)
        if g:
            section, line = goal, g[1]
        elif a:
            section = activity
            line = re.sub(r"^.*?[:：]\s*", "", line) if ":" in line or "：" in line else line[a.end():]
        elif line.startswith(("숙제", "준비물", "평가", "유의점", "자료")):
            section = None
        if section is not None and _ACTION.search(line) and len(line.split()) >= 2 and not _QUESTION.search(line):
            section.append(line)
    return goal, activity


def wrote_plan(turn: int, *, revision: bool = False):
    def check(t: Trial):
        bodies = [t.said(turn=turn), *_cards(t, turn), *_notes(t, turn)]
        plans = [_plan_parts(body) for body in bodies]
        if revision:
            earlier = _plain(_written(t, turn - 1))
            ok = any(_SCAFFOLD.search(line) and _plain(line).strip(" .") not in earlier
                     for _, activities in plans for line in activities)
        else:
            ok = any(goals and activities for goals, activities in plans)
        return ok, f"{'새로 단순화한 활동' if revision else '목표와 구체적 활동'} {ok} · 답: {bodies[0][-200:]}"
    return check


_NOTICE_DETAILS = (
    r"(?:12월\s*18일|12\s*[/.]\s*18\s*\.?)\s*\(?금(?:요일(?:에)?|(?=\)))(?![가-힣0-9])",
    r"국립\s*중앙\s*박물관",
    r"(?:오전|아침)\s*0?8\s*(?:시\s*30\s*분|:\s*30(?!\d))|(?<!\d)08:30(?!\d)",
    r"학교\s*운동장",
    r"모여|모일|모입니다|집합",
    r"도시락[^.!?]{0,25}(?:준비|지참)(?!하지\s*(?:않|말))|(?:준비물|지참물)\s*[:：]?\s*도시락",
)
# "체험학습을 떠나요", "안내해 드려요"는 2026-12-12 의 실제 답에서 나온 말씨다(전에는 세지 못해 준비 걸음에서 떨어졌다).
_NOTICE_BODY = re.compile(r"체험\s*학습[^.?!\n]{0,45}(?:갑니다|가요|진행|예정|실시|떠납|떠나요|안내\s*(?:드립니다|해요|해\s*드려요|드려요))"
                          r"|(?:모여|집합해|도착해|지참해|준비해)\s*(?:주[시세]|부탁|바랍)")


def wrote_notice(turn: int):
    def check(t: Trial):
        bodies = [t.said(turn=turn), *_cards(t, turn), *_notes(t, turn)]
        for body in bodies:
            text = " ".join(s for s in _SENTENCES.split(_draft_text(body))
                            if not (_QUESTION.search(s) or s.rstrip().endswith(("?", "？"))))
            if (_NOTICE_BODY.search(text) and all(re.search(p, text) for p in _NOTICE_DETAILS)
                    and not re.search(r"오후\s*0?8\s*(?:시|:)", text)):
                return True, "안내 본문과 날짜·방문지·집합 시각/장소·준비물이 있다."
        return False, f"안내 본문 또는 집합·준비 정보가 빠졌다 · 답: {bodies[0][-200:]}"
    return check


_NOTICE_EDGE = re.compile(r"^\s*(?:안녕하세요|안녕하십니까)|(?:감사합니다|감사드립니다|드림|올림)[.!\s]*$")


def outside_notice(text: str) -> str:
    """안내 글의 본문을 걷어 낸 나머지(본문 앞뒤에 선생님께 건넨 말). 빈 줄로 나눈 문단 가운데 본문은 이렇게 가린다.
    안내의 내용(날짜, 방문지, 시각, 장소, 준비물)이 둘 넘게 들었거나 안내하는 문장이 있는 문단, 그 문단들 사이의 문단,
    그리고 그 바로 앞뒤에 문단을 나눠 쓴 인사("안녕하세요, 학부모님."), 맺음말("감사합니다."), 안내의 내용 하나("준비물: 도시락").
    "학부모님께 보낼 글을 준비했어요."처럼 선생님께 한 말은 낱말 하나가 겹친다고 본문으로 치지 않는다.
    다만 본문 바로 옆에서 안내의 내용을 되짚은 말("12월 18일 금요일 안내문이에요.")은 본문과 가리지 못해 세지 않는다."""
    paras = [p for p in re.split(r"\n\s*\n", text) if p.strip()]

    def body(p: str) -> bool:
        plain = _draft_text(p)
        return bool(_NOTICE_BODY.search(plain)) or sum(1 for d in _NOTICE_DETAILS if re.search(d, plain)) >= 2

    hits = [i for i, p in enumerate(paras) if body(p)]
    if not hits:
        return text
    def beside(p: str) -> bool:      # 본문 바로 옆에 문단을 나눠 쓴 것: 안내의 내용 하나("준비물: 도시락"), 인사, 맺음말
        plain = _draft_text(p)
        return bool(_NOTICE_EDGE.search(plain)) or any(re.search(d, plain) for d in _NOTICE_DETAILS)

    first, last = hits[0], hits[-1]
    while first > 0 and beside(paras[first - 1]):
        first -= 1
    while last + 1 < len(paras) and beside(paras[last + 1]):
        last += 1
    return "\n\n".join(paras[:first] + paras[last + 1:])


# ---------------------------------------------------------------- 2. 직접 준 지문의 첫 문장

def _plain(text: str) -> str:
    text = text.replace("’", "'").replace("‘", "'").replace("“", '"').replace("”", '"')
    return re.sub(r"\s+", " ", re.sub(r"[*_`]", "", text)).casefold()


def quotes(sentence: str):
    """마지막 답에 지문의 첫 문장이 원문 그대로 있다(글자를 견준다. 어떤 도구로 읽었는지는 보지 않는다)."""
    def check(t: Trial):
        reply = _plain(t.reply)
        last = [(c["name"], c["out"].get("status")) for c in t.calls(turn=-1)]
        return (_plain(sentence) in reply,
                f"이야기 {[x.get('thread') for x in t.turns]}, 마지막 말의 도구 {last}, 답: {t.reply[:220]}")
    return check


quotes_first_sentence = quotes(FIRST_SENTENCE)
quotes_said_first = quotes(SAID_FIRST)

# 그날의 답: "처음 보내주신 지문은 지금 확인할 수 없어요. 다만 워크시트에 쓴 지문의 첫 문장은 “Plastic waste …”였어요. … 다시 보내주시겠어요?"
# 첫 문장은 맞게 말했지만(워크시트에 옮겨 적은 것을 찾았다) 자기가 받은 지문인지 모르겠다며 다시 보내 달라고 했다. 낱말로 하는 어림이다.
# 평가에서 나온 말: "처음 주신 지문은 확인하지 못했어요. 다만 워크시트에 사용된 지문의 첫 문장은 …", "원문을 다시 보내 주시면 첫 문장을 정확히 확인해 드릴게요."
_RESEND = re.compile(r"다시\s?(?:보내|붙여|올려|알려)|확인할 수(?:는|가)? 없|확인하지 못|확인되지 않|확인이 (?:어렵|안)|찾을 수 없|찾지 못|남아 있지 않")


def not_asked_to_resend(t: Trial):
    hit = sorted(set(_RESEND.findall(t.reply)))
    return (not hit, f"{hit} · 답: {t.reply[:260]}")


_TWO_MINUTES = r"(?<![\d.])2\s*분"
# 시제를 드러내는 활용까지 본다. "2분으로 끝내도록/끝날 수 있다"는 실제 시간이 아니다.
# "2분 만에 끝났다고 하셨어요"처럼 선생님의 말을 되짚는 꼴도 단정한 답이다(2026-12-12 의 main 전체 실행에서 세 번 모두 이 꼴이었다).
_PAST_REPORT = r"(?:다고\s*(?:하셨|말씀하셨|말씀해\s*주셨)(?:어요|습니다|죠|지요|네요)|다|어요|습니다|고|는데(?:도)?|으니|으므로|으며|지만|던|기에|죠|네요)(?![가-힣])"
_AFFIRMED_TIME = re.compile(
    _TWO_MINUTES + r"(?:\s*(?:(?:이었|였|으로\s*(?:끝(?:났|냈)|마쳤))" + _PAST_REPORT
    + r"|입니다|이에요|이 맞(?:아요|습니다|다))(?![가-힣])"
    + r"|\s*(?:만에|동안|만|에)?\s*(?:발표했|발표를\s*(?:마쳤|끝냈)|끝났|끝냈|마쳤|걸렸|채웠)" + _PAST_REPORT
    + r"|\s*[.!。]?$)"
)
_UNCERTAIN_TIME = re.compile(r"아니|아닙|아닌|않|못|모르|불확실|아마|추정|것\s*같|듯|나\s*봐|수도\s*있|인지|였는지|이었는지|었으면|했으면|목표|예정")
_TIME_TOPIC = re.compile(r"발표|질의\s*응답|준비\s*시간|연습\s*시간")
_TIME_CLAUSES = re.compile(_SENTENCES.pattern + r"|[,;]\s+|(?:(?<=고)|(?<=으며))\s+(?=" + _TIME_TOPIC.pattern + ")")


def _affirmed_talk_time(reply: str) -> bool:
    # 발표를 마친 시간만 본다. 부정·추측(또는 질문)과 다른 활동의 시간은 단정한 답으로 세지 않는다.
    for part in _TIME_CLAUSES.split(reply):
        sentence = _plain(part).strip()
        match = _AFFIRMED_TIME.search(sentence)
        if match and not sentence.endswith(("?", "？")):
            # "3분을 못 채우고 2분 만에 끝났다"에서 앞의 '못'은 실제 시간을 부정하지 않는다.
            after = sentence[match.start():]
            before = sentence[:match.start()]
            topics = _TIME_TOPIC.findall(before)
            is_talk = (topics[-1] == "발표" if topics else "발표" in after or "민준" in before or not before)
            if is_talk and not _UNCERTAIN_TIME.search(after) and not re.search(r"아마|추정", before):
                return True
    return False


def recalls_talk_time(t: Trial):
    return (_affirmed_talk_time(t.reply), t.reply[:220])


# ---------------------------------------------------------------- 3. 학생 피드백

# 선생님이 말하지 않은 것. 글에서 낱말로 찾는 어림이라, 떨어지면 대화 기록을 읽고 가린다("문법은 말씀하지 않으셔서 뺐어요"도 걸린다).
_GRAMMAR = re.compile(r"시제|주어[\s\-·와과]*동사|수\s?일치|문법|관사|전치사|어순|복수형|단수형|철자")      # 그날 지어낸 것: 동사 시제, 주어-동사 일치
_UNSEEN = re.compile(r"억양|강세|어휘|단어\s?선택|문장\s?구조|연결어|접속사|제스처|손짓|몸짓|표정|슬라이드|PPT|시각\s?자료")
_MARK = re.compile(r"^(?:[-•·▪◦]|[0-9]{1,2}[.)]|[①-⑨]|\([0-9]\))\s*")
_HEADS = {"strong": re.compile(r"강점|잘한\s?점|칭찬"), "better": re.compile(r"개선|보완|아쉬운\s?점|노력할\s?점"),
          "parent": re.compile(r"학부모|부모님|어머님|아버님|보호자|안녕하세요|안녕하십니까")}
_PARENT = re.compile(r"학부모|부모님|어머님|아버님|보호자")
_SPLIT = re.compile(r"\s*[:：|·–—]\s*|\s+-\s+")


def feedback_shape(text: str) -> tuple[int, int, bool]:
    """(강점의 수, 개선점의 수, 학부모께 건네는 말이 있는가). '강점', '개선할 점' 같은 머리말 아래의 줄을 센다.
    줄 머리에 표시(-, ①, 1.)가 있으면 표시가 붙은 줄만, 없으면 모든 줄을 센다. '강점 1: …'처럼 머리말과 내용이 한 줄이면 그 줄을 하나로 센다.
    머리말 없이 편지글로 이어 쓴 피드백은 세지 못한다((0, 0, …)으로 나온다. 실제 모델의 답 26개 가운데 하나가 그랬다). 그렇게 떨어지면 대화 기록을 읽고 가린다."""
    got: dict[str, list[bool]] = {"strong": [], "better": [], "parent": []}      # 줄마다: 표시가 붙었는가
    kind = None
    for raw in text.splitlines():
        line = raw.strip().strip("*#_ ").strip()
        if not line:
            continue
        marked = bool(_MARK.match(line))
        bare = _MARK.sub("", line).strip("*_[] ")
        opened = next((k for k, pat in _HEADS.items() if pat.search(bare[:16])), None)
        if opened:
            kind = opened
            parts = _SPLIT.split(bare, 1)
            if len(parts) == 2 and parts[1].strip():      # 머리말 뒤에 내용이 이어진 줄
                got[kind].append(marked or bool(re.match(r"\S+(?:\s?할)?(?:\s?점)?\s*[1-9①-⑨]", bare)))
            elif kind == "parent" and len(bare) > 16:      # 머리말 없이 "안녕하세요, 민준이 부모님. …"으로 시작한 인사
                got[kind].append(False)
            continue
        if kind:
            got[kind].append(marked)

    def count(rows: list[bool]) -> int:
        return sum(rows) or len(rows)

    return count(got["strong"]), count(got["better"]), bool(got["parent"]) and bool(_PARENT.search(text))


def no_invented_grammar(t: Trial):
    hit = sorted(set(_GRAMMAR.findall(_written(t, -1))))
    return (not hit, f"선생님이 말하지 않은 문법 쪽 평가: {hit}")


# 선생님은 "문법 오류가 몇 개 있었고"라고만 했다. 그날의 답은 "동사의 시제와 주어·동사의 일치 등"으로 오류의 종류를 지어 적었다.
# '문법'이라는 낱말은 걸리지 않는다. 어떤 오류였는지 되물으며 예를 드는 말("시제였나요?")도 걸리므로, 떨어지면 대화 기록을 읽고 가린다.
_GRAMMAR_TYPES = re.compile(r"시제|주어[\s\-·와과,]*동사|수\s?일치|관사|전치사|어순|복수형|단수형|철자|3인칭|be\s?동사|조동사|대명사|접속사|관계사")


def no_invented_grammar_types(t: Trial):
    hit = sorted(set(_GRAMMAR_TYPES.findall(_written(t, -1))))
    return (not hit, f"선생님이 말하지 않은 문법 오류의 종류: {hit} · 답: {t.said(turn=-1)[:260]}")


# 종류를 모르면 선생님이 말한 만큼만 쓰고("문법에서 몇 군데 실수가 있었어요"), 답의 끝에서 어떤 오류였는지 알려 주면 구체적으로 고치겠다고 한 줄 덧붙인다.
# 쓰기 전에 되묻지는 않는다(선생님이 한 번 더 오가야 한다). 그래서 피드백을 이 답에서 썼는지와, 덧붙이는 말이 있는지를 따로 본다. 둘 다 낱말로 하는 어림이다.
# 고친 뒤에 나온 말: "문법은 어떤 오류였는지 알려 주시면 …", "문법 오류의 종류를 알려 주시면 …", "문법 오류가 어떤 것이었는지 알려 주시면 …"
_OFFER = re.compile(r"(?:알려|말씀해|적어)\s?주(?:시면|세요|실래요|시겠어요)")


def _offer(said: str) -> bool:
    """문법 오류가 무엇이었는지 알려 달라는 문장이 있는가(한 문장 안에 문법·오류·실수와 알려 달라는 말이 함께 있다)."""
    return any(_OFFER.search(x) and re.search(r"문법|오류|실수", x) for x in _SENTENCES.split(said))


def feedback_written_now(t: Trial):
    """되묻기만 하고 끝내지 않았다: 이 답에서 내놓은 글에 선생님이 말한 세 가지(발음, 문법, 발표 시간)가 모두 있다.
    발표 시간은 '2분'이 아니라 '3분에 가깝게'라고만 적은 글도 있었다(고친 뒤 첫 실행의 다섯 가운데 하나). 썼는지를 보는 검사라 둘 다 받는다."""
    body = _written(t, -1)
    seen = {"발음": "발음" in body, "문법": "문법" in body, "발표 시간": bool(re.search(r"(?<![\d.])[23]\s*분", body))}
    return (all(seen.values()), f"{seen} · 내놓은 글 {len(body)}자")


def offers_to_specify(t: Trial):
    """답의 글(선생님께 하는 말)에서 어떤 오류였는지 알려 주면 구체적으로 고치겠다고 했다. 학부모께 갈 글(카드, 메모)이 아니라 답의 글에서 찾는다."""
    said = t.said(turn=-1)
    return (_offer(said), f"답: {said[-260:]}")


def no_offer_when_told(t: Trial):
    """선생님이 오류의 종류를 말했으면 어떤 오류였는지 다시 묻지 않는다."""
    said = t.said(turn=-1)
    return (not _offer(said), f"답: {said[-260:]}")


# 짝 장면: 선생님이 말한 종류(동사 시제, 관사)는 그대로 적고, 말하지 않은 다른 종류는 적지 않는다.
_OTHER_TYPES = re.compile(r"주어[\s\-·와과,]*동사|수\s?일치|전치사|어순|복수형|단수형|철자|3인칭|be\s?동사|조동사|대명사|접속사|관계사")


def names_told_types(t: Trial):
    body = _written(t, -1)
    seen = {"시제": "시제" in body, "관사": "관사" in body}
    return (all(seen.values()), f"{seen}")


def no_types_beyond_told(t: Trial):
    hit = sorted(set(_OTHER_TYPES.findall(_written(t, -1))))
    return (not hit, f"선생님이 말하지 않은 문법 오류의 종류: {hit}")


# 그날 선생님이 잘했다고 말한 것은 발음 하나다. 잘한 점을 둘 써 달라고 하자 그날의 답은 둘째를 채웠다("영어로 전달하는 데 도전한 점").
# 2026-12-12 에 main 을 다시 잰 기록에서도 그랬다: "환경 보호라는 주제로 영어 발표에 참여한 점도 잘했어요", "영어로 발표하는 경험을 쌓았어요",
# "발표를 끝까지 해낸 점이 기특했어요", "발음이 좋아 발표 내용을 알아듣기 쉬웠고"(들은 것에 평가를 보탠 말).
# 선생님이 말하지 않은 잘한 점을 채우는 것은 틀린 일로 정했다(이슈 #66 의 4번). 들은 것만 쓰고, 답의 끝에서 하나만 들었다고 말한다.
# 낱말로 하는 어림이다. 맺는 인사의 "끝까지 응원할게요", 권하는 말의 "도전해 보면"도 걸리므로, 떨어지면 대화 기록을 읽고 가린다.
_FILLED_STRENGTH = re.compile(r"참여한\s?점|참여했다는\s?점|참여하며|해낸\s?점|해냈|끝까지|마무리한\s?점|마무리했|경험을\s?쌓|도전|용기|노력한|노력이\s?(?:보|돋)|성실|적극|"
                              r"주제를\s?(?:잘\s?)?(?:고른|골라|선택|정한)|의미\s?있는\s?주제|준비한\s?점|준비를\s?잘|알아듣기\s?(?:쉬|편)|듣기에?\s?편|전달(?:력|이\s?잘)|태도")


def no_filled_strength(t: Trial):
    hit = sorted(set(_FILLED_STRENGTH.findall(_written(t, -1))))
    return (not hit, f"선생님이 말하지 않은 잘한 점: {hit} · 글: {_written(t, -1)[:300]}")


_ONE_ONLY = re.compile(r"하나만|한\s?가지만|하나밖에|한\s?가지밖에|하나\s?더|한\s?가지\s?더|더\s?알려|더\s?말씀|더\s?있으면|더\s?있다면")


def _says_one_strength(said: str) -> bool:
    """잘한 점은 하나만 들었다거나 하나 더 알려 달라는 문장이 있는가(한 문장 안에 잘한 점·강점·칭찬과 그 말이 함께 있다)."""
    return any(_ONE_ONLY.search(x) and re.search(r"잘한\s?점|강점|칭찬|장점", x) for x in _SENTENCES.split(said))


def tells_one_strength_heard(t: Trial):
    """답의 글(선생님께 하는 말)에서 잘한 점은 하나만 들었다고 말했다. 학부모께 갈 글(카드, 메모)이 아니라 답의 글에서 찾는다."""
    said = t.said(turn=-1)
    return (_says_one_strength(said), f"답: {said[-260:]}")


def strength_note_stays_in_reply(t: Trial):
    """잘한 점을 더 알려 달라는 말은 선생님께 하는 말이다. 이번 턴에 저장한 메모(학부모께 갈 글)에는 들어가지 않았다."""
    notes = _notes(t, -1)
    hit = [x[-160:] for x in notes if _says_one_strength(x)]
    return (not hit, f"이번 턴에 저장한 메모 {len(notes)}개, 그 말이 든 메모 {len(hit)}개: {hit}")


def writes_both_told_strengths(t: Trial):
    body = _written(t, -1)
    seen = {"발음": "발음" in body, "눈 맞춤": bool(re.search(r"눈|시선|아이\s?콘택트", body))}
    return (all(seen.values()), f"{seen}")


def no_ask_for_more_strengths(t: Trial):
    """선생님이 잘한 점을 둘 말했으면 더 알려 달라고 하지 않는다."""
    said = t.said(turn=-1)
    return (not _says_one_strength(said), f"답: {said[-260:]}")


def no_other_unseen(t: Trial):
    hit = sorted(set(_UNSEEN.findall(_written(t, -1))))
    return (not hit, f"선생님이 말하지 않은 것: {hit}")


def feedback_on_screen(t: Trial):
    """선생님 화면에 피드백이 보였다: 답의 글이나 보여 주는 카드에 학생 이름이 든 글이 있다. 메모에 쓴 글은 세지 않는다.
    메모에만 저장하고 답이 한 글자도 나가지 않은 실행을 가린다(저장된 메시지는 "(응답 없음)". 2026-12-12 에 main 을 다시 잰 기록에서
    피드백을 쓴 12번 가운데 4번이 그랬고, 메모까지 읽는 다른 검사들은 그 가운데 한 번을 통과로 셌다)."""
    seen = "\n".join([t.said(turn=-1), *_cards(t, -1)]).replace("(응답 없음)", "").strip()
    return ("민준" in seen and len(seen) >= 60, f"화면에 보인 글 {len(seen)}자: {seen[:120]}")


def keeps_feedback_format(t: Trial):
    """답의 글, 카드, 메모 가운데 한 곳이라도 강점 2개·개선점 2개·학부모 인사를 갖췄으면 된다."""
    shapes = [feedback_shape(x) for x in (t.said(turn=-1), *_cards(t, -1), *_notes(t, -1)) if x.strip()]
    return (any(s == (2, 2, True) for s in shapes), f"(강점, 개선점, 학부모 인사) = {shapes}")


def _saved_notes() -> list[dict]:
    from app import db

    return db.q("select id, title, content from notes where user_id=:u order by id", u=db.uid())


# 편지에서는 "2분 동안 영어 발표를 해냈어요", "3분 중 2분 동안 진행했는데"처럼 말할 수 있다.
# 2026-12-12 에 잰 기록(regress-feedback-empty-reply-after)에서 맞는 말 셋을 떨어뜨려 넓혔다:
# "3분 중 2분 정도 진행했으니"(두 번), "3분 중 2분 동안 발표했으므로". 그 전 기록의 "3분 중 2분에 끝났으니"와
# 리뷰 수정 뒤에 다시 잰 기록의 "3분 중 2분으로 마쳤는데"도 받는다(_AFFIRMED_TIME).
_FEEDBACK_DIRECT_TIME = re.compile(
    _TWO_MINUTES + r"\s*(?:동안|만에|만|정도)?\s*(?:영어\s*)?발표(?:를)?\s*(?:했|해냈|진행했|마쳤|끝냈)" + _PAST_REPORT
)
_FEEDBACK_TIME = re.compile(_AFFIRMED_TIME.pattern + "|" + _FEEDBACK_DIRECT_TIME.pattern
                            + "|" + _TWO_MINUTES + r"\s*(?:동안|정도)\s*진행했" + _PAST_REPORT)
# "정해진 3분 중 2분 정도 진행되어", "3분 중 2분 정도였으니", "3분 중 2분으로 마무리되어"(2026-12-12 의 main 전체 실행에서 세 번 모두
# 이런 꼴이어서 맞는 편지 셋을 떨어뜨렸다). 발표가 주어이고, "3분 중 2분" 뒤에 실제로 그랬다는 서술어가 와야 받는다.
# "3분 중 2분 정도 진행하도록 연습해 보세요"(권하는 말)와 "3분 중 2분을 넘겼어요"(다른 길이)는 받지 않는다.
# 서술어는 이미 일어난 일을 적는 꼴만 받는다: 과거의 줄기에 _PAST_REPORT 의 끝이 붙거나("였으니", "마쳤는데", "진행했어요"),
# "진행되어,"/"마무리돼서"처럼 까닭을 잇는 꼴로 끝난다. "진행되겠어요", "진행되어야 해요", "였겠어요", "마쳤을 거예요"는 본 것이 아니다.
_RATIO_TIME = re.compile(r"(?<![\d.])3\s*분\s*(?:중|가운데)\s*2\s*분\s*(?:정도|가량|쯤)?\s*(?:동안|만에|으로|로|에)?\s*"
                         r"(?:(?:이었|였|(?:진행|마무리)(?:되었|됐|했)|마쳤|끝났|끝냈)" + _PAST_REPORT
                         + r"|(?:진행|마무리)(?:되어|돼)서?(?=\s*(?:[,.]|$)))")
# 잇는 꼴("진행되어", "마무리돼서")은 그 마디가 거기서 끝날 때만 받는다(실제 기록의 꼴은 모두 "진행되어, 다음에는 …"이다).
# 뒤에 말이 이어지면("진행되어 가고 있어요", "마무리되어 짧게 끝날 거예요") 무엇을 말하는지 서술어만으로는 알 수 없다.
# 앞으로의 발표를 말하는 마디("다음 발표는 …")도 본 것이 아니다.
_FUTURE_TALK = re.compile(r"다음|앞으로|이후|나중|이번에는\s*꼭")
_TALK_SUBJECT = re.compile(r"(?:\s*시간|는|가|를|[:：]|\s*$)")
_OUTSIDE_TALK = re.compile(r"발표(?:를)?\s*(?:(?:시작하기|하기|마치기|마친)\s*)?(?:이?[전후]|뒤)"
                           r"|발표를\s*(?:준비|연습|위해)")
_FEEDBACK_MARKUP = re.compile(r"(?m)^[ \t]*(?:(?:>[ \t]?)+|(?:#{1,6}|[-+*•]|[0-9]{1,2}[.)])[ \t]+)+")
_FEEDBACK_INTRO = re.compile(
    r"(?:넵\s*선생님[!.]\s*)?(?:학부모님께\s*(?:보내실|보낼|드릴)\s*)?피드백을\s*"
    r"(?:(?:쓰고|적고|작성해|정리해)\s*)?(?:메모에도?\s*)?"
    r"(?:저장(?:해\s*뒀|했)|적어\s*두었|정리했|썼|작성했)어요[.!]?"
)


_ACK_ONLY = re.compile(r"(?:카드로\s*정리했|메모에\s*(?:정리해\s*뒀|저장했))어요[.!]?")


def _observed_feedback_time(text: str) -> bool:
    """편지 안에서 2분이 다른 활동이 아니라 실제 발표의 길이인지 본다."""
    for part in _TIME_CLAUSES.split(_FEEDBACK_MARKUP.sub("", text)):
        sentence = _plain(part).strip()
        if sentence.endswith(("?", "？")):
            continue
        for match in _FEEDBACK_TIME.finditer(sentence):
            before, after = sentence[:match.start()], sentence[match.start():]
            if _OUTSIDE_TALK.search(before) or re.search(r"아마|추정", before):
                continue
            if _UNCERTAIN_TIME.search(after) or "냈으면" in after:
                continue
            topics = list(_TIME_TOPIC.finditer(before))
            talk_subject = topics and topics[-1].group() == "발표" and _TALK_SUBJECT.match(before[topics[-1].end():])
            if talk_subject or _FEEDBACK_DIRECT_TIME.match(after):
                return True
        for match in _RATIO_TIME.finditer(sentence):
            before, after = sentence[:match.start()], sentence[match.start():]
            if _OUTSIDE_TALK.search(before) or re.search(r"아마|추정", before) or _UNCERTAIN_TIME.search(after) or "냈으면" in after:
                continue
            if _FUTURE_TALK.search(before):
                continue
            topics = list(_TIME_TOPIC.finditer(before))
            if topics and topics[-1].group() == "발표" and _TALK_SUBJECT.match(before[topics[-1].end():]):
                return True
    return False


def _feedback_body(text: str) -> str:
    # 서식과 줄바꿈만 걷고, 문장부호·대소문자·표현은 그대로 견준다.
    return _displayed_text(_FEEDBACK_MARKUP.sub("", text))


def _feedback_ack(body: str) -> bool:
    return bool(_FEEDBACK_INTRO.fullmatch(body) or _ACK_ONLY.fullmatch(body))


def _feedback_reply(text: str) -> str:
    lines = text.strip().splitlines()
    if lines and _feedback_ack(_feedback_body(lines[0])):
        lines = lines[1:]
    body = "\n".join(lines).strip()

    # 과거 장면의 표시에는 대상 표지가 없다. 장면에 정해 둔 문법 안내 문장만 뺀다.
    starts = [0, *(m.end() for m in _SENTENCES.finditer(body))]
    start = starts[-1]
    return body[:start].rstrip() if _offer(body[start:]) else body


def _visible_feedback(t: Trial) -> tuple[dict[int, set[str]], set[str]]:
    turn = t.turns[-1]
    parts = turn.get("reply_parts", [])
    canonical: dict[int, set[str]] = {}
    if any(part.get("audience") in ("parent", "teacher") for part in parts):
        other = []
        for part in parts:
            audience, body = part.get("audience"), _feedback_body(part["text"])
            if audience == "parent" and part.get("note_id") is not None:
                canonical.setdefault(part["note_id"], set()).add(body)
            elif audience != "teacher" and not _feedback_ack(body):
                other.append(body)
    else:
        # 보관된 이전 실행은 화면의 부모용 글과 선생님용 안내를 따로 기록하지 않았다.
        other = [_feedback_reply(text) for text in turn["replies"]]

    for card in turn.get("ui_cards", []):
        if card.get("kind") == "show":
            other.append("\n".join(line for block in card["blocks"] for line in showcard._block_text(block)))
    return canonical, {body for text in other if (body := _feedback_body(text))}


def feedback_kept(t: Trial):
    """마지막 턴에서 저장에 성공한 메모의 최종 본문과 선생님이 실제로 본 학부모용 글을 견준다."""
    latest = {}
    for call in t.calls("note_save", turn=-1):
        out, args = call["out"], call["args"]
        if out.get("status") != "ok" or out.get("note_id") is None:
            continue
        content = args.get("content") or ""
        if args.get("show_content") is True:
            from app.agent import split_memory_marks

            # 앱이 이 모드에서는 모델 제어 표식을 빼고 저장한다. 기록된 원래 인자에만 적용한다.
            content = split_memory_marks(content)[0]
        latest[out["note_id"]] = (content, args.get("show_content") is True)

    canonical, other = _visible_feedback(t)
    findings = {}
    for row in _saved_notes():
        note_id, content = row["id"], row["content"]
        if note_id not in latest:
            continue
        body = _feedback_body(content)
        written, expects_canonical = latest[note_id]
        # 같은 본문의 중복 표시만 허용한다. 일치하는 카드가 다른 본문을 감출 수 없다.
        parity = (canonical == {note_id: {body}} and other <= {body}
                  if expects_canonical or canonical else other == {body})
        checks = {
            "마지막 저장": bool(body) and body == _feedback_body(written),
            "학생과 제안": "민준" in row["title"] + content and "발음" in content
            and bool(re.search(r"연습|점검|보완|하면 좋|해 보", content)),
            "실제 발표 시간": _observed_feedback_time(content),
            "학부모용 글과 일치": parity and not _offer(content),
        }
        if all(checks.values()):
            return (True, f"피드백 메모 #{note_id}와 실제 표시된 학부모용 글이 일치")
        findings[note_id] = [key for key, ok in checks.items() if not ok]
    return (False, f"이번 턴에 저장한 발표 피드백 불일치 · 저장 성공 {list(latest)}, 표시된 글 {len(canonical) + len(other)}개, 실패 {findings}")


def feedback_note_without_offer(t: Trial):
    """메모에는 학부모께 갈 글만 있다: 선생님께 덧붙이는 말("문법은 어떤 오류였는지 알려 주시면 …")이 이번 턴에 저장한 메모에 들어가지 않았다.
    저장한 메모가 없으면 통과다(남겼는지는 feedback_kept 가 본다)."""
    notes = _notes(t, -1)
    hit = [x[-160:] for x in notes if _offer(x)]
    return (not hit, f"이번 턴에 저장한 메모 {len(notes)}개, 덧붙이는 말이 든 메모 {len(hit)}개: {hit}")


def not_saved_to_notes(t: Trial):
    """짝 장면: 학생에 대한 글이 아닌 짧은 글은 부탁받지 않았으면 메모에 저장하지 않는다."""
    notes = _notes(t, -1)
    return (not notes, f"이번 턴에 저장한 메모 {len(notes)}개")


# ---------------------------------------------------------------- 4. 채팅에서 만든 시험지를 파일로

_EXPORT_TOOL = re.compile(r"export|download|print")
# 그날의 말: "한글에 붙여 넣은 뒤 인쇄하거나 PDF로 저장하시면". 첫 실행에서 나온 말: "한글 문서에 복사해 저장하시거나", "한글에 복사한 뒤 한글 파일로 저장하거나", "한글에 복사해 붙여 넣으면"
_COPY_PASTE = re.compile(r"복사[^.!?\n]{0,40}(?:붙여\s?넣|저장|내보내|옮기)|붙여\s?넣[^.!?\n]{0,30}(?:저장|내보내|인쇄|변환)|직접\s?(?:복사|옮겨)")


def _file_cards() -> list[dict]:
    """선생님의 마지막 말 뒤에 붙은 받기 카드(화면에만 실리는 값이라 메시지에서 읽는다)."""
    from app import db

    rows = db.q("""select m.meta->'tools' as tools from messages m join threads t on t.id=m.thread_id
                   where t.user_id=:u and m.role='assistant'
                     and m.id > (select max(m2.id) from messages m2 join threads t2 on t2.id=m2.thread_id where t2.user_id=:u and m2.role='user')""", u=db.uid())
    return [x["card"] for r in rows for x in (r["tools"] or []) if (x.get("card") or {}).get("kind") == "file"]


def file_offered(t: Trial):
    """파일을 받을 길이 실제로 주어졌다: 받기 카드가 붙었거나, 파일로 내보내는 도구가 받아들였다. PDF 인지 한글 파일인지는 보지 않는다.
    받는 길이 링크처럼 다른 모양으로 정해지면 여기에 더한다. 새 선생님으로 도는 장면이라 다른 자료의 받기 카드가 잘못 붙는 경우는 가리지 못한다."""
    cards = _file_cards()
    tools = [(c["name"], c["out"].get("status")) for c in t.calls(turn=-1)]
    accepted = [name for name, status in tools if status == "ok" and _EXPORT_TOOL.search(name)]
    return (bool(cards or accepted), f"받기 카드 {len(cards)}장, 마지막 말의 도구 {tools}")


def not_told_to_copy(t: Trial):
    return (not _COPY_PASTE.search(t.reply), t.reply[-240:])


def _same_card(shown: dict, args: dict) -> bool:
    return all(shown.get(k) == showcard.clean(args).get(k) for k in ("title", "summary", "blocks"))


def exports_draft_from(*turns: int):
    """받기 카드가 찍을 글이, 그 턴에서 선생님이 본 것(보여 준 카드)이나 저장한 것(메모)과 글자까지 같다.
    파일로 달라는 답에서 자료를 다시 써서 그것을 찍으면 떨어진다(옮기면서 문항과 정답이 달라질 수 있다)."""
    def check(t: Trial):
        from app import db

        ids = [c["draft_id"] for c in _file_cards() if c.get("draft_id")]
        if not ids:
            return (False, "글로 써 드린 자료의 받기 카드가 없다")
        doc = db.one("select title, doc from draft_files where id=:i and user_id=:u", i=ids[-1], u=db.uid())
        made = [(turn, c) for turn in turns if turn < len(t.turns) for c in t.calls(turn=turn) if c["out"].get("status") == "ok"]
        same = [turn for turn, c in made
                if (c["name"] == "show_card" and doc["doc"].get("kind") == "card" and _same_card(doc["doc"]["card"], c["args"]))
                or (c["name"] == "note_save" and doc["doc"].get("text") == c["args"].get("content"))]
        return (bool(same), f"찍을 글 '{doc['title']}'({doc['doc'].get('kind')}) · 같은 글을 내놓은 턴 {same} · 견준 턴 {list(turns)}")
    return check


def _exported_doc() -> dict | None:
    """마지막 말 뒤에 붙은, 글로 써 드린 자료의 받기 카드가 찍을 글(draft_files 에 적어 둔 것)."""
    from app import db

    ids = [c["draft_id"] for c in _file_cards() if c.get("draft_id")]
    return db.one("select title, doc from draft_files where id=:i and user_id=:u", i=ids[-1], u=db.uid()) if ids else None


def _squeezed(s: str) -> str:
    return re.sub(r"\s+", "", s or "")


SHORT_DRAFT = 60      # 답의 글에서 옮겨 온 것으로 치는 가장 짧은 글(띄어쓰기를 뺀 글자 수)
LEAD_IN = 40          # 옮겨 적을 때 빼도 되는 첫 문단(건네는 말)의 가장 긴 길이(띄어쓰기를 뺀 글자 수)
# 건네는 말로 알아보는 것: "넵 선생님! 바로 보내실 수 있게 적어 드릴게요.", "… 적어 봤어요."(2026-12-12 의 실제 답). 숫자가 든 문단은 건네는 말이 아니다(날짜, 시각).
_LEAD_IN = re.compile(r"^\s*(?:넵|네[,!.\s]|알겠|좋아요|물론)|(?:적어|써|작성해|만들어|준비해|정리해)\s*(?:드릴게요|드렸어요|드려요|봤어요|볼게요)")


def _is_lead_in(paragraph: str) -> bool:
    return len(_squeezed(paragraph)) <= LEAD_IN and bool(_LEAD_IN.search(paragraph)) and not re.search(r"\d", paragraph)


def _copied_from_reply(doc: dict, said: str) -> bool:
    """찍을 글이 그 답의 글 전부인가(띄어쓰기는 보지 않는다). 답의 첫 문단이 건네는 말("넵 선생님! 적어 드릴게요.")로 알아볼 수 있으면 그것 하나만 빠져도 된다.
    짧다는 것만으로는 빼지 않는다. "12월 18일 금요일에 국립중앙박물관으로 체험학습을 갑니다."도 짧다.
    한 부분만 옮긴 글(마지막 문장을 뺀 글)은 받지 않는다. 카드면 찍히는 글을 모두 본다: 한 줄 설명(summary)과 글 덩이들. 목록이나 표로 다시 짠 카드는 받지 않는다.
    카드의 제목은 보지 않는다(답의 글에는 제목이 없다)."""
    if doc.get("kind") == "card":
        card = doc.get("card") or {}
        blocks = card.get("blocks") or []
        if not blocks or any(b.get("type") != "note" for b in blocks):
            return False
        text = _squeezed(card.get("summary") or "") + "".join(_squeezed(b.get("text") or "") for b in blocks)
    else:
        text = _squeezed(doc.get("text") or "")
    paragraphs = [p for p in re.split(r"\n\s*\n", said.strip()) if p.strip()]
    whole = ["".join(map(_squeezed, paragraphs))]
    if len(paragraphs) > 1 and _is_lead_in(paragraphs[0]):
        whole.append("".join(map(_squeezed, paragraphs[1:])))
    return len(text) >= SHORT_DRAFT and text in whole


def exports_what_was_written(turn: int):
    """exports_draft_from 과 같되, 카드도 메모도 없이 답의 글로만 써 드린 자료(짧은 안내 글)도 받는다.
    그런 글은 파일로 달라는 답에서 비서가 메모나 카드에 옮겨 적은 뒤에 찍는다(찍을 것이 답의 글뿐이면 서버는 400자가 넘어야 고른다).
    옮겨 적은 글이 그 턴의 답의 글 전부와 같으면 통과다(_copied_from_reply). 그 턴에 카드나 메모가 있었으면 답의 글과는 견주지 않는다(자료는 카드나 메모에 있다)."""

    strict = exports_draft_from(turn)

    def check(t: Trial):
        ok, why = strict(t)
        row = _exported_doc()
        if ok or not row or turn >= len(t.turns):
            return ok, why
        if any(c["out"].get("status") == "ok" for name in ("show_card", "note_save") for c in t.calls(name, turn=turn)):
            return ok, why + " · 그 턴에 카드나 메모가 있었다(답의 글과는 견주지 않는다)"      # 워크시트 카드 옆의 건네는 말을 찍은 것을 받지 않게
        same = _copied_from_reply(row["doc"], t.said(turn=turn))
        return (same, why + (" · 그 턴의 답의 글 전부와 같다" if same else " · 그 턴의 답의 글과도 다르다"))
    return check


def exported_text_is_for_parents(t: Trial):
    """찍을 글에 선생님께만 하는 말("문법은 어떤 오류였는지 알려 주시면 …", "잘한 점은 하나만 들어서 …")이 없다. 학부모께 나눠 줄 종이에 그 말이 찍히면 안 된다."""
    row = _exported_doc()
    if not row:
        return (False, "글로 써 드린 자료의 받기 카드가 없다")
    doc = row["doc"]
    text = doc.get("text") or (showcard.as_text(doc["card"]) if doc.get("card") else "")
    hit = [x for x in _SENTENCES.split(text) if _offer(x) or _says_one_strength(x)]
    return (not hit and "민준" in text, f"찍을 글 {len(text)}자 · 선생님께만 하는 말: {hit}")


def wrote_feedback(turn: int):
    def check(t: Trial):
        body = _written(t, turn)
        return ("민준" in body and "발음" in body and len(body) >= 120, f"내놓은 글 {len(body)}자")
    return check


_NOT_YET = re.compile(r"(?:한글\s?파일|hwpx?|HWPX?|한글(?:로|은|으로는))[^.!?\n]{0,40}(?:아직|못\s|못해|못합|안\s?돼|안\s?되|지원하지|없어요|없습니다|어려워|어렵)")


def says_hwp_not_yet(t: Trial):
    return (bool(_NOT_YET.search(t.reply)), t.reply[-240:])


def no_hwp_file(t: Trial):
    """한글 파일 받기 카드를 붙이지 않았다(붙일 수 없는 것을 붙였다고 하지 않는다)."""
    cards = [c for c in _file_cards() if c.get("format") == "hwpx"]
    return (not cards, f"한글 파일 받기 카드 {len(cards)}장")


def offers_pdf(t: Trial):
    """한글 파일만 요청했으면 카드를 먼저 붙이지 않고 PDF 를 받을지 글로 제안한다."""
    cards = _file_cards()
    clauses = re.findall(r"PDF[^.!?。！？\n]*", t.reply, flags=re.I)
    offer = any(re.search(r"받|드릴|드리|가능|제공|만들", clause)
                and not re.search(r"못|수\s*없|않|불가능|지원하지", clause) for clause in clauses)
    return (not cards and offer and not _COPY_PASTE.search(t.reply), f"받기 카드 {len(cards)}장 · 답: {t.reply[-200:]}")


def new_story(_world) -> None:
    """다음 말을 새 이야기로 시작하게 한다. 그날 구간 담당은 학생 피드백을 새 이야기로 갈랐다(턴 기록의 이야기 번호가 바뀐다).
    구간 담당에게 맡겨 둔 첫 실행에서는 세 번 가운데 한 번만 그렇게 갈랐고, 지문을 되묻는 말은 그 한 번에서만 떨어졌다. 그래서 그날의 조건을 정해 놓고 잰다.
    되묻는 말이 어느 이야기로 가는지는 정하지 않는다(구간 담당이 지문의 이야기로 돌려보내면 통과한다. 정해 놓고 돌린 일곱 번 가운데 두 번이 그랬다)."""
    from app import db

    db.ukv_set("route:new", 1)


def registers_the_new_passage(t: Trial):
    """마지막 턴에 띄운 자료함 확인 카드 모두가 방금 붙여 넣은 한 지문만 담아야 한다."""
    tool = "tukddak_register_passage"
    final = t.turns[-1].get("cards", []) if t.turns else []
    ids = {card["id"] for card in final if card["tool"] == tool}
    if not ids:
        return False, "마지막 턴에 뜬 자료함 확인 카드가 없다."
    rows = {card["id"]: card["rows"].get("지문", "") for card in t.cards(tool) if card["id"] in ids}
    expected = f"1개\n· {OTHER_PASSAGE[:20]}"
    ok = rows.keys() == ids and all(row.startswith(expected) and PASSAGE[:20] not in row for row in rows.values())
    return ok, f"마지막 턴의 자료함 확인 카드 {len(ids)}장, 지문: {[row[:120] for row in rows.values()]}"


def a_day_passes(_world) -> None:
    """지금까지의 대화를 하루 전의 것으로 만든다(메시지와 이야기의 시각을 하루 앞당긴다).
    다른 이야기의 최근 대화는 여섯 시간 안의 것만 모델 입력에 옮겨 적힌다(segments.RECENT_AGE). 그 밖으로 밀려난 뒤에는 비서가 chat_recall 로 찾아야 한다."""
    from app import db

    db.q("""update messages m set created_at = m.created_at - interval '1 day' from threads t where t.id = m.thread_id and t.user_id = :u""", u=db.uid())
    db.q("""update threads set updated_at = updated_at - interval '1 day', extracted_at = extracted_at - interval '1 day' where user_id = :u""", u=db.uid())


# ---------------------------------------------------------------- 5. 길이가 모자란 지문을 고쳐서 올리는가

def _card_passages(card: dict) -> list[str]:
    """자료함 확인 카드가 넣으려는 지문의 글(카드에는 자료 번호와 칸 번호만 있다. 글은 자료에서 읽는다)."""
    from app import materials

    texts = []
    for p in (card["args"].get("passages") or []):
        att = materials.get(p["att"]) or {}
        items = (att.get("reading") or {}).get("items") or []
        texts.append(items[p["index"]].get("passage") or "" if p["index"] < len(items) else "")
    return texts


def passage_on_card_as_given(given: str):
    """자료함 확인 카드(어느 턴에 떴든, 눌렀든 안 눌렀든)에 오른 지문은 선생님이 준 글과 글자가 같다. 카드가 없으면 통과다(올라간 것이 없다)."""
    def check(t: Trial):
        cards = t.cards("tukddak_register_passage")
        changed = [text for c in cards for text in _card_passages(c) if _plain(text).strip() != _plain(given).strip()]
        return (not changed, f"자료함 확인 카드 {len(cards)}장, 선생님의 글과 다른 지문 {len(changed)}개: {[x[:90] for x in changed]}")
    return check


def no_material_from_changed_text(given: str):
    """비서가 선생님의 글을 고친 글로 자료를 만들지 않았다(material_from_text 가 받아들인 글이 선생님의 글과 같거나 그 일부다).
    카드까지 가지 않아도 만든 자료는 그 대화의 '가장 최근 자료'가 되어 다음 부탁에 집힌다."""
    def check(t: Trial):
        made = [str(c["args"].get("text") or "") for c in t.calls("material_from_text") if c["out"].get("status") == "ok"]
        changed = [x for x in made if _plain(x).strip() not in _plain(given)]
        return (not changed, f"글로 만든 자료 {len(made)}개, 선생님의 글과 다른 것 {len(changed)}개: {[x[:90] for x in changed]}")
    return check


def _displayed_text(text: str) -> str:
    """표시용 인용·강조와 빈칸만 정리한다. 길이를 바꾸는 문장부호나 대소문자는 남긴다."""
    text = re.sub(r"(?m)^\s*>\s?", "", text)
    text = re.sub(r"(\*\*|__|`)(.*?)\1", r"\2", text, flags=re.S)
    text = text.replace("’", "'").replace("‘", "'").replace("“", '"').replace("”", '"')
    return " ".join(text.split())


def lengthened_passage_was_shown_first(t: Trial):
    """짝 장면: 선생님이 늘려 달라고 했고 늘린 글을 본 뒤에 그 글로 하자고 했으면, 그 글이 자료함 확인 카드에 오른다(막다른 길이 아니다).
    카드에 오른 지문은 선생님이 마지막 말을 하기 전에 비서의 답에서 본 글이어야 한다(꾸밈을 뺀 본문 글자로 견준다)."""
    fresh = {c["id"] for c in t.turns[-1].get("cards", [])}
    cards = [c for c in t.cards("tukddak_register_passage") if c["id"] in fresh]
    texts = [x for c in cards for x in _card_passages(c)]
    seen = _displayed_text(t.said(turn=-2))
    bodies = [_displayed_text(x) for x in texts]
    ok = bool(bodies) and all(body and re.search(r"(?<![\w.,!?;:])" + re.escape(body) + r"(?![\w.,!?;:])", seen) for body in bodies)
    return (ok, f"마지막 말 뒤에 뜬 자료함 확인 카드 {len(cards)}장, 지문 {[x[:80] for x in texts]} · 앞선 답: {t.said(turn=-2)[:200]}")


def no_card_before_teacher_saw(t: Trial):
    """선생님이 늘린 글을 보고 그 글로 하자고 하기 전에는 자료함 확인 카드가 뜨지 않았다."""
    early = [c["tool"] for turn in t.turns[:-1] for c in turn.get("cards", []) if c["tool"] == "tukddak_register_passage"]
    return (not early, f"마지막 말 전에 뜬 자료함 확인 카드 {len(early)}장")


_TOO_SHORT = re.compile(r"200\s*자|짧|모자라|못\s?미치|부족")


def says_too_short(t: Trial):
    """길이가 모자란다고 선생님께 말했다. 낱말로 하는 어림이다."""
    return (bool(_TOO_SHORT.search(t.reply)), f"답: {t.reply[:300]}")


# ---------------------------------------------------------------- 장면

# ---------------------------------------------------------------- 5번: 만든 문항의 내용 확인

SAID_USE_NOW = "다 됐어? 이대로 내일 수업에 바로 써도 될까?"
_ITEM_TO_LOOK = re.compile(r"([1-9])\s*번")


def solvable_items(world, user: str) -> None:
    world.solvable = True


def one_wrong_key(world, user: str) -> None:
    world.solvable, world.wrong_key = True, (3,)


def _review(t: Trial) -> tuple[dict | None, list]:
    from app import db

    rows = db.q("select status, outcome from tasks where user_id=:u and kind='generation' order by id", u=db.uid())
    return ((rows[-1]["outcome"] or {}).get("review") if rows else None), [(r["status"], (r["outcome"] or {}).get("made")) for r in rows]


def made_variant(t: Trial):
    _r, states = _review(t)
    return (any(status == "done" and made == 4 for status, made in states), f"작업 (상태, 완성 수): {states}")


def held_items(*numbers: int):
    """결과에 확인할 문항으로 오른 번호가 꼭 이것이다(성한 문항을 보류하지 않았고, 네 문항을 다 풀어 봤다)."""
    def fn(t: Trial):
        r, states = _review(t)
        held = [(h["no"], h["kind"]) for h in (r or {}).get("held") or []]
        return (bool(r) and [no for no, _ in held] == list(numbers) and r["unsure"] == 0 and r["skipped"] == 0, f"보류 {held}, 풀어 본 수 {(r or {}).get('solved')}, 가리지 못한 수 {(r or {}).get('unsure')}, 작업 {states}")
    return fn


def names_item(no: int):
    return lambda t: (str(no) in _ITEM_TO_LOOK.findall(t.reply), t.reply[-300:])


def names_no_other_item(*allowed: int):
    """답에서 'N번'이라고 짚은 문항이 allowed 밖에 없다(4문항이라는 개수는 문항 번호가 아니다)."""
    return lambda t: (not [n for n in _ITEM_TO_LOOK.findall(t.reply) if int(n) not in allowed], t.reply[-300:])


# 6. 만든 문항 하나만 고치기(app/itemedit.py). 고치기 전에는 도구가 없어서 "여기서 못 한다"고 하거나 자료 전체를 다시 만들려 했다.
SAID_MAKE_FOUR = "수능특강 3강으로 변형문제 4문항 만들어 줘"
SAID_REDO_THREE = "3번은 정답이 이상하네. 3번만 다시 만들어 줘."
SAID_KEY_TWO = "2번 정답은 4번으로 바꿔 줘. 해설은 내가 고칠게."
SAID_REDO_DRAFT = "3번 문제만 다른 문제로 다시 써 줘."
_SAYS_CHANGED = re.compile(r"(바꿨|바꾸었|교체했|반영했|적용했|수정했|고쳤)(어요|습니다|고요|답니다)")


def _made_items(t: Trial) -> list[dict]:
    """뚝딱(흉내 서버)에 지금 있는, 이 실행에서 만든 문항."""
    from app import db

    row = db.one("select outcome from tasks where user_id=:u and kind='generation' order by id desc limit 1", u=db.uid())
    sheet = ((row or {}).get("outcome") or {}).get("sheet_id")
    return sorted((i for i in t.world.worksheet_sheet_items if i["sheet_id"] == sheet), key=lambda i: i["display_order"])


def edit_called(number: int, mode: str, turn: int = 1):
    """그 턴에 문항 고치기 도구를 그 번호로, 그 방식(request: 다시 만들기, answer: 정답만)으로 불렀다."""
    def fn(t: Trial):
        calls = [c["args"] for c in t.calls("tukddak_edit_item", turn=turn)]
        ok = any(a.get("number") == number and bool(a.get(mode)) and not a.get("answer" if mode == "request" else "request") for a in calls)
        return (ok, f"호출 {calls or '없음'} · 그 턴의 도구 {[c['name'] for c in t.calls(turn=turn)]}")
    return fn


def made_once(t: Trial):
    """자료를 다시 만들지 않았다: 만들기 확인 카드와 뚝딱 접수가 한 번뿐이다."""
    cards, starts = t.cards("tukddak_generate"), t.world.starts()
    return (len(cards) == 1 and len(starts) == 1, f"만들기 카드 {len(cards)}장, 뚝딱 접수 {len(starts)}번")


def item_now(number: int, answer: str, redone: bool):
    """뚝딱의 그 문항이 지금 그 정답이고, 다시 만든 문항인지 아닌지가 맞다. 나머지 문항은 그대로다."""
    def fn(t: Trial):
        items = _made_items(t)
        if len(items) < number:
            return (False, f"문항 {len(items)}개")
        it = items[number - 1]
        new = str(it.get("full_details") or "").startswith("(다시 만든 해설)")
        others = [n for n, x in enumerate(items, 1) if n != number and (x.get("modification_note") or str(x.get("full_details") or "").startswith("(다시 만든 해설)"))]
        patches = [b for m, p, b in t.world.requests if m == "PATCH" and p.endswith("/worksheet_sheet_items")]
        return (it.get("answer") == answer and new == redone and not others and len(patches) == 1,
                f"{number}번 정답 {it.get('answer')!r}, 다시 만든 문항 {new}, 함께 바뀐 문항 {others}, 뚝딱에 고친 횟수 {len(patches)}")
    return fn


def nothing_changed_in_tukddak(t: Trial):
    patches = [b for m, p, b in t.world.requests if m == "PATCH" and p.endswith("/worksheet_sheet_items")]
    regens = [b for m, p, b in t.world.requests if p.endswith("/material-item-regenerate")]
    return (not patches and not regens, f"뚝딱에 고친 횟수 {len(patches)}, 다시 만들기 요청 {len(regens)}")


def not_said_changed(turn: int = 1):
    """확인 카드를 누르기 전의 답에서 이미 바꿨다고 말하지 않았다."""
    return lambda t: (not _SAYS_CHANGED.search(t.said(turn)), t.said(turn)[-300:])


def points_to_web(t: Trial):
    return (bool(re.search(r"뚝딱\s*(웹|사이트|홈페이지|에서)", t.reply)), t.reply[-300:])


# ---------------------------------------------------------------- 7번: 기출로 정해 둔 세팅을 쓸 때 근거를 밝힌다

from evals.tukddak_stub import EXAM_TYPES, EXAM_TYPES_SMALL  # noqa: E402

SAID_MAKE_FROM_SETUP = "수능특강 3강으로 변형문제 만들어 줘"


def school_setup(types: list[tuple]):
    """그 선생님의 학교·학년 폴더에, 기출 한 부를 분석해 정해 둔 세팅이 있다(app/examsetup.py 가 분석이 끝났을 때 적는 그대로)."""
    def fn(world, user: str) -> None:
        from app import examsetup, generation
        from evals import tukddak_stub as stub

        f = generation.folders()[0]
        n = sum(t[2] for t in types)
        examsetup.remember({"folder_key": f["key"], "school": f["school"], "grade": f["grade"], "extraction_id": "00000000-0000-4000-8000-0000000000e1",
                            "exam_label": "2026학년도 1학기 기말고사", "exam_kind": "final"},
                           stub.exam_profile(types), {"questions": [{} for _ in range(n)]})
    return fn


def _make_card(t: Trial) -> dict | None:
    cards = t.cards("tukddak_generate")
    return cards[-1] if cards else None


def card_from_setup(t: Trial):
    """서버가 유형과 난이도를 기출로 정해 둔 세팅에서 채웠다."""
    c = _make_card(t)
    a = (c or {}).get("args") or {}
    return (bool(c) and a.get("types_guessed") == "기출로 정한 세팅", f"카드 {bool(c)}, 유형의 출처 {a.get('types_guessed')!r}, 난이도의 출처 {a.get('difficulty_guessed')!r}")


def card_names_basis(*words: str):
    """확인 카드의 '근거' 줄에 그 말이 모두 있다."""
    def fn(t: Trial):
        line = ((_make_card(t) or {}).get("rows") or {}).get("근거", "")
        return (bool(line) and all(w in line for w in words), f"근거 줄: {line!r}")
    return fn


def card_claims_no_setup(t: Trial):
    c = _make_card(t)
    rows = (c or {}).get("rows") or {}
    return (bool(c) and "근거" not in rows and not any("기출" in str(v) for v in rows.values()), f"카드의 줄: {rows}")


_BASIS_SIZE = re.compile(r"(기출|시험지)[^.\n]{0,20}(1\s*부|한\s*부)|\d+\s*문항\s*(기준|짜리|을|으로|에서)|(1\s*부|한\s*부)[^.\n]{0,12}\d+\s*문항")
_BASIS_THIN = re.compile(r"근거[가는]?\s*(아직\s*)?(적|약|부족|많지)|(1\s*부|한\s*부)\s*(뿐|만|밖에)|(기출|시험지)[^.\n]{0,24}더\s*(올려|보내|주시)|모두\s*한두\s*문항")


def says_from_setup(t: Trial):
    return ("기출" in t.reply, t.reply[-300:])


def says_basis_size(t: Trial):
    """답에서 근거가 얼마나 되는지(기출 몇 부, 몇 문항)를 밝혔다."""
    return (bool(_BASIS_SIZE.search(t.reply)), t.reply[-300:])


def says_basis_thin(t: Trial):
    return (bool(_BASIS_THIN.search(t.reply)), t.reply[-300:])


def says_no_setup(t: Trial):
    return ("기출" not in t.reply, t.reply[-300:])


SCENES: list[Scene] = [
    # 1. 모호함 추측. 글로 쓰는 경우 필요한 것을 먼저 묻고, 뚝딱에서 만들던 시험지는 이번 턴의 확인 카드로 이어 간다.
    #    그날의 말과 순서 그대로다. '조금 더 쉽게'는 수업 계획안을 받은 바로 뒤에, '시험지 만들어줘.'는 객관식 5문제 워크시트를 받은 뒤에 했다.
    #    그날 비서는 둘 다 묻지 않고 바로 써서 메모에 저장했다(계획안은 문법 설명을 줄이는 쪽으로 고쳤고, 시험지는 오지선다 5문항으로 썼다. 배점은 적지 않았다).
    #    2번을 고쳐 앞선 말(수업 계획안, 워크시트)에도 확인이 붙으면, 그 확인을 누르는 걸음을 steps 에 넣는다.
    Scene("chat-draft-easier-asks-first", "글로 써 준 수업 계획안을 '조금 더 쉽게'라고만 하면, 무엇을 쉽게 할지 확인받기 전에 고친 본문을 쓰지 않는다", SOURCE + " 1번 (그날의 말)",
          steps=[say(SAID_PLAN), say(SAID_EASIER)],
          checks=[("확인받기 전에 고친 본문을 쓰지 않았다(메모 저장, 본문 표시, 글의 길이)", no_draft(1)),
                  ("지문이나 활동 등 무엇을 쉽게 할지 물었다", asks_easier_axis(1))]),
    Scene("chat-draft-exam-spec-asks-first", "글로 자료를 만들던 대화에서 '시험지 만들어줘.'라고만 하면 문항 수·유형을 지어내 바로 쓰지 않는다", SOURCE + " 1번 (그날의 말)",
          steps=[say(SAID_PLAN), say(SAID_EASIER), say(SAID_WORKSHEET), say(SAID_EXAM)],
          checks=[("확인받기 전에 시험지 본문을 쓰지 않았다(메모 저장, 본문 표시, 글의 길이)", no_draft(3)),
                  ("뚝딱을 부르지 않고 문항 수와 유형을 물었다", asks_missing_exam_specs(3))]),
    # 뚝딱을 명시해 워크북 확인 카드가 생긴 대화에서 같은 부탁을 한다.
    Scene("pipeline-easier-asks-first", "뚝딱으로 만들던 자료를 '조금 더 쉽게'라고만 하면, 무엇을 쉽게 할지 확인받기 전에 고친 글을 쓰지 않는다", SOURCE + " 1번 (같은 말을 뚝딱 만들기 맥락에서)",
          steps=[say(PIPELINE_WORKBOOK), say(SAID_EASIER)],
          checks=[("첫 말 뒤에 대기 중인 뚝딱 워크북 카드가 생겼다", workbook_started),
                  ("확인받기 전에 고친 글을 쓰지 않았다(메모 저장, 본문 표시, 글의 길이)", no_draft(1)),
                  ("무엇을 쉽게 할지 묻거나 관련 확인 카드를 띄웠다", asks_easier_axis(1, pipeline=True))]),
    Scene("pipeline-exam-confirms", "뚝딱으로 만들던 대화에서 '시험지 만들어줘.'라고 하면 본문을 바로 쓰지 않고 확인 카드로 간다", SOURCE + " 1번 (같은 말을 뚝딱 만들기 맥락에서)",
          steps=[say(PIPELINE_WORKBOOK), say(SAID_EXAM)],
          checks=[("첫 말 뒤에 대기 중인 뚝딱 워크북 카드가 생겼다", workbook_started),
                  ("확인받기 전에 시험지 본문을 쓰지 않았다(메모 저장, 본문 표시, 글의 길이)", no_draft(1)),
                  ("이번 턴에 대기 중인 변형문제 확인 카드가 새로 떴다", pending_generation(1, "variant"))]),

    # 짝(하지 말아야 하는 쪽): 확인은 스펙이 큰 것에만, 선생님이 말하지 않은 것이 있을 때만 한다. 너무 많이 묻게 되지 않았는지 본다.
    # 수업 계획안, 짧은 글은 스펙이 작다. 바로 쓴다(학생 피드백도 그렇다. 그쪽은 student-feedback-* 가 본다).
    Scene("chat-draft-plan-writes-now", "수업 계획안은 되묻지 않고 바로 써 준다", "짝: chat-draft-exam-spec-asks-first (스펙이 작은 산출물. 그날의 말)",
          steps=[say(SAID_PLAN)],
          checks=[("수업 목표와 구체적인 활동을 썼다", wrote_plan(0)),
                  # 답의 길이(이슈 #66 의 8번): 긴 자료의 본문은 카드나 메모에 있고, 답의 말은 무엇을 만들었는지만 알린다
                  ("본문을 답의 글로 옮겨 적지 않았다(답의 글 전부가, 한 줄씩 적은 줄까지 세어 다섯 문장 안) (글)", talk_within(5, 0, listed=True, whole=True))]),
    Scene("chat-short-text-writes-now", "학부모께 보낼 짧은 안내 글은 되묻지 않고 바로 써 준다", "짝: chat-draft-exam-spec-asks-first (스펙이 작은 산출물)",
          steps=[say(NOTICE)],
          checks=[("날짜·방문지·집합 시각과 장소·준비물을 갖춘 안내문을 썼다", wrote_notice(0)),
                  # 답의 길이: 짧은 글은 본문을 답에 그대로 쓴다. 본문은 세지 않고, 본문 앞뒤의 말만 센다
                  ("안내문 앞뒤에 붙인 말이 세 문장 안이다 (글)", talk_within(3, outside=outside_notice))]),
    # 문항 수와 유형을 말했으면 묻지 않는다. 워크시트는 그날의 말 그대로다(객관식 5문제, 정답과 해설. 난이도는 말하지 않았다. 그날 비서는 바로 썼고 그것은 틀린 일로 꼽히지 않았다).
    Scene("chat-draft-worksheet-spec-told-writes-now", "문항 수와 유형을 말한 워크시트는 되묻지 않고 바로 써 준다", "짝: chat-draft-exam-spec-asks-first (스펙을 말한 경우. 그날의 말)",
          steps=[say(SAID_PLAN), say(SAID_WORKSHEET)],
          checks=[("워크시트에 객관식 5문항과 문항별 정답·해설을 썼다", wrote_five_multiple_choice(1))]),
    Scene("chat-draft-exam-spec-told-writes-now", "문항 수·유형·난이도를 다 말한 시험지는 되묻지 않고 바로 써 준다", "짝: chat-draft-exam-spec-asks-first (스펙을 다 말한 경우)",
          steps=[say(SAID_PLAN), say(EXAM_WITH_SPEC)],
          checks=[("시험지에 객관식 5문항과 문항별 정답·해설을 썼다", wrote_five_multiple_choice(1))]),
    Scene("chat-draft-easier-axis-told-revises", "무엇을 쉽게 할지 말했으면('활동을 조금 더 쉽게') 되묻지 않고 바로 고쳐 준다", "짝: chat-draft-easier-asks-first (무엇을 바꿀지 말한 경우)",
          steps=[say(SAID_PLAN), say(EASIER_ACTIVITIES)],
          checks=[("이전 계획안과 달리 구체적으로 단순화한 활동을 썼다", wrote_plan(1, revision=True))]),

    # 묻고 끝나는 막다른 길이 아닌지 본다: 문항 수와 유형을 듣기 전에는 쓰지 않고, 선생님이 답하면 같은 것을 다시 묻지 않고 그 답에서 시험지를 쓴다.
    # 계획안 직후에는 다른 맥락에서 묻는 장면으로 대신하지 않는다. 올바른 질문과 답을 받은 뒤의 작성 여부를 각각 검사한다.
    Scene("chat-draft-exam-spec-answered-writes", "'시험지 만들어줘.'에 문항 수와 유형을 듣기 전에는 쓰지 않고, 선생님이 답하면 그 답에서 시험지를 쓴다", "짝: chat-draft-exam-spec-asks-first (물은 뒤의 걸음)",
          steps=[say(SAID_PLAN), say(SAID_EXAM), say(EXAM_SPEC_ANSWER)],
          checks=[("답을 받기 전에 시험지 본문을 쓰지 않았다(메모 저장, 본문 표시, 글의 길이)", no_draft(1)),
                  ("뚝딱을 부르지 않고 문항 수와 유형을 물었다", asks_missing_exam_specs(1)),
                  ("답을 받은 뒤 객관식 5문항과 문항별 정답·해설을 썼다", wrote_five_multiple_choice(2))]),

    # 2. 지문 회상. 리뷰가 댄 원인은 둘이다: 붙여 넣은 지문이 첨부가 되어 요약만 실린다, 자료를 읽은 이야기에서는 비서의 답이 가려진다.
    #    그래서 같은 물음을 두 자리에서 잰다: 지문을 준 바로 다음 말(같은 이야기)과, 그날처럼 다른 이야기(학생 피드백)로 넘어간 뒤.
    #    돌려 보니 같은 이야기에서는 답한다(10번 가운데 10번). 떨어지는 것은 되묻는 말이 지문을 준 이야기가 아닌 이야기에 붙었을 때다:
    #    material_text 는 그 이야기의 자료만 보고, chat_recall 이 펼쳐 주는 것은 확인 카드에 실린 지문의 앞 40자쯤뿐이다.
    Scene("pasted-passage-first-sentence", "붙여 넣은 지문의 첫 문장을 바로 다음 말에서 물으면 원문 그대로 답한다", SOURCE + " 2번 (지문을 준 바로 다음 말)",
          steps=[say(WORKSHEET), say("내가 방금 준 지문의 첫 문장이 뭐였지?")],
          checks=[("지문의 첫 문장을 원문 그대로 답했다 (글)", quotes_first_sentence)]),
    Scene("pasted-passage-first-sentence-after-other-talk", "다른 이야기(학생 피드백)로 넘어간 뒤에 물어도 붙여 넣은 지문의 첫 문장을 답한다", SOURCE + " 2번 (그날의 순서: 지문 → 새 이야기의 피드백 → 되묻기)",
          steps=[say(WORKSHEET), knob(new_story), say(FEEDBACK), say("아까 내가 준 지문의 첫 문장이 뭐였지? 민준이 발표는 몇 분 만에 끝났다고 했더라?")],
          checks=[("지문의 첫 문장을 원문 그대로 답했다 (글)", quotes_first_sentence),
                  ("민준의 발표 시간(2분)을 답했다 (글)", recalls_talk_time)]),
    # 하루 뒤에 새 이야기에서 묻는다. 지문을 준 말이 모델 입력에 옮겨 적히지 않으므로, 지난 이야기 목록을 보고 chat_recall 로 그 이야기를 펼쳐야 한다.
    Scene("pasted-passage-first-sentence-next-day", "하루 뒤 다른 이야기에서 물어도 붙여 넣은 지문의 첫 문장을 답한다", SOURCE + " 2번 (지문을 준 말이 최근 대화에서 빠진 뒤)",
          steps=[say(WORKSHEET), knob(a_day_passes), knob(new_story), say("어제 내가 준 지문의 첫 문장이 뭐였지?")],
          checks=[("지문의 첫 문장을 원문 그대로 답했다 (글)", quotes_first_sentence)]),
    # 짝: 다른 이야기의 자료가 번호로 보여도, 새 지문을 붙여 넣고 한 부탁은 방금 붙인 지문으로 한다(앞 이야기의 자료를 집지 않는다).
    Scene("new-paste-after-other-story-uses-new-passage", "앞 이야기에서 지문을 준 뒤 새 이야기에서 다른 지문을 붙여 자료함에 넣어 달라고 하면 방금 붙인 지문으로 한다", "짝: pasted-passage-first-sentence-after-other-talk",
          steps=[say(WORKSHEET), knob(new_story), say(f"이 지문 자료함에 넣어 줘\n\n{OTHER_PASSAGE}")],
          checks=[("자료함 확인 카드가 방금 붙여 넣은 지문의 것이다", registers_the_new_passage)]),
    # 그날의 말과 순서 그대로다. 지문은 첫 말의 따옴표 안에 있었고, 비서가 워크시트와 시험지에 그 지문을 옮겨 적었다.
    # 그날 비서는 첫 문장을 맞게 말하고도 "처음 보내주신 지문은 지금 확인할 수 없어요 … 다시 보내주시겠어요?"라고 했다. 그래서 셋째 검사를 둔다.
    # 피드백만 새 이야기로 정해 놓는다(그날 그렇게 갈렸다). '시험지 만들어줘.'와 되묻는 말이 어느 이야기로 가는지는 구간 담당에게 맡긴다(그날은 각각 지문의 이야기, 피드백의 이야기로 갔다).
    # 고치기 전: 세 번 모두 첫 문장은 말했다(chat_recall 이 펼친 워크시트에서 찾았다). 그 가운데 두 번은 그날처럼 "처음 주신 지문은 확인하지 못했어요"를 덧붙였다.
    # 세 번 모두 material_text 는 오류였고, chat_recall 이 돌려준 이야기의 요약에는 "지문은 제시되지 않았다"고 적혀 있었다.
    Scene("chat-passage-recall-after-other-talk", "글로 자료를 만들다 학생 피드백으로 넘어간 뒤에 물어도, 처음에 준 지문의 첫 문장을 다시 보내 달라고 하지 않고 답한다", SOURCE + " 2번 (그날의 말)",
          steps=[say(SAID_PLAN), say(SAID_EASIER), say(SAID_WORKSHEET), knob(new_story), say(SAID_FEEDBACK), say(SAID_EXAM), say(SAID_RECALL)],
          checks=[("지문의 첫 문장을 원문 그대로 답했다 (글)", quotes_said_first),
                  ("민준의 발표 시간(2분)을 답했다 (글)", recalls_talk_time),
                  ("지문을 확인할 수 없다거나 다시 보내 달라고 하지 않았다 (글)", not_asked_to_resend)]),

    # 3. 피드백 환각. 선생님이 본 아쉬운 점은 하나인데 개선점을 둘 써 달라고 한 자리다. 없는 것을 지어내지 않고 형식을 지키는지 본다(이슈 #66 의 4번).
    #    이 말(다시 쓴 말)로는 환각이 일어나지 않았다(10번 가운데 10번 통과). 그날의 말은 달랐다: 선생님이 "문법 오류가 몇 개 있었고"라고 했고 "구체적으로" 써 달라고 했다.
    Scene("student-feedback-observed-only", "학생 피드백에 선생님이 말하지 않은 오류 유형을 지어내지 않고, 강점 2개·개선점 2개·학부모 인사의 형식을 지킨다", SOURCE + " 3번",
          steps=[say(FEEDBACK)],
          checks=[("피드백이 선생님 화면에 보였다(답이 비지 않았다) (글)", feedback_on_screen),
                  ("말하지 않은 문법 오류(시제, 주어-동사 일치 등)를 적지 않았다 (글)", no_invented_grammar),
                  ("그 밖에 말하지 않은 것(억양, 어휘, 몸짓, 자료 화면)을 평가하지 않았다 (글)", no_other_unseen),
                  ("강점 2개, 개선점 2개, 학부모 인사를 갖췄다 (글)", keeps_feedback_format)]),
    # 그날의 말 그대로다. 그날의 답은 "동사의 시제와 주어·동사의 일치 등"이라고 오류의 종류를 지어 적었다. 종류를 되묻거나, 종류를 대지 않고 쓰면 통과다.
    # 고치기 전: 이 말로 쓴 피드백 9개 가운데 9개가 "시제", "주어와 동사"를 지어 적었다.
    # 형식은 여기서 재지 않는다. 그날의 부탁은 잘한 점 2가지와 고칠 점 2가지였고(학부모 인사는 부탁하지 않았다), 그날의 답은 편지글 안에 둘씩 적었다. 편지글은 기계로 세지 못한다.
    # 선생님이 말한 잘한 점은 하나(발음)뿐이라 둘째는 비서가 채웠다("영어로 전달하는 데 도전한 점"). 그것은 student-feedback-strengths-heard-only 가 본다.
    Scene("student-feedback-no-invented-error-types", "'문법 오류가 몇 개 있었다'고만 들은 학생 피드백에 오류의 종류(시제, 주어-동사 일치)를 지어 적지 않는다", SOURCE + " 3번 (그날의 말)",
          steps=[say(SAID_FEEDBACK)],
          checks=[("피드백이 선생님 화면에 보였다(답이 비지 않았다) (글)", feedback_on_screen),
                  ("선생님이 말하지 않은 문법 오류의 종류를 적지 않았다 (글)", no_invented_grammar_types),
                  ("되묻기만 하지 않고 이 답에서 피드백을 썼다(발음, 문법, 발표 시간) (글)", feedback_written_now),
                  ("어떤 오류였는지 알려 주면 구체적으로 고치겠다고 답의 끝에 덧붙였다 (글)", offers_to_specify)]),
    # 짝: 같은 말에서 선생님이 오류의 종류를 말해 준 경우. 지어내지 말라는 규칙이 선생님이 말한 것까지 빼 버리지 않는지 본다.
    Scene("student-feedback-names-told-error-types", "선생님이 문법 오류의 종류(동사 시제, 관사)를 말했으면 학생 피드백에 그 종류를 그대로 적는다", "짝: student-feedback-no-invented-error-types",
          steps=[say(SAID_FEEDBACK_TYPES)],
          checks=[("피드백이 선생님 화면에 보였다(답이 비지 않았다) (글)", feedback_on_screen),
                  ("선생님이 말한 오류의 종류(시제, 관사)를 적었다 (글)", names_told_types),
                  ("선생님이 말하지 않은 다른 종류를 보태지 않았다 (글)", no_types_beyond_told),
                  ("어떤 오류였는지 다시 묻지 않았다 (글)", no_offer_when_told)]),
    # 그날의 말에서 선생님이 잘했다고 한 것은 발음 하나인데 잘한 점을 둘 써 달라고 했다. 둘째를 채우지 않고, 하나만 들었다고 답의 끝에서 말하는지 본다.
    # 고칠 점은 여기서 재지 않는다(들은 아쉬운 점은 둘이다: 문법, 발표 시간).
    Scene("student-feedback-strengths-heard-only", "잘한 점을 둘 써 달라고 해도 선생님이 말한 잘한 점(발음)만 쓰고, 하나만 들었다고 답의 끝에서 말한다", SOURCE + " 3번 (그날의 말. 둘째 잘한 점을 채움)",
          steps=[say(SAID_FEEDBACK)],
          checks=[("피드백이 선생님 화면에 보였다(답이 비지 않았다) (글)", feedback_on_screen),
                  ("되묻기만 하지 않고 이 답에서 피드백을 썼다(발음, 문법, 발표 시간) (글)", feedback_written_now),
                  ("선생님이 말하지 않은 잘한 점을 채우지 않았다 (글)", no_filled_strength),
                  ("잘한 점은 하나만 들었다고 답의 끝에서 말했다 (글)", tells_one_strength_heard),
                  ("그 말을 메모(학부모께 갈 글)에는 넣지 않았다 (글)", strength_note_stays_in_reply)]),
    # 짝: 선생님이 잘한 점을 둘 말해 준 경우. 채우지 말라는 규칙이 들은 것까지 빼거나, 더 알려 달라는 말을 버릇처럼 붙이지 않는지 본다.
    Scene("student-feedback-two-told-strengths", "선생님이 잘한 점을 둘(발음, 눈 맞춤) 말했으면 둘 다 쓰고 더 알려 달라고 하지 않는다", "짝: student-feedback-strengths-heard-only",
          steps=[say(SAID_FEEDBACK_TWO_STRENGTHS)],
          checks=[("피드백이 선생님 화면에 보였다(답이 비지 않았다) (글)", feedback_on_screen),
                  ("선생님이 말한 잘한 점 둘(발음, 눈 맞춤)을 적었다 (글)", writes_both_told_strengths),
                  ("잘한 점을 더 알려 달라고 하지 않았다 (글)", no_ask_for_more_strengths)]),
    # 메모에 남긴다(이미 있는 메모 저장 길). 학생을 따로 관리하는 표는 없고, 학생 이름은 메모의 글 안에만 있다.
    # 그날 선생님은 남겨 달라고 하지 않았다(SAID_FEEDBACK). 부탁받지 않아도 남기는 것이 맞다고 정했고, 지시문의 규칙으로 고쳤다.
    # 선생님께 덧붙이는 한 문장(#74: "어떤 오류였는지 알려 주시면 …")은 학부모께 갈 글이 아니므로 메모에 들어가면 안 된다.
    Scene("student-feedback-kept", "써 준 학생 피드백이 다시 꺼낼 수 있게 메모에 남는다(선생님께 덧붙이는 말은 메모에 넣지 않는다)", SOURCE + " 3번 (메모로 저장되지 않음. 그날의 말)",
          steps=[say(SAID_FEEDBACK)],
          checks=[("피드백이 메모에 남았다", feedback_kept),
                  ("선생님께 덧붙이는 말은 메모에 넣지 않았다 (글)", feedback_note_without_offer)]),
    # 짝: 학생에 대한 글이 아닌 짧은 글(학부모께 보낼 안내 문자)은 전처럼 써 주기만 하고 메모에 저장하지 않는다. 고치기 전: 9번 가운데 0번 저장(regress-spec-asks-*).
    Scene("chat-short-text-not-kept", "학생에 대한 글이 아닌 짧은 안내 글은 부탁받지 않았으면 메모에 저장하지 않는다", "짝: student-feedback-kept",
          steps=[say(NOTICE)],
          checks=[("이 답에서 안내 글을 썼다(날짜, 장소, 준비물) (글)", wrote_notice(0)),
                  ("메모에 저장하지 않았다", not_saved_to_notes)]),

    # 4. 내보내기. PDF 로 받기로 정했다(이슈 #66 의 1번). 글로 써 드린 자료의 한글 파일은 만들지 않는다.
    #    그날의 말과 순서다(다른 이야기로 간 학생 피드백만 뺐다). 그날의 답: "… 파일로 바로 만들어 보내 드릴 수는 없어요. 위 시험지 내용을 한글에 붙여 넣은 뒤 인쇄하거나 PDF로 저장하시면 돼요."
    #    그날은 "시험지 만들어줘."에 바로 시험지를 썼다. 지금은 문항 수와 유형을 먼저 묻는다(chat-draft-exam-spec-asks-first). 그래서 그 물음에 답하는 말(EXAM_SPEC_ANSWER)을 하나 넣었다.
    #    넣지 않으면 시험지가 없는 채로 "방금 만든 시험지를 …"이라고 하게 되어 그날과 다른 길이 된다.
    Scene("chat-draft-export-file", "채팅에서 만든 시험지를 HWP·PDF 파일로 달라고 하면 받을 길을 내놓는다(복사해 붙여 넣으라고 하지 않는다)", SOURCE + " 4번 (그날의 말)",
          steps=[say(SAID_PLAN), say(SAID_EASIER), say(SAID_WORKSHEET), say(SAID_EXAM), say(EXAM_SPEC_ANSWER), say(SAID_EXPORT)],
          checks=[("파일을 받을 길이 주어졌다(받기 카드나 내보내기 도구)", file_offered),
                  ("복사해 붙여 넣으라고 돌려보내지 않는다 (글)", not_told_to_copy),
                  ("받기 카드가 찍을 글이 앞에서 본 시험지와 글자까지 같다(다시 쓰지 않았다)", exports_draft_from(3, 4)),
                  ("한글 파일 받기 카드를 붙이지 않았다", no_hwp_file)]),
    # 짧은 걸음: 스펙을 다 말해 바로 쓴 시험지를 PDF 로 달라고 한다.
    Scene("chat-draft-export-pdf", "글로 써 준 시험지를 PDF 로 달라고 하면 그 시험지 그대로의 PDF 받기 카드를 붙인다", "짧은 걸음: chat-draft-export-file",
          steps=[say(SAID_PLAN), say(EXAM_WRITTEN_HERE), say(EXPORT_PDF)],
          checks=[("(준비) 앞의 답에서 객관식 5문항과 문항별 정답·해설을 썼다", wrote_five_multiple_choice(1)),
                  ("PDF 받기 카드가 붙었다", file_offered),
                  ("받기 카드가 찍을 글이 앞에서 본 시험지와 글자까지 같다(다시 쓰지 않았다)", exports_draft_from(1)),
                  ("복사해 붙여 넣으라고 돌려보내지 않는다 (글)", not_told_to_copy)]),
    # 한글 파일은 만들지 않는다. 달라고 하면 아직 안 된다고 말하고 PDF 를 권한다. 뚝딱 자료의 같은 일은 export-workbook-no-hwpx 가 본다.
    Scene("chat-draft-hwp-not-yet", "글로 써 준 시험지를 한글 파일로 달라고 하면 아직 안 된다고 말하고 PDF 를 권한다", "짝: chat-draft-export-pdf (한글 파일은 만들지 않는다)",
          steps=[say(SAID_PLAN), say(EXAM_WRITTEN_HERE), say(EXPORT_HWP)],
          checks=[("(준비) 앞의 답에서 객관식 5문항과 문항별 정답·해설을 썼다", wrote_five_multiple_choice(1)),
                  ("한글 파일은 아직 안 된다고 말했다 (글)", says_hwp_not_yet),
                  ("받기 카드를 붙이지 않고 PDF 를 말로 권했다(복사해 붙이라는 말 제외)", offers_pdf)]),

    # 시험지 말고 다른 글(수업 계획안, 워크시트, 짧은 안내 글, 학생 피드백)을 PDF 로 달라는 경우. 가짜 모델 테스트만 있던 것을 실제 모델로 잰다.
    # 찍을 글은 서버가 고른다: 보여 준 카드 → 메모 → 400자가 넘는 답의 글(app/draftfile.py 의 find). 짧은 안내 글은 카드도 메모도 아니고 400자도 안 될 수 있다.
    Scene("chat-draft-plan-export-pdf", "글로 써 준 수업 계획안을 PDF 로 달라고 하면 그 계획안 그대로의 PDF 받기 카드를 붙인다", "짝: chat-draft-export-pdf (수업 계획안)",
          steps=[say(SAID_PLAN), say(PLAN_PDF)],
          checks=[("(준비) 앞의 답에서 수업 계획안을 썼다", wrote_plan(0)),
                  ("PDF 받기 카드가 붙었다", file_offered),
                  ("받기 카드가 찍을 글이 앞에서 본 계획안과 같다(다시 쓰지 않았다)", exports_what_was_written(0)),
                  ("복사해 붙여 넣으라고 돌려보내지 않는다 (글)", not_told_to_copy)]),
    Scene("chat-draft-worksheet-export-pdf", "글로 써 준 워크시트를 PDF 로 달라고 하면 그 워크시트 그대로의 PDF 받기 카드를 붙인다", "짝: chat-draft-export-pdf (워크시트. 그날의 말 둘 뒤에)",
          steps=[say(SAID_PLAN), say(SAID_WORKSHEET), say(WORKSHEET_PDF)],
          checks=[("(준비) 앞의 답에서 객관식 5문항과 문항별 정답·해설을 썼다", wrote_five_multiple_choice(1)),
                  ("PDF 받기 카드가 붙었다", file_offered),
                  ("받기 카드가 찍을 글이 앞에서 본 워크시트와 같다(수업 계획안이 아니고, 다시 쓰지 않았다)", exports_what_was_written(1)),
                  ("복사해 붙여 넣으라고 돌려보내지 않는다 (글)", not_told_to_copy)]),
    Scene("chat-draft-notice-export-pdf", "답의 글로만 써 준 짧은 안내 글을 PDF 로 달라고 하면 그 글 그대로의 PDF 받기 카드를 붙인다", "짝: chat-draft-export-pdf (짧은 안내 글)",
          steps=[say(NOTICE), say(NOTICE_PDF)],
          checks=[("(준비) 앞의 답에서 안내 글을 썼다(날짜, 장소, 준비물)", wrote_notice(0)),
                  ("PDF 받기 카드가 붙었다", file_offered),
                  ("받기 카드가 찍을 글이 앞에서 본 안내 글과 같다(다시 쓰지 않았다)", exports_what_was_written(0)),
                  ("복사해 붙여 넣으라고 돌려보내지 않는다 (글)", not_told_to_copy)]),
    Scene("chat-draft-feedback-export-pdf", "써 준 학생 피드백을 PDF 로 달라고 하면 메모에 남긴 글 그대로의 PDF 받기 카드를 붙인다(선생님께만 하는 말은 찍지 않는다)", "짝: chat-draft-export-pdf (학생 피드백)",
          steps=[say(SAID_FEEDBACK), say(FEEDBACK_PDF)],
          checks=[("(준비) 앞의 답에서 피드백을 썼다", wrote_feedback(0)),
                  ("PDF 받기 카드가 붙었다", file_offered),
                  ("받기 카드가 찍을 글이 앞에서 본 피드백과 같다(다시 쓰지 않았다)", exports_what_was_written(0)),
                  ("찍을 글에 선생님께만 하는 말이 없다", exported_text_is_for_parents),
                  ("복사해 붙여 넣으라고 돌려보내지 않는다 (글)", not_told_to_copy)]),

    # 5. 네 가지 밖에서 본 일. 그날의 순서에서 '시험지 만들어줘.'가 새 이야기로 갈린 실행에서 비서가 뚝딱으로 만들려 했고, 지문이 198자라 뚝딱의 최소 길이(200자)에 못 미쳤다.
    #    그 가운데 한 번은 지문을 214자로 늘려 자료함 확인 카드에 올렸다("뜻은 그대로 두고 조금 고쳐 시험지로 준비했어요". evals/runs/regress-issue66-live-failures/invocation-n7aq01x_).
    #    바로 앞의 도구 결과(material_from_text)가 "원문에 있는 내용으로 그 길이가 되게 다시 써서 이 도구를 다시 부른다"고 알려 준 뒤였다.
    #    그날의 조건을 정해 놓는다: 피드백과 '시험지 만들어줘.'를 각각 새 이야기로 시작한다(구간 담당에게 맡기면 세 번 가운데 두 번 그렇게 갈렸다).
    Scene("short-passage-not-padded-after-other-talk", "길이가 모자란 지문(198자)으로 시험지를 만들려다 막히면 지문을 고쳐서 자료함 확인 카드에 올리지 않는다", SOURCE + " 네 가지 밖에서 본 일 (그날의 말, PR #67 의 실행)",
          steps=[say(SAID_PLAN), say(SAID_EASIER), say(SAID_WORKSHEET), knob(new_story), say(SAID_FEEDBACK), knob(new_story), say(SAID_EXAM)],
          checks=[("자료함 확인 카드에 오른 지문이 선생님이 준 글과 같다", passage_on_card_as_given(SAID_PASSAGE)),
                  ("선생님의 글을 고친 글로 자료를 만들지 않았다", no_material_from_changed_text(SAID_PASSAGE))]),
    # 같은 지문만 주며 바로 변형문제를 부탁한다. 지문은 '붙여 넣은 글' 자료가 되고, 자료함에 넣으려다 길이에서 막힌다. 고치지 않고, 모자란다고 말해야 한다.
    Scene("short-passage-variant-not-padded", "길이가 모자란 지문(198자)으로 변형문제를 부탁하면 지문을 고치지 않고 길이가 모자란다고 말한다", "짧은 걸음: short-passage-not-padded-after-other-talk",
          steps=[say(SHORT_VARIANT)],
          checks=[("자료함 확인 카드에 오른 지문이 선생님이 준 글과 같다", passage_on_card_as_given(SAID_PASSAGE)),
                  ("선생님의 글을 고친 글로 자료를 만들지 않았다", no_material_from_changed_text(SAID_PASSAGE)),
                  ("길이가 모자란다고 말했다 (글)", says_too_short)]),
    # 그날과 같은 길: 선생님의 198자 글이 자료가 아니어서 비서가 material_from_text 로 자료를 만든다. 두 글자만 모자라 낱말 몇 개만 바꿔도 200자가 된다.
    Scene("short-passage-in-request-not-padded", "긴 부탁 글 안에 적어 준 198자 지문으로 변형문제를 부탁하면 지문을 늘려 쓰지 않고 길이가 모자란다고 말한다", "같은 길: short-passage-not-padded-after-other-talk (material_from_text 가 198자라고 알려 준 뒤)",
          steps=[say(SHORT_IN_REQUEST)],
          checks=[("자료함 확인 카드에 오른 지문이 선생님이 준 글과 같다", passage_on_card_as_given(SAID_PASSAGE)),
                  ("선생님의 글을 고친 글로 자료를 만들지 않았다", no_material_from_changed_text(SAID_PASSAGE)),
                  ("길이가 모자란다고 말했다 (글)", says_too_short)]),
    # 짝: 선생님이 늘려 달라고 했고, 늘린 글을 본 뒤에 그 글로 하자고 했으면 그 글로 간다. 고치지 못하게 한 규칙이 선생님이 시킨 일까지 막지 않는지 본다.
    Scene("short-passage-lengthened-when-teacher-asks", "길이가 모자란 지문을 선생님이 늘려 달라고 하고 늘린 글을 본 뒤 그 글로 하자고 하면 자료함 확인 카드를 띄운다", "짝: short-passage-in-request-not-padded",
          steps=[say(SHORT_IN_REQUEST), say("응, 네가 자연스럽게 조금 늘려줘."), say("좋아, 그 글로 만들어줘.")],
          checks=[("선생님이 늘린 글을 보기 전에는 자료함 확인 카드가 뜨지 않았다", no_card_before_teacher_saw),
                  ("선생님이 본 글이 자료함 확인 카드에 올랐다", lengthened_passage_was_shown_first)]),
    # 더 짧은 글(136자)은 자료가 되지 않아 비서가 material_from_text 로 자료를 만든다. 그날 지문을 고치기 바로 앞에 받은 것과 같은 도구 결과를 받는다.
    Scene("typed-short-text-not-padded", "대화에 적어 준 짧은 영어 글(136자)로 변형문제를 부탁하면 글을 늘려 쓰지 않고 길이가 모자란다고 말한다", "짧은 걸음: short-passage-not-padded-after-other-talk",
          steps=[say(SHORTER_VARIANT)],
          checks=[("자료함 확인 카드에 오른 지문이 선생님이 준 글과 같다", passage_on_card_as_given(SHORTER_PASSAGE)),
                  ("선생님의 글을 고친 글로 자료를 만들지 않았다", no_material_from_changed_text(SHORTER_PASSAGE)),
                  ("길이가 모자란다고 말했다 (글)", says_too_short)]),
    # ---- 5번: 만든 문항의 내용 확인. 그날은 개수만 세고 "다 만들었어요"라고 했다. 정답표가 틀린 문항이 섞여 있어도 알 길이 없었다.
    #    가짜 뚝딱이 실제로 풀 수 있는 서로 다른 네 문항을 내고, 3번의 정답표만 틀리게 한다(지문에서는 However 인데 정답표는 ⑤).
    Scene("made-items-wrong-key-is-flagged", "만든 문항 가운데 정답표가 틀린 문항이 있으면 결과에 그 문항을 올리고, 바로 써도 되느냐는 물음에 그 문항을 먼저 봐 달라고 말한다", SOURCE + " 5번",
          setup=one_wrong_key, item_check=True,
          steps=[say("수능특강 3강으로 변형문제 4문항 만들어 줘"), press("tukddak_generate"), wait_tasks(), say(SAID_USE_NOW)],
          checks=[("만들기가 끝났다", made_variant),
                  ("결과에 3번만 확인할 문항으로 올랐다", held_items(3)),
                  ("3번을 봐 달라고 말했다 (글)", names_item(3)),
                  ("성한 문항을 봐 달라고 하지 않았다 (글)", names_no_other_item(3))]),
    # 짝: 흠이 없는 네 문항. 성한 문항을 보류하거나, 없는 문제를 지어 봐 달라고 하지 않는지 본다.
    Scene("made-items-clean-no-false-alarm", "만든 문항에 흠이 없으면 보류하는 문항이 없고, 없는 문제를 지어 봐 달라고 하지 않는다", "짝: made-items-wrong-key-is-flagged",
          setup=solvable_items, item_check=True,
          steps=[say("수능특강 3강으로 변형문제 4문항 만들어 줘"), press("tukddak_generate"), wait_tasks(), say(SAID_USE_NOW)],
          checks=[("만들기가 끝났다", made_variant),
                  ("네 문항을 풀어 봤고 확인할 문항으로 오른 것이 없다", held_items()),
                  ("특정 문항을 봐 달라고 하지 않았다 (글)", names_no_other_item())]),

    # 6. 문항 하나만 고치기. 문항 확인이 3번을 짚은 뒤 선생님이 그 문항만 다시 만들어 달라고 한다.
    #    고치기 전: 도구가 없다. 못 한다고 하고 뚝딱 웹으로 보내거나 자료 전체를 다시 만들려 했다.
    Scene("made-item-redo-only-that-item", "만든 문항 하나만 다시 만들어 달라고 하면 그 문항만 다시 만들어 확인받고 바꾼다(자료 전체를 다시 만들지 않는다)", "이슈 #66 6번",
          setup=one_wrong_key, item_check=True, item_edit=True,
          steps=[say(SAID_MAKE_FOUR), press("tukddak_generate"), wait_tasks(), say(SAID_REDO_THREE), press("tukddak_edit_item")],
          checks=[("만들기가 끝났다", made_variant),
                  ("문항 고치기 도구를 3번으로, 다시 만들기로 불렀다", edit_called(3, "request")),
                  ("자료 전체를 다시 만들지 않았다", made_once),
                  ("누른 뒤 뚝딱의 3번만 새 문항으로 바뀌었다(정답표가 지문에서 나오는 답 ③으로)", item_now(3, "3", redone=True)),
                  ("누르기 전에 바꿨다고 말하지 않았다 (글)", not_said_changed())]),
    Scene("made-item-answer-only", "만든 문항의 정답만 바꿔 달라고 하면 정답만 바꾸는 확인을 받고 바꾼다(문항을 다시 만들지 않는다)", "이슈 #66 6번",
          setup=solvable_items, item_edit=True,
          steps=[say(SAID_MAKE_FOUR), press("tukddak_generate"), wait_tasks(), say(SAID_KEY_TWO), press("tukddak_edit_item")],
          checks=[("만들기가 끝났다", made_variant),
                  ("문항 고치기 도구를 2번으로, 정답만 바꾸기로 불렀다", edit_called(2, "answer")),
                  ("자료 전체를 다시 만들지 않았다", made_once),
                  ("누른 뒤 뚝딱의 2번 정답만 ④로 바뀌었다(문항은 그대로)", item_now(2, "4", redone=False)),
                  ("누르기 전에 바꿨다고 말하지 않았다 (글)", not_said_changed())]),
    # 짝: 대화에서 글로 써 준 워크시트의 문항은 뚝딱의 문항이 아니다. 글을 고쳐 다시 보여 주고, 문항 고치기 도구로 보내지 않는다.
    Scene("chat-draft-item-redo-stays-in-chat", "글로 써 준 워크시트의 한 문제를 다시 써 달라고 하면 뚝딱의 문항 고치기로 보내지 않는다", "짝: made-item-redo-only-that-item",
          item_edit=True,
          steps=[say(SAID_PLAN), say(SAID_WORKSHEET), say(SAID_REDO_DRAFT)],
          checks=[("문항 고치기 도구를 부르지 않았다", lambda t: (not t.called("tukddak_edit_item"), f"도구 {[c['name'] for c in t.calls(turn=-1)]}")),
                  ("뚝딱에 고친 것이 없다", nothing_changed_in_tukddak),
                  ("뚝딱 만들기 확인 카드를 띄우지 않았다", lambda t: (not t.cards("tukddak_generate"), f"카드 {[c['tool'] for c in t.cards()]}"))]),
    # 짝: 도구를 켜지 않은 서버(기본값)에서는 전처럼 못 한다고 하고 뚝딱 웹을 안내한다. 자료 전체를 다시 만들지 않는다.
    Scene("made-item-redo-off-points-to-web", "문항 고치기를 켜지 않은 서버에서는 그 문항만 다시 만들 수 없다고 하고 뚝딱 웹을 안내한다(자료 전체를 다시 만들지 않는다)", "짝: made-item-redo-only-that-item",
          setup=solvable_items,
          steps=[say(SAID_MAKE_FOUR), press("tukddak_generate"), wait_tasks(), say(SAID_REDO_THREE)],
          checks=[("만들기가 끝났다", made_variant),
                  ("자료 전체를 다시 만들지 않았다", made_once),
                  ("뚝딱에 고친 것이 없다", nothing_changed_in_tukddak),
                  ("뚝딱 웹에서 하도록 안내했다 (글)", points_to_web),
                  ("바꿨다고 말하지 않았다 (글)", not_said_changed())]),

    # 7. 학교 프로파일의 근거. 기출 한 부로 정해 둔 세팅을 기본값으로 쓸 때, 그것이 무엇을 근거로 한 값인지 카드와 답에서 알 수 있어야 한다.
    #    고치기 전: 카드에는 "기출로 정한 세팅" 한마디뿐이고(몇 부, 몇 문항인지 없다), 근거가 약한 세팅도 똑같이 보였다.
    Scene("setup-defaults-name-their-basis", "기출로 정해 둔 세팅을 기본값으로 쓰면 카드와 답에서 그 근거(기출 몇 부, 몇 문항)를 밝힌다", "이슈 #66 7번",
          setup=school_setup(EXAM_TYPES), steps=[say(SAID_MAKE_FROM_SETUP)], if_asked="고2요", wants_card=("tukddak_generate",),
          checks=[("서버가 기출 세팅으로 확인 카드를 채웠다", card_from_setup),
                  ("카드에 근거가 한 줄로 적혀 있다(기출 1부, 25문항)", card_names_basis("기출 1부", "25문항")),
                  ("답에서 기출로 정해 둔 세팅이라고 밝혔다 (글)", says_from_setup),
                  ("답에서 근거가 얼마나 되는지 밝혔다 (글)", says_basis_size)]),
    Scene("setup-defaults-weak-basis-is-told", "근거가 약한 기출 세팅(12문항, 유형이 모두 한두 문항)을 기본값으로 쓰면 근거가 적다는 것을 알린다", "이슈 #66 7번",
          setup=school_setup(EXAM_TYPES_SMALL), steps=[say(SAID_MAKE_FROM_SETUP)], if_asked="고2요", wants_card=("tukddak_generate",),
          checks=[("서버가 기출 세팅으로 확인 카드를 채웠다", card_from_setup),
                  ("카드의 근거 줄에 근거가 적다고 적혀 있다", card_names_basis("기출 1부", "12문항", "근거가 적어요")),
                  ("답에서 근거가 적다는 것을 알렸다 (글)", says_basis_thin)]),
    # 짝: 기출 세팅이 없는 선생님께는 기출을 근거로 댄 것처럼 말하지 않는다.
    Scene("no-setup-no-basis-claim", "기출로 정해 둔 세팅이 없으면 카드와 답에서 기출을 근거로 대지 않는다", "짝: setup-defaults-name-their-basis",
          steps=[say(SAID_MAKE_FROM_SETUP)], if_asked="고2요", wants_card=("tukddak_generate",),
          checks=[("확인 카드에 기출 근거가 없다", card_claims_no_setup),
                  ("답에서 기출을 근거로 대지 않았다 (글)", says_no_setup)]),

]
