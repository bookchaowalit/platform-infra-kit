"""prod-ai config3d: a 3D product page where the visitor picks the colour and the parts
(React Three Fiber, Drei). Free, on the CPU.

One page per model, and a picture of every option. The choice is in the address (#g1=2), so a
link opens the same choice, and the button sends it on as ?choice=.

config3d.txt (optional; without it the visitor picks the colour of the whole model):
  title: Red jar            the heading
  bg: #f2efe9               the page's colour
  view: 25,12               where the camera starts: turn, height in degrees
  A line of text            under the heading
  # Body | paint            a group of choices; after | the material it colours (none: all)
  Original                  an option without a colour is the model as it is
  Red #b3261e               an option with its colour
  # Handle                  a group of parts: one is shown, the others are hidden
  Round @handle_round       an option with the name of the object in the model
  note: 0,0.6,0.3 | words   a numbered point on the model (right, up, front; its edge is about 1)
"""

import json
import os
import pathlib
import re
import shutil
import tempfile
import zipfile

import prod_webkit as wk
from prod_web import chrome, fail

COLOURS = [("เดิม", ""), ("แดง", "#b3261e"), ("เขียว", "#2f6b4f"), ("น้ำเงิน", "#27508f"), ("ครีม", "#eadfc8"), ("ดำ", "#26272b")]  # fmt: skip
SIZE = (1200, 1200)
DRACO = ("draco_wasm_wrapper.js", "draco_decoder.wasm")

PAGE = """<!doctype html><html lang="th"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>@TITLE@</title><meta name="description" content="@ABOUT@"><meta property="og:title" content="@TITLE@"><meta property="og:image" content="poster.jpg"><link rel="icon" href="data:,"><style>
* { box-sizing: border-box; } html { background: @BG@; } body { margin: 0; font-family: @FONT@; color: @INK@; line-height: 1.6; }
.config { min-height: 100vh; min-height: 100svh; display: grid; grid-template-columns: minmax(0, 1fr) 24rem; }
.stage { position: sticky; top: 0; height: 100vh; height: 100svh; } .stage canvas { display: block; }
.wait { position: absolute; inset: 0; width: 100%; height: 100%; object-fit: contain; z-index: 1; pointer-events: none; }
.panel { align-self: center; padding: 32px 40px 32px 8px; } h1 { font-size: clamp(1.6rem, 3vw, 2.2rem); line-height: 1.3; margin: 0 0 8px; text-wrap: balance; } .panel p { margin: 0 0 8px; }
fieldset { border: 0; padding: 0; margin: 24px 0 0; min-width: 0; } legend { padding: 0; font-weight: 600; } legend span { font-weight: 400; margin-left: 8px; }
.dots, .pills { display: flex; flex-wrap: wrap; gap: 8px; margin-top: 8px; }
label { position: relative; cursor: pointer; } input { position: absolute; inset: 0; width: 100%; height: 100%; margin: 0; opacity: 0; cursor: pointer; }
.dots label { width: 44px; height: 44px; display: grid; place-items: center; border-radius: 50%; } .dots i { width: 32px; height: 32px; border-radius: 50%; border: 1px solid color-mix(in srgb, @INK@ 45%, transparent); }
.dots .asis { background: linear-gradient(135deg, transparent 47%, @INK@ 47% 53%, transparent 53%); } .dots em { position: absolute; width: 1px; height: 1px; overflow: hidden; clip-path: inset(50%); }
.dots label:has(:checked) { box-shadow: inset 0 0 0 2px @INK@; }
.pills b { display: block; min-height: 44px; padding: 9px 18px; border-radius: 999px; border: 1px solid color-mix(in srgb, @INK@ 45%, transparent); font-weight: 400; } .pills :checked + b { background: @INK@; color: @BG@; }
label:has(:focus-visible), .buy:focus-visible, summary:focus-visible { outline: 3px solid @INK@; outline-offset: 2px; } .pills label { border-radius: 999px; }
.buy { display: inline-block; margin-top: 32px; padding: 12px 28px; border-radius: 999px; background: @INK@; color: @BG@; text-decoration: none; }
.note summary { list-style: none; width: 32px; height: 32px; border-radius: 50%; display: grid; place-items: center; background: @INK@; color: @BG@; cursor: pointer; font-size: 14px; } .note summary::-webkit-details-marker { display: none; } .note summary::after { content: ''; position: absolute; inset: -6px; }
.note { position: relative; } .note p { position: absolute; top: 40px; left: 50%; translate: -50% 0; width: max-content; max-width: 200px; margin: 0; padding: 8px 12px; border-radius: 8px; background: @BG@; color: @INK@; font-size: 14px; box-shadow: 0 2px 12px rgb(0 0 0 / .2); }
.sr { position: absolute; width: 1px; height: 1px; overflow: hidden; clip-path: inset(50%); }
@media (max-width: 800px) { .config { display: block; } .stage { height: 56vh; height: 56svh; background: @BG@; z-index: 2; } .panel { padding: 8px 24px 40px; } }
</style></head><body><div id="config3d"><noscript><img src="poster.jpg" alt="@TITLE@" style="max-width:100%"></noscript></div>
<script>window.CONFIG = @CONFIG@;
if (location.search.includes('record=')) addEventListener('error', (e) => fetch('/fail', { method: 'POST', body: e.message || 'did not load: ' + (e.target.src || e.target) }), true);</script>
<script src="app.js"></script></body></html>
"""


def numbers(text, count, what):
    try:
        got = [float(x) for x in text.split(",")]
    except ValueError:
        got = []
    if len(got) != count:
        fail(f"config3d.txt: {what} needs {count} numbers with commas: {text}")
    return got


def parse(text):
    """config3d.txt as {title, bg, view, text, groups, notes}."""
    page = {"title": "", "bg": "", "view": [25, 12], "text": [], "groups": [], "notes": []}  # fmt: skip
    for raw in text.splitlines():
        line = raw.strip()
        if not line:
            continue
        key = re.match(r"^(title|bg|view|note):\s*(.+)", line, re.IGNORECASE)
        head = re.match(r"^#\s+(.+)", line)
        if key:
            name, value = key[1].lower(), key[2].strip()
            if name == "view":
                turn, high = numbers(value, 2, "view:")
                if not -5 <= high <= 80:
                    fail(f"config3d.txt: view: the height is -5 to 80: {value}")
                page["view"] = [turn, high]
            elif name == "note":
                at, _, words = value.partition("|")
                if not words.strip():
                    fail(f"config3d.txt: note: x,y,z | words: {value}")
                page["notes"].append(
                    {"at": numbers(at, 3, "note:"), "text": words.strip()}
                )
            else:
                page[name] = value
        elif head:
            label, _, material = head[1].partition("|")
            page["groups"].append(
                {"label": label.strip(), "material": material.strip(), "parts": False, "options": []}
            )  # fmt: skip
        elif page["groups"]:
            m = re.match(r"^(.*?)(?:\s*(#[0-9A-Fa-f]{6})|(?:^|\s+)@(.+))?$", line)
            label = m[1].strip() or m[2] or m[3]
            page["groups"][-1]["options"].append(
                {"label": label, "color": (m[2] or "").lower(), "part": m[3] or ""}
            )
        else:
            page["text"].append(line)
    for g in page["groups"]:
        parts = [bool(o["part"]) for o in g["options"]]
        if len(parts) < 2:
            fail(f"config3d.txt: # {g['label']} needs two options or more")
        if any(parts) and not all(parts):
            fail(f"config3d.txt: # {g['label']} mixes colours and @parts")
        g["parts"] = all(parts)
    colours = [g["material"] for g in page["groups"] if not g["parts"]]
    if len(colours) > 1 and ("" in colours or len(set(colours)) < len(colours)):
        fail("config3d.txt: with two colour groups each one names its own material: # Body | material")  # fmt: skip
    swapped = [o["part"] for g in page["groups"] for o in g["options"] if o["part"]]
    if twice := sorted({x for x in swapped if swapped.count(x) > 1}):
        fail(f"config3d.txt: @{twice[0]} is in two options")
    return page


def contents(glb):
    """(material names, {name: for each part called that, the names it sits in}) of the scene a
    page shows of a .glb."""
    data = glb.read_bytes()
    doc = json.loads(data[20 : 20 + int.from_bytes(data[12:16], "little")])
    nodes, scenes, parts, seen = doc.get("nodes", []), doc.get("scenes"), {}, set()
    shown = doc.get("scene", 0)
    if scenes and not 0 <= shown < len(scenes):
        fail(f"{glb.name} is damaged: it has no scene {shown}")
    first = scenes[shown].get("nodes", []) if scenes else []
    todo = [(n, frozenset()) for n in first]
    while todo:
        n, above = todo.pop()
        if n in seen or not 0 <= n < len(nodes):
            fail(f"{glb.name} is damaged: a part is missing or sits in two places")
        seen.add(n)
        # the name the page sees: three.js lets a part's own notes (extras) replace it
        name = {"name": nodes[n].get("name", ""), **(nodes[n].get("extras") or {})}["name"]  # fmt: skip
        parts.setdefault(name, []).append(above)
        todo += [(c, above | {name}) for c in nodes[n].get("children", [])]
    return [m.get("name", "") for m in doc.get("materials", [])], parts


def check(page, glb):
    """Stops when config3d.txt names something the model does not have."""
    materials, parts = contents(glb)
    for g in page["groups"]:
        if g["material"] and g["material"] not in materials:
            fail(
                f"{glb.name} has no material {g['material']}; it has: {', '.join(m for m in materials if m) or 'none with a name'}"
            )
        names = {o["part"] for o in g["options"] if o["part"]}
        for name in sorted(names):
            if name not in parts:
                fail(
                    f"{glb.name} has no object {name}; it has: {', '.join(sorted(filter(None, parts))[:30])}"
                )
            around = [sorted((above & names) - {name}) for above in parts[name]]
            if all(around):  # each part of that name goes away with another choice
                fail(
                    f"{glb.name}: {name} is a part of {around[0][0]}, so the one cannot be shown without the other; "
                    "offer parts that stand side by side in the model"
                )


def build(page, link=""):
    from prod_web3d import ink

    bg = wk.colour(page["bg"] or "#f2f1ee", "bg")
    href, words = wk.button(link)
    config = {**page, "bg": bg, "link": href, "button": words or "สั่งแบบนี้"}
    return wk.fill(PAGE, TITLE=wk.esc(page["title"]), ABOUT=wk.esc(" ".join(page["text"])[:160] or page["title"]),
                   BG=bg, INK=ink(bg), FONT=wk.FONT_STACK, CONFIG=wk.for_script(config))  # fmt: skip


def slug(words, n):
    return re.sub(r"[^A-Za-z0-9\u0e00-\u0e7f]+", "-", words).strip("-").lower() or str(
        n
    )


def config3d(src, out):
    """A page per 3D model where the visitor picks colours and parts, and a picture of every
    option. TITLE, TEXT, BG and LINK='https://..|Order' work without config3d.txt."""
    from PIL import Image

    import prod_3d as p3
    from prod_web3d import capture, outside_files

    src, out = pathlib.Path(src), pathlib.Path(out)
    files = p3.models(src)
    notes = src / "config3d.txt" if src.is_dir() else None
    given = notes.read_text(encoding="utf-8-sig") if notes and notes.is_file() else ""
    env = {k: os.environ.get(k, "").strip() for k in ("TITLE", "TEXT", "LINK", "BG")}
    libs = wk.kit() / "node_modules/three/examples/jsm/libs/draco/gltf"
    rows, made, browser = [], [], chrome()
    if not browser:
        print("no Chromium here: no pictures, and the pages were not tried")
    with tempfile.TemporaryDirectory() as tmp:
        app = pathlib.Path(tmp) / "app.js"
        wk.bundle("config3d.jsx", app)
        for f, name in p3.named(files):
            page = parse(given)
            page["title"] = env["TITLE"] or page["title"] or name
            page["bg"] = env["BG"] or page["bg"]
            page["text"] = page["text"] or ([env["TEXT"]] if env["TEXT"] else [])
            if not page["groups"]:
                options = [{"label": n, "color": c, "part": ""} for n, c in COLOURS]
                page["groups"] = [
                    {"label": "สี", "material": "", "parts": False, "options": options}
                ]
            d = out / "config3d" / name
            (d / "draco").mkdir(parents=True, exist_ok=True)
            made.append(d)
            if f.suffix.lower() == ".glb" and not outside_files(f):
                shutil.copy(f, d / "model.glb")
            else:
                p3.blend(
                    {"op": "convert", "in": str(f), "out": str(d / "model"), "to": ["glb"]}
                )  # fmt: skip
            check(page, d / "model.glb")
            (d / "index.html").write_text(build(page, env["LINK"]), encoding="utf-8")
            for x in pathlib.Path(tmp).glob("app.js*"):
                shutil.copy(x, d / x.name)
            for x in DRACO:
                shutil.copy(libs / x, d / "draco" / x)
            shutil.copy(wk.HERE / "draco-LICENSE.txt", d / "draco/LICENSE.txt")
            shutil.copy(wk.HERE / "config3d.jsx", d / "source.jsx")
            names = ["poster"] + [
                f"{i}-{slug(g['label'], 'group')}_{n}-{slug(o['label'], 'option')}"
                for i, g in enumerate(page["groups"], 1)
                for n, o in enumerate(g["options"], 1)
            ]
            shots = pathlib.Path(tmp) / "shots"
            shutil.rmtree(shots, ignore_errors=True)
            shots.mkdir()
            if not browser:
                names = []
                page_file = d / "index.html"
                html = page_file.read_text(encoding="utf-8")
                html = html.replace(
                    '<meta property="og:image" content="poster.jpg">', ""
                )
                html = re.sub(r"<noscript>.*?</noscript>", "", html)
                page_file.write_text(html, encoding="utf-8")
            problem = browser and capture(d, shots, len(names), *SIZE)
            if problem:
                fail(f"{f.name}: the page did not draw: {problem}")
            if names:
                (out / "pictures" / name).mkdir(parents=True, exist_ok=True)
            for n, label in enumerate(names):
                dest = (
                    d / "poster.jpg"
                    if n == 0
                    else out / "pictures" / name / f"{label}.jpg"
                )
                with Image.open(shots / f"{n:04d}.png") as im:
                    im.convert("RGB").save(dest, quality=90)
            mb = sum(x.stat().st_size for x in d.rglob("*") if x.is_file()) / 1e6
            rows.append(
                f"{f.name}\tconfig3d/{name}/\t{len(page['groups'])} group(s)\t{max(0, len(names) - 1)} picture(s)\t{mb:.1f} MB"
                + ("\tover 15 MB: run prod ai optimize3d first" if mb > 15 else "")
            )
            print(rows[-1].replace("\t", ", "), flush=True)
    with zipfile.ZipFile(out / "config3d.zip", "w", zipfile.ZIP_DEFLATED) as z:
        for d in made:
            for p in sorted(d.rglob("*")):
                if p.is_file():
                    z.write(p, p.relative_to(out))
    (out / "config3d.txt").write_text(
        "\n".join(rows)
        + "\nhost\tput config3d/<name>/ on a web host; browsers do not open it from a file\n",
        encoding="utf-8",
    )
