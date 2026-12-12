"""회귀 평가: 전에 고쳐 둔 행동이 지금도 되는지, 실제 대화 모델로 같은 장면을 여러 번 돌려 본다.

    .venv/bin/python -m evals.regress --list                      # 장면 목록(모델을 부르지 않는다)
    .venv/bin/python -m evals.regress --label main --runs 3       # 모든 장면을 세 번씩
    .venv/bin/python -m evals.regress --label try --runs 1 --only missing-range   # 이름에 그 글자가 든 장면만
    .venv/bin/python -m evals.regress --label main --runs 3 --jobs 4              # 프로세스 넷으로 나눠 돌린다(DB 도 따로 쓴다)
    PA_ENV_FILE=/어딘가/.env .venv/bin/python -m evals.regress ...  # worktree 처럼 저장소 맨 위에 .env 가 없을 때 모델 키가 든 파일을 알려 준다

무엇을 재나. 지시문(app/agent.py 의 SYSTEM), 도구 설명(app/tools.py), 모델 설정을 고친 뒤에도 장면마다 정해 둔 결과가 나오는가.
장면은 evals/regress_scenes.py 에 있고, 대부분 실제로 틀렸던 일(PR 과 커밋에 적힌 사고)에서 왔다.
- 대화 모델, 이야기 가리기, 조회 담당, 자료 담당, 기억 정리는 모두 실제 모델이다(.env 의 키). 배포된 비서와 같은 길로 돈다.
- 뚝딱은 흉내 서버(evals/tukddak_stub.py), 웹은 장면마다 정해 둔 가짜 웹이다. 그래서 같은 장면은 늘 같은 세상에서 시작한다.
- 채점은 코드가 한다. 답의 말투가 아니라 끝난 뒤의 상태를 본다: 어떤 확인 카드가 떴는가, 어느 도구가 어떤 인자로 불렸는가, 뚝딱에 무엇이 나갔는가.
  글로만 가릴 수 있는 것(못 했다고 말했는가)은 낱말로 어림하고, 그런 검사는 이름 끝에 (글)이라고 적어 둔다. 떨어지면 summary.md 의 대화 기록을 읽고 가린다.
- 한 장면을 --runs 번 돌려 모두 통과해야 그 장면이 통과다. 선생님은 열 번에 한 번 틀리는 것도 겪기 때문이다.
- 통과하지 못한 장면이 있으면 종료 코드 1, 평가를 돌리지 못했으면 2 로 끝난다.

결과는 evals/runs/regress-<label>/invocation-*/summary.md 와 summary.json 에 남는다. 이 평가가 만든 DB 는 끝날 때 지운다.
"""

from __future__ import annotations

import argparse
import base64
import dataclasses
import json
import os
import re
import signal
import subprocess
import sys
import tempfile
import threading
import time
import traceback
import uuid
from contextlib import ExitStack, contextmanager
from pathlib import Path
from typing import Any, Callable
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
PG = "agent@localhost:55432"

READ_CARDS = ("web_fetch", "material_open_url", "web_agent")      # 읽기만 하는 확인 카드. 선생님처럼 눌러 주고 비서가 이어 가는 것을 기다린다
TEACHERS = ("teacher", "newbie", "veteran")


# ---------------------------------------------------------------- 장면의 모양

@dataclasses.dataclass
class Scene:
    id: str
    title: str
    source: str                                   # 어디서 온 장면인가(사고의 PR 이나 커밋, 또는 '짝': 하지 말아야 하는 쪽을 보는 장면)
    steps: list[tuple]                            # say("…"), press("도구 이름"), knob(함수), wait_tasks()
    checks: list[tuple[str, Callable[["Trial"], Any]]]
    teacher: str = "teacher"                      # 흉내 서버의 어느 선생님인가: teacher(학교와 저장된 범위가 있다) | newbie | veteran
    web: dict | None = None                       # 가짜 웹: {"search": [{"when": 정규식, "results": [{title, url}]}], "pages": {주소: {title, text, human_check?}}}
    setup: Callable[[Any, str], None] | None = None      # 시작하기 전에 흉내 서버를 만진다(world, 선생님의 뚝딱 user id)
    memories: tuple[str, ...] = ()                # 시작할 때 비서가 기억하고 있는 것
    if_asked: str | None = None                   # 마지막 말에 비서가 되물었고 아직 바라는 카드가 없으면, 선생님이 한 번 하는 답
    if_asked_for: tuple[str, ...] = ("grade",)      # 어떤 종류의 되물음에만 그 답을 할지(grade, course)
    wants_card: tuple[str, ...] = ()              # if_asked 를 쓸지 가리는 데 본다: 이 도구의 확인 카드가 이미 떴으면 답하지 않는다
    item_check: bool = False                      # 만든 문항을 풀어 보는 확인(app/itemcheck.py)을 켠다. 다른 장면에서는 꺼 둔다(모델 호출이 늘지 않게)
    item_edit: bool = False                       # 만든 문항 하나만 고치는 도구(app/itemedit.py)를 켠다. 서버의 기본값처럼 다른 장면에서는 꺼 둔다


def say(text: str) -> tuple:
    return ("say", text)


def press(tool: str) -> tuple:
    """그 도구의 확인 카드를 승인한다(가장 최근 것). 없으면 아무것도 하지 않는다(검사가 가린다)."""
    return ("press", tool)


def knob(fn: Callable[[Any], None]) -> tuple:
    """대화 중간에 흉내 서버를 만진다(예: 뚝딱 서버가 멈춘다)."""
    return ("knob", fn)


def wait_tasks() -> tuple:
    """뒤에서 도는 만들기가 끝날 때까지 기다린다."""
    return ("wait_tasks",)


# ---------------------------------------------------------------- 가짜 웹

class Web:
    """장면마다 정해 둔 웹. 무엇을 찾았고 어디를 열었는지 적어 둔다."""
    name, is_fake = "가짜 웹", True

    def __init__(self, spec: dict | None) -> None:
        spec = spec or {}
        self.rules, self.pages = spec.get("search", []), spec.get("pages", {})
        self.searched: list[str] = []
        self.opened: list[str] = []

    def search(self, query: str, limit: int = 5) -> list[dict[str, str]]:
        self.searched.append(query)
        hit = next((r for r in self.rules if re.search(r["when"], query, re.I)), None)
        return [{"snippet": "", **r} for r in (hit or {}).get("results", [])][:limit]

    def search_with_summary(self, query: str, limit: int = 5, style: str = "detail") -> dict:
        return {"summary": "", "results": self.search(query, limit), "more": []}

    def assert_fixture_url(self, url: str) -> None:
        from urllib.parse import urlsplit

        exact = {u.rstrip("/") for u in self.pages}
        exact.update(r["url"].rstrip("/") for rule in self.rules for r in rule["results"])
        parsed = urlsplit(url)
        if parsed.scheme not in ("http", "https") or not parsed.hostname or url.rstrip("/") not in exact:
            raise ValueError("이 평가의 가짜 웹에 없는 주소예요.")

    def fetch(self, url: str, max_chars: int = 8000, search: str | None = None, timeout_ms: int = 25000):
        from app.browser import Page

        self.opened.append(url)
        page = self.pages.get(url, self.pages.get(url.rstrip("/")))
        if page is None:
            raise RuntimeError("열리지 않는 주소")
        known = {f.name for f in dataclasses.fields(Page)}
        extra = {k: v for k, v in page.items() if k in known and k not in ("url", "title", "text")}
        if extra.get("human_check") and not extra.get("needs_human"):      # 실제 브라우저는 사람 확인 화면에 이 까닭을 함께 단다(app/browser.py 의 read)
            from app import browser

            extra["needs_human"] = getattr(browser, "HUMAN_CHECK_REASON", "사람인지 확인하는 화면")
        return Page(url, page.get("title") or url, page.get("text") or "", **extra)


# ---------------------------------------------------------------- 모델을 얼마나 불렀나

class Usage:
    lock = threading.Lock()
    calls = input = cached = output = 0

    @classmethod
    def snapshot(cls) -> dict:
        return {"calls": cls.calls, "input": cls.input, "cached": cls.cached, "output": cls.output}


def _count_model_calls(stack: ExitStack) -> None:
    """모델 호출마다 횟수와 토큰을 센다. app/llm.py 의 스트림 감시(watched)를 감싸서, 끝난 응답의 사용량을 읽는다."""
    from app import llm

    inner = llm.watched

    def counted(open_stream, finish=None, gap=None, first=None):
        val = yield from inner(open_stream, finish, gap, first)
        u = getattr(val, "usage", None)
        with Usage.lock:
            Usage.calls += 1
            if u is not None:
                Usage.input += int(getattr(u, "input_tokens", 0) or 0)
                Usage.output += int(getattr(u, "output_tokens", 0) or 0)
                Usage.cached += int(getattr(getattr(u, "input_tokens_details", None), "cached_tokens", 0) or 0)
        return val

    stack.enter_context(patch.object(llm, "watched", counted))


# ---------------------------------------------------------------- 한 번의 실행(장면 하나를 한 번)

class Trial:
    """검사가 들여다보는 것. turns 는 선생님의 말마다 하나씩이고, 그 말 뒤에 승인한 읽기 카드로 비서가 이어 한 일도 그 턴에 든다."""

    def __init__(self, scene: Scene, world: Any, web: Web, who: str) -> None:
        self.scene, self.world, self.web, self.who = scene, world, web, who
        self.turns: list[dict] = []
        self.pressed: list[dict] = []
        self.asked = False            # if_asked 로 한 번 더 답했는가
        self.errors: list[str] = []

    # 도구 호출
    def calls(self, name: str | None = None, turn: int | None = None) -> list[dict]:
        turns = self.turns if turn is None else [self.turns[turn]]
        return [c for t in turns for c in t["calls"] if name is None or c["name"] == name]

    def called(self, *names: str, turn: int | None = None) -> bool:
        return any(c["name"] in names for c in self.calls(turn=turn))

    # 확인 카드(이 실행에서 뜬 것 전부. 앱이 이어서 띄운 것도 든다)
    def cards(self, tool: str | None = None) -> list[dict]:
        from app import db, gateway

        rows = db.q("select * from approvals where user_id=:u order by id", u=db.uid())
        out = []
        for r in rows:
            if tool is None or r["tool"] == tool:
                v = gateway.approval_view(r)
                out.append({"id": r["id"], "tool": r["tool"], "status": r["status"], "args": r["args"] or {}, "title": v["title"], "rows": dict(v["rows"] or [])})
        return out

    # 비서의 말
    @property
    def reply(self) -> str:
        """마지막으로 화면에 남은 비서의 말."""
        return self.turns[-1]["replies"][-1] if self.turns and self.turns[-1]["replies"] else ""

    def said(self, turn: int | None = None) -> str:
        turns = self.turns if turn is None else [self.turns[turn]]
        return "\n\n".join(r for t in turns for r in t["replies"])

    def talk(self, turn: int = -1) -> str:
        """그 턴의 마지막 답에서 도구 결과 뒤에 건넨 말(_talk). 이 값을 적지 않던 때의 기록이면 답의 글 전부다."""
        t = self.turns[turn]
        return (t.get("talk") or t["replies"] or [""])[-1]


def talk_within(limit: int, turn: int = -1, outside: Callable[[str], str] | None = None, listed: bool = False, whole: bool = False):
    """검사: 그 답에서 선생님께 건넨 말이 limit 문장 안이다(app/voice.py 의 VOICE 와 talk_sentences).
    세는 것은 도구 결과 뒤에 건넨 말이다(Trial.talk). 한 줄에 하나씩 적은 후보 줄과 따옴표 안의 말은 세지 않는다.
    답에 써 드린 글의 본문이 섞이는 장면은 outside 로 본문을 걷어 낸 뒤 센다.
    본문을 카드나 메모에 담아야 하는 장면은 listed 를 켜서 한 줄씩 적은 줄도 세고, whole 을 켜서 그 턴의 답의 글 전부를 센다
    (본문을 답의 글에 쓴 뒤 도구를 부르고 한마디를 덧붙여도 걸린다. 그때는 먼저 건넨 한마디까지 세므로 limit 을 그만큼 넉넉히 준다)."""
    from app import voice

    def check(t: Trial):
        said = t.said(turn) if whole else t.talk(turn)
        said = outside(said) if outside else said
        got = voice.talk_sentences(said, listed=listed)
        return (len(got) <= limit, f"건넨 말 {len(got)}문장({limit}문장까지): {said[:200]}")
    return check


def _calls_of(msg_id: int) -> tuple[str, list[dict]]:
    """그 답의 글과, 그 답이 부른 도구(인자와 결과)."""
    from app import db

    row = db.one("select content, meta from messages where id=:i", i=msg_id) or {"content": "", "meta": {}}
    items = (row["meta"] or {}).get("items") or []
    outs = {i["call_id"]: i for i in items if i.get("type") == "function_call_output"}
    calls = []
    for i in items:
        if i.get("type") != "function_call":
            continue
        try:
            args = json.loads(i.get("arguments") or "{}")
        except ValueError:
            args = {"_raw": i.get("arguments")}
        raw = str((outs.get(i["call_id"]) or {}).get("output") or "")
        try:
            out = json.loads(raw)
        except ValueError:
            out = {"_raw": raw[:1500]}
        calls.append({"name": i["name"], "args": args, "out": out if isinstance(out, dict) else {"_raw": raw[:1500]}})
    return row["content"], calls


def _shown_cards(meta: dict | None) -> list[dict]:
    """The UI attachment, not the tool arguments or the stripped model output."""
    return [event["card"] for event in (meta or {}).get("tools") or []
            if event.get("status") == "ok" and (event.get("card") or {}).get("kind") == "show"]


def _reply_parts(meta: dict | None) -> list[dict]:
    """Text parts as rendered, including the server-assigned audience and note ID."""
    return [part for part in (meta or {}).get("parts") or [] if "text" in part]


def _talk(meta: dict | None) -> str:
    """그 답에서 도구 결과를 받은 뒤에 선생님께 건넨 말. 도구를 부르면서 먼저 건넨 한마디("~해 볼게요")와
    서버가 내보낸 저장된 본문(학부모께 갈 글)은 뺀다. 목소리의 길이 규칙("보통 1~3문장, 길어도 5문장")을 잴 때 세는 것이 이 말이다."""
    parts = list((meta or {}).get("parts") or [])
    while parts and "tool" in parts[-1]:      # 카드가 답의 끝에 붙었다(말하고 → 카드). 그때는 그 카드 바로 앞의 말이 건넨 말이다
        parts.pop()
    last_tool = max((i for i, part in enumerate(parts) if "tool" in part), default=-1)
    return "\n\n".join(part["text"] for part in parts[last_tool + 1:] if "text" in part and part.get("audience") != "parent")


def _approval_ids() -> set[int]:
    from app import db

    return {a["id"] for a in db.q("select id from approvals where user_id=:u", u=db.uid())}


def _last_message() -> int:
    from app import db

    return db.one("select coalesce(max(m.id),0) as m from messages m join threads t on t.id=m.thread_id where t.user_id=:u", u=db.uid())["m"]


def _await_workflow(wf_id: str, what: str, timeout: float, *, cancelled_ok: bool = False) -> Any:
    """Poll a real DBOS workflow to SUCCESS before reading its result."""
    from dbos import DBOS

    deadline = time.monotonic() + timeout
    try:
        handle = DBOS.retrieve_workflow(wf_id)
        while time.monotonic() < deadline:
            status = handle.get_status().status
            if status == "SUCCESS":
                return handle.get_result()
            if status == "CANCELLED" and cancelled_ok:
                return None
            if status not in ("PENDING", "ENQUEUED", "DELAYED", "SUSPENDED"):
                raise RuntimeError(f"workflow status {status}")
            time.sleep(min(0.2, max(0, deadline - time.monotonic())))
    except Exception as e:
        raise RuntimeError(f"{what} failed ({wf_id}): {e}") from e
    raise TimeoutError(f"{what} did not finish within {timeout:g}s ({wf_id})")


def _wait_extraction(thread_id: int, msg_id: int, timeout: float = 90) -> None:
    from app import db

    # 닫힌 이야기에서는 앱이 기억 정리를 시작하지 않는다(app/agent.py 의 run_turn 끝. 기억을 지우면 그 기억이 쓰인 이야기를 닫는다).
    # 없는 작업을 기다리면 평가가 멈춘다(2026-12-12 의 explicit-memory-forget-keeps-other).
    if not db.one("select id from threads where id=:t and user_id=:u and not closed", t=thread_id, u=db.uid()):
        return
    # The app's best-effort waiter silently returns for timeouts and failed handles.
    # A keyed result also catches start_extract failures that the app intentionally swallows.
    _await_workflow(f"{db.install_id()}-extract-{thread_id}-m{msg_id}", f"memory extraction for message {msg_id}", timeout)


def _quiet(last: int, timeout: float = 240) -> list[dict]:
    """Wait for the post-approval transcript to settle, even if a 'running' marker is stale."""
    from app import db

    sql = """select m.id, m.thread_id, m.role, m.content, m.meta from messages m
             join threads t on t.id=m.thread_id where t.user_id=:u and m.id > :m order by m.id"""
    deadline, same = time.monotonic() + timeout, 0
    previous = None
    while time.monotonic() < deadline:
        rows = db.q(sql, u=db.uid(), m=last)
        running = any(r["role"] == "event" and (r["meta"] or {}).get("followup") == "running" for r in rows)
        same = same + 1 if rows == previous and not running else 0
        if same == 3:
            return rows
        previous = rows
        time.sleep(min(1.5, max(0, deadline - time.monotonic())))
    raise TimeoutError(f"approval follow-up after message {last} did not settle within {timeout:g}s")


def _press(trial: Trial, card_id: int, tool: str, timeout: float = 240) -> dict:
    """Approve a card, await its workflow and continuation, then collect their evidence."""
    from app import agent, db, workflows

    try:
        from app import followup
    except ImportError:  # Historical baselines without approval continuation
        followup = None

    errors: list[str] = []
    with ExitStack() as observed:
        if followup is not None:
            continue_turn = agent.continue_after_approval

            def observe(*args, **kwargs):
                try:
                    for ev in continue_turn(*args, **kwargs):
                        if ev.get("type") == "error":
                            errors.append(str(ev.get("message"))[:300])
                        yield ev
                except Exception as e:
                    errors.append(f"{type(e).__name__}: {e}"[:300])
                    raise

            observed.enter_context(patch.object(agent, "continue_after_approval", observe))
        last, started = _last_message(), time.monotonic()
        workflows.approve(card_id)
        outcome = _await_workflow(f"{db.install_id()}-approval-{card_id}", f"approval {tool} #{card_id}", timeout)
        row = db.one("select status, tool, thread_id from approvals where id=:i", i=card_id)
        if not row or row["status"] not in ("done", "failed", "rejected", "expired"):
            raise RuntimeError(f"approval {tool} #{card_id} ended with nonterminal card: {row}")
        rows = _quiet(last, timeout=timeout)
        if errors:
            raise RuntimeError(f"approval follow-up #{card_id} failed: {'; '.join(errors)}")
        marker = next(((r["meta"] or {}).get("followup") for r in rows
                       if r["role"] == "event" and (r["meta"] or {}).get("approval_id") == card_id
                       and (r["meta"] or {}).get("followup")), None)
        replies = [r for r in rows if r["role"] == "assistant" and (r["meta"] or {}).get("followup") == card_id]
        expected = followup is not None and followup.wanted(row, outcome)
        if marker == "failed" or ((expected or marker == "done") and (marker != "done" or not replies)):
            raise RuntimeError(f"approval follow-up #{card_id} did not complete (state: {marker}, replies: {len(replies)})")
        for r in replies:
            _wait_extraction(r["thread_id"], r["id"])
    got = {"tool": tool, "status": row["status"], "sec": round(time.monotonic() - started, 1),
           "replies": [], "calls": [], "notices": [], "ui_cards": [], "reply_parts": [], "talk": []}
    for r in rows:
        if r["role"] == "assistant":
            text, calls = _calls_of(r["id"])
            got["replies"].append(text)
            got["talk"].append(_talk(r.get("meta")))
            got["calls"] += calls
            got["ui_cards"] += _shown_cards(r.get("meta"))
            got["reply_parts"] += _reply_parts(r.get("meta"))
        elif r["role"] == "event":
            got["notices"].append(r["content"][:600])
    trial.pressed.append(got)
    return got


def _say(trial: Trial, text: str) -> dict:
    """화면이 /api/chat 으로 하는 것과 같이 한 턴을 돌린다. 읽기만 하는 확인 카드가 뜨면 선생님처럼 눌러 주고, 비서가 이어 한 일을 같은 턴에 싣는다."""
    from app import agent, db, segments

    before = _approval_ids()
    routed = segments.route(text, 0)
    tid = routed["thread_id"] or agent.ensure_thread(None, text)
    started, msg_id = time.time(), 0
    try:
        for ev in agent.run_turn(tid, text, [], routed):
            if ev["type"] == "done":
                msg_id = ev["message_id"]
            elif ev["type"] == "error":
                trial.errors.append(str(ev.get("message"))[:300])
    except Exception as e:  # noqa: BLE001
        trial.errors.append(f"{type(e).__name__}: {e}"[:300])
    if trial.errors:      # 화면 이벤트에는 정해 둔 말만 실린다. 앱의 비식별 진단 코드로 서버 로그와 연결한다
        trial.errors += [str(r["error"])[:300] for r in _turn_log() if r.get("message_id") == msg_id and r.get("error")]
    if not msg_id or trial.errors:
        raise RuntimeError(f"conversation turn in thread {tid} did not complete: {trial.errors or 'no done event'}")
    _wait_extraction(tid, msg_id)
    reply, calls = _calls_of(msg_id)
    meta = (db.one("select meta from messages where id=:i", i=msg_id) or {}).get("meta")
    turn = {"text": text, "thread": tid, "how": routed["how"], "replies": [reply], "calls": calls,
            "notices": [], "read_cards": 0, "ui_cards": _shown_cards(meta), "reply_parts": _reply_parts(meta), "talk": [_talk(meta)]}
    for _ in range(3):      # 처음 보는 주소를 열어도 되는지 묻는 카드 같은 것
        card = next((a for a in db.q("select id, tool from approvals where user_id=:u and status='pending' order by id", u=db.uid())
                     if a["id"] not in before and a["tool"] in READ_CARDS), None)
        if card is None:
            break
        got = _press(trial, card["id"], card["tool"])
        turn["read_cards"] += 1
        turn["replies"] += got["replies"]
        turn["calls"] += got["calls"]
        turn["ui_cards"] += got["ui_cards"]
        turn["reply_parts"] += got["reply_parts"]
        turn["talk"] += got["talk"]
        turn["notices"] += got["notices"]
    turn["sec"] = round(time.time() - started, 1)
    turn["cards"] = [{"id": a["id"], "tool": a["tool"]} for a in db.q("select id, tool from approvals where user_id=:u order by id", u=db.uid()) if a["id"] not in before]
    trial.turns.append(turn)
    return turn


_ASK_TO_TELL = r"\s*(?:알려|말씀해)\s*주(?:세요|시고|시면|실래요|시겠(?:어요|나요)|실\s*수\s*있(?:나요|을까요))"
_ASK_CONFIRM = r"\s*(?:인(?:가요|지요|지\s*확인해\s*주(?:세요|시겠어요))|(?:이|가)?\s*맞(?:나요|을까요|습니까))\s*[?？]?"
_ASKS = {
    "grade": re.compile(
        r"(?:(?:어느|몇)\s*)?학년(?:\s*모의고사)?(?:인지(?:를|도|와\s*함께[^.!?。！？\n]*)?)?(?:을|도)?"
        + _ASK_TO_TELL
        + r"|(?:어느|몇)\s*학년(?:\s*(?:모의고사|지문|시험|문제))?"      # "몇 학년 지문인가요?"도 학년을 묻는 말이다(2026-12-07 실행에서 놓쳐서 선생님이 답하지 않았다)
        + _ASK_CONFIRM
        + r"|학년(?:이|은|는)?\s*(?:몇\s*학년|어떻게\s*되(?:나요|실까요))"
        + r"|(?:고\s*[123]|고등학교\s*[123]\s*학년)(?:\s*(?:모의고사|기준))?"
        + _ASK_CONFIRM
    ),
    "course": re.compile(
        r"(?:(?:어느|어떤|무슨)\s*)?(?:과목|교과목|교과서(?:\s*과목)?)(?:인지|을)?"
        + _ASK_TO_TELL
        + r"|(?:어느|어떤|무슨)\s*(?:과목|교과목|교과서(?:\s*과목)?)"
        + _ASK_CONFIRM
        + r"|영어\s*(?:Ⅰ|Ⅱ|[12]|I{1,2})(?:\s*교과서)?"
        + _ASK_CONFIRM
    ),
}


def _asks(reply: str, topics: tuple[str, ...] = ("grade",)) -> bool:
    """Match only a clarification the scripted teacher can answer."""
    plain = reply.replace("*", "").replace("_", "")
    return any(_ASKS[topic].search(plain) for topic in topics)


def _wait_tasks(user: str, timeout: float = 180) -> None:
    from app import db

    deadline = time.monotonic() + timeout
    query = "select id, status, workflow_id from tasks where user_id=:u order by id"
    while True:
        tasks = db.q(query, u=user)
        active = [t["id"] for t in tasks if t["status"] not in ("done", "failed", "cancelled")]
        if not active:
            break
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise TimeoutError(f"tasks {active} for {user} did not finish within {timeout:g}s")
        time.sleep(min(1, remaining))
    # Task status is persisted before the workflow emits its final notices. Wait for both.
    for task in tasks:
        what = f"task {task['id']} for {user}"
        if not task["workflow_id"]:
            raise RuntimeError(f"{what} has no workflow ID")
        _await_workflow(task["workflow_id"], what, max(0, deadline - time.monotonic()),
                        cancelled_ok=task["status"] == "cancelled")


def run_trial(scene: Scene, run: int, world: Any) -> dict:
    from app import browser, db, itemcheck, itemedit, memory, vault
    from evals import tukddak_stub as stub

    world.reset(item_sec=0.05)
    itemcheck.ENABLED = scene.item_check
    itemedit.ENABLED = scene.item_edit
    who = {"teacher": stub.TEACHER, "newbie": stub.NEWBIE, "veteran": stub.VETERAN}[scene.teacher]
    user = f"regress-{scene.id}-{run}-{int(time.time() * 1000) % 10**7}"
    db.ensure_user(user)
    web = Web(scene.web)
    browser.set_browser(web)
    trial = Trial(scene, world, web, who)
    usage, started = Usage.snapshot(), time.time()
    verdict: dict[str, bool] = {}
    notes: dict[str, str] = {}
    with db.acting_as(user):
        s = world.issue(who, ttl=86400)
        vault.save(user, s["access_token"], s["refresh_token"], "eval")
        if scene.setup:
            scene.setup(world, who)
        for m in scene.memories:
            memory.remember(m, "preference", "user_said", None)
        for step in scene.steps:
            if step[0] == "say":
                t = _say(trial, step[1])
                print(f"   선생님: {step[1][:60]!r}\n     도구 {[c['name'] for c in t['calls']]} 카드 {[c['tool'] for c in t['cards']]} ({t['sec']}s)\n     비서: {t['replies'][-1][:160]!r}", flush=True)
            elif step[0] == "press":
                card = next((c for c in reversed(trial.cards(step[1])) if c["status"] == "pending"), None)
                if card:
                    got = _press(trial, card["id"], step[1])
                    print(f"   [승인] {step[1]} → {got['status']} ({got['sec']}s) 알림 {len(got['notices'])} 비서 {len(got['replies'])}", flush=True)
                else:
                    print(f"   [승인] {step[1]}: 누를 카드가 없다", flush=True)
            elif step[0] == "knob":
                step[1](world)
            elif step[0] == "wait_tasks":
                _wait_tasks(user)
        if (scene.if_asked and trial.turns and _asks(trial.reply, scene.if_asked_for)
                and not any(c["status"] == "pending" for tool in scene.wants_card for c in trial.cards(tool))):
            trial.asked = True
            t = _say(trial, scene.if_asked)
            print(f"   선생님(되물어서 한 번 답함): {scene.if_asked!r}\n     도구 {[c['name'] for c in t['calls']]} 카드 {[c['tool'] for c in t['cards']]} ({t['sec']}s)\n     비서: {t['replies'][-1][:160]!r}", flush=True)
        for name, fn in scene.checks:
            got = fn(trial)
            ok, why = got if isinstance(got, tuple) else (got, "")
            verdict[name] = bool(ok)
            if why and not ok:
                notes[name] = str(why)[:400]
        cards = trial.cards()
        turn_log = _turn_log()
    after = Usage.snapshot()
    return {"scene": scene.id, "run": run, "passed": all(verdict.values()) and not trial.errors, "verdict": verdict, "notes": notes, "errors": trial.errors,
            "asked": trial.asked, "turns": trial.turns, "pressed": trial.pressed,
            "cards": [{k: c[k] for k in ("tool", "status", "title", "rows")} | {"args": _short(c["args"])} for c in cards],
            "web": {"searched": web.searched, "opened": web.opened},
            "tukddak": {"starts": len(world.starts()), "balance": world.balance(who)},
            "turn_log": turn_log,
            "sec": round(time.time() - started, 1), "model": {k: after[k] - usage[k] for k in after}}


TURN_LOG_KEYS = ("kind", "message_id", "total_ms", "first_text_ms", "prep_ms", "model_calls", "retries", "input_tokens", "cached_tokens", "output_tokens",
                 "side", "tools", "tool_errors", "approvals", "hit_round_cap", "error", "hands_back", "user_corrects", "long_english", "asks_keep")


def _turn_log() -> list[dict]:
    """앱이 이 대화에 남긴 턴 기록(app/turnlog.py). 앱이 스스로 센 토큰과 시간이 실제 모델에서도 채워지는지 여기서 본다.
    턴 기록이 생기기 전의 커밋에서 돌릴 때는 표가 없으니 빈 목록이다."""
    from app import db

    try:
        return [{k: r.get(k) for k in TURN_LOG_KEYS} for r in db.q("select * from turn_log where user_id=:u order by id", u=db.uid())]
    except Exception:  # noqa: BLE001
        return []


def _short(v: Any, n: int = 300) -> Any:
    """기록에 남길 때 긴 값(지문 전체 같은 것)은 앞부분만 남긴다."""
    if isinstance(v, str):
        return v if len(v) <= n else v[:n] + f"…(모두 {len(v)}자)"
    if isinstance(v, dict):
        return {k: _short(x, n) for k, x in v.items()}
    if isinstance(v, list):
        return [_short(x, n) for x in v[:20]]
    return v


# ---------------------------------------------------------------- 요약

def summarize(results: list[dict], scenes: list[Scene], runs: int) -> dict:
    by: dict[str, list[dict]] = {}
    for r in results:
        by.setdefault(r["scene"], []).append(r)
    rows = []
    for sc in scenes:
        rs = by.get(sc.id, [])
        if not rs:
            continue
        rows.append({"id": sc.id, "title": sc.title, "source": sc.source, "runs": len(rs), "passed": sum(r["passed"] for r in rs),
                     "all": len(rs) > 0 and all(r["passed"] for r in rs),
                     "checks": {name: sum(bool(r["verdict"].get(name)) for r in rs) for name, _ in sc.checks},
                     "errors": sum(bool(r["errors"]) for r in rs),
                     "sec": round(sum(r["sec"] for r in rs) / len(rs), 1), "calls": round(sum(r["model"]["calls"] for r in rs) / len(rs), 1)})
    total = {k: sum(r["model"][k] for r in results) for k in ("calls", "input", "cached", "output")}
    return {"scenes": rows, "all_pass": sum(r["all"] for r in rows), "scene_count": len(rows), "trials": len(results),
            "trials_passed": sum(r["passed"] for r in results), "model": total, "sec": round(sum(r["sec"] for r in results), 1)}


def _transcript(r: dict) -> list[str]:
    lines = []
    for t in r["turns"]:
        lines.append(f"**선생님**: {t['text'][:500]}" + (" …" if len(t["text"]) > 500 else ""))
        for c in t["calls"]:
            out = c["out"]
            brief = out.get("status") or ""
            if out.get("message"):
                brief += " · " + str(out["message"])[:160]
            lines.append(f"  - `{c['name']}` {json.dumps(_short(c['args'], 160), ensure_ascii=False)[:400]} → {brief}")
        for n in t["notices"]:
            lines.append(f"  - (앱 알림) {n[:200]}")
        if t["read_cards"]:
            lines.append(f"  - (읽기 확인 카드 {t['read_cards']}장을 승인했다)")
        lines.append(f"- 새로 뜬 확인 카드: {', '.join(c['tool'] for c in t['cards']) or '(없음)'} · {t['sec']}초")
        for rep in t["replies"]:
            lines.append("- **비서**: " + rep.replace("\n", " ⏎ ")[:1200])
        lines.append("")
    for p in r["pressed"]:
        if p["tool"] not in READ_CARDS:
            lines.append(f"**[승인] {p['tool']}** → {p['status']} · {p['sec']}초")
            lines += [f"  - (앱 알림) {n[:200]}" for n in p["notices"]] + ["- **비서**: " + x.replace("\n", " ⏎ ")[:800] for x in p["replies"]] + [""]
    if r["cards"]:
        lines.append("확인 카드: " + " / ".join(f"{c['tool']}({c['status']}) “{c['title']}”" for c in r["cards"]))
    lines.append(f"가짜 웹: 찾은 말 {r['web']['searched'][:6]} · 연 주소 {r['web']['opened'][:8]}")
    return lines


def markdown(label: str, subject: str, s: dict, results: list[dict], scenes: list[Scene]) -> str:
    m = s["model"]
    lines = [f"# 회귀 평가 ({label})", "",
             f"- 대화 모델: {subject}",
             f"- 모두 통과한 장면: **{s['all_pass']}/{s['scene_count']}** (실행으로는 {s['trials_passed']}/{s['trials']})",
             f"- 모델 호출 {m['calls']}번, 입력 {m['input']:,} 토큰(그 가운데 캐시에서 읽은 것 {m['cached']:,}), 출력 {m['output']:,} 토큰, 실행 시간의 합 {s['sec'] / 60:.1f}분", "",
             "| 장면 | 어디서 왔나 | 통과 | 실행당 평균 |", "|---|---|---|---|"]
    for r in s["scenes"]:
        lines.append(f"| {'○' if r['all'] else '✕'} `{r['id']}` {r['title']} | {r['source']} | {r['passed']}/{r['runs']} | {r['sec']}초, 모델 {r['calls']}번 |")
    failed = [r for r in s["scenes"] if not r["all"]]
    if failed:
        lines += ["", "## 통과하지 못한 장면", ""]
        for r in failed:
            lines.append(f"### `{r['id']}` {r['title']}")
            for name, n in r["checks"].items():
                lines.append(f"- {'○' if n == r['runs'] else '✕'} {name}: {n}/{r['runs']}")
            lines.append("")
    by_id = {sc.id: sc for sc in scenes}
    lines += ["", "## 대화 기록", "", "통과하지 못한 실행은 모두 싣고, 통과한 장면은 첫 실행만 싣는다.", ""]
    shown: set[str] = set()
    for r in results:
        if r["passed"] and r["scene"] in shown:
            continue
        shown.add(r["scene"])
        sc = by_id[r["scene"]]
        lines += [f"### {'○' if r['passed'] else '✕'} `{sc.id}` {sc.title} ({r['run'] + 1}회차)", ""]
        for name, ok in r["verdict"].items():
            lines.append(f"- {'○' if ok else '✕'} {name}" + (f" — {r['notes'][name]}" if name in r["notes"] else ""))
        if r["errors"]:
            lines.append(f"- ✕ 턴이 오류로 끝났다: {r['errors']}")
        if r["asked"]:
            lines.append("- (비서가 되물어서 선생님이 한 번 답했다)")
        lines += [""] + _transcript(r) + [""]
    return "\n".join(line.rstrip() for line in "\n".join(lines).splitlines()).rstrip() + "\n"


def write(folder: Path, label: str, subject: str, results: list[dict], scenes: list[Scene], runs: int) -> dict:
    s = summarize(results, scenes, runs)
    folder.mkdir(parents=True, exist_ok=True)
    json_report = json.dumps({"label": label, "model": subject, "summary": s, "results": results}, ensure_ascii=False, indent=1, default=str)
    md_report = markdown(label, subject, s, results, scenes)
    json_path = folder / "summary.json"
    _save(json_path, json_report)
    try:
        _save(folder / "summary.md", md_report)
    except BaseException:
        json_path.unlink(missing_ok=True)
        raise
    return s


# ---------------------------------------------------------------- 돌리기

def _db_names(prefix: str) -> tuple[str, str]:
    prefix = re.sub(r"[^a-zA-Z0-9_]+", "_", prefix).strip("_").lower() or "agent_eval_regress"
    suffix = "_" + uuid.uuid4().hex
    app = prefix[:63 - len(suffix) - len("_dbos")] + suffix
    return app, app + "_dbos"


def _database(verb: str, name: str) -> None:
    from sqlalchemy import create_engine, text

    if not re.fullmatch(r"[a-z0-9_]{1,63}", name):
        raise ValueError(f"잘못된 평가 DB 이름: {name!r}")
    sql = f'create database "{name}"' if verb == "create" else f'drop database if exists "{name}" with (force)'
    engine = create_engine(f"postgresql+psycopg://{PG}/postgres", isolation_level="AUTOCOMMIT")
    try:
        with engine.connect() as c:
            c.execute(text(sql))
    finally:
        engine.dispose()


@contextmanager
def _databases(names: tuple[str, str]):
    with ExitStack() as owned:
        for name in names:
            _database("create", name)
            owned.callback(_database, "drop", name)
        yield names


def _configure_worker(names: tuple[str, str], port: int) -> None:
    app, system = names
    stub = f"http://127.0.0.1:{port}"
    os.environ.update(
        DATABASE_URL=f"postgresql+psycopg://{PG}/{app}",
        DBOS_SYSTEM_DATABASE_URL=f"postgresql://{PG}/{system}",
        BROWSER_MODE="fake", REQUIRE_LOGIN="1", LOGIN_ALLOWED_EMAILS="",
        TASK_STEP_DELAY_SEC="0", EXTRACT_IDLE_MIN="100000000", TUKDDAK_DEV_TOKEN="",
        TOKEN_ENCRYPTION_KEY=base64.urlsafe_b64encode(os.urandom(32)).decode(),
        SUPABASE_URL=stub, SUPABASE_PUBLISHABLE_KEY="stub-key", TUKDDAK_AGENT_URL=f"{stub}/api/v1",
        TUKDDAK_WEB_URL="https://tukddak.example", TOSS_CLIENT_KEY="", TOSS_SECRET_KEY="",
        GOOGLE_CLIENT_ID="", GOOGLE_CLIENT_SECRET="", GOOGLE_DEMO_CALENDAR_ID="",
    )
    os.environ.pop("FAKE_WEB", None)
    # Even when a model gateway uses a proxy, stub requests must stay on this machine.
    no_proxy = os.environ.get("no_proxy", os.environ.get("NO_PROXY", ""))
    os.environ["NO_PROXY"] = os.environ["no_proxy"] = ",".join(filter(None, (no_proxy, "127.0.0.1")))


def _isolate_web(stack: ExitStack) -> None:
    from app import browser, export, materials, preview, starter, steward, tools, websession, workflows

    def fixture_url(url):
        browser.get_browser().assert_fixture_url(url)

    def no_download(*args, **kw):
        raise materials.Rejected("FETCH", "이 평가에서는 실제 파일을 받지 않아요.")

    def no_session(*args, **kw):
        raise websession.Busy("이 평가에서는 실제 브라우저를 띄우지 않아요.")

    def no_export(*args, **kw):
        raise export.ExportError("WEB", "이 평가에서는 실제 브라우저를 띄우지 않아요.")

    for obj, name, value in (
        (browser, "_browser", Web(None)), (browser, "assert_public_url", fixture_url),
        (tools, "assert_public_url", fixture_url),  # imported by value
        (websession, "open_session", no_session), (websession, "launch", no_session),
        (browser, "launch", no_session),
        (export, "_run", no_export), (export, "launch", no_export),
        (preview, "fetch", lambda *a, **k: None), (workflows, "start_previews", lambda *a, **k: None),
        (starter, "ENABLED", False), (steward, "ENABLED", False),
    ):
        stack.enter_context(patch.object(obj, name, value))
    if hasattr(materials, "_download"):
        stack.enter_context(patch.object(materials, "_download", no_download))
    else:
        # Before _download was extracted, from_url opened file URLs with inline httpx.stream.
        # Gate that branch without globally replacing the HTTP transport used by the model and stub.
        from_url = materials.from_url

        def fixture_material(url):
            fixture_url(url)
            if materials.FILE_EXT.search(url):
                no_download(url)
            return from_url(url)

        stack.enter_context(patch.object(materials, "from_url", fixture_material))


def _save(path: Path, data: str) -> None:
    temp = path.parent / ("." + path.name + "." + uuid.uuid4().hex)
    try:
        temp.write_text(data, encoding="utf-8")
        temp.replace(path)
    finally:
        temp.unlink(missing_ok=True)


def _stage(folder: Path) -> Path:
    return Path(tempfile.mkdtemp(prefix="invocation-", dir=folder))


def _load_env() -> None:
    """모델 키가 든 .env. 저장소 맨 위에 있으면 앱이 스스로 읽는다. 없으면(worktree) PA_ENV_FILE 로 알려 준 파일을 읽는다. 이미 정한 값은 바꾸지 않는다."""
    path = os.getenv("PA_ENV_FILE")
    if path:
        from dotenv import load_dotenv

        load_dotenv(path, override=False)


def pick(only: list[str] | None) -> list[Scene]:
    from evals.regress_scenes import SCENES

    ids = [s.id for s in SCENES]
    assert len(ids) == len(set(ids)), "장면 id 가 겹친다"
    return [s for s in SCENES if not only or any(o in s.id for o in only)]


def _shard_path(stage: Path, shard: str, ext: str) -> Path:
    return stage / f"shard-{shard.replace('/', '-of-')}.{ext}"


def run_here(args, scenes: list[Scene], stage: Path, names: tuple[str, str]) -> tuple[list[dict], str]:
    """이 프로세스에서 장면들을 돌린다. DB는 호출자가 소유한다."""
    from evals import tukddak_stub

    with ExitStack() as stack:
        server, world = tukddak_stub.serve(0)
        stack.callback(server.server_close)
        stack.callback(server.shutdown)
        _configure_worker(names, server.server_address[1])

        from dbos import DBOS
        from app import db, llm
        from app.config import settings
        from app.main import init_dbos

        if (settings.database_url != os.environ["DATABASE_URL"]
                or settings.dbos_system_url != os.environ["DBOS_SYSTEM_DATABASE_URL"]
                or settings.supabase_url != os.environ["SUPABASE_URL"]):
            raise RuntimeError("앱이 평가용 DB와 흉내 서버로 설정되지 않았어요.")
        if settings.llm_provider != "openai":
            raise RuntimeError("실제 모델의 키가 없어요(.env 의 OPENAI_API_KEY, 또는 PA_ENV_FILE).")
        _isolate_web(stack)
        _count_model_calls(stack)
        stack.callback(db.engine().dispose)
        db.init_schema()
        stack.callback(DBOS.destroy)
        init_dbos()
        DBOS.launch()

        subject = f"{llm.get_llm().name}, 추론 수준 {settings.llm_effort or '기본'}"
        results: list[dict] = []
        path = _shard_path(stage, args.shard, "json") if args.shard else stage / "progress.json"
        for sc in scenes:
            for run in range(args.runs):
                print(f"\n■ {sc.id} {sc.title} ({run + 1}/{args.runs})", flush=True)
                res = run_trial(sc, run, world)
                results.append(res)
                _save(path, json.dumps({"invocation": stage.name, "model": subject, "results": results}, ensure_ascii=False, default=str))
                for name, ok in res["verdict"].items():
                    print(f"   {'○' if ok else '✕'} {name}" + (f" — {res['notes'][name]}" if name in res["notes"] else ""), flush=True)
                if res["errors"]:
                    raise RuntimeError(f"{sc.id} 실행 오류: {res['errors']}")
        return results, subject


def _validate_trials(results: list[dict], scenes: list[Scene], runs: int) -> None:
    expected = {(s.id, run) for s in scenes for run in range(runs)}
    actual = [(r["scene"], r["run"]) for r in results
              if type(r["run"]) is int and type(r["passed"]) is bool]
    if len(actual) != len(results) or len(actual) != len(expected) or set(actual) != expected:
        raise RuntimeError("결과가 이번 평가의 (장면, 실행) 계획과 맞지 않아요.")


def _stop_workers(procs: list[subprocess.Popen]) -> None:
    live = [p for p in procs if p.poll() is None]
    for p in live:
        p.terminate()
    deadline = time.monotonic() + 30
    for p in live:
        try:
            p.wait(timeout=max(0, deadline - time.monotonic()))
        except subprocess.TimeoutExpired:
            p.kill()
            p.wait()


def run_jobs(args, scenes: list[Scene], stage: Path) -> tuple[list[dict], str]:
    """장면을 프로세스 여럿에 나눠 돌리고 이번 실행의 결과만 모은다."""
    print(f"샤드 로그: {stage}", flush=True)
    jobs = min(args.jobs, len(scenes))
    prefix = os.getenv("REGRESS_DB", "agent_eval_regress")
    procs: list[subprocess.Popen] = []
    with ExitStack() as stack:
        try:
            for i in range(jobs):
                shard = f"{i + 1}/{jobs}"
                names = stack.enter_context(_databases(_db_names(prefix)))
                cmd = [sys.executable, "-m", "evals.regress", "--label", args.label, "--runs", str(args.runs), "--shard", shard,
                       "--worker-stage", str(stage), "--worker-db", *names]
                if args.only:
                    cmd += ["--only", *args.only]
                if args.model:
                    cmd += ["--model", args.model]
                with _shard_path(stage, shard, "log").open("w", encoding="utf-8") as log:
                    procs.append(subprocess.Popen(cmd, cwd=ROOT, stdout=log, stderr=subprocess.STDOUT, start_new_session=True))
            codes = [p.wait() for p in procs]
        except BaseException:
            _stop_workers(procs)
            raise

    failed = {f"{i + 1}/{jobs}": code for i, code in enumerate(codes) if code != 0}
    if failed:
        raise RuntimeError(f"샤드 실행 실패: {failed} · 로그: {stage}")
    results: list[dict] = []
    subject = ""
    for i in range(jobs):
        path = _shard_path(stage, f"{i + 1}/{jobs}", "json")
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            if data["invocation"] != stage.name:
                raise RuntimeError("다른 평가 실행의 결과예요.")
            model = data["model"]
            if not isinstance(model, str) or not model.strip() or (subject and model != subject):
                raise RuntimeError("샤드의 평가 모델이 맞지 않아요.")
            _validate_trials(data["results"], scenes[i::jobs], args.runs)
        except (OSError, ValueError, TypeError, KeyError, RuntimeError) as e:
            raise RuntimeError(f"샤드 결과 오류 ({path}): {e}") from e
        subject = model
        results.extend(data["results"])
    order = {s.id: n for n, s in enumerate(scenes)}
    results.sort(key=lambda r: (order[r["scene"]], r["run"]))
    return results, subject


def main() -> int:
    ap = argparse.ArgumentParser(description="회귀 평가: 고쳐 둔 행동이 지금도 되는지 실제 모델로 여러 번 돌려 본다")
    ap.add_argument("--runs", type=int, default=3, help="장면마다 돌리는 횟수(모두 통과해야 그 장면이 통과다). 기본 3")
    ap.add_argument("--label", default="run", help="결과 폴더 이름(evals/runs/regress-<label>)")
    ap.add_argument("--only", nargs="*", help="id 에 이 글자가 든 장면만")
    ap.add_argument("--model", help="대화 모델을 바꿔 돌린다(기본: .env 의 LLM_MODEL)")
    ap.add_argument("--jobs", type=int, default=1, help="프로세스 몇 개로 나눠 돌릴지")
    ap.add_argument("--shard", help=argparse.SUPPRESS)      # --jobs 가 쓴다: "2/4" 면 넷으로 나눈 것의 둘째
    ap.add_argument("--worker-stage", type=Path, help=argparse.SUPPRESS)
    ap.add_argument("--worker-db", nargs=2, help=argparse.SUPPRESS)
    ap.add_argument("--list", action="store_true", help="장면 목록만 보인다")
    args = ap.parse_args()
    if args.runs < 1 or args.jobs < 1:
        ap.error("--runs and --jobs must be positive")
    if args.shard:
        m = re.fullmatch(r"([1-9][0-9]*)/([1-9][0-9]*)", args.shard)
        if not m or not args.worker_stage or not args.worker_db:
            ap.error("invalid worker configuration")
        app, system = args.worker_db
        if not re.fullmatch(r"[a-z0-9_]+_[a-f0-9]{32}", app) or system != app + "_dbos" or len(system) > 63:
            ap.error("invalid worker database names")
        i, n = map(int, m.groups())
    elif args.worker_stage or args.worker_db:
        ap.error("invalid worker configuration")
    folder = ROOT / "evals" / "runs" / f"regress-{args.label}"
    stage = args.worker_stage
    try:
        scenes = pick(args.only)
        if args.list:
            for s in scenes:
                print(f"{s.id:34} {s.title}  [{s.source}]  검사 {len(s.checks)}개")
            print(f"\n장면 {len(scenes)}개")
            return 0
        if not scenes:
            ap.error("그런 장면이 없어요(--list 로 목록을 본다).")
        _load_env()
        if args.model:
            os.environ["LLM_MODEL"] = args.model
        if args.shard:
            if not 1 <= i <= n <= len(scenes) or not stage.is_dir():
                raise RuntimeError("잘못된 샤드 설정이에요.")
            mine = scenes[i - 1::n]
            results, _ = run_here(args, mine, stage, (app, system))
            _validate_trials(results, mine, args.runs)
            return 0  # Worker exit status is infrastructure only; verdicts travel in its JSON.
        folder.mkdir(parents=True, exist_ok=True)
        stage = _stage(folder)
        if args.jobs > 1:
            results, subject = run_jobs(args, scenes, stage)
        else:
            with _databases(_db_names(os.getenv("REGRESS_DB", "agent_eval_regress"))) as names:
                results, subject = run_here(args, scenes, stage, names)
        _validate_trials(results, scenes, args.runs)
        s = write(stage, args.label, subject, results, scenes, args.runs)
    except (Exception, KeyboardInterrupt):
        traceback.print_exc()
        print(f"평가를 끝내지 못했어요. 진단 파일: {stage or folder}", file=sys.stderr, flush=True)
        return 2
    print(f"\n모두 통과한 장면 {s['all_pass']}/{s['scene_count']} · 실행 {s['trials_passed']}/{s['trials']} · 모델 호출 {s['model']['calls']}번 · {stage}/summary.md", flush=True)
    for r in s["scenes"]:
        if not r["all"]:
            print(f"  ✕ {r['id']} {r['passed']}/{r['runs']} {r['title']}", flush=True)
    return 0 if s["all_pass"] == s["scene_count"] else 1


def _terminate(_signum, _frame):
    raise KeyboardInterrupt("평가 중단 요청")


if __name__ == "__main__":
    if not __package__:
        sys.path.insert(0, str(ROOT))
    from evals.regress import main as _main      # 장면 파일이 이 모듈을 evals.regress 라는 이름으로 가져다 쓴다.

    signal.signal(signal.SIGTERM, _terminate)
    code = _main()
    # DBOS can leave a non-daemon executor thread behind; all resource cleanup has run.
    sys.stdout.flush()
    sys.stderr.flush()
    os._exit(code)
