"""prod-ai pre-production: from a client's notes to a plan, a storyboard and a shot list.

  brief       a creative brief from the client's notes (brief.txt): goal, audience, message,
              tone, what to make (with the prod tools and factories that make it), when, how
              to measure it, and the questions still to ask the client
  storyboard  a script (script.txt) split into shots, drawn as storyboard pages: each shot's
              framing as a sketch (or your own pictures), its action, words and sound
  shotlist    the same shots arranged for the shoot day: grouped by place and set-up, with
              cast, props, kit and the time each set-up takes, as a call sheet

The writing is done offline by the small language model prod ai posttext uses (Qwen3-4B,
4-bit, on the GPU). A pushed shots.csv skips it: storyboard and shotlist then run on the
CPU alone. Nothing is made up: what the notes do not say goes to the questions.
"""

import csv
import io
import json
import os
import pathlib
import re
import sys
import time

FIELDS = (
    "shot",
    "scene",
    "location",
    "seconds",
    "size",
    "angle",
    "move",
    "action",
    "dialogue",
    "text",
    "sound",
    "cast",
    "props",
)
SIZES = {
    "wide": 0.25,
    "full": 0.45,
    "medium": 0.62,
    "close": 0.9,
    "extreme": 1.4,
    "insert": 1.0,
    "ots": 0.62,
}
SIZE_TH = {"wide": "ภาพกว้าง", "full": "เต็มตัว", "medium": "ครึ่งตัว", "close": "ใกล้ (หน้า)", "extreme": "ใกล้มาก",
           "insert": "ภาพแทรก (ของ/มือ)", "ots": "ข้ามไหล่"}  # fmt: skip
MOVES = ("static", "pan", "tilt", "dolly", "handheld", "zoom", "gimbal", "drone")
ANGLES = ("eye", "high", "low", "top", "dutch")
SETUP_MIN = {
    "wide": 20,
    "full": 15,
    "medium": 12,
    "close": 10,
    "extreme": 10,
    "insert": 8,
    "ots": 12,
}


def fail(msg):
    sys.exit(msg)


def project_of(src):
    src = pathlib.Path(src)
    return src if src.is_dir() else src.parent


# ---------- shots ----------


def norm_size(raw):
    s = (raw or "").strip().lower().replace("-", " ").replace("_", " ")
    for key, words in (("extreme", ("extreme", "ecu", "macro")), ("insert", ("insert", "detail", "cutaway")),
                       ("ots", ("over", "ots")), ("close", ("close", "cu")), ("medium", ("medium", "mid", "ms")),
                       ("full", ("full", "fs")), ("wide", ("wide", "long", "ws", "establish", "ls"))):  # fmt: skip
        if any(w in s.split() or s.startswith(w) for w in words):
            return key
    return "medium"


def norm_choice(raw, allowed, default):
    s = (raw or "").strip().lower()
    return next((a for a in allowed if a in s), default)


def clean_shot(row, n):
    """A shot dict with every field, the enums normalised and the length a number."""
    shot = {k: str(row.get(k, "") or "").strip() for k in FIELDS}
    shot["shot"] = shot["shot"] or str(n)
    shot["scene"] = shot["scene"] or "1"
    shot["size"] = norm_size(shot["size"])
    shot["angle"] = norm_choice(shot["angle"], ANGLES, "eye")
    shot["move"] = norm_choice(shot["move"], MOVES, "static")
    try:
        secs = float(re.sub(r"[^\d.]", "", shot["seconds"]) or 0)
    except ValueError:
        secs = 0.0
    shot["seconds"] = f"{max(0.5, min(120.0, secs or 3.0)):g}"
    return shot


def read_shots_csv(text):
    rows = list(csv.DictReader(io.StringIO(text)))
    if not rows:
        raise ValueError("shots.csv has no rows")
    missing = {"action"} - set(rows[0])
    if missing:
        raise ValueError(
            f"shots.csv needs the columns {', '.join(FIELDS)} (at least action)"
        )
    return [clean_shot(r, i) for i, r in enumerate(rows, 1)]


def write_shots_csv(shots, dest):
    with open(
        dest, "w", newline="", encoding="utf-8-sig"
    ) as f:  # utf-8-sig: Excel reads Thai right
        w = csv.DictWriter(f, fieldnames=FIELDS)
        w.writeheader()
        for s in shots:
            w.writerow({k: s[k] for k in FIELDS})


SPLIT = """You are a film director's assistant. Split this script into shots for a {kind}.

Script:
{script}

Rules:
- Use only what the script says. Never add products, places, people, prices or claims it does not mention.
- One shot per camera set-up; a typical shot is 2-6 seconds. Keep the script's order.
- size is one of: wide, full, medium, close, extreme, insert, ots (over the shoulder).
- angle is one of: eye, high, low, top. move is one of: static, pan, tilt, dolly, handheld, zoom, gimbal.
- action says what we see, in {lang}. dialogue is the words spoken or the voice-over for that shot, copied from the
  script. text is words shown on screen. sound is music or effects. location, cast and props come from the script;
  leave a field empty when the script does not say.

Answer with JSON only:
{{"shots": [{{"scene": "1", "location": "...", "seconds": 3, "size": "wide", "angle": "eye", "move": "static",
"action": "...", "dialogue": "...", "text": "...", "sound": "...", "cast": "...", "props": "..."}}]}}"""


def shots_from_script(script, kind, lang):
    if len(script) > 9000:
        fail(
            f"script.txt is {len(script):,} characters: the model reads 9,000 at most. Split it into parts "
            "(a project each) or push a shots.csv"
        )
    from prod_posttext import ask, json_in, load_llm

    tok, model = load_llm()
    t0 = time.time()
    data = json_in(
        ask(
            tok,
            model,
            SPLIT.format(script=script, kind=kind, lang=lang),
            words=3500,
        )
    )
    rows = data.get("shots") if isinstance(data.get("shots"), list) else []
    if not rows:
        fail(
            "the language model gave no shots; try again, shorten the script, or push a shots.csv"
        )
    print(
        f"MODEL split the script into {len(rows)} shots in {time.time() - t0:.0f}s",
        flush=True,
    )
    return [
        clean_shot(r if isinstance(r, dict) else {}, i) for i, r in enumerate(rows, 1)
    ]


def load_shots(project, out):
    """Shots from shots.csv, else from script.txt through the language model (saved as shots.csv)."""
    if (project / "shots.csv").is_file():
        try:
            return read_shots_csv(
                (project / "shots.csv").read_text(encoding="utf-8-sig")
            ), "shots.csv"
        except ValueError as e:
            fail(str(e))
    if not (project / "script.txt").is_file():
        fail("push a script.txt (the script) or a shots.csv (the shots)")
    kind = os.environ.get("KIND", "short video").strip() or "short video"
    lang = {"th": "Thai", "en": "English"}.get(
        os.environ.get("TEXT_LANG", "th"), "Thai"
    )
    shots = shots_from_script(
        (project / "script.txt").read_text(encoding="utf-8-sig"), kind, lang
    )
    write_shots_csv(shots, out / "shots.csv")
    return shots, "script.txt"


# ---------- storyboard ----------


def sketch(size, angle, w, h, move):
    """A framing sketch: the frame, thirds, and a person (or a product box for insert) at the
    shot's size, seen from its angle; an arrow for the camera's move."""
    from PIL import Image, ImageDraw

    im = Image.new("RGB", (w, h), (250, 250, 248))
    d = ImageDraw.Draw(im)
    for k in (1, 2):
        d.line((w * k / 3, 0, w * k / 3, h), fill=(222, 222, 226))
        d.line((0, h * k / 3, w, h * k / 3), fill=(222, 222, 226))
    ink = (60, 60, 70)
    if size == "wide":
        d.line((0, h * 0.72, w, h * 0.72), fill=(190, 190, 196), width=2)  # the ground
    z = SIZES[size]
    if size == "insert":
        bw, bh = w * 0.3, h * 0.45
        d.rectangle(
            (w / 2 - bw / 2, h * 0.55 - bh / 2, w / 2 + bw / 2, h * 0.55 + bh / 2),
            outline=ink,
            width=3,
        )
        d.ellipse(
            (w * 0.2, h * 0.62, w * 0.34, h * 0.78), outline=ink, width=3
        )  # a hand
        return arrow(im, move)
    unit = h * z  # head size grows with the shot size
    head = unit * 0.22 if size != "extreme" else unit * 0.6
    cx = w * (0.38 if size == "ots" else 0.5)
    top = h * (0.18 if size in ("close", "extreme") else 0.25) - (
        head if size == "extreme" else 0
    )
    tilt = {"high": 0.85, "low": 1.15, "top": 0.7}.get(angle, 1.0)
    d.ellipse(
        (cx - head / 2, top, cx + head / 2, top + head * tilt), outline=ink, width=3
    )
    if size != "extreme":
        neck = top + head * tilt
        body_h = unit * 0.9
        d.line((cx, neck, cx, neck + body_h * 0.45), fill=ink, width=3)
        d.line(
            (cx - head * 0.9, neck + head * 0.3, cx + head * 0.9, neck + head * 0.3),
            fill=ink,
            width=3,
        )
        if size in ("wide", "full"):
            hip = neck + body_h * 0.45
            d.line((cx, hip, cx - head * 0.5, hip + body_h * 0.5), fill=ink, width=3)
            d.line((cx, hip, cx + head * 0.5, hip + body_h * 0.5), fill=ink, width=3)
    else:
        d.ellipse(
            (cx - head * 0.25, top + head * 0.35, cx - head * 0.1, top + head * 0.45),
            fill=ink,
        )
        d.ellipse(
            (cx + head * 0.1, top + head * 0.35, cx + head * 0.25, top + head * 0.45),
            fill=ink,
        )
    if size == "ots":
        d.ellipse(
            (w * 0.7, h * 0.35, w * 1.05, h * 0.95), fill=(200, 200, 206)
        )  # the shoulder in front
    return arrow(im, move)


def arrow(im, move):
    from PIL import ImageDraw

    if move in ("static", ""):
        return im
    d = ImageDraw.Draw(im)
    w, h = im.size
    c = (220, 70, 50)
    if move in ("pan", "dolly", "gimbal", "handheld", "drone"):
        d.line((w * 0.15, h * 0.9, w * 0.85, h * 0.9), fill=c, width=4)
        d.polygon(
            [(w * 0.85, h * 0.86), (w * 0.92, h * 0.9), (w * 0.85, h * 0.94)], fill=c
        )
    elif move == "tilt":
        d.line((w * 0.92, h * 0.8, w * 0.92, h * 0.2), fill=c, width=4)
        d.polygon(
            [(w * 0.89, h * 0.2), (w * 0.92, h * 0.12), (w * 0.95, h * 0.2)], fill=c
        )
    elif move == "zoom":
        for k in (0.08, 0.16):
            d.rectangle((w * k, h * k, w * (1 - k), h * (1 - k)), outline=c, width=3)
    return im


def storyboard(src, out):
    """Storyboard pages from script.txt (split into shots by the language model, on the GPU)
    or from a pushed shots.csv (columns shot, scene, location, seconds, size, angle, move,
    action, dialogue, text, sound, cast, props; the CPU alone).

    Each panel shows the shot's framing as a sketch (size, angle, an arrow for the camera's
    move), or a pushed picture named shot01.png, shot02.jpg ... for that shot.
    ASPECT=16:9   the frame shape (16:9, 9:16, 1:1, 4:5); PER_PAGE=6 panels a page (4, 6 or 9)
    KIND='short video'  what is being made (for the split); TEXT_LANG=th
    Output: storyboard.pdf (A4 landscape), storyboard_01.png ..., shots.csv (open it in
    Excel or Google Sheets and push it back to change the shots) and storyboard.txt."""
    from PIL import Image, ImageDraw

    from prod_design import Type, fit_into, mm, open_rgba, save_pdf

    out = pathlib.Path(out)
    project = project_of(src)
    shots, origin = load_shots(project, out)
    if origin == "shots.csv":
        write_shots_csv(shots, out / "shots.csv")
    aspect = os.environ.get("ASPECT", "16:9").strip() or "16:9"
    ratios = {"16:9": 16 / 9, "9:16": 9 / 16, "1:1": 1.0, "4:5": 0.8}
    if aspect not in ratios:
        fail(f"ASPECT must be one of {', '.join(ratios)}")
    per = int(os.environ.get("PER_PAGE", "6") or 6)
    if per not in (4, 6, 9):
        fail("PER_PAGE must be 4, 6 or 9")
    cols = {4: 2, 6: 3, 9: 3}[per]
    rows_ = per // cols
    T = Type()
    dpi = 150
    W, H = mm(297, dpi), mm(210, dpi)
    m = mm(10, dpi)
    cw = (W - 2 * m - (cols - 1) * mm(6, dpi)) / cols
    ch = (H - 2 * m - mm(10, dpi) - (rows_ - 1) * mm(5, dpi)) / rows_
    t0 = time.time()
    pages = []
    title = os.environ.get("TITLE", "").strip() or project.name
    total = sum(float(s["seconds"]) for s in shots)
    pics = {int(p.stem[4:]): p for p in project.iterdir()
            if re.fullmatch(r"shot\d+", p.stem.lower()) and p.suffix.lower() in (".png", ".jpg", ".jpeg", ".webp")}  # fmt: skip
    for start in range(0, len(shots), per):
        im = Image.new("RGB", (W, H), (255, 255, 255))
        T.block(ImageDraw.Draw(im), m, m, f"{title}  ·  storyboard  ·  {len(shots)} shots, {total:.0f} s  ·  {start // per + 1}/{(len(shots) - 1) // per + 1}",
                mm(4, dpi), W - 2 * m, (40, 40, 46), bold=True)  # fmt: skip
        for j, s in enumerate(shots[start : start + per]):
            r, c = divmod(j, cols)
            px = round(m + c * (cw + mm(6, dpi)))
            py = round(m + mm(10, dpi) + r * (ch + mm(5, dpi)))
            panel = Image.new("RGB", (round(cw), round(ch)), (255, 255, 255))
            d = ImageDraw.Draw(panel)
            x, y = 0, 0
            fh = round(min(ch * 0.58, cw / ratios[aspect]))
            fw = round(fh * ratios[aspect])
            key = int(s["shot"]) if s["shot"].isdigit() else None
            if key in pics:
                frame = fit_into(open_rgba(pics[key]).convert("RGB"), fw, fh)
            else:
                frame = sketch(s["size"], s["angle"], fw, fh, s["move"])
            panel.paste(frame, (x, y))
            d.rectangle((x, y, x + fw - 1, y + fh - 1), outline=(80, 80, 90), width=2)
            head = f"{s['shot']}  ·  {SIZE_TH[s['size']]}  ·  {s['seconds']} s" + (
                f"  ·  {s['move']}" if s["move"] != "static" else ""
            )
            ty = T.block(
                d,
                x,
                y + fh + mm(1.2, dpi),
                head,
                mm(3, dpi),
                cw,
                (200, 60, 45),
                bold=True,
            )
            for label, key2 in (
                ("", "action"),
                ("พูด: ", "dialogue"),
                ("ข้อความ: ", "text"),
                ("เสียง: ", "sound"),
            ):
                if s[key2]:
                    ty = T.block(
                        d,
                        x,
                        ty,
                        label + s[key2],
                        mm(2.6, dpi),
                        cw,
                        (50, 50, 56),
                        most=2,
                    )
            if ty > panel.height:  # more than the panel holds: say so where it is cut
                mark = "… (ต่อใน shots.csv)"
                face = T.face(mm(2.4, dpi))
                mw = face.width(mark) + mm(2, dpi)
                d.rectangle(
                    (
                        panel.width - mw,
                        panel.height - mm(4, dpi),
                        panel.width,
                        panel.height,
                    ),
                    fill=(255, 255, 255),
                )
                face.draw(
                    d,
                    panel.width - mw + mm(1, dpi),
                    panel.height - mm(1, dpi),
                    mark,
                    (200, 60, 45, 255),
                )
            im.paste(panel, (px, py))
        pages.append(im)
    for i, p in enumerate(pages, 1):
        p.save(out / f"storyboard_{i:02d}.png")
    save_pdf(pages, out / "storyboard.pdf", dpi=dpi)
    rows = [
        f"{s['shot']}\t{s['seconds']}s\t{s['size']}\t{s['action']}\t{s['dialogue']}"
        for s in shots
    ]
    (out / "storyboard.txt").write_text(
        f"from {origin}; {len(shots)} shots, {total:.0f} s\n" + "\n".join(rows) + "\n",
        encoding="utf-8",
    )
    print(f"storyboard: {len(shots)} shots ({total:.0f} s) from {origin} on {len(pages)} page(s) -> storyboard.pdf, shots.csv "
          f"in {time.time() - t0:.0f}s", flush=True)  # fmt: skip


# ---------- shotlist ----------


def setups(shots):
    """Shots grouped for the shoot: by location, then set-up (size, angle, move), in the order a
    crew would work: wide first in each place, then closer. [(location, [(setup key, [shots])])]."""
    places = {}
    for s in shots:
        places.setdefault(s["location"] or "(ไม่ระบุสถานที่)", []).append(s)
    order = list(SIZES)
    out = []
    for loc, group in places.items():
        by = {}
        for s in group:
            by.setdefault((s["size"], s["angle"], s["move"]), []).append(s)
        keys = sorted(by, key=lambda k: (order.index(k[0]), k[1], k[2]))
        out.append((loc, [(k, by[k]) for k in keys]))
    return out


def shotlist(src, out):
    """The shots arranged for the shoot day, from shots.csv (or script.txt through the language
    model): grouped by place and set-up (wide shots first, then closer, so lights and camera
    move as little as possible), each set-up with its shots, cast, props and kit, and a time
    for each (set-up minutes plus takes: TAKES=3).

    START=09:00   when the shoot starts (the times in the call sheet follow it)
    Output: shotlist.csv (the shooting order), callsheet.html (print it or send it to the
    crew) and shotlist.txt."""
    out = pathlib.Path(out)
    project = project_of(src)
    shots, origin = load_shots(project, out)
    takes = int(os.environ.get("TAKES", "3") or 3)
    start = os.environ.get("START", "09:00").strip() or "09:00"
    m = re.fullmatch(r"(\d{1,2}):(\d{2})", start)
    if not m:
        fail("START must be HH:MM")
    clock = int(m.group(1)) * 60 + int(m.group(2))
    t0 = time.time()
    plan = setups(shots)
    kit = {
        "dolly": "ราง/dolly",
        "gimbal": "gimbal",
        "drone": "โดรน",
        "handheld": "ถือมือ",
        "zoom": "เลนส์ซูม",
    }
    rows, html_rows, n = [], [], 0
    for loc, groups in plan:
        html_rows.append(f'<tr class="loc"><td colspan="7">{esc(loc)}</td></tr>')
        for (size, angle, move), group in groups:
            n += 1
            minutes = (
                SETUP_MIN[size]
                + sum(float(s["seconds"]) for s in group) * takes / 60 * 4
            )  # each take with a reset
            cast = ", ".join(
                sorted(
                    {
                        c.strip()
                        for s in group
                        for c in s["cast"].split(",")
                        if c.strip()
                    }
                )
            )
            props = ", ".join(
                sorted(
                    {
                        p.strip()
                        for s in group
                        for p in s["props"].split(",")
                        if p.strip()
                    }
                )
            )
            need = kit.get(move, "ขาตั้ง")
            at = f"{clock // 60:02d}:{clock % 60:02d}"
            shot_ids = ", ".join(s["shot"] for s in group)
            rows.append({"setup": n, "time": at, "location": loc, "size": size, "angle": angle, "move": move,
                         "shots": shot_ids, "cast": cast, "props": props, "kit": need, "minutes": round(minutes)})  # fmt: skip
            what = "; ".join(s["action"] for s in group if s["action"])
            html_rows.append(f"<tr><td>{at}</td><td>{n}</td><td>{esc(SIZE_TH[size])}<br><small>{angle}, {move}</small></td>"
                             f"<td>{esc(shot_ids)}</td><td>{esc(what)}</td><td>{esc(cast)}<br><small>{esc(props)}</small></td>"
                             f"<td>{esc(need)}<br><small>{round(minutes)} นาที</small></td></tr>")  # fmt: skip
            clock += round(minutes)
    end = f"{clock // 60:02d}:{clock % 60:02d}"
    with open(out / "shotlist.csv", "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    title = os.environ.get("TITLE", "").strip() or project.name
    html = f"""<!doctype html><html lang="th"><head><meta charset="utf-8"><title>{esc(title)} call sheet</title>
<style>body{{font-family:Sarabun,Kanit,sans-serif;margin:24px;color:#222}}h1{{margin:0 0 4px}}table{{border-collapse:collapse;width:100%}}
td,th{{border:1px solid #ccc;padding:6px 8px;vertical-align:top;text-align:left}}th{{background:#f2f2f2}}
tr.loc td{{background:#222;color:#fff;font-weight:bold}}small{{color:#666}}@media print{{body{{margin:8mm}}}}</style></head><body>
<h1>{esc(title)}</h1><p>เริ่ม {start} · เสร็จราว {end} · {len(shots)} ช็อต, {n} set-up · เวลาเผื่อถ่ายซ้ำ {takes} เทค</p>
<table><tr><th>เวลา</th><th>set-up</th><th>ขนาดภาพ</th><th>ช็อต</th><th>ภาพที่ถ่าย</th><th>นักแสดง / ของ</th><th>อุปกรณ์</th></tr>
{''.join(html_rows)}</table></body></html>
"""  # fmt: skip
    (out / "callsheet.html").write_text(html, encoding="utf-8")
    lines = [
        f"{r['time']}  set-up {r['setup']}: {r['location']}, {r['size']} ({r['angle']}, {r['move']}) shots {r['shots']}"
        for r in rows
    ]
    (out / "shotlist.txt").write_text(
        f"from {origin}; {start} to {end}\n" + "\n".join(lines) + "\n", encoding="utf-8"
    )
    print(f"shotlist: {len(shots)} shots in {n} set-ups at {len(plan)} place(s), {start} to {end} -> shotlist.csv, "
          f"callsheet.html in {time.time() - t0:.0f}s", flush=True)  # fmt: skip


def esc(s):
    from html import escape

    return escape(str(s))


# ---------- brief ----------

BRIEF = """You are a creative producer at a small Thai production studio. From the client's notes below, write a creative brief.

Client's notes:
{notes}

The studio's tools (name: what it makes):
{tools}

Rules:
- Use only facts in the notes. Never invent prices, dates, numbers, names, claims or results. Where the notes do not
  say something the work needs (budget, deadline, audience, sizes, brand colours, approvals ...), add it to "questions".
- Write in {lang}, plain and short.
- "deliverables": each thing to make, with the tool or factory name from the list above that makes it (exactly as
  written there), how many, and the sizes or platforms.
- "timeline": steps in order with who does them; give a date only when the notes give one.
- "metrics": how the client will know it worked (only kinds of numbers, no made-up targets).

Answer with JSON only:
{{"title": "...", "objective": "...", "audience": "...", "message": "...", "tone": "...",
"deliverables": [{{"item": "...", "tool": "...", "count": "...", "formats": "..."}}],
"channels": ["..."], "timeline": [{{"step": "...", "who": "...", "when": "..."}}],
"metrics": ["..."], "risks": ["..."], "questions": ["..."]}}"""


def tool_menu():
    import prod_factory
    import prod_tools

    rows = [f"factory {k}: {v['does']}" for k, v in prod_factory.FACTORIES.items()]
    rows += [
        f"{e['name']}: {e['does']}"
        for e in prod_tools.registry()
        if e.get("runs") != "cloud"
    ]
    names = set(prod_factory.FACTORIES) | {e["name"] for e in prod_tools.registry()}
    return "\n".join(rows), names


def brief_md(b, names):
    """The brief as Markdown; tools the model named that do not exist are marked."""

    def items(key):
        v = b.get(key) or []
        return v if isinstance(v, list) else [v]

    out = [f"# {b.get('title') or 'Creative brief'}", ""]
    for key, label in (
        ("objective", "เป้าหมาย"),
        ("audience", "กลุ่มเป้าหมาย"),
        ("message", "สารหลัก"),
        ("tone", "น้ำเสียง"),
    ):
        if b.get(key):
            out += [f"## {label}", str(b[key]), ""]
    if items("deliverables"):
        out += [
            "## สิ่งที่ต้องส่งมอบ",
            "",
            "| งาน | เครื่องมือ | จำนวน | ขนาด / แพลตฟอร์ม |",
            "|---|---|---|---|",
        ]
        for d in items("deliverables"):
            if not isinstance(d, dict):
                continue
            tool = str(d.get("tool", "")).replace("factory ", "").strip()
            known = tool in names
            cmd = (
                f"`prod factory {tool}`"
                if known and tool in factory_names()
                else (f"`prod ai {tool}`" if known else f"{tool} (ไม่มีในระบบ: ทำมือ)")
            )
            out.append(
                f"| {d.get('item', '')} | {cmd} | {d.get('count', '')} | {d.get('formats', '')} |"
            )
        out.append("")
    if items("channels"):
        out += ["## ช่องทาง", *[f"- {c}" for c in items("channels")], ""]
    if items("timeline"):
        out += ["## ลำดับงาน", ""]
        for i, t in enumerate(items("timeline"), 1):
            if isinstance(t, dict):
                when = f" ({t['when']})" if t.get("when") else ""
                who = f" — {t['who']}" if t.get("who") else ""
                out.append(f"{i}. {t.get('step', '')}{who}{when}")
        out.append("")
    for key, label in (
        ("metrics", "วัดผลอย่างไร"),
        ("risks", "ความเสี่ยง"),
        ("questions", "คำถามที่ต้องถามลูกค้าก่อนเริ่ม"),
    ):
        if items(key):
            out += [f"## {label}", *[f"- {q}" for q in items(key)], ""]
    return "\n".join(out)


def factory_names():
    import prod_factory

    return set(prod_factory.FACTORIES)


def brief(src, out):
    """A creative brief from a pushed brief.txt: the client's notes, any words (what they sell,
    who to, what they want made, by when, budget, channels). The language model (offline, GPU)
    writes the goal, audience, key message, tone, the things to make with the prod tool or
    factory that makes each, the channels, the order of work, how to measure it, the risks and
    the questions still to ask the client. It does not make up facts.
    TEXT_LANG=th
    Output: brief.md (open it in any editor), brief.json and plan.txt (the prod commands)."""
    out = pathlib.Path(out)
    project = project_of(src)
    spec = project / "brief.txt"
    if not spec.is_file():
        fail("brief: push a brief.txt with the client's notes")
    notes = spec.read_text(encoding="utf-8-sig").strip()
    if len(notes) < 20:
        fail("brief.txt is too short to plan from")
    if len(notes) > 6000:
        fail(
            f"brief.txt is {len(notes):,} characters: the model reads 6,000 at most; keep the facts that matter"
        )
    lang = {"th": "Thai", "en": "English"}.get(
        os.environ.get("TEXT_LANG", "th"), "Thai"
    )
    menu, names = tool_menu()
    from prod_posttext import ask, json_in, load_llm

    t0 = time.time()
    tok, model = load_llm()
    b = json_in(
        ask(
            tok,
            model,
            BRIEF.format(notes=notes, tools=menu, lang=lang),
            words=2500,
        )
    )
    if not b:
        fail("the language model gave no brief; try again or add more to brief.txt")
    (out / "brief.json").write_text(
        json.dumps(b, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    (out / "brief.md").write_text(brief_md(b, names), encoding="utf-8")
    plan = {}  # one line a command, with everything it makes
    for d in b.get("deliverables") or []:
        if isinstance(d, dict):
            tool = str(d.get("tool", "")).replace("factory ", "").strip()
            if tool in factory_names():
                plan.setdefault(f"prod factory {tool} <project>", []).append(
                    str(d.get("item", ""))
                )
            elif tool in names:
                plan.setdefault(f"prod ai {tool} <project>", []).append(
                    str(d.get("item", ""))
                )
    (out / "plan.txt").write_text(
        "".join(f"{cmd}    # {'; '.join(items)}\n" for cmd, items in plan.items())
        if plan
        else "(no prod tool fits; see brief.md)\n",
        encoding="utf-8",
    )
    q = len(b.get("questions") or [])
    print(f"brief: {len(b.get('deliverables') or [])} deliverables, {len(plan)} prod command(s), {q} question(s) for the client "
          f"-> brief.md, plan.txt in {time.time() - t0:.0f}s", flush=True)  # fmt: skip
