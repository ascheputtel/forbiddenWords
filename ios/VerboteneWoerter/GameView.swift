import SwiftUI
import UIKit
import WebKit

/// Shows the bundled game (Web/game.html) and connects it to the native sounds
/// and the link to a second device.
struct GameView: UIViewRepresentable {
    func makeCoordinator() -> GameCoordinator {
        GameCoordinator()
    }

    func makeUIView(context: Context) -> WKWebView {
        let config = WKWebViewConfiguration()
        config.userContentController.add(context.coordinator, name: "game")

        // the night violet of the page (--bg in Web/game.html)
        let pageBackground = UIColor(red: 22 / 255, green: 10 / 255, blue: 44 / 255, alpha: 1)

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
/// Commands: "sfx" (sound), "peerStart", "peerStop", "peerSend" (second device).
final class GameCoordinator: NSObject, WKScriptMessageHandler {
    private weak var web: WKWebView?
    private let sounds = SoundBox()
    private let peers = PeerLink()

    func attach(to web: WKWebView) {
        self.web = web
        UIApplication.shared.isIdleTimerDisabled = true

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
            selector: #selector(appDidBecomeActive),
            name: UIApplication.didBecomeActiveNotification,
            object: nil
        )
    }

    /// The link to the other device does not survive the background.
    @objc private func appDidBecomeActive() {
        peers.resume()
    }

    func userContentController(_ userContentController: WKUserContentController, didReceive message: WKScriptMessage) {
        guard let body = message.body as? [String: Any], let cmd = body["cmd"] as? String else { return }
        switch cmd {
        case "sfx":
            sounds.play(body["name"] as? String ?? "")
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
    /// so a message from another device can never be executed as code.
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
