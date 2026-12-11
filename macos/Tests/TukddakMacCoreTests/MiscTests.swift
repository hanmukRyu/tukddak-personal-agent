import XCTest
@testable import TukddakMacCore

final class NavigationPolicyTests: XCTestCase {
    let policy = NavigationPolicy(serverURL: URL(string: "https://jogyo.example.com")!, extraHosts: ["auth.tukddak.example"])

    private func decide(_ url: String, main: Bool = true) -> NavigationPolicy.Decision {
        policy.decide(url: URL(string: url)!, isMainFrame: main)
    }

    func testServerPagesStayInTheWindow() {
        XCTAssertEqual(decide("https://jogyo.example.com/"), .allow)
        XCTAssertEqual(decide("https://jogyo.example.com/api/export/3?fmt=pdf"), .allow)
        XCTAssertEqual(decide("about:blank"), .allow)
        XCTAssertEqual(decide("blob:https://jogyo.example.com/1234"), .allow)
    }

    func testOtherOriginsOpenInTheBrowser() {
        XCTAssertEqual(decide("https://tukddak.com/legal/terms"), .openExternally)
        XCTAssertEqual(decide("http://jogyo.example.com/"), .openExternally, "방식이 다르면 다른 곳이다")
        XCTAssertEqual(decide("https://jogyo.example.com:8443/"), .openExternally)
        XCTAssertEqual(decide("https://evil-jogyo.example.com/"), .openExternally)
        XCTAssertEqual(decide("https://jogyo.example.com.evil.net/"), .openExternally)
        XCTAssertEqual(decide("mailto:teacher@example.com"), .openExternally)
        XCTAssertEqual(decide("file:///etc/passwd"), .cancel)
        XCTAssertEqual(decide("javascript:alert(1)"), .cancel)
    }

    func testLoginAndPaymentHostsPassThrough() {
        for url in ["https://kauth.kakao.com/oauth/authorize?x=1", "https://accounts.kakao.com/login", "https://nid.naver.com/oauth2.0/authorize",
                    "https://auth.tukddak.example/auth/v1/callback",
                    "https://pay.tosspayments.com/x", "https://tosspayments.com/", "https://pay.toss.im/x"] {
            XCTAssertEqual(decide(url), .allow, url)
        }
        XCTAssertEqual(decide("https://kakao.com/"), .openExternally)
        XCTAssertEqual(decide("https://notsupabase.co/"), .openExternally)
        // 뚝딱의 로그인 주소는 서버가 알려 준 그 한 곳만 지나간다. 남의 Supabase 프로젝트는 창 안에서 열지 않는다
        XCTAssertEqual(decide("https://abcd.supabase.co/auth/v1/authorize"), .openExternally)
        XCTAssertEqual(NavigationPolicy(serverURL: URL(string: "https://jogyo.example.com")!, extraHosts: ["abcd.supabase.co"])
            .decide(url: URL(string: "https://abcd.supabase.co/auth/v1/authorize")!, isMainFrame: true), .allow)
        XCTAssertEqual(decide("https://faketoss.im/"), .openExternally)
        XCTAssertEqual(decide("https://www.naver.com/"), .openExternally)
    }

    func testGoogleLoginIsBlockedWithANotice() {
        XCTAssertEqual(decide("https://accounts.google.com/o/oauth2/v2/auth?client_id=x"), .blockGoogleLogin)
        XCTAssertEqual(PassThroughHosts.googleLoginNotice, "앱에서는 Google 로그인을 쓸 수 없어요. 카카오·네이버·이메일로 로그인해 주세요.")
        XCTAssertEqual(decide("https://www.google.com/search?q=x"), .openExternally)
    }

    func testOnlyTheServersOwnPageCanAskForTheSettingsWindow() {
        // 부탁한 쪽이 창 전체에 뜬 서버의 화면일 때만 듣는다. 그 안에 든 남의 틀(결제 위젯 등)이 창 전체를 그 주소로 보내도 듣지 않는다.
        let policy = NavigationPolicy(serverURL: URL(string: "https://assistant.example.com")!)
        XCTAssertTrue(policy.mayAskForSettings(fromMainFrame: true, scheme: "https", host: "assistant.example.com", port: 0))
        XCTAssertTrue(policy.mayAskForSettings(fromMainFrame: true, scheme: "https", host: "Assistant.Example.com", port: 443))
        XCTAssertFalse(policy.mayAskForSettings(fromMainFrame: false, scheme: "https", host: "assistant.example.com", port: 0))
        XCTAssertFalse(policy.mayAskForSettings(fromMainFrame: true, scheme: "https", host: "widget.tosspayments.com", port: 0))
        XCTAssertFalse(policy.mayAskForSettings(fromMainFrame: true, scheme: "http", host: "assistant.example.com", port: 0))
        let local = NavigationPolicy(serverURL: URL(string: "http://localhost:8787")!)
        XCTAssertTrue(local.mayAskForSettings(fromMainFrame: true, scheme: "http", host: "localhost", port: 8787))
        XCTAssertFalse(local.mayAskForSettings(fromMainFrame: true, scheme: "http", host: "localhost", port: 9999))
    }

    func testThePageCanAskOnlyForTheSettingsWindow() {
        XCTAssertEqual(decide("tukddak-app://settings"), .openSettings)
        // 값을 실은 주소, 다른 일을 시키는 주소, 화면 안의 틀이 한 부탁은 듣지 않는다
        XCTAssertEqual(decide("tukddak-app://settings?folder=/Users"), .cancel)
        XCTAssertEqual(decide("tukddak-app://allow/Documents"), .cancel)
        XCTAssertEqual(decide("tukddak-app://settings", main: false), .cancel)
    }

    func testFramesInsideThePageAreLeftAlone() {
        XCTAssertEqual(decide("https://widget.example.net/frame", main: false), .allow)
        XCTAssertEqual(decide("https://accounts.google.com/gsi/iframe", main: false), .allow)
        XCTAssertEqual(decide("file:///etc/passwd", main: false), .cancel)
    }

    func testLocalServer() {
        let local = NavigationPolicy(serverURL: URL(string: "http://localhost:8787")!)
        XCTAssertEqual(local.decide(url: URL(string: "http://localhost:8787/demo/pages/a")!, isMainFrame: true), .allow)
        XCTAssertEqual(local.decide(url: URL(string: "http://localhost:5173/")!, isMainFrame: true), .openExternally)
    }
}

final class DownloadNamingTests: XCTestCase {
    func testNamesAreCleaned() {
        XCTAssertEqual(DownloadNaming.sanitized("../../.ssh/authorized_keys"), "authorized_keys")
        XCTAssertEqual(DownloadNaming.sanitized("..\\..\\evil.pdf"), "evil.pdf")
        XCTAssertEqual(DownloadNaming.sanitized(".hidden"), "hidden")
        XCTAssertEqual(DownloadNaming.sanitized("  "), "받은 파일")
        XCTAssertEqual(DownloadNaming.sanitized("3과 변형문제.hwpx"), "3과 변형문제.hwpx")
    }

    func testExistingNamesGetANumber() {
        let folder = URL(fileURLWithPath: "/Users/t/Downloads")
        let taken: Set<String> = ["/Users/t/Downloads/시험지.pdf", "/Users/t/Downloads/시험지 (2).pdf", "/Users/t/Downloads/README"]
        let exists: (URL) -> Bool = { taken.contains($0.path) }
        XCTAssertEqual(DownloadNaming.destination(in: folder, suggested: "새 파일.pdf", exists: exists).lastPathComponent, "새 파일.pdf")
        XCTAssertEqual(DownloadNaming.destination(in: folder, suggested: "시험지.pdf", exists: exists).lastPathComponent, "시험지 (3).pdf")
        XCTAssertEqual(DownloadNaming.destination(in: folder, suggested: "README", exists: exists).lastPathComponent, "README (2)")
    }
}

final class ActivityLogTests: XCTestCase {
    func testKeepsTheLast200NewestFirst() {
        let log = ActivityLog(fileURL: nil)
        for i in 1...230 { log.append(ActivityEntry(op: "files.search", detail: "찾기 \(i)", ok: true)) }
        let recent = log.recent()
        XCTAssertEqual(recent.count, 200)
        XCTAssertEqual(recent.first?.detail, "찾기 230")
        XCTAssertEqual(recent.last?.detail, "찾기 31")
    }

    func testPersistsAcrossLaunches() throws {
        let dir = FileManager.default.temporaryDirectory.appendingPathComponent("tukddak-activity-\(UUID().uuidString)")
        defer { try? FileManager.default.removeItem(at: dir) }
        let url = dir.appendingPathComponent("sub/activity.json")
        let log = ActivityLog(fileURL: url)
        log.append(ActivityEntry(op: "files.read", detail: "3과 본문.pdf", ok: true))
        log.append(ActivityEntry(op: "notes.read", detail: "메모", ok: false, errorCode: "locked"))
        let again = ActivityLog(fileURL: url).recent()
        XCTAssertEqual(again.map(\.detail), ["메모", "3과 본문.pdf"])
        XCTAssertEqual(again[0].errorCode, "locked")
        XCTAssertEqual(again[1].opLabel, "파일 읽기")
        XCTAssertEqual(ActivityEntry(op: "shell.run", detail: "", ok: false).opLabel, "모르는 일")
    }

    func testDetailIsOneShortLine() {
        let log = ActivityLog(fileURL: nil)
        log.append(ActivityEntry(op: "files.search", detail: "첫 줄\n둘째 줄 " + String(repeating: "가", count: 500), ok: true))
        let detail = log.recent()[0].detail
        XCTAssertFalse(detail.contains("\n"))
        XCTAssertLessThanOrEqual(detail.count, 121)
    }

    func testRouterNeverPutsContentsInTheDetail() {
        let tree = TempTree()
        tree.file("Docs/비밀.txt", "이 내용은 기록에 남으면 안 된다")
        let settings = makeSettings()
        settings.allowedFolders = [tree.path("Docs")]
        settings.notesEnabled = true
        let runner = FakeScriptRunner()
        runner.reply = .success(["OK", "p1", "메모 제목", "폴더", "2026-12-11-0", "<div>메모의 본문은 기록에 남으면 안 된다</div>"].joined(separator: NotesScript.fieldSeparator))
        let router = OperationRouter(settings: settings, notes: NotesService(runner: runner), contentSearch: nil, folderLabeler: { _ in "문서" })
        let file = router.handle(DeviceRequest(id: "1", opName: "files.read", args: ["path": "문서/비밀.txt"]))
        XCTAssertEqual(file.detail, "비밀.txt")
        let note = router.handle(DeviceRequest(id: "2", opName: "notes.read", args: ["id": "p1"]))
        XCTAssertEqual(note.detail, "메모 제목")
        if case .result(let json) = note.outcome { XCTAssertEqual(json["text"], "메모의 본문은 기록에 남으면 안 된다") } else { XCTFail("메모를 읽지 못했다") }
    }
}

final class DeviceIdentityTests: XCTestCase {
    func testIdentityIsCreatedOnceAndReused() {
        let settings = makeSettings()
        let keys = InMemoryKeyStore()
        let first = DeviceIdentityStore(settings: settings, keyStore: keys).load()
        XCTAssertTrue(first.created)
        XCTAssertFalse(first.ephemeral)
        XCTAssertNotNil(UUID(uuidString: first.identity.deviceId))
        XCTAssertGreaterThanOrEqual(first.identity.key.count, 40)
        XCTAssertNil(first.identity.key.rangeOfCharacter(from: CharacterSet(charactersIn: "+/= ")))
        XCTAssertNil(settings.defaults.string(forKey: "deviceKey"), "열쇠는 설정에 두지 않는다")
        XCTAssertFalse(settings.defaults.dictionaryRepresentation().values.contains { ($0 as? String) == first.identity.key })

        let second = DeviceIdentityStore(settings: settings, keyStore: keys).load()
        XCTAssertFalse(second.created)
        XCTAssertEqual(second.identity, first.identity)
    }

    func testLostKeyMeansANewIdentity() {
        let settings = makeSettings()
        let first = DeviceIdentityStore(settings: settings, keyStore: InMemoryKeyStore()).load()
        // 키체인에서 열쇠를 읽지 못하게 됐다(다시 빌드해 서명이 바뀐 경우)
        let second = DeviceIdentityStore(settings: settings, keyStore: InMemoryKeyStore()).load()
        XCTAssertTrue(second.created)
        XCTAssertNotEqual(second.identity.deviceId, first.identity.deviceId)
        XCTAssertNotEqual(second.identity.key, first.identity.key)
        XCTAssertEqual(settings.deviceId, second.identity.deviceId)
    }
}

final class SettingsTests: XCTestCase {
    func testDefaults() {
        let s = makeSettings()
        XCTAssertEqual(s.serverURL.absoluteString, "http://localhost:8787")
        XCTAssertEqual(s.allowedFolders, [])
        XCTAssertFalse(s.notesEnabled)
        XCTAssertFalse(s.calendarEnabled)
        XCTAssertFalse(s.paused)
    }

    func testValuesWrittenByDefaultsCommandAreRead() {
        let s = makeSettings()
        s.defaults.set("https://jogyo.example.com/", forKey: "serverURL")
        s.defaults.set(["/Users/t/Documents", "relative/path", 3], forKey: "allowedFolders")
        s.defaults.set(true, forKey: "notesEnabled")
        s.defaults.set(true, forKey: "calendarEnabled")
        XCTAssertEqual(s.serverURL.absoluteString, "https://jogyo.example.com")
        XCTAssertEqual(s.allowedFolders, ["/Users/t/Documents"])
        XCTAssertTrue(s.notesEnabled)
        XCTAssertTrue(s.calendarEnabled)
        s.defaults.set("ftp://x", forKey: "serverURL")
        XCTAssertEqual(s.serverURL, AppSettings.defaultServerURL)
    }

    func testCapabilitiesFollowTheSettings() {
        let tree = TempTree()
        tree.dir("Docs")
        tree.dir("Downloads")
        let s = makeSettings()
        let calendar = FakeCalendarBackend()
        let router = OperationRouter(settings: s, calendar: CalendarService(backend: calendar), contentSearch: nil,
                                     folderLabeler: { ($0 as NSString).lastPathComponent == "Docs" ? "문서" : "다운로드" })
        XCTAssertEqual(router.capabilities(), DeviceCapabilities(folders: [], notes: false, calendar: false))
        s.allowedFolders = [tree.path("Docs"), tree.path("Downloads"), tree.path("없는 폴더")]
        s.notesEnabled = true
        s.calendarEnabled = true
        XCTAssertEqual(router.capabilities(), DeviceCapabilities(folders: ["문서", "다운로드"], notes: true, calendar: true))
        calendar.auth = .denied
        XCTAssertFalse(router.capabilities().calendar)
    }
}
