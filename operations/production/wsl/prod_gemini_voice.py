"""Thai voice-over by Google's Gemini on its free quota: the backup voice of prod tts (ENGINE=gemini).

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
  TOGETHER=8       so many lines of one voice, each in its own mood, go out in one request and are cut apart here
                   (prod_voice_cut.py); 1: a request for every line
  GEMINI_DAY=10    at most so many requests a day from this machine: the free quota of 2026-12-31. Google's day begins
                   at midnight in California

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
import zoneinfo

import prod_voice_cut as cutter
from prod_voice_cut import RATE, levels

MODEL = "gemini-3.8-flash-tts"
URL = "https://generativelanguage.googleapis.com/v1beta/interactions"
KEY_FROM = "/empire-platform:GEMINI_API_KEY"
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


class Unclear(Stop):
    """Lines that were read together and could not be cut apart: the others can still be asked for."""


def known(name, voices=VOICES):
    """The voice as its maker writes it, or None."""
    return next((v for v in voices if v.lower() == name.strip().lower()), None)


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


def google_day():
    """(the day by which Google counts, when the next one begins, as HH:MM here)."""
    there = datetime.datetime.now(zoneinfo.ZoneInfo("America/Los_Angeles"))
    new = datetime.datetime.combine(there.date() + datetime.timedelta(1), datetime.time(), there.tzinfo)  # fmt: skip
    return there.date(), f"{new.astimezone():%H:%M}"


def count(add=0, now=None):
    """How many requests went out in Google's day; the note is kept for that day."""
    f = pathlib.Path.home() / ".local/state/prod/gemini-voice.json"
    day = str(now or google_day()[0])
    try:
        n = int(json.loads(f.read_text())[day])
    except (OSError, ValueError, KeyError, TypeError):
        n = 0
    if add:
        n += add
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(json.dumps({day: n}))
    return n


def wait_for(body, header=""):
    """Seconds Google asks to wait, or None when the day's quota is gone."""
    if re.search(r"per[ _-]?day|daily", body, re.IGNORECASE):
        return None
    m = re.search(r'"retryDelay"\s*:\s*"([\d.]+)s"|retry in ([\d.]+)\s*s', body)
    s = float(header) if re.fullmatch(r"\d+", header or "") else float(m.group(1) or m.group(2)) if m else 30.0  # fmt: skip
    return s + 1 if s <= 90 else None


LATER = "What was read so far is kept: run the job again later and it goes on. ENGINE=f5 reads it here now, in the old voice"


def ask(key, lines, voice, sleep=time.sleep):
    """The .wav of these lines, [(words, mood), ..], one after the other with a long pause between."""
    texts = []
    for n, (words, mood) in enumerate(lines, 1):
        text = {"type": "text", "text": words + (" <long pause>" if n < len(lines) else "")}  # fmt: skip
        if mood:
            text["annotations"] = [{"type": "speech_metadata", "style": mood}]
        texts.append(text)
    body = {
        "model": MODEL,
        "input": [{"type": "user_input", "content": texts}],
        "response_format": {"type": "audio"},
        "generation_config": {"speech_config": [{"voice": voice}]},
    }
    try:
        most = int(os.environ.get("GEMINI_DAY") or 10)
    except ValueError:
        raise Stop("GEMINI_DAY must be a whole number") from None
    url, opener = address(), urllib.request.build_opener(NoRedirect)
    for turn in range(4):
        if count() >= most:
            raise Stop(f"{most} requests went to Gemini today, as many as GEMINI_DAY allows (a new day begins at {google_day()[1]}). {LATER}")  # fmt: skip
        count(1)
        # The address is the pinned one above, or this machine in a test.
        # nosemgrep: python.lang.security.audit.dynamic-urllib-use-detected.dynamic-urllib-use-detected
        r = urllib.request.Request(url, json.dumps(body).encode(), {"x-goog-api-key": key, "Content-Type": "application/json"})  # fmt: skip
        try:
            with opener.open(r, timeout=300) as a:
                return sound(json.load(a))
        except urllib.error.HTTPError as e:
            said = e.read().decode("utf-8", "replace").replace(key, "<key>")
            if e.code == 429:
                rest = wait_for(said, e.headers.get("Retry-After"))
                if rest is None or turn == 3:
                    raise Stop(f"the free quota of Gemini is used up (a new day begins at {google_day()[1]}). {LATER}") from None  # fmt: skip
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
    x = array.array("h")
    for raw in map(base64.b64decode, parts):
        if raw[:4] != b"RIFF":  # plain samples
            x.frombytes(raw[: len(raw) // 2 * 2])
            continue
        with wave.open(io.BytesIO(raw)) as w:
            if (w.getnchannels(), w.getsampwidth(), w.getframerate()) != (1, 2, RATE):
                raise Stop(f"Gemini gave a sound of another kind: {w.getparams()}")
            x.frombytes(w.readframes(w.getnframes()))
    return packed(x)


def packed(samples, rate=RATE):
    f = io.BytesIO()
    with wave.open(f, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(samples.tobytes())
    return f.getvalue()


def shelf(voice, seed, *said):
    """The file in which a reading is kept."""
    name = hashlib.sha256(json.dumps([MODEL, voice, *said[:1], seed, *said[1:]]).encode())  # fmt: skip
    folder = pathlib.Path.home() / ".cache/prod/gemini-voice"
    folder.mkdir(parents=True, exist_ok=True)
    return folder / f"{name.hexdigest()[:32]}.wav"


def keep(f, wav):
    part = f.with_suffix(f".{os.getpid()}.part")
    part.write_bytes(wav)
    part.replace(f)


def samples(f):
    with wave.open(str(f)) as w:
        return array.array("h", w.readframes(w.getnframes()))


def bundles(wanted, most, longest=LONGEST * 2):
    """[(voice, [(words, mood), ..])]: lines of one voice that go out in one request, in their order."""
    out = []
    for voice, mood, words in wanted:
        for v, lines in out:
            if v == voice and len(lines) < most and sum(len(w) for w, _ in lines) + len(words) <= longest:  # fmt: skip
                lines.append((words, mood))
                break
        else:
            out.append((voice, [(words, mood)]))
    return out


def fetch(key, lines, voice, seed):
    """Asks for these lines and keeps each of them."""
    files = [shelf(voice, seed, mood, words) for words, mood in lines]
    if len(lines) == 1:
        keep(files[0], ask(key, lines, voice))
        return
    whole = shelf(voice, seed, "together", *(w for line in lines for w in line))
    again = whole.is_file()
    if not again:
        keep(whole, ask(key, lines, voice))
    parts = cutter.cut(samples(whole), [w for w, _ in lines], whole)
    if parts is None:  # kept, so the same job run again does not spend the quota on it
        raise Unclear(f"{len(lines)} lines were read together, but where each ends is not clear. The sound is {whole}; TOGETHER=1 reads them one by one, a request each")  # fmt: skip
    for f, x in zip(files, parts):
        keep(f, packed(trimmed(x)))
    whole.unlink()


def fetch_all(key, wanted, seed):
    """(how many requests were made, why it stopped or None) for the lines that are not on the shelf."""
    try:
        most = int(os.environ.get("TOGETHER") or 8)
    except ValueError:
        most = 0
    if not 1 <= most <= 20:
        raise Stop("TOGETHER must be a whole number, 1 to 20")
    new = [w for w in dict.fromkeys(wanted) if not shelf(w[0], seed, *w[1:]).is_file()]
    first, unclear = count(), None
    for voice, lines in bundles(new, most):
        try:
            fetch(key, lines, voice, seed)
        except Unclear as e:
            print(f"  {e}", flush=True)
            unclear = e
        except Stop as e:
            return count() - first, e
    return count() - first, unclear


# ---------------------------------------------------------------- when each part is said


def trimmed(x, keep=0.06, rate=RATE):
    """x without the silence at its ends."""
    lv = levels(x, rate // 50)
    if not lv or max(lv) == 0:
        raise Stop("the voice gave silence: run it again with another SEED")
    on = [i for i, v in enumerate(lv) if v > 0.03 * max(lv)]
    a = max(0, on[0] * rate // 50 - int(keep * rate))
    return x[a : (on[-1] + 1) * rate // 50 + int(keep * rate)]


def borders(x, parts, rate=RATE):
    """The seconds at which one part ends and the next begins: by their letters, moved to the nearest pause."""
    lv, long = levels(x, rate // 50), len(x) / rate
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


def lines_of(text):
    """[(how long to rest before it, words)] of a script: its paragraphs, long ones in parts."""
    out = []
    for n, para in enumerate(re.split(r"\n\s*\n", text.strip())):
        for m, words in enumerate(cut(para, LONGEST)):
            out.append((0.2 if m else 0.6 if n else 0, words))
    return out


def read(text, voice, mood, seed, maxchars, kept=shelf, rate=RATE):
    """(samples, [(from, to, words)]) of a script whose lines are on the shelf."""
    x, cues = array.array("h"), []
    for rest, words in lines_of(text):
        x.extend([0] * int(rest * rate) if x else [])
        got = trimmed(samples(kept(voice, seed, mood, words)), rate=rate)
        start = len(x) / rate
        parts = cut(words, maxchars)
        b = borders(got, parts, rate)
        cues += [(start + a, start + z, p) for a, z, p in zip(b, b[1:], parts)]
        x.extend(got)
    return x, cues


# ---------------------------------------------------------------- main


def key_or_again(name="GEMINI_API_KEY", source="", where="https://aistudio.google.com/apikey (a project without billing)"):  # fmt: skip
    """The key; without one this program is started again by the hub's secret tool, which gives it."""
    if key := os.environ.get(name, "").strip():
        if not re.fullmatch(r"[A-Za-z0-9._-]+", key):  # an error about it would show it
            raise Stop(f"{name} is not one key: it has a space, a line end or another sign in it")  # fmt: skip
        return key
    tool = pathlib.Path.home() / ".local/bin/secret"
    if not tool.is_file() or os.environ.get("PROD_VOICE_ASKED"):
        raise Stop(f"no {name}: the owner makes one at {where} and keeps it in Infisical. ENGINE=f5 reads without it")  # fmt: skip
    sys.stdout.flush()
    env = {**os.environ, "PROD_VOICE_ASKED": "1"}
    source = source or os.environ.get("GEMINI_KEY_FROM") or KEY_FROM
    sys.exit(subprocess.run([str(tool), "run", "--from", source, "--", sys.executable, *sys.argv], env=env, check=False).returncode)  # fmt: skip


def plan(texts, voice, mood, voices=VOICES, default=DEFAULT, maker="Gemini"):
    """{file: (voice, mood, words)}; a wrong name is told before anything is asked."""
    out = {}
    for f, text in texts.items():
        said, words = head(text)
        name = said.get("voice") or voice or default
        if not known(name, voices):
            raise Stop(f"{f.name}: no voice {name}. {maker} has: {', '.join(f'{k} ({v})' for k, v in voices.items())}")  # fmt: skip
        if not words.strip():
            raise Stop(f"{f.name}: no words after its first lines")
        out[f] = (known(name, voices), (said.get("mood") or mood).strip()[:300], words)
    return out


def tts(texts, out, speed, maxchars, save):
    """Reads every script; save(stem, wav bytes, cues, note) writes the files."""
    seed = os.environ.get("SEED", "")
    jobs = plan(texts, os.environ.get("VOICE", ""), os.environ.get("MOOD", ""))
    key = key_or_again()
    print(f"MODEL {MODEL} on Google's free quota, SPEED={speed:g}", flush=True)
    pathlib.Path(out, NOTE).write_text(json.dumps({"engine": "gemini", "model": MODEL}))
    wanted = {f: [(voice, mood, w) for _, w in lines_of(words)] for f, (voice, mood, words) in jobs.items()}  # fmt: skip
    asked, stopped = fetch_all(key, [w for ws in wanted.values() for w in ws], seed)
    print(f"{asked} new request{'' if asked == 1 else 's'}, {count()} today", flush=True)  # fmt: skip
    for f, (voice, mood, words) in jobs.items():
        if not all(shelf(v, seed, m, w).is_file() for v, m, w in wanted[f]):
            continue  # it stopped before this one
        x, cues = read(words, voice, mood, seed, maxchars)
        cues = [(a / speed, b / speed, w) for a, b, w in cues]
        save(f.stem, packed(x), cues, f"{voice}{f', {mood}' if mood else ''}")
    if stopped:
        raise stopped
