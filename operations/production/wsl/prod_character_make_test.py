"""What is made of a character: the looks, the files of every kind, the link to stories, the drafts of an AI, the
check of the files, the tasks, the gallery and the commands. Blender and the language model are stood in for
(python3 prod_character_make_test.py); prod_character_e2e.py runs the real ones on WSL."""

import contextlib
import io
import json
import os
import pathlib
import tempfile
import unittest
import zipfile

TMP = tempfile.TemporaryDirectory()
os.environ["CHARACTER_ROOT"] = os.path.join(TMP.name, "lib")
os.environ["CHARACTER_BY"] = "tester"

import prod_character as cli  # noqa: E402
import prod_character_ai as ai  # noqa: E402
import prod_character_build as build  # noqa: E402
import prod_character_cast as cast  # noqa: E402
import prod_character_look as looks  # noqa: E402
import prod_character_page as page  # noqa: E402
import prod_character_rules as rules  # noqa: E402
import prod_character_store as cs  # noqa: E402
import prod_character_style as styles  # noqa: E402
import prod_character_terms as words  # noqa: E402
import prod_stickman as story  # noqa: E402
import prod_stickman_series as series  # noqa: E402
from PIL import Image, ImageDraw, ImageStat  # noqa: E402
from prod_character_terms import Wrong  # noqa: E402

SEEDS = cli.samples()


def fresh(seeded=True):
    s = cs.Store(tempfile.mkdtemp(dir=TMP.name))
    if seeded:
        cli.seed(s)
    return s


def glb(tree):
    j = json.dumps(tree).encode()
    j += b" " * (-len(j) % 4)
    return b"glTF" + (2).to_bytes(4, "little") + (20 + len(j)).to_bytes(4, "little") + len(j).to_bytes(4, "little") + b"JSON" + j  # fmt: skip


def drawn(job, out):
    """What Blender would give: a figure in the main colour on nothing."""
    look = job["look"]
    main = tuple(look["being"]["color"] if look.get("being") else look["skin"])
    out = pathlib.Path(out)
    for i, p in enumerate(job["pictures"]):
        w, h = p["size"]
        im = Image.new("RGBA", (w, h))
        d = ImageDraw.Draw(im)
        d.ellipse((w * 0.3, h * 0.1, w * 0.7, h * 0.45), fill=(*main, 255))
        d.rectangle((w * 0.38, h * 0.4, w * 0.62, h * 0.92 - i % 5), fill=(40, 90 + i % 90, 200, 255))  # fmt: skip
        im.save(out / f"{p['name']}.png")
        p["scale"] = 2.4
    told = {"pictures": job["pictures"]}
    if job["parts"]:
        Image.new("RGBA", (64, 64), (*main, 255)).save(out / "part_head.png")
        told["parts"] = {"size": [64, 64], "parts": [{"part": "head", "file": "part_head.png", "pivot": [32, 32], "parent": None, "depth": 0}]}  # fmt: skip
    if job["model"]:
        (out / "m.glb").write_bytes(glb({"meshes": [{"primitives": [{"targets": [{}]}]}], "skins": [{}]}))  # fmt: skip
        for n in ("texture_color.png", "texture_orm.png"):
            Image.new("RGB", (256, 256), main).save(out / n)
        (out / "rig.json").write_text("{}")
        told["model"] = {"file": "m.glb", "texture": {"color": "texture_color.png"}}
    return told


class Looks(unittest.TestCase):
    def test_every_sample_template_and_variant_can_be_drawn(self):
        s = fresh()
        self.assertEqual(len(s.search()), len(SEEDS["characters"]))
        for c in s.search():
            for v in (None, *c.get("variants", {})):
                with self.subTest(who=c["slug"], v=v):
                    self.assertTrue(looks.recipe(s.get(c["slug"], variant=v))["look"])
            for p in c.get("projects", []):
                looks.recipe(s.get(c["slug"], project=p["project"]))
        for n, t in SEEDS["templates"].items():
            with self.subTest(template=n):
                looks.recipe({**t["record"], "tags": words.tags(t["record"]["tags"])})
        # the samples try many kinds, styles and ways of making
        seen = s.facets()
        self.assertGreaterEqual((len(seen["species"]), len(seen["style"]), len(seen["method"])), (10, 9, 6))  # fmt: skip

    def test_every_species_style_and_structure_has_a_look(self):
        dims = words.terms()["dimensions"]
        for d in ("species", "structure"):
            for t in dims[d]["terms"]:
                with self.subTest(d=d, t=t):
                    looks.recipe({"tags": {d: [t], **({"species": ["monster"]} if d == "structure" else {})}})  # fmt: skip
        painted = rules.book()["made"]["style"]["painted"]
        for t in dims["style"]["terms"]:
            with self.subTest(style=t):
                self.assertNotEqual(t in looks.STYLES, t in painted)

    def test_every_finish_changes_the_picture(self):
        im = Image.new("RGBA", (200, 260))
        ImageDraw.Draw(im).ellipse((40, 30, 160, 230), fill=(230, 120, 40, 255))
        for t, (_s, _d, finish) in looks.STYLES.items():
            if finish and finish not in looks.SOLID:
                with self.subTest(style=t):
                    got = styles.apply(im, finish)
                    self.assertEqual(got.mode, "RGBA")
                    self.assertNotEqual(got.tobytes(), im.tobytes())


class Built(unittest.TestCase):
    def test_all_that_a_work_needs_is_made_once(self):
        s = fresh()
        for who, work in (("somjeed", "game-3d"), ("somjeed", "animation-2d"), ("gaew-kla", "game-2d"), ("yai-khao", "short"), ("root-old", "animation-2d"), ("mek-din", "stop-motion"), ("lung-tham", "webtoon")):  # fmt: skip
            with self.subTest(who=who, work=work):
                got = build.build(s, who, work=work, drawn=drawn)
                p = rules.progress(s, who, work=work)
                self.assertEqual((p["missing"], p["old_look"], got["skipped"]), ([], [], []))  # fmt: skip
                self.assertEqual(build.build(s, who, work=work, drawn=drawn)["made"], [])  # fmt: skip
        self.assertEqual(s.check(), [])
        for who in ("somjeed", "gaew-kla", "mek-din"):
            self.assertEqual(ai.check(s, who)["bad"], [])

    def test_sprites_say_where_every_frame_is(self):
        s = fresh()
        got = build.build(s, "gaew-kla", ["sprites"], drawn=drawn)["made"]
        a = {x["label"]: x for x in got}
        plan = json.loads(pathlib.Path(a["atlas"]["path"]).read_text("utf-8"))
        with Image.open(a["sheet"]["path"]) as im:
            self.assertEqual((im.width, im.height), (plan["meta"]["size"]["w"], plan["meta"]["size"]["h"]))  # fmt: skip
        self.assertEqual(plan["meta"]["image"], a["sheet"]["name"])
        clay = {x["label"]: x for x in build.build(s, "gaew-kla", ["sprites"], finish="clay", drawn=drawn)["made"]}  # fmt: skip
        plan2 = json.loads(pathlib.Path(clay["clay-atlas"]["path"]).read_text("utf-8"))  # fmt: skip
        self.assertEqual(plan2["meta"]["image"], clay["clay-sheet"]["name"])
        self.assertEqual(ai.check(s, "gaew-kla")["bad"], [])
        with Image.open(a["sheet"]["path"]) as im:
            im.rotate(180).save(pathlib.Path(TMP.name, "s.png"))
        s.add("gaew-kla", "sprites", pathlib.Path(TMP.name, "s.png"), label="sheet", source={"tool": build.TOOL})  # fmt: skip
        self.assertIn("not the newest sheet", " ".join(ai.check(s, "gaew-kla")["bad"]))
        self.assertEqual([t["name"] for t in plan["meta"]["frameTags"]], ["idle", "walk", "run", "jump", "action"])  # fmt: skip
        self.assertEqual(plan["meta"]["frameTags"][-1]["to"], len(plan["frames"]) - 1)

    def test_a_new_look_makes_new_versions_and_a_variant_stands_beside(self):
        s = fresh()
        first = build.build(s, "somjeed", ["concept"], drawn=drawn)["made"][0]
        kid = build.build(s, "somjeed", ["concept"], "kid", drawn=drawn)["made"][0]
        clay = build.build(s, "somjeed", ["concept"], finish="clay", drawn=drawn)["made"][0]  # fmt: skip
        self.assertEqual((kid["variant"], clay["label"], len({first["asset"], kid["asset"], clay["asset"]})), ("kid", "clay", 3))  # fmt: skip
        s.edit("somjeed", {"look": {"being": {"color": "#2255aa"}}, "palette": {"fur": "#2255aa"}})  # fmt: skip
        self.assertIn("concept", rules.progress(s, "somjeed")["old_look"])
        again = build.build(s, "somjeed", ["concept"], drawn=drawn)["made"][0]
        self.assertEqual((again["asset"], again["version"]), (first["asset"], 2))
        self.assertNotIn("concept", rules.progress(s, "somjeed")["old_look"])
        self.assertTrue(pathlib.Path(s.asset(first["asset"], 1)["path"]).is_file())

    def test_what_changes_while_it_is_drawn_makes_the_picture_old(self):
        s = fresh()

        def slow(job, out):
            s.edit("somjeed", {"palette": {"fur": "#2255aa"}})
            return drawn(job, out)

        build.build(s, "somjeed", ["concept"], drawn=slow)
        self.assertIn("concept", rules.progress(s, "somjeed")["old_look"])

    def test_a_face_that_does_not_move_has_no_blend_shapes(self):
        s = fresh()

        def stiff(job, out):
            told = drawn(job, out)
            told["model"]["blend_shapes"] = {"happy": 0.0}
            return told

        got = build.build(s, "somjeed", ["blend_shapes"], drawn=stiff)
        self.assertEqual((got["made"], got["skipped"]), ([], [("blend_shapes", "nothing in its face moves")]))  # fmt: skip

    def test_wrong_words_are_said(self):
        s = fresh()
        with self.assertRaisesRegex(Wrong, "no kind of file"):
            build.build(s, "somjeed", ["hat"], drawn=drawn)
        got = build.build(s, "mek-din", ["hands"], drawn=drawn)
        self.assertEqual((got["made"], got["skipped"]), ([], [("hands", "it has no hands")]))  # fmt: skip

    def test_thai_lines_do_not_begin_with_a_mark(self):
        d = ImageDraw.Draw(Image.new("RGB", (9, 9)))
        for line in build.wrapped(d, "ที่นี่มีผู้ใหญ่บ้านเก่าอยู่ริมน้ำ" * 6, build.font(26), 160):
            self.assertNotIn(line[0], "ัิีึืฺุู็่้๊๋์ํ")


class InStories(unittest.TestCase):
    def setUp(self):
        os.environ["CHARACTER_ROOT"] = tempfile.mkdtemp(dir=TMP.name)
        self.s = cs.Store()
        cli.seed(self.s)

    def read(self, data):
        return story.read_story(series.expand(data)[0], pathlib.Path(TMP.name))

    def test_who_is_in_the_library_is_in_a_story(self):
        spec = self.read({"character": {"from": "phan"}, "friend": {"from": "somjeed", "variant": "rain"}, "third": {"from": "thao-fun"}, "shots": {
            "a": {"seconds": 2, "do": "wave"},
            "b": {"seconds": 3, "morph": {"into": {"from": "phan", "variant": "wolf"}, "at": 1}},
            "c": {"seconds": 3, "morph": {"from": "yai-khao"}}}})  # fmt: skip
        self.assertEqual(spec["style"], "chibi")
        self.assertNotIn("being", spec["character"])
        self.assertEqual((spec["friend"]["being"]["color"], spec["third"]["being"]["under"]), ([232, 121, 43], "quad"))  # fmt: skip
        self.assertEqual([r[0] for r in cast.USED], ["phan", "somjeed", "thao-fun", "yai-khao"][:3] + ["phan", "yai-khao"])  # fmt: skip

    def test_a_person_of_a_series_too(self):
        got = series.person({"name": "ส้ม", "tag_color": "#112233", "look": {"from": "somjeed"}})  # fmt: skip
        self.assertEqual((got["being"]["kind"], got["tag"]["text"]), ("fox", "ส้ม"))

    def test_nobody_there_is_said(self):
        for data, said in (({"character": {"from": "nobody"}}, "no character"), ({"character": {"from": "somjeed", "variant": "x"}}, "no variant")):  # fmt: skip
            with self.assertRaisesRegex(SystemExit, said):
                series.expand({**data, "shots": {"a": {"seconds": 1}}})

    def test_the_library_hears_of_the_clip(self):
        self.read({"character": {"from": "phan"}, "shots": {"a": {"seconds": 1}}})
        cast.remember("New Clip_1", "v001")
        cast.remember("New Clip_1", "v002")
        self.assertEqual([c["slug"] for c in self.s.search(project="new-clip-1")], ["phan"])  # fmt: skip
        self.assertEqual([e["detail"]["clip"] for e in self.s.events("phan") if e["what"] == "in a clip"], ["v002", "v001"])  # fmt: skip

    def test_the_renderer_tells_this_library(self):
        self.assertIs(story.roster, cast)

    def test_a_story_without_them_is_left_as_it_is(self):
        data = {"character": {"skin": "#ffffff"}, "shots": {"a": {"seconds": 1}}}
        self.assertEqual((cast.bring(data), cast.USED), (data, []))

    def test_what_frightens_is_only_there_when_asked_for(self):
        import prod_stickman_being as beings

        def read(v):
            return beings.read(v, "x", story.fail, story.ps.colour)

        new = {"eyes", "maw", "eye_color", *beings.SPANS}
        for kind in beings.KINDS:  # else the key of every old shot would change
            self.assertFalse(new & set(read({"kind": kind})), kind)
        got = read({"kind": "ghost", "eyes": "glow", "eye_color": "#ff0000", "maw": "ripped", "limbs": 1.4})  # fmt: skip
        self.assertEqual((got["eye_color"], got["limbs"]), ([255, 0, 0], 1.4))
        self.assertEqual(beings.scary(got), ["eyes", "limbs", "maw"])
        masked = read({"kind": "human", "extra": ["mask"], "eyes": "glow"})
        self.assertEqual((masked["eyes"], masked["maw"]), ("none", "none"))
        for wrong in ({"eyes": "red"}, {"maw": 3}, {"limbs": 9}, {"thin": True}, {"eye_color": "#ff0000"}):  # fmt: skip
            with self.assertRaises(SystemExit):
                read({"kind": "ghost", **wrong})

    def test_the_villains_frighten(self):
        s = self.s
        self.assertEqual(len(s.collections()["villains"]), 6)
        for who in s.collections()["villains"]:
            c = s.get(who)
            self.assertTrue(looks.dark(c), who)
            self.assertTrue(looks.given(c)["being"], who)
            self.assertEqual(looks.mood_of(c), "evil")
        self.assertFalse(looks.dark(s.get("somjeed")))
        self.assertEqual(looks.mood_of(s.get("somjeed")), "happy")

    def test_what_frightens_needs_the_big_head(self):
        shots = {"s01": {"seconds": 1, "do": "lurk"}}
        him = {"being": {"kind": "ghost", "maw": "ripped"}}
        with self.assertRaises(SystemExit):
            story.read_story({"character": him, "shots": shots}, pathlib.Path(TMP.name))
        got = story.read_story({"style": "chibi", "character": him, "shots": shots}, pathlib.Path(TMP.name))  # fmt: skip
        self.assertEqual(got["character"]["being"]["maw"], "ripped")
        later = {"s01": {"seconds": 3, "do": "stand", "morph": {"into": him}}}
        with self.assertRaises(SystemExit):
            story.read_story({"style": "round", "character": {"being": "ghost"}, "shots": later}, pathlib.Path(TMP.name))  # fmt: skip
        story.read_story({"style": "chibi", "character": {"being": "ghost"}, "shots": later}, pathlib.Path(TMP.name))  # fmt: skip
        c = self.s.get("nang-ro")
        for wrong in ({"mood": ["evil"]}, {"style": "round"}, {"style": "round", "being": {"kind": "ghost", "extra": 5}}):  # fmt: skip
            with self.assertRaises(Wrong):
                bad = {**c, "look": {**c["look"], **wrong}}
                looks.recipe(bad)
                looks.mood_of(bad)
        self.assertFalse(rules.traits(self.s.get("nai-yim"))["face"])
        self.assertTrue(rules.traits(c)["face"])
        self.assertEqual(got["shots"]["s01"]["do"][0]["mood"], "evil")

    def test_the_skin_of_a_being_can_be_another_one(self):
        os.environ["CHARACTER_ROOT"] = str(fresh().root)
        try:
            plain = cast.look({"from": "somjeed"}, "character")
            white = cast.look({"from": "somjeed", "skin": "#ffffff"}, "character")
        finally:
            os.environ["CHARACTER_ROOT"] = os.path.join(TMP.name, "lib")
        read = [story.read_look(x, "character", "#ffdcb8", "none", "none") for x in (plain, white)]  # fmt: skip
        self.assertEqual(read[1]["being"]["color"], [255, 255, 255])
        self.assertNotEqual(read[0]["being"]["color"], [255, 255, 255])


ANSWER = {
    "name": "มะลิ", "name_en": "Mali Bot", "about": "หุ่นยนต์รดน้ำต้นไม้", "goals": "ปลูกสวน", "strengths": ["อดทน", 3], "nose": "big",
    "tags": {"role": ["Protagonist"], "species": ["robot", "zorg"], "personality": ["ใจเย็น"], "alignment": ["lawful-good", "chaotic-evil"], "shape": "circle"},
    "being": "robot", "outfit": "spacesuit", "palette": {"main": "#88AA99", "accent": "red"}, "height_cm": 90, "voice": "เสียงนุ่ม",
}  # fmt: skip


class Helper(unittest.TestCase):
    def test_a_draft_keeps_only_what_the_library_knows(self):
        asked = []

        def say(prompt):
            asked.append(prompt)
            return "no" if len(asked) == 1 else "Sure:\n" + json.dumps(ANSWER, ensure_ascii=False)  # fmt: skip

        got, odd = ai.draft("หุ่นยนต์รดน้ำต้นไม้ในคอนโด ใจเย็น", say)
        self.assertEqual(len(asked), 2)
        self.assertIn("lawful-good", asked[0])
        self.assertEqual(got["tags"], {"role": ["protagonist"], "species": ["robot"], "personality": ["calm"], "alignment": ["lawful-good"], "shape": ["circle"]})  # fmt: skip
        self.assertEqual((got["goals"], got["strengths"], got["look"]["being"]), (["ปลูกสวน"], ["อดทน"], {"kind": "robot", "color": "#88aa99"}))  # fmt: skip
        self.assertEqual(odd, ["species: zorg"])
        c = fresh(False).create(got)
        self.assertEqual((c["slug"], c["status"], c["rights"]["commercial"], c["rights"]["ai"]["used"]), ("mali-bot", "draft", "ask", True))  # fmt: skip
        with self.assertRaisesRegex(Wrong, "no character"):
            ai.draft("อะไรก็ได้ที่น่ารักมากๆ", lambda _p: "{broken")
        with self.assertRaisesRegex(Wrong, "10 to 5000"):
            ai.draft("x", say)

    def test_an_answer_with_a_slip_is_read(self):
        whole = json.dumps(ANSWER, ensure_ascii=False, indent=1)
        self.assertEqual(ai.json_in(whole), ANSWER)
        slips = {
            "a quote is missing": whole.replace('"goals": "ปลูกสวน"', '"goals": "ปลูกสวน'),
            "a comma is missing": whole.replace('"nose": "big",', '"nose": "big"'),
            "a comma too many": whole.replace('"อดทน",\n  3', '"อดทน",\n  3,'),
            "quotes in a text": whole.replace("รดน้ำต้นไม้", 'รด"น้ำ"ต้นไม้'),
        }  # fmt: skip
        for what, text in slips.items():
            with self.subTest(what):
                self.assertNotEqual(text, whole)
                got = ai.json_in(text)
                self.assertEqual((got["name"], got["being"], got["height_cm"]), ("มะลิ", "robot", 90))  # fmt: skip
        self.assertEqual((ai.json_in("nothing"), ai.json_in("{")), ({}, {}))

    def test_a_draft_can_be_drawn_here(self):
        got = ai.cleaned({**ANSWER, "being": "lobster", "tags": {"style": ["realistic"]}}, "a shy lobster")[0]  # fmt: skip
        self.assertEqual((got["look"]["being"]["kind"], got["tags"]["style"]), ("crab", ["cartoon"]))  # fmt: skip
        got = ai.cleaned({**ANSWER, "tags": {"style": ["realistic"]}}, "a realistic robot")[0]  # fmt: skip
        self.assertEqual(got["tags"]["style"], ["realistic"])

    def test_tags_from_the_texts(self):
        got = ai.tag_ideas({"name": "x", "about": "a brave wizard and a robot", "tags": {"species": ["human"]}, "look": {"being": {"kind": "dragon", "under": "quad"}}})  # fmt: skip
        self.assertEqual((got["species"], got["occupation"]), (["robot"], ["wizard"]))
        self.assertIn("structure", got)

    def test_other_looks_are_the_same_every_time_and_can_be_drawn(self):
        s = fresh()
        for who in ("somjeed", "lung-tham", "mek-din"):
            c = s.get(who)
            got = ai.ideas(c, 4)
            self.assertEqual(got, ai.ideas(c, 4))
            s.edit(who, {"variants": got})
            seen = {json.dumps(looks.recipe(s.get(who, variant=v))["look"], sort_keys=True) for v in got}  # fmt: skip
            self.assertEqual(len(seen), 4)

    def test_a_picture_that_does_not_fit_is_named(self):
        s = fresh()
        build.build(s, "mek-din", ["turnaround", "concept"], drawn=drawn)
        self.assertEqual(ai.check(s, "mek-din")["bad"], [])

        def picture(name, color, wide=0.4):
            p = pathlib.Path(TMP.name, name)
            im = Image.new("RGB", (400, 500), "white")
            ImageDraw.Draw(im).ellipse((200 - 200 * wide, 40, 200 + 200 * wide, 460), fill=color)  # fmt: skip
            im.save(p)
            return p

        s.add("mek-din", "other", picture("good.png", "#79c2d0"), label="good", source={"tool": "gen"})  # fmt: skip
        self.assertEqual(ai.check(s, "mek-din")["bad"], [])
        s.add("mek-din", "other", picture("red.png", "#d02010"), label="red", source={"tool": "gen"})  # fmt: skip
        s.add("mek-din", "turnaround", picture("wide.png", "#79c2d0", 0.98), label="hand", source={"tool": "gen"})  # fmt: skip
        bad = " ".join(ai.check(s, "mek-din")["bad"])
        self.assertIn("other_red", bad)
        self.assertIn("not in the palette", bad)
        self.assertIn("proportions differ", bad)
        step = next(x for x in rules.progress(s, "mek-din")["steps"] if x["id"] == "validate")  # fmt: skip
        self.assertEqual((step["state"], len(step["open"])), ("open", 2))

    def test_a_picture_of_a_project_is_held_against_its_look_there(self):
        s = fresh()
        s.place("project", "blue-one")
        s.join("somjeed", "blue-one", look={"being": {"color": "#2040d0"}})
        p = pathlib.Path(TMP.name, "blue.png")
        im = Image.new("RGB", (400, 500), "white")
        ImageDraw.Draw(im).ellipse((60, 40, 340, 460), fill="#2040d0")
        im.save(p)
        s.add("somjeed", "concept", p, project="blue-one", source={"tool": "gen"})
        self.assertEqual(ai.check(s, "somjeed")["bad"], [])
        s.leave("somjeed", "blue-one")
        self.assertEqual(ai.check(s, "somjeed")["bad"], [])

    def test_a_white_ghost_stays_white(self):
        im = Image.new("RGBA", (240, 400), (0, 0, 0, 0))
        im.paste((230, 236, 245, 255), (40, 40, 200, 360))
        got = ImageStat.Stat(
            styles.horror(im).convert("RGB").crop((80, 80, 160, 320))
        ).mean
        self.assertGreater(min(got), 140)  # it was 90, and green
        self.assertLess(max(got) - min(got), 25)

    def test_an_imported_side_is_held_against_the_drawn_one(self):
        s = fresh()
        p = pathlib.Path(TMP.name, "flat.png")
        im = Image.new("RGB", (400, 500), "white")
        ImageDraw.Draw(im).ellipse((10, 200, 390, 300), fill="#79c2d0")
        im.save(p)
        build.build(s, "mek-din", ["turnaround"], drawn=drawn)
        s.add("mek-din", "turnaround", p, label="side", source={"tool": "gen"})
        self.assertIn("proportions differ", " ".join(ai.check(s, "mek-din")["bad"]))

    def test_broken_files_are_named(self):
        s = fresh()
        d = pathlib.Path(tempfile.mkdtemp(dir=TMP.name))
        (d / "a.glb").write_bytes(b"glTFxxxxxxxxxxxxxxxxxxxxxxx")
        (d / "b.glb").write_bytes(glb({"meshes": [{"primitives": [{}]}]}))
        (d / "c.zip").write_bytes(b"PK")
        for k, f in (("model3d", "a.glb"), ("blend_shapes", "b.glb"), ("texture", "c.zip")):  # fmt: skip
            s.add("tor-49", k, d / f)
        bad = ai.check(s, "tor-49")["bad"]
        self.assertEqual(len(bad), 3, bad)
        for frames, wrong in (([{"frame": {"x": 0, "y": 0, "w": 9, "h": 9}}], 0), ([{"frame": {"x": 0, "y": 0, "w": 99, "h": 9}}], 1), ([7], 1)):  # fmt: skip
            (d / "a.json").write_text(json.dumps({"frames": frames, "meta": {"size": {"w": 9, "h": 9}}}))  # fmt: skip
            s.add("tor-49", "sprites", d / "a.json")
            self.assertEqual(len(ai.check(s, "tor-49")["bad"]), 3 + wrong, frames)
        self.assertIn("no blend shapes", " ".join(bad))

    def test_tasks_follow_the_steps(self):
        class Service:
            def __init__(self):
                self.rows = {}

            def find_external(self, source, key):
                return self.rows.get(key)

            def upsert_external(self, source, key, body):
                old = self.rows.get(key)
                self.rows[key] = {**body, "id": old["id"] if old else len(self.rows) + 1, "status": body.get("status", old["status"] if old else "todo")}  # fmt: skip
                return "updated" if old else "created", self.rows[key]["id"]

            def complete(self, n):
                next(r for r in self.rows.values() if r["id"] == n)["status"] = "done"

        s, t = fresh(), Service()
        plan = ai.tasks(s, "khao-pan", work="comics", service=t)
        self.assertEqual((t.rows, {r["do"] for r in plan}), ({}, {"make", "nothing"}))
        ai.tasks(s, "khao-pan", work="comics", goal="22", send=True, service=t)
        n = len(t.rows)
        self.assertIn("goal:22", t.rows["khao-pan.+comics.concept"]["tags"])
        build.build(s, "khao-pan", work="comics", drawn=drawn)
        ai.tasks(s, "khao-pan", work="comics", send=True, service=t)
        self.assertEqual((len(t.rows), t.rows["khao-pan.+comics.concept"]["status"], t.rows["khao-pan.+comics.design_review"]["status"]), (n, "done", "todo"))  # fmt: skip
        s.edit("khao-pan", {"palette": {"main": "#123456"}})
        ai.tasks(s, "khao-pan", work="comics", send=True, service=t)
        self.assertEqual(t.rows["khao-pan.+comics.concept"]["status"], "todo")
        # another kind of work has tasks of its own and leaves these alone
        ai.tasks(s, "khao-pan", work="game-3d", send=True, service=t)
        rig = t.rows["khao-pan.+game-3d.rig"]
        before = {k: r["status"] for k, r in t.rows.items()}
        ai.tasks(s, "khao-pan", work="comics", send=True, service=t)
        self.assertEqual((rig["status"], {k: r["status"] for k, r in t.rows.items()}), ("todo", before))  # fmt: skip


class Commands(unittest.TestCase):
    def setUp(self):
        self.root = os.environ["CHARACTER_ROOT"] = tempfile.mkdtemp(dir=TMP.name)

    def run_(self, *argv, code=0):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            self.assertEqual(cli.main(list(argv)), code, (argv, err.getvalue()))
        return out.getvalue() + err.getvalue()

    def test_from_a_template_to_a_pack(self):
        f = pathlib.Path(self.root, "in.yaml")
        f.write_text("name: ถ้วยฟู\nname_en: Thuay Fu\nabout: ถ้วยขนม\n", "utf-8")
        self.assertIn("thuay-fu", self.run_("new", str(f), "--template", "mascot"))
        self.assertIn("mascot", self.run_("get", "thuay-fu"))
        f.write_text("about: ถ้วยขนมใจดี\n", "utf-8")
        self.run_("edit", "thuay-fu", str(f), "--if-version", "1", "--note", "kinder")
        self.assertIn("read it again", self.run_("edit", "thuay-fu", str(f), "--if-version", "1", code=2))  # fmt: skip
        self.assertIn("kinder", self.run_("history", "thuay-fu"))
        self.run_("project", "shop", "--work", "short")
        self.run_("join", "thuay-fu", "shop", "--role", "hero")
        self.assertIn("thuay-fu", self.run_("list", "--project", "shop", "--tag", "role=hero"))  # fmt: skip
        self.assertIn("thuay-fu", self.run_("list", "ขนมใจดี", "--tag", "มาสคอต"))
        self.assertEqual(json.loads(self.run_("list", "ไม่มีหรอก", "--json")), [])
        pic = pathlib.Path(self.root, "p.png")
        Image.new("RGB", (300, 300), "#ffb74d").save(pic)
        self.run_("add", "thuay-fu", "concept", str(pic), "--made-by", "owner", "--licence", "own work", "--commercial", "yes")  # fmt: skip
        self.run_("review", "thuay-fu", "concept", "approved")
        self.assertIn("say what", self.run_("review", "thuay-fu", "concept", "changes", code=2))  # fmt: skip
        self.assertIn("rights.owner", self.run_("export", "thuay-fu", "--project", "shop"))  # fmt: skip
        there = pathlib.Path(self.root, "export/thuay-fu_shop")
        self.assertTrue({"RIGHTS.md", "character.yaml", "files.json"} < {p.name for p in there.iterdir()})  # fmt: skip
        # what was rejected is not in the folder any more, and nobody else's folder is touched
        Image.new("RGB", (300, 300), "#224466").save(pic)
        self.run_("add", "thuay-fu", "poses", str(pic))
        s = cs.Store()
        gone = next(a for a in s.assets("thuay-fu") if a["kind"] == "concept")
        self.run_("export", "thuay-fu", "--project", "shop")
        self.assertTrue((there / gone["name"]).is_file())
        self.run_("review", "thuay-fu", "file", str(gone["asset"]), "rejected", "no")
        self.run_("export", "thuay-fu", "--project", "shop")
        self.assertFalse((there / gone["name"]).exists())
        (there / "notes.txt").write_text("mine")
        self.run_("export", "thuay-fu", "--project", "shop")
        self.assertEqual((there / "notes.txt").read_text(), "mine")
        self.assertEqual([p.name for p in there.parent.iterdir()], ["thuay-fu_shop"])
        mine = pathlib.Path(self.root, "mine/thuay-fu")
        mine.mkdir(parents=True)
        (mine / "note.txt").write_text("x")
        self.assertIn("something else", self.run_("export", "thuay-fu", "--to", str(mine.parent), code=2))  # fmt: skip
        self.assertTrue((mine / "note.txt").is_file())
        # a kind of work that there is not is not written down
        self.assertIn("--work", self.run_("project", "shop", "--work", "typo", code=2))
        self.assertIn("--work", self.run_("join", "thuay-fu", "shop", "--work", "typo", code=2))  # fmt: skip
        self.assertEqual(s.places("project")[0]["work"], "short")
        self.run_("pack", "thuay-fu")
        with zipfile.ZipFile(pathlib.Path(self.root, "export/thuay-fu.zip")) as z:
            self.assertIn("pack.json", z.namelist())
        self.assertIn("whole", self.run_("health"))
        for wrong in (["restore", "thuay-fu", "v2"], ["share", "x", "thuay-fu"], ["review", "thuay-fu", "file", "x.png", "approved"], ["show"], ["list", "--nose", "x"], ["nothing"], ["show", "nobody"], ["new", "/none"]):  # fmt: skip
            self.assertIn("character:", self.run_(*wrong, code=2))

    def test_an_ai_does_not_say_what_may_be_sold(self):
        f = pathlib.Path(self.root, "in.yaml")
        os.environ["CHARACTER_BY"] = "ai-mcp"
        try:
            f.write_text("name: Dot\nrights: {commercial: yes}\n", "utf-8")
            self.assertIn("a person", self.run_("new", str(f), code=2))
            f.write_text("name: Dot\nrights: {commercial: ask, owner: x}\n", "utf-8")
            self.run_("new", str(f))
            for r in ("{commercial: yes}", "{third_party: null}", "null"):
                f.write_text(f"rights: {r}\n", "utf-8")
                self.assertIn("a person", self.run_("edit", "dot", str(f), code=2))
            f.write_text("about: x\n", "utf-8")
            self.run_("edit", "dot", str(f))
        finally:
            os.environ["CHARACTER_BY"] = "tester"
        f.write_text("rights: {commercial: yes}\n", "utf-8")
        self.run_("edit", "dot", str(f))
        self.assertEqual(cs.Store().get("dot")["rights"]["commercial"], "yes")

    def test_samples_words_and_page(self):
        self.assertIn("--yes", self.run_("samples"))
        self.run_("samples", "--yes")
        self.assertIn("none, all", self.run_("samples", "--yes"))
        for what in ("terms", "kinds", "works", "templates", "projects", "collections", "twins", "events"):  # fmt: skip
            self.run_(what)
        s = cs.Store()
        build.build(s, "somjeed", ["concept", "model3d", "anim_idle"], drawn=drawn)
        got = page.make(s, pathlib.Path(self.root, "page"))
        text = pathlib.Path(got["file"]).read_text("utf-8")
        self.assertEqual(got["characters"], len(SEEDS["characters"]))
        self.assertIn("ส้มจี๊ด", text)
        self.assertNotIn("__DATA__", text)
        f = pathlib.Path(self.root, "page/f")
        self.assertEqual(len(list(f.iterdir())), 4)
        (f / "holiday.jpg").write_text("not ours")
        s.review("somjeed", "file", "rejected", "x", next(a["asset"] for a in s.assets("somjeed") if a["kind"] == "model3d"))  # fmt: skip
        page.make(s, pathlib.Path(self.root, "page"))
        self.assertTrue((f / "holiday.jpg").is_file())
        # every reason that a step waits is said in Thai
        for c in s.search():
            for w in [x["project"] for x in c.get("projects", [])] or [None]:
                for step in page.rules.progress(s, c["slug"], w)["steps"]:
                    for o in step["open"]:
                        self.assertRegex(page.thai(o, rules.book()["kinds"]), "[ก-๙]", o)  # fmt: skip

    def test_the_dictionary_in_the_repository_is_of_these_words(self):
        file = pathlib.Path(__file__).resolve().parent.parent / "CHARACTERS-DATA.md"
        self.assertEqual(file.read_text("utf-8"), cli.dictionary() + "\n", "run: prod_character.py dictionary > CHARACTERS-DATA.md")  # fmt: skip

    def test_the_job(self):
        cli.seed(cs.Store())
        real, build.pictures = build.pictures, drawn
        was, build.build.__defaults__ = build.build.__defaults__, tuple(drawn if d is real else d for d in build.build.__defaults__)  # fmt: skip
        try:
            out = pathlib.Path(self.root, "out")
            with contextlib.redirect_stdout(io.StringIO()) as said:
                cli._job(cs.Store(), pathlib.Path(self.root), out_(out), {"CHARACTER": "phan", "WORK": "webtoon"})  # fmt: skip
                cli._job(cs.Store(), pathlib.Path(self.root), out, {"CHARACTER": "phan", "IDEAS": "2"})  # fmt: skip
            self.assertIn("missing: none", said.getvalue())
            self.assertTrue((out / "phan_idea-1_concept_v001.png").is_file())
            with self.assertRaisesRegex(Wrong, "brief.txt"):
                cli._job(cs.Store(), pathlib.Path(self.root), out, {})
        finally:
            build.pictures, build.build.__defaults__ = real, was


def out_(p):
    p.mkdir()
    return p


if __name__ == "__main__":
    unittest.main()
