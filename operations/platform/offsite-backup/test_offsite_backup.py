"""Prune rules of offsite-backup.sh, run against a local folder as the remote. Needs rclone.

python3 operations/platform/offsite-backup/test_offsite_backup.py
"""

import shutil
import subprocess
import tempfile
import unittest
from datetime import datetime, timedelta, UTC
from pathlib import Path

SCRIPT = Path(__file__).with_name("offsite-backup.sh")
RCLONE = shutil.which("rclone")


def run_id(days: float) -> str:
    moment = datetime.now(UTC) - timedelta(days=days)
    return moment.strftime("%Y-%m-%dT%H%M%SZ")


@unittest.skipUnless(RCLONE, "rclone is not installed")
class ShortKeep(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.dir)
        self.remote = self.dir / "remote"
        self.put(self.dir / "files/timemachine/band")
        self.put(self.dir / "files/shared/doc")
        self.put(self.dir / "other/timemachine/x")
        self.old, self.new, self.ancient = run_id(4), run_id(2), run_id(40)
        for name in ("ct110-files", "other"):
            for run in (self.old, self.new, self.ancient):
                for folder in ("timemachine", "shared"):
                    self.put(self.remote / name / "versions" / run / folder / "f")
        (self.dir / "conf").write_text("")
        self.sources = f"ct110-files {self.dir}/files\nother {self.dir}/other\n"

    def put(self, path):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("data")

    def backup(self, rule, path=""):
        (self.dir / "sources").write_text(self.sources)
        settings = {
            "PATH": f"{path}{Path(RCLONE).parent}:/usr/local/bin:/usr/bin:/bin",
            "OFFSITE_RCLONE_CONFIG": f"{self.dir}/conf",
            "OFFSITE_SOURCES_FILE": f"{self.dir}/sources",
            "OFFSITE_REMOTE": f"{self.remote}/",
            "OFFSITE_STATE_DIR": f"{self.dir}/state",
            "OFFSITE_LOCK": f"{self.dir}/lock",
            "OFFSITE_QUOTA_REMOTE": f"{self.dir}/none",
            "FULL_CHECK": "0",
            "OFFSITE_SHORT_KEEP": rule,
        }
        return subprocess.run(
            ["bash", str(SCRIPT)],
            env=settings,
            capture_output=True,
            text=True,
            check=False,
        )

    def has(self, name, run, folder):
        return (self.remote / name / "versions" / run / folder / "f").exists()

    def test_only_the_named_folder_is_pruned_early(self):
        result = self.backup("ct110-files/timemachine:3")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertFalse(self.has("ct110-files", self.old, "timemachine"))
        self.assertTrue(self.has("ct110-files", self.new, "timemachine"))
        self.assertTrue(self.has("ct110-files", self.old, "shared"))
        self.assertTrue(self.has("other", self.old, "timemachine"))
        self.assertFalse(self.has("ct110-files", self.ancient, "shared"))
        self.assertTrue((self.remote / "ct110-files/current/timemachine/band").exists())
        again = self.backup("ct110-files/timemachine:3")
        self.assertEqual(again.returncode, 0, again.stdout + again.stderr)

    def test_refused_folder_delete_falls_back_to_files(self):
        fake = self.dir / "bin/rclone"
        fake.parent.mkdir()
        fake.write_text(
            '#!/bin/sh\ncase " $* " in *" purge "*) exit 1;; esac\n'
            f'exec {RCLONE} "$@"\n'
        )
        fake.chmod(0o755)
        self.ancient_removed_by_hand()
        result = self.backup("ct110-files/timemachine:3", path=f"{fake.parent}:")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertFalse(self.has("ct110-files", self.old, "timemachine"))
        self.assertTrue(self.has("ct110-files", self.old, "shared"))
        self.assertTrue(self.has("ct110-files", self.new, "timemachine"))

    def ancient_removed_by_hand(self):
        for name in ("ct110-files", "other"):
            shutil.rmtree(self.remote / name / "versions" / self.ancient)

    def test_no_rule_keeps_35_days(self):
        self.assertEqual(self.backup("").returncode, 0)
        self.assertTrue(self.has("ct110-files", self.old, "timemachine"))

    def test_bad_rule_fails_and_removes_nothing_early(self):
        for rule in (
            "ct110-files/timemachine:0",
            "ct110-files/../x:3",
            "ct110-files/timemachine:3 bad*",
            "ct110-files/timemachine:3\nbad",
            "ct110-files:3",
        ):
            result = self.backup(rule)
            self.assertEqual(result.returncode, 1)
            self.assertIn("bad-short-keep", result.stdout)
        self.assertTrue(self.has("ct110-files", self.old, "timemachine"))

    def test_failed_listing_fails_the_run_and_removes_nothing(self):
        fake = self.dir / "bin/rclone"
        fake.parent.mkdir()
        fake.write_text(
            '#!/bin/sh\nif [ "$3" = lsf ]; then '
            f'{RCLONE} "$@"; exit 1; fi\nexec {RCLONE} "$@"\n'
        )
        fake.chmod(0o755)
        result = self.backup("ct110-files/timemachine:3", path=f"{fake.parent}:")
        self.assertEqual(result.returncode, 1)
        self.assertIn("list:ct110-files", result.stdout)
        self.assertTrue(self.has("ct110-files", self.old, "timemachine"))
        self.assertTrue(self.has("ct110-files", self.ancient, "shared"))

    def test_failed_delete_leaves_the_35_day_pass_out(self):
        fake = self.dir / "bin/rclone"
        fake.parent.mkdir()
        fake.write_text(
            '#!/bin/sh\ncase "$3 $*" in "purge "*timemachine*|"delete "*) exit 1;; esac\n'
            f'exec {RCLONE} "$@"\n'
        )
        fake.chmod(0o755)
        result = self.backup("ct110-files/timemachine:3", path=f"{fake.parent}:")
        self.assertEqual(result.returncode, 1)
        self.assertIn("prune:ct110-files", result.stdout)
        self.assertTrue(self.has("ct110-files", self.ancient, "timemachine"))

    def test_source_without_versions_is_fine(self):
        shutil.rmtree(self.remote)
        result = self.backup("ct110-files/timemachine:3")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_failed_source_prunes_nothing(self):
        self.sources += f"gone {self.dir}/gone\n"
        self.assertEqual(self.backup("ct110-files/timemachine:3").returncode, 1)
        self.assertTrue(self.has("ct110-files", self.old, "timemachine"))


if __name__ == "__main__":
    unittest.main()
