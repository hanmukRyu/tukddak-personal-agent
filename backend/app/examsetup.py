"""기출 한 부로 학교 초기 세팅.

선생님이 학교 기출 시험지를 보내면 비서가 그 학교의 초기 세팅을 돕는다.
- prepare: 자료 담당이 읽어 둔 머리말(학교, 학년, 시험)로 확인 카드 한 장을 준비한다. 선생님의 확인은 이 한 번뿐이다.
- start: 확인하면 폴더를 잡고(없으면 만들고 있으면 그대로 쓴다) 기출을 뚝딱에 올려 문항 추출을 맡긴다.
- poll / finish: 추출과 출제 분석을 지켜보다가, 끝나면 선생님의 확인을 기다리지 않고 결과를 기억한다(exam_setups 표).
  분석 결과는 선생님의 선택이 아니라 사실이기 때문이다. 대화를 닫아도 남는다.
- defaults: 다음에 문제를 만들 때 이 기억이 기본값이 된다(generation.plan 이 '선생님이 이번에 말한 것' 바로 다음에 읽는다).

기억은 정해진 칸으로만 넣는다(유형 번호, 문항 수, 난이도 건수). 문장으로 된 기억이 아니라서 자료 속 글이 섞일 수 없다.
뚝딱 웹의 '문제 유형'과 '자주 쓰는 조합' 설정에는 쓰지 않는다.
"""

from __future__ import annotations

import logging
import os
import time
import traceback
import uuid
from collections import Counter
from typing import Any, TypedDict

from . import db, generation, materials, tukddak
from .gateway import Ctx, Refused
from .tukddak import LoginExpired, NotConnected, TukddakError

log = logging.getLogger("examsetup")

# 뚝딱이 기출 문항마다 가늠한 난이도를 변형문제의 난이도로 옮기는 규칙. 뚝딱의 동형모의고사가 쓰는 표(SCHOOL_DIFFICULTY_CROSSWALK)와 같다.
# 한 학교의 기출로 잰 값이고 변형문제에 그대로 맞는지는 아직 확정되지 않았다. 바꾸려면 이 한 줄만 고친다.
DIFFICULTY_CROSSWALK = {"하": "하", "중": "상", "상": "상"}
DIFFICULTY_CLOSE = 0.6            # 둘째로 많은 난이도가 가장 많은 것의 이만큼 이상이면 함께 켠다(중 7 · 하 5 처럼 비슷하게 갈린 시험)
TYPE_ON_FROM = 2                  # 이만큼 나온 유형부터 켠다. 한 번 나온 유형은 꺼 둔 채 보여 준다
MIN_QUESTIONS = 10                # 뚝딱의 출제 분석은 근거 문항이 이보다 적으면 받지 않는다
MAX_PDF_PAGES = 30                # 뚝딱의 문항 추출이 받는 PDF 의 쪽 수
KINDS = {"pdf": ("pdf", "application/pdf", "pdf"), "image": ("image", "image/jpeg", "jpg"), "hwpx": ("hwpx", "application/hwp+zip", "hwpx")}
POLL_SEC = float(os.getenv("EXAM_SETUP_POLL_SEC", "4"))
MAX_WATCH_SEC = float(os.getenv("EXAM_SETUP_MAX_WATCH_SEC", "2400"))     # 지켜보기의 끝(40분). 추출은 1~3분, 분석은 1~7분쯤 걸린다
MISSING_READS = 8
TOOL = "tukddak_exam_setup"
ORDER = ("상", "중", "하")


# ---------------------------------------------------------------- 분석 결과에서 세팅을 정하는 규칙 (모델이 끼지 않는다)

_BY_COORD = {f"{t['l1']}/{t['l2']}": t for t in generation.CATALOG["types"]}


def type_counts(profile: dict) -> tuple[list[dict], list[dict]]:
    """출제 분석의 유형별 문항 수를 뚝딱이 만들 수 있는 유형(카탈로그의 type_id)과 아직 만들지 않는 유형으로 가른다."""
    known: Counter[int] = Counter()
    unknown: Counter[str] = Counter()
    for e in profile.get("type_entries") or []:
        n = int(e.get("observed_count") or 0)
        if n < 1:
            continue
        t = _BY_COORD.get(str(e.get("taxonomy_coordinates") or ""))
        if t:
            known[t["type_id"]] += n
        else:
            unknown[str(e.get("type_label_ko") or "이름 없는 유형")[:40]] += n
    return ([{"type_id": i, "count": c} for i, c in known.most_common()], [{"label": k, "count": c} for k, c in unknown.most_common()])


def difficulty_counts(profile: dict) -> dict[str, int]:
    """뚝딱이 문항마다 가늠한 난이도의 건수. 정답률 같은 성적 자료가 아니다."""
    out: Counter[str] = Counter()
    for e in profile.get("type_entries") or []:
        for g in e.get("point_guides") or []:
            for k, v in (g.get("difficulty_mix") or {}).items():
                if k in ORDER:
                    out[k] += int(v or 0)
    return {k: out[k] for k in ORDER}


def pick_types(counts: list[dict]) -> tuple[list[int], bool]:
    """(켜 둘 유형, 근거가 약한가). 두 번 넘게 나온 유형을 켠다. 유형이 모두 한두 문항뿐이면 어느 것이 그 학교의 습관인지 가릴 수 없으므로 좁히지 않고 모두 켠다."""
    if not counts:
        return [], True
    weak = max(c["count"] for c in counts) <= 2
    return [c["type_id"] for c in counts if weak or c["count"] >= TYPE_ON_FROM], weak


def pick_difficulties(counts: dict[str, int]) -> list[str]:
    """가늠한 난이도 건수를 변형문제의 난이도로 옮겨, 가장 많은 것을 켠다. 둘째가 비슷하게 많으면 함께 켠다. 가늠이 없으면 빈 목록(정하지 않는다)."""
    moved: Counter[str] = Counter()
    for k, n in counts.items():
        if n and k in DIFFICULTY_CROSSWALK:
            moved[DIFFICULTY_CROSSWALK[k]] += int(n)
    if not moved:
        return []
    top = max(moved.values())
    return [d for d, _ in sorted(moved.items(), key=lambda x: (-x[1], ORDER.index(x[0]))) if moved[d] >= top * DIFFICULTY_CLOSE]


def build(profile: dict) -> dict:
    """출제 분석 하나에서 기억할 칸을 뽑는다."""
    counts, unsupported = type_counts(profile)
    type_ids, weak = pick_types(counts)
    diffs = difficulty_counts(profile)
    return {"type_counts": counts, "unsupported": unsupported, "difficulty_counts": diffs, "weak": weak, "type_ids": type_ids,
            "difficulties": pick_difficulties(diffs)}


def partial_of(result: dict) -> dict | None:
    """문항 추출 결과가 일부만 읽힌 것이면 그 내용: {missing, expected, read, numbers, pages, allowed}."""
    p = result.get("partial") or {}
    missing = int(p.get("missing_question_count") or 0)
    if missing < 1:
        return None
    read = int(p.get("extracted_question_count") or len(result.get("questions") or []))
    return {"missing": missing, "expected": int(p.get("expected_question_count") or read + missing), "read": read,
            "numbers": [int(n) for n in (p.get("missing_question_numbers") or []) if str(n).isdigit()][:40],
            "pages": p.get("missing_page_count"), "allowed": bool(p.get("consent_allowed")),
            "raw": {k: p.get(k) for k in ("missing_question_count", "expected_question_count", "missing_page_count")}}


def _numbers(nums: list[int]) -> str:
    """빠진 번호를 '15~18번', '3, 7번'처럼 적는다."""
    nums = sorted(set(nums))
    if not nums:
        return ""
    runs: list[list[int]] = []
    for n in nums:
        if runs and n == runs[-1][-1] + 1:
            runs[-1].append(n)
        else:
            runs.append([n])
    return ", ".join(str(r[0]) if len(r) == 1 else f"{r[0]}~{r[-1]}" for r in runs) + "번"


# ---------------------------------------------------------------- 머리말 읽기: 자료 담당이 읽어 둔 것을 한 부로 모은다

def _merge(headers: list[dict]) -> dict:
    """한 시험지의 머리말들(쪽마다 조금씩 읽힌 것)을 하나로: 앞에서 읽힌 값이 앞서고, 비어 있던 칸만 뒤에서 채운다."""
    out: dict[str, Any] = {"school": "", "grade": None, "year": None, "semester": None, "exam": "", "exam_name": "", "subject": "", "question_count": None}
    for h in headers:
        for k in out:
            if not out[k] and h.get(k):
                out[k] = h[k]
    return out


def read(atts: list[dict], grade: int | None = None) -> dict:
    """보낸 자료에서 시험지 한 부를 고른다. 학년이 다른 시험지가 섞여 있으면 status=mixed 로 나눈 것을 돌려주고, grade 를 주면 그 학년 것만 고른다."""
    units = [{"att": a["id"], "pos": i + 1, "kind": a["kind"], "headers": (a.get("reading") or {}).get("exam_headers") or [],
              "questions": int((a.get("reading") or {}).get("questions") or 0)} for i, a in enumerate(atts)]
    inside = [u for u in units if len({h["grade"] for h in u["headers"] if h.get("grade")}) > 1]      # 한 파일 안에 학년이 섞였다
    groups: list[dict] = []
    for u in units:
        g = next((h["grade"] for h in u["headers"] if h.get("grade")), None)
        if groups and (g is None or g == groups[-1]["grade"]):      # 머리말이 없는 쪽은 앞 시험지에 이어진다
            groups[-1]["units"].append(u)
        else:
            groups.append({"grade": g, "units": [u]})
    merged: list[dict] = []
    for g in groups:      # 같은 학년이 떨어져 있어도 한 묶음으로
        same = next((m for m in merged if m["grade"] == g["grade"] and g["grade"] is not None), None)
        (same["units"].extend(g["units"]) if same else merged.append(g))
    unit = "사진" if all(u["kind"] == "image" for u in units) else "파일"

    def shape(g: dict) -> dict:
        pos = [u["pos"] for u in g["units"]]
        span = f"{pos[0]}~{pos[-1]}" if len(pos) > 1 and pos == list(range(pos[0], pos[-1] + 1)) else ", ".join(map(str, pos))
        return {"grade": g["grade"], "header": _merge([h for u in g["units"] for h in u["headers"]]), "att_ids": [u["att"] for u in g["units"]],
                "label": f"{unit} {span}번째", "count": f"{unit} {len(pos)}{'장' if unit == '사진' else '개'}", "questions": sum(u["questions"] for u in g["units"])}

    shaped = [shape(g) for g in merged]
    if inside or len([g for g in shaped if g["grade"]]) > 1:
        chosen = next((g for g in shaped if grade and g["grade"] == grade), None)
        if inside or not chosen:
            return {"status": "mixed", "groups": shaped, "splittable": not inside}
        return {"status": "ok", **chosen, "others": [g for g in shaped if g is not chosen and g["grade"]], "picked": True}
    one = shape({"grade": None, "units": units})
    return {"status": "ok", **one, "others": [], "picked": False}


def exam_label(a: dict, year: bool = True) -> str:
    """'2026학년도 1학기 기말고사'. 읽지 못한 칸은 뺀다."""
    return " ".join(x for x in (f"{a['year']}학년도" if year and a.get("year") else "", f"{a['semester']}학기" if a.get("semester") else "",
                                f"{a['exam']}고사" if a.get("exam") else (a.get("exam_name") or "")) if x)


# ---------------------------------------------------------------- 기억: 읽고 쓰기

COLS = "id, folder_key, school, grade, exams, profile_id, type_counts, unsupported, difficulty_counts, weak, type_ids, difficulties, edited, created_at, updated_at, analyzed_at"


def get(setup_id: int) -> dict | None:
    return db.one(f"select {COLS} from exam_setups where id=:i and user_id=:u", i=int(setup_id), u=db.uid())


def for_folder(folder_key: str) -> dict | None:
    return db.one(f"select {COLS} from exam_setups where folder_key=:k and user_id=:u", k=folder_key, u=db.uid())


def all_setups() -> list[dict]:
    return db.q(f"select {COLS} from exam_setups where user_id=:u order by updated_at desc limit 20", u=db.uid())


def effective(row: dict) -> tuple[list[int], list[str]]:
    """지금 쓰이는 값: 선생님이 고친 값이 있으면 그것, 없으면 분석으로 정한 값."""
    e = row.get("edited") or {}
    ids = [int(i) for i in (e["type_ids"] if "type_ids" in e else row["type_ids"]) if int(i) in generation.TYPES]
    diffs = [d for d in (e["difficulties"] if "difficulties" in e else row["difficulties"]) if d in ORDER]
    return ids, diffs


class Profile(TypedDict, total=False):
    """학교 프로파일: 그 학교·학년의 기출로 정해 둔 기본값과, 그 값이 무엇을 근거로 한 것인지. 만들기 계획(generation.plan)이 읽는다.
    기본값을 쓰는 곳은 근거(basis, weak, edited, updated_at)를 함께 받아 선생님께 밝힌다. 근거 없이 값만 쓰지 않는다."""
    setup_id: int
    type_ids: list[int]          # 켜 둔 유형(뚝딱이 만들 수 있는 유형의 번호). 없으면 이 칸이 빠진다
    difficulties: list[str]      # 켜 둔 난이도("상", "중", "하"). 뚝딱이 가늠하지 못했으면 이 칸이 빠진다
    basis: str                   # 무엇을 보고 정했나: "기출 1부 · 25문항 기준", 일부만 읽혔으면 "기출 1부 · 25문항 가운데 읽힌 21문항 기준"
    weak: bool                   # 근거가 약한가: 나온 유형이 모두 한두 문항뿐이라 어느 것이 그 학교의 습관인지 가릴 수 없다
    edited: bool                 # 선생님이 고친 값이 들어 있는가
    analyzed_at: str             # 분석이 끝난 때(ISO). 이 칸을 적기 전에 만든 세팅이면 빈 글
    updated_at: str              # 마지막으로 바뀐 때(ISO): 분석이 끝났거나 선생님이 값을 고쳤다(고쳤다가 되돌려도 바뀐다)
    line: str                    # 확인 카드의 '근거' 한 줄(source_line)


def source_line(row: dict) -> str:
    """기출로 정해 둔 값을 기본값으로 쓸 때 확인 카드에 적는 한 줄: '기출 1부 · 25문항 기준 · 12월 10일에 분석'.
    선생님이 고친 값이 들어 있거나 근거가 약하면 그것도 적는다. 날짜는 분석이 끝난 날이다(선생님이 값을 고친 날이 아니다)."""
    parts = [basis(row)]
    if row.get("analyzed_at"):
        day = row["analyzed_at"].astimezone(db.KST)
        parts.append(f"{day.month}월 {day.day}일에 분석")
    if row.get("edited"):
        parts.append("선생님이 고친 값이 있어요")
    if row["weak"]:
        parts.append("근거가 적어요(나온 유형이 모두 한두 문항씩)")
    return " · ".join(parts)


def defaults(folder_key: str) -> Profile:
    """만들기 계획의 기본값: 그 학교·학년의 기출로 정해 둔 유형과 난이도, 그리고 그 근거. 없으면 빈 값."""
    if not folder_key:
        return {}
    row = for_folder(folder_key)
    if not row:
        return {}
    ids, diffs = effective(row)
    return {**({"type_ids": ids} if ids else {}), **({"difficulties": diffs} if diffs else {}), "setup_id": row["id"],
            "basis": basis(row), "weak": bool(row["weak"]), "edited": bool(row.get("edited")),
            "analyzed_at": row["analyzed_at"].isoformat() if row.get("analyzed_at") else "",
            "updated_at": row["updated_at"].isoformat() if row.get("updated_at") else "", "line": source_line(row)}


def basis(row: dict) -> str:
    """'기출 1부 · 25문항 기준', 일부만 읽혔으면 '기출 1부 · 25문항 가운데 읽힌 21문항 기준'."""
    exams = row["exams"] or []
    read_n = sum(int(x.get("questions") or 0) for x in exams)
    expected = sum(int(x.get("expected") or x.get("questions") or 0) for x in exams)
    return f"기출 {len(exams)}부 · " + (f"{expected}문항 가운데 읽힌 {read_n}문항 기준" if expected > read_n else f"{read_n}문항 기준")


def _and(words: list[str]) -> str:
    """'상과 하', '하와 상'."""
    out = words[0] if words else ""
    for w in words[1:]:
        out += ("와 " if out[-1] == "하" else "과 ") + w
    return out


def _gauge(counts: dict) -> str:
    return " · ".join(f"{k} {int(counts.get(k) or 0)}문항" for k in ("중", "하", "상"))


def view(row: dict) -> dict:
    """화면의 세팅 카드가 그리는 것. 숫자와 근거는 모두 여기서 정한다."""
    on, diffs = effective(row)
    counted = {int(c["type_id"]): int(c["count"]) for c in row["type_counts"] or [] if int(c["type_id"]) in generation.TYPES}
    extra = [i for i in on if i not in counted]      # 기출에는 없었지만 선생님이 넣은 유형
    types = [{"type_id": i, "label": generation.TYPES[i]["label"], "count": counted.get(i, 0), "on": i in on,
              "open_ended": generation.TYPES[i].get("format") != "mcq"} for i in [*counted, *extra]]
    dc = row["difficulty_counts"] or {}
    suggested = row["difficulties"] or []
    if not suggested:
        why_diff = ["뚝딱이 이 기출의 난이도를 가늠하지 못했어요. 정해 두지 않으면 만들 때 평소 난이도로 잡아요"]
    else:
        if len(suggested) > 1:
            rule = f"가늠이 비슷하게 갈려서 {_and(suggested)}{'를' if suggested[-1] == '하' else '을'} 함께 켰어요"
        elif suggested == ["상"] and int(dc.get("중") or 0) >= int(dc.get("상") or 0):
            rule = "이 가늠의 ‘중’은 뚝딱이 만드는 문제의 ‘상’에 가장 가까워요"
        else:
            rule = f"가장 많이 가늠된 난이도라서 ‘{suggested[0]}’{'로' if suggested[0] == '하' else '으로'} 뒀어요"
        why_diff = [f"뚝딱이 문항마다 가늠한 난이도: {_gauge(dc)}", rule, "가늠은 뚝딱이 문항을 읽고 매긴 값이에요. 정답률 같은 성적 자료가 아니에요"]
    n_all, n_on = len(counted), sum(1 for i in row["type_ids"] or [] if int(i) in counted)
    if row["weak"]:
        why_type = [f"나온 유형 {n_all}가지가 모두 한두 문항씩이에요", "어느 유형이 이 학교의 습관인지 가리기 일러서 모두 켜 뒀어요"]
    else:
        why_type = [f"이 기출에 나온 유형 {n_all}가지 가운데 두 번 넘게 나온 {n_on}가지예요",
                    *([f"한 번 나온 {n_all - n_on}가지는 꺼 뒀어요. 누르면 켜져요"] if n_all > n_on else [])]
    for u in row["unsupported"] or []:
        why_type.append(f"{u['label']} {u['count']}문항은 뚝딱이 아직 만들지 않는 유형이라 뺐어요")
    exams = row["exams"] or []
    missing = [x for x in exams if x.get("missing")]
    read_n = sum(int(x.get("questions") or 0) for x in exams)
    warns = [f"{x['label']}의 {_numbers(x['missing']) or str(int(x.get('expected') or 0) - int(x.get('questions') or 0)) + '문항'}은 빠져 있어요. 유형별 문항 수가 실제와 조금 다를 수 있어요." for x in missing]
    if row["weak"]:
        warns.append(f"{read_n}문항짜리 시험 {len(exams)}부라 근거가 적어요. 기출을 한 부 더 올려 주시면 합쳐서 다시 볼게요.")
    return {"id": row["id"], "folder": f"{row['school']} {row['grade']}학년", "folder_key": row["folder_key"], "basis": basis(row), "weak": bool(row["weak"]),
            "warnings": warns, "difficulties": diffs, "difficulty_counts": {k: int(dc.get(k) or 0) for k in ORDER}, "why_difficulty": why_diff,
            "types": types, "why_types": why_type, "unsupported": row["unsupported"] or [], "edited": bool(row.get("edited")),
            "exams": [{"label": x.get("label"), "questions": x.get("questions"), "expected": x.get("expected")} for x in exams],
            "updated_at": row["updated_at"].isoformat() if row.get("updated_at") else None}


def update(setup_id: int, type_ids: list | None = None, difficulties: list | None = None) -> dict | None:
    """선생님이 고친 값을 적는다(카드의 칩을 누르거나 대화로 말했을 때). 분석으로 정한 값은 그대로 남는다."""
    row = get(setup_id)
    if not row:
        return None
    edited = dict(row.get("edited") or {})
    if type_ids is not None:
        ids = list(dict.fromkeys(int(i) for i in type_ids if str(i).lstrip("-").isdigit() and int(i) in generation.TYPES))
        if not ids:
            raise ValueError("유형을 하나는 켜 두어야 해요.")
        edited["type_ids"] = ids
    if difficulties is not None:
        ds = [d for d in ORDER if d in difficulties]
        if not ds:
            raise ValueError("난이도를 하나는 켜 두어야 해요.")
        edited["difficulties"] = ds
    for k, base in (("type_ids", row["type_ids"]), ("difficulties", row["difficulties"])):      # 분석으로 정한 값과 같아졌으면 고친 것이 아니다
        if k in edited and list(edited[k]) == list(base):
            edited.pop(k)
    db.q("update exam_setups set edited=cast(:e as jsonb), updated_at=now() where id=:i and user_id=:u", e=db.jsonb(edited or None), i=setup_id, u=db.uid())
    return get(setup_id)


def forget(setup_id: int) -> bool:
    """기억에서 지운다. 뚝딱에 올린 기출과 폴더는 그대로 남는다."""
    return bool(db.q("delete from exam_setups where id=:i and user_id=:u returning id", i=int(setup_id), u=db.uid()))


def _pending_key(folder_key: str) -> str:
    return f"examsetup:pending:{folder_key}"


def remember(inp: dict, profile: dict, extraction: dict) -> dict:
    """분석 결과를 기억한다. 같은 학교·학년에 이미 기억이 있으면 그 기출들과 합친 분석이므로 덮어쓴다(선생님이 고쳐 둔 값은 새 분석으로 바뀐다)."""
    built = build(profile)
    part = partial_of(extraction) if extraction else None
    questions = len((extraction or {}).get("questions") or [])
    exam = {"extraction_id": inp["extraction_id"], "label": inp.get("exam_label") or "기출", "exam_kind": inp.get("exam_kind"), "questions": questions,
            "expected": (part or {}).get("expected") or questions, "missing": (part or {}).get("numbers") or [], "accepted_partial": bool(part)}
    exams = [x for x in (inp.get("prior_exams") or []) if x.get("extraction_id") != exam["extraction_id"]] + [exam]
    row = db.one(
        """insert into exam_setups (user_id, folder_key, school, grade, exams, profile_id, type_counts, unsupported, difficulty_counts, weak, type_ids, difficulties, analyzed_at)
           values (:u,:k,:s,:g,cast(:x as jsonb),:p,cast(:tc as jsonb),cast(:un as jsonb),cast(:dc as jsonb),:w,cast(:ti as jsonb),cast(:df as jsonb), now())
           on conflict (user_id, folder_key) do update set school=excluded.school, grade=excluded.grade, exams=excluded.exams, profile_id=excluded.profile_id,
             type_counts=excluded.type_counts, unsupported=excluded.unsupported, difficulty_counts=excluded.difficulty_counts, weak=excluded.weak,
             type_ids=excluded.type_ids, difficulties=excluded.difficulties, edited=null, updated_at=now(), analyzed_at=now()
           returning id""",
        u=db.uid(), k=inp["folder_key"], s=inp["school"], g=int(inp["grade"]), x=db.jsonb(exams), p=inp.get("profile_job_id"),
        tc=db.jsonb(built["type_counts"]), un=db.jsonb(built["unsupported"]), dc=db.jsonb(built["difficulty_counts"]), w=built["weak"],
        ti=db.jsonb(built["type_ids"]), df=db.jsonb(built["difficulties"]))
    db.ukv_set(_pending_key(inp["folder_key"]), None)
    return get(row["id"])


def context_block() -> str:
    """대화 비서의 지시문에 싣는, 기출로 정해 둔 세팅의 요약(없으면 '(없음)')."""
    lines = []
    for row in all_setups()[:6]:
        ids, diffs = effective(row)
        names = ", ".join(f"{generation.TYPES[i]['label']}[{i}]" for i in ids[:16])
        lines.append(f"- [setup:{row['id']}] {row['school']} {row['grade']}학년 (folder {row['folder_key']}): 난이도 {'·'.join(diffs) or '정하지 않음'} · 유형 {len(ids)}가지({names}) · "
                     f"{basis(row)}" + (" · 근거가 약하다" if row["weak"] else "") + (" · 선생님이 고친 값이 있다" if row.get("edited") else ""))
    return "\n".join(lines) or "(없음)"


# ---------------------------------------------------------------- 확인 카드 준비 (모델이 도구를 부르면 서버가 채운다)

NO_FILE = ("기출 시험지를 아직 받지 못했다. 선생님께 학교 기출 시험지 한 부를 사진이나 PDF 로 보내 달라고 한두 문장으로 안내한다. "
           "보내 주시면 머리말에서 학교와 학년을 읽어 폴더를 잡고, 시험에 나온 유형과 난이도를 기억해 둔다고 알려 준다. 크레딧은 들지 않는다.")


def _ids(raw: Any) -> list[int]:
    return list(dict.fromkeys(int(str(i).strip().lstrip("#")) for i in (raw or []) if str(i).strip().lstrip("#").isdecimal()))


def _what_was_read(h: dict) -> str:
    bits = [f"{h['grade']}학년" if h.get("grade") else "", exam_label(h, year=False), h.get("subject") or ""]
    return " ".join(b for b in bits if b) or "시험지"


def prepare(ctx: Ctx, a: dict) -> dict:
    """확인 카드에 적을 값을 서버가 정한다: 어느 자료인지, 머리말에서 읽은 학교·학년·시험, 뚝딱의 학교 목록에서 찾은 학교, 폴더가 이미 있는지."""
    ids = _ids(a.get("attachment_ids")) or materials.latest_ids(ctx.thread_id)
    if not ids:
        raise Refused(NO_FILE, ui_summary="기출 시험지를 기다리고 있어요", ui_asks=True)
    atts = materials.wait_ready(ids, emit=ctx.progress)
    if not atts:
        raise Refused(NO_FILE, ui_summary="기출 시험지를 기다리고 있어요", ui_asks=True)
    failed = [x for x in atts if x["status"] != "ready" or not x.get("reading")]
    if failed:
        raise Refused(f"보낸 자료 가운데 읽지 못한 것이 있다('{failed[0]['name']}': {failed[0].get('error') or '내용이 남아 있지 않다'}). 선생님께 그 까닭을 전하고 다시 보내 달라고 한다.", ui_summary="보내 주신 자료 가운데 읽지 못한 것이 있어요")
    kinds = {x["kind"] for x in atts}
    if not kinds <= set(KINDS):
        raise Refused("기출은 사진, PDF, 한글 파일(HWPX)로 받는다. 붙여 넣은 글이나 웹 주소로는 뚝딱에 기출을 올릴 수 없다. 시험지 파일이나 사진으로 보내 달라고 한다.", ui_summary="기출은 사진, PDF, 한글 파일로 받아요")
    if len(kinds) > 1:
        raise Refused("사진과 파일이 섞여 있다. 뚝딱은 기출 한 부를 한 가지 형식으로만 받는다. 사진만 또는 파일 하나로 다시 보내 달라고 한다.", ui_summary="사진과 파일이 섞여 있어요")
    if not any((x["reading"].get("kind") == "exam" and x["reading"].get("questions")) for x in atts):
        raise Refused("이 자료는 문제가 있는 시험지로 읽히지 않았다. 학교 기출 시험지가 맞는지 선생님께 한 번 여쭤본다. 아니라면 이 도구를 쓰지 않는다.", ui_summary="문제가 있는 시험지로 읽히지 않았어요")
    try:
        want = int(str(a.get("grade") or "").strip().lstrip("고").rstrip("학년") or 0) or None
    except ValueError:
        want = None
    r = read(atts, want)
    if r["status"] == "mixed":
        if not r["splittable"]:
            raise Refused("한 파일 안에 학년이 다른 시험지가 함께 들어 있다("
                          + ", ".join(f"{g['grade']}학년" for g in r["groups"] if g["grade"]) + "). 폴더와 세팅은 학년마다 따로이고, 파일의 쪽을 나눠 올리는 일은 아직 못 한다. "
                          "학년별로 파일을 나눠 다시 보내 달라고 한다. 아직 아무것도 하지 않았다.", ui_summary="한 파일에 학년이 다른 시험지가 함께 들어 있어요")
        return {"_ask": "mixed", "groups": [{k: g[k] for k in ("grade", "att_ids", "label", "count", "questions")} | {"school": g["header"]["school"],
                                                                                                                        "exam": exam_label(g["header"], year=False)}
                                            for g in r["groups"] if g["grade"]]}
    if kinds != {"image"} and len(r["att_ids"]) > 1:
        raise Refused("파일이 여러 개다. 기출은 한 번에 한 부씩 한다. 어느 파일부터 할지 선생님께 한 번 여쭤보고, 그 자료 번호 하나만 attachment_ids 에 넣어 다시 부른다.", ui_summary="파일이 여러 개예요. 한 부씩 해요", ui_asks=True)
    chosen = [x for x in atts if x["id"] in r["att_ids"]]
    pages = max((int(x["reading"].get("pages") or 0) for x in chosen), default=0)
    if pages > MAX_PDF_PAGES:
        raise Refused(f"PDF 가 {pages}쪽이다. 뚝딱은 기출 한 부를 {MAX_PDF_PAGES}쪽까지 받는다. 시험지 한 부만 든 파일로 다시 보내 달라고 한다.", ui_summary=f"PDF 가 {pages}쪽이에요. {MAX_PDF_PAGES}쪽까지 받아요")
    h = r["header"]
    school_said = str(a.get("school") or "").strip()
    school = school_said or h["school"]
    grade = want or h["grade"]
    if not school:
        raise Refused(f"학교 이름을 머리말에서 읽지 못했다(읽은 것: {_what_was_read(h)}). 짐작하지 않는다. 읽은 것을 한 문장으로 말하고, 어느 학교 시험지인지 한 번 여쭤본다. "
                      "답을 들으면 school 에 그 이름을 넣어 다시 부른다.", need="school", ui_summary="시험지를 읽었어요. 학교 이름은 적혀 있지 않아요", ui_asks=True)
    if not grade:
        raise Refused(f"학년을 머리말에서 읽지 못했다(읽은 것: {school} {_what_was_read(h)}). 짐작하지 않는다. 몇 학년 시험지인지 한 번 여쭤보고, grade 에 넣어 다시 부른다.", need="grade", ui_summary="시험지를 읽었어요. 학년은 적혀 있지 않아요", ui_asks=True)
    found = generation.resolve_school({"school": school, "grade": grade, "as_typed": bool(a.get("as_typed"))})
    if found["status"] != "ok":
        shown = {"choose": f"학교 목록에 '{school}'과 비슷한 이름이 여럿 있어요", "not_found": f"학교 목록에서 '{school}'을 찾지 못했어요"}.get(found["status"]) or found.get("user_message")
        raise Refused(found["message"] + f" (시험지에서 읽은 것: {school} {_what_was_read(h)})", **{k: found[k] for k in ("candidates",) if k in found}, school_lookup=found["status"],
                      **({"ui_summary": shown, "ui_asks": found["status"] in ("choose", "not_found")} if shown else {}))
    semester = a.get("semester") if a.get("semester") in (1, 2) else h["semester"]
    exam = a.get("exam") if a.get("exam") in ("중간", "기말") else h["exam"]
    key = f"{found['school']}_{grade}"
    try:
        exists = any(f["key"] == key for f in generation.folders())
    except (NotConnected, LoginExpired, TukddakError) as e:
        raise Refused(generation.explain(e).replace("차감된 크레딧은 없다. ", ""), ui_summary=generation.line(e)) from e
    busy = running_for(key)
    if busy:
        raise Refused(busy["message"], ui_summary=busy["shown"], ui_asks=True)
    prior = for_folder(key)
    waiting = [x for x in (db.ukv_get(_pending_key(key)) or []) if isinstance(x, dict)]
    return {"attachment_ids": r["att_ids"], "school": found["school"], "school_id": found["school_id"], "grade": int(grade), "school_said": bool(school_said),
            "year": h["year"], "semester": semester, "exam": exam, "exam_name": h["exam_name"], "subject": h["subject"],
            "question_count": h["question_count"], "questions": r["questions"], "pages": pages, "kind": next(iter(kinds)),
            "pick_label": r["label"] if r["picked"] else "", "others": [{k: g[k] for k in ("grade", "att_ids", "label")} for g in r["others"]],
            "folder_key": key, "folder": f"{found['school']} {grade}학년", "folder_exists": exists,
            "prior_exams": [*((prior or {}).get("exams") or []), *waiting][:8]}


def is_question(ctx: Ctx, a: dict) -> str:
    """고르는 카드만 띄울 때(학년이 섞임)는 확인 없이 바로 답하고, 그 밖에는 늘 확인 카드를 거친다."""
    return "T0" if a.get("_ask") else "T2"


def rows_of(a: dict) -> list[list[str]]:
    n = a.get("question_count") or a.get("questions")
    return [["학교", a.get("school", "") + ("\n말씀해 주신 이름으로 찾았어요" if a.get("school_said") else "")],
            ["학년", f"{a.get('grade')}학년"],
            ["시험", exam_label(a) or "머리말에서 읽지 못했어요"],
            ["과목", a.get("subject") or ""],
            ["문항", (f"{n}문항" + ("" if a.get("question_count") else "쯤")) if n else ""],
            ["자료", a.get("pick_label") or ""],
            ["폴더", "이미 있어요\n그 폴더를 그대로 써요" if a.get("folder_exists") else f"새로 만들어요\n{a.get('folder')}"],
            ["기억", f"기출 {len(a['prior_exams'])}부가 이미 있어요\n이번 기출을 합쳐서 다시 봐요" if a.get("prior_exams") else ""]]


def brief_of(a: dict) -> str:
    return (f"서버가 머리말에서 읽은 것: {a['school']} {a['grade']}학년 {exam_label(a, year=False) or '(시험 이름은 못 읽음)'} {a.get('subject') or ''}. "
            f"폴더는 {'이미 있어서 그대로 쓴다' if a.get('folder_exists') else '새로 만든다'}. 답에서는 무슨 시험지인지와, 뚝딱에 이 학교 폴더를 "
            f"{'쓰고' if a.get('folder_exists') else '만들고'} 시험지를 분석해서 난이도와 문제 유형을 기억해 둔다는 것을 한두 문장으로 말한다. 카드의 줄을 다시 읊지 않는다."
            + (" 학교 이름은 선생님이 말해 준 이름으로 뚝딱의 학교 목록에서 찾았다고 한마디 한다." if a.get("school_said") else ""))


def note_of() -> str:
    return "분석은 보통 3~6분쯤 걸리고 크레딧은 들지 않아요."


def ask_card(a: dict) -> dict:
    """학년이 섞여 있을 때 붙이는 고르는 카드."""
    groups = a["groups"]
    return {"status": "ok", "mixed": [{"grade": g["grade"], "attachment_ids": g["att_ids"], "where": g["label"]} for g in groups],
            "message": "한 번에 보낸 자료에 학년이 다른 시험지가 섞여 있다. 고르는 카드를 붙였다. 아직 아무것도 하지 않았다. 답에서는 어디부터 어디까지가 몇 학년 시험지인지 "
                       "한 문장으로 말하고, 폴더와 세팅은 학년마다 따로라서 한 학년씩 한다고 알린 뒤 어느 학년부터 할지 묻는다. "
                       "선생님이 고르면 grade 에 그 학년을 넣어 다시 부른다(자료는 서버가 그 학년 것만 고른다).",
            "ui_summary": "시험지 머리말을 읽었어요",
            "ui_card": {"kind": "choices", "title": "어느 학년부터 할까요?",
                        "options": [{"key": f"g{g['grade']}", "label": f"{g['grade']}학년부터", "sub": f"{g['count']}" + (f" · {g['questions']}문항쯤" if g["questions"] else ""),
                                     "prompt": f"{g['grade']}학년부터 해 줘"} for g in groups]}}


# ---------------------------------------------------------------- 시작 (확인 카드의 '맞아요, 시작'을 누른 뒤에만 불린다)

def _files(ids: list[int]) -> list[dict]:
    got = {r["id"]: r for r in db.q("select id, kind, name, data from attachments where id = any(:ids) and user_id=:u", ids=ids, u=db.uid())}
    return [got[i] for i in ids if i in got]


def running_for(folder_key: str) -> dict | None:
    """이 학교·학년의 기출 분석이 아직 돌고 있는가. 돌고 있으면 새로 시작하지 않는다: 앞의 분석이 기억되기 전에 다음 것을 시작하면
    두 분석이 서로를 모른 채 끝나고, 나중에 끝난 쪽이 앞의 것을 덮어쓴다(한 부씩 올리면 합쳐서 다시 본다)."""
    t = db.one("""select id, input->>'phase' as phase, input->>'folder' as folder from tasks where user_id=:u and kind='exam_setup' and status in ('queued','running')
                  and input->>'folder_key'=:k order by id desc limit 1""", u=db.uid(), k=folder_key)
    if not t:
        return None
    if t["phase"] == "consent":
        return {"shown": "앞의 기출이 선생님의 답을 기다리고 있어요",
                "message": f"{t['folder']}의 앞 기출이 일부만 읽혀서 선생님의 답을 기다리고 있다(작업 #{t['id']}). 그것부터 정해야 한다: 빠진 쪽을 다시 보낼지, 읽힌 문항으로 진행할지 한 번 여쭤본다. "
                           "이번 기출은 그 뒤에 다시 부른다. 아직 아무것도 하지 않았다."}
    return {"shown": "이 학년의 기출 분석이 아직 돌고 있어요",
            "message": f"{t['folder']}의 기출 분석이 아직 돌고 있다(작업 #{t['id']}). 한 부씩 한다. 그 분석이 끝나 기억된 뒤에 이 기출을 올리면 합쳐서 다시 본다고 한 문장으로 말하고, "
                       "끝났다는 알림이 온 뒤에 선생님이 다시 말하면 그때 부른다. 아직 아무것도 하지 않았다."}


def start(ctx: Ctx, a: dict) -> dict:
    """폴더를 잡고, 기출을 뚝딱에 올려 문항 추출을 맡긴 뒤, 진행을 지켜볼 작업 카드를 만든다."""
    if a.get("_ask"):
        return ask_card(a)
    files = _files([int(i) for i in a["attachment_ids"]])
    if len(files) != len(a["attachment_ids"]) or any(f["data"] is None for f in files):
        return {"status": "error", "message": "올린 원본이 남아 있지 않다(선생님이 지웠거나 일주일이 지났다). 아무것도 하지 않았다. 기출을 다시 보내 달라고 한다.",
                "user_message": "보내 주신 원본이 남아 있지 않아서 시작하지 못했어요. 기출을 한 번 더 보내 주세요."}
    busy = running_for(a["folder_key"])      # 카드를 띄운 뒤에 다른 카드로 먼저 시작했을 수 있다
    if busy:
        return {"status": "error", "message": busy["message"], "user_message": busy["shown"] + ". 그 일이 끝난 뒤에 다시 말씀해 주세요."}
    folder = generation.set_school({"school": a["school"], "school_id": a["school_id"], "grade": a["grade"]})
    if folder.get("status") != "ok":
        return {"status": "error", "message": folder.get("message") or "폴더를 잡지 못했다.",
                "user_message": "뚝딱에 폴더를 잡지 못해서 시작하지 못했어요. 잠시 뒤에 다시 눌러 주세요."}
    created = not a.get("folder_exists")      # 카드에 '새로 만들어요'라고 적은 그대로 말한다
    moved = int(folder.get("moved_sheets_of") or 0)      # 폴더를 등록하면 폴더 없이 만들어 둔 자료가 그 폴더로 들어간다(학교 폴더 등록과 같다). 옮겼으면 알린다
    moved_text = f" 폴더 없이 만들어 두신 자료 {moved}개도 이 폴더에 넣었어요." if moved else ""
    input_type, mime, ext = KINDS[files[0]["kind"]]
    extraction_id = str(uuid.uuid4())
    try:
        paths = []
        for f in files:
            data = bytes(f["data"])
            if f["kind"] == "image":      # 사진은 형식이 제각각이라 JPEG 로 맞춰 올린다(긴 변을 줄이지 않는 크기)
                data = materials._jpeg(data, 2800, 88)
            paths.append(tukddak.exam_upload(a["school_id"], a["grade"], data, mime, ext))
        urls = [tukddak.exam_signed_url(p) for p in paths]
        tukddak.exam_extract_start(tukddak.exam_extract_request(extraction_id, a["school_id"], a["grade"], paths, input_type, urls), a["school"])
    except (NotConnected, LoginExpired, TukddakError) as e:
        log.warning("exam setup not started: %s %s", type(e).__name__, getattr(e, "detail", "") or e)
        kept = f" {a['folder']} 폴더는 등록해 두었다." if created else ""
        return {"status": "error", "message": f"기출을 뚝딱에 올리지 못했다({type(e).__name__}: {e}).{kept} 분석은 시작하지 않았다. 잠시 뒤에 다시 해 보자고 한다.",
                "user_message": f"기출을 뚝딱에 올리지 못했어요.{' 폴더는 등록해 두었어요.' if created else ''} 잠시 뒤에 다시 말씀해 주시면 이어서 할게요.",
                **({"refresh_usage": True} if created else {})}
    label = exam_label(a, year=False) or "기출"
    title = f"{a['folder']} · {label}"
    t = db.one(
        """insert into tasks (user_id, thread_id, title, kind, input, status, progress, steps) values (:u,:th,:ti,'exam_setup',cast(:i as jsonb),'running',3,cast(:s as jsonb))
           returning id""",
        u=db.uid(), th=ctx.thread_id, ti=title,
        i={"phase": "extracting", "extraction_id": extraction_id, "storage_paths": paths, "school": a["school"], "school_id": a["school_id"], "grade": a["grade"],
           "folder_key": a["folder_key"], "folder": a["folder"], "folder_created": created, "exam_kind": a.get("exam") or "기말", "exam_label": exam_label(a) or "기출",
           "attachment_ids": a["attachment_ids"], "file_kind": a.get("kind") or files[0]["kind"], "prior_exams": a.get("prior_exams") or [], "others": a.get("others") or [],
           "attempt": 0},
        s=db.jsonb([{"at": db.now_kst().strftime("%H:%M:%S"), "text": "뚝딱에 올렸어요"}]))
    return {"status": "ok", "task_id": t["id"], "watch_exam_setup": t["id"], "folder": a["folder"], "folder_created": created,
            "done_text": (f"{a['folder']} 폴더를 등록하고 기출 분석을 시작했어요" if created else f"{a['folder']} 폴더는 이미 있어서 그대로 쓰고, 기출 분석을 시작했어요") + moved_text,
            "moved_sheets_of": moved,
            **({"refresh_usage": True} if created else {}),
            "message": f"{'폴더를 새로 등록했고, ' if created else '폴더는 이미 있어서 그대로 쓰고, '}기출을 뚝딱에 올려 분석을 시작했다. 몇 분 걸린다. 진행 상황은 카드에 보이고, "
                       "끝나면 결과를 기억해 두고 이 대화에 알린다."
                       + (f" 폴더 없이 만들어 둔 자료 {moved}개도 이 폴더에 넣었다. 그것도 한 문장으로 알린다." if moved else "")}


# ---------------------------------------------------------------- 지켜보기 (워크플로가 몇 초마다 부른다)

EXTRACT_STEP = {"preparing": ("시험지를 여는 중", 8), "ordering": ("쪽 순서를 맞추는 중", 12), "reading": ("문항을 읽는 중", 16), "checking": ("읽은 것을 확인하는 중", 42)}
PROFILE_STEP = {"labeling": ("유형을 가리는 중", 50), "sourcing": ("원래 지문을 찾는 중", 54), "detail": ("문항을 하나씩 살피는 중", 78), "finalize": ("정리하는 중", 95)}
EXTRACT_FAIL = {"unsupported_format": "이 파일 형식은 뚝딱이 기출로 읽지 못했어요. PDF 나 사진으로 다시 보내 주세요.",
                "not_an_exam": "뚝딱이 이 자료를 시험지로 읽지 못했어요. 시험지가 맞다면 머리말과 문항이 잘 보이게 다시 찍어서 보내 주세요."}


def _step(task_id: int, row: dict, text: str, progress: int) -> None:
    steps = row["steps"] or []
    if (steps[-1].get("text") if steps else None) == text:
        return
    steps = steps + [{"at": db.now_kst().strftime("%H:%M:%S"), "text": text}]
    db.q("update tasks set progress=:p, steps=cast(:s as jsonb), updated_at=now() where id=:i and status in ('queued','running')",
         p=max(int(row.get("progress") or 0), progress), s=db.jsonb(steps[-40:]), i=task_id)


def _patch(task_id: int, **changes: Any) -> None:
    db.q("update tasks set input = input || cast(:x as jsonb) where id=:i and user_id=:u", x=db.jsonb(changes), i=task_id, u=db.uid())


def _start_profile(task_id: int, inp: dict) -> dict:
    """출제 분석을 접수한다. 이 학교·학년에 앞서 올린 기출이 있으면 함께 넣어 합친 분석을 받는다."""
    ids = [x["extraction_id"] for x in inp.get("prior_exams") or [] if x.get("extraction_id")] + [inp["extraction_id"]]
    accepted = [x["extraction_id"] for x in inp.get("prior_exams") or [] if x.get("accepted_partial")] + ([inp["extraction_id"]] if inp.get("accepted_partial") else [])
    try:
        res = tukddak.exam_profile_start(list(dict.fromkeys(ids)), inp.get("exam_kind") or "기말", inp["grade"], accepted)
    except TukddakError as e:
        if "insufficient_history_questions" in (e.detail or ""):
            return {"done": True, "ok": False, "why": "thin"}
        if e.code in ("UNREACHABLE", "NO_REPLY") or e.status >= 500:
            return {"done": False}      # 잠깐 답하지 않았다. 다음 번에 다시 접수해 본다
        log.warning("exam profile not started: %s %s", e.status, (e.detail or "")[:300])
        return {"done": True, "ok": False, "why": "profile"}
    if res.get("status") == "failed":
        return {"done": True, "ok": False, "why": "thin" if "insufficient_history_questions" in str(res.get("error") or "") else "profile"}
    job = res.get("profile_job_id")
    inline = (res.get("result") or {}).get("profile") if isinstance(res.get("result"), dict) else None
    if not job and isinstance(inline, dict) and inline.get("type_entries"):
        # 같은 기출 묶음을 이미 분석해 둔 것이 있으면 뚝딱이 결과를 곧장 돌려준다(뚝딱 웹도 이 경우를 받는다). 우리가 쓰는 칸만 남겨 둔다.
        _patch(task_id, phase="analyzing", inline_profile=_slim(inline))
        return {"done": True, "ok": True}
    if not job:
        return {"done": True, "ok": False, "why": "profile"}
    _patch(task_id, phase="analyzing", profile_job_id=job)
    return {"done": False}


def _slim(profile: dict) -> dict:
    """분석 결과에서 세팅을 정하는 데 쓰는 칸만(유형의 좌표와 이름, 문항 수, 가늠한 난이도)."""
    return {"type_entries": [{"type_label_ko": e.get("type_label_ko"), "taxonomy_coordinates": e.get("taxonomy_coordinates"), "observed_count": e.get("observed_count"),
                              "point_guides": [{"difficulty_mix": g.get("difficulty_mix")} for g in e.get("point_guides") or [] if isinstance(g, dict)]}
                             for e in profile.get("type_entries") or [] if isinstance(e, dict)]}


def poll(task_id: int) -> dict:
    """뚝딱의 추출·분석 기록을 한 번 읽어 진행 카드를 고친다. 끝났거나 선생님의 답을 기다려야 하면 {"done": True, ...}."""
    row = db.one("select input, status, steps, progress from tasks where id=:i and user_id=:u", i=task_id, u=db.uid())
    if not row or row["status"] not in ("queued", "running"):
        return {"done": True, "gone": True}
    inp = row["input"]
    if inp.get("phase") == "consent":
        return {"done": True, "waiting": True}
    if inp.get("phase") == "extracting":
        ex = tukddak.exam_extraction(inp["extraction_id"])
        if not ex:      # 추출 행은 뚝딱의 생성 서버가 조금 뒤에 만든다. 한동안 안 보여도 기다린다
            misses = int(inp.get("missing_reads") or 0) + 1
            _patch(task_id, missing_reads=misses)
            return {"done": True, "ok": False, "why": "extract"} if misses >= MISSING_READS * 4 else {"done": False}
        if ex["status"] == "failed":
            return {"done": True, "ok": False, "why": "extract", "code": str((ex.get("error") or {}).get("code") or "")}
        if ex["status"] != "succeeded":
            pr = ex.get("progress") or {}
            text, pct = EXTRACT_STEP.get(pr.get("phase"), ("뚝딱이 받아서 기다리는 중", 5))
            seen = int(pr.get("questions_seen") or 0)
            _step(task_id, row, f"{text} · {seen}문항" if pr.get("phase") == "reading" and seen else text, min(40, pct + seen) if pr.get("phase") == "reading" else pct)
            return {"done": False}
        result = ex.get("result") or {}
        part = partial_of(result)
        n = len(result.get("questions") or [])
        if part and not inp.get("accepted_partial"):
            if not part["allowed"]:
                return {"done": True, "ok": False, "why": "too_partial", "partial": part}
            _patch(task_id, phase="consent", partial=part)
            _step(task_id, row, "선생님의 답을 기다리는 중", 45)
            return {"done": True, "ask_partial": part}
        if n < 1 or (result.get("is_valid") is False and not part):
            return {"done": True, "ok": False, "why": "extract", "code": "invalid"}
        _step(task_id, row, f"{n}문항을 읽었어요. 출제 분석을 맡겼어요", 48)
        return _start_profile(task_id, inp)
    if inp.get("inline_profile"):
        return {"done": True, "ok": True}
    if not inp.get("profile_job_id"):      # 동의를 받은 뒤, 또는 접수가 잠깐 실패한 뒤
        return _start_profile(task_id, inp)
    pf = tukddak.exam_profile(inp["profile_job_id"])
    if not pf:
        misses = int(inp.get("profile_missing_reads") or 0) + 1      # 문항 추출 때 센 것과 따로 센다
        _patch(task_id, profile_missing_reads=misses)
        return {"done": True, "ok": False, "why": "profile"} if misses >= MISSING_READS else {"done": False}
    if pf["status"] == "succeeded":
        return {"done": True, "ok": True}
    if pf["status"] == "failed":
        err = str(pf.get("error") or "")
        return {"done": True, "ok": False, "why": "thin" if "insufficient_history_questions" in err else "profile"}
    text, pct = PROFILE_STEP.get(pf.get("progress_phase"), ("출제 분석을 기다리는 중", 49))
    done, total = int(pf.get("progress_done") or 0), int(pf.get("progress_total") or 0)
    span = {"sourcing": 22, "detail": 15}.get(pf.get("progress_phase"), 0)
    _step(task_id, row, f"{text} · {done}/{total}" if total and span else text, pct + (span * done // total if total and span else 0))
    return {"done": False}


# ---------------------------------------------------------------- 일부만 읽혔을 때: 선생님이 정한다

def waiting_task(thread_id: int | None, task_id: int | None = None) -> dict | None:
    """선생님의 답을 기다리는 기출 분석(이 대화의 것을 먼저, 없으면 가장 최근 것)."""
    rows = db.q("""select id, thread_id, title, input from tasks where user_id=:u and kind='exam_setup' and status in ('queued','running')
                   and input->>'phase'='consent' order by (thread_id is not distinct from :t) desc, id desc limit 5""", u=db.uid(), t=thread_id)
    return next((r for r in rows if task_id is None or r["id"] == int(task_id)), None)


def partial_text(p: dict) -> str:
    where = _numbers(p["numbers"])
    return (f"머리말에는 {p['expected']}문항이라고 적혀 있는데 {p['read']}문항만 읽혔어요." + (f" {where}이 빠졌어요." if where else f" {p['missing']}문항이 빠졌어요.")
            + " 그 쪽이 흐리거나 빠진 것 같아요.")


def announce_partial(task_id: int, p: dict) -> None:
    """일부만 읽혔다고 대화에 알리고, 어떻게 할지 고르는 카드를 붙인다. 읽힌 문항만으로 갈지는 선생님이 정한다."""
    from .workflows import add_event_message

    row = db.one("select thread_id, title from tasks where id=:i and user_id=:u", i=task_id, u=db.uid())
    if not row:
        return
    head = partial_text(p)
    add_event_message(row["thread_id"],
                      f"기출 분석이 멈춰 선생님의 답을 기다린다(작업 #{task_id} {row['title']}): {head} "
                      f"선생님이 읽힌 {p['read']}문항으로 진행하자고 하면 tukddak_exam_setup_partial 을 decision=proceed 로, 빠진 쪽을 다시 보내겠다고 하면 decision=resend 로 부른다. "
                      "선생님이 정하기 전에는 어느 쪽도 부르지 않는다.",
                      {"kind": "exam_setup_partial", "task_id": task_id, "headline": head,
                       "card": {"kind": "choices", "title": "어떻게 할까요?", "options": [
                           {"key": "resend", "label": "빠진 쪽을 다시 보낼게요", "sub": "다시 읽은 뒤에 분석해요", "prompt": "빠진 쪽을 다시 보낼게"},
                           {"key": "proceed", "label": f"읽힌 {p['read']}문항으로 진행", "sub": f"세팅에 {p['read']}문항 기준이라고 적어 둬요", "prompt": f"읽힌 {p['read']}문항으로 해 줘"}]}})
    db.notify("task_done", "기출을 일부만 읽었어요", head, {"task_id": task_id, "thread_id": row["thread_id"]})


def decide_partial(ctx: Ctx, a: dict) -> dict:
    """선생님의 결정을 받는다: proceed(읽힌 문항으로 진행) 또는 resend(빠진 쪽을 다시 보낸다)."""
    t = waiting_task(ctx.thread_id, a.get("task_id"))
    if not t:
        return {"status": "error", "message": "선생님의 답을 기다리는 기출 분석이 없다. 이미 진행했거나 그만둔 것이다. 지금 상태를 그대로 말한다."}
    inp, p = t["input"], t["input"].get("partial") or {}
    if a.get("decision") == "resend":
        db.q("""update tasks set status='cancelled', result=:r, updated_at=now(), steps = steps || cast(:s as jsonb) where id=:i and user_id=:u""",
             r="빠진 쪽을 다시 받기로 했어요.", s=db.jsonb([{"at": db.now_kst().strftime("%H:%M:%S"), "text": "빠진 쪽을 다시 받기로 했어요"}]), i=t["id"], u=db.uid())
        where = _numbers(p.get("numbers") or [])
        if (inp.get("file_kind") or "image") != "image":      # 파일(PDF, 한글)은 뚝딱이 한 부를 파일 하나로만 받는다. 사진을 보태 올릴 수 없다
            return {"status": "ok", "resend": True, "ui_summary": "기출을 다시 받기로 했어요",
                    "message": f"이번 분석은 닫았다. 파일로 올린 기출에는 쪽을 보탤 수 없다. 선생님께 {where + '까지 ' if where else '빠진 쪽까지 '}모두 든 파일을 다시 보내 달라고 한 문장으로 말한다"
                               "(사진으로 보내려면 시험지 전체를 쪽 순서대로). 받으면 tukddak_exam_setup 을 새로 받은 자료의 번호만 넣어 다시 부른다(앞의 파일 번호는 넣지 않는다)."}
        return {"status": "ok", "resend": True, "attachment_ids": inp.get("attachment_ids"), "ui_summary": "빠진 쪽을 다시 받기로 했어요",
                "message": f"이번 분석은 닫았다. 선생님께 {where + '이 있는 ' if where else '빠진 '}쪽만 다시 찍어 보내 달라고 한 문장으로 말한다. "
                           f"받으면 tukddak_exam_setup 을 attachment_ids 에 앞서 받은 자료({inp.get('attachment_ids')})와 새로 받은 자료의 번호를 쪽 순서대로 모두 넣어 다시 부른다."}
    try:
        tukddak.exam_partial_consent(inp["extraction_id"], p.get("raw") or {"missing_question_count": p.get("missing"), "expected_question_count": p.get("expected")})
    except (NotConnected, LoginExpired, TukddakError) as e:
        return {"status": "error", "message": f"동의를 뚝딱에 적지 못했다({type(e).__name__}). 분석은 아직 멈춰 있다. 잠시 뒤에 다시 해 보자고 한다."}
    attempt = int(inp.get("attempt") or 0) + 1
    _patch(t["id"], phase="analyzing", accepted_partial=True, attempt=attempt, watch_since=time.time())      # 지켜보는 시간은 답을 받은 지금부터 다시 센다
    db.q("update tasks set updated_at=now(), steps = steps || cast(:s as jsonb) where id=:i and user_id=:u",
         s=db.jsonb([{"at": db.now_kst().strftime("%H:%M:%S"), "text": f"읽힌 {p.get('read')}문항으로 진행해요"}]), i=t["id"], u=db.uid())
    return {"status": "ok", "task_id": t["id"], "watch_exam_setup": t["id"], "ui_summary": f"읽힌 {p.get('read')}문항으로 분석을 이어 가요",
            "ui_card": {"kind": "task", "task_id": t["id"], "title": t["title"]},
            "message": f"읽힌 {p.get('read')}문항으로 출제 분석을 이어 간다. 끝나면 결과를 기억해 두고 이 대화에 알린다. 한 문장으로 그렇게 말한다."}


# ---------------------------------------------------------------- 끝: 결과를 기억하고 알린다

def _fail(task_id: int, thread_id: int | None, text: str, why: str) -> None:
    from .workflows import add_event_message

    add_event_message(thread_id, f"기출 분석을 끝내지 못했다(작업 #{task_id}, 까닭: {why}). 기억해 둔 것은 없다. 선생님께 전할 말: {text}",
                      {"kind": "exam_setup_failed", "task_id": task_id, "headline": text})
    db.q("""update tasks set status='failed', progress=100, result=:r, updated_at=now(), steps = steps || cast(:s as jsonb)
            where id=:i and user_id=:u and status in ('queued','running')""",
         r=text, s=db.jsonb([{"at": db.now_kst().strftime("%H:%M:%S"), "text": "끝까지 분석하지 못했어요"}]), i=task_id, u=db.uid())
    db.notify("task_done", "기출 분석을 끝내지 못했어요", text, {"task_id": task_id, "thread_id": thread_id})


def _next_options(setup: dict, inp: dict) -> list[dict]:
    """분석을 기억한 뒤에 권하는 일. 누르면 그 말이 선생님의 말로 보내진다."""
    from . import mockexam

    out = [{"key": "variant", "label": "이 세팅으로 변형문제 만들기", "sub": "시험 범위만 알려 주시면 돼요", "prompt": f"{setup['school']} {setup['grade']}학년 세팅으로 변형문제 만들어 줘"}]
    mock = mockexam.next_option(setup)
    if mock:
        out.append(mock)
    try:
        due = next((d for d in generation.exam_date_missing() if d["folder_key"] == setup["folder_key"]), None)
    except Exception:  # noqa: BLE001  (권유 하나를 못 붙여도 알림은 간다)
        due = None
    if due:
        out.append({"key": "date", "label": f"{due['season']} 날짜 적어 두기", "sub": "남은 날에 맞춰 챙겨 드려요", "prompt": f"{due['folder']} {due['season']} 날짜 적어 줘"})
    if setup["weak"]:
        out.append({"key": "more", "label": "기출 한 부 더 올리기", "sub": "합쳐서 세팅을 다시 봐요", "prompt": "기출 한 부 더 올릴게"})
    for g in inp.get("others") or []:
        out.append({"key": f"g{g['grade']}", "label": f"{g['grade']}학년 시험지도 세팅하기", "sub": g.get("label") or "", "prompt": f"{g['grade']}학년 시험지도 세팅해 줘"})
    return out[:4]


def finish(task_id: int, state: dict) -> None:
    """지켜보기가 끝났다. 분석이 됐으면 선생님의 확인을 기다리지 않고 기억한 뒤 알리고, 안 됐으면 까닭과 다음에 할 일을 알린다."""
    from .workflows import add_event_message

    row = db.one("select thread_id, title, input, status from tasks where id=:i and user_id=:u", i=task_id, u=db.uid())
    if not row or row["status"] not in ("queued", "running"):
        return
    inp, thread_id = row["input"], row["thread_id"]
    kept = f" {inp['folder']} 폴더는 등록해 두었어요." if inp.get("folder_created") else ""
    if state.get("ask_partial"):
        return announce_partial(task_id, state["ask_partial"])
    if state.get("lost"):
        text = ("너무 오래 걸려서 더는 지켜보지 못했어요. 잠시 뒤에 기출을 다시 보내 주시면 이어서 할게요." if state.get("why") == "timeout" else
                "뚝딱 로그인이 만료돼 끝까지 지켜보지 못했어요. 다시 로그인하신 뒤 기출을 한 번 더 보내 주세요.") + kept
        return _fail(task_id, thread_id, text, state.get("why") or "login")
    if not state.get("ok"):
        why = state.get("why")
        if why == "thin":      # 문항이 너무 적다. 올린 기출은 남겨 두었다가 다음 기출과 합친다
            waiting = [x for x in (db.ukv_get(_pending_key(inp["folder_key"])) or []) if isinstance(x, dict) and x.get("extraction_id") != inp["extraction_id"]]
            db.ukv_set(_pending_key(inp["folder_key"]), [*waiting, {"extraction_id": inp["extraction_id"], "label": inp.get("exam_label"), "exam_kind": inp.get("exam_kind"),
                                                                     "questions": None, "accepted_partial": bool(inp.get("accepted_partial"))}][-4:])
            text = f"읽힌 문항이 {MIN_QUESTIONS}개가 안 돼서 이 한 부만으로는 분석하지 못했어요. {inp['folder']}의 다른 기출을 한 부 더 보내 주시면 합쳐서 볼게요." + kept
        elif why == "too_partial":
            p = state.get("partial") or {}
            text = (f"머리말에는 {p.get('expected')}문항인데 {p.get('read')}문항만 읽혔어요. 빠진 문항이 많아서 이대로는 분석할 수 없어요. "
                    "빠진 쪽까지 모두 보이게 다시 찍어서 보내 주세요.") + kept
        elif why == "extract":
            text = EXTRACT_FAIL.get(state.get("code") or "", "뚝딱이 시험지를 읽다가 멈췄어요. 잠시 뒤에 기출을 다시 보내 주시면 이어서 할게요.") + kept
        else:
            text = "문항은 읽었는데 출제 분석을 끝내지 못했어요. 잠시 뒤에 다시 말씀해 주시면 이어서 할게요." + kept
        return _fail(task_id, thread_id, text, str(why))
    pf = (tukddak.exam_profile(inp["profile_job_id"]) or {}) if inp.get("profile_job_id") else {}
    ex = tukddak.exam_extraction(inp["extraction_id"]) or {}
    profile = pf.get("profile") or inp.get("inline_profile") or {}
    if not profile.get("type_entries"):
        return _fail(task_id, thread_id, "출제 분석은 끝났는데 유형을 하나도 가리지 못했어요. 다른 기출을 한 부 더 보내 주시면 합쳐서 볼게요." + kept, "empty")
    from . import mockexam

    had_edits = bool((for_folder(inp["folder_key"]) or {}).get("edited"))
    setup = remember(inp, profile, ex.get("result") or {})
    wished = mockexam.wish_for(setup["folder_key"]) is not None      # 분석을 기다린 까닭이 동형모의고사였다. 이어서 할 일을 묻지 않고 확인 카드를 바로 잇는다
    v = view(setup)
    ids, diffs = effective(setup)
    off = [t["label"] for t in v["types"] if not t["on"]]
    diff_word = _and(diffs)
    if setup["weak"]:
        head = (f"분석이 끝나서 결과를 기억해 뒀어요. 다만 {v['basis'].split(' · ')[-1].replace(' 기준', '')}짜리 시험이라 유형마다 한두 문항뿐이에요. "
                "이 학교의 습관이라고 하기는 일러서, 우선 나온 유형을 모두 넣어 뒀어요.")
    else:
        head = "분석이 끝나서 결과를 기억해 뒀어요. 다음에 문제를 만드실 때 이 난이도와 유형으로 잡을게요. 다르게 하고 싶은 곳만 눌러서 고쳐 주세요."
    if len(setup["exams"]) > 1:
        head = f"기출 {len(setup['exams'])}부를 합쳐서 다시 분석하고 기억을 바꿔 뒀어요." + (" 전에 고치신 값은 새 분석으로 바뀌었어요." if had_edits else "") + " 다르게 하고 싶은 곳만 눌러서 고쳐 주세요."
    summary = (f"{v['folder']} · {v['basis']} · 난이도 {'·'.join(diffs) or '정하지 않음'} · 문제 유형 {len(ids)}가지")
    add_event_message(
        thread_id,
        f"기출 분석이 끝나서 결과를 이미 기억해 뒀다(선생님이 아무것도 누르지 않아도 남는다). [setup:{setup['id']}] {summary}. "
        f"가늠한 난이도 건수: {_gauge(setup['difficulty_counts'])}. 켜 둔 유형: {', '.join(generation.TYPES[i]['label'] + f'[{i}]' for i in ids)}."
        + (f" 꺼 둔 유형(한 번 나옴): {', '.join(off)}." if off else "")
        + (f" 뚝딱이 아직 만들지 않는 유형: {', '.join(u['label'] for u in setup['unsupported'])}." if setup["unsupported"] else "")
        + (" 근거가 약하다(유형이 모두 한두 문항)." if setup["weak"] else "")
        + (" 화면에 세팅 카드가 떠 있고, 그 전에 부탁받은 동형모의고사의 확인 카드를 앱이 바로 이어서 띄운다." if wished else
           " 화면에 세팅 카드와 '이어서 할 일' 카드가 떠 있다.")
        + " 선생님이 이 학교의 범위만 말하며 문제를 부탁하면 tukddak_generate 를 types 와 difficulty 없이 부른다(이 세팅이 채워진다)."
        + (" 함께 온 다른 학년 시험지는 아직 하지 않았다: " + ", ".join(f"{g['grade']}학년(자료 {g['att_ids']})" for g in inp["others"]) + "." if inp.get("others") else ""),
        {"kind": "exam_setup_done", "task_id": task_id, "setup_id": setup["id"], "headline": head, "folder": v["folder"],
         "next_headline": "이제 범위만 알려 주시면 이 세팅으로 변형문제를 만들 수 있어요. 이어서 무엇을 할까요?",
         "card": {"kind": "choices", "title": "이어서 할 일", "options": [] if wished else _next_options(setup, inp)}})
    db.q("""update tasks set status='done', progress=100, result=:r, outcome=cast(:o as jsonb), updated_at=now(), steps = steps || cast(:s as jsonb)
            where id=:i and user_id=:u""",
         r=summary, o=db.jsonb({"setup_id": setup["id"]}), s=db.jsonb([{"at": db.now_kst().strftime("%H:%M:%S"), "text": "분석 결과를 기억해 뒀어요"}]), i=task_id, u=db.uid())
    if wished:      # 분석 작업을 닫은 뒤에 잇는다(닫기 전에는 '분석이 아직 돌고 있다'고 보여 확인 카드를 띄우지 못한다)
        followed = False
        try:
            followed = mockexam.after_setup(thread_id, setup)
        except Exception:  # noqa: BLE001  (잇지 못해도 분석 결과는 이미 기억했다)
            traceback.print_exc()
        if not followed:      # 확인 카드를 잇지 못했다. 선생님이 아무 길도 없이 남지 않게, 비워 둔 '이어서 할 일'을 다시 붙이고 모델에게도 알린다
            add_event_message(
                thread_id, "부탁받은 동형모의고사의 확인 카드는 이어서 띄우지 못했다(아직 아무것도 만들지 않았고 차감도 없다). 화면에 '이어서 할 일' 카드를 붙였다. "
                "선생님이 동형모의고사를 다시 말하면 tukddak_mock_exam 을 부른다.",
                {"kind": "mock_note", "headline": "동형모의고사 확인 카드는 바로 잇지 못했어요. 아래에서 고르시거나 한 번 더 말씀해 주세요.",
                 "card": {"kind": "choices", "title": "이어서 할 일", "options": _next_options(setup, inp)}})
    db.notify("task_done", "기출 분석이 끝났어요", f"{v['folder']} 세팅으로 기억했어요" + (f" · 난이도 {diff_word}" if diff_word else ""), {"task_id": task_id, "thread_id": thread_id})


def finish_safely(task_id: int, state: dict) -> None:
    try:
        finish(task_id, state)
    except Exception:  # noqa: BLE001  (정리하다 실패해도 카드가 '분석 중'으로 남지 않게 한다)
        traceback.print_exc()
        row = db.one("select thread_id from tasks where id=:i and user_id=:u", i=task_id, u=db.uid())
        _fail(task_id, row["thread_id"] if row else None, "분석은 끝났는데 결과를 읽어 오지 못했어요. 잠시 뒤에 다시 말씀해 주시면 이어서 할게요.", "finish")


# ---------------------------------------------------------------- 대화로 고치기

def edit(a: dict) -> dict:
    """선생님이 말로 세팅을 바꾼다: 유형을 넣고 빼거나, 난이도를 바꾸거나, 기억에서 지운다."""
    rows = all_setups()
    if not rows:
        return {"status": "error", "message": "기출로 정해 둔 세팅이 없다. 지어내지 않는다. 기출을 올리면 정해 둘 수 있다고 알린다."}
    def short(s: str) -> str:      # "한빛고등학교 2학년"과 "한빛고 2학년"을 같은 것으로 본다
        return s.replace(" ", "").replace("등학교", "").replace("학교", "")

    want = short(str(a.get("folder") or ""))
    row = next((r for r in rows if a.get("setup_id") and r["id"] == int(a["setup_id"])), None) or next(
        (r for r in rows if want and (want == short(f"{r['school']}{r['grade']}학년") or want == short(r["school"]) + str(r["grade"]))), None)
    if not row:
        names = [f"{r['school']} {r['grade']}학년" for r in rows]
        if want or a.get("setup_id"):      # 가리킨 세팅이 없다. 하나뿐이라고 그것을 대신 고치거나 지우지 않는다
            return {"status": "error", "setups": names, "message": f"'{a.get('folder') or a.get('setup_id')}'의 세팅은 없다. 있는 세팅: {', '.join(names)}. 아무것도 바꾸지 않았다. 있는 그대로 말한다."}
        if len(rows) > 1:
            return {"status": "choose", "setups": names, "message": "세팅이 여럿이다. 어느 학교·학년의 세팅인지 한 번 여쭤본다."}
        row = rows[0]
    label = f"{row['school']} {row['grade']}학년"
    if a.get("forget"):
        forget(row["id"])
        return {"status": "ok", "forgotten": True, "ui_summary": f"{label} 세팅을 기억에서 지웠어요",
                "message": f"{label} 세팅을 기억에서 지웠다. 뚝딱에 올린 기출과 폴더는 그대로다. 다음부터는 평소 조합으로 잡힌다고 한 문장으로 알린다."}
    ids, diffs = effective(row)
    add = [int(i) for i in a.get("add_type_ids") or [] if str(i).isdigit()]
    drop = {int(i) for i in a.get("remove_type_ids") or [] if str(i).isdigit()}
    unknown = [i for i in add if i not in generation.TYPES]
    if unknown:
        return {"status": "error", "message": f"없는 유형 번호가 있다: {unknown}. tukddak_overview 의 variant_types 에 있는 type_id 만 쓴다."}
    new_ids = [i for i in dict.fromkeys([*ids, *add]) if i not in drop]
    new_diffs = [d for d in ORDER if d in (a.get("difficulties") or [])] if a.get("difficulties") else None
    if new_ids == ids and (new_diffs is None or new_diffs == diffs):
        return {"status": "error", "message": "바뀐 것이 없다. 무엇을 넣거나 뺄지, 난이도를 무엇으로 할지 한 번 여쭤본다."}
    try:
        row = update(row["id"], type_ids=new_ids if new_ids != ids else None, difficulties=new_diffs)
    except ValueError as e:
        return {"status": "error", "message": str(e)}
    ids, diffs = effective(row)
    return {"status": "ok", "setup_id": row["id"], "folder": label, "difficulties": diffs, "types": [generation.TYPES[i]["label"] for i in ids],
            "ui_summary": f"{label} 세팅을 바꿨어요 · 난이도 {'·'.join(diffs) or '정하지 않음'} · 유형 {len(ids)}가지",
            "message": f"{label} 세팅을 바꿔 기억했다. 다음에 만들 때부터 이 값으로 잡힌다. 무엇을 바꿨는지 한 문장으로 알린다."}
