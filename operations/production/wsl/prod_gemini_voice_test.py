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
import prod_voice_cut as pc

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
            x = array.array("h")
            for _line in body["input"][0]["content"]:
                x.extend(speech(1.0, 1.0))
            wav = base64.b64encode(gv.packed(x)).decode()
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
        return gv.ask(
            "made-up", [("สวัสดี", "")], "Leda", sleep=self.rests.append, **more
        )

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
        gv.ask("made-up", [("ลด 50%", "teasing")], "Leda")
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

    def fetched(self, *lines, seed=""):
        return gv.fetch_all("made-up", [("Leda", mood, w) for w, mood in lines], seed)

    def test_the_same_words_are_asked_for_once(self):
        self.assertEqual(self.fetched(("ดี", ""), ("ดี", "")), (1, None))
        self.assertEqual(self.fetched(("ดี", "")), (0, None))
        self.assertEqual(
            self.fetched(("ดี", ""), seed="2"), (1, None)
        )  # another reading
        self.fetched(("มาก", ""))
        x, cues = gv.read("ดี\n\nมาก", "Leda", "", "", 100)
        (_a, end, _w), (start, last, _v) = cues
        self.assertAlmostEqual(start - end, 0.6, delta=0.01)
        self.assertAlmostEqual(last, len(x) / R, delta=0.01)

    def test_lines_of_one_voice_go_out_together(self):
        wanted = [("Leda", "sad", "หนึ่งสองสาม"), ("Kore", "", "ห้าหกเจ็ด"), ("Leda", "", "สี่ห้าหกเจ็ด")]  # fmt: skip
        self.assertEqual(gv.fetch_all("made-up", wanted, ""), (2, None))
        texts = Google.asked[0][1]["input"][0]["content"]
        self.assertEqual([t["text"] for t in texts], ["หนึ่งสองสาม <long pause>", "สี่ห้าหกเจ็ด"])  # fmt: skip
        self.assertEqual(texts[0]["annotations"][0]["style"], "sad")
        self.assertNotIn("annotations", texts[1])
        for (
            voice,
            mood,
            words,
        ) in wanted:  # each has its own sound, without its neighbour's
            x = gv.trimmed(gv.samples(gv.shelf(voice, "", mood, words)))
            self.assertAlmostEqual(len(x) / R, 2.42, delta=0.06)
        self.assertEqual(gv.fetch_all("made-up", wanted, ""), (0, None))
        self.assertEqual(gv.bundles([("a", "", "x" * 700), ("a", "", "y" * 700)], 8)[1][1], [("y" * 700, "")])  # fmt: skip
        with mock.patch.dict(os.environ, {"TOGETHER": "1"}):
            more = [("Leda", "", "แปดเก้า"), ("Leda", "", "สิบ")]
            self.assertEqual(gv.fetch_all("made-up", more, ""), (2, None))

    def test_an_unclear_sound_is_kept_and_not_paid_for_twice(self):
        lines = [("หนึ่ง", ""), ("สองสามสี่", "")]
        with mock.patch.object(gv.cutter, "cut", return_value=None):
            for asked in (1, 0):
                made, stopped = self.fetched(*lines)
                self.assertEqual(made, asked)
                self.assertRegex(str(stopped), "TOGETHER=1")
        self.assertEqual(self.fetched(*lines), (0, None))  # cut after all
        self.assertEqual(len(Google.asked), 1)

    def test_one_unclear_voice_does_not_hold_up_the_others(self):
        wanted = [("Leda", "", "หนึ่ง"), ("Leda", "", "สอง"), ("Kore", "", "สาม")]
        with mock.patch.object(gv.cutter, "cut", return_value=None):
            made, stopped = gv.fetch_all("made-up", wanted, "")
        self.assertEqual(made, 2)
        self.assertRegex(str(stopped), "TOGETHER=1")
        self.assertTrue(gv.shelf("Kore", "", "", "สาม").is_file())

    def test_a_sound_in_several_pieces_is_put_together(self):
        one = base64.b64encode(gv.packed(speech(1.0))).decode()
        plain = base64.b64encode(speech(1.0).tobytes()).decode()
        content = [{"type": "audio", "data": d} for d in (one, plain)]
        wav = gv.sound({"steps": [{"type": "model_output", "content": content}]})
        self.assertEqual(wav, gv.packed(speech(1.0) + speech(1.0)))

    def test_googles_day_and_its_own_wait(self):
        self.assertRegex(gv.google_day()[1], r"^\d\d:00$")
        self.assertEqual(gv.wait_for("Rate limit exceeded", "20"), 21)
        self.assertIsNone(gv.wait_for("Rate limit exceeded", "64223"))
        self.assertIsNone(gv.wait_for("limit: 10 requests per day. Please retry in 17h50m23s", ""))  # fmt: skip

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
        (src / "a2.txt").write_text("หนึ่งสอง สามสี่", "utf-8")
        with self.assertRaisesRegex(SystemExit, "used up"):
            prod_tts.tts(src, out)
        self.assertFalse((out / "a2.wav").exists())
        (src / "a2.txt").write_text("voice: Achird\nmood: sad\nหนึ่งสอง สามสี่", "utf-8")
        Google.answers = [(429, {"error": "per day"})]
        with self.assertRaises(SystemExit):
            prod_tts.tts(src, out)
        self.assertTrue((out / "a2.wav").exists())  # what is there is still handed over

    def test_rights_name_the_voice_that_read(self):
        tts = prod_rights.parts_for("tts", {}, self.home)
        self.assertTrue(tts[0][1].startswith("!"))  # a job from before the note
        (self.home / "_voice.json").write_text('{"engine": "gemini"}')
        for tool in ("tts", "voiceover", "talk"):
            names = [p[0] for p in prod_rights.parts_for(tool, {}, self.home)]
            self.assertIn("Gemini", names[0])
            self.assertFalse(any("F5" in n for n in names))

    def test_the_cut_when_the_pauses_say_nothing(self):
        lines = ["หนึ่งสองสาม", "สี่ห้า"]
        x = speech(1.0, 1.0, 1.0)  # two rests of the same length: which one is it?
        self.assertIsNone(pc.by_rests(x, lines))
        words = [["หนึ่ง", 0.5, 1.4], ["สองสาม", 1.8, 2.7], [" สี่ห้า", 3.1, 4.1]]
        (at,) = pc.by_words(x, lines, words)
        self.assertAlmostEqual(at, 2.95, delta=0.05)
        self.assertIsNone(pc.by_words(x, lines, []))
        self.assertIsNone(pc.by_words(x, lines, [["อะไรก็ไม่รู้", 0.5, 4.1]]))
        with mock.patch.object(pc, "listen", return_value=words):
            a, b = pc.cut(x, lines, "x.wav")
        self.assertEqual(len(a) + len(b), len(x))
        with mock.patch.object(pc, "listen", return_value=[]):
            self.assertIsNone(pc.cut(x, lines, "x.wav"))

    def test_a_longer_rest_after_a_short_first_word_is_not_taken(self):
        x = speech(3.0)[: int(3.5 * R)]  # line one until 3.5 s, then a rest of 0.15 s
        x.extend([0] * int(0.15 * R))
        x.extend([6000, -6000] * int(0.3 * R / 2))  # the short first word of line two
        x.extend([0] * int(0.8 * R))
        x.extend(speech(2.5)[R // 2 :])
        lines = ["หนึ่งสองสามสี่ห้าหก", "เจ็ดแปดเก้าสิบ"]
        words = [["หนึ่งสองสามสี่ห้าหก", 0.5, 3.5], ["เจ็ด", 3.65, 3.95], ["แปดเก้าสิบ", 4.75, 7.2]]  # fmt: skip
        (at,) = pc.by_words(x, lines, words)
        self.assertAlmostEqual(at, 3.575, delta=0.03)
        words[1][1] = words[1][2] = 4.35  # the listener is far off
        self.assertIsNone(pc.by_words(x, ["หนึ่ง", "สองสามสี่ห้าหกเจ็ดแปดเก้าสิบ"], words))

    def test_a_long_rest_inside_a_line_is_no_border(self):
        x = speech(0.4)
        x.extend([0] * R)
        x.extend(speech(2.0, 2.0))
        self.assertIsNone(pc.by_rests(x, ["หนึ่งสองสามสี่ห้า", "หกเจ็ดแปดเก้าสิบ"]))


if __name__ == "__main__":
    unittest.main()
