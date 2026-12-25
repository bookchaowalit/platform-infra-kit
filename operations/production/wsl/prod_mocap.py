"""prod-ai mocap: how people in a video move, as skeletons that other models can use.

  prod-ai mocap <video|folder> <out>

For each pushed video: <name>.bvh (Blender, Unreal, Maya, MotionBuilder, Cascadeur and most 3D
programs read it), <name>_mocap.mp4 (the video with the points found | the skeleton from the
front and from the side) and mocap.txt. Free, on the CPU, offline.

Put it on a model: name the .bvh as that asset's motion in a scene.yaml (prod ai scene):
  hero: {file: hero_rig.glb, height: 1.8, motion: dance.bvh}

Each of these is a part of its own, in a file of its own, to swap or to do again alone:
  PEOPLE=1       2-4: that many people, each <name>_p1.bvh, <name>_p2.bvh ... from left to right
  CAMERA=still   moving: the camera's own pan, tilt, roll and zoom are taken out of the travel
  HANDS=0        1: finger bones too (LeftHandThumb1-3, LeftHandIndex1-3 ...), in the .bvh
  FACE=0         1: <name>_face.csv (<name>_p1_face.csv ...): time in seconds, then the 52 ARKit
                 blendshapes (browInnerUp, jawOpen, eyeBlinkLeft ...) from 0 to 1, a row a frame;
                 a video of a face alone gives this file alone

Settings:
  SMOOTH=0.2     seconds the motion is smoothed over (0-1; more for a noisy video)
  FLOOR=1        1: the feet are kept on the floor (a jump of under a second stays); 0: as found
  START=0 LENGTH=60    the part of the video to read (at most 300 s)
  PARTS=arms,head      only these parts move, the others stand at rest, the arms hanging
  GAIN='arms=1.2,head=0.5'   how far parts turn from rest: 1 as found, 0 at rest, up to 3
    the parts: hips torso head arms hands fingers legs, leftarm rightarm lefthand righthand
    leftleg rightleg, travel (the way over the floor; PARTS with legs has it too), face. The finer
    name wins (arms=1.2,leftarm=1).
  With PARTS or GAIN the motion as found is kept as <name>_raw.bvh (and <name>_raw_face.csv). Push
  that file and set PARTS or GAIN again: it is tuned at once, with no video read.

What it cannot do. Head to feet should be in the frame. The camera should be about as high as the
person: seen from high up, one who walks away seems to rise off the floor. Sideways and up and down come from the
picture; steps towards the camera and away from it do not. A part that is hidden is guessed.
PEOPLE: all stand on one floor, left and right of each other as filmed; how far behind each other
is told only from how large they look, as if all were equally tall (a tenth taller reads as a
tenth nearer; a child reads as far away), and stays the same through the clip. Two who cross are
told apart by their way and the colour of their clothes: dressed alike and stopping or turning
round while one hides the other, they can be swapped. CAMERA=moving is for a camera that turns or
shakes on one spot before a background with some detail; one that walks along is measured on
that background, which is further off than the person, so the travel comes out too short. HANDS
needs hands of about 40 pixels or more, and a finger behind the hand is guessed. FACE needs a face of
about 60 pixels turned at most half away; tongueOut is always 0 (the model does not see it), and the
smaller moves (cheekPuff, noseSneer, jawForward) hardly show.

Models: MediaPipe BlazePose, palm finder and hand model, and YOLOX for PEOPLE (OpenCV model zoo),
MediaPipe face landmarker. All Apache 2.0.
"""

import hashlib
import json
import math
import os
import pathlib
import re
import subprocess
import sys
import tempfile
import urllib.request

import numpy as np
import prod_mocap_face as fc
import prod_mocap_hands as hd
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
    "people": ("object_detection_yolox_2022nov.onnx",
               f"{ZOO}/object_detection_yolox/resolve/78c368f74ce73ee28fc7a1be418a598c71b58b52/",
               "c5c2d13e59ae883e6af3b45daea64af4833a4951c92d116ec270d9ddbe998063"),
    **hd.FILES,
}  # fmt: skip
VIDEO = {".mp4", ".mov", ".mkv", ".webm", ".m4v", ".avi"}

# BlazePose's points; its left is the person's own
NOSE, EARS, SHOULDER, ELBOW, WRIST, KNUCKLES, HIP, KNEE, ANKLE, HEEL, TOE = (
    0, (7, 8), (11, 12), (13, 14), (15, 16), ((17, 19), (18, 20)), (23, 24), (25, 26), (27, 28), (29, 30), (31, 32))  # fmt: skip
LINES = [(11, 12), (11, 13), (13, 15), (12, 14), (14, 16), (11, 23), (12, 24), (23, 24), (23, 25), (25, 27), (24, 26),
         (26, 28), (27, 31), (28, 32), (15, 19), (16, 20), (7, 0), (8, 0)]  # fmt: skip


# ---------- finding the points ----------


def fetch(name, where, want):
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
    return path


def model(which):
    import onnxruntime as ort

    path = fetch(*FILES[which])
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


# ---------- several people ----------

BODY = [11, 12, 13, 14, 23, 24, 25, 26, 27, 28]  # the points that say where a body is


def find_people(net, pic):
    """The boxes [n, 4] (left, top, right, bottom) of the people in the picture."""
    import cv2

    h, w = pic.shape[:2]
    k = 640 / max(h, w)
    x = np.full((640, 640, 3), 114, np.float32)
    small = cv2.resize(pic, (int(w * k), int(h * k)), interpolation=cv2.INTER_AREA)
    x[: small.shape[0], : small.shape[1]] = small[..., ::-1]
    got = net.run(None, {net.get_inputs()[0].name: x.transpose(2, 0, 1)[None]})[0][0]
    cells = []
    for step in (8, 16, 32):
        y, a = np.mgrid[0 : 640 // step, 0 : 640 // step]
        cells.append(np.stack([a, y, 0 * a + step], -1).reshape(-1, 3))
    cells = np.concatenate(cells)
    sure = got[:, 4] * got[:, 5]  # that there is something, and a person
    good = np.flatnonzero((sure > 0.4) & (got[:, 5:].argmax(1) == 0))
    middle = (got[good, :2] + cells[good, :2]) * cells[good, 2:]
    half = np.exp(got[good, 2:4]) * cells[good, 2:] / 2
    boxes = np.concatenate([middle - half, middle + half], 1) / k
    out = []
    for i in np.argsort(-sure[good]):
        if all(overlap(boxes[i], b) < 0.6 for b in out):
            out.append(boxes[i])
    return np.array(out).reshape(-1, 4)


def overlap(a, b):
    """How much of two boxes is in both."""
    size = np.minimum(a[2:], b[2:]) - np.maximum(a[:2], b[:2])
    if size.min() <= 0:
        return 0.0
    both = size.prod()
    return float(both / ((a[2:] - a[:2]).prod() + (b[2:] - b[:2]).prod() - both))


def clothes(pic, p):
    """The colours of the trunk and the thighs, as shares of 2 x 64 kinds."""
    import cv2

    out = []
    for ring in ((11, 12, 24, 23), (23, 24, 26, 25)):
        pts = p[list(ring), :2]
        low = np.maximum(np.floor(pts.min(0)), 0).astype(int)
        high = np.minimum(np.ceil(pts.max(0)) + 1, pic.shape[1::-1]).astype(int)
        part = np.zeros(64)
        if (high - low).min() > 2:
            crop = pic[low[1] : high[1], low[0] : high[0]]
            mask = np.zeros(crop.shape[:2], np.uint8)
            cv2.fillConvexPoly(mask, np.round(pts - low).astype(np.int32), 1)
            lab = cv2.cvtColor(crop, cv2.COLOR_BGR2LAB)[mask > 0]
            if len(lab):
                # light in 4 steps, the two colours in 4 round grey
                a = np.clip((lab[:, 0] // 64).astype(int), 0, 3)
                b, c = (np.clip((lab[:, i].astype(int) - 104) // 12, 0, 3) for i in (1, 2))  # fmt: skip
                part = np.bincount(16 * a + 4 * b + c, minlength=64) / len(lab)
        out.append(part)
    return np.concatenate(out) / 2


def unlike(a, b):
    """How different two people are dressed: 0 the same, 1 not at all alike."""
    if a is None or b is None:
        return 0.0
    return math.sqrt(max(0.0, 1 - float(np.sqrt(a * b).sum())))


def best_pairs(cost, skip):
    """[(row, column)] with the lowest sum of costs; a row may stay alone for `skip`. A cost of
    inf is not allowed. (The Hungarian method: each row in turn finds the cheapest way in, the
    others making room.)"""
    # most who were ever seen are nowhere near: they stay alone, and are not weighed
    good = np.flatnonzero((cost < skip).any(1))
    if len(good) < len(cost):
        return [(int(good[r]), c) for r, c in best_pairs(cost[good], skip)]
    rows, columns = cost.shape
    big = 1e6 + 2 * abs(skip) * (rows + 1)  # never cheaper than staying alone
    wide = np.full(
        (rows, columns + rows), float(skip)
    )  # and a place to stay alone for each
    wide[:, :columns] = np.where(np.isfinite(cost), cost, big)
    m = wide.shape[1]
    of_row, of_column = np.zeros(rows), np.zeros(m)
    owner = np.full(m, -1)
    for r in range(rows):
        least, before = np.full(m, np.inf), np.full(m, -1)
        done = np.zeros(m, bool)
        at, row = -1, r
        while True:
            now = wide[row] - of_row[row] - of_column
            if at >= 0:
                now = now + least[at]
            better = ~done & (now < least)
            least[better], before[better] = now[better], at
            at = int(np.argmin(np.where(done, np.inf, least)))
            if owner[at] < 0:
                break
            done[at] = True
            row = owner[at]
        end = least[at]
        of_row[r] += end
        of_row[owner[done]] += end - least[done]
        of_column[done] -= end - least[done]
        while at >= 0:  # each on the way moves over by one
            up = before[at]
            owner[at] = r if up < 0 else owner[up]
            at = up
    return sorted((int(owner[c]), c) for c in range(columns) if owner[c] >= 0 and np.isfinite(cost[owner[c], c]))  # fmt: skip


class Crowd:
    """Who is who from frame to frame: by where each was going and how each is dressed."""

    def __init__(self, fps):
        self.fps, self.people = fps, []

    def expect(self, who, f):
        """Where a person should be on frame f, going on as before for half a second."""
        gap = f - who["f"]
        return who["at"] + who["speed"] * min(gap, self.fps / 2)

    def step(self, f, seen):
        """seen: [{at, size, look, ...}] of frame f; each goes to a person, or is a new one."""
        cost = np.full((len(self.people), len(seen)), np.inf)
        dress = np.array(
            [[unlike(w["look"], s["look"]) for s in seen] for w in self.people]
        ).reshape(cost.shape)
        for i, w in enumerate(self.people):
            gap = (f - w["f"]) / self.fps
            reach = 0.35 + min(3.0, 2.0 * gap)  # in body sizes
            here = self.expect(w, f)
            for j, s in enumerate(seen):
                far = np.linalg.norm(s["at"] - here) / max(w["size"], 1e-6)
                grown = abs(math.log(max(s["size"], 1e-6) / max(w["size"], 1e-6)))
                if far > reach or dress[i, j] > (0.8 if gap < 0.5 else 0.55):
                    continue
                # someone else who stands here too and is dressed more like this
                others = [
                    dress[k, j]
                    for k, o in enumerate(self.people)
                    if k != i
                    and np.linalg.norm(s["at"] - self.expect(o, f)) < 1.2 * o["size"]
                ]
                wrong = max(0.0, dress[i, j] - min(others, default=1.0) - 0.08)
                cost[i, j] = far / reach + 2 * dress[i, j] + grown + 5 * wrong
        pairs = best_pairs(cost, 1.8)
        for i, j in pairs:
            w, s = self.people[i], seen[j]
            gap = f - w["f"]
            w["speed"] = 0.7 * w["speed"] + 0.3 * (s["at"] - w["at"]) / gap
            alone = all(
                o is s or np.linalg.norm(o["at"] - s["at"]) > s["size"] for o in seen
            )
            if alone and s["look"] is not None and w["look"] is not None:
                w["look"] = 0.95 * w["look"] + 0.05 * s["look"]
            w["size"] = 0.8 * w["size"] + 0.2 * s["size"]
            w["at"], w["f"] = s["at"], f
            w["rows"][f] = s
        used = {j for _i, j in pairs}
        for j, s in enumerate(seen):
            # half hidden behind someone is no time to meet a new person
            clear = all(
                np.linalg.norm(s["at"] - self.expect(w, f)) > 0.3 * w["size"]
                for w in self.people
                if f - w["f"] < self.fps
            )
            if j not in used and clear:
                self.people.append({"at": s["at"], "speed": np.zeros(2), "size": s["size"], "look": s["look"], "f": f,
                                    "rows": {f: s}})  # fmt: skip

    def main(self, many):
        """The `many` people who are in the picture most and largest, from left to right."""
        least = max(3, self.fps / 2)
        # short ones too: a swap may have left one of the two short
        for i, a in enumerate(self.people):
            for b in self.people[i + 1 :]:
                untangle(a["rows"], b["rows"], self.fps)
        good = [w for w in self.people if len(w["rows"]) >= least]
        good.sort(key=lambda w: -sum(s["size"] for s in w["rows"].values()))
        return sorted(good[:many], key=lambda w: next(iter(w["rows"].values()))["at"][0])  # fmt: skip


SURE = 4  # frames that show which way somebody goes


def untangle(a, b, fps):
    """Two people's rows {frame: row}, put right after each time one hid the other: going on as
    before and dressed as before, on the other side of it, says who came out where."""
    if min(len(a), len(b)) < 2 * SURE:
        return
    fa, fb = list(a), list(b)
    if max(fa[SURE - 1], fb[SURE - 1]) >= min(fa[-SURE], fb[-SURE]):
        return  # never both seen long enough before it and after it
    near = []  # the frames where one hides the other; who is not there yet is not hidden
    for f in range(max(fa[0], fb[0]), min(fa[-1], fb[-1]) + 1):
        apart = np.inf if f in a and f in b else 0.0
        if apart:
            apart = np.linalg.norm(a[f]["at"] - b[f]["at"]) / max(a[f]["size"], b[f]["size"])  # fmt: skip
        if apart > 0.35:
            continue
        near.append(f)
    spans = []
    for f in near:
        if spans and f - spans[-1][1] <= max(1, 0.25 * fps):
            spans[-1][1] = f
        else:
            spans.append([f, f])

    def way(rows, frames, middle):
        """(where it was going at the middle, how fast, how it was dressed)"""
        have = [f for f in frames if f in rows]
        if len(have) < SURE:
            return None
        t = np.array(have) - middle
        fit = np.polyfit(t, np.array([rows[f]["at"] for f in have]), 1)
        looks = [rows[f]["look"] for f in have if rows[f]["look"] is not None]
        return fit[1], fit[0], np.mean(looks, 0) if looks else None

    long = max(4, round(0.7 * fps))
    for start, end in spans:
        middle = (start + end) / 2
        before = [way(r, range(start - long, start), middle) for r in (a, b)]
        after = [way(r, range(end + 1, end + 1 + long), middle) for r in (a, b)]
        if None in before or None in after:
            continue
        size = np.mean([r[f]["size"] for r in (a, b) for f in r if start - long <= f < start])  # fmt: skip
        if np.linalg.norm(a[max(f for f in a if f < start)]["at"] - b[max(f for f in b if f < start)]["at"]) > 1.5 * size:  # fmt: skip
            continue  # not near each other: one was only lost

        def cost(p, q, size=size):
            far = np.linalg.norm(p[0] - q[0]) + 0.5 * fps * np.linalg.norm(p[1] - q[1])
            return far / size + 4 * unlike(p[2], q[2])

        keep = cost(before[0], after[0]) + cost(before[1], after[1])
        swap = cost(before[0], after[1]) + cost(before[1], after[0])
        if swap + 0.3 > keep:
            continue
        for f in [f for f in sorted(set(a) | set(b)) if f >= start]:
            pair = (a.pop(f, None), b.pop(f, None))
            if f > end:
                pair = pair[::-1]
            else:  # while hidden: each to where it was going
                here = [w[0] + w[1] * (f - middle) for w in before]
                far = [[np.linalg.norm(r["at"] - h) if r else 0 for h in here] for r in pair]  # fmt: skip
                if far[0][1] + far[1][0] < far[0][0] + far[1][1]:
                    pair = pair[::-1]
            for rows, r in zip((a, b), pair):
                if r is not None:
                    rows[f] = r
        for rows in (a, b):  # in the order of time again
            for f in sorted(rows):
                rows[f] = rows.pop(f)


def as_seen(pic, got):
    p = got[0]
    return {"p": p, "world": got[1], "sure": got[2], "at": (p[23, :2] + p[24, :2]) / 2,
            "size": float(np.linalg.norm(p[34, :2] - p[33, :2])), "look": clothes(pic, p)}  # fmt: skip


def no_twins(seen):
    """Two circles that found one person: the surer stays."""
    out = []
    for s in sorted(seen, key=lambda s: -s["sure"]):
        if all(np.linalg.norm(s["p"][BODY, :2] - o["p"][BODY, :2], axis=1).mean() > 0.2 * max(s["size"], o["size"])
               for o in out):  # fmt: skip
            out.append(s)
    return out


def steadied(s, m):
    """One seen person's place and size as in the first picture; m: this picture to that one."""
    grow = math.sqrt(abs(np.linalg.det(m[:, :2])))
    return {**s, "at": m[:, :2] @ s["at"] + m[:, 2], "size": s["size"] * grow, "m": m}


def follow_people(frames, many, fps, camera=None):
    """[(picture [f, 33, 4], world [f, 33, 3], found [f])] of up to `many` people. camera: a Camera
    that moves; who is who is then told by where each is on the still background."""
    finder, pose = model("people"), model("pose")
    crowd, n = Crowd(fps), 0
    for f, pic in enumerate(frames):
        n = f + 1
        m = np.eye(3)[:2]
        if camera:
            m = camera.move(pic)
        seen, lost = [], len(crowd.people) < many
        for w in crowd.people:
            if f - w["f"] > fps:  # gone: only the finder brings a person back
                continue
            row = next(reversed(w["rows"].values()))
            circle, go = row["p"][33:35, :2], crowd.expect(w, f) - w["at"]
            if camera:
                still = circle @ row["m"][:, :2].T + row["m"][:, 2] + go
                circle = (still - m[:, 2]) @ np.linalg.inv(m[:, :2]).T
            else:
                circle = circle + go
            got = find_pose(pose, pic, circle)
            if got is None:
                lost = True
            else:
                seen.append(as_seen(pic, got))
        before = len(seen)
        seen = no_twins(seen)
        if f % 5 == 0 or len(seen) < before or (lost and f % 2 == 0):
            for box in find_people(finder, pic):
                tall = box[3] - box[1]
                if any((box[:2] < s["at"]).all() and (s["at"] < box[2:]).all() and 0.6 < 2 * s["size"] / tall < 1.7
                       for s in seen):  # fmt: skip
                    continue
                middle = (box[:2] + box[2:]) / 2
                got = find_pose(
                    pose, pic, np.array([middle, middle - [0, 0.55 * tall]])
                )
                if got is not None:  # again, from its own circle
                    got = find_pose(pose, pic, got[0][33:35, :2])
                if got is not None:
                    seen.append(as_seen(pic, got))
            seen = no_twins(seen)
        if camera:  # only now it is known where the people are
            m = camera.settle([person_box(s["p"][:33]) for s in seen])
        crowd.step(f, [steadied(s, m) for s in seen] if camera else seen)
    out = []
    for w in crowd.main(many):
        flat, world = np.zeros((n, 33, 4)), np.zeros((n, 33, 3))
        found = np.zeros(n, bool)
        for f, s in w["rows"].items():
            flat[f], world[f], found[f] = s["p"][:33], s["world"][:33], True
        out.append((flat, world, found))
    return out


# ---------- a camera that moves ----------


def person_box(p, much=0.25):
    """The box round a person's points, with room for hair, hands and clothes."""
    low, high = p[:, :2].min(0), p[:, :2].max(0)
    room = much * (high - low).max()
    return np.concatenate([low - room, high + room])


def outside(p, boxes):
    """Which of the points [n, 2] are in none of the boxes."""
    ok = np.ones(len(p), bool)
    for b in boxes:
        ok &= ~((p > b[:2]).all(1) & (p < b[2:]).all(1))
    return ok


class Camera:
    """How the camera turned, frame by frame. Points of the background are followed from a key
    frame, and a new key is taken before too few are left, so that small errors do not add up on
    every frame. For each frame move(), then settle() with where the people are in that frame."""

    def __init__(self):
        self.path, self.blind, self.gray = [], [], None

    def move(self, pic):
        """The 2 x 3 matrix from this picture to the first one, as far as can be told before the
        people in it are known: good enough to look for them where they were."""
        import cv2

        h, w = pic.shape[:2]
        k = min(1.0, 960 / max(h, w))
        self.size = np.diag([k, k, 1.0])  # from the frames' own pixels
        gray = cv2.cvtColor(pic, cv2.COLOR_BGR2GRAY)
        if k < 1:
            gray = cv2.resize(gray, None, fx=k, fy=k, interpolation=cv2.INTER_AREA)
        last, self.gray = self.gray, gray
        if last is None:
            return np.eye(3)[:2]
        if len(self.now):
            flow = {"winSize": (21, 21), "maxLevel": 4}
            new, ok, _e = cv2.calcOpticalFlowPyrLK(last, gray, self.now, None, **flow)
            back, ok2, _e = cv2.calcOpticalFlowPyrLK(gray, last, new, None, **flow)
            good = (ok[:, 0] > 0) & (ok2[:, 0] > 0)
            good &= np.linalg.norm(back - self.now, axis=1) < 1.0
            self.keyed, self.now = self.keyed[good], new[good]
        m = self.fit()[0]
        return self.full(self.path[-1] if m is None else m)

    def settle(self, boxes):
        """The same matrix from the points past the people of this frame alone (boxes: the
        people). New points are taken when few are left."""
        boxes = np.array(boxes).reshape(-1, 4) * self.size[0, 0]
        f, m = len(self.path), np.eye(3)
        if f:
            free = outside(self.now, boxes)
            self.keyed, self.now = self.keyed[free], self.now[free]
            m, fit = self.fit()
            if m is None:
                self.blind.append(f)
                m = self.path[-1]
            else:
                self.keyed, self.now = self.keyed[fit], self.now[fit]
        self.path.append(m)
        if (
            not f
            or self.blind[-1:] == [f]
            or len(self.now) < max(40, 0.4 * self.start)
            or np.linalg.norm(m[:2, 2] - self.key[:2, 2]) > 0.25 * max(self.gray.shape)
        ):
            self.key, self.keyed = m, self.points(boxes)
            self.now, self.start = self.keyed.copy(), len(self.keyed)
        return self.full(m)

    def full(self, m):
        """For the frames' own pixels."""
        return (np.linalg.inv(self.size) @ m @ self.size)[:2]

    def fit(self):
        """(the matrix that most points agree on, which ones do); (None, None): too few."""
        import cv2

        if len(self.now) >= 8:
            got, fit = cv2.estimateAffinePartial2D(self.now, self.keyed, method=cv2.RANSAC, ransacReprojThreshold=2.0,
                                                   maxIters=2000, confidence=0.995)  # fmt: skip
            if got is not None and fit.sum() >= max(8, 0.35 * len(self.now)):
                return self.key @ np.vstack([got, [0, 0, 1]]), fit[:, 0] > 0
        return None, None

    def points(self, boxes):
        """Corners in this frame that can be followed, none of them on a person."""
        import cv2

        mask = np.full(self.gray.shape, 255, np.uint8)
        for b in boxes:
            a, t, r, u = np.maximum(b, 0).astype(int)
            mask[t:u, a:r] = 0
        far = 0.012 * max(self.gray.shape)
        got = cv2.goodFeaturesToTrack(self.gray, 500, 0.01, far, mask=mask)
        return np.zeros((0, 2), np.float32) if got is None else got.reshape(-1, 2)


def camera_path(frames, hidden):
    """(2 x 3 matrices [f] from each frame's picture to the first one's, the frames where the
    background gave no answer). hidden(f): boxes to look past."""
    camera, path = Camera(), []
    for f, pic in enumerate(frames):
        camera.move(pic)
        path.append(camera.settle(hidden(f)))
    return np.array(path), camera.blind


def unmoved(flat, world, path):
    """The points as a camera that stood still would have seen them."""
    turn = path[:, :, :2]
    grow = np.sqrt(np.abs(np.linalg.det(turn)))
    flat, world = flat.copy(), world.copy()
    flat[..., :2] = flat[..., :2] @ turn.transpose(0, 2, 1) + path[:, None, :, 2]
    flat[..., 2] *= grow[:, None]
    roll = turn / grow[:, None, None]
    world[..., :2] = world[..., :2] @ roll.transpose(0, 2, 1)
    return flat, world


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


def together(steady, p, at, width, reach, fps):
    """The people's ways on one floor: at of each, moved. steady, p, at: lists; reach: the lens,
    in pixels of the picture. The middle of the picture is x = 0, the first person's depth y = 0."""
    size = [float(np.median(metres_a_pixel(a, b, fps))) for a, b in zip(steady, p)]
    out = []
    for flat, way, k in zip(steady, at, size):
        first = mid(flat, HIP)[0, 0]
        out.append(way + [(first - width / 2) * k, reach * (k - size[0]), 0])
    return out


# ---------- each part more, less or not at all ----------

GROUPS = {  # the general names first: a finer one after it wins
    "hips": r"Hips",
    "torso": r"Spine|Chest",
    "head": r"Neck|Head",
    "arms": r"(Left|Right)(Shoulder|Arm|ForeArm|Hand)",
    "leftarm": r"Left(Shoulder|Arm|ForeArm|Hand)",
    "rightarm": r"Right(Shoulder|Arm|ForeArm|Hand)",
    "hands": r"(Left|Right)Hand(\w+\d)?",
    "lefthand": r"LeftHand(\w+\d)?",
    "righthand": r"RightHand(\w+\d)?",
    "fingers": r"(Left|Right)Hand\w+\d",
    "legs": r"(Left|Right)(UpLeg|Leg|Foot)",
    "leftleg": r"Left(UpLeg|Leg|Foot)",
    "rightleg": r"Right(UpLeg|Leg|Foot)",
}
ALONE = ("travel", "face")  # no bones
BONES = ("Hips", "Spine", "Chest", "Neck", "Head", *(f"{s}{p}" for s in ("Left", "Right") for p in (
    "Shoulder", "Arm", "ForeArm", "Hand", "UpLeg", "Leg", "Foot")))  # fmt: skip


def read_parts(raw):
    """PARTS: the names in it, or None when it is not set."""
    names = [x.lower() for x in re.split(r"[,\s]+", raw.strip()) if x]
    for x in names:
        if x not in GROUPS and x not in ALONE:
            fail(f"PARTS: no part {x!r} (there are {', '.join([*GROUPS, *ALONE])})")
    return set(names) or None


def read_gain(raw):
    """GAIN='arms=1.2,head=0.5': {part: how much}."""
    out = {}
    for x in re.split(r"[,\s]+", raw.strip()):
        if not x:
            continue
        name, _eq, much = x.partition("=")
        name = name.lower()
        try:
            v = float(much)
        except ValueError:
            v = -1
        if name not in GROUPS and name not in ALONE:
            fail(f"GAIN: no part {name!r} (there are {', '.join([*GROUPS, *ALONE])})")
        if not 0 <= v <= 3:
            fail(f"GAIN: {name} needs a number from 0 to 3, like {name}=1.2")
        out[name] = v
    return out


def at_rest(bones, turns):
    """Each bone's turn against the one before it in a body that stands, the arms hanging."""
    y, z = np.eye(3)[1:]
    out = np.tile(np.eye(3), (len(bones), 1, 1))
    front = -turns[:, 0, :, 1].mean(0)  # it goes on looking where the person mostly did
    if np.hypot(*front[:2]) < 0.1:
        front = -turns[0, 0, :, 1]
    out[0] = rt.axis_turn(z, math.atan2(front[0], -front[1]))
    for i, b in enumerate(bones):
        word = "Left" if b["name"].startswith("Left") else "Right"
        sign = 1 if word == "Left" else -1
        if b["name"] == f"{word}Arm":
            out[i] = rt.axis_turn(y, sign * math.radians(78))
        elif b["name"] == f"{word}ForeArm":
            out[i] = rt.axis_turn(z, -sign * math.radians(15))
        elif m := re.fullmatch(rf"{word}Hand([A-Z][a-z]+)([123])", b["name"]):
            n = [x for x, _p in hd.FINGERS].index(m[1])
            out[i] = hd.turn_matrix(hd.loose(sign)[3 * n + int(m[2]) - 1])
    return out


def scaled(ms, much, most):
    """Turns over time made larger or smaller; not past `most`, where they were not. Each is told
    as an arrow (axis times angle) that goes on smoothly past half a round. A whole round has no
    axis of its own, so well before it the round is put aside, scaled about the axis it has there,
    and the arrow goes on from the other side: whatever axis comes next, nothing jumps."""

    def size(long):  # how long an arrow becomes; one that points back, below 0
        a = abs(long)
        return math.copysign(min(a * much, max(a, most)), long)

    if much > 1 and most <= math.pi:
        # what is added fades to nothing by `most`, before half a round: no rounds to count,
        # and a joint that turns all the way comes back to where it was
        vs = [hd.turn_vector(m) for m in ms]
        longs = [max(np.linalg.norm(v), 1e-12) for v in vs]
        return np.array([m @ hd.turn_matrix(v * (size(a) - a) / a) for m, v, a in zip(ms, vs, longs)])  # fmt: skip
    whole, last, out = np.eye(3), np.zeros(3), []
    for m in ms:
        v = hd.turn_vector(m)
        long = np.linalg.norm(v)
        way = v / long if long > 1e-9 else np.zeros(3)
        long += 2 * math.pi * round((last @ way - long) / (2 * math.pi)) if long > 1e-9 else 0.0  # fmt: skip
        if long < 0:
            way, long = -way, -long
        if long > 1.5 * math.pi:
            less = long - 2 * math.pi
            whole = whole @ rt.axis_turn(way, size(long) - size(less))
            long = less
        last = way * long
        out.append(whole @ hd.turn_matrix(way * size(long)))
    return np.array(out)


def scaled_hips(ms, much, most):
    """The same for a whole body: spins about the upright axis add up, round after round, and the
    lean is scaled by itself. A body upside down has no heading: then as any other bone."""
    if ms[:, 2, 2].min() < -0.2:
        return scaled(ms, much, most)
    spin = np.unwrap(np.arctan2(ms[:, 1, 0] - ms[:, 0, 1], ms[:, 0, 0] + ms[:, 1, 1]))
    z = np.array([0, 0, 1.0])
    lean = scaled(np.array([rt.axis_turn(z, -a) @ m for a, m in zip(spin, ms)]), much, most)  # fmt: skip
    return np.array([rt.axis_turn(z, a * much) @ m for a, m in zip(spin, lean)])


def lowest(heads, tails, bones):
    """How high the lowest foot is on each frame."""
    feet = [i for i, b in enumerate(bones) if b["name"].endswith("Foot")]
    sole = bones[feet[0]]["head"][2] - bones[feet[0]]["tail"][2]
    return np.minimum(tails[:, feet, 2], heads[:, feet, 2] - sole).min(1)


def amounts(names, keep, gain):
    """(how much of each bone's turn is kept, how much of the way over the floor)"""
    much = np.ones(len(names))
    for part, pattern in GROUPS.items():
        for i, name in enumerate(names):
            if part in gain and re.fullmatch(pattern, name):
                much[i] = gain[part]
    if keep is not None:
        for i, name in enumerate(names):
            if not any(re.fullmatch(GROUPS[p], name) for p in keep if p in GROUPS):
                much[i] = 0
    way = gain.get("travel", 1.0)
    if keep is not None and not keep & {"travel", "legs", "leftleg", "rightleg"}:
        way = 0.0
    return much, way


def changes(much, way):
    return way != 1 or bool((much != 1).any())


def face_amount(o):
    if o["parts"] is not None and "face" not in o["parts"]:
        return 0.0
    return o["gain"].get("face", 1.0)


def tune(bones, turns, at, keep, gain):
    """The motion with only the parts in `keep` (None: all) and each as large as `gain` says."""
    much, way = amounts([b["name"] for b in bones], keep, gain)
    if not changes(much, way):
        return turns, at
    rest = at_rest(bones, turns)
    out = np.empty_like(turns)
    for i, b in enumerate(bones):
        p = b["parent"]
        own = turns[:, i] if p is None else turns[:, p].transpose(0, 2, 1) @ turns[:, i]
        if much[i] == 0:
            own = np.tile(rest[i], (len(turns), 1, 1))
        elif much[i] != 1:
            # a knee does not close further than this, however much more is asked for
            most = math.radians(150 if re.search("ForeArm|[tT]Leg", b["name"]) else 175)
            how = scaled_hips if p is None else scaled
            own = rest[i] @ how(rest[i].T @ own, much[i], most)
        out[:, i] = own if p is None else out[:, p] @ own
    was = lowest(*places(bones, turns, at), bones)
    new = at[0] + (at - at[0]) * [way, way, 0]
    new[:, 2] = 0
    new[:, 2] = was * way - lowest(*places(bones, out, new), bones)
    return out, new


# ---------- videos in and out ----------


def picture_stream(streams):
    """Which video stream to read: the one players show, not a cover picture."""
    real = [
        s for s in streams if not s.get("disposition", {}).get("attached_pic")
    ] or streams
    return next((s for s in real if s.get("disposition", {}).get("default")), real[0])


def read_video(path, start, seconds, most=1280):
    """(frames as BGR pictures one after the other, width, height, fps), upright, `most` at most."""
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
        fit = f"scale='min({most},iw)':'min({most},ih)':force_original_aspect_ratio=decrease:force_divisible_by=2"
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


INK = [
    (60, 60, 60),
    (150, 90, 20),
    (30, 110, 40),
    (130, 40, 130),
]  # each person's trunk


def draw_points(left, p, k, w, h):
    """The points found over the video: green in sight, orange guessed."""
    import cv2

    for a, b in LINES:
        sure = min(p[a, 3], p[b, 3])
        ends = [tuple(int(v) for v in p[i, :2] * k) for i in (a, b)]
        cv2.line(
            left,
            *ends,
            (80, 220, 80) if sure > 0.5 else (60, 140, 255),
            3,
            cv2.LINE_AA,
        )


def bone_colour(name, who):
    """(colour, thickness): the trunk, the left side blue, the right side red, fingers thin."""
    if not name.startswith(("Left", "Right")):
        return INK[who], 6
    left = name.startswith("Left")
    if re.search(r"Hand\w", name):
        return ((200, 90, 30) if left else (40, 60, 210)), 2
    return ((200, 90, 30) if left else (40, 60, 210)), 6


def preview(path, frames, size, fps, people, close=None, wide_way=False):
    """The video with its points | the skeletons from the front | from the side | close-ups.
    people: [{flat, found, heads, tails, bones}]; close(f, picture): a column of close-ups;
    wide_way: the front view is wide enough for all of the way."""
    import cv2

    w, h = size
    tall = 720
    wide = round(w * tall / h) // 2 * 2 if frames else 0
    pane = 480
    front = 720 if wide_way else pane
    more = close(0, None).shape[1] if close else 0
    all_ = [np.concatenate([q["heads"], q["tails"]], 1) for q in people]
    p = subprocess.Popen(["ffmpeg", "-nostdin", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s",
                          f"{wide + front + pane + more}x{tall}",
                          "-r", f"{fps:.6f}", "-i", "-", "-c:v", "libx264", "-crf", "18", "-pix_fmt", "yuv420p", "-movflags",
                          "+faststart", str(path)], stdin=subprocess.PIPE)  # fmt: skip
    high = max(1.2, *(float(a[..., 2].max()) for a in all_))
    k = tall * 0.86 / high
    middle_x = people[0]["heads"][:, 0, 0].mean()
    if wide_way:
        low, far = (
            min(a[..., 0].min() for a in all_),
            max(a[..., 0].max() for a in all_),
        )
        middle_x, k = (low + far) / 2, min(k, front * 0.94 / (far - low))
    count = len(people[0]["heads"])
    for f, pic in enumerate(frames() if frames else [None] * count):
        if f >= count:
            break
        panes = []
        if pic is not None:
            left = cv2.resize(pic, (wide, tall), interpolation=cv2.INTER_AREA)
            for who, q in enumerate(people):
                if q["found"][f]:
                    draw_points(left, q["flat"][f], tall / h, w, h)
                    if len(people) > 1:
                        at = q["flat"][f, 0, :2] * tall / h
                        cv2.putText(left, f"p{who + 1}", (int(at[0]) - 14, int(at[1]) - 40), cv2.FONT_HERSHEY_SIMPLEX, 0.8,
                                    INK[who], 3, cv2.LINE_AA)  # fmt: skip
            panes.append(left)
        for along, sign, broad in ((0, 1, front), (1, -1, pane)):
            q = np.full((tall, broad, 3), 245, np.uint8)
            floor = int(tall * 0.94)
            cv2.line(q, (0, floor), (broad, floor), (190, 190, 190), 2)
            if wide_way and not along:  # a mark on the floor every metre
                for m in range(math.ceil(low - 1), math.floor(far + 1) + 1):
                    x = int(broad / 2 + (m - middle_x) * k)
                    cv2.line(q, (x, floor), (x, floor + 10), (150, 150, 150), 2)
            if along:
                middle = np.mean([o["heads"][f, 0, 1] for o in people])
            else:
                middle = middle_x
            for who, o in enumerate(people):
                for i, b in enumerate(o["bones"]):
                    ends = [
                        (
                            int(broad / 2 + sign * (v[along] - middle) * k),
                            int(floor - v[2] * k),
                        )
                        for v in (o["heads"][f, i], o["tails"][f, i])
                    ]
                    colour, thick = bone_colour(b["name"], who)
                    cv2.line(q, *ends, colour, thick, cv2.LINE_AA)
            panes.append(q)
        if close:
            panes.append(close(f, pic))
        p.stdin.write(np.hstack(panes).tobytes())
    p.stdin.close()
    if p.wait():
        fail(f"ffmpeg could not write {path.name}")


def close_ups(people, scale, tall=720):
    """A column of small pictures: each face beside a drawn one that does what its values say, each
    hand beside its bones. people: [{flat, hands, heads, tails, bones, face}]; scale: from the
    preview's frames to those the hands and faces were read in."""
    import cv2

    kinds = [
        (who, kind)
        for who, q in enumerate(people)
        for kind in ("face", 0, 1)
        if (q.get("face") if kind == "face" else q.get("hands")) is not None
    ]
    if not kinds:
        return None
    rows = 3 if len(kinds) <= 3 else 6
    cell = tall // rows
    columns = math.ceil(len(kinds) / rows)

    def pair(f, pic, who, kind):
        q = people[who]
        blank = np.full((cell, cell, 3), 225, np.uint8)
        if kind == "face":
            values, found, where, points = q["face"]
            crop = blank
            if pic is not None and found[f]:
                x, y, side = where[f] / scale
                crop = hd.window(pic, np.array([x, y]) + side / 2, side, cell)
                for at in points[f] * cell:
                    cv2.circle(crop, tuple(int(v) for v in at), 0, (80, 220, 80), 1)
            return crop, fc.draw(values[f], cell)
        s, (word, _sign) = kind, hd.SIDES[kind]
        at, _world, seen = q["hands"]
        crop = blank
        if pic is not None:
            p = q["flat"][f]
            side = 0.7 * hd.body_size(p)
            middle = p[[15 + s, 19 + s], :2].mean(0)
            if seen[f, s]:
                middle = at[f, s].mean(0) / scale
            crop = hd.window(pic, middle, side, cell)
            if seen[f, s]:
                pts = ((at[f, s] / scale - middle) / side + 0.5) * cell
                for a, b in hd.HAND_LINES:
                    ends = [tuple(int(v) for v in pts[i]) for i in (a, b)]
                    cv2.line(crop, *ends, (80, 220, 80), 2, cv2.LINE_AA)
        bones = np.full((cell, cell, 3), 245, np.uint8)
        mine = [i for i, b in enumerate(q["bones"]) if b["name"].startswith(f"{word}Hand")]  # fmt: skip
        start = q["heads"][f, mine[0]]
        long = np.linalg.norm(q["tails"][f, mine[0]] - start)
        k = cell / (5.2 * long)
        ends = np.stack([q["heads"][f, mine], q["tails"][f, mine]], 1) - start
        # as the camera sees it, the hand in the middle
        flat = np.stack([ends[..., 0], -ends[..., 2]], -1) * k
        flat += cell / 2 - (flat.reshape(-1, 2).min(0) + flat.reshape(-1, 2).max(0)) / 2
        for n, (a, b) in enumerate(flat):
            thumb = "Thumb" in q["bones"][mine[n]]["name"]
            colour = (60, 60, 60) if n == 0 else (30, 150, 230) if thumb else bone_colour(word, 0)[0]  # fmt: skip
            cv2.line(bones, tuple(int(v) for v in a), tuple(int(v) for v in b), colour, 4, cv2.LINE_AA)  # fmt: skip
        return crop, bones

    def column(f, pic):
        out = np.full((tall, 2 * cell * columns, 3), 225, np.uint8)
        for n, (who, kind) in enumerate(kinds if f or pic is not None else ()):
            x, y = 2 * cell * (n // rows), cell * (n % rows)
            out[y : y + cell, x : x + 2 * cell] = np.hstack(pair(f, pic, who, kind))
        return out

    return column


def stand(steady, p, turns, bones, at, fps, smooth_s):
    """at, moved up or down so that the skeleton's own feet are where the person's are."""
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
    return at


def body(flat, world, found, fps, smooth_s, floor):
    """One person's points as a skeleton that moves."""
    flat, world = fill(flat, found), fill(world, found)
    steady = smooth(flat, fps, smooth_s)
    p = smooth(
        true_lengths(steady, smooth(up_right(world), fps, smooth_s), fps), fps, smooth_s
    )
    at = smooth(travel(steady, p, fps, floor), fps, smooth_s)
    bones = skeleton(p)
    turns = solve(p, bones)
    at = stand(steady, p, turns, bones, at, fps, smooth_s)
    return {"flat": flat, "found": found, "steady": steady, "p": p, "bones": bones, "turns": turns, "at": at}  # fmt: skip


def write_face(out, stem, v, fps, o):
    """The face's file; tuned, the one as found stays beside it. What was written."""
    much = face_amount(o)
    if much != 1:
        fc.write_csv(out / f"{stem}_raw_face.csv", v, fps)
        v = np.clip(v * much, 0, 1)
    fc.write_csv(out / f"{stem}_face.csv", v, fps)
    return v


def write_motion(out, stem, q, fps, o):
    """The skeleton's file, tuned; the motion as found stays beside it."""
    turns, at = tune(q["bones"], q["turns"], q["at"], o["parts"], o["gain"])
    if turns is not q["turns"]:
        (out / f"{stem}_raw.bvh").write_text(rt.write_bvh(q["bones"], q["turns"], q["at"], fps), encoding="utf-8")  # fmt: skip
    q["turns"], q["at"] = turns, at
    q["heads"], q["tails"] = places(q["bones"], turns, at)
    (out / f"{stem}.bvh").write_text(rt.write_bvh(q["bones"], turns, at, fps), encoding="utf-8")  # fmt: skip


def face_only(path, out, o, got, fps):
    """A video with no whole body in it: the largest face's file."""
    import cv2

    frames, w, h, _fps = got
    count = sum(1 for _ in frames())
    task = fetch(*fc.TASK)
    face = fc.read_faces(frames(), None, count, task, hd.window)[0]
    if face[1].sum() < 3 or face[1].mean() < 0.1:
        fail(f"{path.name}: no whole person and no face found")
    values = write_face(out, path.stem, fc.rows(face[0], face[1], fps, o["smooth"], smooth, fill), fps, o)  # fmt: skip
    tall, wide = 720, round(w * 720 / h) // 2 * 2
    p = subprocess.Popen(["ffmpeg", "-nostdin", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{wide + 720}x{tall}",
                          "-r", f"{fps:.6f}", "-i", "-", "-c:v", "libx264", "-crf", "18", "-pix_fmt", "yuv420p", "-movflags",
                          "+faststart", str(out / f"{path.stem}_mocap.mp4")], stdin=subprocess.PIPE)  # fmt: skip
    for f, pic in enumerate(frames()):
        if f >= count:
            break
        left = cv2.resize(pic, (wide, tall), interpolation=cv2.INTER_AREA)
        if face[1][f]:
            x, y, side = face[2][f] * tall / h
            for at in face[3][f] * side + [x, y]:
                cv2.circle(left, tuple(int(v) for v in at), 1, (80, 220, 80), -1)
        p.stdin.write(np.hstack([left, fc.draw(values[f], 720)]).tobytes())
    p.stdin.close()
    if p.wait():
        fail(f"ffmpeg could not write {path.stem}_mocap.mp4")
    line = f"{path.name}: {count} frames at {fps:.4g} a second, no whole person: the face alone, seen in {face[1].mean():.0%}"
    print(line, flush=True)
    return [line]


def one(path, out, o):
    fps_frames = read_video(path, o["start"], o["length"])
    frames, w, h, fps = fps_frames
    many = o["people"]
    if many == 1:
        found = [follow(frames())]
        body_ = [i for pair in (ELBOW, WRIST, HIP, KNEE) for i in pair]
        if o["face"] and found[0][0][:, body_, 3].mean() < 0.3:
            return face_only(path, out, o, fps_frames, fps)  # any body would be made up
        if found[0][2].sum() < 3 or found[0][2].mean() < 0.3:
            fail(
                f"{path.name}: no whole person found (head to feet in the picture, not too small)"
            )
    else:
        found = follow_people(frames(), many, fps, Camera() if o["moving"] else None)
        if not found:
            fail(
                f"{path.name}: no whole person found (head to feet in the picture, not too small)"
            )
    stems = [path.stem if many == 1 else f"{path.stem}_p{i + 1}" for i in range(len(found))]  # fmt: skip
    seen_as = [fill(flat, ok) for flat, _world, ok in found]
    path_, blind = None, []
    if o["moving"]:
        path_, blind = camera_path(
            frames(), lambda f: [person_box(p[f]) for p in seen_as if f < len(p)]
        )
        path_ = path_[: len(seen_as[0])]
        found = [(*unmoved(flat, world, path_), ok) for flat, world, ok in found]
    people = [body(*q, fps, o["smooth"], o["floor"]) for q in found]
    if many > 1:
        moved = together([q["steady"] for q in people], [q["p"] for q in people], [q["at"] for q in people], w,
                         0.85 * max(w, h), fps)  # fmt: skip
        for q, at in zip(people, moved):
            q["at"] = at
    for q, p in zip(people, seen_as):
        q["flat"] = p  # on the video, not as a still camera would have it
    # hands and faces are small: read again, as large as the video has them
    scale = 1.0
    if o["hands"] or o["face"]:
        fine, w2, _h2, _fps = read_video(path, o["start"], o["length"], 2560)
        scale = w2 / w
        larger = [p * [scale, scale, 1, 1] for p in seen_as]
        # of several, who is not in sight has no hands and no face: those there are another's
        here = [ok for _flat, _world, ok in found] if many > 1 else None
    if o["hands"]:
        hands = hd.follow_hands(fine(), larger, model("palm"), model("hand"), here)
        for q, got in zip(people, hands):
            q["hands"] = got
            if path_ is not None:
                got = (got[0], unmoved(np.zeros((*got[1].shape[:2], 1, 4)).reshape(len(got[1]), -1, 4),
                                       got[1].reshape(len(got[1]), -1, 3), path_)[1].reshape(got[1].shape), got[2])  # fmt: skip
            q["bones"], q["turns"], q["use"] = hd.add_hands(q["bones"], q["turns"], got, fps, o["smooth"], smooth, fill)  # fmt: skip
    if o["face"]:
        faces = fc.read_faces(fine(), larger, len(seen_as[0]), fetch(*fc.TASK), hd.window, here)  # fmt: skip
    lines = [f"{path.name}: {len(seen_as[0])} frames at {fps:.4g} a second"]
    if many > 1:
        lines[0] += f", {len(people)} of {many} people found"
    if path_ is not None:
        way = path_[-1] @ [w / 2, h / 2, 1] - [w / 2, h / 2]
        lines.append(f"the camera turned {way[0]:+.0f} pixels sideways and {way[1]:+.0f} down in all, taken out"
                     + (f"; the background was too plain to tell in {len(blind) / len(path_):.0%} of the frames" if blind else ""))  # fmt: skip
    for i, (q, stem) in enumerate(zip(people, stems)):
        write_motion(out, stem, q, fps, o)
        seen = q["flat"][
            :, [i for pair in (SHOULDER, ELBOW, WRIST, HIP, KNEE, ANKLE) for i in pair], 3
        ].mean()  # fmt: skip
        ok = q["found"]
        line = f"person found in {ok.mean():.0%}, joints in sight {seen:.0%}"
        if many == 1:
            lines[0] += f", {line}"
        else:
            first, last = np.flatnonzero(ok)[[0, -1]] / fps
            x, y = q["at"][0, :2]
            lines.append(f"p{i + 1}: {line}, from {first:.1f} to {last:.1f} s; in a scene.yaml shot: at: [{x:.2f}, {y:.2f}, 0]")  # fmt: skip
        if o["hands"]:
            share = q["hands"][2].mean(0)
            lines.append(f"{stem}: left hand seen in {share[0]:.0%}, right hand in {share[1]:.0%} (else it rests)")  # fmt: skip
        if o["face"]:
            values, ok, where, points = faces[i]
            if ok.sum() < 3:
                lines.append(f"{stem}: no face seen, so no face file")
                continue
            v = fc.rows(values, ok, fps, o["smooth"], smooth, fill)
            q["face"] = (write_face(out, stem, v, fps, o), ok, where, points)
            lines.append(f"{stem}_face.csv: face seen in {ok.mean():.0%}")
    preview(out / f"{path.stem}_mocap.mp4", frames, (w, h), fps, people, close_ups(people, scale),
            many > 1 or o["moving"])  # fmt: skip
    print("\n".join(lines), flush=True)
    return lines


def tune_file(path, out, o):
    """A .bvh or a face file this tool made, tuned again by PARTS and GAIN."""
    stem = path.stem
    if path.suffix.lower() == ".csv":
        stem = stem[: -len("_face")].removesuffix("_raw")
        try:
            v, times = fc.read_csv(path)
        except (ValueError, IndexError) as e:
            fail(f"{path.name} cannot be read: {e}")
        fps = (len(times) - 1) / (times[-1] - times[0]) if len(times) > 1 else 25.0
        write_face(out, stem, v, fps, o)
        return f"{path.name}: tuned as {stem}_face.csv"
    stem = stem.removesuffix("_raw")
    got = read_own(path)
    bones = got["bones"]
    for b in bones:  # centimetres
        b["head"], b["tail"] = b["head"] / 100, b["tail"] / 100
    q = {"bones": bones, "turns": got["turns"], "at": got["at"][:, 0] / 100}
    q["found"] = np.ones(len(q["turns"]), bool)
    write_motion(out, stem, q, got["fps"], o)
    preview(out / f"{stem}_mocap.mp4", None, (1, 1), got["fps"], [q])
    return f"{path.name}: tuned as {stem}.bvh"


def read_own(path):
    """read_bvh of a file this tool made; None for any other."""
    try:
        got = rt.read_bvh(path.read_text(encoding="utf-8", errors="replace"))
    except (ValueError, KeyError, IndexError):
        return None
    names = [b["name"] for b in got["bones"]]
    if not set(BONES) <= set(names) or names[0] != "Hips":
        return None
    arm = got["bones"][names.index("LeftArm")]
    way = rt.unit(arm["tail"] - arm["head"])
    return got if way[0] > 0.99 else None  # in a T, as ours


def as_found(files):
    """Of a motion and the same one with _raw (as found), the raw one; the same for the faces."""

    def key(f):
        kind = f.suffix.lower()
        return (f.stem[: -len("_face")] if kind == ".csv" else f.stem, kind)

    names = {key(f) for f in files}
    return [f for f in files if (key(f)[0] + "_raw", key(f)[1]) not in names]


def raw_files(f, o):
    """The names of the files with the motion as found that are kept beside this one's tuned ones."""
    kind = f.suffix.lower()
    face = "_raw_face.csv" if face_amount(o) != 1 else None
    if kind == ".csv":
        return {f.stem[: -len("_face")].removesuffix("_raw") + face} if face else set()
    if kind == ".bvh":
        names = re.findall(r"^\s*(?:ROOT|JOINT)\s+(\S+)", f.read_text(encoding="utf-8", errors="replace"), re.MULTILINE)  # fmt: skip
        stems = [f.stem.removesuffix("_raw")]
    else:
        names = [*BONES, *hd.finger_names()] if o["hands"] else [*BONES]
        many = o["people"]
        stems = [f.stem] if many == 1 else [f"{f.stem}_p{i + 1}" for i in range(many)]
    ends = ["_raw.bvh"] if changes(*amounts(names, o["parts"], o["gain"])) else []
    if kind != ".bvh" and o["face"] and face:
        ends.append(face)
    return {s + e for s in stems for e in ends}


def will_write(f, o):
    """The names of the files that this one makes."""
    kind = f.suffix.lower()
    if kind == ".csv":
        stem = f.stem[: -len("_face")].removesuffix("_raw")
        return {f"{stem}_face.csv"} | raw_files(f, o)
    if kind == ".bvh":
        stem = f.stem.removesuffix("_raw")
        return {f"{stem}.bvh", f"{stem}_mocap.mp4"} | raw_files(f, o)
    many = o["people"]
    stems = [f.stem] if many == 1 else [f"{f.stem}_p{i + 1}" for i in range(many)]
    ends = [".bvh"] + ["_face.csv"] * o["face"]
    return {f"{f.stem}_mocap.mp4"} | {s + e for s in stems for e in ends} | raw_files(f, o)  # fmt: skip


def check_names(files, o):
    """Stops before any work when two files would write one name."""
    made = {}
    for f in files:
        for name in sorted(will_write(f, o)):
            if name in made:
                fail(
                    f"{made[name].name} and {f.name} would both make {name}: rename one"
                )
            made[name] = f


def mocap(src, out):
    src, out = pathlib.Path(src), pathlib.Path(out)
    files = (
        sorted(
            f
            for f in src.iterdir()
            if f.suffix.lower() in VIDEO | {".bvh", ".csv"}
            and not f.name.startswith(".")
        )
        if src.is_dir()
        else [src]
    )

    def flag(key, default="0"):
        return os.environ.get(key, default).strip() not in ("", "0")

    camera = os.environ.get("CAMERA", "").strip().lower() or "still"
    if camera not in ("still", "moving"):
        fail(f"CAMERA must be still or moving: {camera}")
    o = {"people": env_num("PEOPLE", 1, 1, 4, int), "moving": camera == "moving", "hands": flag("HANDS"), "face": flag("FACE"),
         "parts": read_parts(os.environ.get("PARTS", "")), "gain": read_gain(os.environ.get("GAIN", ""))}  # fmt: skip
    o["smooth"] = env_num("SMOOTH", 0.2, 0, 1, float)
    o["start"], o["length"] = (
        env_num("START", 0, 0, 86400, float),
        env_num("LENGTH", 60, 0.2, 300, float),
    )
    o["floor"] = os.environ.get("FLOOR", "1").strip() != "0"
    tuned = []
    if (
        o["parts"] is not None or o["gain"]
    ):  # motion found before is tuned, not read again
        tuned = [f for f in files if (f.suffix.lower() == ".bvh" and read_own(f)) or f.name.lower().endswith("_face.csv")]  # fmt: skip
        tuned = as_found(tuned)
    files = [f for f in files if f.suffix.lower() in VIDEO]
    if not files and not tuned:
        fail("push a video of a person, head to feet in the picture (to tune a motion made before: its .bvh, and PARTS or GAIN)")  # fmt: skip
    if len({f.stem for f in files}) < len(files):
        fail("two videos with one name")
    check_names(tuned or files, o)
    out.mkdir(parents=True, exist_ok=True)
    if tuned:
        lines = [tune_file(f, out, o) for f in tuned]
        if files:
            lines.append("Not read: " + ", ".join(f.name for f in files)
                         + " (with PARTS or GAIN a motion already in the project is tuned; take it out to read the video).")  # fmt: skip
        print("\n".join(lines), flush=True)
    else:
        lines = [line for f in files for line in one(f, out, o)]
    used = ["pose: MediaPipe BlazePose"]
    used += ["people: YOLOX"] * (o["people"] > 1)
    used += ["hands: MediaPipe palm finder and hand model"] * o["hands"]
    used += ["faces: MediaPipe face landmarker (Google)"] * o["face"]
    if o["parts"] is not None or o["gain"]:
        said = [f"{k}={os.environ[k].strip()}" for k in ("PARTS", "GAIN") if os.environ.get(k, "").strip()]  # fmt: skip
        kept = sorted({n[n.rindex("_raw") :] for f in tuned or files for n in raw_files(f, o)})  # fmt: skip
        if kept:
            lines.append(f"Tuned with {', '.join(said)}; as found it is in {' and '.join('<name>' + n for n in kept)}. Push that to tune again.")  # fmt: skip
        else:
            lines.append(f"{', '.join(said)} leaves everything as found.")
    lines += ["", "Watch <name>_mocap.mp4: orange lines were guessed. To put a motion on a model, push the .bvh with it and",
              "name it as that asset's motion in scene.yaml: hero: {file: hero_rig.glb, height: 1.8, motion: <name>.bvh}"]  # fmt: skip
    if o["people"] > 1:
        lines.append("Several people: one asset each, and in the shot's use: the at: of each line above. Left and right are measured;"
                     " in front and behind is a guess from their size.")  # fmt: skip
    if tuned:
        used = []
    if used == ["pose: MediaPipe BlazePose"]:
        lines.append("Pose model: MediaPipe BlazePose, OpenCV model zoo (Apache 2.0).")
    elif used:
        lines.append(f"Models (all Apache 2.0): {'; '.join(used)}.")
    (out / "mocap.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")


if __name__ == "__main__":
    mocap(sys.argv[1], sys.argv[2])
