"""prod post score: how each published post did, against your own earlier posts.

Each published part of a post (one platform) is read at the same age, about two
days after it went out (the stats check nearest 48 hours, between 36 and 72;
prod-post reads new posts every 6 hours for this), and compared with the median
of the earlier posts on the same platform (up to the last 20, at the same age):

  views         views (reach where a platform gives no views)       weight 0.6
  engagement    (likes + comments + shares + saves) per view         weight 0.4

Each part is 0-5 on a log scale: a quarter of your usual is 0, your usual is
2.5, four times it is 5. The post part scores 0-100 (50 = your usual; 65+ better
than usual, under 35 worse); a post is the mean of its parts. With fewer than 3 earlier posts on that platform there is nothing to
compare with yet, and only the counts are shown.

The prod score of the job that was posted (prod_score.py, _score.json) is shown
beside it. With 8 or more posts that have both, the report says how far the AI
score and the audience agree (Spearman rank correlation, -1 to 1).

Reads ~/.local/state/prod/posts/*.json only: no platform is called here.
"""

import datetime as dt
import json
import math
import os
import pathlib
import re
import shlex
import statistics

import prod_score as ps

POSTS = pathlib.Path(
    os.environ.get("PROD_POSTS", pathlib.Path.home() / ".local/state/prod/posts")
)
AGE_H = 48
WINDOW_H = (36, 72)
MIN_EARLIER = 3
EARLIER_KEPT = 20
MIN_PAIRS = 8
REACH_W, ENGAGE_W = 0.6, 0.4
INTERACTIONS = ("likes", "comments", "shares", "saves")
SHORT = {"instagram": "ig", "facebook": "fb", "youtube": "yt", "tiktok": "tt"}


def when(text):
    try:
        t = dt.datetime.fromisoformat(str(text))
    except (TypeError, ValueError):
        return None
    return t if t.tzinfo else t.replace(tzinfo=dt.UTC)


def read_posts(folder=None):
    folder = pathlib.Path(folder or POSTS)
    out = []
    for f in sorted(folder.glob("*.json")) if folder.is_dir() else []:
        try:
            p = json.loads(f.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue  # a half-written or foreign file is not a post
        if isinstance(p, dict) and isinstance(p.get("targets"), list):
            out.append(p)
    return out


def at_age(target, hours=AGE_H, window=WINDOW_H):
    """The stats check nearest `hours` after publishing, inside `window`, with its age."""
    done = when(target.get("done"))
    if not done:
        return None
    best = None
    for check in target.get("stats") or []:
        at = when(check.get("at"))
        if not at:
            continue
        if not any(isinstance(check.get(k), int) for k in ("views", "reach")):
            continue  # a check without views or reach cannot be compared
        age = (at - done).total_seconds() / 3600
        if window[0] <= age <= window[1] and (
            best is None or abs(age - hours) < abs(best[0] - hours)
        ):
            best = (age, check)
    return None if best is None else {**best[1], "age_h": round(best[0], 1)}


def measures(check):
    """(views, engagement per view); either may be None."""
    views = (
        check.get("views")
        if isinstance(check.get("views"), int)
        else check.get("reach")
    )
    views = views if isinstance(views, int) else None
    counts = [check[k] for k in INTERACTIONS if isinstance(check.get(k), int)]
    engage = sum(counts) / views if views and counts else None
    return views, engage


def ratio_part(value, usual):
    """0-5: a quarter of usual 0, usual 2.5, four times usual 5 (log scale). When the
    usual is 0, the same is 2.5 and anything more is 5."""
    if value is None or usual is None:
        return None
    if usual <= 0:
        return 2.5 if value <= 0 else 5.0
    if value <= 0:
        return 0.0
    return ps.lin(math.log2(value / usual), -2, 2)


def post_band(score):
    """Against your own usual post (50), not against a quality bar."""
    return "ดีกว่าปกติ" if score >= 65 else "ราวปกติ" if score >= 35 else "ต่ำกว่าปกติ"


def job_ai_score(job, root=None):
    f = pathlib.Path(root or ps.ROOT) / "renders" / str(job) / "_score.json"
    try:
        r = json.loads(f.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return r.get("score") if r.get("ai") else None


def post_rows(posts, root=None):
    """One row per published part (post x platform), oldest first, scored against earlier ones."""
    rows = []
    for p in posts:
        for t in p.get("targets") or []:
            if t.get("state") != "published" or not when(t.get("done")):
                continue
            check = at_age(t)
            views, engage = measures(check) if check else (None, None)
            rows.append({"id": p.get("id"), "job": p.get("job"), "platform": t.get("platform"),
                         "done": t["done"], "check": check, "views": views, "engage": engage,
                         "ai": job_ai_score(p.get("job"), root)})  # fmt: skip
    rows.sort(key=lambda r: when(r["done"]))
    seen = {}
    for r in rows:
        earlier = seen.setdefault(r["platform"], [])[-EARLIER_KEPT:]
        r["earlier"] = len(earlier)
        r["usual_views"] = r["usual_engage"] = r["score"] = None
        if r["views"] is not None and len(earlier) >= MIN_EARLIER:
            r["usual_views"] = statistics.median(e["views"] for e in earlier)
            engs = [e["engage"] for e in earlier if e["engage"] is not None]
            r["usual_engage"] = (
                statistics.median(engs) if len(engs) >= MIN_EARLIER else None
            )
            reach = ratio_part(r["views"], r["usual_views"])
            engage = ratio_part(r["engage"], r["usual_engage"])
            if reach is not None:
                total = reach if engage is None else REACH_W * reach + ENGAGE_W * engage
                r["score"] = round(20 * total)
        if r["views"] is not None:
            seen[r["platform"]].append(r)
    return rows


def ranks(values):
    order = sorted(range(len(values)), key=lambda i: values[i])
    out = [0.0] * len(values)
    i = 0
    while i < len(order):
        j = i
        while j + 1 < len(order) and values[order[j + 1]] == values[order[i]]:
            j += 1
        for k in range(i, j + 1):
            out[order[k]] = (i + j) / 2  # ties share their mean rank
        i = j + 1
    return out


def spearman(pairs):
    if len(pairs) < MIN_PAIRS:
        return None
    a, b = ranks([x for x, _ in pairs]), ranks([y for _, y in pairs])
    ma, mb = sum(a) / len(a), sum(b) / len(b)
    cov = sum((x - ma) * (y - mb) for x, y in zip(a, b))
    sa = math.sqrt(sum((x - ma) ** 2 for x in a))
    sb = math.sqrt(sum((y - mb) ** 2 for y in b))
    return None if not sa or not sb else round(cov / (sa * sb), 2)


def times(value, usual):
    return "" if value is None or not usual else f" (×{value / usual:.1f} ของปกติ)"


def group(days, posts=None, root=None, now=None):
    """The posts published in the last `days`: (all rows, rows by post, scored as
    (score, id, parts), waiting, young). A post's score is the mean of its parts."""
    now = now or dt.datetime.now(dt.UTC)
    posts = read_posts() if posts is None else posts
    # a post of a trial job (prod score test, TEST=1) tested posting: not counted
    store = pathlib.Path(root) / "scores" if root else ps.STORE
    marks = ps.test_marks(store)
    records = ps.latest_by_job(
        ps.read_lines(store / "scores.jsonl")
    )  # TEST=1 kept there
    posts = [
        p
        for p in posts
        if not p.get("job")
        or not ps.is_test(str(p["job"]), marks, records.get(str(p["job"])), root)
    ]
    rows = post_rows(posts, root)
    recent = [r for r in rows if when(r["done"]) >= now - dt.timedelta(days=days)]
    by_post = {}
    for r in recent:
        by_post.setdefault(r["id"], []).append(r)
    scored, waiting, young = [], [], []
    for pid, parts in by_post.items():
        vals = [r["score"] for r in parts if r["score"] is not None]
        if vals:
            scored.append((round(sum(vals) / len(vals)), pid, parts))
        elif all(
            when(r["done"]) > now - dt.timedelta(hours=WINDOW_H[1])
            and r["check"] is None
            for r in parts
        ):
            young.append(parts)
        else:
            waiting.append(parts)
    return rows, by_post, scored, waiting, young


def post_summary(days=7, posts=None, root=None, now=None):
    """The posts of the last `days` as numbers, for the weekly table of every kind of work."""
    _rows, by_post, scored, waiting, young = group(days, posts, root, now)
    best = max(scored, key=lambda x: x[0]) if scored else None
    return {
        "posts": len(by_post),
        "scored": len(scored),
        "mean": round(sum(x[0] for x in scored) / len(scored)) if scored else None,
        "best": {"job": best[2][0]["job"], "score": best[0]} if best else None,
        "waiting": len(waiting),
        "young": len(young),
    }


def post_report(days=30, posts=None, root=None, now=None):
    """Thai lines: the posts published in the last `days`, best first."""
    rows, by_post, scored, waiting, young = group(days, posts, root, now)
    if not by_post:
        return [f"โพสต์ {days} วันล่าสุด: ยังไม่มีโพสต์ที่ลงแล้ว"]
    lines = [
        f"โพสต์ {days} วันล่าสุด: {len(by_post)} โพสต์ (เทียบตอนอายุราว 2 วัน กับโพสต์ก่อนหน้าบนช่องเดียวกัน)"
    ]
    for score, _pid, parts in sorted(scored, key=lambda x: -x[0]):
        lines.append(
            f"  {score:>3} {post_band(score)}  {when(parts[0]['done']).date()} {parts[0]['job']}"
        )
        for r in parts:
            name = SHORT.get(r["platform"], r["platform"])
            if r["views"] is None:
                lines.append(f"      {name}: ไม่มีตัวเลขช่วง 2 วันแรก")
                continue
            eng = (
                ""
                if r["engage"] is None
                else f" · มีส่วนร่วม {r['engage'] * 100:.1f}%{times(r['engage'], r['usual_engage'])}"
            )
            ai = "" if r["ai"] is None else f" · AI {r['ai']}"
            got = "-" if r["score"] is None else r["score"]
            lines.append(
                f"      {name} {got}: ดู {r['views']:,}{times(r['views'], r['usual_views'])}{eng}{ai}"
            )
    if waiting:
        lines.append(
            f"ยังเทียบไม่ได้ {len(waiting)} โพสต์ (ช่องนั้นมีโพสต์ก่อนหน้าไม่ถึง {MIN_EARLIER} หรือไม่มีตัวเลขช่วง 2 วันแรก):"
        )
        for parts in waiting[:5]:
            counts = ", ".join(
                f"{SHORT.get(r['platform'], r['platform'])} ดู {r['views']:,}" if r["views"] is not None
                else f"{SHORT.get(r['platform'], r['platform'])} -" for r in parts)  # fmt: skip
            lines.append(
                f"  {when(parts[0]['done']).date()} {parts[0]['job']}: {counts}"
            )
    if young:
        lines.append(f"ยังไม่ถึง 2 วัน {len(young)} โพสต์")
    # one pair per post (the mean of its parts, as shown above), not one per platform
    per_post = {}
    for r in rows:
        if r["ai"] is not None and r["score"] is not None:
            per_post.setdefault(r["id"], (r["ai"], []))[1].append(r["score"])
    pairs = [(ai, sum(v) / len(v)) for ai, v in per_post.values()]
    rho = spearman(pairs)
    if rho is not None:
        lines.append(
            f"คะแนน AI กับคนดูไปทางเดียวกันแค่ไหน: {rho:+.2f} (1 = ตรงกัน, 0 = ไม่เกี่ยวกัน, {len(pairs)} โพสต์)"
        )
    elif pairs:
        lines.append(f"เทียบคะแนน AI กับคนดู: มี {len(pairs)} โพสต์ ต้องมีอย่างน้อย {MIN_PAIRS}")
    return lines


# ---------------------------------------------------------------- posting gap

# The files prod post sends (prod-post FILE_RE): a job without them cannot be posted.
# (no platform takes a 9x16 picture: prod-post PLATFORMS)
POST_FILE = re.compile(
    r"^(?P<stem>.+)_(?:(9x16|1x1|4x5|16x9)\.mp4|(1x1|4x5|16x9)\.jpg)$"
)
LIVE = {"queued", "sending", "published"}  # a post that went out or will
GAP_DAYS = 7  # no post for this long: the report says so
READY_MIN = 75  # AI score a finished job needs to be offered as ready to post
READY_DAYS = 30  # only jobs whose files were made in this many days
READY_MOST = 3


def shot_of(job):
    """project/shot of project/shot/v001: a post of any version uses the shot."""
    return "/".join(str(job).split("/")[:2])


def postable(folder):
    """(when the job's postable files were made (the oldest), their sources
    (talk for talk_9x16.mp4) with those that have a video first, whether the
    first one has a video), or None when it has none on disk (not a social job,
    or cleaned off WSL by prod clean)."""
    try:
        found = [f for f in folder.iterdir() if POST_FILE.match(f.name)]
        times = [f.stat().st_mtime for f in found]
    except OSError:
        return None
    if not found:
        return None
    video = {POST_FILE.match(f.name)["stem"] for f in found if f.suffix == ".mp4"}
    stems = sorted(
        {POST_FILE.match(f.name)["stem"] for f in found},
        key=lambda s: (s not in video, s),
    )
    return min(times), stems, stems[0] in video


def posting_state(posts=None, root=None, now=None):
    """None while posting is regular. When nothing went out for GAP_DAYS or more
    (or ever): {"last": date or None, "idle_days": days or None, "ready": the best
    jobs no post has used yet that prod post can send as they are (AI READY_MIN+,
    files made in the last READY_DAYS, one per shot, test runs left out) as
    [{"job", "score", "tool"}]}."""
    now = now or dt.datetime.now(dt.UTC)
    posts = read_posts() if posts is None else posts
    store = pathlib.Path(root) / "scores" if root else ps.STORE
    marks = ps.test_marks(store)
    records = ps.latest_by_job(ps.read_lines(store / "scores.jsonl"))

    def real(job):
        return not ps.is_test(str(job), marks, records.get(str(job)), root)

    done = [
        when(t.get("done"))
        for p in posts
        if not p.get("job") or real(p["job"])
        for t in p.get("targets") or []
        if t.get("state") == "published"
    ]
    done = [d for d in done if d]
    last = max(done) if done else None
    if last and now - last < dt.timedelta(days=GAP_DAYS):
        return None
    # planned or sent; a post cancelled or failed everywhere leaves the job free
    used = {
        shot_of(p["job"])
        for p in posts
        if p.get("job") and any(t.get("state") in LIVE for t in p.get("targets") or [])
    }
    renders = pathlib.Path(root or ps.ROOT) / "renders"
    since = (now - dt.timedelta(days=READY_DAYS)).timestamp()
    best = {}
    for job, r in records.items():
        if not (r.get("ai") and (r.get("score") or 0) >= READY_MIN):
            continue
        shot = shot_of(job)
        if shot in used or not real(job):
            continue
        found = postable(renders / job)
        if found is None or found[0] < since:
            continue
        if shot not in best or r["score"] > best[shot][0]["score"]:
            best[shot] = (r, found[1], found[2])  # one per shot: its best version
    ready = sorted(best.values(), key=lambda x: -x[0]["score"])[:READY_MOST]
    return {
        "last": str(last.date()) if last else None,
        "idle_days": (now - last).days if last else None,
        "ready": [
            {
                "job": r["job"],
                "score": r["score"],
                "tool": r.get("tool"),
                "sources": stems,
                "video": video,
            }
            for r, stems, video in ready
        ],
    }


def posting_gap(posts=None, root=None, now=None):
    """posting_state as Thai lines (none while posting is regular)."""
    st = posting_state(posts, root, now)
    if not st:
        return []
    lines = [
        f"ไม่ได้โพสต์มา {st['idle_days']} วัน (ล่าสุด {st['last']})"
        if st["last"]
        else "ยังไม่เคยโพสต์งานผ่าน prod post"
    ]
    if st["ready"]:
        lines.append(f"งานที่พร้อมโพสต์ (AI ให้ {READY_MIN}+ ยังไม่เคยโพสต์):")
        for r in st["ready"]:
            pick = (
                f" --file {shlex.quote(r['sources'][0])}"
                if len(r["sources"]) > 1
                else ""
            )
            lines.append(
                f"  {r['score']:>3}  prod post {shlex.quote(r['job'])}{pick} --caption '...'"
            )
            if not r.get("video", True):
                lines.append(
                    "       (เป็นรูป: YouTube และ TikTok รับแต่วิดีโอ เลือกช่องด้วย --to เช่น ig,fb)"
                )
            if pick:
                lines.append(
                    f"       (มีหลายไฟล์ เลือกด้วย --file: {', '.join(r['sources'])})"
                )
        lines.append(
            "  ใส่ข้อความโพสต์ใน --caption (บรรทัดแรกเป็นชื่อคลิป YouTube) หรือ"
            " --posttext; prod post แสดงแผนเท่านั้น จะส่งจริงเมื่อใส่ --yes"
        )
    return lines
