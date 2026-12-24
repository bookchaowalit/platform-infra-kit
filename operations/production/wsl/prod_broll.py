"""prod-ai broll: footage from the library over a talking video, where the words fit.

  prod-ai broll <input> <out>

Whisper writes down what is said, cut into short phrases at pauses and at the
spaces between Thai phrases. A small language model (the one prod gen uses)
turns each phrase into a few English words on what a picture of it would show,
(one or two things, each looked for on its own), or NONE when it names nothing
that can be seen ("I have to file my taxes"
still can; "thank you for watching" cannot). Those words are looked for in the
footage library (prod footage; SigLIP 2 matches English far better than Thai),
and the phrases that match best get that footage over the speaker while they
are said: from the start of the phrase for its length (MINLEN to MAXLEN), with
a short fade at each end. The speaker is seen first (START) and between inserts (GAP), and at
most SHARE of the video is covered. The sound stays the talk's own.

Output per video: <name>_broll.mp4 and <name>_broll.txt (each insert: its
time, the words and what was looked for, the clip as name@start-end and how
well it matched; then the phrases that had nothing good enough). A footage shot is used once per video.

Settings (prod ai broll <project> KEY=VALUE):
  MINSCORE=0.1   how well footage must match a phrase (SigLIP; prod footage
                 find calls below 0.06 weak)
  MAXLEN=4       longest insert, seconds (1 - 15); MINLEN=1.5 shortest
  GAP=6          seconds of speaker at least between two inserts
  START=2        no insert in the first seconds
  SHARE=0.4      at most this share of the video under footage (0.1 - 0.9)
  FADE=0.2       fade in and out of each insert, seconds (0 - 1)
  LUFS=-14       sound evened to this loudness, -1 dBTP peaks (off: as recorded)
  SUB_LANG=th    language, as prod ai subs
  MODEL=large-v3 Whisper model (turbo hears Thai worse: "ชายหาดไซลขาว")
  TRANSLATE=0    look for the Thai words themselves (no language model)
"""

import os
import pathlib
import subprocess
import sys
import time

import numpy as np

from prod_ai import (
    VIDEO,
    env_lufs,
    inputs,
    level_video,
    nvenc_ok,
    stamp,
    video_info,
    whisper_model,
)
from prod_gen import env_float


from prod_timeline import safely  # noqa: E402


def settings():
    s = {
        "minscore": env_float("MINSCORE", 0.1, -1, 1),
        "maxlen": env_float("MAXLEN", 4, 1, 15),
        "minlen": env_float("MINLEN", 1.5, 0.5, 10),
        "gap": env_float("GAP", 6, 0, 60),
        "start": env_float("START", 2, 0, 60),
        "share": env_float("SHARE", 0.4, 0.1, 0.9),
        "fade": env_float("FADE", 0.2, 0, 1),
        "lufs": env_lufs(),
    }
    if s["minlen"] > s["maxlen"]:
        sys.exit("MINLEN must not be more than MAXLEN")
    return s


def library():
    """[(name, entry, vectors, shot index per vector, time per vector)]"""
    from prod_footage import VECS, load

    clips = []
    for name, t in load().items():
        npz = VECS / f"{name}.npz"
        if t.get("reindex") or not npz.exists():
            continue
        data = np.load(npz)
        clips.append(
            (name, t, data["vectors"].astype(np.float32), data["shot"], data["times"])
        )
    return clips


PAUSE = 0.25  # a gap in the speech this long ends a phrase
DESCRIBE = """A Thai video says the sentence below. Name what in it a camera could film: one or two
things, places or actions, each as a short English noun phrase of 2 to 6 words, two of them
separated by a semicolon, keeping the exact meaning of
the Thai words for it. Leave out time words, people's names, "I" and "we", and the words around it.
If the sentence names nothing a camera could film (a greeting, thanks, a feeling), answer NONE.
Answer with the noun phrases only, no quotes, no other text.

Sentence: {text}"""


def phrases(words, maxlen):
    """[(start, end, text)]: words up to a pause, or up to a space between Thai
    phrases once the phrase is a second long, and never much longer than
    an insert can be."""
    out, cur = [], []
    for w in words:
        if cur:
            gap = w.start - cur[-1].end
            long = cur[-1].end - cur[0].start
            if (
                gap >= PAUSE
                or (w.text.startswith(" ") and long >= 1.0)
                or long >= maxlen + 1
            ):
                out.append(cur)
                cur = []
        cur.append(w)
    if cur:
        out.append(cur)
    return [(p[0].start, p[-1].end, "".join(w.text for w in p).strip()) for p in out]


def describe(texts):
    """What to look for, per phrase: English words, or None for nothing that
    can be seen. The Thai itself with TRANSLATE=0."""
    if os.environ.get("TRANSLATE", "1") == "0":
        return list(texts)
    from prod_gen import translate

    out = []
    for en in translate(texts, template=DESCRIBE):
        en = en.strip(" .")
        out.append(None if not en or en.upper().startswith("NONE") else en)
    return out


def matches(clips, vec):
    """Best footage for one phrase vector: [(score, name, shot, time)], best
    first, one per shot."""
    found = []
    for name, _t, vecs, shot, times in clips:
        scores = vecs @ vec
        best = {}
        for s, k, tm in zip(scores, shot, times):
            if k not in best or s > best[k][0]:
                best[k] = (float(s), float(tm))
        found += [(s, name, int(k), tm) for k, (s, tm) in best.items()]
    return sorted(found, reverse=True)


def best_of(lists):
    """One list from the matches of each part of a phrase: each shot at its
    best score among the parts."""
    best = {}
    for found in lists:
        for score, name, k, tm in found:
            if (name, k) not in best or score > best[(name, k)][0]:
                best[(name, k)] = (score, name, k, tm)
    return sorted(best.values(), reverse=True)


def choose(said, options, clips, length, s):
    """Inserts as (start, end, words, name, clip a, clip b, score, phrase), in
    time order, and the indexes of the phrases left out."""
    entries = {name: t for name, t, *_ in clips}
    order = sorted(
        range(len(said)),
        key=lambda i: options[i][0][0] if options[i] else -9,
        reverse=True,
    )
    chosen, used, covered = [], set(), 0.0
    for i in order:
        a, b, text = said[i]
        if not options[i] or options[i][0][0] < s["minscore"]:
            continue
        start = max(a, s["start"])
        end = min(b, start + s["maxlen"], length - 0.5)
        if end - start < s["minlen"]:
            continue
        if any(start < e + s["gap"] and end > st - s["gap"] for st, e, *_ in chosen):
            continue
        if covered + (end - start) > s["share"] * length:
            continue
        for score, name, k, tm in options[i]:
            if score < s["minscore"]:
                break
            if (name, k) in used:
                continue
            t = entries[name]
            if t["kind"] == "image":
                ca, cb = 0.0, end - start
            else:
                sa, sb = t["shots"][k]
                d = min(end - start, sb - sa)
                if d < s["minlen"]:
                    continue
                ca = min(max(sa, tm - d / 2), sb - d)
                cb = ca + d
                end = start + d
            chosen.append((start, end, text, name, ca, cb, score, i))
            used.add((name, k))
            covered += end - start
            break
    chosen.sort()
    taken = {c[7] for c in chosen}
    return chosen, [i for i in range(len(said)) if i not in taken]


def render(f, info, inserts, fade, dest):
    from prod_footage import ROOT, load

    lib = load()
    w, h = info["w"], info["h"]
    fps = info["fps"]
    cmd = [
        "ffmpeg",
        "-hide_banner",
        "-nostdin",
        "-loglevel",
        "error",
        "-y",
        "-i",
        str(f),
    ]
    parts, last = [], "0:v"
    for n, (start, end, _, name, ca, *_rest) in enumerate(inserts, 1):
        t = lib[name]
        d = end - start
        src = str(ROOT / t["file"])
        if t["kind"] == "image":
            cmd += ["-loop", "1", "-t", f"{d:.3f}", "-i", src]
        else:
            cmd += ["-ss", f"{ca:.3f}", "-t", f"{d:.3f}", "-i", src]
        fd = min(fade, d / 3)
        chain = (
            f"[{n}:v]scale={w}:{h}:force_original_aspect_ratio=increase,"
            f"crop={w}:{h},setsar=1,fps={fps.numerator}/{fps.denominator},"
            "format=yuva420p"
        )
        if fd > 0:
            chain += (
                f",fade=t=in:st=0:d={fd:.3f}:alpha=1"
                f",fade=t=out:st={d - fd:.3f}:d={fd:.3f}:alpha=1"
            )
        chain += f",setpts=PTS-STARTPTS+{start:.3f}/TB[i{n}]"
        parts.append(chain)
        parts.append(
            f"[{last}][i{n}]overlay=eof_action=pass:"
            f"enable='between(t,{start:.3f},{end:.3f})'[b{n}]"
        )
        last = f"b{n}"
    parts.append(f"[{last}]format=yuv420p[v]")
    venc = [
        "-c:v",
        "h264_nvenc",
        "-preset",
        "p5",
        "-rc",
        "vbr",
        "-cq",
        "19",
        "-b:v",
        "0",
    ]
    if not nvenc_ok():
        venc = ["-c:v", "libx264", "-preset", "slow", "-crf", "18"]
    cmd += ["-filter_complex", ";".join(parts), "-map", "[v]", "-map", "0:a?"]
    cmd += venc + ["-c:a", "copy", "-movflags", "+faststart", str(dest)]
    subprocess.run(cmd, check=True)


def broll_timeline(f, info, inserts, out):
    """The talk on V1 with its sound, each insert on V2 over it."""
    from prod_footage import ROOT, load
    from prod_timeline import Timeline

    lib = load()
    tl = Timeline(f"{f.stem}_broll", info["fps"], info["w"], info["h"], out, "fill")
    tl.clip(f, 0, info["duration"])
    for start, end, _, name, ca, *_rest in inserts:
        t = lib[name]
        kind = "still" if t["kind"] == "image" else "video"
        tl.clip(ROOT / t["file"], ca, end - start, at=start, track="V2", kind=kind)
    return tl.write()


def report(f, said, looked, options, inserts, left, s, dest):
    def best(i):
        if looked[i] is None:
            return "  -  "
        return f"{options[i][0][0]:5.2f}" if options[i] else "  -  "

    lines = [
        (
            f"{f.name}: {len(inserts)} insert(s), "
            f"{sum(e - a for a, e, *_ in inserts):.1f}s under footage (MINSCORE={s['minscore']})"
        ),
        "",
        "time (in the video)          score  footage                 words",
    ]
    for a, e, text, name, ca, cb, score, i in inserts:
        clip = f"{name}@{ca:.1f}-{cb:.1f}"
        lines.append(
            f"{stamp(a, '.')} - {stamp(e, '.')}  {score:5.2f}  {clip:<23} {text}"
        )
        if looked[i] != text:
            lines.append(f"{'':47}looked for: {looked[i]}")
    if left:
        lines += [
            "",
            (
                "no insert (best score; - nothing to show, or too short, or too close"
                " to another insert)"
            ),
        ]
        for i in left:
            a, _e, text = said[i]
            what = "nothing to show" if looked[i] is None else looked[i]
            lines.append(f"  {stamp(a, '.')}  {best(i)}  {text}  [{what}]")
    dest.write_text("\n".join(lines) + "\n", encoding="utf-8")


def broll(src, out):
    import gc

    import torch

    from prod_captions import whisper_words
    from prod_footage import text_vectors

    s = settings()
    clips = library()
    if not clips:
        sys.exit("no indexed footage yet: prod footage add <videos or pictures>")
    lang = os.environ.get("SUB_LANG", "th")
    name = os.environ.get("MODEL", "large-v3")
    # Whisper, the language model and SigLIP one after another: together they
    # do not fit in 6 GB.
    todo, model = [], None
    for f in inputs(src, VIDEO):
        info = video_info(f)
        if info is None or not info["audio"] or not info["fps"]:
            print(f"{f.name}: needs picture, sound and a frame rate; skipped")
            continue
        if model is None:
            model = whisper_model(name)
            print(
                f"MODEL whisper {name}; {len(clips)} footage clip(s) in the library",
                flush=True,
            )
        words, _ = whisper_words(model, f, lang)
        if not words:
            print(f"{f.name}: no speech heard, skipped")
            continue
        todo.append((f, info, phrases(words, s["maxlen"])))
    del model
    gc.collect()
    torch.cuda.empty_cache()
    if not todo:
        sys.exit("no video with speech")
    looked_all = describe([t for _, _, said in todo for _, _, t in said])
    for f, info, said in todo:
        t0 = time.time()
        looked, looked_all = looked_all[: len(said)], looked_all[len(said) :]
        parts = [
            [x.strip() for x in q.split(";") if x.strip()] if q else [] for q in looked
        ]
        flat = [x for ps in parts for x in ps]
        vecs = iter(text_vectors(flat, device="cuda") if flat else [])
        options = [best_of([matches(clips, next(vecs)) for _ in ps]) for ps in parts]
        inserts, left = choose(said, options, clips, info["duration"], s)
        report(
            f, said, looked, options, inserts, left, s,
            pathlib.Path(out, f"{f.stem}_broll.txt"),
        )  # fmt: skip
        if not inserts:
            print(f"{f.name}: no phrase matched the footage well enough "
                  f"(MINSCORE={s['minscore']}; see {f.stem}_broll.txt)")  # fmt: skip
            continue
        dest = pathlib.Path(out, f"{f.stem}_broll.mp4")
        render(f, info, inserts, s["fade"], dest)
        safely(broll_timeline, f, info, inserts, out)
        note = level_video(dest, s["lufs"])
        print(
            f"{f.name}: {len(inserts)} insert(s) from {len(said)} phrases "
            f"in {time.time() - t0:.0f}s -> {dest.name}{note}",
            flush=True,
        )
        for a, e, text, nm, ca, cb, score, i in inserts:
            print(
                f"  {a:6.1f}-{e:5.1f}s {score:.2f} {nm}@{ca:.1f}-{cb:.1f}  {text}"
                f"  [{looked[i]}]"
            )
