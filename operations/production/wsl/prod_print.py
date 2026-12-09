"""prod-ai print: print-ready files from pictures or PDF pages, for a print
shop: CMYK colours, bleed (extra picture past the cut), crop marks and a
check of sharpness and colour (offline; Pillow with littleCMS, Ghostscript
for PDF input).

  prod-ai print <project-folder> <out>

Settings:
  SIZE=A4          the finished (cut) size: A0-A6, card (90x55 mm, Thai name
                   card), card-eu (85x55), postcard (4x6 in), letter, 50x70
                   (cm poster), or your own: 600x900mm, 30x40cm, 18x24in
  ORIENT=auto      portrait or landscape; auto follows each picture
  BLEED=3          mm of picture past the cut on every side (0-10)
  SAFE=5           mm inside the cut to keep text away from (shown on the
                   proof only)
  DPI=300          pixels per inch of the print file (150-600)
  FIT=auto         how the picture fills the page:
                     cover   fill page and bleed, cut the overflow from the
                             middle out (for a picture made with bleed, or
                             a photo)
                     mirror  the picture is the cut size; the bleed is its
                             edges mirrored (for a design made without bleed)
                     contain the whole picture inside the cut, white around
                   auto: cover if the picture already has the page-plus-bleed
                   shape, mirror if it has the page shape, else cover
  PAPER=coated     the colour profile: coated (FOGRA39, ISO Coated v2: art
                   paper, most shops), uncoated (FOGRA29: offset, writing
                   paper), newsprint (IFRA26); or PROFILE=shop.icc pushed into
                   the project (the profile the shop gives you)
  INTENT=relative  relative (colours kept exact where paper can print them)
                   or perceptual (the whole picture eased into the paper's
                   range; smoother for vivid pictures)
  MARKS=1          crop marks outside the bleed in the PDF; MARKS=0 for
                   shops and online printers that want the page and bleed
                   only

Input: pictures (PNG, JPG, TIFF, WebP; transparency becomes white paper) and
PDF files (every page, rendered at DPI; a PDF with a bleed box is read with
its bleed).

Output per file: <name>_print.pdf (CMYK, the profile embedded, trim and
bleed boxes set), <name>_print.tif (CMYK, page plus bleed, no marks, for
shops that take pictures), <name>_proof.jpg (screen | paper | colour shift,
with the cut line in red and the safe area in blue) and print.txt (the check,
and a line in Thai to send to the shop).
"""

import io
import os
import pathlib
import re
import subprocess
import sys
import tempfile
import zlib

import numpy as np
from PIL import Image, ImageCms, ImageDraw, ImageFont, ImageOps

from prod_ai import IMAGE, inputs

Image.MAX_IMAGE_PIXELS = 400_000_000  # big posters at 300 dpi; our own files
ICC = pathlib.Path("/usr/share/color/icc/colord")
PAPERS = {
    "coated": ("FOGRA39L_coated.icc", "FOGRA39", "FOGRA39 coated (ISO Coated v2)"),
    "uncoated": (
        "FOGRA29L_uncoated.icc",
        "FOGRA29",
        "FOGRA29 uncoated (ISO Uncoated)",
    ),
    "newsprint": ("IFRA26S_2004_newsprint.icc", "IFRA26", "IFRA26 newsprint"),
}
MM = 72 / 25.4  # PDF points per mm
SIZES = {  # name: (width, height) in mm, portrait
    "a0": (841, 1189),
    "a1": (594, 841),
    "a2": (420, 594),
    "a3": (297, 420),
    "a4": (210, 297),
    "a5": (148, 210),
    "a6": (105, 148),
    "card": (55, 90),
    "card-eu": (55, 85),
    "postcard": (101.6, 152.4),
    "letter": (215.9, 279.4),
    "50x70": (500, 700),
}
MAX_PIXELS = 120_000_000  # a larger page gets a lower DPI (memory on WSL)
FONT = "/usr/share/fonts/truetype/noto/NotoSans-Regular.ttf"


# ---------------------------------------------------------------- settings


def env_float(key, default, lo, hi):
    raw = os.environ.get(key, "").strip()
    if not raw:
        return default
    try:
        value = float(raw)
    except ValueError:
        sys.exit(f"{key}={raw}: give a number")
    if not lo <= value <= hi:
        sys.exit(f"{key}={raw}: give {lo:g}-{hi:g}")
    return value


def page_size(raw):
    """SIZE -> (label, width mm, height mm), portrait (short side first)."""
    name = (raw or "A4").strip().lower()
    if name in SIZES:
        w, h = SIZES[name]
        return raw.strip() if raw else "A4", w, h
    m = re.fullmatch(r"(\d+(?:\.\d+)?)x(\d+(?:\.\d+)?)(mm|cm|in)", name)
    if not m:
        sys.exit(
            f"SIZE={raw}: give A0-A6, card, card-eu, postcard, letter, 50x70, "
            "or your own like 600x900mm, 30x40cm, 18x24in"
        )
    unit = {"mm": 1, "cm": 10, "in": 25.4}[m.group(3)]
    w, h = float(m.group(1)) * unit, float(m.group(2)) * unit
    if not (20 <= min(w, h) and max(w, h) <= 3000):
        sys.exit(f"SIZE={raw}: between 20 mm and 3 m a side")
    return raw.strip(), min(w, h), max(w, h)


def paper_profile(src):
    """(profile object, icc bytes, short id, description) for the output."""
    custom = os.environ.get("PROFILE", "").strip()
    if custom:
        path = (src if src.is_dir() else src.parent) / custom
        if not path.is_file() or "/" in custom:
            sys.exit(f"PROFILE={custom}: push the .icc file into the project first")
        data = path.read_bytes()
        prof = ImageCms.ImageCmsProfile(io.BytesIO(data))
        if prof.profile.xcolor_space.strip() != "CMYK":
            sys.exit(f"PROFILE={custom}: not a CMYK printing profile")
        desc = ImageCms.getProfileDescription(prof).strip() or path.stem
        return prof, data, path.stem, desc
    paper = os.environ.get("PAPER", "coated").strip().lower() or "coated"
    if paper not in PAPERS:
        sys.exit(f"PAPER={paper}: coated, uncoated or newsprint (or PROFILE=shop.icc)")
    file, ident, desc = PAPERS[paper]
    data = (ICC / file).read_bytes()
    return ImageCms.ImageCmsProfile(io.BytesIO(data)), data, ident, desc


# ---------------------------------------------------------------- reading


SRGB = ImageCms.createProfile("sRGB")
LAB = ImageCms.createProfile("LAB")


def to_rgb(img, cmyk_profile):
    """Any picture -> 8-bit sRGB on white paper, using its own profile."""
    img = ImageOps.exif_transpose(img)
    icc = img.info.get("icc_profile")
    if img.mode in ("RGBA", "LA", "PA") or (
        img.mode == "P" and "transparency" in img.info
    ):
        rgba = img.convert("RGBA")
        white = Image.new("RGBA", rgba.size, (255, 255, 255, 255))
        img = Image.alpha_composite(white, rgba).convert("RGB")
    elif img.mode == "CMYK":
        source = ImageCms.ImageCmsProfile(io.BytesIO(icc)) if icc else cmyk_profile
        return ImageCms.profileToProfile(
            img,
            source,
            SRGB,
            outputMode="RGB",
            renderingIntent=ImageCms.Intent.RELATIVE_COLORIMETRIC,
        )
    elif img.mode != "RGB":
        img = img.convert("RGB")
    if icc:
        try:
            source = ImageCms.ImageCmsProfile(io.BytesIO(icc))
            if source.profile.xcolor_space.strip() == "RGB":
                img = ImageCms.profileToProfile(img, source, SRGB, outputMode="RGB")
        except (OSError, ImageCms.PyCMSError):
            print("  its colour profile could not be read; taken as sRGB")
    return img


def pages(path, dpi, tmp):
    """[(label, RGB-or-other picture)] for one input file."""
    if path.suffix.lower() == ".pdf":
        out = pathlib.Path(tmp, path.stem)
        out.mkdir()
        subprocess.run(
            [
                "gs",
                "-q",
                "-dSAFER",
                "-dBATCH",
                "-dNOPAUSE",
                "-dUseBleedBox",
                "-sDEVICE=png16m",
                f"-r{dpi:g}",
                "-dTextAlphaBits=4",
                "-dGraphicsAlphaBits=4",
                f"-sOutputFile={out}/p%03d.png",
                str(path),
            ],
            check=True,
        )
        files = sorted(out.glob("p*.png"))
        if not files:
            sys.exit(f"{path.name}: Ghostscript rendered no pages")
        return [(f"page {i}", Image.open(f)) for i, f in enumerate(files, 1)]
    return [("", Image.open(path))]


# ---------------------------------------------------------------- layout


def close(a, b, tol):
    return abs(a / b - 1) <= tol


def cover(img, w, h):
    """Scale to cover w x h, cut the overflow from the middle out."""
    sw, sh = img.size
    scale = max(w / sw, h / sh)
    rw, rh = max(w, round(sw * scale)), max(h, round(sh * scale))
    img = img.resize((rw, rh), Image.LANCZOS)
    x, y = (rw - w) // 2, (rh - h) // 2
    return img.crop((x, y, x + w, y + h)), scale


def lay_out(img, fit, trim_px, bleed_px):
    """The page plus bleed in RGB, the fit used, the source scale, and the
    share of the picture cut off to fit the page shape (width, height)."""
    tw, th = trim_px
    bw, bh = tw + 2 * bleed_px, th + 2 * bleed_px
    sw, sh = img.size
    if fit == "auto":
        if bleed_px and close(sw / sh, bw / bh, 0.004):
            fit = "cover"
        elif close(sw / sh, tw / th, 0.015):
            fit = "mirror" if bleed_px else "cover"
        else:
            fit = "cover"
    if fit == "cover":
        page, scale = cover(img, bw, bh)
        lost = (1 - bw / (sw * scale), 1 - bh / (sh * scale))
        return page, fit, scale, lost
    if fit == "mirror":
        inner, scale = cover(img, tw, th)
        arr = np.asarray(inner)
        if bleed_px:
            arr = np.pad(
                arr, ((bleed_px,) * 2, (bleed_px,) * 2, (0, 0)), mode="symmetric"
            )
        lost = (1 - tw / (sw * scale), 1 - th / (sh * scale))
        return Image.fromarray(arr), fit, scale, lost
    if fit == "contain":
        scale = min(tw / sw, th / sh)
        rw, rh = round(sw * scale), round(sh * scale)
        page = Image.new("RGB", (bw, bh), (255, 255, 255))
        page.paste(
            img.resize((rw, rh), Image.LANCZOS), ((bw - rw) // 2, (bh - rh) // 2)
        )
        return page, fit, scale, (0, 0)
    sys.exit(f"FIT={fit}: auto, cover, mirror or contain")


# ---------------------------------------------------------------- PDF


def pdf_page_objects(cmyk, icc_ref, trim_mm, bleed_mm, marks, first_id):
    """The objects of one page: (page dict id, [(id, bytes)])."""
    bw, bh = cmyk.size
    tw, th = trim_mm
    margin = bleed_mm + (9 if marks else 0)  # room for the marks outside the bleed
    media = ((tw + 2 * margin) * MM, (th + 2 * margin) * MM)
    o = margin * MM
    b = bleed_mm * MM
    trim = (o, o, o + tw * MM, o + th * MM)
    bleed = (o - b, o - b, trim[2] + b, trim[3] + b)
    image_id, content_id, page_id = first_id, first_id + 1, first_id + 2
    data = zlib.compress(cmyk.tobytes(), 6)
    image = (
        (
            f"<< /Type /XObject /Subtype /Image /Width {bw} /Height {bh} "
            f"/ColorSpace [/ICCBased {icc_ref} 0 R] /BitsPerComponent 8 "
            f"/Interpolate false /Filter /FlateDecode /Length {len(data)} >>\nstream\n"
        ).encode()
        + data
        + b"\nendstream"
    )
    ops = [
        "q",
        f"{bleed[2] - bleed[0]:.3f} 0 0 {bleed[3] - bleed[1]:.3f} {bleed[0]:.3f} {bleed[1]:.3f} cm",
        "/Im0 Do",
        "Q",
    ]
    if marks:
        # registration black (all four inks), 0.25 pt, from 1 mm outside the
        # bleed, 5 mm long, in line with each cut
        ops += ["q", "0.25 w", "1 1 1 1 K"]
        start, end = b + 1 * MM, b + 6 * MM
        for x in (trim[0], trim[2]):
            for y, sign in ((trim[1], -1), (trim[3], 1)):
                ops.append(
                    f"{x:.3f} {y + sign * start:.3f} m {x:.3f} {y + sign * end:.3f} l S"
                )
        for y in (trim[1], trim[3]):
            for x, sign in ((trim[0], -1), (trim[2], 1)):
                ops.append(
                    f"{x + sign * start:.3f} {y:.3f} m {x + sign * end:.3f} {y:.3f} l S"
                )
        ops.append("Q")
    content = zlib.compress("\n".join(ops).encode())
    content_obj = (
        f"<< /Filter /FlateDecode /Length {len(content)} >>\nstream\n".encode()
        + content
        + b"\nendstream"
    )
    box = lambda r: "[" + " ".join(f"{v:.3f}" for v in r) + "]"  # noqa: E731
    page = (
        f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 {media[0]:.3f} {media[1]:.3f}] "
        f"/BleedBox {box(bleed)} /TrimBox {box(trim)} "
        f"/Resources << /XObject << /Im0 {image_id} 0 R >> >> "
        f"/Contents {content_id} 0 R >>"
    ).encode()
    return page_id, [(image_id, image), (content_id, content_obj), (page_id, page)]


def write_pdf(
    path, pages_cmyk, icc_bytes, ident, desc, trim_list, bleed_mm, marks, title
):
    """A CMYK PDF: one page per picture, the output profile embedded once
    (image colour space and output intent), trim and bleed boxes set."""
    icc_data = zlib.compress(icc_bytes)
    objs = {
        3: (
            f"<< /N 4 /Alternate /DeviceCMYK /Filter /FlateDecode /Length {len(icc_data)} >>\nstream\n".encode()
            + icc_data
            + b"\nendstream"
        ),
        4: (
            f"<< /Type /OutputIntent /S /GTS_PDFX /OutputConditionIdentifier ({ident}) "
            f"/Info ({desc}) /DestOutputProfile 3 0 R >>"
        ).encode(),
        5: f"<< /Title ({title}) /Producer (prod print) >>".encode(),
    }
    kids, next_id = [], 6
    for cmyk, trim_mm in zip(pages_cmyk, trim_list):
        page_id, parts = pdf_page_objects(cmyk, 3, trim_mm, bleed_mm, marks, next_id)
        kids.append(page_id)
        objs.update(parts)
        next_id += 3
    objs[1] = b"<< /Type /Catalog /Pages 2 0 R /OutputIntents [4 0 R] >>"
    objs[2] = (
        f"<< /Type /Pages /Kids [{' '.join(f'{k} 0 R' for k in kids)}] /Count {len(kids)} >>"
    ).encode()
    out = bytearray(b"%PDF-1.6\n%\xe2\xe3\xcf\xd3\n")
    offsets = {}
    for i in sorted(objs):
        offsets[i] = len(out)
        out += f"{i} 0 obj\n".encode() + objs[i] + b"\nendobj\n"
    xref = len(out)
    count = max(objs) + 1
    out += f"xref\n0 {count}\n0000000000 65535 f \n".encode()
    for i in range(1, count):
        out += f"{offsets[i]:010d} 00000 n \n".encode()
    out += (
        f"trailer\n<< /Size {count} /Root 1 0 R /Info 5 0 R >>\nstartxref\n{xref}\n%%EOF\n"
    ).encode()
    path.write_bytes(bytes(out))


# ---------------------------------------------------------------- proof


def lab(img, profile, mode):
    t = ImageCms.buildTransform(
        profile,
        LAB,
        mode,
        "LAB",
        renderingIntent=ImageCms.Intent.RELATIVE_COLORIMETRIC,
    )
    a = np.asarray(ImageCms.applyTransform(img, t), dtype=np.float32)
    return np.stack([a[..., 0] * 100 / 255, a[..., 1] - 128, a[..., 2] - 128], -1)


def proof(rgb, cmyk, profile, trim_px, bleed_px, safe_px, dest):
    """screen | paper | colour shift, about 900 px tall each, with the cut
    line (red) and the safe area (blue); returns (share shifted, worst ink)."""
    long_side = 900
    scale = long_side / max(rgb.size)
    size = (max(1, round(rgb.width * scale)), max(1, round(rgb.height * scale)))
    small_rgb = rgb.resize(size, Image.LANCZOS)
    small_cmyk = cmyk.resize(size, Image.BOX)
    paper = ImageCms.profileToProfile(
        small_cmyk,
        profile,
        SRGB,
        outputMode="RGB",
        renderingIntent=ImageCms.Intent.ABSOLUTE_COLORIMETRIC,
    )
    de = np.linalg.norm(
        lab(small_rgb, SRGB, "RGB") - lab(small_cmyk, profile, "CMYK"), axis=-1
    )
    shifted = de > 10  # a change most people see side by side
    grey = np.asarray(small_rgb.convert("L"), dtype=np.float32)[..., None] * 0.35 + 140
    shift = np.repeat(grey, 3, -1)
    shift[shifted] = (230, 0, 160)
    shift = Image.fromarray(shift.astype(np.uint8))
    ink = np.asarray(cmyk, dtype=np.float32).sum(-1) * 100 / 255
    worst_ink = float(np.percentile(ink, 99.9))
    panels = [small_rgb, paper, shift]
    tw, th = trim_px
    for p in panels:
        d = ImageDraw.Draw(p)
        f = lambda v: round(v * scale)  # noqa: E731
        d.rectangle(
            [f(bleed_px), f(bleed_px), f(bleed_px + tw) - 1, f(bleed_px + th) - 1],
            outline=(230, 30, 30),
            width=2,
        )
        s = bleed_px + safe_px
        d.rectangle(
            [
                f(s),
                f(s),
                f(bleed_px + tw - safe_px) - 1,
                f(bleed_px + th - safe_px) - 1,
            ],
            outline=(30, 110, 230),
            width=1,
        )
    gap, label_h = 16, 34
    sheet = Image.new(
        "RGB", (size[0] * 3 + gap * 4, size[1] + label_h + gap * 2), (245, 245, 245)
    )
    try:
        font = ImageFont.truetype(FONT, 20)
    except OSError:
        font = ImageFont.load_default()
    d = ImageDraw.Draw(sheet)
    for i, (p, name) in enumerate(zip(panels, ("screen", "paper", "colour shift"))):
        x = gap + i * (size[0] + gap)
        sheet.paste(p, (x, gap + label_h))
        d.text((x, gap), name, fill=(40, 40, 40), font=font)
    sheet.save(dest, quality=88)
    return float(shifted.mean()), worst_ink


# ---------------------------------------------------------------- main


def to_px(mm, dpi):
    return round(mm / 25.4 * dpi)


def fmt_mm(v):
    return f"{v:g}" if abs(v - round(v)) < 0.05 else f"{v:.1f}"


def print_files(src, out):
    src, out = pathlib.Path(src), pathlib.Path(out)
    label, short, long_ = page_size(os.environ.get("SIZE", ""))
    orient = os.environ.get("ORIENT", "auto").strip().lower() or "auto"
    if orient not in ("auto", "portrait", "landscape"):
        sys.exit(f"ORIENT={orient}: auto, portrait or landscape")
    bleed = env_float("BLEED", 3, 0, 10)
    safe = env_float("SAFE", 5, 0, 30)
    dpi_wanted = env_float("DPI", 300, 150, 600)
    fit_wanted = os.environ.get("FIT", "auto").strip().lower() or "auto"
    if fit_wanted not in ("auto", "cover", "mirror", "contain"):
        sys.exit(f"FIT={fit_wanted}: auto, cover, mirror or contain")
    marks = os.environ.get("MARKS", "1").strip() not in ("0", "no", "off")
    intent_name = os.environ.get("INTENT", "relative").strip().lower() or "relative"
    intents = {
        "relative": ImageCms.Intent.RELATIVE_COLORIMETRIC,
        "perceptual": ImageCms.Intent.PERCEPTUAL,
    }
    if intent_name not in intents:
        sys.exit(f"INTENT={intent_name}: relative or perceptual")
    profile, icc_bytes, ident, desc = paper_profile(src)
    to_cmyk = ImageCms.buildTransform(
        SRGB,
        profile,
        "RGB",
        "CMYK",
        renderingIntent=intents[intent_name],
        flags=ImageCms.Flags.BLACKPOINTCOMPENSATION,
    )
    files = inputs(src, IMAGE | {".pdf"})
    log, warnings, dpis = [], 0, []
    log.append(
        f"prod print: SIZE={label} ({fmt_mm(short)}x{fmt_mm(long_)} mm), BLEED={bleed:g} mm, "
        f"DPI={dpi_wanted:g}, FIT={fit_wanted}, {desc}, INTENT={intent_name}, MARKS={int(marks)}"
    )
    print(log[0])
    with tempfile.TemporaryDirectory() as tmp:
        for path in files:
            rendered, trims, cmyks, notes = [], [], [], []
            for page_label, img in pages(path, dpi_wanted, tmp):
                name = path.name + (f" {page_label}" if page_label else "")
                rgb = to_rgb(img, profile)
                portrait = rgb.height >= rgb.width
                if orient != "auto":
                    portrait = orient == "portrait"
                tw_mm, th_mm = (short, long_) if portrait else (long_, short)
                dpi = dpi_wanted
                bw_mm, bh_mm = tw_mm + 2 * bleed, th_mm + 2 * bleed
                if (bw_mm * bh_mm) * (dpi / 25.4) ** 2 > MAX_PIXELS:
                    dpi = int((MAX_PIXELS / (bw_mm * bh_mm)) ** 0.5 * 25.4)
                    notes.append(
                        f"  {dpi} dpi instead of {dpi_wanted:g} (a page this big; fine from viewing distance)"
                    )
                dpis.append(dpi)
                trim_px = (to_px(tw_mm, dpi), to_px(th_mm, dpi))
                bleed_px = to_px(bleed, dpi)
                page, fit, scale, lost = lay_out(rgb, fit_wanted, trim_px, bleed_px)
                ppi = dpi / scale if scale else 0
                sharp = (
                    "good"
                    if ppi >= 250
                    else "fine from a step back (posters)"
                    if ppi >= 150
                    else "LOW: will look soft or blocky; run prod ai upscale on it first"
                )
                if ppi < 150:
                    warnings += 1
                cmyk = ImageCms.applyTransform(page, to_cmyk)
                rendered.append(page)
                cmyks.append(cmyk)
                trims.append((tw_mm, th_mm))
                stem = path.stem + (f"_p{len(rendered)}" if page_label else "")
                share, ink = proof(
                    page,
                    cmyk,
                    profile,
                    trim_px,
                    bleed_px,
                    to_px(safe, dpi),
                    out / f"{stem}_proof.jpg",
                )
                cmyk.save(
                    out / f"{stem}_print.tif",
                    compression="tiff_lzw",
                    dpi=(dpi, dpi),
                    icc_profile=icc_bytes,
                )
                fit_note = {
                    "cover": "fills page and bleed",
                    "mirror": "the picture is the page; the bleed is its edges mirrored",
                    "contain": "the whole picture inside the cut, white around",
                }[fit]
                lines = [
                    (
                        f"{name} -> {'portrait' if portrait else 'landscape'} {fmt_mm(tw_mm)}x{fmt_mm(th_mm)} mm"
                        f" + {bleed:g} mm bleed, {page.width}x{page.height} px at {dpi:g} dpi"
                    ),
                    f"  fit: {fit} ({fit_note})",
                ]
                if fit == "cover" and max(lost) > 0.02:
                    side = "left and right" if lost[0] > lost[1] else "top and bottom"
                    lines.append(
                        f"  {max(lost) * 100:.0f}% of the picture is cut off at the {side}"
                        " (picture and page differ in shape); FIT=contain keeps it all"
                    )
                    if max(lost) > 0.1:
                        warnings += 1
                elif fit == "mirror" and max(lost) > 0.005:
                    lines.append(
                        f"  {max(lost) * 100:.1f}% trimmed to match the page shape"
                    )
                lines.append(f"  sharpness: {ppi:.0f} ppi from the picture: {sharp}")
                vivid = (
                    "; vivid colours (bright blue, green, orange) print duller: see the pink in the proof"
                    if share > 0.03
                    else ""
                )
                lines.append(
                    f"  colour: {share * 100:.1f}% of the picture changes colour noticeably{vivid};"
                    f" ink at most {ink:.0f}%"
                )
                lines += notes
                notes = []
                for line in lines:
                    print(line)
                log += lines
            pdf = out / f"{path.stem}_print.pdf"
            write_pdf(
                pdf, cmyks, icc_bytes, ident, desc, trims, bleed, marks, path.stem
            )
            each = "_pN" if len(cmyks) > 1 else ""
            log.append(
                f"  files: {pdf.name} ({len(cmyks)} page{'s' if len(cmyks) > 1 else ''}),"
                f" {path.stem}{each}_print.tif, {path.stem}{each}_proof.jpg"
            )
            print(log[-1])
    w0, h0 = short, long_
    shop = (
        f"for the print shop: ไฟล์ PDF ขนาด {label} ({fmt_mm(w0)}x{fmt_mm(h0)} มม.)"
        f"{f' เผื่อตัดตก {bleed:g} มม.' if bleed else ' ไม่มีเผื่อตัดตก'}"
        f"{' มีครอปมาร์ก' if marks else ''} สี CMYK โปรไฟล์ {desc} {min(dpis):g} dpi"
    )
    log += ["", shop]
    (out / "print.txt").write_text("\n".join(log) + "\n", encoding="utf-8")
    print(shop)
    print(
        f"done: {len(files)} file(s); check <name>_proof.jpg (red = cut, blue = keep text inside)"
        + (f"; {warnings} warning(s) above" if warnings else "")
    )
