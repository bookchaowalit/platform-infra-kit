"""Thai voice-over by ElevenLabs' Eleven v4: the main voice of prod tts (ENGINE=eleven).

Called by prod_tts.py, which says how to run it. A script may begin with lines that say who speaks and how:

  voice: Will
  mood: disappointed, sighing
  พลาดไปวันหนึ่งแล้ว งั้นเลิกเลยดีไหม

Settings (KEY=VALUE of prod tts):
  VOICE=Bella      one of VOICES below; a line voice: in a script is for that script alone
  MOOD='warm'      how it is said, in English; a line mood: in a script is for that script alone
  SPEED=1.0        0.5-1.5: faster or slower, at the same pitch
  SEED=<number>    another number: another reading. The same words, voice, mood and SEED are not asked for again
                   (~/.cache/prod/eleven-voice), so they cost no letters twice

It never goes over the letters of the account's own plan: before the first line it looks at what is left, and when the
whole job does not fit it reads nothing and says so. It does not go on in another voice by itself.
A reading made on the free plan has no commercial licence: the sound file and the job say so (prod rights, prod post),
and once the account is on a paid plan the same script is read anew.

The key: ELEVENLABS_API_KEY in the environment, else the hub's `secret` tool gives it (ELEVEN_KEY_FROM).
"""

import array
import datetime
import hashlib
import http.client
import json
import os
import pathlib
import subprocess
import time
import urllib.error
import urllib.parse
import urllib.request

import prod_gemini_voice as gv
from prod_gemini_voice import Stop

MODEL = "eleven_v4"
SITE = "https://api.elevenlabs.io"
KEY_FROM = "/empire-platform:ELEVENLABS_API_KEY"
RATE = 44100
DEFAULT = "Bella"
VOICES = {
    "Bella": "woman, warm, bright", "Will": "young man, relaxed", "Jessica": "young woman, playful",
    "Adam": "man, firm", "Alice": "woman, clear", "Bill": "old man, wise", "Brian": "man, deep, comforting",
    "Callum": "man, husky", "Charlie": "young man, energetic", "Chris": "man, down-to-earth",
    "Daniel": "man, news reader", "Eric": "man, smooth", "George": "man, storyteller", "Harry": "young man, rough",
    "Laura": "young woman, quirky", "Liam": "young man, confident", "Lily": "woman, velvety",
    "Matilda": "woman, professional", "River": "neutral, calm", "Roger": "man, casual", "Sarah": "young woman, mature",
}  # fmt: skip
IDS = {
    "Adam": "pNInz6obpgDQGcFmaJgB", "Alice": "Xb7hH8MSUJpSbSDYk0k2", "Bella": "hpp4J3VqNfWAUOO0d1Us",
    "Bill": "pqHfZKP75CvOlQylNhV4", "Brian": "nPczCjzI2devNBz1zQrb", "Callum": "N2lVS1w4EtoT3dr4eOWO",
    "Charlie": "IKne3meq5aSn9XLyUdCD", "Chris": "iP95p4xoKVk53GoZ742B", "Daniel": "onwK4e9ZLuTAKqWW03F9",
    "Eric": "cjVigY5qzO86Huf0OWal", "George": "JBFqnCBsd6RMkjVDRZzb", "Harry": "SOYHLrjzK2X1ezoPC6cr",
    "Jessica": "cgSgspJ2msm6clMCkdW9", "Laura": "FGY2WhTYpPnrIDTdsKH5", "Liam": "TX3LPaxmHKxFdv7VOQHJ",
    "Lily": "pFZP5JQG7iQjIQuC4Bku", "Matilda": "XrExE9yKIg1WjnnlVkGX", "River": "SAz9YHcvj6GT2YYXdXww",
    "Roger": "CwhRBWXzGAHq8TQ4Fs17", "Sarah": "EXAVITQu4vr4xnSDxMaL", "Will": "bIHbv24MWmeRgasZH58o",
}  # fmt: skip
CHOICE = (
    "Ask the owner: wait, a paid plan (the owner makes it, from $6 a month), or all of it in the backup voice "
    "(ENGINE=gemini, with Gemini's names in VOICE= and in the voice: lines)"
)


def known(name):
    return gv.known(name, VOICES)


# ---------------------------------------------------------------- asking ElevenLabs


def site():
    url = os.environ.get("ELEVEN_URL", SITE)  # the tests put a pretend one here
    u = urllib.parse.urlsplit(url)
    if url != SITE and not (u.scheme == "http" and u.hostname == "127.0.0.1"):
        raise Stop("ELEVEN_URL is for the tests only (http://127.0.0.1)")
    return url


def call(key, path, body=None):
    """The answer's bytes; what went wrong as a Stop. A line is only sent again when it was
    plainly refused (429): after another failure it may have been read, and counted."""
    url, opener = site() + path, urllib.request.build_opener(gv.NoRedirect)
    data = None if body is None else json.dumps(body).encode()
    for turn in range(4):
        # The address is the pinned one above, or this machine in a test.
        # nosemgrep: python.lang.security.audit.dynamic-urllib-use-detected.dynamic-urllib-use-detected
        r = urllib.request.Request(url, data, {"xi-api-key": key, "Content-Type": "application/json", "User-Agent": "prod-tts"})  # fmt: skip
        try:
            with opener.open(r, timeout=180) as a:
                return a.read()
        except urllib.error.HTTPError as e:
            answer = e.read().decode("utf-8", "replace").replace(key, "<key>")
            answer = " ".join(answer.split())
            if "quota_exceeded" in answer:
                raise Stop(f"the letters of the Eleven plan are used up. {CHOICE}") from None  # fmt: skip
            if (e.code == 429 or (e.code >= 500 and body is None)) and turn < 3:
                rest = 5 * (turn + 1)
                print(f"  waiting {rest} s for Eleven", flush=True)
                time.sleep(rest)
                continue
            if e.code in (401, 403):
                raise Stop(f"ElevenLabs does not take the key for this ({e.code}): {answer[:200]}") from None  # fmt: skip
            raise Stop(f"ElevenLabs said {e.code}: {answer[:300]}") from None
        except (OSError, http.client.HTTPException) as e:
            # it may have been read and counted: letters are not spent on a guess
            raise Stop(f"no answer from ElevenLabs ({type(e).__name__}). What was read so far is kept: run the job again") from None  # fmt: skip
    raise Stop("ElevenLabs does not answer")


class Allowance:
    """The letters of the plan. ElevenLabs' own count comes late, so what went out from here is counted too."""

    def __init__(self, key):
        try:
            d = json.loads(call(key, "/v1/user/subscription"))
            self.free = d["tier"] == "free"
            self.limit, used = int(d["character_limit"]), int(d["character_count"])
            self.month = str(d.get("next_character_count_reset_unix") or "")
        except (ValueError, KeyError, TypeError):
            raise Stop("ElevenLabs does not say what is left of the plan: nothing was read") from None  # fmt: skip
        self.note = pathlib.Path.home() / ".local/state/prod/eleven-voice.json"
        try:
            mine = int(json.loads(self.note.read_text())[self.month])
        except (OSError, ValueError, KeyError, TypeError):
            mine = 0
        self.used = max(used, mine)

    @property
    def left(self):
        return max(0, self.limit - self.used)

    @property
    def renews(self):
        if not self.month.isdigit():
            return ""
        day = datetime.datetime.fromtimestamp(int(self.month)).astimezone()
        return f" (new ones on {day:%d %b %Y})"

    def spend(self, letters):
        self.used += letters
        self.note.parent.mkdir(parents=True, exist_ok=True)
        self.note.write_text(json.dumps({self.month: self.used}))


def said(words, mood):
    """The words as they go out: the mood in brackets before them."""
    mood = " ".join(mood.replace("[", " ").replace("]", " ").split())
    return f"[{mood}] {words}" if mood else words


def ask(key, voice, mood, words, seed):
    """One line as a .wav."""
    body = {
        "model_id": MODEL,
        "language_code": "th",
        "inputs": [{"text": said(words, mood), "voice_id": IDS[voice]}],
    }
    if seed:
        body["seed"] = int(seed)
    raw = call(key, "/v1/text-to-dialogue?output_format=mp3_44100_128", body)
    r = subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-i", "pipe:0", "-ac", "1", "-ar", str(RATE), "-f", "s16le", "-"], input=raw, capture_output=True, check=False)  # fmt: skip
    if r.returncode or not r.stdout:
        raise Stop("ElevenLabs gave no sound for these words: change them")
    x = array.array("h")
    x.frombytes(r.stdout[: len(r.stdout) // 2 * 2])
    return gv.packed(x, RATE)


def shelf(plan, voice, seed, mood, words):
    """The file in which a reading is kept; one from the free plan is not used on a paid one."""
    name = hashlib.sha256(json.dumps([MODEL, plan, voice, seed, mood, words]).encode())
    folder = pathlib.Path.home() / ".cache/prod/eleven-voice"
    folder.mkdir(parents=True, exist_ok=True)
    return folder / f"{name.hexdigest()[:32]}.wav"


# ---------------------------------------------------------------- main


def tts(texts, out, speed, maxchars, save):
    """Reads every script; save(stem, wav bytes, cues, how, tag) writes the files."""
    seed = os.environ.get("SEED", "")
    if seed and int(seed) > 4294967295:
        raise Stop("SEED for Eleven is at most 4294967295")
    jobs = gv.plan(texts, os.environ.get("VOICE", ""), os.environ.get("MOOD", ""), VOICES, DEFAULT, "Eleven")  # fmt: skip
    key = gv.key_or_again("ELEVENLABS_API_KEY", os.environ.get("ELEVEN_KEY_FROM") or KEY_FROM, "https://elevenlabs.io")  # fmt: skip
    have = Allowance(key)
    plan = "free" if have.free else "paid"

    def kept(voice, _seed, mood, words):
        return shelf(plan, voice, seed, mood, words)

    wanted = {f: [(voice, mood, w) for _, w in gv.lines_of(words)] for f, (voice, mood, words) in jobs.items()}  # fmt: skip
    new = [w for w in dict.fromkeys(w for ws in wanted.values() for w in ws) if not kept(w[0], "", *w[1:]).is_file()]  # fmt: skip
    need = sum(len(said(words, mood)) for _, mood, words in new)
    print(f"MODEL {MODEL}, {plan} plan, SPEED={speed:g}: {need} new letters, {have.left} left{have.renews}", flush=True)  # fmt: skip
    if need > have.left:
        raise Stop(f"this job needs {need} letters and the Eleven plan has {have.left} left{have.renews}. Nothing was read. {CHOICE}")  # fmt: skip
    for voice, mood, words in new:
        have.spend(len(said(words, mood)))  # first: a job killed here has sent it
        gv.keep(kept(voice, "", mood, words), ask(key, voice, mood, words, seed))
    note = {"engine": "eleven", "model": MODEL, "plan": plan}
    pathlib.Path(out, gv.NOTE).write_text(json.dumps(note))
    for f, (voice, mood, words) in jobs.items():
        x, cues = gv.read(words, voice, mood, seed, maxchars, kept, RATE)
        cues = [(a / speed, b / speed, w) for a, b, w in cues]
        save(f.stem, gv.packed(x, RATE), cues, f"{voice}{f', {mood}' if mood else ''}", f"prod voice: eleven {plan}")  # fmt: skip
    if have.free:
        print("Made on the free plan: not for ads, sales or paid work. For those, read it again on a paid plan.", flush=True)  # fmt: skip
