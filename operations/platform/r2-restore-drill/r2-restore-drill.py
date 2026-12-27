#!/usr/bin/env python3
"""Restore drill of the R2 data buckets, from the copy that survives losing the house and Cloudflare.

For every bucket on the mirror list: pick files, download them from the encrypted off-site copy into a
private scratch folder, compare each with the home mirror byte for byte, and open it as what it claims to
be (JSON and text are read whole; Parquet, pictures and PDF by their start and end). The scratch folder is
removed at the end. A bucket that had files in the last run and has none now fails.

Reads only. It never writes to R2, the off-site copy or the mirror, and never starts a service.
Object names can hold personal ids, so the log and the result name buckets and counts, never objects.

Source of truth: platform-infra-kit operations/platform/r2-restore-drill/ (install: README.md).
"""

from __future__ import annotations

import datetime as dt
import hashlib
import json
import os
import random
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

MIRROR = Path(
    os.environ.get("R2_DRILL_MIRROR", "/mnt/backup-vzdump/r2-buckets-mirror/current")
)
BUCKETS = Path(os.environ.get("R2_DRILL_BUCKETS", "/etc/r2-buckets-mirror/buckets"))
CONFIG = os.environ.get("OFFSITE_RCLONE_CONFIG", "/etc/offsite-backup/rclone.conf")
REMOTE = os.environ.get("R2_DRILL_REMOTE", "gdrive-crypt:r2-buckets/current")
LAST_RUN = Path(
    os.environ.get("R2_DRILL_OFFSITE_LAST_RUN", "/var/lib/offsite-backup/last-run")
)
STATE = Path(os.environ.get("R2_DRILL_STATE", "/var/lib/r2-restore-drill"))
SCRATCH = os.environ.get("R2_DRILL_SCRATCH", "/var/tmp")
RCLONE = os.environ.get("RCLONE", "rclone")
SAMPLE = int(
    os.environ.get("R2_DRILL_SAMPLE", "60")
)  # files per bucket; a smaller bucket is restored whole
MAX_FILE_MB = int(os.environ.get("R2_DRILL_MAX_FILE_MB", "50"))
MAX_AGE_DAYS = float(
    os.environ.get("R2_DRILL_MAX_AGE_DAYS", "3")
)  # of the off-site run the drill reads


def log(text: str) -> None:
    print(f"{dt.datetime.now(dt.UTC):%Y-%m-%dT%H:%M:%SZ} {text}", flush=True)


def offsite_run(text: str) -> tuple[float, str]:
    """When the last off-site run began, and why its copy of the buckets cannot be used ("" = usable)."""
    fields = dict(part.split("=", 1) for part in text.split() if "=" in part)
    try:
        began = (
            dt.datetime.strptime(fields["run"], "%Y-%m-%dT%H%M%SZ")
            .replace(tzinfo=dt.UTC)
            .timestamp()
        )
    except (KeyError, ValueError):
        return 0.0, "offsite:no-run"
    failed = text.partition("failed=[")[2].rstrip().rstrip("]").split()
    if any(item.endswith(":r2-buckets") for item in failed):
        return began, "offsite:r2-buckets-failed"
    if time.time() - began > MAX_AGE_DAYS * 86400:
        return began, "offsite:too-old"
    return began, ""


def pick(folder: Path, before: float, rng: random.Random) -> tuple[list[str], int]:
    """Names to restore, and how many were eligible: files that the off-site run had seen (their inode is
    older than its start), the newest third by age and the rest at random."""
    found: list[tuple[float, str]] = []
    for path in folder.rglob("*"):
        if path.is_symlink() or not path.is_file():
            continue
        info, name = path.stat(), str(path.relative_to(folder))
        if (
            info.st_ctime >= before
            or info.st_size > MAX_FILE_MB * 1024 * 1024
            or "\n" in name
            or "\r" in name
            or left_out(name)
        ):
            continue
        found.append((info.st_mtime, name))
    found.sort(reverse=True)
    if len(found) <= SAMPLE:
        return [name for _, name in found], len(found)
    newest = found[: SAMPLE // 3]
    return [
        name
        for _, name in newest + rng.sample(found[len(newest) :], SAMPLE - len(newest))
    ], len(found)


def has_files(folder: Path) -> bool:
    return any(path.is_file() for path in folder.rglob("*"))


def left_out(name: str) -> bool:
    """The off-site copy skips these (offsite-backup.sh: --exclude '*.dat' '*.tmp' '*.tmp/**')."""
    return name.endswith(".dat") or any(
        part.endswith(".tmp") for part in name.split("/")
    )


def digest(path: Path) -> str:
    seen = hashlib.sha256()
    with path.open("rb") as handle:
        while block := handle.read(1 << 20):
            seen.update(block)
    return seen.hexdigest()


def opens(path: Path) -> bool:
    """The file is what its name says. An unknown type passes: the comparison already covered its bytes."""
    data, kind = path.read_bytes(), path.suffix.lower()
    if not data:
        return True  # some objects are only markers; the home copy is just as empty
    try:
        if kind == ".json":
            json.loads(data)
        elif kind == ".jsonl":
            for line in data.splitlines():
                if line.strip():
                    json.loads(line)
        elif kind == ".parquet":
            footer = int.from_bytes(data[-8:-4], "little")
            return data[:4] == data[-4:] == b"PAR1" and 0 < footer <= len(data) - 12
        elif kind == ".pdf":
            return data.startswith(b"%PDF-") and b"%%EOF" in data[-2048:]
        elif kind == ".png":
            return data.startswith(b"\x89PNG\r\n\x1a\n") and b"IEND" in data[-16:]
        elif kind in (".jpg", ".jpeg"):
            return data.startswith(b"\xff\xd8\xff") and b"\xff\xd9" in data[-4096:]
        elif kind in (".txt", ".md", ".csv", ".log"):
            data.decode("utf-8")
    except (ValueError, RecursionError):
        return False
    return True


def drill(bucket: str, before: float, scratch: Path, rng: random.Random) -> dict:
    row: dict = {
        "bucket": bucket,
        "eligible": 0,
        "restored": 0,
        "bytes": 0,
        "problem": "",
    }
    source = MIRROR / bucket
    if not source.is_dir():
        # rclone makes no folder for a bucket that has no objects; the nightly mirror job checks the copy itself.
        return row | {"note": "no mirrored objects"}
    names, row["eligible"] = pick(source, before, rng)
    if not names:
        return row | {"note": "nothing old enough to be in the off-site run"}
    listing, target = scratch / f"{bucket}.list", scratch / bucket
    listing.write_text("\n".join(names) + "\n")
    copied = subprocess.run(
        [
            RCLONE,
            "--config",
            CONFIG,
            "copy",
            f"{REMOTE}/{bucket}",
            str(target),
            "--files-from-raw",
            str(listing),
            "--no-traverse",
            "--transfers",
            "4",
            "--retries",
            "3",
            "--log-level",
            "ERROR",
        ],
        capture_output=True,
        text=True,
        timeout=3600,
        check=False,
    )
    missing = different = unreadable = 0
    for name in names:
        restored = target / name
        if not restored.is_file():
            missing += 1
        elif digest(restored) != digest(source / name):
            different += 1
        elif not opens(restored):
            unreadable += 1
        else:
            row["restored"] += 1
            row["bytes"] += restored.stat().st_size
    problems = [
        f"{count}-{what}"
        for count, what in (
            (missing, "missing"),
            (different, "different"),
            (unreadable, "unreadable"),
        )
        if count
    ]
    if copied.returncode and not problems:
        problems = ["copy-error"]
    row["problem"] = ",".join(problems)
    shutil.rmtree(target, ignore_errors=True)
    return row


def main() -> int:
    os.umask(0o077)
    started = time.monotonic()
    rows: list[dict] = []
    failed: list[str] = []
    try:
        began, why = offsite_run(LAST_RUN.read_text())
        listed = [line.strip() for line in BUCKETS.read_text().splitlines()]
    except OSError as error:
        began, why, listed = 0.0, f"config:{type(error).__name__}", []
    buckets = [line for line in listed if line and not line.startswith("#")]
    try:
        had = set(json.loads((STATE / "last-run.json").read_text())["had_files"])
    except (OSError, ValueError, KeyError, TypeError):
        had = set()  # the first run
    if why:
        failed.append(why)
    elif not buckets:
        failed.append("config:no-buckets")
    else:
        rng = random.SystemRandom()
        with tempfile.TemporaryDirectory(
            prefix="r2-restore-drill-", dir=SCRATCH
        ) as tmp:
            for bucket in buckets:
                try:
                    row = drill(bucket, began, Path(tmp), rng)
                except (OSError, subprocess.SubprocessError) as error:
                    row = {
                        "bucket": bucket,
                        "eligible": 0,
                        "restored": 0,
                        "bytes": 0,
                        "problem": type(error).__name__,
                    }
                if has_files(MIRROR / bucket):
                    had.add(bucket)
                elif bucket in had:
                    row["problem"] = row["problem"] or "gone"
                rows.append(row)
                log(
                    f"{bucket}: {row['restored']} of {row['eligible']} files restored and checked, "
                    f"{row['bytes'] / 1e6:.1f} MB"
                    + (f", FAILED {row['problem']}" if row["problem"] else "")
                    + (f" ({row['note']})" if row.get("note") else "")
                )
                if row["problem"]:
                    failed.append(f"{bucket}:{row['problem']}")
        if not any(row["restored"] for row in rows) and not failed:
            failed.append("nothing-restored")
    result = {
        "ok": not failed,
        "at": f"{dt.datetime.now(dt.UTC):%Y-%m-%dT%H:%M:%SZ}",
        "failed": failed,
        "files": sum(row["restored"] for row in rows),
        "seconds": round(time.monotonic() - started),
        "had_files": sorted(had),
        "buckets": rows,
    }
    STATE.mkdir(parents=True, exist_ok=True, mode=0o700)
    (STATE / "last-run.json").write_text(json.dumps(result, indent=1) + "\n")
    log(
        f"ok={str(not failed).lower()} files={result['files']} seconds={result['seconds']} failed={failed}"
    )
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
