"""prod-ai multicam: a talk filmed with several cameras, cut into one video that
shows whoever is talking.

  prod-ai multicam <project> <out>

Put every camera's video in the project (cam1.mp4, cam2.mp4, wide.mp4 ...) and
the sound if it was recorded apart (a mixer or recorder file). The cameras need
not start together: each is lined up to the sound by matching what it heard,
to within a few milliseconds.

Who is talking, at every moment:
  - from each person's own microphone, when every close camera has a sound file
    of the same name (cam1.wav for cam1.mp4): the mic with speech in it, both
    when two talk at once
  - otherwise from the picture: Light-ASD (MIT) watches each face's mouth
    together with the sound and says whether that face is the one talking
The edit shows the close camera of the person talking and holds each shot at
least MIN seconds. With a wide camera it also goes wide when two people talk
over each other or nobody talks for a while, and for WIDEFOR seconds after
WIDEAFTER seconds on one person. Without one it stays on the last person.

The wide camera: WIDE=<name>, else a file with "wide" in its name, else the
camera that sees two or more faces most of the time.
The sound of the result: SOUND=<name>, else a file named mix, master, main,
sound, audio or recorder, else the mics added together, else the wide camera's
sound, else the first camera's.

Output: <project>_multicam.mp4 (the cameras' pictures, the one sound),
cuts.txt (each shot's start and camera; change it and push it back into the
project as cuts.txt, and the next run uses it instead of choosing),
multicam.jpg (a timeline of who talked and which camera was shown) and
multicam.txt (how each camera was lined up, how long each was shown, warnings).

Settings (prod ai multicam <project> KEY=VALUE):
  MIN=2          shortest shot, seconds
  WIDEAFTER=30   after this long on one person, the wide shot (0 = never)
  WIDEFOR=4      how long that wide shot lasts, seconds
  WIDE=<name>    the wide camera (WIDE=none: there is none)
  SOUND=<name>   the file whose sound the result uses
  LUFS=-14       loudness of the result (off = as recorded)
"""

import os
import pathlib
import subprocess
import sys
import tempfile
import time

import numpy as np

from prod_ai import AUDIO, MODELS, VIDEO, env_lufs, fetch_model, measure, nvenc_ok
from prod_ai import video_info
from prod_gen import env_float

SR = 16000  # sound rate for lining up and for Light-ASD
HOP = 160  # 10 ms: the step of the sound pattern used to line up
FPS = 25  # faces and talking are judged 25 times a second (Light-ASD's rate)
CHUNK = 30  # seconds of a camera looked at in one go
LOOK = 5  # faces are looked for every 5th frame and followed in between
SOUND_NAMES = ("mix", "master", "main", "sound", "audio", "recorder")
LASD_REV = "ed38c232de5efe0261dbd68627c0ade7cdfe14eb"
LASD_URL = f"https://raw.githubusercontent.com/Junhua-Liao/Light-ASD/{LASD_REV}/"
LASD_FILES = {
    "model/Model.py": "6094bfaab7d5a701e1580ee6ec89c7cfea2baacf62b3ceafff5558f31dd3fc8d",
    "model/Encoder.py": "c4a85b8aa5eaab428f79836c5d9511a01ac45bfeb6dccc75e06c1e9eff25520c",
    "model/Classifier.py": "21fdebc3c08ee3a386111719035f06461b29548b9b900eff3e17e4083f4377f8",
    "weight/finetuning_TalkSet.model": "efc375833887eefa9d209dc92810e18519b04c3c73ea35a549f2a7f40b7d94d5",
}
LICENCE = (
    "Who is talking: Light-ASD (Junhua Liao, MIT) on faces found by YuNet "
    "(OpenCV, MIT). Free to use in paid work."
)


from prod_timeline import safely  # noqa: E402


def run(cmd, **kw):
    return subprocess.run(cmd, check=True, **kw)


def pcm(path):
    """Mono sound at SR as float32 (empty when the file has none)."""
    out = subprocess.run(
        ["ffmpeg", "-hide_banner", "-loglevel", "error", "-nostdin", "-i", str(path),
         "-vn", "-ac", "1", "-ar", str(SR), "-f", "f32le", "-"],
        capture_output=True, check=False,
    ).stdout  # fmt: skip
    return np.frombuffer(out, dtype=np.float32).copy()


def mmss(t):
    t = max(0.0, t)
    return f"{int(t // 3600)}:{int(t // 60 % 60):02}:{t % 60:05.2f}"


def read_time(text):
    parts = text.split(":")
    try:
        return sum(float(p) * 60**i for i, p in enumerate(reversed(parts)))
    except ValueError:
        return None


# ---------------------------------------------------------------- the files


def files(src):
    src = pathlib.Path(src)
    every = sorted(p for p in src.iterdir() if p.is_file() and p.name[0] not in "._")
    cams = [p for p in every if p.suffix.lower() in VIDEO]
    sounds = [p for p in every if p.suffix.lower() in AUDIO]
    cams = [p for p in cams if not p.stem.endswith("_multicam")]
    if len(cams) < 2:
        sys.exit(
            f"multicam needs two or more camera videos in {src.name}; found {len(cams)}"
        )
    stems = {p.stem.lower(): p for p in cams}
    mics = {stems[p.stem.lower()]: p for p in sounds if p.stem.lower() in stems}
    wide_name = os.environ.get("WIDE", "").strip()
    sound_name = os.environ.get("SOUND", "").strip()
    sound = None
    if sound_name:
        sound = next((p for p in every if sound_name in (p.name, p.stem)), None)
        if sound is None:
            sys.exit(f"SOUND={sound_name}: no such file in {src.name}")
    else:
        sound = next((p for p in sounds if p.stem.lower() in SOUND_NAMES), None)
    cuts = src / "cuts.txt"
    return cams, mics, sound, wide_name, cuts if cuts.is_file() else None


# ---------------------------------------------------------------- lining up


def pattern(x):
    """The rise and fall of loudness every 10 ms, slow changes taken out."""
    n = len(x) // HOP
    e = np.log(np.mean(x[: n * HOP].reshape(n, HOP) ** 2, axis=1) + 1e-9)
    e -= np.convolve(e, np.ones(50) / 50, mode="same")
    return (e - e.mean()) / (e.std() + 1e-9)


def correlate(a, b):
    """c[l] = sum a[n + l] * b[n] for every lag l, by FFT."""
    size = 1 << (len(a) + len(b)).bit_length()
    c = np.fft.irfft(np.fft.rfft(a, size) * np.conj(np.fft.rfft(b, size)), size)
    lags = np.r_[np.arange(len(a)), np.arange(-len(b) + 1, 0)]
    return lags, np.r_[c[: len(a)], c[size - len(b) + 1 :]]


def fine(ref, x, coarse, at, width=20 * SR, slack=SR // 20):
    """Exact offset in samples near `coarse`, from `width` of x starting at `at`
    (GCC-PHAT: matches the shape of the sound, not its colour)."""
    seg = x[at : at + width]
    lo = at + coarse - slack
    if lo < 0 or lo + len(seg) + 2 * slack > len(ref) or len(seg) < SR:
        return None
    r = ref[lo : lo + len(seg) + 2 * slack]
    size = 1 << (len(r) + len(seg)).bit_length()
    cross = np.fft.rfft(r, size) * np.conj(np.fft.rfft(seg, size))
    c = np.fft.irfft(cross / (np.abs(cross) + 1e-12), size)[: 2 * slack + 1]
    return coarse - slack + int(np.argmax(c))


def line_up(ref, x, name):
    """Where x starts on the ref timeline, in seconds, with a note on how sure."""
    if len(x) < 2 * SR:
        sys.exit(f"{name}: no sound to line it up with (it needs the room sound)")
    lags, c = correlate(pattern(ref), pattern(x))
    best = int(np.argmax(c))
    lag = int(lags[best])
    away = np.abs(lags - lag) > 100  # a second away from the best
    sure = float(c[best] / (np.max(c[away]) + 1e-9)) if away.any() else 9.0
    if sure < 1.3:
        sys.exit(
            f"{name}: could not line it up with the sound (best match only "
            f"{sure:.2f}x the next); was it recorded at the same time?"
        )
    coarse = lag * HOP
    # exact offset in two places: start of the shared part and its end
    start = max(0, -coarse)
    end = min(len(x), len(ref) - coarse)
    span = end - start
    width = min(20 * SR, span // 3)
    first = fine(ref, x, coarse, start + span // 10, width)
    last = fine(ref, x, coarse, start + span - span // 10 - width, width)
    found = [v for v in (first, last) if v is not None] or [coarse]
    drift = (found[-1] - found[0]) / SR if len(found) == 2 else 0.0
    return float(np.mean(found)) / SR, sure, drift


# ---------------------------------------------------------------- who talks


def light_asd():
    import torch

    root = MODELS / "light-asd"
    for rel, sha in LASD_FILES.items():
        fetch_model(root / rel, LASD_URL + rel, sha)
    sys.path.insert(0, str(root))
    from model.Model import ASD_Model  # noqa: E402  (Light-ASD's own code, pinned)

    dev = "cuda" if torch.cuda.is_available() else "cpu"
    # weights_only=True: tensors only, no code from the pickle; the file is also
    # pinned by SHA-256 in LASD_FILES before it gets here.
    # nosemgrep: trailofbits.python.pickles-in-pytorch.pickles-in-pytorch
    state = torch.load(
        root / "weight/finetuning_TalkSet.model", map_location="cpu", weights_only=True
    )
    net = ASD_Model()
    net.load_state_dict({k[6:]: v for k, v in state.items() if k.startswith("model.")})
    head = torch.nn.Linear(128, 2)
    head.load_state_dict(
        {k[10:]: v for k, v in state.items() if k.startswith("lossAV.FC.")}
    )
    return net.to(dev).eval(), head.to(dev).eval(), dev


def asd_scores(model, faces, sound):
    """Light-ASD's talking score for each frame of one face (above 0: talking),
    averaged over several window lengths as its authors do."""
    import python_speech_features
    import torch

    net, head, dev = model
    mfcc = python_speech_features.mfcc(
        sound * 32768.0, SR, numcep=13, winlen=0.025, winstep=0.010
    )
    length = min((len(mfcc) - len(mfcc) % 4) / 100, len(faces) / FPS)
    na, nv = round(length * 100), round(length * FPS)
    if nv < FPS:
        return np.full(len(faces), np.nan)
    a, v = mfcc[:na], faces[:nv]
    runs = []
    with torch.no_grad():
        for dur in (1, 1, 1, 2, 2, 2, 3, 3, 4, 5, 6):
            out = []
            for i in range(int(np.ceil(length / dur))):
                ia = torch.tensor(
                    a[i * dur * 100 : (i + 1) * dur * 100], dtype=torch.float32
                )
                iv = torch.tensor(
                    v[i * dur * FPS : (i + 1) * dur * FPS], dtype=torch.float32
                )
                if len(iv) == 0 or len(ia) < 4:
                    continue
                ea = net.forward_audio_frontend(ia[None].to(dev))
                ev = net.forward_visual_frontend(iv[None].to(dev))
                n = min(ea.shape[1], ev.shape[1])
                x = net.forward_audio_visual_backend(ea[:, :n], ev[:, :n])
                out.extend(head(x)[:, 1].float().cpu().numpy().tolist())
            runs.append(out[:nv] + [np.nan] * (nv - len(out[:nv])))
    score = np.nanmean(np.array(runs, dtype=np.float64), axis=0)
    return np.r_[score, np.full(len(faces) - nv, np.nan)]


def read_frames(cam, t0, dur, w):
    h = int(round(w * cam["h"] / cam["w"] / 2) * 2)
    raw = subprocess.run(
        ["ffmpeg", "-hide_banner", "-loglevel", "error", "-nostdin",
         "-ss", f"{t0:.3f}", "-t", f"{dur:.3f}", "-i", str(cam["path"]),
         "-map", "0:v:0", "-vf", f"fps={FPS},scale={w}:{h},format=gray",
         "-f", "rawvideo", "-"],
        capture_output=True, check=True,
    ).stdout  # fmt: skip
    return np.frombuffer(raw, np.uint8).reshape(-1, h, w)


def tracks(det, frames):
    """Faces found every LOOK frames, joined into tracks: one per person, each
    a list of (frame, centre x, centre y, half size)."""
    import cv2

    open_, done = [], []
    for i in range(0, len(frames), LOOK):
        _, found = det.detect(cv2.cvtColor(frames[i], cv2.COLOR_GRAY2BGR))
        boxes = []
        for r in found if found is not None else []:
            x, y, bw, bh = (float(v) for v in r[:4])
            if max(bw, bh) >= 24:
                boxes.append((x + bw / 2, y + bh / 2, max(bw, bh) / 2))
        for tr in open_[:]:
            if i - tr[-1][0] > FPS:  # not seen for a second: that track ends
                open_.remove(tr)
                done.append(tr)
        for cx, cy, s in sorted(boxes, key=lambda b: -b[2]):
            near = [
                tr for tr in open_
                if tr[-1][0] < i and np.hypot(cx - tr[-1][1], cy - tr[-1][2]) < tr[-1][3]
            ]  # fmt: skip
            if near:
                min(
                    near, key=lambda tr: np.hypot(cx - tr[-1][1], cy - tr[-1][2])
                ).append((i, cx, cy, s))
            else:
                open_.append([(i, cx, cy, s)])
    return [tr for tr in done + open_ if tr[-1][0] - tr[0][0] >= FPS]


def face_crops(frames, tr):
    """Light-ASD's view of one face: 112x112 grey, the face with room around the
    mouth, smoothed the way its authors crop."""
    import cv2
    from scipy.signal import medfilt

    at = [p[0] for p in tr]
    idx = np.arange(at[0], min(at[-1] + LOOK, len(frames)))
    cx, cy, s = (np.interp(idx, at, [p[k] for p in tr]) for k in (1, 2, 3))
    cx, cy, s = (medfilt(v, 13) if len(v) >= 13 else v for v in (cx, cy, s))
    out = np.empty((len(idx), 112, 112), np.uint8)
    for j, f in enumerate(idx):
        bs = s[j]
        pad = int(bs * 1.8)
        img = np.pad(frames[f], pad, mode="constant", constant_values=110)
        my, mx = cy[j] + pad, cx[j] + pad
        face = img[
            int(my - bs) : int(my + bs * 1.8), int(mx - bs * 1.4) : int(mx + bs * 1.4)
        ]
        face = cv2.resize(face, (224, 224))
        out[j] = face[56:168, 56:168]
    return idx, out


def talking_in_camera(cam, model, det_for):
    """For each 1/25 s of the camera: the main face's talking score (the biggest
    face), the best score of any face, and how many faces it sees."""
    n = int(cam["duration"] * FPS)
    main, best, count = np.full(n, np.nan), np.full(n, np.nan), np.zeros(n)
    t0 = 0.0
    while t0 < cam["duration"] - 0.5:
        frames = read_frames(cam, t0, CHUNK, cam["look_w"])
        det = det_for(frames.shape[1:])
        base = round(t0 * FPS)
        sizes = {}
        for k, tr in enumerate(tracks(det, frames)):
            idx, crops = face_crops(frames, tr)
            a0, a1 = t0 + idx[0] / FPS, t0 + (idx[-1] + 1) / FPS
            snd = cam["sound"][int(a0 * SR) : int(a1 * SR)]
            sc = asd_scores(model, crops, snd)
            g = base + idx
            keep = g < n
            g, sc = g[keep], sc[keep]
            count[g] += 1
            best[g] = np.fmax(best[g], sc)
            size = float(np.mean([p[3] for p in tr]))
            for gi, v in zip(g, sc):
                if size > sizes.get(gi, 0):
                    sizes[gi] = size
                    main[gi] = v
        t0 += CHUNK
        print(
            f"  {cam['name']}: {mmss(min(t0, cam['duration']))} looked at", flush=True
        )
    return main, best, count


def talking_on_mics(mics, offsets, total):
    """Talking from each person's own mic: level every 1/25 s, against its own
    quiet level and the other mics (their voices leak into each other)."""
    from scipy.ndimage import maximum_filter1d

    level = {}
    for cam, snd in mics.items():
        step = SR // FPS
        n = len(snd) // step
        db = 10 * np.log10(
            np.mean(snd[: n * step].reshape(n, step) ** 2, axis=1) + 1e-12
        )
        db = np.convolve(db, np.ones(5) / 5, mode="same")
        tl = np.full(total, -120.0)
        start = round(offsets[cam] * FPS)
        a, b = max(0, start), min(total, start + n)
        if b > a:
            tl[a:b] = db[a - start : b - start]
        level[cam] = tl
    rel, floor = {}, {}
    for cam, db in level.items():  # 0 = this person's usual speaking level
        live = db[db > -119]
        floor[cam] = np.percentile(live, 10) if len(live) else -60.0
        rel[cam] = db - (np.percentile(live, 90) if len(live) else -20.0)
    out = {}
    for cam, db in level.items():
        others = np.max([v for c, v in rel.items() if c is not cam], axis=0)
        talking = (db > floor[cam] + 12) & (rel[cam] > -10) & (rel[cam] > others - 12)
        talking = maximum_filter1d(talking, 13)  # held over the gaps between words
        out[cam] = np.where(talking, 2.0, -2.0)
    return out


# ---------------------------------------------------------------- the edit


def choose(score, avail, closeups, wide):
    """The camera for every 1/25 s: dynamic programming over costs, so a cut
    needs about half a second of clear reason."""
    cams = closeups + ([wide] if wide else [])
    total = len(avail[cams[0]])
    smooth = {
        c: np.convolve(np.nan_to_num(score[c], nan=-3.0), np.ones(13) / 13, "same")
        for c in closeups
    }
    talk = {}
    for c in closeups:  # talking: above 0, and not far below whoever talks most
        others = [smooth[o] for o in closeups if o is not c]
        top = np.max(others, axis=0) if others else np.full(total, -9.0)
        talk[c] = (smooth[c] > 0) & (smooth[c] > top - 2.0)
    n_talk = np.sum([talk[c] for c in closeups], axis=0)
    hush = np.zeros(total, bool)  # from a second into any silence of 3 s or more
    k = 0
    while k < total:
        if n_talk[k] == 0:
            e = k
            while e < total and n_talk[e] == 0:
                e += 1
            if e - k >= 3 * FPS:
                hush[k + FPS : e] = True
            k = e
        else:
            k += 1
    cost = np.empty((len(cams), total))
    for i, c in enumerate(cams):
        if c is wide:
            cost[i] = np.select([hush, n_talk >= 2, n_talk == 1], [0.0, 0.0, 0.8], 0.35)
        else:  # two talking at once for over ~1.3 s is worth the wide shot
            cost[i] = np.select(
                [talk[c] & (n_talk == 1), talk[c], hush, n_talk == 0],
                [0.0, 0.9, 0.6, 0.3],
                1.0,
            )
        cost[i][~avail[c]] = 1e6
    switch = 15.0
    acc = cost[:, 0].copy()
    back = np.zeros((len(cams), total), np.int32)
    for k in range(1, total):
        stay = acc
        jump = acc.min() + switch
        frm = np.where(stay <= jump, np.arange(len(cams)), int(acc.argmin()))
        acc = np.minimum(stay, jump) + cost[:, k]
        back[:, k] = frm
    path = np.empty(total, np.int32)
    path[-1] = int(acc.argmin())
    for k in range(total - 1, 0, -1):
        path[k - 1] = back[path[k], k]
    pick = [cams[i] for i in path]
    sums = {
        c: np.r_[0.0, np.cumsum(np.minimum(cost[i], 50.0))] for i, c in enumerate(cams)
    }
    return pick, n_talk, sums


def to_shots(pick):
    shots, start = [], 0
    for k in range(1, len(pick) + 1):
        if k == len(pick) or pick[k] is not pick[start]:
            shots.append([start, k, pick[start]])
            start = k
    return shots


def polish(pick, n_talk, avail, wide, s, sums=None):
    """The wide shot after a long time on one person; then no shot shorter than
    MIN, each fixed the least wrong way."""
    pick = list(pick)
    if wide and s["wideafter"] > 0:  # (silences already go wide in choose)
        for a, b, c in to_shots(pick):
            if c is wide:
                continue
            k = a + int(s["wideafter"] * FPS)
            while k + int(s["widefor"] * FPS) < b - int(s["min"] * FPS):
                end = k + int(s["widefor"] * FPS)
                if avail[wide][k:end].all():
                    pick[k:end] = [wide] * (end - k)
                k = end + int(s["wideafter"] * FPS)
    shots = to_shots(pick)
    short = int(s["min"] * FPS)

    def wrong(c, a, b):  # how wrong showing c from a to b is (talking scores)
        if not avail[c][a:b].all():
            return 1e9
        return sums[c][b] - sums[c][a] if sums and c in sums else 0.0

    for _ in range(10 * len(shots) + 10):
        short_ones = [j for j in range(len(shots)) if shots[j][1] - shots[j][0] < short]
        if len(shots) < 2 or not short_ones:
            break
        i = min(short_ones, key=lambda j: shots[j][1] - shots[j][0])
        a, b, c = shots[i]
        prev = shots[i - 1] if i > 0 else None
        nxt = shots[i + 1] if i + 1 < len(shots) else None
        options = []  # (how wrong, new shots for prev..next)
        if prev:  # give it to the shot before
            options.append((wrong(prev[2], a, b) - wrong(c, a, b), "prev"))
        if nxt:  # give it to the shot after
            options.append((wrong(nxt[2], a, b) - wrong(c, a, b), "next"))
        if nxt and (nxt[1] - (a + short) >= short or i + 1 == len(shots) - 1):
            e = min(a + short, nxt[1])  # stretch it later, into the next shot
            options.append((wrong(c, b, e) - wrong(nxt[2], b, e), "later"))
        if prev and ((a - short + (b - a)) - prev[0] >= short or i == 1):
            st = max(b - short, prev[0])  # stretch it earlier, into the shot before
            options.append((wrong(c, st, a) - wrong(prev[2], st, a), "earlier"))
        if not options:
            break
        _, how = min(options, key=lambda o: o[0])
        if how == "prev":
            prev[1] = b
            shots.pop(i)
        elif how == "next":
            nxt[0] = a
            shots.pop(i)
        elif how == "later":
            shots[i][1] = nxt[0] = min(a + short, nxt[1])
        else:
            shots[i][0] = prev[1] = max(b - short, prev[0])
        shots = [sh for sh in shots if sh[1] > sh[0]]
        merged = [shots[0]]
        for sh in shots[1:]:
            if sh[2] is merged[-1][2]:
                merged[-1][1] = sh[1]
            else:
                merged.append(sh)
        shots = merged
    return shots


def read_cuts(path, by_name, total):
    shots = []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.split("#")[0].strip()
        if not line:
            continue
        parts = line.split()
        t = read_time(parts[0]) if len(parts) >= 2 else None
        cam = by_name.get(parts[1].lower()) if len(parts) >= 2 else None
        if t is None or cam is None:
            sys.exit(
                f"cuts.txt: cannot read '{line}' (time and camera: 0:01:23.40 cam1)"
            )
        shots.append([int(t * FPS + 0.5), None, cam])
    if not shots:
        sys.exit("cuts.txt has no shots")
    shots.sort(key=lambda sh: sh[0])
    shots[0][0] = 0
    for i, sh in enumerate(shots):
        sh[1] = shots[i + 1][0] if i + 1 < len(shots) else total
    return [sh for sh in shots if sh[1] > sh[0]]


# ---------------------------------------------------------------- the video


def render(shots, cams_info, sound, offsets, size, fps, total_s, dest, lufs, tmp):
    from prod_assemble import venc

    w, h = size
    nv = nvenc_ok()
    parts = []
    done = 0
    for i, (a, b, cam) in enumerate(shots):
        f0 = round(a / FPS * fps)
        f1 = round(b / FPS * fps)
        if f1 <= f0:
            continue
        local = float(f0 / fps) - offsets[cam]
        seek = max(0.0, local - 1.0)  # a second early, then the nearest frame by trim:
        half = 0.5 / float(cams_info[cam]["fps"])  # a seek right on a frame can skip it
        part = pathlib.Path(tmp, f"{i:05}.mp4")
        run(
            ["ffmpeg", "-hide_banner", "-loglevel", "error", "-nostdin", "-y",
             "-ss", f"{seek:.4f}", "-i", str(cams_info[cam]["path"]),
             "-map", "0:v:0", "-an", "-vf",
             (f"trim=start={max(0.0, local - seek - half):.4f},setpts=PTS-STARTPTS,"
             f"tpad=start_duration={max(0.0, -local):.4f}:stop_mode=add:"
             f"stop_duration={(f1 - f0) / float(fps) + 1:.3f}:color=black,"
             f"fps={fps},scale={w}:{h}:force_original_aspect_ratio=decrease,"
             f"pad={w}:{h}:(ow-iw)/2:(oh-ih)/2:black,setsar=1,format=yuv420p"),
             "-frames:v", str(f1 - f0), *venc(nv, final=True), str(part)]
        )  # fmt: skip
        parts.append(part)
        done += 1
        if done % 25 == 0:
            print(f"  {done}/{len(shots)} shots made", flush=True)
    lst = pathlib.Path(tmp, "parts.txt")
    lst.write_text("".join(f"file '{p}'\n" for p in parts))
    chain = "anull"
    note = "sound as recorded"
    if lufs is not None:
        level = measure(sound["path"], sound["pre"])
        if level is not None:
            chain = f"volume={lufs - level:.2f}dB,aresample=192000,alimiter=limit=0.871:level=false,aresample=48000"
            note = f"sound {level:.0f} -> {lufs:.0f} LUFS"
    pre = sound["pre"] + "," if sound["pre"] else ""
    run(
        ["ffmpeg", "-hide_banner", "-loglevel", "error", "-nostdin", "-y",
         "-f", "concat", "-safe", "0", "-i", str(lst), *sound["input"],
         "-map", "0:v:0", "-map", "1:a:0", "-c:v", "copy",
         "-af", f"{pre}{chain}", "-ar", "48000", "-ac", "2", "-c:a", "aac", "-b:a", "192k",
         "-t", f"{total_s:.3f}", "-movflags", "+faststart", str(dest)]
    )  # fmt: skip
    return note


def multicam_timeline(proj, shots, cams, sound, offsets, size, fps, total_s, out):
    """The cut as an editable timeline: each shot from its camera on V1 (picture
    only, lined up as in the video), the sound on A1 under all of it."""
    from fractions import Fraction

    from prod_timeline import Timeline

    tl = Timeline(f"{proj}_multicam", fps, size[0], size[1], out)
    for a, b, cam in shots:
        lag = Fraction(offsets[cam]).limit_denominator(48000)
        # the cut on the output's frame first, as the MP4 does, then the
        # camera's in-point from it; length from the rounded ends, so shots
        # butt with no gap or overlap
        f0, f1 = tl.frames(Fraction(a, FPS)), tl.frames(Fraction(b, FPS))
        t0 = Fraction(f0) / tl.fps
        tl.clip(cams[cam]["path"], t0 - lag, (f1 - f0) / tl.fps, at=t0, kind="video")
    tl.clip(sound["path"], 0, total_s, at=0, track="A1", kind="audio",
            made=sound["path"].name == ".mix.wav")  # fmt: skip
    return tl.write()


def timeline_image(dest, names, score, shots, total, wide):
    import cv2

    width, row = 1600, 26
    rows = len(names) + 1
    img = np.full((rows * row + 40, width + 120, 3), 255, np.uint8)
    colours = [(66, 133, 244), (52, 168, 83), (251, 188, 5), (234, 67, 53),
               (155, 81, 224), (0, 172, 193)]  # fmt: skip
    col = {c: colours[i % len(colours)][::-1] for i, c in enumerate(names)}
    x = lambda k: 120 + int(k / max(1, total) * width)  # noqa: E731
    for i, c in enumerate(names):
        y = i * row + 4
        cv2.putText(
            img, names[c][:12], (4, y + 17), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 0, 0), 1
        )
        if c in score:
            on = np.nan_to_num(score[c], nan=-3) > 0
            for k in np.flatnonzero(on[:: max(1, total // width)]) * max(
                1, total // width
            ):
                cv2.line(img, (x(k), y + 4), (x(k), y + row - 6), col[c], 1)
    y = len(names) * row + 4
    cv2.putText(img, "shown", (4, y + 17), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 0, 0), 1)
    for a, b, c in shots:
        cv2.rectangle(
            img, (x(a), y + 2), (max(x(a) + 1, x(b) - 1), y + row - 2), col[c], -1
        )
    step = 60 * FPS if total > 4 * 60 * FPS else 10 * FPS
    for k in range(0, total, step):
        cv2.line(img, (x(k), rows * row + 4), (x(k), rows * row + 12), (0, 0, 0), 1)
        cv2.putText(img, mmss(k / FPS)[:-3], (x(k) - 20, rows * row + 30),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.4, (0, 0, 0), 1)  # fmt: skip
    cv2.imwrite(str(dest), img, [cv2.IMWRITE_JPEG_QUALITY, 90])


# ---------------------------------------------------------------- the tool


def settings():
    s = {
        "min": env_float("MIN", 2.0, 0.5, 30),
        "wideafter": env_float("WIDEAFTER", 30.0, 0, 600),
        "widefor": env_float("WIDEFOR", 4.0, 1, 30),
    }
    s["lufs"] = env_lufs()
    return s


def multicam(src, out):
    os.environ.setdefault("OPENCV_LOG_LEVEL", "ERROR")
    t_start = time.time()
    s = settings()
    paths, mics, sound_file, wide_name, cuts_file = files(src)
    proj = pathlib.Path(src).name
    cams = {}
    for p in paths:
        info = video_info(p)
        if info is None or not info["fps"]:
            sys.exit(f"{p.name}: no picture in it")
        cams[p] = {**info, "path": p, "name": p.stem, "sound": pcm(p)}
        cams[p]["look_w"] = min(960, info["w"])
    print(f"{len(cams)} cameras: " + ", ".join(
        f"{c['name']} ({c['w']}x{c['h']}, {mmss(c['duration'])})" for c in cams.values()),
        flush=True)  # fmt: skip

    # the sound of the result, and the timeline it sets
    mic_pcm = {cam: pcm(f) for cam, f in mics.items()}
    if sound_file is not None:
        ref = pcm(sound_file)
        sound = {"path": sound_file, "input": ["-i", str(sound_file)], "pre": ""}
        ref_note = f"sound: {sound_file.name}"
    elif mic_pcm and len(mic_pcm) >= 2:
        n = max(len(v) for v in mic_pcm.values())
        ref = np.zeros(n, np.float32)
        for v in mic_pcm.values():  # recorded together, so simply added
            ref[: len(v)] += v
        sound = {"path": None, "input": None, "pre": "", "mix": list(mics.values())}
        ref_note = (
            "sound: the mics added together ("
            + ", ".join(f.name for f in mics.values())
            + ")"
        )
    else:
        ref = None
        sound = None
        ref_note = ""

    # which camera is wide
    wide = None
    if wide_name.lower() == "none":
        wide = None
    elif wide_name:
        wide = next((c for c in cams if wide_name in (c.name, c.stem)), None)
        if wide is None:
            sys.exit(f"WIDE={wide_name}: no such camera")
    else:
        wide = next((c for c in cams if "wide" in c.stem.lower()), None)

    without = [c for c in cams if c not in mics]
    if wide is None and not wide_name and len(mics) >= 2 and len(without) == 1:
        wide = without[0]  # every person has a mic and camera; the other camera is wide
    if ref is None:  # no sound file and no mics: a camera's own sound
        base = wide or max(cams, key=lambda c: cams[c]["duration"])
        if not len(cams[base]["sound"]):
            base = next((c for c in cams if len(cams[c]["sound"])), None)
            if base is None:
                sys.exit("no camera has sound and there is no sound file")
        ref = cams[base]["sound"]
        sound = {"path": base, "input": ["-i", str(base)], "pre": ""}
        ref_note = f"sound: {base.name}'s own"
    if sound.get("mix"):
        mix_wav = pathlib.Path(out, ".mix.wav")
        ins = []
        for f in sound["mix"]:
            ins += ["-i", str(f)]
        run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-nostdin", "-y", *ins,
             "-filter_complex", f"amix=inputs={len(sound['mix'])}:normalize=0",
             "-c:a", "pcm_f32le", str(mix_wav)])  # fmt: skip
        sound = {"path": mix_wav, "input": ["-i", str(mix_wav)], "pre": ""}
    total_s = len(ref) / SR
    total = int(total_s * FPS)
    print(ref_note + f", {mmss(total_s)}", flush=True)

    # line every camera (and mic) up to that sound
    offsets, notes, warn = {}, [], []
    for c, info in cams.items():
        if sound["path"] == c:
            offsets[c], sure, drift = 0.0, 9.0, 0.0
        else:
            offsets[c], sure, drift = line_up(ref, info["sound"], c.name)
        notes.append(f"{c.name}: starts at {offsets[c]:+.3f} s on the sound "
                     f"(match {sure:.1f}x the next best)")  # fmt: skip
        if abs(drift) > 1 / float(info["fps"]):
            warn.append(
                f"{c.name} drifts {drift * 1000:+.0f} ms against the sound over the "
                "recording (its clock runs at another speed): the picture may be "
                "a frame or more off the sound towards the end"
            )
        print("  " + notes[-1], flush=True)
    mic_off = {}
    for cam, snd in mic_pcm.items():
        if sound["path"] is not None and sound["path"].name == ".mix.wav":
            mic_off[cam] = 0.0
        else:
            mic_off[cam], _, _ = line_up(ref, snd, mics[cam].name)

    # each camera's place on the timeline
    avail = {}
    for c, info in cams.items():
        k = np.arange(total) / FPS - offsets[c]
        avail[c] = (k >= 0) & (k < info["duration"] - 0.1)

    # who is talking
    closeups = [c for c in cams if c is not wide]
    score = {}
    if cuts_file is None:
        if len(mic_pcm) >= 1 and all(c in mic_pcm for c in closeups):
            mode = "from each person's mic"
            score = talking_on_mics(mic_pcm, mic_off, total)
        else:
            mode = "from the faces (Light-ASD)"
            from prod_reframe import YUNET_SHA256, YUNET_URL

            import cv2

            yunet = fetch_model(
                MODELS / "yunet" / "face_detection_yunet_2023mar.onnx",
                YUNET_URL,
                YUNET_SHA256,
            )
            model = light_asd()

            def det_for(shape):
                return cv2.FaceDetectorYN.create(
                    str(yunet), "", (shape[1], shape[0]), 0.6, 0.3, 50
                )

            faces_seen = {}
            for c, info in cams.items():
                main, best, count = talking_in_camera(info, model, det_for)
                sc = np.full(total, np.nan)
                start = round(offsets[c] * FPS)
                a, b = max(0, start), min(total, start + len(main))
                faces_seen[c] = float(np.mean(count)) if len(count) else 0.0
                src_arr = best if c is wide else main
                if b > a:
                    sc[a:b] = src_arr[a - start : b - start]
                score[c] = sc
            if wide is None and not wide_name:
                many = [c for c in cams if faces_seen[c] >= 1.6]
                if many:
                    wide = max(many, key=lambda c: faces_seen[c])
                    closeups = [c for c in cams if c is not wide]
            notes.append("faces seen on average: " + ", ".join(
                f"{c.stem} {faces_seen[c]:.1f}" for c in cams))  # fmt: skip
        pick, n_talk, sums = choose(score, avail, closeups, wide)
        shots = polish(pick, n_talk, avail, wide, s, sums)
    else:
        mode = "from cuts.txt"
        by_name = {c.stem.lower(): c for c in cams}
        shots = read_cuts(cuts_file, by_name, total)
        for a, b, c in shots:
            if (~avail[c][a:b]).sum() > FPS // 2:
                warn.append(f"cuts.txt: {c.stem} has no picture for all of {mmss(a / FPS)}"
                            f"-{mmss(b / FPS)}: black where it is missing")  # fmt: skip
    print(f"who talks: {mode}; wide camera: {wide.stem if wide else 'none'}; "
          f"{len(shots)} shots", flush=True)  # fmt: skip

    # the video
    look = cams[wide] if wide else cams[paths[0]]
    size = (look["w"], look["h"])
    fps = look["fps"]
    dest = pathlib.Path(out, f"{proj}_multicam.mp4")
    with tempfile.TemporaryDirectory(dir=out) as tmp:
        snd_note = render(
            shots, cams, sound, offsets, size, fps, total_s, dest, s["lufs"], tmp
        )
    safely(
        multicam_timeline, proj, shots, cams, sound, offsets, size, fps, total_s, out
    )
    mix = pathlib.Path(out, ".mix.wav")
    if mix.exists():
        mix.unlink()

    with open(pathlib.Path(out, "cuts.txt"), "w", encoding="utf-8") as fh:
        fh.write(
            "# start  camera   (change and push back into the project as cuts.txt)\n"
        )
        for a, _, c in shots:
            fh.write(f"{mmss(a / FPS)}  {c.stem}\n")
    names = {c: c.stem + (" (wide)" if c is wide else "") for c in cams}
    timeline_image(pathlib.Path(out, "multicam.jpg"), names, score, shots, total, wide)
    shown = {c: sum(b - a for a, b, cc in shots if cc is c) / FPS for c in cams}
    mean = total_s / max(1, len(shots))
    lines = [
        f"prod ai multicam: {len(cams)} cameras, {mmss(total_s)}, who talks {mode}",
        ref_note,
        *notes,
        f"wide camera: {wide.stem if wide else 'none'}",
        f"{len(shots)} shots, {mean:.1f} s each on average; shown: "
        + ", ".join(f"{c.stem} {v / total_s * 100:.0f}%" for c, v in shown.items()),
        (
            f"settings: MIN={s['min']:g} WIDEAFTER={s['wideafter']:g} "
            f"WIDEFOR={s['widefor']:g}; {snd_note}"
        ),
        *(f"warning: {w}" for w in warn),
        f"-> {dest.name}, cuts.txt, multicam.jpg ({time.time() - t_start:.0f} s)",
        "",
        LICENCE if "Light-ASD" in mode else "",
        (
            "Check the cuts in multicam.jpg and the video; to change one, edit cuts.txt "
            "and push it back into the project."
        ),
    ]
    text = "\n".join(x for x in lines if x is not None)
    pathlib.Path(out, "multicam.txt").write_text(text + "\n", encoding="utf-8")
    print(text, flush=True)
