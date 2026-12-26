// Ultron.app: a native macOS window for Ultron, without a browser or a Terminal.
//
// It starts `python -m ultron.ultron_desktop` from the installation it was built from,
// shows the page that serves in its own window, and stops it on Quit. Built by
// `python -m ultron.mac_app`, which writes UltronPython, UltronRoot and UltronPath
// into Info.plist.
import Cocoa
import WebKit

// WebKit's completion handlers became @MainActor in the SDK that came with Swift 6. A
// delegate method with the other type is never called, so --check looks for that.
#if compiler(>=6.0)
typealias Reply<T> = @MainActor (T) -> Void
typealias Done = @MainActor () -> Void
#else
typealias Reply<T> = (T) -> Void
typealias Done = () -> Void
#endif

final class AppDelegate: NSObject, NSApplicationDelegate, NSWindowDelegate, WKNavigationDelegate, WKUIDelegate {
    private var window: NSWindow!
    private var web: WKWebView!
    private var ultron: Process?
    private var startedAt = Date()
    private var crashes = 0
    private var quitting = false
    private var search = 0 // the newest search for the page; older ones stop
    private var page: URL?

    // MARK: Life of the app

    func applicationDidFinishLaunching(_ note: Notification) {
        makeMenu()
        makeWindow()
        startUltron()
        findPage()
        NSApp.activate(ignoringOtherApps: true)
    }

    func applicationShouldTerminateAfterLastWindowClosed(_ app: NSApplication) -> Bool { false }

    /// The Dock icon, or Ultron's orb (`open Ultron.app`), brings the window back.
    func applicationShouldHandleReopen(_ app: NSApplication, hasVisibleWindows: Bool) -> Bool {
        if !window.isVisible { findPage() }
        window.makeKeyAndOrderFront(nil)
        NSApp.activate(ignoringOtherApps: true)
        return true
    }

    /// A closed window must not keep listening: leave the page, which frees the microphone.
    func windowWillClose(_ note: Notification) {
        search += 1
        page = nil
        web.loadHTMLString("", baseURL: nil)
    }

    func applicationWillTerminate(_ note: Notification) {
        quitting = true
        guard let ultron = ultron, ultron.isRunning else { return }
        ultron.terminate() // SIGTERM: Ultron stops its services, then exits
        let limit = Date().addingTimeInterval(6)
        while ultron.isRunning && Date() < limit { usleep(50_000) }
        if ultron.isRunning { kill(ultron.processIdentifier, SIGKILL) }
    }

    // MARK: Ultron itself

    private func setting(_ key: String) -> String {
        Bundle.main.object(forInfoDictionaryKey: key) as? String ?? ""
    }

    private func startUltron() {
        let python = setting("UltronPython")
        guard FileManager.default.isExecutableFile(atPath: python) else {
            show("No encuentro la instalación de Ultron", "Falta \(python). Si moviste la carpeta, vuelve a crear la app desde ella.")
            return
        }
        let task = Process()
        task.executableURL = URL(fileURLWithPath: python)
        // --child: this app restarts it after a crash, so it needs no watchdog of its own.
        task.arguments = ["-m", "ultron.ultron_desktop", "--child"]
        task.currentDirectoryURL = URL(fileURLWithPath: setting("UltronRoot"))
        var env = ProcessInfo.processInfo.environment
        env["PATH"] = setting("UltronPath") // an app gets a bare PATH, without node or Homebrew
        env["ULTRON_MAC_APP"] = Bundle.main.bundlePath
        task.environment = env
        task.standardInput = FileHandle.nullDevice
        task.standardOutput = FileHandle.nullDevice
        task.standardError = FileHandle.nullDevice // it keeps its own log, desktop.log
        task.terminationHandler = { [weak self] ended in
            let code = ended.terminationStatus
            if ended.terminationReason == .exit && code == 75 {
                return // already running (from Terminal, say): this window shows that one
            }
            let crashed = ended.terminationReason == .uncaughtSignal || code != 0
            DispatchQueue.main.async { [weak self] in self?.ultronEnded(crashed: crashed) }
        }
        startedAt = Date()
        do {
            try task.run()
            ultron = task
        } catch {
            show("No pude iniciar Ultron", error.localizedDescription)
        }
    }

    private func ultronEnded(crashed: Bool) {
        if quitting { return }
        if !crashed { return NSApp.terminate(nil) } // Quit in Ultron's own menu
        let lived = Date().timeIntervalSince(startedAt)
        crashes = lived > 300 ? 1 : crashes + 1
        if crashes > 3 {
            search += 1
            show("Ultron se cerró varias veces seguidas", "El detalle está en ~/.openjarvis/desktop.log")
            return
        }
        DispatchQueue.main.asyncAfter(deadline: .now() + 3) { [weak self] in
            guard let self = self, !self.quitting else { return }
            self.startUltron()
        }
    }

    // MARK: The page

    /// Ultron's page moves to the next free port when another app holds 5173, so ask each
    /// one for its title, like the desktop app does.
    private func findPage() {
        search += 1
        show("Iniciando Ultron…", "La primera vez puede tardar unos minutos.")
        look(for: search, until: Date().addingTimeInterval(240))
    }

    private func look(for id: Int, until limit: Date) {
        guard id == search else { return }
        if Date() > limit {
            show("Ultron no respondió", "El detalle está en ~/.openjarvis/desktop.log y desktop-services.log")
            return
        }
        ask(port: 5173) { [weak self] found in
            guard let self = self, id == self.search else { return }
            if let port = found, let url = URL(string: "http://localhost:\(port)/ultron") {
                self.page = url
                self.web.load(URLRequest(url: url))
            } else {
                DispatchQueue.main.asyncAfter(deadline: .now() + 1) { self.look(for: id, until: limit) }
            }
        }
    }

    private func ask(port: Int, then done: @escaping (Int?) -> Void) {
        guard port < 5183, let url = URL(string: "http://localhost:\(port)/") else { return done(nil) }
        let request = URLRequest(url: url, cachePolicy: .reloadIgnoringLocalCacheData, timeoutInterval: 2)
        URLSession.shared.dataTask(with: request) { data, _, _ in
            let html = data.flatMap { String(data: $0, encoding: .utf8) } ?? ""
            DispatchQueue.main.async {
                if html.contains("<title>Ultron</title>") { done(port) } else { self.ask(port: port + 1, then: done) }
            }
        }.resume()
    }

    private func show(_ title: String, _ detail: String) {
        func safe(_ s: String) -> String {
            s.replacingOccurrences(of: "&", with: "&amp;").replacingOccurrences(of: "<", with: "&lt;")
        }
        page = nil
        web.loadHTMLString("""
        <meta charset="utf-8"><style>body{background:#0a0203;color:#ffd9d4;font:16px -apple-system;height:90vh;
        display:flex;flex-direction:column;align-items:center;justify-content:center;text-align:center}
        h1{font-size:22px;color:#ff3b30;margin:0 0 8px}p{opacity:.75;max-width:560px}</style>
        <h1>\(safe(title))</h1><p>\(safe(detail))</p>
        """, baseURL: nil)
    }

    // MARK: Window and menus

    private func makeWindow() {
        let config = WKWebViewConfiguration()
        config.mediaTypesRequiringUserActionForPlayback = [] // Ultron answers without a click
        // Without this the page would send your voice to Apple's recognizer. It falls back
        // to Whisper, which runs on this Mac.
        config.userContentController.addUserScript(WKUserScript(
            source: "Object.defineProperty(window, 'webkitSpeechRecognition', { value: undefined });",
            injectionTime: .atDocumentStart, forMainFrameOnly: false))
        web = WKWebView(frame: .zero, configuration: config)
        web.navigationDelegate = self
        web.uiDelegate = self
        window = NSWindow(contentRect: NSRect(x: 0, y: 0, width: 1280, height: 820),
                          styleMask: [.titled, .closable, .miniaturizable, .resizable],
                          backing: .buffered, defer: false)
        window.title = "Ultron"
        window.minSize = NSSize(width: 900, height: 600)
        window.backgroundColor = .black
        window.isReleasedWhenClosed = false
        window.delegate = self
        window.contentView = web
        window.center()
        window.setFrameAutosaveName("Ultron")
        window.makeKeyAndOrderFront(nil)
    }

    private func makeMenu() {
        let bar = NSMenu()
        func menu(_ title: String, _ items: [NSMenuItem]) {
            let sub = NSMenu(title: title)
            for one in items { sub.addItem(one) }
            let top = NSMenuItem()
            top.submenu = sub
            bar.addItem(top)
        }
        func item(_ title: String, _ action: Selector, _ key: String) -> NSMenuItem {
            NSMenuItem(title: title, action: action, keyEquivalent: key)
        }
        menu("Ultron", [
            item("Ocultar Ultron", #selector(NSApplication.hide(_:)), "h"),
            .separator(),
            item("Salir de Ultron", #selector(NSApplication.terminate(_:)), "q"),
        ])
        // Without an Edit menu, copy and paste do nothing in the window.
        menu("Edición", [
            item("Deshacer", Selector(("undo:")), "z"),
            item("Rehacer", Selector(("redo:")), "Z"),
            .separator(),
            item("Cortar", #selector(NSText.cut(_:)), "x"),
            item("Copiar", #selector(NSText.copy(_:)), "c"),
            item("Pegar", #selector(NSText.paste(_:)), "v"),
            item("Seleccionar todo", #selector(NSText.selectAll(_:)), "a"),
        ])
        menu("Ventana", [
            item("Recargar", #selector(reloadPage(_:)), "r"),
            item("Minimizar", #selector(NSWindow.performMiniaturize(_:)), "m"),
            item("Cerrar", #selector(NSWindow.performClose(_:)), "w"),
        ])
        NSApp.mainMenu = bar
    }

    @objc private func reloadPage(_ sender: Any?) {
        findPage()
        window.makeKeyAndOrderFront(nil)
    }

    // MARK: What the page may do

    /// Only Ultron's own page gets the microphone and camera. macOS still asks the person first.
    func webView(_ webView: WKWebView, requestMediaCapturePermissionFor origin: WKSecurityOrigin,
                 initiatedByFrame frame: WKFrameInfo, type: WKMediaCaptureType,
                 decisionHandler: @escaping Reply<WKPermissionDecision>) {
        let ours = origin.host == "localhost" && origin.port == page?.port
        decisionHandler(ours ? .grant : .deny)
    }

    /// The window shows this Mac's pages only; every other link opens in the browser.
    func webView(_ webView: WKWebView, decidePolicyFor action: WKNavigationAction,
                 decisionHandler: @escaping Reply<WKNavigationActionPolicy>) {
        let main = action.targetFrame?.isMainFrame ?? false
        guard main, let url = action.request.url, ["http", "https"].contains(url.scheme ?? "") else {
            return decisionHandler(.allow) // frames, and the pages written by show()
        }
        if url.host == "localhost" && url.port == page?.port { return decisionHandler(.allow) }
        decisionHandler(.cancel)
        NSWorkspace.shared.open(url)
    }

    func webView(_ webView: WKWebView, createWebViewWith configuration: WKWebViewConfiguration,
                 for action: WKNavigationAction, windowFeatures: WKWindowFeatures) -> WKWebView? {
        if let url = action.request.url, ["http", "https"].contains(url.scheme ?? "") {
            NSWorkspace.shared.open(url)
        }
        return nil
    }

    func webViewWebContentProcessDidTerminate(_ webView: WKWebView) {
        if window.isVisible { findPage() }
    }

    func webView(_ webView: WKWebView, runJavaScriptAlertPanelWithMessage message: String,
                 initiatedByFrame frame: WKFrameInfo, completionHandler: @escaping Done) {
        let box = NSAlert()
        box.messageText = message
        box.runModal()
        completionHandler()
    }

    func webView(_ webView: WKWebView, runJavaScriptConfirmPanelWithMessage message: String,
                 initiatedByFrame frame: WKFrameInfo, completionHandler: @escaping Reply<Bool>) {
        let box = NSAlert()
        box.messageText = message
        box.addButton(withTitle: "Aceptar")
        box.addButton(withTitle: "Cancelar")
        completionHandler(box.runModal() == .alertFirstButtonReturn)
    }

    func webView(_ webView: WKWebView, runOpenPanelWith parameters: WKOpenPanelParameters,
                 initiatedByFrame frame: WKFrameInfo, completionHandler: @escaping Reply<[URL]?>) {
        let panel = NSOpenPanel()
        panel.allowsMultipleSelection = parameters.allowsMultipleSelection
        panel.canChooseDirectories = parameters.allowsDirectories
        completionHandler(panel.runModal() == .OK ? panel.urls : nil)
    }

    /// WebKit finds these by name and stays silent when one is missing.
    static let needed = [
        "webView:requestMediaCapturePermissionForOrigin:initiatedByFrame:type:decisionHandler:",
        "webView:decidePolicyForNavigationAction:decisionHandler:",
        "webView:runJavaScriptConfirmPanelWithMessage:initiatedByFrame:completionHandler:",
    ]
}

@main
enum Main {
    @MainActor static let delegate = AppDelegate() // the app itself only keeps a weak reference

    @MainActor static func main() {
        if CommandLine.arguments.contains("--check") {
            let missing = AppDelegate.needed.filter { !delegate.responds(to: NSSelectorFromString($0)) }
            print(missing.isEmpty ? "ok" : "missing: \(missing)")
            exit(missing.isEmpty ? 0 : 1)
        }
        let app = NSApplication.shared
        app.setActivationPolicy(.regular)
        app.delegate = delegate
        app.run()
    }
}
