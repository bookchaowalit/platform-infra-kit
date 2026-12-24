"""prod-ai mocap: how a person in a video moves, as a skeleton that other models can use.

  prod-ai mocap <video|folder> <out>

For each pushed video: <name>.bvh (Blender, Unreal, Maya, MotionBuilder, Cascadeur and most 3D
programs read it), <name>_mocap.mp4 (the video with the points found | the skeleton from the
front and from the side) and mocap.txt. Free, on the CPU, offline.

Put it on a model: name the .bvh as that asset's motion in a scene.yaml (prod ai scene):
  hero: {file: hero_rig.glb, height: 1.8, motion: dance.bvh}

One person, the largest in the picture, head to feet in the frame, filmed by a camera that stands
still. Sideways and up and down come from the picture; steps towards the camera and away from it
do not. Hands and faces are not followed. A part that is hidden is guessed.

Settings:
  SMOOTH=0.2     seconds the motion is smoothed over (0-1; more for a noisy video)
  FLOOR=1        1: the feet are kept on the floor (a jump of under a second stays); 0: as found
  START=0 LENGTH=60    the part of the video to read (at most 300 s)

Pose: MediaPipe BlazePose in the OpenCV model zoo (Apache 2.0).
"""

import hashlib
import json
import math
import os
import pathlib
import subprocess
import sys
import tempfile
import urllib.request

import numpy as np
import prod_retarget as rt
from prod_3d import env_num, fail

MODELS = pathlib.Path.home() / ".cache/prod/models/mediapipe"
ZOO = "https://huggingface.co/opencv"
FILES = {
    "person": ("person_detection_mediapipe_2023mar.onnx",
               f"{ZOO}/person_detection_mediapipe/resolve/531b6da87204aa40aa5cc680b4d032dd09b5055e/",
               "47fd5599d6fa17608f03e0eb0ae230baa6e597d7e8a2c8199fe00abea55a701f"),
    "pose": ("pose_estimation_mediapipe_2023mar.onnx",
             f"{ZOO}/pose_estimation_mediapipe/resolve/8cd55743af63a8578effaf144a68cb58f6450fe9/",
             "9d89c599319a18fb7d2e28451a883476164543182bafca5f09eb2cf767ed2f3f"),
}  # fmt: skip
VIDEO = {".mp4", ".mov", ".mkv", ".webm", ".m4v", ".avi"}

# BlazePose's points; its left is the person's own
NOSE, EARS, SHOULDER, ELBOW, WRIST, KNUCKLES, HIP, KNEE, ANKLE, HEEL, TOE = (
    0, (7, 8), (11, 12), (13, 14), (15, 16), ((17, 19), (18, 20)), (23, 24), (25, 26), (27, 28), (29, 30), (31, 32))  # fmt: skip
LINES = [(11, 12), (11, 13), (13, 15), (12, 14), (14, 16), (11, 23), (12, 24), (23, 24), (23, 25), (25, 27), (24, 26),
         (26, 28), (27, 31), (28, 32), (15, 19), (16, 20), (7, 0), (8, 0)]  # fmt: skip


# ---------- finding the points ----------


def model(which):
    import onnxruntime as ort

    name, where, want = FILES[which]
    path = MODELS / name
    if not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest() != want:
        MODELS.mkdir(parents=True, exist_ok=True)
        print(f"mocap: fetching {name} (once)", flush=True)
        # A fixed https address, and the file is checked against its sha256.
        # nosemgrep: python.lang.security.audit.dynamic-urllib-use-detected.dynamic-urllib-use-detected
        with urllib.request.urlopen(where + name, timeout=120) as r:  # noqa: S310
            data = r.read()
        if hashlib.sha256(data).hexdigest() != want:
            fail(f"{name} did not come as expected: try again later")
        # a name of its own: two first runs may fetch at the same time
        with tempfile.NamedTemporaryFile(dir=MODELS, suffix=".part", delete=False) as f:
            f.write(data)
        os.replace(f.name, path)
    return ort.InferenceSession(str(path), providers=["CPUExecutionProvider"])


def anchors():
    """The person finder's places: two a cell of 8 and 16 pixels, six of 32, over 224 x 224."""
    out = []
    for cells, each in ((28, 2), (14, 2), (7, 6)):
        for y in range(cells):
            for x in range(cells):
                out += [((x + 0.5) / cells, (y + 0.5) / cells)] * each
    return np.array(out)


def find_person(net, pic):
    """(middle of the hips, the point at the end of the body's circle) of the largest person."""
    import cv2

    h, w = pic.shape[:2]
    side = max(h, w)
    square = np.zeros((side, side, 3), np.uint8)
    top, left = (side - h) // 2, (side - w) // 2
    square[top : top + h, left : left + w] = pic
    x = (
        cv2.resize(square, (224, 224), interpolation=cv2.INTER_AREA)[..., ::-1].astype(
            np.float32
        )
        / 127.5
        - 1
    )
    got = net.run(None, {net.get_inputs()[0].name: x.transpose(2, 0, 1)[None]})
    boxes, score = sorted(got, key=lambda a: -a.shape[-1])
    score = 1 / (1 + np.exp(-np.clip(score[0, :, 0], -50, 50)))
    good = np.nonzero(score > 0.5)[0]
    if not len(good):
        return None
    at = boxes[0, good, 4:8].reshape(-1, 2, 2) / 224 + anchors()[good][:, None]
    at = at * side - [left, top]
    size = np.linalg.norm(at[:, 1] - at[:, 0], axis=1)
    return at[np.argmax(size * score[good])]


def find_pose(net, pic, circle):
    """The points of the person in that circle: (39 x [x, y, z, seen] in the picture, 39 x 3 in
    metres from the hips, how sure)."""
    import cv2

    middle, end = circle
    r = 1.25 * np.linalg.norm(end - middle)
    if not 4 < r < 1e5:
        return None
    a = math.atan2(end[0] - middle[0], middle[1] - end[1])  # 0: the head is up
    c, s = math.cos(a), math.sin(a)
    k = 2 * r / 256  # from the model's picture to ours
    m = np.array(
        [
            [c * k, -s * k, middle[0] - 128 * k * (c - s)],
            [s * k, c * k, middle[1] - 128 * k * (s + c)],
        ]
    )
    x = cv2.warpAffine(
        pic, m, (256, 256), flags=cv2.INTER_LINEAR | cv2.WARP_INVERSE_MAP
    )
    x = x[..., ::-1].astype(np.float32)[None] / 255
    got = {v.shape: v for v in net.run(None, {net.get_inputs()[0].name: x})}
    sure = float(got[(1, 1)][0, 0])
    if sure < 0.5:
        return None
    p = got[(1, 195)].reshape(39, 5)
    seen = 1 / (1 + np.exp(-np.clip(p[:, 3], -50, 50)))
    xy = p[:, :2] @ m[:, :2].T + m[:, 2]
    world = got[(1, 117)].reshape(39, 3).copy()
    world[:, :2] = world[:, :2] @ np.array([[c, -s], [s, c]]).T
    return np.column_stack([xy, p[:, 2] * k, seen]), world, sure


def follow(frames):
    """The points on every frame: (picture [f, 33, 4], world [f, 33, 3], found [f])."""
    person, pose = model("person"), model("pose")
    circle, flat, world, found = None, [], [], []
    for pic in frames:
        got = find_pose(pose, pic, circle) if circle is not None else None
        if got is None and (circle := find_person(person, pic)) is not None:
            got = find_pose(pose, pic, circle)
        found.append(got is not None)
        if got is None:
            circle = None
            flat.append(np.zeros((33, 4)))
            world.append(np.zeros((33, 3)))
            continue
        flat.append(got[0][:33])
        world.append(got[1][:33])
        circle = got[0][33:35, :2]  # where to look on the next frame
    return np.array(flat), np.array(world), np.array(found)


# ---------- from points to a skeleton ----------


def fill(x, good):
    """Frames where nothing was found, from the ones beside them."""
    t = np.arange(len(x))
    flat = x.reshape(len(x), -1)
    out = np.stack([np.interp(t, t[good], c[good]) for c in flat.T], 1)
    return out.reshape(x.shape)


def smooth(x, fps, seconds):
    """A soft average over time that keeps the height of a quick move (Savitzky-Golay)."""
    n = round(seconds * fps) // 2
    if n < 1 or len(x) < 3:
        return x
    n = min(n, (len(x) - 1) // 2)
    t = np.arange(-n, n + 1)
    fit = np.linalg.pinv(np.stack([t**0, t, t**2], 1))[0] if n > 1 else np.ones(3) / 3
    flat = x.reshape(len(x), -1)
    long = np.concatenate(
        [2 * flat[:1] - flat[n:0:-1], flat, 2 * flat[-1:] - flat[-2 : -n - 2 : -1]]
    )
    out = np.stack([np.convolve(c, fit[::-1], "valid") for c in long.T], 1)
    return out.reshape(x.shape)


def up_right(world):
    """MediaPipe's metres (x right, y down, z away) with z up: who faces the camera looks along -y."""
    return np.stack([world[..., 0], world[..., 2], -world[..., 1]], -1)


def mid(p, pair):
    return (p[:, pair[0]] + p[:, pair[1]]) / 2


def metres_a_pixel(flat, p, fps):
    """How large the person is in the picture on each frame."""
    pairs = (
        (11, 23),
        (12, 24),
        (23, 25),
        (24, 26),
        (25, 27),
        (26, 28),
        (11, 13),
        (12, 14),
        (13, 15),
        (14, 16),
    )
    pix = np.stack(
        [np.linalg.norm(flat[:, a, :2] - flat[:, b, :2], axis=1) for a, b in pairs]
    )
    real = np.stack(
        [np.linalg.norm((p[:, a] - p[:, b])[:, [0, 2]], axis=1) for a, b in pairs]
    )
    return smooth(np.sum(real, 0) / np.maximum(np.sum(pix, 0), 1e-6), fps, 1.0)


def depth(way, long):
    """A part's direction with no more depth than its length leaves: bones keep their length, so
    one as long in the picture as it ever gets lies flat in it. (The pose model bends straight
    knees and elbows a little.)"""
    most = np.sqrt(np.maximum(0, long**2 - way[:, 0] ** 2 - way[:, 2] ** 2))
    return np.stack([way[:, 0], np.clip(way[:, 1], -most, most), way[:, 2]], 1)


def true_lengths(flat, p, fps):
    """The points again, from the picture's places and bones that keep their length."""
    k = metres_a_pixel(flat, p, fps)[:, None]
    pic = np.stack([flat[..., 0] * k, p[..., 1], -flat[..., 1] * k], -1)

    def part(a, b, pair=None):
        ways = [
            pic[:, y] - pic[:, x] if isinstance(x, int) else mid(pic, y) - mid(pic, x)
            for x, y in pair or ((a, b),)
        ]
        shown = np.concatenate([np.hypot(w[:, 0], w[:, 2]) for w in ways])
        typical = np.median(np.concatenate([np.linalg.norm(w, axis=1) for w in ways]))
        long = float(np.percentile(shown, 75))
        if long < 0.85 * typical:  # never seen from the side
            long = float(typical)
        way = pic[:, b] - pic[:, a] if isinstance(a, int) else mid(pic, b) - mid(pic, a)
        return depth(way, max(long, 1e-6))

    out = p.copy()
    neck = part(HIP, SHOULDER)
    for line, middle in ((HIP, 0 * neck), (SHOULDER, neck)):
        half = part(line[1], line[0]) / 2
        out[:, line[0]], out[:, line[1]] = middle + half, middle - half
    out[:, :11] = p[:, :11] - mid(p, SHOULDER)[:, None] + neck[:, None]
    for s in (0, 1):
        for a, b, rest in ((SHOULDER, ELBOW, ()), (ELBOW, WRIST, (*KNUCKLES[s], 21 + s)), (HIP, KNEE, ()),
                           (KNEE, ANKLE, (HEEL[s], TOE[s]))):  # fmt: skip
            out[:, b[s]] = out[:, a[s]] + part(a[s], b[s], ((a[0], b[0]), (a[1], b[1])))
            for i in rest:
                out[:, i] = p[:, i] - p[:, b[s]] + out[:, b[s]]
    return out


def travel(flat, p, fps, floor):
    """Where the hips are on each frame, in metres: the picture says how far they went, the size
    of the body in it how many metres that is."""
    metres = float(np.median(metres_a_pixel(flat, p, fps)))
    hips = mid(flat, HIP)[:, :2] * metres
    at = np.stack([hips[:, 0] - hips[0, 0], 0 * hips[:, 0], -hips[:, 1]], 1)
    feet = np.concatenate([p[:, HEEL], p[:, TOE]], 1)[..., 2] - mid(p, HIP)[:, None, 2]
    low = feet.min(1) + at[:, 2]
    if (
        floor
    ):  # what stays off the floor for long is not a jump but the camera or a wrong size
        n = max(1, round(fps / 2))
        base = np.array([low[max(0, i - n) : i + n + 1].min() for i in range(len(low))])
        base = smooth(base, fps, 1.0)
        base = np.minimum(base, low)
    else:
        base = np.percentile(low, 5)
    at[:, 2] -= base
    return at


def skeleton(p):
    """The body at rest, in a T, as long as this person's limbs mostly are."""

    def long(a, b):
        return float(np.median(np.linalg.norm(a - b, axis=1)))

    def limb(a, b):  # the same on both sides
        return (long(p[:, a[0]], p[:, b[0]]) + long(p[:, a[1]], p[:, b[1]])) / 2

    hips, neck = mid(p, HIP), mid(p, SHOULDER)
    wide, broad = (
        long(p[:, HIP[0]], p[:, HIP[1]]) / 2,
        long(p[:, SHOULDER[0]], p[:, SHOULDER[1]]) / 2,
    )
    torso, thigh, shin = long(hips, neck), limb(HIP, KNEE), limb(KNEE, ANKLE)
    upper, fore = limb(SHOULDER, ELBOW), limb(ELBOW, WRIST)
    hand = 0.45 * fore
    ankle, foot = 0.08, max(0.08, limb(HEEL, TOE) * 0.75)
    skull = max(0.12, long(neck, mid(p, EARS)))
    z = ankle + shin + thigh
    top = z + torso
    rows = [
        ("Hips", None, (0, 0, z), (0, 0, z + torso * 0.25)),
        ("Spine", 0, (0, 0, z + torso * 0.25), (0, 0, z + torso * 0.6)),
        ("Chest", 1, (0, 0, z + torso * 0.6), (0, 0, top)),
        ("Neck", 2, (0, 0, top), (0, 0, top + skull * 0.5)),
        ("Head", 3, (0, 0, top + skull * 0.5), (0, 0, top + skull * 1.7)),
    ]
    for side, s in (("Left", 1), ("Right", -1)):
        n = len(rows)
        x = s * broad
        rows += [
            (f"{side}Shoulder", 2, (s * 0.02, 0, top - 0.02), (x, 0, top - 0.02)),
            (f"{side}Arm", n, (x, 0, top - 0.02), (x + s * upper, 0, top - 0.02)),
            (
                f"{side}ForeArm",
                n + 1,
                (x + s * upper, 0, top - 0.02),
                (x + s * (upper + fore), 0, top - 0.02),
            ),
            (
                f"{side}Hand",
                n + 2,
                (x + s * (upper + fore), 0, top - 0.02),
                (x + s * (upper + fore + hand), 0, top - 0.02),
            ),
            (f"{side}UpLeg", 0, (s * wide, 0, z), (s * wide, 0, ankle + shin)),
            (f"{side}Leg", n + 4, (s * wide, 0, ankle + shin), (s * wide, 0, ankle)),
            (f"{side}Foot", n + 5, (s * wide, 0, ankle), (s * wide, -foot, 0)),
        ]
    return [
        {"name": a, "parent": b, "head": np.array(h, float), "tail": np.array(t, float)}
        for a, b, h, t in rows
    ]


def hinge(turn, way, bend, axis):
    """turn, turned about the limb so that its knee or elbow bends the way it does. bend: how the
    limb goes on after the joint; axis: what it bends about at rest."""
    way, n = rt.unit(way), np.cross(way, bend)
    much = np.linalg.norm(n) / max(1e-9, np.linalg.norm(way) * np.linalg.norm(bend))
    sure = min(1.0, max(0.0, (much - 0.2) / 0.3))  # nearly straight: no telling
    if not sure:
        return turn
    a = turn @ axis
    a, n = rt.unit(a - way * (a @ way)), rt.unit(n - way * (n @ way))
    angle = math.atan2(np.cross(a, n) @ way, a @ n)
    return rt.axis_turn(way, angle * sure) @ turn


def solve(p, bones):
    """The turns of the bones on every frame, from the points."""
    x, y, z = np.eye(3)
    name = {b["name"]: i for i, b in enumerate(bones)}
    out = np.tile(np.eye(3), (len(p), len(bones), 1, 1))
    hips, neck = mid(p, HIP), mid(p, SHOULDER)
    pelvis = rt.frame(p[:, HIP[0]] - p[:, HIP[1]], neck - hips)
    chest = rt.frame(p[:, SHOULDER[0]] - p[:, SHOULDER[1]], neck - hips)
    ears = p[:, EARS[0]] - p[:, EARS[1]]
    ahead = p[:, NOSE] - mid(p, EARS)
    side = rt.unit(ears)
    look = rt.unit(ahead - side * np.sum(ahead * side, 1, keepdims=True))
    skull = np.stack([side, -look, np.cross(side, -look)], -1)
    nod = rt.axis_turn(x, math.radians(-15))  # the nose is a little under the ears
    for f in range(len(p)):
        out[f, name["Hips"]], out[f, name["Chest"]] = pelvis[f], chest[f]
        out[f, name["Spine"]] = rt.blend(pelvis[f], chest[f], 0.5)
        head = skull[f] @ nod
        out[f, name["Neck"]], out[f, name["Head"]] = rt.blend(chest[f], head, 0.4), head
        for s, word in enumerate(("Left", "Right")):
            sign = 1 if s == 0 else -1
            a, b, c = p[f, SHOULDER[s]], p[f, ELBOW[s]], p[f, WRIST[s]]
            out[f, name[f"{word}Shoulder"]] = chest[f]
            arm = rt.align(chest[f] @ (sign * x), b - a) @ chest[f]
            arm = hinge(arm, b - a, c - b, -sign * z)  # a forearm folds to the front
            fore = rt.align(arm @ (sign * x), c - b) @ arm
            out[f, name[f"{word}Arm"]], out[f, name[f"{word}ForeArm"]] = arm, fore
            hand = p[f, list(KNUCKLES[s])].mean(0) - c
            bent = rt.align(fore @ (sign * x), hand) @ fore
            out[f, name[f"{word}Hand"]] = rt.blend(fore, bent, 0.6)
            a, b, c = p[f, HIP[s]], p[f, KNEE[s]], p[f, ANKLE[s]]
            thigh = rt.align(pelvis[f] @ -z, b - a) @ pelvis[f]
            thigh = hinge(thigh, b - a, c - b, x)  # a shin folds to the back
            shin = rt.align(thigh @ -z, c - b) @ thigh
            out[f, name[f"{word}UpLeg"]], out[f, name[f"{word}Leg"]] = thigh, shin
            toe = p[f, TOE[s]] - p[f, HEEL[s]]
            flat = shin @ -y
            out[f, name[f"{word}Foot"]] = (
                rt.align(flat, toe) @ shin if flat @ rt.unit(toe) > -0.5 else shin
            )
    return out


def places(bones, turns, root):
    """Where the bones start and end on each frame."""
    heads = np.empty((len(turns), len(bones), 3))
    tails = np.empty_like(heads)
    for i, b in enumerate(bones):
        p = b["parent"]
        heads[:, i] = (
            root
            if p is None
            else heads[:, p] + turns[:, p] @ (b["head"] - bones[p]["head"])
        )
        tails[:, i] = heads[:, i] + turns[:, i] @ (b["tail"] - b["head"])
    return heads, tails


# ---------- videos in and out ----------


def picture_stream(streams):
    """Which video stream to read: the one players show, not a cover picture."""
    real = [
        s for s in streams if not s.get("disposition", {}).get("attached_pic")
    ] or streams
    return next((s for s in real if s.get("disposition", {}).get("default")), real[0])


def read_video(path, start, seconds):
    """(frames as BGR pictures one after the other, width, height, fps), upright, 1280 at most."""
    import cv2

    info = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v", "-show_entries",
                           "stream=index,avg_frame_rate:stream_disposition=default,attached_pic", "-of", "json", str(path)],
                          capture_output=True, text=True, check=False).stdout  # fmt: skip
    try:
        stream = picture_stream(json.loads(info)["streams"])
        a, _slash, b = stream["avg_frame_rate"].partition("/")
        fps = float(a) / float(b or 1)
    except (ValueError, ZeroDivisionError, KeyError, IndexError):
        fail(f"{path.name} cannot be read as a video")
    fps = min(60.0, max(5.0, fps))
    with tempfile.TemporaryDirectory() as tmp:
        first = pathlib.Path(tmp, "one.png")
        fit = "scale='min(1280,iw)':'min(1280,ih)':force_original_aspect_ratio=decrease:force_divisible_by=2"
        cut = [
            "-ss",
            str(start),
            "-t",
            str(seconds),
            "-i",
            str(path),
            "-map",
            f"0:{stream['index']}",
        ]
        subprocess.run(
            [
                "ffmpeg",
                "-v",
                "error",
                "-y",
                *cut,
                "-vf",
                fit,
                "-frames:v",
                "1",
                str(first),
            ],
            check=False,
        )
        pic = cv2.imread(str(first))
    if pic is None:
        fail(f"{path.name}: no picture at {start:g} s")
    h, w = pic.shape[:2]

    def frames():
        p = subprocess.Popen(["ffmpeg", "-nostdin", "-v", "error", *cut, "-vf", f"fps={fps:.6f},{fit}", "-f", "rawvideo", "-pix_fmt",
                              "bgr24", "-"], stdout=subprocess.PIPE)  # fmt: skip
        while len(raw := p.stdout.read(w * h * 3)) == w * h * 3:
            yield np.frombuffer(raw, np.uint8).reshape(h, w, 3)
        p.stdout.close()
        if p.wait():
            fail(f"{path.name} could not be read to its end: is the file damaged?")

    return frames, w, h, fps


def preview(path, frames, size, fps, flat, found, heads, tails):
    """The video with its points | the skeleton from the front | from the side."""
    import cv2

    w, h = size
    tall = 720
    wide = round(w * tall / h) // 2 * 2
    pane = 480
    p = subprocess.Popen(["ffmpeg", "-nostdin", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{wide + 2 * pane}x{tall}",
                          "-r", f"{fps:.6f}", "-i", "-", "-c:v", "libx264", "-crf", "18", "-pix_fmt", "yuv420p", "-movflags",
                          "+faststart", str(path)], stdin=subprocess.PIPE)  # fmt: skip
    high = max(1.2, float(max(heads[..., 2].max(), tails[..., 2].max())))
    k = tall * 0.86 / high
    for f, pic in enumerate(frames):
        if f >= len(heads):
            break
        left = cv2.resize(pic, (wide, tall), interpolation=cv2.INTER_AREA)
        if found[f]:
            for a, b in LINES:
                sure = min(flat[f, a, 3], flat[f, b, 3])
                ends = [
                    tuple(int(v) for v in flat[f, i, :2] * tall / h) for i in (a, b)
                ]
                cv2.line(
                    left,
                    *ends,
                    (80, 220, 80) if sure > 0.5 else (60, 140, 255),
                    3,
                    cv2.LINE_AA,
                )
        panes = [left]
        for along, sign in ((0, 1), (1, -1)):
            q = np.full((tall, pane, 3), 245, np.uint8)
            floor = int(tall * 0.94)
            cv2.line(q, (0, floor), (pane, floor), (190, 190, 190), 2)
            middle = heads[f, 0, along] if along else heads[:, 0, 0].mean()
            for i in range(heads.shape[1]):
                ends = [
                    (
                        int(pane / 2 + sign * (v[along] - middle) * k),
                        int(floor - v[2] * k),
                    )
                    for v in (heads[f, i], tails[f, i])
                ]
                colour = (
                    (60, 60, 60)
                    if i < 5
                    else (200, 90, 30)
                    if i < 12
                    else (40, 60, 210)
                )
                cv2.line(q, *ends, colour, 6, cv2.LINE_AA)
            panes.append(q)
        p.stdin.write(np.hstack(panes).tobytes())
    p.stdin.close()
    if p.wait():
        fail(f"ffmpeg could not write {path.name}")


def one(path, out, smooth_s, floor, start, seconds):
    frames, w, h, fps = read_video(path, start, seconds)
    flat, world, found = follow(frames())
    if found.sum() < 3 or found.mean() < 0.3:
        fail(
            f"{path.name}: no whole person found (head to feet in the picture, not too small)"
        )
    flat, world = fill(flat, found), fill(world, found)
    steady = smooth(flat, fps, smooth_s)
    p = smooth(
        true_lengths(steady, smooth(up_right(world), fps, smooth_s), fps), fps, smooth_s
    )
    at = smooth(travel(steady, p, fps, floor), fps, smooth_s)
    bones = skeleton(p)
    turns = solve(p, bones)
    heads, tails = places(bones, turns, at)
    # the T's own legs are not quite as long as those found: its feet on the floor, not theirs
    feet = [i for i, b in enumerate(bones) if b["name"].endswith("Foot")]
    gap = np.minimum(
        tails[:, feet, 2], heads[:, feet, 2] - bones[feet[0]]["head"][2]
    ).min(1)
    want = (
        np.concatenate([p[:, HEEL], p[:, TOE]], 1)[..., 2].min(1)
        - mid(p, HIP)[:, 2]
        + at[:, 2]
    )
    at[:, 2] += smooth(want - gap, fps, smooth_s)
    heads, tails = places(bones, turns, at)
    (out / f"{path.stem}.bvh").write_text(
        rt.write_bvh(bones, turns, at, fps), encoding="utf-8"
    )
    preview(
        out / f"{path.stem}_mocap.mp4", frames(), (w, h), fps, flat, found, heads, tails
    )
    seen = flat[
        :, [i for pair in (SHOULDER, ELBOW, WRIST, HIP, KNEE, ANKLE) for i in pair], 3
    ].mean()
    line = f"{path.name}: {len(found)} frames at {fps:.4g} a second, person found in {found.mean():.0%}, joints in sight {seen:.0%}"
    print(line, flush=True)
    return line


def mocap(src, out):
    src, out = pathlib.Path(src), pathlib.Path(out)
    files = (
        sorted(
            f
            for f in src.iterdir()
            if f.suffix.lower() in VIDEO and not f.name.startswith(".")
        )
        if src.is_dir()
        else [src]
    )
    if not files:
        fail("push a video of one person, head to feet in the picture")
    smooth_s = env_num("SMOOTH", 0.2, 0, 1, float)
    start, seconds = (
        env_num("START", 0, 0, 86400, float),
        env_num("LENGTH", 60, 0.2, 300, float),
    )
    floor = os.environ.get("FLOOR", "1").strip() != "0"
    if len({f.stem for f in files}) < len(files):
        fail("two videos with one name")
    out.mkdir(parents=True, exist_ok=True)
    lines = [one(f, out, smooth_s, floor, start, seconds) for f in files]
    lines += ["", "Watch <name>_mocap.mp4: orange lines were guessed. To put a motion on a model, push the .bvh with it and",
              "name it as that asset's motion in scene.yaml: hero: {file: hero_rig.glb, height: 1.8, motion: <name>.bvh}",
              "Pose model: MediaPipe BlazePose, OpenCV model zoo (Apache 2.0)."]  # fmt: skip
    (out / "mocap.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")


if __name__ == "__main__":
    mocap(sys.argv[1], sys.argv[2])
