"""stage 를 상대로 도는 스크립트가 공개 실행 기록에 찍을 결과를 따로 적는다(scripts/export_stage_check.py 의 ok).
스크립트는 불러올 때 DB 주소 같은 환경변수를 바꾸므로 다른 프로세스에서 불러 본다. stage 에는 닿지 않는다."""

import json
import subprocess
import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
CODE = """
from scripts.export_stage_check import ok
ok("파일이 내려온다", True, "첫 줄\\nPASS 선생님이 올린 지문의 글")
ok("받기 카드가 붙는다", False, "카드의 글")
"""


def test_results_file_holds_names_and_verdicts_only(tmp_path):
    """자세한 값은 여러 줄일 수 있고 자료의 글이 들어 있다. 화면 출력에서 "PASS " 로 시작하는 줄을 고르면 그 글이 따라 나온다(리뷰 #85)."""
    path = tmp_path / "results"
    done = subprocess.run([sys.executable, "-c", CODE], cwd=BACKEND, capture_output=True, text=True, env={"PATH": "/usr/bin:/bin", "PA_CHECK_RESULTS": str(path)})
    assert done.returncode == 0, done.stderr
    assert "PASS 선생님이 올린 지문의 글" in done.stdout      # 화면 출력에는 그대로 있다. 그래서 워크플로는 이것을 찍지 않는다
    assert [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()] == [
        {"name": "파일이 내려온다", "ok": True}, {"name": "받기 카드가 붙는다", "ok": False}]
    shown = subprocess.run(["bash", str(BACKEND.parent / "ops" / "stage-eval-log.sh"), str(path)], capture_output=True, text=True)
    assert shown.stdout.splitlines() == ["PASS 파일이 내려온다", "FAIL 받기 카드가 붙는다", "1/2 통과"]


def test_nothing_is_written_when_not_asked(tmp_path):
    done = subprocess.run([sys.executable, "-c", CODE], cwd=BACKEND, capture_output=True, text=True, env={"PATH": "/usr/bin:/bin"})
    assert done.returncode == 0, done.stderr
    assert not list(tmp_path.iterdir())
