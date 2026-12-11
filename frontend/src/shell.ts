/** 우리 앱(뚝딱 조교)의 창 안인가, 그리고 넓은 창에 맞춘 배치를 쓰는가.
    앱은 브라우저 이름 끝에 `TukddakApp/버전 (기기)` 를 붙여 보낸다. 맥 앱은 (mac)이다(macos/Sources/TukddakMac/BrowserController.swift).
    브라우저로 들어온 화면에는 이 표식이 없어서 전과 같다. */
const app = /\bTukddakApp\/[\w.]+ \((\w+)\)/.exec(navigator.userAgent)

/** 앱이 도는 기기: 'mac' 등. 앱 안이 아니면 null. */
export const APP_DEVICE: string | null = app ? app[1] : null

/** 넓은 배치(왼쪽 줄, 넓은 대화, 옆 창)를 쓰는가. 지금은 맥 앱뿐이다. 아이패드 앱이 생기면 여기에 더한다(아이폰 앱은 휴대폰 화면을 그대로 쓴다). */
export const DESK = APP_DEVICE === 'mac'

// 화면 밖(document.body)에 띄우는 창(보낸 자료 창 등)도 넓은 창에 맞게 서도록 문서에 표시해 둔다.
if (DESK) document.documentElement.classList.add('desk')

/** 앱의 설정 창을 연다. 앱이 이 주소로 가는 것을 가로채 설정 창을 띄운다(주소에는 아무 값도 싣지 않는다). */
export const openAppSettings = () => { location.href = 'tukddak-app://settings' }

/** 이 계정의 맥이 지금 어떤가(/api/mac). on: 켜져 있다 · paused: 잠시 멈춤 · off: 등록은 됐는데 묻지 않는다 · none: 아직 등록되지 않았다. */
export type MacState = 'on' | 'paused' | 'off' | 'none'
export const macState = (mac: { connected?: boolean; paused?: boolean; online?: boolean } | null): MacState =>
  !mac?.connected ? 'none' : mac.paused ? 'paused' : mac.online ? 'on' : 'off'
