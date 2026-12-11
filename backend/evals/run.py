"""참고 시나리오 세트를 돌리고 채점한다.

사용법 (backend 폴더에서. 서버는 이 스크립트가 지정한 모델로 직접 띄운다):
    .venv/bin/python -m evals.run --label after-terra --model gpt-6.1-terra --runs 3
    .venv/bin/python -m evals.run --label try --only dot-recipe-followup --runs 1
    .venv/bin/python -m evals.run --set teacher-chat --list                                    # 선생님 대화 케이스(evals/teacher_chat.py). 고른 것만 보여 준다
    .venv/bin/python -m evals.run --set teacher-chat --topic 요금·크레딧 --label teacher-chat-credit --runs 1
결과: evals/runs/<label>/summary.json, summary.md, <시나리오>/<회차>.md
"""

from __future__ import annotations

import argparse
import json
import os
import signal
import subprocess
import sys
import time
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from evals.harness import Runner, judge, render, state_summary  # noqa: E402

PG = "agent@localhost:55432"


def start_server(model: str, effort: str | None, port: int, tukddak: dict | None = None) -> subprocess.Popen:
    """평가용 서버를 띄운다. 8787 은 데모 DB(agent)를, 다른 포트는 포트별 DB 를 써서 여러 평가를 동시에 돌릴 수 있다.
    tukddak 을 주면 서버가 뚝딱 흉내 서버에 이어진다({"url", "token"}). 로그인을 끈 서버라 개발용 토큰으로 붙는다."""
    pids = subprocess.run(["lsof", "-ti", f"tcp:{port}"], capture_output=True, text=True).stdout.split()
    for pid in pids:
        subprocess.run(["kill", "-9", pid], check=False)
    time.sleep(1)
    env = {**os.environ, "LLM_MODEL": model, "TASK_STEP_DELAY_SEC": "0", "EXTRACT_IDLE_MIN": "100000000",
           "PUBLIC_BASE_URL": f"http://localhost:{port}"}
    if port != 8787:
        name = f"agent_eval_{port}"
        from sqlalchemy import create_engine, text

        with create_engine(f"postgresql+psycopg://{PG}/postgres", isolation_level="AUTOCOMMIT").connect() as c:
            if not c.execute(text("select 1 from pg_database where datname=:n"), {"n": name}).first():
                c.execute(text(f'create database "{name}"'))
        env["DATABASE_URL"] = f"postgresql+psycopg://{PG}/{name}"
        env["DBOS_SYSTEM_DATABASE_URL"] = f"postgresql://{PG}/{name}_dbos"
    if effort:
        env["LLM_REASONING_EFFORT"] = effort
    if tukddak:
        env.update(SUPABASE_URL=tukddak["url"], SUPABASE_PUBLISHABLE_KEY="stub-key", TUKDDAK_DEV_TOKEN=tukddak["token"], REQUIRE_LOGIN="",
                   GENERATION_POLL_SEC="1", GENERATION_REFUND_WAIT_SEC="4", TUKDDAK_WEB_URL="https://tukddak.example")
    log = open(f"/tmp/pa-eval-server-{port}.log", "a")
    p = subprocess.Popen([str(ROOT / ".venv/bin/uvicorn"), "app.main:app", "--port", str(port)], cwd=ROOT, env=env,
                         stdout=log, stderr=log, start_new_session=True)
    for _ in range(80):
        try:
            if httpx.get(f"http://localhost:{port}/api/status", timeout=2).status_code == 200:
                return p
        except Exception:  # noqa: BLE001
            pass
        time.sleep(0.5)
    raise RuntimeError(f"서버가 뜨지 않았어요 (/tmp/pa-eval-server-{port}.log)")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--label")
    ap.add_argument("--model", default="gpt-6.1-terra")
    ap.add_argument("--effort", default=None)
    ap.add_argument("--runs", type=int, default=3)
    ap.add_argument("--only", nargs="*")
    ap.add_argument("--no-judge", action="store_true")
    ap.add_argument("--port", type=int, default=8787)
    ap.add_argument("--set", choices=("reference", "teacher-chat"), default="reference",
                    help="reference: 참고 시나리오(evals/scenarios.py), teacher-chat: 선생님과 실제로 주고받은 대화에서 뽑은 케이스(evals/teacher_chat.py)")
    ap.add_argument("--topic", help="teacher-chat 에서 주제로 고르기(예: 요금·크레딧)")
    ap.add_argument("--needs", help="teacher-chat 에서 답하는 데 필요한 것으로 고르기(product_knowledge, account_state, time_bound, human_action)")
    ap.add_argument("--list", action="store_true", help="고른 시나리오만 보여 주고 끝낸다. 서버도 모델도 쓰지 않는다")
    args = ap.parse_args()
    if not args.list and not args.label:
        ap.error("--label 이 필요하다")
    if args.set != "teacher-chat" and (args.topic or args.needs):
        ap.error("--topic 과 --needs 는 --set teacher-chat 과 함께 쓴다")
    os.environ["EVAL_PORT"] = str(args.port)   # 시나리오 속 데모 페이지 주소가 이 서버를 가리키게
    if args.set == "teacher-chat":
        from evals import teacher_chat

        if args.topic and args.topic not in teacher_chat.TOPICS:
            ap.error(f"--topic 은 {', '.join(teacher_chat.TOPICS)} 가운데 하나다")
        if args.needs and args.needs not in teacher_chat.NEEDS:
            ap.error(f"--needs 는 {', '.join(teacher_chat.NEEDS)} 가운데 하나다")
        SCENARIOS = teacher_chat.scenarios(topic=args.topic, needs=args.needs)
    else:
        from evals.scenarios import SCENARIOS
    if args.list:
        chosen = [s for s in SCENARIOS if not args.only or s.id in args.only]
        for s in chosen:
            print(f"{s.id}\t{s.title}")
        print(f"{len(chosen)}개")
        return

    from app.config import openai_client, settings

    # 옛 코드(기준선)를 새 평가 도구로 돌릴 때는 설정에 채점단 항목이 없으므로 기본값을 쓴다.
    JUDGES = getattr(settings, "judge_models", ("anthropic/claude-sonnet-5-5", "google/gemini-3.1-pro-preview", "openai/gpt-6.1-sol"))

    out = ROOT / "evals" / "runs" / args.label
    out.mkdir(parents=True, exist_ok=True)
    scenarios = [s for s in SCENARIOS if not args.only or s.id in args.only]
    # 뚝딱 장면을 위해 흉내 서버를 함께 띄운다(포트는 평가 서버 + 1000). 뚝딱 장면이 아닐 때는 닫아 둔다.
    from evals.tukddak_stub import TEACHER, serve

    stub, world = serve(args.port + 1000)
    token = world.issue(TEACHER, ttl=7 * 86400)["access_token"]
    server = start_server(args.model, args.effort, args.port, {"url": f"http://localhost:{args.port + 1000}", "token": token})
    runner = Runner(api=f"http://localhost:{args.port}", tukddak=world)
    client = openai_client(timeout=120, max_retries=0)   # 채점은 judge_text 가 스스로 다시 시도한다
    st = runner.get("/api/status")
    s = runner.get("/api/settings")
    persona = f"이름 '{s['persona_name']}'. {s['persona_tone']}"
    summary = {"label": args.label, "model": st["llm"]["name"], "small_model": st["llm"]["small_model"],
               "judge": ", ".join(JUDGES) + " (시험 대상과 같은 계열 제외 평균)", "runs": args.runs, "scenarios": []}
    try:
        for sc in scenarios:
            rows = []
            for n in range(1, args.runs + 1):
                t0 = time.time()
                res = runner.run(sc)
                by_judge: dict = {}
                if not args.no_judge and res.error is None:
                    persona_now = runner.get("/api/settings")
                    by_judge = judge(res, client, JUDGES, st["llm"]["name"],
                                     f"이름 '{persona_now['persona_name']}'. {persona_now['persona_tone']}" if persona_now else persona)
                d = out / sc.id
                d.mkdir(exist_ok=True)
                body = render(res) + "\n" + state_summary(res) + "\n\n## 코드 검사\n" + "\n".join(
                    f"- {'통과' if c['pass'] else '실패'}: {c['name']} {c['detail']}" for c in res.checks)
                body += "\n\n## 채점\n" + "\n".join(f"- {k}: {v.get('score')} — {v.get('why')}" for k, v in res.scores.items())
                body += f"\n- 한마디: {res.judge_comment}\n- 채점 모델별: {json.dumps(by_judge, ensure_ascii=False)}\n" + (f"\n## 오류\n{res.error}\n" if res.error else "")
                (d / f"{n}.md").write_text(body)
                (d / f"{n}.json").write_text(json.dumps({"transcript": res.transcript, "checks": res.checks, "scores": res.scores, "by_judge": by_judge,
                                                         "comment": res.judge_comment, "error": res.error}, ensure_ascii=False, indent=1, default=str))
                row = {"run": n, "pass": res.passed(), "score": res.mean_score(), "error": res.error,
                       "failed_checks": [c["name"] for c in res.checks if not c["pass"]],
                       "scores": {k: v.get("score") for k, v in res.scores.items()}, "by_judge": by_judge, "comment": res.judge_comment,
                       "seconds": round(time.time() - t0)}
                rows.append(row)
                print(f"{sc.id} #{n}: {'PASS' if row['pass'] else 'FAIL'} 점수 {row['score']} ({row['seconds']}s) "
                      f"{row['failed_checks'] or ''} {res.error or ''}", flush=True)
            scores = [r["score"] for r in rows if r["score"] is not None]
            items: dict[str, list[int]] = {}
            for r in rows:
                for k, v in r["scores"].items():
                    if isinstance(v, (int, float)):
                        items.setdefault(k, []).append(v)
            summary["scenarios"].append({
                "id": sc.id, "product": sc.product, "title": sc.title, "source": sc.source,
                "all_pass": all(r["pass"] for r in rows), "passes": sum(r["pass"] for r in rows),
                "mean": round(sum(scores) / len(scores), 2) if scores else None,
                "item_means": {k: round(sum(v) / len(v), 2) for k, v in items.items()},
                "min_item": min((min(v) for v in items.values()), default=None), "runs": rows})
            (out / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2))
    finally:
        os.killpg(server.pid, signal.SIGKILL)
    write_md(summary, out)


def write_md(summary: dict, out: Path) -> None:
    sc = summary["scenarios"]
    means = [s["mean"] for s in sc if s["mean"] is not None]
    lines = [f"# 평가 결과: {summary['label']}", "",
             f"- 대화 모델: {summary['model']} / 보조 모델: {summary['small_model']} / 채점 모델: {summary['judge']}",
             f"- 시나리오 {len(sc)}개 × {summary['runs']}회",
             f"- 코드 검사 전부 통과한 시나리오: {sum(s['all_pass'] for s in sc)}/{len(sc)}",
             f"- 채점 평균: {round(sum(means) / len(means), 2) if means else '-'} (가장 낮은 항목 점수 {min((s['min_item'] for s in sc if s['min_item'] is not None), default='-')})",
             "", "| 시나리오 | 제품 | 통과 | 평균 | 가장 낮은 항목 | 한마디 |", "|---|---|---|---|---|---|"]
    for s in sc:
        low = min(s["item_means"].items(), key=lambda kv: kv[1]) if s["item_means"] else ("-", "-")
        lines.append(f"| {s['id']} | {s['product']} | {s['passes']}/{summary['runs']} | {s['mean']} | {low[0]} {low[1]} | {(s['runs'][-1]['comment'] or '')[:90]} |")
    (out / "summary.md").write_text("\n".join(lines) + "\n")
    print("\n".join(lines[2:6]))


if __name__ == "__main__":
    main()
