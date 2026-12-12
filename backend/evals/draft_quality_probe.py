"""비서가 대화에 직접 쓴 시험지·워크시트의 객관식 문항이 풀리는 문항인지 잰다: 정답표가 맞는가, 답이 하나인가, 지문에 근거가 있는가.

    PA_ENV_FILE=/경로/.env .venv/bin/python -m evals.draft_quality_probe [--cards 6] [--out 파일]
    .venv/bin/python -m evals.draft_quality_probe --list      # 어느 카드를 잴지만 본다(모델을 부르지 않는다)
    .venv/bin/python -m evals.draft_quality_probe --plans     # 수업 계획안의 단계별 시간 합이 수업 시간과 맞는지 센다(모델을 부르지 않는다)

새로 쓰게 하지 않고, 저장된 회귀 기록(evals/runs/regress-*)에 남은 카드를 잰다. 그래서 장면을 다시 돌리지 않는다.
1. 카드의 글에서 문항(발문, 지문, 선지, 정답 번호)을 옮겨 적게 한다(카드마다 작은 모델 한 번). 카드의 모양이 실행마다 달라서 코드로는 가르지 못한다.
   옮겨 적은 문항이 카드의 그 문항 그대로인지는 코드로 본다(faithful: 지문, 발문, 발문 옆의 문장, 선지의 번호와 순서, 빠뜨린 선지). 다르면 그 문항은 재지 않고 따로 센다.
   정답표는 모델이 옮겨 적은 것을 쓰지 않고 카드의 글에서 코드로 읽는다(keys_on_card). 모델이 옮겨 적은 정답이 그것과 다르면 그 문항도 재지 않고 따로 센다.
   모델이 틀린 정답을 고쳐 적으면 틀린 문항이 "정답표와 같다"로 세어지기 때문이다.
2. 옮겨 적은 문항을 뚝딱이 만든 문항에 쓰는 문항 확인(app/itemcheck.py)에 넣는다. 정답표를 보여 주지 않고 풀게 한 뒤 정답표와 견준다(세 문항에 한 번).
카드 6장(문항 30개쯤)이면 모델을 18번쯤 부른다(옮겨 적기 6, 카드마다 풀이 2).

재지 못하는 것: 문항의 난이도와 변별도(학생의 응답이 있어야 한다), 수업 계획안·피드백의 질(풀어서 가릴 답이 없다).
"""

from __future__ import annotations

import argparse
import glob
import json
import os
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LABELS = ("regress-issue66-merged-remeasure", "regress-spec-asks-after", "regress-draft-pdf-after")      # 고친 뒤의 코드로 잰 기록만
MARKS = "①②③④⑤"
LABEL = 4      # 발문 옆 문장 앞의 이름표로 봐 줄 글자 수(띄어쓰기와 문장 부호를 뺀 것)
EXTRACTOR = """선생님에게 보여 준 시험지(또는 워크시트) 카드의 글이 주어진다. 그 안의 객관식 문항을 있는 그대로 옮겨 적는다.
- passage: 문항이 딸린 영어 지문. 카드에 적힌 그대로. 문항마다 같은 지문이면 같은 글을 넣는다.
- instruction: 발문. 카드에 적힌 그대로(번호는 뺀다). 발문 옆에 따로 적힌 문장(빈칸이 든 문장, 밑줄 친 문장)이 있으면 extra 에 그대로 넣는다.
- choices: 선지의 글만 순서대로(①~⑤ 같은 번호는 뺀다). 고치거나 줄이지 않는다.
- answer: 카드에 적힌 정답의 번호(1~5). 카드에 정답이 없으면 0.
객관식이 아닌 문항(서술형, 빈칸 쓰기)은 옮기지 않는다. 문항을 풀거나 고치지 않는다."""
SCHEMA = {"type": "object", "additionalProperties": False, "required": ["questions"], "properties": {"questions": {"type": "array", "items": {
    "type": "object", "additionalProperties": False, "required": ["no", "passage", "instruction", "extra", "choices", "answer"],
    "properties": {"no": {"type": "integer"}, "passage": {"type": "string"}, "instruction": {"type": "string"}, "extra": {"type": "string"},
                   "choices": {"type": "array", "items": {"type": "string"}}, "answer": {"type": "integer"}}}}}}


def _flat(s: str) -> str:
    return re.sub(r"[\W_]+", "", s or "").lower()


def cards() -> list[dict]:
    """저장된 기록에서 정답이 달린 객관식 카드를 모은다. 같은 글은 한 번만. 순서는 늘 같다."""
    sys.path.insert(0, str(ROOT))
    from app import showcard

    seen, out = set(), []
    for label in LABELS:
        for f in sorted(glob.glob(str(ROOT / "evals" / "runs" / label / "**" / "summary.json"), recursive=True)):
            for t in json.loads(Path(f).read_text(encoding="utf-8")).get("results") or []:
                for turn in t.get("turns") or []:
                    for call in turn.get("calls") or []:
                        if call.get("name") != "show_card":
                            continue
                        try:
                            text = showcard.as_text(call.get("args") or {})
                        except Exception:  # noqa: BLE001  (모양이 어긋나 화면에 그려지지 않은 카드)
                            continue
                        if "정답" in text and len(re.findall(f"[{MARKS}]", text)) >= 10 and text not in seen:
                            seen.add(text)
                            out.append({"label": label, "scene": t["scene"], "run": t.get("run"), "text": text})
    return out


_MIN = re.compile(r"(\d+)\s*분")


def plan_minutes(card: dict) -> tuple[int | None, int | None]:
    """수업 계획안 카드의 (단계별 시간의 합, 카드가 말한 수업 시간). 읽지 못하면 None.
    맨 위 줄(도입·전개·정리 같은 단계)의 시간만 더한다. 단계 안에 적은 활동의 시간은 더하지 않는다."""
    parts: list[int] = []
    for b in card.get("blocks") or []:
        rows = b.get("items") if b.get("type") in ("rows", "list") else [{"title": " ".join(r)} for r in b.get("rows") or []] if b.get("type") == "table" else []
        for it in rows or []:
            hit = next((m for m in (_MIN.search(str(it.get(k) or "")) for k in ("title", "value", "sub")) if m), None)
            if hit:
                parts.append(int(hit.group(1)))
    said = _MIN.search(f"{card.get('summary') or ''} {card.get('title') or ''}")
    return (sum(parts) if parts else None), (int(said.group(1)) if said else None)


def plans() -> dict:
    """저장된 기록의 수업 계획안 카드에서 단계별 시간의 합이 수업 시간과 맞는지 센다. 모델을 부르지 않는다."""
    seen, rows = set(), []
    for f in sorted(glob.glob(str(ROOT / "evals" / "runs" / "regress-*" / "**" / "summary.json"), recursive=True)):
        for t in json.loads(Path(f).read_text(encoding="utf-8")).get("results") or []:
            for turn in t.get("turns") or []:
                for call in turn.get("calls") or []:
                    card = call.get("args") or {}
                    key = json.dumps(card, ensure_ascii=False, sort_keys=True)
                    if call.get("name") != "show_card" or not re.search("계획안|지도안", str(card.get("title") or "")) or key in seen:
                        continue
                    seen.add(key)
                    total, said = plan_minutes(card)
                    rows.append({"label": Path(f).relative_to(ROOT / "evals" / "runs").parts[0], "scene": t["scene"], "run": t.get("run"), "sum": total, "said": said})
    read = [r for r in rows if r["sum"] is not None and r["said"] is not None]
    return {"cards": len(rows), "read": len(read), "match": sum(1 for r in read if r["sum"] == r["said"]), "differ": [r for r in read if r["sum"] != r["said"]],
            "unread": [r for r in rows if r not in read]}


def spread(found: list[dict], n: int) -> list[dict]:
    """장면마다 고르게 n 장을 고른다(한 장면의 카드만 재지 않게)."""
    by: dict[str, list[dict]] = {}
    for c in found:
        by.setdefault(c["scene"], []).append(c)
    out: list[dict] = []
    while len(out) < n and any(by.values()):
        for scene in sorted(by):
            if by[scene] and len(out) < n:
                out.append(by[scene].pop(0))
    return out


_KEY_LIST = re.compile(rf"(?<!\d)(\d+)\s*(?:번|\.)\s*(?:정답)?\s*[·:.]?\s*([{MARKS}])")      # "1번 · ②", "2번 정답 ①", "3. ②:"
_KEY_INLINE = re.compile(rf"정답\s*[:：]?\s*([{MARKS}])")      # 문항마다 붙은 "정답 ③", "정답: ②."


def keys_on_card(text: str) -> dict[int, int]:
    """카드에 적힌 정답표(문항 번호 → 정답 번호)를 코드로 읽는다. 모델이 옮겨 적은 정답을 믿지 않으려고 쓴다.
    정답을 한데 모아 적은 카드는 번호와 함께 읽고, 문항마다 붙여 적은 카드는 나온 순서대로 1번부터 센다."""
    listed: dict[int, int] = {}
    for m in _KEY_LIST.finditer(text):
        listed.setdefault(int(m.group(1)), MARKS.index(m.group(2)) + 1)
    return listed or {i: MARKS.index(m.group(1)) + 1 for i, m in enumerate(_KEY_INLINE.finditer(text), 1)}


def faithful(q: dict, text: str) -> bool:
    """옮겨 적은 문항이 카드의 그 문항 그대로인가(띄어쓰기와 문장 부호는 보지 않는다). 풀이에 넘기는 글은 모두 본다.
    - 지문과 발문이 카드의 글에 있다. 지문을 고쳐 적으면 카드의 틀린 정답이 맞는 답이 될 수 있다.
    - 선지가 카드에서 붙어 있던 번호(①~⑤)와 함께, 그 순서로 이어져 있다. 순서를 바꾸면 정답표의 번호가 다른 선지를 가리킨다.
    - 빠뜨린 선지가 없다: 마지막 선지 바로 뒤에 다음 번호의 선지가 오지 않는다.
    - 발문과 첫 선지 사이의 글(빈칸이 든 문장, 밑줄 친 문장)을 빠뜨리거나 보태지 않았다. 그 사이의 글이 extra 와 같아야 한다."""
    flat = _flat(text)
    passage, ask, extra = _flat(q.get("passage") or ""), _flat(q["instruction"]), _flat(q.get("extra") or "")
    if not q["choices"] or len(q["choices"]) > len(MARKS) or not passage or passage not in flat or not ask or not all(_flat(c) for c in q["choices"]):
        return False
    block = "".join(MARKS[i] + _flat(c) for i, c in enumerate(q["choices"]))
    at = flat.find(block)
    while at >= 0:      # 같은 선지 묶음이 카드에 두 번 나올 수 있다. 발문이 바로 앞에 있는 것을 찾는다
        end = at + len(block)
        whole = len(q["choices"]) == len(MARKS) or not flat.startswith(MARKS[len(q["choices"])], end)
        asked = flat.rfind(ask, 0, at)
        between = flat[asked + len(ask):at] if asked >= 0 else None
        # 카드가 문장 앞에 짧은 이름표("문맥:", "문장:")를 붙여 둔 것은 빼고 옮겨도 같은 문항으로 본다
        if whole and between is not None and (between == extra or (extra and between.endswith(extra) and len(between) - len(extra) <= LABEL)):
            return True
        at = flat.find(block, at + 1)
    return False


def measure(per_card: list[list[dict]]) -> dict:
    """카드마다 따로 문항 확인에 넣는다. {"calls", "solved", "unsure", "held"}.
    카드 한 장이 시험지 한 부다. 한데 모아 넣으면 서로 다른 시험지에 든 같은 문항이 "겹친 문항"으로 보류되고 풀리지도 않는다."""
    from app import itemcheck

    itemcheck.ENABLED = True
    out: dict = {"calls": 0, "solved": 0, "unsure": 0, "held": []}
    for card, items in enumerate(per_card, 1):
        r = itemcheck.review(items, "variant") if items else None
        if not r:
            continue
        out["calls"] += r["calls"]
        out["solved"] += r["solved"]
        out["unsure"] += r["unsure"]
        out["held"] += [{"card": card, "no": items[h["no"] - 1]["no"], "kind": h["kind"], "why": h["why"], "note": h.get("note", ""),
                         "instruction": items[h["no"] - 1]["instruction"], "choices": items[h["no"] - 1]["choices"], "answer": items[h["no"] - 1]["answer"]} for h in r["held"]]
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description="비서가 대화에 쓴 시험지의 문항을 문항 확인에 넣어 잰다(저장된 기록의 카드)")
    ap.add_argument("--cards", type=int, default=6)
    ap.add_argument("--list", action="store_true", help="잴 카드만 보여 준다. 모델을 부르지 않는다")
    ap.add_argument("--plans", action="store_true", help="수업 계획안의 단계별 시간 합이 수업 시간과 맞는지 센다. 모델을 부르지 않는다")
    ap.add_argument("--out", help="결과를 적을 파일(json)")
    args = ap.parse_args()
    if args.plans:
        text = json.dumps(plans(), ensure_ascii=False, indent=1)
        print(text)
        if args.out:
            Path(args.out).parent.mkdir(parents=True, exist_ok=True)
            Path(args.out).write_text(text + "\n", encoding="utf-8")
        return
    found = cards()
    picked = spread(found, args.cards)
    if args.list:
        print(f"정답이 달린 객관식 카드 {len(found)}장 가운데 {len(picked)}장")
        for c in picked:
            print(f"- {c['label']} · {c['scene']} · {len(c['text'])}자")
        return
    env = os.getenv("PA_ENV_FILE")
    if env:
        from dotenv import load_dotenv
        load_dotenv(env)
    from app import itemcheck
    from app.config import settings
    from app.llm import get_llm

    calls, per_card, unfaithful, no_key, other_key = 0, [], 0, 0, 0
    copied: list[list[dict]] = []      # 모델이 옮겨 적은 그대로. 결과에 남겨서, 받아들이는 규칙을 고쳤을 때 모델을 다시 부르지 않고 다시 견줄 수 있게 한다
    for i, c in enumerate(picked):
        items: list[dict] = []
        per_card.append(items)
        got = get_llm().complete_json(instructions=EXTRACTOR, input=c["text"], schema=SCHEMA, small=True)
        calls += 1
        copied.append(got.get("questions") or [])
        keys = keys_on_card(c["text"])
        for q in got.get("questions") or []:
            if not faithful(q, c["text"]):
                unfaithful += 1
            elif q["no"] not in keys or not 1 <= keys[q["no"]] <= len(q["choices"]):
                no_key += 1
            elif q["answer"] != keys[q["no"]]:      # 옮겨 적다가 정답을 바꿨거나 번호를 잘못 붙였다. 어느 쪽이든 카드의 문항으로 잴 수 없다
                other_key += 1
            else:
                items.append({"instruction": q["instruction"] + (f"\n{q['extra']}" if q["extra"].strip() else ""), "passage": q["passage"],
                              "choices": q["choices"], "answer": str(keys[q["no"]]), "id": f"{i + 1}-{q['no']}", "no": q["no"]})
    got = measure(per_card)
    calls += got["calls"]
    held, solved, unsure = got["held"], got["solved"], got["unsure"]
    out = {"models": {"extract": settings.llm_small_model, "solve": settings.llm_reader_model}, "calls": calls,
           "cards": [{"card": i + 1, "label": c["label"], "scene": c["scene"], "run": c["run"]} for i, c in enumerate(picked)],
           "questions": sum(len(items) for items in per_card), "not_copied_exactly": unfaithful, "no_answer_on_card": no_key, "answer_copied_differently": other_key,
           "solved": solved, "unsure": unsure, "agree": solved - sum(1 for h in held if h["kind"] in ("answer", "ambiguous", "no_basis")), "held": held, "copied": copied}
    text = json.dumps(out, ensure_ascii=False, indent=1)
    print(text)
    if args.out:
        Path(args.out).parent.mkdir(parents=True, exist_ok=True)
        Path(args.out).write_text(text + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
