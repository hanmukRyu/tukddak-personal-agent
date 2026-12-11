import Foundation

/// 비서가 이 맥에서 한 일 하나. 무엇을 언제 했는지만 남긴다. **파일과 메모의 내용은 남기지 않는다.**
public struct ActivityEntry: Codable, Equatable, Identifiable, Sendable {
    public var id: UUID
    public var time: Date
    /// 일의 종류(`files.read` 등). 모르는 일이면 서버가 보낸 이름 그대로.
    public var op: String
    /// 짧은 설명: 찾은 말, 읽은 파일 이름, 넣은 일정의 제목
    public var detail: String
    public var ok: Bool
    /// 못 했을 때의 오류 코드(`not_allowed` 등)
    public var errorCode: String?

    public init(id: UUID = UUID(), time: Date = Date(), op: String, detail: String, ok: Bool, errorCode: String? = nil) {
        self.id = id
        self.time = time
        self.op = op
        self.detail = detail
        self.ok = ok
        self.errorCode = errorCode
    }

    public var opLabel: String { DeviceOp(rawValue: op)?.label ?? "모르는 일" }
}

/// 최근 200건을 파일 하나에 남긴다(`~/Library/Application Support/com.tukddak.jogyo.mac/activity.json`).
public final class ActivityLog: @unchecked Sendable {
    public static let capacity = 200
    static let maxDetail = 120

    private let fileURL: URL?
    private let lock = NSLock()
    private var entries: [ActivityEntry] = []

    /// - Parameter fileURL: nil 이면 메모리에만 둔다.
    public init(fileURL: URL?) {
        self.fileURL = fileURL
        if let fileURL, let data = try? Data(contentsOf: fileURL) {
            let decoder = JSONDecoder()
            decoder.dateDecodingStrategy = .iso8601
            entries = Array(((try? decoder.decode([ActivityEntry].self, from: data)) ?? []).suffix(Self.capacity))
        }
    }

    public static func defaultFileURL() -> URL? {
        guard let base = FileManager.default.urls(for: .applicationSupportDirectory, in: .userDomainMask).first else { return nil }
        return base.appendingPathComponent(AppInfo.bundleIdentifier, isDirectory: true).appendingPathComponent("activity.json")
    }

    public func append(_ entry: ActivityEntry) {
        var e = entry
        e.detail = Self.clip(e.detail)
        lock.lock()
        entries.append(e)
        if entries.count > Self.capacity { entries.removeFirst(entries.count - Self.capacity) }
        let snapshot = entries
        lock.unlock()
        save(snapshot)
    }

    /// 최근 것이 앞에 온다.
    public func recent() -> [ActivityEntry] {
        lock.lock()
        defer { lock.unlock() }
        return entries.reversed()
    }

    public func clear() {
        lock.lock()
        entries = []
        lock.unlock()
        save([])
    }

    /// 한 줄로, 길지 않게.
    static func clip(_ s: String) -> String {
        let oneLine = s.split(whereSeparator: \.isNewline).joined(separator: " ")
        return oneLine.count > maxDetail ? String(oneLine.prefix(maxDetail)) + "…" : oneLine
    }

    private func save(_ snapshot: [ActivityEntry]) {
        guard let fileURL else { return }
        let encoder = JSONEncoder()
        encoder.dateEncodingStrategy = .iso8601
        guard let data = try? encoder.encode(snapshot) else { return }
        try? FileManager.default.createDirectory(at: fileURL.deletingLastPathComponent(), withIntermediateDirectories: true)
        try? data.write(to: fileURL, options: .atomic)
    }
}
