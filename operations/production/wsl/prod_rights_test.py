"""Tests for prod_rights.py (standard library): python3 -m unittest prod_rights_test"""

import json
import pathlib
import sys
import tempfile
import unittest
import unittest.mock

sys.path.insert(0, str(pathlib.Path(__file__).parent))
import prod_rights as pr  # noqa: E402
import prod_tools as pt  # noqa: E402


class RightsTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.renders = pathlib.Path(self.tmp.name, "renders")

    def tearDown(self):
        self.tmp.cleanup()

    def job(self, rel, settings, files=None):
        d = self.renders / rel
        d.mkdir(parents=True)
        (d / "_job.env").write_text(
            "script=x\n" + "".join(f"setting={k}={v}\n" for k, v in settings.items())
        )
        for name, text in (files or {}).items():
            (d / name).write_text(text, encoding="utf-8")
        return d

    def test_every_tool_in_the_table_is_a_prod_tool(self):
        self.assertEqual(set(pr.MODELS) - set(pt.CAPS), set())

    def test_a_factory_job_lists_its_steps_models_and_music_credits(self):
        record = {
            "steps": [
                {"step": "product"},
                {"step": "uipop", "left out": True},
                {"step": "music"},
            ]
        }
        d = self.job("shop/videoad/v001", {"TOOL": "factory", "FACTORY": "videoad"}, {
            "factory.txt": json.dumps(record),
            "serum_01.txt": "serum: track from 0:00, no speech\n  track file: up.mp3\n  source: prod compose (MIT)\n",
        })  # fmt: skip
        r = pr.report(d, self.renders)
        self.assertEqual(r["tools"], ["product", "music"])
        models = [m["model"] for m in r["made_with"]]
        self.assertIn(pr.SDXL[0], models)
        self.assertEqual(len(r["credits"]), 1)
        self.assertNotIn(
            "the music track's source: no credits file was found", r["confirm"]
        )

    def test_a_copied_voice_and_a_limited_model_are_flagged(self):
        d = self.job("shop/tts/v001", {"TOOL": "tts"})
        r = pr.report(d, self.renders)
        self.assertTrue(any("consent" in c for c in r["confirm"]))
        self.assertTrue(any(m["licence"].startswith("!") for m in r["made_with"]))
        d = self.job("shop/model3d/v001", {"TOOL": "model3d", "ENGINE": "hunyuan"})
        self.assertTrue(
            any(
                "South Korea" in m["licence"]
                for m in pr.report(d, self.renders)["made_with"]
            )
        )

    def test_a_rebuilt_3d_shape_keeps_its_licence(self):
        def licences(rel, *engines, settings=None, text=None):
            d = self.job(rel, settings or {"TOOL": "model3d"})
            for i, note in enumerate(engines):
                (d / f"m{i}_parts").mkdir()
                (d / f"m{i}_parts/parts.json").write_text(json.dumps(note))
            if text:
                (d / "model3d.txt").write_text(text)
            r = pr.report(d, self.renders)
            return [m["model"] for m in r["made_with"]], r["confirm"]

        hy, tri = {"engine": "hunyuan"}, {"engine": "triposr"}
        limit = "a licence marked ! above: read it before the work is sold"
        models, confirm = licences("a/m/v001", hy)  # put together again: no ENGINE
        self.assertIn(pr.HUNYUAN[0], models)
        self.assertIn(limit, confirm)
        models, _ = licences("a/m/v002", tri, hy)  # one of each
        self.assertIn(pr.HUNYUAN[0], models)
        self.assertIn("TripoSR (3D from a picture)", models)
        models, confirm = licences("a/m/v003", tri)
        self.assertEqual(models, ["TripoSR (3D from a picture)"])
        self.assertNotIn(limit, confirm)
        for i, odd in enumerate(({}, {"engine": None}, [])):  # not known is said
            models, confirm = licences(f"a/m/v01{i}", odd)
            self.assertIn(pr.NO_ENGINE[0], models)
            self.assertIn(limit, confirm)
        import prod_model3d  # the notices as the tool writes them

        models, _ = licences("a/m/v004", text=f"jar\n{prod_model3d.HY_LICENCE}\n")
        self.assertIn(pr.HUNYUAN[0], models)
        models, _ = licences("a/m/v005", text=f"jar\n{prod_model3d.NO_ENGINE}\n")
        self.assertIn(pr.NO_ENGINE[0], models)
        models, _ = licences("a/m/v006", text="like Hunyuan3D-2mini.png: TripoSR\n")
        self.assertEqual(models, ["TripoSR (3D from a picture)"])

    def test_what_a_used_file_was_made_with_goes_along(self):
        self.job("voice/tts/v001", {"TOOL": "tts", "PROJECT": "voice"})
        d = self.job("shop/layout/v001", {"TOOL": "layout", "PROJECT": "shop"})
        log = pathlib.Path(self.tmp.name, "used.jsonl")
        now = (d / "_job.env").stat().st_mtime

        def flagged(*rows):
            log.write_text("not json\n" + "".join(json.dumps(r) + "\n" for r in rows))
            with unittest.mock.patch.dict("os.environ", {"PROD_USED_LOG": str(log)}):
                r = pr.report(d, self.renders)
            return any(m["licence"].startswith("!") for m in r["made_with"]), r

        use = {
            "at": now - 5,
            "project": "shop",
            "file": "v.mp3",
            "job": "voice/tts/v001",
        }
        self.assertFalse(flagged()[0])
        self.assertTrue(flagged(use)[0])
        self.assertTrue(any("consent" in c for c in flagged(use)[1]["confirm"]))
        self.assertFalse(flagged({**use, "project": "other"})[0])
        self.assertFalse(flagged({**use, "at": now + 60})[0])  # it came after this job
        back = {"at": 0, "project": "voice", "file": "x", "job": "shop/layout/v001"}
        self.assertTrue(flagged(use, back)[0])  # no endless loop
        kept = {"made_with": [{"tool": "tts", "model": "V", "licence": "! no"}]}
        kept |= {"credits": [], "confirm": []}
        bad, r = flagged({**use, "job": "voice/tts/v000", "rights": kept})
        self.assertTrue(bad)  # prod clean took the job, its licence stays
        self.assertIn(
            "V (if this job used the v.mp3 made by voice/tts/v000)",
            [m["model"] for m in r["made_with"]],
        )
        gone = flagged({**use, "job": "voice/tts/v000"})[1]["confirm"]
        self.assertTrue(any("no longer here" in c for c in gone))

    def test_files_reused_in_a_chain_name_this_jobs_own_files(self):
        self.job("b/loudness/v001", {"TOOL": "loudness", "PROJECT": "b"})
        self.job("a/tts/v002", {"TOOL": "tts", "PROJECT": "a"})
        c = self.job("c/layout/v001", {"TOOL": "layout", "PROJECT": "c"})
        voice = {
            "tool": "tts",
            "model": pr.report(self.renders / "a/tts/v002", self.renders)["made_with"][
                0
            ]["model"],
        }
        voice["licence"] = pr.report(self.renders / "a/tts/v002", self.renders)[
            "made_with"
        ][0]["licence"]
        old = {
            "made_with": [
                {
                    **voice,
                    "name": voice["model"],
                    "model": voice["model"]
                    + " (if this job used the voice.wav made by a/tts/v001)",
                }
            ],
            "credits": [],
            "confirm": [],
        }
        log = pathlib.Path(self.tmp.name, "used.jsonl")
        rows = [
            {
                "at": 0,
                "project": "c",
                "file": "edited.wav",
                "job": "b/loudness/v001",
                "rights": old,
            },
            {"at": 0, "project": "c", "file": "second.wav", "job": "a/tts/v002"},
        ]
        log.write_text("".join(json.dumps(r) + "\n" for r in rows))
        with unittest.mock.patch.dict("os.environ", {"PROD_USED_LOG": str(log)}):
            made = [m["model"] for m in pr.report(c, self.renders)["made_with"]]
        # a/tts/v001 is cleaned away and b is not: only the note still knows the voice
        self.assertIn(
            voice["model"]
            + " (if this job used the edited.wav made by b/loudness/v001; second.wav made by a/tts/v002)",
            made,
        )

    def test_a_long_chain_reads_the_log_once(self):
        song = "x: song track file: s.mp3 source: Pixabay"
        note = {"made_with": [], "confirm": []}
        note["credits"] = [song + pr.IF_USED + "old.mp4 made by z/z/v001)"]
        rows = []
        for n in range(1, 31):
            d = self.job(f"p/cut/v{n:03d}", {"TOOL": "layout", "PROJECT": "p"})
            rows.append({"at": 0, "project": "p", "file": f"{n}.mp4"})
            rows[-1] |= {"job": f"p/cut/v{n:03d}", "rights": note}
        log = pathlib.Path(self.tmp.name, "used.jsonl")
        log.write_text("".join(json.dumps(r) + "\n" for r in rows))
        with (
            unittest.mock.patch.dict("os.environ", {"PROD_USED_LOG": str(log)}),
            unittest.mock.patch.object(pr, "used_jobs", wraps=pr.used_jobs) as read,
        ):
            got = pr.report(d, self.renders)
        music = got["credits"]
        self.assertEqual(read.call_count, 1)
        self.assertIn(song + " (if this job used the 1.mp4 made by p/cut/v001)", music)

    def test_a_gap_in_a_note_is_still_to_confirm(self):
        gap = (
            "a file made by a/tts/v001, which is no longer here: what it was made with"
        )
        note = {"made_with": [], "credits": [], "confirm": [gap]}
        d = self.job("c/layout/v001", {"TOOL": "layout", "PROJECT": "c"})
        log = pathlib.Path(self.tmp.name, "used.jsonl")
        row = {"at": 0, "project": "c", "file": "b.wav", "job": "b/loudness/v001"}
        log.write_text(json.dumps({**row, "rights": note}))
        with unittest.mock.patch.dict("os.environ", {"PROD_USED_LOG": str(log)}):
            self.assertIn(gap, pr.report(d, self.renders)["confirm"])

    def test_the_engine_and_where_it_ran_come_from_the_settings(self):
        n = iter(range(100))

        def models(settings, steps=None):
            files = (
                {"factory.txt": json.dumps({"steps": [{"step": x} for x in steps]})}
                if steps
                else None
            )
            d = self.job(f"a/x/v{next(n):03d}", settings, files)
            return [m["model"] for m in pr.report(d, self.renders)["made_with"]]

        self.assertIn(
            "Hunyuan3D-2mini (3D)", models({"TOOL": "model3d", "ENGINE": "HUNYUAN"})
        )
        self.assertIn(
            "Hunyuan3D-2mini (3D)",
            models({"TOOL": "factory", "MODEL3D_ENGINE": "hunyuan"}, ["model3d"]),
        )
        self.assertEqual(models({"TOOL": "lora"}), [pr.FLUX[0]])  # prod ai lora: fal.ai
        self.assertEqual(models({"TOOL": "lora", "LOCAL": "1"}), [pr.SDXL[0]])
        self.assertEqual(
            models({"TOOL": "sound"}), ["MOSS-SoundEffect v2.0 (sound effects)"]
        )
        self.assertEqual(models({"TOOL": "sfx"}), [pr.FAL[0]])
        self.assertIn(pr.FAL[0], models({"TOOL": "edit", "CLOUD": "1"}))
        self.assertNotIn(pr.SDXL[0], models({"TOOL": "lineart"}))
        self.assertIn(
            pr.BRIA[0], models({"TOOL": "product", "RMBG_MODEL": "bria-rmbg"})
        )
        self.assertIn(pr.LAMA[0], models({"TOOL": "edit", "FAST": "1"}))
        self.assertEqual(
            models({"TOOL": "i2v", "MODEL": "wan"}),
            ["Wan 2.2 A14B (720p) on fal.ai (paid)"],
        )
        self.assertIn(pr.TYPHOON[0], models({"TOOL": "manga"}))

    def test_a_credit_without_a_source_is_still_flagged(self):
        record = {"steps": [{"step": "music"}]}
        d = self.job("shop/v/v001", {"TOOL": "factory"}, {
            "factory.txt": json.dumps(record),
            "a.txt": "a: song from 0:00\n  track file: song.mp3\n  source: not recorded\n"})  # fmt: skip
        self.assertTrue(
            any("not recorded" in c for c in pr.report(d, self.renders)["confirm"])
        )

    def test_cloud_terms_only_when_it_ran_in_the_cloud(self):
        here = pr.report(self.job("a/rmbg/v001", {"TOOL": "rmbg"}), self.renders)
        cloud = pr.report(
            self.job("a/rmbg/v002", {"TOOL": "rmbg", "CLOUD": "1"}), self.renders
        )
        self.assertNotIn(pr.FAL[0], [m["model"] for m in here["made_with"]])
        self.assertIn(pr.FAL[0], [m["model"] for m in cloud["made_with"]])

    def test_a_shot_is_its_newest_version_and_a_project_its_shots(self):
        self.job("shop/ad/v001", {"TOOL": "layout"})
        self.job("shop/ad/v010", {"TOOL": "layout"})
        self.job("shop/poster/v002", {"TOOL": "layout"})
        self.assertEqual(pr.job_folder("shop/ad", self.renders)[0].name, "v010")
        self.assertEqual(
            [f.parent.name for f in pr.job_folder("shop", self.renders)],
            ["ad", "poster"],
        )
        with self.assertRaises(SystemExit):
            pr.job_folder("../etc", self.renders)


if __name__ == "__main__":
    unittest.main()
