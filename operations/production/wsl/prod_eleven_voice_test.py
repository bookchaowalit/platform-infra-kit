"""Tests of the Eleven voice against a pretend ElevenLabs on this machine; no key and no network."""

import contextlib
import http.server
import io
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest
from unittest import mock

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import prod_eleven_voice as ev
import prod_factory
import prod_rights
import prod_tts

TONE = "sine=frequency=300:sample_rate=44100:duration=2"
PLAN = {
    "tier": "free",
    "character_count": 100,
    "character_limit": 10000,
    "next_character_count_reset_unix": 1801363734,
}


class Eleven(http.server.BaseHTTPRequestHandler):
    asked, refuse, plan, mp3 = [], [], {}, b""

    def answer(self, code, body):
        self.send_response(code)
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        self.answer(200, json.dumps(Eleven.plan).encode())

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        Eleven.asked.append((self.path, self.headers["xi-api-key"], body))
        self.answer(*(Eleven.refuse.pop(0) if Eleven.refuse else (200, Eleven.mp3)))

    def log_message(self, *_args):
        pass


@unittest.skipUnless(shutil.which("ffmpeg"), "needs ffmpeg")
class ElevenVoiceTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        Eleven.mp3 = subprocess.run(["ffmpeg", "-loglevel", "error", "-f", "lavfi", "-i", TONE, "-f", "mp3", "-"], capture_output=True, check=True).stdout  # fmt: skip

    def setUp(self):
        Eleven.asked, Eleven.refuse, Eleven.plan = [], [], dict(PLAN)
        server = http.server.HTTPServer(("127.0.0.1", 0), Eleven)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        self.home = pathlib.Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(mock.patch.object(pathlib.Path, "home", return_value=self.home))  # fmt: skip
        self.enterContext(mock.patch.object(prod_tts, "VOICES", self.home / "voices"))
        keep = {k: v for k, v in os.environ.items() if k in ("PATH", "LANG")}
        env = {**keep, "ELEVEN_URL": f"http://127.0.0.1:{server.server_port}", "ELEVENLABS_API_KEY": "made-up"}  # fmt: skip
        self.enterContext(mock.patch.dict(os.environ, env, clear=True))
        self.enterContext(mock.patch.object(ev.time, "sleep"))
        self.src, self.out = self.home / "in", self.home / "out"
        self.src.mkdir()
        self.out.mkdir()

    def run_tts(self, **scripts):
        for f in self.src.glob("*"):
            f.unlink()
        for name, text in scripts.items():
            (self.src / f"{name}.txt").write_text(text, "utf-8")
        said = io.StringIO()
        with contextlib.redirect_stdout(said):
            prod_tts.tts(self.src, self.out)
        return said.getvalue()

    def test_every_voice_has_its_number(self):
        self.assertEqual(set(ev.VOICES), set(ev.IDS))
        self.assertEqual(len(set(ev.IDS.values())), len(ev.IDS))

    def test_a_whole_job(self):
        self.run_tts(a1="voice: will\nmood: sad [slow]\nหนึ่งสอง สามสี่", b1="ห้าหก")
        (path, key, body), (_, _, other) = Eleven.asked
        self.assertEqual((path, key), ("/v1/text-to-dialogue?output_format=mp3_44100_128", "made-up"))  # fmt: skip
        self.assertEqual((body["model_id"], body["language_code"]), ("eleven_v4", "th"))
        self.assertEqual(body["inputs"], [{"text": "[sad slow] หนึ่งสอง สามสี่", "voice_id": ev.IDS["Will"]}])  # fmt: skip
        self.assertEqual(other["inputs"], [{"text": "ห้าหก", "voice_id": ev.IDS["Bella"]}])  # fmt: skip
        self.assertNotIn("seed", body)
        srt = (self.out / "a1.srt").read_text("utf-8")
        self.assertIn("หนึ่งสอง สามสี่", srt)
        self.assertRegex(srt, r"--> 00:00:0[12],")
        for f in ("a1.wav", "a1.mp3"):  # the sound itself says which plan read it
            self.assertIn(b"prod voice: eleven free", (self.out / f).read_bytes()[:4096])  # fmt: skip
        self.assertIs(prod_rights.voice_of(self.out), prod_rights.ELEVEN_FREE)
        self.run_tts(a1="voice: will\nmood: sad [slow]\nหนึ่งสอง สามสี่")
        self.assertEqual(len(Eleven.asked), 2)  # kept: no letters twice

    def test_on_a_paid_plan_it_is_read_anew(self):
        self.run_tts(a="หนึ่งสอง")
        Eleven.plan["tier"] = "starter"
        self.run_tts(a="หนึ่งสอง")
        self.assertEqual(len(Eleven.asked), 2)
        self.assertIn(b"prod voice: eleven paid", (self.out / "a.wav").read_bytes()[:4096])  # fmt: skip
        self.assertIs(prod_rights.voice_of(self.out), prod_rights.ELEVEN)

    def test_a_job_that_does_not_fit_reads_nothing(self):
        Eleven.plan["character_count"] = 9995
        with self.assertRaisesRegex(SystemExit, "needs 8 letters .* 5 left.*Ask the owner"):  # fmt: skip
            self.run_tts(a="หนึ่ง", b="สอง")
        self.assertEqual((Eleven.asked, list(self.out.iterdir())), ([], []))

    def test_its_own_count_when_the_other_is_late(self):
        self.run_tts(a="x" * 50)
        self.assertEqual(ev.Allowance("made-up").used, 150)  # they still say 100
        Eleven.plan["next_character_count_reset_unix"] += 86400 * 30
        self.assertEqual(ev.Allowance("made-up").used, 100)  # a new month

    def test_an_unknown_allowance_reads_nothing(self):
        Eleven.plan = {"tier": "free"}
        with self.assertRaisesRegex(SystemExit, "nothing was read"):
            self.run_tts(a="หนึ่ง")
        self.assertEqual(Eleven.asked, [])

    def test_refusals(self):
        Eleven.refuse = [(401, b'{"detail": {"status": "quota_exceeded"}}')]
        with self.assertRaisesRegex(SystemExit, "used up. Ask the owner"):
            self.run_tts(a="หนึ่ง")
        Eleven.refuse = [(401, b"no such key made-up")]
        with self.assertRaises(SystemExit) as e:
            self.run_tts(a="หนึ่ง")
        self.assertIn("<key>", str(e.exception))
        self.assertNotIn("made-up", str(e.exception))
        Eleven.asked, Eleven.refuse = [], [(429, b""), (429, b"")]
        self.run_tts(a="หนึ่ง")
        self.assertEqual(len(Eleven.asked), 3)
        Eleven.asked, Eleven.refuse = [], [(502, b"")]
        with self.assertRaisesRegex(SystemExit, "said 502"):
            self.run_tts(a="สาม")
        self.assertEqual(len(Eleven.asked), 1)  # it may have been counted
        with (
            mock.patch.dict(os.environ, {"ELEVEN_URL": "https://example.com"}),
            self.assertRaisesRegex(SystemExit, "tests only"),
        ):
            self.run_tts(a="สอง")

    def test_which_voice_reads(self):
        for name in ("lively", "lily"):
            copied = self.home / "voices" / name
            copied.mkdir(parents=True)
            (copied / "voice.wav").write_bytes(b"x")
        gemini = "voice: Achird\nดี"
        for env, texts, want in (
            ({}, [], "eleven"),
            ({}, [gemini], "gemini"),  # a script from before Eleven
            ({}, [gemini, "voice: Will\nดี"], "eleven"),
            ({"ENGINE": "gemini"}, [], "gemini"),
            ({"VOICE": "bella"}, [], "eleven"),
            ({"VOICE": "leda"}, [], "gemini"),
            ({"VOICE": "lively"}, [], "f5"),
            ({"VOICE": "lily"}, [], "f5"),  # Eleven has a Lily too
            ({"VOICE": "lily", "ENGINE": "eleven"}, [], "eleven"),
        ):
            with self.subTest(env), mock.patch.dict(os.environ, env):
                self.assertEqual(prod_tts.engine(texts), want)
        with self.assertRaisesRegex(SystemExit, "no voice Achird. Eleven has: Bella"):
            self.run_tts(a=gemini, b="voice: Will\nดี")
        self.assertEqual(Eleven.asked, [])

    def test_a_clip_made_with_a_free_voice_is_told(self):
        self.run_tts(a1="หนึ่งสอง")
        inbox, clip = self.home / "inbox/show", self.home / "renders/show/stickman/v001"
        inbox.mkdir(parents=True)
        clip.mkdir(parents=True)
        (clip / "_job.env").write_text("setting=TOOL=stickman\nsetting=PROJECT=show\n")
        renders = self.home / "renders"
        shutil.copy(self.out / "a1.wav", inbox)
        self.assertEqual(prod_rights.voices_in(clip, renders), [])  # it made no clip
        (clip / "show.mp4").write_bytes(b"x")
        made = prod_rights.report(clip, renders)["made_with"][-1]
        self.assertIn("a1.wav", made["model"])
        self.assertTrue(made["licence"].startswith("!"))
        (told,) = prod_rights.voice_warnings(clip, renders)
        self.assertRegex(told, "free plan .*a1.wav")
        Eleven.plan["tier"] = "starter"  # read again, but the clip is still the old one
        self.run_tts(a1="หนึ่งสอง")
        shutil.copy(self.out / "a1.wav", inbox)
        os.utime(clip / "_job.env", (1, 1))
        (told,) = prod_rights.voice_warnings(clip, renders)
        self.assertIn("make the clip again", told)
        os.utime(clip / "_job.env")
        os.utime(inbox / "a1.wav", (1, 1))
        self.assertEqual(prod_rights.voice_warnings(clip, renders), [])

    def test_a_free_voice_inside_a_file_of_another_job_is_told(self):
        renders = self.home / "renders"
        said, post = renders / "show/voiceover/v001", renders / "promo/social/v001"
        for folder, tool, project in ((said, "voiceover", "show"), (post, "social", "promo")):  # fmt: skip
            folder.mkdir(parents=True)
            (folder / "_job.env").write_text(f"setting=TOOL={tool}\nsetting=PROJECT={project}\n")  # fmt: skip
        (said / "_voice.json").write_text('{"engine": "eleven", "plan": "free"}')
        self.assertEqual(len(prod_rights.voice_warnings(said, renders)), 1)
        self.assertEqual(prod_rights.voice_warnings(post, renders), [])
        log = self.home / "used.jsonl"
        row = {"project": "promo", "job": "show/voiceover/v001", "file": "a_vo.mp4", "at": 0}  # fmt: skip
        log.write_text(json.dumps(row) + "\n")
        with mock.patch.dict(os.environ, {"PROD_USED_LOG": str(log)}):
            (told,) = prod_rights.voice_warnings(post, renders)
        self.assertIn("a_vo.mp4", told)
        self.assertEqual(prod_rights.voice_warnings(self.home, renders), [])

    def test_a_factory_keeps_the_stricter_voice(self):
        a, b, c = (self.home / n for n in "abc")
        a.write_text('{"engine": "eleven", "plan": "free"}')
        b.write_text('{"engine": "gemini"}')
        c.write_text('{"engine": "eleven", "plan": "paid"}')
        ranks = [prod_factory.voice_rank(f) for f in (a, b, c)]
        self.assertEqual(ranks, sorted(ranks, reverse=True))


if __name__ == "__main__":
    unittest.main()
