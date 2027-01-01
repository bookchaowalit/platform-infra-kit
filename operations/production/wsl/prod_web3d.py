"""prod-ai web3d: an interactive 3D web page per model (Three.js, GSAP), and the same camera
move as a video. Free, on the CPU.

The page: the model turns by itself and by dragging; with web3d.txt the camera flies from view
to view as the reader scrolls, one section of words at a time. Everything the page needs is in
its folder (no CDN), so it can go on any web host. The clip is the page's own canvas, drawn
frame by frame in the headless Chromium, so it does not drop frames on a slow machine.

web3d.txt (optional):
  title: Red jar            the browser tab
  bg: #f2efe9               the page's colour (the words turn dark or light by themselves)
  # A heading               a section; the lines under it are its text
  view: front               front, back, left, right, top, 3/4, or yaw,pitch,zoom (40,15,1.6)
"""

import hashlib
import html
import http.server
import io
import json
import os
import pathlib
import re
import shutil
import subprocess
import tarfile
import tempfile
import threading
import time
import urllib.parse
import urllib.request
import zipfile

from prod_web import FONT_STACK, chrome, fail

THREE, GSAP = "0.188.0", "3.15.1"
# package, version, sha256 of the npm archive, files taken from it
HERE = pathlib.Path(__file__).resolve().parent
LIBS = [
    (
        "three",
        THREE,
        "6a831e501974e52888e996ef7f02dd6e4d964e469717f3171249a14049d8b8d9",
        [
            "LICENSE",
            "build/three.module.js",
            "build/three.core.js",
            "examples/jsm/loaders/GLTFLoader.js",
            "examples/jsm/loaders/DRACOLoader.js",
            "examples/jsm/environments/RoomEnvironment.js",
            "examples/jsm/utils/BufferGeometryUtils.js",
            "examples/jsm/utils/SkeletonUtils.js",
            "examples/jsm/libs/draco/gltf/draco_wasm_wrapper.js",
            "examples/jsm/libs/draco/gltf/draco_decoder.wasm",
        ],
    ),
    (
        "gsap",
        GSAP,
        "c70a3bcf656015f32b4f6456e686034564c90d64280db535cfbd84de4497d988",
        ["dist/gsap.min.js"],
    ),
]
CACHE = pathlib.Path.home() / ".cache/prod/web3d"
VIEWS = {  # yaw and pitch in degrees, zoom
    "front": (0, 8, 1.0),
    "3/4": (35, 15, 1.0),
    "right": (90, 8, 1.0),
    "back": (180, 8, 1.0),
    "left": (-90, 8, 1.0),
    "top": (20, 65, 1.0),
}
SIZES = {
    "16:9": (1920, 1080),
    "1:1": (1080, 1080),
    "4:5": (1080, 1350),
    "9:16": (1080, 1920),
}
FPS = 30
STALL = 60  # seconds without a new frame before the recording is given up

PAGE = """<!doctype html><html lang="th"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>@TITLE@</title><link rel="icon" href="data:,"><style>
* { box-sizing: border-box; } html { background: @BG@; } body { margin: 0; font-family: @FONT@; color: @INK@; }
#stage { position: fixed; inset: 0; height: 100vh; height: 100lvh; } #stage canvas { display: block; }
#poster { position: absolute; inset: 0; width: 100%; height: 100%; object-fit: contain; }
main { position: relative; pointer-events: none; }
section { min-height: 100vh; min-height: 100lvh; display: flex; align-items: center; padding: 6vw; }
section > div { max-width: 26rem; pointer-events: auto; } h1, h2 { line-height: 1.25; margin: 0 0 .5em; text-wrap: balance; }
h1 { font-size: clamp(2rem, 5vw, 3.5rem); } h2 { font-size: clamp(1.6rem, 3.6vw, 2.5rem); } p { font-size: 1.1rem; line-height: 1.7; margin: 0 0 1em; }
.buy { display: inline-block; padding: 14px 26px; border-radius: 999px; background: @INK@; color: @BG@; text-decoration: none; }
.buy:focus-visible { outline: 3px solid @INK@; outline-offset: 3px; }
@media (max-width: 900px) { section { align-items: flex-end; padding: 24px 24px 40px; } section > div { max-width: none; margin: 0 -12px; padding: 12px; border-radius: 12px; background: color-mix(in srgb, @BG@ 85%, transparent); } }
.record main { display: none; }
</style><script type="importmap">{"imports":{"three":"./lib/three/build/three.module.js"}}</script></head><body>
<div id="stage">@POSTER@</div><main>
@SECTIONS@
</main><script>window.SCENE = @SCENE@;</script>
<script>if (location.search.includes('record=')) addEventListener('error', (e) => e.target.tagName !== 'IMG' && fetch('/fail', { method: 'POST', body: e.message || 'did not load: ' + e.target.src }), true);</script>
<script src="lib/gsap/dist/gsap.min.js"></script>
<script type="module" src="scene.js"></script></body></html>
"""

SCENE_JS = """// Made by prod ai web3d. Three.js draws the model, GSAP moves the camera with the scroll.
// Change the views in index.html (window.SCENE.views: yaw, pitch, zoom).
import * as THREE from 'three';
import { GLTFLoader } from './lib/three/examples/jsm/loaders/GLTFLoader.js';
import { DRACOLoader } from './lib/three/examples/jsm/loaders/DRACOLoader.js';
import { RoomEnvironment } from './lib/three/examples/jsm/environments/RoomEnvironment.js';

const { views, bg } = window.SCENE;
const stage = document.getElementById('stage');
const calm = matchMedia('(prefers-reduced-motion: reduce)').matches;
const record = new URLSearchParams(location.search).get('record');

async function start() {
  const renderer = new THREE.WebGLRenderer({ antialias: true });
  renderer.toneMapping = THREE.ACESFilmicToneMapping;
  const scene = new THREE.Scene();
  scene.background = new THREE.Color(bg);
  const pmrem = new THREE.PMREMGenerator(renderer);
  scene.environment = pmrem.fromScene(new RoomEnvironment(), 0.04).texture;
  const key = new THREE.DirectionalLight(0xffffff, 1.5);
  key.position.set(3, 5, 4);
  scene.add(key);

  const draco = new DRACOLoader().setDecoderPath('./lib/three/examples/jsm/libs/draco/gltf/');
  const gltf = await new GLTFLoader().setDRACOLoader(draco).loadAsync('model.glb');
  const box = new THREE.Box3().setFromObject(gltf.scene);
  const radius = box.getSize(new THREE.Vector3()).length() / 2 || 1;
  const model = new THREE.Group();
  gltf.scene.position.sub(box.getCenter(new THREE.Vector3()));
  model.add(gltf.scene);
  model.scale.setScalar(1 / radius); // every model fits a ball of radius 1
  scene.add(model);
  const mixer = gltf.animations.length ? new THREE.AnimationMixer(gltf.scene) : null;
  if (mixer) mixer.clipAction(gltf.animations[0]).play();

  const camera = new THREE.PerspectiveCamera(30, 1, 0.01, 100);
  const shot = { yaw: views[0][0], pitch: views[0][1], zoom: views[0][2] };
  let spin = 0, across = 1, up = 1; // the share of the screen the model has

  function size(w, h, ratio, beside) {
    across = beside && w > 900 ? 0.64 : 1;
    up = beside && w <= 900 ? 0.66 : 1;
    renderer.setPixelRatio(ratio);
    renderer.setSize(w, h);
    camera.aspect = w / h;
    // room for the words: the model moves right on a wide screen, up on a phone
    if (!beside) camera.clearViewOffset();
    else if (w > 900) camera.setViewOffset(w, h, -w * 0.18, 0, w, h);
    else camera.setViewOffset(w, h, 0, h * 0.17, w, h);
    camera.updateProjectionMatrix();
  }
  function draw() {
    const tan = Math.tan(THREE.MathUtils.degToRad(camera.fov / 2));
    const narrow = Math.atan(tan * Math.min(up, camera.aspect * across));
    const far = Math.max(1.12 / Math.sin(narrow) / shot.zoom, 1.05); // never inside the model
    const yaw = THREE.MathUtils.degToRad(shot.yaw), pitch = THREE.MathUtils.degToRad(shot.pitch);
    camera.position.set(Math.sin(yaw) * Math.cos(pitch), Math.sin(pitch), Math.cos(yaw) * Math.cos(pitch)).multiplyScalar(far);
    camera.lookAt(0, 0, 0);
    model.rotation.y = THREE.MathUtils.degToRad(spin);
    renderer.render(scene, camera);
  }
  const move = gsap.timeline({ paused: true });
  views.slice(1).forEach(([yaw, pitch, zoom], i) => move.to(shot, { yaw, pitch, zoom, duration: 1, ease: 'power1.inOut' }, i));

  if (record) {
    const [fps, frames, w, h] = record.split(',').map(Number);
    document.documentElement.classList.add('record');
    size(w, h, 1, false);
    for (let n = 0; n < frames; n++) {
      const at = frames > 1 ? n / frames : 0;
      if (views.length > 1) move.progress(frames > 1 ? n / (frames - 1) : 0);
      else spin = at * 360;
      if (mixer) mixer.setTime(n / fps);
      draw();
      const png = await new Promise((done) => renderer.domElement.toBlob(done, 'image/png'));
      const sent = await fetch('/frame/' + n, { method: 'POST', body: png });
      if (!sent.ok) throw new Error('frame ' + n + ' was not taken');
    }
    await fetch('/done', { method: 'POST' });
    return;
  }

  const fit = () => size(stage.clientWidth, stage.clientHeight, Math.min(devicePixelRatio, 2), true);
  fit();
  addEventListener('resize', fit);
  stage.replaceChildren(renderer.domElement);
  if (views.length > 1) {
    // the camera flies while the next section comes in, however long the section before it is
    const sections = [...document.querySelectorAll('section')].slice(1);
    const follow = () => {
      const h = innerHeight;
      const time = sections.reduce((sum, el) => sum + THREE.MathUtils.clamp(1 - el.getBoundingClientRect().top / h, 0, 1), 0);
      gsap.to(move, { time, duration: calm ? 0 : 0.8, ease: 'power2.out', overwrite: true });
    };
    addEventListener('scroll', follow, { passive: true });
    addEventListener('resize', follow);
    follow();
  }
  let held = null, touched = false;
  document.body.style.touchAction = 'pan-y';
  addEventListener('pointerdown', (e) => { if (!e.target.closest('a')) { held = e.clientX; touched = true; } });
  addEventListener('pointermove', (e) => { if (held !== null) { spin += (e.clientX - held) * 0.4; held = e.clientX; } });
  for (const end of ['pointerup', 'pointercancel']) addEventListener(end, () => { held = null; });
  const clock = new THREE.Timer();
  renderer.setAnimationLoop((now) => {
    clock.update(now);
    const passed = Math.min(clock.getDelta(), 0.1);
    if (!calm) {
      if (views.length === 1 && !touched) spin += passed * 20;
      if (mixer) mixer.update(passed);
    }
    draw();
  });
}

start().catch((e) => {
  console.error(e); // the still picture stays
  if (record) fetch('/fail', { method: 'POST', body: String(e && e.stack || e) });
});
"""


def parse_view(v):
    v = v.strip().lower()
    if v in VIEWS:
        return VIEWS[v]
    try:
        yaw, pitch, zoom = (float(x) for x in v.split(","))
    except ValueError:
        fail(
            f"view: {v} is not one of {', '.join(VIEWS)} or yaw,pitch,zoom such as 40,15,1.6"
        )
    if not (-720 <= yaw <= 720 and -85 <= pitch <= 85 and 0.3 <= zoom <= 6):
        fail(f"view: {v}: yaw -720 to 720, pitch -85 to 85, zoom 0.3 to 6")
    return (yaw, pitch, zoom)


def parse(text):
    """web3d.txt as {title, bg, sections: [{head, text: [lines], view}]}."""
    page = {"title": "", "bg": "", "sections": []}
    for raw in text.splitlines():
        line = raw.strip()
        if not line:
            continue
        head = re.match(r"^#\s+(.+)", line)
        key = re.match(r"^(title|bg|view):\s*(.+)", line, re.IGNORECASE)
        if head:
            page["sections"].append({"head": head[1], "text": [], "view": None})
        elif key and key[1].lower() == "view":
            if not page["sections"]:
                fail("web3d.txt: view: belongs under a # heading")
            page["sections"][-1]["view"] = parse_view(key[2])
        elif key:
            page[key[1].lower()] = key[2].strip()
        elif page["sections"]:
            page["sections"][-1]["text"].append(line)
        else:
            fail(f"web3d.txt: this line has no # heading above it: {line}")
    return page


def ink(bg):
    """Dark or light words, whichever reads better on bg."""

    def lum(h):
        c = [int(h[i : i + 2], 16) / 255 for i in (1, 3, 5)]
        c = [v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4 for v in c]
        return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]

    def contrast(a, b):
        hi, lo = sorted((lum(a), lum(b)), reverse=True)
        return (hi + 0.05) / (lo + 0.05)

    return max(("#1d1f24", "#ffffff"), key=lambda c: contrast(c, bg))


def build(page, link=""):
    """index.html of a parsed page."""
    bg = page["bg"] or "#f5f5f7"
    if not re.fullmatch(r"#[0-9A-Fa-f]{6}", bg):
        fail(f"bg: a colour must look like #RRGGBB: {bg}")
    href, label = (link.split("|", 1) + [""])[:2] if link else ("", "")
    if href and not re.match(r"^https?://", href.strip()):
        fail("LINK must start with https://, e.g. LINK='https://shop.example/item|Buy'")
    order = list(VIEWS.values())
    blocks, views = [], []
    for i, s in enumerate(page["sections"]):
        views.append(s["view"] or order[(i + 1) % len(order)])
        tag = "h2" if i else "h1"
        words = "".join(f"<p>{html.escape(t)}</p>" for t in s["text"])
        buy = ""
        if href and i == len(page["sections"]) - 1:
            buy = f'<a class="buy" href="{html.escape(href.strip())}">{html.escape(label.strip() or "Buy")}</a>'
        blocks.append(
            f"<section><div><{tag}>{html.escape(s['head'])}</{tag}>{words}{buy}</div></section>"
        )
    title = html.escape(page["title"] or page["sections"][0]["head"])
    parts = {
        "TITLE": title,
        "BG": bg,
        "INK": ink(bg),
        "FONT": FONT_STACK,
        "POSTER": f'<img id="poster" src="poster.jpg" alt="{title}">',
        "SECTIONS": "\n".join(blocks),
        "SCENE": json.dumps({"bg": bg, "views": views}),
    }
    return re.sub(
        r"@(TITLE|BG|INK|FONT|POSTER|SECTIONS|SCENE)@", lambda m: parts[m[1]], PAGE
    )


def libraries():
    """The folder with the pinned Three.js and GSAP files, downloaded once."""
    for name, version, sha, files in LIBS:
        home = CACHE / f"{name}-{version}"
        if all((home / f).is_file() for f in files):
            continue
        url = f"https://registry.npmjs.org/{name}/-/{name}-{version}.tgz"
        # https to the npm registry, names and versions from LIBS only; the sha256 is checked below
        # nosemgrep: python.lang.security.audit.dynamic-urllib-use-detected.dynamic-urllib-use-detected
        with urllib.request.urlopen(url, timeout=120) as r:
            data = r.read()
        if hashlib.sha256(data).hexdigest() != sha:
            fail(f"{url} is not the file this tool was tried with; nothing was used")
        with tarfile.open(fileobj=io.BytesIO(data)) as tar:
            for f in files:
                dest = home / f
                dest.parent.mkdir(parents=True, exist_ok=True)
                tmp = dest.with_name(f"{dest.name}.{os.getpid()}")
                tmp.write_bytes(tar.extractfile(f"package/{f}").read())
                tmp.replace(dest)
    return CACHE


def copy_libraries(dest):
    cache = libraries()
    for name, version, _sha, files in LIBS:
        for f in files:
            to = dest / name / f
            to.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(cache / f"{name}-{version}" / f, to)
            if f.endswith("draco_decoder.wasm"):
                terms = HERE / "webkit/draco-LICENSE.txt"
                if not terms.is_file():
                    fail(
                        "the page sources are not installed yet: run prod update once more"
                    )
                shutil.copy(terms, to.parent / "LICENSE.txt")  # fmt: skip


def capture(folder, frames_dir, frames, w, h):
    """Draws the page's canvas frame by frame in the headless browser into frames_dir."""
    exe = chrome()
    if not exe:
        return "no Chromium on this machine"
    state = {"got": 0, "error": "", "last": time.monotonic()}
    ended = threading.Event()

    class Handler(http.server.SimpleHTTPRequestHandler):
        def __init__(self, *a, **k):
            super().__init__(*a, directory=str(folder), **k)

        def log_message(self, *a):
            pass

        def do_POST(self):
            body = self.rfile.read(int(self.headers.get("Content-Length") or 0))
            frame = re.fullmatch(r"/frame/(\d+)", self.path)
            if frame:
                (frames_dir / f"{int(frame[1]):04d}.png").write_bytes(body)
                state["got"] += 1
                state["last"] = time.monotonic()
            elif self.path == "/fail":
                state["error"] = body.decode("utf-8", "replace")[:800]
                ended.set()
            elif self.path == "/done":
                ended.set()
            self.send_response(204)
            self.end_headers()

    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    query = urllib.parse.quote(f"{FPS},{frames},{w},{h}", safe=",")
    url = f"http://127.0.0.1:{server.server_port}/index.html?record={query}"
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        browser = subprocess.Popen(
            [exe, "--headless=new", "--no-sandbox", "--password-store=basic",  # the system keyring hangs on WSL
             "--use-angle=swiftshader", "--enable-unsafe-swiftshader", "--no-first-run",
             "--disable-background-timer-throttling", f"--user-data-dir={tmp}", "--remote-debugging-port=0", url],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)  # fmt: skip
        try:
            while not ended.wait(1):
                if browser.poll() is not None:
                    state["error"] = "the browser closed"
                elif time.monotonic() - state["last"] > STALL:
                    state["error"] = f"no new frame for {STALL} s"
                if state["error"]:
                    break
        finally:
            browser.terminate()
            try:
                browser.wait(20)
            except subprocess.TimeoutExpired:
                browser.kill()
                browser.wait()
            server.shutdown()
            server.server_close()
    if state["error"]:
        return state["error"]
    return "" if state["got"] == frames else f"{state['got']} of {frames} frames"


def outside_files(glb):
    """True when a .glb names pictures or buffers that are files of their own."""
    data = glb.read_bytes()
    if data[:4] != b"glTF" or len(data) < 20:
        fail(f"{glb.name} is not a .glb model")
    doc = json.loads(data[20 : 20 + int.from_bytes(data[12:16], "little")])
    other = {"EXT_meshopt_compression", "KHR_texture_basisu"} & set(
        doc.get("extensionsRequired", [])
    )
    if other:
        fail(
            f"{glb.name} is packed with {', '.join(sorted(other))}, which the page cannot open: save it unpacked or run prod ai optimize3d on the original"
        )
    return any(
        not x["uri"].startswith("data:")
        for x in doc.get("buffers", []) + doc.get("images", [])
        if x.get("uri")
    )


def web3d(src, out):
    """An interactive 3D page per model, and its camera move as a video. TITLE and TEXT are the
    words when there is no web3d.txt; LINK='https://..|Buy' adds a button to the last section;
    BG=#rrggbb; VIDEO=0 makes the page only; DURATION=8, ASPECT=16:9|1:1|4:5|9:16 are the clip's."""
    import prod_3d as p3
    from PIL import Image

    src, out = pathlib.Path(src), pathlib.Path(out)
    files = p3.models(src)
    notes = src / "web3d.txt" if src.is_dir() else None
    page = (
        parse(notes.read_text(encoding="utf-8-sig"))
        if notes and notes.is_file()
        else {"title": "", "bg": "", "sections": []}
    )
    env = {k: os.environ.get(k, "").strip() for k in ("TITLE", "TEXT", "LINK", "BG")}
    page["title"] = env["TITLE"] or page["title"]
    page["bg"] = env["BG"] or page["bg"]
    film = os.environ.get("VIDEO", "1").strip() != "0"
    # not SECONDS: that is bash's own variable, and prod-run would turn 2.5 into 0
    seconds = p3.env_num("DURATION", 8, 1, 60)
    aspect = os.environ.get("ASPECT", "").strip() or "16:9"
    if aspect not in SIZES:
        fail(f"ASPECT must be one of {', '.join(SIZES)}: {aspect}")
    w, h = SIZES[aspect]
    rows, made = [], []
    for f, name in p3.named(files):
        d = out / "web3d" / name
        d.mkdir(parents=True, exist_ok=True)
        made.append(d)
        if f.suffix.lower() == ".glb" and not outside_files(f):
            shutil.copy(f, d / "model.glb")
        else:
            p3.blend(
                {"op": "convert", "in": str(f), "out": str(d / "model"), "to": ["glb"]}
            )
        mine = dict(page)
        if not mine["sections"]:
            words = [env["TEXT"]] if env["TEXT"] else []
            mine["sections"] = [
                {"head": mine["title"] or name, "text": words, "view": VIEWS["3/4"]}
            ]
        (d / "index.html").write_text(build(mine, env["LINK"]), encoding="utf-8")
        (d / "scene.js").write_text(SCENE_JS, encoding="utf-8")
        copy_libraries(d / "lib")
        frames = round(seconds * FPS) if film else 1
        with tempfile.TemporaryDirectory() as tmp:
            shots = pathlib.Path(tmp) / "f"
            shots.mkdir()
            began = time.monotonic()
            if not film and not chrome():
                page_file = d / "index.html"
                text = page_file.read_text(encoding="utf-8")
                page_file.write_text(
                    re.sub(r'<img id="poster"[^>]*>', "", text), encoding="utf-8"
                )
                print("no Chromium here: no poster, and the page was not tried")
            else:
                problem = capture(d, shots, frames, w, h)
                if problem:
                    fail(f"{f.name}: the page did not draw: {problem}")
                with Image.open(shots / "0000.png") as im:
                    im.convert("RGB").save(d / "poster.jpg", quality=88)
            if film:
                p3.video(shots, out / f"{name}_web3d.mp4", FPS)
        mb = sum(x.stat().st_size for x in d.rglob("*") if x.is_file()) / 1e6
        rows.append(
            f"{f.name}\tweb3d/{name}/\t{len(mine['sections'])} section(s)\t{mb:.1f} MB"
            + ("\tover 15 MB: run prod ai optimize3d first" if mb > 15 else "")
        )
        print(
            f"{f.name}: web3d/{name}/index.html ({mb:.1f} MB), {frames} frame(s) in {time.monotonic() - began:.0f} s",
            flush=True,
        )
    with zipfile.ZipFile(out / "web3d.zip", "w", zipfile.ZIP_DEFLATED) as z:
        for d in made:
            for p in sorted(d.rglob("*")):
                if p.is_file():
                    z.write(p, p.relative_to(out))
    (out / "web3d.txt").write_text(
        "\n".join(rows)
        + "\nhost\tput web3d/<name>/ on a web host; browsers do not open it from a file\n",
        encoding="utf-8",
    )
