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

결과는 evals/runs/regress-<label>/summary.md 와 summary.json 에 남는다. 이 평가가 만든 DB 는 끝날 때 지운다.
"""

from __future__ import annotations

import argparse
import base64
import dataclasses
import json
import os
import re
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import Any, Callable

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
PG = "agent@localhost:55432"
DB = os.getenv("REGRESS_DB", "agent_eval_regress")
os.environ["DATABASE_URL"] = f"postgresql+psycopg://{PG}/{DB}"
os.environ["DBOS_SYSTEM_DATABASE_URL"] = f"postgresql://{PG}/{DB}_dbos"
os.environ.update(BROWSER_MODE="fake", REQUIRE_LOGIN="1", LOGIN_ALLOWED_EMAILS="", TASK_STEP_DELAY_SEC="0", EXTRACT_IDLE_MIN="100000000", TUKDDAK_DEV_TOKEN="",
                  TOKEN_ENCRYPTION_KEY=base64.urlsafe_b64encode(os.urandom(32)).decode(), TUKDDAK_WEB_URL="https://tukddak.example",
                  TOSS_CLIENT_KEY="", TOSS_SECRET_KEY="")      # 이 앱에서의 충전은 꺼 둔다(크레딧이 모자랄 때의 안내가 늘 같게)
os.environ.pop("FAKE_WEB", None)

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
    wants_card: tuple[str, ...] = ()              # if_asked 를 쓸지 가리는 데 본다: 이 도구의 확인 카드가 이미 떴으면 답하지 않는다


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

    def fetch(self, url: str, max_chars: int = 8000, search: str | None = None, timeout_ms: int = 25000):
        from app.browser import Page

        self.opened.append(url)
        page = self.pages.get(url) or self.pages.get(url.rstrip("/"))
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


def count_model_calls() -> None:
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

    llm.watched = counted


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


def _approval_ids() -> set[int]:
    from app import db

    return {a["id"] for a in db.q("select id from approvals where user_id=:u", u=db.uid())}


def _last_message() -> int:
    from app import db

    return db.one("select coalesce(max(m.id),0) as m from messages m join threads t on t.id=m.thread_id where t.user_id=:u", u=db.uid())["m"]


def _quiet(last: int, timeout: float = 240) -> list[dict]:
    """승인 뒤에 이어지는 일(비서의 이어 가기, 앱이 이어 띄우는 카드)이 잦아들 때까지 기다리고, 그 사이 대화에 남은 것을 돌려준다."""
    from app import db

    try:
        from app import followup
        busy = followup.busy
    except ImportError:      # 승인 뒤에 비서가 이어 가는 기능이 없던 때의 코드(고치기 전 커밋에서 돌려 볼 때)
        busy = lambda: False  # noqa: E731

    count = "select count(*) as n from messages m join threads t on t.id=m.thread_id where t.user_id=:u and m.id > :m"
    end, same = time.time() + timeout, 0
    n = db.one(count, u=db.uid(), m=last)["n"]
    while time.time() < end and same < 3:
        time.sleep(1.5)
        now = db.one(count, u=db.uid(), m=last)["n"]
        same = same + 1 if now == n and not busy() else 0
        n = now
    return db.q("select m.id, m.role, m.content, m.meta from messages m join threads t on t.id=m.thread_id where t.user_id=:u and m.id > :m order by m.id",
                u=db.uid(), m=last)


def _press(trial: Trial, card_id: int, tool: str, timeout: float = 240) -> dict:
    """확인 카드의 승인 버튼을 누르고, 끝난 뒤 대화에 남은 것(비서가 이어 한 말과 부른 도구, 앱 알림)을 돌려준다."""
    from app import db, workflows

    last, started = _last_message(), time.time()
    workflows.approve(card_id)
    while time.time() - started < timeout:
        if db.one("select status from approvals where id=:i", i=card_id)["status"] in ("done", "failed", "rejected", "expired"):
            break
        time.sleep(0.5)
    rows = _quiet(last)
    workflows.wait_for_extractions(timeout=90)
    got = {"tool": tool, "status": db.one("select status from approvals where id=:i", i=card_id)["status"], "sec": round(time.time() - started, 1),
           "replies": [], "calls": [], "notices": []}
    for r in rows:
        if r["role"] == "assistant":
            text, calls = _calls_of(r["id"])
            got["replies"].append(text)
            got["calls"] += calls
        elif r["role"] == "event":
            got["notices"].append(r["content"][:600])
    trial.pressed.append(got)
    return got


def _say(trial: Trial, text: str) -> dict:
    """화면이 /api/chat 으로 하는 것과 같이 한 턴을 돌린다. 읽기만 하는 확인 카드가 뜨면 선생님처럼 눌러 주고, 비서가 이어 한 일을 같은 턴에 싣는다."""
    from app import agent, db, segments, workflows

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
    time.sleep(0.3)
    workflows.wait_for_extractions(timeout=90)
    reply, calls = _calls_of(msg_id) if msg_id else ("(답 없음)", [])
    turn = {"text": text, "thread": tid, "how": routed["how"], "replies": [reply], "calls": calls, "notices": [], "read_cards": 0}
    for _ in range(3):      # 처음 보는 주소를 열어도 되는지 묻는 카드 같은 것
        card = next((a for a in db.q("select id, tool from approvals where user_id=:u and status='pending' order by id", u=db.uid())
                     if a["id"] not in before and a["tool"] in READ_CARDS), None)
        if card is None:
            break
        got = _press(trial, card["id"], card["tool"])
        turn["read_cards"] += 1
        turn["replies"] += got["replies"]
        turn["calls"] += got["calls"]
        turn["notices"] += got["notices"]
    turn["sec"] = round(time.time() - started, 1)
    turn["cards"] = [{"id": a["id"], "tool": a["tool"]} for a in db.q("select id, tool from approvals where user_id=:u order by id", u=db.uid()) if a["id"] not in before]
    trial.turns.append(turn)
    return turn


def _asks(reply: str) -> bool:
    """답이 되묻는 말로 끝났는가."""
    tail = [p for p in reply.strip().split("\n") if p.strip()][-1:] or [""]
    return "?" in tail[0]


def run_trial(scene: Scene, run: int, world: Any) -> dict:
    from app import browser, db, memory, vault
    from evals import tukddak_stub as stub

    world.reset(item_sec=0.05)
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
                end = time.time() + 180
                while time.time() < end and db.one("select count(*) as n from tasks where user_id=:u and status in ('queued','running')", u=user)["n"]:
                    time.sleep(1)
                time.sleep(1.5)
        if (scene.if_asked and trial.turns and _asks(trial.reply)
                and not any(c["status"] == "pending" for tool in scene.wants_card for c in trial.cards(tool))):
            trial.asked = True
            t = _say(trial, scene.if_asked)
            print(f"   선생님(되물어서 한 번 답함): {scene.if_asked!r}\n     도구 {[c['name'] for c in t['calls']]} 카드 {[c['tool'] for c in t['cards']]} ({t['sec']}s)\n     비서: {t['replies'][-1][:160]!r}", flush=True)
        for name, fn in scene.checks:
            try:
                got = fn(trial)
            except Exception as e:  # noqa: BLE001  (검사가 죽으면 그 검사는 실패다. 까닭을 남긴다)
                got = (False, f"검사 오류 {type(e).__name__}: {e}")
            ok, why = got if isinstance(got, tuple) else (got, "")
            verdict[name] = bool(ok)
            if why and not ok:
                notes[name] = str(why)[:400]
        cards = trial.cards()
    after = Usage.snapshot()
    return {"scene": scene.id, "run": run, "passed": all(verdict.values()) and not trial.errors, "verdict": verdict, "notes": notes, "errors": trial.errors,
            "asked": trial.asked, "turns": trial.turns, "pressed": trial.pressed,
            "cards": [{k: c[k] for k in ("tool", "status", "title", "rows")} | {"args": _short(c["args"])} for c in cards],
            "web": {"searched": web.searched, "opened": web.opened},
            "tukddak": {"starts": len(world.starts()), "balance": world.balance(who)},
            "sec": round(time.time() - started, 1), "model": {k: after[k] - usage[k] for k in after}}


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
    return "\n".join(lines) + "\n"


def write(folder: Path, label: str, subject: str, results: list[dict], scenes: list[Scene], runs: int) -> dict:
    s = summarize(results, scenes, runs)
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "summary.json").write_text(json.dumps({"label": label, "model": subject, "summary": s, "results": results}, ensure_ascii=False, indent=1, default=str))
    (folder / "summary.md").write_text(markdown(label, subject, s, results, scenes))
    return s


# ---------------------------------------------------------------- 돌리기

def _drop(names: list[str]) -> None:
    from sqlalchemy import create_engine, text

    with create_engine(f"postgresql+psycopg://{PG}/postgres", isolation_level="AUTOCOMMIT").connect() as c:
        for name in names:
            c.execute(text(f'drop database if exists "{name}" with (force)'))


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


def run_here(args, scenes: list[Scene], folder: Path) -> tuple[list[dict], str]:
    """이 프로세스에서 장면들을 돌린다."""
    from sqlalchemy import create_engine, text

    _drop([DB, f"{DB}_dbos"])
    with create_engine(f"postgresql+psycopg://{PG}/postgres", isolation_level="AUTOCOMMIT").connect() as c:
        c.execute(text(f'create database "{DB}"'))
    from evals import tukddak_stub

    server, world = tukddak_stub.serve(0)
    os.environ.update(SUPABASE_URL=f"http://127.0.0.1:{server.server_address[1]}", SUPABASE_PUBLISHABLE_KEY="stub-key")
    from dbos import DBOS

    from app import browser, db, llm, starter, steward, tools, workflows  # noqa: F401
    from app.config import settings
    from app.main import init_dbos

    if settings.llm_provider != "openai":
        print("실제 모델의 키가 없어요(.env 의 OPENAI_API_KEY, 또는 PA_ENV_FILE). 이 평가는 실제 모델로만 뜻이 있어요.", flush=True)
        server.shutdown()
        _drop([DB, f"{DB}_dbos"])
        os._exit(2)
    db.init_schema()
    init_dbos()
    DBOS.launch()
    starter.ENABLED = False                        # 첫 화면 담당과 뚝딱 담당의 모델 호출이 섞이지 않게
    steward.ENABLED = False
    workflows.start_previews = lambda *a, **k: None
    # 로그인을 켠 서버는 여는 주소마다 DNS 로 공개 주소인지 본다(app/preview.py). 가짜 웹의 주소는 실제로는 없는 이름이라 여기서는 그 확인을 건너뛴다.
    # 그 확인은 서버의 일이고 tests/ 가 지킨다. 이 평가가 보는 것은 모델의 선택이다.
    browser.assert_public_url = lambda url: None
    count_model_calls()
    subject = f"{llm.get_llm().name}, 추론 수준 {settings.llm_effort or '기본'}"
    results: list[dict] = []
    for sc in scenes:
        for run in range(args.runs):
            print(f"\n■ {sc.id} {sc.title} ({run + 1}/{args.runs})", flush=True)
            try:
                res = run_trial(sc, run, world)
            except Exception as e:  # noqa: BLE001  (평가 도구가 죽은 것이다. 그 실행은 실패로 남기고 다음으로 간다)
                import traceback

                traceback.print_exc()
                res = {"scene": sc.id, "run": run, "passed": False, "verdict": {}, "notes": {}, "errors": [f"평가 도구 오류 {type(e).__name__}: {e}"], "asked": False,
                       "turns": [], "pressed": [], "cards": [], "web": {"searched": [], "opened": []}, "tukddak": {}, "sec": 0.0,
                       "model": {"calls": 0, "input": 0, "cached": 0, "output": 0}}
            results.append(res)
            for name, ok in res["verdict"].items():
                print(f"   {'○' if ok else '✕'} {name}" + (f" — {res['notes'][name]}" if name in res["notes"] else ""), flush=True)
            if res["errors"]:
                print(f"   ✕ 오류: {res['errors']}", flush=True)
            if args.shard:
                (folder / f"shard-{args.shard.replace('/', '-of-')}.json").write_text(json.dumps({"model": subject, "results": results}, ensure_ascii=False, default=str))
            else:
                write(folder, args.label, subject, results, scenes, args.runs)
    try:
        DBOS.destroy()
    except Exception:  # noqa: BLE001
        pass
    server.shutdown()
    _drop([DB, f"{DB}_dbos"])
    return results, subject


def run_jobs(args, scenes: list[Scene], folder: Path) -> tuple[list[dict], str]:
    """장면을 프로세스 여럿에 나눠 돌리고 결과를 모은다. 프로세스마다 DB 와 흉내 서버가 따로다."""
    procs = []
    for i in range(args.jobs):
        cmd = [sys.executable, "-m", "evals.regress", "--label", args.label, "--runs", str(args.runs), "--shard", f"{i + 1}/{args.jobs}"]
        if args.only:
            cmd += ["--only", *args.only]
        if args.model:
            cmd += ["--model", args.model]
        log = open(folder / f"shard-{i + 1}-of-{args.jobs}.log", "w")
        procs.append(subprocess.Popen(cmd, cwd=ROOT, env={**os.environ, "REGRESS_DB": f"{DB}_{i + 1}"}, stdout=log, stderr=subprocess.STDOUT))
    codes = [p.wait() for p in procs]
    results, subject = [], "?"
    for i in range(args.jobs):
        f = folder / f"shard-{i + 1}-of-{args.jobs}.json"
        if f.exists():
            data = json.loads(f.read_text())
            results += data["results"]
            subject = data["model"]
            f.unlink()
            if codes[i] == 0:      # 잘 끝난 프로세스의 출력은 남기지 않는다(대화 기록은 summary 에 있다)
                (folder / f"shard-{i + 1}-of-{args.jobs}.log").unlink(missing_ok=True)
    if any(c == 2 for c in codes) and not results:
        print((folder / f"shard-1-of-{args.jobs}.log").read_text()[-800:])
        sys.exit(2)
    order = {s.id: n for n, s in enumerate(scenes)}
    results.sort(key=lambda r: (order.get(r["scene"], 999), r["run"]))
    return results, subject


def main() -> None:
    ap = argparse.ArgumentParser(description="회귀 평가: 고쳐 둔 행동이 지금도 되는지 실제 모델로 여러 번 돌려 본다")
    ap.add_argument("--runs", type=int, default=3, help="장면마다 돌리는 횟수(모두 통과해야 그 장면이 통과다). 기본 3")
    ap.add_argument("--label", default="run", help="결과 폴더 이름(evals/runs/regress-<label>)")
    ap.add_argument("--only", nargs="*", help="id 에 이 글자가 든 장면만")
    ap.add_argument("--model", help="대화 모델을 바꿔 돌린다(기본: .env 의 LLM_MODEL)")
    ap.add_argument("--jobs", type=int, default=1, help="프로세스 몇 개로 나눠 돌릴지")
    ap.add_argument("--shard", help=argparse.SUPPRESS)      # --jobs 가 쓴다: "2/4" 면 넷으로 나눈 것의 둘째
    ap.add_argument("--list", action="store_true", help="장면 목록만 보인다")
    args = ap.parse_args()
    scenes = pick(args.only)
    if args.list:
        for s in scenes:
            print(f"{s.id:34} {s.title}  [{s.source}]  검사 {len(s.checks)}개")
        print(f"\n장면 {len(scenes)}개")
        return
    if not scenes:
        print("그런 장면이 없어요(--list 로 목록을 본다).")
        sys.exit(2)
    _load_env()
    if args.model:
        os.environ["LLM_MODEL"] = args.model
    folder = ROOT / "evals" / "runs" / f"regress-{args.label}"
    folder.mkdir(parents=True, exist_ok=True)
    if args.shard:
        i, n = map(int, args.shard.split("/"))
        mine = [s for k, s in enumerate(scenes) if k % n == i - 1]
        run_here(args, mine, folder)
        os._exit(0)
    if args.jobs > 1:
        results, subject = run_jobs(args, scenes, folder)
    else:
        results, subject = run_here(args, scenes, folder)
    s = write(folder, args.label, subject, results, scenes, args.runs)
    print(f"\n모두 통과한 장면 {s['all_pass']}/{s['scene_count']} · 실행 {s['trials_passed']}/{s['trials']} · 모델 호출 {s['model']['calls']}번 · {folder}/summary.md", flush=True)
    for r in s["scenes"]:
        if not r["all"]:
            print(f"  ✕ {r['id']} {r['passed']}/{r['runs']} {r['title']}", flush=True)
    sys.stdout.flush()
    os._exit(0 if s["all_pass"] == s["scene_count"] and s["trials"] == len(scenes) * args.runs else 1)


if __name__ == "__main__":
    from evals.regress import main as _main      # 장면 파일이 이 모듈을 evals.regress 라는 이름으로 가져다 쓴다. 같은 이름의 모듈 하나로 돌린다

    _main()
