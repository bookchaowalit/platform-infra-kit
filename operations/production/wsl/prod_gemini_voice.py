"""Thai voice-over by Google's Gemini on its free quota: the main voice of prod tts (ENGINE=gemini).

Called by prod_tts.py, which says how to run it. A script may begin with lines that say who speaks and how:

  voice: Achird
  mood: disappointed, sighing
  พลาดไปวันหนึ่งแล้ว งั้นเลิกเลยดีไหม

Settings (KEY=VALUE of prod tts):
  VOICE=Sulafat    one of VOICES below; a line voice: in a script is for that script alone
  MOOD='warm'      how it is said, in English; a line mood: in a script is for that script alone
  SPEED=1.0        0.5-1.5: faster or slower, at the same pitch
  SEED=<number>    another number: another reading. The same words, voice, mood and SEED are not asked for again
                   (~/.cache/prod/gemini-voice), so a job that stopped goes on where it was, and costs no quota twice
  GEMINI_DAY=100   at most so many requests a day from this machine

Only the free quota is meant to be used: the key belongs to a Google project without billing. This program cannot see
whether that is so; it stops when Google says that the quota is used up, and it keeps count of its own requests.
On the free quota Google may read the words and use them to improve its products: not for a client's text, nor for
anything private (ENGINE=f5 reads those here).

The key: GEMINI_API_KEY in the environment, else the hub's `secret` tool gives it (GEMINI_KEY_FROM).
"""

import array
import base64
import datetime
import hashlib
import http.client
import io
import json
import os
import pathlib
import re
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import wave

MODEL = "gemini-3.8-flash-tts"
URL = "https://generativelanguage.googleapis.com/v1beta/interactions"
KEY_FROM = "/empire-platform:GEMINI_API_KEY"
RATE = 24000
LONGEST = 600  # letters in one request
DEFAULT = "Sulafat"
NOTE = "_voice.json"  # beside the result: which model read it (prod rights)
VOICES = {
    "Achernar": "soft", "Achird": "friendly", "Algenib": "gravelly", "Algieba": "smooth", "Alnilam": "firm",
    "Aoede": "breezy", "Autonoe": "bright", "Callirrhoe": "easy-going", "Charon": "informative", "Despina": "smooth",
    "Enceladus": "breathy", "Erinome": "clear", "Fenrir": "excitable", "Gacrux": "mature", "Iapetus": "clear",
    "Kore": "firm", "Laomedeia": "upbeat", "Leda": "youthful", "Orus": "firm", "Puck": "upbeat",
    "Pulcherrima": "forward", "Rasalgethi": "informative", "Sadachbia": "lively", "Sadaltager": "knowledgeable",
    "Schedar": "even", "Sulafat": "warm", "Umbriel": "easy-going", "Vindemiatrix": "gentle", "Zephyr": "bright",
    "Zubenelgenubi": "casual",
}  # fmt: skip
HEAD = re.compile(
    r"\s*(voice|mood)[ \t]*:[ \t]*([^\n]*?)[ \t\r]*(?:\n|$)", re.IGNORECASE
)


class Stop(Exception):
    """What the person who started the job has to know."""


def known(name):
    """The voice as Google writes it, or None."""
    return next((v for v in VOICES if v.lower() == name.strip().lower()), None)


def head(text):
    """(what the first lines say of voice and mood, the words that are read)."""
    said = {}
    while (m := HEAD.match(text)) and m.group(1).lower() not in said:
        said[m.group(1).lower()] = m.group(2)
        text = text[m.end() :]
    return said, text


def cut(text, longest):
    """text in parts of at most `longest` letters: at line ends and spaces, else between Thai words."""
    words = []
    for part in text.split():
        if len(part) > longest:
            try:
                from pythainlp.tokenize import word_tokenize

                bits = word_tokenize(part, engine="newmm")
            except ImportError:
                bits = [part]
            cur = ""
            for bit in bits:
                if cur and len(cur) + len(bit) > longest:
                    words.append(cur)
                    cur = ""
                cur += bit
            words.append(cur)
        else:
            words.append(part)
    out = []
    for w in words:
        if out and len(out[-1]) + 1 + len(w) <= longest:
            out[-1] += f" {w}"
        else:
            out.append(w)
    return out


# ---------------------------------------------------------------- asking Google


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *_args):  # the key goes to Google's own address only
        return None


def address():
    url = os.environ.get("GEMINI_URL", URL)  # the tests put a pretend Google here
    u = urllib.parse.urlsplit(url)
    if url != URL and not (u.scheme == "http" and u.hostname == "127.0.0.1"):
        raise Stop("GEMINI_URL is for the tests only (http://127.0.0.1)")
    return url


def count(add=0, now=None):
    """How many requests went out today; the note is kept for one day."""
    f = pathlib.Path.home() / ".local/state/prod/gemini-voice.json"
    day = str(now or datetime.date.today())
    try:
        n = int(json.loads(f.read_text())[day])
    except (OSError, ValueError, KeyError, TypeError):
        n = 0
    if add:
        n += add
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(json.dumps({day: n}))
    return n


def wait_for(body):
    """Seconds Google asks to wait, or None when the day's quota is gone."""
    if re.search(r"per[ _-]?day|daily", body, re.IGNORECASE):
        return None
    m = re.search(r'"retryDelay"\s*:\s*"([\d.]+)s"|retry in ([\d.]+)\s*s', body)
    s = float(m.group(1) or m.group(2)) if m else 30.0
    return s + 1 if s <= 90 else None


LATER = "What was read so far is kept: run the job again later and it goes on. ENGINE=f5 reads it here now, in the old voice"


def ask(key, words, voice, mood, sleep=time.sleep):
    """The .wav of these words."""
    text = {"type": "text", "text": words}
    if mood:
        text["annotations"] = [{"type": "speech_metadata", "style": mood}]
    body = {
        "model": MODEL,
        "input": [{"type": "user_input", "content": [text]}],
        "response_format": {"type": "audio"},
        "generation_config": {"speech_config": [{"voice": voice}]},
    }
    try:
        most = int(os.environ.get("GEMINI_DAY") or 100)
    except ValueError:
        raise Stop("GEMINI_DAY must be a whole number") from None
    url, opener = address(), urllib.request.build_opener(NoRedirect)
    for turn in range(4):
        if count() >= most:
            raise Stop(f"{most} requests went to Gemini today, as many as GEMINI_DAY allows. {LATER}")  # fmt: skip
        count(1)
        # The address is the pinned one above, or this machine in a test.
        # nosemgrep: python.lang.security.audit.dynamic-urllib-use-detected.dynamic-urllib-use-detected
        r = urllib.request.Request(url, json.dumps(body).encode(), {"x-goog-api-key": key, "Content-Type": "application/json"})  # fmt: skip
        try:
            with opener.open(r, timeout=120) as a:
                return sound(json.load(a))
        except urllib.error.HTTPError as e:
            said = e.read().decode("utf-8", "replace").replace(key, "<key>")
            if e.code == 429:
                rest = wait_for(said)
                if rest is None or turn == 3:
                    raise Stop(f"the free quota of Gemini is used up. {LATER}") from None  # fmt: skip
            elif e.code >= 500 and turn < 3:
                rest = 5 * (turn + 1)
            elif e.code in (401, 403):
                raise Stop(f"Google does not take the key ({e.code}): the owner makes a new one at https://aistudio.google.com/apikey") from None  # fmt: skip
            else:
                raise Stop(f"Google said {e.code}: {' '.join(said.split())[:300]}") from None  # fmt: skip
        except (OSError, http.client.HTTPException, ValueError) as e:
            # no answer, half of one, or one that is no JSON
            if turn == 3:
                raise Stop(f"Google does not answer as it should ({type(e).__name__}). {LATER}") from None  # fmt: skip
            rest = 5 * (turn + 1)
        print(f"  waiting {rest:.0f} s for Gemini", flush=True)
        sleep(rest)
    raise Stop(f"Google does not answer. {LATER}")


def sound(reply):
    parts = [
        c["data"]
        for s in reply.get("steps", [])
        if s.get("type") == "model_output"
        for c in s.get("content", [])
        if c.get("type") == "audio" and c.get("data")
    ]
    if not parts:
        raise Stop("Gemini gave no sound for these words (it may have refused them): change them, or ENGINE=f5")  # fmt: skip
    raw = base64.b64decode(parts[-1])
    if raw[:4] != b"RIFF":  # plain samples
        return packed(array.array("h", raw[: len(raw) // 2 * 2]))
    with wave.open(io.BytesIO(raw)) as w:
        if (w.getnchannels(), w.getsampwidth(), w.getframerate()) != (1, 2, RATE):
            raise Stop(f"Gemini gave a sound of another kind: {w.getparams()}")
    return raw


def packed(samples):
    f = io.BytesIO()
    with wave.open(f, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes(samples.tobytes())
    return f.getvalue()


def reading(key, words, voice, mood, seed):
    """The samples of these words: from the shelf when they were read before."""
    name = hashlib.sha256(json.dumps([MODEL, voice, mood, seed, words]).encode())
    shelf = pathlib.Path.home() / ".cache/prod/gemini-voice"
    f = shelf / f"{name.hexdigest()[:32]}.wav"
    new = not f.is_file()
    if new:
        wav = ask(key, words, voice, mood)
        shelf.mkdir(parents=True, exist_ok=True)
        part = f.with_suffix(f".{os.getpid()}.part")
        part.write_bytes(wav)
        part.replace(f)
    with wave.open(str(f)) as w:
        x = array.array("h", w.readframes(w.getnframes()))
    return x, new


# ---------------------------------------------------------------- when each part is said


def levels(x, step=RATE // 50):
    """How loud every 0.02 s is."""
    return [max(map(abs, x[i : i + step]), default=0) for i in range(0, len(x), step)]


def trimmed(x, keep=0.06):
    """x without the silence at its ends."""
    lv = levels(x)
    if not lv or max(lv) == 0:
        raise Stop("Gemini gave silence: run it again with another SEED")
    on = [i for i, v in enumerate(lv) if v > 0.03 * max(lv)]
    a = max(0, on[0] * RATE // 50 - int(keep * RATE))
    return x[a : (on[-1] + 1) * RATE // 50 + int(keep * RATE)]


def borders(x, parts):
    """The seconds at which one part ends and the next begins: by their letters, moved to the nearest pause."""
    lv, long = levels(x), len(x) / RATE
    low, rests, run = 0.06 * max(lv), [], 0
    for i, v in enumerate([*lv, max(lv)]):
        if v <= low:
            run += 1
            continue
        if run >= 4:
            rests.append((i - run / 2) / 50)
        run = 0
    letters, out, at = sum(map(len, parts)), [0.0], 0
    for p in parts[:-1]:
        at += len(p)
        t = long * at / letters
        near = min(rests, key=lambda r: abs(r - t), default=t)
        t = near if abs(near - t) < 0.8 else t
        out.append(min(long, max(t, out[-1] + 0.1)))
    return [*out, long]


def read(key, text, voice, mood, seed, maxchars):
    """(samples, [(from, to, words)], new requests) of a script."""
    x, cues, asked = array.array("h"), [], 0
    for n, para in enumerate(re.split(r"\n\s*\n", text.strip())):
        for m, words in enumerate(cut(para, LONGEST)):
            if x:
                x.extend([0] * int((0.2 if m else 0.6 if n else 0) * RATE))
            got, new = reading(key, words, voice, mood, seed)
            asked += new
            got, start = trimmed(got), len(x) / RATE
            parts = cut(words, maxchars)
            b = borders(got, parts)
            cues += [(start + a, start + z, p) for a, z, p in zip(b, b[1:], parts)]
            x.extend(got)
    return x, cues, asked


# ---------------------------------------------------------------- main


def key_or_again():
    """The key; without one this program is started again by the hub's secret tool, which gives it."""
    if key := os.environ.get("GEMINI_API_KEY", "").strip():
        if not re.fullmatch(r"[A-Za-z0-9._-]+", key):  # an error about it would show it
            raise Stop("GEMINI_API_KEY is not one key: it has a space, a line end or another sign in it")  # fmt: skip
        return key
    tool = pathlib.Path.home() / ".local/bin/secret"
    if not tool.is_file() or os.environ.get("PROD_VOICE_ASKED"):
        raise Stop("no GEMINI_API_KEY: the owner makes one at https://aistudio.google.com/apikey (a project without billing) and keeps it in Infisical. ENGINE=f5 reads without it")  # fmt: skip
    sys.stdout.flush()
    env = {**os.environ, "PROD_VOICE_ASKED": "1"}
    source = os.environ.get("GEMINI_KEY_FROM") or KEY_FROM
    sys.exit(subprocess.run([str(tool), "run", "--from", source, "--", sys.executable, *sys.argv], env=env, check=False).returncode)  # fmt: skip


def plan(texts, voice, mood):
    """{file: (voice, mood, words)}; a wrong name is told before anything is asked."""
    out = {}
    for f, text in texts.items():
        said, words = head(text)
        name = said.get("voice") or voice or DEFAULT
        if not known(name):
            raise Stop(f"{f.name}: no voice {name}. Gemini has: {', '.join(f'{k} ({v})' for k, v in VOICES.items())}")  # fmt: skip
        if not words.strip():
            raise Stop(f"{f.name}: no words after its first lines")
        out[f] = (known(name), (said.get("mood") or mood).strip()[:300], words)
    return out


def tts(texts, out, speed, maxchars, save):
    """Reads every script; save(stem, wav bytes, cues, note) writes the files."""
    seed = os.environ.get("SEED", "")
    jobs = plan(texts, os.environ.get("VOICE", ""), os.environ.get("MOOD", ""))
    key = key_or_again()
    print(f"MODEL {MODEL} on Google's free quota, SPEED={speed:g}", flush=True)
    pathlib.Path(out, NOTE).write_text(json.dumps({"engine": "gemini", "model": MODEL}))
    for f, (voice, mood, words) in jobs.items():
        x, cues, asked = read(key, words, voice, mood, seed, maxchars)
        cues = [(a / speed, b / speed, w) for a, b, w in cues]
        how = f"{voice}{f', {mood}' if mood else ''}, {asked} new request{'' if asked == 1 else 's'}"  # fmt: skip
        save(f.stem, packed(x), cues, how)
