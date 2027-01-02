"""camera: pov of prod ai stickman, without Blender: python3 prod_stickman_pov_test.py"""

import importlib.util
import json
import pathlib
import sys
import tempfile
from itertools import pairwise

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import prod_stickman as st
import prod_stickman_check as checking
import prod_stickman_pov as pov

# without them (CI) the pictures of the words cannot be drawn
FONTS = all(importlib.util.find_spec(m) for m in ("PIL", "pythainlp"))
if not FONTS:
    pov.draw = lambda *_a: None


def story(shot, **more):
    base = {
        "style": "chibi",
        "look": "2.5d",
        "place": {"kind": "market", "time": "day"},
    }
    return st.read_story({**base, **more, "shots": {"s01": {"seconds": 3, **shot}}}, pathlib.Path(tempfile.gettempdir()))  # fmt: skip


def refused(shot, *words):
    try:
        story(shot)
    except SystemExit as e:
        for w in words:
            assert w in str(e), (w, str(e))
        return
    raise AssertionError(f"not refused: {shot}")


WORDS = {"title": "ใบจอง", "big": "เตียงคู่", "sub": "3 คืน", "lines": ["เช็กอิน 10 ธ.ค."]}


def test_reading():
    s = story({"camera": "pov", "friend": "wave", "pov": {"hands": "wai"}})["shots"]["s01"]  # fmt: skip
    assert s["pov"]["hands"][0]["do"] == "wai" and s["camera"] == "pov"
    # pov: alone is enough
    assert story({"pov": {"hands": "point"}})["shots"]["s01"]["camera"] == "pov"
    # nothing in it: only eyes
    assert story({"camera": "pov"})["shots"]["s01"]["pov"]["hands"][0]["do"] == "none"
    rows = story({"pov": {"hands": [{"at": 0.5, "hold": "paper", "words": WORDS}, {"at": 1, "do": "give"}, {"at": 2.5, "do": "wai"}]}})["shots"]["s01"]["pov"]["hands"]  # fmt: skip
    assert [r["do"] for r in rows] == ["none", "hold", "give", "wai"]
    assert rows[2]["hold"] == "paper" and rows[2]["words"] == rows[1]["words"]


def test_a_strip_torn_out():
    def hand(**more):
        return {"pov": {"hands": [{"hold": "paper", "words": WORDS, **more}]}}

    torn = {"title": "1", "big": "3", "torn": True}
    row = story(hand(words=torn))["shots"]["s01"]["pov"]["hands"][0]
    assert row["words"]["torn"] and pov.draw(row["words"], "paper") is None
    assert "torn" not in story(hand())["shots"]["s01"]["pov"]["hands"][0]["words"]
    refused(hand(words={**torn, "torn": 2}), "torn")
    refused(hand(words=torn, hold="ticket"), "only paper")


def test_the_lens_in_a_door():
    yard = {"place": {"kind": "ruin_yard", "time": "night", "shoes": 2}}
    s = story({**yard, "pov": {"through": "peephole", "look": "down"}})["shots"]["s01"]
    assert pov.lens(s["pov"])["through"] == "peephole" and s["place"]["shoes"] == 2
    assert pov.lens(story({"camera": "pov"})["shots"]["s01"]["pov"]) is None
    assert pov.lens(None) is None
    assert st.filtered([s]) and st.filtered([{"split": [s]}])
    assert not st.filtered([story({"camera": "pov"})["shots"]["s01"]])
    refused({**yard, "pov": {"through": "window"}}, "through")
    refused({**yard, "pov": {"through": "peephole", "hands": "wai"}}, "no hands")


def test_feet_are_only_seen_by_who_has_them():
    yard = {"kind": "ruin_yard", "shoes": 1, "feet": "tight"}
    assert story({"pov": {"look": "feet"}, "place": yard})["shots"]["s01"]["place"]["feet"] == "tight"  # fmt: skip
    refused({"camera": "front", "place": yard}, "only with camera: pov")


def test_the_bus_stop():
    def place(**more):
        return story({"pov": {}, "place": {"kind": "bus_stop", "weather": "rain", **more}})["shots"]["s01"]["place"]  # fmt: skip

    assert place(view="bench", woman="gone")["woman"] == "gone"
    usual = place()
    assert (usual["view"], usual["bus"], usual["woman"]) == ("road", "none", "none")
    assert not {"hand", "lit", "says", "prints", "feet", "step", "sign"} & set(usual)
    full = place(bus="open", woman="steps", hand=1.3, lit=0, says=2, prints=True, feet=True, step=0.6)  # fmt: skip
    assert [full[k] for k in ("hand", "lit", "says", "step")] == [1.3, 0, 2, 0.6]
    assert place(bus="open", woman="steps", hand=True, lit=True)["hand"] is True
    assert place(bus=3.2, prints=True)["bus"] == 3.2
    sign = place(view="bench", sign={"title": "รถเมล์", "big": "22:00"})["sign"]
    assert sign["big"] == "22:00" and pov.draw(sign, "paper") is None
    for more, word in (
        ({"view": "up"}, "view"), ({"bus": "gone"}, "bus"), ({"bus": 0.2}, "bus"), ({"bus": True}, "bus"),
        ({"woman": "steps"}, "woman"), ({"woman": "steps", "bus": 3}, "woman"), ({"hand": True, "woman": "bench"}, "hand"),
        ({"says": 2}, "says"), ({"says": 2, "woman": "gone"}, "says"), ({"lit": True, "bus": "coming"}, "lit"), ({"prints": True}, "prints"), ({"prints": 2, "bus": "open"}, "prints"),
        ({"step": 1}, "step"), ({"says": True, "woman": "bench"}, "says"), ({"sign": {"big": "22:00", "wet": True}}, "sign"),
    ):  # fmt: skip
        refused({"pov": {}, "place": {"kind": "bus_stop", **more}}, word)
    refused({"place": {"kind": "street", "woman": "bench"}}, "bus_stop")
    long = {"title": "ต" * 40, "big": "ต" * 24, "sub": "ต" * 40, "lines": ["ต" * 40] * 5}  # fmt: skip
    if FONTS:
        refused({"pov": {}, "place": {"kind": "bus_stop", "sign": long}}, "too long")
    measure, pov.draw = (
        pov.draw,
        lambda *_a: "title",
    )  # also where the words cannot be measured
    try:
        refused({"pov": {}, "place": {"kind": "bus_stop", "sign": long}}, "sign.title")
    finally:
        pov.draw = measure


def test_rain_on_a_sheet():
    def hand(**more):
        return {"pov": {"hands": {"hold": "paper", "words": "ข้อ 3", **more}}}

    row = story(hand(words={"big": "ข้อ 3", "wet": True}))["shots"]["s01"]["pov"]["hands"][0]  # fmt: skip
    assert row["words"]["wet"] and pov.draw(row["words"], "paper") is None
    assert "wet" not in story(hand())["shots"]["s01"]["pov"]["hands"][0]["words"]
    refused(hand(words={"big": "ข้อ 3", "wet": 1.5}), "wet")
    refused(hand(words={"big": "ข้อ 3", "wet": 1}), "wet")
    held = story({"pov": {"hands": {"hold": "bolt"}}})["shots"]["s01"]["pov"]["hands"][0]  # fmt: skip
    assert held["hold"] == "bolt"


def test_refused():
    refused({"pov": {"hands": "clap"}}, "wai", "clap")
    seen = story({"camera": "pov", "pov": {"near": 2, "come": 1}})["shots"]["s01"][
        "pov"
    ]
    assert [round(pov.nearer(seen, x), 2) for x in (0, 0.5, 1, 1.5)] == [0, 1, 2, 2]
    assert "near" not in story({"pov": {}})["shots"]["s01"]["pov"]
    refused({"friend": "wave", "camera": "pov", "pov": {"near": 1}}, "near")
    refused({"pov": {"near": 5}}, "near")
    walk = story({"pov": {"near": [2, 4], "come": 2}})["shots"]["s01"]["pov"]
    assert [round(pov.nearer(walk, x), 2) for x in (0, 1, 2, 3)] == [2, 3, 4, 4]
    assert abs(pov.eyes(walk, 0, 3)[2] - pov.eyes(walk, 2, 3)[2]) < 0.06
    back = story({"pov": {"near": [2, 0], "come": 1}})["shots"]["s01"]["pov"]
    assert [round(pov.nearer(back, x), 2) for x in (0, 1)] == [2, 0]
    zero = story({"pov": {"near": [0, 2], "come": 1}})["shots"]["s01"]["pov"]
    assert abs(pov.eyes(zero, 0, 3)[2] - pov.eyes(zero, 1, 3)[2]) < 0.06
    refused({"pov": {"near": [2, 4]}}, "come")
    refused({"pov": {"near": [2, 9], "come": 1}}, "near")
    refused({"pov": {"hands": "hold"}}, "what is in the hand")
    refused({"pov": {"hands": {"hold": "paper"}}}, "what is written")
    refused({"pov": {"hands": {"hold": "cup", "words": "x"}}}, "only on")
    refused({"pov": {"hands": {"do": "point", "hold": "cup"}}}, "go with")
    refused({"pov": {"hands": [{"hold": "cup"}, {"do": "wai"}]}}, "later")
    refused({"pov": {"hands": [{"do": "give", "hold": "cup"}, {"at": 2, "do": "give"}]}}, "what is in the hand")  # fmt: skip
    refused({"pov": {"hands": {"hold": "phone", "words": "ก" * 30}}}, "at most")
    refused({"pov": {}, "do": "walk"}, "friend:")
    refused({"pov": {}, "camera": "close"}, "goes with camera: pov")
    refused({"pov": {}, "friend": "walk"}, "stands")
    refused({"pov": {}, "place": {"kind": "map"}}, "not for a map")
    refused({"pov": {"shelf": "cars"}}, "fruit")
    refused({"pov": {}, "crowd": 10}, "crowd")
    refused({"pov": {"come": 9}}, "come")

    refused({"pov": {"hands": []}}, "empty")
    refused({"pov": {"look": []}}, "empty")
    refused({"pov": {"hands": ["point", {"at": 1, "do": "give"}]}}, "what is in the hand")  # fmt: skip
    refused({"pov": {}, "talk": [{"who": "me", "text": "ไป", "do": "walk"}]}, "nobody sees me")  # fmt: skip

    refused({"pov": {}, "talk": [{"who": "me", "text": "Hi", "hand": 2}]}, "nobody sees me")  # fmt: skip
    refused({"pov": {}, "zoom": 1}, "nobody in front")
    refused({"split": [{"camera": "pov"}, {"do": "wave"}]}, "whole shot")
    refused({"pov": {"hands": {"do": "hold", "hold": False}}}, "hold")
    refused({"pov": {"hands": [{"do": "take", "hold": "money"}, {"at": 0.3, "do": "give"}]}}, "in the hand")  # fmt: skip
    refused({"pov": {"hands": [{"do": "take", "hold": "money"}, {"at": 0.3, "do": "give", "hold": "money"}]}}, "in the hand")  # fmt: skip
    story({"pov": {"hands": [{"at": 0.39, "do": "take", "hold": "money"}, {"at": 1.14, "do": "give"}]}})  # fmt: skip
    refused({"pov": {"look": [{"at": i / 20, "to": "left"} for i in range(50)]}}, "at most")  # fmt: skip


def test_thumb():
    """The thumb goes round the hand, it does not turn over at once."""
    todo = [{"do": d, "hold": "cup"} if d in pov.WITH else {"do": d} for d in pov.DOES]
    for other in todo:
        for a, b in ((other, {"do": "thumb"}), ({"do": "thumb"}, other)):
            rows = story({"pov": {"hands": [a, {**b, "at": 1}]}})["shots"]["s01"]["pov"]["hands"]  # fmt: skip
            old = None
            for i in range(25, 50):
                _place, way, shape = pov.pose(rows, i / 30)["right"]
                long = sum(x * x for x in way) ** 0.5
                new = pov.across([x / long for x in way], 1, shape[6])
                if old:
                    assert sum(x * y for x, y in zip(old, new)) > 0.6, (a, b, i)
                old = new


def test_hands():
    rows = story({"pov": {"hands": [{"hold": "money"}, {"at": 1, "do": "give"}, {"at": 2.8, "do": "wave"}]}})["shots"]["s01"]["pov"]["hands"]  # fmt: skip
    assert pov.pose(rows, 0.5)["thing"] == "money"
    assert pov.pose(rows, 1.4)["at"][0] > pov.pose(rows, 0.5)["at"][0] + 0.1
    assert pov.pose(rows, 1.9)["thing"] is None  # it is with the other one
    took = story({"pov": {"hands": {"do": "take", "hold": "bowl"}}})["shots"]["s01"]["pov"]["hands"]  # fmt: skip
    assert pov.pose(took, 0.3)["thing"] is None and pov.pose(took, 2)["thing"] == "bowl"
    # both hands: the left is the mirror image of the right
    p = pov.pose(took, 2)
    assert p["right"][0][1] == -p["left"][0][1] and p["right"][0][0] == p["left"][0][0]
    one = pov.pose(rows, 0.5)
    assert one["left"][0][2] < -0.6 < one["right"][0][2]


def test_no_jumps():
    """Between two pictures no hand and no thing jumps, whatever comes after what."""
    todo = [{"do": d, "hold": "cup"} if d in pov.WITH else {"do": d} for d in pov.DOES]
    for a in todo:
        for b in todo:
            rows = story({"pov": {"hands": [a, {**b, "at": 1.6}]}})["shots"]["s01"]["pov"]["hands"]  # fmt: skip
            old = pov.pose(rows, 0)
            for i in range(1, 90):
                new = pov.pose(rows, i / 30)
                for side in ("right", "left"):
                    way = max(abs(x - y) for x, y in zip(old[side][0], new[side][0]))
                    assert way < 0.16, (a, b, side, i, way)
                if old["thing"] and new["thing"]:
                    way = max(abs(x - y) for x, y in zip(old["at"], new["at"]))
                    assert way < 0.16, (a, b, "thing", i, way)
                old = new


def test_interrupted():
    """What begins before the last thing is done starts from where the hands and the eyes are."""
    s = story({"pov": {"hands": ["none", {"at": 1, "do": "wave"}, {"at": 1.1, "do": "point"}], "look": ["ahead", {"at": 1, "to": "left"}, {"at": 1.1, "to": "right"}]}})  # fmt: skip
    p = s["shots"]["s01"]["pov"]
    for a, b in pairwise(range(33, 60)):
        x, y = pov.pose(p["hands"], a / 30), pov.pose(p["hands"], b / 30)
        assert max(abs(i - j) for i, j in zip(x["right"][0], y["right"][0])) < 0.16
        assert abs(pov.eyes(p, a / 30, 3)[0] - pov.eyes(p, b / 30, 3)[0]) < 0.2
    # what is given goes out of the hand that held it
    rows = story({"pov": {"hands": [{"hold": "money", "side": "left"}, {"at": 1, "do": "give"}]}})["shots"]["s01"]["pov"]["hands"]  # fmt: skip
    assert rows[1]["side"] == "left"
    assert abs(pov.pose(rows, 0.99)["at"][1] - pov.pose(rows, 1.01)["at"][1]) < 0.01

    rows = story({"pov": {"hands": [{"hold": "box", "side": "left"}, {"at": 1, "do": "give"}, {"at": 1.2, "hold": "box"}]}})["shots"]["s01"]["pov"]["hands"]  # fmt: skip
    assert rows[1]["side"] == "left"
    rows = story({"pov": {"hands": [{"hold": "money"}, {"at": 1, "do": "give"}, {"at": 1.2, "hold": "money"}]}})["shots"]["s01"]["pov"]["hands"]  # fmt: skip
    a, b = pov.pose(rows, 1.19), pov.pose(rows, 1.21)
    assert max(abs(i - j) for i, j in zip(a["at"], b["at"])) < 0.05

    # another ticket comes from below, it does not take the place of the first one
    rows = story({"pov": {"hands": [{"do": "give", "hold": "ticket", "words": "A"}, {"at": 0.5, "hold": "ticket", "words": "B"}]}})["shots"]["s01"]["pov"]["hands"]  # fmt: skip
    assert pov.pose(rows, 0.5)["at"][2] < pov.pose(rows, 0.49)["at"][2] - 0.5

    rows = story({"pov": {"hands": [{"hold": "ticket", "words": "A"}, {"at": 1, "hold": "ticket", "words": "B", "side": "left"}]}})["shots"]["s01"]["pov"]["hands"]  # fmt: skip
    assert pov.pose(rows, 1)["at"][2] < pov.pose(rows, 0.99)["at"][2] - 0.5
    # what changes on the screen of a phone changes in the hand
    rows = story({"pov": {"hands": [{"hold": "phone", "words": "Pay"}, {"at": 1, "words": "Paid", "do": "hold"}]}})["shots"]["s01"]["pov"]["hands"]  # fmt: skip
    assert abs(pov.pose(rows, 0.99)["at"][2] - pov.pose(rows, 1.01)["at"][2]) < 0.01
    # taken and given on at once
    rows = story({"pov": {"hands": [{"at": 0.39, "do": "take", "hold": "money"}, {"at": 1.14, "do": "give"}]}})["shots"]["s01"]["pov"]["hands"]  # fmt: skip
    assert pov.pose(rows, 1.15)["at"][2] > -0.4


def test_eyes():
    s = story({"pov": {"come": 1.5, "look": [{"to": "ahead"}, {"at": 2, "to": "down"}]}})  # fmt: skip
    p = s["shots"]["s01"]["pov"]
    far = [pov.eyes(p, i / 30, 3)[2] for i in range(90)]
    assert far[0] == pov.FAR and abs(far[-1] - pov.NEAR) < 1e-6
    assert all(a >= b - 1e-9 for a, b in pairwise(far))
    assert pov.eyes(p, 1.9, 3)[1] > -0.1 and pov.eyes(p, 2.9, 3)[1] < -0.6
    assert pov.eyes(p, 2.9, 3, 2)[2] > pov.eyes(p, 2.9, 3)[2]


def test_picture():
    spec = story({"friend": {"do": "take"}, "pov": {"hands": {"do": "give", "hold": "money"}, "counter": True, "shelf": "fruit"}}, character={"tag": "ต้น"}, friend={"tag": "ป้า"})  # fmt: skip
    p = st.picture_of(spec, "s01")
    assert p["shot"]["pov"]["shelf"]["goods"] == ["fruit"] and "friend" in p["shot"]
    assert list(p["shot"]["tags"]) == ["friend"]  # who looks has no name in the picture
    json.dumps(p)
    # another shot keeps the key it had
    assert "pov" not in st.picture_of(story({"do": "wave"}), "s01")["shot"]
    assert [c[1] for c in pov.cues(p["shot"]["pov"], 3)] == ["whoosh", "cash"]
    seen = [who for _n, _half, there, _place in checking.scenes(spec) for who in there]
    assert seen == ["friend"]


def test_talk():
    spec = story({"pov": {}, "zoom": 1, "seconds": 4, "talk": [{"who": "me", "text": "เท่าไหร่ครับ"}, {"who": "friend", "text": "ห้าสิบบาทจ้ะ"}]})  # fmt: skip
    p = st.picture_of(spec, "s01")
    assert p["shot"]["zoom_on"] == "friend"
    assert len(spec["shots"]["s01"]["say"]) == 2
    spec = story({"pov": {}, "zoom": 1, "third": "wave"})
    assert st.picture_of(spec, "s01")["shot"]["zoom_on"] in spec["shots"]["s01"] and st.picture_of(spec, "s01")["shot"]["zoom_on"] != "me"  # fmt: skip


def test_into():
    """What is written on a thing is translated with the rest."""
    import prod_stickman_into as into

    data = {"shots": {"s01": {"pov": {"hands": [{"hold": "paper", "words": WORDS}, {"at": 1, "hold": "phone", "words": "สวัสดี"}]}}}}  # fmt: skip
    assert into.words(data) == ["ใบจอง", "เตียงคู่", "3 คืน", "เช็กอิน 10 ธ.ค.", "สวัสดี"]
    done = into.translated(data, {"เตียงคู่": "Double bed", "สวัสดี": "Hello"}, "en", False)
    hands = done["shots"]["s01"]["pov"]["hands"]
    assert hands[0]["words"]["big"] == "Double bed" and hands[0]["hold"] == "paper"
    assert hands[1]["words"] == "Hello"


def test_words():
    if not FONTS:
        return
    from PIL import Image

    with tempfile.TemporaryDirectory() as tmp:
        for kind, (_w, _h, size) in pov.PRINTED.items():
            f = pathlib.Path(tmp, f"{kind}.png")
            for words in ({**WORDS, "color": [47, 111, 208]}, None):
                assert pov.draw(words, kind, f) is None
                with Image.open(f) as im:
                    assert im.size == size


if __name__ == "__main__":
    for name, test in list(globals().items()):
        if name.startswith("test_"):
            test()
    print("prod_stickman_pov: OK")
