"""참고 시나리오 세트를 돌리고 채점한다.

사용법 (backend 폴더에서. 서버는 이 스크립트가 지정한 모델로 직접 띄운다):
    .venv/bin/python -m evals.run --label after-terra --model gpt-6.1-terra --runs 3
    .venv/bin/python -m evals.run --label try --only dot-recipe-followup --runs 1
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
from evals.scenarios import SCENARIOS  # noqa: E402


def start_server(model: str, effort: str | None) -> subprocess.Popen:
    subprocess.run(["pkill", "-f", "uvicorn app.main:app"], check=False)
    time.sleep(1)
    env = {**os.environ, "LLM_MODEL": model, "TASK_STEP_DELAY_SEC": "0", "EXTRACT_IDLE_MIN": "100000000"}
    if effort:
        env["LLM_REASONING_EFFORT"] = effort
    log = open("/tmp/pa-eval-server.log", "a")
    p = subprocess.Popen([str(ROOT / ".venv/bin/uvicorn"), "app.main:app", "--port", "8787"], cwd=ROOT, env=env,
                         stdout=log, stderr=log, start_new_session=True)
    for _ in range(80):
        try:
            if httpx.get("http://localhost:8787/api/status", timeout=2).status_code == 200:
                return p
        except Exception:  # noqa: BLE001
            pass
        time.sleep(0.5)
    raise RuntimeError("서버가 뜨지 않았어요 (/tmp/pa-eval-server.log)")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--label", required=True)
    ap.add_argument("--model", default="gpt-6.1-terra")
    ap.add_argument("--effort", default=None)
    ap.add_argument("--runs", type=int, default=3)
    ap.add_argument("--only", nargs="*")
    ap.add_argument("--no-judge", action="store_true")
    args = ap.parse_args()

    from app.config import openai_client, settings

    out = ROOT / "evals" / "runs" / args.label
    out.mkdir(parents=True, exist_ok=True)
    scenarios = [s for s in SCENARIOS if not args.only or s.id in args.only]
    server = start_server(args.model, args.effort)
    runner = Runner()
    client = openai_client(timeout=180)
    st = runner.get("/api/status")
    s = runner.get("/api/settings")
    persona = f"이름 '{s['persona_name']}'. {s['persona_tone']}"
    summary = {"label": args.label, "model": st["llm"]["name"], "small_model": st["llm"]["small_model"],
               "judge": settings.judge_model, "runs": args.runs, "scenarios": []}
    try:
        for sc in scenarios:
            rows = []
            for n in range(1, args.runs + 1):
                t0 = time.time()
                res = runner.run(sc)
                if not args.no_judge and res.error is None:
                    persona_now = runner.get("/api/settings")
                    judge(res, client, settings.judge_model, f"이름 '{persona_now['persona_name']}'. {persona_now['persona_tone']}" if persona_now else persona)
                d = out / sc.id
                d.mkdir(exist_ok=True)
                body = render(res) + "\n" + state_summary(res) + "\n\n## 코드 검사\n" + "\n".join(
                    f"- {'통과' if c['pass'] else '실패'}: {c['name']} {c['detail']}" for c in res.checks)
                body += "\n\n## 채점\n" + "\n".join(f"- {k}: {v.get('score')} — {v.get('why')}" for k, v in res.scores.items())
                body += f"\n- 한마디: {res.judge_comment}\n" + (f"\n## 오류\n{res.error}\n" if res.error else "")
                (d / f"{n}.md").write_text(body)
                row = {"run": n, "pass": res.passed(), "score": res.mean_score(), "error": res.error,
                       "failed_checks": [c["name"] for c in res.checks if not c["pass"]],
                       "scores": {k: v.get("score") for k, v in res.scores.items()}, "comment": res.judge_comment,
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
