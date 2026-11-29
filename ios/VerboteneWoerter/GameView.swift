import SwiftUI
import UIKit
import WebKit

/// Shows the bundled game (Web/game.html) and connects it to the native speech
/// recognition, the sounds and the link to a second device.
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

/// Receives messages from the page and reports back through window.NativeBridge.
///
/// Commands: "start", "stop", "hints", "sfx" (speech and sound), "meter" (level-only
/// microphone of a table device), "peerStart", "peerStop", "peerSend" (second device).
final class GameCoordinator: NSObject, WKScriptMessageHandler {
    private weak var web: WKWebView?
    private let speech = SpeechListener()
    private let sounds = SoundBox()
    private let peers = PeerLink()
    private var wantsMeter = false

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
        speech.onLevel = { [weak self] level in
            self?.callPage("onLevel", [level])
        }
        speech.onMeter = { [weak self] running, note in
            self?.callPage("onMeter", [running, note])
        }
        peers.onPeers = { [weak self] list in
            self?.callPage("onPeers", [list])
        }
        peers.onMessage = { [weak self] sender, message in
            self?.callPage("onPeerMessage", [sender, message])
        }
        peers.onProblem = { [weak self] note in
            self?.callPage("onPeerProblem", [note])
        }

        NotificationCenter.default.addObserver(
            self,
            selector: #selector(appWillResignActive),
            name: UIApplication.willResignActiveNotification,
            object: nil
        )
        NotificationCenter.default.addObserver(
            self,
            selector: #selector(appDidBecomeActive),
            name: UIApplication.didBecomeActiveNotification,
            object: nil
        )
    }

    @objc private func appWillResignActive() {
        if speech.isRunning {
            speech.stop(note: "Mikrofon pausiert. Antippen zum Fortsetzen.")
        }
        speech.stopMeter()
    }

    /// The microphone and the link to the other device do not survive the background.
    @objc private func appDidBecomeActive() {
        if wantsMeter {
            speech.startMeter()
        }
        peers.resume()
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
        case "meter":
            wantsMeter = body["on"] as? Bool ?? false
            if wantsMeter {
                speech.startMeter()
            } else {
                speech.stopMeter()
            }
        case "peerStart":
            peers.start(role: body["role"] as? String ?? "game")
        case "peerStop":
            peers.stop()
        case "peerSend":
            if let data = body["data"] {
                peers.send(data, reliable: body["reliable"] as? Bool ?? true)
            }
        default:
            break
        }
    }

    /// Calls window.NativeBridge.<function>(...arguments). The arguments travel as JSON,
    /// so recognised text can never be executed as code.
    private func callPage(_ function: String, _ arguments: [Any]) {
        guard
            JSONSerialization.isValidJSONObject(arguments),
            let data = try? JSONSerialization.data(withJSONObject: arguments),
            let json = String(data: data, encoding: .utf8)
        else { return }
        let script = "window.NativeBridge && window.NativeBridge.\(function).apply(null, \(json));"
        web?.evaluateJavaScript(script, completionHandler: nil)
    }
}
