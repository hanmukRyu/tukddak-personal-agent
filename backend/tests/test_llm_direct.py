"""게이트웨이 없이 OpenAI 와 Gemini 를 직접 부를 때: 모델 이름으로 보낼 곳을 고르고, 두 곳이 받는 모양에 맞춘다."""

from dataclasses import replace
from types import SimpleNamespace

import pytest

from app import config, llm


class Recorder:
    """OpenAI SDK 클라이언트 자리에 놓고, 받은 인자를 적어 둔다."""

    def __init__(self) -> None:
        self.calls: list[tuple[str, dict]] = []
        self.responses = SimpleNamespace(stream=lambda **kw: self.calls.append(("responses.stream", kw)))
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=lambda **kw: self.calls.append(("chat.create", kw))))


@pytest.fixture
def direct(monkeypatch):
    monkeypatch.setattr(config, "settings", replace(config.settings, llm_base_url=None, openai_api_key="k-openai", gemini_api_key="k-gemini"))
    client = config.openai_client()
    client._clients = {"openai": Recorder(), "google": Recorder()}
    return client


def test_family_by_prefix_or_name():
    assert [config.model_family(m) for m in ("gpt-6.1-terra", "openai/gpt-6.1-sol", "gemini-3-flash-preview", "google/gemini-3.1-pro-preview",
                                             "anthropic/claude-sonnet-5-5")] == ["openai", "openai", "google", "google", "anthropic"]
    assert llm._is_openai_model("gpt-6.1-terra") and not llm._is_openai_model("gemini-3-flash-preview")


def test_direct_routes_by_model_and_drops_the_prefix(direct):
    direct.responses.stream(model="openai/gpt-6.1-terra", input="x")
    direct.chat.completions.create(model="google/gemini-3.1-pro-preview", max_tokens=10, messages=[])
    direct.chat.completions.create(model="openai/gpt-6.1-sol", max_tokens=10, messages=[])
    openai, google = direct._clients["openai"].calls, direct._clients["google"].calls
    assert openai[0] == ("responses.stream", {"model": "gpt-6.1-terra", "input": "x"})
    assert google == [("chat.create", {"model": "gemini-3.1-pro-preview", "max_tokens": 10, "messages": []})]
    assert openai[1] == ("chat.create", {"model": "gpt-6.1-sol", "max_completion_tokens": 10, "messages": []})      # OpenAI 는 max_tokens 를 받지 않는다


def test_direct_refuses_a_family_it_has_no_key_for(direct, monkeypatch):
    with pytest.raises(RuntimeError, match="직접 부를 수 없어요"):
        direct.chat.completions.create(model="anthropic/claude-sonnet-5-5", messages=[])
    monkeypatch.setattr(config, "settings", replace(config.settings, gemini_api_key=None))
    with pytest.raises(RuntimeError, match="직접 부를 수 없어요"):
        config.openai_client().chat.completions.create(model="google/gemini-3.1-pro-preview", messages=[])


def test_gateway_keeps_the_prefix(monkeypatch):
    monkeypatch.setattr(config, "settings", replace(config.settings, llm_base_url=config.OPENGATEWAY, openai_api_key="k"))
    assert config.wire_model("gpt-6.1-terra") == "openai/gpt-6.1-terra"
    assert config.wire_model("google/gemini-3.1-pro-preview") == "google/gemini-3.1-pro-preview"
    assert not isinstance(config.openai_client(), config.DirectClient)


def test_judges_are_limited_to_what_can_be_called_directly(monkeypatch):
    for name in ("LLM_BASE_URL", "LLM_API_KEY"):
        monkeypatch.setenv(name, "")
    monkeypatch.delenv("JUDGE_MODELS", raising=False)
    monkeypatch.setenv("OPENAI_API_KEY", "k-openai")
    monkeypatch.setenv("GEMINI_API_KEY", "k-gemini")
    assert config.load().judge_models == ("google/gemini-3.1-pro-preview", "openai/gpt-6.1-sol")
    monkeypatch.setenv("GEMINI_API_KEY", "")
    assert config.load().judge_models == ("openai/gpt-6.1-sol",)
    monkeypatch.setenv("LLM_BASE_URL", config.OPENGATEWAY)
    monkeypatch.setenv("LLM_API_KEY", "k-gateway")
    got = config.load()
    assert len(got.judge_models) == 3 and got.openai_api_key == "k-gateway"


def test_gemini_signature_goes_back_with_the_tool_call():
    items = [{"role": "user", "content": "서울 날씨"},
             {"type": "function_call", "call_id": "c1", "name": "weather", "arguments": "{}", "extra_content": {"google": {"thought_signature": "sig"}}},
             {"type": "function_call_output", "call_id": "c1", "output": "{}"}]
    call = llm.to_chat_messages("지시", items)[2]["tool_calls"][0]
    assert call["extra_content"] == {"google": {"thought_signature": "sig"}}
