"""prod-ai eyes: eyes turned to the camera in talking video (eye contact).

For someone who reads a script or looks at a screen just beside the camera: in
every frame the iris and pupil of each eye are slid back toward the middle of
the eye opening as one piece, and the white of the eye is stretched to fill, so
they seem to look into the lens. It works on the original pixels at full
resolution (no picture is drawn anew) and corrects only small turns: when the
person clearly looks elsewhere, blinks or turns away, their eyes are left as
they are. Looking to the side is corrected well; looking up or down only in
part (the lids hide the top and bottom of the iris, so that is measured less
surely), and eyes narrowed by a smile or smaller than about 14 pixels are left.

How: a face finder (YuNet) and Google's face mesh with iris points (MediaPipe,
Apache-2.0, 5 MB, fetched on first use, pinned) find each eye in every frame;
the iris is then found in the picture itself (the darkest disc in the eye
opening), and where it sits between the eye's corners says where the eye looks,
after allowing for a head turned left, right, up or down. Free and local, on the
CPU; faster than the video plays.

Settings:
  STRENGTH=1    how much of the turn to take back (0-1; 0.7 leaves a little)
  MAX=0.25      the largest turn corrected, in eye widths (0.05-0.4); a bigger
                turn counts as looking away on purpose and is left alone
  AIM=0,0       where "the camera" is, as a turn in eye widths across and down
                (for example AIM=0,-0.03 if the eyes should end a little higher)
  HEAD=1        allow for the head's turn; HEAD=0 centres the iris in the eye
  FACES=4       the most faces corrected in one picture (the biggest first)
Output per video: <name>_eyes.mp4 with the original sound, <name>_eyes_check.jpg
(the eyes before | after at the moments with the biggest change) and eyes.txt.
"""

import os
import pathlib
import subprocess
import sys
import time

import numpy as np

from prod_ai import COPY_AUDIO, MODELS, VIDEO, fetch_model, inputs, nvenc_ok, video_info
from prod_assemble import venc
from prod_gen import env_float
from prod_reframe import YUNET_SHA256, YUNET_URL

MESH_REV = "e9affe508f4bbb71de0d933e2f160cdc082d0bd1"
MESH_URL = (
    "https://raw.githubusercontent.com/berkayozdemr/icontact/"
    f"{MESH_REV}/crates/ec-vision/models/face_landmarks_detector.onnx"
)
MESH_SHA256 = "d5a3c17bca60e48dc1e8ff8cea0db59e0d38f12d55a4a5cfeebd7d5f5ef1e49a"
LICENCE = (
    "Face mesh: Google MediaPipe face landmarker (Apache-2.0), as ONNX from the "
    "icontact project; face finder: YuNet (MIT)."
)

# MediaPipe mesh points. Each eye: corner on the picture's left (a), on its right
# (b), the upper and lower lid from a to b, and the iris centre.
EYES = {
    "R": {  # the person's right eye: on the picture's left
        "a": 33,
        "b": 133,
        "up": [33, 246, 161, 160, 159, 158, 157, 173, 133],
        "low": [33, 7, 163, 144, 145, 153, 154, 155, 133],
        "iris": 468,
    },
    "L": {
        "a": 362,
        "b": 263,
        "up": [362, 398, 384, 385, 386, 387, 388, 466, 263],
        "low": [362, 382, 381, 380, 374, 373, 390, 249, 263],
        "iris": 473,
    },
}
KEEP = sorted(
    {i for e in EYES.values() for k in ("up", "low") for i in e[k]}
    | {468, 469, 470, 471, 472, 473, 474, 475, 476, 477, 10, 152, 1}
)
EYEBALL = 0.33  # eyeball centre behind the corners, in eye widths (head allowance)
MIN_EYE = 14  # eye width in pixels below which nothing is done
DETECT_EVERY = 12
EXACT = "accurate_rnd+full_chroma_int"


class OneEuro:
    """One-euro filter over arrays: steady when still, quick when moving."""

    def __init__(self, fps, mincut=1.2, beta=0.4, dcut=1.0):
        self.dt, self.mincut, self.beta, self.dcut = 1.0 / fps, mincut, beta, dcut
        self.x = self.dx = None

    def alpha(self, cut):
        tau = 1.0 / (2 * np.pi * cut)
        return 1.0 / (1.0 + tau / self.dt)

    def __call__(self, x, scale=1.0):
        if self.x is None:
            self.x, self.dx = x.copy(), np.zeros_like(x)
            return x
        dx = (x - self.x) / self.dt
        self.dx += self.alpha(self.dcut) * (dx - self.dx)
        cut = self.mincut + self.beta * np.abs(self.dx) / scale
        self.x = self.x + self.alpha(cut) * (x - self.x)
        return self.x


class Face:
    def __init__(self, box, fps):
        self.box = box  # x, y, w, h, right eye x, y, left eye x, y
        self.pts = None  # last mesh (478 x 3) in picture coordinates
        self.lost = 0
        self.smooth = OneEuro(fps)
        self.head = OneEuro(fps, mincut=0.4, beta=0.0)
        self.turn = OneEuro(fps, mincut=0.8, beta=0.0)
        self.weight = 0.0


def mesh_session():
    import onnxruntime as ort

    path = fetch_model(
        MODELS / "mediapipe" / "face_landmarks.onnx", MESH_URL, MESH_SHA256
    )
    opts = ort.SessionOptions()
    opts.log_severity_level = 3
    return ort.InferenceSession(str(path), opts, providers=["CPUExecutionProvider"])


def roi(face):
    """Centre, side and angle of the square the mesh looks at."""
    if face.pts is not None:
        p = face.pts[:, :2]
        lo, hi = p.min(0), p.max(0)
        c = (lo + hi) / 2
        side = float(max(hi - lo)) * 1.5
        a, b = p[33], p[263]
    else:
        x, y, w, h = face.box[:4]
        c = np.array([x + w / 2, y + h / 2])
        side = float(max(w, h)) * 1.6
        a, b = face.box[4:6], face.box[6:8]
    ang = float(np.degrees(np.arctan2(b[1] - a[1], b[0] - a[0])))
    return c, side, ang


def run_mesh(sess, img, face):
    import cv2

    c, side, ang = roi(face)
    m = cv2.getRotationMatrix2D((float(c[0]), float(c[1])), ang, 256.0 / side)
    m[:, 2] += (128 - c[0], 128 - c[1])
    crop = cv2.warpAffine(img, m, (256, 256), flags=cv2.INTER_LINEAR)
    x = cv2.cvtColor(crop, cv2.COLOR_BGR2RGB).astype(np.float32)[None] / 255.0
    lm, pres, _ = sess.run(None, {sess.get_inputs()[0].name: x})
    pts = lm.reshape(478, 3).astype(np.float64)
    inv = cv2.invertAffineTransform(m)
    out = np.empty_like(pts)
    out[:, :2] = pts[:, :2] @ inv[:, :2].T + inv[:, 2]
    out[:, 2] = pts[:, 2] * side / 256.0
    return out, float(pres.ravel()[0])


def eye_frame(p, e):
    a, b = p[e["a"], :2], p[e["b"], :2]
    w = float(np.linalg.norm(b - a))
    u = (b - a) / max(w, 1e-6)
    n = np.array([-u[1], u[0]])  # across the eye, pointing down the picture
    return a, b, w, u, n


def find_iris(img, p, e):
    """The iris centre found in the picture: the darkest disc inside the eye opening,
    near where the mesh puts it (the mesh alone under-reads a turned eye)."""
    import cv2

    _, _, w, _, _ = eye_frame(p, e)
    centre = p[e["iris"], :2]
    if w < MIN_EYE:
        return centre, 0.0
    ring = np.array([p[i, :2] for i in e["up"] + e["low"][::-1]])
    lo = np.maximum(np.floor(ring.min(0) - 2).astype(int), 0)
    hi = np.minimum(
        np.ceil(ring.max(0) + 2).astype(int), [img.shape[1] - 1, img.shape[0] - 1]
    )
    if np.any(hi - lo < 6):
        return centre, 0.0
    gray = cv2.cvtColor(img[lo[1] : hi[1] + 1, lo[0] : hi[0] + 1], cv2.COLOR_BGR2GRAY)
    gray = gray.astype(np.float32)
    mask = np.zeros(gray.shape, np.uint8)
    cv2.fillPoly(mask, [np.round(ring - lo).astype(np.int32)], 1)
    mask = cv2.erode(mask, np.ones((3, 3), np.uint8)).astype(np.float32)
    if mask.sum() < 20:
        return centre, 0.0
    inside = gray[mask > 0]
    bright = float(np.percentile(inside, 90))  # the white of the eye
    dark = np.clip(bright - gray, 0, None) * mask
    rad = np.mean([np.linalg.norm(p[e["iris"] + k, :2] - centre) for k in range(1, 5)])
    rad = float(np.clip(rad, 0.12 * w, 0.3 * w))
    size = int(2 * round(rad) + 1)
    disc = np.zeros((size, size), np.float32)
    cv2.circle(disc, (size // 2, size // 2), round(rad), 1.0, -1)
    seen = cv2.filter2D(mask, -1, disc, borderType=cv2.BORDER_CONSTANT)
    score = cv2.filter2D(dark, -1, disc, borderType=cv2.BORDER_CONSTANT) / np.maximum(
        seen, 1
    )
    score *= np.clip(
        seen / (0.45 * disc.sum()), 0, 1
    )  # most of the disc must be visible
    yy, xx = np.mgrid[0 : gray.shape[0], 0 : gray.shape[1]]
    near = np.hypot(xx + lo[0] - centre[0], yy + lo[1] - centre[1]) < 0.3 * w
    score = np.where(near & (mask > 0), score, 0)
    k = int(np.argmax(score))
    y, x = divmod(k, gray.shape[1])
    if score[y, x] <= 0:
        return centre, 0.0

    # sub-pixel: fit a parabola through the neighbours
    def sub(c0, cm, cp):
        den = cm - 2 * c0 + cp
        return (
            0.0 if abs(den) < 1e-6 else float(np.clip(0.5 * (cm - cp) / den, -0.5, 0.5))
        )

    fx = sub(
        score[y, x], score[y, max(x - 1, 0)], score[y, min(x + 1, gray.shape[1] - 1)]
    )
    fy = sub(
        score[y, x], score[max(y - 1, 0), x], score[min(y + 1, gray.shape[0] - 1), x]
    )
    found = np.array([x + fx + lo[0], y + fy + lo[1]])
    contrast = float(score[y, x] / max(bright, 1.0))  # how much darker the iris is
    return found, contrast


def measure(p, img=None):
    """Where both eyes look (across, down; eye widths), how open they are, width."""
    looks, opens, widths = [], [], []
    for e in EYES.values():
        a, b, w, u, n = eye_frame(p, e)
        mid = (a + b) / 2
        c = p[e["iris"], :2] - mid
        across = c @ u
        if img is not None:  # across from the picture; down stays the mesh's
            found, contrast = find_iris(img, p, e)
            if contrast > 0.15:
                across = (found - mid) @ u
        c = across * u + (c @ n) * n
        looks.append([c @ u / w, c @ n / w])
        up = p[e["up"][4], :2] - mid
        low = p[e["low"][4], :2] - mid
        opens.append((low @ n - up @ n) / w)
        widths.append(w)
    wts = np.array(widths) / sum(widths)
    look = (np.array(looks) * wts[:, None]).sum(0)
    return look, min(opens), min(widths)


def head_turn(p):
    """Where the iris sits when the eyes look into the lens, from the head's turn."""
    a, b = p[33], p[263]
    yaw = np.arctan2(b[2] - a[2], b[0] - a[0] + 1e-6)
    top, chin = p[10], p[152]
    pitch = np.arctan2(chin[2] - top[2], chin[1] - top[1] + 1e-6)
    return np.array([EYEBALL * np.sin(yaw), -EYEBALL * np.sin(pitch)])


def ramp(x, lo, hi):
    return float(np.clip((x - lo) / (hi - lo), 0.0, 1.0))


def warp_eye(img, p, e, d):
    """Move the iris by d (eye widths, across and down) as one piece; the white of
    the eye stretches to fill, the corners stay and nothing leaves the opening."""
    import cv2

    a, _, w, u, n = eye_frame(p, e)
    if w < MIN_EYE or not np.any(np.abs(d) > 1e-3):
        return
    ring = np.array([p[i, :2] for i in e["up"] + e["low"][::-1]])
    lo = np.maximum(np.floor(ring.min(0) - 0.1 * w).astype(int), 0)
    hi = np.minimum(
        np.ceil(ring.max(0) + 0.1 * w).astype(int), [img.shape[1] - 1, img.shape[0] - 1]
    )
    if np.any(hi - lo < 4):
        return

    def eye_coords(q):
        q = q - a
        return q @ u / w, q @ n / w

    ys, xs = np.mgrid[lo[1] : hi[1] + 1, lo[0] : hi[0] + 1].astype(np.float64)
    rel_x, rel_y = xs - a[0], ys - a[1]
    s = (rel_x * u[0] + rel_y * u[1]) / w  # 0 at corner a, 1 at corner b
    t = (rel_x * n[0] + rel_y * n[1]) / w  # down from the corner line
    up = np.array([eye_coords(p[i, :2]) for i in e["up"]])
    low = np.array([eye_coords(p[i, :2]) for i in e["low"]])
    up, low = up[np.argsort(up[:, 0])], low[np.argsort(low[:, 0])]

    def lids(x):
        return np.interp(x, up[:, 0], up[:, 1]), np.interp(x, low[:, 0], low[:, 1])

    top, bot = lids(s)
    inside = (s > 0) & (s < 1) & (t > top) & (t < bot)
    if not inside.any():
        return
    ring_iris = [e["iris"] + k for k in range(1, 5)]
    centre = p[e["iris"], :2]
    radius = float(np.mean([np.linalg.norm(p[i, :2] - centre) for i in ring_iris])) / w
    radius = float(np.clip(radius, 0.12, 0.3)) * 1.1
    sc, _ = eye_coords(centre)
    d = np.clip(d, -0.15, 0.15)
    sn = float(np.clip(sc + d[0], radius + 0.08, 1 - radius - 0.08))
    dx = sn - sc
    # share of the move each column gets: all of it across the iris's new place,
    # falling evenly to nothing at the two corners
    share = np.interp(s, [0.0, sn - radius, sn + radius, 1.0], [0.0, 1.0, 1.0, 0.0])
    src_s = s - dx * share
    src_t = t - d[1] * share
    top_s, bot_s = lids(src_s)
    margin = 0.01
    src_t = np.clip(src_t, top_s + margin, bot_s - margin)  # never fetch from the lids
    src_s = np.where(inside, src_s, s)
    src_t = np.where(inside, src_t, t)
    mx = (a[0] + w * (src_s * u[0] + src_t * n[0]) - lo[0]).astype(np.float32)
    my = (a[1] + w * (src_s * u[1] + src_t * n[1]) - lo[1]).astype(np.float32)
    patch = img[lo[1] : hi[1] + 1, lo[0] : hi[0] + 1]
    moved = cv2.remap(patch, mx, my, cv2.INTER_CUBIC, borderMode=cv2.BORDER_REFLECT)
    # soften the seam along the lids over about a pixel
    soft = cv2.GaussianBlur(inside.astype(np.float32), (3, 3), 0.7)[..., None]
    patch[:] = (moved * soft + patch * (1 - soft)).round().clip(0, 255).astype(np.uint8)


def colours(f, h):
    """The source's colour matrix and range, so decoding and encoding match it."""
    import json

    data = json.loads(
        subprocess.run(
            ["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
             "stream=color_space,color_range,color_primaries,color_transfer",
             "-of", "json", str(f)],
            check=True, capture_output=True, text=True,
        ).stdout
    )  # fmt: skip
    st = (data.get("streams") or [{}])[0]
    space = st.get("color_space", "")
    if space in ("bt470bg", "smpte170m"):
        matrix = "bt601"
    elif space == "bt709":
        matrix = "bt709"
    else:  # not tagged: what players assume
        matrix = "bt709" if h >= 720 else "bt601"
    rng = "pc" if st.get("color_range") == "pc" else "tv"
    tag = "bt709" if matrix == "bt709" else "smpte170m"
    prim = st.get("color_primaries") or ("bt709" if matrix == "bt709" else "smpte170m")
    trc = st.get("color_transfer") or ("bt709" if matrix == "bt709" else "smpte170m")
    return {
        # accurate_rnd+full_chroma_int: the fast default comes back ~2 levels darker
        "dec": f"scale=in_color_matrix={matrix}:in_range={rng}:flags={EXACT}",
        "enc": f"scale=out_color_matrix={matrix}:out_range={rng}:flags={EXACT},format=yuv420p",
        "tags": ["-colorspace", tag, "-color_primaries", prim, "-color_trc", trc,
                 "-color_range", rng],
    }  # fmt: skip


def detect(det, img, scale):
    import cv2

    small = cv2.resize(img, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
    _, faces = det.detect(small)
    if faces is None:
        return []
    return [f[:8] / scale for f in faces]


def settings():
    aim = os.environ.get("AIM", "0,0").replace(" ", "").split(",")
    try:
        aim = np.array([float(aim[0]), float(aim[1])])
    except (ValueError, IndexError):
        sys.exit("AIM: two numbers, across and down, for example AIM=0,-0.03")
    return {
        "strength": env_float("STRENGTH", 1.0, 0.0, 1.0),
        "max": env_float("MAX", 0.25, 0.05, 0.4),
        "aim": np.clip(aim, -0.2, 0.2),
        "head": os.environ.get("HEAD", "1") != "0",
        "faces": int(env_float("FACES", 4, 1, 8)),
    }


def correct(f, out, sess, s):
    import cv2

    info = video_info(f)
    if not info:
        sys.exit(f"{f.name}: no video stream")
    w, h = info["w"], info["h"]
    fps = float(info["fps"]) or 25.0
    yunet = fetch_model(
        MODELS / "yunet" / "face_detection_yunet_2023mar.onnx", YUNET_URL, YUNET_SHA256
    )
    scale = min(1.0, 960.0 / w)
    det = cv2.FaceDetectorYN.create(
        str(yunet), "", (round(w * scale), round(h * scale)), 0.6, 0.3, 50
    )
    dest = out / f"{f.stem}_eyes.mp4"
    col = colours(f, h)
    dec = subprocess.Popen(
        ["ffmpeg", "-v", "error", "-i", str(f), "-map", "0:v:0", "-vf", col["dec"],
         "-f", "rawvideo", "-pix_fmt", "bgr24", "-"],
        stdout=subprocess.PIPE,
    )  # fmt: skip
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
    faces, frame_bytes, k = [], w * h * 3, 0
    stats = {"frames": 0, "seen": 0, "fixed": 0, "away": 0, "shut": 0, "small": 0}
    turns, best = [], []  # per frame the biggest correction; the top moments
    t0 = time.time()
    while True:
        buf = dec.stdout.read(frame_bytes)
        if len(buf) < frame_bytes:
            break
        img = np.frombuffer(buf, np.uint8).reshape(h, w, 3).copy()
        before = None
        if k % DETECT_EVERY == 0 or not faces:
            boxes = sorted(detect(det, img, scale), key=lambda r: -r[2] * r[3])
            for box in boxes[: s["faces"]]:
                cx, cy = box[0] + box[2] / 2, box[1] + box[3] / 2
                near = [
                    fc
                    for fc in faces
                    if fc.pts is not None
                    and np.hypot(*(fc.pts[:, :2].mean(0) - (cx, cy))) < box[2] * 0.5
                ]
                if not near:
                    faces.append(Face(box, fps))
                else:
                    near[0].box, near[0].lost = box, 0
            faces = faces[: s["faces"]]
        frame_turn = 0.0
        for fc in list(faces):
            pts, pres = run_mesh(sess, img, fc)
            if pres < 0:  # the mesh lost the face
                fc.lost += 1
                fc.pts = None
                if fc.lost > 2:
                    faces.remove(fc)
                continue
            fc.lost = 0
            raw = pts.copy()
            size = float(np.ptp(pts[:, 0]))
            sm = fc.smooth(pts[KEEP, :2], scale=max(size, 1.0) / 100.0)
            pts[KEEP, :2] = sm
            fc.pts = raw  # the next crop follows the unsmoothed face
            look, opened, eye_w = measure(pts, img)
            stats["seen"] += 1
            if eye_w < MIN_EYE:
                stats["small"] += 1
                continue
            want = s["aim"] + (fc.head(head_turn(pts)) if s["head"] else 0.0)
            g = look - want
            away = 1.0 - ramp(float(np.hypot(*g)), s["max"], s["max"] * 1.4)
            shut = ramp(opened, 0.10, 0.17)
            if away < 1:
                stats["away"] += 1
            if shut < 1:
                stats["shut"] += 1
            target = away * shut
            step = 1.0 - np.exp(-1.0 / (0.12 * fps))  # about 0.12 s to fade in or out
            fc.weight += (target - fc.weight) * step
            d = -fc.turn(g) * s["strength"] * fc.weight
            d = np.clip(d, -0.2, 0.2)
            if float(np.hypot(*d)) < 0.004:
                continue
            if before is None:
                before = img.copy()
            for e in EYES.values():
                warp_eye(img, pts, e, d)
            stats["fixed"] += 1
            frame_turn = max(frame_turn, float(np.hypot(*d)))
            if len(best) < 4 or frame_turn > best[-1][0]:
                lo = pts[[33, 263], :2].min(0)
                hi = pts[[33, 263], :2].max(0)
                best.append((frame_turn, k, before, img.copy(), lo, hi))
                best.sort(key=lambda x: -x[0])
                spaced = []
                for item in best:  # keep moments at least 2 s apart
                    if all(abs(item[1] - o[1]) > 2 * fps for o in spaced):
                        spaced.append(item)
                best = spaced[:4]
        turns.append(frame_turn)
        enc.stdin.write(img.tobytes())
        stats["frames"] += 1
        k += 1
    enc.stdin.close()
    dec.wait()
    if enc.wait() != 0:
        sys.exit(f"{f.name}: encoding failed")
    check = out / f"{f.stem}_eyes_check.jpg"
    rows = []
    for turn, frame, b, a, lo, hi in sorted(best, key=lambda x: x[1]):
        span = hi - lo
        x0, x1 = int(lo[0] - span[0] * 0.35), int(hi[0] + span[0] * 0.35)
        y0, y1 = int(lo[1] - span[0] * 0.3), int(hi[1] + span[0] * 0.3)
        x0, y0 = max(x0, 0), max(y0, 0)
        pair = [cv2.resize(im[y0:y1, x0:x1], (640, max(1, round(640 * (y1 - y0) / max(1, x1 - x0)))),
                           interpolation=cv2.INTER_CUBIC) for im in (b, a)]  # fmt: skip
        row = np.hstack(
            [pair[0], np.full((pair[0].shape[0], 8, 3), 255, np.uint8), pair[1]]
        )
        cv2.putText(row, f"{frame / fps:.1f}s  {turn * 100:.0f}% of an eye width",
                    (10, 28), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (255, 255, 255), 2)  # fmt: skip
        rows.append(row)
    if rows:
        width = max(r.shape[1] for r in rows)
        rows = [
            np.pad(r, ((0, 8), (0, width - r.shape[1]), (0, 0)), constant_values=255)
            for r in rows
        ]
        cv2.imwrite(str(check), np.vstack(rows), [cv2.IMWRITE_JPEG_QUALITY, 90])
    took = time.time() - t0
    n = max(stats["seen"], 1)
    moved = [x for x in turns if x > 0]
    line = (
        f"{f.name}: {stats['frames']} frames in {took:.0f} s; eyes turned in "
        f"{stats['fixed'] / n * 100:.0f}% of the faces seen (by {np.mean(moved) * 100 if moved else 0:.0f}%"
        f" of an eye width on average, at most {max(turns, default=0) * 100:.0f}%); "
        f"left alone: looking away {stats['away'] / n * 100:.0f}%, blinking "
        f"{stats['shut'] / n * 100:.0f}%, eyes too small {stats['small'] / n * 100:.0f}%"
    )
    if stats["seen"] == 0:
        line = f"{f.name}: no face found; copied unchanged"
    print(line, flush=True)
    return line, dest, check if rows else None


def eyes(src, out):
    out = pathlib.Path(out)
    files = [f for f in inputs(src, VIDEO) if not f.stem.endswith("_eyes")]
    if not files:
        sys.exit("prod ai eyes: no video in the project")
    s = settings()
    sess = mesh_session()
    lines = []
    for f in files:
        line, _, _ = correct(f, out, sess, s)
        lines.append(line)
    text = [
        "prod ai eyes: eyes turned to the camera",
        (
            f"settings: STRENGTH={s['strength']:g} MAX={s['max']:g} "
            f"AIM={s['aim'][0]:g},{s['aim'][1]:g} HEAD={int(s['head'])} "
            f"FACES={s['faces']}"
        ),
        *lines,
        "",
        LICENCE,
        (
            "Check <name>_eyes_check.jpg and watch the video: if the eyes look stuck, "
            "use STRENGTH=0.7; if a glance away was pulled back, use a smaller MAX."
        ),
    ]
    (out / "eyes.txt").write_text("\n".join(text) + "\n")
