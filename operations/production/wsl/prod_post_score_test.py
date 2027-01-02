"""Tests for prod_post_score.py (standard library only): python3 prod_post_score_test.py"""

import datetime as dt
import json
import os
import pathlib
import sys
import tempfile
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).parent))
import prod_post_score as pp  # noqa: E402

T0 = dt.datetime(2026, 11, 1, 10, 0, tzinfo=dt.UTC)


def iso(t):
    return t.isoformat(timespec="seconds")


def part(platform, done, checks, state="published"):
    """checks: [(hours after done, {counts})]"""
    return {"platform": platform, "state": state, "done": iso(done),
            "stats": [{"at": iso(done + dt.timedelta(hours=h)), **c} for h, c in checks]}  # fmt: skip


def post(pid, job, day, parts):
    return {
        "id": pid,
        "job": job,
        "at": iso(T0 + dt.timedelta(days=day)),
        "targets": parts,
    }


def usual(pid, day, views, likes, platform="instagram"):
    done = T0 + dt.timedelta(days=day)
    return post(
        pid,
        f"p/social/v{day:03d}",
        day,
        [part(platform, done, [(48, {"views": views, "likes": likes})])],
    )


class AgeTest(unittest.TestCase):
    def test_check_nearest_two_days_inside_the_window(self):
        t = part(
            "instagram",
            T0,
            [
                (6, {"views": 10}),
                (40, {"views": 80}),
                (50, {"views": 100}),
                (90, {"views": 300}),
            ],
        )
        got = pp.at_age(t)
        self.assertEqual((got["views"], got["age_h"]), (100, 50.0))

    def test_check_without_views_is_passed_over(self):
        t = part("instagram", T0, [(48, {"likes": 9}), (52, {"views": 70, "likes": 9})])
        self.assertEqual(pp.at_age(t)["views"], 70)

    def test_no_check_in_the_window(self):
        self.assertIsNone(
            pp.at_age(part("instagram", T0, [(6, {"views": 10}), (100, {"views": 5})]))
        )
        self.assertIsNone(
            pp.at_age({"platform": "instagram", "state": "published", "stats": []})
        )

    def test_measures(self):
        self.assertEqual(
            pp.measures({"views": 200, "likes": 10, "comments": 4, "saves": 6}),
            (200, 0.1),
        )
        self.assertEqual(
            pp.measures({"reach": 50, "likes": 5}), (50, 0.1)
        )  # reach when no views
        self.assertEqual(pp.measures({"likes": 5}), (None, None))
        self.assertEqual(pp.measures({"views": 0, "likes": 0}), (0, None))


class ScoreTest(unittest.TestCase):
    def test_ratio_part_log_scale(self):
        self.assertEqual(pp.ratio_part(100, 100), 2.5)
        self.assertEqual(pp.ratio_part(400, 100), 5)
        self.assertEqual(pp.ratio_part(25, 100), 0)
        self.assertEqual(pp.ratio_part(0, 100), 0)
        self.assertEqual(
            pp.ratio_part(10, 0), 5.0
        )  # usual 0: anything more is the most
        self.assertEqual(pp.ratio_part(0, 0), 2.5)
        self.assertIsNone(pp.ratio_part(None, 10))

    def test_needs_three_earlier_posts_on_the_same_platform(self):
        posts = [usual("a", 1, 100, 5), usual("b", 2, 100, 5), usual("c", 3, 400, 20, platform="tiktok"),
                 usual("d", 4, 100, 5), usual("e", 5, 400, 40)]  # fmt: skip
        rows = {r["id"]: r for r in pp.post_rows(posts, root="/nonexistent")}
        self.assertIsNone(rows["d"]["score"])  # only 2 earlier on instagram
        self.assertIsNone(rows["c"]["score"])  # tiktok: none earlier
        e = rows["e"]
        self.assertEqual(
            (e["earlier"], e["usual_views"], e["usual_engage"]), (3, 100, 0.05)
        )
        # views x4 -> 5, engagement 0.1 vs 0.05 = x2 -> 3.75: 20 * (0.6*5 + 0.4*3.75) = 90
        self.assertEqual(e["score"], 90)

    def test_channels_are_compared_apart(self):
        main = [usual(x, n, 1000, 50) for n, x in enumerate("abc", 1)]
        ghost = [
            {**usual(x, n, 10, 1), "channel": "ghost"} for n, x in enumerate("defg", 4)
        ]
        rows = {r["id"]: r for r in pp.post_rows(main + ghost)}
        self.assertEqual((rows["d"]["earlier"], rows["d"]["score"]), (0, None))
        self.assertEqual((rows["g"]["earlier"], rows["g"]["score"]), (3, 50))

    def test_usual_post_scores_50(self):
        posts = [usual(c, i, 100, 5) for i, c in enumerate("abcd", 1)]
        self.assertEqual(pp.post_rows(posts, root="/nonexistent")[-1]["score"], 50)

    def test_engagement_counts_when_the_usual_is_zero(self):
        posts = [usual(c, i, 100, 0) for i, c in enumerate("abc", 1)] + [
            usual("d", 4, 100, 50)
        ]
        # usual views (2.5), engagement above a zero usual (5): 20 * (0.6*2.5 + 0.4*5) = 70
        self.assertEqual(pp.post_rows(posts, root="/nonexistent")[-1]["score"], 70)

    def test_unpublished_and_unread_parts(self):
        done = T0 + dt.timedelta(days=9)
        p = post("x", "p/social/v009", 9, [part("instagram", done, [], state="failed"),
                                            part("facebook", done, [(5, {"views": 3})])])  # fmt: skip
        rows = pp.post_rows([p], root="/nonexistent")
        self.assertEqual([r["platform"] for r in rows], ["facebook"])
        self.assertIsNone(rows[0]["views"])

    def test_ai_score_of_the_job(self):
        with tempfile.TemporaryDirectory() as d:
            job = pathlib.Path(d, "renders", "p", "social", "v001")
            job.mkdir(parents=True)
            (job / "_score.json").write_text(json.dumps({"score": 77, "ai": True}))
            self.assertEqual(pp.job_ai_score("p/social/v001", root=d), 77)
            (job / "_score.json").write_text(json.dumps({"score": 90, "ai": False}))
            self.assertIsNone(pp.job_ai_score("p/social/v001", root=d))  # measured only
        self.assertIsNone(pp.job_ai_score("nope/v001", root="/nonexistent"))

    def test_post_band(self):
        self.assertEqual(
            [pp.post_band(s) for s in (90, 65, 50, 35, 10)],
            ["ดีกว่าปกติ", "ดีกว่าปกติ", "ราวปกติ", "ราวปกติ", "ต่ำกว่าปกติ"],
        )

    def test_spearman(self):
        self.assertIsNone(pp.spearman([(1, 1)] * 7))
        self.assertEqual(pp.spearman([(i, i * 10) for i in range(8)]), 1.0)
        self.assertEqual(pp.spearman([(i, -i) for i in range(8)]), -1.0)
        self.assertEqual(pp.ranks([5, 1, 5, 3]), [2.5, 0.0, 2.5, 1.0])


class ReportTest(unittest.TestCase):
    def test_no_posts(self):
        self.assertEqual(
            pp.post_report(30, posts=[], now=T0), ["โพสต์ 30 วันล่าสุด: ยังไม่มีโพสต์ที่ลงแล้ว"]
        )

    def test_report_lines(self):
        posts = [usual(c, i, 100, 5) for i, c in enumerate("abc", 1)] + [
            usual("d", 4, 200, 10)
        ]
        young_done = T0 + dt.timedelta(days=10)
        posts.append(
            post(
                "y",
                "p/social/v010",
                10,
                [part("instagram", young_done, [(6, {"views": 9})])],
            )
        )
        now = young_done + dt.timedelta(hours=12)
        text = "\n".join(pp.post_report(30, posts=posts, root="/nonexistent", now=now))
        self.assertIn("โพสต์ 30 วันล่าสุด: 5 โพสต์", text)
        # x2 views (3.75), usual engagement (2.5): 20 * (0.6*3.75 + 0.4*2.5) = 65
        self.assertIn(" 65 ดีกว่าปกติ", text)
        self.assertIn("ig 65: ดู 200 (×2.0 ของปกติ) · มีส่วนร่วม 5.0% (×1.0 ของปกติ)", text)
        self.assertIn("ยังเทียบไม่ได้ 3 โพสต์", text)
        self.assertIn("ยังไม่ถึง 2 วัน 1 โพสต์", text)

    def test_summary(self):
        posts = [usual(c, i, 100, 5) for i, c in enumerate("abc", 1)] + [
            usual("d", 4, 200, 10)
        ]
        now = T0 + dt.timedelta(days=6)
        got = pp.post_summary(30, posts=posts, root="/nonexistent", now=now)
        self.assertEqual(got, {"posts": 4, "scored": 1, "mean": 65,
                               "best": {"job": "p/social/v004", "score": 65}, "waiting": 3, "young": 0})  # fmt: skip
        self.assertEqual(pp.post_summary(7, posts=[], now=now)["posts"], 0)
        self.assertIsNone(pp.post_summary(7, posts=[], now=now)["mean"])

    def test_trial_job_posts_are_left_out(self):
        posts = [usual(c, i, 100, 5) for i, c in enumerate("abc", 1)] + [
            usual("d", 4, 200, 10)
        ]
        now = T0 + dt.timedelta(days=6)
        with tempfile.TemporaryDirectory() as d:
            pathlib.Path(d, "scores").mkdir()
            pathlib.Path(d, "scores", "tests.txt").write_text("p/social/v004\n")
            got = pp.post_summary(30, posts=posts, root=d, now=now)
        self.assertEqual((got["posts"], got["scored"], got["best"]), (3, 0, None))
        with tempfile.TemporaryDirectory() as d:  # TEST=1, render folder cleaned up
            pathlib.Path(d, "scores").mkdir()
            pathlib.Path(d, "scores", "scores.jsonl").write_text(
                json.dumps({"job": "p/social/v004", "test": True}) + "\n"
            )
            got = pp.post_summary(30, posts=posts, root=d, now=now)
        self.assertEqual((got["posts"], got["best"]), (3, None))

    def test_ai_agreement_counts_posts_not_platforms(self):
        with tempfile.TemporaryDirectory() as d:
            posts = []
            for i in range(6):
                day = i + 1
                job = f"p/social/v{day:03d}"
                folder = pathlib.Path(d, "renders", job)
                folder.mkdir(parents=True)
                (folder / "_score.json").write_text(
                    json.dumps({"score": 60 + i, "ai": True})
                )
                done = T0 + dt.timedelta(days=day)
                posts.append(post(f"x{i}", job, day, [
                    part(pf, done, [(48, {"views": 100 * day, "likes": 5})])
                    for pf in ("instagram", "facebook", "youtube", "tiktok")]))  # fmt: skip
            now = T0 + dt.timedelta(days=10)
            text = "\n".join(pp.post_report(30, posts=posts, root=d, now=now))
        # 3 posts scored (4 platforms each): 3 posts, not 12 parts
        self.assertIn("เทียบคะแนน AI กับคนดู: มี 3 โพสต์ ต้องมีอย่างน้อย 8", text)

    def test_reads_post_files(self):
        with tempfile.TemporaryDirectory() as d:
            pathlib.Path(d, "a1.json").write_text(json.dumps(usual("a1", 1, 10, 1)))
            pathlib.Path(d, "bad.json").write_text("{half")
            pathlib.Path(d, "list.json").write_text("[]")
            pathlib.Path(d, "other.json").write_text('{"id": "z"}')
            self.assertEqual([p["id"] for p in pp.read_posts(d)], ["a1"])
        self.assertEqual(pp.read_posts("/nonexistent"), [])


class GapTest(unittest.TestCase):
    def scores(self, d, rows):
        pathlib.Path(d, "scores").mkdir()
        pathlib.Path(d, "scores", "scores.jsonl").write_text(
            "".join(json.dumps(r) + "\n" for r in rows)
        )

    def job(self, d, job, made, name="a_9x16.mp4"):
        f = pathlib.Path(d, "renders", job, name)
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text("x")
        os.utime(f, (made.timestamp(), made.timestamp()))

    def test_regular_posting_says_nothing(self):
        now = T0 + dt.timedelta(days=5)
        self.assertEqual(
            pp.posting_gap([usual("a", 1, 10, 1)], "/nonexistent", now), []
        )

    def test_gap_and_ready_jobs(self):
        now = T0 + dt.timedelta(days=20)
        new, old = now - dt.timedelta(days=2), now - dt.timedelta(days=60)
        jobs = [  # job, score, made, file name
            ("shop/social/v001", 80, new, "a_9x16.mp4"),
            ("shop/social/v002", 90, new, "a_9x16.mp4"),
            ("cafe/autoedit/v001", 78, new, "talk_4x5.jpg"),
            ("p/social/v001", 99, new, "a_9x16.mp4"),  # posted (another version)
            ("gone/social/v001", 99, new, "a_9x16.mp4"),  # its post was cancelled
            ("low/social/v001", 60, new, "a_9x16.mp4"),
            ("cap/captions/v001", 95, new, "talk_captions.mp4"),  # not postable as is
            ("old/social/v001", 95, old, "a_9x16.mp4"),  # rescored later, made long ago
            (
                "tall/social/v001",
                95,
                new,
                "a_9x16.jpg",
            ),  # no platform takes a tall picture
        ]
        rows = [{"job": j, "tool": j.split("/")[1], "score": s, "ai": True,
                 "time": now.astimezone().strftime("%Y-%m-%dT%H:%M:%S")}
                for j, s, _m, _n in jobs]  # fmt: skip
        rows += [
            {"job": "trial/social/v001", "tool": "social", "score": 95, "ai": True, "test": True},
            {"job": "measured/social/v001", "tool": "social", "score": 95},
            {"job": "cleaned/social/v001", "tool": "social", "score": 95, "ai": True},
        ]  # fmt: skip
        cancelled = usual("c", 1, 10, 1)
        cancelled["job"] = "gone/social/v001"
        cancelled["targets"][0]["state"] = "cancelled"
        posts = [usual("a", 1, 10, 1), cancelled]
        posts[0]["job"] = "p/social/v009"
        with tempfile.TemporaryDirectory() as d:
            self.scores(d, rows)
            for j, _s, made, name in jobs:
                self.job(d, j, made, name)
            self.job(d, "shop/social/v002", new, "b_1x1.jpg")  # two sources
            self.job(d, "gone/social/v001", new, "My Clip_9x16.mp4")
            self.job(d, "gone/social/v001", new, "a_1x1.jpg")
            for j in ("trial/social/v001", "measured/social/v001"):
                self.job(d, j, new)
            lines = pp.posting_gap(posts, d, now)
        self.assertEqual(lines[0], "ไม่ได้โพสต์มา 19 วัน (ล่าสุด 2026-11-02)")
        self.assertEqual(
            lines[2:5],
            [
                "   99  prod post gone/social/v001 --caption '...'",
                "   90  prod post shop/social/v002 --caption '...'",
                "   78  prod post cafe/autoedit/v001 --caption '...'",
            ],
        )
        text = "\n".join(lines)
        for left_out in ("shop/social/v001", " p/social", "low/", "cap/", "old/", "tall/",
                         "trial/", "measured/", "cleaned/"):  # fmt: skip
            self.assertNotIn(left_out, text)

    def test_state(self):
        with tempfile.TemporaryDirectory() as d:
            self.scores(d, [])
            self.assertEqual(
                pp.posting_state([], d, T0),
                {"last": None, "idle_days": None, "ready": []},
            )
            now = T0 + dt.timedelta(days=9)
            got = pp.posting_state([usual("a", 1, 10, 1)], d, now)
        self.assertEqual((got["last"], got["idle_days"]), ("2026-11-02", 8))

    def test_never_posted(self):
        with tempfile.TemporaryDirectory() as d:
            self.scores(d, [])
            self.assertEqual(pp.posting_gap([], d, T0), ["ยังไม่เคยโพสต์งานผ่าน prod post"])


if __name__ == "__main__":
    unittest.main()
