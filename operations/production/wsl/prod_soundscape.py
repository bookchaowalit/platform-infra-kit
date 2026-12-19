"""prod-ai soundscape: an ambience bed of any length that loops without a seam (free, CPU).

Made from built-in sounds drawn by numbers (rain, wind, ocean, stream, fire, night,
city, room) and from sound files in the project: beds that loop, and one-shots (a bird,
a car horn) scattered at random times and places. Synthetic sounds are simple: for a real
place, push real recordings and lay them here.

SCENE=rain,wind      built-in sounds to use when there is no soundscape.txt
soundscape.txt, a layer a line:
    rain                         a built-in sound
    wind | gain=-8
    cafe.wav | gain=-12          a file: looped under everything
    bird.wav | every=5-12 | gain=-10 | pan=random    a file: once every 5-12 s at random
SECONDS=60   length (5-3600)
LUFS=-24     loudness of the bed (ambience sits under speech and music)
SEED=1       another number gives other random times and drops
LOOP=1       the end fades into the start so it loops without a click (0: plain ending)
Output: soundscape.wav (stereo, 24-bit), soundscape.mp3 and soundscape.txt (the layers).
"""

import os
import pathlib
import subprocess
import sys
import tempfile
import time

from prod_ai import AUDIO
from prod_gen import env_float

SR = 48000
BUILT_IN = ("rain", "wind", "ocean", "stream", "fire", "night", "city", "room")
KEYS = ("gain", "every", "pan")


def fail(msg):
    sys.exit(msg)


def parse(text):
    """[(name, gain dB, every (lo, hi) or None, pan float or 'random')]; ValueError names the line."""
    layers = []
    for n, line in enumerate(text.splitlines(), 1):
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        parts = [p.strip() for p in line.split("|")]
        where = f"line {n}"
        spec = {}
        for p in parts[1:]:
            k, eq, v = p.partition("=")
            if not eq or k.strip().lower() not in KEYS:
                raise ValueError(f"{where}: '{p}' is not one of {', '.join(KEYS)}=...")
            spec[k.strip().lower()] = v.strip()
        name = parts[0]
        if "." not in name and name.lower() not in BUILT_IN:
            raise ValueError(
                f"{where}: {name} is not a built-in sound ({', '.join(BUILT_IN)}) or a file"
            )
        try:
            gain = float(spec.get("gain", "0"))
        except ValueError:
            raise ValueError(f"{where}: gain must be dB: {spec['gain']}") from None
        every = None
        if spec.get("every"):
            try:
                lo, hi = (float(v) for v in spec["every"].split("-"))
            except ValueError:
                raise ValueError(
                    f"{where}: every must be min-max seconds: {spec['every']}"
                ) from None
            if not 0.2 <= lo <= hi:
                raise ValueError(f"{where}: every needs 0.2 <= min <= max")
            every = (lo, hi)
            if "." not in name:
                raise ValueError(
                    f"{where}: every is for a sound file (a one-shot), not {name}"
                )
        pan = spec.get("pan", "0").lower()
        if pan != "random":
            try:
                pan = float(pan)
            except ValueError:
                raise ValueError(
                    f"{where}: pan must be -1 to 1 or random: {pan}"
                ) from None
            if not -1 <= pan <= 1:
                raise ValueError(f"{where}: pan must be -1 to 1")
        layers.append((name.lower() if "." not in name else name, gain, every, pan))
    if not layers:
        raise ValueError("no layers")
    return layers


# ---------- built-in sounds (stereo float32, n samples) ----------


def colored(rng, n, kind):
    """White, pink or brown noise, scaled to about +-1."""
    import numpy as np

    w = rng.standard_normal(n).astype(np.float32)
    if kind == "white":
        x = w
    elif kind == "brown":
        x = np.cumsum(w)
        k = SR // 2  # take away a half-second moving average: it would wander off
        c = np.concatenate([[0.0], np.cumsum(x, dtype=np.float64)])
        lo = np.clip(np.arange(n) - k // 2, 0, n)
        hi = np.clip(np.arange(n) + k // 2, 0, n)
        x = x - ((c[hi] - c[lo]) / np.maximum(hi - lo, 1)).astype(np.float32)
    else:  # pink: white shaped by 1/f in the frequency domain
        spec = np.fft.rfft(w)
        f = np.arange(len(spec), dtype=np.float32)
        f[0] = 1
        x = np.fft.irfft(spec / np.sqrt(f), n)
    return (x / (np.abs(x).max() + 1e-9)).astype(np.float32)


def filt(x, kind, freq, order=2):
    from scipy.signal import butter, sosfilt

    return sosfilt(butter(order, freq, btype=kind, fs=SR, output="sos"), x).astype(
        "float32"
    )


def slow(rng, n, rate, lo, hi):
    """A smooth random curve between lo and hi changing about `rate` times a second."""
    import numpy as np

    k = max(2, int(n / SR * rate) + 2)
    pts = rng.uniform(lo, hi, k)
    return np.interp(np.arange(n), np.linspace(0, n, k), pts).astype(np.float32)


def stereo(rng, mono_a, mono_b=None):
    import numpy as np

    b = mono_a if mono_b is None else mono_b
    return np.stack([mono_a, b], axis=1)


def drops(rng, n, per_second, length_ms, band):
    """Short decaying bursts (rain drops, crackles) at random times and sides."""
    import numpy as np

    out = np.zeros((n, 2), np.float32)
    count = int(n / SR * per_second)
    m = int(SR * length_ms / 1000)
    env = np.exp(-np.linspace(0, 6, m)).astype(np.float32)
    burst = filt(rng.standard_normal(m * 8).astype(np.float32), "band", band)[:m] * env
    burst /= np.abs(burst).max() + 1e-9
    for t in rng.integers(0, max(1, n - m), count):
        amp = rng.uniform(0.2, 1.0)
        p = rng.uniform(-1, 1)
        out[t : t + m, 0] += burst * amp * min(1, 1 - p)
        out[t : t + m, 1] += burst * amp * min(1, 1 + p)
    return out


def built_in(name, n, rng):
    import numpy as np

    if name == "rain":
        hiss = filt(colored(rng, n, "pink"), "high", 600)
        bed = stereo(rng, hiss, filt(colored(rng, n, "pink"), "high", 600)) * 0.5
        return bed + drops(rng, n, 60, 25, [1500, 7000]) * 0.35
    if name == "wind":
        sides = []
        for _ in range(2):
            x = colored(rng, n, "brown")
            gust = slow(rng, n, 0.15, 0.25, 1.0)
            sides.append(filt(x, "low", 900) * gust)
        return stereo(rng, *sides)
    if name == "ocean":
        sides = []
        for _ in range(2):
            x = filt(colored(rng, n, "pink"), "low", 2500)
            t = np.arange(n) / SR
            period = rng.uniform(7, 11)
            wave = (0.5 - 0.5 * np.cos(2 * np.pi * t / period + rng.uniform(0, 6))) ** 2
            sides.append(x * (0.15 + 0.85 * wave.astype(np.float32)))
        return stereo(rng, *sides)
    if name == "stream":
        sides = []
        for _ in range(2):
            x = filt(colored(rng, n, "white"), "band", [400, 3000])
            bubbles = slow(rng, n, 18, 0.3, 1.0)
            sides.append(x * bubbles)
        return stereo(rng, *sides) * 0.8
    if name == "fire":
        rumble = filt(colored(rng, n, "brown"), "low", 300)
        return stereo(rng, rumble) * 0.6 + drops(rng, n, 6, 8, [800, 6000]) * 0.7
    if name == "night":
        t = np.arange(n) / SR
        out = stereo(rng, filt(colored(rng, n, "pink"), "low", 1500) * 0.08)
        for _ in range(
            4
        ):  # crickets: chirps of a high tone, each at its own rate and place
            freq, rate, p = (
                rng.uniform(4000, 5200),
                rng.uniform(2.0, 3.5),
                rng.uniform(-0.8, 0.8),
            )
            gate = (np.sin(2 * np.pi * rate * t + rng.uniform(0, 6)) > 0.6) * (
                np.sin(2 * np.pi * 30 * t) > 0
            )
            chirp = (np.sin(2 * np.pi * freq * t) * gate).astype(np.float32) * 0.12
            out[:, 0] += chirp * min(1, 1 - p)
            out[:, 1] += chirp * min(1, 1 + p)
        return out
    if name == "city":
        hum = filt(colored(rng, n, "brown"), "low", 250)
        out = stereo(rng, hum, filt(colored(rng, n, "brown"), "low", 250)) * 0.7
        count = max(1, int(n / SR / 8))
        for start in rng.integers(
            0, max(1, n - 5 * SR), count
        ):  # a car passing: a swell left to right
            m = int(rng.uniform(3, 5) * SR)
            m = min(m, n - start)
            env = np.hanning(m).astype(np.float32)
            car = (
                filt(rng.standard_normal(m).astype(np.float32), "band", [150, 1200])
                * env
                * 0.5
            )
            pan = np.linspace(-1, 1, m) * (1 if rng.random() > 0.5 else -1)
            out[start : start + m, 0] += car * np.minimum(1, 1 - pan)
            out[start : start + m, 1] += car * np.minimum(1, 1 + pan)
        return out
    if name == "room":
        return (
            stereo(
                rng,
                filt(colored(rng, n, "brown"), "low", 4000),
                filt(colored(rng, n, "brown"), "low", 4000),
            )
            * 0.3
        )
    raise ValueError(name)


# ---------- files ----------


def read_file(path):
    import numpy as np

    raw = subprocess.run(
        ["ffmpeg", "-hide_banner", "-nostdin", "-loglevel", "error", "-i", str(path), "-vn", "-map", "0:a:0",
         "-ac", "2", "-ar", str(SR), "-f", "f32le", "-"],
        check=True, capture_output=True,
    ).stdout  # fmt: skip
    return np.frombuffer(raw, np.float32).reshape(-1, 2).copy()


def loop_to(x, n):
    import numpy as np

    if len(x) == 0:
        return np.zeros((n, 2), np.float32)
    reps = -(-n // len(x))
    return np.tile(x, (reps, 1))[:n]


def scatter(clip, n, every, pan, rng):
    import numpy as np

    out = np.zeros((n, 2), np.float32)
    t = rng.uniform(0, every[1]) * SR
    while t < n:
        s = int(t)
        m = min(len(clip), n - s)
        p = rng.uniform(-0.9, 0.9) if pan == "random" else pan
        out[s : s + m, 0] += clip[:m, 0] * min(1, 1 - p)
        out[s : s + m, 1] += clip[:m, 1] * min(1, 1 + p)
        t += rng.uniform(*every) * SR
    return out


def rms_db(x):
    import numpy as np

    return float(20 * np.log10(np.sqrt((x.astype("float64") ** 2).mean()) + 1e-12))


def seamless(x, fade):
    """The last `fade` samples crossfaded into the first, then cut off: loops without a click."""
    import numpy as np

    if fade <= 0 or len(x) <= 2 * fade:
        return x
    a = np.linspace(0, 1, fade, dtype=np.float32)[:, None]
    head = x[:fade] * a + x[-fade:] * (1 - a)
    return np.concatenate([head, x[fade:-fade]])


def soundscape(src, out):
    import numpy as np

    from prod_audiofx import level_chain, mp3, run, stats

    out = pathlib.Path(out)
    src = pathlib.Path(src)
    project = src if src.is_dir() else src.parent
    seconds = env_float("SECONDS", 60, 5, 3600)
    target = env_float("LUFS", -24, -40, -12)
    seed = int(env_float("SEED", 1, 0, 1_000_000))
    loop = os.environ.get("LOOP", "1") != "0"
    spec = project / "soundscape.txt"
    try:
        if spec.is_file():
            layers = parse(spec.read_text(encoding="utf-8"))
        else:
            scene = os.environ.get("SCENE", "").strip()
            if not scene:
                fail(
                    f"soundscape: push a soundscape.txt or set SCENE=rain,wind ({', '.join(BUILT_IN)})"
                )
            layers = parse("\n".join(s.strip() for s in scene.split(",")))
    except ValueError as e:
        fail(f"soundscape: {e}")
    t0 = time.time()
    rng = np.random.default_rng(seed)
    fade = int(min(3.0, seconds / 6) * SR) if loop else 0
    n = int(seconds * SR) + fade
    total = np.zeros((n, 2), np.float32)
    for name, gain, every, pan in layers:
        if "." in name:
            p = project / name
            if not p.is_file() or p.suffix.lower() not in AUDIO:
                fail(f"soundscape: {name} is not a sound file in the project")
            clip = read_file(p)
            if every:
                layer = scatter(clip, n, every, pan, rng)
            else:  # the file's own end crossfaded into its start, so each repeat joins smoothly
                layer = loop_to(seamless(clip, min(SR // 2, len(clip) // 4)), n)
            if not every and pan != 0 and pan != "random":
                layer[:, 0] *= min(1, 1 - pan)
                layer[:, 1] *= min(1, 1 + pan)
        else:
            layer = built_in(name, n, rng)
            layer *= 10 ** (
                (-20 - rms_db(layer)) / 20
            )  # every built-in starts at the same level
        total += layer * 10 ** (gain / 20)
    total = seamless(total, fade)
    with_name = out / "soundscape.wav"
    with tempfile.TemporaryDirectory() as tmp:
        raw = pathlib.Path(tmp) / "raw.wav"
        run(
            "-f",
            "f32le",
            "-ar",
            SR,
            "-ac",
            2,
            "-i",
            "-",
            "-c:a",
            "pcm_f32le",
            raw,
            data=total.astype(np.float32).tobytes(),
        )
        level = stats(raw)[0]
        run(
            "-i", raw, "-af", level_chain(level, target), "-c:a", "pcm_s24le", with_name
        )
    mp3(with_name, out / "soundscape.mp3")
    lines = [
        f"{name}\tgain {gain:g} dB"
        + (f"\tevery {every[0]:g}-{every[1]:g} s" if every else "")
        for name, gain, every, _p in layers
    ]
    (out / "soundscape.txt").write_text(
        "\n".join(lines)
        + f"\nlength {seconds:g} s, seed {seed}, loops: {'yes' if loop else 'no'}\n",
        encoding="utf-8",
    )
    print(f"soundscape: {len(layers)} layer(s), {seconds:g}s{' looping' if loop else ''} -> soundscape.wav, "
          f"soundscape.mp3 in {time.time() - t0:.0f}s", flush=True)  # fmt: skip
