#!/usr/bin/env python3
"""One caption per short phrase of the script, timed from a Whisper .srt.

usage: srtphrase.py whisper.srt script.txt > phrases.srt

The script marks its phrases with spaces and line breaks (Thai has no spaces between
words, so whoever writes the script decides where a caption may break). Whisper's
letters are lined up with the script's letters; each script letter gets a time by
spreading each Whisper cue evenly over its letters.
"""

import difflib
import re
import sys
from pathlib import Path


def sec(v):
    h, m, s = v.strip().replace(",", ".").split(":")
    return int(h) * 3600 + int(m) * 60 + float(s)


def stamp(t):
    ms = round(t * 1000)
    return f"{ms // 3600000:02d}:{ms // 60000 % 60:02d}:{ms // 1000 % 60:02d},{ms % 1000:03d}"


def main():
    cues = []
    for block in re.split(
        r"\n\s*\n", Path(sys.argv[1]).read_text(encoding="utf-8").strip()
    ):
        lines = block.strip().splitlines()
        if len(lines) >= 3 and "-->" in lines[1]:
            a, b = lines[1].split("-->")
            cues.append((sec(a), sec(b), re.sub(r"\s+", "", "".join(lines[2:]))))
    heard, times = "", []
    for a, b, text in cues:
        for k in range(len(text)):
            times.append(a + (b - a) * k / max(1, len(text)))
        heard += text
    times.append(cues[-1][1] if cues else 0.0)

    phrases = [
        p for p in re.split(r"\s+", Path(sys.argv[2]).read_text(encoding="utf-8")) if p
    ]
    script = "".join(phrases)
    # time of each script letter, from the heard letter it lines up with
    at = [None] * (len(script) + 1)
    sm = difflib.SequenceMatcher(None, script, heard, autojunk=False)
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        for k in range(i1, i2 + 1):
            if k <= len(script) and at[k] is None:
                j = j1 + round((k - i1) * (j2 - j1) / max(1, i2 - i1))
                at[k] = times[min(j, len(times) - 1)]
    at[len(script)] = times[-1]
    for k in range(1, len(at)):
        if at[k] is None or at[k] < at[k - 1]:
            at[k] = at[k - 1]
    out, pos = [], 0
    for n, p in enumerate(phrases):
        a, b = at[pos], at[pos + len(p)]
        pos += len(p)
        out.append(f"{n + 1}\n{stamp(a)} --> {stamp(max(b, a + 0.35))}\n{p}\n")
    sys.stdout.write("\n".join(out))


if __name__ == "__main__":
    main()
