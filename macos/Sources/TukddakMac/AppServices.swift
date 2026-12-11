import Foundation
import TukddakMacCore

/// 창이 있든 없든 똑같이 쓰는 것들: 설정, 한 일의 기록, 캘린더, 기기 담당.
final class AppServices {
    let settings: AppSettings
    let activity: ActivityLog
    let calendarBackend: EventKitCalendarBackend
    let notes: NotesService
    let router: OperationRouter
    let identity: DeviceIdentityStore.Loaded
    let agent: DeviceAgent
    let deviceName: String

    /// - Parameters:
    ///   - cookie: 창에서 로그인해 받은 세션 쿠키의 값(없으면 nil)
    init(settings: AppSettings = .standard(), cookie: @escaping () async -> String?, hooks: DeviceAgent.Hooks) {
        self.settings = settings
        activity = ActivityLog(fileURL: ActivityLog.defaultFileURL())
        calendarBackend = EventKitCalendarBackend()
        notes = NotesService()
        router = OperationRouter(settings: settings, notes: notes, calendar: CalendarService(backend: calendarBackend))
        identity = DeviceIdentityStore(settings: settings, keyStore: KeychainKeyStore()).load()
        deviceName = Host.current().localizedName ?? "Mac"
        let client = DeviceClient(baseURL: { settings.serverURL }, identity: identity.identity, cookie: cookie)
        agent = DeviceAgent(client: client, router: router, settings: settings, activity: activity,
                            deviceName: deviceName, hooks: hooks)
        let agent = self.agent
        calendarBackend.onChange = { Task { await agent.calendarChanged() } }
    }
}
