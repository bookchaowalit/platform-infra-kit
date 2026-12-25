"""Tests for prod_mocap.py: python3 -m unittest prod_mocap_test

The points of a made-up person in known poses go in; no model and no video is needed."""

import itertools
import math
import pathlib
import sys
import tempfile
import time
import unittest
from importlib.util import find_spec
from unittest import mock

sys.path.insert(0, str(pathlib.Path(__file__).parent))
try:
    import numpy as np
    import prod_mocap as pm
    import prod_mocap_face as fc
    import prod_mocap_hands as hd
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


RED, BLUE = (np.eye(128)[3], np.eye(128)[90]) if HAVE else (None, None)


@unittest.skipUnless(HAVE, "numpy is not installed")
class PeopleTest(unittest.TestCase):
    def follow(self, ways, looks, hidden=()):
        """The places given out for people who walk `ways` [person, frame, 2]; hidden: frames
        where only the last one is seen."""
        crowd = pm.Crowd(24)
        for f in range(len(ways[0])):
            seen = []
            for who, way in enumerate(ways):
                if f in hidden and who < len(ways) - 1:
                    continue
                seen.append({"at": np.array(way[f], float), "size": 200.0, "look": looks[who], "p": None, "who": who})  # fmt: skip
            crowd.step(f, seen[::-1] if f % 2 else seen)  # in any order
        return crowd.main(4)

    def test_who_is_who_through_a_crossing(self):
        n = 72
        x = np.linspace(100, 1000, n)
        ways = [np.stack([x, 0 * x + 300], 1), np.stack([x[::-1], 0 * x + 310], 1)]
        gone = range(32, 41)  # one hides the other
        for looks in ((RED, BLUE), (RED, RED)):  # dressed alike: by their way alone
            got = self.follow(ways, looks, gone)
            self.assertEqual(len(got), 2)
            for who, w in enumerate(got):  # from left to right
                self.assertEqual({s["who"] for s in w["rows"].values()}, {who})
                self.assertGreaterEqual(len(w["rows"]), n - len(gone))

    def test_who_turns_back_is_told_by_the_clothes(self):
        x = np.r_[np.linspace(100, 540, 36), np.linspace(540, 100, 36)]
        ways = [np.stack([x, 0 * x + 300], 1), np.stack([1100 - x, 0 * x + 310], 1)]
        got = self.follow(ways, (RED, BLUE), range(32, 41))
        for who, w in enumerate(got):
            self.assertEqual({s["who"] for s in w["rows"].values()}, {who})

    def test_rows_that_were_mixed_up_are_put_right(self):
        x = np.linspace(100, 1000, 60)
        rows = [{}, {}]
        for f in range(60):
            for who, at in enumerate((x[f], 1100 - x[f])):
                if who == 0 and 27 <= f < 34:
                    continue
                keep = who if f < 30 else 1 - who  # swapped at the crossing
                rows[keep][f] = {"at": np.array([at, 300.0]), "size": 200.0, "look": RED, "who": who}  # fmt: skip
        pm.untangle(*rows, 24)
        for who in (0, 1):
            self.assertEqual({r["who"] for r in rows[who].values()}, {who})
            self.assertEqual(list(rows[who]), sorted(rows[who]))

    def test_pairs_cost_the_least_and_a_far_one_stays_alone(self):
        cost = np.array([[1.0, 0.5], [0.6, np.inf]])
        self.assertEqual(pm.best_pairs(cost, 5), [(0, 1), (1, 0)])
        self.assertEqual(pm.best_pairs(np.array([[3.0]]), 1.8), [])
        self.assertEqual(pm.best_pairs(np.zeros((2, 0)), 1.8), [])

    def test_pairs_are_the_best_there_are_and_quick(self):
        dice = np.random.default_rng(4)
        for _ in range(150):
            r, c = dice.integers(1, 5, 2)
            cost = dice.uniform(0, 3, (r, c))
            cost[dice.random((r, c)) < 0.3] = np.inf
            least = np.inf
            for way in itertools.product(
                range(-1, c), repeat=int(r)
            ):  # every way there is
                used = [x for x in way if x >= 0]
                if len(set(used)) == len(used):
                    least = min(least, sum(1.8 if x < 0 else cost[i, x] for i, x in enumerate(way)))  # fmt: skip
            got = pm.best_pairs(cost, 1.8)
            self.assertEqual(len({x for _i, x in got}), len(got))
            total = sum(cost[p] for p in got) + 1.8 * (r - len(got))
            self.assertAlmostEqual(total, least, places=9)
        start = time.perf_counter()
        self.assertEqual(len(pm.best_pairs(dice.uniform(0, 1, (60, 60)), 1.8)), 60)
        self.assertLess(time.perf_counter() - start, 1)

    def test_who_is_long_gone_is_not_weighed(self):
        cost = np.full((400, 2), 99.0)
        cost[37, 1], cost[37, 0], cost[250, 1] = 0.2, 1.0, 0.4
        cost[300] = 5  # nearer than nothing, but staying alone is cheaper
        start = time.perf_counter()
        for _ in range(100):
            got = pm.best_pairs(cost, 1.8)
        self.assertLess(time.perf_counter() - start, 1)
        self.assertEqual(got, [(37, 0), (250, 1)])
        self.assertEqual(pm.best_pairs(np.full((3, 2), 99.0), 1.8), [])

    def test_a_short_one_still_shows_a_swap(self):
        """Rows swapped at a crossing that one of the two is only 11 frames long for."""
        crowd = pm.Crowd(24)
        x = np.linspace(100, 1000, 60)
        rows = [{}, {}]
        for f in range(60):
            for who, at in enumerate((x[f], 1100 - x[f])):
                if who == 1 and not (24 <= f < 28 or 32 <= f < 39):
                    continue
                keep = who if f < 30 else 1 - who
                rows[keep][f] = {"at": np.array([at, 300.0]), "size": 100.0, "look": RED, "who": who}  # fmt: skip
        # the 21 frames after it that both have went to the wrong one
        rows[1] = {f: r for f, r in rows[1].items() if f < 37}
        self.assertLess(len(rows[1]), 12)
        crowd.people = [{"rows": r} for r in rows]
        got = crowd.main(4)
        self.assertEqual(len(got), 1)  # who is short in truth is left out
        self.assertEqual({r["who"] for r in got[0]["rows"].values()}, {0})
        self.assertIn(36, got[0]["rows"])

    def follow_whip(self, moving):
        """Two dressed alike who stand still, 300 px apart, while the camera whips by 300 px at
        once: who is found where, from follow_people without its models."""
        shift = [0] * 12 + [300] * 12
        path = [np.array([[1, 0, s], [0, 1, 0.0]]) for s in shift]
        spots = np.array([[500.0, 300], [800.0, 300]])

        def pose(_net, f, circle):
            there = spots - [shift[f], 0]
            far = np.linalg.norm(there - circle[0], axis=1)
            who = int(np.argmin(far))
            if far[who] > 60:
                return None
            p = np.zeros((35, 4))
            p[:, :2] = there[who] + np.arange(35)[:, None] % 7 * 5
            p[[23, 24, 33], :2] = there[who]
            p[34, :2] = there[who] - [0, 100]
            return p, np.full((35, 3), who), 1.0

        def boxes(_net, f):
            there = spots - [shift[f], 0]
            return np.concatenate([there - [40, 100], there + [40, 100]], 1)

        def settle(
            boxes,
        ):  # the people of this very frame are hidden, not the last one's
            f = camera.move.call_args.args[0]
            self.assertEqual(len(boxes), 2)
            for spot in spots - [shift[f], 0]:
                self.assertEqual(sum((b[:2] < spot).all() and (spot < b[2:]).all() for b in boxes), 1)  # fmt: skip
            return path[f]

        camera = mock.Mock(move=mock.Mock(side_effect=lambda f: path[f]), settle=mock.Mock(side_effect=settle)) if moving else None  # fmt: skip
        with mock.patch.multiple(pm, model=lambda _w: None, find_pose=pose, find_people=boxes, clothes=lambda *_a: RED):  # fmt: skip
            got = pm.follow_people(range(24), 2, 24, camera)
        if camera:
            self.assertEqual(camera.settle.call_count, 24)
        return [set(world[ok][:, 0, 0]) for _flat, world, ok in got]

    def test_who_is_who_is_told_on_the_still_background(self):
        self.assertEqual(self.follow_whip(True), [{0.0}, {1.0}])
        self.assertNotEqual(self.follow_whip(False), [{0.0}, {1.0}])  # as it was

    def test_all_on_one_floor(self):
        """Two people 2 m apart, the second twice as far away."""
        flat, p, at = [], [], []
        for place, scale in ((-1.0, 400), (1.0, 200)):
            a = np.array([person()] * 8)
            f, w = seen(a, scale)
            f[..., 0] += place * scale
            q = pm.true_lengths(f, pm.up_right(w), 24)
            flat.append(f)
            p.append(q)
            at.append(pm.travel(f, q, 24, True))
        got = pm.together(flat, p, at, 1280, 1000, 24)
        self.assertAlmostEqual(got[0][0, 0], -1, delta=0.06)
        self.assertAlmostEqual(got[1][0, 0], 1, delta=0.06)
        self.assertAlmostEqual(got[0][0, 1], 0, delta=0.01)
        self.assertAlmostEqual(got[1][0, 1], 1000 / 200 - 1000 / 400, delta=0.2)


@unittest.skipUnless(HAVE, "numpy is not installed")
class CameraTest(unittest.TestCase):
    @unittest.skipUnless(find_spec("cv2"), "OpenCV is not installed")
    def test_background_that_moves_to_where_a_person_was(self):
        """The only detail of the background goes, in one frame, to where a person just stood."""
        import cv2

        dice = np.random.default_rng(1)
        wide = np.full((300, 900, 3), 90, np.uint8)
        for x, y in dice.integers((330, 30), (380, 270), (90, 2)):
            cv2.circle(wide, (int(x), int(y)), 8, dice.integers(0, 255, 3).tolist(), -1)
        place = [0, 0, 60, 60]  # the camera's
        camera = pm.Camera()
        for f, x in enumerate(place):
            m = camera.move(wide[:, x : x + 600])
            self.assertAlmostEqual(m[0, 2], x, delta=0.5)
            person_ = [200, 0, 326, 300] if f < 2 else [0, 0, 100, 300]
            m = camera.settle([person_])
            self.assertAlmostEqual(m[0, 2], x, delta=0.5)
        self.assertEqual(camera.blind, [])
        self.assertTrue(pm.outside(camera.now, [person_]).all())

    def test_a_camera_that_pans_rolls_and_zooms_is_taken_out(self):
        points = np.array([person(0.1 * f, at=(0.01 * f, 0, 0)) for f in range(20)])
        flat, world = seen(points)
        path, there, world2 = [], flat.copy(), world.copy()
        for f in range(20):
            a, k = 0.02 * f, 1 + 0.01 * f
            roll = np.array([[math.cos(a), -math.sin(a)], [math.sin(a), math.cos(a)]])
            move = np.array([30.0 * f, -4 * f])
            path.append(np.c_[k * roll, move])  # from this picture to the first
            there[f, :, :2] = (flat[f, :, :2] - move) @ np.linalg.inv(k * roll).T
            there[f, :, 2] /= k
            world2[f, :, :2] = world[f, :, :2] @ roll
        got, turned = pm.unmoved(there, world2, np.array(path))
        self.assertLess(np.abs(got - flat).max(), 1e-6)
        self.assertLess(np.abs(turned - world).max(), 1e-9)


def hand(bends, thumb=0.0, sign=1, palm=None):
    """21 points of a hand (z up) whose fingers are bent by known angles, and its turn."""
    y = np.array([0, float(sign), 0])
    p = np.zeros((21, 3))
    for name, ids in hd.FINGERS:
        along, front, parts = hd.HAND[name]
        p[ids[0]] = (sign * along, -front, 0)
        way, m = hd.rest_way(name, sign), np.eye(3)
        for k in range(3):
            if name == "Thumb":
                m = m @ rt.axis_turn(hd.bend_axis(name, sign), thumb)
            else:
                m = m @ rt.axis_turn(y, bends[k])
            p[ids[k + 1]] = p[ids[k]] + parts[k] * (m @ way)
    return p @ (palm if palm is not None else np.eye(3)).T


def as_model(p):
    """Points with z up as the hand model gives them."""
    return np.stack([p[..., 0], -p[..., 2], p[..., 1]], -1)


@unittest.skipUnless(HAVE, "numpy is not installed")
class HandTest(unittest.TestCase):
    def test_bends_are_found_again_on_both_sides(self):
        want = (0.4, 0.9, 0.6)
        for sign in (1, -1):
            turn = rt.axis_turn(rt.unit(np.array([0.3, -0.5, 0.8])), 1.1)
            w = np.array([hand(want, 0.3, sign, turn)] * 4)
            w = hd.steady(as_model(w) * 0.09, np.ones(4, bool), 24, 0, pm.smooth, pm.fill)  # fmt: skip
            palm = hd.palm_turn(w, sign)
            self.assertLess(np.abs(palm[0] - turn).max(), 0.02)
            got = hd.finger_turns(w, palm, sign)[0].reshape(5, 3, 3)
            for finger in got[1:]:
                for k in range(3):
                    self.assertAlmostEqual(finger[k] @ [0, sign, 0], want[k], delta=0.03)  # fmt: skip
            for k in range(3):
                self.assertAlmostEqual(np.linalg.norm(got[0, k]), 0.3, delta=0.03)

    def test_how_much_a_hand_is_used_is_quick_to_tell(self):
        dice = np.random.default_rng(2)
        on = np.repeat(dice.random(40) < 0.6, 12)
        off = np.flatnonzero(~on)
        far = np.abs(np.arange(len(on))[:, None] - off[None]).min(1)
        x = np.clip(far / 6, 0, 1)
        self.assertTrue(np.allclose(hd.share(on, 20, gap=0), x * x * (3 - 2 * x)))
        self.assertTrue((hd.share(np.ones(9, bool), 24) == 1).all())
        long = np.ones(200000, bool)  # n x n of these would be 40 billion
        long[1000:2000] = False
        self.assertEqual(hd.share(long, 60)[1500], 0)

    def test_the_forearm_is_let_go_with_the_hand(self):
        """A palm rolled past half a round, then gone: nothing of it stays."""
        flat, world = seen(np.array([person(1.0)] * 96))
        p = pm.true_lengths(flat, pm.up_right(world), 24)
        bones = pm.skeleton(p)
        turns = pm.solve(p, bones)
        names = [b["name"] for b in bones]
        fore = turns[:, names.index("LeftForeArm")]
        points = np.zeros((96, 2, 21, 3))
        for f in range(96):
            roll = rt.axis_turn(np.array([1.0, 0, 0]), math.radians(100 + 4 * min(f, 45)))  # fmt: skip
            points[f, 0] = as_model(hand((0.2, 0.2, 0.2), palm=fore[f] @ roll)) * 0.09
        there = np.zeros((96, 2), bool)
        there[5:45, 0] = there[70:85, 0] = True
        _more, out, use = hd.add_hands(bones, turns, (None, points, there), 24, 0.2, pm.smooth, pm.fill)  # fmt: skip
        i = names.index("LeftForeArm")
        rolled = [abs(hd.roll(turns[f, i], out[f, i], 1)) for f in range(96)]
        self.assertAlmostEqual(max(rolled[15:35]), math.pi / 4, delta=0.02)
        self.assertEqual(use[52:66, 0].max(), 0)
        self.assertLess(max(rolled[52:66]), 1e-6)
        self.assertLess(max(rolled[90:]), 1e-6)
        self.assertLess(np.abs(np.diff(rolled)).max(), 0.25)

    def test_no_hands_for_who_is_not_in_sight(self):
        flat = np.zeros((4, 33, 4))
        flat[..., 3] = 1
        flat[:, 11:13, 1], flat[:, 23:25, 1] = 100, 200
        got = (np.arange(42.0).reshape(21, 2), np.ones((21, 3)), 1.0, 0.0)
        here = [np.array([True, False, False, True])]
        with mock.patch.multiple(hd, look_for=lambda *_a: got, hand_points=lambda *_a: got, fits=lambda *_a: True,
                                 drop_twice=lambda *_a: None):  # fmt: skip
            out = hd.follow_hands(range(4), [flat], None, None, here)
        self.assertEqual(out[0][2][:, 0].tolist(), here[0].tolist())

    def test_a_hand_that_comes_and_goes_does_not_jump(self):
        flat, world = seen(np.array([person(1.0)] * 72))
        p = pm.true_lengths(flat, pm.up_right(world), 24)
        bones = pm.skeleton(p)
        turns = pm.solve(p, bones)
        points = np.zeros((72, 2, 21, 3))
        points[:, 0] = as_model(hand((1.2, 1.4, 1.0), 0.5)) * 0.09
        there = np.zeros((72, 2), bool)
        there[20:50, 0] = True
        there[30:33, 0] = False  # lost for a moment
        points[~there] = 0
        more, out, use = hd.add_hands(bones, turns, (None, points, there), 24, 0.2, pm.smooth, pm.fill)  # fmt: skip
        names = [b["name"] for b in more]
        self.assertEqual(len(more), len(bones) + 30)
        self.assertIn("RightHandPinky3", names)
        self.assertEqual(use[31, 0], 1)
        self.assertEqual(use[:, 1].max(), 0)

        def bend(name, f):
            i = names.index(name)
            return np.linalg.norm(hd.turn_vector(out[f, more[i]["parent"]].T @ out[f, i]))  # fmt: skip

        i = [bend("LeftHandIndex2", f) for f in range(72)]
        self.assertAlmostEqual(i[35], 1.4, delta=0.05)
        rest = np.linalg.norm(hd.loose(1)[4])
        self.assertAlmostEqual(i[0], rest, delta=1e-6)
        self.assertAlmostEqual(i[-1], rest, delta=1e-6)
        self.assertLess(np.abs(np.diff(i)).max(), 0.35)  # 1.1 in all, spread
        self.assertAlmostEqual(bend("RightHandIndex2", 35), rest, delta=1e-6)
        hips = names.index("Hips")
        self.assertTrue(np.array_equal(out[:, hips], turns[:, hips]))


@unittest.skipUnless(HAVE, "numpy is not installed")
class PartsTest(unittest.TestCase):
    def setUp(self):
        points = np.array([person(0.4 + 0.02 * f, 0.03 * f, 0.3, at=(0.02 * f, 0, 0)) for f in range(30)])  # fmt: skip
        flat, world = seen(points)
        p = pm.true_lengths(flat, pm.up_right(world), 24)
        self.bones = pm.skeleton(p)
        self.turns = pm.solve(p, self.bones)
        self.at = pm.travel(flat, p, 24, True)
        self.names = [b["name"] for b in self.bones]

    def own(self, turns, name):
        i = self.names.index(name)
        p = self.bones[i]["parent"]
        return turns[:, i] if p is None else turns[:, p].transpose(0, 2, 1) @ turns[:, i]  # fmt: skip

    def from_rest(self, turns, name):
        rest = pm.at_rest(self.bones, self.turns)[self.names.index(name)]
        return np.array([np.linalg.norm(hd.turn_vector(rest.T @ m)) for m in self.own(turns, name)])  # fmt: skip

    def test_nothing_asked_changes_nothing(self):
        for keep, gain in ((None, {}), (None, {"arms": 1.0}), (set(pm.GROUPS), {})):
            turns, at = pm.tune(self.bones, self.turns, self.at, keep, gain)
            self.assertIs(turns, self.turns)
            self.assertIs(at, self.at)

    def test_gain_scales_the_turn_from_rest(self):
        gain = {"arms": 1.5, "rightarm": 1.0, "head": 0.0}
        turns, at = pm.tune(self.bones, self.turns, self.at, None, gain)
        was, now = (self.from_rest(t, "LeftArm") for t in (self.turns, turns))
        self.assertLess(np.abs(now - 1.5 * was).max(), 1e-6)
        for name in ("RightArm", "RightUpLeg", "Chest"):
            self.assertLess(np.abs(self.own(turns, name) - self.own(self.turns, name)).max(), 1e-9)  # fmt: skip
        self.assertLess(self.from_rest(turns, "Head").max(), 1e-6)
        self.assertLess(np.abs(at - self.at).max(), 1e-6)  # the feet as they were
        big, _at = pm.tune(self.bones, self.turns, self.at, None, {"legs": 3.0})
        self.assertLess(self.from_rest(big, "RightLeg").max(), math.radians(151))

    def test_parts_keeps_only_those(self):
        turns, at = pm.tune(self.bones, self.turns, self.at, {"arms"}, {})
        self.assertLess(np.abs(self.own(turns, "LeftArm") - self.own(self.turns, "LeftArm")).max(), 1e-9)  # fmt: skip
        for name in ("Hips", "RightUpLeg", "Head"):
            self.assertLess(self.from_rest(turns, name).max(), 1e-6)
        self.assertLess(np.ptp(at[:, :2], 0).max(), 1e-9)  # no legs, no way
        _turns, at = pm.tune(self.bones, self.turns, self.at, {"arms", "travel"}, {})
        self.assertAlmostEqual(np.ptp(at[:, 0]), np.ptp(self.at[:, 0]), delta=1e-6)
        _turns, half = pm.tune(self.bones, self.turns, self.at, None, {"travel": 0.5})
        self.assertAlmostEqual(np.ptp(half[:, 0]), np.ptp(self.at[:, 0]) / 2, delta=1e-6)  # fmt: skip

    def test_a_spin_goes_on_through_a_whole_round(self):
        y, z = np.eye(3)[1:]
        for steps in (24, 23):  # right on the round, and just past it
            angles = np.arange(3 * steps) * 2 * math.pi / steps
            for much in (0.5, 1.3):
                got = pm.scaled([rt.axis_turn(z, a) for a in angles], much, 99)
                want = [rt.axis_turn(z, a * much) for a in angles]
                self.assertLess(np.abs(got - want).max(), 1e-6)
        wobble = [rt.axis_turn(y, 0.08 * math.sin(3 * a)) @ rt.axis_turn(z, a) for a in angles]  # fmt: skip
        for much in (0.5, 1.5):
            turns = np.array(wobble)[:, None] @ self.turns[:1]
            at = np.tile(self.at[:1], (len(turns), 1))
            out, _at = pm.tune(self.bones, turns, at, None, {"hips": much})
            step = [np.linalg.norm(hd.turn_vector(a.T @ b)) for a, b in itertools.pairwise(out[:, 0])]  # fmt: skip
            self.assertAlmostEqual(np.mean(step), much * angles[1], delta=0.03)
            self.assertLess(max(step), much * angles[1] + 0.15)  # it never snaps back

    def test_a_joint_made_livelier_ends_a_whole_turn_where_it_was(self):
        axis = np.array([0.6, 0, 0.8])
        for rounds in (1, 2, -1):
            angles = np.radians(np.arange(0, 360 * abs(rounds) + 1, 5)) * np.sign(
                rounds
            )
            turns = [rt.axis_turn(axis, a) for a in angles]
            got = pm.scaled(turns, 1.5, math.radians(175))
            np.testing.assert_allclose(got[-1], np.eye(3), atol=1e-6)
            np.testing.assert_allclose(got[6], rt.axis_turn(axis, angles[6] * 1.5), atol=1e-6)  # fmt: skip
            for a, b in itertools.pairwise(got):
                step = np.linalg.norm(pm.hd.turn_vector(a.T @ b))
                self.assertLess(step, math.radians(5 * 1.5) + 1e-6)

    def test_an_axis_that_changes_near_a_whole_round(self):
        x, _y, z = np.eye(3)
        step = math.radians(2.5)
        way = [rt.axis_turn(z, a) for a in np.arange(0, 2 * math.pi - 0.1, step)]
        way += [rt.axis_turn(x, a) @ way[-1] for a in np.arange(step, 4, step)]
        dice, walk = np.random.default_rng(5), [np.eye(3)]
        axis = z
        for _ in range(4000):  # and any way at all
            axis = rt.unit(axis + 0.2 * dice.normal(size=3))
            walk.append(rt.axis_turn(axis, step) @ walk[-1])
        for turns in (way, walk):
            for much in (0.5, 1.4):
                got = pm.scaled(turns, much, math.radians(175))
                far = [np.linalg.norm(hd.turn_vector(a.T @ b)) for a, b in itertools.pairwise(got)]  # fmt: skip
                self.assertLess(max(far), 1.6 * step)  # no more than it is asked for

    def test_raw_is_taken_before_the_tuned_one_of_its_own_kind(self):
        def left(*names):
            return [f.name for f in pm.as_found([pathlib.Path(n) for n in names])]

        self.assertEqual(left("clip.bvh", "clip_raw_face.csv"), ["clip.bvh", "clip_raw_face.csv"])  # fmt: skip
        self.assertEqual(left("clip_face.csv", "clip_raw.bvh"), ["clip_face.csv", "clip_raw.bvh"])  # fmt: skip
        self.assertEqual(left("take.bvh", "take_raw.BVH"), ["take_raw.BVH"])
        self.assertEqual(left("take.BVH", "take_raw.bvh"), ["take_raw.bvh"])
        self.assertEqual(left("a_face.CSV", "a_raw_face.csv"), ["a_raw_face.csv"])
        self.assertEqual(
            left("clip.bvh", "clip_face.csv", "clip_raw.bvh", "clip_raw_face.csv"),
            ["clip_raw.bvh", "clip_raw_face.csv"],
        )

    def test_two_files_that_would_write_one_name(self):
        o = {"people": 1, "face": False, "hands": False, "parts": {"arms"}, "gain": {}}

        def check(*names, **more):
            pm.check_names([pathlib.Path(n) for n in names], {**o, **more})

        with self.assertRaises(SystemExit) as e:
            check("take.mp4", "take_raw.mp4")
        self.assertIn("take_raw.bvh", str(e.exception))
        check("take.mp4", "take_raw.mp4", parts=None)  # nothing raw is written then
        check("take.mp4", "take_p1.mp4", people=2)
        two = ("take.mp4", "take_raw.mp4")
        check(*two, parts=None, gain={"arms": 1.0})  # nothing changes, so nothing raw
        check(*two, parts=None, gain={"face": 0.5})  # without FACE
        check(*two, parts=None, gain={"fingers": 0.5})  # without HANDS
        check(*two, parts=set(pm.GROUPS) | {"face"}, face=True, hands=True)
        for more in ({"gain": {"travel": 0.5}}, {"gain": {"face": 0.5}, "face": True}, {"gain": {"fingers": 0.5}, "hands": True}):  # fmt: skip
            with self.assertRaises(SystemExit):
                check(*two, **{"parts": None, **more})
        with tempfile.TemporaryDirectory() as d:  # and before any work
            src, out = pathlib.Path(d, "in"), pathlib.Path(d, "out")
            src.mkdir()
            for n in ("take.mp4", "take_raw.mp4"):
                (src / n).write_bytes(b"")
            with mock.patch.dict("os.environ", {"PARTS": "arms"}), mock.patch.object(pm, "one") as one, self.assertRaises(SystemExit):  # fmt: skip
                pm.mocap(src, out)
            one.assert_not_called()
            self.assertFalse(out.exists())

    def test_what_is_written_wrong_is_named(self):
        self.assertEqual(pm.read_parts(" Arms, head "), {"arms", "head"})
        self.assertIsNone(pm.read_parts(""))
        self.assertEqual(pm.read_gain("arms=1.2,head=0.5"), {"arms": 1.2, "head": 0.5})
        for f, raw in ((pm.read_parts, "wings"), (pm.read_gain, "arms"), (pm.read_gain, "arms=9"), (pm.read_gain, "wing=1")):  # fmt: skip
            with self.assertRaises(SystemExit):
                f(raw)

    def test_a_file_of_ours_is_known_and_tuned_again(self):
        with tempfile.TemporaryDirectory() as d:
            path = pathlib.Path(d) / "a_raw.bvh"
            path.write_text(rt.write_bvh(self.bones, self.turns, self.at, 24))
            got = pm.read_own(path)
            order = [self.names.index(b["name"]) for b in got["bones"]]
            self.assertLess(np.abs(got["turns"] - self.turns[:, order]).max(), 1e-5)
            o = {"people": 1, "face": False, "hands": False, "parts": None, "gain": {"arms": 1.0}}  # fmt: skip
            self.assertEqual(pm.raw_files(path, o), set())
            o["gain"] = {"arms": 1.2}
            self.assertEqual(pm.raw_files(path, o), {"a_raw.bvh"})
            path.write_text(path.read_text().replace("LeftForeArm", "elbow"))
            self.assertIsNone(pm.read_own(path))


@unittest.skipUnless(HAVE, "numpy is not installed")
class FaceTest(unittest.TestCase):
    def test_a_face_is_one_persons(self):
        """Frame 0: both crops took the face of the second one; 1: each its own; 2: the first is
        not in sight."""
        body_ = np.array([seen(np.array([person(at=(x, 0, 0))] * 3))[0] for x in (0, 0.15)])  # fmt: skip
        shape = np.random.default_rng(3).uniform(-1, 1, (478, 2))
        faces = []
        for who in (0, 1):
            where = np.zeros((3, 3))
            points = np.zeros((3, 478, 2))
            for f in range(3):
                middle, side = fc.head_square(body_[who][f])
                where[f] = (*(middle - side / 2), side)
                own = body_[1 if f != 1 else who][f, 0, :2]
                points[f] = (own + 25 * shape - where[f, :2]) / side
            faces.append((np.zeros((3, 51)), np.ones(3, bool), where, points))
        fc.one_each(faces, body_, [np.array([True, True, False]), np.ones(3, bool)])
        self.assertEqual(faces[0][1].tolist(), [False, True, False])
        self.assertEqual(faces[1][1].tolist(), [True, True, True])

    def test_the_file_others_read(self):
        names = [*fc.NAMES]
        self.assertEqual(len(set(names)), 52)
        for x in ("browInnerUp", "jawOpen", "eyeBlinkLeft", "mouthSmileLeft", "tongueOut"):  # fmt: skip
            self.assertIn(x, names)
        n = 20
        raw = np.full((n, 51), 0.5)
        found = np.ones(n, bool)
        found[8:12] = False
        raw[~found] = 0
        v = fc.rows(raw, found, 10, 0.2, pm.smooth, pm.fill)
        self.assertEqual(v.shape, (n, 52))
        k = names.index("jawOpen")
        self.assertLess(np.abs(v[:, k] - 0.5).max(), 1e-6)  # filled from the neighbours
        with tempfile.TemporaryDirectory() as d:
            path = pathlib.Path(d) / "a_face.csv"
            fc.write_csv(path, v, 10)
            lines = path.read_text().splitlines()
            self.assertEqual(lines[0].split(","), ["time", *names])
            self.assertEqual(len(lines), n + 1)
            self.assertAlmostEqual(float(lines[4].split(",")[0]), 0.3, places=3)
            got, times = fc.read_csv(path)
        self.assertLess(np.abs(got - v).max(), 1e-3)
        self.assertAlmostEqual(times[-1], 1.9, places=3)


if __name__ == "__main__":
    unittest.main()
