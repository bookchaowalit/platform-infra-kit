"""Tests for prod-storage: what may be deleted because it is kept elsewhere.

python3 -m unittest prod_storage_test"""

import importlib.machinery
import importlib.util
import os
import pathlib
import tempfile
import unittest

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
