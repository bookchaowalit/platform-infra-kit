#!/usr/bin/env python3
"""Fix the words of a Whisper .srt with the script that was read, keeping Whisper's times.

usage: srtfix.py whisper.srt script.txt > fixed.srt

Thai has no spaces between words, so the texts are compared letter by letter (spaces
dropped); each subtitle gets the script letters that line up with its own letters.
"""

import difflib
import re
import sys


def read_srt(path):
    cues = []
    with open(path, encoding="utf-8") as f:
        text = f.read().strip()
    for block in re.split(r"\n\s*\n", text):
        lines = block.strip().splitlines()
        if len(lines) >= 3 and "-->" in lines[1]:
            cues.append([lines[1], "".join(lines[2:])])
    return cues


def main():
    cues = read_srt(sys.argv[1])
    with open(sys.argv[2], encoding="utf-8") as f:
        script = re.sub(r"\s+", "", f.read())
    heard = [re.sub(r"\s+", "", c[1]) for c in cues]
    whole = "".join(heard)
    # where each heard letter lands in the script
    pos = [None] * (len(whole) + 1)
    sm = difflib.SequenceMatcher(None, whole, script, autojunk=False)
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        for k in range(i1, i2 + 1):
            if k <= len(whole) and pos[k] is None:
                pos[k] = j1 + round((k - i1) * (j2 - j1) / max(1, i2 - i1))
    pos[len(whole)] = len(script)
    for k in range(len(pos)):
        if pos[k] is None:
            pos[k] = pos[k - 1] if k else 0
    out, start = [], 0
    for n, (times, _) in enumerate(cues):
        a = pos[start]
        start += len(heard[n])
        b = len(script) if n == len(cues) - 1 else pos[start]
        text = script[a:b] or cues[n][1]
        out.append(f"{n + 1}\n{times}\n{text}\n")
    sys.stdout.write("\n".join(out))


if __name__ == "__main__":
    main()
