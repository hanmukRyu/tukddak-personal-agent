"""모델 공급자 어댑터. 대화(스트리밍+도구)와 구조화 JSON 두 가지만 쓴다."""

from __future__ import annotations

import contextvars
import json
import os
import queue
import re
import threading
import time
from contextlib import contextmanager
from dataclasses import dataclass, field
from typing import Any, Callable, Iterator, Protocol

from .config import model_family, openai_client, settings, wire_model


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
    usage: dict[str, int] | None = None      # 이 호출의 토큰: input, cached(입력 가운데 캐시에서 읽은 것), output. 모델이 알려 주지 않으면 None


class LLM(Protocol):
    name: str
    is_fake: bool

    def stream(self, *, instructions: str, input: list[dict], tools: list[dict], model: str | None = None) -> Iterator[tuple[str, Any]]:
        """("text", delta) 를 여러 번, 마지막에 ("done", LLMResult) 를 낸다. model 을 비우면 대화 모델."""

    def complete_json(self, *, instructions: str, input: str, schema: dict, small: bool = True, model: str | None = None,
                      effort: str | None = None, on_text: Callable[[str], None] | None = None,
                      images: list[bytes] | None = None) -> dict:
        """images 를 주면 그 그림(JPEG)들을 글과 함께 보여 준다(사진·문서 읽기)."""


def _is_openai_model(model: str) -> bool:
    return model_family(model) == "openai"


# Gemini 는 도구를 부를 때 준 서명(extra_content)을 도구 결과와 함께 돌려받지 못하면 요청을 거절한다(400). 서명이 없는 호출
# (다른 모델이 부른 것)에는 Gemini 가 정해 둔 이 값을 대신 넣는다(2026-12-05 에 직접 불러 확인).
GEMINI_NO_SIGNATURE = {"google": {"thought_signature": "skip_thought_signature_validator"}}


def to_chat_messages(instructions: str, items: list[dict]) -> list[dict]:
    """Responses 형식의 입력 항목을 Chat Completions 메시지로 바꾼다.
    연달아 나온 function_call 은 assistant 메시지 하나의 tool_calls 로 묶는다. 추론 항목은 버린다."""
    msgs: list[dict] = [{"role": "system", "content": instructions}]
    for it in items:
        t = it.get("type")
        if t == "function_call":
            call = {"id": it["call_id"], "type": "function", "function": {"name": it["name"], "arguments": it.get("arguments") or "{}"}}
            if it.get("extra_content"):
                call["extra_content"] = it["extra_content"]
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
        elif it.get("role") == "developer":      # 앱이 지시문 뒤에 붙이는 지금 상황(agent.SITUATION). 이 형식에는 그 역할이 없어 지시문에 이어 붙인다
            msgs[0]["content"] += "\n\n" + (it.get("content") or "")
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


# ---------------------------------------------------------------------------
# 토큰 세기. 대화 모델의 토큰은 LLMResult.usage 로 돌려준다. 도구 안에서 부른 모델(조회 담당, 자료 담당, 웹 요약)은
# 부른 쪽이 결과를 받지 않으므로, 그 턴의 Meter 에 도구 이름으로 모아 둔다(app/turnlog.py 가 턴 기록에 적는다).
# ---------------------------------------------------------------------------

class Meter:
    """한 턴 동안 도구 안에서 부른 모델 호출을 이름별로 모은다."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._by: dict[str, dict[str, int]] = {}

    def _bucket(self, label: str) -> dict[str, int]:
        return self._by.setdefault(label, {
            "calls": 0, "input": 0, "cached": 0, "output": 0, "ms": 0,
            "usage_known": 0, "usage_unknown": 0, "pending_calls": 0, "pending_jobs": 0,
        })

    @staticmethod
    def _record(stats: dict[str, int], usage: dict[str, int] | None, ms: int) -> None:
        stats["ms"] += ms
        stats["usage_known" if usage is not None else "usage_unknown"] += 1
        if usage is not None:
            for k in ("input", "cached", "output"):
                stats[k] += int(usage.get(k) or 0)

    def add(self, label: str, usage: dict[str, int] | None, ms: int) -> None:
        with self._lock:
            s = self._bucket(label)
            s["calls"] += 1
            self._record(s, usage, ms)

    def begin_call(self, label: str) -> None:
        with self._lock:
            s = self._bucket(label)
            s["calls"] += 1
            s["pending_calls"] += 1

    def finish_call(self, label: str, usage: dict[str, int] | None, ms: int) -> None:
        with self._lock:
            s = self._bucket(label)
            s["pending_calls"] -= 1
            self._record(s, usage, ms)

    def change_pending_jobs(self, label: str, change: int) -> None:
        with self._lock:
            self._bucket(label)["pending_jobs"] += change

    def snapshot(self) -> dict[str, dict[str, int]]:
        """지금까지 돌려받은 사용량과 아직 끝나지 않은 호출·검색을 함께 복사한다."""
        with self._lock:
            return {k: dict(v) for k, v in self._by.items() if v["calls"] or v["pending_jobs"]}


_meter: contextvars.ContextVar[tuple[Meter, str] | None] = contextvars.ContextVar("pa_llm_meter", default=None)


@contextmanager
def metering(meter: Meter, label: str) -> Iterator[None]:
    """이 안에서 부른 모델 호출을 meter 에 label 로 모은다. 여기서 띄운 스레드(db.spawn)도 이어받는다."""
    token = _meter.set((meter, label))
    try:
        yield
    finally:
        _meter.reset(token)


def usage_of(u: Any) -> dict[str, int] | None:
    """공급자가 돌려준 사용량을 한 모양으로 바꾼다. Responses 는 input_tokens, Chat Completions 는 prompt_tokens 로 준다."""
    if u is None:
        return None

    def get(o: Any, k: str) -> Any:
        return o.get(k) if isinstance(o, dict) else getattr(o, k, None)

    inp = get(u, "input_tokens") if get(u, "input_tokens") is not None else get(u, "prompt_tokens")
    out = get(u, "output_tokens") if get(u, "output_tokens") is not None else get(u, "completion_tokens")
    if inp is None and out is None:
        return None
    details = get(u, "input_tokens_details") or get(u, "prompt_tokens_details")
    return {"input": int(inp or 0), "cached": int((get(details, "cached_tokens") if details is not None else 0) or 0), "output": int(out or 0)}


def _note(usage: dict[str, int] | None, started: float) -> None:
    """모델 호출 하나가 끝났다. 턴의 Meter 가 걸려 있으면(도구 안에서 부른 호출) 거기에 더한다."""
    m = _meter.get()
    if m is not None:
        m[0].add(m[1], usage, int((time.monotonic() - started) * 1000))


@contextmanager
def _dispatch() -> Iterator[Callable[[Any], dict[str, int] | None]]:
    """SDK 호출 시도를 하나 센다. 스트림이 사용량을 여러 번 보내도 마지막 값만 더한다."""
    m = _meter.get()
    started = time.monotonic()
    usage = None

    def observe(raw: Any) -> dict[str, int] | None:
        nonlocal usage
        usage = usage_of(raw) or usage
        return usage

    if m is not None:
        m[0].begin_call(m[1])
    try:
        yield observe
    finally:
        if m is not None:
            m[0].finish_call(m[1], usage, int((time.monotonic() - started) * 1000))


def track_meter_job() -> Callable[[], None]:
    """실행 대기 중인 검색도 기록한다. 작업을 마치거나 제출에 실패하면 돌려준 함수를 한 번 부른다."""
    m = _meter.get()
    if m is None:
        return lambda: None
    meter, label = m
    meter.change_pending_jobs(label, 1)
    return lambda: meter.change_pending_jobs(label, -1)


_RESPONSE_TERMINAL_EVENTS = {"response.completed", "response.incomplete", "response.failed"}


STREAM_GAP_SEC = float(os.getenv("LLM_STREAM_GAP_SEC", "45"))        # 이벤트와 이벤트 사이
STREAM_FIRST_SEC = float(os.getenv("LLM_STREAM_FIRST_SEC", "15"))    # 첫 이벤트까지(Responses API 는 보통 1초 안에 온다)


def watched(open_stream: Callable[[], Any], finish: Callable[[Any], Any] | None = None, gap: float | None = None,
            first: float | None = None) -> Iterator[Any]:
    """스트림을 다른 스레드에서 읽으며, 정한 시간 동안 이벤트가 하나도 없으면 끊고 TimeoutError 를 낸다.

    게이트웨이는 동시 요청이 6개쯤을 넘으면 넘친 요청을 응답 없이 붙잡아 둔다(2026-12-01 확인: 첫 이벤트도 오지 않고,
    연결은 살아 있어 소켓 읽기 제한 시간에도 걸리지 않는다). 그대로 두면 사용자가 답 없는 화면을 몇 분씩 보게 되고,
    붙잡힌 연결이 자리를 차지해 다음 요청도 막힌다. 이벤트를 차례로 내고, 끝나면 finish(stream) 의 값을 돌려준다(generator return).
    """
    gap = gap or STREAM_GAP_SEC
    wait = first or gap
    q: queue.Queue = queue.Queue()
    box: dict[str, Any] = {}
    stop = threading.Event()

    def pump() -> None:
        try:
            with open_stream() as s:
                box["s"] = s
                for ev in s:
                    if stop.is_set():
                        return
                    q.put(("ev", ev))
                q.put(("end", finish(s) if finish else None))
        except Exception as e:  # noqa: BLE001
            if not stop.is_set():
                q.put(("err", e))

    threading.Thread(target=pump, name="llm-stream", daemon=True).start()
    while True:
        try:
            kind, val = q.get(timeout=wait)
        except queue.Empty:
            stop.set()
            try:
                box["s"].close()
            except Exception:  # noqa: BLE001
                pass
            raise TimeoutError(f"모델 응답이 {wait:.0f}초 동안 멈췄어요 (timed out)") from None
        wait = gap
        if kind == "ev":
            yield val
        elif kind == "err":
            raise val
        else:
            return val


_stream_client = None


class OutputCut(RuntimeError):
    """모델의 답이 끝나기 전에 끊겼다(게이트웨이의 내용 필터, 출력 길이 상한). reason 은 게이트웨이가 알려 준 까닭이다.
    같은 입력을 다시 보내도 같은 자리에서 끊기므로, 부른 쪽은 다시 시도하지 말고 다른 길을 찾는다."""

    def __init__(self, reason: str) -> None:
        super().__init__(f"모델의 답이 중간에 끊겼어요({reason})")
        self.reason = reason


def responses_final(gap: float = 90, attempts: int = 3, on_event: Callable[[Any], None] | None = None, **kwargs: Any) -> Any:
    """Responses API 를 스트리밍으로 부르고 끝난 응답을 돌려준다. 멈춘 응답은 끊고 다시 시도한다.
    (기억 정리·제안·브리핑·웹 검색처럼 글자를 흘려보낼 필요는 없지만 몇 분씩 걸려 있으면 안 되는 호출에 쓴다.)"""
    global _stream_client
    if _stream_client is None:
        from openai import Timeout   # SDK 가 쓰는 HTTP 라이브러리의 것(httpx 의 Timeout 을 넘기면 환경에 따라 거절된다)

        _stream_client = openai_client(timeout=Timeout(180, read=75, connect=15), max_retries=0)
    for attempt in range(attempts):
        with _dispatch() as observe:
            events = watched(lambda: _stream_client.responses.stream(**kwargs), lambda s: s.get_final_response(),
                             gap=gap, first=STREAM_FIRST_SEC)
            cut = ""
            try:
                while True:
                    ev = next(events)
                    if ev.type in _RESPONSE_TERMINAL_EVENTS:
                        observe(getattr(getattr(ev, "response", None), "usage", None))
                    if ev.type == "response.incomplete":      # 답이 끊겼다. 이 뒤에 SDK 가 "끝난 응답이 없다"는 오류를 낸다
                        cut = str(getattr(getattr(ev.response, "incomplete_details", None), "reason", "") or "incomplete")
                    if on_event is not None:
                        on_event(ev)
            except StopIteration as done:
                observe(getattr(done.value, "usage", None))
                return done.value
            except TimeoutError:
                if attempt == attempts - 1:
                    raise
            except RuntimeError:
                if cut:
                    raise OutputCut(cut) from None
                raise


def cache_layout(instructions: str, input: list[dict], model: str) -> dict[str, Any]:
    """Responses API 에 지시문과 입력을 어떤 모양으로 보낼지. 입력이 앱의 '지금 상황'(developer 메시지)으로 시작할 때만 모양을 바꾼다.

    GPT-5.6 부터는 캐시를 찾는 자리가 정해져 있다. 맨 앞에 연달아 놓인 developer 메시지는 그 묶음의 끝에서만 찾는다.
    지시문을 instructions 칸에 두고 지금 상황을 바로 뒤에 붙이면 둘이 한 묶음이 되어, 시각이 바뀔 때마다 지시문과 도구 정의까지 캐시에서 빠진다
    (2026-12-07 에 gpt-6.1-terra 를 불러 확인: 입력 25,634 토큰 가운데 캐시에서 읽은 것 0).
    그래서 지시문을 입력 맨 앞의 developer 메시지로 보내고 그 끝에 캐시 자리 표시를 단다. instructions 칸에는 그 표시를 달 수 없다.
    근거: https://developers.openai.com/api/docs/guides/prompt-caching.md 의 "Keep changing content after the breakpoint"."""
    if not (input and input[0].get("role") == "developer" and instructions and marks_cache(model)):
        return {"instructions": instructions, "input": input}
    fixed = {"role": "developer", "content": [{"type": "input_text", "text": instructions, "prompt_cache_breakpoint": {"mode": "explicit"}}]}
    return {"input": [fixed, *input]}


def marks_cache(model: str) -> bool:
    """캐시 자리 표시를 받는 모델인가: OpenAI 를 직접 부르고 GPT-5.6 이후일 때. 게이트웨이를 거칠 때와 그 앞 모델은 확인하지 못해 예전 모양으로 보낸다."""
    m = re.match(r"gpt-(\d+)(?:\.(\d+))?", wire_model(model))
    return bool(m) and not settings.llm_base_url and (int(m.group(1)), int(m.group(2) or 0)) >= (5, 6)


class OpenAILLM:
    """실제 모델 어댑터. OpenAI 모델은 Responses API, 그 밖(Gemini, Claude 등)은 Chat Completions 로 부른다.
    게이트웨이 주소(LLM_BASE_URL)가 없으면 OpenAI 와 Gemini 를 각각 직접 부르고(config.DirectClient), 있으면 모두 게이트웨이로 보낸다.
    게이트웨이에서 비 OpenAI 모델은 Responses 스트리밍이 깨진다(2026-12-01 확인)."""

    is_fake = False

    def __init__(self) -> None:
        self.client = openai_client(timeout=180)
        # 대화 스트리밍용. 게이트웨이가 응답 도중 멈추면 75초 뒤 시간 초과로 끊고, 다시 시도할지는 agent.run_turn 이 정한다.
        # (기본 설정으로는 멈춘 연결을 3분씩 세 번 기다려, 사용자가 답 없는 화면을 몇 분씩 보게 된다.)
        from openai import Timeout   # SDK 가 쓰는 HTTP 라이브러리의 것(httpx 의 Timeout 을 넘기면 환경에 따라 거절된다)

        self.stream_client = openai_client(timeout=Timeout(180, read=75, connect=15), max_retries=0)
        via = "OpenGateway" if settings.llm_base_url else "Gemini" if model_family(settings.llm_model) == "google" else "OpenAI"
        self.name = f"{settings.llm_model} ({via})"

    # ---- 대화
    def stream(self, *, instructions: str, input: list[dict], tools: list[dict], model: str | None = None) -> Iterator[tuple[str, Any]]:
        model = model or settings.llm_model
        if _is_openai_model(model):
            yield from self._stream_responses(instructions, input, tools, model)
        else:
            yield from self._stream_chat(instructions, input, tools, model)

    def _stream_responses(self, instructions: str, input: list[dict], tools: list[dict], model: str) -> Iterator[tuple[str, Any]]:
        input = [{k: v for k, v in it.items() if k != "extra_content"} for it in input]      # Gemini 의 서명은 OpenAI 가 받지 않는다
        kwargs: dict[str, Any] = dict(model=wire_model(model), **cache_layout(instructions, input, model))
        if tools:
            kwargs["tools"] = tools
        if settings.llm_effort:
            kwargs["reasoning"] = {"effort": settings.llm_effort}
        with _dispatch() as observe:
            events = watched(lambda: self.stream_client.responses.stream(**kwargs), lambda s: s.get_final_response(),
                             first=STREAM_FIRST_SEC)
            while True:
                try:
                    ev = next(events)
                except StopIteration as done:
                    resp = done.value
                    usage = observe(getattr(resp, "usage", None))
                    break
                if ev.type in _RESPONSE_TERMINAL_EVENTS:
                    observe(getattr(getattr(ev, "response", None), "usage", None))
                if ev.type == "response.output_text.delta":
                    yield ("text", ev.delta)
        calls = []
        for item in resp.output:
            if item.type == "function_call":
                calls.append(ToolCall(item.call_id, item.name, _parse_args(item.arguments)))
        raw = [item.model_dump(exclude_none=True) for item in resp.output]
        yield ("done", LLMResult(resp.output_text or "", calls, raw, usage))

    def _stream_chat(self, instructions: str, input: list[dict], tools: list[dict], model: str) -> Iterator[tuple[str, Any]]:
        messages = to_chat_messages(instructions, input)
        direct_gemini = model_family(model) == "google" and not settings.llm_base_url
        if direct_gemini:
            for m in messages:
                if m.get("tool_calls") and not m["tool_calls"][0].get("extra_content"):
                    m["tool_calls"][0]["extra_content"] = GEMINI_NO_SIGNATURE
        kwargs: dict[str, Any] = dict(model=model, messages=messages, stream=True, max_tokens=4000)
        if direct_gemini:      # 이 설정이 있어야 토큰 수를 마지막 조각에 실어 준다(2026-12-07 에 직접 불러 확인). 게이트웨이를 거칠 때는 확인하지 못해 넣지 않는다
            kwargs["stream_options"] = {"include_usage": True}
        if tools:
            kwargs["tools"] = [{"type": "function", "function": {"name": t["name"], "description": t["description"],
                                                                 "parameters": t["parameters"]}} for t in tools]
        text, acc = "", {}
        usage = None
        with _dispatch() as observe:
            for chunk in watched(lambda: self.stream_client.chat.completions.create(**kwargs)):
                usage = observe(getattr(chunk, "usage", None))      # 사용량은 마지막 조각에 실려 온다(보내 주는 공급자만)
                if not chunk.choices:
                    continue
                d = chunk.choices[0].delta
                if d.content:
                    text += d.content
                    yield ("text", d.content)
                for tc in d.tool_calls or []:
                    # Gemini 를 직접 부르면 번호(index) 없이 호출 하나를 한 조각에 통째로 보낸다. id 가 붙은 조각을 새 호출로 본다.
                    key = tc.index if tc.index is not None else (len(acc) if tc.id or not acc else len(acc) - 1)
                    e = acc.setdefault(key, {"id": "", "name": "", "args": "", "extra": None})
                    e["id"] = tc.id or e["id"]
                    e["extra"] = (tc.model_extra or {}).get("extra_content") or e["extra"]
                    if tc.function:
                        e["name"] = tc.function.name or e["name"]
                        e["args"] += tc.function.arguments or ""
        found = [e for _, e in sorted(acc.items())]
        calls = [ToolCall(e["id"], e["name"], _parse_args(e["args"])) for e in found]
        raw: list[dict] = []
        if text and calls:
            raw.append({"role": "assistant", "content": text})
        raw += [{"type": "function_call", "call_id": c.call_id, "name": c.name, "arguments": json.dumps(c.arguments, ensure_ascii=False),
                 **({"extra_content": e["extra"]} if e["extra"] else {})} for c, e in zip(calls, found)]
        yield ("done", LLMResult(text, calls, raw, usage))

    # ---- 구조화 출력
    def complete_json(self, *, instructions: str, input: str, schema: dict, small: bool = True, model: str | None = None,
                      effort: str | None = None, on_text: Callable[[str], None] | None = None,
                      images: list[bytes] | None = None) -> dict:
        """on_text 를 주면 답이 써지는 동안 지금까지의 글자를 넘겨준다(앞쪽 칸이 채워지는 대로 다음 일을 먼저 시작할 때 쓴다).
        images 를 주면 그 그림(JPEG)들을 글과 함께 보여 준다."""
        model = model or (settings.llm_small_model if small else settings.llm_model)
        if images:
            import base64

            parts = [{"type": "input_text", "text": input}] + [
                {"type": "input_image", "image_url": "data:image/jpeg;base64," + base64.b64encode(b).decode()} for b in images]
            if not _is_openai_model(model):      # 그 밖의 모델은 Chat Completions 의 그림 모양으로 넘긴다
                with _dispatch() as observe:
                    r = self.client.chat.completions.create(
                        model=model, max_tokens=8000,
                        messages=[{"role": "system", "content": instructions + "\nJSON 만 출력한다."},
                                  {"role": "user", "content": [{"type": "text", "text": input}] + [
                                      {"type": "image_url", "image_url": {"url": p["image_url"]}} for p in parts[1:]]}],
                        response_format={"type": "json_schema", "json_schema": {"name": "out", "strict": True, "schema": schema}})
                    observe(getattr(r, "usage", None))
                return json.loads(_strip_fence(r.choices[0].message.content or "{}"))
            input = [{"role": "user", "content": parts}]      # type: ignore[assignment]
        if _is_openai_model(model):
            extra: dict[str, Any] = {"reasoning": {"effort": effort}} if effort else {}
            if on_text is not None:
                acc: list[str] = []

                def on_event(ev: Any) -> None:
                    if ev.type == "response.created":
                        acc.clear()   # 멈춘 응답을 끊고 다시 시작한 경우
                    elif ev.type == "response.output_text.delta":
                        acc.append(ev.delta)
                        on_text("".join(acc))

                extra["on_event"] = on_event
            resp = responses_final(model=wire_model(model), instructions=instructions, input=input, **extra,
                                   text={"format": {"type": "json_schema", "name": "out", "strict": True, "schema": schema}})
            return json.loads(resp.output_text)
        with _dispatch() as observe:
            r = self.client.chat.completions.create(
                model=model, max_tokens=4000,
                messages=[{"role": "system", "content": instructions + "\nJSON 만 출력한다."}, {"role": "user", "content": input}],
                response_format={"type": "json_schema", "json_schema": {"name": "out", "strict": True, "schema": schema}},
            )
            observe(getattr(r, "usage", None))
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
        self.script: list[LLMResult] = []       # 테스트가 채워 넣는다: stream 이 불릴 때마다 앞에서부터 하나씩 답한다
        self.seen_inputs: list[list[dict]] = []   # 대본으로 답한 호출이 받은 입력
        self.seen_tools: list[list[str]] = []     # 그때 쓸 수 있던 도구 이름
        self.seen_json_inputs: list[str] = []
        self.route_responses: list[dict] = []     # 테스트가 채워 넣는다: 새 메시지가 어느 구간에 이어지는지(app/segments.py)의 답. 비면 규칙으로 답한다
        self.seen_route_inputs: list[str] = []
        self.seen_images: list[int] = []          # 그 호출에 함께 넘어온 그림 수
        self.rules: list[Rule] = [_rule_exam_setup, _rule_material, _rule_item_edit, _rule_export, _rule_mock_exam, _rule_textbook, _rule_tukddak, _rule_school, _rule_show_card, _rule_remember, _rule_calendar_add, _rule_invite, _rule_web]
        self._n = 0

    def _next_id(self) -> str:
        self._n += 1
        return f"fake_call_{self._n}"

    def stream(self, *, instructions: str, input: list[dict], tools: list[dict], model: str | None = None) -> Iterator[tuple[str, Any]]:
        time.sleep(float(os.getenv("FAKE_REPLY_SEC", "0")))          # 화면 검증에서 '답을 쓰는 동안'을 길게 볼 수 있게
        if self.script:
            self.seen_inputs.append(list(input))
            self.seen_tools.append([t.get("name") for t in tools])
            res = self.script.pop(0)
            for tc in res.tool_calls:
                tc.call_id = tc.call_id or self._next_id()
            res.raw_items = [{"type": "function_call", "call_id": tc.call_id, "name": tc.name,
                              "arguments": json.dumps(tc.arguments, ensure_ascii=False)} for tc in res.tool_calls]
            yield from _emit(res.text)
            yield ("done", res)
            return
        if any(t.get("name") == "finish" for t in tools):   # 찾아보기 에이전트: 대본이 없으면 확인하지 못했다고 보고한다
            res = LLMResult("", [ToolCall(self._next_id(), "finish", {"verified": [], "unverified": ["(가짜 모델) 확인하지 못했어요."], "page_url": ""})])
            res.raw_items = [{"type": "function_call", "call_id": res.tool_calls[0].call_id, "name": "finish", "arguments": "{}"}]
            yield ("done", res)
            return
        last = input[-1] if input else {}
        if last.get("type") == "function_call_output":
            out = json.loads(last.get("output") or "{}")
            follow = _chain_school(out)
            if follow is None:
                follow = _chain_mock_exam(input, out)
            if follow is None:
                follow = _chain_textbook(input, out)
            if follow is None:
                follow = _chain_material(next((m["content"] for m in reversed(input) if m.get("role") == "user"), ""), out)
            if follow is None:
                follow = _chain_tukddak(next((m["content"] for m in reversed(input) if m.get("role") == "user"), ""), out)
            if follow is not None:          # 뚝딱을 살펴본 결과를 받았으면 이어서 만들기 도구를 부른다
                for tc in follow.tool_calls:
                    tc.call_id = self._next_id()
                follow.raw_items = [{"type": "function_call", "call_id": tc.call_id, "name": tc.name,
                                     "arguments": json.dumps(tc.arguments, ensure_ascii=False)} for tc in follow.tool_calls]
                yield from _emit(follow.text)
                yield ("done", follow)
                return
            told = re.search(r'이 문장을 그대로 말하고 더 설명하지 않는다: "([^"]+)"', str(out.get("prepared") or "") + str(out.get("message") or ""))
            if told:      # 도구가 답에 쓸 문장을 정해 줬다(크레딧이 모자랄 때의 숫자처럼 모델이 바꾸면 안 되는 말)
                text = told.group(1)
            elif out.get("status") == "approval_required":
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
        text = "(가짜 모델) 알겠어요."
        yield from _emit(text)
        yield ("done", LLMResult(text))

    def complete_json(self, *, instructions: str, input: str, schema: dict, small: bool = True, model: str | None = None,
                      effort: str | None = None, on_text: Callable[[str], None] | None = None,
                      images: list[bytes] | None = None) -> dict:
        if "segment" in schema.get("properties", {}):      # 구간 가리기는 다른 답의 차례(json_responses)를 쓰지 않는다
            self.seen_route_inputs.append(input)
            time.sleep(float(os.getenv("FAKE_ROUTE_SEC", "0")))      # 화면 검증에서 '말을 받았지만 아직 적지 못한 동안'을 만들 수 있게(scripts/order_flow_check.py)
            return self.route_responses.pop(0) if self.route_responses else _fake_route(input)
        self.seen_json_inputs.append(input)
        self.seen_images.append(len(images or []))
        if self.json_responses:
            return self.json_responses.pop(0)
        card = _fake_material_card(schema, input)
        if card is not None:
            return card
        picked = _fake_starters(schema, input)
        if picked is not None:
            return picked
        same_book = _fake_book_check(schema, input)
        if same_book is not None:
            return same_book
        from . import materials_fake

        made = materials_fake.answer(schema, input, bool(images))      # 자료 담당의 일(읽기, 풀이, 해석)을 규칙으로 흉내 낸다
        if made is not None:
            return made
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


SAMPLE_CARD = {      # 화면 검사(scripts/show_card_check.py)가 부품 네 가지와 "모두 보기"를 한 장에서 눌러 보는 견본
    "title": "교재별 기출유형", "icon": "brain", "summary": "블루와 레드의 유형별 문제 수",
    "blocks": [
        {"type": "table", "columns": ["유형", "블루", "레드"],
         "rows": [["주제파악", "2", "–"], ["제목", "2", "–"], ["빈칸 추론", "2", "2"], ["함의 추론", "1", "1"], ["어법", "–", "2"]]},
        {"type": "rows", "numbered": True, "show": 2, "items": [
            {"title": "블루", "sub": "주제와 제목 위주", "value": "8문제",
             "detail": [{"type": "table", "rows": [["주제파악", "2문제"], ["제목", "2문제"], ["요약문 완성", "1문제"]]}, {"type": "note", "text": "앞쪽 유형이 절반을 넘어요."}]},
            {"title": "레드", "sub": "어법과 낱말 위주", "value": "8문제", "detail": [{"type": "list", "items": [{"title": "어법", "text": "2문제"}, {"title": "낱말 쓰임", "text": "2문제"}]}]},
            {"title": "그린", "sub": "아직 분석 전", "value": "–", "detail": [{"type": "note", "text": "시험지를 보내 주시면 같이 정리할게요."}]}]},
        {"type": "list", "numbered": True, "show": 3, "items": [
            {"title": "주제파악", "text": "블루 2문제"}, {"title": "제목", "text": "블루 2문제"}, {"title": "빈칸 추론", "text": "블루 2문제, 레드 2문제"},
            {"title": "함의 추론", "text": "블루 1문제, 레드 1문제"}, {"title": "어법", "text": "레드 2문제"}]},
        {"type": "note", "text": "빈칸 추론은 두 교재에 모두 나와요."},
    ],
}


def _rule_show_card(text: str, _input: list[dict]) -> LLMResult | None:
    if "카드 견본" not in text:
        return None
    return LLMResult("", [ToolCall("", "show_card", SAMPLE_CARD)])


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


def _rule_exam_setup(text: str, _input: list[dict]) -> LLMResult | None:
    """(가짜 모델) 시험지를 보내며 기출 세팅을 부탁하면 그 도구를 부른다(머리말은 도구가 읽는다)."""
    if "[보낸 자료 #" not in text or not re.search(r"기출.*(세팅|분석|등록)", text.split("[보낸 자료 #", 1)[0]):
        return None
    return LLMResult("", [ToolCall("", "tukddak_exam_setup", {})])


def _rule_mock_exam(text: str, _input: list[dict]) -> LLMResult | None:
    """(가짜 모델) 동형모의고사를 만들어 달라고 하면 그 도구를 부른다. 문항 수를 말했으면 그대로 넘긴다. 범위는 넘기지 않는다(저장해 둔 범위를 서버가 쓴다)."""
    words = text.split("[보낸 자료 #", 1)[0]
    if "[보낸 자료 #" in text or not re.search(r"동형\s*모의고사.*(만들|줘)", words):
        return None
    count = re.search(r"(\d+)\s*(?:문항|문제)", words)
    level = next((lv for lv in ("더 어렵게", "조금 쉽게") if lv in words), None)
    return LLMResult("", [ToolCall("", "tukddak_mock_exam", {**({"count": int(count.group(1))} if count else {}), **({"difficulty": level} if level else {})})])


def _chain_mock_exam(input: list[dict], out: dict) -> LLMResult | None:
    """(가짜 모델) 동형모의고사 도구의 답을 받았으면 그 답에 맞는 한마디를 한다."""
    last = input[-1]
    call = next((m for m in reversed(input) if m.get("type") == "function_call" and m.get("call_id") == last.get("call_id")), None)
    if not call or call.get("name") != "tukddak_mock_exam":
        return None
    if out.get("status") == "approval_required":
        return LLMResult("기억해 둔 기출과 저장해 두신 범위로 잡아 봤어요. 맞으면 아래 카드에서 ‘만들기’만 눌러 주세요.")
    if out.get("need") == "exams":
        return LLMResult("이 학교는 아직 분석해 둔 기출이 없어요. 지난 시험지를 사진이나 PDF 로 올려 주시면 분석한 뒤에 동형모의고사를 이어서 준비할게요.")
    if out.get("need") == "scope":
        return LLMResult("기출은 준비돼 있어요. 이번 시험 범위만 알려 주세요.")
    if out.get("status") == "error":
        return LLMResult(str(out.get("message") or "지금은 준비하지 못했어요.").split(". ")[0] + ".")
    quoted = re.search(r'"([^"]+)"', str(out.get("message") or ""))
    return LLMResult(quoted.group(1) if quoted else "아래에서 골라 주세요.")


TEXTBOOK = re.compile(r"([가-힣A-Za-zⅠ-Ⅹ]+)\s*교과서\s*(\d+(?:\s*[,·]\s*\d+)*)\s*과")


def _rule_textbook(text: str, _input: list[dict]) -> LLMResult | None:
    """교과서의 과를 짚어 말하면("비상 교과서 3,4과") 그 범위를 뚝딱에서 찾아본다."""
    m = TEXTBOOK.search(text.split("[보낸 자료 #", 1)[0])
    if not m:
        return None
    return LLMResult("", [ToolCall("", "tukddak_find_material", {"name": m.group(1), "lesson": re.findall(r"\d+", m.group(2))[0]})])


def _chain_textbook(input: list[dict], out: dict) -> LLMResult | None:
    """뚝딱에 없는 교과서 본문을 웹에서 찾아 자료함 확인 카드까지 잇는다. 실제 모델이 지시문의 '뚝딱에 없는 범위'대로 하는 일을 규칙으로 흉내 낸 것이다:
    뚝딱에 없다 → material_find_on_web 으로 웹에서 찾아 자료로 받는다 → 자료함 확인 카드. 못 찾았으면 찾아본 것을 말하고 보내 달라고 한다."""
    said = [str(m.get("content") or "") for m in input if m.get("role") == "user"]
    m = TEXTBOOK.search(said[-1].split("[보낸 자료 #", 1)[0]) if said else None
    if not m:
        return None
    lessons = "·".join(re.findall(r"\d+", m.group(2)))
    what = f"{m.group(1)} 교과서 {lessons}과"
    if out.get("in_tukddak") is False:
        return LLMResult(f"{what} 본문은 뚝딱에 없어서 웹에서 찾아볼게요.", [ToolCall("", "material_find_on_web", {"book": f"{m.group(1)} 교과서", "lesson": lessons})])
    if "found" in out and "tried" in out:
        if not out["found"]:
            tried = f" 웹페이지 {len(out['tried'])}곳을 열어 봤지만 본문이 실린 곳은 없었어요." if out["tried"] else " 본문이 실린 곳은 나오지 않았어요."
            return LLMResult(f"{what} 본문은 뚝딱에 없어서 웹에서 '{(out.get('searched') or [what])[0]}'(으)로 찾아봤어요.{tried} "
                             "그 지문을 사진이나 파일로 보내 주시거나 붙여 넣어 주시면 자료함에 넣고 바로 만들 수 있어요.")
        then = {"then_generate": {"kind": "workbook" if any("워크북" in t for t in said) else "variant"}} if any(re.search(r"워크북|변형\s*문제", t) for t in said) else {}
        return LLMResult(f"웹에서 {what} 본문을 찾았어요. 웹의 글은 일부만 실렸거나 다른 판일 수 있으니, 아래 카드의 '지문 전체 보기'로 선생님 교재와 같은지 확인하고 '넣기'를 눌러 주세요.",
                         [ToolCall("", "tukddak_register_passage", {"attachment_ids": [out["attachment_id"]], "name": f"{what} 본문", **then})])
    return None


def _rule_tukddak(text: str, _input: list[dict]) -> LLMResult | None:
    """변형문제나 워크북을 만들어 달라고 하면 먼저 뚝딱을 살펴본다."""
    if not re.search(r"(변형\s*문제|워크북).*만들", text):
        return None
    return LLMResult("", [ToolCall("", "tukddak_overview", {})])


def _rule_material(text: str, _input: list[dict]) -> LLMResult | None:
    """보낸 자료가 있으면(요약이 붙어 온다) 말에 따라 자료 도구를 부른다. 말이 없으면 고르는 카드를 붙인다. 주소를 주며 자료 일을 부탁하면 그 주소를 자료로 받는다."""
    words = text.split("[보낸 자료 #", 1)[0]
    want = ("solve" if re.search(r"풀어|정답|해설", words) else "translate" if re.search(r"해석|번역", words) else
            "register" if re.search(r"자료함|외부\s*지문|등록", words) else "source" if "출처" in words else
            "make" if re.search(r"(변형\s*문제|워크북).*만들", words) else None)
    earlier = next((m["content"] for m in reversed(_input) if m.get("role") == "user" and "[보낸 자료 #" in (m.get("content") or "")), "")
    if "[보낸 자료 #" not in text and earlier and want:      # 앞에서 보낸 자료를 두고 하는 말("이 자료의 문제를 풀어 줘")
        text = words + "\n\n[보낸 자료 #" + earlier.split("[보낸 자료 #", 1)[1]
    if "[보낸 자료 #" not in text:
        url = re.search(r"(https?://\S+)", words)
        return LLMResult("", [ToolCall("", "material_open_url", {"url": url.group(1)})]) if url and want else None
    if "읽지 못했다" in text:
        return LLMResult(re.search(r"읽지 못했다: (.*?) 이 까닭", text).group(1) if re.search(r"읽지 못했다: (.*?) 이 까닭", text) else "자료를 읽지 못했어요.")
    if "종류: 그 밖의 글" in text and not want:
        return LLMResult("영어 수업 자료는 아니네요. 일정에 넣어 둘까요?")
    if want == "solve":
        return LLMResult("", [ToolCall("", "material_solve", {})])
    if want == "translate":
        return LLMResult("", [ToolCall("", "material_translate", {"form": "paragraph"} if "해석만" in words else {})])
    if want == "register":
        name = re.search(r"['\"“]([^'\"”]+)['\"”]", words)
        return LLMResult("", [ToolCall("", "tukddak_register_passage", {"name": name.group(1)} if name else {})])
    if want == "make":      # 지시문대로: 출처를 먼저 찾지 않고 바로 부른다. 뚝딱에 같은 지문이 있는지는 서버가 가린다
        kind = "workbook" if "워크북" in words else "variant"
        count = re.search(r"(\d+)\s*(문제|문항)", words)
        extra = {"count": int(count.group(1))} if count and kind == "variant" else {}
        return LLMResult("", [ToolCall("", "tukddak_register_passage", {"then_generate": {"kind": kind, **extra}})])
    if want == "source":
        return LLMResult("", [ToolCall("", "material_find_source", {})])
    return LLMResult("", [ToolCall("", "material_choices", {})])


def _chain_material(user_text: str, out: dict) -> LLMResult | None:
    """자료 도구의 결과를 받아 한마디 한다. 주소의 글을 자료로 받았으면 받은 자료에 부탁받은 일을 이어서 한다."""
    words = user_text.split("[보낸 자료 #", 1)[0]
    if "material" in out and "attachment_id" in out:      # 주소의 글을 자료로 받았다. 받은 자료에 부탁받은 일을 한다
        return _rule_material(words + "\n\n" + str(out["material"]), [])
    if "results" in out and "refs" in out:
        hit = [r for r in out["results"] if r.get("status") == "confirmed"]
        return LLMResult(f"{hit[0]['source']}이에요." if hit else "뚝딱에서는 같은 지문을 찾지 못했어요.")
    if "answers" in out:
        return LLMResult(", ".join(f"{a['number']}번 {a['answer']}" for a in out["answers"]) + "예요. 풀이는 카드에 있어요.")
    if "sentences" in out and "passages" in out:
        return LLMResult(f"지문 {out['passages']}개를 해석했어요.")
    if "options" in out:
        return LLMResult("무엇을 해 드릴까요?")
    return None


def _rule_item_edit(text: str, _input: list[dict]) -> LLMResult | None:
    """만든 문항 하나만 고쳐 달라고 하면 문항 고치기 도구를 부른다("3번만 다시 만들어 줘", "2번 정답은 4번으로 바꿔 줘"). 그 도구를 켠 서버에서만."""
    from . import itemedit

    if not itemedit.ENABLED:
        return None
    if m := re.search(r"(\d+)\s*번\s*(?:문항|문제)?\s*정답[은을]?\s*(\d)\s*번?으로", text):
        return LLMResult("", [ToolCall("", "tukddak_edit_item", {"number": int(m.group(1)), "answer": int(m.group(2))})])
    if m := re.search(r"(\d+)\s*번\s*(?:문항|문제)?만\s*다시\s*만들", text):
        return LLMResult("", [ToolCall("", "tukddak_edit_item", {"number": int(m.group(1)), "request": text.strip()})])
    return None


def _rule_export(text: str, _input: list[dict]) -> LLMResult | None:
    """만든 자료를 PDF 나 한글 파일로 달라고 하면 받기 카드를 붙인다."""
    if not re.search(r"(PDF|한글\s*파일|hwpx).*(줘|주세요|받)", text, re.I):
        return None
    args: dict[str, Any] = {"format": "hwpx" if re.search(r"한글\s*파일|hwpx", text, re.I) else "pdf"}
    for key, label in (("cover", "표지"), ("answer_sheet", "정답지"), ("explanation_sheet", "해설지")):      # "표지 빼고", "해설지 넣어서"
        m = re.search(rf"{label}\s*[는은를을도만]?\s*(빼|없이|넣|추가|포함)", text)
        if m:
            args[key] = m.group(1) not in ("빼", "없이")
    if m := re.search(r"(1단|2단|모의고사형|교재형)", text):
        args["layout"] = m.group(1)
    if m := re.search(r"글자\s*크기\s*(\d+(?:\.\d+)?)", text):
        args["font_size"] = float(m.group(1))
    if m := re.search(r"표지\s*제목[은을]?\s*['\"“]([^'\"”]+)['\"”]", text):
        args["cover_title"] = m.group(1)
    return LLMResult("", [ToolCall("", "tukddak_export_file", args)])


def _rule_school(text: str, _input: list[dict]) -> LLMResult | None:
    """학교와 학년을 알려 주면 뚝딱에 폴더를 등록한다(만들어 달라는 말과 함께가 아닐 때)."""
    m = re.search(r"([가-힣]+고(?:등학교)?)\s*(\d)\s*학년", text)
    if not m or re.search(r"만들", text):
        return None
    return LLMResult("", [ToolCall("", "tukddak_set_school", {"school": m.group(1), "grade": int(m.group(2)), **({"as_typed": True} if "그대로" in text else {})})])


def _chain_school(out: dict) -> LLMResult | None:
    if out.get("status") == "ok" and out.get("folder") and "moved_sheets_of" in out:
        return LLMResult(f"{out['folder']} 폴더를 만들어 뒀어요." + (" 만들고 있는 문제지도 그 안에 넣어 둘게요." if out["moved_sheets_of"] else ""))
    if out.get("school_lookup") == "choose":
        return LLMResult("그 이름으로 찾아보니 " + ", ".join(out["candidates"]) + "가 있어요. 어느 학교인지 알려 주시겠어요?")
    if out.get("school_lookup") == "not_found":
        return LLMResult("뚝딱의 학교 목록에서 그 이름을 찾지 못했어요. 학교의 정식 이름을 한 번만 알려 주시겠어요?")
    return None


def _chain_tukddak(user_text: str, out: dict) -> LLMResult | None:
    """뚝딱을 살펴본 결과(저장해 둔 시험 범위)로 만들기 도구를 부른다. 실제 모델이 하는 짐작을 규칙 하나로 흉내 낸 것이다."""
    if "saved_ranges" not in out or not re.search(r"(변형\s*문제|워크북).*만들", user_text):
        return None
    ranges = out.get("saved_ranges") or []
    mock = re.search(r"(\d+)월\s*고(\d)\s*모의고사\s*(\d+)\s*[~\-]\s*(\d+)번", user_text)
    if not ranges and mock:      # 저장해 둔 범위가 없어도 모의고사를 콕 집어 말하면 그것으로 만든다
        month, grade, lo, hi = (int(x) for x in mock.groups())
        year = time.localtime().tm_year
        count = re.search(r"(\d+)\s*(문제|문항)", user_text)
        kind = "workbook" if "워크북" in user_text else "variant"
        return LLMResult(f"{month}월 고{grade} 모의고사 {lo}~{hi}번으로 준비했어요. 아래 내용이 맞으면 '만들기'만 눌러 주세요.",
                         [ToolCall("", "tukddak_generate", {"kind": kind, "refs": [f"q:{grade}-{year}-{month}-{n}" for n in range(lo, hi + 1)],
                                                           **({"count": int(count.group(1))} if count and kind == "variant" else {})})])
    if not ranges:
        return LLMResult("뚝딱에 저장해 두신 범위를 찾지 못했어요. 뚝딱 웹에서 지문을 등록해 주시면 여기서 바로 만들 수 있어요.")
    args: dict[str, Any] = {"kind": "workbook" if "워크북" in user_text else "variant", "refs": ranges[0]["refs"]}
    m = re.search(r"(\d+)\s*(문제|문항)", user_text)
    if m and args["kind"] == "variant":
        args["count"] = int(m.group(1))
    if args["kind"] == "workbook":
        args.update(refs=ranges[0]["refs"][-2:], types=["vocab_test", "fill_blank"])
    return LLMResult(f"저장해 두신 {ranges[0]['season']} 범위로 잡았어요. 유형은 지난번 조합 그대로예요.", [ToolCall("", "tukddak_generate", args)])


def _fake_route(input: str) -> dict:
    """(가짜 모델) 새 메시지가 어느 구간에 이어지는지: 끝 구간의 마지막 말이 30분 안이면 그 구간을 잇고, 그보다 오래됐으면 새 구간이다."""
    m = re.search(r"^끝 구간: #(\d+) \(마지막 말은 (.+?)\)", input, re.M)
    recent = bool(m) and (m.group(2) == "방금" or (n := re.fullmatch(r"(\d+)분 전", m.group(2))) is not None and int(n.group(1)) < 30)
    return {"segment": int(m.group(1)) if m and recent else None}


def _fake_material_card(schema: dict, input: str) -> dict | None:
    """(가짜 모델) 제안 카드를 만들 차례에 뚝딱의 시험 날짜와 저장된 범위가 보이면 변형문제를 권한다."""
    if "cards" not in schema.get("properties", {}):
        return None
    try:
        tk = json.loads(input).get("tukddak") or {}
    except ValueError:
        return None
    exam, rng = (tk.get("exam_dates") or [None])[0], (tk.get("saved_ranges") or [None])[0]
    if not exam or not rng:
        return None
    return {"cards": [{"category": "material", "emoji": "📝", "title": "기말 대비 변형문제를 만들어 둘까요?",
                       "body": f"{exam['folder']} {exam['season'].split(' ', 1)[-1]}가 {exam['days_left']}일 남았어요. 저장해 두신 범위로 만든 변형문제가 아직 없는데, 20문항 만들어 둘까요?",
                       "suggested_prompt": "이번 시험 범위로 변형문제 20문제 만들어 줘", "dedupe_key": f"material:variant:{rng['range_key']}", "score": 0.9,
                       "search_query": None, "generation": {"kind": "variant", "range_key": rng["range_key"], "count": 20}}]}


_FAKE_PUBLISHERS = {"능률": "능률", "비상": "비상", "천재": "천재", "ybm": "YBM", "동아": "동아", "금성": "금성", "지학": "지학"}


def _fake_book_check(schema: dict, input: str) -> dict | None:
    """(가짜 모델) 웹에서 찾은 자료가 찾던 교재의 것인지: 표시에 적힌 출판사만 본다. 다른 출판사 하나만 적혀 있으면 다른 교재, 같은 출판사면 같은 교재, 그 밖에는 모른다."""
    if "verdicts" not in schema.get("properties", {}):
        return None
    try:
        asked = json.loads(input)
    except ValueError:
        return None
    want = {v for k, v in _FAKE_PUBLISHERS.items() if k in str(asked.get("book", "")).casefold()}
    out = []
    for c in asked.get("candidates") or []:
        seen = {v for k, v in _FAKE_PUBLISHERS.items() if k in str(c.get("label", "")).casefold()}
        verdict = "unsure" if not want or len(seen) != 1 else "same" if seen == want else "different"
        out.append({"n": c.get("n"), "verdict": verdict, "seen_as": next(iter(seen)) if len(seen) == 1 else ""})
    return {"verdicts": out}


def _fake_starters(schema: dict, input: str) -> dict | None:
    """(가짜 모델) 첫 화면에 실을 부탁을 쓸 차례에 근거에서 규칙으로 고른다: 시험 날짜와 저장해 둔 범위가 보이면 변형문제,
    마감이 있는 할 일이 보이면 그 일 챙기기, 다가오는 일이 보이면 준비. 실제 모델이 하는 일을 흐름 확인용으로 흉내 낸 것이다."""
    if "starters" not in schema.get("properties", {}):
        return None
    try:
        data = json.loads(input)
    except ValueError:
        return None
    ev, allowed, out = data.get("evidence") or [], data.get("allowed_types") or {}, []
    exam = next((e for e in ev if e["id"].startswith("exam:")), None)
    rng = next((e for e in ev if e["id"].startswith("range:")), None)
    if exam and rng and "variant" in allowed:
        folder = re.match(r"(.*?학년)", exam["text"])
        days = re.search(r"\((\d+)일 남음\)", exam["text"])
        out.append({"type": "variant", "text": f"{folder.group(1) if folder else '이번'} 시험 범위로 변형문제 만들어 줘", "hint": f"시험 {days.group(1)}일 전" if days else "",
                    "lead": "시험이 다가와요. 저장해 두신 범위로 바로 시작할 수 있어요.",
                    "basis": [exam["id"], rng["id"]], "reason": "시험이 가깝고 저장해 둔 범위가 있다", "value": 0.9, "key": f"variant:{rng['id']}"})
    todo = next((e for e in ev if e["id"].startswith("mem:") and e["about"] == "기억해 둔 할 일" and "(마감 " in e["text"]), None)
    if todo and "deadline" in allowed:
        what, due = todo["text"].split(" (마감 ", 1)
        out.append({"type": "deadline", "text": f"{what.rstrip('.')[:30]}, 어떻게 챙길지 정리해 줘", "hint": f"{due.split(',')[0]} 마감", "basis": [todo["id"]],
                    "lead": "마감이 다가오는 일이 있어요. 오늘 조금 챙겨 둘까요?",
                    "reason": "마감이 있는 할 일이다", "value": 0.8, "key": f"deadline:{todo['id']}"})
    coming = next((e for e in ev if e["id"].startswith("mem:") and "(그날은 " in e["text"]), None)
    if coming and "prepare" in allowed:
        what, day = coming["text"].split(" (그날은 ", 1)
        out.append({"type": "prepare", "text": f"{what.rstrip('.')[:30]}, 준비할 것 정리해 줘", "hint": day.split(",")[0], "basis": [coming["id"]], "lead": "곧 챙길 일이 있어요.",
                    "reason": "다가오는 일이다", "value": 0.7, "key": f"prepare:{coming['id']}"})
    return {"starters": out}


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
