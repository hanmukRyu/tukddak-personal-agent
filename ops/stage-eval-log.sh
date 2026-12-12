#!/usr/bin/env bash
# stage 평가의 결과 가운데 공개 실행 기록에 찍어도 되는 것만 찍는다(.github/workflows/stage-eval.yml 이 쓴다).
#   ops/stage-eval-log.sh <결과 파일>
# 결과 파일은 스크립트가 PA_CHECK_RESULTS 로 받은 곳에 한 줄에 하나씩 적는 {"name", "ok"} 다(backend/scripts/export_stage_check.py 의 ok).
# 스크립트의 화면 출력은 읽지 않는다. 거기에는 자료의 제목과 글, 비서의 답이 여러 줄로 섞여 있어서 줄을 골라 찍는 것으로는 막을 수 없다.
# 찍는 것: "PASS 이름", "FAIL 이름", 끝의 "N/M 통과". 이름은 스크립트에 적힌 글이고, 그래도 한 줄로 자르고 길이를 줄여 찍는다.
set -euo pipefail
python3 - "${1:?결과 파일}" <<'PY'
import json
import sys
from pathlib import Path

path = Path(sys.argv[1])
rows = []
for line in path.read_text(encoding="utf-8").splitlines() if path.exists() else []:
    try:
        row = json.loads(line)
    except ValueError:
        continue
    if isinstance(row, dict) and isinstance(row.get("name"), str) and isinstance(row.get("ok"), bool):
        rows.append(row)
for row in rows:
    name = " ".join(row["name"].split())[:120]
    print(("PASS " if row["ok"] else "FAIL ") + name)
print(f"{sum(r['ok'] for r in rows)}/{len(rows)} 통과" if rows else "결과가 없다(스크립트가 확인을 시작하기 전에 멈췄다)")
PY
