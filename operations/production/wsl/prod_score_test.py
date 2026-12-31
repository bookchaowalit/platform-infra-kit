"""Tests for prod_score.py's parts that need no GPU, models or media tools:
scoring arithmetic, which files count, where prompts and scripts come from,
the report and owner ratings. Standard library only.

  python3 operations/production/wsl/prod_score_test.py
"""

import io
import json
import pathlib
import sys
import tempfile
import unittest
from contextlib import redirect_stdout

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import prod_score as ps  # noqa: E402


def lines(*rows):
    return "\n".join(rows)


def touch(path, text="x"):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


class Arithmetic(unittest.TestCase):
    def test_lin_clips_and_turns_round(self):
        self.assertEqual(ps.lin(0, 0, 10), 0)
        self.assertEqual(ps.lin(5, 0, 10), 2.5)
        self.assertEqual(ps.lin(99, 0, 10), 5)
        self.assertEqual(ps.lin(0.05, 0.5, 0.05), 5)  # lower is better
        self.assertEqual(ps.lin(0.9, 0.5, 0.05), 0)
        self.assertIsNone(ps.lin(None, 0, 1))

    def test_bands(self):
        self.assertEqual(ps.band(90), "ดีมาก")
        self.assertEqual(ps.band(70), "ใช้ได้")
        self.assertEqual(ps.band(69), "ควรแก้")
        self.assertEqual(ps.band(10), "ไม่ผ่าน")
        self.assertEqual(ps.band(None), "ไม่มีคะแนน")

    def test_overall_weighted_and_capped_by_weakest(self):
        self.assertEqual(ps.overall({"tech": 5, "quality": 5}), 100)
        self.assertIsNone(ps.overall({"brief": None}))
        # mean (5*1 + 5*2 + 5*1 + 1*2) / 6 * 20 = 73, but brief 1 caps it at 60
        self.assertEqual(
            ps.overall({"tech": 5, "quality": 5, "framing": 5, "brief": 1}), 60
        )
        self.assertEqual(ps.overall({"tech": 4, "quality": 4, "speech": None}), 80)

    def test_cer(self):
        self.assertEqual(ps.cer("สวัสดีครับ", "สวัสดี ครับ"), 0)  # spaces do not count
        self.assertAlmostEqual(ps.cer("abcd", "abxd"), 0.25)
        self.assertEqual(ps.cer("abc", ""), 1)
        self.assertIsNone(ps.cer("...", "abc"))
        self.assertGreater(ps.cer("ข้าว", "ข่าว"), 0)  # tone marks count

    def test_pieces_drop_quality_words(self):
        got = ps.pieces(
            "A red fox in snow, high detail, 8k, realistic, soft light. Masterpiece"
        )
        self.assertEqual(got, ["A red fox in snow", "soft light"])
        self.assertEqual(len(ps.pieces(", ".join(f"thing {i}" for i in range(20)))), 8)

    def test_pieces_drop_camera_words(self):
        got = ps.pieces(
            "Two people by the cars; 50mm photo, 35mm, 85 mm lens, f/1.8, ISO 100, "
            "shot on Leica M6, Canon EOS R5, 35mm film photo, a red camera on a table"
        )
        self.assertEqual(got, ["Two people by the cars", "a red camera on a table"])


class Exposure(unittest.TestCase):
    def test_design_pictures_keep_their_white_and_black(self):
        try:
            import cv2  # noqa: F401 - picture_tech needs it
            import numpy  # noqa: F401
            from PIL import Image, ImageDraw
        except ImportError:
            self.skipTest("needs Pillow, NumPy and OpenCV")
        img = Image.new("RGB", (1080, 1080), "white")
        d = ImageDraw.Draw(img)
        for x in range(0, 1080, 40):  # detail, so only clipping differs
            d.line([(x, 0), (1080 - x, 1080)], fill=(90, 120, 150), width=3)
        d.rectangle([100, 100, 500, 500], fill="black")
        photo, notes, det = ps.picture_tech(img)
        design, dnotes, ddet = ps.picture_tech(img, design=True)
        self.assertGreater(det["clipped"], 0.4)
        self.assertEqual(det["clipped"], ddet["clipped"])  # still measured
        self.assertTrue(any("มืดหรือสว่าง" in n for n in notes))
        self.assertFalse(any("มืดหรือสว่าง" in n for n in dnotes))
        self.assertGreater(design, photo)


class Files(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.job = pathlib.Path(self.tmp.name) / "renders" / "acme" / "gen" / "v001"

    def tearDown(self):
        self.tmp.cleanup()

    def test_pick_files(self):
        for name in [
            "a.png", "a_mask.png", "b.wav", "b.mp3", "c.mp4", "c_compare.mp4", "grade.jpg",
            "_job.log", "notes.txt", "frames/0001.png", "jpg/d.jpg", "webp/d.webp",
            ".hidden.png", "deep/er/e.png", "model.glb",
            "product.jpg", "product.mp4", "demo_sheet.mp4",
        ]:  # fmt: skip
            touch(self.job / name)
        got = {str(f.relative_to(self.job)): k for f, k in ps.pick_files(self.job)}
        self.assertEqual(
            got,
            {
                "a.png": "picture",
                "b.wav": "sound",
                "c.mp4": "video",
                "jpg/d.jpg": "picture",
                "product.mp4": "video",  # a .blend job's render, not the compare sheet
                "product.jpg": "picture",  # only prod ai product's own is a sheet
                "demo_sheet.mp4": "video",  # a .blend job's render
            },
        )

    def test_tool_helpers(self):
        for tool, helper in [("motion", "shot_depth.png"), ("studio", "talk_ab.mp3"),
                             ("layout", "layout_sheet.jpg"), ("animate", "walk_sheet.png"),
                             ("mograph", "mograph_alpha.mov"),
                             ("slides", "plan_sheet.jpg")]:  # fmt: skip
            job = self.job.parent / tool
            touch(job / helper)
            touch(job / "keep.png")
            (job / "_job.env").write_text(f"setting=TOOL={tool}\n")
            self.assertEqual(
                [f.name for f, _k in ps.pick_files(job)], ["keep.png"], tool
            )

    def test_product_sheet_only_in_prod_ai_product(self):
        for name in ["product.jpg", "mug.png"]:
            touch(self.job / name)
        self.assertEqual(
            sorted(f.name for f, _k in ps.pick_files(self.job)),
            ["mug.png", "product.jpg"],
        )
        (self.job / "_job.env").write_text("setting=TOOL=product\n")
        self.assertEqual([f.name for f, _k in ps.pick_files(self.job)], ["mug.png"])

    def test_same_name_other_kind_and_frames(self):
        for name in ["clip.jpg", "clip.mp4", "clip.wav"]:
            touch(self.job / name)
        self.assertEqual(len(ps.pick_files(self.job)), 3)
        still = self.job.parent / "v009"
        touch(still / "frames" / "0042.png")  # a .blend still: one frame, no video
        self.assertEqual([f.name for f, _k in ps.pick_files(still)], ["0042.png"])
        stopped = self.job.parent / "v010"
        for i in range(3):
            touch(
                stopped / "frames" / f"{i:04d}.png"
            )  # an animation that stopped early
        self.assertEqual(ps.pick_files(stopped), [])

    def test_pick_files_limits_and_spreads(self):
        for i in range(60):
            touch(self.job / f"p{i:02d}.png")
        got = [f.name for f, _k in ps.pick_files(self.job)]
        self.assertEqual(len(got), ps.LIMIT["picture"])
        self.assertEqual(got[0], "p00.png")
        self.assertIn("p57.png", got)  # reaches the end of the list

    def test_job_meta(self):
        touch(
            self.job / "_job.env",
            "script=/x/jobs/ai.sh\nname=acme/gen\nsetting=TOOL=gen\nsetting=PROMPT=a=b\n",
        )
        self.assertEqual(
            ps.job_meta(self.job), ("gen", {"TOOL": "gen", "PROMPT": "a=b"})
        )
        other = self.job.parent / "v002"
        touch(other / "_job.env", "script=/x/scene.blend\n")
        self.assertEqual(ps.job_meta(other)[0], "render")
        touch(self.job.parent / "v003" / "_job.env", "script=/x/jobs/social.sh\n")
        self.assertEqual(ps.job_meta(self.job.parent / "v003")[0], "social")

    def test_job_name(self):
        old = ps.ROOT
        ps.ROOT = pathlib.Path(self.tmp.name)
        try:
            self.job.mkdir(parents=True)
            self.assertEqual(ps.job_name(self.job), "acme/gen/v001")
        finally:
            ps.ROOT = old


class Prompts(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.job = pathlib.Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def files(self, *names):
        return [(touch(self.job / n), ps.kind_of(self.job / n)) for n in names]

    def test_gen_notes(self):
        files = self.files("fox_1.png", "fox_2.png", "owl_3.png")
        touch(self.job / "gen.txt", lines(
            "model: sdxl  size: 1024x1024", "negative: blurry, text", "",
            "prompt: สุนัขจิ้งจอก", "english: a red fox", "  fox_1.png  seed 1", "  fox_2.png  seed 2",
            "prompt: an owl", "  owl_3.png  seed 3",
        ))  # fmt: skip
        got = {f.name: p for f, p in ps.prompts_for(self.job, files, {}).items()}
        self.assertEqual(
            got,
            {"fox_1.png": "a red fox", "fox_2.png": "a red fox", "owl_3.png": "an owl"},
        )

    def test_compose_notes(self):
        files = self.files("calm_1.wav", "calm_2.wav")
        touch(self.job / "compose.txt", lines(
            "prod compose: 2 take(s), 60s each", "",
            "calm_1.wav / .mp3", "  prompt: เปียโนเบาๆ", "  model got: soft piano", "  seed 1",
            "calm_2.wav / .mp3", "  prompt: lo-fi beat", "  seed 2",
        ))  # fmt: skip
        got = {f.name: p for f, p in ps.prompts_for(self.job, files, {}).items()}
        self.assertEqual(got, {"calm_1.wav": "soft piano", "calm_2.wav": "lo-fi beat"})

    def test_sfx_notes_and_fallback(self):
        files = self.files("door_1.wav", "rain_1.wav", "other.wav")
        touch(self.job / "sfx.txt", lines(
            "prod sfx: 2 sound(s), 5s each, 50 steps", "",
            "ประตูไม้  ->  a wooden door creaks", "  door_1.wav / .mp3  seed 1, 9s to make",
            "heavy rain", "  rain_1.wav / .mp3  seed 2, 9s to make",
        ))  # fmt: skip
        got = {
            f.name: p
            for f, p in ps.prompts_for(self.job, files, {"PROMPT": "fallback"}).items()
        }
        self.assertEqual(got["door_1.wav"], "a wooden door creaks")
        # no arrow: the model got the prompt as it is
        self.assertEqual(got["rain_1.wav"], "heavy rain")
        self.assertEqual(got["other.wav"], "fallback")

    def test_script_for(self):
        inbox = self.job / "inbox" / "talk1"
        out = self.job / "renders" / "talk1" / "tts" / "v001"
        touch(inbox / "intro.txt", "สวัสดีครับ")
        touch(
            out / "clip_en.srt",
            "1\n00:00:00,000 --> 00:00:01,000\nHello there\n\n2\n00:00:01,000 --> 00:00:02,000\nfriend\n",
        )
        old = ps.ROOT
        ps.ROOT = self.job
        try:
            self.assertEqual(
                ps.script_for(out / "intro.wav", "tts", {"PROJECT": "talk1"}), "สวัสดีครับ"
            )
            self.assertEqual(
                ps.script_for(out / "clip_en.mp4", "dub", {"PROJECT": "talk1"}),
                "Hello there\nfriend",
            )
            self.assertIsNone(
                ps.script_for(out / "intro.wav", "gen", {"PROJECT": "talk1"})
            )
            self.assertIsNone(
                ps.script_for(out / "none.wav", "tts", {"PROJECT": "talk1"})
            )
        finally:
            ps.ROOT = old


class StillTrue(unittest.TestCase):
    """A helper that no longer counts leaves the score without a new look at the rest."""

    def setUp(self):
        self.prints = [
            ["/j/a.mp4", 9, 1],
            ["/j/a_depth.png", 5, 1],
            ["/j/s/a.mp4", 7, 1],
        ]
        self.prev = {
            "version": ps.VERSION,
            "ai": True,
            "score": 63,
            "files": [
                {"file": "a.mp4", "score": 90, "parts": {}, "notes": []},
                {"file": "a_depth.png", "score": 20, "parts": {}, "notes": []},
                {"file": "s/a.mp4", "score": 80, "parts": {}, "notes": []},
            ],
            "fingerprint": self.prints,
        }

    def still(self, prints, **change):
        return ps.still_true({**self.prev, **change}, prints, True, False, False)

    def test_same_files_same_result(self):
        self.assertEqual(self.still(self.prints)["score"], 63)

    def test_a_helper_leaves_the_score(self):
        r = self.still([self.prints[0], self.prints[2]])
        self.assertEqual(r["score"], 85)
        self.assertEqual([f["file"] for f in r["files"]], ["a.mp4", "s/a.mp4"])
        self.assertTrue(r["ai"])

    def test_a_new_or_changed_file_is_scored_again(self):
        self.assertIsNone(self.still([["/j/a.mp4", 10, 2]]))
        self.assertIsNone(self.still([*self.prints, ["/j/b.mp4", 1, 1]]))
        self.assertIsNone(self.still([]))

    def test_no_ai_look_or_an_older_way_of_scoring_is_not_kept(self):
        self.assertIsNone(self.still(self.prints, ai=False))
        self.assertIsNone(self.still(self.prints, version=ps.VERSION - 1))


class ReportAndRate(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.old = ps.ROOT, ps.STORE
        ps.ROOT = pathlib.Path(self.tmp.name)
        ps.STORE = ps.ROOT / "scores"
        ps.STORE.mkdir()

    def tearDown(self):
        ps.ROOT, ps.STORE = self.old
        self.tmp.cleanup()

    def add_score(self, job, tool, score, files, ai=True):
        now = ps.time.strftime("%Y-%m-%dT%H:%M:%S")
        row = {"version": ps.VERSION, "job": job, "tool": tool, "time": now, "ai": ai,
               "score": score, "files": files}  # fmt: skip
        with open(ps.STORE / "scores.jsonl", "a", encoding="utf-8") as fh:
            fh.write(json.dumps(row, ensure_ascii=False) + "\n")
        folder = ps.ROOT / "renders" / job
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "_score.json").write_text(json.dumps(row, ensure_ascii=False))
        return folder

    def test_report_uses_latest_run_and_compares_owner(self):
        self.add_score(
            "a/gen/v001",
            "gen",
            40,
            [{"file": "x.png", "score": 40, "notes": ["ภาพไม่คม"]}],
        )
        folder = self.add_score(
            "a/gen/v001", "gen", 90, [{"file": "x.png", "score": 90, "notes": []}]
        )
        self.add_score(
            "b/tts/v001",
            "tts",
            30,
            [{"file": "y.wav", "score": 30, "notes": ["พูดไม่ตรงสคริปต์ 40%"]}],
        )
        self.add_score(
            "c/tts/v001",
            "tts",
            100,
            [{"file": "z.wav", "score": 100, "notes": []}],
            ai=False,
        )
        with redirect_stdout(io.StringIO()):
            ps.rate(folder, 2, note="สีเพี้ยน")
        old = {
            "time": "2020-01-01T00:00:00",
            "job": "b/tts/v001",
            "file": None,
            "stars": 5,
            "note": "",
        }
        with open(ps.STORE / "ratings.jsonl", "a", encoding="utf-8") as fh:
            fh.write(json.dumps(old) + "\n")  # years ago: not in this week's comparison
        out = io.StringIO()
        with redirect_stdout(out):
            text = ps.report(days=7)
        self.assertIn("3 งาน", text)
        self.assertIn(
            "ยังไม่ได้ให้ AI ดู 1 งาน", text
        )  # c/tts: measured only, not in the mean
        self.assertIn("เฉลี่ย 60/100", text)  # 90 (latest a/gen) and 30
        self.assertIn("ไม่ผ่าน 1 งาน", text)
        self.assertIn("30  b/tts/v001  - พูดไม่ตรงสคริปต์ 40%", text)
        self.assertIn("AI ต่างจากคุณเฉลี่ย 65 คะแนน", text)  # AI 90, owner 2/5 = 25
        self.assertIn("ต่างกันมาก: a/gen/v001 AI 90 คุณ 25", text)
        import prod_post_score  # noqa: PLC0415

        real = prod_post_score.post_summary
        prod_post_score.post_summary = lambda days: {"posts": 0, "days": days}
        try:
            got = ps.summary(7)
            out = io.StringIO()
            with redirect_stdout(out):
                ps.cli(["report", "--days", "7", "--json"])
        finally:
            prod_post_score.post_summary = real
        self.assertEqual(got["posts"], {"posts": 0, "days": 7})
        m = got["media"]
        self.assertEqual((m["jobs"], m["scored"], m["mean"], m["band"], m["fails"], m["waiting"], m["tests"]),
                         (3, 2, 60, ps.band(60), 1, 1, 0))  # fmt: skip
        self.assertEqual(m["lowest"], {"job": "b/tts/v001", "score": 30})
        self.assertEqual((m["rated"], m["gap"]), (1, 65))
        self.assertEqual(json.loads(out.getvalue())["media"]["mean"], 60)

    def test_report_leaves_test_runs_out(self):
        self.add_score(
            "real/gen/v001", "gen", 80, [{"file": "a.png", "score": 80, "notes": []}]
        )
        flagged = self.add_score(
            "flag/gen/v001", "gen", 10, [{"file": "b.png", "score": 10, "notes": []}]
        )
        touch(flagged / "_job.env", "script=x\nsetting=TOOL=gen\nsetting=TEST=1\n")
        undone = self.add_score(
            "undone/gen/v001", "gen", 70, [{"file": "u.png", "score": 70, "notes": []}]
        )
        touch(
            undone / "_job.env", "script=x\nsetting=TEST=1\nsetting=TEST=0\n"
        )  # the last wins
        self.add_score(
            "proj/gen/v001", "gen", 20, [{"file": "c.png", "score": 20, "notes": []}]
        )
        self.add_score(
            "proj/rig/v002", "rig", 25, [{"file": "d.png", "score": 25, "notes": []}]
        )
        outside = f"{self.tmp.name}/outside/rig/v001"  # not under ~/art/renders
        self.add_score(outside, "rig", 5, [{"file": "e.png", "score": 5, "notes": []}])
        with redirect_stdout(io.StringIO()):
            ps.cli(["test", "proj"])  # a whole project
            ps.rate(flagged, 1)  # a rating of a test run is left out too
        self.assertTrue(ps.is_test("proj/rig/v002"))
        self.assertTrue(ps.is_test(outside))
        self.assertFalse(ps.is_test("real/gen/v001"))
        jobs, scored, _waiting, pairs, tests = ps.week(7)
        self.assertEqual(
            (sorted(jobs), len(scored), pairs, tests),
            (["real/gen/v001", "undone/gen/v001"], 2, [], 4),
        )
        with redirect_stdout(io.StringIO()):
            text = ps.report(days=7)
        self.assertIn("2 งาน (ไม่นับงานทดสอบ 4 งาน)", text)
        self.assertIn("เฉลี่ย 75/100", text)
        with redirect_stdout(io.StringIO()):
            ps.cli(["test", "proj", "--undo"])
        self.assertEqual(ps.week(7)[4], 2)
        self.assertTrue(
            ps.is_test("cleaned/gen/v001", record={"test": True})
        )  # TEST=1, folder gone
        with redirect_stdout(io.StringIO()):
            ps.cli(["test", "gone/rig/v003"])  # a job whose folder was cleaned up
        self.assertTrue(ps.is_test("gone/rig/v003"))
        self.assertFalse(ps.is_test("gone/rig/v004"))
        for bad in ("/tmp", "../x", "a/b/c/d", "a b"):
            with self.assertRaises(SystemExit), redirect_stdout(io.StringIO()):
                ps.cli(["test", bad])

    def test_rate_checks_input(self):
        folder = self.add_score(
            "c/gen/v001", "gen", 80, [{"file": "z.png", "score": 70, "notes": []}]
        )
        touch(folder / "z.png")
        out = io.StringIO()
        with redirect_stdout(out):
            ps.rate(folder, 4, file="z.png")
        self.assertIn("AI ให้ 70/100", out.getvalue())
        with self.assertRaises(SystemExit):
            ps.rate(folder, 6)
        with self.assertRaises(SystemExit):
            ps.rate(folder, 3, file="missing.png")
        entry = json.loads((ps.STORE / "ratings.jsonl").read_text().splitlines()[-1])
        self.assertEqual(
            (entry["job"], entry["file"], entry["stars"]), ("c/gen/v001", "z.png", 4)
        )

    def test_render_text(self):
        result = {"job": "a/gen/v001", "ai": False, "score": 72, "files": [
            {"file": "b.png", "score": 90, "parts": {"tech": 4.5}, "notes": []},
            {"file": "a.png", "score": 54, "parts": {"tech": 2.7, "brief": None}, "notes": ["ภาพไม่คม"]},
        ]}  # fmt: skip
        lines = ps.render_text(result).splitlines()
        self.assertEqual(
            lines[0], "คะแนนเทคนิค 72/100 · ยังไม่ได้ให้ AI ดู · 2 ไฟล์ · a/gen/v001"
        )
        result["ai"] = True
        self.assertEqual(
            ps.render_text(result).splitlines()[0],
            "คะแนน 72/100 (ใช้ได้) · 2 ไฟล์ · a/gen/v001",
        )
        self.assertIn("a.png", lines[1])  # weakest first
        self.assertEqual(lines[2].strip(), "- ภาพไม่คม")
        self.assertIn("ไม่มีไฟล์", ps.render_text({"job": "x", "files": []}))


if __name__ == "__main__":
    unittest.main(verbosity=1)
