"""watch.py - turn a video into something an AI can "watch".

Usage:
    python3 watch.py <file or url> [--out DIR] [--fps N] [--no-speech]

Makes, in the output folder (./watch-out/<name> unless you pass --out):
    report.md      every cut, shot lengths, motion, loudness, a beat guess, every word with its time
    shots.jpg      one frame per shot, labeled with its number and start time (shots_02.jpg... when there are many)
    strip_NN.jpg   frames at a steady pace, labeled, 24 per sheet
    video.mp4      the downloaded file (links only)

Have the AI read report.md first, then look at the sheets.
What it can't give: smooth motion between frames, or what the music sounds like.
"""
import argparse
import json
import logging
import math
import os
import re
import shutil
import subprocess
import sys
import warnings
import wave
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

FONTS = [
    "/System/Library/Fonts/Supplemental/Arial Bold.ttf",        # Mac
    "C:/Windows/Fonts/arialbd.ttf",                             # Windows
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",     # Linux
]
STRIP_H, SHOT_H = 360, 420
MAX_STRIP = 480  # frames in the strip sheets for a long video (20 sheets)


def ffmpeg_exe():
    if shutil.which("ffmpeg"):
        return "ffmpeg"
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except ImportError:
        sys.exit("ffmpeg is missing. Run: pip install imageio-ffmpeg")


def slug(s):
    return re.sub(r"[^A-Za-z0-9]+", "-", s).strip("-")[-60:] or "video"


def fetch(src, out):
    if os.path.exists(src):
        return Path(src)
    if not re.match(r"https?://", src):
        sys.exit(f"No such file: {src}")
    target = out / "video.mp4"
    if target.exists():
        return target
    cmd = [sys.executable, "-m", "yt_dlp", "-q", "--no-playlist",
           "-f", "bv*[ext=mp4]+ba[ext=m4a]/b[ext=mp4]/b",
           "--merge-output-format", "mp4", "--ffmpeg-location", ffmpeg_exe(),
           "-o", str(target), "--", src]
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0 or not target.exists():
        sys.exit("Download failed. Save the video by hand and pass the file instead.\n" + r.stderr[-800:])
    return target


def font(size):
    for f in FONTS:
        if os.path.exists(f):
            return ImageFont.truetype(f, size)
    return ImageFont.load_default()


def label(img, text):
    d = ImageDraw.Draw(img)
    f = font(max(14, img.height // 18))
    box = d.textbbox((0, 0), text, font=f)
    d.rectangle([0, 0, box[2] + 12, box[3] + 10], fill=(0, 0, 0))
    d.text((6, 4), text, fill=(255, 220, 0), font=f)
    return img


def sheet(frames, cols, path, cell_h=420):
    if not frames:
        return
    w0, h0 = frames[0].size
    cw = int(cell_h * w0 / h0)
    rows = math.ceil(len(frames) / cols)
    out = Image.new("RGB", (cols * cw, rows * cell_h), (30, 30, 30))
    for i, im in enumerate(frames):
        out.paste(im.resize((cw, cell_h)), ((i % cols) * cw, (i // cols) * cell_h))
    out.save(path, quality=85)


def shrink(fr, h):
    """BGR frame to a PIL image no taller than h, so a long video doesn't fill the memory."""
    if fr.shape[0] > h:
        fr = cv2.resize(fr, (max(1, round(fr.shape[1] * h / fr.shape[0])), h), interpolation=cv2.INTER_AREA)
    return Image.fromarray(cv2.cvtColor(fr, cv2.COLOR_BGR2RGB))


def find_cuts(change, times, gap=0.15):
    """A cut is one frame that changes far more than the frames around it. A fast pan changes every frame, so it doesn't count."""
    cuts = [0]
    for k in range(1, len(change)):
        near = [change[j] for j in range(max(1, k - 3), min(len(change), k + 4)) if j != k]
        rest = max(np.mean(near) if near else 0, 1.0)
        c = change[k]
        fast = c >= 60 and c >= 1.9 * rest    # a cut inside fast action
        plain = c >= 40 and c >= 3.4 * rest   # a cut between two shots
        jump = c >= 20 and c >= 10 * rest     # a jump cut: same room, same person
        if (fast or plain or jump) and times[k] - times[cuts[-1]] >= gap:
            cuts.append(k)
    return cuts


def picture_start(path):
    """Seconds before the first frame. In some files the sound starts first."""
    log = subprocess.run([ffmpeg_exe(), "-hide_banner", "-i", str(path), "-map", "0:v:0", "-frames:v", "1", "-vf", "showinfo",
                          "-f", "null", "-"], capture_output=True, text=True, errors="replace").stderr
    m = re.search(r"pts_time:\s*([0-9.]+)", log)
    return float(m.group(1)) if m else 0.0


def analyze_video(path, per_sec):
    """Every frame once. Times come from the video itself: phone clips don't keep a steady frame rate."""
    cap = cv2.VideoCapture(str(path))
    if not cap.isOpened():
        sys.exit(f"Can't open {path} as a video.")
    fps = cap.get(cv2.CAP_PROP_FPS) or 30
    n = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    if not per_sec:  # 4 a second up to 2 minutes, then fewer
        per_sec = min(4, MAX_STRIP * fps / n) if n > 0 else 4
    prev, size, late = None, None, picture_start(path)
    times, change, motion, keep, next_at = [], [], [], [], 0.0
    while True:
        ok, fr = cap.read()
        if not ok:
            break
        t = late + cap.get(cv2.CAP_PROP_POS_MSEC) / 1000
        if times and t <= times[-1]:  # some files report no times
            t = times[-1] + 1 / fps
        if size is None:
            size = (fr.shape[1], fr.shape[0])
        small = cv2.resize(fr, (96, max(1, round(96 * fr.shape[0] / fr.shape[1]))), interpolation=cv2.INTER_AREA)
        lab = cv2.cvtColor(small, cv2.COLOR_BGR2LAB).astype(np.float32)
        d = np.abs(lab - prev).mean(axis=(0, 1)) if prev is not None else np.zeros(3)
        change.append(float(d[0] + d[1] + d[2]))
        motion.append(float(d[0]))
        times.append(t)
        prev = lab
        if t >= next_at:
            keep.append((t, shrink(fr, STRIP_H)))
            next_at = max(next_at + 1 / per_sec, t)
    cap.release()
    if not times:
        sys.exit(f"{path} has no readable frames.")
    step = float(np.median(np.diff(times))) if len(times) > 1 else 1 / fps
    return dict(times=times, length=times[-1] + step, size=size, cuts=find_cuts(change, times), change=change,
                motion=np.array(motion), keep=keep, per_sec=per_sec)


def grab(path, wanted):
    """The frames with these numbers, in one pass. Jumping to a frame lands in the wrong place in some files."""
    cap, got, i, want = cv2.VideoCapture(str(path)), {}, 0, set(wanted)
    while len(got) < len(want):
        if not cap.grab():
            break
        if i in want:
            ok, fr = cap.retrieve()
            if ok:
                got[i] = shrink(fr, SHOT_H)
        i += 1
    cap.release()
    return got


def analyze_audio(path, out):
    wav = out / "audio.wav"
    subprocess.run([ffmpeg_exe(), "-y", "-loglevel", "error", "-i", str(path), "-vn", "-ac", "1",
                    "-af", "aresample=async=1:first_pts=0", "-ar", "16000", str(wav)], check=False, stderr=subprocess.DEVNULL)  # a silent video fails here, and that is fine
    if not wav.exists() or wav.stat().st_size < 1000:
        return None
    with wave.open(str(wav)) as w:
        a = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(np.float32) / 32768
    hop = 1600  # 0.1 s
    rms = np.array([np.sqrt(np.mean(a[k:k + hop] ** 2)) for k in range(0, len(a) - hop, hop)])
    db = 20 * np.log10(rms + 1e-6)
    # Beat guess from onset strength autocorrelation (hop 0.02 s).
    h2 = 320
    e = np.array([np.sum(a[k:k + h2] ** 2) for k in range(0, len(a) - h2, h2)])
    onset = np.maximum(0, np.diff(np.log(e + 1e-9)))
    bpm = None
    if len(onset) > 200 and np.any(onset):
        o = onset - onset.mean()
        ac = np.correlate(o, o, "full")[len(o) - 1:]
        lo, hi = int(60 / 180 / 0.02), int(60 / 70 / 0.02)
        lag = lo + int(np.argmax(ac[lo:hi]))
        strength = ac[lag] / (ac[0] + 1e-9)
        bpm = (round(60 / (lag * 0.02)), round(float(strength), 2))
    # Hits: onset peaks well above the local level.
    thr = np.percentile(onset, 97) if len(onset) else 1
    hits = [round(k * 0.02, 2) for k in range(1, len(onset) - 1)
            if onset[k] > thr and onset[k] >= onset[k - 1] and onset[k] >= onset[k + 1]]
    return dict(wav=wav, db=db, bpm=bpm, hits=hits)


def transcribe(wav, lang=None):
    warnings.filterwarnings("ignore", module="faster_whisper")  # harmless number warnings on quiet audio
    try:
        from faster_whisper import WhisperModel
    except ImportError:
        return None, "faster-whisper isn't installed. Run: pip install -r requirements.txt"
    try:
        import ctranslate2
        ctranslate2.set_log_level(logging.ERROR)
    except (ImportError, AttributeError):
        pass
    try:
        model = WhisperModel("small", device="cuda", compute_type="float16")
        segs, info = model.transcribe(str(wav), word_timestamps=True, vad_filter=True, language=lang)
        segs = list(segs)
    except Exception:  # no graphics card it can use: the slower way
        try:
            model = WhisperModel("small", device="cpu", compute_type="int8")
            segs, info = model.transcribe(str(wav), word_timestamps=True, vad_filter=True, language=lang)
            segs = list(segs)
        except Exception as e:
            return None, f"the speech step failed ({type(e).__name__}: {e})"
    words = [(round(w.start, 2), round(w.end, 2), w.word.strip()) for s in segs for w in (s.words or [])]
    sure = getattr(info, "language_probability", 1) or 0
    return words, info.language + ("" if lang or sure >= 0.8 else f" ({sure:.0%} sure, use --lang if that's wrong)")


def main():
    ap = argparse.ArgumentParser(description="Turn a video into something an AI can watch.")
    ap.add_argument("src", help="a video file or a link")
    ap.add_argument("--out")
    ap.add_argument("--fps", type=float, help="frames a second in the strip sheets (default 4, fewer for a long video)")
    ap.add_argument("--lang", help="the language spoken, like en or ko, if it guesses wrong")
    ap.add_argument("--no-speech", action="store_true")
    args = ap.parse_args()

    out = Path(args.out or Path("watch-out") / slug(Path(args.src).stem if os.path.exists(args.src) else args.src))
    out.mkdir(parents=True, exist_ok=True)
    path = fetch(args.src, out)

    v = analyze_video(path, args.fps)
    times, dur, cuts = v["times"], v["length"], v["cuts"]
    ends = cuts[1:] + [len(times)]
    shots = [(k + 1, times[a], (times[b] if b < len(times) else dur) - times[a]) for k, (a, b) in enumerate(zip(cuts, ends))]

    # Shot sheets: the middle frame of each shot.
    mids = [(a + b) // 2 for a, b in zip(cuts, ends)]
    got = grab(path, mids)
    shot_imgs = [label(got[m], f"#{num} {start:.2f}s ({length:.2f}s)") for m, (num, start, length) in zip(mids, shots) if m in got]
    for s in range(0, len(shot_imgs), 48):
        sheet(shot_imgs[s:s + 48], 6, out / ("shots.jpg" if s == 0 else f"shots_{s // 48 + 1:02d}.jpg"), cell_h=SHOT_H)

    # Strip sheets: frames at a steady pace.
    strip = [label(im, f"{t:.2f}s") for t, im in v["keep"]]
    for s in range(0, len(strip), 24):
        sheet(strip[s:s + 24], 6, out / f"strip_{s // 24 + 1:02d}.jpg", cell_h=STRIP_H)

    audio = analyze_audio(path, out)
    words, lang = (None, None)
    if audio and not args.no_speech:
        words, lang = transcribe(audio["wav"], args.lang)
        if words is None:
            print(f"No words in this report: {lang}", file=sys.stderr)

    lens = [s[2] for s in shots]
    mot = v["motion"]
    at = np.array(times)
    secs = range(int(math.ceil(dur - 0.01)))

    def moving(a, b):
        part = mot[(at >= a) & (at < b)]
        return float(part.mean()) if len(part) else 0.0


    L = []
    L.append(f"# Watch report: {args.src}\n")
    L.append(f"- Length {dur:.2f} s, {v['size'][0]}x{v['size'][1]}, {len(times) / dur:.0f} frames a second")
    L.append(f"- Shots {len(shots)}, avg {np.mean(lens):.2f} s, median {np.median(lens):.2f} s, "
             f"shortest {min(lens):.2f} s, longest {max(lens):.2f} s, cuts per 10 s {10 * (len(shots) - 1) / dur:.1f}")
    if not audio:
        L.append("- Sound: none")
    elif len(audio["db"]) / 10 > dur + 1:
        L.append(f"- The sound runs to {len(audio['db']) / 10:.1f} s, longer than the picture")
    if audio:
        if audio["bpm"]:
            L.append(f"- Beat guess {audio['bpm'][0]} BPM (confidence {audio['bpm'][1]}; under 0.2 = probably no steady beat)")
        loud = audio["db"]
        L.append(f"- Loudness median {np.median(loud):.0f} dB, peak {loud.max():.0f} dB")
        near = [c for c in cuts[1:] if any(abs(times[c] - h) < 0.08 for h in audio["hits"])]
        if len(cuts) > 1:
            L.append(f"- Cuts landing on a sound hit (within 0.08 s): {len(near)} of {len(cuts) - 1}")
    if audio and words is None:
        L.append("- Speech: not checked")
    if words is not None:
        L.append(f"- Speech: {len(words)} words, language {lang}" if words else "- Speech: none found")
    L.append(f"\nFiles: shots.jpg (one frame per shot, the middle one), strip_*.jpg (about {v['per_sec']:.1f} a second)\n")

    L.append("## Shots\n\n| # | start | length | motion | words in this shot |\n|---|---|---|---|---|")
    for num, start, length in shots:
        m = moving(start + 0.05, start + length)  # skips the cut itself
        said = " ".join(w[2] for w in (words or []) if start <= w[0] < start + length)
        L.append(f"| {num} | {start:.2f} | {length:.2f} | {m:.1f} | {said} |")

    L.append("\n## Per second\n\n| sec | motion | loudness dB | sound hits | words |\n|---|---|---|---|---|")
    for t in secs:
        db = ""
        hits = ""
        if audio:
            seg = audio["db"][t * 10:(t + 1) * 10]
            db = f"{seg.mean():.0f}" if len(seg) else ""
            hits = " ".join(f"{h:.2f}" for h in audio["hits"] if t <= h < t + 1)
        said = " ".join(w[2] for w in (words or []) if t <= w[0] < t + 1)
        L.append(f"| {t} | {moving(t, t + 1):.1f} | {db} | {hits} | {said} |")

    if words:
        L.append("\n## Words with times\n")
        L.append(" ".join(f"[{w[0]:.1f}] {w[2]}" for w in words))

    (out / "report.md").write_text("\n".join(L), encoding="utf-8")
    print(json.dumps({"out": str(out), "shots": len(shots), "seconds": round(dur, 2),
                      "words": len(words or []), "sheets": sorted(p.name for p in out.glob("*.jpg"))}))


if __name__ == "__main__":
    main()
