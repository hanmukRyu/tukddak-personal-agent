"""Exercise side-model accounting without network calls or a real model."""

from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from dataclasses import replace
from threading import Event
from types import SimpleNamespace as Obj

import pytest

from app import browser, llm, lookup


def _responses(monkeypatch, stream):
    client = Obj(responses=Obj(stream=stream))
    monkeypatch.setattr(llm, "_stream_client", client)
    return client


@contextmanager
def _response_stream(final, events=()):
    class Stream:
        def __iter__(self):
            return iter(events)

        def get_final_response(self):
            if isinstance(final, Exception):
                raise final
            return final

    yield Stream()


def _counts(meter):
    stats = meter.snapshot()["web_lookup"]
    return tuple(stats[k] for k in ("calls", "usage_known", "usage_unknown", "pending_calls", "pending_jobs", "input", "cached", "output"))


@pytest.mark.parametrize("succeeds", [True, False])
def test_responses_retries_count_all_dispatches(monkeypatch, succeeds):
    attempts = []
    result = Obj(usage={"input_tokens": 42, "input_tokens_details": {"cached_tokens": 12}, "output_tokens": 7})

    def stream(**kwargs):
        attempts.append(kwargs)
        if len(attempts) < 3 or not succeeds:
            raise TimeoutError("stalled")
        return _response_stream(result, [Obj(type="response.completed", response=result)])

    _responses(monkeypatch, stream)
    meter = llm.Meter()
    with llm.metering(meter, "web_lookup"):
        if succeeds:
            assert llm.responses_final(input="rough") is result
        else:
            with pytest.raises(TimeoutError, match="stalled"):
                llm.responses_final(input="rough")
    assert attempts == [{"input": "rough"}] * 3
    assert _counts(meter) == ((3, 1, 2, 0, 0, 42, 12, 7) if succeeds else (3, 0, 3, 0, 0, 0, 0, 0))


def test_responses_incomplete_counts_usage_even_if_sdk_raises(monkeypatch):
    incomplete = Obj(usage={"input_tokens": 8, "output_tokens": 1}, incomplete_details=Obj(reason="limit"))
    _responses(monkeypatch, lambda **_: _response_stream(
        RuntimeError("no final response"), [Obj(type="response.incomplete", response=incomplete)]))
    meter = llm.Meter()
    with llm.metering(meter, "web_lookup"), pytest.raises(llm.OutputCut, match="limit"):
        llm.responses_final(input="rough")
    assert _counts(meter) == (1, 1, 0, 0, 0, 8, 0, 1)


@pytest.mark.parametrize("images", [None, [b"image"]])
def test_chat_structured_distinguishes_reported_zero_from_failed_dispatch(images):
    def create(**kwargs):
        if kwargs["messages"][0]["content"].startswith("fail"):
            raise RuntimeError("unavailable")
        return Obj(usage={"prompt_tokens": 0, "completion_tokens": 0}, choices=[Obj(message=Obj(content="{}"))])

    adapter = object.__new__(llm.OpenAILLM)
    adapter.client = Obj(chat=Obj(completions=Obj(create=create)))
    meter = llm.Meter()
    with llm.metering(meter, "web_lookup"):
        assert adapter.complete_json(instructions="return JSON", input="rough", schema={}, model="gemini", images=images) == {}
        with pytest.raises(RuntimeError, match="unavailable"):
            adapter.complete_json(instructions="fail", input="rough", schema={}, model="gemini", images=images)
    assert _counts(meter) == (2, 1, 1, 0, 0, 0, 0, 0)


@pytest.mark.parametrize("model", ["gpt-6.1-sol", "gemini"])
def test_side_stream_accounts_usage_despite_end_of_stream_failure(model):
    reported = {"input_tokens": 8, "output_tokens": 1}

    @contextmanager
    def chat_stream(**_):
        def chunks():
            yield Obj(usage=reported, choices=[])
            raise RuntimeError("broken stream")

        yield chunks()

    terminal = Obj(type="response.failed", response=Obj(usage=reported))
    adapter = object.__new__(llm.OpenAILLM)
    adapter.stream_client = Obj(
        responses=Obj(stream=lambda **_: _response_stream(RuntimeError("broken stream"), [terminal])),
        chat=Obj(completions=Obj(create=chat_stream)),
    )
    meter = llm.Meter()
    with llm.metering(meter, "web_lookup"), pytest.raises(RuntimeError, match="broken stream"):
        list(adapter.stream(instructions="", input=[], tools=[], model=model))
    assert _counts(meter) == (1, 1, 0, 0, 0, 8, 0, 1)


@pytest.mark.parametrize("block_before_dispatch", [True, False])
def test_lookup_keeps_meter_across_both_pools_and_reports_pending_search(monkeypatch, block_before_dispatch):
    blocked, release = Event(), Event()
    futures = []

    class TrackingExecutor(ThreadPoolExecutor):
        def submit(self, *args, **kwargs):
            future = super().submit(*args, **kwargs)
            futures.append(future)
            return future

    def block():
        blocked.set()
        assert release.wait(10), "test did not release refined search"

    class HostedBrowser(browser.PlaywrightBrowser):
        def search_with_summary(self, query, limit=5, style="detail"):
            if query == "refined query" and block_before_dispatch:
                block()
            return super().search_with_summary(query, limit, style)

    @contextmanager
    def stream(**kwargs):
        if "tools" not in kwargs:
            result = Obj(output_text='{"kind":"fact","query":"refined query"}', usage={"input_tokens": 5, "output_tokens": 1})
        else:
            if kwargs["input"].endswith("raw question"):
                assert blocked.wait(10), "refined search did not block"
            elif not block_before_dispatch:
                block()
            citation = Obj(type="url_citation", url="https://example.com/result", title="Result")
            result = Obj(output_text="Found", usage={"input_tokens": 15, "output_tokens": 3},
                         output=[Obj(type="message", content=[Obj(annotations=[citation])])])
        with _response_stream(result) as response:
            yield response

    monkeypatch.setattr(browser, "settings", replace(browser.settings, openai_api_key="stub"))
    monkeypatch.setattr(lookup, "settings", replace(lookup.settings, llm_lookup_model="gpt-6.1-sol"))
    monkeypatch.setattr(lookup, "get_browser", HostedBrowser)
    monkeypatch.setattr(lookup, "ThreadPoolExecutor", TrackingExecutor)
    monkeypatch.setattr(lookup, "get_llm", lambda: object.__new__(llm.OpenAILLM))
    _responses(monkeypatch, stream)
    meter = llm.Meter()
    try:
        with llm.metering(meter, "web_lookup"):
            result = lookup.run("raw question")
        assert not release.is_set()
        assert result["searched"] == ["raw question"]
        frozen = meter.snapshot()
        pending = int(not block_before_dispatch)
        assert _counts(meter) == (2 + pending, 2, 0, pending, 1, 20, 0, 4)
    finally:
        release.set()
        for future in list(futures):
            future.result(timeout=10)
    assert _counts(meter) == (3, 3, 0, 0, 0, 35, 0, 7)
    assert frozen["web_lookup"]["pending_jobs"] == 1
