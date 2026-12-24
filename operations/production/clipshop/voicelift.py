#!/usr/bin/env python3
"""Make a voice-over livelier without changing whose voice it is.

usage: voicelift.py IN.wav OUT.wav [--range 1.5] [--up 1] [--tempo 1.06]
       voicelift.py --make-voice ~/art/voices/lively
  --range  how much wider the pitch moves (1.0 = as read; 1.5 = half again as much)
  --up     raise the whole voice by this many semitones (brighter, more upbeat)
  --tempo  speak this much faster without changing the pitch (1.0 = as read)
The pitch contour is stretched around the voice's own middle note (Praat PSOLA),
so the words and the voice stay the same; only the melody of the sentence grows.
--make-voice makes a prod tts voice (voice.wav + voice.txt) from the model's own sample
voice, lifted (range 1.8, up 1, tempo 1.06): the same voice, read with more life, so the
model copies that liveliness when it reads a script.
"""

import argparse
import math
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np
import parselmouth
from parselmouth.praat import call


def lift(src, dest, rng, up):
    snd = parselmouth.Sound(str(src))
    manip = call(snd, "To Manipulation", 0.01, 75, 400)
    tier = call(manip, "Extract pitch tier")
    n = call(tier, "Get number of points")
    if n < 2:
        shutil.copy(src, dest)
        return
    times = [call(tier, "Get time from index", i) for i in range(1, n + 1)]
    f0 = np.array([call(tier, "Get value at index", i) for i in range(1, n + 1)])
    mid = float(np.median(f0))
    st = 12 * np.log2(f0 / mid)
    new = mid * 2 ** ((st * rng + up) / 12)
    new = np.clip(new, 60, 500)
    call(tier, "Remove points between", 0, snd.duration)
    for t, f in zip(times, new, strict=True):
        call(tier, "Add point", t, float(f))
    call([tier, manip], "Replace pitch tier")
    out = call(manip, "Get resynthesis (overlap-add)")
    out.save(str(dest), "WAV")


# the model's sample voice and what it says (prod_tts.py: SAMPLE_TEXT)
SAMPLE = Path.home() / ".cache/prod/models/f5-tts-thai/ref_audio.wav"
SAMPLE_TEXT = "ฉันเดินทางไปเที่ยวที่จังหวัดเชียงใหม่ในช่วงฤดูหนาวเพื่อสัมผัสอากาศเย็นสบาย"


def render(src, dest, rng, up, tempo):
    with tempfile.TemporaryDirectory() as tmp:
        mid = Path(tmp, "lift.wav")
        lift(src, mid, rng, up)
        fx = []
        if not math.isclose(tempo, 1.0):
            fx += ["tempo", "-s", f"{tempo:.3f}"]
        subprocess.run(["sox", str(mid), str(dest), *fx], check=True)


def make_voice(folder):
    folder = Path(folder).expanduser()
    if not SAMPLE.is_file():
        raise SystemExit(f"no sample voice at {SAMPLE}: run prod tts once first")
    folder.mkdir(parents=True, exist_ok=True)
    render(SAMPLE, folder / "voice.wav", 1.8, 1.0, 1.06)
    # the text last: prod tts only uses a voice that has both files
    (folder / "voice.txt").write_text(SAMPLE_TEXT + "\n", encoding="utf-8")


def main():
    if sys.argv[1:2] == ["--make-voice"] and len(sys.argv) == 3:
        make_voice(sys.argv[2])
        return
    ap = argparse.ArgumentParser()
    ap.add_argument("src")
    ap.add_argument("dest")
    ap.add_argument("--range", type=float, default=1.5)
    ap.add_argument("--up", type=float, default=1.0)
    ap.add_argument("--tempo", type=float, default=1.06)
    a = ap.parse_args()
    render(a.src, a.dest, a.range, a.up, a.tempo)


if __name__ == "__main__":
    main()
