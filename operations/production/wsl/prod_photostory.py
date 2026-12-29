"""prod-ai photostory: a story told with moving pictures, from one text file (photostory.yaml).

  style: documentary         # or mystery: how the pictures are drawn, the light, the words, the music
  shots:
    s01: {seconds: 4, picture: "นักฟุตบอลเดินลงสนามโคลนคนเดียว มองจากข้างหลัง", say: "ไม่มีใครรู้จักชื่อเขา"}
    s02: {seconds: 4, file: boots.jpg, move: left, say: "รองเท้าคู่เดียวที่แม่ซื้อให้"}
    s03:
      seconds: 4
      picture: "silhouette of a player raising both arms to a roaring crowd, seen from behind"
      move: pull
      pick: 2                # the second take; left out: the one the picture judge likes best
      say: [{text: "แล้วทั้งสนาม", to: 1.8}, {at: 2, text: "ก็ลุกขึ้นยืน", color: "#ffd030"}]

picture  what to draw (SDXL), Thai or English: the place, who, seen from where. The style adds the look
file     a pushed picture instead: a real photo is better than a drawn one for a true story
move     push pull left right up down orbit still; strength: 1 (0.3-2)
say      captions, as in prod ai stickman; voice: a pushed sound file (a shot without seconds is as
         long as the voice, and the music goes down under it)

For the whole story, all optional:
  size: 1080x1920            # 1920x1080 for a wide clip; fps: 30
  look: "1970s colour film photograph"   # instead of the style's own words
  bw: false                  # documentary is black and white unless this says no
  avoid: "cars, phones"      # what to keep out of the pictures
  takes: 2                   # pictures drawn for each shot (1-6); seed: 7
  fade: 0.4                  # seconds from one shot to the next; 0 cuts
  label: "ภาพจำลองด้วย AI"     # small words in the corner all through
  music: {make: "slow piano"}   # or music: song.mp3, or music: none; left out: what fits the style

PREVIEW=1 draws the pictures and stops: look at preview.jpg (each shot's takes, the chosen one
framed), then set pick: or change picture:, push and run it again. The pictures are kept, so the
full run after it takes about a minute and a half for each ten seconds.

Output: <project>_photostory.mp4 (captions and sound in it), captions.ass, pictures/<shot>_<take>.png,
shots/<shot>.mp4 without look and captions, music.wav, check.jpg, photostory.json, photostory.txt.
Only what changed is made again: new words, a new voice or new music draw no picture.

LUFS=-14; FORCE=1: make everything again. About a minute a picture on the RTX 3050.
"""

import gc
import os
import pathlib
import re
import subprocess
import sys
import tempfile
import time
import zlib

import prod_scene as ps
import prod_stickman as sm
from prod_3d import fail

VERSION = 1  # part of every key: raise it when the same input would give another result
NAMES = ("photostory.yaml", "photostory.yml", "photostory.txt")
PICTURES = {".png", ".jpg", ".jpeg", ".webp", ".tif", ".tiff"}
MOVES = ("push", "pull", "left", "right", "up", "down", "orbit", "still")
STEPS, CFG = 30, 6.5
KEYS = {
    "top": {"style", "size", "fps", "look", "bw", "avoid", "takes", "seed", "fade", "label", "music", "shots"},
    "shot": {"seconds", "picture", "file", "move", "strength", "pick", "takes", "seed", "say", "voice"},
}  # fmt: skip
STYLES = {
    "documentary": {
        "look": "1960s black and white press photograph",
        "light": "dramatic light, film grain",
        "avoid": "color, signboards, writing, letters, numbers, deformed hands",
        "music": {"make": "nostalgic cinematic documentary score, slow piano, warm strings, hopeful", "bpm": 72},
        "bw": True,
        "fade": 0.4,
        "words": 0.085,  # caption size, a share of the width
        "grow": r"\t(0,3000,\fscx104\fscy104)",
        "in": 400,
        "grade": "curves=m='0/0.02 0.5/0.47 1/0.95',noise=alls=16:allf=t,vignette=PI/4.5",
    },
    "mystery": {
        "look": "anime background art",
        "light": "night, moonlight, eerie, cinematic, highly detailed",
        "avoid": "letters, blood, gore, child, deformed hands",
        "music": {"make": "dark ambient horror drone, distant metallic echoes, low rumble, tense", "bpm": 60},
        "bw": False,
        "fade": 0.4,
        "words": 0.081,
        "grow": "",
        "in": 700,
        # a lamp that fails for a moment every few seconds
        "grade": "eq=brightness='-0.03+0.025*sin(23*t)*gt(mod(t,3.7),3.2)':eval=frame:saturation=0.7,"
        "colorbalance=rs=-0.06:bs=0.1:rm=-0.08:bm=0.08,curves=m='0/0 0.5/0.36 1/0.88',noise=alls=9:allf=t,vignette=PI/4",
    },
}  # fmt: skip
# SDXL reads about 77 tokens: the style's words have to fit beside the picture's own
ENGLISH = """Rewrite this request for a picture as one short English prompt for an image model.
Translate each Thai word faithfully and keep its exact meaning; do not swap a thing for another.
Keep every person, thing, place and viewpoint it asks for; add nothing it does not ask for.
Leave out words about style, light and quality. Write comma-separated phrases, at most 30 words.
Answer with the English prompt only, no quotes, no other text.

Request: {text}"""


# ---------- reading photostory.yaml ----------


def words_of(v, where):
    if not isinstance(v, str) or not v.strip():
        fail(f"{where}: words, in quotes")
    return " ".join(v.split())


def yes_no(v, where):
    if not isinstance(v, bool):
        fail(f"{where}: true or false")
    return v


def whole(v, where, lo, hi):
    n = ps.number(v, where, lo, hi)
    if n != int(n):
        fail(f"{where}: a whole number, not {v}")
    return int(n)


def pushed_picture(v, where, src):
    if not isinstance(v, str) or "/" in v or "\\" in v or v.startswith("."):
        fail(f"{where}: the name of a pushed picture, not {v!r}")
    if pathlib.Path(v).suffix.lower() not in PICTURES:
        fail(f"{where}: a picture ({', '.join(sorted(PICTURES))}), not {v}")
    if not (src / v).is_file():
        fail(f"{where}: {v} is not in the project; push it first")
    return v


def read_shot(name, v, src, top):
    where = f"shots.{name}"
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9-]*", str(name)):
        fail(f"{where}: a shot's name has only letters, digits and -")
    v = ps.table(v, where, KEYS["shot"])
    if ("picture" in v) == ("file" in v):
        fail(f"{where}: picture: what to draw, or file: a pushed picture")
    voice = sm.pushed(v["voice"], f"{where}.voice", src) if "voice" in v else None
    if "seconds" in v:
        seconds = ps.number(v["seconds"], f"{where}.seconds", 1, 30)
        if (
            voice and sm.length_of(src / voice) > seconds + 0.01
        ):  # .ogg says a little more than it plays
            fail(f"{where}: {voice} is longer than {seconds:g} s; leave seconds out")
    elif voice:
        seconds = max(1.0, round(sm.length_of(src / voice) + 0.3, 2))
    else:
        fail(f"{where}: seconds: how long it is")
    out = {
        "seconds": seconds,
        "move": sm.one_of(v.get("move", "push"), f"{where}.move", MOVES),
        "strength": ps.number(v.get("strength", 1), f"{where}.strength", 0.3, 2),
        "say": sm.read_say(v.get("say"), where, seconds),
        "voice": voice,
    }
    if "file" in v:
        extra = sorted({"pick", "takes", "seed"} & set(v))
        if extra:
            fail(f"{where}: {extra[0]}: only for a picture that is drawn")
        return {**out, "file": pushed_picture(v["file"], f"{where}.file", src)}
    takes = whole(v.get("takes", top["takes"]), f"{where}.takes", 1, 6)
    # a seed of its own for each name: moving or adding a shot changes no other picture
    seed = whole(v.get("seed", top["seed"] + zlib.crc32(str(name).encode()) % 10**6), f"{where}.seed", 0, 2**31 - 9)  # fmt: skip
    pick = whole(v["pick"], f"{where}.pick", 1, takes) if v.get("pick") is not None else None  # fmt: skip
    return {**out, "picture": words_of(v["picture"], f"{where}.picture"), "takes": takes, "seed": seed, "pick": pick}  # fmt: skip


def read_story(text, src):
    data = ps.table(ps.load_yaml(text, "photostory.yaml"), "photostory.yaml", KEYS["top"])  # fmt: skip
    name = sm.one_of(data.get("style"), "style", tuple(STYLES))
    style = STYLES[name]
    music = data.get("music", style["music"])
    shots = ps.table(data.get("shots"), "shots")
    if not shots:
        fail('shots: at least one, like s01: {seconds: 4, picture: "an empty street"}')
    top = {
        "takes": whole(data.get("takes", 2), "takes", 1, 6),
        "seed": whole(data.get("seed", 7), "seed", 0, 2**30),
    }
    out = {
        "style": name,
        "size": ps.read_size({"size": data.get("size", "1080x1920")}),
        "fps": ps.read_fps({"fps": data.get("fps", 30)}),
        "look": words_of(data.get("look", style["look"]), "look"),
        "bw": yes_no(data.get("bw", style["bw"]), "bw"),
        "avoid": words_of(data["avoid"], "avoid") if "avoid" in data else "",
        "fade": ps.number(data.get("fade", style["fade"]), "fade", 0, 1),
        "label": words_of(data["label"], "label") if data.get("label") else "",
        "music": sm.read_music(None if music in ("none", False) else music, src),
        "shots": {str(n): read_shot(n, s, src, top) for n, s in shots.items()},
    }
    if "color" in out["look"].lower() or "colour" in out["look"].lower():
        out["bw"] = yes_no(data.get("bw", False), "bw")
    if not 10 <= out["fps"] <= 60:
        fail(f"fps: 10 to 60, not {out['fps']}")
    if not 1 / 3 <= out["size"][0] / out["size"][1] <= 3:
        fail("size: no side more than three times the other")
    if sum(s["seconds"] for s in out["shots"].values()) > 180 or len(shots) > 40:
        fail("at most 3 minutes and 40 shots: split it into two projects")
    return out


def check_files(spec, src):
    """A photo that cannot be read must not cost the drawing of the others."""
    from PIL import Image

    for n, s in spec["shots"].items():
        if "file" in s:
            try:
                with Image.open(src / s["file"]) as im:
                    im.load()
            except (OSError, ValueError, Image.DecompressionBombError) as e:
                fail(
                    f"shots.{n}.file: {s['file']} is not a picture that can be read ({e})"
                )


# ---------- the pictures ----------


def drawn_size(size):
    """The size SDXL was trained on that is nearest to the clip's shape."""
    from prod_gen import SIZES

    want = size[0] / size[1]
    return min(SIZES.values(), key=lambda s: abs(s[0] / s[1] - want))


def negative(spec):
    from prod_gen import NEGATIVE

    own = STYLES[spec["style"]]["avoid"].split(", ")
    if not spec["bw"]:
        own = [w for w in own if w != "color"]
    return ", ".join([NEGATIVE, *own, *([spec["avoid"]] if spec["avoid"] else [])])


def prompt_of(spec, english):
    return f"{spec['look']}, {english}, {STYLES[spec['style']]['light']}"


def takes_of(spec):
    """{part: (shot, take)} of every picture to draw."""
    return {f"pictures/{n}_{t}": (n, t) for n, s in spec["shots"].items() if "picture" in s
            for t in range(1, s["takes"] + 1)}  # fmt: skip


def keys_of(spec):
    """The pictures' and the music's keys; a shot's needs its chosen picture (shot_key)."""
    keys = {}
    for part, (n, t) in takes_of(spec).items():
        s = spec["shots"][n]
        keys[part] = ps.key(VERSION, prompt_of(spec, s["picture"]), negative(spec), s["seed"] + t - 1, drawn_size(spec["size"]), STEPS, CFG)  # fmt: skip
    m = spec["music"]
    if m and "make" in m:
        keys["music"] = ps.key(VERSION, m["make"], m["bpm"], m["seed"], sm.music_seconds(spec))  # fmt: skip
    return keys


def tail(spec):
    """Frames each shot goes on for while the next one fades in."""
    return round(spec["fade"] * spec["fps"])


def shot_key(spec, name, picture_hash):
    s = spec["shots"][name]
    return ps.key(VERSION, picture_hash, s["move"], s["strength"], sm.frames_of(s, spec["fps"]) + tail(spec), spec["fps"], spec["size"])  # fmt: skip


class Painter:
    """SDXL, loaded when the first picture has to be drawn. All Thai prompts that are still
    needed are put into English first: the language model and SDXL do not fit side by side."""

    def __init__(self, spec, needed):
        self.spec, self.needed = spec, needed
        self.pipe, self.english = None, {}

    def load(self, *more):
        from prod_gen import load_pipeline, translate

        words = list(
            dict.fromkeys(
                self.spec["shots"][n]["picture"] for n in [*self.needed, *more]
            )
        )
        self.english = dict(zip(words, translate(words, ENGLISH), strict=True))
        self.pipe = load_pipeline()

    def draw(self, name, take, out):
        import torch

        s = self.spec["shots"][name]
        if (
            s["picture"] not in self.english
        ):  # the first, or one an earlier version lost
            self.close()
            self.load(name)
        w, h = drawn_size(self.spec["size"])
        prompt = prompt_of(self.spec, self.english[s["picture"]])
        seed = s["seed"] + take - 1
        image = self.pipe(prompt=prompt, negative_prompt=negative(self.spec), width=w, height=h, num_inference_steps=STEPS,
                          guidance_scale=CFG, generator=torch.Generator("cpu").manual_seed(seed)).images[0]  # fmt: skip
        file = f"pictures/{name}_{take}.png"
        (out / "pictures").mkdir(exist_ok=True)
        image.save(out / file)
        return [file], {"prompt": prompt, "english": self.english[s["picture"]], "seed": seed}  # fmt: skip

    def close(self):
        if self.pipe is not None:
            import torch

            self.pipe = None
            gc.collect()
            torch.cuda.empty_cache()


def judge(job, spec, out):
    """A mark for each take that has none yet, where a shot has takes to choose from. It is kept
    in the register, so a picture is looked at once."""
    todo = [p for p, (n, _t) in takes_of(spec).items()
            if spec["shots"][n]["takes"] > 1 and "mark" not in job.parts[p]]  # fmt: skip
    if not todo:
        return
    from PIL import Image
    from prod_score import Looker, free_gpu, look

    try:
        looker = Looker()
    except (OSError, RuntimeError) as e:
        free_gpu()
        print(f"the picture judge did not start ({e}): the first take of each shot is used; set pick:", flush=True)  # fmt: skip
        return
    for p in todo:
        with Image.open(out / f"{p}.png") as im:
            quality, framing, brief, _notes, _detail = look(looker, [im.convert("RGB")], job.parts[p]["english"])  # fmt: skip
        job.parts[p]["mark"] = round((2 * quality + framing + 2 * (brief or 0)) / 5, 2)
    del looker
    free_gpu()
    job.write()


def chosen(spec, name, parts):
    """The take a shot uses: pick:, else the best mark, the first of equals."""
    s = spec["shots"][name]
    if s["pick"]:
        return s["pick"]
    return max(range(1, s["takes"] + 1), key=lambda t: (parts[f"pictures/{name}_{t}"].get("mark", 0), -t))  # fmt: skip


def asked(spec, parts):
    """What each picture was asked for in English: a wrong word there explains a wrong picture."""
    rows = [f"  {n}: {parts[f'pictures/{n}_1'].get('english', '')}" for n, s in spec["shots"].items() if "picture" in s]  # fmt: skip
    return ["", "What was drawn (write picture: in English when a word is wrong):", *rows] if rows else []  # fmt: skip


def sheet(spec, parts, src, dest):
    """preview.jpg: a row for each shot, its takes numbered, the chosen one framed."""
    import prod_layout as pl
    from PIL import Image, ImageDraw, ImageFont, ImageOps

    tall = 420
    wide = round(tall * spec["size"][0] / spec["size"][1])
    if wide > 520:
        tall, wide = round(tall * 520 / wide), 520
    font = ImageFont.truetype(str(pl.kanit("Kanit-Bold.ttf")), 26)
    rows = [(n, s["takes"] if "picture" in s else 1) for n, s in spec["shots"].items()]
    # short rows go side by side, so that a long story still fits on one picture
    most = max(k for _n, k in rows)
    across = max(1, 8 // most)
    down = -(-len(rows) // across)
    cell_w, cell_h = wide + 12, tall + 46
    im = Image.new("RGB", (across * most * cell_w, down * cell_h), "#181818")
    draw = ImageDraw.Draw(im)
    for i, (n, count) in enumerate(rows):
        x0, y = i % across * most * cell_w, i // across * cell_h
        s = spec["shots"][n]
        best = chosen(spec, n, parts) if "picture" in s else 1
        for t in range(1, count + 1):
            x = x0 + (t - 1) * cell_w
            file = src / s["file"] if "file" in s else dest.parent / f"pictures/{n}_{t}.png"  # fmt: skip
            with Image.open(file) as p:
                small = ImageOps.fit(ImageOps.exif_transpose(p).convert("RGB"), (wide, tall))  # fmt: skip
            if spec["bw"]:
                small = small.convert("L").convert("RGB")
            if t == best:
                draw.rectangle(
                    (x, y + 34, x + wide + 11, y + tall + 45), fill="#ffd030"
                )
            im.paste(small, (x + 6, y + 40))
            words = f"{n}  file" if "file" in s else f"{n}  {t}"
            draw.text((x + 6, y + 1), words, font=font, fill="#ffd030" if t == best else "#bbbbbb")  # fmt: skip
    im.save(dest, quality=90)


# ---------- the shots and the clip ----------


def make_shot(spec, name, picture, out):
    import numpy as np
    import prod_motion as pm
    from prod_layout import crop_to, focus_point

    s, (w, h), fps = spec["shots"][name], spec["size"], spec["fps"]
    (out / "shots").mkdir(exist_ok=True)
    img = pm.load(picture)
    pic, _enlarged = crop_to(img, w, h, focus_point(img))
    still = s["move"] == "still"
    depth = np.zeros((h, w), np.float32) if still else pm.prepare_depth(pm.depth_map(pic))  # fmt: skip
    count = sm.frames_of(s, fps) + tail(spec)
    frames = pm.parallax_frames(pic, depth, "push" if still else s["move"], (count + 0.5) / fps, fps,
                                0 if still else s["strength"], False)  # fmt: skip
    pm.encode_mp4(frames, out / "shots" / f"{name}.mp4", fps)
    return [f"shots/{name}.mp4"], {}


def captions(spec, wrap):
    """The words as an .ass file: they come slowly, low in the picture."""
    w, h = spec["size"]
    style = STYLES[spec["style"]]
    big = round(min(w * style["words"], h * 0.07))
    small = round(min(w, h) * 0.03)
    head = (f"[Script Info]\nPlayResX: {w}\nPlayResY: {h}\nWrapStyle: 2\n\n[V4+ Styles]\n"
            "Format: Name, Fontname, Fontsize, PrimaryColour, OutlineColour, BackColour, Bold, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV\n"
            f"Style: Big,Kanit,{big},&H00FFFFFF,&H00101010,&H80000000,1,1,{big * 0.033:.1f},{big * 0.033:.1f},2,{w // 14},{w // 14},{round(h * 0.135)}\n"
            f"Style: Label,Kanit,{small},&H50FFFFFF,&H70101010,&H80000000,1,1,{small * 0.05:.1f},0,7,{w // 24},{w // 24},{h // 24}\n\n"
            "[Events]\nFormat: Layer, Start, End, Style, Text\n")  # fmt: skip
    lines, (begin, total) = [], sm.starts(spec)
    if spec["label"]:
        lines.append(f"Dialogue: 0,{sm.stamp(0)},{sm.stamp(total)},Label,{plain(spec['label'])}")  # fmt: skip
    for n, s in spec["shots"].items():
        for c in s["say"]:
            r, g, b = c["color"]
            text = r"\N".join(x for row in plain(c["text"]).splitlines() for x in wrap(row, big, w * 0.86))  # fmt: skip
            soft = min(style["in"], round((c["to"] - c["at"]) * 400))
            lines.append(f"Dialogue: 0,{sm.stamp(begin[n] + c['at'])},{sm.stamp(begin[n] + c['to'])},Big,"
                         f"{{\\1c&H{b:02X}{g:02X}{r:02X}&\\fad({soft},120){style['grow']}}}{text}")  # fmt: skip
    return head + "\n".join(lines) + "\n"


def plain(text):
    return text.replace("\\", "/").replace("{", "(").replace("}", ")")


def picture_graph(spec):
    """The shots one after another, each fading into the next, then the look and the words."""
    fps, over = spec["fps"], tail(spec)
    begin, total = sm.starts(spec)
    names = list(spec["shots"])
    parts = []
    for i, n in enumerate(names):
        cut = "" if over else f"trim=end_frame={sm.frames_of(spec['shots'][n], fps)},"
        parts.append(f"[{i}:v]{cut}settb=AVTB,setpts=PTS-STARTPTS,fps={fps},format=yuv420p[s{i}]")  # fmt: skip
    last = "s0"
    if over:
        for i, n in enumerate(names[1:], 1):
            parts.append(f"[{last}][s{i}]xfade=fade:duration={over / fps:.4f}:offset={begin[n]:.4f}[x{i}]")  # fmt: skip
            last = f"x{i}"
    elif len(names) > 1:
        parts.append("".join(f"[s{i}]" for i in range(len(names))) + f"concat=n={len(names)}:v=1:a=0[all]")  # fmt: skip
        last = "all"
    grade = STYLES[spec["style"]]["grade"] + (",hue=s=0" if spec["bw"] else "")
    parts.append(f"[{last}]setsar=1,{grade},ass=c.ass:fontsdir=fonts,fade=in:d=0.4,"
                 f"fade=out:st={max(0, total - 0.5):.3f}:d=0.5,format=yuv420p[v]")  # fmt: skip
    return ";".join(parts)


def finish(spec, src, out, project, lufs):
    import prod_layout as pl

    m = spec["music"]
    music = ((out / "music.wav").resolve() if "make" in m else m["file"]) if m else None
    sounds, sound = sm.sound_graph(spec, music, lufs)
    # sound_graph counts its inputs from 1, after one video: here there is a video for each shot
    extra = len(spec["shots"]) - 1
    sound = re.sub(r"\[(\d+):a\]", lambda x: f"[{int(x[1]) + extra}:a]", sound)
    dest = out / f"{project}_photostory.mp4"
    with tempfile.TemporaryDirectory(dir=out) as tmp:
        os.symlink((out / "captions.ass").resolve(), pathlib.Path(tmp, "c.ass"))
        os.symlink(pl.kanit("Kanit-Bold.ttf").parent.resolve(), pathlib.Path(tmp, "fonts"))  # fmt: skip
        args = ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y"]
        for n in spec["shots"]:
            args += ["-i", str((out / "shots" / f"{n}.mp4").resolve())]
        for f in sounds:
            args += ["-i", str((src / f).resolve())]
        args += ["-filter_complex", picture_graph(spec) + (f";{sound}" if sound else ""), "-map", "[v]"]  # fmt: skip
        if sound:
            args += ["-map", "[a]", "-c:a", "aac", "-b:a", "192k"]
        args += ["-t", f"{sm.starts(spec)[1]:.3f}", "-r", str(spec["fps"]), "-c:v", "libx264", "-crf", "22", "-maxrate", "14M",
                 "-bufsize", "28M", "-movflags", "+faststart", str(dest.resolve())]  # fmt: skip
        subprocess.run(args, check=True, cwd=tmp)
    sm.pick_frames(dest, out / "check.jpg", spec)


def photostory(src, out):
    from prod_ai import env_lufs

    src, out = pathlib.Path(src).resolve(), pathlib.Path(out).resolve()
    given = [src / n for n in NAMES if (src / n).is_file()] if src.is_dir() else []
    if len(given) != 1:
        fail("push one photostory.yaml: the shots of the story (prod howto photostory)")
    text = given[0].read_text(encoding="utf-8-sig")
    spec = read_story(text, src)
    lufs, look_only = env_lufs(), os.environ.get("PREVIEW", "0") == "1"
    os.environ["FOCUS"] = "auto"
    os.environ["TRANSLATE"] = "1"  # the keys do not know of prompts left in Thai
    check_files(spec, src)
    project = src.name
    out.mkdir(parents=True, exist_ok=True)
    (out / "photostory.yaml").write_text(text, encoding="utf-8")
    t0 = time.time()
    # the words first: a mistake in them must not cost the drawing of pictures
    (out / "captions.ass").write_text(captions(spec, sm.thai_wrap), encoding="utf-8")
    takes = takes_of(spec)
    job = ps.Register(out, "photostory", project, spec, keys_of(spec), lambda _s: ())
    for part, (n, _t) in takes.items():
        job.used[part] = [n]
    known = {v.get("key") for _d, parts in job.versions for v in parts.values() if isinstance(v, dict)}  # fmt: skip
    painter = Painter(spec, [n for n in spec["shots"] if any(job.keys[p] not in known for p, (m, _t) in takes.items() if m == n)])  # fmt: skip
    for part, (n, t) in takes.items():
        job.part(part, lambda n=n, t=t: painter.draw(n, t, out))
    painter.close()
    judge(job, spec, out)
    sheet(spec, job.parts, src, out / "preview.jpg")
    if look_only:
        job.finish("the pictures only", t0, ["Look at preview.jpg; set pick: or change picture:, push and run it without PREVIEW=1.", *asked(spec, job.parts)])  # fmt: skip
        print("look at preview.jpg, then run it again without PREVIEW=1")
        return
    if "music" in job.keys:
        job.part("music", lambda: sm.make_music(spec, src, out))
    drawn = []
    for n, s in spec["shots"].items():
        if "file" in s:
            picture = src / s["file"]
        else:
            picture = out / f"pictures/{n}_{chosen(spec, n, job.parts)}.png"
            drawn.append(f"{n}: {picture.name}")
        job.keys[f"shots/{n}"] = shot_key(spec, n, ps.file_hash(picture))
        job.part(f"shots/{n}", lambda n=n, p=picture: make_shot(spec, n, p, out))
    finish(spec, src, out, project, lufs)
    how = ["To change it: edit photostory.yaml, push it and run prod ai photostory again; only what",
           "changed is made. preview.jpg shows every take: pick: 2 in a shot uses the second one."]  # fmt: skip
    if drawn:
        how += ["", f"Drawn by AI, not real photographs: {', '.join(drawn)}.",
                "Say so where the clip is posted (label: puts it in the picture)."]  # fmt: skip
    how += asked(spec, job.parts)
    job.finish(f"{spec['style']}, {len(spec['shots'])} shots, {sm.starts(spec)[1]:.1f} s", t0, how)  # fmt: skip


if __name__ == "__main__":
    if len(sys.argv) != 3 or re.match("-", sys.argv[1]):
        sys.exit(__doc__)
    photostory(sys.argv[1], sys.argv[2])
