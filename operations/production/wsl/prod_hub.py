"""prod's central records: projects, an audit log and the AI models on this machine.

  prod-ai project add <name> [--client C] [--due YYYY-MM-DD] [--price BAHT] [--note TEXT]
  prod-ai project set <name> status=review [due=..] [price=..] [client=..] [note=..]
  prod-ai project list [--all] [--json]          open projects, the nearest due first
  prod-ai project show <name> [--json]           status, due, jobs, cost, shares, approvals, posts
  prod-ai audit [--days 30] [--kind K] [--json]  what was shared, approved, posted, deleted, changed
  prod-ai models [--unused DAYS] [--json]        the models the tools use (licences) and what is on disk

Projects live in ~/.local/state/prod/projects.json; the audit log in audit.jsonl beside it
(prod-share, prod-post, prod-storage clean, prod-comments and prod project write to it).
A project's status is one of: brief, production, review, delivered, paid, cancelled.
"""

import argparse
import contextlib
import datetime as dt
import fcntl
import json
import os
import pathlib
import re
import sys
import tempfile
import time

STATE = pathlib.Path(
    os.environ.get("PROD_STATE", str(pathlib.Path.home() / ".local/state/prod"))
)
ROOT = pathlib.Path(os.environ.get("PROD_ROOT", str(pathlib.Path.home() / "art")))
MODELS_DIR = pathlib.Path(
    os.environ.get("PROD_MODELS", str(pathlib.Path.home() / ".cache/prod/models"))
)
STATUSES = ("brief", "production", "review", "delivered", "paid", "cancelled")
OPEN = ("brief", "production", "review", "delivered")
NAME = re.compile(r"^[A-Za-z0-9._-]{1,60}$")


def fail(msg):
    sys.exit(msg)


# ---------- audit ----------


def audit(event, **fields):
    """Appends one line to the audit log (never fails the caller)."""
    try:
        STATE.mkdir(parents=True, exist_ok=True)
        row = {
            "at": dt.datetime.now().astimezone().isoformat(timespec="seconds"),
            "event": event,
            **fields,
        }
        with open(STATE / "audit.jsonl", "a", encoding="utf-8") as f:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
    except OSError:
        pass


def read_audit(days=None, kind=None, path=None):
    path = pathlib.Path(path or STATE / "audit.jsonl")
    if not path.is_file():
        return []
    since = dt.datetime.now().astimezone() - dt.timedelta(days=days) if days else None
    rows = []
    for line in path.read_text(encoding="utf-8").splitlines():
        try:
            row = json.loads(line)
            at = dt.datetime.fromisoformat(row["at"])
        except (ValueError, KeyError):
            continue
        if since and at < since:
            continue
        if kind and row.get("event") != kind:
            continue
        rows.append(row)
    return rows


def audit_line(row):
    rest = ", ".join(
        f"{k} {v}"
        for k, v in row.items()
        if k not in ("at", "event") and v not in ("", None)
    )
    return f"{row['at'][:16].replace('T', ' ')}  {row['event']:<10} {rest}"


def audit_cli(argv):
    ap = argparse.ArgumentParser(
        prog="prod-ai audit",
        description="what was shared, approved, posted, deleted or changed",
    )
    ap.add_argument("--days", type=int, default=30)
    ap.add_argument("--kind", default="")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    rows = read_audit(a.days, a.kind or None)
    if a.json:
        print(json.dumps(rows, ensure_ascii=False, indent=1))
        return
    if not rows:
        print(
            f"nothing in the last {a.days} days"
            + (f" of kind {a.kind}" if a.kind else "")
        )
        return
    for r in rows:
        print(audit_line(r))
    kinds = {}
    for r in rows:
        kinds[r["event"]] = kinds.get(r["event"], 0) + 1
    print("\n" + ", ".join(f"{k} {n}" for k, n in sorted(kinds.items())))


# ---------- projects ----------


def load_projects(path=None):
    path = pathlib.Path(path or STATE / "projects.json")
    if not path.is_file():
        return {}
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        fail(f"{path} is not valid JSON; fix it by hand (nothing was changed)")


def save_projects(data, path=None):
    path = pathlib.Path(path or STATE / "projects.json")
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".projects.")
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
    os.replace(tmp, path)  # a whole file or the old one, never half


@contextlib.contextmanager
def locked():
    """One change to projects.json at a time (two shells or the Mac and WSL at once)."""
    STATE.mkdir(parents=True, exist_ok=True)
    with open(STATE / "projects.lock", "w") as f:
        fcntl.flock(f, fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(f, fcntl.LOCK_UN)


def norm(name):
    """A project's name as prod names its jobs: Acme_Studio is acme-studio."""
    return name.strip().lower().replace("_", "-")


def check_value(key, value):
    if key == "status" and value not in STATUSES:
        fail(f"status must be one of {', '.join(STATUSES)}")
    if key == "due":
        try:
            dt.date.fromisoformat(value)
        except ValueError:
            fail("due: a date like 2027-01-31")
    if key == "price":
        try:
            if float(value) < 0:
                raise ValueError
        except ValueError:
            fail("price: a number of baht")
        return float(value)
    if key not in ("status", "due", "price", "client", "note"):
        fail("set: status=, due=, price=, client= or note=")
    return value


def days_left(p, today=None):
    if not p.get("due"):
        return None
    return (dt.date.fromisoformat(p["due"]) - (today or dt.date.today())).days


def project_jobs(name, root=None):
    """The job folders of a project in ~/art/renders: date/<name>... and <name>/... ones."""
    renders = pathlib.Path(root or ROOT) / "renders"
    found = []
    if not renders.is_dir():
        return found
    for top in renders.iterdir():
        if not top.is_dir():
            continue
        if re.fullmatch(r"\d{4}-\d{2}-\d{2}", top.name):
            cand = top / name
            if cand.is_dir():
                found.append(cand)
        elif top.name == name:
            found += [p for p in top.iterdir() if p.is_dir()] or [top]
    return sorted(found, key=lambda p: p.stat().st_mtime, reverse=True)


def project_show(name, data, root=None):
    import prod_cost

    p = data[name]
    runs, cloud = prod_cost.gather(
        3650
    )  # every project: the ledgers keep the name as it was pushed
    runs = [x for x in runs if norm(x["project"]) == name]
    cloud = [x for x in cloud if norm(x["project"]) == name]
    for x in runs + cloud:
        x["project"] = name  # Acme_Studio and acme-studio are one project
    cost = prod_cost.summary(runs, cloud, prod_cost.rates()).get(name, {})
    jobs = project_jobs(name, root)
    events = [r for r in read_audit() if norm(str(r.get("project", ""))) == name or norm(str(r.get("job", "")).split("/")[0]) == name
              or (r.get("job") and re.fullmatch(rf"\d{{4}}-\d{{2}}-\d{{2}}/{re.escape(name)}(/.*)?", str(r["job"])))]  # fmt: skip
    return {
        "name": name, **p, "days_left": days_left(p),
        "jobs": [str(j.relative_to(pathlib.Path(root or ROOT) / "renders")) for j in jobs[:20]],
        "cost_thb": round(cost.get("total_thb", 0.0), 2), "hours": round(cost.get("hours", 0.0), 2),
        "profit_thb": round(p["price"] - cost.get("total_thb", 0.0), 2) if p.get("price") is not None else None,
        "shares": [e for e in events if e["event"] == "share"][-5:],
        "approvals": [e for e in events if e["event"] in ("approve", "changes")][-5:],
        "posts": [e for e in events if e["event"] == "post"][-5:],
    }  # fmt: skip


def project_change(cmd, rest):
    data = load_projects()
    if cmd == "add":
        ap = argparse.ArgumentParser(prog="prod-ai project add")
        ap.add_argument("name")
        ap.add_argument("--client", default="")
        ap.add_argument("--due", default="")
        ap.add_argument("--price", default="")
        ap.add_argument("--note", default="")
        a = ap.parse_args(rest)
        a.name = norm(a.name)
        if not NAME.fullmatch(a.name):
            fail(
                "a project name: letters, digits, . _ - (the same name as its jobs: prod run <name>/...)"
            )
        if a.name in data:
            fail(f"project {a.name} is already there (prod project set {a.name} ...)")
        p = {"client": a.client, "status": "brief", "note": a.note, "created": dt.date.today().isoformat(),
             "history": [[dt.datetime.now().astimezone().isoformat(timespec="seconds"), "brief"]]}  # fmt: skip
        if a.due:
            p["due"] = check_value("due", a.due)
        if a.price:
            p["price"] = check_value("price", a.price)
        data[a.name] = p
        save_projects(data)
        audit("project", project=a.name, change="added", client=a.client)
        print(f"project {a.name} added (status brief)")
    elif cmd == "set":
        if len(rest) < 2 or rest[0] not in data:
            fail(
                f"usage: prod project set <name> status=review ...; projects: {', '.join(sorted(data)) or 'none yet'}"
            )
        name, p, changes = rest[0], data[rest[0]], []
        for kv in rest[1:]:
            if "=" not in kv:
                fail(f"set takes key=value: {kv}")
            k, v = kv.split("=", 1)
            p[k] = check_value(k, v)
            changes.append(f"{k}={v}")
            if k == "status":
                p.setdefault("history", []).append(
                    [dt.datetime.now().astimezone().isoformat(timespec="seconds"), v]
                )
        save_projects(data)
        audit("project", project=name, change=" ".join(changes))
        print(f"{name}: {' '.join(changes)}")


def project_cli(argv):
    if not argv or argv[0] not in ("add", "set", "list", "show"):
        fail("usage: prod project add|set|list|show (see prod-ai project --help)")
    cmd, rest = argv[0], argv[1:]
    if cmd in ("set", "show") and rest:
        rest = [norm(rest[0]), *rest[1:]]
    if cmd in ("add", "set"):
        with locked():  # read, change and write as one step
            project_change(cmd, rest)
        return
    data = load_projects()
    if cmd == "list":
        show_all = "--all" in rest
        rows = []
        for name, p in data.items():
            if not show_all and p.get("status") not in OPEN:
                continue
            rows.append((days_left(p) if days_left(p) is not None else 99999, name, p))
        rows.sort()
        if "--json" in rest:
            print(
                json.dumps(
                    {n: {**p, "days_left": days_left(p)} for _d, n, p in rows},
                    ensure_ascii=False,
                    indent=1,
                )
            )
            return
        if not rows:
            print("no open projects (prod project add <name> --client ... --due ...)")
            return
        for left, name, p in rows:
            due = (
                ""
                if left == 99999
                else (f"due in {left} d" if left >= 0 else f"LATE {-left} d")
            )
            price = f"{p['price']:,.0f} ฿" if p.get("price") is not None else ""
            print(
                f"{name:<20} {p.get('status', ''):<11} {due:<14} {p.get('client', ''):<20} {price}"
            )
    elif cmd == "show":
        if not rest or rest[0] not in data:
            fail(
                f"usage: prod project show <name>; projects: {', '.join(sorted(data)) or 'none yet'}"
            )
        info = project_show(rest[0], data)
        if "--json" in rest:
            print(json.dumps(info, ensure_ascii=False, indent=1))
            return
        left = info["days_left"]
        print(f"{info['name']}  ({info.get('client') or 'no client'})  status {info['status']}"
              + (f", due {info['due']} ({'in ' + str(left) + ' d' if left >= 0 else 'LATE ' + str(-left) + ' d'})" if left is not None else ""))  # fmt: skip
        if info.get("note"):
            print(f"note: {info['note']}")
        money = (
            f"cost {info['cost_thb']:,.0f} ฿ ({info['hours']:.1f} h of machine time)"
        )
        if info["profit_thb"] is not None:
            money += f", price {info['price']:,.0f} ฿, left {info['profit_thb']:,.0f} ฿ before your own time"
        print(money)
        print(
            f"jobs ({len(info['jobs'])}): "
            + (", ".join(info["jobs"][:8]) or "none yet")
        )
        for key, label in (
            ("shares", "shared"),
            ("approvals", "decisions"),
            ("posts", "posted"),
        ):
            if info[key]:
                print(f"{label}:")
                for e in info[key]:
                    print("  " + audit_line(e))


# ---------- models ----------


def dir_size(path, seen=None):
    """(bytes, newest use) of the real files under path: links are followed (the Hugging Face
    cache links its blobs to another cache) and each file is counted once."""
    seen = set() if seen is None else seen
    total, newest = 0, 0.0
    for root, _dirs, files in os.walk(path):
        for f in files:
            try:
                st = os.stat(os.path.join(root, f))  # the file a link points at
            except OSError:
                continue
            if (st.st_dev, st.st_ino) in seen:
                continue
            seen.add((st.st_dev, st.st_ino))
            total += st.st_size
            newest = max(newest, st.st_atime, st.st_mtime)
    return total, newest


def on_disk(models_dir=None):
    """[(name, bytes, last used)]: each model folder, and each Hugging Face model in its cache."""
    base = pathlib.Path(models_dir or MODELS_DIR)
    rows = []
    if not base.is_dir():
        return rows
    for p in sorted(base.iterdir()):
        if not p.is_dir():
            continue
        if p.name == "huggingface":
            hub = p / "hub"
            for m in sorted(hub.glob("models--*")) if hub.is_dir() else []:
                size, used = dir_size(m)
                rows.append(("hf: " + m.name[8:].replace("--", "/"), size, used))
            rest = [x for x in p.iterdir() if x.name != "hub"]
            size = sum(dir_size(x)[0] if x.is_dir() else x.stat().st_size for x in rest)
            if size:
                rows.append(
                    (
                        "hf: (other)",
                        size,
                        max((dir_size(x)[1] for x in rest if x.is_dir()), default=0),
                    )
                )
            continue
        size, used = dir_size(p)
        rows.append((p.name, size, used))
    return rows


def human(n):
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if n < 1024 or unit == "TB":
            return f"{n:.0f} {unit}" if unit in ("B", "KB") else f"{n:.1f} {unit}"
        n /= 1024


def models_cli(argv):
    import prod_rights

    ap = argparse.ArgumentParser(
        prog="prod-ai models",
        description="the models the tools use and what is on disk",
    )
    ap.add_argument(
        "--unused",
        type=int,
        default=0,
        help="also list folders not used for this many days",
    )
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    used_by = {}
    for tool, models in prod_rights.MODELS.items():
        for name, licence in models:
            used_by.setdefault((name, licence), []).append(tool)
    disk = on_disk()
    if a.json:
        print(json.dumps({"models": [{"model": n, "licence": lic, "tools": sorted(t)} for (n, lic), t in used_by.items()],
                          "disk": [{"name": n, "bytes": s, "last_used": dt.datetime.fromtimestamp(u).isoformat(timespec="seconds") if u else None}
                                   for n, s, u in disk]}, ensure_ascii=False, indent=1))  # fmt: skip
        return
    print("The models the tools use (! = check the licence before paid work):")
    for (name, licence), tools in sorted(
        used_by.items(), key=lambda kv: kv[0][0].lower()
    ):
        flag = "!" if licence.startswith("!") else " "
        print(
            f" {flag} {name}\n      licence: {licence.lstrip('! ')}\n      tools: {', '.join(sorted(tools))}"
        )
    now = time.time()
    total = sum(s for _n, s, _u in disk)
    print(f"\nOn disk in {MODELS_DIR} ({human(total)}):")
    for n, s, u in sorted(disk, key=lambda r: -r[1]):
        age = f"{(now - u) / 86400:.0f} d ago" if u else "never"
        print(f"  {human(s):>9}  last used {age:<12} {n}")
    if a.unused:
        old = [(n, s) for n, s, u in disk if u and (now - u) / 86400 > a.unused]
        if old:
            print(f"\nNot used for {a.unused} days ({human(sum(s for _n, s in old))}). These may go, by hand; a "
                  "Hugging Face model downloads again when a tool needs it, the others come back with ai-setup "
                  "(run it on WSL before the tool):")  # fmt: skip
            for n, s in old:
                print(f"  {human(s):>9}  {n}")
        else:
            print(f"\nevery model folder was used in the last {a.unused} days")


# ---------- qa: the checks before delivery, in three kinds ----------

AI_PARTS = {"quality", "framing", "brief", "speech", "script", "follows"}


def qa_job(folder, renders=None):
    """One job's gate: automated checks (files, measured score parts, licences), AI-assisted
    parts of its score, and the human decision on its review link; a verdict from all three."""
    import prod_qc
    import prod_rights

    renders = pathlib.Path(renders or ROOT / "renders")
    job = str(folder.relative_to(renders))
    auto, ai, human = [], [], []
    files = [f for f in prod_qc.files_in(folder) if not f.name.startswith("_")]
    fails = warns = 0
    for f in files:
        try:
            info = prod_qc.measured(f)
        except Exception:  # noqa: BLE001 - a damaged file is a finding, not a crash
            auto.append(("FAIL", f"{f.name}: cannot be read"))
            fails += 1
            continue
        tall_picture = f.suffix.lower() not in prod_qc.VIDEO and info.get(
            "h", 0
        ) > info.get("w", 1)
        for level, _where, text in prod_qc.judge(
            f, info, prod_qc.platforms_for(f, info)
        ):
            if tall_picture and "takes shapes from 4:5" in text:
                continue  # a 9:16 picture is a Story (prod post --story), not a feed post
            fails += level == "FAIL"
            warns += level == "WARN"
            if (
                level == "FAIL" or warns <= 6
            ):  # every FAIL, and the first WARNs with what they say
                auto.append((level, f"{f.name}: {text}"))
    auto.insert(
        0,
        (
            "OK" if not fails else "FAIL",
            f"{len(files)} file(s) checked for the platforms: {fails} FAIL, {warns} WARN",
        ),
    )
    rights = prod_rights.report(folder, renders)
    flagged = [m for m in rights["made_with"] if m["licence"].startswith("!")]
    for m in flagged:
        auto.append(("WARN", f"licence to check: {m['model']} ({m['tool']})"))
    if not flagged:
        auto.append(("OK", "no model with a licence to check"))
    score_file = folder / "_score.json"
    if score_file.is_file():
        s = json.loads(score_file.read_text(encoding="utf-8"))
        measured, judged = [], []
        for row in s.get("files", []):
            for k, v in (row.get("parts") or {}).items():
                (judged if k in AI_PARTS else measured).append((row["file"], k, v))
        low = [(f, k, v) for f, k, v in measured if v is not None and v < 2.5]
        auto.append(
            (
                "WARN" if low else "OK",
                "measured: "
                + (
                    ", ".join(f"{f} {k} {v:.1f}/5" for f, k, v in low[:4])
                    or "sharpness, sound and format all fine"
                ),
            )
        )
        weak = [(f, k, v) for f, k, v in judged if v is not None and v < 2.5]
        total = s.get("score")
        if total is None:
            ai.append(
                (
                    "WARN",
                    "no score could be made for these files: look at them yourself",
                )
            )
        else:
            ai.append(("WARN" if weak or total < 50 else "OK",
                       f"prod score {total}/100" + (" (with the AI look)" if s.get("ai") else " (measured only)")))  # fmt: skip
        looked = {f for f, _k, v in judged if v is not None}
        unseen = [r["file"] for r in s.get("files", []) if r.get("kind") in ("picture", "video")
                  and r["file"] not in looked]  # fmt: skip
        if unseen:  # every picture and video needs the AI look, not just one of them
            ai.append(("WARN", (f"no AI look for {', '.join(unseen[:4])}"
                       f"{' ...' if len(unseen) > 4 else ''} (prod score {job} when the GPU is free), or look yourself")))  # fmt: skip
        for f, k, v in weak[:4]:
            ai.append(("WARN", f"{f}: {k} {v:.1f}/5"))
        for row in s.get("files", []):
            for note in (row.get("notes") or [])[:2]:
                ai.append(("NOTE", f"{row['file']}: {note}"))
    else:
        ai.append(("WARN", f"not scored yet: prod score {job}"))
    shot = re.sub(r"/v\d+$", "", job)

    def made_at(v):
        stamp = v / "_job.env" if (v / "_job.env").exists() else v
        return dt.datetime.fromtimestamp(stamp.stat().st_mtime).astimezone()

    versions = (
        {v: made_at(v) for v in folder.parent.glob("v[0-9]*") if v.is_dir()}
        if shot != job
        else {}
    )

    def about_this(e):
        name = str(e.get("job", "")).rstrip("/")
        if name == job:
            return True  # this very version
        if shot == job or name != shot:
            return False
        # the shot named without a version meant its newest version at that moment
        at = dt.datetime.fromisoformat(e["at"]) + dt.timedelta(
            seconds=1
        )  # the log keeps whole seconds
        then = [v for v, t in versions.items() if t <= at]
        return bool(then) and max(then, key=lambda v: versions[v]) == folder

    events = read_audit()
    decisions = [
        e for e in events if e.get("event") in ("approve", "changes") and about_this(e)
    ]
    shared = [e for e in events if e.get("event") == "share" and about_this(e)]
    page = (
        folder / "_comments.txt"
    )  # prod comments keeps the latest status in the job folder
    status = (
        next(
            (
                ln
                for ln in page.read_text(encoding="utf-8").splitlines()
                if ln.startswith("status:")
            ),
            "",
        )
        if page.is_file()
        else ""
    )
    if not decisions and ("APPROVED" in status or "CHANGES" in status):
        human.append(
            ("OK" if "APPROVED" in status else "FAIL", status.replace("status: ", ""))
        )
    elif decisions:
        last = decisions[-1]
        human.append(("OK" if last["event"] == "approve" else "FAIL",
                      f"{'approved' if last['event'] == 'approve' else 'changes asked'} by {last.get('by', '?')} {last['at'][:10]}: {last.get('text', '')[:80]}"))  # fmt: skip
    elif shared:
        human.append(
            (
                "WARN",
                f"shared {shared[-1]['at'][:10]}, no decision yet (prod comments {job})",
            )
        )
    else:
        human.append(("WARN", f"not shown to the client yet (prod share {job})"))
    levels = [lv for lv, _t in auto + ai + human]
    verdict = (
        "BLOCKED"
        if "FAIL" in levels
        else ("NEEDS A LOOK" if "WARN" in levels else "READY")
    )
    return {
        "job": job,
        "verdict": verdict,
        "automated": auto,
        "ai_assisted": ai,
        "human": human,
        "confirm": rights["confirm"],
    }


def qa_cli(argv):
    import prod_rights

    ap = argparse.ArgumentParser(
        prog="prod-ai qa",
        description="the checks before delivery: automated, AI-assisted, human",
    )
    ap.add_argument("job")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    reports = [qa_job(f) for f in prod_rights.job_folder(a.job)]
    if not reports:
        fail(f"no job {a.job}")
    if a.json:
        print(json.dumps(reports, ensure_ascii=False, indent=1))
        sys.exit(1 if any(r["verdict"] == "BLOCKED" for r in reports) else 0)
    for r in reports:
        print(f"{r['job']}: {r['verdict']}")
        for key, label in (
            ("automated", "automated checks"),
            ("ai_assisted", "AI-assisted"),
            ("human", "human approval"),
        ):
            print(f"  {label}:")
            for level, text in r[key]:
                print(f"    {level:<5} {text}")
        print("  confirm before delivery:")
        for c in r["confirm"]:
            print(f"    - {c}")
    if any(r["verdict"] == "BLOCKED" for r in reports):
        sys.exit(1)


# ---------- insights: what has worked in the posts ----------


def daypart(hour):
    if hour < 6 or hour >= 20:
        return "night (20-6)"
    return (
        "morning (6-11)"
        if hour < 11
        else "midday (11-15)"
        if hour < 15
        else "evening (15-20)"
    )


def tool_of(job, root=None):
    """The tool or factory that made a job: from its score, else its _job.env."""
    folder = pathlib.Path(root or ROOT) / "renders" / str(job or "")
    try:
        tool = json.loads((folder / "_score.json").read_text(encoding="utf-8")).get(
            "tool"
        )
        if tool:
            return tool
    except (OSError, ValueError):
        pass
    try:
        lines = (folder / "_job.env").read_text(encoding="utf-8").splitlines()
    except OSError:
        return "unknown"
    # _job.env: setting=TOOL=tts, setting=FACTORY=ad (and plain KEY=value lines)
    env = dict(
        x.removeprefix("setting=").split("=", 1)
        for x in lines
        if "=" in x.removeprefix("setting=")
    )
    return env.get("FACTORY") or env.get("TOOL") or "unknown"


def insights(days=90, posts=None, root=None, now=None):
    """Scored post parts grouped by platform, day of the week, time of day and the tool that made
    them: the groups that did best and worst, with enough posts to say so."""
    import statistics

    import prod_post_score as pps

    now = now or dt.datetime.now().astimezone()
    rows = [r for r in pps.post_rows(posts if posts is not None else pps.read_posts(), root)
            if pps.when(r["done"]) and pps.when(r["done"]) >= now - dt.timedelta(days=days)]  # fmt: skip
    scored = [r for r in rows if r["score"] is not None]
    out = {"posts": len(rows), "scored": len(scored), "groups": {}, "tips": []}
    keys = {
        "platform": lambda r: r["platform"],
        "weekday": lambda r: pps.when(r["done"]).astimezone().strftime("%A"),
        "time of day": lambda r: daypart(pps.when(r["done"]).astimezone().hour),
        "made with": lambda r: tool_of(r["job"], root),
    }
    for name, key in keys.items():
        groups = {}
        for r in scored:
            groups.setdefault(key(r), []).append(r["score"])
        out["groups"][name] = sorted(
            ((g, len(v), round(statistics.median(v))) for g, v in groups.items()),
            key=lambda x: -x[2],
        )
        solid = [g for g in out["groups"][name] if g[1] >= 3]
        if len(solid) >= 2 and solid[0][2] - solid[-1][2] >= 10:
            out["tips"].append(f"{name}: {solid[0][0]} does best (median {solid[0][2]}, {solid[0][1]} posts), "
                               f"{solid[-1][0]} worst ({solid[-1][2]}, {solid[-1][1]} posts)")  # fmt: skip
    if rows:  # posts (not their platform parts) over the whole window asked for
        out["per_week"] = round(len({r["id"] for r in rows}) / days * 7, 1)
    return out


def insights_cli(argv):
    ap = argparse.ArgumentParser(
        prog="prod-ai insights", description="what has worked in the posts"
    )
    ap.add_argument("--days", type=int, default=90)
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    info = insights(a.days)
    if a.json:
        print(json.dumps(info, ensure_ascii=False, indent=1))
        return
    print(f"last {a.days} days: {info['posts']} published post parts, {info['scored']} with a score"
          + (f", about {info['per_week']} posts a week" if info.get("per_week") else ""))  # fmt: skip
    if info["scored"] < 6:
        print("too few scored posts to compare yet (a post is scored about 2 days after it goes out, "
              "against at least 3 earlier ones on its platform); keep posting and look again")  # fmt: skip
        return
    for name, groups in info["groups"].items():
        print(f"\n{name} (median score, 50 = your usual):")
        for g, n, med in groups:
            print(f"  {med:>3}  {g}  ({n} post{'s' if n != 1 else ''})")
    print(
        "\nwhat stands out:"
        if info["tips"]
        else "\nno group stands out yet (3 posts or more, 10 points apart)"
    )
    for t in info["tips"]:
        print(f"  - {t}")
