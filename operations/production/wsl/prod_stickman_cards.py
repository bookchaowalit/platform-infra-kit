"""The opening and the closing picture of a stickman clip, and how one shot goes over into the next
(a part of prod_stickman.py; no Blender: Pillow draws the cards, ffmpeg makes the changes).

A card is {title, sub, button, name, logo, color, seconds, voice}. A change never makes the clip
longer or shorter: the last picture of a shot stays under the first moments of the next one."""

import math
import pathlib

import prod_stickman_moves as moves

LONG = 0.36  # seconds that a change takes
CHANGES = {  # name: (what ffmpeg calls it, does it make a whoosh)
    "none": (None, False),
    "fade": ("fade", False),
    "black": ("fadeblack", False),
    "white": ("fadewhite", False),
    "slide": ("slideleft", True),
    "up": ("slideup", True),
    "wipe": ("wipeleft", True),
    "circle": ("circleopen", True),
    "zoom": ("zoomin", True),
    "blur": ("hblur", False),
    "pixel": ("pixelize", False),
    "right": ("wiperight", True),
    "clock": ("radial", True),
    "doors": ("horzopen", True),
    "grain": ("dissolve", False),
    "iris": ("iris", True),
    "heart": ("heart", True),
    "object": ("object", True),
    "whip": ("slideleft", True),
    "flash": (None, "pop"),
    "glitch": (None, "keys"),
    "smash": (None, "thud"),
}
# what the picture goes through while it changes: (filter, seconds before the change, seconds after)
THROUGH = {
    "whip": ("gblur=sigma=34:sigmaV=0.4", 0.0, 0.3),
    "flash": ("eq=brightness=0.75:contrast=0.5", 0.0, 0.08),
    "glitch": ("chromashift=cbh=46:crh=-46:cbv=9,noise=alls=70:allf=t", 0.1, 0.16),
}


def drawn_change(name, pixels):
    """Changes that ffmpeg has no name for, worked out for each point (P goes from 1 to 0)."""
    k = 4 if pixels.endswith("10le") else 1
    dark = f"if(eq(PLANE,0),{16 * k},{128 * k})"
    if (
        name == "iris"
    ):  # a hole in the black that closes on the face, and opens on the next shot
        r = "(0.9*hypot(W,H)*max(0,abs(2*P-1)-0.24))"
        return (
            f"custom:expr='if(lt(hypot(X-W/2,Y-H*0.42),{r}),if(gt(P,0.5),A,B),{dark})'"
        )
    if (
        name == "object"
    ):  # something dark goes past close to the lens; the next shot is behind it
        c, black = "(W*(1.36*(1-P)))", f"if(eq(PLANE,0),{24 * k},{128 * k})"
        return f"custom:expr='if(lt(X,{c}-0.36*W),B,if(lt(X,{c}),{black},A))'"
    s = "(W*(0.01+1.5*pow(1-P,1.4)))"
    x, y = f"((X-W/2)/{s})", f"((H*0.47-Y)/{s})"
    return f"custom:expr='if(lte(pow({x}*{x}+{y}*{y}-1,3)-{x}*{x}*{y}*{y}*{y},0),B,A)'"


USUAL = {"intro": 1.8, "outro": 2.6}
PICTURES = {".png", ".jpg", ".jpeg", ".webp"}
VERSION = 1  # part of the key of a card

NOTO = pathlib.Path("/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc")


def cues(kind, card):
    """[(second, sound, dB)] of a card."""
    if kind == "intro":
        return [(0.02, "whoosh", -8), (0.3, "pop", -8)]
    return [(0.05, "pop", -8), *([(0.75, "ding", -9)] if card["button"] else [])]


def ink_on(color):
    light = sum(c * k for c, k in zip(color, (0.3, 0.59, 0.11)))
    return (24, 26, 32) if light > 165 else (255, 255, 255)


def letters(size):
    """The bold letters of a clip; what Kanit has none of (Japanese) comes from Noto."""
    import prod_layout as pl

    more = NOTO if NOTO.is_file() else None
    return pl.Face(pl.kanit("Kanit-Bold.ttf"), size, more)


def set_text(text, wide, big, rows):
    """(face, size, lines) of a text as large as it fits, or None."""
    import prod_layout as pl

    best = None
    for size in range(big, min(big, max(5, round(big * 0.4))) - 1, -max(1, big // 32)):
        face = letters(size)
        lines = [x for row in text.splitlines() for x in pl.wrap(row, face, wide)]
        if not lines or len(lines) > rows or max(face.width(x) for x in lines) > wide:
            continue
        if best is None:
            best = (face, size, lines)
        if size < 0.72 * best[1]:
            break
        if len(lines) < len(best[2]):  # a little smaller, and no word alone on a line
            return face, size, lines
    return best


def text_picture(text, wide, big, rows, color):
    """The words on a clear ground, or None when they do not fit."""
    from PIL import Image, ImageDraw

    made = set_text(text, wide, big, rows)
    if not made:
        return None
    face, size, lines = made
    w = round(max(face.width(x) for x in lines)) + 20
    im = Image.new("RGBA", (w, round(size * 1.36 * len(lines)) + 8), (*color, 0))
    d = ImageDraw.Draw(im)
    for i, x in enumerate(lines):
        face.draw(d, (w - face.width(x)) / 2, size * (1.36 * i + 1.05), x, color)
    return im


def button_picture(text, wide, big, color):
    from PIL import Image, ImageDraw

    words = text_picture(text, wide * 0.8, big, 1, ink_on(color))
    if not words:
        return None
    w, h = words.width + round(big * 1.6), round(words.height * 1.35)
    im = Image.new("RGBA", (w, h), (*color, 0))
    ImageDraw.Draw(im).rounded_rectangle((0, 0, w - 1, h - 1), h // 2, fill=(*color, 255))  # fmt: skip
    im.alpha_composite(words, ((w - words.width) // 2, (h - words.height) // 2))
    return im


def parts_of(card, size, src):
    """[(name, picture)] from the top down; what does not fit comes back as its name alone."""
    from PIL import Image, ImageOps

    w, h = size
    least, wide = min(w, h), round(w * 0.84)
    ink, out = ink_on(card["color"]), []
    if card["logo"]:
        with Image.open(pathlib.Path(src) / card["logo"]) as im:
            logo = ImageOps.exif_transpose(im).convert("RGBA")
        logo.thumbnail((round(least * 0.46), round(h * 0.26)), Image.LANCZOS)
        out.append(("logo", logo))
    for key, big, rows in (("title", 0.125, 3), ("sub", 0.06, 2)):
        if card[key]:
            out.append((key, text_picture(card[key], wide, round(least * big), rows, ink)))  # fmt: skip
    if card["button"]:
        back = (229, 45, 39) if ink == (255, 255, 255) else (24, 26, 32)
        if sum(abs(a - b) for a, b in zip(back, card["color"])) < 160:
            back = (255, 255, 255)
        out.append(("button", button_picture(card["button"], wide, round(least * 0.07), back)))  # fmt: skip
    if card["name"] and card["name"] != card["title"]:
        out.append(("name", text_picture(card["name"], wide, round(least * 0.052), 1, ink)))  # fmt: skip
    return out


def misfit(card, size, src):
    """The first text of a card that does not fit, or that is too much for the picture together."""
    parts = parts_of(card, size, src)
    for name, im in parts:
        if im is None:
            return name
    gap = round(size[1] * 0.025)
    return "title" if sum(im.height + gap for _n, im in parts) > size[1] * 0.86 else None  # fmt: skip


def ground(size, color):
    """A lighter middle and a darker rim, so that the card is not one flat colour."""
    from PIL import Image, ImageDraw, ImageFilter

    w, h = size
    dark = tuple(round(c * 0.72) for c in color)
    light = tuple(round(c + (255 - c) * 0.16) for c in color)
    im = Image.new("RGB", (w // 8, h // 8), dark)
    d = ImageDraw.Draw(im)
    r = max(w, h) / 8 * 0.42
    d.ellipse((w / 16 - r, h / 16 - r, w / 16 + r, h / 16 + r), fill=light)
    return im.filter(ImageFilter.GaussianBlur(max(w, h) / 8 * 0.16)).resize((w, h), Image.BICUBIC)  # fmt: skip


def frame(back, parts, t, size):
    """The card at t seconds: each part pops up a little after the one above it."""
    from PIL import Image

    w, h = size
    gap = round(h * 0.025)
    im = back.copy()
    y = (h - sum(p.height + gap for _n, p in parts) + gap) / 2
    for i, (name, part) in enumerate(parts):
        since = t - 0.06 - 0.16 * i
        middle = y + part.height / 2
        y += part.height + gap
        if since <= 0:
            continue
        k = max(0.02, moves.back(since / 0.32))
        if name == "button":
            k *= 1 + 0.05 * max(0.0, math.sin((since - 0.5) * 6.5)) * (since > 0.5)
        shown = part.resize((max(1, round(part.width * k)), max(1, round(part.height * k))), Image.BICUBIC)  # fmt: skip
        if since < 0.12:
            shown.putalpha(shown.getchannel("A").point(lambda a, s=since: round(a * s / 0.12)))  # fmt: skip
        im.paste(shown, (round((w - shown.width) / 2), round(middle - shown.height / 2)), shown)  # fmt: skip
    return im


def make(card, size, fps, frames, src, dest):
    """The card as a clip without sound, like that of a shot."""
    import subprocess

    parts, back = parts_of(card, size, src), ground(size, card["color"])
    w, h = size
    cmd = ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{w}x{h}", "-r", str(fps), "-i", "-",
           "-vf", "setsar=1,format=yuv420p", "-c:v", "libx264", "-crf", "14", "-movflags", "+faststart", str(dest)]  # fmt: skip
    with subprocess.Popen(cmd, stdin=subprocess.PIPE) as p:
        for i in range(frames):
            p.stdin.write(frame(back, parts, i / fps, size).tobytes())
        p.stdin.close()
        if p.wait():
            raise RuntimeError(f"ffmpeg could not write {dest}")


# xfade leaves a green line at the edge of a slide that has not moved yet: the picture gets a margin
# of its own edge, and the line goes with the margin
WIDER = "pad=iw+8:ih+8:4:4,fillborders=4:4:4:4:smear"


# fadewhite goes to the brightest there is, which on an HDR screen is a flash of 10,000 nits; this one goes
# to the white of the clip (203 nits) in the same way
# (nothing is kept with st(): ffmpeg shares that between the threads of a picture)
WHITE = "if(eq(PLANE,0),573,512)"
OUT, IN = "clip(P*5-4,0,1)", "clip(P*1.25-0.25,0,1)"
OUT, IN = (f"({x}*{x}*(3-2*{x}))" for x in (OUT, IN))
CALM = f"custom:expr='(A*{OUT}+{WHITE}*(1-{OUT}))*P+({WHITE}*{IN}+B*(1-{IN}))*(1-P)'"


def joined(rows, fps, pixels="yuv420p"):
    """The ffmpeg graph that ends in [clip]. rows: [(second it begins, change into it)], one for each
    input video in turn; the first has nothing before it."""
    same = f"settb=AVTB,fps={fps},format={pixels},setsar=1"
    parts = [f"[{i}:v]{same}[p{i}]" for i in range(len(rows))]
    last = "p0"
    for i, (begin, name) in enumerate(rows[1:], 1):
        kind = CHANGES[name][0]
        if kind == "fadewhite" and pixels.endswith("10le"):
            kind = CALM
        if kind in ("heart", "object", "iris"):
            kind = drawn_change(kind, pixels)
        if kind is None or fps * LONG < 2:  # no picture to change in: a cut
            parts.append(f"[{last}][p{i}]concat=n=2:v=1:a=0,{same}[j{i}]")
        else:  # the last picture stays, so that the next shot begins when it always did
            slides = kind.startswith("slide")
            more, back = (f",{WIDER}", ",crop=iw-8:ih-8:4:4") if slides else ("", "")
            parts.append(f"[{last}]tpad=stop_mode=clone:stop_duration={LONG + 0.1:g},{same}{more}[h{i}]")  # fmt: skip
            if slides:
                parts.append(f"[p{i}]{WIDER}[q{i}]")
            new = f"q{i}" if slides else f"p{i}"
            parts.append(f"[h{i}][{new}]xfade=transition={kind}:duration={LONG}:offset={begin:.6f}{back},{same}[j{i}]")  # fmt: skip
        last = f"j{i}"
        if name in THROUGH and fps * LONG >= 2:
            how, a, b = THROUGH[name]
            on = f"enable='between(t,{max(0, begin - a):.4f},{begin + b - 0.001:.4f})'"
            how = ",".join(f"{x}:{on}" for x in how.split(","))
            parts.append(f"[{last}]{how},{same}[k{i}]")
            last = f"k{i}"
    parts.append(f"[{last}]null[clip]")
    return ";".join(parts)
