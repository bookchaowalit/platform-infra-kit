"""The character library: words, records, versions, files, rules and packs (python3 prod_character_test.py)."""

import json
import os
import pathlib
import sqlite3
import tempfile
import threading
import unittest

TMP = tempfile.TemporaryDirectory()
os.environ["CHARACTER_ROOT"] = TMP.name
os.environ["CHARACTER_BY"] = "tester"

import prod_character_rules as rules  # noqa: E402
import prod_character_store as cs  # noqa: E402
import prod_character_terms as words  # noqa: E402
from prod_character_terms import Wrong  # noqa: E402

FOX = {
    "name": "จิ้งจอกส้ม", "name_en": "Amber Fox", "about": "จิ้งจอกนักสำรวจ",
    "tags": {"species": ["anthropomorphic"], "structure": "bipedal", "voice": "high-voice", "role": ["hero", "มังงะ"][:1]},
    "palette": {"fur": "#E07A2A"}, "look": {"species": "fox", "hair": "none"}, "anatomy": {"height_cm": 120},
}  # fmt: skip


def fresh():
    return cs.Store(tempfile.mkdtemp(dir=TMP.name))


def png(name, color=(200, 80, 40), box=(8, 8, 40, 56)):
    from PIL import Image, ImageDraw

    p = pathlib.Path(tempfile.mkdtemp(dir=TMP.name), name)
    im = Image.new("RGB", (64, 64), "white")
    ImageDraw.Draw(im).rectangle(box, fill=color)
    im.save(p)
    return p


# The owner's list, dimension by dimension, as it was asked for.
ASKED = {
    "role": "Protagonist, Deuteragonist, Tritagonist, Antagonist, Hero, Villain, Anti-Hero, Anti-Villain, Supporting Character, Sidekick, Mentor, Rival, Love Interest, Foil, Confidant, Comic Relief, Trickster, Guardian, Herald, Catalyst, Narrator, False Protagonist, Background, Cameo, Ensemble",
    "species": "Human, Superhuman, Mutant, Humanoid, Animal, Anthropomorphic, Beastfolk, Hybrid, Mythological Creature, Monster, Dragon, Demon, Angel, Deity, Ghost, Spirit, Undead, Vampire, Werewolf, Elemental, Robot, Android, Cyborg, AI, Alien, Clone, Living Object, Living Plant, Living Food, Mascot, Abstract Entity, Energy Being, Personification, Elf, Dwarf, Orc, Giant, Fairy, Domestic Animal, Wild Animal, Aquatic Creature, Insect, Prehistoric Creature, Zombie, Skeleton, Bioengineered Creature, Nanotech Entity, Living Vehicle, Shape Character",
    "style": "Realistic, Hyperrealistic, Semi-Realistic, Anime, Manga, Cartoon, Comic, Webtoon, Chibi, Caricature, Stylized 3D, Low Poly, Pixel Art, Voxel, Cel-Shaded, Clay, Puppet, Paper Cutout, Flat Design, Stick Figure, Rubber Hose, Silhouette, Abstract, Surrealist, Experimental, Super Deformed, Cartoon Realism, Felt, Line Art, Horror Stylized",
    "shape": "Circle, Square, Triangle, Organic, Geometric, Angular, Curved, Mixed",
    "body": "Slim, Average, Athletic, Muscular, Heavyset, Stocky, Petite, Tall, Short, Elongated, Exaggerated, Amorphous",
    "structure": "Bipedal, Quadrupedal, Hexapedal, Multipedal, Winged, Serpentine, Tentacled, Floating, Modular, Shapeshifter",
    "age": "Infant, Toddler, Child, Preteen, Teenager, Young Adult, Adult, Middle-aged, Elderly, Ancient, Ageless, Immortal",
    "archetype": "Innocent, Everyman, Hero, Caregiver, Explorer, Rebel, Lover, Creator, Jester, Sage, Magician, Ruler",
    "personality": "Introvert, Extrovert, Ambivert, Calm, Sensitive, Hot-headed, Cheerful, Genius, Logical, Curious, Naive, Compassionate, Selfish, Honest, Deceptive, Dominant, Assertive, Passive, Cooperative, Confident, Timid, Anxious, Fearless, Serious, Playful, Lazy, Energetic, Ruthless, Manipulative, Obsessive, Cynical, Reckless, Impulsive, Unpredictable, Reserved, Secretive, Enigmatic",
    "alignment": "Lawful Good, Neutral Good, Chaotic Good, Lawful Neutral, True Neutral, Chaotic Neutral, Lawful Evil, Neutral Evil, Chaotic Evil",
    "occupation": "Civilian, Military, Law Enforcement, Medical, Science, Technology, Business, Art, Royalty, Religious, Fantasy, Adventure, Criminal, Science Fiction, Sports",
    "development": "Dynamic, Static, Round, Flat, Stock, Positive Arc, Negative Arc, Flat Arc, Redemption, Corruption, Fall, Transformation",
    "method": "Traditional 2D, Digital 2D, Cutout, Skeletal, 3D, Cel-Shaded, Clay, Puppet, Stop Motion, Paper Cutout, Pixel Animation, Rotoscope, Motion Capture, Performance Capture, Procedural, Live2D, Hybrid",
}  # fmt: skip
FIELDS = "name about biography backstory motivation goals conflict strengths weaknesses relations arc anatomy silhouette face hair skin eyes clothing accessories props palette materials textures voice speech behavior gestures abilities skills powers limits world universe projects timeline variants custom"
PERSONALITY = "Social Emotional Intellectual Moral Leadership Mental Behavioral Dark Chaotic Mysterious"  # fmt: skip


class Words(unittest.TestCase):
    def test_every_word_that_was_asked_for(self):
        for d, names in ASKED.items():
            for n in names.split(", "):
                with self.subTest(d=d, n=n):
                    self.assertTrue(words.term(n, d))
        groups = {t["group"] for t in words.terms()["dimensions"]["personality"]["terms"].values()}  # fmt: skip
        self.assertEqual(set(PERSONALITY.split()) - groups, set())
        self.assertEqual(set(FIELDS.split()) - set(words.fields()), set())

    def test_every_term_has_thai_and_one_place(self):
        seen = set()
        for d, spec in words.terms()["dimensions"].items():
            for t, row in spec["terms"].items():
                self.assertNotIn(t, seen, d)
                seen.add(t)
                self.assertRegex(row["th"] + row["about"], "[ก-๙]")

    def test_other_words_and_near_ones(self):
        self.assertEqual(words.term("พญานาค", "species"), "mythological-creature")
        self.assertEqual(words.term("Clay", "method"), "clay-animation")
        with self.assertRaisesRegex(Wrong, "did you mean protagonist"):
            words.term("protaganist", "role")
        with self.assertRaisesRegex(Wrong, "only one"):
            words.tags({"alignment": ["lawful-good", "chaotic-evil"]})
        with self.assertRaisesRegex(Wrong, "no dimension"):
            words.tags({"mood": "x"})

    def test_own_dimension_term_and_field_without_code(self):
        own = pathlib.Path(TMP.name, "terms")
        own.mkdir()
        f = own / "mine.yaml"
        f.write_text("dimensions:\n  zodiac:\n    name: Zodiac | ราศี\n    one: true\n    groups: {Fire: [Aries | เมษ, Leo | สิงห์]}\n  species: {groups: {Thai: [Krasue | กระสือ | หัวลอย]}}\nmore: {krasue: [ผีกระสือ]}\nfields:\n  blood: {name: Blood, th: กรุ๊ปเลือด, kind: text, choices: [A, B, O, AB]}\n", "utf-8")  # fmt: skip
        try:
            s = fresh()
            c = s.create({"name": "Sao", "tags": {"zodiac": "leo", "species": "ผีกระสือ"}, "blood": "O"})  # fmt: skip
            self.assertEqual(c["tags"], {"zodiac": ["leo"], "species": ["krasue"]})
            self.assertEqual([x["slug"] for x in s.search("กระสือ")], ["sao"])
            with self.assertRaisesRegex(Wrong, "one of A"):
                s.edit("sao", {"blood": "Z"})
        finally:
            f.unlink()
            own.rmdir()


class Records(unittest.TestCase):
    def test_make_change_search_and_go_back(self):
        s = fresh()
        c = s.create(FOX)
        self.assertEqual((c["id"], c["slug"], c["version"], c["status"]), ("CH-0001", "amber-fox", 1, "draft"))  # fmt: skip
        self.assertEqual(c["palette"]["fur"], "#e07a2a")
        c = s.edit("amber-fox", {"goals": "หาทะเล", "anatomy": {"tail": 1}}, 1, "goal")
        self.assertEqual((c["version"], c["goals"], c["anatomy"]), (2, ["หาทะเล"], {"height_cm": 120, "tail": 1}))  # fmt: skip
        with self.assertRaisesRegex(Wrong, "read it again"):
            s.edit("CH-0001", {"about": "x"}, 1)
        for q in ("จิ้งจอก", "fox", "ทะเล", "CH-0001", "วีรบุรุษ", "furry", "มนุ"[:2]):
            with self.subTest(q=q):
                self.assertEqual(len(s.search(q)), 0 if q == "มน" else 1)
        self.assertEqual(s.search('"; drop'), [])
        self.assertEqual(len(s.search(tags={"species": ["anthropomorphic", "robot"], "role": "hero"})), 1)  # fmt: skip
        self.assertEqual(s.search(tags={"species": "robot"}), [])
        self.assertEqual([h["changed"] for h in s.history("amber-fox")][1], ["anatomy", "goals"])  # fmt: skip
        self.assertEqual(s.restore("amber-fox", 1)["version"], 3)
        self.assertNotIn("goals", s.get("amber-fox"))
        self.assertIn("goals", s.get("amber-fox", version=2))
        self.assertEqual(s.edit("amber-fox", {"about": FOX["about"]})["version"], 3)  # the same: no version  # fmt: skip
        s.archive("amber-fox")
        self.assertEqual((s.search("fox"), len(s.search("fox", archived=True))), ([], 1))  # fmt: skip
        s.archive("amber-fox", False)
        self.assertEqual(s.check(), [])
        self.assertIn("จิ้งจอกส้ม", (s.root / "records/amber-fox.yaml").read_text("utf-8"))

    def test_wrong_records_say_why(self):
        s = fresh()
        for data, said in (
            ({}, "needs a name"), ({"name": "x", "nose": 1}, "no such field"), ({"name": "ฟ้า"}, "slug"),
            ({"name": "x", "palette": {"a": "red"}}, "rrggbb"), ({"name": "x", "goals": [1]}, "list of words"),
            ({"name": "x", "projects": [{"project": "no"}]}, "no project"), ({"name": "x", "universe": "no"}, "no universe"),
            ({"name": "x", "relations": [{"to": "no", "kind": "friend"}]}, "no character"),
            ({"name": "x", "variants": {"a": {"kind": "hat"}}}, "kind"), ({"name": "x", "anatomy": {"legs": "two"}}, "a number"),
            ({"name": "x", "variants": {"a": {"kind": "age", "changes": {"tags": {"age": "olddd"}}}}}, "no term"),
        ):  # fmt: skip
            with self.subTest(said=said), self.assertRaisesRegex(Wrong, said):
                s.create(data)
        self.assertEqual(s.search(), [])
        self.assertEqual(s.check(), [])

    def test_same_one_twice(self):
        s = fresh()
        s.create(FOX)
        with self.assertRaisesRegex(Wrong, "looks like amber-fox"):
            s.create({**FOX, "name_en": "Amber Fox Two"})
        s.create({**FOX, "name_en": "Amber Fox Two"}, twin=True)
        self.assertEqual(s.alike(FOX, skip="amber-fox")[0]["slug"], "amber-fox-two")
        s.create({"name": "Iron", "tags": {"species": "robot"}})

    def test_variants_and_projects(self):
        s = fresh()
        s.place("universe", "canal", "คลอง")
        s.place("project", "film-one", universe="canal", work="film")
        s.place("project", "game-one", work="game-2d")
        s.create({**FOX, "variants": {"old": {"kind": "age", "changes": {"tags": {"age": "elderly"}, "look": {"hair": "bun"}, "palette": None}}}})  # fmt: skip
        s.join("amber-fox", "film-one", "film", {"role": "mentor"})
        s.join("amber-fox", "game-one", "game-2d", {"role": "villain"}, {"outfit": "armor"})  # fmt: skip
        old = s.get("amber-fox", variant="old")
        self.assertEqual((old["tags"]["age"], old["look"]["hair"], old["look"]["species"], "palette" in old), (["elderly"], "bun", "fox", False))  # fmt: skip
        game = s.get("amber-fox", project="game-one")
        self.assertEqual((game["tags"]["role"], game["look"]["outfit"], game["palette"]), (["villain"], "armor", {"fur": "#e07a2a"}))  # fmt: skip
        self.assertEqual(s.get("amber-fox")["tags"]["role"], ["hero"])
        self.assertEqual([len(s.search(project=p)) for p in ("film-one", "game-one")], [1, 1])  # fmt: skip
        self.assertEqual(len(s.search(universe="canal")), 1)
        self.assertEqual(len(s.search(tags={"age": "elderly"})), 1)
        s.leave("amber-fox", "game-one")
        self.assertEqual(s.search(project="game-one"), [])
        s.collect("kids", ["amber-fox"])
        self.assertEqual((s.collections(), len(s.search(collection="kids"))), ({"kids": ["amber-fox"]}, 1))  # fmt: skip

    def test_two_at_once_lose_nothing(self):
        s = fresh()
        s.create(FOX)
        won, lost = [], []

        def work(i):
            mine = cs.Store(s.root)
            try:
                mine.edit("amber-fox", {"custom": {f"n{i}": i}}, 1)
                won.append(i)
            except Wrong:
                lost.append(i)
            mine.close()

        t = [threading.Thread(target=work, args=(i,)) for i in range(8)]
        [x.start() for x in t]
        [x.join() for x in t]
        self.assertEqual(
            (len(won), len(lost), s.get("amber-fox")["version"]), (1, 7, 2)
        )
        self.assertEqual(s.check(), [])

    def test_a_copy_every_day(self):
        s = fresh()
        s.create(FOX)
        s.edit("amber-fox", {"about": "y"})
        got = list((s.root / "backup").glob("*.db"))
        self.assertEqual(len(got), 1)
        self.assertEqual(sqlite3.connect(got[0]).execute("select version from character").fetchone(), (1,))  # fmt: skip


class Files(unittest.TestCase):
    def test_versions_names_and_reuse(self):
        s = fresh()
        s.create(FOX)
        a = s.add("amber-fox", "concept", png("a.png"), kinds=rules.endings(), source={"tool": "prod"})  # fmt: skip
        b = s.add("amber-fox", "concept", png("b.png", (0, 0, 200)))
        self.assertEqual((a["name"], b["name"], b["asset"] == a["asset"]), ("amber-fox_concept_v001.png", "amber-fox_concept_v002.png", True))  # fmt: skip
        self.assertEqual(s.asset(a["asset"], 1)["sha256"], a["sha256"])
        again = s.add("amber-fox", "concept", b["path"] if b["path"].endswith("png") else png("b.png", (0, 0, 200)), if_new=True)  # fmt: skip
        self.assertEqual(again["version"], 2)
        for kind, file, said in (("concept", __file__, "png"), ("hat", __file__, "no kind"), ("concept", "/none.png", "no file")):  # fmt: skip
            with self.subTest(said=said), self.assertRaisesRegex(Wrong, said):
                s.add("amber-fox", kind, file, kinds=rules.endings())
        with self.assertRaisesRegex(Wrong, "no variant"):
            s.add("amber-fox", "concept", png("c.png"), variant="old")
        s.create({"name": "Iron", "tags": {"species": "robot"}})
        s.share(a["asset"], ["iron"])
        self.assertEqual([x["character"] for x in s.assets("iron")], ["amber-fox"])
        s.add("iron", "concept", png("b.png", (0, 0, 200)))
        self.assertEqual(len(s.twins()), 1)
        self.assertEqual(s.check(), [])
        p = pathlib.Path(b["path"])
        p.chmod(0o600)
        p.write_bytes(b"x")
        self.assertEqual(len(s.check()), 1)

    def test_pack_goes_to_another_library(self):
        s, t = fresh(), fresh()
        s.place("universe", "canal", "คลอง")
        s.place("project", "film-one", universe="canal")
        s.create({"name": "Iron", "tags": {"species": "robot"}})
        s.create({**FOX, "relations": [{"to": "iron", "kind": "friend"}]})
        s.join("amber-fox", "film-one")
        s.add("amber-fox", "concept", png("a.png"), source={"tool": "x"})
        s.add("amber-fox", "concept", png("b.png", (1, 2, 200)))
        out = s.root / "x.zip"
        self.assertEqual(cs.pack(s, ["amber-fox", "iron"], out)["files"], 2)
        self.assertEqual(sorted(cs.unpack(t, out)["added"]), ["amber-fox", "iron"])
        a, b = s.get("amber-fox"), t.get("amber-fox")
        for k in ("tags", "palette", "relations", "projects", "look"):
            self.assertEqual(a[k], b[k])
        self.assertEqual([x["sha256"] for x in s.assets("amber-fox")], [x["sha256"] for x in t.assets("amber-fox")])  # fmt: skip
        self.assertEqual((t.check(), cs.unpack(t, out)["added"]), ([], []))
        with self.assertRaisesRegex(Wrong, "not a pack"):
            cs.unpack(t, __file__)

    def test_a_pack_keeps_all_that_was_said_and_done(self):
        s, t = fresh(), fresh()
        t.create({"name": "Somebody"})  # so that the numbers differ
        s.place("project", "film-one", work="short")
        for n in ("Dot", "Iron", "Nobody"):
            s.create({"name": n})
        s.edit("dot", {"about": "x", "relations": [{"to": "iron", "kind": "friend"}, {"to": "nobody", "kind": "rival"}]})  # fmt: skip
        s.join("dot", "film-one")
        good = s.add("dot", "concept", png("a.png"), project="film-one")
        bad = s.add("dot", "poses", png("b.png", (9, 9, 9)))
        s.add("dot", "poses", png("b2.png", (90, 9, 9)))
        s.review("dot", "file", "rejected", "wrong hands", bad["asset"])
        s.review("dot", "final", "approved")
        s.share(good["asset"], ["iron"])
        s.collect("pair", ["dot", "iron", "nobody"])
        s.leave("dot", "film-one")  # its file of that project stays
        out = s.root / "x.zip"
        with self.assertRaisesRegex(Wrong, "together"):
            cs.pack(s, ["iron"], out)
        s.edit("nobody", {"about": "   "})
        odd = pathlib.Path(TMP.name, "n.my format")
        odd.write_text("x")
        s.add("iron", "other", odd)
        cs.pack(s, ["dot", "iron"], out)
        self.assertEqual(cs.unpack(t, out), {"added": ["dot", "iron"], "there_already": []})  # fmt: skip
        self.assertEqual(t.check(), [])
        a, b = s.history("dot"), t.history("dot")
        self.assertEqual(b[: len(a)], a)
        self.assertEqual([x["to"] for x in t.get("dot")["relations"]], ["iron"])
        u = fresh()
        cs.unpack(u, out)
        old = next(h["version"] for h in a if h["note"] == "in film-one")
        with self.assertRaisesRegex(
            Wrong, "nobody"
        ):  # who is not there is said by name
            u.restore("dot", old)
        u.create({"name": "Nobody"}, twin=True)
        self.assertEqual(u.restore("dot", old)["projects"][0]["project"], "film-one")
        self.assertEqual(t.get("dot")["status"], "approved")
        self.assertEqual({x["kind"]: (x["status"], x["version"]) for x in t.assets("dot")}, {"concept": ("draft", 1), "poses": ("rejected", 2)})  # fmt: skip
        said = [(x["stage"], x["verdict"], x["note"], x["by"]) for x in t.reviews("dot")]  # fmt: skip
        self.assertEqual(said, [(x["stage"], x["verdict"], x["note"], x["by"]) for x in s.reviews("dot")])  # fmt: skip
        self.assertEqual(t.reviews("dot")[-1]["asset"], next(x["asset"] for x in t.assets("dot") if x["kind"] == "poses"))  # fmt: skip
        self.assertEqual([x["character"] for x in t.assets("iron")], ["iron", "dot"])
        self.assertEqual(t.collections(), {"pair": ["dot", "iron"]})

    def test_a_shared_part_of_somebody_who_is_here_already(self):
        s = fresh()
        for n in ("Dot", "Iron"):
            s.create({"name": n})
        a = s.add("dot", "props", png("a.png"))
        s.share(a["asset"], ["iron"])
        out, only = s.root / "x.zip", s.root / "y.zip"
        cs.pack(s, ["dot", "iron"], out)
        cs.pack(s, ["dot"], only)
        t = fresh()
        cs.unpack(t, only)
        self.assertEqual(cs.unpack(t, out), {"added": ["iron"], "there_already": ["dot"]})  # fmt: skip
        self.assertEqual([x["character"] for x in t.assets("iron")], ["dot"])
        u = fresh()
        u.create({"name": "Dot"})
        with self.assertRaisesRegex(Wrong, "here already"):
            cs.unpack(u, out)
        self.assertEqual((len(u.search()), u.check()), (1, []))

    def test_a_yes_is_for_what_was_seen(self):
        s = fresh()
        s.place("project", "film")

        def after(change, by="tester"):
            s.review("dot", "final", "approved")
            os.environ["CHARACTER_BY"] = by
            try:
                change()
            finally:
                os.environ["CHARACTER_BY"] = "tester"
            return s.get("dot")["status"]

        s.create({"name": "Dot", "tags": {"species": ["human"]}})
        self.assertEqual(after(lambda: s.edit("dot", {"about": "x"})), "approved")
        self.assertEqual(after(lambda: s.join("dot", "film")), "approved")
        self.assertEqual(after(lambda: s.edit("dot", {"tags": {"species": ["robot"]}})), "draft")  # fmt: skip
        self.assertEqual(after(lambda: s.join("dot", "film", look={"outfit": "suit"})), "draft")  # fmt: skip
        self.assertEqual(after(lambda: s.edit("dot", {"about": "y"}), "ai-mcp"), "draft")  # fmt: skip

    def test_a_damaged_pack_leaves_nothing_behind(self):
        import zipfile

        s = fresh()
        for n in ("Dot", "Iron"):
            s.create({"name": n})
        s.add("iron", "concept", png("a.png"))
        out = s.root / "x.zip"
        cs.pack(s, ["dot", "iron"], out)
        with zipfile.ZipFile(out) as z:
            book = json.loads(z.read("pack.json"))
            files = {n: z.read(n) for n in z.namelist() if n != "pack.json"}

        whole = files

        def broken(change, files=files):
            b = json.loads(json.dumps(book))
            change(b["characters"][1])
            with zipfile.ZipFile(s.root / "y.zip", "w") as z:
                z.writestr("pack.json", json.dumps(b))
                for n, d in files.items():
                    z.writestr(n, d)
            t = fresh()
            with self.assertRaises(Wrong):
                cs.unpack(t, s.root / "y.zip")
            self.assertEqual((t.search(), t.places("project"), t.check()), ([], [], []))
            broken.last = t.root
            if files != whole:
                return
            cs.unpack(t, out)  # the whole one goes in afterwards
            self.assertEqual(len(t.search()), 2)

        ver = lambda c: c["files"][0]["versions"][0]  # noqa: E731
        broken(lambda c: ver(c).update(name="../../x.png"))
        broken(lambda c: ver(c).update(sha256="../x"))
        broken(lambda c: ver(c).pop("source"))
        broken(lambda c: ver(c).update(made_from=7))
        broken(lambda c: c.update(status="gold"))
        broken(lambda c: c.update(slug="../x"))
        broken(lambda c: c["revisions"].clear())
        broken(lambda c: c["revisions"][0].update(data='{"name": "Iron", "tags": {"species": ["no-such"]}}'))  # fmt: skip
        broken(lambda c: None, {n: b"other" for n in files})
        self.assertEqual(
            list(broken.last.glob("files/*/*")), []
        )  # nothing of it was kept
        broken(lambda c: None, {})


class Rules(unittest.TestCase):
    def test_rules_name_real_things(self):
        self.assertEqual(rules.lint(), [])
        self.assertEqual(len(rules.book()["steps"]), 13)

    def test_needs_differ_by_character_and_work(self):
        def need(work, **tags):
            return set(rules.needed({"tags": tags, "look": {}}, work=work))

        game = need("game-3d", structure=["bipedal"])
        self.assertTrue({"model3d", "rig", "texture", "blend_shapes", "anim_run", "anim_jump"} <= game)  # fmt: skip
        toon = need("webtoon", structure=["bipedal"])
        self.assertTrue({"expressions", "poses", "hands"} <= toon)
        self.assertFalse({"rig", "model3d", "anim_walk", "voice"} & toon)
        self.assertIn("sprites", need("game-2d", structure=["bipedal"]))
        self.assertNotIn("rig", need("stop-motion", structure=["bipedal"]))
        self.assertNotIn("anim_walk", need("game-3d", structure=["rooted"]))
        self.assertNotIn("anim_jump", need("game-3d", structure=["serpentine"]))
        self.assertNotIn("mouths", need("animation-3d", structure=["bipedal"], voice=["silent"]))  # fmt: skip
        self.assertNotIn("hands", need("animation-2d", structure=["quadrupedal"]))

    def test_from_nothing_to_ready(self):
        s = fresh()
        s.create({"name": "Dot"})
        p = rules.progress(s, "dot", work="illustration")
        self.assertEqual((p["readiness"], p["next"]["id"]), ("in design", "brief"))
        s.edit("dot", {**{k: "x" for k in ("about", "brief", "motivation", "conflict")}, "goals": ["x"], "strengths": ["x"], "weaknesses": ["x"], "look": {"build": "person"}, "palette": {"a": "#112233"}, "tags": {"species": "human", "personality": "calm", "archetype": "sage", "shape": "circle", "structure": "bipedal"}, "rights": {"owner": "x", "made_by": "x", "basis": "own work", "licence": "all rights reserved", "commercial": True}})  # fmt: skip
        for k in rules.progress(s, "dot", work="illustration")["needed"]:
            f = pathlib.Path(TMP.name, "g.md")
            f.write_text("guide " + k, "utf-8")
            s.add("dot", k, f if k == "style_guide" else png("a.png", (len(k), 9, 9)), source={"tool": "prod", "licence": "own"}, kinds=rules.endings())  # fmt: skip
        p = rules.progress(s, "dot", work="illustration")
        self.assertEqual((p["missing"], p["next"]["id"], p["readiness"]), ([], "design_review", "in production"))  # fmt: skip
        s.review("dot", "concept", "approved")
        s.review("dot", "final", "approved")
        s.db.execute("select 1")

        def told():
            have = rules.seen(s.assets("dot"))
            s.note("dot", "checked", version=s.get("dot")["version"], seen=have, bad=[])
            sent = rules.seen(s.assets("dot"), s.get("dot"))
            s.note("dot", "exported", version=s.get("dot")["version"], seen=sent, project="")  # fmt: skip
            return rules.progress(s, "dot", work="illustration")

        p = told()
        self.assertEqual((p["readiness"], p["next"]), ("ready", None), json.dumps(p))
        # another file in the place of one: it is to be checked and sent out again
        s.add("dot", "palette", png("z.png", (3, 200, 9)), source={"tool": "prod", "licence": "own"})  # fmt: skip
        p = rules.progress(s, "dot", work="illustration")
        self.assertEqual([x["id"] for x in p["steps"] if x["state"] == "open"], ["validate", "export"])  # fmt: skip
        self.assertEqual(told()["readiness"], "ready")
        # one that is needed is taken away: not ready, and a step says so
        guide = next(x for x in s.assets("dot") if x["kind"] == "style_guide")
        s.review("dot", "file", "rejected", "old name", guide["asset"])
        p = told()
        self.assertEqual((p["missing"], p["next"]["id"]), (["style_guide"], "model_sheet"))  # fmt: skip
        self.assertNotEqual(p["readiness"], "ready")
        # another look: nothing of the old one counts
        s.edit("dot", {"palette": {"a": "#ffffff"}})
        p = rules.progress(s, "dot", work="illustration")
        self.assertIn("palette", p["old_look"])
        self.assertNotEqual(p["readiness"], "ready")
        self.assertEqual(s.get("dot")["status"], "draft")

    def test_a_file_counts_only_for_what_it_shows(self):
        s = fresh()
        s.place("project", "film", work="short")
        s.create({"name": "Dot", "tags": {"species": "human", "role": "hero"}, "variants": {"rain": {"kind": "costume", "changes": {"look": {"outfit": "raincoat"}}}}})  # fmt: skip
        s.join("dot", "film", tags={"role": "villain"})

        def has(kind="concept", project=None):
            p = rules.progress(s, "dot", project, "illustration")
            return kind not in p["missing"] and kind not in p["old_look"]

        s.add("dot", "concept", png("r.png"), variant="rain")
        s.add("dot", "concept", png("c.png"), label="clay", source={"restyled": "clay"})
        self.assertFalse(has())
        s.add("dot", "concept", png("a.png"))
        self.assertTrue(has() and has(project="film"))
        s.join("dot", "film", look={"outfit": "suit"})  # it looks different there
        self.assertEqual((has(), has(project="film")), (True, False))
        review = lambda p: next(x for x in rules.progress(s, "dot", p, "illustration")["steps"] if x["id"] == "design_review")["state"]  # noqa: E731  # fmt: skip
        s.review("dot", "concept", "approved")
        self.assertEqual((review(None), review("film")), ("done", "done"))
        s.join("dot", "film", look={"outfit": "hoodie"})
        self.assertEqual((review(None), review("film")), ("done", "open"))
        s.add("dot", "concept", png("f.png"), project="film")
        self.assertTrue(has(project="film"))
        s.edit("dot", {"tags": {"theme": ["friendship"]}} if "friendship" in words.terms()["dimensions"].get("theme", {}).get("terms", {}) else {"about": "y"})  # fmt: skip
        self.assertTrue(has())  # what is not drawn changes no picture
        s.edit("dot", {"tags": {"species": ["robot"]}})
        self.assertFalse(has() or has(project="film"))

    def test_a_file_is_of_the_version_that_was_drawn(self):
        s = fresh()
        s.create({"name": "Dot", "palette": {"a": "#112233"}})
        s.edit("dot", {"palette": {"a": "#ffffff"}})  # while version 1 was being drawn
        self.assertEqual(s.add("dot", "concept", png("a.png"), made_from=1)["made_from"], 1)  # fmt: skip
        self.assertIn("concept", rules.progress(s, "dot", work="illustration")["old_look"])  # fmt: skip
        with self.assertRaisesRegex(Wrong, "no version 9"):
            s.add("dot", "concept", png("a.png"), made_from=9)

    def test_names_and_tags_of_a_project_are_its_own(self):
        s = fresh()
        for p in ("rain", "sun"):
            s.place("project", p)
        s.create({"name": "Dot", "tags": {"role": "hero"}, "variants": {"rain": {"kind": "costume"}}})  # fmt: skip
        s.join("dot", "rain", tags={"role": "villain"})
        s.join("dot", "sun")
        a = s.add("dot", "concept", png("a.png"), variant="rain")
        b = s.add("dot", "concept", png("b.png", (1, 2, 3)), project="rain")
        self.assertNotEqual(a["name"], b["name"])
        hits = lambda role, project=None: len(s.search(tags={"role": [role]}, project=project))  # noqa: E731  # fmt: skip
        self.assertEqual((hits("hero"), hits("villain"), hits("hero", "sun"), hits("villain", "rain"), hits("hero", "rain"), hits("villain", "sun")), (1, 1, 1, 1, 0, 0))  # fmt: skip

    def test_rights_stay_open_until_said(self):
        s = fresh()
        s.create({"name": "Dot"})
        a = s.add("dot", "concept", png("a.png"), source={"tool": "gen", "ai": True})
        said = " ".join(rules.rights_gaps(s.get("dot"), [a]))
        for w in ("rights.owner", "rights.commercial is ask", "which model", "licence is missing"):  # fmt: skip
            self.assertIn(w, said)


if __name__ == "__main__":
    unittest.main()
