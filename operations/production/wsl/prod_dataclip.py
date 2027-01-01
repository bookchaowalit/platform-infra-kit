"""prod-ai dataclip: each .csv as a moving chart clip (Remotion). Free, on the CPU.

  bar    the bars grow one after another (up to 4 series side by side)
  line   the lines are drawn from left to right, the newest value beside them
  race   the bars change places from period to period

The .csv is the one prod ai chart takes: a header row, then a label and its numbers. Dates as
labels make a line, dates as column names a race, the rest bars. <name>.txt sets type:,
title:, sub:, unit:, source: and note:.

Remotion is free for a person or a company of up to 3 people; a larger company that renders
with it needs its own licence (remotion.dev/license).
"""

import glob
import json
import math
import os
import pathlib
import re
import shutil
import subprocess
import tempfile

import prod_webkit as wk
from prod_web import chrome, fail, rgb

SIZES = {
    "16:9": (1920, 1080),
    "1:1": (1080, 1080),
    "4:5": (1080, 1350),
    "9:16": (1080, 1920),
}
THEMES = {"light": ("#fbfaf7", "#1d1f24"), "dark": ("#15171c", "#f4f4f2")}
# after the brand's colour; each differs from the next in lightness as well as in hue
MORE = {
    "light": ["#d97a1f", "#27508f", "#3f8f6b", "#8a4f9e", "#b3261e", "#6b7280", "#0f8ea8", "#a3781a", "#c2557e"],
    "dark": ["#f0a24f", "#7fa8e8", "#6cc49a", "#c08fd6", "#ef7d73", "#a5abb8", "#57c1d9", "#d6b04f", "#ea8fb2"],
}  # fmt: skip
TYPES = ("bar", "line", "race")
MOST = {"bar": (14, 4), "line": (400, 6), "race": (200, 40)}  # labels, series


def colours(accent, theme):
    """The brand's colour, then the others without those that look like it."""
    mine = rgb(accent)
    return [accent, *(c for c in MORE[theme] if math.dist(mine, rgb(c)) > 60)]


def read_options(path):
    opts = {}
    if path.is_file():
        for n, raw in enumerate(path.read_text(encoding="utf-8-sig").splitlines(), 1):
            s = raw.strip()
            if not s or s.startswith("#"):
                continue
            m = re.match(
                r"^(type|title|sub|unit|source|note)\s*:\s*(.*)$", s, re.IGNORECASE
            )
            if not m:
                fail(
                    f"{path.name} line {n}: type:, title:, sub:, unit:, source: or note:"
                )
            opts[m[1].lower()] = m[2].strip()
    kind = opts.get("type", "").lower()
    if kind and kind not in TYPES:
        fail(f"{path.name}: type must be one of {', '.join(TYPES)}")
    opts["type"] = kind
    return opts


def dated(names):
    from prod_chart import TIMEY

    return len(names) > 1 and sum(
        bool(TIMEY.match(n.strip())) for n in names
    ) >= 0.7 * len(names)


def plan(labels, series, kind=""):
    """(kind, labels, series) ready to draw; a race has its periods as the labels."""
    across = dated([n for n, _v in series])
    down = dated(labels)
    if (
        not kind
        and (down or across)
        and any(v is not None and v < 0 for _n, vs in series for v in vs)
    ):
        kind = "line"  # only a line goes below zero
    if not kind:
        # two dates only: bars side by side compare them better than two points or a race
        kind = "line" if down and len(labels) >= 3 else ("race" if len(labels) > 1 else "line") if across and len(series) >= 3 else "bar"  # fmt: skip
    if kind in ("race", "line") and across and not down:
        labels, series = (
            [n for n, _v in series],
            [(name, [v[i] for _n, v in series]) for i, name in enumerate(labels)],
        )
    if kind == "race" and (len(labels) < 2 or len(series) < 2):
        fail("a race needs two periods or more and two names or more")
    most = MOST[kind]
    if len(labels) > most[0] or len(series) > most[1]:
        fail(f"a {kind} clip takes up to {most[0]} labels and {most[1]} series; here {len(labels)} and {len(series)}")  # fmt: skip
    if kind != "line" and any(v is not None and v < 0 for _n, vs in series for v in vs):
        fail(f"a {kind} clip cannot show numbers below zero: use type: line")
    return kind, labels, series


def fits(data):
    """Stops when the bars of a clip would be too thin to read (the sizes of Bars and Clip in
    dataclip.jsx, in units of a 1080th of the shorter side)."""
    unit = min(data["width"], data["height"]) / 1080
    w, h = data["width"] / unit - 144, data["height"] / unit - 144 - 36
    many, names = len(data["series"]), data["labels"]

    def lines(text, letter, wide):
        return math.ceil(len(text) * letter / wide)

    note = "  ".join(filter(None, [data["source"] and f"ที่มา: {data['source']}", data["note"]]))  # fmt: skip
    h -= lines(data["title"], 36, w) * 76 + lines(data["sub"], 19, w) * 52
    rows, used = 1, 0
    for s in data["series"]:
        wide = min(w, len(s["name"]) * 17 + 66)
        if used and used + wide > w:
            rows, used = rows + 1, 0
        used += wide
    h -= (rows * 44 + 12) * (many > 1)
    if note or data["logo"]:
        h -= max(1, lines(note, 15, w * (0.78 if data["logo"] else 1))) * 36 + 24
    narrow = w < 1100 or max(len(n) for n in names) > 18
    room = (22 * many + 39) / 0.88 if narrow else max(22 * many / 0.66, 40)
    if len(names) > h / room:
        fail(f"{len(names)} rows of {many} bar(s) are too small to read at this size: at most {max(0, int(h / room))}; take ASPECT=9:16, fewer rows, or two files")  # fmt: skip


def headless():
    """(browser, is it the small headless one)."""
    small = sorted(glob.glob(str(pathlib.Path.home() / ".cache/ms-playwright/chromium_headless_shell-*/*/*headless*shell")))  # fmt: skip
    if small:
        return small[-1], True
    exe = chrome()
    if not exe:
        fail("no Chromium on this machine (npx playwright install chromium)")
    return exe, False


def dataclip(src, out):
    """A clip and a still of each pushed .csv. ASPECT=16:9|1:1|4:5|9:16, DURATION=8 (4-60 s),
    THEME=light|dark, ACCENT=#rrggbb."""
    import prod_3d as p3
    import prod_design as pd
    import prod_layout as pl
    from prod_chart import read_csv

    src, out = pathlib.Path(src), pathlib.Path(out)
    files = (
        [src]
        if src.is_file()
        else sorted(f for f in src.glob("*.csv") if not f.name.startswith((".", "_")))
    )
    if not files:
        fail("push one or more .csv files: a header row, then label,value rows")
    root = src if src.is_dir() else src.parent
    aspect = os.environ.get("ASPECT", "").strip() or "9:16"
    if aspect not in SIZES:
        fail(f"ASPECT must be one of {', '.join(SIZES)}: {aspect}")
    theme = os.environ.get("THEME", "").strip().lower() or "light"
    if theme not in THEMES:
        fail("THEME must be light or dark")
    # not SECONDS: that is bash's own variable
    seconds = p3.env_num("DURATION", 8, 4, 60)
    _name, accent, logo, font = pd.brand_kit(root)
    accent = "#{:02x}{:02x}{:02x}".format(*accent[:3])
    browser, shell = headless()
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        tmp = pathlib.Path(tmp)
        public = tmp / "public"
        public.mkdir()
        shutil.copy(font or pl.kanit("Kanit-SemiBold.ttf"), public / "bold.ttf")
        shutil.copy(font or pl.kanit("Kanit-Regular.ttf"), public / "regular.ttf")
        if logo is not None:
            logo.save(public / "logo.png")
        clips = []
        for f in files:
            labels, series = read_csv(f)
            opts = read_options(f.with_suffix(".txt"))
            kind, labels, series = plan(labels, series, opts["type"])
            data = {
                "kind": kind, "labels": labels,
                "series": [{"name": n, "values": v} for n, v in series],
                "title": opts.get("title") or f.stem.replace("_", " "),
                "sub": opts.get("sub", ""), "unit": opts.get("unit", ""),
                "source": opts.get("source", ""), "note": opts.get("note", ""),
                "colours": colours(accent, theme),
                "bg": THEMES[theme][0], "ink": THEMES[theme][1],
                "logo": "logo.png" if logo is not None else "",
                "width": SIZES[aspect][0], "height": SIZES[aspect][1], "seconds": seconds,
            }  # fmt: skip
            if kind == "bar":
                fits(data)
            clips.append({"data": data, "video": str((out / f"{f.stem}_clip.mp4").resolve()),
                          "poster": str((out / f"{f.stem}_clip.jpg").resolve())})  # fmt: skip
        job = tmp / "job.json"
        job.write_text(
            json.dumps({"publicDir": str(public), "browser": browser, "shell": shell, "clips": clips}),
            encoding="utf-8",
        )  # fmt: skip
        r = subprocess.run(
            [wk.tool("node"), str(wk.HERE / "render.mjs"), str(wk.kit()), str(wk.HERE / "dataclip.jsx"), str(job)],
            env=wk.node_env(), capture_output=True, text=True, timeout=3600, check=False)  # fmt: skip
        if r.returncode:
            fail(f"Remotion could not render it:\n{(r.stdout + r.stderr)[-2500:]}")
        print(r.stdout.strip())
