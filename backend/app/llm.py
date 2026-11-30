"""모델 공급자 어댑터. 대화(스트리밍+도구)와 구조화 JSON 두 가지만 쓴다."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from typing import Any, Callable, Iterator, Protocol

from .config import openai_client, settings, wire_model


@dataclass
class ToolCall:
    call_id: str
    name: str
    arguments: dict[str, Any]


@dataclass
class LLMResult:
    text: str
    tool_calls: list[ToolCall] = field(default_factory=list)
    raw_items: list[dict[str, Any]] = field(default_factory=list)


class LLM(Protocol):
    name: str
    is_fake: bool

    def stream(self, *, instructions: str, input: list[dict], tools: list[dict]) -> Iterator[tuple[str, Any]]:
        """("text", delta) 를 여러 번, 마지막에 ("done", LLMResult) 를 낸다."""

    def complete_json(self, *, instructions: str, input: str, schema: dict, small: bool = True, model: str | None = None) -> dict: ...


def _is_openai_model(model: str) -> bool:
    return "/" not in model or model.startswith("openai/")


def to_chat_messages(instructions: str, items: list[dict]) -> list[dict]:
    """Responses 형식의 입력 항목을 Chat Completions 메시지로 바꾼다.
    연달아 나온 function_call 은 assistant 메시지 하나의 tool_calls 로 묶는다. 추론 항목은 버린다."""
    msgs: list[dict] = [{"role": "system", "content": instructions}]
    for it in items:
        t = it.get("type")
        if t == "function_call":
            call = {"id": it["call_id"], "type": "function", "function": {"name": it["name"], "arguments": it.get("arguments") or "{}"}}
            if msgs and msgs[-1]["role"] == "assistant" and msgs[-1].get("tool_calls") is not None and not msgs[-1].get("_closed"):
                msgs[-1]["tool_calls"].append(call)
            elif msgs and msgs[-1]["role"] == "assistant" and "tool_calls" not in msgs[-1]:
                msgs[-1]["tool_calls"] = [call]   # 같은 응답에서 글과 도구 호출이 함께 나온 경우
            else:
                msgs.append({"role": "assistant", "content": None, "tool_calls": [call]})
        elif t == "function_call_output":
            if msgs and msgs[-1]["role"] == "assistant":
                msgs[-1]["_closed"] = True
            msgs.append({"role": "tool", "tool_call_id": it["call_id"], "content": it.get("output") or ""})
        elif it.get("role") in ("user", "assistant"):
            last = msgs[-1]
            if last["role"] == it["role"] and "tool_calls" not in last and last["role"] != "system":
                last["content"] = (last.get("content") or "") + "\n\n" + (it.get("content") or "")   # 같은 역할이 이어지면 합친다
            else:
                msgs.append({"role": it["role"], "content": it.get("content") or ""})
    for m in msgs:
        m.pop("_closed", None)
    return msgs


def _strip_fence(text: str) -> str:
    m = re.search(r"\{.*\}", text, re.S)
    return m.group(0) if m else text


class OpenAILLM:
    """게이트웨이(또는 OpenAI) 어댑터. OpenAI 모델은 Responses API, 그 밖(Claude, Gemini 등)은
    Chat Completions 로 부른다. 게이트웨이에서 비 OpenAI 모델은 Responses 스트리밍이 깨진다(2026-12-01 확인)."""

    is_fake = False

    def __init__(self) -> None:
        self.client = openai_client(timeout=180)
        via = "OpenGateway" if settings.llm_base_url else "OpenAI"
        self.name = f"{settings.llm_model} ({via})"

    # ---- 대화
    def stream(self, *, instructions: str, input: list[dict], tools: list[dict]) -> Iterator[tuple[str, Any]]:
        if _is_openai_model(settings.llm_model):
            yield from self._stream_responses(instructions, input, tools)
        else:
            yield from self._stream_chat(instructions, input, tools)

    def _stream_responses(self, instructions: str, input: list[dict], tools: list[dict]) -> Iterator[tuple[str, Any]]:
        kwargs: dict[str, Any] = dict(model=wire_model(settings.llm_model), instructions=instructions, input=input)
        if tools:
            kwargs["tools"] = tools
        if settings.llm_effort:
            kwargs["reasoning"] = {"effort": settings.llm_effort}
        with self.client.responses.stream(**kwargs) as s:
            for ev in s:
                if ev.type == "response.output_text.delta":
                    yield ("text", ev.delta)
            resp = s.get_final_response()
        calls = []
        for item in resp.output:
            if item.type == "function_call":
                calls.append(ToolCall(item.call_id, item.name, _parse_args(item.arguments)))
        raw = [item.model_dump(exclude_none=True) for item in resp.output]
        yield ("done", LLMResult(resp.output_text or "", calls, raw))

    def _stream_chat(self, instructions: str, input: list[dict], tools: list[dict]) -> Iterator[tuple[str, Any]]:
        kwargs: dict[str, Any] = dict(model=settings.llm_model, messages=to_chat_messages(instructions, input),
                                      stream=True, max_tokens=4000)
        if tools:
            kwargs["tools"] = [{"type": "function", "function": {"name": t["name"], "description": t["description"],
                                                                 "parameters": t["parameters"]}} for t in tools]
        text, acc = "", {}
        for chunk in self.client.chat.completions.create(**kwargs):
            if not chunk.choices:
                continue
            d = chunk.choices[0].delta
            if d.content:
                text += d.content
                yield ("text", d.content)
            for tc in d.tool_calls or []:
                e = acc.setdefault(tc.index, {"id": "", "name": "", "args": ""})
                e["id"] = tc.id or e["id"]
                if tc.function:
                    e["name"] = tc.function.name or e["name"]
                    e["args"] += tc.function.arguments or ""
        calls = [ToolCall(e["id"], e["name"], _parse_args(e["args"])) for _, e in sorted(acc.items())]
        raw: list[dict] = []
        if text and calls:
            raw.append({"role": "assistant", "content": text})
        raw += [{"type": "function_call", "call_id": c.call_id, "name": c.name,
                 "arguments": json.dumps(c.arguments, ensure_ascii=False)} for c in calls]
        yield ("done", LLMResult(text, calls, raw))

    # ---- 구조화 출력
    def complete_json(self, *, instructions: str, input: str, schema: dict, small: bool = True, model: str | None = None) -> dict:
        model = model or (settings.llm_small_model if small else settings.llm_model)
        if _is_openai_model(model):
            resp = self.client.responses.create(
                model=wire_model(model), instructions=instructions, input=input,
                text={"format": {"type": "json_schema", "name": "out", "strict": True, "schema": schema}},
            )
            return json.loads(resp.output_text)
        r = self.client.chat.completions.create(
            model=model, max_tokens=4000,
            messages=[{"role": "system", "content": instructions + "\nJSON 만 출력한다."}, {"role": "user", "content": input}],
            response_format={"type": "json_schema", "json_schema": {"name": "out", "strict": True, "schema": schema}},
        )
        return json.loads(_strip_fence(r.choices[0].message.content or "{}"))


def _parse_args(raw: str | None) -> dict[str, Any]:
    try:
        v = json.loads(raw or "{}")
        return v if isinstance(v, dict) else {"_raw": raw}
    except json.JSONDecodeError:
        return {"_raw": raw}


# ---------------------------------------------------------------------------
# 가짜 모델: 키가 없을 때와 자동 테스트에서 쓴다. 규칙 몇 개로 도구 호출을 흉내 낸다.
# ---------------------------------------------------------------------------

Rule = Callable[[str, list[dict]], "LLMResult | None"]


class FakeLLM:
    is_fake = True
    name = "fake"

    def __init__(self) -> None:
        self.json_responses: list[dict] = []   # 테스트가 채워 넣는다
        self.rules: list[Rule] = [_rule_remember, _rule_calendar_add, _rule_invite, _rule_web]
        self._n = 0

    def _next_id(self) -> str:
        self._n += 1
        return f"fake_call_{self._n}"

    def stream(self, *, instructions: str, input: list[dict], tools: list[dict]) -> Iterator[tuple[str, Any]]:
        last = input[-1] if input else {}
        if last.get("type") == "function_call_output":
            out = json.loads(last.get("output") or "{}")
            if out.get("status") == "approval_required":
                text = "승인 카드를 띄웠어요. 승인하시면 진행할게요."
            elif out.get("status") == "error":
                text = f"처리하지 못했어요: {out.get('message')}"
            else:
                text = "처리했어요."
            yield from _emit(text)
            yield ("done", LLMResult(text))
            return
        user_text = next((m["content"] for m in reversed(input) if m.get("role") == "user"), "")
        for rule in self.rules:
            res = rule(user_text, input)
            if res is not None:
                for tc in res.tool_calls:
                    tc.call_id = self._next_id()
                res.raw_items = [
                    {"type": "function_call", "call_id": tc.call_id, "name": tc.name, "arguments": json.dumps(tc.arguments, ensure_ascii=False)}
                    for tc in res.tool_calls
                ]
                yield ("done", res)
                return
        text = "(가짜 모델) 네, 알겠어요."
        yield from _emit(text)
        yield ("done", LLMResult(text))

    def complete_json(self, *, instructions: str, input: str, schema: dict, small: bool = True, model: str | None = None) -> dict:
        if self.json_responses:
            return self.json_responses.pop(0)
        props = schema.get("properties", {})
        return {k: ([] if v.get("type") == "array" else "") for k, v in props.items()}


def _emit(text: str) -> Iterator[tuple[str, Any]]:
    for i in range(0, len(text), 8):
        yield ("text", text[i : i + 8])


def _rule_remember(text: str, _input: list[dict]) -> LLMResult | None:
    m = re.search(r"(.+?)(?:라고|을|를)?\s*기억해", text)
    if not m:
        return None
    return LLMResult("", [ToolCall("", "memory_remember", {"content": m.group(1).strip(), "kind": "preference"})])


def _rule_calendar_add(text: str, _input: list[dict]) -> LLMResult | None:
    if "잡아줘" not in text or "초대" in text:
        return None
    return LLMResult("", [ToolCall("", "calendar_add_event", {
        "summary": "치과" if "치과" in text else "일정",
        "start": "2030-01-02T15:00:00+09:00", "end": "2030-01-02T16:00:00+09:00"})])


def _rule_invite(text: str, _input: list[dict]) -> LLMResult | None:
    if "초대" not in text:
        return None
    return LLMResult("", [ToolCall("", "calendar_invite", {
        "summary": "저녁 약속", "start": "2030-01-03T19:00:00+09:00", "end": "2030-01-03T21:00:00+09:00",
        "attendees": ["friend@example.com"]})])


def _rule_web(text: str, _input: list[dict]) -> LLMResult | None:
    m = re.search(r"(https?://\S+)", text)
    if not m:
        return None
    return LLMResult("", [ToolCall("", "web_fetch", {"url": m.group(1)})])


_llm: LLM | None = None


def get_llm() -> LLM:
    global _llm
    if _llm is None:
        _llm = OpenAILLM() if settings.llm_provider == "openai" else FakeLLM()
    return _llm


def set_llm(llm: LLM) -> None:
    global _llm
    _llm = llm
