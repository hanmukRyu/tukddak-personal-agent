#!/usr/bin/env bash
# 새 작업 폴더(worktree)를 만들어 검사를 돌릴 수 있게 갖추고, 다 쓴 폴더를 치운다.
# 여러 세션이 한 컴퓨터에서 일할 때 서로의 폴더와 DB 를 건드리지 않게 하려는 것이다(CLAUDE.md 의 "작업 폴더").
#   scripts/worktree.sh new fix/something     # origin/main 에서 .worktrees/something 을 만들고 backend/.venv 를 잇는다
#   scripts/worktree.sh new fix/more origin/fix/something   # 아직 머지되지 않은 브랜치 위에서 시작할 때
#   scripts/worktree.sh rm something          # 그 폴더의 테스트 DB 를 지우고 폴더를 없앤다(브랜치는 남긴다. 커밋하지 않은 것이 있으면 멈춘다)
set -euo pipefail
here="$(git rev-parse --show-toplevel)"
# .worktrees 는 맨 위 작업 폴더 아래에 모은다. 이 스크립트를 다른 worktree 안에서 돌려도 같은 자리다.
[ "$(basename "$(dirname "$here")")" = ".worktrees" ] && base="$(dirname "$(dirname "$here")")" || base="$here"

case "${1:-}" in
  new)
    branch="${2:?브랜치 이름을 주세요 (예: fix/something)}"
    dir="$base/.worktrees/${branch##*/}"
    from="${3:-origin/main}"
    git fetch origin --quiet
    git worktree add --no-track "$dir" -b "$branch" "$from"      # 새 브랜치가 main 을 따라가지 않게(처음 올릴 때 git push -u origin <브랜치>)
    # 파이썬 환경은 저장소에 없다. 이미 만들어 둔 것이 있으면 잇고, 없으면 만드는 법을 알려 준다.
    venv=""
    for d in "$base" "$(cd "$(git rev-parse --git-common-dir)/.." && pwd)"; do
      if [ -x "$d/backend/.venv/bin/python" ]; then venv="$(cd "$d/backend/.venv" && pwd -P)"; break; fi
    done
    if [ -n "$venv" ]; then ln -s "$venv" "$dir/backend/.venv"; echo "backend/.venv → $venv"
    else echo "파이썬 환경이 없어요. 만들기: cd $dir/backend && python3.12 -m venv .venv && .venv/bin/pip install -r requirements.lock && .venv/bin/playwright install chromium"; fi
    echo "준비됨: $dir"
    echo "  빠른 테스트: cd $dir/backend && .venv/bin/python -m pytest -q -m 'not slow'"
    echo "  화면을 고칠 때: cd $dir/frontend && npm ci && npm run lint && npm run build"
    ;;
  rm)
    name="${2:?폴더 이름을 주세요 (예: something)}"
    dir="$base/.worktrees/$name"
    [ -d "$dir" ] || { echo "그런 폴더가 없어요: $dir"; exit 1; }
    [ -z "$(git -C "$dir" status --porcelain)" ] || { echo "커밋하지 않은 것이 있어서 멈춰요: $dir"; git -C "$dir" status --short | head; exit 1; }
    db="agent_test_$(printf '%s' "$name" | tr 'A-Z' 'a-z' | sed -E 's/[^a-z0-9]+/_/g; s/^_+//; s/_+$//' | cut -c1-40)"
    py="$dir/backend/.venv/bin/python"; [ -x "$py" ] || py="$base/backend/.venv/bin/python"
    "$py" - "$db" <<'PY'
import sys
import psycopg
with psycopg.connect("postgresql://agent@localhost:55432/postgres", autocommit=True) as c:
    for name in (sys.argv[1], sys.argv[1] + "_dbos"):
        c.execute(f'drop database if exists "{name}" with (force)')
        print("테스트 DB 지움:", name)
PY
    git worktree remove "$dir"
    echo "없앰: $dir"
    ;;
  *) echo "쓰는 법: scripts/worktree.sh new <브랜치> | rm <폴더 이름>"; exit 1 ;;
esac
