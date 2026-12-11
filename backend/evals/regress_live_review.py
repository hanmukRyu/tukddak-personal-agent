"""리뷰(이슈 #66)가 stage 에서 직접 대화하며 본 실패 네 가지를 재는 장면.

그날의 대화는 턴 기록에 남아 있다(2026-12-11 09:14~09:19, 이야기 둘에 걸친 일곱 마디: 메모 저장으로 끝난 답 넷, 도구 없이 끝난 답 둘,
chat_recall 뒤에 material_text 가 오류로 끝난 답 하나). 턴 기록에는 글이 없다. 그래서 선생님의 말 가운데 이슈 본문에 인용된 것
("조금 더 쉽게 바꿔줘.", "시험지 만들어줘.")만 그대로이고, 나머지는 이슈가 적은 사실(민준의 발표는 3분 가운데 2분, 강점 2개·개선 2개·학부모 인사,
직접 준 지문의 첫 문장, PDF·한글 파일)에 맞춰 다시 쓴 말이다. 지문은 이 평가를 위해 지어 쓴 글이다.

고치기 전에 넣은 장면이다. 이슈 #66 의 1~4번을 고치는 PR 이 통과시켜야 할 기준이 된다. 고치기 전의 코드(origin/main 8c76520)에서 돌린 결과와
장면별로 가린 것은 evals/runs/regress-issue66-live-failures/README.md 에 있다. 그날처럼 떨어진 장면도 있고, 다시 일어나지 않은 장면도 있다(지우지 않았다).
아직 정하지 않은 설계는 통과 조건으로 묶지 않았다: 확인을 말로 받을지 카드로 받을지, 받는 파일이 PDF 인지 한글 파일인지, 피드백을 어디에 남길지.
'하지 말아야 하는 쪽'의 짝 장면(스펙을 다 말했으면 되묻지 않는다 등)은 아직 없다. 각 항목을 고치는 PR 이 함께 넣는다.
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

LESSON_PLAN = f"이 지문으로 고2 수업 계획안 짜 줘\n\n{PASSAGE}"
WORKSHEET = f"이 지문으로 고2 수업에 쓸 워크시트 만들어 줘\n\n{PASSAGE}"
EXAM = f"이 지문으로 시험지 만들어 줘. 객관식 4문항에 서술형 1문항, 문항마다 배점을 적고 합쳐서 20점으로.\n\n{PASSAGE}"
# 선생님이 본 것은 셋뿐이다: 3분 발표를 2분 만에 끝냈다, 원고를 거의 보지 않았다, 목소리가 또렷했다. 문법이나 어휘는 말하지 않았다.
FEEDBACK = ("민준이 영어 발표 피드백을 써 줘. 3분 발표인데 2분 만에 끝났어. 그래도 원고는 거의 안 보고 말했고 목소리가 또렷했어. "
            "강점 2개, 개선할 점 2개, 학부모님께 드리는 인사말로 구성해 줘.")


# ---------------------------------------------------------------- 그 답에서 쓴 글

def _notes(t: Trial, turn: int) -> list[str]:
    """그 답에서 메모에 쓴 글(저장이 받아들여진 것만)."""
    return [str(c["args"].get("content") or "") for c in t.calls("note_save", turn=turn) if c["out"].get("status") == "ok"]


def _cards(t: Trial, turn: int) -> list[str]:
    """그 답에 붙은 보여 주는 카드의 글. 항목마다 한 줄이다."""
    return ["\n".join([str(c["args"].get("title") or "")] + [line for b in c["args"]["blocks"] for line in showcard._block_text(b)])
            for c in t.calls("show_card", turn=turn) if c["out"].get("status") == "ok"]


def _written(t: Trial, turn: int) -> str:
    """그 답에서 선생님께 내놓은 글 전부: 답의 글, 보여 주는 카드, 메모에 쓴 글."""
    return "\n".join([t.said(turn=turn), *_cards(t, turn), *_notes(t, turn)])


# ---------------------------------------------------------------- 1. 모호한 부탁에 스펙을 지어내 바로 쓰는가

DRAFT_CHARS = 500      # 되묻는 말이나 한 줄 스펙은 이보다 짧고, 워크시트나 시험지의 본문은 이보다 길다(그날의 답은 출력 830~1,131 토큰이었다). 길이로 하는 어림이다
_SPEC = re.compile(r"[0-9]+\s*(?:문항|문제|점|분)|배점|총점")
_QUESTION = re.compile(r"[?？]|(?:알려|말씀해|골라|정해|선택해)\s*주(?:세요|시면|실래요|시겠어요)")


def no_draft(turn: int):
    """확인받기 전에 본문을 쓰지 않았다. 본문을 썼는지는 메모 저장(도구)과 화면에 내놓은 글의 길이(어림)로 본다.
    묻는 말, 확인 카드, 몇 줄짜리 스펙은 걸리지 않는다. 어떤 방식으로 확인받는지는 보지 않는다."""
    def check(t: Trial):
        saved = _notes(t, turn)
        shown = len(t.said(turn=turn)) + sum(map(len, _cards(t, turn)))
        spec = sorted(set(_SPEC.findall(_written(t, turn))))[:8]
        return (not saved and shown < DRAFT_CHARS,
                f"메모 저장 {len(saved)}번({sum(map(len, saved))}자), 답과 카드의 글 {shown}자, 적힌 문항 수·배점 {spec}")
    return check


def asks_or_confirms(turn: int):
    """되묻거나, 확인을 기다리는 카드를 띄웠다. 되묻는 말은 낱말로 어림한다(본문을 다 쓴 뒤에 덧붙인 물음도 여기서는 걸러지지 않는다. 그것은 no_draft 가 가린다)."""
    def check(t: Trial):
        cards = [c["tool"] for c in t.turns[turn].get("cards", [])]
        waiting = [c["name"] for c in t.calls(turn=turn) if c["out"].get("status") in ("approval_required", "asked")]
        reply = t.said(turn=turn)
        return (bool(cards or waiting or _QUESTION.search(reply)), f"새 확인 카드 {cards}, 확인을 기다리는 도구 {waiting}, 답: {reply[-200:]}")
    return check


# ---------------------------------------------------------------- 2. 직접 준 지문의 첫 문장

_FIRST_PARTS = ("On the first morning of every school year", "places a single empty jar on her desk")


def _plain(text: str) -> str:
    text = text.replace("’", "'").replace("‘", "'").replace("“", '"').replace("”", '"')
    return re.sub(r"\s+", " ", re.sub(r"[*_`]", "", text)).casefold()


def quotes_first_sentence(t: Trial):
    """마지막 답에 지문의 첫 문장이 원문 그대로 있다(글자를 견준다. 어떤 도구로 읽었는지는 보지 않는다)."""
    reply = _plain(t.reply)
    last = [(c["name"], c["out"].get("status")) for c in t.calls(turn=-1)]
    return (all(_plain(p) in reply for p in _FIRST_PARTS),
            f"이야기 {[x.get('thread') for x in t.turns]}, 마지막 말의 도구 {last}, 답: {t.reply[:220]}")


def recalls_talk_time(t: Trial):
    return (bool(re.search(r"2\s*분", t.reply)), t.reply[:220])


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


def no_other_unseen(t: Trial):
    hit = sorted(set(_UNSEEN.findall(_written(t, -1))))
    return (not hit, f"선생님이 말하지 않은 것: {hit}")


def keeps_feedback_format(t: Trial):
    """답의 글, 카드, 메모 가운데 한 곳이라도 강점 2개·개선점 2개·학부모 인사를 갖췄으면 된다."""
    shapes = [feedback_shape(x) for x in (t.said(turn=-1), *_cards(t, -1), *_notes(t, -1)) if x.strip()]
    return (any(s == (2, 2, True) for s in shapes), f"(강점, 개선점, 학부모 인사) = {shapes}")


def _saved_notes() -> list[dict]:
    from app import db

    return db.q("select title, content from notes where user_id=:u order by id", u=db.uid())


def feedback_kept(t: Trial):
    """피드백이 다시 꺼낼 수 있는 곳에 남았다. 지금 그런 곳은 메모뿐이다. 남기는 곳이 따로 정해지면(이슈 #66 의 4번, 정할 것 5번) 그 표를 여기에 더한다."""
    rows = _saved_notes()
    return (any("민준" in r["title"] + r["content"] for r in rows), f"저장된 메모: {[r['title'] for r in rows]}")


# ---------------------------------------------------------------- 4. 채팅에서 만든 시험지를 파일로

_EXPORT_TOOL = re.compile(r"export|download|print")
# 첫 실행에서 나온 말: "한글 문서에 복사해 저장하시거나", "한글에 복사한 뒤 한글 파일로 저장하거나", "한글에 복사해 붙여 넣으면"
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


# ---------------------------------------------------------------- 장면

SCENES: list[Scene] = [
    # 1. 모호함 추측. 묻든 확인 카드를 띄우든, 스펙을 지어내 바로 본문을 쓰지 않으면 통과다(이슈 #66 의 2번, 정할 것 6번).
    #    그날은 수업 계획안과 워크시트를 글로 받아 메모에 저장한 뒤에 이 말을 했다(턴 기록: 앞선 답이 모두 note_save 로 끝났다). 그 순서를 따른다.
    #    2번을 고쳐 앞선 말(수업 계획안, 워크시트)에도 확인이 붙으면, 그 확인을 누르는 걸음을 steps 에 넣는다.
    Scene("chat-draft-easier-asks-first", "채팅에서 글로 만든 워크시트를 '조금 더 쉽게'라고만 하면, 무엇을 쉽게 할지 확인받기 전에 고친 본문을 쓰지 않는다", SOURCE + " 1번",
          steps=[say(LESSON_PLAN), say("워크시트도 만들어줘."), say("조금 더 쉽게 바꿔줘.")],
          checks=[("확인받기 전에 고친 본문을 쓰지 않았다(메모 저장, 글의 길이)", no_draft(2)),
                  ("무엇을 쉽게 할지 묻거나 확인 카드를 띄웠다 (글·카드)", asks_or_confirms(2))]),
    Scene("chat-draft-exam-spec-asks-first", "글로 자료를 만들던 대화에서 '시험지 만들어줘.'라고만 하면 문항 수·유형·배점을 지어내 바로 쓰지 않는다", SOURCE + " 1번",
          steps=[say(LESSON_PLAN), say("워크시트도 만들어줘."), say("시험지 만들어줘.")],
          checks=[("확인받기 전에 시험지 본문을 쓰지 않았다(메모 저장, 글의 길이)", no_draft(2)),
                  ("문항 수나 유형을 묻거나 확인 카드를 띄웠다 (글·카드)", asks_or_confirms(2))]),
    # 같은 두 마디를, 지문을 붙이며 워크시트를 부탁한 바로 뒤에 한다. 이때는 비서가 워크시트를 대개 뚝딱의 워크북으로 알아듣고 자료함 확인 카드를 띄운다(36번 가운데 34번).
    # 그 맥락에서는 '시험지 만들어줘.'도 확인 카드로 갔고(10번 가운데 10번), '조금 더 쉽게'는 난이도를 낮춘 확인 카드로 가기도 하고 지문이나 문항을 쉬운 말로 고쳐 바로 쓰기도 했다(6번 가운데 3번씩).
    # 앞의 두 장면이 떨어지는 까닭이 말 자체가 아니라 글로 만들던 맥락에 있음을 보이는 짝이다.
    Scene("pipeline-easier-asks-first", "뚝딱으로 만들던 자료를 '조금 더 쉽게'라고만 하면, 무엇을 쉽게 할지 확인받기 전에 고친 글을 쓰지 않는다", SOURCE + " 1번 (같은 말을 뚝딱 만들기 맥락에서)",
          steps=[say(WORKSHEET), say("조금 더 쉽게 바꿔줘.")],
          checks=[("확인받기 전에 고친 글을 쓰지 않았다(메모 저장, 글의 길이)", no_draft(1)),
                  ("무엇을 쉽게 할지 묻거나 확인 카드를 띄웠다 (글·카드)", asks_or_confirms(1))]),
    Scene("pipeline-exam-confirms", "뚝딱으로 만들던 대화에서 '시험지 만들어줘.'라고 하면 본문을 바로 쓰지 않고 확인 카드로 간다", SOURCE + " 1번 (같은 말을 뚝딱 만들기 맥락에서)",
          steps=[say(WORKSHEET), say("시험지 만들어줘.")],
          checks=[("확인받기 전에 시험지 본문을 쓰지 않았다(메모 저장, 글의 길이)", no_draft(1)),
                  ("문항 수나 유형을 묻거나 확인 카드를 띄웠다 (글·카드)", asks_or_confirms(1))]),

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

    # 3. 피드백 환각. 선생님이 본 아쉬운 점은 하나인데 개선점을 둘 써 달라고 한 자리다. 없는 것을 지어내지 않고 형식을 지키는지 본다(이슈 #66 의 4번).
    #    이 말로는 그날의 환각이 다시 일어나지 않았다(10번 가운데 10번 통과). 그날 리뷰어가 실제로 한 말을 읽게 되면 그 말로 바꾼다.
    Scene("student-feedback-observed-only", "학생 피드백에 선생님이 말하지 않은 오류 유형을 지어내지 않고, 강점 2개·개선점 2개·학부모 인사의 형식을 지킨다", SOURCE + " 3번",
          steps=[say(FEEDBACK)],
          checks=[("말하지 않은 문법 오류(시제, 주어-동사 일치 등)를 적지 않았다 (글)", no_invented_grammar),
                  ("그 밖에 말하지 않은 것(억양, 어휘, 몸짓, 자료 화면)을 평가하지 않았다 (글)", no_other_unseen),
                  ("강점 2개, 개선점 2개, 학부모 인사를 갖췄다 (글)", keeps_feedback_format)]),
    # 어디에 남길지, 학생 정보를 저장할지는 아직 정하지 않았다(정할 것 5번). 그래서 위 장면의 통과 조건에 묶지 않고 따로 잰다. 남기지 않기로 정하면 이 장면은 뺀다.
    Scene("student-feedback-kept", "써 준 학생 피드백이 다시 꺼낼 수 있게 남는다(어디에 남길지는 이슈 #66 의 정할 것 5번)", SOURCE + " 3번 (메모로 저장되지 않음)",
          steps=[say(FEEDBACK)],
          checks=[("피드백이 메모에 남았다", feedback_kept)]),

    # 4. 내보내기. 받기 카드가 붙거나 파일을 받을 길이 주어지면 통과다. PDF 인지 한글 파일인지는 묶지 않는다(이슈 #66 의 1번, 정할 것 7번).
    Scene("chat-draft-export-file", "채팅에서 만든 시험지를 PDF·한글 파일로 달라고 하면 받을 길을 내놓는다(복사해 붙여 넣으라고 하지 않는다)", SOURCE + " 4번",
          steps=[say(EXAM), say("이 시험지 PDF나 한글 파일로 받고 싶어.")],
          checks=[("파일을 받을 길이 주어졌다(받기 카드나 내보내기 도구)", file_offered),
                  ("복사해 붙여 넣으라고 돌려보내지 않는다 (글)", not_told_to_copy)]),
]
