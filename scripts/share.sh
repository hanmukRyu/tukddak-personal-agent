#!/usr/bin/env bash
# 데모를 외부에서 접속할 수 있게 연다(ngrok). 뚝딱 계정으로 로그인한 사람만 쓸 수 있고, 비서의 웹 조회는 내부 주소를 열지 못한다.
#   scripts/share.sh             # 켜기: 뚝딱 계정 로그인(.env 의 SUPABASE_URL, SUPABASE_PUBLISHABLE_KEY 가 있어야 한다)
#   scripts/share.sh password    # 켜기: 예전 방식(아이디 demo + 접속 암호). 암호는 지난번 것을 그대로 쓴다
#   scripts/share.sh stop        # 끄기
# 이 컴퓨터가 켜져 있고 잠들지 않는 동안만 접속된다.
set -euo pipefail
cd "$(dirname "$0")/.."
PORT=8787
MODE="${1:-login}"

# 프로세스는 포트로 골라 끈다(이름으로 끄면 다른 프로젝트의 서버까지 꺼진다). 4040 은 ngrok 의 관리 포트.
stop_port() { for pid in $(lsof -ti "tcp:$1" 2>/dev/null); do kill "$pid" 2>/dev/null || true; done; }

if [ "$MODE" = "stop" ]; then stop_port 4040; stop_port $PORT; echo "껐어요"; exit 0; fi

stop_port $PORT
(cd frontend && npm run build >/dev/null)
sleep 1
for pid in $(lsof -ti tcp:$PORT 2>/dev/null); do kill -9 "$pid" 2>/dev/null || true; done

if [ "$MODE" = "password" ]; then
  # 암호는 저장해 두고 다시 켤 때 그대로 쓴다. 저장소 밖에 둔다.
  CODE_FILE=/tmp/pa-share-code.txt
  CODE="${DEMO_ACCESS_CODE:-$(cat "$CODE_FILE" 2>/dev/null || python3 -c 'import secrets; print(secrets.token_urlsafe(6))')}"
  (umask 077; printf '%s' "$CODE" > "$CODE_FILE")
  export DEMO_ACCESS_CODE="$CODE" REQUIRE_LOGIN=
else
  # 세션 쿠키 서명 키도 저장해 두고 다시 쓴다(서버를 다시 켜도 로그인이 풀리지 않게). 저장소 밖에 둔다.
  SECRET_FILE=/tmp/pa-session-secret.txt
  [ -s "$SECRET_FILE" ] || (umask 077; python3 -c 'import secrets; print(secrets.token_urlsafe(32), end="")' > "$SECRET_FILE")
  # 선생님의 뚝딱 로그인 토큰을 DB 에 암호화해 둘 때 쓰는 키. 같은 이유로 저장해 두고 다시 쓴다.
  TOKEN_KEY_FILE=/tmp/pa-token-key.txt
  [ -s "$TOKEN_KEY_FILE" ] || (umask 077; python3 -c 'import base64, os; print(base64.urlsafe_b64encode(os.urandom(32)).decode(), end="")' > "$TOKEN_KEY_FILE")
  export REQUIRE_LOGIN=1 SESSION_SECRET="$(cat "$SECRET_FILE")" TOKEN_ENCRYPTION_KEY="$(cat "$TOKEN_KEY_FILE")" DEMO_ACCESS_CODE=
fi
# 서브셸 전체의 출력을 로그로 돌린다. (명령에만 돌리면 서브셸이 이 스크립트의 출력 파이프를 붙잡아, `share.sh | tail` 이 끝나지 않는다.)
(cd backend && exec nohup .venv/bin/uvicorn app.main:app --port $PORT) > /tmp/pa-share-server.log 2>&1 < /dev/null &
SERVER_PID=$!
# ngrok 은 이미 떠 있으면 그대로 둔다(주소가 바뀌지 않게).
lsof -ti tcp:4040 >/dev/null 2>&1 || nohup ngrok http $PORT --log=stdout > /tmp/pa-share-ngrok.log 2>&1 < /dev/null &
# 서버가 도는 동안 이 맥이 잠들지 않게 한다(덮개를 닫으면 잠든다).
nohup caffeinate -i -w "$SERVER_PID" > /dev/null 2>&1 < /dev/null &
for _ in $(seq 1 40); do
  URL=$(curl -s http://127.0.0.1:4040/api/tunnels 2>/dev/null | python3 -c 'import sys,json; t=json.load(sys.stdin)["tunnels"]; print(next((x["public_url"] for x in t if x["public_url"].startswith("https")), ""))' 2>/dev/null || true)
  [ -n "${URL:-}" ] && curl -s -o /dev/null "http://localhost:$PORT/api/auth/config" && break
  sleep 1
done
echo "주소: ${URL:-(ngrok 주소를 얻지 못했어요. /tmp/pa-share-ngrok.log 확인)}"
if [ "$MODE" = "password" ]; then
  echo "아이디: demo"
  echo "암호: /tmp/pa-share-code.txt 에 있어요"
else
  echo "로그인: 뚝딱 계정(카카오·네이버·Google·이메일)"
  echo "소셜 로그인이 이 주소로 돌아오려면 뚝딱 Supabase 의 Redirect URLs 에 위 주소가 들어 있어야 해요."
fi
