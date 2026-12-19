"""Tests for prod_bench.py (standard library; the tools are not run): python3 -m unittest prod_bench_test"""

import json
import pathlib
import sys
import tempfile
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).parent))
import prod_bench as pb  # noqa: E402


class JudgeTest(unittest.TestCase):
    def test_marks(self):
        prev = {"ok": True, "seconds": 10.0, "score": 80}
        self.assertEqual(pb.judge({"ok": True, "seconds": 11.0, "score": 78}, prev), "")
        self.assertEqual(
            pb.judge({"ok": True, "seconds": 11.0, "score": 75}, prev), "worse"
        )
        self.assertEqual(
            pb.judge({"ok": True, "seconds": 16.0, "score": 80}, prev), "slower"
        )
        self.assertEqual(
            pb.judge({"ok": True, "seconds": 30.0, "score": 70}, prev), "worse, slower"
        )
        self.assertEqual(pb.judge({"ok": False, "seconds": 1.0}, prev), "FAIL")
        self.assertEqual(
            pb.judge({"ok": True, "seconds": 99.0, "score": 10}, None), ""
        )  # a first run

    def test_a_short_case_is_not_slower_by_a_few_seconds(self):
        prev = {"ok": True, "seconds": 2.0, "score": 80}
        self.assertEqual(pb.judge({"ok": True, "seconds": 5.0, "score": 80}, prev), "")

    def test_no_score_is_not_worse(self):
        prev = {"ok": True, "seconds": 10.0, "score": 80}
        self.assertEqual(
            pb.judge({"ok": True, "seconds": 10.0, "score": None}, prev), ""
        )


class AiTest(unittest.TestCase):
    def test_how_a_run_was_scored(self):
        self.assertIs(pb.ai_of(False, False), False)
        self.assertIs(pb.ai_of(True, True), True)
        self.assertEqual(pb.ai_of(True, False), "partial")


class HistoryTest(unittest.TestCase):
    def test_last_good_run_of_a_case(self):
        with tempfile.TemporaryDirectory() as tmp:
            rows = [{"case": "layout", "ok": True, "score": 70}, {"case": "layout", "ok": False},
                    {"case": "grade", "ok": True, "score": 90}]  # fmt: skip
            path = pathlib.Path(tmp, "bench.jsonl")
            path.write_text("\n".join(json.dumps(r) for r in rows) + "\nnot json\n")
            got = pb.history(tmp)
            self.assertEqual(len(got), 3)
            self.assertEqual(
                pb.last_of(got, "layout")["score"], 70
            )  # the failed run is skipped
            self.assertIsNone(pb.last_of(got, "screen"))

    def test_fingerprint_follows_the_code(self):
        with tempfile.TemporaryDirectory() as tmp:
            f = pathlib.Path(tmp, "prod_x.py")
            f.write_text("a = 1\n")
            one = pb.fingerprint(tmp)
            self.assertEqual(one, pb.fingerprint(tmp))
            f.write_text("a = 2\n")
            self.assertNotEqual(one, pb.fingerprint(tmp))

    def test_the_job_env_marks_a_test_run(self):
        with tempfile.TemporaryDirectory() as tmp:
            pb.write_job_env(
                pathlib.Path(tmp), "factory", {"FACTORY": "graphic", "TOOL": "x"}
            )
            text = pathlib.Path(tmp, "_job.env").read_text()
            self.assertIn("setting=TOOL=factory\n", text)
            self.assertIn("setting=TEST=1\n", text)
            self.assertIn("setting=FACTORY=graphic\n", text)
            self.assertNotIn("TOOL=x", text)


class CasesTest(unittest.TestCase):
    def test_cases_are_prod_ai_tools_with_known_inputs(self):
        import prod_tools as pt  # noqa: PLC0415

        names = [c[0] for c in pb.CASES]
        self.assertEqual(len(names), len(set(names)))
        for name, tool, folder, env in pb.CASES:
            self.assertIn(tool, pt.CAPS, name)
            self.assertIn(folder, ("vid", "cap", "img", "beat", "anim", "set"), name)
            if tool == "factory":
                import prod_factory as pf  # noqa: PLC0415

                self.assertIn(env["FACTORY"], pf.FACTORIES, name)


if __name__ == "__main__":
    unittest.main()
