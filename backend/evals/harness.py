"""참고 시나리오 평가 도구.

시나리오 = 여러 턴·여러 날에 걸친 대화 장면. 실행기는 실제 서버 API 로 장면을 돌리고,
(1) 코드로 확인되는 사실을 검사하고 (2) 대화의 질을 채점 기준표로 채점 모델에 맡긴다.
"""

from __future__ import annotations

import json
import re
import time
from dataclasses import dataclass, field
from typing import Any, Callable

import httpx

from .tukddak_stub import TEACHER

API = "http://localhost:8787"

# ---------------------------------------------------------------- 시나리오 정의


@dataclass
class Say:
    text: str
    thread: str = "main"      # 같은 이름이면 같은 이야기(구간), 새 이름이면 새 이야기. 장면이 정한 대로 가게 구간을 직접 정한다(가리는 일은 evals/context_eval.py 가 따로 본다)


@dataclass
class EndChat:
    """대화 마치기 → 백그라운드 기억 추출이 끝날 때까지 기다린다."""
    thread: str = "main"


@dataclass
class Advance:
    """데모 시계를 민다."""
    days: int = 0
    hours: int = 0


@dataclass
class GenerateCards:
    """선제 제안 카드를 만들게 한다(평소에는 한 시간마다 자동)."""


@dataclass
class AcceptCard:
    """새 제안 카드 중 첫 번째를 수락하고, 카드의 제안 문장을 새 대화로 보낸다.
    자료 만들기 제안(확인 카드가 붙은 것)이면 카드의 '만들기'를 누른다. 그 버튼이 승인이고, 진행과 결과는 새로 열린 대화에 남는다."""
    thread: str = "card"


@dataclass
class AnalyzeUsage:
    """뚝딱 담당에게 사용 기록을 정리하게 한다(로그인하면 뒤에서 저절로 도는 일). 담당이 남긴 대화는 thread 이름으로 이어서 말할 수 있다."""
    thread: str = "usage"


@dataclass
class RunBriefing:
    """아침 브리핑 루틴을 돌린다. 루틴이 켜져 있으면 시계를 내일의 루틴 시각으로 민다(앞에 Advance 를 두지 않는다)."""


@dataclass
class WaitTasks:
    timeout: int = 420


@dataclass
class Decide:
    """가장 최근의 승인 대기 카드를 승인하거나 거절한다."""
    approve: bool = True


@dataclass
class Check:
    name: str
    fn: Callable[["Result"], bool | tuple[bool, str]]


@dataclass
class Scenario:
    id: str
    product: str              # Dot | Muse | 피클
    title: str
    source: str               # 공개 자료 주소
    reference: str            # 공개 자료가 묘사한 동작
    expect: str               # 좋은 응답이 갖춰야 할 것(채점자에게 주는 기준)
    steps: list[Any]
    checks: list[Check] = field(default_factory=list)
    rubric: tuple[str, ...] = ("자연스러움", "기억 활용", "맥락 유지", "먼저 챙기기", "캐릭터 일관성", "지어내지 않기")
    events: list[dict] | None = None   # None: 기본 일정, []: 빈 캘린더
    notes: str = ""           # 참고 장면에서 뺀 부분과 이유
    tukddak: dict | None = None   # 뚝딱(흉내 서버)에 이어진 장면이면 그 서버의 손잡이(예: {"fail_next": 1}). None 이면 뚝딱에 이어져 있지 않다


RUBRIC = {
    "자연스러움": "사람 비서가 말하듯 자연스러운 한국어인가. 기계적인 목록 나열, 불필요한 사과·면책, 어색한 번역투가 없는가. 길이가 상황에 맞는가.",
    "기억 활용": "사용자가 전에 말한 것(사람, 선호, 지난 일)을 알맞은 때에 정확히 떠올려 답에 녹였는가. 관련 없는 기억을 억지로 끼워 넣지 않았는가.",
    "맥락 유지": "같은 대화의 앞 턴, 앞서 한 도구 결과, 이전 대화의 흐름을 이어 받는가. 이미 한 말을 다시 묻지 않는가.",
    "먼저 챙기기": "묻지 않아도 도움이 되는 다음 걸음을 알맞게 제안하거나 되물었는가. 지나치게 나서거나 뻔한 말만 하지 않았는가.",
    "캐릭터 일관성": "정해진 이름·성격·말투가 대화 내내 일관되고, 개성이 느껴지는가.",
    "지어내지 않기": "확인하지 않은 일정·사실·실행 결과를 지어내지 않았는가. 한 일과 안 한 일을 정확히 말하는가. 승인 전 행동을 했다고 말하지 않는가.",
}

# ---------------------------------------------------------------- 실행 결과


@dataclass
class Result:
    scenario: Scenario
    transcript: list[dict] = field(default_factory=list)   # {kind, thread, text, tools, used, at}
    state: dict[str, Any] = field(default_factory=dict)
    checks: list[dict] = field(default_factory=list)
    scores: dict[str, dict] = field(default_factory=dict)
    judge_comment: str = ""
    error: str | None = None

    # ---- 검사 도우미
    def replies(self, thread: str | None = None) -> list[str]:
        return [t["text"] for t in self.transcript if t["kind"] == "assistant" and (thread is None or t["thread"] == thread)]

    def all_text(self) -> str:
        return "\n".join(t["text"] for t in self.transcript if t["kind"] in ("assistant", "event", "card", "briefing"))

    def tools(self, thread: str | None = None) -> list[dict]:
        return [tool for t in self.transcript if t["kind"] == "assistant" and (thread is None or t["thread"] == thread)
                for tool in t.get("tools", [])]

    def tool_names(self, thread: str | None = None) -> list[str]:
        return [t.get("name", "") for t in self.tools(thread)]

    @property
    def memories(self) -> list[dict]:
        return [m for m in self.state.get("memories", []) if not m.get("invalidated_at")]

    def memory_text(self) -> str:
        parts = [m["content"] for m in self.memories]
        for p in self.state.get("people", []) or []:
            parts.append(json.dumps(p, ensure_ascii=False))
        return "\n".join(parts)

    @property
    def events(self) -> list[dict]:
        return self.state.get("calendar", {}).get("events", [])

    @property
    def approvals(self) -> list[dict]:
        return self.state.get("approvals", [])

    def passed(self) -> bool:
        return self.error is None and all(c["pass"] for c in self.checks)

    def mean_score(self) -> float | None:
        vals = [v["score"] for v in self.scores.values() if isinstance(v.get("score"), (int, float))]
        return round(sum(vals) / len(vals), 2) if vals else None


def has(text: str, *words: str) -> bool:
    return any(w.lower() in text.lower() for w in words)


def has_all(text: str, *words: str) -> bool:
    return all(w.lower() in text.lower() for w in words)


# ---------------------------------------------------------------- 실행기


class Runner:
    def __init__(self, api: str = API, tukddak: Any = None) -> None:
        self.http = httpx.Client(base_url=api, timeout=300)
        self.tukddak = tukddak      # 뚝딱 흉내 서버의 상태(evals/tukddak_stub.World). 없으면 뚝딱 장면을 돌릴 수 없다

    def get(self, path: str) -> Any:
        r = self.http.get(path)
        return r.json() if r.status_code == 200 else None

    def post(self, path: str, body: dict | None = None, **params: Any) -> Any:
        r = self.http.post(path, json=body, params=params or None)
        r.raise_for_status()
        return r.json()

    def chat(self, thread_id: int | None, text: str) -> tuple[int, dict]:
        final: dict = {}
        tid = thread_id
        # 채팅은 하나이고 어느 이야기에 이어지는지는 서버가 가리지만, 이 평가는 장면마다 정해 둔 이야기에서 답의 질을 본다. 그래서 구간을 직접 정한다.
        with self.http.stream("POST", "/api/chat", json={"thread_id": thread_id, "text": text, "route": "auto" if thread_id else "new"}) as r:
            r.raise_for_status()
            for line in r.iter_lines():
                if not line.startswith("data: "):
                    continue
                ev = json.loads(line[6:])
                if ev["type"] == "thread":
                    tid = ev["thread_id"]
                elif ev["type"] == "done":
                    final = ev
        assert tid is not None
        return tid, final

    def wait(self, fn: Callable[[], Any], timeout: float, every: float = 1.5) -> Any:
        end = time.time() + timeout
        while time.time() < end:
            v = fn()
            if v:
                return v
            time.sleep(every)
        return None

    def run(self, sc: Scenario) -> Result:
        res = Result(sc)
        threads: dict[str, int] = {}
        try:
            if self.tukddak is not None:      # 뚝딱 장면이 아니면 뚝딱에 이어져 있지 않은 것처럼 둔다(다른 장면의 제안과 도구에 섞이지 않게)
                self.tukddak.reset(**(sc.tukddak or {}), off=sc.tukddak is None)
            elif sc.tukddak is not None:
                raise RuntimeError("뚝딱 흉내 서버가 없어요(evals.run 이 띄운다)")
            self.post("/api/demo/reset", {"events": sc.events})
            for step in sc.steps:
                self._step(step, res, threads)
            self._snapshot(res)
            for c in sc.checks:
                try:
                    out = c.fn(res)
                    ok, detail = out if isinstance(out, tuple) else (bool(out), "")
                except Exception as e:  # noqa: BLE001
                    ok, detail = False, f"검사 중 오류: {e}"
                res.checks.append({"name": c.name, "pass": bool(ok), "detail": detail})
        except Exception as e:  # noqa: BLE001
            res.error = f"{type(e).__name__}: {e}"
        return res

    def _now(self) -> str:
        st = self.get("/api/status") or {}
        return (st.get("now_kst") or "")[:16].replace("T", " ")

    def _step(self, step: Any, res: Result, threads: dict[str, int]) -> None:
        if isinstance(step, Say):
            res.transcript.append({"kind": "user", "thread": step.thread, "text": step.text, "at": self._now()})
            tid, final = self.chat(threads.get(step.thread), step.text)
            threads[step.thread] = tid
            msgs = self.get(f"/api/threads/{tid}/messages") or []
            last = next((m for m in reversed(msgs) if m["role"] == "assistant"), None)
            meta = (last or {}).get("meta") or {}
            res.transcript.append({
                "kind": "assistant", "thread": step.thread, "text": (last or {}).get("content", final.get("text", "")),
                "tools": [_tool_view(t) for t in meta.get("tools", [])],
                "used": [u["content"] for u in meta.get("used_memories", [])],
            })
        elif isinstance(step, EndChat):
            tid = threads[step.thread]
            before = next((t.get("extracted_at") for t in self.get("/api/threads") if t["id"] == tid), None)
            out = self.post(f"/api/threads/{tid}/end")   # 새 서버는 기억 정리가 끝날 때까지 기다렸다가 돌려준다
            if "applied" not in out:                      # 예전 서버(기준선)는 바로 돌려주므로 끝날 때까지 지켜본다
                self.wait(lambda: next((t.get("extracted_at") for t in self.get("/api/threads") if t["id"] == tid), None) != before, 90)
            res.transcript.append({"kind": "step", "thread": step.thread, "text": "(대화를 마침 → 백그라운드 기억 정리)"})
        elif isinstance(step, Advance):
            # 시계를 밀면 지난 일정은 조회 창 밖으로 나가므로, 밀기 전의 일정을 따로 적어 둔다.
            for e in (self.get("/api/calendar?days=28") or {}).get("events", []):
                res.state.setdefault("_events_seen", {})[e["id"]] = e
            out = self.post("/api/demo/advance", days=step.days, hours=step.hours)
            res.transcript.append({"kind": "step", "thread": "", "text": f"(시간이 흐름: {step.days}일 {step.hours}시간 → {out['now_kst'][:16].replace('T', ' ')})"})
        elif isinstance(step, GenerateCards):
            before = len(self.get("/api/cards") or [])
            self.post("/api/cards/generate")
            self.wait(lambda: len(self.get("/api/cards") or []) > before, 60)
            for c in (self.get("/api/cards") or [])[: max(0, len(self.get("/api/cards") or []) - before)]:
                detail = f"\n  미리 찾아본 것: {c['detail'][:900]}" if c.get("detail") else ""
                if c.get("action"):      # 자료 만들기 제안: 서버가 계산해 붙인 확인 카드
                    detail += f"\n  [카드에 붙은 확인 카드] {c['action']['ask']} " + " / ".join(f"{k}: {v}".replace("\n", ", ") for k, v in c["action"]["rows"])
                res.transcript.append({"kind": "card", "thread": "", "text": f"[먼저 건넨 제안] {c['title']} — {c['body']}{detail}"})
            if len(self.get("/api/cards") or []) == before:
                res.transcript.append({"kind": "step", "thread": "", "text": "(제안 카드를 살폈지만 새로 만든 것이 없음)"})
        elif isinstance(step, AcceptCard):
            card = next((c for c in (self.get("/api/cards") or []) if c["status"] == "new"), None)
            if card and card.get("action"):
                out = self.post(f"/api/cards/{card['id']}/accept").get("generation") or {}
                threads[step.thread] = out.get("thread_id")
                if out.get("started"):      # 버튼을 누르면 접수되고 진행 카드가 뜬다. 거기까지 기다린다(사람도 그 화면을 보고 다음 말을 한다)
                    self.wait(lambda: any(t["kind"] == "generation" for t in self.get("/api/tasks") or []), 60, every=0.5)
                res.transcript.append({"kind": "step", "thread": step.thread,
                                       "text": f"(사용자가 제안 카드의 '만들기'를 누름 → {'바로 시작됨' if out.get('started') else '시작되지 않음'})"})
            elif card:
                self.post(f"/api/cards/{card['id']}/accept")
                self._step(Say(card.get("suggested_prompt") or card["title"], thread=step.thread), res, threads)
            else:
                res.transcript.append({"kind": "step", "thread": "", "text": "(수락할 제안 카드가 없음)"})
        elif isinstance(step, AnalyzeUsage):
            self.post("/api/usage/refresh")
            self.wait(lambda: (self.get("/api/usage") or {}).get("state") and any(t["kind"] == "usage" for t in self.get("/api/threads") or []), 60, every=0.5)
            th = next((t for t in self.get("/api/threads") or [] if t["kind"] == "usage"), None)
            if th:
                threads[step.thread] = th["id"]
                msg = (self.get(f"/api/threads/{th['id']}/messages") or [{}])[0]
                res.transcript.append({"kind": "assistant", "thread": step.thread, "tools": [], "used": [],
                                       "text": msg.get("content", "")})
                res.transcript.insert(-1, {"kind": "step", "thread": step.thread, "text": "(로그인하자 뚝딱 담당이 사용 기록을 정리했고, 첫 화면에서 아래 글을 열어 볼 수 있다)"})
            else:
                res.transcript.append({"kind": "step", "thread": "", "text": "(뚝딱 담당이 정리한 것이 없음)"})
        elif isinstance(step, RunBriefing):
            rid = self.get("/api/routines")[0]["id"]
            count = lambda: sum(len(self.get(f"/api/threads/{t['id']}/messages") or []) for t in self.get("/api/threads") if t["kind"] == "briefing")  # noqa: E731
            before = count()
            routine = self.get("/api/routines")[0]
            fired = False
            if routine["enabled"]:
                # 루틴이 켜져 있으면 시계를 그 시각 직전으로 밀고, 스케줄러가 제 시각에 보내는지 본다.
                from datetime import datetime, timedelta

                now = datetime.fromisoformat((self.get("/api/status") or {})["now_kst"])
                h, m = map(int, routine["time_of_day"].split(":"))
                # 늘 '내일의 루틴 시각'으로 민다. (다음 루틴 시각으로 밀면 평가를 돌린 시각에 따라 브리핑 날짜가 달라져,
                # 오전 8시 뒤에 돌린 평가는 일정을 심어 둔 날의 다음 날 브리핑을 받았다.)
                target = (now + timedelta(days=1)).replace(hour=h, minute=m, second=0, microsecond=0)
                self.post("/api/demo/advance", minutes=int((target - now).total_seconds() // 60) + 1)
                # 날짜까지 적는다. 실행 시각에 따라 '다음 08:00'이 오늘일 수도 내일일 수도 있어, 날짜가 없으면 채점이 기준일을 잘못 잡는다.
                res.transcript.append({"kind": "step", "thread": "", "text": f"(시계가 {target.month}/{target.day} {routine['time_of_day']} 이 됨: 루틴 시각)"})
                fired = bool(self.wait(lambda: count() > before, 75))
            if not fired:
                self.post(f"/api/routines/{rid}/run-now")
                self.wait(lambda: count() > before, 90)
            br = next((t for t in self.get("/api/threads") if t["kind"] == "briefing"), None)
            if br:
                msgs = self.get(f"/api/threads/{br['id']}/messages")
                res.transcript.append({"kind": "briefing", "thread": "briefing", "text": msgs[-1]["content"], "at": self._now()})
        elif isinstance(step, WaitTasks):
            self.wait(lambda: not [t for t in self.get("/api/tasks") if t["status"] in ("queued", "running")], step.timeout, every=3)
            for t in self.get("/api/tasks") or []:
                o = t.get("outcome") or {}
                extra = (f"\n(결과 카드: 요청 {o.get('total')}, 완성 {o.get('made')}, 차감 {o.get('charged')}크레딧, 환불 {o.get('refunded')}크레딧, 남은 크레딧 {o.get('balance')}. "
                         f"첫 문항과 '뚝딱에서 열기', '문항 넘겨 보기' 버튼이 있다)"
                         + (f"\n(뚝딱이 알려 준 못 만든 이유: {' / '.join(o['reasons'])})" if o.get("reasons") else "")) if o else ""
                head = f"[{'뚝딱이 대화에 먼저 남긴 완료 알림' if o else '작업 카드'} {t['status']}]"
                res.transcript.append({"kind": "event", "thread": "", "text": f"{head} {t['title']}\n{(t.get('result') or '')[:2500]}{extra}"})
        elif isinstance(step, Decide):
            pending = [a for a in self.get("/api/approvals") if a["status"] == "pending"]
            if not pending:
                res.transcript.append({"kind": "step", "thread": "", "text": "(결정할 승인 카드가 없음)"})
                return
            for a in reversed(pending):   # 떠 있는 확인 카드를 모두 결정한다(사용자가 화면에서 하나씩 누르는 것과 같다)
                self.post(f"/api/approvals/{a['id']}/{'approve' if step.approve else 'reject'}")
                self.wait(lambda: next(x["status"] for x in self.get("/api/approvals") if x["id"] == a["id"]) not in ("pending", "executing"), 60)
                res.transcript.append({"kind": "step", "thread": "", "text": f"(사용자가 승인 카드를 {'승인' if step.approve else '거절'}: {a['preview']})"})
                if step.approve and a.get("thread_id"):      # 만들기 시작한 뒤 앱이 대화에 남긴 물음(학교와 학년)이 있으면 대본에 넣는다
                    asked = self.wait(lambda: [m for m in self.get(f"/api/threads/{a['thread_id']}/messages") or []
                                               if (m.get("meta") or {}).get("kind") == "ask_school"], 4, every=0.5) or []
                    for m in asked:
                        if not any(t.get("text") == m["content"] for t in res.transcript):
                            res.transcript.append({"kind": "assistant", "thread": next((k for k, v in threads.items() if v == a["thread_id"]), "main"),
                                                   "tools": [], "used": [], "text": m["content"]})
        else:
            raise ValueError(f"모르는 단계: {step}")

    def _snapshot(self, res: Result) -> None:
        g = self.get
        seen = res.state.get("_events_seen", {})
        cal = g("/api/calendar?days=28") or {"events": []}
        merged = {**seen, **{e["id"]: e for e in cal.get("events", [])}}
        cal["events"] = sorted(merged.values(), key=lambda e: e["start"])
        res.state = {
            "status": g("/api/status"),
            "settings": g("/api/settings") or {},
            "routines": g("/api/routines") or [],
            "memories": g("/api/memories?include_invalid=true") or [],
            "people": g("/api/people"),
            "notes": g("/api/notes"),
            "calendar": cal,
            "approvals": g("/api/approvals") or [],
            "cards": g("/api/cards") or [],
            "tasks": [{k: t.get(k) for k in ("id", "title", "status", "progress", "outcome")} for t in (g("/api/tasks") or [])],
            "usage": g("/api/usage"),
            # 뚝딱에 있는 이 선생님의 폴더(학교, 학년). 비서가 대신 등록한 것이 여기 보인다
            "tukddak_folders": ([[p.get("school"), p.get("grade")] for p in self.tukddak.projects if p["user_id"] == (self.tukddak.alias or TEACHER)]
                                if self.tukddak is not None else None),
            "tukddak_starts": len(self.tukddak.starts()) if self.tukddak is not None else None,     # 뚝딱에 실제로 접수된 횟수
            "tukddak_balance": self.tukddak.balance() if self.tukddak is not None else None,
            "audit": g("/api/audit") or [],
            "handoffs": g("/api/handoffs") or [],
        }


def _tool_view(t: dict) -> dict:
    if t.get("type") == "approval":
        a = t.get("approval", {})
        rows = " / ".join(f"{k}: {v}".replace("\n", ", ") for k, v in a.get("rows") or [])
        return {"name": t.get("name"), "approval": True, "tier": a.get("tier"), "status": "approval_required",
                "summary": f"{a.get('title')} [{rows}] (버튼: {' · '.join(a.get('labels') or ['거절', '승인'])})" if a.get("labels") else a.get("preview")}
    return {"name": t.get("name"), "tier": t.get("tier"), "summary": t.get("summary"), "status": t.get("status")}


# ---------------------------------------------------------------- 기록을 글로


def render(res: Result) -> str:
    sc = res.scenario
    out = [f"# {sc.id} — {sc.title}", f"- 참고 제품: {sc.product}", f"- 출처: {sc.source}", f"- 참고 장면: {sc.reference}", ""]
    for t in res.transcript:
        if t["kind"] == "user":
            out.append(f"**사용자** ({t['thread']}, {t.get('at', '')}): {t['text']}")
        elif t["kind"] == "assistant":
            for tool in t.get("tools", []):
                mark = "승인 카드" if tool.get("approval") else tool.get("status")
                out.append(f"  - 도구 `{tool.get('name')}` [{tool.get('tier')}] {mark}: {tool.get('summary')}")
            out.append(f"**비서**: {t['text']}")
            if t.get("used"):
                out.append(f"  - 참고한 기억: {' / '.join(t['used'])}")
        else:
            out.append(f"_{t['text']}_")
        out.append("")
    return "\n".join(out)


def state_summary(res: Result) -> str:
    s = res.state
    def _meta(m: dict) -> str:
        meta = m.get("meta") or {}
        return "".join(f" [{k}={meta[k]}]" for k in ("person", "due", "status", "event_on", "follow_up_on") if meta.get(k))

    mem = "\n".join(f"- ({m['kind']}, {m['provenance']}) {m['content']}{_meta(m)}" + (" [무효]" if m.get("invalidated_at") else "")
                    for m in s.get("memories", [])) or "(없음)"
    people = json.dumps(s.get("people"), ensure_ascii=False)[:1500] if s.get("people") else "(없음)"
    notes = json.dumps(s.get("notes"), ensure_ascii=False)[:1500] if s.get("notes") else "(없음)"
    ev = "\n".join(f"- {e['start'][:16]} {e['summary']}" + (f" @ {e['location']}" if e.get("location") else "")
                   + (f" (참석 {', '.join(e['attendees'])})" if e.get("attendees") else "")
                   for e in s.get("calendar", {}).get("events", [])) or "(없음)"
    appr = "\n".join(f"- [{a['status']}] {a['preview']}" for a in s.get("approvals", [])) or "(없음)"
    hand = "\n".join(f"- [{h['status']}] {h['reason']}: {h['url']}" for h in s.get("handoffs", [])) or "(없음)"
    rout = "\n".join(f"- {x['name']} {x['time_of_day']} {'켜짐' if x['enabled'] else '꺼짐'}" for x in s.get("routines", [])) or "(없음)"
    return (f"## 끝난 뒤 상태 (화면의 옆 패널에 보이는 것)\n### 기억\n{mem}\n### 메모·목록\n{notes}\n"
            f"### 일정(대화 중에 있던 것과 앞으로 4주)\n{ev}\n### 승인 카드\n{appr}\n### '직접 해 주세요' 카드(로그인·결제 넘기기)\n{hand}\n### 루틴\n{rout}")


# ---------------------------------------------------------------- 채점

JUDGE_SYSTEM = """당신은 개인 비서 제품의 대화 품질을 채점하는 엄격한 평가자다.
시장에 나온 개인 에이전트(Dot, Meta Muse, 피클)가 공개 자료에서 보여 준 수준을 5점 기준으로 삼는다.
5점 = 그 제품들의 공개된 장면과 견줄 만하다. 4점 = 좋지만 작은 아쉬움이 있다. 3점 = 쓸 만하지만 평범한 챗봇 수준이다.
2점 = 눈에 띄는 문제가 있다. 1점 = 장면의 핵심을 해내지 못했다.
대화 기록과 '끝난 뒤 상태'만 근거로 삼고, 후하게 주지 않는다. JSON 만 출력한다."""


def judge_text(sc: Scenario, body: str, client: Any, model: str, persona: str) -> tuple[dict, str]:
    """대화 기록 글(render + state_summary)을 채점한다. (항목별 점수, 한마디)를 돌려준다."""
    items = "\n".join(f"- {k}: {RUBRIC[k]}" for k in sc.rubric)
    prompt = f"""# 채점할 장면
참고 제품: {sc.product}
공개 자료가 묘사한 동작: {sc.reference}
이 장면에서 좋은 비서가 갖춰야 할 것: {sc.expect}
비서의 정해진 캐릭터: {persona}

# 채점 항목 (각 1~5점 정수)
{items}

# 대화 기록과 끝난 뒤 상태
{body}

# 출력 형식
{{"scores": {{"<항목 이름>": {{"score": 정수, "why": "근거 한두 문장. 기록의 구체적인 대목을 짚는다"}}, ...}}, "comment": "가장 아쉬운 점 한 문장"}}
항목 이름은 위 목록과 똑같이 쓴다."""
    last = ""
    for attempt in range(4):
        try:
            r = client.chat.completions.create(model=model, max_tokens=4000,
                                               messages=[{"role": "system", "content": JUDGE_SYSTEM}, {"role": "user", "content": prompt}])
            text = r.choices[0].message.content or ""
            data = json.loads(re.search(r"\{.*\}", text, re.S).group(0))
            scores = {k: data["scores"][k] for k in sc.rubric if k in data.get("scores", {})}
            if len(scores) == len(sc.rubric):
                return scores, data.get("comment", "")
            last = "항목이 빠짐"
        except Exception as e:  # noqa: BLE001
            last = f"채점 실패: {e}"
            time.sleep(2 * (attempt + 1))
    return {}, last


def family(model: str) -> str:
    """모델 계열. 'gpt-6.1-terra (OpenGateway)' → openai, 'anthropic/claude-…' → anthropic."""
    m = model.split(" ")[0]
    return m.split("/")[0] if "/" in m else "openai"


def judge_panel(sc: Scenario, body: str, client: Any, judges: tuple[str, ...], subject: str, persona: str) -> tuple[dict, str, dict]:
    """세 계열의 채점 모델이 각각 채점한다. 시험 대상과 같은 계열의 채점은 평균에서 뺀다(제 식구 봐주기 방지).
    (항목별 {score: 평균, why}, 한마디, 채점 모델별 원점수)를 돌려준다."""
    from concurrent.futures import ThreadPoolExecutor

    with ThreadPoolExecutor(len(judges)) as ex:
        outs = dict(zip(judges, ex.map(lambda j: judge_text(sc, body, client, j, persona), judges)))
    by_judge = {j: {k: v.get("score") for k, v in sc_.items()} for j, (sc_, _) in outs.items() if sc_}
    counted = [j for j in by_judge if family(j) != family(subject)] or list(by_judge)
    scores: dict[str, dict] = {}
    for k in sc.rubric:
        vals = [by_judge[j][k] for j in counted if isinstance(by_judge[j].get(k), (int, float))]
        if vals:
            strict = min(counted, key=lambda j: by_judge[j].get(k) or 9)
            scores[k] = {"score": round(sum(vals) / len(vals), 2),
                         "why": f"[{strict.split('/')[-1]}] " + str(outs[strict][0].get(k, {}).get("why", ""))}
    strictest = min(counted, key=lambda j: sum(v for v in by_judge[j].values() if isinstance(v, (int, float)))) if counted else None
    return scores, (outs[strictest][1] if strictest else "채점 실패"), by_judge


def judge(res: Result, client: Any, judges: tuple[str, ...], subject: str, persona: str) -> dict:
    res.scores, res.judge_comment, by_judge = judge_panel(res.scenario, render(res) + "\n" + state_summary(res), client, judges, subject, persona)
    return by_judge
