"""The faces of the people prod_mocap.py follows (FACE=1): the 52 ARKit blendshapes on every frame.

  <litert-venv>/bin/python prod_mocap_face.py <face_landmarker.task> <picture side> <out.npz>
                       (square RGB pictures one after the other on stdin; prod_mocap.py runs it)

The model is Google's MediaPipe face landmarker (Apache 2.0), its three networks run one after the
other as MediaPipe does: where the face is, 478 points on it, the 52 values. They run in LiteRT
(Apache 2.0) in a venv of its own and not in the mediapipe package, which since 1.0 reports its
use to Google: this stays offline.
"""

import csv
import math
import os
import pathlib
import subprocess
import sys
import tempfile
import threading
import zipfile

import numpy as np

TASK = ("face_landmarker.task",
        "https://storage.googleapis.com/mediapipe-models/face_landmarker/face_landmarker/float16/1/",
        "64184e229b263107bc2b804c6625db1341ff2bb731874b0bcc2fe6544e0bc9ff")  # fmt: skip
PYTHON = pathlib.Path.home() / ".local/share/prod/litert-venv/bin/python"
SIDE = 384  # of the pictures handed over

# the model's own order (its first value, how neutral the face is, is left out); tongueOut is ARKit's 52nd
MODEL_NAMES = """browDownLeft browDownRight browInnerUp browOuterUpLeft browOuterUpRight cheekPuff cheekSquintLeft
cheekSquintRight eyeBlinkLeft eyeBlinkRight eyeLookDownLeft eyeLookDownRight eyeLookInLeft eyeLookInRight eyeLookOutLeft
eyeLookOutRight eyeLookUpLeft eyeLookUpRight eyeSquintLeft eyeSquintRight eyeWideLeft eyeWideRight jawForward jawLeft
jawOpen jawRight mouthClose mouthDimpleLeft mouthDimpleRight mouthFrownLeft mouthFrownRight mouthFunnel mouthLeft
mouthLowerDownLeft mouthLowerDownRight mouthPressLeft mouthPressRight mouthPucker mouthRight mouthRollLower
mouthRollUpper mouthShrugLower mouthShrugUpper mouthSmileLeft mouthSmileRight mouthStretchLeft mouthStretchRight
mouthUpperUpLeft mouthUpperUpRight noseSneerLeft noseSneerRight""".split()  # noqa: SIM905
NAMES = [*MODEL_NAMES, "tongueOut"]

# the 146 of the 478 points the last network reads
POINTS = [0, 1, 4, 5, 6, 7, 8, 10, 13, 14, 17, 21, 33, 37, 39, 40, 46, 52, 53, 54, 55, 58, 61, 63, 65, 66, 67, 70, 78, 80,
          81, 82, 84, 87, 88, 91, 93, 95, 103, 105, 107, 109, 127, 132, 133, 136, 144, 145, 146, 148, 149, 150, 152, 153,
          154, 155, 157, 158, 159, 160, 161, 162, 163, 168, 172, 173, 176, 178, 181, 185, 191, 195, 197, 234, 246, 249, 251,
          263, 267, 269, 270, 276, 282, 283, 284, 285, 288, 291, 293, 295, 296, 297, 300, 308, 310, 311, 312, 314, 317,
          318, 321, 323, 324, 332, 334, 336, 338, 356, 361, 362, 365, 373, 374, 375, 377, 378, 379, 380, 381, 382, 384,
          385, 386, 387, 388, 389, 390, 397, 398, 400, 402, 405, 409, 415, 454, 466, 468, 469, 470, 471, 472, 473, 474,
          475, 476, 477]  # fmt: skip


# ---------- in the venv: from a picture to the values ----------


def sample(pic, m, size):
    """The picture through the 2 x 3 matrix m (ours to its pixels), black outside."""
    y, x = np.mgrid[0:size, 0:size] + 0.5
    u = m[0, 0] * x + m[0, 1] * y + m[0, 2] - 0.5
    v = m[1, 0] * x + m[1, 1] * y + m[1, 2] - 0.5
    h, w = pic.shape[:2]
    big = np.zeros((h + 2, w + 2, 3), np.float32)
    big[1:-1, 1:-1] = pic
    u, v = np.clip(u + 1, 0, w + 0.999), np.clip(v + 1, 0, h + 0.999)
    a, b = u.astype(int), v.astype(int)
    p, q = (u - a)[..., None], (v - b)[..., None]
    a2, b2 = np.minimum(a + 1, w + 1), np.minimum(b + 1, h + 1)
    top = big[b, a] * (1 - p) + big[b, a2] * p
    low = big[b2, a] * (1 - p) + big[b2, a2] * p
    return top * (1 - q) + low * q


def anchors():
    out = []
    for cells, each in ((16, 2), (8, 6)):
        for y in range(cells):
            for x in range(cells):
                out += [((x + 0.5) / cells, (y + 0.5) / cells)] * each
    return np.array(out)


class Face:
    def __init__(self, task):
        from ai_edge_litert.interpreter import Interpreter

        self.net = {}
        with zipfile.ZipFile(task) as z:
            for n in ("face_detector", "face_landmarks_detector", "face_blendshapes"):
                net = Interpreter(model_content=z.read(f"{n}.tflite"), num_threads=4)
                net.allocate_tensors()
                self.net[n] = net
        self.anchors = anchors()

    def run(self, name, x):
        net = self.net[name]
        net.set_tensor(net.get_input_details()[0]["index"], x.astype(np.float32)[None])
        net.invoke()
        return [net.get_tensor(d["index"]) for d in net.get_output_details()]

    def find(self, pic):
        """The square round the face nearest to the middle: (middle, side, turn), or nothing."""
        side = pic.shape[0]
        k = side / 128
        x = sample(pic, np.array([[k, 0, 0], [0, k, 0]]), 128) / 127.5 - 1
        boxes, score = sorted(self.run("face_detector", x), key=lambda a: -a.shape[-1])
        score = 1 / (1 + np.exp(-np.clip(score[0, :, 0], -50, 50)))
        good = np.flatnonzero(score > 0.5)
        if not len(good):
            return None
        at = boxes[0, good, :2] / 128 + self.anchors[good]
        i = np.argmax(score[good] - 0.8 * np.linalg.norm(at - 0.5, axis=1))
        eyes = (
            boxes[0, good[i], 4:8].reshape(2, 2) / 128 + self.anchors[good[i]]
        ) * side
        turn = math.atan2(*(eyes[1] - eyes[0])[::-1])
        return at[i] * side, 1.5 * float(max(boxes[0, good[i], 2:4])) / 128 * side, turn

    def points(self, pic, square):
        """The 478 points in the picture and how sure it is that there is a face."""
        middle, side, turn = square
        c, s, k = math.cos(turn), math.sin(turn), side / 256
        r = np.array([[c, -s], [s, c]])
        m = np.column_stack([r * k, middle - r @ [128 * k, 128 * k]])
        out = self.run("face_landmarks_detector", sample(pic, m, 256) / 255)
        flat = next(o for o in out if o.size == 1434).reshape(478, 3)[:, :2]
        sure = float(next(o for o in out if o.ndim == 4 and o.size == 1).item())
        return flat @ m[:, :2].T + m[:, 2], 1 / (1 + math.exp(-max(-50, min(50, sure))))

    def around(self, p):
        """The square round the points."""
        turn = math.atan2(*(p[263] - p[33])[::-1])
        c, s = math.cos(turn), math.sin(turn)
        back = np.array([[c, s], [-s, c]])
        q = p @ back.T
        low, high = q.min(0), q.max(0)
        return back.T @ ((low + high) / 2), 1.5 * max(high - low), turn

    def values(self, pic, passes=2):
        square = self.find(pic)
        for _ in range(passes):  # the second look is round the points of the first
            if square is None:
                return None
            p, sure = self.points(pic, square)
            if sure < 0.5:
                return None
            square = self.around(p)
        # upright, as the values were learned
        c, s = math.cos(square[2]), math.sin(square[2])
        flat = (p - square[0]) @ np.array([[c, -s], [s, c]]) + pic.shape[0] / 2
        return self.run("face_blendshapes", flat[POINTS])[0].reshape(-1)[1:], p


def runner(task, side, out):
    face, values, found, points = Face(task), [], [], []
    side = int(side)
    while len(raw := sys.stdin.buffer.read(side * side * 3)) == side * side * 3:
        got = face.values(np.frombuffer(raw, np.uint8).reshape(side, side, 3))
        found.append(got is not None)
        values.append(got[0] if got else np.zeros(51))
        points.append(got[1] / side if got else np.zeros((478, 2)))
    np.savez(out, values=np.array(values, np.float32), found=np.array(found, bool), points=np.array(points, np.float32))  # fmt: skip


# ---------- outside it ----------


def head_square(p):
    """(middle, side) of the square round a person's head, from the body's points."""
    ears, nose = p[[7, 8], :2].mean(0), p[0, :2]
    trunk = np.linalg.norm(p[[11, 12], :2].mean(0) - p[[23, 24], :2].mean(0))
    wide = np.linalg.norm(p[11, :2] - p[12, :2])
    side = max(0.85 * trunk, 1.1 * wide, 3.5 * np.linalg.norm(p[7, :2] - p[8, :2]), 24)
    return (ears + nose) / 2, side


def one_each(faces, people, here):
    """A face is one person's: none for who is not in sight on a frame, and where two were given
    the same one it stays with the head it is nearer to. Changes `found` in faces."""
    for (_v, found, _w, _p), ok in zip(faces, here):
        found &= ok[: len(found)]
    on = np.array([found for _v, found, _w, _p in faces])
    for f in np.flatnonzero(on.sum(0) > 1):
        at, far = {}, {}
        for who in np.flatnonzero(on[:, f]):
            _v, _f, where, points = faces[who]
            at[who] = points[f] * where[f, 2] + where[f, :2]
            head = head_square(people[who][f])[0]
            far[who] = np.linalg.norm(at[who].mean(0) - head)
        kept = []
        for who in sorted(far, key=far.get):
            span = np.ptp(at[who], 0).max()
            if any(np.linalg.norm(at[who] - at[k], axis=1).mean() < 0.4 * span for k in kept):  # fmt: skip
                faces[who][1][f] = False
            else:
                kept.append(who)


def read_faces(frames, people, count, task, window, here=None):
    """The values of each person's face: [(values [f, 51], found [f], where [f, 3] (left, top,
    side in the frame), points [f, 478, 2])]. people: [f, 33, 4] each in the frames' own pixels,
    or nothing for one face anywhere in the picture. here: [f] of each, where that person is in sight."""
    if not PYTHON.exists():
        raise SystemExit("FACE=1: litert-venv is missing: run ai-setup")
    many = len(people or [0])
    where = np.zeros((count, many, 3))
    env = {
        k: v
        for k, v in os.environ.items()
        if k not in ("LD_LIBRARY_PATH", "PYTHONPATH")
    }
    with tempfile.TemporaryDirectory() as tmp:
        out = pathlib.Path(tmp, "face.npz")
        p = subprocess.Popen(
            [str(PYTHON), str(pathlib.Path(__file__).resolve()), str(task), str(SIDE), str(out)],
            stdin=subprocess.PIPE, stderr=subprocess.PIPE, env=env)  # fmt: skip
        said = []
        ear = threading.Thread(target=lambda: said.append(p.stderr.read()), daemon=True)
        ear.start()
        n = 0
        try:
            for f, pic in enumerate(frames):
                if f >= count:
                    break
                n = f + 1
                for who in range(many):
                    if people:
                        middle, side = head_square(people[who][f])
                    else:
                        h, w = pic.shape[:2]
                        middle, side = np.array([w / 2, h / 2]), max(h, w)
                    where[f, who] = (*(middle - side / 2), side)
                    crop = window(pic, middle, side, SIDE)
                    p.stdin.write(crop[..., ::-1].tobytes())
            p.stdin.close()
        except BrokenPipeError:
            pass
        code = p.wait()
        ear.join(5)
        if code or not out.exists():
            text = b"".join(said).decode(errors="replace")
            raise SystemExit("FACE=1: the face model stopped:\n" + text[-1500:])
        with np.load(out) as z:
            values, found, points = z["values"], z["found"], z["points"]
    out = []
    for who in range(many):
        mine = slice(who, n * many, many)
        out.append((values[mine], found[mine].copy(), where[:n, who], points[mine]))
    if here is not None:
        one_each(out, people, here)
    return out


def rows(values, found, fps, seconds, smooth, fill):
    """The 52 values, without holes, a little smoothed (a blink is short), 0-1."""
    v = np.column_stack([values, np.zeros(len(values))]).astype(float)
    return np.clip(smooth(fill(v, found), fps, min(seconds / 2, 0.12)), 0, 1)


def write_csv(path, v, fps):
    with open(path, "w", encoding="utf-8", newline="") as f:
        out = csv.writer(f, lineterminator="\n")
        out.writerow(["time", *NAMES])
        for i, row in enumerate(v):
            out.writerow([f"{i / fps:.4f}", *(f"{x:.4f}" for x in row)])


def read_csv(path):
    """(the 52 values [f, 52], times) of a file write_csv made."""
    with open(path, encoding="utf-8-sig", newline="") as f:
        r = csv.reader(f)
        head = next(r, [])
        if head[:1] != ["time"] or set(head[1:]) != set(NAMES):
            raise ValueError("not a face file of this tool")
        data = np.array([[float(x) for x in row] for row in r if row])
    if data.ndim != 2 or not len(data):
        raise ValueError("no rows")
    return data[:, [head.index(n) for n in NAMES]], data[:, 0]


def draw(v, size):
    """A simple face that does what the values say, to look at in the preview (as in a mirror
    turned back: its left is on our right, like the person's in the video)."""
    import cv2

    q = np.full((size, size, 3), 245, np.uint8)
    g = dict(zip(NAMES, v))
    k = size / 240

    def at(x, y):
        return int(x * k), int(y * k)

    ink, fine = (60, 60, 60), max(1, round(3 * k))
    cv2.ellipse(q, at(120, 122), at(84, 104), 0, 0, 360, (190, 205, 225), -1, cv2.LINE_AA)  # fmt: skip
    for word, s in (("Right", -1), ("Left", 1)):
        x = 120 + 34 * s
        shut = g[f"eyeBlink{word}"]
        tall = max(1.0, 13 * (1 - shut) * (1 + 0.5 * g[f"eyeWide{word}"]) * (1 - 0.3 * g[f"eyeSquint{word}"]))  # fmt: skip
        cv2.ellipse(q, at(x, 100), at(18, tall), 0, 0, 360, (255, 255, 255), -1, cv2.LINE_AA)  # fmt: skip
        cv2.ellipse(q, at(x, 100), at(18, tall), 0, 0, 360, ink, fine, cv2.LINE_AA)
        if tall > 5:
            out = g[f"eyeLookOut{word}"] - g[f"eyeLookIn{word}"]
            down = g[f"eyeLookDown{word}"] - g[f"eyeLookUp{word}"]
            cv2.circle(q, at(x + 10 * s * out, 100 + 6 * down), max(1, int(min(6, tall - 1) * k)), ink, -1, cv2.LINE_AA)  # fmt: skip
        up, low = g["browInnerUp"], g[f"browDown{word}"]
        inner = at(x - 16 * s, 74 - 14 * up + 10 * low)
        outer = at(x + 20 * s, 74 - 14 * g[f"browOuterUp{word}"] + 5 * low)
        cv2.line(q, inner, outer, ink, fine + 1, cv2.LINE_AA)
    open_ = 46 * max(0.0, g["jawOpen"] - g["mouthClose"]) + 5 * (g["mouthLowerDownLeft"] + g["mouthLowerDownRight"])  # fmt: skip
    wide = 30 * (1 - 0.55 * max(g["mouthPucker"], g["mouthFunnel"]))
    ends = {}
    for word, s in (("Right", -1), ("Left", 1)):
        smile, sad = g[f"mouthSmile{word}"], g[f"mouthFrown{word}"]
        ends[s] = (120 + s * (wide + 10 * smile + 8 * g[f"mouthStretch{word}"]) + 14 * (g["mouthLeft"] - g["mouthRight"]),
                   168 - 14 * smile + 10 * sad)  # fmt: skip
    t = np.linspace(0, 1, 13)[:, None]
    a, b = np.array(ends[-1]), np.array(ends[1])
    middle = np.array([(a[0] + b[0]) / 2, 168.0])
    upper = (1 - t) ** 2 * a + 2 * t * (1 - t) * (middle - [0, 2]) + t**2 * b
    lower = (1 - t) ** 2 * a + 2 * t * (1 - t) * (middle + [0, 2 * open_]) + t**2 * b
    ring = (np.vstack([upper, lower[::-1]]) * k).astype(np.int32)
    if open_ > 3:
        cv2.fillPoly(q, [ring], (60, 40, 120), cv2.LINE_AA)
    cv2.polylines(q, [ring], True, ink, fine, cv2.LINE_AA)
    return q


if __name__ == "__main__":
    runner(*sys.argv[1:4])
