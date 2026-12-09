"""prod-ai thumb: YouTube thumbnails (1280x720 JPG) from the best moments of a video.

  prod-ai thumb <input> <out>

Output per video: <name>_thumb1.jpg, _thumb2.jpg ... best first, and
<name>_thumbs.txt with the second each one comes from. An image gives one
<name>_thumb1.jpg. Frames are scored on a small copy: sharp, well lit, with
contrast, and a big face scores higher (YuNet, as prod ai reframe). A frame
that already has a line of text on it (a burned-in title or subtitle, found by
the PP-OCRv3 text detector, OpenCV, Apache 2.0, 2.4 MB, on the CPU) scores a
third: the thumbnail title would land on top of it. With a
title the face goes to one side and the title, large with an outline, to the
other, over a dark fade; without a face the title sits at the bottom. The
brand kit gives the font, colour and logo (as prod social).

Settings (prod ai thumb <project> KEY=VALUE):
  TITLE='text'     big text, Thai and Latin; | starts a new line (2-3 short
                   lines read best on a phone)
  COUNT=3          how many thumbnails per video (1-6)
  AT=12.5,40       use these seconds instead of choosing (COUNT is ignored)
  BRAND=<name>     brand kit in ~/art/brand/<name>/ (default: "default" if it
                   exists); LOGO=0 leaves the logo out
  SIDE=auto        where the title goes: auto (away from the face), left,
                   right or bottom
"""

import math
import os
import pathlib
import subprocess
import sys
import tempfile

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


def title_ass(path, title, side, kit, size, probe=False):
    lines = [
        x.strip()
        for x in title.replace("\\", "").replace("{", "").replace("}", "").split("|")
    ]
    text = "\\N".join(x for x in lines if x)
    if side == "bottom":
        align, ml, mr, mv = 2, W // 20, W // 20, H // 14
    else:
        align = 4 if side == "left" else 6
        ml = mr = W // 20
        mv = 0
    c = "#FFFFFF" if probe else kit["COLOR"]
    colour = f"&H00{c[5:7]}{c[3:5]}{c[1:3]}"
    edge = colour if probe else "&H00000000"  # the probe measures the outline too
    outline, shadow = max(3, size // 9), max(2, size // 16)
    path.write_text(
        f"""[Script Info]
ScriptType: v4.00+
PlayResX: {W}
PlayResY: {H}
WrapStyle: 2
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: T,{kit["FONT_NAME"]},{size},{colour},{colour},{edge},&H64000000,1,0,0,0,100,100,0,0,1,{outline},{shadow},{align},{ml},{mr},{mv},1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
Dialogue: 0,0:00:00.00,0:00:10.00,T,,0,0,0,,{text}
""",
        encoding="utf-8",
    )


def fit_title(tmp, title, side, kit, bdir):
    """The font size that fills the title's room: draw the title once in white at
    size 50, measure what it covers and scale (the font, Thai marks and outline
    all count, whatever the brand font is)."""
    import cv2

    probe, png = tmp / "probe.ass", tmp / "probe.png"
    title_ass(probe, title, side, kit, 50, probe=True)
    fonts = f":fontsdir={bdir}" if bdir else ""
    subprocess.run(
        ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-f", "lavfi"]
        + ["-i", f"color=black:s={W}x{H}", "-vf", f"ass={probe}{fonts}"]
        + ["-frames:v", "1", str(png)],
        check=True,
    )
    grey = cv2.imread(str(png), cv2.IMREAD_GRAYSCALE)
    ys, xs = (grey > 40).nonzero()
    if not len(xs):
        return int(0.12 * H)
    bw, bh = xs.max() - xs.min() + 1, ys.max() - ys.min() + 1
    room_w, room_h = (W * 0.9, H * 0.42) if side == "bottom" else (W * 0.46, H * 0.8)
    return int(max(24, min(50 * room_w / bw, 50 * room_h / bh, 0.3 * H)))


def fade(path, side):
    """A dark fade behind the title (RGBA PNG)."""
    import cv2
    import numpy as np

    a = np.zeros((H, W), np.float32)
    if side == "bottom":
        ramp = np.clip((np.arange(H) - H * 0.45) / (H * 0.55), 0, 1)
        a[:] = ramp[:, None]
    else:
        ramp = np.clip((W * 0.62 - np.arange(W)) / (W * 0.62), 0, 1)
        a[:] = (ramp if side == "left" else ramp[::-1])[None, :]
    rgba = np.zeros((H, W, 4), np.uint8)
    rgba[:, :, 3] = (a**1.3 * 185).astype(np.uint8)
    cv2.imwrite(str(path), rgba)


def compose(f, at, face, info, dest, title, side_set, kit, logo, bdir, tmp):
    """One thumbnail from second `at` of f (or the image f); face is on the AW-wide copy."""
    w, h = info["w"], info["h"]
    scale = w / AW
    wide = w * 9 >= h * 16 * 0.8  # close enough to 16:9 to crop
    fit_w = round(w * H / h)  # the whole picture's width when it is not cropped
    side = side_set
    if side == "auto":
        if not wide:  # the picture to one side, the title in the room left over
            side = "right" if fit_w <= W * 0.6 else "bottom"
        elif face is None:
            side = "bottom"
        else:
            side = "right" if (face[0] + face[2] / 2) * scale < w / 2 else "left"
    if not title:
        side = None
    graph = []
    if wide:
        k = max(W / w, H / h)
        z = 1.0
        fx = fy = None
        if face is not None:
            fx = (face[0] + face[2] / 2) * scale * k
            fy = (face[1] + face[3] / 2) * scale * k
            fw = face[2] * scale * k
            # zoom in on a small face (a quarter of the width reads well), and far
            # enough that it can sit on the side away from the title
            want = {"left": 0.68, "right": 0.32}.get(side, 0.5) * W
            z = min(1.8, max(1.0, 0.25 * W / fw))
            while z < 2.2 and not 0 <= fx * z - want <= w * k * z - W:
                z += 0.05
            z = min(z, 2.2)
        sw, sh = math.ceil(w * k * z / 2) * 2, math.ceil(h * k * z / 2) * 2
        cx, cy = sw / 2, sh / 2
        if fx is not None:
            cx = fx * z - want + W / 2
            cy = fy * z + H * 0.08  # eyes a little above the middle
        x = int(min(max(cx - W / 2, 0), sw - W))
        y = int(min(max(cy - H / 2, 0), sh - H))
        graph.append(f"[0:v]scale={sw}:{sh}:flags=lanczos,crop={W}:{H}:{x}:{y}")
    else:  # tall or square: the whole picture over a blurred copy, away from the title
        m = W // 25
        at_x = {"right": f"{m}", "left": f"W-w-{m}"}.get(side, "(W-w)/2")
        graph.append(
            f"[0:v]split[a][b];[a]scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},"
            f"boxblur=30:3,eq=brightness=-0.1[bg];[b]scale={W}:{H}:force_original_aspect_ratio=decrease[fg];"
            f"[bg][fg]overlay={at_x}:(H-h)/2"
        )
    graph[-1] += ",eq=contrast=1.06:saturation=1.15,unsharp=5:5:0.5,setsar=1[p]"
    ins = []
    if at is not None:
        ins += ["-ss", f"{at:.3f}"]
    ins += ["-i", str(f)]
    last = "p"
    n = 1
    if side:
        fade(tmp / "fade.png", side)
        ins += ["-i", str(tmp / "fade.png")]
        graph.append(f"[{last}][{n}:v]overlay=0:0[q]")
        last, n = "q", n + 1
        title_ass(
            tmp / "t.ass", title, side, kit, fit_title(tmp, title, side, kit, bdir)
        )
        fonts = f":fontsdir={bdir}" if bdir else ""
        graph.append(f"[{last}]ass={tmp / 't.ass'}{fonts}[r]")
        last = "r"
    if logo:
        lw = int(W * float(kit["LOGO_SIZE"]) * 0.8)
        m = W // 28
        pos = (
            f"{m}:{m}" if side == "left" else f"W-w-{m}:{m}"
        )  # top corner on the title's side
        ins += ["-i", str(logo)]
        graph.append(f"[{n}:v]scale={lw}:-1[lg];[{last}][lg]overlay={pos}[s]")
        last = "s"
    for q in (2, 4, 6, 9):
        cmd = ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", *ins]
        cmd += [
            "-filter_complex",
            ";".join(graph),
            "-map",
            f"[{last}]",
            "-frames:v",
            "1",
            "-q:v",
            str(q),
            str(dest),
        ]
        subprocess.run(cmd, check=True)
        if dest.stat().st_size <= MAX_BYTES:
            break
    return side


def thumb(src, out):
    import cv2

    from prod_reframe import detector

    count = env_int("COUNT", 3, range(1, 7))
    title = os.environ.get("TITLE", "").strip()
    side_set = os.environ.get("SIDE", "auto")
    if side_set not in ("auto", "left", "right", "bottom"):
        sys.exit(f"SIDE must be auto, left, right or bottom: {side_set}")
    at_list = None
    if os.environ.get("AT"):
        try:
            at_list = [float(x) for x in os.environ["AT"].split(",") if x.strip()]
        except ValueError:
            sys.exit(f"AT must be seconds, e.g. AT=12.5,40: {os.environ['AT']}")
    kit, logo, bdir = brand()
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
        with tempfile.TemporaryDirectory() as tmp:
            for i, (t, s, face) in enumerate(picks, 1):
                dest = pathlib.Path(out, f"{f.stem}_thumb{i}.jpg")
                side = compose(
                    f,
                    t,
                    face,
                    info,
                    dest,
                    title,
                    side_set,
                    kit,
                    logo,
                    bdir,
                    pathlib.Path(tmp),
                )
                where = f"{t:7.1f} s" if t is not None else "image"
                what = (
                    ("face" if face else "no face")
                    + (f", title {side}" if side else "")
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
