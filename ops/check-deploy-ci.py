"""Require a successful checks.yml run on the exact commit being deployed."""

import json
import subprocess
import sys


def records(endpoint, key):
    output = subprocess.check_output(
        ["gh", "api", endpoint, "--hostname", "github.com", "--paginate", "--slurp"],
        text=True,
    )
    return [record for page in json.loads(output) for record in page[key]]


def completed_successfully(record):
    return (record["status"], record["conclusion"]) == ("completed", "success")


def require_checks(repo, sha):
    actions = f"repos/{repo}/actions"
    runs = records(f"{actions}/workflows/checks.yml/runs?head_sha={sha}&per_page=100", "workflow_runs")
    # PR runs check a synthetic merge even when GitHub associates the run with the PR head.
    eligible = [
        run for run in runs
        if run["head_sha"] == sha and (
            run["event"] == "workflow_dispatch"
            or (run["event"] == "push" and run["head_branch"] == "main")
        )
    ]
    if not eligible:
        raise ValueError("main 푸시 또는 수동 실행으로 이 커밋을 검사한 checks.yml 실행이 없어요.")
    run = max(eligible, key=lambda candidate: candidate["run_number"])
    run_id, attempt = run["id"], run["run_attempt"]
    if not completed_successfully(run):
        raise ValueError(f"최신 checks.yml 실행 {run_id} (시도 {attempt})이 성공하지 않았어요: {run['status']}/{run['conclusion']}")

    jobs = records(f"{actions}/runs/{run_id}/attempts/{attempt}/jobs?per_page=100", "jobs")
    for name in ("backend", "frontend"):
        matching = [job for job in jobs if job["name"] == name]
        if len(matching) != 1 or not (
            matching[0]["run_id"] == run_id and matching[0]["head_sha"] == sha
            and completed_successfully(matching[0])
        ):
            raise ValueError(f"checks.yml 실행 {run_id} (시도 {attempt})의 {name} 작업이 정확히 하나이며 성공해야 해요.")
    print(f"배포 전 확인: 커밋 {sha[:7]}, checks.yml 실행 {run_id} (시도 {attempt}) backend/frontend 통과")


if __name__ == "__main__":
    try:
        require_checks(*sys.argv[1:])
    except (OSError, subprocess.CalledProcessError, KeyError, TypeError, ValueError) as exc:
        sys.exit(f"배포 전 확인 실패: {exc}\n(알고도 올리려면 SKIP_CHECKS=1)")
