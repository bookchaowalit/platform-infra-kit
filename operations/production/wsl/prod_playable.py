"""prod-ai playable: a small game from product pictures (PixiJS), for a playable ad or a page.
Free, on the CPU.

  KIND=catch   move the basket (finger, mouse, arrow keys) and catch the products in time
  KIND=match   turn the cards and find the pairs (2 to 8 pictures)

The result is one HTML file with everything inside: ad networks do not let a playable load
anything. The button calls the network's own exit (Google ExitApi, Meta FbPlayableAd, MRAID) or
opens URL. A clip of the game playing itself comes with it.
"""

import os
import pathlib
import re
import tempfile
import zipfile

import prod_webkit as wk
from prod_web import fail, pictures

MOST = 2 * 1024 * 1024  # bytes: Meta takes one HTML file up to 2 MB, Google 5 MB zipped
SIZES = {"9:16": (720, 1280), "1:1": (1080, 1080), "16:9": (1280, 720)}
HOW = {
    "catch": "เลื่อนตะกร้ารับสินค้าให้ครบก่อนหมดเวลา",
    "match": "เปิดการ์ดหาภาพที่เหมือนกันให้ครบ",
}

PAGE = """<!doctype html><html lang="th"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>@TITLE@</title>@TAG@<link rel="icon" href="data:,"><style>
* { box-sizing: border-box; } html, body { height: 100%; } body { margin: 0; overflow: hidden; background: @BG@; color: @INK@; font-family: @FONT@; line-height: 1.5; }
#stage { position: fixed; inset: 0; touch-action: none; user-select: none; -webkit-user-select: none; } #stage canvas { display: block; }
#bar { position: fixed; top: 0; left: 0; right: 0; display: flex; justify-content: space-between; padding: 16px 20px; font-size: 1.25rem; font-weight: 600; font-variant-numeric: tabular-nums; pointer-events: none; z-index: 1; } #bar span { padding: 2px 12px; border-radius: 999px; background: color-mix(in srgb, @BG@ 85%, transparent); }
.card { position: fixed; inset: 0; display: grid; place-content: center; place-content: safe center; justify-items: center; gap: 16px; padding: 24px; overflow-y: auto; text-align: center; background: color-mix(in srgb, @BG@ 95%, transparent); }
h1, h2, p { margin: 0; } h1, h2 { font-size: clamp(1.6rem, 7vw, 2.6rem); line-height: 1.3; text-wrap: balance; } .card p { font-size: 1.1rem; max-width: 32ch; } .card img { width: min(36vw, 180px); height: min(36vw, 180px); object-fit: contain; }
button { font: inherit; min-height: 48px; padding: 10px 32px; border-radius: 999px; border: 2px solid @ACCENT@; background: @ACCENT@; color: @ON@; cursor: pointer; } #again { background: transparent; color: @INK@; } button:focus-visible { outline: 3px solid @INK@; outline-offset: 3px; } button:disabled { opacity: .5; }
@media (max-height: 480px) { .card { gap: 8px; padding: 12px 24px; } .card img { width: 22vh; height: 22vh; } h1, h2 { font-size: 1.5rem; } .card p { font-size: 1rem; } #end { grid-template-columns: auto auto; column-gap: 16px; } #end > :not(button) { grid-column: 1 / -1; } } @media (max-height: 300px) { .card img { display: none; } }
[data-at=start] #end, [data-at=start] #bar, [data-at=play] .card, [data-at=end] #hello, [data-at=end] #bar { display: none; }
</style></head><body data-at="start"><div id="stage"></div>
<div id="bar"><span aria-label="คะแนน" id="score"></span><span aria-label="เวลาที่เหลือ" id="time"></span></div>
<div class="card" id="hello"><img src="@FIRST@" alt=""><h1>@TITLE@</h1><p>@HOW@</p><button id="start" disabled>เริ่มเล่น</button></div>
<div class="card" id="end" role="status" data-won="@WON@" data-lost="@LOST@"><img src="@FIRST@" alt=""><h2 id="result">@TITLE@</h2><p id="points"></p><button id="buy">@CTA@</button><button id="again">เล่นอีกครั้ง</button></div>
<script>window.GAME = @GAME@;
if (location.search.includes('record=')) addEventListener('error', (e) => fetch('/fail', { method: 'POST', body: e.message || 'error' }));</script>
<script>@APP@</script></body></html>
"""


def catchable(seconds):
    """How many products reach the basket in time: the schedule of catching() in playable.js,
    over the longest way down."""
    step, wait, falling, count = 1 / 30, 0.0, [], 0
    for n in range(int(seconds / step)):
        gone = n * step / seconds
        wait -= step
        if wait <= 0:
            wait = 0.95 - gone * 0.4
            falling.append(0.0)
        falling = [y + (0.32 + gone * 0.3) * step for y in falling]
        count += sum(y >= 1 for y in falling)
        falling = [y for y in falling if y < 1]
    return count


def build(game, words, first, app, tag=""):
    from prod_web3d import ink

    parts = {k: wk.esc(v) for k, v in words.items()}
    return wk.fill(PAGE, **parts, TAG=tag, FIRST=first, BG=game["bg"], INK=ink(game["bg"]), ACCENT=game["accent"],
                   ON=ink(game["accent"]), FONT=wk.FONT_STACK, GAME=wk.for_script(game),
                   APP=re.sub(r"</(script)", r"<\\/\1", app, flags=re.IGNORECASE))  # fmt: skip


def playable(src, out):
    """A game from the pushed product pictures. KIND=catch|match, TITLE, CTA='ดูสินค้า',
    URL=https://.., TIME=20 (seconds), GOAL=10 (products to catch), ACCENT, BG=#rrggbb,
    ASPECT=9:16|1:1|16:9 and VIDEO=0 are the clip's."""
    import prod_3d as p3
    from prod_web3d import FPS, capture

    src, out = pathlib.Path(src), pathlib.Path(out)
    env = {k: os.environ.get(k, "").strip() for k in ("KIND", "TITLE", "CTA", "URL", "BG", "ASPECT", "WON", "LOST")}  # fmt: skip
    kind = env["KIND"] or "catch"
    if kind not in HOW:
        fail(f"KIND must be catch or match: {kind}")
    files = [f for f in pictures(src) if f.stem.lower() != "logo"]
    if kind == "match" and not 2 <= len(files) <= 8:
        fail(f"KIND=match needs 2 to 8 pictures, there are {len(files)}")
    if not files:
        fail(
            "push product pictures (a cut-out .png looks best; prod ai rmbg makes one)"
        )
    if len(files) > 12:
        print(f"{len(files)} pictures: the first 12 are used")
    files = files[:12]
    url, _ = wk.button(env["URL"])
    aspect = env["ASPECT"] or "9:16"
    if aspect not in SIZES:
        fail(f"ASPECT must be one of {', '.join(SIZES)}: {aspect}")
    film = os.environ.get("VIDEO", "1").strip() != "0"
    seconds = p3.env_num("TIME", 20 if kind == "catch" else 45, 5, 120, int)
    if kind == "match" and seconds < 2 * len(files):
        fail(f"TIME={seconds} is too short for {len(files)} pairs: at least {2 * len(files)} seconds")  # fmt: skip
    small = [wk.data_uri(wk.small_picture(f, 320)[0]) for f in files]
    game = {
        "kind": kind, "pictures": small, "time": seconds,
        "goal": p3.env_num("GOAL", 10, 1, 60, int), "link": url,
        "accent": wk.accent(src), "bg": wk.colour(env["BG"] or "#f5f3ef", "BG"),
    }  # fmt: skip
    most = int(catchable(seconds) * 0.8)  # a player misses some
    if kind == "catch" and game["goal"] > most:
        fail(f"GOAL={game['goal']} is too many for TIME={seconds} seconds: at most {most}")  # fmt: skip
    words = {
        "TITLE": env["TITLE"] or ("รับให้ครบ" if kind == "catch" else "จับคู่ให้ครบ"),
        "HOW": HOW[kind],
        "CTA": env["CTA"] or "ดูสินค้า",
        "WON": env["WON"] or "เก่งมาก ครบแล้ว",
        "LOST": env["LOST"] or "หมดเวลาแล้ว",
    }
    name = f"playable_{kind}"
    with tempfile.TemporaryDirectory() as tmp:
        tmp = pathlib.Path(tmp)
        wk.bundle("playable.js", tmp / "app.js")
        app = (tmp / "app.js").read_text(encoding="utf-8")
        app = re.sub(r"/\*! For license.*?\*/\s*$", "", app)
        legal = (tmp / "app.js.LEGAL.txt").read_text(encoding="utf-8")
        app = f"/*!\n{legal.replace('*/', '* /')}*/\n{app}"  # the licences stay with the file
        page = build(game, words, small[0], app)
        dest = out / f"{name}.html"
        dest.write_text(page, encoding="utf-8")
        (out / "LICENSES.txt").write_text(legal, encoding="utf-8")
        if dest.stat().st_size > MOST:
            fail(f"{dest.name} is {dest.stat().st_size / 1e6:.1f} MB, over the 2 MB that Meta takes: push fewer pictures")  # fmt: skip
        # Google Ads: index.html with its exit script, in a zip
        exit_api = '<meta name="ad.orientation" content="portrait,landscape"><script src="https://tpc.googlesyndication.com/pagead/gadgets/html5/api/exitapi.js"></script>'
        with zipfile.ZipFile(out / f"{name}_google.zip", "w", zipfile.ZIP_DEFLATED) as z:  # fmt: skip
            z.writestr("index.html", build(game, words, small[0], app, exit_api))
        if film:
            w, h = SIZES[aspect]
            site, shots = tmp / "site", tmp / "f"
            site.mkdir()
            shots.mkdir()
            (site / "index.html").write_text(page, encoding="utf-8")
            problem = capture(site, shots, 8 * FPS, w, h)
            if problem:
                fail(f"the game did not draw: {problem}")
            p3.video(shots, out / f"{name}.mp4", FPS)
    print(
        f"{dest.name}: {kind}, {len(files)} picture(s), {dest.stat().st_size / 1024:.0f} KB in one file"
    )
