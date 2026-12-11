# 뚝딱 조교 맥 앱

뚝딱 조교를 맥에서 쓰는 앱이다. 창 안에 서버의 웹 화면을 띄우고(앱 안에서는 넓은 창에 맞춘 배치로 선다), 그와 따로 **기기 담당**이 돌면서
서버의 비서가 시킨 일(허락한 폴더의 파일 찾기·읽기, 메모 앱의 메모 찾기·읽기, 맥 캘린더 읽기·쓰기)을 이 맥에서 한다.

설계는 `docs/superpowers/specs/2026-12-11-mac-app-design.md` 에 있다. 서버와 주고받는 모양은 그 문서의
"붙임: 맥 앱과 서버가 주고받는 것"을 그대로 따른다(`Sources/TukddakMacCore/Contract.swift`).

## 빌드 · 테스트 · 실행

macOS 14 이상, Xcode 16(Swift 5.9 이상)이 있으면 된다. 따로 깔 도구는 없다. 모두 `macos/` 에서 돌린다.

```bash
swift build                      # 빌드
swift test                       # 테스트(가짜 서버·가짜 캘린더·가짜 메모로 돈다. 권한을 묻지 않는다)
scripts/build-app.sh             # build/뚝딱 조교.app 을 만든다(릴리스 빌드, 아이콘, 임시 서명)
open "build/뚝딱 조교.app"        # 실행
```

- 아무것도 주지 않으면 임시 서명(`codesign -s -`)을 한다(다른 맥에 나눠 줄 앱은 아래 "다른 맥에 나눠 주기"). 임시 서명은 빌드할 때마다 달라진다. 그래서
  다시 빌드하면 macOS 가 캘린더·메모 권한을 다시 물을 수 있고, 기기 열쇠도 새로 만들어 서버에 다시 등록한다(아래 "알고 둘 것").
- `swift test` 가운데 Spotlight 로 내용을 찾는 테스트 하나는 테스트 폴더가 색인되지 않는 곳이면 건너뛴다
  (`.worktrees/` 처럼 점으로 시작하는 폴더 아래는 색인되지 않는다). 색인된 폴더로 직접 해 보려면:
  `TUKDDAK_SPOTLIGHT_DIR=/색인된/폴더 TUKDDAK_SPOTLIGHT_WORD=낱말 swift test --filter testSpotlightFindsIndexedContent`
- GitHub 의 검사는 우분투에서 돌아 이 폴더를 빌드하지 못한다. 고쳤으면 내 컴퓨터에서 `swift test` 를 돌리고 PR 에 결과를 적는다.

### 창 없이 기기 담당만 돌리기 (`--headless`)

서버 쪽을 터미널에서 맞춰 볼 때 쓴다. 창도 쿠키도 없어서, 로그인이 꺼진 서버(내 컴퓨터의 서버)에 붙인다.
등록, 받은 일, 결과를 한 줄씩 표준 출력에 적는다.

```bash
swift run TukddakMac --headless                                 # 설정의 서버 주소로
swift run TukddakMac --headless --server http://localhost:8799  # 이번 실행에만 다른 서버로
swift run TukddakMac --headless --idle                          # 창이 닫혀 있을 때의 간격(15초)으로
swift run TukddakMac --headless --server http://localhost:8799 -allowedFolders '("/Users/나/Documents/시험지")' -notesEnabled YES   # 설정도 이번 실행에만
```

- 서버에 닿지 않으면 그렇다고 적고 간격을 늘려 가며(2초 → 4초 → 8초 → 15초) 다시 해 본다. 끝내려면 Ctrl-C.
- 다른 기기가 등록돼 밀려나면(409 `replaced`) 그렇다고 적고 끝난다(종료 코드 3).
- 폴더·메모·캘린더는 아래 설정값을 따른다. 메모나 캘린더를 켜 두면 macOS 의 권한 창이 **터미널 앱의 이름으로** 뜬다.

### 내 컴퓨터의 서버에 붙여 보기 (`scripts/run-dev.sh`)

앱을 빌드해, 이번 실행에만 쓰는 서버 주소·폴더·메모·캘린더로 띄운다. 저장된 설정은 바꾸지 않는다.
`backend/scripts/mac_app_check.py` 가 이 스크립트로 띄운 앱에 붙어, 비서의 도구가 이 맥에 닿는지 본다.

```bash
scripts/run-dev.sh http://localhost:8871 ~/Documents/시험지                      # 창이 있는 앱으로
scripts/run-dev.sh http://localhost:8871 ~/Documents/시험지 --notes --calendar   # 메모와 캘린더도 켜서
scripts/run-dev.sh http://localhost:8871 ~/Documents/시험지 --headless           # 창 없이 이 터미널에서
```

- 기본은 `build/뚝딱 조교.app` 을 디버그로 다시 묶어 `open` 으로 띄운다(릴리스로 묶어 둔 것을 덮는다). macOS 는 권한을 **이 앱의 이름으로** 묻는다.
  기기 담당이 적는 줄은 `build/run-dev.log` 에 쌓이고 터미널에 이어서 보인다. Ctrl-C 를 누르면 이 스크립트가 띄운 앱도 끝난다.
- `--headless` 는 위의 `--headless` 와 같다(권한은 터미널의 이름으로 묻는다).
- 폴더, `--notes`, `--calendar` 로 준 것은 실행 인자로 넘어가 저장된 설정을 가린다. 그 실행에서는 설정 창에서 바꿔도 먹지 않는다.

## 다른 맥에 나눠 주기 (`scripts/package-dmg.sh`)

임시 서명한 앱은 다른 맥에서 macOS 가 막는다. 나눠 주려면 Apple 의 Developer ID 인증서로 서명하고, Apple 에 올려 검사(공증)를 받아야 한다.

**한 번만 해 두는 것 (Apple Developer Program 의 계정 소유자가 직접 한다)**

1. 멤버십이 살아 있는지 본다(developer.apple.com/account → 멤버십 세부사항).
2. Developer ID Application 인증서를 이 맥의 키체인에 만든다: Xcode → 설정 → 계정 → Apple ID 를 더하고 → 인증서 관리 → `+` → Developer ID Application.
   `security find-identity -v -p codesigning` 에 `Developer ID Application: 이름 (팀ID)` 가 보이면 됐다.
3. 공증에 쓸 로그인 정보를 키체인에 넣는다. 앱 암호는 account.apple.com 의 '앱 암호'에서 만든다. 암호는 물어볼 때 넣고, 어디에도 적지 않는다.
   `xcrun notarytool store-credentials tukddak --apple-id <Apple ID> --team-id <팀 ID>`

**dmg 만들기**

```bash
SERVER_URL=https://<서버 주소> \
SIGN_IDENTITY="Developer ID Application: 이름 (팀ID)" \
NOTARY_PROFILE=tukddak \
scripts/package-dmg.sh           # build/뚝딱 조교 <버전>.dmg. 공증에 몇 분 걸린다
```

- 스크립트가 하는 일: 릴리스 빌드 → 서버 주소를 앱에 넣기 → 보안 옵션(hardened runtime)과 권한 선언(`Resources/TukddakMac.entitlements`)을 붙여 서명
  → dmg 로 묶어 서명 → 공증 → 확인표 붙이기 → Gatekeeper 가 받아 주는지 확인.
- **서버 주소는 빌드할 때 앱에 들어간다**(Info.plist 의 `TukddakServerURL`). 넣지 않고 빌드한 앱은 내 컴퓨터의 서버(`http://localhost:8787`)를 본다.
  받은 쪽에서 `defaults write` 로 바꾼 값이 있으면 그것이 먼저다.
- **보안 옵션을 켜면 권한 선언에 없는 것은 macOS 가 묻지도 않고 막는다.** 지금 선언한 것은 메모 앱에게 말 걸기와 캘린더 둘이다.
  새 기능이 다른 것(연락처, 미리 알림, 마이크 등)을 쓰게 되면 선언에 더하고, `HARDENED=1 scripts/run-dev.sh …` 로 띄워 `mac_app_check.py` 로 본다.
- 인증서 없이 묶는 길만 보려면 `DRY_RUN=1 SERVER_URL=https://example.com scripts/package-dmg.sh` (임시 서명, 공증 없음. 나눠 주지 못하는 dmg 가 나온다).
- 버전은 `Resources/Info.plist` 의 `CFBundleShortVersionString`, `CFBundleVersion` 이다. 새로 나눠 줄 때마다 올린다.
- 자동 업데이트는 없다. 새 버전은 dmg 를 다시 받아 '응용 프로그램'의 앱을 덮어쓴다.
- 서버에 `/api/device/*` 와 `/api/mac` 이 올라가 있어야 한다. 그 전의 서버를 가리키는 앱은 화면은 뜨지만 맥의 파일·메모·캘린더를 쓰지 못한다.

## 설정값 (`defaults write`)

설정 창에서 바꾸는 것과 같은 값이다. 앱이 켜져 있어도 몇 초 안에 따라간다.
도메인은 `com.tukddak.jogyo.mac` 이고, 묶지 않은 실행 파일(`swift run`)도 같은 곳을 본다.

| 키 | 값 | 기본 |
|---|---|---|
| `serverURL` | 서버 주소 | `http://localhost:8787` |
| `allowedFolders` | 허락한 폴더의 절대 경로들(배열) | 없음 |
| `notesEnabled` | 메모 켜기 | 꺼짐 |
| `calendarEnabled` | 캘린더 켜기 | 꺼짐 |
| `paused` | 잠시 멈춤 | 꺼짐 |
| `disconnected` | '연결 끊기'를 누른 상태(다시 연결할 때까지 등록하지 않는다) | 꺼짐 |
| `webInspector` | 웹 화면에 Safari 의 웹 속성 보기를 붙일 수 있게 한다(로그인이 안 될 때 들여다보는 용도) | 꺼짐 |

```bash
defaults write com.tukddak.jogyo.mac serverURL -string "http://localhost:8787"
defaults write com.tukddak.jogyo.mac allowedFolders -array "$HOME/Documents" "$HOME/Downloads"
defaults write com.tukddak.jogyo.mac notesEnabled -bool true
defaults write com.tukddak.jogyo.mac calendarEnabled -bool true
defaults write com.tukddak.jogyo.mac paused -bool false

defaults read com.tukddak.jogyo.mac            # 지금 값 보기
defaults delete com.tukddak.jogyo.mac          # 모두 처음으로(기기 번호도 지워져 새 기기로 등록된다)
```

앱을 한 번만 다른 서버로 띄우려면 `open "build/뚝딱 조교.app" --args -serverURL http://localhost:8799` 처럼 준다(설정은 바뀌지 않는다).

`deviceId`(기기 번호)도 이 도메인에 있다. 기기 열쇠는 여기에 없고 로그인 키체인에 있다(서비스 `com.tukddak.jogyo.mac`, 계정은 기기 번호).

## macOS 가 묻는 권한

메모와 캘린더는 처음에 꺼져 있어서, 켜기 전에는 아무것도 묻지 않는다.

| 언제 | 무엇을 묻나 | 거절했으면 |
|---|---|---|
| 캘린더를 켤 때(켜 둔 채로 권한이 정해지지 않았으면 앱을 켤 때) | 캘린더 **전체 접근** | 시스템 설정 > 개인정보 보호 및 보안 > 캘린더 |
| 메모를 켤 때 | '메모' 앱을 제어해도 되는지(자동화) | 시스템 설정 > 개인정보 보호 및 보안 > 자동화 |
| 허락한 폴더가 문서·데스크탑·다운로드 안일 때, 처음 찾거나 읽을 때 | 그 폴더에 접근해도 되는지 | 시스템 설정 > 개인정보 보호 및 보안 > 파일 및 폴더 |
| 만든 자료를 처음 받을 때 | 다운로드 폴더에 접근해도 되는지 | 위와 같다 |

권한 창은 사람이 직접 눌러야 한다. 권한이 없는 동안 서버가 시킨 일에는 `permission` 으로 답한다.
캘린더는 권한을 받기 전에는 서버에 "쓸 수 있다"고 알리지 않는다.

## 무엇이 어디에 있나

```
Package.swift                 Swift Package. 실행 파일에 Info.plist 를 넣는다(묶지 않아도 같은 번들 번호를 쓴다)
Resources/Info.plist          번들 번호, 이름, 권한 안내 글
scripts/build-app.sh          .app 으로 묶기
scripts/run-dev.sh            이번 실행에만 쓰는 설정으로 띄우기(내 컴퓨터의 서버에 붙여 볼 때)
Sources/TukddakMacCore/       창이 필요 없는 부분. swift test 로 본다
  Contract.swift              서버와 주고받는 모양: 일의 종류, 오류 코드, 인자 풀기, 결과 싸기
  DeviceClient.swift          /api/device/* 를 부르는 곳(머리, 쿠키, 401·403·409)
  DeviceAgent.swift           기기 담당: 등록 → 받아 오기 → 하기 → 결과 보내기, 잠시 멈춤, 일정 사본
  OperationRouter.swift       받은 일을 파일·메모·캘린더로 나눠 준다. 모르는 일은 거절한다
  FolderScope.swift           허락한 폴더의 울타리(심볼릭 링크, `..`, 숨긴 파일, 꾸러미)
  Files.swift                 파일 찾기(이름·Spotlight 내용·최근 순)와 읽기(12MB)
  Notes.swift                 메모 앱에 보내는 고정 스크립트와 그 결과 풀기
  NotesHTML.swift             메모 본문(HTML)을 글로(24,000자)
  Calendar.swift              일정 옮겨 적기, 회차 찾기, 고쳐도 되는지 보기
  EventKitCalendarBackend.swift  진짜 캘린더(EventKit)
  NavigationPolicy.swift      창 안에서 갈 수 있는 주소. **로그인·결제 때 지나가는 주소 목록(`PassThroughHosts`)이 여기 있다**
  ActivityLog.swift           이 맥에서 한 일의 기록(최근 200건)
  DeviceIdentity.swift        기기 번호와 열쇠(키체인)
  Settings.swift, TimeCodec.swift, JSONValue.swift
Sources/TukddakMac/           앱
  main.swift                  시작(창 / --headless)
  AppController.swift         메뉴 막대, 위쪽 메뉴, 로그인 쿠키 읽기
  BrowserController.swift     창과 웹 화면: 파일 고르기, 파일 받기, 바깥 링크, Google 로그인 알림
  SettingsWindow.swift        설정 창(SwiftUI): 폴더, 메모, 캘린더, 한 일, 연결
  Headless.swift              창 없이 돌리기
Tests/TukddakMacCoreTests/    테스트
```

## 지키는 것

- **웹 화면에는 기기 기능을 열어 주지 않는다.** 화면 안의 스크립트가 부를 통로(메시지 핸들러, 끼워 넣는 스크립트)가 없다.
  시킬 일은 Swift 쪽이 서버에서 직접 받아 온다.
- **할 수 있는 일은 여덟 가지뿐이다**(`DeviceOp`). 이 밖의 일은 `unsupported` 로 거절한다. 임의의 명령이나 스크립트를 돌리는 일은 없다.
- **메모 앱에 보내는 스크립트는 고정된 글이다**(`NotesScript.source`). 서버에서 온 글자(찾는 말, 메모 번호)는 스크립트에 이어 붙이지 않고
  `osascript` 의 인자(`on run argv`)로만 넘긴다. 테스트가 진짜 `osascript` 로 따옴표와 `do shell script` 가 든 인자를 넘겨 글자로만 다뤄지는지 본다.
- **파일은 허락한 폴더 아래만.** 경로의 `..` 은 풀어 보지도 않고 거절하고, 심볼릭 링크는 실제 위치로 푼 뒤에 울타리 안인지 본다.
  점으로 시작하거나 숨김 표시가 된 파일·폴더, 꾸러미(`.app` 등) 안은 찾지도 읽지도 않는다. 서버에는 `문서/시험지/3과 본문.pdf` 꼴로만 나간다.
- **한 일의 기록에는 내용을 남기지 않는다.** 찾은 말, 파일 이름, 메모 제목, 일정 제목과 시각만 남는다
  (`~/Library/Application Support/com.tukddak.jogyo.mac/activity.json`).

## 만들면서 정한 것

설계가 만드는 사람에게 맡긴 것, 그리고 붙임에 적히지 않아 이쪽에서 정한 것이다. 서버의 코드(`backend/app/device.py`, `device_api.py`)와 읽어서 맞춰 보았고,
진짜 서버에 붙여 본 것은 `backend/scripts/mac_app_check.py` 가 보는 길이다(무엇을 봤는지는 PR 에 적는다).

- **빌드.** Swift Package + 묶는 스크립트(Xcode 프로젝트 없음).
- **메모는 `osascript` 를 따로 띄워 묻는다.** 앱 안에서 AppleScript 를 돌리면 오래 걸리는 찾기 동안 창이 멈추고 중간에 끝낼 수 없다. 25초가 넘으면 끝내고 `failed` 로 답한다.
- **찾는 말은 띄어쓰기로 나눠 모두 든 것을 찾는다**("3과 본문" → 이름에 "3과"와 "본문"이 모두 든 파일). 대소문자와 한글 자모 풀림(NFC/NFD)은 가리지 않는다.
  찾은 것은 이름으로 찾은 것(최근 순) 뒤에 내용으로 찾은 것(최근 순)을 붙인다. 폴더와 심볼릭 링크는 결과에 넣지 않는다.
- **Spotlight 로 못 찾으면** 글 파일(txt, md, csv, html 등 1MB 까지)을 직접 열어 본다. PDF·한글 파일의 내용은 Spotlight 가 색인한 것만 찾는다.
- **`files.search` 의 `folder`** 는 결과의 `path` 와 같은 꼴(`문서/시험지`)의 폴더다.
- **폴더 이름**은 Finder 에 보이는 이름("문서", "다운로드")이다. 같은 이름이 둘이면 뒤의 것에 번호가 붙는다("자료 2").
- **`files.read` 가 잘되면 `result` 는 보내지 않는다**(붙임 그대로). 서버가 받지 않는 종류의 파일이면 서버가 200 `{ok: false, message}` 로 답하고
  그 일을 스스로 끝낸다. 그때는 한 일의 기록에 실패로 남기고 `result` 를 또 보내지 않는다. 서버가 4xx 로 거절하면(413 은 `too_big`) 그 말을 `failed` 로 `result` 에 보낸다.
- **오래된 일**(`expires_at` 이 지난 것)은 하지 않고 답도 보내지 않는다. 맥의 시계가 아니라 서버 답의 `Date` 머리로 견준다.
  같은 번호의 일이 다시 와도 한 번만 한다.
- **403** 이면 한 번 다시 등록(`hello`)해 본다. **409** 는 몸이 `{"detail": "replaced"}` 일 때만 밀려난 것으로 본다. 밀려나면 '다시 연결'을 누를 때까지 묻지 않는다.
- **잠시 멈춤**이면 `hello` 로 `paused: true` 를 알린 뒤 아무것도 묻지 않고, 일정 사본도 보내지 않는다.
- **연결 끊기**를 누르면 `DELETE /api/device` 를 보내고, '다시 연결'을 누를 때까지 앱을 다시 켜도 등록하지 않는다.
- **캘린더.**
  - `editable` 은 "고칠 수 있는 캘린더이고, 남이 보낸 초대가 아니다"로 정했다. `editable` 이 아닌 일정을 고치거나 지우라는 일은 `not_allowed` 로 거절한다.
  - 종일 일정은 `start` 가 그날 0시, `end` 가 EventKit 이 주는 값(마지막 날 23:59:59)이고 `all_day: true` 다. 장소가 없으면 `location` 은 `null` 이다.
  - 시각은 그 맥의 시간대로 적는다(`2026-12-18T15:00:00+09:00`). 받을 때 시간대가 없는 시각은 그 맥의 시각으로 읽는다.
  - 시작만 옮기라고 하면 길이를 그대로 두고 끝도 함께 옮긴다. `location` 을 빈 글로 주면 장소를 지운다.
  - 일정 사본의 기간은 오늘 0시의 `past_days` 일 전부터 `future_days` 일 뒤의 날이 끝날 때까지다. 앱을 켤 때(등록할 때), 캘린더가 바뀐 지 2초 뒤, 쓰는 일을 한 뒤, 날이 바뀐 뒤에 보낸다.
  - 한 번뿐인 일정은 `eid` 만으로 찾는다(그사이 시각이 바뀌었어도 같은 일정이다). 되풀이되는 일정은 `occurrence` 가 맞는 회차를 찾는다.
- **바깥 링크.** 창 전체가 서버가 아닌 곳으로 가려 하면 기본 브라우저로 연다. 화면 안의 틀(iframe)은 그대로 둔다.
  뚝딱의 로그인 주소(Supabase)는 서버가 `/api/auth/config` 로 알려 주는 그 한 곳만 지나가게 둔다(앱이 켜질 때 묻고, 닿지 못했으면 화면이 뜬 뒤에 다시 묻는다).
  `supabase.co` 로 끝나는 주소를 모두 두지 않는다. 남이 만든 페이지가 창 안에서 열리게 된다.
- **받는 파일.** 창 전체가 화면이 아닌 것(PDF, 그림)으로 바뀌려 하면 띄우지 않고 '다운로드' 폴더에 받는다. 같은 이름이 있으면 `이름 (2).pdf` 가 된다.
- **웹 화면은 Safari 로 알린다**(User-Agent 에 `Version/… Safari/…` 와 `TukddakApp/버전 (mac)`. 이 끝의 표식을 보고 웹 화면이 넓은 창에 맞춘 배치를 켠다). 로그인·결제 쪽이 낯선 브라우저로 보고 막는 일을 줄이려는 것이다.
- **창.** 제목 줄을 투명하게 두고 화면을 창 맨 위까지 깐다(신호등 단추는 화면의 왼쪽 줄 위에 놓인다). 웹 화면은 눌러도 창이 끌리지 않아서,
  맨 위 28px 에 투명한 손잡이(`WindowGrip`)를 얹었다. 잡고 끌면 창이 움직이고 두 번 누르면 시스템 설정대로 키우거나 접는다.
  화면은 그 높이에 누르는 것을 두지 않는다(`frontend/src/App.css` 의 "넓은 창"). 창의 가장 작은 크기는 940×600 이다.
- **화면이 앱에게 시킬 수 있는 일은 설정 창 열기 하나다.** 화면의 '맥 앱 설정 열기' 단추는 `tukddak-app://settings` 로 가려 하고, 앱이 가로채 설정 창을 띄운다
  (`NavigationPolicy` 의 `.openSettings`). 정확히 그 주소만, 창 전체가 가려 할 때만, 서버의 화면이 한 것만 듣는다. 값은 싣지 못한다.
  허락을 바꾸는 것은 여전히 설정 창에서 사람이 한다.

## 알고 둘 것

- **임시 서명과 기기 열쇠.** 키체인은 항목을 만든 앱의 서명만 믿는다. 다시 빌드한 앱은 전의 열쇠를 읽지 못한다. 그때 macOS 의 암호 창을 띄우지 않고,
  옛 항목을 지우고 기기 번호와 열쇠를 새로 만들어 다시 등록한다(서버에서는 새 기기가 전의 기기를 밀어낸다). 같은 까닭으로 `swift run` 으로 띄운 것과
  `.app` 은 서로 다른 기기다. 둘을 번갈아 띄우면 서로를 밀어낸다.
- **맥이 잠들면** 받지 못한다. 창을 닫아 메뉴 막대에만 있을 때는 앱이 졸지 않게 해 두었다(App Nap 끔). 맥 자체가 잠드는 것은 막지 않는다.
- **Google 로그인**은 앱 안에서 되지 않는다. 가려 하면 알림을 띄우고 가지 않는다.
- **토스 결제**는 카드사마다 거치는 주소가 달라서, 지나가는 주소 목록에 없는 곳으로 창 전체가 옮겨 가면 기본 브라우저가 열리고 결제가 끊긴다.
  그때 Console 에 `바깥 링크를 기본 브라우저로 열어요: <주소>` 가 남는다. `PassThroughHosts` 에 더한다.
- **iCloud 에만 있는 파일**(아직 내려받지 않은 것)은 읽을 때 내려받느라 오래 걸리거나 실패할 수 있다.
- **메모가 아주 많으면** 찾기가 25초를 넘겨 실패할 수 있다. 메모 안의 그림과 첨부는 읽지 않는다. 잠긴 메모는 `locked` 로 답한다.
- **지운 메모**(최근 삭제된 항목)는 폴더 이름("Recently Deleted", "최근 삭제된 항목")으로 가려 뺀다. 다른 언어의 맥에서는 빠지지 않는다.
- **한 계정에 맥 한 대.** 다른 맥이 등록하면 이 맥은 "다른 기기가 연결됐어요"가 되고 멈춘다.
