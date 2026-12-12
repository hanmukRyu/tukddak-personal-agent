"""stage 평가 워크플로(.github/workflows/stage-eval.yml)가 스스로 돌거나, 켜지 않은 채 stage 계정의 자료를 바꾸지 않는지 글로 본다."""

import re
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
        for script in ("export_stage_check.py", "material_stage_check.py"):
            line = next(line for line in LIVE.splitlines() if f"scripts/{script}" in line)
            self.assertRegex(line, r'> "\$RUNNER_TEMP/\w+\.log" 2>&1$')
        self.assertNotIn("upload-artifact", LIVE)


if __name__ == "__main__":
    unittest.main()
