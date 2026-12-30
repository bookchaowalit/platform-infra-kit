"""A kitchen, a gym, a bank and an airport for prod ai stickman (a part of prod_stickman_blend.py,
which runs inside Blender). Nothing in them carries words or the mark of a real brand."""

import itertools
import math

from mathutils import Vector as V
from prod_stickman_places import BRIGHT, colours, hall, is_dark, tubes, window
from prod_stickman_stage import (
    ball, between, cone, cube, material, plant, rod,
)  # fmt: skip


def upright(low, high, tall, loc, m):
    """A round thing that looks to the camera, like a clock."""
    o = cone(low, high, tall, loc, m)
    o.rotation_euler.x = math.pi / 2
    return o


def line(r, m, a, b):
    o = rod(r, m)
    between(o, V(a), V(b))
    return o


def kitchen(place, rnd):
    dark = is_dark(place)
    hall((0.78, 0.7, 0.55), (0.42, 0.3, 0.2))
    front, top = material("front", (0.16, 0.36, 0.38), 0.55), material("top", (0.82, 0.8, 0.76), 0.3)  # fmt: skip
    steel, black = material("steel", (0.55, 0.56, 0.58), 0.25), material("black", (0.02, 0.02, 0.025), 0.3)  # fmt: skip
    white, wood = material("white", (0.86, 0.86, 0.84), 0.4), material("wood", (0.45, 0.26, 0.12), 0.5)  # fmt: skip
    tile = [material("tile0", (0.86, 0.85, 0.8), 0.3), material("tile1", (0.72, 0.82, 0.8), 0.3)]  # fmt: skip
    sky, fire = material("sky", (0.04, 0.07, 0.2) if dark else (0.6, 0.8, 1.0), 0.4, 1.1), material("fire", (0.1, 0.35, 1.0), 0.4, 6)  # fmt: skip
    pots = colours("pot", BRIGHT, 0.35)
    leaf, clay = material("leaf", (0.07, 0.3, 0.08), 0.6), material("clay", (0.6, 0.27, 0.14), 0.8)  # fmt: skip
    fruit = colours("fruit", ((225, 50, 40), (250, 190, 40), (120, 180, 60)), 0.4)
    for x in range(-20, 24, 8):
        for k in range(8):  # cupboards below
            at = x - 2.8 + k * 0.7
            cube((at, 3.12, 0.44), (0.68, 0.66, 0.84), front, 0.012)
            cube((at, 2.77, 0.76), (0.3, 0.03, 0.025), steel)
        cube((x - 0.35, 3.1, 0.9), (5.7, 0.74, 0.06), top, 0.012)
        for a, b in itertools.product(range(19), range(3)):
            cube((x - 3.05 + a * 0.3, 3.49, 1.08 + b * 0.28), (0.29, 0.02, 0.27), tile[(a + b) % 2])  # fmt: skip
        # the stove, with a pot that cooks
        cube((x - 1.4, 3.1, 0.945), (0.8, 0.6, 0.03), black, 0.01)
        cube((x - 1.4, 2.765, 0.45), (0.62, 0.02, 0.5), black, 0.02)
        for dx in (-0.2, 0.2):
            cone(0.1, 0.1, 0.03, (x - 1.4 + dx, 3.1, 0.97), fire)
        cone(0.15, 0.16, 0.2, (x - 1.6, 3.1, 1.08), pots[0])
        cone(0.165, 0.14, 0.03, (x - 1.6, 3.1, 1.19), steel)
        cone(0.12, 0.16, 0.06, (x - 1.2, 3.1, 1.01), black)
        line(0.014, black, (x - 1.06, 3.06, 1.03), (x - 0.74, 2.95, 1.08))
        cone(0.5, 0.2, 0.36, (x - 1.4, 3.25, 2.1), steel)
        cube((x - 1.4, 3.35, 2.75), (0.34, 0.28, 1.1), steel, 0.01)
        window(x + 0.85, 1.98, 1.5, 0.98, white, sky)
        cube((x + 0.85, 3.05, 0.935), (0.72, 0.44, 0.02), steel, 0.01)  # the sink
        line(0.018, steel, (x + 0.85, 3.35, 0.93), (x + 0.85, 3.35, 1.24))
        line(0.018, steel, (x + 0.85, 3.35, 1.24), (x + 0.85, 3.1, 1.2))
        for at in (x - 2.7, x + 2.1):  # cupboards above
            cube((at, 3.3, 2.15), (0.72, 0.36, 0.9), front, 0.012)
            cube((at + 0.26, 3.1, 1.86), (0.025, 0.03, 0.2), steel)
        for k in range(4):
            cone(0.05, 0.05, rnd.uniform(0.13, 0.2), (x - 2.85 + k * 0.14, 3.3, 1.02), pots[(k + 1) % 6])  # fmt: skip
        board = cube((x - 0.35, 3.05, 0.95), (0.46, 0.3, 0.025), wood, 0.008)
        board.rotation_euler.z = 0.12
        for k in range(5):
            ball(0.05, fruit[k % 3], (x - 0.5 + 0.08 * k, 3.02 + 0.05 * (k % 2), 1.01))
        cube((x + 3.05, 3.05, 1.0), (0.9, 0.8, 2.0), white, 0.04)  # the fridge
        cube((x + 3.05, 2.64, 1.32), (0.88, 0.012, 0.012), steel)
        for z in (1.62, 0.95):
            line(0.014, steel, (x + 2.7, 2.6, z - 0.16), (x + 2.7, 2.6, z + 0.16))
        for k in range(4):
            cube((x + 2.95 + 0.14 * (k % 2), 2.64, 1.6 + 0.1 * k), (0.08, 0.012, 0.07), pots[k])  # fmt: skip
        plant(x + 1.75, 3.2, 0.93, clay, leaf, rnd)
    tubes(dark, z=3.5)


def gym(place, rnd):
    dark = is_dark(place)
    hall((0.2, 0.22, 0.26), (0.1, 0.1, 0.115))
    black, steel = material("black", (0.02, 0.02, 0.025), 0.45), material("steel", (0.6, 0.61, 0.64), 0.25)  # fmt: skip
    red, mirror = material("red", (0.72, 0.05, 0.04), 0.5), material("mirror", (0.55, 0.62, 0.68), 0.12)  # fmt: skip
    stripe, glow = material("stripe", (0.95, 0.55, 0.05), 0.5, 0.6), material("glow", (0.2, 0.8, 1.0), 0.4, 2.0)  # fmt: skip
    plates = colours("plate", ((200, 40, 40), (40, 90, 190), (240, 190, 40), (30, 32, 36)), 0.5)  # fmt: skip
    mats = colours("mat", ((60, 120, 200), (120, 70, 170), (50, 150, 110)), 0.8)
    cube((0, 3.47, 2.85), (60, 0.05, 0.12), stripe)
    for x in range(-20, 28, 8):
        for k in range(3):
            cube((x - 2.4 + k * 1.24, 3.45, 1.45), (1.2, 0.05, 2.2), mirror)
        for z in (0.42, 0.82, 1.18):  # a rack of dumbbells
            shelf = cube((x - 1.2, 3.1, z), (3.3, 0.36, 0.05), black, 0.01)
            shelf.rotation_euler.x = 0.2
            for k in range(8):
                at, r = x - 2.6 + k * 0.4, 0.05 + 0.008 * k
                m = plates[(k // 2) % 4]
                line(0.014, steel, (at, 2.94, z + 0.1), (at, 3.26, z + 0.1))
                for y in (2.95, 3.25):
                    upright(r, r, 0.09, (at, y, z + 0.1), m)
        for dx in (-2.95, 0.55):
            cube((x + dx, 3.15, 0.65), (0.07, 0.4, 1.3), black, 0.01)
        # a treadmill
        cube((x + 2.2, 2.75, 0.14), (1.7, 0.72, 0.16), black, 0.04)
        cube((x + 2.2, 2.75, 0.225), (1.45, 0.5, 0.015), material("belt", (0.06, 0.06, 0.07), 0.9))  # fmt: skip
        for y in (2.42, 3.08):
            line(0.03, steel, (x + 2.9, y, 0.2), (x + 3.05, y, 1.25))
            line(0.024, black, (x + 3.02, y, 1.02), (x + 2.45, y, 0.98))
        cube((x + 3.05, 2.75, 1.32), (0.08, 0.72, 0.36), black, 0.02).rotation_euler.y = -0.3  # fmt: skip
        cube((x + 3.0, 2.75, 1.34), (0.05, 0.5, 0.2), glow).rotation_euler.y = -0.3
        # a bag to punch, and a ball
        line(0.012, steel, (x + 4.2, 2.6, 6), (x + 4.2, 2.6, 1.95))
        cone(0.19, 0.19, 1.1, (x + 4.2, 2.6, 1.32), red)
        for z in (0.95, 1.7):
            cone(0.194, 0.194, 0.05, (x + 4.2, 2.6, z), black)
        ball(0.33, mats[(x // 8) % 3], (x + 5.0, 2.9, 0.33))
        cube((x - 0.2, 1.95, 0.012), (1.9, 0.62, 0.024), mats[(x // 8 + 1) % 3], 0.01)
        roll = cone(0.1, 0.1, 0.6, (x + 1.05, 3.1, 0.1), mats[(x // 8 + 2) % 3])
        roll.rotation_euler.x = math.pi / 2
        cone(0.1, 0.085, 0.2, (x - 3.4, 2.6 + rnd.uniform(-0.1, 0.1), 0.1), black)
    tubes(dark, z=3.7)


def bank(place, rnd):
    dark = is_dark(place)
    hall((0.68, 0.66, 0.6), (0.5, 0.47, 0.42))
    marble, wood = material("marble", (0.84, 0.82, 0.78), 0.25), material("wood", (0.28, 0.14, 0.07), 0.4)  # fmt: skip
    gold, rope = material("gold", (0.85, 0.55, 0.14), 0.25), material("rope", (0.5, 0.03, 0.05), 0.8)  # fmt: skip
    glass = material("glass", (0.7, 0.86, 0.9), 0.05)
    glass.node_tree.nodes["Principled BSDF"].inputs["Alpha"].default_value = 0.28
    steel, black = material("steel", (0.52, 0.54, 0.57), 0.22), material("black", (0.02, 0.02, 0.025), 0.35)  # fmt: skip
    green, lamp = material("green", (0.05, 0.26, 0.18), 0.6), material("lamp", (1.0, 0.8, 0.5), 0.5, 4 if dark else 1.4)  # fmt: skip
    pot, leaf = material("pot", (0.82, 0.8, 0.76), 0.5), material("leaf", (0.06, 0.28, 0.09), 0.6)  # fmt: skip
    note = material("note", (0.1, 0.4, 0.16), 0.8)
    cube((0, 3.45, 2.85), (60, 0.08, 0.5), green)
    cube((0, 3.42, 2.58), (60, 0.08, 0.05), gold)
    for x in range(-20, 28, 8):
        for dx in (-3.6, 3.1):  # columns
            cone(0.22, 0.2, 5.6, (x + dx, 3.25, 2.9), marble)
            cube((x + dx, 3.25, 0.12), (0.6, 0.55, 0.24), marble, 0.02)
        cube((x - 0.4, 2.85, 0.52), (5.0, 0.55, 1.04), wood, 0.02)
        cube((x - 0.4, 2.8, 1.07), (5.2, 0.72, 0.07), marble, 0.02)
        for k in range(4):
            at = x - 2.2 + k * 1.2
            cube((at, 2.56, 0.52), (0.9, 0.03, 0.72), green, 0.01)
            cube((at, 2.75, 1.62), (1.06, 0.02, 0.95), glass)
            cube((at + 0.58, 2.75, 1.62), (0.05, 0.05, 1.0), gold)
            cube((at, 2.98, 1.3), (0.4, 0.04, 0.28), black, 0.01)  # a screen
            cone(0.13, 0.05, 0.12, (at + 0.32, 2.98, 1.6), lamp)
            for j in range(rnd.randint(2, 4)):
                cube((at - 0.3, 2.62, 1.12 + 0.025 * j), (0.2, 0.1, 0.022), note)
        # the door of the vault
        upright(0.95, 0.95, 0.16, (x + 4.6, 3.4, 1.3), steel)
        upright(0.8, 0.8, 0.12, (x + 4.6, 3.28, 1.3), material("door", (0.66, 0.68, 0.71), 0.2))  # fmt: skip
        for k in range(10):
            a = k * math.pi / 5
            upright(0.045, 0.045, 0.05, (x + 4.6 + 0.68 * math.cos(a), 3.2, 1.3 + 0.68 * math.sin(a)), gold)  # fmt: skip
        for k in range(3):
            a = k * math.pi / 3 + 0.3
            d = (0.36 * math.cos(a), 0.36 * math.sin(a))
            line(0.025, gold, (x + 4.6 - d[0], 3.14, 1.3 - d[1]), (x + 4.6 + d[0], 3.14, 1.3 + d[1]))  # fmt: skip
        upright(0.09, 0.09, 0.08, (x + 4.6, 3.12, 1.3), gold)
        for k in range(4):  # where people wait in a line
            at = x - 2.4 + k * 1.35
            cone(0.15, 0.13, 0.04, (at, 1.95, 0.02), gold)
            line(0.022, gold, (at, 1.95, 0.02), (at, 1.95, 0.92))
            ball(0.04, gold, (at, 1.95, 0.95))
            if k:
                last = V((at - 1.35, 1.95, 0.86))
                for j in range(1, 7):
                    q = j / 6
                    b = V((at - 1.35 + 1.35 * q, 1.95, 0.86 - 0.2 * math.sin(q * math.pi)))  # fmt: skip
                    line(0.024, rope, last, b)
                    last = b
        plant(x + 3.1, 2.55, 0.0, pot, leaf, rnd)
        upright(0.3, 0.3, 0.06, (x - 0.4, 3.38, 2.86), marble)
        line(0.014, black, (x - 0.4, 3.33, 2.86), (x - 0.4, 3.33, 3.04))
        line(0.014, black, (x - 0.4, 3.33, 2.86), (x - 0.27, 3.33, 2.8))
    tubes(dark, z=3.9)


def plane(x, y, z, white, blue, dark, steel):
    """An aircraft from the side, its nose to the right, without the mark of a company."""
    o = ball(1, white, (x, y, z))
    o.scale = (5.6, 0.95, 0.95)
    o = ball(1, blue, (x - 0.2, y - 0.02, z - 0.16))
    o.scale = (5.3, 0.94, 0.84)
    for k in range(15):
        ball(0.095, dark, (x - 3.0 + k * 0.42, y - 0.93, z + 0.2)).scale = (1, 0.4, 1.3)
    cube((x + 4.55, y - 0.42, z + 0.3), (0.5, 0.2, 0.2), dark, 0.03)
    fin = cube((x - 4.9, y, z + 1.45), (1.1, 0.12, 2.0), blue, 0.04)
    fin.rotation_euler.y = -0.5
    wing = cube((x - 0.4, y - 2.2, z - 0.35), (1.5, 3.6, 0.12), white, 0.04)
    wing.rotation_euler.z = -0.4
    engine = cone(0.36, 0.3, 1.2, (x + 0.1, y - 1.9, z - 0.8), steel)
    engine.rotation_euler.y = -math.pi / 2
    for dx in (-1.2, 3.4):
        line(0.07, steel, (x + dx, y, z - 0.7), (x + dx, y, z - 1.5))
        upright(0.24, 0.24, 0.3, (x + dx, y, z - 1.6), dark)


def airport(place, rnd):
    dark = is_dark(place)
    cube((0, 0, -0.05), (60, 9, 0.1), material("floor", (0.56, 0.57, 0.58), 0.22))
    cube((0, 24, -0.4), (160, 40, 0.1), material("apron", (0.3, 0.31, 0.33), 0.8))
    white, steel = material("white", (0.86, 0.87, 0.88), 0.4), material("steel", (0.5, 0.52, 0.55), 0.25)  # fmt: skip
    black, seat = material("black", (0.02, 0.022, 0.03), 0.4), material("seat", (0.06, 0.2, 0.42), 0.6)  # fmt: skip
    blue, line_ = material("blue", (0.05, 0.3, 0.6), 0.4), material("yellow", (0.95, 0.7, 0.05), 0.6)  # fmt: skip
    green, amber = material("led0", (0.15, 1.0, 0.4), 0.4, 2.5), material("led1", (1.0, 0.65, 0.1), 0.4, 2.5)  # fmt: skip
    bags = colours("suitcase", BRIGHT, 0.45)
    for x in range(-30, 34, 3):  # a wall of glass: only its frame is there
        cube((x, 3.6, 3.0), (0.1, 0.16, 6.0), white, 0.01)
    for z in (0.12, 2.9, 5.9):
        cube((0, 3.6, z), (62, 0.18, 0.14), white, 0.01)
    for x in (-24, -8, 8, 24):
        plane(x + 1.0, 14, 2.1, white, blue, black, steel)
    for x in range(-80, 84, 8):
        cube((x, 10.5, -0.34), (4, 0.18, 0.01), line_)
        cube((x, 40, 1.4), (8.2, 6, 2.6 + (x % 5) * 0.5), material("far", (0.46, 0.52, 0.58), 0.9))  # fmt: skip
    for x in range(-24, 28, 8):
        for z in (3.42, 3.28):
            line(0.02, steel, (x - 1.9, 3.1, 6), (x - 1.9, 3.1, z))
            line(0.02, steel, (x + 0.9, 3.1, 6), (x + 0.9, 3.1, z))
        cube(
            (x - 0.5, 3.1, 2.75), (3.2, 0.14, 1.15), black, 0.03
        )  # the board: no words
        for row in range(5):
            at = x - 1.95
            for k, long in enumerate((0.34, 0.9, 0.3, 0.5)):
                wide = long * rnd.uniform(0.75, 1.0)
                cube((at + wide / 2, 3.02, 3.16 - row * 0.2), (wide, 0.01, 0.075), green if k == 3 and row % 3 else amber)  # fmt: skip
                at += long + 0.2
        for k in range(5):  # seats in a row
            at = x - 2.6 + k * 0.62
            cube((at, 2.62, 0.45), (0.54, 0.5, 0.07), seat, 0.03)
            cube((at, 2.88, 0.8), (0.54, 0.07, 0.62), seat, 0.03).rotation_euler.x = -0.15  # fmt: skip
        line(0.035, steel, (x - 2.9, 2.68, 0.38), (x + 0.2, 2.68, 0.38))
        for dx in (-2.5, -0.2):
            line(0.03, steel, (x + dx, 2.68, 0.0), (x + dx, 2.68, 0.38))
        for k in range(2):  # luggage that stands there
            at, m, h = x + 1.4 + k * 0.55, bags[(x // 8 + 3 * k) % 6], 0.62 - 0.14 * k
            cube((at, 2.6, 0.08 + h / 2), (0.42, 0.26, h), m, 0.04)
            for dx in (-0.1, 0.1):
                cube((at + dx, 2.46, 0.08 + h / 2), (0.02, 0.02, h * 0.86), black)
                line(0.008, steel, (at + dx, 2.7, 0.08 + h), (at + dx, 2.7, 0.35 + h))
            line(0.014, black, (at - 0.11, 2.7, 0.36 + h), (at + 0.11, 2.7, 0.36 + h))
        cone(0.24, 0.24, 1.0, (x + 3.6, 2.9, 0.5), steel)
        cone(0.26, 0.26, 0.06, (x + 3.6, 2.9, 1.02), black)
    tubes(dark, z=5.2)


PLACES = {f.__name__: f for f in (kitchen, gym, bank, airport)}
