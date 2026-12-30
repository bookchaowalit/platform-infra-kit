"""prod-ai assemble: join a project's clips into one video, with the brand's
intro and outro, a name caption (lower third) and soft transitions.

  prod-ai assemble <input> <out>

The videos (and pictures) in the project are joined in name order, or in the
order of order.txt when the project has one: one file name per line, and after
it, if wanted, the lower third to show on that clip, | between its two lines:

  talk.mp4 | Book Chaowalit | ผู้ก่อตั้ง
  broll.mp4
  logo-card.png

Intro and outro: files named intro.* and outro.* in the project, else intro.mp4
and outro.mp4 in the brand kit, else a short card with the brand logo (and
TITLE on the intro) when the kit has a logo. Every clip is fitted to one size
and frame rate; the sound is joined with the picture and evened out to -14 LUFS.

Output: <project>_edit.mp4, chapters.txt (YouTube chapters: the start of every
clip, named after its file; edit the names before posting) and edit.txt (each
piece, where it starts and how long it is).

Settings (prod ai assemble <project> KEY=VALUE):
  ASPECT=auto    16:9, 9:16, 1:1 or 4:5 (auto: the shape of the first video)
  RES=1080       short side in pixels: 720, 1080, 1440 or 2160
  FPS=           frame rate (default: the first video's, at most 60)
  FIT=blur       a clip of another shape: blur (whole picture on a blurred
                 copy of itself), crop (fill, cut the edges) or pad (black bars)
  XFADE=0.3      seconds of cross-fade between clips (0: straight cuts)
  TRANSITION=fade   fade, fadeblack, fadewhite, slideleft, slideright, wipeleft,
                 wiperight, smoothleft, circleopen, dissolve (ffmpeg xfade)
  INTRO=auto     auto or 0 (no intro); OUTRO=auto likewise
  TITLE='text'   title under the logo on the intro card; | starts a new line
  CARD=2.5       seconds of a logo card
  STILL=4        seconds a picture stays on screen
  NAME='a|b'     lower third on the first clip (order.txt sets it per clip)
  LOWER_AT=1     second of the clip the lower third comes in; LOWER_FOR=4
  LUFS=-14       loudness of the result (off: leave it)
  BRAND=<name>   brand kit (logo, font, colour), as prod social
"""

import json
import os
import pathlib
import subprocess
import sys
import tempfile
import time
import unicodedata
from fractions import Fraction

from prod_ai import (
    IMAGE,
    VIDEO,
    clean_audio,
    env_int,
    env_lufs,
    measure,
    nvenc_ok,
    video_info,
)
from prod_gen import env_float

SHAPES = {"16:9": (16, 9), "9:16": (9, 16), "1:1": (1, 1), "4:5": (4, 5)}
TRANSITIONS = (
    "fade",
    "fadeblack",
    "fadewhite",
    "slideleft",
    "slideright",
    "wipeleft",
    "wiperight",
    "smoothleft",
    "circleopen",
    "dissolve",
)
AUDIO_FMT = "aresample=48000,aformat=sample_fmts=fltp:channel_layouts=stereo"


from prod_timeline import safely  # noqa: E402


def settings():
    aspect = os.environ.get("ASPECT", "auto")
    if aspect != "auto" and aspect not in SHAPES:
        sys.exit(f"ASPECT must be auto or one of {', '.join(SHAPES)}: {aspect}")
    fit = os.environ.get("FIT", "blur")
    if fit not in ("blur", "crop", "pad"):
        sys.exit(f"FIT must be blur, crop or pad: {fit}")
    trans = os.environ.get("TRANSITION", "fade")
    if trans not in TRANSITIONS:
        sys.exit(f"TRANSITION must be one of {', '.join(TRANSITIONS)}: {trans}")
    intro, outro = os.environ.get("INTRO", "auto"), os.environ.get("OUTRO", "auto")
    for k, v in (("INTRO", intro), ("OUTRO", outro)):
        if v not in ("auto", "0"):
            sys.exit(f"{k} must be auto or 0: {v}")
    fps = os.environ.get("FPS")
    if fps:
        try:
            fps = Fraction(fps).limit_denominator(1001)
        except (ValueError, ZeroDivisionError):
            sys.exit(f"FPS must be a number: {fps}")
        if not 10 <= fps <= 60:
            sys.exit(f"FPS must be between 10 and 60: {fps}")
    return {
        "aspect": aspect,
        "res": env_int("RES", 1080, {720, 1080, 1440, 2160}),
        "fps": fps or None,
        "fit": fit,
        "xfade": env_float("XFADE", 0.3, 0, 2),
        "trans": trans,
        "intro": intro == "auto",
        "outro": outro == "auto",
        "title": os.environ.get("TITLE", ""),
        "card": env_float("CARD", 2.5, 1, 10),
        "still": env_float("STILL", 4, 1, 30),
        "name": os.environ.get("NAME", ""),
        "lower_at": env_float("LOWER_AT", 1, 0, 600),
        "lower_for": env_float("LOWER_FOR", 4, 1, 30),
        "lufs": env_lufs(),
    }


# ---------------------------------------------------------------- the pieces


def pieces(src, s):
    """[(path, lower third text)] in order, and the intro and outro files."""
    src = pathlib.Path(src)
    kinds = VIDEO | IMAGE
    files = {
        p.name: p
        for p in sorted(src.iterdir())
        if p.is_file()
        and p.suffix.lower() in kinds
        and not p.name.startswith((".", "_"))
    }
    ends = {
        stem: next(
            (p for n, p in files.items() if pathlib.Path(n).stem.lower() == stem), None
        )
        for stem in ("intro", "outro")
    }
    order = src / "order.txt"
    out = []
    if order.is_file():
        for n, line in enumerate(order.read_text(encoding="utf-8").splitlines(), 1):
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            name, _, lower = (x.strip() for x in line.partition("|"))
            if name not in files:
                sys.exit(f"order.txt line {n}: no file {name} in the project")
            out.append((files[name], lower))
    else:
        out = [(p, "") for n, p in files.items() if p not in ends.values()]
    if not out:
        sys.exit(f"no videos or pictures in {src}")
    if s["name"] and not out[0][1]:
        out[0] = (out[0][0], s["name"])
    return out, ends


def frame_size(first, s):
    """Width and height of the result, both even."""
    if s["aspect"] != "auto":
        a, b = SHAPES[s["aspect"]]
    elif first and first["w"] and first["h"]:
        r = first["w"] / first["h"]
        a, b = min(SHAPES.values(), key=lambda ab: abs(ab[0] / ab[1] - r))
    else:
        a, b = SHAPES["16:9"]
    short = s["res"]
    w, h = (short * a / b, short) if a >= b else (short, short * b / a)
    return round(w / 2) * 2, round(h / 2) * 2


def frame_rate(first, s):
    if s["fps"]:
        return s["fps"]
    fps = first["fps"] if first and first["fps"] else Fraction(30)
    return min(fps.limit_denominator(1001), Fraction(60))


# ---------------------------------------------------------------- drawing


def ass_colour(hex_rgb, alpha="00"):
    return f"&H{alpha}{hex_rgb[5:7]}{hex_rgb[3:5]}{hex_rgb[1:3]}".upper()


def ts(t):
    cs = round(max(t, 0) * 100)
    h, cs = divmod(cs, 360000)
    m, cs = divmod(cs, 6000)
    sec, cs = divmod(cs, 100)
    return f"{h}:{m:02}:{sec:02}.{cs:02}"


def esc(text):
    return text.replace("\\", "").replace("{", "(").replace("}", ")")


def ass_head(w, h, styles):
    return (
        "[Script Info]\nScriptType: v4.00+\n"
        f"PlayResX: {w}\nPlayResY: {h}\nWrapStyle: 2\nScaledBorderAndShadow: yes\n\n"
        "[V4+ Styles]\nFormat: Name, Fontname, Fontsize, PrimaryColour, "
        "SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, "
        "StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, "
        "Alignment, MarginL, MarginR, MarginV, Encoding\n"
        + "".join(styles)
        + "\n[Events]\nFormat: Layer, Start, End, Style, Name, MarginL, MarginR, "
        "MarginV, Effect, Text\n"
    )


def style(name, font, size, colour, bold, border, outline, back="&H00000000"):
    return (
        f"Style: {name},{font},{size},{colour},{colour},&H00000000,{back},"
        f"{1 if bold else 0},0,0,0,100,100,0,0,{border},{outline},0,7,0,0,0,1\n"
    )


def lower_third(w, h, text, at, length, font, accent, fonts_dir):
    """ASS for a name caption in the lower left: a dark box with a coloured bar
    at its left, the name, and a second line under it in the accent colour,
    sliding in and fading out. The box is drawn to the measured text width
    (libass's own boxes break up around Thai vowel and tone marks)."""
    from prod_captions import measure

    first, _, second = (x.strip() for x in text.partition("|"))
    short = min(w, h)
    big, small = round(short * 0.05), round(short * 0.04)
    pad = round(big * 0.35)
    x = round(w * 0.06)
    # a tall video's bottom fifth sits under the app's buttons and caption
    bottom = h * (0.74 if h > w else 0.86)
    block = big + 2 * pad + (small + pad if second else 0)
    top = round(bottom - block)
    y1 = top + pad
    y2 = y1 + big + pad
    wide = measure([first, second or first], w, h, font, fonts_dir)
    tw = max(wide[0] * big / 100, (wide[1] * small / 100) if second else 0)
    box_w = round(tw + 2 * pad)
    bar_w = max(6, round(short * 0.008))
    styles = [
        style("N", font, big, "&H00FFFFFF", True, 1, 0),
        style("R", font, small, ass_colour(accent), True, 1, 0),
        style("D", font, 10, "&H00000000", False, 1, 0),
    ]
    a, b = ts(at), ts(at + length)

    def fx(x0, y0):
        return f"\\fad(300,300)\\move({x0 - 60},{y0},{x0},{y0},0,300)"

    bar_c = f"&H{accent[5:7]}{accent[3:5]}{accent[1:3]}&".upper()
    box_w += bar_w

    def rect(layer, extra, rw):
        return (
            f"Dialogue: {layer},{a},{b},D,,0,0,0,,{{{fx(x, top)}{extra}\\p1}}"
            f"m 0 0 l {rw} 0 {rw} {block} 0 {block}{{\\p0}}"
        )

    ev = [
        rect(0, "\\1a&H50&", box_w),
        rect(1, f"\\1c{bar_c}", bar_w),
        f"Dialogue: 2,{a},{b},N,,0,0,0,,{{{fx(x + pad + bar_w, y1)}}}{esc(first)}",
    ]
    if second:
        ev.append(
            f"Dialogue: 2,{a},{b},R,,0,0,0,,{{{fx(x + pad + bar_w, y2)}}}{esc(second)}"
        )
    return ass_head(w, h, styles) + "\n".join(ev) + "\n"


def title_card(w, h, text, length, font, y, alone=False):
    """The title under the logo (top at y), or alone in the middle of the card:
    then as big as fits, about 0.55 em a character over 88 % of the width, at
    most 10 % of the short side."""
    short = min(w, h)
    parts = [x.strip() for x in text.split("|")]
    size = round(short * 0.06)
    if alone:
        # Thai vowel and tone marks sit above or below a letter: not counted
        longest = max(
            1, max(sum(unicodedata.category(c) != "Mn" for c in x) for x in parts)
        )
        size = max(size, round(min(short * 0.10, w * 0.88 / (longest * 0.55))))
    styles = [style("T", font, size, "&H00FFFFFF", True, 1, max(2, size // 14))]
    lines = "\\N".join(esc(x) for x in parts)
    pos = f"\\an5\\pos({w // 2},{h // 2})" if alone else f"\\an8\\pos({w // 2},{y})"
    ev = f"Dialogue: 0,{ts(0.2)},{ts(length - 0.2)},T,,0,0,0,,{{{pos}\\fad(400,300)}}{lines}"
    return ass_head(w, h, styles) + ev + "\n"


# ---------------------------------------------------------------- rendering


def venc(nvenc, final=False):
    if nvenc:
        return [
            "-c:v",
            "h264_nvenc",
            "-preset",
            "p5",
            "-rc",
            "vbr",
            "-cq",
            "19" if final else "16",
            "-b:v",
            "0",
            "-pix_fmt",  # xfade may hand on yuv444p, which many players refuse
            "yuv420p",
        ]
    return [
        "-c:v",
        "libx264",
        "-preset",
        "medium" if final else "fast",
        "-crf",
        "18" if final else "15",
        "-pix_fmt",
        "yuv420p",
    ]


def fit_chain(w, h, fit):
    if fit == "crop":
        return f"scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h}"
    if fit == "pad":
        return (
            f"scale={w}:{h}:force_original_aspect_ratio=decrease,"
            f"pad={w}:{h}:(ow-iw)/2:(oh-ih)/2:black"
        )
    return (
        f"split[fa][fb];[fa]scale={w}:{h}:force_original_aspect_ratio=increase,"
        f"crop={w}:{h},boxblur=24:2[bg];[fb]scale={w}:{h}:"
        "force_original_aspect_ratio=decrease[fg];[bg][fg]overlay=(W-w)/2:(H-h)/2"
    )


def run(cmd):
    subprocess.run(
        ["ffmpeg", "-hide_banner", "-nostdin", "-loglevel", "error", "-y", *cmd],
        check=True,
    )


def length_of(path):
    data = json.loads(
        subprocess.run(
            [
                "ffprobe",
                "-v",
                "error",
                "-select_streams",
                "v:0",
                "-show_entries",
                "stream=duration",
                "-of",
                "json",
                str(path),
            ],
            check=True,
            capture_output=True,
            text=True,
        ).stdout
    )
    return float(data["streams"][0]["duration"])


def normalise(f, dest, w, h, fps, s, nv, lower, fonts):
    """One piece at the common size, rate and sound format."""
    is_img = f.suffix.lower() in IMAGE
    info = None if is_img else video_info(f)
    rate = f"{fps.numerator}/{fps.denominator}"
    cmd = (
        ["-loop", "1", "-framerate", rate, "-t", str(s["still"])] if is_img else []
    ) + ["-i", str(f)]
    audio = bool(info and info["audio"])
    if not audio:
        cmd += ["-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo"]
    chain = f"[0:v]{fit_chain(w, h, s['fit'])},fps={rate},setsar=1,format=yuv420p"
    if lower:
        chain += f",ass={lower}{fonts}"
    chain += "[v];" + (
        f"[0:a:0]{AUDIO_FMT},apad[a]" if audio else f"[1:a]{AUDIO_FMT}[a]"
    )
    cmd += ["-filter_complex", chain, "-map", "[v]", "-map", "[a]", *venc(nv)]
    cmd += ["-c:a", "pcm_s16le", "-shortest", str(dest)]
    run(cmd)


def card(dest, w, h, fps, length, logo, title, font, fonts, nv, tmp):
    """A logo card: the logo in the middle of black, the title under it."""
    rate = f"{fps.numerator}/{fps.denominator}"
    short = min(w, h)
    cmd = ["-f", "lavfi", "-i", f"color=black:s={w}x{h}:r={rate}:d={length}"]
    cmd += ["-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo"]
    chain, bg = "[0:v]null[bg0];", "[bg0]"
    logo_y = f"(H-h)/2-{round(h * 0.06)}" if title else "(H-h)/2"
    if logo:
        cmd += ["-loop", "1", "-t", str(length), "-i", str(logo)]
        lw = round(short * 0.36)
        chain += (
            f"[2:v]scale={lw}:{lw}:force_original_aspect_ratio=decrease,format=rgba,"
            f"fade=t=in:st=0.1:d=0.5:alpha=1[lg];{bg}[lg]overlay=(W-w)/2:{logo_y}:shortest=1[bg1];"
        )
        bg = "[bg1]"
    if title:
        ass = pathlib.Path(tmp, f"{dest.stem}.ass")
        ty = round(h / 2 + short * 0.18) if logo else round(h / 2 - short * 0.04)
        ass.write_text(
            title_card(w, h, title, length, font, ty, alone=not logo), encoding="utf-8"
        )
        chain += f"{bg}ass={ass}{fonts}[bg2];"
        bg = "[bg2]"
    chain += (
        f"{bg}fade=t=in:d=0.3,fade=t=out:st={length - 0.4}:d=0.4,setsar=1,"
        f"format=yuv420p[v];[1:a]{AUDIO_FMT}[a]"
    )
    cmd += ["-filter_complex", chain, "-map", "[v]", "-map", "[a]", "-t", str(length)]
    run(cmd + venc(nv) + ["-c:a", "pcm_s16le", str(dest)])


def join(parts, lengths, dest, s, nv):
    """All parts in one video: cross-faded, or straight cuts when XFADE=0.
    Returns where each part starts in the result."""
    x = s["xfade"]
    if x and min(lengths) <= x + 0.1:
        x = 0
        print("a clip is shorter than the cross-fade: straight cuts instead")
    cmd = []
    for p in parts:
        cmd += ["-i", str(p)]
    n = len(parts)
    starts, total = [], 0.0
    for d in lengths:
        starts.append(max(0.0, total - (x if starts else 0)))
        total = starts[-1] + d
    if n == 1:
        chain = "[0:v]null[v];[0:a]anull[a]"
    elif not x:
        chain = (
            "".join(f"[{i}:v][{i}:a]" for i in range(n)) + f"concat=n={n}:v=1:a=1[v][a]"
        )
    else:
        chain, v, a = "", "[0:v]", "[0:a]"
        for i in range(1, n):
            vo, ao = ("[v]", "[a]") if i == n - 1 else (f"[v{i}]", f"[a{i}]")
            chain += (
                f"{v}[{i}:v]xfade=transition={s['trans']}:duration={x}:"
                f"offset={starts[i]:.3f}{vo};{a}[{i}:a]acrossfade=d={x}{ao};"
            )
            v, a = vo, ao
        chain = chain.rstrip(";")
    cmd += [
        "-filter_complex",
        chain,
        "-map",
        "[v]",
        "-map",
        "[a]",
        *venc(nv, final=True),
    ]
    cmd += ["-c:a", "pcm_s16le", str(dest)]
    run(cmd)
    return starts, total


def mmss(t):
    t = int(t)
    return (
        f"{t // 3600}:{t // 60 % 60:02}:{t % 60:02}"
        if t >= 3600
        else f"{t // 60}:{t % 60:02}"
    )


def youtube_chapters(chapters, total):
    """YouTube's rules: the first chapter at 0:00 and every chapter at least
    10 s long. A clip that starts less than 10 s after the last chapter kept
    joins it; so does a last chapter that would be shorter than 10 s."""
    kept = []
    for t, name in chapters:
        if not kept:
            kept.append((0.0, name))
        elif t - kept[-1][0] >= 10:
            kept.append((t, name))
    if len(kept) > 1 and total - kept[-1][0] < 10:
        kept.pop()
    return kept


def edit_timeline(proj, srcs, lengths, names, w, h, fps, s, bdir, tmp, out):
    """The edit as a timeline: every piece whole on V1 (the original files;
    logo cards as made), each lower third as a transparent clip on V2 so its
    text can be changed, a chapter marker at every clip. Cuts, no cross-fades."""
    from prod_timeline import Timeline, alpha_overlay

    conform = "fill" if s["fit"] == "crop" else "fit"
    tl = Timeline(f"{proj}_edit", fps, w, h, out, conform)
    for i, ((f, ass), ln, (kind, name)) in enumerate(zip(srcs, lengths, names)):
        c = tl.clip(f, 0, ln, made=pathlib.Path(tmp) in pathlib.Path(f).parents)
        if c is None:
            continue
        at = Fraction(c.at) / tl.fps
        if kind == "clip":
            tl.marker(
                at,
                pathlib.Path(name).stem.replace("_", " ").replace("-", " "),
                chapter=True,
            )
        if ass is not None:
            span = min(ln, s["lower_at"] + s["lower_for"] + 0.5)
            lt = pathlib.Path(tmp, f"lower_third_{i:02}.mov")
            alpha_overlay(ass, lt, w, h, fps, span, bdir)
            tl.clip(lt, 0, span, at=at, track="V2", kind="video", made=True)
    return tl.write()


def assemble(src, out):
    from prod_thumb import brand

    s = settings()
    t0 = time.time()
    order, ends = pieces(src, s)
    kit, logo, bdir = brand()
    font = kit["FONT_NAME"]
    accent = kit["COLOR"] if kit["COLOR"].upper() != "#FFFFFF" else "#FFD400"
    fonts = f":fontsdir={bdir}" if bdir else ""
    first = next((video_info(p) for p, _ in order if p.suffix.lower() in VIDEO), None)
    w, h = frame_size(first, s)
    fps = frame_rate(first, s)
    nv = nvenc_ok()
    print(
        f"settings: {len(order)} pieces, {w}x{h} at {float(fps):.3g} fps, "
        f"fit {s['fit']}, {s['trans']} {s['xfade']}s",
        flush=True,
    )
    proj = pathlib.Path(src).name
    with tempfile.TemporaryDirectory() as tmp:
        parts, names, srcs = [], [], []

        def add_end(kind, wanted, title):
            if not wanted:
                return
            f = ends[kind]
            if f is None and bdir and (pathlib.Path(bdir) / f"{kind}.mp4").is_file():
                f = pathlib.Path(bdir) / f"{kind}.mp4"
            dest = pathlib.Path(tmp, f"{len(parts):03}_{kind}.mov")
            if f is not None:
                normalise(f, dest, w, h, fps, s, nv, None, fonts)
                names.append((kind, f.name))
                srcs.append((f, None))
            elif logo or title:
                card(dest, w, h, fps, s["card"], logo, title, font, fonts, nv, tmp)
                names.append((kind, "logo card" if logo else "title card"))
                srcs.append((dest, None))
            else:
                return
            parts.append(dest)

        add_end("intro", s["intro"], s["title"])
        for f, lower in order:
            dest = pathlib.Path(tmp, f"{len(parts):03}.mov")
            ass = None
            if lower:
                ass = pathlib.Path(tmp, f"{len(parts):03}.ass")
                ass.write_text(
                    lower_third(
                        w, h, lower, s["lower_at"], s["lower_for"], font, accent, bdir
                    ),
                    encoding="utf-8",
                )
            normalise(f, dest, w, h, fps, s, nv, ass, fonts)
            parts.append(dest)
            names.append(("clip", f.name))
            srcs.append((f, ass))
            print(
                f"  {f.name}" + (f"  (lower third: {lower})" if lower else ""),
                flush=True,
            )
        add_end("outro", s["outro"], "")
        lengths = [length_of(p) for p in parts]
        safely(edit_timeline, proj, srcs, lengths, names, w, h, fps, s, bdir, tmp, out)
        joined = pathlib.Path(tmp, "joined.mov")
        starts, total = join(parts, lengths, joined, s, nv)
        dest = pathlib.Path(out, f"{proj}_edit.mp4")
        if s["lufs"] is not None and measure(joined, None) is not None:
            note = clean_audio(joined, dest, None, s["lufs"])
        else:  # silent, or LUFS=off: the sound as it is
            run(
                [
                    "-i",
                    str(joined),
                    "-c:v",
                    "copy",
                    "-c:a",
                    "aac",
                    "-b:a",
                    "192k",
                    "-movflags",
                    "+faststart",
                    str(dest),
                ]
            )
            note = ""
    rows = [f"{proj}_edit.mp4: {total:.1f}s, {w}x{h}, {float(fps):.3g} fps{note}", ""]
    chapters = []
    for (kind, name), st, ln in zip(names, starts, lengths):
        rows.append(f"{mmss(st):>8}  {ln:6.1f}s  {kind:5}  {name}")
        if kind == "clip":
            chapters.append(
                (st, pathlib.Path(name).stem.replace("_", " ").replace("-", " "))
            )
    chapters = youtube_chapters(chapters, total)
    pathlib.Path(out, "edit.txt").write_text("\n".join(rows) + "\n", encoding="utf-8")
    pathlib.Path(out, "chapters.txt").write_text(
        "".join(f"{mmss(t)} {name}\n" for t, name in chapters), encoding="utf-8"
    )
    if len(chapters) < 3:
        print(
            "chapters.txt: fewer than 3 chapters of 10 s or more; "
            "YouTube shows chapters only from 3",
            flush=True,
        )
    print(
        f"done: {proj}_edit.mp4, {len(parts)} pieces, {total:.1f}s{note} "
        f"in {time.time() - t0:.0f}s; edit.txt, chapters.txt",
        flush=True,
    )
