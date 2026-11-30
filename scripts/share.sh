#!/usr/bin/env bash
# 데모를 외부에서 접속할 수 있게 연다(ngrok). 접속 암호(HTTP Basic)가 걸리고, 비서의 웹 조회는 내부 주소를 열지 못한다.
#   scripts/share.sh            # 켜기: 주소와 암호를 출력한다
#   scripts/share.sh stop       # 끄기
# 이 컴퓨터가 켜져 있고 잠들지 않는 동안만 접속된다.
set -euo pipefail
cd "$(dirname "$0")/.."
PORT=8787

stop() {
  pkill -f "ngrok http $PORT" 2>/dev/null || true
  for pid in $(lsof -ti tcp:$PORT 2>/dev/null); do kill -9 "$pid" 2>/dev/null || true; done
}

if [ "${1:-start}" = "stop" ]; then stop; echo "껐어요"; exit 0; fi

stop
(cd frontend && npm run build >/dev/null)
CODE="${DEMO_ACCESS_CODE:-$(python3 -c 'import secrets; print(secrets.token_urlsafe(6))')}"
(cd backend && DEMO_ACCESS_CODE="$CODE" nohup .venv/bin/uvicorn app.main:app --port $PORT > /tmp/pa-share-server.log 2>&1 < /dev/null &)
nohup ngrok http $PORT --log=stdout > /tmp/pa-share-ngrok.log 2>&1 < /dev/null &
sleep 2
# 서버가 도는 동안 이 맥이 잠들지 않게 한다(덮개를 닫으면 잠든다).
SERVER_PID=$(lsof -ti tcp:$PORT 2>/dev/null | head -1 || true)
[ -n "${SERVER_PID:-}" ] && (nohup caffeinate -i -w "$SERVER_PID" > /dev/null 2>&1 < /dev/null &)
for _ in $(seq 1 40); do
  URL=$(curl -s http://127.0.0.1:4040/api/tunnels 2>/dev/null | python3 -c 'import sys,json; t=json.load(sys.stdin)["tunnels"]; print(next((x["public_url"] for x in t if x["public_url"].startswith("https")), ""))' 2>/dev/null || true)
  [ -n "${URL:-}" ] && curl -s -o /dev/null -u "demo:$CODE" "http://localhost:$PORT/api/status" && break
  sleep 1
done
echo "주소: ${URL:-(ngrok 주소를 얻지 못했어요. /tmp/pa-share-ngrok.log 확인)}"
echo "아이디: demo"
echo "암호: $CODE"
