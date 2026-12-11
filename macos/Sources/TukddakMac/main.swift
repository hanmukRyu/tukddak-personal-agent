import AppKit
import TukddakMacCore

// 뚝딱 조교 맥 앱.
//   (인자 없음)   창과 메뉴 막대를 띄우고 기기 담당을 돌린다.
//   --headless    창 없이 기기 담당만 돌린다. 한 일을 표준 출력에 적는다(서버 쪽을 터미널에서 맞춰 볼 때 쓴다).

// 다시 빌드해 서명이 바뀐 앱이 예전 열쇠를 읽으려 할 때 키체인 암호 창이 뜨지 않게 한다(읽지 못하면 새로 등록한다).
KeychainKeyStore.disableKeychainPrompts()

let arguments = CommandLine.arguments
if arguments.contains("--help") || arguments.contains("-h") {
    print(Headless.usage)
    exit(0)
}
if arguments.contains("--headless") {
    Headless.run(arguments: arguments)
}

let app = NSApplication.shared
let controller = AppController()
app.delegate = controller
app.setActivationPolicy(.regular)
app.run()
