"""prod-ai reframe: make a video 9:16, 4:5 or square, keeping the faces in the picture.

  prod-ai reframe <input> <out>

Output per video: <name>_9x16.mp4 (1080x1920; _4x5 1080x1350, _1x1 1080x1080),
sound kept. A video wider than the shape loses its sides; a taller one (a 9:16
video made 4:5 or square for a feed) loses its top and bottom, with the faces a
little above the middle. A video already that shape is left as it is.
Each shot is framed on its own (a cut in the video starts a new shot):
  - everybody in the shot fits in the frame: the frame stays still, centred on them
  - people too far apart for one frame: the frame follows the biggest face (the
    one nearest the camera), moving smoothly, and keeps still while it stays put
  - no face: the middle of the picture
The job log lists every shot and how it was framed.

Settings (prod ai reframe <project> KEY=VALUE):
  ASPECT=9:16    shape of the result: 9:16, 4:5 or 1:1
  LUFS=-14       loudness of the result, peaks under -1 dBTP (off: the sound as it
                 is), as prod ai loudness
Faces are found with YuNet (OpenCV, MIT licence, 230 KB, on the CPU) on a small
copy of every third frame; prod ai clips uses the same framing with FIT=face.
"""

import os
import pathlib
import subprocess
import sys

from prod_ai import (
    COPY_AUDIO,
    env_lufs,
    level_video,
    MODELS,
    VIDEO,
    fetch_model,
    inputs,
    nvenc_ok,
    video_info,
)

YUNET_URL = (
    "https://github.com/opencv/opencv_zoo/raw/48b10fa505aeb51fbd127fc60a5c660040e823b7/"
    "models/face_detection_yunet/face_detection_yunet_2023mar.onnx"
)
YUNET_SHA256 = "8f2383e4dd3cfbb4553ea8718107fc0423210dc964f9f4280604804ed2552fa4"
AW = 640  # width of the copy the faces are looked for in
LOOKS = 10  # face looks per second
CUT = 28.0  # mean change of a tiny copy (0-255 per colour) that counts as a cut
GAIN = 0.2  # share of the gap the frame closes each frame
SHAPES = {
    "9:16": (9, 16, 1080, 1920),
    "4:5": (4, 5, 1080, 1350),
    "1:1": (1, 1, 1080, 1080),
}


def detector(h):
    os.environ.setdefault("OPENCV_LOG_LEVEL", "ERROR")
    import cv2

    model = fetch_model(
        MODELS / "yunet" / "face_detection_yunet_2023mar.onnx", YUNET_URL, YUNET_SHA256
    )
    return cv2.FaceDetectorYN.create(str(model), "", (AW, h), 0.6, 0.3, 50)


def look(f, info, t0, t1):
    """Read the video once at AW wide, frame by frame as decoded: a cut flag for
    every frame, faces for every few frames as (left, right, width, top, bottom)
    in source pixels, and each frame's time as the crop will see it (showinfo), so a new
    shot's framing starts on its first frame."""
    import re
    import threading

    import numpy as np

    w, h, fps = info["w"], info["h"], info["fps"]
    ah = round(AW * h / w / 2) * 2
    scale = w / AW
    every = max(1, round(float(fps) / LOOKS))
    cmd = ["ffmpeg", "-hide_banner", "-nostats", "-loglevel", "info"]
    cmd += seek(t0, t1) + [
        "-i",
        str(f),
        "-map",
        "0:v:0",
        "-vf",
        f"showinfo,scale={AW}:{ah}",
    ]
    cmd += ["-fps_mode", "passthrough", "-pix_fmt", "bgr24", "-f", "rawvideo", "-"]
    det = detector(ah)
    size = AW * ah * 3
    cuts, faces, prev, pts, errors = [], [], None, [], []
    stamp = re.compile(r"Parsed_showinfo.* pts_time:\s*(-?[\d.]+)")

    def times(stream):
        for line in stream:
            text = line.decode(errors="replace")
            m = stamp.search(text)
            if m:
                pts.append(float(m.group(1)))
            elif "error" in text.lower():
                errors.append(text.strip())

    with subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE) as proc:
        reader = threading.Thread(target=times, args=(proc.stderr,), daemon=True)
        reader.start()
        n = 0
        while True:
            buf = proc.stdout.read(size)
            if len(buf) < size:
                break
            img = np.frombuffer(buf, np.uint8).reshape(ah, AW, 3)
            tiny = img[::8, ::8].astype(
                np.float32
            )  # colour too: a cut may keep the brightness
            cuts.append(prev is not None and float(np.abs(tiny - prev).mean()) > CUT)
            prev = tiny
            if n % every == 0:
                _, found = det.detect(img)
                boxes = []
                for r in found if found is not None else []:
                    x, bw = float(r[0]) * scale, float(r[2]) * scale
                    y, bh = float(r[1]) * scale, float(r[3]) * scale
                    if bw >= 12 * scale:
                        boxes.append((x, x + bw, bw, y, y + bh))
                faces.append(boxes)
            else:
                faces.append(None)  # not looked at
            n += 1
        proc.stdout.close()
        code = proc.wait()
        reader.join()
        if code not in (0, None):
            sys.exit(
                f"{f.name}: ffmpeg could not read the video: {' '.join(errors[-2:])}"
            )
    if len(pts) != len(cuts):  # should not happen; fall back to a steady frame rate
        pts = [i / float(fps) for i in range(len(cuts))]
    return cuts, faces, pts


def seek(t0, t1):
    """The same seek for looking and for cutting, so frame times match."""
    return [] if t0 is None else ["-ss", f"{t0:.3f}", "-to", f"{t1:.3f}"]


def shots(cuts, fps):
    """Frame ranges [a, b) between cuts; a cut closer than 0.4 s to the last one is ignored."""
    gap = max(1, round(float(fps) * 0.4))
    starts = [0]
    for i, c in enumerate(cuts):
        if c and i - starts[-1] >= gap:
            starts.append(i)
    return list(zip(starts, starts[1:] + [len(cuts)]))


def target(boxes, cw, last):
    """Where to centre the frame for one look: all faces if they fit, else the biggest
    (when two are about the same size, the one nearer the last centre)."""
    lo, hi = min(b[0] for b in boxes), max(b[1] for b in boxes)
    if hi - lo <= cw * 0.92:
        return (lo + hi) / 2
    big = max(b[2] for b in boxes)
    near = [b for b in boxes if b[2] >= big * 0.8]
    best = (
        min(near, key=lambda b: abs((b[0] + b[1]) / 2 - last))
        if last is not None
        else max(near, key=lambda b: b[2])
    )
    return (best[0] + best[1]) / 2


def follow(goal, cw, fps):
    """Move the centre towards each frame's goal: still inside a dead zone, then
    eased and at most about 1.2 frame widths a second, then smoothed. The video is
    known in advance, so the frame aims ahead by the 1/GAIN frames that easing
    trails by, and keeps a walking person in the middle instead of behind it."""
    fps = float(fps)
    dead, vmax = cw * 0.08, cw * 1.2 / fps
    lead = round(1 / GAIN)
    c, path = goal[min(lead, len(goal) - 1)], []
    for i in range(len(goal)):
        d = goal[min(i + lead, len(goal) - 1)] - c
        if abs(d) > dead:
            step = d * GAIN
            c += max(-vmax, min(vmax, step))
        path.append(c)
    k = max(1, round(fps * 0.25))  # moving average over half a second
    out = []
    for i in range(len(path)):
        part = path[max(0, i - k) : i + k + 1]
        out.append(sum(part) / len(part))
    return out


def median(xs):
    s = sorted(xs)
    return s[len(s) // 2]


def plan(f, t0=None, t1=None, shape="9:16"):
    """The crop for f (or f from t0 to t1): None when the picture is already the
    shape; else crop width and height, the axis it moves along (x for a wider
    picture, y for a taller one), its left or top edge for every frame, and a line
    per shot for the log."""
    info = video_info(f)
    aw, ah = SHAPES[shape][:2]
    w, h, fps = info["w"], info["h"], info["fps"]
    if w * ah > h * aw * 1.02:  # wider: crop the sides, as below
        axis, size, cw, ch, bias = "x", w, int(h * aw / ah) // 2 * 2, h, 0.0
    elif h * aw > w * ah * 1.02:  # taller: crop top and bottom
        axis, size, cw, ch = "y", h, w, int(w * ah / aw) // 2 * 2
        bias = ch * 0.1  # faces at 40 % from the top, where a portrait puts them
    else:
        return None
    cuts, faces, pts = look(f, info, t0, t1)
    if axis == "y":  # the same framing, along the height
        faces = [
            x if x is None else [(b[3], b[4], b[4] - b[3]) for b in x] for x in faces
        ]
    cl = cw if axis == "x" else ch  # crop length along the axis
    xs, notes, found = [], [], 0
    for a, b in shots(cuts, fps):
        looks = [x for x in faces[a:b] if x is not None]
        seen = [x for x in looks if x]
        found += len(seen)
        span = f"{a / float(fps):6.1f}-{b / float(fps):6.1f} s"
        if not seen:
            notes.append(f"{span}  no face: middle of the picture")
            xs += [size / 2] * (b - a)
            continue
        if len(seen) < len(looks) * 0.3:
            notes.append(f"{span}  faces in few frames: middle of the picture")
            xs += [size / 2] * (b - a)
            continue
        lo = min(bx[0] for x in seen for bx in x)
        hi = max(bx[1] for x in seen for bx in x)
        if hi - lo <= cl * 0.92:
            notes.append(f"{span}  {max(len(x) for x in seen)} face(s), still frame")
            xs += [(lo + hi) / 2 + bias] * (b - a)
            continue
        marks, last = [], None  # (frame, centre) at every look that found a face
        for i, x in enumerate(faces[a:b]):
            if x:
                last = target(x, cl, last)
                marks.append((i, last))
        # a median over three looks drops a one-off wrong face; the centre is then
        # drawn as a straight line from look to look
        marks = [
            (i, median([m[1] for m in marks[max(0, j - 1) : j + 2]]))
            for j, (i, _) in enumerate(marks)
        ]
        goal = []
        for i in range(b - a):
            nxt = next((m for m in marks if m[0] >= i), marks[-1])
            prv = next((m for m in reversed(marks) if m[0] <= i), marks[0])
            if nxt[0] == prv[0]:
                goal.append(prv[1])
            else:
                goal.append(
                    prv[1] + (nxt[1] - prv[1]) * (i - prv[0]) / (nxt[0] - prv[0])
                )
        if max(len(x) for x in seen) == 1:
            notes.append(f"{span}  1 face moving: follows it")
        else:
            notes.append(f"{span}  faces too far apart: follows the biggest")
        xs += [c + bias for c in follow(goal, cl, fps)]
    edge = [int(min(max(c - cl / 2, 0), size - cl)) // 2 * 2 for c in xs]
    return {
        "cw": cw,
        "ch": ch,
        "axis": axis,
        "edge": edge,
        "pts": pts,
        "notes": notes,
        "faces": found,
    }


def write_cmds(p, path):
    """ffmpeg sendcmd file: a new crop edge whenever it changes; False when it
    never does (sendcmd refuses a file without commands)."""
    lines, last, pts = [], None, p["pts"]
    for i, x in enumerate(p["edge"]):
        if x != last and i:  # halfway between this frame and the one before
            lines.append(f"{(pts[i - 1] + pts[i]) / 2:.4f} crop@rf {p['axis']} {x};")
        last = x
    pathlib.Path(path).write_text("\n".join(lines) + "\n")
    return bool(lines)


def crop_graph(p, cmds, ow, oh):
    """Filter chain from [0:v] that crops along the plan and scales to ow x oh."""
    moves = write_cmds(p, cmds)
    first = p["edge"][0] if p["edge"] else 0
    x, y = (first, 0) if p["axis"] == "x" else (0, first)
    return (
        "[0:v]"
        + (f"sendcmd=f='{cmds}'," if moves else "")
        + f"crop@rf=w={p['cw']}:h={p['ch']}:x={x}:y={y},"
        f"scale={ow}:{oh}:flags=lanczos,setsar=1"
    )


def reframe(src, out):
    import tempfile

    shape = os.environ.get("ASPECT", "9:16")
    if shape not in SHAPES:
        sys.exit(f"ASPECT must be 9:16, 4:5 or 1:1: {shape}")
    ow, oh = SHAPES[shape][2:]
    lufs = env_lufs()
    made = same = 0
    for f in inputs(src, VIDEO):
        p = plan(f, shape=shape)
        if p is None:
            print(f"{f.name}: already {shape}, left as it is", flush=True)
            same += 1
            continue
        print(f"{f.name}: {len(p['notes'])} shot(s)", flush=True)
        for n in p["notes"]:
            print(f"  {n}", flush=True)
        dest = pathlib.Path(out, f"{f.stem}_{shape.replace(':', 'x')}.mp4")
        audio = video_info(f)["audio"]
        with tempfile.TemporaryDirectory() as tmp:
            graph = (
                crop_graph(p, pathlib.Path(tmp, "rf.cmd"), ow, oh)
                + ",format=yuv420p[v]"
            )
            cmd = ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-i", str(f)]
            cmd += ["-filter_complex", graph, "-map", "[v]"]
            if audio:
                cmd += ["-map", "0:a:0"]
                cmd += (
                    ["-c:a", "copy"]
                    if audio in COPY_AUDIO
                    else ["-c:a", "aac", "-b:a", "192k"]
                )
            if nvenc_ok():
                cmd += [
                    "-c:v",
                    "h264_nvenc",
                    "-preset",
                    "p5",
                    "-rc",
                    "vbr",
                    "-cq",
                    "19",
                    "-b:v",
                    "0",
                ]
            else:
                cmd += ["-c:v", "libx264", "-preset", "slow", "-crf", "18"]
            cmd += ["-movflags", "+faststart", str(dest)]
            if subprocess.run(cmd, check=False).returncode != 0:
                dest.unlink(missing_ok=True)
                sys.exit(f"{f.name}: ffmpeg could not write the video")
        print(f"wrote {dest.name}{level_video(dest, lufs)}", flush=True)
        made += 1
    if not made and not same:
        sys.exit("no video to reframe")
