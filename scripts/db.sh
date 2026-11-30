#!/usr/bin/env bash
# 로컬 Postgres(포트 55432)를 프로젝트 폴더 안(.pgdata)에 만들고 켜고 끈다.
# Docker 가 있으면 docker compose up -d 로 대신해도 된다.
set -euo pipefail
cd "$(dirname "$0")/.."
PG_BIN="${PG_BIN:-$(brew --prefix postgresql@17 2>/dev/null)/bin}"
PORT=55432

case "${1:-start}" in
  init)
    "$PG_BIN/initdb" -D .pgdata -U agent --auth=trust -E UTF8 --locale=C >/dev/null
    "$PG_BIN/pg_ctl" -D .pgdata -o "-p $PORT -k /tmp" -l .pgdata/log.txt start >/dev/null
    sleep 2
    for d in agent agent_test; do "$PG_BIN/createdb" -h localhost -p $PORT -U agent "$d"; done
    echo "Postgres 준비 완료: postgresql://agent@localhost:$PORT/agent"
    ;;
  start) "$PG_BIN/pg_ctl" -D .pgdata -o "-p $PORT -k /tmp" -l .pgdata/log.txt start ;;
  stop) "$PG_BIN/pg_ctl" -D .pgdata stop ;;
  *) echo "사용법: scripts/db.sh [init|start|stop]"; exit 1 ;;
esac
