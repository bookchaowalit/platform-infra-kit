"""prod-ai captions: animated captions burned into each video, word by word.

  prod-ai captions <input> <out>

Whisper writes down what is said with the time of every word (Thai is cut into
whole words with PyThaiNLP), the words are grouped into short lines and drawn
over the picture, each word lit up as it is spoken. If the project has an
edited subtitle file named after the video (<name>.srt or .vtt), its text and
times are used instead of Whisper; the words of each subtitle are then timed by
their length.

Output per video: <name>_captions.mp4 (sound copied) and <name>.srt / .vtt
with the lines (edit, push back, run again).

Settings (prod ai captions <project> KEY=VALUE):
  STYLE=karaoke    karaoke: the whole line, the spoken word in colour
                   pop: the words of a line appear one by one as spoken
                   word: one word at a time, big, in the middle (unless POS=)
  MAXCHARS=        letters per line (default 16 on a tall video, 30 on a wide one)
  WORDS=5          most words on a line
  POS=bottom       bottom (above the app buttons on a tall video), middle, top
  COLOR=#FFD400    colour of the spoken word (default: the brand colour, or
                   yellow when the brand colour is white)
  SIZE=1           text size, 0.5 - 2
  BRAND=<name>     brand kit for the font (as prod ai thumb)
  SUB_LANG=th, MODEL=large-v3   as prod ai subs
  LUFS=-14         loudness of the result, peaks under -1 dBTP (off: the sound as
                   it is), as prod ai loudness
"""

import os
import pathlib
import re
import subprocess
import sys
import tempfile
import time
import unicodedata
from types import SimpleNamespace

from prod_ai import (
    VIDEO,
    env_int,
    env_lufs,
    level_video,
    inputs,
    load_audio,
    nvenc_ok,
    phrases,
    read_subs,
    report_subs,
    thai_words,
    video_info,
    write_subs,
    whisper_model,
)

STYLES = ("karaoke", "pop", "word")
THAI = re.compile("[฀-๿]")
END = ".?!。？！"
WHITE = "&H00FFFFFF"


def settings():
    style = os.environ.get("STYLE", "karaoke").lower()
    if style not in STYLES:
        sys.exit(f"STYLE must be one of {', '.join(STYLES)}: {style}")
    pos = os.environ.get("POS", "bottom").lower()
    if pos not in ("bottom", "middle", "top"):
        sys.exit(f"POS must be bottom, middle or top: {pos}")
    color = os.environ.get("COLOR", "")
    if color and not re.fullmatch(r"#[0-9A-Fa-f]{6}", color):
        sys.exit(f"COLOR must look like #RRGGBB: {color}")
    raw = os.environ.get("SIZE", "1")
    try:
        size = float(raw)
    except ValueError:
        sys.exit(f"SIZE must be a number: {raw}")
    if not 0.5 <= size <= 2:
        sys.exit(f"SIZE must be between 0.5 and 2: {raw}")
    maxchars = os.environ.get("MAXCHARS")
    if maxchars is not None:
        maxchars = env_int("MAXCHARS", 16)
        if not 6 <= maxchars <= 60:
            sys.exit(f"MAXCHARS must be between 6 and 60: {maxchars}")
    words = env_int("WORDS", 5)
    if not 1 <= words <= 12:
        sys.exit(f"WORDS must be between 1 and 12: {words}")
    return {
        "style": style,
        "pos": pos,
        "color": color,
        "size": size,
        "maxchars": maxchars,
        "words": words,
        "lufs": env_lufs(),
    }


def ass_colour(hex_rgb):
    return f"&H00{hex_rgb[5:7]}{hex_rgb[3:5]}{hex_rgb[1:3]}".upper()


def vis(text):
    """Letters as they take up room: Thai vowel and tone marks above or below a
    letter do not count (Unicode category Mn: unicodedata.combining() is 0 for
    most of them)."""
    return sum(1 for c in text.strip() if unicodedata.category(c) != "Mn")


def esc(text):
    return text.replace("\\", "").replace("{", "(").replace("}", ")")


# ---------------------------------------------------------------- words


def tidy(pieces):
    """(text, start, end) words; a word after a space keeps one leading space."""
    out, space = [], False
    for p in pieces:
        if not p.word.strip():
            space = True
            continue
        text = p.word.strip()
        if out and (space or p.word[:1].isspace()):
            text = " " + text
        out.append(SimpleNamespace(text=text, start=p.start, end=p.end))
        space = p.word[-1:].isspace()
    return out


def whisper_words(model, f, lang):
    segments, info = model.transcribe(
        load_audio(f),
        language=None if lang == "auto" else lang,
        beam_size=5,
        word_timestamps=True,
        vad_filter=True,
        condition_on_previous_text=False,
        temperature=0.0,  # one try: retries at higher temperatures doubled the time on Thai, same words
    )
    words = []
    for seg in segments:
        for ph in phrases(seg.words or []):
            joined = "".join(w.word for w in ph)
            ws = tidy(thai_words(ph) if THAI.search(joined) else ph)
            if ws and words and not ws[0].text.startswith(" "):
                ws[0].text = " " + ws[0].text  # a new phrase starts after a space
            words.extend(ws)
    if words:
        words[0].text = words[0].text.lstrip()
    return words, info.language


def subtitle_words(cues):
    """Words of edited subtitles, each subtitle's time shared out by length."""
    words = []
    for a, b, text in cues:
        text = " ".join(text.split())
        ws = tidy(thai_words([SimpleNamespace(word=text, start=a, end=b)]))
        if len(ws) == 1 and " " in text:  # no PyThaiNLP: split at spaces
            parts = text.split(" ")
            total = sum(len(p) for p in parts) or 1
            ws, t = [], a
            for p in parts:
                d = (b - a) * len(p) / total
                ws.append(SimpleNamespace(text=" " + p, start=t, end=t + d))
                t += d
            ws[0].text = ws[0].text.lstrip()
        if ws and words:
            ws[0].text = " " + ws[0].text.lstrip()
        ws[-1].cue_end = True  # a subtitle's end is a line's end
        words.extend(ws)
    if words:
        words[0].text = words[0].text.lstrip()
    return words


def lines_of(words, maxchars, maxwords):
    """Short lines: a new one when the next word would not fit, after a pause of
    half a second, after the end of a sentence or of an edited subtitle."""
    out, cur = [], []
    for w in words:
        if cur and (
            vis("".join(x.text for x in cur) + w.text) > maxchars
            or len(cur) >= maxwords
            or w.start - cur[-1].end >= 0.5
        ):
            out.append(cur)
            cur = []
        cur.append(w)
        if w.text.rstrip()[-1:] in END or getattr(w, "cue_end", False):
            out.append(cur)
            cur = []
    if cur:
        out.append(cur)
    for ln in out:
        ln[0].text = ln[0].text.lstrip()
    return out


def timed(lines):
    """(start, end) of every line: from its first word to a quarter second after
    its last, but never into the next line."""
    spans = []
    for i, ln in enumerate(lines):
        a = ln[0].start
        b = max(ln[-1].end + 0.25, a + 0.3)
        if i + 1 < len(lines):
            b = min(b, lines[i + 1][0].start)
        spans.append((a, max(b, a + 0.05)))
    return spans


# ---------------------------------------------------------------- drawing


def ts(t):
    cs = round(max(t, 0) * 100)
    h, cs = divmod(cs, 360000)
    m, cs = divmod(cs, 6000)
    s, cs = divmod(cs, 100)
    return f"{h}:{m:02}:{s:02}.{cs:02}"


def header(w, h, font, size, pos, colour=WHITE, edge="&H00000000"):
    if pos == "middle":
        align, mv = 5, 0
    elif pos == "top":
        align, mv = 8, round(h * 0.1)
    else:  # a tall video's bottom fifth sits under the app's buttons and caption
        align, mv = 2, round(h * (0.22 if h > w else 0.08))
    outline, shadow = max(2, round(size * 0.09)), max(1, round(size * 0.04))
    return f"""[Script Info]
ScriptType: v4.00+
PlayResX: {w}
PlayResY: {h}
WrapStyle: 2
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: C,{font},{size},{colour},{colour},{edge},&H80000000,1,0,0,0,100,100,0,0,1,{outline},{shadow},{align},{round(w * 0.05)},{round(w * 0.05)},{mv},1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""


def events(lines, spans, style, hl):
    """Dialogue lines. Every word keeps its place on the line (words not yet
    spoken are drawn see-through), so nothing shifts as the colour moves."""
    out = []
    for ln, (a, b) in zip(lines, spans):
        for i, w in enumerate(ln):
            t0 = a if i == 0 else w.start
            t1 = b if i + 1 == len(ln) else ln[i + 1].start
            t0, t1 = max(t0, a), min(t1, b)
            if t1 - t0 < 0.01:
                continue
            fx = ""
            if style == "word":
                fx = "{\\fscx70\\fscy70\\t(0,90,\\fscx108\\fscy108)\\t(90,170,\\fscx100\\fscy100)}"
                text = f"{{\\1c{hl}}}{esc(w.text.strip())}"
            else:
                if i == 0:  # the line comes in with a small grow
                    fx = "{\\fad(60,0)\\fscx90\\fscy90\\t(0,110,\\fscx100\\fscy100)}"
                parts = []
                for j, x in enumerate(ln):
                    lead = " " if x.text.startswith(" ") else ""
                    word = esc(x.text.strip())
                    if j < i:
                        parts.append(f"{lead}{{\\1c{WHITE}\\alpha&H00&}}{word}")
                    elif j == i:
                        pop = (
                            "\\alpha&HFF&\\t(0,90,\\alpha&H00&)"
                            if style == "pop" and i
                            else "\\alpha&H00&"
                        )
                        parts.append(f"{lead}{{\\1c{hl}{pop}}}{word}")
                    else:
                        hide = "\\alpha&HFF&" if style == "pop" else "\\alpha&H00&"
                        parts.append(f"{lead}{{\\1c{WHITE}{hide}}}{word}")
                text = "".join(parts)
            out.append(f"Dialogue: 0,{ts(t0)},{ts(t1)},C,,0,0,0,,{fx}{text}")
    return out


def measure(texts, w, h, font, fonts_dir):
    """Width in pixels of each text drawn at size 100 (outline included), on a
    canvas wide enough that nothing is cut off."""
    import numpy as np

    cw, rows = w * 4, len(texts)
    size = 100
    ch = (size * 2) * rows
    with tempfile.TemporaryDirectory() as tmp:
        ass = pathlib.Path(tmp, "m.ass")
        body = header(cw, ch, font, size, "middle", WHITE, WHITE)
        for k, t in enumerate(texts):
            body += f"Dialogue: 0,0:00:00.00,0:00:01.00,C,,0,0,0,,{{\\an5\\pos({cw // 2},{size * (2 * k + 1)})}}{esc(t)}\n"
        ass.write_text(body, encoding="utf-8")
        fonts = f":fontsdir={fonts_dir}" if fonts_dir else ""
        raw = subprocess.run(
            ["ffmpeg", "-hide_banner", "-loglevel", "error", "-f", "lavfi"]
            + ["-i", f"color=black:s={cw}x{ch}", "-vf", f"ass={ass}{fonts}"]
            + ["-frames:v", "1", "-pix_fmt", "gray", "-f", "rawvideo", "-"],
            check=True,
            capture_output=True,
        ).stdout
    img = np.frombuffer(raw, np.uint8).reshape(ch, cw)
    widths = []
    for k in range(rows):
        band = img[size * 2 * k : size * 2 * (k + 1)]
        xs = (band > 40).any(axis=0).nonzero()[0]
        widths.append(int(xs[-1] - xs[0] + 1) if len(xs) else 0)
    return widths


def font_size(lines, w, h, s, font, fonts_dir):
    """As big as reads well on a phone, small enough that the longest lines fit
    in 90% of the width."""
    short = min(w, h)
    cap = short * (0.17 if s["style"] == "word" else 0.12 if h > w else 0.085)
    cap *= s["size"]
    texts = sorted(
        {"".join(x.text for x in ln).strip() for ln in lines}, key=vis, reverse=True
    )[:4]
    if s["style"] == "word":
        texts = sorted(
            {x.text.strip() for ln in lines for x in ln}, key=vis, reverse=True
        )[:4]
    widest = max(measure(texts, w, h, font, fonts_dir) or [0])
    if widest:
        cap = min(cap, 100 * 0.9 * w / widest)
    return max(12, int(cap))


# ---------------------------------------------------------------- job


def edited_subs(f):
    for ext in (".srt", ".vtt"):
        p = f.with_suffix(ext)
        if p.is_file():
            return p
    return None


def burn(f, ass, dest, fonts_dir):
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
    fonts = f":fontsdir={fonts_dir}" if fonts_dir else ""
    cmd = ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-i", str(f)]
    cmd += ["-vf", f"ass={ass}{fonts},format=yuv420p", "-map", "0:v:0", "-map", "0:a?"]
    cmd += venc + ["-c:a", "copy", "-movflags", "+faststart", str(dest)]
    subprocess.run(cmd, check=True)


def captions(src, out):
    from prod_thumb import brand

    s = settings()
    files = inputs(src, VIDEO)
    kit, _logo, bdir = brand()
    font = kit["FONT_NAME"]
    hl = s["color"] or (
        kit["COLOR"] if kit["COLOR"].upper() != "#FFFFFF" else "#FFD400"
    )
    hl = ass_colour(hl)
    lang = os.environ.get("SUB_LANG", "th")
    model = None
    for f in files:
        info = video_info(f)
        if info is None:
            print(f"{f.name}: no picture, skipped")
            continue
        w, h = info["w"], info["h"]
        t0 = time.time()
        sf = edited_subs(f)
        if sf:
            cues, errors, warnings = read_subs(sf)
            report_subs(sf, cues, errors, warnings)
            if errors:
                sys.exit(
                    f"fix {sf.name} (or take it out of the project), then run again"
                )
            words, source = subtitle_words(cues), f"text from {sf.name}"
        else:
            if not info["audio"]:
                print(f"{f.name}: no sound and no .srt, skipped")
                continue
            if model is None:
                name = os.environ.get("MODEL", "large-v3")
                model = whisper_model(name)
                print(f"MODEL whisper {name} on cuda", flush=True)
            words, language = whisper_words(model, f, lang)
            source = f"Whisper, language {language}"
        if not words:
            print(f"{f.name}: no words heard, skipped")
            continue
        maxchars = s["maxchars"] or (16 if h > w else 30)
        maxwords = 1 if s["style"] == "word" else s["words"]
        lines = lines_of(words, maxchars, maxwords)
        spans = timed(lines)
        base = pathlib.Path(out, f.stem)
        write_subs(
            [
                (a, b, "".join(x.text for x in ln).strip())
                for ln, (a, b) in zip(lines, spans)
            ],
            base,
        )
        size = font_size(lines, w, h, s, font, bdir)
        with tempfile.TemporaryDirectory() as tmp:
            ass = pathlib.Path(tmp, "c.ass")  # libass filter paths: keep them plain
            pos = s["pos"]
            if s["style"] == "word" and "POS" not in os.environ:
                pos = "middle"
            body = header(w, h, font, size, pos)
            ass.write_text(
                body + "\n".join(events(lines, spans, s["style"], hl)) + "\n",
                encoding="utf-8",
            )
            dest = pathlib.Path(out, f"{f.stem}_captions.mp4")
            burn(f, ass, dest, bdir)
        note = level_video(dest, s["lufs"])
        print(
            f"{f.name}: {len(lines)} lines, {len(words)} words ({source}), "
            f"{s['style']}, size {size}px, in {time.time() - t0:.0f}s -> {f.stem}_captions.mp4{note}",
            flush=True,
        )
