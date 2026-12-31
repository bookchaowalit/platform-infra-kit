"""The Blender side of film: (a part of prod_stickman_blend.py): the camera that prod_stickman_film.py works out,
what stands in front of it, the light, and the pictures, one pass after another."""

import bisect
import math
import os

import bpy
import prod_stickman_body as bodies
import prod_stickman_film as film
import prod_stickman_stage as stage
from mathutils import Matrix
from mathutils import Vector as V
from prod_stickman_flat import SHINING

SAMPLES = 48  # a drawing with a blurred background needs more of them


def bodies_at(who, shot, t, middle, touch):
    """{who: body} as prod_stickman_film.py wants it, before anything is put there."""
    for one in who.values():
        one.move(t, middle)
    if row := bodies.now(shot.get("touch", []), t):
        touch(who, row, t)
    out = {}
    for name, one in who.items():
        wide, high, big = one.man.size
        p, e = one.p, one.eye()
        if not one.man.big:
            e.z = (p["hip"] + 0.82 * math.cos(p["lean"])) * high
        q = max(p["hands"], key=lambda x: x[2])  # the hand that does something
        f = V((math.cos(one.yaw), math.sin(one.yaw), 0))
        s = V((-f.y, f.x, 0)) * one.flip
        hand = V((one.x, one.y, 0)) + (f * q[0] + s * q[1]) * wide + V((0, 0, q[2] * high))  # fmt: skip
        out[name] = {"x": one.x if p["seat"] != "bed" else e.x, "y": one.y, "eye": max(0.3, e.z), "big": big if one.man.big else 1.0,
                     "hip": p["hip"] * high, "yaw": one.yaw, "hand": tuple(hand), "lean": p["sway"] * 1.5, "beat": 2 * math.pi * t / 1.0}  # fmt: skip
        if p["seat"] == "bed":
            out[name]["flat"] = (one.x + e.x) / 2
    return out


def rotation(cam):
    """The way a camera looks, turned round its lens by roll."""
    d = V(cam["to"]) - V(cam["at"])
    q = d.to_track_quat("-Z", "Y").to_matrix()
    if (
        d.z < -0.999 * d.length
    ):  # straight down: the top of the picture is the back of the place
        q = Matrix.Identity(3)
    return q @ Matrix.Rotation(-math.radians(cam["roll"]), 3, "Z")


class Shoot:
    """All cameras of a shot, known before anybody is put anywhere."""

    def __init__(self, job, who, shot, middle, fps, walks, touch):
        self.film, self.fps, self.drawn = job["shot"]["film"], fps, job.get("look")
        self.job, self.shown = job, job["shown"]
        self.long = self.shown / fps
        self.time = film.warped(self.film, self.long, fps, self.shown)
        self.clock = self.time  # until baked()
        at = self.time or [i / fps for i in range(self.shown)]
        # a camera that sees somebody down to the feet stands still while the body grows
        whole = all(film.SIZES[v.get("size", "cowboy")][0] in ("feet", "shin", "knee") for v in self.film["views"])  # fmt: skip
        for one in who.values():
            one.steady = whole
        self.track = [bodies_at(who, shot, t, middle, touch) for t in at]
        for one in who.values():
            one.steady = False
        args = (self.track, job["size"], fps, self.long, self.shown, walks, shot.get("lift", 0))  # fmt: skip
        self.grid = self.film.get("special") == "grid"
        self.cams = [film.takes(self.film, *args, only=n) for n in range(min(4, len(self.film["views"])) if self.grid else 1)]  # fmt: skip
        self.wants = film.needs(self.film)
        self.other = None
        if "second" in self.wants and self.film.get("special"):
            one = {"views": [film.second_view(self.film)]}
            self.other = film.takes(one, *args)
        self.order = sorted(range(self.shown), key=lambda i: at[i])
        self.at = [at[i] for i in self.order]

    def shown_at(self, t):
        """The camera that sees the scene at its second t."""
        k = min(len(self.at) - 1, bisect.bisect_left(self.at, t - 1e-6))
        return self.cams[0][self.order[k]]

    def round(self):
        """Does a camera see what is on the other side of the place?"""
        for c in [x for row in self.cams for x in row] + (self.other or []):
            d = V(c["to"]) - V(c["at"])
            if (
                c["kind"] == "fisheye"
                or d.y < 0.62 * d.length
                or c["at"][2] > 3.0
                or c["at"][1] < -4.2
            ):
                return True
        return False

    def turned_place(self, objects):
        """The place a second time, turned round, behind the camera."""
        if not self.round():
            return set()
        # as near as the cameras leave room for: a street with two sides
        front = min(c["at"][1] for row in [*self.cams, self.other or []] for c in row)
        mirror = max(2.3, min(film.MIRROR, (-front - film.WALL) / 2 + 0.4))
        spin = Matrix.Translation((0, -2 * mirror, -0.004)) @ Matrix.Rotation(math.pi, 4, "Z")  # fmt: skip
        bpy.context.view_layer.update()
        new = set()
        for o in objects:
            if o.type != "MESH":
                continue
            copy = o.copy()
            copy.animation_data_clear()
            copy.parent = None
            copy.matrix_world = spin @ o.matrix_world
            bpy.context.collection.objects.link(copy)
            new.add(copy)
        return new

    def clear(self, objects):
        """A camera behind them looks over the things of the place: those that hide them are taken away."""
        rays = []
        step = max(1, self.shown // 12)
        for cams in self.cams:
            for c, there in list(zip(cams, self.track))[::step]:
                for b in there.values():
                    if c["at"][1] > b["y"] + 0.5:
                        rays += [(V(c["at"]), V((b["x"], b["y"], z))) for z in (0.15, b["hip"], b["eye"])]  # fmt: skip
        if not rays:
            return
        bpy.context.view_layer.update()
        gone, small = [], []
        for o in objects:
            if o.type != "MESH" or o.hide_render:
                continue
            box = [o.matrix_world @ V(p) for p in o.bound_box]
            low, high = ([f(p[k] for p in box) for k in range(3)] for f in (min, max))
            if high[2] < 0.12:  # the floor
                continue
            for a, b in rays:
                n = max(2, int((b - a).length / 0.08))
                # up to half a metre from them: a chair that they sit on stays
                last = 1 - 0.5 / max(0.6, (b - a).length)
                if any(all(low[j] - 0.1 < a[j] + (b[j] - a[j]) * last * k / n < high[j] + 0.1 for j in range(3)) for k in range(n + 1)):  # fmt: skip
                    o.hide_render = True
                    gone.append((low, high))
                    break
            else:
                small.append((o, low, high))
        for o, low, high in small:  # what was written or lying on them
            if any(all(a[j] - 0.12 < low[j] and high[j] < b[j] + 0.12 for j in range(3)) for a, b in gone):  # fmt: skip
                o.hide_render = True

    # ---------- what is in front of the lens ----------

    def in_front(self, cam):
        """The window, the leaves or whatever film: through names; returns what was built."""
        kind = self.film.get("through")
        moving = {m["kind"] for v in self.film["views"] for m in v.get("move", [])}
        if not kind and "reveal" in moving:
            kind = "pillar"
        if kind in (None, "glass", "keyhole", "peephole"):
            return set()
        before = set(bpy.data.objects)
        cams = self.cams[0]
        end = cams[-1] if moving - {"pull_out", "dolly_out"} else cams[0]
        stays = bool(moving & {"fly_through", "parallax", "reveal", "truck_left", "truck_right"})  # fmt: skip
        w, h = self.job["size"]
        big = max(w, h)
        if (
            stays and "fly_through" in moving
        ):  # between where it begins and where it ends
            deep = math.dist(cams[0]["at"], cams[0]["to"]) * 0.42
            end = cams[0]
            half = math.dist(cams[-1]["at"], cams[-1]["to"]) * 18 / cams[-1]["lens"] * 0.8  # fmt: skip
        else:
            if stays:
                end = cams[len(cams) // 2]
            deep = max(0.35, math.dist(end["at"], end["to"]) * 0.4)
            half = deep * 18 / end["lens"]
        x, y = half * w / big, half * h / big
        holder = stage.empty("film_front")
        self.parts(kind, x, y, deep, holder)
        if stays:
            holder.matrix_world = Matrix.Translation(V(end["at"])) @ rotation(end).to_4x4()  # fmt: skip
        else:
            holder.parent = cam
        bpy.context.view_layer.update()
        return set(bpy.data.objects) - before

    def parts(self, kind, x, y, deep, holder):
        z = -deep
        wood = stage.material("film_wood", (0.16, 0.09, 0.05), 0.6)
        dark = stage.material("film_dark", (0.035, 0.035, 0.05), 0.7)

        def put(o):
            o.parent = holder
            return o

        def board(cx, cy, sx, sy, m=wood, thick=0.05):
            put(stage.cube((cx, cy, z), (sx, sy, thick * deep), m, 0.01 * deep))

        if kind == "window":
            for s in (-1, 1):
                board(s * x * 0.98, 0, x * 0.3, y * 6)
                board(0, s * y * 1.0, x * 6, y * 0.17)
            board(x * 0.44, 0, x * 0.07, y * 4)
            board(0, -y * 0.86, x * 4, y * 0.05, stage.material("film_sill", (0.4, 0.26, 0.16), 0.6), 0.2)  # fmt: skip
        elif kind == "door":
            for s in (-1, 1):
                board(s * x * 1.9, 0, x * 2.6, y * 6, dark)
                board(s * x * 0.64, 0, x * 0.1, y * 3.9, wood)
            board(0, y * 1.7, x * 6, y * 1.8, dark)
            board(0, y * 0.84, x * 1.38, y * 0.06, wood)
        elif kind == "pillar":
            put(stage.cube((-x * 0.72, 0, z), (x * 0.62, y * 8, 0.3 * deep), dark))
        elif kind == "fence":
            for k in range(-9, 10):
                board(k * x * 0.42, 0, x * 0.05, y * 6, dark)
        elif kind == "shelf":
            board(0, -y * 0.93, x * 8, y * 0.1)
            board(0, y * 0.95, x * 8, y * 0.1)
            colors = ((0.72, 0.2, 0.16), (0.9, 0.62, 0.18), (0.16, 0.42, 0.5), (0.3, 0.5, 0.25))  # fmt: skip
            for k, cx in enumerate((-2.3, -1.6, -0.86, 0.8, 1.5, 2.2)):
                m = stage.material(f"film_jar{k}", colors[k % 4], 0.5)
                tall = y * (0.34, 0.24, 0.3, 0.26, 0.36, 0.22)[k]
                o = put(stage.cube((cx * x, -y * 0.88 + tall / 2, z), (x * 0.26, tall, x * 0.26), m, x * 0.05))  # fmt: skip
                o.name = f"film_jar{k}"
        elif kind == "leaves":
            greens = [stage.material(f"film_leaf{k}", c, 0.7) for k, c in enumerate(((0.05, 0.2, 0.06), (0.1, 0.32, 0.09), (0.03, 0.13, 0.05)))]  # fmt: skip
            spots = [(-0.95, 0.9), (-0.55, 0.98), (-1.02, 0.55), (-0.2, 1.05), (0.95, -0.86), (1.05, -0.5), (0.6, -1.0), (0.98, 0.98), (-1.05, -0.95), (0.25, -1.08), (-1.7, 0.7), (1.7, -0.7), (-2.3, 1.0), (2.3, -0.9), (1.75, 0.9), (-1.8, -0.9)]  # fmt: skip
            for k, (cx, cy) in enumerate(spots):
                for j in range(3):
                    turn = 0.9 * k + j * 1.05
                    r = 0.27 * min(x, y)
                    o = put(stage.ball(1.0, greens[(k + j) % 3], (cx * x + 0.6 * r * math.cos(turn), cy * y + 0.6 * r * math.sin(turn), z + 0.02 * j * deep)))  # fmt: skip
                    o.scale = (r * 1.25, r * 0.42, r * 0.1)
                    o.rotation_euler = (0, 0, turn)

    # ---------- light ----------

    def light(self, key, rim, middle, sc):
        """The lamps of a 3D shot, or None; what prod_stickman_flat.py does with the two tones of a drawing."""
        row = film.LIGHTS.get(self.film.get("light"))
        if not row:
            return None
        cam = self.cams[0][len(self.cams[0]) // 2]
        d = V(cam["at"]) - V(cam["to"])
        base = math.degrees(math.atan2(d.y, d.x)) if math.hypot(d.x, d.y) > 0.05 else -90.0  # fmt: skip
        way = V(film.direction(base + row["key"][0], row["key"][1]))
        behind = V(film.direction(base + 180 - math.copysign(35, row["key"][0] or -1), 30))  # fmt: skip
        if not self.drawn:
            for o in (key, rim):
                o.animation_data_clear()
            tint = row["tint"]
            far = 3.4
            stage.aim(key, tuple(V(middle) + way * far), middle)
            stage.aim(rim, tuple(V(middle) + behind * 3.0), middle)
            key.data.energy *= 1.5
            key.data.color = [a * b for a, b in zip(key.data.color, tint)]
            key.data.size = 0.25 + 3.4 * (1 - row["hard"])
            rim.data.energy *= 2.2 * row["rim"]
            soft = stage.lamp(
                "fill", "AREA", 240 * row["fill"] ** 1.6, 4.0, row["shade"]
            )
            stage.aim(soft, tuple(V(middle) + V(film.direction(base - math.copysign(40, row["key"][0] or 1), 12)) * 4.2), middle)  # fmt: skip
            back = sc.world.node_tree.nodes["Background"]
            back.inputs[1].default_value *= (
                0.25 + 0.75 * row["set"] * row["fill"] ** 0.5
            )
            for o in bpy.data.objects:
                if o.type == "LIGHT" and o not in (key, rim, soft):
                    o.data.energy *= row["set"]
            if row.get("held"):  # from further away the floor would be in between
                self.torches(key, way)
            for m in bpy.data.materials if row.get("eyes") else ():
                if m.name.split(".")[0] in SHINING:  # all else is black
                    skin = m.node_tree.nodes["Principled BSDF"]
                    skin.inputs["Emission Color"].default_value = skin.inputs[
                        "Base Color"
                    ].default_value
                    skin.inputs["Emission Strength"].default_value = 1.0
        return {**row, "way": tuple(way), "behind": tuple(behind)}

    def torches(self, key, way):
        """A small lamp under the chin of each of them, that goes where they go."""
        flat = V((way.x, way.y, 0)).normalized()
        for name in self.track[0]:
            lamp = stage.lamp(f"torch_{name}", "AREA", key.data.energy * 0.07, 0.16, key.data.color)  # fmt: skip
            for i in self.order:
                b, frame = self.track[i][name], (self.time[i] if self.time else i / self.fps) * self.fps + 1  # fmt: skip
                at = V((b["x"], b["y"], 0)) + flat * 0.6
                stage.aim(lamp, (at.x, at.y, max(0.12, b["eye"] * 0.54)), (b["x"], b["y"], b["eye"] + 0.1))  # fmt: skip
                lamp.keyframe_insert("location", frame=frame)
                lamp.keyframe_insert("rotation_euler", frame=frame)
        key.data.energy = 0.0

    # ---------- the pictures ----------

    def put(self, cam, c, focus=None):
        """The camera cam as c says."""
        d = cam.data
        cam.matrix_world = Matrix.Translation(V(c["at"])) @ rotation(c).to_4x4()
        w, h = self.job["size"]
        d.lens = max(1.0, min(4000, c["lens"]))
        d.shift_x, d.shift_y = c["shift"]
        d.type = {"usual": "PERSP", "ortho": "ORTHO", "fisheye": "PANO"}[c["kind"]]
        if c["kind"] == "ortho":
            d.ortho_scale = c["high"] * max(w, h) / h
        if c["kind"] == "fisheye":
            where = d if hasattr(d, "panorama_type") else d.cycles
            where.panorama_type = "FISHEYE_EQUISOLID"
            where.fisheye_lens, where.fisheye_fov = 14.5, math.radians(210)
        d.clip_start = 0.02
        d.dof.use_dof = bool(focus) and c["kind"] == "usual"
        if focus:
            d.dof.focus_object = None
            d.dof.focus_distance, d.dof.aperture_fstop = focus
            if self.film.get("glass") == "anamorphic":
                d.dof.aperture_ratio = 1.8

    def key(self, cam, frame):
        for name in ("location", "rotation_euler"):
            cam.keyframe_insert(name, frame=frame)
        for name in ("lens", "shift_x", "shift_y", "ortho_scale"):
            cam.data.keyframe_insert(name, frame=frame)
        cam.data.keyframe_insert("type", frame=frame)
        cam.data.dof.keyframe_insert("use_dof", frame=frame)
        if cam.data.dof.use_dof:
            for name in ("focus_distance", "aperture_fstop"):
                cam.data.dof.keyframe_insert(name, frame=frame)

    def focus(self, cams, i, n):
        """[(metres, f-number)] of the picture i, or None."""
        c = cams[i]
        views = self.film["views"] if cams is not self.other else [film.second_view(self.film)]  # fmt: skip
        k = n if self.grid else min(c["view"], len(views) - 1)
        end = self.long if self.grid or k + 1 == len(views) else views[k + 1]["at"]
        return film.sharp(views[k], c, self.track[i], i / self.fps - views[k]["at"], max(0.2, end - views[k]["at"]), bool(self.drawn))  # fmt: skip

    def shoot(self, sc, cam, cast, heads):
        """Every pass. Returns ([[picture, where the heads are]], how many)."""
        job, out = self.job, self.job["out"]
        for thing in (cam, cam.data):
            thing.animation_data_clear()
        wanted = job.get("only") or list(range(1, self.shown + 1))
        fast = {"whip_pan", "whip_tilt", "crash_zoom"} & {m["kind"] for v in self.film["views"] for m in v.get("move", [])}  # fmt: skip
        blurred = (self.film.get("time") == "blur" or fast) and not self.time
        plans = [("", c, 0, n) for n, c in enumerate(self.cams)]
        if self.grid:
            plans = [(f"grid{n}", c, 0, n) for n, c in enumerate(self.cams)]
        if any(v.get("focus") == "diopter" for v in self.film["views"]):
            plans.append(("far", self.cams[0], 1, 0))
        if self.other:
            plans.append(("second", self.other, 0, 0))
        any_focus = any(self.focus(c, i - 1, n) for _p, c, _k, n in plans for i in wanted)  # fmt: skip
        if self.drawn and (any_focus or blurred):
            sc.cycles.samples = max(sc.cycles.samples, SAMPLES)
            sc.cycles.use_denoising = any_focus
        seen, done = [], 0
        for name, cams, which, n in plans:
            folder = os.path.join(out, "extra", name) if name else out
            for thing in (cam, cam.data):
                thing.animation_data_clear()
            cam.data.dof.use_dof = False
            if blurred:
                sc.render.use_motion_blur, sc.render.motion_blur_shutter = True, 0.5
                sc.render.motion_blur_position = "START"
                rows = [self.focus(cams, i, n) for i in range(self.shown)]
                sharp = [(10.0, 1000.0)] if any(rows) else None  # keyed, so not off
                for i, f in enumerate(rows):
                    f = f or sharp
                    self.put(cam, cams[i], f[min(which, len(f) - 1)] if f else None)
                    self.key(cam, i + 1)
                cuts = [math.ceil(v["at"] * self.fps - 1e-6) for v in self.film["views"] if v["at"] and not v["blend"]]  # fmt: skip
                for thing in (cam, cam.data):
                    stage.held(thing, cuts)
            sc.render.resolution_percentage = 50 if self.grid else 100
            for i in wanted:
                self.frame(sc, i - 1)
                if blurred:  # after the last picture there is no way to go
                    sc.render.use_motion_blur = i < self.shown
                if not blurred:
                    f = self.focus(cams, i - 1, n)
                    self.put(cam, cams[i - 1], f[min(which, len(f) - 1)] if f else None)  # fmt: skip
                if not name and cams[i - 1]["kind"] != "fisheye" and (job.get("only") or (i - 1) % max(1, self.fps // 3) == 0):  # fmt: skip
                    bpy.context.view_layer.update()
                    seen.append([i, heads()])
                sc.render.filepath = os.path.join(folder, f"{i:04d}.png")
                bpy.ops.render.render(write_still=True)
                done += 1
        if "matte" in self.wants:
            self.matte(sc, cam, cast, wanted, os.path.join(out, "extra", "matte"))
        return seen, done

    def frame(self, sc, i):
        at = (self.clock[i] if self.clock else i / self.fps) * self.fps + 1
        whole = math.floor(at + 1e-6)
        sc.frame_set(whole, subframe=max(0.0, min(0.999, at - whole)))

    def matte(self, sc, cam, cast, wanted, folder):
        """Only the people, on nothing."""
        for o in bpy.data.objects:
            if o.type == "MESH" and o not in cast:
                o.animation_data_clear() if o.animation_data and o.name.startswith("film_") else None  # fmt: skip
                o.hide_render = True
        sc.render.film_transparent = True
        sc.render.image_settings.color_mode = "RGBA"
        sc.render.use_motion_blur = False
        for i in wanted:
            self.frame(sc, i - 1)
            for thing in (cam, cam.data):
                thing.animation_data_clear()
            self.put(cam, self.cams[0][i - 1])
            cam.data.dof.use_dof = False
            sc.render.filepath = os.path.join(folder, f"{i:04d}.png")
            bpy.ops.render.render(write_still=True)

    def baked(self, sc):
        """All that moves is keyed again as the clip shows it (time:): the camera and the scene have one clock,
        here and in the saved file."""
        if not self.time:
            return
        at = [x * self.fps + 1 for x in self.time]
        for action in bpy.data.actions:
            for layer in action.layers:
                for strip in layer.strips:
                    for bag in strip.channelbags:
                        for c in bag.fcurves:
                            values = [c.evaluate(f) for f in at]
                            switch = all(k.interpolation == "CONSTANT" for k in c.keyframe_points)  # fmt: skip
                            c.keyframe_points.clear()
                            c.keyframe_points.add(len(values))
                            c.keyframe_points.foreach_set("co", [x for i, v in enumerate(values, 1) for x in (i, v)])  # fmt: skip
                            for k in c.keyframe_points:
                                k.interpolation = "CONSTANT" if switch else "LINEAR"
                            c.update()
        sc.frame_end = self.shown
        self.clock = None

    def for_hand(self, cam):
        """The saved file gets the moves of the camera, to change them by hand."""
        for thing in (cam, cam.data):
            thing.animation_data_clear()
        for i in range(self.shown):
            f = self.focus(self.cams[0], i, 0)
            self.put(cam, self.cams[0][i], f[0] if f else None)
            self.key(cam, i + 1)


def lines(cam, size):
    """How thick a line is in the picture of that camera."""
    w, h = size
    return 0.0068 * max(0.05, cam["high"] * max(w, h) / h) ** 0.75
