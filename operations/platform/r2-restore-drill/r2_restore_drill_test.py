#!/usr/bin/env python3
"""The drill against made-up buckets and a stand-in for rclone: python3 r2_restore_drill_test.py"""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

DRILL = Path(__file__).with_name("r2-restore-drill.py")
FAKE = """#!/usr/bin/env python3
import shutil, sys
from pathlib import Path
args = sys.argv[1:]
source, target = Path(args[args.index("copy") + 1]), Path(args[args.index("copy") + 2])
for name in Path(args[args.index("--files-from-raw") + 1]).read_text().splitlines():
    if (source / name).is_file():
        (target / name).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source / name, target / name)
"""
PARQUET = b"PAR1" + b"x" * 20 + (10).to_bytes(4, "little") + b"PAR1"


class DrillTest(unittest.TestCase):
    def setUp(self) -> None:
        self.root = Path(tempfile.mkdtemp(prefix="r2-drill-test-"))
        self.addCleanup(shutil.rmtree, self.root, True)
        self.home, self.away = self.root / "home", self.root / "away"
        for name, data in {
            "bot/state.json": b"{}",
            "bot/person-U123.jsonl": b'{"a":1}\n',
            "lake/a.parquet": PARQUET,
        }.items():
            for side in (self.home, self.away):
                (side / name).parent.mkdir(parents=True, exist_ok=True)
                (side / name).write_bytes(data)
        (self.root / "scratch").mkdir()
        (self.root / "buckets").write_text("# comment\nbot\nlake\nempty-bucket\n")
        fake = self.root / "rclone"
        fake.write_text(FAKE)
        fake.chmod(0o755)

    def last_run(self, offset: float = 60, failed: str = "") -> None:
        stamp = time.strftime("%Y-%m-%dT%H%M%SZ", time.gmtime(time.time() + offset))
        (self.root / "last-run").write_text(
            f"ok=true run={stamp} sources=9 failed=[{failed}]\n"
        )

    def run_drill(self, **extra: str) -> tuple[int, dict, str]:
        settings = {
            "PATH": os.environ["PATH"],
            "RCLONE": str(self.root / "rclone"),
            "R2_DRILL_MIRROR": str(self.home),
            "R2_DRILL_REMOTE": str(self.away),
            "R2_DRILL_BUCKETS": str(self.root / "buckets"),
            "R2_DRILL_OFFSITE_LAST_RUN": str(self.root / "last-run"),
            "R2_DRILL_STATE": str(self.root / "state"),
            "R2_DRILL_SCRATCH": str(self.root / "scratch"),
            **extra,
        }
        done = subprocess.run(
            [sys.executable, str(DRILL)],
            env=settings,
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(done.stderr, "")
        self.assertEqual(
            list((self.root / "scratch").iterdir()),
            [],
            "the scratch copy must be removed",
        )
        return (
            done.returncode,
            json.loads((self.root / "state/last-run.json").read_text()),
            done.stdout,
        )

    def test_every_bucket_comes_back(self) -> None:
        self.last_run()
        code, result, said = self.run_drill()
        self.assertEqual((code, result["ok"], result["files"]), (0, True, 3))
        self.assertIn("no mirrored objects", said)

    def test_lost_changed_and_broken_files_fail_without_naming_them(self) -> None:
        self.last_run()
        (self.away / "bot/person-U123.jsonl").unlink()
        (self.away / "bot/state.json").write_bytes(b"[]")
        for side in (self.home, self.away):
            (side / "lake/a.parquet").write_bytes(PARQUET[:-4])
        code, result, said = self.run_drill()
        self.assertEqual(code, 1)
        self.assertEqual(
            result["failed"], ["bot:1-missing,1-different", "lake:1-unreadable"]
        )
        self.assertNotIn("U123", said + json.dumps(result))

    def test_an_empty_marker_is_fine_but_an_emptied_file_is_not(self) -> None:
        for side in (self.home, self.away):
            (side / "bot/claim.json").write_bytes(b"")
        self.last_run()
        self.assertTrue(self.run_drill()[1]["ok"])
        (self.away / "bot/state.json").write_bytes(b"")
        self.assertEqual(self.run_drill()[1]["failed"], ["bot:1-different"])

    def test_a_file_newer_than_the_offsite_run_is_not_expected_there(self) -> None:
        self.last_run(offset=-3600)
        code, result, _ = self.run_drill()
        self.assertEqual((code, result["failed"]), (1, ["nothing-restored"]))

    def test_a_bucket_that_had_files_and_is_gone_fails(self) -> None:
        self.last_run()
        self.assertTrue(self.run_drill()[1]["ok"])
        shutil.rmtree(self.home / "lake")
        self.assertEqual(self.run_drill()[1]["failed"], ["lake:gone"])
        self.assertEqual(
            self.run_drill()[1]["failed"],
            ["lake:gone"],
            "it stays a failure until somebody looks",
        )

    def test_a_run_that_could_not_look_does_not_forget_the_buckets(self) -> None:
        self.last_run()
        self.run_drill()
        self.last_run(failed="sync:r2-buckets")
        self.run_drill()
        shutil.rmtree(self.home / "lake")
        self.last_run()
        self.assertEqual(self.run_drill()[1]["failed"], ["lake:gone"])

    def test_a_bucket_with_only_new_files_is_not_gone(self) -> None:
        self.last_run()
        self.run_drill()
        (self.home / "later").write_text("")
        shutil.rmtree(self.home / "lake")
        time.sleep(1.1)
        self.last_run(offset=0)
        time.sleep(1.1)
        (self.home / "lake").mkdir()
        (self.home / "lake/new.parquet").write_bytes(PARQUET)
        self.assertTrue(self.run_drill()[1]["ok"])

    def test_what_the_offsite_copy_leaves_out_is_not_missing(self) -> None:
        for name in ("bot/a.dat", "bot/b.tmp", "bot/c.tmp/d.json"):
            (self.home / name).parent.mkdir(parents=True, exist_ok=True)
            (self.home / name).write_text("{}")
        self.last_run()
        self.assertEqual(self.run_drill()[1]["files"], 3)

    def test_a_cut_off_picture_fails(self) -> None:
        for side in (self.home, self.away):
            (side / "bot/a.jpg").write_bytes(b"\xff\xd8\xff\xe0 cut off")
        self.last_run()
        self.assertEqual(self.run_drill()[1]["failed"], ["bot:1-unreadable"])

    def test_an_unusable_offsite_run_fails(self) -> None:
        self.last_run(failed="sync:r2-buckets")
        self.assertEqual(self.run_drill()[1]["failed"], ["offsite:r2-buckets-failed"])
        self.last_run(offset=-9 * 86400)
        self.assertEqual(self.run_drill()[1]["failed"], ["offsite:too-old"])
        self.last_run(failed="slow:735min")
        self.assertTrue(
            self.run_drill()[1]["ok"], "a slow run still uploaded everything"
        )

    def test_a_missing_list_fails(self) -> None:
        self.last_run()
        (self.root / "buckets").unlink()
        self.assertEqual(self.run_drill()[1]["failed"], ["config:FileNotFoundError"])

    def test_large_buckets_are_sampled(self) -> None:
        for n in range(20):
            for side in (self.home, self.away):
                (side / f"bot/n{n}.txt").write_text(str(n))
        self.last_run()
        _, result, _ = self.run_drill(R2_DRILL_SAMPLE="6")
        self.assertEqual(
            [(r["eligible"], r["restored"]) for r in result["buckets"]][:1], [(22, 6)]
        )


if __name__ == "__main__":
    unittest.main()
