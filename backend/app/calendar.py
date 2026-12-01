"""캘린더 어댑터. 구글 키가 있으면 구글 캘린더(데모 전용 보조 캘린더), 없으면 가짜 캘린더."""

from __future__ import annotations

import json
from datetime import datetime, timedelta
from typing import Any, Protocol
from urllib.parse import urlencode

import httpx

from . import db
from .config import settings


class Calendar(Protocol):
    name: str
    is_fake: bool

    def list(self, start: datetime, end: datetime) -> list[dict[str, Any]]: ...
    def add(self, summary: str, start: datetime, end: datetime, location: str | None = None,
            attendees: list[str] | None = None) -> dict[str, Any]: ...
    def delete(self, event_id: str) -> bool: ...
    def get(self, event_id: str) -> dict[str, Any] | None: ...
    def update(self, event_id: str, summary: str | None = None, start: datetime | None = None,
               end: datetime | None = None, location: str | None = None) -> dict[str, Any] | None: ...


def _ev(row: dict) -> dict[str, Any]:
    return {
        "id": str(row["id"]),
        "summary": row["summary"],
        "start": row["start_at"].astimezone(db.KST).isoformat(),
        "end": row["end_at"].astimezone(db.KST).isoformat(),
        "attendees": row["attendees"] or [],
        "location": row["location"],
        "created_by_agent": row["created_by_agent"],
    }


class FakeCalendar:
    name = "캘린더(로컬 DB)"
    is_fake = True

    def list(self, start: datetime, end: datetime) -> list[dict[str, Any]]:
        rows = db.q(
            """select * from fake_calendar_events where user_id=:u and start_at < :e and end_at > :s
               order by start_at""",
            u=db.uid(), s=start, e=end,
        )
        return [_ev(r) for r in rows]

    def add(self, summary, start, end, location=None, attendees=None) -> dict[str, Any]:
        row = db.one(
            """insert into fake_calendar_events (user_id, summary, start_at, end_at, location, attendees, created_by_agent)
               values (:u,:s,:st,:en,:l,cast(:a as jsonb), true) returning *""",
            u=db.uid(), s=summary, st=start, en=end, l=location, a=db.jsonb(attendees or []),
        )
        return _ev(row)

    def delete(self, event_id: str) -> bool:
        rows = db.q("delete from fake_calendar_events where id=:i and user_id=:u returning id", i=int(event_id), u=db.uid())
        return bool(rows)

    def get(self, event_id: str) -> dict[str, Any] | None:
        if not str(event_id).isdigit():
            return None
        row = db.one("select * from fake_calendar_events where id=:i and user_id=:u", i=int(event_id), u=db.uid())
        return _ev(row) if row else None

    def update(self, event_id, summary=None, start=None, end=None, location=None) -> dict[str, Any] | None:
        if not str(event_id).isdigit():
            return None
        row = db.one(
            """update fake_calendar_events set summary=coalesce(:s, summary), start_at=coalesce(:st, start_at),
               end_at=coalesce(:en, end_at), location=coalesce(:l, location)
               where id=:i and user_id=:u returning *""",
            s=summary, st=start, en=end, l=location, i=int(event_id), u=db.uid(),
        )
        return _ev(row) if row else None


def seed_fake_calendar() -> None:
    """데모 시나리오용 일정. 이미 있으면 넣지 않는다."""
    if db.one("select 1 as x from fake_calendar_events where user_id=:u limit 1", u=db.uid()):
        return
    base = db.now_kst().replace(hour=0, minute=0, second=0, microsecond=0)
    seeds = [
        ("팀 주간 회의", 1, 9, 0, 60, None),
        ("점심: 민지와", 1, 12, 30, 60, "광화문"),
        ("요가 수업", 2, 19, 0, 60, "동네 요가원"),
        ("분기 리뷰 미팅", 3, 8, 30, 90, None),
        ("엄마 생신 저녁", 5, 18, 30, 120, "본가"),
    ]
    for summary, day, h, m, dur, loc in seeds:
        st = base + timedelta(days=day, hours=h, minutes=m)
        db.q(
            """insert into fake_calendar_events (user_id, summary, start_at, end_at, location)
               values (:u,:s,:st,:en,:l)""",
            u=db.uid(), s=summary, st=st, en=st + timedelta(minutes=dur), l=loc,
        )


# ---------------------------------------------------------------------------
# 구글 캘린더 (OAuth 테스트 모드). 키가 없는 환경에서는 실행 검증을 하지 못했다.
# 쓰기는 GOOGLE_DEMO_CALENDAR_ID 의 보조 캘린더에만 하고, 초대 메일은 보내지 않는다(sendUpdates=none).
# ---------------------------------------------------------------------------

GOOGLE_SCOPES = "https://www.googleapis.com/auth/calendar.events"


def _fernet():
    from cryptography.fernet import Fernet

    if not settings.token_key:
        raise RuntimeError("TOKEN_ENCRYPTION_KEY 가 필요합니다")
    return Fernet(settings.token_key.encode())


def google_auth_url(state: str) -> str:
    params = {
        "client_id": settings.google_client_id,
        "redirect_uri": settings.google_redirect_uri,
        "response_type": "code",
        "scope": GOOGLE_SCOPES,
        "access_type": "offline",
        "prompt": "consent",
        "state": state,
    }
    return "https://accounts.google.com/o/oauth2/v2/auth?" + urlencode(params)


def google_exchange_code(code: str) -> None:
    r = httpx.post("https://oauth2.googleapis.com/token", data={
        "code": code, "client_id": settings.google_client_id, "client_secret": settings.google_client_secret,
        "redirect_uri": settings.google_redirect_uri, "grant_type": "authorization_code"}, timeout=20)
    r.raise_for_status()
    tok = r.json()
    tok["obtained_at"] = db.now().timestamp()
    db.q(
        """insert into connections (user_id, provider, token_ciphertext, scopes) values (:u,'google',:c,:s)
           on conflict (user_id, provider) do update set token_ciphertext=excluded.token_ciphertext,
           scopes=excluded.scopes, updated_at=now()""",
        u=db.uid(), c=_fernet().encrypt(json.dumps(tok).encode()).decode(), s=GOOGLE_SCOPES,
    )


class GoogleCalendar:
    name = "구글 캘린더(데모 보조 캘린더)"
    is_fake = False

    def _token(self) -> str:
        row = db.one("select token_ciphertext from connections where user_id=:u and provider='google'", u=db.uid())
        if not row:
            raise RuntimeError("구글 캘린더가 연결되지 않았어요. 설정에서 연결해 주세요.")
        tok = json.loads(_fernet().decrypt(row["token_ciphertext"].encode()))
        if db.now().timestamp() > tok.get("obtained_at", 0) + tok.get("expires_in", 0) - 60:
            r = httpx.post("https://oauth2.googleapis.com/token", data={
                "client_id": settings.google_client_id, "client_secret": settings.google_client_secret,
                "refresh_token": tok["refresh_token"], "grant_type": "refresh_token"}, timeout=20)
            r.raise_for_status()
            tok.update(r.json())
            tok["obtained_at"] = db.now().timestamp()
            db.q("update connections set token_ciphertext=:c, updated_at=now() where user_id=:u and provider='google'",
                 c=_fernet().encrypt(json.dumps(tok).encode()).decode(), u=db.uid())
        return tok["access_token"]

    def _base(self) -> str:
        return f"https://www.googleapis.com/calendar/v3/calendars/{settings.google_calendar_id}/events"

    def _map(self, e: dict) -> dict[str, Any]:
        return {
            "id": e["id"], "summary": e.get("summary", ""),
            "start": e["start"].get("dateTime") or e["start"].get("date"),
            "end": e["end"].get("dateTime") or e["end"].get("date"),
            "attendees": [a["email"] for a in e.get("attendees", [])],
            "location": e.get("location"),
            "created_by_agent": e.get("extendedProperties", {}).get("private", {}).get("agent") == "1",
        }

    def list(self, start, end):
        r = httpx.get(self._base(), headers={"Authorization": f"Bearer {self._token()}"}, params={
            "timeMin": start.isoformat(), "timeMax": end.isoformat(), "singleEvents": "true", "orderBy": "startTime"}, timeout=20)
        r.raise_for_status()
        return [self._map(e) for e in r.json().get("items", [])]

    def add(self, summary, start, end, location=None, attendees=None):
        body = {"summary": summary, "start": {"dateTime": start.isoformat()}, "end": {"dateTime": end.isoformat()},
                "extendedProperties": {"private": {"agent": "1"}}}
        if location:
            body["location"] = location
        if attendees:
            body["attendees"] = [{"email": a} for a in attendees]
        r = httpx.post(self._base(), headers={"Authorization": f"Bearer {self._token()}"},
                       params={"sendUpdates": "none"}, json=body, timeout=20)
        r.raise_for_status()
        return self._map(r.json())

    def get(self, event_id: str):
        r = httpx.get(f"{self._base()}/{event_id}", headers={"Authorization": f"Bearer {self._token()}"}, timeout=20)
        return self._map(r.json()) if r.status_code == 200 else None

    def update(self, event_id, summary=None, start=None, end=None, location=None):
        body: dict[str, Any] = {}
        if summary:
            body["summary"] = summary
        if start:
            body["start"] = {"dateTime": start.isoformat()}
        if end:
            body["end"] = {"dateTime": end.isoformat()}
        if location:
            body["location"] = location
        r = httpx.patch(f"{self._base()}/{event_id}", headers={"Authorization": f"Bearer {self._token()}"},
                        params={"sendUpdates": "none"}, json=body, timeout=20)
        return self._map(r.json()) if r.status_code == 200 else None

    def delete(self, event_id: str) -> bool:
        r = httpx.delete(f"{self._base()}/{event_id}", headers={"Authorization": f"Bearer {self._token()}"},
                         params={"sendUpdates": "none"}, timeout=20)
        return r.status_code in (200, 204)


def google_configured() -> bool:
    return bool(settings.google_client_id and settings.google_client_secret and settings.google_calendar_id and settings.token_key)


def get_calendar() -> Calendar:
    if google_configured() and db.one("select 1 as x from connections where user_id=:u and provider='google'", u=db.uid()):
        return GoogleCalendar()
    return FakeCalendar()


def parse_dt(value: str) -> datetime:
    dt = datetime.fromisoformat(value)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=db.KST)
    return dt
