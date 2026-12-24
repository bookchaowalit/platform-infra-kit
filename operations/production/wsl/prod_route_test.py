"""Tests for prod_route.py and the paid gate in prod_cloud.py (standard library, a stand-in
gateway and a stand-in fal queue on this machine): python3 -m unittest prod_route_test"""

import contextlib
import io
import json
import os
import pathlib
import sys
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest import mock

sys.path.insert(0, str(pathlib.Path(__file__).parent))
import prod_cloud  # noqa: E402
import prod_route as pr  # noqa: E402
import prod_tools  # noqa: E402

WAN = "fal-ai/wan/v2.2-a14b/image-to-video"


def ext(id, model, usd, state="ready", **more):
    return {"id": id, "executor": "external", "provider": "fal", "model": model, "tool": "i2v",
            "state": state, "commercial_use": "yes", "price": {"unit": "second", "usd": usd}, **more}  # fmt: skip


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *_args):
        pass

    def reply(self, code, body):
        data = json.dumps(body).encode()
        self.send_response(code)
        if code == 302:
            self.send_header("Location", "/elsewhere")
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        s = self.server
        s.seen.append(("GET", self.path, None, self.headers.get("Authorization")))
        if self.path.startswith("/fal/"):
            return self.reply(
                200, {"status": "COMPLETED", "video": {"url": "https://x/y"}}
            )
        self.reply(s.code, {"contract": s.contract, "tasks": s.tasks})

    def do_POST(self):
        s = self.server
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        s.seen.append(("POST", self.path, body, self.headers.get("Authorization")))
        if self.path.startswith("/fal/"):
            return self.reply(200, {"request_id": "r1"})
        self.reply(
            s.code, {"contract": s.contract, "task": body["task"], **s.answer(body)}
        )


def yes(body):
    options = {"fal-a": "fal-ai/a", "wan480": WAN, "wan720": WAN}
    return {"status": "selected", "alternatives": [], "skipped": [], "selected": {
        "option": body["option"], "model": options[body["option"]], "executor": "external",
        "estimated_usd": 0.35, "units": 5, "commercial_use": "yes", "tool": "i2v", "settings": {"MODEL": "kling"}}}  # fmt: skip


def no(body):
    return {"status": "no_option", "selected": None, "alternatives": [],
            "skipped": [{"option": body["option"], "reason": "over_max_usd"}]}  # fmt: skip


class RouteTest(unittest.TestCase):
    def setUp(self):
        self.srv = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.srv.seen, self.srv.code, self.srv.contract = [], 200, pr.CONTRACT
        self.srv.answer = yes
        self.srv.tasks = [{"task": "image_to_video", "label": "x", "options": [
            ext("fal-a", "fal-ai/a", 0.07),
            ext("wan480", WAN, 0.04, settings={"MODEL": "wan480"}), ext("wan720", WAN, 0.08, settings={"MODEL": "wan"})]}]  # fmt: skip
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        self.addCleanup(self.srv.server_close)
        self.addCleanup(self.srv.shutdown)
        self.url = f"http://127.0.0.1:{self.srv.server_port}"
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = pathlib.Path(tmp.name)
        key = self.tmp / "fal.env"
        key.write_text("FAL_KEY=made-up\n")
        env = {
            "PROD_GATEWAY_URL": self.url,
            pr.TOKEN: "made-up-token",
            "PRIVACY": "internal",
        }
        for p in (
            mock.patch.dict(os.environ, env),
            mock.patch.object(prod_cloud, "KEY_FILE", key),
            mock.patch.object(prod_cloud, "LEDGER", self.tmp / "cloud.tsv"),
            mock.patch.object(prod_cloud, "QUEUE", self.url + "/fal"),
            mock.patch.object(pr, "SWITCH", self.tmp / "route.env"),
        ):
            p.start()
            self.addCleanup(p.stop)
        for name in ("PROD_ROUTE", "CLOUD_MAX", "COMMERCIAL"):
            os.environ.pop(name, None)  # patch.dict puts them back

    def fal(self):
        return [s for s in self.srv.seen if s[1].startswith("/fal/")]

    def cloud(self, *args, **kw):
        with contextlib.redirect_stdout(io.StringIO()), prod_cloud.Cloud() as c:
            return c.run(*args, **{"units": 5, **kw})

    def refused(self, words, *args, **kw):
        with self.assertRaises(SystemExit) as e:
            self.cloud(*(args or ("fal-ai/a", {}, 0.35, "x")), **kw)
        self.assertIn(words, str(e.exception))
        self.assertEqual(self.fal(), [])  # nothing reached fal
        self.assertFalse((self.tmp / "cloud.tsv").exists())

    def test_allowed_call_goes_out_once_with_the_right_question(self):
        self.cloud("fal-ai/a", {"p": 1}, 0.35, "x")
        body = next(s[2] for s in self.srv.seen if s[1].endswith("/plan"))
        self.assertEqual((body["policy"], body["option"]), ("custom", "fal-a"))
        self.assertEqual(body["units"], 5)
        self.assertEqual(body["estimate_usd"], 0.35)  # never less than the tool counted
        self.assertAlmostEqual(body["max_usd"], 2, places=3)
        self.assertEqual(body["privacy_class"], "internal")
        self.assertEqual(len([s for s in self.fal() if s[0] == "POST"]), 1)
        self.assertEqual(len((self.tmp / "cloud.tsv").read_text().splitlines()), 1)

    def test_tokens_go_to_their_own_service_only(self):
        self.cloud("fal-ai/a", {}, 0.35, "x")
        for _, path, _, auth in self.srv.seen:
            self.assertEqual(
                auth,
                "Key made-up" if path.startswith("/fal/") else "Bearer made-up-token",
            )

    def test_a_price_that_varies_is_counted_by_the_tool(self):
        self.srv.tasks[0]["options"][0]["price"]["varies"] = True
        self.cloud("fal-ai/a", {}, 0.35, "x", units=None)
        body = next(s[2] for s in self.srv.seen if s[1].endswith("/plan"))
        self.assertEqual(body["estimate_usd"], 0.35)
        self.assertNotIn("units", body)

    def test_a_fixed_price_needs_the_real_amount(self):
        self.refused("did not say how many", "fal-ai/a", {}, 0.35, "x", units=None)

    def test_an_answer_without_a_price_is_a_no(self):
        for price in (None, "0.35", True, float("nan"), -1):

            def answer(body, price=price):
                a = yes(body)
                a["selected"]["estimated_usd"] = price
                return a

            self.srv.answer = answer
            self.refused("gave no price")

    def test_variant_picks_the_price(self):
        self.cloud(WAN, {}, 0.4, "x", variant="wan480")
        body = next(s[2] for s in self.srv.seen if s[1].endswith("/plan"))
        self.assertEqual(body["option"], "wan480")

    def test_same_model_without_a_variant_is_refused(self):
        self.refused("not in the AI Gateway's list", WAN, {}, 0.4, "x")

    def test_gateway_says_no(self):
        self.srv.answer = no
        self.refused("costs more than MAX allows")

    def test_provider_switched_off(self):
        for o in self.srv.tasks[0]["options"]:
            o["state"] = "disabled"
        self.refused("switched off")

    def test_gateway_down_error_or_strange(self):
        self.srv.code = 503
        self.refused("answered 503")
        self.srv.code, self.srv.contract = 200, "other"
        self.refused("not one this tool knows")
        os.environ["PROD_GATEWAY_URL"] = "http://127.0.0.1:9"
        self.refused("did not answer")

    def test_redirect_and_plain_http_do_not_get_the_token(self):
        self.srv.code = 302
        self.refused("answered 302")
        self.assertNotIn("/elsewhere", [s[1] for s in self.srv.seen])
        os.environ["PROD_GATEWAY_URL"] = "http://example.com"
        self.refused("must be https")

    def test_another_model_or_a_higher_price_is_refused(self):
        def swapped(body):
            a = yes(body)
            a["selected"]["model"] = "fal-ai/other"
            return a

        def dear(body):
            a = yes(body)
            a["selected"]["estimated_usd"] = 9
            return a

        self.srv.answer = swapped
        self.refused("chose another model")
        self.srv.answer = dear
        self.refused("costs more than is left")

    def test_unknown_model(self):
        self.refused("not in the AI Gateway's list", "fal-ai/new", {}, 0.1, "x")

    def test_private_files_stop_before_the_gateway_is_asked(self):
        for value in ("private", "restricted", ""):
            os.environ["PRIVACY"] = value
            self.refused("PRIVACY=internal")
        self.assertEqual(self.srv.seen, [])

    def test_no_file_leaves_before_the_call_is_approved(self):
        share = mock.Mock()
        share.presign.return_value = "https://r2/x"
        with mock.patch.object(prod_cloud, "_share", return_value=share):
            self.srv.answer = no
            with contextlib.redirect_stdout(io.StringIO()), prod_cloud.Cloud() as c:
                with self.assertRaises(SystemExit):
                    c.upload("a.png")
                with self.assertRaises(SystemExit):
                    c.approve("fal-ai/a", 0.35, "x", units=5)
                with self.assertRaises(SystemExit):
                    c.upload("a.png")
            share.rclone.assert_not_called()
            self.srv.answer = yes
            self.srv.seen.clear()
            with contextlib.redirect_stdout(io.StringIO()), prod_cloud.Cloud() as c:
                c.approve("fal-ai/a", 0.35, "x", units=5)
                self.assertEqual(c.upload("a.png"), "https://r2/x")
                c.run("fal-ai/a", {}, 0.35, "x", units=5)
                with self.assertRaises(SystemExit):  # that yes was for one call
                    c.upload("a.png")
        self.assertEqual(len([s for s in self.srv.seen if s[1].endswith("/plan")]), 1)

    def test_the_gateways_higher_price_counts(self):
        os.environ["CLOUD_MAX"] = "0.5"
        with contextlib.redirect_stdout(io.StringIO()), prod_cloud.Cloud() as c:
            c.run("fal-ai/a", {}, 0.07, "x", units=1)
            self.assertEqual(c.spent, 0.35)
            with self.assertRaises(SystemExit):
                c.run("fal-ai/a", {}, 0.07, "x", units=1)
        self.assertEqual(len([s for s in self.fal() if s[0] == "POST"]), 1)
        self.assertIn("\t0.350\t", (self.tmp / "cloud.tsv").read_text())

    def test_a_job_cannot_move_the_gateway(self):
        """prod-run exports job settings but refuses PROD_*; no other name may steer the token."""
        os.environ.pop("PROD_GATEWAY_URL")
        with mock.patch.dict(os.environ, {"AI_GATEWAY_URL": self.url}):
            self.assertEqual(pr.base_url(), pr.GATEWAY)
        run = (pathlib.Path(__file__).parent / "prod-run").read_text(encoding="utf-8")
        self.assertIn("|PROD_*) echo", run)

    def test_off_switch_is_the_old_way(self):
        os.environ["PROD_ROUTE"] = "off"
        os.environ["PRIVACY"] = ""
        self.cloud("fal-ai/a", {}, 0.35, "x")
        os.environ["PROD_ROUTE"] = ""
        pr.SWITCH.write_text("PROD_ROUTE=off\n")
        self.cloud("fal-ai/a", {}, 0.35, "x")
        self.assertTrue(all(s[1].startswith("/fal/") for s in self.srv.seen))
        os.environ["CLOUD_MAX"] = "0.1"  # still the limit
        self.srv.seen.clear()
        with self.assertRaises(SystemExit):
            self.cloud("fal-ai/a", {}, 0.35, "x")
        self.assertEqual(self.srv.seen, [])

    def test_installed_needs_every_path(self):
        self.assertEqual(pr.installed(self.tmp), [])
        model = self.tmp / ".cache/prod/models/f5-tts-thai/model_1000000.pt"
        model.parent.mkdir(parents=True)
        model.touch()
        self.assertEqual(pr.installed(self.tmp), [])
        python = self.tmp / ".local/share/prod/tts-venv/bin/python"
        python.parent.mkdir(parents=True)
        python.touch()
        self.assertEqual(pr.installed(self.tmp), ["local-f5-tts-thai"])

    def test_cli_names_the_command(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            pr.cli(["image_to_video", "OPTION=fal-a", "MAX=1", "PRIVACY=internal"])
        self.assertIn(prod_tools.CAPS["i2v"][0], out.getvalue())
        self.assertIn(
            "MODEL=kling SECONDS=5 PRIVACY=internal CLOUD_MAX=1\n", out.getvalue()
        )
        with contextlib.redirect_stdout(out):
            pr.cli(
                [
                    "image_to_video",
                    "OPTION=fal-a",
                    "MAX=1",
                    "PRIVACY=public",
                    "UNITS=10",
                    "COMMERCIAL=1",
                ]
            )
        self.assertIn(
            "SECONDS=10 PRIVACY=public CLOUD_MAX=1 COMMERCIAL=1", out.getvalue()
        )
        self.srv.answer = no
        with contextlib.redirect_stdout(out), self.assertRaises(SystemExit):
            pr.cli(["image_to_video", "OPTION=fal-a"])
        self.assertIn("costs more than MAX allows", out.getvalue())

    def test_cli_refuses_what_it_does_not_know(self):
        for bad in (
            ["x", "POLICY=free"],
            ["x", "UNITS=many"],
            ["x", "OPTION=a", "POLICY=economy"],
        ):
            with self.assertRaises(SystemExit):
                pr.cli(bad)
        self.assertEqual(self.srv.seen, [])

    def test_local_tools_never_import_the_gate(self):
        """Work on this machine must not depend on the gateway."""
        here = pathlib.Path(__file__).parent
        users = {
            p.name
            for p in here.glob("prod_*.py")
            if "prod_route" in p.read_text(encoding="utf-8")
        }
        self.assertEqual(
            users - {"prod_route.py", "prod_route_test.py"},
            {"prod_cloud.py", "prod_ai.py"},
        )


if __name__ == "__main__":
    unittest.main()
