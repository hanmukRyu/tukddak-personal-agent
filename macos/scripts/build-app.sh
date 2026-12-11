#!/bin/bash
# 뚝딱 조교 맥 앱을 빌드해 `build/뚝딱 조교.app` 으로 묶는다.
#
#   scripts/build-app.sh            릴리스로 빌드해 묶는다
#   scripts/build-app.sh debug      디버그로 빌드해 묶는다
#
# 이 맥에는 서명 인증서가 없어서 임시 서명(ad-hoc)을 한다. 임시 서명은 빌드할 때마다 달라져서
# macOS 가 캘린더·메모 권한을 다시 물을 수 있다.
set -euo pipefail

cd "$(dirname "$0")/.."
ROOT="$(pwd)"
CONFIG="${1:-release}"
APP_NAME="뚝딱 조교"
APP="$ROOT/build/$APP_NAME.app"
ICON_SOURCE="$ROOT/../frontend/public/tukddak-icon-512.png"

echo "==> swift build -c $CONFIG"
swift build -c "$CONFIG" --product TukddakMac
BIN="$(swift build -c "$CONFIG" --show-bin-path)/TukddakMac"

echo "==> $APP"
rm -rf "$APP"
mkdir -p "$APP/Contents/MacOS" "$APP/Contents/Resources"
cp "$BIN" "$APP/Contents/MacOS/TukddakMac"
cp "$ROOT/Resources/Info.plist" "$APP/Contents/Info.plist"
printf 'APPL????' > "$APP/Contents/PkgInfo"

if [ -f "$ICON_SOURCE" ]; then
  echo "==> 아이콘"
  ICONSET="$ROOT/build/AppIcon.iconset"
  rm -rf "$ICONSET"
  mkdir -p "$ICONSET"
  for size in 16 32 128 256; do
    sips -z "$size" "$size" "$ICON_SOURCE" --out "$ICONSET/icon_${size}x${size}.png" >/dev/null
    double=$((size * 2))
    sips -z "$double" "$double" "$ICON_SOURCE" --out "$ICONSET/icon_${size}x${size}@2x.png" >/dev/null
  done
  # 원본이 512 라서 512@2x(1024)는 만들지 않는다
  sips -z 512 512 "$ICON_SOURCE" --out "$ICONSET/icon_512x512.png" >/dev/null
  iconutil -c icns "$ICONSET" -o "$APP/Contents/Resources/AppIcon.icns"
  rm -rf "$ICONSET"
else
  echo "    아이콘 원본이 없어 아이콘 없이 묶어요: $ICON_SOURCE"
fi

echo "==> 임시 서명"
codesign --force --sign - --identifier com.tukddak.jogyo.mac "$APP"
codesign --verify --strict "$APP"

echo
echo "만들었어요: $APP"
echo "열기: open \"$APP\""
