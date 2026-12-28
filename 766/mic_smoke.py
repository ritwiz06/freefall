"""Floating mic, end to end on this Mac with no microphone, screen or input.

Run from the repository root after `cd app && swift build`:

    HF_HUB_OFFLINE=1 .venv/bin/python mic_smoke.py

Starts a brain on a loopback port (local Parakeet v3 speech, Dry-run), builds
a small client from the app's own FreefallApp objects (AppState and the
floating panel), clicks the panel on through Accessibility, feeds two
generated WAVs through AppState's microphone handler, clicks it off and feeds
a third. Screen capture is off (quiet session) and the mic device is never
opened: `startFloatingMicInput` is replaced, and the samples are handed to
the same handler a real buffer reaches.
"""

import asyncio
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from websockets.asyncio.server import serve

from freefall.bench_live import make_wav
from freefall.config import Config
from freefall.server import Hub
from freefall.server.session import Session

HERE = Path(__file__).resolve().parent
ROOT = Path.cwd()
original = Session.emit
started = time.monotonic()


async def log(self, kind, **fields):
    t = f"{time.monotonic() - started:5.1f}s"
    if kind == "computer.commands":
        print(t, "brain sent:", [c["line"] for c in fields["cmds"]], [c["mode"] for c in fields["cmds"]], flush=True)
    if kind == "task.updated":
        print(t, "task:", fields["title"], "->", fields["state"], flush=True)
    if kind == "error":
        print(t, "error:", fields, flush=True)
    return await original(self, kind, **fields)


Session.emit = log
build = ROOT / "app/.build/arm64-apple-macosx/debug"
work = Path(tempfile.mkdtemp(prefix="freefall-mic-smoke-"))
client = work / "mic-smoke"
subprocess.run(
    ["xcrun", "swiftc", "-swift-version", "5", "-parse-as-library", "-I", str(build / "Modules"),
     str(HERE / "MicSmoke.swift"), "@" + str(build / "FreefallApp.product/Objects.LinkFileList"), "-o", str(client)],
    check=True,
)
wavs = [make_wav(text, work / name) for text, name in [("Open Google Chrome.", "chrome.wav"), ("Open Calculator.", "calculator.wav")]]
print("generated speech:", [w.name for w in wavs], flush=True)


async def run():
    cfg = Config(provider="ollama:qwen3-vl:4b-instruct", stt="parakeet:v3", decider="local", data_dir=str(work / "data"))
    async with serve(Hub(cfg).websocket, "127.0.0.1", 0, origins=[None]) as server:
        url = f"ws://127.0.0.1:{server.sockets[0].getsockname()[1]}/v1/session"
        p = await asyncio.create_subprocess_exec(str(client), url, *map(str, wavs))
        sys.exit(await p.wait())


asyncio.run(run())
