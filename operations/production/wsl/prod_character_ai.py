"""What an AI does for the library (a part of prod_character.py). The language model runs here and is free; it only
makes drafts: a person approves. What can be worked out is worked out, without a model: tags from the words of a
record, new looks, pictures that do not fit, files that are missing and the tasks for them."""

import colorsys
import copy
import json
import os
import pathlib
import re
import sys
import zipfile

import prod_character_look as looks
import prod_character_rules as rules
import prod_character_terms as words
import prod_stickman_being as beings
import prod_stickman_looks as clothes
from prod_character_terms import Wrong

MODEL = "Qwen3-4B-Instruct (Apache-2.0)"
TEXT = ("about", "biography", "backstory", "motivation", "conflict", "secret", "arc", "silhouette", "face", "clothing", "speech", "behavior", "manner", "world")  # fmt: skip
LISTS = ("goals", "fears", "strengths", "weaknesses", "values", "accessories", "props", "gestures", "abilities", "skills", "powers", "limits", "must_keep")  # fmt: skip
ASKED = ("role", "species", "age", "body", "structure", "shape", "archetype", "personality", "alignment", "occupation", "development", "style")  # fmt: skip

DRAFT = """You design original characters for stories. Read the brief and write one character.

Brief:
{brief}

Rules:
- Original only. Never use or copy the name, look or story of a character that already exists.
- Write the texts in {lang}, short and concrete. name_en and every tag are in English.
- tags: only ids of these lists, one to three of each:
{terms}
- being: one of {kinds}
- outfit: one of {outfits}, or none
- colours are #rrggbb: main (skin or fur), second (belly, light parts), accent
- height_cm: a number that fits the body
{more}
Answer with JSON only:
{{"name": "", "name_en": "", {texts}, {lists}, "tags": {{{tags}}}, "being": "", "outfit": "", "palette": {{"main": "#", "second": "#", "accent": "#"}}, "height_cm": 0, "voice": ""}}"""


def model():
    from prod_posttext import ask, load_llm

    tok, llm = load_llm()
    return lambda prompt: ask(tok, llm, prompt, words=2200)


def json_in(answer):
    """The object in an answer. A line that breaks it is left out: a small model forgets a quote now and then."""
    m = re.search(r"\{.*\}", answer or "", re.DOTALL)
    lines = m.group(0).splitlines() if m else []
    for _ in range(12):
        text = re.sub(r",(\s*[}\]])", r"\1", "\n".join(lines))
        try:
            got = json.loads(text)
            return got if isinstance(got, dict) else {}
        except json.JSONDecodeError as e:
            at = e.lineno - 1
            # a comma that is missing belongs at the end of the line before
            begins = text.splitlines()[at].lstrip()[:1] if at < len(lines) else ""
            if e.msg.startswith("Expecting ',' delimiter") and begins and begins in '"{[' and at and lines[at - 1].rstrip()[-1:] not in ",{[":  # fmt: skip
                lines[at - 1] += ","
                continue
            if at >= len(lines) or len(lines) < 3:
                return {}
            del lines[at]
    return {}


def draft(brief, say, lang="Thai", more=""):
    """(a record, what the model wrote that is no word of the library). say: text to text."""
    brief = " ".join(str(brief).split())
    if not 10 <= len(brief) <= 5000:
        raise Wrong("brief: 10 to 5000 letters: who it is, for what story")
    dims = words.terms()["dimensions"]
    prompt = DRAFT.format(
        brief=brief, lang=lang, more=f"- {more}\n" if more else "",
        terms="\n".join(f"  {d}: {', '.join(dims[d]['terms'])}" for d in ASKED),
        kinds=", ".join(beings.KINDS), outfits=", ".join(clothes.OUTFITS),
        texts=", ".join(f'"{k}": ""' for k in TEXT), lists=", ".join(f'"{k}": [""]' for k in LISTS),
        tags=", ".join(f'"{d}": [""]' for d in ASKED),
    )  # fmt: skip
    got = {}
    for again in (
        "",
        "\n\nEvery text in one line, between double quotes, no quotes inside it.",
    ):
        got = json_in(say(prompt + again))
        if got.get("name"):
            break
    if not got.get("name"):
        raise Wrong("the language model gave no character: write more in the brief and run it again")  # fmt: skip
    return cleaned(got, brief)


def cleaned(got, brief):
    """Of what a model answered, only what the library knows."""
    odd, dims = [], words.terms()["dimensions"]
    out = {"name": str(got["name"]).strip(), "brief": brief, "tags": {}}
    if isinstance(got.get("name_en"), str) and words.slug(got["name_en"]):
        out["name_en"] = got["name_en"].strip()
    for k in TEXT:
        if isinstance(got.get(k), str) and got[k].strip():
            out[k] = got[k].strip()
    for k in LISTS:
        v = [got[k]] if isinstance(got.get(k), str) else got.get(k)
        v = [str(x).strip() for x in v if isinstance(x, str) and x.strip()] if isinstance(v, list) else []  # fmt: skip
        if v:
            out[k] = list(dict.fromkeys(v))[:8]
    tags = got.get("tags") if isinstance(got.get("tags"), dict) else {}
    for d in ASKED:
        v = tags.get(d) or []
        ids = []
        for w in v if isinstance(v, list) else [v]:
            hit = words.find(w, d)
            if hit:
                ids.append(hit[0][1])
            elif str(w).strip():
                odd.append(f"{d}: {w}")
        ids = list(dict.fromkeys(ids))[: 1 if dims[d]["one"] else 4]
        if ids:
            out["tags"][d] = ids
    # a style that the library does not draw stands only when the brief asked for it
    painted = rules.book()["made"]["style"]["painted"]
    if styles := out["tags"].pop("style", []):
        kept = [t for t in styles if t not in painted or t.replace("-", " ") in brief.lower()]  # fmt: skip
        out["tags"]["style"] = kept or ["cartoon"]
    kind = str(got.get("being", "")).strip().lower()
    kind = beings.LIKE.get(kind, kind)
    look = {}
    if kind in beings.KINDS and kind != "human":
        look["being"] = {"kind": kind}
    elif kind and kind != "human":
        odd.append(f"being: {kind}")
    if got.get("outfit") in clothes.OUTFITS:
        look["outfit"] = got["outfit"]
    colours = got.get("palette") if isinstance(got.get("palette"), dict) else {}
    colours = {k: v.lower() for k, v in colours.items() if isinstance(v, str) and re.fullmatch(r"#[0-9a-fA-F]{6}", v)}  # fmt: skip
    if colours:
        out["palette"] = colours
        if "being" in look:
            look["being"] |= {a: colours[b] for a, b in (("color", "main"), ("second", "second")) if b in colours}  # fmt: skip
        elif "main" in colours:
            look["skin"] = colours["main"]
    if look:
        out["look"] = look
    tall = got.get("height_cm")
    if isinstance(tall, int | float) and not isinstance(tall, bool) and 1 <= tall <= 100000:  # fmt: skip
        out["anatomy"] = {"height_cm": tall}
    if isinstance(got.get("voice"), str) and got["voice"].strip():
        out["voice"] = {"about": got["voice"].strip()}
    out["rights"] = {"made_by": "AI draft, not yet approved by a person", "commercial": "ask", "ai": {"used": True, "tools": [MODEL]}}  # fmt: skip
    return drawable(out, odd), odd


def drawable(c, odd):
    """What cannot be drawn is taken out piece by piece, so that a draft always has a picture."""
    for part in ("outfit", "being", "skin", None):
        try:
            looks.recipe(c)
            return c
        except Wrong as e:
            if part is None:
                raise
            if c.get("look", {}).pop(part, None) is not None:
                odd.append(f"look.{part}: {e}")
    return c


# ---------- tags from words ----------


def tag_ideas(c):
    """{dimension: [terms]} that the texts of a record speak of and its tags do not have."""
    import prod_character_store as cs

    said = cs.plain(cs.text_of({k: v for k, v in c.items() if k in (*TEXT, *LISTS, "name", "name_en", "also", "brief", "voice")}))  # fmt: skip
    latin = set(re.findall(r"[a-z][a-z-]+", said))
    book, out = words.terms(), {}
    for d, spec in book["dimensions"].items():
        have = c.get("tags", {}).get(d, [])
        if spec["one"] and have:
            continue
        for t, row in spec["terms"].items():
            names = {t, row["name"].lower(), row["th"].lower(), *(x.lower() for x in book["more"].get(t, []))}  # fmt: skip
            # Thai runs on without spaces: only words long enough not to be a part of another
            hit = any((n in latin or (" " in n and n in said)) if n.isascii() else len(n) >= 4 and n in said for n in names)  # fmt: skip
            if hit and t not in have:
                out.setdefault(d, []).append(t)
    body = beings.KINDS.get(c.get("look", {}).get("being", {}).get("kind"), {}) if isinstance(c.get("look", {}).get("being"), dict) else {}  # fmt: skip
    if body and not c.get("tags", {}).get("structure"):
        back = {v: k for k, v in reversed(beings.STRUCTURE.items())}
        if t := back.get(body.get("under", "two")):
            out["structure"] = list(dict.fromkeys([t, *out.get("structure", [])]))
    return out


# ---------- other looks of the same one ----------


def turned(hex_, by, light=0.0):
    r, g, b = (int(hex_[i : i + 2], 16) / 255 for i in (1, 3, 5))
    h, l_, s = colorsys.rgb_to_hls(r, g, b)
    r, g, b = colorsys.hls_to_rgb((h + by) % 1, min(0.95, max(0.05, l_ + light)), s)
    return f"#{round(r * 255):02x}{round(g * 255):02x}{round(b * 255):02x}"


def ideas(c, n=4):
    """n other looks as variants idea-1..: other colours, clothes, build and size. The same record gives the
    same ones."""
    if not 1 <= n <= 12:
        raise Wrong("ideas: 1 to 12")
    r = looks.recipe(c)
    g = r["given"]
    start = {}
    if "being" in g:
        b = r["look"]["being"]
        start = {k: "#" + "".join(f"{int(x):02x}" for x in b[k]) for k in ("color", "second", "dark")}  # fmt: skip
        fits = [o for o in clothes.OUTFITS if can_wear(c, o)]
    else:
        fits = list(clothes.OUTFITS)
    mine = g.get("outfit")
    fits = [o for o in fits if o != mine]
    out = {}
    for i in range(n):
        by = (i + 1) / (n + 1)
        look = {}
        if start:
            look["being"] = {**(g["being"] if isinstance(g["being"], dict) else {"kind": g["being"]}), "color": turned(start["color"], by), "second": start["second"], "dark": turned(start["dark"], by), "size": round(0.85 + 0.15 * (i % 3), 2)}  # fmt: skip
        else:
            look["body"] = ("adult", "tall", "big", "teen")[i % 4]
        if fits:
            look["outfit"] = fits[(i * 7 + 3) % len(fits)]
        change = {"look": look}
        if c.get("palette") and start:
            change["palette"] = {k: turned(v, by) for k, v in c["palette"].items()}
        out[f"idea-{i + 1}"] = {"kind": "form", "about": f"แบบที่ {i + 1}: {look.get('outfit', 'เปลี่ยนสี')}", "changes": change}  # fmt: skip
    return out


def can_wear(c, outfit):
    one = copy.deepcopy(c)
    one["look"] = {**c.get("look", {}), "outfit": outfit}
    try:
        looks.recipe(one)
        return True
    except Wrong:
        return False


# ---------- do the pictures fit the record ----------


def lab(rgb):
    import numpy as np

    v = np.asarray(rgb, float) / 255
    v = np.where(v > 0.04045, ((v + 0.055) / 1.055) ** 2.4, v / 12.92)
    xyz = v @ np.array([[0.4124, 0.2126, 0.0193], [0.3576, 0.7152, 0.1192], [0.1805, 0.0722, 0.9505]]) / (0.9505, 1.0, 1.089)  # fmt: skip
    f = np.where(xyz > 0.008856, np.cbrt(xyz), 7.787 * xyz + 16 / 116)
    return np.stack([116 * f[..., 1] - 16, 500 * (f[..., 0] - f[..., 1]), 200 * (f[..., 1] - f[..., 2])], -1)  # fmt: skip


def figure(file):
    """(its pixels as Lab, how wide it is for its height) of what stands out from the ground of a picture."""
    import numpy as np
    from PIL import Image

    with Image.open(file) as im:
        im = im.convert("RGBA")
        im.thumbnail((320, 320))
        a = np.asarray(im)
    if (a[..., 3] < 128).mean() > 0.05:
        on = a[..., 3] > 128
    else:
        edge = np.concatenate([a[0, :, :3], a[-1, :, :3], a[:, 0, :3], a[:, -1, :3]])
        on = np.linalg.norm(lab(a[..., :3]) - lab(np.median(edge, axis=0)), axis=-1) > 12  # fmt: skip
    if on.mean() < 0.01:
        return None, 0
    ys, xs = np.where(on)
    return lab(a[..., :3][on]), (np.ptp(xs) + 1) / (np.ptp(ys) + 1)


def shares(pixels, colours):
    """How much of a figure each colour is the nearest of, and how much has none near it."""
    import numpy as np

    far = np.linalg.norm(pixels[:, None, 1:] - lab(np.array(colours))[None, :, 1:], axis=-1)  # without the light  # fmt: skip
    near, best = far.argmin(1), far.min(1)
    return [float(((near == i) & (best < 22)).mean()) for i in range(len(colours))], float((best >= 30).mean())  # fmt: skip


def fit(store, c, assets):
    """[(name, what is wrong)] of pictures against the colours of the record and against its own front view."""
    import prod_character_build as build

    def before(a):
        """How wide the same view was when it was drawn from the record: an earlier version of this file."""
        for v in range(a["version"] - 1, 0, -1):
            old = store.asset(a["asset"], v)
            if old["source"].get("tool") == build.TOOL and rules.shown_by(store, c, old) == rules.drawn(c):  # fmt: skip
                return figure(old["path"])[1]
        return None

    bad, recipe = [], looks.recipe(c)
    # the palette, and what it is drawn with where the look says something else (in a project)
    colours = {
        **build.colours_of(c, recipe),
        **{f"drawn {k}": v for k, v in build.colours_of({}, recipe).items()},
    }
    rgb = [[int(v[i : i + 2], 16) for i in (1, 3, 5)] for v in colours.values()]
    own = {a["label"]: a for a in assets if a["kind"] == "turnaround" and a["label"] in looks.VIEWS}  # fmt: skip
    shape = {}
    for view, a in own.items():
        px, wide = figure(a["path"])
        if px is None:
            bad.append((a["name"], "nothing to see in it"))
            continue
        shape[view] = wide
    for a in assets:
        if a["mime"] not in ("image/png", "image/jpeg", "image/webp") or a["source"].get("tool") == build.TOOL:  # fmt: skip
            continue  # what is drawn from the record fits it
        if a["kind"] not in ("concept", "turnaround", "sprites", "other", "costumes", "poses"):  # fmt: skip
            continue
        px, wide = figure(a["path"])
        if px is None:
            bad.append((a["name"], "nothing to see in it"))
            continue
        have, strange = shares(px, rgb)
        if strange > 0.35:
            bad.append((a["name"], f"{strange:.0%} of it has colours that are not in the palette"))  # fmt: skip
        elif have and have[0] < 0.02 and max(have) < 0.5:
            bad.append((a["name"], f"the main colour {next(iter(colours.values()))} is missing"))  # fmt: skip
        ref = before(a) if a["kind"] == "turnaround" else None
        # from the back it is as wide as from the front, from the side it is not
        if not ref and (a["label"] == "back" or a["label"] not in looks.VIEWS):
            ref = shape.get("front")
        if ref and a["kind"] == "turnaround" and abs(wide / ref - 1) > 0.25:
            bad.append((a["name"], f"proportions differ: {wide:.2f} wide for its height, the sheet says {ref:.2f}"))  # fmt: skip
    return bad


def opens(a):
    """What is wrong with a file itself, '' when it is whole."""
    from PIL import Image

    p, end = pathlib.Path(a["path"]), a["name"].rsplit(".", 1)[-1].lower()
    try:
        if end in ("png", "jpg", "jpeg", "webp"):
            with Image.open(p) as im:
                n = getattr(im, "n_frames", 1)
                im.load()
                if max(im.size) < 128:
                    return f"only {im.width}x{im.height}"
                if a["kind"].startswith("anim_") and end == "webp" and n < 2:
                    return "does not move"
        elif end == "json":
            got = json.loads(p.read_text("utf-8"))
            if a["kind"] == "sprites":
                s = got["meta"]["size"]
                rows = got["frames"]  # a table, or a list as some programs write it
                for n, f in rows.items() if isinstance(rows, dict) else enumerate(rows):
                    r = f["frame"]
                    if r["x"] + r["w"] > s["w"] or r["y"] + r["h"] > s["h"]:
                        return f"frame {n} is outside of the picture"
        elif end == "zip":
            with zipfile.ZipFile(p) as z:
                if hurt := z.testzip():
                    return f"{hurt} is damaged"
        elif end == "glb":
            g = glb(p)
            if not g.get("meshes"):
                return "no mesh in it"
            if a["kind"] == "rig" and not g.get("skins"):
                return "no bones in it"
            if a["kind"] == "blend_shapes" and not any(q.get("targets") for m in g["meshes"] for q in m["primitives"]):  # fmt: skip
                return "no blend shapes in it"
    except (OSError, ValueError, KeyError, TypeError, AttributeError, zipfile.BadZipFile, SyntaxError) as e:  # fmt: skip
        return f"does not open: {e}"
    return ""


def glb(p):
    """The JSON of a .glb."""
    b = pathlib.Path(p).read_bytes()
    if b[:4] != b"glTF" or int.from_bytes(b[8:12], "little") != len(b):
        raise ValueError("not a whole .glb")
    return json.loads(b[20 : 20 + int.from_bytes(b[12:16], "little")])


def check(store, ref):
    """Looks at every file and writes down what is wrong with it, for the step Quality Validation."""
    import prod_character_build as build

    c = store.get(ref)
    files = [a for a in store.assets(ref) if a["status"] != "rejected"]
    bad = [f"{a['name']}: {w}" for a in files if (w := opens(a))]
    whole = [a for a in files if not opens(a)] if bad else files
    own = [a for a in whole if a["character"] == c["slug"]]
    there = {p["project"] for p in c.get("projects", [])}
    for v, p in sorted({(a["variant"], a["project"]) for a in own}):
        if v and v not in c.get("variants", {}) or p and p not in there:
            continue
        as_it_is = store.get(ref, variant=v or None, project=p or None)
        bad += [f"{n}: {w}" for n, w in fit(store, as_it_is, [a for a in own if (a["variant"], a["project"]) == (v, p)])]  # fmt: skip
    names = {a["name"] for a in files}
    for a in own:
        if a["kind"] == "sprites" and a["name"].endswith(".json") and a["source"].get("tool") == build.TOOL:  # fmt: skip
            image = json.loads(pathlib.Path(a["path"]).read_text("utf-8")).get("meta", {}).get("image")  # fmt: skip
            if image not in names:
                bad.append(f"{a['name']}: shows {image}, which is not the newest sheet")
    if not files:
        bad.append("no files yet")
    store.note(
        ref,
        "checked",
        version=c["version"],
        files=len(files),
        seen=rules.seen(files),
        bad=bad,
    )
    return {"character": c["slug"], "version": c["version"], "files": len(files), "bad": bad}  # fmt: skip


# ---------- tasks ----------

SOURCE = "character-library"
HUB = ".local/share/bookchaowalit/hub/infra/scripts/agent"


def task_store():
    """The task service, the way the other jobs on WSL reach it: the key is there for this one run only."""
    folder = pathlib.Path.home() / HUB
    if not (folder / "agent_task_queue.py").is_file():
        raise Wrong("tasks: only on WSL, where the hub is")
    sys.path.insert(0, str(folder))
    import agent_task_queue

    name = agent_task_queue.TOKEN  # what the key is called, never the key
    if not os.environ.get(name):
        if os.environ.get("CHARACTER_ASKED"):
            raise Wrong("tasks: the key of the task service did not come")
        secret = str(pathlib.Path.home() / ".local/bin/secret")
        os.environ["CHARACTER_ASKED"] = "1"
        sys.stdout.flush()
        os.execv(secret, [secret, "run", "--from", f"/empire-platform:{name}", "--", sys.executable, str(pathlib.Path(__file__).with_name("prod_character.py")), *sys.argv[1:]])  # fmt: skip
    return agent_task_queue._store()


def tasks(store, ref, project=None, work=None, goal="", send=False, service=None):
    """One task for each open step, and the ones whose step is done are closed. Without send only the plan."""
    p = rules.progress(store, ref, project, work)
    c = store.get(ref)
    out, service = [], (service or task_store()) if send else None
    for i, s in enumerate(p["steps"], 1):
        key = ".".join(
            x
            for x in (
                c["slug"],
                project and f"@{project}",
                p["work"] and f"+{p['work']}",
                s["id"],
            )
            if x
        )
        title = f"ตัวละคร {c['name']}: {i}. {s['th']}" + (f" ({' / '.join(x for x in (project, p['work']) if x)})" if project or p["work"] else "")  # fmt: skip
        row = {"step": s["id"], "title": title, "state": s["state"], "do": "nothing", "task": None}  # fmt: skip
        old = service.find_external(SOURCE, key) if service else None
        if s["state"] == "open":
            row["do"] = "keep" if old else "make"
            if service:
                body = {"title": title, "description": "\n".join([f"คลังตัวละคร {c['slug']} ({p['work'] or 'ยังไม่ระบุงาน'})", *(f"- {x}" for x in s["open"]), f"ดูความคืบหน้า: prod character show {c['slug']}"]), "project": "Character Library", "category": "creative", "priority": 3, "tags": ["creative", SOURCE, *([f"goal:{goal}"] if goal else [])]}  # fmt: skip
                if old and old["status"] == "done":
                    body["status"] = "todo"
                _how, row["task"] = service.upsert_external(SOURCE, key, body)
        elif old and old["status"] not in ("done", "cancelled"):
            row["do"], row["task"] = "close", old["id"]
            service.complete(old["id"])
        out.append(row)
    if send:
        store.note(ref, "tasks", project=project or "", tasks={r["step"]: r["task"] for r in out if r["task"]})  # fmt: skip
    return out
