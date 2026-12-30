"""prod-ai facerig: a 3D model of a head or a whole character learns to blink, smile and speak.

  prod-ai facerig <model|folder> <out>

Takes .glb, .fbx, .obj ... (with none in the project, the latest prod model3d run). The face is found in
a picture of the model (MediaPipe, offline); the skin round the eyes and the mouth is made finer, the lips are cut
apart, a mouth with teeth and a tongue goes behind them, and the shapes are written as shape keys with ARKit's
names, so Unreal, Unity, VTuber programs and three.js know them. Eyes that are only painted on can blink and look about too.

With it can be pushed:
  <name>.wav / .mp3 / .m4a (or one sound for all)   the model says it: the lips follow the words (SUB_LANG=th, en or ja; .srt corrects them)
  <name>_face.csv, or one *_face.csv                 a real face's play (prod ai mocap FACE=1) put on the model
  face.yaml                                          where the parts are, when no face is found (an animal, a robot); x and y
                                                     from 0 to 1 on <name>_look.jpg, from its top left:
                                                       eyes: [[0.36, 0.40, 0.44, 0.46], [0.56, 0.40, 0.64, 0.46]]   # left, top, right, bottom
                                                       mouth: [[0.42, 0.62], [0.50, 0.63], [0.58, 0.62]]             # the line between the lips
                                                       chin: [0.5, 0.74]

Settings: FACE=front|back|left|right   the side of the model the face is on (it is looked for)
          SUB_LANG=th  FPS=24 (12-60)  SIZE=720 (256-1080, the clip)  SAMPLES=24  CLIP=1 (0: no _talk files)

Output per model: <name>_face.glb and .blend (the shapes, at rest), <name>_shapes.jpg (twelve of them, to look at),
<name>_talk.glb, .blend and .mp4 (the sound or the captured face; without either a reel of the shapes), <name>_look.jpg
(where the parts were found) and facerig.txt.
A mouth that was modelled open, a beard or hair over the eyes give poor shapes: look at <name>_shapes.jpg.
"""

import json
import os
import pathlib
import subprocess
import tempfile
import time

import prod_3d as p3
import prod_facerig_shapes as fs
from prod_3d import env_num, fail
from prod_sculpt import pushed

SIDES = ("front", "back", "right", "left")  # in this order when FACE= does not say
SOUNDS = (".wav", ".mp3", ".m4a", ".flac", ".ogg")
SEEN = (
    ("rest", {}),
    ("blink", {"eyeBlinkLeft": 1, "eyeBlinkRight": 1}),
    ("smile", {"mouthSmileLeft": 1, "mouthSmileRight": 1}),
    ("laugh", {"mouthSmileLeft": 1, "mouthSmileRight": 1, "jawOpen": 0.7, "eyeSquintLeft": 1, "eyeSquintRight": 1}),
    ("sad", {"mouthFrownLeft": 1, "mouthFrownRight": 1, "browInnerUp": 1}),
    ("angry", {"browDownLeft": 1, "browDownRight": 1, "mouthFrownLeft": 0.6, "mouthFrownRight": 0.6, "eyeSquintLeft": 0.6, "eyeSquintRight": 0.6}),
    ("surprise", {"jawOpen": 0.8, "mouthFunnel": 0.5, "browInnerUp": 1, "browOuterUpLeft": 1, "browOuterUpRight": 1, "eyeWideLeft": 1, "eyeWideRight": 1}),
    ("wink", {"eyeBlinkLeft": 1, "mouthSmileLeft": 1}),
    ("a", fs.MOUTHS["a"]),
    ("i", fs.MOUTHS["i"]),
    ("u", fs.MOUTHS["u"]),
    ("o", fs.MOUTHS["o"]),
)  # fmt: skip


def crop(pic, middle, side, size):
    import cv2

    return cv2.resize(pic, (size, size), interpolation=cv2.INTER_AREA)


def find(pictures):
    """The 478 points (0 to 1 in the picture, y down) in each picture, or nothing."""
    import prod_mocap_face as pf

    task = pathlib.Path.home() / ".cache/prod/models/mediapipe" / pf.TASK[0]
    if not task.exists():
        fail(f"{task} is missing: run prod ai mocap FACE=1 once, it fetches it")
    _values, found, _where, points = pf.read_faces(pictures, None, len(pictures), task, crop)[0]  # fmt: skip
    return [p if ok else None for p, ok in zip(points, found)]


def to_model(points, square):
    """Points of a picture as (u, v) of the model."""
    u, v, side = square
    return [
        [float(u + (x - 0.5) * side), float(v + (0.5 - y) * side)] for x, y in points
    ]


def read_hand(path):
    """face.yaml, checked; its numbers still those of the picture."""
    from prod_scene import load_yaml

    row = load_yaml(path.read_text(encoding="utf-8-sig"), path.name)

    def numbers(x, n):
        return isinstance(x, list) and len(x) == n and all(isinstance(k, (int, float)) and not isinstance(k, bool) and 0 <= k <= 1 for k in x)  # fmt: skip

    if not isinstance(row, dict) or set(row) != {"eyes", "mouth", "chin"}:
        fail(f"{path.name}: eyes, mouth and chin (prod howto facerig)")
    if not (isinstance(row["eyes"], list) and len(row["eyes"]) == 2 and all(numbers(e, 4) and e[0] < e[2] and e[1] < e[3] for e in row["eyes"])):  # fmt: skip
        fail(f"{path.name}: eyes: two of [left, top, right, bottom], each 0 to 1")
    if not (isinstance(row["mouth"], list) and len(row["mouth"]) >= 2 and all(numbers(e, 2) for e in row["mouth"])):  # fmt: skip
        fail(f"{path.name}: mouth: two or more of [x, y], each 0 to 1")
    if not numbers(row["chin"], 2) or row["chin"][1] <= max(y for _x, y in row["mouth"]):  # fmt: skip
        fail(f"{path.name}: chin: [x, y], below the mouth")
    if max(x for x, _y in row["mouth"]) - min(x for x, _y in row["mouth"]) < 0.01:
        fail(f"{path.name}: mouth: its ends are at the same place")
    return row


def lids_of(pic, upper, lower, brow):
    """(upper, lower) lid of an eye as the picture shows them: the finder knows people's eyes, and those of a drawn
    character are often far larger. Points in pixels; the finder's own when what is found cannot be an eye."""
    import cv2
    import numpy as np

    upper, lower = np.asarray(upper, float), np.asarray(lower, float)
    ring = np.vstack([upper, lower[::-1]])
    (a, top), (b, low) = ring.min(0), ring.max(0)
    wide, tall = b - a, low - top
    ceiling = (
        float(np.max(np.asarray(brow)[:, 1])) + top
    ) / 2  # half the way to the brow
    x0, x1 = int(max(0, a - 0.45 * wide)), int(min(pic.shape[1], b + 0.45 * wide))
    y0, y1 = int(max(0, ceiling, top - 0.9 * tall)), int(min(pic.shape[0], low + 0.9 * tall))  # fmt: skip
    part = pic[y0:y1, x0:x1]
    if min(part.shape[:2]) < 12:
        return upper, lower
    mask = np.full(part.shape[:2], cv2.GC_PR_BGD, np.uint8)
    at = ring - [x0, y0]
    middle = at.mean(0)
    cv2.fillPoly(mask, [(middle + (at - middle) * 1.25).astype(np.int32)], cv2.GC_PR_FGD)  # fmt: skip
    cv2.fillPoly(mask, [(middle + (at - middle) * 0.8).astype(np.int32)], cv2.GC_FGD)
    edge = max(2, round(0.04 * wide))
    mask[:edge], mask[-edge:], mask[:, :edge], mask[:, -edge:] = (cv2.GC_BGD,) * 4
    old = int(cv2.contourArea(at.astype(np.float32)))
    if not (mask == cv2.GC_FGD).any():  # an eye as thin as a line
        return upper, lower
    cv2.setRNGSeed(1)
    cv2.grabCut(part, mask, None, np.zeros((1, 65)), np.zeros((1, 65)), 6, cv2.GC_INIT_WITH_MASK)  # fmt: skip
    on = np.isin(mask, (cv2.GC_FGD, cv2.GC_PR_FGD)).astype(np.uint8)
    k = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * edge + 1, 2 * edge + 1))
    on = cv2.morphologyEx(on, cv2.MORPH_OPEN, k)
    _n, which = cv2.connectedComponents(on)
    mine = which == which[int(middle[1]), int(middle[0])]
    if not on[int(middle[1]), int(middle[0])] or not 0.9 * old < mine.sum() < 4.5 * old:  # fmt: skip
        return upper, lower
    outline = max(cv2.findContours(mine.astype(np.uint8), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)[0], key=cv2.contourArea)  # fmt: skip
    hull = cv2.convexHull(outline)
    full = np.zeros(mask.shape, np.uint8)
    cv2.fillPoly(full, [hull], 1)
    columns = np.flatnonzero(full.any(0))
    if len(columns) < 8:
        return upper, lower
    pick = columns[np.linspace(0, len(columns) - 1, 13).round().astype(int)]
    ups = np.array([np.flatnonzero(full[:, c])[0] for c in pick], float)
    lows = np.array([np.flatnonzero(full[:, c])[-1] for c in pick], float)
    ups[[0, -1]] = lows[[0, -1]] = (ups[[0, -1]] + lows[[0, -1]]) / 2  # the corners
    return np.column_stack([pick + x0, ups + y0]), np.column_stack([pick + x0, lows + y0])  # fmt: skip


def draw_found(picture, points, dest):
    """The picture with the lids, the brows and the line of the lips on it."""
    import cv2
    import numpy as np

    pic = cv2.imread(str(picture))
    n = pic.shape[0]
    for i in range(1, 10):
        cv2.line(pic, (i * n // 10, 0), (i * n // 10, n), (215, 215, 215), 1)
        cv2.line(pic, (0, i * n // 10), (n, i * n // 10), (215, 215, 215), 1)
        for at in ((i * n // 10 + 3, 14), (3, i * n // 10 - 4)):
            cv2.putText(pic, f".{i}", at, cv2.FONT_HERSHEY_SIMPLEX, 0.45, (90, 90, 90), 1, cv2.LINE_AA)  # fmt: skip
    for row in points:
        cv2.polylines(pic, [(np.array(row) * n).astype(np.int32)], False, (40, 40, 230), 2, cv2.LINE_AA)  # fmt: skip
    cv2.imwrite(str(dest), pic)


def lines_of(p, lids):
    """What draw_found shows of the 478 points."""
    return [*(x for one in lids.values() for x in one.values()),
            *([p[i] for i in row] for row in (*fs.BROWS.values(), (fs.CORNERS[0], *fs.UPPER, fs.CORNERS[1]), fs.LOWER))]  # fmt: skip


def locate(f, given, hand, look, tmp):
    """{points or hand} for the model, in its own measures."""
    import cv2
    import numpy as np

    got = []
    for view in [given] if given else SIDES:
        r = p3.blend({"op": "face_look", "in": str(f), "out": f"{tmp}/a", "view": view, "size": 768})  # fmt: skip
        squares = r["squares"]
        if hand:
            break
        pictures = [cv2.imread(f"{tmp}/a_{i}.png") for i in range(len(squares))]
        got = [(p, s) for p, s in zip(find(pictures), squares) if p is not None]
        if got:
            break
    if hand:
        u, v, side = squares[0]

        def put(x, y):
            return [u + (x - 0.5) * side, v + (0.5 - y) * side]

        draw_found(f"{tmp}/a_0.png", [*([[a, b], [c, b], [c, d], [a, d], [a, b]] for a, b, c, d in hand["eyes"]), hand["mouth"]], look)  # fmt: skip
        return {"view": view, "hand": {"eyes": [[*put(a, b), *put(c, d)] for a, b, c, d in hand["eyes"]],
                         "mouth": [put(*x) for x in hand["mouth"]], "chin": put(*hand["chin"])}}  # fmt: skip
    if not got:
        if not given and view != "front":  # the picture to read face.yaml off
            p3.blend({"op": "face_look", "in": str(f), "out": f"{tmp}/a", "view": "front", "size": 768})  # fmt: skip
        draw_found(f"{tmp}/a_0.png", [], look)
        fail(f"{f.name}: no face found on any side. For an animal or a robot: say where its parts are in face.yaml, on "
             f"{look.name} (prod howto facerig)")  # fmt: skip
    # the one that fills most of its picture, then once more from near by
    p, square = max(got, key=lambda x: float(x[0][:, 0].max() - x[0][:, 0].min()))
    q = to_model(p, square)
    us, vs = zip(*q)
    near = [(min(us) + max(us)) / 2, (min(vs) + max(vs)) / 2, 1.7 * max(max(us) - min(us), max(vs) - min(vs))]  # fmt: skip
    p3.blend({"op": "face_look", "in": str(f), "out": f"{tmp}/b", "view": view, "size": 1024, "squares": [near]})  # fmt: skip
    again = find([cv2.imread(f"{tmp}/b_0.png")])[0]
    picture = pathlib.Path(tmp, f"a_{squares.index(square)}.png")
    if again is not None:
        p, square, picture = again, near, pathlib.Path(tmp, "b_0.png")
    pic, lids = cv2.imread(str(picture)), {}
    n = pic.shape[0]
    for side, (up, low) in fs.LIDS.items():
        got = lids_of(pic, *([[p[i][0] * n, p[i][1] * n] for i in row] for row in (up, low, fs.BROWS[side])))  # fmt: skip
        lids[side] = tuple(np.asarray(x) / n for x in got)
    middles = {s: (p[up[0]] + p[up[-1]]) / 2 for s, (up, _low) in fs.LIDS.items()}
    lids = {s: dict(zip(("upper", "lower"), x)) for s, x in fs.alike(lids, middles).items()}  # fmt: skip
    draw_found(picture, lines_of(p, lids), look)
    return {"view": view, "points": to_model(p, square),
            "lids": {s: {k: to_model(x, square) for k, x in one.items()} for s, one in lids.items()}}  # fmt: skip


def sound_for(src, name, only):
    """The sound a model says: named after it, or the only one there is."""
    all_ = [f for f in sorted(src.iterdir()) if f.suffix.lower() in SOUNDS and not f.name.startswith(".")]  # fmt: skip
    own = [f for f in all_ if f.stem == name]
    return own[0] if own else all_[0] if len(all_) == 1 and only else None


def captured(src, name, only):
    all_ = sorted(src.glob("*_face.csv"))
    own = [f for f in all_ if f.stem == f"{name}_face"]
    return own[0] if own else all_[0] if len(all_) == 1 and only else None


def played(path, fps):
    """[{name: value}] a frame from a file of prod ai mocap FACE=1."""
    import numpy as np
    import prod_mocap_face as pf

    try:
        v, t = pf.read_csv(path)
    except (ValueError, KeyError) as e:
        fail(f"{path.name}: {e}")
    at = np.arange(max(1, round((t[-1] - t[0]) * fps) + 1)) / fps + t[0]
    v = np.column_stack([np.interp(at, t, c) for c in v.T])
    return [dict(zip(pf.NAMES, map(float, row))) for row in v]


def said(src, sound, fps, lang):
    """[{name: value}] a frame for a sound."""
    import prod_lips as lips
    from prod_ai import duration
    from prod_anime import loudness

    long = duration(sound)
    frames = max(1, round((long + 0.4) * fps))
    fixed = next((src / n for n in lips.files_for(sound.name, lang) if (src / n).is_file()), None)  # fmt: skip
    words = lips.subtitle_words(fixed) if fixed else lips.listen([sound], lang)[sound][0]  # fmt: skip
    loud = loudness(sound, fps, frames)
    return fs.spoken(lips.lip_sheet(lips.words_to_spans(words, lang), loud, fps, 1), frames, fps)  # fmt: skip


def clip(frames, sound, fps, dest):
    cmd = ["ffmpeg", "-nostdin", "-hide_banner", "-loglevel", "error", "-y", "-framerate", str(fps), "-i", str(frames / "%04d.png")]  # fmt: skip
    if sound:
        cmd += ["-i", str(sound), "-map", "0:v:0", "-map", "1:a:0", "-af", "apad", "-shortest", "-c:a", "aac", "-b:a", "192k"]  # fmt: skip
    subprocess.run([*cmd, "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "18", "-movflags", "+faststart", str(dest)], check=True)  # fmt: skip


def labelled(frames, dest):
    from PIL import Image, ImageDraw
    from prod_layout import kanit

    from PIL import ImageFont  # isort: skip

    side, font = 360, ImageFont.truetype(str(kanit("Kanit-Bold.ttf")), 26)
    page = Image.new("RGB", (4 * side, 3 * side), "white")
    for i, (name, _v) in enumerate(SEEN):
        with Image.open(frames / f"{i + 1:04d}.png") as im:
            page.paste(im.convert("RGB").resize((side, side)), (i % 4 * side, i // 4 * side))  # fmt: skip
        ImageDraw.Draw(page).text((i % 4 * side + 12, i // 4 * side + 6), name, "#222222", font)  # fmt: skip
    page.save(dest, quality=90)


def facerig(src, out):
    src, out = pathlib.Path(src), pathlib.Path(out)
    t0 = time.time()
    view = os.environ.get("FACE", "").strip()
    if view and view not in SIDES:
        fail(f"FACE must be front, back, left or right: {view}")
    fps, size = env_num("FPS", 24, 12, 60, int), env_num("SIZE", 720, 256, 1080, int) // 2 * 2  # fmt: skip
    samples, lang = (
        env_num("SAMPLES", 24, 4, 512, int),
        os.environ.get("SUB_LANG", "").strip() or "th",
    )
    folder, talks = (
        src if src.is_dir() else src.parent,
        os.environ.get("CLIP", "1") != "0",
    )
    out.mkdir(parents=True, exist_ok=True)
    files = p3.named(pushed(src))
    hand = read_hand(folder / "face.yaml") if (folder / "face.yaml").is_file() else None
    rows = []
    for f, name in files:
        one = len(files) == 1
        sound, csv = sound_for(folder, name, one), captured(folder, name, one)
        with tempfile.TemporaryDirectory(dir=out) as tmp:
            tmp = pathlib.Path(tmp)
            where = locate(f, view, hand, out / f"{name}_look.jpg", tmp)
            r = p3.blend({"op": "face_build", "in": str(f), "out": str(out / f"{name}_face"), **where})  # fmt: skip
            print(f"{f.name}: {len(r['shapes'])} shapes", flush=True)
            if not r["mouth"]:
                print(f"{f.name}: its lips could not be cut apart: the mouth stays shut", flush=True)  # fmt: skip
            values = tmp / "seen.json"
            values.write_text(json.dumps([v for _n, v in SEEN]), encoding="utf-8")
            show = {"op": "face_show", "in": str(out / f"{name}_face.blend"), "values": str(values), "samples": samples}  # fmt: skip
            p3.blend({**show, "out": str(tmp / "seen"), "size": [360, 360], "turn": 12})
            labelled(tmp / "seen", out / f"{name}_shapes.jpg")
            if not talks:
                rows.append(f"{f.name}: {len(r['shapes'])} shapes; mouth {'opens' if r['mouth'] else 'stays shut'}")  # fmt: skip
                continue
            frames = played(csv, fps) if csv else said(folder, sound, fps, lang) if sound else fs.reel(fps)  # fmt: skip
            values.write_text(json.dumps(frames), encoding="utf-8")
            p3.blend({**show, "out": str(tmp / "talk"), "size": [size, size], "turn": 8, "sway": 10, "fps": fps,
                      "clip": str(out / f"{name}_talk")})  # fmt: skip
            clip(tmp / "talk", sound, fps, out / f"{name}_talk.mp4")
        what = csv.name if csv else sound.name if sound else "a reel of the shapes"
        rows.append(f"{f.name}: {len(r['shapes'])} shapes ({', '.join(r['shapes'])}); mouth {'opens' if r['mouth'] else 'stays shut'}; {name}_talk: {what}, {len(frames)} frames")  # fmt: skip
    (out / "facerig.txt").write_text("\n".join(rows) + "\n", encoding="utf-8")
    print(f"done in {time.time() - t0:.0f}s; look at the _shapes.jpg", flush=True)
