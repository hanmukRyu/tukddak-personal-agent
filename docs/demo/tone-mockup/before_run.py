"""말투 목업의 '비포'를 얻는다: 고른 장면의 선생님 말을 지금 비서에게 그대로 보내고 답을 받아 적는다.

실제 대화 모델을 부른다(장면마다 한 번). 채점 모델은 부르지 않는다. backend 폴더에서 돌린다:
    PA_ENV_FILE=/경로/.env .venv/bin/python ../docs/demo/tone-mockup/before_run.py --port 8931
- 선생님의 말은 PR #44 브랜치(origin/eval/teacher-chat-cases)의 evals/data/teacher_chat_cases.json 에서 읽는다. 이 브랜치에 그 파일을 옮겨 두지 않았다.
- 비서는 뚝딱 흉내 서버(포트 + 1000)에 이어진 채로 답한다. 실제 뚝딱 계정은 쓰지 않는다.
- 모델을 몇 번 불렀는지는 서버 기록에 남는 턴 기록(turn_log)에서 읽는다: 대화 모델을 부른 횟수와, 그 턴에서 다른 담당(웹 조회 등)이 모델을 부른 횟수.
결과: docs/demo/tone-mockup/before.json (지시문을 고친 뒤에는 --out fixed.json 으로 따로 적는다)
"""

from __future__ import annotations

import argparse
import json
import os
import re
import signal
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
BACKEND = HERE.parents[2] / "backend"
sys.path.insert(0, str(BACKEND))

CASES_REF = "origin/eval/teacher-chat-cases:backend/evals/data/teacher_chat_cases.json"
# (케이스 id, 보낼 선생님 말의 범위). "first" 는 첫 번째 선생님의 첫 말만 보낸다(뒤의 말은 팀의 답을 들은 뒤에 한 말이거나 다른 선생님의 말이다).
SCENES = ["group-108", "group-227", "group-226", "group-246", "group-042", "group-233", "direct-033"]
INVENTED = {"id": "invented-calendar", "text": "다음 주 수요일 오후 4시에 2학년 학부모 상담 일정 좀 넣어주세요~ 한 시간 정도 걸릴 것 같아요"}
# 같은 대화에서 이어서 하는 말. 받는 말("네")이 답마다 되풀이되는지 본다. 배포한 서버에서 일정을 두 번 이어 부탁했더니 두 답이 모두 같은 받는 말로 열렸다(2026-12-09).
FOLLOWUPS = {"invented-calendar": ["목요일 3시에 교무회의도 넣어줘", "금요일 2시에 동아리 회의도 넣어줘", "다음 주 수요일에 일정 뭐 있지?"]}


def first_say(case: dict) -> str:
    """첫 팀 답이 나오기 전까지, 질문한 선생님 본인이 한 말."""
    out = []
    for t in case["turns"]:
        if t["role"] == "team":
            break
        if t["speaker"] == "선생님":
            out.append(t["text"])
    return "\n".join(out)


def turn_rows(chunk: str) -> list[dict]:
    """서버 기록에서 턴 기록 줄을 읽는다(app/turnlog.py 의 LOG_MARK)."""
    return [json.loads(line.split("turn_log ", 1)[1]) for line in chunk.splitlines() if "turn_log {" in line]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, required=True)
    ap.add_argument("--out", default="before.json", help="받은 답을 적을 파일. 지시문을 고친 뒤의 답은 fixed.json 에 적는다")
    ap.add_argument("--only", nargs="*", help="이 장면만 돌린다")
    args = ap.parse_args()
    if os.getenv("PA_ENV_FILE"):
        from dotenv import load_dotenv

        load_dotenv(os.environ["PA_ENV_FILE"], override=False)
    os.environ["EVAL_PORT"] = str(args.port)
    cases = {c["id"]: c for c in json.loads(subprocess.run(["git", "show", CASES_REF], capture_output=True, text=True, check=True, cwd=BACKEND).stdout)}

    from evals.harness import Runner, Say, Scenario
    from evals.run import start_server
    from evals.tukddak_stub import TEACHER, serve

    log = Path(f"/tmp/pa-eval-server-{args.port}.log")
    offset = log.stat().st_size if log.exists() else 0
    stub, world = serve(args.port + 1000)
    token = world.issue(TEACHER, ttl=7 * 86400)["access_token"]
    model = os.getenv("LLM_MODEL", "gpt-6.1-terra")
    server = start_server(model, None, args.port, {"url": f"http://localhost:{args.port + 1000}", "token": token})
    runner = Runner(api=f"http://localhost:{args.port}", tukddak=world)
    st = runner.get("/api/status")
    out = {"model": st["llm"]["name"], "small_model": st["llm"]["small_model"], "persona_tone": runner.get("/api/settings")["persona_tone"], "scenes": []}
    try:
        todo = [(cid, first_say(cases[cid])) for cid in SCENES] + [(INVENTED["id"], INVENTED["text"])]
        todo = [t for t in todo if not args.only or t[0] in args.only]
        for cid, text in todo:
            sc = Scenario(id=cid, product="", title="", source="", reference="", expect="", steps=[Say(text), *[Say(more) for more in FOLLOWUPS.get(cid, [])]], rubric=(), events=[], tukddak={})
            t0 = time.time()
            mark = log.stat().st_size
            res = runner.run(sc)
            time.sleep(3)      # 답 뒤에 뒤따르는 모델 호출이 기록에 남을 시간을 준다
            turns = turn_rows(log.open("rb").read()[mark:].decode(errors="replace"))
            model_calls = sum(t.get("model_calls") or 0 for t in turns)
            side_calls = sum(int(v.get("calls") or 0) for t in turns for v in (t.get("side") or {}).values())
            said = [t for t in res.transcript if t["kind"] == "assistant"]
            reply = said[0] if said else {}
            followups = [{"teacher": more, "reply": t.get("text", ""), "tools": t.get("tools", [])} for more, t in zip(FOLLOWUPS.get(cid, []), said[1:])]
            tid = None
            threads = runner.get("/api/threads") or []
            msgs = runner.get(f"/api/threads/{threads[0]['id']}/messages") if threads else []
            out["scenes"].append({"id": cid, "teacher": text, "reply": reply.get("text", ""), "tools": reply.get("tools", []), "followups": followups,
                                  "messages": [{"role": m["role"], "content": m["content"], "meta_kind": (m.get("meta") or {}).get("kind")} for m in msgs or []],
                                  "approvals": [{"preview": a.get("preview"), "status": a.get("status")} for a in res.state.get("approvals", [])],
                                  "calendar": [{"title": e.get("title"), "start": e.get("start"), "end": e.get("end")} for e in res.state.get("calendar", {}).get("events", [])],
                                  "error": res.error, "seconds": round(time.time() - t0), "model_calls": model_calls, "side_model_calls": side_calls})
            print(cid, f"{round(time.time() - t0)}s", "대화 모델", model_calls, "다른 담당", side_calls, [t.get("name") for t in reply.get("tools", [])], res.error or "", flush=True)
            print("   ", reply.get("text", "").replace("\n", "\n    "), flush=True)
            for f in followups:
                print("  이어서:", f["teacher"], "→", f["reply"].replace("\n", " / "), flush=True)
    finally:
        time.sleep(2)
        os.killpg(server.pid, signal.SIGKILL)
        stub.shutdown()
    out["model_calls_total"] = sum(s["model_calls"] + s["side_model_calls"] for s in out["scenes"])
    (HERE / args.out).write_text(json.dumps(out, ensure_ascii=False, indent=1))
    print("모델을 부른 횟수:", out["model_calls_total"])


if __name__ == "__main__":
    main()
