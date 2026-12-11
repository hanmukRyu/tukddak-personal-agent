import Foundation

/// 시킨 일 하나를 한 결과.
public enum OpOutcome: Equatable {
    /// `result` 로 답한다
    case result(JSONValue)
    /// 파일 올리기로 답한다(`files.read`)
    case file(name: String, data: Data)
    case failure(DeviceError)
}

public struct HandledOp: Equatable {
    public let outcome: OpOutcome
    /// 한 일의 기록에 남길 짧은 설명(찾은 말, 파일 이름, 일정 제목). 내용은 넣지 않는다.
    public let detail: String
}

/// 서버가 시킨 일을 맥에서 한다. **할 수 있는 일은 `DeviceOp` 에 적힌 것뿐이고, 이 밖의 일은 거절한다.**
/// 꺼 둔 기능은 `not_allowed`, macOS 권한이 없으면 `permission` 으로 답한다.
public final class OperationRouter: @unchecked Sendable {
    public let settings: AppSettings
    public var notes: NotesService
    public var calendar: CalendarService?
    public var contentSearch: ContentSearching?
    public var folderLabeler: (String) -> String

    public init(settings: AppSettings, notes: NotesService = NotesService(), calendar: CalendarService? = nil,
                contentSearch: ContentSearching? = SpotlightContentSearch(),
                folderLabeler: @escaping (String) -> String = FolderScope.displayName) {
        self.settings = settings
        self.notes = notes
        self.calendar = calendar
        self.contentSearch = contentSearch
        self.folderLabeler = folderLabeler
    }

    public func scope() -> FolderScope {
        FolderScope(paths: settings.allowedFolders, labeler: folderLabeler)
    }

    /// 지금 쓸 수 있는 것. `hello` 로 서버에 알린다.
    public func capabilities() -> DeviceCapabilities {
        DeviceCapabilities(
            folders: scope().labels,
            notes: settings.notesEnabled,
            // 캘린더는 권한까지 받아야 쓸 수 있다(사본을 보내지 못하면 서버의 캘린더가 비어 버린다)
            calendar: settings.calendarEnabled && calendar?.authorization() == .granted)
    }

    /// 일 하나를 한다. 오래 걸릴 수 있다(폴더 훑기, 메모 앱). 던지지 않고 결과로 답한다.
    public func handle(_ request: DeviceRequest) -> HandledOp {
        guard let op = request.op else {
            return HandledOp(outcome: .failure(DeviceError(.unsupported, "이 맥 앱이 모르는 일이에요: \(request.opName.prefix(60))")),
                             detail: String(request.opName.prefix(60)))
        }
        var detail = ""
        do {
            let outcome = try perform(op, args: request.args, detail: &detail)
            return HandledOp(outcome: outcome, detail: detail)
        } catch let e as DeviceError {
            return HandledOp(outcome: .failure(e), detail: detail)
        } catch let e as ScopeError {
            return HandledOp(outcome: .failure(e.deviceError), detail: detail)
        } catch {
            return HandledOp(outcome: .failure(DeviceError(.failed, "하지 못했어요.")), detail: detail)
        }
    }

    private func perform(_ op: DeviceOp, args: JSONValue, detail: inout String) throws -> OpOutcome {
        // 꺼 둔 기능과 권한은 인자를 풀기 전에 본다(무엇을 보냈든 같은 답이 나가게)
        switch op {
        case .filesSearch:
            detail = args["query"]?.stringValue.map { "'\($0)'" } ?? "최근 파일"
            let service = try files()
            let a = try OpArgs.filesSearch(args)
            detail = [a.query.map { "'\($0)'" } ?? "최근 파일", a.folder.map { "(\($0))" }, a.content ? "내용 포함" : nil]
                .compactMap { $0 }.joined(separator: " ")
            return .result(try service.search(a).json)

        case .filesRead:
            detail = ((args["path"]?.stringValue ?? "") as NSString).lastPathComponent
            let service = try files()
            let file = try service.read(try OpArgs.filesRead(args))
            detail = file.name
            return .file(name: file.name, data: file.data)

        case .notesSearch:
            detail = args["query"]?.stringValue.map { "'\($0)'" } ?? "최근 메모"
            try requireNotes()
            let a = try OpArgs.notesSearch(args)
            detail = a.query.isEmpty ? "최근 메모" : "'\(a.query)'"
            let found = try notes.search(query: a.query, limit: a.limit)
            return .result(["notes": .array(found.map(\.json))])

        case .notesRead:
            detail = "메모"
            try requireNotes()
            let note = try notes.read(id: try OpArgs.notesRead(args))
            detail = note.title
            return .result(note.json)

        case .calendarList:
            let service = try requireCalendar()
            let a = try OpArgs.calendarList(args)
            detail = "\(Self.day(a.start)) ~ \(Self.day(a.end))"
            let events = try service.list(start: a.start, end: a.end)
            return .result(["events": .array(events.map { $0.contractJSON() })])

        case .calendarAdd:
            detail = args["summary"]?.stringValue ?? "일정"
            let service = try requireCalendar()
            let a = try OpArgs.calendarAdd(args)
            detail = "\(a.summary) (\(Self.minute(a.start)))"
            let event = try service.add(a)
            return .result(["event": event.contractJSON()])

        case .calendarUpdate:
            detail = args["summary"]?.stringValue ?? "일정"
            let service = try requireCalendar()
            let event = try service.update(try OpArgs.calendarUpdate(args))
            detail = "\(event.title) (\(Self.minute(event.start)))"
            return .result(["event": event.contractJSON()])

        case .calendarDelete:
            detail = "일정"
            let service = try requireCalendar()
            let a = try OpArgs.calendarDelete(args)
            let event = try service.delete(eid: a.eid, occurrence: a.occurrence)
            detail = "\(event.title) (\(Self.minute(event.start)))"
            return .result(["deleted": true])
        }
    }

    private func files() throws -> FileService {
        let scope = scope()
        guard !scope.folders.isEmpty else {
            throw DeviceError(.notAllowed, "허락한 폴더가 없어요. 맥 앱의 설정에서 폴더를 더해 주세요.")
        }
        return FileService(scope: scope, contentSearch: contentSearch)
    }

    private func requireNotes() throws {
        guard settings.notesEnabled else {
            throw DeviceError(.notAllowed, "메모가 꺼져 있어요. 맥 앱의 설정에서 메모를 켜 주세요.")
        }
    }

    private func requireCalendar() throws -> CalendarService {
        guard settings.calendarEnabled, let calendar else {
            throw DeviceError(.notAllowed, "캘린더가 꺼져 있어요. 맥 앱의 설정에서 캘린더를 켜 주세요.")
        }
        try calendar.requireAccess()
        return calendar
    }

    private static func day(_ d: Date) -> String {
        let f = DateFormatter()
        f.locale = Locale(identifier: "ko_KR")
        f.dateFormat = "M월 d일"
        return f.string(from: d)
    }

    private static func minute(_ d: Date) -> String {
        let f = DateFormatter()
        f.locale = Locale(identifier: "ko_KR")
        f.dateFormat = "M월 d일 HH:mm"
        return f.string(from: d)
    }
}
