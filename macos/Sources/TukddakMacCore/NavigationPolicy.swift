import Foundation

/// 창 안에서 지나가게 두는 바깥 주소. **고칠 때는 여기 한 곳만 고친다.**
///
/// 서버 주소가 아닌 링크는 기본 브라우저로 연다. 다만 로그인과 결제 도중에 거치는 주소는 창 안에서 지나가야
/// 끝나고 돌아올 수 있다. 이름이 정확히 같거나, `suffixes` 의 이름으로 끝나는 주소(하위 도메인)를 지나가게 둔다.
public enum PassThroughHosts {
    /// 정확히 이 이름인 주소
    public static let exact: Set<String> = [
        // 카카오 로그인
        "kauth.kakao.com",
        "accounts.kakao.com",
        // 네이버 로그인
        "nid.naver.com",
    ]

    /// 이 이름이거나 이 이름으로 끝나는 주소
    public static let suffixes: [String] = [
        // 뚝딱 로그인(Supabase)의 주소는 여기 적지 않는다. 서버가 알려 주는 그 한 곳(`/api/auth/config` 의 supabase_url)만
        // 앱이 켜질 때 `extraHosts` 에 더한다. `supabase.co` 로 끝나는 주소를 모두 두면 남이 만든 페이지도 창 안에서 열린다.
        // 토스 결제
        "tosspayments.com",
        "toss.im",
    ]

    /// Google 로그인. 앱 안의 웹 화면에서는 Google 이 로그인을 막아서, 가지 않고 알림을 띄운다.
    public static let googleLogin = "accounts.google.com"

    public static let googleLoginNotice = "앱에서는 Google 로그인을 쓸 수 없어요. 카카오·네이버·이메일로 로그인해 주세요."
}

/// 웹 화면이 어디로 가려 할 때 어떻게 할지 정한다(창을 만들지 않고 테스트할 수 있게 떼어 둔 것).
public struct NavigationPolicy: Equatable, Sendable {
    public enum Decision: Equatable, Sendable {
        /// 창 안에서 간다
        case allow
        /// 기본 브라우저로 연다
        case openExternally
        /// Google 로그인: 가지 않고 알린다
        case blockGoogleLogin
        /// 가지 않고 앱의 설정 창을 연다(화면의 '맥 앱 설정 열기' 단추)
        case openSettings
        /// 가지 않는다
        case cancel
    }

    /// 화면이 앱에게 설정 창을 열어 달라고 할 때 가려는 주소. 값은 싣지 않는다: 화면이 앱에게 시킬 수 있는 일은 이 창을 여는 것 하나다.
    public static let settingsURL = "tukddak-app://settings"

    public var serverURL: URL
    /// 앱이 켜진 뒤에 더한 주소(서버가 알려 준 Supabase 주소)
    public var extraHosts: Set<String>

    public init(serverURL: URL, extraHosts: Set<String> = []) {
        self.serverURL = serverURL
        self.extraHosts = extraHosts
    }

    public func decide(url: URL, isMainFrame: Bool) -> Decision {
        guard let scheme = url.scheme?.lowercased() else { return .cancel }
        switch scheme {
        case "about", "blob", "data":
            return .allow
        case "http", "https":
            break
        case "file", "javascript":
            return .cancel
        case "tukddak-app":
            // 창 전체가 가려 할 때만, 정확히 그 주소일 때만 듣는다
            return isMainFrame && url.absoluteString == Self.settingsURL ? .openSettings : .cancel
        default:
            // mailto:, tel:, 다른 앱을 여는 주소
            return .openExternally
        }
        let host = (url.host ?? "").lowercased()
        // 화면 안의 틀(iframe)은 그대로 둔다(결제 위젯 등). 창 전체가 옮겨 가는 것만 가린다.
        guard isMainFrame else { return .allow }
        if host == PassThroughHosts.googleLogin { return .blockGoogleLogin }
        if isServer(url) || passesThrough(host: host) { return .allow }
        return .openExternally
    }

    /// 서버와 같은 곳(방식·이름·포트가 같다)인지
    public func isServer(_ url: URL) -> Bool {
        url.scheme?.lowercased() == serverURL.scheme?.lowercased()
            && (url.host ?? "").lowercased() == (serverURL.host ?? "").lowercased()
            && Self.port(url) == Self.port(serverURL)
    }

    /// 설정 창을 열어 달라는 부탁을 들어도 되는 쪽인가: 창 전체에 뜬 서버의 화면만이다.
    /// 그 안에 든 남의 틀(결제 위젯 등)이 창 전체를 설정 주소로 보내도 듣지 않는다. `port` 가 0 이면 그 방식의 기본 포트다(WKSecurityOrigin 이 그렇게 준다).
    public func mayAskForSettings(fromMainFrame: Bool, scheme: String, host: String, port: Int) -> Bool {
        guard fromMainFrame else { return false }
        let scheme = scheme.lowercased()
        return scheme == serverURL.scheme?.lowercased()
            && host.lowercased() == (serverURL.host ?? "").lowercased()
            && (port == 0 ? (scheme == "https" ? 443 : 80) : port) == Self.port(serverURL)
    }

    public func passesThrough(host: String) -> Bool {
        let host = host.lowercased()
        guard !host.isEmpty else { return false }
        if PassThroughHosts.exact.contains(host) || extraHosts.contains(host) { return true }
        return PassThroughHosts.suffixes.contains { host == $0 || host.hasSuffix("." + $0) }
    }

    static func port(_ url: URL) -> Int {
        url.port ?? (url.scheme?.lowercased() == "https" ? 443 : 80)
    }
}

/// 받은 파일을 '다운로드' 폴더의 어디에 둘지 정한다.
public enum DownloadNaming {
    /// 서버가 준 이름에서 폴더 부분과 앞의 점을 뗀다.
    public static func sanitized(_ suggested: String) -> String {
        var name = suggested.replacingOccurrences(of: "\\", with: "/").split(separator: "/").last.map(String.init) ?? ""
        name = name.replacingOccurrences(of: ":", with: "-").replacingOccurrences(of: "\0", with: "")
            .trimmingCharacters(in: .whitespacesAndNewlines)
        while name.hasPrefix(".") { name.removeFirst() }
        return name.isEmpty ? "받은 파일" : name
    }

    /// 같은 이름이 있으면 `이름 (2).pdf` 처럼 번호를 붙인다.
    public static func destination(in folder: URL, suggested: String, exists: (URL) -> Bool = { FileManager.default.fileExists(atPath: $0.path) }) -> URL {
        let name = sanitized(suggested)
        let first = folder.appendingPathComponent(name)
        guard exists(first) else { return first }
        let ext = (name as NSString).pathExtension
        let stem = (name as NSString).deletingPathExtension
        for n in 2..<10_000 {
            let candidate = folder.appendingPathComponent(ext.isEmpty ? "\(stem) (\(n))" : "\(stem) (\(n)).\(ext)")
            if !exists(candidate) { return candidate }
        }
        return folder.appendingPathComponent("\(stem) \(UUID().uuidString)" + (ext.isEmpty ? "" : ".\(ext)"))
    }
}
