"""prod-ai checks and after-publishing tools, free on the CPU:

optimize    pictures and videos made small for the web, email and LINE, with the quality kept
variants    several versions of a design to test against each other (titles x styles x sizes)
abtest      which version won: the numbers of each, compared with a proper statistical test
brandcheck  pictures and videos checked against the brand kit: colours, logo, edges
a11y        accessibility: colour-blind views, text contrast, flashing that can trigger seizures
roi         what a project earned against what it cost (prod cost) and the hours put in
"""

import math
import os
import pathlib
import re
import subprocess
import sys
import tempfile
import time

from prod_ai import IMAGE, VIDEO

LIMIT_KB = {"web": 300, "email": 200, "line": 1000}


def fail(msg):
    sys.exit(msg)


def files_of(src, kinds, skip=()):
    src = pathlib.Path(src)
    files = [src] if src.is_file() else sorted(src.iterdir())
    return [
        f
        for f in files
        if f.suffix.lower() in kinds
        and not f.name.startswith((".", "_"))
        and not f.stem.endswith(skip)
    ]


def kb(path):
    return path.stat().st_size / 1024


# ---------- optimize ----------


def ssim(a, b):
    """Structural similarity of two same-sized greyscale arrays (0-1; 0.98+ looks the same)."""
    import cv2
    import numpy as np

    a, b = a.astype(np.float64), b.astype(np.float64)
    c1, c2 = (0.01 * 255) ** 2, (0.03 * 255) ** 2
    mu_a, mu_b = cv2.GaussianBlur(a, (11, 11), 1.5), cv2.GaussianBlur(b, (11, 11), 1.5)
    va = cv2.GaussianBlur(a * a, (11, 11), 1.5) - mu_a**2
    vb = cv2.GaussianBlur(b * b, (11, 11), 1.5) - mu_b**2
    cov = cv2.GaussianBlur(a * b, (11, 11), 1.5) - mu_a * mu_b
    m = ((2 * mu_a * mu_b + c1) * (2 * cov + c2)) / (
        (mu_a**2 + mu_b**2 + c1) * (va + vb + c2)
    )
    return float(m.mean())


def best_quality(encode, budget_kb, lo=40, hi=92):
    """The highest quality whose file fits budget_kb (binary search); (quality, bytes)."""
    best = None
    while lo <= hi:
        q = (lo + hi) // 2
        data = encode(q)
        if len(data) / 1024 <= budget_kb:
            best = (q, data)
            lo = q + 1
        else:
            hi = q - 1
    return best or (40, encode(40))


def optimize(src, out):
    """Pictures and videos made small, the quality kept as close as the size allows.

    FOR=web       web (pictures up to 300 KB, 2000 px), email (200 KB, 1200 px) or line (1 MB)
    MAXKB=        your own size limit for each picture; MAXSIDE= the longest side in pixels
    Pictures: WebP and AVIF (smallest, for websites) and a progressive JPEG (opens everywhere),
    each at the best quality that fits. Videos: an H.264 MP4 that starts playing at once on a
    web page (faststart), at MB=10 or less (MAXMB=), 1920 px (1080p) on the long side at most.
    Output: <name>.webp, .avif, _web.jpg / <name>_web.mp4 and optimize.txt (sizes before and
    after, and SSIM: 0.98 or more looks the same as the original)."""
    import cv2
    import numpy as np
    from PIL import Image, ImageOps

    out = pathlib.Path(out)
    target = os.environ.get("FOR", "web").strip().lower() or "web"
    if target not in LIMIT_KB:
        fail(f"FOR must be web, email or line: {target}")
    budget = float(os.environ.get("MAXKB", "") or LIMIT_KB[target])
    side = int(
        os.environ.get("MAXSIDE", "")
        or {"web": 2000, "email": 1200, "line": 2048}[target]
    )
    max_mb = float(os.environ.get("MAXMB", "10") or 10)
    rows = ["file\tbefore KB\tmade\tafter KB\tquality\tSSIM"]
    t0 = time.time()
    pics = files_of(src, IMAGE, ("_web",))
    vids = files_of(src, VIDEO, ("_web",))
    if not pics and not vids:
        fail("optimize: push pictures or videos")
    from prod_photo import out_stems

    for f, stem in zip(pics, out_stems(pics)):  # a.png and a.jpg get their own names
        with Image.open(f) as im:
            im = ImageOps.exif_transpose(im)
            alpha = im.mode in ("RGBA", "LA") or "transparency" in im.info
            im = im.convert("RGBA" if alpha else "RGB")
        if max(im.size) > side:
            im.thumbnail((side, side), Image.LANCZOS)
        for fmt, ext in (("WEBP", ".webp"), ("AVIF", ".avif"), ("JPEG", "_web.jpg")):
            if fmt == "JPEG" and alpha:
                base = Image.new("RGB", im.size, (255, 255, 255))
                base.paste(im, mask=im.getchannel("A"))
                pic = base
            else:
                pic = im

            def enc(q, pic=pic, fmt=fmt):
                import io

                b = io.BytesIO()
                opts = {"quality": q}
                if fmt == "JPEG":
                    opts.update(progressive=True, optimize=True)
                if fmt == "WEBP":
                    opts["method"] = 6
                pic.save(b, fmt, **opts)
                return b.getvalue()

            q, data = best_quality(enc, budget)
            shrunk = pic
            while (
                len(data) / 1024 > budget and min(shrunk.size) > 16
            ):  # smaller, until it fits
                shrunk = shrunk.resize(
                    (round(shrunk.width * 0.85), round(shrunk.height * 0.85)),
                    Image.LANCZOS,
                )
                q, data = best_quality(
                    lambda q, p=shrunk, fmt=fmt: enc(q, p, fmt), budget
                )
            pic = shrunk
            over = "  OVER the limit" if len(data) / 1024 > budget else ""
            dest = out / f"{stem}{ext}"
            dest.write_bytes(data)
            ref = np.asarray(
                pic.convert("L")
            )  # what this format was given (a JPEG is on white)
            back = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_GRAYSCALE)
            score = (
                ssim(ref, back)
                if back is not None and back.shape == ref.shape
                else float("nan")
            )
            rows.append(
                f"{f.name}\t{kb(f):.0f}\t{dest.name}\t{len(data) / 1024:.0f}{over}\t{q} ({pic.width}x{pic.height})\t{score:.3f}"
            )
        print(
            f"{f.name}: {kb(f):.0f} KB -> WebP, AVIF, JPEG (limit {budget:.0f} KB)",
            flush=True,
        )
    for f, vstem in zip(vids, out_stems(vids)):
        info = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(f)],
                              capture_output=True, text=True, check=True).stdout.strip()  # fmt: skip
        dur = float(info or 0) or 1.0
        source = kb(f) * 8 / dur  # kb/s of the original
        # the limit and never larger than the original; 64 kb/s at the least
        audio_k = (
            128 if max_mb * 8192 / dur > 600 else 48
        )  # a tight budget: lighter sound
        kbps = max(
            32, min(int(max_mb * 8192 / dur * 0.95) - audio_k, int(source * 0.7))
        )
        dest = out / f"{vstem}_web.mp4"
        scale = "scale='if(gte(iw,ih),min(1920,iw),-2)':'if(gte(iw,ih),-2,min(1920,ih))',scale=trunc(iw/2)*2:trunc(ih/2)*2"
        with tempfile.TemporaryDirectory() as tmp:
            log = pathlib.Path(tmp) / "pass"
            common = ["-vf", scale, "-c:v", "libx264", "-preset", "slow", "-b:v", f"{kbps}k", "-maxrate", f"{int(kbps * 1.5)}k",
                      "-bufsize", f"{kbps * 2}k", "-pix_fmt", "yuv420p", "-passlogfile", str(log)]  # fmt: skip
            subprocess.run(
                [
                    "ffmpeg",
                    "-loglevel",
                    "error",
                    "-y",
                    "-i",
                    str(f),
                    *common,
                    "-pass",
                    "1",
                    "-an",
                    "-f",
                    "null",
                    "-",
                ],
                check=True,
            )
            subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-i", str(f), *common, "-pass", "2", "-c:a", "aac", "-b:a", f"{audio_k}k",
                            "-movflags", "+faststart", str(dest)], check=True)  # fmt: skip
        rows.append(
            f"{f.name}\t{kb(f):.0f}\t{dest.name}\t{kb(dest):.0f}{'  OVER the limit' if kb(dest) > max_mb * 1024 else ''}\t{kbps} kb/s\t"
        )
        print(
            f"{f.name}: {kb(f) / 1024:.1f} MB -> {dest.name} {kb(dest) / 1024:.1f} MB",
            flush=True,
        )
    (out / "optimize.txt").write_text("\n".join(rows) + "\n", encoding="utf-8")
    over = [r.split("\t")[2] for r in rows[1:] if "OVER the limit" in r]
    if over:
        fail(
            f"optimize: {len(over)} file(s) still over the limit ({', '.join(over)}); raise MAXKB / MAXMB or shorten the video"
        )
    print(f"done in {time.time() - t0:.0f}s", flush=True)


# ---------- variants ----------


def variants(src, out):
    """Versions of a design to test against each other, made with prod ai layout.

    TITLES='ลด 50% วันนี้||ซื้อ 1 แถม 1'   headlines, || between them
    STYLES=overlay,split                  layout styles (overlay, split, frame)
    SIZE=post                             one size (as prod ai layout)
    and the other layout settings (SUB, PRICE, CTA, ...), the same in every version.
    At most 12 versions (titles x styles x pictures).
    Output: A_<...>.jpg, B_<...>.jpg ..., variants.jpg (all side by side, lettered) and
    variants.txt (what each letter is: post them, then compare with prod ai abtest)."""
    from PIL import Image, ImageDraw

    import prod_layout

    out = pathlib.Path(out)
    titles = [
        t.strip() for t in os.environ.get("TITLES", "").split("||") if t.strip()
    ] or [os.environ.get("TITLE", "")]
    styles = [
        s.strip()
        for s in (
            os.environ.get("STYLES", "") or os.environ.get("STYLE", "overlay")
        ).split(",")
        if s.strip()
    ]
    for s in styles:
        if s not in ("overlay", "split", "frame"):
            fail(f"STYLES: overlay, split or frame: {s}")
    size = (os.environ.get("SIZE", "post") or "post").split(",")[0].strip()
    combos = [(t, s) for t in titles for s in styles]
    pics = files_of(src, IMAGE) or [
        None
    ]  # layout makes one per picture (or one page of text)
    if len(combos) * len(pics) > 12:
        fail(
            f"{len(combos) * len(pics)} versions ({len(pics)} picture(s) x {len(titles)} title(s) x {len(styles)} style(s)): "
            "at most 12; push fewer pictures or give fewer TITLES or STYLES"
        )
    letters = "ABCDEFGHIJKL"
    t0 = time.time()
    rows, made = [], []
    k = 0
    for title, style in combos:
        with tempfile.TemporaryDirectory() as tmp:
            env = {"TITLE": title, "STYLE": style, "SIZE": size, "CAROUSEL": "0"}
            old = {key: os.environ.get(key) for key in env}
            os.environ.update(env)
            try:
                prod_layout.layout(src, tmp)
            finally:
                for key, v in old.items():
                    if v is None:
                        os.environ.pop(key, None)
                    else:
                        os.environ[key] = v
            outs = sorted(
                p
                for p in pathlib.Path(tmp).iterdir()
                if p.suffix in (".jpg", ".png")
                and p.name != "layout_sheet.jpg"
                and not p.name.startswith("layout")
            )
            for p in outs:
                if k >= len(letters):
                    break
                letter = letters[k]
                dest = out / f"{letter}_{p.name}"
                dest.write_bytes(p.read_bytes())
                rows.append(f"{letter}\t{p.stem}\tstyle={style}\ttitle={title}")
                made.append((letter, dest))
                k += 1
    if not made:
        fail("variants: layout made nothing (push a picture, or give TITLES)")
    h = 600
    thumbs = []
    for letter, p in made:
        with Image.open(p) as im:
            im = im.convert("RGB")
            im = im.resize((round(im.width * h / im.height), h))
        d = ImageDraw.Draw(im)
        d.rectangle((0, 0, 70, 70), fill=(20, 20, 24))
        d.text((22, 12), letter, fill="white", font_size=44)
        thumbs.append(im)
    sheet = Image.new(
        "RGB",
        (sum(t.width for t in thumbs) + 20 * (len(thumbs) + 1), h + 40),
        (60, 60, 64),
    )
    x = 20
    for t in thumbs:
        sheet.paste(t, (x, 20))
        x += t.width + 20
    sheet.save(out / "variants.jpg", quality=88)
    (out / "variants.txt").write_text("\n".join(rows) + "\n", encoding="utf-8")
    print(
        f"variants: {len(made)} versions ({len(titles)} title(s) x {len(styles)} style(s)) -> A_..., variants.jpg in {time.time() - t0:.0f}s",
        flush=True,
    )


# ---------- abtest ----------


def two_proportions(s1, n1, s2, n2):
    """(z, two-sided p) for the difference of two rates."""
    if min(n1, n2) <= 0:
        return 0.0, 1.0
    p = (s1 + s2) / (n1 + n2)
    se = math.sqrt(p * (1 - p) * (1 / n1 + 1 / n2))
    if se == 0:
        return 0.0, 1.0
    z = (s1 / n1 - s2 / n2) / se
    return z, math.erfc(abs(z) / math.sqrt(2))


def fisher(a, n1, c, n2):
    """Two-sided p of Fisher's exact test: a acted of n1 against c acted of n2."""
    total, acted = n1 + n2, a + c

    def logp(x):  # hypergeometric: x of the acted in the first group
        return (math.lgamma(acted + 1) - math.lgamma(x + 1) - math.lgamma(acted - x + 1)
                + math.lgamma(total - acted + 1) - math.lgamma(n1 - x + 1) - math.lgamma(total - acted - n1 + x + 1)
                - (math.lgamma(total + 1) - math.lgamma(n1 + 1) - math.lgamma(n2 + 1)))  # fmt: skip

    lo, hi = max(0, acted - n2), min(acted, n1)
    seen = logp(a)
    return min(
        1.0, sum(math.exp(logp(x)) for x in range(lo, hi + 1) if logp(x) <= seen + 1e-9)
    )


def p_value(s1, n1, s2, n2):
    """Fisher's exact test when any expected count is under 5 (small samples), else the z-test."""
    acted, total = s1 + s2, n1 + n2
    expected = [n * acted / total for n in (n1, n2)] + [
        n * (total - acted) / total for n in (n1, n2)
    ]
    if min(expected) < 5:
        return fisher(s1, n1, s2, n2)
    return two_proportions(s1, n1, s2, n2)[1]


def needed(p1, p2, alpha=0.05, power=0.8):
    """People each version needs to show a difference from p1 to p2 (two-sided)."""
    if p1 == p2:
        return None
    p1, p2 = (
        min(0.995, max(0.005, v)) for v in (p1, p2)
    )  # rates of 0% or 100% are not known that well
    if p1 == p2:
        return None
    za, zb = 1.959964, 0.841621
    pbar = (p1 + p2) / 2
    n = (
        za * math.sqrt(2 * pbar * (1 - pbar))
        + zb * math.sqrt(p1 * (1 - p1) + p2 * (1 - p2))
    ) ** 2 / (p1 - p2) ** 2
    return max(30, math.ceil(n))  # under 30 a group, no rate can be trusted


def parse_ab(text):
    """[(name, shown, acted)] from lines 'A 1200 36' (or a CSV with name, shown, acted)."""
    rows = []
    for n, raw in enumerate(text.splitlines(), 1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        parts = [p for p in re.split(r"[,\t ]+", line) if p]
        if n == 1 and not any(ch.isdigit() for ch in line):
            continue  # a header
        if len(parts) < 3:
            raise ValueError(f"line {n}: name, shown, acted (e.g. A 1200 36)")
        try:
            shown, acted = int(float(parts[-2])), int(float(parts[-1]))
        except ValueError:
            raise ValueError(f"line {n}: shown and acted are counts: {line}") from None
        if shown <= 0 or not 0 <= acted <= shown:
            raise ValueError(f"line {n}: 0 <= acted <= shown, shown > 0")
        rows.append((" ".join(parts[:-2]) or f"#{n}", shown, acted))
    if len(rows) < 2:
        raise ValueError("give at least two versions")
    return rows


def abtest(src, out):
    """Which version won, from a pushed abtest.txt (or abtest.csv), a version a line:
        A 1200 36       (name, how many saw it, how many acted: clicked, bought, liked ...)
        B 1180 51
    Each version is compared with the best one by a two-proportion z-test. A difference is
    called real only at 95% confidence; otherwise it says how many more people each version
    needs to tell.
    Output: abtest.txt (the result in Thai and the numbers)."""
    out = pathlib.Path(out)
    project = (
        pathlib.Path(src) if pathlib.Path(src).is_dir() else pathlib.Path(src).parent
    )
    spec = next(
        (project / n for n in ("abtest.txt", "abtest.csv") if (project / n).is_file()),
        None,
    )
    if spec is None:
        fail(
            "abtest: push abtest.txt: a version a line, e.g. 'A 1200 36' (name, saw, acted)"
        )
    try:
        rows = parse_ab(spec.read_text(encoding="utf-8-sig"))
    except ValueError as e:
        fail(f"{spec.name}: {e}")
    best = max(rows, key=lambda r: r[2] / r[1])
    lines = ["version\tsaw\tacted\trate\tvs best\tp\tverdict"]
    words = []
    for name, n, s in rows:
        rate = s / n
        if name == best[0]:
            lines.append(f"{name}\t{n}\t{s}\t{rate:.2%}\t(best)\t\t")
            continue
        p = p_value(best[2], best[1], s, n)
        lift = (best[2] / best[1]) / rate - 1 if rate else float("inf")
        if p < 0.05:
            verdict = f"{best[0]} ดีกว่าจริง (มั่นใจ {100 * (1 - p):.1f}%)"
        else:
            need = needed(rate, best[2] / best[1])
            more = f" ต้องมีคนเห็นราว {need:,} คนต่อแบบ จึงจะบอกได้" if need else ""
            verdict = f"ยังบอกไม่ได้ว่าต่างกันจริง{more}"
        lines.append(f"{name}\t{n}\t{s}\t{rate:.2%}\t{lift:+.0%}\t{p:.3f}\t{verdict}")
        words.append(f"{best[0]} เทียบ {name}: {verdict}")
    (out / "abtest.txt").write_text(
        "\n".join(lines) + "\n\n" + "\n".join(words) + "\n", encoding="utf-8"
    )
    for w in words:
        print(w, flush=True)
    print(
        f"abtest: best {best[0]} at {best[2] / best[1]:.2%} -> abtest.txt", flush=True
    )


# ---------- brandcheck ----------


def lab(rgb):
    """CIE Lab of N x 3 RGB (0-255)."""
    import numpy as np

    c = rgb.astype(np.float64) / 255
    c = np.where(c > 0.04045, ((c + 0.055) / 1.055) ** 2.4, c / 12.92)
    m = np.array(
        [[0.4124, 0.3576, 0.1805], [0.2126, 0.7152, 0.0722], [0.0193, 0.1192, 0.9505]]
    )
    xyz = c @ m.T / np.array([0.95047, 1.0, 1.08883])
    f = np.where(xyz > 0.008856, np.cbrt(xyz), 7.787 * xyz + 16 / 116)
    return np.stack(
        [116 * f[:, 1] - 16, 500 * (f[:, 0] - f[:, 1]), 200 * (f[:, 1] - f[:, 2])],
        axis=1,
    )


def off_brand(pixels, palette, neutral=12.0, near=18.0):
    """Share of the strongly coloured pixels that are far (Delta E > near) from every brand colour.
    Greys (chroma under `neutral`) and photos' skin and shadows count as neutral."""
    import numpy as np

    px = lab(pixels.reshape(-1, 3))
    chroma = np.hypot(px[:, 1], px[:, 2])
    strong = px[chroma > neutral]
    if len(strong) == 0:
        return 0.0
    pal = lab(np.array(palette, dtype=np.float64))
    dist = np.min(np.linalg.norm(strong[:, None, :] - pal[None, :, :], axis=2), axis=1)
    return float((dist > near).mean())


def find_logo(cv2, np, img, logo):
    """The best match of the logo in the picture over many sizes: (score 0-1, box). The logo
    is cut to its own pixels and set on mid grey; a flat picture scores 0."""
    g = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    if logo.shape[2] == 4:
        ys, xs = np.nonzero(logo[:, :, 3] > 10)
        if len(ys):
            logo = logo[ys.min() : ys.max() + 1, xs.min() : xs.max() + 1]
        a = logo[:, :, 3:4].astype(np.float32) / 255
        logo = (logo[:, :, :3] * a + 128 * (1 - a)).astype(np.uint8)
    lg = cv2.cvtColor(logo, cv2.COLOR_BGR2GRAY)
    best = (0.0, None)
    for k in range(31):  # 3% to about 52% of the width, 10% apart
        w = int(g.shape[1] * 0.03 * 1.1**k)
        h = max(8, int(lg.shape[0] * w / lg.shape[1]))
        if w < 16 or w > g.shape[1] or h > g.shape[0]:
            continue
        t = cv2.resize(lg, (w, h), interpolation=cv2.INTER_AREA)
        res = np.nan_to_num(cv2.matchTemplate(g, t, cv2.TM_CCOEFF_NORMED))
        _, score, _, at = cv2.minMaxLoc(res)
        if score > best[0]:
            best = (float(score), (at[0], at[1], w, h))
    return best


def brandcheck(src, out):
    """Pictures and videos (a frame every few seconds) checked against the brand kit (prod brand):
      colours  the share of strongly coloured pixels far from the brand's colours (WARN over 35%)
      logo     whether the brand logo is in the picture (needs the kit's logo.png)
      edges    whether the logo or text crowd the edge (a 4% margin)
    PALETTE=#hex,#hex  the brand's colours (default: the kit's colour and its logo's colours)
    Output: brandcheck.txt (OK or WARN per file and why) and brandcheck.jpg (each file with
    the logo found boxed)."""
    import cv2
    import numpy as np

    from prod_design import brand_kit, palette

    out = pathlib.Path(out)
    project = (
        pathlib.Path(src) if pathlib.Path(src).is_dir() else pathlib.Path(src).parent
    )
    _n, accent, logo, _f = brand_kit(project)
    raw = os.environ.get("PALETTE", "").strip()
    if raw:
        pal = []
        for c in raw.split(","):
            c = c.strip()
            if not re.fullmatch(r"#[0-9A-Fa-f]{6}", c):
                fail(f"PALETTE: #RRGGBB, comma between: {c}")
            pal.append(tuple(int(c[i : i + 2], 16) for i in (1, 3, 5)))
    else:
        pal = [accent]
        if logo is not None:
            a = np.asarray(logo)
            px = a[a[:, :, 3] > 200][:, :3]
            if len(px) > 50:
                pal += [
                    c for c, share in palette(px, 4) if share > 0.05 and c not in pal
                ]
    logo_bgr = (
        cv2.cvtColor(np.asarray(logo), cv2.COLOR_RGBA2BGRA)
        if logo is not None
        else None
    )
    files = files_of(src, IMAGE | VIDEO, ("_check",))
    files = [f for f in files if f.name != "logo.png"]
    if not files:
        fail("brandcheck: push the pictures or videos to check")
    rows, shots = [], []
    t0 = time.time()
    for f in files:
        frames = []
        if f.suffix.lower() in VIDEO:
            with tempfile.TemporaryDirectory() as tmp:
                from prod_audiofx import duration

                length = duration(f) or 1.0
                times = [length * (k + 0.5) / 8 for k in range(8)] + [
                    max(0.0, length - 0.5)
                ]  # the end card too
                for k, at in enumerate(times):
                    subprocess.run(["ffmpeg", "-loglevel", "error", "-ss", f"{at:.2f}", "-i", str(f), "-frames:v", "1",
                                    "-vf", "scale=960:-2", str(pathlib.Path(tmp) / f"f{k:02d}.png")], check=False)  # fmt: skip
                frames = [
                    cv2.imread(str(p)) for p in sorted(pathlib.Path(tmp).glob("f*.png"))
                ]
        else:
            img = cv2.imread(str(f))
            if img is not None:
                s = min(1.0, 1200 / max(img.shape[:2]))
                frames = [
                    cv2.resize(img, None, fx=s, fy=s, interpolation=cv2.INTER_AREA)
                ]
        frames = [x for x in frames if x is not None]
        if not frames:
            rows.append(f"{f.name}\tSKIP\tcannot be read")
            continue
        notes, warn = [], False
        share = float(
            np.mean(
                [
                    off_brand(cv2.cvtColor(x, cv2.COLOR_BGR2RGB)[::4, ::4], pal)
                    for x in frames
                ]
            )
        )
        notes.append(f"off-brand colour {share:.0%}")
        if share > 0.35:
            warn = True
        found_any = False
        for x in frames:
            if logo_bgr is None:
                break
            score, box = find_logo(cv2, np, x, logo_bgr)
            if score > 0.6 and box:
                found_any = True
                bx, by, bw, bh = box
                H, W = x.shape[:2]
                m = 0.04
                if (
                    bx < W * m
                    or by < H * m
                    or bx + bw > W * (1 - m)
                    or by + bh > H * (1 - m)
                ):
                    if "logo within 4% of the edge" not in notes:
                        notes.append("logo within 4% of the edge")
                    warn = True
                cv2.rectangle(x, (bx, by), (bx + bw, by + bh), (60, 220, 60), 3)
        if logo_bgr is not None:
            notes.append("logo found" if found_any else "logo NOT found")
            warn |= not found_any
        rows.append(f"{f.name}\t{'WARN' if warn else 'OK'}\t{'; '.join(notes)}")
        shots.append(frames[0])
    h = 360
    tiles = [cv2.resize(x, (round(x.shape[1] * h / x.shape[0]), h)) for x in shots]
    if tiles:
        cv2.imwrite(
            str(out / "brandcheck.jpg"),
            np.hstack(tiles) if sum(t.shape[1] for t in tiles) < 8000 else tiles[0],
        )
    pal_txt = ", ".join("#{:02X}{:02X}{:02X}".format(*c) for c in pal)
    (out / "brandcheck.txt").write_text(
        f"palette: {pal_txt}\nfile\tresult\twhy\n" + "\n".join(rows) + "\n",
        encoding="utf-8",
    )
    bad = sum(1 for r in rows if "\tWARN\t" in r)
    print(
        f"brandcheck: {len(rows)} file(s), {bad} WARN -> brandcheck.txt in {time.time() - t0:.0f}s",
        flush=True,
    )


# ---------- a11y ----------

CVD = {  # Machado et al. (2009), severity 1.0, applied to linear RGB
    "protanopia": [
        [0.152286, 1.052583, -0.204868],
        [0.114503, 0.786281, 0.099216],
        [-0.003882, -0.048116, 1.051998],
    ],
    "deuteranopia": [
        [0.367322, 0.860646, -0.227968],
        [0.280085, 0.672501, 0.047413],
        [-0.011820, 0.042940, 0.968881],
    ],
    "tritanopia": [
        [1.255528, -0.076749, -0.178779],
        [-0.078411, 0.930809, 0.147602],
        [0.004733, 0.691367, 0.303900],
    ],
}


def simulate(rgb, kind):
    import numpy as np

    c = rgb.astype(np.float64) / 255
    lin = np.where(c > 0.04045, ((c + 0.055) / 1.055) ** 2.4, c / 12.92)
    out = np.clip(lin @ np.array(CVD[kind]).T, 0, 1)
    srgb = np.where(out > 0.0031308, 1.055 * out ** (1 / 2.4) - 0.055, out * 12.92)
    return (srgb * 255).round().astype(np.uint8)


def flashes(lum, fps):
    """The most flashes in any one second: a flash is a pair of opposing changes of 10% or more
    of the brightness range where the darker side is under 0.8 (WCAG 2.3.1 counts above 3)."""
    import numpy as np

    lum = np.asarray(lum, dtype=np.float64)
    if len(lum) < 3:
        return 0
    turns, direction, anchor = [], 0, lum[0]
    for i in range(1, len(lum)):
        change = lum[i] - anchor
        if abs(change) >= 0.1 and min(lum[i], anchor) < 0.8:
            d = 1 if change > 0 else -1
            if d != direction:
                turns.append(i)
                direction = d
            anchor = lum[i]
        elif (lum[i] - anchor) * direction > 0:
            anchor = lum[i]
    most = 0
    win = max(1, round(fps))
    for k, t in enumerate(turns):
        n = sum(1 for u in turns[k:] if u - t < win)
        most = max(most, n // 2)
    return most


def regions(frames):
    """Brightness over time of the whole frame, its halves and its quarters: a flash that
    covers a large part of the screen counts even when another part darkens as it lights."""
    _t, h, w = frames.shape
    parts = [
        (0, h, 0, w),
        (0, h, 0, w // 2),
        (0, h, w // 2, w),
        (0, h // 2, 0, w),
        (h // 2, h, 0, w),
    ]
    parts += [(y, y + h // 2, x, x + w // 2) for y in (0, h // 2) for x in (0, w // 2)]
    return [frames[:, y0:y1, x0:x1].mean(axis=(1, 2)) for y0, y1, x0, x1 in parts]


def a11y(src, out):
    """Accessibility checks.
      pictures  how they look to people with colour-blindness (protanopia, deuteranopia,
                tritanopia), and the lowest text-like contrast found (WCAG asks 4.5:1)
      videos    flashing that can trigger seizures (WCAG: no more than 3 flashes a second,
                checked on the average brightness), and whether there are subtitles
    ALT=1  also writes alt text for each picture with the vision model (offline, GPU)
    Output: <name>_colourblind.jpg (the three views beside the original), a11y.txt."""
    import cv2
    import numpy as np
    from PIL import Image

    out = pathlib.Path(out)
    rows = []
    t0 = time.time()
    pics = files_of(src, IMAGE, ("_colourblind",))
    from prod_photo import out_stems

    for f, stem in zip(pics, out_stems(pics)):
        with Image.open(f) as im:
            rgb = np.asarray(im.convert("RGB"))
        s = min(1.0, 700 / max(rgb.shape[:2]))
        small = cv2.resize(rgb, None, fx=s, fy=s, interpolation=cv2.INTER_AREA)
        views = [small] + [simulate(small, k) for k in CVD]
        Image.fromarray(np.hstack(views)).save(
            out / f"{stem}_colourblind.jpg", quality=88
        )
        g = cv2.cvtColor(small, cv2.COLOR_RGB2GRAY)
        # text-like: thin strokes found by a black-hat/top-hat; contrast of their ink to the ground
        k = cv2.getStructuringElement(cv2.MORPH_RECT, (9, 9))
        strokes = (cv2.morphologyEx(g, cv2.MORPH_BLACKHAT, k) > 30) | (
            cv2.morphologyEx(g, cv2.MORPH_TOPHAT, k) > 30
        )
        ratio = None
        if strokes.mean() > 0.002:
            ink = np.median(small[strokes], axis=0)
            ground = np.median(
                small[
                    cv2.dilate(strokes.astype(np.uint8), np.ones((9, 9))).astype(bool)
                    & ~strokes
                ],
                axis=0,
            )
            from prod_design import contrast

            ratio = contrast(tuple(ink), tuple(ground))
        verdict = (
            "-"
            if ratio is None
            else (
                f"{ratio:.1f}:1"
                + ("" if ratio >= 4.5 else ", under the 4.5:1 WCAG asks for text")
            )
        )
        rows.append(
            f"{f.name}\tpicture\ttext-like contrast (an estimate; it matters only where there is text) {verdict}; colour-blind views in {stem}_colourblind.jpg"
        )
    for f in files_of(src, VIDEO):
        probe = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=codec_type:stream=r_frame_rate", "-of", "csv=p=0", str(f)],
                               capture_output=True, text=True, check=True).stdout  # fmt: skip
        subs = "subtitle" in probe or f.with_suffix(".srt").is_file()
        raw = subprocess.run(["ffmpeg", "-loglevel", "error", "-i", str(f), "-vf", "scale=64:36,format=gray", "-f", "rawvideo", "-"],
                             capture_output=True, check=True).stdout  # fmt: skip
        grid = np.frombuffer(raw, np.uint8).reshape(-1, 36, 64).astype(np.float32) / 255
        fps = 30.0
        rates = re.findall(r"(\d+)/(\d+)", probe)
        for a, b in rates:
            if int(b) and int(a) / int(b) > 1:
                fps = int(a) / int(b)
                break
        most = max(flashes(region, fps) for region in regions(grid))
        flash = (
            f"{most} flashes in a second: FAIL (WCAG: 3 at most)"
            if most > 3
            else f"{most} flashes a second at most: OK"
        )
        rows.append(
            f"{f.name}\tvideo\t{flash}; subtitles: {'yes' if subs else 'NONE (add with prod ai subs or captions)'}"
        )
    if not rows:
        fail("a11y: push pictures or videos")
    if os.environ.get("ALT") == "1" and pics:
        from prod_posttext import look

        seen = look(pics, dict.fromkeys(pics, 0.0))  # {file: [description]} (English)
        for f in pics:
            text = " ".join(seen.get(f) or [])
            rows.append(f"{f.name}\talt text\t{text}")
    (out / "a11y.txt").write_text(
        "file\tkind\tresult\n" + "\n".join(rows) + "\n", encoding="utf-8"
    )
    bad = sum(1 for r in rows if "FAIL" in r or "NONE" in r)
    print(
        f"a11y: {len(rows)} check(s), {bad} to fix -> a11y.txt in {time.time() - t0:.0f}s",
        flush=True,
    )


# ---------- roi ----------


def roi(src, out):
    """What a project earned against what it cost, from a pushed roi.txt:
        income 15000        baht received (lines add up)
        ads 1200            other money spent: ads, props, travel, stock ... (any word)
        hours 9.5           your own hours
    and the machine's cost of the project's jobs from prod cost (power and paid cloud) over
    DAYS=90. PROJECT=name when the folder's name is not the project's.
    Output: roi.txt: profit, return on what was spent, and what each hour earned."""
    from prod_cost import gather, rates, summary

    out = pathlib.Path(out)
    project_dir = (
        pathlib.Path(src) if pathlib.Path(src).is_dir() else pathlib.Path(src).parent
    )
    spec = project_dir / "roi.txt"
    if not spec.is_file():
        fail("roi: push roi.txt (income 15000 / hours 9.5 / ads 1200 ...)")
    income, hours, spent = 0.0, 0.0, {}
    for n, raw in enumerate(spec.read_text(encoding="utf-8-sig").splitlines(), 1):
        line = raw.split("#", 1)[0].strip()
        if not line:
            continue
        m = re.fullmatch(r"(.+?)\s+(-?[\d,]+(?:\.\d+)?)", line)
        if not m:
            fail(f"roi.txt line {n}: a word and a number: {line}")
        word, value = m.group(1).strip().lower(), float(m.group(2).replace(",", ""))
        if word in ("income", "รายได้", "revenue"):
            income += value
        elif word in ("hours", "ชั่วโมง", "hour"):
            hours += value
        else:
            spent[word] = spent.get(word, 0.0) + value
    name = os.environ.get("PROJECT", "").strip() or project_dir.name
    days = int(os.environ.get("DAYS", "90") or 90)
    runs, cloud = gather(days, name)
    rows = summary(runs, cloud, rates())
    machine = rows.get(name, {}).get("total_thb", 0.0)
    cost = machine + sum(spent.values())
    profit = income - cost
    lines = [
        f"project {name} (machine cost from the last {days} days)",
        f"income\t{income:,.0f} baht",
    ]
    lines += [f"{k}\t-{v:,.0f} baht" for k, v in spent.items()]
    lines += [
        f"machine (power, cloud)\t-{machine:,.2f} baht",
        f"profit\t{profit:,.0f} baht",
    ]
    if cost > 0:
        lines.append(f"return on money spent\t{profit / cost:.0%}")
    if hours > 0:
        lines.append(f"per hour of your time\t{profit / hours:,.0f} baht")
    (out / "roi.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
    per_hour = f", {profit / hours:,.0f} baht an hour" if hours else ""
    print(
        f"roi: {name}: income {income:,.0f}, costs {cost:,.0f}, profit {profit:,.0f} baht{per_hour} -> roi.txt",
        flush=True,
    )
