"""턴마다 한 줄의 기록과, 그 기록에서 뽑는 신호.

왜 있는가
- 비서가 틀렸을 때 우리가 먼저 알 길이 없었다. 사고를 선생님이 먼저 겪고, 누군가 대화를 읽어야 알았다(docs/harness-review.md 의 P7).
  모델을 몇 번 불렀는지, 토큰을 얼마나 썼는지, 첫 글자까지 몇 초였는지도 남지 않아서 느려진 까닭을 가릴 수 없었다.
- 그래서 비서가 답 하나를 남길 때마다 turn_log 에 한 줄을 적는다(app/agent.py 의 _respond). 같은 줄을 서버 로그에도 "turn_log {…}" 로 남긴다.

무엇을 적지 않는가
- 대화의 글은 적지 않는다. 선생님의 말도, 비서의 답도, 도구의 인자와 결과도 없다. 숫자와 도구 이름, 그리고 글과 도구 결과에서 미리 뽑아 둔 표시
  다섯 개만 있다: hands_back, user_corrects, long_english(답에 긴 영어 글이 들었다), asks_keep(선생님이 넣어 달라고 했다),
  도구 줄의 miss(말한 교재가 뚝딱에 없었다). 걸린 대화를 읽으려면 message_id 로 messages 를 따로 찾아야 하고, 누가 읽어도 되는지는 따로 정한다.
- error 에도 원문은 적지 않는다. 정해 둔 오류 분류와 임의 진단 번호만 남긴다. 예외의 글에는 도구 인자나 SQL 파라미터가 들어 있을 수 있다.

신호(signals)는 사람이 읽어 볼 대화를 고르는 어림이다. 틀렸다는 판정이 아니다.
- stalled: 답이 선생님께 넘기는 말로 끝났고(확인 카드는 없었다) 그 뒤 QUIET_MIN 분 동안 선생님의 말이 없었다.
- after_tool_error: 도구가 못 했다고 한 뒤에 나온 답.
- corrected: 바로 다음 말이 바로잡는 말이었다("아니", "그게 아니라").
- off_range_card: 말한 교재나 시험이 뚝딱에 없다고 나왔는데, 같은 답에서 다른 범위로 만들기 확인 카드를 띄웠다.
- wrote_not_kept: 넣어 달라는 말에 긴 영어 글을 답에 쓰기만 하고 자료로 만들지 않았다.
  이 둘은 답이 멀쩡하게 끝나서 위의 신호로는 걸리지 않던 사고다(2026-12-05 밤의 두 유형. evals/runs/turnlog-signals/summary.md).
- slow: 한 턴이 SLOW_MS 를 넘겼다.
- failed: 답을 만들다 오류가 났다. round_cap: 도구 차례 상한에 닿았다.

하루치를 보려면:  python -m app.turnlog --hours 24
배포 서버의 로그로 보려면:  gcloud logging read … | python -m app.turnlog --stdin
"""

from __future__ import annotations

import argparse
import json
import logging
import re
import sys
import time
import uuid
from bisect import bisect_left, bisect_right
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Any, Iterable

from sqlalchemy.exc import SQLAlchemyError

from . import db
from .llm import Meter

log = logging.getLogger("uvicorn.error")

SLOW_MS = 60_000      # 이보다 오래 걸린 턴
QUIET_MIN = 30        # 넘기는 말 뒤에 이만큼 말이 없으면 멈춘 것으로 본다
LOG_MARK = "turn_log "
TAIL = 240            # 답의 끝부분 몇 글자에서 넘기는 말을 찾는가

# 선생님 화면에 보이는 말. 오류 원문은 화면·턴 기록·일반 서버 로그 어디에도 싣지 않는다.
BUSY_TEXT = "(지금 답이 늦어지고 있어요. 잠시 뒤에 같은 말을 한 번 더 보내 주세요.)"
FAILED_TEXT = "(답을 만들다가 문제가 생겼어요. 같은 말을 한 번 더 보내 주세요.)"
TRANSIENT = ("overloaded", "rate limit", "timeout", "timed out", "429", "502", "503", "529")


def is_transient(e: BaseException) -> bool:
    """모델 쪽의 일시적인 과부하나 시간 초과인가."""
    return any(w in str(e).lower() for w in TRANSIENT)


def shown_error(e: BaseException) -> str:
    return BUSY_TEXT if is_transient(e) else FAILED_TEXT


def error_code(e: BaseException) -> str:
    """예외 내용·SQL 파라미터·임의 클래스 이름 없이 로그를 연결할 진단 코드만 만든다."""
    status = getattr(e, "status_code", None)
    if isinstance(e, SQLAlchemyError):
        category = "database_error"
    elif isinstance(e, TimeoutError):
        category = "timeout"
    elif type(status) is int and 400 <= status <= 599:
        category = "rate_limited" if status == 429 else "provider_error"
    elif isinstance(e, ConnectionError):
        category = "connection_error"
    else:
        category = "internal_error"
    return f"{category} ref={uuid.uuid4().hex}"


_ERROR_CODE = re.compile(r"(?:database_error|timeout|rate_limited|provider_error|connection_error|internal_error) ref=[0-9a-f]{32}")


def safe_error(value: str | None) -> str | None:
    """옛 원문 오류나 잘못 들어온 값도 새 기록·요약으로 다시 내보내지 않는다."""
    if not value:
        return None
    return value if _ERROR_CODE.fullmatch(value) else "redacted_error"


# ---------------------------------------------------------------- 글에서 뽑는 표시 두 개

# 선생님이 무언가를 해 주어야 다음으로 갈 수 있다는 말. 2026-12-04~05 의 사고에서 비서가 실제로 한 말에서 골랐다
# ("지문을 사진이나 파일로 보내 주시면", "다시 붙여 넣어 주시면", "범위를 알려 주세요").
# 카드의 버튼을 눌러 달라는 말(눌러 주세요, 확인해 주시면)은 넣지 않았다. 그때는 확인 카드가 일을 이어 간다.
_ASKS = re.compile(
    r"(?:보내|올려|붙여\s?넣어|알려|말씀해|골라|정해|적어|입력해|부탁해)\s?(?:주세요|주시면|주시겠어요|주실래요|주셔도|주시거나|주셔야)"
    r"|붙여\s?넣거나|다시 (?:말씀|부탁|요청|시도)해\s?주")
_OFFER = re.compile(r"드릴까요\?$")      # 일을 마친 뒤에 더 해 드릴지 묻는 말은 넘기는 말로 치지 않는다
_CORRECTS = re.compile(
    r"^\s*(?:아니[,.!\s]|아니야|아니요|아뇨|그게 아니|그거 아니|그건 아니|그 말이 아니)"
    r"|그게 아니라|아니라고|말고[ ,.]|잘못 (?:알|이해|만들|했|됐|들)|틀렸|다시 (?:해|만들어|찾아)\s?(?:줘|주세요|봐)")
_DECLINES = re.compile(r"^\s*(?:아니요?|아뇨)[,.!\s]*(?:괜찮|됐|필요\s?없|안\s?해도|그만)")      # "아니요, 괜찮아요"는 사양이지 바로잡는 말이 아니다


# 답에 든 긴 영어 글: 영어 낱말이 이만큼 이어지면 지문 하나로 본다(문장 부호와 줄바꿈은 사이에 있어도 된다. 한글이나 숫자가 끼면 끊긴다)
ENGLISH_WORDS = 40
_NOT_ENGLISH = re.compile(r"[^A-Za-z'’\s,.;:!?\"“”‘()\[\]*_—–-]+")      # 영어 글에 나오지 않는 글자의 덩어리. 여기서 글을 끊는다
_ENGLISH_WORD = re.compile(r"[A-Za-z]{2,}")
# 선생님이 넣어 달라고 한 말("자료함에 넣어 줘", "등록해 줘", "저장해 줘"). 일정이나 메모에 넣어 달라는 말도 걸리지만, 긴 영어 글이 함께 있어야 신호가 된다
_KEEP = re.compile(r"자료함|넣어\s?(?:줘|주세요|줄래|주실|둬|두세요|놔)|등록해|저장해|올려\s?(?:줘|주세요)")
# 글을 자료로 남기는 도구. 이 가운데 하나가 됐거나 확인 카드를 띄웠으면 써 주기만 한 것이 아니다
KEEPERS = ("material_from_text", "tukddak_register_passage", "note_save")


def long_english(answer: str) -> bool:
    """답에 지문만 한 영어 글이 들어 있는가."""
    return any(len(_ENGLISH_WORD.findall(run)) >= ENGLISH_WORDS for run in _NOT_ENGLISH.split(answer or ""))


def asks_keep(user_text: str) -> bool:
    """선생님의 말이 무언가를 넣어 달라(등록, 저장)는 말인가."""
    return bool(_KEEP.search((user_text or "")[:600]))


def off_range(tools: list[dict]) -> bool:
    """말한 교재가 뚝딱에 없다고 나온 뒤(miss), 그 답에서 다른 범위로 만들기 확인 카드를 띄웠는가.
    그 사이에 다시 찾아서 맞는 것이 나왔으면(miss 가 아닌 찾기) 아니다. 웹에서 찾아 넣는 길(tukddak_register_passage)은 만들기 카드를 띄우지 않는다."""
    missed = False
    for t in tools or []:
        if t.get("name") == "tukddak_find_material" and t.get("status") == "ok":
            missed = bool(t.get("miss"))
        elif t.get("name") == "tukddak_generate" and t.get("status") == "approval" and missed:
            return True
    return False


def not_kept(row: dict) -> bool:
    """넣어 달라는 말에 긴 영어 글을 답에 쓰기만 했는가: 글을 자료로 남기는 도구가 되지도, 확인 카드를 띄우지도 않았다."""
    if not (row.get("long_english") and row.get("asks_keep")):
        return False
    return not any(t.get("name") in KEEPERS and t.get("status") in ("ok", "approval") for t in row.get("tools") or [])


def hands_back(answer: str) -> bool:
    """답이 선생님께 넘기는 말로 끝났는가: 끝부분에 무언가를 해 달라는 말이 있거나, 되묻는 말로 끝났다."""
    tail = re.sub(r"\s+", " ", answer or "").strip()[-TAIL:]
    if not tail:
        return False
    if _ASKS.search(tail):
        return True
    return tail.endswith("?") and not _OFFER.search(tail)


def corrects(user_text: str) -> bool:
    """선생님의 말이 바로 앞의 답을 바로잡는 말인가."""
    text = (user_text or "")[:200]
    return bool(_CORRECTS.search(text)) and not _DECLINES.search(text)


# ---------------------------------------------------------------- 한 턴 동안 모으는 것

@dataclass
class Turn:
    """비서의 답 하나가 만들어지는 동안 모으는 숫자. agent._respond 가 채우고 write 가 적는다."""
    thread_id: int
    kind: str = "turn"            # turn: 선생님의 말에 답했다. followup: 승인받은 읽기의 결과로 이어서 답했다
    user_text: str = ""
    t0: float = field(default_factory=time.monotonic)      # 서버가 말을 받은 때(단조 시계)
    model: str = ""
    prep_ms: int | None = None          # 받은 때부터 모델을 처음 부르기까지(구간 가리기, 기억 정리 기다리기, 자료 읽기)
    first_text_ms: int | None = None    # 받은 때부터 첫 글자가 나가기까지
    model_calls: int = 0                # 대화 모델을 부른 횟수(다시 시도한 것도 센다)
    retries: int = 0
    usage: dict[str, int] | None = None     # 대화 모델의 토큰. 모델이 알려 주지 않으면 None
    tools: list[dict[str, Any]] = field(default_factory=list)
    side: Meter = field(default_factory=Meter)      # 도구 안에서 부른 모델(조회 담당, 자료 담당, 웹 요약)
    hit_round_cap: bool = False
    error: str | None = None

    def ms(self) -> int:
        return int((time.monotonic() - self.t0) * 1000)

    def calling_model(self) -> None:
        self.model_calls += 1
        if self.prep_ms is None:
            self.prep_ms = self.ms()

    def text_out(self) -> None:
        if self.first_text_ms is None:
            self.first_text_ms = self.ms()

    def model_done(self, usage: dict[str, int] | None) -> None:
        if usage:
            self.usage = {k: (self.usage or {}).get(k, 0) + int(usage.get(k) or 0) for k in ("input", "cached", "output")}

    def tool_done(self, ui: dict, ms: int | None, out: Any = None) -> None:
        """화면 이벤트 하나를 도구 한 번의 결과로 적는다: ok, error, asked(선생님께 여쭤볼 것이 남았다), approval(확인 카드).
        out 은 모델에게 준 도구 결과다. 글은 적지 않고 표시 하나만 뽑는다: 말한 교재나 시험이 뚝딱에 없었다(miss)."""
        approval = ui.get("type") == "approval" or (ui.get("card") or {}).get("kind") == "approval"
        status = "approval" if approval else str(ui.get("status") or "ok")
        miss = ui.get("name") == "tukddak_find_material" and isinstance(out, dict) and out.get("in_tukddak") is False
        self.tools.append({"name": ui.get("name") or "", "status": status, "ms": ms, **({"miss": True} if miss else {})})


def write(turn: Turn, message_id: int | None, answer: str) -> None:
    """한 턴의 기록을 적는다. 적지 못해도 대화는 그대로 간다."""
    try:
        row = {
            "user_id": db.uid(), "thread_id": turn.thread_id, "message_id": message_id, "kind": turn.kind, "model": turn.model,
            "total_ms": turn.ms(), "first_text_ms": turn.first_text_ms, "prep_ms": turn.prep_ms,
            "model_calls": turn.model_calls, "retries": turn.retries,
            "input_tokens": (turn.usage or {}).get("input"), "cached_tokens": (turn.usage or {}).get("cached"),
            "output_tokens": (turn.usage or {}).get("output"),
            "side": turn.side.snapshot(), "tools": turn.tools,
            "tool_errors": sum(t["status"] == "error" for t in turn.tools),
            "approvals": sum(t["status"] == "approval" for t in turn.tools),
            "hit_round_cap": turn.hit_round_cap, "error": safe_error(turn.error),
            "hands_back": hands_back(answer), "user_corrects": turn.kind == "turn" and corrects(turn.user_text),
            "long_english": long_english(answer), "asks_keep": turn.kind == "turn" and asks_keep(turn.user_text),
        }
        saved = db.one(
            """insert into turn_log (user_id, thread_id, message_id, kind, model, total_ms, first_text_ms, prep_ms, model_calls, retries,
                                     input_tokens, cached_tokens, output_tokens, side, tools, tool_errors, approvals, hit_round_cap, error,
                                     hands_back, user_corrects, long_english, asks_keep)
               values (:user_id, :thread_id, :message_id, :kind, :model, :total_ms, :first_text_ms, :prep_ms, :model_calls, :retries,
                       :input_tokens, :cached_tokens, :output_tokens, cast(:side as jsonb), cast(:tools as jsonb), :tool_errors, :approvals,
                       :hit_round_cap, :error, :hands_back, :user_corrects, :long_english, :asks_keep)
               returning id, created_at""",
            **{**row, "side": db.jsonb(row["side"]), "tools": db.jsonb(row["tools"])})
        log.info(LOG_MARK + json.dumps({**row, **saved}, ensure_ascii=False, default=str))
    except Exception as e:  # noqa: BLE001
        log.error("turn_log not written: %s", error_code(e))


# ---------------------------------------------------------------- 모아 보기

def rows(since: datetime, until: datetime | None = None) -> list[dict]:
    """그 사이의 기록. 넘기는 말 뒤에 말이 없었는지는 그 뒤의 기록까지 봐야 알 수 있어서, until 뒤의 것도 QUIET_MIN 분만큼 더 읽는다."""
    return db.q("select * from turn_log where created_at >= :a and (cast(:b as timestamptz) is null or created_at < :b) order by id",
                a=since, b=until + timedelta(minutes=QUIET_MIN) if until else None)


def from_log_lines(lines: Iterable[str]) -> list[dict]:
    """서버 로그에서 "turn_log {…}" 줄만 골라 기록으로 되돌린다(배포 서버의 DB 에 닿지 못할 때)."""
    out = []
    for line in lines:
        at = line.find(LOG_MARK + "{")
        if at < 0:
            continue
        try:
            r = json.loads(line[at + len(LOG_MARK):])
            r["created_at"] = datetime.fromisoformat(str(r["created_at"]))
        except (ValueError, KeyError):
            continue
        out.append(r)
    return sorted(out, key=lambda r: r["id"])


def _kst(at: datetime) -> str:
    return at.astimezone(db.KST).isoformat(timespec="seconds")


def _started(r: dict) -> datetime:
    return r["created_at"] - timedelta(milliseconds=r.get("total_ms") or 0)


def _point(r: dict) -> dict:
    """신호에 걸린 턴 하나를 가리키는 값. 대화의 글은 없다."""
    return {"id": r["id"], "user_id": r["user_id"], "thread_id": r["thread_id"], "message_id": r["message_id"],
            "at": _kst(r["created_at"]), "total_ms": r.get("total_ms"),
            "tools": [f"{t['name']}:{t['status']}" + ("(없음)" if t.get("miss") else "") for t in r.get("tools") or []]}


def signals(log_rows: list[dict], now: datetime, since: datetime | None = None, until: datetime | None = None,
            quiet_min: int = QUIET_MIN) -> dict[str, list[dict]]:
    """기록에서 읽어 볼 턴을 고른다. since~until 안의 턴만 고르지만, 그 뒤에 말이 있었는지는 받은 기록 전체로 본다."""
    quiet = timedelta(minutes=quiet_min)
    out: dict[str, list[dict]] = {k: [] for k in ("stalled", "after_tool_error", "corrected", "off_range_card", "wrote_not_kept", "slow", "failed", "round_cap")}
    by_user: dict[str, list[dict]] = {}
    for r in sorted(log_rows, key=lambda r: (r["created_at"], r["id"])):
        by_user.setdefault(r["user_id"], []).append(r)
    for mine in by_user.values():
        # 답의 완료 순서와 선생님의 발화 순서는 다르다. followup 은 발화가 아니고,
        # 오래 걸린 턴의 입력은 나중에 끝난 다른 답보다 먼저 도착했을 수 있다.
        answers = [(r["created_at"], r["id"]) for r in mine]
        utterances = sorted((_started(r), r["id"]) for r in mine if r["kind"] == "turn")
        corrected = set()
        for said in mine:
            if said["kind"] == "turn" and said.get("user_corrects"):
                previous = bisect_left(answers, (_started(said), said["id"])) - 1
                if previous >= 0:
                    next_speech = bisect_right(utterances, answers[previous])
                    if next_speech < len(utterances) and utterances[next_speech] == (_started(said), said["id"]):
                        corrected.add(mine[previous]["id"])
        for r in mine:
            if (since and r["created_at"] < since) or (until and r["created_at"] >= until):
                continue
            if r.get("hands_back") and not r.get("approvals") and not r.get("error"):
                next_speech = bisect_right(utterances, (r["created_at"], r["id"]))
                at = utterances[next_speech][0] if next_speech < len(utterances) else now
                gap = at - r["created_at"]
                if gap >= quiet:
                    out["stalled"].append(_point(r))
            if r.get("tool_errors"):
                out["after_tool_error"].append(_point(r))
            if r["id"] in corrected:
                out["corrected"].append(_point(r))
            if off_range(r.get("tools") or []):
                out["off_range_card"].append(_point(r))
            if not r.get("error") and not_kept(r):
                out["wrote_not_kept"].append(_point(r))
            if (r.get("total_ms") or 0) >= SLOW_MS:
                out["slow"].append(_point(r))
            if r.get("error"):
                out["failed"].append({**_point(r), "error": safe_error(r["error"])})
            if r.get("hit_round_cap"):
                out["round_cap"].append(_point(r))
    return out


def _pct(values: list[int], p: float) -> int | None:
    if not values:
        return None
    values = sorted(values)
    return values[min(len(values) - 1, int(round(p * (len(values) - 1))))]


def _avg(values: list[int]) -> int | None:
    return round(sum(values) / len(values)) if values else None


def summary(log_rows: list[dict], now: datetime, since: datetime | None = None, until: datetime | None = None) -> dict:
    """그 사이의 턴 수, 토큰과 시간, 가장 느린 턴 열 개, 도구별 실패, 신호."""
    inside = [r for r in log_rows if not (since and r["created_at"] < since) and not (until and r["created_at"] >= until)]
    told = [r for r in inside if r.get("input_tokens") is not None]
    tools: dict[str, dict] = {}
    side: dict[str, dict] = {}
    for r in inside:
        for t in r.get("tools") or []:
            s = tools.setdefault(t["name"], {"calls": 0, "error": 0, "asked": 0, "approval": 0, "ms": []})
            s["calls"] += 1
            if t["status"] in s:
                s[t["status"]] += 1
            if t.get("ms") is not None:
                s["ms"].append(t["ms"])
        for name, u in (r.get("side") or {}).items():
            s = side.setdefault(name, {"calls": 0, "input": 0, "cached": 0, "output": 0,
                                       "usage_known": 0, "usage_unknown": 0, "pending_calls": 0, "pending_jobs": 0,
                                       "legacy_calls": 0})
            for k in s:
                s[k] += int(u.get(k) or 0)
            if "usage_known" not in u:      # 예전 기록에는 토큰 미상과 실제 0을 가를 정보가 없다
                s["legacy_calls"] += int(u.get("calls") or 0)
    total_in, total_cached = sum(r["input_tokens"] for r in told), sum(r["cached_tokens"] or 0 for r in told)
    return {
        "since": _kst(since) if since else None, "until": _kst(until or now),
        "turns": len(inside), "users": len({r["user_id"] for r in inside}),
        "followups": sum(r["kind"] == "followup" for r in inside),
        "model_calls": sum(r.get("model_calls") or 0 for r in inside), "retries": sum(r.get("retries") or 0 for r in inside),
        "tokens": {"turns_with_usage": len(told), "input_avg": _avg([r["input_tokens"] for r in told]),
                   "cached_avg": _avg([r["cached_tokens"] or 0 for r in told]), "output_avg": _avg([r["output_tokens"] or 0 for r in told]),
                   "cached_share": round(total_cached / total_in, 3) if total_in else None},
        "ms": {"total_p50": _pct([r["total_ms"] for r in inside if r.get("total_ms") is not None], 0.5),
               "total_p95": _pct([r["total_ms"] for r in inside if r.get("total_ms") is not None], 0.95),
               "first_text_p50": _pct([r["first_text_ms"] for r in inside if r.get("first_text_ms") is not None], 0.5),
               "first_text_p95": _pct([r["first_text_ms"] for r in inside if r.get("first_text_ms") is not None], 0.95)},
        "slowest": [{**_point(r), "first_text_ms": r.get("first_text_ms"), "model_calls": r.get("model_calls"),
                     "input_tokens": r.get("input_tokens"), "cached_tokens": r.get("cached_tokens")}
                    for r in sorted(inside, key=lambda r: -(r.get("total_ms") or 0))[:10]],
        "tools": {n: {"calls": s["calls"], "error": s["error"], "asked": s["asked"], "approval": s["approval"], "ms_avg": _avg(s["ms"])}
                  for n, s in sorted(tools.items(), key=lambda kv: -kv[1]["calls"])},
        "side_models": side,
        "signals": signals(log_rows, now, since, until),
    }


SIGNAL_NAMES = {"stalled": "넘기는 말로 끝난 뒤 말이 없었다", "after_tool_error": "도구가 못 한 뒤에 나온 답", "corrected": "바로 다음 말이 바로잡는 말이었다",
                "off_range_card": "말한 교재가 뚝딱에 없는데 다른 범위로 확인 카드를 띄웠다", "wrote_not_kept": "넣어 달라는 영어 글을 답에 쓰기만 했다",
                "slow": f"{SLOW_MS // 1000}초를 넘겼다", "failed": "답을 만들다 오류가 났다", "round_cap": "도구 차례 상한에 닿았다"}


def render(s: dict) -> str:
    def sec(ms: int | None) -> str:
        return "-" if ms is None else f"{ms / 1000:.1f}초"

    def num(v: int | None) -> str:
        return "-" if v is None else f"{v:,}"

    t, m = s["tokens"], s["ms"]
    share = "-" if t["cached_share"] is None else f"{t['cached_share'] * 100:.0f}%"
    lines = [
        f"턴 {s['turns']}개 (선생님 {s['users']}명, 승인 뒤 이어 간 답 {s['followups']}개) · {s['since'] or '처음'} ~ {s['until']}",
        f"대화 모델 호출 {s['model_calls']}번, 다시 시도 {s['retries']}번",
        f"턴당 토큰(모델이 알려 준 {t['turns_with_usage']}턴): 입력 {num(t['input_avg'])}, 그 가운데 캐시 {num(t['cached_avg'])} ({share}), 출력 {num(t['output_avg'])}",
        f"걸린 시간: 가운데 {sec(m['total_p50'])}, 느린 5% {sec(m['total_p95'])} · 첫 글자까지: 가운데 {sec(m['first_text_p50'])}, 느린 5% {sec(m['first_text_p95'])}",
        "", "가장 느린 턴",
    ]
    lines += [f"  #{r['id']} 메시지 {r['message_id']} · {sec(r['total_ms'])} (첫 글자 {sec(r['first_text_ms'])}, 모델 {r['model_calls']}번) {' '.join(r['tools'])}"
              for r in s["slowest"]] or ["  (없음)"]
    lines += ["", "도구"]
    lines += [f"  {n}: {v['calls']}번, 못 함 {v['error']}, 확인 카드 {v['approval']}, 평균 {sec(v['ms_avg'])}" for n, v in s["tools"].items()] or ["  (없음)"]
    if s["side_models"]:
        lines += ["", "도구 안에서 부른 모델"]
        lines += [f"  {n}: {v['calls']}번, 보고된 토큰 입력 {num(v['input'])} (캐시 {num(v['cached'])}), 출력 {num(v['output'])}"
                  f" · 사용량 확인 {v['usage_known']}번, 미상 {v['usage_unknown']}번, 진행 중 호출 {v['pending_calls']}번,"
                  f" 남은 검색 {v['pending_jobs']}개, 사용량 구분 없는 옛 호출 {v['legacy_calls']}번"
                  for n, v in s["side_models"].items()]
    lines += ["", "읽어 볼 턴 (대화의 글은 messages 에서 message_id 로 찾는다)"]
    for key, name in SIGNAL_NAMES.items():
        hits = s["signals"][key]
        lines.append(f"  {name}: {len(hits)}개")
        lines += [f"    #{h['id']} 메시지 {h['message_id']} (이야기 {h['thread_id']}, {h['at']}) {' '.join(h['tools'])}"
                  + (f" · {h['error']}" if h.get("error") else "") for h in hits[:20]]
    return "\n".join(lines)


def main() -> None:
    ap = argparse.ArgumentParser(description="턴 기록을 모아 본다.")
    ap.add_argument("--hours", type=float, default=24, help="지금부터 몇 시간 전까지 볼지")
    ap.add_argument("--stdin", action="store_true", help="DB 대신 표준 입력의 서버 로그(turn_log {…} 줄)를 읽는다")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()
    now = datetime.now(timezone.utc)
    since = now - timedelta(hours=a.hours)
    got = from_log_lines(sys.stdin) if a.stdin else rows(since)
    s = summary(got, now, since)
    print(json.dumps(s, ensure_ascii=False, indent=1, default=str) if a.json else render(s))


if __name__ == "__main__":
    main()
