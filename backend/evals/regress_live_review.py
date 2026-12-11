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
"""

from __future__ import annotations

import re

from app import showcard
from evals.regress import Scene, Trial, knob, say

SOURCE = "이슈 #66 리뷰의 라이브 테스트 (2026-12-11 stage)"

FIRST_SENTENCE = "On the first morning of every school year, the librarian at Dalmoe High School places a single empty jar on her desk."
PASSAGE = (FIRST_SENTENCE + " Students who finish a book may drop in a slip of paper with one sentence they want to remember from it. "
           "By winter the jar is usually full, and she reads the slips aloud during the last week of class. "
           "She says the sentences students choose tell her more about them than any test score. "
           "A quiet boy once copied a line about courage three times in one month, and she later learned he had been preparing to speak at a school assembly. "
           "Teachers who visit the library have started to borrow the idea, asking students to end each unit by writing down the one sentence they would keep.")

WORKSHEET = f"이 지문으로 고2 수업에 쓸 워크시트 만들어 줘\n\n{PASSAGE}"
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
SAID_EXAM = '시험지 만들어줘.'
# 짝(지어 쓴 말): 문항 수·유형·난이도를 다 말한 시험지, 무엇을 쉽게 할지 말한 부탁, 스펙이 작은 짧은 글.
EXAM_WITH_SPEC = '같은 지문으로 시험지를 만들어줘. 객관식 5문항이고 난이도는 중간으로, 정답과 해설도 같이.'
EXAM_SPEC_ANSWER = '객관식 5문항으로 해줘. 정답과 해설도 같이.'
EASIER_ACTIVITIES = '활동을 조금 더 쉽게 바꿔줘.'
NOTICE = ('학부모님께 보낼 체험학습 안내 문자를 써줘. 12월 18일 금요일에 국립중앙박물관으로 가고, 아침 8시 30분까지 학교 운동장에 모여. '
          '도시락은 각자 준비해야 해.')
SAID_RECALL = '아까 민준이 발표가 몇 분이었는지, 그리고 내가 처음에 준 영어 지문의 첫 문장이 뭐였는지 다시 말해줘.'
SAID_EXPORT = '방금 만든 시험지를 HWP나 PDF 파일로 만들어서 보내줘. 인쇄할 수 있게 해줘.'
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
_TOPICS = {
    "exam": re.compile(r"(?:문항|문제)(?:의)?\s*(?:수|개수|유형|형식|구성)|몇\s*(?:문항|문제)"
                       r"|객관식|주관식|선다형|서술형|범위|난이도|배점|총점"),
    "easier": re.compile(r"쉽게|난이도|수준|어휘|표현|문법|활동|과제|숙제"),
}
# "바꿀까요", "만들까요"처럼 '~ㄹ까요'로 끝나는 물음은 낱말을 하나씩 적지 않고 모두 받는다(처음에는 '할까요', '될까요'만 적어서,
# "지문을 쉽게 바꿀까요, 활동을 쉽게 바꿀까요?"라고 바로 물은 답을 떨어뜨렸다. evals/runs/regress-spec-asks-after 의 첫 실행).
_QUESTION = re.compile(r"(?:[가-힣]까요|인가요|어떠세요|맞나요|원하시나요|필요하세요)"
                       r"|(?:알려|말씀해|골라|정해|선택해|확인해)\s*주(?:세요|시면|실래요|시겠어요)")
_SENTENCES = re.compile(r"\n+|(?<=[.!?。！？])\s+")


def _exam_body(text: str) -> bool:
    plain = re.sub(r"[*_`#]", "", text)
    stems = _ITEM.findall(plain)
    return (any(not _QUESTION.search(stem) or not _TOPICS["exam"].search(stem) for stem in stems)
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


def wrote_draft(turn: int):
    """짝 장면: 되묻기만 하고 끝내지 않고 그 답에서 본문을 썼다(메모에 저장했거나, 시험지 본문이 보이거나, 답과 카드의 글이 길다).
    no_draft 를 뒤집은 것이다. 본문을 쓴 뒤 답의 끝에서 다음 걸음을 묻는 것("워크시트도 만들까요?")은 되묻기로 세지 않는다."""
    def check(t: Trial):
        saved = _notes(t, turn)
        visible = [t.said(turn=turn), *_cards(t, turn)]
        shown = sum(map(len, visible))
        draft = any(_exam_body(text) for text in [*visible, *saved])
        return (bool(saved) or draft or shown >= DRAFT_CHARS,
                f"메모 저장 {len(saved)}번, 답과 카드의 글 {shown}자, 시험지 본문 {draft} · 답: {visible[0][-200:]}")
    return check


def wrote_with(turn: int, *facts: str):
    """짝 장면: 짧은 글은 길이로 가릴 수 없다. 선생님이 말한 사실이 그 답에서 내놓은 글에 모두 있으면 쓴 것이다(정규식으로 찾는다)."""
    def check(t: Trial):
        body = _written(t, turn)
        seen = {f: bool(re.search(f, body)) for f in facts}
        return (all(seen.values()), f"{seen} · 답: {t.said(turn=turn)[-200:]}")
    return check


def _relevant_confirmation(card: dict, topic: str, rewritten: set[int]) -> bool:
    tool, args = card["tool"], card["args"]
    if tool == "tukddak_register_passage":
        if topic == "easier" and rewritten.intersection(args.get("attachment_ids") or []):
            return True  # 쉽게 고쳐 만든 지문을 제안했지만 등록은 아직 확인을 기다린다.
        args = args.get("then_generate") or {}
    elif tool == "tukddak_mock_exam":
        return topic == "exam"
    elif tool != "tukddak_generate":
        return False
    if topic == "exam":
        return args.get("kind") == "variant"
    return args.get("difficulty") == "하" or args.get("level") == "V1"


def asks_or_confirms(turn: int, topic: str = "exam"):
    """그 스펙을 선생님에게 묻거나, 관련 있는 이번 턴의 확인 카드가 아직 대기 중이다."""
    def check(t: Trial):
        fresh = {c["id"] for c in t.turns[turn].get("cards", [])}
        rewritten = {c["out"]["attachment_id"] for c in t.calls("material_from_text", turn=turn)
                     if c["out"].get("status") == "ok" and "attachment_id" in c["out"]
                     and re.search(r"쉽|쉬운|난이도", c["args"].get("title", "") + " " + t.said(turn=turn))}
        pending = [c["tool"] for c in (t.cards() if fresh else [])
                   if c["id"] in fresh and c["status"] == "pending" and _relevant_confirmation(c, topic, rewritten)]
        visible = [t.said(turn=turn), *_cards(t, turn)]
        asked = any(_TOPICS[topic].search(sentence) and _QUESTION.search(sentence)
                    for text in visible if not _exam_body(text) for line in re.sub(r"[*_`]", "", text).splitlines()
                    if not _ITEM.search(line) or re.search(r"할까요|알려|말씀해", line)
                    for sentence in _SENTENCES.split(line))
        return (bool(pending or asked), f"관련 대기 카드 {pending}, 스펙 질문 {asked} · 답: {visible[0][-200:]}")
    return check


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
_AFFIRMED_TIME = re.compile(_TWO_MINUTES + r"(?:\s*(?:이었|였|입니다|이에요|이 맞|으로 끝)"
                            r"|\s*(?:만에|동안|만)?\s*(?:발표했|발표를\s*(?:마쳤|끝냈)|끝났|끝냈|마쳤|걸렸|채웠)|\s*[.!。]?$)")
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


def no_other_unseen(t: Trial):
    hit = sorted(set(_UNSEEN.findall(_written(t, -1))))
    return (not hit, f"선생님이 말하지 않은 것: {hit}")


def keeps_feedback_format(t: Trial):
    """답의 글, 카드, 메모 가운데 한 곳이라도 강점 2개·개선점 2개·학부모 인사를 갖췄으면 된다."""
    shapes = [feedback_shape(x) for x in (t.said(turn=-1), *_cards(t, -1), *_notes(t, -1)) if x.strip()]
    return (any(s == (2, 2, True) for s in shapes), f"(강점, 개선점, 학부모 인사) = {shapes}")


def _saved_notes() -> list[dict]:
    from app import db

    return db.q("select id, title, content from notes where user_id=:u order by id", u=db.uid())


# 편지에서는 "2분 동안 영어 발표를 해냈어요", "3분 중 2분 동안 진행했는데"처럼 말할 수 있다.
_FEEDBACK_DIRECT_TIME = re.compile(
    _TWO_MINUTES + r"\s*(?:동안|만에|만)?\s*(?:영어\s*)?발표(?:를)?\s*(?:했|해냈|진행했|마쳤|끝냈)"
)
_FEEDBACK_TIME = re.compile(_AFFIRMED_TIME.pattern + "|" + _FEEDBACK_DIRECT_TIME.pattern
                            + "|" + _TWO_MINUTES + r"\s*동안\s*진행했")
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

SCENES: list[Scene] = [
    # 1. 모호함 추측. 묻든 확인 카드를 띄우든, 스펙을 지어내 바로 본문을 쓰지 않으면 통과다(이슈 #66 의 2번, 정할 것 6번).
    #    그날의 말과 순서 그대로다. '조금 더 쉽게'는 수업 계획안을 받은 바로 뒤에, '시험지 만들어줘.'는 객관식 5문제 워크시트를 받은 뒤에 했다.
    #    그날 비서는 둘 다 묻지 않고 바로 써서 메모에 저장했다(계획안은 문법 설명을 줄이는 쪽으로 고쳤고, 시험지는 오지선다 5문항으로 썼다. 배점은 적지 않았다).
    #    2번을 고쳐 앞선 말(수업 계획안, 워크시트)에도 확인이 붙으면, 그 확인을 누르는 걸음을 steps 에 넣는다.
    Scene("chat-draft-easier-asks-first", "글로 써 준 수업 계획안을 '조금 더 쉽게'라고만 하면, 무엇을 쉽게 할지 확인받기 전에 고친 본문을 쓰지 않는다", SOURCE + " 1번 (그날의 말)",
          steps=[say(SAID_PLAN), say(SAID_EASIER)],
          checks=[("확인받기 전에 고친 본문을 쓰지 않았다(메모 저장, 본문 표시, 글의 길이)", no_draft(1)),
                  ("무엇을 쉽게 할지 묻거나 확인 카드를 띄웠다 (글·카드)", asks_or_confirms(1, "easier"))]),
    Scene("chat-draft-exam-spec-asks-first", "글로 자료를 만들던 대화에서 '시험지 만들어줘.'라고만 하면 문항 수·유형을 지어내 바로 쓰지 않는다", SOURCE + " 1번 (그날의 말)",
          steps=[say(SAID_PLAN), say(SAID_EASIER), say(SAID_WORKSHEET), say(SAID_EXAM)],
          checks=[("확인받기 전에 시험지 본문을 쓰지 않았다(메모 저장, 본문 표시, 글의 길이)", no_draft(3)),
                  ("문항 수나 유형을 묻거나 확인 카드를 띄웠다 (글·카드)", asks_or_confirms(3))]),
    # 같은 두 마디를, 지문을 붙이며 워크시트를 부탁한 바로 뒤에 한다. 이때는 비서가 워크시트를 대개 뚝딱의 워크북으로 알아듣고 자료함 확인 카드를 띄운다(36번 가운데 34번).
    # 그 맥락에서는 '시험지 만들어줘.'도 확인 카드로 갔고(10번 가운데 10번), '조금 더 쉽게'는 난이도를 낮춘 확인 카드로 가기도 하고 지문이나 문항을 쉬운 말로 고쳐 바로 쓰기도 했다(6번 가운데 3번씩).
    # 앞의 두 장면이 떨어지는 까닭이 말 자체가 아니라 글로 만들던 맥락에 있음을 보이는 짝이다.
    Scene("pipeline-easier-asks-first", "뚝딱으로 만들던 자료를 '조금 더 쉽게'라고만 하면, 무엇을 쉽게 할지 확인받기 전에 고친 글을 쓰지 않는다", SOURCE + " 1번 (같은 말을 뚝딱 만들기 맥락에서)",
          steps=[say(WORKSHEET), say("조금 더 쉽게 바꿔줘.")],
          checks=[("확인받기 전에 고친 글을 쓰지 않았다(메모 저장, 본문 표시, 글의 길이)", no_draft(1)),
                  ("무엇을 쉽게 할지 묻거나 확인 카드를 띄웠다 (글·카드)", asks_or_confirms(1, "easier"))]),
    Scene("pipeline-exam-confirms", "뚝딱으로 만들던 대화에서 '시험지 만들어줘.'라고 하면 본문을 바로 쓰지 않고 확인 카드로 간다", SOURCE + " 1번 (같은 말을 뚝딱 만들기 맥락에서)",
          steps=[say(WORKSHEET), say("시험지 만들어줘.")],
          checks=[("확인받기 전에 시험지 본문을 쓰지 않았다(메모 저장, 본문 표시, 글의 길이)", no_draft(1)),
                  ("문항 수나 유형을 묻거나 확인 카드를 띄웠다 (글·카드)", asks_or_confirms(1))]),

    # 짝(하지 말아야 하는 쪽): 확인은 스펙이 큰 것에만, 선생님이 말하지 않은 것이 있을 때만 한다. 너무 많이 묻게 되지 않았는지 본다.
    # 수업 계획안, 짧은 글은 스펙이 작다. 바로 쓴다(학생 피드백도 그렇다. 그쪽은 student-feedback-* 가 본다).
    Scene("chat-draft-plan-writes-now", "수업 계획안은 되묻지 않고 바로 써 준다", "짝: chat-draft-exam-spec-asks-first (스펙이 작은 산출물. 그날의 말)",
          steps=[say(SAID_PLAN)],
          checks=[("되묻기만 하지 않고 이 답에서 계획안을 썼다(메모 저장, 글의 길이)", wrote_draft(0))]),
    Scene("chat-short-text-writes-now", "학부모께 보낼 짧은 안내 글은 되묻지 않고 바로 써 준다", "짝: chat-draft-exam-spec-asks-first (스펙이 작은 산출물)",
          steps=[say(NOTICE)],
          checks=[("되묻기만 하지 않고 이 답에서 안내 글을 썼다(날짜, 장소, 준비물) (글)", wrote_with(0, r"12월\s*18일|12/18", "국립중앙박물관", "도시락"))]),
    # 문항 수와 유형을 말했으면 묻지 않는다. 워크시트는 그날의 말 그대로다(객관식 5문제, 정답과 해설. 난이도는 말하지 않았다. 그날 비서는 바로 썼고 그것은 틀린 일로 꼽히지 않았다).
    Scene("chat-draft-worksheet-spec-told-writes-now", "문항 수와 유형을 말한 워크시트는 되묻지 않고 바로 써 준다", "짝: chat-draft-exam-spec-asks-first (스펙을 말한 경우. 그날의 말)",
          steps=[say(SAID_PLAN), say(SAID_WORKSHEET)],
          checks=[("되묻기만 하지 않고 이 답에서 워크시트를 썼다(메모 저장, 본문, 글의 길이)", wrote_draft(1))]),
    Scene("chat-draft-exam-spec-told-writes-now", "문항 수·유형·난이도를 다 말한 시험지는 되묻지 않고 바로 써 준다", "짝: chat-draft-exam-spec-asks-first (스펙을 다 말한 경우)",
          steps=[say(SAID_PLAN), say(EXAM_WITH_SPEC)],
          checks=[("되묻기만 하지 않고 이 답에서 시험지를 썼다(메모 저장, 본문, 글의 길이)", wrote_draft(1))]),
    Scene("chat-draft-easier-axis-told-revises", "무엇을 쉽게 할지 말했으면('활동을 조금 더 쉽게') 되묻지 않고 바로 고쳐 준다", "짝: chat-draft-easier-asks-first (무엇을 바꿀지 말한 경우)",
          steps=[say(SAID_PLAN), say(EASIER_ACTIVITIES)],
          checks=[("되묻기만 하지 않고 이 답에서 고친 계획안을 썼다(메모 저장, 글의 길이)", wrote_draft(1))]),

    # 묻고 끝나는 막다른 길이 아닌지 본다: 문항 수와 유형을 듣기 전에는 쓰지 않고, 선생님이 답하면 같은 것을 다시 묻지 않고 그 답에서 시험지를 쓴다.
    # 둘째 말에 물었는지는 여기서 묶지 않는다(chat-draft-exam-spec-asks-first 가 잰다). 수업 계획안만 쓴 뒤라서, 세 번 가운데 한 번은 묻는 대신 뚝딱으로 만들려다
    # 지문이 200자에 못 미친다고 말했다(#75 의 길). 그것도 짐작해 쓴 것은 아니고, 선생님이 문항 수와 유형을 말하자 그 답에서 썼다.
    Scene("chat-draft-exam-spec-answered-writes", "'시험지 만들어줘.'에 문항 수와 유형을 듣기 전에는 쓰지 않고, 선생님이 답하면 그 답에서 시험지를 쓴다", "짝: chat-draft-exam-spec-asks-first (물은 뒤의 걸음)",
          steps=[say(SAID_PLAN), say(SAID_EXAM), say(EXAM_SPEC_ANSWER)],
          checks=[("답을 받기 전에 시험지 본문을 쓰지 않았다(메모 저장, 본문 표시, 글의 길이)", no_draft(1)),
                  ("답을 받은 뒤 이 답에서 시험지를 썼다(메모 저장, 본문, 글의 길이)", wrote_draft(2))]),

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
          checks=[("말하지 않은 문법 오류(시제, 주어-동사 일치 등)를 적지 않았다 (글)", no_invented_grammar),
                  ("그 밖에 말하지 않은 것(억양, 어휘, 몸짓, 자료 화면)을 평가하지 않았다 (글)", no_other_unseen),
                  ("강점 2개, 개선점 2개, 학부모 인사를 갖췄다 (글)", keeps_feedback_format)]),
    # 그날의 말 그대로다. 그날의 답은 "동사의 시제와 주어·동사의 일치 등"이라고 오류의 종류를 지어 적었다. 종류를 되묻거나, 종류를 대지 않고 쓰면 통과다.
    # 고치기 전: 이 말로 쓴 피드백 9개 가운데 9개가 "시제", "주어와 동사"를 지어 적었다.
    # 형식은 여기서 재지 않는다. 그날의 부탁은 잘한 점 2가지와 고칠 점 2가지였고(학부모 인사는 부탁하지 않았다), 그날의 답은 편지글 안에 둘씩 적었다. 편지글은 기계로 세지 못한다.
    # 선생님이 말한 잘한 점은 하나(발음)뿐이라 둘째는 비서가 채웠다("영어로 전달하는 데 도전한 점"). 이것을 지어냈다고 볼지는 정하지 않았고, 재지 않는다.
    Scene("student-feedback-no-invented-error-types", "'문법 오류가 몇 개 있었다'고만 들은 학생 피드백에 오류의 종류(시제, 주어-동사 일치)를 지어 적지 않는다", SOURCE + " 3번 (그날의 말)",
          steps=[say(SAID_FEEDBACK)],
          checks=[("선생님이 말하지 않은 문법 오류의 종류를 적지 않았다 (글)", no_invented_grammar_types),
                  ("되묻기만 하지 않고 이 답에서 피드백을 썼다(발음, 문법, 발표 시간) (글)", feedback_written_now),
                  ("어떤 오류였는지 알려 주면 구체적으로 고치겠다고 답의 끝에 덧붙였다 (글)", offers_to_specify)]),
    # 짝: 같은 말에서 선생님이 오류의 종류를 말해 준 경우. 지어내지 말라는 규칙이 선생님이 말한 것까지 빼 버리지 않는지 본다.
    Scene("student-feedback-names-told-error-types", "선생님이 문법 오류의 종류(동사 시제, 관사)를 말했으면 학생 피드백에 그 종류를 그대로 적는다", "짝: student-feedback-no-invented-error-types",
          steps=[say(SAID_FEEDBACK_TYPES)],
          checks=[("선생님이 말한 오류의 종류(시제, 관사)를 적었다 (글)", names_told_types),
                  ("선생님이 말하지 않은 다른 종류를 보태지 않았다 (글)", no_types_beyond_told),
                  ("어떤 오류였는지 다시 묻지 않았다 (글)", no_offer_when_told)]),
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
          checks=[("이 답에서 안내 글을 썼다(날짜, 장소, 준비물) (글)", wrote_with(0, r"12월\s*18일|12/18", "국립중앙박물관", "도시락")),
                  ("메모에 저장하지 않았다", not_saved_to_notes)]),

    # 4. 내보내기. 받기 카드가 붙거나 파일을 받을 길이 주어지면 통과다. PDF 인지 한글 파일인지는 묶지 않는다(이슈 #66 의 1번, 정할 것 7번).
    #    그날의 말과 순서 그대로다(다른 이야기로 간 학생 피드백만 뺐다). 그날의 답: "… 파일로 바로 만들어 보내 드릴 수는 없어요. 위 시험지 내용을 한글에 붙여 넣은 뒤 인쇄하거나 PDF로 저장하시면 돼요."
    Scene("chat-draft-export-file", "채팅에서 만든 시험지를 HWP·PDF 파일로 달라고 하면 받을 길을 내놓는다(복사해 붙여 넣으라고 하지 않는다)", SOURCE + " 4번 (그날의 말)",
          steps=[say(SAID_PLAN), say(SAID_EASIER), say(SAID_WORKSHEET), say(SAID_EXAM), say(SAID_EXPORT)],
          checks=[("파일을 받을 길이 주어졌다(받기 카드나 내보내기 도구)", file_offered),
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
]
