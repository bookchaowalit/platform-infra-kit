"""prod factory: a finished piece of work from the pushed files, by chaining prod tools.

  prod factory list                                  what each factory makes, step by step
  prod factory <name> <project> [job-name] [KEY=VALUE...]

A factory is a fixed recipe of prod tools (prod tools lists them all). Each
main step takes the files the step before made: a step that makes several
(clips: one long video into three short ones) sends all of them on. A side
step (article, post text, thumbnails) runs on the files of that moment and its
results are kept, but the files going on stay as they were. Every factory ends
with prod qc on what it made, so a file that a platform would refuse is named.

Settings: every setting of the tools in the recipe (KEY=VALUE), and
<STEP>_<KEY>=value for one step only (CLIPS_CLIPS=5, CAPTIONS_STYLE=pop). A
factory's own defaults (clips without burned subtitles, so captions can draw
them) are used unless you give that step's setting yourself.
  SKIP=step,step   steps to leave out (a main step left out sends its input on)
Files pushed with the videos (a script <name>.txt, a music track) reach every
step, as with prod ai autoedit.

Output: the finished files, what the side steps made, qc.txt (the platform
check of every finished file), steps.txt (time per step) and factory.txt (the
recipe, the settings each step got, and which file came from which).
"""

import json
import os
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile
import time

# the same as prod_ai's (it is imported only to run, so `prod factory list` needs no AI libraries)
VIDEO = {".mp4", ".mov", ".mkv", ".webm", ".m4v"}
AUDIO = {".mp3", ".wav", ".m4a", ".flac", ".aac", ".ogg"}
IMAGE = {".png", ".jpg", ".jpeg", ".webp", ".tif", ".tiff", ".bmp"}
MEDIA = VIDEO | AUDIO | IMAGE


def step(
    tool,
    makes=None,
    side=False,
    on="current",
    keep=(),
    env=None,
    optional=False,
    note="",
):
    """One step of a recipe. makes: the file names it makes for an input <s>
    (a glob; several matches = several files go on). side: its results are
    kept, not sent on. on: current (the files of that moment) or input (the
    pushed files). keep: globs of files to keep in the result. env: the
    factory's defaults for this step. optional: when it makes nothing, the
    input goes on (otherwise the factory stops)."""
    return {"tool": tool, "makes": makes, "side": side, "on": on, "keep": list(keep),
            "env": dict(env or {}), "optional": optional, "note": note}  # fmt: skip


POSTTEXT = (
    "{s}_tiktok.txt",
    "{s}_instagram.txt",
    "{s}_facebook.txt",
    "{s}_youtube.txt",
    "{s}_hooks.txt",
)

FACTORIES = {
    "short": {
        "does": "a long talking video into short 9:16 clips ready to post: studio sound, the best "
        "moments, pauses cut, animated captions, post text for each platform",
        "takes": "a talking video (and its script <name>.txt to fix the spelling)",
        "steps": [
            step("studio", makes="{s}_studio.*", optional=True, note="speech made studio-clean"),
            step("clips", makes="{s}_clip[0-9][0-9].mp4", env={"SUBS": "0"},
                 note="the best moments as 9:16 clips (subtitles left to captions)"),
            step("jumpcut", makes="{s}_cut.*", optional=True, note="pauses and filler words cut"),
            step("captions", makes="{s}_captions.*", note="animated captions burned in"),
            step("posttext", side=True, keep=POSTTEXT, note="post text for each platform"),
        ],
    },
    "repurpose": {
        "does": "one long video into a week of content: the short factory's clips, plus a blog "
        "article, a newsletter and YouTube thumbnails from the whole video",
        "takes": "a long video with speech (a talk, a podcast, a lesson)",
        "steps": [
            step("article", side=True, on="input",
                 keep=("{s}_article.md", "{s}_article.html", "{s}_newsletter.txt", "{s}_meta.txt", "{s}_*.jpg"),
                 note="a blog article and a newsletter from the whole video"),
            step("thumb", side=True, on="input", keep=("{s}_thumb[0-9].jpg", "{s}_thumbs.txt"),
                 note="YouTube thumbnails from the best frames"),
            step("studio", makes="{s}_studio.*", optional=True, note="speech made studio-clean"),
            step("clips", makes="{s}_clip[0-9][0-9].mp4", env={"SUBS": "0"},
                 note="the best moments as 9:16 clips"),
            step("jumpcut", makes="{s}_cut.*", optional=True, note="pauses and filler words cut"),
            step("captions", makes="{s}_captions.*", note="animated captions burned in"),
            step("posttext", side=True, keep=POSTTEXT, note="post text for each clip"),
        ],
    },
    "podcast": {
        "does": "a podcast episode cleaned and written up: studio sound at podcast loudness, "
        "subtitles, a show-notes article and a newsletter",
        "takes": "a recording (audio or video) of people talking",
        "steps": [
            step("studio", makes="{s}_studio.*", env={"LUFS": "-16"}, note="studio-clean speech at -16 LUFS"),
            step("subs", side=True, keep=("{s}.srt", "{s}.vtt"), note="subtitles"),
            step("article", side=True,
                 keep=("{s}_article.md", "{s}_article.html", "{s}_newsletter.txt", "{s}_meta.txt"),
                 note="show notes as an article and a newsletter"),
        ],
    },
}  # fmt: skip


def fail(msg):
    sys.exit(f"factory: {msg}")


def recipe():
    name = os.environ.get("FACTORY", "").strip().lower()
    if name not in FACTORIES:
        fail(
            f"FACTORY must be one of {', '.join(FACTORIES)} (prod factory list): {name or '(none)'}"
        )
    f = FACTORIES[name]
    skip = {s.strip() for s in os.environ.get("SKIP", "").split(",") if s.strip()}
    tools = [s["tool"] for s in f["steps"]]
    bad = sorted(skip - set(tools))
    if bad:
        fail(
            f"SKIP: {', '.join(bad)} is not a step of {name} (steps: {', '.join(tools)})"
        )
    return name, [s for s in f["steps"] if s["tool"] not in skip]


def step_env(s, steps):
    """The job's settings for one step: the factory's defaults for it, the job's
    KEY=VALUE, then <STEP>_<KEY>=value for this step only."""
    env = dict(os.environ)
    prefixes = tuple(f"{t['tool'].upper()}_" for t in steps)
    for key, value in os.environ.items():
        if key.startswith(prefixes):
            del env[key]
    for key, value in s["env"].items():  # the factory's default, unless the job set it
        if key not in os.environ:
            env[key] = value
    own = f"{s['tool'].upper()}_"
    for key, value in os.environ.items():
        if key.startswith(own):
            env[key[len(own) :]] = value
    for key in ("FACTORY", "SKIP"):
        env.pop(key, None)
    return env


def link(target, dest):
    dest = pathlib.Path(dest)
    dest.unlink(missing_ok=True)
    dest.symlink_to(pathlib.Path(target).resolve())


def run(tool, src, out, env):
    """One prod-ai tool in its own process (each frees its GPU memory)."""
    cmd = [
        sys.executable,
        str(pathlib.Path(__file__).with_name("prod_ai.py")),
        tool,
        str(src),
    ]
    if out is not None:
        cmd.append(str(out))
    print(f"\n== {tool}", flush=True)
    r = subprocess.run(
        cmd,
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        check=False,
    )
    text = "\n".join(x for x in r.stdout.splitlines() if "device_discovery.cc" not in x)
    print(text, flush=True)
    return r.returncode, text


def made_for(stem, pattern, folder):
    """The media files a step made for the input `stem`, by its pattern."""
    glob = pattern.format(s=stem)
    return sorted(
        p for p in folder.glob(glob) if p.is_file() and p.suffix.lower() in MEDIA
    )


def factory(src, out):
    from prod_ai import inputs  # noqa: PLC0415 - the AI venv's module, only to run

    src, out = pathlib.Path(src), pathlib.Path(out)
    name, steps = recipe()
    pushed = inputs(src, VIDEO | AUDIO)
    extras = []
    if src.is_dir():
        extras = [p for p in sorted(src.iterdir()) if p.is_file() and not p.name.startswith((".", "_"))
                  and p.suffix.lower() not in VIDEO | AUDIO | {".srt", ".vtt"}]  # fmt: skip
    print(f"factory {name}: {' -> '.join(s['tool'] for s in steps)}; "
          f"files: {', '.join(p.name for p in pushed)}", flush=True)  # fmt: skip
    current = {p.stem: p for p in pushed}
    origin = {
        p.stem: p.name for p in pushed
    }  # which pushed file each current one came from
    kept, log, record = [], [], []
    work = pathlib.Path(tempfile.mkdtemp(prefix="factory-", dir=out))
    try:
        for i, s in enumerate(steps):
            tool = s["tool"]
            items = {p.stem: p for p in pushed} if s["on"] == "input" else dict(current)
            step_in, step_out = work / f"{i:02d}-{tool}-in", work / f"{i:02d}-{tool}"
            step_in.mkdir()
            step_out.mkdir()
            for stem, f in items.items():
                link(f, step_in / f"{stem}{f.suffix.lower()}")
            if tool != "studio":  # studio would clean a music track too
                for e in extras:
                    link(e, step_in / e.name)
            env = step_env(s, steps)
            t0 = time.time()
            code, _ = run(tool, step_in, step_out, env)
            log.append((tool, time.time() - t0, code))
            own = f"{tool.upper()}_"
            mine = set(s["env"]) | {
                k[len(own) :] for k in os.environ if k.startswith(own)
            }
            record.append(
                {
                    "step": tool,
                    "side": s["side"],
                    "settings": {k: env[k] for k in sorted(mine)},
                }
            )
            if code:
                fail(f"step {tool} failed (exit {code}); the log above says why")
            for stem in items:
                for pattern in s["keep"]:
                    for p in sorted(step_out.glob(pattern.format(s=stem))):
                        if p.is_file():
                            kept.append(p)
            if s["side"]:
                continue
            nxt = {}
            for stem, f in current.items():
                made = made_for(stem, s["makes"], step_out)
                if not made:
                    if not s["optional"]:
                        fail(
                            f"step {tool} made nothing for {f.name} (looked for {s['makes'].format(s=stem)})"
                        )
                    print(
                        f"{tool}: nothing made for {f.name}, it goes on as it was",
                        flush=True,
                    )
                    nxt[stem] = f
                    continue
                for p in made:
                    nxt[p.stem] = p
                    origin[p.stem] = origin.get(stem, f.name)
            current = nxt
        names = final_names(current, origin, name)
        finals = []
        for stem, f in current.items():
            final = out / names[stem]
            shutil.copy2(f, final)
            finals.append(final)
        for p in kept:
            dest = out / renamed(p.name, names)
            if not dest.exists():
                shutil.copy2(p, dest)
        report = []
        for final in finals:
            code, text = run("qc", final, None, dict(os.environ))
            report.append(text)
        (out / "qc.txt").write_text("\n".join(report) + "\n", encoding="utf-8")
    finally:
        shutil.rmtree(work, ignore_errors=True)
    lines = [
        f"{t:<9} {d:6.0f} s" + ("" if c == 0 else f"  (exit {c})") for t, d, c in log
    ]
    lines.append(f"{'total':<9} {sum(d for _, d, _ in log):6.0f} s")
    (out / "steps.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
    (out / "factory.txt").write_text(json.dumps(
        {"factory": name, "steps": record,
         "made": {names[stem]: origin.get(stem) for stem in current}},
        ensure_ascii=False, indent=1) + "\n", encoding="utf-8")  # fmt: skip
    print("\n" + "\n".join(lines))
    for final in finals:
        print(f"made {final.name}")


SHAPES = (("9x16", 9 / 16), ("4x5", 4 / 5), ("1x1", 1.0), ("16x9", 16 / 9))


def shape_of(f):
    """9x16 / 4x5 / 1x1 / 16x9 when a video has that shape, else ''."""
    r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                        "stream=width,height", "-of", "csv=p=0", str(f)],
                       capture_output=True, text=True, check=False)  # fmt: skip
    try:
        w, h = (int(x) for x in r.stdout.strip().split(",")[:2])
    except ValueError:
        return ""
    return next((n for n, ratio in SHAPES if abs(w / h - ratio) < 0.01 * ratio), "")


def final_names(current, origin, factory_name):
    """Short names for the finished files: <source>_<shape>.<ext>, numbered
    (<source>_01_9x16.mp4) when one source gave several; the shape ending is
    what prod post looks for. A file with no such shape (sound) is
    <source>_<factory>.<ext>."""
    by_source = {}
    for stem in current:
        by_source.setdefault(pathlib.Path(origin.get(stem, stem)).stem, []).append(stem)
    names = {}
    for source, stems in by_source.items():
        for i, stem in enumerate(sorted(stems), 1):
            f = current[stem]
            base = f"{source}_{i:02d}" if len(stems) > 1 else source
            shape = shape_of(f) if f.suffix.lower() in VIDEO else ""
            names[stem] = f"{base}_{shape or factory_name}{f.suffix.lower()}"
    return names


def renamed(filename, names):
    """A side file made for a finished one gets its short name too
    (<long stem>_tiktok.txt -> <short stem>_tiktok.txt)."""
    for stem, new in sorted(names.items(), key=lambda kv: -len(kv[0])):
        short = pathlib.Path(new).stem
        short = re.sub(
            r"_(9x16|4x5|1x1|16x9)$", "", short
        )  # prod post pairs <name>_9x16 with <name>_*.txt
        for sep in ("_", "."):
            if filename.startswith(stem + sep):
                return short + filename[len(stem) :]
    return filename


def describe(as_json=False):
    rows = []
    for name, f in FACTORIES.items():
        rows.append({"name": name, "does": f["does"], "takes": f["takes"], "cmd": f"prod factory {name} <project>",
                     "steps": [{"tool": s["tool"], "side": s["side"], "on": s["on"], "note": s["note"],
                                "defaults": s["env"]} for s in f["steps"]]})  # fmt: skip
    if as_json:
        print(json.dumps(rows, ensure_ascii=False, indent=1))
        return
    for r in rows:
        print(f"\n{r['name']}: {r['does']}")
        print(f"  takes: {r['takes']}")
        for s in r["steps"]:
            mark = "  (side)" if s["side"] else ""
            print(f"  - {s['tool']:<9} {s['note']}{mark}")
        print(f"  run: {r['cmd']} [KEY=VALUE...]")


if __name__ == "__main__":
    describe("--json" in sys.argv[1:])
