"""prod-ai photo tools: what a photographer does to a set of pictures, free on the CPU.

  prod-ai hdr        <in> <out>  bracketed shots (dark, normal, bright) into one picture with
                                 detail in the shadows and the sky (exposure fusion, Mertens)
  prod-ai panorama   <in> <out>  overlapping shots stitched into one wide picture
  prod-ai focusstack <in> <out>  shots focused at different depths into one sharp picture
  prod-ai cull       <in> <out>  sorts a shoot: blurred, near-duplicate, too dark or too bright
                                 shots apart from the keepers (nothing is deleted)
  prod-ai retouch    <in> <out>  each picture's exposure, white balance and contrast set by
                                 itself, a light denoise and sharpening
  prod-ai raw        <in> <out>  camera RAW files (.CR2 .CR3 .NEF .ARW .DNG .RAF .ORF .RW2)
                                 developed to 16-bit TIFF and JPEG (rawpy, LibRaw)

Settings:
  hdr:        GROUP=auto (one picture from every N pushed in name order: auto = all of
              them, or 3 for sets of three)
  panorama:   MODE=panorama (or scans: flat things shot from above, documents, walls)
  focusstack: ALIGN=1 (0 when the camera was on a tripod)
  cull:       BLUR=100 (sharpness below this is blurred), SAME=6 (pictures this close by
              their fingerprint are duplicates; the sharpest is kept), DARK=25, BRIGHT=235
  retouch:    STRENGTH=0.8 (0-1), DENOISE=1 (0: off), WB=1 (0: keep the colours as shot)
  raw:        BRIGHT=1.0, WB=camera (or auto), JPEG=1 (0: TIFF only)
Output: hdr.jpg (or hdr_01.jpg ...), panorama.jpg, focusstack.jpg; cull: keep/, blurred/,
duplicates/, dark/, bright/ (links to the pushed files) and cull.txt with each file's
numbers; retouch: <name>_retouch.jpg and a before | after <name>_compare.jpg; raw:
<name>.tif and <name>.jpg.
"""

import os
import pathlib
import shutil
import sys
import time

PICTURE = {".jpg", ".jpeg", ".png", ".tif", ".tiff", ".webp", ".bmp"}
RAW = {".cr2", ".cr3", ".nef", ".arw", ".dng", ".raf", ".orf", ".rw2", ".pef", ".srw"}


def fail(msg):
    sys.exit(f"photo: {msg}")


def env_num(key, default, lo, hi, cast=float):
    raw = os.environ.get(key, "").strip()
    try:
        v = cast(raw) if raw else default
    except ValueError:
        fail(f"{key} must be a number: {raw}")
    if not lo <= v <= hi:
        fail(f"{key} must be {lo}-{hi}: {raw}")
    return v


def pictures(src, kinds=PICTURE, least=1):
    src = pathlib.Path(src)
    files = (
        [src]
        if src.is_file()
        else sorted(
            p for p in src.iterdir() if p.is_file() and p.suffix.lower() in kinds
        )
    )
    files = [p for p in files if p.suffix.lower() in kinds]
    if len(files) < least:
        fail(f"push at least {least} picture(s) ({', '.join(sorted(kinds))})")
    return files


def read(path, max_side=0):
    """A picture as BGR uint8, turned upright (EXIF), optionally made smaller."""
    import cv2
    import numpy as np
    from PIL import Image, ImageOps

    img = ImageOps.exif_transpose(Image.open(path)).convert("RGB")
    if max_side and max(img.size) > max_side:
        img.thumbnail((max_side, max_side), Image.LANCZOS)
    return cv2.cvtColor(np.asarray(img), cv2.COLOR_RGB2BGR)


def inner_crop(img):
    """The biggest upright box inside a stitched picture with no black in it: each step
    moves in the one side whose edge has the most black, so a deep corner on one side
    does not eat the other three."""
    import cv2

    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    mask = gray > 0
    ys, xs = mask.nonzero()
    if not len(ys):
        return img
    top, bottom, left, right = ys.min(), ys.max() + 1, xs.min(), xs.max() + 1
    while top < bottom and left < right:
        box = mask[top:bottom, left:right]
        black = {
            "top": (~box[0]).sum() / box.shape[1],
            "bottom": (~box[-1]).sum() / box.shape[1],
            "left": (~box[:, 0]).sum() / box.shape[0],
            "right": (~box[:, -1]).sum() / box.shape[0],
        }
        side = max(black, key=black.get)
        if black[side] == 0:
            return img[top:bottom, left:right]
        if side == "top":
            top += 1
        elif side == "bottom":
            bottom -= 1
        elif side == "left":
            left += 1
        else:
            right -= 1
    return img[ys.min() : ys.max() + 1, xs.min() : xs.max() + 1]  # nothing clean


def out_stems(files):
    """One output name per file that no other file of the batch takes:
    a.jpg and a.tif become a_jpg and a_tif; a still-taken name gets _2, _3 ..."""
    stems = [f.stem for f in files]
    taken, names = set(), []
    for f in files:
        name = (
            f.stem if stems.count(f.stem) == 1 else f"{f.stem}_{f.suffix[1:].lower()}"
        )
        base, n = name, 2
        while name.lower() in taken or (name != f.stem and name in stems):
            name, n = f"{base}_{n}", n + 1
        taken.add(name.lower())
        names.append(name)
    return names


def write_jpg(path, bgr, quality=93):
    import cv2

    cv2.imwrite(str(path), bgr, [cv2.IMWRITE_JPEG_QUALITY, quality])


# ---------- hdr ----------


def hdr(src, out):
    import cv2
    import numpy as np

    files = pictures(src, least=2)
    group = os.environ.get("GROUP", "auto").strip().lower() or "auto"
    n = len(files) if group == "auto" else int(env_num("GROUP", 3, 2, 9, int))
    if len(files) % n:
        fail(f"{len(files)} pictures do not split into sets of {n}")
    sets = [files[i : i + n] for i in range(0, len(files), n)]
    t0 = time.time()
    for k, group_files in enumerate(sets, 1):
        imgs = [read(f, 6000) for f in group_files]
        h, w = imgs[0].shape[:2]
        imgs = [cv2.resize(i, (w, h)) if i.shape[:2] != (h, w) else i for i in imgs]
        cv2.createAlignMTB().process(imgs, imgs)  # hand-held brackets line up
        fused = cv2.createMergeMertens().process(imgs)
        result = np.clip(fused * 255, 0, 255).astype("uint8")
        name = "hdr.jpg" if len(sets) == 1 else f"hdr_{k:02d}.jpg"
        write_jpg(pathlib.Path(out) / name, result)
        print(
            f"{name}: {len(imgs)} shots ({', '.join(f.name for f in group_files)})",
            flush=True,
        )
    print(f"done in {time.time() - t0:.0f}s", flush=True)


# ---------- panorama ----------


def panorama(src, out):
    import cv2

    files = pictures(src, least=2)
    mode = os.environ.get("MODE", "panorama").strip().lower() or "panorama"
    if mode not in ("panorama", "scans"):
        fail(f"MODE must be panorama or scans: {mode}")
    t0 = time.time()
    imgs = [read(f, 3000) for f in files]
    stitcher = cv2.Stitcher.create(
        cv2.Stitcher_PANORAMA if mode == "panorama" else cv2.Stitcher_SCANS
    )
    status, pano = stitcher.stitch(imgs)
    if status != cv2.Stitcher_OK:
        why = {cv2.Stitcher_ERR_NEED_MORE_IMGS: "the shots do not overlap enough (about a third each)",
               cv2.Stitcher_ERR_HOMOGRAPHY_EST_FAIL: "no common points found between the shots",
               cv2.Stitcher_ERR_CAMERA_PARAMS_ADJUST_FAIL: "the camera moved too much between shots"}  # fmt: skip
        fail(
            f"could not stitch: {why.get(status, f'error {status}')}; try MODE=scans for flat things"
        )
    pano = inner_crop(pano)
    write_jpg(pathlib.Path(out) / "panorama.jpg", pano)
    print(
        f"panorama.jpg: {len(imgs)} shots, {pano.shape[1]}x{pano.shape[0]} in {time.time() - t0:.0f}s",
        flush=True,
    )


# ---------- focus stack ----------


def focusstack(src, out):
    import cv2
    import numpy as np

    files = pictures(src, least=2)
    t0 = time.time()
    imgs = [read(f, 6000) for f in files]
    h, w = imgs[0].shape[:2]
    imgs = [cv2.resize(i, (w, h)) if i.shape[:2] != (h, w) else i for i in imgs]
    masks = {}  # shot index -> where it has its own pixels after lining up
    if int(env_num("ALIGN", 1, 0, 1, int)):
        base = cv2.cvtColor(imgs[0], cv2.COLOR_BGR2GRAY)
        aligned = [imgs[0]]
        for img in imgs[1:]:
            warp = np.eye(2, 3, dtype=np.float32)
            g = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
            try:
                _cc, warp = cv2.findTransformECC(base, g, warp, cv2.MOTION_AFFINE,
                                                 (cv2.TERM_CRITERIA_EPS | cv2.TERM_CRITERIA_COUNT, 60, 1e-5), None, 5)  # fmt: skip
                img = cv2.warpAffine(img, warp, (w, h), flags=cv2.INTER_LINEAR + cv2.WARP_INVERSE_MAP,
                                     borderMode=cv2.BORDER_REPLICATE)  # fmt: skip
                valid = cv2.warpAffine(np.ones((h, w), np.uint8), warp, (w, h),
                                       flags=cv2.INTER_NEAREST + cv2.WARP_INVERSE_MAP)  # fmt: skip
                masks[len(aligned)] = valid
            except cv2.error:
                print("a shot could not be lined up; used as it is", flush=True)
            aligned.append(img)
        imgs = aligned
    sharp = []
    for k, img in enumerate(imgs):  # how sharp each pixel is in each shot
        g = cv2.GaussianBlur(cv2.cvtColor(img, cv2.COLOR_BGR2GRAY), (5, 5), 0)
        m = cv2.GaussianBlur(np.abs(cv2.Laplacian(g, cv2.CV_32F, ksize=5)), (31, 31), 0)
        # the edge a shot was moved away from is not its own: never chosen
        if k in masks:
            m[masks[k] == 0] = -1
        sharp.append(m)
    best = np.argmax(np.stack(sharp), axis=0)
    stack = np.stack(imgs)
    result = np.take_along_axis(
        stack, best[None, :, :, None].repeat(3, axis=3), axis=0
    )[0]
    write_jpg(pathlib.Path(out) / "focusstack.jpg", result)
    print(f"focusstack.jpg: {len(imgs)} shots in {time.time() - t0:.0f}s", flush=True)


# ---------- cull ----------


def sharpness(gray):
    import cv2

    return float(cv2.Laplacian(gray, cv2.CV_64F).var())


def fingerprint(gray):
    """A 64-bit difference hash: near-identical pictures differ in few bits."""
    import cv2

    small = cv2.resize(gray, (9, 8), interpolation=cv2.INTER_AREA)
    bits = (small[:, 1:] > small[:, :-1]).flatten()
    return int("".join("1" if b else "0" for b in bits), 2)


def hamming(a, b):
    return (a ^ b).bit_count()


def sort_shots(rows, blur, same, dark, bright):
    """rows: [{name, sharp, mean, hash}] in shooting order -> {name: folder}."""
    verdict = {}
    groups = []  # runs of near-duplicates, in order
    for r in rows:  # a shot joins a run only when it is near every shot already in it
        if groups and all(hamming(m["hash"], r["hash"]) <= same for m in groups[-1]):
            groups[-1].append(r)
        else:
            groups.append([r])
    for g in groups:
        # the one kept: well exposed first, then the sharpest
        best = max(g, key=lambda r: (dark <= r["mean"] <= bright, r["sharp"]))
        for r in g:
            if r is not best:  # a blurred copy is blurred first, then a duplicate
                verdict[r["name"]] = "blurred" if r["sharp"] < blur else "duplicates"
            elif r["mean"] < dark:
                verdict[r["name"]] = "dark"
            elif r["mean"] > bright:
                verdict[r["name"]] = "bright"
            elif r["sharp"] < blur:
                verdict[r["name"]] = "blurred"
            else:
                verdict[r["name"]] = "keep"
    return verdict


def cull(src, out):
    import cv2

    files = pictures(src, least=1)
    blur = env_num("BLUR", 100, 0, 10000)
    same = int(env_num("SAME", 6, 0, 32, int))
    dark = env_num("DARK", 25, 0, 255)
    bright = env_num("BRIGHT", 235, 0, 255)
    t0 = time.time()
    rows = []
    for f in files:
        g = cv2.cvtColor(read(f, 1200), cv2.COLOR_BGR2GRAY)
        rows.append(
            {
                "name": f.name,
                "path": f,
                "sharp": sharpness(g),
                "mean": float(g.mean()),
                "hash": fingerprint(g),
            }
        )
    verdict = sort_shots(rows, blur, same, dark, bright)
    out = pathlib.Path(out)
    for folder in ("keep", "blurred", "duplicates", "dark", "bright"):
        (out / folder).mkdir(exist_ok=True)
    lines = ["file\tfolder\tsharpness\tbrightness"]
    for r in rows:
        dest = out / verdict[r["name"]] / r["name"]
        try:
            os.link(r["path"], dest)
        except OSError:
            shutil.copy2(r["path"], dest)
        lines.append(
            f"{r['name']}\t{verdict[r['name']]}\t{r['sharp']:.0f}\t{r['mean']:.0f}"
        )
    (out / "cull.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
    counts = {
        k: sum(v == k for v in verdict.values())
        for k in ("keep", "blurred", "duplicates", "dark", "bright")
    }
    print(
        " · ".join(f"{k} {n}" for k, n in counts.items())
        + f" ({len(files)} pictures in {time.time() - t0:.0f}s)",
        flush=True,
    )


# ---------- retouch ----------


def gray_world(bgr, strength):
    import numpy as np

    f = bgr.astype("float32")
    means = f.reshape(-1, 3).mean(axis=0)
    gain = means.mean() / np.maximum(means, 1)
    gain = 1 + (gain - 1) * strength
    return np.clip(f * gain, 0, 255).astype("uint8")


def auto_levels(bgr, strength):
    import cv2
    import numpy as np

    lab = cv2.cvtColor(bgr, cv2.COLOR_BGR2LAB)
    L = lab[:, :, 0].astype("float32")
    lo, hi = np.percentile(L, (0.5, 99.5))
    if hi - lo > 10:
        stretched = np.clip((L - lo) * 255 / (hi - lo), 0, 255)
        L = L + (stretched - L) * strength
    L8 = np.clip(L, 0, 255).astype("uint8")
    if strength > 0:  # STRENGTH=0 leaves the contrast alone
        clahe = cv2.createCLAHE(clipLimit=1.0 + 1.0 * strength, tileGridSize=(8, 8))
        local = clahe.apply(L8).astype("float32")
        L8 = np.clip(L8 + (local - L8) * strength, 0, 255).astype("uint8")
    lab[:, :, 0] = L8
    return cv2.cvtColor(lab, cv2.COLOR_LAB2BGR)


def retouch(src, out):
    import cv2
    import numpy as np

    files = pictures(src)
    strength = env_num("STRENGTH", 0.8, 0, 1)
    denoise = int(env_num("DENOISE", 1, 0, 1, int))
    wb = int(env_num("WB", 1, 0, 1, int))
    t0 = time.time()
    for f, stem in zip(files, out_stems(files)):
        img = read(f, 8000)
        res = gray_world(img, strength * 0.7) if wb else img
        res = auto_levels(res, strength)
        if denoise:
            res = cv2.fastNlMeansDenoisingColored(res, None, 3, 3, 7, 21)
        blur = cv2.GaussianBlur(res, (0, 0), 1.2)
        res = cv2.addWeighted(res, 1 + 0.5 * strength, blur, -0.5 * strength, 0)
        write_jpg(pathlib.Path(out) / f"{stem}_retouch.jpg", res)
        h = 900
        a = cv2.resize(img, (round(img.shape[1] * h / img.shape[0]), h))
        b = cv2.resize(res, (a.shape[1], h))
        write_jpg(pathlib.Path(out) / f"{stem}_compare.jpg", np.hstack([a, b]), 88)
        print(f"{f.name} -> {stem}_retouch.jpg", flush=True)
    print(f"done in {time.time() - t0:.0f}s", flush=True)


# ---------- raw ----------


def raw(src, out):
    try:
        import rawpy
    except ImportError:
        fail("rawpy is not installed: run ai-setup")
    import imageio.v3 as iio

    files = pictures(src, RAW)
    bright = env_num("BRIGHT", 1.0, 0.3, 3.0)
    wb = os.environ.get("WB", "camera").strip().lower() or "camera"
    if wb not in ("camera", "auto"):
        fail(f"WB must be camera or auto: {wb}")
    jpeg = int(env_num("JPEG", 1, 0, 1, int))
    t0 = time.time()
    for f, stem in zip(files, out_stems(files)):
        with rawpy.imread(str(f)) as r:
            rgb16 = r.postprocess(use_camera_wb=wb == "camera", use_auto_wb=wb == "auto", bright=bright,
                                  output_bps=16, no_auto_bright=False)  # fmt: skip
        iio.imwrite(pathlib.Path(out) / f"{stem}.tif", rgb16)
        if jpeg:
            iio.imwrite(
                pathlib.Path(out) / f"{stem}.jpg",
                (rgb16 >> 8).astype("uint8"),
                quality=93,
            )
        print(
            f"{f.name}: {rgb16.shape[1]}x{rgb16.shape[0]} -> {f.stem}.tif", flush=True
        )
    print(f"done in {time.time() - t0:.0f}s", flush=True)
