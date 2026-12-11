import Foundation

/// 앱 설정. 모두 UserDefaults(`com.tukddak.jogyo.mac`)에 있어서 `defaults write` 로도 바꿀 수 있다(README).
public final class AppSettings: @unchecked Sendable {
    public enum Key {
        public static let serverURL = "serverURL"
        public static let allowedFolders = "allowedFolders"
        public static let notesEnabled = "notesEnabled"
        public static let calendarEnabled = "calendarEnabled"
        public static let paused = "paused"
        public static let disconnected = "disconnected"
        public static let deviceId = "deviceId"
    }

    /// 앱에 서버 주소가 들어 있지 않을 때 쓰는 내 컴퓨터의 서버(개발용)
    public static let localServerURL = URL(string: "http://localhost:8787")!
    /// 빌드할 때 앱에 넣는 서버 주소의 이름(Info.plist). `scripts/build-app.sh` 가 `SERVER_URL` 을 여기에 적는다.
    public static let bundledServerURLKey = "TukddakServerURL"
    /// 설정에 서버 주소가 없을 때 쓰는 주소: 앱에 넣어 둔 주소, 없으면 내 컴퓨터의 서버
    public static let defaultServerURL = bundledServerURL(Bundle.main.object(forInfoDictionaryKey: bundledServerURLKey)) ?? localServerURL

    /// Info.plist 에서 읽은 값을 서버 주소로 바꾼다. 글이 아니거나 주소가 아니면 nil.
    public static func bundledServerURL(_ value: Any?) -> URL? {
        (value as? String).flatMap(normalizedServerURL)
    }

    public let defaults: UserDefaults
    /// 이 실행 동안만 쓰는 서버 주소(`--server`). 설정에는 적지 않는다.
    public var serverURLOverride: URL?

    public init(defaults: UserDefaults) {
        self.defaults = defaults
    }

    /// 앱의 설정 저장소. 묶지 않은 실행 파일로 돌 때도 같은 곳을 본다.
    public static func standard() -> AppSettings {
        if Bundle.main.bundleIdentifier == AppInfo.bundleIdentifier {
            return AppSettings(defaults: .standard)
        }
        return AppSettings(defaults: UserDefaults(suiteName: AppInfo.bundleIdentifier) ?? .standard)
    }

    /// 서버 주소. 끝의 `/` 는 뗀다. 읽지 못하는 값이면 기본값이다.
    public var serverURL: URL {
        get {
            if let serverURLOverride { return serverURLOverride }
            guard let raw = defaults.string(forKey: Key.serverURL) else { return Self.defaultServerURL }
            return Self.normalizedServerURL(raw) ?? Self.defaultServerURL
        }
        set { defaults.set(newValue.absoluteString, forKey: Key.serverURL) }
    }

    public static func normalizedServerURL(_ raw: String) -> URL? {
        var s = raw.trimmingCharacters(in: .whitespacesAndNewlines)
        while s.hasSuffix("/") { s.removeLast() }
        guard let url = URL(string: s), let scheme = url.scheme?.lowercased(), scheme == "http" || scheme == "https",
              let host = url.host, !host.isEmpty else { return nil }
        return url
    }

    /// 허락한 폴더의 절대 경로들
    public var allowedFolders: [String] {
        get {
            (defaults.array(forKey: Key.allowedFolders) ?? []).compactMap { $0 as? String }.filter { $0.hasPrefix("/") }
        }
        set { defaults.set(newValue, forKey: Key.allowedFolders) }
    }

    public var notesEnabled: Bool {
        get { defaults.bool(forKey: Key.notesEnabled) }
        set { defaults.set(newValue, forKey: Key.notesEnabled) }
    }

    public var calendarEnabled: Bool {
        get { defaults.bool(forKey: Key.calendarEnabled) }
        set { defaults.set(newValue, forKey: Key.calendarEnabled) }
    }

    /// 잠시 멈춤. 켜져 있으면 시킬 일을 받지 않는다.
    public var paused: Bool {
        get { defaults.bool(forKey: Key.paused) }
        set { defaults.set(newValue, forKey: Key.paused) }
    }

    /// 선생님이 '연결 끊기'를 눌렀다. '다시 연결'을 누를 때까지 서버에 등록하지 않는다.
    public var disconnected: Bool {
        get { defaults.bool(forKey: Key.disconnected) }
        set { defaults.set(newValue, forKey: Key.disconnected) }
    }

    public var deviceId: String? {
        get { defaults.string(forKey: Key.deviceId) }
        set { defaults.set(newValue, forKey: Key.deviceId) }
    }
}
