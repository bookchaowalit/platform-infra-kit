"""The score of a cartoon clip of prod ai stickman (a part of prod_score.py).

"Is this a high-quality, professional-looking picture?" favours pictures that look like photos: of 36 flat cartoon
clips none passed, liked or not. A cartoon is asked what a viewer needs from it instead. Each part is 0-5:

  clear  one picture of every shot: is the main subject clear and well framed? (Qwen3-VL-2B, how sure it is)
  light  the same pictures without the rows of the captions: how far the light parts are from the dark ones
  text   captions.ass: letters a second, size, and whether the apps' own buttons lie over them
  seen   SEEN=1 of this very story: do the pictures show what the words name? Passed 5; found something: under 1.5,
         so the clip stays under 70; never looked at: no part, the score says so and stays under 75

Only the finished clip counts: its music, effects, voices, sheets and masters are parts of it or other copies."""

import hashlib
import json
import pathlib
import re
import unicodedata

ROUND = 1  # raise it when the scoring changes: the clips are measured again
CLIPS = {
    "stickman": ("_stickman.mp4", "_animatic.mp4"),  # the first that is there
    "photostory": ("_photostory.mp4",),
}
MOST = 30  # pictures asked about
WEAK_CLEAR, WEAK_LIGHT = 0.0, 30.0  # a shot under it is named
UNKNOWN = 74  # the most for a clip whose pictures nobody compared with its words: 75 is ready to post
FAST = 20  # letters a second that most people still read
STAMP = re.compile(r"(\d+):(\d+):([\d.]+)")


def only_clip(tool, files):
    """(what is scored, what is left out) of [(file, kind)]. A job without its clip has nothing to score."""
    if tool not in CLIPS:
        return files, []
    for end in CLIPS[tool]:
        clips = [x for x in files if x[1] == "video" and x[0].name.endswith(end)]
        if clips:
            return clips, [x for x in files if x not in clips]
    return [], files


def spec_of(folder):
    """The story as the tool wrote it down, or {}."""
    try:
        return json.loads((folder / "stickman.json").read_text(encoding="utf-8"))["stickman"]  # fmt: skip
    except (OSError, ValueError, KeyError, TypeError):
        return {}


def seen_state(folder, settings):
    """passed, a count of what is to be mended, or None when this very story was not looked at."""
    try:
        import prod_scene as ps
        import prod_stickman as sm
        import prod_stickman_seen as seeing

        story = folder / "stickman.yaml"
        data = ps.load_yaml(story.read_text(encoding="utf-8-sig"), "stickman.yaml")
        project = settings.get("PROJECT") or folder.resolve().parents[1].name
        data, series = sm.library.expand(data)
        root = pathlib.Path(__import__("prod_score").ROOT) / "inbox" / project
        now = seeing.mark(data, series, root if root.is_dir() else None)
        last = json.loads(seeing.kept(project).read_text(encoding="utf-8"))
        if last.get("mark") != now or last.get("error"):
            return None
        if last.get("passed") is True:
            return "passed"
        return max(1, sum(bool(r[2]) for r in last["found"]))
    except (Exception, SystemExit):  # noqa: BLE001 - not known is an answer
        return None


def how(folder, settings, before):
    """What a kept score must agree on: [the way of scoring, seen_state, the story of this job].

    The look is kept for the newest story of a project only. When the story went on, a clip made and scored
    before keeps what was known of it then."""
    try:
        story = hashlib.sha256((folder / "stickman.yaml").read_bytes()).hexdigest()[:16]
    except OSError:
        story = ""
    seen = seen_state(folder, settings)
    if seen is None and story and len(before or []) == 3 and before[2] == story:
        seen = before[1]
    return [ROUND, seen, story]


def held(score, seen):
    """Not known is not passed."""
    return score if seen is not None or score is None else min(score, UNKNOWN)


def seconds(stamp):
    h, m, s = STAMP.match(stamp.strip()).groups()
    return int(h) * 3600 + int(m) * 60 + float(s)


def letters(text):
    """What the eye reads: no spaces, and no marks over or under a letter."""
    return sum(unicodedata.category(c)[0] in "LN" for c in text)


def captions(text):
    """(wide, high, [(from, to, words, size, top, bottom)]) of an .ass file of the tool, in its own pixels."""
    head = {k: int(v) for k, v in re.findall(r"^(PlayRes[XY]): *(\d+)", text, re.MULTILINE)}  # fmt: skip
    style = re.search(r"^Style: Big,(.*)$", text, re.MULTILINE)
    if len(head) < 2 or not style:
        return 0, 0, []
    wide, high = head["PlayResX"], head["PlayResY"]
    style = style[1].split(",")
    usual, margin, out = float(style[1]), float(style[-1]), []
    for line in re.findall(r"^Dialogue: *(.*)$", text, re.MULTILINE):
        row = line.split(",", 4)
        if len(row) < 5:
            continue
        size = re.search(r"\\fs(\d+(?:\.\d+)?)", row[4])
        words = re.sub(r"\{[^}]*\}", "", row[4])
        tall = float(size[1]) if size else usual
        deep = 1.25 * tall * (words.count(r"\N") + 1)
        at = re.search(r"\\pos\(([\d.]+),([\d.]+)\)", row[4])
        top = float(at[2]) if at else high - margin - deep
        out.append((seconds(row[1]), seconds(row[2]), words.replace(r"\N", " "), size is None, top, top + deep, tall))  # fmt: skip
    return wide, high, out


def text_part(text):
    """(0-5 or None, notes, detail). Numbers that run are left out: nobody reads each step."""
    import prod_qc

    from prod_score import lin

    wide, high, rows = captions(text)
    rows = [r for r in rows if r[3] and letters(r[2])]
    if not rows:
        return None, [], {}
    pace = sorted(letters(r[2]) / max(0.1, r[1] - r[0]) for r in rows)
    fast = pace[min(len(pace) - 1, int(len(pace) * 0.9))]
    size = min(r[6] for r in rows) / min(wide, high)
    under = 0.0
    if high > wide:  # the apps lay their own words over a tall clip
        under = sum(r[5] > high * (1 - prod_qc.COVER_BOTTOM) + 1 or r[4] < high * prod_qc.COVER_TOP - 1 for r in rows) / len(rows)  # fmt: skip
    got = min(lin(fast, FAST + 12, FAST), lin(size, 0.03, 0.07)) - 2 * under
    notes = []
    if fast > FAST + 4:
        notes.append(f"ซับบางบรรทัดอ่านไม่ทัน ({fast:.0f} ตัวอักษรต่อวินาที ควรไม่เกิน {FAST})")
    if size < 0.05:
        notes.append("ตัวหนังสือซับเล็กไปสำหรับจอมือถือ")
    if under >= 0.1:
        notes.append(f"ซับ {under:.0%} อยู่ตรงที่ปุ่มและข้อความของแอปทับ")
    return round(max(0.0, got), 2), notes, {"letters_a_second": round(fast, 1), "caption_size": round(size, 3), "under_buttons": round(under, 2)}  # fmt: skip


def moments(spec, length):
    """[(shot, second)]: late in every shot, when what it is about has come."""
    shots = spec.get("shots") or {}
    try:
        import prod_stickman as sm

        begin = sm.starts(spec)[0]
        out = [(n, begin[n] + 0.6 * s["seconds"]) for n, s in shots.items()]
    except (Exception, SystemExit):  # noqa: BLE001 - another version wrote it
        out = []
    out = [x for x in out if x[1] < length - 0.1]
    if not out:
        n = max(3, min(12, round(length / 4)))
        out = [(f"{length * (i + 0.5) / n:.0f}s", length * (i + 0.5) / n) for i in range(n)]  # fmt: skip
    step = max(1, len(out) / MOST)
    return [out[int(i * step)] for i in range(min(MOST, len(out)))]


def spread(img, bands=()):
    """How far the light parts are from the dark ones (0-100), without the rows of bands [(from, to)] 0-1."""
    import cv2
    import numpy as np

    a = np.asarray(img.convert("RGB"))
    keep = np.ones(a.shape[0], bool)
    for top, bottom in bands:
        keep[max(0, int(top * len(keep))) : max(0, int(bottom * len(keep)) + 1)] = False
    if keep.sum() < 0.3 * len(keep):
        keep[:] = True
    light = cv2.cvtColor(a[keep], cv2.COLOR_RGB2LAB)[..., 0].astype(float) / 2.55
    return float(np.percentile(light, 97) - np.percentile(light, 3))


def pictures(clip, folder, length, grab):
    """[(shot, picture, spread)]; grab(clip, second) gives a picture or None."""
    try:
        _w, high, rows = captions((folder / "captions.ass").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        high, rows = 0, []
    out = []
    for name, t in moments(spec_of(folder), length):
        if (img := grab(clip, t)) is not None:
            bands = [(r[4] / high, r[5] / high) for r in rows if r[0] <= t <= r[1]]
            out.append((name, img, spread(img, bands)))
    return out


def named(rows, most=5):
    names = [n for n, _v in sorted(rows, key=lambda x: x[1])]
    return ", ".join(names[:most]) + (f" และอีก {len(names) - most}" if len(names) > most else "")  # fmt: skip


def measured(folder, pics, seen):
    """(parts, notes, detail) of what needs no GPU."""
    from prod_score import lin

    parts, notes, detail = {}, [], {}
    if seen is None:
        notes.append("ยังไม่ได้ตรวจว่าภาพตรงกับบทไหม (SEEN=1)")
    elif seen == "passed":
        parts["seen"] = 5.0
    else:
        parts["seen"] = round(max(0.0, 1.4 - 0.2 * (seen - 1)), 2)
        notes.append(f"ภาพยังไม่ตรงกับบท {seen} จุด (seen.txt)")
    detail["seen"] = seen
    if pics:
        each = [(n, s) for n, _i, s in pics]
        parts["light"] = round(sum(lin(s, 15, 55) for _n, s in each) / len(each), 2)
        detail["light"] = {n: round(s) for n, s in each}
        if weak := [x for x in each if x[1] < WEAK_LIGHT]:
            notes.append(f"มืดหรือสีใกล้กันจนกลืน: {named(weak)}")
    try:
        text = (folder / "captions.ass").read_text(encoding="utf-8")
        got, said, more = text_part(text)
    except (OSError, ValueError):
        got, said, more = None, [], {}
    if got is not None:
        parts["text"] = got
    return parts, notes + said, detail | more


def clear(looker, pics, question):
    """(0-5, notes, detail): the mean of the shots, and which are weak."""
    from prod_score import lin

    each = [(n, looker.log_odds(i, question)) for n, i, _s in pics]
    got = round(sum(lin(v, -1.5, 3) for _n, v in each) / len(each), 2)
    weak = [x for x in each if x[1] < WEAK_CLEAR]
    notes = [f"มองไม่ออกทันทีว่าต้องดูอะไร: {named(weak)}"] if weak else []
    return got, notes, {"clear": {n: round(v, 2) for n, v in each}}
