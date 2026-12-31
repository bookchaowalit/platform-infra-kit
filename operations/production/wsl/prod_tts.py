"""Thai voice-over from text: by Eleven v4, by Google's Gemini, or by F5-TTS-THAI on the WSL GPU.

  prod-ai tts <input> <out>   each <name>.txt in <input> becomes <name>.wav,
                              <name>.mp3 and <name>.srt (one cue per read chunk)

Settings come from the environment (prod tts passes KEY=VALUE):
  ENGINE=eleven    the main voice: prod_eleven_voice.py has its voices and how it keeps to the plan's letters;
                   gemini: the backup, on its free quota (prod_gemini_voice.py; MOOD, GEMINI_DAY); also taken when
                   the voices named are all Gemini's;
                   f5: here, in a copied voice; also taken when VOICE is a voice made with prod voice
  VOICE=<name>     eleven: Bella, Will, Jessica, ...; gemini: Sulafat, Achird, Leda, ...; f5: a voice made with prod voice
                   (~/art/voices/<name>), default: the voice named "default", else the model's sample voice
  SPEED            0.5-1.5; eleven and gemini 1.0, f5 0.85 (its 1.0 drops and blurs more words)
  STEPS=32         f5: 16-64 steps per chunk (more: slower, a little cleaner)
  CFG=2.0          f5: how closely it follows the text (1.0-4.0)
  SEED=<number>    f5: same seed + same text = same reading (default: random, printed)
  MAXCHARS=100     longest subtitle, and for f5 the longest piece read at once
  LUFS=-14         loudness of the result (off: leave it as generated)
  TXTFILES=a.txt/b.txt   only these scripts (prod tts sets it)

Runs from its own venv (~/.local/share/prod/tts-venv, made by ai-setup).
Models: ~/.cache/prod/models/f5-tts-thai and vocos-mel-24khz, pinned and checked.
"""

import hashlib
import os
import pathlib
import random
import re
import subprocess
import sys
import tempfile
import time
import urllib.request

import prod_eleven_voice as eleven
import prod_gemini_voice as gemini

MODELS = pathlib.Path.home() / ".cache/prod/models"
VOICES = pathlib.Path.home() / "art/voices"
HF = "https://huggingface.co"
THAI_REPO, THAI_REV = (
    "VIZINTZOR/F5-TTS-THAI",
    "af023c707f4208e5fc1fce59c1fd1501cfc3fc22",
)
VOCOS_REPO, VOCOS_REV = (
    "charactr/vocos-mel-24khz",
    "0feb3fdd929bcd6649e0e7c5a688cf7dd012ef21",
)
FILES = {
    # (repo, revision, path in repo) -> (local folder, sha256)
    (THAI_REPO, THAI_REV, "model_1000000.pt"): (
        "f5-tts-thai",
        "304db1ac0ff1d0a92f3cc14951ee053e52e25ae13abfdb5dc339cdb9b3bebc62",
    ),
    (THAI_REPO, THAI_REV, "vocab.txt"): (
        "f5-tts-thai",
        "88200c1e2121226fb9b7a12f5d8bab399b856bb7538b1e6b39a220ee9475187c",
    ),
    (THAI_REPO, THAI_REV, "sample/ref_audio.wav"): (
        "f5-tts-thai",
        "f2786aa1c286b572a046a8cc69e6fc5657e0367c69c2c02912b54803fa369f08",
    ),
    (VOCOS_REPO, VOCOS_REV, "config.yaml"): (
        "vocos-mel-24khz",
        "da9033922f969a47f0c160010226919e59f27761fd5066f3828d46de6650b0fc",
    ),
    (VOCOS_REPO, VOCOS_REV, "pytorch_model.bin"): (
        "vocos-mel-24khz",
        "97ec976ad1fd67a33ab2682d29c0ac7df85234fae875aefcc5fb215681a91b2a",
    ),
}
# What the model's sample voice says (from the model card).
SAMPLE_TEXT = "ฉันเดินทางไปเที่ยวที่จังหวัดเชียงใหม่ในช่วงฤดูหนาวเพื่อสัมผัสอากาศเย็นสบาย"
# Model shape of the Thai checkpoint ("v1" in the F5-TTS-THAI project).
ARCH = {
    "dim": 1024,
    "depth": 22,
    "heads": 16,
    "ff_mult": 2,
    "text_dim": 512,
    "text_mask_padding": False,
    "conv_layers": 4,
    "pe_attn_head": 1,
}
SR = 24000


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def fetch(repo, rev, name, folder, want):
    dest = MODELS / folder / pathlib.Path(name).name
    if dest.is_file() and sha256(dest) == want:
        return dest
    dest.parent.mkdir(parents=True, exist_ok=True)
    url = f"{HF}/{repo}/resolve/{rev}/{name}"
    print(f"downloading {repo}/{name} ...", flush=True)
    tmp = dest.with_suffix(dest.suffix + ".part")
    # The URL is built only from the pinned constants above (huggingface.co).
    # nosemgrep: python.lang.security.audit.dynamic-urllib-use-detected.dynamic-urllib-use-detected
    reply = urllib.request.urlopen(url, timeout=60)
    with reply as r, open(tmp, "wb") as f:
        while block := r.read(1 << 20):
            f.write(block)
    got = sha256(tmp)
    if got != want:
        tmp.unlink()
        sys.exit(f"{name}: checksum {got} is not the pinned {want}; not used")
    tmp.replace(dest)
    return dest


def models():
    return {
        name: fetch(repo, rev, name, *spec) for (repo, rev, name), spec in FILES.items()
    }


def env_float(name, default, low, high):
    raw = os.environ.get(name, str(default))
    try:
        value = float(raw)
    except ValueError:
        sys.exit(f"{name} must be a number: {raw}")
    if not low <= value <= high:
        sys.exit(f"{name} must be between {low} and {high}: {raw}")
    return value


# ---------------------------------------------------------------- text


def pieces(text, maxchars):
    """Paragraphs of chunks: split on blank lines, lines and spaces, packed up to maxchars."""
    from pythainlp.tokenize import word_tokenize

    out = []
    for para in re.split(r"\n\s*\n", text.strip()):
        words = []
        for part in para.split():
            if len(part) <= maxchars:
                words.append(part)
                continue
            cur = ""
            for w in word_tokenize(part, engine="newmm"):
                if cur and len(cur) + len(w) > maxchars:
                    words.append(cur)
                    cur = ""
                cur += w
            if cur:
                words.append(cur)
        chunks, cur = [], ""
        for w in words:
            if cur and len(cur) + 1 + len(w) > maxchars:
                chunks.append(cur)
                cur = w
            else:
                cur = f"{cur} {w}" if cur else w
        if cur:
            chunks.append(cur)
        if chunks:
            out.append(chunks)
    return out


def number_words(m):
    from pythainlp.util import num_to_thaiword

    raw = m.group(0).replace(",", "")
    whole, _, frac = raw.partition(".")
    digits = ["ศูนย์", "หนึ่ง", "สอง", "สาม", "สี่", "ห้า", "หก", "เจ็ด", "แปด", "เก้า"]
    if len(whole) > 7:  # phone numbers, codes: digit by digit
        said = "".join(digits[int(d)] for d in whole)
    else:
        said = num_to_thaiword(int(whole))
    if frac:
        said += "จุด" + "".join(digits[int(d)] for d in frac)
    return said


def speakable(text):
    """What the model reads: numbers as Thai words, ๆ repeated, symbols dropped."""
    from pythainlp.tokenize import word_tokenize

    text = re.sub(r"\d[\d,]*(?:\.\d+)?", number_words, text)
    words = word_tokenize(text.replace(" ๆ", "ๆ"), engine="newmm", keep_whitespace=True)
    out = []
    for w in words:
        if w == "ๆ" and out:
            prev = next((x for x in reversed(out) if x.strip()), "")
            out.append(prev)
        else:
            out.append(w)
    text = "".join(out)
    text = re.sub(r"[\"'“”‘’()\[\]{}<>*#@&^~`|\\/_=+%$]", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def stamp(t):
    ms = round(t * 1000)
    return (
        f"{ms // 3600000:02}:{ms // 60000 % 60:02}:{ms // 1000 % 60:02},{ms % 1000:03}"
    )


# ---------------------------------------------------------------- voice


def voice():
    name = os.environ.get("VOICE", "")
    folder = VOICES / (name or "default")
    if (folder / "voice.wav").is_file() and (folder / "voice.txt").is_file():
        text = (folder / "voice.txt").read_text(encoding="utf-8").strip()
        return folder.name, folder / "voice.wav", text
    if name:
        have = sorted(p.name for p in VOICES.glob("*") if (p / "voice.wav").is_file())
        sys.exit(
            f"no voice {name} (made with prod voice): {', '.join(have) or 'none yet'}"
        )
    return "model sample", None, SAMPLE_TEXT


def loudnorm(src, dest, lufs, note=()):
    """One fixed gain to `lufs` and a -1 dBTP limiter; 48 kHz output. Returns the level before."""
    err = subprocess.run(
        [
            "ffmpeg",
            "-hide_banner",
            "-nostdin",
            "-i",
            str(src),
            "-af",
            "ebur128=framelog=quiet",
            "-f",
            "null",
            "-",
        ],
        capture_output=True,
        text=True,
        check=True,
    ).stderr
    level = float(re.findall(r"^\s+I:\s+(-?[\d.]+) LUFS", err, re.MULTILINE)[-1])
    af = f"volume={lufs - level:.2f}dB,aresample=192000,alimiter=limit=0.871:level=false,aresample=48000"
    subprocess.run(
        [
            "ffmpeg",
            "-hide_banner",
            "-nostdin",
            "-loglevel",
            "error",
            "-y",
            "-i",
            str(src),
            "-af",
            af,
            "-ar",
            "48000",
            *note,
            str(dest),
        ],
        check=True,
    )
    return level


def finish(raw, base, cues, lufs, tempo=1.0, tag=""):
    """raw as <base>.wav (48 kHz, at lufs), .mp3 and .srt; what was done to its level. tag is kept inside the sounds."""
    note = ["-metadata", f"comment={tag}"] if tag else []
    quiet = ["ffmpeg", "-hide_banner", "-nostdin", "-loglevel", "error", "-y"]
    with tempfile.TemporaryDirectory() as tmp:
        if tempo != 1:
            slow = pathlib.Path(tmp, "tempo.wav")
            subprocess.run([*quiet, "-i", str(raw), "-af", f"atempo={tempo}", str(slow)], check=True)  # fmt: skip
            raw = slow
        if lufs == "off":
            subprocess.run([*quiet, "-i", str(raw), "-ar", "48000", *note, str(base.with_suffix(".wav"))], check=True)  # fmt: skip
            level = ""
        else:
            was = loudnorm(raw, base.with_suffix(".wav"), lufs, note)
            level = f", {was:.0f} -> {lufs:.0f} LUFS"
    subprocess.run([*quiet, "-i", str(base.with_suffix(".wav")), "-b:a", "192k", *note, str(base.with_suffix(".mp3"))], check=True)  # fmt: skip
    with open(base.with_suffix(".srt"), "w", encoding="utf-8") as srt:
        srt.writelines(
            f"{i}\n{stamp(a)} --> {stamp(b)}\n{line}\n\n"
            for i, (a, b, line) in enumerate(cues, 1)
        )
    return level


def engine(texts=()):
    """eleven, gemini or f5: what ENGINE says, else whose voices are named, else eleven."""
    asked = os.environ.get("ENGINE", "").strip().lower()
    if asked not in ("", "eleven", "gemini", "f5"):
        sys.exit(f"ENGINE must be eleven, gemini or f5: {asked}")
    name = os.environ.get("VOICE", "")
    copied = bool(name) and (VOICES / name / "voice.wav").is_file()
    clouds = {"eleven": eleven.known, "gemini": gemini.known}
    if asked in clouds and copied and not clouds[asked](name):
        sys.exit(f"{name} is a voice made with prod voice: ENGINE=f5 speaks in it, {asked} cannot")  # fmt: skip
    if asked:
        return asked
    if copied:  # also when Eleven or Gemini has a voice of that name
        return "f5"
    if name and not any(k(name) for k in clouds.values()):
        have = sorted(p.name for p in VOICES.glob("*") if (p / "voice.wav").is_file())
        sys.exit(f"no voice {name}. Made with prod voice: {', '.join(have) or 'none yet'}. Eleven: {', '.join(eleven.VOICES)}. Gemini: {', '.join(gemini.VOICES)}")  # fmt: skip
    # scripts written for Gemini name its voices: they stay with it
    named = [n for n in (name, *(gemini.head(t)[0].get("voice", "") for t in texts)) if n]  # fmt: skip
    if any(map(gemini.known, named)) and not any(map(eleven.known, named)):
        return "gemini"
    return "eleven"


def by_cloud(reader, texts, out, maxchars, lufs):
    """The scripts read by Eleven or by Gemini."""
    speed = env_float("SPEED", 1.0, 0.5, 1.5)

    def save(stem, wav, cues, how, tag=""):
        base = pathlib.Path(out, stem)
        with tempfile.TemporaryDirectory() as tmp:
            raw = pathlib.Path(tmp, "raw.wav")
            raw.write_bytes(wav)
            level = finish(raw, base, cues, lufs, speed, tag)
        print(f"{stem}.txt: {how}, {cues[-1][1]:.1f}s of speech{level} -> {stem}.wav .mp3 .srt", flush=True)  # fmt: skip

    try:
        reader.tts(texts, out, speed, maxchars, save)
    except gemini.Stop as e:
        sys.exit(f"prod tts: {e}")


# ---------------------------------------------------------------- main


def tts(src, out):
    src = pathlib.Path(src)
    scripts = (
        [src]
        if src.is_file()
        else sorted(p for p in src.glob("*.txt") if not p.name.startswith((".", "_")))
    )
    if wanted := [n for n in os.environ.get("TXTFILES", "").split("/") if n]:
        scripts = [f for f in scripts if f.name in wanted]
        if missing := set(wanted) - {f.name for f in scripts}:
            sys.exit("not in the project folder: " + ", ".join(sorted(missing)))
    if not scripts:
        sys.exit(f"no .txt scripts in {src}")
    speed = env_float(
        "SPEED", 0.85, 0.5, 1.5
    )  # 1.0 was rushed: about 9 syllables a second
    steps = int(env_float("STEPS", 32, 16, 64))
    cfg = env_float("CFG", 2.0, 1.0, 4.0)
    maxchars = int(env_float("MAXCHARS", 100, 30, 200))
    lufs = os.environ.get("LUFS", "-14")
    if lufs != "off":
        lufs = env_float("LUFS", -14, -30, -9)
    seed = os.environ.get("SEED") or str(random.randrange(1 << 31))
    if not seed.isdigit():
        sys.exit(f"SEED must be a whole number: {seed}")
    texts = {}
    for f in scripts:
        try:
            texts[f] = f.read_text(encoding="utf-8-sig")
        except UnicodeDecodeError:
            sys.exit(f"{f.name}: save it as UTF-8 text")
        if not texts[f].strip():
            sys.exit(f"{f.name}: empty")
    reader = {"eleven": eleven, "gemini": gemini}.get(engine(texts.values()))
    if reader:
        by_cloud(reader, texts, out, maxchars, lufs)
        return
    texts = {
        f: gemini.head(t)[1] for f, t in texts.items()
    }  # voice: and mood: are not read aloud

    files = models()
    vname, vwav, vtext = voice()
    vwav = vwav or files["sample/ref_audio.wav"]

    import numpy as np
    import soundfile as sf
    import torch
    import torchaudio
    from f5_tts.infer.utils_infer import (
        infer_process,
        load_model,
        load_vocoder,
        preprocess_ref_audio_text,
    )
    from f5_tts.model import DiT

    def read_wav(path, *_args, **_kwargs):
        # torchaudio.load now needs torchcodec, whose wheels need CUDA 13; read with soundfile.
        data, rate = sf.read(str(path), dtype="float32", always_2d=True)
        return torch.from_numpy(data.T.copy()), rate

    torchaudio.load = read_wav
    if not torch.cuda.is_available():
        sys.exit("no CUDA GPU visible to torch")
    t0 = time.time()
    vocoder = load_vocoder(
        "vocos",
        is_local=True,
        local_path=str(files["pytorch_model.bin"].parent),
        device="cuda",
    )
    model = load_model(
        DiT,
        ARCH,
        str(files["model_1000000.pt"]),
        mel_spec_type="vocos",
        vocab_file=str(files["vocab.txt"]),
        device="cuda",
    )
    ref_audio, ref_text = preprocess_ref_audio_text(
        str(vwav), vtext, show_info=lambda *_: None
    )
    print(
        f"MODEL F5-TTS-THAI on {torch.cuda.get_device_name(0)}, loaded in {time.time() - t0:.0f}s; "
        f"voice {vname}, SPEED={speed} STEPS={steps} CFG={cfg} SEED={seed}",
        flush=True,
    )

    for f, text in texts.items():
        t0 = time.time()
        paras = pieces(text, maxchars)
        audio, cues, t = [], [], 0.0
        n = 0
        for pi, chunks in enumerate(paras):
            for ci, chunk in enumerate(chunks):
                said = speakable(chunk)
                if not said:
                    continue
                torch.manual_seed(int(seed) + n)
                wav, sr, _ = infer_process(
                    ref_audio,
                    ref_text,
                    said,
                    model,
                    vocoder,
                    mel_spec_type="vocos",
                    show_info=lambda *_: None,
                    nfe_step=steps,
                    cfg_strength=cfg,
                    speed=speed,
                    device="cuda",
                )
                assert sr == SR
                n += 1
                cues.append((t, t + len(wav) / SR, chunk))
                audio.append(np.asarray(wav, dtype=np.float32))
                t += len(wav) / SR
                gap = 0.6 if ci == len(chunks) - 1 and pi < len(paras) - 1 else 0.2
                audio.append(np.zeros(int(gap * SR), dtype=np.float32))
                t += gap
        if not cues:
            print(f"{f.name}: nothing to read", flush=True)
            continue
        wave = np.concatenate(audio[:-1])
        base = pathlib.Path(out, f.stem)
        with tempfile.TemporaryDirectory() as tmp:
            raw = pathlib.Path(tmp, "raw.wav")
            sf.write(raw, wave, SR)
            level = finish(raw, base, cues, lufs)
        print(
            f"{f.name}: {len(cues)} pieces, {len(wave) / SR:.1f}s of speech in {time.time() - t0:.0f}s{level} "
            f"-> {f.stem}.wav .mp3 .srt",
            flush=True,
        )


def main():
    if len(sys.argv) == 2 and sys.argv[1] == "fetch":
        for name, path in models().items():
            print(f"{name:24} {path.stat().st_size / 1e6:8.1f} MB  {path}")
        return
    if len(sys.argv) != 4 or sys.argv[1] != "tts":
        sys.exit(__doc__)
    if not pathlib.Path(sys.argv[2]).exists():
        sys.exit(f"input not found: {sys.argv[2]}")
    pathlib.Path(sys.argv[3]).mkdir(parents=True, exist_ok=True)
    tts(sys.argv[2], sys.argv[3])


if __name__ == "__main__":
    main()
