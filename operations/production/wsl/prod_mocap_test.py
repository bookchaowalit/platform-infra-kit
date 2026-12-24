"""Tests for prod_mocap.py: python3 -m unittest prod_mocap_test

The points of a made-up person in known poses go in; no model and no video is needed."""

import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).parent))
try:
    import numpy as np
    import prod_mocap as pm
    import prod_retarget as rt

    HAVE = True
except ImportError:
    HAVE = False


def person(arm=0.0, knee=0.0, turn=0.0, at=(0, 0, 0)):
    """33 points, z up, looking along -y: the left arm raised, the right knee lifted, turned."""
    x, y, z = np.eye(3)
    p = np.zeros((33, 3))
    p[pm.NOSE] = (0, -0.12, 1.62)
    for s, sign in ((0, 1), (1, -1)):
        p[pm.EARS[s]] = (sign * 0.08, 0, 1.65)
        p[pm.SHOULDER[s]] = (sign * 0.18, 0, 1.45)
        down = rt.axis_turn(y, -arm if s == 0 else 0) @ -z
        p[pm.ELBOW[s]] = p[pm.SHOULDER[s]] + 0.3 * down
        p[pm.WRIST[s]] = p[pm.ELBOW[s]] + 0.25 * down
        for k in (*pm.KNUCKLES[s], 21 + s):
            p[k] = p[pm.WRIST[s]] + 0.08 * down
        p[pm.HIP[s]] = (sign * 0.1, 0, 0.95)
        thigh = rt.axis_turn(x, -knee if s else 0) @ -z
        p[pm.KNEE[s]] = p[pm.HIP[s]] + 0.45 * thigh
        p[pm.ANKLE[s]] = p[pm.KNEE[s]] - 0.42 * z
        p[pm.HEEL[s]] = p[pm.ANKLE[s]] + (0, 0.04, -0.08)
        p[pm.TOE[s]] = p[pm.ANKLE[s]] + (0, -0.18, -0.08)
    return p @ rt.axis_turn(z, turn).T + at


def seen(points, scale=400):
    """The same points in a picture, and as the pose model gives them (from the hips, y down)."""
    hips = points[:, list(pm.HIP)].mean(1, keepdims=True)
    q = points - hips
    flat = np.stack(
        [
            640 + points[..., 0] * scale,
            700 - points[..., 2] * scale,
            points[..., 1] * scale,
            0 * points[..., 0] + 1,
        ],
        -1,
    )
    return flat, np.stack([q[..., 0], -q[..., 2], q[..., 1]], -1)


@unittest.skipUnless(HAVE, "numpy is not installed")
class MocapTest(unittest.TestCase):
    def bones(self, points):
        flat, world = seen(np.array(points))
        p = pm.true_lengths(flat, pm.up_right(world), 24)
        bones = pm.skeleton(p)
        turns = pm.solve(p, bones)
        return p, bones, turns, pm.travel(flat, p, 24, True)

    def way(self, bones, turns, name):
        i = next(i for i, b in enumerate(bones) if b["name"] == name)
        return rt.unit(turns[:, i] @ (bones[i]["tail"] - bones[i]["head"]))

    def test_known_poses(self):
        x, y, z = np.eye(3)
        poses = [(0, 0, 0), (1.5, 0, 0), (0, 1.2, 0), (0.8, 0.6, 0.7), (0.8, 0.6, -2.0)]
        _p, bones, turns, _at = self.bones([person(*q) for q in poses])
        for f, (arm, knee, turn) in enumerate(poses):
            round_ = rt.axis_turn(z, turn)
            want = {
                "LeftForeArm": rt.axis_turn(y, -arm) @ -z,
                "RightForeArm": -z,
                "LeftUpLeg": -z,
                "RightUpLeg": rt.axis_turn(x, -knee) @ -z,
                "RightLeg": -z,
            }
            for name, w in want.items():
                self.assertGreater(
                    self.way(bones, turns, name)[f] @ round_ @ w, 0.98, (f, name)
                )
            self.assertGreater(turns[f, 0][:, 0] @ round_ @ x, 0.98)  # the hips' side
            head = turns[f, next(i for i, b in enumerate(bones) if b["name"] == "Head")]
            self.assertGreater(head @ -y @ round_ @ -y, 0.9)

    def test_feet_on_the_floor_a_jump_and_a_step_aside(self):
        up = [0.0] * 30 + [0.1, 0.2, 0.25, 0.2, 0.1] + [0.0] * 30
        p = [person(at=(f / 64, 0, h)) for f, h in enumerate(up)]
        _p, _bones, _turns, at = self.bones(p)
        self.assertAlmostEqual(at[-1, 0] - at[0, 0], 1.0, delta=0.05)
        self.assertAlmostEqual(at[0, 2], 0.95, delta=0.03)
        self.assertAlmostEqual(at[32, 2] - at[0, 2], 0.25, delta=0.03)
        self.assertAlmostEqual(at[-1, 2], at[0, 2], delta=0.02)

    def test_a_straight_knee_the_model_bends(self):
        flat, world = seen(np.array([person()] * 5))
        world[:, pm.KNEE[0], 2] -= 0.12  # nearer to the camera than it is
        p = pm.true_lengths(flat, pm.up_right(world), 24)
        knee = p[0, pm.KNEE[0]] - p[0, pm.HIP[0]]
        self.assertLess(abs(knee[1]) / np.linalg.norm(knee), 0.1)

    def test_gaps_and_smoothing(self):
        x = np.arange(10.0)[:, None]
        good = np.ones(10, bool)
        good[3:6] = False
        self.assertTrue(np.allclose(pm.fill(np.where(good[:, None], x, 0), good), x))
        self.assertTrue(
            np.allclose(pm.smooth(x, 24, 0.3), x)
        )  # a steady move stays one
        rough = x + np.random.default_rng(1).normal(0, 0.3, x.shape)
        self.assertLess(
            np.abs(np.diff(pm.smooth(rough, 24, 0.3), 2, 0)).mean(),
            np.abs(np.diff(rough, 2, 0)).mean() / 2,
        )
        for n in (1, 2, 3):
            self.assertEqual(len(pm.smooth(x[:n], 24, 1)), n)

    def test_the_bvh_of_it_moves_another_body(self):
        _p, bones, turns, at = self.bones(
            [person(0.1 * f, 0.05 * f) for f in range(12)]
        )
        source = rt.read_bvh(rt.write_bvh(bones, turns, at, 24))
        got, _front = rt.roles(source["bones"])
        self.assertEqual(
            {"hips", "chest", "head", "l_hand", "r_foot"} - set(got), set()
        )
        out, _move, _names = rt.retarget(source, bones, [11 / 24])
        self.assertLess(np.abs(out[0] - turns[11]).max(), 1e-3)


@unittest.skipUnless(HAVE, "numpy is not installed")
class StreamTest(unittest.TestCase):
    def test_the_stream_players_show_is_read(self):
        cover = {"index": 0, "disposition": {"default": 1, "attached_pic": 1}}
        side = {"index": 1, "disposition": {"default": 0, "attached_pic": 0}}
        main = {"index": 2, "disposition": {"default": 1, "attached_pic": 0}}
        self.assertIs(pm.picture_stream([cover, side, main]), main)
        self.assertIs(pm.picture_stream([cover, side]), side)
        self.assertIs(pm.picture_stream([side]), side)


if __name__ == "__main__":
    unittest.main()
