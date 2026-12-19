"""prod-ai video finishing tools, free on the CPU (ffmpeg and OpenCV):

  proxy      small copies of big videos for editing on a slow computer or sending
  scenes     finds every cut in a video: a list, a contact sheet, each scene as a clip
  chromakey  takes a green or blue screen out: a clip with transparency, or a new background
  track      follows a thing through a video and pins a picture (a logo, a sticker) to it
  composite  lays pictures and videos over a video: place, size, time, fade, blend mode
  restore    old or poor video cleaned: interlace lines, noise, flicker, banding, faded colour

Settings are in each tool's docstring (prod tools <name> shows them too).
"""

import itertools
import math
import os
import pathlib
import re
import subprocess
import sys
import tempfile
import time

from prod_ai import COPY_AUDIO, IMAGE, VIDEO, inputs, video_info
from prod_gen import env_float
from prod_sfx import ffmpeg


EVEN = "scale=trunc(iw/2)*2:trunc(ih/2)*2"  # H.264 4:2:0 needs even sides (a crop can be odd)


def fail(msg):
    sys.exit(msg)


def audio_args(info):
    return (
        ["-c:a", "copy"]
        if info["audio"] in COPY_AUDIO
        else ["-c:a", "aac", "-b:a", "192k"]
    )


def stamp(t):
    """Seconds as h:mm:ss.mmm (or m:ss.mmm under an hour)."""
    ms = round(t * 1000)
    h, ms = divmod(ms, 3_600_000)
    m, ms = divmod(ms, 60_000)
    s, ms = divmod(ms, 1000)
    return f"{h}:{m:02d}:{s:02d}.{ms:03d}" if h else f"{m}:{s:02d}.{ms:03d}"


def compare(f, dest, out, h):
    """<stem>_compare.mp4: before | after side by side, small."""
    h = min(540, h) // 2 * 2
    side = f"[0:v]scale=-2:{h}[a];[1:v]scale=-2:{h}[b];[a][b]hstack=inputs=2,format=yuv420p[v]"
    path = out / f"{f.stem}_compare.mp4"
    ffmpeg("-i", f, "-i", dest, "-filter_complex", side, "-map", "[v]", "-an",
           "-c:v", "libx264", "-crf", "23", "-preset", "fast", path)  # fmt: skip
    return path


def frame_at(f, t, dest):
    ffmpeg("-ss", f"{max(0.0, t):.3f}", "-i", f, "-frames:v", "1", "-update", "1", dest)
    return dest


# ---------- proxy ----------


def proxy(src, out):
    """Small copies for editing: same length, frame rate and sound, a keyframe
    every second so they scrub quickly.

    SHORT=540     the short side in pixels (240-1080)
    FORMAT=mp4    mp4 (H.264, smallest) or prores (ProRes 422 Proxy .mov, for editors)
    Output: <name>_proxy.mp4|.mov per video and proxy.txt (sizes before and after)."""
    out = pathlib.Path(out)
    files = [f for f in inputs(src, VIDEO) if not f.stem.endswith("_proxy")]
    short = int(env_float("SHORT", 540, 240, 1080)) // 2 * 2
    fmt = os.environ.get("FORMAT", "mp4").strip().lower() or "mp4"
    if fmt not in ("mp4", "prores"):
        fail(f"FORMAT must be mp4 or prores: {fmt}")
    rows = ["file\tsize\tproxy\tproxy size"]
    t0 = time.time()
    for f in files:
        info = video_info(f)
        if not info:
            print(f"{f.name}: no video stream, skipped", flush=True)
            continue
        s = min(short, min(info["w"], info["h"])) // 2 * 2
        scale = f"scale='if(gte(iw,ih),-2,{s})':'if(gte(iw,ih),{s},-2)'"
        gop = max(1, round(float(info["fps"]) or 30))
        if fmt == "mp4":
            dest = out / f"{f.stem}_proxy.mp4"
            codec = ["-c:v", "libx264", "-preset", "veryfast", "-crf", "26", "-g", str(gop),
                     "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "128k", "-movflags", "+faststart"]  # fmt: skip
        else:
            dest = out / f"{f.stem}_proxy.mov"
            codec = ["-c:v", "prores_ks", "-profile:v", "0", "-pix_fmt", "yuv422p10le",
                     "-c:a", "pcm_s16le"]  # fmt: skip
        ffmpeg("-i", f, "-map", "0:v:0", "-map", "0:a?", "-map_metadata", "0",
               "-vf", scale, *codec, dest)  # fmt: skip
        a, b = f.stat().st_size / 1e6, dest.stat().st_size / 1e6
        rows.append(f"{f.name}\t{a:.1f} MB\t{dest.name}\t{b:.1f} MB")
        print(f"{f.name}: {a:.0f} MB -> {dest.name} {b:.1f} MB", flush=True)
    (out / "proxy.txt").write_text("\n".join(rows) + "\n", encoding="utf-8")
    print(f"done in {time.time() - t0:.0f}s", flush=True)


# ---------- scenes ----------


def scene_list(cuts, duration, min_len):
    """[(start, end)] from cut times: a scene shorter than min_len joins the one before
    (the first joins the next)."""
    edges = [0.0]
    for t in sorted(cuts):
        if t - edges[-1] >= min_len and duration - t > 0:
            edges.append(t)
    if len(edges) > 1 and duration - edges[-1] < min_len:
        edges.pop()
    edges.append(duration)
    return list(itertools.pairwise(edges))


def cut_times(f, threshold):
    run = subprocess.run(
        ["ffmpeg", "-hide_banner", "-nostats", "-i", str(f), "-map", "0:v:0", "-an",
         "-vf", f"scale=320:-2,select='gt(scene,{threshold})',showinfo", "-f", "null", "-"],
        capture_output=True, text=True, check=False,
    )  # fmt: skip
    if run.returncode:
        fail(f"{f.name}: ffmpeg could not read it:\n{run.stderr[-800:]}")
    return [float(m) for m in re.findall(r"pts_time:\s*([0-9.]+)", run.stderr)]


def contact_sheet(cv2, np, thumbs, labels, dest, cols=6):
    tw = 320
    th = round(tw * thumbs[0].shape[0] / thumbs[0].shape[1])
    rows = math.ceil(len(thumbs) / cols)
    sheet = np.full((rows * (th + 30) + 10, cols * (tw + 10) + 10, 3), 24, np.uint8)
    for i, (img, label) in enumerate(zip(thumbs, labels)):
        r, c = divmod(i, cols)
        x, y = 10 + c * (tw + 10), 10 + r * (th + 30)
        sheet[y : y + th, x : x + tw] = cv2.resize(
            img, (tw, th), interpolation=cv2.INTER_AREA
        )
        cv2.putText(
            sheet,
            label,
            (x, y + th + 20),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.5,
            (230, 230, 230),
            1,
            cv2.LINE_AA,
        )
    cv2.imwrite(str(dest), sheet, [cv2.IMWRITE_JPEG_QUALITY, 88])


def scenes(src, out):
    """Finds every cut (a change of shot) in each video.

    THRESHOLD=0.3  how big a change counts as a cut (0.05-0.9): lower finds more
    MIN=1          shortest scene in seconds (0.2-30): flashes join the scene before
    SPLIT=1        also cut each scene into its own clip <name>_scene01.mp4 ...
    Output: <name>_scenes.txt (number, start, end, length), <name>_scenes.jpg (the first
    frame of each scene, up to 120)."""
    import cv2
    import numpy as np

    out = pathlib.Path(out)
    threshold = env_float("THRESHOLD", 0.3, 0.05, 0.9)
    min_len = env_float("MIN", 1.0, 0.2, 30)
    split = os.environ.get("SPLIT", "0") == "1"
    for f in inputs(src, VIDEO):
        info = video_info(f)
        if not info or not info["duration"]:
            print(f"{f.name}: no video stream, skipped", flush=True)
            continue
        t0 = time.time()
        parts = scene_list(cut_times(f, threshold), info["duration"], min_len)
        lines = ["scene\tstart\tend\tlength"]
        lines += [
            f"{i}\t{stamp(a)}\t{stamp(b)}\t{b - a:.2f}s"
            for i, (a, b) in enumerate(parts, 1)
        ]
        (out / f"{f.stem}_scenes.txt").write_text(
            "\n".join(lines) + "\n", encoding="utf-8"
        )
        thumbs, labels = [], []
        with tempfile.TemporaryDirectory() as tmp:
            for i, (a, b) in enumerate(parts[:120], 1):
                p = frame_at(
                    f, a + min(0.1, (b - a) / 2), pathlib.Path(tmp) / f"{i}.jpg"
                )
                img = cv2.imread(str(p))
                if img is not None:
                    thumbs.append(img)
                    labels.append(f"{i}  {stamp(a)}")
        if thumbs:
            contact_sheet(cv2, np, thumbs, labels, out / f"{f.stem}_scenes.jpg")
        if split:
            for i, (a, b) in enumerate(parts, 1):
                ffmpeg("-ss", f"{a:.3f}", "-i", f, "-t", f"{b - a:.3f}", "-map", "0:v:0", "-map", "0:a?",
                       "-vf", EVEN, "-c:v", "libx264", "-crf", "18", "-preset", "medium", "-pix_fmt", "yuv420p",
                       "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart",
                       out / f"{f.stem}_scene{i:02d}.mp4")  # fmt: skip
        more = " (sheet shows the first 120)" if len(parts) > 120 else ""
        clips = f", {len(parts)} clips" if split else ""
        print(
            f"{f.name}: {len(parts)} scenes{more}{clips} in {time.time() - t0:.0f}s",
            flush=True,
        )


# ---------- chromakey ----------


def screen_colour(border):
    """(#rrggbb, 'green'|'blue') of a screen from the frame's edge pixels (N x 3 BGR),
    or None when the edge is not a clear green or blue."""
    import numpy as np

    b, g, r = (float(v) for v in np.median(border.reshape(-1, 3), axis=0))
    top, kind = (g, "green") if g >= b else (b, "blue")
    other = max(r, b if kind == "green" else g)
    if top < 40 or top < other * 1.25:
        return None
    return f"#{round(r):02x}{round(g):02x}{round(b):02x}", kind


def background_input(raw, project, w, h, fps, dur):
    """ffmpeg input args and a filter that gives [bg] at w x h, from BG=#hex or a file."""
    if re.fullmatch(r"#[0-9A-Fa-f]{6}", raw):
        return (
            ["-f", "lavfi", "-i", f"color=c=0x{raw[1:]}:s={w}x{h}:r={fps}:d={dur:.3f}"],
            "null",
        )
    p = pathlib.Path(project) / raw
    if p.suffix.lower() in IMAGE and p.is_file():
        args = ["-loop", "1", "-framerate", str(fps), "-t", f"{dur:.3f}", "-i", str(p)]
    elif p.suffix.lower() in VIDEO and p.is_file():
        args = ["-stream_loop", "-1", "-t", f"{dur:.3f}", "-i", str(p)]
    else:
        fail(f"BG must be #RRGGBB or a picture or video in the project: {raw}")
    return (
        args,
        f"scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h},setsar=1,fps={fps}",
    )


def checker(np, h, w, size=24):
    yy, xx = np.mgrid[0:h, 0:w]
    tile = ((yy // size + xx // size) % 2).astype("float32")
    return (tile * 60 + 150)[..., None].repeat(3, axis=2)


def chromakey(src, out):
    """Takes a green or blue screen out of each video (for a real screen; prod ai rmbg
    cuts people out of any background with AI).

    COLOR=auto     the screen's colour; auto reads it from the frame's edges, or #RRGGBB
    SIMILARITY=0.12  how far from that colour is still screen (0.01-0.5): higher takes more
    BLEND=0.08     how soft the edge is (0-0.5)
    SPILL=1        takes the green or blue glow off hair and edges (0: off)
                   (it also turns yellow things orange on a green screen: SPILL=0 then)
    BG=#hex|file   also lay the result over a colour, or a picture or video in the project
    Output: <name>_key.mov (ProRes 4444 with transparency, for Final Cut Pro),
    <name>_keyed.mp4 with BG, <name>_key_check.jpg (a frame on a checkerboard)."""
    import cv2
    import numpy as np

    out = pathlib.Path(out)
    project = (
        pathlib.Path(src) if pathlib.Path(src).is_dir() else pathlib.Path(src).parent
    )
    sim = env_float("SIMILARITY", 0.12, 0.01, 0.5)
    blend = env_float("BLEND", 0.08, 0.0, 0.5)
    spill = os.environ.get("SPILL", "1") != "0"
    raw_colour = os.environ.get("COLOR", "auto").strip() or "auto"
    bg = os.environ.get("BG", "").strip()
    bg_name = pathlib.Path(bg).name if bg and not bg.startswith("#") else None
    for f in inputs(src, VIDEO):
        if f.stem.endswith(("_key", "_keyed")) or f.name == bg_name:
            continue
        info = video_info(f)
        if not info:
            print(f"{f.name}: no video stream, skipped", flush=True)
            continue
        t0 = time.time()
        w, h, fps = info["w"], info["h"], info["fps"] or 30
        at = min(1.0, info["duration"] / 2)
        with tempfile.TemporaryDirectory() as tmp:
            frame = cv2.imread(str(frame_at(f, at, pathlib.Path(tmp) / "f.png")))
        if raw_colour == "auto":
            e = max(4, round(min(w, h) * 0.04))
            edge = np.concatenate([frame[:e].reshape(-1, 3), frame[-e:].reshape(-1, 3),
                                   frame[:, :e].reshape(-1, 3), frame[:, -e:].reshape(-1, 3)])  # fmt: skip
            found = screen_colour(edge)
            if not found:
                fail(
                    f"{f.name}: the edges are not a clear green or blue screen; set COLOR=#RRGGBB"
                )
            colour, kind = found
        else:
            if not re.fullmatch(r"#[0-9A-Fa-f]{6}", raw_colour):
                fail(f"COLOR must be auto or #RRGGBB: {raw_colour}")
            colour = raw_colour
            _r, g, b = (int(colour[i : i + 2], 16) for i in (1, 3, 5))
            kind = "green" if g >= b else "blue"
        key = f"format=yuva444p,chromakey=color=0x{colour[1:]}:similarity={sim:g}:blend={blend:g}"
        if spill:
            # the spill is taken off the screen's own channel only
            amounts = "green=-1:blue=0" if kind == "green" else "green=0:blue=-1"
            key += f",format=rgba,despill=type={kind}:{amounts}"
        dest = out / f"{f.stem}_key.mov"
        ffmpeg("-i", f, "-map", "0:v:0", "-map", "0:a?", "-vf", key + ",format=yuva444p10le",
               "-c:v", "prores_ks", "-profile:v", "4444", "-pix_fmt", "yuva444p10le",
               "-c:a", "pcm_s16le", dest)  # fmt: skip
        with tempfile.TemporaryDirectory() as tmp:
            p = pathlib.Path(tmp) / "k.png"
            ffmpeg(
                "-ss",
                f"{at:.3f}",
                "-i",
                dest,
                "-frames:v",
                "1",
                "-update",
                "1",
                "-pix_fmt",
                "rgba",
                p,
            )
            rgba = cv2.imread(str(p), cv2.IMREAD_UNCHANGED)
        a = rgba[:, :, 3:4].astype("float32") / 255
        shown = rgba[:, :, :3] * a + checker(np, h, w) * (1 - a)
        cv2.imwrite(str(out / f"{f.stem}_key_check.jpg"),
                    np.hstack([frame, shown.astype("uint8")]), [cv2.IMWRITE_JPEG_QUALITY, 88])  # fmt: skip
        made = [dest.name, f"{f.stem}_key_check.jpg"]
        if bg:
            args, fit = background_input(bg, project, w, h, fps, info["duration"])
            keyed = out / f"{f.stem}_keyed.mp4"
            graph = f"[1:v]{fit}[bg];[0:v]{key}[fg];[bg][fg]overlay=shortest=1,{EVEN},format=yuv420p[v]"
            ffmpeg("-i", f, *args, "-filter_complex", graph, "-map", "[v]", "-map", "0:a?",
                   "-c:v", "libx264", "-crf", "18", "-preset", "medium", *audio_args(info),
                   "-movflags", "+faststart", keyed)  # fmt: skip
            made.append(keyed.name)
        print(
            f"{f.name}: {kind} screen {colour} -> {', '.join(made)} in {time.time() - t0:.0f}s",
            flush=True,
        )


# ---------- track ----------


def smooth(values, k):
    """Centred moving average over 2k+1 values (ends use what they have)."""
    if k <= 0:
        return list(values)
    out = []
    for i in range(len(values)):
        part = values[max(0, i - k) : i + k + 1]
        out.append(sum(part) / len(part))
    return out


def pose(corners):
    """(cx, cy, width, angle in radians) of four corners: top-left, top-right, bottom-right, bottom-left."""
    (x0, y0), (x1, y1) = corners[0], corners[1]
    cx = sum(c[0] for c in corners) / 4
    cy = sum(c[1] for c in corners) / 4
    return cx, cy, math.hypot(x1 - x0, y1 - y0), math.atan2(y1 - y0, x1 - x0)


def follow(cv2, np, frames, start, box):
    """Corners of `box` (x1, y1, x2, y2 on frame `start`) on every frame, and whether each
    frame was found, by optical flow on features inside the box, forwards and backwards."""
    x1, y1, x2, y2 = box
    first = np.float32([[x1, y1], [x2, y1], [x2, y2], [x1, y2]])
    corners = [None] * len(frames)
    found = [False] * len(frames)
    corners[start], found[start] = first, True
    lk = {
        "winSize": (21, 21),
        "maxLevel": 3,
        "criteria": (cv2.TERM_CRITERIA_EPS | cv2.TERM_CRITERIA_COUNT, 30, 0.01),
    }
    for order in (range(start + 1, len(frames)), range(start - 1, -1, -1)):
        cur = first.copy()
        prev_i = start
        pts = None
        for i in order:
            prev = frames[prev_i]
            if pts is None or len(pts) < 25:
                mask = np.zeros(prev.shape, np.uint8)
                cv2.fillPoly(mask, [cur.astype(np.int32)], 255)
                pts = cv2.goodFeaturesToTrack(prev, 300, 0.01, 4, mask=mask)
            ok = False
            if pts is not None and len(pts) >= 6:
                nxt, st, _ = cv2.calcOpticalFlowPyrLK(prev, frames[i], pts, None, **lk)
                back, st2, _ = cv2.calcOpticalFlowPyrLK(
                    frames[i], prev, nxt, None, **lk
                )
                good = (
                    (st.ravel() == 1)
                    & (st2.ravel() == 1)
                    & (np.linalg.norm(pts - back, axis=2).ravel() < 1.0)
                )
                if good.sum() >= 6:
                    m, inl = cv2.estimateAffinePartial2D(pts[good], nxt[good], method=cv2.RANSAC,
                                                         ransacReprojThreshold=2.0)  # fmt: skip
                    if m is not None and inl is not None and inl.sum() >= 6:
                        cur = cv2.transform(cur[None], m)[0]
                        pts = nxt[good][inl.ravel() == 1].reshape(-1, 1, 2)
                        ok = True
            if not ok:
                pts = None  # look for new features next frame; the box holds still
            corners[i], found[i] = cur.copy(), ok
            prev_i = i
    return corners, found


def overlay_rgba(np, frame, layer):
    a = layer[:, :, 3:4].astype("float32") / 255
    return (frame * (1 - a) + layer[:, :, :3] * a).astype("uint8")


def track(src, out):
    """Follows a thing through each video: it moves, grows and turns with it.

    BOX=x1,y1,x2,y2  the thing, in percent of the frame (required), on the frame at AT
    AT=0           the second where BOX is drawn; it is followed forwards and back from there
    ATTACH=file    a picture in the project (PNG with transparency) pinned over the thing
    FOLLOW=all     all: place, size and turn; scale: place and size; move: place only
    SMOOTH=2       frames on each side to even out shake in the path (0-10)
    Output: <name>_track.csv (frame, time, centre x, y, size, angle, found),
    <name>_track.mp4 (the box drawn: green found, red held), <name>_tracked.mp4 with ATTACH.
    It follows texture: a plain wall, a fast blur or a thing that leaves the frame is held
    where it was last seen (red), and the count of those frames is printed."""
    import cv2
    import numpy as np
    from prod_blur import decoder, frames_of
    from prod_edit import parse_box
    from prod_eyes import colours

    out = pathlib.Path(out)
    project = (
        pathlib.Path(src) if pathlib.Path(src).is_dir() else pathlib.Path(src).parent
    )
    raw_box = os.environ.get("BOX", "").strip()
    if not raw_box:
        fail(
            "track needs BOX=x1,y1,x2,y2 (percent of the frame) around the thing to follow"
        )
    at = env_float("AT", 0, 0, 36000)
    k = int(env_float("SMOOTH", 2, 0, 10))
    mode = os.environ.get("FOLLOW", "all").strip().lower() or "all"
    if mode not in ("all", "scale", "move"):
        fail(f"FOLLOW must be all, scale or move: {mode}")
    attach = os.environ.get("ATTACH", "").strip()
    sticker = None
    if attach:
        p = project / attach
        if p.suffix.lower() not in IMAGE or not p.is_file():
            fail(f"ATTACH must be a picture in the project: {attach}")
        sticker = cv2.imread(str(p), cv2.IMREAD_UNCHANGED)
        if sticker.ndim == 2:
            sticker = cv2.cvtColor(sticker, cv2.COLOR_GRAY2BGRA)
        elif sticker.shape[2] == 3:
            sticker = cv2.cvtColor(sticker, cv2.COLOR_BGR2BGRA)
        if sticker.dtype != np.uint8:  # a 16-bit PNG
            sticker = (sticker.astype("float32") / 257).round().astype(np.uint8)
    for f in inputs(src, VIDEO):
        if f.stem.endswith(("_track", "_tracked")):
            continue
        info = video_info(f)
        if not info:
            print(f"{f.name}: no video stream, skipped", flush=True)
            continue
        if info["duration"] > 600:
            fail(
                f"{f.name}: {info['duration']:.0f}s is longer than 10 minutes; cut the part first"
            )
        t0 = time.time()
        w, h, fps = info["w"], info["h"], float(info["fps"]) or 30.0
        col = dict(colours(f, h))
        col["dec"] += (
            f",fps={info['fps']}"  # one frame per tick, also for a phone's variable rate
        )
        s = min(1.0, 640 / max(w, h))
        small = []
        for img in frames_of(decoder(f, col), w, h):
            g = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
            small.append(
                cv2.resize(
                    g, (round(w * s), round(h * s)), interpolation=cv2.INTER_AREA
                )
            )
        if not small:
            fail(f"{f.name}: no frames could be read")
        start = min(len(small) - 1, round(at * fps))
        bx = parse_box(raw_box, w, h)
        corners, found = follow(cv2, np, small, start, [v * s for v in bx])
        poses = [pose(c / s) for c in corners]
        cx, cy, size, ang = (smooth(list(v), k) for v in zip(*poses))
        ang = smooth(list(np.unwrap([p[3] for p in poses])), k)
        base = poses[start]
        rows = ["frame,time,x,y,size,angle,found"]
        for i in range(len(poses)):
            rows.append(f"{i},{i / fps:.3f},{cx[i]:.1f},{cy[i]:.1f},{size[i]:.1f},"
                        f"{math.degrees(ang[i]):.2f},{int(found[i])}")  # fmt: skip
        (out / f"{f.stem}_track.csv").write_text(
            "\n".join(rows) + "\n", encoding="utf-8"
        )
        ph = min(720, h) // 2 * 2
        pw = round(w * ph / h) // 2 * 2
        prev = subprocess.Popen(
            ["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{pw}x{ph}",
             "-r", str(info["fps"]), "-i", "-", "-c:v", "libx264", "-crf", "23", "-preset", "fast",
             "-pix_fmt", "yuv420p", str(out / f"{f.stem}_track.mp4")],
            stdin=subprocess.PIPE,
        )  # fmt: skip
        enc = None
        if sticker is not None:
            from prod_ai import nvenc_ok
            from prod_assemble import venc

            enc = subprocess.Popen(
                ["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{w}x{h}",
                 "-r", str(info["fps"]), "-i", "-", "-i", str(f), "-map", "0:v", "-map", "1:a?",
                 "-vf", EVEN + "," + col["enc"], *venc(nvenc_ok(), final=True), *col["tags"], *audio_args(info),
                 "-movflags", "+faststart", str(out / f"{f.stem}_tracked.mp4")],
                stdin=subprocess.PIPE,
            )  # fmt: skip
            bw, bh = bx[2] - bx[0], bx[3] - bx[1]
            fit = min(bw / sticker.shape[1], bh / sticker.shape[0])
        for i, img in enumerate(frames_of(decoder(f, col), w, h)):
            if i >= len(poses):
                break
            view = cv2.resize(img, (pw, ph), interpolation=cv2.INTER_AREA)
            q = (corners[i] / s * (pw / w)).astype(np.int32)
            cv2.polylines(
                view,
                [q],
                True,
                (60, 220, 60) if found[i] else (40, 40, 230),
                2,
                cv2.LINE_AA,
            )
            prev.stdin.write(view.tobytes())
            if enc is not None:
                scale = fit * (size[i] / base[2] if mode in ("all", "scale") else 1.0)
                turn = math.degrees(ang[i] - base[3]) if mode == "all" else 0.0
                m = cv2.getRotationMatrix2D(
                    (sticker.shape[1] / 2, sticker.shape[0] / 2), -turn, scale
                )
                m[0, 2] += cx[i] - sticker.shape[1] / 2
                m[1, 2] += cy[i] - sticker.shape[0] / 2
                layer = cv2.warpAffine(sticker, m, (w, h), flags=cv2.INTER_LINEAR,
                                       borderMode=cv2.BORDER_CONSTANT, borderValue=(0, 0, 0, 0))  # fmt: skip
                enc.stdin.write(overlay_rgba(np, img, layer).tobytes())
        prev.stdin.close()
        prev.wait()
        if enc is not None:
            enc.stdin.close()
            if enc.wait() != 0:
                fail(f"{f.name}: encoding failed")
        lost = found.count(False)
        print(f"{f.name}: {len(poses)} frames, held (not found) in {lost}; "
              f"done in {time.time() - t0:.0f}s", flush=True)  # fmt: skip


# ---------- composite ----------

BLENDS = {
    "normal": None,
    "screen": ("screen", "black"),
    "add": ("addition", "black"),
    "lighten": ("lighten", "black"),
    "multiply": ("multiply", "white"),
    "darken": ("darken", "white"),
    "overlay": ("overlay", "0x808080"),
    "softlight": ("softlight", "0x808080"),
}
PLACES = {
    "center": ("(W-w)/2", "(H-h)/2"),
    "top-left": ("{m}", "{m}"),
    "top": ("(W-w)/2", "{m}"),
    "top-right": ("W-w-{m}", "{m}"),
    "left": ("{m}", "(H-h)/2"),
    "right": ("W-w-{m}", "(H-h)/2"),
    "bottom-left": ("{m}", "H-h-{m}"),
    "bottom": ("(W-w)/2", "H-h-{m}"),
    "bottom-right": ("W-w-{m}", "H-h-{m}"),
}
LAYER_KEYS = ("pos", "scale", "when", "opacity", "blend", "fade", "margin")


def layer_defaults():
    return {
        "pos": os.environ.get("POS", "center").strip() or "center",
        "scale": os.environ.get("SCALE", "0.3").strip() or "0.3",
        "when": os.environ.get("WHEN", "").strip(),
        "opacity": os.environ.get("OPACITY", "1").strip() or "1",
        "blend": os.environ.get("BLEND", "normal").strip() or "normal",
        "fade": os.environ.get("FADE", "0.3").strip() or "0.3",
        "margin": os.environ.get("MARGIN", "4").strip() or "4",
    }


def parse_layers(text, defaults, duration):
    """`file | pos=top-right | scale=0.2 | when=1-5 | opacity=0.8 | blend=screen | fade=0.5`
    per line -> [{file, pos, scale, start, end, opacity, blend, fade, margin}]. Raises
    ValueError with the line on a mistake."""
    layers = []
    for n, line in enumerate(text.splitlines(), 1):
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        parts = [p.strip() for p in line.split("|")]
        spec = dict(defaults)
        for p in parts[1:]:
            k, eq, v = p.partition("=")
            k = k.strip().lower()
            if not eq or k not in LAYER_KEYS:
                raise ValueError(
                    f"line {n}: '{p}' is not one of {', '.join(LAYER_KEYS)}=..."
                )
            spec[k] = v.strip()
        layers.append(check_layer(parts[0], spec, duration, f"line {n}"))
    return layers


def check_layer(name, spec, duration, where):
    def num(key, lo, hi):
        try:
            v = float(spec[key])
        except ValueError:
            raise ValueError(f"{where}: {key} must be a number: {spec[key]}") from None
        if not lo <= v <= hi:
            raise ValueError(f"{where}: {key} must be {lo}-{hi}: {spec[key]}")
        return v

    if not name:
        raise ValueError(f"{where}: no file named")
    pos = spec["pos"].lower()
    if pos not in PLACES and pos != "fill":
        try:
            px, py = (float(v) for v in pos.split(","))
        except ValueError:
            raise ValueError(
                f"{where}: pos must be center, top-left ... bottom-right, fill or x,y in percent: {pos}"
            ) from None
        if not (0 <= px <= 100 and 0 <= py <= 100):
            raise ValueError(f"{where}: pos x,y must be 0-100: {pos}")
    blend = spec["blend"].lower()
    if blend not in BLENDS:
        raise ValueError(f"{where}: blend must be one of {', '.join(BLENDS)}: {blend}")
    start, end = 0.0, duration
    if spec["when"]:
        try:
            start, end = (float(v) for v in spec["when"].split("-"))
        except ValueError:
            raise ValueError(
                f"{where}: when must be start-end in seconds: {spec['when']}"
            ) from None
        if not 0 <= start < end:
            raise ValueError(f"{where}: when needs start < end: {spec['when']}")
        if start >= duration:
            raise ValueError(
                f"{where}: when starts after the video ends ({duration:.1f}s)"
            )
        end = min(end, duration)
    fade = min(num("fade", 0, 10), (end - start) / 2)
    return {
        "file": name,
        "pos": pos,
        "scale": num("scale", 0.01, 1),
        "start": start,
        "end": end,
        "opacity": num("opacity", 0, 1),
        "blend": blend,
        "fade": fade,
        "margin": num("margin", 0, 40),
    }


def layer_graph(layers, kinds, W, H, fps):
    """The filter graph over input 0 (the video); input i+1 is layer i. Ends in [v]."""
    g, prev = [], "[0:v]"
    for i, L in enumerate(layers, 1):
        m = round(L["margin"] * min(W, H) / 100)
        if L["pos"] == "fill":
            size, x, y = (
                f"scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H}",
                "0",
                "0",
            )
        else:
            sw = max(2, round(W * L["scale"] / 2) * 2)
            size = f"scale={sw}:-2"
            if L["pos"] in PLACES:
                x, y = (e.format(m=m) for e in PLACES[L["pos"]])
            else:
                px, py = (float(v) for v in L["pos"].split(","))
                x, y = f"W*{px / 100:g}-w/2", f"H*{py / 100:g}-h/2"
        a, b, d = L["start"], L["end"], L["fade"]
        shift = f"setpts=PTS-STARTPTS+{a:.3f}/TB," if kinds[i - 1] == "video" else ""
        fades = ""
        if d > 0:
            fades = f",fade=t=in:st={a:.3f}:d={d:.3f}:alpha=1,fade=t=out:st={b - d:.3f}:d={d:.3f}:alpha=1"
        opacity = (
            f",colorchannelmixer=aa={L['opacity']:g}"
            if L["blend"] == "normal" and L["opacity"] < 1
            else ""
        )
        g.append(f"[{i}:v]{shift}format=rgba,{size}{opacity}{fades}[l{i}]")
        when = f"enable='between(t,{a:.3f},{b:.3f})'"
        if L["blend"] == "normal":
            g.append(f"{prev}[l{i}]overlay=x={x}:y={y}:{when}:eof_action=pass[v{i}]")
        else:
            mode, neutral = BLENDS[L["blend"]]
            g.append(f"color=c={neutral}:s={W}x{H}:r={fps}[c{i}]")
            g.append(
                f"[c{i}][l{i}]overlay=x={x}:y={y}:{when}:eof_action=pass:shortest=0,format=gbrp[f{i}]"
            )
            g.append(f"{prev}format=gbrp[p{i}]")
            g.append(
                f"[p{i}][f{i}]blend=all_mode={mode}:all_opacity={L['opacity']:g}:shortest=1[v{i}]"
            )
        prev = f"[v{i}]"
    g.append(f"{prev}{EVEN},format=yuv420p[v]")
    return ";".join(g)


def composite(src, out):
    """Lays pictures and videos over a video.

    One layer: push <name>_over.png (or .mov with transparency, .mp4, .jpg) beside
    <name>.mp4, set with POS, SCALE, WHEN, OPACITY, BLEND, FADE, MARGIN. Several: push
    <name>_layers.txt, one layer a line, first at the bottom:
        logo.png | pos=top-right | scale=0.15 | opacity=0.9
        light_leak.mp4 | pos=fill | blend=screen | when=0-3 | fade=0.5
        title_alpha.mov | pos=50,80 | scale=0.6 | when=1-5
    pos: center, top, top-left ... bottom-right, fill (the whole frame) or x,y in percent
    (the layer's centre); scale: its width as a share of the video's (0.01-1);
    when: seconds; blend: normal, screen, add, lighten, multiply, darken, overlay, softlight;
    fade: seconds in and out; margin: percent from the edge.
    Output: <name>_comp.mp4 with the video's sound and <name>_comp_check.jpg."""
    out = pathlib.Path(out)
    src = pathlib.Path(src)
    project = src if src.is_dir() else src.parent
    defaults = layer_defaults()
    done = 0
    for f in inputs(src, VIDEO):
        if f.stem.endswith(("_comp", "_over")) or "_over" in f.stem:
            continue
        spec_file = project / f"{f.stem}_layers.txt"
        overs = sorted(
            p
            for p in project.glob(f"{f.stem}_over.*")
            if p.suffix.lower() in IMAGE | VIDEO
        )
        if not spec_file.is_file() and not overs:
            continue
        info = video_info(f)
        if not info:
            print(f"{f.name}: no video stream, skipped", flush=True)
            continue
        t0 = time.time()
        W, H, fps = info["w"], info["h"], info["fps"] or 30
        try:
            if spec_file.is_file():
                layers = parse_layers(
                    spec_file.read_text(encoding="utf-8"), defaults, info["duration"]
                )
            else:
                layers = [
                    check_layer(overs[0].name, defaults, info["duration"], "settings")
                ]
        except ValueError as e:
            fail(f"{f.name}: {e}")
        if not layers:
            fail(f"{spec_file.name}: no layers")
        args, kinds = [], []
        for L in layers:
            p = project / L["file"]
            if not p.is_file():
                fail(f"{f.name}: layer {L['file']} is not in the project")
            if p.suffix.lower() in IMAGE:
                args += [
                    "-loop",
                    "1",
                    "-framerate",
                    str(fps),
                    "-t",
                    f"{info['duration']:.3f}",
                    "-i",
                    str(p),
                ]
                kinds.append("picture")
            elif p.suffix.lower() in VIDEO:
                args += ["-i", str(p)]
                kinds.append("video")
                got = video_info(p)
                if not got:
                    fail(f"{f.name}: layer {L['file']} has no video stream")
                if got[
                    "duration"
                ]:  # a short clip ends (and fades out) when it runs out
                    L["end"] = min(L["end"], L["start"] + got["duration"])
                    L["fade"] = min(L["fade"], (L["end"] - L["start"]) / 2)
            else:
                fail(f"{f.name}: layer {L['file']} is not a picture or video")
        graph = layer_graph(layers, kinds, W, H, fps)
        dest = out / f"{f.stem}_comp.mp4"
        ffmpeg("-i", f, *args, "-filter_complex", graph, "-map", "[v]", "-map", "0:a?",
               "-c:v", "libx264", "-crf", "18", "-preset", "medium", *audio_args(info),
               "-t", f"{info['duration']:.3f}", "-movflags", "+faststart", dest)  # fmt: skip
        mid = (layers[0]["start"] + layers[0]["end"]) / 2
        frame_at(dest, mid, out / f"{f.stem}_comp_check.jpg")
        done += 1
        print(
            f"{f.name}: {len(layers)} layer(s) -> {dest.name} in {time.time() - t0:.0f}s",
            flush=True,
        )
    if not done:
        fail(
            "composite: no video has a <name>_over.<ext> or <name>_layers.txt beside it"
        )


# ---------- restore ----------


def interlaced(text):
    """(True, 'tff'|'bff') when ffmpeg idet's multi-frame counts say the video is
    interlaced, else (False, None)."""
    m = re.findall(
        r"Multi frame detection:\s*TFF:\s*(\d+)\s*BFF:\s*(\d+)\s*Progressive:\s*(\d+)",
        text,
    )
    if not m:
        return False, None
    tff, bff, prog = (int(v) for v in m[-1])
    top = max(tff, bff)  # real tape video has one field order, far ahead of the rest
    if top >= 10 and top > 2 * prog and top > 3 * min(tff, bff):
        return True, "tff" if tff >= bff else "bff"
    return False, None


def restore_chain(inter, parity, denoise, deflicker, deband, colour, sharpen):
    steps = []
    if inter:
        steps.append(f"bwdif=mode=send_frame:parity={parity}:deint=all")
    if denoise > 0:
        steps.append(
            f"hqdn3d={denoise:g}:{denoise * 0.75:g}:{denoise * 1.5:g}:{denoise * 1.1:g}"
        )
    if deflicker:
        steps.append("deflicker=mode=pm:size=5")
    if deband:
        steps.append("deband")
    if colour > 0:
        steps.append(f"normalize=smoothing=24:independence=0.6:strength={colour:g}")
    if sharpen > 0:
        steps.append(f"unsharp=5:5:{sharpen:g}:5:5:0")
    steps += [EVEN, "format=yuv420p"]
    return ",".join(steps)


def restore(src, out):
    """Cleans old or poor video (camcorder tapes, old phones, dark rooms).

    DEINTERLACE=auto  comb lines of tape video removed (auto: measured; 1 always; 0 never)
    DENOISE=4      grain and noise (0-10)
    DEFLICKER=1    evens out brightness that pumps from frame to frame (0: off)
    DEBAND=1       smooths steps in skies and walls (0: off)
    COLOR=0.7      stretches faded or tinted colour back out (0-1; 0: off)
    SHARPEN=0.6    (0-2)
    Output: <name>_restored.mp4 with the original sound, <name>_compare.mp4 (before | after).
    Bigger: prod ai vupscale; smoother motion: prod ai smooth; shake: prod ai stable."""
    out = pathlib.Path(out)
    mode = os.environ.get("DEINTERLACE", "auto").strip().lower() or "auto"
    if mode not in ("auto", "1", "0"):
        fail(f"DEINTERLACE must be auto, 1 or 0: {mode}")
    denoise = env_float("DENOISE", 4, 0, 10)
    deflicker = os.environ.get("DEFLICKER", "1") != "0"
    deband = os.environ.get("DEBAND", "1") != "0"
    colour = env_float("COLOR", 0.7, 0, 1)
    sharpen = env_float("SHARPEN", 0.6, 0, 2)
    for f in inputs(src, VIDEO):
        if f.stem.endswith(("_restored", "_compare")):
            continue
        info = video_info(f)
        if not info:
            print(f"{f.name}: no video stream, skipped", flush=True)
            continue
        t0 = time.time()
        inter, parity = mode == "1", "auto"
        if mode == "auto":
            run = subprocess.run(
                ["ffmpeg", "-hide_banner", "-nostats", "-i", str(f), "-map", "0:v:0", "-an",
                 "-frames:v", "400", "-vf", "idet", "-f", "null", "-"],
                capture_output=True, text=True, check=False,
            )  # fmt: skip
            inter, found = interlaced(run.stderr)
            parity = found or "auto"
        chain = restore_chain(
            inter, parity, denoise, deflicker, deband, colour, sharpen
        )
        dest = out / f"{f.stem}_restored.mp4"
        ffmpeg("-i", f, "-map", "0:v:0", "-map", "0:a?", "-vf", chain,
               "-c:v", "libx264", "-crf", "18", "-preset", "medium", *audio_args(info),
               "-movflags", "+faststart", dest)  # fmt: skip
        cmp = compare(f, dest, out, info["h"])
        did = [n for n, on in (("deinterlaced", inter), ("denoised", denoise > 0), ("deflickered", deflicker),
                               ("debanded", deband), ("colour", colour > 0), ("sharpened", sharpen > 0)) if on]  # fmt: skip
        print(f"{f.name}: {', '.join(did) or 'nothing to do'} -> {dest.name}, {cmp.name} "
              f"in {time.time() - t0:.0f}s", flush=True)  # fmt: skip
