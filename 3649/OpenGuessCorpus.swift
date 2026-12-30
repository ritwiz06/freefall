import Foundation
import Testing
@testable import FreefallClient
@testable import FreefallCore

/// Not for commit. Runs only with FREEFALL_GUESS_CORPUS=<out.tsv>: every app
/// in this Mac's app folders, typed or heard a little wrong, through the real
/// lookup and guess. Rows: kind, query, meant, resolved, guess.
@Suite struct OpenGuessCorpus {
    static let out = ProcessInfo.processInfo.environment["FREEFALL_GUESS_CORPUS"]

    /// One deletion, one neighbour swap, one doubled letter, one keyboard-
    /// neighbour substitution per position (the first letter kept), words
    /// fused, and one word split; each unique, never the name itself.
    static func typos(_ name: String) -> [(String, String)] {
        let near: [Character: String] = [
            "a": "s", "b": "v", "c": "x", "d": "s", "e": "r", "f": "g", "g": "h", "h": "j", "i": "o", "j": "k",
            "k": "l", "l": "k", "m": "n", "n": "m", "o": "p", "p": "o", "q": "w", "r": "t", "s": "a", "t": "y",
            "u": "i", "v": "b", "w": "e", "x": "z", "y": "u", "z": "x",
        ]
        let c = Array(name)
        var out: [(String, String)] = []
        for i in 1..<c.count where c[i].isLetter {
            var d = c; d.remove(at: i); out.append(("delete", String(d)))
            var dbl = c; dbl.insert(c[i], at: i); out.append(("double", String(dbl)))
            if let n = near[Character(c[i].lowercased())] {
                var s = c; s[i] = Character(n); out.append(("neighbour", String(s)))
            }
            if i + 1 < c.count, c[i + 1].isLetter, c[i] != c[i + 1] {
                var t = c; t.swapAt(i, i + 1); out.append(("swap", String(t)))
            }
        }
        if name.contains(" ") { out.append(("fused", name.replacingOccurrences(of: " ", with: ""))) }
        if !name.contains(" "), c.count >= 6 { out.append(("split", String(c[..<(c.count / 2)]) + " " + String(c[(c.count / 2)...]))) }
        var seen = Set<String>()
        return out.filter { $0.1.caseInsensitiveCompare(name) != .orderedSame && seen.insert($0.0 + "\t" + $0.1.lowercased()).inserted }
    }

    static let elsewhere = [
        "Slack", "Zoom", "Spotify", "Discord", "Notion", "Figma", "Microsoft Teams", "Teams", "Cursor", "Arc",
        "Obsidian", "Telegram", "Signal", "Firefox", "Brave", "Steam", "Docker", "Postman", "iTerm", "Warp",
        "Raycast", "Alfred", "Skype", "Dropbox", "OneDrive", "Evernote", "Todoist", "Trello", "Asana", "Linear",
        "Bear", "Things", "OmniFocus", "Fantastical", "Spark", "Airmail", "Outlook", "Word", "Excel", "PowerPoint",
        "Photoshop", "Illustrator", "Lightroom", "Premiere", "Final Cut Pro", "Logic Pro", "GarageBand", "iMovie",
        "Keynote", "Pages", "Numbers", "Xcode", "Android Studio", "IntelliJ IDEA", "PyCharm", "Sublime Text",
        "Atom", "Nova", "BBEdit", "Sketch", "Affinity Photo", "Pixelmator", "Blender", "Unity", "VLC", "IINA",
        "Plex", "Kindle", "Audible", "WhatsApp", "Messenger", "Signal Desktop", "Viber", "Webex", "GoToMeeting",
        "1Password", "Bitwarden", "LastPass", "Tor Browser", "Opera", "Vivaldi", "Edge", "Microsoft Edge",
        "Chrome", "Google Chrome", "Safari", "Mail", "Calendar", "Notes", "Reminders", "Photos", "Music",
        "Podcasts", "News", "Stocks", "Weather", "Clock", "Calculator", "Preview", "TextEdit", "Terminal",
        "Activity Monitor", "Disk Utility", "System Settings", "App Store", "FaceTime", "Messages", "Maps",
        "Contacts", "Freeform", "Shortcuts", "Home", "Books", "Voice Memos", "Passwords", "Phone", "Games",
    ]

    @Test(.enabled(if: ProcessInfo.processInfo.environment["FREEFALL_GUESS_CORPUS"] != nil)) func corpus() throws {
        let home = FileManager.default.homeDirectoryForCurrentUser.path
        let dirs = OpenTarget.appDirectories(home: home)
        let apps = ApplicationNames.candidates(in: dirs).map { $0.deletingPathExtension().lastPathComponent }
        let installed = Set(apps.map { $0.lowercased() })
        var rows = ["kind\tquery\tmeant\tresolved\tguess"]
        var asked: [(String, String, String)] = []
        func row(_ kind: String, _ q: String, _ meant: String) { asked.append((kind, q, meant)) }
        // FREEFALL_GUESS_ONLY_EXTRA=1: only the speech.py rows (the typo set takes ~20 min in a debug build)
        if ProcessInfo.processInfo.environment["FREEFALL_GUESS_ONLY_EXTRA"] == nil {
            for app in Set(apps).sorted() where ApplicationNames.folded(app) != nil {
                for (kind, q) in Self.typos(app) { row(kind, q, app) }
            }
            for name in Self.elsewhere where !installed.contains(name.lowercased()) { row("absent", name, "") }
        }
        // Rows from speech.py: kind, query (the name the grammar read), meant.
        if let extra = ProcessInfo.processInfo.environment["FREEFALL_GUESS_EXTRA"] {
            for path in extra.split(separator: ":") {
                for line in try String(contentsOfFile: String(path), encoding: .utf8).split(whereSeparator: \.isNewline) {  // csv writes \r\n, one Character in Swift
                    let f = line.split(separator: "\t", omittingEmptySubsequences: false).map(String.init)
                    if f.count == 3 { row(f[0], f[1], f[2]) }
                }
            }
        }
        // FREEFALL_GUESS_EVERY=6: every 6th row, about a minute instead of 5.5.
        if let n = ProcessInfo.processInfo.environment["FREEFALL_GUESS_EVERY"].flatMap(Int.init), n > 1 {
            asked = asked.enumerated().filter { $0.offset % n == 0 }.map(\.element)
        }
        // Each distinct name once, on every core.
        let names = Array(Set(asked.map { $0.1 })).sorted()
        let lock = NSLock()
        var answers: [String: (String, String)] = [:]
        DispatchQueue.concurrentPerform(iterations: names.count) { i in
            let q = names[i]
            var answer = ("", "")
            do {
                if case .app(let p)? = try ApplicationNames.find(q, directories: dirs) {
                    answer.0 = URL(fileURLWithPath: p).deletingPathExtension().lastPathComponent
                }
            } catch let close as ApplicationNames.DidYouMean { answer.1 = close.name } catch {}
            lock.withLock { answers[q] = answer }
        }
        for (kind, q, meant) in asked { rows.append([kind, q, meant, answers[q]!.0, answers[q]!.1].joined(separator: "\t")) }
        try (rows.joined(separator: "\n") + "\n").write(toFile: Self.out!, atomically: true, encoding: .utf8)
    }
}
