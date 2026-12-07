"""AI tools for the production pipeline, run on the WSL GPU (RTX 3050, 6 GB).

  prod-ai subs    <input> <out>   subtitles (.srt, .vtt) for each video/audio file
  prod-ai upscale <input> <out>   4x sharper images (Real-ESRGAN)
  prod-ai rmbg    <input> <out>   cut-out PNG with a transparent background
  prod-ai burn    <input> <out>   burn edited subtitles into their videos: each
                                  <name>.srt or .vtt in the folder goes into
                                  <name>.mp4 (or the only video there), giving
                                  <name>_subs.mp4 and a clean .srt/.vtt
  prod-ai denoise <input> <out>   less background noise in speech, then even
                                  loudness: <name>_clean.wav (or the video with
                                  its sound cleaned, picture untouched)
  prod-ai loudness <input> <out>  even loudness only: <name>_loud.wav (or video)
  prod-ai tts     <input> <out>   Thai voice-over from each <name>.txt (prod_tts.py,
                                  its own venv; settings there)
  prod-ai voice <sample> <folder> make a voice for tts from a 3-12 s recording:
                                  <folder>/voice.wav and voice.txt (what it says,
                                  from VOICE_TEXT or written down by Whisper)
  prod-ai subcheck <file.srt|.vtt>  check an edited subtitle file (no job needed)

<input> is a file or a folder (every matching file in it, not subfolders).
Settings come from the environment (prod run / prod ai pass KEY=VALUE):
  ONLY=<glob>        only files whose name matches, e.g. ONLY='*.mp4'
  subs:    SUB_LANG=th (or en, ja, auto), MODEL=large-v3 (or large-v3-turbo,
           medium), BURN=1 also writes <name>_subs.mp4 with the text burned in,
           MAXCHARS=38 characters per subtitle line
  burn:    MAXCHARS=38 (longer edited lines make the text smaller to fit),
           SUBFILES=a.srt/b.srt only these subtitle files (prod burn sets it)
  upscale: SCALE=4 (or 2), TILE=384 tile size (smaller uses less GPU memory)
  rmbg:    RMBG_MODEL=birefnet-general (or isnet-general-use, u2net)
  denoise: NR=12 noise reduction in dB (6 gentle - 30 strong), LUFS=-14 (off:
           no loudness change); loudness: LUFS=-14 (-16 podcasts, -23 broadcast)
Models are kept in ~/.cache/prod/models (downloaded on first use).
"""

import fnmatch
import hashlib
import os
import pathlib
import re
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


TIME_RE = re.compile(r"^(?:(\d+):)?(\d{1,2}):(\d{2})[,.](\d{1,3})$")
SUBS = {".srt", ".vtt"}


def parse_time(s):
    m = TIME_RE.match(s.strip())
    if not m:
        raise ValueError(s.strip())
    h, mi, se, ms = m.groups()
    if int(mi) > 59 or int(se) > 59:
        raise ValueError(s.strip())
    return int(h or 0) * 3600 + int(mi) * 60 + int(se) + int(ms.ljust(3, "0")) / 1000


def read_subs(path):
    """(cues, errors, warnings) of an edited .srt or .vtt. A cue is (start, end, text);
    problems name their line. Reads UTF-8 (with or without BOM), else Thai TIS-620."""
    raw = pathlib.Path(path).read_bytes()
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = raw.decode("cp874")
    lines = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    cues, errors, warnings = [], [], []
    i, prev = 0, None
    while i < len(lines):
        line = lines[i].strip()
        if "-->" not in line and re.match(r"^\d[\d:,.]*\s*[-=]+>?\s*\d", line):
            errors.append(f"line {i + 1}: write the arrow as --> : {line[:40]}")
            i += 1
            while i < len(lines) and lines[i].strip():
                i += 1
            continue
        if "-->" not in line:
            if (
                line
                and not line.isdigit()
                and not line.startswith(("WEBVTT", "NOTE", "STYLE", "REGION"))
            ):
                warnings.append(
                    f"line {i + 1}: not part of a subtitle, ignored: {line[:40]}"
                )
            i += 1
            continue
        n = i + 1
        left, _, right = line.partition("-->")
        right = right.split()[0] if right.split() else ""
        i += 1
        body = []
        while i < len(lines) and lines[i].strip():
            body.append(lines[i].strip())
            i += 1
        try:
            a, b = parse_time(left), parse_time(right)
        except ValueError as e:
            errors.append(f"line {n}: time not understood: {e} (use 00:01:02,500)")
            continue
        if b <= a:
            errors.append(
                f"line {n}: ends before it starts ({left.strip()} --> {right})"
            )
            continue
        if not body:
            errors.append(f"line {n}: no text under the time")
            continue
        if prev is not None and a < prev[0]:
            errors.append(
                f"line {n}: starts before the subtitle above it (out of order)"
            )
            continue
        if prev is not None and a < prev[1]:
            warnings.append(
                f"line {n}: overlaps the subtitle above it (both will show)"
            )
        cue = (a, b, "\n".join(body))
        cues.append(cue)
        prev = cue
    if not cues and not errors:
        errors.append("no subtitles found")
    return cues, errors, warnings


def duration(path):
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
        return None


def report_subs(path, cues, errors, warnings):
    name = pathlib.Path(path).name
    if errors:
        print(f"{name}: {len(errors)} problem(s) to fix")
    else:
        end = cues[-1][1]
        print(
            f"{name}: {len(cues)} subtitles, up to {int(end) // 60}:{int(end) % 60:02d}, ok"
        )
    for e in errors:
        print(f"  ERROR {e}")
    for w in warnings:
        print(f"  note  {w}")


def subcheck(path, _out=None):
    cues, errors, warnings = read_subs(path)
    report_subs(path, cues, errors, warnings)
    if errors:
        sys.exit(1)


def burn_edited(src, out):
    src = pathlib.Path(src)
    if not src.is_dir():
        sys.exit("burn needs the project folder (the video and its edited .srt/.vtt)")
    videos = inputs(src, VIDEO)
    subs_files = inputs(src, SUBS)
    if wanted := [n for n in os.environ.get("SUBFILES", "").split("/") if n]:
        subs_files = [f for f in subs_files if f.name in wanted]
        missing = set(wanted) - {f.name for f in subs_files}
        if missing:
            sys.exit("not in the project folder: " + ", ".join(sorted(missing)))
    by_stem = {v.stem: v for v in videos}
    pairs = []
    for sf in subs_files:
        video = by_stem.get(sf.stem)
        if video is None and len(videos) == 1:
            video = videos[0]
        if video is None:
            sys.exit(
                f"{sf.name}: no video named {sf.stem}.mp4 (or similar) in {src}; "
                "name the subtitle file after its video"
            )
        pairs.append((video, sf))
    if len({v for v, _ in pairs}) != len(pairs):
        sys.exit(
            "two subtitle files for the same video; keep one: "
            + ", ".join(s.name for _, s in pairs)
        )
    failed = False
    for video, sf in pairs:
        cues, errors, warnings = read_subs(sf)
        report_subs(sf, cues, errors, warnings)
        if errors:
            failed = True
            continue
        length = duration(video)
        if length and cues[-1][0] >= length:
            print(
                f"  note  the last subtitle starts after the video ends ({length:.0f}s)"
            )
        base = pathlib.Path(out, video.stem)
        write_subs(cues, base)
        longest = max(len(ln) for _, _, t in cues for ln in t.split("\n"))
        maxchars = max(env_int("MAXCHARS", 38), longest)
        t0 = time.time()
        burn(
            video,
            base.with_suffix(".srt"),
            pathlib.Path(out, f"{video.stem}_subs.mp4"),
            maxchars,
        )
        print(
            f"  burned into {video.stem}_subs.mp4 in {time.time() - t0:.0f}s (from {sf.name})"
        )
    if failed:
        sys.exit("fix the subtitle file(s) above, then run prod burn again")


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


# ---------------------------------------------------------------- audio


def env_lufs():
    raw = os.environ.get("LUFS", "-14")
    if raw == "off":
        return None
    try:
        value = float(raw)
    except ValueError:
        sys.exit(f"LUFS must be a number like -14, or off: {raw}")
    if not -30 <= value <= -9:
        sys.exit(f"LUFS must be between -30 and -9: {raw}")
    return value


def measure(path, pre):
    """Integrated loudness (LUFS) of `path` after the `pre` filters, or None if silent."""
    chain = ",".join(x for x in (pre, "ebur128=framelog=quiet") if x)
    err = subprocess.run(
        [
            "ffmpeg",
            "-hide_banner",
            "-nostdin",
            "-i",
            str(path),
            "-vn",
            "-af",
            chain,
            "-f",
            "null",
            "-",
        ],
        check=True,
        capture_output=True,
        text=True,
    ).stderr
    found = re.findall(r"^\s+I:\s+(-?[\d.]+|-inf) LUFS", err, re.MULTILINE)
    if not found or found[-1] == "-inf":
        return None
    return float(found[-1])


def clean_audio(f, dest, pre, lufs, gate=False):
    """Write `dest`: `f` through the `pre` filters, an optional gate for the pauses,
    then one fixed gain to `lufs` and a -1 dBTP limiter (no compression, so the
    noise in the pauses is not pulled up the way loudnorm's dynamic mode does)."""
    level = measure(f, pre)
    if level is None:
        sys.exit(f"{f.name}: no sound to measure")
    chain, note = [pre] if pre else [], ""
    if gate:  # what is 16 dB below the speech level (pauses) drops by up to 20 dB
        thr = 10 ** ((level - 16) / 20)
        chain.append(
            f"agate=threshold={thr:.6f}:ratio=3:range=0.1:attack=10:release=250"
        )
    if lufs is not None:
        chain += [f"volume={lufs - level:.2f}dB", "alimiter=limit=0.891:level=false"]
        note = f", {level:.0f} -> {lufs:.0f} LUFS"
    chain = ",".join(chain)
    cmd = [
        "ffmpeg",
        "-hide_banner",
        "-nostdin",
        "-loglevel",
        "error",
        "-y",
        "-i",
        str(f),
    ]
    if f.suffix.lower() in VIDEO:
        acodec = (
            ["-c:a", "libopus", "-b:a", "160k"]
            if f.suffix.lower() == ".webm"
            else ["-c:a", "aac", "-b:a", "192k"]
        )
        cmd += [
            "-map",
            "0:v?",
            "-map",
            "0:a:0",
            "-c:v",
            "copy",
            "-af",
            chain,
            "-ar",
            "48000",
            *acodec,
        ]
        cmd += (
            ["-movflags", "+faststart"]
            if f.suffix.lower() in (".mp4", ".mov", ".m4v")
            else []
        )
    else:
        cmd += ["-vn", "-af", chain, "-ar", "48000", "-c:a", "pcm_s24le"]
    subprocess.run(cmd + [str(dest)], check=True)
    return note


def has_audio(f):
    out = subprocess.run(
        [
            "ffprobe",
            "-v",
            "error",
            "-select_streams",
            "a",
            "-show_entries",
            "stream=index",
            "-of",
            "csv=p=0",
            str(f),
        ],
        check=False,
        capture_output=True,
        text=True,
    ).stdout
    return bool(out.strip())


def audio_tool(src, out, tag, pre, gate=False):
    lufs = env_lufs()
    if lufs is None and not pre:
        sys.exit("LUFS=off leaves nothing to do")
    for f in inputs(src, VIDEO | AUDIO):
        if not has_audio(f):
            print(f"{f.name}: no sound track, skipped", flush=True)
            continue
        suffix = f.suffix.lower() if f.suffix.lower() in VIDEO else ".wav"
        dest = pathlib.Path(out, f"{f.stem}_{tag}{suffix}")
        t0 = time.time()
        note = clean_audio(f, dest, pre, lufs, gate)
        print(f"{f.name}: -> {dest.name} in {time.time() - t0:.0f}s{note}", flush=True)


def denoise(src, out):
    nr = env_int("NR", 12)
    if not 6 <= nr <= 30:
        sys.exit(f"NR must be between 6 and 30: {nr}")
    # Rumble below 80 Hz goes; afftdn tracks the noise floor as it changes (tn=1);
    # a gentle gate then lowers what is left in the pauses.
    audio_tool(
        src, out, "clean", f"highpass=f=80,afftdn=nr={nr}:nf=-40:tn=1", gate=True
    )


def loudness(src, out):
    audio_tool(src, out, "loud", "")


def voice(sample, folder):
    """A tts voice: 24 kHz mono voice.wav (silence trimmed) and voice.txt."""
    sample, folder = pathlib.Path(sample), pathlib.Path(folder)
    if sample.suffix.lower() not in AUDIO | VIDEO:
        sys.exit(f"{sample.name}: give an audio or video file")
    folder.mkdir(parents=True, exist_ok=True)
    wav = folder / "voice.wav"
    trim = "silenceremove=start_periods=1:start_threshold=-45dB,areverse,silenceremove=start_periods=1:start_threshold=-45dB,areverse"
    with tempfile.TemporaryDirectory() as tmp:
        tmpwav = pathlib.Path(tmp, "voice.wav")
        subprocess.run(
            [
                "ffmpeg",
                "-hide_banner",
                "-nostdin",
                "-loglevel",
                "error",
                "-y",
                "-i",
                str(sample),
                "-vn",
                "-af",
                f"{trim},loudnorm=I=-20:TP=-2",
                "-ac",
                "1",
                "-ar",
                "24000",
                str(tmpwav),
            ],
            check=True,
        )
        length = duration(tmpwav) or 0
        if not 3 <= length <= 12:
            sys.exit(
                f"{sample.name}: {length:.1f}s of speech; use 3-12 s (5-10 s is best), one person, no music"
            )
        shutil.copy(tmpwav, wav)
    text = os.environ.get("VOICE_TEXT", "").strip()
    if not text:
        from faster_whisper import WhisperModel

        model = WhisperModel(
            os.environ.get("MODEL", "large-v3"),
            device="cuda",
            compute_type="int8_float16",
            download_root=str(MODELS / "whisper"),
        )
        segments, _info = model.transcribe(
            load_audio(wav), language="th", beam_size=5, vad_filter=False
        )
        text = " ".join(s.text.strip() for s in segments).strip()
        if not text:
            sys.exit("Whisper heard no words; give the text with VOICE_TEXT='...'")
        print(
            "Whisper wrote down what the sample says; check it word for word (fix with VOICE_TEXT):"
        )
    (folder / "voice.txt").write_text(text + "\n", encoding="utf-8")
    print(f"voice {folder.name}: {length:.1f}s\n  {text}")


TOOLS = {
    "subs": subs,
    "upscale": upscale,
    "rmbg": rmbg,
    "burn": burn_edited,
    "denoise": denoise,
    "loudness": loudness,
    "voice": voice,
}


def main():
    if len(sys.argv) == 3 and sys.argv[1] == "subcheck":
        if not pathlib.Path(sys.argv[2]).is_file():
            sys.exit(f"not found: {sys.argv[2]}")
        subcheck(sys.argv[2])
        return
    if len(sys.argv) != 4 or sys.argv[1] not in TOOLS:
        sys.exit(__doc__)
    tool, src, out = sys.argv[1:]
    if not pathlib.Path(src).exists():
        sys.exit(f"input not found: {src}")
    if tool != "voice":
        pathlib.Path(out).mkdir(parents=True, exist_ok=True)
    if tool in ("subs", "rmbg", "voice"):
        import onnxruntime  # used by rembg and by Whisper's voice detection

        onnxruntime.set_default_logger_severity(
            3
        )  # hide WSL /sys/class/drm device-discovery warnings
    TOOLS[tool](src, out)


if __name__ == "__main__":
    main()
