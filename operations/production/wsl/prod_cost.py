"""prod cost: what the jobs cost, per project (a client) and in all: the power the
machine drew while each job ran, and what the paid cloud tools charged.

  prod-ai cost [--days 30] [PROJECT] [--json]     (from the Mac: prod cost)

Where the numbers come from (they stay when a job's folder is cleaned away):
  runs     ~/.local/state/prod/runs.tsv: prod-run writes a line when a run that
           got its turn ends, done, failed or cancelled: the job, the project
           it was run for, how long it ran, and whether it was on the GPU queue
  cloud    ~/.local/state/prod/cloud.tsv: prod_cloud writes a line as it sends
           each paid request, with its price (a cancelled job's requests too)
  older    a job in ~/art/renders from before runs.tsv, that started (it has a
           _job.log): its time from when its files were last written, marked ~
Power is the hours times the whole machine's draw: 250 W for a job on the GPU
queue, 120 W for one that skips it (GPU=0: cloud and CPU tools), at 4.5 baht a
kWh (a Thai home tariff with Ft and VAT); cloud at 36 baht a dollar. Set your
own in ~/.config/prod/cost.json, e.g. {"kwh_thb": 4.2, "gpu_w": 280}, or with
PROD_KWH_THB, PROD_GPU_W, PROD_CPU_W, PROD_USD_THB. These are estimates: idle
power, the owner's time and the internet are not in them. Test runs (prod
bench, prod selftest) do not go through prod-run, so they are not here.
"""

import argparse
import datetime as dt
import json
import os
import pathlib
import re
import sys

ROOT = pathlib.Path(os.environ.get("PROD_ROOT", str(pathlib.Path.home() / "art")))
STATE = pathlib.Path.home() / ".local/state/prod"
CONFIG = pathlib.Path.home() / ".config/prod/cost.json"
DATED = re.compile(r"^\d{4}-\d{2}-\d{2}$")
DEFAULTS = {"gpu_w": 250.0, "cpu_w": 120.0, "kwh_thb": 4.5, "usd_thb": 36.0}
ENV = {
    "gpu_w": "PROD_GPU_W",
    "cpu_w": "PROD_CPU_W",
    "kwh_thb": "PROD_KWH_THB",
    "usd_thb": "PROD_USD_THB",
}


def rates(config=None):
    """The defaults, then ~/.config/prod/cost.json, then the PROD_* variables."""
    out = dict(DEFAULTS)
    path = pathlib.Path(config or CONFIG)
    if path.is_file():
        try:
            mine = json.loads(path.read_text(encoding="utf-8"))
        except ValueError:
            sys.exit(f"{path}: not JSON")
        out.update({k: float(v) for k, v in mine.items() if k in DEFAULTS})
    for key, var in ENV.items():
        if os.environ.get(var):
            try:
                out[key] = float(os.environ[var])
            except ValueError:
                sys.exit(f"{var} must be a number")
    return out


def project_of(job):
    """The project of a job path or name (project/shot/v001, or date/name)."""
    parts = job.split("/")
    return parts[1] if DATED.match(parts[0]) and len(parts) > 1 else parts[0]


def read_runs(path):
    """[{time, job, project, seconds, gpu}] from runs.tsv."""
    rows = []
    path = pathlib.Path(path)
    if not path.is_file():
        return rows
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        f = line.split("\t")
        if len(f) < 5:
            continue
        try:
            rows.append(
                {
                    "time": dt.datetime.fromisoformat(f[0]).replace(tzinfo=None),
                    "job": f[1],
                    "project": f[2] or project_of(f[1]),
                    "seconds": int(f[3]),
                    "gpu": f[4] != "0",
                    "tool": f[6] if len(f) > 6 else "",
                }
            )  # fmt: skip - column 7 (2026-12-20 on): the tool
        except ValueError:
            continue
    return rows


def read_cloud(path):
    """[{time, job, project, usd}] from cloud.tsv (one line per paid request)."""
    rows = []
    path = pathlib.Path(path)
    if not path.is_file():
        return rows
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        f = line.split("\t")
        if len(f) < 4:
            continue
        try:
            rows.append({"time": dt.datetime.fromisoformat(f[0]).replace(tzinfo=None), "job": f[1],
                         "project": (f[6] if len(f) > 6 and f[6] else project_of(f[1]) if f[1] else "(no job)"),
                         "usd": float(f[3])})  # fmt: skip
        except ValueError:
            continue
    return rows


def older_runs(renders, known):
    """Jobs from before runs.tsv that started: their time from their files (a guess)."""
    renders = pathlib.Path(renders)
    if not renders.is_dir():
        return []
    rows = []
    for env in sorted(
        set(renders.glob("*/*/_job.env")) | set(renders.glob("*/*/v*/_job.env"))
    ):
        folder = env.parent
        job = str(folder.relative_to(renders))
        log = folder / "_job.log"
        if job in known or not log.is_file():  # in the ledger, or never started
            continue
        lines = env.read_text(encoding="utf-8", errors="replace").splitlines()
        given = next(
            (
                x[len("setting=PROJECT=") :]
                for x in lines
                if x.startswith("setting=PROJECT=")
            ),
            "",
        )
        rows.append({"time": dt.datetime.fromtimestamp(env.stat().st_mtime), "job": job,
                     "project": given or project_of(job), "gpu": "setting=GPU=0" not in lines,
                     "seconds": max(0, int(log.stat().st_mtime - env.stat().st_mtime)), "guess": True})  # fmt: skip
    return rows


def summary(runs, cloud, r):
    """Per project, costliest first: jobs, hours, kWh, power and cloud baht, total."""
    out = {}

    def row(project):
        return out.setdefault(project, {"jobs": set(), "hours": 0.0, "guessed": False, "kwh": 0.0,
                                        "power_thb": 0.0, "cloud_usd": 0.0, "cloud_thb": 0.0})  # fmt: skip

    for run in runs:
        x = row(run["project"])
        x["jobs"].add(run["job"])
        x["hours"] += run["seconds"] / 3600
        x["guessed"] |= bool(run.get("guess"))
        kwh = run["seconds"] / 3600 * (r["gpu_w"] if run["gpu"] else r["cpu_w"]) / 1000
        x["kwh"] += kwh
        x["power_thb"] += kwh * r["kwh_thb"]
    run_jobs = {run["job"] for run in runs}
    for spend in cloud:
        x = row(spend["project"])
        same = spend["job"] in run_jobs or any(
            j.startswith(spend["job"] + "/") for j in run_jobs
        )
        if (
            spend["job"] and not same
        ):  # a cloud job's name has no version: shop/i2v is shop/i2v/v001
            x["jobs"].add(spend["job"])
        x["cloud_usd"] += spend["usd"]
        x["cloud_thb"] += spend["usd"] * r["usd_thb"]
    for x in out.values():
        x["jobs"] = len(x["jobs"])
        x["total_thb"] = x["power_thb"] + x["cloud_thb"]
    return dict(sorted(out.items(), key=lambda kv: -kv[1]["total_thb"]))


def gather(days, project=None, root=None, state=None):
    """The runs and cloud spend of the last `days` days (one project, or all)."""
    since = dt.datetime.now() - dt.timedelta(days=days)
    state = pathlib.Path(state or STATE)
    runs = read_runs(state / "runs.tsv")
    runs += older_runs(pathlib.Path(root or ROOT) / "renders", {x["job"] for x in runs})
    cloud = read_cloud(state / "cloud.tsv")
    keep = lambda x: x["time"] >= since and (not project or x["project"] == project)  # noqa: E731
    return [x for x in runs if keep(x)], [x for x in cloud if keep(x)]


def cli(argv):
    ap = argparse.ArgumentParser(prog="prod-ai cost", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)  # fmt: skip
    ap.add_argument("project", nargs="?")
    ap.add_argument("--days", type=int, default=30)
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    r = rates()
    runs, cloud = gather(a.days, a.project)
    rows = summary(runs, cloud, r)
    if a.json:
        print(
            json.dumps(
                {"days": a.days, "rates": r, "projects": rows},
                ensure_ascii=False,
                indent=1,
            )
        )
        return
    if not rows:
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
            "\n~ some times are taken from the job's files (jobs from before prod-run kept runs.tsv)"
        )
