import Foundation
import XCTest
@testable import TukddakMacCore

/// 테스트마다 새로 만드는 임시 폴더(실제 위치로 풀어 둔다).
final class TempTree {
    let root: String

    init() {
        let base = FileManager.default.temporaryDirectory.appendingPathComponent("tukddak-mac-tests-\(UUID().uuidString)")
        try! FileManager.default.createDirectory(at: base, withIntermediateDirectories: true)
        root = FolderScope.realPath(base.path)!
    }

    deinit {
        try? FileManager.default.removeItem(atPath: root)
    }

    func path(_ relative: String) -> String {
        (root as NSString).appendingPathComponent(relative)
    }

    @discardableResult
    func dir(_ relative: String) -> String {
        let p = path(relative)
        try! FileManager.default.createDirectory(atPath: p, withIntermediateDirectories: true)
        return p
    }

    @discardableResult
    func file(_ relative: String, _ contents: String = "x", modified: Date? = nil) -> String {
        let p = path(relative)
        try! FileManager.default.createDirectory(atPath: (p as NSString).deletingLastPathComponent, withIntermediateDirectories: true)
        FileManager.default.createFile(atPath: p, contents: Data(contents.utf8))
        if let modified {
            try! FileManager.default.setAttributes([.modificationDate: modified], ofItemAtPath: p)
        }
        return p
    }

    func symlink(_ relative: String, to target: String) {
        try! FileManager.default.createSymbolicLink(atPath: path(relative), withDestinationPath: target)
    }
}

func makeSettings() -> AppSettings {
    let name = "tukddak-mac-tests-\(UUID().uuidString)"
    let defaults = UserDefaults(suiteName: name)!
    defaults.removePersistentDomain(forName: name)
    return AppSettings(defaults: defaults)
}

/// 가짜 서버. `DeviceClient` 가 보낸 요청을 적어 두고, 정해 둔 답을 돌려준다.
final class StubServer: URLProtocol {
    struct Call {
        let method: String
        let path: String
        let query: String?
        let headers: [String: String]
        let body: Data

        var json: JSONValue? { try? JSONValue.from(data: body) }
        func header(_ name: String) -> String? {
            headers.first { $0.key.lowercased() == name.lowercased() }?.value
        }
    }

    struct Reply {
        var status = 200
        var body = Data("{\"ok\": true}".utf8)
        var headers: [String: String] = ["Content-Type": "application/json"]
        var error: Error?

        static func json(_ text: String, status: Int = 200) -> Reply {
            Reply(status: status, body: Data(text.utf8))
        }
        static let unreachable = Reply(error: URLError(.cannotConnectToHost))
    }

    private static let lock = NSLock()
    private static var _calls: [Call] = []
    private static var _handler: (Call) -> Reply = { _ in Reply() }

    static var calls: [Call] {
        lock.lock(); defer { lock.unlock() }
        return _calls
    }

    static func calls(_ method: String, _ path: String) -> [Call] {
        calls.filter { $0.method == method && $0.path == path }
    }

    static func reset(_ handler: @escaping (Call) -> Reply = { _ in Reply() }) {
        lock.lock(); defer { lock.unlock() }
        _calls = []
        _handler = handler
    }

    static func session() -> URLSession {
        DeviceClient.makeSession(protocolClasses: [StubServer.self])
    }

    override class func canInit(with request: URLRequest) -> Bool { true }
    override class func canonicalRequest(for request: URLRequest) -> URLRequest { request }

    override func startLoading() {
        var body = request.httpBody ?? Data()
        if body.isEmpty, let stream = request.httpBodyStream {
            stream.open()
            var buffer = [UInt8](repeating: 0, count: 64 * 1024)
            while stream.hasBytesAvailable {
                let n = stream.read(&buffer, maxLength: buffer.count)
                if n <= 0 { break }
                body.append(buffer, count: n)
            }
            stream.close()
        }
        let url = request.url!
        let comps = URLComponents(url: url, resolvingAgainstBaseURL: false)
        let call = Call(method: request.httpMethod ?? "GET", path: url.path, query: comps?.percentEncodedQuery,
                        headers: request.allHTTPHeaderFields ?? [:], body: body)
        Self.lock.lock()
        Self._calls.append(call)
        let handler = Self._handler
        Self.lock.unlock()
        let reply = handler(call)
        if let error = reply.error {
            client?.urlProtocol(self, didFailWithError: error)
            return
        }
        let response = HTTPURLResponse(url: url, statusCode: reply.status, httpVersion: "HTTP/1.1", headerFields: reply.headers)!
        client?.urlProtocol(self, didReceive: response, cacheStoragePolicy: .notAllowed)
        client?.urlProtocol(self, didLoad: reply.body)
        client?.urlProtocolDidFinishLoading(self)
    }

    override func stopLoading() {}
}

extension XCTestCase {
    /// 조건이 맞을 때까지 잠깐씩 기다린다.
    func waitFor(_ what: String, timeout: TimeInterval = 5, file: StaticString = #filePath, line: UInt = #line,
                 _ condition: @escaping () async -> Bool) async {
        let deadline = Date().addingTimeInterval(timeout)
        while Date() < deadline {
            if await condition() { return }
            try? await Task.sleep(nanoseconds: 10_000_000)
        }
        XCTFail("기다렸지만 되지 않았어요: \(what)", file: file, line: line)
    }
}

/// 가짜 스크립트 실행기. 무엇을 받았는지 적어 두고 정해 둔 글을 돌려준다.
final class FakeScriptRunner: ScriptRunning {
    var calls: [(source: String, arguments: [String])] = []
    var reply: Result<String, ScriptError> = .success("OK")

    func run(source: String, arguments: [String], timeout: TimeInterval) throws -> String {
        calls.append((source, arguments))
        return try reply.get()
    }
}

/// 가짜 캘린더. 되풀이되는 일정은 회차마다 한 줄씩 넣어 둔다.
final class FakeCalendarBackend: CalendarBackend {
    var auth: CalendarAuthorization = .granted
    var stored: [RawCalendarEvent] = []
    var created: [RawCalendarEvent] = []
    /// (번호, 회차의 원래 시작, 바꾼 것)
    var updated: [(String, Date, CalendarChanges)] = []
    var deleted: [(String, Date)] = []
    private var counter = 0

    func authorization() -> CalendarAuthorization { auth }

    func events(from start: Date, to end: Date) throws -> [RawCalendarEvent] {
        stored.filter { $0.end >= start && $0.start <= end }
    }

    func event(identifier: String) throws -> RawCalendarEvent? {
        stored.filter { $0.identifier == identifier }.min { $0.occurrenceDate < $1.occurrenceDate }
    }

    func create(title: String, start: Date, end: Date, location: String?) throws -> RawCalendarEvent {
        counter += 1
        let e = RawCalendarEvent(identifier: "NEW-\(counter)", occurrenceDate: start, title: title, start: start, end: end,
                                 location: location, calendarTitle: "기본")
        stored.append(e)
        created.append(e)
        return e
    }

    func update(_ event: RawCalendarEvent, changes: CalendarChanges) throws -> RawCalendarEvent {
        guard let i = index(of: event) else { throw DeviceError(.failed, "없어요") }
        updated.append((event.identifier, event.occurrenceDate, changes))
        if let t = changes.title { stored[i].title = t }
        if let s = changes.start { stored[i].start = s }
        if let e = changes.end { stored[i].end = e }
        if let l = changes.location { stored[i].location = l }
        return stored[i]
    }

    func delete(_ event: RawCalendarEvent) throws {
        guard let i = index(of: event) else { throw DeviceError(.failed, "없어요") }
        deleted.append((event.identifier, event.occurrenceDate))
        stored.remove(at: i)
    }

    private func index(of event: RawCalendarEvent) -> Int? {
        stored.firstIndex { $0.identifier == event.identifier && $0.occurrenceDate == event.occurrenceDate }
    }
}

func time(_ iso: String) -> Date {
    TimeCodec.parse(iso)!
}
