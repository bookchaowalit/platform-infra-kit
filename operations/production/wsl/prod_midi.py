"""prod-ai midi: melodies to and from MIDI (free, CPU, no new packages).

Each pushed file, by its kind:
  a sound or video   the melody heard (humming, singing, one instrument: one note at a
                     time, not chords) written as <name>.mid for GarageBand, Logic or any
                     DAW, with <name>_notes.txt and <name>_preview.wav (the notes played
                     back) to compare by ear
  a .mid file        <name>_preview.wav (played by a simple piano-like sound) and the notes
  melody.txt or      a melody written as text becomes <name>.mid and its preview:
  <name>_melody.txt      BPM 100
                         C4/4 E4/8 G4/8 r/4 C5/2.   (note/length: 1 whole, 2 half, 4 quarter,
                         8, 16; a dot adds half; r is a rest; C4+E4+G4/2 is a chord;
                         C#4 and Db4 for sharps and flats)
Settings:
  BPM=120      the tempo written in the file (a melody.txt line BPM wins)
  QUANT=0      16: line notes from a sound file up to the nearest 1/16 at BPM (0: as played)
  PROGRAM=0    General MIDI instrument number written in the file (0 piano, 24 guitar,
               40 violin, 73 flute ...)
  LOW=60 HIGH=1200   the lowest and highest pitch (Hz) listened for in a sound file
"""

import math
import pathlib
import re
import struct
import subprocess
import sys
import time

from prod_ai import AUDIO, VIDEO, inputs
from prod_gen import env_float

SR = 48000
PPQ = 480
NAMES = ("C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B")


def fail(msg):
    sys.exit(msg)


def note_name(m):
    return f"{NAMES[m % 12]}{m // 12 - 1}"


def name_to_midi(s):
    m = re.fullmatch(r"([A-Ga-g])([#b]?)(-?\d)", s)
    if not m:
        raise ValueError(f"not a note: {s} (like C4, F#3, Bb5)")
    base = {"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11}[m.group(1).upper()]
    base += {"#": 1, "b": -1, "": 0}[m.group(2)]
    midi = base + (int(m.group(3)) + 1) * 12
    if not 0 <= midi <= 127:
        raise ValueError(f"out of range: {s}")
    return midi


# ---------- melody text ----------


def parse_melody(text, bpm=120.0):
    """(notes [(start s, length s, midi, velocity)], bpm) from the text form."""
    tokens = []
    for n, line in enumerate(text.splitlines(), 1):
        line = (
            "" if line.strip().startswith("#") else line.strip()
        )  # '#' inside a line is a sharp
        if not line:
            continue
        m = re.fullmatch(r"(?i)bpm\s+(\d+(\.\d+)?)", line)
        if m:
            bpm = float(m.group(1))
            if not 20 <= bpm <= 300:
                raise ValueError(f"line {n}: BPM must be 20-300")
            continue
        tokens += [(n, t) for t in line.split()]
    notes, t = [], 0.0
    beat = 60.0 / bpm
    for n, tok in tokens:
        pitch, _, length = tok.partition("/")
        length = length or "4"
        dotted = length.endswith(".")
        try:
            denom = int(length.rstrip("."))
        except ValueError:
            raise ValueError(
                f"line {n}: the length after / must be 1, 2, 4, 8, 16 or 32: {tok}"
            ) from None
        if denom not in (1, 2, 4, 8, 16, 32):
            raise ValueError(
                f"line {n}: the length after / must be 1, 2, 4, 8, 16 or 32: {tok}"
            )
        secs = beat * 4 / denom * (1.5 if dotted else 1.0)
        if pitch.lower() != "r":
            for p in pitch.split("+"):
                try:
                    notes.append((t, secs * 0.95, name_to_midi(p), 96))
                except ValueError as e:
                    raise ValueError(f"line {n}: {e}") from None
        t += secs
    if not notes:
        raise ValueError("no notes")
    return notes, bpm


# ---------- MIDI files ----------


def vlq(v):
    out = [v & 0x7F]
    v >>= 7
    while v:
        out.append(0x80 | (v & 0x7F))
        v >>= 7
    return bytes(reversed(out))


def write_mid(path, notes, bpm, program=0):
    """A format 0 Standard MIDI File of notes [(start s, length s, midi, velocity)]."""
    tick = PPQ * bpm / 60.0  # ticks per second
    events = []
    for start, length, midi, vel in notes:
        on = round(start * tick)
        off = max(on + 1, round((start + length) * tick))
        events.append((on, 1, bytes([0x90, midi, max(1, min(127, int(vel)))])))
        events.append((off, 0, bytes([0x80, midi, 0])))
    events.sort(key=lambda e: (e[0], e[1]))
    tempo = round(60_000_000 / bpm)
    body = (
        b"\x00\xff\x51\x03"
        + tempo.to_bytes(3, "big")
        + b"\x00"
        + bytes([0xC0, program])
    )
    now = 0
    for at, _kind, data in events:
        body += vlq(at - now) + data
        now = at
    body += b"\x00\xff\x2f\x00"
    head = b"MThd" + struct.pack(">IHHH", 6, 0, 1, PPQ)
    pathlib.Path(path).write_bytes(head + b"MTrk" + struct.pack(">I", len(body)) + body)


def read_mid(data):
    """notes [(start s, length s, midi, velocity)] and the first tempo (bpm) of a MIDI file."""
    if data[:4] != b"MThd":
        raise ValueError("not a MIDI file")
    _len, _fmt, ntracks, division = struct.unpack(">IHHH", data[4:14])
    if division & 0x8000:
        raise ValueError("SMPTE-timed MIDI files are not read")
    pos = 8 + _len
    raw = []  # (tick, kind, a, b) kind: 'on', 'off', 'tempo'
    for _ in range(ntracks):
        if data[pos : pos + 4] != b"MTrk":
            raise ValueError("a track is broken")
        size = struct.unpack(">I", data[pos + 4 : pos + 8])[0]
        p, end, tick, status = pos + 8, pos + 8 + size, 0, 0
        while p < end:
            delta = 0
            while True:
                b = data[p]
                p += 1
                delta = (delta << 7) | (b & 0x7F)
                if not b & 0x80:
                    break
            tick += delta
            b = data[p]
            if b & 0x80:
                status = b
                p += 1
            kind = status & 0xF0
            if status == 0xFF:
                meta, p = data[p], p + 1
                n = 0
                while True:
                    c = data[p]
                    p += 1
                    n = (n << 7) | (c & 0x7F)
                    if not c & 0x80:
                        break
                if meta == 0x51:
                    raw.append(
                        (tick, "tempo", int.from_bytes(data[p : p + 3], "big"), 0)
                    )
                p += n
            elif status in (0xF0, 0xF7):
                n = 0
                while True:
                    c = data[p]
                    p += 1
                    n = (n << 7) | (c & 0x7F)
                    if not c & 0x80:
                        break
                p += n
            elif kind in (0x80, 0x90):
                note, vel = data[p], data[p + 1]
                p += 2
                raw.append(
                    (
                        tick,
                        "on" if kind == 0x90 and vel else "off",
                        (status & 0x0F, note),
                        vel,
                    )
                )
            elif kind in (0xA0, 0xB0, 0xE0):
                p += 2
            elif kind in (0xC0, 0xD0):
                p += 1
            else:
                raise ValueError("a track is broken")
        pos = end
    raw.sort(key=lambda e: (e[0], e[1] != "tempo"))
    tempo, last_tick, last_s, first_bpm = 500_000, 0, 0.0, None
    open_notes, notes = {}, []
    for tick, kind, a, b in raw:
        now = last_s + (tick - last_tick) * tempo / 1e6 / division
        last_tick, last_s = tick, now
        if kind == "tempo":
            tempo = a
            first_bpm = first_bpm or 60e6 / a
        elif kind == "on":
            open_notes.setdefault(a, []).append((now, b))
        elif open_notes.get(a):
            start, vel = open_notes[a].pop(0)
            notes.append(
                (start, max(0.01, now - start), a[1], vel)
            )  # a: (channel, note)
    return sorted(notes), first_bpm or 120.0


# ---------- listening ----------


def yin(x, sr, low, high, hop, threshold=0.15):
    """f0 (Hz, 0 when no clear pitch) and level for each hop of x (mono float)."""
    import numpy as np

    tau_max = int(sr / low)
    tau_min = max(2, int(sr / high))
    w = tau_max * 2
    frames = max(0, (len(x) - w - tau_max) // hop)
    f0 = np.zeros(frames, np.float32)
    level = np.zeros(frames, np.float32)
    nfft = 1 << (2 * w - 1).bit_length()
    for i in range(frames):
        seg = x[i * hop : i * hop + w + tau_max].astype(np.float64)
        a = seg[:w]
        level[i] = math.sqrt(float((a * a).mean()))
        fa = np.fft.rfft(a, nfft)
        fb = np.fft.rfft(seg, nfft)
        r = np.fft.irfft(np.conj(fa) * fb, nfft)[: tau_max + 1]
        sq = np.concatenate([[0.0], np.cumsum(seg * seg)])
        e0 = sq[w]
        et = sq[np.arange(tau_max + 1) + w] - sq[np.arange(tau_max + 1)]
        d = e0 + et - 2 * r
        d[0] = 0
        cm = d[1:] * np.arange(1, tau_max + 1) / (np.cumsum(d[1:]) + 1e-12)
        cm = np.concatenate([[1.0], cm])
        below = np.nonzero(cm[tau_min:] < threshold)[0]
        if not len(below):
            continue
        t = below[0] + tau_min
        while t + 1 <= tau_max and cm[t + 1] < cm[t]:
            t += 1
        if 0 < t < tau_max:  # parabolic step between samples
            a0, b0, c0 = cm[t - 1], cm[t], cm[t + 1]
            den = a0 - 2 * b0 + c0
            t = t + (0.5 * (a0 - c0) / den if den else 0.0)
        f0[i] = sr / t
    return f0, level


def to_notes(f0, level, hop_s, min_len=0.07):
    """notes [(start s, length s, midi, velocity)] from a pitch track."""
    import numpy as np

    loud = level.max() if len(level) else 0
    voiced = (f0 > 0) & (level > loud * 0.04)
    midi = np.where(voiced, 69 + 12 * np.log2(np.maximum(f0, 1e-6) / 440.0), 0)
    k = 2  # a short median: one wrong frame does not split a note
    smooth = midi.copy()
    for i in range(len(midi)):
        part = midi[max(0, i - k) : i + k + 1]
        part = part[part > 0]
        smooth[i] = np.median(part) if voiced[i] and len(part) else 0
    notes, start, cur, gap = [], None, None, 0
    for i, m in enumerate(list(smooth) + [0]):
        rise = i >= 3 and i < len(level) and level[i] > 1.8 * level[i - 3] + loud * 0.02
        if (
            m > 0
            and cur is not None
            and abs(m - cur) <= 0.6
            and not (rise and i - start > 5)
        ):
            gap = 0
            continue
        if m == 0 and cur is not None and gap < 2 and i < len(smooth):
            gap += 1
            continue
        if cur is not None:
            end = i - gap
            length = (end - start) * hop_s
            if length >= min_len:
                vals = smooth[start:end]
                pitch = round(float(np.median(vals[vals > 0])))
                vel = int(
                    40 + 87 * math.sqrt(float(level[start:end].max()) / (loud + 1e-9))
                )
                notes.append((start * hop_s, length, pitch, min(127, vel)))
        cur, start, gap = (m, i, 0) if m > 0 else (None, None, 0)
    return notes


def quantize(notes, bpm, steps=16):
    """Starts and ends on the grid; a melody stays one note at a time (two notes that would
    land on one step go to the next step, and a note ends where the next begins)."""
    grid = 60.0 / bpm * 4 / steps
    starts, ends = [], []
    for start, length, _m, _v in sorted(notes):
        a = round(start / grid) * grid
        if starts and a <= starts[-1] + 1e-9:
            a = starts[-1] + grid
        starts.append(a)
        ends.append(max(a + grid, round((start + length) / grid) * grid))
    out = []
    for i, (_s, _l, m, v) in enumerate(sorted(notes)):
        b = min(ends[i], starts[i + 1]) if i + 1 < len(starts) else ends[i]
        out.append((round(starts[i], 6), round(b - starts[i], 6), m, v))
    return out


# ---------- playing back ----------


def synth(notes, seconds=None):
    """A simple piano-like sound for notes, stereo float32."""
    import numpy as np

    end = max((s + n for s, n, _m, _v in notes), default=0) + 1.5
    total = int((seconds or end) * SR)
    out = np.zeros(total, np.float32)
    for start, length, m, vel in notes:
        f = 440.0 * 2 ** ((m - 69) / 12)
        dur = length + 0.4
        n = int(dur * SR)
        t = np.arange(n) / SR
        tone = sum(
            math.pow(0.55, h - 1) * np.sin(2 * np.pi * f * h * t)
            for h in range(1, 6)
            if f * h < SR / 2
        )
        env = np.exp(-t * (1.5 + f / 800)) * np.minimum(1, t / 0.005)
        rel = np.clip(1 - (t - length) / 0.4, 0, 1)
        s = int(start * SR)
        m_ = min(n, total - s)
        if m_ > 0:
            out[s : s + m_] += (tone * env * rel)[:m_].astype(np.float32) * (vel / 127)
    peak = np.abs(out).max()
    if peak > 0:
        out *= 0.8 / peak
    return np.stack([out, out], axis=1)


def write_notes_txt(path, notes):
    rows = ["start\tlength\tnote\tvelocity"]
    rows += [f"{s:.3f}\t{n:.3f}\t{note_name(m)}\t{v}" for s, n, m, v in notes]
    pathlib.Path(path).write_text("\n".join(rows) + "\n", encoding="utf-8")


def save_wav(path, x):
    from prod_audiofx import run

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
        "pcm_s16le",
        path,
        data=x.astype("float32").tobytes(),
    )


def midi(src, out):
    import numpy as np

    out = pathlib.Path(out)
    bpm = env_float("BPM", 120, 20, 300)
    quant = int(env_float("QUANT", 0, 0, 32))
    if quant not in (0, 4, 8, 16, 32):
        fail("QUANT must be 0, 4, 8, 16 or 32")
    program = int(env_float("PROGRAM", 0, 0, 127))
    low = env_float("LOW", 60, 30, 1000)
    high = env_float("HIGH", 1200, 100, 4000)
    if low >= high:
        fail("LOW must be under HIGH")
    files = inputs(src, AUDIO | VIDEO | {".mid", ".midi", ".txt"})
    files = [
        f
        for f in files
        if f.suffix.lower() != ".txt"
        or f.stem == "melody"
        or f.stem.endswith("_melody")
    ]
    files = [f for f in files if not f.stem.endswith(("_preview", "_midi_preview"))]
    if not files:
        fail("midi: push a sound file, a .mid file or a melody.txt")
    for f in files:
        t0 = time.time()
        kind = f.suffix.lower()
        if kind in (".mid", ".midi"):
            try:
                notes, file_bpm = read_mid(f.read_bytes())
            except (ValueError, IndexError, struct.error) as e:
                fail(f"{f.name}: {e}")
            write_notes_txt(out / f"{f.stem}_notes.txt", notes)
            save_wav(out / f"{f.stem}_preview.wav", synth(notes))
            print(f"{f.name}: {len(notes)} notes at {file_bpm:.0f} BPM -> {f.stem}_preview.wav, {f.stem}_notes.txt "
                  f"in {time.time() - t0:.0f}s", flush=True)  # fmt: skip
        elif kind == ".txt":
            try:
                notes, used_bpm = parse_melody(f.read_text(encoding="utf-8"), bpm)
            except ValueError as e:
                fail(f"{f.name}: {e}")
            stem = f.stem.removesuffix("_melody")
            write_mid(out / f"{stem}.mid", notes, used_bpm, program)
            write_notes_txt(out / f"{stem}_notes.txt", notes)
            save_wav(out / f"{stem}_preview.wav", synth(notes))
            print(
                f"{f.name}: {len(notes)} notes at {used_bpm:g} BPM -> {stem}.mid, {stem}_preview.wav",
                flush=True,
            )
        else:
            sr = 16000
            raw = subprocess.run(
                ["ffmpeg", "-hide_banner", "-nostdin", "-loglevel", "error", "-i", str(f), "-vn", "-map", "0:a:0",
                 "-af", "highpass=f=50", "-ac", "1", "-ar", str(sr), "-f", "f32le", "-"],
                check=True, capture_output=True,
            ).stdout  # fmt: skip
            x = np.frombuffer(raw, np.float32)
            hop = sr // 100
            f0, level = yin(x, sr, low, high, hop)
            notes = to_notes(f0, level, hop / sr)
            if quant:
                notes = quantize(notes, bpm, quant)
            if not notes:
                print(
                    f"{f.name}: no clear melody heard (one note at a time; humming or a single instrument)",
                    flush=True,
                )
                continue
            write_mid(out / f"{f.stem}.mid", notes, bpm, program)
            write_notes_txt(out / f"{f.stem}_notes.txt", notes)
            save_wav(out / f"{f.stem}_midi_preview.wav", synth(notes, len(x) / sr + 1))
            lo, hi = min(n[2] for n in notes), max(n[2] for n in notes)
            print(f"{f.name}: {len(notes)} notes, {note_name(lo)} to {note_name(hi)} -> {f.stem}.mid, "
                  f"{f.stem}_midi_preview.wav in {time.time() - t0:.0f}s", flush=True)  # fmt: skip
