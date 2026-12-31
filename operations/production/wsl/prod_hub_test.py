"""Tests for prod_hub.py: projects, the audit log and the model list (in a temporary state folder)."""

import contextlib
import datetime as dt
import io
import json
import os
import pathlib
import tempfile
import unittest
from unittest import mock


class Hub(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        base = pathlib.Path(self.tmp.name)
        os.environ["PROD_STATE"] = str(base / "state")
        os.environ["PROD_ROOT"] = str(base / "art")
        os.environ["PROD_MODELS"] = str(base / "models")
        import importlib

        import prod_hub

        self.hub = importlib.reload(prod_hub)
        self.base = base

    def tearDown(self):
        for k in ("PROD_STATE", "PROD_ROOT", "PROD_MODELS"):
            os.environ.pop(k, None)
        self.tmp.cleanup()

    def run_cli(self, fn, *argv):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            fn(list(argv))
        return buf.getvalue()

    def test_project_life(self):
        h = self.hub
        self.run_cli(
            h.project_cli,
            "add",
            "acme",
            "--client",
            "ร้าน ACME",
            "--due",
            "2099-01-01",
            "--price",
            "15000",
        )
        self.run_cli(h.project_cli, "set", "acme", "status=review")
        data = h.load_projects()
        self.assertEqual(data["acme"]["status"], "review")
        self.assertEqual(data["acme"]["price"], 15000.0)
        self.assertEqual([x[1] for x in data["acme"]["history"]], ["brief", "review"])
        out = self.run_cli(h.project_cli, "list")
        self.assertIn("acme", out)
        self.run_cli(h.project_cli, "set", "acme", "status=paid")
        self.assertNotIn("acme", self.run_cli(h.project_cli, "list"))
        self.assertIn("acme", self.run_cli(h.project_cli, "list", "--all"))
        events = h.read_audit()
        self.assertEqual(
            [e["event"] for e in events], ["project", "project", "project"]
        )

    def test_names_follow_job_names(self):
        h = self.hub
        self.run_cli(h.project_cli, "add", "Acme_Studio")
        self.assertIn("acme-studio", h.load_projects())
        self.run_cli(h.project_cli, "set", "ACME_studio", "status=review")
        self.assertEqual(h.load_projects()["acme-studio"]["status"], "review")

    def test_bad_values(self):
        h = self.hub
        with self.assertRaises(SystemExit):
            self.run_cli(h.project_cli, "add", "bad name!")
        self.run_cli(h.project_cli, "add", "x")
        for kv in ("status=done", "due=tomorrow", "price=-5", "colour=red"):
            with self.assertRaises(SystemExit):
                self.run_cli(h.project_cli, "set", "x", kv)
        with self.assertRaises(SystemExit):
            self.run_cli(h.project_cli, "add", "x")

    def test_show_collects_jobs_and_events(self):
        h = self.hub
        self.run_cli(h.project_cli, "add", "shop", "--price", "9000")
        (self.base / "art/renders/2026-12-20/shop").mkdir(parents=True)
        (self.base / "art/renders/shop/poster/v001").mkdir(parents=True)
        h.audit("share", job="shop/poster/v001", hours=72)
        h.audit("approve", job="2026-12-20/shop", by="ลูกค้า")
        h.audit("share", job="other/x", hours=1)
        info = json.loads(self.run_cli(h.project_cli, "show", "shop", "--json"))
        self.assertEqual(len(info["jobs"]), 2)
        self.assertEqual(len(info["shares"]), 1)
        self.assertEqual(len(info["approvals"]), 1)
        self.assertEqual(info["profit_thb"], 9000.0)

    def test_audit_days_and_kind(self):
        h = self.hub
        h.audit("post", job="a", platform="ig")
        old = {
            "at": (dt.datetime.now().astimezone() - dt.timedelta(days=40)).isoformat(
                timespec="seconds"
            ),
            "event": "clean",
        }
        with open(h.STATE / "audit.jsonl", "a") as f:
            f.write(json.dumps(old) + "\nnot json\n")
        self.assertEqual(len(h.read_audit(30)), 1)
        self.assertEqual(len(h.read_audit(60)), 2)
        self.assertEqual(len(h.read_audit(60, "post")), 1)

    def test_qa_verdicts(self):
        from PIL import Image

        h = self.hub
        job = self.base / "art/renders/acme/poster/v001"
        job.mkdir(parents=True)
        (job / "_job.env").write_text("TOOL=layout\n")
        Image.new("RGB", (1080, 1350), "white").save(job / "poster_4x5.jpg")
        r = h.qa_job(job, self.base / "art/renders")
        self.assertEqual(
            r["verdict"], "NEEDS A LOOK"
        )  # not scored, not shown to the client
        self.assertTrue(any("not scored" in t for _l, t in r["ai_assisted"]))
        h.audit("approve", job="acme/poster/v001", by="client", text="ok")
        score = {
            "score": 80,
            "ai": True,
            "files": [{"file": "poster_4x5.jpg", "parts": {"tech": 5, "quality": 4}}],
        }
        (job / "_score.json").write_text(json.dumps(score))
        self.assertEqual(h.qa_job(job, self.base / "art/renders")["verdict"], "READY")
        h.audit("changes", job="acme/poster/v001", by="client", text="bigger logo")
        self.assertEqual(h.qa_job(job, self.base / "art/renders")["verdict"], "BLOCKED")
        newer = (
            self.base / "art/renders/acme/poster/v002"
        )  # a new version starts without a decision
        newer.mkdir()
        (newer / "_job.env").write_text("TOOL=layout\n")
        r2 = h.qa_job(newer, self.base / "art/renders")
        self.assertTrue(any("not shown" in t for _l, t in r2["human"]))
        os.utime(job / "_job.env", (0, 0))  # v001 made long ago, v002 now
        h.audit(
            "approve", job="acme/poster", by="client"
        )  # the shot: its newest version then, v002
        root = self.base / "art/renders"
        self.assertTrue(
            any("approved" in t for _l, t in h.qa_job(newer, root)["human"])
        )
        self.assertFalse(any("approved" in t for _l, t in h.qa_job(job, root)["human"]))

    def test_qa_does_not_hold_print_files_to_social_rules(self):
        from PIL import Image

        h = self.hub
        root = self.base / "art/renders"
        job = root / "cafe/menu/v001"
        job.mkdir(parents=True)
        (job / "_job.env").write_text("TOOL=menu\n")
        page = Image.new("RGB", (2551, 3579), "white")
        page.save(job / "menu_a4_01.png")
        page.convert("CMYK").save(job / "menu_a4_01_print.tif")
        r = h.qa_job(job, root)
        self.assertEqual(r["verdict"], "NEEDS A LOOK")
        self.assertFalse(any("Instagram" in t for _l, t in r["automated"]))
        page.save(
            job / "logo.png"
        )  # no print file of it: a word of warning, not a stop
        r = h.qa_job(job, root)
        self.assertEqual(r["verdict"], "NEEDS A LOOK")
        self.assertTrue(any("only if it is posted" in t for _l, t in r["automated"]))

    def test_qa_holds_pictures_made_for_a_post_to_the_rules(self):
        import prod_qc

        info = {"vcodec": "mjpeg", "w": 1080, "h": 1350, "size": 9 * prod_qc.MB}
        old, prod_qc.located = prod_qc.located, lambda p: []
        self.addCleanup(setattr, prod_qc, "located", old)
        for name, level in (
            ("menu_4x5.jpg", "FAIL"),
            ("menu_post.jpg", "FAIL"),
            ("menu.jpg", "WARN"),
        ):
            rows = prod_qc.judge_hand_over(self.base / name, info)
            self.assertEqual([lv for lv, _w, _t in rows], [level], name)

    def test_qa_still_stops_a_print_file_with_a_position(self):
        import prod_qc

        job = self.base / "art/renders/cafe/menu/v001"
        job.mkdir(parents=True)
        f = job / "menu_print.tif"
        f.write_bytes(b"x")
        info = {"vcodec": "tiff", "w": 2551, "h": 3579, "size": 1}
        old, prod_qc.located = prod_qc.located, lambda p: ["GPSLatitude"]
        self.addCleanup(setattr, prod_qc, "located", old)
        rows = prod_qc.judge_hand_over(f, info)
        self.assertEqual([lv for lv, _w, _t in rows], ["FAIL"])
        self.assertIn("GPS", rows[0][2])

    def test_insights_with_no_posts(self):
        h = self.hub
        info = h.insights(30, posts=[])
        self.assertEqual((info["posts"], info["scored"], info["tips"]), (0, 0, []))
        self.assertEqual(h.daypart(8), "morning (6-11)")
        self.assertEqual(h.daypart(23), "night (20-6)")
        self.assertEqual(h.daypart(3), "night (20-6)")
        self.assertEqual(h.daypart(12), "midday (11-15)")
        job = self.base / "art/renders/x/y/v001"
        job.mkdir(parents=True)
        (job / "_job.env").write_text(
            "name=x/y\nsetting=TOOL=layout\nsetting=FACTORY=ad\n"
        )
        self.assertEqual(h.tool_of("x/y/v001", self.base / "art"), "ad")

    def test_qa_reads_the_comments_page_and_every_file_needs_a_look(self):
        h = self.hub
        root = self.base / "art/renders"
        job = root / "shop/banner"
        job.mkdir(parents=True)
        (job / "_job.env").write_text("setting=TOOL=layout\n")
        (job / "_comments.txt").write_text(
            "Comments on shop/banner (1)\nstatus: ✏️ CHANGES REQUESTED by A 2026-12-01 10:00 (#1)\n"
        )
        score = {
            "score": 70,
            "ai": True,
            "files": [
                {"file": "a.jpg", "kind": "picture", "parts": {"quality": 4}},
                {"file": "b.jpg", "kind": "picture", "parts": {"tech": 5}},
            ],
        }
        (job / "_score.json").write_text(json.dumps(score))
        r = h.qa_job(job, root)
        self.assertEqual(r["verdict"], "BLOCKED")
        self.assertTrue(any("b.jpg" in t for _l, t in r["ai_assisted"]))

    def test_quality_level_never_goes_past_what_the_score_can_show(self):
        level = self.hub.quality_level
        good = {
            "score": 95,
            "files": [{"file": "a.jpg", "kind": "picture", "parts": {"quality": 5}}],
        }
        self.assertEqual(level(good, False)[0][0], "L2")  # never L3 from a job score
        self.assertIn("blind", level(good, False)[1][1])
        self.assertEqual(level(good, True)[0][0], "L0")
        self.assertEqual(level(None, False)[0][0], "L1")
        self.assertEqual(level(good, False, {"a.jpg": False})[0][0], "L2")
        for now in ({"a.jpg": True}, {"a.jpg": False, "new.jpg": False}):
            self.assertEqual(level(good, False, now)[0][0], "L1", now)
        self.assertEqual(level(None, False, {})[0][0], "L0")  # nothing was checked
        for worse in (
            {**good, "score": 55},
            {**good, "score": None},
            {
                "score": 90,
                "files": [{"file": "a.jpg", "kind": "picture", "parts": {"tech": 5}}],
            },
            {
                "score": 90,
                "files": [
                    {
                        "file": "a.jpg",
                        "kind": "picture",
                        "parts": {"quality": 5, "tech": 2},
                    }
                ],
            },
        ):
            self.assertEqual(level(worse, False)[0][0], "L1", worse)

    def test_kind_stats(self):
        h = self.hub
        data = {
            "a": {"status": "paid", "price": 2000, "hours": 2, "kind": "shortclips"},
            "b": {
                "status": "delivered",
                "price": 1000,
                "hours": 1,
                "kind": "shortclips",
            },
            "c": {
                "status": "review",
                "price": 9000,
                "hours": 1,
                "kind": "shortclips",
            },  # not finished
            "d": {"status": "paid", "price": 600, "kind": "posts"},  # no hours
        }
        rows = h.kind_stats(data, cost_of=lambda n: 100.0)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["projects"], 2)
        self.assertEqual(rows[0]["baht_per_hour"], 925)  # (1900/2 + 900/1) / 2
        with self.assertRaises(SystemExit):
            h.check_value("hours", "-1")
        with self.assertRaises(SystemExit):
            h.check_value("kind", "two words")

    def test_deliver_leaves_out_links_to_other_places(self):
        job = self.base / "art/renders/acme/doc/v001"
        job.mkdir(parents=True)
        other = self.base / "other.pdf"
        other.write_text("another client's")
        (job / "a.pdf").write_text("a")
        (job / "b.pdf").symlink_to(other)
        finals, _sources = self.hub.deliver_files(job)
        self.assertEqual([f.name for f in finals], ["a.pdf"])

    def test_a_usd_scene_keeps_its_textures(self):
        job = self.base / "scene"
        (job / "usd/s01/textures").mkdir(parents=True)
        for f in (
            "s01.png",
            "usd/s01/s01.usdc",
            "usd/s01/textures/wood.png",
            "usd/s01/textures/leaf_mask.png",
        ):
            (job / f).write_text("x")
        finals, sources = self.hub.deliver_files(job)
        self.assertEqual([f.name for f in finals], ["s01.png"])
        pack = [
            "hero.fbx",
            "import_in_unreal.py",
            "scene.json",
            "textures/hero_mask.png",
        ]
        for f in pack:
            (job / "unreal" / f).parent.mkdir(parents=True, exist_ok=True)
            (job / "unreal" / f).write_text("x")
        finals, more = self.hub.deliver_files(job)
        self.assertEqual([f.name for f in finals], ["s01.png"])
        self.assertEqual(
            {
                f.relative_to(job / "unreal").as_posix()
                for f in set(more) - set(sources)
            },
            set(pack),
        )
        self.assertEqual(
            sorted(f.name for f in sources), ["leaf_mask.png", "s01.usdc", "wood.png"]
        )

    def test_the_drawings_of_an_anime_shot_are_sources(self):
        job = self.base / "anime"
        (job / "cels/hero").mkdir(parents=True)
        for f in ("c01.png", "anime.json", "cels/hero/0001.png"):
            (job / f).write_text("x")
        finals, sources = self.hub.deliver_files(job)
        self.assertEqual([f.name for f in finals], ["c01.png"])
        self.assertIn("0001.png", [f.name for f in sources])

    def test_the_parts_of_a_3d_model_go_whole(self):
        root = self.base / "art/renders"
        job = root / "acme/model3d/v001"
        parts = job / "jar_parts"
        parts.mkdir(parents=True)
        files = {"shape": "_edited.obj", "color": "color.png", "ao": "ao_mask.png"}
        for f in files.values():
            (parts / f).write_text("x")
        (parts / "parts.json").write_text(
            json.dumps({"engine": "hunyuan", "files": files})
        )
        (parts / "_scratch.png").write_text("x")  # not named by parts.json: left out
        (job / "odd_parts").mkdir()  # not a model apart: as any other folder
        (job / "odd_parts/b.png").write_text("x")
        (job / "odd_parts/parts.json").write_text("[]")
        for f in ("jar.glb", "jar_preview.jpg"):
            (job / f).write_text("x")
        (job / "_job.env").write_text("setting=TOOL=model3d\n")
        (job / "_job.log").write_text("done in 1s\n")
        ok = {"verdict": "READY", "automated": [], "ai_assisted": [], "human": []}
        with mock.patch.object(
            self.hub, "qa_job", lambda f, r: {**ok, "job": str(f.relative_to(r))}
        ):
            dest, _zip, _blocked = self.hub.deliver(
                "acme/model3d", renders=root, dest_root=self.base / "out"
            )

        def names(kind):
            top = dest / kind / "acme_model3d_v001"
            return sorted(
                f.relative_to(top).as_posix() for f in top.rglob("*") if f.is_file()
            )

        self.assertEqual(names("final"), ["jar_preview.jpg", "odd_parts/b.png"])
        whole = [f"jar_parts/{f}" for f in ("_edited.obj", "ao_mask.png", "color.png", "parts.json")]  # fmt: skip
        self.assertEqual(names("source"), ["jar.glb", *whole, "odd_parts/parts.json"])
        self.assertIn("South Korea", (dest / "LICENCES.txt").read_text())

    def test_a_usd_beside_the_finals_leaves_them(self):
        job = self.base / "model"
        job.mkdir(parents=True)
        (job / "textures").mkdir()
        for f in ("scene.usdc", "textures/wood.png", "preview.mp4", "qc.txt"):
            (job / f).write_text("x")
        finals, sources = self.hub.deliver_files(job)
        self.assertEqual([f.name for f in finals], ["preview.mp4"])
        self.assertEqual(sorted(f.name for f in sources), ["scene.usdc", "wood.png"])

    def test_deliver_takes_the_timelines_not_the_uncut_footage(self):
        import prod_report

        job = self.base / "art/renders/acme/cut/v001"
        (job / "timeline/media/made").mkdir(parents=True)
        (job / "timeline/media/made/lower_third_00.mov").write_bytes(b"\xff\x00")
        (job / "timeline/preview.png").write_bytes(b"\x89PNG\xff\x00")
        (job / "a_cut.pdf").write_text("a")
        (job / "timeline/media/whole.mp4").write_text("uncut")
        src = f"file://{job.resolve()}/timeline/media/whole.mp4"
        (job / "timeline/a.fcpxml").write_text(f'<media-rep src="{src}"/>')
        (job / "timeline/README.txt").write_text("how to")
        (job / "_job.env").write_text("TOOL=jumpcut\n")
        (job / "_job.log").write_text("done in 1s\n")
        dest, _zip, _blocked = self.hub.deliver(
            "acme/cut", force=True, renders=self.base / "art/renders",
            dest_root=self.base / "out")  # fmt: skip
        got = sorted(f.name for f in dest.rglob("*") if f.is_file())
        self.assertNotIn("whole.mp4", got)
        self.assertIn("a.fcpxml", got)
        self.assertIn("lower_third_00.mov", got)  # made for the cut, kept nowhere else
        self.assertEqual(next(dest.rglob("preview.png")).parts[-4], "final")
        text = next(dest.rglob("a.fcpxml")).read_text()
        self.assertNotIn(str(self.base), text)
        self.assertIn("timeline/media/whole.mp4", text)
        self.assertIn(
            "original footage is not in this package", (dest / "README.txt").read_text()
        )
        self.assertEqual(
            [f.name for f in prod_report.read_job(job)["files"]],
            ["a_cut.pdf", "preview.png"],
        )

    def test_qa_and_deliver_see_the_same_jobs_and_no_links(self):
        root = self.base / "art/renders"
        for name in ("shop/menu/v001", "2026-12-01/shop", "other/doc/v001"):
            (root / name).mkdir(parents=True)
            (root / name / "_job.env").write_text("TOOL=menu\n")
        got = [str(f.relative_to(root)) for f in self.hub.spec_folders("shop", root)]
        self.assertEqual(sorted(got), ["2026-12-01/shop", "shop/menu/v001"])
        (root / "shop/menu/v002").symlink_to(root / "other/doc/v001")
        with self.assertRaises(SystemExit):
            self.hub.spec_folders("shop/menu/v002", root)

    def test_deliver_package_and_block(self):
        import zipfile

        h = self.hub
        root = self.base / "art/renders"
        job = root / "acme/clip/v001"
        (job / "sub").mkdir(parents=True)
        (job / "_job.env").write_text("setting=TOOL=captions\n")
        (job / "_job.log").write_text("done in 1s, 1 file(s):\n")
        (job / "clip.mp4").write_bytes(b"x")
        (job / "clip.srt").write_text("1\n")
        (job / "sub/logo.svg").write_text("<svg/>")
        (job / "_score.json").write_text("{}")
        (job / "HOWTO.md").write_text("x")
        finals, sources = h.deliver_files(job)
        self.assertEqual([f.name for f in finals], ["clip.mp4"])
        self.assertEqual(sorted(f.name for f in sources), ["clip.srt", "logo.svg"])
        out = self.base / "deliveries"
        with mock.patch.object(
            h,
            "qa_job",
            lambda f, r: {
                "job": "acme/clip/v001",
                "verdict": "BLOCKED",
                "automated": [("FAIL", "x")],
                "ai_assisted": [],
                "human": [],
            },
        ):
            with self.assertRaises(SystemExit):
                h.deliver("acme/clip", dest_root=out, renders=root)
            self.assertFalse(any(out.rglob("*.zip")))
            _dest, zpath, blocked = h.deliver(
                "acme/clip", "Client", force=True, dest_root=out, renders=root
            )
        self.assertEqual(blocked, ["acme/clip/v001"])
        names = zipfile.ZipFile(zpath).namelist()
        self.assertTrue(any(n.endswith("final/acme_clip_v001/clip.mp4") for n in names))
        self.assertTrue(
            any(n.endswith("source/acme_clip_v001/sub/logo.svg") for n in names)
        )
        self.assertTrue(any(n.endswith("LICENCES.txt") for n in names))
        self.assertEqual(h.read_audit()[-1]["event"], "deliver")

    def test_deliver_pages_dated_jobs_and_empty(self):
        h = self.hub
        root = self.base / "art/renders"
        ar = root / "shop/ar/v001"
        (ar / "ar/duck").mkdir(parents=True)
        (ar / "_job.env").write_text("setting=TOOL=arview\n")
        (ar / "_job.log").write_text("done in 1s, 1 file(s):\n")
        (ar / "ar/duck/index.html").write_text(
            '<model-viewer src="model.glb" ios-src="model.usdz"></model-viewer>'
        )
        (ar / "ar/duck/model.glb").write_bytes(b"g")
        (ar / "ar/duck/model.usdz").write_bytes(b"u")
        (ar / "other.glb").write_bytes(b"o")
        finals, sources = h.deliver_files(ar)
        self.assertEqual(
            sorted(f.name for f in finals), ["index.html", "model.glb", "model.usdz"]
        )
        self.assertEqual([f.name for f in sources], ["other.glb"])
        dated = root / "2026-12-01/shop"
        dated.mkdir(parents=True)
        (dated / "_job.env").write_text("setting=TOOL=layout\n")
        (dated / "_job.log").write_text("done in 1s, 1 file(s):\n")
        (dated / "post.jpg").write_bytes(b"j")
        ok = {"verdict": "READY", "automated": [], "ai_assisted": [], "human": []}
        with mock.patch.object(
            h, "qa_job", lambda f, r: {**ok, "job": str(f.relative_to(r))}
        ):
            dest, _z, _b = h.deliver("shop", dest_root=self.base / "d", renders=root)
            self.assertTrue((dest / "final/2026-12-01_shop/post.jpg").is_file())
            queued = root / "shop/next/v001"
            queued.mkdir(parents=True)
            (queued / "_job.env").write_text("setting=TOOL=layout\n")
            with self.assertRaises(SystemExit):  # nothing finished yet
                h.deliver("shop/next", dest_root=self.base / "d", renders=root)
        older = (
            root / "shop/old/v001"
        )  # before prod-run logged "done in": its own score log says it finished
        older.mkdir(parents=True)
        (older / "_job.env").write_text("setting=TOOL=layout\n")
        (older / "_job.log").write_text("layout: 1 file\n")
        (older / "_score.log").write_text("x")
        (older / "a.jpg").write_bytes(b"j")
        with mock.patch.object(
            h, "qa_job", lambda f, r: {**ok, "job": str(f.relative_to(r))}
        ):
            h.deliver("shop/old", dest_root=self.base / "d", renders=root)
        for bad in ("nan", "inf"):
            with self.assertRaises(SystemExit):
                h.check_value("hours", bad)

    def test_models_on_disk(self):
        h = self.hub
        m = self.base / "models"
        (m / "whisper").mkdir(parents=True)
        (m / "whisper/w.bin").write_bytes(b"x" * 2048)
        (m / "huggingface/hub/models--org--name").mkdir(parents=True)
        (m / "huggingface/hub/models--org--name/a").write_bytes(b"y" * 100)
        elsewhere = self.base / "shared.bin"
        elsewhere.write_bytes(b"z" * 5000)
        (m / "huggingface/hub/models--org--name/link").symlink_to(
            elsewhere
        )  # a blob kept in another cache
        (m / "huggingface/hub/models--org--name/link2").symlink_to(
            elsewhere
        )  # counted once
        rows = {n: s for n, s, _u in h.on_disk()}
        self.assertEqual(rows["whisper"], 2048)
        self.assertEqual(rows["hf: org/name"], 5100)
        out = self.run_cli(h.models_cli, "--unused", "1")
        self.assertIn("Whisper large-v3", out)


if __name__ == "__main__":
    unittest.main()
