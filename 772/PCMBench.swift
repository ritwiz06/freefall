import Foundation

@main
struct ChunkBenchmark {
    static func main() {
        let block = (0..<512).map { Int16(truncatingIfNeeded: $0 * 257 - 31_111) }
        // Simulate 128 seconds of 24 kHz input in 512-sample callbacks.
        let callbacks = 6_000
        var times: [Double] = []
        for trial in 0..<8 {
            var chunker = PCMChunker()
            var count = 0
            var checksum = 0
            let start = DispatchTime.now().uptimeNanoseconds
            for _ in 0..<callbacks {
                for chunk in chunker.push(block) {
                    count += chunk.count
                    checksum += Int(chunk.first!) + Int(chunk.last!)
                }
            }
            count += chunker.flush()?.count ?? 0
            let seconds = Double(DispatchTime.now().uptimeNanoseconds - start) / 1e9
            precondition(count == callbacks * block.count * 2)
            if trial > 0 { times.append(seconds) }
            if trial == 0 { print("bytes", count, "checksum", checksum) }
        }
        print("median_ms", times.sorted()[3] * 1000, "trials_ms", times.map { ($0 * 1000).rounded() })
    }
}
