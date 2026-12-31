"""Voices that a person records for prod ai stickman: what is still to be recorded (record.txt), and
recordings made clean (a part of prod_stickman.py).

A story may name recordings that are not there yet: PREVIEW=1 then shows the pictures with the time
the words need, and record.txt says what to read into which file."""

import copy
import os
import pathlib
import subprocess

import prod_stickman_talk as talk
import prod_stickman_words as words

# silence before and after goes, then hum and hiss; every voice comes out equally loud
QUIET = "silenceremove=start_periods=1:start_threshold=-42dB:start_silence=0.06"
CLEAN = f"highpass=f=75,afftdn=nr=14:nf=-32,{QUIET},areverse,{QUIET},areverse,loudnorm=I=-17:TP=-2:LRA=9,aresample=48000"  # fmt: skip


def words_of(row):
    """What is read in a shot or a line: its text, or the captions of the shot."""
    said = row.get("text", row.get("say"))
    if isinstance(said, str):
        return " ".join(words.plain(said).split())
    if isinstance(said, list):
        parts = [x.get("text") if isinstance(x, dict) else x for x in said]
        return " ".join(" ".join(words.plain(str(x)).split()) for x in parts if x)
    return " ".join(str(row.get(k) or "") for k in ("title", "sub")).strip()


def rows_of(data):
    """[(where, the table that names a voice)] of a story as it was read from its yaml."""
    out = []
    shots = data.get("shots")
    named = [(k, data.get(k)) for k in ("intro", "outro")]
    named += list(shots.items()) if isinstance(shots, dict) else []
    for name, shot in named:
        if not isinstance(shot, dict):
            continue
        if isinstance(shot.get("voice"), str):
            out.append((name, shot))
        lines = shot.get("talk")
        for i, x in enumerate(lines if isinstance(lines, list) else []):
            if isinstance(x, dict) and isinstance(x.get("voice"), str):
                out.append((f"{name}.{i + 1} {x.get('who', '')}".strip(), x))
    return out


def missing(data, src):
    return [(w, r) for w, r in rows_of(data) if not (pathlib.Path(src) / r["voice"]).is_file()]  # fmt: skip


def to_read(data, src):
    """record.txt: file by file what to say, in what mood and in about how long."""
    out = ["อัดเสียงทีละไฟล์ตามนี้ แล้ว push ไฟล์เข้าโปรเจกต์ (ชื่อไฟล์ต้องตรง)",
           "อัดในห้องเงียบ ห่างปากราวหนึ่งคืบ เว้นเงียบหัวท้ายได้ ระบบตัดให้เมื่อใส่ recorded: true", ""]  # fmt: skip
    seen = set()
    for where, r in rows_of(data):
        if r["voice"] in seen:
            continue
        seen.add(r["voice"])
        there = "มีแล้ว" if (pathlib.Path(src) / r["voice"]).is_file() else "ยังไม่มี"
        words = words_of(r)
        mood = f" อารมณ์ {r['mood']}" if isinstance(r.get("mood"), str) else ""
        out.append(f"[{there}] {r['voice']} ({where}{mood}, ราว {talk.reading_time(words):.0f} วินาที)")  # fmt: skip
        out.append(f"    {words or '(ไม่มีข้อความในบท)'}")
    return "\n".join(out) + "\n"


def without(data, src):
    """The story without the recordings that are not there: a shot is as long as its words need."""
    data = copy.deepcopy(data)
    for where, r in missing(data, src):
        r.pop("voice", None)  # two shots can be one table (a yaml anchor)
        for k in ("lips", "cut", "lap"):
            r.pop(k, None)
        if "." in where:  # a line of talk: without words it still takes its turn
            r.setdefault("text", "...")
        if "text" not in r and "title" not in r:
            said = r.get("say") if isinstance(r.get("say"), list) else []
            times = [x[k] for x in said if isinstance(x, dict) for k in ("at", "to") if isinstance(x.get(k), (int, float))]  # fmt: skip
            r.setdefault("seconds", round(max([1.0, talk.reading_time(words_of(r)) + 0.3, *(x + 0.3 for x in times)]), 2))  # fmt: skip
    return data


def tidy(data, src, folder, keep):
    """The project again in folder, with each recording cleaned; keep gets the clean ones too."""
    src, folder, keep = pathlib.Path(src), pathlib.Path(folder), pathlib.Path(keep)
    keep.mkdir(parents=True, exist_ok=True)
    voices = {r["voice"] for _w, r in rows_of(data)}
    stems = [pathlib.Path(v).stem for v in sorted(voices)]
    if twice := sorted({x for x in stems if stems.count(x) > 1}):
        raise ValueError(
            f"two recordings are called {twice[0]}: give each its own name"
        )
    for f in src.iterdir():
        if f.name not in voices:
            os.symlink(f.resolve(), folder / f.name)
            continue
        made = keep / f"{f.stem}.wav"
        r = subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-i", str(f), "-map", "0:a:0", "-ac", "1",
                            "-af", CLEAN, str(made)], capture_output=True, text=True, check=False)  # fmt: skip
        if r.returncode or made.stat().st_size < 4000:  # nothing over the silence
            raise ValueError(f"{f.name}: no voice is heard in it: record it again, a little louder")  # fmt: skip
        os.symlink(made.resolve(), folder / f.name)
    return folder
