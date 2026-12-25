"""Tests for prod_retarget.py: python3 -m unittest prod_retarget_test

A made-up skeleton moves another one with other names, sizes and another way to look."""

import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).parent))
try:
    import numpy as np
    import prod_retarget as rt

    HAVE = True
except ImportError:
    HAVE = False

# name, parent, head, tail: a body that looks along -y, its left at +x, in a T
BODY = [
    ("Hips", None, (0, 0, 1), (0, 0, 1.1)),
    ("Spine", 0, (0, 0, 1.1), (0, 0, 1.3)),
    ("Chest", 1, (0, 0, 1.3), (0, 0, 1.5)),
    ("Neck", 2, (0, 0, 1.5), (0, 0, 1.6)),
    ("Head", 3, (0, 0, 1.6), (0, 0, 1.8)),
    ("LeftArm", 2, (0.2, 0, 1.45), (0.5, 0, 1.45)),
    ("LeftForeArm", 5, (0.5, 0, 1.45), (0.75, 0, 1.45)),
    ("LeftHand", 6, (0.75, 0, 1.45), (0.9, 0, 1.45)),
    ("RightArm", 2, (-0.2, 0, 1.45), (-0.5, 0, 1.45)),
    ("RightForeArm", 8, (-0.5, 0, 1.45), (-0.75, 0, 1.45)),
    ("RightHand", 9, (-0.75, 0, 1.45), (-0.9, 0, 1.45)),
    ("LeftUpLeg", 0, (0.1, 0, 1), (0.1, 0, 0.55)),
    ("LeftLeg", 11, (0.1, 0, 0.55), (0.1, 0, 0.1)),
    ("LeftFoot", 12, (0.1, 0, 0.1), (0.1, -0.2, 0)),
    ("RightUpLeg", 0, (-0.1, 0, 1), (-0.1, 0, 0.55)),
    ("RightLeg", 14, (-0.1, 0, 0.55), (-0.1, 0, 0.1)),
    ("RightFoot", 15, (-0.1, 0, 0.1), (-0.1, -0.2, 0)),
]


def body(names=None, turn=None, size=1.0, drop=0.0):
    """BODY with other names, turned, larger, its arms hanging by `drop` radians."""
    out = []
    for i, (n, p, h, t) in enumerate(BODY):
        h, t = np.array(h, float), np.array(t, float)
        if "Arm" in n or "Hand" in n:
            s = 1 if "Left" in n else -1
            m, c = (
                rt.axis_turn(np.array([0, 1.0, 0]), s * drop),
                np.array([s * 0.2, 0, 1.45]),
            )
            h, t = m @ (h - c) + c, m @ (t - c) + c
        m = (turn if turn is not None else np.eye(3)) * size
        out.append(
            {
                "name": names(i, n) if names else n,
                "parent": p,
                "head": m @ h,
                "tail": m @ t,
            }
        )
    return out


@unittest.skipUnless(HAVE, "numpy is not installed")
class RetargetTest(unittest.TestCase):
    def setUp(self):
        self.x, self.y, self.z = np.eye(3)
        turns = np.tile(np.eye(3), (3, len(BODY), 1, 1))
        # the left arm goes up at the front, the knee bends, on the last frame the whole body turns
        arm = rt.align(self.x, -self.y)
        for i in (5, 6, 7):
            turns[1:, i] = arm
        for i in (12, 13):
            turns[1:, i] = rt.axis_turn(self.x, 0.8)
        turns[2] = rt.axis_turn(self.z, 0.5) @ turns[2]
        self.turns = turns
        self.root = np.array([[5, 5, 1.0], [5, 5, 0.9], [5, 4.0, 0.9]])
        self.source = rt.read_bvh(rt.write_bvh(body(), turns, self.root, 30))

    def test_a_bvh_reads_back(self):
        s = self.source
        self.assertEqual([b["name"] for b in s["bones"]], [b[0] for b in BODY])
        self.assertAlmostEqual(s["fps"], 30, places=3)
        self.assertLess(np.abs(s["turns"] - self.turns).max(), 1e-5)
        self.assertLess(np.abs(s["at"][:, 0] / 100 - self.root).max(), 1e-4)

    def test_what_is_not_a_bvh_is_named(self):
        for text in (
            "",
            "HIERARCHY\nMOTION\n",
            "HIERARCHY\nROOT a\n{\nOFFSET 0 0 0\nCHANNELS 1 Xrotation\n}\nMOTION\nFrames: 1\n",
        ):
            with self.assertRaises(ValueError):
                rt.read_bvh(text)

    def where(self, target, out, role):
        got, _front = rt.roles(target)
        i = got[role]
        return rt.unit(out[:, i] @ (target[i]["tail"] - target[i]["head"]))

    def check(self, target, front, up=1.0):
        out, move, _names = rt.retarget(self.source, target, [0, 1 / 30, 2 / 30])
        fore = self.where(target, out, "l_forearm")
        self.assertGreater(fore[1] @ front, 0.999)  # it points where the body looks
        side = np.cross(front, -self.z)
        self.assertGreater(
            fore[0] @ side, 0.999
        )  # a T on the first frame, however it hung
        shin = self.where(target, out, "l_shin")
        self.assertGreater(shin[1] @ -front, 0.6)  # the foot goes back
        self.assertGreater(self.where(target, out, "r_shin")[1] @ -self.z, 0.999)
        self.assertAlmostEqual(move[1][2], -0.1 * up, places=3)
        self.assertGreater((move[2] - move[1]) @ front, 0.9 * up)
        turned = rt.axis_turn(self.z, 0.5) @ front
        self.assertGreater(self.where(target, out, "l_forearm")[2] @ turned, 0.999)

    def test_the_same_body(self):
        self.check(body(), -self.y)

    def test_arms_that_hang_another_way_to_look_and_another_size(self):
        self.check(
            body(turn=rt.axis_turn(self.z, 2.0), size=3, drop=1.0),
            rt.axis_turn(self.z, 2.0) @ -self.y,
            3,
        )

    def test_bones_without_names(self):
        self.check(body(names=lambda i, n: f"bone_{i}", drop=0.8), -self.y)

    def test_names_others_use(self):
        styles = {
            "mixamorig:LeftUpLeg": "l_thigh", "mixamorig:LeftLeg": "l_shin", "mixamorig:RightForeArm": "r_forearm",
            "J_Bip_L_UpperLeg": "l_thigh", "J_Bip_R_LowerArm": "r_forearm", "thigh_l": "l_thigh", "calf_r": "r_shin",
            "upperarm_l": "l_upperarm", "lowerarm_l": "l_forearm", "thigh.L": "l_thigh", "shin.R": "r_shin",
            "upper_arm.L": "l_upperarm", "LeftShoulder": "l_clavicle", "clavicle_r": "r_clavicle", "hand_l": "l_hand",
            "RightToeBase": "r_toe", "LeftKnee": "l_shin", "LeftElbow": "l_forearm", "LeftWrist": "l_hand",
            "Pelvis": "hips", "mixamorig:Hips": "hips", "Head": "head"}  # fmt: skip
        for name, role in styles.items():
            bones = [
                {"name": name, "parent": None, "head": np.zeros(3), "tail": np.ones(3)}
            ]
            if name.endswith("LeftLeg"):
                bones.append({**bones[0], "name": "mixamorig:LeftUpLeg"})
            self.assertEqual(rt.by_name(bones).get(role), 0, name)
        self.assertEqual(
            rt.by_name(
                [
                    {
                        "name": "LeftHandThumb1",
                        "parent": None,
                        "head": np.zeros(3),
                        "tail": np.ones(3),
                    }
                ]
            ),
            {},
        )

    def test_a_skeleton_drawn_with_its_hips_at_0(self):
        low = [
            {**b, "head": b["head"] - self.z, "tail": b["tail"] - self.z}
            for b in body()
        ]
        times = [0, 1 / 30]
        source = rt.read_bvh(rt.write_bvh(low, self.turns, self.root, 30))
        _out, move, _names = rt.retarget(source, body(), times)
        self.assertAlmostEqual(move[0][2], 0, places=3)
        self.assertAlmostEqual(move[1][2], -0.1, places=3)
        still = rt.read_bvh(rt.write_bvh(low, self.turns, self.root * 0, 30))
        _out, move, _names = rt.retarget(still, body(), times)  # no height in it at all
        self.assertAlmostEqual(move[1][2], 0, places=3)
        up = self.root * [
            [1, 1, 0.4],
            [1, 1, 1 / 0.9],
            [1, 1, 1 / 0.9],
        ]  # from a crouch
        crouch = rt.read_bvh(rt.write_bvh(low, self.turns, up, 30))
        _out, move, _names = rt.retarget(crouch, body(), times)
        self.assertAlmostEqual(move[0][2], -0.6, places=3)
        self.assertAlmostEqual(move[1][2], 0, places=3)
        aside = rt.read_bvh(
            rt.write_bvh(
                low,
                self.turns,
                self.root * [1, 1, 0] + [[0] * 3, [1, 0, 0], [2, 0, 0.05]],
                30,
            )
        )
        _out, move, _names = rt.retarget(aside, body(), times)
        self.assertAlmostEqual(move[1][2], 0, places=3)
        self.assertAlmostEqual(move[1][0], 1, places=3)

    def test_a_skeleton_drawn_standing_keeps_its_height_when_it_jumps(self):
        low = [
            {**b, "head": b["head"] - 0.2 * self.z, "tail": b["tail"] - 0.2 * self.z}
            for b in body()
        ]
        root = np.array([[0, 0, 0.8], [0, 0, 1.2], [0, 0, 1.4]])
        source = rt.read_bvh(rt.write_bvh(low, self.turns, root, 30))
        _out, move, _names = rt.retarget(source, body(), [0, 1 / 30])
        self.assertAlmostEqual(move[0][2], 0, places=3)
        self.assertAlmostEqual(move[1][2], 0.4, places=3)
        root = np.array([[0, 0, 1.0], [0, 0, 0.9], [0, 0, 1.0]])  # over the floor
        source = rt.read_bvh(rt.write_bvh(low, self.turns, root, 30))
        _out, move, _names = rt.retarget(source, body(), [0, 1 / 30])
        self.assertAlmostEqual(move[0][2], 0, places=3)
        self.assertAlmostEqual(move[1][2], -0.1, places=3)

    def test_a_skeleton_without_legs(self):
        with self.assertRaises(ValueError):
            rt.roles(body()[:5])

    def with_fingers(self, style, bones=None):
        """body() with two fingers and a thumb a hand; the names as `style` makes them."""
        out = bones or body()
        for side, sign, hand in (("Left", 1, 7), ("Right", -1, 10)):
            for name, y in (("Index", -0.03), ("Pinky", 0.03), ("Thumb", -0.05)):
                up, x = hand, 0.02 if name == "Thumb" else 0.1
                for k in range(3):
                    h = np.array([sign * (0.75 + x + 0.03 * k), y, 1.45])
                    out.append({"name": style(side, name, k + 1), "parent": up, "head": h,
                                "tail": h + [sign * 0.03, 0, 0]})  # fmt: skip
                    up = len(out) - 1
        return out

    def test_fingers_go_by_their_names(self):
        styles = [
            lambda s, n, k: f"mixamorig:{s}Hand{n}{k}",
            lambda s, n, k: f"{n.lower()}_0{k}_{s[0].lower()}",
            lambda s, n, k: f"J_Bip_{s[0]}_{'Little' if n == 'Pinky' else n}{k}",
            lambda s, n, k: f"{'' if n == 'Thumb' else 'f_'}{n.lower()}.0{k}.{s[0]}",
            lambda s, n, k: s + ("Little" if n == "Pinky" else n) + ("Proximal", "Intermediate", "Distal")[k - 1],
        ]  # fmt: skip
        source_bones = self.with_fingers(lambda s, n, k: f"{s}Hand{n}{k}")
        turns = np.tile(np.eye(3), (1, len(source_bones), 1, 1))
        at = {b["name"]: i for i, b in enumerate(source_bones)}
        for k, bend in ((1, 0.5), (2, 1.2), (3, 1.5)):  # closes towards the floor
            turns[0, at[f"LeftHandIndex{k}"]] = rt.axis_turn(self.y, bend)
        source = rt.read_bvh(rt.write_bvh(source_bones, turns, self.root[:1], 30))
        for style in styles:
            # a hand held palm forward at rest, on a body that looks another way
            target = self.with_fingers(style)
            m = rt.axis_turn(self.x, -1.0)
            spin = rt.axis_turn(self.z, 2.0)
            for i, b in enumerate(target):
                for end in ("head", "tail"):
                    v = b[end]
                    if i == 7 or 17 <= i < 26:
                        c = np.array([0.75, 0, 1.45])
                        v = m @ (v - c) + c
                    b[end] = spin @ v
            got = rt.fingers(target)
            self.assertEqual(len(got), 18, target[17]["name"])
            out, _move, names = rt.retarget(source, target, [0])
            # who sets the keys knows the fingers by these names
            self.assertEqual({r: names.get(r) for r in got}, {r: target[i]["name"] for r, i in got.items()})  # fmt: skip
            for k, bend in ((1, 0.5), (2, 1.2), (3, 1.5)):
                i = got[f"l_index{k}"]
                way = rt.unit(out[0, i] @ (target[i]["tail"] - target[i]["head"]))
                want = spin @ rt.axis_turn(self.y, bend) @ self.x
                self.assertGreater(way @ want, 0.999, (target[i]["name"], k))
            i = got["r_index2"]  # the other hand stays flat
            way = rt.unit(out[0, i] @ (target[i]["tail"] - target[i]["head"]))
            self.assertGreater(way @ spin @ -self.x, 0.999)

    def test_fingers_follow_the_hand_when_the_motion_has_none(self):
        target = self.with_fingers(lambda s, n, k: f"{s}Hand{n}{k}")
        out, _move, names = rt.retarget(self.source, target, [1 / 30])
        self.assertFalse([r for r in names if r[-1].isdigit()])
        for i in range(17, 26):
            self.assertLess(np.abs(out[0, i] - out[0, 7]).max(), 1e-9)


if __name__ == "__main__":
    unittest.main()
