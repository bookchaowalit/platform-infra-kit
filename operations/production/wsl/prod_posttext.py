"""prod-ai posttext: the text for posting each video or picture, written for each platform.

  prod-ai posttext <input> <out>

For each video and picture: Whisper writes down what is said, a small vision
model (Qwen3-VL-2B) says what is shown in a few frames, and a small language
model (Qwen3-4B-Instruct, 4-bit) writes the post text from both, in Thai by
default. All offline on the GPU, Apache-2.0 models already used by prod ai
clips and prod score; nothing is sent anywhere.

Output per file (<name> = the file's name without its extension):
  <name>_tiktok.txt      short caption with 3-5 hashtags
  <name>_instagram.txt   caption with line breaks and 3-5 hashtags (Instagram takes 5 at most)
  <name>_facebook.txt    longer caption, 0-3 hashtags
  <name>_youtube.txt     first line the title (up to 100 characters), then the
                         description; a video of 1.5 minutes or more with speech
                         gets chapters (00:00 ...) at the end
  <name>_hooks.txt       other first lines to try
posttext.txt lists everything, with what was heard and seen.

What is said comes from Whisper, which misspells some words (Thai most);
push the script as <name>.txt, or subtitles as <name>.srt, with the video and
that is used instead, spelled as written.

prod post <job> --posttext <project>/posttext[/vNNN] sends each platform its
own file (YouTube: the first line as the title); the files can also be edited,
or passed one at a time with --caption-file.

Settings (prod ai posttext <project> KEY=VALUE):
  TEXT_LANG=th   language the text is written in (th, en ...)
  BRIEF='...'    what the post must say: shop name, offer, date, link,
                 call to action; it is used as given, never made up
  TONE=friendly  friendly, fun, pro (professional), calm or bold
  HOOKS=3        other first lines to suggest (0-6)
  SUB_LANG=auto  language spoken (th, en ... auto finds it); MODEL=large-v3
"""

import gc
import json
import os
import pathlib
import re
import unicodedata
import subprocess
import sys
import time

from prod_ai import IMAGE, VIDEO, env_int, inputs, load_audio, whisper_model

LLM_ID = "Qwen/Qwen3-4B-Instruct-2507"  # Apache-2.0, the model prod ai clips uses
LLM_REV = "cdbee75f17c01a7cc42f958dc650907174af0554"
VL_ID = "Qwen/Qwen3-VL-2B-Instruct"  # Apache-2.0, the model prod score uses
VL_REV = "89644892e4d85e24eaac8bacfd4f463576704203"
SAID_MAX = 7000  # characters of transcript given to the writer
CHAPTERS_FROM = 90  # seconds of video before a YouTube description gets chapters
TONES = {
    "friendly": "warm and friendly, like a person talking to a friend",
    "fun": "playful and energetic, light humour, a few emoji",
    "pro": "professional and clear, confident, no slang, at most one emoji",
    "calm": "calm and gentle, simple words, no hype",
    "bold": "bold and direct, short punchy sentences, a strong call to action",
}
# platform: hashtags wanted (fewest, most), caption limit (as prod post checks)
PLATFORMS = {
    "tiktok": ((3, 5), 2200),
    # Instagram takes 5 hashtags at most (from December 2025)
    "instagram": ((3, 5), 2200),
    "facebook": ((0, 3), 60000),
    "youtube": ((0, 3), 5000),
}
IG_HASHTAGS = 5  # as prod post checks before sending
LANGS = {"th": "Thai", "en": "English", "ja": "Japanese", "zh": "Chinese"}


def settings():
    tone = os.environ.get("TONE", "friendly").strip().lower()
    if tone not in TONES:
        sys.exit(f"TONE must be one of {', '.join(TONES)}: {tone}")
    lang = os.environ.get("TEXT_LANG", "th")
    return {
        "lang": lang.strip().lower(),
        "brief": " ".join(os.environ.get("BRIEF", "").split())[:600],
        "tone": tone,
        "hooks": env_int("HOOKS", 3, range(7)),
        "spoken": os.environ.get("SUB_LANG", "auto"),
    }


# ---------------------------------------------------------------- 1. what is said


def has_sound(f):
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-select_streams", "a", "-show_entries",
         "stream=index", "-of", "csv=p=0", str(f)],
        capture_output=True, text=True, check=False,
    ).stdout  # fmt: skip
    return bool(out.strip())


def duration(f):
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of",
         "csv=p=0", str(f)],
        capture_output=True, text=True, check=False,
    ).stdout  # fmt: skip
    try:
        return float(out.strip())
    except ValueError:
        return 0.0


def srt_lines(path):
    """[(start, end, text)] from a .srt file."""
    out = []
    raw = path.read_text(encoding="utf-8-sig", errors="replace").replace("\r", "")
    for block in re.split(r"\n\s*\n", raw):
        m = re.search(
            r"(\d+):(\d+):(\d+)[,.](\d+)\s*-->\s*(\d+):(\d+):(\d+)[,.](\d+)", block
        )
        if not m:
            continue
        v = [int(x) for x in m.groups()]
        a = v[0] * 3600 + v[1] * 60 + v[2] + v[3] / 1000
        b = v[4] * 3600 + v[5] * 60 + v[6] + v[7] / 1000
        text = " ".join(block[m.end() :].split())
        if text:
            out.append((a, b, text))
    return out


def script_lines(f, length):
    """What is said, from a pushed <name>.srt (with times) or <name>.txt (the
    script; times spread by length), or None when there is neither."""
    srt, txt = f.with_suffix(".srt"), f.with_suffix(".txt")
    if srt.is_file():
        return srt_lines(srt) or None
    if txt.is_file():
        parts = [
            p.strip()
            for p in re.split(
                r"\n+", txt.read_text(encoding="utf-8-sig", errors="replace")
            )
            if p.strip()
        ]
        if not parts:
            return None
        total = sum(len(p) for p in parts)
        out, t = [], 0.0
        for p in parts:  # each line's time in proportion to its length
            d = length * len(p) / total if length else 0.0
            out.append((t, t + d, p))
            t += d
        return out
    return None


def listen(files, s, durs):
    """{file: [(start, end, text)]} for videos with sound: from a pushed script
    or subtitles when there is one, else Whisper (then freed)."""
    out = {}
    videos = []
    for f in files:
        if f.suffix.lower() not in VIDEO:
            continue
        given = script_lines(f, durs[f])
        if given:
            out[f] = given
            print(f"{f.name}: what is said taken from the pushed script", flush=True)
        elif has_sound(f):
            videos.append(f)
    if not videos:
        return out
    name = os.environ.get("MODEL", "large-v3")
    model = whisper_model(name)
    print(f"MODEL whisper {name} on cuda", flush=True)
    for f in videos:
        t0 = time.time()
        segments, info = model.transcribe(
            load_audio(f),
            language=None if s["spoken"] == "auto" else s["spoken"],
            beam_size=5,
            vad_filter=True,
            condition_on_previous_text=False,
            # no retries at higher temperatures: Thai trips the repetition check
            # and every retry gave the same words at twice the time (127 s -> 54 s
            # for 2 minutes of speech)
            temperature=0.0,
        )
        lines = [
            (seg.start, seg.end, seg.text.strip())
            for seg in segments
            if seg.text.strip()
        ]
        out[f] = lines
        said = sum(len(t) for _, _, t in lines)
        print(
            f"{f.name}: {info.duration:.0f}s, {said} characters said "
            f"({info.language}), in {time.time() - t0:.0f}s",
            flush=True,
        )
    del model
    gc.collect()
    return out


# ---------------------------------------------------------------- 2. what is shown


def frames(f, dur):
    """The picture, or three frames of a video (at 15%, 50% and 85%)."""
    from PIL import Image

    if f.suffix.lower() in IMAGE:
        img = Image.open(f)
        img.load()
        return [img.convert("RGB")]
    from PIL import ImageStat

    out = []
    for share in (0.15, 0.5, 0.85, 0.3, 0.7, 0.05, 0.95):
        if len(out) == 3:
            break
        raw = subprocess.run(
            ["ffmpeg", "-v", "error", "-ss", f"{dur * share:.2f}", "-i", str(f),
             "-frames:v", "1", "-vf", "scale=768:768:force_original_aspect_ratio=decrease",
             "-f", "image2pipe", "-vcodec", "png", "-"],
            capture_output=True, check=False,
        ).stdout  # fmt: skip
        if raw:
            import io

            img = Image.open(io.BytesIO(raw)).convert("RGB")
            if ImageStat.Stat(img.convert("L")).extrema[0][1] < 24:
                continue  # all but black: a fade or a cut, nothing to describe
            out.append(img)
    return out


LOOK = (
    "Describe this picture in two short sentences for someone who cannot see it: "
    "what or who is shown, where, and the mood. Then copy any readable text in it "
    "after 'Text:'; write 'Text: none' if there is none."
)


def look(files, durs):
    """{file: [description per frame]}; the vision model then freed."""
    import torch
    from transformers import AutoModelForImageTextToText, AutoProcessor
    from transformers.utils import logging as tf_logging

    tf_logging.set_verbosity_error()
    t0 = time.time()
    model = (
        AutoModelForImageTextToText.from_pretrained(VL_ID, revision=VL_REV, dtype=torch.bfloat16)
        .to("cuda").eval()
    )  # fmt: skip
    proc = AutoProcessor.from_pretrained(VL_ID, revision=VL_REV)
    print(f"MODEL {VL_ID} loaded in {time.time() - t0:.0f}s", flush=True)
    out = {}
    for f in files:
        notes = []
        for img in frames(f, durs[f]):
            img.thumbnail((768, 768))
            msgs = [
                {
                    "role": "user",
                    "content": [
                        {"type": "image", "image": img},
                        {"type": "text", "text": LOOK},
                    ],
                }
            ]
            inp = proc.apply_chat_template(
                msgs, tokenize=True, add_generation_prompt=True,
                return_dict=True, return_tensors="pt",
            ).to("cuda")  # fmt: skip
            with torch.inference_mode():
                ids = model.generate(**inp, max_new_tokens=110, do_sample=False)
            text = proc.batch_decode(
                ids[:, inp["input_ids"].shape[1] :], skip_special_tokens=True
            )[0]
            notes.append(" ".join(text.split()))
        out[f] = notes
        print(f"{f.name}: looked at {len(notes)} frame(s)", flush=True)
    del model
    gc.collect()
    torch.cuda.empty_cache()
    return out


# ---------------------------------------------------------------- 3. the writing


def load_llm():
    import torch
    from huggingface_hub.utils import logging as hub_logging
    from transformers import AutoModelForCausalLM, AutoTokenizer, BitsAndBytesConfig

    hub_logging.set_verbosity_error()
    t0 = time.time()
    tok = AutoTokenizer.from_pretrained(LLM_ID, revision=LLM_REV)
    quant = BitsAndBytesConfig(
        load_in_4bit=True,
        bnb_4bit_quant_type="nf4",
        bnb_4bit_compute_dtype=torch.float16,
    )
    model = AutoModelForCausalLM.from_pretrained(
        LLM_ID, revision=LLM_REV, quantization_config=quant, device_map="cuda:0"
    )
    model.eval()
    print(f"MODEL {LLM_ID} (4-bit) loaded in {time.time() - t0:.0f}s", flush=True)
    return tok, model


def ask(tok, model, prompt, words=1400):
    import torch

    enc = tok.apply_chat_template(
        [{"role": "user", "content": prompt}],
        add_generation_prompt=True, return_dict=True, return_tensors="pt",
    ).to(model.device)  # fmt: skip
    with torch.inference_mode():
        ids = model.generate(
            **enc, max_new_tokens=words, do_sample=False, repetition_penalty=1.05
        )
    return tok.decode(ids[0][enc["input_ids"].shape[1] :], skip_special_tokens=True)


def json_in(answer):
    m = re.search(r"\{.*\}", answer, re.DOTALL)
    try:
        data = json.loads(m.group(0)) if m else {}
    except json.JSONDecodeError:
        return {}
    return data if isinstance(data, dict) else {}


WRITE = """You write social media posts for a small creator business. Write the post text for one {kind}.

What is said in it (speech written down by a machine; it misspells some words):
{said}

What is shown in it (a machine's description of {frames}, in English):
{seen}
Describe the {kind_short} as a whole; never walk through the frames one by one.

{brief}Write everything in {lang}; only names and hashtags may be in another language. Tone: {tone}.
Rules:
- Only state what the material or the brief above says. Never invent prices, dates, places, offers, names or claims.
- Write the posts in your own words; do not copy the speech sentence by sentence. Spell words correctly even where the machine misspelled them; keep names as they are said.
- Use only what the descriptions clearly say about what is shown; text the machine read from the picture may be garbled, so use it only when it is real words.
- The brief describes the business. Do not say the {kind_short} was made at the business or shows its place or products unless what is said or shown says so; then mention the business only in the call to action.
- The first line is a hook that makes people stop scrolling; it must stand alone.
- Hashtags: no '#' sign in the lists, no spaces inside a hashtag, relevant to the content, popular and specific ones mixed; mostly in {lang}, one or two in English are fine.
- No links unless the brief gives one.

Answer with JSON only, no other text:
{{"tiktok": {{"caption": "1-3 short lines", "hashtags": ["3 to 5"]}},
 "instagram": {{"caption": "hook line, a blank line, 2-5 short lines, a call to action", "hashtags": ["3 to 5"]}},
 "facebook": {{"caption": "hook line, then 1-3 short paragraphs and a call to action", "hashtags": ["0 to 3"]}},
 "youtube": {{"title": "up to 70 characters, says what the viewer gets", "description": "2-4 short paragraphs about the content", "hashtags": ["1 to 3"]}},
 "hooks": [{hooks}]}}"""

CHAPTERS = """Split this video into chapters for its YouTube description.
Each transcript line starts with the time it is said, [minutes:seconds].

Pick 3 to 8 chapters, each where a new topic starts; the first starts at 00:00.
Each chapter lasts at least 20 seconds. Titles are short (2-6 words) and in {lang}.

Answer with JSON only, "start" copied from the line where the chapter starts:
{{"chapters": [{{"start": "00:00", "title": "..."}}]}}

Transcript:
{lines}"""


def said_text(lines):
    text = "\n".join(t for _, _, t in lines)
    if len(text) <= SAID_MAX:
        return text
    head, tail = text[: SAID_MAX * 2 // 3], text[-SAID_MAX // 3 :]
    return head + "\n[...]\n" + tail


def tags(items, low, high):
    out, seen = [], set()
    for t in items if isinstance(items, list) else []:
        t = re.sub(r"[\s#.,!?'\"()\[\]{}:;/\\<>]+", "", str(t))
        if t and t.lower() not in seen and len(t) <= 40:
            seen.add(t.lower())
            out.append("#" + t)
    return out[:high]


def hashtag_spans(text):
    """(start, end) of each hashtag: a # at the start or after a space (one in a
    link is not), then letters, digits, _, the marks on them (Thai vowels,
    accents) and emoji. prod_posttext.py and prod-post keep the same rule."""
    spans = []
    for m in re.finditer(r"[#\uff03]", text):
        if (
            m.start()
            and (text[m.start() - 1].isalnum() or text[m.start() - 1] in "_/&=?.:-")
            and not (spans and spans[-1][1] == m.start())
        ):
            continue  # in a word or a link (offer#terms); right after a hashtag it starts one (#e#f)
        end = m.end()
        if end < len(text) and unicodedata.category(text[end]).startswith("M"):
            continue  # #️⃣ is a keycap emoji, not a hashtag
        while end < len(text) and (text[end].isalnum() or text[end] == "_"
                                   or unicodedata.category(text[end]) in ("Mn", "Mc", "Me", "So", "Sk") or text[end] == "\u200d"):  # fmt: skip
            end += 1
        if end > m.end():
            spans.append((m.start(), end))
    return spans


def cap_hashtags(body, most):
    """At most `most` hashtags (those in the caption count too): the last ones
    go, each on its own, and the words around them stay."""
    spans = hashtag_spans(body)
    while len(spans) > most:  # again: #f#g loses #f and #g becomes one
        for start, end in reversed(spans[most:]):
            # the space before it goes too, unless text sticks to its end (a link goes on)
            if (
                start > 0
                and body[start - 1] in " \t"
                and (end == len(body) or body[end].isspace())
            ):
                start -= 1
            body = body[:start] + body[end:]
        spans = hashtag_spans(body)
    return re.sub(r"[ \t]+\n", "\n", body).strip()


def tidy(text):
    text = str(text or "").replace("\r", "")
    text = re.sub(r"[ \t]+\n", "\n", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return re.sub(r"(?m)^\s*#\S+(\s+#\S+)*\s*$", "", text).strip()


def stamp(t):
    t = int(t)
    h, m, sec = t // 3600, t // 60 % 60, t % 60
    return f"{h}:{m:02}:{sec:02}" if h else f"{m:02}:{sec:02}"


def chapters(tok, model, lines, lang, length):
    """YouTube chapters (time, title) from the transcript; [] when the model's
    pick does not make valid chapters."""

    def mmss(t):
        return f"{int(t) // 60:02}:{int(t) % 60:02}"

    numbered = "\n".join(f"[{mmss(a)}] {t}" for a, _, t in lines)
    if len(numbered) > 9000:  # a long talk: every few lines, still in order
        step = max(1, round(len(numbered) / 9000))
        numbered = "\n".join(f"[{mmss(a)}] {t}" for a, _, t in lines[::step])
    got = json_in(ask(tok, model, CHAPTERS.format(lang=lang, lines=numbered), 500))
    starts = [a for a, _, _ in lines]
    picks = []
    items = got.get("chapters") if isinstance(got.get("chapters"), list) else []
    for c in items:
        if not isinstance(c, dict):
            continue
        m = re.match(r"^\s*(?:(\d+):)?(\d{1,3}):(\d{2})\s*$", str(c.get("start", "")))
        if not m:
            continue
        t = int(m[1] or 0) * 3600 + int(m[2]) * 60 + int(m[3])
        near = min(starts, key=lambda a: abs(a - t))  # the sentence it starts at
        title = " ".join(str(c.get("title", "")).split())[:60]
        if title and abs(near - t) <= 8:
            picks.append((0.0 if t < 1 else near, title))
    picks.sort()
    if not picks:
        return []
    picks[0] = (0.0, picks[0][1])  # YouTube wants the first at 00:00
    out = []
    for t, title in picks:  # each at least 10 s (YouTube's rule; we ask for 20)
        if not out or t - out[-1][0] >= 10:
            out.append((t, title))
    if length - out[-1][0] < 10:
        out.pop()
    return out if len(out) >= 3 else []


def write_one(tok, model, f, lines, notes, s, length):
    video = f.suffix.lower() in VIDEO
    kind = (f"video of {length:.0f} seconds" if video else "picture") + (
        " with speech" if lines else (" with no speech" if video else "")
    )
    said = said_text(lines) if lines else "(nothing is said)"
    seen = "\n".join(f"- {n}" for n in notes) or "(not available)"
    brief = (
        f"Brief from the business (use these facts as given):\n{s['brief']}\n\n"
        if s["brief"]
        else ""
    )
    lang = LANGS.get(s["lang"], s["lang"])
    hooks = ", ".join(['"another first line"'] * s["hooks"])
    prompt = WRITE.format(
        kind=kind,
        kind_short="video" if video else "picture",
        said=said,
        frames="three frames" if video else "the picture",
        seen=seen,
        brief=brief,
        lang=lang,
        tone=TONES[s["tone"]],
        hooks=hooks,
    )
    got = {}
    for _ in range(2):  # a second try when the answer is not usable JSON
        got = json_in(ask(tok, model, prompt))
        if all(isinstance(got.get(p), dict) for p in PLATFORMS):
            break
    if not all(isinstance(got.get(p), dict) for p in PLATFORMS):
        return None
    out = {}
    for p, ((low, high), limit) in PLATFORMS.items():
        part = got[p]
        hs = tags(part.get("hashtags"), low, high)
        if p == "youtube":
            title = " ".join(str(part.get("title", "")).split())
            title = re.sub(r"[<>#]", "", title)[:100].strip() or f.stem
            body = re.sub(r"[<>]", "", tidy(part.get("description")))
            chap = []
            if video and lines and length >= CHAPTERS_FROM:
                chap = chapters(tok, model, lines, lang, length)
            if chap:
                body += "\n\n" + "\n".join(f"{stamp(t)} {c}" for t, c in chap)
            if hs:
                body += "\n\n" + " ".join(hs)
            out[p] = {
                "title": title,
                "text": body[: limit - len(title) - 2],
                "chapters": chap,
            }
        else:
            body = tidy(part.get("caption"))
            if hs:
                body += "\n\n" + " ".join(hs)
            if p == "instagram":
                body = cap_hashtags(body, IG_HASHTAGS)
            out[p] = {"text": body[:limit]}
    out["hooks"] = (
        [" ".join(str(h).split()) for h in got.get("hooks", []) if str(h).strip()][
            : s["hooks"]
        ]
        if isinstance(got.get("hooks"), list)
        else []
    )
    return out


# ---------------------------------------------------------------- 4. the files


def posttext(src, out):
    s = settings()
    out = pathlib.Path(out)
    out.mkdir(parents=True, exist_ok=True)
    files = inputs(src, VIDEO | IMAGE)
    durs = {f: duration(f) if f.suffix.lower() in VIDEO else 0.0 for f in files}
    heard = listen(files, s, durs)
    seen = look(files, durs)
    tok, model = load_llm()
    report = [
        "prod ai posttext: post text for each platform",
        f"settings: TEXT_LANG={s['lang']} TONE={s['tone']} HOOKS={s['hooks']}"
        + (f" BRIEF='{s['brief']}'" if s["brief"] else ""),
        "",
    ]
    done = 0
    for f in files:
        t0 = time.time()
        lines = heard.get(f, [])
        got = write_one(tok, model, f, lines, seen.get(f, []), s, durs[f])
        if got is None:
            print(
                f"{f.name}: the writer gave no usable answer twice; skipped", flush=True
            )
            report += [f"== {f.name}: skipped (no usable answer)", ""]
            continue
        done += 1
        for p in PLATFORMS:
            part = got[p]
            text = (
                part["text"]
                if p != "youtube"
                else part["title"] + "\n\n" + part["text"]
            )
            (out / f"{f.stem}_{p}.txt").write_text(
                text.strip() + "\n", encoding="utf-8"
            )
        if got["hooks"]:
            (out / f"{f.stem}_hooks.txt").write_text(
                "\n".join(got["hooks"]) + "\n", encoding="utf-8"
            )
        chap = got["youtube"]["chapters"]
        print(
            f"{f.name}: written in {time.time() - t0:.0f}s"
            + (f"; {len(chap)} YouTube chapters" if chap else ""),
            flush=True,
        )
        report += [f"== {f.name}"]
        if lines:
            words = sum(len(t) for _, _, t in lines)
            report.append(f"heard: {words} characters of speech")
        else:
            report.append("heard: no speech")
        for n in seen.get(f, []):
            report.append(f"seen: {n}")
        for p in PLATFORMS:
            part = got[p]
            report.append(f"-- {p}")
            if p == "youtube":
                report.append(f"title: {part['title']}")
            report.append(part["text"])
        if got["hooks"]:
            report.append("-- other first lines")
            report += [f"* {h}" for h in got["hooks"]]
        report.append("")
    del model
    gc.collect()
    report += [
        "Check every text before posting: the models can get a detail wrong.",
        "prod post <job> --posttext <project>/posttext sends each platform its own file.",
        (
            "Models: Whisper large-v3 (MIT), Qwen3-VL-2B-Instruct and "
            "Qwen3-4B-Instruct-2507 (Apache-2.0), offline."
        ),
    ]
    (out / "posttext.txt").write_text("\n".join(report) + "\n", encoding="utf-8")
    print(f"post text for {done} of {len(files)} file(s)", flush=True)
    if not done:
        sys.exit("no post text was written")
