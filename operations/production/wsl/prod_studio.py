"""prod-ai studio: speech that sounds as if it was recorded in a studio.

  prod-ai studio <input> <out>

Sidon v0.1 (University of Tokyo, MIT licence, built on Meta's w2v-BERT 2.0, MIT)
listens to the voice and draws it again clean at 48 kHz: background noise, room
echo, hum, a phone or laptop microphone and clipped peaks go, and a dull voice
gets its highs back. The plain filter is prod ai denoise; this one also fixes
echo and a bad microphone. It works with every language w2v-BERT knows (Thai
included), about a minute of sound in a few seconds on the RTX 3050.

Settings (prod ai studio <project> KEY=VALUE):
  MUSIC=off     off: only the voice is kept (music and other sounds go too);
                keep: Demucs (MIT) takes the voice out of the music first, only
                the voice is restored and the music is laid back under it
  MIX=0         how much of the original voice is laid back under the restored
                one (0-0.5): 0.1-0.2 brings back a little of the room when the
                result sounds too dry
  LUFS=-14      loudness of the result (-30 to -9; -16 podcasts; off: as it comes)

Every audio and video file in the project is done; a video keeps its picture
(copied, not re-encoded). Output per file: <name>_studio.wav (48 kHz, 24-bit,
mono) or <name>_studio.<ext> for a video, <name>_ab.mp3 (the first 10 s before,
a short beep, then the same 10 s after) and studio.txt (settings, levels,
timings, the licence line).

The voice is drawn again, not filtered: one person speaking at a time works
best; two people talking over each other, singing or very loud noise can come
out blurred, so listen to the _ab.mp3 first.
"""

import os
import pathlib
import subprocess
import sys
import tempfile
import time

from prod_ai import AUDIO, MODELS, VIDEO, env_lufs, has_audio, inputs, measure
from prod_dub import env_float, free_gpu, read_pcm
from prod_stems import split, write_wav

SIDON, SIDON_REV = (
    "sarulab-speech/sidon-v0.1",
    "b3b02d8bbd55fdbc410e6e46e76ef95ace4fbf52",
)
W2V, W2V_REV = "facebook/w2v-bert-2.0", "da985ba0987f70aaeb84a80f2851cfac8c697a7b"
RATE = 48000  # Sidon writes 48 kHz: three output samples for every 16 kHz input sample
CHUNK = 60 * 16000  # the voice is read a minute at a time
OVERLAP = 2 * 16000  # and pieces overlap by 2 s, cross-faded, so there is no seam
AB_SECONDS = 10
LICENCE = (
    "Restored with Sidon v0.1 (sarulab-speech, MIT) on w2v-BERT 2.0 (Meta, MIT): "
    "free to use in paid work."
)


def load_sidon():
    import torch
    import transformers
    from huggingface_hub import hf_hub_download

    fe = hf_hub_download(SIDON, "feature_extractor_cuda.pt", revision=SIDON_REV)
    dec = hf_hub_download(SIDON, "decoder_cuda.pt", revision=SIDON_REV)
    pre = transformers.SeamlessM4TFeatureExtractor.from_pretrained(
        W2V, revision=W2V_REV
    )
    return (
        pre,
        torch.jit.load(fe, map_location="cuda").eval(),
        torch.jit.load(dec, map_location="cuda").eval(),
    )


def restore(sidon, voice):
    """The voice (mono float, 48 kHz) drawn again clean: same length, 48 kHz."""
    import numpy as np
    import scipy.signal as ss
    import torch

    pre, fe, dec = sidon
    peak = float(np.abs(voice).max())
    if peak < 1e-4:
        return np.zeros_like(voice)
    sos = ss.butter(4, 50, "highpass", fs=RATE, output="sos")
    x = ss.sosfilt(sos, voice * (0.9 / peak))
    x16 = ss.resample_poly(x, 1, 3).astype(np.float32)
    n = len(x16)
    out = np.zeros(n * 3, dtype=np.float32)
    fade = np.linspace(0, 1, OVERLAP * 3, dtype=np.float32)
    start = 0
    while True:
        piece = torch.from_numpy(x16[start : start + CHUNK])
        inputs_ = pre(
            torch.nn.functional.pad(piece, (160, 160)),
            sampling_rate=16000,
            return_tensors="pt",
        )
        with torch.inference_mode():
            feats = fe(inputs_["input_features"].to("cuda"))["last_hidden_state"]
            y = dec(feats.transpose(1, 2)).view(-1).float().cpu().numpy()
        want = len(piece) * 3
        y = np.pad(y[:want], (0, max(0, want - len(y))))
        a = start * 3
        if start:  # cross-fade the overlap with the piece before
            k = min(len(fade), len(y))
            y[:k] = out[a : a + k] * (1 - fade[:k]) + y[:k] * fade[:k]
        out[a : a + want] = y
        if start + CHUNK >= n:
            break
        start += CHUNK - OVERLAP
    return (
        out[: len(voice)]
        if len(out) >= len(voice)
        else np.pad(out, (0, len(voice) - len(out)))
    )


def speech_level(x):
    """RMS of the louder half of 50 ms frames: the voice, not the pauses."""
    import numpy as np

    hop = RATE // 20
    frames = x[: len(x) // hop * hop].reshape(-1, hop)
    if not len(frames):
        return 0.0
    energy = np.sort((frames**2).mean(1))
    return float(np.sqrt(energy[len(energy) // 2 :].mean()))


def finish(f, wav, dest, lufs):
    """dest: wav (or f's picture with wav as its sound) at `lufs`, -1 dBTP peaks."""
    level = measure(wav, "")
    if level is None:
        sys.exit(f"{f.name}: nothing left to measure after restoring")
    chain = "anull"
    if lufs is not None:
        chain = f"volume={lufs - level:.2f}dB,aresample=192000,alimiter=limit=0.871:level=false,aresample=48000"
    cmd = ["ffmpeg", "-hide_banner", "-nostdin", "-loglevel", "error", "-y"]
    if f.suffix.lower() in VIDEO:
        codec = (
            ["-c:a", "libopus", "-b:a", "160k"]
            if f.suffix.lower() == ".webm"
            else ["-c:a", "aac", "-b:a", "192k"]
        )
        cmd += ["-i", str(f), "-i", str(wav), "-map", "0:v?", "-map", "1:a:0",
                "-c:v", "copy", "-af", chain, "-ar", "48000", "-ac", "2", *codec]  # fmt: skip
        if f.suffix.lower() in (".mp4", ".mov", ".m4v"):
            cmd += ["-movflags", "+faststart"]
    else:
        cmd += ["-i", str(wav), "-af", chain, "-ar", "48000", "-c:a", "pcm_s24le"]
    subprocess.run([*cmd, str(dest)], check=True)
    return level


def before_after(f, dest, ab):
    """ab: the first 10 s of f, a beep, then the same 10 s of dest, both at -16 LUFS."""
    seconds = str(AB_SECONDS)
    part = "atrim=0:{s},asetpts=N/SR/TB,aformat=sample_rates=48000:channel_layouts=mono,loudnorm=I=-16:TP=-1.5"
    graph = (
        f"[0:a:0]{part.format(s=seconds)}[a];"
        f"[1:a:0]{part.format(s=seconds)}[b];"
        "sine=f=880:d=0.25:r=48000,volume=0.2,aformat=channel_layouts=mono[beep];"
        "anullsrc=r=48000:cl=mono,atrim=0:0.35[gap1];"
        "anullsrc=r=48000:cl=mono,atrim=0:0.35[gap2];"
        "[a][gap1][beep][gap2][b]concat=n=5:v=0:a=1[out]"
    )
    subprocess.run(
        ["ffmpeg", "-hide_banner", "-nostdin", "-loglevel", "error", "-y", "-i", str(f),
         "-i", str(dest), "-filter_complex", graph, "-map", "[out]", "-c:a", "libmp3lame",
         "-b:a", "192k", str(ab)],
        check=True,
    )  # fmt: skip


def studio(src, out):
    import numpy as np
    import torch

    music = os.environ.get("MUSIC", "off")
    if music not in ("off", "keep"):
        sys.exit(f"MUSIC must be off or keep: {music}")
    mix = env_float("MIX", 0.0, 0.0, 0.5)
    lufs = env_lufs()
    files = [
        f for f in inputs(src, AUDIO | VIDEO) if not f.stem.endswith(("_studio", "_ab"))
    ]
    if not files:
        sys.exit("no audio or video files: push the recordings first")
    print(
        f"MODEL Sidon v0.1 on cuda; MUSIC={music} MIX={mix:g} LUFS={lufs}", flush=True
    )
    t0 = time.time()
    sidon = load_sidon()
    demucs = None
    if music == "keep":
        from demucs.pretrained import get_model

        os.environ.setdefault("TORCH_HOME", str(MODELS / "torch"))
        demucs = get_model("htdemucs").eval()
    print(f"models ready in {time.time() - t0:.0f}s", flush=True)
    lines = []
    for f in files:
        if not has_audio(f):
            print(f"{f.name}: no sound track, skipped", flush=True)
            continue
        t1 = time.time()
        if demucs is None:
            voice, bed = read_pcm(f, RATE, 1)[:, 0], None
        else:  # Demucs works at 44.1 kHz in stereo
            parts = split(demucs, torch.from_numpy(read_pcm(f, 44100).T.copy()))
            names = list(demucs.sources)
            vocals = parts[names.index("vocals")]
            rest = (parts.sum(0) - vocals).T.numpy()
            vocals = vocals.mean(0).numpy()
            del parts
            free_gpu()
            import scipy.signal as ss

            voice = ss.resample_poly(vocals, 160, 147).astype(np.float32)
            bed = ss.resample_poly(rest, 160, 147, axis=0).astype(np.float32)
        seconds = len(voice) / RATE
        if seconds < 0.5:
            print(f"{f.name}: no sound, skipped", flush=True)
            continue
        clean = restore(sidon, voice)
        free_gpu()
        before, after = speech_level(voice), speech_level(clean)
        if after > 0:  # the restored voice at the level the voice had
            clean *= before / after
        if mix:
            clean = (1 - mix) * clean + mix * voice
        if bed is not None:
            n = min(len(clean), len(bed))
            clean = clean[:n, None] + bed[:n]
        else:
            clean = clean[:, None]
        suffix = f.suffix.lower() if f.suffix.lower() in VIDEO else ".wav"
        dest = pathlib.Path(out, f"{f.stem}_studio{suffix}")
        with tempfile.TemporaryDirectory() as tmp:
            wav = pathlib.Path(tmp, "studio.wav")
            write_wav(wav, clean, RATE)
            level = finish(f, wav, dest, lufs)
        ab = pathlib.Path(out, f"{f.stem}_ab.mp3")
        before_after(f, dest, ab)
        took = time.time() - t1
        note = f", {level:.0f} -> {lufs:.0f} LUFS" if lufs is not None else ""
        line = (
            f"{f.name}: {seconds:.1f}s in {took:.0f}s{note} -> {dest.name}, {ab.name}"
        )
        print(line, flush=True)
        lines.append(line)
    if not lines:
        sys.exit("no file had sound")
    head = f"prod ai studio: Sidon v0.1, MUSIC={music}, MIX={mix:g}, LUFS={lufs}\n"
    pathlib.Path(out, "studio.txt").write_text(
        head + "\n".join(lines) + f"\n\n{LICENCE}\n"
        "Listen to each _ab.mp3 first: the voice is drawn again, so very loud noise "
        "or two people talking at once can come out blurred.\n",
        encoding="utf-8",
    )
    print(
        f"done: {len(lines)} file(s) in {time.time() - t0:.0f}s; studio.txt", flush=True
    )
