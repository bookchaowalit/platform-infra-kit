"""The browser libraries behind prod ai config3d (React Three Fiber, Drei), webmotion (GSAP),
playable (PixiJS) and dataclip (Remotion): installs the pinned set once and bundles the sources
in webkit/ with esbuild.

webkit/package-lock.json fixes every version and its checksum. The set lives in
~/.cache/prod/webkit/<lock>/ (about 500 MB); no package script runs at install.
"""

import base64
import fcntl
import hashlib
import html
import io
import json
import os
import pathlib
import re
import shutil
import subprocess
import tempfile

from prod_web import FONT_STACK, fail, rgb

HERE = pathlib.Path(__file__).resolve().parent / "webkit"
CACHE = pathlib.Path.home() / ".cache/prod/webkit"


def tool(name):
    found = shutil.which(name) or shutil.which(
        name, path=str(pathlib.Path.home() / ".local/bin")
    )
    if not found:
        fail(f"{name} is not on this machine (Node 22 or newer is needed)")
    return found


def node_env():
    """The environment for node and npm: the folder node is in must be on PATH."""
    where = str(pathlib.Path(tool("node")).parent)
    return {**os.environ, "PATH": f"{where}:{os.environ.get('PATH', '')}"}


def kit():
    """The folder with node_modules of the pinned set, installed on first use."""
    lock = HERE / "package-lock.json"
    if not lock.is_file():
        fail("the page sources are not installed yet: run prod update once more")
    home = CACHE / hashlib.sha256(lock.read_bytes()).hexdigest()[:12]
    if (home / "node_modules").is_dir():
        return home
    CACHE.mkdir(parents=True, exist_ok=True)
    with (CACHE / "install.lock").open("w") as turn:
        fcntl.flock(turn, fcntl.LOCK_EX)  # two jobs at once: the second one waits
        if (home / "node_modules").is_dir():
            return home
        print("installing the browser libraries (once, about 500 MB)", flush=True)
        with tempfile.TemporaryDirectory(dir=CACHE, ignore_cleanup_errors=True) as tmp:
            new = pathlib.Path(tmp) / "kit"
            new.mkdir()
            for name in ("package.json", "package-lock.json"):
                shutil.copy(HERE / name, new / name)
            r = subprocess.run(
                [tool("npm"), "ci", "--ignore-scripts", "--no-audit", "--no-fund"],
                cwd=new, env=node_env(), capture_output=True, text=True, timeout=900, check=False)  # fmt: skip
            if r.returncode:
                fail(
                    f"the browser libraries were not installed:\n{(r.stdout + r.stderr)[-1500:]}"
                )
            new.rename(home)
    return home


def bundle(source, dest):
    """One minified script for the browser from webkit/<source>; the full licences of
    the packages in it end up in <dest>.LEGAL.txt beside it."""
    home, meta = kit(), pathlib.Path(f"{dest}.meta.json")
    with tempfile.TemporaryDirectory(
        dir=home
    ) as tmp:  # the nearest node_modules is the pinned one
        entry = shutil.copy(HERE / source, tmp)
        r = subprocess.run(
        [tool("node"), str(home / "node_modules/esbuild/bin/esbuild"), str(entry),
         "--bundle", "--minify", "--format=iife", "--target=es2022", "--jsx=automatic",
         "--legal-comments=linked", '--define:process.env.NODE_ENV="production"',
         "--log-level=warning", f"--metafile={meta}", f"--outfile={dest}"],
        cwd=home, env=node_env(),
        capture_output=True, text=True, timeout=300, check=False)  # fmt: skip
    if r.returncode:
        fail(f"{source} could not be bundled:\n{r.stderr[-1500:]}")
    made = json.loads(meta.read_text(encoding="utf-8"))["outputs"].values()
    used = [f for o in made for f, part in o.get("inputs", {}).items() if part["bytesInOutput"]]  # fmt: skip
    meta.unlink()
    legal = pathlib.Path(f"{dest}.LEGAL.txt")
    marks = legal.read_text(encoding="utf-8") if legal.is_file() else ""
    legal.write_text(f"{licences(home, used)}\n{marks}", encoding="utf-8")


# packages that come from npm without the text of their licence: a copy from their repository
TERMS = {"@react-three/fiber": "fiber-LICENSE.txt"}


def licences(home, inputs):
    """The licence texts of the packages that the bundled files (esbuild's inputs) belong to."""
    found = {m[1] for f in inputs if (m := re.match(r".*?(node_modules/(?:.*/node_modules/)?(?:@[^/]+/)?[^/]+)/", f))}  # fmt: skip
    texts = []
    for where in sorted(found):
        d = home / where
        about = json.loads((d / "package.json").read_text(encoding="utf-8"))
        files = sorted(f for f in d.iterdir() if re.match(r"(licen[cs]e|copying|notice)", f.name, re.IGNORECASE) and f.is_file())  # fmt: skip
        words = "\n\n".join(f.read_text(encoding="utf-8", errors="replace").strip() for f in files)  # fmt: skip
        own = HERE / TERMS.get(about["name"], "")
        if not words and own.is_file():
            words = own.read_text(encoding="utf-8").strip()
        if not words:
            by = about.get("author") or ""
            words = f"Licence: {about.get('license', 'see its home page')}. {by.get('name', '') if isinstance(by, dict) else by}".strip()  # fmt: skip
        home_page = about.get("homepage") or f"https://www.npmjs.com/package/{about['name']}"  # fmt: skip
        texts.append(f"{about['name']} {about['version']} ({home_page})\n\n{words}\n")
    return f"\n{'-' * 72}\n\n".join(texts)


def version(package):
    lock = json.loads((HERE / "package-lock.json").read_text(encoding="utf-8"))
    return lock["packages"][f"node_modules/{package}"]["version"]


def for_script(value):
    """JSON that cannot end the <script> it stands in."""
    return json.dumps(value, ensure_ascii=False).replace("<", "\\u003c")


def fill(page, **parts):
    """page with each @NAME@ replaced; the values themselves are not looked at again."""
    return re.sub(r"@([A-Z]+)@", lambda m: parts.get(m[1], m[0]), page)


def button(link):
    """('https://..', 'words') of LINK='https://..|words'."""
    href, _, words = link.partition("|")
    href = href.strip()
    if href and not href.startswith(("https://", "http://")):
        fail("LINK must start with https://, e.g. LINK='https://shop.example/item|Buy'")
    return href, words.strip()


def colour(value, name):
    value = value.strip()
    rgb(value)  # stops with a message when it is not #rrggbb
    return value.lower()


def accent(src):
    """The brand's colour as #rrggbb (ACCENT, the brand kit, else the logo)."""
    import prod_design as pd

    root = pathlib.Path(src)
    _name, c, _logo, _font = pd.brand_kit(root if root.is_dir() else root.parent)
    return "#{:02x}{:02x}{:02x}".format(*c[:3])


def small_picture(path, longest, kind="WEBP", quality=82):
    """The bytes of a picture turned upright and no larger than longest."""
    from PIL import Image, ImageOps

    with Image.open(path) as im:
        im = ImageOps.exif_transpose(im)
        im = im.convert("RGBA" if "A" in im.getbands() or "transparency" in im.info else "RGB")  # fmt: skip
        im.thumbnail((longest, longest), Image.LANCZOS)
        buf = io.BytesIO()
        im.save(buf, kind, quality=quality)
    return buf.getvalue(), im.size


def data_uri(data, mime="image/webp"):
    return f"data:{mime};base64,{base64.b64encode(data).decode()}"


def esc(s):
    return html.escape(s, quote=True)


__all__ = ["FONT_STACK", "accent", "bundle", "button", "colour", "data_uri", "esc", "fail", "fill",
           "for_script", "kit", "node_env", "small_picture", "tool", "version"]  # fmt: skip
