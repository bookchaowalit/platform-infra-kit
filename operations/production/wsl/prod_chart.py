"""prod-ai chart: charts and a dashboard from data, in the brand look, free on the CPU (Pillow).

Each pushed <name>.csv (a header row, labels in the first column, one column per series)
becomes <name>.png and <name>.svg. A <name>.txt beside it sets the chart:
  type: bar | hbar | stacked | line | area | pie | donut   (default: picked from the data)
  title: ...   unit: % (or ฿, $, บาท, คน ...)   source: ...   note: ...
A pushed kpi.txt (label | value | change, one a line) adds number tiles to dashboard.html,
which holds every chart. ASPECT=1:1 (16:9, 4:5, 9:16); THEME=light (dark).
"""

import colorsys
import csv
import html
import itertools
import math
import os
import pathlib
import re
import sys

SIZES = {
    "1:1": (1080, 1080),
    "16:9": (1920, 1080),
    "4:5": (1080, 1350),
    "9:16": (1080, 1920),
}
TYPES = ("bar", "hbar", "stacked", "line", "area", "pie", "donut")
THAI = re.compile(r"[฀-๿]")
PREFIX_UNITS = ("$", "€", "£", "¥")


def fail(msg):
    sys.exit(msg)


# ---------- data ----------


def number(raw, where):
    s = (
        raw.strip()
        .replace(",", "")
        .replace("฿", "")
        .replace("$", "")
        .replace("%", "")
        .replace(" ", "")
    )
    if s.lower() in ("", "-", "nan", "n/a", "na", "null"):
        return None
    try:
        v = float(s)
    except ValueError:
        v = math.inf
    if not math.isfinite(v):
        fail(f"{where}: not a number: {raw!r}")
    return v


def read_csv(path):
    """(labels, [(series name, values)]): values may hold None for an empty cell."""
    text = path.read_text(encoding="utf-8-sig")
    try:
        dialect = csv.Sniffer().sniff(text[:2000], delimiters=",;\t")
    except csv.Error:
        dialect = csv.excel
    rows = [
        r for r in csv.reader(text.splitlines(), dialect) if any(c.strip() for c in r)
    ]
    if len(rows) < 2 or len(rows[0]) < 2:
        fail(
            f"{path.name}: a header row, then label,value rows (at least one series column)"
        )
    head = [h.strip() for h in rows[0]]
    labels, cols = [], [[] for _ in head[1:]]
    for n, r in enumerate(rows[1:], 2):
        r = r + [""] * (len(head) - len(r))
        labels.append(r[0].strip())
        for k in range(1, len(head)):
            cols[k - 1].append(number(r[k], f"{path.name} line {n}, column {head[k]}"))
    series = [(head[k + 1] or f"series {k + 1}", cols[k]) for k in range(len(cols))]
    if all(v is None for _n, vals in series for v in vals):
        fail(f"{path.name}: no numbers")
    return labels, series


def read_options(path):
    opts = {}
    if path.is_file():
        for n, raw in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            s = raw.strip()
            if not s or s.startswith("#"):
                continue
            m = re.match(
                r"^(type|title|unit|source|note)\s*:\s*(.*)$", s, re.IGNORECASE
            )
            if not m:
                fail(f"{path.name} line {n}: type:, title:, unit:, source: or note:")
            opts[m.group(1).lower()] = m.group(2).strip()
    kind = opts.get("type", "").lower()
    if kind:
        opts["type"] = kind
    if kind and kind not in TYPES:
        fail(f"{path.name}: type must be one of {', '.join(TYPES)}")
    return opts


# ordinary words that begin like a month or a day: Market is not March, พยาบาล is not พ.ย.
NOT_TIME = (r"mar(k(et|ing|s|er|up|\b)|gin|garine|ble|ina|ine|itime|oon|riage|ried|vel|athon|tial|tin|tyr)|dec(ks?\b|or(s|ation|ations|ative)?\b|ode|al|ision|ent|rease)|"
            r"oct(opus|ogen|ave|agon|et)|augment|sep(ara|ia|sis)|jan(itor|et\b)|apr(on|icot)|may(onn|or|be)|"
            r"jun(gle|ior|k)|jul(ia\b|iet)|nov(el|ice)|febr(ic|eze)|day(care|time)|"
            r"พย[าัุ]|มีค(วาม|น(?!ี้)|ุณ|่า)|กยศ|ตุลาการ")  # fmt: skip
TIMEY = re.compile(r"^(\d{4}|\d{1,2}[/-]\d{1,2}([/-]\d{2,4})?|q[1-4].*|.*\bq[1-4]\b.*|"
                   rf"(?!{NOT_TIME})(" r"jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec|"
                   r"ม\.?ค|ก\.?พ|มี\.?ค|เม\.?ย|พ\.?ค|มิ\.?ย|ก\.?ค|ส\.?ค|ก\.?ย|ต\.?ค|พ\.?ย|ธ\.?ค|"
                   r"มกรา|กุมภา|มีนา|เมษา|พฤษภา|มิถุนา|กรกฎา|สิงหา|กันยา|ตุลา|พฤศจิกา|ธันวา|สัปดาห์|week|วันที่|day))", re.IGNORECASE)  # fmt: skip


def pick_type(labels, series):
    """line for a run of dates or periods, pie for a few shares of one whole, else bar."""
    vals = [v for _n, vs in series for v in vs if v is not None]
    if len(labels) >= 4 and sum(
        bool(TIMEY.match(x.strip())) for x in labels
    ) >= 0.7 * len(labels):
        return "line"
    if len(series) == 1 and 2 <= len(labels) <= 6 and all(v > 0 for v in vals):
        total = sum(vals)
        if 95 <= total <= 105:  # parts of 100 %
            return "pie"
    return "bar"


def nice_ticks(lo, hi, count=5):
    """Round axis steps covering lo..hi (0 included)."""
    lo, hi = min(lo, 0.0), max(hi, 0.0)
    if hi == lo:  # all zero
        hi = lo + 1
    raw = (hi - lo) / count
    mag = 10 ** math.floor(math.log10(raw))
    step = next(m * mag for m in (1, 2, 2.5, 5, 10) if m * mag >= raw)
    first = math.floor(lo / step)
    last = math.ceil(hi / step - 1e-9)
    digits = max(0, 3 - math.floor(math.log10(step)))
    return [round(k * step, digits) for k in range(first, last + 1)]


def fmt(v, unit="", short=False):
    a = abs(v)
    if short and a >= 1e9:
        s = f"{v / 1e9:.1f}".rstrip("0").rstrip(".") + "B"
    elif short and a >= 1e6:
        s = f"{v / 1e6:.1f}".rstrip("0").rstrip(".") + "M"
    elif short and a >= 1e4:
        s = f"{v / 1e3:.1f}".rstrip("0").rstrip(".") + "k"
    elif a == int(a):
        s = f"{int(v):,}"
    else:
        s = (
            f"{v:,.2f}".rstrip("0").rstrip(".")
            if a < 100
            else f"{v:,.1f}".rstrip("0").rstrip(".")
        )
    if not unit:
        return s
    if unit in PREFIX_UNITS:
        return ("-" if v < 0 else "") + unit + s.lstrip("-")
    return s + unit if unit in ("%", "฿") else f"{s} {unit}"


def colours(accent, n):
    """n colours starting at the brand colour, turned round the colour wheel."""
    h, l, s = colorsys.rgb_to_hls(*(c / 255 for c in accent))
    out = []
    for i in range(n):
        hh = (h + i * 0.382) % 1
        ll = min(0.62, max(0.36, l)) + (0.08 if i % 2 else 0) * (1 if i >= 2 else 0)
        r, g, b = colorsys.hls_to_rgb(hh, min(0.7, ll), min(0.85, max(0.45, s)))
        out.append((round(r * 255), round(g * 255), round(b * 255)))
    out[0] = tuple(accent)
    return out


# ---------- drawing (one list of shapes, two outputs) ----------


class Canvas:
    def __init__(self, w, h, bg, font_bold, font_reg, fallback):
        import prod_layout as pl

        self.w, self.h, self.bg = w, h, bg
        self.ops = []
        self.pl = pl
        self.paths = {True: font_bold, False: font_reg}
        self.fallback = fallback
        self.faces = {}

    def face(self, size, bold=False, scale=1):
        key = (round(size * scale), bold)
        if key not in self.faces:
            self.faces[key] = self.pl.Face(
                self.paths[bold], size * scale, self.fallback
            )
        return self.faces[key]

    def width(self, text, size, bold=False):
        return self.face(size, bold).width(text)

    def rect(self, x0, y0, x1, y1, fill, r=0):
        self.ops.append(
            ("rect", (min(x0, x1), min(y0, y1), max(x0, x1), max(y0, y1)), fill, r)
        )

    def line(self, pts, colour, width=2, dash=False):
        self.ops.append(("line", pts, colour, width, dash))

    def poly(self, pts, fill):
        self.ops.append(("poly", pts, fill))

    def circle(self, x, y, r, fill):
        self.ops.append(("circle", (x, y, r), fill))

    def wedge(self, cx, cy, r, a0, a1, fill, hole=0.0):
        self.ops.append(("wedge", (cx, cy, r, a0, a1, hole), fill))

    def text(self, x, y, s, size, colour, bold=False, anchor="l"):
        """y is the baseline; anchor l, m or r."""
        self.ops.append(("text", (x, y), s, size, colour, bold, anchor))

    def wrap(self, s, size, width, bold=False):
        return self.pl.wrap(s.replace("|", "∣"), self.face(size, bold), width) or [""]

    def png(self, dest, ss=2):
        from PIL import Image, ImageDraw

        im = Image.new(
            "RGB", (self.w * ss, self.h * ss), self.bg
        )  # RGB + an RGBA pen: fills blend
        d = ImageDraw.Draw(im, "RGBA")  # see-through fills blend
        for op in self.ops:
            k = op[0]
            if k == "rect":
                (x0, y0, x1, y1), fill, r = op[1], op[2], op[3]
                d.rounded_rectangle(
                    (x0 * ss, y0 * ss, x1 * ss, y1 * ss), radius=r * ss, fill=fill
                ) if r else d.rectangle((x0 * ss, y0 * ss, x1 * ss, y1 * ss), fill=fill)
            elif k == "line":
                pts = [(x * ss, y * ss) for x, y in op[1]]
                if op[4]:
                    for (ax, ay), (bx, by) in itertools.pairwise(pts):
                        n = max(1, int(math.hypot(bx - ax, by - ay) / (12 * ss)))
                        for i in range(0, n, 2):
                            t0, t1 = i / n, min(1, (i + 1) / n)
                            d.line(
                                (
                                    ax + (bx - ax) * t0,
                                    ay + (by - ay) * t0,
                                    ax + (bx - ax) * t1,
                                    ay + (by - ay) * t1,
                                ),
                                fill=op[2],
                                width=op[3] * ss,
                            )
                else:
                    d.line(pts, fill=op[2], width=op[3] * ss, joint="curve")
            elif k == "poly":
                d.polygon([(x * ss, y * ss) for x, y in op[1]], fill=op[2])
            elif k == "circle":
                x, y, r = op[1]
                d.ellipse(
                    ((x - r) * ss, (y - r) * ss, (x + r) * ss, (y + r) * ss), fill=op[2]
                )
            elif k == "wedge":
                cx, cy, r, a0, a1, hole = op[1]
                d.pieslice(
                    ((cx - r) * ss, (cy - r) * ss, (cx + r) * ss, (cy + r) * ss),
                    a0 - 90,
                    a1 - 90,
                    fill=op[2],
                )
                if hole:
                    hr = r * hole
                    d.ellipse(
                        (
                            (cx - hr) * ss,
                            (cy - hr) * ss,
                            (cx + hr) * ss,
                            (cy + hr) * ss,
                        ),
                        fill=(*self.bg, 255),
                    )
            elif k == "text":
                (x, y), s, size, colour, bold, anchor = op[1:]
                f = self.face(size, bold, ss)
                w = f.width(s)
                xx = x * ss - (w / 2 if anchor == "m" else w if anchor == "r" else 0)
                f.draw(d, xx, y * ss, s, (*colour, 255) if len(colour) == 3 else colour)
        im = im.resize((self.w, self.h), Image.LANCZOS)
        im.convert("RGB").save(dest)

    def svg(self, standalone=True):
        hexc = lambda c: "#{:02x}{:02x}{:02x}".format(*tuple(c[:3]))  # noqa: E731
        out = [(f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {self.w} {self.h}" '
               f'font-family="Kanit, \'Noto Sans Thai\', sans-serif" role="img">'),
               f'<rect width="{self.w}" height="{self.h}" fill="{hexc(self.bg)}"/>']  # fmt: skip
        for op in self.ops:
            k = op[0]
            if k == "rect":
                (x0, y0, x1, y1), fill, r = op[1], op[2], op[3]
                out.append(
                    f'<rect x="{x0:.1f}" y="{y0:.1f}" width="{x1 - x0:.1f}" height="{y1 - y0:.1f}" rx="{r:.1f}" fill="{hexc(fill)}"/>'
                )
            elif k == "line":
                pts = " ".join(f"{x:.1f},{y:.1f}" for x, y in op[1])
                dash = ' stroke-dasharray="12 12"' if op[4] else ""
                out.append(
                    f'<polyline points="{pts}" fill="none" stroke="{hexc(op[2])}" stroke-width="{op[3]}" stroke-linejoin="round"{dash}/>'
                )
            elif k == "poly":
                pts = " ".join(f"{x:.1f},{y:.1f}" for x, y in op[1])
                alpha = (
                    f' fill-opacity="{op[2][3] / 255:.2f}"' if len(op[2]) == 4 else ""
                )
                out.append(f'<polygon points="{pts}" fill="{hexc(op[2])}"{alpha}/>')
            elif k == "circle":
                x, y, r = op[1]
                out.append(
                    f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{r:.1f}" fill="{hexc(op[2])}"/>'
                )
            elif k == "wedge":
                cx, cy, r, a0, a1, hole = op[1]
                if a1 - a0 >= 359.99:
                    out.append(
                        f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="{r:.1f}" fill="{hexc(op[2])}"/>'
                    )
                else:
                    p = lambda a, rr, cx=cx, cy=cy: (
                        cx + rr * math.sin(math.radians(a)),
                        cy - rr * math.cos(math.radians(a)),
                    )  # noqa: E731
                    (x0, y0), (x1, y1) = p(a0, r), p(a1, r)
                    big = 1 if a1 - a0 > 180 else 0
                    out.append(
                        f'<path d="M{cx:.1f},{cy:.1f} L{x0:.1f},{y0:.1f} A{r:.1f},{r:.1f} 0 {big} 1 {x1:.1f},{y1:.1f} Z" fill="{hexc(op[2])}"/>'
                    )
                if hole:
                    out.append(
                        f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="{r * hole:.1f}" fill="{hexc(self.bg)}"/>'
                    )
            elif k == "text":
                (x, y), s, size, colour, bold, anchor = op[1:]
                ta = {"l": "start", "m": "middle", "r": "end"}[anchor]
                wt = ' font-weight="600"' if bold else ""
                out.append(
                    f'<text x="{x:.1f}" y="{y:.1f}" font-size="{size:.1f}" fill="{hexc(colour)}" text-anchor="{ta}"{wt}>{html.escape(s)}</text>'
                )
        out.append("</svg>")
        return (
            '<?xml version="1.0" encoding="utf-8"?>\n' if standalone else ""
        ) + "\n".join(out)


# ---------- charts ----------


def draw_chart(cv, kind, labels, series, opts, accent, theme, logo=None):
    W, H = cv.w, cv.h
    u = min(W, H) / 1080  # one unit at 1080
    ink, soft = theme["ink"], theme["soft"]
    pad = 64 * u
    unit = opts.get("unit", "")
    y = pad
    title = opts.get("title", "")
    if title:
        for line in cv.wrap(title, 46 * u, W - 2 * pad, True)[:3]:
            y += 46 * u
            cv.text(pad, y, line, 46 * u, ink, True)
            y += 14 * u
        if len(cv.wrap(title, 46 * u, W - 2 * pad, True)) > 3:
            fail(f"the title is too long for the chart (3 lines at most): {title}")
    if opts.get("note"):
        for line in cv.wrap(opts["note"], 26 * u, W - 2 * pad)[:2]:
            y += 30 * u
            cv.text(pad, y, line, 26 * u, soft)
    pal = colours(
        accent, max(len(series), len(labels) if kind in ("pie", "donut") else 1)
    )
    if len(series) > 1 and kind not in ("pie", "donut"):  # a legend under the title
        y += 26 * u
        x = pad
        for i, (name, _v) in enumerate(series):
            w = cv.width(name, 26 * u) + 60 * u
            if x + w > W - pad:
                x = pad
                y += 40 * u
            cv.rect(x, y + 4 * u, x + 26 * u, y + 30 * u, pal[i], 5 * u)
            cv.text(x + 36 * u, y + 26 * u, name, 26 * u, ink)
            x += w
        y += 30 * u
    bottom = H - pad
    if opts.get("source"):
        cv.text(pad, bottom, opts["source"], 22 * u, soft)
        bottom -= 46 * u
    if logo is not None:
        bottom = min(bottom, H - pad - 50 * u)
    top = y + 40 * u
    box = (pad, top, W - pad, bottom)
    if box[3] - box[1] < 200 * u:
        fail(
            "too much title and legend for the chart's height; shorten them or use ASPECT=4:5"
        )
    {
        "bar": bars,
        "stacked": bars,
        "hbar": hbars,
        "line": lines,
        "area": lines,
        "pie": pie,
        "donut": pie,
    }[kind](cv, kind, labels, series, box, pal, unit, theme, u)


def tick_labels(ticks):
    """Every tick in one scale: 0, 5k, 10k ... or 0, 1M, 2M, never 5,000 beside 25k."""
    top = max(abs(v) for v in ticks)
    div, tag = (
        (1e9, "B")
        if top >= 1e9
        else (1e6, "M")
        if top >= 1e6
        else (1e3, "k")
        if top >= 1e4
        else (1, "")
    )
    step = (
        min((abs(b - a) for a, b in itertools.pairwise(ticks) if b != a), default=1)
        / div
    )
    places = max(0, -math.floor(math.log10(step) + 1e-9)) if step < 1 else 0
    places += 1 if round(step * 10**places, 6) % 1 else 0  # a 2.5 step
    out = []
    for v in ticks:
        x = v / div
        s = f"{x:,.{places}f}" if places else f"{round(x):,}"
        out.append(s + (tag if v else ""))
    return out


def unit_label(unit):
    """The unit shown once by the axis ($ and % read best on the numbers themselves)."""
    return "" if unit in PREFIX_UNITS + ("%",) else unit


def tick_text(s, unit):
    if unit in PREFIX_UNITS:
        return ("-" + unit + s[1:]) if s.startswith("-") else unit + s
    return s + "%" if unit == "%" else s


def axis(cv, lo, hi, box, unit, theme, u, horizontal=False):
    ticks = nice_ticks(lo, hi)
    names = [tick_text(s, unit) for s in tick_labels(ticks)]
    x0, y0, x1, y1 = box
    lab = 24 * u
    span = ticks[-1] - ticks[0]
    word = unit_label(unit)
    if horizontal:
        pos = lambda v: x0 + (v - ticks[0]) / span * (x1 - x0)  # noqa: E731
        for t, name in zip(ticks, names):
            cv.line([(pos(t), y0), (pos(t), y1)], theme["grid"], max(1, round(2 * u)))
            cv.text(pos(t), y1 + 34 * u, name, lab, theme["soft"], anchor="m")
        if word:
            cv.text(x1, y1 + 34 * u + lab * 1.4, word, lab, theme["soft"], anchor="r")
        return pos
    width = max(cv.width(n, lab) for n in names) + 18 * u
    if word:  # the unit over the axis numbers
        y0 += lab * 1.5
        cv.text(x0, y0 - lab * 0.9, word, lab, theme["soft"])
    pos = lambda v: y1 - (v - ticks[0]) / span * (y1 - y0)  # noqa: E731
    for t, name in zip(ticks, names):
        cv.line(
            [(x0 + width, pos(t)), (x1, pos(t))],
            theme["zero"] if t == 0 else theme["grid"],
            max(1, round(2 * u)),
        )
        cv.text(
            x0 + width - 14 * u, pos(t) + 8 * u, name, lab, theme["soft"], anchor="r"
        )
    return pos, width


def labels_fit(cv, labels, slot, size):
    """Category labels in up to 2 lines each, or None when one does not fit its slot."""
    out = []
    for s in labels:
        ls = cv.wrap(s, size, slot * 0.94)
        if len(ls) > 2 or any(cv.width(x, size) > slot * 0.98 for x in ls):
            return None
        out.append(ls)
    return out


def bars(cv, kind, labels, series, box, pal, unit, theme, u):
    x0, y0, x1, y1 = box
    n, m = len(labels), len(series)
    vals = [v or 0 for _s, vs in series for v in vs]
    if kind == "stacked":
        pos_tot = [sum(max(0, s[1][i] or 0) for s in series) for i in range(n)]
        neg_tot = [sum(min(0, s[1][i] or 0) for s in series) for i in range(n)]
        lo, hi = min(neg_tot + [0]), max(pos_tot + [0])
    else:
        lo, hi = min(vals + [0]), max(vals + [0])
    size = 24 * u
    plot_bottom = y1 - 2 * size * 1.3 - 16 * u
    drawn = len(cv.ops)
    pos, aw = axis(cv, lo, hi, (x0, y0, x1, plot_bottom), unit, theme, u)
    slot = (x1 - x0 - aw) / n
    fitted = labels_fit(cv, labels, slot, size)
    if fitted is None:  # long names read better as a bar list
        del cv.ops[drawn:]  # the axis drawn for upright bars goes
        return hbars(
            cv,
            "hbar" if kind == "bar" else kind,
            labels,
            series,
            box,
            pal,
            unit,
            theme,
            u,
        )
    group = slot * 0.72
    bw = group if kind == "stacked" else group / m
    show_values = n * (1 if kind == "stacked" else m) <= 14
    for i in range(n):
        gx = x0 + aw + i * slot + (slot - group) / 2
        if kind == "stacked":
            up, down = 0.0, 0.0
            for k, (_name, vs) in enumerate(series):
                v = vs[i] or 0
                base = up if v >= 0 else down
                cv.rect(gx, pos(base), gx + bw, pos(base + v), pal[k])
                if v >= 0:
                    up += v
                else:
                    down += v
            if show_values:
                cv.text(
                    gx + bw / 2,
                    pos(up) - 12 * u,
                    fmt(up, unit if not unit_label(unit) else "", True),
                    24 * u,
                    theme["ink"],
                    True,
                    "m",
                )
        else:
            for k, (_name, vs) in enumerate(series):
                v = vs[i]
                if v is None:
                    continue
                bx = gx + k * bw
                cv.rect(
                    bx + bw * 0.06,
                    pos(0),
                    bx + bw * 0.94,
                    pos(v),
                    pal[k],
                    min(8 * u, bw * 0.15) if m == 1 else 0,
                )
                if show_values:
                    vy = pos(v) - 12 * u if v >= 0 else pos(v) + 30 * u
                    cv.text(
                        bx + bw / 2,
                        vy,
                        fmt(v, unit if not unit_label(unit) else "", True),
                        (24 if m <= 2 else 20) * u,
                        theme["ink"],
                        True,
                        "m",
                    )
        for j, line in enumerate(fitted[i]):
            cv.text(
                x0 + aw + i * slot + slot / 2,
                plot_bottom + 38 * u + j * size * 1.3,
                line,
                size,
                theme["soft"],
                anchor="m",
            )


def hbars(cv, kind, labels, series, box, pal, unit, theme, u):
    x0, y0, x1, y1 = box
    n, m = len(labels), len(series)
    size = 26 * u
    lw = min((x1 - x0) * 0.42, max(cv.width(s, size) for s in labels) + 24 * u)
    for s in labels:
        if len(cv.wrap(s, size, lw - 20 * u)) > 2:
            fail(f"a label is too long even for a bar list (2 lines at most): {s}")
    vals = [v or 0 for _s, vs in series for v in vs]
    if kind == "stacked":
        tot = [sum(max(0, s[1][i] or 0) for s in series) for i in range(n)]
        neg = [sum(min(0, s[1][i] or 0) for s in series) for i in range(n)]
        lo, hi = min(neg + [0]), max(tot + [0])  # negative parts stack to the left
    else:
        lo, hi = min(vals + [0]), max(vals + [0])
    vw = cv.width(fmt(hi, unit, True), 24 * u) + 20 * u
    pos = axis(
        cv, lo, hi, (x0 + lw, y0, x1 - vw, y1 - 50 * u), unit, theme, u, horizontal=True
    )
    slot = (y1 - 50 * u - y0) / n
    if slot < 30 * u * (m if kind != "stacked" else 1):
        fail(
            f"too many rows for this chart's height ({n}); use ASPECT=9:16 or split the data"
        )
    group = slot * 0.7
    bh = group if kind == "stacked" else group / m
    for i in range(n):
        gy = y0 + i * slot + (slot - group) / 2
        ls = cv.wrap(labels[i], size, lw - 20 * u)
        for j, line in enumerate(ls):
            cv.text(
                x0 + lw - 20 * u,
                gy + group / 2 + size * 0.35 + (j - (len(ls) - 1) / 2) * size * 1.2,
                line,
                size,
                theme["ink"],
                anchor="r",
            )
        if kind == "stacked":
            acc, down = 0.0, 0.0
            for k, (_name, vs) in enumerate(series):
                v = vs[i] or 0
                base = acc if v >= 0 else down
                cv.rect(pos(base), gy, pos(base + v), gy + bh, pal[k])
                if v >= 0:
                    acc += v
                else:
                    down += v
            cv.text(
                pos(acc) + 12 * u,
                gy + bh / 2 + 9 * u,
                fmt(acc, unit if not unit_label(unit) else "", True),
                24 * u,
                theme["ink"],
                True,
            )
        else:
            for k, (_name, vs) in enumerate(series):
                v = vs[i]
                if v is None:
                    continue
                by = gy + k * bh
                cv.rect(
                    pos(0),
                    by + bh * 0.08,
                    pos(v),
                    by + bh * 0.92,
                    pal[k],
                    min(8 * u, bh * 0.2) if m == 1 else 0,
                )
                tx = (
                    pos(v) + 12 * u if v >= 0 else pos(0) + 12 * u
                )  # a loss: its number right of zero
                cv.text(
                    tx,
                    by + bh / 2 + 9 * u,
                    fmt(v, unit if not unit_label(unit) else "", True),
                    24 * u,
                    theme["ink"],
                    True,
                    "l",
                )


def lines(cv, kind, labels, series, box, pal, unit, theme, u):
    x0, y0, x1, y1 = box
    n = len(labels)
    if n < 2:
        fail("a line chart needs 2 or more rows")
    vals = [v for _s, vs in series for v in vs if v is not None]
    lo, hi = min(vals + [0]), max(vals + [0])
    size = 24 * u
    last_w = (
        max(cv.width(fmt(vs[-1] or 0, unit, True), 24 * u) for _s, vs in series)
        + 24 * u
    )
    pos, aw = axis(cv, lo, hi, (x0, y0, x1 - last_w, y1 - 50 * u), unit, theme, u)
    left, right = x0 + aw + 10 * u, x1 - last_w
    px = lambda i: left + i * (right - left) / (n - 1)  # noqa: E731
    widest = max(cv.width(s, size) for s in labels) + 20 * u
    every = max(1, math.ceil(widest / ((right - left) / (n - 1))))
    for i in range(0, n, every):
        cv.text(px(i), y1 - 10 * u, labels[i], size, theme["soft"], anchor="m")
    for k, (_name, vs) in enumerate(series):
        pts = [(px(i), pos(v)) for i, v in enumerate(vs) if v is not None]
        if not pts:
            continue
        if kind == "area":
            c = pal[k]
            cv.poly([(pts[0][0], pos(0))] + pts + [(pts[-1][0], pos(0))], (*c, 70))
        cv.line(pts, pal[k], max(3, round(6 * u)))
        if n <= 24:
            for x, y in pts:
                cv.circle(x, y, 8 * u, pal[k])
                cv.circle(x, y, 4 * u, theme["bg"])
        lx, ly = pts[-1]
        last = next(v for v in reversed(vs) if v is not None)
        cv.text(lx + 16 * u, ly + 9 * u, fmt(last, unit, True), 24 * u, pal[k], True)


def pie(cv, kind, labels, series, box, pal, unit, theme, u):
    if len(series) != 1:
        fail("a pie or donut chart takes one series (one value column)")
    vals = series[0][1]
    if any(v is not None and v < 0 for v in vals):
        fail("a pie or donut chart cannot show negative values; use type: bar")
    items = [(lab, v) for lab, v in zip(labels, vals) if v]
    total = sum(v for _l, v in items)
    if not total:
        fail("all the values are zero")
    x0, y0, x1, y1 = box
    wide = (x1 - x0) > (y1 - y0) * 1.15
    if wide:
        r = min((x1 - x0) * 0.27, (y1 - y0) / 2)
        cx, cy = x0 + r + 10 * u, (y0 + y1) / 2
        lx, ly = cx + r + 60 * u, y0 + 10 * u
    else:
        r = min((x1 - x0) / 2, (y1 - y0) * 0.33)
        cx, cy = (x0 + x1) / 2, y0 + r
        lx, ly = x0, cy + r + 40 * u
    a = 0.0
    for i, (lab, v) in enumerate(items):
        sweep = 360 * v / total
        cv.wedge(
            cx, cy, r, a, a + sweep, pal[i % len(pal)], 0.58 if kind == "donut" else 0
        )
        if sweep >= 16:
            mid = math.radians(a + sweep / 2)
            rr = r * (0.79 if kind == "donut" else 0.64)
            share = f"{100 * v / total:.0f}%"
            cv.text(
                cx + rr * math.sin(mid),
                cy - rr * math.cos(mid) + 10 * u,
                share,
                28 * u,
                (255, 255, 255),
                True,
                "m",
            )
        a += sweep
    if kind == "donut":
        big = max(items, key=lambda x: x[1])
        middle = (
            (f"{100 * big[1] / total:.0f}%", big[0])
            if unit == "%"
            else (fmt(total, unit, True), None)
        )
        cv.text(cx, cy + 4 * u, middle[0], 54 * u, theme["ink"], True, "m")
        cv.text(
            cx,
            cy + 46 * u,
            middle[1] or ("รวม" if THAI.search("".join(labels)) else "total"),
            24 * u,
            theme["soft"],
            anchor="m",
        )
    size = 26 * u
    room = (x1 - lx) if wide else (x1 - x0)
    row = size * 1.7
    if ly + row * len(items) > y1 + 10 * u:
        fail(
            f"too many slices for the legend ({len(items)}); join the small ones into 'other'"
        )
    for i, (lab, v) in enumerate(items):
        yy = ly + i * row
        cv.rect(lx, yy + 4 * u, lx + 26 * u, yy + 30 * u, pal[i % len(pal)], 5 * u)
        share = "" if unit == "%" else f" ({100 * v / total:.0f}%)"
        text = f"{lab}  {fmt(v, unit, True)}{share}"
        while cv.width(text, size) > room - 40 * u and len(lab) > 2:
            lab = lab[:-1]
            text = f"{lab}…  {fmt(v, unit, True)}{share}"
        cv.text(lx + 38 * u, yy + 27 * u, text, size, theme["ink"])


# ---------- the tool ----------


THEMES = {
    "light": {
        "bg": (255, 255, 255),
        "ink": (28, 28, 34),
        "soft": (110, 110, 120),
        "grid": (228, 228, 234),
        "zero": (150, 150, 160),
    },
    "dark": {
        "bg": (22, 23, 28),
        "ink": (236, 236, 242),
        "soft": (160, 160, 172),
        "grid": (52, 54, 62),
        "zero": (120, 122, 132),
    },
}


def read_kpis(path):
    out = []
    for n, raw in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        s = raw.strip()
        if not s or s.startswith("#"):
            continue
        parts = [p.strip() for p in s.split("|")]
        if len(parts) < 2:
            fail(f"{path.name} line {n}: label | value | change")
        out.append((parts[0], parts[1], parts[2] if len(parts) > 2 else ""))
    return out


def dashboard(dest, title, charts, kpis, accent, theme_name):
    t = THEMES[theme_name]
    hexc = lambda c: "#{:02x}{:02x}{:02x}".format(*tuple(c[:3]))  # noqa: E731
    tiles = ""
    for label, value, change in kpis:
        cls = (
            "up"
            if change.strip().startswith("+")
            else "down"
            if change.strip().startswith(("-", "−"))
            else ""
        )
        tiles += (f'<div class="kpi"><div class="label">{html.escape(label)}</div><div class="value">{html.escape(value)}</div>'
                  f'<div class="change {cls}">{html.escape(change)}</div></div>')  # fmt: skip
    cards = "".join(f'<figure class="card">{svg}</figure>' for svg in charts)
    page = f"""<!doctype html>
<html lang="th"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>{html.escape(title)}</title>
<style>
:root {{ --bg: {hexc(t["bg"])}; --ink: {hexc(t["ink"])}; --soft: {hexc(t["soft"])}; --line: {hexc(t["grid"])}; --accent: {hexc(accent)}; }}
* {{ box-sizing: border-box; }}
body {{ margin: 0; background: var(--bg); color: var(--ink); font-family: Kanit, 'Noto Sans Thai', system-ui, sans-serif; }}
main {{ max-width: 1280px; margin: 0 auto; padding: 32px 16px 48px; }}
h1 {{ margin: 0 0 24px; font-size: clamp(24px, 4vw, 36px); color: var(--accent); }}
.kpis {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(180px, 1fr)); gap: 16px; margin-bottom: 24px; }}
.kpi {{ border: 1px solid var(--line); border-radius: 14px; padding: 18px; }}
.label {{ color: var(--soft); font-size: 15px; }}
.value {{ font-size: 32px; font-weight: 600; margin-top: 6px; }}
.change {{ font-size: 15px; margin-top: 4px; color: var(--soft); }}
.change.up {{ color: #1a9c5b; }} .change.down {{ color: #d0353c; }}
.grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 520px), 1fr)); gap: 16px; }}
.card {{ margin: 0; border: 1px solid var(--line); border-radius: 14px; overflow: hidden; }}
.card svg {{ display: block; width: 100%; height: auto; }}
</style></head><body><main><h1>{html.escape(title)}</h1>
<section class="kpis">{tiles}</section><section class="grid">{cards}</section></main></body></html>
"""
    dest.write_text(page, encoding="utf-8")


def chart(src, out):
    """Charts from each pushed .csv (see the module text), and dashboard.html with all of them."""
    import prod_design as pd
    import prod_layout as pl

    src, out = pathlib.Path(src), pathlib.Path(out)
    root = src if src.is_dir() else src.parent
    files = (
        [src]
        if src.is_file()
        else sorted(p for p in root.glob("*.csv") if not p.name.startswith((".", "_")))
    )
    if not files:
        fail("push one or more .csv files: a header row, then label,value rows")
    aspect = os.environ.get("ASPECT", "1:1").strip() or "1:1"
    if aspect not in SIZES:
        fail(f"ASPECT must be one of {', '.join(SIZES)}")
    theme_name = os.environ.get("THEME", "light").strip().lower() or "light"
    if theme_name not in THEMES:
        fail("THEME must be light or dark")
    theme = THEMES[theme_name]
    _name, accent, logo, _font = pd.brand_kit(root)
    font = pl.brand()[4]
    bold = str(font or pl.kanit("Kanit-SemiBold.ttf"))
    reg = str(font or pl.kanit("Kanit-Regular.ttf"))
    fallback = str(pl.kanit("Kanit-Regular.ttf"))
    W, H = SIZES[aspect]
    svgs, rows = [], []
    for f in files:
        labels, series = read_csv(f)
        opts = read_options(f.with_suffix(".txt"))
        opts.setdefault("title", f.stem.replace("_", " "))
        kind = opts.get("type") or pick_type(labels, series)
        cv = Canvas(W, H, theme["bg"], bold, reg, fallback)
        draw_chart(cv, kind, labels, series, opts, accent, theme, logo)
        cv.png(out / f"{f.stem}.png")
        if logo is not None:  # the brand logo, bottom right of the picture
            from PIL import Image

            with Image.open(out / f"{f.stem}.png") as im:
                im = im.convert("RGBA")
            lg = logo.copy()
            lg.thumbnail((round(W * 0.14), round(min(W, H) * 0.045)))
            im.alpha_composite(
                lg,
                (
                    W - round(64 * min(W, H) / 1080) - lg.width,
                    H - round(40 * min(W, H) / 1080) - lg.height,
                ),
            )
            im.convert("RGB").save(out / f"{f.stem}.png")
        svg = cv.svg()
        (out / f"{f.stem}.svg").write_text(svg, encoding="utf-8")
        svgs.append(cv.svg(standalone=False))
        rows.append(f"{f.name}\t{kind}\t{len(labels)} rows, {len(series)} series")
        print(f"{f.name}: {kind} chart -> {f.stem}.png, {f.stem}.svg", flush=True)
    kpis = read_kpis(root / "kpi.txt") if (root / "kpi.txt").is_file() else []
    title = (
        os.environ.get("TITLE", "").strip()
        or os.environ.get("BRAND_NAME", "").strip()
        or "Dashboard"
    )
    dashboard(out / "dashboard.html", title, svgs, kpis, accent, theme_name)
    (out / "chart.txt").write_text("\n".join(rows) + "\n", encoding="utf-8")
    print(
        f"dashboard.html: {len(svgs)} chart(s), {len(kpis)} number tile(s)", flush=True
    )
