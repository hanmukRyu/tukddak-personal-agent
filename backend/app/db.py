"""얇은 SQL 도우미. ORM 없이 text() 로 쓴다."""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine

from .config import TZ, USER_ID, settings

KST = ZoneInfo(TZ)
_engine: Engine | None = None


def engine() -> Engine:
    global _engine
    if _engine is None:
        _engine = create_engine(settings.database_url, pool_pre_ping=True, pool_size=10, max_overflow=10)
    return _engine


def set_engine(url: str) -> None:
    """테스트에서 다른 DB 를 쓸 때."""
    global _engine
    _engine = create_engine(url, pool_pre_ping=True)


def jsonb(v: Any) -> str:
    """jsonb 칸에 넣을 값(리스트 포함). 일반 리스트는 Postgres 배열로 넘어간다."""
    return json.dumps(v, ensure_ascii=False, default=str)


def _prep(params: dict[str, Any]) -> dict[str, Any]:
    out = {}
    for k, v in params.items():
        out[k] = json.dumps(v, ensure_ascii=False, default=str) if isinstance(v, dict) else v
    return out


def q(sql: str, **params: Any) -> list[dict[str, Any]]:
    with engine().begin() as c:
        res = c.execute(text(sql), _prep(params))
        if res.returns_rows:
            return [dict(r._mapping) for r in res]
        return []


def one(sql: str, **params: Any) -> dict[str, Any] | None:
    rows = q(sql, **params)
    return rows[0] if rows else None


def init_schema() -> None:
    sql = (Path(__file__).parent / "schema.sql").read_text()
    with engine().begin() as c:
        c.exec_driver_sql(sql)
    q("insert into settings (user_id) values (:u) on conflict do nothing", u=USER_ID)
    from .agent import DEFAULT_TONE

    q("update settings set persona_tone=:t where user_id=:u and persona_tone='다정하고 간결한 존댓말. 필요한 것만 말한다.'",
      t=DEFAULT_TONE, u=USER_ID)
    q(
        """insert into routines (user_id, kind, name, time_of_day, enabled)
           values (:u, 'morning_briefing', '아침 브리핑', '08:00', false)
           on conflict (user_id, kind) do nothing""",
        u=USER_ID,
    )


def install_id() -> str:
    """워크플로 ID 접두어. 앱 DB 를 초기화해도 DBOS 기록의 옛 ID 와 겹치지 않게 한다."""
    v = kv_get("install_id")
    if not v:
        import secrets

        v = secrets.token_hex(3)
        q("insert into kv (key, value) values ('install_id', cast(:v as jsonb)) on conflict do nothing", v=json.dumps(v))
        v = kv_get("install_id")
    return v


def time_offset_minutes() -> int:
    row = one("select time_offset_minutes from settings where user_id=:u", u=USER_ID)
    return int(row["time_offset_minutes"]) if row else 0


def now() -> datetime:
    """데모 시계. 설정의 time_offset_minutes 만큼 앞당길 수 있다(루틴 시험용)."""
    return datetime.now(timezone.utc) + timedelta(minutes=time_offset_minutes())


def now_kst() -> datetime:
    return now().astimezone(KST)


WEEKDAYS = "월화수목금토일"


def fmt(dt: datetime, pattern: str = "%Y-%m-%d %H:%M") -> str:
    """strftime 에 한국어 요일({wd})을 더한다."""
    return dt.strftime(pattern).replace("{wd}", WEEKDAYS[dt.weekday()])


def notify(kind: str, title: str, body: str = "", ref: dict | None = None) -> None:
    q(
        "insert into notifications (user_id, kind, title, body, ref) values (:u,:k,:t,:b,cast(:r as jsonb))",
        u=USER_ID, k=kind, t=title, b=body, r=ref or {},
    )


def kv_get(key: str, default: Any = None) -> Any:
    row = one("select value from kv where key=:k", k=key)
    return row["value"] if row else default


def kv_set(key: str, value: Any) -> None:
    q(
        """insert into kv (key, value) values (:k, cast(:v as jsonb))
           on conflict (key) do update set value=excluded.value, updated_at=now()""",
        k=key, v=json.dumps(value, ensure_ascii=False),
    )
