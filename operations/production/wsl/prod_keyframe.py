"""prod-ai animation from keyframes, free on the CPU (Pillow and ffmpeg):

  keyframe     layers (pictures, text, shapes) moved by a keyframes.txt you write
  logomotion   a logo animation (intro or outro) in one of several styles
  lottie       the same animations as Lottie JSON for websites and apps
  kinetictext  words that pop, slide or stack in time, for reels and lyric videos
  explainer    an explainer video from scenes: a heading, a picture, points, a voice

Every tool writes an MP4 on a background, a transparent ProRes 4444 .mov for Final Cut Pro
and a check sheet; keyframe, logomotion and lottie also write a Lottie .json with a preview page.

keyframes.txt:
    size 1080x1920  fps 30  length 4  bg #101010     (bg: a colour or a picture in the project)
    layer logo = logo.png
    layer t1 = text "สวัสดี" size=120 color=#ffffff bold
    layer box = rect 600x120 color=#ff5a36 radius=60
    0    logo x=50% y=45% scale=0 opacity=0
    0.6  logo scale=1.1 opacity=1 ease=back
    0.9  logo scale=1
    1.0  t1 y=72% opacity=0
    1.5  t1 y=68% opacity=1 ease=out
A time line sets a layer's x, y (pixels or % of the frame), scale, rot (degrees), opacity
(0-1) and reveal (0-1, the part shown from the left); what a line leaves out keeps its value.
ease (on the line it arrives at): linear, in, out, inout, back (overshoots), bounce.
"""

import base64
import io
import itertools
import json
import os
import pathlib
import re
import shlex
import subprocess
import sys
import tempfile
import time

from prod_ai import AUDIO, IMAGE

PROPS = ("x", "y", "scale", "rot", "opacity", "reveal")
DEFAULTS = {
    "x": 50.0,
    "y": 50.0,
    "scale": 1.0,
    "rot": 0.0,
    "opacity": 1.0,
    "reveal": 1.0,
}
EASES = ("linear", "in", "out", "inout", "back", "bounce")


def fail(msg):
    sys.exit(msg)


def ease(kind, p):
    p = min(1.0, max(0.0, p))
    if kind == "in":
        return p**3
    if kind == "out":
        return 1 - (1 - p) ** 3
    if kind == "inout":
        return 4 * p**3 if p < 0.5 else 1 - (-2 * p + 2) ** 3 / 2
    if kind == "back":
        c1 = 1.70158
        c3 = c1 + 1
        return 1 + c3 * (p - 1) ** 3 + c1 * (p - 1) ** 2
    if kind == "bounce":
        n, d = 7.5625, 2.75
        if p < 1 / d:
            return n * p * p
        if p < 2 / d:
            p -= 1.5 / d
            return n * p * p + 0.75
        if p < 2.5 / d:
            p -= 2.25 / d
            return n * p * p + 0.9375
        p -= 2.625 / d
        return n * p * p + 0.984375
    return p


# ---------- the script ----------


def colour(raw, where):
    if not re.fullmatch(r"#[0-9A-Fa-f]{6}", raw):
        raise ValueError(f"{where}: a colour is #RRGGBB: {raw}")
    return tuple(int(raw[i : i + 2], 16) for i in (1, 3, 5))


def parse(text):
    """{size, fps, length, bg, layers: {name: spec}, order: [names], keys: {name: [(t, {prop: (value, unit)}, ease)]}}."""
    doc = {
        "size": (1080, 1920),
        "fps": 30,
        "length": None,
        "bg": "#101010",
        "layers": {},
        "order": [],
        "keys": {},
    }
    for n, raw in enumerate(text.splitlines(), 1):
        line = raw.strip()
        where = f"line {n}"
        if not line or line.startswith("#"):
            continue
        try:
            words = shlex.split(line)
        except ValueError:
            raise ValueError(f"{where}: a quote is not closed: {line}") from None
        head = words[0].lower()
        if head in ("size", "fps", "length", "bg"):
            it = iter(words)
            for key in it:
                value = next(it, None)
                if value is None:
                    raise ValueError(f"{where}: {key} needs a value")
                key = key.lower()
                if key == "size":
                    m = re.fullmatch(r"(\d+)x(\d+)", value)
                    if not m or not all(64 <= int(v) <= 4096 for v in m.groups()):
                        raise ValueError(f"{where}: size is WxH, 64-4096 each: {value}")
                    doc["size"] = (int(m.group(1)) // 2 * 2, int(m.group(2)) // 2 * 2)
                elif key == "fps":
                    if not value.isdigit() or not 6 <= int(value) <= 60:
                        raise ValueError(f"{where}: fps is 6-60: {value}")
                    doc["fps"] = int(value)
                elif key == "length":
                    try:
                        doc["length"] = float(value)
                    except ValueError:
                        raise ValueError(
                            f"{where}: length is seconds: {value}"
                        ) from None
                    if not 0.2 <= doc["length"] <= 600:
                        raise ValueError(f"{where}: length is 0.2-600 seconds")
                elif key == "bg":
                    doc["bg"] = value
                else:
                    raise ValueError(f"{where}: {key} is not size, fps, length or bg")
            continue
        if head == "layer":
            if len(words) < 4 or words[2] != "=":
                raise ValueError(
                    f'{where}: layer NAME = picture.png | text ".." | rect WxH ...'
                )
            name, kind = words[1], words[3]
            if name in doc["layers"]:
                raise ValueError(f"{where}: layer {name} is named twice")
            opts = {}
            rest = words[4:]
            if kind.lower() == "text":
                if not rest:
                    raise ValueError(f"{where}: text needs its words in quotes")
                spec = {"kind": "text", "text": rest[0]}
                rest = rest[1:]
            elif kind.lower() == "rect":
                m = re.fullmatch(r"(\d+)x(\d+)", rest[0] if rest else "")
                if not m:
                    raise ValueError(f"{where}: rect needs WxH")
                spec = {"kind": "rect", "w": int(m.group(1)), "h": int(m.group(2))}
                rest = rest[1:]
            else:
                spec = {"kind": "image", "file": kind}
            for opt in rest:
                k, eq, v = opt.partition("=")
                opts[k.lower()] = v if eq else "1"
            spec["size"] = float(opts.get("size", 96))
            spec["color"] = colour(opts.get("color", "#ffffff"), where)
            spec["bold"] = opts.get("bold") == "1"
            spec["radius"] = float(opts.get("radius", 0))
            spec["width"] = float(opts.get("width", 0))
            doc["layers"][name] = spec
            doc["order"].append(name)
            doc["keys"][name] = []
            continue
        try:
            t = float(words[0].rstrip("s"))
        except ValueError:
            raise ValueError(
                f"{where}: start with size/fps/length/bg, layer, or a time in seconds"
            ) from None
        if len(words) < 2 or words[1] not in doc["layers"]:
            raise ValueError(
                f"{where}: no layer named {words[1] if len(words) > 1 else '(none)'} (define it with layer ...)"
            )
        props, how = {}, "linear"
        for w in words[2:]:
            k, eq, v = w.partition("=")
            k = k.lower()
            if not eq:
                raise ValueError(f"{where}: {w} is not prop=value")
            if k == "ease":
                if v not in EASES:
                    raise ValueError(f"{where}: ease is one of {', '.join(EASES)}")
                how = v
                continue
            if k not in PROPS:
                raise ValueError(f"{where}: {k} is not one of {', '.join(PROPS)}")
            unit = "%" if v.endswith("%") else ""
            try:
                props[k] = (float(v.rstrip("%")), unit)
            except ValueError:
                raise ValueError(f"{where}: {k} must be a number: {v}") from None
        doc["keys"][words[1]].append((t, props, how))
    if not doc["order"]:
        raise ValueError("no layers")
    last = max((k[0] for ks in doc["keys"].values() for k in ks), default=1.0)
    doc["length"] = doc["length"] or max(1.0, last + 0.5)
    for ks in doc["keys"].values():
        ks.sort(key=lambda k: k[0])
    return doc


def tracks(doc):
    """{layer: {prop: [(t, value in pixels or plain, ease)]}}: every key with held values filled in."""
    W, H = doc["size"]
    out = {}
    for name in doc["order"]:
        cur = dict(DEFAULTS)
        cur["x"], cur["y"] = W / 2, H / 2
        per = {p: [] for p in PROPS}
        keys = doc["keys"][name] or [(0.0, {}, "linear")]
        for t, props, how in keys:
            for p, (v, unit) in props.items():
                if unit == "%":
                    v = v / 100 * (W if p == "x" else H if p == "y" else 1)
                cur[p] = v
            for p in PROPS:
                per[p].append((t, cur[p], how))
        out[name] = per
    return out


def value_at(track, t):
    if t <= track[0][0]:
        return track[0][1]
    for (t0, v0, _e0), (t1, v1, e1) in itertools.pairwise(track):
        if t <= t1:
            if t1 == t0:
                return v1
            return v0 + (v1 - v0) * ease(e1, (t - t0) / (t1 - t0))
    return track[-1][1]


# ---------- drawing ----------


def sprite(spec, project, fonts):
    """The layer's picture as RGBA, at scale 1."""
    from PIL import Image, ImageDraw

    if spec["kind"] == "image":
        p = project / spec["file"]
        if not p.is_file() or p.suffix.lower() not in IMAGE:
            fail(f"keyframe: {spec['file']} is not a picture in the project")
        with Image.open(p) as im:
            return im.convert("RGBA")
    if spec["kind"] == "rect":
        im = Image.new("RGBA", (spec["w"], spec["h"]), (0, 0, 0, 0))
        ImageDraw.Draw(im).rounded_rectangle(
            (0, 0, spec["w"] - 1, spec["h"] - 1),
            spec["radius"],
            fill=(*spec["color"], 255),
        )
        return im
    face = fonts.face(spec["size"], spec["bold"])
    lines = (
        fonts.pl.wrap(spec["text"], face, spec["width"])
        if spec["width"]
        else spec["text"].split("|")
    )
    lines = [ln.strip() for ln in lines] or [""]
    top, bottom = face.ink("".join(lines) or "ก")
    gap = face.size * 1.2
    pad = int(face.size * 0.2)
    w = int(max(face.width(ln) for ln in lines)) + 2 * pad
    h = int(gap * (len(lines) - 1) - top + bottom) + 2 * pad
    im = Image.new("RGBA", (max(1, w), max(1, h)), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    for i, ln in enumerate(lines):
        face.draw(
            d, (w - face.width(ln)) / 2, pad - top + i * gap, ln, (*spec["color"], 255)
        )
    return im


def place(frame, img, x, y, scale, rot, opacity, reveal):
    from PIL import Image

    if opacity <= 0.003 or scale <= 0.002 or reveal <= 0.001:
        return
    im = img
    if reveal < 0.999:
        im = im.copy()
        cut = round(im.width * reveal)
        a = im.getchannel("A")
        a.paste(0, (cut, 0, im.width, im.height))
        im.putalpha(a)
    if abs(scale - 1) > 1e-3:
        im = im.resize(
            (max(1, round(im.width * scale)), max(1, round(im.height * scale))),
            Image.BICUBIC,
        )
    if abs(rot) > 0.05:
        im = im.rotate(-rot, expand=True, resample=Image.BICUBIC)
    if opacity < 0.997:
        a = im.getchannel("A").point(lambda v: round(v * opacity))
        im = im.copy()
        im.putalpha(a)
    ox, oy = round(x - im.width / 2), round(y - im.height / 2)
    if (
        ox >= frame.width
        or oy >= frame.height
        or ox + im.width <= 0
        or oy + im.height <= 0
    ):
        return
    frame.alpha_composite(im, (max(0, ox), max(0, oy)), (max(0, -ox), max(0, -oy)))


def frame_props(tr, name, t):
    return {p: value_at(tr[name][p], t) for p in PROPS}


def render(doc, project, out, stem, fonts, audio=None):
    """<stem>.mp4 on the background, <stem>_alpha.mov transparent, <stem>_check.jpg; returns frames."""
    from PIL import Image

    W, H = doc["size"]
    fps = doc["fps"]
    n = max(1, round(doc["length"] * fps))
    sprites = {
        name: sprite(doc["layers"][name], project, fonts) for name in doc["order"]
    }
    tr = tracks(doc)
    alpha = out / f"{stem}_alpha.mov"
    proc = subprocess.Popen(
        ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgba", "-s", f"{W}x{H}",
         "-r", str(fps), "-i", "-", "-c:v", "prores_ks", "-profile:v", "4444", "-pix_fmt", "yuva444p10le",
         "-vendor", "apl0", str(alpha)],
        stdin=subprocess.PIPE,
    )  # fmt: skip
    picks = {round(n * f) for f in (0.15, 0.4, 0.7, 0.99)}
    shots = []
    last_props, last = None, None
    for i in range(n):
        t = i / fps
        props = [(name, frame_props(tr, name, t)) for name in doc["order"]]
        key = [
            (nm, tuple(round(v, 4) for v in p.values())) for nm, p in props
        ]  # fine: a slow zoom still moves
        if key != last_props:
            frame = Image.new("RGBA", (W, H), (0, 0, 0, 0))
            for name, p in props:
                place(
                    frame,
                    sprites[name],
                    p["x"],
                    p["y"],
                    p["scale"],
                    p["rot"],
                    p["opacity"],
                    p["reveal"],
                )
            last, last_props = frame, key
        proc.stdin.write(last.tobytes())
        if i in picks or (i == n - 1 and len(shots) < 4):
            shots.append(last.copy())
    proc.stdin.close()
    if proc.wait() != 0:
        fail("ffmpeg could not write the animation")
    bg = doc["bg"]
    total = n / fps
    if re.fullmatch(r"#[0-9A-Fa-f]{6}", bg):
        bg_in = [
            "-f",
            "lavfi",
            "-i",
            f"color=c=0x{bg[1:]}:s={W}x{H}:r={fps}:d={total:.3f}",
        ]
        fit = "null"
    else:
        p = project / bg
        if not p.is_file() or p.suffix.lower() not in IMAGE:
            fail(f"bg must be #RRGGBB or a picture in the project: {bg}")
        bg_in = [
            "-loop",
            "1",
            "-framerate",
            str(fps),
            "-t",
            f"{total:.3f}",
            "-i",
            str(p),
        ]
        fit = (
            f"scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},setsar=1"
        )
    sound = (
        [
            "-i",
            str(audio),
            "-map",
            "2:a:0",
            "-c:a",
            "aac",
            "-b:a",
            "192k",
            "-af",
            f"afade=t=out:st={max(0, total - 1):.3f}:d=1",
        ]
        if audio
        else []
    )
    run("-hide_banner", *bg_in, "-i", alpha, *sound[:2], "-filter_complex",
        f"[0:v]{fit}[bg];[bg][1:v]overlay=0:0:format=auto,format=yuv420p[v]", "-map", "[v]", *sound[2:],
        "-t", f"{total:.3f}", "-c:v", "libx264", "-crf", "18", "-preset", "medium", "-movflags", "+faststart",
        out / f"{stem}.mp4")  # fmt: skip
    check = Image.new("RGB", (W * len(shots), H), (60, 60, 64))
    for k, s in enumerate(shots):
        tile = Image.new("RGBA", (W, H), (120, 120, 126, 255))
        tile.alpha_composite(s)
        check.paste(tile.convert("RGB"), (k * W, 0))
    check.thumbnail((2400, 1200))
    check.save(out / f"{stem}_check.jpg", quality=88)
    return n


def run(*args):
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", *map(str, args)], check=True)


# ---------- Lottie ----------


def lottie_json(doc, project, fonts, step=1):
    """A Lottie animation: every layer an image (pictures as they are, text and shapes drawn),
    its place, size, turn and opacity keyed every `step` frames. reveal is not carried (Lottie
    would need a mask): such layers show whole."""
    W, H = doc["size"]
    fps = doc["fps"]
    n = max(1, round(doc["length"] * fps))
    tr = tracks(doc)
    assets, layers = [], []
    warn = []
    for idx, name in enumerate(doc["order"]):
        im = sprite(doc["layers"][name], project, fonts)
        buf = io.BytesIO()
        im.save(buf, "PNG", optimize=True)
        aid = f"img_{idx}"
        assets.append(
            {
                "id": aid,
                "w": im.width,
                "h": im.height,
                "u": "",
                "p": "data:image/png;base64,"
                + base64.b64encode(buf.getvalue()).decode(),
                "e": 1,
            }
        )
        frames = sorted(set(range(0, n, step)) | {n - 1})
        rows = [frame_props(tr, name, f / fps) for f in frames]
        if any(r["reveal"] < 0.999 for r in rows):
            warn.append(name)

        def anim(vals, frames=frames):
            if all(v == vals[0] for v in vals):
                return {"a": 0, "k": vals[0]}
            ks = [{"t": f, "s": v if isinstance(v, list) else [v], "i": {"x": [1], "y": [1]}, "o": {"x": [0], "y": [0]}}
                  for f, v in zip(frames, vals)]  # fmt: skip
            ks[-1] = {"t": frames[-1], "s": ks[-1]["s"]}
            return {"a": 1, "k": ks}

        ks = {
            "o": anim([round(r["opacity"] * 100, 2) for r in rows]),
            "r": anim([round(r["rot"], 2) for r in rows]),
            "p": anim([[round(r["x"], 2), round(r["y"], 2), 0] for r in rows]),
            "a": {"a": 0, "k": [im.width / 2, im.height / 2, 0]},
            "s": anim([[round(r["scale"] * 100, 2)] * 2 + [100] for r in rows]),
        }
        layers.append({"ddd": 0, "ind": idx + 1, "ty": 2, "nm": name, "refId": aid, "sr": 1, "ks": ks, "ao": 0,
                       "ip": 0, "op": n, "st": 0, "bm": 0})  # fmt: skip
    layers.reverse()  # Lottie draws its first layer on top
    for i, layer in enumerate(layers, 1):
        layer["ind"] = i
    data = {
        "v": "5.7.4",
        "fr": fps,
        "ip": 0,
        "op": n,
        "w": W,
        "h": H,
        "nm": "prod",
        "ddd": 0,
        "assets": assets,
        "layers": layers,
    }
    return data, warn


PREVIEW = """<!doctype html><html><head><meta charset="utf-8"><title>{name}</title>
<style>body{{margin:0;background:#2b2b30;display:flex;align-items:center;justify-content:center;height:100vh}}
#a{{width:min(90vw,{w}px);aspect-ratio:{w}/{h};background:repeating-conic-gradient(#ccc 0 25%,#eee 0 50%) 0 0/24px 24px}}</style>
<script src="https://cdnjs.cloudflare.com/ajax/libs/lottie-web/5.12.2/lottie.min.js"></script></head>
<body><div id="a"></div><script>lottie.loadAnimation({{container:document.getElementById('a'),renderer:'svg',loop:true,autoplay:true,animationData:{data}}});</script></body></html>
"""


def write_lottie(doc, project, out, stem, fonts):
    data, warn = lottie_json(doc, project, fonts)
    text = json.dumps(data, separators=(",", ":"))
    (out / f"{stem}.json").write_text(text, encoding="utf-8")
    W, H = doc["size"]
    (out / f"{stem}_lottie.html").write_text(
        PREVIEW.format(name=stem, w=W, h=H, data=text), encoding="utf-8"
    )
    if warn:
        print(
            f"lottie: reveal is not carried for {', '.join(warn)} (they show whole)",
            flush=True,
        )
    return len(text)


def fonts_():
    from prod_uipop import Fonts

    return Fonts()


def project_of(src):
    src = pathlib.Path(src)
    return src if src.is_dir() else src.parent


def keyframe(src, out):
    """Layers moved by a pushed keyframes.txt (see the top of this file, or prod tools keyframe).
    Output: keyframes.mp4, keyframes_alpha.mov, keyframes_check.jpg, keyframes.json (Lottie)
    and keyframes_lottie.html (open it to see the Lottie play). A sound file in the project
    plays under the MP4."""
    out = pathlib.Path(out)
    project = project_of(src)
    spec = project / "keyframes.txt"
    if not spec.is_file():
        fail("keyframe: push a keyframes.txt (see prod tools keyframe)")
    try:
        doc = parse(spec.read_text(encoding="utf-8-sig"))
    except ValueError as e:
        fail(f"keyframes.txt: {e}")
    t0 = time.time()
    fonts = fonts_()
    audio = next(
        (p for p in sorted(project.iterdir()) if p.suffix.lower() in AUDIO), None
    )
    n = render(doc, project, out, "keyframes", fonts, audio)
    size = write_lottie(doc, project, out, "keyframes", fonts)
    print(f"keyframe: {len(doc['order'])} layers, {n} frames ({doc['length']:g}s) -> keyframes.mp4, keyframes_alpha.mov, "
          f"keyframes.json ({size // 1024} KB) in {time.time() - t0:.0f}s", flush=True)  # fmt: skip


# ---------- logomotion ----------

STYLES = ("pop", "slide", "wipe", "spin", "drop", "fade")


def logo_script(style, W, H, logo_name, tagline, ink, hold, outro):
    """keyframes.txt text for one logo style (the logo at the middle, the tagline under it)."""
    lines = [f"size {W}x{H} fps 30", f"layer logo = {logo_name}"]
    if tagline:
        lines.append(
            f'layer tag = text "{tagline}" size={round(min(W, H) * 0.055)} color={ink} bold'
        )
    s = 1.0
    intro = {
        "pop": [
            "0 logo y=45% scale=0 opacity=0",
            "0.45 logo scale=1.12 opacity=1 ease=out",
            "0.7 logo scale=1 ease=inout",
        ],
        "slide": ["0 logo x=-30% y=45% opacity=0", "0.7 logo x=50% opacity=1 ease=out"],
        "wipe": ["0 logo y=45% reveal=0", "0.9 logo reveal=1 ease=inout"],
        "spin": [
            "0 logo y=45% scale=0.2 rot=-180 opacity=0",
            "0.8 logo scale=1 rot=0 opacity=1 ease=back",
        ],
        "drop": ["0 logo y=-25% opacity=1", "0.9 logo y=45% ease=bounce"],
        "fade": [
            "0 logo y=45% scale=0.94 opacity=0",
            "1.0 logo scale=1 opacity=1 ease=out",
        ],
    }[style]
    lines += intro
    end = 1.0 + hold
    if tagline:
        lines += ["0.8 tag y=66% opacity=0", "1.2 tag y=63% opacity=1 ease=out"]
    lines.append(f"{end} logo scale={s}")
    if tagline:
        lines.append(f"{end} tag opacity=1")
    if outro:
        lines.append(f"{end + 0.5} logo opacity=0 scale=0.9 ease=in")
        if tagline:
            lines.append(f"{end + 0.4} tag opacity=0 ease=in")
    return "\n".join(lines) + "\n"


def logomotion(src, out):
    """A logo animation from a pushed logo.png (or the brand kit's logo).

    STYLE=pop      pop (grows in with a bounce), slide, wipe (shown from the left), spin,
                   drop (falls and bounces), fade; or all: every style, to choose from
    TAGLINE='..'   a line under the logo
    ASPECT=16:9    16:9, 9:16, 1:1 or 4:5
    BG=#hex        background of the MP4 (default: white, or dark for a light logo)
    HOLD=1.5       seconds the logo stays; OUTRO=1 fades it out at the end
    Output per style: logo_<style>.mp4, _alpha.mov (transparent), .json (Lottie), .gif and
    _check.jpg."""
    from PIL import Image

    out = pathlib.Path(out)
    project = project_of(src)
    logo = project / "logo.png"
    with tempfile.TemporaryDirectory() as tmp:
        work = pathlib.Path(tmp)
        if not logo.is_file():
            import prod_layout as pl

            kit_logo = pl.brand()[1]
            if not kit_logo:
                fail("logomotion: push logo.png or set up a brand kit (prod brand)")
            logo = pathlib.Path(kit_logo)
        style = os.environ.get("STYLE", "pop").strip().lower() or "pop"
        styles = STYLES if style == "all" else (style,)
        if style != "all" and style not in STYLES:
            fail(f"STYLE must be one of {', '.join(STYLES)} or all: {style}")
        sizes = {
            "16:9": (1920, 1080),
            "9:16": (1080, 1920),
            "1:1": (1080, 1080),
            "4:5": (1080, 1350),
        }
        aspect = os.environ.get("ASPECT", "16:9").strip() or "16:9"
        if aspect not in sizes:
            fail(f"ASPECT must be one of {', '.join(sizes)}")
        W, H = sizes[aspect]
        with Image.open(logo) as im:
            im = im.convert("RGBA")
            box = im.getchannel("A").getbbox() or (0, 0, im.width, im.height)
            im = im.crop(box)
            s = min(W * 0.5 / im.width, H * 0.32 / im.height)
            im = im.resize(
                (max(1, round(im.width * s)), max(1, round(im.height * s))),
                Image.LANCZOS,
            )
            im.save(work / "logo.png")
            px = [p for p in im.getdata() if p[3] > 200]
            light = (
                sum(0.2126 * r + 0.7152 * g + 0.0722 * b for r, g, b, _a in px)
                / max(1, len(px))
                > 200
            )
        bg = os.environ.get("BG", "").strip() or ("#16161a" if light else "#ffffff")
        ink = "#ffffff" if bg.lower() in ("#16161a",) or _dark(bg) else "#1c1c20"
        tagline = os.environ.get("TAGLINE", "").strip().replace('"', "'")
        hold = float(os.environ.get("HOLD", "1.5") or 1.5)
        outro = os.environ.get("OUTRO", "0") == "1"
        fonts = fonts_()
        t0 = time.time()
        for st in styles:
            doc = parse(logo_script(st, W, H, "logo.png", tagline, ink, hold, outro))
            doc["bg"] = bg
            stem = f"logo_{st}"
            render(doc, work, out, stem, fonts)
            write_lottie(doc, work, out, stem, fonts)
            run("-i", out / f"{stem}_alpha.mov", "-vf",
                f"fps=15,scale={min(640, W)}:-2:flags=lanczos,split[a][b];[a]palettegen=reserve_transparent=1[p];[b][p]paletteuse",
                out / f"{stem}.gif")  # fmt: skip
        print(f"logomotion: {', '.join(styles)} at {W}x{H} -> logo_<style>.mp4, _alpha.mov, .json, .gif "
              f"in {time.time() - t0:.0f}s", flush=True)  # fmt: skip


def _dark(hexc):
    if not re.fullmatch(r"#[0-9A-Fa-f]{6}", hexc):
        return False
    r, g, b = (int(hexc[i : i + 2], 16) for i in (1, 3, 5))
    return 0.2126 * r + 0.7152 * g + 0.0722 * b < 128


def lottie(src, out):
    """Lottie JSON for websites and apps: from a keyframes.txt, else a pushed logo.png in
    STYLE (as logomotion). Lottie plays in a web page (lottie-web), iOS and Android
    (lottie-ios, lottie-android) and Telegram stickers (after conversion to .tgs).
    Output: <name>.json and <name>_lottie.html (open it to see it play)."""
    out = pathlib.Path(out)
    project = project_of(src)
    fonts = fonts_()
    if (project / "keyframes.txt").is_file():
        try:
            doc = parse((project / "keyframes.txt").read_text(encoding="utf-8-sig"))
        except ValueError as e:
            fail(f"keyframes.txt: {e}")
        size = write_lottie(doc, project, out, "keyframes", fonts)
        print(
            f"lottie: keyframes.json ({size // 1024} KB), keyframes_lottie.html",
            flush=True,
        )
        return
    if not (project / "logo.png").is_file():
        fail("lottie: push a keyframes.txt or a logo.png")
    style = os.environ.get("STYLE", "pop").strip().lower() or "pop"
    if style not in STYLES:
        fail(f"STYLE must be one of {', '.join(STYLES)}")
    from PIL import Image

    with tempfile.TemporaryDirectory() as tmp, Image.open(project / "logo.png") as im:
        im = im.convert("RGBA")
        im = im.crop(im.getchannel("A").getbbox() or (0, 0, im.width, im.height))
        s = min(540 / im.width, 340 / im.height)
        im.resize(
            (max(1, round(im.width * s)), max(1, round(im.height * s))), Image.LANCZOS
        ).save(pathlib.Path(tmp) / "logo.png")
        doc = parse(
            logo_script(style, 1080, 1080, "logo.png", "", "#000000", 1.5, False)
        )
        size = write_lottie(doc, pathlib.Path(tmp), out, f"logo_{style}", fonts)
    print(
        f"lottie: logo_{style}.json ({size // 1024} KB), logo_{style}_lottie.html",
        flush=True,
    )


# ---------- kinetictext ----------


def word_layout(words, face, width, gap):
    """[(line index, x left)] for words wrapped into lines no wider than width."""
    pos, x, line = [], 0.0, 0
    space = face.width(" ")
    for w in words:
        ww = face.width(w)
        if x > 0 and x + ww > width:
            line += 1
            x = 0.0
        pos.append((line, x))
        x += ww + space
    return pos


def kinetictext(src, out):
    """Words that appear in time, one line of text.txt (or TEXT='..') at a time.

    STYLE=pop      pop (each word grows in), slide (each word rises in), stack (each line
                   comes in big and pushes the one before up)
    WPS=2.5        words a second; a sound file in the project sets the length instead and
                   plays under it
    ASPECT=9:16    9:16, 1:1, 4:5 or 16:9; BG=#hex or a picture; COLOR=#hex; ACCENT=#hex
                   colours every word written *like this*
    Output: kinetic.mp4, kinetic_alpha.mov and kinetic_check.jpg."""
    out = pathlib.Path(out)
    project = project_of(src)
    raw = os.environ.get("TEXT", "").strip()
    if not raw and (project / "text.txt").is_file():
        raw = (project / "text.txt").read_text(encoding="utf-8-sig")
    lines = [ln.strip() for ln in raw.replace("|", "\n").splitlines() if ln.strip()]
    if not lines:
        fail("kinetictext: push text.txt (a line per screen) or set TEXT='..|..'")
    style = os.environ.get("STYLE", "pop").strip().lower() or "pop"
    if style not in ("pop", "slide", "stack"):
        fail("STYLE must be pop, slide or stack")
    sizes = {
        "16:9": (1920, 1080),
        "9:16": (1080, 1920),
        "1:1": (1080, 1080),
        "4:5": (1080, 1350),
    }
    aspect = os.environ.get("ASPECT", "9:16").strip() or "9:16"
    if aspect not in sizes:
        fail(f"ASPECT must be one of {', '.join(sizes)}")
    W, H = sizes[aspect]
    ink = os.environ.get("COLOR", "#ffffff").strip() or "#ffffff"
    accent = os.environ.get("ACCENT", "#ffc400").strip() or "#ffc400"
    bg = os.environ.get("BG", "#121216").strip() or "#121216"
    wps = float(os.environ.get("WPS", "2.5") or 2.5)
    fonts = fonts_()
    import prod_layout as pl

    audio = (
        next((p for p in sorted(project.iterdir()) if p.suffix.lower() in AUDIO), None)
        if project.is_dir()
        else None
    )
    tokens = [
        [t for t in pl.tokens(ln.replace("*", " * ")) if t.strip()] for ln in lines
    ]
    # words written *like this* are coloured: the stars are marks, not words
    marked = []
    for toks in tokens:
        on, row = False, []
        for t in toks:
            if t == "*":
                on = not on
                continue
            row.append((t.replace('"', "'"), on))
        marked.append(row)
    count = sum(len(r) for r in marked)
    length = count / wps + 0.6 * len(marked) + 1.0
    if audio is not None:
        from prod_audiofx import duration

        length = max(2.0, duration(audio))
        wps = count / max(0.5, length - 0.6 * len(marked) - 1.0)
    size = round(min(W, H) * (0.11 if style == "stack" else 0.085))
    face = fonts.face(size, True)
    text = ["HEADER"]  # the length is known once every line is placed
    t = 0.3
    stack_y = []
    for li, row in enumerate(marked):
        words = [w for w, _m in row]
        pos = word_layout(words, face, W * 0.84, size * 0.25)
        nlines = pos[-1][0] + 1 if pos else 1
        widths = {}
        for (ln, x), w in zip(pos, words):
            widths[ln] = x + face.width(w)
        top = H / 2 - nlines * size * 1.25 / 2 + size * 0.6
        for k, ((ln, x), (w, mark)) in enumerate(zip(pos, row)):
            name = f"w{li}_{k}"
            colour_ = accent if mark else ink
            text.append(f'layer {name} = text "{w}" size={size} color={colour_} bold')
            cx = (W - widths[ln]) / 2 + x + face.width(w) / 2
            cy = top + ln * size * 1.25
            if style == "pop":
                text += [f"0 {name} x={cx:.0f} y={cy:.0f} scale=0 opacity=0", f"{t:.2f} {name} scale=0 opacity=0",
                         f"{t + 0.18:.2f} {name} scale=1.15 opacity=1 ease=out", f"{t + 0.3:.2f} {name} scale=1 ease=inout"]  # fmt: skip
            elif style == "slide":
                text += [f"0 {name} x={cx:.0f} y={cy + size:.0f} opacity=0", f"{t:.2f} {name} y={cy + size:.0f} opacity=0",
                         f"{t + 0.3:.2f} {name} y={cy:.0f} opacity=1 ease=out"]  # fmt: skip
            else:
                text += [f"0 {name} x={cx:.0f} y={cy:.0f} scale=1.6 opacity=0", f"{t:.2f} {name} scale=1.6 opacity=0",
                         f"{t + 0.25:.2f} {name} scale=1 opacity=1 ease=back"]  # fmt: skip
            t += 1 / wps
        end = t + 0.6
        names = [f"w{li}_{k}" for k in range(len(row))]
        if style == "stack":
            stack_y.append(names)
            if li + 1 < len(marked):  # this line rises and dims when the next one comes
                for nm in names:
                    text += [
                        f"{end - 0.05:.2f} {nm} opacity=1",
                        f"{end + 0.3:.2f} {nm} y=-=0 opacity=0.35 ease=out",
                    ]
        elif li + 1 < len(marked):
            for nm in names:
                text += [
                    f"{end - 0.05:.2f} {nm} opacity=1",
                    f"{end + 0.2:.2f} {nm} opacity=0 ease=in",
                ]
        t = end + 0.25
    length = max(length if audio is not None else 0.0, t + 0.5)
    text[0] = f"size {W}x{H} fps 30 length {length:.2f} bg {bg}"
    script = "\n".join(text) + "\n"
    if style == "stack":  # each finished line moves up by a line height per later line
        script = stack_shift(script, stack_y, size * 1.6)
    try:
        doc = parse(script)
    except ValueError as e:
        fail(f"kinetictext: {e}")
    t0 = time.time()
    n = render(doc, project, out, "kinetic", fonts, audio)
    print(f"kinetictext: {count} words in {len(marked)} line(s), {style}, {n / 30:.1f}s -> kinetic.mp4, kinetic_alpha.mov "
          f"in {time.time() - t0:.0f}s", flush=True)  # fmt: skip


def stack_shift(script, groups, step):
    """Replace the y=-=0 placeholders: a line that is k lines old sits k * step higher."""
    lines = script.splitlines()
    ys = {}
    for ln in lines:
        m = re.match(r"0 (w\d+_\d+) x=\S+ y=(\S+)", ln)
        if m:
            ys[m.group(1)] = float(m.group(2))
    out = []
    for ln in lines:
        m = re.match(r"(\S+) (w(\d+)_\d+) y=-=0 (.*)", ln)
        if m:
            name, li = m.group(2), int(m.group(3))
            older = len(groups) - 1 - li
            out.append(
                f"{m.group(1)} {name} y={ys[name] - step * max(1, older):.0f} {m.group(4)}"
            )
        else:
            out.append(ln)
    return "\n".join(out) + "\n"


# ---------- explainer ----------


def parse_explainer(text):
    """[(seconds or None, heading, picture or '', [points])] from explainer.txt."""
    scenes = []
    for n, raw in enumerate(text.splitlines(), 1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        parts = [p.strip() for p in line.split("|")]
        secs = None
        if re.fullmatch(
            r"\d+(?:\.\d+)?\s*s?", parts[0]
        ):  # a first part of only seconds
            secs = float(parts[0].rstrip("s ").strip())
            parts = parts[1:] or [""]
            if not 1 <= secs <= 60:
                raise ValueError(f"line {n}: a scene is 1-60 seconds")
        if not parts[0]:
            raise ValueError(f"line {n}: a scene needs a heading")
        pic = parts[1] if len(parts) > 1 else ""
        points = [p for p in parts[2:] if p]
        scenes.append(
            (
                secs,
                parts[0].replace('"', "'"),
                pic,
                [p.replace('"', "'") for p in points],
            )
        )
    if not scenes:
        raise ValueError("no scenes")
    return scenes


def explainer(src, out):
    """An explainer video from a pushed explainer.txt, a scene a line:
        4 | ปัญหา: ลูกค้าหาเราไม่เจอ | search.png | ค้นหาไม่เจอ | รีวิวน้อย
        5 | ทางออก | rocket.png | เว็บไซต์ภายใน 7 วัน | ติดอันดับ Google
    seconds (optional), heading, a picture in the project (an icon or illustration; optional),
    then points. A narration sound file in the project (narration.* or the first sound file)
    plays over it and the scenes are stretched to its length; MUSIC=name.mp3 lies under it.
    ASPECT=16:9, BG=#hex (default: a light tint of the brand colour), ACCENT=#hex.
    Output: explainer.mp4, explainer_alpha.mov and explainer_check.jpg."""
    out = pathlib.Path(out)
    project = project_of(src)
    spec = project / "explainer.txt"
    if not spec.is_file():
        fail("explainer: push an explainer.txt (see prod tools explainer)")
    try:
        scenes = parse_explainer(spec.read_text(encoding="utf-8-sig"))
    except ValueError as e:
        fail(f"explainer.txt: {e}")
    sizes = {
        "16:9": (1920, 1080),
        "9:16": (1080, 1920),
        "1:1": (1080, 1080),
        "4:5": (1080, 1350),
    }
    aspect = os.environ.get("ASPECT", "16:9").strip() or "16:9"
    if aspect not in sizes:
        fail(f"ASPECT must be one of {', '.join(sizes)}")
    W, H = sizes[aspect]
    from prod_design import brand_kit, hex_of, tint

    _n, accent, _logo, _f = brand_kit(project)
    raw = os.environ.get("ACCENT", "").strip()
    if raw:
        accent = colour(raw, "ACCENT")
    bg = os.environ.get("BG", "").strip() or hex_of(tint(accent, 0.9))
    dark = "#1c1c22"
    sounds = sorted(p for p in project.iterdir() if p.suffix.lower() in AUDIO)
    music_name = os.environ.get("MUSIC", "").strip()
    narration = next(
        (p for p in sounds if p.stem.lower() == "narration"), None
    ) or next((p for p in sounds if p.name != music_name), None)
    # a scene is long enough for its points to come in and be read before it fades
    durations = [
        max(
            s[0] or 0,
            1.6 + 0.9 * len(s[3]),
            3.0 if s[0] is None else 1.2 + 0.5 * len(s[3]),
        )
        for s in scenes
    ]
    if narration is not None:
        from prod_audiofx import duration

        total = duration(narration) + 0.5
        k = total / sum(durations)
        durations = [d * k for d in durations]
    wide = W > H
    lines = [f"size {W}x{H} fps 30 length {sum(durations):.2f} bg {bg}"]
    t = 0.0
    u = min(W, H)
    for i, ((_s, head, pic, points), d) in enumerate(zip(scenes, durations)):
        hy = H * 0.18 if wide else H * 0.12
        lines.append(
            f'layer h{i} = text "{head}" size={round(u * 0.075)} color={hex_of(accent)} bold width={round(W * (0.5 if wide and pic else 0.84))}'
        )
        tx = W * 0.31 if wide and pic else W / 2
        lines += [f"0 h{i} x={tx:.0f} y={hy + u * 0.05:.0f} opacity=0", f"{t:.2f} h{i} opacity=0 y={hy + u * 0.09:.0f}",
                  f"{t + 0.4:.2f} h{i} opacity=1 y={hy + u * 0.05:.0f} ease=out"]  # fmt: skip
        names = [f"h{i}"]
        if pic:
            if not (project / pic).is_file():
                fail(f"explainer: {pic} is not in the project")
            lines.append(f'layer p{i} = "{pic}"')  # a name with spaces stays one
            px, py = (W * 0.75, H * 0.52) if wide else (W / 2, H * 0.36)
            from PIL import Image

            with Image.open(project / pic) as im:
                sc = min(u * 0.42 / im.width, u * 0.42 / im.height)
            lines += [f"0 p{i} x={px:.0f} y={py:.0f} scale=0 opacity=0", f"{t + 0.2:.2f} p{i} scale=0 opacity=0",
                      f"{t + 0.65:.2f} p{i} scale={sc * 1.08:.3f} opacity=1 ease=out", f"{t + 0.85:.2f} p{i} scale={sc:.3f} ease=inout"]  # fmt: skip
            names.append(f"p{i}")
        for j, pt in enumerate(points):
            nm = f"b{i}_{j}"
            lines.append(
                f'layer {nm} = text "• {pt}" size={round(u * 0.045)} color={dark} width={round(W * (0.48 if wide and pic else 0.8))}'
            )
            by = (H * 0.40 if wide else H * 0.62) + j * u * 0.085
            at = t + 0.7 + j * min(0.8, (d - 1.6) / max(1, len(points)))
            lines += [f"0 {nm} x={tx:.0f} y={by:.0f} opacity=0", f"{at:.2f} {nm} opacity=0 x={tx - u * 0.04:.0f}",
                      f"{at + 0.35:.2f} {nm} opacity=1 x={tx:.0f} ease=out"]  # fmt: skip
            names.append(nm)
        if i + 1 < len(scenes):
            for nm in names:
                lines += [
                    f"{t + d - 0.35:.2f} {nm} opacity=1",
                    f"{t + d:.2f} {nm} opacity=0 ease=in",
                ]
        t += d
    try:
        doc = parse("\n".join(lines) + "\n")
    except ValueError as e:
        fail(f"explainer: {e}")
    t0 = time.time()
    fonts = fonts_()
    n = render(doc, project, out, "explainer", fonts, None)
    total = n / 30
    if narration is not None or music_name:
        mix_in = []
        if narration is not None:
            mix_in.append(narration)
        if music_name:
            if not (project / music_name).is_file():
                fail(f"MUSIC={music_name} is not in the project")
            mix_in.append(project / music_name)
        args = [a for p in mix_in for a in ("-i", p)]
        graph = "".join(
            f"[{k + 1}:a]{'volume=0.18,' if (music_name and p.name == music_name) else ''}apad[a{k}];"
            for k, p in enumerate(mix_in)
        )
        graph += (
            "".join(f"[a{k}]" for k in range(len(mix_in)))
            + f"amix=inputs={len(mix_in)}:normalize=0:duration=longest,atrim=0:{total:.3f},afade=t=out:st={max(0, total - 1):.3f}:d=1[a]"
        )
        tmp = out / "explainer_silent.mp4"
        (out / "explainer.mp4").replace(tmp)
        run("-i", tmp, *args, "-filter_complex", graph, "-map", "0:v", "-map", "[a]", "-c:v", "copy", "-c:a", "aac",
            "-b:a", "192k", "-movflags", "+faststart", out / "explainer.mp4")  # fmt: skip
        tmp.unlink()
    voice = f", narration {narration.name}" if narration else ""
    print(
        f"explainer: {len(scenes)} scenes, {total:.1f}s{voice} -> explainer.mp4, explainer_alpha.mov in {time.time() - t0:.0f}s",
        flush=True,
    )
