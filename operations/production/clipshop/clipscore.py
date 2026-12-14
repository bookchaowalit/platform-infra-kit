#!/usr/bin/env python3
"""Score a clipshop clip part by part (0-5 each) so the weakest part gets fixed first.

usage (WSL, prod ai-venv): clipscore.py CLIP.mp4 VOICE.wav SCRIPT.txt [HOOK.txt] [--json]

Parts (all measured, offline):
  length     12-35 s: long enough to say the offer, short enough to be watched to the end
  hook       a hook line on screen at once, short enough to read in 1 s (<= 26 letters)
  clarity    Whisper hears the clip (voice + music) and is compared with the script
             (letter error rate): can a viewer understand every word?
  liveliness how much the voice's pitch moves (semitones): a flat voice sounds like AI
  pace       Thai syllables a second: 5-7 is a lively seller, over 8.5 is rushed
  cuts       picture changes a second: 0.6-1.2 keeps the eye, under 0.3 is a slideshow
  sharpness  the blurriest tenth of the frames (zoomed-in small photos go soft)
  clean      text in the picture that is not ours (old dates, banners, but also the
             product's own label): a warning to look at, so it never caps the score
  loudness   -14 LUFS for TikTok, within 1 dB is 5

The rules are the same ones the edit was built to meet, so a high score means the clip
follows them, not that it sells: compare with views once clips are posted.
"""

import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

import cv2
import numpy as np
from scipy.io import wavfile

HOME = os.path.expanduser("~")
PPOCR = f"{HOME}/.cache/prod/models/ppocr/text_detection_en_ppocrv3_2023may.onnx"
# our own text bands at 1080x1920 (hook on top, captions, order line): text there is ours
OUR_BANDS = [(180, 440), (1180, 1640)]


def ffprobe_dur(p):
    return float(
        subprocess.check_output(
            [
                "ffprobe",
                "-v",
                "error",
                "-show_entries",
                "format=duration",
                "-of",
                "csv=p=0",
                p,
            ]
        )
    )


def step(v, table):
    """table: [(limit, score)...]: first limit v is under gives the score."""
    for limit, s in table:
        if v < limit:
            return s
    return table[-1][1]


def length_score(d):
    if 12 <= d <= 35:
        return 5
    return step(d, [(6, 1), (8, 2), (10, 3), (12, 4), (45, 4), (60, 3), (1e9, 2)])


def hook_score(hook):
    if not hook:
        return 1
    n = len(re.sub(r"\s", "", hook))
    return 5 if n <= 26 else 4 if n <= 34 else 3


def clarity(clip, script):
    from faster_whisper import WhisperModel

    tmp = tempfile.mktemp(suffix=".wav")
    subprocess.run(
        [
            "ffmpeg",
            "-loglevel",
            "error",
            "-y",
            "-i",
            clip,
            "-ac",
            "1",
            "-ar",
            "16000",
            tmp,
        ],
        check=True,
    )
    root = f"{HOME}/.cache/prod/models/whisper"
    try:
        model = WhisperModel(
            "large-v3", device="cuda", compute_type="float16", download_root=root
        )
    except Exception:  # noqa: BLE001  GPU busy with a render (any CUDA error): slower on the CPU
        model = WhisperModel(
            "large-v3", device="cpu", compute_type="int8", download_root=root
        )
    _, pcm = wavfile.read(tmp)  # give Whisper the samples (its own decoder fails here)
    segs, _ = model.transcribe(
        pcm.astype(np.float32) / 32768, language="th", beam_size=5
    )
    heard = "".join(s.text for s in segs)
    os.remove(tmp)
    a = re.sub(r"[\s!?.,]", "", script)
    b = re.sub(r"[\s!?.,]", "", heard)
    # letter edit distance
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    cer = prev[-1] / max(1, len(a))
    return (
        step(cer, [(0.06, 5), (0.12, 4), (0.2, 3), (0.35, 2), (9, 1)]),
        round(cer, 3),
        heard,
    )


def pitch_semitones(wav):
    sr, x = wavfile.read(wav)
    x = x.astype(np.float32)
    if x.ndim > 1:
        x = x.mean(axis=1)
    x /= np.abs(x).max() + 1e-9
    win, hop = int(0.04 * sr), int(0.01 * sr)
    lo, hi = int(sr / 400), int(sr / 70)
    f0 = []
    for s in range(0, len(x) - win, hop):
        fr = x[s : s + win] - x[s : s + win].mean()
        if np.sqrt((fr**2).mean()) < 0.03:
            continue
        ac = np.correlate(fr, fr, "full")[win - 1 :]
        if ac[0] <= 0:
            continue
        lag = lo + int(np.argmax(ac[lo:hi]))
        if ac[lag] / ac[0] > 0.45:  # voiced
            f0.append(sr / lag)
    if len(f0) < 20:
        return 0.0
    st = 12 * np.log2(np.array(f0) / np.median(f0))
    st = st[np.abs(st) < 12]  # octave errors out
    return float(np.std(st))


def liveliness_score(st):
    return step(st, [(1.5, 1), (2.2, 2), (3.0, 3), (3.8, 4), (99, 5)])


def pace(wav, script):
    from pythainlp.tokenize import syllable_tokenize

    words = re.sub(r"[^\u0E00-\u0E7Fa-zA-Z0-9]", "", script)
    syl = len(syllable_tokenize(words, engine="dict"))
    sr, x = wavfile.read(wav)
    x = np.abs(x.astype(np.float32))
    if x.ndim > 1:
        x = x.mean(axis=1)
    hop = int(0.02 * sr)
    env = np.array([x[i : i + hop].mean() for i in range(0, len(x) - hop, hop)])
    speech = (env > env.max() * 0.05).sum() * 0.02  # seconds with sound
    rate = syl / max(0.5, speech)
    s = 5 if 5 <= rate <= 7 else 4 if 4.2 <= rate <= 7.8 else 3 if rate <= 8.5 else 2
    return s, round(rate, 1)


def frames(clip, fps=4):
    cap = cv2.VideoCapture(clip)
    step_n = max(1, round(cap.get(cv2.CAP_PROP_FPS) / fps))
    out, i = [], 0
    while True:
        ok, f = cap.read()
        if not ok:
            break
        if i % step_n == 0:
            out.append(f)
        i += 1
    return out


def cuts(clip, dur):
    out = subprocess.run(
        [
            "ffmpeg",
            "-i",
            clip,
            "-vf",
            "select='gt(scene,0.25)',showinfo",
            "-f",
            "null",
            "-",
        ],
        capture_output=True,
        text=True,
        check=False,
    ).stderr
    n = out.count("pts_time:")
    rate = n / dur
    return step(
        rate, [(0.15, 1), (0.3, 2), (0.5, 3), (0.6, 4), (1.3, 5), (1.8, 4), (99, 3)]
    ), round(rate, 2)


def sharpness(fs):
    vals = []
    for f in fs:
        g = cv2.cvtColor(cv2.resize(f, (540, 960)), cv2.COLOR_BGR2GRAY)
        vals.append(cv2.Laplacian(g, cv2.CV_64F).var())
    low = float(np.percentile(vals, 10))
    return step(low, [(40, 1), (80, 2), (140, 3), (220, 4), (1e9, 5)]), round(low)


def clean(fs):
    det = cv2.dnn_TextDetectionModel_DB(PPOCR)
    det.setBinaryThreshold(0.3)
    det.setPolygonThreshold(0.5)
    det.setInputParams(1.0 / 255, (736, 1312), (122.68, 116.78, 103.94), True)
    hits = 0
    for f in fs[::2]:
        boxes, _ = det.detect(f)
        sy = f.shape[0] / 1920
        for b in boxes:
            ys = [p[1] / sy for p in b]
            xs = [p[0] for p in b]
            cy, h, w = sum(ys) / 4, max(ys) - min(ys), (max(xs) - min(xs))
            if h < 18 or w < 40:
                continue
            if any(a <= cy <= z for a, z in OUR_BANDS):
                continue
            hits += 1
            break  # count frames, not boxes
    share = hits / max(1, len(fs[::2]))
    return step(share, [(0.05, 5), (0.15, 4), (0.3, 3), (0.5, 2), (9, 1)]), round(
        share, 2
    )


def loudness(clip):
    out = subprocess.run(
        ["ffmpeg", "-i", clip, "-af", "ebur128", "-f", "null", "-"],
        capture_output=True,
        text=True,
        check=False,
    ).stderr
    m = re.findall(r"I:\s+(-?[\d.]+) LUFS", out)
    lufs = float(m[-1]) if m else -99
    return step(abs(lufs + 14), [(1, 5), (2, 4), (3, 3), (5, 2), (99, 1)]), lufs


WEIGHTS = {
    "length": 1,
    "hook": 1,
    "clarity": 2,
    "liveliness": 2,
    "pace": 1,
    "cuts": 1,
    "sharpness": 1,
    "clean": 1,
    "loudness": 1,
}


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    clip, voice, script_p = args[:3]
    hook = (
        Path(args[3]).read_text(encoding="utf-8").strip()
        if len(args) > 3 and os.path.exists(args[3])
        else ""
    )
    script = Path(script_p).read_text(encoding="utf-8")
    dur = ffprobe_dur(clip)
    fs = frames(clip)
    r = {}
    r["length"] = (length_score(dur), round(dur, 1))
    r["hook"] = (hook_score(hook), hook)
    c, cer, heard = clarity(clip, script)
    r["clarity"] = (c, cer)
    st = pitch_semitones(voice)
    r["liveliness"] = (liveliness_score(st), round(st, 2))
    r["pace"] = pace(voice, script)
    r["cuts"] = cuts(clip, dur)
    r["sharpness"] = sharpness(fs)
    r["clean"] = clean(fs)
    r["loudness"] = loudness(clip)
    total = sum(WEIGHTS[k] * r[k][0] for k in r) / sum(WEIGHTS.values()) * 20
    weakest = min(r[k][0] for k in r if k != "clean")
    total = min(total, 40 + 20 * weakest)  # one broken part caps the clip
    res = {
        "clip": os.path.basename(clip),
        "score": round(total),
        "parts": r,
        "heard": heard,
    }
    if "--json" in sys.argv:
        print(json.dumps(res, ensure_ascii=False))
    else:
        print(f"{res['clip']}: {res['score']}")
        for k, (s, v) in r.items():
            print(f"  {k:<10} {s}/5  {v}")


if __name__ == "__main__":
    main()
