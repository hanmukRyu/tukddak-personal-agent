import Foundation
import Security

/// 이 맥이 누구인지: 기기 번호와 열쇠. 열쇠는 키체인에 두고 서버에는 해시만 있다.
public struct DeviceIdentity: Equatable, Sendable {
    public let deviceId: String
    public let key: String

    public init(deviceId: String, key: String) {
        self.deviceId = deviceId
        self.key = key
    }
}

/// 열쇠를 두는 곳. 진짜는 키체인, 테스트는 메모리.
public protocol KeyStore {
    func read(account: String) -> String?
    @discardableResult func write(_ key: String, account: String) -> Bool
    func delete(account: String)
}

public final class InMemoryKeyStore: KeyStore {
    private var items: [String: String] = [:]
    public init() {}
    public func read(account: String) -> String? { items[account] }
    public func write(_ key: String, account: String) -> Bool { items[account] = key; return true }
    public func delete(account: String) { items[account] = nil }
}

/// 로그인 키체인의 일반 암호 항목(서비스 `com.tukddak.jogyo.mac`, 계정은 기기 번호).
///
/// 키체인은 항목을 만든 앱의 서명만 믿는다. 임시 서명은 빌드할 때마다 달라져서, 다시 빌드한 앱이 읽으려 하면
/// macOS 가 암호 창을 띄운다. 그 창을 띄우지 않고 읽기를 그만둔다(`interactionAllowed: false`).
/// 그러면 `DeviceIdentityStore` 가 열쇠를 새로 만들어 다시 등록한다.
public struct KeychainKeyStore: KeyStore {
    public let service: String

    public init(service: String = AppInfo.bundleIdentifier) {
        self.service = service
    }

    /// 이 프로세스가 키체인 창을 띄우지 않게 한다. 앱이 켜질 때 한 번 부른다.
    public static func disableKeychainPrompts() {
        SecKeychainSetUserInteractionAllowed(false)
    }

    private func base(_ account: String) -> [String: Any] {
        [kSecClass as String: kSecClassGenericPassword, kSecAttrService as String: service, kSecAttrAccount as String: account]
    }

    public func read(account: String) -> String? {
        var query = base(account)
        query[kSecReturnData as String] = true
        query[kSecMatchLimit as String] = kSecMatchLimitOne
        var out: CFTypeRef?
        guard SecItemCopyMatching(query as CFDictionary, &out) == errSecSuccess, let data = out as? Data,
              let key = String(data: data, encoding: .utf8), !key.isEmpty else { return nil }
        return key
    }

    public func write(_ key: String, account: String) -> Bool {
        delete(account: account)
        var item = base(account)
        item[kSecValueData as String] = Data(key.utf8)
        item[kSecAttrLabel as String] = "뚝딱 조교 기기 열쇠"
        return SecItemAdd(item as CFDictionary, nil) == errSecSuccess
    }

    public func delete(account: String) {
        let status = SecItemDelete(base(account) as CFDictionary)
        guard status != errSecSuccess, status != errSecItemNotFound else { return }
        // 다른 서명(다시 빌드하기 전의 앱)이 만든 항목은 위의 길로는 지워지지 않는다. 항목을 직접 가리켜 지운다
        // (`security delete-generic-password` 가 쓰는 길). 읽지 못하게 된 옛 열쇠가 키체인에 쌓이지 않게 하려는 것이다.
        var query = base(account)
        query[kSecReturnRef as String] = true
        query[kSecMatchLimit as String] = kSecMatchLimitOne
        var out: CFTypeRef?
        guard SecItemCopyMatching(query as CFDictionary, &out) == errSecSuccess, let ref = out,
              CFGetTypeID(ref) == SecKeychainItemGetTypeID() else { return }
        SecKeychainItemDelete(ref as! SecKeychainItem)
    }
}

public final class DeviceIdentityStore {
    private let settings: AppSettings
    private let keyStore: KeyStore

    public init(settings: AppSettings, keyStore: KeyStore) {
        self.settings = settings
        self.keyStore = keyStore
    }

    public struct Loaded: Equatable {
        public let identity: DeviceIdentity
        /// 이번에 새로 만들었는지
        public let created: Bool
        /// 열쇠를 키체인에 두지 못했는지(이 실행 동안만 쓴다)
        public let ephemeral: Bool
    }

    /// 있던 번호와 열쇠를 읽는다. 없거나 열쇠를 읽지 못하면 새로 만든다(서버에는 `hello` 로 다시 등록된다).
    public func load() -> Loaded {
        if let id = settings.deviceId, !id.isEmpty, let key = keyStore.read(account: id) {
            return Loaded(identity: DeviceIdentity(deviceId: id, key: key), created: false, ephemeral: false)
        }
        if let old = settings.deviceId, !old.isEmpty { keyStore.delete(account: old) }
        let identity = DeviceIdentity(deviceId: UUID().uuidString.lowercased(), key: Self.randomKey())
        let stored = keyStore.write(identity.key, account: identity.deviceId)
        if stored { settings.deviceId = identity.deviceId }
        return Loaded(identity: identity, created: true, ephemeral: !stored)
    }

    /// 무작위 32바이트를 주소에 써도 되는 글자로 적은 것.
    static func randomKey() -> String {
        var bytes = [UInt8](repeating: 0, count: 32)
        if SecRandomCopyBytes(kSecRandomDefault, bytes.count, &bytes) != errSecSuccess {
            var rng = SystemRandomNumberGenerator()
            bytes = bytes.map { _ in UInt8.random(in: 0...255, using: &rng) }
        }
        return Data(bytes).base64EncodedString()
            .replacingOccurrences(of: "+", with: "-").replacingOccurrences(of: "/", with: "_").replacingOccurrences(of: "=", with: "")
    }
}
