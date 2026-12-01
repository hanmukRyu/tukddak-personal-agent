"""저장된 대화 기록(.md)을 다른 채점 모델로 다시 채점한다. 모델끼리 점수를 견주려면 채점 모델이 같아야 한다.

    .venv/bin/python -m evals.rejudge --label baseline-luna
결과: evals/runs/<label>/summary.json 의 점수를 새 채점으로 바꾸고, 예전 점수는 summary.<옛 채점 모델>.json 으로 남긴다.
"""

from __future__ import annotations

import argparse
import json
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.voice import DEFAULT_NAME, DEFAULT_TONE  # noqa: E402
from evals.harness import judge_panel  # noqa: E402
from evals.run import write_md  # noqa: E402
from evals.scenarios import SCENARIOS  # noqa: E402


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--label", required=True)
    ap.add_argument("--persona", default=f"이름 '{DEFAULT_NAME}'. {DEFAULT_TONE}")
    args = ap.parse_args()
    from app.config import openai_client, settings

    out = ROOT / "evals" / "runs" / args.label
    summary = json.loads((out / "summary.json").read_text())
    (out / "summary.before-rejudge.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2))
    client = openai_client(timeout=180)
    by_id = {s.id: s for s in SCENARIOS}

    def one(job):
        sc, row = job
        md = (out / sc["id"] / f"{row['run']}.md").read_text()
        body = md.split("\n## 코드 검사")[0]
        persona = args.persona if sc["id"] != "pickle-persona" else args.persona + " (사용자가 대화 중에 이름과 말투를 바꾸라고 요청함)"
        scores, comment, by_judge = judge_panel(by_id[sc["id"]], body, client, settings.judge_models, summary["model"], persona)
        return sc["id"], row["run"], scores, comment, by_judge

    jobs = [(sc, row) for sc in summary["scenarios"] for row in sc["runs"] if not row.get("error")]
    with ThreadPoolExecutor(4) as ex:
        results = {(i, n): (sc, c, bj) for i, n, sc, c, bj in ex.map(one, jobs)}
    for sc in summary["scenarios"]:
        items: dict[str, list] = {}
        for row in sc["runs"]:
            scores, comment, by_judge = results.get((sc["id"], row["run"]), ({}, "", {}))
            row["scores"] = {k: v.get("score") for k, v in scores.items()}
            row["by_judge"] = by_judge
            row["comment"] = comment
            vals = [v for v in row["scores"].values() if isinstance(v, (int, float))]
            row["score"] = round(sum(vals) / len(vals), 2) if vals else None
            for k, v in row["scores"].items():
                if isinstance(v, (int, float)):
                    items.setdefault(k, []).append(v)
            path = out / sc["id"] / f"{row['run']}.md"
            md = path.read_text().split("\n## 채점")[0]
            path.write_text(md + "\n## 채점\n" + "\n".join(f"- {k}: {v.get('score')} — {v.get('why')}" for k, v in scores.items())
                            + f"\n- 한마디: {comment}\n- 채점 모델별: {json.dumps(by_judge, ensure_ascii=False)}\n")
        means = [r["score"] for r in sc["runs"] if r["score"] is not None]
        sc["mean"] = round(sum(means) / len(means), 2) if means else None
        sc["item_means"] = {k: round(sum(v) / len(v), 2) for k, v in items.items()}
        sc["min_item"] = min((min(v) for v in items.values()), default=None)
    summary["judge"] = ", ".join(settings.judge_models) + " (시험 대상과 같은 계열 제외 평균)"
    (out / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2))
    write_md(summary, out)


if __name__ == "__main__":
    main()
