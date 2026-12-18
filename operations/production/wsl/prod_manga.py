"""prod-ai manga: comic and manga pages translated into Thai, the Thai set back
in the speech bubbles (offline, on the GPU, free).

  prod-ai manga <project-folder> <out>

Push the pages as pictures (named so they sort in reading order: 001.jpg,
002.jpg ...) or as a .cbz or .zip of them. For each page:

  1. Qwen3-VL-4B (Apache 2.0) finds every piece of text (speech and thought
     bubbles, captions, signs, sound effects) and reads it.
  2. A whole page is translated at a time, so each line keeps its context:
     English by Typhoon Translate 1.5 (SCB 10X, made for English <-> Thai),
     other languages by Qwen3-4B (Apache 2.0, the model prod ai clips uses).
  3. The original letters are wiped (painted with the bubble's own colour, or
     filled from the art around them) and the Thai is set in Sarabun, following the
     bubble's round shape, one letter size for the whole page, with a white edge
     where it sits on art.

Fixed translation: edit the Thai (after the last " | ") in manga.txt, push it
back into the project (prod push <project> manga.txt) and run again: the job
then sets those lines as written and runs no model (a minute, not many).

Settings (prod ai manga <project> KEY=VALUE):
  FROM=auto       ja, en, zh, ko or auto: the language on the pages
  SFX=0           1 also translates sound effects drawn as words (on the art)
  FONT=sarabun    sarabun (easiest to read), mali (rounded, comic), itim (hand-lettered,
                  narrow) or kanit; or a .ttf/.otf pushed into the project
  MINSIZE=14      the smallest letter size, in pixels; a line that does not fit
                  at that size runs over its box a little instead
  LLM=qwen        English through Qwen3-4B too (default: Typhoon Translate)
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
# Typhoon Translate 1.5 by SCB 10X: English <-> Thai (Apache-2.0 on the model page;
# its card also names the Gemma terms; OpenTyphoon terms apply)
TYPHOON = ("scb10x/typhoon-translate1.5-4b", "c6cc4d3955392634c67158043d947097aa5d8c09")
LANGS = {"ja": "Japanese", "en": "English", "zh": "Chinese", "ko": "Korean"}
# Thai comic fonts (SIL OFL, from google/fonts, fetched by ai-setup); each has ! ? . too
FONT_DIR = pathlib.Path.home() / ".local/share/prod/fonts"
FONT_NAMES = {
    "sarabun": "Sarabun-SemiBold.ttf",  # plain and the easiest to read (default)
    "mali": "Mali-SemiBold.ttf",  # rounded, a comic feel; runs wider
    "itim": "Itim-Regular.ttf",  # hand-lettered; narrow, fits small bubbles
    "kanit": "Kanit-Medium.ttf",  # bold modern headings
}
FALLBACK_FONT = "/usr/share/fonts/truetype/tlwg/Waree-Bold.ttf"  # fonts-thai-tlwg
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
    files = (
        [src] if src.is_file() else sorted(src.iterdir(), key=lambda p: natural(p.name))
    )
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
        x2, y2 = min(width, round(x2)), min(height, round(y2))
        text = " ".join(text.split())
        if x2 - x1 < 4 or y2 - y1 < 4 or not text:
            continue
        out.append((x1, y1, x2, y2, text))
    return out


def read_pages(files, vl, src_lang, sfx):
    """{page: [(x1, y1, x2, y2, text)]}; the vision model then freed."""
    import torch
    from PIL import Image
    from transformers import (
        AutoModelForImageTextToText,
        AutoProcessor,
        BitsAndBytesConfig,
    )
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
        answer = proc.batch_decode(
            ids[:, inp["input_ids"].shape[1] :], skip_special_tokens=True
        )[0]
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
        if (
            str(k).isdigit()
            and 1 <= int(k) <= count
            and isinstance(v, str)
            and v.strip()
        ):
            out[int(k)] = " ".join(v.split())
    return out


def is_english(texts):
    letters = [c for t in texts for c in t if c.isalpha()]
    return bool(letters) and sum(c.isascii() for c in letters) / len(letters) > 0.8


EN_RULES = """Translate the following English comic dialogue into Thai, strictly following the rules below and return only the translated text.
Rules:
1. Each numbered line is one speech bubble. Answer with the same numbers, one line each: "1. ...".
2. Write casual spoken Thai as a Thai comic prints it, with pronouns and particles that fit the speaker.
3. This is adult fiction for a private adult reader: keep the tone, slang, heat and explicit words as written.
4. Keep each line about as short as the original. Write names in Thai letters.
Source Text:
{lines}"""


def parse_lines(answer, count):
    out = {}
    for m in re.finditer(r"^\s*(\d+)[.)]\s*(.+?)\s*$", answer, re.MULTILINE):
        n = int(m.group(1))
        if 1 <= n <= count and m.group(2).strip():
            out[n] = " ".join(m.group(2).split())
    return out


def load_typhoon():
    import torch
    from transformers import AutoModelForCausalLM, AutoTokenizer, BitsAndBytesConfig

    t0 = time.time()
    model_id, rev = TYPHOON
    tok = AutoTokenizer.from_pretrained(model_id, revision=rev)
    quant = BitsAndBytesConfig(
        load_in_4bit=True,
        bnb_4bit_quant_type="nf4",
        bnb_4bit_compute_dtype=torch.float16,
    )
    model = AutoModelForCausalLM.from_pretrained(
        model_id, revision=rev, quantization_config=quant, device_map="cuda:0"
    ).eval()
    print(f"MODEL {model_id} (4-bit) loaded in {time.time() - t0:.0f}s", flush=True)
    return tok, model


def translate_pages(found, src_lang):
    """{page: [Thai per piece]} ("" where the model gave nothing); the models then freed.

    English goes to Typhoon Translate 1.5 (made for English <-> Thai: tighter,
    more natural Thai); every other language to Qwen3-4B."""
    import torch

    from prod_clips import ask, load_llm

    english = {
        f
        for f, p in found.items()
        if src_lang == "en" or (src_lang == "auto" and is_english([x[4] for x in p]))
    }
    out = {}
    for group in ("en", "other"):
        todo = {f: p for f, p in found.items() if (f in english) == (group == "en")}
        if not todo:
            continue
        if group == "en" and os.environ.get("LLM", "").strip().lower() != "qwen":
            tok, model = load_typhoon()
            prompt, parse = EN_RULES, parse_lines
            src = "English"
        else:
            tok, model = load_llm()
            prompt, parse = TRANSLATE, parse_numbered
            src = LANGS.get(src_lang, "Japanese, English, Chinese or Korean")
        for f, pieces in todo.items():
            texts = [p[4] for p in pieces]
            done = []
            for i in range(0, len(texts), 20):
                chunk = texts[i : i + 20]
                numbered = "\n".join(f"{n}. {t}" for n, t in enumerate(chunk, 1))
                got = parse(
                    ask(tok, model, prompt.format(src=src, lines=numbered)), len(chunk)
                )
                for n, t in enumerate(chunk, 1):  # a missing line: ask for it alone
                    if not got.get(n):
                        got[n] = parse(
                            ask(tok, model, prompt.format(src=src, lines=f"1. {t}")), 1
                        ).get(1, "")
                done += [got[n] for n in range(1, len(chunk) + 1)]
            out[f] = done
            print(
                f"{f.name}: translated {sum(1 for t in done if t)}/{len(done)}",
                flush=True,
            )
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
        lines.append(
            f"{name} | {x1},{y1},{x2},{y2} | {clean_field(orig)} | {clean_field(thai)}\n"
        )
    pathlib.Path(path).write_text("".join(lines), encoding="utf-8")


def read_txt(path):
    """manga.txt -> {page name: [(x1, y1, x2, y2, original, thai)]}."""
    out = {}
    for n, line in enumerate(
        pathlib.Path(path).read_text(encoding="utf-8-sig").splitlines(), 1
    ):
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        parts = line.split(" | ")
        if len(parts) < 4:
            fail(f"{TXT} line {n}: needs page | box | original | Thai")
        name, box, orig, thai = (
            parts[0].strip(),
            parts[1],
            " | ".join(parts[2:-1]),
            parts[-1],
        )
        try:
            x1, y1, x2, y2 = (int(v) for v in box.split(","))
        except ValueError:
            fail(f"{TXT} line {n}: the box must be x1,y1,x2,y2: {box}")
        out.setdefault(name, []).append((x1, y1, x2, y2, orig.strip(), thai.strip()))
    return out


# ---------------------------------------------------------------- 3. setting the Thai


def printable(text):
    """Full-width marks the Thai font lacks (！？… 、) as plain ones; CJK letters left
    by a lazy translation dropped (they would show as empty boxes)."""
    t = (
        unicodedata.normalize("NFKC", text)
        .replace("、", " ")
        .replace("。", " ")
        .replace("〜", "~")
    )
    t = re.sub(r"[　-ヿ㐀-鿿가-힯「」『』【】]", "", t)
    return " ".join(t.split())


def find_bubble(img, box):
    """The bubble round a piece of text, as (x0, y0, inside, hull, paper) over a
    part of the page (inside: the bubble's paper with its letters, off the
    outline; hull: the outline's hull), or None when the text is not in a
    closed light bubble (on the art, or a see-through bubble over a light picture).

    The paper's colour is taken from the box (its lightest common shade, so a
    tinted or see-through bubble works too); the patch of that colour round the
    box, with the letters' holes filled, is the bubble."""
    import cv2

    x1, y1, x2, y2 = box
    h, w = img.shape[:2]
    gray_all = cv2.cvtColor(img, cv2.COLOR_RGB2GRAY)
    inbox = gray_all[y1:y2, x1:x2]
    paper = float(np.percentile(inbox, 80))
    if paper < 150 or (inbox > paper - 30).mean() < 0.4:
        return None  # dark, or mostly art: no paper round the letters
    side = max(x2 - x1, y2 - y1)

    def patch(ex_x, ex_y):
        X1, Y1, X2, Y2 = (
            max(0, x1 - ex_x),
            max(0, y1 - ex_y),
            min(w, x2 + ex_x),
            min(h, y2 + ex_y),
        )
        gray = gray_all[Y1:Y2, X1:X2]
        light = (np.abs(gray.astype(int) - paper) < 28).astype(np.uint8)
        n, labels, stats, _ = cv2.connectedComponentsWithStats(light, connectivity=4)
        sub = labels[y1 - Y1 : y2 - Y1, x1 - X1 : x2 - X1]
        ids, counts = np.unique(sub[sub > 0], return_counts=True)
        if n < 2 or not len(ids):
            return None
        lab = int(ids[np.argmax(counts)])
        return (X1, Y1, X2, Y2), gray, labels == lab, stats[lab]

    for grow in (1, 2.5, 5):  # look wider until the patch closes inside the search area
        got = patch(int(side * grow), int(side * grow))
        if got is None:
            return None
        (X1, Y1, X2, Y2), gray, comp, (l, t, bw, bh, _area) = got
        edges = (X1 + l == 0) + (Y1 + t == 0) + (X1 + l + bw == w) + (Y1 + t + bh == h)
        if edges >= 2:
            return None  # the page's margin or a sky, not a bubble
        open_side = (
            (l == 0 and X1 > 0) or (t == 0 and Y1 > 0)
            or (l + bw == X2 - X1 and X2 < w) or (t + bh == Y2 - Y1 and Y2 < h)
        )  # fmt: skip
        if not open_side:
            break
    else:
        return None  # a see-through bubble over something as light (a window, a sky)
    labels, lab = comp.astype(np.uint8), 1
    contours, _ = cv2.findContours(
        (labels == lab).astype(np.uint8), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE
    )
    inside = np.zeros(gray.shape, np.uint8)
    cv2.drawContours(
        inside, contours, -1, 1, thickness=cv2.FILLED
    )  # letters' holes filled
    if inside.sum() < 0.5 * (x2 - x1) * (y2 - y1):
        return None
    ys, xs = np.nonzero(inside)
    off = np.hypot(xs.mean() + X1 - (x1 + x2) / 2, ys.mean() + Y1 - (y1 + y2) / 2)
    if off > 0.5 * max(x2 - x1, y2 - y1):
        return None  # the patch runs on into something as light below or beside it
    hull = np.zeros(
        gray.shape, np.uint8
    )  # its outline's hull: takes in letters at the edge
    cv2.fillPoly(hull, [cv2.convexHull(max(contours, key=cv2.contourArea))], 1)
    inside = cv2.erode(
        inside, np.ones((3, 3), np.uint8), iterations=2
    )  # off the outline
    return X1, Y1, inside > 0, hull > 0, paper


def wipe(img, box):
    """Wipe the letters; returns (kind, text colour, outline?, room).

    room = (x0, y0, mask): where the Thai may go. In a bubble every mark inside
    it is wiped (the model's box can miss a letter's edge), filled in from the
    paper round it so a tinted or shaded bubble stays smooth, and the room is
    the bubble's whole inside (Thai runs wider than the original, and a round
    bubble gives short lines at its top and bottom). On the art: the letters
    are found by their contrast with the art round them and filled in from it;
    the room is the box."""
    import cv2

    x1, y1, x2, y2 = box
    found = find_bubble(img, box)
    if found:
        X1, Y1, inside, hull, paper = found
        hh, ww = inside.shape
        crop = img[Y1 : Y1 + hh, X1 : X1 + ww]
        gray = cv2.cvtColor(crop, cv2.COLOR_RGB2GRAY)
        near = np.zeros_like(
            inside
        )  # round the box: the model's box can cut a line's ends
        ex, ey = int((x2 - x1) * 0.15), int((y2 - y1) * 0.35)
        near[
            max(0, y1 - Y1 - ey) : y2 - Y1 + ey, max(0, x1 - X1 - ex) : x2 - X1 + ex
        ] = True
        edge = hull & near & ~inside
        ink = (inside & (np.abs(gray.astype(int) - paper) >= 28)) | (
            edge & (gray < paper - 60)
        )
        keep = inside | edge
        ink = (
            cv2.dilate(ink.astype(np.uint8), np.ones((3, 3), np.uint8), iterations=2)
            & keep
        )
        img[Y1 : Y1 + hh, X1 : X1 + ww] = cv2.inpaint(
            crop, ink.astype(np.uint8), 4, cv2.INPAINT_TELEA
        )
        ys, xs = np.nonzero(inside)
        margin = max(3, int(0.06 * min(ys.max() - ys.min(), xs.max() - xs.min())))
        room = (
            cv2.erode(
                inside.astype(np.uint8), np.ones((3, 3), np.uint8), iterations=margin
            )
            > 0
        )
        if room.sum() < 0.3 * (x2 - x1) * (y2 - y1):
            room = np.zeros_like(inside)
            room[y1 - Y1 : y2 - Y1, x1 - X1 : x2 - X1] = True
            room &= inside
        ys, xs = np.nonzero(room)
        if not len(xs):
            return (
                "bubble",
                (20, 20, 20),
                True,
                (x1, y1, np.ones((y2 - y1, x2 - x1), bool)),
            )
        bx1, by1, bx2, by2 = xs.min(), ys.min(), xs.max() + 1, ys.max() + 1
        return (
            "bubble",
            (20, 20, 20),
            False,
            (X1 + bx1, Y1 + by1, room[by1:by2, bx1:bx2]),
        )
    # the model's boxes run tight: take a margin
    pad = max(6, int(0.12 * min(x2 - x1, y2 - y1)))
    X1, Y1 = max(0, x1 - pad), max(0, y1 - pad)
    X2, Y2 = min(img.shape[1], x2 + pad), min(img.shape[0], y2 + pad)
    crop = img[Y1:Y2, X1:X2]
    gray = cv2.cvtColor(crop, cv2.COLOR_RGB2GRAY)
    base = cv2.medianBlur(gray, 31 if min(gray.shape) > 40 else 7)
    ink = (np.abs(gray.astype(int) - base.astype(int)) > 45).astype(np.uint8)
    ink = cv2.dilate(ink, np.ones((3, 3), np.uint8), iterations=2)
    img[Y1:Y2, X1:X2] = cv2.inpaint(crop, ink, 5, cv2.INPAINT_TELEA)
    return "art", (20, 20, 20), True, (x1, y1, np.ones((y2 - y1, x2 - x1), bool))


def thai_words(text):
    """Pieces a line may break between (Thai has no spaces between words)."""
    try:
        from pythainlp.tokenize import word_tokenize

        return [w for w in word_tokenize(text, engine="newmm", keep_whitespace=True)]
    except Exception:  # noqa: BLE001  no pythainlp: break between letters, not inside one
        return re.findall(r".[ัิ-ฺ็-๎]*", text)


def spans(mask, top, lh):
    """(left, right) free across every row of a line band, around the middle."""
    h, w = mask.shape
    a, b = (
        int(top + lh * 0.15),
        int(top + lh * 0.85),
    )  # the letters' body, not the line gap
    if a < 0 or b > h:
        return None
    band = mask[a:b].all(axis=0)
    if not band.any():
        return None
    mid = w // 2
    xs = np.nonzero(band)[0]
    # the free run closest to the middle of the room
    runs = np.split(xs, np.nonzero(np.diff(xs) > 1)[0] + 1)
    run = min(
        runs,
        key=lambda r: (
            0 if r[0] <= mid <= r[-1] else min(abs(r[0] - mid), abs(r[-1] - mid))
        ),
    )
    return int(run[0]), int(run[-1]) + 1


def layout(words, font, mask, lh):
    """[(line, centre x, centre y)] that fits the mask at this size, or None."""
    h = mask.shape[0]
    ys = np.nonzero(mask.any(axis=1))[0]
    if not len(ys):
        return None
    mid = (ys[0] + ys[-1]) / 2
    for k in range(1, max(1, h // lh) + 1):
        top = mid - k * lh / 2
        bands = [spans(mask, top + i * lh, lh) for i in range(k)]
        if any(b is None for b in bands):
            continue
        lines, cur, i = [], "", 0
        ok = True
        for wd in words:
            trial = cur + wd
            if (
                cur.strip()
                and font.getlength(trial.strip()) > bands[i][1] - bands[i][0]
            ):
                lines.append(cur.strip())
                i += 1
                if i >= k:
                    ok = False
                    break
                cur = wd.lstrip()
                if font.getlength(cur) > bands[i][1] - bands[i][0]:
                    ok = False
                    break
            else:
                cur = trial
        if ok and cur.strip():
            if font.getlength(cur.strip()) > bands[i][1] - bands[i][0]:
                continue
            lines.append(cur.strip())
        if not ok or not lines:
            continue
        # centre the lines actually used
        top = mid - len(lines) * lh / 2
        out = []
        for j, ln in enumerate(lines):
            b = spans(mask, top + j * lh, lh) or bands[j]
            out.append((ln, (b[0] + b[1]) / 2, top + lh * (j + 0.5)))
        return out
    return None


def font_at(font_path, size):
    from PIL import ImageFont

    return ImageFont.truetype(font_path, size, layout_engine=ImageFont.Layout.RAQM)


def line_height(size):
    return int(size * 1.4)  # Thai needs room above and below for its marks


def best_size(text, mask, font_path, minsize, maxsize):
    """The largest size whose lines fit the room, or 0 when none down to minsize."""
    words = thai_words(text)
    for size in range(maxsize, minsize - 1, -1):
        if layout(words, font_at(font_path, size), mask, line_height(size)):
            return size
    return 0


def set_lines(pil, x0, y0, mask, text, size, colour, outline, font_path):
    from PIL import ImageDraw

    font = font_at(font_path, size)
    lh = line_height(size)
    placed = layout(thai_words(text), font, mask, lh)
    if (
        not placed
    ):  # too long even small: spread over the room's width, run over a little
        h, w = mask.shape
        lines = wrap(thai_words(text), font, max(w, 40))
        top = h / 2 - len(lines) * lh / 2
        placed = [(ln, w / 2, top + lh * (j + 0.5)) for j, ln in enumerate(lines)]
        outline = True
    draw = ImageDraw.Draw(pil)
    stroke = max(2, size // 6) if outline else 0
    for ln, cx, cy in placed:
        draw.text(
            (x0 + cx, y0 + cy), ln, font=font, fill=colour, anchor="mm",
            stroke_width=stroke, stroke_fill=(255, 255, 255) if colour[0] < 128 else (0, 0, 0),
        )  # fmt: skip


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


def render(page, pieces, out_file, font_path, minsize):
    """pieces: [(x1, y1, x2, y2, original, thai)]; empty Thai: left as it is.

    One letter size for the whole page, as a printed comic has: each bubble's
    largest fitting size is worked out, then all are held to a little over the
    page's middle size (a short "Oh!" is not set huge); a bubble that cannot
    take that size keeps its own smaller one."""
    from PIL import Image

    img = np.array(Image.open(page).convert("RGB"))
    todo = [(*p[:5], printable(p[5])) for p in pieces if printable(p[5])]
    kinds = [wipe(img, p[:4]) for p in todo]
    pil = Image.fromarray(img)
    maxsize = max(
        minsize, min(int(img.shape[0] / 44), 60)
    )  # printed comics: about 1/50 of the page
    rooms = [k[3] for k in kinds]
    sizes = [
        best_size(p[5], r[2], font_path, minsize, maxsize)
        for p, r in zip(todo, rooms, strict=True)
    ]
    fitted = sorted(s for s in sizes if s)
    page_size = fitted[len(fitted) // 2] if fitted else minsize
    cap = max(minsize, int(page_size * 1.1))
    for p, (_kind, colour, outline, _room), (x0, y0, mask), s in zip(
        todo, kinds, rooms, sizes, strict=True
    ):
        set_lines(
            pil,
            x0,
            y0,
            mask,
            p[5],
            min(s, cap) if s else minsize,
            colour,
            outline,
            font_path,
        )
    if out_file.suffix.lower() in (".jpg", ".jpeg"):
        pil.save(out_file, quality=92)
    else:
        pil.save(out_file)


# ---------------------------------------------------------------- reader


def write_reader(out, files, title):
    imgs = "\n".join(
        f'<img src="{html.escape(f.name)}" alt="page {n}" loading="lazy">'
        for n, f in enumerate(files, 1)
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
    with zipfile.ZipFile(
        path, "w", zipfile.ZIP_STORED
    ) as z:  # pictures are packed already
        for n, f in enumerate(files, 1):
            z.write(f, f"{n:04d}{f.suffix.lower()}")
    return path


# ---------------------------------------------------------------- the job


def font_file(src):
    want = os.environ.get("FONT", "").strip() or "sarabun"
    if want.lower() in FONT_NAMES:
        p = FONT_DIR / FONT_NAMES[want.lower()]
        if p.is_file():
            return str(p)
        if pathlib.Path(FALLBACK_FONT).is_file():
            print(f"font {p.name} missing (run ai-setup): using Waree", flush=True)
            return FALLBACK_FONT
        fail("no Thai font: run ai-setup")
    for p in (pathlib.Path(src) / want, pathlib.Path(want).expanduser()):
        if p.is_file() and p.suffix.lower() in (".ttf", ".otf"):
            return str(p)
    fail(
        f"FONT: {', '.join(FONT_NAMES)}, or a .ttf/.otf pushed into the project: {want}"
    )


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
                print(
                    f"not in {TXT} (left as they are): {', '.join(missing[:10])}",
                    flush=True,
                )
        else:
            print(
                f"{len(files)} page(s); reading with Qwen3-VL-{vl.upper()}", flush=True
            )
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
