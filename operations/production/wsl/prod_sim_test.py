"""Tests for prod_sim.py: python3 -m unittest prod_sim_test

Hair on a flat skin and on a ball: it keeps its length, hangs, goes with the skin and the wind,
and stays out of the body."""

import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).parent))
try:
    import numpy as np
    import prod_sim as sim

    HAVE = True
except ImportError:
    HAVE = False


@unittest.skipUnless(HAVE, "numpy is not installed")
class HairTest(unittest.TestCase):
    def setUp(self):
        # a wall that looks along +x: two triangles
        self.pts = np.array([[0, -1, 0], [0, 1, 0], [0, 1, 2], [0, -1, 2.0]])
        self.tris = np.array([[0, 1, 2], [0, 2, 3]])
        self.normals = np.array([[1.0, 0, 0], [1, 0, 0]])

    def hair(self, frames=24, move=None, push=None, **kw):
        tri, w = sim.scatter(
            self.pts, self.tris, self.normals, 40, 1, lambda m, n: n[:, 0] > 0
        )
        rest = sim.grow(self.normals[tri], 0.5, 0, 8, 0.3, 2)
        roots, turns = [], []
        for f in range(frames):
            at, turn = sim.frames_at(
                self.pts + (move(f) if move else 0), self.tris, tri, w
            )
            roots.append(at)
            turns.append(turn)
        opts = {"stiff": 0.1, "wind": [0, 0, 0], "settle": 24} | kw
        out = sim.simulate(
            rest,
            np.stack(roots),
            np.stack(turns),
            24,
            push=push or (lambda p, f: p),
            **opts,
        )
        return rest, np.stack(roots), out

    def test_it_keeps_its_length_and_its_root(self):
        rest, roots, out = self.hair(wind=[0, 8, 0])
        self.assertEqual(out.shape, (24, 40, 9, 3))
        self.assertTrue(np.allclose(out[:, :, 0], roots))
        want = np.linalg.norm(np.diff(rest, axis=1), axis=-1)
        got = np.linalg.norm(np.diff(out, axis=2), axis=-1)
        self.assertLess(np.abs(got[:, :, 1:] - want[:, 1:]).max(), 1e-6)

    def test_it_hangs_and_comes_to_rest(self):
        _rest, _roots, out = self.hair(settle=96)
        self.assertLess((out[-1, :, -1, 2] - out[-1, :, 0, 2]).max(), -0.1)
        self.assertLess(np.abs(out[-1] - out[-2]).max(), 0.002)

    def test_stiff_hair_keeps_its_shape(self):
        rest, roots, out = self.hair(stiff=1)
        soft = self.hair(stiff=0)[2]
        way = roots[-1][:, None] + rest
        self.assertLess(np.abs(out[-1] - way).mean(), np.abs(soft[-1] - way).mean() / 2)

    def test_the_wind_blows_it(self):
        still, blown = self.hair()[2], self.hair(wind=[0, 8, 0])[2]
        self.assertGreater((blown - still)[-1, :, -1, 1].mean(), 0.03)

    def test_it_trails_behind_the_skin(self):
        out = self.hair(move=lambda f: np.array([0, 0.05 * f, 0]))[2]
        self.assertLess((out[6, :, -1, 1] - out[6, :, 0, 1]).mean(), -0.03)

    def test_it_stays_out_of_the_body(self):
        def push(p, _f):
            p = p.copy()
            p[:, 0] = np.maximum(p[:, 0], 0.01)
            return p

        out = self.hair(wind=[-10, 0, 0], push=push)[2]
        self.assertGreater(out[:, :, 2:, 0].min(), -0.03)

    def test_it_is_the_same_every_time(self):
        self.assertTrue(
            (self.hair(wind=[3, 0, 0])[2] == self.hair(wind=[3, 0, 0])[2]).all()
        )

    def test_only_where_it_is_wanted(self):
        self.assertIsNone(
            sim.scatter(
                self.pts, self.tris, self.normals, 5, 1, lambda m, n: n[:, 0] < 0
            )
        )
        tri, w = sim.scatter(
            self.pts, self.tris, self.normals, 50, 1, lambda m, n: m[:, 1] > 0
        )
        self.assertEqual(set(tri), {0})
        self.assertTrue(np.allclose(w.sum(1), 1))


if __name__ == "__main__":
    unittest.main()
