import CoreServices
import Foundation

/// 찾은 파일 하나. 서버에는 `path`(허락한 폴더 이름부터의 경로)만 나간다.
public struct FoundFile: Equatable {
    public let path: String
    public let name: String
    public let size: Int
    public let modified: Date

    var json: JSONValue {
        ["path": .string(path), "name": .string(name), "size": .number(Double(size)), "modified": .string(TimeCodec.format(modified))]
    }
}

/// 내용으로 찾는 길. 진짜는 Spotlight, 테스트는 가짜를 쓴다.
public protocol ContentSearching {
    /// `roots`(실제 위치) 아래에서 내용에 `words` 가 모두 든 파일의 경로를 준다. 색인을 쓸 수 없으면 nil.
    func paths(containing words: [String], under roots: [String], limit: Int) -> [String]?
}

/// 허락한 폴더 안에서 파일을 찾고 읽는다.
public struct FileService {
    /// 서버의 `materials.MAX_BYTES` 와 같다.
    public static let maxBytes = 12 * 1024 * 1024

    public let scope: FolderScope
    public var contentSearch: ContentSearching?
    /// 폴더를 훑는 데 쓰는 시간의 한도. 넘으면 그때까지 찾은 것을 주고 `truncated` 로 알린다.
    public var timeBudget: TimeInterval = 10
    public var maxVisited = 300_000

    public init(scope: FolderScope, contentSearch: ContentSearching? = SpotlightContentSearch()) {
        self.scope = scope
        self.contentSearch = contentSearch
    }

    public struct SearchResult: Equatable {
        public let files: [FoundFile]
        public let truncated: Bool

        public var json: JSONValue {
            ["files": .array(files.map(\.json)), "truncated": .bool(truncated)]
        }
    }

    // MARK: 찾기

    public func search(_ args: OpArgs.FilesSearch) throws -> SearchResult {
        guard !scope.folders.isEmpty else {
            throw DeviceError(.notAllowed, "허락한 폴더가 없어요. 맥 앱의 설정에서 폴더를 더해 주세요.")
        }
        var roots: [String]
        if let folder = args.folder {
            let resolved: FolderScope.Resolved
            do { resolved = try scope.resolve(folder) } catch let e as ScopeError { throw e.deviceError }
            guard resolved.isDirectory else { throw DeviceError(.notFound, "폴더가 아니에요: \(folder)") }
            roots = [resolved.realPath]
        } else {
            roots = scope.folders.map(\.realPath)
        }
        // 겹친 폴더를 두 번 훑지 않는다
        roots = roots.filter { r in !roots.contains { $0 != r && FolderScope.isInside(r, $0) } }

        let words = Self.words(args.query)
        let limit = max(1, min(args.limit, OpArgs.maxFiles))
        var seen: Set<String> = []
        var truncated = false

        // 이름으로 찾기(찾는 말이 없으면 전부). 먼저 훑으면서 후보만 모으고, 최근에 고친 것부터 울타리를 확인한다
        // (폴더에 파일이 수만 개여도 확인은 내보낼 만큼만 한다).
        var candidates: [(path: String, modified: Date)] = []
        let deadline = Date().addingTimeInterval(timeBudget)
        var visited = 0
        walk: for root in roots {
            guard let e = FileManager.default.enumerator(
                at: URL(fileURLWithPath: root, isDirectory: true),
                includingPropertiesForKeys: [.isRegularFileKey, .isSymbolicLinkKey, .contentModificationDateKey, .fileSizeKey],
                options: [.skipsHiddenFiles, .skipsPackageDescendants]) else { continue }
            for case let url as URL in e {
                visited += 1
                if visited > maxVisited || (visited % 512 == 0 && Date() > deadline) {
                    truncated = true
                    break walk
                }
                guard words.isEmpty || Self.matches(name: url.lastPathComponent, words: words),
                      let v = try? url.resourceValues(forKeys: [.isRegularFileKey, .isSymbolicLinkKey, .contentModificationDateKey]),
                      v.isRegularFile == true, v.isSymbolicLink != true else { continue }
                candidates.append((url.path, v.contentModificationDate ?? Date(timeIntervalSince1970: 0)))
            }
        }
        candidates.sort { $0.modified > $1.modified }
        var files: [FoundFile] = []
        for candidate in candidates {
            if files.count >= limit {
                truncated = true
                break
            }
            guard let file = found(at: candidate.path) else { continue }
            if seen.insert(file.path).inserted { files.append(file) }
        }

        // 내용으로 찾기. 이름으로 찾은 것 뒤에 붙인다.
        if args.content, !words.isEmpty, files.count < limit {
            var hits = contentSearch?.paths(containing: words, under: roots, limit: 200) ?? []
            if hits.isEmpty {
                // Spotlight 로 찾지 못하면(색인이 없거나 꺼져 있으면) 글 파일을 직접 열어 본다
                hits = PlainTextContentSearch().paths(containing: words, under: roots, limit: 200) ?? []
            }
            var byContent: [FoundFile] = []
            for raw in hits {
                // 색인이 준 경로도 울타리를 다시 지난다
                guard let real = FolderScope.realPath(raw), let file = found(at: real) else { continue }
                if seen.insert(file.path).inserted { byContent.append(file) }
            }
            byContent.sort { $0.modified > $1.modified }
            if files.count + byContent.count > limit { truncated = true }
            files.append(contentsOf: byContent.prefix(limit - files.count))
        }

        return SearchResult(files: files, truncated: truncated)
    }

    /// 울타리 안의 보통 파일이면 내보낼 모양으로 바꾼다. 심볼릭 링크는 찾기에서 뺀다.
    private func found(at path: String) -> FoundFile? {
        let url = URL(fileURLWithPath: path)
        guard let v = try? url.resourceValues(forKeys: [.isRegularFileKey, .isSymbolicLinkKey, .contentModificationDateKey, .fileSizeKey]),
              v.isRegularFile == true, v.isSymbolicLink != true,
              let contract = scope.contractPath(forRealPath: path) else { return nil }
        return FoundFile(
            path: contract,
            name: url.lastPathComponent.precomposedStringWithCanonicalMapping,
            size: v.fileSize ?? 0,
            modified: v.contentModificationDate ?? Date(timeIntervalSince1970: 0))
    }

    static func words(_ query: String?) -> [String] {
        (query ?? "").split(whereSeparator: { $0.isWhitespace }).map { FolderScope.fold(String($0)) }.filter { !$0.isEmpty }
    }

    /// 찾는 말을 띄어쓰기로 나눠, 이름에 모두 들어 있으면 맞는 것으로 본다.
    static func matches(name: String, words: [String]) -> Bool {
        let n = FolderScope.fold(name)
        return words.allSatisfy { n.contains($0) }
    }

    // MARK: 읽기

    public struct ReadFile: Equatable {
        public let name: String
        public let data: Data
    }

    public func read(_ contractPath: String) throws -> ReadFile {
        let resolved: FolderScope.Resolved
        do { resolved = try scope.resolve(contractPath) } catch let e as ScopeError { throw e.deviceError }
        guard !resolved.isDirectory else { throw DeviceError(.notFound, "폴더는 읽을 수 없어요. 파일을 골라 주세요.") }
        let data = try Self.readChecked(realPath: resolved.realPath, maxBytes: Self.maxBytes)
        let name = (resolved.realPath as NSString).lastPathComponent.precomposedStringWithCanonicalMapping
        return ReadFile(name: name, data: data)
    }

    /// 확인한 그 파일을 읽는다. 확인과 읽기 사이에 파일이 심볼릭 링크로 바뀌어도 따라가지 않는다.
    static func readChecked(realPath: String, maxBytes: Int) throws -> Data {
        let fd = open(realPath, O_RDONLY | O_NOFOLLOW | O_NONBLOCK)
        guard fd >= 0 else {
            if errno == ENOENT { throw DeviceError(.notFound, "그런 파일이 없어요.") }
            if errno == EACCES || errno == EPERM {
                throw DeviceError(.permission, "macOS 가 이 파일을 읽지 못하게 막았어요. 시스템 설정 > 개인정보 보호 및 보안 > 파일 및 폴더에서 뚝딱 조교를 허용해 주세요.")
            }
            throw DeviceError(.notAllowed, "읽을 수 없는 파일이에요.")
        }
        defer { close(fd) }
        var opened = [CChar](repeating: 0, count: Int(MAXPATHLEN))
        guard fcntl(fd, F_GETPATH, &opened) == 0, String(cString: opened) == realPath else {
            throw DeviceError(.notAllowed, "허락한 폴더 밖이에요.")
        }
        var st = stat()
        guard fstat(fd, &st) == 0, (st.st_mode & S_IFMT) == S_IFREG else {
            throw DeviceError(.notAllowed, "읽을 수 없는 파일이에요.")
        }
        guard st.st_size <= maxBytes else {
            throw DeviceError(.tooBig, "파일이 너무 커요(\(maxBytes / 1024 / 1024)MB 까지 읽을 수 있어요).")
        }
        let handle = FileHandle(fileDescriptor: fd, closeOnDealloc: false)
        do {
            let data = try handle.readToEnd() ?? Data()
            guard data.count <= maxBytes else {
                throw DeviceError(.tooBig, "파일이 너무 커요(\(maxBytes / 1024 / 1024)MB 까지 읽을 수 있어요).")
            }
            return data
        } catch let e as DeviceError {
            throw e
        } catch {
            throw DeviceError(.failed, "파일을 읽지 못했어요.")
        }
    }
}

// MARK: - 내용으로 찾기

/// Spotlight 가 색인한 파일의 내용에서 찾는다. 한글 파일은 그 맥에 한글이 깔려 있어야 색인된다.
public struct SpotlightContentSearch: ContentSearching {
    public init() {}

    /// Spotlight 질의 글에 넣을 수 있게 따옴표·역슬래시·별표를 푼다.
    static func escape(_ word: String) -> String {
        var out = ""
        for ch in word {
            if ch == "\\" || ch == "\"" || ch == "'" || ch == "*" { out.append("\\") }
            out.append(ch)
        }
        return out
    }

    static func queryString(words: [String]) -> String {
        words.map { "kMDItemTextContent == \"*\(escape($0))*\"cd" }.joined(separator: " && ")
    }

    public func paths(containing words: [String], under roots: [String], limit: Int) -> [String]? {
        guard !words.isEmpty, !roots.isEmpty,
              let query = MDQueryCreate(kCFAllocatorDefault, Self.queryString(words: words) as CFString, nil, nil) else { return nil }
        MDQuerySetSearchScope(query, roots as CFArray, 0)
        MDQuerySetMaxCount(query, limit)
        guard MDQueryExecute(query, CFOptionFlags(kMDQuerySynchronous.rawValue)) else { return nil }
        var out: [String] = []
        for i in 0..<MDQueryGetResultCount(query) {
            guard let raw = MDQueryGetResultAtIndex(query, i) else { continue }
            let item = Unmanaged<MDItem>.fromOpaque(raw).takeUnretainedValue()
            if let path = MDItemCopyAttribute(item, kMDItemPath) as? String { out.append(path) }
        }
        return out
    }
}

/// Spotlight 를 쓸 수 없을 때의 대신 길: 글 파일(txt, md, csv 등)만 직접 열어 본다.
public struct PlainTextContentSearch: ContentSearching {
    public static let extensions: Set<String> = ["txt", "md", "markdown", "csv", "tsv", "json", "html", "htm", "xml", "tex", "srt"]
    public var maxFileBytes = 1024 * 1024
    public var timeBudget: TimeInterval = 5

    public init() {}

    public func paths(containing words: [String], under roots: [String], limit: Int) -> [String]? {
        let deadline = Date().addingTimeInterval(timeBudget)
        var out: [String] = []
        for root in roots {
            guard let e = FileManager.default.enumerator(
                at: URL(fileURLWithPath: root, isDirectory: true),
                includingPropertiesForKeys: [.isRegularFileKey, .fileSizeKey],
                options: [.skipsHiddenFiles, .skipsPackageDescendants]) else { continue }
            for case let url as URL in e {
                if out.count >= limit || Date() > deadline { return out }
                guard Self.extensions.contains(url.pathExtension.lowercased()),
                      let v = try? url.resourceValues(forKeys: [.isRegularFileKey, .fileSizeKey]),
                      v.isRegularFile == true, (v.fileSize ?? 0) <= maxFileBytes,
                      let data = try? Data(contentsOf: url),
                      let text = String(data: data, encoding: .utf8) ?? String(data: data, encoding: .utf16) else { continue }
                let folded = FolderScope.fold(text)
                if words.allSatisfy({ folded.contains($0) }) { out.append(url.path) }
            }
        }
        return out
    }
}
