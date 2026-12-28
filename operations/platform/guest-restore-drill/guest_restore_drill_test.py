"""What the restore drill reports when its throwaway guest will not go away (stubbed pct, qm, pvesh and curl).

python3 operations/platform/guest-restore-drill/guest_restore_drill_test.py
"""

import json
import os
import pathlib
import subprocess
import tempfile
import unittest

SCRIPT = pathlib.Path(__file__).with_name("guest-restore-drill.sh")
# A guest is a file in $GUESTS holding its name. The restore makes it and then fails, as a full disk would.
STUBS = {
    "qm": """case "$1" in
  config) [ -f "$GUESTS/$2" ] && echo "name: $(cat "$GUESTS/$2")" ;;
  destroy) echo "destroy $2" >>"$GUESTS/../calls"; [ -z "$STUCK" ] && rm "$GUESTS/$2" ;;
esac""",
    "pct": "exit 2",
    "qmrestore": 'echo drill-101 >"$GUESTS/$2"; echo "no space left" >&2; exit 1',
    "pvesh": """printf '[{"volid":"backup:vzdump-qemu-101.vma.zst","ctime":%s,"subtype":"qemu"}]' "$(date +%s)" """,
    "curl": """while [ $# -gt 0 ]; do [ "$1" = --data ] && printf %s "$2" >"$GUESTS/../heartbeat"; shift; done""",
}
# Stands in for a drill whose every check passed: only the cleanup after it is real.
PASSED = """drill_one() { cur_id=$((DRILL_ID_BASE + $1)); cur_kind=qemu; echo "drill-$1" >"$GUESTS/$cur_id"; }
readonly -f drill_one
"""


class CleanupTest(unittest.TestCase):
    def drill(self, *, stuck, env="", name=None, guests=("101",)):
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            for folder in ("bin", "guests", "state"):
                (root / folder).mkdir()
            for tool, body in STUBS.items():
                (root / "bin" / tool).write_text(f"#!/bin/bash\n{body}\n")
                (root / "bin" / tool).chmod(0o755)
            (root / "env").write_text(
                f"HEARTBEAT_JOB=test\nHEARTBEAT_TOKEN=made-up\nHEARTBEAT_URL=http://127.0.0.1:9/\n{env}"
            )
            (root / "list").write_text(
                "".join(f"{g} backup some-host\n" for g in guests)
            )
            if name:
                (root / "guests" / "990101").write_text(name)
            ran = subprocess.run(
                ["bash", str(SCRIPT)],
                env={
                    "PATH": f"{root / 'bin'}:{os.environ['PATH']}",
                    "GUESTS": str(root / "guests"),
                    "STUCK": "1" if stuck else "",
                    "GUEST_DRILL_ENV": str(root / "env"),
                    "GUEST_DRILL_LIST": str(root / "list"),
                    "GUEST_DRILL_STATE": str(root / "state"),
                    "GUEST_DRILL_LOCK": str(root / "lock"),
                },
                capture_output=True,
                text=True,
                timeout=30,
                check=False,
            )
            sent = json.loads((root / "heartbeat").read_text())
            self.assertEqual(
                sent, json.loads((root / "state" / "last-run.json").read_text())
            )
            self.assertEqual(sent["ok"], ran.returncode == 0, ran.stdout + ran.stderr)
            calls = root / "calls"
            return (
                sent,
                sorted(p.name for p in (root / "guests").iterdir()),
                calls.read_text() if calls.exists() else "",
            )

    def test_a_guest_that_stays_after_a_good_drill_is_not_ok(self):
        sent, left, _ = self.drill(stuck=True, env=PASSED)
        self.assertEqual(
            (sent["ok"], sent["failed"], left), (False, ["leftover:990101"], ["990101"])
        )

    def test_a_good_drill_that_cleans_up_is_ok(self):
        sent, left, calls = self.drill(stuck=False, env=PASSED)
        self.assertEqual(
            (sent["ok"], sent["failed"], left, calls),
            (True, [], [], "destroy 990101\n"),
        )

    def test_a_failed_restore_that_leaves_its_guest_reports_both(self):
        # The guest it left carries our name, so only the delete itself fails.
        sent, left, _ = self.drill(stuck=True)
        self.assertEqual(
            (sent["failed"], left), (["guest:101", "leftover:990101"], ["990101"])
        )
        sent, left, _ = self.drill(stuck=False)
        self.assertEqual((sent["failed"], left), (["guest:101"], []))

    def test_a_guest_left_by_an_earlier_run_is_reported_again(self):
        sent, left, _ = self.drill(stuck=True, name="drill-101")
        self.assertEqual(
            (sorted(sent["failed"]), left),
            (["guest:101", "leftover:990101"], ["990101"]),
        )

    def test_a_restored_guest_that_proxmox_no_longer_shows_is_not_ok(self):
        sent, _, _ = self.drill(
            stuck=False,
            env=PASSED.replace('echo "drill-$1" >"$GUESTS/$cur_id"', "cur_made=1"),
        )
        self.assertEqual((sent["ok"], sent["failed"]), (False, ["leftover:990101"]))

    def test_a_drill_that_is_stopped_reports_a_guest_that_stays(self):
        stopped = PASSED.replace(
            '>"$GUESTS/$cur_id"; }', '>"$GUESTS/$cur_id"; kill -TERM $$; }'
        )
        sent, left, _ = self.drill(stuck=True, env=stopped)
        self.assertEqual(
            (sent["ok"], sent["failed"], left), (False, ["leftover:990101"], ["990101"])
        )

    def test_a_drill_stopped_later_still_reports_the_guest_that_stayed(self):
        stopped = PASSED.replace(
            "cur_id=$((", '[ "$1" = 101 ] || kill -TERM $$; cur_id=$((', 1
        )
        sent, left, _ = self.drill(stuck=True, env=stopped, guests=("101", "102"))
        self.assertIn("leftover:990101", sent["failed"])
        self.assertIn("990101", left)

    def test_a_guest_with_another_name_is_never_deleted(self):
        sent, left, calls = self.drill(stuck=False, name="someone-elses-vm")
        self.assertEqual(
            (sent["ok"], sent["failed"], left, calls),
            (False, ["guest:101"], ["990101"], ""),
        )


if __name__ == "__main__":
    unittest.main()
