"""환경 설정. 값은 .env 또는 환경변수에서 읽는다."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[2]
load_dotenv(ROOT / ".env")

LOCAL_USER = "demo"   # 로그인을 끈 서버(로컬 개발, 테스트, 평가)의 한 사용자. 로그인한 사용자는 뚝딱 계정의 id 를 쓴다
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
    require_login: bool         # 뚝딱 계정 로그인이 있어야 API 를 쓴다(외부에 여는 서버). app/auth.py
    supabase_url: str | None    # 뚝딱의 Supabase 프로젝트 주소(로그인 확인용)
    supabase_key: str | None    # 그 프로젝트의 공개(publishable) 키
    login_allowed_emails: tuple[str, ...]   # 비어 있으면 뚝딱 계정이면 누구나. 'a@b.com' 또는 '@b.com'
    session_secret: str | None  # 세션 쿠키 서명 키
    tukddak_web_url: str        # 뚝딱 웹 주소("뚝딱에서 열기"가 여는 곳)
    tukddak_dev_token: str | None   # 로그인을 끈 서버(로컬 개발, 평가)에서만 쓰는 뚝딱 토큰. 로그인이 켜지면 무시한다
    llm_reader_model: str           # 자료 담당의 모델(사진·문서 읽기, 풀이, 해석). 비우면 대화 모델
    attach_keep_days: int           # 선생님이 올린 원본 파일을 보관하는 날 수
    toss_client_key: str | None     # 토스페이먼츠 결제위젯의 공개 열쇠. 없으면 이 앱에서 크레딧을 충전하지 못한다(app/credits.py)
    toss_secret_key: str | None     # 테스트 열쇠(test_…)로 붙일 때만 쓴다. 라이브 결제의 승인은 뚝딱이 한다

    @property
    def public(self) -> bool:
        """밖에 열어 둔 서버인가. 그렇다면 비서의 웹 조회가 이 컴퓨터와 내부망을 보지 못하게 막는다."""
        return bool(self.access_code or self.require_login)


def _tukddak_web(supabase_url: str) -> str:
    """'뚝딱에서 열기'가 여는 뚝딱 웹. 로그인에 쓰는 Supabase 가 stage 면 stage 웹, 아니면 운영 웹이다(TUKDDAK_WEB_URL 로 바꿀 수 있다)."""
    return "https://whip-up-staging-1027491237350.asia-northeast1.run.app" if "stqhhbefqkxconbabpmv" in supabase_url else "https://tukddak.com"


def tukddak_agent(supabase_url: str) -> str:
    """뚝딱의 지문 분석 서비스 주소. 뚝딱 웹(src/config/passageAgentTargets.ts)과 같이 로그인하는 Supabase 로 stage 와 운영을 가린다.
    그 밖(가짜 뚝딱 서버)은 그 서버의 /api/v1 이다. TUKDDAK_AGENT_URL 로 바꿀 수 있다."""
    if os.getenv("TUKDDAK_AGENT_URL"):
        return os.environ["TUKDDAK_AGENT_URL"].rstrip("/")
    if "stqhhbefqkxconbabpmv" in supabase_url:
        return "https://tukddak-agent-api-staging-oop35x7c2q-du.a.run.app/api/v1"
    if "wrkrikojpklgpqeytkou" in supabase_url:
        return "https://tukddak-agent-api-prod-oop35x7c2q-du.a.run.app/api/v1"
    return supabase_url.rstrip("/") + "/api/v1"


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
        require_login=os.getenv("REQUIRE_LOGIN", "") in ("1", "true", "yes"),
        supabase_url=os.getenv("SUPABASE_URL") or None,
        supabase_key=os.getenv("SUPABASE_PUBLISHABLE_KEY") or None,
        login_allowed_emails=tuple(e.strip().lower() for e in os.getenv("LOGIN_ALLOWED_EMAILS", "").split(",") if e.strip()),
        session_secret=os.getenv("SESSION_SECRET") or None,
        tukddak_web_url=(os.getenv("TUKDDAK_WEB_URL") or _tukddak_web(os.getenv("SUPABASE_URL") or "")).rstrip("/"),
        tukddak_dev_token=os.getenv("TUKDDAK_DEV_TOKEN") or None,
        llm_reader_model=os.getenv("LLM_READER_MODEL") or os.getenv("LLM_MODEL", "gpt-6.1-terra"),
        attach_keep_days=int(os.getenv("ATTACH_KEEP_DAYS", "7")),
        toss_client_key=os.getenv("TOSS_CLIENT_KEY") or None,
        toss_secret_key=os.getenv("TOSS_SECRET_KEY") or None,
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
