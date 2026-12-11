import Foundation

// 맥 앱과 서버가 주고받는 모양. 설계 문서(docs/superpowers/specs/2026-12-11-mac-app-design.md)의
// "붙임: 맥 앱과 서버가 주고받는 것"을 그대로 옮긴 것이다. 고칠 때는 그 절과 서버를 함께 고친다.

public enum AppInfo {
    public static let bundleIdentifier = "com.tukddak.jogyo.mac"
    public static let fallbackVersion = "0.1.0"
    public static var version: String {
        (Bundle.main.infoDictionary?["CFBundleShortVersionString"] as? String) ?? fallbackVersion
    }
}

/// 맥에서 할 수 있는 일. 이 밖의 일은 받아도 거절한다.
public enum DeviceOp: String, CaseIterable, Sendable {
    case filesSearch = "files.search"
    case filesRead = "files.read"
    case notesSearch = "notes.search"
    case notesRead = "notes.read"
    case calendarList = "calendar.list"
    case calendarAdd = "calendar.add"
    case calendarUpdate = "calendar.update"
    case calendarDelete = "calendar.delete"

    /// 캘린더를 바꾸는 일인지(한 뒤에 일정 사본을 다시 보낸다)
    public var writesCalendar: Bool {
        self == .calendarAdd || self == .calendarUpdate || self == .calendarDelete
    }

    /// 한 일의 기록에 적는 이름
    public var label: String {
        switch self {
        case .filesSearch: return "파일 찾기"
        case .filesRead: return "파일 읽기"
        case .notesSearch: return "메모 찾기"
        case .notesRead: return "메모 읽기"
        case .calendarList: return "일정 보기"
        case .calendarAdd: return "일정 넣기"
        case .calendarUpdate: return "일정 고치기"
        case .calendarDelete: return "일정 지우기"
        }
    }
}

public enum DeviceErrorCode: String, Sendable {
    /// 허락한 범위 밖이거나 꺼 둔 기능
    case notAllowed = "not_allowed"
    case notFound = "not_found"
    case tooBig = "too_big"
    /// macOS 권한이 없다
    case permission
    /// 잠긴 메모
    case locked
    /// 모르는 일
    case unsupported
    case failed
}

public struct DeviceError: Error, Equatable, Sendable {
    public let code: DeviceErrorCode
    public let message: String

    public init(_ code: DeviceErrorCode, _ message: String) {
        self.code = code
        self.message = message
    }
}

/// 서버가 시킨 일 하나.
public struct DeviceRequest: Equatable, Sendable {
    public let id: String
    public let opName: String
    public let args: JSONValue
    public let createdAt: Date?
    public let expiresAt: Date?

    public init(id: String, opName: String, args: JSONValue = .object([:]), createdAt: Date? = nil, expiresAt: Date? = nil) {
        self.id = id
        self.opName = opName
        self.args = args
        self.createdAt = createdAt
        self.expiresAt = expiresAt
    }

    /// 아는 일이면 그 종류, 모르는 일이면 nil
    public var op: DeviceOp? { DeviceOp(rawValue: opName) }

    public func isExpired(at now: Date) -> Bool {
        guard let expiresAt else { return false }
        return now > expiresAt
    }

    public struct Batch: Equatable {
        public let requests: [DeviceRequest]
        /// 읽지 못해 버린 항목 수(번호나 종류가 없는 것)
        public let malformed: Int
    }

    /// `GET /api/device/requests` 의 답을 푼다. 항목 하나가 이상해도 나머지는 받는다.
    public static func decodeBatch(from data: Data) throws -> Batch {
        let root = try JSONValue.from(data: data)
        guard let list = root["requests"]?.arrayValue else {
            throw DeviceError(.failed, "서버의 답에 requests 가 없어요")
        }
        var out: [DeviceRequest] = []
        var malformed = 0
        for item in list {
            guard let id = item["id"]?.idString, let op = item["op"]?.stringValue, !op.isEmpty else {
                malformed += 1
                continue
            }
            var args = item["args"] ?? .object([:])
            if args.isNull { args = .object([:]) }
            out.append(DeviceRequest(
                id: id, opName: op, args: args,
                createdAt: item["created_at"]?.stringValue.flatMap(TimeCodec.parseStrict),
                expiresAt: item["expires_at"]?.stringValue.flatMap(TimeCodec.parseStrict)))
        }
        return Batch(requests: out, malformed: malformed)
    }
}

/// `POST /api/device/requests/{id}/result` 의 몸.
public enum ResultPayload {
    public static func success(_ result: JSONValue) -> Data {
        JSONValue.object(["ok": true, "result": result]).encoded()
    }

    public static func failure(_ error: DeviceError) -> Data {
        JSONValue.object([
            "ok": false,
            "error": ["code": .string(error.code.rawValue), "message": .string(error.message)],
        ]).encoded()
    }
}

public struct DeviceCapabilities: Equatable, Sendable {
    /// 허락한 폴더의 이름들(경로가 아니다)
    public var folders: [String]
    public var notes: Bool
    public var calendar: Bool

    public init(folders: [String] = [], notes: Bool = false, calendar: Bool = false) {
        self.folders = folders
        self.notes = notes
        self.calendar = calendar
    }

    var json: JSONValue {
        ["folders": .array(folders.map { .string($0) }), "notes": .bool(notes), "calendar": .bool(calendar)]
    }
}

/// `POST /api/device/hello` 로 보내는 것.
public struct HelloRequest: Equatable, Sendable {
    public var deviceId: String
    public var key: String
    public var name: String
    public var appVersion: String
    public var paused: Bool
    public var capabilities: DeviceCapabilities

    public init(deviceId: String, key: String, name: String, appVersion: String, paused: Bool, capabilities: DeviceCapabilities) {
        self.deviceId = deviceId
        self.key = key
        self.name = name
        self.appVersion = appVersion
        self.paused = paused
        self.capabilities = capabilities
    }

    public func encoded() -> Data {
        JSONValue.object([
            "device_id": .string(deviceId),
            "key": .string(key),
            "name": .string(name),
            "app_version": .string(appVersion),
            "paused": .bool(paused),
            "capabilities": capabilities.json,
        ]).encoded()
    }
}

/// `hello` 의 답. 빠진 값은 설계의 기본값으로 채운다.
public struct HelloResponse: Equatable, Sendable {
    public var pollSeconds: Double
    public var idlePollSeconds: Double
    public var calendarPastDays: Int
    public var calendarFutureDays: Int

    public static let defaults = HelloResponse(pollSeconds: 2, idlePollSeconds: 15, calendarPastDays: 30, calendarFutureDays: 180)

    public init(pollSeconds: Double, idlePollSeconds: Double, calendarPastDays: Int, calendarFutureDays: Int) {
        self.pollSeconds = pollSeconds
        self.idlePollSeconds = idlePollSeconds
        self.calendarPastDays = calendarPastDays
        self.calendarFutureDays = calendarFutureDays
    }

    public static func decode(from data: Data) throws -> HelloResponse {
        let root = try JSONValue.from(data: data)
        guard root.objectValue != nil else { throw DeviceError(.failed, "hello 의 답을 읽지 못했어요") }
        var r = HelloResponse.defaults
        if let v = root["poll_seconds"]?.doubleValue, v > 0 { r.pollSeconds = v }
        if let v = root["idle_poll_seconds"]?.doubleValue, v > 0 { r.idlePollSeconds = v }
        if let v = root["calendar_window"]?["past_days"]?.intValue, v >= 0 { r.calendarPastDays = min(v, 366) }
        if let v = root["calendar_window"]?["future_days"]?.intValue, v >= 0 { r.calendarFutureDays = min(v, 732) }
        return r
    }
}

// MARK: - 일마다의 인자

/// 인자를 풀다 틀린 것은 `failed` 로 답한다.
public enum OpArgs {
    public static let maxFiles = 20
    public static let maxNotes = 10

    public struct FilesSearch: Equatable {
        public var query: String?
        public var folder: String?
        public var content: Bool
        public var limit: Int
    }

    public struct CalendarAdd: Equatable {
        public var summary: String
        public var start: Date
        public var end: Date
        public var location: String?
    }

    public struct CalendarUpdate: Equatable {
        public var eid: String
        public var occurrence: Date
        public var summary: String?
        public var start: Date?
        public var end: Date?
        /// nil 은 "그대로", 빈 글은 "장소를 지운다"
        public var location: String?
    }

    static func string(_ args: JSONValue, _ key: String) throws -> String {
        guard let v = args[key]?.stringValue, !v.isEmpty else {
            throw DeviceError(.failed, "\(key) 값이 필요해요")
        }
        return v
    }

    static func optionalString(_ args: JSONValue, _ key: String) throws -> String? {
        guard let v = args[key], !v.isNull else { return nil }
        guard let s = v.stringValue else { throw DeviceError(.failed, "\(key) 값이 글이 아니에요") }
        return s
    }

    static func time(_ args: JSONValue, _ key: String) throws -> Date {
        let s = try string(args, key)
        guard let d = TimeCodec.parse(s) else { throw DeviceError(.failed, "\(key) 의 시각을 읽지 못했어요: \(s.prefix(40))") }
        return d
    }

    static func optionalTime(_ args: JSONValue, _ key: String) throws -> Date? {
        guard let s = try optionalString(args, key), !s.isEmpty else { return nil }
        guard let d = TimeCodec.parse(s) else { throw DeviceError(.failed, "\(key) 의 시각을 읽지 못했어요: \(s.prefix(40))") }
        return d
    }

    static func limit(_ args: JSONValue, max: Int) throws -> Int {
        guard let v = args["limit"], !v.isNull else { return max }
        guard let n = v.intValue else { throw DeviceError(.failed, "limit 값이 숫자가 아니에요") }
        return Swift.max(1, Swift.min(n, max))
    }

    public static func filesSearch(_ args: JSONValue) throws -> FilesSearch {
        let query = try optionalString(args, "query")?.trimmingCharacters(in: .whitespacesAndNewlines)
        let folder = try optionalString(args, "folder")?.trimmingCharacters(in: .whitespacesAndNewlines)
        var content = false
        if let v = args["content"], !v.isNull {
            guard let b = v.boolValue else { throw DeviceError(.failed, "content 값이 참·거짓이 아니에요") }
            content = b
        }
        return FilesSearch(
            query: (query?.isEmpty ?? true) ? nil : query,
            folder: (folder?.isEmpty ?? true) ? nil : folder,
            content: content,
            limit: try limit(args, max: maxFiles))
    }

    public static func filesRead(_ args: JSONValue) throws -> String {
        try string(args, "path")
    }

    public static func notesSearch(_ args: JSONValue) throws -> (query: String, limit: Int) {
        let q = (try optionalString(args, "query") ?? "").trimmingCharacters(in: .whitespacesAndNewlines)
        return (q, try limit(args, max: maxNotes))
    }

    public static func notesRead(_ args: JSONValue) throws -> String {
        try string(args, "id")
    }

    public static func calendarList(_ args: JSONValue) throws -> (start: Date, end: Date) {
        let start = try time(args, "start")
        let end = try time(args, "end")
        guard end > start else { throw DeviceError(.failed, "end 가 start 보다 뒤여야 해요") }
        return (start, end)
    }

    public static func calendarAdd(_ args: JSONValue) throws -> CalendarAdd {
        let summary = try string(args, "summary")
        let start = try time(args, "start")
        let end = try time(args, "end")
        guard end >= start else { throw DeviceError(.failed, "끝나는 시각이 시작보다 앞이에요") }
        let location = try optionalString(args, "location")
        return CalendarAdd(summary: summary, start: start, end: end, location: (location?.isEmpty ?? true) ? nil : location)
    }

    public static func calendarUpdate(_ args: JSONValue) throws -> CalendarUpdate {
        CalendarUpdate(
            eid: try string(args, "eid"),
            occurrence: try time(args, "occurrence"),
            summary: try optionalString(args, "summary"),
            start: try optionalTime(args, "start"),
            end: try optionalTime(args, "end"),
            location: try optionalString(args, "location"))
    }

    public static func calendarDelete(_ args: JSONValue) throws -> (eid: String, occurrence: Date) {
        (try string(args, "eid"), try time(args, "occurrence"))
    }
}
