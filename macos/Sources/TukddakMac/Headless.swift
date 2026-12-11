import Foundation
import TukddakMacCore

/// 창 없이 기기 담당만 돌린다. 쿠키가 없어서 로그인이 없는 서버(내 컴퓨터)에 붙여 쓴다.
enum Headless {
    static let usage = """
    뚝딱 조교 맥 앱

    쓰는 법:
      TukddakMac                         창과 메뉴 막대를 띄워요.
      TukddakMac --headless [옵션]        창 없이 기기 담당만 돌리고, 한 일을 표준 출력에 적어요.

    --headless 의 옵션:
      --server <주소>   이번 실행에만 쓸 서버 주소 (기본: 설정의 serverURL, 없으면 http://localhost:8787)
      --idle            창이 닫혀 있을 때의 간격(15초)으로 물어요. 기본은 창이 보일 때의 간격(2초)이에요.

    폴더·메모·캘린더는 설정(defaults write com.tukddak.jogyo.mac …)을 따라요. macos/README.md 를 봐 주세요.
    """

    static func run(arguments: [String]) -> Never {
        setvbuf(stdout, nil, _IOLBF, 0)
        let settings = AppSettings.standard()
        if let i = arguments.firstIndex(of: "--server") {
            guard i + 1 < arguments.count, let url = AppSettings.normalizedServerURL(arguments[i + 1]) else {
                say("--server 뒤에 http:// 나 https:// 로 시작하는 주소를 적어 주세요.")
                exit(2)
            }
            settings.serverURLOverride = url
        }

        var hooks = DeviceAgent.Hooks()
        hooks.log = { say($0) }
        hooks.onState = { state in
            say("상태: \(state.label)")
            if state == .replaced {
                // 다른 기기가 등록됐다. 창이 없어서 '다시 연결'을 누를 수 없으니 끝낸다.
                exit(3)
            }
        }
        let services = AppServices(settings: settings, cookie: { nil }, hooks: hooks)

        say("뚝딱 조교 기기 담당 (창 없음) \(AppInfo.version)")
        say("서버: \(settings.serverURL.absoluteString)")
        say("기기: \(services.deviceName) / 번호 \(services.identity.identity.deviceId)\(services.identity.created ? " (새로 만듦)" : "")\(services.identity.ephemeral ? " (열쇠를 키체인에 두지 못해 이번 실행에만 써요)" : "")")
        let caps = services.router.capabilities()
        say("폴더: \(caps.folders.isEmpty ? "없음" : caps.folders.joined(separator: ", ")) / 메모: \(settings.notesEnabled ? "켬" : "끔") / 캘린더: \(settings.calendarEnabled ? "켬" : "끔")")
        if settings.disconnected { say("설정에 '연결 끊기'가 남아 있어요. defaults delete \(AppInfo.bundleIdentifier) disconnected 로 지우면 다시 등록해요.") }
        if settings.paused { say("'잠시 멈춤'이 켜져 있어요. 시킬 일을 받지 않아요.") }

        if settings.calendarEnabled, services.calendarBackend.authorization() == .notDetermined {
            say("캘린더 권한을 청해요. macOS 의 창에서 허용해 주세요.")
            services.calendarBackend.requestAccess { granted in
                say(granted ? "캘린더 권한을 받았어요." : "캘린더 권한을 받지 못했어요.")
                Task { await services.agent.wake() }
            }
        }

        let foreground = !arguments.contains("--idle")
        Task {
            await services.agent.setForeground(foreground)
            await services.agent.start()
        }
        RunLoop.main.run()
        exit(0)
    }

    private static let clock: DateFormatter = {
        let f = DateFormatter()
        f.locale = Locale(identifier: "en_US_POSIX")
        f.dateFormat = "HH:mm:ss"
        return f
    }()

    private static let lock = NSLock()

    static func say(_ line: String) {
        lock.lock()
        defer { lock.unlock() }
        print("\(clock.string(from: Date())) \(line)")
    }
}
