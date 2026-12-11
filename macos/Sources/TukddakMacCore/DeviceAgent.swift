import Foundation

/// 기기 담당의 지금 상태. 메뉴 막대에 이 글이 보인다.
public enum AgentState: Equatable, Sendable {
    case starting
    case connected
    case needsLogin
    case unreachable
    /// 서버가 닿기는 하는데 기기 주소가 답하지 못한다(예: 아직 맥 연결이 없는 서버의 404)
    case serverError(Int)
    case paused
    /// 다른 기기가 등록돼 이 맥이 밀려났다
    case replaced
    /// 선생님이 연결을 끊었다
    case disconnected

    public var label: String {
        switch self {
        case .starting: return "연결하는 중이에요"
        case .connected: return "연결됨"
        case .needsLogin: return "로그인 필요"
        case .unreachable: return "서버에 닿지 않음"
        case .serverError(let code): return code == 404 ? "서버가 아직 맥 연결을 받지 않아요" : "서버가 답하지 못했어요 (\(code))"
        case .paused: return "잠시 멈춤"
        case .replaced: return "다른 기기가 연결됐어요"
        case .disconnected: return "연결을 끊었어요"
        }
    }
}

/// 서버의 `/api/device/*` 와 이야기하는 부분. 창의 웹 화면과는 따로 돈다.
///
/// 등록(`hello`) → 시킬 일 받아 오기(창이 보이면 2초, 아니면 15초마다) → 맥에서 하기 → 결과 보내기.
/// 묻는 것이 곧 "켜져 있다"는 신호라서, 오래 걸리는 일을 하는 동안에도 묻기는 멈추지 않는다.
public actor DeviceAgent {
    public struct Hooks: Sendable {
        /// 상태가 바뀌면 불린다
        public var onState: @Sendable (AgentState) -> Void = { _ in }
        /// 한 줄 기록(`--headless` 에서는 표준 출력으로 나간다)
        public var log: @Sendable (String) -> Void = { _ in }
        public init() {}
    }

    private let client: DeviceClient
    private let router: OperationRouter
    private let settings: AppSettings
    private let activity: ActivityLog
    private let deviceName: String
    private let appVersion: String
    private let hooks: Hooks

    /// 받아 오는 간격의 아래 한도(서버가 너무 작은 값을 줘도 이보다 자주 묻지 않는다). 테스트에서만 줄인다.
    private let minimumInterval: TimeInterval
    /// 캘린더가 바뀐 뒤 사본을 보내기까지 기다리는 시간
    private let calendarDebounce: TimeInterval

    public private(set) var state: AgentState = .starting
    private var timing = HelloResponse.defaults
    private var foreground = false
    private var loopTask: Task<Void, Never>?
    private var wakeCount = 0

    private var needsHello = true
    private var lastHello: HelloFingerprint?
    private var replaced = false
    private var failures = 0
    private var forbiddenStreak = 0
    private var handled: [String] = []
    private var handledSet: Set<String> = []
    private var calendarGeneration = 0
    private var lastSnapshotDay: Date?

    private struct HelloFingerprint: Equatable {
        let paused: Bool
        let capabilities: DeviceCapabilities
        let server: URL
    }

    public init(client: DeviceClient, router: OperationRouter, settings: AppSettings, activity: ActivityLog,
                deviceName: String, appVersion: String = AppInfo.version, hooks: Hooks = Hooks(),
                minimumInterval: TimeInterval = 0.5, calendarDebounce: TimeInterval = 2, initialTiming: HelloResponse = .defaults) {
        self.timing = initialTiming
        self.client = client
        self.router = router
        self.settings = settings
        self.activity = activity
        self.deviceName = deviceName
        self.appVersion = appVersion
        self.hooks = hooks
        self.minimumInterval = minimumInterval
        self.calendarDebounce = calendarDebounce
    }

    // MARK: 밖에서 부르는 것

    public func start() {
        guard loopTask == nil else { return }
        loopTask = Task { [weak self] in
            while !Task.isCancelled {
                guard let self else { return }
                let delay = await self.tick()
                await self.sleep(delay)
            }
        }
    }

    public func stop() {
        loopTask?.cancel()
        loopTask = nil
    }

    /// 기다리지 말고 바로 다시 보게 한다(설정이 바뀌었을 때, 로그인했을 때, 창을 열었을 때).
    public func wake() {
        wakeCount += 1
    }

    /// 창이 보이는지. 보이면 자주 묻는다.
    public func setForeground(_ visible: Bool) {
        guard foreground != visible else { return }
        foreground = visible
        wake()
    }

    /// 밀려났거나 끊은 뒤에 다시 등록한다.
    public func reconnect() {
        replaced = false
        settings.disconnected = false
        needsHello = true
        failures = 0
        wake()
    }

    /// 연결 끊기(`DELETE /api/device`). 서버가 일정 사본도 지운다. '다시 연결'을 누를 때까지 등록하지 않는다.
    public func disconnect() async -> Bool {
        do {
            try await client.disconnect()
        } catch DeviceHTTPError.status(404, _), DeviceHTTPError.forbidden, DeviceHTTPError.replaced {
            // 서버에 이미 이 기기가 없다. 끊긴 것으로 본다.
        } catch {
            hooks.log("연결을 끊지 못했어요: \(Self.describe(error))")
            return false
        }
        settings.disconnected = true
        lastHello = nil
        needsHello = true
        set(.disconnected)
        hooks.log("연결을 끊었어요")
        return true
    }

    /// 캘린더가 바뀌었다(`EKEventStoreChanged`). 잠깐 모았다가 사본을 다시 보낸다.
    public func calendarChanged() {
        scheduleCalendarPush(after: calendarDebounce)
    }

    // MARK: 한 바퀴

    /// 한 번 돌고, 다음까지 기다릴 시간을 준다.
    func tick() async -> TimeInterval {
        if settings.disconnected {
            set(.disconnected)
            return idleInterval
        }
        if replaced {
            set(.replaced)
            return idleInterval
        }
        let paused = settings.paused
        let fingerprint = HelloFingerprint(paused: paused, capabilities: router.capabilities(), server: settings.serverURL)
        if needsHello || fingerprint != lastHello {
            do {
                timing = try await client.hello(name: deviceName, appVersion: appVersion, paused: paused, capabilities: fingerprint.capabilities)
                lastHello = fingerprint
                needsHello = false
                failures = 0
                hooks.log("서버에 등록했어요 (폴더 \(fingerprint.capabilities.folders.count)개, 메모 \(fingerprint.capabilities.notes ? "켬" : "끔"), 캘린더 \(fingerprint.capabilities.calendar ? "켬" : "끔")\(paused ? ", 잠시 멈춤" : ""))")
                if !paused { scheduleCalendarPush(after: 0) }
            } catch {
                return failed(error, during: "등록")
            }
        }
        if paused {
            // 잠시 멈춤: 시킬 일을 받지 않는다(일정 사본도 보내지 않는다)
            set(.paused)
            return idleInterval
        }
        do {
            let fetched = try await client.fetchRequests()
            failures = 0
            forbiddenStreak = 0
            set(.connected)
            if fetched.batch.malformed > 0 {
                hooks.log("읽지 못한 일 \(fetched.batch.malformed)건을 버렸어요")
            }
            for request in fetched.batch.requests {
                dispatch(request, serverNow: fetched.serverDate ?? Date())
            }
            if let day = lastSnapshotDay, day != Calendar.current.startOfDay(for: Date()) {
                // 날이 바뀌면 보내는 기간도 하루 밀린다
                scheduleCalendarPush(after: 0)
            }
            return foreground ? pollInterval : idleInterval
        } catch {
            return failed(error, during: "시킬 일 받기")
        }
    }

    private var pollInterval: TimeInterval { max(minimumInterval, timing.pollSeconds) }
    private var idleInterval: TimeInterval { max(minimumInterval, timing.idlePollSeconds) }

    /// 실패를 상태로 옮기고, 다시 해 볼 때까지 기다릴 시간을 준다.
    private func failed(_ error: Error, during what: String) -> TimeInterval {
        switch error {
        case DeviceHTTPError.unauthorized:
            needsHello = true
            if state != .needsLogin { hooks.log("로그인이 필요해요. 창에서 로그인해 주세요.") }
            set(.needsLogin)
            return idleInterval
        case DeviceHTTPError.forbidden:
            // 열쇠가 맞지 않는다. 다시 등록해 본다(등록은 세션만으로 된다).
            needsHello = true
            forbiddenStreak += 1
            hooks.log("\(what): 서버가 이 기기의 열쇠를 받지 않았어요(403). 다시 등록해요.")
            return forbiddenStreak > 1 ? idleInterval : 0
        case DeviceHTTPError.replaced:
            markReplaced()
            return idleInterval
        case DeviceHTTPError.status(409, .some("unregistered")):
            // 서버에 이 맥의 연결이 없다(오래 쉬어 지워졌거나 계정을 비웠다). 다른 기기에 밀려난 것이 아니니 스스로 다시 등록한다.
            needsHello = true
            failures += 1
            hooks.log("\(what): 서버에 이 맥의 연결이 없어요. 다시 등록해요.")
            return failures > 1 ? idleInterval : 0
        case DeviceHTTPError.transport(let message):
            failures += 1
            hooks.log("\(what): 서버에 닿지 않아요 (\(message))")
            set(.unreachable)
            needsHello = true
            return backoff
        case DeviceHTTPError.status(let code, let detail):
            failures += 1
            hooks.log("\(what): 서버가 \(code) 로 답했어요\(detail.map { " (\($0))" } ?? "")")
            set(.serverError(code))
            needsHello = true
            return backoff
        default:
            failures += 1
            hooks.log("\(what): \(Self.describe(error))")
            set(.unreachable)
            return backoff
        }
    }

    /// 닿지 않을 때는 간격을 늘려 가며 다시 해 본다(창이 닫혔을 때의 간격까지).
    private var backoff: TimeInterval {
        min(idleInterval, pollInterval * pow(2, Double(min(failures, 6) - 1)))
    }

    private func markReplaced() {
        guard !replaced else { return }
        replaced = true
        hooks.log("다른 기기가 연결됐어요. 이 맥은 시킬 일을 받지 않아요.")
        set(.replaced)
    }

    private func set(_ new: AgentState) {
        guard state != new else { return }
        state = new
        hooks.onState(new)
    }

    private func sleep(_ seconds: TimeInterval) async {
        let started = wakeCount
        let deadline = Date().addingTimeInterval(seconds)
        let slice = min(0.2, max(0.005, seconds / 4))
        while Date() < deadline, wakeCount == started, !Task.isCancelled {
            try? await Task.sleep(nanoseconds: UInt64(slice * 1_000_000_000))
        }
    }

    // MARK: 시킨 일 하기

    private func dispatch(_ request: DeviceRequest, serverNow: Date) {
        guard !handledSet.contains(request.id) else { return }
        handledSet.insert(request.id)
        handled.append(request.id)
        if handled.count > 500 { handledSet.remove(handled.removeFirst()) }
        if request.isExpired(at: serverNow) {
            // 서버가 이미 죽은 것으로 본 일이다. 하지 않는다.
            hooks.log("[\(request.id)] \(request.opName): 시간이 지나 하지 않았어요")
            return
        }
        Task { await self.process(request) }
    }

    private func process(_ request: DeviceRequest) async {
        let router = self.router
        let done: HandledOp = await withCheckedContinuation { continuation in
            DispatchQueue.global(qos: .userInitiated).async {
                continuation.resume(returning: router.handle(request))
            }
        }
        var failure: DeviceError?
        do {
            switch done.outcome {
            case .result(let value):
                try await client.postResult(id: request.id, payload: ResultPayload.success(value))
            case .file(let name, let data):
                var answered = false      // 서버가 이미 그 일을 끝냈다(결과를 또 보내지 않는다)
                do {
                    let reply = try await client.uploadFile(id: request.id, name: name, data: data)
                    if !reply.accepted {
                        // 서버가 받지 않는 종류(옛 한글 파일 등)이거나 너무 크다. 서버가 그 일을 스스로 실패로 끝냈다.
                        failure = DeviceError(.failed, reply.message ?? "서버가 이 파일을 받지 않았어요.")
                        answered = true
                    }
                } catch DeviceHTTPError.tooLarge {
                    failure = DeviceError(.tooBig, "파일이 너무 커서 서버가 받지 않았어요.")
                } catch DeviceHTTPError.status(let code, let detail) where (400..<500).contains(code) && code != 404 && code != 409 && code != 410 {
                    failure = DeviceError(.failed, detail ?? "서버가 이 파일을 받지 않았어요.")
                }
                if let failure, !answered {
                    try await client.postResult(id: request.id, payload: ResultPayload.failure(failure))
                }
            case .failure(let error):
                failure = error
                try await client.postResult(id: request.id, payload: ResultPayload.failure(error))
            }
        } catch {
            noteSendFailure(error, request: request)
            failure = failure ?? DeviceError(.failed, "결과를 서버에 보내지 못했어요.")
        }
        activity.append(ActivityEntry(op: request.opName, detail: done.detail, ok: failure == nil, errorCode: failure?.code.rawValue))
        hooks.log("[\(request.id)] \(request.opName) \(done.detail.isEmpty ? "" : "\(ActivityLog.clip(done.detail)) ")→ \(failure.map { "\($0.code.rawValue): \($0.message)" } ?? "됨")")
        if failure == nil, request.op?.writesCalendar == true {
            scheduleCalendarPush(after: min(0.3, calendarDebounce))
        }
    }

    private func noteSendFailure(_ error: Error, request: DeviceRequest) {
        switch error {
        case DeviceHTTPError.replaced:
            markReplaced()
        case DeviceHTTPError.unauthorized, DeviceHTTPError.forbidden:
            needsHello = true
            wake()
        default:
            break
        }
        hooks.log("[\(request.id)] 결과를 보내지 못했어요: \(Self.describe(error))")
    }

    // MARK: 일정 사본

    private func scheduleCalendarPush(after delay: TimeInterval) {
        calendarGeneration += 1
        let generation = calendarGeneration
        Task {
            if delay > 0 { try? await Task.sleep(nanoseconds: UInt64(delay * 1_000_000_000)) }
            await self.pushCalendarIfCurrent(generation)
        }
    }

    private func pushCalendarIfCurrent(_ generation: Int) async {
        // 그사이 또 바뀌었으면 마지막 것만 보낸다
        guard generation == calendarGeneration else { return }
        await pushCalendarSnapshot()
    }

    /// 지난 30일부터 앞으로 180일까지(숫자는 서버가 정한다)의 일정을 서버에 보낸다.
    func pushCalendarSnapshot() async {
        guard !settings.paused, !settings.disconnected, !replaced, lastHello != nil,
              settings.calendarEnabled, let calendar = router.calendar, calendar.authorization() == .granted else { return }
        let now = Date()
        let window = CalendarService.snapshotWindow(now: now, pastDays: timing.calendarPastDays, futureDays: timing.calendarFutureDays)
        do {
            let events = try calendar.list(start: window.start, end: window.end).map { $0.contractJSON() }
            try await client.putCalendar(start: window.start, end: window.end, events: events)
            lastSnapshotDay = Calendar.current.startOfDay(for: now)
            hooks.log("일정 사본을 보냈어요 (\(events.count)건)")
        } catch DeviceHTTPError.replaced {
            markReplaced()
        } catch {
            hooks.log("일정 사본을 보내지 못했어요: \(Self.describe(error))")
        }
    }

    private static func describe(_ error: Error) -> String {
        switch error {
        case DeviceHTTPError.unauthorized: return "로그인이 필요해요"
        case DeviceHTTPError.forbidden: return "서버가 이 기기의 열쇠를 받지 않았어요"
        case DeviceHTTPError.replaced: return "다른 기기가 연결됐어요"
        case DeviceHTTPError.tooLarge: return "너무 커요"
        case DeviceHTTPError.status(let code, let detail): return "서버가 \(code) 로 답했어요\(detail.map { " (\($0))" } ?? "")"
        case DeviceHTTPError.transport(let message): return "서버에 닿지 않아요 (\(message))"
        case let e as DeviceError: return e.message
        default: return error.localizedDescription
        }
    }
}
