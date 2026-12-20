"""prod-ai feed: one design made into many versions from a spreadsheet (dynamic creative).

Push the product pictures and feed.csv, one row per version:

  id,image,title,sub,price,cta,info,size,style,accent,url
  serum-th,serum.png,เซรั่มหน้าใส|ใน 7 วัน,วิตามินซีเข้มข้น,390.-,สั่งซื้อ LINE @glow,,post,overlay,,https://shop.example/serum
  serum-en,serum.png,Glow in 7 days,Vitamin C serum,$12,Shop now,,post+story,split,#E8453C,https://shop.example/en/serum

Only `image` and `title` are needed. `size` takes layout sizes joined by + (post, square,
story, wide, cover, A4 ...); `style` overlay, split or frame; `accent` #RRGGBB. Columns left
empty take the job's own settings (SIZE=post STYLE=overlay ACCENT ... as prod ai layout).
ADS=1 also makes HTML5 display ads of each row (prod ai htmlad; `url` is its clickTag).

Every row is checked before any work starts (pictures pushed, sizes, styles, colours, ids).
A row that cannot be made (a broken picture, words that do not fit an ad) stops only that
row; the others are made and uploaded, and NOT MADE and feed_report.csv name it.
Output: <id>_<size>.jpg (and print files for paper sizes), <id>_ads/ with ADS=1,
feed_sheet.jpg (every version, labelled;
feed_sheet_01.jpg ... past 48), feed_report.csv (id, files, status).
"""

import contextlib
import csv
import io
import os
import pathlib
import re
import sys
import tempfile
import time

from prod_ai import IMAGE

COLUMNS = (
    "id",
    "image",
    "title",
    "sub",
    "price",
    "cta",
    "info",
    "size",
    "style",
    "accent",
    "url",
)
STYLES = ("overlay", "split", "frame")
MOST_ROWS = 200
WARNED = []  # warnings a row's tools printed (a headline shrunk to fit ...)


def fail(msg):
    sys.exit(f"feed: {msg}")


def read_feed(path, pictures):
    """The rows of feed.csv, checked: [{column: value}], with an id for each."""
    import prod_layout as pl

    text = path.read_text(encoding="utf-8-sig")
    rows = list(csv.DictReader(io.StringIO(text)))
    if not rows:
        fail(f"{path.name} has no rows (a header line, then one row per version)")
    head = [
        h.strip().lower() for h in (rows[0].keys() if rows else []) if h is not None
    ]  # None: extra cells, said per line below
    unknown = [h for h in head if h and h not in COLUMNS]
    if unknown:
        fail(
            f"{path.name}: unknown column(s) {', '.join(unknown)}; the columns are {', '.join(COLUMNS)}"
        )
    if "image" not in head or "title" not in head:
        fail(f"{path.name} needs the columns image and title")
    if len(rows) > MOST_ROWS:
        fail(f"{len(rows)} rows; at most {MOST_ROWS} in one job (split the sheet)")
    sizes_ok = set(pl.SCREEN) | set(pl.PAPER) | {f"{k}-l" for k in pl.PAPER}
    out, seen = [], set()
    for n, raw in enumerate(rows, 2):
        where = f"{path.name} line {n}"
        if (
            None in raw
        ):  # more cells than columns: a value with a comma not in quotes ("1,290")
            fail(
                f'{where}: more cells than columns; put a value holding a comma in quotes, e.g. "1,290"'
            )
        row = {k.strip().lower(): (v or "").strip() for k, v in raw.items() if k}
        if not row.get("image") or not row.get("title"):
            fail(f"{where}: image and title are needed")
        if row["image"] not in pictures:
            fail(f"{where}: picture not pushed: {row['image']}")
        stem = (
            re.sub(r"[^\w฀-๿-]+", "-", pathlib.Path(row["image"]).stem).strip("-_")
            or "row"
        )
        if stem.lower().startswith(("layout", "logo")):
            stem = f"img-{stem}"  # names layout and htmlad keep for themselves
        rid = (
            row.get("id") or f"{stem}-{n - 1:03d}"
        )  # "My Product.jpg" -> My-Product-001
        reserved = (
            rid.startswith("_")
            or rid.lower().startswith("layout")
            or rid.lower() == "logo"
        )
        if not re.fullmatch(r"[\w฀-๿-]{1,60}", rid) or reserved:
            fail(
                f"{where}: id may hold letters, digits, - and _ only, and not start with _ or 'layout' or be 'logo': {rid}"
            )
        if rid.lower() in seen:
            fail(f"{where}: id {rid} is used twice")
        seen.add(rid.lower())
        sizes = [s.strip() for s in row.get("size", "").split("+") if s.strip()]
        bad = [
            s
            for s in sizes
            if s not in sizes_ok and not re.fullmatch(r"\d{2,5}x\d{2,5}", s)
        ]
        if bad:
            fail(
                f"{where}: size {', '.join(bad)}: post, square, story, wide, cover, A5-A2 (A4-l) or WxH, joined by +"
            )
        if row.get("style") and row["style"] not in STYLES:
            fail(f"{where}: style must be overlay, split or frame")
        if row.get("accent") and not re.fullmatch(r"#[0-9A-Fa-f]{6}", row["accent"]):
            fail(f"{where}: accent must look like #RRGGBB")
        if row.get("url") and not re.match(r"^https?://", row["url"]):
            fail(f"{where}: url must start with https://")
        out.append({**row, "id": rid, "sizes": sizes})
    return out


def with_env(values, fn, *args):
    """fn(*args) with these settings for its run only (None: the job's own setting stays); a
    stop (SystemExit) comes back as text."""
    values = {k: v for k, v in values.items() if v is not None}
    old = {k: os.environ.get(k) for k in values}
    os.environ.update(values)
    said = io.StringIO()
    try:
        with contextlib.redirect_stdout(said):
            fn(*args)
        return ""
    except SystemExit as e:
        return str(e.code or "stopped")
    except Exception as e:  # noqa: BLE001 - a broken picture stops its row, not the whole sheet
        return f"{type(e).__name__}: {e}"
    finally:
        for k, v in old.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        print(
            said.getvalue(), end="", flush=True
        )  # the tool's own lines still reach the log
        WARNED.extend(
            x.strip()
            for x in said.getvalue().splitlines()
            if "too long" in x or "WARN" in x
        )


def feed(src, out):
    from PIL import Image, ImageDraw

    import prod_layout
    import prod_web

    src, out = pathlib.Path(src), pathlib.Path(out)
    root = src if src.is_dir() else src.parent
    sheet = root / "feed.csv"
    if not sheet.is_file():
        fail(
            "push feed.csv: id,image,title,sub,price,cta,info,size,style,accent,url (prod howto feed)"
        )
    pictures = {
        p.name for p in root.iterdir() if p.is_file() and p.suffix.lower() in IMAGE
    }
    rows = read_feed(sheet, pictures)
    ads = os.environ.get("ADS", "0") == "1"
    t0 = time.time()
    report, thumbs = [["id", "files", "status"]], []
    for row in rows:
        WARNED.clear()
        with tempfile.TemporaryDirectory() as tmp:
            work, made = pathlib.Path(tmp) / "in", pathlib.Path(tmp) / "out"
            work.mkdir()
            made.mkdir()
            pic = work / f"{row['id']}{pathlib.Path(row['image']).suffix.lower()}"
            pic.symlink_to((root / row["image"]).resolve())
            # a pushed logo.png is not linked in: layout would make it one more product picture
            values = {"TITLE": row["title"], "SUB": row.get("sub") or None, "PRICE": row.get("price") or None,
                      "CTA": row.get("cta") or None, "INFO": row.get("info") or None, "CAROUSEL": "0"}  # fmt: skip
            if row["sizes"]:
                values["SIZE"] = ",".join(row["sizes"])
            if row.get("style"):
                values["STYLE"] = row["style"]
            if row.get("accent"):
                values["ACCENT"] = row["accent"]
            why = with_env(values, prod_layout.layout, str(work), str(made))
            files = []
            if not why:
                for f in sorted(made.rglob("*")):
                    if f.is_file() and not f.name.startswith("layout"):
                        dest = out / f.relative_to(made)
                        dest.parent.mkdir(parents=True, exist_ok=True)
                        dest.write_bytes(f.read_bytes())
                        files.append(str(dest.relative_to(out)))
                        if dest.suffix in (".jpg", ".png") and dest.parent == out:
                            thumbs.append((row["id"], dest))
            if ads and not why:
                ad_tmp = (
                    pathlib.Path(tmp) / "ads"
                )  # made aside: a failed ad never reaches the job folder
                ad_tmp.mkdir()
                why = with_env({"TITLE": row["title"].replace("|", " "), "PRICE": row.get("price") or None,
                                "CTA": row.get("cta") or None, "URL": row.get("url") or None,
                                "ACCENT": row.get("accent") or None},  # the row's colour on its ads too
                               prod_web.htmlad, str(pic), str(ad_tmp))  # fmt: skip
                if not why:
                    import shutil

                    shutil.copytree(
                        ad_tmp, out / f"{row['id']}_ads", dirs_exist_ok=True
                    )
                    files.append(f"{row['id']}_ads/")
        status = (
            f"FAILED: {why}"
            if why
            else ("WARN: " + "; ".join(WARNED)[:300] if WARNED else "ok")
        )
        report.append([row["id"], " ".join(files), status])
        print(f"{row['id']}: {status if why else ', '.join(files)}", flush=True)
    with open(out / "feed_report.csv", "w", encoding="utf-8", newline="") as f:
        csv.writer(f).writerows(report)
    import prod_layout as pl

    face = pl.Face(str(pl.kanit("Kanit-Regular.ttf")), 26, None)
    cell, cols, h, per = 300, 6, 420, 48  # every version, labelled, 48 to a sheet
    pages = [thumbs[i : i + per] for i in range(0, len(thumbs), per)]
    for p, page in enumerate(pages, 1):
        rows_n = (len(page) + cols - 1) // cols
        sheet_im = Image.new(
            "RGB", (cols * (cell + 16) + 16, rows_n * (h + 56) + 16), (36, 36, 40)
        )
        d = ImageDraw.Draw(sheet_im)
        for k, (rid, path) in enumerate(page):
            try:
                with Image.open(path) as im:
                    im = im.convert("RGB")
            except OSError:
                continue
            im.thumbnail((cell, h))
            x, y = 16 + (k % cols) * (cell + 16), 16 + (k // cols) * (h + 56)
            sheet_im.paste(im, (x + (cell - im.width) // 2, y))
            label = f"{rid} · {path.stem.split('_')[-1]}"
            while face.width(label) > cell and len(label) > 4:
                label = label[:-2]
            face.draw(d, x, y + h + 36, label, (220, 220, 226, 255))
        name = "feed_sheet.jpg" if len(pages) == 1 else f"feed_sheet_{p:02d}.jpg"
        sheet_im.save(out / name, quality=86)
    failed = [r for r in report[1:] if r[2].startswith("FAILED")]
    warned = [r[0] for r in report[1:] if r[2].startswith("WARN")]
    if warned:
        print(
            f"look at: {', '.join(warned)} (feed_report.csv: a headline shrunk to fit, or similar)",
            flush=True,
        )
    print(
        f"{len(rows) - len(failed)} of {len(rows)} versions made in {time.time() - t0:.0f}s -> feed_sheet.jpg, feed_report.csv",
        flush=True,
    )
    if failed and len(failed) == len(rows):
        fail(
            f"no row was made ({', '.join(r[0] for r in failed[:5])} ...): feed_report.csv says why"
        )
    if failed:  # said plainly, but the job still ends well: the rows that were made get uploaded
        print(
            f"NOT MADE: {len(failed)} row(s): {', '.join(r[0] for r in failed)} (feed_report.csv says why)",
            flush=True,
        )
