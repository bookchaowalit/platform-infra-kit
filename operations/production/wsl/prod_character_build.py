"""Draws a character of the library and puts the files back into it: the sheets, the moves, the sprites, the cut-out
parts and the model (a part of prod_character.py). The pictures come from Blender (prod_character_blend.py); no
model of AI has a hand in them, so they belong to who owns the design."""

import json
import math
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile
import time
import zipfile

import numpy as np
from PIL import Image, ImageDraw, ImageFont

import prod_character_look as looks
import prod_character_rules as rules
import prod_character_style as styles
import prod_character_terms as words
from prod_character_terms import Wrong

HERE = pathlib.Path(__file__).resolve().parent
TOOL = "prod ai character"
PAPER, INK, SOFT, LINE = (250, 249, 246), (34, 36, 42), (112, 116, 126), (214, 214, 210)
VIEW_TH = {"front": "หน้า", "three-quarter": "3/4", "side": "ข้าง", "back-quarter": "3/4 หลัง", "back": "หลัง"}  # fmt: skip
MOOD_TH = {"calm": "ปกติ", "happy": "ดีใจ", "sad": "เศร้า", "angry": "โกรธ", "worried": "กังวล", "shocked": "ตกใจ", "sleepy": "ง่วง", "excited": "ตื่นเต้น",
           "scared": "กลัว", "confused": "งง", "annoyed": "รำคาญ", "smug": "ยิ้มเยาะ", "shy": "เขิน", "bored": "เบื่อ", "love": "ตกหลุมรัก", "evil": "ร้าย"}  # fmt: skip
HAND_TH = {"mitten": "มือพัก", "fist": "กำมือ", "open": "แบมือ", "together": "นิ้วชิด", "point": "ชี้", "peace": "สองนิ้ว", "three": "สามนิ้ว", "four": "สี่นิ้ว", "thumb": "ยกนิ้วโป้ง"}  # fmt: skip
MOVE_TH = {"lurk": "ย่องเอียงคอ", "reach": "เอื้อมมาหา", "twitch": "กระตุก", "crawl": "คลาน", "stand": "ยืน", "wave": "โบกมือ", "point": "ชี้", "think": "คิด", "cheer": "ดีใจ", "shock": "ตกใจ", "sit": "นั่ง", "cry": "ร้องไห้", "laugh": "หัวเราะ",
           "wai": "ไหว้", "hips": "เท้าเอว", "punch": "ชก", "kick": "เตะ", "bow": "โค้ง", "show": "ผายมือ", "shrug": "ยักไหล่", "walk0": "เดิน 1", "walk25": "เดิน 2", "run8": "วิ่ง", "jump42": "กระโดด"}  # fmt: skip


def font(size, bold=False):
    name = "Kanit-Medium.ttf" if bold else "Sarabun-SemiBold.ttf"
    for d in (HERE / "fonts", pathlib.Path.home() / ".local/share/prod/fonts"):
        if (d / name).exists():
            return ImageFont.truetype(str(d / name), size)
    return ImageFont.load_default(size)


def wrapped(d, text, f, wide):
    """Lines that fit. Thai has no spaces between words: then between letters, never before a mark."""
    out, line = [], ""
    for ch in str(text):
        if ch == "\n":
            out.append(line)
            line = ""
            continue
        if d.textlength(line + ch, font=f) > wide and ch not in "ัิีึืฺุู็่้๊๋์ํๅำะาๆฯ":  # fmt: skip
            cut = line.rfind(" ")
            if cut > len(line) * 0.5:
                out.append(line[:cut])
                line = line[cut + 1 :] + ch
            else:
                out.append(line)
                line = ch.lstrip()
        else:
            line += ch
    return [*out, line] if line else out


class Sheet:
    """A page with a head line; what is put on it goes from the top down."""

    def __init__(self, title, name, wide=1800):
        self.w, self.im = wide, Image.new("RGB", (wide, 6000), PAPER)
        self.d = ImageDraw.Draw(self.im)
        self.d.text((48, 30), name, font=font(46, True), fill=INK)
        n = self.d.textlength(name, font=font(46, True))
        self.d.text((48 + n + 24, 50), title, font=font(28), fill=SOFT)
        self.d.line((48, 100, wide - 48, 100), fill=LINE, width=3)
        self.y = 124

    def text(self, text, size=26, color=INK, bold=False, x=48, wide=None):
        f = font(size, bold)
        for line in wrapped(self.d, text, f, wide or self.w - x - 48):
            self.d.text((x, self.y), line, font=f, fill=color)
            self.y += round(size * 1.5)

    def grid(self, cells, across, tall):
        """cells: [(picture, words under it)]."""
        wide = (self.w - 96) // across
        for i, (im, label) in enumerate(cells):
            x, y = 48 + (i % across) * wide, self.y + (i // across) * (tall + 44)
            self.d.rounded_rectangle((x + 6, y, x + wide - 6, y + tall), 16, fill=(255, 255, 255), outline=LINE, width=2)  # fmt: skip
            a = fitted(im, wide - 24, tall - 12)
            self.im.paste(a, (x + (wide - a.width) // 2, y + (tall - a.height) // 2), a)
            f = font(23)
            n = self.d.textlength(label, font=f)
            self.d.text((x + (wide - n) / 2, y + tall + 4), label, font=f, fill=SOFT)
        self.y += -(-len(cells) // across) * (tall + 44) + 12

    def swatches(self, colours):
        if not colours:
            return
        wide = (self.w - 96) // max(4, len(colours))
        for i, (name, v) in enumerate(colours.items()):
            x = 48 + i * wide
            self.d.rounded_rectangle((x + 6, self.y, x + wide - 6, self.y + 110), 14, fill=v, outline=LINE, width=2)  # fmt: skip
            self.d.text((x + 12, self.y + 116), str(name), font=font(22), fill=INK)
            self.d.text((x + 12, self.y + 144), v, font=font(20), fill=SOFT)
        self.y += 186

    def save(self, file):
        self.im.crop((0, 0, self.w, min(6000, self.y + 30))).save(file, optimize=True)
        return file


def fitted(im, w, h):
    k = min(w / im.width, h / im.height)
    how = Image.NEAREST if k > 2 else Image.LANCZOS
    return im.resize((max(1, round(im.width * k)), max(1, round(im.height * k))), how)


def trimmed(ims, room=6):
    """The same cut for all of them, around what any of them shows."""
    boxes = [b for b in (im.getchannel("A").getbbox() for im in ims) if b]
    if not boxes:
        return ims
    w, h = ims[0].size
    b = (max(0, min(x[0] for x in boxes) - room), max(0, min(x[1] for x in boxes) - room), min(w, max(x[2] for x in boxes) + room), min(h, max(x[3] for x in boxes) + room))  # fmt: skip
    return [im.crop(b) for im in ims]


def colours_of(c, recipe):
    """{name: #rrggbb}: what the record says, else what it is drawn with."""
    if c.get("palette"):
        return dict(c["palette"])
    look, out = recipe["look"], {}

    def hexed(v):
        return "#" + "".join(f"{int(x):02x}" for x in v)

    if look.get("being"):
        b = look["being"]
        out |= {"main": hexed(b["color"]), "second": hexed(b["second"]), "dark": hexed(b["dark"])}  # fmt: skip
    else:
        out["skin"] = hexed(look["skin"])
    for part, v in (look.get("clothes") or {}).items():
        for x in v if isinstance(v, list) else [v]:
            out[x["kind"] if isinstance(v, list) else part] = hexed(x["color"])
    if look.get("scarf"):
        out["scarf"] = hexed(look["scarf"])
    return dict(list(out.items())[:12])


def draw(job, out):
    """Runs Blender on it; {pictures, parts, model} of what was made."""
    file = out / "job.json"
    file.write_text(json.dumps(job, ensure_ascii=False), "utf-8")
    exe = shutil.which("blender") or str(pathlib.Path.home() / ".local/bin/blender")
    r = subprocess.run([exe, "-b", "--factory-startup", "-P", str(HERE / "prod_character_blend.py"), "--", str(file)], capture_output=True, text=True, check=False)  # fmt: skip
    line = next((x for x in r.stdout.splitlines() if x.startswith("RESULT ")), None)
    if r.returncode or not line:
        raise Wrong("Blender: " + (r.stdout + r.stderr)[-1800:])
    return json.loads(line[7:])


def spread(pictures, n):
    """The work for n Blenders at once: whole sets, so that one has the frames of a set."""
    sets, bins = {}, [[] for _ in range(n)]
    for p in pictures:
        sets.setdefault(p["set"], []).append(p)
    # a long set of frames may be cut when its frame is known: it is not, so it stays whole
    for group in sorted(sets.values(), key=len, reverse=True):
        min(bins, key=len).extend(group)
    return [b for b in bins if b]


def pictures(job, out, runs=3):
    """All of the drawing, in a few Blenders at once."""
    from concurrent.futures import ThreadPoolExecutor

    groups = spread(job["pictures"], runs) or [[]]
    jobs = []
    for i, g in enumerate(groups):
        d = out / f"run{i}"
        d.mkdir()
        jobs.append(({**job, "pictures": g, "out": str(out), "model": job["model"] and i == len(groups) - 1, "parts": job["parts"] and i == len(groups) - 1}, d))  # fmt: skip
    with ThreadPoolExecutor(len(jobs)) as ex:
        got = list(ex.map(lambda j: draw(*j), jobs))
    all_ = {"pictures": [p for g in got for p in g["pictures"]]}
    for g in got:
        all_ |= {k: g[k] for k in ("model", "parts") if g.get(k)}
    return all_


# ---------- what is made of the pictures: each gives [(label, file)] ----------


class Maker:
    def __init__(self, store, c, recipe, out, told):
        self.store, self.c, self.recipe, self.out, self.told = store, c, recipe, out, told  # fmt: skip
        self.colours = colours_of(c, recipe)
        self.by = {p["name"]: p for p in told["pictures"]}
        self.kept = {}

    def pic(self, name):
        if name not in self.kept:
            im = Image.open(self.out / f"{name}.png").convert("RGBA")
            self.kept[name] = styles.apply(im, self.recipe["finish"])
        return self.kept[name]

    def names(self, start):
        return [n for n in self.by if n.startswith(start)]

    def sheet(self, kind):
        return Sheet(rules.book()["kinds"][kind]["th"], self.c["name"])

    def end(self, sheet, kind):
        return [("", sheet.save(self.out / f"sheet_{kind}.png"))]

    def views(self):
        ims = trimmed([self.pic(f"view_{v}") for v in looks.VIEWS])
        return list(zip(looks.VIEWS, ims))

    def concept(self):
        base = self.colours.get("main") or self.colours.get("top") or next(iter(self.colours.values()), "#8899aa")  # fmt: skip
        a = np.array([int(base[i : i + 2], 16) for i in (1, 3, 5)], float)
        h, w = 1000, 1600
        t = np.linspace(0, 1, h)[:, None, None]
        light, low = a * 0.25 + 255 * 0.75, a * 0.5 + 255 * 0.5
        if looks.dark(
            self.c
        ):  # a frightening one stands in the dark, with a light behind it
            light, low = (
                a * 0.1 + np.array([20, 18, 30]),
                a * 0.3 + np.array([66, 58, 82]),
            )
        im = Image.fromarray(np.broadcast_to(light * (1 - t) + low * t, (h, w, 3)).astype("uint8").copy())  # fmt: skip
        for name, x, tall in (("concept_a", 0.29, 900), ("concept_b", 0.72, 760)):
            p = trimmed([self.pic(name)])[0]
            p = fitted(p, 760, tall)
            at = (round(w * x - p.width / 2), h - 50 - p.height)
            shade = Image.new("L", (w, h), 0)
            ImageDraw.Draw(shade).ellipse((at[0] + p.width * 0.1, h - 80, at[0] + p.width * 0.9, h - 34), fill=70)  # fmt: skip
            im.paste(Image.new("RGB", (w, h), tuple(int(v * 0.4) for v in a)), (0, 0), shade)  # fmt: skip
            im.paste(p, at, p)
        file = self.out / "sheet_concept.png"
        im.save(file, optimize=True)
        return [("", file)]

    def turnaround(self):
        s = self.sheet("turnaround")
        views = self.views()
        s.grid([(im, VIEW_TH[v]) for v, im in views], 5, 560)
        out = self.end(s, "turnaround")
        for v, im in views:  # each by itself too, without a ground
            file = self.out / f"cut_{v}.png"
            im.save(file, optimize=True)
            out.append((v, file))
        return out

    def model_sheet(self):
        c, s = self.c, self.sheet("model_sheet")
        s.grid([(im, VIEW_TH[v]) for v, im in self.views()], 5, 520)
        some = [m for m in (("calm", "evil", "angry", "smug", "sad", "shocked", "scared", "happy") if looks.dark(c) else ("calm", "happy", "sad", "angry", "shocked", "love", "smug", "sleepy")) if f"mood_{m}" in self.by]  # fmt: skip
        if some and rules.traits(c)["face"]:
            s.grid([(self.pic(f"mood_{m}"), MOOD_TH[m]) for m in some], 8, 196)
        s.swatches(self.colours)
        for head, text in (("ตัวละคร", c.get("about")), ("ใบหน้า", c.get("face")), ("เสื้อผ้า", c.get("clothing")), ("เงา", c.get("silhouette")),
                           ("ห้ามเปลี่ยน", " · ".join(c.get("must_keep", []))), ("ห้ามทำ", " · ".join(c.get("avoid", [])))):  # fmt: skip
            if text:
                s.text(f"{head}: {text}", 25)
        return self.end(s, "model_sheet")

    def silhouette(self):
        s = self.sheet("silhouette")
        cells = [(styles.silhouette(im), VIEW_TH[v]) for v, im in self.views()]
        s.grid(cells, 5, 560)
        if self.c.get("silhouette"):
            s.text(self.c["silhouette"])
        return self.end(s, "silhouette")

    def metres(self, name="view_front"):
        """How tall it is drawn: a picture has scale metres on its longer side."""
        p = self.by[name]
        box = Image.open(self.out / f"{name}.png").convert("RGBA").getchannel("A").getbbox()  # fmt: skip
        return (box[3] - box[1]) * p["scale"] / max(p["size"]) if box else 0.0

    def height_cm(self):
        """Of the record; else measured on the drawing, where an adult is drawn a little too tall for its big head."""
        return self.c.get("anatomy", {}).get("height_cm") or round(self.metres() * 90)

    def anatomy(self):
        c, s = self.c, self.sheet("anatomy")
        a, tall = c.get("anatomy", {}), 900
        views = dict(self.views())
        cm = self.height_cm()
        heads = a.get("heads")
        if (
            not heads
        ):  # measured on the picture: the head is as tall as the skull is drawn
            big = self.recipe["look"].get("being", {}).get("size", 1.0) if self.recipe["look"].get("being") else 1.0  # fmt: skip
            heads = round(self.metres() / (0.7 * big), 1)
        top = s.y + 20
        x = 150
        for v in ("front", "side", "back"):
            p = fitted(views[v], 480, tall)
            s.im.paste(p, (x + (480 - p.width) // 2, top + tall - p.height), p)
            x += 500
        for i in range(math.ceil(heads) + 1):
            y = top + tall - round(tall * min(1.0, i / heads))
            s.d.line((60, y, s.w - 60, y), fill=(238, 120, 90) if i in (0, math.ceil(heads)) else (232, 190, 176), width=2)  # fmt: skip
            s.d.text((64, y - 30), f"{min(i, heads):g}", font=font(20), fill=SOFT)
            s.d.text((s.w - 150, y - 30), f"{round(cm * min(1.0, i / heads))} ซม.", font=font(20), fill=SOFT)  # fmt: skip
        s.y = top + tall + 24
        s.text(f"สูง {cm:g} ซม. · {heads:g} หัว", 30, bold=True)
        rest = [f"{k}: {v}" for k, v in a.items() if k not in ("height_cm", "heads")]
        for t in (" · ".join(words_ for words_ in looks.words_of(c, "body") + looks.words_of(c, "structure") + looks.words_of(c, "shape")), " · ".join(rest)):  # fmt: skip
            if t:
                s.text(t)
        return self.end(s, "anatomy")

    def cells(self, start, names, across, tall, kind, cut=False):
        s = self.sheet(kind)
        got = self.names(start)
        ims = [self.pic(n) for n in got]
        if cut:
            ims = trimmed(ims)
        s.grid([(im, names.get(n.removeprefix(start), n.removeprefix(start))) for n, im in zip(got, ims)], across, tall)  # fmt: skip
        return s

    def expressions(self):
        return self.end(self.cells("mood_", MOOD_TH, 5, 330, "expressions"), "expressions")  # fmt: skip

    def mouths(self):
        s = self.cells("mouth_", {"rest": "พัก"}, 5, 330, "mouths")
        s.text("A E I O U: สระ · MBP: ปากปิด · FV: ฟันแตะริมฝีปาก · L: ลิ้น · S: ฟันชิด · rest: ไม่พูด", 24, SOFT)  # fmt: skip
        return self.end(s, "mouths")

    def hands(self):
        return self.end(self.cells("hand_", HAND_TH, 5, 330, "hands"), "hands")

    def poses(self):
        return self.end(self.cells("pose_", MOVE_TH, 5, 400, "poses", True), "poses")

    def costumes(self):
        c, s = self.c, self.sheet("costumes")
        v = dict(self.views())
        s.grid([(v[k], VIEW_TH[k]) for k in ("front", "three-quarter", "back")], 3, 680)
        worn = self.recipe["look"].get("clothes") or {}
        rows = [(k, x) for k, r in worn.items() for x in (r if isinstance(r, list) else [r])]  # fmt: skip
        s.swatches({f"{x['kind']}": "#" + "".join(f"{int(n):02x}" for n in x["color"]) for _k, x in rows})  # fmt: skip
        for head, t in (("เสื้อผ้า", c.get("clothing")), ("เครื่องประดับ", " · ".join(c.get("accessories", [])))):  # fmt: skip
            if t:
                s.text(f"{head}: {t}")
        for n, x in c.get("variants", {}).items():
            if x["kind"] == "costume":
                s.text(f"ชุดอื่น: {n} {x.get('about', '')}", 24, SOFT)
        return self.end(s, "costumes")

    def props(self):
        s = self.cells("prop_", {}, 4, 480, "props", True)
        drawn = looks.holds(self.c)
        for p in self.c.get("props", []):
            here = any(w in drawn for w in p.lower().replace(",", " ").split())
            s.text(f"{p}{'' if here else '  (ยังไม่มีภาพ: ต้องวาดเพิ่ม)'}", 25, INK if here else SOFT)  # fmt: skip
        return self.end(s, "props")

    def palette(self):
        s = self.sheet("palette")
        s.swatches(self.colours)
        for head, k in (("วัสดุ", "materials"), ("พื้นผิว", "textures")):
            if self.c.get(k):
                s.text(f"{head}: {' · '.join(self.c[k])}")
        b = self.recipe["look"].get("being")
        if b:
            s.text(f"วัสดุตอนวาด: {b['stuff']}", 24, SOFT)
        file = self.out / "palette.json"
        file.write_text(json.dumps({"character": self.c["slug"], "colors": self.colours, "materials": self.c.get("materials", []), "textures": self.c.get("textures", [])}, ensure_ascii=False, indent=1), "utf-8")  # fmt: skip
        return [*self.end(s, "palette"), ("colors", file)]

    def heights(self):
        """Beside those of the same projects and universe that have a front view, else beside a plain measure."""
        c, rows = self.c, []
        near = {p["project"] for p in c.get("projects", [])}
        rows.append((c["name"], dict(self.views())["front"], self.height_cm()))
        for other in self.store.search(most=200):
            if other["slug"] == c["slug"] or len(rows) >= 7:
                continue
            o = self.store.get(other["slug"])
            if not (near & {p["project"] for p in o.get("projects", [])} or (c.get("universe") and o.get("universe") == c["universe"])):  # fmt: skip
                continue
            a = next((a for a in self.store.assets(o["slug"], used=False) if a["kind"] == "turnaround" and a["label"] == "front" and not a["variant"]), None)  # fmt: skip
            if a:
                rows.append((o["name"], Image.open(a["path"]).convert("RGBA"), a["source"].get("height_cm") or 150))  # fmt: skip
        most = max(max(r[2] for r in rows), 180)
        s, tall = self.sheet("heights"), 860
        top = s.y + 30
        step = 50 if most > 250 else 20
        for cm in range(0, int(most) + step, step):
            y = top + tall - round(tall * cm / most)
            if y >= top - 20:
                s.d.line((120, y, s.w - 48, y), fill=LINE, width=2)
                s.d.text((48, y - 16), f"{cm}", font=font(20), fill=SOFT)
        wide = (s.w - 200) // max(3, len(rows))
        for i, (name, im, cm) in enumerate(rows):
            h = max(8, round(tall * cm / most))
            p = im.resize((max(1, round(im.width * h / im.height)), h), Image.LANCZOS)
            x = 140 + i * wide + (wide - p.width) // 2
            s.im.paste(p, (x, top + tall - h), p)
            s.d.text((140 + i * wide + 10, top + tall + 8), f"{name} {cm:g} ซม.", font=font(23), fill=INK)  # fmt: skip
        s.y = top + tall + 56
        return self.end(s, "heights")

    # text

    def style_guide(self):
        c = self.c
        out = [f"# {c['name']}", "", c.get("about", ""), "", f"- รหัส: {c['id']} `{c['slug']}` รุ่น {c['version']}"]  # fmt: skip
        dims = words.terms()["dimensions"]
        out += [f"- {dims[d]['th']}: {', '.join(looks.words_of(c, d, 9))}" for d in c.get("tags", {}) if d in dims]  # fmt: skip
        out += ["", "## สี", "", "| ชื่อ | สี |", "|---|---|", *[f"| {k} | `{v}` |" for k, v in self.colours.items()]]  # fmt: skip
        for head, keys in (("หน้าตา", ("silhouette", "face", "hair", "skin", "eyes", "clothing", "accessories", "props")), ("บุคลิก", ("motivation", "conflict", "strengths", "weaknesses", "behavior", "speech", "gestures", "manner")),
                           ("ห้ามเปลี่ยน", ("must_keep",)), ("ห้ามทำ", ("avoid",))):  # fmt: skip
            spec = words.fields()
            rows = [f"- {spec[k]['th']}: {', '.join(c[k]) if isinstance(c[k], list) else c[k]}" for k in keys if c.get(k)]  # fmt: skip
            if rows:
                out += ["", f"## {head}", "", *rows]
        given = json.dumps(self.recipe["given"], ensure_ascii=False)
        out += ["", "## วาดซ้ำให้เหมือนเดิม", "", f"- ในบทของ `prod ai stickman`: `character: {{from: {c['slug']}}}`", f"- สูตร: `{given}` style {self.recipe['style']}, drawn {self.recipe['drawn'] or '3d'}, finish {self.recipe['finish'] or 'none'}"]  # fmt: skip
        r = c.get("rights", {})
        out += ["", "## สิทธิ์", "", *([f"- {k}: {v}" for k, v in r.items()] or ["- ยังไม่ได้ระบุ"]), ""]  # fmt: skip
        file = self.out / "style_guide.md"
        file.write_text("\n".join(out), "utf-8")
        return [("", file)]

    def voice(self):
        c, v = self.c, self.c.get("voice", {})
        out = [f"# เสียงของ {c['name']}", "", v.get("about", "ยังไม่ได้บรรยายเสียง"), ""]
        out += [f"- {k}: {x}" for k, x in v.items() if k != "about"]
        out += [f"- {words.fields()[k]['th']}: {c[k]}" for k in ("speech", "manner") if c.get(k)]  # fmt: skip
        out += [f"- ลักษณะ: {', '.join(looks.words_of(c, 'voice'))}"] if looks.words_of(c, "voice") else []  # fmt: skip
        out += ["", "เสียงพากย์สร้างด้วย `prod ai tts` ค่า pitch และ speed ข้างบนใช้กับไฟล์เสียงได้เลย", "เสียงไทยที่มีอยู่ใช้ในงานขายไม่ได้ และห้ามเลียนเสียงคนจริงถ้าไม่มีหนังสือยินยอม", ""]  # fmt: skip
        file = self.out / "voice.md"
        file.write_text("\n".join(out), "utf-8")
        return [("", file)]

    def performance(self):
        c = self.c
        out = [f"# การแสดงของ {c['name']}", ""]
        for k in ("behavior", "gestures", "manner", "speech"):
            if c.get(k):
                out.append(f"- {words.fields()[k]['th']}: {', '.join(c[k]) if isinstance(c[k], list) else c[k]}")  # fmt: skip
        out += ["", "## จังหวะของท่า", "", "| ท่า | วินาที | วน | ท่าใน prod |", "|---|---|---|---|"]  # fmt: skip
        for k in looks.ANIMS:
            acts, long, loop = looks.cycle(k, c)
            out.append(f"| {rules.book()['kinds'][k]['th']} | {long:.2f} | {'ใช่' if loop else 'ไม่'} | {', '.join(a['move'] + ' (' + a['mood'] + ')' for a in acts)} |")  # fmt: skip
        file = self.out / "performance.md"
        file.write_text("\n".join([*out, ""]), "utf-8")
        return [("", file)]

    # what moves

    def film(self, kind):
        ims = [self.pic(n) for n in self.names(f"{kind}_")]
        if not ims:
            raise Wrong(f"{kind}: no pictures")
        _acts, long, loop = looks.cycle(kind, self.c)
        file = self.out / f"{kind}.webp"
        ims[0].save(file, save_all=True, append_images=ims[1:], duration=round(long * 1000 / len(ims)), loop=0 if loop or kind == "anim_face" else 1, quality=88, method=4)  # fmt: skip
        return [("", file)]

    def sprites(self):
        """One picture with all the frames, a row for each move, and where each one is."""
        size = 256 if self.recipe["finish"] != "pixel" else 192
        names = [k for k in looks.ANIMS if k != "anim_face" and self.names(f"{k}_")]
        rows = [[self.pic(n) for n in self.names(f"{k}_")] for k in names]
        most = max(len(r) for r in rows)
        sheet = Image.new("RGBA", (most * size, len(rows) * size))
        how = Image.NEAREST if self.recipe["finish"] == "pixel" else Image.LANCZOS
        frames, tags = {}, []
        for y, (k, r) in enumerate(zip(names, rows)):
            move = k.removeprefix("anim_")
            _acts, long, loop = looks.cycle(k, self.c)
            tags.append({"name": move, "from": len(frames), "to": len(frames) + len(r) - 1, "loop": loop, "fps": round(len(r) / long, 3)})  # fmt: skip
            for x, im in enumerate(r):
                sheet.paste(im.resize((size, size), how), (x * size, y * size))
                frames[f"{move}_{x:02d}"] = {"frame": {"x": x * size, "y": y * size, "w": size, "h": size}, "rotated": False, "trimmed": False, "spriteSourceSize": {"x": 0, "y": 0, "w": size, "h": size}, "sourceSize": {"w": size, "h": size}, "duration": round(long * 1000 / len(r))}  # fmt: skip
        # its feet, for the game to stand it on
        first = np.asarray(rows[0][0].getchannel("A"))
        ys = np.flatnonzero(first.max(axis=1) > 40)
        foot = float((ys[-1] + 1) / first.shape[0]) if len(ys) else 1.0
        a, b = self.out / "sprites.png", self.out / "sprites.json"
        sheet.save(a, optimize=True)
        b.write_text(json.dumps({"frames": frames, "meta": {"app": TOOL, "image": a.name, "format": "RGBA8888", "size": {"w": sheet.width, "h": sheet.height}, "scale": "1", "frameTags": tags, "pivot": {"x": 0.5, "y": round(foot, 4)}, "faces": "right"}}, ensure_ascii=False, indent=1), "utf-8")  # fmt: skip
        return [("sheet", a), ("atlas", b)]

    def parts2d(self):
        p = self.told["parts"]
        for r in p["parts"]:
            f = self.out / r["file"]
            styles.apply(Image.open(f).convert("RGBA"), self.recipe["finish"]).save(f, optimize=True)  # fmt: skip
        plan = self.out / "parts.json"
        plan.write_text(json.dumps({"character": self.c["slug"], "about": "every part is one picture of the same size: lay them on each other in the order of depth, the lowest first; pivot: where the part turns, in pixels from the upper left", **p}, ensure_ascii=False, indent=1), "utf-8")  # fmt: skip
        return [("", zipped(self.out / "parts.zip", [plan, *[self.out / r["file"] for r in p["parts"]]]))]  # fmt: skip

    def model3d(self):
        return [("", self.out / self.told["model"]["file"])]

    blend_shapes = model3d

    def rig(self):
        if "model" in self.told:
            return [("", self.out / "rig.json")]
        file = self.out / "rig2d.json"
        rows = self.told["parts"]["parts"]
        file.write_text(json.dumps({"character": self.c["slug"], "kind": "cut-out", "bones": [{"bone": r["part"], "parent": r["parent"], "at": r["pivot"]} for r in rows]}, indent=1), "utf-8")  # fmt: skip
        return [("", file)]

    def texture(self):
        t = self.told["model"]["texture"]
        plan = self.out / "materials.json"
        plan.write_text(json.dumps({"character": self.c["slug"], "about": "each face of the model lies on the square of its colour (UVMap); orm: roughness in green, metal in blue", **t}, ensure_ascii=False, indent=1), "utf-8")  # fmt: skip
        return [("", zipped(self.out / "texture.zip", [self.out / "texture_color.png", self.out / "texture_orm.png", plan]))]  # fmt: skip

    def make(self, kind):
        return self.film(kind) if kind.startswith("anim_") else getattr(self, kind)()


def zipped(file, files):
    with zipfile.ZipFile(file, "w", zipfile.ZIP_DEFLATED) as z:
        for f in files:
            # the same files give the same zip, so that the library sees that nothing is new
            info = zipfile.ZipInfo(f.name, (2020, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            z.writestr(info, f.read_bytes())
    return file


CAN = [k for k in rules.book()["kinds"] if k != "other"]


def build(store, ref, kinds=None, variant="", project="", work=None, finish=None, note="", drawn=pictures, keep=None):  # fmt: skip
    """Makes kinds of files (else all that are missing or of an older look) and puts them into the library.
    finish: another art style, kept with its name as the label. Gives {made: [..], skipped: [(kind, why)], ..}."""
    c = store.get(ref, variant=variant or None, project=project or None)
    work = rules.work_there(store, c, project or None, work)
    if kinds:
        bad = [k for k in kinds if k not in CAN]
        if bad:
            raise Wrong(f"no kind of file {', '.join(bad)}: {', '.join(CAN)}")
        kinds = [k for k in CAN if k in kinds]
    elif variant or finish:
        kinds = [k for k in ("concept", "model_sheet", "turnaround") if k in rules.needed(c, project or None, work)]  # fmt: skip
    else:
        p = rules.progress(store, ref, project or None, work)
        kinds = [k for k in p["needed"] if k in p["missing"] or k in p["old_look"]]
    recipe = looks.recipe(c, finish)
    skipped, hands = [], rules.traits(c)["hands"]
    for k in list(kinds):
        why = "it has no hands" if k in ("hands", "props") and not hands else None
        if k in ("parts2d", "model3d", "rig", "texture", "blend_shapes") and recipe["finish"] == "voxel":  # fmt: skip
            why = "cubes are made for pictures only"
        if why:
            kinds.remove(k)
            skipped.append((k, why))
    if not kinds:
        return {"character": c["slug"], "made": [], "skipped": skipped, "seconds": 0}
    began = time.time()
    made = []
    with tempfile.TemporaryDirectory(prefix="character-") as tmp:
        out = pathlib.Path(tmp)
        flat_rig = "rig" in kinds and not {"3d", "cel-shaded-3d"} & {*c["tags"].get("method", []), *rules.work_of(c, project or None, work)[1].get("method", [])}  # fmt: skip
        want = set(kinds) | ({"parts2d"} if flat_rig else set())
        ask = want - {"rig"} if flat_rig else want
        job = {**{k: recipe[k] for k in ("look", "style", "drawn", "finish")}, "slug": c["slug"], "pictures": looks.pictures(c, want), **looks.wants(ask), "clips": looks.clips(c, [k for k in looks.ANIMS if k in rules.needed(c, project or None, work)] or ["anim_idle"]), "faces": looks.shapes()}  # fmt: skip
        told = drawn(job, out) if job["pictures"] or job["model"] or job["parts"] else {"pictures": []}  # fmt: skip
        maker = Maker(store, c, recipe, out, told)
        still = not any((told.get("model") or {}).get("blend_shapes", {"": 1}).values())
        if still and "blend_shapes" in kinds:
            kinds.remove("blend_shapes")
            skipped.append(("blend_shapes", "nothing in its face moves"))
        source = {"tool": TOOL, "version": looks.VERSION, "ai": False, "made_by": "program", "licence": "own work", "commercial": True, "style": recipe["style"], "drawn": recipe["drawn"] or "3d", "finish": recipe["finish"], **({"restyled": finish} if finish else {})}  # fmt: skip
        if any(p["name"] == "view_front" for p in told["pictures"]):
            source["height_cm"] = maker.height_cm()
        for k in kinds:
            for label, file in maker.make(k):
                label = "-".join(x for x in (finish, label) if x)
                if (
                    k == "sprites" and file.suffix == ".json"
                ):  # the sheet by the name that it has now
                    plan = json.loads(file.read_text("utf-8"))
                    plan["meta"]["image"] = made[-1]["name"]
                    file.write_text(json.dumps(plan, ensure_ascii=False, indent=1), "utf-8")  # fmt: skip
                a = store.add(ref, k, file, variant=variant, project=project, label=label, source=source, note=note, kinds=rules.endings(), if_new=True, made_from=c["version"])  # fmt: skip
                made.append(a)
        if keep:
            shutil.copytree(out, keep, dirs_exist_ok=True)
    return {"character": c["slug"], "made": made, "skipped": skipped, "seconds": round(time.time() - began)}  # fmt: skip


if __name__ == "__main__":  # for a look by hand: <character> [kinds]
    from prod_character_store import Store

    os.environ.setdefault("CHARACTER_ROOT", str(words.root()))
    told_ = build(Store(), sys.argv[1], sys.argv[2].split(",") if len(sys.argv) > 2 else None)  # fmt: skip
    print(json.dumps(told_, ensure_ascii=False, indent=1))
