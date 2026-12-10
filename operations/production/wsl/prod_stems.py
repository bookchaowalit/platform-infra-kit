"""prod-ai stems: split each song or video into the voice and the music.

  prod-ai stems <input> <out>

Demucs (Meta, MIT licence) splits the sound of every audio and video file into
the voice (singing or speech) and the rest. Output per file:
<name>_vocals.wav and <name>_music.wav (everything but the voice), with
STEMS=4 or 6 the instruments apart too; for a video also <name>_vocals.mp4 and
<name>_music.mp4, the picture with only that sound (the picture is copied, not
re-encoded). stems.txt gives the loudness of each part.

Settings (prod ai stems <project> KEY=VALUE):
  STEMS=2        2: vocals and music; 4: vocals, drums, bass, other;
                 6: vocals, drums, bass, guitar, piano, other
  QUALITY=fast   fast: htdemucs; best: htdemucs_ft, four models in turn, about
                 four times slower and a little cleaner (STEMS=2 or 4)
"""

import os
import pathlib
import subprocess
import sys
import time

from prod_ai import AUDIO, MODELS, VIDEO, env_int, inputs
from prod_dub import free_gpu, lufs, read_pcm

ORDER = ["vocals", "music", "drums", "bass", "guitar", "piano", "other"]


def write_wav(path, data, rate):
    """24-bit wav (data: samples x channels, float32)."""
    import numpy as np

    data = np.ascontiguousarray(data, dtype=np.float32)
    subprocess.run(
        ["ffmpeg", "-hide_banner", "-nostdin", "-loglevel", "error", "-y", "-f", "f32le",
         "-ar", str(rate), "-ac", str(data.shape[1]), "-i", "-", "-c:a", "pcm_s24le",
         str(path)],
        input=data.tobytes(), check=True,
    )  # fmt: skip


def with_sound(video, wav, dest):
    """The video's picture (copied) with wav as its only sound."""
    subprocess.run(
        ["ffmpeg", "-hide_banner", "-nostdin", "-loglevel", "error", "-y", "-i", str(video),
         "-i", str(wav), "-map", "0:v:0", "-map", "1:a:0", "-c:v", "copy", "-c:a", "aac",
         "-b:a", "192k", "-shortest", "-movflags", "+faststart", str(dest)],
        check=True,
    )  # fmt: skip


def has_picture(f):
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
         "stream=codec_type", "-of", "csv=p=0", str(f)],
        capture_output=True, text=True, check=False,
    ).stdout  # fmt: skip
    return "video" in out


def split(model, wav):
    """Demucs over one file: tensor (sources, channels, samples)."""
    import torch
    from demucs.apply import apply_model

    ref = wav.mean(0)
    mean, std = ref.mean(), ref.std() + 1e-8
    with torch.inference_mode():
        out = apply_model(
            model,
            ((wav - mean) / std)[None],
            device="cuda",
            split=True,
            overlap=0.25,
            progress=False,
        )[0]
    return out * std + mean


def stems(src, out):
    import torch
    from demucs.pretrained import get_model

    count = env_int("STEMS", 2, {2, 4, 6})
    quality = os.environ.get("QUALITY", "fast")
    if quality not in ("fast", "best"):
        sys.exit(f"QUALITY must be fast or best: {quality}")
    if count == 6 and quality == "best":
        sys.exit("QUALITY=best has no guitar and piano: use STEMS=2 or 4 with it")
    name = (
        "htdemucs_6s"
        if count == 6
        else "htdemucs_ft"
        if quality == "best"
        else "htdemucs"
    )
    files = inputs(src, AUDIO | VIDEO)
    os.environ.setdefault("TORCH_HOME", str(MODELS / "torch"))
    model = get_model(name).eval()
    rate = model.samplerate
    print(f"MODEL demucs {name} on cuda, {count} parts", flush=True)
    summary = []
    for f in files:
        t0 = time.time()
        pcm = read_pcm(f, rate)
        if len(pcm) < rate // 2:
            print(f"{f.name}: no sound, skipped")
            continue
        wav = torch.from_numpy(pcm.T.copy())
        parts = split(model, wav)
        sources = list(model.sources)
        vocals = parts[sources.index("vocals")]
        music = parts.sum(0) - vocals
        got = {"vocals": vocals, "music": music}
        if count > 2:
            got.update({s: parts[i] for i, s in enumerate(sources) if s != "vocals"})
        written, levels = [], []
        for part in sorted(got, key=ORDER.index):
            dest = pathlib.Path(out, f"{f.stem}_{part}.wav")
            write_wav(dest, got[part].T.numpy(), rate)
            written.append(dest.name)
            levels.append(f"{part} {lufs(dest):.1f} LUFS")
        del parts, wav
        free_gpu()
        line = f"{f.name}: " + ", ".join(levels)
        if lufs(pathlib.Path(out, f"{f.stem}_vocals.wav")) < -45:
            line += " (almost no voice found)"
        if f.suffix.lower() in VIDEO and has_picture(f):
            for part in ("vocals", "music"):
                dest = pathlib.Path(out, f"{f.stem}_{part}.mp4")
                with_sound(f, pathlib.Path(out, f"{f.stem}_{part}.wav"), dest)
                written.append(dest.name)
        summary.append(line)
        print(
            f"{f.name}: {len(pcm) / rate:.0f}s in {time.time() - t0:.0f}s -> "
            + ", ".join(written),
            flush=True,
        )
    if summary:
        head = f"prod ai stems: demucs {name}, STEMS={count}\n"
        body = "\n".join(summary) + "\n"
        pathlib.Path(out, "stems.txt").write_text(head + body, encoding="utf-8")
        print(body, end="")
