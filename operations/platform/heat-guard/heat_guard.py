#!/usr/bin/env python3
"""Pause the CI runners when the laptop's firmware gives its heat warning.

See README.md. Standard library only; needs the docker group and journal access.
"""

import json
import os
import queue
import signal
import subprocess
import sys
import threading
import time
from pathlib import Path

CONTAINER = os.environ.get("HEAT_GUARD_CONTAINER", "ci-runner-local")
DOCKER = os.environ.get("HEAT_GUARD_DOCKER", "docker")
STATE = Path(
    os.environ.get("HEAT_GUARD_STATE", str(Path.home() / ".local/state/heat-guard"))
)
WARNING = "Unknown key code 0x6d"
HOLD = 240  # the resets came 102-180 s after the warning
COOL_C = 60
MAX_PAUSE = 480  # GitHub gives a silent runner's job up after about 10 minutes
LOG_MAX = 2_000_000


def temps():
    out = {}
    for h in Path("/sys/class/hwmon").glob("hwmon*"):
        try:
            name = (h / "name").read_text().strip()
            if name in ("k10temp", "acpitz", "nvme"):
                out[name] = int((h / "temp1_input").read_text()) // 1000
        except (OSError, ValueError):
            pass
    return out


def log(event, **extra):
    row = {
        "at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "event": event,
        "load": round(os.getloadavg()[0], 1),
        **temps(),
        **extra,
    }
    f = STATE / "log.jsonl"
    if f.exists() and f.stat().st_size > LOG_MAX:
        f.replace(STATE / "log.1.jsonl")
    with f.open("a") as fh:
        fh.write(json.dumps(row) + "\n")
        fh.flush()
        os.fsync(fh.fileno())  # a reset must not take the last lines with it
    if event != "sample":
        print(json.dumps(row), flush=True)


def docker(verb):
    try:
        r = subprocess.run(
            [DOCKER, verb, CONTAINER],
            capture_output=True,
            text=True,
            timeout=30,
            check=False,
        )
        return r.returncode == 0, r.stderr.strip()
    except (OSError, subprocess.TimeoutExpired) as e:
        return False, str(e)


def release():
    """Unpause, only when this guard was the one that paused."""
    mark = STATE / "paused"
    if mark.exists():
        ok, err = docker("unpause")
        if ok or "not paused" in err or "No such container" in err:
            mark.unlink()
            log("released", ok=ok)
        else:
            log("release-failed", error=err)


def should_release(now, paused_at, last_warning, temp):
    if now - paused_at >= MAX_PAUSE:
        return True
    return now - last_warning >= HOLD and temp <= COOL_C


def watch(q):
    while True:
        p = subprocess.Popen(
            ["journalctl", "-kf", "-n0", "-o", "cat"], stdout=subprocess.PIPE, text=True
        )
        for line in p.stdout:
            if WARNING in line:
                q.put(time.monotonic())
        p.wait()
        time.sleep(5)


def main():
    STATE.mkdir(parents=True, exist_ok=True)
    release()  # left over from a stop of the guard or the machine
    if "--release" in sys.argv:
        return
    if "--test" in sys.argv:  # a real pause of three seconds
        (STATE / "paused").touch()
        ok, err = docker("pause")
        log("test-pause", ok=ok, error=err)
        time.sleep(3)
        release()
        return
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
    q = queue.Queue()
    threading.Thread(target=watch, args=(q,), daemon=True).start()
    log("start")
    paused_at = last_warning = None
    last_sample = 0.0
    while True:
        try:
            last_warning = q.get(timeout=2)
            err = ""
            if paused_at is None:
                (STATE / "paused").touch()
                ok, err = docker("pause")
                if ok:
                    paused_at = time.monotonic()
                else:
                    (STATE / "paused").unlink(missing_ok=True)
            log("warning", paused=paused_at is not None, error=err)
        except queue.Empty:
            pass
        now = time.monotonic()
        # The disk stays near 60 C, so only the processor decides.
        temp = temps().get("k10temp", 0)
        if paused_at is not None and should_release(now, paused_at, last_warning, temp):
            release()
            if not (STATE / "paused").exists():
                paused_at = None
        if now - last_sample >= 10:
            log("sample")
            last_sample = now


if __name__ == "__main__":
    main()
