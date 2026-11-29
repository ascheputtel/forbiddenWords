import Foundation
import MultipeerConnectivity
import UIKit

/// Connects the game device with the table devices over Apple's MultipeerConnectivity
/// (Wi-Fi or Bluetooth, no internet, no server). It only carries JSON messages; what
/// they mean is decided by the game in Web/game.html.
///
/// The game device advertises itself, a table device searches and joins. The connection
/// is encrypted. Any nearby device that runs this app as a table device may join.
final class PeerLink: NSObject {
    /// connected devices: [["id": ..., "name": ...]]
    var onPeers: (([[String: String]]) -> Void)?
    /// a JSON message from a connected device: sender id, decoded message
    var onMessage: ((String, Any) -> Void)?
    /// advertising or searching could not start: note for the players
    var onProblem: ((String) -> Void)?

    /// Also listed under NSBonjourServices in Info.plist. Without that entry iOS blocks the search.
    private static let serviceType = "forbiddenwords"

    private let peerID = MCPeerID(displayName: PeerLink.deviceName())
    private var session: MCSession?
    private var advertiser: MCNearbyServiceAdvertiser?
    private var browser: MCNearbyServiceBrowser?
    private var role: String?

    // MARK: - Control

    /// role: "game" or "table"
    func start(role: String) {
        stop()
        self.role = role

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
        session?.delegate = nil
        session?.disconnect()
        session = nil
        reportPeers()
    }

    /// Connections do not survive the app going to the background. Call this when it is active again.
    func resume() {
        guard let role else { return }
        if session?.connectedPeers.isEmpty ?? true {
            start(role: role)
        }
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
        return name.isEmpty ? "Gerät" : name
    }

    private func reportPeers() {
        let peers = session?.connectedPeers ?? []
        onPeers?(peers.map { ["id": String($0.hash), "name": $0.displayName] })
    }

    /// A game device that stays visible is not reported a second time, so the search starts over.
    private func searchAgain() {
        DispatchQueue.main.asyncAfter(deadline: .now() + 1) { [weak self] in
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
            if state == .notConnected, self.role == "table" {
                self.searchAgain()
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
            let session = self?.session
            invitationHandler(session != nil, session)
        }
    }

    func advertiser(_ advertiser: MCNearbyServiceAdvertiser, didNotStartAdvertisingPeer error: Error) {
        DispatchQueue.main.async { [weak self] in
            self?.onProblem?("Die Verbindung konnte nicht starten. Ist „Lokales Netzwerk“ für die App erlaubt?")
        }
    }
}

// MARK: - MCNearbyServiceBrowserDelegate (table device)

extension PeerLink: MCNearbyServiceBrowserDelegate {
    func browser(_ browser: MCNearbyServiceBrowser, foundPeer peerID: MCPeerID, withDiscoveryInfo info: [String: String]?) {
        DispatchQueue.main.async { [weak self] in
            guard let self, browser === self.browser, let session = self.session else { return }
            guard info?["role"] == "game", session.connectedPeers.isEmpty else { return }
            browser.invitePeer(peerID, to: session, withContext: nil, timeout: 15)
        }
    }

    func browser(_ browser: MCNearbyServiceBrowser, lostPeer peerID: MCPeerID) {}

    func browser(_ browser: MCNearbyServiceBrowser, didNotStartBrowsingForPeers error: Error) {
        DispatchQueue.main.async { [weak self] in
            self?.onProblem?("Die Suche konnte nicht starten. Ist „Lokales Netzwerk“ für die App erlaubt?")
        }
    }
}
