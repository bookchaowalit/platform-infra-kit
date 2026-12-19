"""Tests for prod_cost.py (standard library): python3 -m unittest prod_cost_test"""

import datetime as dt
import json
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
NOW = dt.datetime.now().isoformat(timespec="seconds")
OLD = (dt.datetime.now() - dt.timedelta(days=60)).isoformat(timespec="seconds")


class CostTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = pathlib.Path(self.tmp.name)
        self.state = self.root / "state"
        self.state.mkdir()

    def tearDown(self):
        self.tmp.cleanup()

    def ledger(self, name, lines):
        (self.state / name).write_text(
            "".join("\t".join(map(str, x)) + "\n" for x in lines)
        )

    def test_runs_and_cloud_per_project(self):
        self.ledger("runs.tsv", [(NOW, "shop/ad/v001", "shop", 3600, 1, 0),
                                 (NOW, "shop/ad/v001", "shop", 1800, 1, 0),  # a resumed run
                                 (NOW, "preview/i2v/v001", "shop", 60, 0, 0),  # run for shop
                                 (NOW, "cafe/poster/v001", "", 3600, 0, 0),
                                 (OLD, "old/x/v001", "old", 9999, 1, 0)])  # fmt: skip
        self.ledger("cloud.tsv", [(NOW, "shop/i2v", "fal-ai/x", "0.700", "r1", "a clip"),
                                  (NOW, "shop/i2v", "fal-ai/x", "0.350", "r2", "a clip"),
                                  (NOW, "preview/i2v", "fal-ai/x", "0.100", "r3", "x", "shop")])  # fmt: skip  # fmt: skip
        runs, cloud = pc.gather(30, root=self.root, state=self.state)
        rows = pc.summary(runs, cloud, R)
        self.assertEqual(
            list(rows), ["shop", "cafe"]
        )  # costliest first; the old one is out of the 30 days
        shop = rows["shop"]
        self.assertEqual(
            shop["jobs"], 3
        )  # shop/ad/v001, preview/i2v/v001 and the cloud job shop/i2v
        self.assertAlmostEqual(shop["hours"], 1.5 + 60 / 3600)
        self.assertAlmostEqual(shop["cloud_usd"], 1.15)
        self.assertAlmostEqual(shop["cloud_thb"], 41.4)
        self.assertAlmostEqual(
            rows["cafe"]["power_thb"], 0.48
        )  # 1 h at 120 W and 4 baht

    def test_a_job_from_before_the_ledger_is_guessed_and_a_waiting_one_left_out(self):
        d = self.root / "renders/2026-12-07/lanterns"
        d.mkdir(parents=True)
        (d / "_job.env").write_text("script=x\n")
        (d / "_job.log").write_text("log\n")
        now = time.time()
        os.utime(d / "_job.env", (now - 120, now - 120))
        waiting = self.root / "renders/shop/gen/v009"
        waiting.mkdir(parents=True)
        (waiting / "_job.env").write_text("script=x\n")  # no _job.log: it never started
        runs, _cloud = pc.gather(30, root=self.root, state=self.state)
        self.assertEqual(
            [(x["project"], x.get("guess")) for x in runs], [("lanterns", True)]
        )
        self.assertAlmostEqual(runs[0]["seconds"], 120, delta=2)

    def test_a_job_in_the_ledger_is_not_guessed_again(self):
        d = self.root / "renders/shop/ad/v001"
        d.mkdir(parents=True)
        (d / "_job.env").write_text("script=x\n")
        (d / "_job.log").write_text("log\n")
        self.ledger("runs.tsv", [(NOW, "shop/ad/v001", "shop", 10, 1, 0)])
        runs, _cloud = pc.gather(30, root=self.root, state=self.state)
        self.assertEqual(len(runs), 1)
        self.assertFalse(runs[0].get("guess"))

    def test_rates_from_the_file_then_the_environment(self):
        cfg = self.root / "cost.json"
        cfg.write_text(json.dumps({"kwh_thb": 4.2, "gpu_w": 280, "other": 1}))
        with mock.patch.dict(os.environ, {"PROD_GPU_W": "300"}):
            r = pc.rates(cfg)
        self.assertEqual((r["kwh_thb"], r["gpu_w"], r["cpu_w"]), (4.2, 300.0, 120.0))

    def test_the_table(self):
        self.ledger("runs.tsv", [(NOW, "shop/ad/v001", "shop", 3600, 1, 0)])
        self.ledger("cloud.tsv", [(NOW, "shop/i2v", "m", "1.000", "r", "x")])
        buf = StringIO()
        with (
            mock.patch.object(pc, "STATE", self.state),
            mock.patch.object(pc, "ROOT", self.root),
            mock.patch.object(pc, "CONFIG", self.root / "none.json"),
            redirect_stdout(buf),
        ):
            pc.cli(["--days", "1"])
            pc.cli(["nosuch"])
        text = buf.getvalue()
        self.assertIn("shop", text)
        self.assertIn("$ 1.00", text)
        self.assertIn("no jobs", text)


if __name__ == "__main__":
    unittest.main()
