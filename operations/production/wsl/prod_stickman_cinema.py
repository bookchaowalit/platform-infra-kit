"""HDR=1 and CINEMA=1 of prod ai stickman (a part of prod_stickman.py).

HDR=1: the shots are drawn once more for bright screens (Rec.2100 PQ, 10 bit): what is white in the usual clip
shines with 203 nits, fire, blasts and fireworks with up to 1000. It is no stretched copy of the usual clip.
CINEMA=1: cinema/ has every picture as the X'Y'Z' .tif files and the six .wav files a cinema's lab makes its
package (DCP) from. The package itself is not made here.
"""

import math
import re
import subprocess

import prod_stickman_master as masters

WHITE = 203  # nits of what is white and does not shine (ITU-R BT.2408)
MOST = 1000
FRAMES = (24, 25, 30, 48, 50, 60)  # a second, that a cinema's package can have
SCREENS = {"flat": (1998, 1080), "scope": (2048, 858)}
NUMBERED = "[0-9]" * 7 + ".tif"
EARS = ("L", "R", "C", "LFE", "Ls", "Rs")
TAGS = (
    "setparams=colorspace=bt2020nc:color_primaries=bt2020:color_trc=smpte2084:range=tv"
)
X265 = [
    "-c:v",
    "libx265",
    "-preset",
    "medium",
    "-tag:v",
    "hvc1",
    "-pix_fmt",
    "yuv420p10le",
]
SAID = [
    "-colorspace",
    "bt2020nc",
    "-color_primaries",
    "bt2020",
    "-color_trc",
    "smpte2084",
    "-color_range",
    "tv",
]
# red, green, blue and white of BT.2020 in 0.00002, the brightest and darkest a screen shows in 0.0001 nits
SCREEN = f"G(8500,39850)B(6550,2300)R(35400,14600)WP(15635,16450)L({MOST * 10000},50)"
TO_2020 = ((0.6274, 0.3293, 0.0433), (0.0691, 0.9195, 0.0114), (0.0164, 0.0880, 0.8956))
TO_XYZ = (
    (0.4124564, 0.3575761, 0.1804375),
    (0.2126729, 0.7151522, 0.0721750),
    (0.0193339, 0.1191920, 0.9503041),
)


def times(m, v):
    return [sum(a * b for a, b in zip(row, v)) for row in m]


def pq(nits):
    """The part of the whole signal (0 to 1) for a brightness."""
    p = (max(0.0, nits) / 10000) ** 0.1593017578125
    return ((0.8359375 + 18.8515625 * p) / (1 + 18.6875 * p)) ** 78.84375


def bright(color):
    """A colour (0 to 255 each) of the usual clip as the same colour in the HDR one."""
    light = [x / 12.92 if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4 for x in (c / 255 for c in color)]  # fmt: skip
    return [
        round(255 * pq(WHITE * x)) if x > 1e-6 else 0 for x in times(TO_2020, light)
    ]


def brights(ink):
    """The colours (0 to 255) of a whole drawing as those of a 16 bit HDR picture."""
    import numpy as np

    c = np.asarray(ink, np.float64) / 255
    light = np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)
    p = (
        np.clip(light @ np.array(TO_2020).T, 0, None) * WHITE / 10000
    ) ** 0.1593017578125
    return (
        65535 * ((0.8359375 + 18.8515625 * p) / (1 + 18.6875 * p)) ** 78.84375
    ).astype(np.float32)


def words(ass):
    """captions.ass with the colours of its letters for HDR: a white of 255 would be the brightest light there is."""

    def one(found):
        alpha, rest = found[1] or "", found[2]
        b, g, r = (int(rest[i : i + 2], 16) for i in (0, 2, 4))
        r, g, b = bright((r, g, b))
        return f"&H{alpha}{b:02X}{g:02X}{r:02X}"

    def line(x):
        color = r"&H([0-9A-Fa-f]{2})?([0-9A-Fa-f]{6})(?![0-9A-Fa-f])"
        if x.startswith("Dialogue:"):  # what is read stays as it is written
            return re.sub(r"\{[^}]*\}", lambda m: re.sub(color, one, m[0]), x)
        return re.sub(color, one, x)

    return "".join(map(line, ass.splitlines(keepends=True)))


def run(*args):
    subprocess.run(["ffmpeg", "-nostdin", "-hide_banner", "-loglevel", "error", "-y", *map(str, args)], check=True)  # fmt: skip


def shot(pictures, fps, size, dest):
    """A folder of 16 bit PQ pictures as the clip of a shot."""
    w, h = size
    run("-framerate", fps, "-i", pictures / "%04d.png", "-vf", f"scale={w}:{h}:flags=lanczos:out_color_matrix=bt2020:out_range=tv,setsar=1,format=yuv420p10le,{TAGS}",
        *X265, "-crf", 10, *SAID, "-x265-params", "log-level=error", dest)  # fmt: skip


def halves(parts, size, line, folder):
    """The pictures of the two halves of a split shot beside each other, a white line between them."""
    w, h = size
    wide = w // 2 - line
    white = "0x" + "".join(f"{c:02X}" for c in bright((255, 255, 255)))
    graph = (
        f"[0:v]scale={w // 2}:{h},crop={wide}:{h}:0:0,pad={wide + 2 * line}:{h}:0:0:{white}[a];"
        f"[1:v]scale={w // 2}:{h},crop={wide}:{h}:{line}:0[b];[a][b]hstack,format=rgb48be"
    )
    run("-i", parts[0] / "%04d.png", "-i", parts[1] / "%04d.png", "-filter_complex", graph, "-start_number", 1, folder / "%04d.png")  # fmt: skip


def card(usual, dest):
    """The clip of an intro or outro in the colours of the HDR one."""
    run("-i", usual, "-vf", f"zscale=matrixin=170m:transferin=709:primariesin=709:rangein=limited:matrix=2020_ncl:transfer=smpte2084:primaries=2020:range=limited:npl={WHITE},format=yuv420p10le,{TAGS}",
        *X265, "-crf", 10, *SAID, "-x265-params", "log-level=error", dest)  # fmt: skip


def last(crf=16):
    """The settings of the finished HDR clip."""
    told = f"log-level=error:hdr-opt=1:repeat-headers=1:colorprim=bt2020:transfer=smpte2084:colormatrix=bt2020nc:master-display={SCREEN}:max-cll={MOST},400"  # fmt: skip
    return [*X265, "-crf", str(crf), *SAID, "-x265-params", told]


def screen_for(size):
    """(name, size) of the cinema picture a clip fits best in, what is left over stays black."""
    w, h = size
    name = "scope" if w / h > 2.1 else "flat"
    return name, SCREENS[name]


def xyz(color):
    """A colour of the usual clip (0 to 1 each, for a screen with gamma 2.4) as X'Y'Z' (0 to 1 each)."""
    light = times(TO_XYZ, [c**2.4 for c in color])
    return [min(1.0, (48 * x / 52.37)) ** (1 / 2.6) for x in light]


def cube(dest, n=65):
    """The table ffmpeg turns the colours with. Black needs it dense: it is laid out over the square of the signal."""
    rows = [f"TITLE \"Rec.709 to X'Y'Z'\"", f"LUT_3D_SIZE {n}"]  # noqa: F541
    k = [i / (n - 1) for i in range(n)]
    # 12 bits that stand at the upper end of 16
    rows += [" ".join(f"{round(4095 * v) * 16 / 65535:.6f}" for v in xyz((r, g, b))) for b in k for g in k for r in k]  # fmt: skip
    dest.write_text("\n".join(rows) + "\n", encoding="utf-8")


ABOUT = """{name}: what a cinema's lab needs to make a DCP

picture/  {count} pictures, {w}x{h} ({screen}), {fps} a second, X'Y'Z' (12 bits in 16 bit .tif, white 48 cd/m2, gamma 2.6)
          from Rec.709 seen at gamma 2.4; the clip is {cw}x{ch}, black around it
sound/    six .wav files, 48 kHz 24 bit, -23 LUFS together: {ears}
{name}.srt  the words, not burned into the pictures: {burned}

Ask the lab: is {fps} a second right for the cinema{ask}, and how loud is it there. They pack it, name it and
test it in a cinema; no DCP is made here.
"""


def cinema(spec, master, sound, srt, out, name, total):
    """master: the ProRes clip; sound: the folder with mix_5.1.wav."""
    folder = out / "cinema"
    (folder / "picture").mkdir(parents=True, exist_ok=True)
    (folder / "sound").mkdir(exist_ok=True)
    for old in (folder / "picture").glob(NUMBERED):
        old.unlink()
    screen, (w, h) = screen_for(spec["size"])
    table = folder / "xyz.cube"
    cube(table)
    graph = (
        f"scale={w}:{h}:force_original_aspect_ratio=decrease:force_divisible_by=2:flags=lanczos:in_color_matrix=bt709:in_range=tv:out_range=pc,"
        f"format=gbrp16le,pad={w}:{h}:(ow-iw)/2:(oh-ih)/2:black,lut3d={table.name}:interp=tetrahedral,format=rgb48le"
    )
    subprocess.run(["ffmpeg", "-nostdin", "-hide_banner", "-loglevel", "error", "-y", "-i", str(master.resolve()), "-an", "-vf", graph, "-c:v", "tiff",
                    "-compression_algo", "deflate", "-start_number", "1", "picture/%07d.tif"], check=True, cwd=folder)  # fmt: skip
    table.unlink()
    split = "[0:a]channelsplit=channel_layout=5.1" + "".join(f"[{e}]" for e in EARS)
    outs = [x for e in EARS for x in ("-map", f"[{e}]", *masters.SOUND, "-t", f"{total:.3f}", folder / "sound" / f"{name}_{e}.wav")]  # fmt: skip
    run("-i", sound / "mix_5.1.wav", "-filter_complex", split, *outs)
    (folder / f"{name}.srt").write_text(srt, encoding="utf-8")
    count, fps = len(list((folder / "picture").glob(NUMBERED))), spec["fps"]
    (folder / "cinema.txt").write_text(ABOUT.format(
        name=name, count=count, w=w, h=h, screen=screen, fps=fps, cw=spec["size"][0], ch=spec["size"][1], ears=", ".join(EARS),
        burned="they are in the ProRes clip with words", ask="" if fps == 24 else " (24 is what every one of them can show)"), encoding="utf-8")  # fmt: skip
    size = sum(f.stat().st_size for f in folder.rglob("*") if f.is_file())
    print(f"cinema/: {count} pictures and 6 sounds, {size / 1e9:.1f} GB", flush=True)
    if count != round(total * fps):
        raise RuntimeError(f"cinema/picture has {count} pictures, not {math.floor(total * fps + 0.5)}")  # fmt: skip
