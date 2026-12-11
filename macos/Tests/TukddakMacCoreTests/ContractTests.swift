import XCTest
@testable import TukddakMacCore

final class ContractTests: XCTestCase {
    // MARK: 시킬 일 풀기

    func testDecodesRequestsFromTheServer() throws {
        let data = Data("""
        {"requests": [
          {"id": 41, "op": "files.search", "args": {"query": "3과", "content": true, "limit": 5},
           "created_at": "2026-12-11T10:00:00+09:00", "expires_at": "2026-12-11T01:01:00.123456Z"},
          {"id": "b7c1", "op": "notes.read", "args": {"id": "x-coredata://1/ICNote/p3"}},
          {"id": "c", "op": "shell.run", "args": {"cmd": "rm -rf ~"}},
          {"id": "d", "op": "calendar.list", "args": null},
          {"op": "files.read"},
          {"id": "", "op": "files.read"},
          "nonsense"
        ]}
        """.utf8)
        let batch = try DeviceRequest.decodeBatch(from: data)
        XCTAssertEqual(batch.malformed, 3)
        XCTAssertEqual(batch.requests.map(\.id), ["41", "b7c1", "c", "d"])
        XCTAssertEqual(batch.requests[0].op, .filesSearch)
        XCTAssertEqual(batch.requests[0].args["query"]?.stringValue, "3과")
        XCTAssertEqual(batch.requests[0].createdAt, time("2026-12-11T01:00:00Z"))
        XCTAssertEqual(batch.requests[0].expiresAt?.timeIntervalSince(time("2026-12-11T01:01:00Z")) ?? 0, 0.123456, accuracy: 0.0001)
        XCTAssertNil(batch.requests[1].expiresAt)
        XCTAssertNil(batch.requests[2].op, "정해진 일이 아니면 모르는 일이다")
        XCTAssertEqual(batch.requests[2].opName, "shell.run")
        XCTAssertEqual(batch.requests[3].args, .object([:]))
    }

    func testEmptyAndBrokenAnswers() throws {
        XCTAssertEqual(try DeviceRequest.decodeBatch(from: Data(#"{"requests": []}"#.utf8)).requests, [])
        XCTAssertThrowsError(try DeviceRequest.decodeBatch(from: Data(#"{"ok": true}"#.utf8)))
        XCTAssertThrowsError(try DeviceRequest.decodeBatch(from: Data("<html>".utf8)))
    }

    func testExpiry() {
        let r = DeviceRequest(id: "1", opName: "files.read", expiresAt: time("2026-12-11T10:01:00+09:00"))
        XCTAssertFalse(r.isExpired(at: time("2026-12-11T10:00:59+09:00")))
        XCTAssertTrue(r.isExpired(at: time("2026-12-11T10:01:01+09:00")))
        XCTAssertFalse(DeviceRequest(id: "2", opName: "files.read").isExpired(at: Date()))
    }

    func testOnlyTheEightOpsExist() {
        XCTAssertEqual(Set(DeviceOp.allCases.map(\.rawValue)), [
            "files.search", "files.read", "notes.search", "notes.read",
            "calendar.list", "calendar.add", "calendar.update", "calendar.delete",
        ])
        XCTAssertEqual(DeviceOp.allCases.filter(\.writesCalendar), [.calendarAdd, .calendarUpdate, .calendarDelete])
    }

    // MARK: 결과와 오류의 모양

    func testResultPayloadShapes() throws {
        let ok = try JSONValue.from(data: ResultPayload.success(["deleted": true]))
        XCTAssertEqual(ok, ["ok": true, "result": ["deleted": true]])
        let bad = try JSONValue.from(data: ResultPayload.failure(DeviceError(.notAllowed, "허락한 폴더 밖이에요.")))
        XCTAssertEqual(bad, ["ok": false, "error": ["code": "not_allowed", "message": "허락한 폴더 밖이에요."]])
    }

    func testErrorCodesMatchTheContract() {
        let codes: [DeviceErrorCode] = [.notAllowed, .notFound, .tooBig, .permission, .locked, .unsupported, .failed]
        XCTAssertEqual(codes.map(\.rawValue), ["not_allowed", "not_found", "too_big", "permission", "locked", "unsupported", "failed"])
    }

    func testNumbersAreSentWithoutDecimalPoint() {
        let text = String(decoding: JSONValue.object(["size": .number(20), "ratio": .number(0.5)]).encoded(), as: UTF8.self)
        XCTAssertEqual(text, #"{"ratio":0.5,"size":20}"#)
    }

    // MARK: hello

    func testHelloRequestShape() throws {
        let body = HelloRequest(deviceId: "id-1", key: "k-1", name: "선생님의 맥", appVersion: "0.1.0", paused: false,
                                capabilities: DeviceCapabilities(folders: ["문서", "다운로드"], notes: true, calendar: false)).encoded()
        XCTAssertEqual(try JSONValue.from(data: body), [
            "device_id": "id-1", "key": "k-1", "name": "선생님의 맥", "app_version": "0.1.0", "paused": false,
            "capabilities": ["folders": ["문서", "다운로드"], "notes": true, "calendar": false],
        ])
    }

    func testHelloResponseWithDefaults() throws {
        let full = try HelloResponse.decode(from: Data(#"{"ok": true, "poll_seconds": 3, "idle_poll_seconds": 20.5, "calendar_window": {"past_days": 7, "future_days": 60}}"#.utf8))
        XCTAssertEqual(full, HelloResponse(pollSeconds: 3, idlePollSeconds: 20.5, calendarPastDays: 7, calendarFutureDays: 60))
        XCTAssertEqual(try HelloResponse.decode(from: Data(#"{"ok": true}"#.utf8)),
                       HelloResponse(pollSeconds: 2, idlePollSeconds: 15, calendarPastDays: 30, calendarFutureDays: 180))
        XCTAssertThrowsError(try HelloResponse.decode(from: Data("[]".utf8)))
    }

    // MARK: 인자

    func testFilesSearchArgs() throws {
        XCTAssertEqual(try OpArgs.filesSearch([:]), OpArgs.FilesSearch(query: nil, folder: nil, content: false, limit: 20))
        XCTAssertEqual(try OpArgs.filesSearch(["query": "  3과 ", "folder": "문서/시험지", "content": true, "limit": 5]),
                       OpArgs.FilesSearch(query: "3과", folder: "문서/시험지", content: true, limit: 5))
        XCTAssertEqual(try OpArgs.filesSearch(["limit": 500, "query": ""]).limit, 20)
        XCTAssertEqual(try OpArgs.filesSearch(["limit": 0]).limit, 1)
        XCTAssertThrowsError(try OpArgs.filesSearch(["limit": "many"])) { XCTAssertEqual(($0 as? DeviceError)?.code, .failed) }
        XCTAssertThrowsError(try OpArgs.filesSearch(["query": 3]))
    }

    func testOtherArgs() throws {
        XCTAssertThrowsError(try OpArgs.filesRead([:])) { XCTAssertEqual(($0 as? DeviceError)?.code, .failed) }
        XCTAssertEqual(try OpArgs.notesSearch(["query": "시험 범위", "limit": 50]).limit, 10)
        XCTAssertEqual(try OpArgs.notesSearch(["query": "시험 범위"]).query, "시험 범위")
        XCTAssertThrowsError(try OpArgs.notesRead(["id": ""]))
        let add = try OpArgs.calendarAdd(["summary": "학부모 상담", "start": "2026-12-18T15:00:00+09:00", "end": "2026-12-18T16:00:00+09:00", "location": ""])
        XCTAssertEqual(add.start, time("2026-12-18T06:00:00Z"))
        XCTAssertNil(add.location)
        XCTAssertThrowsError(try OpArgs.calendarAdd(["summary": "x", "start": "2026-12-18T15:00:00+09:00", "end": "2026-12-18T14:00:00+09:00"]))
        XCTAssertThrowsError(try OpArgs.calendarAdd(["summary": "x", "start": "금요일 3시", "end": "2026-12-18T14:00:00+09:00"]))
        let update = try OpArgs.calendarUpdate(["eid": "E1", "occurrence": "2026-12-18T15:00:00+09:00", "location": ""])
        XCTAssertEqual(update.location, "")
        XCTAssertNil(update.summary)
        XCTAssertNil(update.start)
        XCTAssertThrowsError(try OpArgs.calendarDelete(["eid": "E1"]))
        XCTAssertThrowsError(try OpArgs.calendarList(["start": "2026-12-18T15:00:00+09:00", "end": "2026-12-18T15:00:00+09:00"]))
    }

    // MARK: 시각

    func testTimeParsing() {
        XCTAssertEqual(TimeCodec.parse("2026-12-11T15:00:00+09:00"), Date(timeIntervalSince1970: 1_796_968_800))
        XCTAssertEqual(TimeCodec.parse("2026-12-11T06:00:00Z"), Date(timeIntervalSince1970: 1_796_968_800))
        XCTAssertEqual(TimeCodec.parse("2026-12-11T06:00:00.000+00:00"), Date(timeIntervalSince1970: 1_796_968_800))
        XCTAssertEqual(TimeCodec.parse("2026-12-11 15:00+0900"), Date(timeIntervalSince1970: 1_796_968_800))
        let seoul = TimeZone(identifier: "Asia/Seoul")!
        XCTAssertEqual(TimeCodec.parse("2026-12-11T15:00:00", defaultZone: seoul), Date(timeIntervalSince1970: 1_796_968_800))
        XCTAssertEqual(TimeCodec.parse("2026-12-11", defaultZone: seoul), Date(timeIntervalSince1970: 1_796_968_800 - 15 * 3600))
        XCTAssertNil(TimeCodec.parse("내일 3시"))
        XCTAssertNil(TimeCodec.parse("2026-02-31T10:00:00Z"))
        XCTAssertNil(TimeCodec.parse("2026-13-01T10:00:00Z"))
        XCTAssertNil(TimeCodec.parseStrict("2026-12-11T15:00:00"), "시간대가 없는 글은 시킬 일의 시각으로 받지 않는다")
    }

    func testTimeFormattingCarriesTheZone() {
        let d = Date(timeIntervalSince1970: 1_796_968_800)
        XCTAssertEqual(TimeCodec.format(d, timeZone: TimeZone(identifier: "Asia/Seoul")!), "2026-12-11T15:00:00+09:00")
        XCTAssertEqual(TimeCodec.format(d, timeZone: TimeZone(secondsFromGMT: 0)!), "2026-12-11T06:00:00Z")
        XCTAssertEqual(TimeCodec.parse(TimeCodec.format(d)), d)
    }
}
