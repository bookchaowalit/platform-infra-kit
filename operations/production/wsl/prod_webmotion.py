"""prod-ai webmotion: a landing page that moves with the scroll (GSAP, ScrollTrigger). Free, on
the CPU.

The words and pictures are plain HTML, so the page reads the same without scripts, for search
engines and for readers who asked for less motion. webmotion.js only adds the movement.

webmotion.txt:
  title: Red jar            the browser tab (else the first heading)
  bg: #f2efe9               the page's colour
  # A heading               a section; the lines under it are its text
  ![what it shows](a.jpg)   a picture of the section
  stat: 1,250 | shops       a number that counts up
What a section looks like follows from what is in it: the first one is the opening, numbers
make a row of numbers, three pictures or more pass sideways, one or two stand beside the
words, and words alone light up one by one.
"""

import os
import pathlib
import re
import shutil
import tempfile
import zipfile

import prod_webkit as wk
from prod_web import fail, shoot

PAGE = """<!doctype html><html lang="@LANG@"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>@TITLE@</title><meta name="description" content="@ABOUT@"><meta property="og:title" content="@TITLE@"><meta property="og:description" content="@ABOUT@">@SHARE@<link rel="icon" href="data:,"><style>
* { box-sizing: border-box; } html { background: @BG@; } body { margin: 0; font-family: @FONT@; color: @INK@; line-height: 1.7; overflow-x: clip; }
h1, h2, p { margin: 0; } h1, h2 { line-height: 1.3; text-wrap: balance; } h1 { font-size: clamp(2.2rem, 6vw, 4.5rem); } h2 { font-size: clamp(1.6rem, 3.6vw, 2.6rem); } p { font-size: 1.125rem; max-width: 60ch; }
.w { display: inline-block; } img { display: block; max-width: 100%; }
section { padding: clamp(56px, 10vw, 128px) clamp(24px, 6vw, 96px); } .inner { max-width: 1200px; margin: 0 auto; } .text { display: grid; gap: 16px; align-content: center; justify-items: start; }
.hero { min-height: 100vh; min-height: 100svh; display: grid; align-items: center; } .hero .inner { width: 100%; }
.two { display: grid; grid-template-columns: 1fr 1fr; gap: clamp(24px, 5vw, 72px); align-items: center; } section:nth-of-type(even) .two > .text { order: 2; }
.pics { display: grid; gap: 24px; } .pic { overflow: hidden; border-radius: 24px; } .pic img { width: 100%; height: auto; }
.words p { font-size: clamp(1.5rem, 3.4vw, 2.6rem); line-height: 1.6; max-width: 26ch; max-width: min(100%, 30em); } .words .text { gap: 24px; }
.stats dl { display: grid; grid-template-columns: repeat(auto-fit, minmax(180px, 1fr)); gap: 32px; margin: 32px 0 0; } .stats dl > div { border-top: 1px solid color-mix(in srgb, @INK@ 35%, transparent); padding-top: 16px; display: flex; flex-direction: column-reverse; }
.stats dd { margin: 0; } .stats b { display: inline-block; font-size: clamp(2.4rem, 5vw, 4rem); line-height: 1.2; font-variant-numeric: tabular-nums; }
.gallery { padding-left: 0; padding-right: 0; overflow: clip; } .gallery .text { padding: 0 @EDGE@; margin-bottom: 32px; }
.row { display: flex; gap: 24px; width: max-content; max-width: 100%; overflow-x: auto; scroll-snap-type: x mandatory; scroll-padding: 24px; padding: 4px @EDGE@; } .row figure { margin: 0; flex: none; scroll-snap-align: start; border-radius: 24px; overflow: hidden; } .row img { height: min(56vh, 560px); width: auto; max-width: 76vw; object-fit: cover; }
.pinned { height: 100vh; display: flex; flex-direction: column; justify-content: center; padding-top: 24px; padding-bottom: 24px; } .pinned .row { max-width: none; overflow: visible; }
.buy { display: inline-block; margin-top: 16px; padding: 12px 28px; border-radius: 999px; background: @INK@; color: @BG@; text-decoration: none; } .buy:focus-visible, .row:focus-visible { outline: 3px solid @INK@; outline-offset: 3px; }
@media (max-width: 800px) { .two { grid-template-columns: 1fr; } section:nth-of-type(even) .two > .text { order: 0; } .hero { min-height: 0; } }
.still .hero { min-height: 0; }
</style></head><body><main>
@SECTIONS@
</main><script src="app.js" defer></script></body></html>
"""


def parse(text):
    """webmotion.txt as {title, bg, sections: [{head, text, pictures, stats}]}."""
    page = {"title": "", "bg": "", "sections": []}
    for raw in text.splitlines():
        line = raw.strip()
        if not line:
            continue
        head = re.match(r"^#\s+(.+)", line)
        key = re.match(r"^(title|bg):\s*(.+)", line, re.IGNORECASE)
        if head:
            page["sections"].append(
                {"head": head[1], "text": [], "pictures": [], "stats": []}
            )
            continue
        if key:
            page[key[1].lower()] = key[2].strip()
            continue
        if not page["sections"]:
            fail(f"webmotion.txt: this line has no # heading above it: {line}")
        now = page["sections"][-1]
        picture = re.match(r"^!\[(.*?)\]\((.+?)\)$", line)
        stat = re.match(r"^stat:\s*(.+?)\s*\|\s*(.+)$", line, re.IGNORECASE)
        if picture:
            now["pictures"].append({"alt": picture[1].strip(), "file": picture[2]})
        elif stat:
            now["stats"].append((stat[1], stat[2]))
        elif line.lower().startswith("stat:"):
            fail(f"webmotion.txt: stat: number | what it counts: {line}")
        else:
            now["text"].append(line)
    if not page["sections"]:
        fail("webmotion.txt needs a # heading (see prod howto webmotion)")
    return page


def kind(n, section):
    if n == 0:
        return "hero"
    if section["stats"]:
        return "stats"
    if len(section["pictures"]) >= 3:
        return "gallery"
    return "split" if section["pictures"] else "words"


def image(p, eager=False):
    load = 'fetchpriority="high"' if eager else 'loading="lazy"'
    return f'<img src="{wk.esc(p["src"])}" alt="{wk.esc(p["alt"])}" width="{p["size"][0]}" height="{p["size"][1]}" {load}>'


def build(page, link=""):
    """index.html; every picture already has its src and size."""
    from prod_web3d import ink

    bg = wk.colour(page["bg"] or "#f5f3ef", "bg")
    href, words = wk.button(link)
    blocks, last = [], len(page["sections"]) - 1
    for n, s in enumerate(page["sections"]):
        what = kind(n, s)
        tag = "h2" if n else "h1"
        buy = ""
        if href and n in (0, last):
            buy = (
                f'<a class="buy" href="{wk.esc(href)}">{wk.esc(words or "ติดต่อเรา")}</a>'
            )
        text = f'<div class="text"><{tag}>{wk.esc(s["head"])}</{tag}>{"".join(f"<p>{wk.esc(t)}</p>" for t in s["text"])}{"" if s["stats"] else buy}</div>'
        pics = s["pictures"]
        if what == "gallery":
            row = "".join(f"<figure>{image(p)}</figure>" for p in pics)
            body = f'{text}<div class="row" tabindex="0" role="group" aria-label="{wk.esc(s["head"])}">{row}</div>'
            blocks.append(f'<section class="gallery">{body}</section>')
            continue
        if what == "stats":
            text += f"<dl>{''.join(f'<div><dt>{wk.esc(label)}</dt><dd><b>{wk.esc(number)}</b></dd></div>' for number, label in s['stats'])}</dl>{buy}"
        if pics:
            frames = "".join(f'<div class="pic">{image(p, n == 0)}</div>' for p in pics)
            text = f'<div class="two">{text}<div class="pics">{frames}</div></div>'
        blocks.append(
            f'<section class="{what}"><div class="inner">{text}</div></section>'
        )
    said = page["title"] or page["sections"][0]["head"]
    about = " ".join(page["sections"][0]["text"])[:160] or said
    first = next((p["src"] for s in page["sections"] for p in s["pictures"]), "")
    return wk.fill(PAGE, TITLE=wk.esc(said), ABOUT=wk.esc(about), BG=bg, INK=ink(bg), FONT=wk.FONT_STACK, EDGE="max(clamp(24px, 6vw, 96px), (100vw - 1200px) / 2)",
                   LANG="th" if re.search("[\u0e00-\u0e7f]", said + about) else "en",
                   SHARE=f'<meta property="og:image" content="{wk.esc(first)}">' if first else "",
                   SECTIONS="\n".join(blocks))  # fmt: skip


def webmotion(src, out):
    """A landing page that moves with the scroll, from webmotion.txt and its pictures.
    LINK='https://..|Order' adds a button to the first and last section; BG=#rrggbb."""
    src, out = pathlib.Path(src), pathlib.Path(out)
    notes = src / "webmotion.txt" if src.is_dir() else src
    if not notes.is_file():
        fail(
            "push webmotion.txt (# headings, text, pictures; see prod howto webmotion)"
        )
    page = parse(notes.read_text(encoding="utf-8-sig"))
    page["bg"] = os.environ.get("BG", "").strip() or page["bg"]
    d = out / "webmotion"
    (d / "img").mkdir(parents=True, exist_ok=True)
    root, done = notes.parent.resolve(), {}
    for s in page["sections"]:
        for p in s["pictures"]:
            f = (root / p["file"]).resolve()
            if not f.is_relative_to(root) or not f.is_file():
                fail(f"webmotion.txt: no picture {p['file']} in the project")
            if f not in done:
                data, size = wk.small_picture(f, 1600)
                name = f"img/{len(done) + 1:02d}.webp"
                (d / name).write_bytes(data)
                done[f] = (name, size)
            p["src"], p["size"] = done[f]
    (d / "index.html").write_text(
        build(page, os.environ.get("LINK", "").strip()), encoding="utf-8"
    )
    with tempfile.TemporaryDirectory() as tmp:
        wk.bundle("webmotion.js", pathlib.Path(tmp) / "app.js")
        for x in pathlib.Path(tmp).glob("app.js*"):
            shutil.copy(x, d / x.name)
    shutil.copy(wk.HERE / "webmotion.js", d / "source.js")
    still = f"{(d / 'index.html').resolve().as_uri()}?still"
    shown = [
        shoot(still, out / f"webmotion_{name}.png", w, 12000, wait_ms=3000, crop_bg=page["bg"] or "#f5f3ef")
        for name, w in (("desktop", 1440), ("phone", 500))
    ]  # fmt: skip
    if not all(shown):
        print("no Chromium here: the preview pictures were not made")
    with zipfile.ZipFile(out / "webmotion.zip", "w", zipfile.ZIP_DEFLATED) as z:
        for p in sorted(d.rglob("*")):
            if p.is_file():
                z.write(p, p.relative_to(out))
    kinds = ", ".join(kind(n, s) for n, s in enumerate(page["sections"]))
    size = sum(x.stat().st_size for x in d.rglob("*") if x.is_file()) / 1024
    print(f"webmotion/index.html: {kinds}; {size:.0f} KB with {len(done)} picture(s)")
