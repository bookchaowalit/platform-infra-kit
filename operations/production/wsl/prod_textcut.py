"""prod-ai text / textcut: edit a talking video by editing its text.

  prod-ai text    <input> <out>   what is said in each video, one phrase per line
  prod-ai textcut <input> <out>   the videos cut to match their edited text
  prod-ai textcheck <file>        check an edited text file (no job needed)

text: Whisper writes down what is said in each video with the time of every
word. <name>_text.txt has one phrase per line, each starting with its number
and time, [012 01:23.4]; the word times stay in the project folder as
_<name>_words.json. Delete the words or whole lines that should go, then
prod textcut <project> <name>_text.txt cuts the video to match.

textcut: the words still in each line are matched letter by letter against
the words heard (spaces do not count, so Thai can be cut anywhere), and a word
stays when at least half of its letters do. Every run of deleted words is cut
out, with the pause before it up to PAD of quiet next to the words kept.
Lines keep their original order; words typed in are not in the recording and
are ignored (the check says so). Output per video: <name>_textcut.mp4 and
<name>_textcuts.txt, every cut with its time in the original and its words,
and timeline/<name>_textcut.fcpxml (.xml, .edl, .otio) to go on in an editor.

Settings (prod ai text <project> KEY=VALUE, prod textcut <project> <file> KEY=VALUE):
  SUB_LANG=th       language, as prod ai subs
  MODEL=large-v3    Whisper model (large-v3-turbo: about 5 times faster, a few
                    more wrong words)
  PAD=0.08          quiet kept next to the words around a cut, seconds (0 - 0.3)
  LUFS=-14       sound evened to this loudness, -1 dBTP peaks (off: as recorded)
  TEXTFILES=a_text.txt/b_text.txt   the edited files to cut by (prod textcut sets it)
"""

import difflib
import json
import os
import pathlib
import re
import sys
import time

from prod_ai import (
    VIDEO,
    env_lufs,
    inputs,
    level_video,
    stamp,
    video_info,
    whisper_model,
)
from prod_gen import env_float

LINE = re.compile(r"^\s*\[(\d{1,5})(?:\s[^\]]*)?\]\s?(.*)$")
HEAD = re.compile(r"^#\s*video:\s*(\S.*?)\s*$")
MAXLINE = 40  # letters in a line before it breaks at the next space
PAUSE = 0.6  # a pause this long (seconds) starts a new line
MIN_CUT = 0.15  # a cut shorter than this is not made


def mmss(t):
    return f"{int(t) // 60:02d}:{t % 60:04.1f}"


def words_file(video):
    return video.parent / f"_{video.stem}_words.json"


def lines_of(words):
    """Word indexes grouped into lines: a new line after a pause, or at a space
    after a sentence end or a long line."""
    lines, cur, size = [], [], 0
    for i, w in enumerate(words):
        if cur:
            prev = words[cur[-1]]
            at_space = w.text.startswith(" ")
            if w.start - prev.end >= PAUSE or (
                at_space
                and (size >= MAXLINE or prev.text.rstrip().endswith((".", "?", "!")))
            ):
                lines.append(cur)
                cur, size = [], 0
        cur.append(i)
        size += len(w.text)
    if cur:
        lines.append(cur)
    return lines


def text(src, out):
    from prod_captions import whisper_words

    lang = os.environ.get("SUB_LANG", "th")
    name = os.environ.get("MODEL", "large-v3")
    model = None
    for f in inputs(src, VIDEO):
        info = video_info(f)
        if info is None or not info["audio"]:
            print(f"{f.name}: needs picture and sound, skipped")
            continue
        if not info["fps"]:
            print(f"{f.name}: frame rate unknown, skipped")
            continue
        if model is None:
            model = whisper_model(name)
            print(f"MODEL whisper {name} on cuda", flush=True)
        t0 = time.time()
        words, _ = whisper_words(model, f, lang)
        if not words:
            print(f"{f.name}: no speech heard, skipped")
            continue
        lines = lines_of(words)
        data = {
            "video": f.name,
            "size": f.stat().st_size,
            "words": [[w.text, round(w.start, 3), round(w.end, 3)] for w in words],
            "lines": lines,
        }
        words_file(f).write_text(json.dumps(data, ensure_ascii=False), "utf-8")
        body = [
            f"# video: {f.name}",
            "# Delete the words or whole lines that should go, save, then:",
            "#   prod textcut <project> <this file>",
            "# Keep the [number] at the start of each line. Lines stay in this order;",
            "# words typed in are not in the recording and are left out.",
            "",
        ]
        for n, idx in enumerate(lines, 1):
            said = "".join(words[i].text for i in idx).strip()
            body.append(f"[{n:03d} {mmss(words[idx[0]].start)}] {said}")
        dest = pathlib.Path(out, f"{f.stem}_text.txt")
        dest.write_text("\n".join(body) + "\n", encoding="utf-8")
        print(
            f"{f.name}: {len(words)} words in {len(lines)} lines "
            f"in {time.time() - t0:.0f}s -> {dest.name}",
            flush=True,
        )
    print("next: edit the _text.txt, then prod textcut <project> <file>")


def read_edit(path):
    """(video name or None, {line number: text}, errors, notes)"""
    video, kept, order, errors, notes = None, {}, [], [], []
    raw = pathlib.Path(path).read_text(encoding="utf-8-sig")
    for n, line in enumerate(raw.splitlines(), 1):
        s = line.strip()
        if not s:
            continue
        if s.startswith("#"):
            if m := HEAD.match(s):
                video = m.group(1)
            continue
        m = LINE.match(line)
        if not m:
            errors.append(f"line {n}: no [number] at the start: {s[:40]}")
            continue
        k = int(m.group(1))
        if k in kept:
            errors.append(f"line {n}: [{k:03d}] is there twice")
            continue
        kept[k] = m.group(2)
        order.append(k)
    if order != sorted(order):
        notes.append("lines were moved; the video keeps the original order")
    return video, kept, errors, notes


def plan(data, kept_text, length, pad):
    """Pieces to keep, cuts as (start, end, words), and [(line, letters added)]."""
    words = data["words"]
    keep = [False] * len(words)
    added = []
    for k, idx in enumerate(data["lines"], 1):
        if k not in kept_text:
            continue
        heard, owner = [], []
        for i in idx:
            for c in words[i][0]:
                if not c.isspace():
                    heard.append(c.lower())
                    owner.append(i)
        typed = [c.lower() for c in kept_text[k] if not c.isspace()]
        sm = difflib.SequenceMatcher(None, heard, typed, autojunk=False)
        hit, matched = {}, 0
        for a, _, size in sm.get_matching_blocks():
            for j in range(a, a + size):
                hit[owner[j]] = hit.get(owner[j], 0) + 1
            matched += size
        for i in idx:
            letters = sum(1 for c in words[i][0] if not c.isspace())
            keep[i] = letters == 0 or 2 * hit.get(i, 0) >= letters
        if len(typed) > matched:
            added.append((k, len(typed) - matched))
    cuts, i, n = [], 0, len(words)
    while i < n:
        if keep[i]:
            i += 1
            continue
        j = i
        while j + 1 < n and not keep[j + 1]:
            j += 1
        start = 0.0
        if i > 0:
            gap = words[i][1] - words[i - 1][2]
            start = words[i - 1][2] + max(0.0, min(pad, gap / 2))
        end = length
        if j + 1 < n:
            gap = words[j + 1][1] - words[j][2]
            end = words[j + 1][1] - max(0.0, min(pad, gap / 2))
        said = "".join(words[x][0] for x in range(i, j + 1)).strip()
        if end - start >= MIN_CUT:
            cuts.append((start, min(end, length), said))
        i = j + 1
    keep_spans, at = [], 0.0
    for a, b, _ in cuts:
        if a > at:
            keep_spans.append((at, a))
        at = max(at, b)
    if length - at > 1e-3:
        keep_spans.append((at, length))
    return keep_spans, cuts, added


def prepare(tf, pad):
    """Check one edited file. (result or None, errors, notes); result is
    (video, info, length, keep, cuts)."""
    tf = pathlib.Path(tf)
    name, kept, errors, notes = read_edit(tf)
    if name is None:
        stem = tf.stem.removesuffix("_text")
        found = [p for p in tf.parent.glob(f"{stem}.*") if p.suffix.lower() in VIDEO]
        name = found[0].name if found else None
    if name is None:
        errors.append("no '# video: <name>' line: keep the first lines of the file")
        return None, errors, notes
    video = tf.parent / name
    if not video.is_file():
        return (
            None,
            errors + [f"{name} is not in the project folder: push it again"],
            notes,
        )
    if not words_file(video).is_file():
        missing = f"no word times for {name}: run prod ai text <project> first"
        return None, errors + [missing], notes
    data = json.loads(words_file(video).read_text(encoding="utf-8"))
    if data.get("size") != video.stat().st_size:
        errors.append(
            f"{name} changed after its text was written: run prod ai text again"
        )
    unknown = sorted(set(kept) - set(range(1, len(data["lines"]) + 1)))
    if unknown:
        errors.append(
            "line numbers not in the text: " + ", ".join(f"[{k:03d}]" for k in unknown)
        )
    if not kept and not errors:
        errors.append("every line was deleted: nothing would be left")
    if errors:
        return None, errors, notes
    info = video_info(video)
    if info is None or not info["fps"]:
        return None, [f"{name}: cannot read its frame rate"], notes
    length = info["duration"] or data["words"][-1][2]
    keep, cuts, added = plan(data, kept, length, pad)
    for k, c in added:
        notes.append(
            f"[{k:03d}]: {c} letter(s) typed in are not in the recording, left out"
        )
    if not cuts:
        notes.append("nothing deleted: nothing to cut")
    return (video, info, length, keep, cuts), errors, notes


def show(tf, res, errors, notes):
    if res:
        video, _, length, keep, cuts = res
        kept = sum(b - a for a, b in keep)
        print(
            f"{pathlib.Path(tf).name} -> {video.name}: {length:.1f}s -> {kept:.1f}s, "
            f"{len(cuts)} cut(s)"
        )
    else:
        print(f"{pathlib.Path(tf).name}:")
    for e in errors:
        print(f"  ERROR {e}")
    for w in notes:
        print(f"  note  {w}")


def textcheck(path):
    if not pathlib.Path(path).is_file():
        sys.exit(f"not found: {path}")
    res, errors, notes = prepare(path, env_float("PAD", 0.08, 0, 0.3))
    show(path, res, errors, notes)
    if errors:
        sys.exit(1)


def report(video, cuts, length, kept, dest):
    lines = [
        (
            f"{video.name}: {length:.1f}s -> {kept:.1f}s, {len(cuts)} cuts, "
            f"{length - kept:.1f}s taken out"
        ),
        "",
        "cut (time in the original)      length  words",
    ]
    for a, b, said in cuts:
        lines.append(f"{stamp(a, '.')} - {stamp(b, '.')}  {b - a:5.2f}s  {said or '-'}")
    dest.write_text("\n".join(lines) + "\n", encoding="utf-8")


def textcut(src, out):
    from prod_jumpcut import on_frames, render
    from prod_timeline import cut_list

    src = pathlib.Path(src)
    wanted = [n for n in os.environ.get("TEXTFILES", "").split("/") if n]
    if not src.is_dir() or not wanted:
        sys.exit(
            "textcut needs the project folder and TEXTFILES= (prod textcut sets it)"
        )
    pad = env_float("PAD", 0.08, 0, 0.3)
    lufs = env_lufs()
    failed = False
    for name in wanted:
        tf = src / name
        if not tf.is_file():
            sys.exit(f"not in the project folder: {name}")
        res, errors, notes = prepare(tf, pad)
        show(tf, res, errors, notes)
        if errors:
            failed = True
            continue
        video, info, length, keep, cuts = res
        if not cuts:
            continue
        t0 = time.time()
        frames = on_frames(keep, info["fps"])
        kept = sum(b - a for a, b in frames) / float(info["fps"])
        dest = pathlib.Path(out, f"{video.stem}_textcut.mp4")
        render(video, info, frames, dest)
        note = level_video(dest, lufs)
        report(
            video, cuts, length, kept, pathlib.Path(out, f"{video.stem}_textcuts.txt")
        )
        cut_list(video, info["fps"], info["w"], info["h"], frames, out,
                 f"{video.stem}_textcut")  # fmt: skip
        print(
            f"{video.name}: {length:.1f}s -> {kept:.1f}s ({len(cuts)} cuts) "
            f"in {time.time() - t0:.0f}s -> {dest.name}{note}",
            flush=True,
        )
    if failed:
        sys.exit(1)
