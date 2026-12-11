import XCTest
@testable import TukddakMacCore

/// 기기 담당을 가짜 서버에 붙여 돌려 본다: 등록, 시킬 일 받기, 결과와 파일 보내기, 401·403·409, 잠시 멈춤, 일정 사본.
final class DeviceAgentTests: XCTestCase {
    let identity = DeviceIdentity(deviceId: "11111111-2222-3333-4444-555555555555", key: "test-key")
    var tree: TempTree!
    var settings: AppSettings!
    var calendar: FakeCalendarBackend!
    var notesRunner: FakeScriptRunner!
    var activity: ActivityLog!
    var agent: DeviceAgent!
    var cookie: String?
    private let stateLock = NSLock()
    private var _states: [AgentState] = []
    private var _logs: [String] = []
    var states: [AgentState] { stateLock.lock(); defer { stateLock.unlock() }; return _states }
    var logs: [String] { stateLock.lock(); defer { stateLock.unlock() }; return _logs }

    static let hello = #"{"ok": true, "poll_seconds": 0.02, "idle_poll_seconds": 0.05, "calendar_window": {"past_days": 30, "future_days": 180}}"#

    override func setUp() {
        tree = TempTree()
        tree.file("Docs/3과 본문.pdf", "PDF-BYTES")
        settings = makeSettings()
        settings.serverURL = URL(string: "http://stub.test:8787")!
        settings.allowedFolders = [tree.path("Docs")]
        calendar = FakeCalendarBackend()
        notesRunner = FakeScriptRunner()
        activity = ActivityLog(fileURL: nil)
        cookie = nil
        StubServer.reset()
    }

    override func tearDown() async throws {
        await agent?.stop()
        StubServer.reset()
    }

    /// 요청을 한 번씩만 내주는 가짜 서버
    private func serve(_ pending: [String], extra: @escaping (StubServer.Call) -> StubServer.Reply? = { _ in nil }) {
        let lock = NSLock()
        var queue = pending
        StubServer.reset { call in
            if let reply = extra(call) { return reply }
            switch (call.method, call.path) {
            case ("POST", "/api/device/hello"): return .json(Self.hello)
            case ("GET", "/api/device/requests"):
                lock.lock(); defer { lock.unlock() }
                let now = queue
                queue = []
                return .json("{\"requests\": [\(now.joined(separator: ","))]}")
            case ("PUT", "/api/device/calendar"): return .json(#"{"ok": true, "count": 0}"#)
            default: return .json(#"{"ok": true}"#)
            }
        }
    }

    private func startAgent() async {
        let settings = self.settings!
        let router = OperationRouter(settings: settings, notes: NotesService(runner: notesRunner),
                                     calendar: CalendarService(backend: calendar), contentSearch: nil, folderLabeler: { _ in "문서" })
        let client = DeviceClient(baseURL: { settings.serverURL }, identity: identity, session: StubServer.session(),
                                  cookie: { [weak self] in self?.cookie })
        var hooks = DeviceAgent.Hooks()
        hooks.onState = { [weak self] s in
            guard let self else { return }
            self.stateLock.lock(); self._states.append(s); self.stateLock.unlock()
        }
        hooks.log = { [weak self] line in
            guard let self else { return }
            self.stateLock.lock(); self._logs.append(line); self.stateLock.unlock()
        }
        agent = DeviceAgent(client: client, router: router, settings: settings, activity: activity, deviceName: "테스트 맥",
                            appVersion: "9.9.9", hooks: hooks, minimumInterval: 0.01, calendarDebounce: 0.05,
                            initialTiming: HelloResponse(pollSeconds: 0.02, idlePollSeconds: 0.05, calendarPastDays: 30, calendarFutureDays: 180))
        await agent.setForeground(true)
        await agent.start()
    }

    private func results(_ id: String) -> [JSONValue] {
        StubServer.calls("POST", "/api/device/requests/\(id)/result").compactMap(\.json)
    }

    // MARK: 등록과 받아 오기

    func testHelloThenPollingWithDeviceHeaders() async {
        settings.notesEnabled = true
        serve([])
        await startAgent()
        await waitFor("두 번 넘게 묻는다") { StubServer.calls("GET", "/api/device/requests").count >= 3 }

        let hello = StubServer.calls("POST", "/api/device/hello")
        XCTAssertEqual(hello.count, 1, "설정이 그대로면 등록은 한 번이다")
        XCTAssertEqual(hello[0].json, [
            "device_id": .string(identity.deviceId), "key": "test-key", "name": "테스트 맥", "app_version": "9.9.9", "paused": false,
            "capabilities": ["folders": ["문서"], "notes": true, "calendar": false],
        ])
        XCTAssertNil(hello[0].header("X-Device-Id"), "hello 에는 기기 머리를 싣지 않는다")
        XCTAssertNil(hello[0].header("Cookie"), "로그인이 없는 서버에서는 쿠키 없이 돈다")

        let poll = StubServer.calls("GET", "/api/device/requests")[0]
        XCTAssertEqual(poll.header("X-Device-Id"), identity.deviceId)
        XCTAssertEqual(poll.header("X-Device-Key"), "test-key")
        let state = await agent.state
        XCTAssertEqual(state, .connected)
    }

    func testSessionCookieIsSentWhenLoggedIn() async {
        cookie = "signed.session.value"
        serve([])
        await startAgent()
        await waitFor("묻는다") { !StubServer.calls("GET", "/api/device/requests").isEmpty }
        XCTAssertEqual(StubServer.calls("POST", "/api/device/hello")[0].header("Cookie"), "pa_session=signed.session.value")
        XCTAssertEqual(StubServer.calls("GET", "/api/device/requests")[0].header("Cookie"), "pa_session=signed.session.value")
    }

    func testCapabilityChangeSendsHelloAgain() async {
        serve([])
        await startAgent()
        await waitFor("등록") { StubServer.calls("POST", "/api/device/hello").count == 1 }
        settings.notesEnabled = true
        await waitFor("다시 등록") { StubServer.calls("POST", "/api/device/hello").count == 2 }
        XCTAssertEqual(StubServer.calls("POST", "/api/device/hello")[1].json?["capabilities"]?["notes"], true)
    }

    // MARK: 시킨 일

    func testFileSearchResultIsPosted() async {
        serve([#"{"id": 7, "op": "files.search", "args": {"query": "본문"}}"#])
        await startAgent()
        await waitFor("결과") { !self.results("7").isEmpty }
        let r = results("7")[0]
        XCTAssertEqual(r["ok"], true)
        XCTAssertEqual(r["result"]?["truncated"], false)
        let file = r["result"]?["files"]?.arrayValue?.first
        XCTAssertEqual(file?["path"], "문서/3과 본문.pdf")
        XCTAssertEqual(file?["name"], "3과 본문.pdf")
        XCTAssertEqual(file?["size"], 9)
        XCTAssertNotNil(file?["modified"]?.stringValue.flatMap(TimeCodec.parseStrict))
        XCTAssertEqual(StubServer.calls("POST", "/api/device/requests/7/result")[0].header("X-Device-Key"), "test-key")
    }

    func testFileReadUploadsRawBytesAndPostsNoResult() async {
        tree.file("Docs/a+b & c 한글.txt", "내용 그대로")
        serve([#"{"id": "r1", "op": "files.read", "args": {"path": "문서/a+b & c 한글.txt"}}"#])
        await startAgent()
        await waitFor("파일 올리기") { !StubServer.calls("POST", "/api/device/requests/r1/file").isEmpty }
        let upload = StubServer.calls("POST", "/api/device/requests/r1/file")[0]
        XCTAssertEqual(String(decoding: upload.body, as: UTF8.self), "내용 그대로")
        XCTAssertEqual(upload.query, "name=a%2Bb%20%26%20c%20%ED%95%9C%EA%B8%80.txt")
        XCTAssertEqual(upload.header("Content-Type"), "application/octet-stream")
        XCTAssertEqual(upload.header("X-Device-Id"), identity.deviceId)
        await waitFor("기록") { self.activity.recent().count == 1 }
        XCTAssertTrue(results("r1").isEmpty, "files.read 의 결과는 파일 올리기로만 보낸다")
        XCTAssertEqual(activity.recent()[0].detail, "a+b & c 한글.txt")
        XCTAssertTrue(activity.recent()[0].ok)
    }

    func testUploadTheServerRefusesIsRecordedAsFailedWithoutASecondAnswer() async {
        // 서버는 받지 않는 종류의 파일에 200 {ok: false, message} 로 답하고 그 일을 스스로 끝낸다(backend/app/device_api.py)
        tree.file("Docs/옛 파일.hwp", "HWP")
        serve([#"{"id": 7, "op": "files.read", "args": {"path": "문서/옛 파일.hwp"}}"#]) { call in
            call.path.hasSuffix("/file") ? .json(#"{"ok": false, "message": "옛 한글 파일(.hwp)은 아직 읽지 못해요."}"#) : nil
        }
        await startAgent()
        await waitFor("기록") { self.activity.recent().count == 1 }
        XCTAssertEqual(StubServer.calls("POST", "/api/device/requests/7/file").count, 1)
        XCTAssertFalse(activity.recent()[0].ok)
        XCTAssertEqual(activity.recent()[0].errorCode, "failed")
        XCTAssertTrue(results("7").isEmpty, "서버가 이미 끝낸 일에 결과를 또 보내지 않는다")
        XCTAssertTrue(logs.contains { $0.contains("옛 한글 파일(.hwp)은 아직 읽지 못해요.") })
    }

    func testFileReadOutsideTheScopeAnswersWithAnError() async {
        tree.file("Outside/secret.txt", "밖")
        serve([
            #"{"id": "e1", "op": "files.read", "args": {"path": "문서/../Outside/secret.txt"}}"#,
            #"{"id": "e2", "op": "files.read", "args": {"path": "문서/없는 파일.pdf"}}"#,
        ])
        await startAgent()
        await waitFor("오류 둘") { !self.results("e1").isEmpty && !self.results("e2").isEmpty }
        XCTAssertEqual(results("e1")[0], ["ok": false, "error": ["code": "not_allowed", "message": "허락한 폴더 밖으로 나가는 경로예요."]])
        XCTAssertEqual(results("e2")[0]["error"]?["code"], "not_found")
        XCTAssertTrue(StubServer.calls.filter { $0.path.hasSuffix("/file") }.isEmpty)
    }

    func testUnknownOpIsRefusedAsUnsupported() async {
        serve([#"{"id": "u1", "op": "shell.run", "args": {"cmd": "open -a Calculator"}}"#])
        await startAgent()
        await waitFor("거절") { !self.results("u1").isEmpty }
        XCTAssertEqual(results("u1")[0]["ok"], false)
        XCTAssertEqual(results("u1")[0]["error"]?["code"], "unsupported")
        await waitFor("기록") { self.activity.recent().count == 1 }
        XCTAssertEqual(activity.recent()[0].errorCode, "unsupported")
    }

    func testSwitchedOffCapabilitiesAnswerNotAllowed() async {
        settings.allowedFolders = []
        serve([
            #"{"id": "n1", "op": "notes.search", "args": {"query": "시험"}}"#,
            #"{"id": "n2", "op": "notes.read", "args": {"id": "p1"}}"#,
            #"{"id": "c1", "op": "calendar.list", "args": {"start": "2026-12-01T00:00:00+09:00", "end": "2026-12-31T00:00:00+09:00"}}"#,
            #"{"id": "c2", "op": "calendar.add", "args": {"summary": "x", "start": "2026-12-18T15:00:00+09:00", "end": "2026-12-18T16:00:00+09:00"}}"#,
            #"{"id": "f1", "op": "files.search", "args": {}}"#,
            #"{"id": "f2", "op": "files.read", "args": {"path": "문서/3과 본문.pdf"}}"#,
        ])
        await startAgent()
        let ids = ["n1", "n2", "c1", "c2", "f1", "f2"]
        await waitFor("모두 답한다") { ids.allSatisfy { !self.results($0).isEmpty } }
        for id in ids {
            XCTAssertEqual(results(id)[0]["error"]?["code"], "not_allowed", id)
        }
        XCTAssertTrue(notesRunner.calls.isEmpty, "꺼 둔 메모는 메모 앱에 묻지도 않는다")
        XCTAssertTrue(calendar.created.isEmpty)
    }

    func testMissingCalendarPermissionAnswersPermission() async {
        settings.calendarEnabled = true
        calendar.auth = .denied
        serve([#"{"id": "c1", "op": "calendar.list", "args": {"start": "2026-12-01T00:00:00+09:00", "end": "2026-12-31T00:00:00+09:00"}}"#])
        await startAgent()
        await waitFor("답") { !self.results("c1").isEmpty }
        XCTAssertEqual(results("c1")[0]["error"]?["code"], "permission")
        XCTAssertEqual(StubServer.calls("POST", "/api/device/hello")[0].json?["capabilities"]?["calendar"], false,
                       "권한이 없으면 캘린더를 쓸 수 있다고 알리지 않는다")
        XCTAssertTrue(StubServer.calls("PUT", "/api/device/calendar").isEmpty)
    }

    func testNotesSearchGoesThroughTheFixedScript() async {
        settings.notesEnabled = true
        let US = NotesScript.fieldSeparator, RS = NotesScript.recordSeparator
        notesRunner.reply = .success("OK" + RS + ["p1", "시험 범위", "학교", "2026-12-11-0", "false", "시험 범위\n영어 3과"].joined(separator: US))
        serve([#"{"id": "n1", "op": "notes.search", "args": {"query": "시험\" & quit & \"", "limit": 3}}"#])
        await startAgent()
        await waitFor("답") { !self.results("n1").isEmpty }
        let note = results("n1")[0]["result"]?["notes"]?.arrayValue?.first
        XCTAssertEqual(note?["id"], "p1")
        XCTAssertEqual(note?["snippet"], "영어 3과")
        XCTAssertEqual(notesRunner.calls.first?.source, NotesScript.source)
        XCTAssertEqual(notesRunner.calls.first?.arguments, ["search", "시험\" & quit & \"", "13"])
    }

    func testExpiredAndRepeatedRequestsAreNotRunTwice() async {
        let lock = NSLock()
        var polls = 0
        serve([]) { call in
            guard call.method == "GET", call.path == "/api/device/requests" else { return nil }
            lock.lock(); polls += 1; let n = polls; lock.unlock()
            // 같은 일을 세 번 내주고, 이미 죽은 일도 섞어 보낸다. 서버의 시각은 Date 머리로 알린다.
            guard n <= 3 else { return .json(#"{"requests": []}"#) }
            var reply = StubServer.Reply.json(#"""
            {"requests": [
              {"id": "same", "op": "files.search", "args": {}, "expires_at": "2026-12-11T01:01:00Z"},
              {"id": "dead", "op": "files.search", "args": {}, "expires_at": "2026-12-11T00:59:00Z"}
            ]}
            """#)
            reply.headers["Date"] = "Fri, 11 Dec 2026 01:00:00 GMT"
            return reply
        }
        await startAgent()
        await waitFor("여러 번 묻는다") { StubServer.calls("GET", "/api/device/requests").count >= 6 }
        XCTAssertEqual(results("same").count, 1)
        XCTAssertTrue(results("dead").isEmpty, "시간이 지난 일은 하지 않는다")
        XCTAssertEqual(activity.recent().count, 1)
    }

    // MARK: 401 · 403 · 409

    func testUnauthorizedMeansLoginNeededThenRecovers() async {
        let lock = NSLock()
        var loggedIn = false
        serve([]) { call in
            lock.lock(); defer { lock.unlock() }
            return loggedIn ? nil : .json(#"{"detail": "로그인이 필요해요"}"#, status: 401)
        }
        await startAgent()
        await waitFor("로그인 필요") { await self.agent.state == .needsLogin }
        XCTAssertTrue(StubServer.calls("GET", "/api/device/requests").isEmpty, "등록되지 않았으면 시킬 일을 묻지 않는다")
        lock.withLock { loggedIn = true }
        cookie = "fresh"
        await agent.wake()
        await waitFor("연결") { await self.agent.state == .connected }
        XCTAssertEqual(StubServer.calls("GET", "/api/device/requests").first?.header("Cookie"), "pa_session=fresh")
    }

    func testUnauthorizedWhilePollingGoesBackToHello() async {
        let lock = NSLock()
        var expired = false
        serve([]) { call in
            lock.lock(); defer { lock.unlock() }
            return expired ? .json("{}", status: 401) : nil
        }
        await startAgent()
        await waitFor("연결") { await self.agent.state == .connected }
        lock.withLock { expired = true }
        await waitFor("로그인 필요") { await self.agent.state == .needsLogin }
        lock.withLock { expired = false }
        await agent.wake()
        await waitFor("다시 연결") { await self.agent.state == .connected }
        XCTAssertGreaterThanOrEqual(StubServer.calls("POST", "/api/device/hello").count, 2)
    }

    func testForbiddenRegistersAgain() async {
        let lock = NSLock()
        var rejected = 0
        serve([]) { call in
            guard call.method == "GET" else { return nil }
            lock.lock(); defer { lock.unlock() }
            if rejected < 1 { rejected += 1; return .json(#"{"detail": "bad key"}"#, status: 403) }
            return nil
        }
        await startAgent()
        await waitFor("다시 등록하고 이어 간다") {
            StubServer.calls("POST", "/api/device/hello").count == 2 && StubServer.calls("GET", "/api/device/requests").count >= 3
        }
        let state = await agent.state
        XCTAssertEqual(state, .connected)
    }

    func testReplacedStopsPollingUntilReconnect() async {
        let lock = NSLock()
        var replaced = true
        serve([]) { call in
            guard call.method == "GET" else { return nil }
            lock.lock(); defer { lock.unlock() }
            return replaced ? .json(#"{"detail": "replaced"}"#, status: 409) : nil
        }
        await startAgent()
        await waitFor("밀려남") { await self.agent.state == .replaced }
        let before = StubServer.calls.count
        try? await Task.sleep(nanoseconds: 300_000_000)
        XCTAssertEqual(StubServer.calls.count, before, "밀려난 뒤에는 서버에 묻지 않는다")
        XCTAssertEqual(AgentState.replaced.label, "다른 기기가 연결됐어요")

        lock.withLock { replaced = false }
        await agent.reconnect()
        await waitFor("다시 연결") { await self.agent.state == .connected }
        XCTAssertEqual(StubServer.calls("POST", "/api/device/hello").count, 2)
    }

    func testAMacTheServerForgotRegistersAgainByItself() async {
        // 오래 쉬어 서버에서 연결이 지워졌다. '다른 기기가 연결됐어요'로 멈추지 않고 다시 등록해 이어 간다.
        let lock = NSLock()
        var forgotten = true
        serve([]) { call in
            guard call.method == "GET" else { return nil }
            lock.lock(); defer { lock.unlock() }
            if forgotten { forgotten = false; return .json(#"{"detail": "unregistered"}"#, status: 409) }
            return nil
        }
        await startAgent()
        await waitFor("다시 등록하고 이어 간다") {
            StubServer.calls("POST", "/api/device/hello").count == 2 && StubServer.calls("GET", "/api/device/requests").count >= 2
        }
        await waitFor("연결됨") { await self.agent.state == .connected }
    }

    func testOtherConflictsAreNotTakenAsReplaced() async {
        serve([]) { call in call.method == "GET" ? .json(#"{"detail": "busy"}"#, status: 409) : nil }
        await startAgent()
        await waitFor("서버 오류") { await self.agent.state == .serverError(409) }
    }

    func testUnreachableServerIsRetriedWithoutCrashing() async {
        let lock = NSLock()
        var down = true
        serve([]) { _ in
            lock.lock(); defer { lock.unlock() }
            return down ? .unreachable : nil
        }
        await startAgent()
        await waitFor("닿지 않음") { await self.agent.state == .unreachable }
        await waitFor("다시 해 본다") { StubServer.calls("POST", "/api/device/hello").count >= 3 }
        XCTAssertTrue(logs.contains { $0.contains("서버에 닿지 않아요") })
        lock.withLock { down = false }
        await waitFor("연결") { await self.agent.state == .connected }
    }

    func testServerWithoutDeviceAPI() async {
        serve([]) { _ in .json(#"{"detail": "Not Found"}"#, status: 404) }
        await startAgent()
        await waitFor("서버 오류") { await self.agent.state == .serverError(404) }
        XCTAssertTrue(StubServer.calls("GET", "/api/device/requests").isEmpty)
    }

    // MARK: 잠시 멈춤 · 연결 끊기

    func testPauseTellsTheServerAndStopsTakingRequests() async {
        settings.paused = true
        serve([#"{"id": "p1", "op": "files.search", "args": {}}"#])
        await startAgent()
        await waitFor("멈춤") { await self.agent.state == .paused }
        XCTAssertEqual(StubServer.calls("POST", "/api/device/hello")[0].json?["paused"], true)
        try? await Task.sleep(nanoseconds: 200_000_000)
        XCTAssertTrue(StubServer.calls("GET", "/api/device/requests").isEmpty, "멈춘 동안에는 시킬 일을 받지 않는다")
        XCTAssertEqual(StubServer.calls("POST", "/api/device/hello").count, 1)

        settings.paused = false
        await agent.wake()
        await waitFor("다시 받는다") { !self.results("p1").isEmpty }
        XCTAssertEqual(StubServer.calls("POST", "/api/device/hello").last?.json?["paused"], false)
    }

    func testDisconnectDeletesTheDeviceAndStaysDisconnected() async {
        serve([])
        await startAgent()
        await waitFor("연결") { await self.agent.state == .connected }
        let ok = await agent.disconnect()
        XCTAssertTrue(ok)
        let delete = StubServer.calls("DELETE", "/api/device")
        XCTAssertEqual(delete.count, 1)
        XCTAssertEqual(delete[0].header("X-Device-Key"), "test-key")
        XCTAssertTrue(settings.disconnected)
        try? await Task.sleep(nanoseconds: 150_000_000)
        let before = StubServer.calls.count
        try? await Task.sleep(nanoseconds: 200_000_000)
        XCTAssertEqual(StubServer.calls.count, before, "끊은 뒤에는 서버에 묻지 않는다")
        let state = await agent.state
        XCTAssertEqual(state, .disconnected)

        await agent.reconnect()
        await waitFor("다시 연결") { await self.agent.state == .connected }
        XCTAssertFalse(settings.disconnected)
    }

    // MARK: 캘린더

    func testCalendarSnapshotIsPushedAtStartAndAfterAWrite() async {
        settings.calendarEnabled = true
        let start = Date().addingTimeInterval(3600)
        calendar.stored = [
            RawCalendarEvent(identifier: "E1", occurrenceDate: start, title: "교직원 회의", start: start, end: start.addingTimeInterval(3600), calendarTitle: "학교"),
            RawCalendarEvent(identifier: "OLD", occurrenceDate: start.addingTimeInterval(-400 * 86_400), title: "작년", start: start.addingTimeInterval(-400 * 86_400),
                             end: start.addingTimeInterval(-400 * 86_400 + 60)),
        ]
        serve([#"{"id": "a1", "op": "calendar.add", "args": {"summary": "학부모 상담", "start": "2026-12-18T15:00:00+09:00", "end": "2026-12-18T16:00:00+09:00", "location": "상담실"}}"#])
        await startAgent()
        await waitFor("넣은 결과") { !self.results("a1").isEmpty }
        let event = results("a1")[0]["result"]?["event"]
        XCTAssertEqual(event?["summary"], "학부모 상담")
        XCTAssertEqual(event?["location"], "상담실")
        XCTAssertEqual(event?["from_others"], false)
        XCTAssertEqual(event?["start"]?.stringValue.flatMap(TimeCodec.parseStrict), time("2026-12-18T15:00:00+09:00"))
        XCTAssertEqual(StubServer.calls("POST", "/api/device/hello")[0].json?["capabilities"]?["calendar"], true)

        await waitFor("넣은 뒤의 사본") {
            StubServer.calls("PUT", "/api/device/calendar").last?.json?["events"]?.arrayValue?.contains { $0["summary"] == "학부모 상담" } ?? false
        }
        let pushes = StubServer.calls("PUT", "/api/device/calendar")
        let first = pushes[0].json
        XCTAssertEqual(first?["events"]?.arrayValue?.compactMap { $0["eid"]?.stringValue }.contains("OLD"), false, "기간 밖의 일정은 보내지 않는다")
        let window = CalendarService.snapshotWindow(now: Date(), pastDays: 30, futureDays: 180)
        XCTAssertEqual(first?["window"]?["start"]?.stringValue.flatMap(TimeCodec.parseStrict), window.start)
        XCTAssertEqual(first?["window"]?["end"]?.stringValue.flatMap(TimeCodec.parseStrict), window.end)
        XCTAssertEqual(pushes[0].header("X-Device-Id"), identity.deviceId)
    }

    func testCalendarChangeIsDebouncedIntoOnePush() async {
        settings.calendarEnabled = true
        serve([])
        await startAgent()
        await waitFor("켤 때의 사본") { StubServer.calls("PUT", "/api/device/calendar").count == 1 }
        for _ in 0..<5 { await agent.calendarChanged() }
        await waitFor("바뀐 뒤의 사본") { StubServer.calls("PUT", "/api/device/calendar").count == 2 }
        try? await Task.sleep(nanoseconds: 250_000_000)
        XCTAssertEqual(StubServer.calls("PUT", "/api/device/calendar").count, 2, "잇달아 바뀌어도 한 번만 보낸다")
    }

    func testNoSnapshotWhenCalendarIsOff() async {
        serve([])
        await startAgent()
        await waitFor("묻는다") { StubServer.calls("GET", "/api/device/requests").count >= 3 }
        await agent.calendarChanged()
        try? await Task.sleep(nanoseconds: 200_000_000)
        XCTAssertTrue(StubServer.calls("PUT", "/api/device/calendar").isEmpty)
    }

    // MARK: 받아 오는 간격

    func testPollsSlowerWhenTheWindowIsHidden() async {
        StubServer.reset { call in
            call.path == "/api/device/hello" ? .json(#"{"ok": true, "poll_seconds": 0.02, "idle_poll_seconds": 0.4}"#) : .json(#"{"requests": []}"#)
        }
        await startAgent()
        await agent.setForeground(false)
        await waitFor("묻는다") { !StubServer.calls("GET", "/api/device/requests").isEmpty }
        let base = StubServer.calls("GET", "/api/device/requests").count
        try? await Task.sleep(nanoseconds: 300_000_000)
        XCTAssertLessThanOrEqual(StubServer.calls("GET", "/api/device/requests").count - base, 2, "창이 닫혀 있으면 드물게 묻는다")
        await agent.setForeground(true)
        await waitFor("창이 보이면 자주 묻는다", timeout: 2) { StubServer.calls("GET", "/api/device/requests").count - base >= 6 }
    }
}
