"""기억: 구조, 맥락 주입, 즉시 쓰기, 백그라운드 추출.

기억 한 줄은 종류(kind)와 덧붙는 칸(meta)을 가진다.
- profile     사용자 자신의 오래가는 사실 (이름, 직업, 사는 곳)
- person      주변 사람에 대한 사실. meta.person = 이름
- preference  반복해서 적용될 선호
- fact        지금의 상황·고민
- goal        장기 목표. meta.status = open | done
- todo        마감 있는 할 일. meta.due = YYYY-MM-DD, meta.status
- episode     하기로 했거나 겪은 일. meta.follow_up_on = 안부를 물을 만한 날

규칙
- 즉시 쓰기는 사용자가 분명히 기억을 부탁했을 때만(도구).
- 백그라운드 추출은 매 턴 뒤와 대화를 마칠 때 돈다. 사용자가 직접 한 말에서만 뽑는다.
  웹 내용을 읽은 대화에서는 비서의 말(웹 내용이 섞였을 수 있음)을 추출 재료에서 뺀다.
- 추출은 추가·무효화·완료 표시만 한다. 내용을 덮어쓰지 않는다.
- 사용자가 잊으라고 한 것은 실제로 지우고, 다시 뽑지 않는다.
"""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any

from . import db
from .config import settings
from .llm import get_llm

KINDS = ("profile", "person", "preference", "fact", "goal", "todo", "episode")
KIND_LABEL = {"profile": "프로필", "person": "사람", "preference": "선호", "fact": "상황", "goal": "목표",
              "todo": "할 일", "episode": "있었던 일"}
CONTEXT_CHAR_BUDGET = 4500


def enabled() -> bool:
    row = db.one("select memory_enabled from settings where user_id=:u", u=db.uid())
    return bool(row and row["memory_enabled"])


def active() -> list[dict[str, Any]]:
    return db.q(
        """select id, kind, scope, content, meta, provenance, confidence, created_at, last_used_at
           from memories m where user_id=:u and invalidated_at is null
             and not exists (select 1 from threads t where m.provenance='inferred'
                             and t.id=m.source_thread_id and t.user_id=m.user_id and t.closed)
             and not exists (
                 select 1 from jsonb_path_query(m.meta, '$.source_note_ids[*]') as source(id)
                 where not exists (select 1 from notes n where n.id=cast(source.id as bigint)
                                   and n.user_id=m.user_id and not n.context_hidden))
           order by id""",
        u=db.uid(),
    )


def _d(value: str | None) -> date | None:
    try:
        return date.fromisoformat(value[:10]) if value else None
    except ValueError:
        return None


def day_label(d: date, today: date) -> str:
    diff = (d - today).days
    rel = {0: "오늘", 1: "내일", 2: "모레", -1: "어제"}.get(diff) or (f"{diff}일 뒤" if diff > 0 else f"{-diff}일 전")
    return f"{d.month}/{d.day}({db.WEEKDAYS[d.weekday()]}), {rel}"


def context_block() -> tuple[str, list[int]]:
    """프롬프트에 넣을 기억. 종류별로 묶고, 할 일은 마감순, 되물어 볼 일은 따로 뽑는다."""
    if not enabled():
        return "(사용자가 기억 기능을 꺼 두었다. 기억을 쓰거나 저장하지 않는다.)", []
    today = db.now_kst().date()
    from . import steward

    everything = active()
    start = steward.context_note()      # 뚝딱 기록이 거의 없는 선생님이면, 무엇부터 권하면 되는지 한 줄
    if not everything:
        return "(아직 기억이 없다. 대화하며 알아 간다.)" + (f"\n\n## 뚝딱 사용 습관\n{start}" if start else ""), []
    # 뚝딱 담당이 사용 기록에서 정리한 줄은 따로 한 칸에 모은다. 대화에서 알게 된 기억과 섞지 않고, 그 칸의 길이도 따로 정해져 있다.
    rows = [m for m in everything if m["provenance"] != "usage"]
    ids: list[int] = []
    sections: list[str] = []

    def line(m: dict, extra: str = "") -> str:
        ids.append(m["id"])
        return f"- [mem:{m['id']}] {m['content']}{extra}"

    def section(title: str, lines: list[str]) -> None:
        if lines:
            sections.append(f"## {title}\n" + "\n".join(lines))

    def by(kind: str) -> list[dict]:
        return [m for m in rows if m["kind"] == kind]

    section("사용자에 대해", [line(m) for m in by("profile")])
    people: dict[str, list[dict]] = {}
    for m in by("person"):
        people.setdefault((m["meta"] or {}).get("person") or "주변 사람", []).append(m)
    plines = []
    for name, ms in people.items():
        ids.extend(m["id"] for m in ms)
        plines.append(f"- {name}: " + "; ".join(f"{m['content']} [mem:{m['id']}]" for m in ms))
    section("주변 사람", plines)
    section("선호", [line(m) for m in by("preference")])
    section("지금의 상황·고민", [line(m) for m in by("fact")])
    section("목표", [line(m, " (달성)" if (m["meta"] or {}).get("status") == "done" else "") for m in by("goal")])

    todos = by("todo")
    open_todos = sorted((m for m in todos if (m["meta"] or {}).get("status") != "done"),
                        key=lambda m: _d((m["meta"] or {}).get("due")) or date.max)
    done_recent = [m for m in todos if (m["meta"] or {}).get("status") == "done"
                   and (_d((m["meta"] or {}).get("done_on")) or today) >= today - timedelta(days=7)]
    section("할 일 (아직 안 끝난 것, 마감순)",
            [line(m, f" — 마감 {day_label(_d(m['meta']['due']), today)}" if _d((m["meta"] or {}).get("due")) else "")
             for m in open_todos])
    section("최근에 끝낸 할 일 (남은 일로 말하지 않는다)", [line(m, " — 완료") for m in done_recent])

    episodes = sorted(by("episode"), key=lambda m: m["created_at"], reverse=True)[:10]
    section("있었던 일·하기로 한 일", [line(m, f" ({m['created_at'].astimezone(db.KST):%m/%d}에 들음)") for m in episodes])

    upcoming = sorted((m for m in rows if _d((m["meta"] or {}).get("event_on")) and today <= _d(m["meta"]["event_on"]) <= today + timedelta(days=10)),
                      key=lambda m: _d(m["meta"]["event_on"]))
    section("다가오는 일 (기억 속 날짜, 열흘 안)", [f"- [mem:{m['id']}] {m['content']} — {day_label(_d(m['meta']['event_on']), today)}" for m in upcoming])

    due_follow = [m for m in rows if (m["meta"] or {}).get("follow_up_on") and not (m["meta"] or {}).get("followed_up")
                  and (_d(m["meta"]["follow_up_on"]) or date.max) <= today]
    if due_follow:
        sections.append("## 되물어 볼 일 (아직 안부를 묻지 않았다)\n"
                        + "\n".join(f"- [mem:{m['id']}] {m['content']}" for m in due_follow[:3]))
    usage = steward.context_lines()
    habits = f"## 뚝딱 사용 습관\n{start}" if start else ""
    if usage:
        ids.extend(i for i, _ in usage)
        habits = ("## 뚝딱 사용 습관 (뚝딱 담당이 사용 기록에서 정리한 것. 선생님이 대화에서 다르게 말하면 선생님의 말을 따른다)\n"
                  + "\n".join(f"- [mem:{i}] {text}" for i, text in usage))
    body = "\n\n".join(sections)[:CONTEXT_CHAR_BUDGET - len(habits)]
    return "\n\n".join(x for x in (body, habits) if x) or "(아직 기억이 없다. 대화하며 알아 간다.)", ids


def _bigrams(text: str) -> set[str]:
    t = "".join(ch for ch in text if ch.isalnum())
    return {t[i:i + 2] for i in range(len(t) - 1)}


def similar(a: str, b: str) -> float:
    """글자 두 개씩 묶어 견준 겹침 정도(0~1). 같은 뜻을 조금 다르게 쓴 중복을 거른다."""
    x, y = _bigrams(a), _bigrams(b)
    return len(x & y) / len(x | y) if x and y else 0.0


def remember(content: str, kind: str, provenance: str, thread_id: int | None, confidence: float = 1.0,
             person: str | None = None, due: str | None = None, follow_up_on: str | None = None,
             event_on: str | None = None, *, source_note_ids: set[int] | None = None) -> dict:
    kind = kind if kind in KINDS else "fact"
    content = content.strip()
    for m in active():
        # 같은 문장이거나, 추출이 같은 뜻을 조금 다르게 다시 쓴 경우 새로 만들지 않는다.
        if m["content"] == content or (provenance == "inferred" and m["kind"] == kind and similar(m["content"], content) >= 0.6):
            return {"id": m["id"], "kind": m["kind"], "content": m["content"], "provenance": m["provenance"]}
    meta: dict[str, Any] = {}
    if source_note_ids:
        meta["source_note_ids"] = sorted(source_note_ids)
    if _d(event_on):
        meta["event_on"] = event_on[:10]
    if person:
        meta["person"] = person.strip()
    if _d(due):
        meta["due"] = due[:10]
    if _d(follow_up_on):
        meta["follow_up_on"] = follow_up_on[:10]
    if kind in ("todo", "goal"):
        meta["status"] = "open"
    return db.one(
        """insert into memories (user_id, kind, content, meta, provenance, confidence, source_thread_id, valid_from, created_at)
           values (:u,:k,:c,cast(:m as jsonb),:p,:cf,:t,:n,:n) returning id, kind, content, provenance""",
        u=db.uid(), k=kind, c=content, m=meta, p=provenance, cf=confidence, t=thread_id, n=db.now(),
    )


def invalidate(memory_id: int, reason: str, superseded_by: int | None = None) -> bool:
    rows = db.q(
        """update memories set invalidated_at=:n, invalidated_reason=:r, superseded_by=:s
           where id=:i and user_id=:u and invalidated_at is null returning id""",
        i=memory_id, u=db.uid(), r=reason, s=superseded_by, n=db.now(),
    )
    return bool(rows)


def set_meta(memory_id: int, **changes: Any) -> bool:
    row = db.one("select meta from memories where id=:i and user_id=:u and invalidated_at is null", i=memory_id, u=db.uid())
    if not row:
        return False
    meta = {**(row["meta"] or {}), **{k: v for k, v in changes.items() if v is not None}}
    db.q("update memories set meta=cast(:m as jsonb) where id=:i", m=meta, i=memory_id)
    return True


def complete(memory_id: int) -> bool:
    return set_meta(memory_id, status="done", done_on=db.now_kst().date().isoformat())


def edit(memory_id: int, content: str, *, source_note_ids: set[int] | None = None) -> dict | None:
    old = db.one("select * from memories where id=:i and user_id=:u and invalidated_at is null", i=memory_id, u=db.uid())
    if not old:
        return None
    m = old["meta"] or {}
    if source_note_ids is not None:
        # 모델을 거친 수정은 옛 기억과 지금 읽은 메모에 의존한다. 선생님이 직접 고친 문장은 그렇지 않다.
        source_note_ids = source_note_ids | set(m.get("source_note_ids", []))
    new = remember(content, old["kind"], "user_edited", old["source_thread_id"], person=m.get("person"), due=m.get("due"),
                   follow_up_on=m.get("follow_up_on"), source_note_ids=source_note_ids)
    if new["id"] != memory_id:
        invalidate(memory_id, "사용자가 수정", new["id"])
    return new


def hard_delete(memory_id: int) -> bool:
    """실제로 지운다. 지운 내용이 옛 대화에서 다시 추출되지 않도록, 그 기억이 나온 대화를
    '추출 완료'로 표시한다(지운 내용 자체는 어디에도 남기지 않는다)."""
    from . import starter

    with db.transaction():
        starter.privacy_state(lock=True)
        row = db.one("delete from memories where id=:i and user_id=:u returning source_thread_id", i=memory_id, u=db.uid())
        if not row:
            return False
        # 그 기억이 나온 구간과 그 기억을 쓴 구간은 다른 이야기에서 참고하지 않는다(private): 지난 이야기 목록과 찾기에서 빠지고, 그리로 돌아갈 수 없다.
        # 닫지는(closed) 않는다. 기억 하나를 지우거나 되돌렸다고 선생님이 하던 이야기까지 끊기면 안 되기 때문이다.
        used_in = db.q("""select distinct m.thread_id from messages m join threads t on t.id=m.thread_id
                          where t.user_id=:u and jsonb_path_exists(m.meta, '$.used_memories[*] ? (@.id == $mid)',
                                jsonb_build_object('mid', cast(:i as bigint)))""", i=memory_id, u=db.uid())
        tids = {row["source_thread_id"], *(r["thread_id"] for r in used_in)} - {None}
        if tids:
            db.q("update threads set extracted_at=:n, private=true where user_id=:u and id=any(:ids)", u=db.uid(), ids=list(tids), n=db.now())
        starter.revoke_personal()
    return True


def rewrite(memory_id: int, content: str) -> dict | None:
    """기억 한 줄에서 잊을 부분만 빼고 다시 쓴다. 옛 문장은 흔적 없이 지운다."""
    old = db.one("select * from memories where id=:i and user_id=:u", i=memory_id, u=db.uid())
    if not old:
        return None
    hard_delete(memory_id)
    m = old["meta"] or {}
    return db.one(
        """insert into memories (user_id, kind, content, meta, provenance, confidence, source_thread_id, valid_from, created_at)
           values (:u,:k,:c,cast(:m as jsonb),:p,:cf,:t,:n,:n) returning id, kind, content, provenance""",
        u=db.uid(), k=old["kind"], c=content.strip(), m=m, p=old["provenance"], cf=old["confidence"], t=old["source_thread_id"], n=db.now(),
    )


def forget(memory_ids: list[int], what: str, thread_id: int | None, rewrites: list[dict] | None = None,
           exact_terms: list[str] | None = None) -> int:
    """사용자가 잊어 달라고 한 것. 해당 기억을 지우거나(memory_ids) 잊을 부분만 빼고 다시 쓴다(rewrites).
    무엇을 잊기로 했는지(내용이 아니라 설명)만 남겨 추출이 다시 만들지 않게 한다.
    exact_terms(예: 회사 이름)는 이번 한 번만 써서, 그 낱말이 남은 기억과 대화 요약을 찾아 지우고 저장하지 않는다.
    메모 문서는 그대로 두고, 잊을 말이 든 메모(또는 대화 전체를 잊을 때 그 대화에서 쓰거나 고친 메모)를 모델에서만 숨긴다.
    그 말이 오간 구간은 닫는다(private + closed): 다시 이어지지 않고, 지난 이야기 목록과 찾기에서 빠진다(app/segments.py)."""
    from . import starter

    terms = [t.strip() for t in (exact_terms or []) if len(t.strip()) >= 2]
    n, changed_visibility = 0, False
    hidden_notes: list[int] = []
    with db.transaction():
        starter.privacy_state(lock=True)
        for r in rewrites or []:
            if r.get("memory_id") and (r.get("content") or "").strip() and rewrite(int(r["memory_id"]), r["content"]):
                n += 1
        for term in terms:
            literal = term.replace("!", "!!").replace("%", "!%").replace("_", "!_")
            p = f"%{literal}%"
            for m in db.q("select id from memories where user_id=:u and content ilike :p escape '!'", u=db.uid(), p=p):
                n += int(hard_delete(m["id"]))
            summaries = db.q("""update threads set summary=null, notes=null, keywords='[]'
                                where user_id=:u and (summary ilike :p escape '!' or notes ilike :p escape '!'
                                  or cast(keywords as text) ilike :p escape '!' or title ilike :p escape '!') returning id""",
                             u=db.uid(), p=p)
            # 그 낱말이 말이나 제목(첫마디, 보낸 파일의 이름)에 남은 구간은 닫는다. 제목은 요약이 없을 때 지난 이야기 목록에 그대로 실리기 때문이다.
            # 비서가 보여 준 카드의 내용도 말로 센다(meta.shown). 지난 이야기 찾기가 그 내용에서도 찾기 때문이다.
            private = db.q("""update threads set private=true, closed=true where user_id=:u and not (private and closed)
                              and (title ilike :p escape '!' or id in (select thread_id from messages
                                   where content ilike :p escape '!' or meta->>'shown' ilike :p escape '!'
                                     or meta->>'items' ilike :p escape '!')) returning id""",
                           u=db.uid(), p=p)
            hidden = db.q("""update notes set context_hidden=true where user_id=:u and not context_hidden
                             and (title ilike :p escape '!' or content ilike :p escape '!') returning id""",
                          u=db.uid(), p=p)
            hidden_notes.extend(r["id"] for r in hidden)
            changed_visibility = changed_visibility or bool(summaries or private)
        n += sum(1 for i in memory_ids if hard_delete(int(i)))
        folded_terms = [term.casefold() for term in terms]
        # 도구가 설명 대신 이름을 되풀이했더라도, 추출기에 넘기는 설명에는 남기지 않는다.
        reqs = [r for r in [*db.ukv_get("forget_requests", []), what.strip()[:200]]
                if not any(term in r.casefold() for term in folded_terms)]
        db.ukv_set("forget_requests", reqs[-20:])
        if thread_id:
            private = db.q("update threads set private=true, closed=true where user_id=:u and id=:t and not (private and closed) returning id",
                           u=db.uid(), t=thread_id)
            changed_visibility = changed_visibility or bool(private)
            if not (memory_ids or rewrites or exact_terms):
                # 최근 저장 구간과 그 이전의 저장 카드로 출처를 찾는다. 열기만 한 메모는 숨기지 않는다.
                hidden = db.q("""update notes n set context_hidden=true from threads t
                                 where t.id=:t and t.user_id=:u and n.user_id=t.user_id and not n.context_hidden
                                   and (n.source_thread_id=t.id or exists (
                                       select 1 from messages m where m.thread_id=t.id and (
                                         jsonb_path_exists(m.meta, '$.note_writes[*] ? (@.note_id == $nid)', jsonb_build_object('nid', n.id))
                                         or (m.role='assistant' and jsonb_path_exists(m.meta,
                                             '$.tools[*] ? (@.name == "note_save" && @.status == "ok" && @.card.kind == "note" && @.card.note_id == $nid)',
                                             jsonb_build_object('nid', n.id))))))
                                 returning n.id""", u=db.uid(), t=thread_id)
                hidden_notes.extend(r["id"] for r in hidden)
        if hidden_notes:
            # 숨긴 메모를 바탕으로 쓴 메모도 숨긴다. 구간 전체가 아니라 저장할 때 남긴 메모 번호의 연결만 따른다.
            derived = db.q("""with recursive writes(note_id, source_ids) as materialized (
                                  select w.entry->'note_id', w.entry->'source_note_ids' from messages m
                                  join threads t on t.id=m.thread_id
                                  cross join lateral jsonb_path_query(m.meta, '$.note_writes[*]') as w(entry)
                                  where t.user_id=:u and m.meta ? 'note_writes'
                              ), affected(id) as (
                                  select to_jsonb(n.id) from unnest(cast(:ids as bigint[])) n(id)
                                  union
                                  select w.note_id from writes w join affected a on w.source_ids @> jsonb_build_array(a.id)
                              )
                              update notes n set context_hidden=true where n.user_id=:u and not n.context_hidden
                                and to_jsonb(n.id) in (select id from affected) returning n.id""",
                           u=db.uid(), ids=hidden_notes)
            hidden_notes.extend(r["id"] for r in derived)
            # 열어 본 메모를 답으로 옮겨 적었을 수 있다. 연결이 남은 구간도 닫아 최근 대화와 찾기에서 뺀다.
            db.q("""update threads t set private=true, closed=true where t.user_id=:u and not (t.private and t.closed)
                    and exists (select 1 from messages m cross join unnest(cast(:ids as bigint[])) n(id)
                                where m.thread_id=t.id and (m.meta->'note_context_ids' @> jsonb_build_array(n.id)
                                  or jsonb_path_exists(m.meta, '$.note_writes[*] ? (@.note_id == $nid || @.source_note_ids[*] == $nid)',
                                    jsonb_build_object('nid', n.id))
                                  or jsonb_path_exists(m.meta, '$.tools[*] ? (@.card.kind == "note" && @.card.note_id == $nid)',
                                    jsonb_build_object('nid', n.id))))""",
                 u=db.uid(), ids=hidden_notes)
        if changed_visibility or hidden_notes:
            starter.revoke_personal()
    return n


def touch(ids: list[int]) -> None:
    """답에 쓴 기억을 표시한다. 되물어 볼 일이었으면 물어본 것으로 친다."""
    if not ids:
        return
    db.q("update memories set last_used_at=:n where id = any(:ids) and user_id=:u", ids=ids, u=db.uid(), n=db.now())
    db.q("""update memories set meta = meta || cast('{"followed_up": true}' as jsonb)
            where id = any(:ids) and user_id=:u and meta ? 'follow_up_on'
              and cast(meta->>'follow_up_on' as date) <= :today""",
         ids=ids, u=db.uid(), today=db.now_kst().date())


# ---------------------------------------------------------------- 백그라운드 추출

_NULLABLE_STR = {"type": ["string", "null"]}
EXTRACT_SCHEMA = {
    "type": "object",
    "properties": {
        "ops": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "op": {"type": "string", "enum": ["add", "invalidate", "complete"]},
                    "kind": {"type": "string", "enum": list(KINDS)},
                    "content": {"type": "string"},
                    "person": _NULLABLE_STR,
                    "due": _NULLABLE_STR,
                    "follow_up_on": _NULLABLE_STR,
                    "event_on": _NULLABLE_STR,
                    "target_id": {"type": ["integer", "null"]},
                    "reason": {"type": "string"},
                },
                "required": ["op", "kind", "content", "person", "due", "follow_up_on", "event_on", "target_id", "reason"],
                "additionalProperties": False,
            },
        },
        "summary": {"type": "string"},
        "notes": {"type": "string"},
        "keywords": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["ops", "summary", "notes", "keywords"],
    "additionalProperties": False,
}

EXTRACT_INSTRUCTIONS = """당신은 개인 비서의 기억 정리 담당이다. 대화에서 사용자가 직접 한 말을 보고, 몇 주 뒤에도 비서가 사용자를 잘 챙기는 데 쓸모 있을 것을 고른다.
좋은 비서는 사용자가 "기억해"라고 하지 않아도 중요한 것을 기억한다. 다만 아무 말이나 다 적지는 않는다.

# 종류
- profile: 사용자 자신의 오래가는 사실. 예: "스타트업에서 프로덕트 디자이너로 일한다"
- person: 주변 사람에 대한 사실. person 칸에 그 사람 이름. 한 사람의 사실 하나가 기억 한 줄. 예: person="지수", "채식주의자다"
- preference: 반복해서 적용될 선호. 예: "아침 회의를 싫어한다", "매운 음식을 잘 못 먹는다"
- fact: 지금의 상황·고민. 예: "새 팀장이 시안을 사소한 것까지 확인해 힘들어한다"
- goal: 장기 목표와 현재 수준. 예: "올해 안에 10km 마라톤 완주가 목표다. 지금은 3km 가 한계다"
- todo: 사용자가 해야 할 일. 마감이 있으면 due 에 YYYY-MM-DD.
- episode: 사용자가 하기로 했거나 겪은 일 가운데 나중에 안부를 물을 만한 것. 날짜를 문장에 넣고, follow_up_on 에 그 일이 끝난 다음 날(YYYY-MM-DD)을 적는다.
  예: "12/5(토)에 감바스를 처음 만들어 보기로 했다(바게트와 화이트 와인을 곁들일 계획)" follow_up_on="2026-12-06".
  나중에 안부를 물을 때 곁들일 만한 구체적인 디테일을 한두 개 문장에 담는다. 여행, 면접, 병원 진료, 결혼식 같은 경조사, 중요한 대화, 새로 시도하는 일이 여기에 든다.
  아직 오지 않은 일이면 그 날짜를 문장에 넣고, event_on 에 그 일이 있는 날(YYYY-MM-DD)을 적는다(다가올 때 미리 챙길 수 있도록).
  예: "12/18(금)에 대학 동기 현우의 결혼식이 있다" event_on="2026-12-18" follow_up_on="2026-12-19"

# 고르지 않을 것
- 비서에게 시킨 일 자체("일정 넣어 줘", "비교해 줘", "브리핑 해 줘")와 그 결과. 캘린더·작업 카드·메모에 이미 남는다.
  다만 그 말 속에 사용자의 삶에서 의미 있는 일(여행, 진료, 경조사)이 들어 있으면 그 일은 episode 로 적는다. 시킨 일이 아니라 그 일을 적는 것이다.
- 비서의 이름이나 말투를 바꾸라는 요청. 설정에 따로 저장된다.
- 사용자가 붙여 넣거나 인용한 글, 웹페이지 내용, 비서가 한 말. 재료는 사용자가 자기 일에 대해 직접 한 말뿐이다.
  비서가 추천한 것(메뉴, 와인, 장소)은 사용자가 "그게 좋다"고 했더라도 사용자의 선호로 적지 않는다. 그 자리의 선택일 뿐이다.
- 지나가는 말로 한 사소한 할 일("바게트도 사야겠네"). todo 는 사용자가 챙겨 달라고 했거나 마감·무게가 있는 일만 적는다.
- 비밀번호, 카드번호, 인증코드.
- 이미 기억 목록에 같은 뜻이 있는 것.
- 이번 대화에서 잊어 달라고 한 내용은 새 기억으로 만들지 않는다. '잊기로 한 것' 목록에 기록된 내용은 다시 add 하지 않는다.
  삭제나 일부 지우기는 대상이 확정된 뒤 memory_forget 에서만 한다.
  대상이 확인되지 않은 삭제 요청은 기존 기억을 바꾸는 근거가 아니다. 그 요청을 근거로 invalidate 하거나 일부를 뺀 새 기억을 add 하지 않는다.

# 작업
- add: 새 기억. 한국어 한 문장으로, 나중에 그 문장만 봐도 뜻이 통하게 쓴다. 날짜는 절대 날짜로 바꿔 쓴다(오늘 날짜가 주어진다).
- invalidate: 새 말이 기존 기억과 모순되면 target_id 에 그 기억의 id.
- complete: 사용자가 할 일이나 목표를 끝냈다고 하면 target_id 에 그 기억의 id.
고를 것이 없으면 ops 는 빈 목록이다. 확실하지 않으면 고르지 않는다.

# summary
이 대화가 무엇에 대한 것이었는지 한 문장(40자 안팎). 잊기로 한 내용은 넣지 않는다.

# notes
선생님이 나중에 이 이야기로 돌아왔을 때 비서가 되묻지 않고 이어 갈 수 있게 하는 메모. '지금까지의 메모'에 이번 대화의 새 내용을 더해 전체를 다시 쓴다(고쳐진 값은 새 값으로 바꾼다).
무엇을 하려는 이야기인지, 정해진 구체적인 값(학교와 학년, 범위, 유형, 문항 수, 날짜, 이름, 금액), 어디까지 했는지, 아직 남은 일을 짧은 문장으로 적는다. 400자 안.
숫자와 이름은 대화에 나온 그대로 옮기고 지어내지 않는다. 잊기로 한 내용, 비밀번호와 카드번호는 넣지 않는다. 적을 것이 없으면 빈 문자열.

# keywords
나중에 이 이야기를 찾을 때 쓸 낱말 3~8개(주제, 대상, 고유한 이름). 잊기로 한 내용은 넣지 않는다."""


def _memory_listing() -> str:
    lines = []
    for m in active():
        meta = m["meta"] or {}
        extra = "".join(f" {k}={meta[k]}" for k in ("person", "due", "status", "event_on", "follow_up_on") if meta.get(k))
        lines.append(f"[{m['id']}] ({m['kind']}{extra}) {m['content']}")
    return "\n".join(lines) or "(없음)"


def pasted_attachment_id(message: dict) -> int | None:
    """자료로 분류된 붙여넣기. 예전 메시지는 자동 첨부 칩과 당시의 분류 조건으로 확인한다."""
    meta = message.get("meta") or {}
    marked = meta.get("pasted_attachment_id")
    if type(marked) is int:
        return marked
    for a in meta.get("attachments") or []:
        if a.get("kind") == "text" and a.get("name") == "붙여 넣은 글" and type(a.get("id")) is int:
            from . import materials

            if materials.pasted_passage(message["content"]):
                return a["id"]
    return None


def extract_from_thread(thread_id: int) -> list[dict]:
    """구간에서 기억을 뽑아 적용하고, 그 구간의 요약·메모·찾는 낱말을 고쳐 적는다. 적용한 작업 목록을 돌려준다."""
    from . import starter

    state = starter.privacy_state()
    if not state or not state["memory_enabled"]:
        return []
    th = db.one("select extracted_at, tainted, private, summary, notes from threads where id=:i and user_id=:u and not closed",
                i=thread_id, u=db.uid())
    if not th:
        return []

    def current(*, lock: bool = False) -> bool:
        privacy = starter.privacy_state(lock=lock)
        return bool(privacy and privacy["memory_enabled"] and privacy["starter_revision"] == state["starter_revision"]
                    and db.one("select id from threads where id=:i and user_id=:u and not closed", i=thread_id, u=db.uid()))

    th_private = bool(th["private"])
    msgs = db.q("select id, role, content, meta, created_at from messages where thread_id=:t order by id", t=thread_id)
    since = th["extracted_at"]
    new_messages = [m for m in msgs if m["role"] == "user" and (since is None or m["created_at"] > since)]
    if not new_messages:
        return []
    pasted_ids = {m["id"] for m in msgs if m["role"] == "user" and pasted_attachment_id(m) is not None}
    new_user = [m for m in new_messages if m["id"] not in pasted_ids]
    if not new_user:
        # 붙여 넣은 글만 있다면 추출 모델을 부르거나 기존 요약을 덮지 않는다.
        db.q("update threads set extracted_at=greatest(extracted_at, :n) where id=:i and user_id=:u and not closed",
             i=thread_id, u=db.uid(), n=msgs[-1]["created_at"])
        return []
    new_ids = {m["id"] for m in new_user}
    lines = []
    for m in msgs[-16:]:
        if m["role"] == "user":
            if m["id"] in pasted_ids:
                continue
            mark = "사용자(새 메시지)" if m["id"] in new_ids else "사용자(이미 처리함)"
            lines.append(f"{mark}: {m['content']}")
        elif m["role"] == "assistant" and not th["tainted"]:
            from . import segments

            lines.append(f"비서(재료 아님, 맥락 참고용): {m['content'][:400]} {segments._card_facts(m['meta'])[:300]} {segments._shown(m['meta'], 400)}".rstrip())
    now = db.now_kst()
    forget_reqs = db.ukv_get("forget_requests", [])
    model_input = (f"오늘: {now:%Y-%m-%d} ({db.WEEKDAYS[now.weekday()]}요일)\n\n현재 기억 목록:\n{_memory_listing()}\n\n"
                   f"잊기로 한 것: {'; '.join(forget_reqs) if forget_reqs else '(없음)'}\n\n"
                   f"지금까지의 메모: {th['notes'] or '(없음)'}\n\n"
                   "대화('새 메시지'에서만 뽑는다):\n" + "\n".join(lines))
    if not current():
        return []
    out = get_llm().complete_json(
        instructions=EXTRACT_INSTRUCTIONS,
        input=model_input,
        schema=EXTRACT_SCHEMA,
        model=settings.llm_memory_model,
    )
    # 모델 호출은 잠금 밖에서 한다. 그사이 잊기를 실행했으면 뽑은 결과를 버린다.
    with db.transaction():
        if not current(lock=True):
            return []
        # 이번에 처리하는 메시지와 같은 때에 사용자가 직접 저장한 기억은 추출이 무효로 만들 수 없다.
        # (방금 "기억해 줘"로 저장한 것을 추출이 '중복'으로 보고 지워 버린 일이 있었다.)
        window_start = min(m["created_at"] for m in new_user)
        protected = {r["id"] for r in db.q(
            """select id from memories where user_id=:u and provenance in ('user_said','user_edited') and created_at >= :s""",
            u=db.uid(), s=window_start)}
        applied = []
        for op in out.get("ops", []):
            if op["op"] == "add" and op["content"].strip():
                before = db.one("select coalesce(max(id), 0) as m from memories")["m"]
                new = remember(op["content"], op["kind"], "inferred", thread_id, confidence=0.8, person=op.get("person"),
                               due=op.get("due"), follow_up_on=op.get("follow_up_on"), event_on=op.get("event_on"))
                if new["id"] > before:
                    applied.append({"op": "add", "id": new["id"], "content": new["content"]})
            elif op["op"] == "invalidate" and op.get("target_id") and int(op["target_id"]) not in protected:
                # 잊어 달라는 말이 오간 대화에서는 무효 표시가 아니라 실제로 지운다(지운 내용이 '무효' 줄로 남지 않게).
                gone = hard_delete(int(op["target_id"])) if th_private else invalidate(int(op["target_id"]), op.get("reason") or "새 대화와 모순")
                if gone:
                    applied.append({"op": "invalidate", "id": op["target_id"], "reason": op.get("reason")})
            elif op["op"] == "complete" and op.get("target_id"):
                if complete(int(op["target_id"])):
                    applied.append({"op": "complete", "id": op["target_id"]})
        # 처리한 마지막 메시지 시각까지만 '추출 완료'로 표시한다(추출 도중 들어온 새 메시지를 놓치지 않게).
        # 구간의 요약, 메모, 찾는 낱말도 함께 적는다(app/segments.py 가 지난 이야기 목록과 찾기에 쓴다). 웹이나 자료를 읽은 구간은 위에서 비서의 말을 뺐으므로
        # 선생님이 직접 한 말로만 만들어진다. 잊어 달라는 말이 오간 구간은 메모와 낱말을 남기지 않는다.
        # 모델이 요약이나 메모를 비워 돌려주면 있던 것을 지우지 않는다(잊어 달라는 말이 오간 구간은 예외: 새로 쓴 것만 남긴다).
        summary = (out.get("summary") or "").strip()[:200] or (None if th_private else th["summary"])
        notes = None if th_private else ((out.get("notes") or "").strip()[:600] or th["notes"])
        keywords = [] if th_private else [str(k).strip()[:30] for k in out.get("keywords") or [] if str(k).strip()][:8]
        db.q("""update threads set extracted_at=:n, summary=:s, notes=:no, keywords=case when :has then cast(:k as jsonb) else keywords end where id=:i and user_id=:u""",
             i=thread_id, u=db.uid(), n=msgs[-1]["created_at"], s=summary, no=notes, k=db.jsonb(keywords), has=bool(keywords) or th_private)
        return applied
