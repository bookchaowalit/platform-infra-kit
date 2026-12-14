"""prod-ai article: a blog article and a newsletter from what is said in a video or recording.

  prod-ai article <input> <out>

For each video and audio file: Whisper writes down what is said (or a pushed
<name>.txt script / <name>.srt is used, spelled as written), and a small
language model (Qwen3-4B-Instruct, 4-bit, the one prod ai posttext uses)
writes from it, in Thai by default. Offline on the GPU; nothing is sent anywhere.
A long talk is first summed up part by part, then written from the notes.

Output per file (<name> = the file's name without its extension):
  <name>_article.md     the article: title, opening, sections with headings,
                        closing; the video's pictures in it (WITH_PICTURES=1)
  <name>_article.html   the same as HTML, to paste into a blog or website
  <name>_newsletter.txt subject line, preview text and a short email
  <name>_meta.txt       SEO title, URL slug, meta description, tags
  <name>_1.jpg ...      pictures from the video, used in the article
  <name>_said.txt       what was heard, with times
article.txt lists everything, and numbers in the text that were never said
(check those before publishing: the model can get a detail wrong).

Settings (prod ai article <project> KEY=VALUE):
  TEXT_LANG=th    language it is written in (th, en ...)
  BRIEF='...'     facts to use as given: shop, offer, link, call to action
  TONE=friendly   friendly, fun, pro, calm or bold
  LENGTH=medium   short (about 300 words), medium (600) or long (1000)
  KIND=both       article, newsletter or both
  WITH_PICTURES=1 pictures from the video in the article (0: none)
  SUB_LANG=auto   language spoken; MODEL=large-v3 (Whisper)
  SHOP=<name>     fix misheard words with the shop's word list
                  ~/art/clipshop/<name>/fixes.txt (the one clipshop live keeps)
  FIX='a=b,...'   more fixes, heard=right; a pushed fixes.txt is used too
Word fixes are lines heard=right, the longest tried first. They are made in what
was heard before the model writes, and again in what it wrote.
"""

import gc
import json
import os
import pathlib
import re
import subprocess
import sys
import time

from prod_ai import AUDIO, VIDEO, env_int, inputs, load_audio, whisper_model
from prod_posttext import LANGS, TONES, ask, duration, has_sound, load_llm, script_lines

WORDS = {"short": 300, "medium": 600, "long": 1000}
PART = 5000  # characters of transcript per note-taking pass
NOTES = """Below is part {n} of {total} of what is said in a {kind}. Write short notes of
its points, facts, steps, numbers and examples, in {lang}, as a list of lines starting
with "- ". Keep every number and name exactly as said. Add nothing that is not said.

What is said:
{text}"""
ARTICLE = """You write blog articles for a small creator business. Turn what is said
in a {kind} into a blog article in {lang}.

{brief}What is said{notes_word}:
{text}

Write about {words} words in {lang}, {tone}. Format, in Markdown:
# <a clear title that says what the reader gets, at most 70 characters>

<an opening paragraph of 2-3 sentences: who it is for and what they will learn>

## <section heading>
<one or two paragraphs>

(3 to 6 sections, in the order the talk goes)

## <a closing heading>
<a short wrap-up{cta}>

Rules: use only what is said and the brief; never invent facts, numbers, prices,
names, links or advice the speaker did not give, and never change a number (two
years stays two years). Use a numbered list only where the speaker gives steps in
order; most sections are one or two paragraphs. Write it as an article for reading, not as a transcript: no
"in this video", no "as I said". Plain words. Output only the Markdown."""
NEWSLETTER = """You write the email newsletter of a small creator business. Write one
email in {lang} from this article, {tone}.

{brief}Article:
{article}

Output exactly this, nothing else:
Subject: <subject line, at most 60 characters, makes people open it>
Preview: <preview text, at most 100 characters>

<the email: a greeting, 2-4 short paragraphs with the main points, then{cta}
a sign-off; about 150 words>"""
META = """For this blog article in {lang}, give search-engine details as JSON only:
{{"seo_title": "<at most 60 characters>", "slug": "<url-slug-in-english-lowercase-with-dashes>",
"description": "<meta description, at most 155 characters, in {lang}>",
"tags": ["<3 to 6 tags in {lang}>"]}}

Article:
{article}"""


def settings():
    tone = os.environ.get("TONE", "friendly").strip().lower()
    if tone not in TONES:
        sys.exit(f"TONE must be one of {', '.join(TONES)}: {tone}")
    length = os.environ.get("LENGTH", "medium").strip().lower()
    if length not in WORDS:
        sys.exit(f"LENGTH must be short, medium or long: {length}")
    kind = os.environ.get("KIND", "both").strip().lower()
    if kind not in ("article", "newsletter", "both"):
        sys.exit(f"KIND must be article, newsletter or both: {kind}")
    return {
        "lang": os.environ.get("TEXT_LANG", "th").strip().lower(),
        "brief": " ".join(os.environ.get("BRIEF", "").split())[:600],
        "tone": tone,
        "words": WORDS[length],
        "kind": kind,
        "pictures": env_int("WITH_PICTURES", 1, range(2)),
        "spoken": os.environ.get("SUB_LANG", "auto"),
    }


def word_fixes(src):
    """{heard: right} from SHOP's word list, a pushed fixes.txt and FIX=."""
    lists = []
    shop = os.environ.get("SHOP", "").strip()
    if shop:
        if not re.fullmatch(r"[A-Za-z0-9._-]+", shop) or shop.startswith("."):
            sys.exit(f"SHOP: letters, digits, . _ - only: {shop}")
        p = pathlib.Path.home() / "art" / "clipshop" / shop / "fixes.txt"
        if not p.is_file():
            sys.exit(f"SHOP={shop}: no word list at {p}")
        lists.append(p)
    src = pathlib.Path(src)
    pushed = (src if src.is_dir() else src.parent) / "fixes.txt"
    if pushed.is_file():
        lists.append(pushed)
    lines = [ln for p in lists for ln in p.read_text(encoding="utf-8").splitlines()]
    lines += os.environ.get("FIX", "").split(",")
    fixes = {}
    for line in lines:
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        heard, right = (x.strip() for x in line.split("=", 1))
        if heard and heard != right:
            fixes[heard] = right
    return fixes


def fix_words(text, fixes):
    """Each heard word as the right one, longest first, in one pass."""
    if not fixes or not text:
        return text
    pattern = "|".join(re.escape(w) for w in sorted(fixes, key=len, reverse=True))
    return re.sub(pattern, lambda m: fixes[m.group(0)], text)


def listen(files, s, durs):
    """{file: [(start, end, text)]}: a pushed script or subtitles, else Whisper."""
    out, todo = {}, []
    for f in files:
        given = script_lines(f, durs[f])
        if given:
            out[f] = given
            print(f"{f.name}: what is said taken from the pushed script", flush=True)
        elif f.suffix.lower() in AUDIO or has_sound(f):
            todo.append(f)
        else:
            print(f"{f.name}: no sound and no script, skipped", flush=True)
    if not todo:
        return out
    name = os.environ.get("MODEL", "large-v3")
    model = whisper_model(name)
    print(f"MODEL whisper {name} on cuda", flush=True)
    for f in todo:
        t0 = time.time()
        segments, info = model.transcribe(
            load_audio(f),
            language=None if s["spoken"] == "auto" else s["spoken"],
            beam_size=5,
            vad_filter=True,
            condition_on_previous_text=False,
            temperature=0.0,  # one try: retries doubled the time on Thai, same words
        )
        out[f] = [(g.start, g.end, g.text.strip()) for g in segments if g.text.strip()]
        print(
            f"{f.name}: {info.duration:.0f}s, {sum(len(t) for _, _, t in out[f])} "
            f"characters said ({info.language}), in {time.time() - t0:.0f}s",
            flush=True,
        )
    del model
    gc.collect()
    return out


def pictures(f, length, out, count=3):
    """count pictures from a video, each the most typical frame near 20/50/80%."""
    if f.suffix.lower() not in VIDEO or length < 2:
        return []
    made = []
    for i, at in enumerate([0.2, 0.5, 0.8][:count], 1):
        dest = out / f"{f.stem}_{i}.jpg"
        subprocess.run(
            ["ffmpeg", "-hide_banner", "-nostdin", "-loglevel", "error", "-y",
             "-ss", f"{max(0.0, length * at - 1):.2f}", "-i", str(f),
             "-vf", "thumbnail=30,scale='min(1600,iw)':-2", "-frames:v", "1", "-q:v", "3",
             str(dest)],
            check=False,
        )  # fmt: skip
        if dest.is_file():
            made.append(dest)
    return made


def with_pictures(md, pics, title):
    """The first picture after the opening, the others spread between sections."""
    if not pics:
        return md
    parts = re.split(r"(?m)^(?=## )", md)
    head, sections = parts[0], parts[1:]
    head = head.rstrip() + f"\n\n![{title}]({pics[0].name})\n\n"
    rest, used = pics[1:], set()
    for k, pic in enumerate(rest):
        at = round((k + 1) * len(sections) / (len(rest) + 1))
        if 0 < at < len(sections) and at not in used:
            used.add(at)
            sections[at] = f"![{title}]({pic.name})\n\n" + sections[at]
    return head + "".join(sections)


def tidy_md(text):
    text = str(text or "").replace("\r", "").strip()
    text = re.sub(r"^```(?:markdown|md)?\s*\n|\n```\s*$", "", text).strip()
    if not text.startswith("# "):  # a title line the model left out
        first, _, rest = text.partition("\n")
        text = "# " + first.lstrip("# ").strip() + "\n" + rest
    text = "\n".join(line.rstrip() for line in text.splitlines())
    return re.sub(r"\n{3,}", "\n\n", text) + "\n"


THAI_DIGITS = {
    "ศูนย์": 0, "หนึ่ง": 1, "เอ็ด": 1, "สอง": 2, "ยี่": 2, "สาม": 3, "สี่": 4,
    "ห้า": 5, "หก": 6, "เจ็ด": 7, "แปด": 8, "เก้า": 9,
}  # fmt: skip
THAI_UNITS = {
    "สิบ": 10,
    "ร้อย": 100,
    "พัน": 1000,
    "หมื่น": 10**4,
    "แสน": 10**5,
    "ล้าน": 10**6,
}
THAI_NUMBER = re.compile("(?:" + "|".join([*THAI_DIGITS, *THAI_UNITS]) + ")+")


def thai_numbers(text):
    """Numbers said in Thai words (สิบสอง 12, สามแสน 300000), as digits."""
    out = []
    words = re.compile(
        "|".join(sorted([*THAI_DIGITS, *THAI_UNITS], key=len, reverse=True))
    )
    for run in THAI_NUMBER.findall(text):
        total, part, digit = 0, 0, None
        for w in words.findall(run):
            if w in THAI_DIGITS:
                digit = THAI_DIGITS[w]
            elif w == "ล้าน":
                total = (total + part + (digit or 0)) * 10**6
                part, digit = 0, None
            else:
                part += (1 if digit is None else digit) * THAI_UNITS[w]
                digit = None
        value = total + part + (digit or 0)
        if value or run == "ศูนย์":
            out.append(str(value))
    return out


def numbers_not_said(text, said):
    """Numbers in the text that are not in what was said (a check for the reader)."""
    said = re.sub(r"(?<=\d),(?=\d{3})", "", said)
    text = re.sub(r"(?<=\d),(?=\d{3})", "", text)  # 300,000 is 300000
    have = set(re.findall(r"\d+(?:\.\d+)?", said)) | set(thai_numbers(said))
    text = re.sub(r"\(.*?\.jpg\)", "", text)
    text = re.sub(r"(?m)^(?:\s*|#+\s*)\d+\.\s", "", text)  # list and heading numbers
    got = re.findall(r"\d+(?:\.\d+)?", text)
    return sorted({n for n in got if n not in have}, key=lambda n: (len(n), n))


def html(md, title):
    from markdown_it import MarkdownIt

    body = MarkdownIt("commonmark").render(md)
    return (
        f'<!DOCTYPE html>\n<html><head><meta charset="utf-8"><title>{title}</title>'
        '<meta name="viewport" content="width=device-width, initial-scale=1">'
        "<style>body{font-family:system-ui,sans-serif;max-width:42rem;margin:2rem auto;"
        "padding:0 1rem;line-height:1.7}img{max-width:100%;border-radius:8px}</style>"
        f"</head><body>\n{body}</body></html>\n"
    )


def stamp(t):
    return f"{int(t) // 60:02}:{int(t) % 60:02}"


def article(src, out):
    s = settings()
    out = pathlib.Path(out)
    out.mkdir(parents=True, exist_ok=True)
    files = inputs(src, VIDEO | AUDIO)
    durs = {f: duration(f) for f in files}
    heard = listen(files, s, durs)
    fixes = word_fixes(src)
    if fixes:
        heard = {
            f: [(a, b, fix_words(t, fixes)) for a, b, t in v] for f, v in heard.items()
        }
        print(f"word fixes: {len(fixes)}", flush=True)
    if not any(heard.get(f) for f in files):
        sys.exit(
            "nothing said in any file: push a video with speech, or its script as <name>.txt"
        )
    tok, model = load_llm()
    lang = LANGS.get(s["lang"], s["lang"])
    tone = TONES[s["tone"]]
    brief = (
        f"Brief from the business (use these facts as given):\n{s['brief']}\n\n"
        if s["brief"]
        else ""
    )
    cta = ", and the call to action from the brief" if s["brief"] else ""
    report = [
        "prod ai article: a blog article and a newsletter from what is said",
        f"settings: TEXT_LANG={s['lang']} TONE={s['tone']} LENGTH={s['words']} words KIND={s['kind']}"
        + (f" BRIEF='{s['brief']}'" if s["brief"] else "")
        + (f" word fixes: {len(fixes)}" if fixes else ""),
        "",
    ]
    done = 0
    for f in files:
        lines = heard.get(f) or []
        if not lines:
            continue
        t0 = time.time()
        said = "\n".join(t for _, _, t in lines)
        (out / f"{f.stem}_said.txt").write_text(
            "\n".join(f"[{stamp(a)}] {t}" for a, _, t in lines) + "\n", encoding="utf-8"
        )
        kind = "video" if f.suffix.lower() in VIDEO else "recording"
        text, notes_word = said, ""
        if len(said) > PART * 1.3:  # a long talk: notes part by part, then write
            chunks, cur = [], ""
            for _, _, t in lines:
                if len(cur) + len(t) > PART and cur:
                    chunks.append(cur)
                    cur = ""
                cur += t + "\n"
            chunks.append(cur)
            notes = [
                ask(
                    tok,
                    model,
                    NOTES.format(n=i, total=len(chunks), kind=kind, lang=lang, text=c),
                    700,
                )
                for i, c in enumerate(chunks, 1)
            ]
            text, notes_word = "\n".join(n.strip() for n in notes), " (notes, in order)"
            print(f"{f.name}: {len(chunks)} parts summed up", flush=True)
        report.append(f"== {f.name}: {len(said)} characters said")
        prompt = ARTICLE.format(
            kind=kind, lang=lang, brief=brief, text=text, notes_word=notes_word,
            words=s["words"], tone=tone, cta=cta,
        )  # fmt: skip
        # always written: the newsletter is made from it too
        md = tidy_md(ask(tok, model, prompt, int(s["words"] * 2.5) + 300))
        md = fix_words(md, fixes)
        mail = ""
        title = md.splitlines()[0].lstrip("# ").strip()
        if s["kind"] in ("article", "both"):
            pics = pictures(f, durs[f], out) if s["pictures"] else []
            full = with_pictures(md, pics, title)
            (out / f"{f.stem}_article.md").write_text(full, encoding="utf-8")
            (out / f"{f.stem}_article.html").write_text(
                html(full, title), encoding="utf-8"
            )
            meta = {}
            m = re.search(
                r"\{.*\}",
                ask(tok, model, META.format(lang=lang, article=md[:4000]), 300),
                re.DOTALL,
            )
            try:
                meta = json.loads(m.group(0)) if m else {}
            except json.JSONDecodeError:
                meta = {}
            if isinstance(meta, dict) and meta:
                slug = re.sub(
                    r"[^a-z0-9]+", "-", str(meta.get("slug", "")).lower()
                ).strip("-")[:80]
                tags = [str(t).strip() for t in meta.get("tags", []) if str(t).strip()][
                    :6
                ]
                (out / f"{f.stem}_meta.txt").write_text(
                    f"SEO title: {str(meta.get('seo_title', title))[:60]}\n"
                    f"Slug: {slug}\n"
                    f"Description: {str(meta.get('description', ''))[:155]}\n"
                    f"Tags: {', '.join(tags)}\n",
                    encoding="utf-8",
                )
            report += [f"-- article ({len(md)} characters, {len(pics)} pictures)", full]
        if s["kind"] in ("newsletter", "both"):
            mail = ask(
                tok,
                model,
                NEWSLETTER.format(
                    lang=lang, tone=tone, brief=brief, article=md, cta=cta
                ),
                700,
            ).strip()
            mail = re.sub(r"^```\w*\s*\n|\n```\s*$", "", mail).strip()
            mail = fix_words(mail, fixes)
            (out / f"{f.stem}_newsletter.txt").write_text(mail + "\n", encoding="utf-8")
            report += ["-- newsletter", mail]
        odd = numbers_not_said(md + "\n" + mail, said + " " + s["brief"])
        if odd:
            report.append(
                f"!! numbers not in what was said (check them): {', '.join(odd)}"
            )
        report.append("")
        done += 1
        print(f"{f.name}: written in {time.time() - t0:.0f}s", flush=True)
    del model
    gc.collect()
    report += [
        "Read it before publishing: the models can get a detail wrong.",
        "Models: Whisper large-v3 (MIT), Qwen3-4B-Instruct-2507 (Apache-2.0), offline.",
    ]
    (out / "article.txt").write_text("\n".join(report) + "\n", encoding="utf-8")
    print(f"articles for {done} of {len(files)} file(s)", flush=True)
