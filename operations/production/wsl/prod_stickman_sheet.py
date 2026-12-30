"""SHEET=1 of prod ai stickman: sheet.jpg, who and what is in a series (a part of prod_stickman.py).

Each person has a row: four moods, then every named outfit; the places come below, with their names."""

import pathlib
import tempfile

import prod_stickman_series as library
from prod_3d import fail

CELL, GAP, HEAD = (
    (300, 480),
    18,
    92,
)  # a picture, the space around it, the words over a row
MOODS = (("ปกติ", "stand", "calm"), ("ดีใจ", "wave", "happy"), ("เศร้า", "stand", "sad"), ("โกรธ", "point", "angry"))  # fmt: skip
LIGHT = {"kind": "studio", "color": "#dfe8ee", "time": "day"}
MOST = 7  # pictures in a row


def stories(series):
    """[(title, words under it, the story, {shot: what is written on its picture})], a row each."""
    # what is drawn beside the people has no place on a sheet
    usual = {k: v for k, v in series["usual"].items() if k in ("style", "look", "face", "backdrop", "samples")}  # fmt: skip
    usual |= {"size": f"{CELL[0] * 2}x{CELL[1] * 2}", "fps": 24, "quality": 0.5, "samples": 16}  # fmt: skip
    out = []
    for n, p in series["cast"].items():
        shots, names = {}, {}
        for i, (word, do, mood) in enumerate(MOODS):
            shots[f"m{i}"], names[f"m{i}"] = (
                {"seconds": 1, "do": do, "mood": mood},
                word,
            )
        for i, (word, outfit) in enumerate(p["outfits"].items()):
            shots[f"o{i}"], names[f"o{i}"] = {"seconds": 1, "do": "stand", "mood": "happy", "outfit": outfit}, word  # fmt: skip
        look = {k: v for k, v in library.person(p).items() if k != "tag"}
        out.append((p.get("name") or n, p.get("about", ""), {**usual, "place": LIGHT, "character": look, "shots": shots}, names))  # fmt: skip
    if series["places"]:
        first = library.person(next(iter(series["cast"].values())))
        first.pop("tag", None)
        shots = {f"p{i}": {"seconds": 1, "do": "stand", "mood": "happy", "camera": "wide", "place": library.place(n, series, n)} for i, n in enumerate(series["places"])}  # fmt: skip
        out.append(("สถานที่", "", {**usual, "character": first, "shots": shots}, {f"p{i}": n for i, n in enumerate(series["places"])}))  # fmt: skip
    return out


def make(name, out):
    from concurrent.futures import ThreadPoolExecutor

    import prod_layout as pl
    import prod_stickman as sm
    from PIL import Image, ImageDraw

    if name is None:
        fail("SHEET=1 draws a series: write series: its name in stickman.yaml")
    series = library.load(name)
    with tempfile.TemporaryDirectory(dir=out) as tmp:
        todo, rows = [], []
        for r, (title, about, story, names) in enumerate(stories(series)):
            spec = sm.read_story(story, pathlib.Path(tmp))
            pictures = []
            for shot, word in names.items():
                folder = pathlib.Path(tmp, f"{r}-{shot}")
                folder.mkdir()
                todo.append((spec, shot, folder))
                pictures.append((folder / "0013.png", word))
            # a long row goes on in the next
            for i in range(0, len(pictures), MOST):
                rows.append((title, about if i == 0 else "", pictures[i : i + MOST]))

        def draw(job):
            sm.drawn(*job, f"the sheet of {name}", only=[13])

        with ThreadPoolExecutor(2) as pool:
            list(pool.map(draw, todo))
        cols = max(4, *(len(x) for _t, _a, x in rows))
        w, high = GAP + cols * (CELL[0] + GAP), HEAD + CELL[1] + GAP
        im = Image.new("RGB", (w, 90 + len(rows) * high), (250, 249, 246))
        d = ImageDraw.Draw(im)
        bold, plain = pl.kanit("Kanit-Bold.ttf"), pl.kanit("Kanit-Regular.ttf")
        ink = (32, 34, 40)

        def write(x, y, text, size, font, color=ink, room=None):
            face = pl.Face(font, size, None)
            while room and size > 14 and face.width(text) > room:
                size -= 1
                face = pl.Face(font, size, None)
            face.draw(d, x, y, text, color)
            return face.width(text)

        write(GAP, 62, series.get("title") or name, 44, bold, room=w - 2 * GAP)
        for r, (title, about, pictures) in enumerate(rows):
            y = 90 + r * high
            wide = write(GAP, y + 48, title, 34, bold)
            write(GAP + wide + 20, y + 48, about, 24, plain, (90, 94, 104), w - wide - 3 * GAP - 20)  # fmt: skip
            for i, (file, word) in enumerate(pictures):
                x = GAP + i * (CELL[0] + GAP)
                with Image.open(file) as one:
                    im.paste(one.convert("RGB").resize(CELL), (x, y + HEAD - 24))
                d.rectangle((x, y + HEAD - 24 + CELL[1] - 40, x + CELL[0] - 1, y + HEAD - 25 + CELL[1]), fill=ink)  # fmt: skip
                write(x + 12, y + HEAD - 36 + CELL[1], word, 22, plain, (255, 255, 255), CELL[0] - 24)  # fmt: skip
        im.save(out / "sheet.jpg", quality=92)
    print(f"sheet.jpg: {len(series['cast'])} people, {len(series['places'])} places", flush=True)  # fmt: skip
