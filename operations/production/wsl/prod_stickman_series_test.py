"""Tests for the series, the check and the draft of prod ai stickman: python3 prod_stickman_series_test.py

Blender, Whisper and ffmpeg are not started here."""

import contextlib
import copy
import io
import json
import os
import pathlib
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, str(pathlib.Path(__file__).parent))
import prod_scene as ps  # noqa: E402
import prod_stickman as sm  # noqa: E402
import prod_stickman_check as checking  # noqa: E402
import prod_stickman_colors as colors  # noqa: E402
import prod_stickman_moves as moves  # noqa: E402
import prod_stickman_series as library  # noqa: E402
import prod_stickman_sheet as sheet  # noqa: E402

SERIES = """
series: test
title: Two friends
avoid: [secret]
usual: {style: chibi, transition: slide}
cast:
  ann: {name: Ann, look: {outfit: casual, hair: bun, pitch: 3}, outfits: {gym: {outfit: sport}}}
  bob: {name: Bob, tag_color: "#ff0000", look: {outfit: hoodie, hair: short}, outfits: {gym: {top: polo}}}
places:
  home: {kind: room, time: day, seed: 9, about: small}
"""


def plain_wrap(row, _size, _wide):
    return [row]


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        env = mock.patch.dict(os.environ, {"SERIES_ROOT": self.tmp.name})
        env.start()
        self.addCleanup(env.stop)
        library.put(SERIES)

    def story(self, text):
        data, series = library.expand(ps.load_yaml(text, "t"))
        return sm.read_story(copy.deepcopy(data), pathlib.Path(".")), data, series

    def refused(self, text, word):
        with self.assertRaises(SystemExit) as e, contextlib.redirect_stderr(io.StringIO()) as err:  # fmt: skip
            self.story(text)
        self.assertIn(word, f"{e.exception}{err.getvalue()}")

    def found(self, text, **more):
        spec, data, series = self.story(text)
        return [f"{n} {what}" for _bad, n, what in checking.found(spec, data, series, **more)]  # fmt: skip


class SeriesTest(Base):
    def test_names_become_people_places_and_clothes(self):
        spec, _data, _series = self.story(
            "series: test\ncast: [bob, ann]\nplace: home\nshots:\n"
            "  a: {seconds: 1, outfit: gym, friend: {do: wave, outfit: gym}, gaze: ann}\n"
            "  b: {seconds: 1, who: ann, outfit: gym, place: {is: home, time: night}}\n"
            "  c: {talk: [{who: ann, text: hi, camera: ann}]}\n"
            "  d: {seconds: 1, split: [wave, {who: bob, outfit: gym}]}\n"
        )
        a, b, c, d = spec["shots"].values()
        self.assertEqual((spec["style"], a["place"]["seed"], b["place"]["time"]), ("chibi", 9, "night"))  # fmt: skip
        kind = lambda look: look["clothes"]["top"]["kind"]  # noqa: E731
        sport = kind(a["looks"]["friend"])
        self.assertEqual(kind(a["looks"]["character"]), "polo")
        self.assertNotEqual(sport, "polo")
        self.assertEqual(a["do"][0]["gaze"], "friend")
        self.assertEqual(kind(b["looks"]["character"]), sport)
        self.assertEqual(b["looks"]["character"]["clothes"]["hair"]["kind"], "bun")
        self.assertEqual(b["tags"]["me"]["text"], "Ann")
        self.assertEqual(c["lines"][0]["camera"], "friend")
        self.assertEqual([h["who"] for h in d["split"]], ["me", "me"])
        self.assertEqual(kind(d["split"][1]["looks"]["character"]), "polo")
        self.assertEqual(spec["pitch"]["friend"], 3)

    def test_somebody_changes_by_the_names_of_the_series(self):
        spec, _data, _series = self.story(
            "series: test\ncast: [bob, ann]\nshots:\n"
            "  a: {seconds: 2, do: stand, friend: wave, morph: [{who: ann, into: gym}, {who: bob, into: ann}]}\n"
            "  b: {seconds: 2, who: ann, morph: gym}\n"
        )
        a, b = spec["shots"].values()
        self.assertEqual(a["turns"][0]["friend"]["clothes"]["top"]["kind"], "tshirt")
        self.assertNotEqual(a["turns"][0]["friend"], spec["friend"])
        self.assertEqual(a["turns"][1]["character"], spec["friend"])
        self.assertEqual(b["turns"][0]["character"], a["turns"][0]["friend"])
        # the next shot has the usual clothes again: that is said
        rows = checking.people(spec, lambda who: who)
        self.assertTrue([r for r in rows if r[1] == "b" and "friend" in r[2]], rows)

    def test_who_is_alone_has_its_own_voice_and_no_company(self):
        spec, _d, _s = self.story("series: test\ncast: [bob, ann]\nshots: {a: {seconds: 1, who: ann}}\n")  # fmt: skip
        shot = {**spec["shots"]["a"], "voice": "x.wav"}
        self.assertEqual(sm.voices_of(shot), [(0, "x.wav", "friend")])
        self.assertEqual(shot["looks"]["character"], spec["friend"])
        self.refused("series: test\ncast: [bob, ann]\nshots: {a: {seconds: 1, who: ann, friend: wave}}\n", "alone")  # fmt: skip

    def test_the_story_goes_before_the_series(self):
        spec, _d, _s = self.story("series: test\ncast: ann\nstyle: round\ncharacter: {hair: long}\nshots: {a: {seconds: 1}}\n")  # fmt: skip
        self.assertEqual(spec["style"], "round")
        self.assertEqual(spec["character"]["clothes"]["hair"]["kind"], "long")

    def test_what_is_not_there_is_told(self):
        shots = "shots: {a: {seconds: 1}}\n"
        self.refused(f"series: nobody\ncast: ann\n{shots}", "test")
        self.refused(f"series: ../test\ncast: ann\n{shots}", "small letters")
        self.refused(f"series: test\ncast: [eve]\n{shots}", "ann, bob")
        self.refused(f"series: test\ncast: [ann, ann]\n{shots}", "one to three")
        self.refused(f"series: test\ncast: ann\nplace: moon\n{shots}", "home")
        self.refused(f"cast: ann\n{shots}", "series")

    def test_the_place_in_cast_does_not_change_a_look(self):
        library.put("series: bare\ncast: {x: {name: X, about: , tag_color: }, y: {look: {hair: long}}}\nplaces: {home: {kind: room, about: }}\nusual: {place: home}\n")  # fmt: skip
        for style in ("round", "chibi", "block", "line"):
            looks = []
            for cast in ("[x, y]", "[y, x]"):
                spec, _d, _s = self.story(f"series: bare\nstyle: {style}\ncast: {cast}\nshots: {{a: {{seconds: 1, friend: {{do: wave, outfit: sport}}}}}}\n")  # fmt: skip
                looks.append([spec["character"], spec["friend"]])
                tags = spec["shots"]["a"]["tags"]
                self.assertEqual([t["color"] for t in tags.values() if t["text"] == "X"], [[47, 125, 225]])  # fmt: skip
                self.assertEqual(spec["shots"]["a"]["place"]["kind"], "room")
            self.assertEqual(looks[0], looks[1][::-1], style)
        self.assertEqual(sheet.stories(library.load("bare"))[0][1], "")

    def test_a_usual_line_that_no_story_can_have_is_told(self):
        bad = SERIES.replace("{style: chibi,", "{music: {bpm: 100}, style: chibi,")
        with self.assertRaises(SystemExit) as e:
            library.put(bad)
        self.assertIn("music", str(e.exception))
        library.put(bad.replace("{bpm: 100}", "song.mp3"))  # the project has that one
        card = bad.replace("music: {bpm: 100}", "intro: {title: Hi, voice: v.wav, seconds: 0.5}")  # fmt: skip
        with self.assertRaises(SystemExit) as e:
            library.put(card)
        self.assertIn("seconds", str(e.exception))
        with self.assertRaises(SystemExit):
            library.put(card.replace("{intro:", "{channel: {logo: a.png}, intro:"))
        library.put(card.replace("0.5", "2"))
        library.put(bad.replace("music: {bpm: 100}", "channel: {logo: a.png}, intro: {title: none}"))  # fmt: skip

    def test_a_name_only_counts_where_a_person_is_meant(self):
        library.put(SERIES.replace("bob:", "front:"))
        spec, _d, _s = self.story("series: test\ncast: [ann, front]\nshots: {a: {seconds: 1, camera: front, friend: wave, ride: {kind: taxi, driver: front}}}\n")  # fmt: skip
        self.assertEqual(spec["shots"]["a"]["ride"]["driver"], "friend")

    def test_a_voice_to_be_recorded_of_one_alone(self):
        import prod_stickman_voice as recordings

        data = {"shots": {"a": {"who": "friend", "voice": "x.wav", "say": "hello there"}, "b": {"talk": [{"who": "me", "voice": "y.wav"}]}}}  # fmt: skip
        got = recordings.without(data, self.tmp.name)["shots"]
        self.assertNotIn("text", got["a"])
        self.assertGreaterEqual(got["a"]["seconds"], 1)
        self.assertEqual(got["b"]["talk"][0]["text"], "...")

    def test_a_story_without_a_series_is_as_it_was(self):
        data = {"shots": {"a": {"seconds": 1}}}
        self.assertEqual(library.expand(data), (data, None))

    def test_put_keeps_the_one_before_and_refuses_a_wrong_one(self):
        folder = pathlib.Path(self.tmp.name, "test")
        self.assertIn("as it was", library.put(SERIES))
        library.put(SERIES.replace("Two friends", "Three"))
        self.assertEqual([f.read_text() for f in (folder / "history").iterdir()], [SERIES])  # fmt: skip
        for a, b in (("outfit: sport", "outfit: moon"), ("kind: room", "kind: moon"), ("  ann:", "  friend:")):  # fmt: skip
            with self.assertRaises(SystemExit), contextlib.redirect_stderr(io.StringIO()):  # fmt: skip
                library.put(SERIES.replace(a, b))
        self.assertIn("Three", (folder / "series.yaml").read_text())

    def test_episodes_are_remembered_once_each(self):
        spec, data, series = self.story("series: test\ncast: ann\nepisode: {number: 1, happened: they met}\nshots: {a: {seconds: 1}}\n")  # fmt: skip
        for version in ("v001", "v002"):
            library.remember(series, data, spec, "p1", version, 12.34)
        self.assertEqual(library.episodes("test")["p1"]["version"], "v002")
        self.assertEqual(len(library.episodes("test")), 1)
        self.assertIn("they met", library.show("test"))

    def test_the_sheet_has_everybody_and_every_place(self):
        rows = sheet.stories(library.load("test"))
        self.assertEqual([list(r[3].values())[-1] for r in rows], ["gym", "gym", "home"])  # fmt: skip
        for _title, _about, story, names in rows:
            self.assertEqual(list(sm.read_story(story, pathlib.Path("."))["shots"]), list(names))  # fmt: skip


class CheckTest(Base):
    HEAD = "series: test\ncast: [bob, ann]\nplace: home\nshots:\n"

    def test_a_good_story_has_nothing(self):
        self.assertEqual(self.found(self.HEAD + "  a: {seconds: 2, say: hello}\n  b: {seconds: 2, friend: wave}\n"), [])  # fmt: skip

    def test_clothes_hair_and_hands(self):
        rows = self.found(self.HEAD + "  a: {seconds: 1, hold: phone}\n  b: {seconds: 1, outfit: gym}\n  c: {seconds: 1, place: {kind: park}, outfit: {top: suit, hair: long}}\n")  # fmt: skip
        self.assertEqual(len(rows), 3, rows)
        self.assertTrue(any("ชุด" in r and r.startswith("b") for r in rows))
        self.assertTrue(any("ถือ phone" in r for r in rows))
        self.assertTrue(any("ผม" in r and r.startswith("c") for r in rows))
        # what is drunk or given away may be gone
        self.assertEqual(self.found(self.HEAD + "  a: {seconds: 1, do: give}\n  b: {seconds: 1}\n"), [])  # fmt: skip

    def test_time_runs_forward(self):
        day = "{seconds: 1, place: {is: home, time: %s}}"
        rows = self.found(self.HEAD + f"  a: {day % 'day'}\n  b: {day % 'night'}\n  c: {day % 'day'}\n")  # fmt: skip
        self.assertEqual([r[0] for r in rows], ["c"])

    def test_sides(self):
        split = "  %s: {seconds: 1, split: [{who: %s}, {who: %s}]}\n"
        rows = self.found(self.HEAD + split % ("a", "bob", "ann") + split % ("b", "ann", "bob"))  # fmt: skip
        self.assertEqual([r[0] for r in rows], ["b"])
        self.assertEqual(self.found(self.HEAD + split % ("b", "ann", "bob")), [])

    def test_words_and_voices(self):
        spec, data, _s = self.story(self.HEAD + "  a: {seconds: 2, say: 'ตั้ง*สิบข้อ* 1,250 บาท'}\n")  # fmt: skip
        spec["shots"]["a"]["voice"] = "v.wav"
        good = checking.found(spec, data, heard={"v.wav": "ตั้ง 10 ข้อ หนึ่งพันสองร้อยห้าสิบบาท"})  # fmt: skip
        self.assertEqual(good, [])
        bad = checking.found(spec, data, heard={"v.wav": "วันนี้ฝนตกหนักมาก"})
        self.assertEqual(len(bad), 1)
        spec["shots"]["b"] = {**spec["shots"]["a"], "who": "friend"}
        self.assertTrue(any("Bob" in r[2] and "Ann" in r[2] for r in checking.found(spec, data)))  # fmt: skip

    def test_numbers_in_words(self):
        for n, said in ((0, "ศูนย์"), (11, "สิบเอ็ด"), (21, "ยี่สิบเอ็ด"), (105, "หนึ่งร้อยห้า"), (2_000_000, "สองล้าน")):  # fmt: skip
            self.assertEqual(checking.spelled(n), said)

    def test_what_cannot_be_read_and_what_is_never_said(self):
        rows = self.found(self.HEAD + f"  a: {{seconds: 1, say: {'word' * 10}}}\n  b: {{seconds: 2, say: a secret}}\n")  # fmt: skip
        self.assertEqual(sorted(r[0] for r in rows), ["a", "b"])

    def test_another_look_than_the_series_and_the_episode_before(self):
        text = "series: test\ncast: ann\n%sshots: {a: {seconds: 1}}\n"
        spec, data, series = self.story(text % "")
        library.remember(series, data, spec, "p1", "v001", 3)
        before = library.episodes("test")
        self.assertEqual(self.found(text % "", before=before, project="p2"), [])
        rows = self.found(text % "character: {hair: long}\n", before=before, project="p2")  # fmt: skip
        self.assertEqual(len(rows), 2, rows)
        self.assertIn("p1", " ".join(rows))
        self.assertEqual(len(self.found(text % "character: {hair: long}\n", before=before, project="p1")), 1)  # fmt: skip

    def test_the_episode_before_goes_by_number(self):
        made = {"p1": {"number": 1}, "p3": {"number": 3}, "p2": {"number": 2}}
        now = {"episode": {"number": 2}}
        self.assertEqual([p for p, _e in checking.earlier(made, "p2", now)], ["p1"])
        self.assertEqual([p for p, _e in checking.earlier(made, "p9", {})], ["p1", "p3", "p2"])  # fmt: skip
        self.assertEqual([p for p, _e in checking.earlier(made, "p3", {})], ["p1"])

    def test_a_word_never_said_is_heard_too(self):
        spec, data, series = self.story(self.HEAD + "  a: {seconds: 2}\n")
        spec["shots"]["a"]["voice"] = "v.wav"
        rows = checking.found(spec, data, series, heard={"v.wav": "this is a secret"})
        self.assertIn("secret", rows[0][2])
        spec, data, series = self.story("intro: 'a sec|ret'\n" + self.HEAD + "  a: {seconds: 2}\n")  # fmt: skip
        self.assertEqual([r[1] for r in checking.found(spec, data, series)], ["intro"])  # fmt: skip
        yes = [("secret", "Secret plan"), ("buy now", "buy, now"), ("quick money", "quick|money"), ("secret files", "top sec|ret", "files"), ("รวยเร็ว", "วิธี*รวย*|เร็ว")]  # fmt: skip
        for w, *texts in yes:
            self.assertTrue(checking.shows(texts, w), w)
        for texts in (["I am now here"], ["I am now", "here to help"]):
            self.assertFalse(checking.shows(texts, "nowhere"))

    def test_the_check_never_stops_a_job(self):
        spec, data, series = self.story(self.HEAD + "  a: {seconds: 2, say: hello}\n")
        spec["shots"]["a"]["voice"] = "v.wav"
        here = pathlib.Path(self.tmp.name)
        (here / "v.srt").write_text("not a subtitle")
        with contextlib.redirect_stdout(io.StringIO()):
            sm.check(spec, data, series, here, here, "p", {})
            self.assertIn("v.srt", (here / "continuity.txt").read_text())
            for e in (KeyError("x"), SystemExit("y")):
                with mock.patch.object(checking, "found", side_effect=e):
                    sm.check(spec, data, series, here, here, "p", {})
        self.assertIn("did not work", (here / "continuity.txt").read_text())

    def test_heads_in_the_picture(self):
        text = self.HEAD + "  a: {seconds: 2, friend: wave, say: hello}\n  b: {seconds: 2, split: [stand, stand]}\n"  # fmt: skip
        ok = {"me": [0.1, 0.2, 0.4, 0.4], "friend": [0.6, 0.2, 0.9, 0.4]}

        def rows(a, b=None):
            seen = {"a": [[13, a]], "b.right": [[1, {"me": b or ok["me"]}]]}
            return self.found(text, seen=seen, wrap=plain_wrap)

        self.assertEqual(rows(ok), [])
        self.assertIn("ขอบภาพ", rows({**ok, "me": [-0.1, 0.2, 0.2, 0.4]})[0])
        self.assertIn("บังกัน", rows({**ok, "me": [0.4, 0.2, 0.7, 0.4]})[0])
        self.assertIn("ซับทับหน้า", rows({**ok, "me": [0.1, 0.6, 0.4, 0.9]})[0])
        beside = {"a": [[13, {"me": [0.05, 0.6, 0.3, 0.9]}]]}
        self.assertEqual(self.found(text, seen=beside, wrap=plain_wrap, wide=lambda _t, _s: 100), [])  # fmt: skip
        two = text.replace("say: hello", "say: 'hi|much wider'")
        high = {"a": [[13, {"me": [0.05, 0.5, 0.3, 0.76]}]]}
        self.assertEqual(self.found(two, seen=high, wrap=plain_wrap, wide=lambda t, _s: 90 * len(t)), [])  # fmt: skip
        half = rows(ok, [0.5, 0.2, 1.2, 0.5])[0]
        self.assertTrue("Ann" in half and "จอขวา" in half, half)
        self.assertEqual(rows({**ok, "me": [-0.5, 0.2, -0.1, 0.4]}), [])  # not there
        out = [1.1, 0.2, 1.4, 0.4]
        self.assertEqual(rows({"me": out, "friend": out}), [])
        self.assertIn("ขอบภาพ", " ".join(rows({**ok, "me": [0.1, 0.9, 0.4, 1.1]})))

    def test_the_worst_comes_first_and_a_report_says_what_was_not_looked_at(self):
        text = checking.report([(checking.LOOK, "a", "x")])
        self.assertIn("ยังไม่ได้ตรวจจากภาพ", text)
        spec, data, _s = self.story(self.HEAD + "  a: {seconds: 1, hold: phone}\n  b: {seconds: 1, outfit: gym}\n")  # fmt: skip
        self.assertEqual([r[0] for r in checking.found(spec, data)], [checking.FIX, checking.LOOK])  # fmt: skip


class DraftTest(Base):
    def test_the_seconds_of_each_shot(self):
        spec, _d, _s = self.story("series: test\ncast: ann\nfps: 30\nshots: {a: {seconds: 1, say: hi}, b: {seconds: 2}}\n")  # fmt: skip
        text = sm.timing(spec)
        self.assertIn("3.0 s, 2 shots", text)
        self.assertRegex(text, r"b +1\.0 - +3\.0 +2\.0 s")
        lines = sm.slate(spec).splitlines()
        self.assertEqual(len(lines), 2)
        self.assertTrue(lines[1].startswith("Dialogue: 9,0:00:01.00,0:00:03.00,Big,{\\an2"), lines[1])  # fmt: skip

    def test_a_draft_holds_few_pictures_and_keeps_only_the_music_for_later(self):
        spec, _d, _s = self.story("series: test\ncast: ann\nfps: 30\nmusic: {make: calm}\nshots: {clips: {seconds: 1}, b: {seconds: 1, split: [wave, stand]}}\n")  # fmt: skip
        asked, out = {}, pathlib.Path(self.tmp.name, "v001")
        out.mkdir()

        def drawn(small, n, folder, _title, only):
            asked[n] = (small["samples"], only)
            for f in only:
                pathlib.Path(folder, f"{f:04d}.png").write_bytes(b"")
            return {n: [[f, {}] for f in only]}

        def music(_spec, _src, to):
            (to / "music.wav").write_bytes(b"x")
            return ["music.wav"], {}

        quiet = contextlib.redirect_stdout(io.StringIO())
        with mock.patch.object(sm, "drawn", drawn), mock.patch.object(sm, "make_music", music), mock.patch.object(ps, "ffmpeg"), \
                mock.patch.object(sm, "finish") as finish, mock.patch.object(sm, "captions", lambda *a: ""), quiet:  # fmt: skip
            seen = sm.animatic(spec, out, out, "p", -14, 0.5)
        self.assertEqual(asked, {"clips": (10, [1, 16]), "b": (10, [1, 16])})
        self.assertEqual(sorted(seen), ["b", "clips"])
        self.assertEqual(finish.call_args[0][3].name, "p_animatic.mp4")
        self.assertEqual(list(json.loads((out / "stickman.json").read_text())["parts"]), ["music"])  # fmt: skip


TWO = """
series: test
cast: [ann, bob]
fps: 30
shots:
  a: {seconds: 2, place: home, mood: sad}
  b: {place: {kind: park, time: day}, talk: [{who: ann, text: hello there, mood: happy}, {who: bob, text: and to you, mood: angry}]}
  c: {seconds: 2, place: {kind: park, time: day, weather: rain}}
  d: {seconds: 2, split: [{who: ann, do: wave, place: {is: home, time: night}}, {who: bob, do: stand, place: {kind: studio, color: "#112233"}}]}
"""


class ColorsTest(Base):
    def test_every_mood_and_place_has_a_name(self):
        self.assertEqual(set(colors.FEEL), set(moves.MOODS))
        self.assertEqual(set(colors.KIND), set(sm.PLACES))
        self.assertEqual(set(colors.TIME), set(sm.TIMES))
        self.assertEqual(set(colors.WEATHER) | {"none"}, set(sm.WEATHER))

    def test_a_picture_of_each_shot_and_of_each_line(self):
        spec, _d, _s = self.story(TWO)
        self.assertEqual([n for n, _f, _x in colors.moments(spec)], ["a", "b", "b", "c", "d"])  # fmt: skip
        self.assertEqual(colors.moments(spec)[0], ("a", 31, None))
        for n, f, _x in colors.moments(spec):
            self.assertTrue(1 <= f <= sm.frames_of(spec["shots"][n], 30))

    def test_moods_along_the_clip(self):
        spec, _d, _s = self.story(TWO)
        felt = colors.feelings(spec, sm.starts(spec)[0])
        self.assertEqual(felt["me"][0], (0, 2, "sad"))
        self.assertIn("angry", [m for _a, _b, m in felt["friend"]])
        self.assertAlmostEqual(colors.feeling(felt, 0, 2), colors.FEEL["sad"][1])
        self.assertEqual(colors.feeling(felt, 90, 91), 0)

    def test_places_once_each_with_the_light_they_are_used_in(self):
        spec, data, series = self.story(TWO)
        home, park, plain = colors.sets(spec, series)
        self.assertEqual((home["name"], home["about"], home["shots"]), ("home", "small", ["a", "d"]))  # fmt: skip
        self.assertEqual([p["time"] for p in home["used"] + home["more"]], ["day", "night", "dusk"])  # fmt: skip
        self.assertEqual((park["name"], len(park["used"]), [p["time"] for p in park["more"]]), ("สวน", 2, ["dusk", "night"]))  # fmt: skip
        self.assertFalse(any(p.get("weather") for p in park["more"]))
        self.assertEqual(plain["more"], [])
        for one in (home, park):  # a story that can be drawn
            shots = sm.read_story(colors.set_story(data, one), pathlib.Path("."))["shots"]  # fmt: skip
            self.assertEqual(len(shots), len(one["used"] + one["more"]))

    def test_colours(self):
        from PIL import Image

        im = Image.new("RGB", (100, 100), (200, 30, 30))
        im.paste((20, 40, 200), (0, 0, 100, 30))
        shades = colors.palette(im)
        self.assertAlmostEqual(sum(s for s, _c in shades), 1)
        self.assertAlmostEqual(shades[0][0], 0.7, places=1)
        self.assertEqual(colors.differ(shades, shades), 0)
        self.assertGreater(colors.differ(shades, [(1, (240, 240, 240))]), 40)

    def test_what_does_not_go_together_is_told(self):
        day, dark, mid = [(1, (200, 210, 200))], [(1, (30, 30, 50))], [(1, (120, 120, 120))]  # fmt: skip
        self.assertIn("a ไป b", colors.notes([("a", day, 1.4), ("b", day, -1.5)])[0])
        self.assertEqual(colors.notes([("a", day, 1.4), ("b", dark, -1.5), ("c", mid, 0.3)]), [])  # fmt: skip
        told = colors.notes([("a", day, -1.5), ("b", mid, 0), ("c", dark, 1.4)])
        self.assertEqual([x[:2] for x in told], ["a:", "c:"])
        self.assertIn("ทุกช็อตสว่าง", colors.notes([(n, day, 0) for n in "abc"])[0])

    def test_two_lines_at_once_have_a_picture_each(self):
        spec, _d, _s = self.story("series: test\ncast: [ann, bob]\nfps: 30\nshots: {a: {talk: [{who: ann, at: 0, seconds: 2, text: First}, {who: bob, at: 0.5, seconds: 1, text: Second}]}}\n")  # fmt: skip
        self.assertEqual([(f, x["text"]) for _n, f, x in colors.moments(spec)], [(31, "First"), (31, "Second")])  # fmt: skip

    def test_two_studios_are_told_apart(self):
        library.put(SERIES + '  red: {kind: studio, color: "#ff0000"}\n  blue: {kind: studio, color: "#0000ff"}\n')  # fmt: skip
        spec, _d, series = self.story("series: test\ncast: ann\nshots: {a: {seconds: 1, split: [{do: wave, place: red}, {do: stand, place: blue}]}}\n")  # fmt: skip
        self.assertEqual([(x["name"], x["used"][0]["folder"]) for x in colors.sets(spec, series)], [("red", "shot-a/left"), ("blue", "shot-a/right")])  # fmt: skip

    def test_both_halves_of_one_person_count(self):
        spec, _d, _s = self.story("series: test\ncast: ann\nshots: {a: {seconds: 2, split: [{who: ann, do: [{move: stand, mood: sad}, {move: wave, at: 1, mood: happy}]}, {who: ann, do: wave, mood: happy}]}}\n")  # fmt: skip
        self.assertEqual(colors.feelings(spec, {"a": 0})["me"], [(0, 1, "sad"), (1, 2, "happy"), (0, 2, "happy")])  # fmt: skip

    def test_a_very_high_sheet_can_be_kept(self):
        from PIL import Image

        dest = pathlib.Path(self.tmp.name, "high.jpg")
        colors.keep(Image.new("L", (20, 66000)), dest)
        with Image.open(dest) as im:
            self.assertEqual(im.height, 30000)

    def test_how_it_is_laid_out(self):
        self.assertEqual([colors.in_rows(n, True) for n in (2, 7, 8, 9, 14)], [4, 7, 5, 5, 7])  # fmt: skip
        self.assertEqual(colors.free([(0, 100, 50)], 10, 100, 40), 123)
        self.assertEqual(colors.free([(0, 100, 50)], 80, 100, 40), 100)

    def test_the_sheets_are_made_from_the_story_alone(self):
        from PIL import Image

        out = pathlib.Path(self.tmp.name, "v001")
        out.mkdir()

        def drawn(spec, n, folder, _title, only):
            for f in only:
                for part in ("left", "right", "") if spec["shots"][n].get("split") else ("",):  # fmt: skip
                    to = pathlib.Path(folder, part, f"{f:04d}.png")
                    to.parent.mkdir(exist_ok=True)
                    Image.new("RGB", sm.render_size(spec), (90, 140, 90)).save(to)

        spec, data, series = self.story(TWO + "outro: {title: bye, seconds: 1}\n")
        with mock.patch.object(sm, "drawn", drawn), contextlib.redirect_stdout(io.StringIO()):  # fmt: skip
            colors.make(spec, data, series, out, out, "p")
        self.assertEqual({p.name for p in out.iterdir()}, {"colors.jpg", "places.jpg", "colors.txt"})  # fmt: skip
        text = (out / "colors.txt").read_text(encoding="utf-8")
        self.assertIn("home: ช็อต a, d", text)
        self.assertIn("outro", text)


if __name__ == "__main__":
    unittest.main()
