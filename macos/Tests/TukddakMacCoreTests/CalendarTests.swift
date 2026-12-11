import XCTest
@testable import TukddakMacCore

final class CalendarTests: XCTestCase {
    let seoul = TimeZone(identifier: "Asia/Seoul")!
    var backend: FakeCalendarBackend!
    var service: CalendarService!

    override func setUp() {
        backend = FakeCalendarBackend()
        service = CalendarService(backend: backend)
    }

    private func weekly(_ id: String = "REC") -> [RawCalendarEvent] {
        (0..<4).map { week in
            let start = time("2026-12-01T09:00:00+09:00").addingTimeInterval(Double(week) * 7 * 86_400)
            return RawCalendarEvent(identifier: id, occurrenceDate: start, title: "교직원 회의", start: start,
                                    end: start.addingTimeInterval(3600), calendarTitle: "학교", isRecurring: true)
        }
    }

    // MARK: 옮겨 적기

    func testEventIsMappedToTheContractShape() {
        let e = RawCalendarEvent(
            identifier: "ABC:123", occurrenceDate: time("2026-12-18T15:00:00+09:00"), title: "학부모 상담",
            start: time("2026-12-18T15:30:00+09:00"), end: time("2026-12-18T16:00:00+09:00"), isAllDay: false,
            location: "상담실", calendarTitle: "학교", calendarAllowsModifications: true,
            hasOrganizer: true, organizerIsCurrentUser: true, attendees: ["김 선생님", "parent@example.com"])
        XCTAssertEqual(e.contractJSON(timeZone: seoul), [
            "eid": "ABC:123",
            "occurrence": "2026-12-18T15:00:00+09:00",
            "summary": "학부모 상담",
            "start": "2026-12-18T15:30:00+09:00",
            "end": "2026-12-18T16:00:00+09:00",
            "all_day": false,
            "location": "상담실",
            "calendar": "학교",
            "editable": true,
            "from_others": false,
            "attendees": ["김 선생님", "parent@example.com"],
        ])
    }

    func testEmptyFieldsAndAllDay() {
        let e = RawCalendarEvent(identifier: "D", occurrenceDate: time("2026-12-25T00:00:00+09:00"), title: "",
                                 start: time("2026-12-25T00:00:00+09:00"), end: time("2026-12-25T23:59:59+09:00"), isAllDay: true, location: "")
        let json = e.contractJSON(timeZone: seoul)
        XCTAssertEqual(json["all_day"], true)
        XCTAssertEqual(json["location"], .null)
        XCTAssertEqual(json["summary"], "")
        XCTAssertEqual(json["attendees"], [])
        XCTAssertEqual(json.objectValue?.count, 11)
    }

    func testFromOthers() {
        func event(organizer: Bool, mine: Bool, writable: Bool) -> RawCalendarEvent {
            RawCalendarEvent(identifier: "x", occurrenceDate: Date(), title: "t", start: Date(), end: Date(),
                             calendarAllowsModifications: writable, hasOrganizer: organizer, organizerIsCurrentUser: mine)
        }
        // 내가 만든 일정
        XCTAssertFalse(event(organizer: false, mine: false, writable: true).fromOthers)
        XCTAssertFalse(event(organizer: true, mine: true, writable: true).fromOthers)
        XCTAssertTrue(event(organizer: true, mine: true, writable: true).editable)
        // 남이 보낸 초대
        XCTAssertTrue(event(organizer: true, mine: false, writable: true).fromOthers)
        XCTAssertFalse(event(organizer: true, mine: false, writable: true).editable)
        // 고칠 수 없는 캘린더(구독 캘린더, 공휴일)
        XCTAssertTrue(event(organizer: false, mine: false, writable: false).fromOthers)
        XCTAssertFalse(event(organizer: false, mine: false, writable: false).editable)
    }

    // MARK: 일

    func testListIsSortedAndNeedsPermission() throws {
        backend.stored = weekly().reversed()
        let events = try service.list(start: time("2026-12-01T00:00:00+09:00"), end: time("2026-12-10T00:00:00+09:00"))
        XCTAssertEqual(events.map(\.start), [time("2026-12-01T09:00:00+09:00"), time("2026-12-08T09:00:00+09:00")])

        for auth in [CalendarAuthorization.denied, .notDetermined, .writeOnly] {
            backend.auth = auth
            XCTAssertThrowsError(try service.list(start: Date(), end: Date())) { XCTAssertEqual(($0 as? DeviceError)?.code, .permission) }
            XCTAssertThrowsError(try service.add(OpArgs.CalendarAdd(summary: "x", start: Date(), end: Date(), location: nil))) {
                XCTAssertEqual(($0 as? DeviceError)?.code, .permission)
            }
        }
        XCTAssertTrue(backend.created.isEmpty)
    }

    func testAddGoesToTheDefaultCalendar() throws {
        let e = try service.add(OpArgs.CalendarAdd(summary: "학부모 상담", start: time("2026-12-18T15:00:00+09:00"),
                                                   end: time("2026-12-18T16:00:00+09:00"), location: "상담실"))
        XCTAssertEqual(backend.created.count, 1)
        XCTAssertEqual(e.title, "학부모 상담")
        XCTAssertEqual(e.location, "상담실")
        XCTAssertEqual(e.occurrenceDate, e.start)
    }

    func testUpdateChangesOnlyThatOccurrenceOfARecurringEvent() throws {
        backend.stored = weekly()
        let third = time("2026-12-15T09:00:00+09:00")
        let e = try service.update(OpArgs.CalendarUpdate(eid: "REC", occurrence: third, summary: "교직원 회의(강당)",
                                                         start: time("2026-12-15T10:00:00+09:00"), end: nil, location: "강당"))
        XCTAssertEqual(backend.updated.count, 1)
        XCTAssertEqual(backend.updated[0].0, "REC")
        XCTAssertEqual(backend.updated[0].1, third, "세 번째 회차만 고친다")
        XCTAssertEqual(e.start, time("2026-12-15T10:00:00+09:00"))
        XCTAssertEqual(e.end, time("2026-12-15T11:00:00+09:00"), "시작만 옮기면 길이는 그대로다")
        XCTAssertEqual(e.occurrenceDate, third, "회차의 원래 시작은 바뀌지 않는다")
        XCTAssertEqual(backend.stored.filter { $0.title == "교직원 회의" }.count, 3, "다른 회차는 그대로다")
    }

    func testDeleteRemovesOnlyThatOccurrence() throws {
        backend.stored = weekly()
        let second = time("2026-12-08T09:00:00+09:00")
        try service.delete(eid: "REC", occurrence: second)
        XCTAssertEqual(backend.deleted.count, 1)
        XCTAssertEqual(backend.deleted[0].1, second)
        XCTAssertEqual(backend.stored.count, 3)
    }

    func testMovedOccurrenceIsFoundByItsOriginalStart() throws {
        // 그 회차만 한 달 뒤로 옮겨 둔 일정: 원래 시작 시각으로 찾는다
        var events = weekly()
        events[1].start = time("2027-01-20T09:00:00+09:00")
        events[1].end = time("2027-01-20T10:00:00+09:00")
        backend.stored = events
        let found = try service.find(eid: "REC", occurrence: time("2026-12-08T09:00:00+09:00"))
        XCTAssertEqual(found.start, time("2027-01-20T09:00:00+09:00"))
    }

    func testSingleEventIsFoundEvenIfItsTimeChangedSince() throws {
        backend.stored = [RawCalendarEvent(identifier: "ONE", occurrenceDate: time("2026-12-18T17:00:00+09:00"), title: "상담",
                                           start: time("2026-12-18T17:00:00+09:00"), end: time("2026-12-18T18:00:00+09:00"))]
        let found = try service.find(eid: "ONE", occurrence: time("2026-12-18T15:00:00+09:00"))
        XCTAssertEqual(found.identifier, "ONE")
    }

    func testMissingEventAndOccurrence() {
        backend.stored = weekly()
        XCTAssertThrowsError(try service.delete(eid: "NOPE", occurrence: Date())) { XCTAssertEqual(($0 as? DeviceError)?.code, .notFound) }
        XCTAssertThrowsError(try service.delete(eid: "REC", occurrence: time("2026-12-09T09:00:00+09:00"))) {
            XCTAssertEqual(($0 as? DeviceError)?.code, .notFound)
        }
        XCTAssertTrue(backend.deleted.isEmpty)
    }

    func testEventsFromOthersAreNotChanged() {
        let start = time("2026-12-18T15:00:00+09:00")
        backend.stored = [
            RawCalendarEvent(identifier: "INV", occurrenceDate: start, title: "초대", start: start, end: start, hasOrganizer: true, organizerIsCurrentUser: false),
            RawCalendarEvent(identifier: "SUB", occurrenceDate: start, title: "공휴일", start: start, end: start, calendarTitle: "대한민국 공휴일", calendarAllowsModifications: false),
        ]
        for id in ["INV", "SUB"] {
            XCTAssertThrowsError(try service.delete(eid: id, occurrence: start)) { XCTAssertEqual(($0 as? DeviceError)?.code, .notAllowed) }
            XCTAssertThrowsError(try service.update(OpArgs.CalendarUpdate(eid: id, occurrence: start, summary: "바꿈", start: nil, end: nil, location: nil))) {
                XCTAssertEqual(($0 as? DeviceError)?.code, .notAllowed)
            }
        }
        XCTAssertTrue(backend.deleted.isEmpty)
        XCTAssertTrue(backend.updated.isEmpty)
    }

    func testUpdateRejectsEndBeforeStartAndClearsLocation() throws {
        let start = time("2026-12-18T15:00:00+09:00")
        backend.stored = [RawCalendarEvent(identifier: "ONE", occurrenceDate: start, title: "상담", start: start,
                                           end: start.addingTimeInterval(3600), location: "상담실")]
        XCTAssertThrowsError(try service.update(OpArgs.CalendarUpdate(eid: "ONE", occurrence: start, summary: nil, start: nil,
                                                                      end: start.addingTimeInterval(-60), location: nil))) {
            XCTAssertEqual(($0 as? DeviceError)?.code, .failed)
        }
        let e = try service.update(OpArgs.CalendarUpdate(eid: "ONE", occurrence: start, summary: nil, start: nil, end: nil, location: ""))
        XCTAssertNil(e.location)
        XCTAssertEqual(e.title, "상담")
    }

    func testSnapshotWindowIsThirtyDaysBackTo180DaysAhead() {
        var cal = Calendar(identifier: .gregorian)
        cal.timeZone = seoul
        let w = CalendarService.snapshotWindow(now: time("2026-12-11T14:20:00+09:00"), pastDays: 30, futureDays: 180, calendar: cal)
        XCTAssertEqual(w.start, time("2026-11-11T00:00:00+09:00"))
        // 180일 뒤(2027-06-09)의 하루가 끝날 때까지
        XCTAssertEqual(w.end, time("2027-06-10T00:00:00+09:00"))
    }
}
