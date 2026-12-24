"""Music library and background music for videos (prod-music, prod-ai music).

Library: ~/art/music/<name>.<ext> with library.json (length, loudness, tags,
where the track comes from). Each track is listened to once by CLAP
(laion/clap-htsat-unfused, offline) for mood and style tags, whether it has
singing, and a fingerprint that lets a description find it.

  prod-music                          list the tracks
  prod-music add <file>... [TAGS=a,b] [SOURCE='text']
                                      add audio files (copied in; the file in
                                      ~/art/music/_incoming/ is moved)
  prod-music find <words>             tracks that best fit a description
  prod-music tag <name> [TAGS=a,b] [SOURCE='text']   change your tags or source
  prod-music rm <name>                take a track out and delete its file
  prod-music retag                    listen to every track again (after a
                                      change of model or tag list)

  prod-ai music <input> <out>         each video (or voice-over) with music
                                      under it: <name>_music.mp4 (or .wav)
                                      and <name>_music.txt (track and source,
                                      for the credits)

Settings (prod ai music <project> KEY=VALUE):
  TRACK=<name>     a library track, or an audio file in the project folder
  MOOD='words'     pick the library track that fits best, e.g. 'calm piano'
                   (default: 'soft background music'); with speech, tracks
                   with singing are left out unless nothing else is there
  LEVEL=-8         music in the pauses, in dB against the speech (-20 to 0)
  DUCK=10          how many dB more the music drops while someone speaks
                   (0 = no drop)
  START=0          second of the track to start at, or end (use the track's
                   own ending: it starts early enough to finish with the video)
  FADE=3           fade-out at the end, in seconds
  LUFS=-14         loudness of the result
A track shorter than the video repeats with a 2 s crossfade.
"""

import datetime
import hashlib
import json
import os
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile
import time

import numpy as np

from prod_ai import (
    AUDIO,
    CEILING,
    SILENT,
    VIDEO,
    env_lufs,
    has_audio,
    inputs,
    level_video,
    measure,
    true_peak,
)

ROOT = pathlib.Path(os.environ.get("PROD_ROOT", pathlib.Path.home() / "art")) / "music"
INDEX = ROOT / "library.json"
INCOMING = ROOT / "_incoming"
MODEL = "laion/clap-htsat-unfused"
SR = 48000
MOODS = [
    "calm", "upbeat", "happy", "sad", "dramatic", "epic", "tense",
    "romantic", "playful", "dreamy", "inspiring", "dark",
]  # fmt: skip
STYLES = [
    "piano", "acoustic guitar", "electronic", "lo-fi hip hop", "orchestral",
    "rock", "jazz", "ambient", "pop", "cinematic", "hip hop", "folk",
]  # fmt: skip
# Tried on instrumental tracks and on music with a voice over it: this pair
# separates them best (the others lean to singing for plain instruments).
VOCALS = ["music with vocals", "instrumental music"]


# ---------------------------------------------------------------- library file


def load():
    if INDEX.exists():
        return json.loads(INDEX.read_text())
    return {}


def save(lib):
    tmp = INDEX.with_suffix(".tmp")
    tmp.write_text(json.dumps(lib, ensure_ascii=False, indent=1))
    tmp.replace(INDEX)


def slug(stem, lib):
    base = re.sub(r"[^a-z0-9._-]+", "-", stem.lower()).strip("-._")[:40]
    if not base:  # a name in Thai, for example
        base = "track-" + hashlib.sha256(stem.encode()).hexdigest()[:6]
    name, n = base, 2
    while name in lib:
        name, n = f"{base}-{n}", n + 1
    return name


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for block in iter(lambda: fh.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def mmss(s):
    return f"{int(s // 60)}:{int(s % 60):02d}"


def settings(args, allowed):
    """KEY=VALUE arguments into a dict; anything else stays in the list."""
    found, rest = {}, []
    for a in args:
        k, sep, v = a.partition("=")
        if sep and k in allowed:
            found[k] = v
        elif sep and k.isupper():
            sys.exit(f"unknown setting {k} (use {', '.join(allowed)})")
        else:
            rest.append(a)
    return found, rest


def split_tags(text):
    return [t.strip().lower() for t in text.split(",") if t.strip()]


# ---------------------------------------------------------------- audio


def decode(path, start=0.0, length=None, channels=2):
    """48 kHz float32 samples of the first sound track, shape (n, channels)."""
    cmd = ["ffmpeg", "-hide_banner", "-nostdin", "-loglevel", "error"]
    if start:
        cmd += ["-ss", f"{start:.3f}"]
    cmd += ["-i", str(path)]
    if length:
        cmd += ["-t", f"{length:.3f}"]
    cmd += ["-map", "0:a:0", "-ac", str(channels), "-ar", str(SR), "-f", "f32le", "-"]
    raw = subprocess.run(cmd, check=True, capture_output=True).stdout
    return np.frombuffer(raw, dtype=np.float32).reshape(-1, channels).copy()


def seconds(path):
    out = subprocess.run(
        [
            "ffprobe",
            "-v",
            "error",
            "-show_entries",
            "format=duration",
            "-of",
            "csv=p=0",
            str(path),
        ],
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip()
    try:
        return float(out)
    except ValueError:
        sys.exit(f"{path.name}: cannot read its length")


# ---------------------------------------------------------------- CLAP

_clap = None


def clap():
    global _clap
    if _clap is None:
        import torch
        from transformers import ClapModel, ClapProcessor

        torch.set_num_threads(max(1, (os.cpu_count() or 4) // 2))
        model = ClapModel.from_pretrained(MODEL).eval()
        # A checkpoint this transformers cannot map loads with its starting
        # values (scale 1) and matches everything equally: stop instead.
        if float(model.logit_scale_a.detach().exp()) < 2:
            sys.exit(f"{MODEL} did not load properly with this transformers")
        _clap = (model, ClapProcessor.from_pretrained(MODEL))
    return _clap


def unit(x):
    x = np.asarray(x, dtype=np.float32)
    return x / (np.linalg.norm(x, axis=-1, keepdims=True) + 1e-9)


def pooled(out):
    return getattr(out, "pooler_output", out)  # transformers 5 returns an output object


def text_vectors(texts):
    import torch

    model, proc = clap()
    batch = proc(text=texts, return_tensors="pt", padding=True)
    with torch.inference_mode():
        return unit(pooled(model.get_text_features(**batch)).numpy())


def audio_vector(path, length):
    """One fingerprint for the whole track: the mean of up to 6 ten-second
    pieces spread over it (the intro and ending alone can mislead)."""
    import torch

    model, proc = clap()
    n = max(1, min(6, int(length // 10)))
    starts = np.linspace(0, max(0.0, length - 10), n + 2)[1:-1] if n > 1 else [0.0]
    pieces = [decode(path, s, 10, channels=1)[:, 0] for s in starts]
    pieces = [p for p in pieces if len(p) > SR]  # skip anything under a second
    if not pieces:
        sys.exit(f"{path.name}: no sound to listen to")
    batch = proc(audio=pieces, sampling_rate=SR, return_tensors="pt")
    with torch.inference_mode():
        vecs = unit(pooled(model.get_audio_features(**batch)).numpy())
    return unit(vecs.mean(0))


def auto_tags(vec):
    moods = text_vectors([f"{m} music" for m in MOODS]) @ vec
    styles = text_vectors([f"{s} music" for s in STYLES]) @ vec
    sing = text_vectors(VOCALS) @ vec

    def top(names, scores):
        order = np.argsort(-scores)
        picked = [names[order[0]]]
        if scores[order[1]] > scores[order[0]] - 0.02:
            picked.append(names[order[1]])
        return picked

    return top(MOODS, moods) + top(STYLES, styles), bool(sing[0] > sing[1] + 0.02)


# ---------------------------------------------------------------- commands


def show(name, t):
    tags = ", ".join(t["tags"] + [x for x in t["auto"] if x not in t["tags"]])
    sing = "  singing" if t["vocals"] else ""
    print(f"{name:<28} {mmss(t['seconds']):>6}  {tags}{sing}")
    if name.startswith("track-"):  # a name made up for a file named in Thai
        print(f"{'':<28} {'':>6}  file: {t['original']}")
    if t.get("source"):
        print(f"{'':<28} {'':>6}  source: {t['source']}")


def cmd_list(_args):
    lib = load()
    if not lib:
        print(
            "no music yet (prod music add <files> [TAGS=calm,piano] [SOURCE='where from'])"
        )
        return
    for name in sorted(lib):
        show(name, lib[name])
    total = sum(t["seconds"] for t in lib.values())
    print(f"{len(lib)} track(s), {mmss(total)} in all, in {ROOT}")


def cmd_add(args):
    opts, files = settings(args, ("TAGS", "SOURCE"))
    if not files:
        sys.exit("usage: prod-music add <file>... [TAGS=a,b] [SOURCE='text']")
    ROOT.mkdir(parents=True, exist_ok=True)
    lib = load()
    known = {t["sha256"]: n for n, t in lib.items()}
    for arg in files:
        f = pathlib.Path(arg)
        if not f.is_file():
            f = INCOMING / arg
        if not f.is_file():
            sys.exit(f"not found: {arg}")
        if f.suffix.lower() not in AUDIO:
            sys.exit(f"{f.name}: not an audio file ({', '.join(sorted(AUDIO))})")
        digest = sha256(f)
        if digest in known:
            print(f"{f.name}: already in the library as {known[digest]}")
            if f.parent == INCOMING:
                f.unlink()
            continue
        length = seconds(f)
        if length < 5:
            sys.exit(f"{f.name}: only {length:.1f}s long")
        t0 = time.time()
        level = measure(f, "")
        if level is None:
            sys.exit(f"{f.name}: silent")
        vec = audio_vector(f, length)
        auto, vocals = auto_tags(vec)
        name = slug(f.stem, lib)
        dest = ROOT / f"{name}{f.suffix.lower()}"
        if f.parent == INCOMING:
            shutil.move(f, dest)
        else:
            shutil.copy2(f, dest)
        lib[name] = {
            "file": dest.name,
            "original": f.name,
            "seconds": round(length, 2),
            "lufs": round(level, 1),
            "tags": split_tags(opts.get("TAGS", "")),
            "auto": auto,
            "vocals": vocals,
            "source": opts.get("SOURCE", "").strip(),
            "added": datetime.date.today().isoformat(),
            "sha256": digest,
            "vector": [round(float(x), 5) for x in vec],
        }
        known[digest] = name
        save(lib)
        print(f"added in {time.time() - t0:.0f}s:")
        show(name, lib[name])
    if INCOMING.exists() and not any(INCOMING.iterdir()):
        INCOMING.rmdir()


def rank(lib, words, speech=False, length=None):
    """[(score, name)] best first, for a description. With speech, tracks with
    singing drop out unless nothing else is there; a track long enough not to
    repeat gets a small bonus."""
    names = [n for n in lib if not (speech and lib[n]["vocals"])] or list(lib)
    q = text_vectors([words])[0]
    out = []
    for n in names:
        t = lib[n]
        score = float(np.dot(q, np.asarray(t["vector"], dtype=np.float32)))
        score += 0.05 * sum(w in t["tags"] or w in t["auto"] for w in split_tags(words))
        if length and t["seconds"] >= length:
            score += 0.02
        out.append((score, n))
    return sorted(out, reverse=True)


def cmd_find(args):
    words = " ".join(args).strip()
    if not words:
        sys.exit("usage: prod-music find <words>, e.g. prod music find calm piano")
    lib = load()
    if not lib:
        sys.exit("no music yet")
    for score, n in rank(lib, words)[:5]:
        print(f"{score:5.2f}  ", end="")
        show(n, lib[n])


def named(lib, args, usage):
    if not args or args[0] not in lib:
        sys.exit(f"{usage}\nno track {args[0]!r}" if args else usage)
    return args[0]


def cmd_tag(args):
    opts, rest = settings(args, ("TAGS", "SOURCE"))
    lib = load()
    name = named(lib, rest, "usage: prod-music tag <name> [TAGS=a,b] [SOURCE='text']")
    if not opts:
        sys.exit("give TAGS=a,b and/or SOURCE='text'")
    if "TAGS" in opts:
        lib[name]["tags"] = split_tags(opts["TAGS"])
    if "SOURCE" in opts:
        lib[name]["source"] = opts["SOURCE"].strip()
    save(lib)
    show(name, lib[name])


def cmd_rm(args):
    lib = load()
    name = named(lib, args, "usage: prod-music rm <name>")
    (ROOT / lib[name]["file"]).unlink(missing_ok=True)
    del lib[name]
    save(lib)
    print(f"removed {name}")


def cmd_retag(_args):
    lib = load()
    for name, t in lib.items():
        path = ROOT / t["file"]
        vec = audio_vector(path, t["seconds"])
        t["auto"], t["vocals"] = auto_tags(vec)
        t["vector"] = [round(float(x), 5) for x in vec]
        save(lib)
        show(name, t)


COMMANDS = {
    "add": cmd_add,
    "find": cmd_find,
    "tag": cmd_tag,
    "rm": cmd_rm,
    "retag": cmd_retag,
}


def cli(args):
    if not args:
        return cmd_list(args)
    if args[0] not in COMMANDS:
        sys.exit(__doc__)
    COMMANDS[args[0]](args[1:])


# ---------------------------------------------------------------- mixing


def env_float(name, default, low, high):
    raw = os.environ.get(name, str(default))
    try:
        value = float(raw)
    except ValueError:
        sys.exit(f"{name} must be a number: {raw}")
    if not low <= value <= high:
        sys.exit(f"{name} must be between {low} and {high}: {raw}")
    return value


def pick(lib, src_dir, length, speech):
    """(path, label, source, lufs or None) of the track to use."""
    track = os.environ.get("TRACK", "").strip()
    if track:
        if track in lib:
            t = lib[track]
            return ROOT / t["file"], track, t.get("source", ""), t["lufs"]
        f = src_dir / track
        if f.is_file() and f.suffix.lower() in AUDIO:
            return f, track, "", None
        sys.exit(f"TRACK={track}: no such library track or audio file in the project")
    if not lib:
        sys.exit(
            "the music library is empty: prod music add <files>, or TRACK=<file in the project>"
        )
    words = os.environ.get("MOOD", "").strip() or "soft background music"
    ranked = rank(lib, words, speech, length)
    print(
        f"MOOD={words!r}: " + ", ".join(f"{n} {s:.2f}" for s, n in ranked[:3]),
        flush=True,
    )
    name = ranked[0][1]
    t = lib[name]
    return ROOT / t["file"], name, t.get("source", ""), t["lufs"]


def bed(path, length, start):
    """Music samples for `length` seconds from `start`, repeated with a 2 s
    crossfade when the track runs out."""
    need = round(length * SR)
    out = decode(path, start)
    whole = None
    while len(out) < need:
        if whole is None:
            whole = decode(path)
        x = min(2 * SR, len(whole) // 4, len(out))
        ramp = np.linspace(0, 1, x, dtype=np.float32)[:, None]
        out[-x:] = out[-x:] * (1 - ramp) + whole[:x] * ramp
        out = np.concatenate([out, whole[x:]])
    return out[:need]


def duck_curve(speech, level, duck, n):
    """Gain per sample: 1 in the pauses, -duck dB while someone speaks. Speech is
    what is less than 20 dB below its loudness; the music goes down 150 ms
    early, stays down through gaps under 0.4 s and comes back over 0.5 s."""
    from scipy.ndimage import maximum_filter1d

    hop = SR // 100  # 10 ms
    mono = speech.mean(1)
    frames = len(mono) // hop
    power = (mono[: frames * hop].reshape(frames, hop) ** 2).mean(1)
    active = (10 * np.log10(power + 1e-12) > level - 20).astype(np.float32)
    active = maximum_filter1d(active, size=55, origin=-12)  # 0.15 s ahead, 0.4 s after
    smooth, g = np.empty_like(active), 0.0
    down, up = 1 - np.exp(-1 / 8), 1 - np.exp(-1 / 50)  # ~80 ms down, ~500 ms up
    for i, a in enumerate(active):
        g += (a - g) * (down if a > g else up)
        smooth[i] = g
    gain = 10 ** (-duck * smooth / 20)
    curve = np.repeat(gain, hop)
    if len(curve) < n:
        curve = np.concatenate(
            [curve, np.full(n - len(curve), curve[-1] if len(curve) else 1.0)]
        )
    return curve[:n, None].astype(np.float32)


def write_wav(samples, dest):
    subprocess.run(
        ["ffmpeg", "-hide_banner", "-nostdin", "-loglevel", "error", "-y",
         "-f", "f32le", "-ar", str(SR), "-ac", "2", "-i", "-",
         "-c:a", "pcm_f32le", str(dest)],
        input=np.ascontiguousarray(samples, dtype=np.float32).tobytes(),
        check=True,
    )  # fmt: skip


def music(src, out):
    level_db = env_float("LEVEL", -8, -20, 0)
    duck = env_float("DUCK", 10, 0, 30)
    fade = env_float("FADE", 3, 0, 15)
    lufs = env_lufs() or -14.0
    start_raw = os.environ.get("START", "0").strip()
    lib = load()
    src = pathlib.Path(src)
    src_dir = src if src.is_dir() else src.parent
    track_file = os.environ.get("TRACK", "").strip()
    files = [f for f in inputs(src, VIDEO | AUDIO) if f.name != track_file]
    if not files:
        sys.exit("no video or audio files to put music under")
    for f in files:
        t0 = time.time()
        length = seconds(f)
        speech = (
            decode(f) if has_audio(f) else np.zeros((int(length * SR), 2), np.float32)
        )
        speech = speech[: round(length * SR)]
        speech_lufs = measure(f, "") if has_audio(f) else None
        if (
            speech_lufs is not None and speech_lufs < SILENT
        ):  # a muted track: nothing to sit under
            speech_lufs = None
        path, label, source, track_lufs = pick(
            lib, src_dir, length, speech_lufs is not None
        )
        if track_lufs is None:
            track_lufs = measure(path, "")
        tlen = seconds(path)
        if start_raw == "end":
            start = max(0.0, tlen - length)
        else:
            if not re.fullmatch(r"\d+(\.\d+)?", start_raw):
                sys.exit(f"START must be seconds (e.g. 12.5) or end: {start_raw}")
            start = float(start_raw)
            if start >= tlen - 1:
                sys.exit(f"START={start_raw}: {label} is only {tlen:.0f}s long")
        n = len(speech)
        m = bed(path, n / SR, start)
        if speech_lufs is None:  # nothing to sit under: the music is the sound
            target, curve = lufs, 1.0
        else:
            target = speech_lufs + level_db
            curve = duck_curve(speech, speech_lufs, duck, n) if duck else 1.0
        m *= 10 ** ((target - track_lufs) / 20)
        m *= curve
        ramp_in = int(min(0.05 if start == 0 else 1.0, n / SR / 4) * SR)
        if ramp_in:
            m[:ramp_in] *= np.linspace(0, 1, ramp_in, dtype=np.float32)[:, None]
        ramp_out = int(min(fade, n / SR / 3) * SR)
        if ramp_out:
            m[-ramp_out:] *= np.linspace(1, 0, ramp_out, dtype=np.float32)[:, None]
        mix = speech + m
        video = f.suffix.lower() in VIDEO
        dest = pathlib.Path(
            out, f"{f.stem}_music{f.suffix.lower() if video else '.wav'}"
        )
        with tempfile.TemporaryDirectory() as tmp:
            wav = pathlib.Path(tmp, "mix.wav")
            write_wav(mix, wav)
            got = measure(wav, "")
            gain = lufs - got if got is not None else 0.0
            cmd = [
                "ffmpeg",
                "-hide_banner",
                "-nostdin",
                "-loglevel",
                "error",
                "-y",
                "-i",
                str(f),
                "-i",
                str(wav),
            ]
            chain = f"volume={gain:.2f}dB,aresample=192000,alimiter=limit=0.871:level=false,aresample=48000"
            if video:
                acodec = (
                    ["libopus", "-b:a", "160k"]
                    if dest.suffix == ".webm"
                    else ["aac", "-b:a", "192k"]
                )
                cmd += [
                    "-map",
                    "0:v?",
                    "-map",
                    "1:a",
                    "-c:v",
                    "copy",
                    "-af",
                    chain,
                    "-ar",
                    "48000",
                    "-c:a",
                    *acodec,
                ]
                if dest.suffix in (".mp4", ".mov", ".m4v"):
                    cmd += ["-movflags", "+faststart"]
            else:
                cmd += [
                    "-map",
                    "1:a",
                    "-af",
                    chain,
                    "-ar",
                    "48000",
                    "-c:a",
                    "pcm_s24le",
                ]
            subprocess.run(cmd + [str(dest)], check=True)
        if (
            video
        ):  # the encoder can push sharp sounds back over the limit: level it again then
            peak = true_peak(dest)
            if peak is not None and peak > CEILING:
                level_video(dest, lufs)
        how = (
            f"music {level_db:+.0f} dB against the speech, {duck:.0f} dB lower while speaking"
            if speech_lufs is not None
            else "no speech: music only"
        )
        loop = " (repeats)" if tlen - start < length else ""
        note = (
            f"{f.name}: {label} from {mmss(start)}{loop}, {how}, {lufs:.0f} LUFS\n"
            f"  track file: {path.name}\n  source: {source or 'not recorded'}\n"
        )
        pathlib.Path(out, f"{f.stem}_music.txt").write_text(note)
        print(
            f"{f.name}: -> {dest.name} in {time.time() - t0:.0f}s with {label}{loop}",
            flush=True,
        )
