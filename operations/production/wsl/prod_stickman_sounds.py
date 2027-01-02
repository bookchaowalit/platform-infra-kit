"""The sound effects of prod ai stickman: made here by plain sums, so they are ours and free to use.

cues(shot) is what the moves of a shot sound like; mix(...) lays every cue of the story in one file."""

import math

import prod_stickman_moves as moves

RATE = 48000
NAMES = ("step", "thud", "whoosh", "pop", "ding", "keys", "sip", "bite", "boing", "cash", "sad", "tada",
         "engine", "motor", "brake", "horn", "bell", "waves", "birds", "rails",
         "clap", "rain", "wind", "thunder", "bark", "meow", "cluck", "moo", "trumpet",
         "splash", "boom", "crackle", "shimmer", "crash", "zap",
         "creak", "whisper", "heart", "laugh", "knock", "breath", "lid")  # fmt: skip
FLASH, EVERY = 0.7, 3.9  # the first lightning of a storm, and one after so many seconds
AROUND = {  # what a place sounds like: name, dB, one every so many seconds
    "beach": ("waves", -16, 3.0),
    "park": ("birds", -20, 2.3),
    "road": ("birds", -23, 2.9),
    "curve": ("birds", -22, 2.6),
    "train": ("rails", -17, 1.1),
    "forest": ("wind", -19, 2.6),
    "ruin_yard": ("wind", -18, 2.6),
    "ruin": ("wind", -25, 2.6),
    "doorstep": ("wind", -20, 2.6),
}


WEATHER = {  # the same for the weather
    "rain": ("rain", -15, 1.8),
    "storm": ("rain", -11, 1.8),
    "wind": ("wind", -14, 2.6),
}


def repeated(start, every, end):
    out = []
    while start < end - 0.05:
        out.append(start)
        start += every
    return out


def cues(shot):
    """[(second of the shot, name, dB)] of its moves, signs and zoom."""
    out, acts = [], shot["do"]
    for i, a in enumerate(acts):
        end = acts[i + 1]["at"] if i + 1 < len(acts) else shot["seconds"]
        t, move = a["at"], a["move"]
        said = {
            "walk": [(x, "step", -8) for x in repeated(t + 0.02, 0.5, end)],
            "run": [(x, "step", -5) for x in repeated(t + 0.02, 0.5 / 1.7, end)],
            "cheer": [(x, "pop", -9) for x in repeated(t + 0.15, 0.62, end)],
            "shock": [(t + 0.2, "boing", -3)],
            "sit": [(t + 0.58, "thud", -9)],
            "fall": [(t, "whoosh", -4), (t + moves.LANDS, "thud", 0)],
            "type": [(x + 0.04 * math.sin(41 * x), "keys", -9) for x in repeated(t + 0.35, 0.13, end)],
            "drink": [(x, "sip", -5) for x in repeated(t + 0.75, 2.4, end)],
            "eat": [(x, "bite", -4) for x in repeated(t + 0.6, 1.7, end)],
            "give": [(t + 0.05, "whoosh", -12)],
            "take": [(t + moves.TAKEN, "pop", -6)],
            "clap": [(x, "clap", -7) for x in repeated(t + 0.37, 0.25, end) if a.get("hold") not in moves.BOTH],
            "jump": [(x, "whoosh", -14) for x in repeated(t + 0.24, 1.0, end)] + [(x, "thud", -11) for x in repeated(t + 0.6, 1.0, end)],
            "facepalm": [(t + 0.42, "clap", -8)],
            "punch": [(x, "whoosh", -9) for x in repeated(t + 0.24, 0.75, end)] + [(x, "whoosh", -9) for x in repeated(t + 0.59, 0.75, end)],
            "kick": [(x, "whoosh", -7) for x in repeated(t + 0.3, 1.2, end)],
        }.get(move, [])  # fmt: skip
        out += [c for c in said if c[0] < end]  # a move cut short does not land
        if a.get("fx") in ("exclaim", "question") and move != "shock":
            out.append((t + 0.03, "ding", -6))
    if shot.get("zoom") is not None:
        out.append((max(0.0, shot["zoom"] - 0.03), "whoosh", -3))
    return [(t, n, db) for t, n, db in out if t < shot["seconds"] - 0.02]


def around(place, seconds, weather=None, shut=False):
    out = []
    for row in (AROUND.get(place), WEATHER.get(weather)):
        if row and not (row[0] == "birds" and weather):  # they hide
            out += [(t, row[0], row[1]) for t in repeated(0.0, row[2], seconds)]
    if place == "ruin" and not shut:  # a door that nobody opened
        out += [(t, "creak", -20) for t in repeated(1.2, 6.7, seconds - 1.0)]
    if weather == "storm":
        out += [(t, "wind", -19) for t in repeated(0.4, 2.6, seconds)]
        # after each flash (prod_stickman_weather.py)
        out += [(t, "thunder", -5) for t in repeated(FLASH + 0.35, EVERY, seconds)]
    return out


def made(name, turn=0):
    """One effect as samples, its peak at 0.5. turn: another take, so that steps differ a little."""
    import numpy as np

    rng = np.random.default_rng(NAMES.index(name) * 100 + turn % 5)

    def time(long):
        return np.arange(int(long * RATE)) / RATE

    def tone(freq, t):  # freq may change along t
        return np.sin(2 * np.pi * np.cumsum(np.broadcast_to(freq, t.shape)) / RATE)

    def noise(t, low, high):
        f = np.fft.rfft(rng.standard_normal(len(t)))
        hz = np.fft.rfftfreq(len(t), 1 / RATE)
        x = np.fft.irfft(f * np.exp(-((np.log(np.maximum(hz, 1) / math.sqrt(low * high)) / math.log(high / low)) ** 2) * 2), len(t))  # fmt: skip
        return x / np.abs(x).max()

    if name == "step":
        t = time(0.14)
        x = tone(95 + rng.uniform(-10, 10), t) * np.exp(-t * 45) + 0.5 * noise(t, 300, 1800) * np.exp(-t * 60)  # fmt: skip
    elif name == "thud":
        t = time(0.45)
        x = tone(55 + 70 * np.exp(-t * 22), t) * np.exp(-t * 11) + 0.4 * noise(t, 120, 900) * np.exp(-t * 28)  # fmt: skip
    elif name == "whoosh":
        t = time(0.34)
        x = noise(t, 500, 3500) * np.sin(np.pi * t / 0.34) ** 2
    elif name == "pop":
        t = time(0.11)
        x = tone(380 + 5200 * t, t) * np.exp(-t * 32)
    elif name == "ding":
        t = time(0.9)
        x = (tone(1318, t) + 0.5 * tone(2637, t) + 0.25 * tone(3951, t)) * np.exp(
            -t * 6
        )
    elif name == "keys":
        t = time(0.045)
        x = noise(t, 1500, 6000) * np.exp(-t * 130) + 0.3 * tone(210, t) * np.exp(-t * 90)  # fmt: skip
    elif name == "sip":
        t = time(0.5)
        x = noise(t, 1800, 5500) * np.sin(np.pi * t / 0.5) * (0.55 + 0.45 * np.sin(2 * np.pi * (24 + 14 * t) * t))  # fmt: skip
    elif name == "bite":
        t = time(0.2)
        x = noise(t, 700, 4500) * (np.exp(-t * 40) + 0.6 * np.exp(-(((t - 0.07) * 70) ** 2)))  # fmt: skip
    elif name == "boing":
        t = time(0.75)
        x = tone(190 + 130 * np.exp(-t * 2.5) + 60 * np.exp(-t * 3) * np.sin(2 * np.pi * 15 * t), t) * np.exp(-t * 4.5)  # fmt: skip
        x += 0.35 * tone(2 * (190 + 130 * np.exp(-t * 2.5)), t) * np.exp(-t * 7)
    elif name == "cash":
        t = time(0.9)
        ring = np.where(t > 0.12, np.exp(-np.maximum(t - 0.12, 0) * 6), 0)
        x = 0.6 * noise(t, 2000, 7000) * np.exp(-t * 45) + (tone(2093, t) + 0.7 * tone(3136, t)) * 0.6 * ring  # fmt: skip
    elif name == "sad":  # three notes down, the last one long
        parts = []
        for hz, long in ((311, 0.32), (294, 0.32), (277, 0.95)):
            t = time(long)
            wave = tone(hz * (1 + 0.012 * np.sin(2 * np.pi * 5.5 * t)), t)
            parts.append(np.tanh(2.2 * wave) * np.minimum(1, t * 40) * np.minimum(1, (long - t) * 14))  # fmt: skip
        x = np.concatenate(parts)
    elif name in (
        "engine",
        "motor",
    ):  # 1.2 s that fade into the next, begun every 0.9 s
        t = time(1.2)
        hz, rough = (62, 0.25) if name == "engine" else (104, 0.45)
        hz = hz * (1 + 0.02 * np.sin(2 * np.pi * 1.7 * t))
        x = sum(tone(hz * k, t) / k for k in (1, 2, 3, 4, 6))
        x = np.tanh(x * (1 + rough * np.sin(2 * np.pi * (11 if name == "engine" else 26) * t)))  # fmt: skip
        x = (x + 0.25 * noise(t, 200, 1500)) * np.minimum(1, t / 0.3) * np.minimum(1, (1.2 - t) / 0.3)  # fmt: skip
    elif name == "brake":
        t = time(0.5)
        x = (0.5 * tone(1500 - 500 * t, t) + noise(t, 900, 4000)) * np.sin(np.pi * t / 0.5) ** 1.5  # fmt: skip
    elif name == "horn":
        t = time(0.5)
        x = np.tanh(1.5 * (tone(415, t) + tone(523, t))) * np.minimum(1, t * 60) * np.minimum(1, (0.5 - t) * 30)  # fmt: skip
    elif name == "bell":
        t = time(0.7)
        x = (tone(2350, t) + 0.5 * tone(3900, t)) * (np.exp(-t * 16) + np.where(t > 0.16, np.exp(-np.maximum(t - 0.16, 0) * 7), 0))  # fmt: skip
    elif name == "waves":
        t = time(3.6)
        x = noise(t, 250, 2600) * np.sin(np.pi * t / 3.6) ** 2
    elif name == "birds":
        t = time(1.0)
        x = np.zeros(len(t))
        for at in rng.uniform(0, 0.75, 4):
            near = np.exp(-(((t - at - 0.06) / 0.035) ** 2))
            x += near * tone(
                rng.uniform(2800, 4200) + 900 * np.sin(2 * np.pi * 9 * t), t
            )
    elif name == "rails":
        t = time(0.5)
        x = sum(np.exp(-np.abs(t - at) * 55) * noise(t, 90, 900) for at in (0.05, 0.2))
    elif name == "clap":
        t = time(0.16)
        x = noise(t, 700, 3800) * (
            np.exp(-t * 60) + 0.5 * np.exp(-np.abs(t - 0.012) * 220)
        )
    elif name == "rain":  # 2.4 s that fade into the next, begun every 1.8 s
        t = time(2.4)
        x = noise(t, 900, 9000) + 0.35 * noise(t, 200, 900)
        for at in rng.uniform(0, 2.3, 60):
            i = int(at * RATE)
            drop = np.exp(-np.arange(480) / 60) * rng.uniform(0.3, 1.0)
            x[i : i + 480] += drop[: len(x) - i] * np.sin(np.arange(min(480, len(x) - i)) * rng.uniform(0.2, 0.5))  # fmt: skip
        x *= np.minimum(1, t / 0.6) * np.minimum(1, (2.4 - t) / 0.6)
    elif name == "wind":
        t = time(3.6)
        x = noise(t, 180, 900) * (0.7 + 0.3 * np.sin(2 * np.pi * 0.7 * t)) * np.sin(np.pi * t / 3.6)  # fmt: skip
        x += 0.12 * tone(420 + 160 * np.sin(2 * np.pi * 0.45 * t), t) * np.sin(np.pi * t / 3.6) ** 2  # fmt: skip
    elif name == "thunder":
        t = time(2.6)
        roll = 0.55 + 0.45 * np.sin(
            2 * np.pi * 3.1 * t + 2 * np.sin(2 * np.pi * 1.3 * t)
        )
        x = noise(t, 35, 260) * roll * np.exp(-t * 1.5) + 0.5 * noise(t, 300, 3000) * np.exp(-t * 14)  # fmt: skip
    elif name == "bark":
        t = time(0.52)
        x = np.zeros(len(t))
        for at in (0.0, 0.26):
            k = np.maximum(t - at, 0)
            on = (t >= at) * np.minimum(1, k * 90) * np.exp(-k * 17)
            x += on * (np.tanh(3 * tone(430 + 260 * np.exp(-k * 22) - 500 * k, t)) + 0.6 * noise(t, 600, 2600))  # fmt: skip
    elif name == "meow":
        t = time(0.75)
        hz = 520 + 330 * np.sin(np.pi * np.minimum(1, t / 0.62)) ** 1.3
        x = tone(hz, t) + (0.2 + 0.6 * np.sin(np.pi * t / 0.75)) * tone(2 * hz, t) + 0.3 * tone(3 * hz, t)  # fmt: skip
        x *= np.sin(np.pi * t / 0.75) ** 0.7
    elif name == "cluck":
        t = time(0.7)
        x = np.zeros(len(t))
        for at, hz, long in ((0.0, 700, 30), (0.16, 740, 30), (0.32, 980, 9)):
            k = np.maximum(t - at, 0)
            x += (t >= at) * np.minimum(1, k * 150) * np.exp(-k * long) * np.tanh(2 * tone(hz * (1 + 0.25 * np.sin(2 * np.pi * 5 * k)), t))  # fmt: skip
    elif name == "moo":
        t = time(1.1)
        hz = 135 + 30 * np.sin(np.pi * t / 1.1)
        x = (
            sum(tone(hz * k, t) / k for k in (1, 2, 3, 5))
            * np.sin(np.pi * t / 1.1) ** 0.6
        )
    elif name == "trumpet":
        t = time(0.9)
        hz = 380 + 330 * np.sin(np.pi * np.minimum(1, t / 0.7)) + 18 * np.sin(2 * np.pi * 27 * t)  # fmt: skip
        x = np.tanh(2.6 * (tone(hz, t) + 0.6 * tone(2 * hz, t))) * np.sin(np.pi * t / 0.9) ** 0.6  # fmt: skip
    elif name == "splash":
        t = time(0.9)
        x = noise(t, 500, 6000) * np.minimum(1, t * 80) * np.exp(-t * 7)
        for at in rng.uniform(0.1, 0.7, 9):
            k = np.maximum(t - at, 0)
            x += 0.35 * (t >= at) * np.exp(-k * 45) * tone(500 + 2600 * k + rng.uniform(0, 400), t)  # fmt: skip
    elif name == "boom":
        t = time(1.5)
        x = tone(38 + 90 * np.exp(-t * 14), t) * np.exp(-t * 3.4) + 0.8 * noise(t, 60, 1200) * np.exp(-t * 5.5)  # fmt: skip
        x = np.tanh(1.8 * x)
    elif name == "crackle":  # 2 s that fade into the next, begun every 1.5 s
        t = time(2.0)
        x = 0.22 * noise(t, 120, 900) * (0.8 + 0.2 * np.sin(2 * np.pi * 5 * t))
        for at in rng.uniform(0, 1.9, 34):
            k = np.maximum(t - at, 0)
            x += rng.uniform(0.2, 0.9) * (t >= at) * np.exp(-k * 420) * noise(t, 1500, 7000)  # fmt: skip
        x *= np.minimum(1, t / 0.5) * np.minimum(1, (2.0 - t) / 0.5)
    elif name == "shimmer":
        t = time(1.4)
        x = np.zeros(len(t))
        for i, hz in enumerate((1568, 1976, 2349, 2637, 3136, 3951, 4699)):
            k = np.maximum(t - 0.09 * i, 0)
            x += (t >= 0.09 * i) * np.exp(-k * 5) * tone(hz, t)
    elif name == "crash":
        t = time(0.9)
        x = noise(t, 1500, 9000) * np.exp(-t * 14)
        for at in rng.uniform(0, 0.4, 14):
            k = np.maximum(t - at, 0)
            x += 0.4 * (t >= at) * np.exp(-k * rng.uniform(14, 40)) * tone(rng.uniform(2200, 6800), t)  # fmt: skip
    elif name == "zap":
        t = time(0.4)
        x = noise(t, 2500, 9000) * np.exp(-t * 11) * (0.5 + 0.5 * np.sign(np.sin(2 * np.pi * 70 * t)))  # fmt: skip
    elif (
        name == "creak"
    ):  # an old door: its hinge sticks and slips, and the wood rings with every slip
        t = time(rng.uniform(1.7, 2.2))
        u = t / t[-1]
        rate = 17 + rng.uniform(95, 165) * np.sin(np.pi * u**0.8) ** 2.6 + 9 * np.sin(2 * np.pi * rng.uniform(1.6, 2.4) * t)  # fmt: skip
        slips = np.flatnonzero(np.diff(np.floor(np.cumsum(np.maximum(rate, 9)) / RATE)))
        x = np.zeros(len(t))
        x[np.minimum(len(t) - 1, slips + rng.integers(0, 45, len(slips)))] = rng.uniform(0.5, 1.0, len(slips))  # fmt: skip
        k, high = time(0.09), rng.uniform(0.9, 1.15)
        wood = sum(a * np.sin(2 * np.pi * hz * high * k) * np.exp(-k * d) for hz, a, d in ((310, 0.7, 60), (640, 1.0, 75), (1130, 0.8, 95), (1870, 0.45, 130), (2900, 0.2, 190)))  # fmt: skip
        size = 2 ** math.ceil(math.log2(len(x) + len(wood)))
        x = np.fft.irfft(np.fft.rfft(x, size) * np.fft.rfft(wood, size), size)[: len(t)]
        x *= np.sin(np.pi * np.minimum(1, u * 1.02)) ** 0.5 * (0.65 + 0.35 * np.sin(2 * np.pi * 0.9 * t + 1))  # fmt: skip
    elif (
        name == "whisper"
    ):  # breath in the shape of a mouth that speaks: no words of any language
        t = time(2.2)
        x, at = np.zeros(len(t)), 0.05
        mouths = ((730, 1200, 2500), (300, 2250, 3000), (340, 950, 2300), (520, 1800, 2550), (560, 900, 2450))  # fmt: skip
        while at < 1.85:
            long = rng.uniform(0.11, 0.24)
            on = np.exp(-(((t - at - long / 2) / (long * 0.42)) ** 4))
            for hz, a in zip(mouths[rng.integers(5)], (0.5, 1.0, 0.6)):
                x += rng.uniform(0.6, 1.0) * a * on * noise(t, hz * 0.86, hz * 1.16)
            if rng.random() < 0.6:  # an s or a sh before it
                low = rng.choice((2600, 4700))
                x += 0.7 * np.exp(-(((t - at + 0.02) / 0.045) ** 2)) * noise(t, low, low * 1.6)  # fmt: skip
            at += long + rng.choice((0.02, 0.05, 0.2), p=(0.5, 0.35, 0.15))
        x = x + 0.05 * noise(t, 900, 5000)
        x *= np.minimum(1, t / 0.12) * np.minimum(1, (2.2 - t) / 0.35)
    elif (
        name == "heart"
    ):  # lub and dub; the upper tones are for the small speaker of a phone
        t = time(0.62)
        x = np.zeros(len(t))
        for at, hz, a in ((0.02, 50, 1.0), (0.29, 64, 0.72)):
            k = np.maximum(t - at, 0)
            on = (t >= at) * np.minimum(1, k * 130)
            low = np.sin(2 * np.pi * (hz * k + 1.5 * (1 - np.exp(-k * 30))))
            x += a * on * (np.tanh(2.6 * low) * np.exp(-k * 17) + 0.8 * np.sin(2 * np.pi * 4.6 * hz * k) * np.exp(-k * 30) + 0.12 * noise(t, 140, 700) * np.exp(-k * 45))  # fmt: skip
    elif (
        name == "laugh"
    ):  # low and slow, lower and slower to its end; nobody's voice, only sums
        t = time(2.7)
        x, at, count = np.zeros(len(t)), 0.03, int(rng.integers(6, 8))
        high = rng.uniform(165, 200)
        for n in range(count):
            u, long = n / (count - 1), 0.17 + 0.05 * n / count
            k = t - at - 0.05  # the voice comes a little after the breath of the h
            on = np.clip(k / 0.025, 0, 1) * np.clip((long - k) / 0.09, 0, 1)
            hz = high * (1.12 - 0.42 * u) * (1 - 0.22 * np.clip(k / long, 0, 1)) * (1 + 0.012 * np.sin(2 * np.pi * 31 * t))  # fmt: skip
            turn_, voice = 2 * np.pi * np.cumsum(hz) / RATE, np.zeros(len(t))
            for h in range(1, 24):
                mouth = sum(a * np.exp(-(((h * hz - f) / w) ** 2)) for f, a, w in ((690, 1.0, 190), (1130, 0.7, 210), (2500, 0.3, 380)))  # fmt: skip
                voice += (0.05 + mouth) / h**0.55 * np.sin(h * turn_)
            loud = (1 - 0.45 * u) * (0.8 if n % 3 == 1 else 1.0)
            x += (
                loud * on * voice * (0.85 + 0.15 * np.sin(turn_ / 2))
            )  # every other wave is weaker: hoarse
            x += loud * 0.55 * np.exp(-(((t - at - 0.03) / 0.032) ** 2)) * noise(t, 700, 2600)  # fmt: skip
            at += 0.25 + 0.11 * u + rng.uniform(-0.015, 0.015)
    elif name == "knock":  # three times, on wood with an empty room behind it
        t = time(1.7)
        x = np.zeros(len(t))
        for n, at in enumerate((0.01, 0.37 + rng.uniform(-0.03, 0.03), 0.76 + rng.uniform(-0.03, 0.05))):  # fmt: skip
            k, a = np.maximum(t - at, 0), (0.85, 0.8, 1.0)[n] * rng.uniform(0.9, 1.0)
            wood = sum(b * np.sin(2 * np.pi * hz * k) * np.exp(-k * d) for hz, b, d in ((118, 1.0, 26), (235, 0.9, 34), (430, 0.6, 48), (910, 0.3, 80)))  # fmt: skip
            x += (t >= at) * a * (wood + 0.5 * noise(t, 900, 3600) * np.exp(-k * 190))
            back = np.maximum(t - at - 0.03, 0)
            x += (t >= at + 0.03) * a * 0.1 * noise(t, 150, 900) * np.exp(-back * 9)
    elif name == "breath":  # in, held, and out: close to the ear, and not calm
        t = time(3.0)
        a, b = np.clip(t / 1.05, 0, 1), np.clip((t - 1.3) / 1.55, 0, 1)
        shake = 0.82 + 0.18 * np.sin(2 * np.pi * rng.uniform(6.5, 8.5) * t + 2 * np.sin(2 * np.pi * 1.1 * t))  # fmt: skip
        x = 0.75 * np.sin(np.pi * a**1.5) * (noise(t, 1300, 4200) + 0.4 * noise(t, 500, 1100))  # fmt: skip
        x += np.sin(np.pi * b**0.6) ** 1.2 * (noise(t, 450, 1700) + 0.35 * noise(t, 1900, 3600))  # fmt: skip
        x *= shake
    elif (
        name == "lid"
    ):  # the tin lid of a dustbin falls, and rolls round its rim until it lies still
        t = time(1.9)
        x, at, gap, loud = np.zeros(len(t)), 0.0, 0.24, 1.0
        while at < 1.3 and loud > 0.04:
            k = np.maximum(t - at, 0)
            tin = sum(a * np.sin(2 * np.pi * hz * rng.uniform(0.99, 1.01) * k) * np.exp(-k * d) for hz, a, d in ((412, 0.8, 9), (687, 1.0, 8), (1130, 0.8, 11), (1790, 0.6, 14), (2630, 0.45, 19), (3910, 0.25, 28)))  # fmt: skip
            x += (
                (t >= at) * loud * (tin + 0.9 * noise(t, 1500, 7000) * np.exp(-k * 120))
            )
            at, gap, loud = at + gap, max(0.05, gap * 0.8), loud * 0.66
    else:  # tada
        parts = []
        for chord, long in (((523, 659, 784), 0.16), ((659, 784, 1047), 0.8)):
            t = time(long)
            parts.append(sum(np.tanh(1.6 * tone(hz, t)) for hz in chord) * np.minimum(1, t * 90) * np.exp(-t * (3 if long > 0.5 else 1)))  # fmt: skip
        x = np.concatenate(parts)
    fade = min(len(x), 240)
    x[-fade:] *= np.linspace(1, 0, fade)
    return 0.5 * x / np.abs(x).max()


def loaded(path):
    """A pushed sound, one channel, at its own loudness."""
    import subprocess

    import numpy as np

    raw = subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-i", str(path), "-map", "0:a:0", "-ac", "1", "-ar", str(RATE),
                          "-f", "f32le", "-"], check=True, capture_output=True).stdout  # fmt: skip
    return np.frombuffer(raw, np.float32).astype(np.float64)


def mix(rows, seconds, src, dest):
    """rows: [(second of the clip, name or pushed file, dB, the second it is cut off)] as one 16-bit wav."""
    import wave

    import numpy as np

    out, files, turn = np.zeros(math.ceil(seconds * RATE)), {}, 0
    for at, name, db, *until in rows:
        if name in NAMES:
            turn += 1
            x = made(name, turn)
        else:
            x = files.setdefault(name, None)
            if x is None:
                x = files[name] = loaded(src / name)
        i = round(at * RATE)
        room = max(0, len(out) - i)
        if until:
            room = min(room, max(0, round((until[0] - at) * RATE)))
        if not until:
            x = x[:room]
        elif len(x) > room:
            soft = min(room, RATE // 20)
            x = x[:room] * np.minimum(1, np.arange(room, 0, -1) / max(1, soft))
        out[i : i + len(x)] += x * 10 ** (db / 20)
    out = np.tanh(out / 0.95) * 0.95  # many at once do not clip
    with wave.open(str(dest), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes((out * 32767).astype("<i2").tobytes())
