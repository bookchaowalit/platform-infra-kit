"""prod-ai publishing and teaching documents, free on the CPU (Pillow):

  ebook      a book from a Markdown file: EPUB 3 for e-readers and stores, an A5 PDF to print,
             a store cover (1600 x 2560)
  magazine   a magazine from magazine.md: a cover with cover lines, contents, articles in two
             columns with pictures; PDF and print-shop files
  worksheet  a worksheet from worksheet.txt (short and long answers, multiple choice, true or
             false, fill in the blank, matching, pictures): A4 PDF and its answer key

Text is set in Noto Serif or Sans Thai (FONT=serif|sans|brand); Thai lines break between
words. Nothing is cut: a long text simply takes more pages.
"""

import datetime
import html
import os
import pathlib
import random
import re
import sys
import uuid
import zipfile

from prod_ai import IMAGE

NOTO = pathlib.Path("/usr/share/fonts/truetype/noto")
THAI = re.compile(r"[฀-๿]")
META_KEYS = (
    "title",
    "subtitle",
    "author",
    "issue",
    "lang",
    "isbn",
    "publisher",
    "date",
)


def fail(msg):
    sys.exit(msg)


# ---------- Markdown ----------


def inline(text):
    """Markdown emphasis, code and links reduced to their words."""
    text = re.sub(r"!\[[^\]]*\]\([^)]*\)", "", text)
    text = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", text)
    text = re.sub(r"(\*\*|__)(.+?)\1", r"\2", text)
    text = re.sub(r"(?<![\w*])[*_](\S(?:.*?\S)?)[*_](?![\w*])", r"\1", text)
    return text.replace("`", "").strip()


def parse_md(text):
    """(meta, blocks): `key: value` lines at the top (title, author ...), then blocks
    (kind, text, extra): h1, h2, p, li, quote, pic (file, caption), break."""
    lines = text.replace("\r\n", "\n").split("\n")
    meta = {}
    while lines and (
        m := re.match(
            rf"^({'|'.join(META_KEYS)})\s*:\s*(.*)$", lines[0].strip(), re.IGNORECASE
        )
    ):
        meta[m.group(1).lower()] = m.group(2).strip()
        lines.pop(0)
    blocks, para = [], []

    def flush():
        if para:
            joined = ""
            for part in para:  # Thai written across lines joins without a space
                joined += (
                    part
                    if joined and THAI.search(joined[-1]) and THAI.search(part[0])
                    else (" " if joined else "") + part
                )
            blocks.append(("p", inline(joined), None))
            para.clear()

    for raw in lines:
        s = raw.strip()
        if not s:
            flush()
            continue
        pic = re.fullmatch(r"!\[(.*?)\]\((.+?)\)", s)
        if s.startswith("#"):
            flush()
            level = len(s) - len(s.lstrip("#"))
            blocks.append(("h1" if level == 1 else "h2", inline(s.lstrip("#")), None))
        elif s in ("---", "***", "___"):
            flush()
            blocks.append(("break", "", None))
        elif re.match(r"^([-*+]|\d+[.)])\s+", s):
            flush()
            blocks.append(("li", inline(re.sub(r"^([-*+]|\d+[.)])\s+", "", s)), None))
        elif s.startswith(">"):
            flush()
            blocks.append(("quote", inline(s.lstrip("> ")), None))
        elif pic:
            flush()
            blocks.append(("pic", pic.group(2).strip(), inline(pic.group(1))))
        else:
            para.append(s)
    flush()
    return meta, blocks


def chapters(blocks):
    """[(title, blocks)] split at each h1; text before the first is its own untitled part."""
    out = []
    for b in blocks:
        if b[0] == "h1" or not out:
            out.append([b[1] if b[0] == "h1" else "", []])
            if b[0] == "h1":
                continue
        out[-1][1].append(b)
    return [(t, bs) for t, bs in out if t or bs]


def find_md(src, prefer):
    src = pathlib.Path(src)
    if src.is_file():
        return src
    named = [src / f"{p}.md" for p in prefer if (src / f"{p}.md").is_file()]
    if named:
        return named[0]
    mds = sorted(
        p
        for p in src.glob("*.md")
        if not p.name.startswith((".", "_")) and p.name.lower() != "readme.md"
    )
    if len(mds) == 1:
        return mds[0]
    if not mds:
        fail(
            f"push a Markdown file ({prefer[0]}.md): # chapter titles, paragraphs, ![caption](picture.jpg)"
        )
    fail(
        f"several .md files; name the one to use {prefer[0]}.md ({', '.join(p.name for p in mds)})"
    )


def picture_path(root, name):
    p = (root / name).resolve()
    if not p.is_file() or p.suffix.lower() not in IMAGE:
        return None
    if root.resolve() not in p.parents:
        return None  # only the project's own files
    return p


def missing_pictures(root, blocks):
    gone = [b[1] for b in blocks if b[0] == "pic" and picture_path(root, b[1]) is None]
    if gone:
        fail(f"pictures named but not pushed: {', '.join(gone)}")


# ---------- typesetting ----------


def font_paths(choice):
    """(regular, bold) for FONT=serif|sans|brand."""
    import prod_layout as pl

    fallback = str(pl.kanit("Kanit-Regular.ttf"))
    if choice == "brand":
        font = pl.brand()[4]
        if font:
            return str(font), str(font), fallback
        choice = "sans"
    kind = "Serif" if choice == "serif" else "Sans"
    reg, bold = NOTO / f"Noto{kind}Thai-Regular.ttf", NOTO / f"Noto{kind}Thai-Bold.ttf"
    if not reg.is_file():
        return fallback, str(pl.kanit("Kanit-SemiBold.ttf")), fallback
    return str(reg), str(bold if bold.is_file() else reg), fallback


class Item:
    """One unbreakable piece of a flow: a line of text or a picture."""

    def __init__(self, h, paint, keep=False, before=0.0, top=False, opener=False):
        self.opener = opener  # part of a chapter opening: never left alone on its page
        self.h, self.paint, self.keep, self.before, self.top = (
            h,
            paint,
            keep,
            before,
            top,
        )


class Setter:
    """Turns blocks into items for a column of a given width, at dpi."""

    def __init__(
        self, dpi, pt, paths, ink=(30, 30, 34), accent=(31, 78, 121), gap=1.65
    ):
        import prod_layout as pl

        self.pl, self.dpi, self.pt, self.ink, self.accent, self.gap = (
            pl,
            dpi,
            pt,
            ink,
            accent,
            gap,
        )
        self.reg, self.bold, self.fallback = paths
        self.cache = {}

    def px(self, pt):
        return pt * self.dpi / 72

    def face(self, pt, bold=False):
        key = (round(pt * 10), bold)
        if key not in self.cache:
            self.cache[key] = self.pl.Face(
                self.bold if bold else self.reg, self.px(pt), self.fallback
            )
        return self.cache[key]

    def wrap(self, text, face, width):
        return self.pl.wrap(text.replace("|", "∣"), face, width) or [""]

    def text(
        self,
        text,
        width,
        pt,
        bold=False,
        colour=None,
        indent=0.0,
        before=0.0,
        after=0.0,
        keep=False,
        align="left",
        gap=None,
        bullet=None,
    ):
        face = self.face(pt, bold)
        colour = colour or self.ink
        step = face.size * (gap or self.gap)
        lines = self.wrap(text, face, width - indent)
        top, _ = face.ink("กÁ")
        out = []
        for i, line in enumerate(lines):

            def paint(d, x, y, line=line, first=i == 0):
                xx = x + indent
                if align == "center":
                    xx = x + (width - face.width(line)) / 2
                if bullet and first:
                    face.draw(
                        d,
                        x + indent - face.width(bullet + " "),
                        y - top,
                        bullet,
                        (*self.accent, 255),
                    )
                face.draw(d, xx, y - top, line, (*colour, 255))

            last = i == len(lines) - 1
            out.append(
                Item(
                    step + (self.px(after) if last else 0),
                    paint,
                    keep=keep or (i == 0 and len(lines) > 1),
                    before=self.px(before) if i == 0 else 0,
                )
            )
        return out

    def picture(self, path, caption, width, most_h, keep=False):
        from PIL import Image, ImageOps

        with Image.open(path) as im:
            im = ImageOps.exif_transpose(im).convert("RGB")
        s = min(width / im.width, most_h / im.height)
        im = im.resize(
            (max(1, round(im.width * s)), max(1, round(im.height * s))), Image.LANCZOS
        )
        cap = (
            self.text(
                caption,
                width,
                self.pt * 0.82,
                colour=(110, 110, 118),
                after=self.pt * 0.6,
            )
            if caption
            else []
        )
        gap = self.px(self.pt * 0.5)

        def paint(d, x, y, im=im):
            d._image.paste(im, (round(x + (width - im.width) / 2), round(y)))

        items = [
            Item(im.height + gap, paint, keep=bool(cap), before=self.px(self.pt * 0.4))
        ]
        if not cap:
            items[0].h += self.px(self.pt * 0.6)
        return items + cap

    def blocks(self, blocks, root, width, most_h, h2=1.35, quote=True):
        out = []
        for kind, text, extra in blocks:
            if kind == "h2":
                out += self.text(
                    text,
                    width,
                    self.pt * h2,
                    bold=True,
                    colour=self.accent,
                    before=self.pt * 1.0,
                    after=self.pt * 0.3,
                    keep=True,
                    gap=1.4,
                )
            elif kind == "p":
                out += self.text(text, width, self.pt, after=self.pt * 0.55)
            elif kind == "li":
                out += self.text(
                    text,
                    width,
                    self.pt,
                    indent=self.px(self.pt * 1.3),
                    after=self.pt * 0.25,
                    bullet="•",
                )
            elif kind == "quote" and quote:
                out += self.text(
                    text,
                    width,
                    self.pt * 1.08,
                    colour=self.accent,
                    indent=self.px(self.pt * 1.3),
                    before=self.pt * 0.3,
                    after=self.pt * 0.7,
                )
            elif kind == "pic":
                out += self.picture(picture_path(root, text), extra, width, most_h)
            elif kind == "cap":
                out += self.text(
                    text,
                    width,
                    self.pt * 0.82,
                    colour=(110, 110, 118),
                    after=self.pt * 0.6,
                )
            elif kind == "lead":
                out += self.text(
                    text,
                    width,
                    self.pt * 1.15,
                    colour=(70, 70, 76),
                    after=self.pt * 0.7,
                )
            elif kind == "break":
                out.append(Item(0, lambda d, x, y: None, top=True))
        return out


def flow(items, frames):
    """Places items into frames, a generator of (draw, x, y, w, h); returns the frames used.
    An item that keeps with the next moves on with it; nothing is dropped."""
    used = []
    frame = next(frames)
    used.append(frame)
    y = 0.0
    i = 0
    openers_only = False
    while i < len(items):
        it = items[i]
        if it.top:  # a page break: a new frame unless this one is still empty
            if y > 0:
                frame = next(frames)
                used.append(frame)
                y = 0.0
            i += 1
            continue
        need = it.h + (it.before if y > 0 else 0)
        j = i
        while items[j].keep and j + 1 < len(items) and not items[j + 1].top:
            j += 1
            need += items[j].h + items[j].before
        fits_alone = it.h <= frame[4] + 0.5
        if (
            y > 0
            and y + min(need, frame[4]) > frame[4] + 0.5
            and not (openers_only and y + it.h <= frame[4] + 0.5)
        ):
            frame = next(frames)
            used.append(frame)
            y = 0.0
            continue
        if not fits_alone and y == 0:
            tries = getattr(it, "tries", 0) + 1
            if tries > 8:  # past every short column and full ones too
                fail("a picture or line is taller than a whole page column")
            it.tries = tries
            frame = next(frames)  # a short column (under an opener): try the next one
            used.append(frame)
            continue
        y += it.before if y > 0 else 0
        d, x, fy = frame[0], frame[1], frame[2]
        it.paint(d, x, fy + y)
        openers_only = it.opener if y == 0 else openers_only and it.opener
        y += it.h
        i += 1
    return used


def page_numbers(pages, face, colour, dpi, bottom_mm, skip=()):
    from PIL import ImageDraw

    for n, page in enumerate(pages, 1):
        if n in skip:
            continue
        d = ImageDraw.Draw(page)
        label = str(n)
        face.draw(
            d,
            (page.width - face.width(label)) / 2,
            page.height - bottom_mm * dpi / 25.4,
            label,
            (*colour, 255),
        )


# ---------- covers ----------


def draw_cover(meta, size, accent, art=None):
    """A typographic cover: the title large, the author at the foot, the art (if any) in the middle."""
    from PIL import Image, ImageDraw

    import prod_design as pd
    import prod_layout as pl

    w, h = size
    im = Image.new("RGB", size, pd.shade(accent, 0.35))
    d = ImageDraw.Draw(im)
    for k in range(h):  # a soft gradient down the cover
        t = k / h
        d.line(
            (0, k, w, k),
            fill=tuple(
                round(c1 * (1 - t) + c2 * t)
                for c1, c2 in zip(accent, pd.shade(accent, 0.55))
            ),
        )
    ink = pd.ink_on(accent)
    bold = str(pl.brand()[4] or pl.kanit("Kanit-SemiBold.ttf"))
    fallback = str(pl.kanit("Kanit-Regular.ttf"))
    title = meta.get("title") or "Untitled"
    face, lines, over = pl.fit(title, bold, fallback, w * 0.84, h * 0.085, h * 0.035, 4)
    if over:
        fail(f"the title is too long for the cover even at a small size: {title}")
    y = h * 0.10
    for line in lines:
        face.draw(d, (w - face.width(line)) / 2, y + face.size, line, (*ink, 255))
        y += face.size * 1.25
    if meta.get("subtitle"):
        sf, sl, sover = pl.fit(
            meta["subtitle"], fallback, fallback, w * 0.8, h * 0.03, h * 0.018, 3
        )
        if sover:
            fail("the subtitle is too long for the cover")
        y += h * 0.015
        for line in sl:
            sf.draw(d, (w - sf.width(line)) / 2, y + sf.size, line, (*ink, 230))
            y += sf.size * 1.3
    room = h * 0.86 - (y + h * 0.04)  # the art goes under the words, never over them
    if art is not None and room > h * 0.15:
        a = pd.fit_into(
            pd.open_rgba(art).convert("RGB"),
            round(w * 0.78),
            round(min(room, h * 0.42)),
        )
        im.paste(a, ((w - a.width) // 2, round(y + h * 0.04)))
    if meta.get("author"):
        af = pl.Face(bold, h * 0.032, fallback)
        a = meta["author"]
        af.draw(d, (w - af.width(a)) / 2, h * 0.92, a, (*ink, 255))
    return im


def find_cover(root):
    for p in sorted(pathlib.Path(root).glob("cover.*")):
        if p.suffix.lower() in IMAGE:
            return p
    return None


# ---------- EPUB ----------


def lang_of(meta, text):
    return meta.get("lang") or ("th" if THAI.search(text) else "en")


def xhtml(title, body, lang):
    return (f'<?xml version="1.0" encoding="utf-8"?>\n<!DOCTYPE html>\n'
            f'<html xmlns="http://www.w3.org/1999/xhtml" xmlns:epub="http://www.idpf.org/2007/ops" lang="{lang}" xml:lang="{lang}">\n'
            f'<head><meta charset="utf-8"/><title>{html.escape(title)}</title>'
            f'<link rel="stylesheet" type="text/css" href="style.css"/></head>\n<body>\n{body}\n</body>\n</html>\n')  # fmt: skip


CSS = """body { font-family: "Noto Serif Thai", "Sarabun", serif; line-height: 1.7; margin: 0 5%; }
h1 { font-family: "Noto Sans Thai", "Kanit", sans-serif; color: ACCENT; margin: 2.5em 0 1em; line-height: 1.3; }
h2 { font-family: "Noto Sans Thai", "Kanit", sans-serif; color: ACCENT; margin: 1.6em 0 .5em; line-height: 1.35; }
p { margin: 0 0 .8em; }
blockquote { margin: 1em 0 1em 1.2em; padding-left: .8em; border-left: 3px solid ACCENT; color: ACCENT; }
figure { margin: 1.2em 0; text-align: center; }
figure img { max-width: 100%; height: auto; }
figcaption { font-size: .85em; color: #666; margin-top: .4em; }
.cover { margin: 0; padding: 0; text-align: center; }
hr.pb { border: 0; margin: 0; page-break-after: always; break-after: page; }
.cover img { max-width: 100%; max-height: 100%; }
"""


def body_html(blocks, pics):
    out, in_list = [], False
    for kind, text, extra in blocks:
        if kind != "li" and in_list:
            out.append("</ul>")
            in_list = False
        t = html.escape(text)
        if kind == "h2":
            out.append(f"<h2>{t}</h2>")
        elif kind == "p":
            out.append(f"<p>{t}</p>")
        elif kind == "li":
            if not in_list:
                out.append("<ul>")
                in_list = True
            out.append(f"<li>{t}</li>")
        elif kind == "break":
            out.append('<hr class="pb"/>')
        elif kind == "quote":
            out.append(f"<blockquote><p>{t}</p></blockquote>")
        elif kind == "pic":
            cap = f"<figcaption>{html.escape(extra)}</figcaption>" if extra else ""
            out.append(
                f'<figure><img src="{pics[text]}" alt="{html.escape(extra or "")}"/>{cap}</figure>'
            )
    if in_list:
        out.append("</ul>")
    return "\n".join(out)


def write_epub(dest, meta, parts, root, cover, accent):
    """An EPUB 3 (with an EPUB 2 table of contents for older readers)."""
    import io

    from PIL import Image, ImageOps

    title = meta.get("title") or (parts[0][0] if parts and parts[0][0] else "Untitled")
    text_all = " ".join(b[1] for _t, bs in parts for b in bs) + title
    lang = lang_of(meta, text_all)
    ident = "urn:uuid:" + str(
        uuid.uuid5(
            uuid.NAMESPACE_URL, "prod-ebook:" + title + (meta.get("author") or "")
        )
    )
    pics, files = {}, []
    for _t, bs in parts:
        for b in bs:
            if b[0] == "pic" and b[1] not in pics:
                with Image.open(picture_path(root, b[1])) as im:
                    im = ImageOps.exif_transpose(im).convert("RGB")
                im.thumbnail((1600, 1600))
                buf = io.BytesIO()
                im.save(buf, "JPEG", quality=88)
                name = f"images/img{len(pics) + 1:03d}.jpg"
                pics[b[1]] = name
                files.append((name, buf.getvalue(), "image/jpeg", ""))
    buf = io.BytesIO()
    cover.convert("RGB").save(buf, "JPEG", quality=90)
    files.append(
        ("images/cover.jpg", buf.getvalue(), "image/jpeg", ' properties="cover-image"')
    )
    hex_accent = "#{:02x}{:02x}{:02x}".format(*accent)
    docs = [
        (
            "cover.xhtml",
            xhtml(
                title,
                '<div class="cover"><img src="images/cover.jpg" alt="cover"/></div>',
                lang,
            ),
            "Cover",
        )
    ]
    for k, (ctitle, bs) in enumerate(parts, 1):
        head = f"<h1>{html.escape(ctitle)}</h1>\n" if ctitle else ""
        docs.append(
            (
                f"ch{k:03d}.xhtml",
                xhtml(ctitle or title, head + body_html(bs, pics), lang),
                ctitle or title,
            )
        )
    nav_items = "\n".join(
        f'<li><a href="{n}">{html.escape(t)}</a></li>' for n, _x, t in docs[1:]
    )
    nav = xhtml(
        title,
        f'<nav epub:type="toc" id="toc"><h1>{"สารบัญ" if lang == "th" else "Contents"}</h1>\n<ol>\n{nav_items}\n</ol></nav>',
        lang,
    )
    ncx_points = "\n".join(
        f'<navPoint id="p{i}" playOrder="{i}"><navLabel><text>{html.escape(t)}</text></navLabel><content src="{n}"/></navPoint>'
        for i, (n, _x, t) in enumerate(docs[1:], 1))  # fmt: skip
    ncx = (f'<?xml version="1.0" encoding="utf-8"?>\n<ncx xmlns="http://www.daisy.org/z3986/2005/ncx/" version="2005-1">'
           f'<head><meta name="dtb:uid" content="{ident}"/></head><docTitle><text>{html.escape(title)}</text></docTitle>'
           f'<navMap>{ncx_points}</navMap></ncx>\n')  # fmt: skip
    modified = datetime.datetime.now(datetime.UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
    manifest = ['<item id="nav" href="nav.xhtml" media-type="application/xhtml+xml" properties="nav"/>',
                '<item id="ncx" href="toc.ncx" media-type="application/x-dtbncx+xml"/>',
                '<item id="css" href="style.css" media-type="text/css"/>']  # fmt: skip
    manifest += [
        f'<item id="d{i}" href="{n}" media-type="application/xhtml+xml"/>'
        for i, (n, _x, _t) in enumerate(docs)
    ]
    manifest += [
        f'<item id="i{i}" href="{n}" media-type="{mt}"{prop}/>'
        for i, (n, _b, mt, prop) in enumerate(files)
    ]
    spine = "".join(f'<itemref idref="d{i}"/>' for i in range(len(docs)))
    extra = ""
    if meta.get("author"):
        extra += f"<dc:creator>{html.escape(meta['author'])}</dc:creator>"
    if meta.get("publisher"):
        extra += f"<dc:publisher>{html.escape(meta['publisher'])}</dc:publisher>"
    if meta.get("isbn"):
        extra += f"<dc:source>urn:isbn:{html.escape(meta['isbn'])}</dc:source>"
    opf = (f'<?xml version="1.0" encoding="utf-8"?>\n<package xmlns="http://www.idpf.org/2007/opf" version="3.0" unique-identifier="uid" xml:lang="{lang}">'
           f'<metadata xmlns:dc="http://purl.org/dc/elements/1.1/"><dc:identifier id="uid">{ident}</dc:identifier>'
           f'<dc:title>{html.escape(title)}</dc:title><dc:language>{lang}</dc:language>{extra}'
           f'<meta property="dcterms:modified">{modified}</meta><meta name="cover" content="i{len(files) - 1}"/></metadata>'
           f'<manifest>{"".join(manifest)}</manifest><spine toc="ncx">{spine}</spine></package>\n')  # fmt: skip
    container = ('<?xml version="1.0"?>\n<container version="1.0" xmlns="urn:oasis:names:tc:opendocument:xmlns:container">'
                 '<rootfiles><rootfile full-path="OEBPS/content.opf" media-type="application/oebps-package+xml"/></rootfiles></container>\n')  # fmt: skip
    with zipfile.ZipFile(dest, "w") as z:
        z.writestr(
            zipfile.ZipInfo("mimetype"),
            "application/epub+zip",
            compress_type=zipfile.ZIP_STORED,
        )
        z.writestr(
            "META-INF/container.xml", container, compress_type=zipfile.ZIP_DEFLATED
        )
        z.writestr("OEBPS/content.opf", opf, compress_type=zipfile.ZIP_DEFLATED)
        z.writestr("OEBPS/nav.xhtml", nav, compress_type=zipfile.ZIP_DEFLATED)
        z.writestr("OEBPS/toc.ncx", ncx, compress_type=zipfile.ZIP_DEFLATED)
        z.writestr(
            "OEBPS/style.css",
            CSS.replace("ACCENT", hex_accent),
            compress_type=zipfile.ZIP_DEFLATED,
        )
        for n, x, _t in docs:
            z.writestr(f"OEBPS/{n}", x, compress_type=zipfile.ZIP_DEFLATED)
        for n, b, _mt, _p in files:
            z.writestr(f"OEBPS/{n}", b, compress_type=zipfile.ZIP_DEFLATED)
    return len(docs) - 1


# ---------- ebook ----------


def ebook(src, out):
    """A book from a Markdown file (book.md, or the project's only .md).

    The file: optional lines at the top (title:, subtitle:, author:, publisher:, isbn:, lang:),
    then # chapter titles, ## headings, paragraphs, - lists, > quotes, ![caption](picture.jpg)
    and --- for a new page. A pushed cover.jpg is the cover; otherwise one is drawn in the brand
    colour (TITLE, AUTHOR override the file).
    FONT=serif (sans, brand) for the print PDF; SIZE=A5 (B5, A4); PT=11 the body size.
    Output: <name>.epub (EPUB 3), <name>_<SIZE>.pdf (print, page numbers, chapters on new
    pages), <name>_cover.jpg (1600 x 2560 for stores), ebook.txt (chapters, words, pages)."""
    from PIL import Image, ImageDraw

    import prod_design as pd

    out = pathlib.Path(out)
    root = pathlib.Path(src) if pathlib.Path(src).is_dir() else pathlib.Path(src).parent
    f = find_md(src, ["book", "ebook"])
    meta, blocks = parse_md(f.read_text(encoding="utf-8"))
    for k in ("title", "author", "subtitle"):
        if os.environ.get(k.upper(), "").strip():
            meta[k] = os.environ[k.upper()].strip()
    parts = chapters(blocks)
    if not parts:
        fail(f"{f.name} has no text")
    meta.setdefault("title", parts[0][0] or f.stem)
    missing_pictures(root, blocks)
    _name, accent, _logo, _font = pd.brand_kit(root)
    sizes = {"A5": (148, 210), "B5": (176, 250), "A4": (210, 297)}
    size = os.environ.get("SIZE", "A5").strip().upper() or "A5"
    if size not in sizes:
        fail(f"SIZE must be one of {', '.join(sizes)}")
    pt = float(os.environ.get("PT", "11") or 11)
    if not 8 <= pt <= 16:
        fail("PT: 8 to 16")
    choice = os.environ.get("FONT", "serif").strip().lower() or "serif"
    if choice not in ("serif", "sans", "brand"):
        fail("FONT must be serif, sans or brand")
    dpi = 300
    W, H = (round(v * dpi / 25.4) for v in sizes[size])
    mm = dpi / 25.4
    inner, outer, top, bottom = 20 * mm, 15 * mm, 18 * mm, 22 * mm
    setter = Setter(dpi, pt, font_paths(choice), accent=accent)
    cover_file = find_cover(root)
    first_pic = next((picture_path(root, b[1]) for b in blocks if b[0] == "pic"), None)
    cover = (pd.fit_into(pd.open_rgba(cover_file).convert("RGB"), 1600, 2560) if cover_file
             else draw_cover(meta, (1600, 2560), accent, first_pic))  # fmt: skip
    stem = f.stem  # book.md -> book.epub, book_A5.pdf, book_cover.jpg
    cover.convert("RGB").save(out / f"{stem}_cover.jpg", quality=92)
    count = write_epub(out / f"{stem}.epub", meta, parts, root, cover, accent)

    pages, chapter_of, opening = [], [], set()

    def frames(ctitle):
        while True:
            page = Image.new("RGB", (W, H), "white")
            pages.append(page)
            chapter_of.append(ctitle)
            n = len(pages)
            left = inner if n % 2 else outer  # odd pages are right-hand pages
            yield ImageDraw.Draw(page), left, top, W - inner - outer, H - top - bottom

    title_page = Image.new("RGB", (W, H), "white")  # page 1: the title page
    d = ImageDraw.Draw(title_page)
    y = H * 0.3
    for it in setter.text(
        meta["title"],
        W - inner - outer,
        pt * 2.2,
        bold=True,
        colour=accent,
        align="center",
        gap=1.3,
    ):
        it.paint(d, inner, y)
        y += it.h
    for key, scale in (("subtitle", 1.2), ("author", 1.1)):
        if meta.get(key):
            y += setter.px(pt)
            for it in setter.text(
                meta[key], W - inner - outer, pt * scale, align="center"
            ):
                it.paint(d, inner, y)
                y += it.h
    pages.append(title_page)
    chapter_of.append("")
    opening.add(1)
    for ctitle, bs in parts:
        if len(pages) % 2 == 1:  # chapters open on a right-hand page
            pages.append(Image.new("RGB", (W, H), "white"))
            chapter_of.append("")
            opening.add(len(pages))
        items = []
        if ctitle:
            items.append(
                Item(H * 0.18, lambda d, x, y: None, opener=True)
            )  # chapters start lower down
            items += setter.text(
                ctitle,
                W - inner - outer,
                pt * 1.9,
                bold=True,
                colour=accent,
                after=pt * 1.6,
                keep=True,
                gap=1.3,
            )
            for it in items:
                it.opener = True
        items += setter.blocks(bs, root, W - inner - outer, (H - top - bottom) * 0.5)
        start = len(pages) + 1
        flow(items, frames(ctitle))
        opening.add(start)
    blank = {n for n, p in enumerate(pages, 1) if not has_ink(p)}
    face = setter.face(pt * 0.8)
    page_numbers(pages, face, (120, 120, 126), dpi, 12, skip=opening | blank)
    for n, page in enumerate(
        pages, 1
    ):  # the chapter's name at the top of its later pages
        if n in opening or n in blank or not chapter_of[n - 1]:
            continue
        label = chapter_of[n - 1]
        while face.width(label) > W * 0.6 and len(label) > 4:
            label = label[:-2]
        if label != chapter_of[n - 1]:
            label = label.rstrip() + "…"
        d = ImageDraw.Draw(page)
        face.draw(d, (W - face.width(label)) / 2, 11 * mm, label, (140, 140, 146, 255))
    pd.save_pdf(pages, out / f"{stem}_{size}.pdf", dpi)
    words = sum(
        len(b[1].split()) if not THAI.search(b[1]) else len(setter.pl.tokens(b[1])) // 2
        for b in blocks
        if b[0] != "pic"
    )
    pd.sheet([cover] + pages[: min(len(pages), 5)], out / "ebook.jpg", 600)
    (out / "ebook.txt").write_text(
        f"title\t{meta['title']}\nchapters\t{count}\nwords (about)\t{words:,}\nprint pages ({size})\t{len(pages)}\n"
        f"files\t{stem}.epub, {stem}_{size}.pdf, {stem}_cover.jpg\n"
        "check\topen the .epub in Apple Books or an EPUB checker (epubcheck) before a store upload\n",
        encoding="utf-8")  # fmt: skip
    print(
        f"{f.name}: {count} chapters, {len(pages)} pages ({size}) -> {stem}.epub, {stem}_{size}.pdf",
        flush=True,
    )


def has_ink(page):
    """True when the page has ink on it."""
    from PIL import ImageOps

    return ImageOps.invert(page.convert("L")).getbbox() is not None


# ---------- magazine ----------


def magazine(src, out):
    """A magazine from magazine.md: title: and issue: at the top, then each article as a
    # title, an optional first paragraph as its lead, text, ## headings, > pull quotes and
    ![caption](picture.jpg). A pushed cover.jpg (else the first picture) makes the cover.
    COLUMNS=2 (3); PT=9.5 the body size; FONT=sans (serif, brand).
    Output: magazine.pdf (A4), print/ (CMYK with bleed), magazine.jpg (a look at the pages)."""
    from PIL import Image, ImageDraw

    import prod_design as pd
    import prod_layout as pl

    out = pathlib.Path(out)
    root = pathlib.Path(src) if pathlib.Path(src).is_dir() else pathlib.Path(src).parent
    f = find_md(src, ["magazine"])
    meta, blocks = parse_md(f.read_text(encoding="utf-8"))
    parts = [(t, bs) for t, bs in chapters(blocks) if t]
    if not parts:
        fail(f"{f.name}: start each article with a # title")
    missing_pictures(root, blocks)
    _name, accent, logo, _font = pd.brand_kit(root)
    cols = int(os.environ.get("COLUMNS", "2") or 2)
    if cols not in (2, 3):
        fail("COLUMNS: 2 or 3")
    pt = float(os.environ.get("PT", "9.5") or 9.5)
    if not 7 <= pt <= 13:
        fail("PT: 7 to 13")
    choice = os.environ.get("FONT", "sans").strip().lower() or "sans"
    if choice not in ("serif", "sans", "brand"):
        fail("FONT must be serif, sans or brand")
    dpi, mm = 300, 300 / 25.4
    W, H = round(210 * mm), round(297 * mm)
    margin, gutter = 15 * mm, 5 * mm
    setter = Setter(dpi, pt, font_paths(choice), accent=accent, gap=1.55)
    title = meta.get("title") or os.environ.get("BRAND_NAME", "") or "Magazine"
    issue = meta.get("issue", "")
    bold = str(pl.brand()[4] or pl.kanit("Kanit-SemiBold.ttf"))
    fallback = str(pl.kanit("Kanit-Regular.ttf"))

    # the cover
    art = find_cover(root) or next(
        (picture_path(root, b[1]) for b in blocks if b[0] == "pic"), None
    )
    cover = Image.new("RGB", (W, H), accent)
    if art:
        cover = pd.fit_into(pd.open_rgba(art).convert("RGB"), W, H)
    d = ImageDraw.Draw(cover, "RGBA")
    d.rectangle((0, 0, W, H * 0.2), fill=(0, 0, 0, 70))
    d.rectangle((0, H * 0.62, W, H), fill=(0, 0, 0, 110))
    face, lines, over = pl.fit(
        title, bold, fallback, W - 2 * margin, H * 0.11, H * 0.05, 1
    )
    if over:
        fail(f"the magazine title is too long for one line on the cover: {title}")
    face.draw(d, margin, margin + face.size * 0.85, lines[0], (255, 255, 255, 255))
    if issue:
        f2 = pl.Face(fallback, pt * 1.6 * dpi / 72, fallback)
        f2.draw(
            d, margin, margin + face.size * 1.15 + f2.size, issue, (255, 255, 255, 235)
        )
    y = H * 0.66
    for ctitle, _bs in parts[:4]:
        cf, cl, cover_over = pl.fit(
            ctitle,
            bold,
            fallback,
            W - 2 * margin,
            pt * 2.6 * dpi / 72,
            pt * 1.5 * dpi / 72,
            2,
        )
        if cover_over:
            fail(f"an article title is too long for a cover line: {ctitle}")
        d.rectangle(
            (
                margin,
                y + cf.size * 0.15,
                margin + 2.2 * mm,
                y + cf.size * 1.15 * len(cl),
            ),
            fill=(*accent, 255),
        )
        for line in cl:
            cf.draw(d, margin + 6 * mm, y + cf.size, line, (255, 255, 255, 255))
            y += cf.size * 1.2
        y += cf.size * 0.5
    if logo is not None:
        lg = logo.copy()
        lg.thumbnail((round(W * 0.16), round(H * 0.05)))
        cover.paste(
            lg, (round(W - margin - lg.width), round(H - margin - lg.height)), lg
        )
    pages = [cover]

    # contents
    contents = Image.new("RGB", (W, H), "white")
    pages.append(contents)

    def page_frames(first_top=None):
        start = first_top
        while True:
            page = Image.new("RGB", (W, H), "white")
            pages.append(page)
            d = ImageDraw.Draw(page)
            col_w = (W - 2 * margin - (cols - 1) * gutter) / cols
            top = start if start is not None else margin
            start = None
            for c in range(cols):
                yield (
                    d,
                    margin + c * (col_w + gutter),
                    top,
                    col_w,
                    H - top - margin - 8 * mm,
                )

    col_w = (W - 2 * margin - (cols - 1) * gutter) / cols
    starts = []
    for ctitle, bs in parts:
        bs = list(bs)
        hero = None
        if bs and bs[0][0] == "pic":
            hero = bs.pop(0)
        elif any(b[0] == "pic" for b in bs):
            k = next(i for i, b in enumerate(bs) if b[0] == "pic")
            hero = bs.pop(k)
        lead = bs.pop(0)[1] if bs and bs[0][0] == "p" else ""
        if hero and hero[2]:  # its caption stays with the article, first in the text
            bs.insert(0, ("cap", hero[2], None))
        page = Image.new("RGB", (W, H), "white")
        d = ImageDraw.Draw(page)
        y = margin
        if hero:
            hh = round(H * 0.42)
            page.paste(
                pd.fit_into(
                    pd.open_rgba(picture_path(root, hero[1])).convert("RGB"), W, hh
                ),
                (0, 0),
            )
            y = hh + 7 * mm
        head = setter.text(
            ctitle, W - 2 * margin, pt * 2.6, bold=True, colour=accent, gap=1.25
        )
        if y + sum(it.h for it in head) > H - margin - 40 * mm:
            fail(f"the article title is too long for its opening page: {ctitle}")
        for it in head:
            it.paint(d, margin, y)
            y += it.h
        lead_items = (
            setter.text(lead, W - 2 * margin, pt * 1.3, colour=(70, 70, 76), gap=1.5)
            if lead
            else []
        )
        if lead and y + 2 * mm + sum(it.h for it in lead_items) > H - margin - 40 * mm:
            bs.insert(
                0, ("lead", lead, None)
            )  # too long for the opener: it starts the columns
            lead = ""
        if lead:
            y += 2 * mm
            for it in lead_items:
                it.paint(d, margin, y)
                y += it.h
        y += 5 * mm
        d.line(
            (margin, y - 2.5 * mm, W - margin, y - 2.5 * mm),
            fill=accent,
            width=max(2, round(0.5 * mm)),
        )
        starts.append((ctitle, len(pages) + 1))
        pages.append(page)
        items = setter.blocks(bs, root, col_w, H * 0.35, h2=1.25)
        if not items:
            continue
        if (
            y > H - margin - 40 * mm
        ):  # no room left under the opener: the text starts overleaf
            frames = page_frames()
        else:

            def opener(page=page, y=y):
                d = ImageDraw.Draw(page)
                for c in range(cols):
                    yield (
                        d,
                        margin + c * (col_w + gutter),
                        y,
                        col_w,
                        H - y - margin - 8 * mm,
                    )
                yield from page_frames()

            frames = opener()
        flow(items, frames)

    d = ImageDraw.Draw(contents)
    y = margin
    for it in setter.text(
        "สารบัญ" if THAI.search(title + parts[0][0]) else "Contents",
        W - 2 * margin,
        pt * 3,
        bold=True,
        colour=accent,
    ):
        it.paint(d, margin, y)
        y += it.h
    y += 8 * mm
    num_face = setter.face(pt * 2.2, True)
    for ctitle, n in starts:
        label = str(n)
        num_face.draw(d, margin, y + num_face.size, label, (*accent, 255))
        yy = y
        for it in setter.text(
            ctitle, W - 2 * margin - 25 * mm, pt * 1.5, bold=True, gap=1.35
        ):
            it.paint(d, margin + 25 * mm, yy + num_face.size * 0.2)
            yy += it.h
        y = max(yy, y + num_face.size * 1.2) + 6 * mm
        if y > H - margin:
            fail("too many articles for one contents page")
    foot = setter.face(pt * 0.85)
    for n, page in enumerate(pages, 1):
        if n <= 2:
            continue
        d = ImageDraw.Draw(page)
        label = f"{title}{'  ·  ' + issue if issue else ''}"
        foot.draw(d, margin, H - 9 * mm, label, (140, 140, 146, 255))
        foot.draw(
            d, W - margin - foot.width(str(n)), H - 9 * mm, str(n), (*accent, 255)
        )
    if len(pages) % 2:  # a printed magazine has an even number of pages
        pages.append(Image.new("RGB", (W, H), "white"))
    pd.save_pdf(pages, out / "magazine.pdf", dpi)
    pd.to_print(pages, out, "magazine", "A4", "portrait")
    pd.sheet(pages[: min(6, len(pages))], out / "magazine.jpg", 700)
    print(
        f"{f.name}: {len(parts)} articles, {len(pages)} pages -> magazine.pdf, print/",
        flush=True,
    )


# ---------- worksheet ----------


def parse_worksheet(text):
    """(meta, items). Lines: title:, subject:, level:, name: 1, note: (instructions),
    section: heading, q: question | answer, long: question | answer, mc: question | a; *b; c,
    tf: statement | T (or F, ถูก, ผิด), fill: a sentence with [the answer], match: left = right
    (consecutive lines make one matching set), pic: file.jpg | question | answer."""
    meta, items = {}, []
    prev = ""
    for n, raw in enumerate(text.replace("\r\n", "\n").split("\n"), 1):
        s = raw.strip()
        if not s or s.startswith("#"):
            if not s:
                prev = ""  # a blank line ends a matching set
            continue
        m = re.match(r"^(\w+)\s*:\s*(.*)$", s)
        if not m:
            fail(
                f"worksheet.txt line {n}: start with q:, mc:, tf:, fill:, match:, long:, pic: or section: ({s})"
            )
        key, val = m.group(1).lower(), m.group(2).strip()
        parts = [p.strip() for p in val.split("|")]
        if key in ("title", "subject", "level", "name", "note", "seed"):
            meta[key] = val
        elif key == "section":
            items.append({"kind": "section", "text": val})
        elif key in ("q", "long"):
            items.append(
                {
                    "kind": key,
                    "text": parts[0],
                    "answer": parts[1] if len(parts) > 1 else "",
                }
            )
        elif key == "mc":
            if len(parts) < 2:
                fail(f"line {n}: mc: question | choice; *right choice; choice")
            choices = [c.strip() for c in re.split(r";", parts[1]) if c.strip()]
            right = [i for i, c in enumerate(choices) if c.startswith("*")]
            if len(choices) < 2 or len(right) != 1:
                fail(f"line {n}: mc needs 2 or more choices and one marked with *")
            items.append(
                {
                    "kind": "mc",
                    "text": parts[0],
                    "choices": [c.lstrip("*").strip() for c in choices],
                    "right": right[0],
                }
            )
        elif key == "tf":
            ans = (parts[1] if len(parts) > 1 else "").strip().lower()
            if ans not in ("t", "f", "true", "false", "ถูก", "ผิด", "จริง", "เท็จ"):
                fail(f"line {n}: tf: statement | T or F")
            items.append(
                {
                    "kind": "tf",
                    "text": parts[0],
                    "answer": ans in ("t", "true", "ถูก", "จริง"),
                }
            )
        elif key == "fill":
            if not re.search(r"\[[^\]]+\]", val):
                fail(f"line {n}: fill: put the answer in [brackets]")
            items.append({"kind": "fill", "text": val})
        elif key == "match":
            if "=" not in val:
                fail(f"line {n}: match: left = right")
            left, right = (x.strip() for x in val.split("=", 1))
            if prev == "match":
                items[-1]["pairs"].append((left, right))
            else:
                items.append({"kind": "match", "pairs": [(left, right)]})
        elif key == "pic":
            if len(parts) < 2:
                fail(f"line {n}: pic: file.jpg | question | answer")
            items.append(
                {
                    "kind": "pic",
                    "file": parts[0],
                    "text": parts[1],
                    "answer": parts[2] if len(parts) > 2 else "",
                }
            )
        else:
            fail(f"worksheet.txt line {n}: unknown {key}:")
        prev = key
    if not any(it["kind"] != "section" for it in items):
        fail("worksheet.txt has no questions")
    return meta, items


def worksheet_pages(meta, items, root, key, accent, paths):
    """The worksheet as A4 pages; key=True writes the answers in red."""
    from PIL import Image, ImageDraw

    dpi, mm = 200, 200 / 25.4
    W, H = round(210 * mm), round(297 * mm)
    margin = 16 * mm
    width = W - 2 * margin
    thai = THAI.search(
        " ".join(str(v) for v in meta.values())
        + " ".join(str(it.get("text", "")) for it in items)
    )
    words = ({"name": "ชื่อ", "cls": "ชั้น", "date": "วันที่", "true": "ถูก", "false": "ผิด", "key": "เฉลย", "choices": "กขคงจฉชซ"}
             if thai else {"name": "Name", "cls": "Class", "date": "Date", "true": "True", "false": "False", "key": "Answer key", "choices": "abcdefgh"})  # fmt: skip
    red = (205, 30, 40)
    s = Setter(dpi, 12, paths, accent=accent, gap=1.6)
    rule = (150, 150, 158)
    out = []

    def line_item(h, draw_fn):
        return Item(h, draw_fn)

    def writing_lines(n, answer=""):
        step = s.px(12) * 2.0
        res = []
        said = (
            s.wrap(answer, s.face(12), width - s.px(12) * 2.2) if key and answer else []
        )
        n = max(n, len(said))  # the whole answer is written, never cut
        for k in range(n):

            def paint(d, x, y, k=k):
                for xx in range(round(x + s.px(12) * 1.6), round(x + width), 10):
                    d.line(
                        (xx, y + step * 0.85, xx + 4, y + step * 0.85),
                        fill=rule,
                        width=2,
                    )
                if k < len(said):
                    s.face(12).draw(
                        d, x + s.px(12) * 1.8, y + step * 0.72, said[k], (*red, 255)
                    )

            res.append(line_item(step, paint))
        return res

    title = meta.get("title", "Worksheet") + (f" ({words['key']})" if key else "")
    out += s.text(title, width, 20, bold=True, colour=accent, after=4, gap=1.3)
    sub = " · ".join(v for v in (meta.get("subject"), meta.get("level")) if v)
    if sub:
        out += s.text(sub, width, 11, colour=(100, 100, 108), after=6)
    if meta.get("name", "").strip() not in ("", "0"):

        def paint(d, x, y):
            f = s.face(11)
            parts = [(words["name"], 0.55), (words["cls"], 0.2), (words["date"], 0.25)]
            xx = x
            for label, share in parts:
                f.draw(d, xx, y + f.size, label, (60, 60, 66, 255))
                lx = xx + f.width(label) + 8
                d.line(
                    (lx, y + f.size * 1.15, xx + width * share - 18, y + f.size * 1.15),
                    fill=rule,
                    width=2,
                )
                xx += width * share

        out.append(Item(s.px(11) * 2.4, paint))
    if meta.get("note"):
        out += s.text(meta["note"], width, 11.5, colour=(60, 60, 66), after=8)
    number = 0
    rng = random.Random(int(meta.get("seed", "7") or 7))
    for it in items:
        k = it["kind"]
        if k == "section":
            out += s.text(
                it["text"],
                width,
                14,
                bold=True,
                colour=accent,
                before=10,
                after=4,
                keep=True,
            )
            continue
        number += 1
        lead = f"{number}."
        indent = s.px(12) * 1.6
        if k == "fill":
            text = it["text"]
            shown = re.sub(
                r"\[([^\]]+)\]",
                (lambda m: m.group(1))
                if key
                else (lambda m: "_" * max(8, round(len(m.group(1)) * 1.6))),
                text,
            )
            q = s.text(shown, width, 12, indent=indent, after=6)
            if key:  # the blanks as given, the answers under them in red
                q[-1].h -= s.px(4)
                q += s.text(
                    "→ " + ", ".join(re.findall(r"\[([^\]]+)\]", text)),
                    width,
                    12,
                    colour=red,
                    indent=indent,
                    after=6,
                )
        else:
            ask = it.get("text") or (
                "จับคู่คำทางซ้ายกับคำทางขวา"
                if thai
                else "Match each item on the left with one on the right."
            )
            q = s.text(ask, width, 12, indent=indent, after=3, keep=True)
        number_paint(q[0], lead, s)
        out += q
        if k in ("q", "pic"):
            if k == "pic":
                out[-1].keep = True
                out += s.picture(
                    picture_path(root, it["file"]), "", width * 0.5, H * 0.28
                )
            out += writing_lines(2, it.get("answer", ""))
        elif k == "long":
            out += writing_lines(5, it.get("answer", ""))
        elif k == "mc":
            letters = words["choices"]
            for i, c in enumerate(it["choices"]):
                label = f"{letters[i] if i < len(letters) else i + 1}. {c}"
                lines = s.text(
                    label, width - indent * 2, 12, indent=indent * 2, after=1
                )
                if key and i == it["right"]:
                    first = lines[0]
                    first.paint = _circled(first.paint, s, indent * 2, red)
                out += lines
            out[-1].h += s.px(4)
        elif k == "tf":

            def paint(d, x, y, ans=it["answer"], indent=indent):
                f = s.face(12)
                xx = x + indent
                for label, val in ((words["true"], True), (words["false"], False)):
                    box = f.size * 0.9
                    d.rectangle(
                        (xx, y + f.size * 0.2, xx + box, y + f.size * 0.2 + box),
                        outline=(60, 60, 66),
                        width=2,
                    )
                    if key and val == ans:
                        d.line(
                            (
                                xx + box * 0.2,
                                y + f.size * 0.7,
                                xx + box * 0.45,
                                y + f.size * 1.0,
                            ),
                            fill=red,
                            width=4,
                        )
                        d.line(
                            (
                                xx + box * 0.45,
                                y + f.size * 1.0,
                                xx + box * 0.85,
                                y + f.size * 0.3,
                            ),
                            fill=red,
                            width=4,
                        )
                    f.draw(d, xx + box + 10, y + f.size, label, (40, 40, 46, 255))
                    xx += box + f.width(label) + 60

            out.append(Item(s.px(12) * 2.0, paint))
        elif k == "match":
            pairs = it["pairs"]
            order = list(range(len(pairs)))
            rng.shuffle(order)
            letters = words["choices"]
            half = (width - indent) / 2
            for row in range(len(pairs)):
                left = pairs[row][0]
                right_i = order[row]
                right = pairs[right_i][1]
                answer = (
                    letters[order.index(row)]
                    if order.index(row) < len(letters)
                    else str(order.index(row) + 1)
                )

                def paint(
                    d,
                    x,
                    y,
                    left=left,
                    right=right,
                    row=row,
                    answer=answer,
                    indent=indent,
                    letters=letters,
                    half=half,
                ):
                    f = s.face(12)
                    xx = x + indent
                    d.rectangle(
                        (xx, y + f.size * 0.15, xx + f.size * 1.3, y + f.size * 1.2),
                        outline=(60, 60, 66),
                        width=2,
                    )
                    if key:
                        f.draw(
                            d, xx + f.size * 0.3, y + f.size * 1.0, answer, (*red, 255)
                        )
                    f.draw(
                        d,
                        xx + f.size * 1.8,
                        y + f.size,
                        f"{row + 1}. {left}",
                        (40, 40, 46, 255),
                    )
                    label = (
                        f"{letters[row] if row < len(letters) else row + 1}. {right}"
                    )
                    f.draw(d, x + indent + half, y + f.size, label, (40, 40, 46, 255))

                for side in (left, right):
                    if s.face(12).width(side) > half - s.px(12) * 3:
                        fail(
                            f"a matching item is too long for its half of the line: {side}"
                        )
                out.append(Item(s.px(12) * 1.9, paint))
            out[-1].h += s.px(4)

    def frames():
        while True:
            page = Image.new("RGB", (W, H), "white")
            out_pages.append(page)
            yield ImageDraw.Draw(page), margin, margin, width, H - 2 * margin - 8 * mm

    out_pages = []
    flow(out, frames())
    foot = s.face(9)
    for n, page in enumerate(out_pages, 1):
        if len(out_pages) > 1:
            d = ImageDraw.Draw(page)
            label = f"{n} / {len(out_pages)}"
            foot.draw(
                d,
                W - margin - foot.width(label),
                H - 9 * mm,
                label,
                (140, 140, 146, 255),
            )
    return out_pages


def number_paint(item, lead, s):
    old = item.paint

    def paint(d, x, y):
        f = s.face(12, True)
        f.draw(d, x, y - f.ink("ก")[0], lead, (40, 40, 46, 255))
        old(d, x, y)

    item.paint = paint


def _circled(old, s, indent, red):
    def paint(d, x, y):
        f = s.face(12)
        r = f.size * 0.62
        cx, cy = x + indent + f.size * 0.3, y + f.size * 0.62
        d.ellipse((cx - r, cy - r, cx + r, cy + r), outline=red, width=4)
        old(d, x, y)

    return paint


def worksheet(src, out):
    """A worksheet from worksheet.txt: title:, subject:, level:, name: 1 (a name, class and date
    line), note: (instructions), section:, then the questions:
      q: question | answer          short answer (2 lines)
      long: question | answer       long answer (5 lines)
      mc: question | a; *b; c; d    multiple choice (* marks the right one)
      tf: statement | T             true or false (T/F, ถูก/ผิด)
      fill: The capital is [Bangkok].   fill in the blank
      match: dog = สุนัข             matching (lines in a row make one set; the right side mixed)
      pic: cat.jpg | What is this? | cat
    Output: worksheet.pdf, worksheet_key.pdf (answers in red), worksheet.png (the first page)."""
    import prod_design as pd

    out = pathlib.Path(out)
    root = pathlib.Path(src) if pathlib.Path(src).is_dir() else pathlib.Path(src).parent
    files = (
        [pathlib.Path(src)]
        if pathlib.Path(src).is_file()
        else sorted(root.glob("*worksheet*.txt"))
    )
    if not files:
        fail("push worksheet.txt (see prod howto worksheet)")
    _name, accent, _logo, _font = pd.brand_kit(root)
    paths = font_paths(os.environ.get("FONT", "sans").strip().lower() or "sans")
    for f in files:
        meta, items = parse_worksheet(f.read_text(encoding="utf-8"))
        for it in items:
            if it["kind"] == "pic" and picture_path(root, it["file"]) is None:
                fail(f"{f.name}: picture not pushed: {it['file']}")
        stem = f.stem
        pages = worksheet_pages(meta, items, root, False, accent, paths)
        keyp = worksheet_pages(meta, items, root, True, accent, paths)
        pd.save_pdf(pages, out / f"{stem}.pdf", 200)
        pd.save_pdf(keyp, out / f"{stem}_key.pdf", 200)
        pages[0].save(out / f"{stem}.png")
        n = sum(1 for it in items if it["kind"] != "section")
        print(
            f"{f.name}: {n} questions, {len(pages)} page(s) -> {stem}.pdf, {stem}_key.pdf",
            flush=True,
        )
