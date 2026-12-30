"""One long recording becomes the voices of a story (a part of prod_stickman.py).

A person reads record.pdf from the first page to the last into a telephone, with a breath of about two
seconds between two pages, and pushes the file as take.m4a (take1.wav, take-fah.mp3 ...: any name that begins
with take). Each voice the story names and that is not in the project is cut out of it: what is said is written
down by Whisper and compared with the words of the story, so the order does not matter, and a line that was
read twice is taken as it was read the last time.

  RECORD=1      only this: record.pdf and record.txt to read from, and when there are takes already, takes/ with
                the voices and takes.txt with what was good, what is missing and what to record again"""

import difflib
import math
import pathlib
import subprocess

import prod_stickman_check as checking
import prod_stickman_talk as talk
import prod_stickman_voice as recordings

SOUNDS = {".wav", ".mp3", ".m4a", ".aac", ".flac", ".ogg", ".mp4", ".mov"}
RATE, STEP = 16000, 320  # 20 ms
BREATH = 0.7  # a silence this long ends a piece
SURE, MAYBE = 0.8, 0.55  # how alike what was heard and the line must be
MOOD = {"calm": "สงบ", "happy": "ดีใจ", "sad": "เศร้า", "angry": "โกรธ", "worried": "กังวล", "shocked": "ตกใจ", "sleepy": "ง่วง", "excited": "ตื่นเต้น", "scared": "กลัว",
        "confused": "งง", "annoyed": "รำคาญ", "smug": "ยิ้มเยาะ", "shy": "เขิน", "bored": "เบื่อ", "love": "รัก"}  # fmt: skip


def files(src):
    return sorted(f for f in pathlib.Path(src).iterdir() if f.suffix.lower() in SOUNDS and f.stem.lower().startswith("take"))  # fmt: skip


def wanted(data):
    """[(file, where, who, mood, words)], each file once."""
    out = {}
    for where, r in recordings.rows_of(data):
        mood = r.get("mood") if isinstance(r.get("mood"), str) else ""
        out.setdefault(r["voice"], (r["voice"], where, str(r.get("who") or ""), mood, recordings.words_of(r)))  # fmt: skip
    return list(out.values())


# ---------- finding the pieces ----------


def loudness(path):
    """(the sound at 16 kHz, dB of every 20 ms)"""
    import numpy as np

    raw = subprocess.run(["ffmpeg", "-nostdin", "-hide_banner", "-loglevel", "error", "-i", str(path), "-map", "0:a:0", "-ac", "1", "-ar", str(RATE), "-f", "f32le", "-"],
                         capture_output=True, check=False)  # fmt: skip
    x = np.frombuffer(raw.stdout, np.float32)
    if raw.returncode or len(x) < RATE // 2:
        raise ValueError(f"{path.name}: no sound can be read from it")
    n = len(x) // STEP
    level = 20 * np.log10(np.sqrt((x[: n * STEP].reshape(n, STEP) ** 2).mean(1)) + 1e-6)
    return x, level


def pieces(level, breath=BREATH):
    """[(from, to)] in seconds: where somebody speaks. level: dB of every 20 ms."""
    import numpy as np

    low, high = np.percentile(level, 10), np.percentile(level, 95)
    if high - low < 9:  # nothing stands out: all of it, or nothing
        return [(0.0, len(level) * STEP / RATE)] if high > -45 else []
    on = np.flatnonzero(level > low + 0.35 * (high - low))
    out, gap = [], round(breath * RATE / STEP)
    for i in on:
        if out and i - out[-1][1] <= gap:
            out[-1][1] = i
        else:
            out.append([i, i])
    return [(a * STEP / RATE, (b + 1) * STEP / RATE) for a, b in out if (b - a) * STEP / RATE >= 0.25]  # fmt: skip


def alike(a, b):
    return difflib.SequenceMatcher(None, a, b, autojunk=False).ratio() if a and b else 0.0  # fmt: skip


def matched(lines, heard, most=5):
    """{line: (first piece, last piece, how alike)}. lines: [words]; heard: [(take, words)] in the order they were said.
    A line can be read in several pieces, with a breath inside it; the last good reading of it is taken."""
    want = [checking.sound(x) for x in lines]
    got = [(t, checking.sound(x)) for t, x in heard]
    found = []
    for i, w in enumerate(want):
        for a in range(len(got)):
            words = ""
            for b in range(a, min(len(got), a + most)):
                if got[b][0] != got[a][0]:
                    break
                words += got[b][1]
                r = alike(w, words)
                if r >= MAYBE:
                    found.append((r, a, b, i))
                if len(words) > 1.6 * len(w) + 6:
                    break
    # what was said for one line is not a poor reading of another that is much like it
    top = {}
    for r, a, b, _i in found:
        top[a, b] = max(r, top.get((a, b), 0))
    found = [x for x in found if x[0] >= top[x[1], x[2]] - 0.02]
    # the best first; of two that are nearly as good the later one, which was read again for a reason
    best = {i: max(r for r, *_x, j in found if j == i) for *_y, i in found}
    found = [x for x in found if x[0] >= best[x[3]] - 0.07]
    out, used = {}, set()
    of = {i: sorted((x for x in found if x[3] == i), key=lambda x: (-x[2], -x[0])) for i in best}  # fmt: skip

    def take(i, after=-1, before=math.inf):
        for r, a, b, _i in of[i]:
            if after < a and b < before and not used & set(range(a, b + 1)):
                out[i] = (a, b, r)
                used.update(range(a, b + 1))
                return True
        return False

    for i in sorted((i for i in best if want.count(want[i]) == 1), key=lambda i: -best[i]):  # fmt: skip
        take(i)
    # the same words more than once: where the lines before and after it were read, or else in the order of the story
    again = [i for i in sorted(best) if want.count(want[i]) > 1]
    alone = {i: x for i, x in out.items()}
    for w in dict.fromkeys(want[i] for i in again):
        own = [i for i in again if want[i] == w]
        spans = [(max((alone[k][1] for k in alone if k < i), default=-1), min((alone[k][0] for k in alone if k > i), default=len(got))) for i in own]  # fmt: skip
        rows = [([k for k, x in zip(own, spans) if x == span], span) for span in dict.fromkeys(spans)]  # fmt: skip
        for some, span in [*rows, (own, (-1, len(got)))]:
            here = [i for i in some if i not in out and take(i, *span)]
            for i, x in zip(here, sorted(out[i] for i in here)):
                out[i] = x
    return out


def trouble(x, level, a, b):
    """What is wrong with the sound of a piece, in words, or nothing."""
    import numpy as np

    own = x[round(a * RATE) : round(b * RATE)]
    part = level[round(a * RATE / STEP) : max(1, round(b * RATE / STEP))]
    loud, quiet = np.percentile(part, 90), np.percentile(level, 10)
    out = []
    if (np.abs(own) > 0.985).mean() > 0.0005:
        out.append("เสียงแตก: ถอยห่างไมค์อีกนิด")
    if loud < -42:
        out.append("เบามาก: เข้าใกล้ไมค์")
    if loud - quiet < 18:
        out.append("เสียงรอบข้างดัง: ปิดพัดลมหรือแอร์ หรือย้ายห้อง")
    return out


# ---------- cutting ----------


def room(asked, long):
    """The quiet left before and after a line; less when the story gives it no more seconds than it takes."""
    if isinstance(asked, (int, float)) and 0 <= asked - long < 0.36:
        k = max(0, asked - long - 0.01) / 0.35
        return 0.15 * k, 0.2 * k
    return 0.15, 0.2


def cut(data, src, dest, lang="th"):
    """Cuts the voices that are missing into dest. Returns ({file: path}, takes.txt)."""
    import prod_lips as lips

    src, dest = pathlib.Path(src), pathlib.Path(dest)
    dest.mkdir(parents=True, exist_ok=True)
    need = [w for w in wanted(data) if pathlib.Path(w[0]).name == w[0] and w[0][:1] != "." and not (src / w[0]).is_file()]  # fmt: skip
    asked = {}
    for _w, r in recordings.rows_of(
        data
    ):  # one voice can be in two shots: the shorter one counts
        if isinstance(r.get("seconds"), (int, float)):
            asked[r["voice"]] = min(r["seconds"], asked.get(r["voice"], math.inf))
    takes, parts, notes = [], [], []
    for f in files(src):
        try:
            x, level = loudness(f)
        except ValueError as e:
            notes.append(str(e))
            continue
        takes.append((f, x, level))
        for a, b in pieces(level):
            p = dest / f".piece-{len(parts):03d}.wav"
            sound_of(f, max(0, a - 0.2), b + 0.25, p)
            parts.append((len(takes) - 1, a, b, p))
    heard = lips.listen([p for *_x, p in parts], lang) if parts else {}
    said = [(t, " ".join(w[2] for w in heard[p][0]) if p in heard else "") for t, _a, _b, p in parts]  # fmt: skip
    found = matched([w[4] for w in need], said)
    out, rows = {}, []
    for i, (name, where, _who, _mood, words) in enumerate(need):
        if i not in found:
            rows.append(f"[ยังไม่มี] {name} ({where}): {words}")
            continue
        a, b, r = found[i]
        f, x, level = takes[parts[a][0]]
        begin, end = parts[a][1], parts[b][2]
        before, after = room(asked.get(name), end - begin)
        sound_of(f, max(0, begin - before), end + after, dest / name)
        out[name] = dest / name
        bad = trouble(x, level, begin, end)
        if r < SURE:
            bad.insert(0, f"พูดไม่ตรงบท ได้ยินว่า \"{' '.join(t for _k, t in said[a : b + 1])}\"")  # fmt: skip
        rows.append(f"[{'ควรอัดใหม่' if bad else 'ใช้ได้'}] {name} ({where}): {words}" + "".join(f"\n    {x}" for x in bad))  # fmt: skip
    for *_x, p in parts:
        p.unlink(missing_ok=True)
    good = sum(x.startswith("[ใช้ได้") for x in rows)
    head = f"ตัดจาก {', '.join(f.name for f, *_x in takes) or '-'}: ใช้ได้ {good} จาก {len(need)} ประโยค"
    return out, "\n".join([head, *notes, *rows]) + "\n"


def sound_of(f, a, b, dest):
    subprocess.run(["ffmpeg", "-nostdin", "-hide_banner", "-loglevel", "error", "-y", "-ss", f"{a:.3f}", "-to", f"{b:.3f}", "-i", str(f), "-map", "0:a:0", "-ac", "1", "-ar", "48000", str(dest)],
                   check=True)  # fmt: skip


# ---------- what to read from ----------


def pages(data, dest, name=str):
    """record.pdf: a page for each voice, large enough to read from a telephone that stands on the table."""
    import prod_layout as pl
    from PIL import Image, ImageDraw

    size, out = (1080, 1920), []
    bold = pl.kanit("Kanit-Bold.ttf")
    rows = wanted(data)
    for i, (file, _where, who, mood, words) in enumerate(rows, 1):
        page = Image.new("RGB", size, "#16181d")
        d = ImageDraw.Draw(page)
        d.text((540, 150), f"{i} / {len(rows)}", "#8b93a3", pl.Face(bold, 54, None).fonts[0], anchor="mm")  # fmt: skip
        head = "  ".join(x for x in (name(who) if who else "คนเล่า", MOOD.get(mood, mood)) if x)  # fmt: skip
        d.text(
            (540, 270), head, "#ffd166", pl.Face(bold, 72, None).fonts[0], anchor="mm"
        )
        face, lines, _over = pl.fit(words or "(ไม่มีข้อความในบท)", bold, None, 920, 120, 56, 8)  # fmt: skip
        step = face.size * 1.5
        y = 1000 - step * (len(lines) - 1) / 2
        for x in lines:
            d.text((540, y), x, "white", face.fonts[0], anchor="mm")
            y += step
        d.text((540, 1700), f"ราว {talk.reading_time(words):.0f} วินาที แล้วเงียบ 2 วินาที", "#8b93a3", pl.Face(bold, 46, None).fonts[0], anchor="mm")  # fmt: skip
        d.text((540, 1780), file, "#4d5463", pl.Face(bold, 34, None).fonts[0], anchor="mm")  # fmt: skip
        out.append(page)
    if out:
        out[0].save(dest, save_all=True, append_images=out[1:], resolution=150, quality=88)  # fmt: skip
    return len(out)


HOW = """อัดทีเดียวไฟล์เดียวได้ทั้งเรื่อง
1. เปิด record.pdf บนจอ แล้วเปิดแอปอัดเสียงในโทรศัพท์
2. อ่านทีละหน้า จบหน้าแล้วเงียบ 2 วินาทีก่อนขึ้นหน้าใหม่ พูดผิดก็อ่านประโยคนั้นใหม่ทั้งประโยคได้เลย
3. ห้องเงียบ ปิดพัดลมและแอร์ ห่างปากราวหนึ่งคืบ
4. ตั้งชื่อไฟล์ take.m4a แล้ว push เข้าโปรเจกต์ ระบบตัดแยกประโยคให้เอง
ถ้าเป็นเสียงคนอื่น ขออนุญาตเป็นลายลักษณ์อักษรก่อนใช้

"""
