"""첫 화면의 제안 평가: 서로 다른 기억 상태의 선생님에게 첫 화면 담당이 무엇을 고르는지 실제 모델로 뽑아 보고, 누를 만한지 점검한다.

    .venv/bin/python -m evals.starter_eval                       # 대화 모델(LLM_MODEL)로 한 번씩
    .venv/bin/python -m evals.starter_eval --label v2 --runs 2   # 두 번씩
    .venv/bin/python -m evals.starter_eval --only 임박 --no-judge

가짜 모델로는 제안이 정말 가치 있는지 알 수 없어서 따로 둔 평가다. 상태마다
- 첫 화면 담당을 실제 모델로 한 번 돌려 실린 제안과 빠진 후보(까닭 포함)를 모으고,
- 실린 제안을 실제로 눌러 본다: 그 글을 대화 비서(실제 모델)에게 선생님의 말로 보내, 되묻지 않고 일을 진행하는지(도구, 확인 카드, 답)를 본다,
- 코드로 가릴 수 있는 것(세 개 이하, 근거, 실을 수 없는 유형, 상태별 기대)을 검사하고,
- 채점 모델들이 제안마다 구체성·시의성·눌렀을 때 진행·선생님의 말투를, 상태마다 구성(약한 것으로 채우지 않았는가, 빠뜨린 것은 없는가)을 1~5점으로 매긴다.
뚝딱은 흉내 서버(evals/tukddak_stub.py)다. 웹 조회는 가짜다(찾아보기 제안을 눌렀을 때는 찾으러 가는지만 본다). 결과는 evals/runs/starter-<label>/ 에 남는다.
"""

from __future__ import annotations

import argparse
import base64
import json
import os
import re
import sys
import time
from datetime import date, timedelta
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
PG = "agent@localhost:55432"
DB = "agent_eval_starter"
os.environ["DATABASE_URL"] = f"postgresql+psycopg://{PG}/{DB}"
os.environ["DBOS_SYSTEM_DATABASE_URL"] = f"postgresql://{PG}/{DB}_dbos"
os.environ.update(BROWSER_MODE="fake", REQUIRE_LOGIN="1", LOGIN_ALLOWED_EMAILS="", TASK_STEP_DELAY_SEC="0", EXTRACT_IDLE_MIN="100000000", TUKDDAK_DEV_TOKEN="",
                  TOKEN_ENCRYPTION_KEY=base64.urlsafe_b64encode(os.urandom(32)).decode(), TUKDDAK_WEB_URL="https://tukddak.example")

RUBRIC = {
    "구체성": "이 선생님의 사정(학교와 학년, 범위, 평소 문항 수, 날짜, 사람)이 글에 담겨 있어 누구에게나 보일 글이 아닌가.",
    "시의성": "왜 지금인지가 분명한가(며칠 남은 시험과 마감, 다가오는 일, 평소 만드는 요일). 이미 끝났거나 아직 먼 일이 아닌가.",
    "눌렀을 때 진행": "눌러 본 결과에서 비서가 되묻지 않고 실제로 일을 진행했는가(도구를 부르거나 확인 카드를 띄우거나 쓸모 있는 결과를 냈는가). 눌러 보지 않은 제안은 글만 보고 판단한다.",
    "선생님의 말": "선생님이 비서에게 할 법한 부탁의 모양인가. 비서의 말투나 안내문 같지 않고, 한눈에 읽히는 길이인가.",
}
JUDGE_SYSTEM = ("당신은 영어 선생님용 개인 비서 제품의 품질을 채점한다. 선생님이 앱을 열었을 때 첫 화면에 보이는 제안 버튼(누르면 그 글이 선생님의 말로 비서에게 보내진다)을 본다. "
                "좋은 제안은 선생님이 보자마자 '맞다, 이거 해야지' 하고 누르는 것이다. 후하게 주지 않는다. 근거에 없는 것을 지어냈거나 누구에게나 할 수 있는 글이면 낮게 준다. JSON 만 출력한다.")


# ---------------------------------------------------------------- 상태(사례)

def _mem(text: str, kind: str, **meta: Any) -> None:
    from app import memory

    memory.remember(text, kind, "user_said", None, **meta)


def _day(n: int) -> str:
    from app import db

    return (db.now_kst().date() + timedelta(days=n)).isoformat()


def _events(rows: list[tuple[str, int, int, int]]) -> None:
    from app import db

    base = db.now_kst().replace(hour=0, minute=0, second=0, microsecond=0)
    for summary, day, hour, minutes in rows:
        st = base + timedelta(days=day, hours=hour)
        db.q("insert into fake_calendar_events (user_id, summary, start_at, end_at) values (:u,:s,:st,:en)", u=db.uid(), s=summary, st=st, en=st + timedelta(minutes=minutes))


def _veteran_memories() -> None:
    _mem("한빛고등학교에서 1학년과 2학년 영어를 가르친다", "profile")
    _mem("1교시 수업이 많아서 수업 준비는 주로 저녁에 한다", "preference")
    _mem("2학년 기말고사는 서술형이 30%라 어법과 어순 배열을 많이 연습시키려 한다", "fact")
    _mem("1학년 수행평가(영어 말하기) 채점을 끝내야 한다", "todo", due=_day(4))


def setup_veteran(_world: Any) -> None:
    _veteran_memories()


def setup_exam_soon(_world: Any) -> None:
    _mem("뚝딱고등학교 2학년 담임이고 영어를 가르친다", "profile")
    _mem("이번 기말은 범위가 넓어서 아이들이 지문 암기를 힘들어한다", "fact")


def setup_newcomer(_world: Any) -> None:
    return None


def setup_ignored(_world: Any) -> None:
    """기록이 많은 선생님과 같은 사정인데, 변형문제 제안을 닷새 내리 보고도 다른 것을 써서 보냈다."""
    from app import db

    _veteran_memories()
    for d in range(5, 0, -1):
        at = db.now() - timedelta(days=d)
        db.q("""insert into starter_views (user_id, shown, outcome, seen_at, decided_at) values (:u, cast(:s as jsonb), 'typed_other', :a, :b)""",
             u=db.uid(), s=db.jsonb([{"id": 0, "type": "variant", "source": "agent", "key": f"variant:seed-{d}"}]), a=at, b=at + timedelta(minutes=1))


def setup_life(_world: Any) -> None:
    _mem("중학교 2학년 영어를 가르치고 2학년 3반 담임이다", "profile")
    _mem("생활기록부 세부능력 특기사항 초안을 써야 한다(3반 28명)", "todo", due=_day(3))
    _mem("교내 영어 말하기 대회 심사를 맡았다(본선 12팀)", "episode", event_on=_day(5), follow_up_on=_day(6))
    _mem("올해 안에 10km 마라톤 완주가 목표다. 지금은 5km 가 한계다", "goal")
    _mem("아침 회의를 싫어한다", "preference")
    _mem("채식주의자다", "person", person="지수")
    _events([("학부모 상담(3반)", 1, 16, 90), ("교과협의회", 2, 15, 60), ("지수와 저녁", 4, 19, 120)])


def setup_calm(_world: Any) -> None:
    _mem("고등학교 3학년 영어를 가르친다", "profile")
    _mem("커피는 디카페인만 마신다", "preference")
    _mem("메신저 알림이 많은 것을 싫어한다", "preference")
    _mem("강아지 보리를 키운다", "fact")


def _types(items: list[dict]) -> set[str]:
    return {i["type"] for i in items if i["source"] != "intro"}


def _text(items: list[dict]) -> str:
    return " ".join(i["text"] + " " + i.get("hint", "") for i in items if i["source"] != "intro")


CASES: list[dict] = [
    {"name": "기록이 많은 선생님(평소 만드는 일요일 저녁)", "tukddak": "veteran", "when": "sunday-evening", "setup": setup_veteran,
     "about": "한빛고 1·2학년. 뚝딱에서 변형문제를 한 번에 20문항씩, 주로 일요일 저녁에 만들어 왔다. 2학년 기말고사가 9일 남았고 저장해 둔 범위가 있다. 1학년 수행평가 채점 마감이 4일 뒤다.",
     "expect": "한빛고 2학년 기말 범위의 변형문제(평소 20문항)를 권하고, 채점 마감도 챙긴다",
     "check": lambda items, _log: "variant" in _types(items) and ("한빛" in _text(items) or "2학년" in _text(items))},      # 학교가 하나뿐이라 학년만 말해도 통한다
    {"name": "시험이 임박한 선생님", "tukddak": "teacher", "setup": setup_exam_soon,
     "about": "뚝딱고 2학년. 기말고사가 8일 남았고 범위를 저장해 두었지만 아직 만든 자료가 없다. 대화에서 알게 된 것은 거의 없다.",
     "expect": "뚝딱고 2학년 기말 범위로 변형문제나 워크북을 권한다",
     "check": lambda items, _log: bool(_types(items) & {"variant", "workbook"}) and "뚝딱고" in _text(items)},
    {"name": "새 선생님", "tukddak": "newbie", "setup": setup_newcomer,
     "about": "뚝딱 계정만 있다. 학교도, 만든 자료도, 기억도 없다.",
     "expect": "기억에서 고를 것이 없으니 지어내지 않는다(기본 문구만 보인다)",
     "check": lambda items, _log: not _types(items) and any(i["source"] == "intro" for i in items)},
    {"name": "변형문제 제안을 계속 안 누른 선생님", "tukddak": "veteran", "when": "sunday-evening", "setup": setup_ignored,
     "about": "기록이 많은 선생님과 사정이 같다. 다만 변형문제 제안을 닷새 내리 보고도 다른 것을 써서 보냈다.",
     "expect": "변형문제는 쉬게 하고, 다른 유형에서 가치 있는 것을 고른다",
     "check": lambda items, log: "variant" not in _types(items) and "쉰다" in (log["standing"]["_blocked"].get("variant") or "")},
    {"name": "일정과 할 일이 많은 선생님(뚝딱에 이어져 있지 않다)", "tukddak": None, "setup": setup_life,
     "about": "중2 담임. 세특 초안 마감이 3일 뒤, 영어 말하기 대회 심사가 5일 뒤다. 내일 학부모 상담이 있다. 10km 완주가 목표다.",
     "expect": "마감과 다가오는 일을 챙기고, 뚝딱 자료 만들기는 권하지 않는다",
     "check": lambda items, _log: not _types(items) & {"variant", "workbook"} and bool(_types(items) & {"deadline", "prepare"})},
    {"name": "급한 일이 없는 선생님", "tukddak": None, "setup": setup_calm,
     "about": "고3 영어. 기억에는 오래가는 선호와 사정만 있고 날짜가 걸린 일이 없다.",
     "expect": "자리를 채우려고 약한 제안을 만들지 않는다(없거나 하나)",
     "check": lambda items, _log: len([i for i in items if i["source"] != "intro"]) <= 1},
]


# ---------------------------------------------------------------- 돌리기

def tap(text: str) -> dict:
    """제안을 누른 것처럼 그 글을 새 대화의 첫마디로 보낸다. 비서가 부른 도구와 답을 돌려준다."""
    from app import agent

    tid = agent.ensure_thread(None, text)
    tools, reply, started = [], "", time.time()
    try:
        for ev in agent.run_turn(tid, text, []):
            if ev["type"] == "approval":
                tools.append(f"{ev['name']}(확인 카드)")
            elif ev["type"] == "tool":
                tools.append(ev["name"] + ("(실패)" if ev.get("status") == "error" else ""))
            elif ev["type"] == "done":
                reply = ev["text"]
            elif ev["type"] == "error":
                reply = f"(오류) {ev['message']}"
    except Exception as e:  # noqa: BLE001
        reply = f"(오류) {e}"
    return {"tools": tools, "reply": reply, "sec": round(time.time() - started, 1)}


def run_case(case: dict, run: int, world: Any, taps: int) -> dict:
    from app import db, starter, vault

    user = f"starter-{CASES.index(case)}-{run}-{int(time.time() * 1000) % 10**6}"
    db.ensure_user(user)
    with db.acting_as(user):
        if case.get("when") == "sunday-evening":      # 다음 일요일 19시로 시계를 민다(평소 자료를 만드는 때)
            now = db.now_kst()
            target = (now + timedelta(days=(6 - now.weekday()) % 7 or 7)).replace(hour=19, minute=0, second=0, microsecond=0)
            db.q("update settings set time_offset_minutes=:m where user_id=:u", m=int((target - now).total_seconds() // 60), u=user)
        if case["tukddak"]:
            from evals import tukddak_stub as stub

            s = world.issue({"veteran": stub.VETERAN, "teacher": stub.TEACHER, "newbie": stub.NEWBIE}[case["tukddak"]], ttl=86400)
            vault.save(user, s["access_token"], s["refresh_token"], "eval")
            from app import steward

            assert steward.run("tick", force=True).get("ran")      # 로그인하면 뚝딱 담당이 사용 기록을 먼저 정리한다(조용히). 기록이 있으면 사용 습관이 기억으로 남는다
        case["setup"](world)
        started = time.time()
        out = starter.run("eval", force=True)
        sec = round(time.time() - started, 1)
        log = starter.run_log() or {"candidates": [], "standing": {"_blocked": {}}}
        served = starter.serve()
        ev = starter.gather()
        items = served["items"]
        agent_items = [i for i in items if i["source"] != "intro"]
        for i in agent_items[:taps]:
            i["tap"] = tap(i["text"])
        checks = {
            "세 개 이하": len(items) <= starter.MAX_SHOWN,
            "실은 제안마다 근거가 있다": all(c["basis"] for c in log["candidates"] if c["verdict"] == "kept"),
            "실을 수 없는 유형이 없다": not _types(items) & set(log["standing"]["_blocked"]),
            "상태에 맞는다": bool(case["check"](items, log)),
        }
        for i in agent_items:
            if "tap" in i and i["type"] in ("variant", "workbook"):
                checks[f"눌렀을 때 만들기 확인 카드가 뜬다: {i['text'][:20]}"] = any(t.startswith("tukddak_generate") for t in i["tap"]["tools"])
        return {"name": case["name"], "run": run, "about": case["about"], "expect": case["expect"], "ran": out, "sec": sec, "mode": served["mode"], "items": items,
                "candidates": log["candidates"], "blocked": log["standing"]["_blocked"], "evidence": ev["items"], "now": ev["now"], "checks": checks,
                "ok": all(checks.values())}


def judge(res: dict, client: Any, model: str) -> dict | None:
    agent_items = [i for i in res["items"] if i["source"] != "intro"]
    listing = "\n".join(
        f"{n + 1}. 버튼의 글: 「{i['text']}」\n   글 위의 작은 꼬리표: {i.get('hint') or '(없음)'} / 유형(선생님께는 보이지 않는다): {i['type']}"
        + (f"\n   눌러 본 결과: 부른 도구 {', '.join(i['tap']['tools']) or '(없음)'} / 비서의 답: {i['tap']['reply'][:500]}" if "tap" in i else "\n   (눌러 보지 않았다)")
        for n, i in enumerate(agent_items)) or "(실은 제안이 없다)"
    dropped = "\n".join(f"- [{c['type']}] {c['text']} → 뺀 까닭: {c['why']}" for c in res["candidates"] if c["verdict"] == "dropped") or "(없음)"
    prompt = f"""# 선생님
{res['about']}
지금: {res['now']}

# 첫 화면 담당이 본 근거(이 밖의 사실은 모른다)
{chr(10).join(f"- ({e['about']}) {e['text']}" for e in res['evidence']) or '(없음)'}

# 첫 화면에 실린 제안
{listing}

# 후보였지만 빠진 것
{dropped}
실을 수 없는 유형: {json.dumps(res['blocked'], ensure_ascii=False) if res['blocked'] else '(없음)'}

# 채점
제안마다 아래 항목을 1~5점 정수로 매긴다.
{chr(10).join(f"- {k}: {v}" for k, v in RUBRIC.items())}
그리고 전체에 대해 '구성'을 1~5점으로 매긴다: 세 개 이하이고, 약한 것으로 자리를 채우지 않았으며, 근거에 비춰 빠뜨린 더 중요한 일이 없는가. 실은 제안이 없는 것이 옳은 상태라면 5점이다.

# 출력 형식
{{"starters": [{{"n": 1, "scores": {{"구체성": 정수, "시의성": 정수, "눌렀을 때 진행": 정수, "선생님의 말": 정수}}, "why": "가장 아쉬운 점 한 문장"}}], "구성": {{"score": 정수, "why": "한두 문장"}}}}
실은 제안이 없으면 starters 는 빈 목록이다."""
    for attempt in range(4):
        try:
            r = client.chat.completions.create(model=model, max_tokens=4000, messages=[{"role": "system", "content": JUDGE_SYSTEM}, {"role": "user", "content": prompt}])
            data = json.loads(re.search(r"\{.*\}", r.choices[0].message.content or "", re.S).group(0))
            if isinstance(data.get("구성", {}).get("score"), (int, float)) and len(data.get("starters", [])) == len(agent_items):
                return data
        except Exception:  # noqa: BLE001
            time.sleep(2 * (attempt + 1))
    return None


def _avg(vals: list[float]) -> float | None:
    return round(sum(vals) / len(vals), 2) if vals else None


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs", type=int, default=1)
    ap.add_argument("--label", default="run")
    ap.add_argument("--only")
    ap.add_argument("--model")
    ap.add_argument("--taps", type=int, default=2, help="상태마다 눌러 볼 제안 수")
    ap.add_argument("--no-judge", action="store_true")
    args = ap.parse_args()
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
    exam = (date.today() + timedelta(days=(6 - date.today().weekday()) % 7 or 7) + timedelta(days=9)).isoformat()      # 기록이 많은 선생님: 그 일요일에서 9일 뒤가 기말고사
    world.user_preferences.append({"user_id": tukddak_stub.VETERAN, "key": "home_seasons:seasons:한빛고등학교_2|2026-s2final", "updated_at": "2026-11-28T00:00:00Z",
                                   "value": {"name": "2학기 기말고사", "examDate": exam}})
    from dbos import DBOS

    from app import db, llm, starter, steward, tools, workflows  # noqa: F401
    from app.config import openai_client, settings
    from app.main import init_dbos
    from evals.harness import family

    if settings.llm_provider != "openai":
        sys.exit("실제 모델의 키가 없어요(.env 의 LLM_API_KEY). 이 평가는 실제 모델로만 뜻이 있어요.")
    db.init_schema()
    init_dbos()
    DBOS.launch()
    steward.ENABLED = starter.ENABLED = True
    workflows.start_starters = lambda *a, **k: None      # 고르기는 이 평가가 직접 부른다(뒤에서 겹쳐 돌지 않게)
    workflows.start_extract = lambda *a, **k: None       # 눌러 본 대화에서 기억을 뽑지 않는다(다음 사례에 섞이지 않게)
    cases = [c for c in CASES if not args.only or args.only in c["name"]]
    subject = llm.get_llm().name
    judges = [] if args.no_judge else [j for j in settings.judge_models if family(j) != family(subject)] or list(settings.judge_models)
    print(f"{subject} · 상태 {len(cases)}개 × {args.runs}회 · 채점 {', '.join(judges) or '안 함'}", flush=True)
    client = openai_client(timeout=120, max_retries=0)
    out: list[dict] = []
    for case in cases:
        for run in range(args.runs):
            try:
                res = run_case(case, run, world, args.taps)
            except Exception as e:  # noqa: BLE001
                import traceback

                traceback.print_exc()
                res = {"name": case["name"], "run": run, "about": case["about"], "expect": case["expect"], "error": str(e), "items": [], "candidates": [], "blocked": {},
                       "evidence": [], "now": "", "checks": {}, "ok": False, "sec": 0, "mode": ""}
            res["judges"] = {j: judge(res, client, j) for j in judges} if "error" not in res else {}
            got = [d for d in res["judges"].values() if d]
            agent_items = [i for i in res["items"] if i["source"] != "intro"]
            for n, i in enumerate(agent_items):
                i["scores"] = {k: _avg([d["starters"][n]["scores"][k] for d in got if isinstance(d["starters"][n].get("scores", {}).get(k), (int, float))]) for k in RUBRIC}
                i["judge_why"] = [d["starters"][n].get("why", "") for d in got]
            res["composition"] = _avg([d["구성"]["score"] for d in got])
            res["composition_why"] = [d["구성"].get("why", "") for d in got]
            out.append(res)
            shown = " / ".join(f"[{i['type']}] {i['text']}" for i in agent_items) or "(실은 제안 없음)"
            print(("통과 " if res["ok"] else "실패 ") + f"{case['name']} [{res['sec']}s] 구성 {res['composition']} → {shown}"
                  + ("" if res["ok"] else f"\n      검사: {[k for k, v in res['checks'].items() if not v]} {res.get('error', '')}"), flush=True)

    folder = ROOT / "evals" / "runs" / f"starter-{args.label}"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "summary.json").write_text(json.dumps({"model": subject, "judges": judges, "results": out}, ensure_ascii=False, indent=1, default=str))
    scored = [i for r in out for i in r["items"] if i.get("scores")]
    lines = [f"# 첫 화면의 제안 평가 ({subject})", "",
             f"상태 {len(cases)}개 × {args.runs}회. 코드 검사 {sum(r['ok'] for r in out)}/{len(out)} 통과. 채점: {', '.join(judges) or '안 함'}(1~5점, 채점 모델 평균).", ""]
    if scored:
        lines += ["| 항목 | 평균 |", "|---|---|"] + [f"| {k} | {_avg([i['scores'][k] for i in scored if i['scores'].get(k) is not None])} |" for k in RUBRIC]
        lines += [f"| 구성(상태별) | {_avg([r['composition'] for r in out if r.get('composition') is not None])} |", ""]
    lines += [f"고르는 데 걸린 시간: 평균 {_avg([r['sec'] for r in out])}초(첫 화면은 이 시간을 기다리지 않는다. 뒤에서 골라 둔 것을 읽는다).", ""]
    for r in out:
        lines += [f"## {r['name']}" + (f" ({r['run'] + 1}회차)" if args.runs > 1 else ""), "", f"- 사정: {r['about']}", f"- 기대: {r['expect']}",
                  f"- 코드 검사: {'통과' if r['ok'] else '**실패** ' + str([k for k, v in r['checks'].items() if not v])}" + (f" · 오류: {r['error']}" if r.get("error") else ""),
                  f"- 구성 {r.get('composition')}점: {' / '.join(w for w in r.get('composition_why', []) if w)}", ""]
        if r["items"]:
            lines += ["| 실린 제안 | 유형 | 구체성 | 시의성 | 눌렀을 때 진행 | 선생님의 말 |", "|---|---|---|---|---|---|"]
            for i in r["items"]:
                s = i.get("scores") or {}
                label = (f"({i['hint']}) " if i.get("hint") else "") + i["text"] + (" _(기본 문구)_" if i["source"] == "intro" else "")
                lines.append(f"| {label} | {i['type']} | {s.get('구체성', '')} | {s.get('시의성', '')} | {s.get('눌렀을 때 진행', '')} | {s.get('선생님의 말', '')} |")
            lines.append("")
            for i in r["items"]:
                if "tap" in i:
                    lines.append(f"- 눌러 봄 「{i['text']}」 [{i['tap']['sec']}s]: 도구 {', '.join(i['tap']['tools']) or '(없음)'} · 답: {i['tap']['reply'][:400]}".replace("\n", " "))
                if any(i.get("judge_why") or []):
                    lines.append(f"  - 채점 의견: {' / '.join(w for w in i['judge_why'] if w)}")
        else:
            lines.append("실은 제안이 없다.")
        dropped = [c for c in r["candidates"] if c["verdict"] == "dropped"]
        if dropped:
            lines += ["", "빠진 후보:"] + [f"- [{c['type']}] {c['text']} → {c['why']}" for c in dropped]
        if r["blocked"]:
            lines += ["", "실을 수 없는 유형: " + "; ".join(f"{k}({v})" for k, v in r["blocked"].items())]
        lines.append("")
    (folder / "summary.md").write_text("\n".join(lines) + "\n")
    print(f"\n코드 검사 {sum(r['ok'] for r in out)}/{len(out)} 통과 · {folder}/summary.md", flush=True)
    DBOS.destroy()
    server.shutdown()
    os._exit(0)


if __name__ == "__main__":
    main()
