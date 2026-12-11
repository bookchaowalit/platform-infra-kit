"""prod-ai blur: faces and license plates blurred in videos and pictures.

  prod-ai blur <input> <out>

Faces are found with YuNet (OpenCV, MIT), the finder the other face tools use,
on a copy up to twice as big so small faces far away are found; license plates with a YOLOv9 plate finder (open-image-models by ankandrew, MIT,
28.6 MB ONNX), on the whole frame and, in a big frame, also on four overlapping
quarters so a small plate far away is not missed. Offline, on the GPU when
there is one.

In a video each face and plate is followed from frame to frame. A frame where
it was not found (a turned head, motion blur) is filled from the frames around
it, and each blur starts HOLD seconds before it was first seen and ends HOLD
after it was last seen, so nothing shows for a frame or two.

Output per file: <name>_blur.mp4 (sound kept as it is) or <name>_blur.jpg/.png,
<name>_check.jpg (the frame with the most found: before, each find outlined,
red a face and yellow a plate | after) and a part of blur.txt.

Settings (prod ai blur <project> KEY=VALUE):
  WHAT=faces,plates  what to hide: faces, plates or both
  STYLE=blur         blur, pixel (big squares) or black (a filled box)
  PAD=0.25           each area made bigger by this share, so hair, ears and a
                     plate's frame are covered too (0 - 1)
  HOLD=0.5           seconds the blur stays before and after a face or plate
                     is seen (0 - 3)
  KEEP=0             faces left sharp: the N biggest (the speaker: KEEP=1); in a
                     video, those on screen the most
  FACE_SCORE=0.5     how sure the face finder must be (0.3 - 0.95); lower finds
                     more, and blurs more that is not a face
  PLATE_SCORE=0.35   the same for plates (0.1 - 0.95)
"""

import itertools
import os
import pathlib
import subprocess
import sys
import time

import numpy as np

from prod_ai import (
    COPY_AUDIO,
    IMAGE,
    MODELS,
    VIDEO,
    env_int,
    fetch_model,
    inputs,
    nvenc_ok,
    video_info,
)
from prod_assemble import venc
from prod_eyes import colours
from prod_gen import env_float
from prod_reframe import YUNET_SHA256, YUNET_URL

PLATE_URL = (
    "https://github.com/ankandrew/open-image-models/releases/download/assets/"
    "yolo-v9-s-608-license-plates-end2end.onnx"
)
PLATE_SHA256 = "2b878b38d9aa07b6ddc3ea75c4ffcb39869bc5c218e0a14002f60ab2f7b0be9a"
PLATE_SIZE = 608  # the model's input, square
LOOK = 3840  # faces are looked for in a copy no longer than this
LINK = 1.0  # seconds a face or plate may be lost and still be the same one
SMALL = 48  # from the doubled copy only faces narrower than this are kept
MIN_SEEN = 3  # in a video, a find seen in fewer frames is a flicker ...
SURE = 0.8  # ... unless the finder was at least this sure of it
CREDIT = (
    "Faces: YuNet (OpenCV, MIT); plates: YOLOv9 plate finder from "
    "open-image-models (ankandrew, MIT); offline."
)


def settings():
    words = os.environ.get("WHAT", "faces,plates").lower().replace(" ", "").split(",")
    what = {{"face": "faces", "plate": "plates"}.get(w, w) for w in words if w}
    if not what or not what <= {"faces", "plates"}:
        sys.exit("WHAT: faces, plates or faces,plates")
    style = os.environ.get("STYLE", "blur").lower()
    if style not in ("blur", "pixel", "black"):
        sys.exit("STYLE: blur, pixel or black")
    return {
        "what": what,
        "style": style,
        "pad": env_float("PAD", 0.25, 0.0, 1.0),
        "hold": env_float("HOLD", 0.5, 0.0, 3.0),
        "keep": env_int("KEEP", 0),
        "face_score": env_float("FACE_SCORE", 0.5, 0.3, 0.95),
        "plate_score": env_float("PLATE_SCORE", 0.35, 0.1, 0.95),
    }


class Finder:
    """Finds faces and plates in a BGR frame: [(kind, x1, y1, x2, y2, score)]."""

    def __init__(self, s):
        import cv2

        cv2.setNumThreads(os.cpu_count() or 4)  # the default here is one thread
        self.cv2, self.s = cv2, s
        self.face = None
        if "faces" in s["what"]:
            model = fetch_model(
                MODELS / "yunet" / "face_detection_yunet_2023mar.onnx",
                YUNET_URL,
                YUNET_SHA256,
            )
            self.face = cv2.FaceDetectorYN.create(
                str(model), "", (320, 320), s["face_score"], 0.3, 500
            )
        self.plate = None
        if "plates" in s["what"]:
            import onnxruntime as ort

            ort.set_default_logger_severity(3)
            model = fetch_model(
                MODELS / "plates" / "yolo-v9-s-608-license-plates-end2end.onnx",
                PLATE_URL,
                PLATE_SHA256,
            )
            self.plate = ort.InferenceSession(
                str(model), providers=["CUDAExecutionProvider", "CPUExecutionProvider"]
            )
            self.plate_in = self.plate.get_inputs()[0].name

    def faces_at(self, img, k):
        cv2 = self.cv2
        h, w = img.shape[:2]
        look = img
        if abs(k - 1) > 0.01:
            look = cv2.resize(
                img,
                (round(w * k), round(h * k)),
                interpolation=cv2.INTER_CUBIC if k > 1 else cv2.INTER_AREA,
            )
        self.face.setInputSize((look.shape[1], look.shape[0]))
        _, found = self.face.detect(look)
        out = []
        for row in [] if found is None else found:
            x, y, bw, bh = (float(v) / k for v in row[:4])
            out.append((x, y, x + bw, y + bh, float(row[14])))
        return out

    def faces(self, img):
        """YuNet on the frame, and on a copy twice as big (no longer than LOOK)
        for faces under about 20 pixels, which it misses at their own size. Only
        small faces are taken from the big copy: there it also takes patterns on
        walls and sky for big faces."""
        h, w = img.shape[:2]
        k = min(1.0, LOOK / max(w, h))
        out = self.faces_at(img, k)
        k2 = min(2.0, LOOK / max(w, h))
        if k2 > 1.2:
            out += [f for f in self.faces_at(img, k2) if f[2] - f[0] < SMALL]
        return out

    def plates_in(self, img):
        """Plates in one BGR picture, in its pixels."""
        cv2 = self.cv2
        h, w = img.shape[:2]
        r = PLATE_SIZE / max(h, w)
        nw, nh = round(w * r), round(h * r)
        dw, dh = (PLATE_SIZE - nw) / 2, (PLATE_SIZE - nh) / 2
        im = cv2.resize(img, (nw, nh), interpolation=cv2.INTER_LINEAR)
        top, left = round(dh - 0.1), round(dw - 0.1)
        im = cv2.copyMakeBorder(
            im,
            top,
            PLATE_SIZE - nh - top,
            left,
            PLATE_SIZE - nw - left,
            cv2.BORDER_CONSTANT,
            value=(114, 114, 114),
        )
        x = im.transpose(2, 0, 1)[::-1][None].astype(np.float32) / 255.0
        pred = self.plate.run(None, {self.plate_in: np.ascontiguousarray(x)})[0]
        out = []
        for row in pred:
            score = float(row[6])
            if score < self.s["plate_score"]:
                continue
            x1, y1 = (row[1] - dw) / r, (row[2] - dh) / r
            x2, y2 = (row[3] - dw) / r, (row[4] - dh) / r
            out.append((x1, y1, x2, y2, score))
        return out

    def plates(self, img):
        """The whole frame, and in a big frame also four overlapping quarters, so
        a small plate far away is not missed."""
        h, w = img.shape[:2]
        tiles = [(0, 0, w, h)]
        if max(w, h) > 1.6 * PLATE_SIZE:
            tw, th = round(w * 0.6), round(h * 0.6)
            tiles += [(x, y, x + tw, y + th) for x in (0, w - tw) for y in (0, h - th)]
        found = []
        for x0, y0, x1, y1 in tiles:
            for a, b, c, d, sc in self.plates_in(img[y0:y1, x0:x1]):
                found.append((a + x0, b + y0, c + x0, d + y0, sc))
        return found

    def __call__(self, img):
        out = []
        if self.face is not None:
            out += [("face", *f) for f in merge(self.faces(img))]
        if self.plate is not None:
            out += [("plate", *f) for f in merge(self.plates(img))]
        return out


def merge(found):
    """One box per thing: of boxes that overlap much, or one lying mostly
    inside another (a plate cut by a quarter's edge), the bigger is kept."""
    keep = []
    for f in sorted(found, key=lambda f: -(f[2] - f[0]) * (f[3] - f[1])):
        area = max((f[2] - f[0]) * (f[3] - f[1]), 1e-6)
        dup = False
        for g in keep:
            ix = max(0.0, min(f[2], g[2]) - max(f[0], g[0]))
            iy = max(0.0, min(f[3], g[3]) - max(f[1], g[1]))
            if ix * iy / area > 0.5:
                dup = True
                break
        if not dup:
            keep.append(f)
    return keep


def iou(a, b):
    ix = max(0.0, min(a[2], b[2]) - max(a[0], b[0]))
    iy = max(0.0, min(a[3], b[3]) - max(a[1], b[1]))
    inter = ix * iy
    union = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - inter
    return inter / union if union > 0 else 0.0


def near(a, b):
    """How well box b continues box a: overlap, or a short jump for its size."""
    o = iou(a, b)
    if o > 0:
        return o
    ca = ((a[0] + a[2]) / 2, (a[1] + a[3]) / 2)
    cb = ((b[0] + b[2]) / 2, (b[1] + b[3]) / 2)
    size = max(a[2] - a[0], a[3] - a[1], 1.0)
    d = ((ca[0] - cb[0]) ** 2 + (ca[1] - cb[1]) ** 2) ** 0.5 / size
    return 0.01 if d < 0.6 else 0.0


def tracks(found, fps):
    """Each face and plate followed from frame to frame:
    [{"kind", "seen": {frame: box}}] from found = [[(kind, x1, y1, x2, y2, score)]]."""
    link = max(1, round(LINK * fps))
    out = []
    for n, frame in enumerate(found):
        free = [t for t in out if n - t["last"] <= link]
        for kind, *box, score in sorted(frame, key=lambda f: -f[5]):
            best, score = None, 0.0
            for t in free:
                if t["kind"] == kind and t["last"] < n:
                    s = near(t["seen"][t["last"]], box)
                    if s > score:
                        best, score = t, s
            if best is None:
                best = {"kind": kind, "seen": {}, "last": n, "score": 0.0}
                out.append(best)
            best["seen"][n] = tuple(box)
            best["score"] = max(best["score"], score)
            best["last"] = n
    return out


def spread(t, hold, frames):
    """{frame: box} for every frame the track is hidden in: gaps filled between
    sightings, held for `hold` frames before the first and after the last."""
    seen = sorted(t["seen"])
    out = {}
    for a, b in itertools.pairwise(seen):
        ba, bb = np.array(t["seen"][a]), np.array(t["seen"][b])
        for n in range(a, b):
            out[n] = tuple(ba + (bb - ba) * (n - a) / (b - a))
    out[seen[-1]] = t["seen"][seen[-1]]
    first, last = t["seen"][seen[0]], t["seen"][seen[-1]]
    for n in range(max(0, seen[0] - hold), seen[0]):
        out[n] = first
    for n in range(seen[-1] + 1, min(frames, seen[-1] + hold + 1)):
        out[n] = last
    return out


def kept(tr, keep):
    """The KEEP face tracks left sharp: those on screen the most, then biggest."""
    if keep <= 0:
        return set()
    faces = [t for t in tr if t["kind"] == "face"]

    def weight(t):
        area = np.mean([(b[2] - b[0]) * (b[3] - b[1]) for b in t["seen"].values()])
        return len(t["seen"]) * area

    return {id(t) for t in sorted(faces, key=weight, reverse=True)[:keep]}


def grow(box, pad, w, h, kind):
    x1, y1, x2, y2 = box
    bw, bh = x2 - x1, y2 - y1
    px, py = bw * pad / 2, bh * pad / 2
    if kind == "face":  # YuNet's box stops at the brow: more room above
        y1 -= bh * pad * 0.6
    x1, y1, x2, y2 = x1 - px, y1 - py, x2 + px, y2 + py
    return (
        int(max(0, np.floor(x1))),
        int(max(0, np.floor(y1))),
        int(min(w, np.ceil(x2))),
        int(min(h, np.ceil(y2))),
    )


def hide(cv2, img, areas, style):
    """img with each (kind, x1, y1, x2, y2) area hidden, soft at its edge."""
    h, w = img.shape[:2]
    out = img.copy()
    for kind, x1, y1, x2, y2 in areas:
        bw, bh = x2 - x1, y2 - y1
        if bw < 2 or bh < 2:
            continue
        # work on a margin around the area so the soft edge has room
        m = max(4, round(0.15 * max(bw, bh)))
        X1, Y1, X2, Y2 = max(0, x1 - m), max(0, y1 - m), min(w, x2 + m), min(h, y2 + m)
        roi = img[Y1:Y2, X1:X2]
        if style == "black":
            covered = np.zeros_like(roi)
        elif style == "pixel":
            cells = max(4, round(max(bw, bh) / 10))  # about 10 squares across
            sw = max(1, round(roi.shape[1] / cells))
            sh = max(1, round(roi.shape[0] / cells))
            covered = cv2.resize(
                cv2.resize(roi, (sw, sh), interpolation=cv2.INTER_AREA),
                (roi.shape[1], roi.shape[0]),
                interpolation=cv2.INTER_NEAREST,
            )
        else:
            # shrink, blur, grow back: strong enough that no detail comes back
            f = max(1, round(max(bw, bh) / 24))
            small = cv2.resize(
                roi,
                (max(1, roi.shape[1] // f), max(1, roi.shape[0] // f)),
                interpolation=cv2.INTER_AREA,
            )
            small = cv2.GaussianBlur(small, (0, 0), 2.5)
            covered = cv2.resize(
                small, (roi.shape[1], roi.shape[0]), interpolation=cv2.INTER_LINEAR
            )
        mask = np.zeros(roi.shape[:2], np.float32)
        cx, cy = (x1 + x2) / 2 - X1, (y1 + y2) / 2 - Y1
        if kind == "face":
            cv2.ellipse(
                mask,
                (round(cx), round(cy)),
                (round(bw / 2), round(bh / 2)),
                0,
                0,
                360,
                1.0,
                -1,
            )
        else:
            cv2.rectangle(mask, (x1 - X1, y1 - Y1), (x2 - X1, y2 - Y1), 1.0, -1)
        if style != "black":
            mask = cv2.GaussianBlur(mask, (0, 0), max(1.0, 0.04 * max(bw, bh)))
            # the soft edge lies outside the area: everything inside stays hidden
            mask = np.clip(mask * 2.0, 0, 1)
        a = mask[:, :, None]
        part = out[Y1:Y2, X1:X2].astype(np.float32)
        out[Y1:Y2, X1:X2] = (covered * a + part * (1 - a)).round().astype(np.uint8)
    return out


def check_image(cv2, before, after, areas, dest):
    marked = before.copy()
    h, w = before.shape[:2]
    t = max(2, round(max(h, w) / 500))
    for kind, x1, y1, x2, y2, *_ in areas:
        colour = (0, 0, 255) if kind == "face" else (0, 220, 255)
        cv2.rectangle(marked, (x1, y1), (x2, y2), colour, t)
    k = min(1.0, 1280 / w)
    size = (round(w * k), round(h * k))
    pair = np.hstack(
        [
            cv2.resize(marked, size, interpolation=cv2.INTER_AREA),
            np.full((size[1], 8, 3), 255, np.uint8),
            cv2.resize(after, size, interpolation=cv2.INTER_AREA),
        ]
    )
    cv2.imwrite(str(dest), pair, [cv2.IMWRITE_JPEG_QUALITY, 90])


def picture(cv2, finder, f, out, s):
    img = cv2.imread(str(f), cv2.IMREAD_COLOR)
    if img is None:
        return f"{f.name}: cannot read, skipped"
    h, w = img.shape[:2]
    found = finder(img)
    faces = sorted([x for x in found if x[0] == "face"], key=lambda x: -(x[3] - x[1]))
    left = faces[: s["keep"]]
    areas = [
        (x[0], *grow(x[1:5], s["pad"], w, h, x[0])) for x in found if x not in left
    ]
    after = hide(cv2, img, areas, s["style"])
    ext = ".png" if f.suffix.lower() in (".png", ".tif", ".tiff", ".bmp") else ".jpg"
    dest = out / f"{f.stem}_blur{ext}"
    params = [cv2.IMWRITE_JPEG_QUALITY, 95] if ext == ".jpg" else []
    cv2.imwrite(str(dest), after, params)
    check_image(cv2, img, after, areas, out / f"{f.stem}_check.jpg")
    nf = sum(1 for a in areas if a[0] == "face")
    npl = sum(1 for a in areas if a[0] == "plate")
    kept_note = f", {len(left)} left sharp (KEEP)" if left else ""
    return f"{f.name}: {nf} face(s), {npl} plate(s) hidden{kept_note}"


def decoder(f, col):
    return subprocess.Popen(
        ["ffmpeg", "-v", "error", "-i", str(f), "-map", "0:v:0", "-vf", col["dec"],
         "-f", "rawvideo", "-pix_fmt", "bgr24", "-"],
        stdout=subprocess.PIPE,
    )  # fmt: skip


def frames_of(dec, w, h):
    size = w * h * 3
    while True:
        buf = dec.stdout.read(size)
        if len(buf) < size:
            break
        yield np.frombuffer(buf, np.uint8).reshape(h, w, 3)
    dec.stdout.close()
    dec.wait()


def video(cv2, finder, f, out, s):
    info = video_info(f)
    if not info:
        return f"{f.name}: no video stream, skipped"
    w, h = info["w"], info["h"]
    fps = float(info["fps"]) or 25.0
    col = colours(f, h)
    t0 = time.time()
    found = [finder(img) for img in frames_of(decoder(f, col), w, h)]
    look = time.time() - t0
    total = len(found)
    if not total:
        return f"{f.name}: no frames read, skipped"
    tr = tracks(found, fps)
    flickers = [t for t in tr if len(t["seen"]) < MIN_SEEN and t["score"] < SURE]
    tr = [t for t in tr if not (len(t["seen"]) < MIN_SEEN and t["score"] < SURE)]
    sharp = kept(tr, s["keep"])
    hold = round(s["hold"] * fps)
    per = [[] for _ in range(total)]
    filled = 0
    for t in tr:
        if id(t) in sharp:
            continue
        cover = spread(t, hold, total)
        filled += len(cover) - len(t["seen"])
        for n, box in cover.items():
            per[n].append((t["kind"], *grow(box, s["pad"], w, h, t["kind"])))
    best = max(range(total), key=lambda n: len(per[n]))
    dest = out / f"{f.stem}_blur.mp4"
    audio = (
        ["-c:a", "copy"]
        if info["audio"] in COPY_AUDIO
        else ["-c:a", "aac", "-b:a", "192k"]
    )
    enc = subprocess.Popen(
        ["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "bgr24",
         "-s", f"{w}x{h}", "-r", str(info["fps"]), "-i", "-", "-i", str(f),
         "-map", "0:v", "-map", "1:a?", "-vf", col["enc"], *venc(nvenc_ok(), final=True),
         *col["tags"], *audio, "-movflags", "+faststart", str(dest)],
        stdin=subprocess.PIPE,
    )  # fmt: skip
    for n, img in enumerate(frames_of(decoder(f, col), w, h)):
        after = hide(cv2, img, per[n], s["style"]) if n < total and per[n] else img
        if n == best:
            check_image(cv2, img, after, per[n], out / f"{f.stem}_check.jpg")
        enc.stdin.write(after.tobytes())
    enc.stdin.close()
    if enc.wait() != 0:
        sys.exit(f"{f.name}: encoding failed")
    kinds = {"face": 0, "plate": 0}
    for t in tr:
        if id(t) not in sharp:
            kinds[t["kind"]] += 1
    hidden = sum(1 for p in per if p)
    kept_note = f", {len(sharp)} face(s) left sharp (KEEP)" if sharp else ""
    return (
        f"{f.name}: {kinds['face']} face(s) and {kinds['plate']} plate(s) followed{kept_note}; "
        f"something hidden in {hidden} of {total} frames; {filled} frame(s) covered "
        f"where one was lost for a moment or by HOLD; {len(flickers)} find(s) seen "
        f"under {MIN_SEEN} frames left alone as flickers; looked in {look:.0f}s, "
        f"done in {time.time() - t0:.0f}s"
    )


def blur(src, out):
    os.environ.setdefault("OPENCV_LOG_LEVEL", "ERROR")
    import cv2

    s = settings()
    out = pathlib.Path(out)
    files = inputs(src, VIDEO | IMAGE)
    finder = Finder(s)
    report = []
    for f in files:
        line = (video if f.suffix.lower() in VIDEO else picture)(cv2, finder, f, out, s)
        print(line, flush=True)
        report.append(line)
    what = " and ".join(sorted(s["what"]))
    report += [
        "",
        f"Hidden: {what}, STYLE={s['style']}, PAD={s['pad']}, HOLD={s['hold']}s.",
        "Watch the whole result before posting: a face seen from the side or far",
        "away, or a plate at a sharp angle or in the dark, can be missed. Lower",
        "FACE_SCORE or PLATE_SCORE to find more; <name>_check.jpg shows what was found.",
        CREDIT,
    ]
    (out / "blur.txt").write_text("\n".join(report) + "\n")
    print(f"blurred {len(files)} file(s)")
