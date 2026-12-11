import Foundation

/// 서버가 기기 담당에게 돌려주는 답 가운데 따로 다뤄야 하는 것들.
public enum DeviceHTTPError: Error, Equatable {
    /// 401: 로그인이 필요하다
    case unauthorized
    /// 403: 열쇠가 틀렸다(등록된 기기가 아니다)
    case forbidden
    /// 409 `{"detail": "replaced"}`: 다른 기기가 등록됐다.
    /// (409 `{"detail": "unregistered"}` 는 이 맥의 연결이 서버에 없다는 뜻이다. `.status(409, "unregistered")` 로 오고, 기기 담당이 다시 등록한다.)
    case replaced
    /// 413: 파일이 너무 크다
    case tooLarge
    /// 그 밖의 답
    case status(Int, String?)
    /// 서버에 닿지 못했다
    case transport(String)
}

/// `/api/device/*` 와 이야기한다. 설계 문서의 붙임에 적힌 주소와 머리 그대로다.
public final class DeviceClient: @unchecked Sendable {
    public static let sessionCookieName = "pa_session"

    private let session: URLSession
    private let baseURL: () -> URL
    private let identity: DeviceIdentity
    /// 창에서 로그인해 받은 세션 쿠키의 값. 로그인이 없는 서버(내 컴퓨터)에서는 nil 이다.
    private let cookie: () async -> String?
    public var requestTimeout: TimeInterval = 15
    public var uploadTimeout: TimeInterval = 120

    public init(baseURL: @escaping () -> URL, identity: DeviceIdentity, session: URLSession = DeviceClient.makeSession(),
                cookie: @escaping () async -> String? = { nil }) {
        self.baseURL = baseURL
        self.identity = identity
        self.session = session
        self.cookie = cookie
    }

    /// 쿠키를 스스로 저장하거나 보내지 않는 세션. 쿠키는 요청마다 직접 싣는다.
    public static func makeSession(protocolClasses: [AnyClass]? = nil) -> URLSession {
        let config = URLSessionConfiguration.ephemeral
        config.httpCookieStorage = nil
        config.httpShouldSetCookies = false
        config.httpCookieAcceptPolicy = .never
        config.urlCache = nil
        config.requestCachePolicy = .reloadIgnoringLocalCacheData
        config.waitsForConnectivity = false
        if let protocolClasses { config.protocolClasses = protocolClasses }
        return URLSession(configuration: config)
    }

    // MARK: 주소마다

    public func hello(name: String, appVersion: String, paused: Bool, capabilities: DeviceCapabilities) async throws -> HelloResponse {
        let body = HelloRequest(deviceId: identity.deviceId, key: identity.key, name: name, appVersion: appVersion,
                                paused: paused, capabilities: capabilities).encoded()
        // hello 는 세션만으로 된다. 기기 머리는 싣지 않는다(번호와 열쇠는 몸에 있다).
        let (data, _) = try await send("POST", "/api/device/hello", body: body, contentType: "application/json", deviceHeaders: false)
        do { return try HelloResponse.decode(from: data) } catch { throw DeviceHTTPError.status(200, "hello 의 답을 읽지 못했어요") }
    }

    public struct Fetched {
        public let batch: DeviceRequest.Batch
        /// 서버의 지금 시각(답의 Date 머리). 오래된 일을 가릴 때 맥의 시계 대신 쓴다.
        public let serverDate: Date?
    }

    public func fetchRequests() async throws -> Fetched {
        let (data, response) = try await send("GET", "/api/device/requests")
        do {
            return Fetched(batch: try DeviceRequest.decodeBatch(from: data),
                           serverDate: response.value(forHTTPHeaderField: "Date").flatMap(Self.httpDate))
        } catch {
            throw DeviceHTTPError.status(200, "시킬 일의 목록을 읽지 못했어요")
        }
    }

    public func postResult(id: String, payload: Data) async throws {
        _ = try await send("POST", "/api/device/requests/\(Self.pathSegment(id))/result", body: payload, contentType: "application/json")
    }

    /// 파일을 올린 데 대한 서버의 답. 서버가 받지 않는 종류면(옛 한글 파일 등) 200 으로 `{ok: false, message}` 를 주고 그 일을 스스로 끝낸다.
    public struct UploadReply: Equatable, Sendable {
        public let accepted: Bool
        public let message: String?
    }

    /// `files.read` 의 답. 몸이 곧 파일이다.
    @discardableResult
    public func uploadFile(id: String, name: String, data: Data) async throws -> UploadReply {
        let (body, _) = try await send("POST", "/api/device/requests/\(Self.pathSegment(id))/file", query: "name=\(Self.queryValue(name))",
                                       body: data, contentType: "application/octet-stream", timeout: uploadTimeout)
        let json = try? JSONValue.from(data: body)
        return UploadReply(accepted: json?["ok"]?.boolValue != false, message: json?["message"]?.stringValue)
    }

    /// 그 기간의 일정 사본을 통째로 바꾼다. 서버가 받은 개수를 준다.
    @discardableResult
    public func putCalendar(start: Date, end: Date, events: [JSONValue]) async throws -> Int? {
        let body = JSONValue.object([
            "window": ["start": .string(TimeCodec.format(start)), "end": .string(TimeCodec.format(end))],
            "events": .array(events),
        ]).encoded()
        let (data, _) = try await send("PUT", "/api/device/calendar", body: body, contentType: "application/json", timeout: 60)
        return (try? JSONValue.from(data: data))?["count"]?.intValue
    }

    /// 연결을 끊는다(서버가 사본도 지운다).
    public func disconnect() async throws {
        _ = try await send("DELETE", "/api/device")
    }

    // MARK: 보내기

    private func send(_ method: String, _ path: String, query: String? = nil, body: Data? = nil, contentType: String? = nil,
                      deviceHeaders: Bool = true, timeout: TimeInterval? = nil) async throws -> (Data, HTTPURLResponse) {
        guard var components = URLComponents(url: baseURL(), resolvingAgainstBaseURL: false) else {
            throw DeviceHTTPError.transport("서버 주소가 이상해요")
        }
        components.percentEncodedPath = (components.percentEncodedPath.hasSuffix("/") ? String(components.percentEncodedPath.dropLast()) : components.percentEncodedPath) + path
        components.percentEncodedQuery = query
        guard let url = components.url else { throw DeviceHTTPError.transport("서버 주소가 이상해요") }
        var request = URLRequest(url: url)
        request.httpMethod = method
        request.timeoutInterval = timeout ?? requestTimeout
        request.httpShouldHandleCookies = false
        request.setValue("application/json", forHTTPHeaderField: "Accept")
        if let contentType { request.setValue(contentType, forHTTPHeaderField: "Content-Type") }
        if deviceHeaders {
            request.setValue(identity.deviceId, forHTTPHeaderField: "X-Device-Id")
            request.setValue(identity.key, forHTTPHeaderField: "X-Device-Key")
        }
        if let value = await cookie(), !value.isEmpty {
            request.setValue("\(Self.sessionCookieName)=\(value)", forHTTPHeaderField: "Cookie")
        }
        request.httpBody = body

        let data: Data
        let response: URLResponse
        do {
            (data, response) = try await session.data(for: request)
        } catch {
            throw DeviceHTTPError.transport((error as NSError).localizedDescription)
        }
        guard let http = response as? HTTPURLResponse else { throw DeviceHTTPError.transport("서버의 답을 읽지 못했어요") }
        switch http.statusCode {
        case 200..<300: return (data, http)
        case 401: throw DeviceHTTPError.unauthorized
        case 403: throw DeviceHTTPError.forbidden
        case 413: throw DeviceHTTPError.tooLarge
        case 409 where Self.detail(in: data) == "replaced": throw DeviceHTTPError.replaced
        default: throw DeviceHTTPError.status(http.statusCode, Self.detail(in: data))
        }
    }

    static func detail(in data: Data) -> String? {
        (try? JSONValue.from(data: data))?["detail"]?.stringValue
    }

    private static let unreserved = CharacterSet(charactersIn: "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-._~")

    /// 주소의 한 토막으로 쓸 수 있게 바꾼다(`/` 도 바꾼다).
    static func pathSegment(_ s: String) -> String {
        s.addingPercentEncoding(withAllowedCharacters: unreserved) ?? ""
    }

    /// 주소 뒤의 값으로 쓸 수 있게 바꾼다(`+`, `&`, 빈칸도 바꾼다).
    static func queryValue(_ s: String) -> String {
        s.addingPercentEncoding(withAllowedCharacters: unreserved) ?? ""
    }

    static func httpDate(_ s: String) -> Date? {
        let f = DateFormatter()
        f.locale = Locale(identifier: "en_US_POSIX")
        f.timeZone = TimeZone(secondsFromGMT: 0)
        f.dateFormat = "EEE, dd MMM yyyy HH:mm:ss zzz"
        return f.date(from: s)
    }
}
