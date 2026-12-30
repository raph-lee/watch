"""Draws an 11-second film to try watch.py on. Nothing to download.

    python3 make_sample.py            writes sample.mp4

The story: a ball has one bad morning. On a Mac it also gets a narrator (the built-in `say` voice).
"""
import math
import shutil
import subprocess
import sys
import tempfile
import wave
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).parent))
from watch import ffmpeg_exe  # noqa: E402

W, H, FPS, RATE = 540, 960, 30, 16000
INK, RED = (28, 26, 24), (214, 58, 36)
# seconds, background, scene
SHOTS = [(2.4, (246, 240, 226), "wake"), (1.6, (250, 201, 72), "roll"), (1.0, (120, 184, 214), "stairs"),
         (0.6, (246, 240, 226), "eye"), (2.2, (120, 184, 214), "fall"), (2.8, (250, 201, 72), "flat")]
LINES = [(0.3, "This is a ball. It has one job."), (2.6, "Roll."), (3.9, "Nobody told it about the stairs."), (8.3, "It will try again tomorrow.")]


def ball(d, x, y, r, squash=1.0, look=0.0):
    d.ellipse([x - r / squash, y - r * squash, x + r / squash, y + r * squash], fill=RED, outline=INK, width=8)
    for side in (-1, 1):
        ex, ey = x + side * r * 0.32 / squash + look * r * 0.2, y - r * 0.15 * squash
        d.ellipse([ex - r * 0.1, ey - r * 0.16 * squash, ex + r * 0.1, ey + r * 0.16 * squash], fill=INK)


def stairs(d):
    """Five steps down, drawn as one shape."""
    pts = [(-10, H + 10), (-10, 460)]
    for k in range(5):
        pts += [((k + 1) * 108, 460 + k * 100), ((k + 1) * 108, 560 + k * 100)]
    d.polygon(pts + [(W + 10, 960), (W + 10, H + 10)], fill=(246, 240, 226))
    d.line(pts[1:], fill=INK, width=8, joint="curve")


def draw(scene, t):
    """t goes 0 to 1 through the shot."""
    bg = next(c for _, c, s in SHOTS if s == scene)
    im = Image.new("RGB", (W, H), bg)
    d = ImageDraw.Draw(im)
    floor = 700
    if scene == "wake":
        d.line([0, floor, W, floor], fill=INK, width=8)
        ball(d, W / 2, floor - 110, 110, 1 + 0.05 * math.sin(t * 12))
    elif scene == "roll":
        d.line([0, floor, W, floor], fill=INK, width=8)
        ball(d, -60 + t * (W + 60), floor - 90, 90, 1, look=1)
    elif scene == "stairs":
        stairs(d)
        ball(d, 54, 408, 48, 1, look=1)
    elif scene == "eye":
        d.rectangle([0, 0, W, H], fill=RED)
        d.ellipse([W / 2 - 170, H / 2 - 260, W / 2 + 170, H / 2 + 260], fill=INK)
        d.ellipse([W / 2 - 110, H / 2 - 190, W / 2 - 20, H / 2 - 90], fill=(255, 255, 255))
    elif scene == "fall":
        stairs(d)
        step, hop = divmod(t * 5, 1)
        ball(d, 54 + 108 * (step + hop), 408 + 100 * (step + hop) - 120 * math.sin(hop * math.pi), 48, 1, look=1)
    elif scene == "flat":
        d.line([0, floor, W, floor], fill=INK, width=8)
        ball(d, W / 2, floor - 52, 110, 0.47 + 0.02 * math.sin(t * 16))
    return im


def sound(total):
    """A thump on every stair, and the narrator where there is one."""
    a = np.zeros(int(total * RATE), dtype=np.float32)
    start = sum(s for s, _, _ in SHOTS[:4])
    for k in range(1, 6):
        t = np.arange(int(0.18 * RATE)) / RATE
        i = int((start + k * SHOTS[4][0] / 5 - 0.02) * RATE)
        hit = 0.8 * np.sin(2 * math.pi * (150 - 14 * k) * t) * np.exp(-t * 26)
        a[i:i + len(hit)] += hit[:len(a) - i]
    if shutil.which("say"):
        with tempfile.TemporaryDirectory() as tmp:
            f = Path(tmp) / "voice.wav"
            for at, line in LINES:
                r = subprocess.run(["say", "-r", "170", "-o", str(f), "--data-format=LEI16@16000", line], capture_output=True)
                if r.returncode:
                    break
                with wave.open(str(f)) as w:
                    v = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(np.float32) / 32768
                i = int(at * RATE)
                a[i:i + len(v)] += 0.8 * v[:len(a) - i]
    return (np.clip(a, -1, 1) * 32767).astype(np.int16)


def main():
    out = Path("sample.mp4")
    total = sum(s for s, _, _ in SHOTS)
    with tempfile.TemporaryDirectory() as tmp:
        wav = Path(tmp) / "a.wav"
        with wave.open(str(wav), "wb") as w:
            w.setnchannels(1), w.setsampwidth(2), w.setframerate(RATE)
            w.writeframes(sound(total).tobytes())
        p = subprocess.Popen([ffmpeg_exe(), "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
                              "-r", str(FPS), "-i", "-", "-i", str(wav), "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", str(out)],
                             stdin=subprocess.PIPE)
        for secs, _, scene in SHOTS:
            n = round(secs * FPS)
            for i in range(n):
                p.stdin.write(draw(scene, i / n).tobytes())
        p.stdin.close()
        if p.wait():
            sys.exit("ffmpeg failed")
    print(f"wrote {out} ({total:.0f} s, {len(SHOTS)} shots). Now run: python3 watch.py {out}")


if __name__ == "__main__":
    main()
