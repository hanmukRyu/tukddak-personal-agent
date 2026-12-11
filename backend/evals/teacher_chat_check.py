"""선생님 대화 케이스(evals/data/teacher_chat_*.json)를 원본 대화 파일과 대조한다. 모델을 부르지 않는다.

사용법 (backend 폴더에서. 원본 CSV 는 저장소 밖에 둔다):
    .venv/bin/python -m evals.teacher_chat_check --group <오픈채팅방.csv> --direct <선생님 한 분과의 방.csv> --direct-teacher <그 방에서 선생님의 표시 이름> \\
        --also <본문에만 나오는 실명·학교·지역 ...>
    .venv/bin/python -m evals.teacher_chat_check          # 원본 없이: 형식과 하니스로 불러오기만 본다

평가 케이스(teacher_chat_cases.json)와 평가에서 뺀 케이스(teacher_chat_set_aside.json)를 함께 본다. 둘 다 저장소에 있고 원본에서 나온 글이기 때문이다.

보는 것:
  형식        모든 케이스가 정해진 형식이고, 평가 케이스는 기존 하니스의 Scenario 로 바뀐다. 평가 케이스에는 지금도 맞는 답만 있다
  빠짐 없음   우리가 쓴 모든 메시지가 평가 케이스나 평가에서 뺀 케이스에 들어 있거나, 뺀 이유와 함께 제외 목록에 있다
  원문 그대로 턴의 글이 그 행의 원문과 같다(자리 표시로 바꾼 곳과 줄인 곳만 다르다). 팀의 턴은 팀이 쓴 행, 선생님의 턴은 선생님이 쓴 행이다
  식별 정보   원본에 나온 사람 이름(보낸 사람, 들어온 사람, 초대된 사람)과 전화번호·메일, "○○님·○○쌤"처럼 이름으로 부른 말이 데이터셋에 없다.
              보낸 사람 이름에 없는 실명(본문에서만 부른 이름, 학교 이름)은 --also 로 따로 준다

누가 "우리"인가: 오픈채팅방에서는 이름에 "뚝딱"이 들어간 계정, 선생님 한 분과의 방에서는 --direct-teacher 로 준 이름을 뺀 모두.
"""

from __future__ import annotations

import argparse
import csv
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from evals import teacher_chat as tc  # noqa: E402

BOT = "오픈채팅봇"
SYSTEM = re.compile(r"님이 (들어왔습니다|나갔습니다)|님을 초대했습니다|^메시지가 삭제되었습니다|방장이 오픈채팅봇|내보냈습니다|가려졌습니다|부방장이 되었습니다")
PLACEHOLDER = re.compile(r"\[[^\]\n]{1,12}\]|\(파일: [^\n]*\)|\((?:사진|동영상|이모티콘|생략)[^)\n]*\)")
NAME_CALL = re.compile(r"(?<![가-힣])([가-힣]{2,4})(님|쌤|씨(?![가-힣]))")
# 사람 이름이 아닌데 '님' 앞에 오는 말
NOT_NAMES = ("선생", "원장", "강사", "방장", "팀장", "대표", "교수", "고객", "학부모", "부모", "어머", "아버", "개발자", "디자이너", "담당자", "관리자",
             "사용자", "이용자", "구매자", "작성자", "분들", "모든", "여러", "손", "하느", "따", "아드", "기사", "실장", "부원장", "조교", "팀원", "학생", "회원", "운영자")
PHONE = re.compile(r"01[016789][-.\s]?\d{3,4}[-.\s]?\d{4}|0\d{1,2}-\d{3,4}-\d{4}")
MAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+")


def read(path: str) -> dict[int, dict]:
    with open(path, encoding="utf-8-sig", newline="") as f:
        rows = list(csv.reader(f))[1:]
    return {i: {"at": r[0], "user": r[1], "text": r[2].strip()} for i, r in enumerate(rows, 1)}


def is_system(m: dict) -> bool:
    head = m["text"].split("\n")[0]
    return m["user"] in ("", BOT) or (bool(SYSTEM.search(head)) and len(m["text"]) < 300 and m["text"].count("\n") < 4)


def squash(s: str) -> str:
    return re.sub(r"\s+", "", s)


def same_text(shown: str, original: str) -> bool:
    """자리 표시와 줄임 표시를 뺀 나머지 조각이 원문에 순서대로 다 들어 있는가."""
    src, pos = squash(original), 0
    for piece in PLACEHOLDER.split(shown):
        piece = squash(piece)
        if not piece:
            continue
        k = src.find(piece, pos)
        if k < 0:
            return False
        pos = k + len(piece)
    return True


def names_in(data: dict[int, dict], team: set[str]) -> set[str]:
    """원본에 나온 사람 이름: 보낸 사람, 들어오거나 나간 사람, 초대한·초대된 사람. 팀 계정 이름은 뺀다(오픈채팅방의 팀 계정 이름은 사람 이름이 아니다)."""
    out = {m["user"] for m in data.values()}
    for m in data.values():
        head = m["text"].split("\n")[0]
        if SYSTEM.search(head):
            out.update(re.findall(r"([^\s,][^,]*?)님(?:이|을|과|,)", head))
    return {n.strip() for n in out if n.strip() and n != BOT} - team


# 닉네임 조각 가운데 사람을 가리키지 않는 말. "생각이 많은 스카피"의 "많은", "경기/영어/홍길동"의 "영어" 같은 것
NOT_NAME_PARTS = ("영어", "국어", "강사", "경기", "충남", "천안")


def name_patterns(name: str) -> list[re.Pattern]:
    """이름 하나를 데이터셋에서 찾을 정규식들. 짧거나 흔한 낱말과 겹칠 수 있는 이름은 '님·쌤·씨'가 붙거나 @ 로 불렸을 때만 센다."""
    pats = []
    core = re.sub(r"[^\w가-힣 ]", "", name).strip()
    if len(core) < 2:
        return pats
    call = r"\s?(?:님|쌤|씨|선생님)"
    if len(core) >= 3:
        pats.append(re.compile(re.escape(core) if re.search(r"[가-힣]", core) else rf"(?<![A-Za-z]){re.escape(core)}(?![A-Za-z])"))
    else:
        pats.append(re.compile(rf"(?:@{re.escape(core)}|{re.escape(core)}{call})"))
    if re.fullmatch(r"[가-힣]{3}", core):                 # 성을 뗀 이름
        pats.append(re.compile(rf"(?:@|(?<![가-힣])){re.escape(core[1:])}{call}"))
    for part in re.split(r"[^\w가-힣]+", name):           # '고구마 먹는 춘식이' → '춘식이님', '지역/과목/이름' → '이름 선생님'
        if len(part) >= 2 and part != core and part not in NOT_NAME_PARTS and not part.endswith(("는", "은", "운")):
            pats.append(re.compile(rf"(?<![가-힣A-Za-z]){re.escape(part)}{call}"))
    return pats


def dataset_texts(cases: list[dict], excluded: list[dict]) -> list[tuple[str, str]]:
    out = []
    for c in cases:
        parts = [c["title"], c["context"], c["needs_detail"], c["status_note"], c.get("note", ""), *c["expected_points"], *c["must_not"], *(t["text"] for t in c["turns"])]
        out.append((c["id"], "\n".join(parts)))
    out += [(f"제외 {e['chat']} {e['rows'][0]}", e.get("note", "")) for e in excluded]
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--group")
    ap.add_argument("--direct")
    ap.add_argument("--direct-teacher", default="")
    ap.add_argument("--also", nargs="*", default=[], help="보낸 사람 이름에는 없고 본문에만 나오는 이름·학교·지역. 데이터셋에 이 글자가 있으면 걸린다")
    args = ap.parse_args()

    evals, aside, excluded = tc.load_cases(), tc.load_set_aside(), tc.load_excluded()
    cases = evals + aside          # 원본과의 대조와 식별 정보 검사는 평가에서 뺀 케이스까지 본다
    fails: list[str] = []

    errs = tc.validate(evals, excluded, aside)
    made = [tc.to_scenario(c) for c in evals]
    empty = [s.id for s in made if not s.steps]
    print(f"[형식] 평가 케이스 {len(evals)}개, 평가에서 뺀 케이스 {len(aside)}개, 제외 묶음 {len(excluded)}개. 형식 오류 {len(errs)}개. "
          f"Scenario 로 바뀐 것 {len(made)}개(선생님의 말이 없는 것 {len(empty)}개)")
    fails += errs + [f"{i}: 선생님의 말이 없다" for i in empty]

    sources = {"group": args.group, "direct": args.direct}
    if not any(sources.values()):
        print("원본을 주지 않아 대조는 건너뛴다")
    names: set[str] = set()
    for chat, path in sources.items():
        if not path:
            continue
        data = read(path)
        if chat == "group":
            team = {m["user"] for m in data.values() if "뚝딱" in m["user"]}
        else:
            if not args.direct_teacher:
                print("--direct-teacher 가 필요하다")
                return 2
            team = {m["user"] for m in data.values()} - {args.direct_teacher, "", BOT}
        ours = {i for i, m in data.items() if m["user"] in team and not is_system(m)}
        mine = [c for c in cases if c["chat"] == chat]

        def rows_of(group: list[dict]) -> set[int]:
            return {r for c in group for t in c["turns"] for r in t["rows"]} | {r for c in group for r in c["source"].get("context_rows", [])}

        in_eval = rows_of([c for c in evals if c["chat"] == chat])
        in_case = rows_of(mine)
        out = {r for e in excluded if e["chat"] == chat for r in e["rows"]}
        missing = sorted(ours - in_case - out)
        print(f"[빠짐 없음] {chat}: 우리가 쓴 메시지 {len(ours)}개 = 평가 케이스에 든 것 {len(ours & in_eval)}개 + 평가에서 뺀 케이스에 든 것 {len(ours & in_case - in_eval)}개 "
              f"+ 제외 목록 {len(ours & out - in_case)}개 + 빠진 것 {len(missing)}개")
        if missing:
            fails.append(f"{chat}: 다뤄지지 않은 우리 메시지 {missing}")

        bad_text, bad_role = [], []
        for c in mine:
            for t in c["turns"]:
                if any(r not in data for r in t["rows"]):
                    bad_text.append(f"{c['id']} 행 {t['rows']} (없는 행)")
                    continue
                if not same_text(t["text"], "\n".join(data[r]["text"] for r in t["rows"])):
                    bad_text.append(f"{c['id']} 행 {t['rows'][0]}~{t['rows'][-1]}")
                for r in t["rows"]:
                    by_team = data[r]["user"] in team
                    # 오픈채팅방의 "에이전트" 계정들은 초기에 다른 사용자처럼 묻기도 했다. 그런 행은 선생님의 턴에 올 수 있다
                    if (t["role"] == "team" and not by_team) or (t["role"] == "teacher" and by_team and "에이전트" not in data[r]["user"]):
                        bad_role.append(f"{c['id']} 행 {r}")
        print(f"[원문 그대로] {chat}: 원문과 다른 턴 {len(bad_text)}개, 말한 쪽이 맞지 않는 행 {len(bad_role)}개")
        fails += [f"원문과 다름: {x}" for x in bad_text] + [f"말한 쪽이 다름: {x}" for x in bad_role]
        names |= names_in(data, team if chat == "group" else set())

    texts = dataset_texts(cases, excluded)
    hits: list[str] = []
    if names:
        skipped = sorted(n for n in names if not name_patterns(n))
        for n in sorted(names):
            for p in name_patterns(n):
                hits += [f"{cid}: 원본에 나온 이름 ({m.group(0)})" for cid, text in texts for m in p.finditer(text)]
        print(f"[식별 정보] 원본에 나온 이름 {len(names)}개로 검사. 한 글자이거나 기호뿐이라 찾지 않은 이름 {len(skipped)}개")
    hits += [f"{cid}: 따로 준 이름 ({w})" for w in args.also for cid, text in texts if w in text]
    for cid, text in texts:
        hits += [f"{cid}: 전화번호 ({m.group(0)})" for m in PHONE.finditer(text)]
        hits += [f"{cid}: 메일 ({m.group(0)})" for m in MAIL.finditer(text)]
        for m in NAME_CALL.finditer(text):
            if not any(m.group(1).endswith(t) or m.group(1).startswith(t) for t in NOT_NAMES):
                hits.append(f"{cid}: 이름으로 부른 듯한 말 ({m.group(0)})")
    hits = list(dict.fromkeys(hits))
    print(f"[식별 정보] 걸린 곳 {len(hits)}개")
    fails += hits

    for f in fails[:80]:
        print(" -", f)
    if len(fails) > 80:
        print(f" ... 외 {len(fails) - 80}개")
    print("통과" if not fails else f"실패 {len(fails)}개")
    return 0 if not fails else 1


if __name__ == "__main__":
    raise SystemExit(main())
