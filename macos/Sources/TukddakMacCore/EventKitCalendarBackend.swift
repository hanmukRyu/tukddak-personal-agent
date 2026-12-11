import EventKit
import Foundation

/// 맥의 캘린더(EventKit). 그 맥에 보이는 모든 캘린더를 읽고, 새 일정은 기본 캘린더에 넣는다.
public final class EventKitCalendarBackend: CalendarBackend {
    private let store = EKEventStore()
    private let queue = DispatchQueue(label: "tukddak.eventkit")
    private var observer: NSObjectProtocol?
    /// 캘린더가 바뀌면 불린다(`EKEventStoreChanged`). 어느 스레드에서 불릴지 정해져 있지 않다.
    public var onChange: (() -> Void)?

    public init() {
        observer = NotificationCenter.default.addObserver(forName: .EKEventStoreChanged, object: store, queue: nil) { [weak self] _ in
            self?.onChange?()
        }
    }

    deinit {
        if let observer { NotificationCenter.default.removeObserver(observer) }
    }

    public func authorization() -> CalendarAuthorization {
        switch EKEventStore.authorizationStatus(for: .event) {
        case .fullAccess: return .granted
        case .writeOnly: return .writeOnly
        case .notDetermined: return .notDetermined
        case .denied, .restricted: return .denied
        @unknown default: return .denied
        }
    }

    /// macOS 에 캘린더 전체 접근을 청한다(처음이면 권한 창이 뜬다).
    public func requestAccess(_ done: @escaping (Bool) -> Void) {
        store.requestFullAccessToEvents { granted, _ in done(granted) }
    }

    public func events(from start: Date, to end: Date) throws -> [RawCalendarEvent] {
        queue.sync {
            let predicate = store.predicateForEvents(withStart: start, end: end, calendars: nil)
            return store.events(matching: predicate).map(Self.raw)
        }
    }

    public func event(identifier: String) throws -> RawCalendarEvent? {
        queue.sync { store.event(withIdentifier: identifier).map(Self.raw) }
    }

    public func create(title: String, start: Date, end: Date, location: String?) throws -> RawCalendarEvent {
        try queue.sync {
            guard let calendar = store.defaultCalendarForNewEvents else {
                throw DeviceError(.failed, "새 일정을 넣을 기본 캘린더가 없어요. 캘린더 앱의 설정에서 기본 캘린더를 정해 주세요.")
            }
            let event = EKEvent(eventStore: store)
            event.calendar = calendar
            event.title = title
            event.startDate = start
            event.endDate = end
            event.location = location
            try store.save(event, span: .thisEvent, commit: true)
            return Self.raw(event)
        }
    }

    public func update(_ event: RawCalendarEvent, changes: CalendarChanges) throws -> RawCalendarEvent {
        try queue.sync {
            guard let ek = event.handle as? EKEvent else { throw DeviceError(.failed, "일정을 다시 찾지 못했어요.") }
            if let t = changes.title { ek.title = t }
            if let s = changes.start { ek.startDate = s }
            if let e = changes.end { ek.endDate = e }
            if let l = changes.location { ek.location = l }
            // 되풀이되는 일정이어도 이 한 번만 바꾼다
            try store.save(ek, span: .thisEvent, commit: true)
            return Self.raw(ek)
        }
    }

    public func delete(_ event: RawCalendarEvent) throws {
        try queue.sync {
            guard let ek = event.handle as? EKEvent else { throw DeviceError(.failed, "일정을 다시 찾지 못했어요.") }
            try store.remove(ek, span: .thisEvent, commit: true)
        }
    }

    private static func raw(_ e: EKEvent) -> RawCalendarEvent {
        let start: Date = e.startDate ?? Date(timeIntervalSince1970: 0)
        let occurrence: Date = e.occurrenceDate ?? start
        return RawCalendarEvent(
            identifier: e.eventIdentifier ?? e.calendarItemIdentifier,
            occurrenceDate: occurrence,
            title: e.title ?? "",
            start: start,
            end: e.endDate ?? start,
            isAllDay: e.isAllDay,
            location: e.location,
            calendarTitle: e.calendar?.title ?? "",
            calendarAllowsModifications: e.calendar?.allowsContentModifications ?? false,
            hasOrganizer: e.organizer != nil,
            organizerIsCurrentUser: e.organizer?.isCurrentUser ?? false,
            attendees: (e.attendees ?? []).compactMap(Self.attendeeLabel),
            isRecurring: e.hasRecurrenceRules || e.isDetached,
            handle: e)
    }

    /// 참석자의 이름, 없으면 주소.
    private static func attendeeLabel(_ p: EKParticipant) -> String? {
        if let name = p.name, !name.isEmpty { return name }
        let raw = p.url.absoluteString
        let address = raw.hasPrefix("mailto:") ? String(raw.dropFirst("mailto:".count)) : raw
        return address.isEmpty ? nil : address
    }
}
