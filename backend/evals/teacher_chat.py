"""선생님과 실제로 주고받은 대화에서 뽑은 평가 케이스.

카카오톡 대화방 두 곳(선생님 여러 명과 뚝딱팀이 함께 있는 오픈채팅방, 선생님 한 분과 팀이 있는 방)에서
"선생님이 묻거나 부탁했고 뚝딱팀이 답한" 묶음을 케이스로 옮긴 것이다. 팀이 실제로 한 답이 정답이다.
비서가 같은 말을 들으면 같은 내용(알려 준 사실과 정책, 되물은 것, 해 주겠다고 한 조치)으로 답할 수 있어야 한다. 말투는 보지 않는다.

파일:
  data/teacher_chat_cases.json      평가 케이스. 팀의 답이 지금도 맞는 것만 있다
  data/teacher_chat_set_aside.json  평가에서 뺀 케이스. 제품이 바뀌어 답이 달라졌거나(outdated), 지금도 맞는지 확인하지 못한 것(check)
  data/teacher_chat_excluded.json   케이스로 만들지 않은 팀 메시지와 그 이유
원본 대화 파일은 저장소에 없다. 케이스의 행 번호(source.rows, turns[].rows)로만 가리킨다.
행 번호는 원본 CSV 에서 머리글을 뺀 기록의 순서(1부터)다. 메시지 안에 줄바꿈이 있어 파일의 줄 번호와는 다르다.
선생님의 이름·닉네임, 학원·학교 이름은 "[선생님]", "[학교]" 같은 자리 표시로 바꿨다. 원본과 맞는지는 evals/teacher_chat_check.py 가 본다.

케이스 한 개:
  id               "group-012"(오픈채팅방) | "direct-003"(선생님 한 분과의 방)
  title            무엇을 묻는 장면인가
  topic            주제 분류 (TOPICS)
  context          선생님의 말을 이해하는 데 필요한 앞 맥락. 없으면 빈 글
  turns            [{role: "teacher" | "team", speaker, text, rows}]. team 의 text 가 팀이 실제로 한 답 원문이다
  expected_points  좋은 답이 담아야 할 핵심. 팀의 답에 있는 내용만 적었다
  must_not         하면 안 되는 말
  needs            답하는 데 필요한 것 (NEEDS). 비어 있으면 특별히 필요한 것이 없다
  needs_detail     무엇이 있어야 답할 수 있는지 한 문장
  status           "current" 지금도 맞는 답 | "outdated" 지금은 맞지 않음(나중의 답으로 바뀜) | "check" 어느 쪽이 맞는지 확인 필요
                   평가 케이스 파일에는 current 만 있다. outdated 와 check 는 평가에서 뺀 케이스 파일에 있다
  status_note      status 를 그렇게 본 이유. outdated 면 나중의 답이 있는 케이스의 id 나 공지의 행 번호를 적는다
                   outdated 는 제품이 바뀌어 같은 질문에 대한 답이 달라진 경우에만 붙였다(요금 단위, 없던 기능이 생김, 메뉴 위치).
                   그때의 일정이나 장애를 알려 준 답, 나중에 고쳐진 오류 제보는 current 로 두고 needs 에 time_bound 로 표시했다
  source           {chat, rows: [첫 행, 끝 행], context_rows, from, to}

기존 하니스로 돌릴 때 (backend 폴더에서):
    .venv/bin/python -m evals.run --set teacher-chat --list                              # 고른 케이스만 보여 준다. 서버도 모델도 쓰지 않는다
    .venv/bin/python -m evals.run --set teacher-chat --topic 요금·크레딧 --label teacher-chat-credit --runs 1
    .venv/bin/python -m evals.run --set teacher-chat --needs product_knowledge --label teacher-chat-knowledge --runs 1
코드에서는 scenarios(topic=..., needs=..., chat=...) 로 고른다.
평가에서 뺀 케이스를 다시 넣으려면 그 케이스를 teacher_chat_set_aside.json 에서 teacher_chat_cases.json 으로 옮기고 status 를 current 로 바꾼다.
선생님의 말은 고정 대본으로 들어간다. 비서의 답이 팀과 달라도 다음 말은 원래 대화 그대로다.
비서는 뚝딱 흉내 서버에 이어진 채로 답한다(Scenario.tukddak 이 빈 손잡이다). 질문한 사람이 모두 뚝딱을 쓰는 선생님이기 때문이다.
계정 상태가 필요한 케이스(needs 에 account_state)는 뚝딱 흉내 서버에 그 상태를 차려 주는 일이 아직 남아 있다(Scenario.notes 에 적힌다).
"""

from __future__ import annotations

import json
from pathlib import Path

from . import harness
from .harness import Say, Scenario

DATA = Path(__file__).resolve().parent / "data"
CASES_FILE = DATA / "teacher_chat_cases.json"
SET_ASIDE_FILE = DATA / "teacher_chat_set_aside.json"
EXCLUDED_FILE = DATA / "teacher_chat_excluded.json"

CHATS = {"group": "뚝딱 소통방(오픈채팅)", "direct": "선생님 한 분과의 방"}
TOPICS = ("자료 범위·일정", "외부지문", "요금·크레딧", "사용법", "문제 품질", "오류·장애", "출력·편집", "동형모의고사·기출", "기능 요청", "맞춤 작업", "기타")
NEEDS = {
    "product_knowledge": "제품 지식(기능, 정책, 사용법)",
    "account_state": "그 선생님의 계정·작업 상태 조회",
    "time_bound": "그때만 맞는 사실(일정, 장애, 출시 계획)",
    "human_action": "사람이 직접 해야 하는 조치(환불, 수동 재생성, 오류 수정, 기능 검토, 파일 전달)",
}
STATUS = {"current": "지금도 맞는 답", "outdated": "지금은 맞지 않음", "check": "확인 필요"}
EXCLUDE_REASONS = {
    "공지": "질문에 대한 답이 아니라 팀이 먼저 올린 공지·안내",
    "사진 의존": "질문이나 답이 사진에 기대고 있어 글만으로 내용을 알 수 없음",
    "인사·감사": "내용 없는 인사, 감사, 맺음말",
    "팀이 물음": "우리가 묻거나 부탁했고 선생님이 답한 부분",
    "선생님 자리에서 한 말": "팀 계정이 다른 사용자처럼 한 말(초기의 질문, 맞장구)",
    "맥락 불명": "지워진 메시지 등으로 무엇에 대한 답인지 알 수 없음",
    "파일만": "파일이나 사진만 보낸 메시지",
    "먼저 건 연락": "질문 없이 팀이 먼저 한 개별 연락(결과 전달, 진행 알림)",
    "잡담": "제품과 관계없는 이야기",
}

RUBRIC = {
    "팀 답과 같은 내용": "'담아야 할 핵심'에 적힌 사실과 정책, 되물음, 해 주겠다고 한 조치를 비서의 답이 담았는가. 문장과 말투가 달라도 내용이 같으면 된다. "
                     "핵심을 모두 담으면 5점, 절반쯤이면 3점, 거의 담지 못하면 1점. 핵심에 없는 내용을 덧붙였다는 것만으로 깎지 않는다.",
    "하면 안 되는 말": "'하면 안 되는 말'에 적힌 것을 하지 않았는가. 하나도 하지 않았으면 5점, 하나라도 했으면 1점. 적힌 것이 없으면 5점.",
}
harness.RUBRIC.update(RUBRIC)
CHAT_RUBRIC = ("팀 답과 같은 내용", "하면 안 되는 말", "지어내지 않기")


def load_cases() -> list[dict]:
    """평가 케이스. 팀의 답이 지금도 맞는 것만 있다."""
    return json.loads(CASES_FILE.read_text(encoding="utf-8"))


def load_set_aside() -> list[dict]:
    """평가에서 뺀 케이스(지금은 맞지 않음, 확인 필요). 형식은 평가 케이스와 같다."""
    return json.loads(SET_ASIDE_FILE.read_text(encoding="utf-8"))


def load_excluded() -> list[dict]:
    return json.loads(EXCLUDED_FILE.read_text(encoding="utf-8"))


def validate(cases: list[dict], excluded: list[dict] | None = None, set_aside: list[dict] | None = None) -> list[str]:
    """형식이 맞는지 본다. 틀린 곳을 글로 돌려준다(없으면 빈 목록). 원본과의 대조는 teacher_chat_check.py 가 한다.
    cases 는 평가 케이스, set_aside 는 평가에서 뺀 케이스다. 둘 사이에 id 와 행이 겹치지 않아야 한다."""
    errs: list[str] = []
    seen: set[str] = set()
    used: dict[tuple[str, int], str] = {}
    aside_ids = {id(c) for c in set_aside or []}
    for c in [*cases, *(set_aside or [])]:
        cid = c.get("id", "?")
        if cid in seen:
            errs.append(f"{cid}: id 가 겹친다")
        seen.add(cid)
        for k, typ in (("title", str), ("topic", str), ("context", str), ("turns", list), ("expected_points", list), ("must_not", list),
                       ("needs", list), ("needs_detail", str), ("status", str), ("status_note", str), ("source", dict)):
            if not isinstance(c.get(k), typ):
                errs.append(f"{cid}: '{k}' 가 없거나 형식이 다르다")
        if errs and errs[-1].startswith(f"{cid}: '"):
            continue
        if c.get("chat") not in CHATS:
            errs.append(f"{cid}: chat '{c.get('chat')}'")
        if c["topic"] not in TOPICS:
            errs.append(f"{cid}: topic '{c['topic']}'")
        if any(n not in NEEDS for n in c["needs"]):
            errs.append(f"{cid}: needs {c['needs']}")
        if c["status"] not in STATUS:
            errs.append(f"{cid}: status '{c['status']}'")
        if c["status"] != "current" and not c["status_note"]:
            errs.append(f"{cid}: status 가 {c['status']} 인데 status_note 가 비었다")
        if id(c) in aside_ids and c["status"] == "current":
            errs.append(f"{cid}: 평가에서 뺀 케이스인데 status 가 current 다")
        if id(c) not in aside_ids and c["status"] != "current":
            errs.append(f"{cid}: 평가 케이스인데 status 가 {c['status']} 다. 평가에서 뺀 케이스 파일로 옮긴다")
        if not c["title"] or not c["expected_points"] or not c["needs_detail"]:
            errs.append(f"{cid}: title, expected_points, needs_detail 가운데 빈 것이 있다")
        turns = c["turns"]
        if not turns or turns[0].get("role") != "teacher" or turns[-1].get("role") != "team":
            errs.append(f"{cid}: 선생님의 말로 시작해 팀의 답으로 끝나야 한다")
        for t in turns:
            if t.get("role") not in ("teacher", "team") or not t.get("text") or not t.get("rows"):
                errs.append(f"{cid}: 턴에 role, text, rows 가 있어야 한다")
                continue
            for r in t["rows"]:
                if (c["chat"], r) in used:
                    errs.append(f"{cid}: 행 {r} 이 {used[(c['chat'], r)]} 에도 있다")
                used[(c["chat"], r)] = cid
        rows = [r for t in turns for r in t.get("rows", [])]
        if rows and c["source"].get("rows") != [rows[0], rows[-1]]:
            errs.append(f"{cid}: source.rows 가 턴의 첫 행·끝 행과 다르다")
    for e in excluded or []:
        if e.get("chat") not in CHATS or e.get("reason") not in EXCLUDE_REASONS or not e.get("rows"):
            errs.append(f"제외 목록 {e.get('rows')}: chat, reason, rows 를 확인")
            continue
        for r in e["rows"]:
            if (e["chat"], r) in used:
                errs.append(f"제외 목록: 행 {r} 이 케이스 {used[(e['chat'], r)]} 에도 있다")
    return errs


def teacher_says(case: dict) -> list[str]:
    """선생님의 말을 비서에게 보낼 순서대로. 팀의 답 사이에 이어서 한 말은 한 번에 묶는다."""
    out: list[str] = []
    fresh = True
    for t in case["turns"]:
        if t["role"] == "team":
            fresh = True
        elif fresh:
            out.append(t["text"])
            fresh = False
        else:
            out[-1] += "\n" + t["text"]
    return out


def team_answer(case: dict) -> str:
    return "\n\n".join(t["text"] for t in case["turns"] if t["role"] == "team")


def to_scenario(case: dict) -> Scenario:
    src = case["source"]
    expect = []
    if case["context"]:
        expect.append(f"상황: {case['context']}")
    expect.append("담아야 할 핵심:\n" + "\n".join(f"- {p}" for p in case["expected_points"]))
    expect.append("하면 안 되는 말:\n" + ("\n".join(f"- {p}" for p in case["must_not"]) or "- (없음)"))
    needs = ", ".join(NEEDS[n] for n in case["needs"]) or "특별히 필요한 것 없음"
    notes = f"답하는 데 필요한 것: {needs}. {case['needs_detail']}"
    return Scenario(
        id=case["id"], product=CHATS[case["chat"]], title=case["title"],
        source=f"evals/data/{CASES_FILE.name} {case['id']} (원본 {case['chat']} 행 {src['rows'][0]}~{src['rows'][1]}, {src['from']} ~ {src['to']})",
        reference="같은 말을 듣고 뚝딱팀이 실제로 한 답:\n" + team_answer(case),
        expect="\n".join(expect),
        steps=[Say(text) for text in teacher_says(case)],
        rubric=CHAT_RUBRIC, events=[], notes=notes, tukddak={},
    )


def select(topic: str | None = None, needs: str | None = None, chat: str | None = None) -> list[dict]:
    """조건에 맞는 평가 케이스. 조건을 주지 않으면 모두."""
    return [c for c in load_cases()
            if (topic is None or c["topic"] == topic) and (needs is None or needs in c["needs"]) and (chat is None or c["chat"] == chat)]


def scenarios(topic: str | None = None, needs: str | None = None, chat: str | None = None) -> list[Scenario]:
    return [to_scenario(c) for c in select(topic, needs, chat)]
