import Cocoa
import WebKit

final class PetAppDelegate: NSObject, NSApplicationDelegate, WKScriptMessageHandler {
    private var petWindow: NSWindow!
    private var petWebView: WKWebView!
    private var deskWindow: NSWindow?
    private var deskWebView: WKWebView?
    private var statusItem: NSStatusItem!
    private var backendProcess: Process?
    private let port = 8765
    private var projectDir: URL!

    func applicationDidFinishLaunching(_ notification: Notification) {
        NSApp.setActivationPolicy(.accessory)

        // Resolve project directory (parent folder of MaidChanPet.app)
        let bundleURL = Bundle.main.bundleURL
        projectDir = bundleURL.deletingLastPathComponent()

        startBackendIfNeeded()
        setupStatusBar()
        setupPetWindow()

        waitForServerAndLoad()
    }

    func applicationWillTerminate(_ notification: Notification) {
        if let proc = backendProcess, proc.isRunning {
            proc.terminate()
        }
    }

    private func startBackendIfNeeded() {
        let serverPy = projectDir.appendingPathComponent("server.py")
        guard FileManager.default.fileExists(atPath: serverPy.path) else { return }

        // Check if port is already open
        if isServerAlive() { return }

        let proc = Process()
        proc.executableURL = URL(fileURLWithPath: "/usr/bin/python3")
        proc.arguments = [serverPy.path, "--port", "\(port)"]
        proc.currentDirectoryURL = projectDir
        do {
            try proc.run()
            backendProcess = proc
        } catch {
            NSLog("Failed to launch server.py: \(error)")
        }
    }

    private func isServerAlive() -> Bool {
        guard let url = URL(string: "http://127.0.0.1:\(port)/api/state") else { return false }
        let sem = DispatchSemaphore(value: 0)
        var ok = false
        var req = URLRequest(url: url)
        req.timeoutInterval = 0.6
        URLSession.shared.dataTask(with: req) { _, resp, _ in
            if let http = resp as? HTTPURLResponse, http.statusCode == 200 {
                ok = true
            }
            sem.signal()
        }.resume()
        _ = sem.wait(timeout: .now() + 0.8)
        return ok
    }

    private func waitForServerAndLoad() {
        DispatchQueue.global(qos: .userInitiated).async {
            for _ in 0..<25 {
                if self.isServerAlive() { break }
                Thread.sleep(forTimeInterval: 0.25)
            }
            DispatchQueue.main.async {
                if let url = URL(string: "http://127.0.0.1:\(self.port)/pet") {
                    self.petWebView.load(URLRequest(url: url))
                }
            }
        }
    }

    private func setupStatusBar() {
        statusItem = NSStatusBar.system.statusItem(withLength: NSStatusItem.variableLength)
        statusItem.button?.title = "🌸"
        statusItem.button?.toolTip = "女僕醬桌寵郵件系統"

        let menu = NSMenu()
        menu.addItem(NSMenuItem(title: "📬 打開郵件審批工作台", action: #selector(openDeskWindow), keyEquivalent: "o"))
        menu.addItem(NSMenuItem(title: "🌐 在瀏覽器中打開工作台", action: #selector(openInBrowser), keyEquivalent: "b"))
        menu.addItem(NSMenuItem.separator())
        menu.addItem(NSMenuItem(title: "✨ 模擬收到一封新郵件", action: #selector(triggerSimulate), keyEquivalent: "t"))
        menu.addItem(NSMenuItem(title: "👁 顯示 / 隱藏桌寵", action: #selector(togglePetVisibility), keyEquivalent: "h"))
        menu.addItem(NSMenuItem(title: "📍 重設桌寵到右下角", action: #selector(resetPetPosition), keyEquivalent: "r"))
        menu.addItem(NSMenuItem.separator())
        menu.addItem(NSMenuItem(title: "結束女僕醬桌寵", action: #selector(quitApp), keyEquivalent: "q"))

        for item in menu.items { item.target = self }
        statusItem.menu = menu
    }

    private func setupPetWindow() {
        let width: CGFloat = 310
        let height: CGFloat = 430
        let screenFrame = NSScreen.main?.visibleFrame ?? NSRect(x: 0, y: 0, width: 1440, height: 900)
        let origin = NSPoint(
            x: screenFrame.maxX - width - 24,
            y: screenFrame.minY + 18
        )

        petWindow = NSWindow(
            contentRect: NSRect(origin: origin, size: NSSize(width: width, height: height)),
            styleMask: [.borderless],
            backing: .buffered,
            defer: false
        )
        petWindow.isOpaque = false
        petWindow.backgroundColor = .clear
        petWindow.hasShadow = false
        petWindow.level = .floating
        petWindow.collectionBehavior = [.canJoinAllSpaces, .fullScreenAuxiliary]
        petWindow.ignoresMouseEvents = false

        let config = WKWebViewConfiguration()
        config.userContentController.add(self, name: "petBridge")
        config.preferences.setValue(true, forKey: "allowFileAccessFromFileURLs")

        petWebView = WKWebView(frame: NSRect(x: 0, y: 0, width: width, height: height), configuration: config)
        petWebView.setValue(false, forKey: "drawsBackground")
        petWebView.autoresizingMask = [.width, .height]

        petWindow.contentView = petWebView
        petWindow.orderFrontRegardless()
    }

    // MARK: - JS Bridge
    func userContentController(_ userContentController: WKUserContentController, didReceive message: WKScriptMessage) {
        guard let body = message.body as? [String: Any],
              let action = body["action"] as? String else { return }

        switch action {
        case "moveBy":
            let dx = CGFloat((body["dx"] as? NSNumber)?.doubleValue ?? 0)
            let dy = CGFloat((body["dy"] as? NSNumber)?.doubleValue ?? 0)
            var frame = petWindow.frame
            frame.origin.x += dx
            frame.origin.y -= dy // macOS Y axis grows upward
            petWindow.setFrameOrigin(frame.origin)
        case "openDesk":
            openDeskWindow()
        case "quit":
            quitApp()
        default:
            break
        }
    }

    // MARK: - Actions
    @objc private func openDeskWindow() {
        if deskWindow == nil {
            let win = NSWindow(
                contentRect: NSRect(x: 0, y: 0, width: 1220, height: 780),
                styleMask: [.titled, .closable, .miniaturizable, .resizable],
                backing: .buffered,
                defer: false
            )
            win.title = "女僕醬郵件系統 — 審批工作台"
            win.center()
            win.isReleasedWhenClosed = false

            let web = WKWebView(frame: win.contentView!.bounds)
            web.autoresizingMask = [.width, .height]
            win.contentView?.addSubview(web)

            deskWindow = win
            deskWebView = web
        }
        if let url = URL(string: "http://127.0.0.1:\(port)/") {
            deskWebView?.load(URLRequest(url: url))
        }
        NSApp.activate(ignoringOtherApps: true)
        deskWindow?.makeKeyAndOrderFront(nil)
    }

    @objc private func openInBrowser() {
        if let url = URL(string: "http://127.0.0.1:\(port)/") {
            NSWorkspace.shared.open(url)
        }
    }

    @objc private func triggerSimulate() {
        petWindow.orderFrontRegardless()
        petWebView.evaluateJavaScript("window.__petSimulate && window.__petSimulate();", completionHandler: nil)
    }

    @objc private func togglePetVisibility() {
        if petWindow.isVisible {
            petWindow.orderOut(nil)
        } else {
            petWindow.orderFrontRegardless()
        }
    }

    @objc private func resetPetPosition() {
        let screenFrame = NSScreen.main?.visibleFrame ?? NSRect(x: 0, y: 0, width: 1440, height: 900)
        var frame = petWindow.frame
        frame.origin = NSPoint(
            x: screenFrame.maxX - frame.width - 24,
            y: screenFrame.minY + 18
        )
        petWindow.setFrameOrigin(frame.origin)
        petWindow.orderFrontRegardless()
    }

    @objc private func quitApp() {
        NSApp.terminate(nil)
    }
}

let app = NSApplication.shared
let delegate = PetAppDelegate()
app.delegate = delegate
app.run()
