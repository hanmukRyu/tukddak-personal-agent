"""동형모의고사: 학교 기출의 유형 비중대로, 선생님의 시험 범위 지문으로 한 회분을 만든다.

선생님이 "동형모의고사 만들어 줘"라고 하면
- prepare: 서버가 확인 카드에 적을 값을 모두 정한다. 학교·학년, 기출(비서가 기억한 것, 없으면 선생님이 뚝딱에 올려 둔 것), 시험 범위(말한 것, 없으면 저장해 둔 것),
  유형별 문항 수(기출 분석의 비중을 문항 수로 나눈 것), 난이도, 크레딧과 남는 크레딧. 기출이 없거나 분석 중이거나 범위가 없으면 카드 없이 그 까닭을 돌려준다.
  비서가 받은 적 없는 기출(선생님이 뚝딱 웹에서 올려 둔 것)은 바로 분석하지 않는다. 어느 기출인지 적은 고르는 카드를 띄우고, 선생님이 그 기출로 하자고 한 뒤에만 쓴다
  (2026-12-09: 학교 이름만 말했는데 올려 둔 기출을 말없이 분석해 기억했고, 그 시험지는 다른 학교의 것이었다).
- start: 선생님이 카드의 '만들기'를 누른 뒤에만 불린다. 뚝딱 웹과 같은 순서로 접수한다(차감과 작업 기록 → 생성 서버 → 접수 확정).
- poll: 생성 서버가 적는 회차 기록을 읽어 진행 카드를 고친다. 문항이 하나 채택될 때마다 수가 오른다.
- finish: 뚝딱 웹에서는 열려 있는 브라우저가 하는 뒤처리를 이 서버가 한다. 순서는 뚝딱 웹과 같다: 문제지로 묶고 → 실린 문항 수로 환불하고 → 작업을 닫는다.
  그만하기도 여기서 한다(그때까지 받은 문항을 문제지로 묶고 나머지를 환불한다).

크레딧은 한 문항에 20이고, 확인 카드의 '만들기'로만 나간다. 먼저 권하는 제안 카드와 분석 뒤에 이어 띄우는 카드는 모두 확인 카드를 띄우기만 한다.
요청의 모양은 app/tukddak.py 의 '동형모의고사' 절에 모아 두었다.
"""

from __future__ import annotations

import logging
import os
import re
import time
import traceback
import uuid
from datetime import date, datetime, timezone
from typing import Any

from . import db, gateway, generation, tukddak
from .config import settings
from .gateway import Ctx, Refused
from .tukddak import LoginExpired, NotConnected, TukddakError

log = logging.getLogger("mockexam")

TOOL = "tukddak_mock_exam"
RATE = 20                                   # 한 문항의 크레딧(뚝딱의 generation_credit_rate 'school_mock')
DEFAULT_COUNT, MAX_COUNT = 30, 60           # 문항 수를 말하지 않으면 30. 뚝딱이 한 회차에 받는 것은 60까지
LEVELS = {"기출 수준": None, "더 어렵게": {"중": 1, "상": 2}, "조금 쉽게": {"하": 2, "중": 1}}      # 뚝딱 웹의 난이도 세 가지와 그때 보내는 값(difficulty_dist)
SCHOOL_ONLY = "imitation:"                  # 그 학교 시험에만 있는 유형의 번호 머리말
MAX_PASSAGES = 80                           # 한 회차에 싣는 범위 지문의 상한
INSTRUCTIONS_MAX = 600                      # 말로 받은 바꿀 점의 길이. 뚝딱은 4,000자까지 받는다
WISH_KEY = "mockexam:wish"
WEB_KEY = "mockexam:web"                    # 뚝딱에 올려 둔 기출을 두고 선생님이 고른 것(학교·학년마다)
WISH_KEEP_SEC = 6 * 3600                    # 기출이 없어 미뤄 둔 부탁을 기억하는 시간. 이 안에 분석이 끝나면 확인 카드를 이어 띄운다
NEAR_DAYS = 14                              # 시험이 이만큼 안으로 다가오면 먼저 권한다(첫 화면의 제안이 쉬는 기간과 같은 두 주)
REDISPATCH_SEC = 30                         # 생성 서버에 회차 기록이 안 보이면 이만큼 뒤에 같은 요청을 다시 보낸다(뚝딱 웹과 같다)
REDISPATCH_MAX = 3
NO_ROW_GIVE_UP_SEC = float(os.getenv("MOCK_NO_ROW_GIVE_UP_SEC", "600"))      # 이만큼 지나도 회차 기록이 없으면 접수가 안 된 것으로 보고 전액 환불한다
ASSEMBLE_TRIES = int(os.getenv("MOCK_ASSEMBLE_TRIES", "8"))
ASSEMBLE_WAIT_SEC = float(os.getenv("MOCK_ASSEMBLE_WAIT_SEC", "5"))
SETTLE_TRIES = 3
SETTLE_WAIT_SEC = float(os.getenv("MOCK_SETTLE_WAIT_SEC", "10"))
FINALIZING_WAIT_SEC = float(os.getenv("MOCK_FINALIZING_WAIT_SEC", "45"))     # 열려 있는 뚝딱 웹이 같은 회차를 묶는 중이면 이만큼 기다려 본다


def eta(total: int) -> str:
    """뚝딱 웹이 안내하는 시간과 같다."""
    return "보통 20~45분" if int(total) <= 30 else "보통 40~60분"


def watch_limit(total: int) -> float:
    """지켜보기의 끝. 생성 서버는 30문항까지 길게는 60분, 그보다 많으면 75분쯤 쓴다. 그 뒤에도 끝나지 않으면 받은 문항으로 닫는다."""
    return float(os.getenv("MOCK_WATCH_LIMIT_SEC", "0")) or (75 if int(total) <= 30 else 95) * 60


def slow_after(total: int) -> float:
    return float(os.getenv("MOCK_SLOW_AFTER_SEC", "0")) or (45 if int(total) <= 30 else 60) * 60


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


# ---------------------------------------------------------------- 유형별 문항 수 (뚝딱 웹의 buildMockPlan 과 같은 계산)

def distribute(shares: list[float], total: int) -> list[int]:
    """비중을 문항 수로 나눈다. 내림한 뒤 남은 문항을 소수점 아래가 큰 순서로 하나씩 준다(합이 꼭 total 이 된다)."""
    s = sum(shares)
    if s <= 0 or total <= 0:
        return [0 for _ in shares]
    raw = [x / s * total for x in shares]
    out = [int(r) for r in raw]
    left = total - sum(out)
    for i in sorted(range(len(raw)), key=lambda i: (-(raw[i] - int(raw[i])), i))[:max(0, left)]:
        out[i] += 1
    return out


def type_rows(profile: dict, total: int) -> list[dict]:
    """기출 분석의 유형을 비중이 큰 순서로(그 학교만의 유형은 맨 뒤로) 늘어놓고, 문항 수를 비중대로 나눈다. 0문항인 줄도 남긴다(주문서에서 더할 수 있게)."""
    entries = [e for e in (profile.get("type_entries") or []) if isinstance(e, dict) and e.get("type_id")
               and int(e.get("observed_count") or 0) > 0 and float(e.get("share") or 0) > 0]
    entries.sort(key=lambda e: (-float(e["share"]), -int(e["observed_count"])))
    entries = [e for e in entries if not str(e["type_id"]).startswith(SCHOOL_ONLY)] + [e for e in entries if str(e["type_id"]).startswith(SCHOOL_ONLY)]
    counts = distribute([float(e["share"]) for e in entries], total)
    out, unnamed = [], 0
    for e, n in zip(entries, counts):
        tid = str(e["type_id"])
        only = tid.startswith(SCHOOL_ONLY)
        label = str(e.get("type_label_ko") or "").strip()
        if not label or label.startswith(SCHOOL_ONLY):
            unnamed += 1 if only else 0
            label = f"우리 학교만의 유형 {unnamed}" if only else tid
        out.append({"type_id": tid, "label": label[:40], "count": n, "suggested": n, "observed": int(e["observed_count"]), "school_only": only,
                    "thin": e.get("support_level") == "insufficient_history"})
    return out


def _apply_custom(rows: list[dict], asked: list) -> tuple[list[dict], bool]:
    """선생님이 고친 유형별 문항 수를 얹는다. 유형은 번호나 이름으로 찾는다. 고친 것이 있으면 True."""
    by_id = {r["type_id"]: r for r in rows}
    by_label = {r["label"].replace(" ", ""): r for r in rows}
    changed, unknown = False, []
    for t in asked or []:
        if not isinstance(t, dict):
            continue
        key = str(t.get("type_id") or t.get("label") or "").strip()
        row = by_id.get(key) or by_label.get(key.replace(" ", ""))
        if not row:
            unknown.append(key)
            continue
        try:
            n = max(0, int(t.get("count")))
        except (TypeError, ValueError):
            continue
        changed = changed or n != row["count"]
        row["count"] = n
    if unknown:
        raise Refused(f"이 학교 기출에 없는 유형이 있다: {unknown}. 동형모의고사는 기출에 나온 유형으로만 만든다. 쓸 수 있는 유형: "
                      + ", ".join(f"{r['label']}[{r['type_id']}]" for r in rows) + ". 선생님께 그렇다고 말하고 이 가운데서 다시 정한다.",
                      ui_summary="기출에 없는 유형은 넣을 수 없어요")
    return rows, changed


def _type_line(rows: list[dict]) -> str:
    return "\n".join(generation._pack([f"{r['label']} {r['count']}" for r in rows if r["count"] > 0]))


# ---------------------------------------------------------------- 학교·학년, 기출, 분석

def _norm(s: str) -> str:
    return re.sub(r"\s+", "", s or "").replace("고등학교", "고")


def _pick_folder(wanted: str | None) -> dict:
    """어느 학교·학년의 동형모의고사인가. 말한 것이 있으면 그것, 없으면 기출을 기억해 둔 폴더. 가릴 수 없으면 한 번 여쭤보게 한다."""
    from . import examsetup

    fs = generation.folders()
    if not fs:
        raise _no_exams(None)
    if wanted:
        w = _norm(wanted)
        hit = [f for f in fs if wanted in (f["key"], f["label"]) or w in _norm(f["label"]) or _norm(f["label"]) in w]
        if not hit:      # '한빛고 2학년'처럼 학년을 붙여 줄여 말했다
            g = re.search(r"([1-3])\s*학년|고\s*([1-3])", wanted)
            school = _norm(re.sub(r"([1-3])\s*학년|고\s*[1-3](?!\S)", "", wanted))
            hit = [f for f in fs if school and school in _norm(f["school"]) and (not g or f["grade"] == (g.group(1) or g.group(2)))]
        if len(hit) == 1:
            return hit[0]
        if not hit:      # 말한 학교가 뚝딱에 없다. 하나 있는 다른 학교의 것으로 잡지 않는다
            names = ", ".join(f["label"] for f in fs[:8])
            raise Refused(f"선생님이 말한 '{wanted}'에 맞는 학교·학년이 뚝딱에 없다(있는 것: {names}). 다른 학교의 것으로 만들지 않는다. 아무것도 만들지 않았고 차감도 없다. "
                          "그 학교의 기출 시험지를 보내 주시면 등록부터 한다고 말하거나, 있는 것 가운데 어느 것인지 한 번 여쭤본다.",
                          ui_summary="그 학교는 아직 뚝딱에 없어요", ui_asks=True)
        fs = hit
    with_setup = {r["folder_key"] for r in examsetup.all_setups()}
    known = [f for f in fs if f["key"] in with_setup]
    if len(known) == 1:
        return known[0]
    if len(fs) == 1:
        return fs[0]
    names = ", ".join(f["label"] for f in (known or fs)[:8])
    raise Refused(f"어느 학교·학년의 동형모의고사인지 가릴 수 없다. 선생님께 한 번 여쭤본다(폴더: {names}). 답을 들으면 folder 에 넣어 다시 부른다.",
                  ui_summary="어느 학교·학년인지 여쭤볼게요", ui_asks=True)


def _no_exams(folder: dict | None, skipped: bool = False) -> Refused:
    where = f"{folder['label']}의 " if folder else ""
    if skipped:      # 뚝딱에 올려 둔 기출은 쓰지 않기로 하셨다. 새 기출을 받는다
        return Refused(
            f"{where}뚝딱에 올려 두신 기출은 쓰지 않기로 했다(앞으로도 이 기출은 쓰지 않는다). 아무것도 만들지 않았고 차감도 없다. "
            "선생님께 새 기출 시험지 한 부를 사진이나 PDF 로 이 대화에 보내 달라고 한다. 분석은 3~6분쯤 걸리고 크레딧은 들지 않는다. "
            "기출을 받으면 tukddak_exam_setup 을 부른다. 분석이 끝나면 앱이 동형모의고사 확인 카드를 바로 이어서 띄우니, 선생님이 다시 부탁하지 않아도 된다고 알려 준다.",
            ui_summary="새 기출을 보내 주세요", ui_asks=True, need="exams")
    return Refused(
        f"동형모의고사는 학교 기출을 분석한 뒤에 만들 수 있는데, {where}기출이 아직 없다(비서의 기억에도, 선생님이 뚝딱에 올려 둔 것에도 없다). 아무것도 만들지 않았고 차감도 없다. "
        "선생님께 그렇다고 말하고, 기출 시험지 한 부를 사진이나 PDF 로 이 대화에 보내 달라고 한다. 분석은 3~6분쯤 걸리고 크레딧은 들지 않는다. "
        "기출을 받으면 tukddak_exam_setup 을 부른다. 분석이 끝나면 앱이 동형모의고사 확인 카드를 바로 이어서 띄우니, 선생님이 다시 부탁하지 않아도 된다고 알려 준다.",
        ui_summary="학교 기출이 아직 없어요", ui_asks=True, need="exams")


def _term(today: date) -> tuple[int, int, date]:
    """지금 학기(뚝딱 웹의 currentExamSeason): 3~8월은 1학기, 9~12월은 2학기, 1~2월은 전해의 2학기."""
    if 3 <= today.month <= 8:
        return today.year, 1, date(today.year, 3, 1)
    year = today.year if today.month >= 9 else today.year - 1
    return year, 2, date(year, 9, 1)


def _fresh(row: dict, today: date) -> bool:
    """이번 학기의 기출인가: 이번 학기에 올렸거나, 시험지에 적힌 학년도와 학기가 지금과 같다."""
    year, sem, start = _term(today)
    try:
        if datetime.fromisoformat(str(row.get("created_at")).replace("Z", "+00:00")).date() >= start:
            return True
    except ValueError:
        pass
    meta = row.get("exam_meta") or {}
    return meta.get("year") == year and meta.get("semester") == sem


def _exam_name(meta: dict) -> str:
    kind = str(meta.get("exam_type") or "")
    return " ".join(x for x in (f"{meta['year']}학년도" if meta.get("year") else "", f"{meta['semester']}학기" if meta.get("semester") else "",
                                kind if kind.endswith("고사") else f"{kind}고사" if kind else "") if x) or "기출"


def _questions(row: dict) -> int | None:
    part = row.get("partial") if isinstance(row.get("partial"), dict) else {}
    n = part.get("extracted_question_count") or (row.get("exam_meta") or {}).get("declared_question_count")
    return int(n) if n else None


def exams_for(folder: dict) -> dict:
    """이 학교·학년에서 쓸 기출을 고른다. 비서가 기억한 기출을 먼저 쓰고, 선생님이 뚝딱에 올려 둔 것이 더 많으면 그쪽을 쓴다.
    {ids, accepted, exam_kind, label, note, when, stale, weak, setup, rows(뚝딱의 기록), school_id, unasked}. 쓸 기출이 없으면 ids 가 비어 있다.
    선생님이 쓰지 않기로 한 기출(고르는 카드에서 새 기출을 보내기로 한 것)은 뺀다. unasked 는 비서가 받은 적이 없고 선생님께 여쭤본 적도 없는 기출이다:
    비어 있지 않으면 고르는 카드로 여쭤본 뒤에 쓴다(_settle_uploaded)."""
    from . import examsetup

    ps = tukddak.project_school(folder["project_id"]) or {}
    school_id = ps.get("school_id")
    found = tukddak.exam_extractions(school_id, folder["school"], folder["grade"])
    if not found and school_id is None:      # 폴더에는 학교 번호가 없는데 기출은 학교 번호로 올라가 있을 수 있다(비서가 학교 목록에서 찾아 올린 경우). 이름 그대로인 학교로 한 번 더 찾는다
        named = tukddak.schools(folder["school"], exact=True)
        if len(named) == 1:
            found = tukddak.exam_extractions(int(named[0]["id"]), folder["school"], folder["grade"])
            school_id = int(named[0]["id"]) if found else None
    remote = [r for r in found if r.get("status") == "succeeded"]
    partial = [r["id"] for r in remote if isinstance(r.get("partial"), dict) and int(r["partial"].get("missing_question_count") or 0) > 0]
    consents = tukddak.partial_consents(partial) if partial else set()
    web = _web(folder["key"])
    usable = [r for r in remote if (r["id"] in consents if r["id"] in partial else r.get("is_valid") is not False and not r.get("errors"))
              and r["id"] not in (web.get("no") or [])]
    # ↑ 뚝딱 웹의 blocksProfileAnalysis 와 같다: 읽기에 실패한 기출은 빼고, 일부만 읽힌 기출은 선생님이 동의한 것만 쓴다
    by_id = {r["id"]: r for r in remote}
    setup = examsetup.for_folder(folder["key"])
    # 비서가 기억한 기출. 뚝딱의 목록에서 사라진 것(선생님이 지운 것)은 뺀다. 목록을 아예 못 찾았으면(폴더의 학교 표기가 달라진 경우) 기억을 그대로 믿는다
    mine = [x for x in ((setup or {}).get("exams") or []) if x.get("extraction_id") and (not remote or x["extraction_id"] in by_id)]
    mine_ids = [x["extraction_id"] for x in mine]
    theirs = [r["id"] for r in usable]
    from_web = len(theirs) > len(mine_ids)
    ids = theirs if from_web else mine_ids
    accepted = [i for i in ids if i in consents or any(x["extraction_id"] == i and x.get("accepted_partial") for x in mine)]
    if from_web or not mine:
        newest = by_id.get(ids[0]) if ids else None
        kind = "중간" if "중간" in str(((newest or {}).get("exam_meta") or {}).get("exam_type") or "") else "기말"
        first = _exam_name((newest or {}).get("exam_meta") or {})
    else:
        kind = mine[-1].get("exam_kind") or "기말"
        first = mine[-1].get("label") or "기출"
    today = db.now_kst().date()
    note = ""
    if from_web and mine_ids:
        note = f"뚝딱에 올려 두신 {len(theirs)}부를 모두 썼어요\n(비서가 기억한 것은 {len(mine_ids)}부)"
    elif from_web:
        note = "뚝딱에 올려 두신 기출이에요"
    rows = [by_id[i] for i in ids if i in by_id]
    newest = max((d for d in (_uploaded(r) for r in rows) if d), default=None)
    when = f"{'가장 최근 ' if len(rows) > 1 else ''}{newest.month}월 {newest.day}일에 올림" if newest else ""
    return {"ids": ids, "accepted": accepted, "exam_kind": kind, "label": first + (f" 외 {len(ids) - 1}부" if len(ids) > 1 else ""), "note": note, "when": when,
            "stale": bool(ids) and not any(i not in by_id or _fresh(by_id[i], today) for i in ids), "from_web": from_web, "setup": setup, "school_id": school_id,
            "rows": rows, "unasked": [] if mine_ids else [i for i in theirs if i not in (web.get("ok") or [])]}


# ---------------------------------------------------------------- 뚝딱에 올려 둔 기출: 무엇이 있는지 보여 드리고, 고르신 뒤에만 쓴다

def _web(folder_key: str) -> dict:
    """뚝딱에 올려 둔 기출을 두고 선생님이 고른 것: {shown: 고르는 카드에 보여 드리고 답을 기다리는 것, ok: 쓰기로 한 것, no: 쓰지 않기로 한 것}. 값은 추출 번호의 목록."""
    got = (db.ukv_get(WEB_KEY) or {}).get(folder_key)
    return got if isinstance(got, dict) else {}


def _web_set(folder_key: str, **lists: list[str]) -> None:
    every = db.ukv_get(WEB_KEY) or {}
    db.ukv_set(WEB_KEY, {**every, folder_key: {**_web(folder_key), **{k: sorted(set(v)) for k, v in lists.items()}}})


def _uploaded(row: dict) -> date | None:
    """그 기출을 뚝딱에 올린 날(한국 날짜)."""
    try:
        return datetime.fromisoformat(str(row.get("created_at")).replace("Z", "+00:00")).astimezone(db.KST).date()
    except ValueError:
        return None


def _exam_item(row: dict, folder: dict) -> dict:
    """고르는 카드의 기출 한 줄. 시험지에서 읽은 것만 적는다: 학기와 시험 종류를 못 읽었으면 그렇다고 적고, 시험지에 적힌 학교가 폴더와 다르면 알린다."""
    meta = row.get("exam_meta") or {}
    name, n, day = _exam_name(meta), _questions(row), _uploaded(row)
    item: dict[str, Any] = {"title": name} if name != "기출" else {"title": "학기·시험 종류를 읽지 못했어요", "dim": True}
    item["sub"] = " · ".join(x for x in (f"{n}문항" if n else "", str(meta.get("subject") or "").strip(), f"{day.month}월 {day.day}일에 올림" if day else "") if x)
    school = str(meta.get("school_name") or "").strip()
    if school and _norm(school) not in _norm(folder["school"]) and _norm(folder["school"]) not in _norm(school):
        short = school.replace("고등학교", "고")
        last = short[-1]
        item["warn"] = f"시험지에 적힌 학교는 {short}{'이에요' if '가' <= last <= '힣' and (ord(last) - 0xAC00) % 28 else '예요'}"
    return item


def pick_head(label: str, n: int) -> str:
    return f"{label}은 뚝딱에 올려 두신 기출이 {n}부 있어요. 이 기출로 분석할까요, 새 기출을 보내 주실래요?"


def _pick(folder: dict, ex: dict) -> Refused:
    """고르는 카드: 뚝딱에 올려 둔 기출을 보여 드리고, 그 기출로 할지 새 기출을 보낼지 여쭌다. 아직 아무것도 분석하지 않았다."""
    rows = [r for r in ex["rows"] if r["id"] in ex["unasked"]]
    items = [_exam_item(r, folder) for r in rows]
    n = len(rows)
    lines = " / ".join(f"{i}. {x['title']}({x['sub']}){' ' + x['warn'] if x.get('warn') else ''}" for i, x in enumerate(items, 1))
    use = {"key": "use", "label": "이 기출로 분석하기" if n == 1 else f"{n}부 모두로 분석하기", "sub": "3~6분쯤 걸려요 · 크레딧은 들지 않아요",
           "prompt": "이 기출로 분석해 줘" if n == 1 else f"이 기출 {n}부로 분석해 줘"}
    new = {"key": "new", "label": "새 기출 보내기", "sub": "사진이나 PDF 로 보내 주세요", "prompt": "그 기출 말고 새 기출을 보낼게"}
    return Refused(
        f"{folder['label']}의 기출 {n}부를 뚝딱에서 찾았다. 선생님이 전에 뚝딱에 올려 둔 것이고 이 대화로 받은 것이 아니다: {lines}. "
        "아직 분석하지 않았고 아무것도 만들지 않았다. 어느 기출인지 적은 고르는 카드를 답 아래에 붙였다. "
        f"답에서는 이 문장을 그대로 말한다: \"{pick_head(folder['label'], n)}\" 카드에 적힌 것을 다시 읊지 않는다. "
        "선생님이 이 기출로 하자고 하면 uploaded 에 'use' 를 넣어 같은 folder 로 다시 부르고, 새 기출을 보내겠다고 하면 uploaded 에 'skip' 을 넣어 다시 부른다. "
        "선생님이 고르기 전에는 uploaded 를 넣지 않는다.",
        ui_summary="어느 기출로 할지 여쭤볼게요", ui_asks=True, need="pick",
        ui_card={"kind": "choices", "title": "어느 기출로 할까요?", "items": items, "options": [use, new]})


def _settle_uploaded(ctx: Ctx, a: dict, folder: dict, ex: dict) -> dict:
    """비서가 받은 적 없는 기출(선생님이 뚝딱에 올려 둔 것)은 선생님이 고른 뒤에만 쓴다. 고르기 전이면 분석하지 않고 고르는 카드를 띄운다.
    고른 것은 기억한다: 쓰기로 한 기출은 다시 묻지 않고, 쓰지 않기로 한 기출은 다시 끌어오지 않는다."""
    key, web = folder["key"], _web(folder["key"])
    asked_before = set(ex["unasked"]) <= set(web.get("shown") or [])      # 카드로 보여 드린 적이 없으면 모델이 넣은 값은 받지 않는다
    choice = a.get("uploaded") if asked_before else None
    if choice == "use":
        _web_set(key, ok=[*(web.get("ok") or []), *ex["unasked"]], shown=[])
        db.ukv_set(WISH_KEY, None)      # 카드를 띄우며 미뤄 둔 부탁은 지금 잇는다(분석이 더 필요하면 아래에서 다시 적어 둔다)
        return {**ex, "unasked": []}
    if choice == "skip":
        _web_set(key, no=[*(web.get("no") or []), *ex["unasked"]], shown=[])
        return {**exams_for(folder), "skipped": True}
    _web_set(key, shown=ex["unasked"])
    _remember_wish(ctx, a, key)
    raise _pick(folder, ex)


def _profile(folder: dict, ex: dict) -> dict:
    """그 기출 묶음의 출제 분석. 뚝딱에 저장된 것이 있으면 바로 받는다. 없으면 분석을 맡기고(몇 분 걸린다) {"job": 번호} 를 돌려준다."""
    setup = ex.get("setup")
    if setup and setup.get("profile_id") and not ex["from_web"]:
        pf = tukddak.exam_profile(setup["profile_id"])
        if pf and pf.get("status") == "succeeded" and (pf.get("profile") or {}).get("type_entries"):
            return {"profile": pf["profile"], "id": setup["profile_id"]}
    res = tukddak.exam_profile_start(ex["ids"], ex["exam_kind"], int(folder["grade"]), ex["accepted"])
    inline = (res.get("result") or {}).get("profile") if isinstance(res.get("result"), dict) else None
    if isinstance(inline, dict) and inline.get("type_entries"):
        return {"profile": inline, "id": (res.get("result") or {}).get("profile_id") or res.get("profile_job_id")}
    if res.get("status") == "failed":
        raise TukddakError("PROFILE_FAILED", "뚝딱이 출제 분석을 끝내지 못했어요", 422, detail=str(res.get("error") or ""))
    job = res.get("profile_job_id")
    if job:
        pf = tukddak.exam_profile(job)
        if pf and pf.get("status") == "succeeded" and (pf.get("profile") or {}).get("type_entries"):
            return {"profile": pf["profile"], "id": job}
        return {"job": job}
    raise TukddakError("PROFILE_FAILED", "뚝딱이 출제 분석을 받지 않았어요", 502)


def _watch_analysis(ctx: Ctx, folder: dict, ex: dict, job: str) -> int | None:
    """선생님이 뚝딱에 올려 둔 기출의 분석을 맡겼다. 기출 등록과 같은 작업 카드로 지켜보고, 끝나면 그 결과를 기억한다(app/examsetup.py 의 poll, finish 를 그대로 쓴다)."""
    from . import workflows

    rows = ex["rows"]
    if not rows:
        return None
    newest = rows[0]
    prior = [{"extraction_id": r["id"], "label": _exam_name(r.get("exam_meta") or {}), "questions": _questions(r), "expected": _questions(r),
              "exam_kind": "중간" if "중간" in str((r.get("exam_meta") or {}).get("exam_type") or "") else "기말",
              "missing": [], "accepted_partial": r["id"] in ex["accepted"]} for r in reversed(rows[1:])]
    t = db.one(
        """insert into tasks (user_id, thread_id, title, kind, input, status, progress, steps) values (:u,:th,:ti,'exam_setup',cast(:i as jsonb),'running',48,cast(:s as jsonb))
           returning id""",
        u=db.uid(), th=ctx.thread_id, ti=f"{folder['label']} · 기출 분석",
        i={"phase": "analyzing", "extraction_id": newest["id"], "profile_job_id": job, "school": folder["school"], "school_id": ex["school_id"],
           "grade": int(folder["grade"]), "folder_key": folder["key"], "folder": folder["label"], "folder_created": False, "exam_kind": ex["exam_kind"],
           "exam_label": _exam_name(newest.get("exam_meta") or {}), "attachment_ids": [], "file_kind": "pdf", "prior_exams": prior, "others": [],
           "accepted_partial": newest["id"] in ex["accepted"], "attempt": 0, "from_web": True},
        s=db.jsonb([{"at": db.now_kst().strftime("%H:%M:%S"), "text": "뚝딱에 올려 두신 기출의 출제 분석을 맡겼어요"}]))
    try:
        workflows.start_exam_setup_watch(t["id"])
    except Exception:  # noqa: BLE001  (지켜보기를 못 띄우면 카드가 남지 않게 닫는다)
        traceback.print_exc()
        db.q("update tasks set status='failed', result='분석을 지켜보지 못했어요' where id=:i and user_id=:u", i=t["id"], u=db.uid())
        return None
    return t["id"]


# ---------------------------------------------------------------- 미뤄 둔 부탁: 기출이 없거나 분석 중일 때 받은 부탁을 분석이 끝난 자리에서 잇는다

def _remember_wish(ctx: Ctx, a: dict, folder_key: str | None) -> None:
    db.ukv_set(WISH_KEY, {"thread_id": ctx.thread_id, "folder_key": folder_key, "at": time.time(),
                          "asked": {k: a[k] for k in ("refs", "count", "difficulty", "request") if a.get(k)}})


def wish_for(folder_key: str) -> dict | None:
    w = db.ukv_get(WISH_KEY)
    if not isinstance(w, dict) or time.time() - float(w.get("at") or 0) > WISH_KEEP_SEC or w.get("folder_key") not in (None, folder_key):
        return None
    return w


# ---------------------------------------------------------------- 시험 범위

def _saved_range(folder_key: str) -> dict | None:
    """그 폴더에 저장해 둔 시험 범위. 지금 시험철의 것을 먼저, 없으면 가장 최근에 저장한 것."""
    ranges = [r for r in generation.saved_ranges() if r["folder_key"] == folder_key]
    if not ranges:
        return None
    season = generation._season_of(folder_key, db.now_kst().date(), generation._pref_map("home_seasons:manualSeasons:"))
    return next((r for r in ranges if r["key"] == f"{folder_key}|{season}"), ranges[0])


def passage_inputs(passages: list[dict]) -> tuple[list[dict], list[str]]:
    """범위 지문을 생성 서버가 받는 모양으로(뚝딱 웹의 buildMockExamScopePreset). 본문을 그대로 싣는다. (지문들, 화면에 보일 이름들)"""
    out, titles, used = [], [], set()
    for i, p in enumerate(passages):
        text = (p.get("text") or "").strip()
        if not text:
            continue
        if p["kind"] == "mock":
            base, cost = p["original_question_id"], "mock_exam"
            source = {k: v for k, v in p["source"].items() if v not in (None, "")} | {"original_question_id": p["original_question_id"]}
        else:
            base = p.get("supplementary_passage_id") if p["kind"] == "supplementary" else p.get("passage_id")
            cost = "supplementary_material" if p["kind"] == "supplementary" else "external_passage"
            source = {"source_organization": p["label"]}
        pid = str(base or f"scope-{i + 1}")
        if pid in used:
            pid = f"{pid}#{i + 1}"
        used.add(pid)
        out.append({"passage_id": pid, "text": text, "source": source, **({"cost_source_type": cost} if base else {})})
        titles.append(p["label"])
    return out, titles


# ---------------------------------------------------------------- 확인 카드 준비 (모델이 도구를 부르면 서버가 채운다)

def prepare(ctx: Ctx, a: dict) -> dict:
    """확인 카드에 적을 값을 서버가 정한다. 크레딧과 잔액, 유형별 문항 수는 여기서만 정해진다."""
    try:
        return _plan(ctx, a)
    except (NotConnected, LoginExpired, TukddakError) as e:
        raise Refused(generation.explain(e), ui_summary=generation.line(e)) from e


def _pending_card(thread_id: int | None, folder_key: str | None = None) -> dict | None:
    """이 대화에 띄워 둔, 아직 누르지 않은 동형모의고사 확인 카드(가장 최근 것). folder_key 를 주면 그 학교·학년의 것만. 돌려주는 값은 카드에 적힌 값에 _id 를 더한 것."""
    for r in db.q("""select id, args from approvals where user_id=:u and tool=:t and status='pending' and expires_at > now()
                     and (cast(:th as bigint) is null or thread_id = :th) order by id desc limit 5""", u=db.uid(), t=TOOL, th=thread_id):
        args = r["args"] or {}
        if not args.get("_ask") and args.get("types") and (folder_key is None or (args.get("folder") or {}).get("key") == folder_key):
            return {**args, "_id": r["id"]}
    return None


def _plan(ctx: Ctx, a: dict) -> dict:
    from . import examsetup

    said = str(a.get("folder") or "").strip() or None
    if not said:      # 학교를 다시 말하지 않았다. 이 대화에 띄워 둔 확인 카드가 있으면 그 학교의 이야기다(다른 학교로 넘어가지 않는다)
        said = ((_pending_card(ctx.thread_id) or {}).get("folder") or {}).get("key")
    try:
        folder = _pick_folder(said)
    except Refused as e:
        if e.extra.get("need") == "exams":
            _remember_wish(ctx, a, None)
        raise
    busy = examsetup.running_for(folder["key"])
    if busy:      # 기출 분석이 아직 돌고 있다. 끝나면 확인 카드를 이어 띄운다
        _remember_wish(ctx, a, folder["key"])
        if "답을 기다리고" in busy["shown"]:      # 분석이 도는 것이 아니라 선생님의 답(빠진 쪽을 다시 보낼지, 읽힌 문항으로 갈지)을 기다리고 있다
            raise Refused(busy["message"].replace("이번 기출은 그 뒤에 다시 부른다.", "그 답을 받아 분석이 끝나면 앱이 동형모의고사 확인 카드를 바로 이어서 띄운다.")
                          + " 동형모의고사는 아직 만들지 않았고 차감도 없다.", ui_summary=busy["shown"], ui_asks=True)
        raise Refused(f"{folder['label']}의 기출 분석이 아직 돌고 있다. 동형모의고사는 그 분석이 끝난 뒤에 만들 수 있다. 분석이 끝나면 앱이 동형모의고사 확인 카드를 바로 이어서 띄운다고 "
                      "한 문장으로 말한다(선생님이 다시 부탁하지 않아도 된다). 아직 아무것도 만들지 않았고 차감도 없다.",
                      ui_summary="기출 분석이 끝나면 바로 이어서 준비할게요", ui_asks=True)
    ex = exams_for(folder)
    if ex["unasked"]:
        ex = _settle_uploaded(ctx, a, folder, ex)
    if not ex["ids"]:
        _remember_wish(ctx, a, folder["key"])
        raise _no_exams(folder, skipped=bool(ex.get("skipped")))
    try:
        pf = _profile(folder, ex)
    except TukddakError as e:
        if "insufficient_history_questions" in (e.detail or ""):
            raise Refused(f"{folder['label']}의 기출은 읽힌 문항이 너무 적어서(10문항 미만) 출제 분석이 되지 않는다. 그래서 동형모의고사를 만들 수 없다. 아무것도 만들지 않았다. "
                          "선생님께 그렇다고 말하고, 그 학교의 다른 기출을 한 부 더 보내 주시면 합쳐서 분석한다고 알려 준다.",
                          ui_summary="기출의 문항이 너무 적어서 분석이 안 돼요", ui_asks=True) from e
        raise
    if pf.get("job"):      # 뚝딱에 올려 둔 기출을 아직 분석한 적이 없다. 분석을 맡기고, 끝나면 확인 카드를 이어 띄운다
        _remember_wish(ctx, a, folder["key"])
        watching = _watch_analysis(ctx, folder, ex, pf["job"])
        raise Refused(f"{folder['label']}의 기출 {len(ex['ids'])}부를 뚝딱에서 찾았는데 아직 출제 분석이 안 돼 있어서 지금 분석을 맡겼다(3~6분쯤, 크레딧 없음"
                      + (f", 작업 #{watching}" if watching else "") + "). 분석이 끝나면 앱이 결과를 기억하고 동형모의고사 확인 카드를 바로 이어서 띄운다고 한두 문장으로 말한다. "
                      "아직 아무것도 만들지 않았고 차감도 없다.", ui_summary="뚝딱에 올려 두신 기출을 분석하고 있어요", ui_asks=True,
                      **({"task_id": watching} if watching else {}))
    profile = pf["profile"]
    rows = type_rows(profile, DEFAULT_COUNT)
    if not rows:
        raise Refused(f"{folder['label']}의 기출 분석에 유형이 하나도 없어 동형모의고사를 만들 수 없다. 다른 기출을 한 부 더 보내 달라고 한다.", ui_summary="기출 분석에 유형이 없어요")

    # 시험 범위: 이번에 말한 것, 없으면 그 폴더에 저장해 둔 것
    # 문항 수를 새로 말하지 않고 한두 줄이나 난이도만 고치는 부름이면, 선생님이 보고 있던 카드(같은 학교의 아직 누르지 않은 확인 카드)에서 시작한다
    shown = _pending_card(ctx.thread_id, folder["key"])
    prev = shown if shown and not a.get("count") and (a.get("types") or a.get("difficulty")) else None
    refs = generation.clean_refs(a.get("refs"))
    saved, kept_scope = None, ""
    if not refs and prev and prev.get("refs"):      # 범위를 다시 말하지 않았다. 그 카드의 범위 그대로다
        refs, kept_scope = prev["refs"], prev.get("scope_note") or ""
    if not refs:
        saved = _saved_range(folder["key"])
        if not saved:
            raise Refused(f"{folder['label']}의 기출은 준비돼 있다({ex['label']}). 그런데 이번 시험 범위가 뚝딱에 저장돼 있지 않다. 선생님께 기출은 준비돼 있으니 이번 시험 범위만 "
                          "알려 달라고 한다(예: '9월 모의고사 18~40번', 부교재 이름과 단원, 등록해 둔 지문 묶음). 답을 들으면 tukddak_find_material 로 찾아 그 refs 를 넣어 다시 부른다. "
                          "아직 아무것도 만들지 않았다.", ui_summary="시험 범위만 알려 주세요", ui_asks=True, need="scope")
        refs = saved["refs"]
    found = [p for p in generation.resolve(refs) if (p.get("text") or "").strip()]
    if not found:
        raise Refused("그 범위에서 쓸 수 있는 지문을 뚝딱에서 찾지 못했다. 선생님께 그렇다고 말하고 범위를 다시 알려 달라고 한다.", ui_summary="그 범위의 지문을 찾지 못했어요", ui_asks=True)
    passages = found[:MAX_PASSAGES]

    # 문항 수와 유형별 문항 수
    try:
        count = int(a["count"]) if a.get("count") else None
    except (TypeError, ValueError):
        count = None
    if count is not None and not 1 <= count <= MAX_COUNT:
        raise Refused(f"동형모의고사는 한 번에 1~{MAX_COUNT}문항을 만든다(요청 {count}문항). 선생님께 그렇다고 말하고 문항 수를 다시 정한다.", ui_summary=f"한 번에 {MAX_COUNT}문항까지 만들어요")
    rows = type_rows(profile, count or DEFAULT_COUNT)
    edited = False
    if prev and count is None:      # 그 카드의 줄에서 시작한다(기출 비중으로 다시 나누면 고치지 않은 줄까지 바뀐다)
        was = {str(r.get("type_id")): int(r.get("count") or 0) for r in prev["types"]}
        for r in rows:
            r["count"] = was.get(str(r["type_id"]), 0)
        edited = bool(prev.get("types_edited"))
    if a.get("types"):
        rows, changed = _apply_custom(rows, a["types"])
        edited = edited or changed
    total = sum(r["count"] for r in rows)
    if total < 1:
        raise Refused("만들 문항이 0개다. 유형별 문항 수를 다시 정한다.")
    if total > MAX_COUNT:
        raise Refused(f"유형별 문항 수의 합이 {total}문항이다. 한 번에 {MAX_COUNT}문항까지 만든다. 선생님께 그렇다고 말하고 줄인다.", ui_summary=f"한 번에 {MAX_COUNT}문항까지 만들어요")
    level = a.get("difficulty") if a.get("difficulty") in LEVELS else (prev or {}).get("difficulty") if (prev or {}).get("difficulty") in LEVELS else "기출 수준"
    request = re.sub(r"\s+", " ", str(a.get("request") or (prev or {}).get("request") or "")).strip()[:INSTRUCTIONS_MAX]

    bal = tukddak.balance()
    credits = 0 if bal["exempt"] else RATE * total
    asked = {k: a[k] for k in ("folder", "refs", "count", "difficulty", "request") if a.get(k)} | {"folder": folder["key"]}
    if credits > bal["balance"]:      # 모자라면 잔액으로 되는 문항 수를 계산해 고르게 한다(아무것도 차감하지 않았다)
        return {"_ask": "credits", "needed": credits, "balance": bal["balance"], "total": total, "affordable": min(bal["balance"] // RATE, MAX_COUNT),
                "folder": {"key": folder["key"], "label": folder["label"]}}

    if shown and not a.get("_refit"):      # 같은 학교의 새 카드가 앞의 카드를 대신한다. 두 장이 함께 살아 있으면 둘 다 눌러 두 번 차감될 수 있다(주문서의 '바꾸기'는 부른 쪽이 닫는다)
        gateway.reject_approval(shown["_id"])
    thin = sum(1 for r in rows if r["thin"] and r["count"] > 0)
    warnings = []
    if (ex.get("setup") or {}).get("weak") or thin * 2 > sum(1 for r in rows if r["count"] > 0):
        warnings.append("기출이 적어서 유형마다 근거가 한두 문항뿐이에요. 기출을 더 올리시면 더 닮게 만들 수 있어요.")
    if ex["stale"]:
        warnings.append("이번 학기 기출이 없어서 지난 학기 기출을 근거로 만들어요.")
    return {"folder": {"key": folder["key"], "label": folder["label"], "project_id": folder["project_id"], "school": folder["school"], "grade": folder["grade"]},
            "school_id": ex["school_id"], "extraction_ids": ex["ids"], "accepted_partial": ex["accepted"], "exam_kind": ex["exam_kind"], "profile_id": pf.get("id"),
            "exams": ex["label"], "exams_note": "\n".join(x for x in (ex["note"], ex["when"]) if x), "refs": [p["ref"] for p in passages], "scope": generation._scope_label(passages),
            "scope_note": f"저장해 두신 {saved['season'].split('년 ', 1)[-1]} 범위" if saved else kept_scope, "passage_count": len(passages),
            "types": rows, "types_edited": edited, "total": total, "difficulty": level, "request": request, "warnings": warnings,
            "credits": credits, "balance": bal["balance"], "balance_after": bal["balance"] - credits, "exempt": bal["exempt"],
            "title": f"{folder['label']} 동형모의고사 {total}문항", "_asked": asked}


def tier_of(ctx: Ctx, a: dict) -> str:
    """고르는 카드만 띄울 때(크레딧이 모자람)는 확인 없이 바로 답하고, 그 밖에는 늘 확인 카드를 거친다."""
    return "T0" if a.get("_ask") else "T3"


def rows_of(a: dict) -> list[list[str]]:
    if a.get("_ask"):
        return []
    credit = "0 (크레딧이 차감되지 않는 계정이에요)" if a.get("exempt") else f"{a.get('credits', 0):,} (남는 크레딧 {a.get('balance_after', 0):,})"
    return [["자료", f"동형모의고사 {a.get('total')}문항"],
            ["학교", (a.get("folder") or {}).get("label", "")],
            ["기출", a.get("exams", "") + (f"\n{a['exams_note']}" if a.get("exams_note") else "")],
            ["범위", a.get("scope", "") + (f"\n{a['scope_note']}" if a.get("scope_note") else "")],
            ["유형", _type_line(a.get("types") or []) + ("\n선생님이 고친 값" if a.get("types_edited") else "\n기출 비중대로")],
            ["난이도", a.get("difficulty") or "기출 수준"],
            ["요청", (a.get("request") or "") + ("\n반영되지 않을 수 있어요" if a.get("request") else "")],
            ["알림", "\n".join(a.get("warnings") or [])],
            ["크레딧", credit]]


def ask_of(a: dict) -> str:
    return "크레딧 없이 만들까요?" if a.get("exempt") or not a.get("credits") else f"{a.get('credits', 0):,}크레딧으로 만들까요?"


def note_of(a: dict) -> str:
    return f"{eta(a.get('total') or DEFAULT_COUNT)} 걸려요. 못 만든 문항은 자동으로 환불돼요."


def form_of(a: dict) -> dict | None:
    """확인 카드의 '바꾸기'가 여는 주문서에 쓰는 값."""
    if a.get("_ask"):
        return None
    return {"types": [{k: r[k] for k in ("type_id", "label", "count", "observed", "school_only")} for r in a.get("types") or []],
            "difficulty": a.get("difficulty") or "기출 수준", "levels": list(LEVELS), "rate": 0 if a.get("exempt") else RATE, "balance": a.get("balance", 0),
            "max": MAX_COUNT}


def brief_of(a: dict) -> str:
    if a.get("_ask"):
        return ""
    types = ", ".join(f"{r['label']}[{r['type_id']}] {r['count']}" for r in a["types"])
    return (f"서버가 채운 것: 학교는 {a['folder']['label']}, 기출은 {a['exams']}{'(' + a['exams_note'].splitlines()[0] + ')' if a.get('exams_note') else ''}, "
            f"범위는 {'저장해 둔 범위' if a.get('scope_note') else '말씀하신 범위'}(지문 {a['passage_count']}개), 문항 수는 {a['total']}문항, 유형별 문항 수는 "
            f"{'선생님이 고친 값' if a.get('types_edited') else '기출 비중대로'}, 난이도는 {a['difficulty']}. 답에서는 어느 기출과 어느 범위로 잡았는지를 한 문장으로 말하고, "
            "맞으면 아래 카드의 '만들기'만 누르면 된다고 한다. 카드의 줄과 크레딧을 다시 읊지 않는다. "
            + (f"카드의 '알림' 줄에 적힌 것({' / '.join(a['warnings'])})을 한 문장으로 미리 알린다. " if a.get("warnings") else "")
            + f"유형별 문항 수와 난이도는 카드의 '바꾸기'로 고칠 수 있고 말로 고쳐도 된다. 말로 고치면 types 에 [{{type_id, count}}] 를 바뀐 줄만 넣고 count 는 넣지 않고 다시 부른다(나머지 줄은 이 카드 그대로 남는다). 지금 줄: {types}.")


def credit_card(a: dict) -> dict:
    """크레딧이 모자랄 때: 잔액으로 되는 문항 수를 계산해 고르는 카드를 붙인다. 아무것도 차감하지 않았다."""
    need, bal, total, can = a["needed"], a["balance"], a["total"], int(a["affordable"])
    head = f"선생님, {total}문항에는 {need:,}크레딧이 필요한데 지금 잔액은 {bal:,}크레딧이에요."
    from . import credits

    if credits.enabled():      # 이 앱에서 충전할 수 있다: 누르면 충전 카드가 뜬다(tukddak_credit_shop). 충전한 뒤에는 다시 부탁해야 한다(동형모의고사는 충전 뒤에 이어 띄우지 않는다)
        options = [{"key": "charge", "label": "크레딧 충전하기", "sub": f"충전하신 뒤 {total}문항으로 다시 말씀해 주세요", "prompt": "크레딧 충전해 줘"}]
    else:
        options = [{"key": "later", "label": f"크레딧을 채운 뒤 {total}문항 만들기", "sub": "충전은 PC 의 뚝딱에서 해요. 채우신 뒤 말씀해 주세요",
                    "prompt": f"크레딧을 채운 뒤에 {total}문항으로 다시 부탁할게"}]
    if can >= 1:
        head += f" {can}문항까지는 만들 수 있어요."
        options.insert(0, {"key": "fewer", "label": f"{can}문항으로 줄여 만들기", "sub": f"{can * RATE:,}크레딧 · 기출 비중대로 {can}문항",
                           "prompt": f"{a['folder']['label']} 동형모의고사 {can}문항으로 줄여서 만들어 줘"})
    return {"status": "ok", "short_of_credits": True, "needed": need, "balance": bal, "affordable": can, "ui_summary": "크레딧이 모자라요",
            "message": f"크레딧이 모자라서 확인 카드를 띄우지 않았다. 아무것도 만들지 않았고 차감된 것도 없다. 답에서는 이 문장을 그대로 말한다: \"{head}\" "
                       "그 아래에 고르는 카드가 붙어 있으니 더 설명하지 않는다. 선생님이 줄여 만들기를 고르면 count 에 그 문항 수를 넣어 다시 부른다.",
            "ui_card": {"kind": "choices", "title": "어떻게 할까요?", "options": options}}


# ---------------------------------------------------------------- 접수 (확인 카드의 '만들기'를 누른 뒤에만 불린다)

def task_name(school: str, grade: str) -> str:
    """뚝딱 웹의 작업 이름과 같다(formatMockExamTaskName): '한빛고등학교 2학년 · 동형모의고사'."""
    return f"{school} {grade}학년 · 동형모의고사"


def build_request(a: dict, mock_exam_id: str, passages: list[dict], profile: dict | None) -> tuple[dict, dict]:
    """(생성 서버로 가는 본문, 뚝딱의 작업 기록에 남기는 값). 뚝딱 웹의 requestMockExamGeneration, buildTaskMetadata 와 같은 모양이다."""
    inputs, titles = passage_inputs(passages)
    grade = str(a["folder"]["grade"])
    constraints: dict[str, Any] = {"requested_types": [{"type_id": r["type_id"], "count": int(r["count"])} for r in a["types"] if int(r["count"]) > 0]}
    if LEVELS.get(a.get("difficulty")):
        constraints["difficulty_dist"] = LEVELS[a["difficulty"]]
    body = {"mock_exam_id": mock_exam_id, "extraction_ids": a["extraction_ids"],
            **({"accepted_partial_extraction_ids": a["accepted_partial"]} if a.get("accepted_partial") else {}),
            "passages": inputs, "school_id": a.get("school_id"), "school_grade": grade, "exam_kind": a["exam_kind"], "grade": f"고{grade}",
            "target_count": int(a["total"]), **({"profile_document": profile} if profile else {}),
            **({"instructions": a["request"]} if a.get("request") else {}), "teacher_constraints": constraints}
    school = a["folder"]["school"]
    meta = {**({"schoolId": a["school_id"]} if a.get("school_id") is not None else {"examFolder": f"folder:{school}"}),
            "schoolGrade": grade, "schoolName": school, "examKind": a["exam_kind"], **({"instructions": a["request"]} if a.get("request") else {}),
            "input_passages": [{"passage_id": p["passage_id"], "text": p["text"], "title": t, "source": p["source"],
                                **({"cost_source_type": p["cost_source_type"]} if p.get("cost_source_type") else {})} for p, t in zip(inputs, titles)],
            "dispatch_request": body}
    return body, meta


def _fail(message: str, user: str) -> dict:
    return {"status": "error", "message": message, "user_message": user}


def start(ctx: Ctx, a: dict) -> dict:
    """승인된 계획을 뚝딱에 접수하고, 진행을 지켜보는 작업 카드를 만든다. 순서는 뚝딱 웹과 같다: 차감과 작업 기록 → 생성 서버 → 접수 확정."""
    if a.get("_ask"):
        return credit_card(a)
    total = int(a["total"])
    try:
        passages = [p for p in generation.resolve(a["refs"]) if (p.get("text") or "").strip()]
        if [p["ref"] for p in passages] != a["refs"]:
            return _fail("확인 카드를 띄운 뒤에 뚝딱의 범위가 바뀌었다. 아무것도 만들지 않았고 차감된 것도 없다. 같은 부탁을 다시 받아 새 확인 카드를 띄운다.",
                         "확인 카드를 띄운 뒤에 뚝딱의 지문이 바뀌어서 시작하지 못했어요. 차감된 크레딧은 없어요. 한 번 더 말씀해 주시면 다시 준비할게요.")
        bal = tukddak.balance()
        if a.get("exempt") and not bal["exempt"]:
            return _fail("확인 카드를 띄운 뒤에 크레딧 조건이 바뀌었다(이제 크레딧이 차감된다). 아무것도 만들지 않았고 차감된 것도 없다. 같은 부탁을 다시 받아 새 확인 카드를 띄운다.",
                         "확인 카드를 띄운 뒤에 크레딧 조건이 바뀌어서 시작하지 못했어요. 차감된 크레딧은 없어요. 한 번 더 말씀해 주시면 다시 준비할게요.")
        if not bal["exempt"] and bal["balance"] < a["credits"]:
            return _fail(f"확인 카드를 띄운 뒤에 잔액이 줄어 크레딧이 모자라다(필요 {a['credits']}, 잔액 {bal['balance']}). 아무것도 만들지 않았고 차감된 것도 없다.",
                         f"확인 카드를 띄운 뒤에 잔액이 줄어서 시작하지 못했어요. 필요한 크레딧은 {a['credits']:,}, 지금 잔액은 {bal['balance']:,}이에요. 차감된 크레딧은 없어요.")
        profile = None
        if a.get("profile_id"):      # 선생님이 본 분석과 같은 근거로 만들게, 분석 문서를 통째로 싣는다. 못 읽으면 싣지 않는다(생성 서버가 기출로 다시 만든다)
            try:
                profile = (tukddak.exam_profile(a["profile_id"]) or {}).get("profile")
            except TukddakError:
                profile = None
        mock_exam_id = str(uuid.uuid4())
        body, meta = build_request(a, mock_exam_id, passages, profile)
        name = task_name(a["folder"]["school"], str(a["folder"]["grade"]))
        try:
            try:
                got = tukddak.mock_prepare(mock_exam_id, total, name, meta)
            except TukddakError as e:
                if e.code != "NO_REPLY" and e.status < 500:
                    raise
                got = tukddak.mock_prepare(mock_exam_id, total, name, meta)      # 답을 못 받았다. 같은 회차 번호로 다시 부르면 두 번 차감하지 않고 같은 값을 준다
        except TukddakError as e:
            if e.code == "INSUFFICIENT_CREDITS":
                extra = getattr(e, "extra", {}) or {}
                return _fail(f"크레딧이 모자라 뚝딱이 접수하지 않았다(필요 {extra.get('required')}, 잔액 {extra.get('balance')}). 아무것도 만들지 않았고 차감된 것도 없다.",
                             "크레딧이 모자라서 시작하지 못했어요. 차감된 크레딧은 없어요.")
            if e.code in ("NO_REPLY", "UNREACHABLE") or e.status >= 500:
                return {"status": "uncertain", "message": "뚝딱의 답을 받지 못해 접수됐는지 알 수 없다. 크레딧이 차감됐을 수 있다. 다시 만들기 전에 뚝딱의 진행 중인 작업과 크레딧 내역을 확인해 달라고 한다.",
                        "user_message": "뚝딱의 답을 받지 못해서 접수됐는지 알 수 없어요. 크레딧이 차감됐을 수 있으니, 다시 부탁하시기 전에 뚝딱의 진행 중인 작업과 크레딧 내역을 먼저 확인해 주세요."}
            log.warning("mock exam not prepared: %s", e.code)
            return _fail(f"뚝딱이 동형모의고사를 접수하지 않았다({e.code}). 아무것도 만들지 않았고 차감된 것도 없다. 잠시 뒤에 다시 해 보자고 한다.",
                         "뚝딱이 접수하지 않아서 시작하지 못했어요. 차감된 크레딧은 없어요. 잠시 뒤에 다시 말씀해 주세요.")
        dispatched = False
        try:
            tukddak.mock_dispatch(body, got["task_id"], got["charge_id"])
            dispatched = True
        except TukddakError as e:
            clear = 400 <= e.status < 500 and e.status not in (408, 409, 429)
            if clear:      # 생성 서버가 분명히 받지 않았다. 차감한 크레딧을 모두 돌려받고 닫는다
                log.warning("mock exam rejected by the generation server: %s %s", e.status, (e.detail or "")[:300])
                refunded = True
                try:
                    tukddak.mock_reject(got["task_id"])
                except Exception:  # noqa: BLE001
                    refunded = False
                return _fail(f"뚝딱의 생성 서버가 이 요청을 받지 않았다({e.status}). " + ("차감한 크레딧은 모두 돌려받았다." if refunded else "환불은 확인하지 못했다. 뚝딱의 크레딧 내역을 확인해 달라고 한다."),
                             "뚝딱이 이 요청을 받지 않아서 시작하지 못했어요. " + ("차감된 크레딧은 모두 돌려드렸어요." if refunded else "크레딧이 차감됐을 수 있으니 뚝딱의 크레딧 내역을 확인해 주세요."))
            # 답을 못 받았거나 서버 오류다. 접수됐을 수 있으니 되돌리지 않는다. 지켜보다가 회차 기록이 안 보이면 같은 요청을 다시 보낸다
            log.warning("mock exam dispatch unanswered: %s", e.code)
        except Exception as e:  # noqa: BLE001  (로그인이 풀리는 것까지. 이미 차감했으니 여기서 끝내지 않는다: 지켜볼 작업을 남겨 다시 보내거나 환불하게 한다)
            log.warning("mock exam dispatch failed after the charge: %s", type(e).__name__)
        if dispatched:
            try:
                tukddak.mock_mark_dispatched(got["task_id"])
            except Exception:  # noqa: BLE001  (표시를 못 남겨도 접수는 됐다)
                pass
    except (NotConnected, LoginExpired, TukddakError) as e:
        return {"status": "error", "message": generation.explain(e), "user_message": generation.tell(e)}
    db.ukv_set(WISH_KEY, None)
    t = db.one(
        """insert into tasks (user_id, thread_id, title, kind, input, status, progress, steps) values (:u,:th,:ti,'generation',cast(:i as jsonb),'running',2,cast(:s as jsonb))
           returning id""",
        u=db.uid(), th=ctx.thread_id, ti=a["title"],
        i={"kind": "mock", "job_id": got["task_id"], "mock_exam_id": mock_exam_id, "charge_id": got["charge_id"], "project_id": a["folder"]["project_id"],
           "folder": a["folder"]["label"], "folder_key": a["folder"]["key"], "school": a["folder"]["school"], "total": total, "credits": a["credits"], "unit": "문항",
           "types": [{k: r[k] for k in ("type_id", "label", "count")} for r in a["types"] if r["count"] > 0], "request": a.get("request") or "",
           "dispatched": dispatched, "dispatch_tries": 1, "dispatch_at": time.time(), "started": time.time()},
        s=db.jsonb([{"at": db.now_kst().strftime("%H:%M:%S"), "text": "뚝딱에 맡겼어요"}]))
    return {"status": "ok", "task_id": t["id"], "job_id": got["task_id"], "watch_generation": t["id"],
            "done_text": f"만들기 시작했어요. {eta(total)} 걸려요. 앱을 닫으셔도 계속 만들고, 다 되면 여기에 알려 드릴게요.",
            "message": f"뚝딱에 접수했다. 동형모의고사 {total}문항을 만들기 시작했고 {eta(total)} 걸린다. 앱을 닫아도 계속 만들어지고, 끝나면 결과가 이 대화에 남는다."}


# ---------------------------------------------------------------- 지켜보기 (워크플로가 몇 초마다 부른다)

def _patch(task_id: int, **changes: Any) -> None:
    db.q("update tasks set input = input || cast(:x as jsonb) where id=:i and user_id=:u", x=db.jsonb(changes), i=task_id, u=db.uid())


def _step(task_id: int, row: dict, text: str, progress: int) -> None:
    steps = row["steps"] or []
    if (steps[-1].get("text") if steps else None) == text:
        return
    db.q("update tasks set progress=:p, steps=cast(:s as jsonb), updated_at=now() where id=:i and status in ('queued','running')",
         p=progress, s=db.jsonb((steps + [{"at": db.now_kst().strftime("%H:%M:%S"), "text": text}])[-40:]), i=task_id)


def _redispatch(task_id: int, inp: dict) -> str | None:
    """생성 서버에 회차 기록이 아직 없다. 접수 때 뚝딱에 적어 둔 요청 그대로 한 번 더 보낸다. 분명히 거절하면 'rejected'."""
    bt = tukddak.task(inp["job_id"]) or {}
    body = (bt.get("metadata") or {}).get("dispatch_request")
    _patch(task_id, dispatch_tries=int(inp.get("dispatch_tries") or 1) + 1, dispatch_at=time.time())
    if bt.get("status") != "loading" or not isinstance(body, dict) or (bt.get("metadata") or {}).get("cancelled_at"):
        return None
    try:
        tukddak.mock_dispatch(body, inp["job_id"], inp["charge_id"])
    except TukddakError as e:
        if 400 <= e.status < 500 and e.status not in (408, 409, 429):
            return "rejected"
        return None
    try:
        tukddak.mock_mark_dispatched(inp["job_id"])
    except TukddakError:
        pass
    _patch(task_id, dispatched=True)
    return None


def poll(task_id: int, row: dict) -> dict:
    """생성 서버의 회차 기록을 한 번 읽어 진행 카드를 고친다. 끝났거나 닫아야 하면 {"done": True, "remote": {...}}."""
    inp = row["input"]
    total = int(inp["total"])
    age = time.time() - float(inp.get("started") or time.time())
    m = tukddak.mock_row(inp["mock_exam_id"])
    if inp.get("cancel_requested"):
        return {"done": True, "status": "cancel", "remote": {"mock": m, "why": "cancel"}}
    if m and m.get("status") in ("succeeded", "failed"):
        return {"done": True, "status": m["status"], "remote": {"mock": m}}
    closed = tukddak.mock_task_status(inp["job_id"])
    if closed in ("done", "error"):      # 열려 있는 뚝딱 웹에서 선생님이 그만뒀거나, 뚝딱 웹이 먼저 마무리했다
        return {"done": True, "status": closed, "remote": {"mock": m, "why": "closed"}}
    if not m:
        if age > NO_ROW_GIVE_UP_SEC:
            return {"done": True, "status": "error", "remote": {"mock": None, "why": "undispatched"}}
        tries = int(inp.get("dispatch_tries") or 1)
        if tries <= REDISPATCH_MAX and time.time() - float(inp.get("dispatch_at") or 0) > REDISPATCH_SEC:
            if _redispatch(task_id, inp) == "rejected":
                return {"done": True, "status": "error", "remote": {"mock": None, "why": "rejected"}}
        _step(task_id, row, "뚝딱이 받아서 준비하는 중", 3)
        return {"done": False}
    if age > watch_limit(total):      # 생성 서버가 쓰는 시간을 넘겼다. 그때까지 받은 문항으로 닫는다
        return {"done": True, "status": "stalled", "remote": {"mock": m, "why": "stalled"}}
    got = int(m.get("delivered_count") or 0)
    if got < 1:
        _step(task_id, row, "뚝딱이 받아서 준비하는 중", 3)
    else:
        text = f"{total}문항 중 {got}문항"
        if age > slow_after(total):
            text = f"예상보다 오래 걸리고 있어요. 모자란 문항을 이어서 만드는 중이에요 ({got}/{total})"
        _step(task_id, row, text, max(3, min(97, int(100 * got / max(1, total)))))
    if got != int(inp.get("mirrored") or 0):      # 뚝딱 웹의 작업 목록에도 같은 수가 보이게 한다(뚝딱 웹이 하는 일과 같다)
        try:
            tukddak.mock_task_patch(inp["job_id"], {"completed_count": got})
            _patch(task_id, mirrored=got)
        except TukddakError:
            pass
    return {"done": False}


def request_cancel(task_id: int, row: dict) -> bool:
    """그만하기. 여기서는 표시만 하고, 지켜보던 워크플로가 다음 번에 받은 문항을 문제지로 묶고 나머지를 환불한다."""
    db.q("update tasks set input = input || cast(:x as jsonb), steps = steps || cast(:s as jsonb) where id=:i and user_id=:u and status in ('queued','running')",
         x=db.jsonb({"cancel_requested": True}), s=db.jsonb([{"at": db.now_kst().strftime("%H:%M:%S"), "text": "그만하는 중"}]), i=task_id, u=db.uid())
    return True


# ---------------------------------------------------------------- 끝난 뒤의 뒤처리: 문제지로 묶고 → 실린 문항 수로 환불하고 → 작업을 닫는다

def _assemble(inp: dict, wait_ready: bool) -> dict:
    """문제지로 묶는다. 다른 호출이 묶는 중이거나 잠깐 답하지 않으면 조금 뒤에 다시 한다. 답을 잃었으면 묶여 있는 문제지를 찾아 본다."""
    last: TukddakError | None = None
    for attempt in range(ASSEMBLE_TRIES):
        try:
            return tukddak.mock_assemble(inp["mock_exam_id"], inp["job_id"], inp.get("school"))
        except TukddakError as e:
            last = e
            again = e.code in ("ASSEMBLE_IN_PROGRESS", "NO_REPLY", "UNREACHABLE") or e.status >= 500 or (e.code == "MOCK_NOT_READY" and wait_ready)
            if not again:
                raise
            time.sleep(ASSEMBLE_WAIT_SEC)
    raise last or TukddakError("ASSEMBLE_FAILED", "뚝딱이 문제지를 묶지 못했어요", 502)


def _close(job: str, charge: str, kept: int, made: int | None = None) -> None:
    """실린 문항 수만 남기고 환불한 뒤 작업을 닫는다. 환불이 받아들여진 뒤에만 닫는다(뚝딱 웹과 같은 순서)."""
    if charge:
        tukddak.mock_refund(charge, kept)
    if made:
        tukddak.mock_task_patch(job, {"status": "done", "completed_count": int(made), "completed_at": _now_iso()})
    else:
        tukddak.mock_task_patch(job, {"status": "error", "completed_at": _now_iso()})


def _set_cancelled(job: str, on: bool) -> None:
    """작업 기록에 '선생님이 그만뒀다'는 표시를 넣거나 뺀다. 다른 값(차감 번호, 접수 요청)을 잃지 않게, 지금 값을 읽고 그 표시만 고친다."""
    meta = dict((tukddak.task(job) or {}).get("metadata") or {})
    if on:
        meta["cancelled_at"] = _now_iso()
    else:
        meta.pop("cancelled_at", None)
    tukddak.mock_task_patch(job, {"metadata": meta}, only_uncancelled=on)


def settle(inp: dict, m: dict | None, why: str | None, wait_others: bool = True) -> dict:
    """끝난(또는 그만둔) 회차를 정리한다. {made, project_id, sheet_id, by}. 이미 뚝딱 웹이 닫았으면 다시 하지 않고 그 결과를 읽는다.
    wait_others: 처음 할 때만 켠다. 우리가 묶다가 멈춘 뒤에 다시 할 때는, 묶는 중이라는 표시가 우리 것이므로 기다리지 않는다."""
    job, charge, total = inp["job_id"], inp.get("charge_id") or "", int(inp["total"])
    bt = tukddak.task(job) or {}
    end = time.time() + (FINALIZING_WAIT_SEC if wait_others else 0)
    while bt.get("status") == "finalizing" and time.time() < end:      # 누군가(열려 있는 뚝딱 웹) 지금 묶고 있다. 겹쳐 묶지 않게 기다린다
        time.sleep(3)
        bt = tukddak.task(job) or {}
    if bt.get("status") == "done":      # 뚝딱 웹이 먼저 마무리했다. 환불도 그쪽이 했다. 문제지만 찾는다
        try:
            asm = tukddak.mock_assemble(inp["mock_exam_id"], job, inp.get("school"))
        except TukddakError:
            asm = tukddak.mock_material(inp["mock_exam_id"]) or {}
        return {"made": int(asm.get("item_count") or bt.get("completed_count") or 0), "project_id": asm.get("project_id"), "sheet_id": asm.get("sheet_id"), "by": "web"}
    if bt.get("status") == "error":
        return {"made": 0, "by": "web"}
    running = not m or m.get("status") not in ("succeeded", "failed")
    if why in ("undispatched", "rejected") or not m:      # 생성 서버가 받지 않았다. 전액 환불하고 닫는다
        res = tukddak.mock_cancel_empty(job)
        if res.get("cancelled") is False and res.get("status") not in ("error", "done"):
            _close(job, charge, 0)
        return {"made": 0, "by": "agent"}
    stopping = running and why in ("cancel", "stalled")
    if stopping:
        m = tukddak.mock_row(inp["mock_exam_id"]) or m      # 그사이 더 받았을 수 있다
        _set_cancelled(job, True)
    try:
        got = int(m.get("delivered_count") or 0)
        if got < 1:
            if stopping:
                res = tukddak.mock_cancel_empty(job)
                if res.get("cancelled") is False and res.get("status") not in ("error", "done"):
                    _close(job, charge, 0)
            else:
                _close(job, charge, 0)
            return {"made": 0, "by": "agent"}
        try:
            asm = _assemble(inp, wait_ready=not stopping)
        except TukddakError as e:
            if e.code in ("NO_RENDERABLE_QUESTIONS", "MOCK_NOT_READY"):      # 실을 문항이 없다. 다시 해도 같다. 전액 환불하고 닫는다
                _close(job, charge, 0)
                return {"made": 0, "by": "agent"}
            if e.code == "TASK_NOT_ACTIVE":      # 그사이 다른 곳에서 닫았다
                return {"made": 0, "by": "web"}
            raise
        made = int(asm["item_count"])
        _close(job, charge, min(made, total), made)
        return {"made": made, "project_id": asm.get("project_id"), "sheet_id": asm.get("sheet_id"), "by": "agent"}
    except Exception:
        if stopping:      # 끝까지 못 했다. 그만뒀다는 표시를 지워 다시 할 수 있게 한다
            try:
                _set_cancelled(job, False)
            except Exception:  # noqa: BLE001
                pass
        raise


def reasons_of(result: dict, labels: dict[str, str], short: int | None = None) -> list[str]:
    """못 만든 문항을 유형별로 읽는다. 생성 서버가 남긴 기록이 있을 때만 말한다(없으면 빈 목록: 숫자만 말한다).
    short: 실제로 모자란 문항 수. 유형별로 덜 나온 수의 합이 이보다 크면, 생성 서버가 다른 유형으로 채운 것이라 그렇게 말한다."""
    missing: dict[str, int] = {}
    why: dict[str, str] = {}
    rt = result.get("requested_types") if isinstance(result.get("requested_types"), dict) else {}
    raw = rt.get("missing")
    pairs = raw.items() if isinstance(raw, dict) else [(x.get("type_id"), x.get("count") or x.get("missing")) for x in raw or [] if isinstance(x, dict)]
    for tid, n in pairs:
        try:
            if tid and int(n or 0) > 0:
                missing[str(tid)] = int(n)
        except (TypeError, ValueError):
            continue
    for u in rt.get("unresolved") or []:
        if isinstance(u, dict) and u.get("type_id"):
            why[str(u["type_id"])] = str(u.get("reason") or "")
    names = dict(labels)
    if not missing:      # 주문서의 기록이 없으면, 자리마다 남긴 실패 기록을 유형으로 묶는다
        for f in ((result.get("shortfall") or {}).get("failures") or []) if isinstance(result.get("shortfall"), dict) else []:
            if isinstance(f, dict) and f.get("type_id"):
                missing[str(f["type_id"])] = missing.get(str(f["type_id"]), 0) + 1
                if f.get("display_name"):
                    names.setdefault(str(f["type_id"]), str(f["display_name"]))
    if not missing:
        return []
    # 이름과 까닭은 생성 서버가 자리마다 남긴 기록에도 있다(stage 의 실패한 회차에서 본 모양). 주문서에 없는 유형의 이름과, 그 유형이 가장 자주 막힌 까닭을 거기서 읽는다
    seen: dict[str, dict[str, int]] = {}
    logs = [f for k in ("generation_diagnostics", "imitation_lane") for f in ((result.get(k) or {}).get("failures") or []) if isinstance(result.get(k), dict) and isinstance(f, dict)]
    for f in logs:
        tid = str(f.get("type_id") or "")
        if tid not in missing:
            continue
        if f.get("display_name"):
            names.setdefault(tid, str(f["display_name"]).split(" / ")[0].strip())
        code = str(f.get("status") or (f.get("messages") or [""])[0] or "")
        seen.setdefault(tid, {})[code] = seen.setdefault(tid, {}).get(code, 0) + 1
    for tid, codes in seen.items():
        why.setdefault(tid, max(codes, key=codes.get))
    said = {"no_feasible_passage": "이 범위의 지문으로는 낼 수 없었어요", "type_not_observed": "기출에서 찾지 못한 유형이에요",
            "source_bundle_planning_failed": "이 범위의 지문으로는 낼 수 없었어요", "passage_exposure_conflict": "다른 문항과 지문이 겹쳐 뺐어요",
            "slot_deadline": "시간 안에 만들지 못했어요", "attempts_exhausted": "검수를 통과하지 못했어요", "repeated_rejection": "검수를 통과하지 못했어요"}
    ranked = sorted(missing.items(), key=lambda kv: -kv[1])
    parts = [f"{names[t]} {n}문항" + (f"({said[why[t]]})" if why.get(t) in said else "") for t, n in ranked if t in names][:5]
    rest = sum(n for t, n in ranked if t not in names) + sum(n for t, n in [x for x in ranked if x[0] in names][5:])
    if not parts:      # 이름을 아는 유형이 하나도 없다. 숫자만 말한다
        return []
    head = "주문보다 덜 나온 유형(일부는 다른 유형으로 채웠어요): " if short is not None and sum(missing.values()) > short else "못 만든 유형: "
    return [head + ", ".join(parts) + (f", 그 밖에 {rest}문항" if rest else "")]


def finish(task_id: int, row: dict, remote: dict | None) -> dict:
    """뒤처리를 하고, 결과를 숫자로 정리해 작업 카드에 적고, 대화에 결과 카드를 남긴다."""
    from . import workflows

    inp, thread = row["input"], row["thread_id"]
    total, info = int(inp["total"]), remote or {}
    m, why = info.get("mock"), info.get("why")
    done, err = None, None
    for attempt in range(SETTLE_TRIES):
        try:
            done = settle(inp, m, why, wait_others=attempt == 0)
            break
        except (LoginExpired, NotConnected) as e:
            err = e
            break
        except Exception as e:  # noqa: BLE001  (뚝딱이 잠깐 답하지 않았을 수 있다. 조금 뒤에 다시 한다. 묶기와 환불은 다시 해도 한 번만 된다)
            err = e
            log.warning("mock exam settle failed (try %s): %s %s", attempt + 1, type(e).__name__, getattr(e, "code", ""))
            time.sleep(SETTLE_WAIT_SEC)
    if done is None:
        text = ("만들기는 끝났는데 문제지로 묶고 크레딧을 정산하는 일을 끝내지 못했어요. PC 에서 뚝딱을 열면 뚝딱이 이어서 마무리해요. "
                "문제지와 크레딧 내역은 뚝딱에서 확인해 주세요.")
        db.q("""update tasks set status='failed', progress=100, result=:r, steps = steps || cast(:st as jsonb), updated_at=now() where id=:i and user_id=:u""",
             r=text, st=db.jsonb([{"at": db.now_kst().strftime("%H:%M:%S"), "text": "마무리하지 못했어요"}]), i=task_id, u=db.uid())
        workflows.add_event_message(thread, text + f" (작업 #{task_id}, 까닭: {type(err).__name__})", {"kind": "generation_lost", "task_id": task_id})
        db.notify("task_done", "마무리하지 못했어요", text, {"task_id": task_id, "thread_id": thread})
        return {}
    made, sheet_id, project_id = int(done.get("made") or 0), done.get("sheet_id"), done.get("project_id")
    if project_id:      # 문제지는 회차마다 새 자료에 담긴다. 파일 받기가 그 자료를 열 수 있게 적어 둔다
        _patch(task_id, project_id=project_id, folder_project_id=inp.get("project_id"))
    items: list[dict] = []
    if made and sheet_id:
        try:
            items = tukddak.sheet_items(sheet_id, "variant")
            made = len(items) or made
        except Exception:  # noqa: BLE001
            items = []
    stopped = why in ("cancel", "stalled", "closed") and made < total
    cancelled, stalled = stopped and why != "stalled", why == "stalled" and made < total
    try:
        led = tukddak.mock_ledger(inp["charge_id"]) if inp.get("charge_id") else []
        charged = int(round(-sum(float(r["amount"]) for r in led if r["type"] == "use")))
        refunded = int(round(sum(float(r["amount"]) for r in led if r["type"] == "refund")))
        seen = True
    except Exception:  # noqa: BLE001  (원장을 못 읽어도 결과는 알린다)
        charged, refunded, seen = int(inp.get("credits") or 0), 0, made >= total
    try:
        balance = tukddak.balance()["balance"]
    except Exception:  # noqa: BLE001
        balance = None
    reasons: list[str] = []
    note = ""
    if m and (made < total and not stopped or inp.get("request")):
        try:
            result = (tukddak.mock_row(inp["mock_exam_id"], with_result=True) or {}).get("result") or {}
            if made < total and not stopped:
                reasons = reasons_of(result, {t["type_id"]: t["label"] for t in inp.get("types") or []}, total - made)
            res = result.get("teacher_instruction_resolution") if isinstance(result.get("teacher_instruction_resolution"), dict) else {}
            if inp.get("request") and res.get("unresolved"):
                note = "말씀하신 요청 가운데 반영하지 못한 것이 있어요."
        except Exception:  # noqa: BLE001  (까닭을 못 읽으면 숫자만 말한다)
            reasons = []
    refund = f"{refunded:,}크레딧은 돌려드렸어요." if refunded else ""
    # 돌려받아야 하는데 환불이 기록에 보이지 않는다(원장을 못 읽었거나 환불이 받아들여지지 않았다). 차감이 없었다고도, 돌려드렸다고도 말하지 않는다
    owed = charged > 0 and made < total and refunded <= 0
    unsure = " 환불은 아직 확인하지 못했어요. 뚝딱의 크레딧 내역을 확인해 주세요." if owed else ""
    if made == 0:
        status = "cancelled" if cancelled else "failed"
        money = (f"쓴 {charged:,}크레딧은 모두 돌려드렸어요." if charged and refunded >= charged else refund or
                 (f"쓴 {charged:,}크레딧의 환불은 아직 확인하지 못했어요. 뚝딱의 크레딧 내역을 확인해 주세요." if owed else "차감된 크레딧은 없어요."))
        if cancelled:
            headline = "그만뒀어요. 만들어진 문항은 없고, " + money
        elif why in ("undispatched", "rejected"):
            headline = "뚝딱이 이 요청을 받지 않아서 만들지 못했어요. " + money
        else:
            headline = ("이번에는 만들지 못했어요. " + money
                        + " 뚝딱이 이 범위의 지문으로 문항을 내지 못했어요. 범위를 넓히거나 잠시 뒤에 다시 말씀해 주시면 다시 해 볼게요.")
    elif stopped:
        status = "cancelled"
        head = "오래 걸려서 여기서 닫았어요. " if stalled else "그만뒀어요. "
        headline = f"{head}그때까지 만든 {made}문항은 뚝딱에 남아 있" + (f"고, {refund}" if refund else "어요.") + unsure
    elif made < total:
        status = "done"
        headline = f"동형모의고사 {made}문항 완성했어요. {total - made}문항은 만들지 못했" + (f"고, {refund}" if refund else "어요.") + unsure
    else:
        status = "done"
        headline = f"동형모의고사 {made}문항 다 만들었어요."
    if note:
        headline += " " + note
    outcome = {"kind": "mock", "unit": "문항", "title": row["title"], "sheet_name": None, "folder": inp.get("folder"), "total": total, "made": made,
               "missing": max(0, total - made), "reasons": reasons, "cancelled": cancelled, "stalled": stalled, "charged": charged, "refunded": refunded,
               "refund_seen": seen, "net": charged - refunded, "balance": balance, "sheet_id": sheet_id if made else None,
               "url": f"{settings.tukddak_web_url}/worksheet?project={project_id}&sheet={sheet_id}" if made and sheet_id and project_id else None,
               "first": generation.view_items(items[:1], "variant")[0] if items else None, "headline": headline, "school_paper": bool(made) and not stopped,
               "closed_by": done.get("by")}
    step = {"done": "다 만들었어요", "cancelled": "그만뒀어요", "failed": "만들지 못했어요"}[status]
    db.q("""update tasks set status=:s, progress=100, outcome=cast(:o as jsonb), result=:r, steps = steps || cast(:st as jsonb), updated_at=now()
            where id=:i and user_id=:u""", s=status, o=db.jsonb(outcome), r=headline, st=db.jsonb([{"at": db.now_kst().strftime("%H:%M:%S"), "text": step}]),
         i=task_id, u=db.uid())
    facts = (f"{headline}\n(자료: {row['title']}. 요청 {total}문항, 완성 {made}문항, 차감 {charged}크레딧, 환불 {refunded}크레딧"
             + (f", 남은 잔액 {balance}크레딧" if balance is not None else "") + ")" + ("\n" + " ".join(reasons) if reasons else "")
             + ("\n빠진 문항을 더 만들지는 묻지 않는다. 선생님이 먼저 말하면 새로 부탁받는다." if 0 < made < total and not stopped else ""))
    workflows.add_event_message(thread, facts, {**outcome, "kind": "generation_done", "material": "mock", "task_id": task_id, "status": status})
    db.notify("task_done", step, headline, {"task_id": task_id, "thread_id": thread})
    return outcome


def school_paper(task_id: int) -> dict:
    """결과 카드의 '학교 시험지 양식 PDF 받기'가 쓸 값. 그 PDF 가 만들어져 있을 때만 주소를 준다. {status: none|waiting|ready, url?, pages?}.
    그만둔 회차에는 주지 않는다. 그만해도 생성 서버는 끝까지 만들고 그 PDF 에는 뒤늦게 만든 문항까지 실려서, 값을 치른 문제지와 달라진다(stage 에서 6문항 중 2문항에서 그만뒀는데 PDF 에는 6문항이 실렸다)."""
    row = db.one("select input, outcome from tasks where id=:i and user_id=:u and kind='generation'", i=task_id, u=db.uid())
    inp = (row or {}).get("input") or {}
    o = (row or {}).get("outcome") or {}
    if not row or inp.get("kind") != "mock" or not o.get("made") or o.get("cancelled") or o.get("stalled"):
        return {"status": "none"}
    paper = tukddak.mock_school_paper(inp["mock_exam_id"])
    if not paper or paper.get("status") == "failed":
        return {"status": "none"}
    if paper.get("status") == "succeeded" and paper.get("pdf_url"):
        return {"status": "ready", "url": paper["pdf_url"], "pages": paper.get("page_count")}
    return {"status": "waiting"}


# ---------------------------------------------------------------- 확인 카드를 코드가 띄우는 자리: 주문서 고치기, 분석 뒤 잇기, 제안 카드

def _card(ctx: Ctx, asked: dict, detail: dict | None = None) -> dict:
    """계획을 세워 확인 카드를 만든다(실행하지 않는다). Refused 는 부른 쪽이 다룬다. 크레딧이 모자라면 {"_ask": ...} 를 그대로 돌려준다."""
    spec = gateway.REGISTRY[TOOL]
    planned = prepare(ctx, asked)
    if planned.get("_ask"):
        return {"short": planned}
    appr = gateway.create_approval(ctx, spec, planned, "T3")
    gateway.audit(spec.name, spec.version, "T3", planned, "approval_required", ctx, approval_id=appr["id"], detail=detail)
    return {"approval": appr, "planned": planned}


def refit(approval: dict, types: list[dict] | None, difficulty: str | None) -> dict:
    """주문서에서 고친 값으로 확인 카드를 다시 준비한다. 앞의 카드는 부른 쪽이 닫는다. 크레딧이 모자라면 ValueError(선생님께 보일 말)."""
    old = approval["args"]
    asked = {**(old.get("_asked") or {}), "types": types if types is not None else [{"type_id": r["type_id"], "count": r["count"]} for r in old["types"]],
             "difficulty": difficulty or old.get("difficulty")}
    asked.pop("count", None)      # 합계는 고친 줄들의 합이다
    asked["_refit"] = True
    ctx = Ctx(thread_id=approval["thread_id"], tainted=approval["tainted"])
    planned = prepare(ctx, asked)
    if planned.get("_ask"):
        raise ValueError(f"크레딧이 모자라요. {planned['total']}문항에는 {planned['needed']:,}크레딧이 필요한데 지금 잔액은 {planned['balance']:,}크레딧이에요.")
    return planned


def after_setup(thread_id: int | None, setup: dict) -> bool:
    """기출 분석이 끝나 기억했다. 그 전에 동형모의고사를 부탁받았으면 확인 카드를 바로 이어 띄운다. 띄웠거나 범위를 여쭸으면 True."""
    from . import workflows

    web = _web(setup["folder_key"])
    if web.get("shown"):      # 고르는 카드에 답하지 않고 새 기출을 보냈다. 보여 드린 기출은 쓰지 않기로 한 것으로 본다(다시 끌어오지 않는다)
        _web_set(setup["folder_key"], no=[*(web.get("no") or []), *web["shown"]], shown=[])
    wish = wish_for(setup["folder_key"])
    if not wish:
        return False
    thread = wish.get("thread_id") or thread_id
    db.ukv_set(WISH_KEY, None)
    ctx = Ctx(thread_id=thread, call_id=f"mock-after-setup-{setup['id']}")
    try:
        got = _card(ctx, {**(wish.get("asked") or {}), "folder": setup["folder_key"]}, {"after_setup": setup["id"]})
    except Refused as e:
        if e.extra.get("need") == "scope":
            text = "부탁하신 동형모의고사를 이어서 준비할게요. 기출은 준비됐으니 이번 시험 범위만 알려 주세요. 예: “9월 모의고사 18~40번”, 부교재 이름과 단원."
            workflows.add_event_message(thread, "분석이 끝나 동형모의고사를 이어서 준비하려 했는데 시험 범위가 저장돼 있지 않다. 선생님께 범위를 여쭸다. "
                                        "범위를 들으면 tukddak_find_material 로 찾아 tukddak_mock_exam 을 부른다.", {"kind": "mock_note", "headline": text})
            return True
        log.info("mock exam not continued after setup: %s", str(e)[:120])
        return False
    except Exception:  # noqa: BLE001  (잇지 못해도 분석 결과는 이미 기억했다)
        traceback.print_exc()
        return False
    if got.get("short"):
        card = credit_card(got["short"])
        head = card["message"].split('"')[1] if '"' in card["message"] else "크레딧이 모자라요."
        workflows.add_event_message(thread, "분석이 끝나 동형모의고사를 이어서 준비했는데 크레딧이 모자라다. 고르는 카드를 붙였다.",
                                    {"kind": "mock_note", "headline": head, "card": card["ui_card"]})
        return True
    a = got["planned"]
    head = f"부탁하신 동형모의고사는 {'저장해 두신 범위' if a.get('scope_note') else '말씀하신 범위'}와 이 기출의 비중대로 잡았어요. 맞으면 ‘만들기’만 눌러 주세요."
    workflows.add_event_message(thread, "분석이 끝나서, 그 전에 부탁받은 동형모의고사의 확인 카드를 이어서 띄웠다(아직 만들지 않았다. 선생님이 '만들기'를 눌러야 시작된다): "
                                + " · ".join(f"{k} {v}" for k, v in rows_of(a) if v and k in ("자료", "기출", "범위", "크레딧")).replace("\n", " "),
                                {"kind": "approval_next", "approval_id": got["approval"]["id"], "approval": got["approval"], "headline": head})
    return True


def next_option(setup: dict) -> dict | None:
    """기출 분석이 끝난 뒤의 '이어서 할 일'에 넣는 동형모의고사 줄."""
    try:
        saved = _saved_range(setup["folder_key"])
    except Exception:  # noqa: BLE001
        saved = None
    sub = (f"저장해 두신 {saved['season'].split('년 ', 1)[-1]} 범위로 {DEFAULT_COUNT}문항 · {DEFAULT_COUNT * RATE:,}크레딧" if saved
           else f"시험 범위만 알려 주시면 돼요 · {DEFAULT_COUNT}문항에 {DEFAULT_COUNT * RATE:,}크레딧")
    return {"key": "mock", "label": "이 기출로 동형모의고사 만들기", "sub": sub, "prompt": f"{setup['school']} {setup['grade']}학년 동형모의고사 만들어 줘"}


def suggestions() -> list[dict]:
    """먼저 권하는 제안 카드. 기출이 준비된 학교(비서가 분석을 기억해 뒀거나, 선생님이 뚝딱에 올려 둔 기출이 있다)의 시험이 NEAR_DAYS 안으로 다가왔고,
    이번 시험에 아직 만들지 않았을 때 한 번 권한다.
    권하기만 한다: 카드를 누르면 대화에 확인 카드가 뜨고, 크레딧은 그 카드의 '만들기'로만 나간다.
    시험 범위가 뚝딱에 저장돼 있지 않아도 권한다(범위는 뚝딱 웹의 홈에서만 저장되므로, 비서만 쓰는 선생님에게는 없다). 그때는 누르면 대화에서 범위부터 여쭌다."""
    from . import examsetup

    try:
        if not tukddak.vault.connected():
            return []
        setups = {r["folder_key"]: r for r in examsetup.all_setups()}
        dates = [d for d in generation.exam_dates() if 0 <= d["days_left"] <= NEAR_DAYS]
        if not dates:
            return []
        folders = {f["key"]: f for f in generation.folders()}
        ranges = {r["key"]: r for r in generation.saved_ranges()}
        bal = tukddak.balance()
    except Exception:  # noqa: BLE001  (뚝딱을 못 읽으면 권하지 않는다)
        return []
    out = []
    for d in sorted(dates, key=lambda d: d["days_left"]):
        folder_key, _, season = d["key"].partition("|")
        setup, rng = setups.get(folder_key), ranges.get(d["key"])
        basis = examsetup.basis(setup) if setup else None
        if not setup:      # 비서로 기출을 등록한 적은 없어도, 뚝딱에 올려 둔 기출이 있으면 권한다(누르면 그 기출을 쓰고, 분석이 아직이면 분석부터 한다)
            try:
                ex = exams_for(folders[folder_key]) if folder_key in folders else None
            except Exception:  # noqa: BLE001  (이 학교의 기출을 못 읽었다. 이번에는 권하지 않는다)
                ex = None
            if not ex or not ex["ids"]:
                continue
            basis = f"뚝딱에 올려 두신 {ex['label']}"
        if db.one("""select 1 as x from tasks where user_id=:u and kind='generation' and input->>'kind'='mock' and input->>'folder_key'=:k
                     and created_at > now() - interval '45 days' limit 1""", u=db.uid(), k=folder_key):
            continue      # 이번 시험에 이미 만들었다
        can = MAX_COUNT if bal["exempt"] else bal["balance"] // RATE
        if can < 1:
            continue
        n = min(DEFAULT_COUNT, can)
        exam = d["season"].split("년 ", 1)[-1]
        when = "오늘이에요" if d["days_left"] == 0 else f"{d['days_left']}일 남았어요"
        have = "분석해 둔" if setup else "올려 두신"
        out.append({"category": "material", "emoji": "📝", "score": 0.9, "search_query": None,      # 시험이 코앞인 일이라 하루 상한 안에서 먼저 실리게 한다
                    "title": f"{exam} 대비 동형모의고사를 만들어 둘 수 있어요.",
                    "body": f"{d['folder']} {exam}가 {when}. " + (f"{have} 기출과 저장해 두신 범위로 동형모의고사 {n}문항을 만들어 둘까요?" if rng else
                                                                 f"{have} 기출로 동형모의고사 {n}문항을 만들어 둘까요? 누르면 시험 범위부터 여쭤볼게요."),
                    "suggested_prompt": f"{d['folder']} 동형모의고사 {n}문항 만들어 줘", "dedupe_key": f"mock:{folder_key}:{season}",
                    "action": {"tool": TOOL, "confirm": True, "args": {"folder": folder_key, "count": n, **({"refs": rng["refs"]} if rng else {})},
                               "ask": f"동형모의고사 {n}문항을 준비할까요?",
                               "rows": [["학교", d["folder"]], ["시험", f"{exam} · {d['exam_date']}"], ["기출", basis],
                                        ["범위", "저장해 두신 범위" if rng else "누르면 여쭤볼게요"], ["크레딧", "차감되지 않는 계정이에요" if bal["exempt"] else f"{n * RATE:,} (확인 카드에서 한 번 더 보여 드려요)"]],
                               "note": "누르면 대화에 확인 카드가 떠요. 크레딧은 그 카드의 ‘만들기’를 눌러야 나가요." if rng else
                                       "누르면 대화에서 시험 범위를 여쭤보고 확인 카드를 띄워요. 크레딧은 그 카드의 ‘만들기’를 눌러야 나가요.",
                               "button": "확인 카드 보기" if rng else "범위 알려 주기"}})
    return out[:2]


def accept_card(card: dict) -> dict:
    """제안 카드를 눌렀다. 대화 하나를 열어 확인 카드를 띄운다. 만들기는 시작하지 않는다(확인 카드의 '만들기'를 눌러야 시작된다)."""
    th = db.one("insert into threads (user_id, title, created_at, updated_at) values (:u,:t,:n,:n) returning id",
                u=db.uid(), t="동형모의고사", n=db.now())["id"]
    ctx = Ctx(thread_id=th, call_id=f"card-{card['id']}")

    def say(text: str, tools: list | None = None) -> None:
        db.q("insert into messages (thread_id, role, content, meta, created_at) values (:t,'assistant',:c,cast(:m as jsonb),:n)", t=th, c=text,
             m=db.jsonb({"tools": tools or [], "parts": [{"text": text}] + [{"tool": i} for i in range(len(tools or []))], "from_card": card["id"]}), n=db.now())

    try:
        got = _card(ctx, dict(card["action"]["args"]), {"card_id": card["id"]})
    except Refused as e:
        if e.extra.get("need") == "pick":      # 비서가 받은 적 없는 기출이다. 분석하지 않고, 어느 기출인지 보여 드리며 여쭌다
            pick = e.extra["ui_card"]
            say(pick_head(card["action"]["rows"][0][1], len(pick["items"])),
                [{"type": "tool", "name": TOOL, "status": "asked", "summary": e.extra["ui_summary"], "card": pick}])
            return {"thread_id": th, "started": False}
        if e.extra.get("need") == "scope":      # 저장해 둔 범위가 없다. 말로 받는다. 답을 들으면 모델이 범위를 찾아 확인 카드를 띄운다
            asked = card["action"]["args"]
            say(f"{card['action']['rows'][0][1]} 동형모의고사 {asked.get('count') or DEFAULT_COUNT}문항을 준비할게요. 기출은 준비돼 있으니 이번 시험 범위만 알려 주세요. "
                "예: “9월 모의고사 18~40번”, 부교재 이름과 단원. 범위를 알려 주시면 확인 카드를 보여 드릴게요. 아직 만든 것도 차감된 것도 없어요.")
            return {"thread_id": th, "started": False}
        say("제안을 준비한 뒤로 뚝딱의 기출이나 범위가 바뀌어서 지금은 확인 카드를 띄우지 못했어요. 동형모의고사가 필요하시면 다시 말씀해 주세요."
            if not e.extra.get("ui_summary") else f"{e.extra['ui_summary']}. 동형모의고사가 필요하시면 다시 말씀해 주세요.")
        return {"thread_id": th, "started": False}
    if got.get("short"):
        c = credit_card(got["short"])
        say(c["message"].split('"')[1], [{"type": "tool", "name": TOOL, "status": "ok", "summary": c["ui_summary"], "card": c["ui_card"]}])
        return {"thread_id": th, "started": False}
    say(f"{card['body'].rsplit('.', 1)[0].rsplit('. ', 1)[0]}. 아래처럼 잡아 봤어요. 맞으면 ‘만들기’만 눌러 주세요.",
        [{"type": "approval", "name": TOOL, "approval": got["approval"]}])
    return {"thread_id": th, "approval_id": got["approval"]["id"], "started": False}
