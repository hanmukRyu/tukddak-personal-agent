import AppKit
import TukddakMacCore
@preconcurrency import WebKit

/// 창 하나에 서버의 웹 화면을 띄운다.
///
/// **웹 화면에는 기기 기능을 열어 주지 않는다.** 화면 안의 스크립트가 부를 수 있는 통로(메시지 핸들러, 끼워 넣는 스크립트)를
/// 만들지 않는다. 여기서 하는 일은 브라우저가 하는 일뿐이다: 파일 고르기, 파일 받기, 바깥 링크 열기, 알림 창.
final class BrowserController: NSObject, NSWindowDelegate, WKNavigationDelegate, WKUIDelegate, WKDownloadDelegate {
    let window: NSWindow
    let webView: WKWebView
    private let settings: AppSettings
    /// 어디로 가도 되는지 정하는 규칙(서버 주소, 로그인·결제 때 지나가는 주소)
    var policy: NavigationPolicy
    /// 창이 보이는지가 바뀌면 불린다(기기 담당이 묻는 간격을 바꾼다)
    var onVisibilityChange: ((Bool) -> Void)?
    /// 쪽을 다 읽으면 불린다(로그인 쿠키를 다시 본다)
    var onPageFinished: (() -> Void)?

    private var popups: [(web: WKWebView, window: NSWindow, committed: Bool)] = []
    private var downloadTargets: [ObjectIdentifier: URL] = [:]
    private var showingErrorPage = false
    private var loadedServer: URL?

    init(settings: AppSettings) {
        self.settings = settings
        policy = NavigationPolicy(serverURL: settings.serverURL)

        let config = WKWebViewConfiguration()
        // 로그인 쿠키가 앱을 껐다 켜도 남는 기본 저장소
        config.websiteDataStore = .default()
        // 로그인·결제 쪽이 낯선 브라우저로 보고 막지 않게 Safari 처럼 알린다
        config.applicationNameForUserAgent = "Version/18.1 Safari/605.1.15 TukddakJogyoMac/\(AppInfo.version)"
        webView = WKWebView(frame: NSRect(x: 0, y: 0, width: 1100, height: 780), configuration: config)
        webView.allowsBackForwardNavigationGestures = false
        if settings.defaults.bool(forKey: "webInspector") { webView.isInspectable = true }

        window = NSWindow(contentRect: NSRect(x: 0, y: 0, width: 1100, height: 780),
                          styleMask: [.titled, .closable, .miniaturizable, .resizable], backing: .buffered, defer: false)
        window.title = "뚝딱 조교"
        window.isReleasedWhenClosed = false
        window.minSize = NSSize(width: 420, height: 520)
        window.contentView = webView
        window.center()
        window.setFrameAutosaveName("TukddakMainWindow")
        super.init()
        window.delegate = self
        webView.navigationDelegate = self
        webView.uiDelegate = self
    }

    func show() {
        if loadedServer != settings.serverURL || showingErrorPage { loadServer() }
        NSApp.activate(ignoringOtherApps: true)
        window.makeKeyAndOrderFront(nil)
        onVisibilityChange?(true)
    }

    func loadServer() {
        let url = settings.serverURL
        policy.serverURL = url
        loadedServer = url
        showingErrorPage = false
        webView.load(URLRequest(url: url))
    }

    func reload() {
        if showingErrorPage || webView.url == nil { loadServer() } else { webView.reload() }
    }

    /// 서버에 다시 닿으면, 닿지 않는다는 안내가 떠 있던 창을 다시 읽는다.
    func serverBecameReachable() {
        if showingErrorPage { loadServer() }
    }

    // MARK: 창

    func windowDidChangeOcclusionState(_ notification: Notification) {
        guard (notification.object as? NSWindow) === window else { return }
        onVisibilityChange?(window.occlusionState.contains(.visible))
    }

    func windowWillClose(_ notification: Notification) {
        guard let closing = notification.object as? NSWindow else { return }
        if closing === window {
            // 창을 닫아도 앱은 메뉴 막대에 남아 계속 받는다
            onVisibilityChange?(false)
        } else {
            popups.removeAll { $0.window === closing }
        }
    }

    // MARK: 어디로 갈지

    func webView(_ webView: WKWebView, decidePolicyFor navigationAction: WKNavigationAction,
                 decisionHandler: @escaping (WKNavigationActionPolicy) -> Void) {
        guard let url = navigationAction.request.url else { return decisionHandler(.cancel) }
        // 새 창으로 여는 링크(target=_blank)는 창 전체가 가는 것으로 본다
        let isMainFrame = navigationAction.targetFrame?.isMainFrame ?? true
        switch policy.decide(url: url, isMainFrame: isMainFrame) {
        case .allow:
            decisionHandler(navigationAction.shouldPerformDownload ? .download : .allow)
        case .openExternally:
            NSLog("바깥 링크를 기본 브라우저로 열어요: %@", url.host ?? url.scheme ?? "")
            NSWorkspace.shared.open(url)
            decisionHandler(.cancel)
            closeIfEmptyPopup(webView)
        case .blockGoogleLogin:
            decisionHandler(.cancel)
            showNotice(PassThroughHosts.googleLoginNotice, for: webView)
            closeIfEmptyPopup(webView)
        case .cancel:
            decisionHandler(.cancel)
        }
    }

    func webView(_ webView: WKWebView, decidePolicyFor navigationResponse: WKNavigationResponse,
                 decisionHandler: @escaping (WKNavigationResponsePolicy) -> Void) {
        let response = navigationResponse.response
        if let http = response as? HTTPURLResponse,
           let disposition = http.value(forHTTPHeaderField: "Content-Disposition"), disposition.lowercased().hasPrefix("attachment") {
            return decisionHandler(.download)
        }
        if !navigationResponse.canShowMIMEType {
            return decisionHandler(.download)
        }
        // 창 전체가 PDF 나 그림으로 바뀌면 채팅으로 돌아올 길이 없다. 화면이 아닌 것은 받는다.
        if navigationResponse.isForMainFrame, let mime = response.mimeType?.lowercased(),
           !(mime.hasPrefix("text/") || mime == "application/xhtml+xml") {
            return decisionHandler(.download)
        }
        decisionHandler(.allow)
    }

    func webView(_ webView: WKWebView, didCommit navigation: WKNavigation!) {
        if webView === self.webView {
            if webView.url?.scheme?.hasPrefix("http") == true { showingErrorPage = false }
            return
        }
        // 새 창은 무언가 뜨기 시작할 때 보여 준다(파일 받기로 바뀐 링크는 창을 띄우지 않는다)
        if let i = popups.firstIndex(where: { $0.web === webView }), !popups[i].committed {
            popups[i].committed = true
            popups[i].window.makeKeyAndOrderFront(nil)
        }
    }

    func webView(_ webView: WKWebView, didFinish navigation: WKNavigation!) {
        onPageFinished?()
    }

    func webView(_ webView: WKWebView, didFailProvisionalNavigation navigation: WKNavigation!, withError error: Error) {
        let e = error as NSError
        guard webView === self.webView, e.domain == NSURLErrorDomain, e.code != NSURLErrorCancelled else {
            closeIfEmptyPopup(webView)
            return
        }
        showErrorPage(e.localizedDescription)
    }

    func webViewWebContentProcessDidTerminate(_ webView: WKWebView) {
        if webView === self.webView { loadServer() }
    }

    private func showErrorPage(_ reason: String) {
        showingErrorPage = true
        func esc(_ s: String) -> String {
            s.replacingOccurrences(of: "&", with: "&amp;").replacingOccurrences(of: "<", with: "&lt;")
                .replacingOccurrences(of: ">", with: "&gt;").replacingOccurrences(of: "\"", with: "&quot;")
        }
        let server = settings.serverURL.absoluteString
        let html = """
        <!doctype html><html lang="ko"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width">
        <style>
          body { font: 15px -apple-system, sans-serif; color: #333; display: flex; align-items: center; justify-content: center; height: 100vh; margin: 0; background: #fafafa; }
          main { text-align: center; max-width: 420px; padding: 24px; }
          h1 { font-size: 20px; margin: 0 0 8px; }
          p { color: #666; line-height: 1.5; margin: 6px 0; }
          small { color: #999; }
          a { display: inline-block; margin-top: 18px; padding: 9px 22px; border-radius: 8px; background: #3b82f6; color: white; text-decoration: none; }
          @media (prefers-color-scheme: dark) { body { background: #1e1e1e; color: #eee; } p { color: #aaa; } }
        </style></head><body><main>
          <h1>서버에 닿지 않아요</h1>
          <p>인터넷 연결을 확인해 주세요. 서버가 다시 켜지면 이 창이 스스로 다시 읽어요.</p>
          <p><small>\(esc(server))<br>\(esc(reason))</small></p>
          <a href="\(esc(server))">다시 시도</a>
        </main></body></html>
        """
        webView.loadHTMLString(html, baseURL: nil)
    }

    // MARK: 새 창

    func webView(_ webView: WKWebView, createWebViewWith configuration: WKWebViewConfiguration,
                 for navigationAction: WKNavigationAction, windowFeatures: WKWindowFeatures) -> WKWebView? {
        // 여기까지 왔으면 위의 규칙을 지난 주소다(서버, 로그인·결제 주소, 빈 창). 바깥 링크는 이미 기본 브라우저로 갔다.
        if let url = navigationAction.request.url, !(url.absoluteString.isEmpty || url.scheme == "about") {
            guard policy.decide(url: url, isMainFrame: true) == .allow else { return nil }
        }
        let size = NSSize(width: CGFloat(truncating: windowFeatures.width ?? 760), height: CGFloat(truncating: windowFeatures.height ?? 720))
        let popup = WKWebView(frame: NSRect(origin: .zero, size: size), configuration: configuration)
        popup.navigationDelegate = self
        popup.uiDelegate = self
        let popupWindow = NSWindow(contentRect: NSRect(origin: .zero, size: size),
                                   styleMask: [.titled, .closable, .resizable], backing: .buffered, defer: false)
        popupWindow.title = "뚝딱 조교"
        popupWindow.isReleasedWhenClosed = false
        popupWindow.contentView = popup
        popupWindow.delegate = self
        popupWindow.center()
        popups.append((popup, popupWindow, false))
        return popup
    }

    func webViewDidClose(_ webView: WKWebView) {
        if let i = popups.firstIndex(where: { $0.web === webView }) {
            let closing = popups.remove(at: i).window
            closing.close()
        }
    }

    /// 아무것도 띄우지 못한 새 창(파일 받기로 바뀌었거나 바깥으로 나간 링크)은 닫는다.
    private func closeIfEmptyPopup(_ webView: WKWebView) {
        if let i = popups.firstIndex(where: { $0.web === webView }), !popups[i].committed {
            let closing = popups.remove(at: i).window
            closing.close()
        }
    }

    // MARK: 파일 고르기 (<input type=file>)

    func webView(_ webView: WKWebView, runOpenPanelWith parameters: WKOpenPanelParameters, initiatedByFrame frame: WKFrameInfo,
                 completionHandler: @escaping ([URL]?) -> Void) {
        let panel = NSOpenPanel()
        panel.allowsMultipleSelection = parameters.allowsMultipleSelection
        panel.canChooseDirectories = parameters.allowsDirectories
        panel.canChooseFiles = true
        panel.prompt = "고르기"
        let host = webView.window ?? window
        panel.beginSheetModal(for: host) { response in
            completionHandler(response == .OK ? panel.urls : nil)
        }
    }

    // MARK: 파일 받기

    func webView(_ webView: WKWebView, navigationAction: WKNavigationAction, didBecome download: WKDownload) {
        download.delegate = self
        closeIfEmptyPopup(webView)
    }

    func webView(_ webView: WKWebView, navigationResponse: WKNavigationResponse, didBecome download: WKDownload) {
        download.delegate = self
        closeIfEmptyPopup(webView)
    }

    func download(_ download: WKDownload, decideDestinationUsing response: URLResponse, suggestedFilename: String,
                  completionHandler: @escaping (URL?) -> Void) {
        guard let folder = FileManager.default.urls(for: .downloadsDirectory, in: .userDomainMask).first else {
            return completionHandler(nil)
        }
        let target = DownloadNaming.destination(in: folder, suggested: suggestedFilename)
        downloadTargets[ObjectIdentifier(download)] = target
        completionHandler(target)
    }

    func downloadDidFinish(_ download: WKDownload) {
        // 받은 파일은 '다운로드' 폴더에 두고 Finder 에서 보여 준다
        if let target = downloadTargets.removeValue(forKey: ObjectIdentifier(download)) {
            NSWorkspace.shared.activateFileViewerSelecting([target])
        }
    }

    func download(_ download: WKDownload, didFailWithError error: Error, resumeData: Data?) {
        downloadTargets.removeValue(forKey: ObjectIdentifier(download))
        showNotice("파일을 받지 못했어요. 다시 해 주세요.\n\((error as NSError).localizedDescription)", for: webView)
    }

    // MARK: 알림 창 (alert · confirm · prompt)

    func webView(_ webView: WKWebView, runJavaScriptAlertPanelWithMessage message: String, initiatedByFrame frame: WKFrameInfo,
                 completionHandler: @escaping () -> Void) {
        let alert = NSAlert()
        alert.messageText = message
        alert.addButton(withTitle: "확인")
        present(alert, for: webView) { _ in completionHandler() }
    }

    func webView(_ webView: WKWebView, runJavaScriptConfirmPanelWithMessage message: String, initiatedByFrame frame: WKFrameInfo,
                 completionHandler: @escaping (Bool) -> Void) {
        let alert = NSAlert()
        alert.messageText = message
        alert.addButton(withTitle: "확인")
        alert.addButton(withTitle: "취소")
        present(alert, for: webView) { completionHandler($0 == .alertFirstButtonReturn) }
    }

    func webView(_ webView: WKWebView, runJavaScriptTextInputPanelWithPrompt prompt: String, defaultText: String?,
                 initiatedByFrame frame: WKFrameInfo, completionHandler: @escaping (String?) -> Void) {
        let alert = NSAlert()
        alert.messageText = prompt
        let field = NSTextField(frame: NSRect(x: 0, y: 0, width: 280, height: 24))
        field.stringValue = defaultText ?? ""
        alert.accessoryView = field
        alert.addButton(withTitle: "확인")
        alert.addButton(withTitle: "취소")
        present(alert, for: webView) { completionHandler($0 == .alertFirstButtonReturn ? field.stringValue : nil) }
    }

    private func showNotice(_ message: String, for webView: WKWebView) {
        let alert = NSAlert()
        alert.messageText = message
        alert.addButton(withTitle: "확인")
        present(alert, for: webView) { _ in }
    }

    private func present(_ alert: NSAlert, for webView: WKWebView, done: @escaping (NSApplication.ModalResponse) -> Void) {
        if let host = webView.window, host.isVisible {
            alert.beginSheetModal(for: host, completionHandler: done)
        } else if window.isVisible {
            alert.beginSheetModal(for: window, completionHandler: done)
        } else {
            done(alert.runModal())
        }
    }
}
