"""The queue of prod-run: made-up jobs in a home of their own, a clock the tests set (standard library).

python3 operations/production/wsl/prod_queue_test.py
"""

import os
import pathlib
import shutil
import subprocess
import tempfile
import time
import unittest

RUN = pathlib.Path(__file__).with_name("prod-run")
STUBS = {
    "date": '#!/bin/bash\nif [ "$*" = +%H:%M ]; then cat "$HOME/clock"; else exec /usr/bin/date "$@"; fi\n',
    "sleep": "#!/bin/bash\nexec /usr/bin/sleep ${LOOK:-0.1}\n",
    "prod-notify": '#!/bin/bash\necho "quiet=${PROD_NOTIFY_QUIET:-0} $*" >> "$HOME/alerts"\n',
    "prod-nometa": "#!/bin/bash\n",
    "art-upload": "#!/bin/bash\n",
}
# Says when it starts and ends, and goes on until its own file "go-<job>" is there.
JOB = """echo "start $PROD_JOB" >> "$HOME/order"
until [ -e "$HOME/go-$PROD_JOB" ]; do /usr/bin/sleep 0.05; done
echo made up > "$1/result.txt"
echo "end $PROD_JOB" >> "$HOME/order"
"""


class QueueTest(unittest.TestCase):
    def setUp(self) -> None:
        self.home = pathlib.Path(tempfile.mkdtemp(prefix="prod-queue-"))
        self.addCleanup(shutil.rmtree, self.home, True)
        (self.home / ".local/bin").mkdir(parents=True)
        for name, text in STUBS.items():
            (self.home / ".local/bin" / name).write_text(text)
            (self.home / ".local/bin" / name).chmod(0o755)
        (self.home / "job.sh").write_text(JOB)
        self.clock("12:00")
        self.started: list[subprocess.Popen] = []
        self.addCleanup(self.stop)

    def stop(self) -> None:
        for path in ("running", "old", "new", "urgent", "night", "late"):
            (self.home / f"go-{path}").touch()
        for run in self.started:
            if run.poll() is None:
                run.terminate()
            run.wait(timeout=20)

    def clock(self, now: str) -> None:
        (self.home / "clock").write_text(now + "\n")

    def call(self, *args: str) -> subprocess.Popen:
        return subprocess.Popen(
            ["bash", str(RUN), *args],
            env={"HOME": str(self.home), "PATH": os.environ["PATH"]},
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )

    def finish(self, name: str, *args: str) -> int:
        run = self.call(str(self.home / "job.sh"), name, "SCORE=0", *args)
        self.started.append(run)
        return run.wait(timeout=30)

    def job(self, name: str, *args: str, state: str) -> subprocess.Popen:
        run = self.call(str(self.home / "job.sh"), name, "SCORE=0", *args)
        self.started.append(run)
        self.until(name, state)
        return run

    def until(self, name: str, state: str) -> None:
        end = time.monotonic() + 20
        while f"state={state}\n" not in self.read(f".cache/prod/state/{name}"):
            if time.monotonic() > end:
                self.fail(f"{name} is not {state}: {self.order()}")
            time.sleep(0.05)

    def go(self, *names: str) -> None:
        for name in names:
            (self.home / f"go-{name}").touch()

    def read(self, name: str) -> str:
        try:
            return (self.home / name).read_text()
        except FileNotFoundError:
            return ""

    def order(self) -> list[str]:
        return self.read("order").splitlines()

    def test_one_job_at_a_time_first_ones_first_then_the_oldest(self) -> None:
        self.job("running", state="running")
        # The later in line, the more often it looks: only the queue holds it back.
        self.job("old", "LOOK=0.5", state="waiting")
        time.sleep(1.1)  # the queue counts in seconds
        self.job("new", "LOOK=0.02", state="waiting")
        self.job("urgent", "--first", "LOOK=1", state="waiting")
        self.assertEqual(self.order(), ["start running"])  # it is not stopped for one
        self.go("running", "old", "new", "urgent")
        self.assertEqual([r.wait(timeout=30) for r in self.started], [0, 0, 0, 0])
        names = ("running", "urgent", "old", "new")
        self.assertEqual(
            self.order(),
            [f"{what} {name}" for name in names for what in ("start", "end")],
        )

    def test_a_night_job_starts_in_the_night_and_its_alert_is_quiet(self) -> None:
        self.go("night", "day")
        night = self.job("night", "--night", state="scheduled")
        self.assertEqual(self.finish("day"), 0)
        self.clock("00:59")
        time.sleep(0.6)
        self.assertEqual(self.order(), ["start day", "end day"])
        self.clock("01:00")
        self.assertEqual(night.wait(timeout=30), 0)
        self.assertEqual(self.order()[-1], "end night")
        self.assertEqual(
            [line.split(" (")[0] for line in self.read("alerts").splitlines()],
            ["quiet=0 done: day", "quiet=1 done: night"],
        )

    def test_a_night_that_is_over_waits_for_the_next_one(self) -> None:
        self.clock("07:00")
        self.go("late")
        self.job("late", "--night", state="scheduled")
        time.sleep(0.6)
        self.assertEqual(self.order(), [])

    def test_the_owners_own_night_may_pass_midnight(self) -> None:
        (self.home / ".config/prod").mkdir(parents=True)
        (self.home / ".config/prod/queue.env").write_text("NIGHT=22:00-05:00\n")
        self.clock("23:30")
        self.go("mine")
        self.assertEqual(self.finish("mine", "--night"), 0)

    def test_bump_takes_a_night_job_to_the_front_by_day(self) -> None:
        self.job("running", state="running")
        self.job("old", state="waiting")
        self.job("night", "--night", state="scheduled")
        self.assertEqual(self.call("--bump", "night").wait(timeout=10), 0)
        self.until("night", "waiting")
        self.go("running", "old", "night")
        self.assertEqual([r.wait(timeout=30) for r in self.started], [0, 0, 0])
        self.assertEqual(
            [x for x in self.order() if x.startswith("start")],
            ["start running", "start night", "start old"],
        )
        self.assertEqual(self.call("--bump", "night").wait(timeout=10), 2)

    def test_a_cloud_job_does_not_wait_for_the_gpu(self) -> None:
        self.job("running", state="running")
        self.go("cloud")
        self.assertEqual(self.finish("cloud", "GPU=0"), 0)
        self.assertEqual(self.order(), ["start running", "start cloud", "end cloud"])


if __name__ == "__main__":
    unittest.main()
