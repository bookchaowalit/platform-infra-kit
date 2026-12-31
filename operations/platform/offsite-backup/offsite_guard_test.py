#!/usr/bin/env python3
"""What offsite-backup.sh sends, skips and reports, with a stand-in for rclone: python3 offsite_guard_test.py

test_offsite_backup.py beside it tries the pruning with the real rclone.
"""

import json
import os
import shutil
import subprocess
import tempfile
import unittest
from datetime import UTC, datetime, timedelta
from pathlib import Path

SCRIPT = Path(__file__).with_name("offsite-backup.sh")
# Writes each call down. versions/ of every source holds the folders named in $FAKE/versions.
FAKE_RCLONE = """#!/bin/bash
shift 2  # --config FILE
echo "$*" >> "$FAKE/calls"
case "$1" in
  about) cat "$FAKE/about" ;;
  lsf) cat "$FAKE/versions" ;;
esac
"""
FAKE_DATE = """#!/bin/bash
if [ "$*" = +%s ] && [ -s "$FAKE/clock" ]; then
  head -1 "$FAKE/clock"; sed -i 1d "$FAKE/clock"
else
  exec /usr/bin/date "$@"
fi
"""


class OffsiteGuardTest(unittest.TestCase):
    def setUp(self) -> None:
        self.root = Path(tempfile.mkdtemp(prefix="offsite-test-"))
        self.addCleanup(shutil.rmtree, self.root, True)
        (self.root / "bin").mkdir()
        for name, text in (("rclone", FAKE_RCLONE), ("date", FAKE_DATE)):
            (self.root / "bin" / name).write_text(text)
            (self.root / "bin" / name).chmod(0o755)
        (self.root / "conf").write_text("")
        (self.root / "versions").write_text("")
        self.drive(10)
        self.good = self.folder("good", "archive")

    def folder(self, name: str, *files: str) -> Path:
        path = self.root / "home" / name
        path.mkdir(parents=True)
        for file in files:
            (path / file).write_text("made up")
        return path

    def drive(self, used: int) -> None:
        (self.root / "about").write_text(
            json.dumps({"total": 100, "used": used}, indent=1)
        )

    def backup(self, **sources: Path) -> tuple[int, list[str], str]:
        (self.root / "sources").write_text(
            "".join(f"{n} {p}\n" for n, p in sources.items())
        )
        (self.root / "calls").write_text("")
        run = subprocess.run(
            ["bash", str(SCRIPT)],
            env={
                "PATH": f"{self.root / 'bin'}:{os.environ['PATH']}",
                "FAKE": str(self.root),
                "OFFSITE_RCLONE_CONFIG": str(self.root / "conf"),
                "OFFSITE_SOURCES_FILE": str(self.root / "sources"),
                "OFFSITE_REMOTE": "crypt:",
                "OFFSITE_STATE_DIR": str(self.root / "state"),
                "OFFSITE_LOCK": str(self.root / "lock"),
                "FULL_CHECK": "0",
            },
            capture_output=True,
            text=True,
            check=False,
        )
        calls = (self.root / "calls").read_text().splitlines()
        return run.returncode, calls, run.stdout + run.stderr

    def test_a_changed_file_goes_to_versions_and_unfinished_files_stay_home(self):
        code, calls, out = self.backup(good=self.good)
        self.assertEqual(code, 0, out)
        sync = next(c for c in calls if c.startswith("sync "))
        self.assertIn(
            f"sync {self.good} crypt:good/current --backup-dir crypt:good/versions/20",
            sync,
        )
        for pattern in ("*.dat", "*.tmp", "*.tmp/**"):
            self.assertIn(f"--exclude {pattern} ", sync)

    def test_a_missing_linked_or_empty_source_never_reaches_its_copy(self):
        link = self.root / "home" / "link"
        link.symlink_to(self.good)
        empty = self.folder("empty")
        (empty / "only-a-folder").mkdir()
        code, calls, out = self.backup(
            gone=self.root / "home/gone", linked=link, empty=empty, good=self.good
        )
        self.assertEqual(code, 1)
        self.assertIn("failed=[missing:gone missing:linked empty:empty]", out)
        self.assertEqual(
            [c.split()[2] for c in calls if c.startswith("sync ")],
            ["crypt:good/current"],
        )
        self.assertFalse([c for c in calls if "crypt:" in c and "crypt:good" not in c])
        self.assertFalse((self.root / "state/last-success").exists())

    def test_only_versions_older_than_35_days_go_and_only_after_a_clean_run(self):
        old, new = (
            (datetime.now(UTC) - timedelta(days=d)).strftime("%Y-%m-%dT%H%M%SZ")
            for d in (36, 34)
        )
        (self.root / "versions").write_text(f"{old}/\n{new}/\nnot-a-run/\n")
        code, calls, _ = self.backup(good=self.good, gone=self.root / "home/gone")
        self.assertEqual((code, [c for c in calls if c.startswith("purge")]), (1, []))
        code, calls, out = self.backup(good=self.good)
        self.assertEqual(code, 0, out)
        self.assertEqual(
            [c.split()[1] for c in calls if c.startswith("purge")],
            [f"crypt:good/versions/{old}"],
        )

    def test_a_drive_that_is_80_percent_full_fails_the_run(self):
        self.drive(79)
        self.assertEqual(self.backup(good=self.good)[0], 0)
        self.drive(80)
        code, _, out = self.backup(good=self.good)
        self.assertEqual(code, 1)
        self.assertIn("failed=[drive:80%-full]", out)

    def test_a_run_of_more_than_16_hours_fails(self):
        for seconds, code in ((960 * 60 + 59, 0), (961 * 60, 1)):
            (self.root / "clock").write_text(f"1000\n{1000 + seconds}\n")
            got, _, out = self.backup(good=self.good)
            self.assertEqual(got, code, out)
        self.assertIn("failed=[slow:961min]", out)


if __name__ == "__main__":
    unittest.main()
