"""Cuts one reading of several lines into the lines (a part of prod_gemini_voice.py).

By ear: Whisper writes down what is said and when, and a border is the rest between the last word of one line and the
first of the next (12 of 12 borders right with real readings, also with pauses of 0.1 s). When it cannot say, by the
rests: a long pause was asked for between the lines. That is only trusted when these rests stand out and every line is
about as long as its letters say, for a voice also rests inside a line, up to 1.1 s.

  python prod_voice_cut.py hear <file.wav>    prints [[word, from, to], ..]; runs in the ai-venv
"""

import difflib
import itertools
import json
import os
import pathlib
import re
import subprocess
import sys

RATE = 24000
STEPS = 50  # looks at the loudness so many times a second


def levels(x, step=RATE // STEPS):
    """How loud every 0.02 s is."""
    return [max(map(abs, x[i : i + step]), default=0) for i in range(0, len(x), step)]


def rests(x, least=0.08):
    """[(from, to)] of the quiet parts between the first and the last sound, in seconds."""
    lv = levels(x)
    low, out, began = 0.05 * max(lv, default=0), [], None
    for i, v in enumerate(lv):
        if v <= low:
            began = i if began is None else began
        else:
            if began and i - began >= least * STEPS:  # not the quiet before the first
                out.append((began / STEPS, i / STEPS))
            began = None
    return out


def fits(x, lines, cuts):
    """Whether every line is about as long as its letters say: the seconds of sound, without the rests."""
    quiet, edges = rests(x), [0.0, *cuts, len(x) / RATE]
    spoken = [b - a - sum(max(0, min(b, z) - max(a, q)) for q, z in quiet) for a, b in itertools.pairwise(edges)]  # fmt: skip
    each = sum(spoken) / sum(len(letters(w)) + 1 for w in lines)  # seconds a letter
    return all(0.45 < s / (each * (len(letters(w)) + 1)) < 2.2 for s, w in zip(spoken, lines))  # fmt: skip


def by_rests(x, lines):
    """The seconds between the lines, or None when the rests do not say it plainly."""
    found = sorted(rests(x), key=lambda r: r[0] - r[1])
    n = len(lines) - 1
    if len(found) < n:
        return None
    long = [b - a for a, b in found]
    if long[n - 1] < 0.4 or (len(long) > n and long[n - 1] < 1.3 * long[n]):
        return None
    cuts = sorted(found[:n])
    at = [(a + b) / 2 for a, b in cuts]
    return at if fits(x, lines, at) else None


def letters(text):
    return re.sub(r"[^\w\u0e00-\u0e7f]|_", "", text).lower()


def by_words(x, lines, words, off=6):
    """The seconds between the lines from what was heard, or None: a border needs known letters near it on both sides."""
    said = "".join(map(letters, lines))
    heard, when = "", []
    for w, a, b in words:
        heard += letters(w)
        when += [(a, b)] * len(letters(w))
    same = difflib.SequenceMatcher(None, said, heard, autojunk=False)
    pairs = [(m.a + k, m.b + k) for m in same.get_matching_blocks() for k in range(m.size)]  # fmt: skip
    if len(pairs) < 0.6 * len(said):
        return None
    quiet, out, at = rests(x), [], 0
    for line in lines[:-1]:
        at += len(letters(line))
        before = [p for p in pairs if at - off <= p[0] < at]
        after = [p for p in pairs if at <= p[0] < at + off]
        if not before or not after:
            return None
        a, b = sorted((when[before[-1][1]][1], when[after[0][1]][0]))
        middles = [(q + z) / 2 for q, z in quiet]
        if within := [m for m in middles if a - 0.05 <= m <= b + 0.05]:
            if len(within) > 1:  # a word between them was not understood: whose is it?
                return None
            out += within
            continue
        # the listener's times are off by a little: the nearest rest, never a longer one further on
        near = min(middles, key=lambda m: abs(m - (a + b) / 2), default=None)
        if near is None or not a - 0.4 <= near <= b + 0.4:
            return None
        out.append(near)
    return out if out == sorted(set(out)) and fits(x, lines, out) else None


def listen(wav):
    """[[word, from, to], ..] of a .wav, from the ai-venv on this machine; [] when that does not work."""
    python = pathlib.Path.home() / ".local/share/prod/ai-venv/bin/python"
    if not python.is_file():
        return []
    env = {k: v for k, v in os.environ.items() if not k.startswith("GEMINI")}
    r = subprocess.run([str(python), str(pathlib.Path(__file__).resolve()), "hear", str(wav)],
                       env=env, capture_output=True, text=True, check=False)  # fmt: skip
    try:
        return json.loads(r.stdout.strip().splitlines()[-1])
    except (ValueError, IndexError):
        print(f"  the listener did not work (exit {r.returncode}): {r.stderr.strip()[-200:]}", flush=True)  # fmt: skip
        return []


def cut(x, lines, wav):
    """The samples of every line, or None; wav is the same sound as a file."""
    at = by_words(x, lines, listen(wav)) or by_rests(x, lines)
    if at is None:
        return None
    b = [0, *(int(t * RATE) for t in at), len(x)]
    return [x[a:z] for a, z in itertools.pairwise(b)]


def hear(wav):
    from prod_ai import load_audio, whisper_model  # noqa: PLC0415 - the ai-venv's

    found, _ = whisper_model().transcribe(
        load_audio(wav), language="th", word_timestamps=True
    )
    print(json.dumps([[w.word, w.start, w.end] for s in found for w in s.words or []], ensure_ascii=False))  # fmt: skip


if __name__ == "__main__":
    if len(sys.argv) != 3 or sys.argv[1] != "hear":
        sys.exit(__doc__)
    hear(sys.argv[2])
