"""Tests for prod_factory.py (standard library; the tools are faked): python3 -m unittest prod_factory_test"""

import ast
import json
import os
import pathlib
import re
import sys
import tempfile
import typing
import unittest
from contextlib import redirect_stdout
from io import StringIO
from unittest import mock

HERE = pathlib.Path(__file__).parent
sys.path.insert(0, str(HERE))
import prod_factory as pf  # noqa: E402
import prod_rights  # noqa: E402
import prod_tools as pt  # noqa: E402

FAKE_AI = mock.MagicMock()


def fake_inputs(src, kinds):
    src = pathlib.Path(src)
    files = [src] if src.is_file() else sorted(p for p in src.iterdir() if p.is_file())
    return [
        p
        for p in files
        if p.suffix.lower() in kinds and not p.name.startswith((".", "_"))
    ]


FAKE_AI.inputs = fake_inputs


class FakeTools:
    """Stands in for prod_ai.py: writes what each tool would make, and logs the calls."""

    def __init__(self, fail=None, nothing=()):
        self.calls, self.fail, self.nothing = [], fail, set(nothing)

    def __call__(self, tool, src, out, env):
        self.calls.append((tool, sorted(p.name for p in pathlib.Path(src).iterdir()) if out else src.name,
                           {k: v for k, v in env.items()
                            if k in ("SUBS", "LUFS", "STYLE", "CLIPS", "ASPECT", "SIZE", "MOVE")}))  # fmt: skip
        if tool == "qc":
            return 0, f"qc {src.name}: ok"
        if tool == self.fail:
            return 3, "boom"
        if tool in self.nothing:
            return 0, ""
        out = pathlib.Path(out)
        for f in pathlib.Path(src).iterdir():
            if f.suffix.lower() not in pf.MEDIA | pf.MODELS:
                continue
            s = f.stem
            made = {
                "studio": [f"{s}_studio{f.suffix}", f"{s}_ab.mp3"],
                "clips": [
                    f"{s}_clip01.mp4",
                    f"{s}_clip02.mp4",
                    f"{s}_clip01.srt",
                    f"{s}_clips.txt",
                ],
                "jumpcut": [f"{s}_cut.mp4", f"{s}_cuts.txt"],
                "captions": [f"{s}_captions.mp4", f"{s}.srt"],
                "posttext": [
                    f"{s}_tiktok.txt",
                    f"{s}_instagram.txt",
                    f"{s}_youtube.txt",
                ],
                "article": [f"{s}_article.md", f"{s}_newsletter.txt", f"{s}_1.jpg"],
                "thumb": [f"{s}_thumb1.jpg", f"{s}_thumbs.txt"],
                "subs": [f"{s}.srt", f"{s}.vtt"],
                "product": [
                    f"{s}_scene_11.png",
                    f"{s}_scene_22.png",
                    f"{s}_cutout.png",
                ],
                "motion": [f"{s}_push.mp4", f"{s}_depth.png"],
                "music": [f"{s}_music.mp4", f"{s}_music.txt"],
                "assemble": [f"{pathlib.Path(src).name}_edit.mp4", "chapters.txt"],
                "grade": [f"{s}_graded{f.suffix}", f"{s}_grade.cube"],
                "screen": [f"{s}_screen.mp4", f"{s}_zooms.txt", f"{s}_check.jpg"],
                "uipop": [f"{s}_ui.mp4", f"{s}_check.jpg"],
                "model3d": [
                    f"{s}.glb",
                    f"{s}.usdz",
                    f"{s}.stl",
                    f"{s}_turntable.mp4",
                    f"{s}_preview.jpg",
                ],
                "rig": [
                    f"{s}_rig.glb",
                    f"{s}_idle.glb",
                    f"{s}_idle.fbx",
                    f"{s}_idle.mp4",
                    f"{s}_bones.jpg",
                ],
                "mograph": [f"{s}_mograph.mp4", "mograph_check.jpg"],
                "voiceover": [f"{s}_vo.mp4", f"{s}_vo.srt", f"{s}_vo.wav"],
                "mockup": [f"{s}_frame.jpg", "mockup_sheet.jpg"],
                "dub": [
                    f"{s}_en.mp4",
                    f"{s}_en.srt",
                    f"{s}_en.txt",
                    f"{s}_en_voice.wav",
                    "dub.txt",
                ],
                "beatcut": [
                    f"{pathlib.Path(src).name}_beatcut.mp4",
                    "cuts.txt",
                    "beats.txt",
                ],
                "brandguide": [
                    "brandguide.pdf",
                    "brandguide_01.png",
                    "brand_colors.css",
                ],
                "iconset": [
                    "icons/favicon.ico",
                    "icons/ios/ios-180.png",
                    "icons_sheet.jpg",
                ],
                "logomotion": [
                    "logo_pop.mp4",
                    "logo_pop.gif",
                    "logo_pop.json",
                    "logo_pop_check.jpg",
                ],
                "cull": ["cull.txt"],
                "retouch": [f"{s}_retouch.jpg", f"{s}_compare.jpg"],
                "optimize": [f"{s}.webp", f"{s}_web.jpg", "optimize.txt"],
                "contactsheet": [
                    "contactsheet.pdf",
                    "contactsheet_01.jpg",
                    "contactsheet.txt",
                ],
                "menu": [
                    "menu_a4_01.png",
                    "menu_post_01_4x5.jpg",
                    "menu_a4_01_print.pdf",
                ],
                "signage": [
                    f"{s}_rollup.jpg",
                    f"{s}_aframe.jpg",
                    f"print/{s}_rollup_print.pdf",
                    "signage.txt",
                ],
                "vector": [f"{s}.svg", f"{s}.pdf", f"{s}.eps", f"{s}_check.png"],
                "rmbg": [f"{s}_cutout.png"],
                "upscale": [f"{s}_x4.png"],
                "print": [
                    f"{s}_print.pdf",
                    f"{s}_print.tif",
                    f"{s}_proof.jpg",
                    "print.txt",
                ],
                "layout": [
                    f"{s}_post.jpg",
                    f"{s}_story.jpg",
                    f"print/{s}_A4_print.pdf",
                ],
            }[tool]
            if tool == "layout" and "A3" in env.get(
                "SIZE", ""
            ):  # a print size is a PNG
                made = [f"{s}_A3.png" if n.endswith("_story.jpg") else n for n in made]
            for name in made:
                (out / name).parent.mkdir(exist_ok=True)
                (out / name).write_text(tool)
        return 0, ""


class FactoryTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        d = pathlib.Path(self.tmp.name)
        self.src, self.out = d / "in", d / "out"
        self.src.mkdir()
        self.out.mkdir()
        (self.src / "talk.mp4").write_text("v")
        (self.src / "talk.txt").write_text("script")
        self.patch = mock.patch.dict(sys.modules, {"prod_ai": FAKE_AI})
        self.patch.start()

    def tearDown(self):
        self.patch.stop()
        self.tmp.cleanup()

    def go(self, env, tools=None, shape="9x16"):
        tools = tools or FakeTools()
        with (
            mock.patch.dict(os.environ, env),
            mock.patch.object(pf, "run", tools),
            mock.patch.object(
                pf, "shape_of", shape if callable(shape) else lambda f: shape
            ),  # the fake videos have no picture
            redirect_stdout(StringIO()),
        ):
            pf.factory(self.src, self.out)
        return tools

    def test_short_chains_every_clip_and_keeps_side_results(self):
        tools = self.go({"FACTORY": "short"})
        self.assertEqual([c[0] for c in tools.calls],
                         ["studio", "clips", "jumpcut", "captions", "posttext", "qc", "qc"])  # fmt: skip
        self.assertIn(
            "talk.txt", tools.calls[2][1]
        )  # the script reaches every step but studio
        self.assertNotIn("talk.txt", tools.calls[0][1])
        self.assertEqual(
            tools.calls[1][2]["SUBS"], "0"
        )  # the factory's default for clips
        made = sorted(p.name for p in self.out.iterdir())
        # short names prod post pairs: <name>_9x16.mp4 with <name>_tiktok.txt ...
        for name in ("talk_01_9x16.mp4", "talk_02_9x16.mp4", "talk_01_tiktok.txt", "talk_02_youtube.txt",
                     "qc.txt", "steps.txt", "factory.txt"):  # fmt: skip
            self.assertIn(name, made)
        record = json.loads((self.out / "factory.txt").read_text())
        self.assertEqual(record["made"]["talk_02_9x16.mp4"], "talk.mp4")

    def test_job_and_step_settings_win_over_factory_defaults(self):
        tools = self.go(
            {"FACTORY": "short", "CLIPS_SUBS": "1", "CLIPS_CLIPS": "5", "STYLE": "pop"}
        )
        clips = next(c for c in tools.calls if c[0] == "clips")
        self.assertEqual((clips[2]["SUBS"], clips[2]["CLIPS"]), ("1", "5"))
        self.assertEqual(
            next(c for c in tools.calls if c[0] == "captions")[2]["STYLE"], "pop"
        )
        self.assertNotIn(
            "CLIPS", next(c for c in tools.calls if c[0] == "captions")[2]
        )  # one step only

    def test_skip_and_optional_steps(self):
        tools = self.go({"FACTORY": "short", "SKIP": "studio,jumpcut"},
                        FakeTools(nothing=()))  # fmt: skip
        self.assertEqual(
            [c[0] for c in tools.calls if c[0] != "qc"],
            ["clips", "captions", "posttext"],
        )
        self.setUp()
        tools = self.go(
            {"FACTORY": "short"}, FakeTools(nothing=("jumpcut",))
        )  # optional: goes on
        self.assertIn("talk_01_9x16.mp4", [p.name for p in self.out.iterdir()])

    def test_a_main_step_that_makes_nothing_or_fails_stops(self):
        with self.assertRaises(SystemExit) as e:
            self.go({"FACTORY": "short"}, FakeTools(nothing=("captions",)))
        self.assertIn("captions made nothing", str(e.exception))
        with self.assertRaises(SystemExit) as e:
            self.go({"FACTORY": "short"}, FakeTools(fail="clips"))
        self.assertIn("clips failed", str(e.exception))

    def test_repurpose_runs_article_and_thumb_on_the_whole_video(self):
        tools = self.go({"FACTORY": "repurpose"})
        self.assertEqual(
            tools.calls[0][1], ["talk.mp4", "talk.txt"]
        )  # the pushed video, not a clip
        made = {p.name for p in self.out.iterdir()}
        self.assertTrue(
            {"talk_article.md", "talk_newsletter.txt", "talk_thumb1.jpg", "talk_1.jpg"}
            <= made
        )

    def test_podcast(self):
        tools = self.go({"FACTORY": "podcast"}, shape="")  # sound only: no shape
        self.assertEqual(tools.calls[0][2]["LUFS"], "-16")
        made = {p.name for p in self.out.iterdir()}
        self.assertTrue(
            {"talk_podcast.mp4", "talk_podcast.srt", "talk_podcast_article.md"} <= made,
            made,
        )

    def test_one_clip_keeps_the_plain_name(self):
        with mock.patch.object(FakeTools, "__call__", FakeTools.__call__):
            tools = FakeTools()
            real = tools.__call__

            def one_clip(tool, src, out, env):
                code, text = real(tool, src, out, env)
                if tool == "clips":
                    for f in pathlib.Path(out).glob("*_clip02*"):
                        f.unlink()
                return code, text

            self.go({"FACTORY": "short"}, one_clip)
        made = {p.name for p in self.out.iterdir()}
        self.assertTrue({"talk_9x16.mp4", "talk_tiktok.txt"} <= made, made)

    def test_bad_factory_and_skip(self):
        for env in ({"FACTORY": "nope"}, {"FACTORY": "short", "SKIP": "music"}):
            with self.assertRaises(SystemExit):
                self.go(env)


class ReviewCasesTest(FactoryTest):
    """Cases from the code review of the first version."""

    def test_music_pushed_with_the_video_is_not_a_main_file(self):
        (self.src / "song.mp3").write_text("a")
        tools = self.go({"FACTORY": "short"})
        clips = next(c for c in tools.calls if c[0] == "clips")
        self.assertIn("song.mp3", clips[1])  # it reaches the step as an extra
        self.assertNotIn("song_01_9x16.mp4", {p.name for p in self.out.iterdir()})

    def test_only_picks_pushed_files_and_is_not_passed_on(self):
        (self.src / "other.mp4").write_text("v")
        seen = []
        tools = FakeTools()

        def spy(tool, src, out, env):
            seen.append(env.get("ONLY"))
            return tools(tool, src, out, env)

        with mock.patch.object(
            FAKE_AI, "inputs", lambda src, kinds: [self.src / "talk.mp4"]
        ):
            self.go({"FACTORY": "short", "ONLY": "talk.mp4"}, spy)
        self.assertTrue(all(v is None for v in seen), seen)

    def test_the_script_follows_the_whole_video_not_its_clips(self):
        tools = self.go({"FACTORY": "short"})
        clips = next(c for c in tools.calls if c[0] == "clips")
        self.assertIn(
            "talk_studio.txt", clips[1]
        )  # the cleaned whole video keeps its script
        posttext = next(c for c in tools.calls if c[0] == "posttext")
        self.assertFalse(
            [n for n in posttext[1] if n.endswith("_captions.txt")]
        )  # a clip is not the script

    def test_a_dotted_name(self):
        (self.src / "talk.mp4").rename(self.src / "talk.v2.mp4")
        self.go({"FACTORY": "short"})
        self.assertIn("talk-v2_01_9x16.mp4", {p.name for p in self.out.iterdir()})

    def test_names_that_become_one_stop(self):
        (self.src / "talk 1.mp4").write_text("v")
        (self.src / "talk-1.mp4").write_text("v")
        with self.assertRaises(SystemExit) as e:
            self.go({"FACTORY": "short"})
        self.assertIn("talk 1.mp4", str(e.exception))

    def test_a_pushed_name_like_a_result_stops(self):
        (self.src / "talk_studio.mp4").write_text("v")
        with self.assertRaises(SystemExit) as e:
            self.go({"FACTORY": "short"})
        self.assertIn("talk_studio", str(e.exception))

    def test_article_links_follow_renamed_pictures(self):
        real = FakeTools()

        def with_links(tool, src, out, env):
            code, text = real(tool, src, out, env)
            if tool == "article":
                for f in pathlib.Path(out).glob("*_article.md"):
                    f.write_text(f"![a]({f.name.replace('_article.md', '_1.jpg')})")
            return code, text

        self.go({"FACTORY": "podcast"}, with_links, shape="")
        self.assertEqual(
            (self.out / "talk_podcast_article.md").read_text(),
            "![a](talk_podcast_1.jpg)",
        )

    def test_names_never_collide(self):
        names = pf.final_names(
            {
                "a1": pathlib.Path("x/a1.mp4"),
                "a2": pathlib.Path("x/a2.mp4"),
                "b": pathlib.Path("x/b.mp4"),
            },
            {"a1": "talk", "a2": "talk", "b": "talk_01"},
            "short",
        )
        self.assertEqual(len(set(names.values())), 3, names)

    def test_side_results_survive_a_later_failure(self):
        with self.assertRaises(SystemExit):
            self.go({"FACTORY": "repurpose"}, FakeTools(fail="captions"))
        made = {p.name for p in self.out.iterdir()}
        self.assertTrue(
            {"talk_article.md", "talk_thumb1.jpg", "steps.txt"} <= made, made
        )

    def test_names_with_glob_characters(self):
        (self.src / "talk.mp4").rename(self.src / "talk[1].mp4")
        (self.src / "talk.txt").unlink()
        self.go({"FACTORY": "short"})
        self.assertIn("talk-1-_01_9x16.mp4", {p.name for p in self.out.iterdir()})

    def test_a_video_left_out_never_replaces_a_step_input(self):
        (self.src / "talk_studio.mp4").write_text("old result")
        with mock.patch.object(
            FAKE_AI, "inputs", lambda src, kinds: [self.src / "talk.mp4"]
        ):
            tools = self.go({"FACTORY": "short", "ONLY": "talk.mp4"})
        clips = next(c for c in tools.calls if c[0] == "clips")
        self.assertIn("talk_studio.mp4", clips[1])  # the studio result, linked last

    def test_two_files_with_one_name_stop(self):
        (self.src / "talk.wav").write_text("a")
        with self.assertRaises(SystemExit) as e:
            self.go({"FACTORY": "podcast"}, shape="")
        self.assertIn("talk.mp4", str(e.exception))

    def test_a_setting_dropped_for_a_step_is_recorded(self):
        self.go({"FACTORY": "short", "CAPTIONS_ONLY": "x.mp4"})
        record = json.loads((self.out / "factory.txt").read_text())
        captions = next(r for r in record["steps"] if r["step"] == "captions")
        self.assertIsNone(captions["settings"]["ONLY"])

    def test_an_edited_srt_goes_along(self):
        (self.src / "talk.srt").write_text("1")
        tools = self.go({"FACTORY": "short", "SKIP": "studio,jumpcut"})
        self.assertIn("talk.srt", next(c for c in tools.calls if c[0] == "clips")[1])

    def test_podcast_keeps_the_article_pictures(self):
        self.go({"FACTORY": "podcast"}, shape="")
        self.assertIn("talk_podcast_1.jpg", {p.name for p in self.out.iterdir()})


class AdTest(unittest.TestCase):
    tearDown, go = FactoryTest.tearDown, FactoryTest.go  # not its tests

    def setUp(self):
        FactoryTest.setUp(self)
        for f in ("talk.mp4", "talk.txt"):
            (self.src / f).unlink()
        (self.src / "bottle.png").write_text("p")

    @staticmethod
    def shape(f):
        return "4x5" if "post" in f.name else "9x16"

    def test_post_text_is_written_once_per_scene(self):
        tools = self.go({"FACTORY": "ad"}, shape=self.shape)
        posttext = next(c for c in tools.calls if c[0] == "posttext")
        self.assertEqual(
            sorted(posttext[1]),
            ["bottle_scene_11_post.jpg", "bottle_scene_22_post.jpg"],
        )
        made = {p.name for p in self.out.iterdir()}
        for n in (
            "01",
            "02",
            "03",
            "04",
        ):  # every design still has its text, for prod post
            self.assertIn(f"bottle_{n}_instagram.txt", made)
        self.assertEqual((self.out / "bottle_02_instagram.txt").read_text(),
                         (self.out / "bottle_01_instagram.txt").read_text())  # fmt: skip

    def test_each_scene_gets_its_own_text_without_layout(self):
        tools = self.go({"FACTORY": "ad", "SKIP": "layout"}, shape=self.shape)
        posttext = next(c for c in tools.calls if c[0] == "posttext")
        self.assertEqual(
            sorted(posttext[1]), ["bottle_scene_11.png", "bottle_scene_22.png"]
        )

    def test_ad_makes_posts_stories_clips_and_post_text(self):
        tools = self.go({"FACTORY": "ad", "PROMPT": "on marble"}, shape=self.shape)
        self.assertEqual([c[0] for c in tools.calls],
                         ["product", "motion", "layout", "posttext"] + ["qc"] * 6)  # fmt: skip
        product, motion, layout = tools.calls[0], tools.calls[1], tools.calls[2]
        self.assertEqual(product[2]["ASPECT"], "4:5")
        self.assertEqual((motion[2]["ASPECT"], motion[2]["MOVE"]), ("9:16", "push"))
        self.assertEqual(layout[2]["SIZE"], "post,story")
        self.assertEqual(
            sorted(layout[1]), ["bottle_scene_11.png", "bottle_scene_22.png"]
        )
        made = {p.name for p in self.out.iterdir()}
        for name in ("bottle_01_4x5.jpg", "bottle_02_9x16.jpg", "bottle_03_4x5.jpg", "bottle_04_9x16.jpg",
                     "bottle_scene_11_push_9x16.mp4", "bottle_01_instagram.txt"):  # fmt: skip
            self.assertIn(name, made)
        self.assertNotIn("bottle_scene_11_depth.png", made)
        self.assertIn(
            "bottle_scene_11_A4_print.pdf", made
        )  # the print-shop files are kept

    def test_posttext_is_told_the_ad_text(self):
        steps = pf.FACTORIES["ad"]["steps"]
        st = next(s for s in steps if s["tool"] == "posttext")
        env = {
            "FACTORY": "ad",
            "TITLE": "เซรั่ม|ใน 7 วัน",
            "PRICE": "390.-",
            "CTA": "LINE @shop",
        }
        with mock.patch.dict(os.environ, env):
            self.assertEqual(
                pf.step_env(st, steps)["BRIEF"], "เซรั่ม ใน 7 วัน. 390.- LINE @shop"
            )
        with mock.patch.dict(os.environ, {"FACTORY": "ad"}):
            self.assertNotIn("BRIEF", pf.step_env(st, steps))
        with mock.patch.dict(os.environ, {**env, "BRIEF": "own"}):
            self.assertEqual(pf.step_env(st, steps)["BRIEF"], "own")

    def test_a_picture_left_out_is_not_a_product(self):
        (self.src / "logo.png").write_text("l")
        picked = lambda src, kinds: [pathlib.Path(src) / "bottle.png"]  # noqa: E731 - ONLY=bottle*
        with mock.patch.object(FAKE_AI, "inputs", picked):
            tools = self.go({"FACTORY": "ad"}, shape=self.shape)
        self.assertNotIn("logo.png", tools.calls[0][1])

    def test_a_video_is_not_an_ad_input(self):
        (self.src / "talk.mp4").write_text("v")
        tools = self.go({"FACTORY": "ad"}, shape=self.shape)
        self.assertEqual(tools.calls[0][1], ["bottle.png"])

    def test_a_mask_goes_along_and_is_not_a_product(self):
        (self.src / "bottle_mask.png").write_text("m")
        tools = self.go({"FACTORY": "ad"}, shape=self.shape)
        self.assertEqual(tools.calls[0][1], ["bottle.png"])
        self.assertEqual(
            sum(c[0] == "qc" for c in tools.calls), 6
        )  # one product, not two
        self.assertNotIn("bottle_mask.png", tools.calls[2][1])  # layout never sees it

    def test_a_dotted_product_keeps_its_mask(self):
        (self.src / "bottle.png").rename(self.src / "bottle.v2.png")
        (self.src / "bottle.v2_mask.png").write_text("m")
        tools = self.go({"FACTORY": "ad"}, shape=self.shape)
        self.assertEqual(tools.calls[0][1], ["bottle-v2.png"])

    def test_too_many_scenes_stop_before_any_work(self):
        for i in range(10):
            (self.src / f"p{i}.png").write_text("p")
        with self.assertRaises(SystemExit):
            tools = FakeTools()
            self.go({"FACTORY": "ad"}, tools=tools, shape=self.shape)
        self.assertEqual(tools.calls, [])  # 11 photos x 2 scenes > 20
        self.go({"FACTORY": "ad", "PRODUCT_COUNT": "1"}, shape=self.shape)
        self.go({"FACTORY": "ad", "SKIP": "motion"}, shape=self.shape)
        for i in range(10, 16):  # 16 photos: 32 scenes, more than layout takes
            (self.src / f"p{i}.png").write_text("p")
        with self.assertRaises(SystemExit):
            self.go({"FACTORY": "ad", "SKIP": "motion"}, shape=self.shape)
        self.go({"FACTORY": "ad", "SKIP": "motion,layout"}, shape=self.shape)

    def test_a_name_that_starts_another_stops_before_any_work(self):
        (self.src / "bottle_blue.png").write_text("p")
        tools = FakeTools()
        with self.assertRaises(SystemExit):
            self.go({"FACTORY": "ad"}, tools=tools, shape=self.shape)
        self.assertEqual(tools.calls, [])

    def test_a_product_named_layout_is_fine(self):
        (self.src / "bottle.png").rename(self.src / "layout.png")
        tools = self.go({"FACTORY": "ad"}, shape=self.shape)
        self.assertEqual(tools.calls[0][0], "product")

    def test_pages_and_carousel_are_refused(self):
        (self.src / "pages.txt").write_text("title: x")
        with self.assertRaises(SystemExit):
            self.go({"FACTORY": "ad"}, shape=self.shape)
        (self.src / "pages.txt").unlink()
        with self.assertRaises(SystemExit):
            self.go({"FACTORY": "ad", "LAYOUT_CAROUSEL": "1"}, shape=self.shape)

    def test_the_brief_takes_the_price_layout_got(self):
        steps = pf.FACTORIES["ad"]["steps"]
        st = next(s for s in steps if s["tool"] == "posttext")
        with mock.patch.dict(os.environ, {"PRICE": "390.-", "LAYOUT_PRICE": "290.-"}):
            self.assertEqual(pf.step_env(st, steps)["BRIEF"], "290.-")
        with mock.patch.dict(os.environ, {"PRICE": "390.-", "LAYOUT_PRICE": ""}):
            self.assertNotIn(
                "BRIEF", pf.step_env(st, steps)
            )  # no price on the picture, none in the text

    def test_clips_keep_their_shape_when_layout_is_skipped(self):
        self.go({"FACTORY": "ad", "SKIP": "layout"}, shape=self.shape)
        made = {p.name for p in self.out.iterdir()}
        self.assertTrue(any(n.endswith("_push_9x16.mp4") for n in made), made)


class JoinTest(unittest.TestCase):
    def test_parts_join_as_sentences(self):
        self.assertEqual(pf.join_said(["เซรั่ม", "390.-", "สั่งเลย"]), "เซรั่ม. 390.- สั่งเลย")
        self.assertEqual(pf.join_said(["ลด!", "วันนี้"]), "ลด! วันนี้")
        self.assertEqual(pf.join_said([]), "")


class MotionAdTest(unittest.TestCase):
    tearDown, go = FactoryTest.tearDown, FactoryTest.go  # not its tests
    ENV: typing.ClassVar[dict] = {
        "FACTORY": "motionad",
        "PROMPT": "on marble",
        "TITLE": "เซรั่มวิตามินซี|ผิวใสใน 7 วัน",
        "PRICE": "390.-|590.-",
        "CTA": "สั่งเลย|LINE @glow",
    }

    def setUp(self):
        FactoryTest.setUp(self)
        for f in ("talk.mp4", "talk.txt"):
            (self.src / f).unlink()
        (self.src / "bottle.png").write_text("p")

    def test_graphics_over_each_moving_scene(self):
        seen = []
        tools = FakeTools()

        def run(tool, src, out, env):
            seen.append(
                (
                    tool,
                    {
                        k: env.get(k)
                        for k in ("ASPECT", "TITLE", "PRICE", "DIM", "BRIEF")
                    },
                )
            )
            return tools(tool, src, out, env)

        self.go(self.ENV, tools=run, shape="9x16")
        self.assertEqual(
            [t for t, _ in seen][:5],
            ["product", "motion", "mograph", "music", "posttext"],
        )
        mograph = dict(seen)["mograph"]
        self.assertEqual(
            (mograph["ASPECT"], mograph["DIM"], mograph["PRICE"]),
            ("9:16", "0.2", "390.-|590.-"),
        )
        self.assertEqual(
            dict(seen)["posttext"]["BRIEF"],
            "เซรั่มวิตามินซี ผิวใสใน 7 วัน. 390.- 590.- สั่งเลย LINE @glow",  # | read as a space
        )
        made = {p.name for p in self.out.iterdir()}
        for name in (
            "bottle_01_9x16.mp4",
            "bottle_scene_11.png",
            "bottle_01_instagram.txt",
        ):
            self.assertIn(name, made)

    def test_a_pushed_script_reaches_mograph(self):
        (self.src / "mograph.txt").write_text("3 title ลดราคา\n")
        got = []
        tools = FakeTools()

        def run(tool, src, out, env):
            if tool == "mograph":
                got.append((pathlib.Path(src) / "mograph.txt").is_file())
            return tools(tool, src, out, env)

        env = {
            k: v for k, v in self.ENV.items() if k != "TITLE"
        }  # the script is enough
        with mock.patch.dict(os.environ, {}):
            self.go(env, tools=run, shape="9x16")
        self.assertEqual(got, [True])

    def test_the_post_text_is_told_the_script(self):
        (self.src / "mograph.txt").write_text(
            "3 title ลดราคา | วันนี้\n3 price 199.- | 299.-\n"
        )
        briefs = []
        tools = FakeTools()

        def run(tool, src, out, env):
            if tool == "posttext":
                briefs.append(env.get("BRIEF"))
            return tools(tool, src, out, env)

        with mock.patch.dict(os.environ, {}):
            self.go(self.ENV, tools=run, shape="9x16")
        self.assertEqual(briefs, ["ลดราคา วันนี้. 199.- 299.-"])

    def test_a_bad_script_stops_before_any_work(self):
        (self.src / "mograph.txt").write_text("3 wobble hi\n")
        tools = FakeTools()
        with mock.patch.dict(os.environ, {}), self.assertRaises(SystemExit):
            self.go(self.ENV, tools=tools, shape="9x16")
        self.assertEqual(tools.calls, [])

    def test_no_headline_stops_before_any_work(self):
        tools = FakeTools()
        env = {k: v for k, v in self.ENV.items() if k != "TITLE"}
        with self.assertRaises(SystemExit):
            self.go(env, tools=tools, shape="9x16")
        self.assertEqual(tools.calls, [])


class VideoAdTest(unittest.TestCase):
    tearDown, go = FactoryTest.tearDown, FactoryTest.go  # not its tests
    ENV: typing.ClassVar[dict] = {
        "FACTORY": "videoad",
        "PROMPT": "on marble",
        "TITLE": "Glow",
        "PRICE": "390.-",
        "CTA": "LINE @glow",
    }

    def setUp(self):
        FactoryTest.setUp(self)
        for f in ("talk.mp4", "talk.txt"):
            (self.src / f).unlink()
        (self.src / "bottle.png").write_text("p")

    def test_videoad_makes_a_moving_ad_per_scene(self):
        seen = []
        tools = FakeTools()

        def run(tool, src, out, env):
            seen.append(
                (
                    tool,
                    {
                        k: env.get(k)
                        for k in ("ASPECT", "MOVE", "TEXT", "MOOD", "BRIEF")
                    },
                )
            )
            return tools(tool, src, out, env)

        self.go(self.ENV, tools=run, shape="9x16")
        self.assertEqual(
            [t for t, _ in seen],
            ["product", "motion", "uipop", "music", "posttext", "qc", "qc"],
        )
        self.assertEqual(seen[0][1]["ASPECT"], "9:16")
        self.assertEqual(seen[2][1]["TEXT"], "390.- LINE @glow")
        made = {p.name for p in self.out.iterdir()}
        for name in (
            "bottle_01_9x16.mp4",
            "bottle_02_9x16.mp4",
            "bottle_01_instagram.txt",
            "bottle_scene_11.png",
        ):
            self.assertIn(name, made)

    def test_the_card_text_alone_and_a_skipped_card(self):
        env = {k: v for k, v in self.ENV.items() if k not in ("PRICE", "CTA")}
        self.go({**env, "UIPOP_TEXT": "ลด 20%"}, shape="9x16")
        self.go({**env, "SKIP": "uipop"}, shape="9x16")
        self.assertIn(
            "bottle_01.txt", {p.name for p in self.out.iterdir()}
        )  # the music credits

    def test_the_post_text_says_what_the_card_says(self):
        steps = pf.FACTORIES["videoad"]["steps"]
        st = next(s for s in steps if s["tool"] == "posttext")
        with mock.patch.dict(os.environ, {**self.ENV, "UIPOP_TEXT": "199 บาท"}):
            self.assertEqual(pf.step_env(st, steps)["BRIEF"], "Glow. 199 บาท")
        with mock.patch.dict(os.environ, self.ENV):
            self.assertEqual(pf.step_env(st, steps)["BRIEF"], "Glow. 390.- LINE @glow")

    def test_an_old_ui_txt_stops(self):
        (self.src / "ui.txt").write_text("0.5-2 notify Old | 99")
        with self.assertRaises(SystemExit):
            self.go(self.ENV, shape="9x16")

    def test_an_empty_step_prompt_stops(self):
        tools = FakeTools()
        with self.assertRaises(SystemExit):
            self.go({**self.ENV, "PRODUCT_PROMPT": ""}, tools=tools, shape="9x16")
        self.assertEqual(tools.calls, [])

    def test_without_the_scene_or_the_offer_it_stops_before_any_work(self):
        for drop in ("PROMPT", "PRICE"):
            env = {k: v for k, v in self.ENV.items() if k not in (drop, "CTA")}
            tools = FakeTools()
            with self.assertRaises(SystemExit):
                self.go(env, tools=tools, shape="9x16")
            self.assertEqual(tools.calls, [])


class PromoTest(unittest.TestCase):
    tearDown, go = FactoryTest.tearDown, FactoryTest.go  # not its tests
    ENV: typing.ClassVar[dict] = {
        "FACTORY": "promo",
        "PROMPT": "on marble",
        "TITLE": "Glow",
        "PRICE": "390.-",
    }

    def setUp(self):
        FactoryTest.setUp(self)
        for f in ("talk.mp4", "talk.txt"):
            (self.src / f).unlink()
        for n in ("bottle", "jar"):
            (self.src / f"{n}.png").write_text("p")

    def test_every_scene_becomes_one_ad(self):
        tools = self.go(self.ENV, shape="9x16")
        names = [c[0] for c in tools.calls]
        self.assertEqual(
            names, ["product", "motion", "assemble", "uipop", "music", "posttext", "qc"]
        )
        assemble = tools.calls[2]
        self.assertEqual(
            len([x for x in assemble[1] if x.endswith(".mp4")]), 4
        )  # 2 photos x 2 scenes
        made = {p.name for p in self.out.iterdir()}
        for name in (
            "promo_9x16.mp4",
            "promo_instagram.txt",
            "promo.txt",
            "bottle_scene_11.png",
        ):
            self.assertIn(name, made)
        record = json.loads((self.out / "factory.txt").read_text())
        self.assertEqual(record["made"]["promo_9x16.mp4"], "bottle.png, jar.png")

    def test_a_gather_step_must_make_one_file(self):
        class Twice(FakeTools):
            def __call__(self, tool, src, out, env):
                code, text = super().__call__(tool, src, out, env)
                if tool == "assemble":
                    (pathlib.Path(out) / "extra_edit.mp4").write_text("x")
                return code, text

        with self.assertRaises(SystemExit):
            self.go(self.ENV, tools=Twice(), shape="9x16")

    def test_too_many_photos_stop_before_any_work(self):
        for i in range(4):
            (self.src / f"p{i}.png").write_text("p")
        tools = FakeTools()
        with self.assertRaises(SystemExit):  # 6 photos x 2 scenes > 10
            self.go(self.ENV, tools=tools, shape="9x16")
        self.assertEqual(tools.calls, [])


class ShopBrandTest(unittest.TestCase):
    tearDown, go = FactoryTest.tearDown, FactoryTest.go  # not its tests

    def setUp(self):
        FactoryTest.setUp(self)
        for f in ("talk.mp4", "talk.txt"):
            (self.src / f).unlink()
        (self.src / "bottle.png").write_text("p")

    def test_shop_makes_a_white_main_picture_and_banners(self):
        seen = []
        tools = FakeTools()

        def run(tool, src, out, env):
            seen.append((tool, env.get("BG"), env.get("TITLE")))
            if tool == "rmbg":  # the fake rmbg writes the white picture too
                for f in pathlib.Path(src).iterdir():
                    (pathlib.Path(out) / f"{f.stem}_bg.jpg").write_text("w")
            return tools(tool, src, out, env)

        env = {
            "FACTORY": "shop",
            "PROMPT": "on marble",
            "TITLE": "เซรั่ม",
            "PRICE": "390.-",
        }
        self.go(env, tools=run, shape=lambda f: "1x1" if "square" in f.name else "4x5")
        self.assertEqual(
            [x[0] for x in seen][:4], ["rmbg", "product", "layout", "posttext"]
        )
        self.assertEqual(seen[0][1], "#FFFFFF")
        made = {p.name for p in self.out.iterdir()}
        for name in (
            "bottle_bg.jpg",
            "bottle_cutout.png",
            "bottle_cutout_scene_11.png",
        ):
            self.assertIn(name, made)

    def test_shop_keeps_white_and_tells_the_post_text_the_banner_words(self):
        steps = pf.FACTORIES["shop"]["steps"]
        env = {
            "FACTORY": "shop",
            "TITLE": "a",
            "LAYOUT_TITLE": "b",
            "PRICE": "1",
            "LAYOUT_PRICE": "2",
            "BG": "#112233",
        }
        with mock.patch.dict(os.environ, env):
            self.assertEqual(pf.step_env(steps[0], steps)["BG"], "#FFFFFF")
            post = next(s for s in steps if s["tool"] == "posttext")
            self.assertEqual(pf.step_env(post, steps)["BRIEF"], "b. 2")

    def test_fixed_settings_win_over_the_job(self):
        st = pf.step(
            "layout", makes="{s}_*.*", env={"SIZE": "post"}, fixed={"TITLE": ""}
        )
        with mock.patch.dict(
            os.environ, {"TITLE": "x", "LAYOUT_TITLE": "y", "SIZE": "story"}
        ):
            env = pf.step_env(st, [st])
        self.assertEqual((env["TITLE"], env["SIZE"]), ("", "story"))

    def test_brand_keeps_the_vectors_and_mockups(self):
        tools = FakeTools()
        self.go({"FACTORY": "brand"}, tools=tools, shape="")
        self.assertEqual(
            [c[0] for c in tools.calls if c[0] != "qc"],
            ["vector", "mockup", "brandguide", "iconset", "logomotion"],
        )  # the logo: a print file, no qc
        made = {p.name for p in self.out.rglob("*")}
        for name in (
            "bottle_brand_frame.jpg",
            "bottle_brand.png",
            "brandguide.pdf",
            "favicon.ico",
            "logo_pop.mp4",
        ):
            self.assertIn(name, made)

    def test_photoshoot_retouches_and_keeps_the_delivery(self):
        tools = FakeTools()
        self.go({"FACTORY": "photoshoot"}, tools=tools, shape="")
        self.assertEqual(
            [c[0] for c in tools.calls if c[0] != "qc"],
            ["cull", "retouch", "optimize", "contactsheet"],
        )
        made = {p.name for p in self.out.rglob("*")}
        for name in ("cull.txt", "contactsheet.pdf", "optimize.txt"):
            self.assertIn(name, made)

    def test_contactsheet_is_headed_with_the_project(self):
        for said, headed in ((None, self.src.name), ("Bangkok", "Bangkok")):
            for f in self.out.iterdir():
                if f.is_file():
                    f.unlink()
            tools, seen = FakeTools(), []

            def run(tool, src, out, env, tools=tools, seen=seen):
                if tool == "contactsheet":
                    seen.append(env.get("TITLE"))
                return tools(tool, src, out, env)

            job = {"FACTORY": "photoshoot"} | ({"TITLE": said} if said else {})
            self.go(job, tools=run, shape="")
            self.assertEqual(seen, [headed])

    def test_restaurant_menu_only_with_a_menu(self):
        tools = FakeTools()
        self.go({"FACTORY": "restaurant", "TITLE": "x"}, tools=tools, shape="")
        self.assertNotIn(
            "menu", [c[0] for c in tools.calls]
        )  # no menu.txt pushed: left out
        (self.src / "menu.txt").write_text("section a\n- b | 1\n")
        tools = FakeTools()
        for f in self.out.iterdir():
            if f.is_file():
                f.unlink()
        self.go({"FACTORY": "restaurant", "TITLE": "x"}, tools=tools, shape="")
        self.assertIn("menu", [c[0] for c in tools.calls])

    def test_event_makes_signs(self):
        tools = FakeTools()
        self.go({"FACTORY": "event", "TITLE": "x"}, tools=tools, shape="")
        self.assertEqual(
            [c[0] for c in tools.calls if c[0] != "qc"], ["layout", "mockup", "signage"]
        )
        made = {p.name for p in self.out.rglob("*")}
        self.assertIn("signage.txt", made)


class VideoFactoryTest(unittest.TestCase):
    tearDown, go = FactoryTest.tearDown, FactoryTest.go

    def setUp(self):
        FactoryTest.setUp(self)

    def test_youtube_cuts_then_writes_for_the_cut(self):
        tools = FakeTools()
        self.go({"FACTORY": "youtube"}, tools=tools)
        order = [c[0] for c in tools.calls if c[0] != "qc"]
        self.assertEqual(order, ["studio", "jumpcut", "subs", "thumb", "posttext"])
        made = {p.name for p in self.out.iterdir()}
        self.assertTrue(any(n.endswith(".srt") for n in made))

    def test_localization_writes_in_the_dub_language(self):
        tools = FakeTools()
        self.go({"FACTORY": "localization", "DUB_TO": "ja"}, tools=tools)
        self.assertEqual(
            [c[0] for c in tools.calls if c[0] != "qc"], ["dub", "posttext"]
        )
        with mock.patch.dict(os.environ, {"FACTORY": "localization", "DUB_TO": "ja"}):
            _name, steps = pf.recipe()
            post = next(x for x in steps if x["tool"] == "posttext")
            self.assertEqual(pf.step_env(post, steps)["TEXT_LANG"], "ja")


class GameAssetTest(unittest.TestCase):
    tearDown, go = FactoryTest.tearDown, FactoryTest.go  # not its tests

    def setUp(self):
        FactoryTest.setUp(self)
        for f in ("talk.mp4", "talk.txt"):
            (self.src / f).unlink()
        (self.src / "hero.png").write_text("p")

    def test_a_model_with_bones_and_moves(self):
        seen = []
        tools = FakeTools()

        def run(tool, src, out, env):
            seen.append((tool, env.get("MOVE")))
            return tools(tool, src, out, env)

        self.go({"FACTORY": "gameasset"}, tools=run, shape="")
        self.assertEqual([t for t, _ in seen][:2], ["model3d", "rig"])
        self.assertEqual(dict(seen)["rig"], "idle,walk")
        made = {p.name for p in self.out.iterdir()}
        self.assertIn("hero_gameasset.glb", made)
        for part in ("_idle.fbx", "_rig.glb", "_bones.jpg", ".usdz", "_turntable"):
            self.assertTrue(any(part in n for n in made), (part, made))
        qc = (self.out / "qc.txt").read_text()
        self.assertIn("hero_gameasset.glb: a 3D model", qc)

    def test_an_old_model_in_the_project_does_not_reach_rig(self):
        (self.src / "hero.fbx").write_text("old")
        got = []
        tools = FakeTools()

        def run(tool, src, out, env):
            if tool == "rig":
                got.append(sorted(p.name for p in pathlib.Path(src).iterdir()))
            return tools(tool, src, out, env)

        self.go({"FACTORY": "gameasset"}, tools=run, shape="")
        self.assertEqual(got, [["hero.glb"]])

    def test_too_many_pictures_stop_before_any_work(self):
        for i in range(6):
            (self.src / f"thing{i}.png").write_text("p")
        tools = FakeTools()
        with self.assertRaises(SystemExit):
            self.go({"FACTORY": "gameasset"}, tools=tools, shape="")
        self.assertEqual(tools.calls, [])


class PrintableTest(unittest.TestCase):
    tearDown, go = FactoryTest.tearDown, FactoryTest.go  # not its tests

    def setUp(self):
        FactoryTest.setUp(self)
        for f in ("talk.mp4", "talk.txt"):
            (self.src / f).unlink()
        (self.src / "lanterns.png").write_text("p")

    def test_a_digital_download_pack(self):
        tools = self.go(
            {"FACTORY": "printable", "TITLE": "Printable wall art"},
            shape=lambda f: "1x1" if "square" in f.name else "4x5",
        )
        self.assertEqual(
            [c[0] for c in tools.calls][:5],
            ["upscale", "print", "mockup", "layout", "posttext"],
        )
        made = {p.name for p in self.out.iterdir()}
        for name in (
            "lanterns_x4.png",
            "lanterns_x4_print.pdf",
            "lanterns_x4_proof.jpg",
            "lanterns_x4_frame.jpg",
        ):
            self.assertIn(name, made)
        self.assertTrue(any(n.endswith("_instagram.txt") for n in made), made)

    def test_no_headline_stops_before_any_work(self):
        tools = FakeTools()
        with self.assertRaises(SystemExit):
            self.go({"FACTORY": "printable"}, tools=tools, shape="")
        self.assertEqual(tools.calls, [])


class PosterTest(unittest.TestCase):
    tearDown, go = FactoryTest.tearDown, FactoryTest.go  # not its tests

    def setUp(self):
        FactoryTest.setUp(self)
        for f in ("talk.mp4", "talk.txt"):
            (self.src / f).unlink()
        (self.src / "concert.jpg").write_text("p")

    def test_a_poster_with_its_print_files_and_a_framed_preview(self):
        seen = []
        tools = FakeTools()

        def run(tool, src, out, env):
            seen.append((tool, env.get("SIZE"), env.get("ON")))
            return tools(tool, src, out, env)

        self.go(
            {"FACTORY": "poster", "TITLE": "คอนเสิร์ต"},
            tools=run,
            shape=lambda f: "4x5" if "post" in f.name else "",
        )
        self.assertEqual([t for t, *_ in seen], ["layout", "mockup", "qc"])
        self.assertEqual(seen[0][1], "A3,post")
        self.assertEqual(seen[1][2], "frame")
        made = {p.name for p in self.out.iterdir()}
        self.assertTrue(any(n.endswith("_frame.jpg") for n in made), made)
        self.assertTrue(any(n.endswith("_print.pdf") for n in made), made)
        self.assertEqual(
            [t for t, *_ in seen].count("qc"), 1
        )  # the post; the print poster is not an app file
        self.assertIn("a print file", (self.out / "qc.txt").read_text())

    def test_the_frame_is_made_once_per_picture(self):
        seen = []
        tools = FakeTools()

        def run(tool, src, out, env):
            seen.append((tool, sorted(pathlib.Path(src).iterdir()) if out else []))
            return tools(tool, src, out, env)

        self.go({"FACTORY": "poster", "TITLE": "x"}, tools=run, shape="")
        mockup = next(x for t, x in seen if t == "mockup")
        self.assertEqual(len([f for f in mockup if f.suffix in (".jpg", ".png")]), 1)

    def test_one_frame_per_picture_and_no_carousel(self):
        self.go({"FACTORY": "poster", "TITLE": "x"}, shape="")
        frames = [p.name for p in self.out.iterdir() if p.name.endswith("_frame.jpg")]
        self.assertEqual(len(frames), 1, frames)
        with self.assertRaises(SystemExit):
            self.go(
                {"FACTORY": "poster", "TITLE": "x", "LAYOUT_CAROUSEL": "1"}, shape=""
            )

    def test_no_title_stops_before_any_work(self):
        tools = FakeTools()
        with self.assertRaises(SystemExit):
            self.go({"FACTORY": "poster"}, tools=tools, shape="")
        self.assertEqual(tools.calls, [])


class GraphicTest(unittest.TestCase):
    tearDown, go = FactoryTest.tearDown, FactoryTest.go  # not its tests

    def setUp(self):
        FactoryTest.setUp(self)
        for f in ("talk.mp4", "talk.txt"):
            (self.src / f).unlink()
        for n in ("a", "b"):
            (self.src / f"{n}.jpg").write_text("p")

    @staticmethod
    def shape(f):
        return "4x5" if "post" in f.name else "9x16"

    def test_graphic_grades_then_lays_out_each_picture(self):
        tools = self.go({"FACTORY": "graphic", "TITLE": "ลด 50%"}, shape=self.shape)
        self.assertEqual(
            [c[0] for c in tools.calls], ["grade", "layout", "posttext"] + ["qc"] * 4
        )
        layout = tools.calls[1]
        self.assertEqual(sorted(layout[1]), ["a_graded.jpg", "b_graded.jpg"])
        self.assertEqual(layout[2]["SIZE"], "post,story")
        made = {p.name for p in self.out.iterdir()}
        for name in (
            "a_01_4x5.jpg",
            "a_02_9x16.jpg",
            "b_01_4x5.jpg",
            "b_02_9x16.jpg",
            "a_01_instagram.txt",
        ):
            self.assertIn(name, made)

    def test_the_reference_goes_on_as_it_was(self):
        tools = self.go(
            {"FACTORY": "graphic"},
            tools=FakeTools(nothing=("grade",)),
            shape=self.shape,
        )
        self.assertEqual(sorted(tools.calls[1][1]), ["a.jpg", "b.jpg"])

    def test_too_many_pictures_stop_before_any_work(self):
        for i in range(29):
            (self.src / f"p{i}.jpg").write_text("p")
        tools = FakeTools()
        with self.assertRaises(SystemExit):
            self.go({"FACTORY": "graphic"}, tools=tools, shape=self.shape)
        self.assertEqual(tools.calls, [])

    def test_one_picture_leaves_grade_out(self):
        (self.src / "b.jpg").unlink()
        tools = self.go({"FACTORY": "graphic"}, shape=self.shape)
        self.assertEqual(tools.calls[0][0], "layout")

    def test_one_picture_with_a_look_is_graded(self):
        (self.src / "b.jpg").unlink()
        tools = self.go({"FACTORY": "graphic", "GRADE_LUT": "film"}, shape=self.shape)
        self.assertEqual(tools.calls[0][0], "grade")

    def test_one_picture_with_a_look_is_not_matched(self):
        (self.src / "b.jpg").unlink()
        seen = []
        tools = FakeTools()

        def run(tool, src, out, env):
            seen.append((tool, env.get("MATCH"), env.get("LUT")))
            return tools(tool, src, out, env)

        self.go(
            {"FACTORY": "graphic", "GRADE_LUT": "film"}, tools=run, shape=self.shape
        )
        self.assertEqual(seen[0], ("grade", None, "film"))

    def test_one_picture_keeps_its_own_reference(self):
        (self.src / "b.jpg").unlink()
        tools = self.go(
            {"FACTORY": "graphic", "GRADE_MATCH": "ref.jpg"}, shape=self.shape
        )
        self.assertEqual(tools.calls[0][0], "grade")

    def test_a_reference_left_out_by_only_reaches_grade(self):
        (self.src / "ref.jpg").write_text("r")
        picked = lambda src, kinds: [
            pathlib.Path(src) / "a.jpg",
            pathlib.Path(src) / "b.jpg",
        ]  # noqa: E731
        with mock.patch.object(FAKE_AI, "inputs", picked):
            tools = self.go(
                {"FACTORY": "graphic", "GRADE_MATCH": "ref.jpg"}, shape=self.shape
            )
        self.assertIn("ref.jpg", tools.calls[0][1])
        self.assertNotIn("ref.jpg", tools.calls[1][1])

    def test_a_graded_name_stops_before_any_work(self):
        (self.src / "b.jpg").rename(self.src / "b_graded.jpg")
        tools = FakeTools()
        with self.assertRaises(SystemExit):
            self.go({"FACTORY": "graphic"}, tools=tools, shape=self.shape)
        self.assertEqual(tools.calls, [])

    def test_a_picture_named_like_a_step_stops_before_any_work(self):
        (self.src / "b.jpg").rename(self.src / "layout.jpg")
        tools = FakeTools()
        with self.assertRaises(SystemExit):
            self.go({"FACTORY": "graphic"}, tools=tools, shape=self.shape)
        self.assertEqual(tools.calls, [])

    def test_carousel_is_refused(self):
        with self.assertRaises(SystemExit):
            self.go({"FACTORY": "graphic", "CAROUSEL": "1"}, shape=self.shape)


class DemoTest(unittest.TestCase):
    tearDown, go = FactoryTest.tearDown, FactoryTest.go  # not its tests

    def setUp(self):
        FactoryTest.setUp(self)
        (self.src / "talk.txt").unlink()
        (self.src / "talk.mp4").rename(self.src / "app.mp4")

    def test_demo_without_cards_leaves_uipop_out(self):
        tools = self.go({"FACTORY": "demo"}, shape="16x9")
        self.assertEqual(
            [c[0] for c in tools.calls],
            ["screen", "captions", "posttext", "thumb", "qc"],
        )
        made = {p.name for p in self.out.iterdir()}
        self.assertIn("app_16x9.mp4", made)
        self.assertIn("app_thumb1.jpg", made)
        record = json.loads((self.out / "factory.txt").read_text())
        self.assertTrue(record["steps"][1]["left out"])

    def test_the_rights_name_the_voice_that_read_the_script(self):
        (self.src / "app_vo.txt").write_text("สวัสดี")
        fake = FakeTools()

        def read(tool, src, out, env):
            if tool == "voiceover":
                (out / "_voice.json").write_text('{"engine": "gemini"}')
            return fake(tool, src, out, env)

        self.go({"FACTORY": "demo"}, tools=read, shape="16x9")
        self.assertIn("voiceover", [c[0] for c in fake.calls])
        names = [p[0] for p in prod_rights.parts_for("voiceover", {}, self.out)]
        self.assertIn("Gemini", names[0])

    def test_the_cards_follow_the_recording_under_its_new_name(self):
        (self.src / "app_ui.txt").write_text("0.5-2 notify App | hi")
        tools = self.go({"FACTORY": "demo"}, shape="16x9")
        uipop = next(c for c in tools.calls if c[0] == "uipop")
        self.assertIn("app_screen_ui.txt", uipop[1])
        self.assertIn("app_screen.mp4", uipop[1])
        captions = next(c for c in tools.calls if c[0] == "captions")
        self.assertIn("app_screen_ui.mp4", captions[1])

    def test_only_the_recordings_with_cards_get_them(self):
        (self.src / "b.mp4").write_text("v")
        (self.src / "app_ui.txt").write_text("0.5-2 notify App | hi")
        tools = self.go({"FACTORY": "demo"}, shape="16x9")
        uipop = next(c for c in tools.calls if c[0] == "uipop")
        self.assertNotIn("b_screen.mp4", uipop[1])
        captions = next(c for c in tools.calls if c[0] == "captions")
        self.assertIn("b_screen.mp4", captions[1])  # it goes on as it was
        self.assertIn("app_screen_ui.mp4", captions[1])

    def test_one_file_pushed_takes_the_shared_cards_along(self):
        (self.src / "ui.txt").write_text("0.5-2 notify App | hi")
        tools = FakeTools()
        with (
            mock.patch.dict(os.environ, {"FACTORY": "demo"}),
            mock.patch.object(pf, "run", tools),
            mock.patch.object(pf, "shape_of", lambda f: "16x9"),
            redirect_stdout(StringIO()),
        ):
            pf.factory(self.src / "app.mp4", self.out)
        uipop = next(c for c in tools.calls if c[0] == "uipop")
        self.assertIn("ui.txt", uipop[1])

    def test_a_name_like_a_result_stops_before_any_work(self):
        (self.src / "app.mp4").rename(self.src / "login_screen.mp4")
        tools = FakeTools()
        with self.assertRaises(SystemExit):
            self.go({"FACTORY": "demo"}, tools=tools, shape="16x9")
        self.assertEqual(tools.calls, [])

    def test_an_edited_srt_reaches_captions_under_the_new_name(self):
        (self.src / "app.srt").write_text("1\n00:00:01,000 --> 00:00:02,000\nhi\n")
        tools = self.go({"FACTORY": "demo"}, shape="16x9")
        captions = next(c for c in tools.calls if c[0] == "captions")
        self.assertIn("app_screen.srt", captions[1])

    def test_edited_zooms_and_srt_follow_a_dotted_name(self):
        (self.src / "app.mp4").rename(self.src / "app.v2.mp4")
        (self.src / "app.v2_zooms.txt").write_text("1 2 3 4")
        (self.src / "app.v2.srt").write_text("1\n00:00:01,000 --> 00:00:02,000\nhi\n")
        tools = self.go({"FACTORY": "demo"}, shape="16x9")
        screen, posttext = (
            tools.calls[0],
            next(c for c in tools.calls if c[0] == "posttext"),
        )
        self.assertIn("app-v2_zooms.txt", screen[1])
        self.assertIn("app-v2_screen_captions.srt", posttext[1])

    def test_old_recipes_still_take_a_name_like_a_result(self):
        (self.src / "app.mp4").rename(self.src / "talk_studio.mp4")
        FactoryTest.go(self, {"FACTORY": "podcast"}, shape="")

    def test_ui_txt_is_no_script_when_uipop_is_skipped(self):
        (self.src / "app.mp4").rename(self.src / "ui.mp4")
        (self.src / "ui.txt").write_text("0.5-2 notify App | hi")
        tools = self.go({"FACTORY": "demo", "SKIP": "uipop"}, shape="16x9")
        posttext = next(c for c in tools.calls if c[0] == "posttext")
        self.assertNotIn("ui_screen.txt", posttext[1])

    def test_screen_makes_16x9_and_a_vtt_follows(self):
        (self.src / "app.vtt").write_text("WEBVTT\n")
        tools = self.go({"FACTORY": "demo"}, shape="16x9")
        self.assertEqual(tools.calls[0][2]["ASPECT"], "16:9")
        captions = next(c for c in tools.calls if c[0] == "captions")
        self.assertIn("app_screen.vtt", captions[1])

    def test_cards_reach_only_uipop(self):
        (self.src / "app_ui.txt").write_text("0.5-2 notify App | hi")
        tools = self.go({"FACTORY": "demo", "SKIP": "screen,captions"}, shape="16x9")
        for c in tools.calls:
            if c[0] not in ("uipop", "qc"):
                self.assertNotIn("app_ui.txt", c[1], c[0])

    def test_a_background_picture_reaches_screen_not_the_side_steps(self):
        (self.src / "bg.png").write_text("p")
        tools = self.go({"FACTORY": "demo"}, shape="16x9")
        self.assertIn("bg.png", tools.calls[0][1])
        for c in tools.calls:
            if c[0] in ("posttext", "thumb"):
                self.assertNotIn("bg.png", c[1], c[0])

    def test_ui_txt_is_not_a_script(self):
        (self.src / "app.mp4").rename(self.src / "ui.mp4")
        (self.src / "ui.txt").write_text("0.5-2 notify App | hi")
        tools = self.go({"FACTORY": "demo"}, shape="16x9")
        posttext = next(c for c in tools.calls if c[0] == "posttext")
        self.assertNotIn("ui_screen_ui.txt", posttext[1])
        self.assertNotIn("ui_screen.txt", posttext[1])

    def test_a_voice_over_and_its_script_reach_captions(self):
        (self.src / "app_vo.txt").write_text("สวัสดีครับ", encoding="utf-8")
        (self.src / "app.srt").write_text("1\n00:00:01,000 --> 00:00:02,000\nเก่า\n")
        tools = self.go({"FACTORY": "demo"}, shape="16x9")
        names = [c[0] for c in tools.calls]
        self.assertEqual(names[:3], ["screen", "voiceover", "captions"])
        vo, captions = tools.calls[1], tools.calls[2]
        self.assertIn("app_screen_vo.txt", vo[1])
        self.assertIn("app_screen_vo.mp4", captions[1])
        self.assertIn(
            "app_screen_vo.srt", captions[1]
        )  # the script's timing, not the pushed srt's
        self.assertNotIn(
            "app_screen_vo.txt", next(c for c in tools.calls if c[0] == "posttext")[1]
        )
        posttext = next(c for c in tools.calls if c[0] == "posttext")
        self.assertIn(
            "app_screen_vo_captions.srt", posttext[1]
        )  # the voice words reach the post text

    def test_a_clip_named_like_a_voice_over_is_fine(self):
        (self.src / "app.mp4").rename(self.src / "app_vo.mp4")
        tools = self.go({"FACTORY": "demo"}, shape="16x9")
        self.assertEqual(tools.calls[0][0], "screen")

    def test_no_script_leaves_the_voice_over_out(self):
        tools = self.go({"FACTORY": "demo"}, shape="16x9")
        self.assertNotIn("voiceover", [c[0] for c in tools.calls])

    def test_a_shared_ui_txt_takes_every_recording(self):
        (self.src / "b.mp4").write_text("v")
        (self.src / "ui.txt").write_text("0.5-2 notify App | hi")
        tools = self.go({"FACTORY": "demo"}, shape="16x9")
        uipop = next(c for c in tools.calls if c[0] == "uipop")
        self.assertIn("b_screen.mp4", uipop[1])
        self.assertIn("app_screen.mp4", uipop[1])


class RecipeFileTest(unittest.TestCase):
    """Recipes written as YAML files, run like the built-in ones."""

    GOOD = """
media: image
does: square shop pictures with the text
takes: product photos
requires:
  layout.TITLE: TITLE='the headline'
steps:
  - tool: layout
    makes: "{s}_*.*"
    env: {SIZE: square, ACCENT: first}
    note: a 1:1 picture for the shop
  - tool: posttext
    side: true
    on: current
    keep: ["{s}_instagram.txt"]
"""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = pathlib.Path(self.tmp.name)
        self.saved = dict(pf.FACTORIES)

    def tearDown(self):
        pf.FACTORIES.clear()
        pf.FACTORIES.update(self.saved)
        self.tmp.cleanup()

    def write(self, name, text):
        path = self.dir / name
        path.write_text(text, encoding="utf-8")
        return path

    def test_a_recipe_file_is_read_like_a_built_in_factory(self):
        name, f = pf.load_recipe(self.write("shop-square.yaml", self.GOOD))
        self.assertEqual(name, "shop-square")
        self.assertEqual([s["tool"] for s in f["steps"]], ["layout", "posttext"])
        self.assertEqual(f["steps"][0]["env"], {"SIZE": "square", "ACCENT": "first"})
        self.assertEqual(f["steps"][1]["on"], "current")  # YAML reads on: as true
        self.assertEqual(f["requires"], {("layout", "TITLE"): "TITLE='the headline'"})

    def test_every_tool_of_a_built_in_factory_may_be_in_a_recipe(self):
        used = {
            s["tool"]
            for name in pf.BUILT_IN
            if name in pf.FACTORIES
            for s in pf.FACTORIES[name]["steps"]
        }
        self.assertIn(
            "upscale", used
        )  # its row in prod_ai.py is a plain function, not a lambda
        self.assertEqual(used - pf.runnable_tools(), set())
        self.assertNotIn("voice", pf.runnable_tools())  # takes one file, not a folder

    def test_mistakes_are_named(self):
        cases = {
            "x.yaml": (
                "media: image\nsteps: [{tool: nosuch, makes: a}]",
                "a factory can run",
            ),
            "y.yaml": ("media: image\nsteps: [{tool: layout}]", "says what it makes"),
            "z.yaml": (
                "media: image\nsteps: [{tool: posttext, side: true}]",
                "what to keep",
            ),
            "w.yaml": ("media: film\nsteps: [{tool: layout, makes: a}]", "media:"),
            "v.yaml": (
                "media: image\ncolour: red\nsteps: [{tool: layout, makes: a}]",
                "unknown key colour",
            ),
            "ad.yaml": (self.GOOD, "built-in"),
            "Bad Name.yaml": (self.GOOD, "small letters"),
            "list.yaml": (self.GOOD, "taken"),
            "i.yaml": (
                "media: image\nsteps: [{tool: layout, makes: a, 'on': input}]",
                "side step only",
            ),
            "p.yaml": (
                "media: image\nsteps: [{tool: i2v, makes: a}]",
                "paid cloud tool",
            ),
            "t.yaml": (
                "media: video\nsteps: [{tool: tts, makes: a}]",
                "a factory can run",
            ),
            "m.yaml": (
                "media: image\nsteps: [{tool: layout, makes: [a]}]",
                "makes is one text",
            ),
            "e.yaml": (
                "media: image\nsteps: [{tool: layout, makes: a, env: [A=B]}]",
                "a mapping",
            ),
            "o.yaml": (
                "media: image\nsteps: [{tool: mockup, makes: a, env: {ON: frame}}]",
                "in quotes",
            ),
        }
        for file, (text, why) in cases.items():
            with self.assertRaises(ValueError) as e:
                pf.load_recipe(self.write(file, text))
            self.assertIn(why, str(e.exception), file)

    def test_the_folder_adds_good_ones_and_names_the_broken(self):
        self.write("shop-square.yaml", self.GOOD)
        self.write("broken.yaml", "media: image\nsteps: []")
        broken = pf.use_recipes(self.dir)
        self.assertIn("shop-square", pf.FACTORIES)
        self.assertIn("broken.yaml", broken)

    def test_one_bad_file_never_stops_the_list_and_two_files_for_a_name_are_refused(
        self,
    ):
        self.write(
            "odd.yaml", "media: image\nsteps: [{tool: layout, makes: a, env: [A=B]}]"
        )
        self.write("myshop.yaml", self.GOOD)
        self.write("myshop.yml", self.GOOD)
        broken = pf.use_recipes(self.dir)
        self.assertEqual(sorted(broken), ["myshop.yaml", "myshop.yml", "odd.yaml"])
        self.assertNotIn("myshop", pf.FACTORIES)

    def test_a_file_named_like_a_built_in_never_stops_it(self):
        self.write("short.yaml", self.GOOD)
        with (
            mock.patch.object(pf, "RECIPES", self.dir),
            mock.patch.dict(os.environ, {"FACTORY": "short"}),
        ):
            name, _steps = pf.recipe()
        self.assertEqual(name, "short")
        self.assertIs(pf.FACTORIES["short"], self.saved["short"])

    def test_least_holds_for_any_step(self):
        self.write(
            "pair.yaml",
            "media: image\nsteps:\n  - {tool: mockup, makes: '{s}_frame.jpg', least: 2}\n",
        )
        mine = self.tmp
        FactoryTest.setUp(self)
        try:
            for f in ("talk.mp4", "talk.txt"):
                (self.src / f).unlink()
            (self.src / "a.png").write_text("p")
            with mock.patch.object(pf, "RECIPES", self.dir):
                tools = FactoryTest.go(self, {"FACTORY": "pair"}, shape="")
            self.assertNotIn(
                "mockup", [c[0] for c in tools.calls]
            )  # one picture: left out
        finally:
            FactoryTest.tearDown(self)
            self.tmp = mine

    def test_a_recipe_file_runs(self):
        self.write("shop-square.yaml", self.GOOD)
        mine = self.tmp  # FactoryTest.setUp makes its own
        FactoryTest.setUp(self)
        try:
            for f in ("talk.mp4", "talk.txt"):
                (self.src / f).unlink()
            (self.src / "bottle.png").write_text("p")
            with mock.patch.object(pf, "RECIPES", self.dir):
                tools = FactoryTest.go(
                    self, {"FACTORY": "shop-square", "TITLE": "x"}, shape="1x1"
                )
            self.assertEqual([c[0] for c in tools.calls][:2], ["layout", "posttext"])
            with (
                mock.patch.object(pf, "RECIPES", self.dir),
                self.assertRaises(SystemExit),
            ):
                FactoryTest.go(
                    self, {"FACTORY": "shop-square"}, shape="1x1"
                )  # no TITLE
        finally:
            FactoryTest.tearDown(self)
            self.tmp = mine


class RecipeTest(unittest.TestCase):
    def test_every_step_is_a_prod_ai_tool_with_a_pattern(self):
        for name, f in pf.FACTORIES.items():
            for s in f["steps"]:
                self.assertIn(s["tool"], pt.CAPS, (name, s["tool"]))
                self.assertTrue(
                    s["side"] or s["makes"], (name, s["tool"])
                )  # a main step says what goes on
                self.assertTrue(
                    not s["side"] or s["keep"], (name, s["tool"])
                )  # a side step keeps something

    def test_media_kinds_match_prod_ai(self):
        src = (HERE / "prod_ai.py").read_text(encoding="utf-8")
        for name in ("VIDEO", "AUDIO", "IMAGE"):
            m = re.search(rf"^{name} = (\{{.*\}})$", src, re.MULTILINE)
            self.assertEqual(ast.literal_eval(m.group(1)), getattr(pf, name), name)

    def test_list(self):
        buf = StringIO()
        with redirect_stdout(buf):
            pf.describe(as_json=True)
        rows = json.loads(buf.getvalue())
        self.assertEqual([r["name"] for r in rows], [*pf.FACTORIES, *pf.KITS])
        self.assertTrue(all(r["cmd"].startswith("prod factory ") for r in rows))


class KitTest(unittest.TestCase):
    def test_kits_name_real_tools(self):
        tools = {e["name"] for e in pt.registry()}
        for name, kit in pf.KITS.items():
            self.assertNotIn(name, pf.FACTORIES)
            for tool, pattern, whole, note in kit["steps"]:
                self.assertIn(tool, tools, f"{name}: {tool}")
                self.assertTrue(pattern and note)
                self.assertIsInstance(whole, bool)

    def test_kit_runs_what_was_pushed_and_says_what_was_left(self):
        with tempfile.TemporaryDirectory() as tmp:
            src, out = pathlib.Path(tmp) / "in", pathlib.Path(tmp) / "out"
            src.mkdir()
            out.mkdir()
            (src / "worksheet.txt").write_text(
                "title: W\nq: 1+1 | 2\n", encoding="utf-8"
            )
            calls = []

            def fake_run(tool, target, dest, env):
                calls.append((tool, pathlib.Path(target).name, env.get("THEME")))
                return 0, "ok"

            with (
                mock.patch.object(pf, "run", fake_run),
                mock.patch.dict(
                    os.environ, {"FACTORY": "course", "SLIDES_THEME": "dark"}
                ),
                redirect_stdout(StringIO()),
            ):
                pf.factory(src, out)
            self.assertEqual(calls, [("worksheet", "worksheet.txt", None)])
            report = (out / "course.txt").read_text()
            self.assertIn("left out\tslides: no slides.md", report)

    def test_kit_with_nothing_pushed_stops(self):
        with tempfile.TemporaryDirectory() as tmp:
            src = pathlib.Path(tmp)
            with (
                mock.patch.dict(os.environ, {"FACTORY": "presentation"}),
                self.assertRaises(SystemExit),
                redirect_stdout(StringIO()),
            ):
                pf.factory(src, src)

    def test_new_factories_name_real_tools(self):
        tools = {e["name"] for e in pt.registry()}
        for name in ("campaign", "3dproduct", "realestate"):
            for s in pf.FACTORIES[name]["steps"]:
                self.assertIn(s["tool"], tools, f"{name}: {s['tool']}")


if __name__ == "__main__":
    unittest.main()
