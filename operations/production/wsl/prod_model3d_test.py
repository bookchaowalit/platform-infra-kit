#!/usr/bin/env python3
"""Checks prod model3d's surface work without the AI, the GPU or Blender:
python3 prod_model3d_test.py. Needs numpy and Pillow; the parts that need scipy are
left out where it is missing."""

import importlib.util
import io
import json
import os
import pathlib
import struct
import sys
import tempfile
import unittest
from unittest import mock

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

if not all(importlib.util.find_spec(m) for m in ("numpy", "PIL")):
    print("prod_model3d_test: numpy or Pillow missing, nothing checked")
    sys.exit(0)

import numpy as np
from PIL import Image

import prod_model3d as tool
import prod_model3d_surface as p

SCIPY = importlib.util.find_spec("scipy") is not None
needs_scipy = unittest.skipUnless(SCIPY, "scipy is not here")
needs_xatlas = unittest.skipUnless(
    SCIPY and importlib.util.find_spec("xatlas"), "xatlas or scipy is not here"
)


def ball(rows=48, cols=96):
    """A closed unit sphere, faces wound outwards."""
    lat = np.linspace(0, np.pi, rows + 1)[1:-1]
    lon = np.arange(cols) * 2 * np.pi / cols
    ring = np.stack(
        [
            np.outer(np.sin(lat), np.cos(lon)),
            np.repeat(np.cos(lat)[:, None], cols, 1),
            np.outer(np.sin(lat), np.sin(lon)),
        ],
        -1,
    ).reshape(-1, 3)
    verts = np.vstack([ring, [[0, 1, 0], [0, -1, 0]]])
    top, bottom = len(ring), len(ring) + 1
    faces = []
    for i in range(cols):
        j = (i + 1) % cols
        faces.append((top, j, i))
        faces.append((bottom, (rows - 2) * cols + i, (rows - 2) * cols + j))
        for r in range(rows - 2):
            a, b = r * cols + i, r * cols + j
            faces += [(a, b, a + cols), (b, b + cols, a + cols)]
    faces = np.array(faces)
    if p.volume(verts, faces) < 0:
        faces = faces[:, ::-1]
    return verts, faces


def box(n=12):
    """A closed cube of side 2, n x n squares a side, corners joined."""
    g = np.linspace(-1, 1, n + 1)
    points, faces = [], []
    for axis in range(3):
        for side in (-1, 1):
            at = len(points)
            for u in g:
                for v in g:
                    q = [0.0, 0.0, 0.0]
                    q[axis], q[(axis + 1) % 3], q[(axis + 2) % 3] = side, u, v
                    points.append(q)
            for i in range(n):
                for j in range(n):
                    a = at + i * (n + 1) + j
                    two = [(a, a + n + 1, a + 1), (a + 1, a + n + 1, a + n + 2)]
                    faces += two if side > 0 else [t[::-1] for t in two]
    points = np.round(np.array(points), 9)
    uniq, inverse = np.unique(points, axis=0, return_inverse=True)
    return uniq, inverse.reshape(-1)[np.array(faces)]


def bend(verts, faces):
    """Mean angle between neighbouring faces, in degrees."""
    a, b = p.face_pairs(faces)
    n = p.unit(p.face_cross(verts, faces))
    return np.degrees(np.arccos(np.clip((n[a] * n[b]).sum(1), -1, 1))).mean()


def cam(az=180.0, el=0.0, near=0.0):
    lens = {"scale": 80.0, "x": 100.0, "y": 100.0, "middle": [0, 0, 0]}
    return {"az": az, "el": el, "near": near, **lens}


def glb_json(path):
    data = pathlib.Path(path).read_bytes()
    size = struct.unpack("<I", data[12:16])[0]
    return json.loads(data[20 : 20 + size]), data[28 + size :]


class Shape(unittest.TestCase):
    @needs_scipy
    def test_smooth_takes_ripples_out_and_keeps_the_size(self):
        verts, faces = ball()
        # the ripple marching cubes leaves: along the height, about two corners long
        ripple = verts * (1 + 0.006 * np.sin(verts[:, 1:2] * 70))
        out = p.smooth(ripple, faces, 0.5)
        self.assertLess(bend(out, faces), 0.7 * bend(ripple, faces))
        change = p.volume(out, faces) / p.volume(ripple, faces)
        self.assertAlmostEqual(change, 1.0, delta=0.005)
        off = np.abs(np.linalg.norm(out, axis=1) - 1).mean()
        self.assertLess(off, 0.8 * np.abs(np.linalg.norm(ripple, axis=1) - 1).mean())

    @needs_scipy
    def test_smooth_keeps_edges(self):
        verts, faces = box()
        rough = verts + np.random.default_rng(1).normal(0, 0.004, verts.shape)
        out = p.smooth(rough, faces, 0.5)
        self.assertLess(bend(out, faces), bend(rough, faces))
        edge = (np.abs(np.abs(verts) - 1) < 1e-6).sum(1) == 2
        # a rounded edge would have gone inwards by a good part of a face (0.17)
        self.assertLess(np.linalg.norm(out - verts, axis=1)[edge].mean(), 0.03)

    @needs_scipy
    def test_smooth_zero_changes_nothing(self):
        verts, faces = ball(12, 24)
        np.testing.assert_allclose(p.smooth(verts, faces, 0), verts)


class Unfold(unittest.TestCase):
    @needs_scipy
    def test_pieces_lie_flat_and_do_not_cover_themselves(self):
        verts, faces = box()
        piece, _ = p.unfold(verts, faces)
        self.assertEqual(piece.max() + 1, 6)  # a cube has six sides
        t = np.linspace(0, 3.6 * np.pi, 160)  # a curled band: over itself from its side
        x, z = (0.3 + 0.05 * t) * np.cos(t), (0.3 + 0.05 * t) * np.sin(t)
        band = np.vstack([np.stack([x, np.full(160, y), z], 1) for y in (0.0, 1.0)])
        i = np.arange(159)
        faces = np.vstack(
            [np.stack([i, i + 1, i + 160], 1), np.stack([i + 1, i + 161, i + 160], 1)]
        )
        piece, uv = p.unfold(band, faces)
        for one in range(piece.max() + 1):
            tri = uv[piece == one]
            tri = (tri - tri.min((0, 1))) * 200 + 1
            e, f = tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0]
            area = np.abs(e[:, 0] * f[:, 1] - e[:, 1] * f[:, 0]).sum() / 2
            w, h = np.ceil(tri.max((0, 1))).astype(int) + 2
            covered = (p.raster(tri, w, h)[0] >= 0).sum()
            self.assertLess(area - covered, 0.05 * area + 2 * (w + h))

    @needs_xatlas
    def test_every_side_of_a_cube_has_its_own_place(self):
        verts, faces = box(1)
        size = 256
        own, uv_faces, uvs = p.unwrap(verts, faces, size)
        np.testing.assert_array_equal(own[uv_faces], faces)
        tri = uvs[uv_faces] * size
        normal = p.unit(p.face_cross(verts, faces))
        side = np.where(normal.sum(1) > 0, 0, 3) + np.abs(normal).argmax(1)
        taken = np.zeros((size, size), int)
        for one in range(6):
            covered = p.raster(tri[side == one], size, size)[0] >= 0
            self.assertGreater(covered.sum(), 0.05 * size**2)
            taken += covered
        self.assertEqual(taken.max(), 1)

    def test_a_piece_thinner_than_a_pixel_gets_its_own_colour(self):
        tri = np.array([[[2.6, 1.0], [2.9, 1.0], [2.75, 9.0]]])
        found = p.raster(tri, 12, 12)
        self.assertEqual((found[0] >= 0).sum(), 0)  # it covers no pixel's middle
        face, b, c = p.cover_edges(tri, *found)
        self.assertTrue((face[1:9, 2] == 0).all())
        self.assertTrue((face[:, 4:] == -1).all())
        self.assertTrue(((b >= 0) & (c >= 0) & (b + c <= 1 + 1e-6)).all())

    def test_a_face_the_packer_lost_is_no_needle(self):
        before = (
            np.array([[0, 0], [1, 0], [0, 1], [1, 1], [1.001, 0], [1, 0.001]]) / 9.0
        )
        faces = np.array([[0, 1, 2], [1, 3, 2], [1, 4, 5]])
        after = before * 0.5 + 0.4
        after[4] = 0  # left at the origin
        own = np.arange(6)
        uvs, new, mine = p.mend(after, faces, own, before, 2048)
        np.testing.assert_array_equal(new[:2], faces[:2])
        np.testing.assert_allclose(uvs[new[2]], np.repeat(after[[1]], 3, 0))
        np.testing.assert_array_equal(mine[new[2]], [1, 4, 5])  # the same shape


class Projection(unittest.TestCase):
    def test_a_slanted_near_face_hides_a_flat_one_behind_it(self):
        lens = cam(near=0.5)  # looks from z = -2
        slant = [[-0.4, -1, -1.5], [-0.4, 1, -1.5], [2, -1, 1], [2, 1, 1]]
        flat = [[-9, -9, -0.6], [-9, 9, -0.6], [9, -9, -0.6], [9, 9, -0.6]]
        verts = np.array(slant + flat, float)
        faces = np.array([[0, 1, 2], [2, 1, 3], [4, 5, 6], [6, 5, 7]])
        face, b, c, depth = p.draw(verts, faces, lens, 200, 200)
        row, col = np.nonzero(face >= 0)
        at = p.mix(verts, faces, face[row, col], b[row, col], c[row, col])
        # the point each pixel names is the one that is seen in that pixel ...
        x, y, d = p.project(at, lens)
        np.testing.assert_allclose(x, col + 0.5, atol=0.01)
        np.testing.assert_allclose(y, row + 0.5, atol=0.01)
        np.testing.assert_allclose(d, depth[row, col], atol=1e-4)
        # ... and the slanted face is in front wherever it is nearer than the flat one
        near = face[row, col] < 2
        self.assertTrue((d[near] > 0.6 - 1e-6).all())
        # it crosses the flat one at z = -0.6; seen from the side, x there is 0.464
        edge = p.project(np.array([[0.464, 0, -0.6]]), lens)[0][0]
        middle = row == 100
        self.assertAlmostEqual(col[middle & near].min() + 0.5, edge, delta=1.1)

    def test_the_nearer_face_wins_where_the_lens_is_at_its_limit(self):
        # near=0.8: corners past d = 1 are held at the lens's limit, the others are not
        lens = cam(near=0.8)
        slant = [[-1, -1, -1.4], [-1, 1, -1.4], [1, -1, -0.2], [1, 1, -0.2]]
        flat = [[-9, -9, -1.06], [-9, 9, -1.06], [9, -9, -1.06], [9, 9, -1.06]]
        faces = np.array([[0, 1, 2], [2, 1, 3]])
        one = p.draw(np.array(slant, float), faces, lens, 200, 200)
        two = p.draw(np.array(flat, float), faces, lens, 200, 200)
        both = p.draw(
            np.array(slant + flat, float), np.vstack([faces, faces + 4]), lens, 200, 200
        )
        clear = (np.abs(one[3] - two[3]) > 1e-4) & (one[0] >= 0) & (two[0] >= 0)
        self.assertGreater((clear & (one[3] > two[3])).sum(), 100)
        np.testing.assert_array_equal((both[0] < 2)[clear], (one[3] > two[3])[clear])

    def test_a_known_point_lands_in_a_known_place(self):
        # the picture's side is -Z: someone looking at it has +X on the left hand
        points = np.array([[0, 0, -1.0], [0.5, 0, -1], [0, 0.5, -1]])
        x, y = p.project(points, cam())[:2]
        np.testing.assert_allclose(x, [100, 60, 100], atol=1e-6)
        np.testing.assert_allclose(y, [100, 100, 60], atol=1e-6)

    def test_sides_are_named_as_seen_from_the_front(self):
        for name, toward in (
            ("back", [0, 0, 1]),
            ("left", [1, 0, 0]),
            ("right", [-1, 0, 0]),
            ("top", [0, 1, 0]),
        ):
            _, _, got = p.axes(*p.VIEWS[name])
            np.testing.assert_allclose(got, toward, atol=1e-9, err_msg=name)

    @needs_scipy
    def test_a_pixel_is_put_where_it_was_seen_not_mirrored(self):
        verts, faces = box()
        rgba = np.zeros((200, 200, 4), np.uint8)
        rgba[20:180, 20:180] = (40, 60, 80, 255)
        rgba[40:60, 130:150, :3] = (250, 10, 10)  # upper right of the picture
        view = p.View(
            "front", rgba, verts, faces, p.vertex_normals(verts, faces), cam()
        )
        front = np.array([[-0.5, 0.625, -1], [0.5, 0.625, -1], [-0.5, -0.625, -1]])
        n = np.tile([0.0, 0, -1], (3, 1))
        col, row, weight = view.look(front, n)
        got = view.sample(view.rgb, col, row)
        self.assertGreater(weight.min(), 0.9)
        np.testing.assert_allclose(got[0], (250, 10, 10), atol=2)
        np.testing.assert_allclose(got[1:], [(40, 60, 80)] * 2, atol=2)
        # what the picture cannot see takes nothing from it: the back, and a side
        hidden = np.array([[-0.5, 0.625, 1], [1, 0, 0]])
        _, _, weight = view.look(hidden, np.array([[0.0, 0, 1], [1, 0, 0]]))
        self.assertLess(weight.max(), 0.01)


class Match(unittest.TestCase):
    def match(self, picture, texture, alpha=True):
        class Seen:
            h = w = 40
            face = np.zeros((40, 40), int)
            b = c = np.full((40, 40), 0.25, np.float32)
            plain = picture.astype(np.float32)
            span = 40

        Seen.alpha = np.full((40, 40), alpha)
        verts, faces = np.eye(3), np.array([[0, 1, 2]])
        uvs = np.array([[0, 0], [1, 0], [0, 1.0]])
        return p.picture_match(Seen, verts, faces, uvs, faces, texture)

    @needs_scipy
    def test_nothing_to_compare_is_none_not_nan(self):
        one = np.full((40, 40, 3), 200, np.uint8)
        diff, detail, _ = self.match(one, one)
        self.assertEqual((diff, detail), (0.0, None))
        self.assertIsNone(self.match(one, one, alpha=False)[0])
        json.dumps([diff, detail], allow_nan=False)

    def test_the_report_leaves_such_a_number_out(self):
        d = {"cameras": {"front": {"match": 0.97}}, "real": 0.2}
        d.update(colour_difference=2.55, detail=None)
        text = "\n".join(tool.report(d, []))
        self.assertIn("colour off by 1%", text)
        self.assertNotIn("detail", text)


class Materials(unittest.TestCase):
    def test_varnish_without_maps(self):
        s = {"metal": 0.0, "rough": 0.4, "coat": 1.0}
        verts, faces = ball(8, 16)
        with tempfile.TemporaryDirectory() as tmp:
            glb = pathlib.Path(tmp, "a.glb")
            colours = np.full((len(verts), 3), 90)
            p.pack_glb(glb, verts, p.unit(verts), faces, p.plain_material(s), colours=colours)  # fmt: skip
            head, _ = glb_json(glb)
        self.assertEqual(head["extensionsUsed"], ["KHR_materials_clearcoat"])
        coat = head["materials"][0]["extensions"]["KHR_materials_clearcoat"]
        self.assertEqual(coat["clearcoatFactor"], 1.0)
        self.assertNotIn("extensions", p.plain_material({**s, "coat": 0.0}))

    def test_lines(self):
        got = p.parse_materials(
            "// brass\n#c0a060: metal 1, rough 0.25\n\n2a5a50: coat=0.6"
        )
        self.assertEqual(got[0], {"color": (192, 160, 96), "metal": 1.0, "rough": 0.25})
        self.assertEqual(got[1], {"color": (42, 90, 80), "coat": 0.6})
        for bad in (
            "c0a060 metal 1",
            "#c0a060: metal 2",
            "#zzzzzz: rough 1",
            "#c0a060: gold 1",
        ):
            with self.assertRaisesRegex(ValueError, "line 1"):
                p.parse_materials(bad)

    def test_only_the_named_colour_changes(self):
        rgb = np.array(
            [(192, 160, 96), (150, 122, 70), (240, 238, 230), (40, 90, 80)], float
        )
        regions = p.parse_materials("#c0a060: metal 1, rough 0.25")
        rough, metal, coat = p.region_maps(rgb, regions, 0.8, 0.0, 0.0)
        np.testing.assert_allclose(rough, [0.25, 0.25, 0.8, 0.8], atol=0.01)
        np.testing.assert_allclose(metal, [1, 1, 0, 0], atol=0.01)
        np.testing.assert_allclose(coat, 0)


class Names(unittest.TestCase):
    def test_views_belong_to_their_picture(self):
        with tempfile.TemporaryDirectory() as tmp:
            src = pathlib.Path(tmp)
            for n in ("jar.png", "jar_back.jpg", "jar_LEFT.png", "chair_back.png"):
                (src / n).write_bytes(b"")
            (src / "jar_material.txt").write_text("#c0a060: metal 1")
            files = sorted(f for f in src.iterdir() if f.suffix != ".txt")
            items = {i["name"]: i for i in tool.gather(src, files)}
            # a chair_back with no chair.png is a picture of its own
            self.assertEqual(set(items), {"jar", "chair_back"})
            self.assertEqual({k: f.name for k, f in items["jar"]["views"].items()},
                             {"back": "jar_back.jpg", "left": "jar_LEFT.png"})  # fmt: skip
            self.assertEqual(items["jar"]["materials"].name, "jar_material.txt")
            self.assertIsNone(items["chair_back"]["materials"])

    def test_parts_folders(self):
        with tempfile.TemporaryDirectory() as tmp:
            src = pathlib.Path(tmp)
            (src / "jar_parts").mkdir()
            (src / "other_parts").mkdir()
            (src / "jar_parts/parts.json").write_text("{}")
            os.environ.pop("ONLY", None)
            self.assertEqual(tool.parts_folders(src), {"jar": src / "jar_parts"})
            self.assertEqual(
                tool.parts_folders(src / "jar_parts"), {"jar": src / "jar_parts"}
            )


class Parts(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.parts = pathlib.Path(self.tmp.name, "a_parts")
        self.parts.mkdir()
        verts, faces = ball(8, 16)
        uvs = np.column_stack([(verts[:, 0] + 1) / 2, (verts[:, 1] + 1) / 2])
        p.write_obj(self.parts / "shape.obj", verts, p.unit(verts), uvs, faces, faces)
        files = {"shape": "shape.obj"}
        for i, m in enumerate(p.MAPS):
            colour = m in ("color", "normal")
            files[m] = f"{m}.png"
            Image.new("RGB" if colour else "L", (32, 32),
                      (90, 128, 250) if colour else 30 * i).save(self.parts / files[m])  # fmt: skip
        (self.parts / "parts.json").write_text(json.dumps({"files": files}))
        self.count = len(faces)

    def made(self):
        glb = pathlib.Path(self.tmp.name, "a.glb")
        note = p.build(self.parts, glb)
        head, data = glb_json(glb)
        views = head["bufferViews"]
        blobs = [
            data[v["byteOffset"] : v["byteOffset"] + v["byteLength"]] for v in views
        ]
        pictures = [blobs[i["bufferView"]] for i in head["images"]]
        return note, head, blobs, pictures

    def test_standard_material_with_every_map(self):
        note, head, _, _ = self.made()
        self.assertEqual(note["faces"], self.count)
        self.assertEqual(note["maps"], list(p.MAPS))
        m = head["materials"][0]
        self.assertIn("baseColorTexture", m["pbrMetallicRoughness"])
        self.assertIn("metallicRoughnessTexture", m["pbrMetallicRoughness"])
        self.assertIn("normalTexture", m)
        self.assertIn("occlusionTexture", m)
        self.assertIn("KHR_materials_clearcoat", m["extensions"])
        self.assertIn("mikedh/trimesh", head["asset"]["generator"])  # prod rig reads it

    def test_an_edited_map_changes_only_itself(self):
        _, head, blobs, before = self.made()
        Image.new("L", (32, 32), 200).save(self.parts / "roughness.png")
        _, again, new, after = self.made()
        self.assertEqual(head["materials"], again["materials"])
        changed = [
            i for i, (a, b) in enumerate(zip(before, after, strict=True)) if a != b
        ]
        self.assertEqual(
            changed,
            [
                head["materials"][0]["pbrMetallicRoughness"][
                    "metallicRoughnessTexture"
                ]["index"]
            ],
        )
        shape = len(blobs) - len(before)
        self.assertEqual(blobs[:shape], new[:shape])
        # and in that picture only the green (rough) channel
        a, b = (
            np.asarray(Image.open(io.BytesIO(x[changed[0]]))) for x in (before, after)
        )
        self.assertTrue((a[..., [0, 2]] == b[..., [0, 2]]).all())
        self.assertTrue((b[..., 1] == 200).all())

    def test_a_map_taken_away_is_left_out(self):
        (self.parts / "coat.png").unlink()
        note, head, _, _ = self.made()
        self.assertNotIn("coat", note["maps"])
        self.assertNotIn("extensions", head["materials"][0])

    def again(self, src, **env):
        """prod model3d on a project, Blender left out: (model3d.txt, what was shown)."""
        out = pathlib.Path(self.tmp.name, "out")
        out.mkdir(exist_ok=True)
        shown = []
        keep = {k: v for k, v in os.environ.items() if k not in ("ONLY", "ENGINE")}
        with (
            mock.patch.dict(os.environ, {**keep, **env}, clear=True),
            mock.patch.object(tool, "show", lambda *a: shown.append(a)),
        ):
            tool.model3d(src, out)
        return (out / "model3d.txt").read_text(encoding="utf-8"), shown

    def engine(self, name):
        note = json.loads((self.parts / "parts.json").read_text())
        note["engine"] = name
        (self.parts / "parts.json").write_text(json.dumps(note))

    def test_only_a_parts_folder_beside_unrelated_pictures(self):
        src = self.parts.parent
        Image.new("RGB", (8, 8)).save(src / "chair.png")
        self.engine("triposr")
        text, shown = self.again(src, ONLY="a_parts")
        self.assertEqual(len(shown), 1)
        self.assertIn("a: put together from a_parts/", text)

    def test_a_rebuilt_shape_keeps_its_licence(self):
        self.engine("hunyuan")
        text, _ = self.again(self.parts)
        self.assertIn("EU, the UK or South Korea", text)
        self.engine("triposr")
        text, _ = self.again(self.parts)
        self.assertNotIn("South Korea", text)
        self.engine(None)
        text, _ = self.again(self.parts)
        self.assertIn("does not say which model", text)

    def test_nothing_comes_from_outside_the_folder(self):
        self.engine("triposr")
        outside = pathlib.Path(self.tmp.name, "private.png")
        Image.new("L", (8, 8)).save(outside)
        whole = json.loads((self.parts / "parts.json").read_text())

        def refused(why):
            with self.assertRaisesRegex(ValueError, why):
                p.build(self.parts, pathlib.Path(self.tmp.name, "a.glb"))
            with self.assertRaisesRegex(SystemExit, why):
                self.again(self.parts)
            self.assertFalse(list(pathlib.Path(self.tmp.name, "out").rglob("*.png")))

        for key in ("picture", "ao"):
            for bad in ("../private.png", str(outside), "..", 5):
                note = {**whole, "files": {**whole["files"], key: bad}}
                (self.parts / "parts.json").write_text(json.dumps(note))
                refused("not the name of a file here")
        (self.parts / "parts.json").write_text(json.dumps(whole))
        (self.parts / "ao.png").unlink()
        (self.parts / "ao.png").symlink_to(outside)
        refused("link to another place")

    def test_a_file_that_is_not_named_stays_behind(self):
        self.engine("triposr")
        (self.parts / "extra.png").symlink_to("/etc/hosts")
        self.again(self.parts)
        out = pathlib.Path(self.tmp.name, "out/a_parts")
        self.assertFalse((out / "extra.png").exists())
        self.assertTrue((out / "shape.obj").is_file())

    def test_a_parts_folder_that_is_a_link_is_refused(self):
        link = pathlib.Path(self.tmp.name, "b_parts")
        link.symlink_to(self.parts)
        with self.assertRaisesRegex(ValueError, "a link"):
            p.parts_files(link)

    def test_a_shape_without_uvs_is_told(self):
        (self.parts / "shape.obj").write_text("v 0 0 0\nv 1 0 0\nv 0 1 0\nf 1 2 3\n")
        with self.assertRaisesRegex(ValueError, "UVs"):
            self.made()


if __name__ == "__main__":
    unittest.main()
