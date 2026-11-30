import Foundation
import MultipeerConnectivity
import UIKit

/// Connects the game device with the table devices over Apple's MultipeerConnectivity
/// (Wi-Fi or Bluetooth, no internet, no server). It only carries JSON messages; what
/// they mean is decided by the game in Web/game.html.
///
/// The game device advertises itself, a table device searches and asks to join. The connection
/// is encrypted, but encryption does not say who is on the other end: a table device sends a
/// four-digit code and a token with its request, and the game device only lets it in after the
/// page has said yes (the players compare the code, or the page knows the token from earlier).
/// One table device at a time.
final class PeerLink: NSObject {
    /// connected devices: [["id": ..., "name": ...]]
    var onPeers: (([[String: String]]) -> Void)?
    /// a JSON message from a connected device: sender id, decoded message
    var onMessage: ((String, Any) -> Void)?
    /// advertising or searching could not start: "advertise" or "browse", the page words it for the players
    var onProblem: ((String) -> Void)?
    /// game device: a table device asks to join, ["id": ..., "code": ..., "token": ...]. The page answers with answer(id:accept:).
    var onRequest: (([String: String]) -> Void)?

    /// Also listed under NSBonjourServices in Info.plist. Without that entry iOS blocks the search.
    private static let serviceType = "forbiddenwords"

    private let peerID = MCPeerID(displayName: PeerLink.deviceName())
    private var session: MCSession?
    private var advertiser: MCNearbyServiceAdvertiser?
    private var browser: MCNearbyServiceBrowser?
    private var role: String?

    /// How long a table device waits for the answer. The players have to compare a code in that time.
    private static let inviteTimeout: TimeInterval = 60
    /// table device: what it shows on screen and sends with its request
    private var code = ""
    private var token = ""
    /// table device: counts the requests, so that only the latest one starts the search over
    private var asked = 0
    /// table device: the connection that just ended had been accepted
    private var wasLinked = false
    /// game device: requests the page has not answered yet
    private var waiting: [String: (at: Date, answer: (Bool, MCSession?) -> Void)] = [:]

    // MARK: - Control

    /// role: "game" or "table". A table device brings the code it shows and its token.
    func start(role: String, code: String = "", token: String = "") {
        stop()
        self.role = role
        self.code = code
        self.token = token

        let session = MCSession(peer: peerID, securityIdentity: nil, encryptionPreference: .required)
        session.delegate = self
        self.session = session

        if role == "table" {
            let browser = MCNearbyServiceBrowser(peer: peerID, serviceType: Self.serviceType)
            browser.delegate = self
            browser.startBrowsingForPeers()
            self.browser = browser
        } else {
            let advertiser = MCNearbyServiceAdvertiser(
                peer: peerID,
                discoveryInfo: ["role": "game"],
                serviceType: Self.serviceType
            )
            advertiser.delegate = self
            advertiser.startAdvertisingPeer()
            self.advertiser = advertiser
        }
        reportPeers()
    }

    func stop() {
        role = nil
        advertiser?.stopAdvertisingPeer()
        advertiser?.delegate = nil
        advertiser = nil
        browser?.stopBrowsingForPeers()
        browser?.delegate = nil
        browser = nil
        waiting.removeAll()
        asked += 1
        session?.delegate = nil
        session?.disconnect()
        session = nil
        reportPeers()
    }

    /// Connections do not survive the app going to the background. Call this when it is active again.
    func resume() {
        guard let role else { return }
        if session?.connectedPeers.isEmpty ?? true {
            start(role: role, code: code, token: token)
        }
    }

    /// The page decided about a request to join.
    func answer(id: String, accept: Bool) {
        guard let entry = waiting.removeValue(forKey: id) else { return }
        guard let session, Date().timeIntervalSince(entry.at) < Self.inviteTimeout else { return }
        let join = accept && session.connectedPeers.isEmpty
        entry.answer(join, join ? session : nil)
    }

    func send(_ object: Any, reliable: Bool) {
        guard
            let session, !session.connectedPeers.isEmpty,
            JSONSerialization.isValidJSONObject(object),
            let data = try? JSONSerialization.data(withJSONObject: object)
        else { return }
        try? session.send(data, toPeers: session.connectedPeers, with: reliable ? .reliable : .unreliable)
    }

    // MARK: - Helpers

    /// MCPeerID accepts at most 63 bytes and no empty name.
    private static func deviceName() -> String {
        var name = UIDevice.current.name
        while name.utf8.count > 60 {
            name.removeLast()
        }
        return name.isEmpty ? "Device" : name
    }

    /// What a table device sends with its request. It comes from a device nobody has confirmed yet,
    /// so it is checked like any other input: four digits and a hexadecimal token, nothing else.
    private static func request(from context: Data?) -> (code: String, token: String)? {
        guard
            let context, context.count <= 200,
            let object = (try? JSONSerialization.jsonObject(with: context)) as? [String: Any],
            let code = object["code"] as? String, let token = object["token"] as? String,
            code.count == 4, code.allSatisfy({ $0.isASCII && $0.isNumber }),
            (16...64).contains(token.count), token.allSatisfy({ $0.isASCII && $0.isHexDigit })
        else { return nil }
        return (code, token)
    }

    private func reportPeers() {
        let peers = session?.connectedPeers ?? []
        onPeers?(peers.map { ["id": String($0.hash), "name": $0.displayName] })
    }

    /// A game device that stays visible is not reported a second time, so the search starts over.
    private func searchAgain(after delay: TimeInterval = 1) {
        DispatchQueue.main.asyncAfter(deadline: .now() + delay) { [weak self] in
            guard let self, self.role == "table", let browser = self.browser else { return }
            guard self.session?.connectedPeers.isEmpty ?? true else { return }
            browser.stopBrowsingForPeers()
            browser.startBrowsingForPeers()
        }
    }
}

// MARK: - MCSessionDelegate

extension PeerLink: MCSessionDelegate {
    func session(_ session: MCSession, peer peerID: MCPeerID, didChange state: MCSessionState) {
        DispatchQueue.main.async { [weak self] in
            guard let self, session === self.session else { return }
            self.reportPeers()
            if state == .connected {
                self.wasLinked = true
            }
            if state == .notConnected, self.role == "table" {
                // Back at once after a lost connection; after a refusal the next request can wait a little.
                self.searchAgain(after: self.wasLinked ? 1 : 5)
                self.wasLinked = false
            }
        }
    }

    func session(_ session: MCSession, didReceive data: Data, fromPeer peerID: MCPeerID) {
        guard let object = try? JSONSerialization.jsonObject(with: data) else { return }
        let sender = String(peerID.hash)
        DispatchQueue.main.async { [weak self] in
            guard let self, session === self.session else { return }
            self.onMessage?(sender, object)
        }
    }

    func session(_ session: MCSession, didReceive stream: InputStream, withName streamName: String, fromPeer peerID: MCPeerID) {}

    func session(_ session: MCSession, didStartReceivingResourceWithName resourceName: String, fromPeer peerID: MCPeerID, with progress: Progress) {}

    func session(_ session: MCSession, didFinishReceivingResourceWithName resourceName: String, fromPeer peerID: MCPeerID, at localURL: URL?, withError error: Error?) {}
}

// MARK: - MCNearbyServiceAdvertiserDelegate (game device)

extension PeerLink: MCNearbyServiceAdvertiserDelegate {
    func advertiser(
        _ advertiser: MCNearbyServiceAdvertiser,
        didReceiveInvitationFromPeer peerID: MCPeerID,
        withContext context: Data?,
        invitationHandler: @escaping (Bool, MCSession?) -> Void
    ) {
        DispatchQueue.main.async { [weak self] in
            // one table device at a time, and only one that says which code it shows
            guard
                let self, advertiser === self.advertiser,
                let session = self.session, session.connectedPeers.isEmpty,
                let ask = Self.request(from: context)
            else {
                invitationHandler(false, nil)
                return
            }
            let now = Date()
            self.waiting = self.waiting.filter { now.timeIntervalSince($0.value.at) < Self.inviteTimeout }
            guard self.waiting.count < 8 else {
                invitationHandler(false, nil)
                return
            }
            let id = UUID().uuidString
            self.waiting[id] = (at: now, answer: invitationHandler)
            self.onRequest?(["id": id, "code": ask.code, "token": ask.token])
        }
    }

    func advertiser(_ advertiser: MCNearbyServiceAdvertiser, didNotStartAdvertisingPeer error: Error) {
        DispatchQueue.main.async { [weak self] in
            self?.onProblem?("advertise")
        }
    }
}

// MARK: - MCNearbyServiceBrowserDelegate (table device)

extension PeerLink: MCNearbyServiceBrowserDelegate {
    func browser(_ browser: MCNearbyServiceBrowser, foundPeer peerID: MCPeerID, withDiscoveryInfo info: [String: String]?) {
        DispatchQueue.main.async { [weak self] in
            guard let self, browser === self.browser, let session = self.session else { return }
            guard info?["role"] == "game", session.connectedPeers.isEmpty else { return }
            let context = try? JSONSerialization.data(withJSONObject: ["code": self.code, "token": self.token])
            browser.invitePeer(peerID, to: session, withContext: context, timeout: Self.inviteTimeout)
            // No answer in time (nobody confirmed the code, or the game device did not want to answer): ask again.
            self.asked += 1
            let round = self.asked
            DispatchQueue.main.asyncAfter(deadline: .now() + Self.inviteTimeout + 2) { [weak self] in
                guard let self, self.asked == round else { return }
                self.searchAgain(after: 0)
            }
        }
    }

    func browser(_ browser: MCNearbyServiceBrowser, lostPeer peerID: MCPeerID) {}

    func browser(_ browser: MCNearbyServiceBrowser, didNotStartBrowsingForPeers error: Error) {
        DispatchQueue.main.async { [weak self] in
            self?.onProblem?("browse")
        }
    }
}
