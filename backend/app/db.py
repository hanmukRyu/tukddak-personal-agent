"""얇은 SQL 도우미. ORM 없이 text() 로 쓴다."""

from __future__ import annotations

import contextvars
import json
import threading
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable, Iterator
from zoneinfo import ZoneInfo

from sqlalchemy import create_engine, text
from sqlalchemy.engine import Connection, Engine

from . import auth
from .config import LOCAL_USER, TZ, settings

KST = ZoneInfo(TZ)
_engine: Engine | None = None

# ---------------------------------------------------------------- 지금 누구의 일을 하고 있는가
# 모든 데이터(대화·기억·일정·메모·제안·작업·승인·알림)는 user_id 로 나뉜다. 요청이 들어오면 세션 쿠키의 사용자로,
# 뒤에서 도는 일(워크플로, 스케줄러)은 그 일을 맡긴 사용자로 acting_as() 를 걸고 돈다.
# 로그인을 끈 서버(로컬 개발, 테스트, 평가)는 한 사용자(LOCAL_USER)로 돈다.
_user: contextvars.ContextVar[str | None] = contextvars.ContextVar("pa_user", default=None)


class NoUser(RuntimeError):
    """로그인이 필요한 서버에서 사용자를 정하지 않은 채 데이터에 닿으려 했다. 다른 사람의 데이터로 새지 않게 여기서 멈춘다."""


def uid() -> str:
    u = _user.get()
    if u:
        return u
    if auth.cfg.required:
        raise NoUser("사용자가 정해지지 않았어요")
    return LOCAL_USER


@contextmanager
def acting_as(user_id: str) -> Iterator[str]:
    token = _user.set(user_id)
    try:
        yield user_id
    finally:
        _user.reset(token)


def spawn(target: Callable[[], Any], name: str) -> threading.Thread:
    """지금 사용자를 그대로 이어받는 스레드를 띄운다(새 스레드는 사용자를 물려받지 않는다)."""
    ctx = contextvars.copy_context()
    t = threading.Thread(target=lambda: ctx.run(target), name=name, daemon=True)
    t.start()
    return t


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


_transaction: contextvars.ContextVar[tuple[threading.Thread, Connection] | None] = contextvars.ContextVar("pa_transaction", default=None)


def _active_connection() -> Connection | None:
    current = _transaction.get()
    return current[1] if current and current[0] is threading.current_thread() else None


@contextmanager
def transaction() -> Iterator[None]:
    """Keep synchronous queries on one connection until commit. Do not spawn work inside."""
    if _active_connection() is not None:
        yield
        return
    with engine().begin() as conn:
        token = _transaction.set((threading.current_thread(), conn))
        try:
            yield
        finally:
            _transaction.reset(token)


def in_transaction() -> bool:
    """지금 열어 둔 트랜잭션 안인가. 그 안에서 적은 것은 끝날 때까지 다른 연결(맥 앱의 물음 등)에 보이지 않는다."""
    return _active_connection() is not None


def q(sql: str, **params: Any) -> list[dict[str, Any]]:
    def execute(conn: Connection) -> list[dict[str, Any]]:
        res = conn.execute(text(sql), _prep(params))
        return [dict(r._mapping) for r in res] if res.returns_rows else []

    conn = _active_connection()
    if conn is not None:
        return execute(conn)
    with engine().begin() as conn:
        return execute(conn)


def one(sql: str, **params: Any) -> dict[str, Any] | None:
    rows = q(sql, **params)
    return rows[0] if rows else None


def init_schema() -> None:
    sql = (Path(__file__).parent / "schema.sql").read_text()
    with engine().begin() as c:
        c.exec_driver_sql(sql)
    from .agent import migrate_default_tone

    migrate_default_tone()
    if not auth.cfg.required:
        ensure_user(LOCAL_USER)


def ensure_user(user_id: str) -> None:
    """처음 온 사용자의 설정과 아침 브리핑 루틴을 만든다. 이미 있으면 다녀간 시각만 고친다."""
    from .voice import DEFAULT_NAME, DEFAULT_TONE   # 표의 기본값은 예전 것일 수 있어, 지금의 기본 이름과 말투를 직접 넣는다

    q("""insert into settings (user_id, persona_name, persona_tone) values (:u, :n, :t)
         on conflict (user_id) do update set last_seen_at=now()""", u=user_id, n=DEFAULT_NAME, t=DEFAULT_TONE)
    q(
        """insert into routines (user_id, kind, name, time_of_day, enabled)
           values (:u, 'morning_briefing', '아침 브리핑', '08:00', false)
           on conflict (user_id, kind) do nothing""",
        u=user_id,
    )


def user_ids(seen_within_days: int | None = None) -> list[str]:
    """뒤에서 도는 일이 돌아볼 사용자들. seen_within_days 를 주면 그 안에 다녀간 사람만."""
    if not auth.cfg.required:      # 로그인을 끈 서버는 한 사용자뿐이고, 늘 쓰고 있는 것으로 본다
        return [LOCAL_USER]
    # 로그인이 켜진 서버에서는 예전에 모두가 함께 쓰던 한 벌(LOCAL_USER)을 돌리지 않는다. 아무도 볼 수 없는 결과에 모델을 부르게 된다.
    if seen_within_days is None:
        return [r["user_id"] for r in q("select user_id from settings where user_id <> :l order by user_id", l=LOCAL_USER)]
    return [r["user_id"] for r in q("""select user_id from settings where user_id <> :l and last_seen_at > now() - make_interval(days => :d)
                                       order by user_id""", l=LOCAL_USER, d=seen_within_days)]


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
    u = _user.get() or (None if auth.cfg.required else LOCAL_USER)
    if not u:      # 사용자와 상관없는 일(공용 캐시 등)은 실제 시각으로 돈다
        return 0
    row = one("select time_offset_minutes from settings where user_id=:u", u=u)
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
        u=uid(), k=kind, t=title, b=body, r=ref or {},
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


def epoch() -> int:
    """이 사용자가 데이터를 초기화한 횟수. 날짜로 번호를 매기는 워크플로(아침 브리핑)의 번호에 넣어, 초기화 뒤 같은 날에도 다시 돌 수 있게 한다."""
    return int(kv_get(f"epoch:{uid()}", 0))


def bump_epoch() -> None:
    kv_set(f"epoch:{uid()}", epoch() + 1)


def ukv_get(key: str, default: Any = None) -> Any:
    """사용자별 값(kv 의 키 앞에 사용자를 붙인다)."""
    return kv_get(f"u:{uid()}:{key}", default)


def ukv_set(key: str, value: Any) -> None:
    kv_set(f"u:{uid()}:{key}", value)
