"""Speak "Open TextEdit." with a macOS voice (to a file, no microphone), transcribe it with Freefall's
local Parakeet v3, and read it with Freefall's instant grammar. Run from the repo with its .venv."""
import subprocess, tempfile, wave
from pathlib import Path

from freefall import instant
from freefall.audio import local_speech

with tempfile.TemporaryDirectory() as tmp:
    aiff, wav = Path(tmp, "a.aiff"), Path(tmp, "a.wav")
    subprocess.run(["say", "-v", "Samantha", "-o", str(aiff), "Open TextEdit."], check=True)
    subprocess.run(["afconvert", "-f", "WAVE", "-d", "LEI16@16000", "-c", "1", str(aiff), str(wav)], check=True)
    with wave.open(str(wav)) as w:
        pcm, rate = w.readframes(w.getnframes()), w.getframerate()
text = local_speech.Model("parakeet:v3").transcribe(pcm, rate)
print("spoken:      Open TextEdit.")
print("Parakeet v3:", text)
print("the grammar: open", repr(instant.match(text, platform="macos").text))
