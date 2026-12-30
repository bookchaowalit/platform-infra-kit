"""The words over the picture of prod ai stickman: key words in a second colour, a headline that stays at
the top, and a card with a number (a part of prod_stickman.py; plain text for libass, no Blender)."""

import re
import unicodedata

# *word* in a caption or a headline; 2*3*4 and 2 *3 + 4* 5 are sums
KEY = re.compile(
    r"(?<![0-9A-Za-z)*])\*(?!(?<=[0-9] \*)[0-9])([^\s*](?:[^*\n]*[^\s*])?)\*(?![0-9A-Za-z(*])"
)
MARK, OTHER = (
    (255, 221, 64),
    (255, 128, 74),
)  # the colour of a key word, and in a line that is yellow or red itself
INK = (22, 20, 28)
TOP = 0.066  # where the headline begins, of the height


def plain(text):
    """The words without the stars around key words."""
    return KEY.sub(r"\1", text)


def safe(text):
    """Nothing that libass would read as an order."""
    return text.translate(str.maketrans({"\\": "/", "{": "(", "}": ")"}))


def ass(color):
    r, g, b = color
    return f"&H{b:02X}{g:02X}{r:02X}&"


def mark_on(color):
    """A key word is yellow; in a line of a colour of its own it is orange."""
    return MARK if min(color) > 235 else OTHER


def coloured(text, rows, color, mark=None):
    """rows: plain(text) as it was wrapped. The same rows with their key words in another colour."""
    mark, chars, at = mark or mark_on(color), [], 0
    for m in KEY.finditer(text):
        chars += [(c, False) for c in text[at : m.start()]]
        chars += [(c, True) for c in m.group(1)]
        at = m.end()
    chars += [(c, False) for c in text[at:]]
    out, i, now = [], 0, False
    for row in rows:
        line = ""
        for c in row:
            if not c.isspace():
                while i < len(chars) and chars[i][0] != c:
                    i += 1
                on = chars[i][1] if i < len(chars) else False
                i += 1
                if on != now:
                    line += rf"{{\1c{ass(mark if on else color)}}}"
                    now = on
            line += c
        out.append(line)
    return out


def wide(text, size):
    """About how wide words are at a size of libass; marks over and under a letter take no room."""
    return 0.43 * size * sum(unicodedata.category(c) != "Mn" for c in text)


def box(w, h, r):
    """A box with round corners, as libass draws it."""
    k = r * 0.45
    w, h, r = round(w), round(h), round(r)
    a, b, c = round(k), round(w - k), round(h - k)
    return (f"m {r} 0 l {w - r} 0 b {b} 0 {w} {a} {w} {r} l {w} {h - r} b {w} {c} {b} {h} {w - r} {h} "
            f"l {r} {h} b {a} {h} 0 {c} 0 {h - r} l 0 {r} b 0 {a} {a} 0 {r} 0")  # fmt: skip


def headline(head, begin, end, w, h, big, wrap, stamp, pops=True, measure=wide):
    """(its line, how far down it comes)"""
    size = round(big * 1.12)
    text = safe(head["text"])
    while True:  # one long word or many rows make all of it smaller
        rows = [x for row in plain(text).splitlines() for x in wrap(row, size, w * 0.88)]  # fmt: skip
        fits = max((measure(x, size) for x in rows), default=0) <= w * 0.92
        if size <= 12 or (fits and len(rows) * size <= h * 0.24):
            break
        size = round(size * 0.94)
    said = r"\N".join(coloured(text, rows, head["color"], (255, 255, 255) if min(head["color"]) < 200 else None))  # fmt: skip
    pop = r"\fscx70\fscy70\t(0,140,\fscx106\fscy106)\t(140,220,\fscx100\fscy100)" if pops else ""  # fmt: skip
    y = round(h * TOP)
    line = f"Dialogue: 2,{stamp(begin)},{stamp(end)},Big,{{\\an8\\pos({w // 2},{y})\\fs{size}\\1c{ass(head['color'])}{pop}}}{said}"  # fmt: skip
    return line, y + len(rows) * size


def words_on(n, steps):
    """The longest that a number on a card gets, with what comes after it."""
    after = f" {safe(n['after'])}" if n["after"] else ""
    return max((safe(n["before"]) + x[3] for x in steps), key=len) + after


def card_size(longest, room, big, measure=wide):
    """How large that is on a card that is no wider than room."""
    size = big * 1.02
    while size > 4 and measure(longest, size) > room - big * 0.8:
        size *= 0.95
    return round(size)


def pale(color):
    """Too light to be read on white, or to have white words on it."""
    r, g, b = color
    return 0.299 * r + 0.587 * g + 0.114 * b > 140


def card(n, steps, begin, end, middle, top, room, big, stamp, measure=wide, most=None):
    """A number on a card: a coloured title and the number under it, which may run. middle: where on
    the width; room: the widest it may be; most: no larger than the card beside it."""
    title, after = safe(n["title"]), safe(n["after"])
    longest = words_on(n, steps)
    size = min(card_size(longest, room, big, measure), most or 10**6)
    small = big * 0.56
    while title and small > 8 and measure(title, small) > room - big * 0.8:
        small *= 0.95
    small, pad = round(small), round(big * 0.4)
    count, name = (INK, INK) if pale(n["color"]) else (n["color"], (255, 255, 255))
    w = round(min(room, max(measure(longest, size), measure(title, small) if title else 0) + 2 * pad))  # fmt: skip
    high = round(small * 1.12) if title else 0
    body, x, edge = round(size * 1.12), round(middle - w / 2), max(2, round(big * 0.05))
    rows, look = [], rf"\bord{edge}\shad0\3c{ass(INK)}"
    span = f"{stamp(begin + n['at'])},{stamp(end)},Big,"
    come = r"\fad(110,0)"
    rows.append(f"Dialogue: 1,{span}{{\\an7\\pos({x},{top}){look}{come}\\1c{ass(n['color'])}\\p1}}{box(w, high + body, big * 0.2)}")  # fmt: skip
    if title:
        rows.append(f"Dialogue: 2,{span}{{\\an5\\pos({round(middle)},{top + high // 2}){come}\\bord0\\shad0\\fs{small}\\1c{ass(name)}}}{title}")  # fmt: skip
        inside = f"m 0 0 l {w} 0 l {w} {body - round(big * 0.2)} b {w} {body - round(big * 0.09)} {w - round(big * 0.09)} {body} {w - round(big * 0.2)} {body} l {round(big * 0.2)} {body} b {round(big * 0.09)} {body} 0 {body - round(big * 0.09)} 0 {body - round(big * 0.2)}"  # fmt: skip
    else:
        inside = box(w, body, big * 0.2)
    rows.append(f"Dialogue: 2,{span}{{\\an7\\pos({x},{top + high})\\bord0\\shad0{come}\\1c&HFFFFFF&\\p1}}{inside}")  # fmt: skip
    for a, to, _k, text in steps:
        until = end if to is None else begin + to
        words = safe(n["before"]) + text + (f" {after}" if after else "")
        rows.append(f"Dialogue: 3,{stamp(begin + a)},{stamp(until)},Big,{{\\an5\\pos({round(middle)},{top + high + body // 2})\\bord0\\shad0\\fs{size}\\1c{ass(count)}}}{words}")  # fmt: skip
    return rows
