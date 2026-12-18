"""prod-ai manga: comic and manga pages translated into Thai, the Thai set back
in the speech bubbles (offline, on the GPU, free).

  prod-ai manga <project-folder> <out>

Push the pages as pictures (named so they sort in reading order: 001.jpg,
002.jpg ...) or as a .cbz or .zip of them. For each page:

  1. Qwen3-VL-4B (Apache 2.0) finds every piece of text (speech and thought
     bubbles, captions, signs, sound effects) and reads it.
  2. Qwen3-4B (Apache 2.0, the model prod ai clips uses) translates a whole
     page at a time, so each line keeps its context, into everyday Thai.
  3. The original letters are wiped (painted with the bubble's own colour, or
     filled from the art around them) and the Thai is set in Noto Looped Thai Bold,
     as large as fits the bubble, with a white edge where it sits on art.

Fixed translation: edit the Thai (after the last " | ") in manga.txt, push it
back into the project (prod push <project> manga.txt) and run again: the job
then sets those lines as written and runs no model (a minute, not many).

Settings (prod ai manga <project> KEY=VALUE):
  FROM=auto       ja, en, zh, ko or auto: the language on the pages
  SFX=0           1 also translates sound effects drawn as words (on the art)
  FONT=<file>     another .ttf/.otf for the Thai (pushed into the project, or a path)
  MINSIZE=14      the smallest letter size, in pixels; a line that does not fit
                  at that size runs over its box a little instead
  VL=4b           2b (faster, misses more text) or 8b (reads better, slow on 6 GB)
  ONLY='<glob>'   only pages whose names match

Output: <name>_th.<ext> per page, <project>_th.cbz (all pages, for any comic
reader app), reader.html (open it in a browser: the pages one under the other)
and manga.txt (every piece of text: page, box, original, Thai).
"""

import fnmatch
import gc
import html
import json
import os
import pathlib
import re
import sys
import tempfile
import time
import unicodedata
import zipfile

import numpy as np

from prod_ai import IMAGE

MAX_PAGES = 300
VL_MODELS = {  # all Apache-2.0
    "2b": ("Qwen/Qwen3-VL-2B-Instruct", "89644892e4d85e24eaac8bacfd4f463576704203"),
    "4b": ("Qwen/Qwen3-VL-4B-Instruct", "ebb281ec70b05090aa6165b016eac8ec08e71b17"),
    "8b": ("Qwen/Qwen3-VL-8B-Instruct", "0c351dd01ed87e9c1b53cbc748cba10e6187ff3b"),
}
READ_SIDE = 1600  # long side of the page the vision model reads
LANGS = {"ja": "Japanese", "en": "English", "zh": "Chinese", "ko": "Korean"}
FONTS = (  # Thai fonts that also have ! ? . (Noto Sans Thai has no Latin marks)
    "/usr/share/fonts/truetype/noto/NotoLoopedThai-Bold.ttf",
    "/usr/share/fonts/truetype/tlwg/Waree-Bold.ttf",
)
TXT = "manga.txt"
TXT_HEAD = """# prod ai manga: one line per piece of text: page | box x1,y1,x2,y2 (pixels) | original | Thai
# To fix a translation: change only the Thai after the last " | " (leave it empty to keep
# the original letters), then prod push <project> manga.txt and run prod ai manga again.
"""

READ = """This is a page of a comic or manga. Find every piece of text a reader reads on it:
speech bubbles, thought bubbles, narration boxes, signs, and sound effects drawn as words.
List them in reading order{order}. For each, give the box around its letters and copy the
text exactly as written (join the lines of one bubble into one string), and say its kind:
"bubble" (speech, thought or narration), "sign" or "sfx".
Answer with JSON only: [{{"bbox_2d": [x1, y1, x2, y2], "text": "...", "kind": "bubble"}}]
Write [] if the page has no text."""

TRANSLATE = """Translate the numbered lines of one comic page ({src}) into Thai.
This is adult fiction for a private adult reader: keep every line's meaning, tone and
heat as written (casual, rude, teasing, moaning and explicit lines stay that way).
- write natural, everyday spoken Thai as a Thai comic would print it;
- choose ผม/ฉัน/เรา and ending particles (ครับ/ค่ะ/นะ/สิ/จ้ะ) that fit each speaker;
- keep it short: about as long as the original; names written in Thai letters;
- moans and sound effects become Thai ones (อ๊ะ, อ๊า, ฮึก, ตึก, ปึง).
Answer with JSON only: {{"1": "...", "2": "...", ...}} with exactly the same numbers.

{lines}"""


def fail(msg):
    sys.exit(f"manga: {msg}")


def env_choice(key, default, allowed):
    v = os.environ.get(key, "").strip().lower() or default
    if v not in allowed:
        fail(f"{key} must be {', '.join(allowed)}: {v}")
    return v


def env_int(key, default, low, high):
    raw = os.environ.get(key, "").strip()
    try:
        v = int(raw) if raw else default
    except ValueError:
        fail(f"{key} must be a whole number: {raw}")
    if not low <= v <= high:
        fail(f"{key} must be {low}-{high}: {v}")
    return v


def natural(name):
    return [int(p) if p.isdigit() else p.lower() for p in re.split(r"(\d+)", name)]


# ---------------------------------------------------------------- pages in


def pages(src, tmp):
    """The pages in reading order: pictures in the folder, and inside .cbz/.zip files."""
    src = pathlib.Path(src)
    files = [src] if src.is_file() else sorted(src.iterdir(), key=lambda p: natural(p.name))
    out = []
    for f in files:
        ext = f.suffix.lower()
        if ext in IMAGE and not f.stem.endswith("_th"):
            out.append(f)
        elif ext in (".cbz", ".zip"):
            dest = pathlib.Path(tmp) / f.stem
            with zipfile.ZipFile(f) as z:
                names = [
                    n for n in z.namelist()
                    if pathlib.PurePosixPath(n).suffix.lower() in IMAGE
                    and not n.startswith("__MACOSX") and ".." not in n
                ]  # fmt: skip
                for n in sorted(names, key=natural):
                    p = dest / f"{f.stem}_{pathlib.PurePosixPath(n).name}"
                    p.parent.mkdir(parents=True, exist_ok=True)
                    p.write_bytes(z.read(n))
                    out.append(p)
    only = os.environ.get("ONLY", "").strip()
    if only:
        out = [p for p in out if fnmatch.fnmatch(p.name, only)]
    if not out:
        fail("no pages: push pictures (.jpg .png .webp) or a .cbz/.zip of them")
    if len(out) > MAX_PAGES:
        fail(f"{len(out)} pages; at most {MAX_PAGES} a job (split them, or use ONLY=)")
    names = [p.name for p in out]
    if len(set(names)) != len(names):
        fail("two pages have the same name")
    return out


# ---------------------------------------------------------------- 1. reading


def parse_read(answer, width, height, sfx=False):
    """The vision model's answer -> [(x1, y1, x2, y2, text)] in page pixels."""
    a = re.sub(r"```(?:json)?", "", answer)
    m = re.search(r"\[.*\]", a, re.DOTALL)
    items = []
    if m:
        try:
            items = json.loads(m.group(0))
        except json.JSONDecodeError:
            items = []
    if not isinstance(items, list) or not items:  # a cut-off answer: take what is whole
        items = [
            {"bbox_2d": [int(v) for v in b.split(",")], "text": json.loads(f'"{t}"'), "kind": k}
            for b, t, k in re.findall(
                r'"bbox_2d"\s*:\s*\[\s*([\d\s,.]+?)\s*\]\s*,\s*"text"\s*:\s*"((?:[^"\\]|\\.)*)"'
                r'(?:\s*,\s*"kind"\s*:\s*"(\w+)")?', a)
            if len(b.split(",")) == 4
        ]  # fmt: skip
    out = []
    for it in items:
        if not isinstance(it, dict):
            continue
        box, text = it.get("bbox_2d"), it.get("text")
        if not (isinstance(box, list) and len(box) == 4 and isinstance(text, str)):
            continue
        if not sfx and str(it.get("kind", "")).lower() == "sfx":
            continue
        try:
            x1, y1, x2, y2 = (float(v) for v in box)
        except (TypeError, ValueError):
            continue
        # Qwen3-VL gives boxes on a 0-1000 grid of the picture it saw
        x1, x2 = sorted((x1 * width / 1000, x2 * width / 1000))
        y1, y2 = sorted((y1 * height / 1000, y2 * height / 1000))
        x1, y1 = max(0, int(x1)), max(0, int(y1))
        x2, y2 = min(width, int(round(x2))), min(height, int(round(y2)))
        text = " ".join(text.split())
        if x2 - x1 < 4 or y2 - y1 < 4 or not text:
            continue
        out.append((x1, y1, x2, y2, text))
    return out


def read_pages(files, vl, src_lang, sfx):
    """{page: [(x1, y1, x2, y2, text)]}; the vision model then freed."""
    import torch
    from PIL import Image
    from transformers import AutoModelForImageTextToText, AutoProcessor, BitsAndBytesConfig
    from transformers.utils import logging as tf_logging

    tf_logging.set_verbosity_error()
    model_id, rev = VL_MODELS[vl]
    t0 = time.time()
    kw = {"dtype": torch.bfloat16}
    if vl != "2b":  # 4b and 8b only fit the 6 GB card in 4 bits
        kw = {
            "quantization_config": BitsAndBytesConfig(
                load_in_4bit=True, bnb_4bit_quant_type="nf4",
                bnb_4bit_compute_dtype=torch.bfloat16,
            ),
            "device_map": "cuda:0",
        }  # fmt: skip
    model = AutoModelForImageTextToText.from_pretrained(model_id, revision=rev, **kw)
    if vl == "2b":
        model = model.to("cuda")
    model.eval()
    proc = AutoProcessor.from_pretrained(model_id, revision=rev)
    print(f"MODEL {model_id} loaded in {time.time() - t0:.0f}s", flush=True)
    order = {
        "ja": " (manga: panels and bubbles right to left, top to bottom)",
        "en": " (left to right, top to bottom)",
    }.get(src_lang, " (manga is right to left; western comics left to right)")
    prompt = READ.format(order=order)
    found = {}
    for n, f in enumerate(files, 1):
        t1 = time.time()
        page = Image.open(f).convert("RGB")
        w, h = page.size
        small = page.copy()
        small.thumbnail((READ_SIDE, READ_SIDE))
        msgs = [{"role": "user", "content": [
            {"type": "image", "image": small}, {"type": "text", "text": prompt}]}]  # fmt: skip
        inp = proc.apply_chat_template(
            msgs, tokenize=True, add_generation_prompt=True,
            return_dict=True, return_tensors="pt",
        ).to("cuda")  # fmt: skip
        with torch.inference_mode():
            ids = model.generate(**inp, max_new_tokens=2000, do_sample=False)
        answer = proc.batch_decode(ids[:, inp["input_ids"].shape[1] :], skip_special_tokens=True)[0]
        found[f] = parse_read(answer, w, h, sfx)
        print(
            f"[{n}/{len(files)}] {f.name}: {len(found[f])} piece(s) of text "
            f"({time.time() - t1:.0f}s)", flush=True,
        )  # fmt: skip
    del model
    gc.collect()
    torch.cuda.empty_cache()
    return found


# ---------------------------------------------------------------- 2. translating


def parse_numbered(answer, count):
    m = re.search(r"\{.*\}", answer, re.DOTALL)
    try:
        data = json.loads(m.group(0)) if m else {}
    except json.JSONDecodeError:
        data = {}
    out = {}
    for k, v in data.items() if isinstance(data, dict) else []:
        if str(k).isdigit() and 1 <= int(k) <= count and isinstance(v, str) and v.strip():
            out[int(k)] = " ".join(v.split())
    return out


def translate_pages(found, src_lang):
    """{page: [Thai per piece]} ("" where the model gave nothing); the model then freed."""
    import torch

    from prod_clips import ask, load_llm

    tok, model = load_llm()
    src = LANGS.get(src_lang, "Japanese, English, Chinese or Korean")
    out = {}
    for f, pieces in found.items():
        texts = [p[4] for p in pieces]
        done = []
        for i in range(0, len(texts), 20):
            chunk = texts[i : i + 20]
            numbered = "\n".join(f"{n}. {t}" for n, t in enumerate(chunk, 1))
            got = parse_numbered(ask(tok, model, TRANSLATE.format(src=src, lines=numbered)), len(chunk))
            for n, t in enumerate(chunk, 1):  # a missing line: ask for it alone
                if not got.get(n):
                    one = TRANSLATE.format(src=src, lines=f"1. {t}")
                    got[n] = parse_numbered(ask(tok, model, one), 1).get(1, "")
            done += [got[n] for n in range(1, len(chunk) + 1)]
        out[f] = done
        print(f"{f.name}: translated {sum(1 for t in done if t)}/{len(done)}", flush=True)
    del model, tok
    gc.collect()
    torch.cuda.empty_cache()
    return out


# ---------------------------------------------------------------- manga.txt


def clean_field(s):
    return " ".join(str(s).replace("|", "｜").split())


def write_txt(path, rows):
    """rows: [(page name, (x1, y1, x2, y2), original, thai)]."""
    lines = [TXT_HEAD]
    for name, (x1, y1, x2, y2), orig, thai in rows:
        lines.append(f"{name} | {x1},{y1},{x2},{y2} | {clean_field(orig)} | {clean_field(thai)}\n")
    pathlib.Path(path).write_text("".join(lines), encoding="utf-8")


def read_txt(path):
    """manga.txt -> {page name: [(x1, y1, x2, y2, original, thai)]}."""
    out = {}
    for n, line in enumerate(pathlib.Path(path).read_text(encoding="utf-8-sig").splitlines(), 1):
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        parts = line.split(" | ")
        if len(parts) < 4:
            fail(f"{TXT} line {n}: needs page | box | original | Thai")
        name, box, orig, thai = parts[0].strip(), parts[1], " | ".join(parts[2:-1]), parts[-1]
        try:
            x1, y1, x2, y2 = (int(v) for v in box.split(","))
        except ValueError:
            fail(f"{TXT} line {n}: the box must be x1,y1,x2,y2: {box}")
        out.setdefault(name, []).append((x1, y1, x2, y2, orig.strip(), thai.strip()))
    return out


# ---------------------------------------------------------------- 3. setting the Thai


def bubble_inside(light):
    """The inside of the bubble in a crop (the largest light patch with its
    letter holes filled, kept off the outline), or None when there is none."""
    import cv2

    n, labels, stats, _ = cv2.connectedComponentsWithStats(light.astype(np.uint8), connectivity=4)
    if n < 2:
        return None
    big = 1 + int(np.argmax(stats[1:, cv2.CC_STAT_AREA]))
    contours, _ = cv2.findContours((labels == big).astype(np.uint8), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
    inside = np.zeros(light.shape, np.uint8)
    cv2.drawContours(inside, contours, -1, 1, thickness=cv2.FILLED)
    if inside.mean() < 0.45 or (light & (inside > 0)).sum() < 0.6 * inside.sum():
        return None  # light bits scattered over the art, not a bubble
    inside = cv2.erode(inside, np.ones((3, 3), np.uint8), iterations=2)
    return inside > 0


def printable(text):
    """Full-width marks the Thai font lacks (！？… 、) as plain ones; CJK letters left
    by a lazy translation dropped (they would show as empty boxes)."""
    t = unicodedata.normalize("NFKC", text).replace("、", " ").replace("。", " ").replace("〜", "~")
    t = re.sub(r"[　-ヿ㐀-鿿가-힯「」『』【】]", "", t)
    return " ".join(t.split())


def wipe(img, box):
    """Wipe the letters in box; returns (kind, text colour, outline?) for the Thai.

    A light, even background (a bubble): dark marks are painted with the
    bubble's colour. Anything else (text on the art): the letters are found by
    their contrast with the art around them and filled in from it."""
    import cv2

    x1, y1, x2, y2 = box
    # the model's boxes run tight: take a margin (a bubble is still only wiped inside its outline)
    pad = max(6, int(0.12 * min(x2 - x1, y2 - y1)))
    X1, Y1 = max(0, x1 - pad), max(0, y1 - pad)
    X2, Y2 = min(img.shape[1], x2 + pad), min(img.shape[0], y2 + pad)
    crop = img[Y1:Y2, X1:X2]
    gray = cv2.cvtColor(crop, cv2.COLOR_RGB2GRAY)
    light = gray > 200
    inside = bubble_inside(light)
    if inside is not None:  # a bubble: paper colour round the letters
        bg = np.median(crop[light & inside], axis=0)
        ink = cv2.dilate((~light).astype(np.uint8), np.ones((3, 3), np.uint8), iterations=2) > 0
        crop[ink & inside] = bg.astype(np.uint8)  # the outline and the art outside stay
        return "bubble", (20, 20, 20), False
    dark = gray < 60
    if dark.mean() > 0.55:  # a dark box with light letters
        bg = np.median(crop[dark], axis=0)
        ink = cv2.dilate((gray > 110).astype(np.uint8), np.ones((3, 3), np.uint8), iterations=2) > 0
        crop[ink] = bg.astype(np.uint8)
        return "dark", (245, 245, 245), False
    base = cv2.medianBlur(gray, 31 if min(gray.shape) > 40 else 7)
    ink = (np.abs(gray.astype(int) - base.astype(int)) > 45).astype(np.uint8)
    ink = cv2.dilate(ink, np.ones((3, 3), np.uint8), iterations=2)
    img[Y1:Y2, X1:X2] = cv2.inpaint(crop, ink, 5, cv2.INPAINT_TELEA)
    return "art", (20, 20, 20), True


def room(img, box, kind):
    """The space the Thai may use: the bubble round the box when it is a
    light bubble (Thai runs wider than vertical Japanese), else the box."""
    import cv2

    x1, y1, x2, y2 = box
    if kind != "bubble":
        return box
    h, w = img.shape[:2]
    gray = cv2.cvtColor(img, cv2.COLOR_RGB2GRAY)
    cx, cy = (x1 + x2) // 2, (y1 + y2) // 2
    if gray[cy, cx] < 200:
        return box
    mask = np.zeros((h + 2, w + 2), np.uint8)
    cv2.floodFill(gray.copy(), mask, (cx, cy), 0, 12, 12, cv2.FLOODFILL_MASK_ONLY | 4 | (255 << 8))
    ys, xs = np.nonzero(mask[1:-1, 1:-1])
    if not len(xs):
        return box
    bx1, by1, bx2, by2 = xs.min(), ys.min(), xs.max(), ys.max()
    area = (x2 - x1) * (y2 - y1)
    if (bx2 - bx1) * (by2 - by1) > 5 * area:  # leaked out of the bubble (open edge)
        return box
    # a bubble is round: keep to the middle 72% of its width and 80% of its height
    mx, my = (bx2 - bx1) * 0.14, (by2 - by1) * 0.10
    nx1, ny1, nx2, ny2 = int(bx1 + mx), int(by1 + my), int(bx2 - mx), int(by2 - my)
    if nx2 - nx1 < x2 - x1 or ny2 - ny1 < (y2 - y1) * 0.5:
        return (min(x1, nx1), min(y1, ny1), max(x2, nx2), max(y2, ny2))
    return (nx1, ny1, nx2, ny2)


def thai_words(text):
    """Pieces a line may break between (Thai has no spaces between words)."""
    try:
        from pythainlp.tokenize import word_tokenize

        return [w for w in word_tokenize(text, engine="newmm", keep_whitespace=True)]
    except Exception:  # noqa: BLE001  no pythainlp: break between letters, not inside one
        return re.findall(r".[ัิ-ฺ็-๎]*", text)


def wrap(words, font, width):
    lines, cur = [], ""
    for w in words:
        trial = cur + w
        if cur and font.getlength(trial) > width:
            lines.append(cur.rstrip())
            cur = w.lstrip()
        else:
            cur = trial
    if cur.strip():
        lines.append(cur.strip())
    return lines


def fit(text, font_path, width, height, minsize):
    """(font, lines, line height): the largest size whose lines fit the box."""
    from PIL import ImageFont

    words = thai_words(text)
    hi = max(minsize, min(int(height * 0.9), 64))
    best = None
    for size in range(hi, minsize - 1, -1):
        font = ImageFont.truetype(font_path, size, layout_engine=ImageFont.Layout.RAQM)
        lines = wrap(words, font, width)
        lh = int(size * 1.45)  # Thai needs room above and below for its marks
        if len(lines) * lh <= height and all(font.getlength(ln) <= width for ln in lines):
            return font, lines, lh
        best = (font, lines, lh)
    return best


def set_text(pil, area, text, colour, outline, font_path, minsize):
    from PIL import ImageDraw

    x1, y1, x2, y2 = area
    w, h = max(8, x2 - x1), max(8, y2 - y1)
    font, lines, lh = fit(text, font_path, w, h, minsize)
    draw = ImageDraw.Draw(pil)
    top = y1 + (h - len(lines) * lh) / 2
    stroke = max(2, font.size // 7) if outline else 0
    for i, ln in enumerate(lines):
        cx, cy = (x1 + x2) / 2, top + lh * (i + 0.5)
        draw.text(
            (cx, cy), ln, font=font, fill=colour, anchor="mm",
            stroke_width=stroke, stroke_fill=(255, 255, 255),
        )  # fmt: skip


def render(page, pieces, out_file, font_path, minsize):
    """pieces: [(x1, y1, x2, y2, original, thai)]; empty Thai: left as it is."""
    from PIL import Image

    img = np.array(Image.open(page).convert("RGB"))
    todo = [(*p[:5], printable(p[5])) for p in pieces if printable(p[5])]
    kinds = [wipe(img, p[:4]) for p in todo]  # wipe all first: one bubble's room sees no letters
    pil = Image.fromarray(img)
    for p, (kind, colour, outline) in zip(todo, kinds, strict=True):
        set_text(pil, room(img, p[:4], kind), p[5], colour, outline, font_path, minsize)
    if out_file.suffix.lower() in (".jpg", ".jpeg"):
        pil.save(out_file, quality=92)
    else:
        pil.save(out_file)


# ---------------------------------------------------------------- reader


def write_reader(out, files, title):
    imgs = "\n".join(
        f'<img src="{html.escape(f.name)}" alt="page {n}" loading="lazy">' for n, f in enumerate(files, 1)
    )
    page = f"""<!doctype html>
<html lang="th"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{html.escape(title)}</title>
<style>
body{{margin:0;background:#111;color:#ddd;font-family:sans-serif}}
main{{max-width:900px;margin:0 auto}}
img{{display:block;width:100%;height:auto;margin:0 0 6px}}
p{{text-align:center;padding:16px;font-size:14px}}
</style></head><body><main>
{imgs}
<p>{len(files)} หน้า</p>
</main></body></html>
"""
    (out / "reader.html").write_text(page, encoding="utf-8")


def write_cbz(out, files, name):
    path = out / f"{name}_th.cbz"
    with zipfile.ZipFile(path, "w", zipfile.ZIP_STORED) as z:  # pictures are packed already
        for n, f in enumerate(files, 1):
            z.write(f, f"{n:04d}{f.suffix.lower()}")
    return path


# ---------------------------------------------------------------- the job


def font_file(src):
    want = os.environ.get("FONT", "").strip()
    if want:
        for p in (pathlib.Path(src) / want, pathlib.Path(want).expanduser()):
            if p.is_file() and p.suffix.lower() in (".ttf", ".otf"):
                return str(p)
        fail(f"FONT not found (push the .ttf/.otf into the project): {want}")
    for p in FONTS:
        if pathlib.Path(p).is_file():
            return p
    fail("no Thai font: sudo apt install fonts-noto-core fonts-thai-tlwg")


def manga(src, out):
    out = pathlib.Path(out)
    src_lang = env_choice("FROM", "auto", ("auto", *LANGS))
    sfx = os.environ.get("SFX", "0").strip() == "1"
    minsize = env_int("MINSIZE", 14, 8, 60)
    vl = env_choice("VL", "4b", tuple(VL_MODELS))
    font_path = font_file(src)
    t0 = time.time()
    with tempfile.TemporaryDirectory() as tmp:
        files = pages(src, tmp)
        fixed = pathlib.Path(src) / TXT if pathlib.Path(src).is_dir() else None
        if fixed and fixed.is_file():
            print(f"{TXT} found: setting its Thai as written, no model", flush=True)
            given = read_txt(fixed)
            rows = {f: given.get(f.name, []) for f in files}
            missing = [f.name for f in files if f.name not in given]
            if missing:
                print(f"not in {TXT} (left as they are): {', '.join(missing[:10])}", flush=True)
        else:
            print(f"{len(files)} page(s); reading with Qwen3-VL-{vl.upper()}", flush=True)
            found = read_pages(files, vl, src_lang, sfx)
            todo = {f: p for f, p in found.items() if p}
            thai = translate_pages(todo, src_lang) if todo else {}
            rows = {
                f: [(*p[:4], p[4], t) for p, t in zip(found[f], thai.get(f, []), strict=True)]
                for f in files
            }  # fmt: skip
        done = []
        for f in files:
            dest = out / f"{f.stem}_th{f.suffix.lower()}"
            render(f, rows[f], dest, font_path, minsize)
            done.append(dest)
        write_txt(
            out / TXT,
            [(f.name, p[:4], p[4], p[5]) for f in files for p in rows[f]],
        )
    name = pathlib.Path(src).stem
    cbz = write_cbz(out, done, name)
    write_reader(out, done, f"{name} (ไทย)")
    count = sum(len(r) for r in rows.values())
    empty = sum(1 for r in rows.values() for p in r if not p[5])
    print(
        f"done: {len(done)} page(s), {count} piece(s) of text, {empty} left untranslated, "
        f"in {time.time() - t0:.0f}s -> {cbz.name}, reader.html, {TXT}", flush=True,
    )  # fmt: skip
