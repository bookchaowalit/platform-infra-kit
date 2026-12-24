"""Tests for prod-storage: what may be deleted because it is kept elsewhere.

python3 -m unittest prod_storage_test"""

import importlib.machinery
import importlib.util
import os
import pathlib
import tempfile
import unittest
from unittest import mock

HERE = pathlib.Path(__file__).parent


def load():
    loader = importlib.machinery.SourceFileLoader(
        "prod_storage", str(HERE / "prod-storage")
    )
    mod = importlib.util.module_from_spec(
        importlib.util.spec_from_loader("prod_storage", loader)
    )
    loader.exec_module(mod)
    return mod


class FootageTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.s = load()
        root = pathlib.Path(tmp.name)
        self.s.RENDERS, self.s.INBOX = str(root / "renders"), str(root / "inbox")
        self.job = root / "renders/acme/cut/v001"
        (self.job / "timeline/media/made").mkdir(parents=True)
        (root / "inbox/acme").mkdir(parents=True)
        self.talk = root / "inbox/acme/talk.mp4"
        self.talk.write_text("footage")
        os.link(self.talk, self.job / "timeline/media/talk.mp4")
        (self.job / "a.mp4").write_text("cut")
        (self.job / "timeline/media/made/card.mov").write_text("card")
        self.rel = self.s.walk(str(self.job))[2]

    def test_what_a_tool_made_must_be_in_r2_the_footage_not(self):
        r2 = {"acme/cut/v001/a.mp4": 3}
        self.assertFalse(self.s.in_r2(r2, "acme/cut/v001", self.rel))
        r2["acme/cut/v001/timeline/media/made/card.mov"] = 4
        self.assertTrue(self.s.in_r2(r2, "acme/cut/v001", self.rel))

    def plan(self, what, **kw):
        s = {**self.s.DEFAULTS, "LOCAL_DAYS": 0, "INBOX_DAYS": 0}
        r2 = {f"acme/cut/v001/{r}": 0 for r in self.rel}
        r2 = {k: os.path.getsize(self.job / k[14:]) for k in r2}
        with (
            mock.patch.object(self.s, "active_outs", return_value=set()),
            mock.patch.object(self.s, "shared_jobs", return_value=set()),
        ):
            got = self.s.plan_clean(r2, s, what, kw.get("days"), kw.get("keep"))
        return {rule: where for rule, _, _, where in got if where != "R2"}

    def test_a_clean_that_takes_both_copies_says_so(self):
        self.assertEqual(self.plan(["local"]), {"local": "WSL"})
        self.assertEqual(
            self.plan(["local", "inbox"]), {"local": "FOOT", "inbox": "WSL"}
        )

    def test_an_old_version_with_the_last_footage_says_so(self):
        (self.job.parent / "v002").mkdir()
        (self.job.parent / "v002/a.mp4").write_text("new")
        self.assertEqual(self.plan(["versions"], keep=1), {"versions": "WSL"})
        self.talk.unlink()
        self.assertEqual(self.plan(["versions"], keep=1), {"versions": "FOOT"})

    def test_the_macs_footage_must_be_here_by_name_and_size(self):
        self.assertTrue(self.s.holds(str(self.job), ["7 timeline/media/talk.mp4", ""]))
        self.assertFalse(self.s.holds(str(self.job), ["8 timeline/media/talk.mp4"]))
        self.assertFalse(
            self.s.holds(str(self.job), ["7 timeline/media/other one.mp4"])
        )
        self.assertTrue(self.s.holds("/nowhere", []))

    def test_footage_named_like_made_is_footage(self):
        self.assertTrue(self.s.footage("timeline/media/madeira.mp4"))
        self.assertFalse(self.s.footage("timeline/media/made/card.mov"))

    def test_the_last_copy_of_the_footage_is_named(self):
        self.assertFalse(
            self.s.only_footage(str(self.job), self.rel, self.s.inbox_files())
        )
        self.talk.unlink()
        self.assertTrue(
            self.s.only_footage(str(self.job), self.rel, self.s.inbox_files())
        )


if __name__ == "__main__":
    unittest.main()
