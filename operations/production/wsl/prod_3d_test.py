"""Tests for prod_3d.py: python3 -m unittest prod_3d_test

The PBR maps need numpy and OpenCV; Blender jobs are checked by the self-test and real runs."""

import os
import pathlib
import sys
import tempfile
import types
import unittest
from unittest import mock

sys.path.insert(0, str(pathlib.Path(__file__).parent))
import prod_3d as p3  # noqa: E402

try:
    import cv2  # noqa: F401
    import numpy as np

    HAVE = True
except ImportError:
    HAVE = False


class ModelsTest(unittest.TestCase):
    def test_only_models_and_not_results(self):
        with tempfile.TemporaryDirectory() as tmp:
            d = pathlib.Path(tmp)
            for n in ("a.glb", "b.FBX", "a_opt.glb", "c.png", ".hidden.obj"):
                (d / n).write_text("x")
            self.assertEqual(
                [f.name for f in p3.models(d, ("_opt",))], ["a.glb", "b.FBX"]
            )
            with self.assertRaises(SystemExit):
                p3.models(d / "c.png")


class Product3dTest(unittest.TestCase):
    def shoot(self, **env):
        jobs = []
        kit = types.SimpleNamespace(
            brand_kit=lambda: (None, (20, 90, 80)), tint=lambda c, k: (230, 240, 238)
        )
        with (
            tempfile.TemporaryDirectory() as tmp,
            mock.patch.dict(os.environ, env),
            mock.patch.dict(sys.modules, prod_design=kit),
            mock.patch.object(p3, "blend", jobs.append),
            mock.patch.object(p3, "video"),
            mock.patch.object(p3, "sheet"),
        ):
            (pathlib.Path(tmp) / "a.glb").write_text("x")
            p3.product3d(tmp, tmp)
        return {j["colour"] for j in jobs}

    def test_true_colours_reach_every_picture_and_the_turntable(self):
        self.assertEqual(self.shoot(COLOUR="true"), {"true"})
        self.assertEqual(self.shoot(COLOUR="1"), {"true"})
        self.assertEqual(self.shoot(COLOUR=""), {"soft"})
        with self.assertRaises(SystemExit):
            self.shoot(COLOUR="loud")


@unittest.skipUnless(HAVE, "numpy and OpenCV are not installed")
class PbrTest(unittest.TestCase):
    def test_maps(self):
        rng = np.random.default_rng(0)
        img = (rng.random((128, 128, 3)) * 255).astype(np.uint8)
        albedo, normal, rough, height = p3.pbr_maps(img)
        self.assertEqual(albedo.shape, (128, 128, 3))
        self.assertEqual(normal.shape, (128, 128, 3))
        n = normal * 2 - 1
        self.assertTrue(np.allclose(np.linalg.norm(n, axis=-1), 1.0, atol=1e-4))
        self.assertTrue((n[..., 2] > 0).all())  # every normal faces out of the surface
        for m in (albedo, rough, height):
            self.assertGreaterEqual(m.min(), 0.0)
            self.assertLessEqual(m.max(), 1.0)

    def test_a_flat_photo_gives_a_flat_normal(self):
        img = np.full((64, 64, 3), 128, np.uint8)
        _a, normal, _r, _h = p3.pbr_maps(img)
        self.assertTrue(np.allclose(normal[..., 2], 1.0, atol=1e-3))


if __name__ == "__main__":
    unittest.main()
