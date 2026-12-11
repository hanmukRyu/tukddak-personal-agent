import Foundation

/// 메모 앱에 보내는 스크립트. **고정된 글이다.** 서버에서 온 글자(찾는 말, 메모 번호)는 여기에 이어 붙이지 않고
/// `on run argv` 의 인자로만 넘긴다. 그래서 찾는 말에 따옴표나 스크립트 조각이 들어 있어도 글자로만 다뤄진다.
public enum NotesScript {
    /// 칸을 가르는 글자(US)와 줄을 가르는 글자(RS). 메모의 글에는 나오지 않는 제어 문자다.
    public static let fieldSeparator = "\u{1F}"
    public static let recordSeparator = "\u{1E}"

    public static let source = #"""
    on run argv
    	set US to character id 31
    	set RS to character id 30
    	try
    		set cmd to item 1 of argv
    		if cmd is "search" then
    			return my searchNotes(item 2 of argv, (item 3 of argv) as integer, US, RS)
    		else if cmd is "read" then
    			return my readNote(item 2 of argv, US)
    		else if cmd is "probe" then
    			tell application "Notes" to count of accounts
    			return "OK"
    		end if
    		return "ERR" & US & "-50" & US & "unknown command"
    	on error errMsg number errNum
    		return "ERR" & US & (errNum as text) & US & errMsg
    	end try
    end run

    on stamp(d)
    	return ((year of d) as text) & "-" & (((month of d) as integer) as text) & "-" & ((day of d) as text) & "-" & ((time of d) as text)
    end stamp

    on searchNotes(q, maxCount, US, RS)
    	set out to "OK"
    	tell application "Notes"
    		if q is "" then
    			if (count of notes) > maxCount then
    				set found to notes 1 thru maxCount
    			else
    				set found to notes
    			end if
    		else
    			try
    				set found to (notes whose name contains q or plaintext contains q)
    			on error number errNum
    				if errNum is -1743 or errNum is -1744 then error number errNum
    				set found to (notes whose name contains q or body contains q)
    			end try
    		end if
    		set n to 0
    		repeat with aNote in found
    			if n >= maxCount then exit repeat
    			try
    				set noteId to id of aNote
    				set noteName to name of aNote
    				set folderName to ""
    				try
    					set folderName to name of container of aNote
    				end try
    				set isLocked to false
    				try
    					set isLocked to password protected of aNote
    				end try
    				set snippet to ""
    				if not isLocked then
    					try
    						set pt to plaintext of aNote
    						if (count of pt) > 400 then set pt to text 1 thru 400 of pt
    						set snippet to pt
    					end try
    				end if
    				set out to out & RS & noteId & US & noteName & US & folderName & US & my stamp(modification date of aNote) & US & (isLocked as text) & US & snippet
    				set n to n + 1
    			end try
    		end repeat
    	end tell
    	return out
    end searchNotes

    on readNote(noteId, US)
    	tell application "Notes"
    		set aNote to note id noteId
    		set noteName to name of aNote
    		set folderName to ""
    		try
    			set folderName to name of container of aNote
    		end try
    		set isLocked to false
    		try
    			set isLocked to password protected of aNote
    		end try
    		if isLocked then return "LOCKED" & US & noteName
    		set theStamp to my stamp(modification date of aNote)
    		set theBody to body of aNote
    		return "OK" & US & noteId & US & noteName & US & folderName & US & theStamp & US & theBody
    	end tell
    end readNote
    """#
}

/// 고정된 스크립트를 인자와 함께 돌리는 것. 진짜는 `osascript`, 테스트는 가짜를 쓴다.
public protocol ScriptRunning {
    /// - Parameters:
    ///   - source: 스크립트의 글(고정)
    ///   - arguments: `on run argv` 로 넘어가는 값들
    /// - Returns: 스크립트가 돌려준 글
    func run(source: String, arguments: [String], timeout: TimeInterval) throws -> String
}

public enum ScriptError: Error, Equatable {
    case timeout
    /// 스크립트가 오류로 끝났다. `number` 는 AppleScript 의 오류 번호(모르면 nil).
    case failed(number: Int?, message: String)
}

/// `/usr/bin/osascript` 를 따로 띄워 돌린다. 오래 걸리면 끝낼 수 있고, 앱의 창이 멈추지 않는다.
/// 스크립트는 `-e` 로, 인자는 그 뒤의 값으로 넘긴다(인자는 스크립트로 풀이되지 않는다).
public struct OsascriptRunner: ScriptRunning {
    public init() {}

    public func run(source: String, arguments: [String], timeout: TimeInterval) throws -> String {
        let process = Process()
        process.executableURL = URL(fileURLWithPath: "/usr/bin/osascript")
        // `--` 뒤의 값은 `-` 로 시작해도 osascript 의 옵션으로 읽히지 않는다
        process.arguments = ["-e", source, "--"] + arguments
        let out = Pipe(), err = Pipe()
        process.standardOutput = out
        process.standardError = err
        process.standardInput = FileHandle.nullDevice

        var outData = Data(), errData = Data()
        let group = DispatchGroup()
        let io = DispatchQueue(label: "tukddak.osascript.io", attributes: .concurrent)
        do { try process.run() } catch {
            throw ScriptError.failed(number: nil, message: "osascript 를 띄우지 못했어요")
        }
        group.enter()
        io.async { outData = out.fileHandleForReading.readDataToEndOfFile(); group.leave() }
        group.enter()
        io.async { errData = err.fileHandleForReading.readDataToEndOfFile(); group.leave() }

        if group.wait(timeout: .now() + timeout) == .timedOut {
            process.terminate()
            _ = group.wait(timeout: .now() + 2)
            throw ScriptError.timeout
        }
        process.waitUntilExit()
        if process.terminationStatus != 0 {
            let message = String(decoding: errData, as: UTF8.self).trimmingCharacters(in: .whitespacesAndNewlines)
            throw ScriptError.failed(number: Self.errorNumber(in: message), message: message)
        }
        var text = String(decoding: outData, as: UTF8.self)
        if text.hasSuffix("\n") { text.removeLast() }
        return text
    }

    /// `… (-1743)` 꼴로 끝나는 오류 글에서 번호를 읽는다.
    static func errorNumber(in message: String) -> Int? {
        guard let open = message.lastIndex(of: "("), let close = message.lastIndex(of: ")"), open < close else { return nil }
        return Int(message[message.index(after: open)..<close])
    }
}

public struct NoteSummary: Equatable {
    public let id: String
    public let title: String
    public let folder: String
    public let modified: Date?
    public let snippet: String

    var json: JSONValue {
        ["id": .string(id), "title": .string(title), "folder": .string(folder),
         "modified": modified.map { .string(TimeCodec.format($0)) } ?? .null, "snippet": .string(snippet)]
    }
}

public struct NoteContent: Equatable {
    public let id: String
    public let title: String
    public let folder: String
    public let modified: Date?
    public let text: String
    public let truncated: Bool

    var json: JSONValue {
        ["id": .string(id), "title": .string(title), "folder": .string(folder),
         "modified": modified.map { .string(TimeCodec.format($0)) } ?? .null,
         "text": .string(text), "truncated": .bool(truncated)]
    }
}

/// 애플 메모 앱의 메모를 찾고 읽는다(쓰지 않는다).
public struct NotesService {
    public let runner: ScriptRunning
    public var timeout: TimeInterval = 25
    /// 지운 메모가 잠시 머무는 폴더. 찾기에서 뺀다.
    public static let trashFolders: Set<String> = ["Recently Deleted", "최근 삭제된 항목"]

    public init(runner: ScriptRunning = OsascriptRunner()) {
        self.runner = runner
    }

    public func search(query: String, limit: Int) throws -> [NoteSummary] {
        let limit = max(1, min(limit, OpArgs.maxNotes))
        // 지운 메모를 빼고도 채울 수 있게 넉넉히 받아 온다
        let raw = try call(["search", query, String(limit + 10)])
        var notes: [NoteSummary] = []
        for record in raw.components(separatedBy: NotesScript.recordSeparator).dropFirst() {
            let f = record.components(separatedBy: NotesScript.fieldSeparator)
            guard f.count >= 6 else { continue }
            if Self.trashFolders.contains(f[2]) { continue }
            let locked = f[4] == "true"
            let plain = f[5...].joined(separator: " ")
            notes.append(NoteSummary(
                id: f[0], title: f[1], folder: f[2], modified: Self.date(fromStamp: f[3]),
                snippet: locked ? "(잠긴 메모)" : NotesHTML.snippet(from: plain, title: f[1])))
            if notes.count >= limit { break }
        }
        return notes
    }

    public func read(id: String) throws -> NoteContent {
        let raw = try call(["read", id])
        let f = raw.split(separator: Character(NotesScript.fieldSeparator), maxSplits: 5, omittingEmptySubsequences: false).map(String.init)
        if f.first == "LOCKED" {
            throw DeviceError(.locked, "잠긴 메모라 읽을 수 없어요. 메모 앱에서 잠금을 풀어 주세요.")
        }
        guard f.count == 6 else { throw DeviceError(.failed, "메모 앱의 답을 읽지 못했어요.") }
        let converted = NotesHTML.text(from: f[5])
        return NoteContent(id: f[1], title: f[2], folder: f[3], modified: Self.date(fromStamp: f[4]),
                           text: converted.text, truncated: converted.truncated)
    }

    /// 메모 앱을 제어할 수 있는지 한 번 물어본다(처음이면 macOS 가 권한 창을 띄운다).
    public func probe() throws {
        _ = try call(["probe"])
    }

    /// 스크립트를 돌리고 `OK…` 뒤의 글을 준다. 오류는 서버에 보내는 오류로 바꾼다.
    private func call(_ arguments: [String]) throws -> String {
        let raw: String
        do {
            raw = try runner.run(source: NotesScript.source, arguments: arguments, timeout: timeout)
        } catch ScriptError.timeout {
            throw DeviceError(.failed, "메모 앱이 제때 답하지 않았어요. 잠시 뒤에 다시 해 주세요.")
        } catch ScriptError.failed(let number, _) {
            throw Self.error(forNumber: number)
        }
        if raw.hasPrefix("ERR" + NotesScript.fieldSeparator) {
            let f = raw.components(separatedBy: NotesScript.fieldSeparator)
            throw Self.error(forNumber: f.count > 1 ? Int(f[1]) : nil)
        }
        guard raw.hasPrefix("OK") || raw.hasPrefix("LOCKED") else {
            throw DeviceError(.failed, "메모 앱의 답을 읽지 못했어요.")
        }
        return raw
    }

    static func error(forNumber number: Int?) -> DeviceError {
        switch number {
        case -1743, -1744:
            return DeviceError(.permission, "macOS 가 메모 앱 제어를 막았어요. 시스템 설정 > 개인정보 보호 및 보안 > 자동화에서 뚝딱 조교의 '메모'를 켜 주세요.")
        case -1728, -1719:
            return DeviceError(.notFound, "그런 메모가 없어요.")
        case -1712:
            return DeviceError(.failed, "메모 앱이 제때 답하지 않았어요. 잠시 뒤에 다시 해 주세요.")
        default:
            return DeviceError(.failed, "메모 앱에서 읽지 못했어요\(number.map { " (오류 \($0))" } ?? "").")
        }
    }

    /// 스크립트가 준 `년-월-일-그날의 초`(그 맥의 시각)를 시각으로 바꾼다. 글로 된 날짜는 언어 설정에 따라 달라져서 쓰지 않는다.
    static func date(fromStamp stamp: String, calendar: Calendar = .current) -> Date? {
        let p = stamp.split(separator: "-").compactMap { Int($0) }
        guard p.count == 4 else { return nil }
        var c = DateComponents()
        c.year = p[0]
        c.month = p[1]
        c.day = p[2]
        c.second = p[3]
        return calendar.date(from: c)
    }
}
