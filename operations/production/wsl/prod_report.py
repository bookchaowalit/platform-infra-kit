"""prod report: a client report of one project, as one HTML page in Thai.

  prod-ai report <project> [--days 30] [--cost] [--out DIR]

What the report holds, for the last `days` days:
  - what was made: every job of the project (date, kind of work, how many videos,
    pictures and documents, a few pictures of them, the quality score prod score gave);
  - how the posts did: every post of the project's jobs that prod post published, per
    platform, the views and interactions at about 48 hours and how that compares with
    the account's usual posts (prod post stats);
  - with --cost only, the internal cost (power and paid cloud tools, prod cost): never in
    a report for the client unless asked.
Nothing is guessed: a part with no data says so.

Output: ~/art/reports/<project>/report-<date>.html (or --out DIR), one file with its
pictures inside, to send or to print to PDF from a browser.
"""

import base64
import datetime as dt
import html
import io
import itertools
import os
import pathlib
import re
import subprocess
import sys

ROOT = pathlib.Path(os.environ.get("PROD_ROOT", str(pathlib.Path.home() / "art")))
VIDEO = {".mp4", ".mov", ".m4v", ".webm", ".mkv"}
IMAGE = {".jpg", ".jpeg", ".png", ".webp"}
DOCS = {".pdf", ".pptx", ".zip", ".glb", ".fbx", ".svg", ".eps", ".srt"}
HELPER = re.compile(
    r"(_check|_proof|_sheet|_compare|_mask|_bones|_preview|_depth|_alpha)$|^(contact_sheet|grade)$"
)
DATED = re.compile(r"^\d{4}-\d{2}-\d{2}$")
KIND_TH = {"video": "วิดีโอ", "picture": "รูป", "document": "ไฟล์งาน"}
FACTORY_TH = {
    "short": "คลิปสั้นจากคลิปยาว", "repurpose": "คลิปยาวเป็นคอนเทนต์หลายแบบ", "podcast": "พอดแคสต์",
    "ad": "ชุดโฆษณาสินค้า (โพสต์และสตอรี่)", "videoad": "วิดีโอโฆษณาสินค้า", "promo": "วิดีโอโปรโมรวมสินค้า",
    "motionad": "วิดีโอโฆษณาพร้อมโมชันกราฟิก", "graphic": "ชุดกราฟิกโซเชียล", "poster": "โปสเตอร์",
    "demo": "วิดีโอเดโมซอฟต์แวร์", "shop": "ภาพสินค้าสำหรับร้านออนไลน์", "brand": "ชุดโลโก้และม็อกอัป",
    "printable": "ชุดสินค้าดิจิทัล", "gameasset": "ตัวละคร 3D สำหรับเกม",
}  # fmt: skip
PLATFORM_TH = {
    "instagram": "Instagram",
    "facebook": "Facebook",
    "youtube": "YouTube",
    "tiktok": "TikTok",
}


def fail(msg):
    sys.exit(f"report: {msg}")


def kind_of(path):
    s = path.suffix.lower()
    if path.stem.startswith("_") or HELPER.search(path.stem):
        return None
    if s in VIDEO:
        return "video"
    if s in IMAGE:
        return "picture"
    if s in DOCS:
        return "document"
    return None


def job_env(folder):
    out = {}
    f = folder / "_job.env"
    for line in (
        f.read_text(encoding="utf-8", errors="replace").splitlines()
        if f.is_file()
        else []
    ):
        key, _sep, value = line.partition("=")
        if key == "setting":
            k, _s, v = value.partition("=")
            out[k] = v
        elif key == "name":
            out["name"] = value
    return out


def names_of(project):
    """The names a project's jobs may be under: as typed, and as prod ai and prod factory
    write it (lower case, - for _); prod run and prod cost keep the name as typed."""
    return list(dict.fromkeys([project, project.lower().replace("_", "-")]))


def project_of_job(job):
    """The project of a job name: cafe/short/v001 -> cafe; the older 2026-12-18/cafe/... -> cafe."""
    parts = str(job or "").split("/")
    return parts[1] if len(parts) > 1 and DATED.match(parts[0]) else parts[0]


def job_folders(names, root=None):
    """Every job version of the project (any of its names): renders/<name>/.../_job.env, and
    the older layout renders/<date>/<name>/..."""
    renders = pathlib.Path(root or ROOT) / "renders"
    if not renders.is_dir():
        return []
    dated = [d for d in renders.iterdir() if d.is_dir() and DATED.match(d.name)]
    found = []
    for name in names:
        for base in [renders / name] + [d / name for d in dated]:
            if base.is_dir():
                found += [f.parent for f in base.rglob("_job.env")]
    return sorted(set(found))


def run_results(state=None):
    """The last exit code of every job version that ran (prod-run's runs.tsv): {job: rc}."""
    f = pathlib.Path(state or pathlib.Path.home() / ".local/state/prod") / "runs.tsv"
    out = {}
    for line in (
        f.read_text(encoding="utf-8", errors="replace").splitlines()
        if f.is_file()
        else []
    ):
        parts = line.split("\t")
        if len(parts) >= 6:
            out[parts[1]] = parts[5]
    return out


def finished(folder, results, root=None):
    """A version that ran to the end: its runs.tsv line says 0; a version from before runs.tsv
    counts when it has what only a finished run writes (HOWTO.md, _score.json)."""
    try:
        job = str(folder.relative_to(pathlib.Path(root or ROOT) / "renders"))
    except ValueError:
        job = None
    if job in results:
        return results[job] == "0"
    return (folder / "HOWTO.md").is_file() or (folder / "_score.json").is_file()


def read_job(folder):
    import json

    env = job_env(folder)
    score, when, files, test = None, None, [], env.get("TEST", "") not in ("", "0")
    try:
        s = json.loads((folder / "_score.json").read_text(encoding="utf-8"))
        test = test or bool(s.get("test"))
        score = s.get("score")
        when = dt.datetime.fromisoformat(s["time"]) if s.get("time") else None
    except (OSError, ValueError, KeyError):
        pass
    if when is None:
        when = dt.datetime.fromtimestamp((folder / "_job.env").stat().st_mtime)
    for p in sorted(folder.rglob("*")):
        parts = p.relative_to(folder).parts
        if (
            p.is_file()
            and kind_of(p)
            and "frames" not in parts[:-1]
            and ("timeline", "media") not in itertools.pairwise(parts)
        ):
            # a Blender job's frames/ and a timeline's uncut footage are not what is delivered
            files.append(p)
    tool = env.get("FACTORY") and f"factory {env['FACTORY']}" or env.get("TOOL") or "-"
    version = int(folder.name[1:]) if re.fullmatch(r"v\d+", folder.name) else 0
    return {"folder": folder, "name": env.get("name") or folder.name, "tool": tool, "when": when,
            "score": score, "files": files, "test": test, "version": version}  # fmt: skip


def counts(files):
    out = {}
    for f in files:
        k = kind_of(f)
        out[k] = out.get(k, 0) + 1
    return out


def tool_title(tool):
    """The Thai name of the kind of work (prod howto's titles), else the tool's own name."""
    try:
        import prod_howto  # noqa: PLC0415

        name = tool.split()[-1]
        guides = getattr(prod_howto, "GUIDES", {})
        if tool.startswith("factory "):
            return FACTORY_TH.get(name, f"สูตร {name}")
        return guides.get(name, {}).get("title") or tool
    except Exception:  # noqa: BLE001 - a missing title is not a broken report
        return tool


# ---------- pictures ----------


def thumb(path, width=240):
    """A small JPEG of a picture or a video's frame at 1 s, as a data URI; None when it cannot."""
    try:
        from PIL import Image
    except ImportError:
        return None
    try:
        if path.suffix.lower() in VIDEO:
            raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", "1", "-i", str(path), "-frames:v", "1",
                                  "-vf", f"scale={width}:-2", "-f", "image2pipe", "-vcodec", "mjpeg", "-"],
                                 capture_output=True, check=True, timeout=60).stdout  # fmt: skip
            img = Image.open(io.BytesIO(raw)).convert("RGB")
        else:
            img = Image.open(path).convert("RGB")
            img.thumbnail((width, width * 2))
        buf = io.BytesIO()
        img.save(buf, "JPEG", quality=78)
        return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode()
    except (OSError, subprocess.SubprocessError, ValueError):
        return None


# ---------- posts and cost ----------


def post_rows(names, since):
    try:
        import prod_post_score as pps  # noqa: PLC0415
    except ImportError:
        return []
    rows = pps.post_rows(
        pps.read_posts()
    )  # every post: "usual" is the account's, as prod post stats
    return [
        r
        for r in rows
        if project_of_job(r.get("job")) in names
        and pps.when(r["done"])
        and pps.when(r["done"]).replace(tzinfo=None) >= since
    ]


def cost_rows(names, days):
    try:
        import prod_cost  # noqa: PLC0415

        for name in names:  # prod cost keeps the name as typed
            runs, cloud = prod_cost.gather(days, name)
            found = prod_cost.summary(runs, cloud, prod_cost.rates()).get(name)
            if found:
                return found
        return None
    except Exception:  # noqa: BLE001 - no cost data is shown as none, the report still goes out
        return None


# ---------- the page ----------

STYLE = """
:root{--bg:#f6f5f1;--card:#fff;--ink:#1c1d20;--soft:#5f626a;--line:#e2e0d9;--accent:#2a6fdb}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);
font-family:"Sarabun","Noto Sans Thai","Leelawadee UI",system-ui,sans-serif;font-size:16px;line-height:1.6}
.wrap{max-width:960px;margin:0 auto;padding:40px 20px 60px}
h1{font-size:30px;margin:0 0 4px}h2{font-size:21px;margin:40px 0 12px}
.sub{color:var(--soft);margin:0}
.tiles{display:grid;grid-template-columns:repeat(3,1fr);gap:12px;margin-top:24px}
@media(max-width:560px){.tiles{grid-template-columns:repeat(2,1fr)}}
.tile{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:14px 16px}
.tile b{display:block;font-size:28px;font-variant-numeric:tabular-nums}.tile span{color:var(--soft);font-size:14px}
.job{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:14px 16px;margin-bottom:12px}
.job h3{font-size:17px;margin:0}.meta{color:var(--soft);font-size:14px}
.pics{display:flex;flex-wrap:wrap;gap:8px;margin-top:10px}.pics img{height:120px;border-radius:6px;border:1px solid var(--line)}
table{width:100%;border-collapse:collapse;background:var(--card);border:1px solid var(--line);border-radius:12px;overflow:hidden}
th,td{text-align:left;padding:9px 12px;border-bottom:1px solid var(--line);font-size:15px}
td.n,th.n{text-align:right;font-variant-numeric:tabular-nums}
.none{color:var(--soft);font-style:italic}
footer{margin-top:48px;color:var(--soft);font-size:13px}
@media print{body{background:#fff}.job,.tile,table{break-inside:avoid}}
"""


def baht(v):
    return f"{v:,.2f}" if v < 10 else f"{v:,.0f}"


def latest(jobs):
    """One entry per job (the newest version, as delivered), with how many versions it took."""
    by = {}
    for j in jobs:
        by.setdefault(j["name"], []).append(j)
    out = []
    for versions in by.values():
        versions.sort(
            key=lambda x: (x["version"], x["when"])
        )  # v002 is newer than v001
        out.append({**versions[-1], "rounds": len(versions)})
    return out


def pct(v):
    return "-" if v is None else f"{v * 100:.1f}%"


def fmt_int(v):
    return "-" if v is None else f"{round(v):,}"


def page(project, days, since, jobs, posts, cost, today):
    e = html.escape
    all_files = [f for j in jobs for f in j["files"]]
    c = counts(all_files)
    scores = [j["score"] for j in jobs if j["score"] is not None]
    published = len(posts)
    counted = [r["views"] for r in posts if r["views"] is not None]
    views = sum(counted) if counted else None
    tiles = [
        (str(len(jobs)), "งานที่ผลิต"),
        (str(c.get("video", 0)), "วิดีโอ"),
        (str(c.get("picture", 0)), "รูป"),
        (
            f"{round(sum(scores) / len(scores))}/100" if scores else "-",
            "คะแนนคุณภาพเฉลี่ย",
        ),
        (str(published), "โพสต์ที่เผยแพร่"),
        (fmt_int(views), "ยอดวิวรวม (ราว 48 ชม. หลังโพสต์)"),
    ]
    out = [(f"<!doctype html><meta charset=utf-8><meta name=viewport content='width=device-width,initial-scale=1'>"
           f"<title>รายงานผลงาน {e(project)}</title><style>{STYLE}</style><div class=wrap>"),
           f"<h1>รายงานผลงาน: {e(project)}</h1>",
           f"<p class=sub>ช่วง {since:%d/%m/%Y} ถึง {today:%d/%m/%Y} ({days} วัน)</p>",
           "<div class=tiles>" + "".join(f"<div class=tile><b>{e(v)}</b><span>{e(k)}</span></div>" for v, k in tiles) + "</div>",
           "<h2>งานที่ส่งมอบ</h2>"]  # fmt: skip
    if not jobs:
        out.append("<p class=none>ไม่มีงานในช่วงนี้</p>")
    for j in sorted(jobs, key=lambda x: x["when"], reverse=True):
        cj = counts(j["files"])
        made = " · ".join(f"{KIND_TH[k]} {n}" for k, n in sorted(cj.items()))
        score = f" · คะแนน {j['score']}/100" if j["score"] is not None else ""
        if j.get("rounds", 1) > 1:
            score += f" · ทำ {j['rounds']} รอบ (แสดงรอบล่าสุด)"
        pics = [p for p in j["files"] if kind_of(p) in ("video", "picture")][:4]
        imgs = "".join(
            f"<img src='{u}' alt='{e(p.name)}'>" for p in pics if (u := thumb(p))
        )
        out.append(f"<div class=job><h3>{e(tool_title(j['tool']))}</h3>"
                   f"<div class=meta>{j['when']:%d/%m/%Y %H:%M} · {e(j['name'])} · {e(made or 'ไม่มีไฟล์')}{e(score)}</div>"
                   + (f"<div class=pics>{imgs}</div>" if imgs else "") + "</div>")  # fmt: skip
    out.append("<h2>ผลการโพสต์</h2>")
    if not posts:
        out.append("<p class=none>ยังไม่มีโพสต์ที่เผยแพร่ผ่านระบบในช่วงนี้ หรือยังไม่ได้เก็บยอด</p>")
    else:
        out.append("<table><tr><th>วันที่</th><th>ช่องทาง</th><th>งาน</th><th class=n>วิว</th>"
                   "<th class=n>การมีส่วนร่วม</th><th class=n>เทียบโพสต์ปกติ</th></tr>")  # fmt: skip
        for r in posts:
            usual = "-" if r.get("score") is None else f"{r['score']}/100"
            when = str(r["done"])[:10]
            out.append(f"<tr><td>{e(when)}</td><td>{e(PLATFORM_TH.get(r['platform'], str(r['platform'])))}</td>"
                       f"<td>{e(str(r.get('job') or '-'))}</td><td class=n>{fmt_int(r['views'])}</td>"
                       f"<td class=n>{pct(r['engage'])}</td><td class=n>{e(usual)}</td></tr>")  # fmt: skip
        out.append(
            "</table><p class=meta>การมีส่วนร่วม = (ไลก์ + คอมเมนต์ + แชร์ + บันทึก) ÷ วิว · เทียบโพสต์ปกติ 50 = เท่ากับค่ากลางของโพสต์ก่อนหน้าในช่องทางเดียวกัน</p>"
        )
    if cost is not None:
        out.append("<h2>ต้นทุนภายใน (ไม่ส่งลูกค้า)</h2>")
        out.append(f"<p>{cost['jobs']} งาน · เครื่องทำงาน {cost['hours']:.1f} ชม. · ค่าไฟ {baht(cost['power_thb'])} บาท · "
                   f"ค่าบริการ cloud {baht(cost['cloud_thb'])} บาท · รวม {baht(cost['total_thb'])} บาท (ประมาณ)</p>")  # fmt: skip
    out.append(
        f"<footer>สร้างเมื่อ {today:%d/%m/%Y %H:%M} จากระบบผลิตงาน prod · คะแนนคุณภาพให้โดยระบบตรวจอัตโนมัติ (0–100)</footer></div>"
    )
    return "\n".join(out)


def build(project, days=30, with_cost=False, out=None, root=None, now=None, state=None):
    if not re.fullmatch(r"[A-Za-z0-9._-]+", project):
        fail(f"project: letters, digits, . _ - only: {project}")
    names = names_of(project)
    today = now or dt.datetime.now()
    since = today - dt.timedelta(days=days)
    results = run_results(state)
    folders = job_folders(names, root)
    done = (read_job(f) for f in folders if finished(f, results, root))
    jobs = latest([j for j in done if j["when"] >= since and not j["test"]])
    posts = post_rows(names, since)
    if (
        not folders and not posts
    ):  # the files may be cleaned away while the posts still count
        fail(
            f"no jobs or posts of {project} (renders in {pathlib.Path(root or ROOT) / 'renders'})"
        )
    cost = cost_rows(names, days) if with_cost else None
    text = page(project, days, since, jobs, posts, cost, today)
    folder = (
        pathlib.Path(out) if out else pathlib.Path(root or ROOT) / "reports" / project
    )
    folder.mkdir(parents=True, exist_ok=True)
    dest = folder / f"report-{today:%Y-%m-%d}.html"
    dest.write_text(text, encoding="utf-8")
    return dest, jobs, posts


def cli(argv):
    days, with_cost, out, project = 30, False, None, None
    i = 0
    while i < len(argv):
        a = argv[i]
        if a == "--days" and i + 1 < len(argv) and argv[i + 1].isdigit():
            days, i = int(argv[i + 1]), i + 1
        elif a == "--cost":
            with_cost = True
        elif a == "--out" and i + 1 < len(argv):
            out, i = argv[i + 1], i + 1
        elif not a.startswith("-") and project is None:
            project = a
        else:
            fail("usage: prod-ai report <project> [--days 30] [--cost] [--out DIR]")
        i += 1
    if not project:
        fail("usage: prod-ai report <project> [--days 30] [--cost] [--out DIR]")
    dest, jobs, posts = build(project, days, with_cost, out)
    print(f"{len(jobs)} job(s), {len(posts)} post(s) in {days} days -> {dest}")
