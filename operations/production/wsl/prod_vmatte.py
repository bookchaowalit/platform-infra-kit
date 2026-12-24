"""Video background removal for prod-ai rmbg: a matte for every frame.

prod ai rmbg takes videos as well as pictures. Each frame's matte comes from
IS-Net (isnet-general-use) on the GPU, about half a second a frame on the RTX
3050. RMBG_MODEL=birefnet-general (the pictures' model) gives finer hair and
edges at about 10 s a frame on the CPU (it does not fit the 6 GB card and is
slower there). CLOUD=1 is fast with fine edges, and paid. Where the
picture hardly changes from the frame before, the matte is mixed with the last
one (SMOOTH), so still edges do not flicker while moving ones stay sharp.

Output per video:
  <name>_alpha.mov   ProRes 4444 with transparency and the original sound,
                     for Final Cut Pro (or any editor that reads alpha)
  <name>_matte.mp4   the matte alone, white = kept, for other editors
  <name>_bg.mp4      only with BG=: the person or thing over a new background,
                     H.264 with the original sound
  <name>_check.jpg   four frames over a checkerboard, to look at the edges

Settings:
  BG=#00B140       a colour; BG=blur the video's own background blurred;
                   BG=<file> a picture or video pushed into the same project
                   (a video is looped or cut to length)
  SMOOTH=0.4       how much a still part's matte follows the last frame
                   (0 = every frame on its own, up to 0.8)
  CLOUD=1          make the matte on fal.ai instead (BEN v2 video, $0.001 a
                   megapixel: about $0.50 for 8 s of 1080x1920 at 30 fps), when
                   the GPU is busy or for long videos; see prod_cloud.py
"""

import os
import pathlib
import subprocess
import sys
import tempfile
import time

import numpy as np

from prod_ai import IMAGE, VIDEO, video_info
from prod_gen import env_float


def frames(f, w, h, loop=False, alpha=False):
    """RGB frames of a video as (h, w, 3) uint8 arrays, scaled to cover w x h;
    alpha=True: the transparency of a VP9 WebM as (h, w) arrays instead."""
    cmd = ["ffmpeg", "-hide_banner", "-nostdin", "-loglevel", "error"]
    if loop:
        cmd += ["-stream_loop", "-1"]
    if alpha:
        cmd += ["-c:v", "libvpx-vp9"]  # the decoder that reads the alpha layer
    fit = f"scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h},setsar=1"
    cmd += [
        "-i",
        str(f),
        "-vf",
        f"alphaextract,{fit}" if alpha else fit,
        "-f",
        "rawvideo",
        "-pix_fmt",
        "gray" if alpha else "rgb24",
        "-",
    ]
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE)
    size = w * h * (1 if alpha else 3)
    try:
        while True:
            buf = proc.stdout.read(size)
            if len(buf) < size:
                break
            yield np.frombuffer(buf, np.uint8).reshape((h, w) if alpha else (h, w, 3))
    finally:
        # stopped early (looped background, a longer remote matte): kill ffmpeg
        # before closing the pipe, so it does not print a broken-pipe error
        proc.kill()
        proc.wait()
        proc.stdout.close()


def writer(src, dest, w, h, fps, pix_in, codec):
    """An ffmpeg process that takes raw frames on stdin, with src's sound."""
    cmd = ["ffmpeg", "-hide_banner", "-nostdin", "-loglevel", "error", "-y"]
    cmd += ["-f", "rawvideo", "-pix_fmt", pix_in, "-s", f"{w}x{h}"]
    cmd += ["-r", f"{fps.numerator}/{fps.denominator}", "-i", "-", "-i", str(src)]
    cmd += ["-map", "0:v", "-map", "1:a?", *codec, "-shortest", str(dest)]
    return subprocess.Popen(cmd, stdin=subprocess.PIPE)


PRORES = ["-c:v", "prores_ks", "-profile:v", "4444", "-pix_fmt", "yuva444p10le"]
PRORES += ["-alpha_bits", "16", "-vendor", "apl0", "-c:a", "aac", "-b:a", "192k"]


def h264():
    # x264 on the CPU: NVENC would take GPU memory from the matte model (6 GB card)
    # and push it into slow shared memory; the model sets the pace anyway
    enc = ["-c:v", "libx264", "-preset", "medium", "-crf", "18"]
    return [*enc, "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k"]


def background(spec, folder, w, h):
    """A function frame_index, rgb -> background (h, w, 3) float32, or None."""
    if not spec:
        return None
    if spec.startswith("#") and len(spec) == 7:
        try:
            colour = np.array([int(spec[i : i + 2], 16) for i in (1, 3, 5)], np.float32)
        except ValueError:
            sys.exit(f"BG colour must be like #00B140: {spec}")
        plain = np.broadcast_to(colour, (h, w, 3))
        return lambda _i, _rgb: plain
    if spec == "blur":
        import cv2

        k = max(w, h) / 40
        return lambda _i, rgb: cv2.GaussianBlur(rgb, (0, 0), k).astype(np.float32)
    path = pathlib.Path(folder, spec)
    if not path.is_file():
        sys.exit(f"BG: no file {spec!r} in the project (push it with the videos)")
    if path.suffix.lower() in IMAGE:
        from PIL import Image, ImageOps

        with Image.open(path) as im:
            pic = ImageOps.fit(ImageOps.exif_transpose(im).convert("RGB"), (w, h))
        still = np.asarray(pic, np.float32)
        return lambda _i, _rgb: still
    if path.suffix.lower() in VIDEO:
        stream = frames(path, w, h, loop=True)
        return lambda _i, _rgb: next(stream).astype(np.float32)
    sys.exit(f"BG must be a colour (#00B140), blur, or a picture or video: {spec}")


def checker(h, w, size=24):
    yy, xx = np.mgrid[0:h, 0:w]
    light = ((yy // size + xx // size) % 2).astype(np.float32)
    return (150 + 60 * light)[..., None].repeat(3, axis=2)


def cloud_alpha(f, w, h, info, tmp):
    """The video's matte made on fal.ai: an iterator of (h, w) uint8 frames."""
    from prod_cloud import Cloud, file_url

    cost = 0.001 * w * h / 1e6 * max(info["frames"], 1)
    with Cloud() as cloud:
        what = f"{f.name} ({info['frames']} frames)"
        cloud.approve("fal-ai/ben/v2/video", cost, what)
        res = cloud.run(
            "fal-ai/ben/v2/video",
            {"video_url": cloud.upload(f), "output_format": "webm"},
            cost,
            what,
        )
        cut = cloud.fetch(file_url(res, "video"), pathlib.Path(tmp) / "cut.webm")
    return frames(cut, w, h, alpha=True)


GPU_MODELS = {"isnet-general-use", "isnet-anime", "u2net", "u2netp", "silueta"}
_SESSION = {}


def session():
    """The matte model for videos, made once per job."""
    name = os.environ.get("RMBG_MODEL", "").strip() or "isnet-general-use"
    if name not in _SESSION:
        import onnxruntime
        from rembg import new_session

        cuda = name in GPU_MODELS
        if cuda:
            # CUDA and cuDNN come from the venv's nvidia packages; without this
            # onnxruntime cannot find libcublasLt and quietly uses the CPU
            onnxruntime.preload_dlls()
        providers = ["CUDAExecutionProvider"] if cuda else []
        t0 = time.time()
        s = new_session(name, providers=[*providers, "CPUExecutionProvider"])
        used = s.inner_session.get_providers()[0]
        print(
            f"MODEL rembg {name} on {used} for video, {time.time() - t0:.0f}s",
            flush=True,
        )
        _SESSION[name] = s
    return _SESSION[name]


def matte(f, out):
    with tempfile.TemporaryDirectory() as tmp:
        return _matte(f, out, tmp)


def _matte(f, out, tmp):
    from PIL import Image

    info = video_info(f)
    if info is None or not info["fps"]:
        print(f"{f.name}: no picture or frame rate; skipped")
        return False
    w, h, fps = info["w"], info["h"], info["fps"]
    w2, h2 = w - w % 2, h - h % 2  # even sides for the encoders
    smooth = env_float("SMOOTH", 0.4, 0, 0.8)
    bg = background(os.environ.get("BG", "").strip(), f.parent, w2, h2)
    out = pathlib.Path(out)
    alpha_out = writer(f, out / f"{f.stem}_alpha.mov", w2, h2, fps, "rgba", PRORES)
    matte_out = writer(f, out / f"{f.stem}_matte.mp4", w2, h2, fps, "gray", h264())
    bg_out = None
    if bg is not None:
        bg_out = writer(f, out / f"{f.stem}_bg.mp4", w2, h2, fps, "rgb24", h264())
    total = info["frames"] or 1
    remote = (
        cloud_alpha(f, w2, h2, info, tmp) if os.environ.get("CLOUD") == "1" else None
    )
    model = session() if remote is None else None
    picks = {max(0, round(total * k / 5)) for k in (1, 2, 3, 4)}
    shots, prev_a, prev_rgb, n, t0 = [], None, None, 0, time.time()
    for rgb in frames(f, w2, h2):
        if remote is not None:
            a = next(remote, None)
            if a is None:
                break  # the cloud matte ended a frame early
            a = a.astype(np.float32) / 255
        else:
            mask = model.predict(Image.fromarray(rgb))[0]
            a = np.asarray(mask.resize((w2, h2), Image.BILINEAR), np.float32) / 255
        a = np.where(a >= 0.98, 1.0, np.where(a <= 0.02, 0.0, a))
        if prev_a is not None and smooth > 0:
            import cv2

            moved = (
                np.abs(rgb.astype(np.int16) - prev_rgb).max(axis=2).astype(np.float32)
            )
            still = cv2.GaussianBlur(moved, (0, 0), 3) < 12
            a = np.where(still, (1 - smooth) * a + smooth * prev_a, a)
        prev_a, prev_rgb = a, rgb.astype(np.int16)
        a8 = (a * 255).round().astype(np.uint8)
        alpha_out.stdin.write(np.dstack([rgb, a8]).tobytes())
        matte_out.stdin.write(a8.tobytes())
        if bg_out is not None:
            k = a[..., None]
            done = rgb * k + bg(n, rgb) * (1 - k)
            bg_out.stdin.write(done.round().clip(0, 255).astype(np.uint8).tobytes())
        if n in picks:
            k = a[..., None]
            shots.append((rgb * k + checker(h2, w2) * (1 - k)).astype(np.uint8))
        n += 1
        if n % 100 == 0:
            rate = n / (time.time() - t0)
            print(f"  {n}/{total} frames, {rate:.1f}/s", flush=True)
    for p in (alpha_out, matte_out, bg_out):
        if p is not None:
            p.stdin.close()
            if p.wait() != 0:
                sys.exit(f"{f.name}: ffmpeg could not write the output")
    if shots:
        tiles = [Image.fromarray(s) for s in shots]
        for t in tiles:
            t.thumbnail((480, 480))
        sheet = Image.new(
            "RGB",
            (
                sum(t.width for t in tiles) + 8 * (len(tiles) - 1),
                max(t.height for t in tiles),
            ),
            (24, 24, 24),
        )
        x = 0
        for t in tiles:
            sheet.paste(t, (x, 0))
            x += t.width + 8
        sheet.save(out / f"{f.stem}_check.jpg", quality=88)
    took = time.time() - t0
    print(
        f"{f.name}: {n} frames {w2}x{h2} in {took:.0f}s ({n / took:.1f} frames/s)"
        f" -> {f.stem}_alpha.mov, {f.stem}_matte.mp4"
        + (f", {f.stem}_bg.mp4" if bg_out is not None else ""),
        flush=True,
    )
    return True
