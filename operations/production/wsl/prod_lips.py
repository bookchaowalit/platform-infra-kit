"""Mouth drawings that follow the words, for prod_anime.py (talk: words).

What is said comes from Whisper, or from a pushed subtitle file named after the sound
(voice.srt for voice.wav). Each word is read as the shapes a mouth makes: Thai by its written
vowels, English by its vowel letters, Japanese kana by their names. The shapes share the word's
time, and the sound itself has the last word: a silent frame is a shut mouth.
"""

import contextlib
import fcntl
import gc
import hashlib
import json
import os
import pathlib
import re
import unicodedata

SHAPES = "xaiueo"  # drawing 1 is the shut mouth, then a i u e o
SHUT = 0.45  # how long lips stay together beside a vowel
CACHE = pathlib.Path.home() / ".cache/prod/words"

C = "[ก-ฮ]"
T = "[่-๎]*"  # tone marks and the like
# a consonant, or two that are said together
FIRST = f"(?:ห[งญนมยรลว]|[กขคตปผพสทซศ][รลว](?!{T}(?:$|[เ-ไ ]))|{C})"
LIPS = "มบปพผภ"
THAI = [
    (re.compile(p), shapes)
    for p, shapes in (
        (f"(?P<c>เ{FIRST}ี{T}ย)ะ?", "ia"),
        (f"(?P<c>เ{FIRST}ื{T}อ)ะ?", "ia"),
        (f"(?P<c>เ{FIRST}{T}าะ)", "o"),
        (f"(?P<c>เ{FIRST}{T}า)", "au"),
        (f"(?P<c>เ{FIRST}{T}อ)ะ?", "e"),
        (f"(?P<c>[เแ]{FIRST}[ิ็]?{T})ะ?", "e"),
        (f"(?P<c>โ{FIRST}{T})ะ?", "o"),
        (f"(?P<c>[ใไ]{FIRST}{T})ย?", "ai"),
        (f"(?P<c>{FIRST}ั{T}ว)ะ?", "ua"),
        (f"(?P<c>{FIRST}{T}ำ)", "ax"),
        (f"(?P<c>{FIRST}(?:ั{T}|{T}[ะา]))", "a"),
        (f"(?P<c>{FIRST}[ิีึื]{T})อ?", "i"),
        (f"(?P<c>{FIRST}[ุู]{T})", "u"),
        (f"(?P<c>{FIRST}{T}อ)", "o"),
        (f"(?P<c>{FIRST}{T}ว)(?={C})", "ua"),
        (f"(?P<c>รร)(?={C})", "a"),
        (f"(?P<c>{FIRST}{T})(?={C}(?:$|[^ะ-ฺ็-๎]))", "o"),
    )
]
LATIN = re.compile(
    r"(?P<x>[mbp]+)|(?P<u>oo|ou(?!t)|ew|ue|w(?=[aeiou])|u)|(?P<i>ee|ea|ie|y|i)"
    r"|(?P<o>oa|ow|o)|(?P<a>ai|ay|au|aw|a)|(?P<e>e(?!\b))",
    re.IGNORECASE,
)
DIGITS = {
    "th": ["ศูนย์", "หนึ่ง", "สอง", "สาม", "สี่", "ห้า", "หก", "เจ็ด", "แปด", "เก้า"],
    "en": [
        "zero",
        "one",
        "two",
        "three",
        "four",
        "five",
        "six",
        "seven",
        "eight",
        "nine",
    ],
}


def thai(text):
    out, i = [], 0
    while i < len(text):
        for pattern, shapes in THAI:
            m = pattern.match(text, i)
            if m:
                lead = next((c for c in m["c"] if "ก" <= c <= "ฮ"), "")
                out += ["x"] if lead in LIPS and lead else []
                out += shapes
                i = m.end()
                break
        else:
            if text[i] in LIPS:  # it ends a syllable: the lips meet
                out.append("x")
            i += 1
    return out


def kana(c):
    """The vowel of one kana, by its name (HIRAGANA LETTER KA); '' for anything else."""
    name = unicodedata.name(c, "")
    if not name.startswith(("HIRAGANA LETTER", "KATAKANA LETTER")):
        return ""
    sound = name.split()[-1]
    if sound == "N":
        return "x"
    return ("x" if sound[0] in "MBP" else "") + sound[-1].lower()


def shapes_of(word, lang="th"):
    """The shapes the mouth makes for a word, in order; [] when it cannot be read."""
    word = unicodedata.normalize("NFC", word).replace("ํา", "ำ")
    if re.search(r"[㐀-鿿]", word):  # kanji do not tell their sound: by the loudness
        return []
    names = DIGITS["th" if lang == "th" else "en"]
    word = re.sub(r"[0-9๐-๙]", lambda m: f" {names[int(m[0])]} ", word)
    out = []
    for piece in re.findall(r"[฀-๿]+|[A-Za-z']+|[぀-ヿ]+", word):
        if "฀" <= piece[0] <= "๿":
            out += thai(piece)
        elif piece[0] >= "぀":
            out += [s for c in piece for s in kana(c)]
        else:
            got = [m.lastgroup for m in LATIN.finditer(piece)]
            out += got or ["e"]
    # the same shape twice in a row is one, held
    return [s for i, s in enumerate(out) if not i or out[i - 1] != s]


def words_to_spans(words, lang="th"):
    """[(start, end, shape)] in seconds, of [(start, end, text)]."""
    out = []
    for a, b, text in words:
        shapes = shapes_of(text, lang)
        if not shapes or b <= a:
            continue
        weight = [SHUT if s == "x" else 1.0 for s in shapes]
        step, t = (b - a) / sum(weight), a
        for s, w in zip(shapes, weight):
            out.append((t, t + w * step, s))
            t += w * step
    return out


def lip_sheet(spans, loud, fps, hold, late=0.0):
    """The time sheet of a mouth with the six drawings. loud: how loud each frame is, 0 to 1."""
    by_frame, k = [], 0
    spans = sorted(spans)
    for f, level in enumerate(loud):
        t = (f + 0.5) / fps - late
        while k < len(spans) and spans[k][1] <= t:
            k += 1
        said = spans[k][2] if k < len(spans) and spans[k][0] <= t else ""
        if level < 0.02:
            said = "x"
        elif not said:  # a sound that is no word that was heard: by its loudness
            said = "x" if level < 0.12 else "e" if level < 0.5 else "a"
        by_frame.append(said)
    out = []
    for f in range(0, len(by_frame), hold):
        some = by_frame[f : f + hold]
        # lips that meet are what the eye looks for: they win over the vowel beside them
        shape = "x" if "x" in some else max(some, key=some.count)
        for level in loud[f : f + hold]:
            d = 1 if level < 0.02 else SHAPES.index(shape) + 1
            if out and out[-1][0] == d:
                out[-1][1] += 1
            else:
                out.append([d, 1])
    return out


def settled(words):
    """Words on whole milliseconds, as a subtitle file keeps them; one with no time of its own is
    written with the word before it (or after it, at the start)."""
    out, early = [], ""
    for a, b, text in words:
        a, b = round(a, 3), round(b, 3)
        if b > a:
            out.append((a, b, early + text))
            early = ""
        elif out:
            out[-1] = (*out[-1][:2], out[-1][2] + text)
        else:
            early += text
    return out


def files_for(sound, lang):
    """The names a corrected subtitle file of a sound can have, the more exact one first."""
    stem = pathlib.PurePath(sound).stem
    return [f"{stem}.{lang}.srt", f"{stem}.srt"]


def write_words(path, words):
    from prod_ai import stamp

    path.write_text(
        "\n".join(
            f"{i}\n{stamp(a, ',')} --> {stamp(b, ',')}\n{t.strip()}\n"
            for i, (a, b, t) in enumerate(words, 1)
        ),
        encoding="utf-8",
    )


@contextlib.contextmanager
def gpu():
    """A job that started without waiting for the GPU (GPU=0) waits for it here."""
    if os.environ.get("GPU") != "0":
        yield
        return
    lock = pathlib.Path.home() / ".cache/prod/gpu.lock"
    lock.parent.mkdir(parents=True, exist_ok=True)
    with lock.open("a") as f:
        try:
            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            print("listening to the voice: waiting for the GPU", flush=True)
            fcntl.flock(f, fcntl.LOCK_EX)
        yield


def subtitle_words(path):
    """The words of a pushed subtitle file, each one's time by its length."""
    from prod_ai import read_subs
    from prod_captions import subtitle_words as split

    cues, errors, _warnings = read_subs(path)
    if errors:
        raise ValueError(f"{path.name}: {errors[0]}")
    return [(w.start, w.end, w.text) for w in split(cues)]


def listen(paths, lang="th", model="large-v3"):
    """{path: ([(start, end, text)], language)}; what was heard once is kept."""
    out, todo = {}, []
    for p in paths:
        sha = hashlib.sha256(p.read_bytes()).hexdigest()[:32]
        kept = CACHE / f"{sha}-{model}-{lang}.json"
        try:
            words, said = json.loads(kept.read_text(encoding="utf-8"))
            out[p] = ([tuple(w) for w in words], said)
        except (OSError, ValueError):
            todo.append((p, kept))
    if todo:
        from prod_ai import whisper_model
        from prod_captions import whisper_words

        CACHE.mkdir(parents=True, exist_ok=True)
        heard = []
        with gpu():
            ear = whisper_model(model)
            for p, kept in todo:
                heard.append((p, kept, *whisper_words(ear, p, lang)))
            del ear  # its memory is free before the next job has the GPU
            gc.collect()
        for p, kept, words, said in heard:
            words = settled((float(w.start), float(w.end), w.text) for w in words)
            new = kept.with_suffix(".tmp")
            new.write_text(json.dumps([words, said], ensure_ascii=False), "utf-8")
            new.replace(kept)
            out[p] = (words, said)
    return out
