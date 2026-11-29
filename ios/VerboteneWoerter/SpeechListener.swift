import AVFoundation
import Foundation
import Speech
import UIKit

/// Listens through the microphone and turns German speech into text with Apple's
/// Speech framework. If the iPhone has the German model, recognition is forced to
/// run on the device (`requiresOnDeviceRecognition`), so no audio leaves the phone.
///
/// While the microphone is on it also reports how loud it is. A table device uses
/// only that part (`startMeter`): it measures the level and recognises nothing.
final class SpeechListener {
    /// state: "starting" | "listening" | "ready" | "unavailable", plus a note shown to the players
    var onState: ((String, String) -> Void)?
    /// transcript of the current recognition task, and whether it is final
    var onHeard: ((String, Bool) -> Void)?
    /// a new recognition task started, its transcript begins empty
    var onReset: (() -> Void)?
    /// microphone level in dBFS, about ten times per second while the microphone is on
    var onLevel: ((Double) -> Void)?
    /// level-only mode: is it running, plus a note shown to the players
    var onMeter: ((Bool, String) -> Void)?

    /// speech recognition is running
    private(set) var isRunning = false
    /// level-only mode is running
    private var isMetering = false
    private var engineRunning = false

    private let recognizer = SFSpeechRecognizer(locale: Locale(identifier: "de-DE"))
    private let engine = AVAudioEngine()
    private let lock = NSLock()
    private var request: SFSpeechAudioBufferRecognitionRequest?
    private var task: SFSpeechRecognitionTask?
    private var generation = 0
    private var hints: [String] = []
    private var recentRestarts: [Date] = []

    // Level measurement. Written by startEngine before the tap exists, then used only on the audio thread.
    private var levelSum = 0.0
    private var levelFrames = 0
    private var levelInterval = 4800

    private var runsOnDevice: Bool {
        recognizer?.supportsOnDeviceRecognition ?? false
    }

    init() {
        let session = AVAudioSession.sharedInstance()
        try? session.setCategory(.playAndRecord, mode: .default, options: [.defaultToSpeaker])
        try? session.setAllowHapticsAndSystemSoundsDuringRecording(true)
    }

    // MARK: - Speech recognition

    func start() {
        guard !isRunning else { return }
        onState?("starting", "")
        SFSpeechRecognizer.requestAuthorization { [weak self] status in
            DispatchQueue.main.async {
                guard let self else { return }
                guard status == .authorized else {
                    self.onState?("unavailable", "Die Spracherkennung wurde nicht erlaubt.")
                    return
                }
                AVAudioSession.sharedInstance().requestRecordPermission { granted in
                    DispatchQueue.main.async {
                        guard granted else {
                            self.onState?("unavailable", "Das Mikrofon wurde nicht erlaubt.")
                            return
                        }
                        self.begin()
                    }
                }
            }
        }
    }

    func stop(note: String) {
        guard isRunning else {
            onState?("ready", note)
            return
        }
        isRunning = false
        generation += 1
        if !isMetering {
            stopEngine()
        }
        lock.lock()
        let oldRequest = request
        request = nil
        lock.unlock()
        oldRequest?.endAudio()
        task?.cancel()
        task = nil
        onState?("ready", note)
    }

    /// Words of the current card. They bias the recogniser towards these words,
    /// and every card starts a fresh transcript.
    func setHints(_ words: [String]) {
        hints = words
        if isRunning {
            startTask()
        }
    }

    // MARK: - Level only (table device)

    func startMeter() {
        guard !isMetering else {
            onMeter?(true, "")
            return
        }
        AVAudioSession.sharedInstance().requestRecordPermission { [weak self] granted in
            DispatchQueue.main.async {
                guard let self, !self.isMetering else { return }
                guard granted else {
                    self.onMeter?(false, "Das Mikrofon wurde nicht erlaubt.")
                    return
                }
                if let problem = self.startEngine() {
                    self.onMeter?(false, problem)
                    return
                }
                self.isMetering = true
                self.onMeter?(true, "")
            }
        }
    }

    func stopMeter() {
        guard isMetering else { return }
        isMetering = false
        if !isRunning {
            stopEngine()
        }
    }

    // MARK: - Microphone

    /// Starts the microphone. Returns a note for the players if that failed.
    private func startEngine() -> String? {
        if engineRunning {
            return nil
        }
        do {
            try AVAudioSession.sharedInstance().setActive(true)

            let input = engine.inputNode
            let format = input.outputFormat(forBus: 0)
            guard format.sampleRate > 0, format.channelCount > 0 else {
                return "Kein Mikrofon gefunden."
            }
            levelSum = 0
            levelFrames = 0
            levelInterval = max(1, Int(format.sampleRate / 10))

            input.removeTap(onBus: 0)
            input.installTap(onBus: 0, bufferSize: 1024, format: format) { [weak self] buffer, _ in
                guard let self else { return }
                self.lock.lock()
                let current = self.request
                self.lock.unlock()
                current?.append(buffer)
                self.measure(buffer)
            }
            engine.prepare()
            try engine.start()
        } catch {
            engine.stop()
            engine.inputNode.removeTap(onBus: 0)
            return "Das Mikrofon konnte nicht gestartet werden."
        }
        engineRunning = true
        return nil
    }

    private func stopEngine() {
        guard engineRunning else { return }
        engineRunning = false
        engine.stop()
        engine.inputNode.removeTap(onBus: 0)
    }

    /// Runs on the audio thread. Adds up the signal energy and reports the level
    /// (root mean square, in decibels relative to full scale) about every 100 ms.
    private func measure(_ buffer: AVAudioPCMBuffer) {
        guard let samples = buffer.floatChannelData?[0] else { return }
        let count = Int(buffer.frameLength)
        guard count > 0 else { return }

        var sum: Float = 0
        for index in 0..<count {
            let sample = samples[index]
            sum += sample * sample
        }
        levelSum += Double(sum)
        levelFrames += count
        guard levelFrames >= levelInterval else { return }

        let rms = (levelSum / Double(levelFrames)).squareRoot()
        levelSum = 0
        levelFrames = 0
        guard rms.isFinite else { return }
        let level = 20 * log10(max(rms, 0.000_01))
        DispatchQueue.main.async { [weak self] in
            self?.onLevel?(level)
        }
    }

    // MARK: - Recognition

    private func begin() {
        guard !isRunning else { return }
        guard let recognizer, recognizer.isAvailable else {
            onState?("unavailable", "Die Spracherkennung für Deutsch ist gerade nicht verfügbar.")
            return
        }
        if let problem = startEngine() {
            onState?("unavailable", problem)
            return
        }

        isRunning = true
        recentRestarts = []
        startTask()
        onState?(
            "listening",
            runsOnDevice
                ? "Hört zu. Die Erkennung läuft auf dem iPhone. Sag etwas zum Testen."
                : "Hört zu. Die Erkennung läuft über Apple-Server, weil dieses Gerät Deutsch nicht lokal erkennt."
        )
    }

    private func startTask() {
        guard isRunning, let recognizer else { return }
        generation += 1
        let currentGeneration = generation

        let newRequest = SFSpeechAudioBufferRecognitionRequest()
        newRequest.shouldReportPartialResults = true
        newRequest.taskHint = .dictation
        newRequest.contextualStrings = hints
        if recognizer.supportsOnDeviceRecognition {
            newRequest.requiresOnDeviceRecognition = true
        }
        if #available(iOS 16.0, *) {
            newRequest.addsPunctuation = false
        }

        lock.lock()
        let oldRequest = request
        request = newRequest
        lock.unlock()
        oldRequest?.endAudio()
        task?.cancel()

        task = recognizer.recognitionTask(with: newRequest) { [weak self] result, error in
            DispatchQueue.main.async {
                guard let self, currentGeneration == self.generation else { return }
                if let result {
                    self.recentRestarts = []
                    self.onHeard?(result.bestTranscription.formattedString, result.isFinal)
                }
                let finished = error != nil || (result?.isFinal ?? false)
                if finished, self.isRunning {
                    // The task ended on its own (pause in speech, time limit, error): keep listening.
                    self.restartSoon()
                }
            }
        }
        onReset?()
    }

    private func restartSoon() {
        let now = Date()
        recentRestarts = recentRestarts.filter { now.timeIntervalSince($0) < 10 }
        recentRestarts.append(now)
        if recentRestarts.count > 8 {
            stop(note: "Die Spracherkennung bricht ab. Antippen zum Neustart.")
            return
        }
        let expected = generation
        DispatchQueue.main.asyncAfter(deadline: .now() + 0.3) { [weak self] in
            guard let self, self.isRunning, self.generation == expected else { return }
            self.startTask()
        }
    }
}

/// Plays the short game sounds from the bundle. The web version synthesises them
/// with WebAudio; in the app they are played natively so that the web view never
/// touches the audio session while the microphone is recording.
final class SoundBox {
    private var players: [String: AVAudioPlayer] = [:]
    private let haptics = UINotificationFeedbackGenerator()

    init() {
        for name in ["ok", "skip", "buzz", "heard", "tick", "end", "win"] {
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
