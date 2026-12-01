import StoreKit
import SwiftUI
import UIKit
import WebKit

/// Shows the bundled game (Web/game.html) and connects it to the native sounds,
/// the link to a second device and the store.
struct GameView: UIViewRepresentable {
    func makeCoordinator() -> GameCoordinator {
        GameCoordinator()
    }

    func makeUIView(context: Context) -> WKWebView {
        let config = WKWebViewConfiguration()
        config.userContentController.add(context.coordinator, name: "game")

        // the night violet of the page (--bg in Web/game.html)
        let pageBackground = UIColor(red: 22 / 255, green: 10 / 255, blue: 44 / 255, alpha: 1)

        let web = GameWebView(frame: .zero, configuration: config)
        web.isOpaque = false
        web.backgroundColor = pageBackground
        web.scrollView.backgroundColor = pageBackground
        web.scrollView.contentInsetAdjustmentBehavior = .never
        web.scrollView.bounces = false
        #if compiler(>=6.2)
        if #available(iOS 26.0, *) {
            // The page draws up to the top edge itself: no blur over it under the status bar.
            web.scrollView.topEdgeEffect.isHidden = true
        }
        #endif
        web.allowsLinkPreview = false

        context.coordinator.attach(to: web)

        if let url = Bundle.main.url(forResource: "game", withExtension: "html", subdirectory: "Web") {
            web.loadFileURL(url, allowingReadAccessTo: url.deletingLastPathComponent())
        }
        return web
    }

    func updateUIView(_ uiView: WKWebView, context: Context) {}
}

/// The web view of the game. On a folding iPhone it also knows how far the device is open
/// and where the fold runs through the page, and says so whenever that changes.
///
/// The fold is a "division" among the reserved regions of the view (iOS 27.1). It is there
/// only while the device is half open: held like a book it runs from top to bottom, standing
/// like a laptop from side to side. The frame is in the coordinates of the view, in points,
/// and the page fills the view, so the numbers are the page's own.
final class GameWebView: WKWebView {
    /// "closed", "half", "open" or "none" (no hinge); the fold while half open, else nil
    var onFold: ((String, CGRect?) -> Void)?

    private var posture = "none"
    private var lastReport = ""
    private var watching = false

    override func didMoveToWindow() {
        super.didMoveToWindow()
        guard window != nil, !watching else { return }
        #if compiler(>=6.4)
        if #available(iOS 27.1, *) {
            watching = true
            addInteraction(UIHingeInteraction { [weak self] _, update in
                guard let self else { return }
                if let hinge = update.hinge {
                    switch hinge.status {
                    case .closed: self.posture = "closed"
                    case .partiallyOpen: self.posture = "half"
                    case .fullyOpen: self.posture = "open"
                    default: self.posture = "none"
                    }
                } else {
                    self.posture = "none"
                }
                self.setNeedsUpdateConstraints()
                // the fold becomes active or inactive together with the hinge, possibly a moment later
                DispatchQueue.main.async { self.reportFold() }
            })
        }
        #endif
        setNeedsUpdateConstraints()
    }

    /// UIKit runs this again whenever the reserved regions read in it change.
    override func updateConstraints() {
        reportFold()
        super.updateConstraints()
    }

    override func layoutSubviews() {
        super.layoutSubviews()
        reportFold()
    }

    /// Tells the page, but only when something is different from the last time.
    func reportFold(force: Bool = false) {
        var fold: CGRect?
        #if compiler(>=6.4)
        if #available(iOS 27.1, *) {
            fold = reservedRegions(kind: .division).first?.frame
        }
        #endif
        let foldText = fold.map { NSCoder.string(for: $0) } ?? "-"
        let key = posture + " " + foldText + " " + NSCoder.string(for: bounds.size)
        guard force || key != lastReport else { return }
        lastReport = key
        onFold?(posture, fold)
    }
}

/// Receives messages from the page and reports back through window.NativeBridge.
///
/// Commands: "sfx" (sound), "peerStart", "peerStop", "peerSend", "peerAnswer" (second device; the page
/// decides whether a table device that asks may join),
/// "storeInfo", "storeBuy", "storeRestore" (the purchase that opens all themes),
/// "openLink" (a legal page, opened in the browser), "foldInfo" (where the fold of a folding iPhone is),
/// "openSupport" (a mail draft with the installed app version and build),
/// "askReview" (Apple's question for stars), "qrCode" and "share" (telling others about the app).
final class GameCoordinator: NSObject, WKScriptMessageHandler {
    private weak var web: WKWebView?
    private let sounds = SoundBox()
    private let peers = PeerLink()
    private let store = Store()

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
        peers.onRequest = { [weak self] request in
            self?.callPage("onPeerRequest", [request])
        }

        store.onChange = { [weak self] owned, price, ready in
            self?.callPage("onStore", [["owned": owned, "price": price, "ready": ready]])
        }
        store.onProblem = { [weak self] code in
            self?.callPage("onStoreProblem", [code])
        }

        (web as? GameWebView)?.onFold = { [weak self] posture, fold in
            let frame: Any = fold.map { [Double($0.minX), Double($0.minY), Double($0.width), Double($0.height)] } ?? NSNull()
            self?.callPage("onFold", [["posture": posture, "fold": frame]])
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
            peers.start(
                role: body["role"] as? String ?? "game",
                code: body["code"] as? String ?? "",
                token: body["token"] as? String ?? ""
            )
        case "peerStop":
            peers.stop()
        case "peerAnswer":
            if let id = body["id"] as? String {
                peers.answer(id: id, accept: body["accept"] as? Bool ?? false)
            }
        case "peerSend":
            if let data = body["data"] {
                peers.send(data, reliable: body["reliable"] as? Bool ?? true)
            }
        case "storeInfo":
            store.info()
        case "storeBuy":
            store.buy()
        case "storeRestore":
            store.restore()
        case "foldInfo":
            (web as? GameWebView)?.reportFold(force: true)
        case "askReview":
            // The app only asks. Apple decides whether the question shows and limits how often.
            if let scene = web?.window?.windowScene {
                AppStore.requestReview(in: scene)
            }
        case "qrCode":
            if let text = body["text"] as? String, let image = Self.qrCode(for: text) {
                callPage("onQrCode", [image])
            }
        case "share":
            if let text = body["url"] as? String, let url = URL(string: text), url.scheme == "https", let web {
                // Keep the caption and link in one plain-text item so iOS doesn't copy the caption as URL-encoded text.
                let item: Any
                if let note = body["text"] as? String, !note.isEmpty {
                    item = "\(note.prefix(200))\n\(url.absoluteString)"
                } else {
                    item = url
                }
                let sheet = UIActivityViewController(activityItems: [item], applicationActivities: nil)
                // An iPad shows the sheet as a popover and has to know where it comes from.
                sheet.popoverPresentationController?.sourceView = web
                sheet.popoverPresentationController?.sourceRect = CGRect(x: web.bounds.midX, y: web.bounds.midY, width: 0, height: 0)
                sheet.popoverPresentationController?.permittedArrowDirections = []
                web.window?.rootViewController?.present(sheet, animated: true)
            }
        case "openLink":
            // The legal pages open in the browser, the game stays where it is.
            if let text = body["url"] as? String, let url = URL(string: text), url.scheme == "https" {
                UIApplication.shared.open(url)
            }
        case "openSupport":
            openSupport(language: body["lang"] as? String)
        default:
            break
        }
    }

    private func openSupport(language: String?) {
        let subject: String
        let pageSuffix: String
        switch language {
        case "de": (subject, pageSuffix) = ("NoGo – Hilfe zur App", "")
        case "fr": (subject, pageSuffix) = ("NoGo – Assistance", "-fr")
        case "es": (subject, pageSuffix) = ("NoGo – Soporte", "-es")
        case "it": (subject, pageSuffix) = ("NoGo – Assistenza", "-it")
        default: (subject, pageSuffix) = ("NoGo – App support", "-en")
        }

        let bundle = Bundle.main
        let version = bundle.object(forInfoDictionaryKey: "CFBundleShortVersionString") as? String ?? "–"
        let build = bundle.object(forInfoDictionaryKey: "CFBundleVersion") as? String ?? "–"
        var mail = URLComponents()
        mail.scheme = "mailto"
        mail.path = "nogo@foxley.eu"
        mail.queryItems = [
            URLQueryItem(name: "subject", value: subject),
            URLQueryItem(name: "body", value: "\r\n\r\nNoGo \(version) (Build \(build))"),
        ]
        guard let url = mail.url else { return }
        UIApplication.shared.open(url) { opened in
            if !opened, let page = URL(string: "https://foxley.eu/nogo/support\(pageSuffix).html") {
                UIApplication.shared.open(page)
            }
        }
    }

    /// A QR code as a PNG data URL, black on white. Core Image draws it, so the page needs no code for it.
    private static func qrCode(for text: String) -> String? {
        guard text.utf8.count <= 300, let filter = CIFilter(name: "CIQRCodeGenerator") else { return nil }
        filter.setValue(Data(text.utf8), forKey: "inputMessage")
        filter.setValue("M", forKey: "inputCorrectionLevel")
        guard
            let small = filter.outputImage,
            let image = CIContext().createCGImage(small.transformed(by: CGAffineTransform(scaleX: 12, y: 12)), from: small.extent.applying(CGAffineTransform(scaleX: 12, y: 12))),
            let png = UIImage(cgImage: image).pngData()
        else { return nil }
        return "data:image/png;base64," + png.base64EncodedString()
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
