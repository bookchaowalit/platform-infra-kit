"""prod ai autoedit: a talking video, ready to post, in one job.

  prod-ai autoedit <file|folder> <out>

Runs, for each pushed video, in this order (each step takes the one before's video):

  studio    speech made to sound studio-recorded (prod ai studio)
  jumpcut   pauses and filler words cut out (prod ai jumpcut)
  reframe   tall 9:16 with the faces kept in the picture (prod ai reframe)
  captions  animated captions burned in (prod ai captions)
  posttext  post text for each platform (prod ai posttext)
  music     background music, lower while someone speaks (prod ai music)
  qc        checked against each platform's limits (prod qc)

Output: <name>_9x16.mp4 (the shape it ends in: _4x5, _1x1, or _16x9 without
reframe), <name>_9x16.srt, the post text (<name>_instagram.txt, _tiktok.txt,
_facebook.txt, _youtube.txt, _hooks.txt), <name>_cuts.txt (what was cut),
<name>_music.txt (track credits), <name>_ab.mp3 (studio before/after), qc.txt
and steps.txt (time per step). prod post <project>/autoedit --posttext
<project>/autoedit posts it.

Settings (prod ai autoedit <project> KEY=VALUE): every setting of the tools
above, e.g. ASPECT=4:5, STYLE=pop, GAP=0.6, MOOD='calm piano', BRIEF='..'.
<STEP>_<KEY>=value gives a setting to one step only (CAPTIONS_MODEL=large-v3,
JUMPCUT_MODEL=large-v3-turbo).
  STEPS=studio,jumpcut,...   which steps to run (default all; the order stays)
  SKIP=music,studio          steps to leave out
Music runs only with a track: TRACK=<name>, MOOD='..' (library tracks), or
an audio file pushed with the video; with neither it is skipped.
Files pushed with the video: <name>.txt (the script: fixes the spelling of the
post text), an audio file (the music).
"""

import os
import pathlib
import shutil
import subprocess
import sys
import tempfile
import time

from prod_ai import AUDIO, VIDEO, inputs

ORDER = ["studio", "jumpcut", "reframe", "captions", "posttext", "music", "qc"]
SHAPES = {"9:16": "9x16", "4:5": "4x5", "1:1": "1x1"}
# the video each step writes for <name>.<ext>
MADE = {
    "studio": "{s}_studio",
    "jumpcut": "{s}_cut",
    "reframe": "{s}_{shape}",
    "captions": "{s}_captions",
    "music": "{s}_music",
}
# side files kept from each step: (name made, name in the result)
KEEP = {
    "studio": [("{s}_ab.mp3", "{s}_ab.mp3")],
    "jumpcut": [("{s}_cuts.txt", "{s}_cuts.txt")],
    "captions": [("{s}.srt", "{f}.srt"), ("{s}.vtt", "{f}.vtt")],
    "posttext": [
        (f"{{s}}_{p}.txt", f"{{s}}_{p}.txt")
        for p in ("instagram", "tiktok", "facebook", "youtube", "hooks")
    ],
    "music": [("{s}_music.txt", "{s}_music.txt")],
}


def steps():
    want = [
        s.strip()
        for s in os.environ.get("STEPS", ",".join(ORDER)).split(",")
        if s.strip()
    ]
    skip = {s.strip() for s in os.environ.get("SKIP", "").split(",") if s.strip()}
    bad = [s for s in [*want, *skip] if s not in ORDER]
    if bad:
        sys.exit(
            f"STEPS/SKIP: unknown step {', '.join(bad)} (steps: {', '.join(ORDER)})"
        )
    return [s for s in ORDER if s in want and s not in skip]


def step_env(step):
    """The job's settings, with <STEP>_<KEY> given to that step as <KEY>."""
    env = dict(os.environ)
    prefixes = tuple(f"{s.upper()}_" for s in ORDER)
    for key, value in os.environ.items():
        if key.startswith(prefixes):
            del env[key]
            if key.startswith(f"{step.upper()}_"):
                env[key[len(step) + 1 :]] = value
    env.pop("STEPS", None)
    env.pop("SKIP", None)
    return env


def link(target, dest):
    dest = pathlib.Path(dest)
    dest.unlink(missing_ok=True)
    dest.symlink_to(pathlib.Path(target).resolve())


def music_track(extras):
    if os.environ.get("TRACK") or os.environ.get("MUSIC_TRACK"):
        return True
    if any(f.suffix.lower() in AUDIO for f in extras):
        return True
    return bool(os.environ.get("MOOD") or os.environ.get("MUSIC_MOOD"))


def run(step, src, out, log, env=None):
    """One tool of prod-ai in its own process (each frees its GPU memory)."""
    cmd = [
        sys.executable,
        str(pathlib.Path(__file__).with_name("prod_ai.py")),
        step,
        str(src),
        str(out),
    ]
    if step == "qc":
        cmd = [
            sys.executable,
            str(pathlib.Path(__file__).with_name("prod_ai.py")),
            "qc",
            str(src),
        ]
    t0 = time.time()
    print(f"\n== {step}", flush=True)
    r = subprocess.run(
        cmd,
        env=env or step_env(step),
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        check=False,
    )
    text = "\n".join(
        line for line in r.stdout.splitlines() if "device_discovery.cc" not in line
    )
    print(text, flush=True)
    log.append((step, time.time() - t0, r.returncode))
    return r.returncode, text


def autoedit(src, out):
    src, out = pathlib.Path(src), pathlib.Path(out)
    videos = inputs(src, VIDEO)
    extras = []
    if src.is_dir():
        extras = [
            p
            for p in sorted(src.iterdir())
            if p.is_file()
            and not p.name.startswith((".", "_"))
            and p.suffix.lower() not in VIDEO | {".srt", ".vtt"}
        ]
    plan = steps()
    if "music" in plan and not music_track(extras):
        print("music: skipped (no TRACK=, MOOD= or audio file pushed with the video)")
        plan.remove("music")
    shape = SHAPES.get(step_env("reframe").get("ASPECT", "9:16"))
    if "reframe" in plan and not shape:
        sys.exit("ASPECT must be 9:16, 4:5 or 1:1")
    print(
        f"steps: {', '.join(plan)}; videos: {', '.join(v.name for v in videos)}",
        flush=True,
    )

    log = []
    work = pathlib.Path(tempfile.mkdtemp(prefix="autoedit-", dir=out))
    try:
        current = {v.stem: v for v in videos}
        kept = []  # (file made, name in the result)
        for i, step in enumerate(s for s in plan if s != "qc"):
            step_in = work / f"{i:02d}-{step}-in"
            step_out = work / f"{i:02d}-{step}"
            step_in.mkdir()
            step_out.mkdir()
            for stem, f in current.items():
                link(f, step_in / f"{stem}{f.suffix.lower()}")
            if step != "studio":  # studio would clean the music track too
                for e in extras:
                    link(e, step_in / e.name)
            env = step_env(step)
            tracks = [e.name for e in extras if e.suffix.lower() in AUDIO]
            if (
                step == "music"
                and not env.get("TRACK")
                and not env.get("MOOD")
                and tracks
            ):
                env["TRACK"] = tracks[0]  # the audio file pushed with the video
            code, _ = run(step, step_in, step_out, log, env)
            if code:
                sys.exit(
                    f"autoedit: step {step} failed (exit {code}); the log above says why"
                )
            for stem in list(current):
                if step in MADE:
                    name = MADE[step].format(s=stem, shape=shape)
                    made = [
                        p
                        for p in step_out.iterdir()
                        if p.stem == name and p.suffix.lower() in VIDEO
                    ]
                    if made:
                        current[stem] = made[0]
                    else:
                        print(
                            f"{step}: nothing made for {stem}, the video goes on as it was"
                        )
                for made_name, result_name in KEEP.get(step, []):
                    kept.append(
                        (step_out / made_name.format(s=stem), result_name, stem)
                    )

        finals = []
        for stem, f in current.items():
            final_shape = shape if "reframe" in plan else shape_of(f)
            final = out / (
                f"{stem}_{final_shape}{f.suffix.lower()}"
                if final_shape
                else f"{stem}_edit{f.suffix.lower()}"
            )
            shutil.copy2(f, final)
            finals.append(final)
            for made, result_name, s in kept:
                if s == stem and made.is_file():
                    shutil.copy2(made, out / result_name.format(s=stem, f=final.stem))
        if "qc" in plan:
            report = []
            for final in finals:
                _, text = run("qc", final, None, log)
                report.append(text)
            (out / "qc.txt").write_text("\n".join(report) + "\n")
    finally:
        shutil.rmtree(work, ignore_errors=True)

    lines = [
        f"{s:<9} {t:6.0f} s" + ("" if c == 0 else f"  (exit {c})") for s, t, c in log
    ]
    lines.append(f"{'total':<9} {sum(t for _, t, _ in log):6.0f} s")
    (out / "steps.txt").write_text("\n".join(lines) + "\n")
    print("\n" + "\n".join(lines))
    for final in finals:
        print(f"made {final.name}")


def shape_of(f):
    """9x16 / 4x5 / 1x1 / 16x9 when the video has that shape, else ''."""
    r = subprocess.run(
        ["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height",
         "-of", "csv=p=0", str(f)],
        capture_output=True, text=True, check=False,
    )  # fmt: skip
    try:
        w, h = (int(x) for x in r.stdout.strip().split(",")[:2])
    except ValueError:
        return ""
    for name, ratio in (
        ("9x16", 9 / 16),
        ("4x5", 4 / 5),
        ("1x1", 1.0),
        ("16x9", 16 / 9),
    ):
        if abs(w / h - ratio) < 0.01 * ratio:
            return name
    return ""
