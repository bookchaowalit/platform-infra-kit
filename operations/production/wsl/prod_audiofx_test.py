"""Tests for prod_audiofx.py, prod_soundscape.py and prod_midi.py:
python3 -m unittest prod_audiofx_test

Track files, filter graphs, melody text and MIDI files need only the standard library;
alignment, the soundscape loop and pitch need numpy and scipy."""

import pathlib
import sys
import tempfile
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).parent))
import prod_audiofx as fx  # noqa: E402
import prod_midi as md  # noqa: E402
import prod_soundscape as sc  # noqa: E402

try:
    import numpy as np
    import scipy  # noqa: F401

    HAVE_NP = True
except ImportError:
    HAVE_NP = False


class MixTest(unittest.TestCase):
    def test_lines(self):
        t = fx.parse_mix("# a podcast\nvoice.wav | role=voice\nmusic.mp3 | role=music | gain=-8 | loop | fade=2\n"
                         "door.wav | start=12.5 | pan=0.6 | cut=1-3\n")  # fmt: skip
        self.assertEqual([x["role"] for x in t], ["voice", "music", "fx"])
        self.assertTrue(t[1]["loop"])
        self.assertEqual((t[1]["fadein"], t[1]["fadeout"]), (2.0, 2.0))
        self.assertEqual(
            (t[2]["start"], t[2]["pan"], t[2]["cut"]), (12.5, 0.6, (1.0, 3.0))
        )

    def test_mistakes_name_the_line(self):
        for bad in (
            "a.wav | volume=3",
            "a.wav | role=drums",
            "a.wav | pan=2",
            "a.wav | cut=5-2",
            "",
        ):
            with self.assertRaises(ValueError):
                fx.parse_mix(bad)

    def test_graph_ducks_music_under_voice(self):
        t = fx.parse_mix(
            "v.wav | role=voice\nm.mp3 | role=music | loop\nfx.wav | start=2"
        )
        g = fx.mix_graph(t, [10.0, 3.0, 1.0], 10.0)
        self.assertIn("aloop=loop=-1", g)
        self.assertIn("adelay=2000|2000", g)
        for bus in ("[voice]", "[music]", "[fx]"):
            self.assertIn(bus, g)

    def test_a_cut_past_the_end_stops_there(self):
        (t,) = fx.parse_mix("a.wav | cut=0-3 | fadeout=1")
        self.assertEqual(fx.own_length(t, 1.0), 1.0)
        g = fx.mix_graph([t], [1.0], 1.0)
        self.assertIn("atrim=0.000:1.000", g)
        self.assertIn("afade=t=out:st=0.500:d=0.500", g)

    @unittest.skipUnless(HAVE_NP, "numpy is not installed")
    def test_ducking_is_the_set_amount(self):
        sr = 1000 * 50  # 50 frames of 20 ms a second at this rate
        voice = np.zeros((sr * 6, 2), np.float32)
        voice[sr * 2 : sr * 4] = 0.3  # speech from 2 s to 4 s
        for duck in (1, 10, 30):
            gain = fx.duck_gain(voice, duck, sr)
            self.assertAlmostEqual(20 * np.log10(gain[sr * 3]), -duck, places=1)
            self.assertAlmostEqual(gain[sr // 2], 1.0, places=3)


class EqTest(unittest.TestCase):
    def test_bands(self):
        self.assertEqual(
            fx.parse_bands("100:-3:1, 3000:+2:1.5,8000:1"),
            [(100, -3, 1), (3000, 2, 1.5), (8000, 1, 1.0)],
        )
        for bad in ("100", "5:-3", "100:-40", "100:2:0"):
            with self.assertRaises(ValueError):
                fx.parse_bands(bad)

    def test_chain(self):
        c = fx.eq_chain("telephone", [(1000, 3, 1)], 80, None)
        self.assertTrue(
            c.startswith("highpass=f=300:p=2,lowpass=f=3400:p=2,highpass=f=80")
        )
        self.assertTrue(c.endswith("equalizer=f=1000:t=q:w=1:g=3"))
        self.assertEqual(fx.eq_chain("flat", [], None, None), "anull")

    def test_level(self):
        self.assertEqual(fx.level_chain(-20, -14).split(",")[0], "volume=6.00dB")
        self.assertEqual(
            fx.level_chain(-70, -14, -20).split(",")[0], "volume=19.00dB"
        )  # too short: by its peak
        self.assertEqual(fx.level_chain(None, -14).split(",")[0], "volume=0.00dB")

    def test_containers(self):
        self.assertEqual(
            fx.out_name(pathlib.Path("a.mov"), pathlib.Path("o"), "eq").name, "a_eq.mov"
        )
        self.assertEqual(
            fx.out_name(pathlib.Path("a.m4v"), pathlib.Path("o"), "eq").name, "a_eq.mp4"
        )
        self.assertEqual(fx.sound_codec(pathlib.Path("a.webm"))[1], "libopus")


class FoleyTest(unittest.TestCase):
    def test_cues(self):
        cues = fx.parse_cues(
            "3 | b.wav\n# a door\n1.5 | door.wav | gain=-3 | pan=0.4\n"
        )
        self.assertEqual(cues, [(1.5, "door.wav", -3.0, 0.4), (3.0, "b.wav", 0.0, 0.0)])
        for bad in ("door.wav", "x | a.wav", "-1 | a.wav", "1 | a.wav | speed=2"):
            with self.assertRaises(ValueError):
                fx.parse_cues(bad)


@unittest.skipUnless(HAVE_NP, "numpy and scipy are not installed")
class AlignTest(unittest.TestCase):
    def test_offset(self):
        rng = np.random.default_rng(3)
        ref = rng.standard_normal(4000 * 20).astype(np.float32)
        other = (
            ref[4000 * 3 :] + rng.standard_normal(4000 * 17).astype(np.float32) * 0.3
        )  # starts 3 s in
        off, sure = fx.offset_of(ref, other)
        self.assertAlmostEqual(off, 3.0, places=2)
        self.assertGreater(sure, 0.5)
        later = np.concatenate(
            [np.zeros(4000 * 2, np.float32), ref]
        )  # starts 2 s before the ref
        self.assertAlmostEqual(fx.offset_of(ref, later)[0], -2.0, places=2)


class TimelineTest(unittest.TestCase):
    def test_one_point(self):
        self.assertEqual(fx.timeline([(40.0, -3.25)]), (-3.25, 1.0))

    def test_a_fast_recorder(self):
        # recorder time u, camera time t = 1.0005 * u - 3.25
        pts = [(s, s - (s + 3.25) / 1.0005) for s in (35.0, 300.0)]
        a, k = fx.timeline(pts)
        self.assertAlmostEqual(k, 1.0005, places=6)
        self.assertAlmostEqual(a, -3.25, places=4)


class SoundscapeTest(unittest.TestCase):
    def test_layers(self):
        layers = sc.parse(
            "rain\nwind | gain=-8\ncafe.wav | gain=-12\nbird.wav | every=5-12 | pan=random\n"
        )
        self.assertEqual(layers[0], ("rain", 0.0, None, 0.0))
        self.assertEqual(layers[3], ("bird.wav", 0.0, (5.0, 12.0), "random"))
        for bad in (
            "thunder",
            "rain | every=2-3",
            "a.wav | every=9-3",
            "a.wav | pan=3",
            "a.wav | speed=1",
            "",
        ):
            with self.assertRaises(ValueError):
                sc.parse(bad)

    @unittest.skipUnless(HAVE_NP, "numpy and scipy are not installed")
    def test_every_built_in_and_the_loop(self):
        rng = np.random.default_rng(1)
        for name in sc.BUILT_IN:
            x = sc.built_in(name, sc.SR * 2, rng)
            self.assertEqual(x.shape, (sc.SR * 2, 2), name)
            self.assertTrue(np.isfinite(x).all() and np.abs(x).max() > 0, name)
        x = rng.standard_normal((1000, 2)).astype(np.float32)
        y = sc.seamless(x, 100)
        self.assertEqual(len(y), 900)
        self.assertTrue(
            np.allclose(y[0], x[-100])
        )  # the loop point joins the end to the start


class MidiTest(unittest.TestCase):
    def test_names(self):
        self.assertEqual(md.name_to_midi("A4"), 69)
        self.assertEqual(md.name_to_midi("C#4"), md.name_to_midi("Db4"))
        self.assertEqual(md.note_name(60), "C4")
        with self.assertRaises(ValueError):
            md.name_to_midi("H2")

    def test_melody(self):
        notes, bpm = md.parse_melody(
            "# a jingle\nBPM 100\nC4/4 E4/8 G4/8 r/4 C4+E4+G4/2.\n"
        )
        self.assertEqual(bpm, 100)
        self.assertEqual([n[2] for n in notes], [60, 64, 67, 60, 64, 67])
        self.assertAlmostEqual(notes[3][0], 0.6 + 0.3 + 0.3 + 0.6)  # after the rest
        for bad in ("C4/3", "X4/4", "BPM 500\nC4", "r/4"):
            with self.assertRaises(ValueError):
                md.parse_melody(bad)

    def test_file_round_trip(self):
        notes = [(0.0, 0.5, 60, 100), (0.5, 0.25, 64, 80), (0.75, 1.0, 67, 90)]
        with tempfile.TemporaryDirectory() as tmp:
            p = pathlib.Path(tmp) / "a.mid"
            md.write_mid(p, notes, 90)
            back, bpm = md.read_mid(p.read_bytes())
        self.assertAlmostEqual(bpm, 90, places=0)
        self.assertEqual(
            [(m, v) for _s, _n, m, v in back], [(60, 100), (64, 80), (67, 90)]
        )
        for (s, n, *_), (s2, n2, *_) in zip(notes, back):
            self.assertAlmostEqual(s, s2, places=2)
            self.assertAlmostEqual(n, n2, places=2)

    def test_two_channels_on_one_note(self):
        # channel 0 holds C4 from 0 to 960 ticks; channel 1 plays C4 from 240 to 480
        def ev(delta, *b):
            return md.vlq(delta) + bytes(b)

        body = (
            ev(0, 0x90, 60, 100)
            + ev(240, 0x91, 60, 50)
            + ev(240, 0x81, 60, 0)
            + ev(480, 0x80, 60, 0)
        )
        body += b"\x00\xff\x2f\x00"
        data = (
            b"MThd"
            + bytes([0, 0, 0, 6, 0, 0, 0, 1, 1, 224])
            + b"MTrk"
            + len(body).to_bytes(4, "big")
            + body
        )
        notes, _bpm = md.read_mid(data)
        self.assertEqual(
            [(round(s, 3), round(n, 3), v) for s, n, _m, v in notes],
            [(0.0, 1.0, 100), (0.25, 0.25, 50)],
        )

    def test_quantize(self):
        self.assertEqual(
            md.quantize([(0.13, 0.2, 60, 90)], 120, 16), [(0.125, 0.25, 60, 90)]
        )
        # two quick notes on one step: the second moves on, the first ends where it starts
        q = md.quantize([(0.0, 0.08, 60, 90), (0.09, 0.2, 62, 90)], 120, 8)
        self.assertEqual([(s, n) for s, n, _m, _v in q], [(0.0, 0.25), (0.25, 0.25)])

    @unittest.skipUnless(HAVE_NP, "numpy is not installed")
    def test_hearing_a_melody(self):
        sr, parts = 16000, []
        for m in (60, 64, 67, 72):
            t = np.arange(int(0.4 * sr)) / sr
            f = 440 * 2 ** ((m - 69) / 12)
            parts.append(
                (np.sin(2 * np.pi * f * t) + 0.3 * np.sin(4 * np.pi * f * t))
                * np.hanning(len(t)) ** 0.2
            )
            parts.append(np.zeros(int(0.1 * sr)))
        x = np.concatenate(parts).astype(np.float32)
        f0, level = md.yin(x, sr, 60, 1200, sr // 100)
        notes = md.to_notes(f0, level, 0.01)
        self.assertEqual([n[2] for n in notes], [60, 64, 67, 72])
        self.assertAlmostEqual(notes[1][0], 0.5, delta=0.05)


if __name__ == "__main__":
    unittest.main()
