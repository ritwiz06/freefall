// Only for the "before" run: lets the PR's OpenGuessTests.swift compile
// unchanged against main, where `find` is `installed` and there is no guess.
@testable import FreefallClient
@testable import FreefallCore
import Foundation

extension ApplicationNames {
    struct DidYouMean: Error, Equatable { let name: String }
    static func find(_ name: String, directories: [String], search: (String) -> [URL] = { _ in [] }) -> OpenTarget? {
        installed(name, directories: directories, search: search)
    }
    static func distance(_ a: [Character], _ b: [Character], atMost limit: Int) -> Int? { nil }
}
