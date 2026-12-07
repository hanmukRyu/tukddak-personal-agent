"""턴 기록의 신호(app/turnlog.py)가 실제 사고에서 뜨는지, 저장해 둔 회귀 평가 기록에 대어 본다. 모델을 부르지 않는다.

회귀 평가(evals/regress.py)의 결과에는 실제 모델이 한 답과 부른 도구가 남아 있다. 고치기 전 커밋에서 돌린 기록(regress-before-pr*)은
2026-12-04~05 의 사고가 그대로 다시 난 대화이고, regress-main 은 고친 뒤의 대화다. 여기에 신호 규칙을 대어
- 사고가 난 대화에서 신호가 뜨는가(놓치는 사고는 무엇인가),
- 멀쩡한 대화에서는 얼마나 뜨는가
를 센다. 대화가 거기서 끝났다고 보고 센다(마지막 답 뒤에 선생님의 말이 없었다).

  python -m evals.signal_check                     # 표를 찍는다
  python -m evals.signal_check --write             # evals/runs/turnlog-signals/summary.md 로도 남긴다
"""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

from app import turnlog

RUNS = Path(__file__).parent / "runs"
BEFORE = ("regress-before-pr41", "regress-before-pr39", "regress-before-pr37", "regress-before-pr30")
AFTER = ("regress-main",)


def _status(call: dict) -> str:
    out = call.get("out")
    if isinstance(out, dict) and "_raw" in out:      # 길어서 앞부분만 남긴 결과
        m = re.search(r'"status": "(\w+)"', out["_raw"])
        return m.group(1) if m else "ok"
    return str(out.get("status") or "ok") if isinstance(out, dict) else "ok"


def trial_signals(trial: dict) -> dict[str, bool]:
    """한 대화에서 뜨는 신호. 턴 기록이 적는 것과 같은 규칙을 저장된 답과 도구 결과에 댄다."""
    turns = [t for t in trial["turns"] if t.get("replies")]
    if not turns:
        return {"stalled": False, "after_tool_error": False, "corrected": False}
    seen = [{"hands_back": turnlog.hands_back(t["replies"][-1]), "statuses": [_status(c) for c in t["calls"]],
             "corrects": turnlog.corrects(t["text"])} for t in turns]
    last = seen[-1]
    return {"stalled": last["hands_back"] and "approval_required" not in last["statuses"],
            "after_tool_error": any("error" in s["statuses"] for s in seen),
            "corrected": any(s["corrects"] for s in seen[1:])}


def tally(labels: tuple[str, ...]) -> list[dict]:
    rows: dict[tuple[str, str, bool], dict] = {}
    for label in labels:
        data = json.loads((RUNS / label / "summary.json").read_text())
        for trial in data["results"]:
            got = trial_signals(trial)
            r = rows.setdefault((label, trial["scene"], bool(trial["passed"])),
                                {"run": label, "scene": trial["scene"], "passed": bool(trial["passed"]), "n": 0, "stalled": 0, "after_tool_error": 0, "corrected": 0, "any": 0})
            r["n"] += 1
            for k, v in got.items():
                r[k] += v
            r["any"] += any(got.values())
    return list(rows.values())


def table(rows: list[dict]) -> str:
    out = ["| 기록 | 장면 | 평가 | 대화 수 | 멈춤 | 도구 오류 뒤 | 바로잡는 말 | 하나라도 |", "|---|---|---|---|---|---|---|---|"]
    out += [f"| {r['run']} | {r['scene']} | {'통과' if r['passed'] else '실패'} | {r['n']} | {r['stalled']} | {r['after_tool_error']} | {r['corrected']} | {r['any']} |" for r in rows]
    return "\n".join(out)


def totals(rows: list[dict], passed: bool) -> tuple[int, int]:
    mine = [r for r in rows if r["passed"] is passed]
    return sum(r["any"] for r in mine), sum(r["n"] for r in mine)


def report() -> str:
    before, after = tally(BEFORE), tally(AFTER)
    hit, n = totals(before, False)
    quiet_hit, quiet_n = totals(after, True)
    straight = [r for r in after if r["passed"] and not r["any"]]
    return "\n\n".join([
        "# 턴 기록의 신호를 저장된 회귀 평가 기록에 대어 본 결과",
        "모델을 부르지 않고, 실제 모델이 한 답과 부른 도구에 신호 규칙(app/turnlog.py)을 대었다. 대화가 거기서 끝났다고 보고 센다.",
        f"- 고치기 전 커밋에서 사고가 다시 난 대화 {n}번 가운데 {hit}번에서 신호가 하나 이상 떴다.",
        f"- 고친 뒤의 대화 {quiet_n}번 가운데 {quiet_hit}번에서 신호가 떴다. 신호가 하나도 뜨지 않은 장면은 {len(straight)}개({sum(r['n'] for r in straight)}번)다.",
        "## 고치기 전 커밋 (사고가 다시 난 대화)", table(before),
        "## 지금 main", table(after),
    ])


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--write", action="store_true")
    a = ap.parse_args()
    text = report()
    print(text)
    if a.write:
        out = RUNS / "turnlog-signals"
        out.mkdir(exist_ok=True)
        (out / "summary.md").write_text(text + "\n")


if __name__ == "__main__":
    main()
