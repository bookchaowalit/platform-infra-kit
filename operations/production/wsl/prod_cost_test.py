"""Tests for prod_cost.py (standard library): python3 -m unittest prod_cost_test"""

import os
import pathlib
import sys
import tempfile
import time
import unittest
from contextlib import redirect_stdout
from io import StringIO
from unittest import mock

sys.path.insert(0, str(pathlib.Path(__file__).parent))
import prod_cost as pc  # noqa: E402

R = {"gpu_w": 250, "cpu_w": 120, "kwh_thb": 4.0, "usd_thb": 36}


class CostTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.renders = pathlib.Path(self.tmp.name, "renders")

    def tearDown(self):
        self.tmp.cleanup()

    def job(self, rel, env, log=""):
        d = self.renders / rel
        d.mkdir(parents=True)
        (d / "_job.env").write_text(env)
        if log:
            (d / "_job.log").write_text(log)
        return d

    def test_a_timed_gpu_job(self):
        d = self.job("shop/ad/v001", "script=x\nsetting=TOOL=factory\ntook=3600\n")
        j = pc.read_job(d, self.renders)
        self.assertEqual(
            (j["project"], j["seconds"], j["guess"], j["gpu"]),
            ("shop", 3600, False, True),
        )
        c = pc.cost_of(j, R)
        self.assertAlmostEqual(c["kwh"], 0.25)
        self.assertAlmostEqual(c["power_thb"], 1.0)

    def test_a_resumed_render_adds_its_parts_and_a_cloud_job_its_spend(self):
        d = self.job("shop/i2v/v002", "setting=GPU=0\ntook=60\ntook=30\n",
                     "cloud: about $0.70 for this job\n...\ncloud: about $0.35 for this job\n")  # fmt: skip
        j = pc.read_job(d, self.renders)
        self.assertEqual((j["seconds"], j["gpu"], j["cloud_usd"]), (90, False, 1.05))
        self.assertAlmostEqual(pc.cost_of(j, R)["cloud_thb"], 37.8)

    def test_an_old_job_has_its_time_from_its_files(self):
        d = self.job("2026-12-07/lanterns", "script=x\n", "log\n")
        now = time.time()
        os.utime(d / "_job.env", (now - 120, now - 120))
        os.utime(d / "_job.log", (now, now))
        j = pc.read_job(d, self.renders)
        self.assertEqual(j["project"], "lanterns")  # a dated job: its name
        self.assertTrue(j["guess"])
        self.assertAlmostEqual(j["seconds"], 120, delta=2)

    def test_a_job_named_apart_counts_for_its_project(self):
        d = self.job("preview/i2v/v001", "setting=PROJECT=shop\ntook=10\n")
        self.assertEqual(pc.read_job(d, self.renders)["project"], "shop")

    def test_summary_per_project(self):
        a = pc.read_job(self.job("shop/ad/v001", "took=3600\n"), self.renders)
        b = pc.read_job(self.job("shop/ad/v002", "took=1800\n"), self.renders)
        c = pc.read_job(
            self.job("cafe/poster/v001", "setting=GPU=0\ntook=3600\n"), self.renders
        )
        rows = pc.summary([a, b, c], R)
        self.assertEqual(list(rows), ["shop", "cafe"])  # the costliest first
        self.assertEqual(rows["shop"]["jobs"], 2)
        self.assertAlmostEqual(rows["shop"]["hours"], 1.5)
        self.assertAlmostEqual(rows["cafe"]["power_thb"], 0.48)

    def test_the_table(self):
        self.job("shop/ad/v001", "took=3600\n", "cloud: about $1.00 for this job\n")
        buf = StringIO()
        with (
            mock.patch.object(pc, "ROOT", pathlib.Path(self.tmp.name)),
            redirect_stdout(buf),
        ):
            pc.cli(["--days", "1"])
        text = buf.getvalue()
        self.assertIn("shop", text)
        self.assertIn("$ 1.00", text)
        buf = StringIO()
        with (
            mock.patch.object(pc, "ROOT", pathlib.Path(self.tmp.name)),
            redirect_stdout(buf),
        ):
            pc.cli(["nosuch"])
        self.assertIn("no jobs", buf.getvalue())


if __name__ == "__main__":
    unittest.main()
