import SwiftUI
import UIKit
import WebKit

/// Shows the bundled game (Web/game.html) and connects it to the native
/// speech recognition and sounds.
struct GameView: UIViewRepresentable {
    func makeCoordinator() -> GameCoordinator {
        GameCoordinator()
    }

    func makeUIView(context: Context) -> WKWebView {
        let config = WKWebViewConfiguration()
        config.userContentController.add(context.coordinator, name: "game")

        let pageBackground = UIColor { traits in
            traits.userInterfaceStyle == .dark
                ? UIColor(red: 15 / 255, green: 17 / 255, blue: 32 / 255, alpha: 1)
                : UIColor(red: 236 / 255, green: 238 / 255, blue: 246 / 255, alpha: 1)
        }

        let web = WKWebView(frame: .zero, configuration: config)
        web.isOpaque = false
        web.backgroundColor = pageBackground
        web.scrollView.backgroundColor = pageBackground
        web.scrollView.contentInsetAdjustmentBehavior = .never
        web.scrollView.bounces = false
        web.allowsLinkPreview = false

        context.coordinator.attach(to: web)

        if let url = Bundle.main.url(forResource: "game", withExtension: "html", subdirectory: "Web") {
            web.loadFileURL(url, allowingReadAccessTo: url.deletingLastPathComponent())
        }
        return web
    }

    func updateUIView(_ uiView: WKWebView, context: Context) {}
}

/// Receives messages from the page ({cmd: "start" | "stop" | "hints" | "sfx"})
/// and reports back through window.NativeBridge.
final class GameCoordinator: NSObject, WKScriptMessageHandler {
    private weak var web: WKWebView?
    private let speech = SpeechListener()
    private let sounds = SoundBox()

    func attach(to web: WKWebView) {
        self.web = web
        UIApplication.shared.isIdleTimerDisabled = true

        speech.onState = { [weak self] state, note in
            self?.callPage("onState", [state, note])
        }
        speech.onHeard = { [weak self] text, isFinal in
            self?.callPage("onHeard", [text, isFinal])
        }
        speech.onReset = { [weak self] in
            self?.callPage("onReset", [])
        }

        NotificationCenter.default.addObserver(
            self,
            selector: #selector(appWillResignActive),
            name: UIApplication.willResignActiveNotification,
            object: nil
        )
    }

    @objc private func appWillResignActive() {
        if speech.isRunning {
            speech.stop(note: "Mikrofon pausiert. Antippen zum Fortsetzen.")
        }
    }

    func userContentController(_ userContentController: WKUserContentController, didReceive message: WKScriptMessage) {
        guard let body = message.body as? [String: Any], let cmd = body["cmd"] as? String else { return }
        switch cmd {
        case "start":
            speech.start()
        case "stop":
            speech.stop(note: "")
        case "hints":
            speech.setHints(body["words"] as? [String] ?? [])
        case "sfx":
            sounds.play(body["name"] as? String ?? "")
        default:
            break
        }
    }

    /// Calls window.NativeBridge.<function>(...arguments). The arguments travel as JSON,
    /// so recognised text can never be executed as code.
    private func callPage(_ function: String, _ arguments: [Any]) {
        guard
            let data = try? JSONSerialization.data(withJSONObject: arguments),
            let json = String(data: data, encoding: .utf8)
        else { return }
        let script = "window.NativeBridge && window.NativeBridge.\(function).apply(null, \(json));"
        web?.evaluateJavaScript(script, completionHandler: nil)
    }
}
