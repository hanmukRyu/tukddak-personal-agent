#!/usr/bin/env bash
# 새 작업 폴더(worktree)를 만들어 검사를 돌릴 수 있게 갖추고, 다 쓴 폴더를 치운다.
# 여러 세션이 한 컴퓨터에서 일할 때 서로의 폴더와 DB 를 건드리지 않게 하려는 것이다(CLAUDE.md 의 "작업 폴더").
#   scripts/worktree.sh new fix/something     # origin/main 에서 .worktrees/something 을 만들고 backend/.venv 를 잇는다
#   scripts/worktree.sh new fix/more origin/fix/something   # 아직 머지되지 않은 브랜치 위에서 시작할 때
#   scripts/worktree.sh rm something          # 폴더를 없애고 그 폴더의 기본 테스트 DB 를 지운다(브랜치는 남긴다. 커밋하지 않은 것이 있으면 멈춘다)
set -euo pipefail
here="$(cd "$(git rev-parse --show-toplevel)" && pwd -P)"
script_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd -P)"
# .worktrees 는 맨 위 작업 폴더 아래에 모은다. 이 스크립트를 다른 worktree 안에서 돌려도 같은 자리다.
[ "$(basename "$(dirname "$here")")" = ".worktrees" ] && base="$(dirname "$(dirname "$here")")" || base="$here"

# 실제 위치를 써야 지울 폴더 안의 실행기를 공유 환경으로 착각하지 않는다.
shared_venv() {
  local excluded="${1:-}" d venv
  for d in "$base" "$(cd "$(git rev-parse --git-common-dir)/.." && pwd -P)"; do
    [ -x "$d/backend/.venv/bin/python" ] || continue
    venv="$(cd "$d/backend/.venv" && pwd -P)"
    if [ -n "$excluded" ]; then
      case "$venv" in "$excluded"|"$excluded"/*) continue ;; esac
    fi
    printf '%s\n' "$venv"
    return 0
  done
  return 1
}

case "${1:-}" in
  new)
    branch="${2:?브랜치 이름을 주세요 (예: fix/something)}"
    dir="$base/.worktrees/${branch##*/}"
    from="${3:-origin/main}"
    [ ! -L "$base/.worktrees" ] || { echo ".worktrees는 실제 폴더여야 해요."; exit 1; }
    git fetch origin --quiet
    git worktree add --no-track "$dir" -b "$branch" "$from"      # 새 브랜치가 main 을 따라가지 않게(처음 올릴 때 git push -u origin <브랜치>)
    # 파이썬 환경은 저장소에 없다. 이미 만들어 둔 것이 있으면 잇고, 없으면 만드는 법을 알려 준다.
    if venv="$(shared_venv)"; then ln -s "$venv" "$dir/backend/.venv"; echo "backend/.venv → $venv"
    else echo "파이썬 환경이 없어요. 만들기: cd $dir/backend && python3.12 -m venv .venv && .venv/bin/pip install -r requirements.lock && .venv/bin/playwright install chromium"; fi
    echo "준비됨: $dir"
    echo "  빠른 테스트: cd $dir/backend && .venv/bin/python -m pytest -q -m 'not slow'"
    echo "  화면을 고칠 때: cd $dir/frontend && npm ci && npm run lint && npm run build"
    ;;
  rm)
    name="${2:?폴더 이름을 주세요 (예: something)}"
    dir="$base/.worktrees/$name"
    case "$name" in */*|.|..) echo "경로가 아닌 작업 폴더 이름만 주세요."; exit 1 ;; esac
    venv="$(shared_venv "$dir")" || { echo "테스트 DB를 정리하려면 작업 폴더 밖의 backend/.venv가 필요해요."; exit 1; }
    "$venv/bin/python" "$script_dir/../backend/tests/worktree_db.py" "$base" "$name"
    ;;
  *) echo "쓰는 법: scripts/worktree.sh new <브랜치> | rm <폴더 이름>"; exit 1 ;;
esac
