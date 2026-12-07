"""AI tools for the production pipeline, run on the WSL GPU (RTX 3050, 6 GB).

  prod-ai subs    <input> <out>   subtitles (.srt, .vtt) for each video/audio file
  prod-ai upscale <input> <out>   4x sharper images (Real-ESRGAN)
  prod-ai rmbg    <input> <out>   cut-out PNG with a transparent background

<input> is a file or a folder (every matching file in it, not subfolders).
Settings come from the environment (prod run / prod ai pass KEY=VALUE):
  ONLY=<glob>        only files whose name matches, e.g. ONLY='*.mp4'
  subs:    SUB_LANG=th (or en, ja, auto), MODEL=large-v3 (or large-v3-turbo,
           medium), BURN=1 also writes <name>_subs.mp4 with the text burned in,
           MAXCHARS=38 characters per subtitle line
  upscale: SCALE=4 (or 2), TILE=384 tile size (smaller uses less GPU memory)
  rmbg:    RMBG_MODEL=birefnet-general (or isnet-general-use, u2net)
Models are kept in ~/.cache/prod/models (downloaded on first use).
"""

import fnmatch
import hashlib
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile
import time

MODELS = pathlib.Path.home() / ".cache/prod/models"
VIDEO = {".mp4", ".mov", ".mkv", ".webm", ".m4v"}
AUDIO = {".mp3", ".wav", ".m4a", ".flac", ".aac", ".ogg"}
IMAGE = {".png", ".jpg", ".jpeg", ".webp", ".tif", ".tiff", ".bmp"}
ESRGAN_URL = "https://github.com/xinntao/Real-ESRGAN/releases/download/v0.1.0/RealESRGAN_x4plus.pth"
ESRGAN_SHA256 = "4fa0d38905f75ac06eb49a7951b426670021be3018265fd191d2125df9d682f1"


def inputs(src, kinds):
    src = pathlib.Path(src)
    files = [src] if src.is_file() else sorted(p for p in src.iterdir() if p.is_file())
    only = os.environ.get("ONLY")
    files = [
        p
        for p in files
        if p.suffix.lower() in kinds and not p.name.startswith((".", "_"))
    ]
    if only:
        files = [p for p in files if fnmatch.fnmatch(p.name, only)]
    if not files:
        sys.exit(f"no matching files in {src}" + (f" (ONLY={only})" if only else ""))
    return files


def env_int(name, default, allowed=None):
    raw = os.environ.get(name, str(default))
    try:
        value = int(raw)
    except ValueError:
        sys.exit(f"{name} must be a number: {raw}")
    if allowed and value not in allowed:
        sys.exit(f"{name} must be one of {sorted(allowed)}: {value}")
    return value


# ---------------------------------------------------------------- subtitles


def stamp(t, sep):
    ms = round(t * 1000)
    h, ms = divmod(ms, 3_600_000)
    m, ms = divmod(ms, 60_000)
    s, ms = divmod(ms, 1000)
    return f"{h:02}:{m:02}:{s:02}{sep}{ms:03}"


def phrases(words):
    """Group Whisper tokens into phrases that end at a space. Thai has no spaces
    between words, so Whisper's "words" there are pieces of words: lines must
    break only where the text has a space (or at a pause)."""
    group = []
    for w in words:
        if group and (w.word.startswith(" ") or w.start - group[-1].end >= 0.6):
            yield group
            group = []
        group.append(w)
    if group:
        yield group


def cues(segments, maxchars):
    """Short subtitle cues: up to maxchars per line, a new line after a pause of
    0.6 s or more or sentence punctuation, never in the middle of a phrase
    (unless one phrase alone is far too long)."""
    out, cur = [], []

    def text(ws):
        return "".join(w.word for w in ws).strip()

    def flush():
        if cur and text(cur):
            out.append((cur[0].start, cur[-1].end, text(cur)))
        cur.clear()

    for seg in segments:
        for ph in phrases(seg.words or []):
            if cur and (
                len(text(cur + ph)) > maxchars or ph[0].start - cur[-1].end >= 0.6
            ):
                flush()
            if (
                len(text(ph)) > maxchars * 1.6
            ):  # no space for a long stretch: cut by length
                for w in ph:
                    if cur and len(text(cur + [w])) > maxchars:
                        flush()
                    cur.append(w)
            else:
                cur.extend(ph)
            if text(cur)[-1:] in ".?!。？！":
                flush()
        flush()
    return out


def write_subs(cue_list, base):
    srt = [
        f"{i}\n{stamp(a, ',')} --> {stamp(b, ',')}\n{t}\n"
        for i, (a, b, t) in enumerate(cue_list, 1)
    ]
    base.with_suffix(".srt").write_text("\n".join(srt), encoding="utf-8")
    vtt = ["WEBVTT\n"] + [
        f"{stamp(a, '.')} --> {stamp(b, '.')}\n{t}\n" for a, b, t in cue_list
    ]
    base.with_suffix(".vtt").write_text("\n".join(vtt), encoding="utf-8")


def nvenc_ok():
    probe = [
        "ffmpeg",
        "-hide_banner",
        "-loglevel",
        "error",
        "-f",
        "lavfi",
        "-i",
        "color=black:s=256x256",
    ]
    probe += ["-t", "0.2", "-c:v", "h264_nvenc", "-f", "null", "-"]
    return subprocess.run(probe, check=False, capture_output=True).returncode == 0


def burn(video, srt, dest, maxchars):
    # libass scales SRT text by video height (288 units); Thai has no spaces to wrap at,
    # so size the font for a full line of maxchars to fit 85% of the width
    # (Noto Sans Thai Bold averages about 0.33 em per character, marks included).
    probe = [
        "ffprobe",
        "-v",
        "error",
        "-select_streams",
        "v:0",
        "-show_entries",
        "stream=width,height",
    ]
    w, h = map(
        int,
        subprocess.run(
            probe + ["-of", "csv=p=0", str(video)],
            check=True,
            capture_output=True,
            text=True,
        ).stdout.split(",")[:2],
    )
    size = min(17.0, 0.85 * w / (maxchars * 0.33) / (h / 288))
    style = f"FontName=Noto Sans Thai,Bold=1,FontSize={size:.1f},Outline=1.6,Shadow=0,MarginV=24"
    venc = [
        "-c:v",
        "h264_nvenc",
        "-preset",
        "p5",
        "-rc",
        "vbr",
        "-cq",
        "19",
        "-b:v",
        "0",
    ]
    if not nvenc_ok():
        venc = ["-c:v", "libx264", "-preset", "slow", "-crf", "18"]
    with tempfile.TemporaryDirectory() as tmp:
        plain = pathlib.Path(
            tmp, "s.srt"
        )  # libass filter paths: keep them free of special characters
        shutil.copy(srt, plain)
        cmd = ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-i", str(video)]
        cmd += [
            "-vf",
            f"subtitles={plain}:charenc=UTF-8:force_style='{style}',format=yuv420p",
        ]
        cmd += venc + ["-c:a", "copy", "-movflags", "+faststart", str(dest)]
        subprocess.run(cmd, check=True)


def load_audio(path):
    """16 kHz mono float32 samples, decoded by ffmpeg (handles any format it reads)."""
    import numpy as np

    cmd = [
        "ffmpeg",
        "-hide_banner",
        "-loglevel",
        "error",
        "-i",
        str(path),
        "-vn",
        "-ac",
        "1",
        "-ar",
        "16000",
    ]
    raw = subprocess.run(
        cmd + ["-f", "f32le", "-"], check=True, capture_output=True
    ).stdout
    return np.frombuffer(raw, dtype=np.float32)


def subs(src, out):
    from faster_whisper import WhisperModel

    files = inputs(src, VIDEO | AUDIO)
    lang = os.environ.get("SUB_LANG", "th")
    name = os.environ.get("MODEL", "large-v3")
    maxchars = env_int("MAXCHARS", 38)
    t0 = time.time()
    model = WhisperModel(
        name,
        device="cuda",
        compute_type="int8_float16",
        download_root=str(MODELS / "whisper"),
    )
    print(
        f"MODEL whisper {name} on cuda, loaded in {time.time() - t0:.0f}s", flush=True
    )
    for f in files:
        t0 = time.time()
        segments, info = model.transcribe(
            load_audio(f),
            language=None if lang == "auto" else lang,
            beam_size=5,
            word_timestamps=True,
            vad_filter=True,
            condition_on_previous_text=False,
        )
        cue_list = cues(segments, maxchars)
        base = pathlib.Path(out, f.stem)
        write_subs(cue_list, base)
        took = time.time() - t0
        print(
            f"{f.name}: {len(cue_list)} lines, language {info.language}, {info.duration:.0f}s audio in {took:.0f}s"
        )
        if os.environ.get("BURN") == "1" and f.suffix.lower() in VIDEO:
            burn(
                f,
                base.with_suffix(".srt"),
                pathlib.Path(out, f"{f.stem}_subs.mp4"),
                maxchars,
            )
            print(f"  burned in: {f.stem}_subs.mp4")


# ---------------------------------------------------------------- upscale


def esrgan_weights():
    path = MODELS / "realesrgan" / "RealESRGAN_x4plus.pth"
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".part")
        print(f"downloading {ESRGAN_URL}", flush=True)
        subprocess.run(
            ["curl", "-fsSL", "--proto", "=https", "-o", str(tmp), ESRGAN_URL],
            check=True,
        )
        digest = hashlib.sha256(tmp.read_bytes()).hexdigest()
        if digest != ESRGAN_SHA256:
            tmp.unlink()
            sys.exit(f"Real-ESRGAN weights: unexpected checksum {digest}")
        tmp.rename(path)
    return path


def upscale(src, out):
    import numpy as np
    import torch
    from PIL import Image
    from spandrel import ModelLoader

    files = inputs(src, IMAGE)
    scale = env_int("SCALE", 4, {2, 4})
    tile = env_int("TILE", 384)
    pad = 16
    model = ModelLoader().load_from_file(str(esrgan_weights()))
    half = model.supports_half
    model = model.cuda().eval()
    if half:
        model.model.half()
    s = model.scale
    print(
        f"MODEL Real-ESRGAN x{s} on {torch.cuda.get_device_name(0)}, fp16={half}, tile {tile}",
        flush=True,
    )
    for f in files:
        t0 = time.time()
        img = Image.open(f)
        alpha = img.getchannel("A") if "A" in img.getbands() else None
        rgb = np.asarray(img.convert("RGB"), dtype=np.float32) / 255.0
        h, w, _ = rgb.shape
        x = torch.from_numpy(rgb).permute(2, 0, 1).unsqueeze(0).cuda()
        x = x.half() if half else x
        result = torch.zeros(
            (1, 3, h * s, w * s), dtype=x.dtype
        )  # in RAM: a 4x image can outgrow 6 GB
        with torch.inference_mode():
            for y0 in range(0, h, tile):
                for x0 in range(0, w, tile):
                    y1, x1 = min(y0 + tile, h), min(x0 + tile, w)
                    ya, xa = max(y0 - pad, 0), max(x0 - pad, 0)
                    yb, xb = min(y1 + pad, h), min(x1 + pad, w)
                    up = model(x[:, :, ya:yb, xa:xb])
                    oy, ox = (y0 - ya) * s, (x0 - xa) * s
                    result[:, :, y0 * s : y1 * s, x0 * s : x1 * s] = up[
                        :, :, oy : oy + (y1 - y0) * s, ox : ox + (x1 - x0) * s
                    ].cpu()
        arr = (
            (result[0].float().clamp(0, 1).permute(1, 2, 0).numpy() * 255)
            .round()
            .astype(np.uint8)
        )
        big = Image.fromarray(arr)
        if alpha is not None:
            big.putalpha(alpha.resize(big.size, Image.LANCZOS))
        if scale != s:
            big = big.resize((w * scale, h * scale), Image.LANCZOS)
        dest = pathlib.Path(out, f"{f.stem}_x{scale}.png")
        big.save(dest, optimize=False, compress_level=6)
        print(
            f"{f.name}: {w}x{h} -> {big.width}x{big.height} in {time.time() - t0:.1f}s",
            flush=True,
        )
        del x, result
        torch.cuda.empty_cache()


# ---------------------------------------------------------------- background removal


def rmbg(src, out):
    os.environ.setdefault("U2NET_HOME", str(MODELS / "rembg"))
    from PIL import Image
    from rembg import new_session, remove

    files = inputs(src, IMAGE)
    name = os.environ.get("RMBG_MODEL", "birefnet-general")
    providers = ["CUDAExecutionProvider", "CPUExecutionProvider"]
    t0 = time.time()
    session = new_session(name, providers=providers)
    used = session.inner_session.get_providers()[0]
    print(
        f"MODEL rembg {name} on {used}, loaded in {time.time() - t0:.0f}s", flush=True
    )
    for f in files:
        t0 = time.time()
        cut = remove(Image.open(f).convert("RGB"), session=session)
        dest = pathlib.Path(out, f"{f.stem}_cutout.png")
        cut.save(dest)
        print(
            f"{f.name}: {cut.width}x{cut.height} cut-out in {time.time() - t0:.1f}s",
            flush=True,
        )


TOOLS = {"subs": subs, "upscale": upscale, "rmbg": rmbg}


def main():
    if len(sys.argv) != 4 or sys.argv[1] not in TOOLS:
        sys.exit(__doc__)
    tool, src, out = sys.argv[1:]
    if not pathlib.Path(src).exists():
        sys.exit(f"input not found: {src}")
    pathlib.Path(out).mkdir(parents=True, exist_ok=True)
    import onnxruntime  # used by rembg and by Whisper's voice detection

    onnxruntime.set_default_logger_severity(
        3
    )  # hide WSL /sys/class/drm device-discovery warnings
    TOOLS[tool](src, out)


if __name__ == "__main__":
    main()
