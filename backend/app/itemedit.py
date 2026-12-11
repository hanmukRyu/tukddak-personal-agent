"""만든 문항 하나만 고치기 (이슈 #66 의 6번): 그 문항만 다시 만들기, 정답만 바꾸기.

전에는 "이미 만든 문항 고치기는 아직 여기서 못 한다"였다. 문항 하나가 마음에 들지 않으면 뚝딱 웹으로 가거나, 자료 전체를 다시 만들어야 했다(새 접수, 새 크레딧).

뚝딱에는 문항을 고치는 전용 API 가 없다. 뚝딱 웹의 편집기가 하는 일을 같은 순서로 한다(2026-12-12 에 뚝딱 저장소 stage 6ef30eb 를 읽고 확인):
  1. 다시 만들기: Edge Function `material-item-regenerate` 가 후보 한 문항을 준다(뚝딱 에이전트 `/variant/regenerate-item`). DB 에 쓰지 않고 크레딧도 들지 않는다
     (src/pages/material/editor/singleItemRegeneration.ts, supabase/functions/material-item-regenerate, 에이전트 app/agents/variant/item_regeneration.py).
     유형은 그대로 둔다. 다른 유형으로 바꿔 달라는 요청은 뚝딱이 거절한다.
  2. 선생님이 후보를 보고 확인하면 `worksheet_sheet_items` 의 그 행을 조건부로 바꾼다: 후보를 만들 때 읽은 updated_at 이 그대로일 때만
     (src/utils/api/sheetItems.ts 의 replaceWorksheetSheetItemGenerated). 그 사이 선생님이 뚝딱 웹에서 고쳤으면 적용하지 않는다.
  3. 정답만 바꾸기는 전용 길이 없다. 같은 표의 answer 만 조건부로 바꾼다. 해설은 그대로 남는다(뚝딱 웹도 저장할 때 해설을 다시 쓰지 않는다).
     뚝딱 웹의 편집기에서 손댄 문항(edit_state 가 있다)은 정답이 그 상태에서 다시 계산되므로 여기서 바꾸지 않고 웹에서 하도록 안내한다.

여기서 하는 것은 변형문제와 동형모의고사의 문항이다. 워크북 문항, 지문을 직접 고치기, 순서 바꾸기, 지우기는 하지 않는다.

이 길은 실제 뚝딱(stage)에서 아직 불러 보지 못했다(stage 계정의 자료를 바꾸는 일이라 승인이 필요하다). 그래서 기본으로 꺼 둔다(ITEM_EDIT=1 로 켠다).
"""

from __future__ import annotations

import logging
import os
import re
from datetime import datetime, timezone
from typing import Any, Callable

from . import db, generation, itemcheck, tukddak
from .gateway import Refused

log = logging.getLogger("itemedit")

ENABLED = os.getenv("ITEM_EDIT", "0") == "1"
REGEN_TIMEOUT_SEC = 170.0      # 뚝딱 웹이 기다리는 시간과 같다(Edge Function 은 160초에 끊는다)
COLUMNS = ("id,sheet_id,display_order,updated_at,edit_state,type,question_type_id,difficulty,instruction,passage,passage_sub,choices,answer,full_details,"
           "word_bank,condition_text,answer_space,answer_text,source_year,source_month,source_grade,source_organization,source_question_number")
_BY_ID = {t["type_id"]: t for t in generation.CATALOG["types"]}
_LEVEL = {2: "하", 3: "중", 4: "상"}
_LEVEL_NO = {"하": 2, "중": 3, "상": 4}
WEB = "뚝딱 웹의 문제지에서 직접 고칠 수 있다고 안내한다."


def enabled() -> bool:
    return ENABLED


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def _task(thread_id: int | None, task_id: Any) -> dict:
    """고칠 자료. 번호를 주지 않으면 가장 최근에 만든 것(지금 대화에서 만든 것이 먼저)."""
    from . import export

    tid = task_id or export.latest_task(thread_id)
    row = db.one("select id, title, input, outcome from tasks where id=:i and user_id=:u and kind='generation'", i=int(tid), u=db.uid()) if tid else None
    if not row or not (row["outcome"] or {}).get("sheet_id"):
        raise Refused("뚝딱에서 만든 자료가 없다(또는 만들어진 문항이 없다). 대화에서 글로 써 드린 자료의 문항이면 이 도구가 아니라 그 글을 고쳐서 다시 보여 준다.", ui_summary="고칠 자료를 찾지 못했어요")
    if row["input"].get("kind") == "workbook":
        raise Refused("워크북 문항은 여기서 고치지 못한다. " + WEB, ui_summary="워크북 문항은 아직 못 고쳐요")
    return row


def _item(sheet_id: str, number: Any) -> tuple[dict, int]:
    items = tukddak.rows("worksheet_sheet_items", select=COLUMNS, sheet_id=f"eq.{sheet_id}", order="display_order.asc", limit="300")
    try:
        no = int(number)
    except (TypeError, ValueError):
        no = 0
    if not 1 <= no <= len(items):
        raise Refused(f"그 자료에는 1번부터 {len(items)}번까지 있다. 몇 번 문항인지 선생님께 다시 여쭌다.", ui_summary="그 번호의 문항이 없어요", ui_asks=True)
    return items[no - 1], len(items)


def _address(item: dict) -> dict:
    t = _BY_ID.get(item.get("question_type_id"))
    if not t:
        raise Refused("이 유형의 문항은 한 문항만 다시 만들 수 없다. " + WEB, ui_summary="이 유형은 다시 만들 수 없어요")
    return {"l1": t["l1"], "l2": t["l2"], **({"axes": t["axes"]} if t.get("axes") else {})}


def _grade(item: dict) -> str:
    g = item.get("source_grade")
    return f"고{g}" if g in (1, 2, 3) else "고2"      # 뚝딱 웹과 같다: 출처의 학년을 모르면 고2


def regeneration_body(item: dict, request: str) -> dict:
    """뚝딱 웹이 보내는 것과 같은 요청(buildSingleItemRegenerationRequest)."""
    return {
        "instructions": request,
        "spec": {**_address(item), "count": 1, "grade": _grade(item), "difficulty": _LEVEL.get(item.get("difficulty"), "중")},
        "item": {"instruction": item.get("instruction") or "", "passage": item["passage"], "passage_sub": item.get("passage_sub"),
                 "choices": item.get("choices") or None, "answer": item.get("answer") or "", "answer_text": item.get("answer_text"),
                 "condition_text": item.get("condition_text"), "word_bank": item.get("word_bank") or None, "answer_space": item.get("answer_space"),
                 "full_details": item.get("full_details") or ""},
        "context": {k: item.get(k) for k in ("source_year", "source_month", "source_grade", "source_organization", "source_question_number")},
    }


def _candidate(data: dict) -> dict:
    """뚝딱이 준 후보를 확인한다(뚝딱 웹의 candidateSchema 와 같은 조건). 모양이 다르면 적용하지 않는다."""
    c = data.get("candidate") if isinstance(data.get("candidate"), dict) else None
    need = ("instruction", "passage", "answer", "full_details")
    if not c or any(not str(c.get(k) or "").strip() for k in need) or c.get("difficulty") not in _LEVEL_NO:
        raise Refused("뚝딱이 새 문항을 주었지만 모양을 확인할 수 없어 원본을 그대로 뒀다. 잠시 뒤에 다시 해 보라고 한다.", ui_summary="새 문항을 확인하지 못했어요")
    if c.get("choices") is not None and not (isinstance(c["choices"], list) and all(isinstance(x, str) for x in c["choices"])):
        raise Refused("뚝딱이 준 새 문항의 선지를 읽을 수 없어 원본을 그대로 뒀다.", ui_summary="새 문항을 확인하지 못했어요")
    keep = ("instruction", "passage", "passage_sub", "choices", "answer", "answer_text", "condition_text", "word_bank", "answer_space", "full_details",
            "difficulty", "underlines", "glossary")
    return {k: c.get(k) for k in keep}


def plan(thread_id: int | None, a: dict, emit: Callable[[str], None] | None = None) -> dict:
    """확인 카드에 올릴 것을 서버가 채운다. 다시 만들기면 여기서 후보를 받아 온다(뚝딱에 쓰는 것은 없다)."""
    if not ENABLED:
        raise Refused("이미 만든 문항 고치기는 아직 여기서 못 한다. " + WEB, ui_summary="아직 여기서 못 고쳐요")
    request = re.sub(r"\s+", " ", str(a.get("request") or "")).strip()
    answer = a.get("answer")
    task = _task(thread_id, a.get("task_id"))
    sheet_id = task["outcome"]["sheet_id"]
    item, total = _item(sheet_id, a.get("number"))
    no = int(a["number"])
    base = {"task_id": task["id"], "title": task["title"], "sheet_id": sheet_id, "item_id": item["id"], "number": no, "total": total,
            "expected_updated_at": item.get("updated_at"), "material": task["input"].get("kind") or "variant", "was_solvable": itemcheck._solvable(item)}
    if answer not in (None, "") and request:      # 정답만 바꿀지 문항을 다시 만들지는 선생님의 말이 정한다. 둘을 섞어 주면 어느 쪽인지 서버가 짐작하지 않는다
        raise Refused("request 와 answer 를 함께 주지 않는다. 정답만 바꾸려면 answer 만, 문항을 다시 만들려면 request 만 주어 다시 부른다.",
                      ui_summary="어떻게 고칠지 다시 볼게요", ui_asks=True)
    if answer not in (None, ""):
        return {**base, **_answer_plan(item, answer)}
    if not request:
        raise Refused("무엇을 어떻게 바꿀지 모른다. 선생님께 그 문항을 어떻게 고치고 싶은지 한 번 여쭌다(예: 정답이 하나가 되게, 선지를 더 헷갈리게).", ui_summary="어떻게 고칠지 여쭤볼게요", ui_asks=True)
    if len(request) > 8000:
        raise Refused("요청이 너무 길다(8,000자까지).")
    if not str(item.get("passage") or "").strip():
        raise Refused("그 문항의 지문을 읽을 수 없어 다시 만들 수 없다. " + WEB, ui_summary="그 문항은 다시 만들 수 없어요")
    body = regeneration_body(item, request)
    if emit:
        emit(f"{no}번을 다시 만드는 중 · 1~2분 걸려요")
    try:
        data = tukddak.fn("material-item-regenerate", body, timeout=REGEN_TIMEOUT_SEC)
    except tukddak.TukddakError as e:
        # 뚝딱이 알려 준 까닭(유형을 바꿀 수 없다, 요청을 반영할 수 없다)은 선생님께 그대로 전할 말이다
        raise Refused(f"뚝딱이 그 문항을 다시 만들지 못했다: {e}. 원본은 그대로다. 까닭을 선생님께 그대로 전한다.", ui_summary="다시 만들지 못했어요") from None
    cand = _candidate(data)
    checked = itemcheck.safe_review([{**cand, "id": item["id"]}], "variant")
    hold = (checked or {}).get("held") or []
    return {**base, "mode": "regenerate", "request": request, "candidate": cand, "summary": str(data.get("summary") or "")[:300],
            "warnings": [str(w)[:200] for w in (data.get("warnings") or [])][:5],
            "before": {"answer": item.get("answer") or ""},
            **({"check": _check_of(checked)} if checked else {})}


def _check_of(checked: dict) -> dict | None:
    """새 문항 하나를 풀어 본 결과. 보류면 까닭과 종류를, 정답표와 같으면 ok 를, 풀어 봤지만 가리지 못했으면 unsure 를 적는다. 풀어 보지 않았으면 None."""
    hold = checked.get("held") or []
    if hold:
        return {"state": "held", "why": hold[0]["why"], "kind": hold[0].get("kind") or "answer"}
    if checked.get("solved"):
        return {"state": "ok"}
    return {"state": "unsure"} if checked.get("unsure") else None


def _answer_plan(item: dict, answer: Any) -> dict:
    n = itemcheck.answer_number(answer)
    choices = item.get("choices") or []
    if not choices or itemcheck.answer_number(item.get("answer")) is None:
        raise Refused("이 문항은 정답이 선지 번호가 아니라서(서술형) 여기서 정답만 바꾸지 못한다. " + WEB, ui_summary="이 문항의 정답은 여기서 못 바꿔요")
    if n is None or n > len(choices):
        raise Refused(f"정답은 1번부터 {len(choices)}번 가운데 하나여야 한다. 몇 번으로 바꿀지 선생님께 다시 여쭌다.", ui_summary="몇 번으로 바꿀지 여쭤볼게요", ui_asks=True)
    if n == itemcheck.answer_number(item.get("answer")):
        raise Refused(f"그 문항의 정답은 이미 {itemcheck._mark(n)}이다. 바꾼 것이 없다고 말한다.", ui_summary="이미 그 정답이에요")
    if item.get("edit_state"):
        raise Refused("이 문항은 뚝딱 웹의 편집기에서 고친 적이 있어, 여기서 정답만 바꾸면 편집기의 상태와 어긋날 수 있다. 뚝딱 웹의 문제지에서 정답을 바꿔 달라고 안내한다.",
                      ui_summary="뚝딱 웹에서 고친 문항이에요")
    # 뚝딱의 한글 파일과 정답지는 answer_text 가 있으면 그것을 정답으로 찍는다(answerText || answer). 번호만 바꾸면 파일에는 옛 정답이 나간다.
    # 거기에 같은 번호가 적혀 있으면 함께 비우고(그러면 answer 를 찍는다), 번호가 아닌 글이면 어떻게 고쳐 쓸지 알 수 없으니 웹에서 하게 한다
    text = str(item.get("answer_text") or "").strip()
    if text and itemcheck.answer_number(text) != itemcheck.answer_number(item.get("answer")):
        raise Refused("이 문항은 정답이 글로도 적혀 있어(answer_text) 여기서 번호만 바꾸면 파일의 정답과 어긋난다. 뚝딱 웹의 문제지에서 정답을 바꿔 달라고 안내한다.",
                      ui_summary="이 문항의 정답은 여기서 못 바꿔요")
    return {"mode": "answer", "answer": str(n), "before": {"answer": item.get("answer") or ""}, **({"clear_answer_text": True} if text else {})}


# ---------------------------------------------------------------- 확인 카드

def ask(a: dict) -> str:
    return f"{a['number']}번의 정답을 바꿀까요?" if a.get("mode") == "answer" else f"{a['number']}번을 이 문항으로 바꿀까요?"


def _clip(text: Any, n: int) -> str:
    t = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", str(text or ""))).strip()
    return t if len(t) <= n else t[:n].rstrip() + "…"


def _answer_text(answer: Any, choices: list | None) -> str:
    n = itemcheck.answer_number(answer)
    return itemcheck._mark(n) if n and choices else _clip(answer, 80)


def rows(a: dict) -> list[list[str]]:
    out = [["자료", f"{a.get('title', '')} · {a['number']}번"]]
    if a.get("mode") == "answer":
        return out + [["정답", f"{_answer_text(a['before']['answer'], [1])} → {_answer_text(a['answer'], [1])}"], ["해설", "그대로 둬요(해설은 예전 정답을 설명하고 있을 수 있어요)"]]
    c = a["candidate"]
    out.append(["요청", _clip(a.get("request"), 120)])
    was, now = _answer_text(a["before"]["answer"], c.get("choices")), _answer_text(c["answer"], c.get("choices"))
    out.append(["정답", now if was == now else f"{was} → {now}"])
    if a.get("summary"):
        out.append(["달라진 점", a["summary"]])
    if a.get("warnings"):
        out.append(["뚝딱의 주의", "\n".join(a["warnings"])])
    if (a.get("check") or {}).get("state") == "held":
        out.append(["확인", a["check"]["why"]])
    return out


def detail(a: dict) -> dict | None:
    """확인 카드에 새 문항을 통째로 싣는다(발문, 지문, 선지, 정답, 해설). 선생님이 바꾸기 전에 읽어 볼 수 있어야 한다."""
    if a.get("mode") != "regenerate":
        return None
    view = generation.view_items([a["candidate"]], "variant")[0]
    return {"kind": "question", "question": {**view, "no": a["number"]}}


PAPER_NOTE = "학교 시험지 양식 PDF 는 고치기 전의 문항으로 만든 파일이라, 바꾼 뒤에는 여기서 내드리지 않아요."


def note(a: dict) -> str | None:
    said = "뚝딱의 문제지에 바로 반영돼요. 크레딧은 들지 않아요." if a.get("mode") == "answer" else "바꾸면 원래 문항은 뚝딱의 문제지에서 사라져요. 크레딧은 들지 않아요."
    return said + (" " + PAPER_NOTE if a.get("material") == "mock" else "")


def brief(a: dict) -> dict:
    """확인 카드를 띄운 뒤 모델에게 알려 주는 것. 문항의 글은 넘기지 않는다(카드가 보여 준다)."""
    if a.get("mode") == "answer":
        return {"number": a["number"], "change": "정답만", "say": "카드에서 확인해 달라고 한 문장으로 말한다. 해설은 그대로 남는다는 것을 한마디 덧붙인다."}
    return {"number": a["number"], "change": "문항을 새로 만든 후보로 바꾼다", "credits": 0,
            **({"check": "새 문항을 풀어 보니 정답표와 달랐다. 카드의 '확인' 줄을 봐 달라고 말한다."} if (a.get("check") or {}).get("state") == "held" else {}),
            "say": "새 문항은 카드에 있다. 답에 옮겨 적지 않는다. 카드에서 보고 '바꾸기'를 눌러 달라고 한 문장으로 말한다. 아직 바뀌지 않았다."}


# ---------------------------------------------------------------- 적용 (승인된 뒤)

def replacement(a: dict) -> dict:
    """뚝딱 웹의 replaceWorksheetSheetItemGenerated 가 바꾸는 칸과 같다. 출처와 계보(variation_id, parent_id, source_*)는 건드리지 않는다."""
    c = a["candidate"]
    return {"difficulty": _LEVEL_NO[c["difficulty"]], "content": c["passage"], "answer": c["answer"], "instruction": c["instruction"],
            "modification_note": a.get("request") or None, "full_details": c["full_details"], "choices": c.get("choices") or None,
            "analysis_readability": None, "analysis_word_count": None, "analysis_sentence_count": None,
            "word_bank": c.get("word_bank") or None, "condition_text": c.get("condition_text"), "answer_space": c.get("answer_space"),
            "answer_text": c.get("answer_text"), "passage": c["passage"], "passage_ko": None, "passage_sub": c.get("passage_sub"), "passage_sub_ko": None,
            "underlines": c.get("underlines"), "glossary": c.get("glossary"),
            "edit_state": None,      # 새 문항에 옛 편집 표시가 붙지 않게 비운다(뚝딱 웹과 같다)
            "updated_at": _now_iso()}


def apply(a: dict) -> dict:
    changes = ({"answer": a["answer"], **({"answer_text": None} if a.get("clear_answer_text") else {}), "updated_at": _now_iso()}
               if a.get("mode") == "answer" else replacement(a))
    try:
        row = tukddak.update_if("worksheet_sheet_items", a["item_id"], {"updated_at": a["expected_updated_at"]}, changes)
    except tukddak.TukddakError:
        # 요청은 들어갔는데 답만 끊겼을 수 있다. 그 문항을 다시 읽어 가린다: 우리가 넣은 내용이면 된 것이고, 읽었을 때 그대로면 안 된 것이다
        settled = _settle(a, changes)
        if settled == "unchanged":
            raise
        if not isinstance(settled, dict):      # 가리지 못했다. 바뀌었을 수 있으니 고치기 전의 PDF 는 내주지 않는다
            _mark_edited(a)
            return {"status": "uncertain", "ui_summary": "바뀌었는지 확인하지 못했어요",
                    "user_message": f"{a['number']}번을 바꾸라고 보냈는데 뚝딱의 답을 받지 못했어요. 바뀌었는지 문항 넘겨 보기에서 확인해 주세요.",
                    "message": "뚝딱에 고치라고 보냈지만 답을 받지 못해 바뀌었는지 알 수 없다. 바뀌었다고도 안 바뀌었다고도 말하지 않는다. 문항 넘겨 보기에서 확인해 달라고 하고, 그대로면 다시 해 달라고 하라고 안내한다."}
        row = settled
    if row is None:
        return {"status": "error", "ui_summary": "그 사이 문항이 바뀌어 적용하지 않았어요",
                "user_message": f"카드를 띄운 뒤에 {a['number']}번 문항이 뚝딱에서 바뀌어서 아무것도 바꾸지 않았어요. 지금의 문항으로 다시 말씀해 주세요.",
                "message": "확인 카드를 띄운 뒤에 그 문항이 뚝딱에서 바뀌었다(선생님이 웹에서 고쳤거나 지웠다). 아무것도 바꾸지 않았다. 지금의 문항으로 다시 해 달라고 하면 처음부터 다시 한다."}
    _refresh_outcome(a, row)
    only_answer = a.get("mode") == "answer"
    said = f"{a['number']}번의 정답을 바꿨어요" if only_answer else f"{a['number']}번을 새 문항으로 바꿨어요"
    return {"status": "ok", "number": a["number"], "done_text": said, "ui_summary": said,
            "message": (f"{a['number']}번의 정답을 바꿨다. 해설은 그대로다." if only_answer else f"{a['number']}번을 새 문항으로 바꿨다.")
                       + " 뚝딱의 문제지에 반영됐다. 크레딧은 들지 않았다."
                       + (" 학교 시험지 양식 PDF 는 고치기 전의 문항으로 만든 파일이라 더 내주지 않는다(한글 파일과 PDF 받기는 지금의 문항으로 나온다)." if a.get("material") == "mock" else "")}


SOLVED_KINDS = ("answer", "ambiguous", "no_basis")      # 풀어 보고 나온 보류. 나머지 보류(정답표, 같은 선지, 겹침)는 풀기 전에 걸린 것이라 어느 수에도 들어 있지 않다


def review_after(r: dict, a: dict, items: list[dict]) -> dict:
    """문항 하나를 바꾼 뒤의 확인 결과. items 는 지금 뚝딱에 있는 그 문제지의 문항 전부다(순서대로).
    - 풀기 전에 보이는 흠(정답표, 같은 선지, 겹침)은 지금의 문항으로 처음부터 다시 가린다. 정답만 바꿔도 같은 선지는 그대로이고,
      같은 문항 셋 가운데 하나를 바꿔도 남은 둘은 여전히 겹친다.
    - 풀어 본 결과는 다른 문항의 것은 그대로 두고, 바꾼 문항의 것만 내리고 새로 풀어 본 결과를 올린다
      (정답만 바꿨으면 그 문항은 더는 풀어 본 문항이 아니다).
    - 수는 여기서 다시 센다: 풀어 본 수 = 통과 + 풀어 보고 나온 보류, 풀어 보지 않은 수 = 나머지."""
    key = a["item_id"]
    ids = [str(it.get("id") or "") for it in items]

    def ref(no: int) -> dict:
        return {"id": ids[no - 1], "fp": itemcheck.fingerprint(items[no - 1])}

    flaws = itemcheck.structural(items)
    flawed = {ids[no - 1] for no in flaws}
    now_fp = itemcheck.fingerprint(items[ids.index(key)]) if key in ids else None
    mine = a.get("applied_fp") in (None, now_fp)      # 다시 읽은 그 문항이 우리가 넣은 문항인가. 아니면 그 뒤에 또 바뀐 것이다(웹에서 고쳤거나, 뒤의 고치기가 먼저 끝났다)

    def here(x: dict) -> bool:
        """그대로 둘 결과: 다른 문항의 것, 그리고 이 문항이 그 뒤에 또 바뀌었을 때 지금의 내용으로 적힌 것(뒤의 고치기가 적어 둔 결과)."""
        return x.get("id") in ids and x.get("id") not in flawed and (x.get("id") != key or (not mine and x.get("fp") == now_fp))
    ok = [x for x in r.get("ok") or [] if here(x)]
    solver = [{**h, "no": ids.index(h["id"]) + 1} for h in r.get("held") or [] if h.get("kind") in SOLVED_KINDS and here(h)]
    unsure = int(r.get("unsure") or 0)
    listed = any(x.get("id") == key for x in [*(r.get("held") or []), *(r.get("ok") or [])])
    if not listed and unsure and (a.get("was_solvable") or not int(r.get("skipped") or 0)):      # 보류도 통과도 아니던 문항이 풀 수 있는 문항이었으면 가리지 못한 쪽에 있었다
        unsure -= 1
    check = a.get("check") or {}
    # 풀어 본 결과는 우리가 풀어 본 그 문항에만 붙인다. 바꾼 직후에 뚝딱에서 또 바뀌었으면 다시 읽은 문항은 풀어 본 문항이 아니다
    if key in ids and key not in flawed and mine:
        no = ids.index(key) + 1
        if check.get("state") == "held" and (check.get("kind") or "answer") in SOLVED_KINDS:
            solver.append({"no": no, **ref(no), "kind": check.get("kind") or "answer", "why": check["why"]})
        elif check.get("state") == "ok":
            ok.append(ref(no))
        elif check.get("state") == "unsure":
            unsure += 1
    held = [{"no": no, **ref(no), **{k: v for k, v in h.items() if k != "twin"}, **({"twin": ref(h["twin"])} if "twin" in h else {})} for no, h in flaws.items()]
    solved = len(ok) + len(solver)
    skipped = len(items) - len(flawed) - solved - unsure
    if skipped < 0:      # 가리지 못한 문항이 어느 것인지는 적어 두지 않는다. 수가 맞지 않으면 그쪽에서 던다
        unsure, skipped = max(unsure + skipped, 0), 0
    return {**r, "total": len(items), "solved": solved, "unsure": unsure, "skipped": skipped, "held": sorted([*held, *solver], key=lambda h: h["no"]), "ok": ok}


def _sheet(a: dict, tries: int = 2) -> list[dict] | None:
    """지금의 문제지(문항 전부). 읽지 못하면 한 번 더 해 보고, 그래도 안 되면 None."""
    for _ in range(tries):
        try:
            return tukddak.rows("worksheet_sheet_items", select=COLUMNS, sheet_id=f"eq.{a['sheet_id']}", order="display_order.asc", limit="300")
        except Exception:  # noqa: BLE001  (문항은 이미 바뀌었다. 결과 카드를 맞추지 못한 것으로 이 일을 실패로 만들지 않는다)
            log.warning("item edit: sheet not re-read for task %s", a["task_id"])
    return None


def _settle(a: dict, changes: dict) -> dict | str:
    """고치라는 요청의 답을 받지 못했을 때: 그 문항을 다시 읽어, 우리가 넣은 내용이면 그 행을, 읽었을 때 그대로면 "unchanged" 를, 가릴 수 없으면 "unknown" 을 준다."""
    try:
        got = tukddak.rows("worksheet_sheet_items", select=COLUMNS, id=f"eq.{a['item_id']}", limit="1")
    except Exception:  # noqa: BLE001
        return "unknown"
    if not got:
        return "unknown"
    row = got[0]
    if row.get("updated_at") == a["expected_updated_at"]:
        return "unchanged"
    ours = all(row.get(k) == v for k, v in changes.items() if k in COLUMNS.split(",") and k != "updated_at")
    return row if ours else "unknown"


def _mark_edited(a: dict) -> None:
    """이 자료의 문항이 바뀌었다(바뀌었을 수 있다)고 적어 둔다. 고치기 전의 문항으로 만든 학교 시험지 양식 PDF 를 더 내주지 않는다."""
    mark = db.jsonb({"items_edited": True})
    db.q("update tasks set outcome = outcome || cast(:m as jsonb) where id=:i and user_id=:u and outcome is not null", m=mark, i=a["task_id"], u=db.uid())
    db.q("""update messages m set meta = m.meta || cast(:m as jsonb) from threads t
            where t.id = m.thread_id and t.user_id=:u and m.role='event' and m.meta->>'kind'='generation_done' and m.meta->>'task_id'=:i""",
         m=mark, u=db.uid(), i=str(a["task_id"]))


def review_without_sheet(r: dict, a: dict, row: dict) -> dict:
    """문제지를 다시 읽지 못했을 때의 확인 결과. 바꾼 문항의 옛 결과만 내리고(더는 맞는 말이 아니다) 새로 풀어 본 결과를 올린다. 다른 문항의 것은 그대로 둔다.
    그 문항 하나에서 보이는 흠(같은 선지, 정답표)은 넣은 문항(row)으로 다시 가린다. 다른 문항과 겹치는지는 여기서 알 수 없다."""
    key = a["item_id"]
    flaw = itemcheck.structural([row]).get(1)
    held = [h for h in r.get("held") or [] if h.get("id") != key]
    ok = [x for x in r.get("ok") or [] if x.get("id") != key]
    unsure = int(r.get("unsure") or 0)
    listed = len(held) + len(ok) < len(r.get("held") or []) + len(r.get("ok") or [])
    if not listed and unsure and (a.get("was_solvable") or not int(r.get("skipped") or 0)):
        unsure -= 1
    check = a.get("check") or {}
    if flaw:
        held.append({"no": a["number"], "id": key, "fp": a.get("applied_fp"), **flaw})
    elif check.get("state") == "held":
        held.append({"no": a["number"], "id": key, "fp": a.get("applied_fp"), "kind": check.get("kind") or "answer", "why": check["why"]})
    elif check.get("state") == "ok":
        ok.append({"id": key, "fp": a.get("applied_fp")})
    elif check.get("state") == "unsure":
        unsure += 1
    solved = len(ok) + sum(1 for h in held if h.get("kind") in SOLVED_KINDS)
    skipped = int(r.get("total") or 0) - (len(held) - (solved - len(ok))) - solved - unsure
    if skipped < 0:
        unsure, skipped = max(unsure + skipped, 0), 0
    return {**r, "solved": solved, "unsure": unsure, "skipped": skipped, "held": sorted(held, key=lambda h: h["no"]), "ok": ok}


def _refresh_outcome(a: dict, row: dict) -> None:
    """결과 카드에 남은 것을 고친 문항에 맞춘다: 첫 문항 미리보기, 확인 결과('한 번 확인해 주세요'와 풀어 본 수), 머리말.
    결과 카드는 두 곳에 있다. 맡긴 일(tasks.outcome)과 대화에 남은 결과 메시지(그 메시지에 적힌 값으로 그린다). 둘 다 고친다."""
    with db.transaction():      # 같은 자료의 카드 두 장을 잇달아 누르면 두 일이 같은 결과를 읽고 서로를 덮어쓴다. 읽을 때 그 줄을 잡아 둔다
        _refresh_locked(a, row)


def _refresh_locked(a: dict, row: dict) -> None:
    task = db.one("select outcome from tasks where id=:i and user_id=:u for update", i=a["task_id"], u=db.uid())
    o = dict((task or {}).get("outcome") or {})
    if not o:
        return
    a = {**a, "applied_fp": itemcheck.fingerprint(row)}
    # 결과는 방금 넣은 문항이 아니라 지금의 문제지로 맞춘다(같은 문항을 뒤에 또 바꾼 일이 먼저 끝났을 수 있다). 읽지 못하면 첫 문항 미리보기만 넣은 문항으로 맞추고
    # 확인 결과는 그대로 둔다(문항 보기는 내용이 달라진 문항의 표시를 스스로 내린다)
    items = _sheet(a)
    changed: dict = {"items_edited": True}      # 학교 시험지 양식 PDF 는 고치기 전의 문항으로 만든 파일이다(mockexam.school_paper 가 더 내주지 않는다)
    swaps: list[tuple[str, str]] = []           # 대화 모델이 읽는 결과 메시지의 글에서 바꿀 곳(머리말, 문항 확인 줄)
    if items:
        changed["first"] = generation.view_items(items[:1], "variant")[0]
    elif a["number"] == 1:
        changed["first"] = generation.view_items([row], "variant")[0]
    r = o.get("review")
    unchecked = not isinstance(r, dict)
    if unchecked and a.get("check") and items:      # 문항 확인 없이 만든 자료다. 새로 풀어 본 이 문항의 결과부터 적어 둔다(나머지는 풀어 보지 않은 문항이다)
        r = {"total": len(items), "solved": 0, "unsure": 0, "skipped": len(items), "calls": 0, "sec": 0, "held": [], "ok": []}
    if isinstance(r, dict):
        new = review_after(r, a, items) if items else review_without_sheet(r, a, row)
        unit = o.get("unit") or "문항"
        was, now = itemcheck.headline(r, unit), itemcheck.headline(new, unit)
        head = str(o.get("headline") or "")      # 머리말의 "N문항은 한 번 확인해 주세요(3번)."도 지금의 보류에 맞춘다
        if head and (not was or head.endswith(was)):
            changed["headline"] = ((head[:-len(was)].rstrip() if was else head) + (" " + now if now else "")).strip()
            swaps.append((head, changed["headline"]))
        swaps.append(("" if unchecked else itemcheck.facts(r), itemcheck.facts(new)))
        changed["review"] = new
    o.update(changed)
    db.q("update tasks set outcome=cast(:o as jsonb), result=coalesce(:h, result), updated_at=now() where id=:i and user_id=:u",
         o=db.jsonb(o), h=o.get("headline"), i=a["task_id"], u=db.uid())
    for m in db.q("""select m.id, m.content from messages m join threads t on t.id = m.thread_id
                     where t.user_id=:u and m.role='event' and m.meta->>'kind'='generation_done' and m.meta->>'task_id'=:i""", u=db.uid(), i=str(a["task_id"])):
        content = m["content"]
        for old, fresh in swaps:
            if old and old != fresh and content.count(old) == 1:
                content = content.replace(old, fresh)
            elif not old and fresh and fresh not in content:      # 전에는 없던 줄이다(문항 확인 없이 만든 자료)
                content += "\n" + fresh
        db.q("update messages set meta = meta || cast(:c as jsonb), content=:t where id=:i", c=db.jsonb(changed), t=content, i=m["id"])
