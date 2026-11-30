"""평가 실행 둘을 하나로 합친다. 같은 시나리오는 뒤의 것으로 바꾼다.

    .venv/bin/python -m evals.merge --into baseline-luna --from-dir <다른 runs 폴더>/baseline-luna-extra
"""

from __future__ import annotations

import argparse
import json
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from evals.run import write_md  # noqa: E402


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--into", required=True)
    ap.add_argument("--from-dir", required=True)
    args = ap.parse_args()
    dst = ROOT / "evals" / "runs" / args.into
    src = Path(args.from_dir)
    a = json.loads((dst / "summary.json").read_text())
    b = json.loads((src / "summary.json").read_text())
    by_id = {s["id"]: s for s in a["scenarios"]}
    for s in b["scenarios"]:
        by_id[s["id"]] = s
        if (dst / s["id"]).exists():
            shutil.rmtree(dst / s["id"])
        shutil.copytree(src / s["id"], dst / s["id"])
    from evals.scenarios import SCENARIOS

    order = [s.id for s in SCENARIOS]
    a["scenarios"] = sorted(by_id.values(), key=lambda s: order.index(s["id"]) if s["id"] in order else 999)
    a["judge"] = b["judge"]
    (dst / "summary.json").write_text(json.dumps(a, ensure_ascii=False, indent=2))
    write_md(a, dst)


if __name__ == "__main__":
    main()
