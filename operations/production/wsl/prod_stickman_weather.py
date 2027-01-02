"""Rain, snow, a storm and wind for the outdoor places of prod ai stickman (a part of
prod_stickman_blend.py, which runs inside Blender)."""

import math
import random

import bpy
from prod_stickman_sounds import EVERY, FLASH
from prod_stickman_stage import cone, evenly, material, put

HIGH = 7.0  # metres of falling drops; the same ones come again from above
BACK = {"market": 1.35, "temple": 6.0, "park": 6.0, "beach": 6.0, "road": 4.2, "curve": 6.0, "forest": 5.0, "ruin_yard": 6.0, "bus_stop": 11.0}  # to where they fall  # fmt: skip
GREY = {"rain": (0.36, 0.42, 0.5), "storm": (0.16, 0.19, 0.26), "snow": (0.66, 0.72, 0.8)}  # fmt: skip


def cloud_of(name, rows, m, box):
    """One mesh of many small boxes (x, y, z, wide, deep, tall, how far its top is to the side)."""
    points, faces = [], []
    for x, y, z, w, d, h, side in rows:
        n = len(points)
        for up, shift in ((0, 0.0), (h, side)):
            points += [(x + shift + a * w / 2, y + b * d / 2, z + up) for a, b in ((-1, -1), (1, -1), (1, 1), (-1, 1))]  # fmt: skip
        faces += [(n, n + 1, n + 5, n + 4), (n + 1, n + 2, n + 6, n + 5), (n + 2, n + 3, n + 7, n + 6), (n + 3, n, n + 4, n + 7), (n + 4, n + 5, n + 6, n + 7), (n, n + 3, n + 2, n + 1)]  # fmt: skip
    me = bpy.data.meshes.new(name)
    me.from_pydata(points, [], faces)
    me.materials.append(m)
    o = put(me, box, name)
    o.visible_shadow = False
    return o


def water(name, col, glow, clear):
    m = material(name, col, 0.15, glow)
    m.node_tree.nodes["Principled BSDF"].inputs["Alpha"].default_value = clear
    return m


def flashes(seconds):
    """[(second, how bright from 0 to 1)]: two quick flashes, again and again."""
    out, t = [(0, 0)], FLASH
    while t < seconds:
        out += [(t + at, k) for at, k in ((0, 0), (0.04, 1), (0.1, 0.15), (0.16, 0.8), (0.34, 0))]  # fmt: skip
        t += EVERY
    return out


def lightning(o, strength, seconds, fps):
    """The flashes of a lamp."""
    data = o.data
    for t, k in flashes(seconds):
        data.energy = strength * k
        data.keyframe_insert("energy", frame=1 + t * fps)
    evenly(data)


def fall(kind, place, middle, far, frames, fps, dry=None):
    """What falls or flies around middle; far: metres that the character goes. dry(x, y): it does not
    rain there, under a roof or an umbrella."""
    rnd = random.Random(place["seed"] + 77)
    low, high = middle - far / 2 - 7.5, middle + far / 2 + 7.5
    near, back = -1.9, BACK.get(place["kind"], 4.3)
    area = (high - low) * (back - near)

    def spots(count, side=0.0):
        for _ in range(int(count)):
            x, y = rnd.uniform(low, high), rnd.uniform(near, back)
            z = rnd.uniform(0, HIGH)
            # a slanting drop: where it is at the height of an umbrella
            if not (dry and dry(x - side * (z - 1.9), y)):
                yield x, y, z

    if kind in ("rain", "storm"):
        m = water("rain", (0.72, 0.84, 1.0), 0.5, 0.5)
        hard, lean = (1.5, 0.16) if kind == "storm" else (1.0, 0.0)
        layers = []
        for speed in (8.5, 10.0):
            rows = []
            for x, y, z in spots(area * 4.2 * hard, lean / 0.3):
                h = rnd.uniform(0.22, 0.42)
                rows += [(x + k * HIGH * lean / 0.3, y, z + k * HIGH, 0.0075, 0.0075, h, lean * h / 0.3) for k in (0, 1)]  # fmt: skip
            layers.append((cloud_of("rain", rows, m, (0, 0, 0)), speed, lean / 0.3))
        for i in range(frames):
            for o, speed, side in layers:
                down = speed * i / fps
                o.location = (-side * (down % HIGH), 0, -(down % HIGH))
                o.keyframe_insert("location", frame=i + 1)
        wet = material("puddle", (0.09, 0.11, 0.14), 0.03)
        for n in range(int((high - low) * 0.9)):
            x, y = rnd.uniform(low, high), rnd.uniform(-1.6, 2.3)
            if place["kind"] == "bus_stop" and dry(
                x, y, 0.8
            ):  # a roof keeps the floor dry
                continue
            o = cone(1, 1, 0.006, (x, y, 0.004 + n * 0.0001), wet)
            o.scale = (rnd.uniform(0.25, 0.8), rnd.uniform(0.12, 0.3), 1)
    elif kind == "snow":
        m = material("snow", (0.95, 0.97, 1.0), 0.9, 0.35)
        layers = []
        for n, speed in enumerate((0.8, 1.05, 1.3)):
            rows = []
            for x, y, z in spots(area * 2.4):
                s = rnd.uniform(0.02, 0.042)
                rows += [(x, y, z + k * HIGH, s, s, s, 0) for k in (0, 1)]
            layers.append((cloud_of("snow", rows, m, (0, 0, 0)), speed, n * 2.1))
        for i in range(frames):
            t = i / fps
            for o, speed, a in layers:
                o.location = (0.2 * math.sin(t * 1.1 + a), 0.08 * math.sin(t * 0.8 + a), -(speed * t % HIGH))  # fmt: skip
                o.keyframe_insert("location", frame=i + 1)
        white = material("snow_ground", (0.86, 0.9, 0.96), 0.9)
        for n in range(int((high - low) * 5)):  # it has begun to lie
            o = cone(1, 0.9, 0.03, (rnd.uniform(low, high), rnd.uniform(-3.0, 2.4), 0.004 + n * 0.0002), white)  # fmt: skip
            o.scale = (rnd.uniform(0.3, 1.2), rnd.uniform(0.2, 0.6), 1)
    if kind in ("wind", "storm"):
        long = high - low
        layers = []
        for n, (speed, col) in enumerate(((5.0, (0.55, 0.32, 0.06)), (6.5, (0.2, 0.38, 0.08)), (4.2, (0.62, 0.16, 0.05)))):  # fmt: skip
            rows = []
            for x, y, z in spots(area * 0.11):
                s = rnd.uniform(0.06, 0.12)
                z = 0.15 + z * 0.42
                rows += [(x - k * long, y, z, s, s * 0.55, 0.008, s * 0.4) for k in (0, 1)]  # fmt: skip
            m = material(f"leaf{n}", col, 0.7)
            layers.append((cloud_of("leaves", rows, m, (0, 0, 0)), speed, n * 1.7))
        for i in range(frames):
            t = i / fps
            for o, speed, a in layers:
                o.location = (speed * t % long, 0.1 * math.sin(t * 2 + a), 0.13 * math.sin(t * 3.1 + a))  # fmt: skip
                o.keyframe_insert("location", frame=i + 1)
