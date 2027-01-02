"""COLORS=1 of prod ai stickman: how the whole story feels in colour, before it is rendered (a part of
prod_stickman.py).

  colors.jpg   the colour script: a strip of every shot's colours as long as the shot is, the moods of each
               person along the same line, then a picture of each shot (of each line in a talk) with its colours
  places.jpg   the set sheet: every place of the story, empty but for one person as a measure, in the light the
               story uses and in the other times of day it could have (a studio, a city from above and a
               map only as they are in their shot)
  colors.txt   the same in words, with the colour codes, and where colour and mood do not go together

It works from the story alone: voices that are not there yet do not matter."""

import itertools
import pathlib
import tempfile

import prod_stickman_check as checking

# what a mood is called, and how good it feels: 2 the best, -2 the worst
FEEL = {
    "calm": ("สงบ", 0.3),
    "happy": ("ดีใจ", 1.4),
    "sad": ("เศร้า", -1.5),
    "angry": ("โกรธ", -1.7),
    "worried": ("กังวล", -0.9),
    "shocked": ("ตกใจ", -0.6),
    "sleepy": ("ง่วง", -0.2),
    "excited": ("ตื่นเต้น", 1.8),
    "scared": ("กลัว", -1.5),
    "confused": ("งง", -0.5),
    "annoyed": ("รำคาญ", -1.0),
    "smug": ("ยิ้มเยาะ", 0.8),
    "shy": ("เขิน", 0.5),
    "bored": ("เบื่อ", -0.6),
    "love": ("รัก", 1.6),
    "evil": ("ร้าย", -1.6),
}
KIND = {
    "street": "ถนน", "room": "ห้อง", "office": "ออฟฟิศ", "cafe": "คาเฟ่", "studio": "ฉากสีพื้น",
    "city": "เมืองมุมสูง", "map": "แผนที่", "classroom": "ห้องเรียน", "hospital": "โรงพยาบาล",
    "market": "ตลาด", "shop": "ร้านค้า", "train": "รถไฟฟ้า", "beach": "ทะเล", "park": "สวน",
    "road": "ถนนใหญ่", "temple": "วัด", "curve": "ทางโค้ง", "kitchen": "ครัว", "gym": "ยิม", "bank": "ธนาคาร",
    "airport": "สนามบิน", "forest": "ป่า", "ruin_yard": "หน้าบ้านร้าง", "bus_stop": "ป้ายรถเมล์", "ruin": "ในบ้านร้าง", "doorstep": "หน้าประตูบ้านร้าง",
}  # fmt: skip
TIME = {"day": "กลางวัน", "dusk": "เย็น", "night": "กลางคืน"}
WEATHER = {"rain": "ฝนตก", "storm": "พายุ", "snow": "หิมะ", "wind": "ลมแรง"}
BARE = ("studio", "city", "map")  # nothing to walk around in: the shot itself shows it
LINES = {
    "me": "#2f7de1",
    "friend": "#d9467a",
    "third": "#168a5b",
}  # who has no name tag
SAME, SWING, FLAT = (
    6,
    1.5,
    12,
)  # how near the colours are, how far the moods, one light all through
GAP, INK, SOFT, PAPER = 24, (32, 34, 40), (90, 94, 104), (250, 249, 246)
WIDE, SET = 2000, (464, 290)  # the sheet, a picture of a place


# ---------- what the story says ----------


def halfway(line):
    return (line["at"] + line["end"]) / 2


def spot(place):
    """What makes two places one: a studio is only its colour."""
    return ("studio", *place["color"]) if place["kind"] == "studio" else checking.where(place)  # fmt: skip


def moments(spec):
    """[(shot, frame from 1, line or None)]: the middle of each shot, and of each line where two talk."""
    out = []
    for n, s in spec["shots"].items():
        last = max(2, int(s["seconds"] * spec["fps"]))
        middle = 0.95 if s.get("chart") else 0.5  # the bars have grown by then
        at = [(halfway(x), x) for x in s.get("lines") or []] or [(s["seconds"] * middle, None)]  # fmt: skip
        at = [(min(last, max(1, round(t * spec["fps"]) + 1)), x) for t, x in at]
        out += [(n, f, x) for f, x in sorted(at, key=lambda r: r[0])]
    return out


def feelings(spec, begin):
    """{who: [(from, to, mood)]} along the whole clip, a piece for each move."""
    out = {}
    for n, _half, there, _place in checking.scenes(spec):
        long = spec["shots"][n]["seconds"]
        for who, (_look, acts) in there.items():
            ends = [a["at"] for a in acts[1:]] + [long]
            for a, end in zip(acts, ends):
                row = out.setdefault(who, [])
                start = begin[n] + a["at"]
                if row and row[-1][2] == a["mood"] and abs(start - row[-1][1]) < 0.1:
                    row[-1] = (row[-1][0], begin[n] + end, a["mood"])
                else:
                    row.append((start, begin[n] + end, a["mood"]))
    return out


def feeling(felt, a, b):
    """How good it feels from a to b, over everybody there."""
    total = weight = 0
    for rows in felt.values():
        for start, end, mood in rows:
            part = min(end, b) - max(start, a)
            if part > 0:
                total, weight = total + part * FEEL[mood][1], weight + part
    return total / weight if weight else 0


def light(place):
    """The time and the weather of a place in words."""
    return " ".join(x for x in (TIME[place["time"]], WEATHER.get(place.get("weather"), "")) if x)  # fmt: skip


def names_of_places(series):
    """{spot: (name, about)} of the places that have a name."""
    import prod_stickman as sm
    import prod_stickman_series as library

    out = {}
    for n, p in (series or {}).get("places", {}).items():
        out[spot(sm.read_place(library.place(n, series, n), n))] = (n, p.get("about", ""))  # fmt: skip
    return out


def sets(spec, series=None):
    """[{name, about, shots, used: [place as it is used], more: [the same in the times it is not used]}]"""
    named, out = names_of_places(series), {}
    for n, half, _there, place in checking.scenes(spec):
        k, folder = spot(place), f"shot-{n}"
        if half is not None:
            folder += "/right" if half is spec["shots"][n]["split"][1] else "/left"
        name, about = named.get(k, (KIND[place["kind"]], ""))
        one = out.setdefault(k, {"name": name, "about": about, "shots": [], "used": []})
        if n not in one["shots"]:
            one["shots"].append(n)
        if all(light(place) != light(p) for p in one["used"]):
            one["used"].append({**place, "shot": n, "folder": folder})
    for one in out.values():
        first = {
            k: v
            for k, v in one["used"][0].items()
            if k not in ("weather", "shot", "folder")
        }
        have = {p["time"] for p in one["used"] if not p.get("weather")}
        one["more"] = [] if first["kind"] in BARE else [{**first, "time": t} for t in TIME if t not in have]  # fmt: skip
    return list(out.values())


def set_story(data, one):
    """A story that shows a place in each light, with one person as a measure."""
    keep = {k: data[k] for k in ("style", "look", "face", "backdrop") if k in data}
    if "look" in keep and not isinstance(keep["look"], str):
        keep["look"] = {k: v for k, v in keep["look"].items() if k != "samples"}
    who = {k: v for k, v in (data.get("character") or {}).items() if k != "tag"}
    shots = {}
    for i, place in enumerate(one["used"] + one["more"]):
        p = {k: v for k, v in place.items() if k in ("kind", "time", "seed", "weather")}
        shots[f"p{i}"] = {"seconds": 1, "do": "stand", "mood": "calm", "camera": "wide", "place": p}  # fmt: skip
    return {**keep, "character": who, "size": "960x600", "fps": 24, "quality": 0.5, "samples": 16, "shots": shots}  # fmt: skip


# ---------- colours ----------


def lab(rgb):
    """Colours as the eye tells them apart: [[L, a, b]] of [[r, g, b]] from 0 to 255."""
    import numpy as np

    c = np.asarray(rgb, float).reshape(-1, 3) / 255
    c = np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)
    xyz = c @ np.array([[0.4124, 0.2126, 0.0193], [0.3576, 0.7152, 0.1192], [0.1805, 0.0722, 0.9505]])  # fmt: skip
    xyz = xyz / np.array([0.9505, 1.0, 1.089])
    f = np.where(xyz > 0.008856, np.cbrt(xyz), 7.787 * xyz + 16 / 116)
    return np.stack([116 * f[:, 1] - 16, 500 * (f[:, 0] - f[:, 1]), 200 * (f[:, 1] - f[:, 2])], 1)  # fmt: skip


def apart(a, b):
    return float(((a - b) ** 2).sum() ** 0.5)


def differ(a, b):
    """How different two sets of colours look: how far each colour is from the nearest one on the
    other side, the large ones counting more. 0 is the same."""
    one, two = (lab([c for _s, c in x]) for x in (a, b))
    far = [[apart(p, q) for q in two] for p in one]
    there = sum(s * min(row) for (s, _c), row in zip(a, far))
    return (there + sum(s * min(col) for (s, _c), col in zip(b, zip(*far)))) / 2


def bright(shades):
    return sum(
        s * light for (s, _c), light in zip(shades, lab([c for _s, c in shades])[:, 0])
    )


def palette(im, most=5):
    """[(share, (r, g, b))] of a picture, the most first."""
    small = im.convert("RGB").resize((120, 120))
    few = small.quantize(16, kmeans=2)
    raw = few.getpalette()
    rows = sorted(((n, tuple(raw[i * 3 : i * 3 + 3])) for n, i in few.getcolors()), reverse=True)  # fmt: skip
    out = []
    for n, c in rows:
        near = next((x for x in out if apart(lab(c)[0], lab(x[1])[0]) < 12), None)
        if near:
            near[0] += n
        else:
            out.append([n, c])
    out = sorted(out, reverse=True)[:most]
    whole = sum(n for n, _c in out)
    return [(n / whole, c) for n, c in out]


def notes(rows):
    """Where colour and mood do not go together. rows: [(shot, its colours, how good it feels)]. What is
    said is measured; whether it is right for the story is for who looks at it."""
    out = []
    for (m, c, f), (n, d, g) in itertools.pairwise(rows):
        if abs(f - g) >= SWING and differ(c, d) < SAME:
            out.append(f"{m} ไป {n}: อารมณ์เปลี่ยนมาก แต่สีแทบไม่เปลี่ยน ลองเปลี่ยนเวลา อากาศ หรือสถานที่")  # fmt: skip
    if len(rows) > 2:
        lights = {n: bright(c) for n, c, _f in rows}
        if max(lights.values()) - min(lights.values()) < FLAT:
            out.append("ทุกช็อตสว่างพอ ๆ กัน ถ้าอยากให้ช่วงเศร้าหรือช่วงสำคัญเด่นขึ้น ลองใช้เวลาเย็นหรือกลางคืน")  # fmt: skip
        else:
            feels = {n: f for n, _c, f in rows}
            most, least = max(lights, key=lights.get), min(lights, key=lights.get)
            if feels[most] <= -1:
                out.append(f"{most}: อารมณ์แย่ แต่เป็นช็อตที่สว่างที่สุดในเรื่อง")
            if feels[least] >= 1:
                out.append(f"{least}: อารมณ์ดี แต่เป็นช็อตที่มืดที่สุดในเรื่อง")
    return out


def code(c):
    return "#{:02x}{:02x}{:02x}".format(*c)


# ---------- the sheets ----------


class Page:
    def __init__(self, high):
        import prod_layout as pl
        from PIL import Image, ImageDraw

        self.im = Image.new("RGB", (WIDE, high), PAPER)
        self.d, self.face = ImageDraw.Draw(self.im), pl.Face
        self.bold, self.plain = (
            pl.kanit("Kanit-Bold.ttf"),
            pl.kanit("Kanit-Regular.ttf"),
        )

    def write(self, x, y, text, size, bold=False, color=INK, room=None):
        """Words on the line y, smaller when there is no room for them; returns how wide they are."""
        font = self.bold if bold else self.plain
        face = self.face(font, size, None)
        while room and size > 13 and face.width(text) > room:
            size -= 1
            face = self.face(font, size, None)
        while room and len(text) > 1 and face.width(text) > room:
            text = text[:-2].rstrip() + "…"
        face.draw(self.d, x, y, text, color)
        return face.width(text)

    def colours(self, box, shades, across=True):
        """Colours beside each other (or on top of each other), each as large as its share."""
        x0, y0, x1, y1 = box
        at = x0 if across else y0
        for i, (share, c) in enumerate(shades):
            end = at + share * ((x1 - x0) if across else (y1 - y0))
            if i == len(shades) - 1:
                end = x1 if across else y1
            self.d.rectangle((at, y0, end, y1) if across else (x0, at, x1, end), fill=c)
            at = end


def free(taken, x, y, size):
    """The nearest line under y where words of that size cover no others."""
    while any(x < a + w + 6 and a < x + size + 6 and abs(y - b) < 23 for a, b, w in taken):  # fmt: skip
        y += 23
    return y


def in_rows(count, tall):
    """How many pictures stand in a row: as few places left empty as can be."""
    few, most = (5, 7) if tall else (3, 4)
    if count <= most:
        return max(4 if tall else 3, count)
    return min(range(most, few - 1, -1), key=lambda n: -count % n)


def script_sheet(spec, title, begin, total, shown, felt, called, remarks):
    """colors.jpg. shown: [{shot, title, words, picture, shades, from, to}]"""
    w, h = spec["size"]
    cols = in_rows(len(shown), h >= w)
    wide = (WIDE - GAP * (cols + 1)) // cols
    high = round(wide * h / w)
    card, rows = high + 204, -(-len(shown) // cols)
    strip, curve = (96, 246), (300, 520)
    top = curve[1] + 62
    page = Page(top + rows * card + 24 + len(remarks) * 38 + 30)
    page.write(GAP, 64, title, 42, True, room=WIDE - 2 * GAP)
    x_of = lambda t: GAP + (WIDE - 2 * GAP) * t / total  # noqa: E731
    for one in shown:
        page.colours((x_of(one["from"]), strip[0], x_of(one["to"]), strip[1]), one["shades"], False)  # fmt: skip
    middle, step = (curve[0] + curve[1]) / 2, (curve[1] - curve[0]) / 4.4
    page.d.line((GAP, middle, WIDE - GAP, middle), fill=(206, 206, 200), width=2)
    clear = 0
    for n, t in begin.items():
        page.d.line((x_of(t), strip[0], x_of(t), curve[1] + 8), fill=(226, 225, 218), width=2)  # fmt: skip
        if x_of(t) >= clear:  # a long story has no room for every name
            clear = x_of(t) + 18 + page.write(x_of(t) + 6, strip[1] + 30, n, 22, color=SOFT)  # fmt: skip
    beside, labels = 0, []
    for who, pieces in felt.items():
        text, color = called[who]
        lift = {"me": 0, "friend": 5, "third": -5}[who]  # two of one mood stay apart
        y_of = lambda mood, lift=lift: middle - FEEL[mood][1] * step + lift  # noqa: E731
        last = None
        for a, b, mood in pieces:
            y = y_of(mood)
            if last and abs(a - last[0]) < 0.1:
                page.d.line((x_of(a), last[1], x_of(a), y), fill=color, width=4)
            page.d.line((x_of(a), y, x_of(b), y), fill=color, width=8)
            under = 30 if who == "friend" else -12
            if x_of(b) - x_of(a) > 40:
                labels.append((x_of(a) + 6, y + under, FEEL[mood][0], color))
            last = (b, y)
        beside += page.write(GAP + beside, curve[1] + 42, text, 24, True, color) + 28
    page.write(
        GAP + beside, curve[1] + 42, "เส้นสูง = อารมณ์ดี เส้นต่ำ = อารมณ์แย่", 22, color=SOFT
    )
    taken = []
    for x, y, text, color in labels:  # last, so that no line goes through them
        size = page.face(page.plain, 20, None).width(text)
        y = free(taken, x, y, size)
        taken.append((x, y, size))
        page.d.rectangle((x - 3, y - 17, x + size + 3, y + 5), fill=PAPER)
        page.write(x, y, text, 20, color=color)
    for i, one in enumerate(shown):
        x, y = GAP + i % cols * (wide + GAP), top + i // cols * card
        page.im.paste(one["picture"].convert("RGB").resize((wide, high)), (x, y))
        page.colours((x, y + high + 6, x + wide - 1, y + high + 36), one["shades"])
        page.write(x, y + high + 64, one["title"], 23, True, room=wide)
        for k, line in enumerate(one["words"][:4]):
            page.write(x, y + high + 92 + k * 26, line, 20, color=SOFT, room=wide)
    for i, line in enumerate(remarks):
        page.write(GAP, top + rows * card + 34 + i * 38, line, 24, room=WIDE - 2 * GAP)
    return page.im


def places_sheet(title, rows):
    """places.jpg. rows: [(name, words, [(picture, words under it, used in the story, colours)])]"""
    page = Page(
        100 + sum(-(-len(pictures) // 4) * (SET[1] + 90) + 90 for *_x, pictures in rows)
    )
    page.write(GAP, 64, title, 42, True, room=WIDE - 2 * GAP)
    y = 100
    for name, words, pictures in rows:
        wide = page.write(GAP, y + 48, name, 34, True, room=WIDE // 2)
        page.write(GAP + wide + 20, y + 48, words, 23, color=SOFT, room=WIDE - wide - 3 * GAP - 20)  # fmt: skip
        y += 76
        for i, (picture, under, used, shades) in enumerate(pictures):
            x = GAP + i % 4 * (SET[0] + GAP + 8)
            at = y + i // 4 * (SET[1] + 90)
            page.im.paste(fitted(picture, SET), (x, at))
            page.colours((x, at + SET[1] + 6, x + SET[0] - 1, at + SET[1] + 28), shades)
            if used:
                page.d.rectangle((x - 5, at - 5, x + SET[0] + 4, at + SET[1] + 4), outline=(231, 126, 34), width=5)  # fmt: skip
            page.write(x, at + SET[1] + 56, under, 22, used, INK if used else SOFT, SET[0])  # fmt: skip
        y += -(-len(pictures) // 4) * (SET[1] + 90) + 14
    return page.im


def keep(im, dest):
    """A JPEG is at most 65535 high: a very long story is made smaller."""
    if im.height > 30000:
        im = im.resize((max(1, im.width * 30000 // im.height), 30000))
    im.save(dest, quality=92)


def fitted(im, size):
    """A picture cut to the shape of size around its middle."""
    from PIL import ImageOps

    return ImageOps.fit(im.convert("RGB"), size)


def in_words(shown, places, remarks):
    """colors.txt"""
    out = ["แผ่นวางสี", ""]
    for one in shown:
        shades = " ".join(f"{code(c)} {share:.0%}" for share, c in one["shades"])
        out.append(f"{one['title']}  |  {' / '.join(one['words'])}  |  {shades}")
    out += ["", "สถานที่", ""]
    for one in places:
        used = ", ".join(light(p) for p in one["used"])
        out.append(f"{one['name']}: ช็อต {', '.join(one['shots'])}; {used}")
    out += ["", *(remarks or ["ไม่พบจุดที่สีกับอารมณ์ขัดกัน"])]
    out += ["", "เครื่องเทียบได้แค่สีกับชื่ออารมณ์ในบท ภาพรวมเข้ากับเรื่องไหมต้องให้คนดู"]  # fmt: skip
    return "\n".join(out) + "\n"


def make(spec, data, series, src, out, project):
    from concurrent.futures import ThreadPoolExecutor

    import prod_stickman as sm
    import prod_stickman_words as writing
    from PIL import Image

    begin, total = sm.starts(spec)
    felt, places = feelings(spec, begin), sets(spec, series)
    tag = checking.names(spec, data)
    called = {}
    for who in felt:
        own = (data.get(checking.KEYS[who]) or {}).get("tag")
        color = own.get("color") if isinstance(own, dict) else None
        called[who] = (tag(who), color or LINES[who])
    small = {**spec, "samples": min(spec["samples"], 14), "quality": min(spec["quality"], 0.36)}  # fmt: skip
    with tempfile.TemporaryDirectory(dir=out) as tmp:
        jobs, ask = [], {}
        for n, f, line in moments(spec):
            ask.setdefault(n, []).append((f, line))
        for n, only in ask.items():
            jobs.append((small, n, pathlib.Path(tmp, f"shot-{n}"), sorted({f for f, _x in only})))  # fmt: skip
        for i, one in enumerate(places):
            if one["used"][0]["kind"] in BARE:
                continue
            story = sm.read_story(set_story(data, one), pathlib.Path(tmp))
            jobs += [(story, k, pathlib.Path(tmp, f"set{i}-{k}"), [13]) for k in story["shots"]]  # fmt: skip

        def draw(job):
            story, n, folder, only = job
            folder.mkdir()
            sm.drawn(story, n, folder, f"the colours of {n}", only=only)
            print(f"{folder.name}: drawn", flush=True)

        with ThreadPoolExecutor(2) as pool:
            list(pool.map(draw, jobs))

        def picture(folder, f):
            with Image.open(pathlib.Path(tmp, folder, f"{f:04d}.png")) as im:
                return im.convert("RGB")

        shown, shots = [], []
        for n, only in ask.items():
            s, colours = spec["shots"][n], []
            end = begin[n] + sm.frames_of(s, spec["fps"]) / spec["fps"]
            cut = [begin[n], *(begin[n] + (a + b) / 2 / spec["fps"] for (a, _x), (b, _y) in itertools.pairwise(only)), end]  # fmt: skip
            for i, (f, line) in enumerate(only):
                im = picture(f"shot-{n}", f)
                shades = palette(im)
                colours += [(share / len(only), c) for share, c in shades]
                t = (f - 1) / spec["fps"]
                moods = [f"{called[w][0]} {FEEL[m][0]}" for w, rows in felt.items() for a, b, m in rows if a <= begin[n] + t < b]  # fmt: skip
                said = (
                    (line["text"] or "")
                    if line
                    else "\n".join(c["text"] for c in s["say"])
                )
                where = [p for m, _h, _t, p in checking.scenes(spec) if m == n]
                place = " | ".join(dict.fromkeys(f"{KIND[p['kind']]} {light(p)}" for p in where))  # fmt: skip
                title = f"{n} {begin[n]:.1f}-{end:.1f} วิ" if i == 0 else f"{n} ต่อ"
                words = [", ".join(moods), place, *writing.plain(said).splitlines()]
                shown.append({"shot": n, "title": title, "words": [x for x in words if x], "picture": im, "shades": shades,
                              "from": cut[i], "to": cut[i + 1]})  # fmt: skip
            shots.append((n, colours, feeling(felt, begin[n], end)))
        for kind, at in sm.card_begins(spec).items():
            im = sm.card_picture(spec, kind, src)
            end = at + sm.card_frames(spec, kind) / spec["fps"]
            one = {"shot": kind, "title": f"{kind} {at:.1f}-{end:.1f} วิ", "words": [spec[kind].get("title") or ""], "picture": im,
                   "shades": palette(im), "from": at, "to": end}  # fmt: skip
            shown.insert(0 if kind == "intro" else len(shown), one)
        remarks = notes(shots)
        rows = []
        for i, one in enumerate(places):
            pictures = []
            for k, p in enumerate(one["used"] + one["more"]):
                used = k < len(one["used"])
                if p["kind"] in BARE:
                    im = picture(p["folder"], ask[p["shot"]][0][0])
                else:
                    im = picture(f"set{i}-p{k}", 13)
                pictures.append((im, light(p) + ("  ใช้ในเรื่อง" if used else "  ไม่ได้ใช้"), used, palette(im)))  # fmt: skip
            rows.append((one["name"], "  ".join(x for x in (one["about"], f"ช็อต {', '.join(one['shots'])}") if x), pictures))  # fmt: skip
        title = (data.get("episode") or {}).get("title") or project
        keep(script_sheet(spec, f"แผ่นวางสี: {title}", begin, total, shown, felt, called, remarks), out / "colors.jpg")  # fmt: skip
        keep(places_sheet(f"แผ่นฉาก: {title}", rows), out / "places.jpg")
    text = in_words(shown, places, remarks)
    (out / "colors.txt").write_text(text, encoding="utf-8")
    print(text, flush=True)
