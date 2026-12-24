"""prod qc: check videos and pictures against what Instagram, Facebook, YouTube
and TikTok accept, before posting. Standard library only (prod-post imports it).

  prod-ai qc <file|folder> [--to ig,fb,yt,tt] [--safe <dir>] [--fresh]

Per file: container, codec, colour format, size in pixels, frame rate, length,
file size, sound format, loudness (-14 LUFS is what the platforms play at),
true peak, black at the start or end, and that a social file (<name>_9x16.mp4)
really has that shape. FAIL means the platform turns it down or prod post
cannot send it; WARN means it goes out but looks or sounds worse than it could.

--safe <dir> writes <name>_safe.jpg for tall files: three frames with the parts
the apps cover (name and buttons, caption, side buttons) shaded red, to check by
eye that no text or face sits there. The tool cannot see text itself.

Results are kept in ~/.cache/prod/qc (by file path, size and time), so prod
post does not measure the same file again; --fresh measures again.
"""

import argparse
import hashlib
import json
import os
import pathlib
import re
import subprocess
import sys
import tempfile
from fractions import Fraction

CACHE = pathlib.Path.home() / ".cache/prod/qc"
VIDEO = {".mp4", ".mov", ".mkv", ".webm", ".m4v"}
IMAGE = {".png", ".jpg", ".jpeg", ".webp", ".tif", ".tiff", ".bmp"}
SOCIAL = re.compile(r"_(9x16|4x5|1x1|16x9)\.(mp4|jpg)$")
SHAPES = {"9x16": 9 / 16, "4x5": 4 / 5, "1x1": 1.0, "16x9": 16 / 9}
LABEL = {
    "instagram": "Instagram",
    "facebook": "Facebook",
    "youtube": "YouTube",
    "tiktok": "TikTok",
}
ALIASES = {"ig": "instagram", "fb": "facebook", "yt": "youtube", "tt": "tiktok"}
ALIASES.update({p: p for p in LABEL})
# which platforms prod post sends each social shape to (prod-post PLATFORMS)
SHAPE_TO = {
    "9x16": ("instagram", "facebook", "youtube", "tiktok"),
    "4x5": ("instagram", "facebook"),
    "1x1": ("instagram", "facebook"),
    "16x9": ("youtube", "facebook"),
}
MB = 1024 * 1024
TARGET, LOW, HIGH, PEAK = -14.0, -16.5, -11.5, -1.0
# share of a 9:16 picture the apps cover: top (name, search), bottom (caption,
# music, buttons), right column (like, comment, share); as prod social keeps clear
COVER_TOP, COVER_BOTTOM, COVER_RIGHT, RIGHT_FROM, RIGHT_TO = (
    0.10,
    0.22,
    0.15,
    0.45,
    0.80,
)


# ---------------------------------------------------------------- measuring


def probe(path):
    out = subprocess.run(
        [
            "ffprobe",
            "-v",
            "error",
            "-show_streams",
            "-show_format",
            "-of",
            "json",
            str(path),
        ],
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    data = json.loads(out)
    v = next((s for s in data["streams"] if s["codec_type"] == "video"), None)
    a = next((s for s in data["streams"] if s["codec_type"] == "audio"), None)
    fmt = data.get("format", {})
    info = {
        "size": int(fmt.get("size") or os.path.getsize(path)),
        "format": fmt.get("format_name", ""),
    }
    if v:
        w, h = int(v.get("width") or 0), int(v.get("height") or 0)
        rot = next(
            (
                int(d["rotation"])
                for d in v.get("side_data_list", [])
                if "rotation" in d
            ),
            0,
        )
        if abs(rot) % 180 == 90:
            w, h = h, w

        def rate(key):
            r = v.get(key, "0/0")
            return float(Fraction(r)) if r and not r.endswith("/0") else 0.0

        info.update(
            w=w,
            h=h,
            vcodec=v.get("codec_name"),
            pix_fmt=v.get("pix_fmt", ""),
            fps=rate("avg_frame_rate") or rate("r_frame_rate"),
            rfps=rate("r_frame_rate"),
            field=v.get("field_order", "progressive"),
            vbit=int(v.get("bit_rate") or 0),
            frames=int(v.get("nb_frames") or 0),
        )
    dur = fmt.get("duration") or (v or {}).get("duration") or 0
    info["duration"] = float(dur)
    if a:
        info.update(
            acodec=a.get("codec_name"),
            rate=int(a.get("sample_rate") or 0),
            channels=int(a.get("channels") or 0),
        )
    return info


def faststart(path):
    """True if the index (moov) comes before the media (mdat): the file can
    start playing before it has all arrived."""
    try:
        with open(path, "rb") as f:
            while True:
                head = f.read(8)
                if len(head) < 8:
                    return None
                size, kind = int.from_bytes(head[:4], "big"), head[4:]
                if kind == b"moov":
                    return True
                if kind == b"mdat":
                    return False
                if size == 1:
                    size = int.from_bytes(f.read(8), "big")
                    f.seek(size - 16, 1)
                elif size == 0:
                    return None
                else:
                    f.seek(size - 8, 1)
    except OSError:
        return None


def analyse(path, info):
    """One pass over the file: loudness, true peak, black stretches."""
    has_a = "acodec" in info
    parts, maps = [], []
    if info.get("vcodec") and info["duration"] > 0:
        parts.append("[0:v]scale=320:-2,blackdetect=d=0.4:pix_th=0.08[v]")
        maps += ["-map", "[v]"]
    if has_a:
        parts.append("[0:a:0]ebur128=peak=true:framelog=quiet[a]")
        maps += ["-map", "[a]"]
    if not parts:
        return {}
    err = subprocess.run(
        [
            "ffmpeg",
            "-hide_banner",
            "-nostdin",
            "-i",
            str(path),
            "-filter_complex",
            ";".join(parts),
            *maps,
            "-f",
            "null",
            "-",
        ],
        check=False,
        capture_output=True,
        text=True,
    ).stderr
    out = {"black": []}
    for s, e in re.findall(r"black_start:([\d.]+) black_end:([\d.]+)", err):
        out["black"].append((float(s), float(e)))
    if has_a:
        lufs = re.findall(r"^\s+I:\s+(-?[\d.]+|-inf) LUFS", err, re.MULTILINE)
        peak = re.findall(r"^\s+Peak:\s+(-?[\d.]+|-inf) dBFS", err, re.MULTILINE)
        out["lufs"] = None if not lufs or lufs[-1] == "-inf" else float(lufs[-1])
        out["peak"] = None if not peak or peak[-1] == "-inf" else float(peak[-1])
    return out


def measured(path, fresh=False):
    """probe + analyse, cached by path, size and modification time."""
    st = os.stat(path)
    key = hashlib.sha256(
        f"{os.path.abspath(path)}|{st.st_size}|{st.st_mtime_ns}".encode()
    ).hexdigest()
    cached = CACHE / f"{key[:32]}.json"
    if not fresh and cached.is_file():
        try:
            return json.loads(cached.read_text())
        except ValueError:
            pass
    info = probe(path)
    info["faststart"] = (
        faststart(path)
        if pathlib.Path(path).suffix.lower() in (".mp4", ".mov", ".m4v")
        else None
    )
    if pathlib.Path(path).suffix.lower() in VIDEO:
        info.update(analyse(path, info))
    CACHE.mkdir(parents=True, exist_ok=True)
    cached.write_text(json.dumps(info))
    return info


# ---------------------------------------------------------------- judging


def platforms_for(path, info):
    """The platforms a file would go to: from its social name, else its shape."""
    is_video = pathlib.Path(path).suffix.lower() in VIDEO
    m = SOCIAL.search(pathlib.Path(path).name)
    if m:
        to = SHAPE_TO[m[1]]
    elif info.get("w") and info.get("h"):
        r = info["w"] / info["h"]
        to = (
            SHAPE_TO["9x16"]
            if r < 0.7
            else SHAPE_TO["4x5"]
            if r < 1.2
            else SHAPE_TO["16x9"]
        )
    else:
        to = tuple(LABEL)
    if not is_video:
        to = tuple(p for p in to if p in ("instagram", "facebook"))
    return to


def mmss(t):
    t = round(t)
    return f"{t // 60}:{t % 60:02}"


DEVICE = ("Make", "Model", "SerialNumber", "LensSerialNumber", "OwnerName")


def located(path):
    """Names of location and device tags in the file (exiftool; [] when it is missing)."""
    try:
        r = subprocess.run(
            ["exiftool", "-q", "-q", "-m", "-json", "-a", "-Location:all", "-Location",
             *(f"-{t}" for t in DEVICE), str(path)],
            check=False, capture_output=True, text=True, timeout=60,
        )  # fmt: skip
        items = json.loads(r.stdout or "[]")
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return []
    return sorted({k for item in items for k in item if k != "SourceFile"})


def judge(path, info, to):
    """[(level, platforms or (), text)]: level FAIL or WARN; () means every one."""
    name = pathlib.Path(path).name
    is_video = pathlib.Path(path).suffix.lower() in VIDEO
    out = []

    def add(level, where, text):
        where = tuple(p for p in where if p in to)
        if where or not to:
            out.append((level, where if set(where) != set(to) else (), text))

    every = tuple(to)
    found = located(path)
    if found:
        where = [t for t in found if t not in DEVICE]
        if where:
            add(
                "FAIL",
                every,
                f"GPS position of where it was made is in the file: prod-nometa {name} takes it out",
            )
        else:
            add(
                "WARN",
                every,
                f"the device (make, model) is in the file: prod-nometa {name} takes it out",
            )
    if not info.get("vcodec"):
        add("FAIL", every, "no picture in this file")
        return out
    w, h = info["w"], info["h"]
    m = SOCIAL.search(name)
    if m:
        want = SHAPES[m[1]]
        if abs(w / h - want) > 0.01 * want:
            add("FAIL", every, f"named {m[1]} but is {w}x{h}")
    if is_video:
        judge_video(info, to, add, w, h, m[1] if m else None)
    else:
        judge_image(path, info, add, w, h)
    return out


PRINT = re.compile(r"_(print|proof)\.\w+$")  # as prod print names its files
ALWAYS = (
    "GPS position",
    "the device",
    "no picture",
)  # findings that count wherever a file goes


POSTED = re.compile(r"_(post|story|square|wide)\.jpg$")  # as prod layout names a post


def judge_hand_over(path, info):
    """judge() for a file that goes to a client, who may never post it. Videos and files named for
    a post keep every rule. Another picture that a platform would refuse is a WARN, and a print
    file (or the picture prod print made it from) is not held to a platform's rules at all."""
    path = pathlib.Path(path)
    rows = judge(path, info, platforms_for(path, info))
    if path.suffix.lower() in VIDEO or any(
        named.search(path.name) for named in (SOCIAL, POSTED)
    ):
        return rows
    printed = PRINT.search(path.name) or any(
        (folder / f"{path.stem}_print.{ext}").is_file()
        for folder in (path.parent, path.parent / "print")
        for ext in ("pdf", "tif")
    )
    out = []
    for level, where, text in rows:
        if text.startswith(ALWAYS):
            out.append((level, where, text))
        elif not printed:
            only = " (matters only if it is posted)" if level == "FAIL" else ""
            out.append(("WARN", where, text + only))
    return out


def judge_video(info, to, add, w, h, shape):
    every = tuple(to)
    vc, fps, dur, size = info["vcodec"], info["fps"], info["duration"], info["size"]
    if not re.search(r"mp4|mov", info["format"]):
        add("FAIL", ("instagram", "facebook"), f"not MP4 or MOV ({info['format']})")
    if vc not in ("h264", "hevc"):
        add("FAIL", every, f"video codec {vc}: H.264 is what every platform takes")
    if info["pix_fmt"] not in ("yuv420p", "yuvj420p"):
        add(
            "FAIL",
            ("instagram",),
            f"colour format {info['pix_fmt']}: Instagram needs 4:2:0 (yuv420p)",
        )
        add(
            "WARN",
            ("facebook", "youtube", "tiktok"),
            f"colour format {info['pix_fmt']}: yuv420p plays everywhere",
        )
    if info.get("field") not in (None, "", "progressive", "unknown"):
        add("WARN", every, "interlaced picture: shows combing on phones")
    if not 23 <= round(fps, 2) <= 60:
        add(
            "FAIL",
            ("instagram", "tiktok"),
            f"{fps:.3g} fps: Instagram and TikTok take 23-60 fps",
        )
        add("WARN", ("facebook", "youtube"), f"{fps:.3g} fps")
    if info.get("rfps") and abs(info["rfps"] - fps) > 0.5:
        add(
            "WARN",
            every,
            f"changing frame rate (about {fps:.3g} fps): can drift out of sync with the sound",
        )
    short = min(w, h)
    if short < 360 or max(w, h) > 4096:
        add("FAIL", ("tiktok",), f"{w}x{h}: TikTok takes 360-4096 pixels a side")
    if short < 720:
        add("WARN", every, f"{w}x{h}: soft on phones (1080 on the short side is best)")
    if w > 1920:
        add(
            "WARN",
            ("instagram",),
            f"{w} pixels wide: Instagram scales it down to 1920 at most",
        )
    if dur < 3:
        add(
            "FAIL",
            ("instagram", "tiktok"),
            f"{dur:.1f}s long: Instagram and TikTok need 3 s or more",
        )
    if dur > 15 * 60:
        add(
            "FAIL",
            ("instagram",),
            f"{mmss(dur)} long: Instagram Reels are at most 15 min",
        )
    if dur > 10 * 60:
        add(
            "FAIL",
            ("tiktok",),
            f"{mmss(dur)} long: TikTok takes at most 10 min (most accounts 3 min)",
        )
    elif dur > 3 * 60:
        add(
            "WARN",
            ("tiktok",),
            f"{mmss(dur)} long: many TikTok accounts take only 3 min (prod post checks the account)",
        )
    if shape == "9x16" and dur > 180:
        add(
            "WARN",
            ("youtube",),
            f"{mmss(dur)} long: over 3 min goes up as a normal video, not a Short",
        )
    if size > 300 * MB:
        add(
            "FAIL",
            ("instagram",),
            f"{size / MB:.0f} MB: Instagram Reels take at most 300 MB",
        )
    if size > 4096 * MB:
        add("FAIL", ("tiktok",), f"{size / MB:.0f} MB: TikTok takes at most 4 GB")
    if info.get("vbit") and info["vbit"] > 25_000_000:
        add(
            "WARN",
            ("instagram",),
            f"video {info['vbit'] / 1e6:.0f} Mbit/s: Instagram's limit is 25",
        )
    if info.get("faststart") is False:
        add(
            "WARN",
            every,
            "index at the end of the file (not 'faststart'): slower to start on the web",
        )
    judge_sound(info, add, every)
    judge_black(info, add, every, dur)


def judge_sound(info, add, every):
    if "acodec" not in info:
        add(
            "WARN",
            every,
            "no sound: Reels, Shorts and TikTok show it less without sound",
        )
        return
    if info["acodec"] != "aac":
        add("FAIL", ("instagram",), f"sound {info['acodec']}: Instagram needs AAC")
        add(
            "WARN",
            ("facebook", "youtube", "tiktok"),
            f"sound {info['acodec']}: AAC plays everywhere",
        )
    if info.get("rate", 0) > 48000:
        add(
            "FAIL",
            ("instagram",),
            f"sound at {info['rate']} Hz: Instagram takes 48 kHz at most",
        )
    if info.get("channels", 0) > 2:
        add(
            "WARN",
            every,
            f"{info['channels']} sound channels: phones play stereo (mixed down by the app)",
        )
    lufs, peak = info.get("lufs"), info.get("peak")
    fix = "prod ai loudness <project> evens it to -14"
    if lufs is None:
        add("WARN", every, "the sound track is silent")
        return
    if lufs < LOW:
        add(
            "WARN", every, f"quiet: {lufs:.1f} LUFS, the apps play at about -14 ({fix})"
        )
    elif lufs > HIGH:
        add(
            "WARN",
            every,
            f"loud: {lufs:.1f} LUFS, the apps turn it down to about -14 ({fix})",
        )
    if peak is not None and peak > PEAK:
        add(
            "WARN",
            every,
            f"peaks at {peak:+.1f} dBTP: can crackle after the app re-encodes it (keep under -1)",
        )


def judge_black(info, add, every, dur):
    for s, e in info.get("black", []):
        if s < 0.05 and e >= 0.4:
            add(
                "WARN",
                every,
                f"starts with {e:.1f}s of black: the first frame is the cover in some apps",
            )
        elif dur and e >= dur - 0.1 and e - s >= 1.0:
            add("WARN", every, f"ends with {e - s:.1f}s of black")
        elif e - s >= 2.0:
            add("WARN", every, f"{e - s:.1f}s of black at {mmss(s)}")


def judge_image(path, info, add, w, h):
    ext = pathlib.Path(path).suffix.lower()
    size, r = info["size"], w / h
    if ext not in (".jpg", ".jpeg"):
        add("FAIL", ("instagram",), f"{ext} picture: Instagram takes JPEG only")
    if info.get("pix_fmt", "").startswith(("cmyk", "ycck")):
        add("FAIL", ("instagram", "facebook"), "CMYK colours: save it as RGB")
    if size > 8 * MB:
        add("FAIL", ("instagram",), f"{size / MB:.1f} MB: Instagram takes 8 MB at most")
    if size > 10 * MB:
        add(
            "WARN",
            ("facebook",),
            f"{size / MB:.1f} MB: Facebook may refuse photos over 10 MB",
        )
    if not 0.8 - 0.005 <= r <= 1.91 + 0.005:
        add(
            "FAIL",
            ("instagram",),
            f"{w}x{h}: Instagram takes shapes from 4:5 to 1.91:1",
        )
    if w < 320:
        add("FAIL", ("instagram",), f"{w} pixels wide: Instagram needs 320 or more")
    elif w > 1440:
        add(
            "WARN", ("instagram",), f"{w} pixels wide: Instagram scales it down to 1440"
        )
    if min(w, h) < 1080:
        add(
            "WARN",
            ("instagram", "facebook"),
            f"{w}x{h}: soft on phones (1080 on the short side is best)",
        )


# ---------------------------------------------------------------- the safe-area picture


def safe_preview(path, info, dest):
    """Three frames of a tall file with the parts the apps cover shaded."""
    w, h = 360, 640
    zones = [  # x, y, width, height
        (0, 0, w, round(h * COVER_TOP)),
        (0, round(h * (1 - COVER_BOTTOM)), w, round(h * COVER_BOTTOM)),
        (
            round(w * (1 - COVER_RIGHT)),
            round(h * RIGHT_FROM),
            round(w * COVER_RIGHT),
            round(h * (RIGHT_TO - RIGHT_FROM)),
        ),
    ]
    # darkened, with a red edge: shows up on any picture, red or not
    boxes = ",".join(
        f"drawbox=x={x}:y={y}:w={bw}:h={bh}:color=black@0.55:t=fill,"
        f"drawbox=x={x}:y={y}:w={bw}:h={bh}:color=red:t=3"
        for x, y, bw, bh in zones
    )
    fit = f"scale={w}:{h}:force_original_aspect_ratio=decrease,pad={w}:{h}:(ow-iw)/2:(oh-ih)/2"
    is_video = pathlib.Path(path).suffix.lower() in VIDEO
    times = [info["duration"] * f for f in (0.2, 0.5, 0.8)] if is_video else [None]
    with tempfile.TemporaryDirectory() as tmp:
        frames = []
        for i, t in enumerate(times):
            f = pathlib.Path(tmp, f"{i}.png")
            seek = ["-ss", f"{t:.2f}"] if t is not None else []
            subprocess.run(
                [
                    "ffmpeg",
                    "-hide_banner",
                    "-loglevel",
                    "error",
                    "-y",
                    *seek,
                    "-i",
                    str(path),
                    "-frames:v",
                    "1",
                    "-vf",
                    f"{fit},{boxes}",
                    str(f),
                ],
                check=True,
            )
            frames.append(f)
        inputs = [x for f in frames for x in ("-i", str(f))]
        gap = "".join(
            f"[{i}:v]pad=iw+8:ih:0:0:white[p{i}];" for i in range(len(frames))
        )
        stack = (
            gap
            + "".join(f"[p{i}]" for i in range(len(frames)))
            + f"hstack=inputs={len(frames)}"
            if len(frames) > 1
            else "null"
        )
        subprocess.run(
            [
                "ffmpeg",
                "-hide_banner",
                "-loglevel",
                "error",
                "-y",
                *inputs,
                "-filter_complex",
                stack,
                "-q:v",
                "3",
                str(dest),
            ],
            check=True,
        )


# ---------------------------------------------------------------- report


def check(path, platform=None, fresh=False):
    """(fails, warnings) for one file going to `platform` (or every platform
    it suits): lists of text. Used by prod-post."""
    info = measured(path, fresh)
    to = (platform,) if platform else platforms_for(path, info)
    found = judge(path, info, to)
    pick = lambda lv: [t for lv2, _w, t in found if lv2 == lv]  # noqa: E731
    return pick("FAIL"), pick("WARN")


def summary(info, is_video):
    if not info.get("vcodec"):
        return "no picture"
    bits = [f"{info['w']}x{info['h']}"]
    if is_video:
        bits += [
            f"{info['fps']:.3g} fps",
            mmss(info["duration"]),
            f"{info['vcodec']}/{info.get('acodec', 'no sound')}",
        ]
        if info.get("lufs") is not None:
            peak = (
                f", peak {info['peak']:+.1f} dBTP"
                if info.get("peak") is not None
                else ""
            )
            bits.append(f"{info['lufs']:.1f} LUFS{peak}")
    size = info["size"]
    bits.append(f"{size / MB:.1f} MB" if size >= MB else f"{size // 1024} KB")
    return ", ".join(bits)


def files_in(target):
    p = pathlib.Path(target)
    if p.is_file():
        return [p]
    return [
        f
        for f in sorted(p.iterdir())
        if f.is_file()
        and f.suffix.lower() in VIDEO | IMAGE
        and not f.name.startswith((".", "_"))
        and not re.search(r"_(safe|thumb\d+)\.jpg$", f.name)
    ]


def cli(argv):
    ap = argparse.ArgumentParser(prog="prod-ai qc")
    ap.add_argument("target")
    ap.add_argument("--to", default="")
    ap.add_argument("--safe", default="")
    ap.add_argument("--fresh", action="store_true")
    a = ap.parse_args(argv)
    if not pathlib.Path(a.target).exists():
        sys.exit(f"not found: {a.target}")
    only = []
    for word in filter(None, (x.strip().lower() for x in a.to.split(","))):
        if word not in ALIASES:
            sys.exit(f"--to: unknown platform {word} (ig, fb, yt, tt)")
        only.append(ALIASES[word])
    files = files_in(a.target)
    if not files:
        sys.exit(f"no videos or pictures in {a.target}")
    fails = warns = 0
    for f in files:
        is_video = f.suffix.lower() in VIDEO
        try:
            info = measured(f, a.fresh)
        except subprocess.CalledProcessError:
            print(
                f"{f.name}\n  FAIL  cannot be read (damaged, or not a video or picture)\n"
            )
            fails += 1
            continue
        to = platforms_for(f, info)
        if only:
            # asked for: judge by those platforms' rules whatever the shape
            to = tuple(p for p in only if is_video or p in ("instagram", "facebook"))
            if not to:
                print(
                    f"{f.name}: a picture; YouTube and TikTok posts here are video only\n"
                )
                continue
        found = judge(f, info, to)
        print(f"{f.name}  ({summary(info, is_video)})")
        for level, where, text in sorted(found, key=lambda x: x[0] != "FAIL"):
            names = [LABEL[p] for p in (where or to)]
            who = ", ".join(names) if where or len(names) == 1 else "all"
            print(f"  {level}  {who:<20} {text}")
        bad = {p for lv, wh, _t in found if lv == "FAIL" for p in (wh or to)}
        good = [LABEL[p] for p in to if p not in bad]
        print(f"  ok for: {', '.join(good) if good else 'none'}")
        if a.safe and info.get("w") and info["h"] and info["w"] / info["h"] < 0.7:
            dest = pathlib.Path(a.safe, f"{f.stem}_safe.jpg")
            dest.parent.mkdir(parents=True, exist_ok=True)
            safe_preview(f, info, dest)
            print(
                f"  look: {dest.name} (red: covered by the app's buttons and caption)"
            )
        print()
        fails += sum(1 for x in found if x[0] == "FAIL")
        warns += sum(1 for x in found if x[0] == "WARN")
    print(f"{len(files)} file(s): {fails} FAIL, {warns} WARN")
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    cli(sys.argv[1:])
