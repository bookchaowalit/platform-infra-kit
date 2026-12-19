"""prod cost: what the jobs cost, per project (a client) and in all: the power the
machine drew while each job ran, and what the paid cloud tools charged.

  prod-ai cost [--days 30] [PROJECT] [--json]     (from the Mac: prod cost)

For every job in ~/art/renders (project/shot/v001 and dated jobs):
  time     how long it ran: the took= lines prod-run writes when a job ends (a
           resumed render adds up its parts); a job from before that has its
           time taken from its files (when _job.env and _job.log were last
           written), marked ~
  power    hours x watts of the whole machine: a job on the GPU queue
           (PROD_GPU_W, default 250 W: RTX 3050 under load plus the PC), one
           that skips it (GPU=0: cloud and CPU tools; PROD_CPU_W, default 120 W)
  cloud    what a paid cloud tool said it spent ("cloud: about $X for this job"
           in its log)
In baht: power at PROD_KWH_THB (default 4.5 baht a kWh, a Thai home tariff
with Ft and VAT) and cloud at PROD_USD_THB (default 36). These are estimates:
the machine's own idle draw, the owner's time and the internet are not in them.
Test runs (prod bench, prod selftest) are not in ~/art/renders, so not here.
"""

import argparse
import datetime as dt
import json
import os
import pathlib
import re
import sys

ROOT = pathlib.Path(os.environ.get("PROD_ROOT", str(pathlib.Path.home() / "art")))
CLOUD = re.compile(r"cloud: about \$([\d.]+) for this job")
DATED = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def number(key, default):
    try:
        return float(os.environ.get(key, "") or default)
    except ValueError:
        sys.exit(f"{key} must be a number")


def rates():
    return {"gpu_w": number("PROD_GPU_W", 250), "cpu_w": number("PROD_CPU_W", 120),
            "kwh_thb": number("PROD_KWH_THB", 4.5), "usd_thb": number("PROD_USD_THB", 36)}  # fmt: skip


def job_folders(renders):
    """Every job folder: one with a _job.env (project/shot/v001, or date/name)."""
    renders = pathlib.Path(renders)
    if not renders.is_dir():
        return []
    found = [p.parent for p in renders.glob("*/*/_job.env")] + [
        p.parent for p in renders.glob("*/*/v*/_job.env")
    ]
    return sorted(set(found))


def read_job(folder, renders):
    """One job's facts: project, when, seconds (and whether they are a guess), GPU, cloud USD."""
    folder, renders = pathlib.Path(folder), pathlib.Path(renders)
    env = folder / "_job.env"
    lines = env.read_text(encoding="utf-8", errors="replace").splitlines()
    took = [int(x[5:]) for x in lines if re.fullmatch(r"took=\d+", x)]
    gpu = "setting=GPU=0" not in lines
    log = folder / "_job.log"
    guess = not took
    if took:
        seconds = sum(took)
    elif log.is_file():
        seconds = max(0, int(log.stat().st_mtime - env.stat().st_mtime))
    else:
        seconds = 0
    cloud = 0.0
    if log.is_file():
        cloud = sum(
            float(x)
            for x in CLOUD.findall(log.read_text(encoding="utf-8", errors="replace"))
        )
    parts = folder.relative_to(renders).parts  # project/shot/v001 or date/name
    given = next(
        (
            x[len("setting=PROJECT=") :]
            for x in lines
            if x.startswith("setting=PROJECT=")
        ),
        "",
    )
    # the project it was run for (a job can be named apart from it), else the folder's
    project = given or (parts[1] if DATED.match(parts[0]) else parts[0])
    when = dt.datetime.fromtimestamp(env.stat().st_mtime)
    return {"job": "/".join(parts), "project": project, "when": when.isoformat(timespec="minutes"),
            "seconds": seconds, "guess": guess, "gpu": gpu, "cloud_usd": round(cloud, 2)}  # fmt: skip


def cost_of(job, r):
    """Baht: the power for its time, and its cloud spend."""
    watts = r["gpu_w"] if job["gpu"] else r["cpu_w"]
    kwh = job["seconds"] / 3600 * watts / 1000
    return {
        "kwh": kwh,
        "power_thb": kwh * r["kwh_thb"],
        "cloud_thb": job["cloud_usd"] * r["usd_thb"],
    }


def summary(jobs, r):
    """Per project: jobs, hours, kWh, power baht, cloud USD and baht, total baht."""
    out = {}
    for j in jobs:
        c = cost_of(j, r)
        row = out.setdefault(j["project"], {"jobs": 0, "hours": 0.0, "guessed": 0, "kwh": 0.0,
                                            "power_thb": 0.0, "cloud_usd": 0.0, "cloud_thb": 0.0})  # fmt: skip
        row["jobs"] += 1
        row["hours"] += j["seconds"] / 3600
        row["guessed"] += j["guess"]
        row["kwh"] += c["kwh"]
        row["power_thb"] += c["power_thb"]
        row["cloud_usd"] += j["cloud_usd"]
        row["cloud_thb"] += c["cloud_thb"]
    for row in out.values():
        row["total_thb"] = row["power_thb"] + row["cloud_thb"]
    return dict(sorted(out.items(), key=lambda kv: -kv[1]["total_thb"]))


def cli(argv):
    ap = argparse.ArgumentParser(prog="prod-ai cost", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)  # fmt: skip
    ap.add_argument("project", nargs="?")
    ap.add_argument("--days", type=int, default=30)
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    r = rates()
    since = dt.datetime.now() - dt.timedelta(days=a.days)
    jobs = []
    for folder in job_folders(ROOT / "renders"):
        try:
            j = read_job(folder, ROOT / "renders")
        except (OSError, ValueError, IndexError):
            continue
        if dt.datetime.fromisoformat(j["when"]) >= since and (
            not a.project or j["project"] == a.project
        ):
            jobs.append(j)
    rows = summary(jobs, r)
    if a.json:
        print(json.dumps({"days": a.days, "rates": r, "projects": rows,
                          "jobs": [{**j, **cost_of(j, r)} for j in jobs]}, ensure_ascii=False, indent=1))  # fmt: skip
        return
    if not jobs:
        print(
            f"no jobs in the last {a.days} days"
            + (f" for {a.project}" if a.project else "")
        )
        return
    print(f"last {a.days} days; power {r['kwh_thb']:g} baht/kWh at {r['gpu_w']:g} W (GPU) or "
          f"{r['cpu_w']:g} W, cloud at {r['usd_thb']:g} baht/USD (estimates)\n")  # fmt: skip
    w = max(12, *(len(n) for n in rows))  # the whole name: a -cut project is its own
    print(
        f"{'project':{w}} {'jobs':>4} {'hours':>7} {'power':>8} {'cloud':>13} {'total':>8}"
    )
    tot = {
        "jobs": 0,
        "hours": 0.0,
        "power_thb": 0.0,
        "cloud_usd": 0.0,
        "cloud_thb": 0.0,
        "total_thb": 0.0,
    }
    for name, row in rows.items():
        mark = "~" if row["guessed"] else " "
        print(f"{name:{w}} {row['jobs']:>4} {row['hours']:>6.1f}{mark} {row['power_thb']:>7.1f}฿ "
              f"${row['cloud_usd']:>5.2f} {row['cloud_thb']:>5.0f}฿ {row['total_thb']:>7.1f}฿")  # fmt: skip
        for k in tot:
            tot[k] += row[k]
    print(f"{'all':{w}} {tot['jobs']:>4} {tot['hours']:>6.1f}  {tot['power_thb']:>7.1f}฿ "
          f"${tot['cloud_usd']:>5.2f} {tot['cloud_thb']:>5.0f}฿ {tot['total_thb']:>7.1f}฿")  # fmt: skip
    if any(row["guessed"] for row in rows.values()):
        print(
            "\n~ some times are taken from the files' times (jobs from before prod-run wrote them)"
        )
