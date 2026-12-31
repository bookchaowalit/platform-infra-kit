"""film: of prod ai stickman (cameras, light, time), without Blender: python3 prod_stickman_film_test.py"""

import itertools
import math
import pathlib
import sys
import tempfile
import wave

import numpy as np

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import prod_stickman as st
import prod_stickman_body as bodies
import prod_stickman_cards as cards
import prod_stickman_check as checking
import prod_stickman_film as film
import prod_stickman_film_book as book
import prod_stickman_film_names as names
import prod_stickman_morph as morph

TALL, WIDE = (1080, 1920), (1920, 1080)
ALL = {"me", "friend", "third"}


def story(shots, src=None, **more):
    base = {
        "style": "chibi",
        "look": "2.5d",
        "place": {"kind": "street", "time": "day"},
    }
    if set(shots) & {"seconds", "do", "film", "cut", "lap"}:
        shots = {"s01": {"seconds": 3, **shots}}
    return st.read_story({**base, **more, "shots": shots}, pathlib.Path(src or tempfile.gettempdir()))  # fmt: skip


def refused(shots, *words, **more):
    try:
        story(shots, **more)
    except SystemExit as e:
        for w in words:
            assert w in str(e), (w, str(e))
        return
    raise AssertionError(f"not refused: {shots}")


def long(path):
    """How long a .wav is, without ffprobe (CI has none)."""
    with wave.open(str(path)) as w:
        return w.getnframes() / w.getframerate()


st.length_of = long


def fail(text):
    raise AssertionError(text)


def body(x=0.0, y=0.6, yaw=-90, **more):
    return {"x": x, "y": y, "eye": 1.45, "hip": 0.8, "big": 1.0, "yaw": math.radians(yaw), "hand": (x + 0.3, y, 1.2), "lean": 0.0, "beat": 0.0, **more}  # fmt: skip


PAIR = {"me": body(-0.6, yaw=-20), "friend": body(0.6, yaw=200)}


def view(text, there=ALL, seconds=3):
    return film.read(text, "x", seconds, there, None, fail)["views"][0]


def seen(cam, spot, size):
    """Where a spot of the scene is in the picture: (-1 left to 1 right, -1 low to 1 high), and in front?"""
    d = [b - a for a, b in zip(cam["at"], cam["to"])]
    far = math.hypot(*d)
    f = [x / far for x in d]
    side = math.hypot(f[0], f[1])
    right = (f[1] / side, -f[0] / side, 0.0)
    up = (right[1] * f[2] - 0, -(right[0] * f[2]), right[0] * f[1] - right[1] * f[0])
    p = [b - a for a, b in zip(cam["at"], spot)]
    deep = sum(a * b for a, b in zip(p, f))
    big = max(size)
    u, v = (
        sum(a * b for a, b in zip(p, w)) / deep * cam["lens"] / 36 for w in (right, up)
    )
    return (u - cam["shift"][0]) * 2 * big / size[0], (v - cam["shift"][1]) * 2 * big / size[1], deep > 0  # fmt: skip


def test_the_lights_to_be_afraid_of():
    for text, light in (("Under-chin Light", "chin"), ("ไฟฉายใต้คาง", "chin"), ("Moonlight", "moon"), ("Eyes in the Dark", "eyes")):  # fmt: skip
        assert story({"film": text})["shots"]["s01"]["film"]["light"] == light, text
    way = film.direction(-90 + film.LIGHTS["chin"]["key"][0], film.LIGHTS["chin"]["key"][1])  # fmt: skip
    assert way[2] < -0.9 and way[1] < 0  # from below, on the side of the camera
    assert film.LIGHTS["chin"]["set"] < film.LIGHTS["under"]["set"]
    assert [k for k, row in film.LIGHTS.items() if row.get("eyes")] == ["eyes"]
    refused({"film": {"light": "eyes"}}, "no white", style="line")
    refused({"s01": {"seconds": 3, "split": [{"do": "wave", "film": {"light": "eyes"}}, {"do": "wave"}]}}, "no white", style="line")  # fmt: skip
    refused({"film": {"light": "eyes"}}, "no white", face="dots", style="round")
    story({"film": {"light": "chin"}}, face="dots", style="round")


def test_every_name_can_be_used():
    rows = names.rows()
    assert len(rows) > 300 and {r["group"] for r in rows} == set(names.GROUPS)
    assert len({film.plain(r["name"]) for r in rows}) == len(rows)
    for r in rows:
        assert r["thai"] and r["use"] and r["how"], r
        if r["how"][0] in "@>=-":
            assert len(r["how"]) > 5, r
            continue
        f = film.read(r["name"], r["name"], 4, ALL, None, fail)
        for size in (TALL, WIDE):
            track = [{**PAIR, "third": body(0, 1.2)}] * 24
            for c in film.takes(f, track, size, 6, 4, 24):
                nums = [*c["at"], *c["to"], c["lens"], c["roll"], *c["shift"]]
                assert all(math.isfinite(x) for x in nums) and c["lens"] > 0, (r, c)
                assert c["at"][2] >= film.FLOOR - 1e-9, (r["name"], c["at"])


def test_words_and_keys_say_the_same():
    a = view("Medium Close-up · Low Angle · Dolly In · 50mm · Shallow Focus")
    assert (a["size"], a["angle"], a["lens"], a["focus"]) == ("medium_close", "low", 50, "shallow")  # fmt: skip
    assert [m["kind"] for m in a["move"]] == ["dolly_in"]
    b = view({"size": "medium_close", "angle": "low", "move": "dolly_in", "lens": 50, "focus": "shallow"})  # fmt: skip
    assert a == b
    refused({"film": "Medium Close-upp"}, "film", "Medium Close-up")
    refused({"film": {"angel": "low"}}, "angel")


def test_what_does_not_go_together():
    refused({"film": "Over the Shoulder"}, "both have to be in the shot")
    refused({"film": "Low Angle", "camera": "close"}, "camera")
    refused({"film": "Low Angle", "zoom": 1}, "crash_zoom")
    refused({"film": "Low Angle", "place": {"kind": "map", "of": "thailand"}}, "map")
    refused({"cut": "j"}, "voice")
    refused({"film": [{"special": "grid", "at": k * 0.4} for k in range(5)]}, "not 5")
    refused({"film": "Multi-camera · Motion Trail"}, "four cameras")
    refused({"film": "Multi-camera · Silhouette Lighting"}, "four cameras")
    assert story({"seconds": 0.5, "do": "talk", "friend": "listen", "film": "Cross Shooting"})  # fmt: skip
    refused({"lap": 0.5}, "cut")


def test_the_face_is_in_the_picture():
    for size in (TALL, WIDE):
        for name in ("Wide Shot", "Full Shot", "Cowboy Shot", "Medium Shot", "Medium Close-up", "Close-up", "Low Angle", "High Angle", "Profile", "Rule of Thirds", "Dutch Angle"):  # fmt: skip
            c = film.look(view(name), {"me": body()}, size, 0.5, 1)
            x, y, front = seen(c, (0, 0.6, 1.45), size)
            assert front and abs(x) < 0.75 and abs(y) < 0.85, (name, size, x, y)
    small = film.look(view("Wide Shot"), {"me": body()}, TALL, 0, 1)["high"]
    near = film.look(view("Close-up"), {"me": body()}, TALL, 0, 1)["high"]
    assert small > 2 * near


def test_over_the_shoulder_leaves_the_face_free():
    for name, who, other in (("Over the Shoulder", "me", "friend"), ("Reverse Angle", "friend", "me")):  # fmt: skip
        c = film.look(view(name), PAIR, TALL, 0, 1)
        a, b = (seen(c, (PAIR[w]["x"], 0.6, 1.45), TALL)[0] for w in (who, other))
        assert abs(a) < 0.7 and abs(b - a) > 0.6, (name, a, b)


def test_moves_begin_and_end():
    def two(name):
        rows = film.takes(film.read(name, "x", 3, ALL, None, fail), [{"me": body()}] * 91, TALL, 30, 3, 91)  # fmt: skip
        return rows[0], rows[-1]

    def far(c):
        return math.dist(c["at"], c["to"])

    a, b = two("Dolly In")
    assert far(a) > 1.5 * far(b) and abs(a["lens"] - b["lens"]) < 0.5
    a, b = two("Zoom In")
    assert abs(far(a) - far(b)) < 0.01 and b["lens"] > 1.4 * a["lens"]
    a, b = two("Dolly Zoom")  # as big as before with another lens
    assert abs(a["lens"] / far(a) - b["lens"] / far(b)) < 0.02 * a["lens"] / far(a) and a["lens"] > 1.4 * b["lens"]  # fmt: skip
    # a pan to the right begins on the left of them, one to the left on the right; both end on them
    for name, way in (("Pan Right", 1), ("Pan Left", -1)):
        a, b = (seen(c, (0, 0.6, 1.45), TALL)[0] for c in two(name))
        assert way * a > 1 and abs(b) < 0.5, (name, a, b)
    a, b = (c["at"] for c in two("Orbit"))
    assert a[1] < 0.6 < b[1]


def test_the_camera_stays_in_the_room():
    for name in ("Rear · Wide Shot", "Orbit · Wide Shot", "360-degree Shot", "Three-quarter Rear"):  # fmt: skip
        for c in film.takes(film.read(name, "x", 3, ALL, None, fail), [{"me": body()}] * 30, TALL, 10, 3, 30):  # fmt: skip
            assert c["at"][1] <= film.WALL + 1e-6, (name, c["at"])


def test_it_goes_with_who_walks():
    for name in ("Tracking Shot", "Follow Shot", "Follow Shot · Time-lapse"):
        f = film.read(name, "x", 3, ALL, None, fail)
        at = film.warped(f, 3, 10, 30) or [i / 10 for i in range(30)]
        track = [{"me": body(1.1 * int(t * 4) / 4, yaw=0)} for t in at]
        for c, b in zip(film.takes(f, track, TALL, 10, 3, 30, walks=True), track):
            x, _y, front = seen(c, (b["me"]["x"], 0.6, 1.45), TALL)
            assert front and abs(x) < 0.9, (name, x)


def test_time():
    def at(name, seconds=2):
        f = film.read(name, "x", seconds, ALL, None, fail)
        return film.warped(f, seconds, 30, round(seconds * 30)), film.lasts(f, seconds)

    assert at("Low Angle") == (None, 2)
    slow, long = at("Slow Motion")
    assert long < 1 and slow == sorted(slow)
    assert at("Fast Motion")[1] > 4
    back = at("Reverse Motion")[0]
    assert back[0] > back[-1] == 0
    still = at("Freeze Frame")[0]
    assert max(still.count(x) for x in still) > 20
    s = story({"do": "jump", "film": "Fast Motion"})["shots"]["s01"]
    assert s["seconds"] == 3 and s["acting"] > 7
    refused({"do": "talk", "friend": "wave", "film": "Slow Motion", "talk": [{"who": "me", "text": "a", "at": 0}]}, "talks")  # fmt: skip


def test_sounds_go_with_time():
    cues = [(1.0, "thud", -6)]
    slow = film.heard(cues, film.read("Slow Motion", "x", 4, ALL, None, fail), 4)
    assert slow and slow[0][0] > 2
    assert film.heard(cues, None, 4) == cues
    slow = film.read("Slow Motion", "x", 4, ALL, None, fail)
    a, _play, _db, end = film.heard([(0.4, "fire", -6, 0.8)], slow, 4, True)[0]
    assert abs(a - 1) < 0.1 and abs(end - 2) < 0.1


def test_a_fire_is_heard_as_long_as_it_is_seen():
    def fire(name):
        s = story({"seconds": 4, "do": "stand", "effect": "fire", "film": name})["shots"]["s01"]  # fmt: skip
        return s["effects"][0]["seconds"], st.burning(s, 30)

    long, cues = fire("Fast Motion")
    assert long > 9 and len(cues) == 3 and cues[-1][3] == 4
    assert [c[0] for c in fire("Slow Motion")[1]] == [0, 1.5, 3]
    assert not fire("Reverse Motion")[1]


def test_a_ride_is_heard_as_it_is_seen():
    def ride(name, fps=30, **more):
        v = {"seconds": 4, "ride": {"kind": "car", "speed": 1, **more}}
        s = story({**v, **({"film": name} if name else {})})["shots"]["s01"]
        return [(c[1], c[0], end) for c, end in st.driving(s, fps)]

    assert {x[0] for x in ride(None, stop=3)} == {"engine", "brake"}
    for name in ("Reverse Motion", "Time-lapse", "Temporal Loop"):
        assert not ride(name), name
    slow = ride("Slow Motion", stop=3)  # it brakes after the shot is over
    assert {x[0] for x in slow} == {"engine"} and len(slow) == 5
    at = [x[1] for x in ride("Slow Motion", stop=1.2) if x[0] == "brake"]
    assert len(at) == 1 and abs(at[0] - 0.75 / 0.4) < 0.1
    jump = film.read("Jump Cut", "x", 4, ALL, None, fail)
    if jump.get("time") == "jump":
        assert not film.heard([(1.55, "a", 0)], jump, 4, fps=15)
    fast = film.read("Fast Motion", "x", 1, ALL, None, fail)
    assert film.clock(fast, 1, 4)(2) == 1 and film.heard(
        [(0.6, "a", 0)], fast, 1, fps=4
    )


def test_blend_between_views():
    f = film.read([{"use": "Wide Shot"}, {"use": "Close-up", "at": 2, "blend": 1}], "x", 4, ALL, None, fail)  # fmt: skip
    rows = film.takes(f, [{"me": body()}] * 40, TALL, 10, 4, 40)
    steps = [math.dist(a["at"], b["at"]) for a, b in itertools.pairwise(rows)]
    assert max(steps) < 1.2 and steps[2] < 0.01 and math.dist(rows[0]["at"], rows[-1]["at"]) > 1.5  # fmt: skip


def test_rules_of_the_cut():
    def said(*shots):
        shots = {f"s{i}": {"seconds": 2, "do": "talk", "friend": "listen", **s} for i, s in enumerate(shots)}  # fmt: skip
        return [text for _k, _n, text in checking.cameras(story(shots))]

    over = {"film": "Over the Shoulder"}
    assert not said(over, {"film": "Reverse Angle"})
    assert any("30" in x for x in said({"film": "Medium Shot"}, {"film": "Medium Shot"}))  # fmt: skip
    assert any("180" in x for x in said(over, {"film": {"on": "both", "side": 180}}))


def test_the_voice_over_the_cut():
    with tempfile.TemporaryDirectory() as tmp:
        for n, long in (("a", 2.0), ("b", 1.0)):
            with wave.open(f"{tmp}/{n}.wav", "wb") as w:
                w.setparams((1, 2, 8000, 0, "NONE", ""))
                w.writeframes(b"\0\0" * int(8000 * long))
        s = story({"a": {"seconds": 3}, "b": {"voice": "a.wav", "cut": "j", "lap": 0.5}}, src=tmp)  # fmt: skip
        b = s["shots"]["b"]
        assert abs(b["seconds"] - 1.8) < 0.02 and st.voices_of(b)[0][0] == -0.5
        s = story({"a": {"voice": "a.wav", "cut": "l", "lap": 0.5}, "b": {"seconds": 2}}, src=tmp)  # fmt: skip
        assert abs(s["shots"]["a"]["seconds"] - 1.5) < 0.02
        s = story({"a": {"seconds": 4, "voice": "a.wav", "cut": "l"}, "b": {"seconds": 2}}, src=tmp)  # fmt: skip
        assert (
            st.voices_of(s["shots"]["a"])[0][0] == 2.5
        )  # it ends half a second after the cut
        refused({"a": {"seconds": 0.5}, "b": {"voice": "a.wav", "cut": "j", "lap": 1}}, "longer than a", src=tmp)  # fmt: skip
        l, j = {"voice": "a.wav", "cut": "l", "lap": 0.7}, {"voice": "a.wav", "cut": "j", "lap": 0.7}  # fmt: skip
        refused({"a": l, "b": {"seconds": 1}, "c": j}, "same time", src=tmp)
        assert story({"a": l, "b": {"seconds": 1.5}, "c": j}, src=tmp)
        sized, st.length_of = st.length_of, lambda f: {"long.wav": 3.0}.get(f.name, 0.2)
        try:  # a short line does not hide the long one under it
            rows = {"a": {"seconds": 1, "lap": None}, "b": {"seconds": 3, "lap": None}, "c": {"seconds": 1, "lap": ("j", 0.5, -0.5)}}  # fmt: skip
            was, st.voices_of = st.voices_of, lambda x: {1: [(0, "long.wav", "me"), (0.5, "a.wav", "me")]}[1] if x is rows["b"] else [(-0.5, "a.wav", "me")] if x is rows["c"] else []  # fmt: skip
            try:
                st.check_laps(rows, pathlib.Path(tmp), 30)
            except SystemExit as e:
                assert "long.wav" in str(e)
            else:
                raise AssertionError("not seen")
        finally:
            st.length_of, st.voices_of = sized, was
        refused({"a": {"voice": "b.wav"}, "b": {"voice": "a.wav", "cut": "j", "lap": 0.8}}, "same time", src=tmp)  # fmt: skip
        refused({"b": {"voice": "a.wav", "cut": "j"}}, "before", src=tmp)


def test_old_stories_are_not_made_again():
    s = story({"do": "wave"})
    p = st.picture_of(s, "s01")
    assert "film" not in p and "film" not in p["shot"]
    q = st.picture_of(story({"do": "wave", "film": "Low Angle"}), "s01")
    assert q["film"] == film.VERSION and q["shot"]["film"]


def test_changes():
    for name in (
        "smash",
        "whip",
        "heart",
        "iris",
        "object",
        "flash",
        "glitch",
        "grain",
    ):
        graph = cards.joined([(0, "none"), (2.0, name)], 30)
        assert graph.endswith("[clip]"), name
        if name in cards.THROUGH:
            assert "enable='between(t," in graph, name


def test_s_curve():
    refused({"do": "wave", "film": "S-curve Composition"}, "place: {kind: curve}")
    refused({"seconds": 12, "do": "walk", "at": 12, "film": "S-curve Composition", "place": {"kind": "curve"}}, "nearer to 0")  # fmt: skip
    story({"seconds": 12, "do": "walk", "film": {"frame": "s_curve", "time": "slow"}, "place": {"kind": "curve"}})  # fmt: skip
    s = story({"do": "walk", "film": "S-curve Composition", "place": {"kind": "curve", "weather": "rain"}})  # fmt: skip
    f = s["shots"]["s01"]["film"]
    for walks in (False, True):  # the road is behind them, whatever they do
        c = film.takes(f, [{"me": body(0, 0.0)}] * 4, TALL, 6, 1, 4, walks)[0]
        assert c["at"][1] < -2 and abs(c["at"][0] - c["to"][0]) < 0.01, c


def test_morph():
    base = {"seconds": 4, "do": "stand"}
    who = {"character": {"outfit": "casual", "hair": {"kind": "long", "color": "#aa3300"}, "body": "child"},
           "friend": {"outfit": "party"}}  # fmt: skip
    spec = story({**base, "morph": "suit"}, **who)
    s = spec["shots"]["s01"]
    assert [(x["who"], x["by"]) for x in s["morph"]] == [("me", "melt")]
    after = s["turns"][0]["character"]
    assert after["clothes"]["top"]["kind"] == "suit" and after["body"] == "child"
    assert after["clothes"]["hair"] == spec["character"]["clothes"]["hair"]
    # one after another; who grows old gets grey hair, and has the old colour again when young
    rows = [{"into": {"body": "elder"}}, {"into": {"body": "teen", "top": "polo"}}, {"into": "friend", "by": "sweep"}]  # fmt: skip
    spec = story({**base, "morph": rows}, **who)
    s = spec["shots"]["s01"]
    old, young, other = (x["character"] for x in s["turns"])
    hair = spec["character"]["clothes"]["hair"]["color"]
    assert old["body"] == "elder" and old["clothes"]["hair"]["color"] != hair
    assert old["clothes"]["hair"]["kind"] == "long"
    assert young["clothes"]["hair"]["color"] == hair
    assert young["clothes"]["top"]["kind"] == "polo"
    assert young["clothes"]["bottom"] == spec["character"]["clothes"]["bottom"]
    assert other == spec["friend"]
    assert all(a["at"] + a["seconds"] <= b["at"] for a, b in itertools.pairwise(s["morph"]))  # fmt: skip
    # who is seen in the place of character
    s = story({**base, "who": "friend", "morph": {"into": {"body": "tall"}}}, **who)["shots"]["s01"]  # fmt: skip
    assert s["turns"][0]["character"]["clothes"]["top"]["kind"] == "dress"
    # for good: the shots after it, also in other clothes or in a half
    shots = {"a": {**base, "morph": {"into": {"body": "elder"}, "stays": True}}, "b": base, "c": {**base, "outfit": "suit"},
             "d": {"seconds": 2, "split": ["wave", "wave"]}, "e": {**base, "morph": {"into": {"body": "teen"}}}, "f": base}  # fmt: skip
    s = story(shots, **who)["shots"]
    old = s["a"]["turns"][0]["character"]
    assert "character" not in s["a"]["looks"] and s["b"]["looks"]["character"] == old
    assert s["c"]["looks"]["character"]["body"] == "elder"
    assert s["c"]["looks"]["character"]["clothes"]["hair"] == old["clothes"]["hair"]
    assert s["d"]["split"][0]["looks"]["character"] == old
    assert s["d"]["split"][1]["looks"]["character"] == spec["friend"]
    assert s["e"]["looks"]["character"] == old == s["f"]["looks"]["character"]
    assert s["e"]["turns"][0]["character"]["clothes"]["hair"]["color"] == hair
    # a shot without it keeps the key it had
    plain = story(base, **who)
    assert "morph" not in st.picture_of(plain, "s01")
    assert st.keys_of(plain) != st.keys_of(story({**base, "morph": "suit"}, **who))
    for bad, *words in (
        ({"into": {"body": "child"}}, "already"),
        ({"into": "nobody"}, "outfit"),
        ({"into": {"shoe": "boots"}}, "into"),
        ({"who": "friend", "into": "suit"}, "who"),
        ({"into": "suit", "by": "magic"}, "by"),
        ({"into": "suit", "at": 3.8}, "after the shot"),
        ({"at": 1}, "into"),
        ([{"into": "suit", "at": 1}, {"into": "chef", "at": 1.2}], "one change after another"),
        (["suit", "chef"] * 3, "5 changes"),
    ):  # fmt: skip
        refused({**base, "morph": bad}, "morph", *words, **who)
    refused({**base, "morph": [None]}, "morph", **who)
    refused({**base, "morph": "suit", "film": "Motion Trail"}, "time: trail", **who)
    refused({**base, "morph": {"into": {"body": "adult"}, "by": "sweep"}}, "by: melt", **who)  # fmt: skip
    assert len(story({**base, "seconds": 0.5, "morph": ["suit", "chef", "sport", "pajamas"]})["shots"]["s01"]["morph"]) == 4  # fmt: skip
    # the time of the scene: slow motion plays less of it than the shot is long
    x = story({"do": "stand", "seconds": 5, "film": {"time": "slow"}, "morph": "suit"})["shots"]["s01"]["morph"][0]  # fmt: skip
    assert x["at"] + x["seconds"] < 2
    x = story({"do": "stand", "seconds": 48, "film": {"time": "lapse"}, "morph": "suit"})["shots"]["s01"]["morph"]  # fmt: skip
    assert x[0]["at"] > 180
    late = {"seconds": 5, "do": "stand", "film": {"time": "lapse"}, "morph": {"into": "suit", "at": 39.5, "seconds": 0.2}}  # fmt: skip
    story(late, fps=30)
    refused(late, "after what the shot shows", fps=12)
    assert len(story({**base, "seconds": 0.5, "morph": ["suit", "chef", "sport", "pajamas", "doctor"]})["shots"]["s01"]["morph"]) == 5  # fmt: skip
    # who has grown up may drive, who became a child may not; new hair is not grey again
    up = {**base, "morph": {"into": {"body": "adult"}, "stays": True}}
    small = {**base, "morph": {"into": {"body": "child"}, "stays": True}}
    drive = {"seconds": 2, "do": "stand", "ride": "car"}
    more = {"place": {"kind": "road", "time": "day"}}
    story({"a": up, "b": drive}, character={"body": "child"}, **more)
    refused({"a": small, "b": drive}, "cannot drive", **more)
    red = {"kind": "bob", "color": "#ff0000"}
    s = story({"a": {**base, "morph": {"into": {"body": "elder"}, "stays": True}},
               "b": {**base, "outfit": {"hair": red}, "morph": {"into": {"shoes": "boots"}, "stays": True}}, "c": base}, **who)["shots"]  # fmt: skip
    assert s["c"]["looks"]["character"]["clothes"]["hair"]["color"] == [255, 0, 0]
    s = story({"a": {**base, "friend": "stand", "morph": {"who": "friend", "into": "suit", "stays": True}},
               "b": {**base, "who": "friend", "outfit": None}}, **who)["shots"]  # fmt: skip
    assert s["b"]["looks"]["character"] == s["a"]["turns"][0]["friend"]
    # backwards it ends as it began
    for time, says in ((None, True), ("reverse", False)):
        a = {**base, "morph": "suit", **({"film": {"time": time}} if time else {})}
        rows = checking.people(story({"a": a, "b": base}, **who), lambda x: x)
        assert bool([r for r in rows if r[1] == "b"]) == says, rows
    a, b = ({**base, "film": {"time": "reverse"}, **x} for x in ({"morph": "suit"}, {"outfit": "suit", "morph": "casual"}))  # fmt: skip
    assert not checking.people(story({"a": a, "b": b}, **who), lambda x: x)
    refused({**late, "morph": {"into": "suit", "at": 39.01, "seconds": 0.1}}, "after what", fps=8)  # fmt: skip
    story({**base, "seconds": 0.5, "morph": [{"into": "suit", "at": 0.05}, "chef", "sport", "pajamas"]})  # fmt: skip
    # who became another one stays that one, and a dyed elder stays dyed
    s = story({**base, "morph": ["friend", {"into": {"body": "teen"}}]})
    a, b = (y["character"] for y in s["shots"]["s01"]["turns"])
    assert {**b, "body": 0} == {**a, "body": 0} and b["body"] == "teen"
    dyed = {"character": {"body": "elder", "hair": {"kind": "long", "color": "#aa3300"}}}  # fmt: skip
    s = story({**base, "morph": {"into": {"shoes": "sneakers"}}}, **dyed)
    assert s["shots"]["s01"]["turns"][0]["character"]["clothes"]["hair"] == s["character"]["clothes"]["hair"]  # fmt: skip
    refused({**base, "morph": "suit", "ride": "car", "place": {"kind": "road"}}, "ride", **who)  # fmt: skip


def test_which_picture_shows_which_look():
    steps = [{"at": 1.0, "seconds": 1.0, "by": "melt"}, {"at": 2.0, "seconds": 0.5, "by": "sweep"}]  # fmt: skip
    rows = morph.plan(steps, None, 3, 10, 30)
    assert rows[0] == (0, 0.0) and rows[-1] == (2, 0.0) and 0 < rows[15][1] < 1
    made = morph.wanted(rows, None)
    assert set(made) == {0, 1, 2}
    for n, (look, k) in enumerate(rows, 1):  # all that a picture is made of is there
        assert n in made[look] and (not k or n in made[look + 1])
    assert sum(map(len, made.values())) < 50
    assert morph.wanted(rows, [3]) == {0: [3]}
    back = morph.plan(steps, {"time": "reverse"}, 3, 10, 30)
    assert back[0] == (2, 0.0) and back[-1] == (0, 0.0)


def test_two_pictures_become_one():
    a = np.full((200, 100, 3), 0.5, np.float32)
    b = a.copy()
    a[40:160, 40:60], b[40:160, 40:60] = (1, 0, 0), (0, 0, 1)
    assert np.allclose(morph.mixed(a, b, 0.5, "melt")[100, 50], (0.5, 0, 0.5))
    half = morph.mixed(a, b, 0.5, "sweep")
    assert half[150, 50, 2] > 0.9 and half[50, 50, 0] > 0.9  # from the feet up
    assert half[100, 50].min() > 0.7  # the light between them
    assert np.allclose(half[:, :20], 0.5) and np.allclose(half[:20], 0.5, atol=0.01)
    assert np.allclose(morph.mixed(a, a, 0.5, "sweep"), a)


def test_a_body_grows():
    sizes = {"child": (0.6, 0.6, 0.8), "adult": (1.0, 1.0, 1.0), "elder": (0.9, 0.9, 1.0)}  # fmt: skip
    grows = [[1, 1, "child", "adult"], [3, 1, "adult", "elder"]]
    assert bodies.grown(sizes, grows, 0) == (sizes["child"], 0)
    assert 0.6 < bodies.grown(sizes, grows, 1.5)[0][1] < 1
    assert bodies.grown(sizes, grows, 2.5) == (sizes["adult"], 0)
    assert bodies.grown(sizes, grows, 9) == (sizes["elder"], 1)
    assert bodies.largest(sizes, grows) == sizes["adult"]


def test_the_book():
    rows = {r["name"]: r for r in names.rows()}
    assert set(book.SHOWN) <= set(rows)
    for r in rows.values():
        shots = book.example(r)
        if r["how"][0] not in "@>=-":
            assert shots, r["name"]
        if shots:
            story({f"s{i}": {"seconds": 2, **s} for i, s in enumerate(shots)})
    assert book.moves_in(book.example(rows["Morph"]), rows)
    for _a, steps in book.STEPS:
        for n in steps.split(", "):
            assert film.plain(n) in {film.plain(x) for r in rows.values() for x in (r["name"], *r["also"])}, n  # fmt: skip
    page = book.page(list(rows.values()), {}, "x")
    assert "{{" not in page and page.count("<article") == len(rows)


if __name__ == "__main__":
    for name, run in list(globals().items()):
        if name.startswith("test_"):
            run()
    print("prod_stickman_film: OK")
