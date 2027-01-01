"""The whole way with the real Blender, on WSL: a template becomes a character, its files are drawn, checked, used
in a clip, packed and opened again. Everything is in a folder of its own that is gone afterwards; KEEP=<folder>
leaves the results there. Some minutes: python3 prod_character_e2e.py"""

import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile
import time

TMP = pathlib.Path(tempfile.mkdtemp(prefix="character-e2e-"))
os.environ["CHARACTER_ROOT"] = str(TMP / "lib")
os.environ["CHARACTER_BY"] = "e2e"

import prod_character as cli  # noqa: E402
import prod_character_ai as ai  # noqa: E402
import prod_character_build as build  # noqa: E402
import prod_character_rules as rules  # noqa: E402
import prod_character_store as cs  # noqa: E402

HERE = pathlib.Path(__file__).resolve().parent
OPEN = """
import bpy, json, sys
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=sys.argv[-1])
keys = {k.name for o in bpy.data.objects if o.type == "MESH" and o.data.shape_keys for k in o.data.shape_keys.key_blocks}
bones = max((len(a.bones) for a in bpy.data.armatures), default=0)
print("GOT " + json.dumps({"moves": sorted(a.name for a in bpy.data.actions), "keys": len(keys), "bones": bones, "uv": all(o.data.uv_layers for o in bpy.data.objects if o.type == "MESH" and not o.name.startswith("Ico"))}))
"""


def say(ok, what):
    print(("ok   " if ok else "FAIL ") + what, flush=True)
    if not ok:
        raise SystemExit(f"stopped at: {what} (left in {TMP})")


def reopened(glb):
    exe = shutil.which("blender") or str(pathlib.Path.home() / ".local/bin/blender")
    script = TMP / "open.py"
    script.write_text(OPEN)
    r = subprocess.run([exe, "-b", "--factory-startup", "-P", str(script), "--", str(glb)], capture_output=True, text=True, check=False)  # fmt: skip
    line = next((x for x in r.stdout.splitlines() if x.startswith("GOT ")), None)
    return json.loads(line[4:]) if line else {"error": r.stdout[-600:] + r.stderr[-600:]}  # fmt: skip


def main():
    began, s = time.time(), cs.Store()
    cli.seed(s)
    data = cs._over(cli.from_template("creature"), {"name": "ทดสอบ", "name_en": "Test Beast", "about": "ตัวทดสอบ"})  # fmt: skip
    say(s.create(data)["slug"] == "test-beast", "a character from a template")
    # 2D, 3D, stop motion, a drawn page: people, animals and things without hands
    for who, work in (("test-beast", "illustration"), ("somjeed", "game-3d"), ("gaew-kla", "game-2d"), ("mek-din", "stop-motion"), ("root-old", "webtoon")):  # fmt: skip
        got = build.build(s, who, work=work)
        p = rules.progress(s, who, work=work)
        say(not p["missing"] and not got["skipped"], f"{who} for {work}: {len(got['made'])} files in {got['seconds']} s")  # fmt: skip
        bad = ai.check(s, who)["bad"]
        say(not bad, f"{who}: every file opens and fits {bad or ''}")
    model = next(a for a in s.assets("somjeed") if a["kind"] == "model3d")
    g = reopened(shutil.copy(model["path"], TMP / "m.glb"))
    say(len(g.get("moves", [])) >= 5 and g["keys"] >= 20 and g["bones"] >= 12 and g["uv"], f"the model opens again: {g}")  # fmt: skip
    kid = build.build(s, "somjeed", ["concept"], "kid")["made"][0]
    say(kid["variant"] == "kid", "a variant of another age")
    # in a clip, one of them turning into another
    project, out = TMP / "e2e-clip", TMP / "clip"
    project.mkdir()
    (project / "stickman.yaml").write_text("character: {from: phan}\nfriend: {from: somjeed}\nshots:\n  a: {seconds: 1, do: wave, friend: point}\n  b: {seconds: 1.6, morph: {into: {from: phan, variant: wolf}, at: 0.5, seconds: 0.6}}\n", "utf-8")  # fmt: skip
    r = subprocess.run([sys.executable, str(HERE / "prod_stickman.py"), str(project), str(out)], env={**os.environ, "UNSEEN": "1"}, capture_output=True, text=True, check=False)  # fmt: skip
    clips = [p for p in out.glob("*.mp4") if p.stat().st_size > 10000]
    say(r.returncode == 0 and bool(clips), f"a clip with them: {[c.name for c in clips]} {'' if clips else (r.stdout + r.stderr)[-1500:]}")  # fmt: skip
    say({c["slug"] for c in s.search(project="e2e-clip")} == {"phan", "somjeed"}, "the library knows who was in the clip")  # fmt: skip
    got = cli.export(s, "somjeed", TMP / "export")
    say(got["files"] > 25, f"handed over: {got['files']} files with their rights")
    cs.pack(s, ["somjeed", "lung-tham", "thao-fun"], TMP / "x.zip")
    other = cs.Store(TMP / "other")
    say(len(cs.unpack(other, TMP / "x.zip")["added"]) == 3 and not other.check(), "another library reads the pack")  # fmt: skip
    say(not s.check(), "the library is whole")
    if keep := os.environ.get("KEEP"):
        shutil.copytree(TMP, keep, dirs_exist_ok=True)
    s.close()
    other.close()
    shutil.rmtree(TMP)
    print(f"all of it works, {time.time() - began:.0f} s")


if __name__ == "__main__":
    main()
