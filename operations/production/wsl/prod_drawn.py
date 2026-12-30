"""prod-ai drawn: drawings made by hand, picture after picture, become a clip or a layer of prod ai stickman.

  prod-ai drawn <drawings|folder> <out>

What can be pushed (.png .jpg .webp .tif), all of one movement:
  photos or scans of the sheets that prod ai stickman DRAW=<shot> made: each is set straight by its four corner marks and put in
      its place by the number mark, so they can be taken with a telephone, in any order; the pale guide goes away by itself
  drawings from a tablet with a transparent ground (Procreate, Krita, Clip Studio ...), in the order of their names
  drawings on white paper without marks, in the order of their names

Settings: NAME=drawing   what the made files are called: a shot in stickman.yaml then says  drawn: <NAME>
          HOLD=2         how many pictures of the clip each drawing stays (1: on ones, 2: on twos, 3 ...)
          FPS=24         of the clip to look at
          FILL=white     what is inside a closed line: white, none (only the lines) or #rrggbb
          SIZE=          1080x1920 and so on; as usual that of the sheets, else that of the first drawing

Output: <NAME>_001.png ... (transparent), <NAME>.mp4 (on white), <NAME>.mov (ProRes 4444 with transparency, for an editing program),
<NAME>.jpg (all of them side by side) and drawn.txt (which photo became which drawing, and what is missing).
Lines must be clearly darker than the paper: a soft pencil without ink is too pale.
"""

import csv
import math
import os
import pathlib
import re
import subprocess
import sys

PICTURES = {".png", ".jpg", ".jpeg", ".webp", ".tif", ".tiff"}
SHAPES = {
    (9, 16): 0,
    (16, 9): 4,
    (1, 1): 8,
    (4, 5): 12,
}  # the marks of the four corners begin here
FIRST = 20  # the mark of drawing 1
MOST = 900
DPI = 200
PAGE = (round(8.27 * DPI), round(11.69 * DPI))  # A4, upright
MARK = round(0.42 * DPI)
PALE = 0.80  # no guide is darker than this in any colour, and ink is
FULL = 0.45


def fail(msg):
    sys.exit(msg)


# ---------- laying drawings over the pictures of a shot ----------


def files_of(src, name):
    """name_001.png, name_002.png ... in the order of their numbers."""
    found = []
    for f in pathlib.Path(src).iterdir():
        m = re.fullmatch(re.escape(name) + r"[_-]?(\d+)", f.stem)
        if m and f.suffix.lower() in PICTURES:
            found.append((int(m[1]), f))
    return [f for _n, f in sorted(found)]


def which(frame, fps, row, count):
    """The number (from 0) of the drawing seen on a frame (from 1), or nothing."""
    k = frame - 1 - round(row["at"] * fps)
    if k < 0 or not count:
        return None
    k //= row["hold"]
    return k % count if row["loop"] else min(k, count - 1)


def fitted(im, size, whole):
    """The drawing (r, g, b, alpha) in the size of the picture: all of it seen (whole), or all of the picture filled."""
    from PIL import Image

    im = im.convert("RGBA")
    w, h = size
    k = (min if whole else max)(w / im.width, h / im.height)
    im = im.resize((max(1, round(im.width * k)), max(1, round(im.height * k))), Image.LANCZOS)  # fmt: skip
    out = Image.new("RGBA", size, (0, 0, 0, 0))
    out.paste(im, ((w - im.width) // 2, (h - im.height) // 2))
    return out


def lay(files, row, frames, fps, size, folder, light=None):
    """Lays the drawings over the pictures NNNN.png in folder, or makes these when row says over: false.
    frames: the numbers of the pictures; light: turns 8 bit colours into those of a 16 bit HDR picture."""
    import cv2
    import numpy as np
    from PIL import Image

    kept = {}
    for f in frames:
        dest = pathlib.Path(folder, f"{f:04d}.png")
        n = which(f, fps, row, len(files))
        if n is None and dest.exists():
            continue
        if n not in kept:
            kept.clear()  # one after the other: a long shot has many
            if n is None:
                kept[n] = np.zeros((size[1], size[0], 4), np.uint8)
            else:
                with Image.open(files[n]) as im:
                    kept[n] = np.asarray(fitted(im, size, row["over"]))
        top = kept[n]
        a = top[..., 3:].astype(np.float32) / 255
        ink = top[..., :3].astype(np.float32)
        ink = light(ink) if light else ink
        most = 65535 if light else 255
        if row["over"] and dest.exists():
            under = cv2.imread(str(dest), cv2.IMREAD_UNCHANGED)[..., :3][..., ::-1].astype(np.float32)  # fmt: skip
        else:
            white = np.full((1, 1, 3), 255, np.float32)
            under = light(white) if light else white
        out = np.clip(under * (1 - a) + ink * a + 0.5, 0, most)
        cv2.imwrite(str(dest), out.astype(np.uint16 if light else np.uint8)[..., ::-1])


# ---------- the sheets to draw on ----------


def shape_of(size):
    w, h = size
    k = math.gcd(w, h)
    return SHAPES.get((w // k, h // k))


def marks():
    import cv2

    return cv2.aruco.getPredefinedDictionary(cv2.aruco.DICT_4X4_1000)


def mark(n, side=MARK):
    import cv2

    return cv2.aruco.generateImageMarker(marks(), n, side)


def box_of(size, page):
    """(left, top, right, bottom) of the frame to draw in, room left for the marks and the words."""
    edge, head = round(0.35 * DPI) + MARK, round(0.55 * DPI) + MARK
    w, h = page[0] - 2 * edge, page[1] - 2 * head
    k = min(w / size[0], h / size[1])
    w, h = round(size[0] * k), round(size[1] * k)
    x, y = (page[0] - w) // 2, (page[1] - h) // 2
    return x, y, x + w, y + h


def corners_of(box):
    """Where the marks stand (their left tops): outside the four corners of the frame, clockwise from its left top."""
    a, b, c, d = box
    m, gap = MARK, round(0.06 * DPI)
    return [(a - m - gap, b - m - gap), (c + gap, b - m - gap), (c + gap, d + gap), (a - m - gap, d + gap)]  # fmt: skip


def sheet(picture, size, number, count, words):
    """A page: the guide picture, pale, in its frame; the marks round it; what it is above."""
    from PIL import Image, ImageDraw, ImageFont
    from prod_layout import kanit

    page = PAGE if size[1] >= size[0] else PAGE[::-1]
    box = box_of(size, page)
    out = Image.new("RGB", page, "white")
    grey = picture.convert("L").resize((box[2] - box[0], box[3] - box[1]))
    # pale blue, nowhere darker than what reading back takes for paper
    low = (round(255 * (PALE + 0.06)), 236, 255)
    out.paste(Image.merge("RGB", [grey.point(lambda v, a=a: round(a + (255 - a) * v / 255)) for a in low]), box[:2])  # fmt: skip
    first = shape_of(size)
    for i, at in enumerate(corners_of(box)):
        out.paste(Image.fromarray(mark(first + i)), at)
    out.paste(Image.fromarray(mark(FIRST + number)), ((page[0] - MARK) // 2, box[3] + round(0.06 * DPI)))  # fmt: skip
    d = ImageDraw.Draw(out)
    d.rectangle(box, outline=(200, 225, 255), width=2)
    font = ImageFont.truetype(str(kanit("Kanit-Bold.ttf")), round(0.15 * DPI))
    d.text((page[0] // 2, round(0.3 * DPI)), words, "#333333", font, anchor="mm")
    return out


def sheets(pictures, row, fps, size, name, out):
    """guides/: a page to draw on for each drawing (one .pdf), the same as plain pictures for a tablet, and the time sheet.
    pictures: [(frame, file)], a drawing for each."""
    from PIL import Image

    if shape_of(size) is None:
        fail(f"DRAW: a clip of 9:16, 16:9, 1:1 or 4:5, not {size[0]}x{size[1]}")
    if len(pictures) > MOST:
        fail(f"DRAW: {len(pictures)} drawings are too many for one shot: a larger hold, or fewer seconds")  # fmt: skip
    folder = pathlib.Path(out, "guides")
    folder.mkdir(parents=True, exist_ok=True)
    pages, rows = [], []
    for i, (frame, f) in enumerate(pictures, 1):
        with Image.open(f) as im:
            im = im.convert("RGB")
        last = pictures[i][0] - 1 if i < len(pictures) else None
        time = (frame - 1) / fps
        im.resize(size).save(folder / f"{name}_guide_{i:03d}.png")
        pages.append(sheet(im, size, i, len(pictures), f"{name}   ภาพที่ {i} จาก {len(pictures)}   เฟรม {frame}{f'-{last}' if last else ' ถึงจบ'}   วินาที {time:.2f}"))  # fmt: skip
        rows.append([i, frame, last or "", f"{time:.3f}", f"{name}_{i:03d}.png"])
    pages[0].save(folder / f"{name}.pdf", save_all=True, append_images=pages[1:], resolution=DPI, quality=88)  # fmt: skip
    with open(folder / f"{name}_timesheet.csv", "w", encoding="utf-8-sig", newline="") as f:  # fmt: skip
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["drawing", "first frame", "last frame", "second", "file"])
        w.writerows(rows)
    print(f"guides/: {len(pages)} drawings of {name}, {row['hold']} pictures of the clip each. Draw on {name}.pdf (A4) and take photos, or over the "
          f"{name}_guide_ pictures on a tablet; push them to a project of their own and run  prod ai drawn <project> NAME={name}")  # fmt: skip


# ---------- reading drawings back ----------


def straight(pic, size=None):
    """(the picture inside the frame of a sheet, its number), or nothing when its marks are not all seen."""
    import cv2
    import numpy as np

    grey = cv2.cvtColor(pic, cv2.COLOR_BGR2GRAY)
    found, ids, _no = cv2.aruco.ArucoDetector(marks()).detectMarkers(grey)
    if ids is None:
        return None
    got = {int(i): c.reshape(4, 2) for i, c in zip(ids.ravel(), found)}
    numbers = [i - FIRST for i in got if i > FIRST]
    for shape, first in SHAPES.items():
        if all(first + i in got for i in range(4)) and len(numbers) == 1:
            break
    else:
        return None
    if not size:
        k = 1920 / max(shape)
        size = tuple(round(x * k / 2) * 2 for x in shape)
    # on the page the marks stand a little outside the frame
    box = box_of(shape, PAGE if shape[1] >= shape[0] else PAGE[::-1])
    at = corners_of(box)
    here, there = [], []
    k = (size[0] / (box[2] - box[0]), size[1] / (box[3] - box[1]))
    for i in range(4):
        x, y = at[i]
        for j, (dx, dy) in enumerate(((0, 0), (1, 0), (1, 1), (0, 1))):
            here.append(got[first + i][j])
            there.append(((x + dx * MARK - box[0]) * k[0], (y + dy * MARK - box[1]) * k[1]))  # fmt: skip
    m, _ok = cv2.findHomography(np.array(here, np.float32), np.array(there, np.float32), cv2.RANSAC, 6)  # fmt: skip
    return None if m is None else (cv2.warpPerspective(pic, m, size, flags=cv2.INTER_AREA, borderValue=(255, 255, 255)), numbers[0])  # fmt: skip


def cut_out(pic, fill="white"):
    """A drawing on paper (b, g, r) with the paper gone: (r, g, b, alpha). The light need not be even."""
    import cv2
    import numpy as np

    h, w = pic.shape[:2]
    small = cv2.resize(pic, (max(8, w // 8), max(8, h // 8)), interpolation=cv2.INTER_AREA)  # fmt: skip
    k = max(3, min(small.shape[:2]) // 8) | 1
    # the paper: the brightest round each place, so a filled shape does not count
    paper = cv2.GaussianBlur(cv2.dilate(cv2.medianBlur(small, 5), np.ones((k, k))), (0, 0), k)  # fmt: skip
    paper = cv2.resize(paper, (w, h)).astype(np.float32)
    clean = np.clip(pic.astype(np.float32) / np.maximum(paper, 20), 0, 1)
    dark = clean.min(2)
    alpha = np.clip((PALE - 0.04 - dark) / (PALE - 0.04 - FULL), 0, 1)
    # dust: what is a few points large and stands alone
    n, which_, stats, _c = cv2.connectedComponentsWithStats((alpha > 0.25).astype(np.uint8), connectivity=8)  # fmt: skip
    least = max(6, w * h // 60000)
    dust = np.isin(which_, [i for i in range(1, n) if stats[i, cv2.CC_STAT_AREA] < least])  # fmt: skip
    alpha[dust] = 0
    ink = np.where(alpha[..., None] > 0.01, np.clip((clean - (1 - alpha[..., None])) / np.maximum(alpha[..., None], 0.01), 0, 1), 0)  # fmt: skip
    if fill != "none":
        colour = [1.0, 1.0, 1.0] if fill == "white" else [int(fill[i : i + 2], 16) / 255 for i in (5, 3, 1)]  # fmt: skip
        gap = max(3, round(min(w, h) * 0.006)) | 1  # a line that nearly closes does
        line = cv2.dilate((alpha > 0.35).astype(np.uint8), np.ones((gap, gap)))
        room = cv2.copyMakeBorder(1 - line, 1, 1, 1, 1, cv2.BORDER_CONSTANT, value=1)
        _n, where = cv2.connectedComponents(room, connectivity=4)
        outside = (where == where[0, 0])[1:-1, 1:-1].astype(np.uint8)
        # back to the line itself, which was made thicker
        outside = cv2.dilate(outside, np.ones((gap, gap))) & (alpha < 0.35)
        within = (outside == 0)[..., None]
        ink = np.where(within, ink * alpha[..., None] + np.array(colour) * (1 - alpha[..., None]), ink)  # fmt: skip
        alpha = np.where(within[..., 0], 1, alpha)
    out = np.dstack([ink[..., ::-1], alpha])
    return (out * 255 + 0.5).astype(np.uint8)


def read(files, size=None, fill="white"):
    """([(number, file, picture r g b a)] in their order, [what could not be used])."""
    import cv2
    import numpy as np
    from PIL import Image, ImageOps

    out, left, loose = [], [], []
    for f in files:
        with Image.open(f) as im:
            im = ImageOps.exif_transpose(im)
            clear = im.mode in ("RGBA", "LA", "PA") or "transparency" in im.info
            im = im.convert("RGBA")
        if clear and im.getchannel("A").getextrema()[0] < 250:
            loose.append((f, im))
            continue
        pic = np.asarray(im.convert("RGB"))[..., ::-1].copy()
        if max(pic.shape[:2]) > 4200:
            k = 4200 / max(pic.shape[:2])
            pic = cv2.resize(pic, None, fx=k, fy=k, interpolation=cv2.INTER_AREA)
        got = straight(pic, size)
        if got:
            out.append((got[1], f, Image.fromarray(cut_out(got[0], fill), "RGBA")))
        else:
            loose.append((f, Image.fromarray(cut_out(pic, fill), "RGBA")))
    if out and loose:  # one sheet whose marks are covered must not land anywhere
        left += [f"{f.name}: its marks are not all seen: take the photo again, the whole sheet in it" for f, _im in loose]  # fmt: skip
        loose = []
    out += [(i, f, im) for i, (f, im) in enumerate(loose, 1)]
    by = {}
    for n, f, im in sorted(out, key=lambda x: (x[0], x[1].name)):
        if n in by:
            left.append(f"{by[n][0].name}: drawing {n} twice, the later file {f.name} was taken")  # fmt: skip
        by[n] = (f, im)
    size = size or (next(iter(by.values()))[1].size if by else None)
    return [(n, f, fitted(im, size, True)) for n, (f, im) in by.items()], left


def drawn(src, out):
    from PIL import Image
    from prod_3d import env_num

    src, out = pathlib.Path(src), pathlib.Path(out)
    name = os.environ.get("NAME", "").strip() or "drawing"
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,40}", name) or name[-1].isdigit():
        fail(f"NAME: letters, digits, - and _, with no digit at the end: {name}")
    fill = os.environ.get("FILL", "").strip() or "white"
    if fill not in ("white", "none") and not re.fullmatch(r"#[0-9A-Fa-f]{6}", fill):
        fail(f"FILL: white, none or #rrggbb: {fill}")
    raw, size = os.environ.get("SIZE", "").strip(), None
    if raw:
        m = re.fullmatch(r"(\d{2,4})x(\d{2,4})", raw)
        if not m or not all(64 <= int(x) <= 4096 for x in m.groups()):
            fail(f"SIZE: like 1080x1920: {raw}")
        size = tuple(int(x) // 2 * 2 for x in m.groups())
    hold, fps = int(env_num("HOLD", 2, 1, 24)), int(env_num("FPS", 24, 1, 60))
    if out.resolve() == (src if src.is_dir() else src.parent).resolve():
        fail("the drawings and what is made of them need two folders")
    files = [src] if src.is_file() else sorted((f for f in src.iterdir() if f.suffix.lower() in PICTURES and not f.name.startswith(".")),
                                               key=lambda f: [int(x) if x.isdigit() else x for x in re.split(r"(\d+)", f.name)])  # fmt: skip
    if not files:
        fail("push the drawings: photos of the sheets of prod ai stickman DRAW=<shot>, or .png files of a tablet")  # fmt: skip
    made, left = read(files, size, fill)
    if not made:
        fail("no drawing could be used:\n" + "\n".join(left))
    out.mkdir(parents=True, exist_ok=True)
    if (out / "drawn.txt").is_file():  # only what this wrote before
        for old in re.findall(rf"(?m)^({re.escape(name)}_\d{{3,}}\.png)  (?:from|as) ", (out / "drawn.txt").read_text(encoding="utf-8")):  # fmt: skip
            (out / old).unlink(missing_ok=True)
    # a drawing that is not there keeps its time: the one before stays, and before the first there is none
    there, seen = {n: im for n, _f, im in made}, Image.new("RGBA", made[0][2].size)
    for n in range(1, max(there) + 1):
        seen = there.get(n, seen)
        seen.save(out / f"{name}_{n:03d}.png")
    w, h = (x // 2 * 2 for x in made[0][2].size)
    rate = f"{fps}/{hold}"
    base = ["ffmpeg", "-nostdin", "-hide_banner", "-loglevel", "error", "-y", "-framerate", rate, "-i", str(out / f"{name}_%03d.png")]  # fmt: skip
    subprocess.run([*base, "-filter_complex", f"color=white:s={w}x{h}:r={fps}[w];[0:v]fps={fps},scale={w}:{h}[d];[w][d]overlay=shortest=1,format=yuv420p", "-c:v", "libx264", "-crf", "16",
                    "-movflags", "+faststart", str(out / f"{name}.mp4")], check=True)  # fmt: skip
    subprocess.run([*base, "-vf", f"fps={fps},scale={w}:{h}", "-c:v", "prores_ks", "-profile:v", "4", "-pix_fmt", "yuva444p10le", str(out / f"{name}.mov")], check=True)  # fmt: skip
    cols = min(6, len(made))
    tall = round(300 * h / w)
    page = Image.new("RGB", (cols * 300, -(-len(made) // cols) * tall), "#dfe6ee")
    for i, (_n, _f, im) in enumerate(made):
        im = im.resize((300, tall))
        page.paste(im, (i % cols * 300, i // cols * tall), im)
    page.save(out / f"{name}.jpg", quality=88)
    numbers = [n for n, _f, _im in made]
    gone = sorted(set(range(1, max(numbers) + 1)) - set(numbers))
    if gone:
        left.append(f"not there: drawing {', '.join(map(str, gone))}: the one before stays in its place")  # fmt: skip
    source = {n: f"from {f.name}" for n, f, _im in made}
    rows = [f"{name}_{n:03d}.png  {source.get(n, 'as the one before')}" for n in range(1, max(numbers) + 1)]  # fmt: skip
    rows += ["", f"{len(made)} drawings, {hold} pictures of the clip each, {fps} a second: {max(numbers) * hold / fps:.2f} s",
             f"in stickman.yaml: push {name}_001.png ... to the project of the story, and in the shot  drawn: {{files: {name}, hold: {hold}}}"]  # fmt: skip
    (out / "drawn.txt").write_text("\n".join([*left, *([""] if left else []), *rows]) + "\n", encoding="utf-8")  # fmt: skip
    print("\n".join([*left, *rows[-2:]]), flush=True)
