"""prod-ai sound finishing tools, free on the CPU (ffmpeg, numpy, scipy):

  mix         several tracks into one: level, pan, start, fades, music ducked under voice
  master      a finished track made ready to publish: tone, glue, width, loudness, peaks
  eq          tone shaped with presets or your own bands, with a before | after spectrum
  compressor  loud and quiet parts brought closer together, the level kept
  deesser     sharp "s" and "ch" sounds softened
  audioalign  recordings of the same moment lined up (camera and recorder); a video
              gets the recorder's sound in place of the camera's
  foley       sounds laid on a video at set times (or a whoosh at every cut)

A video keeps its picture (copied as it is); its sound is changed. Settings are in each
tool's docstring (prod tools <name>).
"""

import math
import os
import pathlib
import re
import subprocess
import sys
import tempfile
import time

from prod_ai import AUDIO, VIDEO, inputs
from prod_gen import env_float

SR = 48000
LIMIT = 0.891  # -1 dBTP, checked at 4x the sample rate
AB_SECONDS = 10


def fail(msg):
    sys.exit(msg)


def run(*args, data=None):
    subprocess.run(["ffmpeg", "-hide_banner", "-nostdin", "-loglevel", "error", "-y", *map(str, args)],
                   check=True, input=data)  # fmt: skip


def stats(path, pre=""):
    """(integrated LUFS, loudness range LU, true peak dBTP) of path's sound; None for silence."""
    chain = ",".join(x for x in (pre, "ebur128=peak=true:framelog=quiet") if x)
    err = subprocess.run(
        ["ffmpeg", "-hide_banner", "-nostdin", "-i", str(path), "-vn", "-af", chain, "-f", "null", "-"],
        check=True, capture_output=True, text=True,
    ).stderr  # fmt: skip

    def last(pattern):
        found = re.findall(pattern, err, re.MULTILINE)
        return None if not found or found[-1] == "-inf" else float(found[-1])

    return (
        last(r"^\s+I:\s+(-?[\d.]+|-inf) LUFS"),
        last(r"^\s+LRA:\s+(-?[\d.]+|-inf) LU"),
        last(r"^\s+Peak:\s+(-?[\d.]+|-inf) dBFS"),
    )


def show(s):
    i, lra, tp = s
    f = lambda v, unit: "-" if v is None else f"{v:.1f} {unit}"  # noqa: E731
    return f"{f(i, 'LUFS')}, range {f(lra, 'LU')}, peak {f(tp, 'dBTP')}"


def level_chain(level, target, peak=None):
    """Filters that bring `level` LUFS to `target` with peaks under -1 dBTP. A sound too
    short or quiet to measure (under 0.4 s reads as about -70 LUFS) is set by its peak."""
    if level is None or level <= -60:
        gain = 0.0 if peak is None else -1.0 - peak
    else:
        gain = target - level
    return f"volume={gain:.2f}dB,aresample=192000,alimiter=limit={LIMIT}:level=false:latency=1,aresample={SR}"


def has_video(f):
    return f.suffix.lower() in VIDEO


def video_suffix(f):
    """A video keeps a container that holds its picture as it is (ProRes stays in .mov)."""
    s = f.suffix.lower()
    return s if s in (".mov", ".mkv", ".webm") else ".mp4"


def sound_codec(dest):
    """Audio codec arguments that fit dest's container."""
    if dest.suffix == ".webm":
        return ["-c:a", "libopus", "-b:a", "192k"]
    tail = ["-movflags", "+faststart"] if dest.suffix in (".mp4", ".mov") else []
    return ["-c:a", "aac", "-b:a", "256k", *tail]


def out_name(f, out, tag):
    return out / (
        f"{f.stem}_{tag}{video_suffix(f)}" if has_video(f) else f"{f.stem}_{tag}.wav"
    )


def apply(f, chain, dest):
    """dest: f's sound through `chain` (a video keeps its picture, copied)."""
    if has_video(f):
        run("-i", f, "-map", "0:v?", "-map", "0:a:0", "-c:v", "copy", "-af", chain, "-ar", SR,
            *sound_codec(dest), dest)  # fmt: skip
    else:
        run(
            "-i", f, "-map", "0:a:0", "-af", chain, "-ar", SR, "-c:a", "pcm_s24le", dest
        )


def read_stereo(path):
    import numpy as np

    raw = subprocess.run(["ffmpeg", "-hide_banner", "-nostdin", "-loglevel", "error", "-i", str(path), "-ac", "2",
                          "-ar", str(SR), "-f", "f32le", "-"], check=True, capture_output=True).stdout  # fmt: skip
    return np.frombuffer(raw, np.float32).reshape(-1, 2).copy()


def mp3(wav, dest):
    run("-i", wav, "-c:a", "libmp3lame", "-b:a", "320k", dest)


def ab(before, after, dest):
    """dest: the first 10 s of before, a beep, then the same 10 s of after, both at -16 LUFS."""
    part = f"atrim=0:{AB_SECONDS},asetpts=N/SR/TB,aformat=sample_rates={SR}:channel_layouts=stereo,loudnorm=I=-16:TP=-1.5"
    graph = (
        f"[0:a:0]{part}[a];[1:a:0]{part}[b];"
        f"sine=f=880:d=0.25:r={SR},volume=0.2,aformat=channel_layouts=stereo[beep];"
        f"anullsrc=r={SR}:cl=stereo,atrim=0:0.35[g1];anullsrc=r={SR}:cl=stereo,atrim=0:0.35[g2];"
        "[a][g1][beep][g2][b]concat=n=5:v=0:a=1[out]"
    )
    run(
        "-i",
        before,
        "-i",
        after,
        "-filter_complex",
        graph,
        "-map",
        "[out]",
        "-c:a",
        "libmp3lame",
        "-b:a",
        "192k",
        dest,
    )


def sound_inputs(src, skip=()):
    return [f for f in inputs(src, AUDIO | VIDEO) if not f.stem.endswith(skip)]


def options(parts, keys, where):
    """'key=value' strings -> dict; ValueError naming `where` on a mistake."""
    got = {}
    for p in parts:
        k, eq, v = p.partition("=")
        k = k.strip().lower()
        if not eq and k in ("loop", "duck"):
            got[k] = "1"
            continue
        if not eq or k not in keys:
            raise ValueError(f"{where}: '{p}' is not one of {', '.join(keys)}")
        got[k] = v.strip()
    return got


def number(spec, key, default, lo, hi, where):
    raw = spec.get(key, "")
    if raw == "":
        return default
    try:
        v = float(raw)
    except ValueError:
        raise ValueError(f"{where}: {key} must be a number: {raw}") from None
    if not lo <= v <= hi:
        raise ValueError(f"{where}: {key} must be {lo} to {hi}: {raw}")
    return v


# ---------- mix ----------

MIX_KEYS = ("gain", "pan", "start", "fade", "fadein", "fadeout", "role", "loop", "cut")


def parse_mix(text):
    """`file | gain=-3 | pan=-0.3 | start=2.5 | fade=1 | role=voice|music|fx | loop | cut=0-30`
    per line -> [track dict]. ValueError names the line."""
    tracks = []
    for n, line in enumerate(text.splitlines(), 1):
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        parts = [p.strip() for p in line.split("|")]
        where = f"line {n}"
        spec = options(parts[1:], MIX_KEYS, where)
        role = spec.get("role", "fx").lower()
        if role not in ("voice", "music", "fx"):
            raise ValueError(f"{where}: role must be voice, music or fx: {role}")
        cut = None
        if spec.get("cut"):
            try:
                a, b = (float(v) for v in spec["cut"].split("-"))
            except ValueError:
                raise ValueError(
                    f"{where}: cut must be start-end in seconds: {spec['cut']}"
                ) from None
            if not 0 <= a < b:
                raise ValueError(f"{where}: cut needs start < end: {spec['cut']}")
            cut = (a, b)
        fade = number(spec, "fade", 0.0, 0, 30, where)
        tracks.append(
            {
                "file": parts[0],
                "gain": number(spec, "gain", 0.0, -60, 24, where),
                "pan": number(spec, "pan", 0.0, -1, 1, where),
                "start": number(spec, "start", 0.0, 0, 36000, where),
                "fadein": number(spec, "fadein", fade, 0, 30, where),
                "fadeout": number(spec, "fadeout", fade, 0, 30, where),
                "role": role,
                "loop": spec.get("loop", "0") not in ("0", ""),
                "cut": cut,
            }
        )
    if not tracks:
        raise ValueError("no tracks")
    return tracks


def duration(path):
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)],
                         check=True, capture_output=True, text=True).stdout.strip()  # fmt: skip
    try:
        if float(out) > 0:
            return float(out)
    except ValueError:
        pass
    err = subprocess.run(["ffmpeg", "-hide_banner", "-nostdin", "-i", str(path), "-map", "0:a:0?", "-map", "0:v:0?",
                          "-f", "null", "-"], capture_output=True, text=True, check=False).stderr  # fmt: skip
    found = re.findall(r"time=(\d+):(\d+):(\d+(?:\.\d+)?)", err)
    if not found:
        return 0.0
    h, m, sec = found[-1]
    return int(h) * 3600 + int(m) * 60 + float(sec)


def own_length(t, length):
    """Seconds a track plays before its start and loop: a cut past the file's end stops there."""
    if t["cut"]:
        return max(0.0, min(t["cut"][1], length) - t["cut"][0])
    return length


def mix_graph(tracks, lengths, total):
    """ffmpeg graph over inputs 0..n-1 ending in one bus per role present: [voice], [music], [fx]."""
    g, groups = [], {"voice": [], "music": [], "fx": []}
    for i, t in enumerate(tracks):
        steps = [f"aformat=sample_rates={SR}:channel_layouts=stereo"]
        own = own_length(t, lengths[i])
        if t["cut"]:
            steps.append(
                f"atrim={t['cut'][0]:.3f}:{t['cut'][0] + own:.3f},asetpts=N/SR/TB"
            )
        if t["loop"]:
            steps.append("aloop=loop=-1:size=2147483647")
            own = max(0.0, total - t["start"])
            steps.append(f"atrim=0:{own:.3f}")
        left, right = min(1.0, 1 - t["pan"]), min(1.0, 1 + t["pan"])
        steps.append(
            f"volume={t['gain']:.2f}dB,pan=stereo|c0={left:.3f}*c0|c1={right:.3f}*c1"
        )
        if t["fadein"] > 0 and own > 0:
            steps.append(f"afade=t=in:st=0:d={min(t['fadein'], own / 2):.3f}")
        if t["fadeout"] > 0 and own > 0:
            d = min(t["fadeout"], own / 2)
            steps.append(f"afade=t=out:st={own - d:.3f}:d={d:.3f}")
        if t["start"] > 0:
            ms = round(t["start"] * 1000)
            steps.append(f"adelay={ms}|{ms}")
        steps.append(f"apad,atrim=0:{total:.3f}")
        g.append(f"[{i}:a:0]{','.join(steps)}[t{i}]")
        groups[t["role"]].append(f"[t{i}]")
    for role, labels in groups.items():
        if len(labels) == 1:
            g.append(f"{labels[0]}anull[{role}]")
        elif labels:
            g.append(
                f"{''.join(labels)}amix=inputs={len(labels)}:normalize=0:duration=longest[{role}]"
            )
    return ";".join(g)


def duck_gain(voice, duck_db, sr=SR):
    """Per-sample gain (1 = untouched) that dips `duck_db` dB wherever the voice speaks:
    speech found in 20 ms frames, held 300 ms, eased in over 30 ms and out over 450 ms."""
    import numpy as np

    n = len(voice)
    hop = sr // 50
    frames = max(1, n // hop)
    mono = np.abs(voice[: frames * hop]).reshape(frames, hop, -1).mean(axis=2)
    rms = np.sqrt((mono**2).mean(axis=1)) + 1e-9
    db = 20 * np.log10(rms)
    threshold = max(-50.0, float(np.percentile(db, 95)) - 30)
    active = (db > threshold).astype(np.float32)
    hold = 15  # frames of 20 ms
    held = active.copy()
    last = -10_000
    for i in range(frames):
        if active[i]:
            last = i
        elif i - last <= hold:
            held[i] = 1
    env = np.zeros(frames, np.float32)
    up, down = (
        1 - math.exp(-1 / 1.5),
        1 - math.exp(-1 / 22.5),
    )  # 30 ms and 450 ms in 20 ms frames
    v = 0.0
    for i in range(frames):
        v += (held[i] - v) * (up if held[i] > v else down)
        env[i] = v
    per = np.interp(np.arange(n) / hop, np.arange(frames) + 0.5, env).astype(np.float32)
    return 10 ** (-duck_db * per / 20)


def mix(src, out):
    """Mixes the project's sound files into one track.

    Without a mix.txt every sound file plays from the start at the same level. With one,
    a track a line:
        voice.wav | role=voice
        music.mp3 | role=music | gain=-8 | loop | fade=2
        door.wav  | start=12.5 | pan=0.6
    gain dB, pan -1 (left) to 1 (right), start seconds, fade (or fadein, fadeout) seconds,
    role voice, music or fx (music is ducked under voice), loop (to the end of the longest
    other track), cut=start-end of the file.
    DUCK=10   how many dB music dips while someone speaks (0: no ducking)
    LUFS=-14  loudness of the mix (-30 to -9)
    Output: mix.wav (24-bit), mix.mp3 and mix.txt (each track's level and the mix's)."""
    out = pathlib.Path(out)
    src = pathlib.Path(src)
    project = src if src.is_dir() else src.parent
    duck = env_float("DUCK", 10, 0, 30)
    target = env_float("LUFS", -14, -30, -9)
    spec = project / "mix.txt"
    try:
        if spec.is_file():
            tracks = parse_mix(spec.read_text(encoding="utf-8"))
        else:
            files = inputs(
                src, AUDIO
            )  # the output goes to another folder: every file is a track
            tracks = parse_mix("\n".join(f.name for f in files))
    except ValueError as e:
        fail(f"mix: {e}")
    paths = []
    for t in tracks:
        p = project / t["file"]
        if not p.is_file() or p.suffix.lower() not in AUDIO | VIDEO:
            fail(f"mix: {t['file']} is not a sound or video file in the project")
        paths.append(p)
    lengths = [duration(p) for p in paths]
    ends = [
        t["start"] + own_length(t, n) for t, n in zip(tracks, lengths) if not t["loop"]
    ]
    total = max(ends) if ends else max(lengths)
    t0 = time.time()
    graph = mix_graph(tracks, lengths, total)
    roles = [r for r in ("voice", "music", "fx") if any(t["role"] == r for t in tracks)]
    args = [a for p in paths for a in ("-i", p)]
    import numpy as np

    with tempfile.TemporaryDirectory() as tmp:
        maps = []
        for r in roles:
            maps += [
                "-map",
                f"[{r}]",
                "-c:a",
                "pcm_f32le",
                str(pathlib.Path(tmp) / f"{r}.wav"),
            ]
        run(*args, "-filter_complex", graph, *maps)
        buses = {r: read_stereo(pathlib.Path(tmp) / f"{r}.wav") for r in roles}
        n = max(len(b) for b in buses.values())
        buses = {r: np.pad(b, ((0, n - len(b)), (0, 0))) for r, b in buses.items()}
        if duck > 0 and "voice" in buses and "music" in buses:
            buses["music"] *= duck_gain(buses["voice"], duck)[:, None]
        total_mix = sum(buses.values())
        raw = pathlib.Path(tmp) / "mix.wav"
        run("-f", "f32le", "-ar", SR, "-ac", 2, "-i", "-", "-c:a", "pcm_f32le", raw,
            data=total_mix.astype(np.float32).tobytes())  # fmt: skip
        before = stats(raw)
        run(
            "-i",
            raw,
            "-af",
            level_chain(before[0], target, before[2]),
            "-c:a",
            "pcm_s24le",
            out / "mix.wav",
        )
    mp3(out / "mix.wav", out / "mix.mp3")
    rows = ["track\trole\tlevel"]
    for t, p in zip(tracks, paths):
        rows.append(f"{t['file']}\t{t['role']}\t{show(stats(p))}")
    after = stats(out / "mix.wav")
    rows.append(f"mix\t\t{show(after)}")
    (out / "mix.txt").write_text("\n".join(rows) + "\n", encoding="utf-8")
    ducked = (
        f", music ducked {duck:g} dB under voice"
        if duck
        and any(t["role"] == "music" for t in tracks)
        and any(t["role"] == "voice" for t in tracks)
        else ""
    )
    print(
        f"mix: {len(tracks)} tracks, {total:.1f}s{ducked} -> mix.wav, mix.mp3 ({show(after)}) in {time.time() - t0:.0f}s",
        flush=True,
    )


# ---------- master ----------

STYLES = {
    # tone, glue compression, stereo
    "music": ("highpass=f=25,equalizer=f=60:t=q:w=0.8:g=1,equalizer=f=12000:t=q:w=0.7:g=1.5",
              "acompressor=threshold=-18dB:ratio=2:attack=25:release=250:knee=4:makeup=1", True),
    "podcast": ("highpass=f=70,equalizer=f=250:t=q:w=1:g=-2,equalizer=f=3500:t=q:w=1.2:g=2",
                "acompressor=threshold=-22dB:ratio=3:attack=10:release=200:knee=4:makeup=1", False),
    "voice": ("highpass=f=80,equalizer=f=300:t=q:w=1:g=-2.5,equalizer=f=4000:t=q:w=1.2:g=2.5",
              "acompressor=threshold=-24dB:ratio=4:attack=8:release=160:knee=3:makeup=1", False),
}  # fmt: skip


def master(src, out):
    """Masters each sound file or video for publishing.

    STYLE=music  music (gentle tone and glue), podcast or voice (clearer speech, firmer level)
    LUFS=-14     loudness: -14 for YouTube, Spotify and social; -16 for podcasts and Apple
    WIDTH=1      stereo width for music (0.5 narrower, 1 as it is, up to 2 wider)
    Peaks stay under -1 dBTP (checked at 4x the sample rate).
    Output: <name>_master.wav (24-bit) and .mp3 (a video: <name>_master.mp4),
    <name>_ab.mp3 (10 s before, a beep, 10 s after, at the same loudness) and the numbers."""
    out = pathlib.Path(out)
    style = os.environ.get("STYLE", "music").strip().lower() or "music"
    if style not in STYLES:
        fail(f"STYLE must be one of {', '.join(STYLES)}: {style}")
    target = env_float("LUFS", -14, -30, -9)
    width = env_float("WIDTH", 1.0, 0.0, 2.0)
    tone, glue, stereo = STYLES[style]
    for f in sound_inputs(src, ("_master", "_ab")):
        t0 = time.time()
        before = stats(f)
        if before[0] is None:
            print(f"{f.name}: silent, skipped", flush=True)
            continue
        shape = (
            tone
            + ","
            + glue
            + (f",extrastereo=m={width:g}" if stereo and width != 1 else "")
        )
        mid = stats(f, shape)
        dest = out_name(f, out, "master")
        apply(f, shape + "," + level_chain(mid[0], target, mid[2]), dest)
        if not has_video(f):
            mp3(dest, out / f"{f.stem}_master.mp3")
        ab(f, dest, out / f"{f.stem}_ab.mp3")
        after = stats(dest)
        print(f"{f.name}: {style}, before {show(before)} -> after {show(after)}; {dest.name}, "
              f"{f.stem}_ab.mp3 in {time.time() - t0:.0f}s", flush=True)  # fmt: skip


# ---------- eq ----------

EQ_PRESETS = {
    "flat": [],
    "voice": [(120, -2, 1.0), (300, -2, 1.2), (3500, 3, 1.4), (10000, 1.5, 0.8)],
    "warm": [(150, 2, 0.8), (3000, -1, 1.0), (9000, -2, 0.8)],
    "bright": [(250, -1.5, 1.0), (5000, 2, 1.0), (12000, 3, 0.7)],
    "bass": [(60, 4, 0.9), (120, 2, 1.0), (350, -1.5, 1.0)],
    "demud": [(250, -4, 1.2), (500, -2, 1.4)],
    "telephone": [],  # a narrow band, below
}


def parse_bands(raw):
    """'100:-3:1,3000:+2:1.5' (Hz:dB:Q) -> [(f, g, q)]; ValueError on a mistake."""
    bands = []
    for part in raw.split(","):
        part = part.strip()
        if not part:
            continue
        bits = part.split(":")
        try:
            f, g = float(bits[0]), float(bits[1])
            q = float(bits[2]) if len(bits) > 2 else 1.0
        except (ValueError, IndexError):
            raise ValueError(
                f"BANDS: each band is Hz:dB or Hz:dB:Q, e.g. 3000:+2:1.5: {part}"
            ) from None
        if not (20 <= f <= 20000 and -24 <= g <= 24 and 0.1 <= q <= 10):
            raise ValueError(f"BANDS: 20-20000 Hz, -24 to 24 dB, Q 0.1-10: {part}")
        bands.append((f, g, q))
    return bands


def eq_chain(preset, bands, highpass, lowpass):
    steps = []
    if preset == "telephone":
        steps += ["highpass=f=300:p=2", "lowpass=f=3400:p=2"]
    if highpass:
        steps.append(f"highpass=f={highpass:g}:p=2")
    if lowpass:
        steps.append(f"lowpass=f={lowpass:g}:p=2")
    for f, g, q in EQ_PRESETS.get(preset, []) + bands:
        steps.append(f"equalizer=f={f:g}:t=q:w={q:g}:g={g:g}")
    return ",".join(steps) or "anull"


def read_mono(path, sr=SR, seconds=None):
    import numpy as np

    cmd = [
        "ffmpeg",
        "-hide_banner",
        "-nostdin",
        "-loglevel",
        "error",
        "-i",
        str(path),
        "-vn",
        "-map",
        "0:a:0",
    ]
    if seconds:
        cmd += ["-t", f"{seconds:.3f}"]
    raw = subprocess.run(
        [*cmd, "-ac", "1", "-ar", str(sr), "-f", "f32le", "-"],
        check=True,
        capture_output=True,
    ).stdout
    return np.frombuffer(raw, np.float32)


def spectrum_png(before, after, dest, label):
    """Average spectrum of the two files (first 60 s), log frequency, as a picture."""
    import numpy as np
    from PIL import Image, ImageDraw
    from scipy.signal import welch

    W, H, pad = 1200, 500, 60
    img = Image.new("RGB", (W, H), (22, 22, 26))
    d = ImageDraw.Draw(img)
    lo, hi = math.log10(20), math.log10(20000)
    x_of = lambda f: pad + (math.log10(f) - lo) / (hi - lo) * (W - 2 * pad)  # noqa: E731
    for f in (50, 100, 200, 500, 1000, 2000, 5000, 10000):
        x = x_of(f)
        d.line((x, pad, x, H - pad), fill=(50, 50, 58))
        d.text(
            (x - 12, H - pad + 8),
            f"{f // 1000}k" if f >= 1000 else str(f),
            fill=(150, 150, 160),
        )
    curves = []
    for path in (before, after):
        x = read_mono(path, seconds=60)
        if len(x) < 4096:
            return
        fr, p = welch(x, SR, nperseg=8192)
        keep = (fr >= 20) & (fr <= 20000)
        curves.append((fr[keep], 10 * np.log10(p[keep] + 1e-14)))
    top = max(c[1].max() for c in curves)
    for (fr, db), colour in zip(curves, ((140, 140, 150), (255, 190, 40))):
        pts = [
            (x_of(f), pad + (top - v) / 80 * (H - 2 * pad))
            for f, v in zip(fr, db)
            if top - v <= 80
        ]
        d.line(pts, fill=colour, width=2)
    d.text((pad, 20), f"{label}   grey: before   yellow: after", fill=(230, 230, 235))
    img.save(dest)


def eq(src, out):
    """Shapes the tone of each sound file or video.

    EQ=voice     a preset: voice (clearer speech), warm, bright, bass, demud (less boxy),
                 telephone (a narrow phone sound), flat (only BANDS)
    BANDS=       your own bands, Hz:dB:Q, comma between: BANDS=100:-3:1,3000:+2:1.5
    HIGHPASS=80  cut rumble under this many Hz (off when empty); LOWPASS= cut hiss over it
    Peaks a boost would push over -1 dBTP are held down; the level is not changed otherwise.
    Output: <name>_eq.wav (a video: <name>_eq.mp4) and <name>_eq_spectrum.png."""
    out = pathlib.Path(out)
    preset = os.environ.get("EQ", "voice").strip().lower() or "voice"
    if preset not in EQ_PRESETS:
        fail(f"EQ must be one of {', '.join(EQ_PRESETS)}: {preset}")
    try:
        bands = parse_bands(os.environ.get("BANDS", ""))
    except ValueError as e:
        fail(str(e))
    hp = (
        env_float("HIGHPASS", 80 if preset in ("voice", "demud") else 0, 0, 1000)
        or None
    )
    lp = env_float("LOWPASS", 0, 0, 20000) or None
    chain = eq_chain(preset, bands, hp, lp)
    for f in sound_inputs(src, ("_eq",)):
        t0 = time.time()
        dest = out_name(f, out, "eq")
        apply(
            f,
            chain
            + f",aresample=192000,alimiter=limit={LIMIT}:level=false:latency=1,aresample={SR}",
            dest,
        )
        spectrum_png(
            f, dest, out / f"{f.stem}_eq_spectrum.png", f"{f.name}  EQ={preset}"
        )
        print(f"{f.name}: EQ={preset}{' + ' + str(len(bands)) + ' band(s)' if bands else ''} -> {dest.name} "
              f"in {time.time() - t0:.0f}s", flush=True)  # fmt: skip


# ---------- compressor ----------

COMP_PRESETS = {  # threshold dB, ratio, attack ms, release ms, knee dB
    "voice": (-24, 3.5, 8, 160, 3),
    "music": (-18, 2.0, 25, 250, 4),
    "gentle": (-20, 1.8, 20, 300, 6),
    "heavy": (-30, 6.0, 3, 120, 2),
}


def compressor(src, out):
    """Brings loud and quiet parts closer together; the overall level is kept.

    PRESET=voice   voice, music, gentle or heavy (a radio sound); or set the parts:
    THRESHOLD=-24  dB where it starts; RATIO=3.5; ATTACK=8 and RELEASE=160 ms; KNEE=3 dB
    Output: <name>_comp.wav (a video: <name>_comp.mp4); the loudness range before and after
    is printed (smaller = more even)."""
    out = pathlib.Path(out)
    preset = os.environ.get("PRESET", "voice").strip().lower() or "voice"
    if preset not in COMP_PRESETS:
        fail(f"PRESET must be one of {', '.join(COMP_PRESETS)}: {preset}")
    th, ratio, att, rel, knee = COMP_PRESETS[preset]
    th = env_float("THRESHOLD", th, -60, 0)
    ratio = env_float("RATIO", ratio, 1, 20)
    att = env_float("ATTACK", att, 0.1, 500)
    rel = env_float("RELEASE", rel, 10, 3000)
    knee = env_float("KNEE", knee, 1, 8)
    comp = f"acompressor=threshold={th:g}dB:ratio={ratio:g}:attack={att:g}:release={rel:g}:knee={knee:g}:makeup=1"
    for f in sound_inputs(src, ("_comp",)):
        t0 = time.time()
        before = stats(f)
        if before[0] is None:
            print(f"{f.name}: silent, skipped", flush=True)
            continue
        mid = stats(f, comp)
        dest = out_name(f, out, "comp")
        apply(f, comp + "," + level_chain(mid[0], before[0]), dest)
        after = stats(dest)
        print(f"{f.name}: range {before[1]} -> {after[1]} LU, level kept at {after[0]} LUFS -> {dest.name} "
              f"in {time.time() - t0:.0f}s", flush=True)  # fmt: skip


# ---------- deesser ----------


def band_peaks(path, lo=5000, hi=10000):
    """The loudest 1% of 20 ms moments in the lo-hi band, in dB: how sharp the s sounds are."""
    import numpy as np
    from scipy.signal import butter, sosfilt

    x = read_mono(path, seconds=300)
    if len(x) < SR // 10:
        return None
    y = sosfilt(butter(4, [lo, hi], btype="band", fs=SR, output="sos"), x)
    n = SR // 50
    frames = y[: len(y) // n * n].reshape(-1, n)
    rms = np.sqrt((frames**2).mean(axis=1) + 1e-12)
    return float(20 * np.log10(np.percentile(rms, 99)))


def deesser(src, out):
    """Softens sharp s, ch and sh sounds in speech and singing.

    AMOUNT=0.6   how much (0-1)
    FREQ=0.5     where the s sounds sit (0-1: lower catches lower, duller hiss)
    Output: <name>_deess.wav (a video: <name>_deess.mp4); how much quieter the sharpest
    s sounds got is printed."""
    out = pathlib.Path(out)
    amount = env_float("AMOUNT", 0.6, 0, 1)
    freq = env_float("FREQ", 0.5, 0, 1)
    chain = f"deesser=i={amount:g}:m={min(1.0, 0.3 + amount * 0.6):.2f}:f={freq:g}"
    for f in sound_inputs(src, ("_deess",)):
        t0 = time.time()
        dest = out_name(f, out, "deess")
        apply(f, chain, dest)
        a, b = band_peaks(f), band_peaks(dest)
        change = (
            f"sharpest s sounds {b - a:+.1f} dB"
            if a is not None and b is not None
            else "too short to measure"
        )
        print(
            f"{f.name}: {change} -> {dest.name} in {time.time() - t0:.0f}s", flush=True
        )


# ---------- audioalign ----------

ALIGN_SR = 4000


def offset_of(ref, other, sr=ALIGN_SR, most=None):
    """(seconds `other` starts after `ref`, confidence 0-1) by cross-correlating the two."""
    import numpy as np
    from scipy.signal import correlate

    a = ref - ref.mean()
    b = other - other.mean()
    a /= np.abs(a).max() + 1e-9
    b /= np.abs(b).max() + 1e-9
    c = correlate(a, b, mode="full", method="fft")
    lags = np.arange(-len(b) + 1, len(a))
    if most is not None:
        keep = np.abs(lags) <= most * sr
        c, lags = c[keep], lags[keep]
    c = np.abs(c)
    i = int(c.argmax())
    peak = c[i]
    away = np.concatenate([c[: max(0, i - sr // 10)], c[i + sr // 10 :]])
    second = away.max() if len(away) else 0.0
    confidence = float(max(0.0, min(1.0, 1 - second / (peak + 1e-9)) * 2))
    return lags[i] / sr, min(1.0, confidence)


def local_offset(ref, other, coarse, at, span=60.0, slack=5.0):
    """(offset at ref time `at`, how sure): a window of the reference against the part of
    `other` that `coarse` says matches it, with `slack` seconds either way."""
    ra = read_mono_window(ref, at, span)
    rb = read_mono_window(other, at - coarse - slack, span + 2 * slack)
    lag, sure = offset_of(ra, rb, most=2 * slack)
    return coarse + lag + slack, sure  # rb began `slack` s before the matching part


def timeline(points):
    """(a, k) with ref_time = a + k * other_time from two (ref time, offset) points,
    where offset = ref time - other time; one point gives k = 1."""
    (s0, o0) = points[0]
    if len(points) < 2:
        return o0, 1.0
    (s1, o1) = points[-1]
    u0, u1 = s0 - o0, s1 - o1
    k = (s1 - s0) / (u1 - u0) if u1 != u0 else 1.0
    return s0 - k * u0, k


def audioalign(src, out):
    """Lines up recordings of the same moment: a camera and a recorder, several mics.

    The first video (or REF=name) is the timeline. Every other file is shifted to it:
    <name>_aligned.wav, the same length as the reference. align.txt lists each offset.
    When the reference is a video, <video>_synced.mp4 gets the recorder's sound (the first
    other file, or SOUND=name) in place of the camera's: the picture is copied as it is.
    Long recordings (over 4 minutes) are measured at the start and the end; a recorder whose
    clock runs a little fast or slow is stretched to match (DRIFT=0 to leave it).
    MAX=600   seconds of each file compared for the first rough match (60-3600)"""
    out = pathlib.Path(out)
    files = sound_inputs(src, ("_aligned", "_synced"))
    if len(files) < 2:
        fail("audioalign: push at least two recordings of the same moment")
    ref_name = os.environ.get("REF", "").strip()
    if ref_name:
        refs = [f for f in files if f.name == ref_name]
        if not refs:
            fail(f"REF={ref_name} is not in the project")
        ref = refs[0]
    else:
        ref = next((f for f in files if has_video(f)), files[0])
    most = env_float("MAX", 600, 60, 3600)
    drift_on = os.environ.get("DRIFT", "1") != "0"
    t0 = time.time()
    ref_len = duration(ref)
    a = read_mono(ref, ALIGN_SR, most)
    rows = ["file\tstarts at s\tsure\tdrift ms", f"{ref.name}\t0.000\t(reference)\t"]
    done = {}
    for f in files:
        if f == ref:
            continue
        coarse, sure = offset_of(a, read_mono(f, ALIGN_SR, most), most=most)
        flen = duration(f)
        # the overlap of the two, in reference time
        lo, hi = max(0.0, coarse), min(ref_len, coarse + flen)
        points = []
        if hi - lo > 80 and sure >= 0.2:
            first, sure1 = local_offset(ref, f, coarse, lo + 5)
            if sure1 >= 0.3:
                points.append((lo + 5 + 30, first))
            if drift_on and hi - lo > 240:
                last, sure2 = local_offset(ref, f, first if points else coarse, hi - 70)
                if sure2 >= 0.3 and points:
                    points.append((hi - 70 + 30, last))
        start, k = timeline(points or [(0.0, coarse)])
        drift_ms = (k - 1) * flen * 1000
        if abs(drift_ms) < 20:
            k = 1.0
            start = points[0][1] if points else coarse
        dest = out / f"{f.stem}_aligned.wav"
        stretch = f"atempo={1 / k:.7f}," if k != 1.0 else ""
        shift = (
            f"adelay={round(start * 1000)}:all=1"
            if start >= 0
            else f"atrim=start={-start:.4f},asetpts=N/SR/TB"
        )
        run("-i", f, "-map", "0:a:0", "-af", f"{stretch}{shift},apad,atrim=0:{ref_len:.3f}", "-ar", SR,
            "-c:a", "pcm_s24le", dest)  # fmt: skip
        done[f.name] = dest
        word = (
            "yes" if sure >= 0.5 else ("maybe" if sure >= 0.2 else "NO: check by ear")
        )
        rows.append(f"{f.name}\t{start:+.3f}\t{word} ({sure:.2f})\t{drift_ms:+.0f}")
        fix = (
            f", drift {drift_ms:+.0f} ms over its length (stretched)"
            if k != 1.0
            else ""
        )
        print(
            f"{f.name}: starts at {start:+.3f}s on {ref.name}'s timeline (sure: {word}){fix}",
            flush=True,
        )
    (out / "align.txt").write_text("\n".join(rows) + "\n", encoding="utf-8")
    if has_video(ref):
        name = os.environ.get("SOUND", "").strip() or next(iter(done))
        if name not in done:
            fail(f"SOUND={name} is not one of the other files: {', '.join(done)}")
        synced = out / f"{ref.stem}_synced{video_suffix(ref)}"
        run("-i", ref, "-i", done[name], "-map", "0:v:0", "-map", "1:a:0", "-c:v", "copy",
            *sound_codec(synced), "-shortest", synced)  # fmt: skip
        print(
            f"{synced.name}: the picture of {ref.name} with the sound of {name}",
            flush=True,
        )
    print(f"done in {time.time() - t0:.0f}s", flush=True)


def read_mono_window(path, start, seconds, sr=ALIGN_SR):
    import numpy as np

    raw = subprocess.run(
        ["ffmpeg", "-hide_banner", "-nostdin", "-loglevel", "error", "-ss", f"{max(0.0, start):.3f}", "-i", str(path),
         "-t", f"{seconds - max(0.0, -start):.3f}", "-vn", "-map", "0:a:0", "-ac", "1", "-ar", str(sr), "-f", "f32le", "-"],
        check=True, capture_output=True,
    ).stdout  # fmt: skip
    x = np.frombuffer(raw, np.float32).copy()
    if start < 0:  # the window began before the file: pad its front
        x = np.concatenate([np.zeros(round(-start * sr), np.float32), x])
    return x


# ---------- foley ----------


def parse_cues(text):
    """`2.5 | door.wav | gain=-3 | pan=0.4` per line -> [(time, file, gain, pan)]."""
    cues = []
    for n, line in enumerate(text.splitlines(), 1):
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        parts = [p.strip() for p in line.split("|")]
        where = f"line {n}"
        if len(parts) < 2:
            raise ValueError(f"{where}: give a time and a file: 2.5 | door.wav")
        try:
            at = float(parts[0])
        except ValueError:
            raise ValueError(f"{where}: the time must be seconds: {parts[0]}") from None
        if at < 0:
            raise ValueError(f"{where}: the time must be 0 or more")
        spec = options(parts[2:], ("gain", "pan"), where)
        cues.append(
            (
                at,
                parts[1],
                number(spec, "gain", 0.0, -60, 24, where),
                number(spec, "pan", 0.0, -1, 1, where),
            )
        )
    return sorted(cues)


def foley(src, out):
    """Lays sounds on each video at set times, under its own sound.

    <name>_foley.txt, a sound a line: `2.5 | door.wav | gain=-3 | pan=0.4` (seconds, a sound
    file in the project, dB, -1 left to 1 right). AUTO=cuts also puts WHOOSH (a sound file in
    the project, default whoosh.wav) at every cut found in the video (prod ai scenes).
    Make sounds with prod sfx (free) or prod ai sfx (paid, fitted to the video).
    Output: <name>_foley.mp4 (the picture copied) and <name>_foley.txt as used."""
    out = pathlib.Path(out)
    src = pathlib.Path(src)
    project = src if src.is_dir() else src.parent
    auto = os.environ.get("AUTO", "").strip().lower()
    if auto not in ("", "cuts"):
        fail(f"AUTO must be cuts or empty: {auto}")
    whoosh = os.environ.get("WHOOSH", "whoosh.wav").strip()
    done = 0
    for f in inputs(src, VIDEO):
        if f.stem.endswith("_foley"):
            continue
        spec = project / f"{f.stem}_foley.txt"
        try:
            cues = (
                parse_cues(spec.read_text(encoding="utf-8")) if spec.is_file() else []
            )
        except ValueError as e:
            fail(f"{spec.name}: {e}")
        if auto == "cuts":
            import prod_vfx

            if not (project / whoosh).is_file():
                fail(f"AUTO=cuts needs {whoosh} in the project (or WHOOSH=<file>)")
            length = duration(f)
            parts = prod_vfx.scene_list(prod_vfx.cut_times(f, 0.3), length, 1.0)
            cues += [(max(0.0, a - 0.25), whoosh, -6.0, 0.0) for a, _b in parts[1:]]
            cues.sort()
        if not cues:
            continue
        t0 = time.time()
        for _at, name, _g, _p in cues:
            if not (project / name).is_file():
                fail(f"{f.name}: {name} is not in the project")
        names = sorted({c[1] for c in cues})
        index = {n: i + 1 for i, n in enumerate(names)}
        length = duration(f)
        has_sound = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "a", "-show_entries", "stream=index",
                                    "-of", "csv=p=0", str(f)], capture_output=True, text=True, check=True).stdout.strip()  # fmt: skip
        g = [f"[0:a:0]aformat=sample_rates={SR}:channel_layouts=stereo,apad[base]" if has_sound
             else f"anullsrc=r={SR}:cl=stereo,atrim=0:{length:.3f}[base]"]  # fmt: skip
        uses = {}
        for at, name, _g, _p in cues:
            uses[name] = uses.get(name, 0) + 1
        for name in names:
            g.append(f"[{index[name]}:a:0]aformat=sample_rates={SR}:channel_layouts=stereo,asplit={uses[name]}"
                     + "".join(f"[s{index[name]}_{k}]" for k in range(uses[name])))  # fmt: skip
        seen, labels = {}, []
        for i, (at, name, gain, pan) in enumerate(cues):
            k = seen.get(name, 0)
            seen[name] = k + 1
            left, right = min(1.0, 1 - pan), min(1.0, 1 + pan)
            ms = round(at * 1000)
            g.append(f"[s{index[name]}_{k}]volume={gain:.2f}dB,pan=stereo|c0={left:.3f}*c0|c1={right:.3f}*c1,"
                     f"adelay={ms}|{ms}[c{i}]")  # fmt: skip
            labels.append(f"[c{i}]")
        g.append(f"[base]{''.join(labels)}amix=inputs={len(labels) + 1}:normalize=0:duration=first,"
                 f"alimiter=limit={LIMIT}:level=false:latency=1[a]")  # fmt: skip
        dest = out / f"{f.stem}_foley{video_suffix(f)}"
        args = [a for n in names for a in ("-i", project / n)]
        run("-i", f, *args, "-filter_complex", ";".join(g), "-map", "0:v:0", "-map", "[a]", "-c:v", "copy",
            *sound_codec(dest), "-t", f"{length:.3f}", dest)  # fmt: skip
        (out / f"{f.stem}_foley.txt").write_text(
            "".join(
                f"{at:.2f} | {name} | gain={gain:g} | pan={pan:g}\n"
                for at, name, gain, pan in cues
            ),
            encoding="utf-8",
        )
        done += 1
        print(
            f"{f.name}: {len(cues)} sound(s) laid -> {dest.name} in {time.time() - t0:.0f}s",
            flush=True,
        )
    if not done:
        fail(
            "foley: no video has a <name>_foley.txt beside it (or use AUTO=cuts with a whoosh.wav)"
        )
