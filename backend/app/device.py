"""선생님의 맥(뚝딱 조교 맥 앱)에게 일을 시키고 결과를 받는다.

비서는 서버에서 돈다. 맥의 파일, 메모, 캘린더를 쓰려면 도구가 여기에 "시킬 일"을 적고(ask), 맥 앱이 그것을 가져가(take) 맥에서 한 뒤 결과를 돌려준다(finish).
맥 앱은 켜져 있는 동안 몇 초마다 시킬 일을 묻는다. 그 물음이 곧 "켜져 있다"는 신호다.

- 계정마다 맥은 한 대다. 새 맥이 등록하면 그 맥이 쓰는 맥이 된다.
- 등록(hello)은 로그인만으로 되지만, 시킬 일을 가져가고 결과를 돌려주는 것은 등록할 때 맡긴 열쇠가 있어야 한다(서버에는 해시만 둔다).
  그래서 같은 계정의 다른 브라우저나 화면 안의 스크립트가 등록된 맥의 이름으로 결과를 지어 보내지 못한다.
  막지 못하는 것: 로그인한 쪽은 새 기기로 등록해 지금의 맥을 밀어낼 수 있다(그러면 그쪽이 맥이 된다). 밀려난 맥 앱은 '다른 기기가 연결됐어요'를 보인다.
  등록에 맥 앱의 확인을 받게 하는 것은 하지 않았다(설계의 "알고 두는 것").
- 맥이 LAPSE_DAYS 동안 한 번도 묻지 않으면 연결이 끊긴 것으로 본다(웹 화면에는 끊는 단추가 없다).
- 할 수 있는 일은 OPS 에 적힌 것뿐이다. 임의의 명령을 시키는 일은 없다.

설계: docs/superpowers/specs/2026-12-11-mac-app-design.md
"""

from __future__ import annotations

import hashlib
import hmac
import re
import time
from datetime import datetime, timedelta
from typing import Any

from . import db

POLL_SEC = 2            # 맥 앱의 창이 보일 때 묻는 간격
IDLE_POLL_SEC = 15      # 창이 닫혀 있을 때
ONLINE_SEC = 40         # 마지막으로 물어 온 지 이 안이면 켜져 있다고 본다(창이 닫힌 채의 간격 두 번 남짓)
LAPSE_DAYS = 14         # 이만큼 오지 않으면 연결이 끊긴 것으로 본다
REQUEST_TTL_SEC = 60    # 시킬 일이 이만큼 지나면 죽은 것으로 본다. 맥 앱도 오래된 것은 하지 않는다
WAIT_SEC = 30           # 도구가 결과를 기다리는 시간
# 오래 걸리는 일은 더 기다린다. 창이 닫힌 맥 앱은 IDLE_POLL_SEC 뒤에야 일을 가져가고, 메모 앱 스크립트는 25초까지 돈다(macos 의 Notes.swift).
SLOW_OPS = {"notes.search": IDLE_POLL_SEC + 25 + 5, "notes.read": IDLE_POLL_SEC + 25 + 5}
CALENDAR_PAST_DAYS, CALENDAR_FUTURE_DAYS = 30, 180      # 맥이 서버에 보내 두는 일정의 기간

# 맥에게 시킬 수 있는 일과 그 일에 필요한 것(맥 앱의 설정에서 켠 것).
OPS = {"files.search": "files", "files.read": "files", "notes.search": "notes", "notes.read": "notes",
       "calendar.list": "calendar", "calendar.add": "calendar", "calendar.update": "calendar", "calendar.delete": "calendar"}
_ID = re.compile(r"[0-9A-Fa-f-]{8,64}")


class Unavailable(Exception):
    """맥에게 시키지 못했다. code 로 까닭을 가린다:
    unregistered(맥을 연결한 적이 없다) · offline(앱이 꺼져 있거나 맥이 잠들었다) · paused(잠시 멈춤) · off(설정에서 꺼 둔 기능) · timeout(답이 오지 않았다)."""

    def __init__(self, code: str, message: str = "") -> None:
        super().__init__(message or code)
        self.code = code


class Failed(Exception):
    """맥이 하지 못했다고 답했다. code 는 맥 앱이 준 것이다(not_allowed, not_found, too_big, permission, locked, unsupported, failed, rejected)."""

    def __init__(self, code: str, message: str = "") -> None:
        super().__init__(message or code)
        self.code, self.message = code, message


class Denied(Exception):
    """기기 주소를 쓸 수 없다. status 는 맥 앱에 돌려줄 HTTP 상태다(403: 열쇠가 틀렸다, 409: 다른 기기가 등록됐다)."""

    def __init__(self, status: int, detail: str) -> None:
        super().__init__(detail)
        self.status, self.detail = status, detail


def _hash(key: str) -> str:
    return hashlib.sha256(key.encode()).hexdigest()


def _folders(capabilities: dict) -> list[str]:
    return [str(f)[:80] for f in (capabilities.get("folders") or []) if str(f).strip()][:20]


def _clean(capabilities: Any) -> dict:
    c = capabilities if isinstance(capabilities, dict) else {}
    return {"folders": _folders(c), "notes": c.get("notes") is True, "calendar": c.get("calendar") is True}


# ---------------------------------------------------------------- 등록과 상태

def forget() -> None:
    """이 계정의 맥 연결을 끊는다. 일정 사본과 남은 시킬 일도 지운다. 맥 캘린더에 넣어 둔 일정은 맥에 그대로 남는다."""
    db.q("delete from device_calendar_events where user_id=:u", u=db.uid())
    db.q("delete from device_requests where user_id=:u", u=db.uid())
    db.q("delete from devices where user_id=:u", u=db.uid())


def current() -> dict | None:
    """이 계정에 연결된 맥. 없거나 오래 오지 않아 끊긴 것으로 보면 None."""
    row = db.one("select * from devices where user_id=:u", u=db.uid())
    if row and row["last_seen_at"] < db.now() - timedelta(days=LAPSE_DAYS):
        forget()
        return None
    return row


def registered() -> bool:
    try:
        return current() is not None
    except db.NoUser:      # 사용자를 정하지 않고 도구 목록을 보는 자리(평가 도구 등)
        return False


def online(dev: dict | None) -> bool:
    return bool(dev) and not dev["paused"] and dev["last_seen_at"] >= db.now() - timedelta(seconds=ONLINE_SEC)


def can(dev: dict | None, what: str) -> bool:
    """맥 앱의 설정에서 켜 둔 것인가. what 은 files · notes · calendar."""
    caps = (dev or {}).get("capabilities") or {}
    return bool(caps.get("folders")) if what == "files" else caps.get(what) is True


def uses_calendar() -> bool:
    """이 계정의 캘린더가 맥 캘린더인가(맥을 연결했고 캘린더를 켰다). 맥이 지금 꺼져 있어도 그렇다."""
    try:
        return can(current(), "calendar")
    except db.NoUser:
        return False


def hello(device_id: str, key: str, name: str = "", app_version: str = "", capabilities: Any = None, paused: bool = False) -> dict:
    """맥 앱이 켜질 때와 설정이 바뀔 때 부른다. 처음 보는 기기면 이 계정의 맥으로 삼는다(전에 있던 맥은 밀려난다)."""
    if not _ID.fullmatch(device_id or "") or not 16 <= len(key or "") <= 200:
        raise Denied(400, "bad device")
    caps, now = _clean(capabilities), db.now()
    row = db.one("select * from devices where user_id=:u", u=db.uid())
    if row and row["device_id"] == device_id:
        if not hmac.compare_digest(row["key_hash"], _hash(key)):
            raise Denied(403, "bad key")
        was = row["capabilities"].get("calendar") is True
        if was and not caps["calendar"]:      # 캘린더를 껐다. 사본을 남겨 두지 않는다
            db.q("delete from device_calendar_events where user_id=:u", u=db.uid())
            db.q("update devices set calendar_from=null, calendar_to=null, calendar_synced_at=null where user_id=:u", u=db.uid())
        db.q("""update devices set name=:n, app_version=:v, capabilities=cast(:c as jsonb), paused=:p, last_seen_at=:now where user_id=:u""",
             n=name[:80], v=app_version[:40], c=caps, p=bool(paused), now=now, u=db.uid())
        if was != caps["calendar"]:
            _calendar_changed()
    else:
        forget()      # 다른 맥의 일정 사본과 시킬 일은 새 맥의 것이 아니다
        db.q("""insert into devices (user_id, device_id, key_hash, name, app_version, capabilities, paused, created_at, last_seen_at)
                values (:u,:d,:k,:n,:v,cast(:c as jsonb),:p,:now,:now)""",
             u=db.uid(), d=device_id, k=_hash(key), n=name[:80], v=app_version[:40], c=caps, p=bool(paused), now=now)
        _calendar_changed()
    return {"ok": True, "poll_seconds": POLL_SEC, "idle_poll_seconds": IDLE_POLL_SEC,
            "calendar_window": {"past_days": CALENDAR_PAST_DAYS, "future_days": CALENDAR_FUTURE_DAYS}}


def _calendar_changed() -> None:
    """어느 캘린더를 쓰는지나 그 안의 일정이 달라졌다. 첫 화면 담당이 다시 고르도록 표시만 해 둔다(tools._calendar_changed 와 같다. 못 해도 하던 일은 간다)."""
    try:
        from . import starter

        starter.mark()
    except Exception:  # noqa: BLE001
        pass


def authenticate(device_id: str | None, key: str | None) -> dict:
    """기기 주소에 온 요청이 이 계정에 등록된 맥의 것인지 본다."""
    row = current()
    if not row:      # 연결이 지워졌다(오래 오지 않았거나 계정을 비웠다). 맥 앱은 다시 등록하면 된다
        raise Denied(409, "unregistered")
    if row["device_id"] != (device_id or ""):
        raise Denied(409, "replaced")
    if not hmac.compare_digest(row["key_hash"], _hash(key or "")):
        raise Denied(403, "bad key")
    return row


def disconnect(dev: dict) -> None:
    forget()
    _calendar_changed()


# ---------------------------------------------------------------- 시킬 일

def take(dev: dict) -> list[dict]:
    """맥 앱이 시킬 일을 가져간다. 물어 온 때를 적어 둔다(켜져 있다는 신호)."""
    now = db.now()
    db.q("update devices set last_seen_at=:now where user_id=:u", now=now, u=db.uid())
    db.q("delete from device_requests where user_id=:u and created_at < :old", u=db.uid(), old=now - timedelta(hours=1))
    rows = db.q("""update device_requests set status='taken' where user_id=:u and device_id=:d and status='pending' and expires_at > :now
                   returning id, op, args, created_at, expires_at""", u=db.uid(), d=dev["device_id"], now=now)
    return [{"id": r["id"], "op": r["op"], "args": r["args"], "created_at": r["created_at"].isoformat(), "expires_at": r["expires_at"].isoformat()}
            for r in sorted(rows, key=lambda r: r["id"])]


def finish(dev: dict, request_id: int, ok: bool, result: Any = None, error: Any = None) -> bool:
    """맥 앱이 결과를 돌려준다. 이 맥이 받은 일이고 아직 살아 있을 때만 받는다."""
    err = error if isinstance(error, dict) else {}
    rows = db.q("""update device_requests set status=:s, result=cast(:r as jsonb), error=cast(:e as jsonb), done_at=:now
                   where id=:i and user_id=:u and device_id=:d and status in ('pending','taken') and expires_at > :now returning id""",
                s="done" if ok else "failed", r=db.jsonb(result if isinstance(result, dict) else {}),
                e=db.jsonb({"code": str(err.get("code") or "failed")[:40], "message": str(err.get("message") or "")[:500]}),
                now=db.now(), i=int(request_id), u=db.uid(), d=dev["device_id"])
    return bool(rows)


def pending(dev: dict, request_id: int, op: str) -> dict | None:
    """이 맥이 받은, 아직 살아 있는 그 일."""
    return db.one("""select id, op, args from device_requests where id=:i and user_id=:u and device_id=:d and op=:op
                     and status in ('pending','taken') and expires_at > :now""",
                  i=int(request_id), u=db.uid(), d=dev["device_id"], op=op, now=db.now())


def wait_sec(op: str) -> float:
    return SLOW_OPS.get(op, WAIT_SEC)


def ask(op: str, args: dict | None = None, timeout: float | None = None) -> dict:
    """맥에게 일을 시키고 결과를 기다린다. 시키지 못하면 Unavailable, 맥이 못 했다고 하면 Failed."""
    what = OPS[op]
    timeout = wait_sec(op) if timeout is None else timeout
    if db.in_transaction():      # 여기서 적는 시킬 일이 트랜잭션이 끝날 때까지 맥에게 보이지 않는다. 기다려도 답이 올 수 없다
        raise Unavailable("timeout")
    dev = current()
    if dev is None:
        raise Unavailable("unregistered")
    if dev["paused"]:
        raise Unavailable("paused")
    if not online(dev):
        raise Unavailable("offline")
    if not can(dev, what):
        raise Unavailable("off", what)
    now = db.now()
    ttl = max(REQUEST_TTL_SEC, timeout + 5)
    rid = db.one("""insert into device_requests (user_id, device_id, op, args, created_at, expires_at)
                    values (:u,:d,:op,cast(:a as jsonb),:now,:exp) returning id""",
                 u=db.uid(), d=dev["device_id"], op=op, a=db.jsonb(args or {}), now=now, exp=now + timedelta(seconds=ttl))["id"]
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        row = db.one("select status, result, error from device_requests where id=:i", i=rid)
        if row is None:      # 기다리는 동안 연결이 끊겼다
            raise Unavailable("unregistered")
        if row["status"] == "done":
            return row["result"] or {}
        if row["status"] == "failed":
            err = row["error"] or {}
            raise Failed(str(err.get("code") or "failed"), str(err.get("message") or ""))
        time.sleep(0.2)
    db.q("update device_requests set status='failed', error=cast(:e as jsonb), done_at=:now where id=:i and status in ('pending','taken')",
         e=db.jsonb({"code": "timeout", "message": ""}), now=db.now(), i=rid)
    raise Unavailable("timeout")


# ---------------------------------------------------------------- 비서와 선생님께 전할 말

WHAT_KO = {"files": "파일", "notes": "메모", "calendar": "캘린더"}


def explain(e: Exception, what: str) -> tuple[str, str]:
    """맥에게 시키지 못했거나 맥이 못 한 까닭을 (모델에게 줄 안내, 화면의 한 줄)로. what 은 files · notes · calendar."""
    ko = WHAT_KO[what]
    never = f" 맥의 {ko}을(를) 본 것처럼, 한 것처럼 말하지 않는다."
    if isinstance(e, Unavailable):
        if e.code == "offline":
            return (f"선생님의 맥에서 뚝딱 조교 앱이 꺼져 있거나 맥이 잠들어 있어 지금은 맥의 {ko}에 닿지 못한다. 맥에서 뚝딱 조교를 켜 달라고 말한다." + never,
                    "맥 앱이 꺼져 있어요")
        if e.code == "paused":
            return (f"선생님이 맥 앱을 '잠시 멈춤'으로 해 두었다. 맥 앱의 메뉴 막대에서 멈춤을 풀어 달라고 말한다." + never, "맥 앱이 잠시 멈춰 있어요")
        if e.code == "off":
            how = "맥 앱의 설정에서 폴더를 더해" if what == "files" else f"맥 앱의 설정에서 {ko}를 켜"
            return (f"선생님이 맥 앱에서 {ko} 쓰기를 허락하지 않았다. 쓰려면 {how} 달라고 말한다." + never, f"맥 앱에서 {ko}를 켜지 않았어요")
        if e.code == "timeout":
            return (f"맥에 시켰지만 시간 안에 답이 오지 않았다. 맥이 잠들었거나 인터넷이 끊겼을 수 있다. 맥을 확인해 달라고 말하고, 같은 일을 바로 되풀이하지 않는다." + never,
                    "맥에서 답이 오지 않았어요")
        return ("이 계정에는 연결된 맥이 없다. 맥에서 뚝딱 조교 앱을 켜고 로그인하면 연결된다고 말한다." + never, "연결된 맥이 없어요")
    if isinstance(e, Failed):
        told = {
            "not_allowed": (f"선생님이 허락한 범위 밖이다(허락한 폴더 밖의 파일, 숨긴 파일, 꺼 둔 기능). 허락한 폴더 안의 것만 쓸 수 있다고 말한다.", "허락한 범위 밖이에요"),
            "not_found": (f"맥에서 그것을 찾지 못했다. 이름이나 번호가 맞는지 다시 찾아본다.", "맥에서 찾지 못했어요"),
            "too_big": ("파일이 너무 크다(12MB 까지 읽을 수 있다). 필요한 쪽만 나눈 파일을 부탁한다.", "파일이 너무 커요"),
            "permission": (f"macOS 가 뚝딱 조교 앱에 {ko} 접근을 허락하지 않았다. 맥 앱의 설정 창에서 권한을 확인해 달라고 말한다.", f"맥에서 {ko} 권한이 없어요"),
            "locked": ("잠긴 메모라 읽을 수 없다. 메모 앱에서 잠금을 풀어야 한다고 말한다.", "잠긴 메모예요"),
            "unsupported": ("맥 앱이 이 일을 할 줄 모른다(앱이 오래됐을 수 있다). 맥 앱을 새로 받아 달라고 말한다.", "맥 앱이 이 일을 못 해요"),
        }.get(e.code)
        if told:
            return told[0] + never, told[1]
        if e.code == "rejected" and e.message:      # 서버가 받지 못하는 종류의 파일. 까닭과 대신 보낼 것이 message 에 있다
            return f"맥에서 파일을 가져왔지만 읽을 수 없는 종류다. 선생님께 이 말을 그대로 전한다: {e.message}", e.message
        return (f"맥에서 하지 못했다({e.message or e.code})." + never, "맥에서 하지 못했어요")
    raise e


# ---------------------------------------------------------------- 캘린더 사본

def _dt(value: Any) -> datetime:
    dt = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    return dt if dt.tzinfo else dt.replace(tzinfo=db.KST)


def _event_values(ev: dict) -> dict:
    start, end = _dt(ev["start"]), _dt(ev["end"])
    return {"eid": str(ev["eid"])[:400], "occ": _dt(ev.get("occurrence") or ev["start"]), "s": str(ev.get("summary") or "")[:300], "st": start, "en": max(end, start),
            "ad": ev.get("all_day") is True, "l": (str(ev["location"])[:300] if ev.get("location") else None), "cal": str(ev.get("calendar") or "")[:120],
            "ed": ev.get("editable") is not False, "fo": ev.get("from_others") is True,
            "at": db.jsonb([str(a)[:120] for a in (ev.get("attendees") or [])][:50])}


def upsert_event(ev: dict, *, by_agent: bool = False, row_id: int | None = None) -> dict:
    """맥이 알려 준 일정 하나를 사본에 적는다. row_id 를 주면 그 줄을 고쳐 쓴다(일정을 옮겨 맥의 번호나 회차가 달라져도 서버의 번호가 그대로다)."""
    v = _event_values(ev)
    if row_id is not None:
        db.q("delete from device_calendar_events where user_id=:u and eid=:eid and occurrence=:occ and id<>:i", u=db.uid(), eid=v["eid"], occ=v["occ"], i=row_id)
        row = db.one("""update device_calendar_events set eid=:eid, occurrence=:occ, summary=:s, start_at=:st, end_at=:en, all_day=:ad, location=:l, calendar=:cal,
                        editable=:ed, from_others=:fo, attendees=cast(:at as jsonb) where id=:i and user_id=:u returning *""", i=row_id, u=db.uid(), **v)
        if row:
            return row
    return db.one("""insert into device_calendar_events (user_id, eid, occurrence, summary, start_at, end_at, all_day, location, calendar, editable, from_others, attendees, created_by_agent)
                     values (:u,:eid,:occ,:s,:st,:en,:ad,:l,:cal,:ed,:fo,cast(:at as jsonb),:by)
                     on conflict (user_id, eid, occurrence) do update set summary=excluded.summary, start_at=excluded.start_at, end_at=excluded.end_at,
                       all_day=excluded.all_day, location=excluded.location, calendar=excluded.calendar, editable=excluded.editable,
                       from_others=excluded.from_others, attendees=excluded.attendees,
                       created_by_agent=device_calendar_events.created_by_agent or excluded.created_by_agent
                     returning *""", u=db.uid(), by=by_agent, **v)


def _replace_range(start: datetime, end: datetime, events: list[dict]) -> int:
    """그 기간에 걸친 사본을 맥이 알려 준 일정으로 바꾼다: 온 것은 적고, 오지 않은 것은 지운다. 이미 있는 일정은 줄 번호를 지킨다.
    한 번뿐인 일정을 맥에서 옮기면 회차(원래 시작 시각)가 달라져 새 일정처럼 온다. 같은 번호의 사라진 줄이 하나뿐이면 그 줄을 옮긴 것으로 본다."""
    old = db.q("select id, eid, occurrence from device_calendar_events where user_id=:u and start_at < :e and end_at > :s", u=db.uid(), s=start, e=end)
    incoming = [(e, _event_values(e)) for e in events if e.get("eid") and e.get("start") and e.get("end")]
    had: dict[str, int] = {}      # 맥의 번호(eid)마다 사본에 있던 줄 수. 되풀이 일정은 회차마다 줄이 있어 둘 이상이다
    for r in old:
        had[r["eid"]] = had.get(r["eid"], 0) + 1
    keys = {(v["eid"], v["occ"]) for _, v in incoming}
    gone: dict[str, list[dict]] = {}
    for r in old:
        if (r["eid"], r["occurrence"]) not in keys:
            gone.setdefault(r["eid"], []).append(r)
    known = {(r["eid"], r["occurrence"]) for r in old}
    new_by_eid: dict[str, int] = {}
    for _, v in incoming:
        if (v["eid"], v["occ"]) not in known:
            new_by_eid[v["eid"]] = new_by_eid.get(v["eid"], 0) + 1
    kept: set[int] = set()
    for ev, v in incoming:
        # 한 줄뿐이던 일정이 사라지고 같은 번호로 하나가 새로 왔을 때만 옮긴 것으로 본다. 되풀이 일정의 한 회차가 지워지고 먼 회차가 새로 온 것은 옮긴 것이 아니다
        moved = gone.get(v["eid"]) if (v["eid"], v["occ"]) not in known and new_by_eid.get(v["eid"]) == 1 and had.get(v["eid"]) == 1 else None
        row = upsert_event(ev, row_id=moved[0]["id"] if moved and len(moved) == 1 else None)
        kept.add(row["id"])
    drop = [r["id"] for r in old if r["id"] not in kept]
    if drop:
        db.q("delete from device_calendar_events where user_id=:u and id = any(:ids)", u=db.uid(), ids=drop)
    return len(incoming)


_COPY_SHAPE = "select eid, occurrence, summary, start_at, end_at, location from device_calendar_events where user_id=:u order by eid, occurrence"


def replace_calendar(dev: dict, window: dict, events: list[dict]) -> int:
    """맥이 보낸 그 기간의 일정으로 사본을 바꾸고, 받아 둔 기간을 그 기간으로 적는다."""
    start, end = _dt(window["start"]), _dt(window["end"])
    with db.transaction():
        before = db.q(_COPY_SHAPE, u=db.uid())
        count = _replace_range(start, end, events)
        # 받아 둔 기간보다 앞선 일정은 다시 맞춰 볼 길이 없다. 남겨 두면 맥에서 지운 옛 일정이 계속 읽힌다
        db.q("delete from device_calendar_events where user_id=:u and end_at <= :s", u=db.uid(), s=start)
        db.q("update devices set calendar_from=:s, calendar_to=:e, calendar_synced_at=:now where user_id=:u", s=start, e=end, now=db.now(), u=db.uid())
        changed = db.q(_COPY_SHAPE, u=db.uid()) != before
    if changed:
        _calendar_changed()
    return count


def refresh_calendar_range(start: datetime, end: datetime, events: list[dict]) -> int:
    """받아 둔 기간 밖을 맥에 직접 물어 받은 답으로 그 기간의 사본을 맞춘다. 맥에서 지운 일정이 사본에 남지 않게 한다. 받아 둔 기간은 바꾸지 않는다."""
    with db.transaction():
        return _replace_range(start, end, events)
