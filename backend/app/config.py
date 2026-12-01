"""환경 설정. 값은 .env 또는 환경변수에서 읽는다."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[2]
load_dotenv(ROOT / ".env")

USER_ID = "demo"
TZ = "Asia/Seoul"


@dataclass(frozen=True)
class Settings:
    database_url: str
    dbos_system_url: str
    llm_provider: str          # openai | fake
    llm_model: str
    llm_small_model: str
    llm_memory_model: str      # 기억 추출 모델. 비우면 대화 모델을 쓴다(작은 모델은 지시와 삶의 일을 잘 구분하지 못했다)
    llm_effort: str
    llm_lookup_model: str      # 찾아보기 에이전트의 모델. 비우면 대화 모델(작은 모델은 한글 브랜드를 공식 표기로 잘 못 고쳤다)
    openai_api_key: str | None   # LLM 게이트웨이 키(LLM_API_KEY). 예전 이름을 그대로 쓴다
    llm_base_url: str | None
    judge_models: tuple[str, ...]   # 채점단. 시험 대상과 같은 계열의 채점은 평균에서 뺀다
    google_client_id: str | None
    google_client_secret: str | None
    google_calendar_id: str | None
    google_redirect_uri: str
    browser_mode: str          # playwright | fake
    token_key: str | None
    public_base_url: str
    access_code: str | None     # 공개 데모용 접속 암호(HTTP Basic). 설정하면 내부 주소 조회도 막는다


def load() -> Settings:
    base_url = os.getenv("LLM_BASE_URL") or None
    # 게이트웨이를 쓰면 LLM_API_KEY, OpenAI 를 직접 부르면 OPENAI_API_KEY.
    openai_key = os.getenv("LLM_API_KEY") or (None if base_url else os.getenv("OPENAI_API_KEY")) or None
    provider = os.getenv("LLM_PROVIDER") or ("openai" if openai_key else "fake")
    return Settings(
        database_url=os.getenv("DATABASE_URL", "postgresql+psycopg://agent@localhost:55432/agent"),
        dbos_system_url=os.getenv("DBOS_SYSTEM_DATABASE_URL", "postgresql://agent@localhost:55432/agent_dbos_sys"),
        llm_provider=provider,
        llm_model=os.getenv("LLM_MODEL", "gpt-6.1-terra"),
        llm_small_model=os.getenv("LLM_SMALL_MODEL", "gpt-5.4-mini"),
        llm_memory_model=os.getenv("LLM_MEMORY_MODEL") or os.getenv("LLM_MODEL", "gpt-6.1-terra"),
        llm_effort=os.getenv("LLM_REASONING_EFFORT", "low"),
        llm_lookup_model=os.getenv("LLM_LOOKUP_MODEL") or os.getenv("LLM_MODEL", "gpt-6.1-terra"),
        openai_api_key=openai_key,
        llm_base_url=base_url,
        judge_models=tuple(m.strip() for m in os.getenv(
            "JUDGE_MODELS", "anthropic/claude-sonnet-5-5,google/gemini-3.1-pro-preview,openai/gpt-6.1-sol").split(",") if m.strip()),
        google_client_id=os.getenv("GOOGLE_CLIENT_ID") or None,
        google_client_secret=os.getenv("GOOGLE_CLIENT_SECRET") or None,
        google_calendar_id=os.getenv("GOOGLE_DEMO_CALENDAR_ID") or None,
        google_redirect_uri=os.getenv("GOOGLE_REDIRECT_URI", "http://localhost:8787/api/google/callback"),
        browser_mode=os.getenv("BROWSER_MODE", "playwright"),
        token_key=os.getenv("TOKEN_ENCRYPTION_KEY") or None,
        public_base_url=os.getenv("PUBLIC_BASE_URL", "http://localhost:8787"),
        access_code=os.getenv("DEMO_ACCESS_CODE") or None,
    )


settings = load()

OPENGATEWAY = "https://apis.opengateway.ai/v1"


def wire_model(model: str) -> str:
    """OpenGateway 는 모델 이름에 제공사 접두어가 필요하다(예: openai/gpt-6.1-terra)."""
    if (settings.llm_base_url or "").rstrip("/") == OPENGATEWAY and "/" not in model:
        return f"openai/{model}"
    return model


def openai_client(**kw):
    from openai import OpenAI

    return OpenAI(api_key=settings.openai_api_key, base_url=settings.llm_base_url, **kw)
