import AppKit
import TukddakMacCore
@preconcurrency import WebKit

/// 앱의 뼈대: 창, 메뉴 막대, 설정 창, 기기 담당을 잇는다.
final class AppController: NSObject, NSApplicationDelegate, NSMenuDelegate, WKHTTPCookieStoreObserver {
    private var services: AppServices!
    private var browser: BrowserController!
    private var statusItem: NSStatusItem!
    private var settingsWindow: SettingsWindowController?
    private var state: AgentState = .starting
    private var activity: NSObjectProtocol?

    /// 창에서 로그인해 받은 세션 쿠키. 기기 담당이 다른 스레드에서 읽는다.
    private let cookieLock = NSLock()
    private var sessionCookie: String?

    func applicationDidFinishLaunching(_ notification: Notification) {
        var hooks = DeviceAgent.Hooks()
        hooks.onState = { [weak self] state in
            DispatchQueue.main.async { self?.agentStateChanged(state) }
        }
        hooks.log = { NSLog("기기 담당: %@", $0) }
        services = AppServices(cookie: { [weak self] in self?.currentCookie() }, hooks: hooks)

        buildMainMenu()
        buildStatusItem()

        browser = BrowserController(settings: services.settings)
        browser.onVisibilityChange = { [weak self] visible in
            guard let agent = self?.services.agent else { return }
            Task { await agent.setForeground(visible) }
        }
        browser.onOpenSettings = { [weak self] in self?.openSettings() }
        browser.onPageFinished = { [weak self] in
            self?.refreshCookie()
            if self?.learnedLoginHost == false { self?.learnLoginHost() }      // 켤 때 서버에 닿지 못했으면 화면이 뜬 뒤에 다시 묻는다
        }
        WKWebsiteDataStore.default().httpCookieStore.add(self)

        browser.show()
        // 로그인 쿠키를 먼저 읽고 기기 담당을 켠다. 쿠키 저장소가 답하지 않아도 2초 뒤에는 켠다(start 는 한 번만 듣는다).
        let agent = services.agent
        refreshCookie { Task { await agent.start() } }
        DispatchQueue.main.asyncAfter(deadline: .now() + 2) { Task { await agent.start() } }
        learnLoginHost()

        // 캘린더를 켜 둔 채로 권한이 아직 정해지지 않았으면(새로 빌드했거나 실행 인자로 켰을 때) 설정 창을 열지 않아도 한 번 묻는다.
        if services.settings.calendarEnabled, services.calendarBackend.authorization() == .notDetermined {
            services.calendarBackend.requestAccess { _ in Task { await agent.wake() } }
        }

        // 창을 닫아 메뉴 막대에만 남아 있을 때도 제때 묻게 한다(macOS 가 앱을 재우면 서버가 맥이 꺼진 줄 안다).
        // 맥 자체가 잠드는 것은 막지 않는다.
        activity = ProcessInfo.processInfo.beginActivity(options: [.userInitiatedAllowingIdleSystemSleep],
                                                         reason: "서버가 시킨 일을 받아 오는 중")

        // 설정이 밖에서 바뀌어도(defaults write) 곧 따라간다
        NotificationCenter.default.addObserver(forName: UserDefaults.didChangeNotification, object: services.settings.defaults, queue: .main) { [weak self] _ in
            guard let self else { return }
            let agent = self.services.agent
            Task { await agent.wake() }
            self.updateStatusItem()
        }
    }

    func applicationShouldTerminateAfterLastWindowClosed(_ sender: NSApplication) -> Bool { false }

    func applicationShouldHandleReopen(_ sender: NSApplication, hasVisibleWindows flag: Bool) -> Bool {
        if !flag { openWindow() }
        return true
    }

    // MARK: 기기 담당의 상태

    private func agentStateChanged(_ new: AgentState) {
        let old = state
        state = new
        updateStatusItem()
        settingsWindow?.model.state = new
        if new == .connected, old != .connected { browser.serverBecameReachable() }
    }

    // MARK: 로그인 쿠키

    private func currentCookie() -> String? {
        cookieLock.lock()
        defer { cookieLock.unlock() }
        return sessionCookie
    }

    func cookiesDidChange(in cookieStore: WKHTTPCookieStore) {
        refreshCookie()
    }

    /// 웹 화면의 쿠키 저장소에서 서버의 세션 쿠키(`pa_session`)를 읽어 둔다. 바뀌었으면 기기 담당을 깨운다.
    private func refreshCookie(then done: (() -> Void)? = nil) {
        let host = (services.settings.serverURL.host ?? "").lowercased()
        WKWebsiteDataStore.default().httpCookieStore.getAllCookies { [weak self] cookies in
            guard let self else { return }
            let value = cookies.first { cookie in
                guard cookie.name == DeviceClient.sessionCookieName else { return false }
                let domain = cookie.domain.lowercased().trimmingCharacters(in: CharacterSet(charactersIn: "."))
                return domain == host || host.hasSuffix("." + domain)
            }?.value
            self.cookieLock.lock()
            let changed = self.sessionCookie != value
            self.sessionCookie = value
            self.cookieLock.unlock()
            if changed {
                let agent = self.services.agent
                Task { await agent.wake() }
            }
            done?()
        }
    }

    /// 서버가 쓰는 로그인 주소(뚝딱의 Supabase)를 물어, 로그인 도중 창 안에서 지나가게 둔다.
    private var learnedLoginHost = false

    private func learnLoginHost() {
        let server = services.settings.serverURL
        let url = server.appendingPathComponent("api/auth/config")
        var request = URLRequest(url: url)
        request.timeoutInterval = 10
        URLSession(configuration: .ephemeral).dataTask(with: request) { [weak self] data, _, _ in
            guard let data, let config = try? JSONValue.from(data: data) else { return }      // 서버에 닿지 못했다. 화면이 뜬 뒤에 다시 묻는다
            let host = config["supabase_url"]?.stringValue.flatMap { URL(string: $0)?.host?.lowercased() }
            DispatchQueue.main.async {
                guard let self, self.services.settings.serverURL == server else { return }
                self.learnedLoginHost = true      // 로그인이 꺼진 서버(내 컴퓨터)는 주소가 없다. 그것도 답이다
                if let host { self.browser.policy.extraHosts.insert(host) }
            }
        }.resume()
    }

    // MARK: 메뉴 막대

    private func buildStatusItem() {
        statusItem = NSStatusBar.system.statusItem(withLength: NSStatusItem.variableLength)
        let menu = NSMenu()
        menu.delegate = self
        statusItem.menu = menu
        updateStatusItem()
    }

    private func updateStatusItem() {
        let paused = services.settings.paused
        let symbol: String
        switch state {
        case .connected: symbol = "hammer.fill"
        case .paused: symbol = "pause.circle"
        default: symbol = paused ? "pause.circle" : "hammer"
        }
        let image = NSImage(systemSymbolName: symbol, accessibilityDescription: "뚝딱 조교")
        image?.isTemplate = true
        statusItem.button?.image = image
        if image == nil { statusItem.button?.title = "뚝딱" }
        statusItem.button?.toolTip = "뚝딱 조교 · \(state.label)"
    }

    func menuNeedsUpdate(_ menu: NSMenu) {
        guard menu === statusItem.menu else { return }
        menu.removeAllItems()
        let status = NSMenuItem(title: state.label, action: nil, keyEquivalent: "")
        status.isEnabled = false
        menu.addItem(status)
        menu.addItem(.separator())
        menu.addItem(item("창 열기", #selector(openWindow)))
        menu.addItem(item("설정…", #selector(openSettings), key: ","))
        let pause = item("잠시 멈춤", #selector(togglePause))
        pause.state = services.settings.paused ? .on : .off
        menu.addItem(pause)
        if state == .replaced || state == .disconnected {
            menu.addItem(item("다시 연결", #selector(reconnect)))
        }
        menu.addItem(.separator())
        menu.addItem(item("끝내기", #selector(quit), key: "q"))
    }

    private func item(_ title: String, _ action: Selector, key: String = "") -> NSMenuItem {
        let i = NSMenuItem(title: title, action: action, keyEquivalent: key)
        i.target = self
        return i
    }

    @objc func openWindow() {
        browser.show()
    }

    @objc func openSettings() {
        if settingsWindow == nil {
            settingsWindow = SettingsWindowController(services: services, onServerChanged: { [weak self] in
                guard let self else { return }
                self.browser.policy.extraHosts = []
                self.learnedLoginHost = false
                self.browser.loadServer()
                self.refreshCookie()
                self.learnLoginHost()
            })
        }
        settingsWindow?.model.state = state
        settingsWindow?.show()
    }

    @objc func togglePause() {
        services.settings.paused.toggle()
        let agent = services.agent
        Task { await agent.wake() }
        updateStatusItem()
    }

    @objc func reconnect() {
        let agent = services.agent
        Task { await agent.reconnect() }
    }

    @objc func reloadPage() {
        browser.reload()
    }

    @objc func quit() {
        NSApp.terminate(nil)
    }

    // MARK: 위쪽 메뉴

    /// 복사·붙여넣기 같은 단축키는 위쪽 메뉴에 항목이 있어야 웹 화면에서 듣는다.
    private func buildMainMenu() {
        let main = NSMenu()

        let appMenu = NSMenu()
        appMenu.addItem(withTitle: "뚝딱 조교에 관하여", action: #selector(NSApplication.orderFrontStandardAboutPanel(_:)), keyEquivalent: "")
        appMenu.addItem(.separator())
        appMenu.addItem(item("설정…", #selector(openSettings), key: ","))
        appMenu.addItem(.separator())
        appMenu.addItem(withTitle: "뚝딱 조교 가리기", action: #selector(NSApplication.hide(_:)), keyEquivalent: "h")
        let others = appMenu.addItem(withTitle: "기타 가리기", action: #selector(NSApplication.hideOtherApplications(_:)), keyEquivalent: "h")
        others.keyEquivalentModifierMask = [.command, .option]
        appMenu.addItem(withTitle: "모두 보기", action: #selector(NSApplication.unhideAllApplications(_:)), keyEquivalent: "")
        appMenu.addItem(.separator())
        appMenu.addItem(item("뚝딱 조교 끝내기", #selector(quit), key: "q"))
        add(appMenu, titled: "뚝딱 조교", to: main)

        let edit = NSMenu(title: "편집")
        edit.addItem(withTitle: "실행 취소", action: Selector(("undo:")), keyEquivalent: "z")
        let redo = edit.addItem(withTitle: "실행 복귀", action: Selector(("redo:")), keyEquivalent: "z")
        redo.keyEquivalentModifierMask = [.command, .shift]
        edit.addItem(.separator())
        edit.addItem(withTitle: "오려두기", action: #selector(NSText.cut(_:)), keyEquivalent: "x")
        edit.addItem(withTitle: "복사하기", action: #selector(NSText.copy(_:)), keyEquivalent: "c")
        edit.addItem(withTitle: "붙여넣기", action: #selector(NSText.paste(_:)), keyEquivalent: "v")
        edit.addItem(withTitle: "모두 선택", action: #selector(NSText.selectAll(_:)), keyEquivalent: "a")
        add(edit, titled: "편집", to: main)

        let view = NSMenu(title: "보기")
        view.addItem(item("새로 고침", #selector(reloadPage), key: "r"))
        add(view, titled: "보기", to: main)

        let windowMenu = NSMenu(title: "윈도우")
        windowMenu.addItem(item("뚝딱 조교 창 열기", #selector(openWindow), key: "0"))
        windowMenu.addItem(withTitle: "닫기", action: #selector(NSWindow.performClose(_:)), keyEquivalent: "w")
        windowMenu.addItem(withTitle: "최소화", action: #selector(NSWindow.performMiniaturize(_:)), keyEquivalent: "m")
        add(windowMenu, titled: "윈도우", to: main)
        NSApp.windowsMenu = windowMenu

        NSApp.mainMenu = main
    }

    private func add(_ menu: NSMenu, titled title: String, to main: NSMenu) {
        let holder = NSMenuItem(title: title, action: nil, keyEquivalent: "")
        menu.title = title
        holder.submenu = menu
        main.addItem(holder)
    }
}
