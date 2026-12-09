"""보여 주는 카드: 답의 내용을 표, 목록, 눌러 보는 줄로 담아 보여 준다 (도구 show_card).

지금까지 카드는 비서가 한 일(일정 넣기, 메모 저장)과 확인에만 붙었고, 답의 내용은 말풍선의 글로만 나갔다.
이 도구는 모델이 내용을 카드 한 장에 담게 한다. 카드는 머리(제목, 그림, 한 줄)와 부품 한 개에서 네 개로 이루어진다.
부품은 네 가지다: 표(table), 목록(list), 눌러 보는 줄(rows), 덧붙이는 말(note). 모양과 근거는 docs/demo/dynamic-cards-mockup/ 에 있다.

- 모델이 준 값은 그대로 화면에 가지 않는다. 여기서 인자 규칙에 맞는지 보고(problems), 맞지 않으면 무엇이 틀렸는지를 도구 결과로 돌려준다.
  모델은 그것을 보고 고쳐서 다시 부른다. 화면은 규칙에 맞는 값만 받는다.
- 카드의 글에는 이모지를 싣지 않는다(clean). 답의 글에서 이모티콘을 쓰지 않기로 한 것과 같다(app/voice.py).
- 카드의 내용은 글로도 남긴다(as_text). 비서의 답에 붙은 카드는 메시지의 글이 아니라 도구를 부른 기록에 있어서,
  그대로 두면 지난 이야기 찾기(segments.recall)와 오래된 턴의 모델 입력에서 카드의 내용이 빠진다.
"""

from __future__ import annotations

import json
import re
from typing import Any

SLACK = 2      # 글자 수 상한은 모델에게 주는 길잡이다. 조금 넘겼다고 다시 부르게 하지 않고(한 걸음이 더 든다), 이 배수를 넘겨야 돌려보낸다
MAX_CARD_CHARS = 6000     # 한 카드의 인자 전체. 중첩 부품이 대화 기록의 24,000자 예산을 혼자 밀어내지 않게 한다
ICONS = ("note", "list", "calendar", "search", "globe", "pencil", "bell", "sun", "clip", "brain")

_TABLE = {
    "type": "object", "additionalProperties": False, "required": ["type", "rows"],
    "properties": {
        "type": {"const": "table"},
        "columns": {"type": "array", "minItems": 2, "maxItems": 4, "items": {"type": "string", "maxLength": 12},
                    "description": "열 이름. 첫 열은 항목의 이름이다. 첫 열에 이름이 필요 없으면 빈 글자를 넣는다. 이름과 값 두 열뿐이면 columns 를 뺀다(머리줄 없이 놓인다)"},
        "rows": {"type": "array", "minItems": 1, "maxItems": 12,
                 "items": {"type": "array", "minItems": 2, "maxItems": 4, "items": {"type": "string", "maxLength": 40}},
                 "description": "줄마다 열의 수만큼 값을 넣는다. 첫 값은 그 줄의 이름이다. 값이 없는 칸에는 '–' 를 넣는다"},
    },
}
_LIST = {
    "type": "object", "additionalProperties": False, "required": ["type", "items"],
    "properties": {
        "type": {"const": "list"},
        "numbered": {"type": "boolean", "description": "순서가 있거나 선생님이 번호로 고를 것이면 true"},
        "items": {"type": "array", "minItems": 1, "maxItems": 20,
                  "items": {"type": "object", "additionalProperties": False, "required": ["title"],
                            "properties": {"title": {"type": "string", "maxLength": 40}, "text": {"type": "string", "maxLength": 200}}}},
        "show": {"type": "integer", "minimum": 1, "description": "처음에 보일 개수. 나머지는 '모두 보기'를 눌러야 보인다. 빼면 모두 보인다"},
    },
}
_NOTE = {
    "type": "object", "additionalProperties": False, "required": ["type", "text"],
    "properties": {"type": {"const": "note"}, "text": {"type": "string", "maxLength": 200}},
}
_LEAVES = [_TABLE, _LIST, _NOTE]
_ROWS = {
    "type": "object", "additionalProperties": False, "required": ["type", "items"],
    "properties": {
        "type": {"const": "rows"},
        "numbered": {"type": "boolean", "description": "선생님이 번호로 고를 후보이면 true"},
        "items": {"type": "array", "minItems": 1, "maxItems": 12,
                  "items": {"type": "object", "additionalProperties": False, "required": ["title", "detail"],
                            "properties": {
                                "title": {"type": "string", "maxLength": 30},
                                "sub": {"type": "string", "maxLength": 60, "description": "제목 아래 한 줄"},
                                "value": {"type": "string", "maxLength": 12, "description": "오른쪽 끝에 놓이는 짧은 값(예: 8문제)"},
                                "detail": {"type": "array", "minItems": 1, "maxItems": 3, "items": {"anyOf": _LEAVES},
                                           "description": "줄을 누르면 펼쳐지는 내용. 표(table), 목록(list), 덧붙이는 말(note)만 넣는다"}}}},
        "show": {"type": "integer", "minimum": 1, "description": "처음에 보일 개수. 나머지는 '모두 보기'를 눌러야 보인다. 빼면 모두 보인다"},
    },
}

PARAMETERS: dict[str, Any] = {
    "type": "object", "additionalProperties": False, "required": ["title", "blocks"],
    "properties": {
        "title": {"type": "string", "maxLength": 30, "description": "카드의 제목"},
        "icon": {"type": "string", "enum": list(ICONS), "description": "제목 옆의 그림. 빼면 note"},
        "summary": {"type": "string", "maxLength": 80, "description": "제목 아래 한 줄. 무엇을 기준으로 한 내용인지 적는다"},
        "blocks": {"type": "array", "minItems": 1, "maxItems": 4, "items": {"anyOf": [*_LEAVES, _ROWS]},
                   "description": "카드에 위에서 아래로 놓이는 부품. table 은 항목마다 값이 있어 나란히 견줄 때, list 는 이름이나 문장을 위에서 아래로 훑을 때, "
                                  "rows 는 하나씩 눌러서 더 볼 때, note 는 눈여겨볼 한 가지를 짚을 때 쓴다. 번호만 매긴 이름은 table 이 아니라 numbered 인 list 에 담는다. "
                                  "rows 는 줄을 눌렀을 때 새로 볼 내용이 있을 때만 쓴다. 줄의 제목과 값을 되풀이할 뿐이면 list 나 table 에 담는다"},
    },
}

def _for_model(schema: Any) -> Any:
    """모델에 내놓는 인자 규칙. 여기서 쓰는 규칙 가운데 모델 제공자마다 받는 것이 다른 둘을 바꾼다:
    const 는 값이 하나인 enum 으로 적고, additionalProperties 는 뺀다(받지 않는 값은 서버가 걸러 알려 준다)."""
    if isinstance(schema, list):
        return [_for_model(x) for x in schema]
    if not isinstance(schema, dict):
        return schema
    out = {k: _for_model(v) for k, v in schema.items() if k not in ("additionalProperties", "const")}
    if "const" in schema:
        out |= {"type": "string", "enum": [schema["const"]]}
    return out


MODEL_PARAMETERS: dict[str, Any] = _for_model(PARAMETERS)

DESCRIPTION = (
    "답의 내용을 카드 한 장으로 보여 준다. 글로 적으면 말풍선이 길어지는 내용에 쓴다: 넷 이상의 항목, 항목마다 값이 둘 넘게 있어 견줘 볼 것, "
    "항목마다 더 볼 내용이 있어 하나씩 눌러 볼 것. 선생님이 모양을 말했을 때도 쓴다(\"표로\", \"카드로\", \"보기 좋게\", \"다른 카드로\"). "
    "한두 문장으로 끝나는 답, 마음을 받는 말, 조언과 설명, 한 줄씩이면 되는 셋 이하의 후보에는 쓰지 않는다. "
    "내가 한 일(일정 넣기, 메모 저장, 확인 카드)을 알리는 데에도 쓰지 않는다. 그런 일은 그 도구가 카드를 붙인다. "
    "카드에는 도구 결과와 대화에 있는 내용만 담는다. 카드 위에는 한 문장만 말하고, 카드에 담은 내용을 글로 다시 읊지 않는다. "
    "카드가 여러 장 필요하면 장마다 한 번씩 부른다. 선생님이 다른 모양을 원하면 같은 내용을 빠짐없이 다른 부품에 담아 다시 부른다. "
    "카드의 글에 이모지를 쓰지 않는다."
)

# 이모지와 그 뒤에 붙는 꾸밈 글자. app/voice.py 의 말투 검사가 이모지로 세는 범위와 같다.
_EMOJI = re.compile(r"(?![✓✗✔✘])[\U0001F300-\U0001FAFF☀-➿️‍]")  # 텍스트 정오 기호는 사실 값이므로 보존한다


def _kind(v: Any) -> str:
    if isinstance(v, bool):
        return "boolean"
    if isinstance(v, int):
        return "integer"
    return {str: "string", list: "array", dict: "object"}.get(type(v), type(v).__name__)


def _check(schema: dict, v: Any, at: str) -> list[str]:
    """인자 규칙에 쓰인 것만 본다: type, const, enum, required, properties, additionalProperties, items, minItems, maxItems, maxLength, minimum, anyOf."""
    if "anyOf" in schema:
        tries = [_check(s, v, at) for s in schema["anyOf"]]
        if any(not t for t in tries):
            return []
        # 종류(type 값)가 같은 갈래의 잘못만 알려 준다. 그래야 모델이 무엇을 고칠지 안다.
        kinds = [s["properties"]["type"]["const"] for s in schema["anyOf"]]
        mine = v.get("type") if isinstance(v, dict) else None
        return tries[kinds.index(mine)] if mine in kinds else [f"{at}: type 은 {', '.join(kinds)} 가운데 하나여야 한다"]
    if "const" in schema:
        return [] if v == schema["const"] else [f"{at}: {schema['const']} 이어야 한다"]
    kind = _kind(v)
    if schema.get("type") and schema["type"] != kind:
        return [f"{at}: {schema['type']} 이어야 하는데 {kind} 이다"]
    out: list[str] = []
    if kind == "string" and v.strip() and not clean(v).strip():
        out.append(f"{at}: 이모지를 빼면 빈 값이다. 뜻을 글로 풀어 쓴다")
    if "enum" in schema and v not in schema["enum"]:
        out.append(f"{at}: {', '.join(schema['enum'])} 가운데 하나여야 한다")
    if "maxLength" in schema and len(v) > schema["maxLength"] * SLACK:
        out.append(f"{at}: {schema['maxLength']}자를 넘는다({len(v)}자). 줄여 쓴다")
    if "minimum" in schema and v < schema["minimum"]:
        out.append(f"{at}: {schema['minimum']} 이상이어야 한다")
    if kind == "array":
        if len(v) < schema.get("minItems", 0):
            out.append(f"{at}: {schema['minItems']}개 이상이어야 한다")
        if "maxItems" in schema and len(v) > schema["maxItems"]:
            out.append(f"{at}: {schema['maxItems']}개를 넘는다({len(v)}개)")
        if "items" in schema:
            for i, x in enumerate(v):
                out += _check(schema["items"], x, f"{at}[{i}]")
    if kind == "object":
        out += [f"{at}: {k} 가 없다" for k in schema.get("required", []) if k not in v]
        for k, x in v.items():
            if k in schema.get("properties", {}):
                out += _check(schema["properties"][k], x, f"{at}.{k}")
            elif schema.get("additionalProperties") is False:
                out.append(f"{at}: {k} 는 받지 않는 값이다")
        # 인자 규칙으로 적을 수 없는 것: 표의 줄마다 값의 수가 열의 수와 같다. columns 가 없으면 줄마다 값은 둘이다.
        if v.get("type") == "table" and isinstance(v.get("rows"), list):
            n = len(v["columns"]) if isinstance(v.get("columns"), list) else 2
            out += [f"{at}.rows[{i}]: 값이 {len(r)}개인데 열은 {n}개다" for i, r in enumerate(v["rows"]) if isinstance(r, list) and len(r) != n]
    return out


def problems(args: Any) -> list[str]:
    """카드의 값이 인자 규칙을 어긴 곳. 비어 있으면 화면이 그릴 수 있는 카드다."""
    bad = _check(PARAMETERS, args, "카드")
    if not bad and len(json.dumps(args, ensure_ascii=False)) > MAX_CARD_CHARS:
        bad.append(f"카드: 인자 전체가 {MAX_CARD_CHARS}자를 넘는다. 내용을 나누어 카드마다 다시 부른다")
    return bad


def clean(v: Any) -> Any:
    """카드의 글에서 이모지를 뺀다. 빼고 남은 빈칸은 하나로 줄인다."""
    if isinstance(v, str):
        return re.sub(r" {2,}", " ", _EMOJI.sub("", v)).strip() if _EMOJI.search(v) else v
    if isinstance(v, list):
        return [clean(x) for x in v]
    if isinstance(v, dict):
        return {k: clean(x) for k, x in v.items()}
    return v


def _block_text(b: dict) -> list[str]:
    if b["type"] == "table":
        head = [" | ".join(b["columns"])] if b.get("columns") else []
        return head + [" | ".join(r) for r in b["rows"]]
    if b["type"] == "note":
        return [b["text"]]
    if b["type"] == "list":
        return [f"{f'{i}. ' if b.get('numbered') else '- '}{it['title']}" + (f": {it['text']}" if it.get("text") else "") for i, it in enumerate(b["items"], 1)]
    out = []
    for i, it in enumerate(b["items"], 1):      # rows: 줄과, 줄을 눌러야 보이는 내용까지
        head = " · ".join(x for x in (it["title"], it.get("sub"), it.get("value")) if x)
        inner = "; ".join(line for d in it["detail"] for line in _block_text(d))
        out.append(f"{f'{i}. ' if b.get('numbered') else '- '}{head}" + (f" ({inner})" if inner else ""))
    return out


def as_text(card: dict) -> str:
    """카드 한 장의 내용을 글로. 지난 이야기 찾기와, 도구 기록을 다시 싣지 않는 오래된 턴의 모델 입력에 쓴다."""
    head = card["title"] + (f" ({card['summary']})" if card.get("summary") else "")
    lines = [line.replace("\n", ", ") for b in card["blocks"] for line in _block_text(b)]
    return f"[보여 준 카드: {head}] " + " / ".join(lines)


def shown(tools: list[dict] | None) -> str:
    """비서의 답 하나에 붙은 보여 주는 카드를 모두 글로. 없으면 빈 글자."""
    return " ".join(as_text(t["card"]) for t in tools or [] if (t.get("card") or {}).get("kind") == "show")


def show(args: dict) -> dict:
    """도구의 일: 값을 확인하고, 화면이 그릴 카드로 돌려준다."""
    bad = problems(args)
    if bad:
        # 화면에는 아무것도 남기지 않는다(Chat.tsx 의 ToolLines 가 이 도구의 줄을 그리지 않는다). 모델이 고쳐서 다시 부르면 그 카드만 보인다.
        return {"status": "error", "message": "카드를 그리지 못했다. 아래를 고쳐서 show_card 를 다시 부른다(선생님께 이 일을 말하지 않는다).\n- " + "\n- ".join(bad[:8])}
    card = clean(args)
    return {"status": "ok", "shown": "카드가 답에 붙어 화면에 보인다. 카드에 담은 내용을 글로 다시 읊지 않는다.",
            "ui_summary": f"카드로 정리했어요 · {card['title']}", "ui_card": {"kind": "show", **card}}
