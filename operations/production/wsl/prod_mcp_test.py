"""Tests for prod-mcp: the MCP handshake, the tool list, and that a post is sent
only as a plan made before, once, within 30 minutes. prod-post and prod-versions
are fakes that log what they were given. The making tools run the real
mac/prod with a fake prod-run. Standard library only.

  python3 operations/production/wsl/prod_mcp_test.py
"""

import importlib.machinery
import importlib.util
import json
import os
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
import unittest.mock

HERE = pathlib.Path(__file__).resolve().parent
SERVER = HERE / "prod-mcp"

FAKE_POST = """#!/usr/bin/env bash
printf '%s\\n' "$*" >> "$LOG"
if [[ " $* " == *" --caption-file - "* ]]; then printf 'caption=%s\\n' "$(cat)" >> "$LOG"; fi
case "$1" in
  channels) echo "Instagram      shop (ig)";;
  list) echo "no posts";;
  bad/social/v001) echo "not possible: Instagram: no file" >&2; exit 1;;
  *) if [[ " $* " == *" --yes "* ]]; then echo "post 12110900abcd: sent"; else echo "plan for $1"; echo "channel: ${SHOWN:-main}"; echo "utm (links of our sites): utm_campaign=in_a_title"; echo "utm (links of our sites): utm_medium=social, utm_campaign=shown_202612"; fi;;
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
            "PROD_MAC_SCRIPT": str(SERVER.parent.parent / "mac/prod"),
            "PROD_JOB_STATE": str(t / "state"),
            "PROD_HERE_BIN": str(SERVER.parent / "prod-here"),
            "PROD_RUNS_TSV": str(t / "runs.tsv"),
            "PROD_MCP_KEPT": str(t / "kept"),
            "PROD_USED_LOG": str(t / "used.jsonl"),
            "PROD_STATUS_BIN": str(t / "prod-status"),
            "PROD_AI_BIN": str(t / "prod-ai"),
            "PROD_SYSTEMCTL": str(t / "systemctl"),
            "HOME": str(t),
        }
        (t / ".local/bin").mkdir(parents=True)
        fakes = {
            ".local/bin/prod-run": 'printf "%s\\n" "$@" > "$HOME/ran"; echo started',
            "prod-status": 'echo "no jobs waiting, scheduled or running"',
            "prod-ai": 'echo "  ! voice: check before paid work"',
            "systemctl": 'echo "$*" >> "$LOG"; [ "$2" != show ] || echo "argv[]=prod-run ai.sh PROJECT=cafe TEST=1 ;"; [ "$2" != list-units ] || while read -r u rest; do [[ "$u" != $3 ]] || echo "$u $rest"; done 2>/dev/null < "$HOME/active" || true',
        }
        for name, body in fakes.items():
            (t / name).write_text(f"#!/usr/bin/env bash\n{body}\n")
            (t / name).chmod(0o755)
        self.home = t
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

    def call(self, tool_name, /, **args):
        r = self.m.handle(
            {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "tools/call",
                "params": {"name": tool_name, "arguments": args},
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
                "prod_run",
                "prod_status",
                "prod_result",
                "prod_cancel",
                "prod_qa",
                "prod_deliver",
                "prod_factories",
                "prod_tools",
                "prod_characters",
                "prod_character_terms",
                "prod_character_save",
                "prod_channels",
                "prod_jobs",
                "prod_post_plan",
                "prod_post_send",
                "prod_post_list",
                "prod_post_stats",
                "prod_post_cancel",
            },
        )

    def test_character_library_over_mcp(self):
        t = pathlib.Path(self.tmp.name)
        run = t / "prod-character"
        run.write_text(
            f'#!/bin/sh\nexec "{sys.executable}" "{HERE / "prod_character.py"}" "$@"\n'
        )
        run.chmod(0o755)
        was, self.m.CHARACTER_BIN = self.m.CHARACTER_BIN, str(run)
        old = os.environ.get("CHARACTER_ROOT")
        os.environ["CHARACTER_ROOT"] = str(t / "characters")
        try:

            def call(name, **a):
                out, bad = self.m.call_tool(name, a)
                return json.loads(out) if not bad else out

            made = call(
                "prod_character_save",
                data={"name": "Dot", "about": "a dot"},
                template="mascot",
            )
            self.assertEqual(
                (made["slug"], made["version"], made["status"]), ("dot", 1, "draft")
            )
            self.assertEqual(
                [
                    c["slug"]
                    for c in call(
                        "prod_characters", words="dot", tags=["species=mascot"]
                    )
                ],
                ["dot"],
            )
            got = call(
                "prod_character_save", who="dot", data={"goals": ["x"]}, if_version=1
            )
            self.assertEqual(got["version"], 2)
            self.assertIn(
                "a person",
                call(
                    "prod_character_save",
                    who="dot",
                    data={"rights": {"commercial": "yes"}},
                    if_version=2,
                ),
            )
            self.assertIn(
                "read it again",
                call(
                    "prod_character_save",
                    who="dot",
                    data={"goals": ["y"]},
                    if_version=1,
                ),
            )
            self.assertEqual(
                len(call("prod_characters", who="dot")["progress"]["steps"]), 13
            )
            self.assertIn("robot", call("prod_character_terms", of="species")["terms"])
            for name, a in (
                ("prod_characters", {"who": "--yes"}),
                ("prod_character_save", {"data": {"x": 1}, "who": "dot"}),
                ("prod_characters", {"tags": ["--all"]}),
                ("prod_character_save", {"data": []}),
            ):
                with self.subTest(a=a), self.assertRaises(self.m.Refused):
                    self.m.call_tool(name, a)
        finally:
            self.m.CHARACTER_BIN = was
            os.environ.pop("CHARACTER_ROOT") if old is None else os.environ.update(
                CHARACTER_ROOT=old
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
            sent,
            [
                "etsy-launch/social/v002 --to ig,fb --now --caption-file - --campaign shown_202612 --channel main --yes"
            ],
        )
        self.assertEqual(self.logged().count("caption=Shop open"), 2)
        text, err = self.call("prod_post_send", plan_id=pid)
        self.assertTrue(err)
        self.assertIn("no such plan", text)

    def test_utm_options_reach_the_plan_and_the_send(self):
        text, err = self.call(
            "prod_post_plan",
            job="etsy-launch",
            to="ig",
            caption="Shop open https://bookchaowalit.com/a",
            campaign="spring-sale",
            utm_content="reel1",
            now=True,
        )
        self.assertFalse(err)
        pid = text.split("plan_id: ")[1].split()[0]
        self.call("prod_post_send", plan_id=pid)
        sent = [l for l in self.logged().splitlines() if "--yes" in l]
        self.assertEqual(
            sent,
            [
                "etsy-launch/social/v002 --to ig --campaign spring-sale --utm-content reel1 --now --caption-file - --channel main --yes"
            ],
        )
        text, err = self.call(
            "prod_post_plan", job="etsy-launch", caption="Hi", no_utm=True
        )
        self.assertFalse(err)
        self.assertIn("--no-utm", self.logged())

    def test_a_plan_is_sent_on_the_channel_it_showed(self):
        with unittest.mock.patch.dict(os.environ, SHOWN="ghost"):
            out, _ = self.m.tool_plan({"job": "etsy-launch", "now": True})
        pid = re.search(r"plan_id: ([0-9a-f]{16})", out)[1]
        self.m.tool_send({"plan_id": pid})  # the project may be tied elsewhere by now
        self.assertIn("--channel ghost", self.log.read_text().splitlines()[-1])
        argv, _ = self.m.post_argv(
            {"job": "etsy-launch", "channel": "ghost"}, "etsy-launch/social/v002"
        )
        self.assertEqual(argv, ["etsy-launch/social/v002", "--channel", "ghost"])

    def test_a_plan_sends_the_campaign_name_it_showed(self):
        text, _ = self.call("prod_post_plan", job="etsy-launch", to="ig", now=True)
        self.call("prod_post_send", plan_id=text.split("plan_id: ")[1].split()[0])
        sent = [line for line in self.logged().splitlines() if "--yes" in line]
        self.assertIn("--campaign shown_202612", sent[0])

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


class Making(Base):
    def ran(self):
        f = self.home / "ran"
        return f.read_text().splitlines() if f.exists() else None

    def test_prompt_with_shell_characters_arrives_as_one_word(self):
        prompt = "ร้านกาแฟ $(touch pwned) 'a' \"b\"; echo x"
        text, err = self.call(
            "prod_run",
            project="Cafe_1",
            tool="gen",
            prompt=prompt,
            settings={"COUNT": 2},
            when="night",
        )
        self.assertFalse(err, text)
        self.assertIn("job: cafe-1/gen", text)
        ran = self.ran()
        self.assertEqual(ran[1:4], ["cafe-1/gen", "TOOL=gen", "PROJECT=Cafe_1"])
        for want in (
            f"PROMPT={prompt}",
            "COUNT=2",
            "CLOUD_MAX=0.0001",
            "--night",
            "--detach",
        ):
            self.assertIn(want, ran)
        self.assertFalse(list(self.home.rglob("pwned")))

    def test_ai_tool_with_text_files_and_the_old_file_kept(self):
        self.assertFalse(
            self.call("prod_run", project="cafe", tool="menu", files={"menu.txt": "a"})[
                1
            ]
        )
        text, err = self.call(
            "prod_run", project="cafe", tool="menu", files={"menu.txt": "b"}
        )
        self.assertFalse(err, text)
        self.assertIn("TOOL=menu", self.ran())
        self.assertIn("GPU=0", self.ran())
        self.assertEqual((self.home / "art/inbox/cafe/menu.txt").read_text(), "b")
        self.assertEqual(
            [p.read_text() for p in (self.home / "kept/cafe").iterdir()], ["a"]
        )

    def test_factory_and_job_name(self):
        (self.home / "art/inbox/shoes").mkdir(parents=True)
        text, err = self.call(
            "prod_run",
            project="shoes",
            factory="ad",
            name="sale",
            settings={"TITLE": "ลด 50%"},
        )
        self.assertFalse(err, text)
        self.assertEqual(
            self.ran()[1:5],
            ["shoes/sale", "TOOL=factory", "PROJECT=shoes", "FACTORY=ad"],
        )
        self.assertIn("TITLE=ลด 50%", self.ran())

    def test_a_project_without_files_is_an_error(self):
        text, err = self.call("prod_run", project="nothing", tool="layout")
        self.assertTrue(err)
        self.assertIn("prod push", text)
        self.assertIsNone(self.ran())

    @unittest.skipUnless(shutil.which("rsync"), "rsync")
    def test_tts_reads_the_given_script(self):
        text, err = self.call(
            "prod_run", project="talk1", tool="tts", files={"s.txt": "สวัสดี"}
        )
        self.assertFalse(err, text)
        self.assertIn("TXTFILES=s.txt", self.ran())
        self.assertEqual((self.home / "art/inbox/talk1/s.txt").read_text(), "สวัสดี")

    def test_paid_and_unsafe_calls_are_refused_and_write_nothing(self):
        ok = {"project": "p", "tool": "gen", "prompt": "x"}
        for change in (
            {"tool": "i2v"},
            {"tool": "lipsync"},
            {"tool": "talk"},
            {"tool": "lora-cloud"},
            {"tool": "run"},
            {"tool": "nope"},
            {"factory": "ad"},
            {"project": ".."},
            {"project": "a;b"},
            {"prompt": "--first"},
            {"prompt": "GPU=0"},
            {"settings": {"CLOUD": 1}},
            {"settings": {"RMBG_CLOUD": 1}},
            {"settings": {"CLOUD_MAX": 9}},
            {"settings": {"LOCAL": 0}},
            {"settings": {"BASH_ENV": "x.txt"}},
            {"settings": {"PYTHONPATH": "x"}},
            {"settings": {"BG": "/etc/passwd"}},
            {"settings": {"BG": "~/.ssh/id"}},
            {"settings": {"BG": "../other/a.png"}},
            {"settings": {"A": "x\ny"}},
            {"files": {"../x.txt": "a"}},
            {"files": {"x.sh": "a"}},
            {"when": "25:00"},
            {"tool": "layout", "prompt": "", "name": "v002"},
            {"tool": "layout", "prompt": "", "name": "a..b"},
            {"extra": 1},
        ):
            args = {**ok, "files": {"note.txt": "n"}, **change}
            self.assertTrue(self.call("prod_run", **args)[1], change)
        self.assertIsNone(self.ran())
        self.assertFalse((self.home / "art/inbox").exists())

    def test_result_lists_reads_and_stays_in_the_job(self):
        d = self.home / "art/renders/cafe/social/v002"
        d.mkdir(parents=True)
        (d / "post.txt").write_text("hello")
        (d / "_job.log").write_text("x")
        (self.home / "secret.txt").write_text("no")
        (d / "link.txt").symlink_to(self.home / "secret.txt")
        (self.home / "runs.tsv").write_text(
            "t\tcafe/social/v002\tcafe\t12\t1\t0\tsocial\n"
        )
        text, err = self.call("prod_result", job="cafe/social")
        self.assertFalse(err, text)
        for want in ("done in 12s", "post.txt", "check before paid work"):
            self.assertIn(want, text)
        self.assertNotIn("_job.log", text)
        self.assertEqual(
            self.call("prod_result", job="cafe/social", file="post.txt"),
            ("hello", False),
        )
        for bad in ("../../../../secret.txt", "link.txt", "/etc/passwd"):
            self.assertTrue(
                self.call("prod_result", job="cafe/social", file=bad)[1], bad
            )
        self.assertTrue(self.call("prod_result", job="../x")[1])

    def test_use_takes_a_finished_jobs_file(self):
        d = self.home / "art/renders/pics/social/v002"
        d.mkdir(parents=True)
        (d / "cup.png").write_bytes(b"png")
        (d / "run.sh").write_text("x")
        (d / "link.png").symlink_to("/etc/passwd")
        cup = {"job": "pics/social", "file": "cup.png"}
        args = {"project": "cafe", "tool": "layout"}
        self.assertTrue(
            self.call("prod_run", **args, use=[cup])[1]
        )  # no end recorded yet
        runs = self.home / "runs.tsv"
        runs.write_text("t\tpics/social/v002\tpics\t3\t1\t1\tsocial\n")
        self.assertTrue(self.call("prod_run", **args, use=[cup])[1])  # it failed
        runs.write_text("t\tpics/social/v002\tpics\t3\t1\t0\tsocial\n")
        for bad in (
            "cup.png",
            [{"job": "pics/social"}],
            [{**cup, "file": "../../../../runs.tsv"}],
            [{**cup, "file": "link.png"}],
            [{**cup, "file": "run.sh"}],
            [{**cup, "as": "../x.png"}],
            [{**cup, "as": "cup.txt"}],
            [cup, cup],
            [{**cup, "x": 1}],
        ):
            self.assertTrue(self.call("prod_run", **args, use=bad)[1], bad)
        self.assertFalse((self.home / "art/inbox").exists())
        self.assertIsNone(self.ran())
        text, err = self.call("prod_run", **args, use=[{**cup, "as": "01.png"}])
        self.assertFalse(err, text)
        inbox = self.home / "art/inbox/cafe"
        self.assertEqual((inbox / "01.png").read_bytes(), b"png")
        row = json.loads((self.home / "used.jsonl").read_text())
        self.assertEqual(
            (row["project"], row["file"], row["job"]),
            ("cafe", "01.png", "pics/social/v002"),
        )
        self.assertEqual([p.name for p in inbox.iterdir()], ["01.png"])
        (inbox / "cup.png").write_bytes(b"the owner's")
        self.assertTrue(self.call("prod_run", **args, use=[cup])[1])
        self.assertEqual((inbox / "cup.png").read_bytes(), b"the owner's")
        with self.assertRaises(self.m.Refused):  # it came after the check
            self.m.copy_used("cafe", {"cup.png": str(d / "cup.png")})
        self.assertEqual((inbox / "cup.png").read_bytes(), b"the owner's")
        self.assertEqual(sorted(p.name for p in inbox.iterdir()), ["01.png", "cup.png"])
        (inbox.parent / "linked").symlink_to(inbox)
        self.assertTrue(
            self.call(
                "prod_run",
                project="linked",
                tool="layout",
                use=[{**cup, "as": "9.png"}],
            )[1]
        )
        self.assertFalse((inbox / "9.png").exists())
        away = self.home / "away"
        away.mkdir()
        (away / "cup.png").write_bytes(b"other")
        (d.parent / "v003").symlink_to(away)
        dated = {"job": "2026-12-24/cup", "file": "cup.png", "as": "7.png"}
        self.assertTrue(self.call("prod_run", **args, use=[dated])[1])
        runs.write_text(
            runs.read_text() + "t\tpics/social/v003\tpics\t3\t1\t0\tsocial\n"
        )
        self.assertTrue(
            self.call(
                "prod_run",
                **args,
                use=[{"job": "pics/social/v003", "file": "cup.png", "as": "8.png"}],
            )[1]
        )
        (self.home / "active").write_text(
            "prod-cafe--menu.service loaded active running x\n"
        )
        self.assertTrue(self.call("prod_run", **args, use=[{**cup, "as": "02.png"}])[1])
        self.assertFalse((inbox / "02.png").exists())

    def test_qa_and_deliver(self):
        ai = self.home / "prod-ai"
        ai.write_text(
            '#!/usr/bin/env bash\nprintf "%s|" "$@" >> "$LOG"\n'
            'if [ "$1" = qa ]; then echo "cafe: BLOCKED"; exit 1; fi\n'
            '[ "$2" != bad ] || { echo "not delivered" >&2; exit 1; }\necho "ZIP /x.zip"\n'
        )
        self.assertEqual(
            self.call("prod_qa", job="cafe/social"), ("cafe: BLOCKED", False)
        )
        self.assertIn("qa|cafe/social/v002|", self.logged())
        text, err = self.call("prod_deliver", job="cafe", client="--force")
        self.assertFalse(err, text)
        self.assertIn("deliver|cafe|--client=--force|", self.logged())
        self.assertIn("Nothing was sent", text)
        self.assertTrue(self.call("prod_deliver", job="bad")[1])
        for bad in (
            {"job": "--force"},
            {"job": "../x"},
            {},
            {"job": "cafe", "force": True},
        ):
            self.assertTrue(self.call("prod_deliver", **bad)[1], bad)
            self.assertTrue(self.call("prod_qa", **bad)[1], bad)

    def test_status_says_failed(self):
        (self.home / "runs.tsv").write_text(
            "t\tcafe/social/v002\tcafe\t3\t1\t1\tsocial\n"
        )
        text, err = self.call("prod_status", job="cafe/social")
        self.assertFalse(err, text)
        self.assertIn("failed (exit 1)", text)
        d = self.home / "art/renders/cafe/social/v002"
        d.mkdir(parents=True)
        (d / "_job.log").write_text("no logo")
        self.assertIn("no logo", self.call("prod_result", job="cafe/social")[0])
        self.assertIn("no jobs", self.call("prod_status")[0])

    def test_cancel_stops_only_a_live_job(self):
        self.assertTrue(self.call("prod_cancel", job="cafe/gen")[1])
        self.assertNotIn("stop", self.logged())
        (self.home / "active").write_text(
            "prod-cafe--gen.service loaded active running x\n"
        )
        self.assertFalse(self.call("prod_cancel", job="cafe/gen")[1])
        self.assertIn("--user stop prod-cafe--gen.service", self.logged())
        for bad in ("--all", "post-stats", "cafe"):
            self.assertTrue(self.call("prod_cancel", job=bad)[1], bad)

    def test_files_of_a_waiting_job_do_not_change(self):
        self.assertFalse(
            self.call("prod_run", project="cafe", tool="menu", files={"menu.txt": "a"})[
                1
            ]
        )
        (self.home / "ran").unlink()
        (self.home / "active").write_text(
            "prod-cafe--menu.service loaded active running x\n"
        )
        self.assertTrue(
            self.call("prod_run", project="cafe", tool="video", files={"new.txt": "x"})[
                1
            ]
        )
        self.assertFalse((self.home / "art/inbox/cafe/new.txt").exists())
        # a job named for a client that reads this project counts, one of another project does not
        (self.home / "active").write_text(
            "prod-client--article.service loaded active running x\n"
        )
        self.assertTrue(
            self.call("prod_run", project="cafe", tool="menu", files={"menu.txt": "b"})[
                1
            ]
        )
        self.assertIsNone(self.ran())
        self.assertFalse(
            self.call("prod_run", project="caf", tool="menu", files={"menu.txt": "b"})[
                1
            ]
        )
        (self.home / "ran").unlink()
        (self.home / "active").write_text(
            "prod-cafe--menu.service loaded active running x\n"
        )
        for tool in ("menu", "slides"):
            self.assertTrue(
                self.call(
                    "prod_run", project="cafe", tool=tool, files={"menu.txt": "b"}
                )[1]
            )
        self.assertEqual((self.home / "art/inbox/cafe/menu.txt").read_text(), "a")
        self.assertIsNone(self.ran())

    @unittest.skipUnless(os.path.isdir("/proc/self"), "/proc")
    def test_job_started_in_a_terminal_counts(self):
        state = self.home / "state"
        state.mkdir()
        p = subprocess.Popen(
            ["sh", "-c", "sleep 5; :", "prod-run", "PROJECT=old", "PROJECT=cafe"]
        )
        self.addCleanup(p.wait)
        self.addCleanup(p.kill)
        for key, args in (
            ("cafe--gen", {"tool": "gen"}),
            ("client--article", {"tool": "video"}),
        ):
            (state / key).write_text(f"pid={p.pid}\n")
            args = {"project": "cafe", "files": {"prompts.txt": "x"}, **args}
            self.assertTrue(self.call("prod_run", **args)[1], key)
            self.assertFalse((self.home / "art/inbox/cafe").exists())
            (state / key).unlink()
        (state / "cafe--gen").write_text(f"pid={os.getpid()}\n")  # not a prod-run
        text, err = self.call("prod_run", project="cafe", tool="gen", prompt="x")
        self.assertFalse(err, text)

    def test_small_things_codex_found(self):
        self.assertTrue(self.call("prod_run", project="shop", factory="list")[1])
        self.assertTrue(self.call("prod_result", job="cafe/social", file="a\0b")[1])
        text, err = self.call(
            "prod_run", project="shop", tool="gen", files={"prompts.txt": "a cat"}
        )
        self.assertFalse(err, text)
        d = self.home / "art/renders/shop/spring_sale/v001"
        d.mkdir(parents=True)
        (d / "_job.log").write_text("this one")
        self.assertIn(
            "this one", self.call("prod_status", job="shop/spring_sale/v001")[0]
        )


if __name__ == "__main__":
    unittest.main()
