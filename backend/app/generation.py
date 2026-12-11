"""채팅에서 뚝딱 자료(변형문제, 워크북) 만들기.

흐름: 재료 찾기(읽기) → 계획 세우기(서버가 범위·유형·문항 나누기·크레딧·잔액을 계산) → 확인 카드 → 버튼을 누르면 뚝딱에 접수
      → 뚝딱의 작업 기록을 지켜보며 진행 카드 갱신 → 끝나면 결과 카드.

- 재료는 뚝딱에 이미 있는 것만 쓴다: 모의고사 문항, 부교재 지문, 선생님이 등록한 외부 지문, 저장해 둔 시험 범위.
  재료는 뚝딱 웹이 쓰는 것과 같은 꼬리표(ref)로 가리킨다: q:학년-연도-월-번호 / sup:<부교재 지문 id> / ext:<묶음 id>:<순번>.
- 크레딧과 잔액은 모델이 정하지 않는다. plan() 이 뚝딱에서 읽어 계산하고, 확인 카드는 그 값만 보여 준다.
- 문항 나누기는 뚝딱 웹과 같은 규칙이다(유형별 개수를 고르게 나누고, 유형을 번갈아 늘어놓아 지문에 차례로 배정).
- 접수는 승인 워크플로 안에서 한 번만 일어난다(부작용 원장). 결과를 모르면 다시 접수하지 않는다(크레딧이 두 번 나가지 않게).
"""

from __future__ import annotations

import json
import os
import random
import re
import threading
import time
from pathlib import Path
from typing import Any

from . import db, gateway, itemcheck, tukddak
from .config import settings
from .gateway import Refused
from .tukddak import LoginExpired, NotConnected, TukddakError

CATALOG = json.loads((Path(__file__).parent / "tukddak_catalog.json").read_text())
TYPES: dict[int, dict] = {t["type_id"]: t for t in CATALOG["types"]}
# 워크북 유형: (section_type, variant_id, 이름). 웹툰은 그림이 비공개 저장소에 있어 이 앱에서 보여 줄 수 없으므로 뺐다(뚝딱 웹에서 만든다).
WORKBOOK_TYPES: list[tuple[str, str, str]] = [
    ("vocab_test", "vocabulary_list", "단어장"), ("line_translation", "line_translation", "한줄해석"),
    ("passage_analysis", "analysis_sheet", "본문 분석"), ("grammar_select", "grammar_select_inline_choice", "어법 선택"),
    ("vocab_select", "vocab_select_inline_choice", "어휘 선택"), ("grammar_correct", "grammar_correct_subjective", "어법 수정"),
    ("vocab_correct", "vocab_correct_subjective", "어휘 수정"), ("fill_blank", "blank_fill_korean_hint", "빈칸 채우기"),
    ("true_false", "tf_passage_consistency", "T/F 문제"), ("sentence_order", "paragraph_ordering", "문장 순서 배열"),
    ("word_order", "word_arrangement_writing", "어순배열 영작"),
]
WORKBOOK: dict[str, tuple[str, str]] = {s: (v, label) for s, v, label in WORKBOOK_TYPES}
RATE = {"mock": 5, "supplementary": 15, "external": 15, "workbook": 10}   # 뚝딱의 generation_credit_rate 와 같은 값
MAX_ITEMS = 250
MIN_PASSAGE, MAX_PASSAGE, MAX_WORKBOOK_PASSAGE = 200, 6000, 20000
QUESTION_GROUPS = ([41, 42], [43, 44, 45])        # 모의고사의 세트 문항: 한 지문을 함께 쓴다
DEFAULT_TYPE_IDS = [12, 10, 15, 16, 11, 6]        # 유형을 말하지 않았고 지난 조합도 없을 때: 빈칸, 어법, 순서, 삽입, 어휘, 주제
KIND_LABEL = {"variant": "변형문제", "workbook": "워크북"}
UNIT = {"variant": "문항", "workbook": "개"}
POLL_SEC = float(os.getenv("GENERATION_POLL_SEC", "5"))
STALL_SEC = float(os.getenv("GENERATION_STALL_SEC", "1500"))     # 이만큼 진행이 없으면 닫고 남은 몫을 환불받는다(뚝딱의 정리는 24시간 뒤에야 돈다)
REFUND_WAIT_SEC = float(os.getenv("GENERATION_REFUND_WAIT_SEC", "20"))
MAX_WATCH_SEC = float(os.getenv("GENERATION_MAX_WATCH_SEC", "10800"))   # 지켜보기의 끝(3시간). 이 뒤에는 뚝딱에서 확인하도록 알리고 놓는다
MISSING_READS = 6                                                        # 작업 기록이 이만큼 연달아 안 보이면 없는 것으로 본다
REF_RE = re.compile(r"^(q:[1-3]-\d{4}-\d{1,2}-\d{1,2}|sup:[0-9a-f-]{36}|ext:[0-9a-f-]{36}:\d+)$")


def explain(e: Exception) -> str:
    """뚝딱 쪽에서 생긴 문제를 원인과 다음에 할 일로 말한다(모델이 이 문장을 사용자에게 전한다)."""
    if isinstance(e, NotConnected):
        return ("뚝딱에 이어져 있지 않아서 뚝딱의 자료를 볼 수 없다. 사용자에게 '나' 화면에서 로그아웃한 뒤 뚝딱 계정으로 다시 로그인해 달라고 한다."
                if tukddak.auth.cfg.required else "이 서버는 뚝딱에 이어져 있지 않다(로그인을 끈 개발 서버). 뚝딱 자료는 만들 수 없다고 말한다.")
    if isinstance(e, LoginExpired):
        return "뚝딱 로그인이 만료됐다. 사용자에게 '나' 화면에서 로그아웃한 뒤 다시 로그인해 달라고 한다. 그 뒤에 같은 부탁을 다시 하면 된다."
    if isinstance(e, TukddakError):
        if e.code == "INSUFFICIENT_CREDITS":
            return "크레딧이 모자라서 뚝딱이 받아 주지 않았다. 차감된 크레딧은 없다. 문항 수를 줄이거나 뚝딱 웹에서 크레딧을 채운 뒤 다시 부탁하면 된다."
        if e.code == "UNREACHABLE" or e.status >= 500:
            return "뚝딱 서버가 지금 답하지 않는다. 차감된 크레딧은 없다. 잠시 뒤에 다시 부탁해 달라고 한다."
        return f"뚝딱이 요청을 받아 주지 않았다({e}). 차감된 크레딧은 없다. 잠시 뒤에 다시 해 보고, 계속 안 되면 뚝딱 웹에서 만들어 달라고 한다."
    return f"뚝딱 자료를 다루다 오류가 났다: {e}"


def line(e: Exception) -> str:
    """같은 문제를 화면의 도구 줄에 적을 짧은 한 줄로(explain 의 글은 모델에게 주는 안내라서 화면에 보이지 않는다)."""
    if isinstance(e, (NotConnected, LoginExpired)):
        return "뚝딱에 다시 로그인해야 해요"
    if isinstance(e, TukddakError) and e.code == "INSUFFICIENT_CREDITS":
        return "크레딧이 모자라요"
    if isinstance(e, TukddakError) and (e.code == "UNREACHABLE" or e.status >= 500):
        return "뚝딱 서버가 지금 답하지 않아요"
    return "뚝딱이 요청을 받아 주지 않았어요"


def tell(e: Exception) -> str:
    """같은 문제를 사용자에게 바로 보여 줄 말로(확인 카드의 버튼을 누른 뒤에는 모델을 거치지 않고 화면에 그대로 나간다)."""
    if isinstance(e, (NotConnected, LoginExpired)):
        return "뚝딱 로그인이 만료돼서 시작하지 못했어요. 차감된 크레딧은 없어요. '나'에서 로그아웃한 뒤 다시 로그인하고 한 번 더 말씀해 주세요."
    if isinstance(e, TukddakError) and e.code == "INSUFFICIENT_CREDITS":
        return "크레딧이 모자라서 뚝딱이 받아 주지 않았어요. 차감된 크레딧은 없어요. 문항 수를 줄이거나 뚝딱에서 크레딧을 채운 뒤 다시 말씀해 주세요."
    if isinstance(e, TukddakError) and (e.code == "UNREACHABLE" or e.status >= 500):
        return "뚝딱 서버가 지금 답하지 않아서 시작하지 못했어요. 차감된 크레딧은 없어요. 잠시 뒤에 다시 말씀해 주세요."
    return "뚝딱이 요청을 받아 주지 않아서 시작하지 못했어요. 차감된 크레딧은 없어요. 잠시 뒤에 다시 해 보시고, 계속 안 되면 뚝딱에서 만들어 주세요."


# ---------------------------------------------------------------- 재료: 꼬리표(ref) → 지문

def _fmt_numbers(numbers: list[int]) -> str:
    """[18,19,20,31] → '18-20번, 31번' (뚝딱 웹의 formatQuestionNumbers 와 같은 글자)."""
    out, nums = [], sorted(set(numbers))
    if not nums:
        return ""
    start = end = nums[0]
    for n in nums[1:]:
        if n == end + 1:
            end = n
            continue
        out.append(f"{start}번" if start == end else f"{start}-{end}번")
        start = end = n
    out.append(f"{start}번" if start == end else f"{start}-{end}번")
    return ", ".join(out)


def _group_of(number: int) -> list[int]:
    return next((g for g in QUESTION_GROUPS if number in g), [number])


def clean_refs(refs: Any) -> list[str]:
    out: list[str] = []
    for r in refs if isinstance(refs, list) else []:
        r = str(r).strip()
        if not REF_RE.match(r):
            continue
        if r.startswith("q:"):      # 'q:2-2026-09-18' 처럼 0 이 붙어 와도 같은 문항이다. 한 모양으로 맞춘다
            r = "q:" + "-".join(str(int(x)) for x in r[2:].split("-"))
        if r not in out:
            out.append(r)
    return out


def resolve(refs: list[str], with_text: bool = True) -> list[dict]:
    """꼬리표를 지문으로 바꾼다. 꼬리표 순서를 지키고, 뚝딱에서 찾지 못한 것은 뺀다.
    지문 하나: {ref, kind(mock|supplementary|external), label, text, ...뚝딱에 접수할 때 쓰는 값}."""
    found: dict[str, dict] = {}
    # 모의고사: 시험별로 한 번에 읽는다. 41-42, 43-45 는 세트 하나가 지문 하나다.
    by_exam: dict[tuple[int, int, int], list[int]] = {}
    for r in refs:
        if r.startswith("q:"):
            g, y, m, n = (int(x) for x in r[2:].split("-"))
            by_exam.setdefault((g, y, m), []).append(n)
    for (g, y, m), numbers in by_exam.items():
        exam = tukddak.mock_exam(g, y, m)
        if not exam:
            continue
        wanted = sorted({k for n in numbers for k in _group_of(n)})
        rows = {q["number"]: q for q in tukddak.mock_questions(exam["exam_id"], wanted) if not q.get("is_excluded")}
        done: set[int] = set()
        for n in numbers:
            group = [k for k in _group_of(n) if k in rows]
            if n in done or n not in rows:
                continue
            done.update(group)
            # 세트 안에서 지문이 갈리면 문단 줄바꿈이 가장 많이 남은 문항의 지문을 쓴다(뚝딱 웹의 pickRepresentativePassage).
            def text_of(q: dict) -> str:
                return (q.get("passage_refined") or q.get("passage_raw_1") or q.get("passage_raw") or "").strip()
            lead = max(group, key=lambda k: (text_of(rows[k]).count("\n"), -k))
            q, first = rows[lead], rows[group[0]]
            org = exam.get("organization") or ""
            unit = {
                "ref": f"q:{g}-{y}-{m}-{group[0]}", "kind": "mock", "label": f"{y}년 {m}월 고{g} 모의고사 {_fmt_numbers(group)}",
                "text": text_of(q), "workbook_text": (q.get("passage_refined") or q.get("passage_raw") or "\n\n".join(
                    x for x in (q.get("passage_raw_1"), q.get("passage_raw_2")) if x) or "").strip(),
                "original_question_id": str(first["question_id"]), "numbers": group, "exam_id": exam["exam_id"],
                "exam": {"grade": g, "year": y, "month": m, "organization": org},
                "source": {"source_year": y, "source_month": m, "source_grade": g, "source_organization": org, "source_question_number": group[0]},
            }
            for k in group:      # 세트의 어느 번호로 불러도 같은 지문이다
                found[f"q:{g}-{y}-{m}-{k}"] = unit
    # 부교재: 지문 → 강 → 교재 이름을 붙인다.
    sup_ids = [r[4:] for r in refs if r.startswith("sup:")]
    if sup_ids:
        passages = tukddak.supp_passages(ids=sup_ids, with_text=with_text)
        lessons = {x["id"]: x for x in tukddak.supp_lessons(ids=sorted({p["lesson_id"] for p in passages if p.get("lesson_id")}))}
        mats = {x["id"]: x for x in tukddak.supp_materials_by_id(sorted({p["material_id"] for p in passages if p.get("material_id")}))}
        for p in passages:
            lesson, mat = lessons.get(p.get("lesson_id")) or {}, mats.get(p.get("material_id")) or {}
            label = " · ".join(x for x in ((mat.get("material_name") or "").strip(), (lesson.get("lesson_title") or "").strip(),
                                           (p.get("title") or "").strip() or f"{p.get('passage_order')}번 지문") if x)
            text = (p.get("passage_refined") or p.get("passage_raw") or "").strip()
            found[f"sup:{p['id']}"] = {
                "ref": f"sup:{p['id']}", "kind": "supplementary", "label": label, "text": text, "workbook_text": text,
                "supplementary_passage_id": str(p["id"]), "material_id": p.get("material_id"), "lesson_id": p.get("lesson_id"),
                "source": {"source_year": None, "source_month": None, "source_grade": None, "source_organization": label, "source_question_number": None},
            }
    # 등록한 외부 지문: 묶음 이름과 순번으로 부른다.
    ext = [(r.split(":")[1], int(r.split(":")[2])) for r in refs if r.startswith("ext:")]
    if ext:
        source_ids = sorted({s for s, _ in ext})
        names = {s["id"]: s["source_name"] for s in tukddak.ext_sources(ids=source_ids)}
        rows = [p for sid in source_ids if sid in names for p in tukddak.ext_passages(sid, [i for s, i in ext if s == sid], with_text=with_text)]
        for p in rows:
            number = p.get("question_number") or str(int(p["passage_index"]) + 1)
            label = f"{names[p['source_id']]} {number}번"
            text = (p.get("passage_text") or "").strip()
            found[f"ext:{p['source_id']}:{p['passage_index']}"] = {
                "ref": f"ext:{p['source_id']}:{p['passage_index']}", "kind": "external", "label": label, "text": text,
                "workbook_text": "\n\n".join(x.strip() for x in (p.get("passage_text"), p.get("passage_text_2")) if x and x.strip()),
                "source_id": p["source_id"], "source_name": names[p["source_id"]], "passage_index": int(p["passage_index"]), "passage_id": str(p["id"]),
                "source": {"source_year": None, "source_month": None, "source_grade": None, "source_organization": label, "source_question_number": None},
            }
    out, seen = [], set()
    for r in refs:
        p = found.get(r)
        if p and p["ref"] not in seen:      # 세트 문항은 어느 번호로 불러도 한 번만
            seen.add(p["ref"])
            out.append(p)
    return out


def _scope_label(passages: list[dict]) -> str:
    """확인 카드의 '범위' 줄. 출처별로 묶어 짧게 적는다."""
    parts: list[str] = []
    exams: dict[str, list[int]] = {}
    for p in passages:
        if p["kind"] == "mock":
            e = p["exam"]
            exams.setdefault(f"{e['year']}년 {e['month']}월 고{e['grade']} 모의고사", []).extend(p["numbers"])
    parts += [f"{name} {_fmt_numbers(nums)}" for name, nums in exams.items()]
    groups: dict[str, int] = {}
    for p in passages:
        if p["kind"] == "supplementary":
            name = " · ".join(p["label"].split(" · ")[:2])
            groups[name] = groups.get(name, 0) + 1
        elif p["kind"] == "external":
            groups[p["source_name"]] = groups.get(p["source_name"], 0) + 1
    parts += [f"{name} · 지문 {n}개" for name, n in groups.items()]
    return "\n".join(parts[:4]) + (f"\n외 {len(parts) - 4}곳" if len(parts) > 4 else "")


# ---------------------------------------------------------------- 재료 찾기와 한눈에 보기 (읽기 도구)

SEASON_LABEL = {"winter": "겨울방학", "s1mid": "1학기 중간고사", "s1final": "1학기 기말고사", "summer": "여름방학",
                "s2mid": "2학기 중간고사", "s2final": "2학기 기말고사"}


def _folder_label(key: str) -> str:
    school, _, grade = key.rpartition("_")
    return f"{school} {grade}학년" if school else key


def _season_label(season_key: str) -> str:
    year, _, bucket = season_key.partition("-")
    return f"{year}년 {SEASON_LABEL.get(bucket, bucket)}"


def _usable_refs(refs: list) -> list[str]:
    return clean_refs([r for r in refs or [] if isinstance(r, str) and not r.startswith("month:")])


def saved_ranges() -> list[dict]:
    """뚝딱 홈에서 저장해 둔 시험 범위. 범위가 비어 있는 것은 뺀다."""
    out = []
    for row in tukddak.prefs("home_seasons:ranges:%"):
        key = row["key"].split("home_seasons:ranges:", 1)[1]
        folder, _, season = key.partition("|")
        value = row.get("value") or {}
        refs = _usable_refs(value.get("refs") or [])
        if not refs:
            continue
        out.append({"key": key, "folder": _folder_label(folder), "folder_key": folder, "season": _season_label(season),
                    "sources": [str(s) for s in (value.get("sources") or [])][:6], "refs": refs,
                    "also_written": [str(t) for t in (value.get("texts") or [])][:4]})
    return out


def exam_dates() -> list[dict]:
    """뚝딱 홈에 적어 둔 시험 날짜와 남은 날 수."""
    today, out = db.now_kst().date(), []
    for row in tukddak.prefs("home_seasons:seasons:%"):
        key = row["key"].split("home_seasons:seasons:", 1)[1]
        folder, _, season = key.partition("|")
        date = (row.get("value") or {}).get("examDate")
        if not date or (row.get("value") or {}).get("skipped"):
            continue
        try:
            from datetime import date as _date

            days = (_date.fromisoformat(date[:10]) - today).days
        except ValueError:
            continue
        if -1 <= days <= 60:
            out.append({"key": key, "folder": _folder_label(folder), "season": _season_label(season), "exam_date": date[:10], "days_left": days})
    return out


EXAM_BUCKETS = ("s1mid", "s1final", "s2mid", "s2final")      # 시험이 있는 철. 방학(winter, summer)과 선생님이 따로 만든 철에는 시험일을 묻지 않는다
EXAM_ASK_UNTIL = {"s1final": (7, 10), "s2final": (12, 20)}      # 기말은 철이 끝나기 전에 시험이 끝난다. 이날 뒤에는 날짜를 여쭙지 않는다(이미 치렀을 것이다)


def calendar_season(today) -> str:
    """오늘이 드는 시험철(뚝딱 웹의 seasonForDate 와 같은 구분). 예: 2026-s2final."""
    m, d = today.month, today.day
    bucket = "winter" if m <= 2 else "s1mid" if m <= 4 else "s1final" if m <= 7 else "s2mid" if (m, d) < (10, 15) else "s2final"
    return f"{today.year}-{bucket}"


def _pref_map(prefix: str) -> dict[str, dict]:
    return {row["key"].split(prefix, 1)[1]: (row.get("value") or {}) for row in tukddak.prefs(prefix + "%") if row["key"].startswith(prefix)}


def _season_of(folder_key: str, today, manual: dict[str, dict]) -> str:
    """그 폴더에 뚝딱 홈이 지금 보여 주는 시험철. 선생님이 다음 철을 미리 시작해 두었으면 그것이고(달력의 철이 그대로일 때만), 아니면 달력의 철이다."""
    cal = calendar_season(today)
    m = manual.get(folder_key) or {}
    return str(m["key"]) if isinstance(m, dict) and m.get("calendarKey") == cal and m.get("key") else cal


SEASON_END = {"s1mid": (4, 30), "s1final": (7, 31), "s2mid": (10, 14), "s2final": (12, 31)}
EXAM_LATE_DAYS = 21      # 시험이 철의 끝을 조금 넘겨 치러지기도 한다(10월 20일의 2학기 중간고사). 이만큼은 지금 철의 시험으로 본다


def _asking(season: str, today) -> bool:
    """지금 이 철의 시험 날짜를 여쭐 때인가: 시험이 있는 철이고, 그 시험이 아직 끝나지 않았을 때."""
    bucket = season.partition("-")[2]
    return bucket in EXAM_BUCKETS and not (bucket in EXAM_ASK_UNTIL and (today.month, today.day) > EXAM_ASK_UNTIL[bucket])


def _exam_season_for(folder_key: str, today, day, manual: dict[str, dict]) -> str | None:
    """이 시험 날짜를 어느 철에 적을 것인가. 지금 철의 시험이면(날짜가 그 철 안이거나 조금 넘긴 때) 지금 철에, 아니면 그 날짜가 드는 철에 적는다.
    방학에 다음 학기의 중간고사 날짜를 말하면 그 중간고사의 철에 적힌다(지금의 방학 철에 적으면 학기가 시작됐을 때 날짜가 없는 것으로 보인다).
    day 가 없으면(아직 모른다) 지금 여쭙는 철이다. 적을 철이 없으면 None."""
    from datetime import date as _date, timedelta

    cur = _season_of(folder_key, today, manual)
    if day is None:
        return cur if _asking(cur, today) else None
    bucket = cur.partition("-")[2]
    if _asking(cur, today) and bucket in SEASON_END and day <= _date(today.year, *SEASON_END[bucket]) + timedelta(days=EXAM_LATE_DAYS):
        return cur
    then = calendar_season(day)
    return then if then.partition("-")[2] in EXAM_BUCKETS else None


def exam_date_missing() -> list[dict]:
    """이번 시험의 날짜를 뚝딱에 아직 적지 않은 학교·학년 폴더(최근에 쓴 폴더부터). 읽기만 한다.
    선생님이 '아직 몰라요'라고 해 둔 폴더, 방학, 시험이 이미 지났을 때는 뺀다."""
    today = db.now_kst().date()
    fs = folders()
    if not fs:
        return []
    seasons, manual = _pref_map("home_seasons:seasons:"), _pref_map("home_seasons:manualSeasons:")
    out = []
    for f in fs:
        season = _season_of(f["key"], today, manual)
        bucket = season.partition("-")[2]
        if not _asking(season, today):
            continue
        v = seasons.get(f"{f['key']}|{season}") or {}
        if v.get("examDate") or v.get("skipped"):
            continue
        out.append({"folder": f["label"], "folder_key": f["key"], "season_key": season, "season": SEASON_LABEL[bucket]})
    return out


def set_exam_date(a: dict) -> dict:
    """선생님이 알려 준 시험 날짜를 뚝딱 홈의 그 폴더, 지금 시험철에 적는다(뚝딱 웹에서 날짜를 고르는 것과 같은 자리).
    unknown 이면 '아직 몰라요'로 적어 둔다(뚝딱 웹도, 이 앱의 첫 화면도 이 시험의 날짜를 다시 여쭙지 않는다)."""
    from datetime import date as _date, timedelta

    today = db.now_kst().date()
    unknown = bool(a.get("unknown"))
    day = None
    if not unknown:
        try:
            day = _date.fromisoformat(str(a.get("date") or "")[:10])
        except ValueError:
            return {"status": "error", "message": "시험 날짜가 없다. 선생님께 날짜를 한 번 여쭤본다. 날짜는 YYYY-MM-DD 로 넣는다."}
        if not today <= day <= today + timedelta(days=200):
            return {"status": "error", "message": f"{day.isoformat()} 은 지난 날짜이거나 너무 먼 날짜다. 오늘은 {today.isoformat()} 이다. 날짜를 한 번 다시 여쭤본다."}
    try:
        fs = folders()
        if not fs:
            return {"status": "error", "message": "뚝딱에 학교·학년 폴더가 없어 시험일을 적을 곳이 없다. 학교와 학년을 여쭤보고 tukddak_set_school 로 폴더를 먼저 만든다."}
        want = re.sub(r"\s+", " ", str(a.get("folder") or "")).strip()
        picked = [f for f in fs if want in (f["key"], f["label"])] or [f for f in fs if want and (want in f["label"] or f["label"] in want)] if want else fs[:1] if len(fs) == 1 else []
        if len(picked) != 1:
            return {"status": "choose", "folders": [f["label"] for f in fs], "message": "어느 학교·학년의 시험인지 한 번 여쭤본다."}
        f = picked[0]
        season = _exam_season_for(f["key"], today, day, _pref_map("home_seasons:manualSeasons:"))
        if not season:
            return {"status": "error", "message": ("지금은 날짜를 여쭐 시험철이 아니다. 알겠다고만 하고 적지 않는다." if unknown else
                                                    f"{day.isoformat()} 은 방학이라 시험 날짜로 적을 수 없다. 어느 시험의 날짜인지, 날짜가 맞는지 한 번 여쭤본다.")}
        key = f"home_seasons:seasons:{f['key']}|{season}"
        old = _pref_map("home_seasons:seasons:").get(f"{f['key']}|{season}") or {}      # 철의 이름 같은 다른 값은 그대로 둔다
        tukddak.upsert_pref(key, {**old, "examDate": day.isoformat() if day else None, "skipped": unknown})
    except (NotConnected, LoginExpired, TukddakError) as e:
        return {"status": "error", "message": explain(e), "user_message": tell(e)}
    label = SEASON_LABEL.get(season.partition("-")[2], "이번 시험")
    if unknown:
        return {"status": "ok", "folder": f["label"], "season": label, "message": "아직 모른다고 적어 두었다. 날짜가 정해지면 알려 달라고 한다."}
    return {"status": "ok", "folder": f["label"], "season": label, "exam_date": day.isoformat(), "days_left": (day - today).days}


def _recent_scopes() -> list[dict]:
    """지난번에 만들 때 쓴 범위 조합(뚝딱 웹의 scope_combo)."""
    out = []
    for row in tukddak.prefs("scope_combo:folder:%"):
        folder = row["key"].split("scope_combo:folder:", 1)[1]
        for combo in (row.get("value") or [])[:2]:
            refs: list[str] = []
            for e in combo.get("exam") or []:
                refs += [f"q:{e.get('grade')}-{e.get('year')}-{e.get('month')}-{n}" for n in e.get("questions") or []]
            for x in combo.get("external") or []:
                refs += [f"ext:{x.get('sourceId')}:{i}" for i in x.get("registeredPassageIndices") or []]
            refs = clean_refs(refs)
            if refs:
                out.append({"folder": _folder_label(folder), "folder_key": folder, "label": re.sub(r"[^\w\s·가-힣]", "", combo.get("label") or "").strip(),
                            "used_at": str(combo.get("usedAt") or "")[:10], "refs": refs})
    return out[:4]


def last_types() -> dict:
    """지난번에 고른 유형과 난이도(뚝딱 웹의 type_preset:exam, creation_recent)."""
    out: dict[str, Any] = {}
    presets = [p for row in tukddak.prefs("type_preset:exam") for p in (row.get("value") or [])]
    ids = [i for i in (presets[0].get("typeIds") if presets else []) or [] if i in TYPES]
    if ids:
        out["variant_type_ids"] = ids
    for row in tukddak.prefs("creation_recent:folder:%"):
        v = row.get("value") or {}
        if "workbook_sections" not in out and (v.get("workbook") or {}).get("sectionTypes"):
            out["workbook_sections"] = [s for s in v["workbook"]["sectionTypes"] if s in WORKBOOK]
        if "difficulty" not in out and (v.get("variation") or {}).get("difficulties"):
            out["difficulty"] = {"high": "상", "medium": "중", "low": "하"}.get(v["variation"]["difficulties"][0], "중")
        if "variant_type_ids" not in out and (v.get("variation") or {}).get("typeIds"):
            ids = [i for i in v["variation"]["typeIds"] if i in TYPES]
            if ids:
                out["variant_type_ids"] = ids
    return out


def folders() -> list[dict]:
    """학교·학년 폴더. 폴더마다 자료가 들어갈 프로젝트 하나를 고른다('○○고등학교 2학년 대비'가 있으면 그것)."""
    out: dict[str, dict] = {}
    for p in tukddak.projects():
        if p.get("is_shared") or not p.get("school") or not p.get("grade"):
            continue
        key = f"{p['school']}_{p['grade']}"
        base = (p.get("semester") == "기타") or str(p.get("title") or "").endswith("대비")
        if key not in out or (base and not out[key]["base"]):
            out[key] = {"key": key, "label": _folder_label(key), "school": p["school"], "grade": str(p["grade"]),
                        "project_id": p["id"], "project_title": p.get("title"), "base": base}
    return list(out.values())


def overview() -> dict:
    """뚝딱에 있는 것 한눈에: 잔액, 학교·학년, 시험 날짜와 저장한 범위, 지난 조합, 최근 자료, 만드는 중인 것."""
    bal = tukddak.balance()
    fs = folders()
    ranges = saved_ranges()
    lt = last_types()
    recent = [{"title": s["title"], "kind": {"workbook": "워크북", "mock": "동형모의고사", "both": "변형문제+워크북"}.get(s.get("type") or "", "변형문제"),
               "made_on": str(s["created_at"])[:10]} for s in tukddak.sheets(limit=8)]
    running = [{"name": t["task_name"], "done": t["completed_count"] + t["failed_count"], "total": t["total_count"]} for t in tukddak.running_tasks()]
    return {
        "balance": bal["balance"], "credits_exempt": bal["exempt"],
        "folders": [{"folder": f["label"], "folder_key": f["key"]} for f in fs],
        "exam_dates": exam_dates(),
        "saved_ranges": [{k: r[k] for k in ("key", "folder", "season", "sources", "refs", "also_written")} for r in ranges],
        "recent_scopes": _recent_scopes(),
        "last_used": {"variant_types": [{"type_id": i, "name": TYPES[i]["label"]} for i in lt.get("variant_type_ids", [])],
                      "workbook_types": [{"section": s, "name": WORKBOOK[s][1]} for s in lt.get("workbook_sections", [])],
                      "difficulty": lt.get("difficulty")},
        "recent_materials": recent, "in_progress": running,
        "prices": {"모의고사 변형": 5, "부교재·외부지문 변형": 15, "워크북(지문 하나에 유형 하나)": 10},
        "variant_types": [{"type_id": t["type_id"], "name": t["label"], "format": "서술형" if t["format"] == "open_ended" else "객관식"} for t in CATALOG["types"]],
        "workbook_types": [{"section": s, "name": label} for s, _, label in WORKBOOK_TYPES],
    }


# 말한 범위가 뚝딱에 없을 때 모델에게 주는 말. "못 찾았어요, 지문을 보내 주세요"로 끝내면 선생님은 지문을 직접 구해 와야 해서 거기서 멈춘다
# (2026-12-05 stage: "비상 교과서 3,4과"에 그렇게 답했고 선생님은 32분 뒤에야 모의고사로 바꿔 다시 부탁했다).
WEB_FIRST = ("선생님께 지문을 보내 달라고 하기 전에 이 답 안에서 웹에서 그 지문을 찾아본다: material_find_on_web 에 어느 교재의 어느 과인지 넣어 부르고, "
             "찾았으면 받아 온 자료로 tukddak_register_passage 를 불러 자료함 확인 카드를 띄운다(지시문의 '뚝딱에 없는 범위'). "
             "웹에서도 찾지 못했을 때만, 무엇을 찾아봤는지 말하고 사진이나 파일로 보내 주거나 대화에 붙여 넣어 달라고 한다. 지문을 지어내지 않는다.")
NOT_IN_TUKDDAK = ("말한 교재나 시험에 맞는 지문을 뚝딱에서 찾지 못했다(부교재, 등록한 지문, 모의고사 어디에도 없다). candidates 는 저장해 둔 시험 범위와 지난번에 쓴 범위이니, "
                  "선생님이 말한 범위가 그 안에 있을 때만 쓴다(없는데 대신 쓰지 않는다). 뚝딱에 없는 지문이면 " + WEB_FIRST)


# 모의고사를 학년 없이 찾으면 예전에는 찾아보지도 않고 "뚝딱에 없으니 웹에서 찾아본다"고 답했다. 그래서 비서가 웹을 뒤지다 지문을 보내 달라며 멈췄고,
# 선생님이 학년을 말해 준 뒤에도 뚝딱을 다시 찾지 않았다(회귀 평가 credit-short-offer, PR #43 의 기록).
GRADE_FIRST = ("모의고사는 학년(grade)까지 있어야 찾는다. 아직 찾아보지 않았다. 뚝딱에 없다고 말하지 않고, 웹에서 찾지도 않는다. "
               "선생님의 폴더, 기억, 이 대화에서 학년을 알 수 있으면 grade 를 넣어 이 도구를 바로 다시 부른다. "
               "알 수 없으면 '몇 학년 모의고사인가요?'라고 한 번만 묻고, 답을 들으면 그 학년으로 이 도구를 다시 부른다.")


def require_find_material_grade(a: dict) -> None:
    if a.get("year") and a.get("month") and not a.get("grade") and not str(a.get("name") or "").strip():
        raise Refused(GRADE_FIRST, needs_grade=True, ui_summary="모의고사를 찾으려면 학년이 필요해요", ui_asks=True)


def find_material(a: dict) -> dict:
    """말로 가리킨 범위를 뚝딱에서 찾는다. 후보마다 꼬리표(refs)를 돌려준다."""
    require_find_material_grade(a)
    name, lesson = str(a.get("name") or "").strip(), str(a.get("lesson") or "").strip()
    out: list[dict] = []
    named = False      # 말한 교재·시험에 맞는 것을 찾았는가(저장해 둔 범위와 지난번에 쓴 범위는 무엇을 말했든 늘 후보로 나간다)
    # 모의고사: 연·월·학년이 있으면 그 시험의 문항.
    if a.get("year") and a.get("month") and a.get("grade"):
        g, y, m = int(a["grade"]), int(a["year"]), int(a["month"])
        exam = tukddak.mock_exam(g, y, m)
        if exam:
            have = [q["number"] for q in tukddak.mock_questions(exam["exam_id"]) if not q.get("is_excluded")
                    and (q.get("passage_refined") or q.get("passage_raw") or q.get("passage_raw_1"))]
            want = [int(n) for n in a.get("numbers") or []] or [n for n in have if n >= 18]     # 듣기(1~17번)는 지문이 없다
            nums = [n for n in want if n in have]
            if nums:
                out.append({"kind": "모의고사", "label": f"{y}년 {m}월 고{g} 모의고사 {_fmt_numbers(nums)}", "passages": len({_group_of(n)[0] for n in nums}),
                            "refs": [f"q:{g}-{y}-{m}-{n}" for n in nums], "missing_numbers": [n for n in want if n not in have]})
                named = True
    # 저장해 둔 시험 범위와 지난번에 쓴 범위.
    for r in saved_ranges():
        out.append({"kind": "저장한 시험 범위", "label": f"{r['folder']} {r['season']} 시험 범위", "sources": r["sources"],
                    "passages": len(r["refs"]), "refs": r["refs"][:80], "folder_key": r["folder_key"]})
    for r in _recent_scopes():
        out.append({"kind": "지난번에 쓴 범위", "label": f"{r['folder']} · {r['label']} ({r['used_at']})", "passages": len(r["refs"]),
                    "refs": r["refs"][:80], "folder_key": r["folder_key"]})
    # 등록한 외부 지문 묶음: 이름으로 찾고, 이름 없이 '3과'처럼 말했으면 묶음 이름에 그 과·강이 든 것을 앞세운다.
    sources = tukddak.ext_sources(name=name or None)
    num = re.sub(r"\D", "", lesson)
    hit = sources if name and not num else []
    if num:
        hit = [s for s in sources if re.search(rf"(?<!\d){num}\s*(과|강|단원|회)|lesson\s*{num}(?!\d)", s["source_name"], re.I)]
        sources = hit or ([] if name else sources)
    sources = sources[:8]
    if sources:
        for s in sources:
            ps = tukddak.ext_passages(s["id"], limit=80)
            if ps:
                named = named or s in hit
                out.append({"kind": "등록한 외부 지문", "label": s["source_name"], "passages": len(ps), "registered_on": str(s["created_at"])[:10],
                            "refs": [f"ext:{s['id']}:{p['passage_index']}" for p in ps][:80]})
    # 부교재(교재 이름이 있을 때): 강을 좁혀서.
    if name:
        mats = tukddak.supp_materials(name)
        lessons = tukddak.supp_lessons(material_ids=[m["id"] for m in mats]) if mats else []
        if lesson:
            num = re.sub(r"\D", "", lesson)
            lessons = [x for x in lessons if lesson in (x.get("lesson_title") or "") or (num and str(x.get("lesson_order")) == num)
                       or (num and re.search(rf"(?<!\d){num}\s*(강|과|단원|회)", x.get("lesson_title") or ""))]
        lessons = lessons[:12]
        by_lesson: dict[str, list[dict]] = {}
        for p in (tukddak.supp_passages(lesson_ids=[x["id"] for x in lessons]) if lessons else []):
            by_lesson.setdefault(p["lesson_id"], []).append(p)
        names = {m["id"]: m["material_name"] for m in mats}
        for x in lessons:
            ps = by_lesson.get(x["id"]) or []
            if ps:
                named = True
                out.append({"kind": "부교재", "label": f"{names.get(x['material_id'], '')} · {x.get('lesson_title') or ''}".strip(" ·"),
                            "passages": len(ps), "refs": [f"sup:{p['id']}" for p in ps][:80]})
    found = {"candidates": out[:14], "searched": {"name": name or None, "lesson": lesson or None}}
    if (name or a.get("year")) and not named:      # 교재나 시험을 짚어 말했는데 없다. 이름 없이 '3과'만 말했으면 지금처럼 저장된 범위에서 짐작한다
        found.update(in_tukddak=False, message=NOT_IN_TUKDDAK)
    return found


# ---------------------------------------------------------------- 문항 나누기 (뚝딱 웹과 같은 규칙)

def default_distribution(total: int, keys: list) -> dict:
    """총 개수를 유형에 고르게 나눈다. 나머지는 앞 유형부터 하나씩(뚝딱 웹의 computeDefaultDistribution)."""
    if not keys:
        return {}
    base, rest = divmod(total, len(keys))
    return {k: base + (1 if i < rest else 0) for i, k in enumerate(keys)}


def interleave(counts: dict) -> list:
    """유형을 한 바퀴에 하나씩 번갈아 늘어놓는다(뚝딱 웹의 interleaveByCount)."""
    left, out = dict(counts), []
    while any(v > 0 for v in left.values()):
        for k in left:
            if left[k] > 0:
                out.append(k)
                left[k] -= 1
    return out


def slot_passages(passage_count: int, n: int, seed: int) -> list[int]:
    """문항(슬롯) n 개가 갈 지문: i 번째 슬롯은 지문 i % P 로 간다. 문항 수가 지문 수보다 적으면 지문을 골고루 섞어 그만큼만 쓴다.
    어느 지문에서 몇 문항이 나오는지(차감되는 크레딧)는 이것만으로 정해진다. split() 이 그 뒤에 하는 일은 유형을 바꿔 끼우는 것뿐이다."""
    if n <= 0 or passage_count <= 0:
        return []
    buckets = list(range(passage_count))
    if n < passage_count:
        buckets = sorted(random.Random(seed).sample(buckets, n))
    return [buckets[i % len(buckets)] for i in range(n)]


def split(passage_count: int, counts: dict, seed: int) -> list[tuple[int, Any]]:
    """문항(슬롯)을 지문에 나눈다: i 번째 슬롯은 지문 i % P 로 간다(뚝딱 웹의 distributeRoundRobin).
    문항 수가 지문 수보다 적으면 지문을 골고루 섞어 그만큼만 쓴다. 한 지문에 같은 유형이 겹치면 겹치지 않는 지문과 바꾼다."""
    seq = interleave(counts)
    if not seq or passage_count <= 0:
        return []
    where = slot_passages(passage_count, len(seq), seed)
    slots = [[where[i], t] for i, t in enumerate(seq)]
    for i, (p, t) in enumerate(slots):      # 같은 지문에 같은 유형이 두 번이면 다른 슬롯과 유형을 바꿔 본다
        if sum(1 for q, u in slots[:i] if q == p and u == t) == 0:
            continue
        for j in range(len(slots)):
            q, u = slots[j]
            if u == t or q == p:
                continue
            others_p = [x for k, x in enumerate(slots) if k not in (i, j)]
            if all(not (a == p and b == u) for a, b in others_p) and all(not (a == q and b == t) for a, b in others_p):
                slots[i][1], slots[j][1] = u, t
                break
    return sorted(((p, t) for p, t in slots), key=lambda s: s[0])


# ---------------------------------------------------------------- 계획 세우기 (확인 카드에 실리는 값은 모두 여기서 나온다)

SETUP_SOURCE = "기출로 정한 세팅"      # 유형이나 난이도를 그 학교·학년의 기출 분석에서 가져왔을 때 확인 카드에 적는 말(app/examsetup.py)
TEMP_TITLE = "뚝딱 비서에서 만든 자료"      # 학교·학년을 아직 모를 때 자료를 담아 두는 임시 자리의 이름
PENDING = {"key": "", "label": "", "project_id": None, "grade": None, "pending": True}


def temp_projects() -> list[dict]:
    """학교·학년을 아직 정하지 않고 만든 자료가 담긴 임시 자리(이 비서가 만든 것만)."""
    return [p for p in tukddak.projects() if not p.get("school") and not p.get("is_shared") and p.get("title") == TEMP_TITLE]


def _pick_folder(wanted: str | None, passages: list[dict]) -> dict:
    fs = folders()
    if not fs:      # 학교·학년 폴더가 없는 선생님. 묻느라 세우지 않고 바로 만든다. 학교와 학년은 만드는 동안 여쭤보고 그때 폴더에 넣는다
        return dict(PENDING)
    if wanted:
        for f in fs:
            if wanted in (f["key"], f["label"]) or wanted.replace(" ", "") in f["label"].replace(" ", ""):
                return f
    from . import steward

    main = steward.main_folder()      # 뚝딱 담당이 정리해 둔, 가장 많이 쓰신 폴더
    fs = sorted(fs, key=lambda f: f["key"] != main)
    grade = next((str(p["exam"]["grade"]) for p in passages if p["kind"] == "mock"), None)
    return next((f for f in fs if f["grade"] == grade), fs[0])      # 재료의 학년과 같은 폴더, 없으면 가장 많이(또는 최근에) 쓴 폴더


def plan(a: dict) -> dict:
    """모델이 고른 것(종류, 재료, 유형, 개수, 난이도)을 받아 서버가 계획을 세운다. 크레딧과 잔액은 여기서만 정해진다."""
    kind = a.get("kind")
    if kind not in KIND_LABEL:
        raise Refused("kind 는 variant(변형문제) 또는 workbook(워크북)이다. 동형모의고사는 이 도구가 아니라 tukddak_mock_exam 으로 만든다.")
    if a.get("_require_all_refs") and any(not clean_refs([r]) for r in (a.get("refs") or [])):
        raise Refused("고른 지문의 출처를 모두 확인할 수 없어 확인 카드를 띄우지 않았다. 잘못된 출처가 있어 다시 확인해야 한다.",
                      ui_summary="고른 지문의 출처를 확인하지 못했어요")
    refs = clean_refs(a.get("refs"))
    if not refs:
        raise Refused("재료가 없다. 먼저 tukddak_find_material 로 범위를 찾아 그 refs 를 넣는다. 뚝딱에 없는 지문이면 " + WEB_FIRST, ui_summary="만들 지문을 아직 찾지 못했어요")
    try:
        found = resolve(refs)
    except (NotConnected, LoginExpired, TukddakError) as e:
        raise Refused(explain(e), ui_summary=line(e)) from e
    lo, hi = (MIN_PASSAGE, MAX_PASSAGE) if kind == "variant" else (1, MAX_WORKBOOK_PASSAGE)
    text_key = "text" if kind == "variant" else "workbook_text"
    passages = [p for p in found if lo <= len(p[text_key]) <= hi]
    skipped = [{"label": p["label"], "reason": "지문이 너무 짧아요" if len(p[text_key]) < lo else "지문이 너무 길어요"} for p in found if p not in passages]
    known = {p["ref"] for p in found} | {f"q:{p['exam']['grade']}-{p['exam']['year']}-{p['exam']['month']}-{n}" for p in found if p["kind"] == "mock" for n in p["numbers"]}
    skipped += [{"label": r, "reason": "뚝딱에서 찾지 못했어요"} for r in refs if r not in known]
    if a.get("_require_all_refs") and skipped:
        # 보낸 자료에서 라우팅된 부탁은 출처가 맞아도 생성할 수 없는 지문을 말없이 빼지 않는다.
        reasons = ", ".join(f"{p['label']}: {p['reason']}" for p in skipped)
        raise Refused(f"고른 지문을 모두 만들 수 없어 확인 카드를 띄우지 않았다({reasons}). "
                      "일부 지문으로 바꾸려면 선생님께 빠지는 범위를 먼저 알려 확인한다.", ui_summary="고른 지문을 모두 만들 수 없어요")
    if not passages:
        raise Refused("그 범위에서 쓸 수 있는 지문을 뚝딱에서 찾지 못했다" + (f"({len(skipped)}개는 길이가 맞지 않는다)" if skipped else "")
                      + ". 선생님이 말한 범위가 뚝딱에 없는 지문이면 " + WEB_FIRST, ui_summary="그 범위의 지문을 찾지 못했어요")
    try:
        folder = _pick_folder(a.get("folder"), passages)
        recent = last_types()
        from . import steward

        usual = steward.defaults(folder["key"])      # 뚝딱 담당이 정리해 둔, 그 학교·학년에서 쓰시던 조합(없으면 빈 값)
        from . import examsetup

        # 그 학교·학년의 기출로 정해 둔 세팅(없으면 빈 값). 선생님이 이번에 말한 것 바로 다음에 읽는다: 쓰시던 조합이나 지난번 조합보다 앞선다.
        setup = examsetup.defaults(folder["key"]) if kind == "variant" else {}
        bal = tukddak.balance()
        owned = tukddak.owned_originals([p["original_question_id"] for p in passages if p["kind"] == "mock"]) if kind == "variant" else set()
    except (NotConnected, LoginExpired, TukddakError) as e:
        raise Refused(explain(e), ui_summary=line(e)) from e
    seed = int(a.get("_seed") or random.SystemRandom().randrange(1, 2**31 - 1))
    out: dict[str, Any] = {"kind": kind, "refs": [p["ref"] for p in passages],
                           "folder": {k: folder[k] for k in ("key", "label", "project_id")} | ({"pending": True} if folder.get("pending") else {}),
                           "scope": _scope_label(passages), "passages": [{"ref": p["ref"], "label": p["label"]} for p in passages],
                           "skipped": skipped, "_seed": seed}

    if kind == "variant":
        asked = [(int(t["type_id"]), int(t["count"]) if t.get("count") else None) for t in (a.get("types") or []) if isinstance(t, dict) and t.get("type_id")]
        unknown = [i for i, _ in asked if i not in TYPES]
        if unknown:
            raise Refused(f"없는 유형 번호가 있다: {unknown}. tukddak_overview 의 variant_types 에 있는 type_id 만 쓴다.")
        if not asked:
            asked = [(i, None) for i in (setup.get("type_ids") or usual.get("type_ids") or recent.get("variant_type_ids") or DEFAULT_TYPE_IDS)]
            out["types_guessed"] = (SETUP_SOURCE if setup.get("type_ids") else "이 학교에서 자주 쓰신 조합" if usual.get("type_ids")
                                    else "지난번 조합" if recent.get("variant_type_ids") else "기본 조합")
        fixed = {i: c for i, c in asked if c}
        open_ids = [i for i, c in asked if not c]
        if a.get("count"):
            total = int(a["count"])
        elif fixed and not open_ids:
            total = sum(fixed.values())
        elif usual.get("count"):      # 문항 수를 말하지 않았으면 평소 한 번에 만드시던 만큼. 잔액으로 만들 수 있는 만큼까지만 잡는다
            rate = max(RATE["mock" if p["kind"] == "mock" else "supplementary"] for p in passages)
            total = min(int(usual["count"]), MAX_ITEMS, max(len(asked), bal["balance"] // rate) if not bal["exempt"] else MAX_ITEMS)
            out["count_guessed"] = ("평소 한 번에 만드시던 양" if total >= min(int(usual["count"]), MAX_ITEMS) else
                                    f"평소에는 {usual['count']}문항인데 지금 잔액으로 만들 수 있는 만큼으로 줄인 것")
        else:
            total = len(passages) * len(asked)      # 지문마다 유형 하나씩
            if out.get("types_guessed") == SETUP_SOURCE:      # 기출의 유형을 모두 켜 둔 세팅은 유형이 많다. 서버가 채운 것이니 한 번에 만들 수 있는 만큼까지만 잡는다
                total = min(total, MAX_ITEMS)
        total = max(total, sum(fixed.values()))
        counts = {**fixed, **default_distribution(total - sum(fixed.values()), open_ids)}
        counts = {i: counts[i] for i, _ in asked if counts.get(i)}
        total = sum(counts.values())
        if total < 1:
            raise Refused("만들 문항이 0개다. 문항 수(count)나 유형별 개수를 다시 정한다.")
        if total > MAX_ITEMS:
            raise Refused(f"한 번에 {MAX_ITEMS}문항까지만 만들 수 있다(요청 {total}문항). 사용자에게 그렇다고 말하고 나눠서 만들자고 한다.", ui_summary=f"한 번에 {MAX_ITEMS}문항까지 만들 수 있어요")
        level = str(a.get("level") or usual.get("level") or "V5").upper()
        if level not in ("V1", "V2", "V3", "V4", "V5", "V6"):
            raise Refused("level 은 V1~V6 가운데 하나다(V1·V2 는 지문을 그대로 둔다. 기본은 V5).")
        # 난이도: 이번에 말한 것, 기출로 정해 둔 세팅, 쓰시던 난이도, 지난번 난이도 순서로 읽는다. 세팅에 둘이 켜져 있으면(중과 하가 비슷하게 갈린 시험) 문항에 번갈아 준다.
        # (_difficulties: 제안 카드의 '만들기'가 카드에 보여 준 난이도 둘을 그대로 다시 넘긴다)
        mixed = [d for d in (a.get("_difficulties") or ([] if a.get("difficulty") else setup.get("difficulties")) or []) if d in ("상", "중", "하")]
        difficulty = a.get("difficulty") or (mixed[0] if mixed else None) or usual.get("difficulty") or recent.get("difficulty") or "중"
        if difficulty not in ("상", "중", "하"):
            raise Refused("difficulty 는 상, 중, 하 가운데 하나다.")
        if mixed:
            out["difficulty_guessed"] = SETUP_SOURCE
            if len(mixed) > 1:
                out["difficulties"] = mixed
        carried = bool(a.get("_from_setup")) and a["_from_setup"] == setup_stamp(setup)
        # 지금 세팅에서 방금 읽은 값인가. 카드의 난이도 둘을 그대로 다시 넘긴 것(_difficulties)은 그때의 값이지 지금 읽은 값이 아니다
        read_now = out.get("types_guessed") == SETUP_SOURCE or (out.get("difficulty_guessed") == SETUP_SOURCE and not a.get("_difficulties"))
        if (read_now or carried) and setup.get("basis"):
            # 기출로 정해 둔 값을 썼다. 무엇을 근거로 한 값인지 카드와 답에서 밝힐 수 있게 함께 싣는다(app/examsetup.py 의 Profile)
            # (_from_setup: 유형과 난이도를 적어서 계획을 다시 세우는 길이 있다: 크레딧에 맞춰 줄일 때(_fit), 줄여 만든 뒤 남은 부탁, 제안 카드의 '만들기'.
            #  그 값이 기출 세팅에서 온 것이었으면 그때의 세팅 표(setup_stamp)를 함께 넘긴다. 세팅이 그대로일 때만 근거를 밝힌다.
            #  그 사이 다시 분석했거나 선생님이 고쳤으면, 옛 값에 지금 세팅의 근거를 붙이지 않는다)
            out["setup_basis"] = {k: setup[k] for k in ("setup_id", "basis", "weak", "edited", "analyzed_at", "updated_at", "line") if k in setup}
        slots = split(len(passages), counts, seed)
        charges = _variant_charges(passages, slots, owned)
        grade = next((p["exam"]["grade"] for p in passages if p["kind"] == "mock"), None) or folder["grade"] or 2      # 학년을 모르면 고2 로 둔다(문항의 학년 표시에만 쓰인다)
        out.update(total=total, slots=[[pi, t] for pi, t in slots], difficulty=difficulty, level=level, grade=f"고{grade}",
                   types=[{"type_id": i, "label": TYPES[i]["label"], "count": c} for i, c in counts.items()],
                   free_owned=sum(1 for pi, _ in slots if passages[pi]["kind"] == "mock" and passages[pi]["original_question_id"] in owned))
    else:
        sections = [s for s in (a.get("types") or []) if isinstance(s, str)] or [t.get("section") for t in (a.get("types") or []) if isinstance(t, dict)]
        sections = [s for s in sections if s]
        unknown = [s for s in sections if s not in WORKBOOK]
        if unknown:
            raise Refused(f"없는 워크북 유형이 있다: {unknown}. tukddak_overview 의 workbook_types 에 있는 section 만 쓴다. 웹툰은 뚝딱 웹에서 만든다.")
        if not sections:
            sections = usual.get("workbook_sections") or recent.get("workbook_sections") or ["vocab_test", "line_translation", "fill_blank"]
            out["types_guessed"] = ("이 학교에서 자주 쓰신 조합" if usual.get("workbook_sections") else "지난번 조합" if recent.get("workbook_sections") else "기본 조합")
        sections = list(dict.fromkeys(sections))
        total = len(passages) * len(sections)
        if total > MAX_ITEMS:
            raise Refused(f"한 번에 {MAX_ITEMS}개까지만 만들 수 있다(지문 {len(passages)}개 × 유형 {len(sections)}개 = {total}개). 범위나 유형을 줄인다.", ui_summary=f"한 번에 {MAX_ITEMS}개까지 만들 수 있어요")
        charges = {"workbook": total}
        out.update(total=total, slots=[[pi, s] for pi in range(len(passages)) for s in sections],
                   types=[{"section": s, "label": WORKBOOK[s][1], "count": len(passages)} for s in sections])

    credits = 0 if bal["exempt"] else _cost(charges)
    out.update(charges=charges, credits=credits, balance=bal["balance"], balance_after=bal["balance"] - credits, exempt=bal["exempt"],
               title=f"{folder['label']} {KIND_LABEL[kind]} {out['total']}{UNIT[kind]}".strip())
    if credits > bal["balance"]:
        # 모자란다. 지금 잔액으로 만들 수 있는 구성(fit)을 여기서 계산해 함께 싣는다: 지문과 단가를 아는 곳이 여기뿐이다. 쓰는 쪽은 short() 다.
        raise Refused(f"크레딧이 모자라다. 이 자료에는 {credits}크레딧이 필요하고 지금 잔액은 {bal['balance']}크레딧이다({credits - bal['balance']}크레딧 부족). "
                      "아무것도 만들지 않았고 차감된 것도 없다. 사용자에게 이 숫자를 그대로 말하고, 문항 수나 범위를 줄이거나 뚝딱 웹에서 크레딧을 채우면 된다고 한다.",
                      ui_summary="크레딧이 모자라요", needed=credits, balance=bal["balance"], kind=kind, charges=charges,
                      asked={"total": out["total"], "passages": len(passages), "types": len(out["types"]), "title": out["title"]},
                      fit=_fit(a, out, passages, owned, bal["balance"]))
    return out


def _variant_charges(passages: list[dict], slots: list, owned: set) -> dict[str, int]:
    """변형문제의 문항(슬롯)마다 어느 단가로 차감되는지 센다."""
    charges: dict[str, int] = {}
    for pi, _ in slots:
        p = passages[pi]
        if p["kind"] == "mock" and p["original_question_id"] in owned:
            continue                                  # 이미 가진 원본에서 만든 변형은 차감하지 않는다
        k = "mock" if p["kind"] == "mock" else "supplementary"      # 외부 지문도 뚝딱 웹의 묶음 경로와 같이 supplementary 단가(15)
        charges[k] = charges.get(k, 0) + 1
    return charges


def _cost(charges: dict[str, int]) -> int:
    return sum(RATE[k] * n for k, n in charges.items())


# ---------------------------------------------------------------- 크레딧이 모자랄 때: 지금 잔액으로 만들 수 있는 구성

def setup_stamp(b: dict | None) -> str:
    """기출 세팅의 그때 모습을 가리키는 표: 세팅 번호와 마지막으로 바뀐 때. 다시 분석했거나 선생님이 고치면 달라진다."""
    return f"{b['setup_id']}@{b.get('updated_at') or ''}" if b and b.get("setup_id") else ""


def _fit(a: dict, out: dict, passages: list[dict], owned: set, balance: int) -> dict | None:
    """모자란 계획(out)을 지금 잔액으로 만들 수 있게 줄인 부탁을 계산한다. 하나도 만들 수 없으면 None.
    돌려주는 것은 plan() 에 다시 넣을 인자다(args). 숫자는 그 plan() 이 다시 계산하므로 확인 카드와 실제 차감이 어긋나지 않는다.
    - 워크북(지문 × 유형): 유형은 되도록 그대로 두고 지문을 앞에서부터 줄인다. 지문 하나에 유형을 다 넣을 수 없을 때만 유형을 앞에서부터 줄인다.
    - 변형문제: 지문과 유형은 그대로 두고 문항 수를 줄인다. 유형별 개수는 부탁한 비율대로 줄인다(어느 유형도 부탁한 것보다 늘지 않는다).
    rest 는 줄인 것을 만든 뒤 남는 부탁이다(충전한 뒤 이어서 만들 때 쓴다). 남는 것을 한 번의 부탁으로 적을 수 없으면 None.
    변형문제의 rest: 유형마다 부탁한 수에서 줄여 만든 수를 뺀 것. 지문마다 한 문항씩도 못 채운 부탁이면 줄인 구성이 쓰지 않은 지문만 남긴다."""
    keep = {k: a[k] for k in ("difficulty", "level", "folder", "_difficulties") if a.get(k)}
    base = {"kind": out["kind"], "refs": out["refs"], **keep, **({"_from_setup": setup_stamp(out["setup_basis"])} if out.get("setup_basis") else {})}
    if out["kind"] == "workbook":
        sections = [t["section"] for t in out["types"]]
        can = balance // RATE["workbook"]
        if can < 1:
            return None
        s = min(len(sections), can)
        p = min(len(passages), can // s)
        args = {**base, "refs": out["refs"][:p], "types": sections[:s], "_seed": out["_seed"]}
        rest = {**base, "refs": out["refs"][p:], "types": sections} if s == len(sections) and p < len(passages) else None
        return {"args": args, "rest": rest}
    asked = {t["type_id"]: int(t["count"]) for t in out["types"]}
    for count in range(out["total"] - 1, 0, -1):      # 문항 수를 하나씩 줄여 가며 잔액에 드는 가장 큰 수를 찾는다(지문마다 단가가 다르고, 가진 원본은 차감이 없다)
        where = slot_passages(len(passages), count, out["_seed"])      # 차감은 어느 지문에서 몇 문항이 나오는지만으로 정해진다. split() 을 다 돌리면 문항이 많을 때 수십 초가 걸린다
        if _cost(_variant_charges(passages, [(p, None) for p in where], owned)) > balance:
            continue
        made = {i: n for i, n in _shrink(asked, count).items() if n}
        left = {i: asked[i] - made.get(i, 0) for i in asked if asked[i] > made.get(i, 0)}
        unused = [r for i, r in enumerate(out["refs"]) if i not in set(where)]
        rest_refs = unused if sum(left.values()) <= len(unused) else out["refs"]
        return {"args": {**base, "types": [{"type_id": i, "count": n} for i, n in made.items()], "_seed": out["_seed"]},
                "rest": {**base, "refs": rest_refs, "types": [{"type_id": i, "count": n} for i, n in left.items()]}}
    return None


def _shrink(counts: dict, n: int) -> dict:
    """유형별 개수를 같은 비율로 줄여 합이 n 이 되게 한다. 어느 유형도 원래보다 늘지 않는다(남는 몫은 떼인 것이 큰 유형부터 하나씩)."""
    total = sum(counts.values())
    out = {k: v * n // total for k, v in counts.items()}
    order = sorted(counts, key=lambda k: -(counts[k] * n % total))      # 같은 몫이면 앞 유형부터(sorted 는 순서를 지킨다)
    for k in order[: n - sum(out.values())]:
        out[k] += 1
    return out


def _cut_text(asked: dict, got: dict) -> str:
    """줄인 구성이 원래 부탁과 어떻게 다른지 한 줄로(확인 카드의 '줄인 곳')."""
    kind, parts = got["kind"], []
    if kind == "workbook":
        if len(got["passages"]) < asked["passages"]:
            parts.append(f"지문 {asked['passages']}개 가운데 {len(got['passages'])}개만")
        if len(got["types"]) < asked["types"]:
            parts.append(f"유형 {asked['types']}가지 가운데 {len(got['types'])}가지만")
    else:
        parts.append(f"{asked['total']}문항 가운데 {got['total']}문항만")
        if len(got["types"]) < asked["types"]:
            parts.append(f"유형 {asked['types']}가지 가운데 {len(got['types'])}가지만")
    return "\n".join(parts)


def short(e: Refused, can_charge: bool, pending: str | None = None) -> dict:
    """크레딧이 모자라 거절된 부탁(e 는 plan() 의 거절)을 받아, 지금 잔액으로 만들 수 있는 구성의 계획을 돌려준다. 이 계획이 확인 카드가 된다.
    선생님이 그 카드의 '만들기'를 눌러야 만들어지고, 크레딧도 그때 차감된다. 만들 수 있는 것이 하나도 없으면 충전만 권하는 거절을 낸다.
    can_charge: 이 앱에서 충전할 수 있는가(app/credits.py). 아니면 뚝딱 웹을 안내한다.
    pending: 충전 뒤에 이어 주려고 적어 둔 원래 부탁의 표(credits.remember 가 준다). 충전한 뒤 이 카드를 찾아 닫거나, 이미 만들었으면 남은 것만 잇는 데 쓴다."""
    x = e.extra
    needed, balance, asked = int(x["needed"]), int(x["balance"]), x["asked"]
    lack = {"needed": needed, "balance": balance, "short": needed - balance, "charge": can_charge,
            "asked": f"{KIND_LABEL[x['kind']]} {asked['total']}{UNIT[x['kind']]}"}
    how = "아래 카드의 '크레딧 충전'으로 바로 충전할 수 있다" if can_charge else "충전은 PC 의 뚝딱 웹에서 할 수 있다(이 앱에서는 아직 충전하지 못한다)"
    head = f"{lack['asked']}에는 {needed:,}크레딧이 필요한데 지금 잔액은 {balance:,}크레딧이라 {needed - balance:,}크레딧이 모자라요."
    fit = x.get("fit")
    planned = None
    if fit:
        try:
            planned = plan(fit["args"])
        except Refused as again:
            if "needed" not in again.extra:      # 뚝딱이 답하지 않거나 로그인이 끝났다. "만들 수 있는 자료가 없어요"라고 하면 틀린 말이 된다: 그 까닭 그대로 알린다
                raise
            planned = None      # 그 사이 잔액이 더 줄었다. 줄인 구성을 권하지 않는다
    if not planned:
        tail = "아래 카드에서 충전하시면 바로 이어서 준비할게요." if can_charge else "충전은 PC 의 뚝딱 웹에서 하실 수 있어요. 채우신 뒤에 다시 말씀해 주세요."
        told = f"{head} 지금 잔액으로는 만들 수 있는 자료가 없어요. {tail}"
        raise Refused(
            f"크레딧이 모자라다. 필요한 크레딧은 {needed}, 지금 잔액은 {balance}이다({needed - balance} 부족). 지금 잔액으로는 줄여서 만들 수 있는 것도 없다. "
            f"아무것도 만들지 않았고 차감된 것도 없다. {how}. 답에서는 이 문장을 그대로 말하고 더 설명하지 않는다: \"{told}\"",
            ui_summary="크레딧이 모자라요", ui_card={"kind": "credit_short", **lack, "none": True}, needed=needed, balance=balance, say=told)
    unit = UNIT[planned["kind"]]
    made = (f"지문 {len(planned['passages'])}개에 유형 {len(planned['types'])}가지로 워크북 {planned['total']}{unit}" if planned["kind"] == "workbook"
            else f"변형문제 {planned['total']}{unit}")
    eul = "를" if planned["kind"] == "workbook" else "을"      # 워크북 2개'를', 변형문제 6문항'을'
    credit = f"({planned['credits']:,}크레딧){eul}" if planned["credits"] else f"{eul} 크레딧 없이"      # 가진 원본으로만 만드는 구성이면 차감이 없다
    whole = f"{asked['total']}{UNIT[x['kind']]}를 다 만드시려면" if x["kind"] == "workbook" else f"{asked['total']}{UNIT[x['kind']]}을 다 만드시려면"
    tail = f"{whole} 크레딧을 충전해 주세요." if can_charge else f"{whole} PC 의 뚝딱 웹에서 크레딧을 채워 주세요."
    planned["_fit"] = {**lack, "cut": _cut_text(asked, planned), "rest": fit["rest"], "pending": pending,
                       "say": f"{head} 지금 잔액으로는 {made}{credit} 만들 수 있어요. 아래 카드에 그렇게 줄여 뒀어요. {tail}"}
    return planned


SHORT = {"빈칸 추론": "빈칸", "글의 순서": "순서", "문장 삽입": "삽입", "글의 주제": "주제", "글의 제목": "제목", "글의 목적": "목적", "글의 요지": "요지",
         "필자 주장": "주장", "무관한 문장": "무관한 문장", "요약문 완성": "요약", "지칭 추론": "지칭", "심경·분위기": "심경"}


def _short_names(types: list[dict]) -> list[str]:
    """확인 카드에 적는 유형 이름. 대분류는 짧게 줄이되('빈칸 추론' → '빈칸') 갈래는 그대로 둔다('빈칸 › 문장').
    갈래에 따라 다른 문제가 나오므로, 무엇을 만드는지 카드만 보고 알 수 있어야 한다."""
    out = []
    for t in types:
        c = TYPES[t["type_id"]]["category"] if "type_id" in t else None
        out.append(t["label"].replace(c, SHORT[c], 1) if c in SHORT and t["label"].startswith(c) else t["label"])
    return out


def _pack(names: list[str], width: int = 22) -> list[str]:
    """이름들을 휴대폰 카드 한 줄 너비에 맞춰 여러 줄로 나눈다."""
    lines: list[str] = []
    for n in names:
        if lines and len(lines[-1]) + len(n) + 3 <= width:
            lines[-1] += f" · {n}"
        else:
            lines.append(n)
    return lines


def rows_of(a: dict) -> list[list[str]]:
    """확인 카드의 줄. 모두 plan() 이 계산한 값이다."""
    kind = a.get("kind", "variant")
    types = a.get("types") or []
    names = [f"{n} {t['count']}" for n, t in zip(_short_names(types), types)]
    lines = _pack(names)
    credit = "0 (크레딧이 차감되지 않는 계정이에요)" if a.get("exempt") else f"{a.get('credits', 0):,} (남는 크레딧 {a.get('balance_after', 0):,})"
    from_setup = lambda key: f"\n{SETUP_SOURCE}" if a.get(key) == SETUP_SOURCE else ""      # noqa: E731  (기출로 정해 둔 값이면 그렇다고 적는다)
    out = [["자료", f"{KIND_LABEL[kind]} {a.get('total')}{UNIT[kind]}"], ["범위", a.get("scope", "")], ["유형", "\n".join(lines) + from_setup("types_guessed")]]
    if a.get("_fit"):      # 크레딧이 모자라 줄인 구성이다. 원래 부탁과 어디가 다른지 적는다
        out.insert(1, ["줄인 곳", a["_fit"]["cut"]])
    if kind == "variant":
        out.append(["난이도", " · ".join(a.get("difficulties") or [a.get("difficulty", "")]) + from_setup("difficulty_guessed")])
        if (a.get("setup_basis") or {}).get("line"):      # 기출로 정해 둔 값은 무엇을 보고 정한 것인지 한 줄로 밝힌다
            out.append(["근거", a["setup_basis"]["line"]])
        lv = a.get("level") or "V5"
        out.append(["지문", {"V1": "그대로", "V2": "그대로"}.get(lv, "조금 바꿔 쓰기" if lv == "V3" else "바꿔 쓰기") + f" ({lv})"])
    if a.get("skipped"):      # 고른 범위 가운데 쓰지 못한 지문이 있으면 카드에서 알 수 있어야 한다
        out.append(["빠진 지문", f"{len(a['skipped'])}개 ({', '.join(dict.fromkeys(s['reason'] for s in a['skipped']))})"])
    if not (a.get("folder") or {}).get("pending"):      # 폴더가 아직 없는 선생님께는 넣을 곳을 묻지도 적지도 않는다(만드는 동안 여쭤본다)
        out.append(["넣을 곳", (a.get("folder") or {}).get("label", "")])
    out.append(["크레딧", credit])
    return out


def brief_of(a: dict) -> str:
    """확인 카드를 띄운 뒤 모델에게 알려 주는 것: 서버가 무엇을 어떤 근거로 채웠는지. 모델은 이것으로 '무엇으로 짐작했는지'를 한 문장으로 말한다."""
    parts = ["넣을 곳은 아직 정하지 않았다(학교·학년 폴더가 없는 선생님이다. 지금 학교나 학년을 묻지 않는다. '만들기'를 누르면 바로 만들기 시작하고, "
             "만드는 동안 앱이 대화에서 학교와 학년을 여쭤본다. 며칠 안에 이미 여쭤봤으면 다시 묻지 않으니, 앱이 물어볼 거라고 약속하지 않는다)" if a["folder"].get("pending") else f"넣을 곳은 {a['folder']['label']}"]
    if a.get("types_guessed"):
        parts.append(f"유형은 {a['types_guessed']}")
    if a.get("difficulty_guessed"):
        parts.append(f"난이도는 {a['difficulty_guessed']}({' · '.join(a.get('difficulties') or [a['difficulty']])})")
    if a.get("count_guessed"):
        parts.append(f"문항 수는 {a['count_guessed']}({a['total']}{UNIT[a['kind']]})")
    setup = SETUP_SOURCE in (a.get("types_guessed"), a.get("difficulty_guessed"))
    if a.get("_fit"):      # 부탁한 대로는 크레딧이 모자라서, 서버가 지금 잔액에 맞게 줄인 구성으로 카드를 띄웠다
        f = a["_fit"]
        return (f"부탁한 대로는 크레딧이 모자라서 만들 수 없다(필요 {f['needed']}, 잔액 {f['balance']}, {f['short']} 부족). 그래서 서버가 지금 잔액으로 만들 수 있는 구성으로 줄여 "
                f"확인 카드를 띄웠다(줄인 곳: {f['cut'].replace(chr(10), ', ')}). 아직 아무것도 만들지 않았고 차감된 것도 없다. 숫자와 구성은 서버가 계산한 이대로이니 바꾸거나 다른 구성을 지어내지 않는다. "
                f"답에서는 이 문장을 그대로 말하고 더 설명하지 않는다: \"{f['say']}\"")
    return ("서버가 채운 것: " + ", ".join(parts) + ". 사용자가 말하지 않은 것을 이렇게 잡았다고 한 문장으로 알린다."
            + (" 지난번 기출로 정해 둔 세팅대로 잡았다고 말한다(예: \"지난번 기출로 정해 둔 세팅대로 잡았어요. 바꿀 곳이 없으면 바로 만들게요.\")." if setup else "")
            + _basis_brief(a.get("setup_basis") if setup else None))


def _basis_brief(b: dict | None) -> str:
    """기출로 정해 둔 세팅을 썼을 때 모델에게 알려 주는 근거. 답에서 근거를 함께 밝히게 한다."""
    if not b or not b.get("basis"):
        return ""
    said = f" 그 세팅의 근거는 '{b['basis']}'이다. 답에서 이 근거를 숫자 그대로 함께 밝힌다(예: \"{b['basis']}으로 정해 둔 세팅이에요.\")."
    if b.get("edited"):
        said += " 선생님이 고쳐 둔 값이 들어 있다는 것도 안다."
    if b.get("weak"):
        said += (" 이 세팅은 근거가 적다(그 기출에 나온 유형이 모두 한두 문항뿐이라 어느 유형이 이 학교의 습관인지 가리기 이르다). "
                 "근거가 적다는 것을 한마디로 알리고, 기출을 한 부 더 올려 주시면 합쳐서 다시 본다고 덧붙인다.")
    return said


def ask_of(a: dict) -> str:
    if a.get("_fit"):
        return f"{a.get('credits', 0):,}크레딧으로 줄여서 만들까요?" if a.get("credits") else "줄여서 만들까요?"
    return "크레딧 없이 만들까요?" if a.get("exempt") or not a.get("credits") else f"{a.get('credits', 0):,}크레딧으로 만들까요?"


def note_of(a: dict | None = None) -> str:
    return "못 만든 문항은 끝난 뒤 자동으로 환불돼요."


def lack_of(a: dict) -> dict | None:
    """확인 카드 위에 붙는 부족 안내(필요한 크레딧, 잔액, 충전). 크레딧이 모자라 줄인 구성의 카드에만 있다."""
    f = a.get("_fit")
    return {"kind": "credit_short", **{k: f[k] for k in ("needed", "balance", "short", "charge", "asked")}} if f else None


# ---------------------------------------------------------------- 접수 (확인 카드의 버튼을 누른 뒤에만 불린다)

def _variant_items(a: dict, passages: list[dict]) -> list[dict]:
    """뚝딱 웹이 보내는 것과 같은 모양의 문항 목록(backgroundGeneration.ts 의 buildVariantItems)."""
    rnd = random.Random(a["_seed"])
    seeds: set[int] = set()
    items = []
    mixed = [d for d in (a.get("difficulties") or []) if d in ("상", "중", "하")]      # 기출로 정해 둔 세팅에 난이도가 둘 켜져 있을 때: 문항에 번갈아 준다
    for pi, type_id in a["slots"]:
        p, t = passages[pi], TYPES[int(type_id)]
        difficulty = mixed[len(items) % len(mixed)] if mixed else a["difficulty"]
        level = a["level"]
        seed = rnd.randrange(1, 2**31 - 1)
        while seed in seeds:
            seed = rnd.randrange(1, 2**31 - 1)
        seeds.add(seed)
        item: dict[str, Any] = {
            "passage": p["text"], "source_kind": {"mock": "mock_exam", "supplementary": "supplementary", "external": "external"}[p["kind"]],
            "l1": t["l1"], "l2": t["l2"], **({"axes": t["axes"]} if t.get("axes") else {}),
            "question_type_id": t["type_id"], "grade": a["grade"],
            # 선지를 새로 쓰지 않는 유형(어법·순서·삽입·서술형 등)은 지문을 그대로 두는 수준(V1·V2)에서 난이도를 '중'으로 고정한다.
            "difficulty": "중" if t["fixed_choice"] and level in ("V1", "V2") else difficulty,
            "variation_step": level, "seed": seed, "sequence_index": len(items),
            "transform_type": "original" if level in ("V1", "V2") else "partial" if level == "V3" else "full",
        }
        if p["kind"] == "mock":
            item["original_question_id"] = p["original_question_id"]
        elif p["kind"] == "supplementary":
            item["supplementary_passage_id"] = p["supplementary_passage_id"]
        item["source"] = p["source"]
        items.append(item)
    return items


def _workbook_request(a: dict, passages: list[dict]) -> tuple[list[dict], dict, list[str]]:
    items = []
    for pi, section in a["slots"]:
        p = passages[pi]
        item: dict[str, Any] = {"section_type": section, "variant_id": WORKBOOK[section][0], "source_passage": p["workbook_text"],
                                "source_title": p["label"] + (" 문제" if p["kind"] == "mock" else ""),
                                "source_kind": {"mock": "mock_exam", "supplementary": "supplementary", "external": "external"}[p["kind"]],
                                "difficulty": "mid", "sequence_index": len(items)}
        if p["kind"] == "mock":
            item.update(question_number=p["numbers"][0], source_exam_id=p["exam_id"], source_question_numbers=p["numbers"], grade=p["exam"]["grade"])
        items.append(item)
    source: dict[str, Any] = {}
    exams: dict[tuple, dict] = {}
    for p in passages:
        if p["kind"] == "mock":
            e = p["exam"]
            exams.setdefault((e["grade"], e["year"], e["month"]), {**e, "question_numbers": []})["question_numbers"] += p["numbers"]
    if exams:
        source["exam_scopes"] = list(exams.values())
    sup = [p for p in passages if p["kind"] == "supplementary"]
    if sup:
        source["supplementary"] = {"material_id": sup[0].get("material_id"), "lesson_ids": sorted({p["lesson_id"] for p in sup if p.get("lesson_id")}),
                                   "passage_ids": [p["supplementary_passage_id"] for p in sup]}
    ext: dict[str, dict] = {}
    for p in passages:
        if p["kind"] == "external":
            ext.setdefault(p["source_id"], {"source_id": p["source_id"], "source_name": p["source_name"], "passage_indices": []})["passage_indices"].append(p["passage_index"])
    if ext:
        source["external_sources"] = list(ext.values())
    return items, source, list(dict.fromkeys(s for _, s in a["slots"]))


def _task_name(project_id: str, kind: str) -> str:
    """뚝딱 웹과 같은 이름 규칙: 그 폴더의 첫 자료면 '변형 문제', 아니면 '변형 문제 3'."""
    existing = tukddak.sheets([project_id], limit=200)
    if kind == "workbook":
        n = sum(1 for s in existing if s.get("type") == "workbook")
        return "워크북" if n == 0 else f"워크북 {n + 1}"
    n = sum(1 for s in existing if s.get("type") != "workbook")
    return "변형 문제" if n == 0 else f"변형 문제 {n + 1}"


def submit(ctx: gateway.Ctx, a: dict) -> dict:
    """승인된 계획을 뚝딱에 접수하고, 진행을 지켜보는 작업 카드를 만든다."""
    kind = a["kind"]
    try:
        passages = resolve(a["refs"])
        if [p["ref"] for p in passages] != a["refs"]:
            return {"status": "error", "message": "확인 카드를 띄운 뒤에 뚝딱의 재료가 바뀌었다. 아무것도 만들지 않았고 차감된 것도 없다. 같은 부탁을 다시 받아 새 확인 카드를 띄운다.",
                    "user_message": "확인 카드를 띄운 뒤에 뚝딱의 지문이 바뀌어서 시작하지 못했어요. 차감된 크레딧은 없어요. 한 번 더 말씀해 주시면 다시 준비할게요."}
        bal = tukddak.balance()
        if a.get("exempt") and not bal["exempt"]:      # 카드에는 크레딧 없이 만든다고 적혀 있는데, 그 사이 차감되는 계정이 됐다. 카드와 다른 값으로 차감하지 않는다
            return {"status": "error", "message": "확인 카드를 띄운 뒤에 크레딧 조건이 바뀌었다(이제 크레딧이 차감된다). 아무것도 만들지 않았고 차감된 것도 없다. 같은 부탁을 다시 받아 새 확인 카드를 띄운다.",
                    "user_message": "확인 카드를 띄운 뒤에 크레딧 조건이 바뀌어서 시작하지 못했어요. 차감된 크레딧은 없어요. 한 번 더 말씀해 주시면 다시 준비할게요."}
        if not bal["exempt"] and bal["balance"] < a["credits"]:
            return {"status": "error", "message": f"확인 카드를 띄운 뒤에 잔액이 줄어 크레딧이 모자라다(필요 {a['credits']}, 잔액 {bal['balance']}). 아무것도 만들지 않았고 차감된 것도 없다.",
                    "user_message": f"확인 카드를 띄운 뒤에 잔액이 줄어서 시작하지 못했어요. 필요한 크레딧은 {a['credits']:,}, 지금 잔액은 {bal['balance']:,}이에요. 차감된 크레딧은 없어요."}
        asked_now = False
        if not a["folder"].get("project_id"):      # 학교·학년 폴더가 없는 선생님: 임시 자리를 하나 두고(있으면 그것을 쓰고) 거기에 만든다
            fs = folders()
            if fs:                                  # 확인 카드를 띄운 뒤에 폴더가 생겼다. 그 폴더에 넣는다
                a["folder"] = {k: fs[0][k] for k in ("key", "label", "project_id")}
            else:
                with _temp_lock():
                    temp = temp_projects()
                    a["folder"]["project_id"] = (temp[0] if temp else tukddak.create_project(TEMP_TITLE))["id"]
                asked_now = True
        name = _task_name(a["folder"]["project_id"], kind)
        since = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(time.time() - 5))
        try:
            if kind == "variant":
                res = tukddak.start_variant(a["folder"]["project_id"], name, _variant_items(a, passages))
            else:
                items, source, sections = _workbook_request(a, passages)
                res = tukddak.start_workbook(a["folder"]["project_id"], name, items, source, sections)
        except TukddakError as e:
            if e.code != "NO_REPLY" and e.status < 500:
                raise
            # 요청은 나갔는데 답을 받지 못했거나 뚝딱이 오류로 답했다. 접수가 됐을 수도(크레딧이 나갔을 수도) 있으니, 됐는지부터 확인한다.
            res = _after_no_reply(a, name, since, bal)
            if "job_id" not in res:
                return res
    except (NotConnected, LoginExpired, TukddakError) as e:
        return {"status": "error", "message": explain(e), "user_message": tell(e)}
    t = db.one(
        """insert into tasks (user_id, thread_id, title, kind, input, status, progress, steps) values (:u,:th,:ti,'generation',cast(:i as jsonb),'running',2,cast(:s as jsonb))
           returning id, title""",
        u=db.uid(), th=ctx.thread_id, ti=a["title"],
        i={"kind": kind, "job_id": res["job_id"], "project_id": a["folder"]["project_id"], "folder": a["folder"]["label"], "sheet_name": name,
           "total": int(res.get("total_count") or a["total"]), "credits": a["credits"], "unit": UNIT[kind]},
        s=db.jsonb([{"at": db.now_kst().strftime("%H:%M:%S"), "text": "뚝딱에 맡겼어요"}]),
    )
    # 진행을 지켜보는 워크플로는 승인 워크플로가 이 결과를 받은 뒤에 띄운다(워크플로의 단계 안에서는 다른 워크플로를 시작할 수 없다).
    return {"status": "ok", "task_id": t["id"], "job_id": res["job_id"], "watch_generation": t["id"], **({"ask_school": True} if asked_now else {}),
            "message": f"뚝딱에 접수했다. {a['total']}{UNIT[kind]}을 만들기 시작했고 보통 3~5분 걸린다. 진행 상황은 카드에 보이고, 끝나면 결과가 이 대화에 남는다."}


ASK_SCHOOL = ("만드는 동안 하나만 여쭤볼게요. 어느 학교 몇 학년 수업에 쓰실 자료예요?\n\n"
              "뚝딱은 문제지를 학교·학년별 폴더에 모아 두거든요. 알려 주시면 폴더를 만들어서 이 문제지를 넣어 둘게요. "
              "다음부터는 그 학교에 맞춰 먼저 준비해 드릴 수 있어요. 지금 정하기 어려우시면 나중에 말씀해 주셔도 돼요.")


ASK_AGAIN_SEC = 3 * 86400      # 답을 듣지 못했으면 이만큼 지나 다음에 만들 때 한 번 더 여쭤본다


def school_question_due() -> bool:
    """지금 학교와 학년을 여쭤봐도 되는가: 아직 한 번도 안 여쭤봤거나, 답을 못 들은 채 며칠이 지났다."""
    v = db.ukv_get("tukddak:school_asked")
    if not v:
        return True
    if not isinstance(v, dict):      # (예전 값: 여쭤본 시각만 적혀 있다)
        return False
    return not v.get("done") and time.time() - float(v.get("at") or 0) > ASK_AGAIN_SEC


_temp_locks: dict[str, threading.Lock] = {}
_temp_guard = threading.Lock()


def _temp_lock() -> threading.Lock:
    """임시 자리를 찾고 만드는 일은 선생님마다 한 번에 하나씩(거의 동시에 누른 두 승인이 임시 자리를 둘 만들지 않게)."""
    with _temp_guard:
        return _temp_locks.setdefault(db.uid(), threading.Lock())


def ask_school(thread_id: int | None) -> bool:
    """만들기 시작한 뒤, 기다리는 동안 학교와 학년을 한 번만 여쭤본다(왜 묻는지와 함께). 여쭤봤으면 True."""
    if not thread_id or not school_question_due():
        return False
    if db.one("select 1 as x from messages where thread_id=:t and role='assistant' and meta->>'kind'='ask_school' limit 1", t=thread_id):
        return False      # 이 대화에서는 이미 여쭤봤다(단계가 다시 돌아도 두 번 적지 않는다)
    db.q("insert into messages (thread_id, role, content, meta, created_at) values (:t,'assistant',:c,cast(:m as jsonb),:n)", t=thread_id, c=ASK_SCHOOL,
         m={"kind": "ask_school"}, n=db.now())
    db.q("update threads set updated_at=:n where id=:t", n=db.now(), t=thread_id)
    db.ukv_set("tukddak:school_asked", {"at": time.time(), "done": False})      # 글을 적은 뒤에 표시한다(표시만 남고 글이 없는 일이 없게)
    return True


def _full_school_name(name: str) -> str:
    """'한빛고', '한빛여고' 처럼 줄여 말한 이름을 정식 이름으로 편다. 이미 '학교'로 끝나면 그대로 둔다."""
    if name.endswith("학교"):
        return name
    for short, full in (("여고", "여자고등학교"), ("외고", "외국어고등학교"), ("과고", "과학고등학교"), ("고", "고등학교")):
        if name.endswith(short):
            return name[: -len(short)] + full
    return name


def resolve_school(a: dict) -> dict:
    """선생님이 말한 학교와 학년을 뚝딱의 학교 목록에서 찾는다(읽기만). status: ok(school, school_id, grade) | choose(candidates) | not_found | error."""
    name = re.sub(r"\s+", " ", str(a.get("school") or "")).strip()
    try:
        grade = int(str(a.get("grade") or "").strip().lstrip("고").rstrip("학년") or 0)
    except ValueError:
        grade = 0
    if not name or grade not in (1, 2, 3):
        return {"status": "error", "message": "학교 이름과 학년(1, 2, 3)이 모두 있어야 한다. 빠진 것만 사용자에게 한 번 여쭤본다."}
    full = _full_school_name(name)
    try:
        exact = tukddak.schools(full, exact=True)      # 정식 이름이 목록에 그대로 있으면 그 학교다(이름이 비슷한 학교가 많아도)
        if exact:
            return {"status": "ok", "school": exact[0]["name"], "school_id": exact[0]["id"], "grade": grade}
        if a.get("as_typed"):                          # 목록에 없어도 선생님이 말한 이름 그대로 등록하기로 했다
            return {"status": "ok", "school": full, "school_id": None, "grade": grade}
        found = tukddak.schools(name)
    except (NotConnected, LoginExpired, TukddakError) as e:
        return {"status": "error", "message": explain(e), "user_message": tell(e)}
    if len(found) == 1 and not name.endswith("학교"):      # 줄여 말한 이름에 맞는 학교가 하나뿐이면 그 학교다. 정식 이름을 말했는데 없으면 비슷한 학교로 넘겨짚지 않는다
        return {"status": "ok", "school": found[0]["name"], "school_id": found[0]["id"], "grade": grade}
    if found:
        return {"status": "choose", "candidates": [s["name"] for s in found[:8]],
                "message": "그 이름 그대로인 학교는 뚝딱의 학교 목록에 없고, 비슷한 학교가 있다. 아직 아무것도 등록하지 않았다. 후보를 보여 주고 어느 학교인지 한 번 여쭤본 뒤, "
                           "고른 정식 이름으로 다시 부른다. 후보에 없다고 하시면 as_typed=true 로 말씀하신 이름 그대로 등록한다."}
    return {"status": "not_found", "message": "뚝딱의 학교 목록에서 찾지 못했다. 아직 아무것도 등록하지 않았다. 학교의 정식 이름을 한 번 여쭤본다(예: ○○고등학교). "
                                              "그래도 목록에 없다고 하시면 as_typed=true 로 말씀하신 이름 그대로 등록한다."}


def set_school(a: dict) -> dict:
    """선생님이 알려 준 학교와 학년으로 폴더를 등록한다. 임시 자리에 만들어 둔 자료가 있으면 그 폴더에 넣는다.
    a 에 school_id 가 있으면 이미 찾은 학교다(도구가 부르기 전에 resolve_school 로 찾아 둔다)."""
    if "school_id" not in a:
        r = resolve_school(a)
        if r["status"] != "ok":
            return r
        a = r
    school, school_id, grade = a["school"], a["school_id"], int(a["grade"])
    label, title = f"{school} {grade}학년", f"{school} {grade}학년 대비"
    placed: list[str] = []
    try:
        with _temp_lock():
            temp = temp_projects()
            sheets = tukddak.rows("worksheet_sheets", select="id", project_id=f"in.({','.join(p['id'] for p in temp)})", deleted_at="is.null") if temp else []
            for p in temp:
                tukddak.place_project(p["id"], title, school, school_id, str(grade))
                placed.append(p["id"])
                # 이미 만들었거나 만들고 있는 자료의 카드에도 넣은 곳이 보이게 한다(자리 하나를 옮길 때마다 바로 적는다)
                db.q("""update tasks set input = jsonb_set(input, '{folder}', to_jsonb(cast(:l as text))),
                          outcome = case when outcome is null then null else jsonb_set(outcome, '{folder}', to_jsonb(cast(:l as text))) end
                        where user_id=:u and kind='generation' and input->>'project_id' = :pid""", l=label, u=db.uid(), pid=p["id"])
            existed = any(f["key"] == f"{school}_{grade}" for f in folders()) if not temp else False
            if not temp and not existed:
                tukddak.create_project(title, school, school_id, str(grade))
    except (NotConnected, LoginExpired, TukddakError) as e:      # 폴더만 등록하지 못했다. 만들고 있는 자료와 크레딧에는 영향이 없다
        return {"status": "error", "message": f"폴더를 등록하지 못했다({type(e).__name__}: {e}). 만들고 있거나 만들어 둔 자료는 그대로이고 크레딧과도 무관하다. "
                                              "사용자에게 폴더 등록만 잠시 뒤에 다시 해 보겠다고 말한다. 자료를 못 만들었다고 말하지 않는다."}
    making = db.one("select count(*) as n from tasks where user_id=:u and kind='generation' and status in ('queued','running') and input->>'project_id' = any(:ids)",
                    u=db.uid(), ids=placed)["n"] if placed else 0
    moved = len(sheets) + making      # 그 자리에 있던 문제지와, 지금 그 자리에서 만들고 있는 것
    db.ukv_set("tukddak:school_asked", {"at": time.time(), "done": True})
    return {"status": "ok", "folder": label, "moved_sheets_of": moved, "already_existed": existed,
            "message": (f"{label} 폴더를 뚝딱에 등록했고, 임시 자리에 있던 자료(만들고 있는 것 포함 {moved}개)를 그 폴더에 넣었다." if placed and moved else
                        f"{label} 폴더는 이미 있다. 새로 만든 것은 없다." if existed else f"{label} 폴더를 뚝딱에 등록했다.")
                       + " 사용자에게 한두 문장으로 알린다. 다음부터는 이 폴더에 넣는다."}


def _after_no_reply(a: dict, name: str, since: str, before: dict) -> dict:
    """접수 요청의 답을 받지 못했을 때: 뚝딱에 그 작업이 생겼으면 이어서 지켜보고, 없고 잔액도 그대로면 차감이 없었다고 말한다.
    어느 쪽인지 가릴 수 없으면 '알 수 없다'고 말한다. 차감이 없었다고 지어내면 다시 부탁해 두 번 만들고 두 번 차감될 수 있다."""
    unsure = {"status": "uncertain",
              "message": "뚝딱의 답을 받지 못해 접수됐는지 알 수 없다. 크레딧이 차감됐을 수 있다. 다시 만들기 전에 뚝딱의 진행 중인 작업과 크레딧 내역을 확인해 달라고 한다.",
              "user_message": "뚝딱의 답을 받지 못해서 접수됐는지 알 수 없어요. 크레딧이 차감됐을 수 있으니, 다시 부탁하시기 전에 뚝딱의 진행 중인 작업과 크레딧 내역을 먼저 확인해 주세요."}
    task_type = "VARIATION_VARIANT" if a["kind"] == "variant" else "WORKBOOK"
    try:
        for wait in (0, 3, 6):
            time.sleep(wait)
            found = tukddak.recent_task(task_type, name, a["total"], since)
            if found:
                return {"job_id": found["id"], "total_count": found["total_count"]}
        after = tukddak.balance()
    except Exception:  # noqa: BLE001
        return unsure
    if before["exempt"] or after["balance"] < before["balance"]:      # 작업은 안 보이는데 잔액이 줄었거나(면제 계정이면 잔액으로 가릴 수 없다) → 모른다
        return unsure
    e = TukddakError("UNREACHABLE", "뚝딱 서버가 답하지 않았어요", 503)
    return {"status": "error", "message": explain(e) + " (접수된 작업이 없고 잔액도 그대로인 것을 확인했다.)", "user_message": tell(e)}


# ---------------------------------------------------------------- 진행 지켜보기와 결과

def poll(task_id: int) -> dict:
    """뚝딱의 작업 기록을 한 번 읽어 진행 카드를 고친다. 끝났으면 {"done": True, ...}."""
    row = db.one("select input, status, steps, updated_at from tasks where id=:i and user_id=:u", i=task_id, u=db.uid())
    if not row:
        return {"done": True, "gone": True}
    inp = row["input"]
    if inp.get("kind") == "mock":      # 동형모의고사는 지켜보는 곳과 뒤처리가 다르다(app/mockexam.py)
        from . import mockexam
        return mockexam.poll(task_id, row)
    remote = tukddak.task(inp["job_id"])
    if not remote:      # 한 번 안 보였다고 없는 것으로 치지 않는다. 연달아 안 보일 때만 닫는다
        misses = int(inp.get("missing_reads") or 0) + 1
        db.q("update tasks set input = input || cast(:x as jsonb) where id=:i", x={"missing_reads": misses}, i=task_id)
        return {"done": True, "status": "error", "remote": None} if misses >= MISSING_READS else {"done": False}
    if inp.get("missing_reads"):
        db.q("update tasks set input = input || cast(:x as jsonb) where id=:i", x={"missing_reads": 0}, i=task_id)
    total = int(remote.get("total_count") or inp["total"])
    finished = int(remote.get("completed_count") or 0) + int(remote.get("failed_count") or 0)
    text = f"{total}{inp['unit']} 중 {finished}{inp['unit']}"
    if remote["status"] == "finalizing":
        text = "문제지로 묶는 중"
    last = (row["steps"] or [{}])[-1].get("text")
    if text != last and remote["status"] in ("loading", "finalizing"):
        steps = (row["steps"] or []) + [{"at": db.now_kst().strftime("%H:%M:%S"), "text": text}]
        db.q("update tasks set progress=:p, steps=cast(:s as jsonb), updated_at=now() where id=:i",
             p=max(2, min(99, int(100 * finished / max(1, total)))), s=db.jsonb(steps[-40:]), i=task_id)
    if remote["status"] in ("done", "error"):
        return {"done": True, "status": remote["status"], "remote": remote}
    stalled = (db.one("select extract(epoch from now() - updated_at) as s from tasks where id=:i", i=task_id) or {}).get("s") or 0
    if float(stalled) > STALL_SEC and not inp.get("cancel_requested"):
        # 오래 멈춘 작업은 닫는다. 그때까지 만든 문항은 문제지로 남고 나머지는 환불된다.
        # 닫기가 받아들여진 뒤에만 적는다. 실패하면 다음 번에 다시 닫아 본다.
        if tukddak.cancel(inp["job_id"]).get("cancelled"):
            db.q("update tasks set input = input || cast(:x as jsonb) where id=:i", x={"cancel_requested": True, "stalled": True}, i=task_id)
    return {"done": False}


def request_cancel(task_id: int) -> bool:
    """그만하기: 뚝딱의 cancel-task 를 부른다. 결과(남은 문항, 환불)는 지켜보던 워크플로가 정리해 알린다."""
    row = db.one("select input from tasks where id=:i and user_id=:u and kind='generation' and status in ('queued','running')", i=task_id, u=db.uid())
    if not row:
        return False
    if row["input"].get("kind") == "mock":
        from . import mockexam
        return mockexam.request_cancel(task_id, row)
    try:
        if not tukddak.cancel(row["input"]["job_id"]).get("cancelled"):
            return False      # 이미 다 만들어 문제지로 묶는 중이다. 그만둔 것이 아니니 그대로 끝까지 간다
    except (NotConnected, LoginExpired, TukddakError):     # 뚝딱이 받아 주지 않았으면 그만둔 것으로 치지 않는다(계속 만들어지고 있다)
        return False
    db.q("update tasks set input = input || cast(:x as jsonb), steps = steps || cast(:s as jsonb) where id=:i", x={"cancel_requested": True},
         s=db.jsonb([{"at": db.now_kst().strftime("%H:%M:%S"), "text": "그만하는 중"}]), i=task_id)
    return True


def _money(job: dict, expect_refund: bool) -> dict:
    """원장에서 이 작업의 차감과 환불을 읽는다. 환불은 문제지가 완성된 조금 뒤에 적히므로 잠깐 기다려 본다."""
    ids = [c["charge_id"] for c in (job.get("metadata") or {}).get("charges") or [] if c.get("charge_id")]
    end = time.time() + (REFUND_WAIT_SEC if expect_refund else 0)
    while True:
        led = tukddak.ledger(ids)
        charged = -sum(float(r["amount"]) for r in led if r["type"] == "use")
        refunded = sum(float(r["amount"]) for r in led if r["type"] == "refund")
        if refunded > 0 or time.time() >= end or charged <= 0:
            return {"charged": int(round(charged)), "refunded": int(round(refunded)), "refund_seen": refunded > 0 or not expect_refund or charged <= 0}
        time.sleep(2)


def finish(task_id: int, remote: dict | None) -> dict:
    """끝난 작업의 결과를 숫자로 정리해 작업 카드에 적고, 대화에 결과 카드를 남긴다."""
    from . import workflows

    row = db.one("select thread_id, title, input from tasks where id=:i and user_id=:u", i=task_id, u=db.uid())
    inp = row["input"]
    if inp.get("kind") == "mock":
        from . import mockexam
        return mockexam.finish(task_id, row, remote)
    kind, unit, total = inp["kind"], inp["unit"], int(inp["total"])
    lost = not remote      # 뚝딱에서 이 작업의 기록을 찾지 못했다
    remote = remote or {}
    sheet_id = remote.get("target_id") if remote.get("status") in ("done", "error") else None
    items = tukddak.sheet_items(sheet_id, kind) if sheet_id else []
    if kind == "workbook":
        items = [x for x in items if x.get("generation_status") == "success"]
    made = len(items)
    review = itemcheck.safe_review(items, kind, task_id) if made else None      # 개수만 세지 않고 객관식 문항을 한 번 풀어 본다(이슈 #66 의 5번)
    cancelled = bool(inp.get("cancel_requested")) and made < total      # 다 만들어졌으면 그만둔 것이 아니다
    try:
        money = _money(remote, expect_refund=made < total) if remote else {"charged": int(inp.get("credits") or 0), "refunded": 0, "refund_seen": True}
    except Exception:  # noqa: BLE001  (원장을 못 읽어도 결과는 알린다. 차감은 확인 카드의 값으로, 환불은 뚝딱에서 확인하도록 말한다)
        money = {"charged": int(inp.get("credits") or 0), "refunded": 0, "refund_seen": made >= total}
    try:
        balance = tukddak.balance()["balance"]
    except Exception:  # noqa: BLE001
        balance = None
    try:
        reasons = tukddak.failure_reasons(inp["job_id"]) if made < total and not cancelled else []
    except Exception:  # noqa: BLE001
        reasons = []
    outcome = {"kind": kind, "unit": unit, "title": row["title"], "sheet_name": inp.get("sheet_name"), "folder": inp.get("folder"),
               "total": total, "made": made, "missing": total - made, "reasons": reasons, "cancelled": cancelled, "stalled": bool(inp.get("stalled")),
               **money, "net": money["charged"] - money["refunded"], "balance": balance, "sheet_id": sheet_id if made else None,
               "url": f"{settings.tukddak_web_url}/worksheet?project={inp['project_id']}&sheet={sheet_id}" if made and sheet_id else None,
               "first": view_items(items[:1], kind)[0] if items else None, **({"review": review} if review else {})}
    name = KIND_LABEL[kind]
    refund = (f"{money['refunded']:,}크레딧은 돌려드렸어요." if money["refunded"] else
              "환불은 조금 뒤에 뚝딱에 반영돼요." if not money["refund_seen"] else "")
    if lost:
        status = "failed"
        headline = ("뚝딱에서 이 작업의 기록을 찾지 못해 결과를 확인하지 못했어요. 크레딧이 차감됐을 수 있으니, 다시 부탁하시기 전에 뚝딱 자료함과 크레딧 내역을 확인해 주세요.")
    elif made == 0:
        status = "cancelled" if cancelled and not inp.get("stalled") else "failed"
        headline = (("그만뒀어요. 만들어진 것은 없고, " if status == "cancelled" else "이번에는 만들지 못했어요. ")
                    + (f"쓴 {money['charged']:,}크레딧은 모두 돌려드렸어요." if money["charged"] and money["refunded"] >= money["charged"] else refund or "차감된 크레딧은 없어요.")
                    + ("" if status == "cancelled" else " 잠시 뒤에 다시 부탁해 주세요."))
    elif cancelled:
        status = "cancelled"
        why = "오래 멈춰 있어서 여기서 닫았어요. " if inp.get("stalled") else "그만뒀어요. "
        headline = f"{why}그때까지 만든 {made}{unit}은 뚝딱에 남아 있" + (f"고, {refund}" if refund else "어요.")
    elif made < total:
        status = "done"
        headline = f"{name} {made}{unit} 완성했어요. {total - made}{unit}은 만들지 못했" + (f"고, {refund}" if refund else "어요.")
    else:
        status = "done"
        headline = f"{name} {made}{unit} 다 만들었어요."
    if made and itemcheck.headline(review, unit):
        headline += " " + itemcheck.headline(review, unit)
    outcome["headline"] = headline
    step = {"done": "다 만들었어요", "cancelled": "그만뒀어요", "failed": "만들지 못했어요"}[status]
    db.q("""update tasks set status=:s, progress=100, outcome=cast(:o as jsonb), result=:r, steps = steps || cast(:st as jsonb), updated_at=now()
            where id=:i""", s=status, o=outcome, r=headline, st=db.jsonb([{"at": db.now_kst().strftime("%H:%M:%S"), "text": step}]), i=task_id)
    facts = (f"{headline}\n(자료: {row['title']}. 요청 {total}{unit}, 완성 {made}{unit}, 차감 {money['charged']}크레딧, 환불 {money['refunded']}크레딧"
             + (f", 남은 잔액 {balance}크레딧" if balance is not None else "") + ")"
             + ("\n못 만든 이유(뚝딱이 알려 준 것): " + " / ".join(reasons) if reasons else "")
             + ("\n" + itemcheck.facts(review) if review else ""))
    workflows.add_event_message(row["thread_id"], facts, {**outcome, "kind": "generation_done", "material": kind, "task_id": task_id, "status": status})
    db.notify("task_done", {"done": "다 만들었어요", "cancelled": "그만뒀어요", "failed": "만들지 못했어요"}[status], headline,
              {"task_id": task_id, "thread_id": row["thread_id"]})
    return outcome


# ---------------------------------------------------------------- 문항 보기 (휴대폰에서 넘겨 보는 화면용)

def _lines(payload: Any, answer: Any) -> tuple[list[str], list[str]]:
    """워크북 문항의 내용과 답을 줄 단위로 푼다. 유형마다 모양이 달라서, 아는 열쇠를 차례로 찾아 적는다."""
    q: list[str] = []
    for i, it in enumerate((payload or {}).get("items") or (payload or {}).get("propositions") or (payload or {}).get("segments") or [], 1):
        anchor = (it.get("anchor") or {}).get("source_text") if isinstance(it.get("anchor"), dict) else None
        text = it.get("statement") or it.get("original_text") or it.get("source_text") or anchor or ""
        extra = " / ".join(str(c) for c in it.get("choices") or it.get("word_bank") or [])
        hint = it.get("hint_ko") or it.get("korean_meaning") or it.get("prompt_ko") or ""
        q.append(f"{i}. " + " — ".join(x for x in (str(text).strip(), extra, str(hint).strip()) if x))
    ans: list[str] = []
    if isinstance(answer, dict):
        if answer.get("sequence"):
            ans.append(" → ".join(str(x) for x in answer["sequence"]))
        for i, it in enumerate(answer.get("items") or [], 1):
            v = next((it[k] for k in ("correct_choice", "corrected_text", "answer_text", "arranged_sentence", "answer") if it.get(k) not in (None, "")), None)
            if v is not None:
                ans.append(f"{i}. {'O' if v is True else 'X' if v is False else v}")
    elif isinstance(answer, str):
        ans.append(answer)
    return q, ans


def view_items(items: list[dict], kind: str) -> list[dict]:
    """뚝딱의 문항 행을 화면이 그리기 쉬운 모양으로 바꾼다."""
    out = []
    for n, it in enumerate(items, 1):
        if kind == "variant":
            out.append({"no": n, "type": it.get("type") or "", "instruction": it.get("instruction") or "", "passage": it.get("passage") or "",
                        "passage_sub": it.get("passage_sub") or "", "choices": it.get("choices") or [], "word_bank": it.get("word_bank") or [],
                        "condition": it.get("condition_text") or "", "answer": it.get("answer") or it.get("answer_text") or "",
                        "explanation": it.get("full_details") or ""})
            continue
        c = it.get("content") or {}
        label = WORKBOOK.get(it.get("section_type") or "", ("", it.get("section_type") or "워크북"))[1]
        view: dict[str, Any] = {"no": n, "type": label, "instruction": c.get("instructionKo") or "", "passage": "", "passage_sub": "", "choices": [],
                                "word_bank": [], "condition": "", "answer": "", "explanation": "", "lines": []}
        if c.get("type") == "vocab_rich":
            view["lines"] = [f"{e.get('word')} — {e.get('meaning')}" for e in (c.get("entries") or [])[:60]]
        elif c.get("type") == "line_translation":
            view["lines"] = [f"{s.get('en')}\n{s.get('ko')}" for b in c.get("blocks") or [] for s in b.get("sentences") or []][:60]
        else:
            view["passage"] = c.get("sourcePassage") or ""
            q, ans = _lines(c.get("payload"), c.get("answer"))
            view["lines"], view["answer"], view["explanation"] = q, "\n".join(ans), c.get("explanation") if isinstance(c.get("explanation"), str) else ""
        out.append(view)
    return out


def items_for(task_id: int) -> dict:
    """맡긴 일의 문항 전체. 뚝딱에서 지금 읽는다(선생님이 뚝딱에서 고친 것도 그대로 보인다)."""
    row = db.one("select outcome, input, title from tasks where id=:i and user_id=:u and kind='generation'", i=task_id, u=db.uid())
    if not row or not (row["outcome"] or {}).get("sheet_id"):
        return {"items": [], "title": row["title"] if row else ""}
    kind = "variant" if row["input"]["kind"] == "mock" else row["input"]["kind"]      # 동형모의고사의 문항은 변형문제와 같은 모양으로 담긴다
    items = tukddak.sheet_items(row["outcome"]["sheet_id"], kind)
    if kind == "workbook":
        items = [x for x in items if x.get("generation_status") == "success"]
    return {"title": row["title"], "kind": kind, "url": row["outcome"].get("url"),
            "items": itemcheck.marks(row["outcome"].get("review"), view_items(items, kind), items)}


# ---------------------------------------------------------------- 먼저 건네는 제안

def steward_habits() -> dict | None:
    from . import steward

    try:
        return steward.habits()
    except Exception:  # noqa: BLE001
        return None


def proactive_context(*, starter_ranges: bool = False) -> dict | None:
    """제안 카드를 만드는 모델에게 주는 뚝딱 쪽 재료. 뚝딱에 이어져 있지 않으면 None."""
    try:
        if not tukddak.vault.connected():
            return None
        drafts = []
        for row in tukddak.prefs("draft:%")[:3]:
            v = row.get("value") or {}
            drafts.append({"kind": {"workbook": "워크북", "variation": "변형문제", "combined": "변형문제+워크북"}.get(v.get("materialType"), "자료"),
                           "folder": _folder_label(v.get("folderKey") or ""), "saved_on": str(v.get("updatedAt") or "")[:10]})
        lt = last_types()
        bal = tukddak.balance()
        ranges = saved_ranges()
        return {**bal, "exam_dates": exam_dates(),
                "saved_ranges": [{"range_key": r["key"], "folder": r["folder"], "season": r["season"], "sources": r["sources"], "passages": len(r["refs"])} for r in ranges],
                **({"_starter_ranges": ranges} if starter_ranges else {}),
                "recent_materials": [{"title": s["title"], "kind": {"workbook": "워크북", "mock": "동형모의고사"}.get(s.get("type") or "", "변형문제"),
                                      "made_on": str(s["created_at"])[:10]} for s in tukddak.sheets(limit=8)],
                "unfinished_drafts": drafts, "last_variant_types": [TYPES[i]["label"] for i in lt.get("variant_type_ids", [])],
                "habits": steward_habits(),
                "prices": {"모의고사 변형 한 문항": RATE["mock"], "부교재·외부지문 변형 한 문항": RATE["external"], "워크북 하나": RATE["workbook"]}}
    except Exception:  # noqa: BLE001  (뚝딱을 못 읽어도 다른 제안은 만든다)
        return None


def accept_card(card: dict) -> dict:
    """제안 카드의 '만들기'. 이 버튼이 곧 승인이다: 계획을 지금 값으로 다시 세우고, 카드에 보여 준 크레딧과 같으면 바로 접수한다.
    그 사이 크레딧이 달라졌으면 시작하지 않고 새 확인 카드를 대화에 띄운다. 대화 하나를 열어 그 뒤의 진행과 결과를 거기에 남긴다."""
    from . import workflows

    shown = card["action"]["args"]
    spec = gateway.REGISTRY["tukddak_generate"]
    th = db.one("insert into threads (user_id, title, created_at, updated_at) values (:u,:t,:n,:n) returning id",
                u=db.uid(), t=(card["title"] or "자료 만들기")[:30], n=db.now())["id"]
    ctx = gateway.Ctx(thread_id=th, call_id=f"card-{card['id']}")

    def say(text: str, tools: list | None = None) -> None:
        db.q("insert into messages (thread_id, role, content, meta, created_at) values (:t,'assistant',:c,cast(:m as jsonb),:n)", t=th, c=text,
             m={"tools": tools or [], "parts": [{"text": text}] + [{"tool": i} for i in range(len(tools or []))], "from_card": card["id"]}, n=db.now())

    types = [{"type_id": t["type_id"], "count": t["count"]} for t in shown["types"]] if shown["kind"] == "variant" else [t["section"] for t in shown["types"]]
    asked = {"kind": shown["kind"], "refs": shown["refs"], "types": types, "difficulty": shown.get("difficulty"), "level": shown.get("level"), "folder": shown["folder"]["key"],
             **({"_from_setup": setup_stamp(shown["setup_basis"])} if shown.get("setup_basis") else {})}      # 카드에 보여 준 값이 기출 세팅에서 온 것이었다
    try:
        fresh = plan({**asked, "_seed": shown.get("_seed"), "_difficulties": shown.get("difficulties")})
    except Refused as e:
        gateway.audit(spec.name, spec.version, spec.tier, shown, "refused", ctx, detail={"reason": str(e)[:200], "card_id": card["id"]})
        if "needed" not in e.extra:
            say("제안을 준비한 뒤로 뚝딱의 범위나 로그인 상태가 바뀌어서 지금은 시작하지 못했어요. 어떤 자료가 필요한지 다시 말씀해 주세요.")
            return {"thread_id": th, "started": False}
        # 제안을 준비한 뒤로 잔액이 줄어 모자라다. 대화에서 부탁했을 때와 같이, 지금 잔액으로 만들 수 있는 구성을 확인 카드로 권하고 충전을 함께 권한다.
        from . import credits

        can_charge = credits.enabled()
        key = credits.remember(th, asked, int(e.extra["needed"])) if can_charge else None
        try:
            fit = short(e, can_charge, key)
        except Refused as none:      # 줄여서 만들 수 있는 것도 없다: 얼마나 모자란지와 충전하는 길만 알린다
            say(none.extra.get("say") or "크레딧이 모자라서 시작하지 못했어요.",
                [{"type": "tool", "name": spec.name, "status": "error", "summary": "크레딧이 모자라요", "card": none.extra.get("ui_card")}])
            return {"thread_id": th, "started": False}
        appr = gateway.create_approval(ctx, spec, fit, "T3")
        gateway.audit(spec.name, spec.version, "T3", fit, "approval_required", ctx, approval_id=appr["id"], detail={"card_id": card["id"], "fit": True})
        say(fit["_fit"]["say"], [{"type": "approval", "name": spec.name, "approval": appr}])
        return {"thread_id": th, "approval_id": appr["id"], "started": False}
    appr = gateway.create_approval(ctx, spec, fresh, "T3")
    gateway.audit(spec.name, spec.version, "T3", fresh, "approval_required", ctx, approval_id=appr["id"], detail={"card_id": card["id"]})
    same = fresh["credits"] == shown["credits"] and fresh["total"] == shown["total"]
    say(card["body"] if same else f"{card['body']}\n\n제안을 준비한 뒤로 크레딧이 달라져서 다시 확인받을게요.", [{"type": "approval", "name": spec.name, "approval": appr}])
    if same:
        workflows.approve(appr["id"])
    return {"thread_id": th, "approval_id": appr["id"], "started": same}


def propose(gen: dict | None) -> dict | None:
    """제안 카드에 붙일 만들기 계획. 저장해 둔 시험 범위로 서버가 계획과 크레딧을 계산한다. 만들 수 없으면 None."""
    if not gen or gen.get("kind") not in KIND_LABEL:
        return None
    try:
        rng = next((r for r in saved_ranges() if r["key"] == gen.get("range_key")), None)
    except (NotConnected, LoginExpired, TukddakError):
        return None
    if not rng:
        return None
    try:
        args = plan({"kind": gen["kind"], "refs": rng["refs"], "folder": rng["folder_key"], **({"count": int(gen["count"])} if gen.get("count") else {})})
    except Refused:
        return None
    return {"tool": "tukddak_generate", "args": args, "rows": rows_of(args), "ask": ask_of(args), "note": note_of()}
