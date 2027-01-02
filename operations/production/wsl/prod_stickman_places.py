"""More places of prod ai stickman: a classroom, a hospital, a market, a shop, a skytrain, a beach, a park, a
country road, a temple and a road that winds up a hill (a part of prod_stickman_blend.py, which runs inside Blender). Nothing in
them carries words or the mark of a real brand."""

import itertools
import math

import bpy
from mathutils import Vector as V
from prod_stickman_stage import (
    TIMES, ball, between, cone, cube, evenly, linear, material, plant, put, rod, shape,
)  # fmt: skip


def is_dark(place):
    return TIMES[place["time"]][4] > 0


def colours(name, rows, rough=0.7):
    return [material(f"{name}{k}", linear(c), rough) for k, c in enumerate(rows)]


BRIGHT = ((226, 68, 60), (245, 180, 40), (60, 160, 90), (50, 120, 210), (240, 130, 50), (170, 90, 190))  # fmt: skip


def hall(wall, floor, high=6.0):
    """Indoors: a long floor and a wall behind it, high enough for a tall picture."""
    cube((0, 0, -0.05), (60, 9, 0.1), material("floor", floor, 0.35))
    cube((0, 3.6, high / 2), (60, 0.2, high), material("wall", wall, 0.9))
    cube(
        (0, 3.47, 0.09), (60, 0.06, 0.18), material("skirting", (0.8, 0.79, 0.76), 0.6)
    )


def window(x, z, w, h, white, sky):
    cube((x, 3.48, z), (w, 0.08, h), white, 0.02)
    for dx in (-w / 4, w / 4):
        cube((x + dx, 3.43, z), (w / 2 - 0.09, 0.05, h - 0.14), sky)


def tubes(dark, y=1.2, z=3.6):
    m = material("panel", (1.0, 0.97, 0.92), 0.4, 3.0 if dark else 1.2)
    for x in range(-24, 28, 4):
        cube((x, y, z), (1.8, 0.35, 0.05), m)


def classroom(place, rnd):
    dark = is_dark(place)
    hall((0.62, 0.62, 0.5), (0.4, 0.28, 0.17))
    white, wood = material("white", (0.82, 0.82, 0.8), 0.6), material("wood", (0.46, 0.27, 0.13), 0.5)  # fmt: skip
    green, chalk = material("board", (0.02, 0.13, 0.08), 0.8), material("chalk", (0.8, 0.82, 0.78), 0.9)  # fmt: skip
    steel = material("steel", (0.5, 0.5, 0.54), 0.3)
    sky = material("sky", (0.04, 0.07, 0.2) if dark else (0.6, 0.8, 1.0), 0.4, 1.1)
    books = colours("book", BRIGHT)
    for x in range(-24, 28, 8):
        cube((x, 3.46, 1.85), (3.9, 0.08, 1.6), wood, 0.02)
        cube((x, 3.41, 1.85), (3.7, 0.04, 1.42), green)
        cube((x, 3.34, 1.04), (3.7, 0.14, 0.04), wood)
        for line in range(5):  # chalk lines, no words that could be wrong
            at = x - 1.55
            for _ in range(rnd.randint(2, 4)):
                long = rnd.uniform(0.2, 0.6)
                cube(
                    (at + long / 2, 3.38, 2.35 - line * 0.24),
                    (long, 0.01, 0.035),
                    chalk,
                )
                at += long + 0.1
        o = cone(0.26, 0.26, 0.02, (x + 1.2, 3.38, 1.75), chalk)  # a drawn circle
        o.rotation_euler.x = math.pi / 2
        cone(0.235, 0.235, 0.03, (x + 1.2, 3.38, 1.75), green).rotation_euler.x = math.pi / 2  # fmt: skip
        window(x + 4, 2.0, 2.4, 1.7, white, sky)
        cube((x + 4, 3.2, 0.42), (2.3, 0.4, 0.84), wood, 0.02)
        at = x + 3.0
        while at < x + 5:
            w = rnd.uniform(0.05, 0.1)
            cube((at, 3.2, 1.0), (w, 0.24, rnd.uniform(0.26, 0.36)), rnd.choice(books), 0.005)  # fmt: skip
            at += w + 0.01
    clock = cone(0.24, 0.24, 0.06, (2.6, 3.44, 3.05), white)
    clock.rotation_euler.x = math.pi / 2
    for x in range(-23, 28, 2):
        cube((x, 2.35, 0.72), (1.1, 0.55, 0.05), wood, 0.01)
        cube((x + 0.2, 2.3, 0.77), (0.3, 0.22, 0.05), rnd.choice(books), 0.005)
        for a, b in itertools.product((-0.5, 0.5), (-0.22, 0.22)):
            between(
                rod(0.016, steel), V((x + a, 2.35 + b, 0)), V((x + a, 2.35 + b, 0.7))
            )
        cube((x, 2.95, 0.45), (0.42, 0.4, 0.04), wood, 0.01)
        cube((x, 3.12, 0.75), (0.42, 0.04, 0.34), wood, 0.01)
    tubes(dark)


def hospital(place, rnd):
    dark = is_dark(place)
    hall((0.52, 0.68, 0.68), (0.55, 0.6, 0.6))
    white, steel = material("white", (0.85, 0.87, 0.88), 0.5), material("steel", (0.6, 0.62, 0.65), 0.25)  # fmt: skip
    sheet, blanket = material("sheet", (0.88, 0.9, 0.92), 0.8), material("blanket", (0.16, 0.42, 0.55), 0.85)  # fmt: skip
    curtain = [material("curtain0", (0.3, 0.6, 0.58), 0.9), material("curtain1", (0.36, 0.66, 0.63), 0.9)]  # fmt: skip
    black, glow = material("black", (0.015, 0.02, 0.025), 0.3), material("trace", (0.1, 1.0, 0.45), 0.4, 3.0)  # fmt: skip
    sky = material("sky", (0.04, 0.07, 0.2) if dark else (0.6, 0.8, 1.0), 0.4, 1.1)
    drip, green = material("drip", (0.75, 0.88, 0.95), 0.1), material("sign", (0.02, 0.35, 0.2), 0.5, 0.5)  # fmt: skip
    cube((0, 3.45, 1.1), (60, 0.05, 0.14), green)
    for x in range(-24, 28, 6):
        cube((x, 2.5, 0.5), (2.0, 0.95, 0.12), white, 0.03)
        cube((x, 2.5, 0.65), (1.95, 0.9, 0.18), sheet, 0.07)
        cube((x + 0.35, 2.5, 0.72), (1.25, 0.96, 0.12), blanket, 0.05)
        cube((x - 0.72, 2.5, 0.8), (0.4, 0.6, 0.14), sheet, 0.06)
        for dx in (-1.02, 1.02):
            cube((x + dx, 2.5, 0.75), (0.05, 0.95, 0.6), white, 0.02)
            for dy in (-0.4, 0.4):
                cone(0.06, 0.06, 0.05, (x + dx * 0.9, 2.5 + dy, 0.06), black).rotation_euler.x = math.pi / 2  # fmt: skip
                between(rod(0.02, steel), V((x + dx * 0.9, 2.5 + dy, 0.08)), V((x + dx * 0.9, 2.5 + dy, 0.5)))  # fmt: skip
        between(rod(0.014, steel), V((x - 1.35, 2.8, 0)), V((x - 1.35, 2.8, 2.0)))
        cube((x - 1.25, 2.8, 1.8), (0.16, 0.05, 0.26), drip, 0.02)
        cube((x + 1.5, 3.2, 1.55), (0.62, 0.12, 0.46), black, 0.02)  # the monitor
        cube((x + 1.5, 3.2, 0.7), (0.5, 0.4, 1.2), white, 0.03)
        beat = [
            (-0.26, 0),
            (-0.1, 0),
            (-0.06, 0.1),
            (-0.02, -0.08),
            (0.02, 0),
            (0.26, 0),
        ]
        for a, b in itertools.pairwise(beat):
            between(rod(0.007, glow), V((x + 1.5 + a[0], 3.13, 1.6 + a[1])), V((x + 1.5 + b[0], 3.13, 1.6 + b[1])))  # fmt: skip
        window(x, 2.35, 1.7, 1.2, white, sky)
        for k in range(8):
            cube((x + 2.3 + k * 0.14, 3.1 + 0.05 * (k % 2), 1.35), (0.15, 0.05, 2.3), curtain[k % 2], 0.02)  # fmt: skip
        between(rod(0.012, steel), V((x + 2.1, 3.1, 2.52)), V((x + 3.5, 3.1, 2.52)))
        cube((x + 3.0, 3.44, 3.0), (0.5, 0.05, 0.5), green, 0.03)  # a green cross
        for size in ((0.32, 0.03, 0.1), (0.1, 0.03, 0.32)):
            cube((x + 3.0, 3.4, 3.0), size, white)
    tubes(dark)


def market(place, rnd):
    dark = is_dark(place)
    cube((0, 0, -0.05), (90, 24, 0.1), material("ground", (0.2, 0.18, 0.16), 0.75))
    wood = material("wood", (0.36, 0.2, 0.09), 0.7)
    steel, bulb = material("steel", (0.5, 0.5, 0.52), 0.35), material("bulb", (1.0, 0.72, 0.36), 0.4, 18 if dark else 1)  # fmt: skip
    cloth, cream = colours("cloth", BRIGHT, 0.85), material("cream", (0.85, 0.8, 0.7), 0.85)  # fmt: skip
    goods = colours("goods", ((240, 120, 30), (220, 40, 40), (250, 200, 50), (90, 170, 60), (140, 60, 130), (120, 190, 80)), 0.5)  # fmt: skip
    leaf = material("leaf", (0.07, 0.28, 0.07), 0.7)
    back = [material(f"back{k}", c, 0.9) for k, c in enumerate(((0.3, 0.24, 0.2), (0.2, 0.26, 0.3), (0.34, 0.28, 0.18)))]  # fmt: skip
    for i, x in enumerate(range(-30, 34, 3)):
        cube((x, 6.6, 3.2), (2.96, 1, 6.4 + (i % 3) * 0.6), back[i % 3], 0.02)
        c = cloth[i % 6]
        cube((x, 2.7, 0.42), (2.4, 1.1, 0.84), wood, 0.02)
        for k in range(3):  # sloping trays of fruit
            tray = cube(
                (x - 0.78 + k * 0.78, 2.55, 0.94), (0.72, 0.9, 0.08), cream, 0.01
            )
            tray.rotation_euler.x = 0.28
            m = goods[(i * 3 + k) % 6]
            for a, b in itertools.product(range(5), range(5)):
                y = -0.34 + b * 0.17
                ball(0.075, m, (x - 0.78 + k * 0.78 - 0.27 + a * 0.135, 2.55 + y, 1.04 + y * 0.28 + 0.03 * ((a + b) % 2)))  # fmt: skip
        for k in range(8):  # a striped roof of cloth
            o = cube((x - 1.31 + k * 0.375, 2.5, 2.62), (0.375, 2.1, 0.03), c if k % 2 else cream)  # fmt: skip
            o.rotation_euler.x = 0.22
            cube((x - 1.31 + k * 0.375, 1.47, 2.3), (0.375, 0.02, 0.22), c if k % 2 else cream)  # fmt: skip
        for dx in (-1.42, 1.42):
            between(rod(0.025, steel), V((x + dx, 1.95, 0)), V((x + dx, 1.95, 2.48)))
            between(rod(0.025, steel), V((x + dx, 3.4, 0)), V((x + dx, 3.4, 2.82)))
        between(rod(0.006, wood), V((x, 2.1, 2.5)), V((x, 2.1, 2.05)))
        ball(0.07, bulb, (x, 2.1, 2.0))
        for k in range(4):  # hanging greens
            at = (x - 0.9 + k * 0.6, 3.2, 2.0)
            for _ in range(4):
                ball(0.09, leaf if k % 2 else goods[2], (at[0] + rnd.uniform(-0.08, 0.08), at[1], at[2] + rnd.uniform(-0.2, 0.2))).scale = (1, 1, 1.6)  # fmt: skip


def shop(place, rnd):
    hall((0.7, 0.72, 0.74), (0.62, 0.62, 0.6))
    white, steel = material("white", (0.86, 0.86, 0.86), 0.4), material("steel", (0.55, 0.56, 0.6), 0.3)  # fmt: skip
    cold = material("cold", (0.75, 0.9, 1.0), 0.5, 1.3)
    frame = material("frame", (0.03, 0.035, 0.04), 0.3)
    goods = colours("goods", BRIGHT, 0.4)
    stripe = colours("stripe", ((36, 140, 90), (245, 150, 40)), 0.5)
    for z, m in ((3.2, stripe[0]), (3.42, stripe[1])):
        cube((0, 3.44, z), (60, 0.06, 0.2), m)
    for i, x in enumerate(range(-24, 28, 4)):
        if i % 2:  # shelves
            cube((x, 3.4, 1.2), (3.4, 0.08, 2.4), white, 0.01)
            for level in (0.2, 0.72, 1.24, 1.76):
                cube((x, 3.15, level), (3.4, 0.5, 0.04), white, 0.008)
                cube((x, 2.89, level), (3.4, 0.015, 0.07), stripe[1])
                at = x - 1.62
                while at < x + 1.55:
                    m, h, w = rnd.choice(goods), rnd.uniform(0.2, 0.38), rnd.uniform(0.09, 0.17)  # fmt: skip
                    for _ in range(rnd.randint(2, 3)):
                        if at + w > x + 1.68:
                            break
                        cube(
                            (at + w / 2, 3.05, level + 0.02 + h / 2),
                            (w, 0.2, h),
                            m,
                            0.012,
                        )
                        at += w + 0.015
        else:  # cold drinks behind doors
            cube((x, 3.42, 1.25), (3.5, 0.06, 2.4), cold)
            for k in range(4):
                left = x - 1.72 + k * 0.86
                for level in (0.25, 0.75, 1.25, 1.75):
                    cube((left + 0.43, 3.28, level), (0.8, 0.24, 0.025), steel)
                    for a in range(6):
                        m = goods[(k + round(level * 4) + a // 3) % 6]
                        put(shape("rod", m, (0.045, 0.045, 0.26)), (left + 0.12 + a * 0.125, 3.22, level + 0.145))  # fmt: skip
                for dx in (0.0, 0.86):
                    cube((left + dx, 3.12, 1.25), (0.05, 0.06, 2.4), frame)
                cube((left + 0.76, 3.07, 1.25), (0.02, 0.03, 0.7), steel, 0.008)
            for z in (0.06, 2.45):
                cube((x, 3.12, z), (3.5, 0.08, 0.1), frame)
    tubes(is_dark(place), z=3.75)


def train(place, rnd):
    """In a skytrain: the town goes past behind the windows."""
    dark = is_dark(place)
    wall, steel = material("wall", (0.75, 0.77, 0.8), 0.4), material("steel", (0.65, 0.66, 0.7), 0.2)  # fmt: skip
    seat = material("seat", (0.05, 0.22, 0.55), 0.5)
    cube((0, 1.0, -0.05), (60, 11, 0.1), material("floor", (0.3, 0.31, 0.33), 0.35))
    cube((0, 3.1, 0.55), (60, 0.12, 1.1), wall)
    cube((0, 3.1, 2.85), (60, 0.12, 0.9), wall)
    if not place.get("open"):  # the camera over a crowd looks in from above
        cube((0, 1.2, 3.3), (60, 4.0, 0.08), wall)
    glow = material("panel", (1.0, 0.97, 0.92), 0.4, 3.0)
    cube((0, 1.6, 3.24), (60, 0.3, 0.03), glow)
    strap, stripe = material("strap", (0.95, 0.65, 0.05), 0.5), material("stripe", (0.02, 0.3, 0.2), 0.4)  # fmt: skip
    cube((0, 3.03, 2.55), (60, 0.02, 0.1), stripe)
    for x in range(-24, 28, 2):
        cube((x, 3.1, 1.75), (0.28, 0.12, 1.4), wall, 0.02)
        if x % 8:  # room for doors between the benches
            cube((x, 2.72, 0.42), (1.94, 0.5, 0.1), seat, 0.04)
            cube((x, 2.98, 0.75), (1.94, 0.1, 0.55), seat, 0.04)
            cube((x, 2.8, 0.18), (1.9, 0.3, 0.36), wall)
        else:
            between(rod(0.022, steel), V((x + 1, 2.4, 0)), V((x + 1, 2.4, 3.25)))
        for k in range(3):
            a = V((x - 0.7 + k * 0.7, 1.7, 2.75))
            between(rod(0.012, strap), a, a - V((0, 0, 0.45)))
            cube(a - V((0, 0, 0.52)), (0.16, 0.025, 0.12), strap, 0.02)
    between(rod(0.02, steel), V((-30, 1.7, 2.75)), V((30, 1.7, 2.75)))
    # outside
    tones = [material(f"tower{k}", c, 0.8) for k, c in enumerate(((0.05, 0.06, 0.12), (0.08, 0.07, 0.13), (0.04, 0.08, 0.12)) if dark else ((0.45, 0.55, 0.68), (0.6, 0.6, 0.66), (0.5, 0.62, 0.62)))]  # fmt: skip
    lit = material("lit", (1.0, 0.72, 0.35), 0.5, 2.2) if dark else material("pane", (0.12, 0.2, 0.3), 0.2)  # fmt: skip
    long, fps = place["frames"] / place["fps"], place["fps"]
    for y, speed, gap in ((13, 11, 4.2), (24, 6, 6.5)):
        x = -34.0
        while x < 34 + speed * long:
            w, h = rnd.uniform(0.6, 0.85) * gap, rnd.uniform(4, 13) * y / 16
            tower = cube((x, y, h / 2 - 6), (w, 3, h + 6), rnd.choice(tones))
            parts = [tower]
            for a, b in itertools.product(range(int(w / 0.8)), range(int(h / 1.1))):
                if rnd.random() < 0.55:
                    pane = cube((a * 0.8 - w / 2 + 0.5, -1.52, h / 2 - b * 1.1 + 2.2), (0.42, 0.03, 0.6), lit)  # fmt: skip
                    pane.parent = tower
            for o in parts:
                o.keyframe_insert("location", index=0, frame=1)
                o.location.x -= speed * long
                o.keyframe_insert("location", index=0, frame=1 + long * fps)
                evenly(o)
            x += gap


# ---------- outdoors ----------


def clouds(place, rnd, y=90):
    if is_dark(place):
        return
    m = material("cloud", (1, 1, 1), 0.9, 0.55)
    for k in range(-7, 8):
        x, z = k * 17 + rnd.uniform(-5, 5), rnd.uniform(24, 46)
        for _ in range(6):
            r = rnd.uniform(2.2, 4.2)
            ball(1, m, (x + rnd.uniform(-6, 6), y + rnd.uniform(-2, 2), z + rnd.uniform(-1, 1.4))).scale = (r * 1.5, r, r * 0.75)  # fmt: skip


def hills(y, col, rnd, high=9):
    m = material(f"hills{y}", col, 0.95)
    for k in range(-9, 10):
        w = rnd.uniform(14, 24)
        ball(1, m, (k * 15 + rnd.uniform(-4, 4), y, -1.5)).scale = (w, 6, rnd.uniform(0.5, 1) * high)  # fmt: skip


def tree(x, y, size, bark, leaf, rnd):
    trunk = rod(0.11 * size, bark)
    between(trunk, V((x, y, 0)), V((x, y, 1.6 * size)))
    out = [trunk]
    for _ in range(9):
        at = (x + rnd.uniform(-0.7, 0.7) * size, y + rnd.uniform(-0.5, 0.5) * size, (2.2 + rnd.uniform(-0.4, 0.8)) * size)  # fmt: skip
        out.append(ball(1, rnd.choice(leaf), at))
        out[-1].scale = (0.62 * size,) * 3
    return out


def palm(x, y, tall, bark, leaf, rnd):
    top, lean = V((x, y, 0)), rnd.uniform(-0.16, 0.16)
    for k in range(9):
        nxt = top + V((lean * (0.4 + k * 0.16), 0, tall / 9))
        between(rod(0.13 - 0.006 * k, bark), top, nxt)
        top = nxt
    for k in range(9):
        a = k * math.tau / 9 + rnd.uniform(-0.15, 0.15)
        way = V((math.cos(a), math.sin(a), 0))
        at = top
        for n in range(4):  # a leaf bends down on its way out
            nxt = at + way * 0.42 + V((0, 0, 0.2 - 0.2 * n))
            o = ball(1, leaf, (at + nxt) / 2)
            o.rotation_mode = "QUATERNION"
            o.rotation_quaternion = (nxt - at).to_track_quat("X", "Z")
            o.scale = (0.3, 0.17 - 0.03 * n, 0.03)
            at = nxt
    for k in range(3):
        ball(
            0.11,
            bark,
            top + V((0.13 * math.cos(k * 2.1), 0.13 * math.sin(k * 2.1), -0.1)),
        )


def green(rnd_name="leaf"):
    return [material(f"{rnd_name}{k}", c, 0.75) for k, c in enumerate(((0.06, 0.25, 0.06), (0.1, 0.33, 0.08), (0.15, 0.38, 0.08)))]  # fmt: skip


def beach(place, rnd):
    dark = is_dark(place)
    cube((0, -26, -0.05), (240, 66, 0.1), material("sand", (0.72, 0.52, 0.3), 0.95))
    cube((0, 7.6, -0.046), (240, 1.6, 0.1), material("wet", (0.4, 0.27, 0.15), 0.3))
    cube((0, 158, -0.07), (900, 300, 0.1), material("sea", (0.02, 0.16, 0.24) if dark else (0.02, 0.34, 0.42), 0.12))  # fmt: skip
    foam = material("foam", (0.9, 0.95, 0.95), 0.8)
    for y, z in ((8.3, 0.0), (10.5, -0.015), (14, -0.015)):
        for k in range(-60, 60):
            o = ball(1, foam, (k * 1.5 + rnd.uniform(-0.3, 0.3), y + 0.25 * math.sin(k * 0.9), z))  # fmt: skip
            o.scale = (rnd.uniform(0.5, 1.0) if y > 9 else 1.0, 0.09, 0.03)
    bark, leaf = material("bark", (0.24, 0.15, 0.08), 0.9), material("palm", (0.06, 0.27, 0.07), 0.7)  # fmt: skip
    cloth, white, wood = colours("cloth", BRIGHT, 0.85), material("white", (0.88, 0.86, 0.82), 0.8), material("wood", (0.5, 0.32, 0.17), 0.7)  # fmt: skip
    for x in range(-42, 48, 7):
        palm(x + rnd.uniform(-1, 1), 4.8 + rnd.uniform(-0.5, 0.5), rnd.uniform(3.6, 4.8), bark, leaf, rnd)  # fmt: skip
    for i, x in enumerate(range(-39, 46, 7)):
        between(rod(0.03, white), V((x, 3.2, 0)), V((x, 3.2, 2.15)))
        for k in range(8):  # an umbrella in two colours
            a = k * math.tau / 8
            o = cube((x + 0.5 * math.cos(a), 3.2 + 0.5 * math.sin(a), 2.08), (0.98, 0.76, 0.03), cloth[i % 6] if k % 2 else white)  # fmt: skip
            o.rotation_euler = (0, 0.32, a)
        for dx in (-0.75, 0.75):
            cube((x + dx, 2.9, 0.32), (0.62, 1.1, 0.06), wood, 0.02)
            cube((x + dx, 3.5, 0.6), (0.62, 0.06, 0.7), wood, 0.02).rotation_euler.x = -0.5  # fmt: skip
            for a in (-0.25, 0.25):
                cube((x + dx + a, 2.9, 0.15), (0.05, 1.0, 0.3), wood)
    ball(0.2, cloth[0], (2.4, 1.9, 0.2))
    hills(150, (0.05, 0.12, 0.16) if dark else (0.18, 0.38, 0.36), rnd, 11)
    hull = material("hull", (0.42, 0.16, 0.06), 0.6)
    for x, y in ((-9, 34), (15, 46), (4, 70)):  # boats far out
        ball(1, hull, (x, y, 0.15)).scale = (3.4, 0.7, 0.55)
        cube((x, y, 1.0), (2.2, 0.8, 0.9), white, 0.05)
        cube((x, y, 1.55), (2.6, 1.0, 0.1), cloth[2])
    clouds(place, rnd, 200)


def park(place, rnd):
    dark = is_dark(place)
    cube((0, 20, -0.06), (300, 160, 0.1), material("grass", (0.13, 0.34, 0.07), 0.95))
    cube((0, 0.4, -0.05), (300, 3.4, 0.1), material("path", (0.55, 0.45, 0.34), 0.9))
    edge = material("edge", (0.6, 0.58, 0.54), 0.8)
    for y in (-1.35, 2.15):
        cube((0, y, 0.02), (300, 0.12, 0.1), edge)
    bark, leaves = material("bark", (0.2, 0.12, 0.06), 0.9), green()
    wood, iron = material("wood", (0.42, 0.23, 0.1), 0.6), material("iron", (0.03, 0.035, 0.04), 0.4)  # fmt: skip
    bulb, flowers = material("bulb", (1.0, 0.85, 0.6), 0.4, 16 if dark else 0.6), colours("flower", BRIGHT)  # fmt: skip
    for x in range(-44, 50, 6):
        tree(x + rnd.uniform(-1, 1), 5.6 + rnd.uniform(-0.6, 1.4), rnd.uniform(1.2, 1.7), bark, leaves, rnd)  # fmt: skip
        tree(x + 3 + rnd.uniform(-1, 1), 12 + rnd.uniform(-2, 2), rnd.uniform(1.6, 2.4), bark, leaves, rnd)  # fmt: skip
        for k in range(3):  # a bench
            cube((x + 2.4, 2.75 + k * 0.14, 0.45), (1.6, 0.11, 0.04), wood, 0.01)
            cube((x + 2.4, 3.2, 0.62 + k * 0.14), (1.6, 0.04, 0.11), wood, 0.01)
        for dx in (-0.7, 0.7):
            cube((x + 2.4 + dx, 2.95, 0.22), (0.05, 0.5, 0.44), iron)
            cube((x + 2.4 + dx, 3.23, 0.65), (0.05, 0.04, 0.6), iron)
        between(rod(0.035, iron), V((x, 2.7, 0)), V((x, 2.7, 2.7)))
        ball(0.17, bulb, (x, 2.7, 2.82))
        for _ in range(14):
            at = (x - 1.7 + rnd.uniform(-1.1, 1.1), 3.1 + rnd.uniform(-0.45, 0.45), 0.2)
            ball(0.1, leaves[0], (at[0], at[1], 0.08))
            ball(0.06, rnd.choice(flowers), at)
    towers = [material(f"tower{k}", c, 0.9) for k, c in enumerate(((0.05, 0.07, 0.13), (0.07, 0.08, 0.14)) if dark else ((0.5, 0.62, 0.74), (0.58, 0.66, 0.76)))]  # fmt: skip
    for k in range(-14, 15):
        h = rnd.uniform(8, 26)
        cube((k * 8 + rnd.uniform(-2, 2), 80, h / 2), (rnd.uniform(4, 7), 4, h), towers[k % 2])  # fmt: skip
    clouds(place, rnd, 110)


def road(place, rnd):
    """A country road through rice fields: long enough to drive on."""
    dark = is_dark(place)
    cube((0, 30, -0.09), (700, 240, 0.1), material("field", (0.16, 0.36, 0.05), 0.95))
    cube((0, 0.6, -0.05), (700, 5.6, 0.1), material("road", (0.06, 0.062, 0.07), 0.6))
    cube((0, 4.0, -0.07), (700, 1.4, 0.1), material("verge", (0.4, 0.26, 0.12), 0.95))
    cube((0, -3.0, -0.07), (700, 1.8, 0.1), material("verge2", (0.4, 0.26, 0.12), 0.95))
    line, yellow = material("line", (0.85, 0.85, 0.82), 0.7), material("yellow", (0.9, 0.55, 0.04), 0.7)  # fmt: skip
    for y in (-2.0, 3.2):
        cube((0, y, 0.002), (700, 0.1, 0.006), line)
    for k in range(-90, 91):
        cube((k * 2.4, 1.05, 0.002), (1.3, 0.1, 0.006), yellow)
    rice = [material(f"rice{k}", c, 0.9) for k, c in enumerate(((0.2, 0.44, 0.05), (0.27, 0.5, 0.07)))]  # fmt: skip
    for k in range(14):
        cube((0, 6.2 + k * 1.5, 0.1), (500, 0.55, 0.42), rice[k % 2], 0.05)
    bank = material("bank", (0.34, 0.24, 0.12), 0.95)
    for k in range(-16, 17):
        cube((k * 14, 17, 0.12), (0.5, 24, 0.5), bank)
    bark, palms, leaves = material("bark", (0.2, 0.12, 0.06), 0.9), material("palm", (0.06, 0.25, 0.06), 0.7), green()  # fmt: skip
    pole, wire = material("pole", (0.42, 0.4, 0.38), 0.8), material("wire", (0.02, 0.02, 0.02), 0.5)  # fmt: skip
    for k in range(-12, 13):
        x = k * 13
        between(rod(0.09, pole), V((x, 4.6, 0)), V((x, 4.6, 6.2)))
        cube((x, 4.6, 5.8), (0.1, 1.3, 0.1), pole)
        for y in (4.05, 5.15):
            for n in range(6):  # wires hang between the poles
                a, b = n / 6, (n + 1) / 6
                p, q = (V((x + 13 * s, y, 5.9 - 2.4 * s * (1 - s))) for s in (a, b))
                between(rod(0.012, wire), p, q)
        if k % 2:
            palm(x + rnd.uniform(3, 9), 9 + rnd.uniform(0, 8), rnd.uniform(4.5, 6.5), bark, palms, rnd)  # fmt: skip
        else:
            tree(x + rnd.uniform(3, 9), 28 + rnd.uniform(-3, 6), rnd.uniform(2.2, 3.4), bark, leaves, rnd)  # fmt: skip
    hut, roof = material("hut", (0.42, 0.25, 0.12), 0.85), material("thatch", (0.5, 0.36, 0.16), 0.95)  # fmt: skip
    for x in (-95, -48, 11, 58, 104):  # a hut in the field
        cube((x, 16, 1.4), (3, 2.4, 1.6), hut, 0.02)
        for a, b in itertools.product((-1.3, 1.3), (-1, 1)):
            between(rod(0.08, hut), V((x + a, 16 + b, 0)), V((x + a, 16 + b, 0.8)))
        for side in (1, -1):
            cube((x, 16 + side * 0.8, 2.75), (3.9, 2.0, 0.12), roof, 0.03).rotation_euler.x = -side * 0.62  # fmt: skip
    hills(130, (0.03, 0.06, 0.11) if dark else (0.2, 0.36, 0.36), rnd, 24)
    hills(105, (0.03, 0.07, 0.08) if dark else (0.13, 0.32, 0.2), rnd, 13)
    clouds(place, rnd, 170)


def winding(y):
    """Where the middle of the winding road is, and how high the hill, so far behind the front road. Its bends
    grow with the distance: from the front they look alike."""
    k = math.log((max(y, 3.0) + 8) / 11) / math.log(98 / 11)
    return 0.2 * (max(y, 3.0) + 8) * math.sin(k * 2.5 * math.pi), slope(y)


def slope(y):
    up = max(0.0, y - 5.5)
    return 0.3 * up * up / (up + 7)


def sheet(name, points, faces, mats, which):
    """One mesh of many flat pieces; which: the material of each."""
    me = bpy.data.meshes.new(name)
    me.from_pydata(points, [], faces)
    for m in mats:
        me.materials.append(m)
    me.polygons.foreach_set("material_index", which)
    me.update()
    return put(me, name=name)


def curve(place, rnd):
    """A road that winds up a hill behind them in the shape of an S; in front it goes along the street."""
    dark = is_dark(place)
    tar = material("road", (0.06, 0.062, 0.07) if dark else (0.17, 0.17, 0.185), 0.6)
    meadow = [material(f"meadow{k}", c, 0.95) for k, c in enumerate(((0.16, 0.38, 0.06), (0.21, 0.44, 0.08), (0.28, 0.48, 0.09)))]  # fmt: skip
    cube((0, -30, -0.09), (500, 71, 0.1), meadow[0])
    cube((0, 0.6, -0.05), (500, 5.0, 0.1), tar)
    white, yellow = material("line", (0.88, 0.88, 0.84), 0.7), material("yellow", (0.9, 0.55, 0.04), 0.7)  # fmt: skip
    for y in (-1.75, 2.95):
        cube((0, y, 0.002), (500, 0.1, 0.006), white)
    for k in range(-90, 91):
        cube((k * 2.4, 1.0, 0.002), (1.3, 0.1, 0.006), yellow)
    # the hill, in fields of three greens
    xs, ys = [-130 + 5 * i for i in range(53)], [5.5 + 1.5 * j for j in range(66)]
    rows = [(x, y, slope(y) - 0.04) for y in ys for x in xs]
    n = len(xs)
    faces = [(j * n + i, j * n + i + 1, (j + 1) * n + i + 1, (j + 1) * n + i) for j in range(len(ys) - 1) for i in range(n - 1)]  # fmt: skip
    which = [(j // 6 + (i + j // 6 * 2) // 5) % 3 for j in range(len(ys) - 1) for i in range(n - 1)]  # fmt: skip
    sheet("hill", rows, faces, meadow, which)
    at = [3.0 + 0.6 * k for k in range(150)]

    def band(name, side, wide, up, m, spots):
        """A strip along the road: so far beside its middle, so wide."""
        points = []
        for y in spots:
            x, ahead = winding(y)[0], winding(y + 0.1)[0]
            z = slope(y + 1.6) + up * (
                1 + y / 5
            )  # flat from side to side, over the grass
            d = V((ahead - x, 0.1, 0)).normalized()
            for s in (side - wide / 2, side + wide / 2):
                px, py = x + d.y * s, y - d.x * s
                points.append((px, py, z))
        quads = [(2 * k, 2 * k + 1, 2 * k + 3, 2 * k + 2) for k in range(len(spots) - 1)]  # fmt: skip
        return sheet(name, points, quads, [m], [0] * len(quads))

    for name, spots in (("bend", at[:5]), ("bends", at[4:])):  # the near end lies flat
        band(f"{name}_edge", 0, 4.5, 0.006, material(f"{name}_verge", (0.62, 0.5, 0.3), 0.95), spots)  # fmt: skip
        band(name, 0, 3.7, 0.02, tar, spots)
        for side in (-1.62, 1.62):
            band(f"{name}_line", side, 0.14, 0.03, white, spots)
    for k in range(3, 149, 5):
        band("dash", 0, 0.15, 0.03, yellow, at[k : k + 3])
    post, red = material("post", (0.9, 0.9, 0.88), 0.6), material("post_red", (0.75, 0.08, 0.05), 0.6)  # fmt: skip
    bark, leaves = material("bark", (0.2, 0.12, 0.06), 0.9), green()
    for k in range(8, 146, 4):  # posts where it bends
        y = at[k]
        x, z = winding(y)
        for side in (-2.5, 2.5):
            cube((x + side, y, slope(y) + 0.3), (0.13, 0.13, 0.75), post, 0.02)
            cube((x + side, y, slope(y) + 0.56), (0.14, 0.14, 0.12), red)
    for _ in range(150):
        y = rnd.uniform(9, 94)
        x = rnd.uniform(-1, 1) * (12 + y)
        # not on the road, nor in front of a bend further up
        behind = [y + 1.5 * k for k in range(-2, 13)]
        if min(abs(x * (b + 6) / (y + 6) - winding(b)[0]) for b in behind) < 4.4 + y / 30:  # fmt: skip
            continue
        size = rnd.uniform(1.0, 1.7) * (1 + y / 90)
        trunk = tree(x, y, size, bark, leaves, rnd)
        for o in trunk:
            o.location.z += slope(y) - 0.1
    flowers = colours("flower", BRIGHT)
    for _ in range(170):
        y = rnd.uniform(3.7, 12)
        x = rnd.uniform(-26, 26)
        if abs(x - winding(y)[0]) > 2.9:
            z = slope(y)
            ball(0.12, leaves[1], (x, y, z + 0.02))
            ball(0.07, rnd.choice(flowers), (x, y, z + 0.17))
    wall, roof = material("house", (0.86, 0.8, 0.68), 0.85), material("roof", (0.62, 0.2, 0.1), 0.8)  # fmt: skip
    glow = material("window", (1.0, 0.72, 0.32), 0.5, 2.4) if dark else material("window", (0.12, 0.2, 0.28), 0.3)  # fmt: skip
    for x, y in ((-15, 27), (17, 40), (-27, 58), (31, 70)):
        z = slope(y)
        cube((x, y, z + 1.3), (4.2, 3.2, 3.2), wall, 0.03)
        for side in (1, -1):
            cube((x, y + side * 0.95, z + 3.5), (5.0, 2.6, 0.16), roof, 0.03).rotation_euler.x = -side * 0.7  # fmt: skip
        for dx in (-1.1, 1.1):
            cube((x + dx, y - 1.62, z + 1.7), (0.8, 0.06, 0.9), glow)
    hills(140, (0.03, 0.06, 0.11) if dark else (0.22, 0.38, 0.4), rnd, 44)
    hills(118, (0.03, 0.07, 0.08) if dark else (0.15, 0.34, 0.22), rnd, 32)
    clouds(place, rnd, 190)


def temple(place, rnd):
    """A Thai temple court: a hall with a roof in steps and golden chedis."""
    dark = is_dark(place)
    cube((0, 20, -0.05), (300, 160, 0.1), material("court", (0.62, 0.58, 0.5), 0.8))
    joint = material("joint", (0.42, 0.38, 0.32), 0.9)
    for k in range(-30, 31):
        cube((k * 1.5, 0, 0.002), (0.03, 9, 0.005), joint)
    for y in (-3, -1.5, 0, 1.5, 3):
        cube((0, y, 0.002), (90, 0.03, 0.005), joint)
    white, gold = material("white", (0.85, 0.82, 0.75), 0.7), material("gold", (0.9, 0.55, 0.1), 0.25, 0.12)  # fmt: skip
    gold.node_tree.nodes["Principled BSDF"].inputs["Metallic"].default_value = 0.6
    red, tile = material("red", (0.42, 0.05, 0.03), 0.6), [material("tile0", (0.55, 0.13, 0.03), 0.6), material("tile1", (0.05, 0.25, 0.1), 0.6)]  # fmt: skip
    glow = material("window", (1.0, 0.65, 0.25), 0.5, 2.0) if dark else red
    cube((0, 4.4, 0.45), (90, 0.3, 0.9), white, 0.03)  # the wall round the court
    cube((0, 4.4, 0.95), (90, 0.42, 0.12), tile[0], 0.03)
    for x in range(-44, 46, 2):
        cube((x, 4.4, 0.6), (0.34, 0.4, 1.2), white, 0.03)
        cone(0.18, 0.0, 0.34, (x, 4.4, 1.38), gold)
    for x in (-32, 0, 32):
        cube((x, 13, 0.5), (11, 5, 1.0), white, 0.05)
        cube((x, 13.4, 2.6), (9, 3.6, 3.4), white, 0.03)
        for k in range(8):
            between(rod(0.17, red), V((x - 4.55 + k * 1.3, 11.1, 1.0)), V((x - 4.55 + k * 1.3, 11.1, 4.2)))  # fmt: skip
            cone(0.2, 0.3, 0.3, (x - 4.55 + k * 1.3, 11.1, 4.2), gold)
        for k in range(4):
            at = x - 3.25 + k * 2.16
            cube((at, 11.58, 2.5), (0.9, 0.06, 1.7), gold, 0.02)
            cube((at, 11.54, 2.45), (0.66, 0.06, 1.45), glow)
        for step, (w, z, d) in enumerate(((12.0, 4.9, 3.6), (9.4, 6.0, 3.0), (6.8, 7.0, 2.4))):  # fmt: skip
            for side in (1, -1):
                slab = cube((x, 13.2 + side * d * 0.36, z), (w, d, 0.16), tile[0], 0.02)
                slab.rotation_euler.x = -side * 0.75
                band = cube((x, 13.2 + side * d * 0.36, z + 0.02), (w - 1.0, d * 0.62, 0.18), tile[1], 0.02)  # fmt: skip
                band.rotation_euler.x = -side * 0.75
                for end in (-1, 1):
                    edge = cube((x + end * w / 2, 13.2 + side * d * 0.36, z + 0.05), (0.2, d + 0.1, 0.24), gold, 0.03)  # fmt: skip
                    edge.rotation_euler.x = -side * 0.75
            top = z + d * 0.36 * math.tan(0.75)
            for end in (-1, 1):  # the horns on the ends of the ridge
                a = V((x + end * w / 2, 13.2, top))
                between(rod(0.09, gold), a, a + V((end * 0.25, 0, 0.6)))
                cone(0.09, 0.0, 0.6, a + V((end * 0.25, 0, 0.88)), gold)
    for x in (-24, -12, 12, 24):  # chedis
        z = 0.0
        for r, h in ((2.6, 0.6), (2.2, 0.5), (1.85, 0.5)):
            cone(r, r * 0.96, h, (x, 12, z + h / 2), white)
            z += h
        ball(1, gold, (x, 12, z + 0.5)).scale = (1.55, 1.55, 1.6)
        z += 1.9
        cube((x, 12, z), (0.9, 0.9, 0.4), gold, 0.03)
        for k in range(9):
            r = 0.52 - 0.05 * k
            cone(r, r * 0.85, 0.2, (x, 12, z + 0.3 + k * 0.2), gold)
        cone(0.08, 0.0, 1.6, (x, 12, z + 2.9), gold)
    pot, leaf = material("pot", (0.55, 0.22, 0.12), 0.8), material("leaf", (0.06, 0.26, 0.09), 0.6)  # fmt: skip
    bark, leaves = material("bark", (0.2, 0.12, 0.06), 0.9), green("tree")
    for x in range(-42, 46, 6):
        plant(x + 1.5, 3.5, 0.0, pot, leaf, rnd)
        tree(x + 3 + rnd.uniform(-1, 1), 22 + rnd.uniform(-1, 3), rnd.uniform(1.8, 2.6), bark, leaves, rnd)  # fmt: skip
    clouds(place, rnd, 110)


PLACES = {f.__name__: f for f in (classroom, hospital, market, shop, train, beach, park, road, temple, curve)}  # fmt: skip
SKY = (0.3, 0.58, 1.0)  # of the outdoor places by day
OUTDOORS = {"market": 1.8, "beach": 2.6, "park": 2.2, "road": 2.4, "temple": 2.4, "curve": 2.4, "forest": 1.4, "ruin_yard": 1.6, "bus_stop": 2.0}  # how strong the sun is  # fmt: skip
