"""stage 평가 워크플로(.github/workflows/stage-eval.yml)가 스스로 돌거나, 켜지 않은 채 stage 계정의 자료를 바꾸지 않는지 글로 본다."""

import json
import re
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TEXT = (ROOT / ".github" / "workflows" / "stage-eval.yml").read_text()
LIVE = "\n".join(line for line in TEXT.splitlines() if not line.lstrip().startswith("#"))      # 주석을 뺀 글


class StageEvalWorkflowTests(unittest.TestCase):
    def test_it_only_runs_by_hand(self):
        on = LIVE.split("\non:\n", 1)[1].split("\nconcurrency:", 1)[0]
        self.assertEqual(re.findall(r"^  (\w+):", on, flags=re.M), ["workflow_dispatch"])

    def test_inputs_that_change_stage_are_off_by_default(self):
        for name in ("material", "generate"):
            block = LIVE.split(f"      {name}:\n", 1)[1].split("\n      ", 3)
            self.assertIn("default: false", "\n".join(block[:3]), name)

    def test_the_step_that_writes_to_stage_needs_an_input(self):
        steps = LIVE.split("    steps:\n", 1)[1].split("\n      - ")
        writes = [s for s in steps if "material_stage_check.py" in s]
        self.assertEqual(len(writes), 1)
        self.assertIn("if: ${{ inputs.material || inputs.generate }}", writes[0])
        self.assertIn("inputs.generate && '--generate' || ''", writes[0])
        reads = [s for s in steps if "export_stage_check.py" in s]
        self.assertEqual(len(reads), 1)
        self.assertNotIn("if:", reads[0])
        self.assertNotIn("--compare", reads[0])      # 뚝딱 웹을 직접 여는 견주기는 그 계정에 사용 기록을 남긴다

    def test_scripts_run_from_the_virtualenv_they_start_the_server_from(self):
        self.assertIn("python -m venv .venv", LIVE)
        for script in ("export_stage_check.py", "material_stage_check.py"):
            self.assertIn(f".venv/bin/python scripts/{script}", LIVE)
        launcher = (ROOT / "backend" / "scripts" / "export_stage_check.py").read_text()
        self.assertIn('".venv/bin/uvicorn"', launcher)      # 이 줄이 바뀌면 워크플로의 가상 환경 단계도 다시 본다

    def test_script_output_is_not_printed_to_the_public_log(self):
        for script, name in (("export_stage_check.py", "export"), ("material_stage_check.py", "material")):
            line = next(line for line in LIVE.splitlines() if f"scripts/{script}" in line)
            self.assertRegex(line, rf'> "\$RUNNER_TEMP/{name}\.log" 2>&1$')
            self.assertIn(f'PA_CHECK_RESULTS="$RUNNER_TEMP/{name}.results"', line)
            self.assertIn(f'../ops/stage-eval-log.sh "$RUNNER_TEMP/{name}.results"', LIVE)
        self.assertNotIn("upload-artifact", LIVE)
        after_install = LIVE.split("    steps:\n", 1)[1].split("화면 짓기", 1)[1]
        for word in ("grep", "cat ", "tail ", ".log\"\n          ../ops"):      # 워크플로가 화면 출력을 골라 찍지 않는다
            self.assertNotIn(word, after_install)

    def print_public(self, text):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "results"
            if text is not None:
                path.write_text(text)
            done = subprocess.run(["bash", str(ROOT / "ops" / "stage-eval-log.sh"), str(path)], capture_output=True, text=True)
            self.assertEqual(done.returncode, 0, done.stderr)
            return done.stdout.splitlines()

    def test_only_names_and_verdicts_reach_the_public_log(self):
        """자세한 값에는 자료의 글과 비서의 답이 여러 줄로 들어 있다. 화면 출력에서 줄을 골라 찍으면 그 가운데 줄이 공개 기록에 남는다(리뷰 #85)."""
        rows = [{"name": "파일이 내려온다", "ok": True}, {"name": "받기 카드가\n붙는다", "ok": False}, {"name": "가" * 300, "ok": True}]
        shown = self.print_public("\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\nPASS 줄처럼 보이는 글\n{\"name\": 3, \"ok\": true}\n")
        self.assertEqual(shown, ["PASS 파일이 내려온다", "FAIL 받기 카드가 붙는다", "PASS " + "가" * 120, "2/3 통과"])

    def test_no_results_is_said_and_does_not_fail_the_step(self):
        self.assertEqual(self.print_public(None), ["결과가 없다(스크립트가 확인을 시작하기 전에 멈췄다)"])
        self.assertEqual(self.print_public("Traceback (most recent call last):\n  boom\n"), ["결과가 없다(스크립트가 확인을 시작하기 전에 멈췄다)"])


if __name__ == "__main__":
    unittest.main()
