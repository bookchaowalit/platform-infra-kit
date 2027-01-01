"""Tests for prod_webkit, config3d, webmotion, playable and dataclip (no browser, no download)."""

import importlib.machinery
import importlib.util
import io
import json
import pathlib
import re
import tempfile
import unittest
from unittest import mock

import prod_config3d as c3
import prod_dataclip as dc
import prod_playable as pl
import prod_webkit as wk
import prod_webmotion as wm

HERE = pathlib.Path(__file__).resolve().parent


def glb(path, doc):
    body = json.dumps(doc).encode()
    path.write_bytes(
        b"glTF" + (2).to_bytes(4, "little") + bytes(4) + len(body).to_bytes(4, "little") + b"JSON" + body
    )  # fmt: skip


class Kit(unittest.TestCase):
    def test_every_version_is_fixed(self):
        wants = json.loads((wk.HERE / "package.json").read_text())["dependencies"]
        for name, version in wants.items():
            self.assertRegex(version, r"^\d+\.\d+\.\d+$")
            self.assertEqual(wk.version(name), version)
        lock = json.loads((wk.HERE / "package-lock.json").read_text())["packages"]
        for name, p in lock.items():
            if name:
                self.assertTrue(p["integrity"].startswith("sha512-"), name)
                self.assertTrue(
                    p["resolved"].startswith("https://registry.npmjs.org/"), name
                )

    def test_prod_install_takes_the_sources_along(self):
        loader = importlib.machinery.SourceFileLoader(
            "prod_install", str(HERE / "prod-install")
        )
        spec = importlib.util.spec_from_loader("prod_install", loader)
        m = importlib.util.module_from_spec(spec)
        loader.exec_module(m)
        for f in wk.HERE.iterdir():
            if f.is_file():
                dest, mode = m.target(f"wsl/webkit/{f.name}")
                self.assertEqual((dest, mode), (m.SHARE / "webkit" / f.name, 0o644))

    def test_the_full_licences_go_along(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = pathlib.Path(tmp)
            for name, text in (("a", "MIT a"), ("@s/b", ""), ("a/node_modules/c", "ISC c")):  # fmt: skip
                d = home / "node_modules" / name
                d.mkdir(parents=True)
                (d / "package.json").write_text(json.dumps({"name": name.split("modules/")[-1], "version": "1.0.0", "license": "MIT"}))  # fmt: skip
                if text:
                    (d / "LICENSE").write_text(text)
            said = wk.licences(home, ["node_modules/a/x/y.js", "node_modules/@s/b/i.js", "node_modules/a/node_modules/c/i.js", "../webkit/p.js"])  # fmt: skip
            for words in ("MIT a", "ISC c", "@s/b 1.0.0", "Licence: MIT."):
                self.assertIn(words, said)

    def test_a_new_installer_finishes_the_install(self):
        loader = importlib.machinery.SourceFileLoader("prod_install2", str(HERE / "prod-install"))  # fmt: skip
        m = importlib.util.module_from_spec(importlib.util.spec_from_loader("prod_install2", loader))  # fmt: skip
        loader.exec_module(m)
        with tempfile.TemporaryDirectory() as tmp:
            home = pathlib.Path(tmp)
            (home / "clone/.git").mkdir(parents=True)
            m.HOME, m.CLONE, m.BIN = home, home / "clone", home / "bin"
            m.BIN.mkdir()
            m.SHARE, m.UNITS = home / "share", home / "units"
            known = {"log": "abc", "ls-tree": f"x\t{m.BASE}/wsl/prod-install\n", "show": b"new"}  # fmt: skip
            m.git = lambda *a, **k: known[a[0]]
            m.subprocess = mock.Mock()
            m.subprocess.run.return_value.returncode = 0
            with mock.patch.object(m.sys, "stdout", io.StringIO()):
                self.assertEqual(m.main(["--yes"]), 0)
                again = mock.call([str(m.BIN / "prod-install"), "--yes"], check=False)
                self.assertEqual(m.subprocess.run.call_args_list.count(again), 1)
                m.main(["--yes"])  # nothing differs any more
            self.assertEqual(m.subprocess.run.call_args_list.count(again), 1)

    def test_months_are_whole_words(self):
        from prod_chart import TIMEY
        from prod_dataclip import dated

        for names in (["Market A", "Market B", "Market C"], ["พยาบาล", "มีความสุข"], ["Decor", "Octopus"], ["Daycare", "Weekend"]):  # fmt: skip
            self.assertFalse(dated(names), names)
        for name in ("Jan", "mar 2026", "March", "Sept", "Dec-26", "ม.ค.", "มค 69", "มีนาคม 2569", "กันยา", "กุมภาพันธ์", "พ.ย. ๒๕๖๙", "มี.ค.69", "มกราฯ", "มกราคมพ.ศ.2569", "ม.ค.ปี 69", "2026-01", "Q1", "Week 2", "Day 1", "สัปดาห์ที่ 1"):  # fmt: skip
            self.assertTrue(TIMEY.match(name), name)

    def test_a_part_inside_another_is_refused(self):
        import prod_config3d as c

        page = {"groups": [{"material": "", "options": [{"part": "a"}, {"part": "b"}]}]}
        side = [{"name": "a"}, {"name": "b"}]
        nested = [{"name": "a", "children": [1]}, {"name": "x", "children": [2]}, {"name": "b"}]  # fmt: skip
        other = side + [{"name": "a", "children": [3]}, {"name": "b"}]
        ring = [{"name": "a", "children": [1]}, {"name": "b", "children": [0]}]
        with tempfile.TemporaryDirectory() as tmp:
            f = pathlib.Path(tmp) / "m.glb"

            def tried(nodes, *scenes, show=0):
                doc = {"nodes": nodes, "scenes": [{"nodes": s} for s in scenes], "scene": show}  # fmt: skip
                text = json.dumps(doc).encode()
                f.write_bytes(b"glTF" + bytes(8) + len(text).to_bytes(4, "little") + b"JSON" + text)  # fmt: skip
                c.check(page, f)

            tried(side, [0, 1])
            tried([{"name": "a", "extras": {"name": "mount"}, "children": [1]}, {"name": "b"}, {"name": "x", "extras": {"name": "a"}}], [0, 2])  # fmt: skip
            tried(
                [{"name": "a", "children": [1]}, {"name": "b"}, {"name": "b"}], [0, 2]
            )
            tried([{"name": "a"}, {"name": "b"}, {"name": "a", "children": [3]}, {"name": "b"}], [2], [0, 1], show=1)  # fmt: skip
            for nodes, scene, why in ((nested, [0], "b is a part of a"), (ring, [0], "damaged"), (side, [0, 7], "damaged"), (other, [2], "b is a part of a"), (side, [0], "no object b")):  # fmt: skip
                with self.assertRaisesRegex(SystemExit, why):
                    tried(nodes, scene)

    def test_words_cannot_leave_their_place(self):
        self.assertNotIn("</script>", wk.for_script({"a": "</script><script>x"}))
        self.assertEqual(wk.fill("@A@ @B@", A="@B@", B="b"), "@B@ b")
        with self.assertRaises(SystemExit):
            wk.button("javascript:alert(1)|x")


CONFIG = """title: โหล
bg: #f2efe9
view: 30,10
บรรทัดแรก
# ตัว | paint
ของเดิม
แดง #B3261E
# หูจับ
กลม @round
เหลี่ยม @square
note: 0,0.5,0.3 | ฝา
"""


class Config3d(unittest.TestCase):
    def test_groups_of_colours_and_of_parts(self):
        p = c3.parse(CONFIG)
        self.assertEqual((p["view"], p["text"]), ([30.0, 10.0], ["บรรทัดแรก"]))
        body, handle = p["groups"]
        self.assertEqual(
            (body["label"], body["material"], body["parts"]), ("ตัว", "paint", False)
        )
        self.assertEqual([o["color"] for o in body["options"]], ["", "#b3261e"])
        self.assertTrue(handle["parts"])
        self.assertEqual([o["part"] for o in handle["options"]], ["round", "square"])
        self.assertEqual(p["notes"], [{"at": [0.0, 0.5, 0.3], "text": "ฝา"}])

    def test_mistakes_stop_it(self):
        for bad in ("# a\none", "# a\nx #112233\ny @part", "view: up", "note: 1,2 | x"):
            with self.subTest(bad), self.assertRaises(SystemExit):
                c3.parse(bad)

    def test_groups_that_change_the_same_thing_are_refused(self):
        for bad in (
            "# a | m\nx\ny #112233\n# b\nx\ny #112233",
            "# a | m\nx\ny #112233\n# b | m\nx\ny #112233",
            "# a\nx @p\ny @q\n# b\nz @q\nw @r",
        ):
            with self.subTest(bad), self.assertRaises(SystemExit):
                c3.parse(bad)

    def test_part_names_with_spaces(self):
        g = c3.parse("# หู\nกลม @Round Handle\n@Square Handle\na@b @c").get("groups")[0]
        self.assertEqual(
            [(o["label"], o["part"]) for o in g["options"]],
            [("กลม", "Round Handle"), ("Square Handle", "Square Handle"), ("a@b", "c")],
        )

    def test_names_that_the_model_lacks_are_told(self):
        with tempfile.TemporaryDirectory() as tmp:
            f = pathlib.Path(tmp) / "a.glb"
            nodes = [{"name": "round"}, {"name": "square"}]
            scenes = [{"nodes": [0, 1]}]
            glb(f, {"materials": [{"name": "paint"}], "nodes": nodes, "scenes": scenes})
            c3.check(c3.parse(CONFIG), f)
            for doc, missing in (
                (
                    {"materials": [{"name": "x"}], "nodes": nodes, "scenes": scenes},
                    "paint",
                ),
                (
                    {
                        "materials": [{"name": "paint"}],
                        "nodes": nodes[:1],
                        "scenes": [{"nodes": [0]}],
                    },
                    "square",
                ),
            ):
                glb(f, doc)
                with self.assertRaisesRegex(SystemExit, missing):
                    c3.check(c3.parse(CONFIG), f)

    def test_the_page(self):
        p = c3.parse(CONFIG.replace("โหล", "</script>"))
        page = c3.build(p, "https://shop.example/a|ซื้อ")
        self.assertNotRegex(page, r"@[A-Z]+@")
        self.assertEqual(page.count("</script>"), 2)
        self.assertNotIn("https://cdn", page)


MOTION = """# เปิด
ข้อความ <b>
![รูป](a.jpg)
# ตัวเลข
stat: 1,250 | ร้าน
# คำล้วน
หนึ่ง
# แถวรูป
![](a.jpg)
![](b.jpg)
![](c.jpg)
"""


class Webmotion(unittest.TestCase):
    def test_what_a_section_becomes(self):
        p = wm.parse(MOTION)
        kinds = [wm.kind(n, s) for n, s in enumerate(p["sections"])]
        self.assertEqual(kinds, ["hero", "stats", "words", "gallery"])

    def test_the_page_says_everything_without_scripts(self):
        p = wm.parse(MOTION)
        for s in p["sections"]:
            for pic in s["pictures"]:
                pic["src"], pic["size"] = "img/01.webp", (800, 600)
        page = wm.build(p, "https://shop.example|สั่ง")
        self.assertIn("<h1>เปิด</h1><p>ข้อความ &lt;b&gt;</p>", page)
        self.assertIn("<dt>ร้าน</dt><dd><b>1,250</b></dd>", page)
        self.assertEqual(page.count('class="buy"'), 2)  # the first and the last
        self.assertEqual(page.count('width="800" height="600"'), 4)
        self.assertNotRegex(page, r"@[A-Z]+@")

    def test_the_first_section_keeps_its_numbers_and_button(self):
        page = wm.build(wm.parse("# a\nstat: 5 | ร้าน"), "https://shop.example|สั่ง")
        self.assertIn('<section class="hero">', page)
        self.assertIn("<dd><b>5</b></dd>", page)
        self.assertEqual(page.count('class="buy"'), 1)

    def test_mistakes_stop_it(self):
        for bad in ("words first", "title: x", "# a\nstat: 5"):
            with self.subTest(bad), self.assertRaises(SystemExit):
                wm.parse(bad)

    def test_a_picture_outside_the_project_is_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            d = pathlib.Path(tmp) / "in"
            d.mkdir()
            (d / "webmotion.txt").write_text("# a\n![x](../secret.jpg)")
            (pathlib.Path(tmp) / "secret.jpg").write_bytes(b"x")
            with self.assertRaisesRegex(SystemExit, "no picture"):
                wm.webmotion(d, pathlib.Path(tmp) / "out")


class Playable(unittest.TestCase):
    def test_one_file_that_loads_nothing(self):
        game = {"kind": "catch", "pictures": ["data:image/webp;base64,AA"], "time": 20, "goal": 10,
                "link": "https://shop.example", "accent": "#a8432f", "bg": "#ffffff"}  # fmt: skip
        words = dict.fromkeys(("TITLE", "HOW", "CTA", "WON", "LOST"), '"<x>')
        page = pl.build(game, words, "data:,", 'var a="</script>@BG@"')
        self.assertIn('var a="<\\/script>@BG@"', page)
        self.assertEqual(page.count("</script>"), 2)
        self.assertNotIn("<x>", page)
        self.assertEqual(re.findall(r'(?:src|href)="(?!data:)[^"]*"', page), [])

    def test_goals_that_can_be_reached(self):
        self.assertLess(pl.catchable(5), 5)
        self.assertGreaterEqual(pl.catchable(20) * 0.8, 10)

    def test_a_pairs_game_that_cannot_be_finished_is_refused(self):
        from PIL import Image

        with tempfile.TemporaryDirectory() as tmp:
            for n in range(8):
                Image.new("RGB", (40, 40), (n * 30, 90, 90)).save(f"{tmp}/{n}.png")
            env = mock.patch.dict("os.environ", {"KIND": "match", "TIME": "15"})
            with env, self.assertRaisesRegex(SystemExit, "at least 16 seconds"):
                pl.playable(tmp, tmp)


class Dataclip(unittest.TestCase):
    def test_the_kind_follows_the_data(self):
        months = ["ม.ค.", "ก.พ.", "มี.ค.", "เม.ย."]
        self.assertEqual(dc.plan(months, [("ก", [1, 2, 3, 4])])[0], "line")
        self.assertEqual(dc.plan(["ชา", "นม"], [("แก้ว", [1, 2])])[0], "bar")
        kind, labels, series = dc.plan(
            ["ก", "ข"], [("2024", [1, 2]), ("2025", [3, 4]), ("2026", [5, None])]
        )
        self.assertEqual((kind, labels), ("race", ["2024", "2025", "2026"]))
        self.assertEqual(series, [("ก", [1, 3, 5]), ("ข", [2, 4, None])])

    def test_one_row_of_dates_is_a_line(self):
        years = [("2023", [1]), ("2024", [2]), ("2025", [3])]
        self.assertEqual(
            dc.plan(["ยอดขาย"], years),
            ("line", ["2023", "2024", "2025"], [("ยอดขาย", [1, 2, 3])]),
        )

    def test_cells_that_are_no_number(self):
        from prod_chart import number

        self.assertEqual([number(x, "a") for x in ("NaN", "", "1,200")], [None, None, 1200])  # fmt: skip
        with self.assertRaisesRegex(SystemExit, "line 2"):
            number("inf", "line 2")

    def test_no_second_colour_like_the_brands(self):
        got = dc.colours("#1f4e79", "light")
        self.assertEqual(got[0], "#1f4e79")
        self.assertNotIn("#27508f", got)
        self.assertGreaterEqual(len(got), 7)

    def test_two_dates(self):
        two = ["2025", "2026"]
        self.assertEqual(dc.plan(two, [("กำไร", [5, -2])])[0], "line")
        self.assertEqual(dc.plan(["ก", "ข"], [("2025", [1, 2]), ("2026", [3, 4])])[0], "bar")  # fmt: skip
        kind, labels, _s = dc.plan(["ก"], [("2025", [1]), ("2026", [-4])])
        self.assertEqual((kind, labels), ("line", two))

    def test_bars_too_thin_to_read_are_refused(self):
        def data(w, h, rows, many):
            return {"width": w, "height": h, "labels": ["ก"] * rows, "series": [{"name": "ก"}] * many,
                    "title": "t", "sub": "", "source": "", "note": "", "logo": ""}  # fmt: skip

        for good in ((1080, 1080, 10, 1), (1080, 1920, 10, 4), (1920, 1080, 14, 1)):
            dc.fits(data(*good))
        with self.assertRaisesRegex(SystemExit, "too small to read"):
            dc.fits(data(1080, 1080, 14, 4))

    def test_what_it_cannot_draw_is_told(self):
        for args in (
            (["ก"], [("x", [-1])], "bar"),
            (["2025"], [("x", [1]), ("y", [1])], "race"),
            ([str(n) for n in range(15)], [("x", [1] * 15)], "bar"),
        ):
            with self.subTest(args), self.assertRaises(SystemExit):
                dc.plan(*args)

    def test_options(self):
        with tempfile.TemporaryDirectory() as tmp:
            f = pathlib.Path(tmp) / "a.txt"
            f.write_text("type: RACE\nunit: บาท\n", encoding="utf-8")
            self.assertEqual(dc.read_options(f), {"type": "race", "unit": "บาท"})
            f.write_text("type: pie\n")
            with self.assertRaises(SystemExit):
                dc.read_options(f)


if __name__ == "__main__":
    unittest.main()
