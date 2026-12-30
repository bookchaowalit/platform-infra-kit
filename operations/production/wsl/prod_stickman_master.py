"""MASTER=1 of prod ai stickman: what a TV station, a festival, a dubbing studio or the press asks for, made
from the finished shots (a part of prod_stickman.py; prod_stickman_test.py checks it).

master/<name>_master.mov     ProRes 422 HQ, 10 bit, Rec.709, sound uncompressed (24 bit, 48 kHz)
master/<name>_textless.mov   the same without captions; a sign, a name tag or a chart is in the picture
master/sound/                voice.wav, music.wav and effects.wav: together they are the mix; mix_5.1.wav: the voice
                             in the middle, music in front and behind, effects in front and in the bass (-23 LUFS)
master/<name>.srt            the captions as a text file
press/                       a picture of each shot without captions, press.txt
<name>_press.zip             press/ in one file"""

import re
import subprocess
import tempfile
import zipfile

PRORES = ["-c:v", "prores_ks", "-profile:v", "3", "-vendor", "apl0"]
SOUND = ["-c:a", "pcm_s24le", "-ar", "48000"]
# L R C LFE Ls Rs of the stems [voice][music][effects], each in stereo
AROUND = ("[v]pan=mono|c0=0.5*c0+0.5*c1[c];"
          "[m]asplit[m1][m2];[m2]volume=-9dB,adelay=12:all=1[back];"
          "[e]asplit[e1][e2];[e2]pan=mono|c0=0.5*c0+0.5*c1,lowpass=f=110,volume=-4dB[low];"
          "[m1][e1]amix=2:normalize=0[front];"
          "[front][c][low][back]amerge=4,pan=5.1(side)|FL=c0|FR=c1|FC=c2|LFE=c3|SL=c4|SR=c5,"
          "{level}aresample=48000[a]")  # fmt: skip


def run(*args, cwd=None):
    subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", *map(str, args)], check=True, cwd=cwd)  # fmt: skip


# a sound apart may be louder than full before it is mixed: in whole numbers its tops would be cut off
STEM = ("-c:a", "pcm_f32le", "-ar", "48000")


# a .jpg is read as Rec.601 in full range, whatever is written in it
JPEG = "scale=out_color_matrix=bt601:out_range=full,format=yuvj420p,setparams=colorspace=smpte170m"


def srt_time(t):
    ms = round(t * 1000)
    return f"{ms // 3600000:02d}:{ms // 60000 % 60:02d}:{ms // 1000 % 60:02d},{ms % 1000:03d}"


def srt(spec, begin, plain):
    out = []
    for n, s in spec["shots"].items():
        for c in s["say"]:
            rows = (
                " ".join(x.split())
                for x in plain(c["text"]).replace("|", "\n").split("\n")
            )
            text = "\n".join(x for x in rows if x)
            out.append(f"{len(out) + 1}\n{srt_time(begin[n] + c['at'])} --> {srt_time(begin[n] + c['to'])}\n{text}\n")  # fmt: skip
    return "\n".join(out)


def stems(sound, src, folder, total):
    """voice.wav, music.wav and effects.wav; what the clip has none of is silent. sound: what
    prod_stickman.sound_graph(.., stems=True) gives."""
    inputs, graph, ends = sound
    args, maps, long = [], [], []
    for f in inputs:
        args += ["-i", (src / f).resolve()]
    for name in ("voice", "music", "effects"):
        file = folder / f"{name}.wav"
        if name in ends:
            long.append(f"[{ends[name]}]apad[{name}_all]")
            maps += ["-map", f"[{name}_all]", *STEM, "-t", f"{total:.3f}", file]
        else:
            run("-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo", "-t", f"{total:.3f}", *STEM, file)  # fmt: skip
    if maps:
        run(*args, "-filter_complex", ";".join([graph, *long]), *maps)


def loudest(file):
    """dB of the loudest moment."""
    said = subprocess.run(["ffmpeg", "-nostdin", "-hide_banner", "-i", str(file), "-af", "volumedetect", "-f", "null", "-"],
                          capture_output=True, text=True, check=True).stderr  # fmt: skip
    found = re.search(r"max_volume: (-?[\d.]+) dB", said)
    return float(found[1]) if found else -99.0


def surround(folder, total):
    args = [x for n in ("voice", "music", "effects") for x in ("-i", folder / f"{n}.wav")]  # fmt: skip
    # silence has no loudness: made louder it is no silence but noise
    level = "loudnorm=I=-23:TP=-2:LRA=15," if any(loudest(f) > -70 for f in args[1::2]) else ""  # fmt: skip
    graph = "[0:a]anull[v];[1:a]anull[m];[2:a]anull[e];" + AROUND.format(level=level)
    run(*args, "-filter_complex", graph, "-map", "[a]", *SOUND, "-t", f"{total:.3f}", folder / "mix_5.1.wav")  # fmt: skip


def tag_of(person):
    tag = person.get("tag") if isinstance(person, dict) else None
    tag = tag.get("text") if isinstance(tag, dict) else tag
    return tag if isinstance(tag, str) and tag != "none" else None


def press_text(spec, data, total, name):
    w, h = spec["size"]
    ep = data.get("episode") if isinstance(data.get("episode"), dict) else {}
    intro = spec.get("intro") or {}
    long = round(total)
    title = ep.get("title") or intro.get("title") or name
    cast = [t for k in ("character", "friend", "third") if (t := tag_of(data.get(k)))]  # fmt: skip
    rows = [
        ("ชื่อเรื่อง", title),
        ("ตอนที่", ep.get("number")),
        ("ซีรีส์", data.get("series")),
        ("เรื่องย่อ", ep.get("happened")),
        ("ตัวละคร", ", ".join(cast)),
        ("ความยาว", f"{long // 60}:{long % 60:02d} นาที"),
        ("ภาพ", f"{w}x{h} {spec['fps']} ภาพต่อวินาที"),
        ("ภาษาเสียง", spec["language"]),
        ("เทคนิค", "แอนิเมชันคอมพิวเตอร์ (Blender)"),
    ]
    ask = ("ผู้สร้าง", "ปีที่สร้าง", "ลิงก์ดูตัวอย่าง", "ติดต่อ")
    return "".join(f"{k}: {v}\n" for k, v in rows if v) + "\nเติมเองก่อนส่ง\n" + "".join(f"{k}:\n" for k in ask)  # fmt: skip


def make(spec, data, src, out, name, lufs, speech, tools):
    """speech: the language of the voices. tools: finish, sound_graph, make_effects, starts, frames_of and plain of prod_stickman.py."""
    begin, total = tools["starts"](spec)
    master, press = out / "master", out / "press"
    (master / "sound").mkdir(parents=True, exist_ok=True)
    press.mkdir(exist_ok=True)
    tools["finish"](spec, src, out, master / f"{name}_master.mov", lufs, kind="master")
    tools["finish"](
        spec, src, out, master / f"{name}_textless.mov", lufs, kind="textless"
    )
    print("the ProRes files are made", flush=True)
    stems(tools["sound"](spec, src, out), src, master / "sound", total)
    surround(master / "sound", total)
    print("the parts of the sound and 5.1 are made", flush=True)
    (master / f"{name}.srt").write_text(srt(spec, begin, tools["plain"]), "utf-8")
    for n, s in spec["shots"].items():
        at = (
            begin[n] + (tools["frames_of"](s, spec["fps"]) - 1) * 0.8 / spec["fps"]
        )  # what goes over into it is done
        run("-ss", f"{at:.3f}", "-i", master / f"{name}_textless.mov", "-frames:v", 1, "-vf", JPEG, "-q:v", 2, press / f"{n}.jpg")  # fmt: skip
    (press / "press.txt").write_text(
        press_text({**spec, "language": speech}, data, total, name), "utf-8"
    )
    pack = out / f"{name}_press.zip"
    with tempfile.TemporaryDirectory(dir=out) as tmp:
        new = out / tmp / "press.zip"
        with zipfile.ZipFile(new, "w", zipfile.ZIP_STORED) as z:
            for n in [*spec["shots"], None]:
                f = press / (f"{n}.jpg" if n else "press.txt")
                z.write(f, f"press/{f.name}")
        new.replace(pack)
    print(f"master/, press/ and {pack.name} are ready", flush=True)
