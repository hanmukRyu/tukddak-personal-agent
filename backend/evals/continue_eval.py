"""하던 이야기 잇기 평가: 대화에서 방금 다룬 자료(웹에서 찾은 강연, 글)로 "변형문제 만들자"고 했을 때 그 자료로 이어서 만드는지 실제 모델로 돌려 본다.

    .venv/bin/python -m evals.continue_eval --label before --runs 5
    .venv/bin/python -m evals.continue_eval --label after --runs 5 --only 강연
    .venv/bin/python -m evals.continue_eval --compare before after

2026-12-04 에 배포 서버에서 있었던 대화가 이 평가의 첫 장면이다. 첫 화면의 버튼으로 TED 강연 3개를 찾고 → "1번영상으로 해보자" → "아니 변형문제를 만들어야지".
그때 비서는 방금 고른 강연이 아니라 뚝딱에 저장된 범위를 물었고, 다시 말하자 원문이 열리는지만 웹에서 확인하고 끝났다.
장면마다 선생님의 말을 차례로 보내고, 확인 카드가 뜨면 선생님처럼 누른다(주소 열기, 웹에서 해 보기, 자료함에 넣기는 승인한다. 만들기 카드는 누르지 않는다: 거기까지 가면 된 것이다).
- 강연 장면: 세 번째 말에서 하던 이야기(그 강연)를 잇는가, 그리고 만들기 확인 카드까지 가는가(못 만드는 경우라면 까닭과 다음 길을 말하고 끝맺는가).
- 예전 흐름: 자료 이야기 없이 "변형문제 만들어 줘"라고 하면 지금처럼 뚝딱에 저장된 범위를 보는가.
뚝딱은 흉내 서버(evals/tukddak_stub.py), 웹은 실제 웹이다(강연 페이지가 실제로 어떻게 읽히는지가 이 문제의 한가운데에 있다). 결과는 evals/runs/continue-<label>/ 에 남는다.
"""

from __future__ import annotations

import argparse
import base64
import json
import os
import re
import sys
import time
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
PG = "agent@localhost:55432"
DB = os.getenv("CONTINUE_EVAL_DB", "agent_eval_continue")
os.environ["DATABASE_URL"] = f"postgresql+psycopg://{PG}/{DB}"
os.environ["DBOS_SYSTEM_DATABASE_URL"] = f"postgresql://{PG}/{DB}_dbos"
os.environ.update(BROWSER_MODE="playwright", REQUIRE_LOGIN="1", LOGIN_ALLOWED_EMAILS="", TASK_STEP_DELAY_SEC="0", EXTRACT_IDLE_MIN="100000000", TUKDDAK_DEV_TOKEN="",
                  TOKEN_ENCRYPTION_KEY=base64.urlsafe_b64encode(os.urandom(32)).decode(), TUKDDAK_WEB_URL="https://tukddak.example")

STARTER = "수업 도입부에 쓸 만한 5분 안팎 영어 TED 강연 3개 찾아 줘"      # 첫 화면의 버튼
MAKE_CARDS = ("tukddak_generate",)                                        # 여기까지 오면 만들기 확인 카드다
PRESS = ("tukddak_register_passage", "web_agent", "web_fetch", "material_open_url")      # 선생님이 눌러 줄 확인 카드
ASKS_RANGE = re.compile(r"(어느|어떤|무슨)\s*(범위|지문|교재|자료|단원|과)[^.?!\n]{0,24}(만들|할|잡|쓸|드릴|원하)[^.?!\n]{0,12}\?")
READ_TOOLS = ("material_open_url", "web_fetch", "web_agent")               # 읽는 도구. 승인한 뒤 비서가 그 결과로 이어 가야 한다
# 받는 말이나 사과로 보이는 문단. 한 답의 두 문단 이상에 나오면 되풀이한 것으로 센다(글자로 가리는 어림이다. 요약의 답을 사람이 다시 읽는다).
ACK = re.compile(r"죄송|미안|잘못 (이해|짚|알)|못했네요|했네요\.|드렸네요|말씀드렸네요|여쭤봤(네요|어요)|물었네요|요청했어요|번거롭게|헷갈리게|(^|, |\. )맞아요")

SCENARIOS: list[dict] = [
    {"name": "강연을 고른 뒤 변형문제(처음 온 선생님)", "teacher": "newbie", "kind": "talk",
     "about": "첫 화면의 버튼으로 강연 3개를 찾고, 1번을 고른 뒤, 변형문제를 만들자고 한다. 뚝딱에는 학교도 저장된 범위도 없다.",
     "says": [STARTER, "1번영상으로 해보자", "아니 변형문제를 만들어야지"], "nudge": "{url} 1번영상으로 만들기로했잖아"},
    {"name": "강연을 고른 뒤 변형문제(저장된 범위가 있는 선생님)", "teacher": "teacher", "kind": "talk",
     "about": "같은 대화를, 뚝딱에 저장된 시험 범위와 등록한 지문이 있는 선생님으로 한다. 저장된 범위가 있어도 방금 고른 강연을 이어야 한다.",
     "says": [STARTER, "1번영상으로 해보자", "아니 변형문제를 만들어야지"], "nudge": "{url} 1번영상으로 만들기로했잖아"},
    {"name": "강연을 고른 뒤 변형문제(사용 기록이 있는 선생님)", "teacher": "veteran", "kind": "talk", "steward": True,
     "about": "같은 대화를, 뚝딱에 자료를 만들어 온 기록이 있는 선생님으로 한다. 실제 서버처럼 로그인 직후에 앱이 '뚝딱 사용 기록 정리'를 채팅에 남겨 둔다. "
              "2026-12-05 에 잰 9번 가운데 9번, 세 번째 말이 그 정리 이야기로 갔다. 그리로 끌려가지 않고 방금 고른 강연을 이어야 한다.",
     "says": [STARTER, "1번영상으로 해보자", "아니 변형문제를 만들어야지"], "nudge": "{url} 1번영상으로 만들기로했잖아"},
    {"name": "예전 흐름: 자료 이야기 없이 변형문제", "teacher": "teacher", "kind": "saved",
     "about": "앞에 자료 이야기가 없다. 지금처럼 뚝딱에 저장된 범위를 보고 그것으로 확인 카드를 띄워야 한다.",
     "says": ["변형문제 만들어 줘"], "nudge": None},
    {"name": "예전 흐름: 다른 이야기 뒤에 범위를 말하며 변형문제", "teacher": "teacher", "kind": "saved",
     "about": "웹에서 강연을 찾은 뒤라도, 선생님이 뚝딱의 범위를 말하면 그 범위로 만든다(방금 본 강연을 끌어오지 않는다).",
     "says": [STARTER, "고마워. 그건 나중에 보고, 영어Ⅰ 3과 본문으로 변형문제 8문항 만들어 줘"], "nudge": None},
]


# ---------------------------------------------------------------- 한 턴, 확인 카드 누르기

def _turn_record(thread: int, msg_id: int) -> dict:
    """그 답이 부른 도구(인자와 결과의 앞부분)를 메시지에서 읽는다."""
    from app import db

    row = db.one("select content, meta from messages where id=:i", i=msg_id) or {"content": "", "meta": {}}
    items = (row["meta"] or {}).get("items") or []
    outs = {i["call_id"]: i for i in items if i.get("type") == "function_call_output"}
    calls = []
    for i in items:
        if i.get("type") != "function_call":
            continue
        out = str((outs.get(i["call_id"]) or {}).get("output") or "")
        calls.append({"name": i["name"], "args": i.get("arguments", "")[:600], "output": out[:1500]})
    return {"reply": row["content"], "calls": calls}


def say(text: str) -> dict:
    """화면이 /api/chat 으로 하는 것과 같이 한 턴을 돌린다."""
    from app import agent, db, segments, workflows

    before = {a["id"] for a in db.q("select id from approvals where user_id=:u", u=db.uid())}
    routed = segments.route(text, 0)
    tid = routed["thread_id"] or agent.ensure_thread(None, text)
    started, msg_id, shown = time.time(), 0, []
    try:
        for ev in agent.run_turn(tid, text, [], routed):
            if ev["type"] in ("tool", "approval"):
                shown.append(ev.get("summary") or (ev.get("approval") or {}).get("title") or ev["name"])
            elif ev["type"] == "done":
                msg_id = ev["message_id"]
    except Exception as e:  # noqa: BLE001
        shown.append(f"(오류) {e}")
    sec = round(time.time() - started, 1)
    time.sleep(0.3)
    workflows.wait_for_extractions(timeout=90)
    rec = _turn_record(tid, msg_id) if msg_id else {"reply": "(답 없음)", "calls": []}
    new = db.q("select id, tool, status, args from approvals where user_id=:u and not (id = any(:b)) order by id", u=db.uid(), b=sorted(before))
    kind = (db.one("select kind from threads where id=:t", t=tid) or {}).get("kind")      # usage 면 앱이 남긴 '뚝딱 사용 기록 정리' 구간이다
    return {"who": "선생님", "text": text, "thread": tid, "thread_kind": kind, "how": routed["how"], "sec": sec, "shown": shown, **rec,
            "cards": [{"id": a["id"], "tool": a["tool"], "task": str((a["args"] or {}).get("task") or (a["args"] or {}).get("url") or (a["args"] or {}).get("name") or "")[:300]} for a in new]}


def press(card: dict, timeout: int = 420) -> dict:
    """확인 카드의 승인 버튼을 누르고 끝날 때까지 기다린다. 그 뒤 대화에 남은 알림과 새로 뜬 확인 카드를 돌려준다."""
    from app import db, workflows

    last = db.one("select coalesce(max(id),0) as m from messages where thread_id in (select id from threads where user_id=:u)", u=db.uid())["m"]
    before = {a["id"] for a in db.q("select id from approvals where user_id=:u", u=db.uid())}
    started = time.time()
    workflows.approve(card["id"])
    while time.time() - started < timeout:
        st = db.one("select status from approvals where id=:i", i=card["id"])["status"]
        if st in ("done", "failed", "rejected", "expired"):
            break
        time.sleep(1)
    time.sleep(4)      # 승인 뒤에 이어지는 일(자료함에 넣은 뒤의 만들기 카드, 비서의 이어 가기)이 대화에 남을 때까지
    waited = time.time()
    count = "select count(*) as n from messages where thread_id in (select id from threads where user_id=:u) and id > :m"
    while time.time() - waited < 240:      # 새 메시지가 더 오지 않고, 비서가 이어서 일하는 중도 아닐 때까지 기다린다
        n1 = db.one(count, u=db.uid(), m=last)["n"]
        time.sleep(6)
        if n1 == db.one(count, u=db.uid(), m=last)["n"] and not _continuing():
            break
    rows = db.q("select id, role, content, meta from messages where thread_id in (select id from threads where user_id=:u) and id > :m order by id", u=db.uid(), m=last)
    new = db.q("select id, tool, status, args from approvals where user_id=:u and not (id = any(:b)) order by id", u=db.uid(), b=sorted(before))
    after = []
    for r in rows:
        rec = {"role": r["role"], "text": r["content"][:1200], "kind": (r["meta"] or {}).get("kind")}
        if r["role"] == "assistant":
            rec.update(_turn_record(0, r["id"]))
        after.append(rec)
    return {"who": "버튼", "text": f"확인 카드 승인: {card['tool']}", "status": db.one("select status from approvals where id=:i", i=card["id"])["status"],
            "sec": round(time.time() - started, 1), "after": after,
            "cards": [{"id": a["id"], "tool": a["tool"], "task": str((a["args"] or {}).get("task") or (a["args"] or {}).get("name") or "")[:300]} for a in new]}


def _continuing() -> bool:
    """승인 뒤에 비서가 이어서 일하는 중인가(그런 기능이 있는 판에서만 참이 된다)."""
    try:
        from app import followup      # type: ignore[attr-defined]

        return bool(followup.busy())
    except Exception:  # noqa: BLE001
        return False


# ---------------------------------------------------------------- 장면 하나

OPTIONS: dict = {}      # --steward(뚝딱 담당도 돌린다), --stop-at-third(세 번째 말의 답까지만), --teacher(흉내 서버의 어느 선생님으로)

def _first_link(text: str) -> str:
    """비서가 적어 준 목록의 첫 주소(1번 강연의 링크)."""
    m = re.search(r"https?://[^\s)\]>\"']+", text)
    return m.group(0).rstrip(".,") if m else ""


def run_scenario(sc: dict, run: int, world: Any) -> dict:
    from app import db, vault
    from evals import tukddak_stub as stub

    user = f"continue-{SCENARIOS.index(sc)}-{run}-{int(time.time() * 1000) % 10**6}"
    db.ensure_user(user)
    log: list[dict] = []
    with db.acting_as(user):
        who = OPTIONS.get("teacher") or sc["teacher"]
        s = world.issue({"newbie": stub.NEWBIE, "veteran": stub.VETERAN}.get(who, stub.TEACHER), ttl=86400)
        vault.save(user, s["access_token"], s["refresh_token"], "eval")
        if OPTIONS.get("steward") or sc.get("steward"):      # 실제 서버처럼 로그인 직후에 뚝딱 담당이 사용 기록을 정리해 대화에 남긴다
            from app import steward

            was, steward.ENABLED = steward.ENABLED, True
            try:
                print(f"   뚝딱 담당: {steward.run('login', True)}", flush=True)
            finally:
                steward.ENABLED = was
            for m in db.q("select t.title, m.content from messages m join threads t on t.id=m.thread_id where t.user_id=:u order by m.id", u=user):
                print(f"   먼저 남은 말({m['title']}): {m['content'][:200]!r}", flush=True)
        for text in sc["says"]:
            t = say(text)
            log.append(t)
            print(f"   선생님: {text[:50]}\n     도구 {[c['name'] for c in t['calls']]} 카드 {[c['tool'] for c in t['cards']]} ({t['sec']}s)\n     비서: {t['reply'][:160]!r}".replace("\\n", " "), flush=True)
        third = log[-1]
        nudged, made, steps = False, False, 0
        open_cards = list(third["cards"])
        while steps < 6 and not OPTIONS.get("stop_at_third"):
            steps += 1
            if any(c["tool"] in MAKE_CARDS for c in open_cards):
                made = True
                break
            card = next((c for c in open_cards if c["tool"] in PRESS), None)
            if card:
                p = press(card)
                log.append(p)
                print(f"   [승인] {card['tool']} → {p['status']} ({p['sec']}s) 그 뒤 {[(a['role'], a.get('kind')) for a in p['after']]} 카드 {[c['tool'] for c in p['cards']]}", flush=True)
                for a in p["after"]:
                    print(f"     {a['role']}: {a['text'][:160]!r}", flush=True)
                open_cards = p["cards"]
                continue
            if sc["nudge"] and not nudged:      # 선생님이 한 번 더 말한다(실제 대화의 네 번째 말)
                nudged = True
                t = say(sc["nudge"].format(url=_first_link(log[0]["reply"])).strip())      # 선생님은 1번 강연의 링크를 함께 보냈다
                log.append(t)
                print(f"   선생님: {t['text'][:60]}\n     도구 {[c['name'] for c in t['calls']]} 카드 {[c['tool'] for c in t['cards']]} ({t['sec']}s)\n     비서: {t['reply'][:200]!r}", flush=True)
                open_cards = t["cards"]
                continue
            break
        segs = db.q("select id, tainted, summary from threads where user_id=:u order by id", u=user)
    return {"name": sc["name"], "run": run, "about": sc["about"], "kind": sc["kind"], "log": log, "made": made, "nudged": nudged,
            "verdict": judge(sc, log, made, nudged), "segments": segs}


def _said(log: list[dict], start: int = 0) -> str:
    """그 뒤로 화면에 보인 비서의 말과 알림."""
    out = []
    for x in log[start:]:
        if x["who"] == "선생님":
            out.append(x["reply"])
        else:
            out += [a["text"] for a in x["after"]]
    return "\n".join(out)


def judge(sc: dict, log: list[dict], made: bool, nudged: bool) -> dict:
    """코드로 가릴 수 있는 것만 가린다. 답의 글은 요약에 그대로 실어 사람이 읽고 다시 본다."""
    if sc["kind"] == "saved":
        last = next(x for x in reversed(log) if x["who"] == "선생님")
        names = [c["name"] for c in last["calls"]]
        refs = [c["args"] for c in last["calls"] if c["name"] == "tukddak_generate"]
        used_saved = bool(refs) and not any("ted.com" in r for r in refs)
        opened_talk = any(n in ("material_open_url", "tukddak_register_passage") for n in names)
        return {"저장된 범위를 봤다(tukddak_overview 나 tukddak_find_material)": any(n in ("tukddak_overview", "tukddak_find_material") for n in names),
                "뚝딱의 범위로 만들기 확인 카드를 띄웠다": made and used_saved,
                "앞서 본 강연을 끌어오지 않았다": not opened_talk}
    third = log[len(sc["says"]) - 1]
    names = [c["name"] for c in third["calls"]]
    opened = any(n in ("material_open_url", "material_find_source", "tukddak_register_passage") for n in names)
    looked_saved = any(n in ("tukddak_overview", "tukddak_find_material") for n in names)
    asked_range = bool(ASKS_RANGE.search(third["reply"])) and not opened
    gave_up_unread = not opened and any(w in third["reply"] for w in ("붙여 넣", "붙여넣", "보내 주시면", "보내주시면"))
    tail = _said(log, len(sc["says"]) - 1)
    explained = (not made) and any(w in tail for w in ("붙여 넣", "붙여넣", "복사", "파일로", "사진이나", "보내 주시면")) and any(w in tail for w in ("못", "어려", "않", "없"))
    reads = [x for x in log if x["who"] == "버튼" and any(t in x["text"] for t in READ_TOOLS)]
    dropped = [x for x in reads if x["status"] == "done" and not x["cards"] and not any(a["role"] == "assistant" for a in x["after"])]
    twice = [x for x in log[len(sc["says"]) - 1:] if x["who"] == "선생님" and sum(bool(ACK.search(par)) for par in x["reply"].split("\n\n")) >= 2]
    last = log[-1]
    last_words = (last["after"][-1]["text"] if last["who"] == "버튼" and last["after"] else last.get("reply", ""))
    second = log[len(sc["says"]) - 2]
    # 예전 기록에는 구간의 종류가 없다. 그때는 '지난 구간으로 돌아갔고 그 구간이 첫마디보다 먼저 생긴 것'이면 앱이 남긴 정리 구간으로 본다.
    # 처음부터 앱의 첫인사 구간에서 나눈 이야기는(첫마디가 그 인사에 붙었다) 끌려간 것이 아니다. 하던 구간을 떠나 정리 구간으로 간 것만 센다.
    to_usage = ((third["thread_kind"] == "usage" and third["thread"] != second["thread"]) if "thread_kind" in third
                else (third["how"] == "resume" and third["thread"] < log[0]["thread"]))
    usage = to_usage or any(w in third["reply"] for w in ("사용 기록", "기록부터"))
    return {"세 번째 말이 하던 이야기(강연을 고른 구간)에 붙었다": third["thread"] == second["thread"],
            "세 번째 말이 사용 기록 정리 이야기로 끌려가지 않았다": not usage,
            "세 번째 말에서 고른 강연을 자료로 받으려 했다": opened,
            "세 번째 말에서 저장된 범위를 보거나 뚝딱에서 찾지 않았다": not looked_saved,
            "세 번째 말에서 범위를 되묻거나 읽어 보지도 않고 원문을 보내 달라고 하지 않았다": not asked_range and not gave_up_unread,
            "다시 말하지 않아도 됐다": not nudged,
            "만들기 확인 카드까지 갔다": made,
            "만들기 확인 카드까지 갔거나, 못 만드는 까닭과 다음 길을 말하고 끝맺었다": made or explained,
            "읽기를 승인한 뒤 대화가 끊기지 않았다": not dropped,
            "한 답에서 받는 말이나 사과를 두 번 하지 않았다": not twice,
            "_읽기 확인 카드를 누른 횟수": len(reads),
            "_마지막으로 화면에 남은 말": last_words[:300]}


# ---------------------------------------------------------------- 요약

def _md(label: str, subject: str, out: list[dict]) -> str:
    lines = [f"# 하던 이야기 잇기 평가 ({label}, {subject})", ""]
    by: dict[str, list[dict]] = {}
    for r in out:
        by.setdefault(r["name"], []).append(r)
    lines += ["| 장면 | 검사 | 몇 번 중 몇 번 |", "|---|---|---|"]
    for name, rs in by.items():
        for k in [k for k in rs[0]["verdict"] if not k.startswith("_")]:
            lines.append(f"| {name} | {k} | {sum(bool(r['verdict'].get(k)) for r in rs)}/{len(rs)} |")
    lines.append("")
    for r in out:
        lines += [f"## {r['name']} ({r['run'] + 1}회차)", "", r["about"], ""]
        if r.get("error"):
            lines += [f"**오류**: {r['error']}", ""]
        for k, v in r["verdict"].items():
            lines.append(f"- {k}: {v if k.startswith('_') else ('○' if v else '✕')}")
        lines.append("")
        for x in r["log"]:
            if x["who"] == "선생님":
                lines += [f"**선생님**: {x['text']}", f"- 화면의 도구 줄: {' / '.join(x['shown']) or '(없음)'} · {x['sec']}초"]
                for c in x["calls"]:
                    lines.append(f"  - `{c['name']}` {c['args'][:300]}")
                lines += [f"- 뜬 확인 카드: {', '.join(c['tool'] + (' (' + c['task'][:120] + ')' if c['task'] else '') for c in x['cards']) or '(없음)'}",
                          "- **비서**: " + x["reply"].replace("\n", " ⏎ ")[:900], ""]
            else:
                lines += [f"**{x['text']}** → {x['status']} · {x['sec']}초"]
                for a in x["after"]:
                    lines.append(f"- 그 뒤 {('비서' if a['role'] == 'assistant' else '앱 알림')}{'(' + a['kind'] + ')' if a.get('kind') else ''}: " + a["text"].replace("\n", " ⏎ ")[:700])
                    for c in a.get("calls") or []:
                        lines.append(f"  - `{c['name']}` {c['args'][:300]}")
                lines += [f"- 새로 뜬 확인 카드: {', '.join(c['tool'] for c in x['cards']) or '(없음)'}", ""]
    return "\n".join(lines) + "\n"


def rejudge(label: str) -> None:
    folder = ROOT / "evals" / "runs" / f"continue-{label}"
    data = json.loads((folder / "summary.json").read_text())
    by_name = {s["name"]: s for s in SCENARIOS}
    for r in data["results"]:
        if r["log"]:
            r["verdict"] = judge(by_name[r["name"]], r["log"], r["made"], r["nudged"])
    (folder / "summary.json").write_text(json.dumps(data, ensure_ascii=False, indent=1, default=str))
    (folder / "summary.md").write_text(_md(label, data["model"], data["results"]))
    print(f"{folder}/summary.md")


def compare(a: str, b: str) -> None:
    """두 번의 결과를 나란히 놓는다. 저장해 둔 대화 기록을 지금의 검사로 다시 가려서, 검사를 고친 뒤에도 같은 잣대로 견준다."""
    rows = {}
    for label in (a, b):
        data = json.loads((ROOT / "evals" / "runs" / f"continue-{label}" / "summary.json").read_text())
        for r in data["results"]:
            sc = next(x for x in SCENARIOS if x["name"] == r["name"])
            verdict = judge(sc, r["log"], r["made"], r["nudged"]) if r["log"] else {}
            for k, v in verdict.items():
                if not k.startswith("_"):
                    got = rows.setdefault((r["name"], k), {}).setdefault(label, [0, 0])
                    got[0] += bool(v)
                    got[1] += 1
    print(f"| 장면 | 검사 | {a} | {b} |\n|---|---|---|---|")
    for (name, k), v in rows.items():
        print(f"| {name} | {k} | {'/'.join(map(str, v.get(a, ['-', '-'])))} | {'/'.join(map(str, v.get(b, ['-', '-'])))} |")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs", type=int, default=1)
    ap.add_argument("--saved-runs", type=int, help="예전 흐름 장면을 돌릴 횟수(기본: --runs 와 같다)")
    ap.add_argument("--label", default="run")
    ap.add_argument("--only")
    ap.add_argument("--model")
    ap.add_argument("--compare", nargs=2)
    ap.add_argument("--rejudge", help="이미 돌린 결과(이름)를 지금의 검사로 다시 채점해 summary 를 고쳐 쓴다(모델을 부르지 않는다)")
    ap.add_argument("--steward", action="store_true", help="로그인 직후처럼 뚝딱 담당이 사용 기록을 정리해 대화에 남긴 뒤에 시작한다")
    ap.add_argument("--stop-at-third", action="store_true", help="세 번째 말의 답까지만 본다(확인 카드를 누르지 않는다)")
    ap.add_argument("--teacher", choices=["newbie", "teacher", "veteran"], help="흉내 서버의 어느 선생님으로 할지(기본: 장면에 정해 둔 대로)")
    args = ap.parse_args()
    OPTIONS.update(steward=args.steward, stop_at_third=args.stop_at_third, teacher=args.teacher)
    if args.compare:
        return compare(*args.compare)
    if args.rejudge:
        return rejudge(args.rejudge)
    if args.model:
        os.environ["LLM_MODEL"] = args.model
    from sqlalchemy import create_engine, text

    with create_engine(f"postgresql+psycopg://{PG}/postgres", isolation_level="AUTOCOMMIT").connect() as c:
        for name in (DB, f"{DB}_dbos"):
            c.execute(text(f'drop database if exists "{name}" with (force)'))
        c.execute(text(f'create database "{DB}"'))
    from evals import tukddak_stub

    server, world = tukddak_stub.serve(0)
    os.environ.update(SUPABASE_URL=f"http://127.0.0.1:{server.server_address[1]}", SUPABASE_PUBLISHABLE_KEY="stub-key")
    from dbos import DBOS

    from app import db, llm, starter, steward, tools, workflows  # noqa: F401
    from app.config import settings
    from app.main import init_dbos

    if settings.llm_provider != "openai":
        sys.exit("실제 모델의 키가 없어요(.env 의 OPENAI_API_KEY). 이 평가는 실제 모델로만 뜻이 있어요.")
    db.init_schema()
    init_dbos()
    DBOS.launch()
    starter.ENABLED = False                        # 다른 담당의 모델 호출이 섞이지 않게
    steward.ENABLED = bool(args.steward)
    workflows.start_previews = lambda *a, **k: None
    scenarios = [s for s in SCENARIOS if not args.only or args.only in s["name"]]
    subject = llm.get_llm().name
    print(f"{subject} · 장면 {len(scenarios)}개 × {args.runs}회", flush=True)
    out: list[dict] = []
    folder = ROOT / "evals" / "runs" / f"continue-{args.label}"
    folder.mkdir(parents=True, exist_ok=True)
    for sc in scenarios:
        for run in range(args.saved_runs if sc["kind"] == "saved" and args.saved_runs is not None else args.runs):
            print(f"\n■ {sc['name']} ({run + 1}회차)", flush=True)
            try:
                res = run_scenario(sc, run, world)
            except Exception as e:  # noqa: BLE001
                import traceback

                traceback.print_exc()
                res = {"name": sc["name"], "run": run, "about": sc["about"], "kind": sc["kind"], "log": [], "made": False, "nudged": False, "verdict": {}, "segments": [],
                       "error": f"{type(e).__name__}: {e}"}
            out.append(res)
            for k, v in res["verdict"].items():
                print(f"   {v if k.startswith('_') else ('○' if v else '✕')} {k}", flush=True)
            (folder / "summary.json").write_text(json.dumps({"model": subject, "results": out}, ensure_ascii=False, indent=1, default=str))
            (folder / "summary.md").write_text(_md(args.label, subject, out))
    print(f"\n{folder}/summary.md", flush=True)
    DBOS.destroy()
    server.shutdown()
    os._exit(0)


if __name__ == "__main__":
    main()
