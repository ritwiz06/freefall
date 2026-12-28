import AppKit
import ApplicationServices
import AVFAudio
import Foundation
import SwiftUI
@testable import FreefallApp
import FreefallClient
import FreefallCore

enum SmokeError: Error { case failed(String) }
func require(_ ok: Bool, _ why: String) throws { if !ok { throw SmokeError.failed(why) } }
func attr(_ el: AXUIElement, _ key: String) -> CFTypeRef? {
    var v: CFTypeRef?
    return AXUIElementCopyAttributeValue(el, key as CFString, &v) == .success ? v : nil
}
func button(_ name: String) -> AXUIElement? {
    var queue = (attr(AXUIElementCreateApplication(getpid()), "AXWindows") as? [AXUIElement]) ?? []
    while let next = queue.popLast() {
        if attr(next,"AXRole") as? String == "AXButton" && (attr(next,"AXTitle") as? String == name || attr(next,"AXDescription") as? String == name) { return next }
        queue += attr(next,"AXChildren") as? [AXUIElement] ?? []
    }
    return nil
}
/// The app's microphone with no device: `start()` only counts, and `play`
/// hands a generated WAV to the same chunk callback a real buffer reaches,
/// in 40 ms chunks of 24 kHz PCM16, then one second of silence.
final class GeneratedSpeech: MicrophoneStreaming {
    var onChunk: ((Data) -> Void)?
    var onLevel: ((Double) -> Void)?
    var deviceID: UInt32?
    var starts = 0
    func start() throws { starts += 1 }
    func stop() {}
    func play(_ path: String) throws {
        let file = try AVAudioFile(forReading: URL(fileURLWithPath: path), commonFormat: .pcmFormatInt16, interleaved: true)
        try require(file.processingFormat.sampleRate == 24000 && file.processingFormat.channelCount == 1, "need 24 kHz mono")
        let buf = AVAudioPCMBuffer(pcmFormat: file.processingFormat, frameCapacity: AVAudioFrameCount(file.length))!
        try file.read(into: buf)
        var pcm = Data(bytes: buf.int16ChannelData![0], count: Int(buf.frameLength) * 2)
        pcm.append(Data(count: 48000))
        for offset in stride(from: 0, to: pcm.count, by: 1920) {
            onChunk?(pcm.subdata(in: offset..<min(offset + 1920, pcm.count)))
        }
    }
}
@main struct Smoke {
    @MainActor static func main() {
        NSApplication.shared.setActivationPolicy(.prohibited)
        Task { @MainActor in
            do { try await run(); exit(0) }
            catch { NSLog("Smoke failed %@", String(describing: error)); exit(1) }
        }
        NSApplication.shared.run()
    }
    @MainActor static func run() async throws {
        let app = NSApplication.shared
        app.setActivationPolicy(.prohibited)
        let suite = "test.freefall.floating-mic-smoke."+UUID().uuidString
        let defaults = UserDefaults(suiteName: suite)!
        let temp = FileManager.default.temporaryDirectory.appendingPathComponent(UUID().uuidString)
        HistoryStore.enabled = false
        let speech = GeneratedSpeech()
        let state = AppState(store: defaults, memory: MemoryStore(directory: temp), mic: speech)
        state.quietSessions = true
        state.autoStartBrain = false  // this smoke runs its own brain on a loopback port
        state.keyIsSaved = { _ in false }
        state.mode = .dryRun
        state.provider = "Local"
        state.model = "qwen3-vl:4b-instruct"
        state.chatgptSignIn = .missing
        state.companion.memoryEnabled = false
        state.consent = Disclosure.Consent(accepted: Set(state.recipients(includeLive: false)))
        state.requestFloatingMicAccess = { $0(true) }
        let w = FloatingMicPanel(state: state, openCommands: {}, openSettings: {}, hide: { state.stopFloatingMic() })
        w.alphaValue = 0
        w.orderBack(nil)
        defer { w.orderOut(nil); state.stopFloatingMic(); state.session?.close(); defaults.removePersistentDomain(forName: suite) }
        state.openSession(at: URL(string: CommandLine.arguments[1])!)
        func wait(_ stage: String, _ condition: () -> Bool) async throws {
            let deadline = Date().addingTimeInterval(15)
            while !condition() && Date() < deadline { try await Task.sleep(for: .milliseconds(100)) }
            if !condition() { print("Synthetic tasks at timeout",state.tasks.map { ($0.title,$0.state,$0.steps.map(\.line)) }) }; try require(condition(), stage + ": " + (state.floatingMicProblem ?? String(describing: state.status)))
        }
        try await wait("connect") { state.supportsHandsFree && state.status == .connected }
        func click(_ name: String) async throws {
            try await wait(name) { button(name) != nil }
            try require(AXUIElementPerformAction(button(name)!, kAXPressAction as CFString) == .success, name)
        }
        func play(_ path: String) throws { try speech.play(path) }
        try require(!w.canBecomeKey && !w.canBecomeMain, "panel takes focus")
        try await click("Turn microphone on")
        try await wait("mic on") { state.listening }
        try play(CommandLine.arguments[2])
        try await wait("first request") { state.tasks.contains { $0.state == "done" && $0.title.localizedCaseInsensitiveContains("Google Chrome") } }
        try require(state.listening, "mic closed after first request")
        try play(CommandLine.arguments[3])
        try await wait("second request") { state.tasks.contains { $0.state == "done" && $0.title.localizedCaseInsensitiveContains("Calculator") && $0.steps.contains { $0.line.lowercased() == "open \"calculator\"" && $0.ok } } }
        try await click("Turn microphone off")
        try await wait("mic off") { !state.listening && !state.floatingRequested }
        try play(CommandLine.arguments[3])
        try await Task.sleep(for: .seconds(1))
        try require(speech.starts == 1 && state.tasks.count == 2, "unexpected extra task or activation")
        print("Floating button: on, two separate spoken requests completed in Dry-run, off. Audio after off created zero tasks.")
    }
}
