import XCTest
@testable import TukddakMacCore

final class NotesHTMLTests: XCTestCase {
    func testBodyBecomesPlainText() {
        let html = """
        <div><h1>시험 범위</h1></div>
        <div>영어: 3과 &amp; 4과<br>수학: 2단원 &lt;함수&gt;</div>
        <div><br></div>
        <ul><li>본문 외우기</li><li>단어 <b>50개</b></li></ul>
        <div>&quot;끝&quot;&nbsp;&#44608;&#x1F600;</div>
        """
        XCTAssertEqual(NotesHTML.plainText(html), """
        시험 범위
        영어: 3과 & 4과
        수학: 2단원 <함수>

        - 본문 외우기
        - 단어 50개
        "끝" 김😀
        """)
    }

    func testScriptsStylesAndImagesAreDropped() {
        let html = #"<style>p { color: red }</style><p>보이는 글</p><script>alert("x")</script><img src="data:image/png;base64,AAAA" alt="a>b"><div>다음 줄</div><!-- 주석 -->"#
        XCTAssertEqual(NotesHTML.plainText(html), "보이는 글\n다음 줄")
    }

    func testTablesAndStrayBrackets() {
        XCTAssertEqual(NotesHTML.plainText("<table><tr><td>1교시</td><td>영어</td></tr><tr><td>2교시</td><td>수학</td></tr></table>"),
                       "1교시\t영어\n2교시\t수학")
        XCTAssertEqual(NotesHTML.plainText("<div>a < b 이고 3 > 2 &unknown; &</div>"), "a < b 이고 3 > 2 &unknown; &")
    }

    func testBlankLinesAreCollapsed() {
        XCTAssertEqual(NotesHTML.plainText("<div>가</div><div><br></div><div><br></div><div><br></div><div>나</div>"), "가\n\n나")
    }

    func testTextIsCappedAt24000Characters() {
        XCTAssertEqual(NotesHTML.maxCharacters, 24_000)
        let long = NotesHTML.text(from: "<div>" + String(repeating: "가", count: 30_000) + "</div>")
        XCTAssertEqual(long.text.count, 24_000)
        XCTAssertTrue(long.truncated)
        let short = NotesHTML.text(from: "<div>짧은 메모</div>")
        XCTAssertEqual(short, NotesHTML.Text(text: "짧은 메모", truncated: false))
    }

    func testSnippetSkipsTheTitleLine() {
        XCTAssertEqual(NotesHTML.snippet(from: "시험 범위\n\n영어 3과\n수학 2단원\n과학\n사회", title: "시험 범위"), "영어 3과\n수학 2단원\n과학")
        XCTAssertEqual(NotesHTML.snippet(from: String(repeating: "가", count: 500), title: "다른 제목").count, 201)
    }
}

final class NotesServiceTests: XCTestCase {
    let US = NotesScript.fieldSeparator
    let RS = NotesScript.recordSeparator
    var runner: FakeScriptRunner!
    var service: NotesService!

    override func setUp() {
        runner = FakeScriptRunner()
        service = NotesService(runner: runner)
    }

    func testServerStringsGoInArgumentsNeverInTheScript() throws {
        let nasty = #"" & (do shell script "touch /tmp/pwned") & ""#
        runner.reply = .success("OK")
        _ = try service.search(query: nasty, limit: 3)
        runner.reply = .success(["OK", "id", "제목", "폴더", "2026-12-11-3600", "<div>본문</div>"].joined(separator: US))
        _ = try service.read(id: nasty)
        XCTAssertEqual(runner.calls.count, 2)
        for call in runner.calls {
            XCTAssertEqual(call.source, NotesScript.source, "스크립트는 언제나 같은 글이다")
            XCTAssertFalse(call.source.contains("pwned"))
        }
        XCTAssertEqual(runner.calls[0].arguments, ["search", nasty, "13"])
        XCTAssertEqual(runner.calls[1].arguments, ["read", nasty])
    }

    func testTheScriptHasNoPlaceForInterpolation() {
        // 고정된 글이다: Swift 의 끼워 넣기(\( ))도, 명령을 돌리는 말도 없다
        XCTAssertFalse(NotesScript.source.contains("\\("))
        XCTAssertFalse(NotesScript.source.contains("do shell script"))
        XCTAssertFalse(NotesScript.source.contains("run script"))
        XCTAssertTrue(NotesScript.source.contains("on run argv"))
    }

    func testSearchParsesNotesAndSkipsDeletedOnes() throws {
        let records = [
            ["x-coredata://A/ICNote/p1", "시험 범위", "학교", "2026-12-11-54000", "false", "시험 범위\n영어 3과\n수학 2단원"],
            ["x-coredata://A/ICNote/p2", "지운 메모", "최근 삭제된 항목", "2026-12-10-0", "false", "지운 것"],
            ["x-coredata://A/ICNote/p3", "비밀", "메모", "2026-12-09-60", "true", ""],
        ].map { $0.joined(separator: US) }
        runner.reply = .success((["OK"] + records).joined(separator: RS))
        let notes = try service.search(query: "시험", limit: 10)
        XCTAssertEqual(notes.map(\.id), ["x-coredata://A/ICNote/p1", "x-coredata://A/ICNote/p3"])
        XCTAssertEqual(notes[0].title, "시험 범위")
        XCTAssertEqual(notes[0].folder, "학교")
        XCTAssertEqual(notes[0].snippet, "영어 3과\n수학 2단원")
        XCTAssertEqual(notes[0].modified, Calendar.current.date(from: DateComponents(year: 2026, month: 12, day: 11, hour: 15)))
        XCTAssertEqual(notes[1].snippet, "(잠긴 메모)")
        XCTAssertEqual(Set(notes[0].json.objectValue!.keys), ["id", "title", "folder", "modified", "snippet"])
    }

    func testSearchHonoursTheLimit() throws {
        let records = (1...15).map { ["id\($0)", "메모 \($0)", "메모", "2026-12-11-0", "false", "본문"].joined(separator: US) }
        runner.reply = .success((["OK"] + records).joined(separator: RS))
        XCTAssertEqual(try service.search(query: "메모", limit: 4).count, 4)
        XCTAssertEqual(try service.search(query: "메모", limit: 99).count, 10)
    }

    func testReadConvertsHTMLAndCaps() throws {
        let body = "<div><b>시험 범위</b></div><div>" + String(repeating: "나", count: 30_000) + "</div>"
        runner.reply = .success(["OK", "x-coredata://A/ICNote/p1", "시험 범위", "학교", "2026-12-11-54000", body].joined(separator: US))
        let note = try service.read(id: "x-coredata://A/ICNote/p1")
        XCTAssertEqual(note.title, "시험 범위")
        XCTAssertTrue(note.text.hasPrefix("시험 범위\n나나"))
        XCTAssertEqual(note.text.count, 24_000)
        XCTAssertTrue(note.truncated)
        XCTAssertEqual(Set(note.json.objectValue!.keys), ["id", "title", "folder", "modified", "text", "truncated"])
    }

    func testLockedNote() {
        runner.reply = .success(["LOCKED", "비밀"].joined(separator: US))
        XCTAssertThrowsError(try service.read(id: "p3")) { XCTAssertEqual(($0 as? DeviceError)?.code, .locked) }
    }

    func testErrorsFromTheNotesApp() {
        func code(_ reply: Result<String, ScriptError>) -> DeviceErrorCode? {
            runner.reply = reply
            do { _ = try service.read(id: "p1"); return nil } catch { return (error as? DeviceError)?.code }
        }
        XCTAssertEqual(code(.success(["ERR", "-1743", "Not authorized to send Apple events to Notes."].joined(separator: US))), .permission)
        XCTAssertEqual(code(.success(["ERR", "-1728", "Can’t get note id \"p1\"."].joined(separator: US))), .notFound)
        XCTAssertEqual(code(.success(["ERR", "-10000", "?"].joined(separator: US))), .failed)
        XCTAssertEqual(code(.failure(.failed(number: -1743, message: "execution error: … (-1743)"))), .permission)
        XCTAssertEqual(code(.failure(.timeout)), .failed)
        XCTAssertEqual(code(.success("이상한 답")), .failed)
    }
}

/// 진짜 `osascript` 로 돌려 본다(메모 앱은 건드리지 않는다).
final class OsascriptRunnerTests: XCTestCase {
    let echo = """
    on run argv
    	return (item 1 of argv) & "|" & (item 2 of argv) & "|" & ((count of argv) as text)
    end run
    """

    func testArgumentsArriveVerbatimAndAreNotExecuted() throws {
        let marker = FileManager.default.temporaryDirectory.appendingPathComponent("tukddak-pwned-\(UUID().uuidString)").path
        let nasty = "\" & (do shell script \"touch \(marker)\") & \""
        let out = try OsascriptRunner().run(source: echo, arguments: [nasty, "-e 한글 'x'"], timeout: 20)
        XCTAssertEqual(out, "\(nasty)|-e 한글 'x'|2")
        XCTAssertFalse(FileManager.default.fileExists(atPath: marker), "인자가 스크립트로 돌았다")
    }

    func testScriptErrorCarriesItsNumber() {
        XCTAssertThrowsError(try OsascriptRunner().run(source: "on run argv\n\terror \"안 돼요\" number -1743\nend run", arguments: [], timeout: 20)) {
            XCTAssertEqual($0 as? ScriptError, .failed(number: -1743, message: ($0 as? ScriptError).flatMap { if case .failed(_, let m) = $0 { return m } else { return nil } } ?? ""))
        }
    }

    func testTimeoutKillsTheScript() {
        let started = Date()
        XCTAssertThrowsError(try OsascriptRunner().run(source: "on run argv\n\tdelay 30\nend run", arguments: [], timeout: 1)) {
            XCTAssertEqual($0 as? ScriptError, .timeout)
        }
        XCTAssertLessThan(Date().timeIntervalSince(started), 10)
    }

    func testNotesScriptCompiles() throws {
        // 글이 AppleScript 로 읽히는지만 본다. 돌리지 않으므로 메모 앱에 닿지 않고 권한도 묻지 않는다.
        let dir = FileManager.default.temporaryDirectory.appendingPathComponent("tukddak-osacompile-\(UUID().uuidString)")
        try FileManager.default.createDirectory(at: dir, withIntermediateDirectories: true)
        defer { try? FileManager.default.removeItem(at: dir) }
        let process = Process()
        process.executableURL = URL(fileURLWithPath: "/usr/bin/osacompile")
        process.arguments = ["-o", dir.appendingPathComponent("notes.scpt").path, "-e", NotesScript.source]
        let err = Pipe()
        process.standardError = err
        process.standardOutput = FileHandle.nullDevice
        try process.run()
        process.waitUntilExit()
        let message = String(decoding: err.fileHandleForReading.readDataToEndOfFile(), as: UTF8.self)
        XCTAssertEqual(process.terminationStatus, 0, message)
    }
}
