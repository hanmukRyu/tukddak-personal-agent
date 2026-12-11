import Foundation

public enum CalendarAuthorization: Equatable, Sendable {
    case granted
    case denied
    /// 아직 묻지 않았다
    case notDetermined
    /// 쓰기만 허락됐다(읽지 못한다)
    case writeOnly
}

/// 캘린더에서 꺼낸 일정 하나를 EventKit 없이 다룰 수 있게 옮긴 것.
public struct RawCalendarEvent {
    /// 맥의 일정 번호(`EKEvent.eventIdentifier`). 되풀이되는 일정은 모든 회차가 같은 번호다.
    public var identifier: String
    /// 그 회차의 원래 시작 시각
    public var occurrenceDate: Date
    public var title: String
    public var start: Date
    public var end: Date
    public var isAllDay: Bool
    public var location: String?
    public var calendarTitle: String
    public var calendarAllowsModifications: Bool
    public var hasOrganizer: Bool
    public var organizerIsCurrentUser: Bool
    public var attendees: [String]
    public var isRecurring: Bool
    /// 진짜 캘린더의 일정 객체(EKEvent). 가짜에서는 nil.
    public var handle: AnyObject?

    public init(identifier: String, occurrenceDate: Date, title: String, start: Date, end: Date, isAllDay: Bool = false,
                location: String? = nil, calendarTitle: String = "", calendarAllowsModifications: Bool = true,
                hasOrganizer: Bool = false, organizerIsCurrentUser: Bool = false, attendees: [String] = [],
                isRecurring: Bool = false, handle: AnyObject? = nil) {
        self.identifier = identifier
        self.occurrenceDate = occurrenceDate
        self.title = title
        self.start = start
        self.end = end
        self.isAllDay = isAllDay
        self.location = location
        self.calendarTitle = calendarTitle
        self.calendarAllowsModifications = calendarAllowsModifications
        self.hasOrganizer = hasOrganizer
        self.organizerIsCurrentUser = organizerIsCurrentUser
        self.attendees = attendees
        self.isRecurring = isRecurring
        self.handle = handle
    }

    /// 남이 만든 일정인지: 주최자가 있는데 내가 아니거나, 내가 고칠 수 없는 캘린더(구독 캘린더 등)의 일정.
    public var fromOthers: Bool {
        (hasOrganizer && !organizerIsCurrentUser) || !calendarAllowsModifications
    }

    /// 비서가 고치거나 지워도 되는지. 남이 보낸 초대는 내 캘린더에 있어도 건드리지 않는다.
    public var editable: Bool {
        calendarAllowsModifications && !(hasOrganizer && !organizerIsCurrentUser)
    }

    /// 서버에 보내는 "일정 하나"의 모양.
    public func contractJSON(timeZone: TimeZone = .current) -> JSONValue {
        [
            "eid": .string(identifier),
            "occurrence": .string(TimeCodec.format(occurrenceDate, timeZone: timeZone)),
            "summary": .string(title),
            "start": .string(TimeCodec.format(start, timeZone: timeZone)),
            "end": .string(TimeCodec.format(end, timeZone: timeZone)),
            "all_day": .bool(isAllDay),
            "location": (location?.isEmpty ?? true) ? .null : .string(location!),
            "calendar": .string(calendarTitle),
            "editable": .bool(editable),
            "from_others": .bool(fromOthers),
            "attendees": .array(attendees.map { .string($0) }),
        ]
    }
}

public struct CalendarChanges: Equatable {
    public var title: String?
    public var start: Date?
    public var end: Date?
    /// nil 은 "그대로", `.some(nil)` 은 "장소를 지운다"
    public var location: String??

    public init(title: String? = nil, start: Date? = nil, end: Date? = nil, location: String?? = nil) {
        self.title = title
        self.start = start
        self.end = end
        self.location = location
    }
}

/// 맥의 캘린더. 진짜는 EventKit(`EventKitCalendarBackend`), 테스트는 가짜를 쓴다.
public protocol CalendarBackend: AnyObject {
    func authorization() -> CalendarAuthorization
    /// 그 기간에 걸친 일정(되풀이되는 일정은 회차마다 하나씩)
    func events(from start: Date, to end: Date) throws -> [RawCalendarEvent]
    /// 번호로 찾는다. 되풀이되는 일정이면 첫 회차가 온다.
    func event(identifier: String) throws -> RawCalendarEvent?
    /// 기본 캘린더에 새 일정을 넣는다.
    func create(title: String, start: Date, end: Date, location: String?) throws -> RawCalendarEvent
    /// 그 한 번만 고친다(되풀이되는 일정의 다른 회차는 그대로 둔다).
    func update(_ event: RawCalendarEvent, changes: CalendarChanges) throws -> RawCalendarEvent
    /// 그 한 번만 지운다.
    func delete(_ event: RawCalendarEvent) throws
}

/// 서버가 시킨 캘린더 일을 한다. 어느 회차인지 찾기, 고쳐도 되는지 보기, 서버에 보내는 모양으로 옮기기.
public final class CalendarService {
    public let backend: CalendarBackend

    public init(backend: CalendarBackend) {
        self.backend = backend
    }

    public func authorization() -> CalendarAuthorization { backend.authorization() }

    /// 권한이 없으면 `permission` 오류를 던진다.
    public func requireAccess() throws {
        switch backend.authorization() {
        case .granted: return
        case .notDetermined:
            throw DeviceError(.permission, "아직 캘린더 권한을 받지 못했어요. 맥 앱의 설정에서 캘린더를 다시 켜 주세요.")
        case .denied, .writeOnly:
            throw DeviceError(.permission, "macOS 가 캘린더 접근을 막았어요. 시스템 설정 > 개인정보 보호 및 보안 > 캘린더에서 뚝딱 조교를 '전체 접근'으로 바꿔 주세요.")
        }
    }

    public func list(start: Date, end: Date) throws -> [RawCalendarEvent] {
        try requireAccess()
        return try wrap { try backend.events(from: start, to: end) }
            .sorted { ($0.start, $0.identifier) < ($1.start, $1.identifier) }
    }

    public func add(_ args: OpArgs.CalendarAdd) throws -> RawCalendarEvent {
        try requireAccess()
        return try wrap { try backend.create(title: args.summary, start: args.start, end: args.end, location: args.location) }
    }

    public func update(_ args: OpArgs.CalendarUpdate) throws -> RawCalendarEvent {
        try requireAccess()
        let event = try find(eid: args.eid, occurrence: args.occurrence)
        guard event.editable else { throw Self.notEditable(event) }
        var changes = CalendarChanges()
        if let s = args.summary, !s.isEmpty { changes.title = s }
        if let start = args.start {
            changes.start = start
            // 시작만 옮기면 길이는 그대로 둔다
            changes.end = args.end ?? start.addingTimeInterval(event.end.timeIntervalSince(event.start))
        } else if let end = args.end {
            changes.end = end
        }
        if let newEnd = changes.end, newEnd < (changes.start ?? event.start) {
            throw DeviceError(.failed, "끝나는 시각이 시작보다 앞이에요.")
        }
        if let loc = args.location { changes.location = .some(loc.isEmpty ? nil : loc) }
        return try wrap { try backend.update(event, changes: changes) }
    }

    /// 지우고, 지운 일정을 준다(한 일의 기록에 제목을 적으려고).
    @discardableResult
    public func delete(eid: String, occurrence: Date) throws -> RawCalendarEvent {
        try requireAccess()
        let event = try find(eid: eid, occurrence: occurrence)
        guard event.editable else { throw Self.notEditable(event) }
        try wrap { try backend.delete(event) }
        return event
    }

    /// 번호와 회차의 원래 시작 시각으로 일정 하나를 찾는다.
    public func find(eid: String, occurrence: Date) throws -> RawCalendarEvent {
        guard let base = try wrap({ try backend.event(identifier: eid) }) else {
            throw DeviceError(.notFound, "그런 일정이 없어요. 이미 지워졌거나 옮겨졌을 수 있어요.")
        }
        // 한 번뿐인 일정은 번호만으로 정해진다(그사이 시각이 바뀌었어도 같은 일정이다)
        guard base.isRecurring else { return base }
        func same(_ e: RawCalendarEvent) -> Bool {
            e.identifier == eid && abs(e.occurrenceDate.timeIntervalSince(occurrence)) < 1
        }
        if same(base) { return base }
        let day: TimeInterval = 86_400
        if let hit = try wrap({ try backend.events(from: occurrence.addingTimeInterval(-day), to: occurrence.addingTimeInterval(day)) }).first(where: same) {
            return hit
        }
        // 그 회차만 다른 날로 옮겨 둔 경우: 넓게 다시 본다
        if let hit = try wrap({ try backend.events(from: occurrence.addingTimeInterval(-366 * day), to: occurrence.addingTimeInterval(366 * day)) }).first(where: same) {
            return hit
        }
        throw DeviceError(.notFound, "되풀이되는 일정에서 그 회차를 찾지 못했어요.")
    }

    private static func notEditable(_ event: RawCalendarEvent) -> DeviceError {
        DeviceError(.notAllowed, event.calendarAllowsModifications
            ? "남이 보낸 초대라 고치거나 지우지 않아요. 캘린더 앱에서 직접 바꿔 주세요."
            : "'\(event.calendarTitle)' 캘린더는 고칠 수 없는 캘린더예요(구독 캘린더 등).")
    }

    /// 캘린더가 던진 오류를 서버에 보내는 오류로 바꾼다.
    @discardableResult
    private func wrap<T>(_ work: () throws -> T) throws -> T {
        do {
            return try work()
        } catch let e as DeviceError {
            throw e
        } catch {
            throw DeviceError(.failed, "캘린더에서 하지 못했어요: \(error.localizedDescription)")
        }
    }

    /// 서버에 사본으로 보내는 기간: 오늘 0시에서 `pastDays` 일 전부터, `futureDays` 일 뒤의 하루가 끝날 때까지.
    public static func snapshotWindow(now: Date, pastDays: Int, futureDays: Int, calendar: Calendar = .current) -> (start: Date, end: Date) {
        let today = calendar.startOfDay(for: now)
        let start = calendar.date(byAdding: .day, value: -pastDays, to: today) ?? today.addingTimeInterval(Double(-pastDays) * 86_400)
        let end = calendar.date(byAdding: .day, value: futureDays + 1, to: today) ?? today.addingTimeInterval(Double(futureDays + 1) * 86_400)
        return (start, end)
    }
}
