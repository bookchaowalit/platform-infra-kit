"""prod-ai web, UI/UX, interactive and AR work, free on the CPU:

  tokens     design tokens from the brand kit: colour scales, type, spacing, radius, shadows as
             JSON (W3C), CSS variables (light and dark), a Tailwind preset and a style guide page
  wireframe  grey wireframes of each screen in wireframe.txt (phone and desktop pictures) and a
             clickable prototype page linking the screens
  prototype  a clickable prototype from finished screen pictures and flow.txt (hotspots)
  htmlad     HTML5 banner ads in the standard sizes (clickTag, under 150 KB, a backup picture)
  story      an interactive story page from story.txt (passages and choices), with a Twine file
  arview     a web page per 3D model that turns in the browser and opens in AR on phones
             (model-viewer; USDZ for iPhone)

Pictures of pages are taken with the headless Chromium on WSL (Playwright's copy); without it
the pages are still made and the pictures are skipped with a note.
"""

import base64
import colorsys
import glob
import html
import io
import json
import os
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile
import urllib.parse
import zipfile

from prod_ai import IMAGE

THAI = re.compile(r"[฀-๿]")
FONT_STACK = "Kanit, 'Noto Sans Thai', 'Sukhumvit Set', Tahoma, sans-serif"
MODEL_VIEWER = (
    "https://cdn.jsdelivr.net/npm/@google/model-viewer@3.5.0/dist/model-viewer.min.js"
)


def fail(msg):
    sys.exit(msg)


def hexc(c):
    return "#{:02x}{:02x}{:02x}".format(*c[:3])


def rgb(h):
    if not re.fullmatch(r"#[0-9A-Fa-f]{6}", h.strip()):
        fail(f"a colour must look like #RRGGBB: {h}")
    h = h.strip()
    return tuple(int(h[i : i + 2], 16) for i in (1, 3, 5))


def pictures(src):
    src = pathlib.Path(src)
    if src.is_file():
        return [src] if src.suffix.lower() in IMAGE else []
    return sorted(
        p
        for p in src.iterdir()
        if p.suffix.lower() in IMAGE and not p.name.startswith((".", "_"))
    )


# ---------- headless browser ----------


def chrome():
    found = sorted(
        glob.glob(
            str(
                pathlib.Path.home()
                / ".cache/ms-playwright/chromium-*/chrome-linux*/chrome"
            )
        )
    )
    return (
        found[-1]
        if found
        else shutil.which("chromium") or shutil.which("google-chrome")
    )


def shoot(url, dest, w, h, wait_ms=1500, crop_bg=None, exact=False):
    """A picture of a page at w x h CSS pixels; crop_bg trims the empty space under the page;
    exact cuts the picture to w x h (small sizes are shot in a larger window: Chrome has a
    smallest window)."""
    win_w, win_h = (max(w, 800), max(h, 600)) if exact else (w, h)
    exe = chrome()
    if not exe:
        return False
    with tempfile.TemporaryDirectory() as tmp:
        cmd = [exe, "--headless=new", "--no-sandbox", "--disable-gpu", "--hide-scrollbars", f"--user-data-dir={tmp}",
               "--force-device-scale-factor=1", f"--window-size={win_w},{win_h}", f"--virtual-time-budget={wait_ms}",
               f"--screenshot={dest}", url]  # fmt: skip
        r = subprocess.run(
            cmd, check=False, capture_output=True, text=True, timeout=120
        )
    if r.returncode or not pathlib.Path(dest).is_file():
        return False
    if exact:
        from PIL import Image

        with Image.open(dest) as im:
            im.convert("RGB").crop((0, 0, w, h)).save(dest)
    if crop_bg is not None:
        from PIL import Image, ImageChops

        with Image.open(dest) as im:
            im = im.convert("RGB")
        box = ImageChops.difference(im, Image.new("RGB", im.size, crop_bg)).getbbox()
        if box:
            im.crop((0, 0, im.width, min(im.height, box[3] + 24))).save(dest)
            if box[3] >= im.height - 2:
                return "cut"  # the page goes on past the window
    return True


# ---------- tokens ----------


def ladder(c, sat=None):
    """Steps 50-900 of one hue, from near white to near black."""
    h, _l, s = colorsys.rgb_to_hls(*(v / 255 for v in c))
    s = sat if sat is not None else min(0.9, max(0.35, s))
    out = {}
    for step, light in zip((50, 100, 200, 300, 400, 500, 600, 700, 800, 900),
                           (0.97, 0.93, 0.86, 0.76, 0.64, 0.52, 0.44, 0.36, 0.27, 0.18)):  # fmt: skip
        r, g, b = colorsys.hls_to_rgb(h, light, s)
        out[step] = (round(r * 255), round(g * 255), round(b * 255))
    return out


def read_overrides(path):
    out = {}
    if path.is_file():
        for n, raw in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            s = raw.strip()
            if not s or s.startswith("#"):
                continue
            m = re.match(
                r"^(primary|secondary|font|heading|radius|base)\s*:\s*(.+)$",
                s,
                re.IGNORECASE,
            )
            if not m:
                fail(
                    f"{path.name} line {n}: primary:, secondary:, font:, heading:, radius: or base:"
                )
            out[m.group(1).lower()] = m.group(2).strip()
    return out


def build_tokens(accent, over, font_name):
    import prod_design as pd

    primary = rgb(over["primary"]) if "primary" in over else accent
    secondary = (
        rgb(over["secondary"]) if "secondary" in over else pd.related(primary)[1]
    )
    base = float(over.get("base", 16))
    radius = float(over.get("radius", 8))
    if not 12 <= base <= 22 or not 0 <= radius <= 40:
        fail("base: 12 to 22 px; radius: 0 to 40 px")
    h = colorsys.rgb_to_hls(*(v / 255 for v in primary))[0]
    r, g, b = colorsys.hls_to_rgb(h, 0.5, 0.06)
    neutral = ladder((round(r * 255), round(g * 255), round(b * 255)), sat=0.06)
    semantic = {}
    for name, hue in (("success", 145), ("warning", 36), ("danger", 2), ("info", 205)):
        r, g, b = colorsys.hls_to_rgb(hue / 360, 0.42, 0.68)
        semantic[name] = (round(r * 255), round(g * 255), round(b * 255))
    p_scale, s_scale = ladder(primary), ladder(secondary)
    p_scale[500] = primary  # the brand colour itself, exactly
    if "secondary" in over:
        s_scale[500] = secondary  # a given secondary too
    dark_primary = next(
        (
            p_scale[k]
            for k in (300, 400, 200, 100)
            if pd.contrast(p_scale[k], neutral[900]) >= 4.5
        ),
        p_scale[200],
    )
    heading = over.get("heading") or font_name or "Kanit"
    body = over.get("font") or font_name or "Noto Sans Thai"
    sizes = {name: round(base * 1.25**k, 1) for name, k in
             (("xs", -2), ("sm", -1), ("base", 0), ("lg", 1), ("xl", 2), ("2xl", 3), ("3xl", 4), ("4xl", 5), ("5xl", 6))}  # fmt: skip
    return {
        "primary": p_scale, "secondary": s_scale, "neutral": neutral, "semantic": semantic,
        "on_primary": pd.ink_on(primary), "dark_primary": dark_primary,
        "font": {"heading": heading, "body": body}, "size": sizes,
        "space": {str(k): v for k, v in zip((0, 1, 2, 3, 4, 5, 6, 8, 10, 12, 16), (0, 4, 8, 12, 16, 20, 24, 32, 40, 48, 64))},
        "radius": {"sm": round(radius / 2), "md": round(radius), "lg": round(radius * 2), "full": 9999},
        "shadow": {"sm": "0 1px 2px rgba(0,0,0,.08)", "md": "0 4px 12px rgba(0,0,0,.10)", "lg": "0 12px 32px rgba(0,0,0,.14)"},
    }  # fmt: skip


def tokens_json(t):
    """Design tokens in the DTCG 2025.10 format: colours and sizes as objects, not CSS text."""
    col = lambda c: {
        "$type": "color",
        "$value": {
            "colorSpace": "srgb",
            "components": [round(v / 255, 4) for v in c],
            "hex": hexc(c),
        },
    }  # noqa: E731
    dim = lambda v: {"$type": "dimension", "$value": {"value": v, "unit": "px"}}  # noqa: E731
    shadows = {"sm": (1, 2, 0.08), "md": (4, 12, 0.10), "lg": (12, 32, 0.14)}
    return {
        "color": {
            "primary": {str(k): col(v) for k, v in t["primary"].items()},
            "secondary": {str(k): col(v) for k, v in t["secondary"].items()},
            "neutral": {str(k): col(v) for k, v in t["neutral"].items()},
            **{k: col(v) for k, v in t["semantic"].items()},
            "on-primary": col(t["on_primary"]),
        },
        "font": {k: {"$type": "fontFamily", "$value": [v, *FONT_STACK.replace("'", "").split(", ")]} for k, v in t["font"].items()},
        "size": {k: dim(v) for k, v in t["size"].items()},
        "space": {k: dim(v) for k, v in t["space"].items()},
        "radius": {k: dim(v) for k, v in t["radius"].items()},
        "shadow": {k: {"$type": "shadow", "$value": {
            "color": {"colorSpace": "srgb", "components": [0, 0, 0], "alpha": a, "hex": "#000000"},
            "offsetX": {"value": 0, "unit": "px"}, "offsetY": {"value": y, "unit": "px"},
            "blur": {"value": b, "unit": "px"}, "spread": {"value": 0, "unit": "px"}}} for k, (y, b, a) in shadows.items()},
    }  # fmt: skip


def tokens_css(t):
    lines = [":root {"]
    for group in ("primary", "secondary", "neutral"):
        lines += [f"  --color-{group}-{k}: {hexc(v)};" for k, v in t[group].items()]
    lines += [f"  --color-{k}: {hexc(v)};" for k, v in t["semantic"].items()]
    lines += [f"  --color-on-primary: {hexc(t['on_primary'])};",
              f"  --font-heading: '{t['font']['heading']}', {FONT_STACK};",
              f"  --font-body: '{t['font']['body']}', {FONT_STACK};"]  # fmt: skip
    lines += [f"  --text-{k}: {v / 16:g}rem;" for k, v in t["size"].items()]
    lines += [f"  --space-{k}: {v / 16:g}rem;" for k, v in t["space"].items()]
    lines += [f"  --radius-{k}: {v}px;" for k, v in t["radius"].items()]
    lines += [f"  --shadow-{k}: {v};" for k, v in t["shadow"].items()]
    n = t["neutral"]
    light = {
        "bg": n[50],
        "surface": (255, 255, 255),
        "text": n[900],
        "muted": n[600],
        "border": n[200],
        "accent": t["primary"][500],
    }
    dark = {
        "bg": n[900],
        "surface": n[800],
        "text": n[50],
        "muted": n[300],
        "border": n[700],
        "accent": t["dark_primary"],
    }
    lines += [f"  --{k}: {hexc(v)};" for k, v in light.items()] + ["}", ""]
    block = [f"  --{k}: {hexc(v)};" for k, v in dark.items()]
    lines += [
        "@media (prefers-color-scheme: dark) {",
        '  :root:not([data-theme="light"]) {',
    ]
    lines += (
        ["  " + x for x in block]
        + ["  }", "}", ':root[data-theme="dark"] {']
        + block
        + ["}", ""]
    )
    return "\n".join(lines)


def tailwind(t):
    conf = {
        "theme": {"extend": {
            "colors": {g: {str(k): hexc(v) for k, v in t[g].items()} for g in ("primary", "secondary", "neutral")}
            | {k: hexc(v) for k, v in t["semantic"].items()},
            "fontFamily": {"heading": [t["font"]["heading"], *FONT_STACK.split(", ")], "body": [t["font"]["body"], *FONT_STACK.split(", ")]},
            "fontSize": {k: f"{v / 16:g}rem" for k, v in t["size"].items()},
            "borderRadius": {k: f"{v}px" for k, v in t["radius"].items()},
            "boxShadow": t["shadow"],
        }}
    }  # fmt: skip
    return (
        "/** Tailwind preset from prod ai tokens: presets: [require('./tailwind.tokens.js')] */\nmodule.exports = "
        + json.dumps(conf, indent=2, ensure_ascii=False)
        + ";\n"
    )


def styleguide(t, name):
    import prod_design as pd

    def swatch(c):
        ink = pd.ink_on(c)
        ratio = pd.contrast(c, ink)
        grade = (
            "AAA"
            if ratio >= 7
            else "AA"
            if ratio >= 4.5
            else "AA large"
            if ratio >= 3
            else "fail"
        )
        return f'<div class="sw" style="background:{hexc(c)};color:{hexc(ink)}"><b>{hexc(c)}</b><span>{ratio:.1f}:1 {grade}</span></div>'

    rows = "".join(f'<h3>{g}</h3><div class="row">' + "".join(
        f'<div><small>{k}</small>{swatch(v)}</div>' for k, v in t[g].items()) + "</div>" for g in ("primary", "secondary", "neutral"))  # fmt: skip
    sem = (
        '<div class="row">'
        + "".join(
            f"<div><small>{k}</small>{swatch(v)}</div>"
            for k, v in t["semantic"].items()
        )
        + "</div>"
    )
    sample = "สวัสดี Hello" if True else ""
    types = "".join(
        f'<p style="font-size:var(--text-{k});margin:.2em 0"><small>{k} · {v}px</small> {sample}</p>'
        for k, v in reversed(list(t["size"].items()))
    )
    return f"""<!doctype html><html lang="th"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>{html.escape(name)} tokens</title><link rel="stylesheet" href="tokens.css"><style>
* {{ box-sizing: border-box; }} body {{ margin: 0; background: var(--bg); color: var(--text); font-family: var(--font-body); }}
main {{ max-width: 1100px; margin: 0 auto; padding: 32px 16px 64px; }} h1, h2, h3 {{ font-family: var(--font-heading); }}
h1 {{ color: var(--accent); }} small {{ color: var(--muted); display: block; font-size: 12px; }}
.row {{ display: grid; grid-template-columns: repeat(auto-fill, minmax(96px, 1fr)); gap: 8px; }}
.sw {{ border-radius: var(--radius-md); padding: 10px; min-height: 72px; display: flex; flex-direction: column; justify-content: space-between; font-size: 12px; }}
.btn {{ font: inherit; border: 0; border-radius: var(--radius-md); padding: 12px 20px; cursor: pointer; }}
.btn.primary {{ background: var(--color-primary-500); color: var(--color-on-primary); }}
.btn.ghost {{ background: transparent; color: var(--accent); border: 1px solid var(--border); }}
.card {{ background: var(--surface); border: 1px solid var(--border); border-radius: var(--radius-lg); padding: 20px; box-shadow: var(--shadow-md); max-width: 360px; }}
input {{ font: inherit; width: 100%; padding: 12px; border-radius: var(--radius-md); border: 1px solid var(--border); background: var(--surface); color: var(--text); }}
</style></head><body><main><h1>{html.escape(name)}: design tokens</h1>
<p>Heading: {html.escape(t["font"]["heading"])} · Body: {html.escape(t["font"]["body"])}. Contrast is the colour against the text colour used on it (WCAG).</p>
<h2>Colour</h2>{rows}<h3>semantic</h3>{sem}<h2>Type</h2>{types}
<h2>Components</h2><p><button class="btn primary">ซื้อเลย</button> <button class="btn ghost">ดูเพิ่ม</button></p>
<div class="card"><h3 style="margin-top:0">การ์ด</h3><p>ข้อความในการ์ด ใช้สีพื้นผิว เส้นขอบ และเงาจาก tokens</p><input placeholder="อีเมล"></div>
</main></body></html>
"""


def tokens(src, out):
    """Design tokens from the brand kit (or ACCENT); tokens.txt may set primary:, secondary:,
    font:, heading:, radius:, base:. Output: tokens.json (W3C design tokens), tokens.css
    (variables, light and dark), tailwind.tokens.js, styleguide.html (+ styleguide.png)."""
    import prod_design as pd
    import prod_layout as pl

    src, out = pathlib.Path(src), pathlib.Path(out)
    root = src if src.is_dir() else src.parent
    name, accent, _logo, _font = pd.brand_kit(root)
    font = pl.brand()[4]
    over = read_overrides(root / "tokens.txt")
    t = build_tokens(
        accent, over, pathlib.Path(font).stem.split("-")[0] if font else ""
    )
    (out / "tokens.json").write_text(
        json.dumps(tokens_json(t), indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    (out / "tokens.css").write_text(tokens_css(t), encoding="utf-8")
    (out / "tailwind.tokens.js").write_text(tailwind(t), encoding="utf-8")
    (out / "styleguide.html").write_text(styleguide(t, name), encoding="utf-8")
    shot = shoot(
        (out / "styleguide.html").resolve().as_uri(),
        out / "styleguide.png",
        1280,
        3000,
        crop_bg=t["neutral"][50],
    )
    low = [
        f"{g} {k}"
        for g in ("primary", "secondary")
        for k, v in t[g].items()
        if 400 <= k <= 700 and pd.contrast(v, pd.ink_on(v)) < 4.5
    ]
    note = (
        f"; text on {', '.join(low)} is under 4.5:1 (use it for large text or shapes)"
        if low
        else ""
    )
    print(
        f"tokens: primary {hexc(t['primary'][500])}, {len(t['size'])} type sizes{note}"
        + ("" if shot else " (no browser: no styleguide.png)"),
        flush=True,
    )


# ---------- wireframe ----------

LINKED = (
    "nav",
    "hero",
    "cards",
    "list",
    "form",
    "button",
    "tabs",
)  # where 'label -> Screen' is a link
COMPONENTS = (
    "nav",
    "hero",
    "title",
    "text",
    "image",
    "cards",
    "list",
    "form",
    "button",
    "tabs",
    "search",
    "footer",
    "table",
    "note",
)


def link_of(s):
    """('label', 'Screen' or None) from 'label -> Screen'."""
    if "->" in s:
        a, b = s.split("->", 1)
        return a.strip(), b.strip()
    return s.strip(), None


def parse_wireframe(text):
    """[(screen, [(kind, [args])])] from '# Screen' headings and 'kind: a | b' lines."""
    screens = []
    for n, raw in enumerate(text.replace("\r\n", "\n").split("\n"), 1):
        s = raw.strip()
        if not s or s.startswith("//"):
            continue
        if s.startswith("#"):
            screens.append((s.lstrip("#").strip(), []))
            continue
        m = re.match(r"^(\w+)\s*:?\s*(.*)$", s)
        if not m or m.group(1).lower() not in COMPONENTS:
            fail(
                f"wireframe.txt line {n}: start with one of {', '.join(COMPONENTS)} ({s})"
            )
        if not screens:
            fail(f"wireframe.txt line {n}: put a # Screen name first")
        args = [a.strip() for a in m.group(2).split("|")] if m.group(2).strip() else []
        screens[-1][1].append((m.group(1).lower(), args))
    if not screens:
        fail("wireframe.txt has no # screens")
    names = [s for s, _c in screens]
    ids = [slug(x) for x in names]
    clash = sorted({x for x, i in zip(names, ids) if ids.count(i) > 1})
    if clash and not {x for x in names if names.count(x) > 1}:
        fail(f"screen names too alike (they make the same link): {', '.join(clash)}")
    dupes = {x for x in names if names.count(x) > 1}
    if dupes:
        fail(f"two screens share a name: {', '.join(sorted(dupes))}")
    bad = sorted(
        {
            link_of(a)[1]
            for _s, comps in screens
            for k, args in comps
            for a in args
            if k in LINKED and link_of(a)[1] and link_of(a)[1] not in names
        }
    )
    if bad:
        fail(f"links to screens that do not exist: {', '.join(bad)}")
    return screens


def slug(s):
    return re.sub(r"[^\w฀-๿]+", "-", s).strip("-").lower() or "screen"


def a(label, target, cls=""):
    label = html.escape(label)
    if target:
        return f'<a class="{cls} go" href="#{slug(target)}">{label}</a>'
    return f'<span class="{cls}">{label}</span>'


def component(kind, args):
    first = args[0] if args else ""
    if kind == "nav":
        items = "".join(a(*link_of(x), "navlink") for x in args)
        return f'<header class="nav"><span class="logo">LOGO</span><nav>{items}</nav><span class="burger">☰</span></header>'
    if kind == "hero":
        title, sub = (args + ["Headline", ""])[:2]
        btn = a(*link_of(args[2]), "btn primary") if len(args) > 2 else ""
        return f'<section class="hero"><div class="ph img"></div><div><h1>{html.escape(title)}</h1><p>{html.escape(sub)}</p>{btn}</div></section>'
    if kind == "title":
        return f"<h2>{html.escape(first or 'Section title')}</h2>"
    if kind == "text":
        return (
            f"<p>{html.escape(first)}</p>"
            if first
            else '<div class="lines"><i></i><i></i><i class="short"></i></div>'
        )
    if kind == "image":
        ratio = (
            args[1] if len(args) > 1 and re.fullmatch(r"\d+:\d+", args[1]) else "16:9"
        )
        w, h = ratio.split(":")
        return f'<div class="ph img" style="aspect-ratio:{w}/{h}"><span>{html.escape(first or "image")}</span></div>'
    if kind == "cards":
        n = int(first) if first.isdigit() else 3
        label, target = link_of(args[1]) if len(args) > 1 else ("Card", None)
        cards = "".join(f'<div class="card"><div class="ph img" style="aspect-ratio:4/3"></div><b>{html.escape(label)} {i + 1}</b>'
                        f'<div class="lines"><i></i><i class="short"></i></div>{a("→", target, "more") if target else ""}</div>' for i in range(min(n, 12)))  # fmt: skip
        return f'<div class="cards">{cards}</div>'
    if kind == "list":
        n = int(first) if first.isdigit() else 4
        label, target = link_of(args[1]) if len(args) > 1 else ("Item", None)
        rows = "".join(
            f'<li><span class="dot"></span>{a(f"{label} {i + 1}", target)}<span class="chev">›</span></li>'
            for i in range(min(n, 20))
        )
        return f'<ul class="list">{rows}</ul>'
    if kind == "form":
        fields = [f.strip() for f in first.split(",") if f.strip()] or ["Name", "Email"]
        btn = (
            a(*link_of(args[1]), "btn primary")
            if len(args) > 1
            else a("Send", None, "btn primary")
        )
        inputs = "".join(
            f"<label>{html.escape(f)}<span class='input'></span></label>"
            for f in fields
        )
        return f'<form class="form">{inputs}{btn}</form>'
    if kind == "button":
        return (
            "<p>"
            + " ".join(
                a(*link_of(x), "btn primary" if i == 0 else "btn")
                for i, x in enumerate(args or ["Button"])
            )
            + "</p>"
        )
    if kind == "tabs":
        return (
            '<div class="tabs">'
            + "".join(
                a(*link_of(x), "tab on" if i == 0 else "tab")
                for i, x in enumerate(args)
            )
            + "</div>"
        )
    if kind == "search":
        return (
            f'<div class="search">⌕ <span>{html.escape(first or "Search")}</span></div>'
        )
    if kind == "table":
        cols = [c.strip() for c in first.split(",") if c.strip()] or [
            "Name",
            "Status",
            "Date",
        ]
        n = int(args[1]) if len(args) > 1 and args[1].isdigit() else 5
        head = "".join(f"<th>{html.escape(c)}</th>" for c in cols)
        body = "".join(
            "<tr>" + "<td><i></i></td>" * len(cols) + "</tr>" for _ in range(min(n, 30))
        )
        return f'<div class="tablewrap"><table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table></div>'
    if kind == "footer":
        return f'<footer class="foot">{html.escape(first or "© Company")}</footer>'
    if kind == "note":
        return f'<aside class="note">{html.escape(first)}</aside>'
    return ""


WIRE_CSS = """* { box-sizing: border-box; } html, body { margin: 0; }
body { background: #eceef1; color: #2b2f36; font-family: FONTS; }
.screen { display: none; max-width: 1200px; margin: 0 auto; background: #fff; min-height: 100vh; padding-bottom: 32px; }
.shot .screen { min-height: 0; }
.screen:target, .screen.first:not(.hidden) { display: block; }
.bar { position: sticky; top: 0; z-index: 9; background: #2b2f36; color: #fff; font-size: 13px; padding: 6px 12px; display: flex; gap: 12px; overflow-x: auto; }
.bar a { color: #cfd3da; text-decoration: none; white-space: nowrap; } .shot .bar { display: none; }
.nav { display: flex; align-items: center; gap: 16px; padding: 14px 20px; border-bottom: 1px solid #dde0e5; }
.logo { font-weight: 700; letter-spacing: .1em; border: 2px solid #9aa0aa; padding: 2px 8px; }
.nav nav { display: flex; gap: 16px; margin-left: auto; } .burger { display: none; margin-left: auto; font-size: 22px; }
.navlink { color: #2b2f36; }
section, h2, p, .cards, .list, .form, .tabs, .search, .tablewrap, .lines, .ph, .note { margin-left: 20px; margin-right: 20px; }
.hero { display: grid; grid-template-columns: 1fr 1fr; gap: 24px; align-items: center; padding: 28px 0; }
.hero h1 { font-size: clamp(26px, 4vw, 40px); margin: 0 0 8px; } .hero .ph { margin: 0; aspect-ratio: 4/3; }
.ph { background-color: #d9dce1; background-image: linear-gradient(to top right, transparent calc(50% - 1px), #b9bec6 50%, transparent calc(50% + 1px)),
      linear-gradient(to top left, transparent calc(50% - 1px), #b9bec6 50%, transparent calc(50% + 1px)); border-radius: 8px; min-height: 60px;
      display: grid; place-items: center; color: #6b717c; font-size: 13px; margin-top: 12px; margin-bottom: 12px; }
.ph span { background: #d9dce1; padding: 2px 8px; border-radius: 4px; }
.lines i, td i { display: block; height: 10px; background: #dde0e5; border-radius: 5px; margin: 10px 0; }
.lines .short { width: 60%; }
.cards { display: grid; grid-template-columns: repeat(auto-fill, minmax(200px, 1fr)); gap: 16px; margin-top: 16px; }
.card { border: 1px solid #dde0e5; border-radius: 10px; padding: 12px; position: relative; } .card .ph { margin: 0 0 8px; }
.more { position: absolute; right: 12px; bottom: 10px; }
.list { list-style: none; padding: 0; } .list li { display: flex; align-items: center; gap: 12px; padding: 12px 0; border-bottom: 1px solid #e6e8ec; }
.dot { width: 36px; height: 36px; border-radius: 50%; background: #d9dce1; flex: none; } .chev { margin-left: auto; color: #9aa0aa; }
.form { display: grid; gap: 12px; max-width: 520px; } .form label { display: grid; gap: 4px; font-size: 14px; }
.input { height: 42px; border: 1px solid #c6cad1; border-radius: 8px; background: #fff; }
.btn { display: inline-block; padding: 10px 18px; border-radius: 8px; border: 1px solid #9aa0aa; color: #2b2f36; text-decoration: none; }
.btn.primary { background: #2b2f36; color: #fff; border-color: #2b2f36; }
.tabs { display: flex; gap: 4px; border-bottom: 1px solid #dde0e5; margin-top: 16px; } .tab { padding: 10px 14px; color: #6b717c; text-decoration: none; }
.tab.on { color: #2b2f36; border-bottom: 2px solid #2b2f36; }
.search { border: 1px solid #c6cad1; border-radius: 22px; padding: 10px 16px; color: #8a909a; margin-top: 16px; }
.tablewrap { overflow-x: auto; } table { width: 100%; border-collapse: collapse; font-size: 14px; } th, td { text-align: left; padding: 8px; border-bottom: 1px solid #e6e8ec; }
.foot { margin-top: 32px; padding: 20px; border-top: 1px solid #dde0e5; color: #6b717c; font-size: 14px; }
.note { background: #fff4b8; border-left: 4px solid #e2b600; padding: 8px 12px; font-size: 13px; margin-top: 12px; }
a.go { outline: 2px dashed transparent; } body:not(.shot) a.go:hover { outline-color: #3b82f6; }
@media (max-width: 640px) { .nav { flex-wrap: wrap; } .nav nav { margin-left: 0; width: 100%; overflow-x: auto; white-space: nowrap; }
  .hero { grid-template-columns: 1fr; } }
"""


def prototype_page(title, screens, shot=None):
    links = "".join(f'<a href="#{slug(s)}">{html.escape(s)}</a>' for s, _c in screens)
    secs = ""
    for i, (s, comps) in enumerate(screens):
        body = "".join(component(k, args) for k, args in comps)
        first = " first" if i == 0 else ""
        secs += f'<div class="screen{first}" id="{slug(s)}">{body}</div>'
    script = ("<script>function f(){document.querySelectorAll('.screen.first').forEach(e=>e.classList.toggle('hidden',"
              "!!location.hash&&location.hash!=='#'+e.id));}addEventListener('hashchange',f);f();</script>")  # fmt: skip
    cls = ' class="shot"' if shot else ""
    return (f'<!doctype html><html lang="th"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">'
            f"<title>{html.escape(title)}</title><style>{WIRE_CSS.replace('FONTS', FONT_STACK)}</style></head><body{cls}>"
            f'<div class="bar"><b>{html.escape(title)}</b>{links}</div>{secs}{script}</body></html>\n')  # fmt: skip


def wireframe(src, out):
    """Wireframes from wireframe.txt: '# Screen' then one component a line:
      nav: Home -> Home | Shop -> Shop      hero: title | subtitle | Buy -> Cart
      title: text   text: (empty = grey lines)   image: label | 16:9   cards: 3 | Product -> Detail
      list: 5 | Order -> Order   form: Name, Email | Send -> Thanks   button: OK -> Home | Cancel
      tabs: A | B   search: placeholder   table: Name, Status | 8   footer: text   note: a remark
    'label -> Screen' makes it a link. Output: prototype.html (click through the screens),
    <screen>_phone.png and <screen>_desktop.png, flow.txt (links, screens nothing leads to)."""
    src, out = pathlib.Path(src), pathlib.Path(out)
    root = src if src.is_dir() else src.parent
    f = src if src.is_file() else root / "wireframe.txt"
    if not f.is_file():
        fail("push wireframe.txt (prod howto wireframe)")
    screens = parse_wireframe(f.read_text(encoding="utf-8"))
    title = os.environ.get("TITLE", "").strip() or "Prototype"
    (out / "prototype.html").write_text(
        prototype_page(title, screens), encoding="utf-8"
    )
    shots, cut = 0, []
    with tempfile.TemporaryDirectory() as tmp:
        page = pathlib.Path(tmp) / "p.html"
        page.write_text(prototype_page(title, screens, shot=True), encoding="utf-8")
        for s, _c in screens:
            for tag, w in (("phone", 390), ("desktop", 1440)):
                got = shoot(
                    page.as_uri() + "#" + slug(s),
                    out / f"{slug(s)}_{tag}.png",
                    w,
                    9000,  # cut to the page's own length after
                    800,
                    crop_bg=(236, 238, 241),
                )
                shots += bool(got)
                if got == "cut":
                    cut.append(f"{s} ({tag})")
    targets = {}
    for s, comps in screens:
        targets[s] = sorted(
            {
                link_of(x)[1]
                for k, args in comps
                for x in args
                if k in LINKED and link_of(x)[1]
            }
        )
    reached = {t for ts in targets.values() for t in ts} | {screens[0][0]}
    lonely = [s for s, _c in screens if s not in reached]
    rows = [f"{s} -> {', '.join(ts) or '(no links)'}" for s, ts in targets.items()]
    if lonely:
        rows.append(f"nothing leads to: {', '.join(lonely)}")
    if cut:
        rows.append(
            f"pictures cut at 9000 px (the screen is longer; prototype.html shows it all): {', '.join(cut)}"
        )
    (out / "flow.txt").write_text("\n".join(rows) + "\n", encoding="utf-8")
    print(
        f"{f.name}: {len(screens)} screens -> prototype.html, {shots} pictures"
        + (f"; nothing leads to {', '.join(lonely)}" if lonely else "")
        + (f"; pictures cut at 9000 px: {', '.join(cut)}" if cut else ""),
        flush=True,
    )


# ---------- prototype from pictures ----------


def parse_flow(text, names):
    """{picture: [(x0, y0, x1, y1 in %, target)]} from 'home.png 10,80,90,92 -> cart.png'."""
    out = {}
    for n, raw in enumerate(text.splitlines(), 1):
        s = raw.strip()
        if not s or s.startswith("#"):
            continue
        m = re.match(
            r"^(.+?)\s+([\d.]+)\s*,\s*([\d.]+)\s*,\s*([\d.]+)\s*,\s*([\d.]+)\s*->\s*(.+?)$",
            s,
        )
        if not m:
            fail(
                f"flow.txt line {n}: picture.png x0,y0,x1,y1 -> other.png (the box in % of the picture)"
            )
        pic, target = m.group(1), m.group(6)
        box = [float(m.group(k)) for k in range(2, 6)]
        for p in (pic, target):
            if p not in names:
                fail(f"flow.txt line {n}: no pushed picture {p}")
        if not (0 <= box[0] < box[2] <= 100 and 0 <= box[1] < box[3] <= 100):
            fail(
                f"flow.txt line {n}: the box must be x0,y0,x1,y1 with 0 <= x0 < x1 <= 100 (and the same for y)"
            )
        out.setdefault(pic, []).append((*box, target))
    return out


def prototype(src, out):
    """A clickable prototype from finished screen pictures (in name order; the first is the
    start) and flow.txt: 'home.png 10,80,90,92 -> cart.png' makes that box (in % of the
    picture) open cart.png. Output: prototype/ (index.html and the pictures), prototype.zip."""
    from PIL import Image

    src, out = pathlib.Path(src), pathlib.Path(out)
    root = src if src.is_dir() else src.parent
    pics = pictures(root)
    if not pics:
        fail("push the screen pictures and flow.txt")
    names = [p.name for p in pics]
    flow = (
        parse_flow((root / "flow.txt").read_text(encoding="utf-8"), names)
        if (root / "flow.txt").is_file()
        else {}
    )
    if not flow:
        fail("push flow.txt: picture.png x0,y0,x1,y1 -> other.png, one link a line")
    dest = out / "prototype"
    dest.mkdir(exist_ok=True)
    from prod_photo import out_stems

    stems = dict(zip(pics, out_stems(pics)))
    ids = {
        p.name: k for k, p in enumerate(pics)
    }  # s0, s1 ...: no two pictures share an id
    secs = ""
    for i, p in enumerate(pics):
        with Image.open(p) as im:
            im = im.convert("RGB")
            if im.width > 1600:
                im = im.resize(
                    (1600, round(im.height * 1600 / im.width)), Image.LANCZOS
                )
            im.save(dest / f"{stems[p]}.jpg", quality=88)
        spots = "".join(f'<a class="hot" href="#s{ids[t]}" style="left:{x0}%;top:{y0}%;width:{x1 - x0}%;height:{y1 - y0}%"></a>'
                        for x0, y0, x1, y1, t in flow.get(p.name, []))  # fmt: skip
        secs += (f'<section class="scr{" first" if i == 0 else ""}" id="s{i}"><div class="wrap">'
                 f'<img src="{html.escape(urllib.parse.quote(stems[p]))}.jpg" alt="{html.escape(p.stem)}">{spots}</div></section>')  # fmt: skip
    page = f"""<!doctype html><html lang="th"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Prototype</title><style>* {{ box-sizing: border-box; }} body {{ margin: 0; background: #1d1f24; font-family: {FONT_STACK}; }}
.scr {{ display: none; padding: 16px; }} .scr:target, .scr.first:not(.hidden) {{ display: block; }}
.wrap {{ position: relative; max-width: 480px; margin: 0 auto; }} .wrap img {{ width: 100%; display: block; border-radius: 12px; }}
.hot {{ position: absolute; border-radius: 6px; }} body.show .hot {{ background: rgba(59,130,246,.25); outline: 2px solid #3b82f6; }}
.tip {{ color: #9aa0aa; text-align: center; font-size: 13px; margin: 8px; }}</style></head><body>
<p class="tip">แตะพื้นที่ว่างเพื่อดูจุดที่กดได้ · tap anywhere to show the links</p>{secs}
<script>function f(){{document.querySelectorAll('.scr.first').forEach(e=>e.classList.toggle('hidden',!!location.hash&&location.hash!=='#'+e.id));}}
addEventListener('hashchange',f);f();addEventListener('click',e=>{{if(!e.target.closest('.hot')){{document.body.classList.add('show');setTimeout(()=>document.body.classList.remove('show'),900);}}}});</script>
</body></html>
"""
    (dest / "index.html").write_text(page, encoding="utf-8")
    with zipfile.ZipFile(out / "prototype.zip", "w", zipfile.ZIP_DEFLATED) as z:
        for f in sorted(dest.iterdir()):
            z.write(f, f"prototype/{f.name}")
    links = sum(len(v) for v in flow.values())
    lonely = [
        n for n in names[1:] if n not in {t for v in flow.values() for *_b, t in v}
    ]
    print(
        f"{len(pics)} screens, {links} links -> prototype/index.html, prototype.zip"
        + (f"; nothing leads to {', '.join(lonely)}" if lonely else ""),
        flush=True,
    )


# ---------- HTML5 banner ads ----------

AD_SIZES = (
    "300x250",
    "336x280",
    "728x90",
    "970x250",
    "160x600",
    "300x600",
    "320x50",
    "320x100",
    "468x60",
)


def ad_html(w, h, title, price, cta, url, accent, has_logo, product):
    import prod_design as pd

    ink = hexc(pd.ink_on(accent))
    wide, tall = w / h >= 2.5, h / w >= 1.6
    layout = "wide" if wide else "tall" if tall else "box"
    price_html = f'<div class="price">{html.escape(price)}</div>' if price else ""
    logo = '<img class="logo" src="logo.png" alt="">' if has_logo else ""
    return f"""<!doctype html><html><head><meta charset="utf-8"><meta name="ad.size" content="width={w},height={h}">
<script>var clickTag = {json.dumps(url)};</script><style>
* {{ box-sizing: border-box; margin: 0; }} html, body {{ width: {w}px; height: {h}px; overflow: hidden; }}
#ad {{ position: relative; width: {w}px; height: {h}px; overflow: hidden; cursor: pointer; background: #fff; border: 1px solid #d6d9de;
       font-family: {FONT_STACK}; color: #1d1f24; display: flex; }}
.wide {{ flex-direction: row; align-items: center; gap: 2%; padding: 0 2%; }} .wide .text {{ flex: 1; }}
.tall {{ flex-direction: column; align-items: center; justify-content: space-evenly; text-align: center; padding: 6% 6% 8%; }}
.box {{ flex-direction: column; align-items: center; justify-content: space-evenly; text-align: center; padding: 5% 6% 6%; }}
.product {{ object-fit: contain; max-width: 100%; max-height: 100%; min-height: 0; animation: in .8s ease-out both; }}
.wide .product {{ height: {h * 0.86:.0f}px; }} .box .product {{ height: {h * 0.42:.0f}px; }} .tall .product {{ height: {h * 0.4:.0f}px; }}
.logo {{ max-height: {max(14, min(h * 0.12, 40)):.0f}px; max-width: {w * (0.18 if wide else 0.45):.0f}px; animation: in .6s ease-out both; }}
.box .logo {{ position: absolute; top: 6px; left: 8px; }}
.text {{ animation: in .7s .5s ease-out both; min-width: 0; max-width: 100%; }} .cta {{ flex: none; }} .title {{ font-weight: 700; line-height: 1.15; }}
.price {{ color: {hexc(accent)}; font-weight: 700; margin-top: 2px; }}
.cta {{ background: {hexc(accent)}; color: {ink}; font-weight: 700; border-radius: 999px; padding: .45em 1.1em; white-space: nowrap;
        animation: in .6s 1s ease-out both, pulse 1.2s 2s ease-in-out 3; }}
@keyframes in {{ from {{ opacity: 0; transform: translateY(8px); }} to {{ opacity: 1; transform: none; }} }}
@keyframes pulse {{ 50% {{ transform: scale(1.07); }} }}
</style></head><body><div id="ad" class="{layout}" onclick="window.open(window.clickTag, '_blank')">
{logo if layout != "box" else ""}{'<img class="product" src="' + product + '" alt="">' if layout != "wide" else ""}
<div class="text"><div class="title">{html.escape(title)}</div>{price_html}</div>
{'<img class="product" src="' + product + '" alt="">' if layout == "wide" else ""}<div class="cta">{html.escape(cta)}</div>{logo if layout == "box" else ""}
</div><script>
(function () {{ // the words shrink until they fit their space
  var t = document.querySelector('.title'), box = document.querySelector('.text'), s = {max(11, min(h * 0.16, w * 0.09, 34)):.0f};
  var p = document.querySelector('.price'); var c = document.querySelector('.cta');
  c.style.fontSize = Math.max(10, Math.min({h * 0.13:.0f}, {w * 0.06:.0f}, 18)) + 'px';
  var ad = document.getElementById('ad'), cs = parseFloat(c.style.fontSize);
  function inside(e) {{ var a = ad.getBoundingClientRect(), r = e.getBoundingClientRect();
                        return r.left >= a.left - 1 && r.right <= a.right + 1 && r.top >= a.top - 1 && r.bottom <= a.bottom + 1; }}
  function fits() {{ return box.scrollWidth <= box.clientWidth + 1 && box.scrollHeight <= box.clientHeight + 1 &&
                     ad.scrollHeight <= {h + 1} && ad.scrollWidth <= {w + 1} && inside(c) && c.scrollWidth <= c.clientWidth + 1; }}
  do {{ t.style.fontSize = s + 'px'; if (p) p.style.fontSize = Math.round(s * .8) + 'px';
       c.style.fontSize = Math.min(cs, Math.max(9, s * .9)) + 'px'; s -= 1; }} while (!fits() && s >= 9);
  if (!fits()) document.body.setAttribute('data-overflow', '1');
}})();
</script></body></html>
"""


def htmlad(src, out):
    """HTML5 banner ads from a product picture: TITLE='..' (required), PRICE, CTA (default
    ซื้อเลย), URL (the landing page, the clickTag), SIZES=300x250,728x90,... (default all the
    common ones). Each size: a folder and a .zip (index.html, the picture, the logo; under
    150 KB for Google Ads), and <size>.png as the backup picture, all named <product>_<size>;
    <product>_ads.html shows them all (ads_ads.html for several products)."""
    from PIL import Image

    import prod_design as pd

    src, out = pathlib.Path(src), pathlib.Path(out)
    root = src if src.is_dir() else src.parent
    pics = [
        p for p in pictures(src) if p.stem.lower() != "logo"
    ]  # a named picture: that one only
    if not pics:
        fail("push a product picture (a cut-out PNG looks best)")
    title = os.environ.get("TITLE", "").strip()
    if not title:
        fail("TITLE='...' is needed: the words on the ad")
    url = os.environ.get("URL", "").strip() or "https://example.com"
    if not re.match(r"^https?://", url):
        fail("URL must start with https://")
    cta = os.environ.get("CTA", "").strip() or (
        "ซื้อเลย" if THAI.search(title) else "Shop now"
    )
    price = os.environ.get("PRICE", "").strip()
    sizes = [
        s.strip()
        for s in (os.environ.get("SIZES", "") or ",".join(AD_SIZES)).split(",")
        if s.strip()
    ]
    for s in sizes:
        if not re.fullmatch(r"\d{2,4}x\d{2,4}", s):
            fail(f"SIZES: like 300x250,728x90 ({s})")
    _name, accent, logo, _font = pd.brand_kit(root)
    from prod_photo import out_stems

    rows, cards = [], ""
    for pic, stem in zip(
        pics, out_stems(pics)
    ):  # each product its own set: <product>_<size>
        with Image.open(pic) as im:
            prod = im.convert("RGBA")
        for s in sizes:
            w, h = (int(x) for x in s.split("x"))
            tag = f"{stem}_{s}"
            d = out / tag
            d.mkdir(exist_ok=True)
            p = prod.copy()
            p.thumbnail((w * 2, h * 2))  # sharp on phones, small enough for the limit
            has_alpha = p.getchannel("A").getextrema()[0] < 250
            name = "product.png" if has_alpha else "product.jpg"
            for q in (85, 75, 65, 55):
                if has_alpha:
                    p.save(d / name, optimize=True)
                else:
                    p.convert("RGB").save(d / name, quality=q)
                if (d / name).stat().st_size < 110_000:
                    break
                if has_alpha:
                    p.thumbnail((round(p.width * 0.8), round(p.height * 0.8)))
            if logo is not None:
                lg = logo.copy()
                lg.thumbnail((w, h))
                lg.save(d / "logo.png", optimize=True)
            (d / "index.html").write_text(
                ad_html(w, h, title, price, cta, url, accent, logo is not None, name),
                encoding="utf-8",
            )
            with zipfile.ZipFile(out / f"{tag}.zip", "w", zipfile.ZIP_DEFLATED) as z:
                for f in sorted(d.iterdir()):
                    z.write(f, f.name)
            kb = (out / f"{tag}.zip").stat().st_size / 1024
            if kb > 150:
                fail(
                    f"{tag}.zip is {kb:.0f} KB, over the 150 KB limit: push a smaller product picture"
                )
            shot = shoot(
                (d / "index.html").resolve().as_uri(),
                out / f"{tag}.png",
                w,
                h,
                6000,
                exact=True,
            )
            over = ""
            if shot:
                exe = chrome()
                r = subprocess.run([exe, "--headless=new", "--no-sandbox", "--disable-gpu", f"--window-size={max(w, 800)},{max(h, 600)}",
                                    "--virtual-time-budget=3000", "--dump-dom", (d / "index.html").resolve().as_uri()],
                                   check=False, capture_output=True, text=True, timeout=120)  # fmt: skip
                if 'data-overflow="1"' in r.stdout:
                    over = " (the words do not fit even at the smallest size: shorten TITLE)"
            rows.append(
                f"{tag}\t{kb:.0f} KB\t{'backup ' + tag + '.png' if shot else 'no backup picture (no browser)'}{over}"
            )
            cards += f'<figure><figcaption>{tag} · {kb:.0f} KB</figcaption><iframe src="{urllib.parse.quote(tag)}/index.html" width="{w}" height="{h}" style="border:0"></iframe></figure>'
            if over:
                fail(
                    f"{tag}: the words do not fit even at the smallest size; shorten TITLE or leave this size out"
                )
    page = (f'<!doctype html><html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>Ads</title>'
            f"<style>body{{font-family:{FONT_STACK};background:#f2f3f5;margin:0;padding:16px}}figure{{margin:0 0 24px;overflow-x:auto}}figcaption{{font-size:13px;color:#555;margin-bottom:6px}}</style>"
            f"</head><body>{cards}</body></html>\n")  # fmt: skip
    one = out_stems(pics)[0] if len(pics) == 1 else "ads"
    (out / f"{one}_ads.html").write_text(page, encoding="utf-8")
    (out / f"{one}_htmlad.txt").write_text(
        "\n".join(rows) + f"\nclickTag\t{url}\n", encoding="utf-8"
    )
    print(
        f"{len(pics)} product(s) x {len(sizes)} ad sizes -> <product>_<size>.zip and .png, {one}_ads.html (clickTag {url})",
        flush=True,
    )


# ---------- interactive story ----------


def parse_story(text):
    """(title, {passage: {"lines": [...], "choices": [(label, target)], "pics": [file]}}, start)."""
    title, passages, order, cur = "", {}, [], None
    for n, raw in enumerate(text.replace("\r\n", "\n").split("\n"), 1):
        s = raw.strip()
        m = re.match(r"^title\s*:\s*(.+)$", s, re.IGNORECASE)
        if m and cur is None:
            title = m.group(1).strip()
            continue
        if s.startswith("#"):
            cur = s.lstrip("#").strip()
            if not cur:
                fail(f"story.txt line {n}: a passage needs a name after #")
            if cur in passages:
                fail(f"story.txt line {n}: two passages named {cur}")
            passages[cur] = {"lines": [], "choices": [], "pics": []}
            order.append(cur)
            continue
        if not s:
            if cur and passages[cur]["lines"] and passages[cur]["lines"][-1]:
                passages[cur]["lines"].append("")
            continue
        if cur is None:
            fail(f"story.txt line {n}: start a passage with # name first")
        links = re.findall(r"\[\[(.+?)\]\]", s)
        for lk in links:
            label, target = (
                (x.strip() for x in lk.split("->", 1))
                if "->" in lk
                else (lk.strip(), lk.strip())
            )
            passages[cur]["choices"].append((label, target))
        rest = re.sub(r"\[\[(.+?)\]\]", "", s).strip()
        pic = re.fullmatch(r"!\[[^\]]*\]\((.+?)\)", rest)
        if pic:
            passages[cur]["pics"].append(pic.group(1).strip())
        elif rest:
            passages[cur]["lines"].append(rest)
    if not order:
        fail("story.txt has no # passages")
    missing = sorted(
        {t for p in passages.values() for _l, t in p["choices"] if t not in passages}
    )
    if missing:
        fail(f"choices lead to passages that do not exist: {', '.join(missing)}")
    return title or order[0], passages, order[0]


def reachable(passages, start):
    seen, todo = set(), [start]
    while todo:
        p = todo.pop()
        if p in seen:
            continue
        seen.add(p)
        todo += [t for _l, t in passages[p]["choices"]]
    return seen


def story(src, out):
    """An interactive story from story.txt: title: at the top, then '# passage name', its text,
    ![](picture.jpg) and choices [[label -> passage]] (or [[passage]]). The first passage is
    the start; one with no choices is an ending. Output: story.html (one file, pictures
    inside, works offline), story.twee (opens in Twine), story_map.txt (endings, passages
    nothing leads to)."""
    from PIL import Image, ImageOps

    src, out = pathlib.Path(src), pathlib.Path(out)
    root = src if src.is_dir() else src.parent
    f = src if src.is_file() else root / "story.txt"
    if not f.is_file():
        fail("push story.txt (prod howto story)")
    title, passages, start = parse_story(f.read_text(encoding="utf-8"))
    data = {}
    for name, p in passages.items():
        pics = []
        for pic in p["pics"]:
            path = (root / pic).resolve()
            if not path.is_file() or root.resolve() not in path.parents:
                fail(f"passage {name}: picture not pushed: {pic}")
            with Image.open(path) as im:
                im = ImageOps.exif_transpose(im).convert("RGB")
            im.thumbnail((1200, 1200))
            buf = io.BytesIO()
            im.save(buf, "JPEG", quality=82)
            pics.append(
                "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode()
            )
        paras = "\n".join(p["lines"]).strip().split("\n\n")
        data[name] = {
            "text": [x.replace("\n", " ") for x in paras if x.strip()],
            "pics": pics,
            "choices": p["choices"],
        }
    seen = reachable(passages, start)
    lonely = [n for n in passages if n not in seen]
    endings = [n for n, p in passages.items() if not p["choices"]]
    if not endings:
        print("note: the story has no ending (every passage has choices)", flush=True)
    restart = (
        "เริ่มใหม่"
        if THAI.search(title + json.dumps(data, ensure_ascii=False))
        else "Start again"
    )
    back = "ย้อนกลับ" if restart == "เริ่มใหม่" else "Back"
    page = f"""<!doctype html><html lang="th"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>{html.escape(title)}</title><style>* {{ box-sizing: border-box; }} body {{ margin: 0; background: #faf7f2; color: #2a2723; font-family: {FONT_STACK}; }}
main {{ max-width: 680px; margin: 0 auto; padding: 32px 16px 64px; }} h1 {{ font-size: 1.2rem; color: #8a8378; font-weight: 500; }}
p {{ font-size: 1.15rem; line-height: 1.8; }} img {{ width: 100%; border-radius: 12px; margin: 8px 0; }}
.choices {{ display: grid; gap: 10px; margin-top: 24px; }} button {{ font: inherit; font-size: 1.05rem; text-align: left; padding: 14px 18px; border-radius: 12px;
border: 1px solid #d9d2c6; background: #fff; cursor: pointer; }} button:hover {{ border-color: #2a2723; }}
.bar {{ display: flex; gap: 10px; margin-top: 32px; }} .bar button {{ font-size: .9rem; padding: 8px 14px; color: #8a8378; }}
#pg {{ animation: in .4s ease-out; }} @keyframes in {{ from {{ opacity: 0; transform: translateY(6px); }} }}
</style></head><body><main><h1>{html.escape(title)}</h1><div id="pg"></div></main><script>
const S = {json.dumps(data, ensure_ascii=False)}; const START = {json.dumps(start, ensure_ascii=False)}; let hist = [];
function el(t, c) {{ const e = document.createElement(t); if (c) e.textContent = c; return e; }}
function go(name, push) {{ if (push !== false) hist.push(name); const p = S[name], pg = document.getElementById('pg'); pg.replaceChildren();
  pg.style.animation = 'none'; pg.offsetHeight; pg.style.animation = '';
  p.pics.forEach(src => {{ const i = el('img'); i.src = src; i.alt = ''; pg.append(i); }});
  p.text.forEach(t => pg.append(el('p', t)));
  const ch = el('div'); ch.className = 'choices';
  p.choices.forEach(([label, target]) => {{ const b = el('button', label); b.onclick = () => go(target); ch.append(b); }});
  pg.append(ch); const bar = el('div'); bar.className = 'bar';
  if (hist.length > 1) {{ const b = el('button', '{back}'); b.onclick = () => {{ hist.pop(); go(hist[hist.length - 1], false); }}; bar.append(b); }}
  if (!p.choices.length || hist.length > 1) {{ const r = el('button', '{restart}'); r.onclick = () => {{ hist = []; go(START); }}; bar.append(r); }}
  pg.append(bar); window.scrollTo(0, 0); }}
go(START);
</script></body></html>
"""
    (out / "story.html").write_text(page, encoding="utf-8")
    twee = [
        ":: StoryTitle",
        title,
        "",
        ":: StoryData",
        json.dumps(
            {"ifid": "", "format": "Harlowe", "start": start}, ensure_ascii=False
        ),
        "",
    ]
    for name, p in passages.items():
        body = "\n".join(p["lines"]).strip()
        body += "".join(
            f'\n<img src="{html.escape(x)}">' for x in p["pics"]
        )  # Harlowe shows HTML pictures
        body += "".join(f"\n[[{lab}->{t}]]" for lab, t in p["choices"])
        twee += [f":: {name}", body, ""]
    (out / "story.twee").write_text("\n".join(twee), encoding="utf-8")
    for p in passages.values():  # the pictures the .twee names, beside it
        for pic in p["pics"]:
            dest = out / pic
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(root / pic, dest)
    rows = [
        f"{n} -> {', '.join(t for _l, t in p['choices']) or '(ending)'}"
        for n, p in passages.items()
    ]
    rows.append(f"endings: {', '.join(endings) or 'none'}")
    if lonely:
        rows.append(f"nothing leads to: {', '.join(lonely)}")
    (out / "story_map.txt").write_text("\n".join(rows) + "\n", encoding="utf-8")
    print(
        f"{f.name}: {len(passages)} passages, {len(endings)} endings -> story.html"
        + (f"; nothing leads to {', '.join(lonely)}" if lonely else ""),
        flush=True,
    )


# ---------- AR viewer ----------


def arview(src, out):
    """A page per 3D model that turns in the browser and opens in AR on phones (model-viewer
    3.5; Android Scene Viewer, iPhone Quick Look with a USDZ made here). TITLE, TEXT and
    LINK='https://..|Buy' add words and a button; POSTER=0 skips the still shown while loading.
    Output: ar/<name>/ (index.html, model.glb, model.usdz, poster.jpg) and ar.zip; host the
    folder on https (AR needs it)."""
    import prod_3d as p3

    src, out = pathlib.Path(src), pathlib.Path(out)
    files = p3.models(src)
    title = os.environ.get("TITLE", "").strip()
    text = os.environ.get("TEXT", "").strip()
    link = os.environ.get("LINK", "").strip()
    href, label = (link.split("|", 1) + [""])[:2] if link else ("", "")
    if href and not re.match(r"^https?://", href.strip()):
        fail("LINK must start with https://, e.g. LINK='https://shop.example/item|Buy'")
    poster = os.environ.get("POSTER", "1") != "0"
    made = []
    for f, name in p3.named(files):
        d = out / "ar" / name
        d.mkdir(parents=True, exist_ok=True)
        if f.suffix.lower() == ".glb":
            shutil.copy(f, d / "model.glb")
            p3.blend(
                {"op": "convert", "in": str(f), "out": str(d / "model"), "to": ["usdz"]}
            )
        else:
            p3.blend(
                {
                    "op": "convert",
                    "in": str(f),
                    "out": str(d / "model"),
                    "to": ["glb", "usdz"],
                }
            )
        if poster:
            p3.blend({"op": "render", "in": str(d / "model.glb"), "out": str(d / "poster"), "size": [800, 800], "samples": 16,
                      "views": [["v", 30, 15]], "light": "studio", "bg": [245, 245, 247]})  # fmt: skip
            from PIL import Image

            with Image.open(d / "poster_v.png") as im:
                im.convert("RGB").save(d / "poster.jpg", quality=85)
            (d / "poster_v.png").unlink()
        heading = html.escape(title or name)
        button = (
            f'<a class="buy" href="{html.escape(href.strip())}">{html.escape(label.strip() or "Buy")}</a>'
            if href
            else ""
        )
        page = f"""<!doctype html><html lang="th"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>{heading}</title><script type="module" src="{MODEL_VIEWER}"></script><style>
* {{ box-sizing: border-box; }} body {{ margin: 0; font-family: {FONT_STACK}; background: #f5f5f7; color: #1d1f24; }}
main {{ max-width: 900px; margin: 0 auto; padding: 16px; }} h1 {{ font-size: clamp(22px, 4vw, 32px); margin: 8px 0; }}
model-viewer {{ width: 100%; height: min(70vh, 640px); background: #fff; border-radius: 16px; --poster-color: #fff; }}
.ar {{ position: absolute; bottom: 16px; left: 50%; transform: translateX(-50%); border: 0; border-radius: 999px; padding: 12px 20px;
       background: #1d1f24; color: #fff; font: inherit; }}
.buy {{ display: inline-block; margin-top: 12px; padding: 12px 22px; border-radius: 999px; background: #1d1f24; color: #fff; text-decoration: none; }}
</style></head><body><main><h1>{heading}</h1>
<model-viewer src="model.glb" ios-src="model.usdz" {'poster="poster.jpg" ' if poster else ""}alt="{heading}" ar ar-modes="webxr scene-viewer quick-look"
 camera-controls touch-action="pan-y" auto-rotate shadow-intensity="1" environment-image="neutral">
<button slot="ar-button" class="ar">ดูในห้องของคุณ (AR)</button></model-viewer>
{f"<p>{html.escape(text)}</p>" if text else ""}{button}</main></body></html>
"""
        (d / "index.html").write_text(page, encoding="utf-8")
        mb = sum(x.stat().st_size for x in d.iterdir()) / 1e6
        made.append(
            f"{f.name}\tar/{name}/\t{mb:.1f} MB"
            + ("\tover 15 MB: run prod ai optimize3d first" if mb > 15 else "")
        )
        print(f"{f.name}: ar/{name}/index.html ({mb:.1f} MB)", flush=True)
    with zipfile.ZipFile(out / "ar.zip", "w", zipfile.ZIP_DEFLATED) as z:
        for p in sorted((out / "ar").rglob("*")):
            if p.is_file():
                z.write(p, p.relative_to(out))
    (out / "arview.txt").write_text(
        "\n".join(made)
        + "\nhost\tput ar/ on an https site (Vercel, Netlify, Cloudflare Pages); AR does not open from a file\n",
        encoding="utf-8",
    )
