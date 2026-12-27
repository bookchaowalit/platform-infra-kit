"""Golden test for prod_factory.factory(): python3 prod_factory_golden_test.py

Runs factory() on made-up recipes and made-up files with every outside thing
replaced by a recorder: no prod_ai process, no ffprobe, no GPU, no upload, no
notification, no clock. For each scenario the recorder keeps the exact list of
tool calls (tool, what the step's input folder held, the settings it got), the
files written (name and text), what was printed and the exit message. The result
is compared with prod_factory_golden.json, which was recorded from the code before
factory() was split into parts: a refactor must not change a single line of it.

  GOLDEN_WRITE=1 python3 prod_factory_golden_test.py    record the file again (only
                                                        for a change meant to alter behaviour)
  coverage run --branch --include=prod_factory.py prod_factory_golden_test.py
"""

import itertools
import json
import os
import pathlib
import re
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from io import StringIO
from unittest import mock

HERE = pathlib.Path(__file__).parent
sys.path.insert(0, str(HERE))
import prod_factory as pf  # noqa: E402

GOLDEN = HERE / "prod_factory_golden.json"
TEXTY = {".md", ".html", ".txt", ".srt", ".vtt", ".json"}

DEFAULT_FILES = {
    "video": {"talk.mp4": "v", "talk.txt": "script"},
    "image": {"bottle.jpg": "i", "cap.png": "i", "bottle_mask.png": "m"},
    "audio": {"ep.wav": "a"},
}
SHAPES = {".mp4": "9x16", ".mov": "9x16", ".png": "1x1", ".jpg": "4x5"}


def literal(pattern, stem, suffix, k):
    """A file name that the glob `pattern` would find (variant k), for the fake tools."""
    text = pattern.format(s=stem)
    text = (
        text.replace("[a-z][a-z]", "en").replace("[24]", "4").replace("[0-9]", str(k))
    )
    if text.endswith(".*"):
        text = text[:-2] + suffix
    return text.replace("*", f"x{k}")


def fake_inputs(src, kinds):
    """prod_ai.inputs: the pushed files of a kind (ONLY= picks by name)."""
    src = pathlib.Path(src)
    files = [src] if src.is_file() else sorted(p for p in src.iterdir() if p.is_file())
    files = [
        p
        for p in files
        if p.suffix.lower() in kinds and not p.name.startswith((".", "_"))
    ]
    only = os.environ.get("ONLY")
    if only:
        files = [p for p in files if p.name == only]
    if not files:
        sys.exit(f"no matching files in {src}")
    return files


class Recorder:
    def __init__(self, scn, root, steps):
        self.scn, self.root, self.calls = scn, root, []
        self.outputs = {}
        for st in steps:
            pats = self.outputs.setdefault(st["tool"], [])
            for p in [
                st["makes"],
                *st["keep"],
                *scn.get("outputs", {}).get(st["tool"], []),
            ]:
                if p and p not in pats:
                    pats.append(p)
        self.ticks = itertools.count()

    def norm(self, text):
        text = str(text).replace(str(self.root), "<T>")
        return re.sub(r"factory-[A-Za-z0-9_]{8}", "factory-X", text)

    def listing(self, src):
        rows = []
        for p in sorted(src.iterdir() if src.is_dir() else [src]):
            if p.is_symlink():
                rows.append([p.name, "link", self.norm(p.resolve())])
            else:
                rows.append([p.name, "file", ""])
        return rows

    def run(self, tool, src, out, env):
        print(f"\n== {tool}", flush=True)
        src = pathlib.Path(src)
        call = {"tool": tool, "out": out is not None, "env": dict(env)}
        call["src"] = self.listing(src) if out is not None else [src.name]
        call["src_is_dir"] = src.is_dir()
        self.calls.append(call)
        if tool == "qc":
            text = f"qc {src.name}: ok"
        elif tool == self.scn.get("fail"):
            text = "boom"
            print(text, flush=True)
            return 3, text
        elif tool in self.scn.get("nothing", ()):
            text = ""
        else:
            text = ""
            self.make(tool, src, pathlib.Path(out))
        print(text, flush=True)
        return 0, text

    def make(self, tool, src, out):
        fan = self.scn.get("fan", {}).get(tool, 1)
        made = {}
        for f in sorted(src.iterdir() if src.is_dir() else [src]):
            if f.suffix.lower() not in pf.MEDIA | pf.MODELS:
                continue
            for pat in self.outputs.get(tool, ()):
                for k in range(1, fan + 1):
                    made[literal(pat, f.stem, f.suffix.lower(), k)] = f.stem
        names = ",".join(sorted(made))
        for name, stem in sorted(made.items()):
            path = out / name
            if any(q.is_file() for q in path.parents) or path.is_dir():
                continue  # "ar/*" and "ar/*/*" both literal: the file wins over a folder of the same name
            path.parent.mkdir(parents=True, exist_ok=True)
            text = f"{tool}:{stem}"
            if path.suffix.lower() in TEXTY:
                text += f":{names}"
            path.write_text(text)

    def shape_of(self, f):
        shapes = self.scn.get("shapes", SHAPES)
        return shapes.get(pathlib.Path(f).suffix.lower(), "")

    def time(self):
        return next(self.ticks) * 1.5


def run_scenario(scn):
    with tempfile.TemporaryDirectory() as tmp:
        root = pathlib.Path(tmp)
        src, out = root / "in", root / "out"
        src.mkdir()
        out.mkdir()
        for name, text in scn["files"].items():
            (src / name).parent.mkdir(parents=True, exist_ok=True)
            (src / name).write_text(text)
        for name, text in scn.get("out_pre", {}).items():
            (out / name).write_text(text)
        target = src / scn["src_file"] if scn.get("src_file") else src
        recipes = (
            {scn["recipe"]["name"]: scn["recipe"]["factory"]} if "recipe" in scn else {}
        )
        patches = [
            mock.patch.dict(
                sys.modules, {"prod_ai": mock.MagicMock(inputs=fake_inputs)}
            ),
            mock.patch.dict(os.environ, scn.get("env", {}), clear=True),
            mock.patch.dict(pf.FACTORIES, recipes),
            mock.patch.object(pf, "RECIPES", root / "no-recipes"),
        ]
        factory_name = scn.get("env", {}).get("FACTORY", "").strip().lower()
        steps = pf.FACTORIES.get(factory_name, recipes.get(factory_name, {})).get(
            "steps", []
        )
        rec = Recorder(scn, root, steps)
        patches += [
            mock.patch.object(pf, "run", rec.run),
            mock.patch.object(pf, "shape_of", rec.shape_of),
            mock.patch.object(pf.time, "time", rec.time),
        ]
        stdout, exit_text = StringIO(), None
        for p in patches:
            p.start()
        try:
            with redirect_stdout(stdout):
                try:
                    pf.factory(target, out)
                except SystemExit as e:
                    exit_text = str(e.code)
        finally:
            for p in reversed(patches):
                p.stop()
        files = {}
        for p in sorted(out.rglob("*")):
            rel = p.relative_to(out).as_posix()
            files[rel] = p.read_text() if p.is_file() else None
        return {"exit": rec.norm(exit_text) if exit_text is not None else None,
                "stdout": rec.norm(stdout.getvalue()), "calls": rec.calls,
                "files": json.loads(rec.norm(json.dumps(files)))}  # fmt: skip


def defaults_for(name):
    kinds = pf.FACTORIES[name]["media"].split(",")
    files = {}
    for k in kinds:
        files.update(DEFAULT_FILES[k])
    return files


def builtin_scenarios():
    out = {}
    for name in sorted(pf.BUILT_IN):
        fac = pf.FACTORIES[name]
        files = defaults_for(name)
        out[f"{name}/bare"] = {"env": {"FACTORY": name}, "files": files}
        needed = {f"{t.upper()}_{k}": "made up" for (t, k) in fac.get("requires", {})}
        env = {
            "FACTORY": name,
            "TITLE": "A title",
            "PRICE": "9",
            "SUB": "sub",
            "CTA": "buy",
            **needed,
        }
        out[f"{name}/set"] = {"env": env, "files": files}
        for refused in fac.get("refuse", {}):
            if "." in refused:
                out[f"{name}/refuse-file-{refused}"] = {
                    "env": env,
                    "files": {**files, refused: "x"},
                }
            else:
                out[f"{name}/refuse-env-{refused}"] = {
                    "env": {**env, refused: "1"},
                    "files": files,
                }
        most = fac.get("most")
        if most and most[1]:
            out[f"{name}/most"] = {
                "env": {**env, f"{most[0].upper()}_{most[1]}": "9999"},
                "files": files,
            }
    return out


def hand_scenarios():
    s = {}
    video = DEFAULT_FILES["video"]
    two_videos = {
        "talk.mp4": "v",
        "talk.txt": "script",
        "other.mp4": "v",
        "bg.mp3": "m",
        "notes.txt": "n",
    }
    short = {"FACTORY": "short"}
    s["short/two-videos-three-clips"] = {
        "env": short,
        "files": two_videos,
        "fan": {"clips": 3},
    }
    s["short/one-clip"] = {"env": short, "files": video}
    s["short/skip"] = {"env": {**short, "SKIP": "studio, jumpcut"}, "files": video}
    s["short/skip-everything-main"] = {
        "env": {**short, "SKIP": "clips,captions,studio,jumpcut"},
        "files": video,
    }
    s["short/bad-skip"] = {"env": {**short, "SKIP": "music"}, "files": video}
    s["short/settings"] = {
        "env": {
            **short,
            "CLIPS_SUBS": "1",
            "CLIPS_CLIPS": "5",
            "STYLE": "pop",
            "ONLY": "talk.mp4",
        },
        "files": two_videos,
    }
    s["short/only-nothing"] = {"env": {**short, "ONLY": "none.mp4"}, "files": video}
    s["short/fail-first"] = {"env": short, "files": video, "fail": "studio"}
    s["short/fail-mid"] = {
        "env": short,
        "files": video,
        "fail": "clips",
        "fan": {"clips": 2},
    }
    s["short/fail-qc-code"] = {"env": short, "files": video, "fail": "qc"}
    s["short/nothing-optional"] = {
        "env": short,
        "files": video,
        "nothing": ["jumpcut", "studio"],
    }
    s["short/nothing-required"] = {
        "env": short,
        "files": video,
        "nothing": ["captions"],
    }
    s["short/single-file"] = {"env": short, "files": two_videos, "src_file": "talk.mp4"}
    s["short/out-has-files"] = {
        "env": short,
        "files": video,
        "out_pre": {"talk_tiktok.txt": "old", "talk_01_tiktok.txt": "o"},
        "fan": {"clips": 2},
    }
    s["short/no-shape"] = {
        "env": short,
        "files": video,
        "shapes": {},
        "fan": {"clips": 2},
    }
    s["short/no-files"] = {"env": short, "files": {"talk.txt": "x"}}
    s["short/bad-factory"] = {"env": {"FACTORY": "nope"}, "files": video}
    s["short/no-factory"] = {"env": {}, "files": video}
    s["repurpose/links-follow-names"] = {
        "env": {"FACTORY": "repurpose"},
        "files": video,
        "fan": {"clips": 2, "article": 2},
    }
    s["repurpose/two-videos"] = {"env": {"FACTORY": "repurpose"}, "files": two_videos}
    s["podcast/audio"] = {
        "env": {"FACTORY": "podcast"},
        "files": DEFAULT_FILES["audio"],
        "shapes": {},
    }
    s["demo/cues-one"] = {
        "env": {"FACTORY": "demo"},
        "files": {
            "a.mp4": "v",
            "b.mp4": "v",
            "a_ui.txt": "c",
            "a_vo.txt": "v",
            "a_zooms.txt": "z",
            "a.srt": "s",
        },
    }
    s["demo/cues-shared"] = {
        "env": {"FACTORY": "demo"},
        "files": {"a.mp4": "v", "ui.txt": "c", "vo.txt": "v"},
    }
    s["demo/none"] = {"env": {"FACTORY": "demo"}, "files": {"a.mp4": "v"}}
    s["localization/srt"] = {
        "env": {"FACTORY": "localization"},
        "files": {
            "a.mp4": "v",
            "a.txt": "t",
            "a_th.srt": "s",
            "a_en.srt": "e",
            "bg.mp3": "m",
        },
    }
    s["motionad/script"] = {
        "env": {
            "FACTORY": "motionad",
            "MOTION_X": "1",
            "PRODUCT_PROMPT": "p",
            "TITLE": "t",
        },
        "files": {
            "bottle.jpg": "i",
            "mograph.txt": "title Hello there\nprice 100\ncta Buy now\n",
        },
    }
    s["motionad/bad-script"] = {
        "env": {"FACTORY": "motionad", "PRODUCT_PROMPT": "p"},
        "files": {"bottle.jpg": "i", "mograph.txt": "nonsense ((\n"},
    }
    s["ad/mask-only"] = {
        "env": {"FACTORY": "ad", "PRODUCT_PROMPT": "p"},
        "files": {"bottle_mask.png": "m"},
    }
    s["graphic/grade-alone"] = {
        "env": {"FACTORY": "graphic", "GRADE_LUT": "film"},
        "files": {"one.jpg": "i"},
    }
    s["graphic/grade-first-one"] = {
        "env": {"FACTORY": "graphic"},
        "files": {"one.jpg": "i"},
    }
    s["graphic/grade-ref"] = {
        "env": {"FACTORY": "graphic", "GRADE_MATCH": "ref.jpg"},
        "files": {"one.jpg": "i", "two.jpg": "i", "ref.jpg": "r"},
    }
    s["graphic/grade-ref-only"] = {
        "env": {"FACTORY": "graphic", "GRADE_MATCH": "ref.jpg", "ONLY": "one.jpg"},
        "files": {"one.jpg": "i", "two.jpg": "i", "ref.jpg": "r"},
    }
    s["graphic/two"] = {
        "env": {"FACTORY": "graphic", "TITLE": "t"},
        "files": {"one.jpg": "i", "two.jpg": "i"},
        "fan": {"layout": 2},
    }
    s["poster/print-png"] = {
        "env": {"FACTORY": "poster", "TITLE": "t", "LAYOUT_SIZE": "A3"},
        "files": DEFAULT_FILES["image"],
    }
    s["gameasset/models"] = {
        "env": {"FACTORY": "gameasset"},
        "files": {"hero.png": "i"},
    }
    s["3dproduct/tree"] = {"env": {"FACTORY": "3dproduct"}, "files": {"hero.png": "i"}}
    s["campaign/tree"] = {
        "env": {"FACTORY": "campaign", "PRODUCT_PROMPT": "p", "TITLE": "t"},
        "files": {"a.jpg": "i", "b.jpg": "i"},
        "fan": {"layout": 2},
    }
    s["musicvideo/beatcut"] = {
        "env": {"FACTORY": "musicvideo"},
        "files": {"a.mp4": "v", "b.mp4": "v", "song.mp3": "m"},
    }
    s["promo/gather"] = {
        "env": {
            "FACTORY": "promo",
            "PRODUCT_PROMPT": "p",
            "UIPOP_TEXT": "t",
            "TITLE": "t",
        },
        "files": {"a.jpg": "i", "b.jpg": "i"},
        "fan": {"product": 2},
    }
    s["promo/gather-twice"] = {
        "env": {"FACTORY": "promo", "PRODUCT_PROMPT": "p", "UIPOP_TEXT": "t"},
        "files": {"a.jpg": "i"},
        "fan": {"assemble": 2},
    }
    s["promo/gather-none"] = {
        "env": {"FACTORY": "promo", "PRODUCT_PROMPT": "p", "UIPOP_TEXT": "t"},
        "files": {"a.jpg": "i"},
        "nothing": ["assemble"],
    }
    s["names/clash"] = {"env": short, "files": {"talk 1.mp4": "v", "talk-1.mp4": "v"}}
    s["names/same-stem"] = {
        "env": {"FACTORY": "short"},
        "files": {"e.mp4": "v", "e.mov": "v"},
    }
    s["names/prefix"] = {
        "env": short,
        "files": {"bottle.mp4": "v", "bottle_blue.mp4": "v"},
    }
    s["names/dots"] = {"env": short, "files": {"talk.v2.mp4": "v", "talk.v2.txt": "s"}}
    s["names/like-step"] = {
        "env": {"FACTORY": "graphic"},
        "files": {"layout.jpg": "i", "two.jpg": "i"},
    }
    s["names/like-result"] = {
        "env": {"FACTORY": "demo"},
        "files": {"login_screen.mp4": "v"},
    }
    s["kit/course"] = {
        "env": {"FACTORY": "course"},
        "files": {"slides.md": "# s", "a_worksheet.txt": "w"},
    }
    s["kit/none"] = {"env": {"FACTORY": "course"}, "files": {"x.txt": "w"}}
    s["kit/skip"] = {
        "env": {"FACTORY": "course", "SKIP": "slides,nope"},
        "files": {"slides.md": "# s"},
    }
    s["kit/fail"] = {
        "env": {"FACTORY": "course"},
        "files": {"slides.md": "# s"},
        "fail": "slides",
    }
    s.update(synthetic_scenarios())
    return s


def synthetic_scenarios():
    s = {}
    step = pf.step

    def add(key, name, steps, files, media="image", **extra):
        recipe = {
            "name": name,
            "factory": {
                "media": media,
                "does": "x",
                "takes": "y",
                "steps": steps,
                **extra.pop("factory", {}),
            },
        }
        s[key] = {
            "recipe": recipe,
            "env": {"FACTORY": name, **extra.pop("env", {})},
            "files": files,
            **extra,
        }

    ab = {"a.jpg": "i", "b.jpg": "i"}
    outputs = {"lay": ["{s}_post.jpg", "{s}_story.jpg"]}
    lay = step("lay", makes="{s}_*.jpg")
    add(
        "syn/once-share",
        "once1",
        [lay, step("txt", side=True, once="lay", keep=("{s}_t.txt",))],
        ab,
        outputs=outputs,
    )
    add(
        "syn/once-twin-exists",
        "once5",
        [lay, step("txt", side=True, once="lay", keep=("{s}_t.txt",))],
        ab,
        outputs=outputs,
        out_pre={"a_story_t.txt": "old", "b_story_t.txt": "old"},
    )
    add(
        "syn/once-noshare",
        "once2",
        [lay, step("txt", side=True, once="lay", share=False, keep=("{s}_t.txt",))],
        ab,
        outputs=outputs,
    )
    add(
        "syn/once-other-parent",
        "once3",
        [
            step("pre", makes="{s}_p.jpg"),
            lay,
            step("txt", side=True, once="lay", keep=("{s}_t.txt",)),
        ],
        ab,
        outputs=outputs,
    )
    add(
        "syn/once-unrelated",
        "once4",
        [
            lay,
            step("pre", makes="{s}_*.jpg", optional=True),
            step("txt", side=True, once="lay", keep=("{s}_t.txt",)),
        ],
        ab,
        outputs=outputs,
        nothing=["pre"],
    )
    add(
        "syn/side-input",
        "side1",
        [
            step("one", makes="{s}_o.jpg"),
            step("txt", side=True, on="input", keep=("{s}_t.txt", "{s}_g.txt")),
        ],
        ab,
    )
    add("syn/side-only", "side2", [step("txt", side=True, keep=("{s}_t.txt",))], ab)
    add(
        "syn/tree",
        "tree1",
        [step("t", side=True, tree=True, keep=("ar/*", "ar/*/*", "ar.zip"))],
        ab,
        outputs={"t": ["ar/{s}/model.glb", "ar.zip"]},
    )
    add(
        "syn/flat-keep",
        "tree2",
        [step("t", side=True, keep=("ar/*",))],
        ab,
        outputs={"t": ["ar/{s}.glb"]},
    )
    add(
        "syn/least-one",
        "least1",
        [
            step("g", makes="{s}_g.jpg", least=2, optional=True),
            step("m", makes="{s}_m.jpg"),
        ],
        {"a.jpg": "i"},
    )
    add(
        "syn/least-two",
        "least2",
        [
            step("g", makes="{s}_g.jpg", least=2, optional=True),
            step("m", makes="{s}_m.jpg"),
        ],
        ab,
    )
    add(
        "syn/fixed-same",
        "fixed1",
        [
            step("a", makes="{s}_a.jpg", env={"TITLE": "{TITLE}|{PRICE}", "X": "1"}),
            step(
                "b",
                makes="{s}_b.jpg",
                fixed={"TITLE": ""},
                same=[("TITLE", "a"), ("NONE", "a"), ("X", "zzz")],
            ),
        ],
        ab,
        env={
            "TITLE": "hello",
            "PRICE": "5",
            "A_X": "7",
            "B_Y": "8",
            "ONLY": "a.jpg",
            "SKIP": "q",
        },
    )
    add(
        "syn/same-unset",
        "fixed2",
        [
            step("a", makes="{s}_a.jpg", env={"T": "{b.T|FOO}"}),
            step("b", makes="{s}_b.jpg"),
            step("c", makes="{s}_c.jpg", same=[("T", "a"), ("Q", "a")]),
        ],
        ab,
        env={"Q": "q"},
    )
    add(
        "syn/needs-all",
        "needs1",
        [
            step("c", makes="{s}_c.jpg", needs=("_c.txt", "c.txt")),
            step("m", makes="{s}_m.jpg"),
        ],
        {**ab, "c.txt": "shared"},
    )
    add(
        "syn/needs-one",
        "needs2",
        [
            step("c", makes="{s}_c.jpg", needs=("_c.txt", "c.txt")),
            step("m", makes="{s}_m.jpg"),
        ],
        {**ab, "a_c.txt": "mine"},
    )
    add(
        "syn/needs-none",
        "needs3",
        [
            step("c", makes="{s}_c.jpg", needs=("_c.txt", "c.txt")),
            step("m", makes="{s}_m.jpg"),
        ],
        ab,
    )
    add(
        "syn/follows-carry",
        "follow1",
        [
            step("v", makes="{s}_v.mp4", follows=(".srt", "_zz.txt"), carry=(".srt",)),
            step("w", makes="{s}_w.mp4", follows=(".srt",)),
            step("x", side=True, follows=(".srt",), keep=("{s}_x.txt",)),
        ],
        {"a.mp4": "v", "a.srt": "pushed", "a_zz.txt": "z", "b.mp4": "v"},
        media="video",
        outputs={"v": ["{s}_v.srt"]},
    )
    add(
        "syn/script-follows",
        "script1",
        [
            step("v", makes="{s}_v.mp4"),
            step("w", makes="{s}_w.mp4", script=False),
            step("p", side=True, keep=("{s}_p.txt",), script=False),
        ],
        {
            "a.mp4": "v",
            "a.txt": "script",
            "bg.jpg": "i",
            "bg.mp3": "m",
            "notes.txt": "n",
        },
        media="video",
    )
    add(
        "syn/media-extras-off",
        "extras1",
        [
            step("v", makes="{s}_v.mp4", media_extras=False),
            step("p", side=True, keep=("{s}_p.txt",)),
        ],
        {"a.mp4": "v", "bg.mp3": "m", "bg.png": "i", "z.json": "{}"},
        media="video",
    )
    add(
        "syn/shared-output",
        "clash1",
        [step("v", makes="out.jpg")],
        ab,
        outputs={"v": ["out.jpg"]},
    )
    add(
        "syn/collide-pushed",
        "clash2",
        [step("v", makes="b.jpg")],
        ab,
        outputs={"v": ["b.jpg"]},
    )
    add(
        "syn/mid-optional",
        "opt1",
        [step("v", makes="{s}_v.jpg", optional=True), step("w", makes="{s}_w.jpg")],
        ab,
        nothing=["v"],
    )
    add("syn/none-made", "opt2", [step("v", makes="{s}_v.jpg")], ab, nothing=["v"])
    add(
        "syn/audio-video",
        "mix1",
        [step("v", makes="{s}_v.*")],
        {"a.mp4": "v", "b.wav": "a"},
        media="video,audio",
    )
    add(
        "syn/audio-same-stem",
        "mix2",
        [step("v", makes="{s}_v.*")],
        {"a.mp4": "v", "a.wav": "a"},
        media="video,audio",
    )
    add(
        "syn/model-and-print",
        "print1",
        [step("v", makes="{s}_v.png"), step("m", makes="{s}_m.glb", side=False)],
        {"a.jpg": "i"},
        factory={"print": True},
    )
    add(
        "syn/requires-ok",
        "req1",
        [
            step("v", makes="{s}_v.jpg", env={"TITLE": "x"}),
            step("w", makes="{s}_w.jpg"),
        ],
        ab,
        factory={
            "requires": {("v", "TITLE"): "a title", ("zz", "NEVER"): "skipped step"}
        },
    )
    add(
        "syn/requires-missing",
        "req2",
        [step("v", makes="{s}_v.jpg"), step("w", makes="{s}_w.jpg")],
        ab,
        factory={"requires": {("v", "TITLE"): "a title"}},
    )
    add(
        "syn/requires-skipped",
        "req3",
        [step("v", makes="{s}_v.jpg"), step("w", makes="{s}_w.jpg")],
        ab,
        env={"SKIP": "v"},
        factory={"requires": {("v", "TITLE"): "a title"}},
    )
    add(
        "syn/refuse-zero",
        "ref1",
        [step("v", makes="{s}_v.jpg")],
        ab,
        env={"FLAG": "0", "EMPTY": ""},
        factory={"refuse": {"FLAG": "no", "EMPTY": "no", "order.txt": "no"}},
    )
    add(
        "syn/most-ok",
        "most1",
        [step("v", makes="{s}_v.jpg"), step("w", makes="{s}_w.jpg")],
        ab,
        env={"V_N": "2"},
        factory={"most": ("v", "N", 1, {"w": 4})},
    )
    add(
        "syn/most-too-many",
        "most2",
        [step("v", makes="{s}_v.jpg"), step("w", makes="{s}_w.jpg")],
        ab,
        env={"V_N": "3"},
        factory={"most": ("v", "N", 1, {"w": 4, "q": 2})},
    )
    add(
        "syn/most-nokey",
        "most3",
        [step("v", makes="{s}_v.jpg"), step("w", makes="{s}_w.jpg")],
        ab,
        factory={"most": ("v", None, 1, {"w": 1})},
    )
    add(
        "syn/most-notaker",
        "most4",
        [step("v", makes="{s}_v.jpg")],
        ab,
        factory={"most": ("v", None, 1, {"w": 1})},
    )
    add(
        "syn/script-recipe",
        "sc1",
        [
            step("v", makes="{s}_v.jpg"),
            step("w", makes="{s}_w.jpg", env={"BRIEF": "{BRIEF}"}),
        ],
        {"a.jpg": "i", "m.txt": "title One\nprice 5\n"},
        factory={"script": ("m.txt", "v", "w"), "requires": {("v", "TITLE"): "title"}},
    )
    add(
        "syn/script-recipe-brief-set",
        "sc2",
        [step("v", makes="{s}_v.jpg")],
        {"a.jpg": "i", "m.txt": "title One\n"},
        env={"V_BRIEF": "mine"},
        factory={"script": ("m.txt", "v", "v")},
    )
    add(
        "syn/script-recipe-absent",
        "sc3",
        [step("v", makes="{s}_v.jpg")],
        {"a.jpg": "i"},
        factory={"script": ("m.txt", "v", "v")},
    )
    add(
        "syn/side-final-video",
        "vid1",
        [step("v", makes="{s}_v.mp4"), step("sv", side=True, keep=("{s}_extra.mp4",))],
        {"a.mp4": "v"},
        media="video",
    )
    add(
        "syn/move-and-rewrite",
        "move1",
        [
            step("v", makes="{s}_v.mp4"),
            step("p", side=True, keep=("{s}_p.txt", "{s}_p.md", "{s}_p.html")),
        ],
        {"long name.mp4": "v", "b.mp4": "v"},
        media="video",
        outputs={"p": ["{s}_pic.jpg"]},
    )
    return s


def all_scenarios():
    scn = builtin_scenarios()
    scn.update(hand_scenarios())
    return scn


class GoldenTest(unittest.TestCase):
    def test_factory_matches_the_recorded_runs(self):
        results = {
            key: run_scenario(scn) for key, scn in sorted(all_scenarios().items())
        }
        text = json.dumps(results, ensure_ascii=False, indent=1, sort_keys=True) + "\n"
        if os.environ.get("GOLDEN_WRITE") == "1":
            GOLDEN.write_text(text, encoding="utf-8")
            self.skipTest(f"recorded {len(results)} runs")
        recorded = json.loads(GOLDEN.read_text(encoding="utf-8"))
        self.assertEqual(sorted(recorded), sorted(results))
        for key in sorted(results):
            with self.subTest(key):
                self.assertEqual(recorded[key], results[key])

    def test_the_runs_are_deterministic(self):
        scn = all_scenarios()
        for key in ("short/two-videos-three-clips", "demo/cues-one", "promo/gather"):
            self.assertEqual(run_scenario(scn[key]), run_scenario(scn[key]), key)

    def test_the_scenarios_reach_the_main_outcomes(self):
        results = {key: run_scenario(scn) for key, scn in all_scenarios().items()}
        exits = [r["exit"] for r in results.values()]
        self.assertGreater(sum(e is None for e in exits), 25)  # finished runs
        self.assertGreater(
            sum(e is not None for e in exits), 25
        )  # refused or failed runs
        self.assertTrue(
            any(r["calls"] and r["exit"] for r in results.values())
        )  # stopped midway


if __name__ == "__main__":
    unittest.main()
