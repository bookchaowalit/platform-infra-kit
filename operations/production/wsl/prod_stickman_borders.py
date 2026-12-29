"""Makes prod_stickman_borders.json, the borders of the map of prod ai stickman, from two files of
Natural Earth (public domain, github.com/nvkelso/natural-earth-vector, folder geojson):

  python3 prod_stickman_borders.py ne_10m_admin_1_states_provinces.geojson \
      ne_50m_admin_0_countries.geojson prod_stickman_borders.json

Only needed to change the borders. A border that two areas share is simplified once, so that they
still touch. With babel installed the countries have their Thai names too. The world shows who runs
a place, as Natural Earth does; it takes no side in a dispute."""

import json
import math
import pathlib
import sys

DETAIL = {
    "thailand": 0.008,
    "world": 0.09,
}  # degrees that a simplified border may be off
LEAST = {
    "thailand": 0.0004,
    "world": 0.12,
}  # square degrees: smaller islands are left out
TINY = {
    "thailand": 0.0008,
    "world": 0.25,
}  # square degrees: smaller ones are drawn as a round dot
DIGITS = {"thailand": 3, "world": 2}
# the Thai names in the file are wrong for some (it calls Bangkok เชียงใหม่), so they are here
THAI = """10 กรุงเทพมหานคร 11 สมุทรปราการ 12 นนทบุรี 13 ปทุมธานี 14 พระนครศรีอยุธยา 15 อ่างทอง 16 ลพบุรี
17 สิงห์บุรี 18 ชัยนาท 19 สระบุรี 20 ชลบุรี 21 ระยอง 22 จันทบุรี 23 ตราด 24 ฉะเชิงเทรา 25 ปราจีนบุรี
26 นครนายก 27 สระแก้ว 30 นครราชสีมา 31 บุรีรัมย์ 32 สุรินทร์ 33 ศรีสะเกษ 34 อุบลราชธานี 35 ยโสธร
36 ชัยภูมิ 37 อำนาจเจริญ 38 บึงกาฬ 39 หนองบัวลำภู 40 ขอนแก่น 41 อุดรธานี 42 เลย 43 หนองคาย
44 มหาสารคาม 45 ร้อยเอ็ด 46 กาฬสินธุ์ 47 สกลนคร 48 นครพนม 49 มุกดาหาร 50 เชียงใหม่ 51 ลำพูน 52 ลำปาง
53 อุตรดิตถ์ 54 แพร่ 55 น่าน 56 พะเยา 57 เชียงราย 58 แม่ฮ่องสอน 60 นครสวรรค์ 61 อุทัยธานี 62 กำแพงเพชร
63 ตาก 64 สุโขทัย 65 พิษณุโลก 66 พิจิตร 67 เพชรบูรณ์ 70 ราชบุรี 71 กาญจนบุรี 72 สุพรรณบุรี 73 นครปฐม
74 สมุทรสาคร 75 สมุทรสงคราม 76 เพชรบุรี 77 ประจวบคีรีขันธ์ 80 นครศรีธรรมราช 81 กระบี่ 82 พังงา 83 ภูเก็ต
84 สุราษฎร์ธานี 85 ระนอง 86 ชุมพร 90 สงขลา 91 สตูล 92 ตรัง 93 พัทลุง 94 ปัตตานี 95 ยะลา 96 นราธิวาส"""
SHORT = {"TH-10": ["กรุงเทพ", "กรุงเทพฯ", "กทม", "กทม.", "Bangkok"], "TH-14": ["อยุธยา", "Ayutthaya"], "TH-30": ["โคราช", "Korat"]}  # fmt: skip


def rings_of(geometry):
    """[[outer ring, hole, ...], ...], each ring without its repeated last point."""
    parts = geometry["coordinates"]
    parts = [parts] if geometry["type"] == "Polygon" else parts
    return [[[tuple(p[:2]) for p in r[:-1]] for r in part] for part in parts]


def area(ring):
    return abs(sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(ring, ring[1:] + ring[:1]))) / 2  # fmt: skip


def off(p, a, b):
    """How far p is from the line a-b."""
    dx, dy = b[0] - a[0], b[1] - a[1]
    n = dx * dx + dy * dy
    k = max(0, min(1, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / n)) if n else 0
    return math.dist(p, (a[0] + k * dx, a[1] + k * dy))


def simpler(line, detail):
    """Douglas-Peucker: the ends stay, and every point that is more than detail off."""
    keep, todo = {0, len(line) - 1}, [(0, len(line) - 1)]
    while todo:
        a, b = todo.pop()
        far, k = max(((off(line[i], line[a], line[b]), i) for i in range(a + 1, b)), default=(0, 0))  # fmt: skip
        if far > detail:
            keep.add(k)
            todo += [(a, k), (k, b)]
    return [line[i] for i in sorted(keep)]


def joints(rings):
    """The points where the borders of three areas meet, or a shared border begins."""
    beside = {}
    for r in rings:
        for i, p in enumerate(r):
            beside.setdefault(p, set()).add(frozenset((r[i - 1], r[(i + 1) % len(r)])))
    return {p for p, pairs in beside.items() if len(pairs) > 1}


def smaller(ring, ends, detail):
    """A ring cut at the joints; each piece is simplified the same way from both of its sides."""
    at = [i for i, p in enumerate(ring) if p in ends]
    if len(at) < 2:  # an island, or one that touches at a point
        first = at[0] if at else ring.index(min(ring))
        ring = ring[first:] + ring[:first]
        far = max(range(len(ring)), key=lambda i: math.dist(ring[0], ring[i]))
        at = [0, far]
    out = []
    for a, b in zip(at, at[1:] + [at[0] + len(ring)]):
        line = [ring[i % len(ring)] for i in range(a, b + 1)]
        turned = line[-1] < line[0] or (line[-1] == line[0] and line[-2] < line[1])
        line = simpler(line[::-1] if turned else line, detail)
        out += (line[::-1] if turned else line)[:-1]
    return out


def blunt(ring):
    """Without needles: a corner that turns right back would be drawn as a long line."""
    k = 0
    while k < len(ring) > 3:
        a, p, b = ring[k - 1], ring[k], ring[(k + 1) % len(ring)]
        u, v = (a[0] - p[0], a[1] - p[1]), (b[0] - p[0], b[1] - p[1])
        n = math.hypot(*u) * math.hypot(*v)
        if n == 0 or (u[0] * v[0] + u[1] * v[1]) / n > 0.985:
            ring, k = ring[:k] + ring[k + 1 :], max(0, k - 2)
        else:
            k += 1
    return ring


def dot(ring, size, digits):
    """A small island as eight points around its middle."""
    x, y = (sum(p[k] for p in ring) / len(ring) for k in (0, 1))
    r = math.sqrt(size / math.pi)
    turns = [k * math.pi / 4 for k in range(8)]
    return [(round(x + r * math.cos(a), digits), round(y + r * math.sin(a), digits)) for a in turns]  # fmt: skip


def made(rows, of):
    """{code: {names, parts}} from [(code, names, geometry)]."""
    parts = {code: rings_of(g) for code, _names, g in rows}
    ends = joints([r for ps in parts.values() for part in ps for r in part])
    out = {}
    for code, names, _g in rows:
        big = max(area(part[0]) for part in parts[code])
        kept = []
        for part in parts[code]:
            if area(part[0]) < min(LEAST[of], big):
                continue
            rings = []
            for r in part:
                small = [tuple(round(x, DIGITS[of]) for x in p) for p in smaller(r, ends, DETAIL[of])]  # fmt: skip
                small = [p for p, q in zip(small, small[1:] + small[:1]) if p != q]
                small = blunt(small)
                if (
                    len(small) < 3 or area(small) < TINY[of]
                ):  # its corners are finer than the line that is drawn around it
                    small = dot(r, TINY[of], DIGITS[of])
                rings.append([list(p) for p in small])
            kept.append(rings)
        out[code] = {"names": list(dict.fromkeys(n for n in names if n)), "parts": kept}  # fmt: skip
    return dict(sorted(out.items()))


def thai_names():
    try:
        from babel import Locale
    except ImportError:
        return {}
    return dict(Locale("th").territories)


def main(provinces, countries, dest):
    words, rows = THAI.split(), []
    names = {f"TH-{n}": name for n, name in zip(words[::2], words[1::2])}
    for f in json.loads(pathlib.Path(provinces).read_text("utf-8"))["features"]:
        p = f["properties"]
        if p["adm0_a3"] == "THA":
            code = p["iso_3166_2"]
            rows.append((code, [names[code], p["name"], p["name_en"], *SHORT.get(code, [])], f["geometry"]))  # fmt: skip
    world, thai = [], thai_names()
    for f in json.loads(pathlib.Path(countries).read_text("utf-8"))["features"]:
        p = f["properties"]
        code = p["ISO_A2_EH"] if p["ISO_A2_EH"] != "-99" else p["ADM0_A3"]
        if code != "AQ":
            world.append((code, [thai.get(code), p["NAME"], p["NAME_LONG"], p["ADM0_A3"]], f["geometry"]))  # fmt: skip
    data = {"thailand": made(rows, "thailand"), "world": made(world, "world")}
    text = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
    pathlib.Path(dest).write_text(text.replace('},"', '},\n"') + "\n", "utf-8")


if __name__ == "__main__":
    if len(sys.argv) != 4:
        sys.exit(__doc__)
    main(*sys.argv[1:])
