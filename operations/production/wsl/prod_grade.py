"""prod-ai grade: one colour look over every clip and picture, or their colours
matched to a reference, through a 3D LUT (offline; numpy and ffmpeg).

  prod-ai grade <project-folder> <out>
  prod-ai lutlist                  the built-in looks and the LUT library

Settings:
  LUT=film         a look: a built-in one (warm, cool, teal-orange, film, bw,
                   vivid, fade), a .cube file pushed into the project, or one
                   in the library ~/art/luts (prod lut add file.cube)
  MATCH=ref.jpg    match every file's colours (brightness, contrast, colour
                   cast and saturation) to this picture or clip in the
                   project; MATCH=first: to the first file by name. The
                   reference itself is left as it is.
  STRENGTH=1.0     how much of the change to use (0.1-1.0)
  With both, the colours are matched first and the look goes on top.

Output: <name>_graded.<ext> (video: H.264 quality 18, sound copied; pictures
in their own format), <name>_grade.cube (the LUT used, 33 points, for Final
Cut Pro or any editor), grade.jpg (before and after, one row per file) and
grade.txt.
"""

import math
import os
import pathlib
import subprocess
import sys
import tempfile

import numpy as np

from prod_ai import IMAGE, VIDEO, inputs, nvenc_ok

LIBRARY = pathlib.Path.home() / "art/luts"
SIZE = 33
MAX_L, MAX_AB = 15, 10  # the most MATCH moves lightness and colour (Lab units)


# ---------------------------------------------------------------- colour helpers


def luma(rgb):
    return rgb @ np.array([0.2126, 0.7152, 0.0722], dtype=np.float32)


def saturate(rgb, amount):
    y = luma(rgb)[..., None]
    return y + (rgb - y) * amount


def curve(x, contrast):
    """An S-curve around mid grey: contrast > 1 adds, < 1 removes."""
    x = np.clip(x, 0, 1)
    k = 1 / (1 + np.exp(-contrast * 4 * (x - 0.5)))
    lo, hi = 1 / (1 + math.exp(contrast * 2)), 1 / (1 + math.exp(-contrast * 2))
    return (k - lo) / (hi - lo)


def tint(rgb, shadows, highlights, amount):
    """Split toning: shadows toward one colour, highlights toward another."""
    y = luma(rgb)[..., None]
    w = np.clip((y - 0.15) / 0.7, 0, 1)
    shift = (1 - w) * np.array(shadows, dtype=np.float32) + w * np.array(
        highlights, dtype=np.float32
    )
    return rgb + (shift - 0.5) * amount


def look_warm(rgb):
    return saturate(rgb * np.array([1.06, 1.0, 0.9], dtype=np.float32), 1.05)


def look_cool(rgb):
    return saturate(rgb * np.array([0.93, 1.0, 1.07], dtype=np.float32), 0.97)


def look_teal_orange(rgb):
    out = tint(rgb, (0.38, 0.55, 0.6), (0.62, 0.5, 0.38), 0.35)
    return saturate(curve(out, 1.1), 1.1)


def look_film(rgb):
    out = curve(rgb, 1.15) * 0.92 + 0.05  # contrast, then blacks lifted, whites eased
    out = out * np.array([1.03, 1.0, 0.95], dtype=np.float32)
    return saturate(out, 0.9)


def look_bw(rgb):
    y = curve(luma(rgb), 1.15)
    return np.repeat(y[..., None], 3, axis=-1)


def look_vivid(rgb):
    return saturate(curve(rgb, 1.12), 1.3)


def look_fade(rgb):
    return saturate(rgb * 0.85 + 0.08, 0.8)


LOOKS = {
    "warm": (look_warm, "warmer white balance, a little more colour"),
    "cool": (look_cool, "cooler white balance"),
    "teal-orange": (
        look_teal_orange,
        "teal shadows, warm skin and highlights (film trailer)",
    ),
    "film": (look_film, "soft contrast, lifted blacks, warm and slightly muted"),
    "bw": (look_bw, "black and white with some contrast"),
    "vivid": (look_vivid, "more contrast and saturation"),
    "fade": (look_fade, "faded, flat and muted"),
}


# ---------------------------------------------------------------- LUT files


def identity(size=SIZE):
    """(size, size, size, 3) grid indexed [b][g][r], as .cube files order it."""
    x = np.linspace(0, 1, size, dtype=np.float32)
    b, g, r = np.meshgrid(x, x, x, indexing="ij")
    return np.stack([r, g, b], axis=-1)


def read_cube(path):
    size, rows = None, []
    lo, hi = np.zeros(3, np.float32), np.ones(3, np.float32)
    for line in (
        pathlib.Path(path).read_text(encoding="utf-8", errors="replace").splitlines()
    ):
        parts = line.split()
        if not parts or parts[0].startswith("#"):
            continue
        key = parts[0].upper()
        if key == "LUT_3D_SIZE":
            size = int(parts[1])
        elif key == "LUT_1D_SIZE":
            sys.exit(f"{pathlib.Path(path).name}: a 1D LUT; give a 3D .cube")
        elif key == "DOMAIN_MIN":
            lo = np.array(parts[1:4], np.float32)
        elif key == "DOMAIN_MAX":
            hi = np.array(parts[1:4], np.float32)
        elif key[0].isdigit() or key[0] in "-.":
            rows.append([float(v) for v in parts[:3]])
    if not size or len(rows) != size**3:
        sys.exit(
            f"{pathlib.Path(path).name}: not a readable 3D .cube (LUT_3D_SIZE and size^3 rows)"
        )
    if not (np.allclose(lo, 0) and np.allclose(hi, 1)):
        sys.exit(f"{pathlib.Path(path).name}: DOMAIN other than 0-1 is not supported")
    return np.array(rows, np.float32).reshape(size, size, size, 3)


def write_cube(path, lut, title):
    size = lut.shape[0]
    head = [
        f'TITLE "{title}"',
        f"LUT_3D_SIZE {size}",
        "DOMAIN_MIN 0 0 0",
        "DOMAIN_MAX 1 1 1",
    ]
    rows = (f"{r:.6f} {g:.6f} {b:.6f}" for r, g, b in np.clip(lut, 0, 1).reshape(-1, 3))
    pathlib.Path(path).write_text("\n".join([*head, *rows]) + "\n", encoding="utf-8")


def sample(lut, rgb):
    """Trilinear lookup of rgb (..., 3) in 0-1 through a [b][g][r] LUT."""
    n = lut.shape[0] - 1
    p = np.clip(rgb, 0, 1) * n
    i0 = np.minimum(np.floor(p).astype(int), n - 1)
    f = p - i0
    r0, g0, b0 = i0[..., 0], i0[..., 1], i0[..., 2]
    fr, fg, fb = f[..., 0:1], f[..., 1:2], f[..., 2:3]
    out = 0
    for db, wb in ((0, 1 - fb), (1, fb)):
        for dg, wg in ((0, 1 - fg), (1, fg)):
            for dr, wr in ((0, 1 - fr), (1, fr)):
                out = out + lut[b0 + db, g0 + dg, r0 + dr] * wb * wg * wr
    return out


def find_lut(name, src):
    """(function on rgb, label) for LUT=name."""
    if name in LOOKS:
        return LOOKS[name][0], name
    for cand in (pathlib.Path(src) / name, LIBRARY / name, LIBRARY / f"{name}.cube"):
        if cand.is_file():
            table = read_cube(cand)
            return (lambda rgb, t=table: sample(t, rgb)), cand.stem
    have = sorted(p.stem for p in LIBRARY.glob("*.cube")) if LIBRARY.is_dir() else []
    sys.exit(
        f"no LUT {name}: built-in {', '.join(LOOKS)}"
        + (f"; library {', '.join(have)}" if have else "")
        + "; or push a .cube into the project"
    )


# ---------------------------------------------------------------- matching


def frames(path, count=8, width=320):
    """A few small RGB frames (float 0-1) spread over a clip, or the picture."""
    if path.suffix.lower() in IMAGE:
        times = [None]
    else:
        dur = float(
            subprocess.run(
                ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)],
                capture_output=True, text=True, check=True,
            ).stdout.strip() or 0
        )  # fmt: skip
        times = [dur * (i + 0.5) / count for i in range(count)] if dur > 0 else [0]
    out = []
    for t in times:
        cmd = ["ffmpeg", "-hide_banner", "-loglevel", "error", "-nostdin"]
        cmd += ["-ss", f"{t:.2f}"] if t is not None else []
        cmd += [
            "-i",
            str(path),
            "-frames:v",
            "1",
            "-vf",
            f"scale={width}:-2",
            "-f",
            "rawvideo",
            "-pix_fmt",
            "rgb24",
            "-",
        ]
        raw = subprocess.run(cmd, capture_output=True, check=True).stdout
        if raw:
            px = np.frombuffer(raw, np.uint8).reshape(-1, 3).astype(np.float32) / 255
            out.append(px)
    if not out:
        sys.exit(f"{path.name}: no picture could be read")
    return np.concatenate(out)


def lab_stats(px):
    import cv2

    lab = cv2.cvtColor(px.reshape(-1, 1, 3), cv2.COLOR_RGB2LAB).reshape(-1, 3)
    lo, hi = np.percentile(lab[:, 0], [1, 99])
    keep = lab[
        (lab[:, 0] >= lo) & (lab[:, 0] <= hi)
    ]  # clipped blacks and whites say little
    return keep.mean(0), keep.std(0) + 1e-3


def matcher(src_stats, ref_stats):
    """A function moving colours from one clip's spread to the reference's
    (Reinhard transfer in Lab), held back so it never goes wild: the shift is
    capped, and black and white stay where they are and stay neutral (the
    change fades out toward both ends, so blacks and white text get no cast)."""
    import cv2

    (ms, ss), (mr, sr) = src_stats, ref_stats
    ratio = np.clip(sr / ss, [0.75, 0.6, 0.6], [1.33, 1.6, 1.6]).astype(np.float32)
    wanted = (mr - ms).astype(np.float32)
    limit = np.array([MAX_L, MAX_AB, MAX_AB], dtype=np.float32)
    shift = np.clip(wanted, -limit, limit)
    capped = bool((np.abs(wanted) > limit + 0.5).any())

    def fn(rgb):
        shape = rgb.shape
        lab = cv2.cvtColor(
            np.clip(rgb, 0, 1).reshape(-1, 1, 3).astype(np.float32), cv2.COLOR_RGB2LAB
        )
        lab = lab.reshape(-1, 3)
        moved = (lab - ms) * ratio + ms + shift
        L = lab[:, 0:1]
        tone = np.clip(L / 10, 0, 1) * np.clip((100 - L) / 10, 0, 1)
        colour = np.clip(L / 18, 0, 1) * np.clip((100 - L) / 15, 0, 1)
        lab = lab + (moved - lab) * np.concatenate([tone, colour, colour], axis=1)
        lab[:, 0] = np.clip(lab[:, 0], 0, 100)
        out = cv2.cvtColor(lab.reshape(-1, 1, 3).astype(np.float32), cv2.COLOR_LAB2RGB)
        return out.reshape(shape)

    how = f"L {shift[0]:+.0f}, a {shift[1]:+.0f}, b {shift[2]:+.0f}, contrast x{ratio[0]:.2f}"
    if capped:
        how += (
            f"; held back from L {wanted[0]:+.0f}, a {wanted[1]:+.0f}, b {wanted[2]:+.0f}:"
            " very different colours, a reference from similar light matches better"
        )
    return fn, how


# ---------------------------------------------------------------- applying


def apply(f, cube, dest, encoder):
    vf = f"lut3d=file='{cube}':interp=tetrahedral"
    cmd = [
        "ffmpeg",
        "-hide_banner",
        "-nostdin",
        "-loglevel",
        "error",
        "-y",
        "-i",
        str(f),
        "-vf",
        vf,
    ]
    if f.suffix.lower() in VIDEO:
        cmd += [
            *encoder,
            "-pix_fmt",
            "yuv420p",
            "-c:a",
            "copy",
            "-movflags",
            "+faststart",
        ]
    elif f.suffix.lower() in (".jpg", ".jpeg"):
        cmd += ["-q:v", "2"]
    subprocess.run([*cmd, str(dest)], check=True)


def sheet(pairs, dest):
    """Before | after, one row per file (at most 6)."""
    from PIL import Image

    rows = []
    for before, after in pairs[:6]:
        a = Image.open(before).convert("RGB")
        b = Image.open(after).convert("RGB")
        a.thumbnail((640, 640))
        b = b.resize(a.size)
        row = Image.new("RGB", (a.width * 2 + 8, a.height), "white")
        row.paste(a, (0, 0))
        row.paste(b, (a.width + 8, 0))
        rows.append(row)
    w = max(r.width for r in rows)
    out = Image.new("RGB", (w, sum(r.height + 8 for r in rows) - 8), "white")
    y = 0
    for r in rows:
        out.paste(r, (0, y))
        y += r.height + 8
    out.save(dest, quality=88)


def grab(f, t, dest, width=None):
    cmd = ["ffmpeg", "-hide_banner", "-loglevel", "error", "-nostdin", "-y"]
    cmd += ["-ss", f"{t:.2f}"] if t is not None else []
    cmd += ["-i", str(f), "-frames:v", "1"]
    cmd += ["-vf", f"scale={width}:-2"] if width else []
    subprocess.run([*cmd, str(dest)], check=True)


def show_time(f, tmp):
    """For a clip, the time of the frame with the most detail among five
    spread over it (a fade to black in the middle would say nothing)."""
    if f.suffix.lower() not in VIDEO:
        return None
    from PIL import Image

    dur = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(f)],
        capture_output=True, text=True, check=True,
    ).stdout.strip()  # fmt: skip
    dur = float(dur or 0)
    best, best_t = -1.0, dur / 2
    for k in (0.5, 0.3, 0.7, 0.15, 0.85):
        probe = pathlib.Path(tmp, "probe.png")
        grab(f, dur * k, probe, width=160)
        spread = float(np.asarray(Image.open(probe).convert("L"), np.float32).std())
        if spread > best + 2:
            best, best_t = spread, dur * k
    return best_t


def grade(src, out):
    src, out = pathlib.Path(src), pathlib.Path(out)
    lut_name = os.environ.get("LUT", "").strip()
    match = os.environ.get("MATCH", "").strip()
    try:
        strength = float(os.environ.get("STRENGTH", "1.0"))
    except ValueError:
        sys.exit("STRENGTH must be a number")
    if not 0.1 <= strength <= 1.0:
        sys.exit("STRENGTH must be between 0.1 and 1.0")
    if not lut_name and not match:
        sys.exit(
            f"say what to do: LUT=<look or .cube> ({', '.join(LOOKS)}) and/or MATCH=<reference file>|first"
        )
    files = [f for f in inputs(src, VIDEO | IMAGE) if not f.stem.endswith("_graded")]
    if not files:
        sys.exit("no videos or pictures")
    look, look_label = find_lut(lut_name, src) if lut_name else (None, "")
    ref = None
    if match:
        ref = files[0] if match == "first" else src / match
        if not ref.is_file():
            sys.exit(
                f"MATCH: no {match} in the project (push the reference picture or clip too)"
            )
        ref_stats = lab_stats(frames(ref))
    encoder = (
        ["-c:v", "h264_nvenc", "-preset", "p5", "-rc", "vbr", "-cq", "18"]
        if nvenc_ok()
        else ["-c:v", "libx264", "-preset", "medium", "-crf", "18"]
    )
    log = [f"LUT={lut_name} MATCH={match} STRENGTH={strength}", ""]
    pairs = []
    base_grid = identity()
    with tempfile.TemporaryDirectory() as tmp:
        for f in files:
            if ref is not None and f.resolve() == ref.resolve():
                print(f"{f.name}: the reference; left as it is", flush=True)
                log.append(f"{f.name}: reference")
                continue
            grid, steps = base_grid, []
            if ref is not None:
                fn, how = matcher(lab_stats(frames(f)), ref_stats)
                grid = fn(grid)
                steps.append(f"matched to {ref.name} ({how})")
            if look is not None:
                grid = look(grid)
                steps.append(f"look {look_label}")
            grid = base_grid + (np.clip(grid, 0, 1) - base_grid) * strength
            cube = out / f"{f.stem}_grade.cube"
            write_cube(cube, grid, f"{f.stem}: {'; '.join(steps)}")
            dest = out / f"{f.stem}_graded{f.suffix.lower()}"
            apply(f, cube, dest, encoder)
            before, after = (
                pathlib.Path(tmp, f"{f.stem}_a.png"),
                pathlib.Path(tmp, f"{f.stem}_b.png"),
            )
            when = show_time(f, tmp)
            grab(f, when, before)
            grab(dest, when, after)
            pairs.append((before, after))
            note = "; ".join(steps) + (f"; strength {strength}" if strength < 1 else "")
            print(f"{f.name}: {note} -> {dest.name}", flush=True)
            log.append(f"{f.name} -> {dest.name}: {note}")
        if pairs:
            sheet(pairs, out / "grade.jpg")
    (out / "grade.txt").write_text("\n".join(log) + "\n", encoding="utf-8")
    print(
        f"done: {len(pairs)} file(s); before and after in grade.jpg, LUTs as <name>_grade.cube"
    )
    if not pairs:
        sys.exit(1)


def cli(args):
    if args:
        sys.exit("usage: prod-ai lutlist")
    print("built-in looks (LUT=name):")
    for name, (_fn, what) in LOOKS.items():
        print(f"  {name:12} {what}")
    have = sorted(LIBRARY.glob("*.cube")) if LIBRARY.is_dir() else []
    print(f"library {LIBRARY} (prod lut add file.cube):")
    for p in have:
        size = next(
            (
                ln.split()[1]
                for ln in p.read_text(errors="replace").splitlines()
                if ln.upper().startswith("LUT_3D_SIZE")
            ),
            "?",
        )
        print(f"  {p.stem:24} {size} points")
    if not have:
        print("  (empty)")
