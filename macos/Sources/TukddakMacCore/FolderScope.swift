import Foundation

/// 허락한 폴더 하나. 서버에는 `label` 로만 알려진다(경로는 나가지 않는다).
public struct AllowedFolder: Equatable, Sendable {
    public let label: String
    /// 심볼릭 링크를 다 푼 실제 위치
    public let realPath: String
}

public enum ScopeError: Error, Equatable {
    case notAllowed(String)
    case notFound(String)

    public var deviceError: DeviceError {
        switch self {
        case .notAllowed(let m): return DeviceError(.notAllowed, m)
        case .notFound(let m): return DeviceError(.notFound, m)
        }
    }
}

/// 비서가 닿을 수 있는 파일의 울타리.
///
/// - 허락한 폴더 아래만. 경로는 심볼릭 링크를 풀어 실제 위치로 바꾼 뒤에 본다.
/// - `..` 이 든 경로는 풀어 보지도 않고 거절한다.
/// - 점으로 시작하거나 숨김 표시가 된 파일·폴더, 꾸러미(`.app` 등) 안은 허락한 폴더 안에 있어도 닿지 못한다.
public struct FolderScope: Sendable {
    public let folders: [AllowedFolder]

    /// - Parameters:
    ///   - paths: 허락한 폴더의 절대 경로. 없는 폴더는 뺀다.
    ///   - labeler: 폴더의 이름을 정한다. 기본은 Finder 에 보이는 이름("문서", "다운로드").
    public init(paths: [String], labeler: (String) -> String = FolderScope.displayName) {
        var out: [AllowedFolder] = []
        var used: Set<String> = []
        var seen: Set<String> = []
        for raw in paths {
            guard raw.hasPrefix("/"), let real = Self.realPath(raw), Self.isDirectory(real), !seen.contains(real) else { continue }
            seen.insert(real)
            let base = Self.cleanLabel(labeler(raw))
            var label = base
            var n = 2
            while used.contains(Self.fold(label)) {
                label = "\(base) \(n)"
                n += 1
            }
            used.insert(Self.fold(label))
            out.append(AllowedFolder(label: label, realPath: real))
        }
        folders = out
    }

    public var labels: [String] { folders.map(\.label) }

    public static func displayName(_ path: String) -> String {
        FileManager.default.displayName(atPath: path)
    }

    // MARK: 서버가 준 경로 → 실제 위치

    public struct Resolved: Equatable {
        public let realPath: String
        public let folder: AllowedFolder
        public let isDirectory: Bool
    }

    /// `문서/시험지/3과 본문.pdf` 꼴의 경로를 실제 위치로 바꾼다. 울타리 밖이면 던진다.
    public func resolve(_ contractPath: String) throws -> Resolved {
        guard !folders.isEmpty else {
            throw ScopeError.notAllowed("허락한 폴더가 없어요. 맥 앱의 설정에서 폴더를 더해 주세요.")
        }
        let parts = contractPath.split(separator: "/", omittingEmptySubsequences: true).map(String.init)
        guard let first = parts.first else { throw ScopeError.notAllowed("경로가 비어 있어요.") }
        if contractPath.contains("\0") { throw ScopeError.notAllowed("읽을 수 없는 경로예요.") }
        let rest = Array(parts.dropFirst())
        for part in rest {
            if part == ".." || part == "." { throw ScopeError.notAllowed("허락한 폴더 밖으로 나가는 경로예요.") }
            if part.hasPrefix(".") { throw ScopeError.notAllowed("숨긴 파일과 폴더는 읽지 않아요.") }
        }
        guard let folder = folders.first(where: { Self.fold($0.label) == Self.fold(first) }) else {
            throw ScopeError.notAllowed("허락한 폴더가 아니에요: \(first)")
        }
        let joined = rest.reduce(folder.realPath) { ($0 as NSString).appendingPathComponent($1) }
        guard let real = Self.realPath(joined) else {
            throw ScopeError.notFound("그런 파일이 없어요: \(contractPath)")
        }
        let owner = try check(realPath: real)
        return Resolved(realPath: real, folder: owner, isDirectory: Self.isDirectory(real))
    }

    /// 실제 위치가 울타리 안인지 본다. 안이면 그 위치를 품은 허락한 폴더를 준다.
    @discardableResult
    public func check(realPath real: String) throws -> AllowedFolder {
        // 가장 깊은 폴더부터 본다(허락한 폴더가 겹쳐 있을 때)
        let owners = folders.filter { Self.isInside(real, $0.realPath) }.sorted { $0.realPath.count > $1.realPath.count }
        guard let owner = owners.first else {
            throw ScopeError.notAllowed("허락한 폴더 밖이에요.")
        }
        let relative = Self.components(real).dropFirst(Self.components(owner.realPath).count)
        var walk = owner.realPath
        for (i, name) in relative.enumerated() {
            walk = (walk as NSString).appendingPathComponent(name)
            if name.hasPrefix(".") || Self.isHidden(walk) {
                throw ScopeError.notAllowed("숨긴 파일과 폴더는 읽지 않아요.")
            }
            let isLast = i == relative.count - 1
            if Self.isPackage(walk) {
                throw ScopeError.notAllowed(isLast ? "꾸러미(앱 등)는 읽지 않아요." : "꾸러미(앱 등) 안은 읽지 않아요.")
            }
        }
        return owner
    }

    /// 울타리 안의 실제 위치를 서버에 내보내는 꼴(`문서/시험지/3과 본문.pdf`)로 바꾼다. 울타리 밖이면 nil.
    public func contractPath(forRealPath real: String) -> String? {
        guard let owner = try? check(realPath: real) else { return nil }
        let relative = Self.components(real).dropFirst(Self.components(owner.realPath).count)
        return ([owner.label] + relative).joined(separator: "/").precomposedStringWithCanonicalMapping
    }

    // MARK: 도우미

    /// 심볼릭 링크를 모두 푼 위치. 없는 경로면 nil. (`URL.resolvingSymlinksInPath` 는 `/private` 을 떼어 내서 쓰지 않는다.)
    public static func realPath(_ path: String) -> String? {
        guard let p = realpath(path, nil) else { return nil }
        defer { free(p) }
        return String(cString: p)
    }

    static func components(_ path: String) -> [String] {
        path.split(separator: "/", omittingEmptySubsequences: true).map(String.init)
    }

    static func isInside(_ path: String, _ root: String) -> Bool {
        let p = components(path), r = components(root)
        return p.count >= r.count && Array(p.prefix(r.count)) == r
    }

    static func isDirectory(_ path: String) -> Bool {
        var isDir: ObjCBool = false
        return FileManager.default.fileExists(atPath: path, isDirectory: &isDir) && isDir.boolValue
    }

    static func isHidden(_ path: String) -> Bool {
        (try? URL(fileURLWithPath: path).resourceValues(forKeys: [.isHiddenKey]).isHidden) ?? false
    }

    static func isPackage(_ path: String) -> Bool {
        (try? URL(fileURLWithPath: path).resourceValues(forKeys: [.isPackageKey]).isPackage) ?? false
    }

    /// 이름을 견줄 때 쓰는 꼴(한글 자모 풀림과 대소문자를 가리지 않는다).
    static func fold(_ s: String) -> String {
        s.precomposedStringWithCanonicalMapping.lowercased()
    }

    static func cleanLabel(_ s: String) -> String {
        let t = s.replacingOccurrences(of: "/", with: ":").trimmingCharacters(in: .whitespacesAndNewlines)
            .precomposedStringWithCanonicalMapping
        return t.isEmpty ? "폴더" : t
    }
}
