#!/bin/bash
# 다른 맥에 나눠 줄 `build/뚝딱 조교 <버전>.dmg` 를 만든다: 빌드 → 서명 → dmg → 공증 → 확인표 붙이기.
#
#   SERVER_URL=https://… SIGN_IDENTITY="Developer ID Application: 이름 (팀ID)" NOTARY_PROFILE=tukddak scripts/package-dmg.sh
#
#   SERVER_URL       앱에 넣는 서버 주소. https 여야 한다
#   SIGN_IDENTITY    키체인에 있는 Developer ID Application 인증서의 이름. `security find-identity -v -p codesigning` 에 보인다
#   NOTARY_PROFILE   공증에 쓰는 로그인 정보의 이름. 한 번 만들어 둔다(비밀번호는 키체인에만 남는다. 이 스크립트와 저장소에는 적지 않는다):
#                      xcrun notarytool store-credentials tukddak --apple-id <Apple ID> --team-id <팀 ID>
#                    주지 않으면 서명만 한 dmg 를 만든다. 공증하지 않은 앱은 다른 맥에서 macOS 가 막는다
#   DRY_RUN=1        인증서 없이 묶는 길만 본다: 임시 서명, 공증 없음. 이 dmg 는 나눠 주지 못한다
set -euo pipefail

cd "$(dirname "$0")/.."
ROOT="$(pwd)"
APP_NAME="뚝딱 조교"
APP="$ROOT/build/$APP_NAME.app"
DRY_RUN="${DRY_RUN:-0}"

: "${SERVER_URL:?SERVER_URL 을 주세요(앱에 넣는 서버 주소)}"
if [ "$DRY_RUN" = 1 ]; then
  echo "** 묶는 길만 보는 실행이에요. 이 dmg 는 나눠 주지 못해요(임시 서명, 공증 없음)."
  unset SIGN_IDENTITY NOTARY_PROFILE
else
  case "$SERVER_URL" in
    https://*) ;;
    *) echo "나눠 줄 앱의 서버 주소는 https:// 여야 해요: $SERVER_URL" >&2; exit 2 ;;
  esac
  : "${SIGN_IDENTITY:?SIGN_IDENTITY 를 주세요(Developer ID Application 인증서의 이름)}"
  case "$SIGN_IDENTITY" in
    "Developer ID Application:"*) ;;
    *) echo "SIGN_IDENTITY 는 'Developer ID Application: …' 인증서여야 해요(다른 인증서로 서명한 앱은 공증을 받지 못해요)." >&2; exit 2 ;;
  esac
fi

if [ "$DRY_RUN" = 1 ]; then
  SERVER_URL="$SERVER_URL" HARDENED=1 scripts/build-app.sh release
else
  SERVER_URL="$SERVER_URL" SIGN_IDENTITY="$SIGN_IDENTITY" scripts/build-app.sh release
fi

VERSION="$(/usr/libexec/PlistBuddy -c 'Print :CFBundleShortVersionString' "$APP/Contents/Info.plist")"
DMG="$ROOT/build/$APP_NAME $VERSION.dmg"
STAGE="$ROOT/build/dmg-stage"

echo "==> 서명 확인"
codesign --verify --deep --strict --verbose=2 "$APP"
codesign -d --entitlements - "$APP" 2>/dev/null | grep -q "com.apple.security.personal-information.calendars" \
  || { echo "권한 선언이 서명에 들어가지 않았어요." >&2; exit 1; }

echo "==> $DMG"
rm -rf "$STAGE" "$DMG"
mkdir -p "$STAGE"
cp -R "$APP" "$STAGE/"
ln -s /Applications "$STAGE/Applications"      # 창에서 앱을 '응용 프로그램'으로 끌어다 놓게
hdiutil create -volname "$APP_NAME" -srcfolder "$STAGE" -fs HFS+ -format UDZO -ov "$DMG" >/dev/null
rm -rf "$STAGE"

if [ "$DRY_RUN" = 1 ]; then
  echo
  echo "묶는 길을 봤어요: $DMG (나눠 주지 못하는 dmg 예요)"
  exit 0
fi

codesign --force --timestamp --sign "$SIGN_IDENTITY" "$DMG"

if [ -z "${NOTARY_PROFILE:-}" ]; then
  echo
  echo "서명만 한 dmg 예요: $DMG"
  echo "공증하지 않아서 다른 맥에서는 macOS 가 막아요. NOTARY_PROFILE 을 주고 다시 돌리세요."
  exit 0
fi

echo "==> 공증(Apple 에 올려 검사받는다. 몇 분 걸린다)"
xcrun notarytool submit "$DMG" --keychain-profile "$NOTARY_PROFILE" --wait
echo "==> 확인표 붙이기"
xcrun stapler staple "$DMG"
xcrun stapler validate "$DMG"
echo "==> 다른 맥에서 열리는지(Gatekeeper)"
spctl --assess --type open --context context:primary-signature --verbose=2 "$DMG"

echo
echo "나눠 줄 수 있어요: $DMG"
