#!/usr/bin/env python3
"""Record real terminal commands and render them as an MP4.

    termcast.py OUT.mp4 --cwd DIR [--title TEXT] -- 'cmd one' 'cmd two' ...

Each command runs in /bin/sh inside DIR. Output is captured as it arrives,
with its real timestamps; pauses longer than IDLE seconds are shortened in
the video (as asciinema's idle limit does). Personal path prefixes are
shortened before rendering. A .cast-like JSON log of the raw capture is
written next to the video so every frame can be traced to real output.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import select
import subprocess
import tempfile
import time
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

COLS, ROWS = 110, 34
IDLE = 0.8
FPS_MIN_HOLD = 0.04
ANSI = re.compile(r"\x1b\[[0-9;?]*[ -/]*[@-~]|\x1b\][^\x07]*\x07|\r(?!\n)")
HOME = str(Path.home())
REDACT = [
    (str(Path(__file__).resolve().parents[3]) + "/.scratch/local/", "…/"),
    (str(Path(__file__).resolve().parents[3]), "~/freefall"),
    (HOME, "~"),
]


def redact(text: str) -> str:
    for a, b in REDACT:
        text = text.replace(a, b)
    return text


def run(commands: list[str], cwd: str, env: dict) -> list[tuple[float, str]]:
    events: list[tuple[float, str]] = []
    t0 = time.monotonic()
    for cmd in commands:
        events.append((time.monotonic() - t0, f"$ {cmd}\n"))
        p = subprocess.Popen(
            ["/bin/sh", "-c", cmd + " 2>&1"], cwd=cwd, env=env, stdout=subprocess.PIPE, bufsize=0
        )
        assert p.stdout
        buf = b""
        while True:
            r, _, _ = select.select([p.stdout], [], [], 0.2)
            if r:
                chunk = os.read(p.stdout.fileno(), 65536)
                if not chunk:
                    break
                buf += chunk
                *done, buf = buf.split(b"\n")
                for line in done:
                    events.append((time.monotonic() - t0, line.decode("utf-8", "replace") + "\n"))
            elif p.poll() is not None:
                rest = p.stdout.read()
                buf += rest or b""
                break
        if buf:
            events.append((time.monotonic() - t0, buf.decode("utf-8", "replace") + "\n"))
        rc = p.wait()
        events.append((time.monotonic() - t0, f"[exit {rc}]\n\n"))
    return events


def font(size: int) -> ImageFont.FreeTypeFont:
    for path in ("/System/Library/Fonts/SFNSMono.ttf", "/System/Library/Fonts/Menlo.ttc"):
        if os.path.exists(path):
            return ImageFont.truetype(path, size)
    return ImageFont.load_default()


def render(events: list[tuple[float, str]], out: Path, title: str) -> None:
    f = font(15)
    fb = font(15)
    cw = int(f.getlength("M"))
    lh = 20
    titles = title.split("\n")
    top = 14 + 20 * len(titles)
    width, height = cw * COLS + 32, lh * ROWS + top + 28
    lines: list[str] = [""]
    frames: list[tuple[Image.Image, float]] = []
    prev_t = 0.0
    shown = 0.0

    def snapshot() -> Image.Image:
        img = Image.new("RGB", (width, height), (24, 26, 31))
        d = ImageDraw.Draw(img)
        d.rectangle([0, 0, width, top], fill=(40, 43, 50))
        for k, t in enumerate(titles):
            d.text((16, 8 + 20 * k), t, font=fb, fill=(210, 214, 222) if k == 0 else (150, 156, 168))
        for i, line in enumerate(lines[-ROWS:]):
            color = (220, 223, 228)
            low = line.lower()
            if line.startswith("$ "):
                color = (130, 200, 255)
            elif re.search(r"\b(failed|error|fail|✘)\b", low) or "✘" in line:
                color = (255, 120, 110)
            elif re.search(r"\bpassed\b|✔", low):
                color = (120, 220, 140)
            d.text((16, top + 12 + i * lh), line[:COLS], font=f, fill=color)
        return img

    for t, text in events:
        gap = min(max(t - prev_t, 0.0), IDLE)
        if frames:
            img, dur = frames[-1]
            # Give each typed command and each exit status time to be read.
            hold = 1.0 if lines[-2:-1] and lines[-2].startswith("$ ") else 0.0
            hold = 0.6 if lines[-2:-1] and lines[-2].startswith("[exit") else hold
            frames[-1] = (img, dur + max(gap, hold))
        prev_t = t
        for ch_line in redact(ANSI.sub("", text)).split("\n")[:-1]:
            lines[-1] += ch_line
            # wrap long lines
            while len(lines[-1]) > COLS:
                lines.append(lines[-1][COLS:])
                lines[-2] = lines[-2][:COLS]
            lines.append("")
        frames.append((snapshot(), FPS_MIN_HOLD))
        shown += gap
    img, dur = frames[-1]
    frames[-1] = (img, dur + 3.0)
    with tempfile.TemporaryDirectory() as tmp:
        listing = []
        for i, (img, dur) in enumerate(frames):
            p = Path(tmp) / f"f{i:05d}.png"
            img.save(p)
            listing.append(f"file '{p}'\nduration {max(dur, FPS_MIN_HOLD):.3f}\n")
        listing.append(f"file '{Path(tmp) / f'f{len(frames) - 1:05d}.png'}'\n")
        (Path(tmp) / "list.txt").write_text("".join(listing))
        subprocess.run(
            ["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", str(Path(tmp) / "list.txt"),
             "-vf", "fps=25,format=yuv420p,scale=trunc(iw/2)*2:trunc(ih/2)*2", "-c:v", "libx264", "-crf", "28",
             "-movflags", "+faststart", str(out)],
            check=True,
        )


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("out")
    ap.add_argument("--cwd", required=True)
    ap.add_argument("--title", default="")
    ap.add_argument("commands", nargs="+")
    a = ap.parse_args()
    env = dict(os.environ, NO_COLOR="1", TERM="dumb", COLUMNS=str(COLS))
    events = run(a.commands, a.cwd, env)
    out = Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.with_suffix(".events.json").write_text(json.dumps([(round(t, 3), redact(x)) for t, x in events], indent=0))
    render(events, out, a.title)
    print(out, f"{len(events)} events, recorded {events[-1][0]:.1f}s")


if __name__ == "__main__":
    main()
