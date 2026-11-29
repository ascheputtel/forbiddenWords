import AVFoundation
import UIKit

/// Plays the short game sounds from the bundle. The web version synthesises them
/// with WebAudio; in the app they are played natively, so that the buzzer is heard
/// even when the phone is muted. Music that is playing on the device keeps playing.
final class SoundBox {
    private var players: [String: AVAudioPlayer] = [:]
    private let haptics = UINotificationFeedbackGenerator()

    init() {
        let session = AVAudioSession.sharedInstance()
        try? session.setCategory(.playback, mode: .default, options: [.mixWithOthers])
        try? session.setActive(true)

        for name in ["ok", "skip", "buzz", "tick", "end", "win"] {
            guard
                let url = Bundle.main.url(forResource: name, withExtension: "wav", subdirectory: "Web"),
                let player = try? AVAudioPlayer(contentsOf: url)
            else { continue }
            player.prepareToPlay()
            players[name] = player
        }
    }

    func play(_ name: String) {
        if let player = players[name] {
            player.currentTime = 0
            player.play()
        }
        switch name {
        case "buzz", "end":
            haptics.notificationOccurred(.error)
        case "ok", "win":
            haptics.notificationOccurred(.success)
        default:
            break
        }
    }
}
