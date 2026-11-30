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

    def complete_json(self, *, instructions: str, input: str, schema: dict, small: bool = True) -> dict: ...


class OpenAILLM:
    is_fake = False

    def __init__(self) -> None:
        self.client = openai_client(timeout=180)
        via = "OpenGateway" if settings.llm_base_url else "OpenAI"
        self.name = f"{settings.llm_model} ({via})"

    def stream(self, *, instructions: str, input: list[dict], tools: list[dict]) -> Iterator[tuple[str, Any]]:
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
                try:
                    args = json.loads(item.arguments or "{}")
                except json.JSONDecodeError:
                    args = {"_raw": item.arguments}
                calls.append(ToolCall(item.call_id, item.name, args))
        raw = [item.model_dump(exclude_none=True) for item in resp.output]
        yield ("done", LLMResult(resp.output_text or "", calls, raw))

    def complete_json(self, *, instructions: str, input: str, schema: dict, small: bool = True) -> dict:
        resp = self.client.responses.create(
            model=wire_model(settings.llm_small_model if small else settings.llm_model),
            instructions=instructions,
            input=input,
            text={"format": {"type": "json_schema", "name": "out", "strict": True, "schema": schema}},
        )
        return json.loads(resp.output_text)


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

    def complete_json(self, *, instructions: str, input: str, schema: dict, small: bool = True) -> dict:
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
