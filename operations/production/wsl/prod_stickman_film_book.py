"""FILM=1 of prod ai stickman: the film library (prod_stickman_film_names.py) as a book, library.html: every
technique with a picture or a short clip of our own character, what it feels like, when to use it and what to
write in stickman.yaml, and a shot builder. FILM=move makes one group of it only.

The character, the look and the place are the ones of the stickman.yaml in the project."""

import base64
import collections
import html
import io
import json
import os
import pathlib
import tempfile
import time

import prod_stickman_film as film
import prod_stickman_film_names as names

KEEP = ("style", "look", "character", "friend", "third", "place")
SIZE, FPS, AT_ONCE = "540x960", 12, 4
FRIEND = {"do": "wave", "friend": "talk"}
TALK = {"do": "talk", "friend": "listen"}
WALK = ("track", "lag", "steadicam", "gimbal", "reveal")

# how an entry that is not a word for film: is shown: [shot], [change into it]
A, B = {"do": "stand"}, {"do": "wave", "place": {"kind": "cafe"}}
ROOM = {"place": {"kind": "room"}}


def views(*rows):
    return [{"use": u, "at": at, "blend": b} if at else u for u, at, b in rows]


FLOW = views(
    ("Wide Shot", 0, 0), ("Medium Shot", 0.9, 0.8), ("Close-up · Profile", 1.9, 0.8)
)
ON_CUT = views(("Full Shot", 0, 0), ("Medium Close-up · Three-quarter Front", 1.0, 0))
SHOWN = {
    "Point of View": [{"friend": "talk", "pov": {"hands": {"hold": "cup"}}}],
    "Subjective Shot": [{"friend": "wave", "pov": {"hands": "wave"}}],
    "First-person Camera": [{"friend": "listen", "pov": {"hands": "point"}}],
    "First-person Game Camera": [
        {"friend": "wave", "pov": {"come": 1.5, "hands": {"hold": "phone"}}}
    ],
    "Crowd Shot": [{"crowd": 40, "camera": "crowd", "do": "stand"}],
    "Pattern and Repetition": [
        {
            "crowd": {"count": 40, "as": "grid"},
            "place": {"kind": "studio"},
            "do": "stand",
        }
    ],
    "Juxtaposition": [{"split": [{"do": "dance"}, {"do": "sleep", **ROOM}]}],
    "Split Screen": [
        {"split": [{"do": "wave"}, {"do": "sit", "place": {"kind": "cafe"}}]}
    ],
    "Parallel Editing": [{"split": [{"do": "run"}, {"do": "sit", **ROOM}]}],
    "Long Take": [{"do": "wave", "film": FLOW, "seconds": 3}],
    "One-shot Sequence": [{"do": "wave", "film": FLOW, "seconds": 3}],
    "Plan-séquence": [
        {
            **TALK,
            "seconds": 3,
            "film": views(
                ("Two Shot", 0, 0),
                ("Over the Shoulder", 0.8, 0.8),
                ("Close-up · Profile", 1.9, 0.9),
            ),
        }
    ],
    "Camera Blocking": [{"do": "wave", "film": FLOW, "seconds": 3}],
    "Keyframed Camera": [{"do": "wave", "film": FLOW, "seconds": 3}],
    "Spline Camera": [{"do": "wave", "film": FLOW, "seconds": 3}],
    "Camera Blend": [{"do": "wave", "film": FLOW, "seconds": 3}],
    "Match on Action": [{"do": "jump", "film": ON_CUT}],
    "Overlapping Action": [{"do": "jump", "film": ON_CUT}],
    "Cut on Action": [{"do": "jump", "film": ON_CUT}],
    "Eyeline Match": [
        {"do": "stand", "film": "Close-up"},
        {**TALK, "film": "Reaction Shot"},
    ],
    "Actor Blocking": [{"do": "walk", "film": "Full Shot · Tracking Shot"}],
    "Motivated Camera Movement": [{"do": "walk", "film": "Tracking Shot"}],
    "Unmotivated Camera Movement": [{"do": "stand", "film": "Arc Shot"}],
    "Camera Rig": [{"do": "wave", "film": "Dolly In · Arc Shot · Handheld"}],
    "Target Camera": [{"do": "walk", "film": "Full Shot · Tracking Shot"}],
    "Match Cut": [
        {"do": "wave", "film": "Medium Shot"},
        {"do": "wave", "film": "Medium Shot", **ROOM},
    ],
    "Graphic Match": [
        {"do": "stand", "film": "Close-up"},
        {"do": "stand", "film": "Close-up", **ROOM},
    ],
    "Action Match": [
        {"do": "jump", "film": "Full Shot"},
        {"do": "jump", "film": "Full Shot", **ROOM},
    ],
    "Montage": [
        {"seconds": 0.7, "do": d, "film": f, "place": {"kind": p}}
        for d, f, p in (
            ("run", "Tracking Shot", "park"),
            ("type", "Medium Shot", "office"),
            ("jump", "Low Angle", "street"),
            ("dance", "Full Shot", "room"),
        )
    ],
    "Cross-cutting": [
        {"seconds": 0.7, **s}
        for s in (
            {"do": "run", "film": "Tracking Shot"},
            {"do": "sit", "film": "Medium Shot", **ROOM},
            {"do": "run", "film": "Close-up · Tracking Shot"},
            {"do": "sit", "film": "Close-up", **ROOM},
        )
    ],
    "S-curve Composition": [
        {"do": "wave", "film": "S-curve Composition", "place": {"kind": "curve"}}
    ],
    "Morph": [
        {
            "do": "wave",
            "film": "Full Shot",
            "seconds": 3,
            "morph": [
                {"into": {"body": "child"}},
                {"into": {"body": "adult", "outfit": "suit"}, "by": "sweep"},
            ],
        }
    ],
    "Match Move Transition": [
        {"do": "stand", "film": "Dolly In"},
        {
            "do": "wave",
            "film": "Dolly In",
            "transition": "whip",
            "place": {"kind": "cafe"},
        },
    ],
}
STILL = ("angle", "size", "side", "type", "lens", "focus", "frame", "light", "special", "cover", "virtual")  # fmt: skip

STEPS = (
    ("พื้นฐาน", "Wide Shot, Medium Shot, Close-up, Eye Level, Low Angle, High Angle, Rule of Thirds, Static Shot"),
    ("เริ่มขยับ", "Pan Left, Tilt Up, Dolly In, Tracking Shot, Handheld, Rack Focus, Over-the-Shoulder"),
    ("เล่าเรื่องด้วยแสง", "Three-point Lighting, Low Key Lighting, High Key Lighting, Rim Light, Silhouette Shot"),
    ("ตัดต่อให้ลื่น", "Match Cut, Cut on Action, J Cut, L Cut, Shot/Reverse Shot, 180-degree Rule"),
    ("ขั้นสูง", "Dolly Zoom, Orbit, Bullet Time, Long Take, Split Diopter, Speed Ramp, Hidden Cut"),
)  # fmt: skip


def example(row):
    """The shots that show an entry, or [] when nothing can be shown."""
    name, how = row["name"], row["how"]
    if name in SHOWN:
        return SHOWN[name]
    if how.startswith("@ transition:"):
        kind = how.split(":")[1].strip()
        return [{**A, "seconds": 1, "film": "Medium Shot"}, {**B, "seconds": 1.2, "film": "Medium Shot", "transition": kind}]  # fmt: skip
    if how[0] in "@>=-":
        return []
    part = film.parts_of(how)
    moves = {m["kind"] if isinstance(m, dict) else m for m in _list(part.get("move"))}
    shot = {"film": name, "do": "wave"}
    if moves & {"mounted"}:
        shot.update({"do": "stand", "ride": "car", "place": {"kind": "road"}})
    elif moves & set(WALK) or name in ("Walking Room", "Side-scrolling Camera"):
        shot["do"] = "walk"
    elif part.get("time"):
        shot.update({"do": "jump", "film": f"{name} · Full Shot", "seconds": 2.4})
    elif row["group"] in ("size", "light"):
        shot["do"] = "stand"
    if name in ("Three Shot", "Group Shot"):
        shot.update({**TALK, "third": "listen"})
    elif part.get("cover"):
        shot.update({**TALK, "seconds": 4})
    elif part.get("over") or part.get("past") or part.get("on") in ("both", "friend") or part.get("focus") in ("rack", "diopter") or name in ("Triangular Composition", "Visual Balance"):  # fmt: skip
        shot.update(TALK)
        if part.get("focus") in ("rack", "diopter"):
            shot["film"] = f"{name} · Over the Shoulder"
    return [shot]


def _list(v):
    return v if isinstance(v, list) else [v] if v else []


def moves_in(shots, rows):
    """Is it seen only when it moves?"""
    if "morph" in shots[0]:
        return True
    if len(shots) > 1 or not isinstance(shots[0].get("film"), str):
        return bool(shots[0].get("film")) or len(shots) > 1 or "pov" in shots[0]  # fmt: skip
    how = " ".join(rows[n.strip()]["how"] for n in shots[0]["film"].split("·") if n.strip() in rows)  # fmt: skip
    part = film.parts_of(how) if how and how[0] not in "@>=-" else {}
    kinds = set(_list(part.get("move"))) - {"static"}
    return bool(kinds or part.get("time") or part.get("cover") or part.get("focus") in ("rack", "pull", "reveal", "breathe"))  # fmt: skip


def written(row, shots):
    """What to write in stickman.yaml."""
    how = row["how"]
    if how.startswith("@"):
        return how[1:].strip()
    if how[0] in ">=-":
        return ""
    place = "\nplace: {kind: curve}" if "s_curve" in how else ""
    return f'film: "{row["name"]}"{place}'


def picture(frames, moving):
    out = io.BytesIO()
    if moving:
        frames[0].save(out, "WEBP", save_all=True, append_images=frames[1:], duration=round(1000 / FPS), loop=0, quality=46, method=4)  # fmt: skip
    else:
        frames[0].save(out, "WEBP", quality=74, method=5)
    return "data:image/webp;base64," + base64.b64encode(out.getvalue()).decode()


def shown(sm, story, shots, moving, tmp):
    """The pictures of an example."""
    from PIL import Image

    data = {
        **story,
        "shots": {f"s{i}": {"seconds": 2, **s} for i, s in enumerate(shots)},
    }
    spec = sm.read_story(data, pathlib.Path(tmp))
    sm.hear(spec, pathlib.Path(tmp), pathlib.Path(tmp))
    spec.update(samples=12, quality=0.5)
    out = []
    for i, n in enumerate(spec["shots"]):
        folder = pathlib.Path(tmp, n)
        folder.mkdir()
        last = sm.frames_of(spec["shots"][n], FPS)
        only = None if moving else [max(1, round(last * 0.6))]
        sm.rendered(spec, n, folder, n, only=only)
        out.append(
            (spec["shots"][n].get("transition") if i else None, last / FPS, folder)
        )
    if moving and any(t for t, *_ in out):  # as the story is put together
        rows, begin = [], 0.0
        for change, long, _f in out:
            rows.append((begin, change or "none"))
            begin += long
        inputs = [
            x for *_, f in out for x in ("-framerate", FPS, "-i", f"{f}/%04d.png")
        ]
        into = pathlib.Path(tmp, "joined")
        into.mkdir()
        sm.ps.ffmpeg(*inputs, "-filter_complex", sm.cards.joined(rows, FPS), "-map", "[clip]", f"{into}/%04d.png")  # fmt: skip
        files = sorted(into.glob("*.png"))
    else:
        files = [p for *_, f in out for p in sorted(f.glob("*.png"))]
    got = []
    for f in files:
        with Image.open(f) as im:
            got.append(im.convert("RGB").copy())
    return got


def page(rows, seen, title):
    groups = collections.OrderedDict((g, []) for g in names.GROUPS)
    for r in rows:
        groups[r["group"]].append(r)
    e = html.escape
    parts, nav = [], []
    for g, them in groups.items():
        if not them:
            continue
        nav.append(f'<a href="#{g}">{e(names.GROUPS[g])} <b>{len(them)}</b></a>')
        cards = []
        for r in them:
            how, write = r["how"], written(r, None)
            media = f'<img loading="lazy" alt="{e(r["name"])}" src="{seen[r["name"]]}">' if seen.get(r["name"]) else ""  # fmt: skip
            note = {"=": "วิธีเขียนช็อต", ">": "ใช้เครื่องมืออื่น", "-": "ไม่เข้ากับตัวการ์ตูน"}.get(
                how[0]
            )
            also = f"<i>{e(', '.join(r['also']))}</i>" if r["also"] else ""
            tail = f"<code>{e(write)}</code>" if write else f'<p class="n n{ {"=": 1, ">": 2, "-": 3}[how[0]]}"><b>{note}</b> {e(how[1:].strip())}</p>'  # fmt: skip
            cards.append(f'<article data-s="{e((r["name"] + " " + r["thai"] + " " + " ".join(r["also"])).lower())}">{media}<h3>{e(r["thai"])}</h3><h4>{e(r["name"])}</h4>{also}<p>{e(r["use"])}</p>{tail}</article>')  # fmt: skip
        parts.append(f'<section id="{g}"><h2>{e(names.GROUPS[g])}</h2><div class="g">{"".join(cards)}</div></section>')  # fmt: skip
    build = {k: [[r["name"], r["thai"]] for r in rows if r["group"] == k and r["how"][0] not in "@>=-"] for k in ("size", "angle", "side", "move", "lens", "focus", "light", "frame")}  # fmt: skip
    steps = "".join(f"<li><b>{e(a)}</b> {e(b)}</li>" for a, b in STEPS)
    return PAGE.replace("{{title}}", e(title)).replace("{{nav}}", "".join(nav)).replace("{{steps}}", steps).replace("{{body}}", "".join(parts)).replace("{{build}}", json.dumps(build, ensure_ascii=False).replace("</", "<\\/")).replace("{{groups}}", json.dumps(names.GROUPS, ensure_ascii=False)).replace("{{count}}", str(len(rows)))  # fmt: skip


PAGE = """<!DOCTYPE html>
<html lang="th"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{{title}}</title><style>
:root{--ink:#1d2430;--soft:#5b6575;--line:#dfe3ea;--bg:#f6f7f9;--card:#fff;--mark:#1f5fbf}
*{box-sizing:border-box}html{scroll-behavior:smooth}
body{margin:0;background:var(--bg);color:var(--ink);font:16px/1.6 "Sukhumvit Set","Noto Sans Thai","Leelawadee UI",Thonburi,sans-serif}
header,main{max-width:1200px;margin:auto;padding:20px 16px}h1{font-size:28px;line-height:1.35;margin:0 0 6px}h2{font-size:22px;margin:36px 0 12px}
nav{position:sticky;top:0;z-index:2;background:var(--bg);border-bottom:1px solid var(--line)}
nav div{max-width:1200px;margin:auto;padding:10px 16px;display:flex;gap:8px;overflow-x:auto}
nav a{white-space:nowrap;color:var(--ink);text-decoration:none;padding:6px 12px;border:1px solid var(--line);border-radius:8px;background:var(--card);font-size:14px}nav b{color:var(--soft);font-weight:400}
input,select{font:inherit;padding:9px 10px;border:1px solid #aab2bf;border-radius:8px;background:var(--card);color:var(--ink);width:100%;min-height:44px}
.b{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:16px;margin-top:16px}.b h2{margin:0 0 10px;font-size:18px}
.f{display:grid;grid-template-columns:repeat(auto-fill,minmax(210px,1fr));gap:10px}.f label{font-size:14px;color:var(--soft)}
.g{display:grid;grid-template-columns:repeat(auto-fill,minmax(210px,1fr));gap:14px}
article{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:12px;overflow:hidden}article img{display:block;width:100%;aspect-ratio:9/16;object-fit:cover;border-radius:8px;margin-bottom:10px;background:#e8ebf0}
h3{margin:0;font-size:17px;line-height:1.4}h4{margin:0;font-weight:500;font-size:14px;color:var(--soft)}article i{display:block;font-size:13px;color:var(--soft)}article p{margin:6px 0;font-size:15px}
code{display:block;background:#eef3fb;color:#173f7d;border-radius:6px;padding:6px 8px;white-space:pre-wrap;font:13px/1.5 ui-monospace,Menlo,monospace;overflow-wrap:anywhere}
.n{border-top:1px solid var(--line);padding-top:6px;font-size:14px!important;color:var(--soft)}.n b{color:var(--ink)}li{margin:4px 0}[hidden]{display:none!important}
:focus-visible{outline:3px solid var(--mark);outline-offset:2px}
@media(max-width:520px){.g{grid-template-columns:1fr 1fr;gap:10px}article{padding:8px}h3{font-size:15px}article p{font-size:14px}}
</style></head><body><header><h1>{{title}}</h1><p>{{count}} เทคนิค พร้อมภาพจากตัวละครของเรา ความรู้สึก และเวลาที่ควรใช้</p>
<label for="q">ค้นหา ไทยหรืออังกฤษ</label><input id="q" type="search" placeholder="เช่น มุมต่ำ หรือ dolly">
<div class="b"><h2>ประกอบช็อต</h2><div class="f" id="f"></div><p>วางบรรทัดนี้ในช็อตของ stickman.yaml</p><code id="o" aria-live="polite"></code></div>
<div class="b"><h2>ลำดับที่ควรฝึก</h2><ol>{{steps}}</ol></div></header>
<nav aria-label="หมวด"><div>{{nav}}</div></nav><main>{{body}}<p id="none" hidden>ไม่พบคำนี้ ลองคำที่สั้นลง</p></main><script>
const B={{build}},G={{groups}},f=document.getElementById("f"),o=document.getElementById("o");
for(const k in B){const l=document.createElement("label"),s=document.createElement("select");l.append(G[k],s);s.append(new Option("ไม่ระบุ",""));for(const[n,t]of B[k])s.append(new Option(t+" ("+n+")",n));f.append(l)}
function w(){const p=[...f.querySelectorAll("select")].map(s=>s.value).filter(Boolean);o.textContent=p.length?'film: "'+p.join(" · ")+'"':"เลือกอย่างน้อยหนึ่งช่อง"}f.addEventListener("change",w);w();
document.getElementById("q").addEventListener("input",e=>{const q=e.target.value.trim().toLowerCase();let n=0;for(const s of document.querySelectorAll("section")){let m=0;for(const a of s.querySelectorAll("article")){a.hidden=!a.dataset.s.includes(q);m+=!a.hidden}s.hidden=!m;n+=m}document.getElementById("none").hidden=n>0});
</script></body></html>
"""


def make(data, src, out, which):
    """library.html, and a list of what could not be shown."""
    from concurrent.futures import ThreadPoolExecutor

    import prod_stickman as sm

    if which not in ("1", *names.GROUPS):
        sm.fail(f"FILM: 1 for all of it, or one of {', '.join(names.GROUPS)}")
    story = {**{k: data[k] for k in KEEP if k in data}, "size": SIZE, "fps": FPS, "sounds": False}  # fmt: skip
    rows = [r for r in names.rows() if which in ("1", r["group"])]
    by = {r["name"]: r for r in names.rows()}
    keep = out / "examples"
    keep.mkdir(exist_ok=True)
    t0, failed = time.time(), []

    def one(item):
        i, r = item
        shots = example(r)
        if not shots:
            return r["name"], None
        moving = moves_in(shots, by)
        f = keep / f"{r['group']}-{film.plain(r['name']).replace(' ', '-').replace('/', '-')}.txt"  # fmt: skip
        key = json.dumps([film.VERSION, story, shots, moving, r["how"]], sort_keys=True, ensure_ascii=False)  # fmt: skip
        if f.exists() and f.read_text(encoding="utf-8").split("\n", 1)[0] == key:
            return r["name"], f.read_text(encoding="utf-8").split("\n", 1)[1]
        try:
            with tempfile.TemporaryDirectory(dir=out) as tmp:
                got = picture(shown(sm, story, shots, moving, tmp), moving)
        except SystemExit as e:
            failed.append(f"{r['name']}: {str(e)[-300:]}")
            return r["name"], None
        f.write_text(f"{key}\n{got}", encoding="utf-8")
        print(f"{i} of {len(rows)}: {r['name']}", flush=True)
        return r["name"], got

    with ThreadPoolExecutor(int(os.environ.get("AT_ONCE", AT_ONCE))) as pool:
        seen = dict(pool.map(one, enumerate(rows, 1)))
    (out / "library.html").write_text(page(rows, seen, "คลังมุมกล้องและเทคนิคภาพ"), encoding="utf-8")  # fmt: skip
    print(f"library.html: {len(rows)} techniques, {sum(map(bool, seen.values()))} with a picture, {time.time() - t0:.0f} s")  # fmt: skip
    if failed:
        sm.fail("no picture for:\n" + "\n".join(failed))
