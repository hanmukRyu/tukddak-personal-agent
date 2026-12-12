#!/usr/bin/env bash
# main 에 검사가 실패한 PR 이 머지되지 않게 거는 설정(브랜치 보호). 준비만 해 둔 것이다(이슈 #66 의 10번).
#
#   ops/branch-protection.sh            지금 설정과, 걸면 들어갈 설정을 보여 준다. 아무것도 바꾸지 않는다
#   ops/branch-protection.sh apply      건다. 저장소 설정을 바꾸는 일이므로 먼저 물어본다(CLAUDE.md 의 "먼저 물어볼 것")
#   ops/branch-protection.sh remove     푼다
#
# 거는 것: main 에 머지하려면 checks.yml 의 backend 와 frontend 가 그 PR 의 마지막 커밋에서 통과해야 한다. 관리자도 같다.
# 걸지 않는 것:
# - 리뷰 승인. 머지하는 사람이 한 명이다.
# - "main 의 최신 위에서 검사할 것"(strict). 여러 세션이 하루에 여러 번 머지하고 빠른 테스트가 9분쯤 걸려서, 켜면 머지마다 다시 돌려야 한다.
#   대신 main 에 들어간 커밋에서도 검사가 돌고, 배포 스크립트가 그 결과를 본다(ops/deploy-gcloud.sh).
# 급할 때: remove 로 풀고 머지한 뒤 다시 건다. 푼 까닭은 PR 에 적는다.
set -euo pipefail

REPO="${REPO:-$(gh repo view --json nameWithOwner --jq .nameWithOwner)}"
BRANCH="${BRANCH:-main}"
API="repos/$REPO/branches/$BRANCH/protection"
PAYLOAD='{
  "required_status_checks": {"strict": false, "checks": [{"context": "backend"}, {"context": "frontend"}]},
  "enforce_admins": true,
  "required_pull_request_reviews": null,
  "restrictions": null
}'

show() {
  echo "저장소: $REPO · 브랜치: $BRANCH"
  echo "지금 설정:"
  local now
  if now=$(gh api "$API" --jq '{required_status_checks: (.required_status_checks | {strict, checks: [.checks[].context]}), enforce_admins: .enforce_admins.enabled}' 2>/dev/null); then
    echo "  $now"
  else
    echo "  (걸려 있지 않다)"
  fi
}

case "${1:-show}" in
  show)
    show
    echo "apply 를 주면 들어갈 설정:"
    echo "$PAYLOAD"
    ;;
  apply)
    echo "$PAYLOAD" | gh api -X PUT "$API" --input - --jq '"걸었다: " + ([.required_status_checks.checks[].context] | join(", "))'
    show
    ;;
  remove)
    gh api -X DELETE "$API" && echo "풀었다"
    ;;
  *)
    echo "쓰는 법: ops/branch-protection.sh [show|apply|remove]" >&2
    exit 2
    ;;
esac
