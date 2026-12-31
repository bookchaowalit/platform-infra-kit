"""prod-ai thumb: YouTube thumbnails (1280x720 JPG) from the best moments of a video.

  prod-ai thumb <input> <out>

Output per video: <name>_thumb1.jpg, _thumb2.jpg ... best first, and
<name>_thumbs.txt with the second each one comes from. An image gives one
<name>_thumb1.jpg. Frames are scored on a small copy: sharp, well lit, with
contrast, and a big face scores higher (YuNet, as prod ai reframe). A frame
that already has a line of text on it (a burned-in title or subtitle, found by
the PP-OCRv3 text detector, OpenCV, Apache 2.0, 2.4 MB, on the CPU) scores a
third: the thumbnail title would land on top of it.

The title is set one of two ways, chosen by measuring the frame:
  panel   a busy or paper-white frame (a screen recording, a document), or a
          tall one: the title on a solid panel in the brand colour or
          near-black, the frame clean beside it, cropped to its busiest part
  over    a photo with a calm side: the title large on that side (never on the
          face), on a soft shade just strong enough to read it
Two or three lines, at least 4.5:1 in contrast, clear of YouTube's time badge at
the bottom right. The logo is small, in the panel or in a calm corner; with no
calm corner it is left out. The brand kit gives the font, colour and logo.

Settings (prod ai thumb <project> KEY=VALUE):
  TITLE='text'     big text, Thai and Latin; | starts a new line (2-3 short
                   lines read best on a phone)
  COUNT=3          how many thumbnails per video (1-6)
  AT=12.5,40       use these seconds instead of choosing (COUNT is ignored)
  BRAND=<name>     brand kit in ~/art/brand/<name>/ (default: "default" if it
                   exists); LOGO=0 leaves the logo out
  STYLE=auto       panel, over, or auto (measured, see above)
  SIDE=auto        where the title goes: auto (the calm side, away from the
                   face; a panel at the left), left, right or bottom
"""

import io
import math
import os
import pathlib
import subprocess
import sys

from prod_ai import IMAGE, MODELS, VIDEO, env_int, fetch_model, inputs, video_info

W, H = 1280, 720
PPOCR_URL = (
    "https://github.com/opencv/opencv_zoo/raw/48b10fa505aeb51fbd127fc60a5c660040e823b7/"
    "models/text_detection_ppocr/text_detection_en_ppocrv3_2023may.onnx"
)
PPOCR_SHA256 = "03f550c6b406fda8bf54bd8327815f6c7e2edd98cea02348c93d879254366587"
TEXT_PENALTY = 0.35  # score of a frame with text on it, as a share
RECHECK = 12  # at least this many of the best frames are checked for text
AW = 640  # width of the copy frames are scored on
EDGE = 70  # a grey step this strong is an edge (on the small copy)
CALM = 0.08  # a side with fewer edge pixels than this may carry a title...
QUIET = 0.035  # ...when there are fewer than this right behind the words
PAPER = 0.45  # a frame with this share of white, colourless pixels is a page
READ = 64  # the smallest title size, px: 16 px when the thumbnail is 320 wide
BADGE = (W - 190, H - 92)  # YouTube's time badge covers the frame from here
MAX_BYTES = 2 * 2**20  # YouTube's old limit; small files load fast everywhere


def brand():
    """Font name, #RRGGBB colour, logo path (or None), logo size, brand folder."""
    root = pathlib.Path(os.environ.get("PROD_ROOT", pathlib.Path.home() / "art"))
    name = os.environ.get("BRAND", "default")
    d = root / "brand" / name
    kit = {"FONT_NAME": "Noto Sans Thai", "COLOR": "#FFFFFF", "LOGO_SIZE": "0.16"}
    if not d.is_dir():
        if name != "default":
            sys.exit(
                f"no brand kit {d} (add one with: prod brand {name} <logo.png> [font.ttf])"
            )
        print("brand: none (no ~/art/brand/default)")
        return kit, None, None
    for line in (
        (d / "brand.env").read_text().splitlines() if (d / "brand.env").exists() else []
    ):
        k, _, v = line.partition("=")
        if k in kit and v:
            kit[k] = v.strip().strip("'\"")
    if len(kit["COLOR"]) != 7 or not kit["COLOR"].startswith("#"):
        sys.exit(f"COLOR must look like #RRGGBB: {kit['COLOR']}")
    logo = d / "logo.png"
    use_logo = logo.is_file() and os.environ.get("LOGO", "1") != "0"
    print(f"brand: {name} ({kit['FONT_NAME']}, {kit['COLOR']})")
    return kit, logo if use_logo else None, d


def score(img, det):
    """How good a frame looks as a thumbnail, and its biggest face (x0, y0, w, h) on the copy."""
    import cv2

    grey = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    sharp = cv2.Laplacian(grey, cv2.CV_64F).var()
    mean, std = float(grey.mean()), float(grey.std())
    light = 1.0 if 45 < mean < 210 else 0.35
    contrast = min(1.0, std / 45)
    sat = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)[:, :, 1].mean() / 255
    face = None
    det.setInputSize((img.shape[1], img.shape[0]))
    _, found = det.detect(img)
    bonus = 1.0
    if found is not None and len(found):
        f = max(found, key=lambda r: r[2] * r[3])
        x, y, fw, fh = (float(v) for v in f[:4])
        inside = (
            x > 2 and y > 2 and x + fw < img.shape[1] - 2 and y + fh < img.shape[0] - 2
        )
        if inside:
            face = (x, y, fw, fh)
            share = min(fw / img.shape[1], 0.3) / 0.3
            bonus = 1.6 + 1.4 * share * float(f[-1])
    return math.log1p(sharp) * light * contrast * (0.8 + 0.4 * sat) * bonus, face


def text_detector():
    import cv2

    model = fetch_model(
        MODELS / "ppocr" / "text_detection_en_ppocrv3_2023may.onnx",
        PPOCR_URL,
        PPOCR_SHA256,
    )
    det = cv2.dnn_TextDetectionModel_DB(str(model))
    det.setBinaryThreshold(0.3)
    det.setPolygonThreshold(0.5)
    det.setMaxCandidates(200)
    det.setUnclipRatio(2.0)
    return det


def text_lines(img, tdet):
    """Lines of text on a frame: boxes at least 3 times as wide as high, found
    with confidence 0.8 or more (rounder boxes are eyes, lamps, windows)."""
    import cv2
    import numpy as np

    h = img.shape[0] // 32 * 32
    tdet.setInputParams(
        1.0 / 255.0, (img.shape[1] // 32 * 32, h), (122.68, 116.67, 104.0), False
    )
    boxes, conf = tdet.detect(img)
    n = 0
    for b, c in zip(boxes, conf):
        _, (bw, bh), _ = cv2.minAreaRect(np.array(b, np.float32))
        if c >= 0.8 and max(bw, bh) >= 3 * max(1.0, min(bw, bh)):
            n += 1
    return n


def without_text(f, info, samples, count, tdet):
    """The samples with the best ones checked for text: a frame with text keeps
    TEXT_PENALTY of its score. Returns them and the times that had text."""
    top = sorted(samples, key=lambda x: -x[1])[: max(RECHECK, count * 4)]
    found = set()
    out = {t: (t, s, face) for t, s, face in samples}
    for t, s, face in top:
        if text_lines(grab(f, info, t), tdet):
            out[t] = (t, s * TEXT_PENALTY, face)
            found.add(t)
    return list(out.values()), found


def sample(f, info, det):
    """(time, score, face on the copy) for frames across the video, edges left out."""
    dur = info["duration"]
    t0, t1 = dur * 0.03, dur * 0.97
    n = max(12, min(240, int((t1 - t0) * 2)))
    rate = n / max(t1 - t0, 0.1)
    ah = round(AW * info["h"] / info["w"] / 2) * 2
    cmd = [
        "ffmpeg",
        "-hide_banner",
        "-loglevel",
        "error",
        "-ss",
        f"{t0:.3f}",
        "-to",
        f"{t1:.3f}",
    ]
    cmd += ["-i", str(f), "-map", "0:v:0", "-vf", f"fps={rate:.6f},scale={AW}:{ah}"]
    cmd += ["-pix_fmt", "bgr24", "-f", "rawvideo", "-"]
    out = []
    size = AW * ah * 3
    import numpy as np

    with subprocess.Popen(cmd, stdout=subprocess.PIPE) as p:
        i = 0
        while True:
            buf = p.stdout.read(size)
            if len(buf) < size:
                break
            img = np.frombuffer(buf, np.uint8).reshape(ah, AW, 3).copy()
            s, face = score(img, det)
            out.append((t0 + (i + 0.5) / rate, s, face))
            i += 1
    return out


def choose(samples, count, dur):
    gap = max(2.0, dur / (count * 3))
    picked = []
    for t, s, face in sorted(samples, key=lambda x: -x[1]):
        if all(abs(t - p[0]) >= gap for p in picked):
            picked.append((t, s, face))
        if len(picked) == count:
            break
    return picked


def choose_style(stats, tall, style="auto", side="auto", face_x=None):
    """('panel' or 'over', 'left', 'right' or 'bottom') for a frame.

    stats: the share of edge pixels in the left, right and bottom of the frame, and
    `paper`, the share of white page. face_x: the middle of the face, 0-1."""
    sides = ["left", "right", "bottom"]
    if face_x is not None:  # never over the face
        sides = ["right" if face_x < 0.5 else "left"]
    calm = side if side != "auto" else min(sides, key=lambda s: stats[s])
    if style == "auto":
        busy = tall or stats["paper"] >= PAPER or stats[calm] > CALM
        style = "panel" if busy else "over"
    if style == "over":
        return style, calm
    if side != "auto":
        return style, side
    return style, sides[0]


def title_lines(title):
    """The lines of TITLE; more than three are joined into one text to break again."""
    lines = [x.strip() for x in title.split("|") if x.strip()]
    return lines if len(lines) <= 3 else [" ".join(lines)]


def set_title(look, title, maxw, maxh):
    """The title as large as its room takes: the writer's own lines, or broken again
    between words when those would be too small to read."""
    lines = title_lines(title)
    cap, best = look.H * 0.34, None
    if len(lines) > 1:
        units = [(x, True) for x in lines]
        best = look.lockup(units, maxw, maxh, most=len(units), least=len(units), cap=cap, ratio=1.3)  # fmt: skip
        if min(s for _t, s, _y in best.rows) >= READ:
            return best
    again = look.lockup(look.units(" ".join(lines)), maxw, maxh, most=3, cap=cap, ratio=1.3)  # fmt: skip
    size = lambda k: min(s for _t, s, _y in k.rows)  # noqa: E731
    return again if best is None or size(again) > size(best) * 1.15 else best


def edges(img):
    """Where a picture has edges (0 or 1), on a copy AW wide."""
    import cv2
    import numpy as np

    small = np.asarray(img.convert("L").resize((AW, max(2, round(AW * img.height / img.width)))))  # fmt: skip
    small = cv2.GaussianBlur(small, (3, 3), 0).astype(np.float32)
    gx, gy = cv2.Sobel(small, cv2.CV_32F, 1, 0), cv2.Sobel(small, cv2.CV_32F, 0, 1)
    return (np.hypot(gx, gy) > EDGE).astype(np.float32)


def measure(img):
    """The stats choose_style needs."""
    import numpy as np

    e = edges(img)
    h, w = e.shape
    px = np.asarray(img.resize((160, 90))).astype(int)
    white = (px.min(axis=2) > 215) & (px.max(axis=2) - px.min(axis=2) < 28)
    return {"left": float(e[:, : int(w * 0.46)].mean()), "right": float(e[:, int(w * 0.54) :].mean()),
            "bottom": float(e[int(h * 0.56) :].mean()), "paper": float(white.mean())}  # fmt: skip


def picture(f, at):
    """The frame at `at` seconds, or the image, at full size."""
    from PIL import Image, ImageOps

    if at is None:
        return ImageOps.exif_transpose(Image.open(f)).convert("RGB")
    got = subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-ss", f"{at:.3f}", "-i", str(f),
                          "-map", "0:v:0", "-frames:v", "1", "-vf", "scale=trunc(iw*sar/2)*2:ih,setsar=1",
                          "-f", "image2pipe", "-c:v", "png", "-"], check=True, capture_output=True)  # fmt: skip
    return Image.open(io.BytesIO(got.stdout)).convert("RGB")


def crop_face(img, w, h, face, want):
    """img cut to w x h with the face at `want` (0-1 across), zoomed in when it is small
    and far enough that it can sit there."""
    from PIL import Image

    s = img.width / AW
    k = max(w / img.width, h / img.height)
    fx, fy = (face[0] + face[2] / 2) * s * k, (face[1] + face[3] / 2) * s * k
    z = min(1.8, max(1.0, 0.25 * W / (face[2] * s * k)))
    while z < 2.2 and not 0 <= fx * z - want * w <= img.width * k * z - w:
        z += 0.05
    k *= z
    x = max(0, min(fx * z - want * w, img.width * k - w))  # 0 last: rounding
    y = max(0, min(fy * z + h * 0.08 - h / 2, img.height * k - h))
    box = (x / k, y / k, (x + w) / k, (y + h) / k)
    return img.resize((w, h), Image.LANCZOS, box=box)


def crop_busy(img, w, h, zoom=1.0):
    """img cut to w x h around its busiest part, its left and right edges where they cut
    through as little as can be."""
    import cv2
    import numpy as np
    from PIL import Image

    k = max(w / img.width, h / img.height) * zoom
    e = edges(img)
    s = AW / img.width
    cw, ch = min(AW, round(w / k * s)), min(e.shape[0], round(h / k * s))
    total = cv2.integral(e)
    cols = np.pad(np.cumsum(e, axis=0), ((1, 0), (0, 0)))
    best, at = -1e9, (0, 0)
    for y in range(0, e.shape[0] - ch + 1, 4):
        for x in range(0, AW - cw + 1, 2):
            inside = total[y + ch, x + cw] - total[y, x + cw] - total[y + ch, x] + total[y, x]  # fmt: skip
            cut = 0.0
            for edge in (x, x + cw - 1):
                if 0 < edge < AW - 1:
                    cut += cols[y + ch, edge] - cols[y, edge]
            score = inside / (cw * ch) - 0.6 * cut / ch
            if score > best:
                best, at = score, (x, y)
    x, y = min(at[0] / s, img.width - w / k), min(at[1] / s, img.height - h / k)
    return img.resize((w, h), Image.LANCZOS, box=(max(0, x), max(0, y), max(0, x) + w / k, max(0, y) + h / k))  # fmt: skip


def finish(img, page):
    """A photo a little richer and crisper; a page only crisper, its colours are right."""
    from PIL import ImageEnhance, ImageFilter

    if not page:
        img = ImageEnhance.Color(ImageEnhance.Contrast(img).enhance(1.06)).enhance(1.12)
    return img.filter(ImageFilter.UnsharpMask(2, 45, 2))


def shade(canvas, side, box):
    """The side of a photo made even enough for text: a fade no stronger than it takes.
    Returns the picture, the text colour, and the ground's lightest and darkest colours."""
    import numpy as np
    from PIL import Image

    from prod_mograph import DARK, LIGHT, worst

    px = np.asarray(canvas).astype(np.float32)
    x0, y0, x1, y1 = (int(v) for v in box)
    lum = px[y0:y1, x0:x1].mean()
    ink, tone = (DARK, LIGHT) if lum > 165 else (LIGHT, DARK)
    if side == "bottom":
        ramp = np.clip((np.arange(H) - (y0 - H * 0.3)) / (H * 0.3), 0, 1)[:, None, None]
    else:
        ramp = np.clip(((x1 + W * 0.22) - np.arange(W)) / (W * 0.22), 0, 1)
        if side == "right":
            ramp = np.clip((np.arange(W) - (x0 - W * 0.22)) / (W * 0.22), 0, 1)
        ramp = ramp[None, :, None]
    ramp = ramp * ramp * (3 - 2 * ramp)  # no visible start to the fade
    for a in (0.0, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9):
        out = px + (np.array(tone, np.float32) - px) * ramp * a
        part = out[y0:y1, x0:x1].reshape(-1, 3)
        order = part.sum(axis=1).argsort()
        ends = [tuple(float(v) for v in part[order[int(q * (len(order) - 1))]]) for q in (0.01, 0.5, 0.99)]  # fmt: skip
        if worst(ink, ends) >= 5.5:
            break
    return Image.fromarray(out.round().clip(0, 255).astype("uint8")), ink, ends


def calm_corner(canvas, lw, lh, m, taken=None):
    """The top or bottom left corner, or the top right, where a logo covers nothing:
    its (x, y), or None. taken: a box the title has."""
    e = edges(canvas)
    s = AW / W
    found = []
    for x, y in ((m, m), (W - m - lw, m), (m, H - m - lh)):
        if taken and x < taken[2] and x + lw > taken[0] and y < taken[3] and y + lh > taken[1]:  # fmt: skip
            continue
        part = e[int((y - 8) * s) : int((y + lh + 8) * s), int((x - 8) * s) : int((x + lw + 8) * s)]  # fmt: skip
        found.append((float(part.mean()), (x, y)))
    best = min(found, default=(1.0, None))
    return best[1] if best[0] <= QUIET / 2 else None


def full_frame(img, tall, face, side, page):
    """The picture over the whole thumbnail, its subject away from the title's side."""
    from PIL import Image, ImageFilter

    if tall:  # the whole picture over a soft copy of itself
        back = crop_busy(img, W, H).filter(ImageFilter.GaussianBlur(40))
        back = back.point(lambda v: int(v * 0.75))
        fit = round(img.width * H / img.height)
        left = {"left": W - fit, "right": 0}.get(side, (W - fit) // 2)
        back.paste(finish(img.resize((fit, H), Image.LANCZOS), page), (left, 0))
        return back
    if face is not None:
        want = {"left": 0.68, "right": 0.32}.get(side, 0.5)
        return finish(crop_face(img, W, H, face, want), page)
    return finish(crop_busy(img, W, H), page)


def behind(part, side):
    """How much there is behind a title, from the edges under it: 0 is a plain wall.
    The end next to the middle of the picture counts double, as the subject is there."""
    n = int(part.shape[1] * 0.4)
    near = {"left": part[:, -n:], "right": part[:, :n]}.get(side)
    return max(float(part.mean()), 2 * float(near.mean()) if near is not None else 0.0)


def place_over(look, title, plate, side, m=52):
    """The title set over a picture: its lines, its box (at the foot or the head of its
    side, where there is least going on), and how busy the picture is behind it."""
    if side == "bottom":
        lock = set_title(look, title, BADGE[0] - m, H * 0.4)
        spots = [(m, H - m - lock.h)]
    else:
        lock = set_title(look, title, W * 0.43, H * 0.72)
        x = m if side == "left" else W - m - lock.w
        foot = min(H - m, BADGE[1] - 16) if side == "right" else H - m
        spots = [(x, foot - lock.h), (x, m)]
    e, s = edges(plate), AW / W
    found = []
    for i, (x, y) in enumerate(spots):
        part = e[int(y * s) : int((y + lock.h) * s), int(x * s) : int((x + lock.w) * s)]
        box = (x, y, x + lock.w, y + lock.h)
        found.append((round(behind(part, side), 3), i, box))
    busy, _i, box = min(found)
    return lock, box, busy


def compose(
    f, at, face, dest, title, style_set, side_set, kit, logo, look, brand_colour
):
    """One thumbnail from second `at` of f (or the image f); face is on the AW-wide copy.
    Returns what was done, in words."""
    from PIL import Image

    from prod_mograph import contrast, stand_out

    img = picture(f, at)
    tall = img.width * 9 < img.height * 16 * 0.8  # too tall to crop to 16:9
    stats, pal = measure(img), look.pal
    page = stats["paper"] >= PAPER
    face_x = (face[0] + face[2] / 2) / AW if face is not None else None
    style, side = (None, None)
    if title:
        style, side = choose_style(stats, tall, style_set, side_set, face_x)
    canvas = Image.new("RGB", (W, H), pal["dark"])
    m, mark, taken, small = 52, None, None, False
    if logo is not None:
        k = min(W * float(kit["LOGO_SIZE"]) * 0.8 / logo.width, 84 / logo.height)
        mark = logo.resize((max(1, round(logo.width * k)), max(1, round(logo.height * k))), Image.LANCZOS)  # fmt: skip

    def write(lock, x, y, ink, last):
        for i, (text, size, base) in enumerate(lock.rows):
            fill = last if last and i == len(lock.rows) - 1 and i else ink
            spr = look.draw_line(text, size, fill)
            canvas.paste(spr.img, (round(x), round(y + base - spr.base)), spr.img)

    if style != "panel":
        plate = full_frame(img, tall, face, side, page)
    if style == "over":
        lock, box, busy = place_over(look, title, plate, side)
        if style_set == "auto" and busy > QUIET:  # it would sit on something
            style, side = choose_style(stats, tall, "panel", side_set, face_x)
    if style == "panel":
        if side == "bottom":
            lock = set_title(look, title, BADGE[0] - 2 * m - (mark.width + m if mark else 0), H * 0.36)  # fmt: skip
            split = round(H - lock.h - 2 * m)
            view = (0, 0, W, split)
        else:
            wide = round(W * 0.47)
            if tall:  # the whole picture, and the panel takes what is left
                wide = round(min(W * 0.62, max(wide, W - img.width * H / img.height)))
            room = H - 2 * m - (mark.height + m if mark else 0) - (40 if side == "right" else 0)  # fmt: skip
            lock = set_title(look, title, wide - 2 * m, room)
            view = (wide, 0, W, H) if side == "left" else (0, 0, W - wide, H)
        w, h = view[2] - view[0], view[3] - view[1]
        if face is not None:
            shot = crop_face(img, w, h, face, 0.5)
        else:
            shot = crop_busy(img, w, h, 1.12 if page else 1.0)
        shot = finish(shot, page)
        # the brand colour, unless the panel would melt into the picture beside it
        mean = shot.resize((1, 1), Image.BOX).getpixel((0, 0))
        fill = brand_colour or pal["dark"]
        if contrast(fill, mean) < 1.6:
            fill = max((pal["dark"], pal["light"]), key=lambda c: contrast(c, mean))
        canvas.paste(fill, (0, 0, W, H))
        canvas.paste(shot, view[:2])
        ink = look.ink([fill])
        last = stand_out(brand_colour, [fill]) if brand_colour and fill != brand_colour else None  # fmt: skip
        x = view[2] + m if side == "right" else m
        y = view[3] + m if side == "bottom" else H - m - lock.h - (40 if side == "right" else 0)  # fmt: skip
        write(lock, x, y, ink, last)
        if mark is not None:
            spot = (W - m - mark.width, view[3] + m) if side == "bottom" else (round(x), m)  # fmt: skip
            canvas.paste(mark, spot, mark)
    else:
        canvas = plate
        if style:
            taken = (box[0] - 16, box[1] - 16, box[2] + 16, box[3] + 16)
            canvas, ink, ends = shade(canvas, side, (max(0, taken[0]), max(0, taken[1]), min(W, taken[2]), min(H, taken[3])))  # fmt: skip
            write(lock, box[0], box[1], ink, stand_out(brand_colour, ends) if brand_colour else None)  # fmt: skip
        if mark is not None:
            spot = calm_corner(canvas, mark.width, mark.height, m, taken)
            if spot:
                canvas.paste(mark, spot, mark)
            else:
                small = True
    for q in (93, 88, 80, 70):
        canvas.save(dest, quality=q, subsampling=0 if q > 85 else 2)
        if dest.stat().st_size <= MAX_BYTES:
            break
    what = f", title {side} ({style})" if style else ""
    if style and min(s for _t, s, _y in lock.rows) < READ:
        what += ", title too small on a phone: shorten it"
    if style == "over":
        what += f", picture behind it {busy * 100:.1f}% busy"
    return what + (", no calm corner for the logo" if small else "")


def thumb(src, out):
    import cv2
    from PIL import Image

    import prod_layout as pl
    from prod_mograph import Look, palette, to_oklch, type_faces
    from prod_reframe import detector

    count = env_int("COUNT", 3, range(1, 7))
    title = os.environ.get("TITLE", "").strip()
    side_set = os.environ.get("SIDE", "auto")
    if side_set not in ("auto", "left", "right", "bottom"):
        sys.exit(f"SIDE must be auto, left, right or bottom: {side_set}")
    style_set = os.environ.get("STYLE", "").strip().lower() or "auto"
    if style_set not in ("auto", "panel", "over"):
        sys.exit(f"STYLE must be auto, panel or over: {style_set}")
    at_list = None
    if os.environ.get("AT"):
        try:
            at_list = [float(x) for x in os.environ["AT"].split(",") if x.strip()]
        except ValueError:
            sys.exit(f"AT must be seconds, e.g. AT=12.5,40: {os.environ['AT']}")
    kit, logo_path, _bdir = brand()
    own = pl.hex_rgb(kit["COLOR"], "brand COLOR")
    # no kit, or a white or grey one: near-black panels and white text
    own = own if to_oklch(own)[1] > 0.04 else None
    look = Look(W, H, type_faces(pl.brand()[4]), palette(own or (90, 100, 120)))
    logo = Image.open(logo_path).convert("RGBA") if logo_path else None
    if logo is not None:
        logo = logo.crop(logo.getchannel("A").getbbox())
    det = detector(360)
    tdet = text_detector()
    made = 0
    for f in inputs(src, VIDEO | IMAGE):
        is_video = f.suffix.lower() in VIDEO
        info = video_info(f) if is_video else None
        texty = set()
        if is_video and (info is None or info["duration"] <= 0):
            print(f"{f.name}: no picture, skipped")
            continue
        if not is_video:
            img = cv2.imread(str(f))
            if img is None:
                print(f"{f.name}: cannot read, skipped")
                continue
            h0, w0 = img.shape[:2]
            info = {"w": w0, "h": h0}
            small = cv2.resize(img, (AW, round(AW * h0 / w0)))
            _, face = score(small, det)
            picks = [(None, 0.0, face)]
        elif at_list:
            picks = []
            for t in at_list:
                if not 0 <= t < info["duration"]:
                    sys.exit(
                        f"{f.name}: AT={t} is outside the video (0-{info['duration']:.1f} s)"
                    )
                one = sample_at(f, info, t, det)
                picks.append((t, one[0], one[1]))
        else:
            samples = sample(f, info, det)
            samples, texty = without_text(f, info, samples, count, tdet)
            picks = choose(samples, count, info["duration"])
            print(
                f"{f.name}: {len(samples)} frames looked at"
                + (
                    f", {len(texty)} of the best with text on them (scored lower)"
                    if texty
                    else ""
                ),
                flush=True,
            )
        notes = []
        for i, (t, s, face) in enumerate(picks, 1):
            dest = pathlib.Path(out, f"{f.stem}_thumb{i}.jpg")
            done = compose(f, t, face, dest, title, style_set, side_set, kit, logo, look, own)  # fmt: skip
            where = f"{t:7.1f} s" if t is not None else "image"
            what = (
                ("face" if face else "no face")
                + done
                + (", text already on it" if t in texty else "")
            )
            line = (
                f"{dest.name}  {where}  "
                + (f"score {s:5.1f}  " if t is not None else "")
                + what
            )
            print(f"  {line}", flush=True)
            notes.append(line)
            made += 1
        if is_video:
            pathlib.Path(out, f"{f.stem}_thumbs.txt").write_text(
                "\n".join(notes) + "\n", encoding="utf-8"
            )
    if not made:
        sys.exit("no thumbnails made")


def sample_at(f, info, t, det):
    return score(grab(f, info, t), det)


def grab(f, info, t):
    """The frame at t seconds, AW wide (BGR)."""
    import numpy as np

    ah = round(AW * info["h"] / info["w"] / 2) * 2
    cmd = [
        "ffmpeg",
        "-hide_banner",
        "-loglevel",
        "error",
        "-ss",
        f"{t:.3f}",
        "-i",
        str(f),
    ]
    cmd += [
        "-map",
        "0:v:0",
        "-frames:v",
        "1",
        "-vf",
        f"scale={AW}:{ah}",
        "-pix_fmt",
        "bgr24",
        "-f",
        "rawvideo",
        "-",
    ]
    buf = subprocess.run(cmd, check=True, capture_output=True).stdout
    return np.frombuffer(buf[: AW * ah * 3], np.uint8).reshape(ah, AW, 3).copy()
