"""Tests of the Gemini voice against a pretend Google on this machine; no key and no network."""

import array
import base64
import http.server
import json
import os
import pathlib
import shutil
import sys
import tempfile
import threading
import unittest
from unittest import mock

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import prod_gemini_voice as gv
import prod_rights
import prod_tts

R = gv.RATE


def speech(*long):
    """Loud stretches of these seconds, 0.3 s of rest between them and silence at both ends."""
    x = array.array("h", [0] * (R // 2))
    for s in long:
        x.extend([6000, -6000] * int(s * R / 2))
        x.extend([0] * int(0.3 * R))
    return x


class Google(http.server.BaseHTTPRequestHandler):
    asked, answers = [], []

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        Google.asked.append((self.headers["x-goog-api-key"], body))
        code, said = Google.answers.pop(0) if Google.answers else (200, None)
        if code == 200 and said is None:
            wav = base64.b64encode(gv.packed(speech(1.0, 1.0))).decode()
            said = {"steps": [{"type": "model_output", "content": [{"type": "audio", "data": wav}]}]}  # fmt: skip
        self.send_response(code)
        if code == 302:
            self.send_header("Location", said)
        self.end_headers()
        self.wfile.write(json.dumps(said).encode())

    def log_message(self, *_args):
        pass


class GeminiVoiceTest(unittest.TestCase):
    def setUp(self):
        Google.asked, Google.answers = [], []
        server = http.server.HTTPServer(("127.0.0.1", 0), Google)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        self.home = pathlib.Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(mock.patch.object(gv.pathlib.Path, "home", return_value=self.home))  # fmt: skip
        self.enterContext(mock.patch.object(prod_tts, "VOICES", self.home / "voices"))
        keep = {k: v for k, v in os.environ.items() if k in ("PATH", "LANG")}
        env = {**keep, "GEMINI_URL": f"http://127.0.0.1:{server.server_port}", "GEMINI_API_KEY": "made-up"}  # fmt: skip
        self.enterContext(mock.patch.dict(os.environ, env, clear=True))
        self.rests = []
        self.enterContext(mock.patch.object(gv.time, "sleep", self.rests.append))

    def ask(self, **more):
        return gv.ask("made-up", "สวัสดี", "Leda", "", sleep=self.rests.append, **more)

    def test_first_lines_say_who_and_how(self):
        said, words = gv.head("Voice: achird\nmood: sad, sighing\nmood: นี่คือคำพูด\n")
        self.assertEqual(said, {"voice": "achird", "mood": "sad, sighing"})
        self.assertEqual(words, "mood: นี่คือคำพูด\n")  # said once is enough
        said, words = gv.head("mood:\r\nvoice:\nประโยคแรก\nประโยคสอง")
        self.assertEqual((said, words), ({"mood": "", "voice": ""}, "ประโยคแรก\nประโยคสอง"))  # fmt: skip
        self.assertEqual(gv.head("สวัสดี voice: x"), ({}, "สวัสดี voice: x"))
        f = pathlib.Path("a.txt")
        self.assertEqual(gv.plan({f: "voice: achird\nดี"}, "Leda", "warm")[f], ("Achird", "warm", "ดี"))  # fmt: skip
        self.assertEqual(gv.plan({f: "ดี"}, "", "")[f][0], "Sulafat")
        for wrong in ("voice: Bob\nดี", "mood: sad\n"):
            with self.assertRaises(gv.Stop):
                gv.plan({f: wrong}, "", "")

    def test_words_are_cut_at_spaces(self):
        self.assertEqual(gv.cut("หนึ่ง สอง\nสาม สี่", 9), ["หนึ่ง สอง", "สาม สี่"])
        long = " ".join(["คำยาว"] * 90)
        parts = gv.cut(long, 100)
        self.assertEqual(" ".join(parts), long)
        self.assertLessEqual(max(map(len, parts)), 100)

    def test_a_subtitle_ends_in_the_pause(self):
        x = gv.trimmed(speech(1.0, 2.0))
        self.assertAlmostEqual(len(x) / R, 3.42, delta=0.05)
        a, b, c = gv.borders(x, ["หนึ่งสองส", "สามสี่ห้าหกเจ็ดแปด"])
        self.assertEqual(a, 0)
        self.assertAlmostEqual(b, 1.21, delta=0.05)
        self.assertAlmostEqual(c, len(x) / R, delta=0.001)
        with self.assertRaises(gv.Stop):
            gv.trimmed(array.array("h", [0] * R))

    def test_what_google_is_asked(self):
        gv.ask("made-up", "ลด 50%", "Leda", "teasing")
        key, body = Google.asked[0]
        self.assertEqual((key, body["model"]), ("made-up", "gemini-3.8-flash-tts"))
        said = body["input"][0]["content"][0]
        self.assertEqual((said["text"], said["annotations"][0]["style"]), ("ลด 50%", "teasing"))  # fmt: skip
        self.assertEqual(body["generation_config"]["speech_config"], [{"voice": "Leda"}])  # fmt: skip

    def test_a_short_wait_and_a_day_that_is_used_up(self):
        Google.answers = [(429, {"error": {"details": [{"retryDelay": "7s"}]}}), (503, {}), (200, None)]  # fmt: skip
        self.assertEqual(self.ask()[:4], b"RIFF")
        self.assertEqual(self.rests, [8, 10])
        Google.asked, Google.answers = [], [(429, {"error": "Requests per day, key made-up"})]  # fmt: skip
        with self.assertRaisesRegex(gv.Stop, "used up"):
            self.ask()
        self.assertEqual(len(Google.asked), 1)  # not asked again

    def test_other_answers_stop_at_once_and_never_show_the_key(self):
        for code in (400, 401, 302):
            Google.asked = []
            Google.answers = [(code, "http://127.0.0.1:1/ made-up")]
            with self.assertRaises(gv.Stop) as e:
                self.ask()
            self.assertNotIn("made-up", str(e.exception))
            self.assertEqual(len(Google.asked), 1)
        Google.answers = [(200, {"steps": []})]
        with self.assertRaisesRegex(gv.Stop, "no sound"):
            self.ask()
        other = mock.patch.dict(os.environ, {"GEMINI_URL": "https://example.com"})
        with other, self.assertRaises(gv.Stop):
            self.ask()

    def test_the_count_of_a_day(self):
        with mock.patch.dict(os.environ, {"GEMINI_DAY": "2"}):
            self.ask()
            self.ask()
            with self.assertRaisesRegex(gv.Stop, "GEMINI_DAY"):
                self.ask()
        self.assertEqual(len(Google.asked), 2)
        self.assertEqual(gv.count(now="2030-01-01"), 0)

    def test_the_same_words_are_asked_for_once(self):
        one = gv.read("made-up", "ดี\n\nมาก", "Leda", "", "", 100)
        two = gv.read("made-up", "ดี\n\nมาก", "Leda", "", "", 100)
        self.assertEqual((one[2], two[2], one[0]), (2, 0, two[0]))
        gv.read("made-up", "ดี", "Leda", "", "2", 100)  # another reading
        self.assertEqual(len(Google.asked), 3)
        (_a, end, _w), (start, _z, _v) = one[1]
        self.assertAlmostEqual(start - end, 0.6, delta=0.01)

    def test_a_key_in_two_lines_is_not_shown(self):
        two = mock.patch.dict(os.environ, {"GEMINI_API_KEY": "made\nup"})
        with two, self.assertRaises(gv.Stop) as e:
            gv.key_or_again()
        self.assertNotIn("made", str(e.exception))

    def test_an_answer_that_is_no_json_is_asked_for_again(self):
        half = mock.Mock(side_effect=[ValueError("half"), b"RIFF"])
        with mock.patch.object(gv, "sound", half):
            self.assertEqual(self.ask(), b"RIFF")
        self.assertEqual(self.rests, [5])

    def test_without_a_key(self):
        del os.environ["GEMINI_API_KEY"]
        with self.assertRaisesRegex(gv.Stop, "GEMINI_API_KEY"):
            gv.key_or_again()
        tool = self.home / ".local/bin/secret"
        tool.parent.mkdir(parents=True)
        tool.write_text(f'#!/bin/sh\necho "$@" > {self.home}/ran\nexit 7\n')
        tool.chmod(0o755)
        with self.assertRaises(SystemExit) as e:
            gv.key_or_again()
        self.assertEqual(e.exception.code, 7)
        self.assertIn("run --from /empire-platform:GEMINI_API_KEY -- ", (self.home / "ran").read_text())  # fmt: skip

    def test_which_voice_reads(self):
        copied = self.home / "voices/lively"
        copied.mkdir(parents=True)
        (copied / "voice.wav").write_bytes(b"x")
        for env, want in (({}, "gemini"), ({"VOICE": "leda"}, "gemini"), ({"VOICE": "lively"}, "f5"), ({"ENGINE": "f5"}, "f5")):  # fmt: skip
            with self.subTest(env), mock.patch.dict(os.environ, env):
                self.assertEqual(prod_tts.engine(), want)
        for env in ({"ENGINE": "x"}, {"VOICE": "Bob"}, {"ENGINE": "gemini", "VOICE": "lively"}):  # fmt: skip
            with self.subTest(env), mock.patch.dict(os.environ, env):
                self.assertRaises(SystemExit, prod_tts.engine)

    @unittest.skipUnless(shutil.which("ffmpeg"), "needs ffmpeg")
    def test_a_whole_job(self):
        src, out = self.home / "in", self.home / "out"
        src.mkdir()
        out.mkdir()
        (src / "a1.txt").write_text("voice: Achird\nmood: sad\nหนึ่งสอง สามสี่", "utf-8")
        with mock.patch.dict(os.environ, {"SPEED": "0.5", "MAXCHARS": "30"}):
            prod_tts.tts(src, out)
        self.assertEqual({p.name for p in out.iterdir()}, {"a1.wav", "a1.mp3", "a1.srt", "_voice.json"})  # fmt: skip
        srt = (out / "a1.srt").read_text("utf-8")
        self.assertIn("หนึ่งสอง สามสี่", srt)
        self.assertNotIn("Achird", srt)
        self.assertIn("--> 00:00:04,", srt)  # half as fast: twice as long
        self.assertEqual(prod_rights.read_by(out), "gemini")
        Google.answers = [(429, {"error": "per day"})]
        (src / "a1.txt").write_text("อีกที", "utf-8")
        with self.assertRaisesRegex(SystemExit, "used up"):
            prod_tts.tts(src, out)

    def test_rights_name_the_voice_that_read(self):
        tts = prod_rights.parts_for("tts", {}, self.home)
        self.assertTrue(tts[0][1].startswith("!"))  # a job from before the note
        (self.home / "_voice.json").write_text('{"engine": "gemini"}')
        for tool in ("tts", "voiceover", "talk"):
            names = [p[0] for p in prod_rights.parts_for(tool, {}, self.home)]
            self.assertIn("Gemini", names[0])
            self.assertFalse(any("F5" in n for n in names))


if __name__ == "__main__":
    unittest.main()
