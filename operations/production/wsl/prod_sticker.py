"""prod-ai sticker: a sticker pack from character pictures, ready for LINE Creators Market.

Push one picture per sticker (drawings, prod gen, prod sketch or prod lora pictures;
named so they sort in order: 01.png, 02.png ...). Each is cut out (BiRefNet, MIT; a
picture that is already transparent keeps its own edges), gets a white die-cut edge and,
when stickers.txt gives it one, a word or two in big outlined letters:

  01.png: สวัสดี
  02.png: ขอบคุณนะ
  03.png: โอเค!

Settings:
  OUTLINE=8      the white edge, in pixels at LINE size (0: none)
  TEXT=bottom    where the words go: bottom or top
  FONT=mali      mali, itim, sarabun or kanit (Thai, SIL OFL); or a pushed .ttf
  INK=#3A2E2A    the letters' colour (they get a white edge too)
  CUT=auto       auto (cut out unless already transparent), 1 (always), 0 (never)
Output:
  line/01.png ... (at most 370x320, even sizes, 10 px clear around, transparent, under 1 MB),
  line/main.png (240x240) and line/tab.png (96x74) from the first, and line_stickers.zip
  (the files LINE Creators Market takes in one upload; a LINE set has 8, 16, 24, 32 or 40),
  telegram/01.png ... (512 px on the long side), whatsapp/01.webp ... (512x512, under
  100 KB) with whatsapp/tray.png (96x96; more than 30 stickers: whatsapp/pack1/, pack2/ ...,
  as a WhatsApp pack holds 3 to 30), and stickers_sheet.jpg (all of them on a chat
  background, to check the edges).
"""

import math
import os
import pathlib
import re
import sys
import time
import zipfile

PICTURE = {".png", ".jpg", ".jpeg", ".webp"}
LINE_MAX = (370, 320)
LINE_SETS = (8, 16, 24, 32, 40)
MARGIN = 10  # LINE asks for about 10 px clear around the art
TXT = "stickers.txt"
WHATSAPP_MOST = 30  # stickers in one WhatsApp pack


def fail(msg):
    sys.exit(f"sticker: {msg}")


def env_int(key, default, lo, hi):
    raw = os.environ.get(key, "").strip()
    try:
        v = int(raw) if raw else default
    except ValueError:
        fail(f"{key} must be a whole number: {raw}")
    if not lo <= v <= hi:
        fail(f"{key} must be {lo}-{hi}: {raw}")
    return v


def captions(text, names):
    """stickers.txt: '<picture>: words' per line -> {picture: words}."""
    out = {}
    for n, raw in enumerate(text.splitlines(), 1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        name, sep, words = line.partition(":")
        name = name.strip()
        if not sep or not words.strip():
            fail(f"{TXT} line {n}: '<picture>: words' (01.png: สวัสดี)")
        if name not in names:
            fail(f"{TXT} line {n}: no picture {name} pushed")
        out[name] = words.strip()
    return out


def even_up(v):
    return v + (v % 2)


def fit_line(w, h):
    """The sticker's size: the art (w x h) with MARGIN around, at most 370x320, even."""
    k = min(1.0, (LINE_MAX[0] - 2 * MARGIN) / w, (LINE_MAX[1] - 2 * MARGIN) / h)
    aw, ah = max(1, round(w * k)), max(1, round(h * k))
    return (
        min(LINE_MAX[0], even_up(aw + 2 * MARGIN)),
        min(LINE_MAX[1], even_up(ah + 2 * MARGIN)),
        (aw, ah),
    )


# ---------- the picture ----------


def cut_out(img, mode, session_box):
    """The art on transparent: its own alpha when it has one (mode auto), else BiRefNet."""
    from PIL import Image

    has_alpha = img.mode in ("RGBA", "LA", "PA") or "transparency" in img.info
    if has_alpha:
        rgba = img.convert("RGBA")
        if mode != "1" and rgba.getchannel("A").getextrema()[0] < 250:
            return rgba
    if mode == "0":
        return img.convert("RGBA")
    if session_box[0] is None:
        from rembg import new_session

        session_box[0] = new_session("birefnet-general")
    from rembg import remove

    out = remove(img.convert("RGB"), session=session_box[0])
    return out if isinstance(out, Image.Image) else Image.open(out)


def trim(rgba):
    box = rgba.getchannel("A").point(lambda v: 255 if v > 8 else 0).getbbox()
    if not box:
        fail("a picture came out empty after the cut-out (nothing found in it)")
    return rgba.crop(box)


def with_edge(rgba, px):
    """A white die-cut edge `px` wide around the art (on a canvas grown to hold it)."""
    from PIL import Image, ImageFilter

    if px <= 0:
        return rgba
    pad = px + 2
    big = Image.new("RGBA", (rgba.width + 2 * pad, rgba.height + 2 * pad), (0, 0, 0, 0))
    big.alpha_composite(rgba, (pad, pad))
    a = big.getchannel("A").point(lambda v: 255 if v > 40 else 0)
    grown = a.filter(ImageFilter.MaxFilter(2 * px + 1)).filter(
        ImageFilter.GaussianBlur(0.8)
    )
    edge = Image.new("RGBA", big.size, (255, 255, 255, 0))
    edge.putalpha(grown)
    edge.alpha_composite(big)
    return edge


def with_words(rgba, words, place, face, ink, pl):
    """Big outlined words over the bottom (or top) of the art, the canvas grown to hold them."""
    from PIL import Image, ImageDraw

    lines = pl.wrap(words, face, max(rgba.width * 1.5, face.size * 4)) or [words]
    gap = face.size * 1.12
    stroke = max(3, round(face.size * 0.14))
    tw = int(max(face.width(x) for x in lines)) + 2 * stroke + 4
    th = int(gap * len(lines) + face.size * 0.35) + 2 * stroke
    W = max(rgba.width, tw)
    overlap = int(th * 0.4)  # the words sit partly over the art, as stickers do
    H = rgba.height + th - overlap
    canvas = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    art_y = 0 if place == "bottom" else th - overlap
    canvas.alpha_composite(rgba, ((W - rgba.width) // 2, art_y))
    d = ImageDraw.Draw(canvas)
    top = H - th if place == "bottom" else 0
    for i, line in enumerate(lines):
        x = (W - face.width(line)) / 2
        y = top + stroke + face.size * (0.95 + 1.12 * i)
        for t, f in face.runs(line):
            d.text(
                (x, y),
                t,
                font=f,
                fill=(*ink, 255),
                anchor="ls",
                stroke_width=stroke,
                stroke_fill=(255, 255, 255, 255),
            )
            x += f.getlength(t)
    return canvas


def place_in(rgba, size, inner):
    from PIL import Image

    W, H = size
    art = rgba.resize(inner, Image.LANCZOS)
    canvas = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    canvas.alpha_composite(art, ((W - art.width) // 2, (H - art.height) // 2))
    return canvas


def square(rgba, side, margin):
    from PIL import Image

    k = (side - 2 * margin) / max(rgba.size)
    art = rgba.resize(
        (max(1, round(rgba.width * k)), max(1, round(rgba.height * k))), Image.LANCZOS
    )
    canvas = Image.new("RGBA", (side, side), (0, 0, 0, 0))
    canvas.alpha_composite(art, ((side - art.width) // 2, (side - art.height) // 2))
    return canvas


def boxed(rgba, size, margin):
    """The art within size, `margin` clear on every side (LINE wants see-through around it)."""
    from PIL import Image

    W, H = size
    k = min((W - 2 * margin) / rgba.width, (H - 2 * margin) / rgba.height)
    art = rgba.resize(
        (max(1, round(rgba.width * k)), max(1, round(rgba.height * k))), Image.LANCZOS
    )
    canvas = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    canvas.alpha_composite(art, ((W - art.width) // 2, (H - art.height) // 2))
    return canvas


def save_png(img, dest, most):
    img.save(dest, optimize=True)
    if dest.stat().st_size > most:
        img.quantize(256, method=2, dither=0).save(
            dest, optimize=True
        )  # fewer colours, same look
    if dest.stat().st_size > most:
        fail(f"{dest.name}: over {most // 1024} KB even with fewer colours")


def save_webp(img, dest, most):
    for q in (90, 80, 70, 60, 50, 40):
        img.save(dest, "WEBP", quality=q, method=6)
        if dest.stat().st_size <= most:
            return
    fail(f"{dest.name}: over {most // 1024} KB even at quality 40")


def sheet(stickers, dest):
    from PIL import Image

    cols = min(4, len(stickers))
    rows = -(-len(stickers) // cols)
    cell = (390, 340)
    out = Image.new(
        "RGB", (cols * cell[0], rows * cell[1]), (140, 171, 217)
    )  # a chat's blue
    for i, s in enumerate(stickers):
        x, y = (
            (i % cols) * cell[0] + (cell[0] - s.width) // 2,
            (i // cols) * cell[1] + (cell[1] - s.height) // 2,
        )
        out.paste(s, (x, y), s)
    out.save(dest, quality=90)


def sticker(src, out):
    from PIL import Image, ImageOps

    import prod_layout as pl
    from prod_manga import FALLBACK_FONT, FONT_DIR, FONT_NAMES

    src, out = pathlib.Path(src), pathlib.Path(out)
    folder = src if src.is_dir() else src.parent
    files = sorted((p for p in folder.iterdir() if p.is_file() and p.suffix.lower() in PICTURE),
                   key=lambda p: [int(t) if t.isdigit() else t.lower() for t in re.split(r"(\d+)", p.name)])  # fmt: skip
    if not files:
        fail("push one picture per sticker (01.png, 02.png ...)")
    if len(files) > 40:
        fail(f"{len(files)} pictures: a LINE set has at most 40")
    words = (
        captions(
            (folder / TXT).read_text(encoding="utf-8-sig"), {p.name for p in files}
        )
        if (folder / TXT).is_file()
        else {}
    )
    outline = env_int("OUTLINE", 8, 0, 30)
    place = os.environ.get("TEXT", "bottom").strip().lower() or "bottom"
    if place not in ("bottom", "top"):
        fail(f"TEXT must be bottom or top: {place}")
    mode = os.environ.get("CUT", "auto").strip().lower() or "auto"
    if mode not in ("auto", "0", "1"):
        fail(f"CUT must be auto, 1 or 0: {mode}")
    raw = os.environ.get("INK", "").strip() or "#3A2E2A"
    if not re.fullmatch(r"#[0-9A-Fa-f]{6}", raw):
        fail(f"INK must look like #RRGGBB: {raw}")
    ink = tuple(int(raw[i : i + 2], 16) for i in (1, 3, 5))
    want = os.environ.get("FONT", "").strip() or "mali"
    if want.lower() in FONT_NAMES and (FONT_DIR / FONT_NAMES[want.lower()]).is_file():
        font = str(FONT_DIR / FONT_NAMES[want.lower()])
    elif (folder / want).is_file() and want.lower().endswith((".ttf", ".otf")):
        font = str(folder / want)
    elif want.lower() in FONT_NAMES and pathlib.Path(FALLBACK_FONT).is_file():
        font = FALLBACK_FONT
    else:
        fail(
            f"FONT: {', '.join(FONT_NAMES)}, or a .ttf/.otf pushed into the project: {want}"
        )
    fallback = str(pl.kanit("Kanit-SemiBold.ttf"))
    for d in ("line", "telegram", "whatsapp"):
        (out / d).mkdir(exist_ok=True)
    t0 = time.time()
    # WhatsApp packs of equal size (32 -> 16 + 16), never one under the 3 a pack needs
    per_pack = math.ceil(len(files) / math.ceil(len(files) / WHATSAPP_MOST))
    session, made, art = [None], [], []
    for i, f in enumerate(files, 1):
        img = ImageOps.exif_transpose(Image.open(f))
        rgba = trim(cut_out(img, mode, session))
        work = 900 / max(
            rgba.size
        )  # drawn big, made small last: clean edges and letters
        rgba = rgba.resize(
            (max(1, round(rgba.width * work)), max(1, round(rgba.height * work))),
            Image.LANCZOS,
        )
        scale = 900 / 340  # the edge and letters are set at LINE size
        if f.name in words:
            face = pl.Face(font, round(72 * scale), fallback)
            rgba = with_words(rgba, words[f.name], place, face, ink, pl)
        rgba = with_edge(rgba, round(outline * scale))
        size, inner = fit_line(*rgba.size)[:2], fit_line(*rgba.size)[2]
        line = place_in(rgba, size, inner)
        save_png(line, out / "line" / f"{i:02d}.png", 1024 * 1024)
        made.append(line)
        art.append(rgba)
        tg = rgba.copy()
        k = 512 / max(tg.size)
        tg = tg.resize(
            (max(1, round(tg.width * k)), max(1, round(tg.height * k))), Image.LANCZOS
        )
        save_png(tg, out / "telegram" / f"{i:02d}.png", 512 * 1024)
        pack = (
            out
            / "whatsapp"
            / (f"pack{(i - 1) // per_pack + 1}" if len(files) > WHATSAPP_MOST else "")
        )
        pack.mkdir(exist_ok=True)
        save_webp(square(rgba, 512, 16), pack / f"{i:02d}.webp", 100 * 1024)
        if (i - 1) % per_pack == 0:  # each pack's tray: its first sticker
            save_png(square(rgba, 96, 4), pack / "tray.png", 50 * 1024)
    save_png(boxed(art[0], (240, 240), 10), out / "line" / "main.png", 1024 * 1024)
    save_png(boxed(art[0], (96, 74), 3), out / "line" / "tab.png", 1024 * 1024)
    with zipfile.ZipFile(out / "line_stickers.zip", "w", zipfile.ZIP_DEFLATED) as z:
        for p in sorted((out / "line").iterdir()):
            z.write(p, p.name)
    sheet(made, out / "stickers_sheet.jpg")
    n = len(files)
    print(
        f"{n} stickers in {time.time() - t0:.0f}s -> line_stickers.zip, telegram/, whatsapp/",
        flush=True,
    )
    if n not in LINE_SETS:
        up = next(s for s in LINE_SETS if s >= n)
        print(
            f"note: LINE takes sets of 8, 16, 24, 32 or 40; push {up - n} more for a set of {up}",
            flush=True,
        )
    if n < 3:
        print("note: WhatsApp takes packs of 3 to 30", flush=True)
