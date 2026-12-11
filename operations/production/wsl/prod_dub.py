"""prod-ai dub: the speech of each video (or audio file) in another language,
in the speaker's own voice, over the original music and sounds.

  prod-ai dub <project-folder> <out>

Steps, all offline on the WSL GPU:
  1. Whisper (large-v3; MODEL=large-v3-turbo is faster but mishears more Thai)
     writes down what is said, line by line.
  2. Qwen3-4B (the model prod gen uses for Thai prompts) translates the lines,
     asked to keep each about as long to say as the original.
  3. Demucs (htdemucs, MIT) splits the voice from the music and other sounds.
  4. A new voice reads each line, copied from 5-12 s of the speaker:
     Chatterbox Multilingual (MIT) for the 23 languages below, F5-TTS-THAI for
     Thai. Each line starts where the original did; a line that runs long is
     sped up (at most MAXSPEED), and only then pushes the next one later.
  5. Voice and the original background are mixed at -14 LUFS; the picture is
     copied untouched.

Settings:
  TO=en            the language to dub into: th, en, zh, ja, ko, ar, da, de, el,
                   es, fi, fr, he, hi, it, ms, nl, no, pl, pt, ru, sv, sw, tr
  FROM=auto        the language spoken (default: detected)
  VOICE=<name>     a voice made with prod voice instead of the speaker's own
  MIX=replace      replace: the voice replaces the original speech (music and
                   sounds kept); over: the original voice stays under it, 18 dB lower
  MAXSPEED=1.25    how much a long line may be sped up (1.0-1.6)
  SEED=n           the same seed gives the same reading
  Fixed translation: push <name>_<TO>.srt (as a dub job wrote it, edited)
  and the job reads those lines and times instead of translating.

Output: <name>_<TO>.mp4 (or .wav for audio), <name>_<TO>.srt (the new
lines with their times, ready to burn in or upload), <name>_<TO>_voice.wav
(the voice alone), <name>_<TO>.txt (each line: time, original, translation,
how it was fitted) and dub.txt.
"""

import gc
import json
import os
import pathlib
import random
import re
import subprocess
import sys
import tempfile
import time

import numpy as np

from prod_ai import (
    AUDIO,
    MODELS,
    VIDEO,
    inputs,
    load_audio,
    read_subs,
    stamp,
    whisper_model,
)

LANGS = {
    "th": "Thai", "en": "English", "zh": "Chinese (Simplified)", "ja": "Japanese",
    "ko": "Korean", "ar": "Arabic", "da": "Danish", "de": "German", "el": "Greek",
    "es": "Spanish", "fi": "Finnish", "fr": "French", "he": "Hebrew", "hi": "Hindi",
    "it": "Italian", "ms": "Malay", "nl": "Dutch", "no": "Norwegian", "pl": "Polish",
    "pt": "Portuguese", "ru": "Russian", "sv": "Swedish", "sw": "Swahili", "tr": "Turkish",
}  # fmt: skip
VENVS = pathlib.Path.home() / ".local/share/prod"
VOICES = pathlib.Path.home() / "art/voices"
SR = 48000  # mixing rate
TRANSLATE = """Translate the numbered lines of this {src} video transcript into {dst}.
They will be spoken as a dub over the video, so for each line:
- write natural, everyday spoken {dst}, faithful to the meaning;
- keep it about as long to say as the original (shorter is better than longer);
- keep names, brands and numbers; no notes, no explanations.
Answer with JSON only: {{"1": "...", "2": "...", ...}} with exactly the same numbers.

{lines}"""


def run(cmd, **kw):
    return subprocess.run(cmd, check=True, **kw)


def ffmpeg(*args):
    run(
        [
            "ffmpeg",
            "-hide_banner",
            "-nostdin",
            "-loglevel",
            "error",
            "-y",
            *map(str, args),
        ]
    )


def read_pcm(path, rate=SR, channels=2):
    raw = run(
        ["ffmpeg", "-hide_banner", "-loglevel", "error", "-i", str(path), "-vn",
         "-ac", str(channels), "-ar", str(rate), "-f", "f32le", "-"],
        capture_output=True,
    ).stdout  # fmt: skip
    return np.frombuffer(raw, dtype=np.float32).reshape(-1, channels).copy()


def write_wav(path, data, rate=SR):
    """32-bit float wav through ffmpeg (the AI venv has no soundfile)."""
    data = np.ascontiguousarray(data, dtype=np.float32)
    channels = 1 if data.ndim == 1 else data.shape[1]
    run(
        ["ffmpeg", "-hide_banner", "-nostdin", "-loglevel", "error", "-y", "-f", "f32le",
         "-ar", str(rate), "-ac", str(channels), "-i", "-", "-c:a", "pcm_f32le", str(path)],
        input=data.tobytes(),
    )  # fmt: skip


def lufs(path):
    err = subprocess.run(
        ["ffmpeg", "-hide_banner", "-nostdin", "-i", str(path), "-af",
         "ebur128=framelog=quiet", "-f", "null", "-"],
        capture_output=True, text=True, check=True,
    ).stderr  # fmt: skip
    found = re.findall(r"^\s+I:\s+(-?[\d.]+) LUFS", err, re.MULTILINE)
    return float(found[-1]) if found else -70.0


def env_float(name, default, low, high):
    raw = os.environ.get(name, "")
    if not raw:
        return default
    try:
        value = float(raw)
    except ValueError:
        sys.exit(f"{name} must be a number: {raw}")
    if not low <= value <= high:
        sys.exit(f"{name} must be between {low} and {high}: {raw}")
    return value


def free_gpu():
    import torch

    gc.collect()
    torch.cuda.empty_cache()


# ---------------------------------------------------------------- 1. words


def transcribe(files, src_lang):
    """{file: (language, [(start, end, text)])} from Whisper."""
    model = whisper_model(os.environ.get("MODEL", "large-v3"))
    out = {}
    for f in files:
        segs, info = model.transcribe(
            load_audio(f),
            language=None if src_lang == "auto" else src_lang,
            beam_size=5,
            vad_filter=True,
            condition_on_previous_text=False,
            temperature=0.0,  # one try: retries at higher temperatures doubled the time on Thai, same words
        )
        lines = [
            (s.start, s.end, s.text.strip())
            for s in segs
            if s.text.strip() and s.no_speech_prob < 0.6 and s.avg_logprob > -1
        ]
        out[f] = (info.language, lines)
        print(f"{f.name}: {len(lines)} lines in {info.language}", flush=True)
    del model
    free_gpu()
    return out


# ---------------------------------------------------------------- 2. translation


def translate_all(todo, dst):
    """todo: {file: (src_lang, lines)} -> {file: [translations]}."""
    from prod_clips import ask, load_llm

    tok, model = load_llm()
    result = {}
    for f, (src, lines) in todo.items():
        texts = [t for _a, _b, t in lines]
        done = []
        for i in range(0, len(texts), 15):  # 15 lines a time keeps answers whole
            chunk = texts[i : i + 15]
            numbered = "\n".join(f"{n}. {t}" for n, t in enumerate(chunk, 1))
            prompt = TRANSLATE.format(
                src=LANGS.get(src, src), dst=LANGS[dst], lines=numbered
            )
            got = parse(ask(tok, model, prompt), len(chunk))
            for n, t in enumerate(chunk):  # a missing line: ask for it alone
                if not got.get(n + 1):
                    one = TRANSLATE.format(
                        src=LANGS.get(src, src), dst=LANGS[dst], lines=f"1. {t}"
                    )
                    got[n + 1] = parse(ask(tok, model, one), 1).get(1) or t
            done += [got[n + 1] for n in range(len(chunk))]
        result[f] = done
    del model, tok
    free_gpu()
    return result


def parse(answer, count):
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


# ---------------------------------------------------------------- 3. voice and background


def separate(f, tmp):
    """(vocals, background) as 48 kHz stereo float arrays (Demucs htdemucs)."""
    import torch
    from demucs.apply import apply_model
    from demucs.pretrained import get_model

    os.environ.setdefault("TORCH_HOME", str(MODELS / "torch"))
    model = get_model("htdemucs").eval()
    rate = model.samplerate
    wav = torch.from_numpy(read_pcm(f, rate).T.copy())
    ref = wav.mean(0)
    mean, std = ref.mean(), ref.std() + 1e-8
    with torch.inference_mode():
        stems = (
            apply_model(
                model,
                ((wav - mean) / std)[None],
                device="cuda",
                split=True,
                overlap=0.25,
                progress=False,
            )[0]
            * std
            + mean
        )
    vocals = stems[model.sources.index("vocals")]
    background = stems.sum(0) - vocals
    paths = []
    for name, x in (("vocals", vocals), ("background", background)):
        p = pathlib.Path(tmp, f"{name}.wav")
        write_wav(p, x.T.numpy(), rate)
        paths.append(p)
    del model, stems
    free_gpu()
    return [read_pcm(p) for p in paths]


def reference(vocals, lines, tmp):
    """(24 kHz mono wav path, its words): 5-12 s of the speaker, from the
    line closest to 8 s, or the first lines joined."""
    best = sorted(lines, key=lambda x: abs((x[1] - x[0]) - 8))
    pick = [best[0]] if best and 4 <= best[0][1] - best[0][0] <= 12 else []
    if not pick:
        total = 0
        for a, b, t in lines:
            pick.append((a, b, t))
            total += b - a
            if total >= 5:
                break
    pieces, words = [], []
    for a, b, t in pick:
        pieces.append(vocals[int(a * SR) : int(b * SR)].mean(1))
        pieces.append(np.zeros(int(0.25 * SR), dtype=np.float32))
        words.append(t)
    audio = np.concatenate(pieces[:-1])[: 12 * SR]
    raw, ref = pathlib.Path(tmp, "ref_raw.wav"), pathlib.Path(tmp, "ref.wav")
    write_wav(raw, audio)
    ffmpeg("-i", raw, "-af", "loudnorm=I=-20:TP=-2", "-ac", 1, "-ar", 24000, ref)
    return ref, " ".join(words), len(audio) / SR


def voices(engine, lang, ref, ref_text, texts, seconds, seed, tmp):
    """Make one wav per text in the engine's venv; returns their paths."""
    venv = {"chatterbox": "dub-venv", "f5": "tts-venv"}[engine]
    python = VENVS / venv / "bin/python"
    if not python.exists():
        sys.exit(f"{venv} is missing: run ai-setup")
    outs = [pathlib.Path(tmp, f"line{n:04d}.wav") for n in range(len(texts))]
    job = {
        "engine": engine, "lang": lang, "ref_wav": str(ref), "ref_text": ref_text,
        "seed": seed, "lines": [{"text": t, "out": str(o), "seconds": s} for t, o, s in zip(texts, outs, seconds)],
    }  # fmt: skip
    jf = pathlib.Path(tmp, "voice_job.json")
    jf.write_text(json.dumps(job, ensure_ascii=False), encoding="utf-8")
    env = dict(os.environ, PYTHONUNBUFFERED="1", TQDM_DISABLE="1")
    env.pop("LD_LIBRARY_PATH", None)  # the ai-venv CUDA libraries are not this venv's
    run(
        [
            str(python),
            str(pathlib.Path(__file__).with_name("prod_dubvoice.py")),
            str(jf),
        ],
        env=env,
    )
    return outs


def rooms(lines, total, maxspeed):
    """Seconds each line may take: until the next one starts, sped up at most."""
    starts = [a for a, _b, _t in lines] + [total]
    return [
        max(starts[i + 1] - starts[i] - 0.05, 0.3) * maxspeed for i in range(len(lines))
    ]


def thai_seconds(text, room):
    """How long F5 should take to read a Thai line: about 14 letters a second
    (marks above and below count), at most the room it has."""
    letters = len(re.sub(r"[\s.,!?'\"()-]", "", text))
    return round(min(max(letters / 14, 0.8), room), 2)


def trimmed(path):
    """A voice line as 48 kHz mono, silence cut from both ends."""
    out = path.with_name(path.stem + "_t.wav")
    cut = "silenceremove=start_periods=1:start_threshold=-50dB"
    ffmpeg(
        "-i", path, "-af", f"{cut},areverse,{cut},areverse", "-ac", 1, "-ar", SR, out
    )
    return read_pcm(out, SR, 1)[:, 0]


def faster(data, factor, tmp):
    src, out = pathlib.Path(tmp, "slow.wav"), pathlib.Path(tmp, "fast.wav")
    write_wav(src, data)
    ffmpeg("-i", src, "-af", f"rubberband=tempo={factor:.4f}:pitchq=quality", out)
    return read_pcm(out, SR, 1)[:, 0]


def place(lines, waves, length, maxspeed, tmp):
    """The voice track (mono, `length` samples) and a note per line."""
    track = np.zeros(length, dtype=np.float32)
    notes, cursor = [], 0.0
    for i, ((a, _b, _t), wav) in enumerate(zip(lines, waves)):
        start = max(a, cursor)
        nxt = lines[i + 1][0] if i + 1 < len(lines) else length / SR
        room = max(nxt - start - 0.05, 0.3)
        need = len(wav) / SR
        note = "fits"
        if need > room:
            factor = min(need / room, maxspeed)
            wav = faster(wav, factor, tmp)
            note = f"sped up x{factor:.2f}"
            if need / factor > room + 0.05:
                note += f", runs {need / factor - room:.1f}s long"
        if start > a + 0.05:
            note += f", starts {start - a:.1f}s late"
        s = int(start * SR)
        e = min(s + len(wav), length)
        track[s:e] += wav[: e - s]
        cursor = start + len(wav) / SR + 0.1
        notes.append((start, start + len(wav) / SR, note))
    return track, notes


# ---------------------------------------------------------------- main


def fixed_lines(f, lang):
    """Lines from a pushed <name>_<lang>.srt, or None."""
    srt = f.with_name(f"{f.stem}_{lang}.srt")
    if not srt.exists():
        return None
    cues, errors, _warn = read_subs(srt)
    if errors:
        sys.exit(f"{srt.name}: " + "; ".join(errors[:3]))
    return [(a, b, t.replace("\n", " ")) for a, b, t in cues]


def dub(src, out):
    out = pathlib.Path(out)
    lang = os.environ.get("TO", "en").lower()  # not LANG: that is the locale
    if lang not in LANGS:
        sys.exit(f"TO must be one of {', '.join(LANGS)}: {lang}")
    src_lang = os.environ.get("FROM", "auto").lower()
    mix = os.environ.get("MIX", "replace")
    if mix not in ("replace", "over"):
        sys.exit("MIX must be replace or over")
    maxspeed = env_float("MAXSPEED", 1.25, 1.0, 1.6)
    seed = int(os.environ.get("SEED") or random.randrange(1 << 31))
    files = [f for f in inputs(src, VIDEO | AUDIO) if not f.stem.endswith(f"_{lang}")]
    if not files:
        sys.exit("no video or audio files")
    engine = "f5" if lang == "th" else "chatterbox"
    voice_name = os.environ.get("VOICE", "")
    if voice_name and not (VOICES / voice_name / "voice.wav").exists():
        have = sorted(p.name for p in VOICES.glob("*") if (p / "voice.wav").exists())
        sys.exit(f"no voice {voice_name}: {', '.join(have) or 'none yet (prod voice)'}")
    print(f"settings: TO={lang} FROM={src_lang} MIX={mix} MAXSPEED={maxspeed} SEED={seed}"
          f"{' VOICE=' + voice_name if voice_name else ''}", flush=True)  # fmt: skip

    t_all = time.time()
    heard = transcribe(files, src_lang)
    todo, plan = {}, {}
    for f, (spoken, lines) in heard.items():
        if not lines:
            print(f"{f.name}: no speech heard; skipped", flush=True)
            continue
        if spoken == lang:
            print(f"{f.name}: already in {LANGS[lang]}; skipped", flush=True)
            continue
        fixed = fixed_lines(f, lang)
        if fixed:
            plan[f] = (spoken, lines, fixed)
            print(
                f"{f.name}: using {f.stem}_{lang}.srt ({len(fixed)} lines)", flush=True
            )
        else:
            todo[f] = (spoken, lines)
    for f, texts in (translate_all(todo, lang) if todo else {}).items():
        spoken, lines = todo[f]
        plan[f] = (spoken, lines, [(a, b, t) for (a, b, _o), t in zip(lines, texts)])

    log = [f"TO={lang} MIX={mix} MAXSPEED={maxspeed} SEED={seed}", ""]
    made = 0
    for f, (spoken, lines, new) in plan.items():
        t0 = time.time()
        base = f"{f.stem}_{lang}"
        with tempfile.TemporaryDirectory() as tmp:
            vocals, background = separate(f, tmp)
            length = len(vocals)
            if voice_name:
                ref = VOICES / voice_name / "voice.wav"
                ref_text = (
                    (VOICES / voice_name / "voice.txt")
                    .read_text(encoding="utf-8")
                    .strip()
                )
                ref_len = 0
            else:
                ref, ref_text, ref_len = reference(vocals, lines, tmp)
                if engine == "f5" and spoken not in ("th", "en"):
                    print(
                        "  (F5-TTS-THAI reads Thai and English letters only: give VOICE= if the voice sounds wrong)"
                    )
            texts = [t for _a, _b, t in new]
            seconds = (
                [
                    thai_seconds(t, room)
                    for t, room in zip(texts, rooms(new, length / SR, maxspeed))
                ]
                if engine == "f5"
                else [None] * len(texts)
            )
            paths = voices(engine, lang, ref, ref_text, texts, seconds, seed, tmp)
            waves = [trimmed(p) for p in paths]
            track, notes = place(new, waves, length, maxspeed, tmp)

            voice_path = pathlib.Path(tmp, "voice.wav")
            write_wav(voice_path, track)
            gain = lufs(pathlib.Path(tmp, "vocals.wav")) - lufs(voice_path)
            track *= 10 ** (max(min(gain, 20), -20) / 20)  # as loud as the speech was
            stereo = np.repeat(track[:, None], 2, axis=1)
            under = (
                background
                if mix == "replace"
                else background + vocals * 10 ** (-18 / 20)
            )
            mixed_path = pathlib.Path(tmp, "mixed.wav")
            write_wav(mixed_path, under + stereo)
            level = lufs(mixed_path)
            final = pathlib.Path(tmp, "final.wav")
            ffmpeg("-i", mixed_path, "-af", f"volume={-14 - level:.2f}dB,aresample=192000,alimiter=limit=0.871:level=false,aresample=48000",
                   "-ar", SR, final)  # fmt: skip
            write_wav(out / f"{base}_voice.wav", track)
            if f.suffix.lower() in VIDEO:
                ffmpeg("-i", f, "-i", final, "-map", "0:v:0", "-map", "1:a:0", "-c:v", "copy",
                       "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart",
                       "-metadata:s:a:0", f"language={lang}", "-shortest", out / f"{base}.mp4")  # fmt: skip
                result = f"{base}.mp4"
            else:
                ffmpeg("-i", final, out / f"{base}.wav")
                result = f"{base}.wav"
        srt = [f"{i}\n{stamp(s, ',')} --> {stamp(e, ',')}\n{t}\n"
               for i, ((s, e, _n), (_a, _b, t)) in enumerate(zip(notes, new), 1)]  # fmt: skip
        (out / f"{base}.srt").write_text("\n".join(srt), encoding="utf-8")
        rows = [f"{stamp(a, '.')}  {o}\n           -> {t}\n           ({n})"
                for (a, _b, o), (_a, _b2, t), (_s, _e, n) in zip(lines, new, notes)] if len(lines) == len(new) else [
               f"{stamp(a, '.')}  {t}  ({n})" for (a, _b, t), (_s, _e, n) in zip(new, notes)]  # fmt: skip
        (out / f"{base}.txt").write_text(
            f"{f.name}: {LANGS.get(spoken, spoken)} -> {LANGS[lang]}\n\n"
            + "\n".join(rows)
            + "\n",
            encoding="utf-8",
        )
        late = sum("late" in n or "long" in n for _s, _e, n in notes)
        quick = sum("sped" in n for _s, _e, n in notes)
        print(f"{f.name}: {len(new)} lines, {quick} sped up, {late} late or long; "
              f"voice from {'VOICE=' + voice_name if voice_name else f'{ref_len:.0f}s of the speaker'}; "
              f"{time.time() - t0:.0f}s -> {result}", flush=True)  # fmt: skip
        log.append(
            f"{f.name} -> {result}: {len(new)} lines, {quick} sped up, {late} late or long"
        )
        made += 1
    (out / "dub.txt").write_text("\n".join(log) + "\n", encoding="utf-8")
    print(f"done: {made} file(s) in {time.time() - t_all:.0f}s")
    if not made:
        sys.exit(1)
