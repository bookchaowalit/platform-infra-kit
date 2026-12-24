"""prod-ai beatcut: a project's clips cut to the beat of a song.

  prod-ai beatcut <input> <out>

The song is the audio file in the project, or TRACK=<library track or file>.
Its beats are found offline, with no model: how sharply the sound changes
(spectral flux), the tempo from how that repeats (autocorrelation), and the
beats placed by dynamic programming (the method of Ellis, 2007, as librosa).
The bars start on the beat of four that carries the most kick drum.

The video starts on a bar and cuts every EVERY beats. Each shot comes from the
next video or picture in turn (name order, or order.txt as prod ai assemble):
from a video its liveliest part not used yet (motion measured on a small
copy), a picture with a slow zoom. The cut ends on a bar with the song faded
out.

Output: <project>_beatcut.mp4, cuts.txt (one line per shot: when it starts,
how long, which file and from which second; edit it, push it back and run again
to change the cut) and beats.txt (tempo, bar and beat times).

Settings (prod ai beatcut <project> KEY=VALUE):
  TRACK=<name>   a library track (prod music) or an audio file in the project;
                 needed only when the project has more than one
  EVERY=auto     beats per shot: 1, 2, 4 or 8 (auto: shots of about a second)
  START=auto     second of the song to start at (auto: its first bar)
  LENGTH=60      longest result in seconds (it ends on a bar; 5 - 600)
  BPM=           the song's tempo if you know it (the finder looks near it;
                 helps when it takes half or double time)
  ASPECT=9:16    16:9, 9:16, 1:1 or 4:5
  RES=1080       short side in pixels: 720, 1080, 1440 or 2160
  FPS=30         frame rate: 24, 25, 30 or 60
  FIT=crop       a clip of another shape: crop (fill), blur or pad
  FADE=1.5       seconds the song fades out at the end (0 - 5)
  LUFS=-14       sound evened to this loudness, -1 dBTP peaks (off: as recorded)
"""

import itertools
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile
import time

import numpy as np

from prod_ai import AUDIO, IMAGE, env_int, env_lufs, level_video, nvenc_ok, video_info
from prod_assemble import SHAPES, fit_chain, pieces, run, venc
from prod_gen import env_float

SR = 22050  # beat finding sample rate
HOP = 512  # about 23 ms per onset frame
NFFT = 2048
TIGHT = 100.0  # how strongly beats keep an even spacing (librosa's default)
# seconds from an onset frame's start to the hit it marks: half the window
# (46 ms) and the rise of the flux; measured on click tracks at 75-140 BPM
LAG = 0.067


# ---------------------------------------------------------------- the beat


from prod_timeline import safely  # noqa: E402


def decode_mono(path, start=0.0, length=None, rate=SR):
    cmd = ["ffmpeg", "-hide_banner", "-nostdin", "-loglevel", "error"]
    if start:
        cmd += ["-ss", f"{start:.3f}"]
    cmd += ["-i", str(path)]
    if length:
        cmd += ["-t", f"{length:.3f}"]
    cmd += ["-map", "0:a:0", "-ac", "1", "-ar", str(rate), "-f", "f32le", "-"]
    raw = subprocess.run(cmd, check=True, capture_output=True).stdout
    return np.frombuffer(raw, dtype=np.float32).copy()


def onsets(y):
    """(onset strength of the whole sound, of the kick drum band), per HOP."""
    if len(y) < NFFT:
        y = np.pad(y, (0, NFFT - len(y)))
    n = 1 + (len(y) - NFFT) // HOP
    idx = np.arange(NFFT)[None, :] + HOP * np.arange(n)[:, None]
    frames = y[idx] * np.hanning(NFFT)[None, :].astype(np.float32)
    mag = np.abs(np.fft.rfft(frames, axis=1))
    freqs = np.fft.rfftfreq(NFFT, 1 / SR)
    # about 64 bands, even on a log scale from 30 Hz to 8 kHz (a cheap mel)
    edges = np.geomspace(30, 8000, 65)
    band = np.digitize(freqs, edges) - 1
    bands = np.zeros((n, 64), np.float32)
    for b in range(64):
        sel = band == b
        if sel.any():
            bands[:, b] = mag[:, sel].mean(axis=1)
    logb = np.log1p(100.0 * bands)
    flux = np.maximum(0.0, np.diff(logb, axis=0, prepend=logb[:1]))
    whole = flux.mean(axis=1)
    kick = flux[:, edges[1:] <= 160].mean(axis=1)

    def tidy(e):
        # take away the slow level, keep the hits; unit spread
        win = max(1, round(SR / HOP))  # about a second
        e = e - np.convolve(e, np.ones(win) / win, mode="same")
        e = np.maximum(e, 0.0)
        sd = e.std()
        return e / sd if sd > 0 else e

    return tidy(whole), tidy(kick)


def tempo(env, hint=None):
    """Beat period in onset frames: the autocorrelation peak between 40 and
    240 BPM, weighted toward 120 BPM (or toward BPM= when given)."""
    fps = SR / HOP
    # a little smoothing: an onset a frame wide misses itself one period on
    # when the period is not a whole number of frames
    g = np.exp(-0.5 * (np.arange(-4, 5) / 1.5) ** 2)
    env = np.convolve(env, g / g.sum(), mode="same")
    n = len(env)
    f = np.fft.rfft(env - env.mean(), 2 * n)
    ac = np.fft.irfft(f * np.conj(f))[:n]
    lags = np.arange(n, dtype=np.float64)
    lo, hi = int(fps * 60 / 240), min(n - 1, int(fps * 60 / 40) + 1)
    bpm = np.zeros(n)
    bpm[1:] = 60 * fps / lags[1:]
    centre, spread = (hint, 0.3) if hint else (120.0, 1.0)
    prior = np.exp(-0.5 * (np.log2(np.maximum(bpm, 1e-9) / centre) / spread) ** 2)
    score = np.zeros(n)
    score[lo:hi] = ac[lo:hi] * prior[lo:hi]
    k = int(np.argmax(score))
    # a finer period from the shape of the peak
    if lo < k < hi - 1:
        a, b, c = score[k - 1], score[k], score[k + 1]
        d = a - 2 * b + c
        if d < 0:
            return k + 0.5 * (a - c) / d
    return float(k)


def track_beats(env, period):
    """Beat frames by dynamic programming (Ellis 2007): each beat is the onset
    strength there plus the best earlier beat about one period back."""
    n = len(env)
    w = np.exp(-0.5 * (np.arange(-period, period + 1) * 32.0 / period) ** 2)
    local = np.convolve(env, w, mode="same")
    score = np.zeros(n)
    back = np.full(n, -1)
    lo, hi = round(period / 2), round(2 * period)
    offs = np.arange(lo, hi + 1)
    penalty = -TIGHT * np.log(offs / period) ** 2
    for i in range(n):
        prev = i - offs
        ok = prev >= 0
        if ok.any():
            cand = score[prev[ok]] + penalty[ok]
            j = int(np.argmax(cand))
            score[i] = local[i] + max(cand[j], 0.0)
            back[i] = prev[ok][j] if cand[j] > 0 else -1
        else:
            score[i] = local[i]
    # the last beat: the last strong peak of the running score
    peaks = [
        i
        for i in range(1, n - 1)
        if score[i] >= score[i - 1] and score[i] > score[i + 1]
    ]
    if not peaks:
        return np.array([], float)
    med = np.median(score[peaks])
    last = max(i for i in peaks if score[i] >= 0.5 * med)
    beats = [last]
    while back[beats[-1]] >= 0:
        beats.append(int(back[beats[-1]]))
    beats = np.array(beats[::-1])
    # drop weak beats at the very start and end (silence, a fade)
    strong = local[beats] > 0.5 * np.sqrt(np.mean(local[beats] ** 2))
    if strong.any():
        a, b = np.argmax(strong), len(strong) - np.argmax(strong[::-1])
        beats = beats[a:b]
    # each beat between frames, from the shape of its peak
    fine = beats.astype(np.float64)
    for j, i in enumerate(beats):
        if 0 < i < n - 1:
            a_, b_, c_ = local[i - 1], local[i], local[i + 1]
            d = a_ - 2 * b_ + c_
            if d < 0:
                fine[j] = i + float(np.clip(0.5 * (a_ - c_) / d, -0.5, 0.5))
    return fine


def bar_phase(y, beats, kick):
    """Which of every four beats starts a bar: the one with the most kick drum
    and the biggest change of chord (the sound of the beat before against the
    beat after), each counted as its share of the four."""
    at = np.round(beats).astype(int)
    k = np.convolve(kick, np.ones(3) / 3, mode="same")
    kicks = np.array([k[at[p::4]].mean() for p in range(4)])
    edges = np.geomspace(200, 4000, 25)
    spans = []
    for a, b in itertools.pairwise(at):
        seg = y[a * HOP : b * HOP + NFFT]
        if len(seg) < NFFT:
            spans.append(None)
            continue
        mag = np.abs(np.fft.rfft(seg * np.hanning(len(seg))))
        f = np.fft.rfftfreq(len(seg), 1 / SR)
        v = np.array(
            [mag[(f >= lo) & (f < hi)].mean() for lo, hi in itertools.pairwise(edges)]
        )
        v = np.log1p(v / (v.mean() + 1e-9))
        spans.append(v / (np.linalg.norm(v) + 1e-9))
    change = np.zeros(len(at))
    for i in range(1, len(spans)):
        if spans[i] is not None and spans[i - 1] is not None:
            change[i] = 1.0 - float(spans[i] @ spans[i - 1])
    chords = np.array([change[p::4].mean() for p in range(4)])

    def share(x):
        return x / x.sum() if x.sum() > 0 else np.full(4, 0.25)

    return int(np.argmax(share(kicks) + share(chords)))


def find_beats(path, hint=None):
    """(bpm, beat times in seconds, index of the first downbeat in them)."""
    y = decode_mono(path)
    env, kick = onsets(y)
    period = tempo(env, hint)
    beats = track_beats(env, period)
    if len(beats) < 8:
        sys.exit(f"{path.name}: no steady beat found (is it music with a beat?)")
    phase = bar_phase(y, beats, kick)
    times = beats * HOP / SR + LAG
    # the tempo: the slope of a straight line through the beats
    slope = np.polyfit(np.arange(len(times)), times, 1)[0]
    bpm = 60.0 / slope
    return bpm, times, phase


# ---------------------------------------------------------------- the clips


def motion(f, info):
    """Motion per quarter second of a video (mean change of a tiny grey copy)."""
    raw = subprocess.run(
        ["ffmpeg", "-v", "error", "-i", str(f), "-map", "0:v:0", "-vf",
         "fps=4,scale=64:36,format=gray", "-f", "rawvideo", "-"],
        check=True, capture_output=True,
    ).stdout  # fmt: skip
    fr = np.frombuffer(raw, np.uint8).reshape(-1, 36, 64).astype(np.float32)
    if len(fr) < 2:
        return np.zeros(max(1, len(fr)))
    d = np.abs(np.diff(fr, axis=0)).mean(axis=(1, 2))
    return np.concatenate([[d[0]], d])


class Source:
    def __init__(self, f):
        self.f = f
        self.picture = f.suffix.lower() in IMAGE
        self.used = []  # (start, end) seconds already shown
        self.zoom_in = True
        if not self.picture:
            info = video_info(f)
            if not info:
                sys.exit(f"{f.name}: no video stream")
            self.length = info["duration"]
            self.move = motion(f, info)

    def take(self, length):
        """Second to start a shot of `length` from: the liveliest part not
        used yet (a short clip gives all it has; the shot then holds its last
        frame)."""
        if self.picture:
            return 0.0
        room = self.length - 0.1
        if room <= length:
            return 0.0
        step = 0.25
        best, best_score = 0.0, -1.0
        for i in range(round((room - length) / step) + 1):
            a = i * step
            b = a + length
            lap = sum(max(0.0, min(b, y) - max(a, x)) for x, y in self.used)
            sl = self.move[int(a / step) : max(int(a / step) + 1, int(b / step))]
            score = float(sl.mean()) if len(sl) else 0.0
            score -= 10.0 * lap / length  # shown already: only if nothing else
            if score > best_score:
                best, best_score = a, score
        self.used.append((best, best + length))
        return best


# ---------------------------------------------------------------- the cut


def settings():
    aspect = os.environ.get("ASPECT", "9:16")
    if aspect not in SHAPES:
        sys.exit(f"ASPECT: one of {', '.join(SHAPES)}")
    fit = os.environ.get("FIT", "crop")
    if fit not in ("crop", "blur", "pad"):
        sys.exit("FIT: crop, blur or pad")
    every = os.environ.get("EVERY", "auto")
    if every != "auto" and every not in ("1", "2", "4", "8"):
        sys.exit("EVERY: auto, 1, 2, 4 or 8")
    start = os.environ.get("START", "auto")
    if start != "auto":
        start = env_float("START", 0.0, 0.0, 36000.0)
    hint = env_float("BPM", 120.0, 40.0, 240.0) if os.environ.get("BPM") else None
    return {
        "track": os.environ.get("TRACK", "").strip(),
        "every": every,
        "start": start,
        "length": env_float("LENGTH", 60.0, 5.0, 600.0),
        "bpm": hint,
        "aspect": aspect,
        "res": env_int("RES", 1080, {720, 1080, 1440, 2160}),
        "fps": env_int("FPS", 30, {24, 25, 30, 60}),
        "fit": fit,
        "fade": env_float("FADE", 1.5, 0.0, 5.0),
        "lufs": env_lufs(),
        "name": "",
    }


def song(src, s):
    """The song file and its name."""
    files = [p for p in sorted(src.iterdir()) if p.suffix.lower() in AUDIO]
    if s["track"]:
        f = src / s["track"]
        if f.is_file():
            return f
        from prod_music import ROOT
        from prod_music import load as library

        lib = library()
        if s["track"] in lib:
            return ROOT / lib[s["track"]]["file"]
        sys.exit(
            f"TRACK={s['track']}: no such audio file in the project or library track"
        )
    if len(files) == 1:
        return files[0]
    if not files:
        sys.exit("no song: push an audio file with the clips, or TRACK=<library track>")
    sys.exit("more than one audio file: say which with TRACK=<file name>")


def plan(times, phase, bpm, s):
    """[(start, length)] of each shot on the song's own clock, and the song's
    start and end."""
    beat = 60.0 / bpm
    if s["every"] == "auto":
        every = min((1, 2, 4, 8), key=lambda n: abs(n * beat - 1.0) + (n * beat < 0.45))
    else:
        every = int(s["every"])
    downs = times[phase::4]
    if s["start"] == "auto":
        begin = float(downs[0])
    else:
        later = times[times >= s["start"] - 0.05]
        if not len(later):
            sys.exit(f"START={s['start']}: after the last beat of the song")
        begin = float(later[0])
    # cut points: every `every` beats from the first beat at or after begin
    first = int(np.searchsorted(times, begin - 1e-6))
    cuts = list(times[first::every])
    # a beat grid past the last beat found, so the end can still fall on a bar
    limit = begin + s["length"]
    bars = [t for t in downs if begin + 4 * beat <= t <= limit + 1e-6]
    end = float(bars[-1]) if bars else min(limit, float(times[-1]))
    cuts = [t for t in cuts if t < end - 0.25] + [end]
    shots = [(a, b - a) for a, b in itertools.pairwise(cuts)]
    return shots, begin, end, every


def read_cuts(path, sources):
    """Shots from an edited cuts.txt: [(start, length, file, from)]."""
    names = {s.f.name: s for s in sources}
    out = []
    for n, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        line = line.split("#", 1)[0].strip()
        if not line:
            continue
        parts = line.split()
        if len(parts) != 4:
            sys.exit(f"cuts.txt line {n}: four columns: start length file from")
        try:
            a, d, frm = float(parts[0]), float(parts[1]), float(parts[3])
        except ValueError:
            sys.exit(f"cuts.txt line {n}: start, length and from are seconds")
        if parts[2] not in names:
            sys.exit(f"cuts.txt line {n}: no file {parts[2]} in the project")
        out.append((a, d, names[parts[2]], frm))
    if not out:
        sys.exit("cuts.txt has no shots")
    return out


def render_shot(shot, dest, w, h, fps, s, nv, k):
    _a, d, src, frm, frames = shot
    fit = fit_chain(w, h, s["fit"])
    if src.picture:
        # a slow zoom, in and out by turns, over the shot
        z0, z1 = (1.0, 1.12) if k % 2 == 0 else (1.12, 1.0)
        step = (z1 - z0) / max(1, frames - 1)
        chain = (
            f"scale={w * 2}:{h * 2}:force_original_aspect_ratio=increase,"
            f"crop={w * 2}:{h * 2},"
            f"zoompan=z='{z0}+{step}*on':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)'"
            f":d={frames}:s={w}x{h}:fps={fps}"
        )
        if s["fit"] != "crop":
            chain = f"{fit},{chain}"
        inp = ["-loop", "1", "-i", str(src.f)]
    else:
        chain = f"{fit},fps={fps},tpad=stop_mode=clone:stop_duration={d + 1:.3f}"
        inp = ["-ss", f"{frm:.3f}", "-i", str(src.f)]
    run([*inp, "-map", "0:v:0", "-vf", f"{chain},setsar=1,format=yuv420p",
         "-frames:v", str(frames), "-r", str(fps), *venc(nv), "-an", str(dest)])  # fmt: skip


def beat_timeline(name, framed, music, begin, length, times, phase, fps, w, h, s, out):
    """The cut as an editable timeline: the shots on V1, the song on A1 and a
    marker on every bar, so a shot can be moved and still land on the beat."""
    from fractions import Fraction

    from prod_timeline import Timeline

    conform = "fill" if s["fit"] == "crop" else "fit"
    tl = Timeline(f"{name}_beatcut", fps, w, h, out, conform)
    at = 0
    holds = {}  # (source, from) -> its last frame as a still
    # made outside timeline/media: the timeline links each one in under a name
    # no source uses (a source may itself be called hold_1.png)
    hold_dir = pathlib.Path(tempfile.mkdtemp(prefix="beatcut-hold-"))
    for _a, _d, so, frm, n in framed:
        kind = "still" if so.picture else "video"
        frm = max(0, frm)  # as the render: a negative from starts at 0
        # placed by the song clock, so later shots stay on the beat
        c = tl.clip(so.f, frm, Fraction(n, fps), at=Fraction(at, fps), kind=kind)
        end = c.end if c is not None else at
        if tl.on and kind == "video" and end < at + n:
            # the source ends early: hold its last frame to the shot's end,
            # as the MP4 does (decoded from the shot's start to the end of
            # the picture, so audio running longer never leaves it empty)
            key = (so.f.resolve(), frm)
            if key not in holds:
                hold = hold_dir / f"hold_{len(holds) + 1}.png"
                try:
                    run(["-ss", f"{frm:.3f}", "-i", str(so.f), "-map", "0:v:0",
                         "-update", "1", str(hold)])  # fmt: skip
                except subprocess.CalledProcessError:
                    pass
                holds[key] = hold if hold.is_file() else None
            if holds[key] is not None:
                tl.clip(holds[key], 0, Fraction(at + n - end, fps),
                        at=Fraction(end, fps), kind="still", made=True)  # fmt: skip
        at += n
    tl.clip(music, begin, length, at=0, track="A1", kind="audio")
    for k, t in enumerate(times[phase::4], 1):
        if begin <= t < begin + length:
            tl.marker(t - begin, f"bar {k}")
    try:
        return tl.write()
    finally:
        shutil.rmtree(hold_dir, ignore_errors=True)  # the timeline has its own links


def beatcut(src, out):
    src, out = pathlib.Path(src), pathlib.Path(out)
    s = settings()
    t0 = time.time()
    music = song(src, s)
    bpm, times, phase = find_beats(music, s["bpm"])
    print(
        f"{music.name}: {bpm:.1f} BPM, {len(times)} beats, bars from beat {phase + 1}"
    )
    files, _ends = pieces(src, s)
    sources = [Source(f) for f, _lower in files]
    edited = src / "cuts.txt"
    if edited.is_file():
        shots = read_cuts(edited, sources)
        begin = shots[0][0]
        end = shots[-1][0] + shots[-1][1]
        every = None
        print(f"cuts.txt: {len(shots)} shots as edited")
    else:
        grid, begin, end, every = plan(times, phase, bpm, s)
        shots = []
        for k, (a, d) in enumerate(grid):
            so = sources[k % len(sources)]
            shots.append((a, d, so, so.take(d)))
    fps = s["fps"]
    a_, b_ = SHAPES[s["aspect"]]
    short = s["res"]
    w, h = (short * a_ / b_, short) if a_ >= b_ else (short, short * b_ / a_)
    w, h = round(w / 2) * 2, round(h / 2) * 2
    # frames per shot from the song clock, so rounding never drifts off the beat
    framed = []
    for a, d, so, frm in shots:
        n = round((a + d - begin) * fps) - round((a - begin) * fps)
        if n > 0:
            framed.append((a, d, so, frm, n))
    nv = nvenc_ok()
    name = src.name
    dest = out / f"{name}_beatcut.mp4"
    with tempfile.TemporaryDirectory(dir=out) as tmp:
        tmp = pathlib.Path(tmp)
        parts = []
        for k, shot in enumerate(framed):
            p = tmp / f"{k:04d}.mp4"
            render_shot(shot, p, w, h, fps, s, nv, k)
            parts.append(p)
        (tmp / "list.txt").write_text("".join(f"file '{p}'\n" for p in parts))
        length = sum(x[4] for x in framed) / fps
        fade = min(s["fade"], length / 3)
        af = (
            f"afade=t=out:st={max(0.0, length - fade):.3f}:d={fade:.3f}"
            if fade
            else "anull"
        )
        run(["-f", "concat", "-safe", "0", "-i", str(tmp / "list.txt"),
             "-ss", f"{begin:.3f}", "-t", f"{length:.3f}", "-i", str(music),
             "-map", "0:v", "-map", "1:a", "-c:v", "copy", "-af", af,
             "-c:a", "aac", "-b:a", "192k", "-shortest", "-movflags", "+faststart",
             str(dest)])  # fmt: skip
    note = level_video(dest, s["lufs"])
    lines = [
        f"# {name}: {len(framed)} shots on {music.name}, {bpm:.1f} BPM"
        + (f", a cut every {every} beat(s)" if every else ", as edited"),
        "# Edit and push back to change the cut: start and length are seconds of",
        "# the song; from is the second of the file the shot starts at.",
        "# start   length  file  from",
    ]
    lines += [
        f"{a:8.3f} {d:7.3f}  {so.f.name}  {frm:.2f}" for a, d, so, frm, _n in framed
    ]
    (out / "cuts.txt").write_text("\n".join(lines) + "\n")
    downs = times[phase::4]
    (out / "beats.txt").write_text(
        f"{music.name}: {bpm:.2f} BPM, {len(times)} beats\n"
        f"bars (s): {' '.join(f'{t:.3f}' for t in downs)}\n"
        f"beats (s): {' '.join(f'{t:.3f}' for t in times)}\n"
        "Beats found offline (spectral flux, autocorrelation, dynamic programming).\n"
    )
    safely(
        beat_timeline,
        name,
        framed,
        music,
        begin,
        length,
        times,
        phase,
        fps,
        w,
        h,
        s,
        out,
    )
    used = len({x[2].f for x in framed})
    print(
        f"{dest.name}: {length:.1f}s, {len(framed)} shots from {used} file(s), "
        f"song {begin:.2f}-{end:.2f}s, in {time.time() - t0:.0f}s{note}"
    )
