#!/usr/bin/env python3
"""The refresh against a made-up mirror and a stand-in for pct: python3 neon_standby_refresh_test.py"""

import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

REFRESH = Path(__file__).with_name("neon-standby-refresh.sh")
FAKE_PCT = """#!/bin/bash
case "$*" in
  status*) echo "status: running" ;;
  *"test -e"*) exit 1 ;;
  *state*) cat "$FAKE/have" ;;
  *inbox*) tar -C "$FAKE/inbox" -xf - ;;
  *neon-standby-restore*) echo restored ;;
esac
"""


class RefreshTest(unittest.TestCase):
    def setUp(self) -> None:
        self.root = Path(tempfile.mkdtemp(prefix="standby-test-"))
        self.addCleanup(shutil.rmtree, self.root, True)
        for name in ("bin", "inbox", "stage"):
            (self.root / name).mkdir()
        pct = self.root / "bin" / "pct"
        pct.write_text(FAKE_PCT)
        pct.chmod(0o755)
        (self.root / "have").write_text("")
        (self.root / "none").write_text("")

    def dump(self, folder: str, name: str) -> None:
        path = self.root / "mirror" / folder
        path.mkdir(parents=True, exist_ok=True)
        (path / f"{name}.dump.age").write_text(name)
        (path / f"{name}.dump.manifest.tsv.age").write_text(f"manifest {name}")

    def refresh(self, *targets: str) -> tuple[int, dict[str, str], str]:
        (self.root / "expected").write_text("\n".join(targets) + "\n")
        run = subprocess.run(
            ["bash", str(REFRESH)],
            env={
                "PATH": f"{self.root / 'bin'}:{os.environ['PATH']}",
                "FAKE": str(self.root),
                "MIRROR": str(self.root / "mirror"),
                "EXPECTED": str(self.root / "expected"),
                "RETIRED": str(self.root / "none"),
                "EXCLUDE": str(self.root / "none"),
                "STAGE_ROOT": str(self.root / "stage"),
            },
            capture_output=True,
            text=True,
            check=False,
        )
        got = {
            d.name: (d / "dump.name").read_text().strip()
            for d in (self.root / "inbox").iterdir()
        }
        for name, dump in got.items():
            stem = dump.removesuffix(".dump.age")
            self.assertEqual(
                (self.root / "inbox" / name / "dump.age").read_text(), stem
            )
            self.assertEqual(
                (self.root / "inbox" / name / "manifest.tsv.age").read_text(),
                f"manifest {stem}",
            )
        return run.returncode, got, run.stdout + run.stderr

    def test_a_nightly_target_has_one_database(self) -> None:
        self.dump("daily/shop", "2026-12-29T020000-aaaa")
        self.dump("daily/shop", "2026-12-30T020000-bbbb")
        code, got, _ = self.refresh("shop")
        self.assertEqual((code, got), (0, {"shop": "2026-12-30T020000-bbbb.dump.age"}))

    def test_newer_light_dump_is_kept_beside_the_full_one(self) -> None:
        self.dump("daily/knowledge", "2026-12-09T020000-aaaa")
        self.dump("daily/knowledge", "2026-12-20T020000-bbbb.light")
        self.dump("daily/knowledge", "2026-12-27T020000-cccc.light")
        code, got, out = self.refresh("knowledge")
        self.assertEqual(code, 0, out)
        self.assertEqual(
            got,
            {
                "knowledge": "2026-12-09T020000-aaaa.dump.age",
                "knowledge-light": "2026-12-27T020000-cccc.light.dump.age",
            },
        )
        self.assertIn("full copy is 2026-12-09", out)

    def test_monthly_full_dump_with_a_newer_light_one(self) -> None:
        self.dump("monthly/knowledge", "2026-12-06T020000-aaaa")
        self.dump("daily/knowledge", "2026-12-27T020000-cccc.light")
        _, got, _ = self.refresh("knowledge")
        self.assertEqual(got["knowledge"], "2026-12-06T020000-aaaa.dump.age")
        self.assertEqual(
            got["knowledge-light"], "2026-12-27T020000-cccc.light.dump.age"
        )

    def test_a_newer_full_dump_goes_into_both(self) -> None:
        self.dump("daily/knowledge", "2026-12-27T020000-cccc.light")
        self.dump("daily/knowledge", "2027-01-03T020000-dddd")
        _, got, _ = self.refresh("knowledge")
        full = "2027-01-03T020000-dddd.dump.age"
        self.assertEqual(got, {"knowledge": full, "knowledge-light": full})

    def test_a_light_copy_does_not_stay_behind_when_light_dumps_end(self) -> None:
        self.dump("daily/knowledge", "2027-01-03T020000-dddd")
        (self.root / "have").write_text(
            "knowledge-light 2026-12-27T020000-cccc.light.dump.age\n"
        )
        _, got, _ = self.refresh("knowledge")
        self.assertEqual(got["knowledge-light"], "2027-01-03T020000-dddd.dump.age")

    def test_a_target_with_the_name_of_a_light_copy_keeps_its_own_dump(self) -> None:
        self.dump("daily/shop", "2026-12-09T020000-aaaa")
        self.dump("daily/shop", "2026-12-27T020000-cccc.light")
        self.dump("daily/shop-light", "2026-12-30T020000-bbbb")
        code, got, out = self.refresh("shop", "shop-light")
        self.assertEqual(code, 1)
        self.assertEqual(got["shop-light"], "2026-12-30T020000-bbbb.dump.age")
        self.assertIn("a target of its own", out)

    def test_only_light_dumps_fill_both(self) -> None:
        self.dump("daily/knowledge", "2026-12-27T020000-cccc.light")
        _, got, out = self.refresh("knowledge")
        light = "2026-12-27T020000-cccc.light.dump.age"
        self.assertEqual(got, {"knowledge": light, "knowledge-light": light})
        self.assertIn("only light dumps", out)

    def test_dumps_the_standby_holds_are_skipped(self) -> None:
        self.dump("daily/knowledge", "2026-12-09T020000-aaaa")
        self.dump("daily/knowledge", "2026-12-27T020000-cccc.light")
        (self.root / "have").write_text(
            "knowledge 2026-12-09T020000-aaaa.dump.age\n"
            "knowledge-light 2026-12-27T020000-cccc.light.dump.age\n"
        )
        code, got, out = self.refresh("knowledge")
        self.assertEqual((code, got), (0, {}))
        self.assertIn("pushed=0 unchanged=2", out)

    def test_a_target_without_a_dump_fails_the_run(self) -> None:
        self.dump("daily/shop", "2026-12-30T020000-bbbb")
        code, got, out = self.refresh("gone", "shop")
        self.assertEqual(code, 1)
        self.assertEqual(list(got), ["shop"])
        self.assertIn("FAIL gone", out)


if __name__ == "__main__":
    unittest.main()
