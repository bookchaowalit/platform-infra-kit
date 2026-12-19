"""Tests for prod_report.py: python3 -m unittest prod_report_test

Finding the jobs and writing the page need only the standard library (no pictures)."""

import datetime as dt
import json
import pathlib
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, str(pathlib.Path(__file__).parent))
import prod_report as rp  # noqa: E402

NOW = dt.datetime(2026, 12, 19, 12, 0)


def job(
    root,
    name,
    version,
    when,
    score=80,
    files=("a_9x16.mp4", "a_check.jpg"),
    factory="short",
):
    d = root / "renders" / name / version
    d.mkdir(parents=True)
    (d / "_job.env").write_text(
        f"name={name}\nsetting=TOOL=factory\nsetting=FACTORY={factory}\n",
        encoding="utf-8",
    )
    (d / "_score.json").write_text(
        json.dumps({"time": when.isoformat(), "score": score}), encoding="utf-8"
    )
    for f in files:
        (d / f).write_text("x")
    return d


class ReportTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = pathlib.Path(self.tmp.name)
        job(self.root, "cafe/short", "v001", NOW - dt.timedelta(days=3), 70)
        job(
            self.root,
            "cafe/short",
            "v002",
            NOW - dt.timedelta(days=2),
            85,
            ("a_9x16.mp4", "b_4x5.jpg", "menu.pdf"),
        )
        job(
            self.root, "cafe/poster", "v001", NOW - dt.timedelta(days=60), 90
        )  # older than 30 days
        job(
            self.root, "other/short", "v001", NOW - dt.timedelta(days=1), 99
        )  # another client
        self.patch = mock.patch.multiple(
            rp, thumb=lambda p, width=240: None, post_rows=lambda project, since: []
        )
        self.patch.start()

    def tearDown(self):
        self.patch.stop()
        self.tmp.cleanup()

    def test_the_latest_version_of_each_job_in_the_period(self):
        dest, jobs, _posts = rp.build(
            "cafe", 30, root=self.root, now=NOW, out=self.root / "out"
        )
        self.assertEqual(len(jobs), 1)
        j = jobs[0]
        self.assertEqual((j["score"], j["rounds"]), (85, 2))
        self.assertEqual(
            rp.counts(j["files"]), {"video": 1, "picture": 1, "document": 1}
        )  # no _check
        page = dest.read_text(encoding="utf-8")
        self.assertIn("คลิปสั้นจากคลิปยาว", page)
        self.assertIn("ทำ 2 รอบ", page)
        self.assertNotIn("other/short", page)
        self.assertNotIn("ต้นทุนภายใน", page)  # cost only when asked
        self.assertEqual(dest.name, "report-2026-12-19.html")

    def test_cost_only_with_the_flag(self):
        cost = {
            "jobs": 1,
            "hours": 0.2,
            "power_thb": 0.25,
            "cloud_thb": 0.0,
            "total_thb": 0.25,
        }
        with mock.patch.object(rp, "cost_rows", return_value=cost):
            dest, _j, _p = rp.build(
                "cafe",
                30,
                with_cost=True,
                root=self.root,
                now=NOW,
                out=self.root / "o2",
            )
        self.assertIn("ต้นทุนภายใน", dest.read_text(encoding="utf-8"))
        self.assertIn("0.25 บาท", dest.read_text(encoding="utf-8"))

    def test_an_unknown_project_or_a_bad_name_stops(self):
        for bad in ("nobody", "../etc"):
            with self.assertRaises(SystemExit, msg=bad):
                rp.build(bad, 30, root=self.root, now=NOW, out=self.root / "o3")

    def test_a_failed_newer_run_is_not_the_delivered_one(self):
        state = self.root / "state"
        state.mkdir()
        (state / "runs.tsv").write_text(
            "2026-12-17T10:00:00\tcafe/short/v001\tcafe\t30\t1\t0\n"
            "2026-12-18T10:00:00\tcafe/short/v002\tcafe\t30\t1\t1\n",
            encoding="utf-8",
        )
        _dest, jobs, _p = rp.build(
            "cafe", 30, root=self.root, now=NOW, out=self.root / "o4", state=state
        )
        self.assertEqual([(j["score"], j["rounds"]) for j in jobs], [(70, 1)])

    def test_the_name_as_prod_writes_it_and_no_frames(self):
        d = job(
            self.root,
            "cafe-one/blend",
            "v001",
            NOW - dt.timedelta(days=1),
            75,
            ("film.mp4",),
        )
        (d / "frames").mkdir()
        for i in range(5):
            (d / "frames" / f"{i:04d}.png").write_text("x")
        _dest, jobs, _p = rp.build(
            "Cafe_One", 30, root=self.root, now=NOW, out=self.root / "o5"
        )
        self.assertEqual(rp.counts(jobs[0]["files"]), {"video": 1})

    def test_shares_as_percent(self):
        self.assertEqual(rp.pct(0.05), "5.0%")
        self.assertEqual(rp.pct(None), "-")

    def test_helpers_are_not_work(self):
        for name in (
            "x_check.jpg",
            "x_proof.jpg",
            "_score.json",
            "x_sheet.jpg",
            "x_alpha.mov",
        ):
            self.assertIsNone(rp.kind_of(pathlib.Path(name)), name)
        self.assertEqual(rp.kind_of(pathlib.Path("x_print.pdf")), "document")


if __name__ == "__main__":
    unittest.main()
