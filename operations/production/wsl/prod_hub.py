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
