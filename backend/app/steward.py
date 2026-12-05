"""뚝딱 담당: 선생님의 뚝딱 사용 기록을 읽고 정리해서 기억해 두는 에이전트.

대화 비서가 사람을 상대한다면, 이 담당은 뒤에서 그 선생님의 뚝딱 기록을 맡는다.
- 맡는 일: 학교·학년별로 무엇을 어떻게 만들어 왔는지(재료, 유형, 난이도, 지문을 바꾸는 정도, 한 번에 만드는 양, 만드는 요일과 시간대, 출력 설정, 크레딧)를
  읽어 정리하고, 그 결과를 기억으로 관리한다. 로그인할 때, 자료를 만들고 난 뒤, 그리고 몇 시간마다 기록이 달라졌는지 보고 스스로 고친다.
- 가진 것: 뚝딱을 읽는 길뿐이다(검색 담당이 읽는 도구만 갖는 것과 같다). 뚝딱에 쓰지 않고, 쓰는 곳은 자기 정리(usage_profiles 표)와 자기 기억 줄뿐이다.
  문항과 지문의 내용은 읽지 않는다. 유형·난이도·시각 같은 겉 정보만 본다.
- 숫자와 분포는 여기 코드가 뚝딱 데이터에서 계산한다. 선생님께 처음 알릴 때는 그 값을 카드(card)로 보인다. 문장도 카드도 같은 계산에서 나오고, 모델은 쓰지 않는다.
  카드에 문장에 없는 숫자가 들어 있으면 카드를 버리고 문장만 보낸다(summary_card).
- 기억은 대화에서 알게 된 것과 구분된다(provenance='usage', "뚝딱 사용 기록에서 정리한 것"). 다시 정리하면 같은 항목을 덧붙이지 않고 그 줄을 고친다.
  선생님이 고치거나 지운 줄은 다시 쓰지 않고, 그 항목은 만들기의 기본값으로도 쓰지 않는다. 기억 기능을 꺼 두었으면 아무것도 정리하지 않는다.
- 쓰이는 곳: 대화 비서의 맥락('뚝딱 사용 습관'), 만들기 계획의 기본값(generation.plan), 먼저 건네는 제안의 재료와 시점, 도구 tukddak_habits.
- 기록이 거의 없는 선생님에게는 정리 대신, 비어 있는 것에 맞춰 처음 해 볼 만한 것을 권한다(학교 등록, 첫 자료).
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import statistics
import time
from collections import Counter
from datetime import datetime, timedelta, timezone
from typing import Any

from . import db, gateway, memory, tukddak
from .gateway import Refused
from .tukddak import LoginExpired, NotConnected, TukddakError

ENABLED = os.getenv("USAGE_ANALYSIS", "1") != "0"      # 끄면 이 담당이 일하지 않는다(다른 기능만 따로 검증할 때)
PROVENANCE = "usage"
MIN_SHEETS = 3              # 문제지가 이보다 적으면 '기록이 거의 없다'. 습관을 말하기에는 이르다
MIN_ITEMS = 10              # 유형·난이도를 말하려면 그 폴더에 변형문제 문항이 이만큼은 있어야 한다
MIN_TASKS = 6               # 요일·시간대를 말하려면 작업이 이만큼은 있어야 한다
RECENT_VARIANT_SHEETS = 150  # 문항까지 들여다보는 변형문제 문제지 수(최근 것부터)
RECENT_FOR_FOLDER = 10      # '요즘 쓰는 폴더'를 정할 때 보는 최근 자료 수
TOP_FOLDERS = 3             # 폴더별 정리는 가장 많이 쓴 폴더 몇 개만(기억이 길어지지 않게)
MAX_AGE_SEC = 7 * 86400     # 기록이 그대로여도 이만큼 지나면 다시 정리한다(최근 30일 수치가 낡지 않게)
CHECK_EVERY_SEC = 6 * 3600  # 스케줄러가 기록이 달라졌는지 들여다보는 간격
CONTEXT_CHARS = 1300        # 대화에 넣는 '뚝딱 사용 습관'의 글자 상한(다른 기억의 자리를 다 차지하지 않게)
BANDS = ((0, 6, "새벽"), (6, 12, "오전"), (12, 18, "오후"), (18, 22, "저녁"), (22, 24, "밤"))
DIFFICULTY = {2: "하", 3: "중", 4: "상"}
LEVELS = {"keep": ("그대로", "그대로 두는 편"), "some": ("조금 바꿈", "조금 바꾸는 편"), "much": ("많이 바꿈", "많이 바꿔 쓰는 편")}      # 지문을 바꾸는 정도(짧은 말, 긴 말)
KIND_OF_SHEET = {"workbook": "workbook", "mock": "mock", "both": "variant"}      # 그 밖(null, variation)은 변형문제
VARIANT_TASKS, WORKBOOK_TASKS = ("VARIATION_VARIANT", "VARIATION", "VARIATION_MERGED"), ("WORKBOOK",)


# ---------------------------------------------------------------- 읽기

def collect() -> dict:
    """뚝딱에서 사용 기록을 읽는다(읽기만). 문제지는 최근 300개까지, 문항은 최근 변형문제 150장의 겉 정보(유형, 난이도, 변형 수준, 출처)만."""
    since = (datetime.now(timezone.utc) - timedelta(days=90)).strftime("%Y-%m-%dT%H:%M:%SZ")
    projects = tukddak.projects()
    sheets = tukddak.usage_sheets([p["id"] for p in projects if not p.get("is_shared") and p.get("school") and p.get("grade")])
    variant_ids = [s["id"] for s in sheets if KIND_OF_SHEET.get(s.get("type") or "", "variant") == "variant"][:RECENT_VARIANT_SHEETS]
    return {"projects": projects, "sheets": sheets, "items": tukddak.usage_items(variant_ids), "tasks": tukddak.usage_tasks(),
            "ledger": tukddak.usage_ledger(since), "layouts": tukddak.prefs("material_memory:%"), "sources": tukddak.ext_sources()}


def fingerprint() -> str:
    """기록이 달라졌는지 가리는 값: 가장 최근 작업과 문제지. 요청 두 번이면 된다."""
    t = tukddak.rows("background_tasks", select="id,status,completed_count", deleted_at="is.null", order="created_at.desc", limit="1")
    s = tukddak.rows("worksheet_sheets", select="id", deleted_at="is.null", order="created_at.desc", limit="1")
    p = tukddak.rows("projects", select="id", deleted_at="is.null", order="updated_at.desc", limit="1")
    return hashlib.sha256(json.dumps([t, s, p], sort_keys=True).encode()).hexdigest()[:16]


# ---------------------------------------------------------------- 계산 (모델 없이, 숫자는 모두 여기서 나온다)

def _kst(iso: str) -> datetime:
    return datetime.fromisoformat(str(iso).replace("Z", "+00:00")).astimezone(db.KST)


def _band(hour: int) -> str:
    return next(name for lo, hi, name in BANDS if lo <= hour < hi)


def _level(transform: str | None) -> str | None:
    """변형 수준을 세 갈래로: 지문을 그대로 두는가, 조금 바꾸는가, 많이 바꾸는가. 예전 이름(original·partial·full)도 함께 읽는다."""
    t = (transform or "").lower()
    if t in ("v1", "v2", "original"):
        return "keep"
    if t in ("v3", "partial"):
        return "some"
    if t in ("v4", "v5", "v6", "full") or t.startswith("vc"):
        return "much"
    return None


def _pct(n: int, total: int) -> int:
    return round(100 * n / total) if total else 0


def _top(counter: Counter, n: int) -> list[list]:
    return [[k, v] for k, v in counter.most_common(n)]


def _is(word: str) -> tuple[str, str]:
    """서술격 조사: 받침이 있으면 '이다/이에요', 없으면 '다/예요'. 숫자와 % 로 끝나면 읽는 소리('퍼센트')에 맞춘다."""
    c = word.rstrip(")")[-1:]
    final = (ord(c) - 0xAC00) % 28 != 0 if "가" <= c <= "힣" else c in "013678"
    return ("이다", "이에요") if final else ("다", "예요")


def _fact(key: str, text: str, say: str) -> dict:
    """정리한 사실 하나. text 는 기억에 적는 문장, say 는 선생님께 건네는 문장. 둘 다 여기서 만든다."""
    return {"key": key, "text": text, "say": say}


def _kinds(sheets: list[dict]) -> dict[str, int]:
    """종류별로 만든 문제지 수. 변형문제와 워크북을 함께 만든 문제지(both)는 둘 다로 센다(그 선생님은 워크북도 만들어 본 것이다)."""
    out: Counter = Counter()
    for s in sheets:
        kind = s.get("type") or ""
        for k in (("variant", "workbook") if kind == "both" else (KIND_OF_SHEET.get(kind, "variant"),)):
            out[k] += 1
    return dict(out)


def analyze(raw: dict) -> dict:
    """읽어 온 기록에서 사실을 계산한다. 기록이 적어 말하기 어려운 것은 만들지 않는다."""
    from .generation import TYPES, WORKBOOK, _folder_label

    projects = {p["id"]: p for p in raw["projects"] if not p.get("is_shared") and p.get("school") and p.get("grade")}
    folder_of = {pid: f"{p['school']}_{p['grade']}" for pid, p in projects.items()}
    sheets = [s for s in raw["sheets"] if s.get("project_id") in folder_of]
    kind_of = {s["id"]: KIND_OF_SHEET.get(s.get("type") or "", "variant") for s in sheets}
    sheet_folder = {s["id"]: folder_of[s["project_id"]] for s in sheets}
    made = [s for s in sheets if kind_of[s["id"]] in ("variant", "workbook")]      # 이 앱이 만들 수 있는 두 가지를 습관의 근거로 삼는다

    state = ("no_folder" if not projects else "no_sheets" if not sheets else "few" if len(made) < MIN_SHEETS else "history")
    out: dict[str, Any] = {"state": state, "sheets": len(sheets), "made": len(made), "facts": [], "folders": {}, "top_folders": [],
                           "has_passages": bool(raw.get("sources")), "folder_keys": sorted(set(folder_of.values())),
                           "kinds": _kinds(sheets)}      # 종류별로 만든 수(variant, workbook, mock). 안 만들어 본 종류를 권할 때 본다(nudges)
    if state != "history":
        return out
    facts: list[dict] = out["facts"]
    # 카드에 넣는 값. 아래에서 문장을 만드는 그 값을 그대로 담는다(문장에 없는 숫자는 담지 않는다. summary_card 가 한 번 더 본다).
    card: dict[str, Any] = {"made": len(made), "schools": [], "folders": [], "later": []}

    # ---- 학교·학년, 자료 종류
    by_folder = Counter(sheet_folder[s["id"]] for s in made)
    top = by_folder.most_common(TOP_FOLDERS)
    out["top_folders"] = [k for k, _ in top]      # 많이 쓴 순서(JSON 으로 보관하면 열쇠 순서가 남지 않아 따로 적는다)
    latest = sorted(made, key=lambda s: s.get("created_at") or "", reverse=True)[:RECENT_FOR_FOLDER]
    out["recent_folder"] = Counter(sheet_folder[s["id"]] for s in latest).most_common(1)[0][0]      # 요즘 쓰는 폴더(예전에 많이 만든 폴더와 다를 수 있다)
    names = ", ".join(f"{_folder_label(k)}({n}개)" for k, n in top)
    card["schools"] = [[_folder_label(k), n] for k, n in top]
    facts.append(_fact("usage:schools", f"뚝딱에서 주로 {names} 자료를 만든다. 지금까지 만든 변형문제와 워크북은 {len(made)}개다.",
                       f"주로 {names} 자료를 만드셨어요. 변형문제와 워크북을 합쳐 {len(made)}개예요."))
    kinds = Counter(kind_of[s["id"]] for s in sheets)
    out["mix"] = {"variant": kinds["variant"], "workbook": kinds["workbook"], "mock": kinds["mock"]}
    if kinds["workbook"] or kinds["mock"]:
        parts = [f"변형문제 {kinds['variant']}개"] + ([f"워크북 {kinds['workbook']}개"] if kinds["workbook"] else []) + (
            [f"동형모의고사 {kinds['mock']}개"] if kinds["mock"] else [])
        facts.append(_fact("usage:mix", f"만든 자료는 {', '.join(parts)}다.", f"만드신 자료는 {', '.join(parts)}예요."))
        card["kinds"] = [[name, kinds[k]] for k, name in (("variant", "변형문제"), ("workbook", "워크북"), ("mock", "동형모의고사")) if k == "variant" or kinds[k]]

    # ---- 폴더별: 유형, 난이도, 지문을 바꾸는 정도, 재료, 워크북 유형
    items_by_folder: dict[str, list[dict]] = {}
    for it in raw["items"]:
        if it["sheet_id"] in sheet_folder:
            items_by_folder.setdefault(sheet_folder[it["sheet_id"]], []).append(it)
    wb_by_folder: dict[str, Counter] = {}       # 워크북 유형은 문제지마다 한 번씩 센다(몇 장에 그 유형을 넣었는가)
    for s in made:
        if kind_of[s["id"]] == "workbook":
            wb_by_folder.setdefault(sheet_folder[s["id"]], Counter()).update(x for x in (s.get("section_types") or []) if x in WORKBOOK)
    for key, n_sheets in top:
        label = _folder_label(key)
        f: dict[str, Any] = {"label": label, "sheets": n_sheets}
        c: dict[str, Any] = {"label": label}      # 카드의 학교별 칸
        items = items_by_folder.get(key, [])
        if len(items) >= MIN_ITEMS:
            types = Counter(i["question_type_id"] for i in items if i.get("question_type_id") in TYPES)
            if types:
                f["types"] = _top(types, 6)
                if _pct(types.most_common(1)[0][1], len(items)) < 20:      # 한 유형에 몰리지 않으면 비율을 늘어놓지 않는다
                    best = ", ".join(TYPES[t]["label"] for t, _ in types.most_common(5))
                    c |= {"items": len(items), "even": [TYPES[t]["label"] for t, _ in types.most_common(5)]}
                    facts.append(_fact(f"usage:types:{key}", f"{label} 변형문제는 한 유형에 몰리지 않고 {best} 등을 고르게 만든다(문항 {len(items)}개 기준).",
                                       f"{label} 변형문제는 한 유형에 몰리지 않고 {best} 등을 고르게 만드셨어요(문항 {len(items)}개 기준)."))
                else:
                    best = ", ".join(f"{TYPES[t]['label']} {_pct(n, len(items))}%" for t, n in types.most_common(4))
                    c |= {"items": len(items), "types": [[TYPES[t]["label"], _pct(n, len(items))] for t, n in types.most_common(4)]}
                    facts.append(_fact(f"usage:types:{key}", f"{label} 변형문제는 {best} 순으로 많이 만든다(문항 {len(items)}개 기준).",
                                       f"{label} 변형문제는 {best} 순으로 많이 만드셨어요(문항 {len(items)}개 기준)."))
            diffs = Counter(DIFFICULTY[i["difficulty"]] for i in items if i.get("difficulty") in DIFFICULTY)
            levels = Counter(lv for i in items if (lv := _level(i.get("transform_type"))))
            steps = Counter(str(i["transform_type"]).upper() for i in items if re.fullmatch(r"v[1-6]", str(i.get("transform_type") or "")))
            mock = sum(1 for i in items if i.get("source_year"))
            style: list[str] = []
            if diffs:
                d, n = diffs.most_common(1)[0]
                f["difficulty"], f["difficulty_share"] = d, _pct(n, sum(diffs.values()))
                style.append(f"난이도 '{d}'{'가' if d == '하' else '이'} {f['difficulty_share']}%")
                c["difficulty"] = [d, f["difficulty_share"]]
            if levels:
                lv, n = levels.most_common(1)[0]
                share = _pct(n, sum(levels.values()))
                style.append(f"지문은 {LEVELS[lv][1]}({share}%)")
                c["level"] = {"short": LEVELS[lv][0], "word": LEVELS[lv][1], "share": share}
                if steps and steps.most_common(1)[0][1] * 2 >= sum(steps.values()):
                    f["level"] = steps.most_common(1)[0][0]           # 절반 넘게 쓴 변형 수준이 있으면 기본값으로 쓴다
            f["mock_share"] = _pct(mock, len(items))
            style.append("재료는 모두 모의고사" if f["mock_share"] == 100 else "재료는 모두 부교재·등록 지문" if f["mock_share"] == 0
                         else f"재료는 모의고사 {f['mock_share']}%·부교재와 등록 지문 {100 - f['mock_share']}%")
            c["source"] = ("모두 모의고사" if f["mock_share"] == 100 else "모두 부교재·등록 지문" if f["mock_share"] == 0
                           else f"모의고사 {f['mock_share']}% · 부교재와 등록 지문 {100 - f['mock_share']}%")
            say = ", ".join(style)
            plain, polite = _is(say)
            facts.append(_fact(f"usage:style:{key}", f"{label} 변형문제는 {say}{plain}.", f"{label} 변형문제는 {say}{polite}."))
        sections = wb_by_folder.get(key)
        if sections:
            f["workbook_sections"] = [s for s, _ in sections.most_common(6)]
            names_wb = ", ".join(WORKBOOK[s][1] for s in f["workbook_sections"])
            facts.append(_fact(f"usage:workbook:{key}", f"{label} 워크북은 {names_wb} 유형으로 만든다.", f"{label} 워크북은 {names_wb} 유형으로 만드셨어요."))
            c["workbook"] = [WORKBOOK[s][1] for s in f["workbook_sections"]]
        out["folders"][key] = f
        if len(c) > 1:      # 말할 것이 있는 학교만 칸을 만든다
            card["folders"].append(c)
    if len(items_by_folder.get(top[0][0], [])) < MIN_ITEMS:      # 가장 많이 쓰신 학교의 문항이 모자라 유형과 난이도를 아직 말하지 못한다
        card["later"].append("유형과 난이도")

    # ---- 한 번에 만드는 양, 요일과 시간대 (작업 기록)
    tasks = [t for t in raw["tasks"] if t.get("status") in ("done", "error") and (t.get("completed_count") or 0) > 0]
    v_sizes = [t["total_count"] for t in tasks if t["task_type"] in VARIANT_TASKS]
    w_sizes = [t["total_count"] for t in tasks if t["task_type"] in WORKBOOK_TASKS]
    if len(v_sizes) >= 3:
        out["variant_size"] = int(statistics.median(v_sizes))
        size = f"변형문제는 한 번에 보통 {out['variant_size']}문항" + (f", 워크북은 {int(statistics.median(w_sizes))}개" if len(w_sizes) >= 3 else "")
        card["size"] = {"variant": out["variant_size"], "workbook": int(statistics.median(w_sizes)) if len(w_sizes) >= 3 else None}
        facts.append(_fact("usage:size", f"{size}을 만든다." if len(w_sizes) < 3 else f"{size}를 만든다.",
                           f"{size}을 만드셨어요." if len(w_sizes) < 3 else f"{size}를 만드셨어요."))
    else:
        card["later"].append("한 번에 만드시는 양")
    whens = [_kst(t["created_at"]) for t in tasks if t["task_type"] in VARIANT_TASKS + WORKBOOK_TASKS]
    if len(whens) < MIN_TASKS:
        card["later"].append("주로 만드시는 요일")
    if len(whens) >= MIN_TASKS:
        days = Counter(w.weekday() for w in whens)
        day, n_day = days.most_common(1)[0]
        bands = Counter(_band(w.hour) for w in whens if w.weekday() == day)
        band, n_band = bands.most_common(1)[0]
        if n_day * 100 >= 30 * len(whens) and n_day >= 3:      # 한 요일에 뚜렷이 몰려 있을 때만 말한다
            lo, hi = next((lo, hi) for lo, hi, name in BANDS if name == band)
            clear = n_band * 2 >= n_day      # 그 요일 안에서도 한 시간대에 절반 넘게 몰려 있을 때만 시간대를 말한다(기억 줄도, 제안의 근거도)
            out["rhythm"] = {"weekday": day, "weekday_name": db.WEEKDAYS[day] + "요일", "band": band if clear else None,
                             "from_hour": lo if clear else None, "to_hour": hi if clear else None,
                             "share": _pct(n_day, len(whens))}
            when = f"{db.WEEKDAYS[day]}요일" + (f" {band}({lo}~{hi}시)" if clear else "")
            card["rhythm"] = {"day": f"{db.WEEKDAYS[day]}요일", "band": band if clear else None, "hours": f"{lo}~{hi}시" if clear else None,
                              "total": len(whens), "on": n_day}
            facts.append(_fact("usage:rhythm", f"자료는 주로 {when}에 만든다(작업 {len(whens)}건 중 {n_day}건이 {db.WEEKDAYS[day]}요일).",
                               f"자료는 주로 {when}에 만드셨어요(작업 {len(whens)}건 중 {n_day}건이 {db.WEEKDAYS[day]}요일)."))

    # ---- 출력 설정: 가장 최근에 쓴 것
    view = next(((r.get("value") or {}).get("view") for r in raw["layouts"] if r["key"] == "material_memory:recent"), None) or next(
        (s.get("view") or (s.get("material_settings") or {}).get("view") for s in made if s.get("view") or s.get("material_settings")), None)
    if isinstance(view, dict) and view.get("pageSize"):
        cols = {"two_column": "2단", "one_column": "1단", "single_column": "1단"}.get(view.get("layoutType"), "")
        shown = [n for k, n in (("showGlossary", "어휘"), ("showSource", "출처"), ("showType", "유형"), ("showAnswerSheet", "정답지"), ("tocEnabled", "목차")) if view.get(k)]
        layout = f"{view['pageSize']} {cols}".strip() + (f", 글자 크기 {view['fontSize']}" if view.get("fontSize") else "") + (
            ", 표지 있음" if view.get("coverEnabled") else ", 표지 없음") + (f", {'·'.join(shown)} 표시" if shown else "")
        out["layout"] = {"page": view["pageSize"], "columns": cols, "font_size": view.get("fontSize"), "cover": bool(view.get("coverEnabled")), "shown": shown}
        card["layout"] = [x for x in (view["pageSize"], cols, f"글자 크기 {view['fontSize']}" if view.get("fontSize") else "",
                                      "표지 있음" if view.get("coverEnabled") else "표지 없음", f"{'·'.join(shown)} 표시" if shown else "") if x]
        ro = "으로" if (ord(layout[-1]) - 0xAC00) % 28 not in (0, 8) and "가" <= layout[-1] <= "힣" else "로"      # 받침이 있으면(ㄹ 받침 빼고) '으로'
        facts.append(_fact("usage:layout", f"출력은 {layout}{ro} 쓴다.", f"출력은 {layout}{ro} 쓰셨어요."))

    # ---- 크레딧: 최근 30일
    cut = datetime.now(timezone.utc) - timedelta(days=30)
    recent = [r for r in raw["ledger"] if r.get("created_at") and datetime.fromisoformat(str(r["created_at"]).replace("Z", "+00:00")) >= cut and r["type"] in ("use", "refund")]
    spent = int(round(-sum(float(r["amount"]) for r in recent)))
    uses = sum(1 for r in recent if r["type"] == "use" and float(r["amount"]) < 0)
    if spent > 0 and uses:
        out["credits_30d"] = spent
        facts.append(_fact("usage:credits", f"최근 30일 동안 자료를 만드는 데 {spent:,}크레딧을 썼다(차감 {uses}번).",
                           f"최근 30일 동안 자료를 만드는 데 {spent:,}크레딧을 쓰셨어요(차감 {uses}번)."))
    out["card"] = card
    return out


# ---------------------------------------------------------------- 보관과 기억

def profile() -> dict | None:
    row = db.one("select state, data, fingerprint, issued, analyzed_at, announced from usage_profiles where user_id=:u", u=db.uid())
    return dict(row) if row else None


def _active_usage_memories() -> dict[int, dict]:
    return {m["id"]: m for m in memory.active() if m["provenance"] == PROVENANCE}


def _sync_memories(facts: list[dict], issued: dict[str, int]) -> dict[str, int]:
    """사실을 기억 줄로 맞춘다. 같은 항목은 그 줄을 고치고, 선생님이 고치거나 지운 항목은 건드리지 않는다.
    issued 는 지금까지 이 담당이 적은 줄(항목 → 기억 번호)이다. 번호가 남아 있는데 그 줄이 살아 있지 않으면 선생님이 손댄 것이다."""
    alive = _active_usage_memories()
    groups: dict[str, list[int]] = {}
    for mid, m in sorted(alive.items()):
        key = (m.get("meta") or {}).get("usage_key")
        if key:
            groups.setdefault(key, []).append(mid)
    by_key: dict[str, int] = {}
    for key, mids in groups.items():      # 같은 항목의 줄이 이미 살아 있으면(정리가 겹쳐 돌았거나 중간에 끊겼다) 새로 적지 않고 그 줄을 이어 쓴다
        keep = issued[key] if issued.get(key) in mids else mids[0]
        by_key[key] = keep
        for mid in mids:
            if mid != keep:
                memory.invalidate(mid, "같은 항목이 두 번 적혔다")      # 겹쳐 적힌 줄은 하나만 남긴다
    alive = _active_usage_memories()
    seen = set()
    for f in facts:
        seen.add(f["key"])
        mid = issued.get(f["key"])
        if mid is None and f["key"] in by_key:
            mid = issued[f["key"]] = by_key[f["key"]]
        if mid is None:
            row = db.one(
                """insert into memories (user_id, kind, content, meta, provenance, confidence, valid_from, created_at)
                   values (:u,'preference',:c,cast(:m as jsonb),:p,1.0,:n,:n) returning id""",
                u=db.uid(), c=f["text"], m={"usage_key": f["key"]}, p=PROVENANCE, n=db.now())
            issued[f["key"]] = row["id"]
        elif mid in alive and alive[mid]["content"] != f["text"]:
            db.q("update memories set content=:c where id=:i and user_id=:u and provenance=:p and invalidated_at is null",
                 c=f["text"], i=mid, u=db.uid(), p=PROVENANCE)
    for key, mid in list(issued.items()):       # 기록이 달라져 더는 말할 수 없게 된 항목은 이 담당이 거둔다(선생님이 지운 것과는 다르다)
        if key not in seen and mid in alive:
            memory.invalidate(mid, "뚝딱 사용 기록이 달라졌다")
            del issued[key]
    return issued


def suppressed(key: str, p: dict | None = None) -> bool:
    """선생님이 고치거나 지운 항목인가. 그런 항목은 다시 적지 않고, 만들기의 기본값으로도 쓰지 않는다."""
    p = p or profile()
    mid = ((p or {}).get("issued") or {}).get(key)
    return mid is not None and mid not in _active_usage_memories()


def context_lines() -> list[tuple[int, str]]:
    """대화에 넣을 '뚝딱 사용 습관' 줄(기억 번호, 문장). 글자 상한 안에서 앞에서부터."""
    out, used = [], 0
    for m in sorted(_active_usage_memories().values(), key=lambda m: m["id"]):
        if used + len(m["content"]) > CONTEXT_CHARS:
            break
        used += len(m["content"])
        out.append((m["id"], m["content"]))
    return out


def context_note() -> str:
    """기록이 거의 없는 선생님일 때 대화 비서에게 주는 한 줄. 무엇이 비어 있고 무엇부터 권하면 되는지."""
    p = profile() if memory.enabled() else None
    if not p or p["state"] == "history":
        return ""
    if p["state"] == "no_folder":
        here = db.one("select count(*) as n from tasks where user_id=:u and kind='generation' and status='done'", u=db.uid())["n"]
        if here:      # 학교·학년을 정하지 않은 채 여기서 자료를 만들어 온 선생님
            return (f"이 선생님은 학교·학년 폴더 없이 여기서 자료를 {here}번 만들었다(자료는 뚝딱의 임시 자리 '뚝딱 비서에서 만든 자료'에 있다). 처음 온 사람처럼 대하지 않는다. "
                    "자료를 부탁받으면 지금처럼 바로 만든다. 학교와 학년을 말하면 tukddak_set_school 로 폴더를 등록해 임시 자리의 자료를 그 폴더에 넣어 드린다. "
                    "사용 습관은 아직 정리된 것이 없으니 지어내지 않는다.")
        return ("뚝딱에 처음 오신 선생님이다(마지막으로 살펴봤을 때 학교·학년 폴더도, 만든 자료도 없었다. 그 뒤에 생겼을 수 있으니 tukddak_overview 의 folders 를 믿는다). 첫 고객을 맞는 조교처럼 반갑고 친근하게 대한다. "
                "학교나 학년을 먼저 묻지 않고, 등록부터 하라고 하지도 않는다. 자료를 부탁받으면 범위만 듣고 바로 확인 카드를 띄운다(폴더 없이도 만들 수 있다). "
                "'만들기'를 누르면 만드는 동안 서버가 대화에서 학교와 학년을 여쭤본다. 선생님이 학교와 학년을 말하면 tukddak_set_school 로 폴더를 등록해 드린다"
                "(뚝딱 웹에서 직접 하시라고 하지 않는다). 무엇부터 할지 모르겠다고 하거나 세팅을 도와 달라고 하면, 학교 기출 시험지 한 부를 사진이나 PDF 로 보내 주시면 "
                "폴더를 잡고 그 시험의 유형과 난이도를 기억해 두겠다고 권한다(위 '기출로 학교 세팅'). 사용 습관은 아직 없으니 지어내지 않는다.")
    made = p["data"].get("made", p["data"].get("sheets", 0))      # 변형문제와 워크북만 센다(동형모의고사는 습관의 근거가 아니다)
    return (f"뚝딱에 학교·학년 폴더는 있지만 만든 자료가 {'아직 없다' if not made else f'{made}개뿐이다'}. 뚝딱을 막 쓰기 시작한 선생님이니 "
            "첫 고객을 맞는 조교처럼 반갑고 친근하게 대한다. 사용 습관을 말하기에는 이르니 지어내지 않는다. "
            "자료 이야기가 나오면 가볍게 첫 자료를 권한다(등록한 지문이나 모의고사로 변형문제 5문항 정도).")


def defaults(folder_key: str) -> dict:
    """만들기 계획의 기본값: 그 학교·학년에서 쓰던 유형, 난이도, 변형 수준, 한 번에 만드는 양. 정리한 것이 없거나 선생님이 지운 항목은 뺀다."""
    if not memory.enabled():
        return {}
    p = profile()
    if not p or p["state"] != "history":
        return {}
    f = (p["data"].get("folders") or {}).get(folder_key) or {}
    out: dict[str, Any] = {}
    if f.get("types") and not suppressed(f"usage:types:{folder_key}", p):
        out["type_ids"] = [t for t, _ in f["types"]]
    if not suppressed(f"usage:style:{folder_key}", p):
        out.update({k: f[k] for k in ("difficulty", "level") if f.get(k)})
    if f.get("workbook_sections") and not suppressed(f"usage:workbook:{folder_key}", p):
        out["workbook_sections"] = f["workbook_sections"]
    if p["data"].get("variant_size") and not suppressed("usage:size", p):
        out["count"] = int(p["data"]["variant_size"])
    return out


def main_folder() -> str | None:
    """폴더를 말하지 않았을 때 넣을 학교·학년 폴더: 요즘(최근에 만든 자료 몇 개에서) 가장 많이 쓴 폴더. 예전에 많이 만든 폴더가 아니다."""
    p = profile() if memory.enabled() else None
    if not p or p["state"] != "history" or suppressed("usage:schools", p):
        return None
    return p["data"].get("recent_folder") or next(iter(p["data"].get("top_folders") or []), None)


def habits() -> dict | None:
    """제안을 만드는 모델과 대화 비서에게 주는 요약(숫자는 계산된 것). 정리한 것이 없으면 None."""
    p = profile() if memory.enabled() else None
    if not p or p["state"] != "history":
        return None
    d = p["data"]
    alive = {m["content"] for m in _active_usage_memories().values()}
    return {"analyzed_on": p["analyzed_at"].astimezone(db.KST).strftime("%Y-%m-%d"), "usual_time": d.get("rhythm") if not suppressed("usage:rhythm", p) else None,
            "usual_variant_count": d.get("variant_size") if not suppressed("usage:size", p) else None,
            "main_folders": [d["folders"][k]["label"] for k in d.get("top_folders") or [] if k in (d.get("folders") or {})], "notes": [f["text"] for f in d.get("facts", []) if f["text"] in alive]}


# ---------------------------------------------------------------- 선생님께 건네는 말

OPENING = "선생님, 뚝딱에서 자료를 만드신 기록을 정리해 뒀어요."
CLOSING = "이대로 기억해 뒀다가, 자료를 만드실 때 이 조합으로 먼저 잡을게요. 다르게 기억했으면 하는 건 '나 > 기억'에서 고치거나 지우시면 돼요."


def _numbers(text: str) -> set[str]:
    return set(re.findall(r"\d+", text.replace(",", "")))


def summary_text(p: dict) -> str:
    """정리한 것을 선생님께 알리는 글. 계산해 둔 문장(say)을 그대로 늘어놓는다. 모델은 쓰지 않는다.
    화면은 이 글 대신 카드(summary_card)를 보인다. 이 글은 대화 기록으로 남아 비서가 무엇을 알렸는지 알게 하고, 카드를 그리지 못하는 화면이 대신 보인다.
    전체에 관한 것과 가장 많이 쓰신 학교·학년의 것을 싣는다(나머지는 기억에 있다)."""
    main = (p.get("top_folders") or [""])[0]
    first = ["usage:schools", "usage:mix", f"usage:types:{main}", f"usage:style:{main}", "usage:size", "usage:rhythm", "usage:layout"]
    picked = sorted((f for f in p["facts"] if f["key"] in first), key=lambda f: first.index(f["key"]))
    return OPENING + "\n\n" + "\n".join(f"- {f['say']}" for f in picked) + "\n\n" + CLOSING


def summary_card(p: dict) -> dict | None:
    """선생님께 보일 카드의 값. 카드의 숫자는 모두 계산한 사실의 문장에 있는 것이어야 한다. 하나라도 문장에 없으면 카드를 버린다(글만 보낸다).
    계산을 고치다가 문장과 카드가 어긋나도, 선생님 화면에 근거 없는 숫자가 나가지 않는다."""
    card = p.get("card")
    if not card or not card.get("schools"):
        return None
    allowed = _numbers(" ".join(f["say"] for f in p["facts"]))
    if not _numbers(json.dumps(card, ensure_ascii=False)) <= allowed:
        return None
    return {"v": 1, **card, "closing": CLOSING}


def _hello() -> str:
    from . import agent

    return f"선생님, 반가워요! 오늘부터 선생님 수업 준비를 옆에서 도울 조교 {agent.persona()['persona_name']}이에요."


CAN_DO = "변형문제나 워크북이 필요하실 때 말로만 부탁해 주세요. 범위를 찾는 일부터 문항을 만드는 일까지 제가 챙길게요."


FIRST_GRADE = 2      # 학교·학년 폴더가 없어 학년을 모르는 선생님께 권하는 첫 자료의 학년(generation.plan 도 학년을 모르면 고2 로 둔다)
_CANNOT = (Refused, NotConnected, LoginExpired, TukddakError, IndexError, TypeError, ValueError)      # 지금은 만들 수 없다(잔액, 지문 길이, 학년 없는 폴더 등)


def usual_count(p: dict | None = None) -> int | None:
    """변형문제를 한 번에 보통 만드는 수. 사용 기록이 쌓인 선생님에게만 있다(변형문제 작업이 3건 이상). 선생님이 그 항목을 고치거나 지웠으면 쓰지 않는다."""
    p = p or profile()
    if not p or p["state"] != "history":
        return None
    n = (p.get("data") or {}).get("variant_size")
    return int(n) if isinstance(n, int) and n > 0 and not suppressed("usage:size", p) else None


def _first_source(p: dict, count: int = 5) -> dict | None:
    """첫 자료의 재료. 등록해 둔 지문이 있으면 그것으로, 없으면 그 학년의 가장 최근 모의고사 몇 문항으로 잡는다. count 는 버튼의 글에 쓸 문항 수다.
    학교·학년 폴더가 없는 선생님은 학년을 모르므로 FIRST_GRADE 의 모의고사로 잡는다(폴더는 만드는 동안 여쭤본다. generation.PENDING).
    p 는 뚝딱 담당이 정리해 둔 사용 기록이다. 아직 정리하기 전이면(has_passages 를 모른다) 모의고사로 잡는다. 폴더는 지금의 것을 읽는다."""
    from . import generation

    fs = generation.folders()
    folder = fs[0] if fs else None
    grade = int(folder["grade"]) if folder else FIRST_GRADE
    base = {"folder": folder["key"]} if folder else {}
    if p.get("has_passages"):      # 등록해 둔 지문이 있으면 그것으로
        src = tukddak.ext_sources()[0]
        refs = [f"ext:{src['id']}:{x['passage_index']}" for x in tukddak.ext_passages(src["id"], limit=4)]
        if refs:
            return {"base": base, "refs": refs, "source": f"등록해 두신 '{src['source_name']}' 지문",
                    "variant": f"등록해 둔 '{src['source_name']}' 지문으로 변형문제 {count}문항 만들어 줘", "workbook": None}
    exams = tukddak.data_query("original_exams", "exam_id,year,month,grade,organization", [("grade", "eq", grade)],
                               order=("year", False), limit=40)      # 최근 해부터 읽어야 가장 최근 시험을 고를 수 있다
    if not exams:
        return None
    e = max(exams, key=lambda x: (x["year"], x["month"]))
    name = f"{e['year']}년 {e['month']}월 고{e['grade']} 모의고사"
    return {"base": base, "refs": [f"q:{e['grade']}-{e['year']}-{e['month']}-{n}" for n in (20, 21, 22, 23, 24)], "source": f"{name} 지문",
            "variant": f"{name} 20~24번으로 변형문제 {count}문항 만들어 줘",
            "workbook": f"{name} 20번으로 워크북 만들어 줘"}      # 워크북은 지문 하나로 가볍게(지문마다 유형 수만큼 크레딧이 든다)


def first_material(p: dict) -> tuple[dict, str, str] | None:
    """뚝딱을 막 쓰기 시작한 선생님께 권할 첫 자료(변형문제 5문항). (서버가 세운 계획, 재료를 가리키는 말, 선생님이 그것을 부탁하는 한 문장)을 돌려준다.
    재료는 _first_source 가 고른다. 지금 만들 수 없으면(잔액, 지문 길이) None 이다.
    첫인사(first_steps)와 첫 화면의 버튼(first_buttons)이 함께 쓴다. 그래서 버튼의 글은 재료를 분명히 가리킨다(비서가 '어느 모의고사요?' 하고 되묻지 않게)."""
    from . import generation

    try:
        src = _first_source(p)
        if not src:
            return None
        return generation.plan({"kind": "variant", "refs": src["refs"], "count": 5, **src["base"]}), src["source"], src["variant"]
    except _CANNOT:
        return None


def first_buttons(p: dict | None, count: int = 5) -> list[tuple[str, str]]:
    """저장해 둔 범위 없이 놓는 자료 만들기 버튼 (종류, 버튼의 글). 계획이 서는 것(재료가 있고 크레딧이 된다)만 돌려준다.
    변형문제가 먼저고, 모의고사로 잡았을 때는 그 첫 지문으로 만드는 워크북을 더한다. p 는 사용 기록(없으면 아직 정리하기 전이다).
    count 는 변형문제의 문항 수다. 막 쓰기 시작한 선생님에게는 가볍게 5문항이고, 만들어 온 선생님에게는 한 번에 보통 만드는 수다(usual_count)."""
    from . import generation

    out: list[tuple[str, str]] = []
    try:
        src = _first_source(p or {}, count)
    except _CANNOT:
        return out
    if not src:
        return out
    # 둘을 따로 확인한다. 한 번에 20문항씩 만드는 선생님은 잔액이 모자라 변형문제 계획이 서지 않아도 지문 하나짜리 워크북은 만들 수 있다
    try:
        generation.plan({"kind": "variant", "refs": src["refs"], "count": count, **src["base"]})
        out.append(("variant", src["variant"]))
    except _CANNOT:
        pass
    if src["workbook"]:
        try:
            generation.plan({"kind": "workbook", "refs": src["refs"][:1], **src["base"]})
            out.append(("workbook", src["workbook"]))
        except _CANNOT:
            pass
    return out


def first_steps(p: dict) -> tuple[str, dict | None]:
    """뚝딱을 막 쓰기 시작한 선생님께 드리는 첫인사. 첫 고객을 맞는 조교의 말투로: 반가움과 자기소개, 도울 수 있는 일, 가볍게 해 볼 첫걸음.
    없는 것(학교, 만든 자료)을 앞세우지 않고, 학교와 학년은 여기서 묻지 않는다. (건넬 말, 바로 만들 수 있게 준비한 계획 또는 None)"""
    from . import generation

    if p["state"] == "no_folder":
        return (f"{_hello()}\n\n{CAN_DO}\n\n"
                "처음이시니까 가볍게 하나 만들어 보실래요? 쓰실 모의고사나 지문만 알려 주시면 나머지는 제가 준비할게요."), None
    folder = generation.folders()[0]
    args, source, _ = first_material(p) or (None, "", "")      # 지금은 만들 수 없으면 말로만 권한다
    made = p.get("made", p.get("sheets", 0))      # 변형문제와 워크북만 센다
    seen = (f"{folder['label']} 폴더와 {source}, 잘 봤어요." if p.get("has_passages") and args else f"{folder['label']} 폴더, 잘 봤어요.")
    if p["state"] == "few":
        seen += f" 벌써 변형문제와 워크북도 {made}개 만드셨네요. 몇 번 더 만드시면 자주 쓰시는 유형과 난이도를 제가 정리해 둘게요."
    if args:
        offer = (f"{'처음이니까 가볍게 5문항만' if made == 0 else '이어서 가볍게 5문항'} 만들어 볼까요? {'' if p.get('has_passages') else source + '으로 준비했어요. '}"
                 "아래 내용이 괜찮으면 '만들기'만 눌러 주세요. 받아 보시고 마음에 드시면 그때 더 늘리면 돼요. 유형이나 범위를 바꾸고 싶으시면 말씀만 해 주세요.")
    else:
        offer = "쓰실 모의고사나 지문만 알려 주시면 바로 준비할게요. \"모의고사 변형문제 5문항 만들어 줘\"처럼 편하게 말씀해 주세요."
    return f"{_hello()}\n\n{CAN_DO}\n\n{seen} {offer}", args


# ---------------------------------------------------------------- 돌리기

def due() -> bool:
    """지금 정리를 돌릴 만한가: 뚝딱에 이어져 있고, 기억 기능이 켜져 있다."""
    return ENABLED and memory.enabled() and tukddak.vault.connected()


def run(reason: str = "login", force: bool = False) -> dict:
    """한 번 정리한다. 기록이 그대로이고 정리한 지 오래되지 않았으면 건너뛴다. 돌려주는 값은 무엇을 했는지다.
    선생님께 알리는 것은 로그인했을 때(login)와 다시 정리해 달라고 했을 때(manual)뿐이다. 자료를 만든 직후(made)나 주기 점검(tick)에는 조용히 고치기만 한다."""
    if not due():
        return {"ran": False, "why": "off"}
    old = profile()
    quiet = reason not in ("login", "manual")
    try:
        fp = fingerprint()
        fresh = old and old["fingerprint"] == fp and (db.now() - old["analyzed_at"]).total_seconds() < MAX_AGE_SEC
        if fresh and not force:
            group = "history" if old["state"] == "history" else "start"
            if not quiet and _announce_once(group, old["data"]):      # 조용히 정리만 해 두었던 것을 이번에 알린다
                return {"ran": False, "why": "same", "announced": True}
            return {"ran": False, "why": "same"}
        data = analyze(collect())
    except (NotConnected, LoginExpired, TukddakError) as e:      # 뚝딱을 읽지 못했다. 로그인과 대화는 그대로 되고, 다음 기회에 다시 본다
        return {"ran": False, "why": "unreadable", "error": type(e).__name__}
    issued = _sync_memories(data["facts"], dict((old or {}).get("issued") or {}))
    group = "history" if data["state"] == "history" else "start"
    db.q("""insert into usage_profiles (user_id, state, data, fingerprint, issued, analyzed_at, announced)
            values (:u,:s,cast(:d as jsonb),:f,cast(:i as jsonb),:n,cast(:a as jsonb))
            on conflict (user_id) do update set state=excluded.state, data=excluded.data, fingerprint=excluded.fingerprint, issued=excluded.issued,
              analyzed_at=excluded.analyzed_at""",      # 알렸다는 표시(announced)는 _announce_once 만 고친다. 여기서 덮어쓰면 겹쳐 돈 정리가 서로의 표시를 지운다
         u=db.uid(), s=data["state"], d=data, f=fp, i=issued, n=db.now(), a={})
    out = {"ran": True, "state": data["state"], "facts": len(data["facts"]), "announced": False, "reason": reason}
    if not quiet:      # 처음 정리했을 때(또는 기록이 쌓여 처음으로 습관을 말할 수 있게 됐을 때) 한 번만 알린다
        out["announced"] = _announce_once(group, data)
    return out


def _announce_once(group: str, data: dict) -> bool:
    """이 묶음(history: 정리한 습관, start: 첫인사)을 아직 알리지 않았으면 알린다. 정리가 겹쳐 돌아도 한 번만 알리고,
    알리다 실패하면(뚝딱을 읽지 못했다, 모델이 답하지 않았다) 표시를 거둬 다음 기회에 다시 알린다."""
    claimed = db.one("""update usage_profiles set announced = announced || cast(:a as jsonb)
                        where user_id=:u and not (announced ? :g) returning user_id""", a={group: time.time()}, u=db.uid(), g=group)
    if not claimed:
        return False
    try:
        _announce(data)
    except Exception:
        db.q("update usage_profiles set announced = announced - :g where user_id=:u", g=group, u=db.uid())
        raise
    return True


def _announce(data: dict) -> None:
    from . import workflows

    if data["state"] == "history":
        title, text, plan = "뚝딱 사용 기록 정리", summary_text(data), None
        toast = "뚝딱 기록을 정리해 뒀어요"
    else:
        title, (text, plan), toast = "뚝딱의 첫인사", first_steps(data), "선생님, 반가워요! 인사 남겨 뒀어요"
    # kind='usage': 뚝딱 담당이 남긴 대화다. 화면은 첫 화면에서 이 대화로 가는 길을 보여 준다(로그인 직후에 끝나서 알림만으로는 놓치기 쉽다).
    th = db.one("insert into threads (user_id, title, kind, created_at, updated_at) values (:u,:t,'usage',:n,:n) returning id", u=db.uid(), t=title, n=db.now())["id"]
    meta: dict = {"kind": "usage_summary", "state": data["state"]}
    card = summary_card(data) if data["state"] == "history" else None
    if card:      # 화면은 글 대신 이 카드를 보인다. 카드가 없는 예전 글은 글 그대로 보인다(그날의 값이 남아 있지 않다)
        meta["card"] = card
    if plan:      # 첫 자료의 확인 카드를 인사에 붙인다. '만들기'를 눌러야 시작되고, 누르면 이 대화에서 이어진다(누를 때 잔액과 재료를 다시 확인한다)
        spec = gateway.REGISTRY["tukddak_generate"]
        ctx = gateway.Ctx(thread_id=th, call_id=f"hello-{th}")
        appr = gateway.create_approval(ctx, spec, plan, "T3", ttl=timedelta(days=7))      # 첫 화면이 이 인사로 가는 길을 보여 주는 동안은 누를 수 있다
        gateway.audit(spec.name, spec.version, "T3", plan, "approval_required", ctx, approval_id=appr["id"], detail={"from": "steward"})
        meta |= {"tools": [{"type": "approval", "name": spec.name, "approval": appr}], "parts": [{"text": workflows.tidy_lines(text)}, {"tool": 0}]}
    db.q("insert into messages (thread_id, role, content, meta, created_at) values (:t,'assistant',:c,cast(:m as jsonb),:n)", t=th,
         c=workflows.tidy_lines(text), m=meta, n=db.now())
    db.notify("usage", toast, text.split("\n")[0][:120], {"thread_id": th})


def greeted() -> bool:
    """뚝딱 담당의 첫인사(first_steps)가 이 선생님의 대화에 남아 있는가. 화면은 이것이 있으면 제 소개를 다시 하지 않는다(같은 인사를 두 번 하지 않게).
    사용 기록을 정리해 알린 글(state=history)은 인사가 아니다."""
    return bool(db.one("""select 1 as x from messages m join threads t on t.id=m.thread_id
                          where t.user_id=:u and t.kind='usage' and m.meta->>'kind'='usage_summary' and m.meta->>'state' <> 'history' limit 1""", u=db.uid()))


def view() -> dict:
    """대화 비서가 물었을 때 돌려주는 것(도구 tukddak_habits). 정리한 사실과 폴더별 기본값."""
    if not memory.enabled():
        return {"status": "off", "message": "사용자가 기억 기능을 꺼 두어서 뚝딱 사용 기록을 정리하지 않았다."}
    p = profile()
    if not p:
        return {"status": "none", "message": "아직 뚝딱 사용 기록을 정리하지 않았다(뚝딱에 이어져 있지 않거나 방금 로그인했다)."}
    if p["state"] != "history":
        return {"status": "few", "state": p["state"], "message": "뚝딱에서 만든 자료가 거의 없어 정리할 습관이 없다. 지어내지 말고 그렇다고 말한다."}
    h = habits() or {}
    return {"status": "ok", **h, "defaults_by_folder": {p["data"]["folders"][k]["label"]: defaults(k) for k in p["data"].get("top_folders") or []}}
