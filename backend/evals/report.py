"""여러 평가 실행을 한 표로 견준다.

    .venv/bin/python -m evals.report baseline-luna final-terra final-opus final-sonnet final-gemini
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

RUNS = Path(__file__).resolve().parent / "runs"


def load(label: str) -> dict:
    return json.loads((RUNS / label / "summary.json").read_text())


def overall(s: dict) -> dict:
    sc = s["scenarios"]
    means = [x["mean"] for x in sc if x["mean"] is not None]
    runs = [r for x in sc for r in x["runs"]]
    items: dict[str, list[float]] = {}
    for x in sc:
        for k, v in x["item_means"].items():
            items.setdefault(k, []).append(v)
    return {
        "n": len(sc), "all_pass": sum(x["all_pass"] for x in sc), "run_pass": sum(r["pass"] for r in runs), "runs": len(runs),
        "mean": round(sum(means) / len(means), 2) if means else None,
        "below3": sum(1 for x in sc for v in x["item_means"].values() if v < 3),
        "under4": [x["id"] for x in sc if (x["mean"] or 0) < 4],
        "items": {k: round(sum(v) / len(v), 2) for k, v in items.items()},
        "seconds": round(sum(r["seconds"] for r in runs) / len(runs)) if runs else None,
    }


def main() -> None:
    labels = sys.argv[1:]
    data = {lab: load(lab) for lab in labels}
    print("| | " + " | ".join(labels) + " |")
    print("|---|" + "---|" * len(labels))
    ov = {lab: overall(s) for lab, s in data.items()}
    print("| 대화 모델 | " + " | ".join(data[lab]["model"].split(" ")[0] for lab in labels) + " |")
    print("| 코드 검사를 3회 모두 통과한 시나리오 | " + " | ".join(f"{ov[lab]['all_pass']}/{ov[lab]['n']}" for lab in labels) + " |")
    print("| 통과한 실행 | " + " | ".join(f"{ov[lab]['run_pass']}/{ov[lab]['runs']}" for lab in labels) + " |")
    print("| 채점 평균(5점) | " + " | ".join(str(ov[lab]["mean"]) for lab in labels) + " |")
    print("| 평균 4점 미만 시나리오 수 | " + " | ".join(str(len(ov[lab]["under4"])) for lab in labels) + " |")
    print("| 3점 미만인 항목 수 | " + " | ".join(str(ov[lab]["below3"]) for lab in labels) + " |")
    print("| 시나리오 1회 평균 소요(초) | " + " | ".join(str(ov[lab]["seconds"]) for lab in labels) + " |")
    print()
    keys = list(next(iter(ov.values()))["items"])
    print("| 채점 항목 | " + " | ".join(labels) + " |")
    print("|---|" + "---|" * len(labels))
    for k in keys:
        print(f"| {k} | " + " | ".join(str(ov[lab]["items"].get(k, "-")) for lab in labels) + " |")
    print()
    print("| 시나리오 | " + " | ".join(labels) + " |")
    print("|---|" + "---|" * len(labels))
    ids = [x["id"] for x in data[labels[0]]["scenarios"]]
    for i in ids:
        cells = []
        for lab in labels:
            x = next((x for x in data[lab]["scenarios"] if x["id"] == i), None)
            cells.append(f"{x['passes']}/{len(x['runs'])} · {x['mean']}" if x else "-")
        print(f"| {i} | " + " | ".join(cells) + " |")
    print()
    for lab in labels:
        print(f"- {lab}: 평균 4점 미만 → {', '.join(ov[lab]['under4']) or '없음'}")


if __name__ == "__main__":
    main()
