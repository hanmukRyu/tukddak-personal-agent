import AppKit
import SwiftUI
import TukddakMacCore

/// 메모 앱을 제어할 권한이 있는지.
enum NotesPermission: Equatable {
    case unknown
    case checking
    case granted
    case denied
    case notAsked
    /// 메모 앱이 꺼져 있어 묻지 못했다
    case notesNotRunning

    var label: String {
        switch self {
        case .unknown: return "아직 확인하지 않았어요"
        case .checking: return "확인하는 중이에요…"
        case .granted: return "허용됨"
        case .denied: return "macOS 가 막고 있어요"
        case .notAsked: return "아직 권한을 묻지 않았어요"
        case .notesNotRunning: return "메모 앱이 꺼져 있어 확인하지 못했어요"
        }
    }

    /// 창을 띄우지 않고 지금 상태만 본다. 메모 앱이 켜져 있어야 알 수 있다.
    static func current() -> NotesPermission {
        let target = NSAppleEventDescriptor(bundleIdentifier: "com.apple.Notes")
        guard let desc = target.aeDesc else { return .unknown }
        let status = AEDeterminePermissionToAutomateTarget(desc, typeWildCard, typeWildCard, false)
        switch Int(status) {
        case Int(noErr): return .granted
        case -1743: return .denied
        case -1744: return .notAsked
        case -600: return .notesNotRunning
        default: return .unknown
        }
    }
}

@MainActor
final class SettingsModel: ObservableObject {
    struct Folder: Identifiable, Equatable {
        let path: String
        let label: String?
        var id: String { path }
    }

    let services: AppServices
    private let onServerChanged: () -> Void

    @Published var folders: [Folder] = []
    @Published var notesEnabled = false
    @Published var calendarEnabled = false
    @Published var calendarAuth: CalendarAuthorization = .notDetermined
    @Published var notesPermission: NotesPermission = .unknown
    @Published var activity: [ActivityEntry] = []
    @Published var state: AgentState = .starting
    @Published var serverText = ""
    @Published var askCalendar = false
    @Published var notice: String?
    @Published var busy = false

    init(services: AppServices, onServerChanged: @escaping () -> Void) {
        self.services = services
        self.onServerChanged = onServerChanged
        serverText = services.settings.serverURL.absoluteString
        refresh()
    }

    private var settings: AppSettings { services.settings }

    /// 설정과 권한 상태, 한 일의 기록을 다시 읽는다.
    func refresh() {
        let scope = services.router.scope()
        let rows = settings.allowedFolders.map { path -> Folder in
            let real = FolderScope.realPath(path)
            return Folder(path: path, label: scope.folders.first { $0.realPath == real }?.label)
        }
        if rows != folders { folders = rows }
        if notesEnabled != settings.notesEnabled { notesEnabled = settings.notesEnabled }
        if calendarEnabled != settings.calendarEnabled { calendarEnabled = settings.calendarEnabled }
        let auth = services.calendarBackend.authorization()
        if auth != calendarAuth { calendarAuth = auth }
        if notesEnabled, notesPermission != .checking {
            let now = NotesPermission.current()
            // 메모 앱이 꺼져 있어 알 수 없을 때는 전에 알던 것을 그대로 둔다
            if now != .unknown, now != .notesNotRunning || notesPermission == .unknown, now != notesPermission { notesPermission = now }
        }
        let recent = services.activity.recent()
        if recent != activity { activity = recent }
    }

    private func wakeAgent() {
        let agent = services.agent
        Task { await agent.wake() }
    }

    // MARK: 폴더

    func addFolders() {
        let panel = NSOpenPanel()
        panel.canChooseDirectories = true
        panel.canChooseFiles = false
        panel.allowsMultipleSelection = true
        panel.prompt = "허락하기"
        panel.message = "비서가 찾고 읽어도 되는 폴더를 골라 주세요. 문서, 다운로드, 데스크탑을 권해요."
        panel.directoryURL = FileManager.default.urls(for: .documentDirectory, in: .userDomainMask).first?.deletingLastPathComponent()
        guard panel.runModal() == .OK else { return }
        var paths = settings.allowedFolders
        for url in panel.urls where !paths.contains(url.path) {
            paths.append(url.path)
        }
        settings.allowedFolders = paths
        refresh()
        wakeAgent()
    }

    func removeFolder(_ folder: Folder) {
        settings.allowedFolders = settings.allowedFolders.filter { $0 != folder.path }
        refresh()
        wakeAgent()
    }

    // MARK: 메모

    func setNotes(_ on: Bool) {
        settings.notesEnabled = on
        notesEnabled = on
        wakeAgent()
        if on { checkNotes() }
    }

    /// 메모 앱에 한 번 물어본다. 처음이면 macOS 가 "메모 앱 제어"를 허락할지 묻는다.
    func checkNotes() {
        notesPermission = .checking
        let notes = services.notes
        Task.detached {
            var result = NotesPermission.granted
            do { try notes.probe() } catch let e as DeviceError {
                result = e.code == .permission ? .denied : .unknown
            } catch {
                result = .unknown
            }
            let final = result
            await MainActor.run { self.notesPermission = final }
        }
    }

    // MARK: 캘린더

    func toggleCalendar(_ on: Bool) {
        if on {
            // 켜기 전에 한 줄로 알린다
            askCalendar = true
        } else {
            settings.calendarEnabled = false
            calendarEnabled = false
            wakeAgent()
        }
    }

    func confirmCalendar() {
        settings.calendarEnabled = true
        calendarEnabled = true
        if services.calendarBackend.authorization() == .notDetermined {
            services.calendarBackend.requestAccess { [weak self] _ in
                Task { @MainActor in
                    self?.refresh()
                    self?.wakeAgent()
                }
            }
        }
        refresh()
        wakeAgent()
    }

    func openSystemSettings(_ pane: String) {
        if let url = URL(string: "x-apple.systempreferences:com.apple.preference.security?\(pane)") {
            NSWorkspace.shared.open(url)
        }
    }

    // MARK: 연결

    func disconnect() {
        busy = true
        let agent = services.agent
        Task {
            let ok = await agent.disconnect()
            busy = false
            notice = ok ? "연결을 끊었어요. 서버에 복사된 일정도 지워졌어요." : "연결을 끊지 못했어요. 서버에 닿는지 확인하고 다시 해 주세요."
        }
    }

    func reconnect() {
        let agent = services.agent
        Task { await agent.reconnect() }
    }

    func applyServer() {
        guard let url = AppSettings.normalizedServerURL(serverText) else {
            notice = "http:// 나 https:// 로 시작하는 주소를 적어 주세요."
            return
        }
        settings.serverURL = url
        serverText = url.absoluteString
        onServerChanged()
        wakeAgent()
    }

    func clearActivity() {
        services.activity.clear()
        refresh()
    }
}

final class SettingsWindowController: NSObject {
    let model: SettingsModel
    private let window: NSWindow

    @MainActor
    init(services: AppServices, onServerChanged: @escaping () -> Void) {
        model = SettingsModel(services: services, onServerChanged: onServerChanged)
        window = NSWindow(contentRect: NSRect(x: 0, y: 0, width: 560, height: 520),
                          styleMask: [.titled, .closable, .miniaturizable], backing: .buffered, defer: false)
        window.title = "뚝딱 조교 설정"
        window.isReleasedWhenClosed = false
        window.contentViewController = NSHostingController(rootView: SettingsView(model: model))
        window.center()
        super.init()
    }

    @MainActor
    func show() {
        model.refresh()
        NSApp.activate(ignoringOtherApps: true)
        window.makeKeyAndOrderFront(nil)
    }
}

// MARK: - 화면

struct SettingsView: View {
    @ObservedObject var model: SettingsModel
    private let tick = Timer.publish(every: 2, on: .main, in: .common).autoconnect()

    var body: some View {
        TabView {
            AccessTab(model: model).tabItem { Label("이 맥에서 쓸 것", systemImage: "folder") }
            ActivityTab(model: model).tabItem { Label("한 일", systemImage: "list.bullet") }
            ConnectionTab(model: model).tabItem { Label("연결", systemImage: "link") }
        }
        .padding(16)
        .frame(width: 560, height: 520)
        .onReceive(tick) { _ in model.refresh() }
        .alert("캘린더를 켤까요?", isPresented: $model.askCalendar) {
            Button("켜기") { model.confirmCalendar() }
            Button("취소", role: .cancel) {}
        } message: {
            Text("캘린더를 켜면 지난 30일부터 앞으로 180일까지의 일정이 서버에 복사돼요. 맥이 꺼져 있어도 비서가 일정을 볼 수 있게 하려는 거예요.")
        }
        .alert(model.notice ?? "", isPresented: Binding(get: { model.notice != nil }, set: { if !$0 { model.notice = nil } })) {
            Button("확인") { model.notice = nil }
        }
    }
}

private struct AccessTab: View {
    @ObservedObject var model: SettingsModel

    var body: some View {
        Form {
            Section {
                if model.folders.isEmpty {
                    Text("허락한 폴더가 없어요. 폴더를 더하면 비서가 그 안의 파일을 찾고 읽을 수 있어요.")
                        .foregroundStyle(.secondary)
                }
                ForEach(model.folders) { folder in
                    HStack {
                        Image(systemName: "folder")
                        VStack(alignment: .leading, spacing: 2) {
                            Text(folder.label ?? "찾을 수 없는 폴더")
                            Text(folder.path).font(.caption).foregroundStyle(.secondary).lineLimit(1).truncationMode(.middle)
                        }
                        Spacer()
                        Button("빼기") { model.removeFolder(folder) }
                    }
                }
                Button("폴더 더하기…") { model.addFolders() }
            } header: {
                Text("폴더")
            } footer: {
                Text("허락한 폴더 안의 파일만 찾고 읽어요. 숨긴 파일과 앱 꾸러미 안은 읽지 않아요. 파일을 고치거나 지우지 않아요.")
            }

            Section {
                Toggle("메모 앱의 메모를 찾고 읽기", isOn: Binding(get: { model.notesEnabled }, set: { model.setNotes($0) }))
                if model.notesEnabled {
                    HStack {
                        Text("macOS 권한: \(model.notesPermission.label)").foregroundStyle(.secondary)
                        Spacer()
                        if model.notesPermission == .denied {
                            Button("시스템 설정 열기") { model.openSystemSettings("Privacy_Automation") }
                        } else if model.notesPermission != .checking {
                            Button("다시 확인") { model.checkNotes() }
                        }
                    }
                }
            } header: {
                Text("메모")
            } footer: {
                Text("켤 때 macOS 가 '메모' 앱을 제어해도 되는지 물어요. 메모를 쓰거나 고치지 않아요.")
            }

            Section {
                Toggle("맥의 캘린더를 읽고, 일정을 넣고 고치기", isOn: Binding(get: { model.calendarEnabled }, set: { model.toggleCalendar($0) }))
                if model.calendarEnabled {
                    HStack {
                        Text("macOS 권한: \(calendarLabel)").foregroundStyle(.secondary)
                        Spacer()
                        if model.calendarAuth == .denied || model.calendarAuth == .writeOnly {
                            Button("시스템 설정 열기") { model.openSystemSettings("Privacy_Calendars") }
                        } else if model.calendarAuth == .notDetermined {
                            Button("권한 청하기") { model.confirmCalendar() }
                        }
                    }
                }
            } header: {
                Text("캘린더")
            } footer: {
                Text("캘린더를 켜면 지난 30일부터 앞으로 180일까지의 일정이 서버에 복사돼요.")
            }
        }
        .formStyle(.grouped)
    }

    private var calendarLabel: String {
        switch model.calendarAuth {
        case .granted: return "허용됨"
        case .denied: return "macOS 가 막고 있어요"
        case .writeOnly: return "쓰기만 허용돼 있어요. '전체 접근'으로 바꿔 주세요"
        case .notDetermined: return "아직 권한을 묻지 않았어요"
        }
    }
}

private struct ActivityTab: View {
    @ObservedObject var model: SettingsModel

    private static let clock: DateFormatter = {
        let f = DateFormatter()
        f.locale = Locale(identifier: "ko_KR")
        f.dateFormat = "M/d HH:mm:ss"
        return f
    }()

    var body: some View {
        VStack(alignment: .leading, spacing: 8) {
            Text("비서가 이 맥에서 한 일이에요. 최근 200건까지, 이 맥에만 남아요. 파일과 메모의 내용은 남기지 않아요.")
                .font(.callout).foregroundStyle(.secondary)
            if model.activity.isEmpty {
                Spacer()
                Text("아직 한 일이 없어요.").foregroundStyle(.secondary).frame(maxWidth: .infinity)
                Spacer()
            } else {
                List(model.activity) { entry in
                    HStack(alignment: .firstTextBaseline, spacing: 10) {
                        Text(Self.clock.string(from: entry.time)).font(.caption.monospacedDigit()).foregroundStyle(.secondary)
                            .frame(width: 96, alignment: .leading)
                        Text(entry.opLabel).frame(width: 78, alignment: .leading)
                        Text(entry.detail).lineLimit(1).truncationMode(.middle)
                        Spacer()
                        Text(entry.ok ? "됨" : Self.reason(entry.errorCode)).foregroundStyle(entry.ok ? Color.secondary : Color.orange)
                    }
                }
                HStack {
                    Spacer()
                    Button("기록 지우기") { model.clearActivity() }
                }
            }
        }
        .padding(.top, 8)
    }

    static func reason(_ code: String?) -> String {
        switch code {
        case "not_allowed": return "허락하지 않음"
        case "not_found": return "찾지 못함"
        case "too_big": return "너무 큼"
        case "permission": return "권한 없음"
        case "locked": return "잠긴 메모"
        case "unsupported": return "모르는 일이라 거절"
        default: return "못 함"
        }
    }
}

private struct ConnectionTab: View {
    @ObservedObject var model: SettingsModel

    var body: some View {
        Form {
            Section("상태") {
                LabeledContent("연결", value: model.state.label)
                LabeledContent("이 맥의 이름", value: model.services.deviceName)
                if model.state == .replaced {
                    Text("같은 계정에 다른 맥이 연결돼서 이 맥은 시킬 일을 받지 않아요. 이 맥을 다시 쓰려면 '다시 연결'을 눌러 주세요.")
                        .foregroundStyle(.secondary)
                }
                HStack {
                    if model.state == .disconnected || model.state == .replaced {
                        Button("다시 연결") { model.reconnect() }
                    } else {
                        Button("연결 끊기") { model.disconnect() }.disabled(model.busy)
                    }
                    Spacer()
                }
            }
            Section {
                TextField("서버 주소", text: $model.serverText).textFieldStyle(.roundedBorder).labelsHidden()
                HStack {
                    Spacer()
                    Button("적용") { model.applyServer() }
                }
            } header: {
                Text("서버 주소")
            } footer: {
                Text("연결을 끊으면 서버가 이 맥을 잊고, 복사해 둔 일정도 지워요. 맥의 캘린더에 넣어 둔 일정은 그대로 남아요.")
            }
        }
        .formStyle(.grouped)
    }
}
