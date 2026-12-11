"""도구 게이트웨이. 모든 도구 호출이 여기를 지난다.

- 등록부: 이름, 버전, 위험 등급(T0~T3), 정의 해시
- 정책: 신뢰할 수 없는 내용을 읽은 대화에서는 부작용 도구의 등급을 한 단계 올린다
- 승인: T2·T3 는 승인 카드를 만들고 멈춘다. 실행은 승인 버튼으로만 한다
- 감사: 모든 호출을 지울 수 없는 기록에 남긴다
- 부작용 원장: 같은 키의 부작용은 한 번만 일어난다
"""

from __future__ import annotations

import hashlib
import json
import traceback
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Any, Callable

from . import db

TIERS = ["T0", "T1", "T2", "T3"]
TIER_LABEL = {
    "T0": "읽기",
    "T1": "되돌릴 수 있는 내 쓰기",
    "T2": "남에게 닿는 행동",
    "T3": "돈·되돌릴 수 없는 행동",
}
APPROVAL_TTL = timedelta(minutes=30)
SLOW_AFTER = timedelta(seconds=5)        # 오래 걸린다고 적어 두지 않은 일도 이만큼 넘게 돌면 화면이 진행 줄과 꼬리표를 붙인다
RUNNING_SHOWN = timedelta(minutes=15)    # 실행 중이라는 표시의 끝. 서버가 멈춰 승인이 '실행 중'으로 남아도 화면과 비서가 영영 하는 중이라고 하지 않는다


@dataclass
class Ctx:
    thread_id: int | None
    tainted: bool = False
    call_id: str = ""
    progress: Callable[[str], None] | None = None   # 오래 걸리는 도구가 지금 무엇을 하는지 화면에 한 줄씩 알린다
    turn_ui: list[dict] = field(default_factory=list)   # 이번 답에서 앞서 부른 도구의 화면 이벤트(아직 메시지로 적히지 않았다). 같은 답에서 보여 준 카드를 파일로 줄 때 읽는다
    privacy_revision: int | None = None
    note_context_ids: set[int] = field(default_factory=set)
    turn_text: str = ""      # 파일 도구가 실행되기 전에 이 답에서 이미 보여 준 본문


@dataclass
class Long:
    """승인받아 하는 데 오래 걸리는 일. 적어 두면 승인하자마자 화면에 진행 줄과 꼬리표가 서고, 뚝딱이 대화에 한마디를 남긴다(start_speech)."""
    will: str        # 무엇을 하겠다는 말("자료함에 넣을게요")
    takes: str       # 얼마나 걸리는지("1분쯤 걸려요")
    detail: str      # 하는 동안 진행 줄에 보이는 말("지문을 분석하고 있어요")


@dataclass
class ToolSpec:
    name: str
    version: str
    description: str
    parameters: dict[str, Any]
    tier: str
    handler: Callable[[Ctx, dict[str, Any]], dict[str, Any]]
    side_effect: bool = False
    untrusted_output: bool = False
    # 앞으로의 행동에 계속 영향을 주는 쓰기(기억, 캐릭터). 웹 내용을 읽은 대화에서는 승인을 거친다.
    taint_sensitive: bool = False
    preview: Callable[[dict[str, Any]], str] = field(default=lambda a: json.dumps(a, ensure_ascii=False))
    # 상황에 따라 등급이 달라지는 도구(예: 참석자가 있는 일정 수정, 웹 내용을 읽은 뒤의 새 주소 접속)
    tier_fn: Callable[["Ctx", dict[str, Any]], str] | None = None
    # 확인 카드에 보여 줄 질문("초대를 보낼까요?")과 항목·값 줄. 없으면 preview 한 줄을 쓴다.
    ask: str | None = None
    done: str | None = None      # 승인받아 끝낸 뒤 대화에 남기는 한 줄("초대를 보냈어요")
    doing: str | None = None     # 승인받아 하는 동안 보이는 말("초대를 보내는 중"). 카드의 상태 줄과 캐릭터 아래 꼬리표에 쓴다
    long: Long | None = None     # 오래 걸리는 일이면 적는다. 적지 않은 일은 몇 초 만에 끝나는 일로 본다
    note: Callable[[], str | None] | None = None   # 확인 카드 아래에 붙는 한마디(예: 데모 캘린더라 메일은 안 나감)
    rows: Callable[[dict[str, Any]], list[list[str]]] | None = None
    # 확인 카드를 만들기 전에 서버가 인자를 확인하고 채운다(예: 크레딧과 잔액처럼 모델이 정하면 안 되는 값).
    # 여기서 Refused 를 내면 확인 카드 없이 그 이유를 모델에게 돌려준다(재료를 못 찾음, 잔액 부족).
    prepare: Callable[["Ctx", dict[str, Any]], dict[str, Any]] | None = None
    ask_fn: Callable[[dict[str, Any]], str] | None = None      # 인자에 따라 달라지는 질문("450크레딧으로 만들까요?")
    labels: tuple[str, str] | None = None                      # 확인 카드의 버튼 글자 (거절, 승인). 없으면 '거절', '승인'
    brief: Callable[[dict[str, Any]], str] | None = None       # 확인 카드를 띄운 뒤 모델에게 알려 줄 것(서버가 무엇을 채웠는지)
    note_fn: Callable[[dict[str, Any]], str | None] | None = None   # 인자에 따라 달라지는 한마디(예: 문항 수에 따라 걸리는 시간)
    form: Callable[[dict[str, Any]], dict | None] | None = None     # 확인 카드 안에서 값을 고치는 칸에 쓸 것(예: 동형모의고사의 유형별 문항 수)
    above: Callable[[dict[str, Any]], dict | None] | None = None    # 확인 카드 위에 붙는 안내 카드(예: 크레딧이 모자라 줄인 구성일 때의 부족 안내와 충전)
    # 확인 카드에서 펼쳐 볼 것이 있을 때(예: 자료함에 넣을 지문 전체). detail 은 카드에 싣는 표시(버튼 글자, 읽어 온 곳)이고,
    # 내용은 카드에 싣지 않고 선생님이 펼칠 때 detail_body 로 따로 만든다(/api/approvals/{id}/detail).
    detail: Callable[[dict[str, Any]], dict | None] | None = None
    detail_body: Callable[[dict[str, Any]], Any] | None = None
    # 모델에게 내놓지 않는 도구. 앱의 코드만 확인 카드를 만들 수 있고(인자를 모델이 짓지 못한다), 실행은 여느 도구처럼 승인 버튼으로만 한다.
    internal: bool = False
    # 읽는 도구(그 결과를 봐야 다음 일을 할 수 있다). 확인 카드로 승인받아 실행됐으면 그 결과로 대화를 이어 간다(app/followup.py).
    resume: bool = False
    # 어떤 계정에서만 쓰는 도구(예: 맥을 연결한 계정의 mac_*). 없으면 모두에게 있다. False 인 계정에는 모델에게도 화면에도 내놓지 않고, 불러도 없는 도구로 답한다.
    available: Callable[[], bool] | None = None
    # 결과가 믿지 않는 내용일 때 그것이 어디서 왔는지. "mac" 은 선생님의 맥에서 읽은 것이다(mark_tainted).
    taint_source: str = "outside"

    def offered(self) -> bool:
        return self.available is None or bool(self.available())

    def definition_hash(self) -> str:
        blob = json.dumps([self.name, self.version, self.description, self.parameters], ensure_ascii=False, sort_keys=True)
        return hashlib.sha256(blob.encode()).hexdigest()[:12]

    def openai_tool(self) -> dict[str, Any]:
        return {"type": "function", "name": self.name, "description": self.description,
                "parameters": self.parameters, "strict": False}


class Refused(Exception):
    """도구가 요청을 받아들이지 못했다. 메시지는 모델이 사용자에게 원인과 다음에 할 일을 말하는 데 쓴다."""

    def __init__(self, message: str, **extra: Any) -> None:
        super().__init__(message)
        self.extra = extra


class Routed(Exception):
    """prepare 가 이 부탁은 다른 도구가 할 일이라고 가렸다. 게이트웨이가 그 도구를 이어서 부른다.
    순서가 정해진 갈림을 모델에게 한 걸음 더 시키지 않으려는 것이다(예: 자료함에 넣고 만들려던 지문이 이미 뚝딱에 있으면 바로 만들기 확인 카드).
    note 는 모델에게 왜 다른 카드가 떴는지 알려 주는 한 줄이다."""

    def __init__(self, name: str, args: dict[str, Any], note: str = "") -> None:
        super().__init__(note or name)
        self.tool, self.tool_args, self.note = name, args, note      # Exception 의 args 와 겹치지 않는 이름


REGISTRY: dict[str, ToolSpec] = {}


def register(spec: ToolSpec) -> ToolSpec:
    REGISTRY[spec.name] = spec
    return spec


def effective_tier(spec: ToolSpec, tainted: bool, ctx: "Ctx | None" = None, args: dict | None = None) -> str:
    tier = spec.tier
    if spec.tier_fn is not None and ctx is not None:
        tier = spec.tier_fn(ctx, args or {})
    # 웹 내용을 읽은 대화: 기억·캐릭터 쓰기(T1)는 승인으로, 남에게 닿는 행동(T2)은 한 단계 위로.
    # 내 캘린더·메모처럼 눈에 보이고 되돌릴 수 있는 쓰기는 그대로 둔다.
    if tainted and ((spec.taint_sensitive and tier == "T1") or (spec.side_effect and tier == "T2")):
        return TIERS[TIERS.index(tier) + 1]
    return tier


def _hash_args(args: dict) -> str:
    return hashlib.sha256(json.dumps(args, ensure_ascii=False, sort_keys=True).encode()).hexdigest()[:16]


def audit(spec_name: str, version: str, tier: str, args: dict, outcome: str, ctx: Ctx,
          approval_id: int | None = None, detail: dict | None = None) -> None:
    if spec_name.startswith("calendar_"):      # 어느 캘린더로 한 일인지 남긴다. 맥 앱의 '이 맥에서 한 일'이 맥 캘린더로 한 것만 고른다(main.mac_status)
        from .calendar import local_table

        if local_table() == "device_calendar_events":
            detail = {**(detail or {}), "calendar": "mac"}
    db.q(
        """insert into audit_log (user_id, thread_id, tool, tool_version, tier, args_hash, outcome, approval_id, tainted, detail)
           values (:u,:t,:tool,:v,:tier,:h,:o,:a,:tn,cast(:d as jsonb))""",
        u=db.uid(), t=ctx.thread_id, tool=spec_name, v=version, tier=tier, h=_hash_args(args),
        o=outcome, a=approval_id, tn=ctx.tainted, d=detail or {},
    )


def run_once(step_key: str, tool: str, fn: Callable[[], dict[str, Any]]) -> dict[str, Any]:
    """부작용을 한 번만 실행한다. 이미 끝났으면 저장된 결과를 돌려준다.
    시작은 했는데 결과를 모르면 다시 하지 않고 '확인 필요'를 돌려준다."""
    row = db.one(
        """insert into side_effect_ledger (step_key, tool, status) values (:k,:t,'started')
           on conflict (step_key) do nothing returning id""",
        k=step_key, t=tool,
    )
    if row is None:
        ex = db.one("select status, result from side_effect_ledger where step_key=:k", k=step_key)
        if ex and ex["status"] == "done":
            return {**(ex["result"] or {}), "deduplicated": True}
        if ex and ex["status"] == "failed":
            db.q("update side_effect_ledger set status='started', updated_at=now() where step_key=:k", k=step_key)
        else:
            return {"status": "uncertain",
                    "message": "이 작업은 이미 시작됐지만 결과를 확인하지 못했어요. 중복을 막으려고 다시 실행하지 않았어요."}
    try:
        res = fn()
    except Exception as e:  # noqa: BLE001
        db.q("update side_effect_ledger set status='failed', result=cast(:r as jsonb), updated_at=now() where step_key=:k",
             k=step_key, r={"error": str(e)})
        raise
    db.q("update side_effect_ledger set status='done', result=cast(:r as jsonb), updated_at=now() where step_key=:k",
         k=step_key, r=res)
    return res


def mark_tainted(thread_id: int | None, source: str = "outside") -> None:
    """이 대화에 믿지 않는 내용이 들어왔다고 표시한다. source 가 "mac" 이면 선생님의 맥에서 읽은 것이다(파일, 메모, 일정).
    맥에서 읽은 것만으로 표시된 대화는 따로 적어 둔다(tainted_by_mac_only). 바깥 내용(웹, 보낸 자료)이 들어오면 그 표시는 풀린다."""
    if not thread_id:
        return
    if source == "mac":
        db.q("update threads set tainted_by_mac_only = (not tainted or tainted_by_mac_only), tainted=true where id=:i and user_id=:u", i=thread_id, u=db.uid())
    else:
        db.q("update threads set tainted=true, tainted_by_mac_only=false where id=:i and user_id=:u", i=thread_id, u=db.uid())


def outside_tainted(ctx: "Ctx") -> bool:
    """바깥 내용(웹에서 읽은 것, 선생님이 채팅에 보낸 자료)이 들어온 대화인가. 맥에서 읽은 것만으로 표시된 대화는 아니다."""
    row = db.one("select tainted, tainted_by_mac_only from threads where id=:i", i=ctx.thread_id) if ctx.thread_id else None
    if row and row["tainted"]:
        return not row["tainted_by_mac_only"]
    return ctx.tainted


def _failed(name: str, out: dict[str, Any], shown: str | None = None) -> tuple[dict[str, Any], dict[str, Any]]:
    """도구가 하지 못했을 때의 (모델에게 줄 결과, 화면 이벤트).
    out["message"] 는 모델에게 주는 안내다(원인, 다음에 할 일, 도구와 인자의 이름, 오류 글). 화면의 도구 줄에는 싣지 않는다.
    화면에는 도구가 선생님께 보일 말로 따로 적어 준 한 줄(shown: ui_summary 나 user_message)만 나간다. 없으면 '잘 안 됐어요'만 보이고, 까닭은 답이 말한다."""
    return out, {"type": "tool", "name": name, "status": "error", "summary": (shown or "").strip()}


def call(ctx: Ctx, name: str, args: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any]]:
    """모델이 부른 도구를 실행한다. (모델에게 줄 결과, 화면 이벤트) 를 돌려준다."""
    spec = REGISTRY.get(name)
    if spec is None or spec.internal or not spec.offered():
        return _failed(name, {"status": "error", "message": f"'{name}' 라는 도구는 없어요. 도구 목록에 있는 이름만 쓰세요."})
    missing = [k for k in spec.parameters.get("required", []) if k not in args]
    if missing:
        audit(spec.name, spec.version, spec.tier, args, "invalid_args", ctx)
        return _failed(name, {"status": "error", "message": f"필수 인자가 빠졌어요: {', '.join(missing)}. 다시 호출하세요."})

    if spec.prepare is not None:
        try:
            args = spec.prepare(ctx, args)
        except Routed as e:
            audit(spec.name, spec.version, spec.tier, args, "routed", ctx, detail={"to": e.tool})
            out, ev = call(ctx, e.tool, e.tool_args)
            return ({**out, "routed": e.note} if e.note else out), ev
        except Refused as e:
            audit(spec.name, spec.version, spec.tier, args, "refused", ctx, detail={"reason": str(e)[:200]})
            # 거절의 글은 모델에게 주는 안내라서 화면에 보이지 않는다. 화면에는 따로 준 한 줄(ui_summary)만 보인다(_failed).
            # 못 한 것이 아니라 선생님께 여쭤볼 것이 남은 경우(ui_asks)는 실패로 그리지 않는다.
            # 거절과 함께 선생님이 바로 누를 수 있는 것(예: 크레딧 충전)이 있으면 카드로 싣는다(ui_card). 화면에만 쓰는 값은 모델에게 가지 않는다.
            extra = {k: v for k, v in e.extra.items() if k not in ("ui_summary", "ui_asks", "ui_card")}
            shown = e.extra.get("ui_summary")
            out, ev = _failed(name, {"status": "error", "message": str(e), **extra}, shown)
            if shown and e.extra.get("ui_asks"):
                ev["status"] = "asked"
            if e.extra.get("ui_card"):
                ev["card"] = e.extra["ui_card"]
            return out, ev
        except Exception as e:  # noqa: BLE001
            audit(spec.name, spec.version, spec.tier, args, "error", ctx, detail={"error": str(e)[:200]})
            traceback.print_exc()
            return _failed(name, {"status": "error", "message": f"요청을 확인하지 못했어요: {e}"})
    try:
        tier = effective_tier(spec, ctx.tainted, ctx, args)
    except Exception as e:  # noqa: BLE001
        return _failed(name, {"status": "error", "message": f"요청을 확인하지 못했어요: {e}"})
    if tier in ("T2", "T3"):
        appr = create_approval(ctx, spec, args, tier)
        audit(spec.name, spec.version, tier, args, "approval_required", ctx, approval_id=appr["id"])
        msg = ("확인 카드를 띄웠다. 사용자가 카드의 버튼을 눌러야 실행된다. "
               "아직 실행되지 않았으니 실행했다고 말하지 않는다. 카드에 내용이 다 보이니, 무엇을 준비했는지와 "
               "아래에서 확인해 주면 바로 하겠다는 말을 한 문장으로 한다(예: '토요일 19시 초대 준비했어요. 아래에서 확인해 주시면 바로 보낼게요.').")
        if spec.resume:      # 읽는 도구다. 승인하면 앱이 그 결과를 들고 이 대화를 이어 가게 한다(app/followup.py)
            msg = ("확인 카드를 띄웠다. 아직 읽지 않았으니 읽었다고 말하지 않는다. 선생님이 카드에서 승인하면 앱이 읽어 온 결과를 넘겨주고, 그때 하던 일을 이어서 하게 된다. "
                   "그러니 지금은 무엇을 열어 보려는지와 아래에서 확인해 주시면 이어서 하겠다는 말을 한 문장으로만 한다(예: '강연 원문을 받아 오려고 해요. 아래에서 확인해 주시면 이어서 만들게요.'). "
                   "같은 일을 다른 도구로 돌려서 하지 않는다.")
        if ctx.tainted and tier != spec.tier:
            msg += " 이 대화는 외부(웹) 내용을 읽었기 때문에 이 행동은 사용자 확인이 필요하다."
        out = {"status": "approval_required", "approval_id": appr["id"], "message": msg}
        if spec.brief is not None:
            try:
                out["prepared"] = spec.brief(args)
            except Exception:  # noqa: BLE001
                pass
        return out, {"type": "approval", "name": name, "approval": appr}

    try:
        if spec.side_effect:
            res = run_once(f"thread:{ctx.thread_id}:call:{ctx.call_id}", spec.name, lambda: spec.handler(ctx, args))
        else:
            res = spec.handler(ctx, args)
    except Exception as e:  # noqa: BLE001
        audit(spec.name, spec.version, tier, args, "error", ctx, detail={"error": str(e)})
        traceback.print_exc()
        return _failed(name, {"status": "error", "message": f"도구 실행 중 오류: {e}"})

    # 결과에 신뢰할 수 없는 외부 내용이 실렸다: 늘 그런 도구(웹 읽기)이거나, 이번 결과가 그렇다고 알렸다(지난 구간에서 웹을 읽고 한 말을 찾아온 경우)
    if name == "note_save" and res.get("status") == "ok" and res.get("deduplicated"):
        # A cached receipt cannot reopen a note that was forgotten or deleted since the write.
        if not db.one("select id from notes where id=:i and user_id=:u and not context_hidden",
                      i=res.get("note_id"), u=db.uid()):
            res = {"status": "error", "message": "그 메모를 찾지 못했어요.", "ui_summary": "그 메모를 찾지 못했어요"}
    taints = res.pop("taints", False)
    if spec.untrusted_output or taints:
        mark_tainted(ctx.thread_id, "mac" if taints == "mac" or (spec.untrusted_output and spec.taint_source == "mac") else "outside")
        ctx.tainted = True
    if res.get("status") == "error":      # 도구가 스스로 못 했다고 답했다(예: 뚝딱 로그인 만료). 화면에도 한 것처럼 보이지 않게 한다
        audit(spec.name, spec.version, tier, args, "error", ctx, detail={"error": str(res.get("message") or "")[:200]})
        out = {k: v for k, v in res.items() if k not in ("ui_summary", "ui_card", "ui_steps")}
        return _failed(name, out, res.get("ui_summary") or res.get("user_message"))
    audit(spec.name, spec.version, tier, args, "ok", ctx, detail={"url": args["url"]} if "url" in args else None)
    ui = {"type": "tool", "name": name, "status": "ok", "tier": tier,
          "summary": res.get("ui_summary") or spec.preview(args), "undo": res.get("undo"), "card": res.get("ui_card")}
    if res.get("ui_steps"):
        ui["steps"] = res["ui_steps"]
    model_out = {k: v for k, v in res.items() if k not in ("ui_summary", "ui_card", "ui_steps")}
    return model_out, ui


# ---------------------------------------------------------------------------
# 승인
# ---------------------------------------------------------------------------

def create_approval(ctx: Ctx, spec: ToolSpec, args: dict, tier: str, ttl: timedelta | None = None) -> dict[str, Any]:
    row = db.one(
        """insert into approvals (user_id, thread_id, tool, tool_version, args, tier, preview, tainted, expires_at)
           values (:u,:t,:tool,:v,cast(:a as jsonb),:tier,:p,:tn,:exp) returning *""",
        u=db.uid(), t=ctx.thread_id, tool=spec.name, v=spec.version, a=args, tier=tier,
        p=spec.preview(args), tn=ctx.tainted, exp=db.now() + (ttl or APPROVAL_TTL),
    )
    db.notify("approval", _ask(spec, args), row["preview"], {"approval_id": row["id"], "thread_id": ctx.thread_id})
    return approval_view(row)


def _ask(spec: ToolSpec | None, args: dict) -> str:
    if spec and spec.ask_fn:
        try:
            return spec.ask_fn(args)
        except Exception:  # noqa: BLE001
            pass
    return spec.ask if spec and spec.ask else "이대로 진행할까요?"


def _running_for(row: dict) -> timedelta | None:
    """실행 중인 승인이 돌기 시작한 지 얼마나 됐는가. 실행 중이 아니거나 표시할 때가 지났으면 None."""
    at = row.get("decided_at")
    if row.get("status") != "executing" or not at:
        return None
    if isinstance(at, str):
        at = datetime.fromisoformat(at)
    age = datetime.now(timezone.utc) - at      # decided_at 은 DB 의 실제 시각이다(데모 시계와 상관없다)
    return age if age < RUNNING_SHOWN else None


def start_speech(spec: ToolSpec) -> str | None:
    """오래 걸리는 일을 승인받아 시작할 때 뚝딱이 건네는 한마디. 약속하는 말로 써서, 일이 끝난 뒤 대화에 남아 있어도 틀린 말이 되지 않는다."""
    if not spec.long:
        return None
    return f"네, {spec.long.will}. {spec.long.takes}. 그동안 다른 것을 부탁하셔도 돼요. 다 되면 여기서 알려 드릴게요."


def running_approvals() -> list[dict]:
    """지금 실행 중인 승인(대화 비서의 맥락에 싣는다). 무엇을 하는 중인지와, 오래 걸리는 일이면 얼마나 걸리는지.
    웹이나 보낸 자료를 읽은 이야기에서 나온 승인은 what 을 비운다: 미리보기에 그 글에서 온 말(단추 이름, 주소, 시킨 일)이 들어 있을 수 있고,
    이 목록은 그 이야기와 상관없는 새 이야기의 지시문에도 실리기 때문이다. 그때는 도구에 적어 둔 말(doing)만 싣는다."""
    out = []
    for row in db.q("select * from approvals where user_id=:u and status='executing' order by id desc limit 5", u=db.uid()):
        spec = REGISTRY.get(row["tool"])
        if _running_for(row) is None:
            continue
        out.append({"id": row["id"], "what": None if row["tainted"] else row["preview"], "doing": spec.doing if spec and spec.doing else "하는 중",
                    "takes": spec.long.takes if spec and spec.long else None})
    return out


def approval_view(row: dict) -> dict[str, Any]:
    spec = REGISTRY.get(row["tool"])
    age, at = _running_for(row), row.get("decided_at")
    rows: list[list[str]] = []
    if spec and spec.rows:
        try:
            rows = [[k, str(v)] for k, v in spec.rows(row["args"]) if v]
        except Exception:  # noqa: BLE001
            rows = []
    note, form, above, detail = (spec.note() if spec and spec.note else None), None, None, None
    try:
        if spec and spec.note_fn:
            note = spec.note_fn(row["args"])
        if spec and spec.form and row["status"] == "pending":
            form = spec.form(row["args"])
        if spec and spec.above:
            above = spec.above(row["args"])
        if spec and spec.detail and row["status"] == "pending":      # 아직 누르지 않은 카드에서만 펼쳐 본다
            detail = spec.detail(row["args"])
    except Exception:  # noqa: BLE001
        pass
    return {
        "id": row["id"], "tool": row["tool"], "tier": row["tier"], "tier_label": TIER_LABEL[row["tier"]],
        "title": _ask(spec, row["args"]), "rows": rows, "form": form, "above": above, "detail": detail,
        "labels": list(spec.labels) if spec and spec.labels else None,
        "done_text": (spec.done if spec and spec.done else "승인하신 일을 끝냈어요"),
        # 실행 중일 때 화면이 보일 것. doing: 하는 중이라는 말. long: 오래 걸리는 일이면 걸리는 시간과 하는 일.
        # running: 지금 돌고 있다. slow: 진행 줄과 꼬리표를 붙일 만큼 걸리는 일이다(오래 걸린다고 적어 뒀거나, 적지 않았는데 몇 초를 넘겼다).
        "doing": spec.doing if spec else None,
        "long": {"takes": spec.long.takes, "detail": spec.long.detail} if spec and spec.long else None,
        "started_at": (at if isinstance(at, str) else at.isoformat()) if age is not None else None,      # 돌기 시작한 때. 꼬리표가 먼저 시작한 일을 적는 데 쓴다
        "running": age is not None, "slow": age is not None and bool((spec and spec.long) or age > SLOW_AFTER),
        "note": note,
        "preview": row["preview"], "tainted": row["tainted"], "status": row["status"],
        "expires_at": row["expires_at"].isoformat(), "thread_id": row["thread_id"],
        "result": row.get("result"),
    }


def expire_approvals() -> int:
    rows = db.q("update approvals set status='expired', decided_at=now() where user_id=:u and status='pending' and expires_at < :n returning id",
                n=db.now(), u=db.uid())
    return len(rows)


def claim_approval(approval_id: int) -> dict | None:
    """pending 이고 만료되지 않은 승인만 executing 으로 바꾼다. 한 번만 성공한다."""
    return db.one(
        """update approvals set status='executing', decided_at=now()
           where id=:i and user_id=:u and status='pending' and expires_at >= :n returning *""",
        i=approval_id, n=db.now(), u=db.uid(),
    )


def execute_approved(row: dict) -> dict[str, Any]:
    spec = REGISTRY[row["tool"]]
    ctx = Ctx(thread_id=row["thread_id"], tainted=row["tainted"], call_id=f"approval-{row['id']}")
    try:
        res = run_once(f"approval:{row['id']}", spec.name, lambda: spec.handler(ctx, row["args"]))
        status = "failed" if res.get("status") in ("uncertain", "error") else "done"      # 도구가 못 했다고 답했으면 승인 카드와 감사 기록에도 실패로 남긴다
    except Exception as e:  # noqa: BLE001
        res, status = {"status": "error", "message": str(e)}, "failed"
    db.q("update approvals set status=:s, result=cast(:r as jsonb) where id=:i", s=status, r=res, i=row["id"])
    audit(spec.name, spec.version, row["tier"], row["args"], f"approved_{status}", ctx, approval_id=row["id"])
    return res


def reject_approval(approval_id: int) -> bool:
    rows = db.q("update approvals set status='rejected', decided_at=now() where id=:i and user_id=:u and status='pending' returning id",
                i=approval_id, u=db.uid())
    if rows:
        row = db.one("select * from approvals where id=:i", i=approval_id)
        spec = REGISTRY.get(row["tool"])
        audit(row["tool"], spec.version if spec else "?", row["tier"], row["args"], "rejected",
              Ctx(thread_id=row["thread_id"], tainted=row["tainted"]), approval_id=approval_id)
    return bool(rows)
