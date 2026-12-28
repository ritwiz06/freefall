#!/bin/sh
# pcm_bench.sh REF : builds PCMChunker from REF's Audio.swift with -O and
# times 128 s of synthetic 24 kHz input in 512-sample callbacks (7 trials).
set -eu
ref=$1; here=$(cd "$(dirname "$0")" && pwd); work=$(mktemp -d)
{ echo "import Foundation"; git show "$ref:app/Sources/FreefallClient/Audio.swift" | awk '/^public struct PCMChunker/,/^}/'; } > "$work/Chunker.swift"
xcrun swiftc -O -parse-as-library "$work/Chunker.swift" "$here/PCMBench.swift" -o "$work/bench" 2>&1 | grep -v "ld: warning" || true
echo "$ref ($(git rev-parse --short "$ref")):"; "$work/bench"
