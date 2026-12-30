"""Spoken "Open <app>" for Apple's own apps, in eight system voices,
transcribed on this Mac by a local model, then read by Freefall's instant
grammar as the real path does. Writes rows (kind, query, meant) for the
Swift corpus harness and every transcript for review.

Run with the 0.4.0 checkout's venv, one model per run (memory):
  .venv/bin/python speech.py parakeet:v3 OUT_DIR
"""
import csv
import os
import subprocess
import sys
import tempfile
import wave
from pathlib import Path

from freefall import instant
from freefall.audio import local_speech

spec, out = sys.argv[1], Path(sys.argv[2])
out.mkdir(parents=True, exist_ok=True)
VOICES = ["Samantha", "Daniel", "Karen", "Moira", "Rishi", "Tessa", "Eddy (English (US))", "Flo (English (UK))"]
SPOKEN = {"FindMy": "Find My", "VoiceMemos": "Voice Memos"}
apps = sorted(
    p.stem
    for d in ("/System/Applications", "/System/Applications/Utilities")
    for p in Path(d).glob("*.app")
)
model = local_speech.Model(spec)
tag = spec.replace(":", "-")
rows, transcripts = [], []
with tempfile.TemporaryDirectory() as tmp:
    for app in apps:
        for voice in VOICES:
            aiff, wav = Path(tmp, "a.aiff"), Path(tmp, "a.wav")
            subprocess.run(["say", "-v", voice, "-o", str(aiff), f"Open {SPOKEN.get(app, app)}."], check=True)
            subprocess.run(["afconvert", "-f", "WAVE", "-d", "LEI16@16000", "-c", "1", str(aiff), str(wav)], check=True)
            with wave.open(str(wav)) as w:
                pcm, rate = w.readframes(w.getnframes()), w.getframerate()
            text = model.transcribe(pcm, rate)
            intent = instant.match(text, platform="macos")
            name = intent.text if intent is not None and intent.kind == "open" else ""
            transcripts.append((app, voice, text, name))
            if name:
                rows.append((f"speech-{tag}", name, app))
with open(out / f"speech-{tag}.tsv", "w", newline="") as f:
    csv.writer(f, delimiter="\t").writerows(rows)
with open(out / f"transcripts-{tag}.tsv", "w", newline="") as f:
    csv.writer(f, delimiter="\t").writerows([("app", "voice", "transcript", "open name")] + transcripts)
print(f"{spec}: {len(transcripts)} clips, {len(rows)} read as open <name>, {len(transcripts) - len(rows)} went elsewhere")
