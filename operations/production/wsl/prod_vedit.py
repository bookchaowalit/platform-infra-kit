"""Things taken out of videos, for prod-ai edit (it takes videos as well as pictures).

Without PROMPT, the part named by MASK='the man in red', BOX=x1,y1,x2,y2 or a
pushed <name>_mask.png is taken out of every frame of each video:

1. The mask. MASK words are found by CLIPSeg in the frame where they show
   best, and SAM 2.1 follows each thing it found through the video, forwards
   and backwards from that frame. BOX is followed the same way from the first
   frame; TRACK=0 keeps it in place (a logo, a burned-in title). A
   <name>_mask.png (white = take out) stays in place.
2. The fill. Where the camera stands still, each hidden pixel comes from the
   nearest frame in which it can be seen: the real background, sharp. What is
   never seen is drawn by Wan2.1 VACE 1.3B on the GPU, in a crop around the
   hole, about 2.5 s of video at a time, each piece starting from the end of
   the one before so the fill stays steady. FAST=1 draws it with LaMa frame
   by frame instead: minutes rather than an hour, but the fill can flicker.
   CLOUD=1 draws it on fal.ai (VOID, which also takes away shadows and
   reflections inside the mask): $0.05 for every 6.5 s, paid.
3. Only the masked pixels change; the rest of each frame and the sound are
   the original's.

Output per video:
  <name>_erase.mp4   the video without it (same size, frame rate and sound)
  <name>_mask.mp4    what was taken out, in red over the video, to check
  <name>_check.jpg   before | after at three moments

Settings (GROW and THRESHOLD work as for pictures):
  TRACK=0      keep the BOX in place instead of following it
  WHEN=0-3.5   only take it out in that time (seconds; 0-3.5,6-7 for two
               parts): a title that is there for a while; faster too
  STATIC=1|0   the camera stands still / moves (default: measured)
  SCENE='a brick wall'  what is behind the thing, for the part that is drawn
               (Thai is put into English first; default: nothing there)
  STEPS=20     VACE steps (10-40); CFG=1 (up to 6: follows SCENE harder,
               twice as slow)
  FAST=1, CLOUD=1  as above; with CLOUD=1, PASS2=1 runs VOID's second pass,
               steadier on long clips ($0.10 for every 6.5 s)

Time on the RTX 3050 for a drawn fill: about 7 minutes per second of 30 fps
video (8 s of 1080x1920 in 57 min); FAST=1 took 1.6 min. Following a thing
takes about 0.7 s a frame, and a still camera with a moving thing needs
little or no drawing (5 s in 2.2 min). Queue long clips with --night, or use FAST=1 or CLOUD=1. Videos are
kept in memory: up to 60 s, and about 6 GB of frames (60 s of 1080p).

Models: SAM 2.1 base-plus (facebook/sam2.1-hiera-base-plus, 0.3 GB,
Apache-2.0); Wan2.1 VACE 1.3B (Apache-2.0, the one prod motion uses);
CLIPSeg and LaMa as for pictures.
"""

import math
import os
import pathlib
import subprocess
import sys
import tempfile
import time

import numpy as np

from prod_ai import env_int, video_info
from prod_gen import env_float
from prod_vmatte import frames as read_frames
from prod_vmatte import h264, writer

SAM = "facebook/sam2.1-hiera-base-plus"
SAM_REV = "b7320756a13354e7530a63935656d35b2f91a290"
MAX_SECONDS = 60
MAX_BYTES = 6e9  # frames kept in memory at full size
CHUNK = 81  # frames per VACE pass (Wan takes 4k+1)
OVERLAP = 8  # frames of the pass before, given as finished context
AREA = 832 * 480  # the size Wan 1.3B draws at
VOID = "fal-ai/void-video-inpainting"
VOID_MAX = 197  # VOID takes 69, 77, ... 197 frames
NOTHING = "the same scene with nothing in the way, empty background"
VOID_NEG = (
    "The video is not of a high quality, it has a low resolution. Watermark present"
    " in each frame. The background is solid. Strange body and strange trajectory."
    " Distortion."
)


def note(msg):
    print(msg, flush=True)


# ---------------------------------------------------------------- masks


def dilate(mask, px):
    import cv2

    px = round(px)
    if px < 1:
        return mask
    k = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * px + 1, 2 * px + 1))
    return cv2.dilate(mask.astype(np.uint8), k).astype(bool)


def find_things(frames, words, threshold, allowed):
    """(frame index, boxes) where CLIPSeg sees `words` best, or None. Up to
    five separate things, each a box x1, y1, x2, y2 in pixels."""
    import cv2
    from PIL import Image
    from prod_edit import heat

    h, w = frames.shape[1:3]
    best = None
    pool = np.flatnonzero(allowed)
    for t in pool[
        np.unique(np.linspace(0, len(pool) - 1, min(len(pool), 12)).round().astype(int))
    ]:
        prob = heat(Image.fromarray(frames[t]), words)
        score = float(prob[prob >= threshold].sum())
        if score and (best is None or score > best[0]):
            best = (score, t, prob >= threshold)
    if best is None:
        return None
    _, t, hit = best
    n, _, stats, _ = cv2.connectedComponentsWithStats(hit.astype(np.uint8), 8)
    parts = sorted(
        (s for s in stats[1:n] if s[4] >= 0.001 * w * h), key=lambda s: -s[4]
    )[:5]
    if not parts:
        return None
    return t, [
        [float(x), float(y), float(x + bw), float(y + bh)] for x, y, bw, bh, _ in parts
    ]


def track(frames, start, boxes):
    """(T, h, w) bool: the things in `boxes` (on frame `start`) followed by
    SAM 2.1 through the video, forwards and then backwards from `start`."""
    import cv2
    import torch
    from transformers import Sam2VideoModel, Sam2VideoProcessor

    T, h, w = frames.shape[:3]
    t0 = time.time()
    proc = Sam2VideoProcessor.from_pretrained(SAM, revision=SAM_REV)
    model = Sam2VideoModel.from_pretrained(SAM, revision=SAM_REV).to("cuda").eval()
    note(f"MODEL {SAM} loaded in {time.time() - t0:.0f}s")
    f = min(1.0, 1024 / max(w, h))  # SAM looks at 1024 px anyway
    sw, sh = round(w * f), round(h * f)
    small = [[c * f for c in b] for b in boxes]
    masks = np.zeros((T, h, w), bool)
    ids = list(range(1, len(boxes) + 1))
    t0 = time.time()
    for order in (range(start, T), range(start, -1, -1)):
        session = proc.init_video_session(inference_device="cuda", dtype=torch.float32)
        for n, t in enumerate(order):
            pic = cv2.resize(frames[t], (sw, sh), interpolation=cv2.INTER_AREA)
            inp = proc(images=pic, device="cuda", return_tensors="pt")
            if n == 0:
                proc.add_inputs_to_inference_session(
                    session,
                    frame_idx=0,
                    obj_ids=list(ids),  # SAM empties the list it is given
                    input_boxes=[small],
                    original_size=inp.original_sizes[0],
                )
            with torch.inference_mode():
                o = model(inference_session=session, frame=inp.pixel_values[0])
            logit = proc.post_process_masks(
                [o.pred_masks], original_sizes=inp.original_sizes, binarize=False
            )[0]
            logit = logit.float().amax(dim=0)[0].cpu().numpy()
            masks[t] |= cv2.resize(logit, (w, h), interpolation=cv2.INTER_LINEAR) > 0
        del session
    del model
    torch.cuda.empty_cache()
    note(f"  followed through {T} frames in {time.time() - t0:.0f}s")
    return masks


def when(raw, T, fps):
    """(T,) bool: the frames in WHEN='0-3.5,6-7' (seconds); all without it."""
    if not raw:
        return np.ones(T, bool)
    keep = np.zeros(T, bool)
    for part in raw.split(","):
        try:
            a, b = (float(v) for v in part.split("-"))
        except ValueError:
            sys.exit(
                f"WHEN must be start-end in seconds, e.g. 0-3.5 or 0-3.5,6-7: {raw}"
            )
        if not 0 <= a < b:
            sys.exit(f"WHEN: each part must be start-end with start < end: {part}")
        keep[math.floor(a * fps) : math.ceil(b * fps) + 1] = True
    if not keep.any():
        sys.exit(f"WHEN={raw} is after the end of the video ({T / fps:.1f}s)")
    return keep


def make_masks(f, frames, fps, words, box, grow_pct, threshold):
    """((T, h, w) bool masks, how) or (None, why not)."""
    from PIL import Image, ImageDraw
    from prod_edit import parse_box

    T, h, w = frames.shape[:3]
    raw = os.environ.get("WHEN", "").strip()
    allowed = when(raw, T, float(fps))
    during = f", {raw} s" if raw else ""
    painted = f.with_name(f"{f.stem}_mask.png")
    if painted.exists():
        with Image.open(painted) as im:
            m = np.array(im.convert("L").resize((w, h), Image.NEAREST)) > 127
        masks = np.broadcast_to(m, (T, h, w)).copy()
        masks[~allowed] = False
        return masks, f"painted mask {painted.name}{during}"
    if box:
        x1, y1, x2, y2 = parse_box(box, w, h)
        if os.environ.get("TRACK", "1") == "0":
            m = Image.new("L", (w, h), 0)
            ImageDraw.Draw(m).rectangle((x1, y1, x2, y2), fill=255)
            masks = np.broadcast_to(np.array(m) > 127, (T, h, w)).copy()
            how = f"BOX={box}, kept in place"
        else:
            first = int(np.flatnonzero(allowed)[0])
            masks = track(frames, first, [[x1, y1, x2, y2]])
            how = f"BOX={box}, followed by SAM 2.1"
    else:
        found = find_things(frames, words, threshold, allowed)
        if found is None:
            return (
                None,
                f"nothing found for {words!r} (other words, a lower THRESHOLD, or BOX=)",
            )
        start, boxes = found
        masks = track(frames, start, boxes)
        how = f"MASK={words!r}: {len(boxes)} thing(s) at frame {start}, followed by SAM 2.1"
    # a frame SAM misses next to ones it finds is kept masked, and edges grow
    masks[1:] |= masks[:-1].copy()
    masks[:-1] |= masks[1:].copy()
    px = max(w, h) * grow_pct / 100
    for t in range(T):
        masks[t] = dilate(masks[t], px) if allowed[t] else False
    return masks, how + during


# ---------------------------------------------------------------- still camera


def camera_still(frames, masks):
    """True when the picture outside the masks does not move."""
    import cv2

    T, h, w = frames.shape[:3]
    f = 480 / max(w, h)
    size = (max(16, round(w * f)), max(16, round(h * f)))

    def prep(t):
        g = cv2.cvtColor(
            cv2.resize(frames[t], size, interpolation=cv2.INTER_AREA),
            cv2.COLOR_RGB2GRAY,
        )
        m = (
            cv2.resize(masks[t].astype(np.uint8), size, interpolation=cv2.INTER_NEAREST)
            > 0
        )
        return g.astype(np.float32), m

    idx = np.unique(np.linspace(0, T - 1, min(T, 24)).round().astype(int))
    ref, rm = prep(idx[0])
    win = cv2.createHanningWindow(size, cv2.CV_32F)
    for t in idx[1:]:
        cur, cm = prep(t)
        keep = ~(rm | cm)
        if keep.mean() < 0.3:
            continue
        a = np.where(keep, ref - ref[keep].mean(), 0).astype(np.float32)
        b = np.where(keep, cur - cur[keep].mean(), 0).astype(np.float32)
        (dx, dy), _ = cv2.phaseCorrelate(a, b, win)
        diff = np.median(np.abs(ref[keep] - cur[keep]))
        if math.hypot(dx, dy) > 0.6 or diff > 6:
            return False
    return True


def from_other_frames(frames, masks):
    """Fill each masked pixel from the nearest frame that shows it (the camera
    stands still). Changes `frames`; returns the pixels no frame shows."""
    T = len(frames)
    ys, xs = np.nonzero(masks.any(axis=0))
    y1, y2, x1, x2 = ys.min(), ys.max() + 1, xs.min(), xs.max() + 1
    sub = frames[:, y1:y2, x1:x2]  # a view: writing to it writes to frames
    M = masks[:, y1:y2, x1:x2]
    h, w = M.shape[1:]
    far = 10**6

    def sweep(order):
        last = np.zeros((h * w, 3), np.uint8)
        when = np.full(h * w, -far, np.int64)
        got = {}
        for t in order:
            m = M[t].reshape(-1)
            idx = np.flatnonzero(m)
            got[t] = (idx, last[idx].copy(), np.abs(t - when[idx]))
            seen = ~m
            last[seen] = sub[t].reshape(-1, 3)[seen]
            when[seen] = t
        return got

    fwd = sweep(range(T))
    bwd = sweep(range(T - 1, -1, -1))
    holes = np.zeros_like(masks)
    for t in range(T):
        idx, a, da = fwd[t]
        _, b, db = bwd[t]
        if not len(idx):
            continue
        val = np.where((da <= db)[:, None], a, b)
        ok = np.minimum(da, db) < far // 2
        flat = sub[t].reshape(-1, 3)
        flat[idx[ok]] = val[ok]
        hole = np.zeros(h * w, bool)
        hole[idx[~ok]] = True
        holes[t, y1:y2, x1:x2] = hole.reshape(h, w)
    return holes


# ---------------------------------------------------------------- drawn fill


def soft(hole, px=2.0):
    """0-1 weight: 1 inside the hole, fading over px pixels outside it."""
    import cv2

    a = cv2.GaussianBlur(hole.astype(np.float32), (0, 0), px)
    return np.maximum(a * 2, hole).clip(0, 1)[..., None]


def crop_box(holes, w, h):
    """x1, y1, x2, y2 around every hole with room for context, not too long and thin."""
    ys, xs = np.nonzero(holes.any(axis=0))
    bx1, bx2, by1, by2 = xs.min(), xs.max() + 1, ys.min(), ys.max() + 1
    cw = min(w, max((bx2 - bx1) * 2, bx2 - bx1 + 128, w * 0.3))
    ch = min(h, max((by2 - by1) * 2, by2 - by1 + 128, h * 0.3))
    cw, ch = min(w, max(cw, ch / 2.2)), min(h, max(ch, cw / 2.2))
    cx, cy = (bx1 + bx2) / 2, (by1 + by2) / 2
    x1 = int(min(max(cx - cw / 2, 0), w - cw))
    y1 = int(min(max(cy - ch / 2, 0), h - ch))
    return x1, y1, x1 + int(cw), y1 + int(ch)


def draw_vace(frames, holes, scene, log):
    import cv2
    import torch
    from PIL import Image
    from prod_motion import load_vace
    from prod_video import NEGATIVE, encode

    steps = env_int("STEPS", 20)
    if not 10 <= steps <= 40:
        sys.exit("STEPS must be 10-40")
    cfg = env_float("CFG", 1.0, 1, 6)
    seed = env_int("SEED", 42)
    T, h, w = holes.shape
    when = np.flatnonzero(holes.any(axis=(1, 2)))
    first, last = max(0, when[0] - 4), min(T, when[-1] + 5)
    x1, y1, x2, y2 = crop_box(holes, w, h)
    cw, ch = x2 - x1, y2 - y1
    s = math.sqrt(AREA / (cw * ch))
    pw, ph = max(16, round(cw * s / 16) * 16), max(16, round(ch * s / 16) * 16)
    pos, neg = encode([scene], NEGATIVE + ", blurry patch, smudge, text, watermark")[0]
    pipe = load_vace()
    log.append(
        f"  drawn by VACE: frames {first}-{last - 1}, crop {cw}x{ch} at {x1},{y1}"
        f" drawn at {pw}x{ph}, {steps} steps, CFG {cfg}, seed {seed}, scene: {scene}"
    )
    t0 = time.time()
    passes = 1 + max(0, math.ceil((last - first - CHUNK) / (CHUNK - OVERLAP)))
    state = {"steps": 0, "label": ""}

    def step(_pipe, i, _t, kw):
        state["steps"] += 1
        k = state["steps"]
        if k % 5 == 0:
            left = (time.time() - t0) / k * (passes * steps - k)
            note(
                f"  {state['label']}: step {i + 1}/{steps}, about {left / 60:.0f} min to go"
            )
        return kw

    start = first
    while True:
        end = min(start + CHUNK, last)
        n = end - start
        keep = OVERLAP if start > first else 0  # finished frames from the last pass
        nf = 4 * math.ceil((n - 1) / 4) + 1
        video, mask = [], []
        for j in range(nf):
            t = start + min(j, n - 1)
            pic = cv2.resize(
                frames[t, y1:y2, x1:x2], (pw, ph), interpolation=cv2.INTER_AREA
            )
            m = cv2.resize(
                holes[t, y1:y2, x1:x2].astype(np.uint8),
                (pw, ph),
                interpolation=cv2.INTER_NEAREST,
            )
            # one latent cell (8 px) more, so the join is drawn too
            m = dilate(m, 8) if j >= keep else np.zeros_like(m, bool)
            pic[m] = 128
            video.append(Image.fromarray(pic))
            mask.append(Image.fromarray(m.astype(np.uint8) * 255))

        state["label"] = f"frames {start}-{end - 1}"
        out = pipe(
            video=video,
            mask=mask,
            prompt_embeds=pos.to("cuda"),
            negative_prompt_embeds=neg.to("cuda"),
            width=pw,
            height=ph,
            num_frames=nf,
            num_inference_steps=steps,
            guidance_scale=cfg,
            generator=torch.Generator("cpu").manual_seed(seed),
            callback_on_step_end=step,
        ).frames[0]
        out = (np.clip(np.asarray(out), 0, 1) * 255).round().astype(np.uint8)
        for j in range(keep, n):
            t = start + j
            hole = holes[t, y1:y2, x1:x2]
            if not hole.any():
                continue
            patch = cv2.resize(out[j], (cw, ch), interpolation=cv2.INTER_LANCZOS4)
            a = soft(hole)
            orig = frames[t, y1:y2, x1:x2].astype(np.float32)
            frames[t, y1:y2, x1:x2] = (
                (a * patch + (1 - a) * orig).round().clip(0, 255).astype(np.uint8)
            )
        if end >= last:
            break
        start = end - OVERLAP
    del pipe
    torch.cuda.empty_cache()
    note(f"  drawn in {(time.time() - t0) / 60:.1f} min")


def draw_lama(frames, holes, log):
    from PIL import Image
    from prod_edit import erase

    t0 = time.time()
    n = 0
    for t in np.flatnonzero(holes.any(axis=(1, 2))):
        m = Image.fromarray(holes[t].astype(np.uint8) * 255)
        frames[t] = np.asarray(erase(Image.fromarray(frames[t]), m))
        n += 1
    log.append(f"  drawn by LaMa, frame by frame ({n} frames)")
    note(f"  drawn by LaMa: {n} frames in {time.time() - t0:.0f}s")


def encode_frames(seq, dest, fps, w, h, pix="rgb24", crf="16"):
    cmd = ["ffmpeg", "-hide_banner", "-nostdin", "-loglevel", "error", "-y"]
    cmd += ["-f", "rawvideo", "-pix_fmt", pix, "-s", f"{w}x{h}"]
    cmd += ["-r", f"{fps.numerator}/{fps.denominator}", "-i", "-"]
    cmd += ["-c:v", "libx264", "-crf", crf, "-pix_fmt", "yuv420p", str(dest)]
    p = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    for fr in seq:
        p.stdin.write(np.ascontiguousarray(fr).tobytes())
    p.stdin.close()
    if p.wait():
        sys.exit(f"ffmpeg could not write {dest.name}")


def read_exact(path, w, h):
    """Every frame of path scaled to exactly w x h."""
    cmd = ["ffmpeg", "-hide_banner", "-nostdin", "-loglevel", "error", "-i", str(path)]
    cmd += ["-vf", f"scale={w}:{h}", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"]
    raw = subprocess.run(cmd, check=True, capture_output=True).stdout
    return np.frombuffer(raw, np.uint8).reshape(-1, h, w, 3)


def draw_cloud(frames, masks, fps, scene, tmp, log):
    """VOID on fal.ai draws the masked part, about 6.5 s a request."""
    import cv2
    from prod_cloud import Cloud, file_url

    T, h, w = masks.shape
    pass2 = os.environ.get("PASS2", "0") == "1"
    each = 0.10 if pass2 else 0.05
    count = math.ceil(T / VOID_MAX)  # pieces of even length: none mostly padding
    size = math.ceil(T / count)
    pieces = [(s, min(s + size, T)) for s in range(0, T, size)]
    f = min(1.0, 1280 / max(w, h))  # VOID draws at well under this
    sw, sh = round(w * f / 2) * 2, round(h * f / 2) * 2
    tmp = pathlib.Path(tmp)
    with Cloud() as cloud:
        cloud.afford(each * len(pieces), f"VOID for {len(pieces)} piece(s) of video")
        for i, (s, e) in enumerate(pieces):
            n = e - s
            nf = 69 + 8 * max(0, math.ceil((n - 69) / 8))
            pick = [s + min(j, n - 1) for j in range(nf)]
            vid, msk = tmp / f"piece{i}.mp4", tmp / f"piece{i}_mask.mp4"
            encode_frames(
                (
                    cv2.resize(frames[t], (sw, sh), interpolation=cv2.INTER_AREA)
                    for t in pick
                ),
                vid,
                fps,
                sw,
                sh,
            )
            encode_frames(  # VOID's mask: black = take out, white = keep
                (
                    cv2.resize(
                        np.where(masks[t], 0, 255).astype(np.uint8),
                        (sw, sh),
                        interpolation=cv2.INTER_NEAREST,
                    )
                    for t in pick
                ),
                msk,
                fps,
                sw,
                sh,
                pix="gray",
            )
            what = f"frames {s}-{e - 1} ({nf} sent)"
            cloud.approve(VOID, each, what)
            args = {
                "video_url": cloud.upload(vid),
                "quad_mask_video_url": cloud.upload(msk),
                "prompt": scene,
                "negative_prompt": VOID_NEG,
                "num_frames": nf,
                "enable_pass2_refinement": pass2,
                "seed": env_int("SEED", 42),
            }
            res = cloud.run(VOID, args, each, what)
            got = read_exact(
                cloud.fetch(file_url(res, "video"), tmp / f"void{i}.mp4"), w, h
            )
            if not len(got):
                sys.exit("fal.ai VOID sent back a video with no frames")
            for j in range(n):
                t = s + j
                if not masks[t].any():
                    continue
                g = got[min(len(got) - 1, round(j * len(got) / nf))]
                a = soft(masks[t])
                frames[t] = (
                    (a * g + (1 - a) * frames[t]).round().clip(0, 255).astype(np.uint8)
                )
    log.append(
        f"  drawn by fal.ai VOID ({len(pieces)} request(s), pass 2: {pass2}), scene: {scene}"
    )


# ---------------------------------------------------------------- output


def check_sheet(before, after, masks, dest):
    from PIL import Image

    when = np.flatnonzero(masks.any(axis=(1, 2)))
    pick = [when[int(len(when) * q)] for q in (0.15, 0.5, 0.85)] if len(when) else [0]
    rows = []
    for t in pick:
        a, b = Image.fromarray(before[t]), Image.fromarray(after[t])
        s = 480 / a.height
        size = (round(a.width * s), 480)
        row = Image.new("RGB", (size[0] * 2 + 8, 480), (255, 255, 255))
        row.paste(a.resize(size), (0, 0))
        row.paste(b.resize(size), (size[0] + 8, 0))
        rows.append(row)
    sheet = Image.new("RGB", (rows[0].width, 488 * len(rows) - 8), (255, 255, 255))
    for i, r in enumerate(rows):
        sheet.paste(r, (0, 488 * i))
    sheet.save(dest, quality=90)


def erase_video(f, out, words, box, grow_pct, threshold, scene, log):
    with tempfile.TemporaryDirectory() as tmp:
        return _erase(
            f, pathlib.Path(out), words, box, grow_pct, threshold, scene, log, tmp
        )


def _erase(f, out, words, box, grow_pct, threshold, scene, log, tmp):
    import cv2

    info = video_info(f)
    if info is None or not info["fps"]:
        note(f"{f.name}: no picture or frame rate; skipped")
        log.append(f"{f.name}: no picture or frame rate; skipped")
        return False
    w, h, fps = info["w"] - info["w"] % 2, info["h"] - info["h"] % 2, info["fps"]
    if info["duration"] > MAX_SECONDS or info["frames"] * w * h * 3 > MAX_BYTES:
        sys.exit(
            f"{f.name}: {info['duration']:.0f}s of {w}x{h} is too long to work on at once"
            f" (up to {MAX_SECONDS}s, about 60 s of 1080p): cut out the part that needs it"
        )
    t_all = time.time()
    frames = np.stack(list(read_frames(f, w, h)))
    note(f"{f.name}: {w}x{h}, {len(frames)} frames at {float(fps):.3g} fps")
    masks, how = make_masks(f, frames, fps, words, box, grow_pct, threshold)
    if masks is None or not masks.any():
        why = how if masks is None else "the mask is empty"
        note(f"  {why}; skipped")
        log.append(f"{f.name}: {why}")
        return False
    share = masks.mean()
    note(f"  mask: {how}, {share:.1%} of the video")
    log.append(f"{f.name}: {how}, {share:.1%} of the video")
    before = frames.copy()
    if os.environ.get("CLOUD", "0") == "1":
        draw_cloud(frames, masks, fps, scene, tmp, log)
    else:
        still = os.environ.get("STATIC", "").strip()
        still = camera_still(frames, masks) if still not in ("0", "1") else still == "1"
        if still:
            holes = from_other_frames(frames, masks)
            seen = 1 - holes.sum() / max(masks.sum(), 1)
            note(
                f"  camera still: {seen:.0%} of the hidden part taken from other frames"
            )
            log.append(
                f"  camera still: {seen:.0%} of the hidden part taken from other frames"
            )
        else:
            holes = masks.copy()
            note("  camera moves: the whole part is drawn")
            log.append("  camera moves: the whole part is drawn")
        if holes.any():
            if os.environ.get("FAST", "0") == "1":
                draw_lama(frames, holes, log)
            else:
                draw_vace(frames, holes, scene, log)
    dest = out / f"{f.stem}_erase.mp4"
    p = writer(f, dest, w, h, fps, "rgb24", h264())
    for fr in frames:
        p.stdin.write(fr.tobytes())
    p.stdin.close()
    if p.wait():
        sys.exit(f"ffmpeg could not write {dest.name}")
    s = min(1.0, 960 / max(w, h))
    pw, ph = round(w * s / 2) * 2, round(h * s / 2) * 2

    def red(t):
        pic = cv2.resize(before[t], (pw, ph), interpolation=cv2.INTER_AREA).astype(
            np.float32
        )
        m = cv2.resize(
            masks[t].astype(np.uint8), (pw, ph), interpolation=cv2.INTER_NEAREST
        )[..., None]
        return (pic * (1 - 0.55 * m) + np.array([255, 40, 40]) * 0.55 * m).astype(
            np.uint8
        )

    encode_frames(
        (red(t) for t in range(len(frames))),
        out / f"{f.stem}_mask.mp4",
        fps,
        pw,
        ph,
        crf="23",
    )
    check_sheet(before, frames, masks, out / f"{f.stem}_check.jpg")
    log.append(f"  -> {dest.name}")
    note(f"  {dest.name} in {(time.time() - t_all) / 60:.1f} min")
    return True
