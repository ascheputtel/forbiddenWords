import AVFoundation
import UIKit

/// Plays the short game sounds from the bundle. The web version synthesises them
/// with WebAudio; in the app they are played natively, so that the buzzer is heard
/// even when the phone is muted. Music that is playing on the device keeps playing.
///
/// Everything that touches audio runs on one queue of its own. Starting the audio session
/// can take a moment, and on the main thread that moment would freeze the screen
/// (Xcode reports it as "AVAudioSession Hang Risk").
final class SoundBox {
    private let audio = DispatchQueue(label: "de.foxley.verbotenewoerter.sound", qos: .userInitiated)
    /// only read and written on `audio`
    private var players: [String: AVAudioPlayer] = [:]
    private let haptics = UINotificationFeedbackGenerator()

    init() {
        audio.async { [weak self] in
            let session = AVAudioSession.sharedInstance()
            try? session.setCategory(.playback, mode: .default, options: [.mixWithOthers])
            try? session.setActive(true)

            var loaded: [String: AVAudioPlayer] = [:]
            for name in ["ok", "skip", "buzz", "tick", "end", "win"] {
                guard
                    let url = Bundle.main.url(forResource: name, withExtension: "wav", subdirectory: "Web"),
                    let player = try? AVAudioPlayer(contentsOf: url)
                else { continue }
                player.prepareToPlay()
                loaded[name] = player
            }
            self?.players = loaded
        }
    }

    /// Called on the main thread. A sound asked for while the sounds are still loading plays right after.
    func play(_ name: String) {
        audio.async { [weak self] in
            guard let player = self?.players[name] else { return }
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
