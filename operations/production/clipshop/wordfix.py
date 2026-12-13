#!/usr/bin/env python3
"""Fix words that speech recognition gets wrong the same way every time.

usage: wordfix.py <fixes.txt> <file>...

fixes.txt has one fix per line, `wrong=right` (Thai or any text); blank lines and lines
starting with # are skipped. Each file is rewritten in place, longest `wrong` first, so a
shop's product names come out right in subtitles and post text.
"""

import sys


def load(path):
    fixes = []
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            wrong, right = line.split("=", 1)
            if wrong.strip():
                fixes.append((wrong.strip(), right.strip()))
    return sorted(fixes, key=lambda x: -len(x[0]))


def main():
    if len(sys.argv) < 3:
        sys.exit(__doc__)
    fixes = load(sys.argv[1])
    for path in sys.argv[2:]:
        with open(path, encoding="utf-8") as f:
            text = f.read()
        for wrong, right in fixes:
            text = text.replace(wrong, right)
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)


if __name__ == "__main__":
    main()
