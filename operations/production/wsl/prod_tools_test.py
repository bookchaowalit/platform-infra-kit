"""Tests for prod_tools.py: the tool list stays in step with prod and prod howto.

python3 -m unittest prod_tools_test"""

import json
import pathlib
import re
import sys
import unittest
from contextlib import redirect_stdout
from io import StringIO

HERE = pathlib.Path(__file__).parent
sys.path.insert(0, str(HERE))
import prod_tools as pt  # noqa: E402

MAC = (HERE.parent / "mac" / "prod").read_text(encoding="utf-8")
HOWTO = (HERE / "prod_howto.py").read_text(encoding="utf-8")


def ai_tools():
    """The tools `prod ai` accepts (its case list in the Mac script)."""
    m = re.search(r'case "\$tool" in ([a-z0-9|]+)\) ;;', MAC)
    return set(m.group(1).split("|"))


def gpu_free():
    """prod ai tools the Mac script sends with GPU=0 (they skip the GPU queue)."""
    m = re.search(r"^\s+(\S+)\) args\+=\" GPU=0\" ;;", MAC, re.MULTILINE)
    # rmbg:*CLOUD=1* goes without the queue only with CLOUD=1: not counted
    return {p.split(":")[0] for p in m.group(1).split("|") if p.endswith(":*")}


def guide_ids():
    return set(
        re.findall(r'^    "([a-z0-9_]+)": \{\n        "title"', HOWTO, re.MULTILINE)
    )


class RegistryTest(unittest.TestCase):
    def test_every_prod_ai_tool_is_listed(self):
        self.assertEqual(ai_tools() - set(pt.CAPS), set())

    def test_every_howto_guide_is_listed(self):
        self.assertEqual(guide_ids() - set(pt.CAPS), set())

    def test_every_top_level_tool_command_is_listed(self):
        top = {"gen", "sketch", "video", "tts", "voice", "social", "compose", "lora", "burn", "textcut",
               "print", "model3d", "rig", "animate", "layout", "motion", "mockup", "vector", "footage"}  # fmt: skip
        for cmd in top:
            self.assertRegex(
                MAC,
                rf"\n  ({cmd}|[a-z0-9|]*\|{cmd}(\|[a-z0-9|]*)?|{cmd}\|[a-z0-9|]*)\)",
                cmd,
            )
        self.assertEqual(top - set(pt.CAPS), set())

    def test_runs_matches_the_queue(self):
        self.assertGreater(len(gpu_free()), 4)
        for name in gpu_free():
            entry = (
                pt.CAPS.get(f"{name}-cloud") or pt.CAPS[name]
            )  # prod ai lora is the cloud one
            self.assertIn(entry[5], ("cpu", "cloud"), name)
        for name, row in pt.CAPS.items():
            if row[5] in ("cpu", "cloud") and name in ai_tools():
                self.assertIn(
                    name,
                    gpu_free(),
                    f"{name} says {row[5]} but prod sends it to the GPU queue",
                )

    def test_fields(self):
        for e in pt.registry():
            self.assertIn(
                e["area"],
                ("video", "image", "audio", "3d", "text", "delivery"),
                e["name"],
            )
            self.assertIn(e["runs"], ("gpu", "cpu", "cloud"), e["name"])
            if e["runs"] == "cloud":  # paid tools say their price
                self.assertTrue(e["cost"], e["name"])
            self.assertTrue(e["cmd"].startswith("prod "), e["name"])
            self.assertNotIn(
                " | ", e["cmd"], e["name"]
            )  # a command to copy, not a choice
            self.assertTrue(e["takes"] and e["makes"], e["name"])
            self.assertTrue(
                set(e["takes"])
                <= {"video", "picture", "sound", "text", "3d", "prompt"},
                e["name"],
            )
            self.assertLess(len(e["does"]), 200, e["name"])

    def test_paid_steps_say_so(self):
        caps = pt.CAPS
        self.assertIn("paid", caps["rmbg"][6])  # CLOUD=1
        self.assertIn("fal.ai", caps["talk"][6])
        self.assertIn("fal.ai", caps["gen"][6])  # LORA= of a cloud LoRA
        self.assertIn("CLOUD=1", caps["edit"][6])
        self.assertIn("LOCAL=0", caps["lora"][6])

    def test_every_tool_has_a_thai_guide(self):
        missing = [e["name"] for e in pt.registry() if not e.get("title")]
        self.assertEqual(missing, [])
        cloud = next(e for e in pt.registry() if e["name"] == "lora-cloud")
        self.assertNotIn(
            "howto", cloud
        )  # lora's guide is the GPU (SDXL) way, not fal.ai's
        self.assertNotIn("settings", cloud)
        self.assertTrue(
            all(
                re.fullmatch(r"[a-z0-9]+", e["howto"])
                for e in pt.registry()
                if "howto" in e
            )
        )  # prod howto takes it

    def test_guides_add_thai_titles_and_settings(self):
        uipop = next(e for e in pt.registry() if e["name"] == "uipop")
        self.assertIn("MOTION", uipop["settings"])
        self.assertEqual(uipop["defaults"]["MOTION"], "lively")
        self.assertTrue(uipop["title"])


class CliTest(unittest.TestCase):
    def run_cli(self, *argv):
        buf = StringIO()
        with redirect_stdout(buf):
            code = pt.main(list(argv))
        return code, buf.getvalue()

    def test_words_narrow_the_list(self):
        code, out = self.run_cli("subtitles")
        self.assertEqual(code, 0)
        self.assertIn("subs", out)
        self.assertNotIn("model3d", out)
        self.assertEqual(self.run_cli("no-such-thing-xyz")[0], 1)

    def test_the_docstring_example_finds_tools(self):
        self.assertEqual(self.run_cli("subtitles", "video")[0], 0)

    def test_json(self):
        code, out = self.run_cli("--json", "cloud")
        rows = json.loads(out)
        self.assertEqual(code, 0)
        self.assertTrue(rows)
        self.assertTrue(
            all(r["runs"] == "cloud" or "cloud" in json.dumps(r).lower() for r in rows)
        )
        self.assertEqual(
            {"i2v", "lipsync", "sfx", "lora-cloud"} - {r["name"] for r in rows}, set()
        )


if __name__ == "__main__":
    unittest.main()
