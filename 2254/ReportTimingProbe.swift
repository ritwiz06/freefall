import Foundation
@testable import FreefallClient
import FreefallCore
import Testing

/// Times three state reports while a Background launch never appears, with
/// the normal launch timeout. Copy into app/Tests/FreefallClientTests/ and run
/// `scripts/test.sh --filter reportTimingProbe`.
@MainActor @Test func reportTimingProbe() throws {
    var config = SessionConfig()
    config.mode = .background
    config.captureEnabled = false
    config.inputTap = false
    let session = ClientSession(config: config)
    session.readingFocus = true  // no AX read of the real foreground app
    let e = session.executor
    e.resolveOpen = { _ in .app(path: "/tmp/Fixture.app") }
    e.performOpen = { _, _ in nil }
    var lookups = 0
    e.runningPID = { _ in lookups += 1; return nil }
    #expect(e.execute(.open(target: "Fixture"), mapping: nil).ok)
    var out: [String] = []
    for i in 0..<3 {
        let before = lookups
        let t0 = Date()
        session.publishState(force: i > 0)
        out.append(String(format: "%.1f ms, %d lookups", Date().timeIntervalSince(t0) * 1000, lookups - before))
    }
    print("state reports, launchWait=\(e.launchWait)s: " + out.joined(separator: " | "))
}
