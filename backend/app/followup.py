"""확인 카드로 승인받은 '읽는 도구'가 끝난 뒤, 그 결과로 대화를 이어 간다.

왜 있는가
- 읽는 도구(주소의 글 받기, 페이지 읽기, 웹에서 해 보기)는 그 결과를 봐야 다음 일을 할 수 있다. 웹 내용을 읽은 대화에서는 이 도구들이
  확인 카드를 거친다(app/gateway.py). 예전에는 승인한 뒤 결과만 알림으로 남고 대화 모델이 다시 돌지 않아서, 비서가 "확인해 주시면 이어서
  준비할게요"라고 해 놓고 대화가 거기서 끊겼다(2026-12-04, 찾아 드린 강연으로 변형문제를 만들던 대화).
- 무엇을 이어 갈지는 대화 모델이 정한다(앞선 대화를 가진 쪽이다). 여기서는 그 턴을 돌리고, 도는 동안임을 대화에 표시해 둔다.

표시는 승인 결과 알림(messages.meta.followup)에 둔다: running → done 또는 failed. 서버가 여러 대여도 같은 것을 본다.
화면은 running 인 동안 '쓰는 중'을 보여 주고, 선생님이 그 사이에 새로 말을 걸면 그 턴은 이 턴이 끝나기를 잠깐 기다린다(app/agent.py 의 run_turn).
"""

from __future__ import annotations

import logging
import threading
import time
from datetime import timedelta

from . import db, gateway

log = logging.getLogger("uvicorn.error")
STALE_SEC = 180      # 이보다 오래된 running 표시는 서버가 도중에 멈춘 것으로 본다
_LOCKS: dict[int, threading.Lock] = {}      # 이야기마다 하나. 한 답에서 뜬 카드 둘을 모두 승인하면 이어 가는 턴이 둘 생긴다
_LOCKS_GUARD = threading.Lock()


def _turn_lock(thread_id: int) -> threading.Lock:
    with _LOCKS_GUARD:
        return _LOCKS.setdefault(thread_id, threading.Lock())


def wanted(row: dict, res: dict) -> bool:
    """이 승인의 결과로 대화를 이어 가야 하는가: 읽는 도구이고, 읽어 온 것이 있을 때다."""
    spec = gateway.REGISTRY.get(row["tool"])
    return bool(spec and spec.resume and row.get("thread_id") and res.get("status") == "ok" and (row["tool"] != "web_agent" or res.get("for_model")))


def _mark(thread_id: int, approval_id: int, state: str) -> None:
    db.q("""update messages set meta = jsonb_set(coalesce(meta,'{}'), '{followup}', cast(:s as jsonb))
            where thread_id=:t and role='event' and meta->>'kind'='approval_done' and (meta->>'approval_id')::int = :a""",
         s=db.jsonb(state), t=thread_id, a=approval_id)


def busy(thread_id: int | None = None) -> bool:
    """이어 가는 턴이 돌고 있는가(thread_id 를 주면 그 이야기에서)."""
    row = db.one("""select 1 as x from messages m join threads t on t.id = m.thread_id
                    where t.user_id=:u and m.role='event' and m.meta->>'followup'='running' and m.created_at > :since
                      and (cast(:t as bigint) is null or m.thread_id = :t) limit 1""",
                 u=db.uid(), t=thread_id, since=db.now() - timedelta(seconds=STALE_SEC))
    return bool(row)


def wait(thread_id: int, timeout: float = 90.0) -> None:
    """이 이야기에서 이어 가는 턴이 돌고 있으면 끝날 때까지 잠깐 기다린다. 두 답이 서로를 못 본 채 엇갈리지 않게 한다."""
    end = time.monotonic() + timeout
    while time.monotonic() < end and busy(thread_id):
        time.sleep(0.5)


def _done(thread_id: int, approval_id: int) -> bool:
    return bool(db.one("select 1 as x from messages where thread_id=:t and role='assistant' and (meta->>'followup')::int = :a limit 1", t=thread_id, a=approval_id))


def start(row: dict, res: dict) -> bool:
    """이어 가는 턴을 따로 스레드에서 돌린다. 시작했으면 True.

    승인된 일은 워크플로의 단계 안에서 실행되는데(app/workflows.py), 대화의 한 턴은 그 안에서 돌릴 수 없다. 턴이 끝나면 기억 정리와 링크 미리보기를,
    도구에 따라서는 조사 작업을 새 워크플로로 시작하는데, 단계 안에서는 워크플로를 시작할 수 없기 때문이다. 그래서 '쓰는 중' 표시만 여기서 켜고 턴은 밖에서 돈다.
    서버가 도중에 내려가면 이 턴은 다시 돌지 않는다. 읽어 온 결과와 승인 알림은 대화에 남아 있으니 선생님이 한마디 하면 이어진다."""
    thread_id, approval_id, user = int(row["thread_id"]), int(row["id"]), db.uid()
    if _done(thread_id, approval_id):
        return False
    _mark(thread_id, approval_id, "running")

    def work() -> None:
        try:
            with db.acting_as(user):
                run(row, res)
        except Exception:  # noqa: BLE001  (이어 가지 못해도 읽어 온 결과와 승인 알림은 대화에 남아 있다)
            log.exception("follow-up after approval %s failed", approval_id)

    threading.Thread(target=work, name=f"followup-{approval_id}", daemon=True).start()      # 새 스레드는 워크플로의 문맥을 물려받지 않는다
    return True


def run(row: dict, res: dict) -> bool:
    """승인받아 실행한 읽는 도구의 결과로 한 턴을 돈다. 이미 이어 간 승인은 다시 하지 않는다. 답을 남겼으면 True."""
    from . import agent

    thread_id, approval_id = int(row["thread_id"]), int(row["id"])
    if _done(thread_id, approval_id):
        return False
    result = res.get("for_model") or res
    _mark(thread_id, approval_id, "running")
    ok = False
    try:
        # 같은 이야기의 이어 가는 턴은 한 번에 하나만 돈다(같은 서버 안에서). 뒤의 턴은 앞의 턴이 남긴 답을 보고 시작한다.
        with _turn_lock(thread_id):
            for ev in agent.continue_after_approval(thread_id, approval_id, row["tool"], row["args"], result):
                if ev.get("type") == "error":
                    log.warning("follow-up after approval %s: %s", approval_id, ev.get("message"))
                ok = ok or ev.get("type") == "done"
    finally:
        _mark(thread_id, approval_id, "done" if ok else "failed")
    return ok
