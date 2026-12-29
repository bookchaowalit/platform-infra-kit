"""The vehicles of prod ai stickman, built from simple shapes (a part of prod_stickman_blend.py, which
runs inside Blender). Sizes and seats are in prod_stickman_ride.py; x goes ahead, y to the left."""

import math

import bpy
import prod_stickman_ride as rides
from mathutils import Vector as V
from prod_stickman_stage import (
    ball, between, cone, cube, empty, evenly, linear, material, rod,
)  # fmt: skip


class Vehicle:
    """closed: with dark windows, for one that nobody of the story is in."""

    def __init__(self, kind, color, closed, dark, name="vehicle"):
        self.kind, self.root, self.wheels = kind, empty(name), []
        self.turner = None
        self.coat = material(f"{name}_coat", linear(color), 0.32)
        self.black = material(f"{name}_black", (0.012, 0.012, 0.015), 0.45)
        self.steel = material(f"{name}_steel", (0.55, 0.56, 0.6), 0.25)
        self.glass = material(f"{name}_glass", (0.025, 0.04, 0.06), 0.08)
        self.inside = material(f"{name}_inside", (0.05, 0.045, 0.045), 0.8)
        self.lamp = material(f"{name}_lamp", (1.0, 0.93, 0.75), 0.3, 6.0 if dark else 0.6)  # fmt: skip
        self.red = material(
            f"{name}_red", (0.75, 0.02, 0.02), 0.3, 2.0 if dark else 0.2
        )
        self.closed = closed
        {"taxi": self.car}.get(kind, getattr(self, kind, None))()

    def add(self, o, parent=None):
        o.parent = parent or self.root
        return o

    def block(self, at, size, m, bevel=0.0):
        return self.add(cube(at, size, m, bevel))

    def bar(self, a, b, r, m):
        o = self.add(rod(r, m))
        between(o, V(a), V(b))
        return o

    def round(self, at, r, m):
        return self.add(ball(r, m, at))

    def wheel(self, x, y, r, wide, spokes=False):
        hub = self.add(empty("wheel"))
        hub.location = (x, y, r)
        if spokes:
            bpy.ops.mesh.primitive_torus_add(major_radius=r - 0.018, minor_radius=0.02, rotation=(math.pi / 2, 0, 0))  # fmt: skip
            tyre = bpy.context.object
            tyre.data.materials.append(self.black)
            self.add(tyre, hub)
            for k in range(6):
                a = k * math.pi / 6
                o = self.add(rod(0.004, self.steel), hub)
                between(o, V((r * math.cos(a), 0, r * math.sin(a))) * 0.95, V((-r * math.cos(a), 0, -r * math.sin(a))) * 0.95)  # fmt: skip
        else:
            for radius, long, m in ((r, wide, self.black), (r * 0.6, wide + 0.02, self.steel)):  # fmt: skip
                o = self.add(cone(radius, radius, long, (0, 0, 0), m), hub)
                o.rotation_euler.x = math.pi / 2
            for k in range(3):  # bars across the rim, so that one sees it turn
                o = self.add(cube((0, 0, 0), (r * 1.05, wide + 0.035, r * 0.13), self.black), hub)  # fmt: skip
                o.rotation_euler.y = k * math.pi / 3
        self.wheels.append((hub, r))

    def four(self, x, y, r, wide):
        for a in (x, -x):
            for b in (y, -y):
                arch = self.add(cone(r * 1.18, r * 1.18, wide * 0.9, (a, b, r + 0.02), self.black))  # fmt: skip
                arch.rotation_euler.x = math.pi / 2
                self.wheel(a, b + math.copysign(0.05, b), r, wide)

    def ends(self, x, y, z):
        for side in (1, -1):
            self.round((x - 0.03, side * y, z), 0.12, self.lamp).scale = (0.5, 1, 0.8)
            self.block((-x, side * y, z + 0.03), (0.06, 0.22, 0.14), self.red, 0.02)
        for s in (1, -1):
            self.block((s * x, 0, 0.4), (0.12, 2 * y + 0.35, 0.14), self.black, 0.04)

    def cabin(self, front, middle, back, roof, high=1.86):
        """Pillars and a roof over the sill at 0.9; front, back: [x below, x above]."""
        for side in (0.69, -0.69):
            for low, up in (front, (middle, middle), back):
                self.bar(
                    (low, side, 0.88), (up, side * 0.96, high - 0.03), 0.04, self.coat
                )
        x0, x1 = back[1] - 0.12, front[1] + 0.12
        self.block(((x0 + x1) / 2, 0, high), (x1 - x0, 1.46, 0.1), roof, 0.045)
        if self.closed:
            x0, x1 = back[1] + 0.02, front[1] - 0.02
            self.block(
                ((x0 + x1) / 2, 0, 1.35), (x1 - x0, 1.32, 0.95), self.glass, 0.02
            )

    def driver(self, x, y, z=1.08):
        bpy.ops.mesh.primitive_torus_add(major_radius=0.17, minor_radius=0.018, location=(x + 0.42, y, z), rotation=(0, -1.1, 0))  # fmt: skip
        wheel = bpy.context.object
        wheel.data.materials.append(self.black)
        self.add(wheel)
        self.bar((x + 0.42, y, z), (x + 0.7, y, z - 0.2), 0.02, self.black)

    def chair(self, x, y, z, wide=0.5):
        self.block((x - 0.24, y, z + 0.32), (0.12, wide, 0.62), self.inside, 0.05)

    def car(self):
        taxi = self.kind == "taxi"
        second = (
            material("taxi_yellow", linear((250, 200, 20)), 0.32) if taxi else self.coat
        )
        self.block((0, 0, 0.6), (3.7, 1.6, 0.6), self.coat, 0.17)
        if taxi:
            self.block((0, 0, 0.42), (3.6, 1.612, 0.2), second, 0.05)
        self.block((-0.28, 0, 0.9), (2.2, 1.28, 0.012), self.inside)
        self.cabin((1.05, 0.65), -0.32, (-1.42, -1.18), second)
        for x in (0.2, -0.75):
            for y in (-0.36, 0.36):
                self.chair(x, y, 0.62)
        self.driver(0.2, -0.36)
        self.ends(1.85, 0.55, 0.68)
        for side in (1, -1):
            self.block((-0.32, side * 0.803, 0.66), (0.015, 0.01, 0.44), self.black)
            for x in (0.0, -1.0):
                self.block(
                    (x, side * 0.81, 0.78), (0.16, 0.02, 0.03), self.steel, 0.008
                )
            self.round((0.95, side * 0.86, 0.98), 0.09, self.coat).scale = (0.6, 1, 0.8)
        self.four(1.17, 0.7, 0.32, 0.2)
        if taxi:
            self.block((-0.25, 0, 1.97), (0.2, 0.5, 0.14), self.lamp, 0.03)

    def pickup(self):
        self.block((0, 0, 0.62), (4.4, 1.6, 0.56), self.coat, 0.14)
        self.block((0.5, 0, 0.905), (1.35, 1.28, 0.012), self.inside)
        self.cabin((1.35, 0.98), 0.45 - 0.5, (-0.2, -0.16), self.coat)
        for y in (-0.36, 0.36):
            self.chair(0.42, y, 0.62)
        self.driver(0.42, -0.36)
        for side in (1, -1):
            self.block((-1.25, side * 0.76, 1.04), (1.86, 0.08, 0.34), self.coat, 0.03)
            self.round((1.25, side * 0.86, 0.98), 0.09, self.coat).scale = (0.6, 1, 0.8)
        for x in (-2.15, -0.36):
            self.block((x, 0, 1.04), (0.08, 1.56, 0.34), self.coat, 0.03)
        crate = material("crate", (0.42, 0.24, 0.1), 0.8)
        green = material("greens", (0.12, 0.36, 0.08), 0.8)
        for x, y in ((-1.7, 0.3), (-1.7, -0.32), (-1.0, 0.0)):
            self.block((x, y, 1.12), (0.6, 0.55, 0.4), crate, 0.02)
            for k in range(5):
                self.round((x - 0.2 + 0.1 * k, y + 0.12 * (-1) ** k, 1.36), 0.12, green)
        self.ends(2.2, 0.55, 0.7)
        self.four(1.45, 0.7, 0.36, 0.22)

    def motorbike(self):
        self.block((-0.42, 0, 0.62), (0.95, 0.3, 0.3), self.coat, 0.1)
        self.block((-0.34, 0, 0.8), (1.12, 0.29, 0.11), self.black, 0.05)
        self.block((0.17, 0, 0.36), (0.5, 0.32, 0.08), self.black, 0.03)
        self.block((0.45, 0, 0.66), (0.1, 0.42, 0.62), self.coat, 0.045).rotation_euler.y = -0.2  # fmt: skip
        self.block((0.46, 0, 0.98), (0.18, 0.32, 0.17), self.coat, 0.06)
        self.bar((0.4, -0.35, 1.06), (0.4, 0.35, 1.06), 0.018, self.black)
        self.round((0.55, 0, 0.98), 0.075, self.lamp)
        self.block((-0.92, 0, 0.7), (0.06, 0.2, 0.09), self.red, 0.02)
        for side in (1, -1):
            self.bar((0.5, side * 0.08, 0.8), (0.72, side * 0.08, 0.27), 0.022, self.steel)  # fmt: skip
            self.bar((0.4, side * 0.24, 1.06), (0.36, side * 0.36, 1.26), 0.008, self.black)  # fmt: skip
            self.round((0.36, side * 0.36, 1.28), 0.055, self.black).scale = (
                0.4,
                1,
                0.8,
            )
        self.bar((-0.2, -0.19, 0.32), (-0.85, -0.2, 0.38), 0.045, self.steel)
        self.block((0.72, 0, 0.57), (0.36, 0.14, 0.05), self.coat, 0.02)
        self.wheel(0.72, 0, 0.27, 0.11)
        self.wheel(-0.68, 0, 0.27, 0.12)

    def bicycle(self):
        seat, bar, head, crank = (-0.2, 0, 0.88), (0.4, 0, 1.0), (0.42, 0, 0.8), (0, 0, 0.3)  # fmt: skip
        front, back = (0.58, 0, 0.33), (-0.52, 0, 0.33)
        low = (-0.16, 0, 0.74)
        for a, b in ((seat, crank), (low, head), (head, crank), (crank, back), (low, back), (bar, head), (head, front)):  # fmt: skip
            self.bar(a, b, 0.02, self.coat)
        self.bar((0.4, -0.27, 1.02), (0.4, 0.27, 1.02), 0.015, self.black)
        self.block((-0.21, 0, 0.92), (0.28, 0.16, 0.06), self.black, 0.028)
        self.turner = self.add(empty("crank"))
        self.turner.location = crank
        long = rides.PEDAL[2]
        for side in (1, -1):
            self.add(cube((0, side * 0.05, side * long / 2), (0.03, 0.02, long), self.steel), self.turner)  # fmt: skip
            self.add(cube((0, side * 0.1, side * long), (0.1, 0.09, 0.025), self.black), self.turner)  # fmt: skip
        basket = material("basket", (0.5, 0.32, 0.15), 0.8)
        self.block((0.62, 0, 0.92), (0.26, 0.32, 0.22), basket, 0.02)
        self.wheel(front[0], 0, 0.33, 0.04, spokes=True)
        self.wheel(back[0], 0, 0.33, 0.04, spokes=True)

    def tuktuk(self):
        yellow = material("tuktuk_yellow", linear((245, 196, 30)), 0.35)
        self.block((-0.1, 0, 0.44), (2.5, 1.3, 0.12), self.coat, 0.04)
        self.block((1.08, 0, 0.78), (0.32, 0.86, 0.66), self.coat, 0.1)
        self.round((1.26, 0, 0.92), 0.12, self.lamp).scale = (0.5, 1, 1)
        self.block((1.25, 0, 0.66), (0.03, 0.6, 0.05), yellow, 0.01)
        self.block((0.16, 0, 0.6), (0.42, 0.56, 0.22), self.inside, 0.05)
        self.block((-0.85, 0, 0.64), (0.5, 1.2, 0.26), self.inside, 0.05)
        self.block((-1.15, 0, 1.02), (0.12, 1.2, 0.62), self.inside, 0.05)
        self.block((0.68, 0, 1.06), (0.03, 0.62, 0.03), self.black, 0.01)
        self.bar((0.68, 0, 1.06), (0.98, 0, 0.7), 0.025, self.black)
        self.block((-0.15, 0, 1.98), (2.6, 1.4, 0.08), yellow, 0.035)
        self.block((-0.15, 0, 1.92), (2.62, 1.42, 0.05), self.coat, 0.02)
        for side in (1, -1):
            self.block((-0.85, side * 0.66, 0.72), (0.9, 0.05, 0.46), self.coat, 0.02)
            self.block((-0.85, side * 0.69, 0.86), (0.86, 0.02, 0.05), yellow, 0.005)
            for low, up in ((1.05, 0.86), (-0.38, -0.38), (-1.26, -1.26)):
                self.bar((low, side * 0.6, 0.5 if low < 1 else 1.05), (up, side * 0.62, 1.95), 0.022, self.steel)  # fmt: skip
            self.block((-1.36, side * 0.5, 0.66), (0.05, 0.14, 0.12), self.red, 0.02)
        self.wheel(1.1, 0, 0.26, 0.13)
        for side in (1, -1):
            self.wheel(-0.85, side * 0.56, 0.26, 0.14)

    def bus(self):
        cream = material("bus_cream", (0.85, 0.78, 0.62), 0.4)
        self.block((0, 0, 0.74), (7.0, 1.8, 0.86), self.coat, 0.1)
        self.block((0, 0, 0.98), (7.01, 1.812, 0.1), cream, 0.01)
        self.block((0, 0, 2.6), (7.0, 1.8, 0.3), cream, 0.12)
        self.block((0, 0, 1.18), (6.2, 1.6, 0.012), self.inside)
        for side in (0.86, -0.86):
            for k in range(7):
                self.block(
                    (-3.2 + k * 1.1, side, 1.82), (0.12, 0.07, 1.3), self.coat, 0.02
                )
        self.block((3.1, 0, 1.82), (0.78, 1.7, 1.3), self.glass, 0.05)
        self.block((-3.42, 0, 1.82), (0.1, 1.7, 1.3), self.coat, 0.02)
        if self.closed:
            self.block((-0.35, 0, 1.82), (6.1, 1.66, 1.3), self.glass, 0.02)
        for x in (1.55, 0.45, -0.65, -1.75, -2.85):
            for y in (-0.48, 0.48):
                self.chair(x, y, 1.12, 0.7)
                self.bar((x - 0.24, y - 0.3, 1.76), (x - 0.24, y + 0.3, 1.76), 0.02, self.steel)  # fmt: skip
        self.ends(3.5, 0.62, 0.66)
        self.four(2.3, 0.78, 0.42, 0.24)

    def put(self, x, y, z, turned, way=1):
        """turned: metres it has come, for the wheels. way -1: it looks the other way."""
        self.root.location = (x, y, z)
        self.root.rotation_euler.z = 0 if way > 0 else math.pi
        for hub, r in self.wheels:
            hub.rotation_euler.y = turned / r
        if self.turner:
            self.turner.rotation_euler.y = 0.5 * turned / self.wheels[0][1]

    def key(self, frame):
        self.root.keyframe_insert("location", frame=frame)
        for o in [h for h, _r in self.wheels] + [self.turner] * bool(self.turner):
            o.keyframe_insert("rotation_euler", index=1, frame=frame)

    def drive(self, x, speed, frames, fps):
        """Straight along the far lane for the whole shot."""
        way = 1 if speed >= 0 else -1
        for frame in (1, frames) if speed else (1,):
            gone = speed * (frame - 1) / fps
            self.put(x + gone, rides.FAR_LANE, 0, abs(gone), way)
            self.key(frame)
        if speed:
            for o in [self.root, *(h for h, _r in self.wheels)]:
                evenly(o)
