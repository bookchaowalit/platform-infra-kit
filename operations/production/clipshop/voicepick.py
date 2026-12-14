#!/usr/bin/env python3
"""Pick the best voice-over take: the liveliest one that Whisper still hears right.

usage (WSL, through clipscore.sh's environment): voicepick.py SCRIPT.txt TAKE.wav...
Prints the chosen take's path; a line per take goes to stderr.
Score per take: 2 x liveliness (pitch movement) + 2 x clarity (letter error rate), 0-5 each.
"""

import os
import sys
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from clipscore import clarity, liveliness_score, pitch_semitones  # noqa: E402


def main():
    script = Path(sys.argv[1]).read_text(encoding="utf-8")
    best = None
    for wav in sys.argv[2:]:
        st = pitch_semitones(wav)
        c, cer, _ = clarity(wav, script)
        score = 2 * liveliness_score(st) + 2 * c - cer  # cer breaks ties
        print(
            f"{wav}: liveliness {st:.2f} st, error {cer:.3f}, score {score:.2f}",
            file=sys.stderr,
        )
        if best is None or score > best[0]:
            best = (score, wav)
    print(best[1])


if __name__ == "__main__":
    main()
