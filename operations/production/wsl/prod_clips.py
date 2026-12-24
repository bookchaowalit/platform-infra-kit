"""prod-ai clips: cut a long video into short vertical clips of its best moments.

  prod-ai clips <input> <out>

For each video: Whisper writes down what is said, a small language model on the
GPU (Qwen3-4B-Instruct, 4-bit, offline) picks the moments that work alone as
short clips, and ffmpeg cuts each one to 9:16 (1080x1920) with the subtitles
burned in. Output per video, best clip first:
  <name>_clip01.mp4 ...   vertical clip with subtitles
  <name>_clip01.srt       its subtitles (fix and re-burn with prod burn)
  <name>_clip01.txt       suggested caption for the post (title, text, hashtags)
  <name>_clips.txt        list: time in the source, length, title, why it was chosen
  <name>.srt / .vtt       subtitles of the whole video

Settings (prod ai clips <project> KEY=VALUE):
  CLIPS=3        how many clips per video (1-10)
  MINLEN=15      shortest clip in seconds (5-120); a complete moment down to 60%
                 of it is kept as it is, never padded with the lines around it
  MAXLEN=60      longest clip in seconds (10-180, more than MINLEN)
  FIT=blur       how a wide picture fills the tall frame: blur (whole picture on
                 a blurred copy of itself), face (a crop that keeps the faces in the
                 picture and follows them, prod_reframe.py; a clip with no face
                 gets blur) or crop (the middle only, sides cut)
  SUBS=1         0 = no subtitles burned in (the .srt files are still written)
  MAXCHARS=22    characters per subtitle line in the clips
  SUB_LANG=th    language spoken (en, ja, auto ...); MODEL=large-v3 Whisper model
  LLM=<id>       Hugging Face model that picks the clips (default pinned below)
  BRIEF='...'    extra wish for the picker, e.g. 'funny moments' or 'tips only'
  LUFS=-14       loudness of each clip, peaks under -1 dBTP (off: the sound as it
                 is); the same fixed gain and limiter as prod ai loudness
"""

import gc
import json
import os
import pathlib
import re
import subprocess
import sys
import tempfile
import time

from prod_ai import (
    VIDEO,
    clean_audio,
    cues,
    env_int,
    env_lufs,
    has_audio,
    inputs,
    load_audio,
    measure,
    nvenc_ok,
    stamp,
    write_subs,
    whisper_model,
)

LLM_ID = "Qwen/Qwen3-4B-Instruct-2507"  # Apache-2.0, writes Thai; about 3 GB of GPU memory in 4-bit
LLM_REV = "cdbee75f17c01a7cc42f958dc650907174af0554"
W, H = 1080, 1920
WINDOW = 4500  # characters of transcript per request (fits the model's context with room to spare)


from prod_timeline import safely  # noqa: E402


def settings():
    s = {
        "clips": env_int("CLIPS", 3, range(1, 11)),
        "minlen": env_int("MINLEN", 15, range(5, 121)),
        "maxlen": env_int("MAXLEN", 60, range(10, 181)),
        "fit": os.environ.get("FIT", "blur"),
        "subs": os.environ.get("SUBS", "1"),
        "maxchars": env_int("MAXCHARS", 22, range(8, 61)),
        "brief": os.environ.get("BRIEF", "").strip()[:300],
        "lufs": env_lufs(),
    }
    if s["maxlen"] <= s["minlen"]:
        sys.exit(f"MAXLEN ({s['maxlen']}) must be more than MINLEN ({s['minlen']})")
    if s["fit"] not in ("blur", "face", "crop"):
        sys.exit(f"FIT must be blur, face or crop: {s['fit']}")
    if s["subs"] not in ("0", "1"):
        sys.exit(f"SUBS must be 0 or 1: {s['subs']}")
    return s


# ---------------------------------------------------------------- 1. transcript


def transcribe(files):
    """Whisper on every file first, then free the GPU for the language model."""
    lang = os.environ.get("SUB_LANG", "th")
    name = os.environ.get("MODEL", "large-v3")
    model = whisper_model(name)
    print(f"MODEL whisper {name} on cuda", flush=True)
    out = {}
    for f in files:
        t0 = time.time()
        segments, info = model.transcribe(
            load_audio(f),
            language=None if lang == "auto" else lang,
            beam_size=5,
            word_timestamps=True,
            vad_filter=True,
            condition_on_previous_text=False,
            temperature=0.0,  # one try: retries at higher temperatures doubled the time on Thai, same words
        )
        segments = list(segments)
        out[f] = (segments, info.duration)
        print(
            f"{f.name}: {info.duration:.0f}s written down in {time.time() - t0:.0f}s",
            flush=True,
        )
    del model
    gc.collect()
    return out


# ---------------------------------------------------------------- 2. pick moments


def load_llm():
    import torch
    from transformers import AutoModelForCausalLM, AutoTokenizer, BitsAndBytesConfig

    from huggingface_hub.utils import logging as hub_logging

    hub_logging.set_verbosity_error()  # no "unauthenticated requests" notice: public model
    model_id = os.environ.get("LLM", LLM_ID)
    rev = LLM_REV if model_id == LLM_ID else None
    t0 = time.time()
    tok = AutoTokenizer.from_pretrained(model_id, revision=rev)
    quant = BitsAndBytesConfig(
        load_in_4bit=True,
        bnb_4bit_quant_type="nf4",
        bnb_4bit_compute_dtype=torch.float16,
    )
    model = AutoModelForCausalLM.from_pretrained(
        model_id, revision=rev, quantization_config=quant, device_map="cuda:0"
    )
    model.eval()
    print(f"MODEL {model_id} (4-bit) loaded in {time.time() - t0:.0f}s", flush=True)
    return tok, model


PROMPT = """You choose moments from a video transcript to cut into short vertical clips (Reels, TikTok, Shorts).
The transcript is numbered lines: [number] start-end seconds | text.

Pick up to {k} clips. Each clip is a continuous range of lines, from line "first" to line "last", and:
- lasts between {minlen} and {maxlen} seconds (end of last line minus start of first line),
- starts where a new thought starts and hooks the viewer in its first seconds,
- ends at the end of a complete sentence or idea,
- makes sense to someone who has not seen the rest of the video,
- does not overlap another clip.
Prefer a strong claim, a useful tip, a surprise, a story with a payoff, emotion or humour. Leave out greetings, filler, sponsor lines and the closing
("that's all for today", "subscribe", "see you next time"): a clip never starts or ends with them,
so its last line is still about its topic.{brief}

Answer with JSON only, no other text:
{{"clips": [{{"first": 12, "last": 20, "score": 8, "title": "short title", "caption": "post caption with 2-3 hashtags", "why": "one short reason"}}]}}
score is 1-10 (10 = would stop people scrolling). Write title, caption and why in the language of the transcript.

Transcript:
{lines}"""


def ask(tok, model, prompt):
    import torch

    msgs = [{"role": "user", "content": prompt}]
    enc = tok.apply_chat_template(
        msgs, add_generation_prompt=True, return_dict=True, return_tensors="pt"
    ).to(model.device)
    with torch.inference_mode():
        ids = model.generate(
            **enc, max_new_tokens=1200, do_sample=False, repetition_penalty=1.05
        )
    return tok.decode(ids[0][enc["input_ids"].shape[1] :], skip_special_tokens=True)


def json_in(answer):
    """The JSON object in the model's answer, or {} if there is none."""
    m = re.search(r"\{.*\}", answer, re.DOTALL)
    try:
        data = json.loads(m.group(0)) if m else {}
    except json.JSONDecodeError:
        return {}
    return data if isinstance(data, dict) else {}


def parse(answer):
    items = json_in(answer).get("clips", [])
    if not isinstance(items, list):
        return []
    return [c for c in items if isinstance(c, dict)]


def windows(lines):
    """Groups of line numbers of about WINDOW characters, overlapping by a few lines."""
    start = 0
    while start < len(lines):
        size, end = 0, start
        while end < len(lines) and (size < WINDOW or end == start):
            size += len(lines[end][2]) + 20
            end += 1
        yield start, end
        if end >= len(lines):
            break
        start = max(start + 1, end - 6)


def shorten(lines, a, b, maxlen):
    """Drop lines from the end of [a, b] until it lasts at most maxlen. A clip is
    never stretched into the lines around it: those are often a greeting or the
    closing, so a complete moment a little under MINLEN is kept as it is."""
    while lines[b][1] - lines[a][0] > maxlen and b > a:
        b -= 1
    return a, b


TRIM = """These numbered lines were cut from a video as one short clip about: {title}

List the lines that are NOT part of that topic: a greeting, filler, a closing such as
"that's all for today", "subscribe", "see you next time", or a different topic.
A line that explains, continues or finishes the topic belongs to it, even if short.

Answer with JSON only: {{"off": [<line numbers>]}}, or {{"off": []}} if every line belongs.

{lines}"""


def tighten(tok, model, lines, c, s):
    """Second look at one chosen clip: drop off-topic lines at its start or end
    (never in the middle: a clip stays one continuous piece)."""
    text = "\n".join(f"[{i}] {lines[i][2]}" for i in range(c["a"], c["b"] + 1))
    got = json_in(ask(tok, model, TRIM.format(title=c["title"] or "-", lines=text)))
    try:
        off = {int(n) for n in got.get("off", [])}
    except (TypeError, ValueError):
        return
    a, b = c["a"], c["b"]
    while a < b and a in off:
        a += 1
    while b > a and b in off:
        b -= 1
    if (a, b) == (c["a"], c["b"]):
        return
    if (
        lines[b][1] - lines[a][0] < s["minlen"] * 0.6
    ):  # too little left: keep the first choice
        return
    print(f"  trimmed lines {c['a']}-{c['b']} to {a}-{b}", flush=True)
    c["a"], c["b"] = a, b


def pick(tok, model, lines, s):
    found = []
    for lo, hi in windows(lines):
        text = "\n".join(
            f"[{i}] {lines[i][0]:.1f}-{lines[i][1]:.1f} | {lines[i][2]}"
            for i in range(lo, hi)
        )
        span = lines[hi - 1][1] - lines[lo][0]
        k = max(1, min(s["clips"] + 2, round(span / s["minlen"])))
        brief = f"\nThe owner's wish: {s['brief']}" if s["brief"] else ""
        prompt = PROMPT.format(
            k=k, minlen=s["minlen"], maxlen=s["maxlen"], brief=brief, lines=text
        )
        got = parse(ask(tok, model, prompt))
        for c in got:
            try:
                a, b = int(c["first"]), int(c["last"])
                score = float(c.get("score", 5))
            except (KeyError, TypeError, ValueError):
                continue
            if not (lo <= a <= b < hi):
                continue
            a, b = shorten(lines, a, b, s["maxlen"])
            length = lines[b][1] - lines[a][0]
            if length < s["minlen"] * 0.6 or length > s["maxlen"]:
                continue
            found.append(
                {
                    "a": a,
                    "b": b,
                    "score": max(1.0, min(10.0, score)),
                    "title": str(c.get("title", "")).strip()[:120],
                    "caption": str(c.get("caption", "")).strip()[:2000],
                    "why": str(c.get("why", "")).strip()[:300],
                }
            )
        print(f"  lines {lo}-{hi - 1}: {len(got)} suggested", flush=True)
    chosen = []
    for c in sorted(found, key=lambda c: (-c["score"], c["a"])):
        if all(c["b"] < o["a"] or c["a"] > o["b"] for o in chosen):
            chosen.append(c)
        if len(chosen) == s["clips"]:
            break
    for c in chosen:
        tighten(tok, model, lines, c, s)
    return chosen


# ---------------------------------------------------------------- 3. cut


def video_size(f):
    out = subprocess.run(
        [
            "ffprobe",
            "-v",
            "error",
            "-select_streams",
            "v:0",
            "-show_entries",
            "stream=width,height",
            "-of",
            "csv=p=0",
            str(f),
        ],
        check=True,
        capture_output=True,
        text=True,
    ).stdout.split(",")
    return int(out[0]), int(out[1])


def clip_cues(all_cues, t0, t1):
    out = []
    for a, b, t in all_cues:
        if min(b, t1) - max(a, t0) < 0.3:  # outside, or only a sliver at an edge
            continue
        out.append((max(a, t0) - t0, min(b, t1) - t0, t))
    return out


BLUR = (
    f"[0:v]split[a][b];[a]scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},"
    f"boxblur=30:3,eq=brightness=-0.08[bg];[b]scale={W}:{H}:force_original_aspect_ratio=decrease[fg];"
    "[bg][fg]overlay=(W-w)/2:(H-h)/2,setsar=1"
)


def cut(f, t0, t1, srt, dest, s, venc):
    w, h = video_size(f)
    wide = w * 16 >= h * 9 * 1.02  # wider than 9:16
    with tempfile.TemporaryDirectory() as tmp:
        graph = f"[0:v]scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},setsar=1"
        if wide and s["fit"] == "blur":  # picture on a blurred copy
            graph = BLUR
        elif wide and s["fit"] == "face":
            from prod_reframe import crop_graph, plan

            p = plan(f, t0, t1)
            for n in p["notes"]:
                print(f"    {n}", flush=True)
            if p["faces"]:
                graph = crop_graph(p, pathlib.Path(tmp, "rf.cmd"), W, H)
            else:
                print(
                    "    no face in this clip: picture on a blurred copy instead",
                    flush=True,
                )
                graph = BLUR
        if srt:
            plain = pathlib.Path(
                tmp, "s.srt"
            )  # libass filter paths: keep them free of special characters
            plain.write_text(srt.read_text(encoding="utf-8"), encoding="utf-8")
            # libass scales text by a 288-unit height; size a full line of maxchars to 85% of the width,
            # and put it at about a quarter of the height from the bottom (clear of app buttons).
            size = min(16.0, 0.85 * W / (s["maxchars"] * 0.33) / (H / 288))
            style = f"FontName=Noto Sans Thai,Bold=1,FontSize={size:.1f},Outline=1.8,Shadow=0,MarginV=70"
            graph += f",subtitles={plain}:charenc=UTF-8:force_style='{style}'"
        graph += ",format=yuv420p[v]"
        # cut to a work file first when the sound is to be levelled afterwards
        level = s["lufs"] is not None
        cut_to = pathlib.Path(tmp, "cut.mp4") if level else dest
        cmd = [
            "ffmpeg",
            "-hide_banner",
            "-loglevel",
            "error",
            "-y",
            "-ss",
            f"{t0:.3f}",
            "-to",
            f"{t1:.3f}",
            "-i",
            str(f),
        ]
        cmd += ["-filter_complex", graph, "-map", "[v]", "-map", "0:a:0?"]
        cmd += venc + [
            "-c:a",
            "aac",
            "-b:a",
            "192k",
            "-movflags",
            "+faststart",
            str(cut_to),
        ]
        subprocess.run(cmd, check=True)
        if level:  # one gain to LUFS and a -1 dBTP limiter, as prod ai loudness
            if not has_audio(cut_to) or measure(cut_to, None) is None:  # no sound
                cut_to.replace(dest)
            else:
                clean_audio(cut_to, dest, None, s["lufs"])


def first_frame(t0, rate, exact=True):
    """The time of the frame ffmpeg starts on: the first at or after the cut, which it is given in
    thousandths. exact=False: a file that keeps its frames' times in thousandths (MKV, WebM)."""
    from fractions import Fraction

    cut = Fraction(f"{t0:.3f}")
    n = max(0, int(cut * rate) - 1)
    while True:
        at = n / rate
        # (a millionth: MP4 keeps times on a grid far finer than a frame, not exactly)
        if (
            at if exact else Fraction(int(at * 1000 + Fraction(1, 2)), 1000)
        ) >= cut - Fraction(1, 10**6):
            return at
        n += 1


def clip_timeline(f, t0, t1, base, out):
    """The clip as a 1080x1920 timeline over the original (the picture filled;
    in Final Cut Pro, Smart Conform follows the faces)."""
    from fractions import Fraction

    from prod_timeline import Timeline, probe

    rate = probe(f).get("fps") or 30
    tl = Timeline(base.name, rate, 1080, 1920, out, "fill")
    exact = pathlib.Path(f).suffix.lower() not in (".mkv", ".webm")
    tl.clip(f, first_frame(t0, Fraction(rate), exact), t1 - t0)
    return tl.write()


def clips(src, out):
    s = settings()
    files = inputs(src, VIDEO)
    talk = transcribe(files)
    tok, model = load_llm()
    plans = {}
    for f, (segments, total) in talk.items():
        lines = cues(segments, 70)  # sentence-sized lines for the picker
        sub_cues = cues(segments, s["maxchars"])
        write_subs(cues(segments, 38), pathlib.Path(out, f.stem))
        if not lines:
            print(f"{f.name}: no speech found, skipped")
            continue
        print(f"{f.name}: choosing moments from {len(lines)} lines", flush=True)
        t0 = time.time()
        chosen = pick(tok, model, lines, s)
        print(
            f"{f.name}: {len(chosen)} clips chosen in {time.time() - t0:.0f}s",
            flush=True,
        )
        plans[f] = (lines, sub_cues, total, chosen)
    del model
    gc.collect()
    import torch

    torch.cuda.empty_cache()

    venc = [
        "-c:v",
        "h264_nvenc",
        "-preset",
        "p5",
        "-rc",
        "vbr",
        "-cq",
        "20",
        "-b:v",
        "0",
    ]
    if not nvenc_ok():
        venc = ["-c:v", "libx264", "-preset", "medium", "-crf", "19"]
    made = 0
    for f, (lines, sub_cues, total, chosen) in plans.items():
        listing = [f"{f.name}: {len(chosen)} clips, best first\n"]
        for n, c in enumerate(chosen, 1):
            t0 = max(0.0, lines[c["a"]][0] - 0.15)
            t1 = min(total or lines[c["b"]][1] + 0.5, lines[c["b"]][1] + 0.5)
            base = pathlib.Path(out, f"{f.stem}_clip{n:02}")
            write_subs(clip_cues(sub_cues, t0, t1), base)
            base.with_suffix(".vtt").unlink()
            srt = base.with_suffix(".srt") if s["subs"] == "1" else None
            cut(f, t0, t1, srt, base.with_suffix(".mp4"), s, venc)
            safely(clip_timeline, f, t0, t1, base, out)
            post = "\n\n".join(x for x in (c["title"], c["caption"]) if x)
            base.with_suffix(".txt").write_text(post + "\n", encoding="utf-8")
            listing.append(
                f"clip{n:02}  {stamp(t0, '.')[:-4]} - {stamp(t1, '.')[:-4]}  ({t1 - t0:.0f}s)  score {c['score']:.0f}\n"
                f"  {c['title']}\n  why: {c['why']}\n"
            )
            print(f"  {base.name}.mp4  {t1 - t0:.0f}s  {c['title']}", flush=True)
            made += 1
        if not chosen:
            listing.append(
                "no clip found: try a smaller MINLEN, a larger MAXLEN or a BRIEF\n"
            )
        pathlib.Path(out, f"{f.stem}_clips.txt").write_text(
            "\n".join(listing), encoding="utf-8"
        )
    if not made:
        sys.exit("no clips made (see the _clips.txt files)")
