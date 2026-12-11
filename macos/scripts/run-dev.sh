#!/bin/bash
# 뚝딱 조교 맥 앱을 빌드해, 이번 실행에만 쓰는 설정으로 띄운다(저장된 설정은 바꾸지 않는다).
#
#   scripts/run-dev.sh <서버 주소> [허락할 폴더 …] [--notes] [--calendar] [--headless] [--idle]
#
#   scripts/run-dev.sh http://localhost:8871 ~/Documents/시험지
#   scripts/run-dev.sh http://localhost:8871 ~/Documents/시험지 --notes --calendar
#   scripts/run-dev.sh http://localhost:8871 ~/Documents/시험지 --headless
#
# - 기본은 `build/뚝딱 조교.app` 을 디버그로 묶어 `open` 으로 띄운다. macOS 가 이 앱의 이름으로 권한(메모, 캘린더, 폴더)을 묻는다.
#   기기 담당이 한 일은 build/run-dev.log 에 적히고 이 터미널에 이어서 보인다. Ctrl-C 를 누르면 띄운 앱도 끝낸다.
# - --headless 는 창 없이 기기 담당만 이 터미널에서 돌린다(로그인이 꺼진 서버에만 붙는다). 권한은 터미널의 이름으로 묻는다.
# - 폴더를 주면 이번 실행의 '허락한 폴더'가 그것으로 바뀐다. --notes, --calendar 는 이번 실행에서 메모와 캘린더를 켠다.
#   이렇게 준 것은 설정 창에서 바꿔도 이번 실행에는 먹지 않는다(실행 인자가 저장된 설정을 가린다).
set -euo pipefail

cd "$(dirname "$0")/.."
ROOT="$(pwd)"
APP="$ROOT/build/뚝딱 조교.app"
LOG="$ROOT/build/run-dev.log"

usage() { sed -n '2,14p' "$0" | sed 's/^# \{0,1\}//'; }

SERVER=""
FOLDERS=()
NOTES=0
CALENDAR=0
HEADLESS=0
IDLE=0
for arg in "$@"; do
  case "$arg" in
    -h|--help) usage; exit 0 ;;
    --notes) NOTES=1 ;;
    --calendar) CALENDAR=1 ;;
    --headless) HEADLESS=1 ;;
    --idle) IDLE=1 ;;
    -*) echo "모르는 옵션이에요: $arg" >&2; usage >&2; exit 2 ;;
    *)
      if [ -z "$SERVER" ]; then
        SERVER="$arg"
      else
        if [ ! -d "$arg" ]; then echo "폴더가 아니에요: $arg" >&2; exit 2; fi
        FOLDERS+=("$(cd "$arg" && pwd -P)")
      fi ;;
  esac
done
case "$SERVER" in
  http://*|https://*) ;;
  *) echo "서버 주소를 http:// 나 https:// 로 시작하게 적어 주세요." >&2; usage >&2; exit 2 ;;
esac

# 실행 인자로 준 설정은 그 실행에만 쓰인다(UserDefaults 의 인자 영역). 폴더 목록은 옛 plist 꼴의 배열로 적는다.
ARGS=(-serverURL "$SERVER")
if [ "${#FOLDERS[@]}" -gt 0 ]; then
  LIST=""
  for f in "${FOLDERS[@]}"; do
    escaped="$(printf '%s' "$f" | sed -e 's/\\/\\\\/g' -e 's/"/\\"/g')"
    LIST="$LIST${LIST:+,}\"$escaped\""
  done
  ARGS+=(-allowedFolders "($LIST)")
fi
[ "$NOTES" = 1 ] && ARGS+=(-notesEnabled YES)
[ "$CALENDAR" = 1 ] && ARGS+=(-calendarEnabled YES)

if [ "$HEADLESS" = 1 ]; then
  swift build --product TukddakMac
  BIN="$(swift build --show-bin-path)/TukddakMac"
  EXTRA=(--headless --server "$SERVER")
  [ "$IDLE" = 1 ] && EXTRA+=(--idle)
  exec "$BIN" "${EXTRA[@]}" "${ARGS[@]}"
fi

scripts/build-app.sh debug
: > "$LOG"
echo "==> 띄워요: $APP ($SERVER)"
echo "    기록: $LOG  ·  끝내려면 Ctrl-C (또는 메뉴 막대의 '끝내기')"
TAG="run-dev-$$-$(date +%s)"      # 이 스크립트가 띄운 앱을 가려내는 표(앱은 이 인자를 쓰지 않는다)
open -n -W "$APP" --stdout "$LOG" --stderr "$LOG" --args "${ARGS[@]}" -runDevTag "$TAG" &
OPEN_PID=$!
tail -n +1 -f "$LOG" &
TAIL_PID=$!

stop() {
  trap - INT TERM
  # 이 스크립트가 띄운 앱만 끝낸다
  pkill -f -- "-runDevTag $TAG" 2>/dev/null || true
  kill "$TAIL_PID" 2>/dev/null || true
  wait "$OPEN_PID" 2>/dev/null || true
  exit 0
}
trap stop INT TERM
wait "$OPEN_PID" || true
kill "$TAIL_PID" 2>/dev/null || true
