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
import math
import os
import pathlib
import re
import sys
import tempfile
import time
import urllib.parse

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
def locked(name="projects.lock"):
    """One change to projects.json, or one package, at a time (two shells or the Mac and WSL at once)."""
    STATE.mkdir(parents=True, exist_ok=True)
    with open(STATE / name, "w") as f:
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
            if not math.isfinite(float(value)) or float(value) < 0:
                raise ValueError
        except ValueError:
            fail("price: a number of baht")
        return float(value)
    if key == "hours":
        try:
            if not math.isfinite(float(value)) or float(value) < 0:
                raise ValueError
        except ValueError:
            fail("hours: your own hours on it, a number")
        return float(value)
    if key == "kind" and not NAME.fullmatch(value):
        fail("kind: one word for the type of work (shortclips, posts, slides ...)")
    if key not in ("status", "due", "price", "client", "note", "kind"):
        fail("set: status=, due=, price=, hours=, kind=, client= or note=")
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
    if not argv or argv[0] not in ("add", "set", "list", "show", "stats"):
        fail("usage: prod project add|set|list|show|stats (see prod-ai project --help)")
    if argv[0] == "stats":
        project_stats(load_projects(), "--json" in argv)
        return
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

AI_PARTS = {"quality", "framing", "clear", "brief", "speech", "script", "follows"}


L2_SCORE = 60  # 3.0 of 5, the L2 line of the taste standard (knowledge store, knowledge/taste/levels.yaml)


def quality_level(score, failed, now=None):
    """The level a job can show with what prod knows, as [(level, text)] lines, never higher.

    L1 = the files pass the checks. L2 = also scored L2_SCORE or more with the AI look on every picture
    and video, and no part under 2.5. L3 and up need a judge who did not make the work and a blind
    comparison with two named competitors, which no job score can stand in for.

    now: {file: written after the score?} for the files the job has now."""
    if failed:
        return [("L0", "a check failed: not ready for anything")]
    if now is not None and not now:
        return [("L0", "no finished file to check")]
    missing = []
    files = (score or {}).get("files") or []
    if not files or score.get("score") is None:
        missing.append("a prod score")
    else:
        if score["score"] < L2_SCORE:
            missing.append(f"a score of {L2_SCORE} or more (now {score['score']})")
        if any(
            r.get("kind") in ("picture", "video")
            and not any(
                v is not None and k in AI_PARTS
                for k, v in (r.get("parts") or {}).items()
            )
            for r in files
        ):
            missing.append("the AI look on every picture and video")
        if any(
            v is not None and v < 2.5
            for r in files
            for v in (r.get("parts") or {}).values()
        ):
            missing.append("no part under 2.5/5")
        scored = {r.get("file") for r in files}
        # the parts a clip is made of are left out of its score on purpose
        left = set(score.get("left_out") or [])
        late = sorted(f for f, newer in (now or {}).items() if f not in left and (newer or f not in scored))  # fmt: skip
        if late:
            missing.append(
                f"a new prod score (not in the last one: {', '.join(late[:3])})"
            )
    if missing:
        return [
            ("L1", "the files work"),
            ("NEXT", f"L2, for a client: {', '.join(missing)}"),
        ]
    return [
        ("L2", "professional baseline: may go to a client"),
        (
            "NEXT",
            (
                "L3, to sell on its own or for the portfolio: a judge who did not make it and a blind"
                " comparison with two named competitors (skill taste-and-judgment)"
            ),
        ),
    ]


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
        for level, _where, text in prod_qc.judge_hand_over(f, info):
            if (
                tall_picture
                and "takes shapes from 4:5" in text
                and not f.name.endswith(("_post.jpg", "_4x5.jpg"))
            ):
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
    s = None
    scored_at = score_file.stat().st_mtime if score_file.is_file() else 0
    written = {str(f.relative_to(folder)): f.stat().st_mtime > scored_at for f in files}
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
            ai.append(("WARN" if weak or total < L2_SCORE else "OK",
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
        "quality": quality_level(s, "FAIL" in [lv for lv, _t in auto], written),
        "confirm": rights["confirm"],
    }


def spec_folders(spec, renders):
    """The job folders of a job or project, for prod qa and prod deliver alike."""
    import prod_rights

    folders = prod_rights.job_folder(spec, renders) if (renders / spec).exists() else []
    if (
        "/" not in spec
    ):  # a project's dated jobs too (<date>/<name>), as prod project show counts them
        folders += sorted(
            d
            for d in renders.glob(f"[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]/{spec}")
            if (d / "_job.env").is_file()
        )
    for d in folders:  # a job that links to another place could be another client's
        if d.resolve() != renders.resolve() / d.relative_to(renders):
            fail(f"{d.relative_to(renders)} is a link to another place")
    return folders


def qa_cli(argv):

    ap = argparse.ArgumentParser(
        prog="prod-ai qa",
        description="the checks before delivery: automated, AI-assisted, human",
    )
    ap.add_argument("job")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    reports = [qa_job(f) for f in spec_folders(a.job, ROOT / "renders")]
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
            ("quality", "quality level (for us, not in the client's QA.txt)"),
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


# ---------- what each kind of work really takes ----------


def kind_stats(data, cost_of=None):
    """Per kind of work (project kind=): projects, median price, owner hours, machine cost and
    baht per hour of the owner's time, from the paid and delivered projects with price and hours."""
    import statistics

    import prod_cost

    if cost_of is None:
        runs, cloud = prod_cost.gather(3650)
        totals = {}
        for name, row in prod_cost.summary(runs, cloud, prod_cost.rates()).items():
            totals[norm(name)] = totals.get(norm(name), 0.0) + row["total_thb"]
        cost_of = lambda n: totals.get(n, 0.0)  # noqa: E731
    groups = {}
    for name, pr in data.items():
        if (
            pr.get("status") not in ("delivered", "paid")
            or pr.get("price") is None
            or not pr.get("hours")
        ):
            continue
        groups.setdefault(pr.get("kind") or "(no kind)", []).append(
            (pr["price"], pr["hours"], cost_of(name))
        )
    out = []
    for kind, rows in sorted(groups.items()):
        per_hour = [(price - cost) / hours for price, hours, cost in rows]
        out.append({"kind": kind, "projects": len(rows), "price": round(statistics.median(r[0] for r in rows)),
                    "hours": round(statistics.median(r[1] for r in rows), 1),
                    "machine_thb": round(statistics.median(r[2] for r in rows), 1),
                    "baht_per_hour": round(statistics.median(per_hour))})  # fmt: skip
    return sorted(out, key=lambda r: -r["baht_per_hour"])


def project_stats(data, as_json=False):
    rows = kind_stats(data)
    if as_json:
        print(json.dumps(rows, ensure_ascii=False, indent=1))
        return
    if not rows:
        print("no delivered or paid project has price= and hours= yet: after a job, "
              "prod project set <name> status=paid hours=3.5 kind=shortclips")  # fmt: skip
        return
    print(
        f"{'kind':<16} {'projects':>8} {'price':>8} {'hours':>6} {'machine':>8} {'baht/hour':>10}  (medians)"
    )
    for r in rows:
        print(
            f"{r['kind']:<16} {r['projects']:>8} {r['price']:>8,} {r['hours']:>6} {r['machine_thb']:>8,.0f} {r['baht_per_hour']:>10,}"
        )


def job_stats(days=90):
    """Per tool or factory: how many runs, median and slowest machine minutes, cost per run."""
    import statistics

    import prod_cost

    runs, cloud = prod_cost.gather(days)
    r = prod_cost.rates()
    groups, tool_by_job = {}, {}
    for run in runs:
        tool = run.get("tool") or tool_of(
            run["job"]
        )  # runs.tsv names it since 2026-12-20; older: the folder
        tool_by_job[run["job"]] = tool
        kwh = run["seconds"] / 3600 * (r["gpu_w"] if run["gpu"] else r["cpu_w"]) / 1000
        groups.setdefault(tool, []).append([run["seconds"] / 60, kwh * r["kwh_thb"]])
    for spend in (
        cloud
    ):  # paid cloud calls go on the tool's runs (a cloud job's name has no version)
        job = spend["job"]
        # no version in its name: the run of that job that ended first after the spend paid it
        later = sorted((run for run in runs if (run["job"] == job or run["job"].startswith(job + "/"))
                        and run["time"] >= spend["time"]), key=lambda run: run["time"])  # fmt: skip
        tool = (
            tool_by_job.get(job)
            or (tool_by_job[later[0]["job"]] if later else None)
            or tool_of(job)
        )
        rows = groups.setdefault(tool, [])
        if not rows:
            rows.append([0.0, 0.0])
        rows[-1][1] += spend["usd"] * r["usd_thb"]
    out = []
    for tool, rows in groups.items():
        mins = sorted(m for m, _c in rows)
        out.append({"tool": tool, "runs": len(rows), "median_min": round(statistics.median(mins), 1),
                    "slowest_min": round(mins[-1], 1), "baht_per_run": round(statistics.mean(c for _m, c in rows), 2)})  # fmt: skip
    return sorted(out, key=lambda x: -x["runs"])


def jobstats_cli(argv):
    ap = argparse.ArgumentParser(
        prog="prod-ai jobstats", description="machine time and cost per tool or factory"
    )
    ap.add_argument("--days", type=int, default=90)
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    rows = job_stats(a.days)
    if a.json:
        print(json.dumps(rows, ensure_ascii=False, indent=1))
        return
    if not rows:
        print(f"no runs in the last {a.days} days")
        return
    print(
        f"{'tool or factory':<18} {'runs':>5} {'median':>8} {'slowest':>8} {'baht/run':>9}  (machine minutes; your own time is not here)"
    )
    for x in rows:
        print(
            f"{x['tool']:<18} {x['runs']:>5} {x['median_min']:>8} {x['slowest_min']:>8} {x['baht_per_run']:>9}"
        )


# ---------- deliver: the hand-over package ----------

SOURCE_EXT = {".svg": "vector, opens in Illustrator, Affinity, Figma, Inkscape", ".pptx": "slides, opens in PowerPoint, Keynote, Google Slides",
              ".docx": "Word document", ".psd": "Photoshop layers", ".eps": "vector for print shops", ".srt": "subtitles, editable text",
              ".vtt": "subtitles for the web", ".cube": "colour look (LUT) for Final Cut, Premiere, DaVinci", ".fbx": "3D with bones, for Unity, Unreal, Blender",
              ".glb": "3D for the web, AR and game engines", ".usdz": "3D for iPhone AR", ".stl": "3D printing", ".blend": "Blender scene", ".usdc": "3D scene (USD), for Houdini, Maya, Unreal, Omniverse",
              ".exr": "picture in layers (depth, light, mattes) for Nuke, Fusion, After Effects", ".yaml": "what the work was made from", ".xdts": "time sheet, opens in Clip Studio Paint, Toei Digital Exposure Sheet",
              ".twee": "story, opens in Twine", ".csv": "table, opens in Excel or Sheets", ".mid": "MIDI notes", ".mov": "video with transparency (ProRes)",
              ".tif": "print-shop file (CMYK)", ".json": "data, Lottie animation or design tokens", ".css": "web styles", ".md": "text (Markdown)",
              ".epub": "e-book", ".fcpxml": "timeline for Final Cut Pro and DaVinci Resolve", ".xml": "timeline for Premiere Pro",
              ".otio": "timeline (OpenTimelineIO)", ".edl": "timeline (cut list) for any editor", ".bvh": "a person's movement (skeleton), for Blender, Unreal, Maya, MotionBuilder",
              ".abc": "3D that moves point by point (Alembic: cloth, hair), for Unreal, Maya, Houdini, Blender"}  # fmt: skip
FINAL_EXT = {
    ".mp4",
    ".jpg",
    ".jpeg",
    ".png",
    ".webp",
    ".gif",
    ".pdf",
    ".mp3",
    ".wav",
    ".zip",
    ".avif",
}


def is_timeline(rel):
    """A file prod_timeline writes itself (text, with paths of this machine)."""
    return (
        len(rel.parts) == 2
        and rel.parts[0] == "timeline"
        and (
            rel.suffix.lower() in (".fcpxml", ".xml", ".otio", ".edl")
            or rel.name == "README.txt"
        )
    )


def model_parts(folder):
    """The files a <name>_parts/ folder of prod model3d is made of, as its parts.json names
    them; empty for any other folder."""
    note = folder / "parts.json"
    if not folder.name.endswith("_parts") or note.is_symlink():
        return set()
    try:
        files = json.loads(note.read_text(encoding="utf-8"))["files"]
        if "shape" not in files:
            return set()
        return {
            note,
            *(folder / f for f in files.values() if pathlib.Path(f).name == f),
        }
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return set()


def deliver_files(folder):
    """(finals, sources) in a job folder: what the client posts or prints, and what they can edit."""
    finals, sources = [], []
    usd = {f.parent for f in folder.rglob("*.usdc")} - {folder}
    if any(folder.glob("*.usdc")):
        usd.add(folder / "textures")  # where the USD export puts them
    models = {f.parent: model_parts(f.parent) for f in folder.rglob("parts.json")}
    models = {d: files for d, files in models.items() if files}
    named = set().union(*models.values())  # whatever they are called
    for f in sorted(folder.rglob("*")):
        rel = f.relative_to(folder)
        if (
            not f.is_file()
            or not f.resolve().is_relative_to(
                folder.resolve()
            )  # a link to another place
            or any(part.startswith(("_", ".")) for part in rel.parts[:-1])
            or (f.name.startswith(("_", ".")) and f not in named)
            or "factory-" in str(rel)
        ):
            continue
        if rel.parts[0] == "timeline":
            # The cut to change in an editor. Not timeline/media: that is the whole, uncut
            # footage, which prod handoff packs when the owner wants another editor to have it.
            if rel.parts[1] == "media":
                if rel.parts[2] == "made":  # a lower third, a logo card: only here
                    sources.append(f)
                continue
            if is_timeline(rel):
                sources.append(f)
                continue
        if rel.parts[0] == "cels" and (folder / "anime.json").is_file():
            sources.append(f)  # the drawings of prod ai anime, to paint on
            continue
        if rel.parts[0] == "unreal" and (folder / "unreal/scene.json").is_file():
            sources.append(
                f
            )  # the pack for Unreal goes whole: pictures, places and its script
            continue
        if models.keys() & set(
            f.parents
        ):  # a 3D model apart: shape, maps and parts.json are
            sources.append(f)  # one thing, which prod model3d puts together again
            continue
        if usd & set(f.parents):  # a USD scene goes with every texture under its folder
            sources.append(f)
            continue
        if f.name in ("HOWTO.md", "steps.txt", "qc.txt") or f.suffix == ".log":
            continue
        if f.stem.endswith(("_compare", "_check", "_mask")):
            continue  # before | after and check pictures are for us, not the client
        ext = f.suffix.lower()
        if ext in SOURCE_EXT:
            sources.append(f)
        elif ext in FINAL_EXT or ext == ".html":
            finals.append(f)
    # a page (a Webtoon reader, an AR page, a prototype) goes with the files it shows
    for page in [f for f in finals if f.suffix.lower() == ".html"]:
        text = page.read_text(encoding="utf-8", errors="replace")
        for name in re.findall(r'(?:src|href|ios-src|poster)="([^":#?]+)"', text):
            shown = (page.parent / urllib.parse.unquote(name)).resolve()
            for f in list(sources):
                if f.resolve() == shown:
                    sources.remove(f)
                    finals.append(f)
    return sorted(set(finals)), sources


def deliver(spec, client="", force=False, renders=None, dest_root=None):
    """The package for the client: finals, editable sources, licences, the QA result and a note,
    in ~/art/deliveries/<project>/<date>/ and a zip beside it."""
    import shutil
    import zipfile

    import prod_rights

    renders = pathlib.Path(renders or ROOT / "renders")
    folders = spec_folders(spec, renders)
    if not folders:
        fail(f"no job {spec}")

    def finished(f):
        """prod-run writes "done in ..." to _job.log once the job is made, scored and cleaned (from
        2026-12-20). An older job shows it by _score.log, which only prod-run's own scoring after a
        successful job writes (a job run with SCORE=0 before then needs --force)."""
        log = f / "_job.log"
        done = log.is_file() and "\ndone in " in "\n" + log.read_text(errors="replace")
        return done or (f / "_score.log").is_file()

    unfinished = [str(f.relative_to(renders)) for f in folders if not finished(f)]
    if unfinished and not force:
        fail(
            f"not finished: {', '.join(unfinished)} (still running or queued, or it failed: prod status)"
        )
    empty = [str(f.relative_to(renders)) for f in folders if not any(deliver_files(f))]
    if empty:
        fail(f"nothing to hand over in {', '.join(empty)}")
    project = norm(
        spec.split("/")[0]
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", spec.split("/")[0])
        else spec.split("/")[1]
    )
    stamp = dt.date.today().isoformat()
    tag = re.sub(r"[^\w.-]+", "_", spec.strip("/"))
    dest = (
        pathlib.Path(dest_root or ROOT / "deliveries") / project / f"{stamp}_{tag}"
    )  # one job's package never replaces another's
    if dest.exists():
        shutil.rmtree(dest)
    dest.mkdir(parents=True)
    note, licences, checks, blocked = [], [], [], []
    for folder in folders:
        qa = qa_job(folder, renders)
        if qa["verdict"] == "BLOCKED":
            blocked.append(qa["job"])
        checks.append(f"{qa['job']}: {qa['verdict']}")
        checks += [
            f"  {lv:<5} {t}"
            for part in ("automated", "ai_assisted", "human")
            for lv, t in qa[part]
        ]
        finals, sources = deliver_files(folder)
        name = qa["job"].replace("/", "_")
        for kind, files in (("final", finals), ("source", sources)):
            for f in files:
                to = dest / kind / name / f.relative_to(folder)
                to.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(f, to)
                if is_timeline(f.relative_to(folder)):
                    text = to.read_text(
                        encoding="utf-8", errors="surrogateescape"
                    )  # no paths of this machine
                    here = str(folder.resolve())
                    for path in (urllib.parse.quote(here), here, str(folder)):
                        text = text.replace(path, "")
                    to.write_text(text, encoding="utf-8", errors="surrogateescape")
        r = prod_rights.report(folder, renders)
        licences.append(f"{qa['job']}")
        licences += [f"  {m['model']}: {m['licence']}" for m in r["made_with"]] or [
            "  made without AI models"
        ]
        licences += [f"  music: {c}" for c in r["credits"]]
        note.append(
            (qa["job"], len(finals), sorted({f.suffix.lower() for f in sources}))
        )
    if blocked and not force:
        shutil.rmtree(dest)
        fail(
            f"not delivered: {', '.join(blocked)} BLOCKED by prod qa (fix it, or --force to hand it over anyway)"
        )
    confirm = []
    for folder in folders:  # what every job needs confirmed, once each
        for c in prod_rights.report(folder, renders)["confirm"]:
            if c not in confirm:
                confirm.append(c)
    (dest / "LICENCES.txt").write_text("What the work was made with and under which licence\n\n" + "\n".join(licences)
                                       + "\n\nThe client confirms:\n" + "\n".join(f"- {c}" for c in confirm) + "\n", encoding="utf-8")  # fmt: skip
    (dest / "QA.txt").write_text("\n".join(checks) + "\n", encoding="utf-8")
    lines = [f"ส่งมอบงาน / Delivery: {project}" + (f" สำหรับ {client}" if client else ""), f"วันที่ / Date: {stamp}", "",
             "final/   ไฟล์พร้อมใช้ (โพสต์ พิมพ์ หรือเปิดดู) / ready to post, print or show",
             "source/  ไฟล์ที่แก้ต่อได้ / editable files", ""]  # fmt: skip
    for job, n, exts in note:
        lines.append(f"{job}: {n} final file(s)")
        lines += [f"  {e}  {SOURCE_EXT[e]}" for e in exts if e in SOURCE_EXT]
        if ".fcpxml" in exts:
            lines.append(
                "  timeline/: ไม่มีฟุตเทจต้นฉบับในแพ็กนี้ ให้ชี้ไปที่ไฟล์ของคุณตอนเปิด / "
                "the original footage is not in this package: point the editor at yours"
            )
    lines += ["", "LICENCES.txt  สิทธิ์การใช้งาน โมเดล ฟอนต์ เพลง / licences, fonts, music credits",
              "QA.txt        ผลตรวจก่อนส่ง / checks before delivery"]  # fmt: skip
    (dest / "README.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
    zpath = (
        dest.parent / f"{project}-{tag}-{stamp}.zip"
        if tag != project
        else dest.parent / f"{project}-{stamp}.zip"
    )
    part = zpath.with_suffix(
        ".part"
    )  # a Mac that still copies the last zip keeps a whole one
    with zipfile.ZipFile(part, "w", zipfile.ZIP_DEFLATED) as z:
        for f in sorted(dest.rglob("*")):
            if f.is_file():
                z.write(f, f.relative_to(dest.parent))
    part.replace(zpath)
    audit("deliver", project=project, job=spec, files=sum(1 for f in dest.rglob("*") if f.is_file()), zip=str(zpath.name),
          forced=bool(blocked))  # fmt: skip
    return dest, zpath, blocked


def deliver_cli(argv):
    ap = argparse.ArgumentParser(
        prog="prod-ai deliver", description="the hand-over package for a client"
    )
    ap.add_argument("job")
    ap.add_argument("--client", default="")
    ap.add_argument(
        "--force", action="store_true", help="hand over even when prod qa says BLOCKED"
    )
    a = ap.parse_args(argv)
    with locked("deliver.lock"):  # two at once would share one folder
        dest, zpath, blocked = deliver(a.job, a.client, a.force)
    files = sum(1 for f in dest.rglob("*") if f.is_file())
    print(
        f"{files} files in {dest}"
        + (f" (handed over BLOCKED: {', '.join(blocked)})" if blocked else "")
    )
    print(f"ZIP {zpath}")
