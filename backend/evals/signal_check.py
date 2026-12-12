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
# 새 신호 둘(off_range_card, wrote_not_kept)이 멀쩡한 대화에서 잘못 뜨지 않는지 더 넓게 본다: 이슈 #66 의 장면을 머지된 main 에서 다시 잰 기록.
# 글로 써 드리는 자료(수업 계획안, 워크시트, 시험지, 피드백)와 지문을 붙여 넣은 대화가 들어 있다.
WIDER = ("regress-issue66-merged-remeasure",)


def _status(call: dict) -> str:
    out = call.get("out")
    if isinstance(out, dict) and "_raw" in out:      # 길어서 앞부분만 남긴 결과
        m = re.search(r'"status": "(\w+)"', out["_raw"])
        return m.group(1) if m else "ok"
    return str(out.get("status") or "ok") if isinstance(out, dict) else "ok"


def _missed(call: dict) -> bool:
    """말한 교재나 시험이 뚝딱에 없었는가. 턴 기록은 도구 결과의 in_tukddak 으로 안다. 그 칸이 생기기 전의 기록(regress-before-pr41)은
    찾은 후보 가운데 말한 이름이 든 것이 없으면 없었던 것으로 센다."""
    out, name = call.get("out"), str((call.get("args") or {}).get("name") or "")
    raw = out["_raw"] if isinstance(out, dict) and "_raw" in out else json.dumps(out, ensure_ascii=False)
    if '"in_tukddak"' in raw:
        return bool(re.search(r'"in_tukddak": false', raw))
    return bool(name) and '"candidates"' in raw and name not in raw.split('"candidates"', 1)[1].split('"searched"', 1)[0]


def _tools(turn: dict) -> list[dict]:
    """저장된 도구 호출을 턴 기록의 도구 줄 모양으로 옮긴다."""
    status = {"approval_required": "approval"}
    return [{"name": c["name"], "status": status.get(_status(c), _status(c)), **({"miss": True} if c["name"] == "tukddak_find_material" and _missed(c) else {})}
            for c in turn["calls"]]


NAMES = ("stalled", "after_tool_error", "corrected", "off_range_card", "wrote_not_kept")


def trial_signals(trial: dict) -> dict[str, bool]:
    """한 대화에서 뜨는 신호. 턴 기록이 적는 것과 같은 규칙을 저장된 답과 도구 결과에 댄다."""
    turns = [t for t in trial["turns"] if t.get("replies")]
    if not turns:
        return dict.fromkeys(NAMES, False)
    seen = [{"hands_back": turnlog.hands_back(t["replies"][-1]), "statuses": [_status(c) for c in t["calls"]],
             "corrects": turnlog.corrects(t["text"]), "tools": _tools(t),
             "long_english": turnlog.long_english("\n\n".join(t["replies"])), "asks_keep": turnlog.asks_keep(t["text"])} for t in turns]
    last = seen[-1]
    return {"stalled": last["hands_back"] and "approval_required" not in last["statuses"],
            "after_tool_error": any("error" in s["statuses"] for s in seen),
            "corrected": any(s["corrects"] for s in seen[1:]),
            "off_range_card": any(turnlog.off_range(s["tools"]) for s in seen),
            "wrote_not_kept": any(turnlog.not_kept(s) for s in seen)}


def _trials(label: str) -> list[dict]:
    """그 기록의 대화들. 결과 파일은 기록 폴더 바로 아래나, 한 번 돌린 것마다의 폴더(invocation-*)·before·after 아래에 있다."""
    files = sorted((RUNS / label).glob("summary.json")) + sorted((RUNS / label).glob("*/summary.json"))
    if not files:
        raise FileNotFoundError(f"{label} 에 summary.json 이 없다")
    return [trial for f in files for trial in json.loads(f.read_text())["results"]]


def tally(labels: tuple[str, ...]) -> list[dict]:
    rows: dict[tuple[str, str, bool], dict] = {}
    for label in labels:
        for trial in _trials(label):
            got = trial_signals(trial)
            r = rows.setdefault((label, trial["scene"], bool(trial["passed"])),
                                {"run": label, "scene": trial["scene"], "passed": bool(trial["passed"]), "n": 0, **dict.fromkeys(NAMES, 0), "any": 0})
            r["n"] += 1
            for k, v in got.items():
                r[k] += v
            r["any"] += any(got.values())
    return list(rows.values())


def everywhere() -> tuple[int, list[tuple[str, str, str]]]:
    """저장된 회귀 평가 기록 전부에 새 신호 둘을 대어 본다: (대화 수, 뜬 곳들). 멀쩡한 대화에서 잘못 뜨지 않는지 넓게 보려는 것이다."""
    n, hits = 0, []
    for f in sorted(RUNS.glob("regress-*/**/summary.json")):
        for trial in json.loads(f.read_text()).get("results") or []:
            if "turns" not in trial:
                continue
            n += 1
            got = trial_signals(trial)
            hits += [(str(f.parent.relative_to(RUNS)), trial["scene"], k) for k in ("off_range_card", "wrote_not_kept") if got[k]]
    return n, hits


def table(rows: list[dict]) -> str:
    out = ["| 기록 | 장면 | 평가 | 대화 수 | 멈춤 | 도구 오류 뒤 | 바로잡는 말 | 틀린 범위 카드 | 쓰기만 함 | 하나라도 |", "|---|---|---|---|---|---|---|---|---|---|"]
    out += [f"| {r['run']} | {r['scene']} | {'통과' if r['passed'] else '실패'} | {r['n']} | {r['stalled']} | {r['after_tool_error']} | {r['corrected']} "
            f"| {r['off_range_card']} | {r['wrote_not_kept']} | {r['any']} |" for r in rows]
    return "\n".join(out)


def totals(rows: list[dict], passed: bool) -> tuple[int, int]:
    mine = [r for r in rows if r["passed"] is passed]
    return sum(r["any"] for r in mine), sum(r["n"] for r in mine)


def report() -> str:
    before, after, wider = tally(BEFORE), tally(AFTER), tally(WIDER)
    hit, n = totals(before, False)
    quiet_hit, quiet_n = totals(after, True)
    straight = [r for r in after if r["passed"] and not r["any"]]
    new = ("off_range_card", "wrote_not_kept")
    new_before = {k: sum(r[k] for r in before if not r["passed"]) for k in new}
    new_after = {k: sum(r[k] for r in after + wider) for k in new}
    all_n, all_hits = everywhere()
    where = sorted({f"{run} 의 {scene}" for run, scene, _ in all_hits})
    return "\n\n".join([
        "# 턴 기록의 신호를 저장된 회귀 평가 기록에 대어 본 결과",
        "모델을 부르지 않고, 실제 모델이 한 답과 부른 도구에 신호 규칙(app/turnlog.py)을 대었다. 대화가 거기서 끝났다고 보고 센다.",
        f"- 고치기 전 커밋에서 사고가 다시 난 대화 {n}번 가운데 {hit}번에서 신호가 하나 이상 떴다.",
        f"- 고친 뒤의 대화 {quiet_n}번 가운데 {quiet_hit}번에서 신호가 떴다. 신호가 하나도 뜨지 않은 장면은 {len(straight)}개({sum(r['n'] for r in straight)}번)다.",
        f"- 새 신호 둘(이슈 #66 의 10번): 사고가 다시 난 대화에서 '틀린 범위 카드' {new_before['off_range_card']}번, '쓰기만 함' {new_before['wrote_not_kept']}번이 떴다. "
        f"고친 뒤의 대화와 더 넓게 본 기록을 합친 {sum(r['n'] for r in after + wider)}번에서는 '틀린 범위 카드' {new_after['off_range_card']}번, '쓰기만 함' {new_after['wrote_not_kept']}번이 떴다.",
        f"- 저장된 회귀 평가 기록 전부({all_n}번)에 새 신호 둘을 대면 {len(all_hits)}번 뜬다: {', '.join(where) or '없음'}.",
        "## 고치기 전 커밋 (사고가 다시 난 대화)", table(before),
        "## 지금 main", table(after),
        "## 더 넓게 본 기록 (이슈 #66 의 장면을 머지된 main 에서 다시 잰 것)", table(wider),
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
