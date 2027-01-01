"""SEEN=1 of prod ai stickman: what has to be written, what stops the full clip, and that no answer is no yes.
No Blender and no model is needed."""

import json
import os
import pathlib
import subprocess
import tempfile
import unittest
from unittest import mock

import prod_stickman as sm
import prod_stickman_seen as seen
from PIL import Image

STORY = """
shots:
  s1: {seconds: 2, do: wave, say: I look through the peephole, see: [a peephole in the door]}
  s2: {seconds: 2, do: stand, say: who is it, see: none, hidden: [who knocks]}
"""


def stop(text):
    raise SystemExit(text)


def good(**more):
    one = {"see": [True], "missing": [], "wrong": []}
    return {"shots": {"s1": {**one, **more}, "s2": {**one, "see": []}}, "between": []}


class Seen(unittest.TestCase):
    def setUp(self):
        here = tempfile.TemporaryDirectory()
        self.addCleanup(here.cleanup)
        self.home = pathlib.Path(here.name)
        p = mock.patch.object(seen, "STATE", self.home / "state")
        p.start()
        self.addCleanup(p.stop)
        self.data = sm.ps.load_yaml(STORY, "stickman.yaml")
        self.want = seen.wanted(self.data, stop)

    def note(self, **more):
        seen.STATE.mkdir(exist_ok=True)
        note = {"mark": seen.mark(self.data), "passed": True, **more}
        seen.kept("show").write_text(json.dumps(note))

    def gate(self, **env):
        seen.gate("show", seen.mark(self.data), env, stop)

    def test_the_story_can_say_it_and_the_pictures_stay_the_same(self):
        self.assertEqual(self.want["s1"], {"see": ["a peephole in the door"], "hidden": []})  # fmt: skip
        self.assertEqual(self.want["s2"], {"see": [], "hidden": ["who knocks"]})
        bare = {n: {k: v for k, v in s.items() if k not in ("see", "hidden")} for n, s in self.data["shots"].items()}  # fmt: skip
        here = pathlib.Path(".")
        self.assertEqual(sm.read_story(self.data, here)["shots"], sm.read_story({"shots": bare}, here)["shots"])  # fmt: skip

    def test_a_list_that_cannot_be_read_is_refused(self):
        for bad in ([3], [""], {"a": 1}):
            with self.assertRaises(SystemExit):
                seen.wanted({"shots": {"s1": {"see": bad}}}, stop)

    def test_only_pictures_and_words_change_the_mark(self):
        now = seen.mark(self.data)
        self.data["shots"]["s1"] |= {"voice": "b.wav", "seconds": 3}
        self.data["music"] = {"level": -20}
        self.assertEqual(seen.mark(self.data), now)
        talk = [{"shots": {"s1": {"talk": [{"who": "me", "text": "a", "voice": v}]}}} for v in "ab"]  # fmt: skip
        self.assertEqual(*map(seen.mark, talk))
        self.assertEqual(seen.mark({"shots": ["s1"]}), "")
        for k, v in (("say", "other"), ("do", "point"), ("see", ["a door"])):
            other = {"shots": {**self.data["shots"], "s1": {**self.data["shots"]["s1"], k: v}}}  # fmt: skip
            self.assertNotEqual(seen.mark({**self.data, **other}), now, k)
        turned = {"shots": dict(reversed(self.data["shots"].items()))}
        self.assertNotEqual(seen.mark({**self.data, **turned}), now)

    def test_the_full_clip_waits_for_the_pictures_and_for_the_owner(self):
        with self.assertRaisesRegex(SystemExit, "SEEN=1 first"):
            self.gate(OK="1")
        self.note(passed=False)
        with self.assertRaisesRegex(SystemExit, "mend them"):
            self.gate(OK="1")
        self.note()
        with self.assertRaisesRegex(SystemExit, "owner"):
            self.gate()
        self.gate(OK="1")
        self.data["shots"]["s1"]["say"] = "other words"
        with self.assertRaisesRegex(SystemExit, "changed"):
            self.gate(OK="1")
        self.gate(UNSEEN="1")

    def test_other_drawings_are_looked_at_again(self):
        self.data["shots"]["s1"]["drawn"] = {"files": "fly", "over": False}
        now = [seen.mark(self.data, None, self.home)]
        for text in ("one", "two"):
            (self.home / "fly_001.png").write_text(text)
            now.append(seen.mark(self.data, None, self.home))
        self.assertEqual(len(set(now)), 3)

    def test_a_shorter_shot_is_looked_at_again(self):
        self.note(seconds={"s1": 4, "s2": 2})
        for now, ok in ((3.8, True), (6, True), (3, False)):
            spec = {"shots": {"s1": {"seconds": now}, "s2": {"seconds": 2}}}
            if ok:
                seen.same_length("show", spec, {}, stop)
            else:
                with self.assertRaisesRegex(SystemExit, "s1 are shorter"):
                    seen.same_length("show", spec, {}, stop)
            for env in ({"UNSEEN": "1"}, {"INTO": "en"}):
                seen.same_length("show", spec, env, stop)

    def test_the_tool_stops_before_anything_is_drawn(self):
        src = self.home / "show"
        src.mkdir()
        (src / "stickman.yaml").write_text(STORY)
        keys = ("PREVIEW", "ANIMATIC", "COLORS", "SHEET", "WATCH", "SEEN", "DRAW", "RECORD", "INTO", "OK", "UNSEEN", "FILM", "CINEMA")  # fmt: skip
        env = {k: v for k, v in os.environ.items() if k not in keys}
        with mock.patch.object(sm, "tell") as tell:
            for k in ("OK", "MASTER", "HDR", "QUALITY"):
                with mock.patch.dict(os.environ, {**env, k: "1"}, clear=True), self.assertRaisesRegex(SystemExit, "SEEN=1 first"):  # fmt: skip
                    sm.stickman(src, self.home / "out")
            tell.assert_not_called()
            looks = ("PREVIEW", "ANIMATIC", "COLORS", "WATCH", "SEEN", "UNSEEN")
            for k in (*looks, "DRAW"):
                with mock.patch.dict(os.environ, {**env, k: "1"}, clear=True):
                    sm.stickman(src, self.home / "out")
            self.assertEqual(tell.call_count, len(looks) + 1)

    def test_what_is_not_seen_has_to_be_mended(self):
        self.assertEqual(seen.answer(json.dumps(good()), self.want), [])
        rows = seen.answer("So: " + json.dumps(good(see=[False], missing=["โต๊ะ"])), self.want)  # fmt: skip
        self.assertEqual([(r[0], r[2]) for r in rows], [("s1", True)] * 2)
        self.assertIn("a peephole in the door", rows[0][1])
        text = seen.report(rows, self.want)
        self.assertIn("ต้องแก้ 2 จุด", text)
        self.assertIn("who knocks", text)

    def test_small_things_are_told_and_do_not_stop_it(self):
        for stops in (True, False):
            said = {**good(), "between": [{"what": "s1 > s2: a page", "stops": stops}]}
            text = self.make(lambda _folder, _shots, said=said: json.dumps(said))
            self.assertIn("ต้องแก้ 1 จุด" if stops else "ผ่าน, ควรดู 1 จุด", text)
            self.assertIs(json.loads(seen.kept("show").read_text())["passed"], not stops)  # fmt: skip

    def test_half_an_answer_is_no_yes(self):
        whole = good()
        less = {"shots": {"s1": whole["shots"]["s1"]}, "between": []}
        for bad in ("no", "{}", json.dumps(less), json.dumps({"shots": whole["shots"]}), json.dumps(good(see=[])), json.dumps(good(see=["yes"])), json.dumps(good(missing="x")), json.dumps({**whole, "between": ["x"]})):  # fmt: skip
            with self.assertRaises(ValueError):
                seen.answer(bad, self.want)

    def make(self, said):
        out = self.home / "out"
        out.mkdir(exist_ok=True)

        def drawn(spec, name, folder, title, only=()):
            for f in only:
                Image.new("RGB", (54, 96), "navy").save(folder / f"{f:04d}.png")

        spec = sm.read_story(self.data, self.home)
        with mock.patch.object(sm, "drawn", drawn), mock.patch.object(seen, "ask", side_effect=said):  # fmt: skip
            seen.make(spec, self.data, seen.mark(self.data), out, "show")
        return (out / "seen.txt").read_text()

    def test_a_viewer_who_does_not_answer_keeps_it_shut(self):
        def said(folder, shots):
            self.assertEqual(shots, 2)
            story = json.loads((folder / "story.json").read_text())
            self.assertEqual(story["s1"]["words"], "I look through the peephole")
            self.assertEqual({p.name for p in folder.glob("*.png")}, {"s1.png", "s2.png"})  # fmt: skip
            return json.dumps(good())

        self.assertIn("ผ่าน", self.make(said))
        self.gate(OK="1")
        for wrong in (RuntimeError("limit reached"), subprocess.TimeoutExpired("claude", 1)):  # fmt: skip
            self.assertIn("ยังตัดสินไม่ได้", self.make(wrong))
            with self.assertRaises(SystemExit):
                self.gate(OK="1")

    def test_words_without_a_list_are_sent_back(self):
        del self.data["shots"]["s1"]["see"]
        with self.assertRaises(SystemExit) as e:
            self.make(lambda _folder, _shots: "")
        self.assertIn("s1", str(e.exception))

    def test_no_key_reaches_the_viewer(self):
        r = subprocess.CompletedProcess([], 0, json.dumps({"result": "{}"}), "")
        with mock.patch.dict(os.environ, {"ANTHROPIC_API_KEY": "made-up"}), mock.patch.object(seen.subprocess, "run", return_value=r) as run:  # fmt: skip
            seen.ask(self.home)
        self.assertNotIn("ANTHROPIC_API_KEY", run.call_args.kwargs["env"])
        bad = subprocess.CompletedProcess([], 1, json.dumps({"result": "limit", "is_error": True}), "")  # fmt: skip
        with mock.patch.object(seen.subprocess, "run", return_value=bad), self.assertRaises(RuntimeError):  # fmt: skip
            seen.ask(self.home)


if __name__ == "__main__":
    unittest.main()
