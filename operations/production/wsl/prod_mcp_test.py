"""Tests for prod-mcp: the MCP handshake, the tool list, and that a post is sent
only as a plan made before, once, within 30 minutes. prod-post and prod-versions
are fakes that log what they were given. Standard library only.

  python3 operations/production/wsl/prod_mcp_test.py
"""

import importlib.machinery
import importlib.util
import json
import os
import pathlib
import subprocess
import sys
import tempfile
import time
import unittest

HERE = pathlib.Path(__file__).resolve().parent
SERVER = HERE / "prod-mcp"

FAKE_POST = """#!/usr/bin/env bash
printf '%s\\n' "$*" >> "$LOG"
if [[ " $* " == *" --caption-file - "* ]]; then printf 'caption=%s\\n' "$(cat)" >> "$LOG"; fi
case "$1" in
  channels) echo "Instagram      shop (ig)";;
  list) echo "no posts";;
  bad/social/v001) echo "not possible: Instagram: no file" >&2; exit 1;;
  *) if [[ " $* " == *" --yes "* ]]; then echo "post 12110900abcd: sent"; else echo "plan for $1"; fi;;
esac
"""
FAKE_VERSIONS = """#!/usr/bin/env bash
case "$2" in
  */social) echo "$2/v002";;
  */v[0-9][0-9][0-9]) echo "$2";;
  *) echo "no job $2 on WSL" >&2; exit 1;;
esac
"""


def load():
    loader = importlib.machinery.SourceFileLoader("prod_mcp", str(SERVER))
    spec = importlib.util.spec_from_loader("prod_mcp", loader)
    mod = importlib.util.module_from_spec(spec)
    loader.exec_module(mod)
    return mod


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        t = pathlib.Path(self.tmp.name)
        self.log = t / "log"
        for name, body in (("prod-post", FAKE_POST), ("prod-versions", FAKE_VERSIONS)):
            (t / name).write_text(body)
            (t / name).chmod(0o755)
        self.env = {
            "PROD_POST_BIN": str(t / "prod-post"),
            "PROD_VERSIONS_BIN": str(t / "prod-versions"),
            "PROD_MCP_STATE": str(t / "plans"),
            "PROD_ROOT": str(t / "art"),
            "LOG": str(self.log),
            "PROD_TOOLS_PY": str(SERVER.parent / "prod_tools.py"),
            "PROD_FACTORY_PY": str(SERVER.parent / "prod_factory.py"),
        }
        self.old = {k: os.environ.get(k) for k in self.env}
        os.environ.update(self.env)
        self.m = load()

    def tearDown(self):
        for k, v in self.old.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        self.tmp.cleanup()

    def call(self, name, **args):
        r = self.m.handle(
            {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "tools/call",
                "params": {"name": name, "arguments": args},
            }
        )
        res = r["result"]
        return res["content"][0]["text"], res["isError"]

    def logged(self):
        return self.log.read_text() if self.log.exists() else ""


class Protocol(Base):
    def test_initialize_echoes_version_and_gives_instructions(self):
        r = self.m.handle(
            {
                "jsonrpc": "2.0",
                "id": 0,
                "method": "initialize",
                "params": {"protocolVersion": "2025-03-26"},
            }
        )
        self.assertEqual(r["result"]["protocolVersion"], "2025-03-26")
        self.assertIn("owner", r["result"]["instructions"])

    def test_notification_gets_no_reply_and_unknown_method_an_error(self):
        self.assertIsNone(
            self.m.handle({"jsonrpc": "2.0", "method": "notifications/initialized"})
        )
        r = self.m.handle({"jsonrpc": "2.0", "id": 3, "method": "nope"})
        self.assertEqual(r["error"]["code"], -32601)

    def test_tool_list_names(self):
        r = self.m.handle({"jsonrpc": "2.0", "id": 2, "method": "tools/list"})
        names = {t["name"] for t in r["result"]["tools"]}
        self.assertEqual(
            names,
            {
                "prod_factories",
                "prod_tools",
                "prod_channels",
                "prod_jobs",
                "prod_post_plan",
                "prod_post_send",
                "prod_post_list",
                "prod_post_stats",
                "prod_post_cancel",
            },
        )

    def test_stdio_round_trip(self):
        msgs = [
            {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}},
            {"jsonrpc": "2.0", "method": "notifications/initialized"},
            {
                "jsonrpc": "2.0",
                "id": 2,
                "method": "tools/call",
                "params": {"name": "prod_channels", "arguments": {}},
            },
        ]
        p = subprocess.run(
            [sys.executable, str(SERVER)],
            input="\n".join(map(json.dumps, msgs)) + "\n",
            capture_output=True,
            text=True,
            env={**os.environ, **self.env},
            timeout=30,
            check=False,
        )
        replies = [json.loads(line) for line in p.stdout.splitlines()]
        self.assertEqual([r["id"] for r in replies], [1, 2])
        self.assertIn("Instagram", replies[1]["result"]["content"][0]["text"])


class Posting(Base):
    def test_plan_without_time_sends_nothing_and_gives_no_plan_id(self):
        text, err = self.call("prod_post_plan", job="etsy_launch", caption="Hi")
        self.assertFalse(err)
        self.assertNotIn("plan_id", text)
        self.assertIn("etsy-launch/social/v002 --caption-file -", self.logged())
        self.assertIn("caption=Hi", self.logged())
        self.assertNotIn("--yes", self.logged())

    def test_plan_then_send_sends_the_same_post_once(self):
        text, err = self.call(
            "prod_post_plan",
            job="etsy-launch",
            to="ig,fb",
            caption="Shop open",
            now=True,
        )
        self.assertFalse(err)
        pid = text.split("plan_id: ")[1].split()[0]
        text, err = self.call("prod_post_send", plan_id=pid)
        self.assertFalse(err, text)
        self.assertIn("sent", text)
        sent = [l for l in self.logged().splitlines() if "--yes" in l]
        self.assertEqual(
            sent, ["etsy-launch/social/v002 --to ig,fb --now --caption-file - --yes"]
        )
        self.assertEqual(self.logged().count("caption=Shop open"), 2)
        text, err = self.call("prod_post_send", plan_id=pid)
        self.assertTrue(err)
        self.assertIn("no such plan", text)

    def test_old_plan_is_refused(self):
        text, _ = self.call("prod_post_plan", job="etsy-launch", at="2026-12-12 19:00")
        pid = text.split("plan_id: ")[1].split()[0]
        path = pathlib.Path(self.env["PROD_MCP_STATE"]) / f"{pid}.json"
        plan = json.loads(path.read_text())
        plan["made"] = time.time() - 31 * 60
        path.write_text(json.dumps(plan))
        text, err = self.call("prod_post_send", plan_id=pid)
        self.assertTrue(err)
        self.assertNotIn("--yes", self.logged())

    def test_failed_plan_gives_no_plan_id(self):
        text, err = self.call("prod_post_plan", job="bad/social/v001", now=True)
        self.assertTrue(err)
        self.assertNotIn("plan_id", text)

    def test_bad_input_is_refused_before_prod_post_runs(self):
        for args in (
            {"job": "x;rm -rf ~"},
            {"job": "a", "to": "myspace"},
            {"job": "a", "now": True, "at": "2026-12-12 10:00"},
            {"job": "a", "caption": "x", "posttext": "a/posttext"},
            {"job": "a", "now": "yes"},
            {"job": "a", "token": "x"},
        ):
            _text, err = self.call("prod_post_plan", **args)
            self.assertTrue(err, args)
        self.assertEqual(self.logged(), "")
        for pid in ("../../etc/passwd", "zz"):
            self.assertTrue(self.call("prod_post_send", plan_id=pid)[1])
        self.assertTrue(self.call("prod_post_cancel", post_id="--yes")[1])
        self.assertTrue(self.call("prod_post_list", days=0)[1])


class Tools(Base):
    def test_tool_list_as_json(self):
        import json

        text, err = self.call("prod_tools", words="uipop")
        self.assertFalse(err, text)
        rows = json.loads(text)
        self.assertEqual([r["name"] for r in rows], ["uipop"])
        self.assertTrue(rows[0]["cmd"].startswith("prod ai uipop"))
        self.assertEqual(
            json.loads(self.call("prod_tools", words="no-such-thing-xyz")[0]), []
        )

    def test_factories_as_json(self):
        import json

        text, err = self.call("prod_factories")
        self.assertFalse(err, text)
        self.assertIn("short", [r["name"] for r in json.loads(text)])

    def test_bad_words_are_refused(self):
        for words in ("x;rm", r"\$(id)", "a b|c"):
            self.assertTrue(self.call("prod_tools", words=words)[1], words)


class Jobs(Base):
    def test_lists_social_versions_with_post_files(self):
        d = pathlib.Path(self.env["PROD_ROOT"]) / "renders/etsy-launch/social/v001"
        d.mkdir(parents=True)
        for f in ("shop_4x5.jpg", "shop_1x1.jpg", "HOWTO.md"):
            (d / f).write_text("x")
        text, err = self.call("prod_jobs")
        self.assertFalse(err)
        self.assertIn("etsy-launch/social/v001", text)
        self.assertIn("shop_4x5.jpg", text)
        self.assertNotIn("HOWTO", text)
        self.assertIn("no social jobs", self.call("prod_jobs", project="other")[0])


if __name__ == "__main__":
    unittest.main()
