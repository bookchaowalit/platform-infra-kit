"""prod-ai credits: rolling end credits from a pushed credits.txt (free, CPU).

credits.txt, one line each (Thai works):
    # ชื่อเรื่อง            a big title
    ## ทีมงาน              a section heading, in the brand colour
    กำกับ | บุ๊ค ชวลิต      a role and a name, in two columns
    ขอบคุณเป็นพิเศษ         a line on its own, centred
    logo: logo.png        a picture from the project, centred
    (an empty line)       a gap
    end: ขอบคุณที่รับชม     the last line stops in the middle, holds, then fades

Settings:
  ASPECT=16:9    16:9, 9:16, 1:1 or 4:5 (1080 on the short side)
  SECONDS=auto   how long the roll takes (auto: a calm reading speed)
  BG=#101010     a colour, or a picture or video in the project
  THEME=dark     dark (light text) or light (dark text) when BG is a colour
  HOLD=3         seconds the end line stays (0-20)
  FPS=30
A sound file in the project plays under it and fades out with the picture.
Output: credits.mp4, credits_alpha.mov (ProRes 4444 with transparency, for Final Cut Pro)
and credits_check.jpg (the whole roll, small).
"""

import math
import os
import pathlib
import re
import sys
import tempfile
import time

from prod_ai import AUDIO, IMAGE, VIDEO
from prod_gen import env_float
from prod_sfx import ffmpeg

SIZES = {
    "16:9": (1920, 1080),
    "9:16": (1080, 1920),
    "1:1": (1080, 1080),
    "4:5": (1080, 1350),
}


def fail(msg):
    sys.exit(msg)


def parse(text):
    """[(kind, a, b)]: kind title|section|pair|line|logo|gap|end. Raises ValueError."""
    rows = []
    for n, raw in enumerate(text.splitlines(), 1):
        line = raw.strip()
        if not line:
            if rows and rows[-1][0] != "gap":
                rows.append(("gap", "", ""))
            continue
        if any(r[0] == "end" for r in rows):
            raise ValueError(f"line {n}: nothing can come after the end: line")
        if line.startswith("## "):
            rows.append(("section", line[3:].strip(), ""))
        elif line.startswith("# "):
            rows.append(("title", line[2:].strip(), ""))
        elif re.match(r"(?i)^logo\s*:", line):
            rows.append(("logo", line.split(":", 1)[1].strip(), ""))
        elif re.match(r"(?i)^end\s*:", line):
            rows.append(("end", line.split(":", 1)[1].strip(), ""))
        elif "|" in line:
            role, _, name = line.partition("|")
            if not role.strip() or not name.strip():
                raise ValueError(f"line {n}: a role | name line needs both: {line}")
            rows.append(("pair", role.strip(), name.strip()))
        else:
            rows.append(("line", line, ""))
    while rows and rows[-1][0] == "gap":
        rows.pop()
    if not any(r[0] != "gap" for r in rows):
        raise ValueError("credits.txt has no lines")
    return rows


def frames_per_step(scroll_px, seconds, fps):
    """Whole pixels moved per frame (whole pixels never judder) for a roll of
    scroll_px in about `seconds`; and the real length in seconds."""
    frames = max(1.0, seconds * fps)
    step = scroll_px / frames
    if step >= 1 and abs(round(step) - step) <= 0.1 * step:
        step = round(
            step
        )  # whole pixels never judder, when that keeps the length within 10%
    return step, scroll_px / step / fps


class Roll:
    def __init__(self, W, H, ink, accent, project):
        from prod_uipop import Fonts

        self.W, self.H, self.ink, self.accent, self.project = W, H, ink, accent, project
        self.fonts = Fonts()
        u = min(W, H)
        self.sizes = {
            "title": u * 0.075,
            "section": u * 0.04,
            "pair": u * 0.034,
            "line": u * 0.034,
            "end": u * 0.05,
        }

    def text_rows(self, text, size, bold, fill, maxw, align="center", x=None):
        face = self.fonts.face(size, bold)
        lines = self.fonts.pl.wrap(text, face, maxw) or [""]
        return [(line, face, fill, align, x) for line in lines]

    def render(self, rows):
        """The roll as one RGBA picture W wide, and the y of the end line's middle (or None)."""
        from PIL import Image, ImageDraw

        W, H = self.W, self.H
        col = W * 0.47  # the gap between role and name sits at the middle
        items = []  # (height, draw function)
        end_mid = None

        def text_item(lines, gap_after):
            face = lines[0][1]
            step = face.size * 1.3
            h = step * len(lines)

            def draw(img, y):
                d = ImageDraw.Draw(img)
                for i, (line, fc, fill, align, x) in enumerate(lines):
                    base = y + fc.size * 1.0 + i * step
                    wdt = fc.width(line)
                    if align == "center":
                        xx = (W - wdt) / 2
                    elif align == "right":
                        xx = x - wdt
                    else:
                        xx = x
                    fc.draw(d, xx, base, line, (*fill, 255))

            items.append((h + gap_after, draw))

        for kind, a, b in rows:
            s = self.sizes.get(kind, self.sizes["line"])
            if kind == "gap":
                items.append((min(W, H) * 0.05, None))
            elif kind == "title":
                text_item(self.text_rows(a, s, True, self.ink, W * 0.84), s * 0.6)
            elif kind == "section":
                text_item(self.text_rows(a, s, True, self.accent, W * 0.84), s * 0.5)
            elif kind == "line":
                text_item(self.text_rows(a, s, False, self.ink, W * 0.8), s * 0.25)
            elif kind == "end":
                text_item(self.text_rows(a, s, True, self.ink, W * 0.84), 0)
                end_mid = len(items) - 1
            elif kind == "pair":
                gap = min(W, H) * 0.02
                left = self.text_rows(a, s * 0.85, False, tuple(round(v * 0.72) for v in self.ink),
                                      col - gap - W * 0.06, "right", col - gap)  # fmt: skip
                right = self.text_rows(
                    b, s, True, self.ink, W - col - gap - W * 0.06, "left", col + gap
                )
                step = right[0][1].size * 1.3
                h = step * max(len(left), len(right))

                def draw(img, y, left=left, right=right, step=step):
                    d = ImageDraw.Draw(img)
                    for rows_ in (left, right):
                        for i, (line, fc, fill, align, x) in enumerate(rows_):
                            base = y + right[0][1].size + i * step
                            xx = x - fc.width(line) if align == "right" else x
                            fc.draw(d, xx, base, line, (*fill, 255))

                items.append((h + s * 0.25, draw))
            elif kind == "logo":
                p = self.project / a
                if p.suffix.lower() not in IMAGE or not p.is_file():
                    raise ValueError(f"logo: {a} is not a picture in the project")
                with Image.open(p) as im:
                    logo = im.convert("RGBA")
                lh = round(min(W, H) * 0.12)
                lw = round(logo.width * lh / logo.height)
                if lw > W * 0.6:
                    lw, lh = round(W * 0.6), round(logo.height * W * 0.6 / logo.width)
                logo = logo.resize((lw, lh), Image.LANCZOS)

                def draw(img, y, logo=logo):
                    img.alpha_composite(logo, (round((W - logo.width) / 2), round(y)))

                items.append((lh + min(W, H) * 0.03, draw))
        total = sum(h for h, _ in items)
        img = Image.new("RGBA", (W, math.ceil(total) + 4), (0, 0, 0, 0))
        y = 0.0
        mid = None
        for i, (h, draw) in enumerate(items):
            if draw:
                draw(img, y)
            if i == end_mid:
                mid = y + h / 2
            y += h
        return img, mid


def credits(src, out):
    from PIL import Image

    out = pathlib.Path(out)
    src = pathlib.Path(src)
    project = src if src.is_dir() else src.parent
    spec = project / "credits.txt" if src.is_dir() else src
    if not spec.is_file():
        fail("credits: push a credits.txt (see prod tools credits)")
    try:
        rows = parse(spec.read_text(encoding="utf-8"))
    except ValueError as e:
        fail(f"credits: {e}")
    aspect = os.environ.get("ASPECT", "16:9").strip() or "16:9"
    if aspect not in SIZES:
        fail(f"ASPECT must be one of {', '.join(SIZES)}: {aspect}")
    W, H = SIZES[aspect]
    fps = int(env_float("FPS", 30, 12, 60))
    hold = env_float("HOLD", 3, 0, 20)
    theme = os.environ.get("THEME", "dark").strip().lower() or "dark"
    if theme not in ("dark", "light"):
        fail(f"THEME must be dark or light: {theme}")
    import prod_layout as pl

    brand_colour = pl.brand()[0]
    ink = (245, 245, 245) if theme == "dark" else (24, 24, 24)
    accent = brand_colour or ((255, 196, 0) if theme == "dark" else (200, 60, 30))
    bg = os.environ.get("BG", "").strip() or (
        "#101010" if theme == "dark" else "#f4f1ea"
    )
    t0 = time.time()
    try:
        roll, end_mid = Roll(W, H, ink, accent, project).render(rows)
    except ValueError as e:
        fail(f"credits: {e}")
    # the roll starts just under the frame and goes up until its end (or the end line's
    # middle reaches the frame's middle)
    stop = (H / 2 - end_mid) if end_mid is not None else -roll.height
    scroll = H - stop
    raw = os.environ.get("SECONDS", "auto").strip().lower() or "auto"
    want = scroll / (H / 9) if raw == "auto" else env_float("SECONDS", 20, 3, 600)
    step, roll_s = frames_per_step(scroll, want, fps)
    tail = hold if end_mid is not None else 0.0
    fade = 1.0 if end_mid is not None else 0.0
    total = roll_s + tail + fade
    sound = (
        sorted(
            p
            for p in project.iterdir()
            if p.suffix.lower() in AUDIO and not p.name.startswith(".")
        )
        if src.is_dir()
        else []
    )
    with tempfile.TemporaryDirectory() as tmp:
        png = pathlib.Path(tmp) / "roll.png"
        roll.save(png)
        y = f"max({H}-floor(n*{step:.6f}),{stop:.0f})"
        over = f"overlay=x=0:y='{y}':eval=frame"
        fade_f = f",fade=t=out:st={total - fade:.3f}:d={fade:.3f}" if fade else ""
        if re.fullmatch(r"#[0-9A-Fa-f]{6}", bg):
            bg_in = [
                "-f",
                "lavfi",
                "-i",
                f"color=c=0x{bg[1:]}:s={W}x{H}:r={fps}:d={total:.3f}",
            ]
            bg_fit = "null"
        else:
            p = project / bg
            if p.suffix.lower() in IMAGE and p.is_file():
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
            elif p.suffix.lower() in VIDEO and p.is_file():
                bg_in = ["-stream_loop", "-1", "-t", f"{total:.3f}", "-i", str(p)]
            else:
                fail(f"BG must be #RRGGBB or a picture or video in the project: {bg}")
            bg_fit = f"scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},setsar=1,fps={fps}"
        graph = f"[0:v]{bg_fit}[bg];[1:v]format=rgba[r];[bg][r]{over}{fade_f},format=yuv420p[v]"
        audio = []
        if sound:
            audio = ["-i", str(sound[0]), "-map", "2:a", "-af",
                     f"afade=t=out:st={max(0, total - 2):.3f}:d=2", "-c:a", "aac", "-b:a", "192k"]  # fmt: skip
        dest = out / "credits.mp4"
        ffmpeg(*bg_in, "-loop", "1", "-framerate", str(fps), "-t", f"{total:.3f}", "-i", png,
               *audio[:2], "-filter_complex", graph, "-map", "[v]", *audio[2:],
               "-t", f"{total:.3f}", "-c:v", "libx264", "-crf", "16", "-preset", "medium",
               "-movflags", "+faststart", dest)  # fmt: skip
        alpha_fade = (
            f",fade=t=out:st={total - fade:.3f}:d={fade:.3f}:alpha=1" if fade else ""
        )
        ffmpeg("-f", "lavfi", "-i", f"color=c=black@0.0:s={W}x{H}:r={fps}:d={total:.3f},format=rgba",
               "-loop", "1", "-framerate", str(fps), "-t", f"{total:.3f}", "-i", png,
               "-filter_complex", f"[0:v]format=rgba[bg];[1:v]format=rgba[r];[bg][r]{over}:format=auto{alpha_fade},format=yuva444p10le[v]",
               "-map", "[v]", "-t", f"{total:.3f}", "-c:v", "prores_ks", "-profile:v", "4444",
               "-pix_fmt", "yuva444p10le", out / "credits_alpha.mov")  # fmt: skip
    sheet_h = 1600
    small = (
        roll.resize((max(1, round(W * sheet_h / max(roll.height, 1) / 1)), sheet_h))
        if roll.height > sheet_h
        else roll
    )
    back = Image.new(
        "RGBA",
        small.size,
        (*pl.hex_rgb(bg, "BG"), 255) if bg.startswith("#") else (40, 40, 40, 255),
    )
    back.alpha_composite(small)
    back.convert("RGB").save(out / "credits_check.jpg", quality=88)
    music = f", music {sound[0].name}" if sound else ""
    print(f"credits: {len(rows)} rows, {roll_s:.1f}s roll + {tail:.0f}s hold, {W}x{H}{music} "
          f"-> credits.mp4, credits_alpha.mov in {time.time() - t0:.0f}s", flush=True)  # fmt: skip
