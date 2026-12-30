"""Tests for prod_timeline: made-up footage, every format written and read back.

python3 prod_timeline_test.py            write and check (ffmpeg needed)
FCPXML_DTD=<FCPXMLv1_10.dtd> ...          also validate the .fcpxml (xmllint)
OTIO=1 ...                                also read every file back with
                                          OpenTimelineIO and its adapters
KEEP=<dir>                                keep the files there
"""

import os
import pathlib
import re
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from shutil import which as shutil_which
from fractions import Fraction

sys.path.insert(0, str(pathlib.Path(__file__).parent))
import prod_timeline as T  # noqa: E402

FF = ["ffmpeg", "-hide_banner", "-loglevel", "error", "-nostdin", "-y"]


def make(d):
    d = pathlib.Path(d)
    talk = d / "talk.mp4"
    subprocess.run(FF + ["-f", "lavfi", "-i", "testsrc2=s=640x360:r=30000/1001:d=12",
                         "-f", "lavfi", "-i", "sine=f=440:d=12", "-ac", "2",
                         "-metadata", "timecode=01:00:00:00",
                         "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", str(talk)],
                   check=True)  # fmt: skip
    cam2 = d / "cam 2.mov"  # a space in the name
    subprocess.run(FF + ["-f", "lavfi", "-i", "testsrc=s=640x360:r=25:d=10",
                         "-c:v", "libx264", "-pix_fmt", "yuv420p", str(cam2)], check=True)  # fmt: skip
    song = d / "เพลง.wav"  # a Thai name
    subprocess.run(FF + ["-f", "lavfi", "-i", "sine=f=220:d=20", "-ac", "2", "-ar", "48000", str(song)],
                   check=True)  # fmt: skip
    pic = d / "logo.png"
    subprocess.run(FF + ["-f", "lavfi", "-i", "color=c=red:s=400x400:d=1", "-frames:v", "1", str(pic)],
                   check=True)  # fmt: skip
    ass = d / "lower.ass"
    ass.write_text(
        "[Script Info]\nScriptType: v4.00+\nPlayResX: 640\nPlayResY: 360\n\n"
        "[V4+ Styles]\nFormat: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, "
        "OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, "
        "Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding\n"
        "Style: L,Sans,28,&H00FFFFFF,&H00FFFFFF,&H00000000,&H80000000,1,0,0,0,100,100,0,0,1,2,0,1,30,30,30,1\n\n"
        "[Events]\nFormat: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n"
        "Dialogue: 0,0:00:00.50,0:00:02.50,L,,0,0,0,,Book | ผู้ก่อตั้ง\n",
        encoding="utf-8",
    )
    return talk, cam2, song, pic, ass


def build(d, media, out):
    talk, cam2, song, pic, ass = media
    tl = T.Timeline("test cut", Fraction(30000, 1001), 1280, 720, out)
    # a jumpcut: three pieces of the talk
    for a, b in ((0.5, 3.0), (4.0, 6.5), (8.0, 11.0)):
        tl.clip(talk, a, b - a)
    tl.clip(pic, 0, 2)  # a still at the end of V1
    # b-roll over the second piece, a lower third over the first
    tl.clip(cam2, 2.0, 1.5, at=3.0, track="V2")
    lt = T.alpha_overlay(
        ass, pathlib.Path(d, "lt.mov"), 1280, 720, Fraction(30000, 1001), 3
    )
    tl.clip(lt, 0, 3, at=0.2, track="V3")
    # music under it all, and a camera starting before the cut (negative in)
    tl.clip(song, 1.0, 9.0, at=0, track="A2")
    tl.clip(cam2, -1.0, 2.0, at=12.0, track="V2")
    tl.marker(0, "intro", chapter=True)
    tl.marker(5.0, "beat")
    return tl, tl.write("test_cut")


def main():
    keep = os.environ.get("KEEP")
    with tempfile.TemporaryDirectory() as tmp:
        d = pathlib.Path(keep or tmp)
        d.mkdir(parents=True, exist_ok=True)
        src = d / "src"
        src.mkdir(exist_ok=True)
        media = make(src)
        out = d / "job"
        tl, done = build(d, media, out)
        tdir = out / "timeline"
        want = {"test_cut.fcpxml", "test_cut.xml", "test_cut.otio", "test_cut.edl",
                "test_cut_V2.edl", "test_cut_V3.edl", "test_cut_A2.edl"}  # fmt: skip
        assert want <= set(done), f"missing: {want - set(done)}"
        names = sorted(p.name for p in (tdir / "media").iterdir())
        assert names == sorted(
            ["talk.mp4", "cam 2.mov", "เพลง.wav", "logo.png", "lt.mov"]
        ), names
        assert os.path.samefile(tdir / "media" / "talk.mp4", media[0]), (
            "not a hard link"
        )
        # negative in: the camera clip starts 1 s later, 1 s long
        c = [c for c in tl.clips if c.track == "V2"][-1]
        assert (c.at, c.src_in, c.dur) == (tl.frames(13), 0, tl.frames(1)), (
            c.at,
            c.src_in,
            c.dur,
        )
        # the lower third keeps its transparency
        pix = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                              "stream=pix_fmt", "-of", "csv=p=0", str(tdir / "media" / "lt.mov")],
                             capture_output=True, text=True, check=True).stdout.strip()  # fmt: skip
        assert pix.startswith("yuva"), pix
        # ... and the text shows: opaque where it is drawn, clear elsewhere
        raw = subprocess.run(
            ["ffmpeg", "-v", "error", "-ss", "1.2", "-i", str(tdir / "media" / "lt.mov"),
             "-frames:v", "1", "-vf", "scale=128:72,format=rgba", "-f", "rawvideo", "-"],
            capture_output=True, check=True,
        ).stdout  # fmt: skip
        alpha = raw[3::4]
        assert max(alpha) > 200, f"lower third not drawn (alpha max {max(alpha)})"
        assert alpha[0] == 0, "lower third background not clear"
        for f in ("test_cut.fcpxml", "test_cut.xml"):
            # files this test just wrote, not outside input
            # nosemgrep: python.lang.security.use-defused-xml-parse.use-defused-xml-parse
            ET.parse(tdir / f)
        fx = (tdir / "test_cut.fcpxml").read_text()
        assert 'start="18018/5s"' in fx, (
            "file timecode 01:00:00:00 (3603.6 s at 29.97) not kept"
        )
        assert "%E0%B9%80" in fx, "Thai file name not URL-encoded"
        assert 'lane="-1"' in fx and 'lane="2"' in fx, "connected clips"
        edl = (tdir / "test_cut.edl").read_text()
        assert "01:00:00:15" in edl, edl  # 0.5 s into a 01:00:00:00 file at 29.97
        # relink to another folder
        moved = T.relink_text(fx, "/Users/x/Production/a b/timeline")
        assert "file:///Users/x/Production/a%20b/timeline/media/talk.mp4" in moved, (
            moved[:2000]
        )
        xm = T.relink_text((tdir / "test_cut.xml").read_text(), "/Users/x/P/timeline")
        assert "file://localhost/Users/x/P/timeline/media/talk.mp4" in xm
        dtd = os.environ.get("FCPXML_DTD")
        if dtd:
            subprocess.run(["xmllint", "--noout", "--dtdvalid", dtd, str(tdir / "test_cut.fcpxml")],
                           check=True)  # fmt: skip
            print("fcpxml: valid against", pathlib.Path(dtd).name)
        if os.environ.get("OTIO"):
            import opentimelineio as otio

            for f, adapter in (("test_cut.otio", None), ("test_cut.xml", "fcp_xml"),
                               ("test_cut.fcpxml", "fcpx_xml"), ("test_cut.edl", "cmx_3600")):  # fmt: skip
                t = (
                    otio.adapters.read_from_file(
                        str(tdir / f), adapter_name=adapter, rate=30000 / 1001
                    )
                    if adapter == "cmx_3600"
                    else otio.adapters.read_from_file(
                        str(tdir / f), adapter_name=adapter
                    )
                )
                while not isinstance(
                    t, otio.schema.Timeline
                ):  # fcpx: library > event > project
                    t = next(
                        x
                        for x in t
                        if isinstance(
                            x,
                            (otio.schema.Timeline, otio.schema.SerializableCollection),
                        )
                    )
                v = t.video_tracks()[0]
                clips = list(v.find_clips())
                print(f"{f}: {len(t.video_tracks())} video, {len(t.audio_tracks())} audio tracks, "
                      f"V1 {len(clips)} clips, {t.duration().to_seconds():.2f}s")  # fmt: skip
                assert len(clips) == 4, f"{f}: {len(clips)} clips on V1"
                first = clips[0].source_range
                assert (
                    abs(first.start_time.to_seconds() - 3604.1) < 0.05
                    or abs(first.start_time.to_seconds() - 0.5) < 0.05
                ), (f, first)
                assert abs(first.duration.to_seconds() - 2.5) < 0.05, (f, first)
        print(f"ok: {len(done)} files; {', '.join(done)}")
        if keep:
            print("kept in", d)


def has_ass():
    """ffmpeg built with libass (the lower third draws its text with it)."""
    out = subprocess.run(
        ["ffmpeg", "-hide_banner", "-filters"],
        check=False,
        capture_output=True,
        text=True,
    ).stdout
    return any(line.split()[1:2] == ["ass"] for line in out.splitlines())


def unit():
    """No ffmpeg needed (CI): made-up file facts, every writer, relink."""
    import shutil as _sh

    fake = {
        "talk.mp4": {"still": False, "video": True, "audio": True, "w": 1920, "h": 1080,
                     "fps": Fraction(25), "channels": 2, "rate": 48000,
                     "duration": Fraction(20), "tc": Fraction(3600)},
        "song.wav": {"still": False, "video": False, "audio": True, "channels": 2,
                     "rate": 48000, "duration": Fraction(30), "tc": Fraction(0)},
        "logo.png": {"still": True, "video": True, "audio": False, "w": 500, "h": 500,
                     "fps": None, "duration": Fraction(0), "tc": Fraction(0)},
        "fast.mp4": {"still": False, "video": True, "audio": False, "w": 1920, "h": 1080,
                     "fps": Fraction(60), "duration": Fraction(10), "tc": Fraction(0)},
        "hold_1.png": {"still": True, "video": True, "audio": False, "w": 500, "h": 500,
                       "fps": None, "duration": Fraction(0), "tc": Fraction(0)},
    }  # fmt: skip
    real_probe = T.probe

    # (a copy linked in under a new name, hold_1_2.png, has its source facts)
    def fake_probe(path):
        name = pathlib.Path(path).name
        return dict(
            fake.get(name) or fake[re.sub(r"_[0-9]+(\.[a-z0-9]+)$", r"\1", name)]
        )

    T.probe = fake_probe
    try:
        with tempfile.TemporaryDirectory() as tmp:
            d = pathlib.Path(tmp)
            for n in fake:
                (d / n).write_bytes(b"x")
            tl = T.Timeline("unit & <test>", 25, 1920, 1080, d / "out")
            tl.clip(d / "talk.mp4", 1, 2)
            tl.clip(d / "talk.mp4", 5, 3)
            tl.clip(d / "logo.png", 0, 2)
            tl.clip(d / "song.wav", 0, 7, at=0, track="A2")
            tl.clip(d / "talk.mp4", 10, 1, at=1, track="V2", kind="video")
            tl.marker(2, "chapter <1>", chapter=True)
            done = tl.write("u")
            assert {
                "u.fcpxml",
                "u.xml",
                "u.otio",
                "u.edl",
                "u_V2.edl",
                "u_A2.edl",
            } <= set(done), done
            tdir = d / "out" / "timeline"
            fx = (tdir / "u.fcpxml").read_text()
            for f in ("u.fcpxml", "u.xml"):
                # files this test just wrote, not outside input
                # nosemgrep: python.lang.security.use-defused-xml-parse.use-defused-xml-parse
                ET.parse(tdir / f)
            import json

            json.loads((tdir / "u.otio").read_text())
            assert 'start="3601s"' in fx, "source in + file timecode"
            assert (
                'offset="0s"' in fx and 'offset="2s"' in fx and 'offset="5s"' in fx
            ), fx
            assert 'lane="-1"' in fx and 'lane="1"' in fx, "connected clips"
            assert "chapter &lt;1&gt;" in fx, "marker text escaped"
            edl = (tdir / "u.edl").read_text()
            assert "01:00:01:00 01:00:03:00 00:00:00:00 00:00:02:00" in edl, edl
            assert "01:00:05:00 01:00:08:00 00:00:02:00 00:00:05:00" in edl, edl
            moved = T.relink_text(fx, "/Users/x/a b/timeline")
            assert "file:///Users/x/a%20b/timeline/media/talk.mp4" in moved
            assert T.tc_string(90061, 25) == "01:00:02:11"
            assert T.tc_seconds("01:00:00;00", Fraction(30000, 1001)) == Fraction(
                107892 * 1001, 30000
            )
            assert T.rt(3, Fraction(30000, 1001)) == "1001/10000s"
            # a 60 fps source in a 30 fps cut keeps its own in-frame (the 2nd)
            mix = T.Timeline("mix", 30, 1920, 1080, d / "mix")
            mix.clip(d / "fast.mp4", Fraction(1, 60), 1)
            mix.write("m")
            mdir = d / "mix" / "timeline"
            assert 'start="1/60s"' in (mdir / "m.fcpxml").read_text(), "exact in-point"
            om = json.loads((mdir / "m.otio").read_text())
            assert '"value": 0.5' in json.dumps(om), (
                "OTIO in-point between timeline frames"
            )
            # the end of the source counts from the exact in-point: 1/60 s in, a
            # 10 s file has 299 whole 30 fps frames left, not 300
            end = T.Timeline("end", 30, 1920, 1080, d / "end")
            assert end.clip(d / "fast.mp4", Fraction(1, 60), 20).dur == 299
            # a camera whose sound runs 2 s past its picture: A1 keeps the sound
            fake["cam.mp4"] = dict(fake["talk.mp4"], duration=Fraction(10),
                                   audio_duration=Fraction(12))  # fmt: skip
            (d / "cam.mp4").write_bytes(b"x")
            tail = T.Timeline("tail", 25, 1920, 1080, d / "tail")
            assert tail.clip(d / "cam.mp4", 9, 3, kind="audio", track="A1").dur == 75
            assert tail.clip(d / "cam.mp4", 9, 3, kind="video", track="V1").dur == 25
            # two 29.97 fps frames, as ffprobe rounds them, are still two frames
            fake["ntsc.mp4"] = dict(fake["fast.mp4"], fps=Fraction(30000, 1001),
                                    duration=Fraction("0.066733"))  # fmt: skip
            (d / "ntsc.mp4").write_bytes(b"x")
            nt = T.Timeline("nt", Fraction(30000, 1001), 1920, 1080, d / "nt")
            assert nt.clip(d / "ntsc.mp4", 0, 1).dur == 2
            # the source is declared as long as its sound
            tail.write("t")
            assert (
                'duration="12s"' in (d / "tail" / "timeline" / "t.fcpxml").read_text()
            )
            # OTIO: a clip one frame over the one before keeps the rest of it
            ov = T.Timeline("ov", 25, 1920, 1080, d / "ov")
            ov.clip(d / "talk.mp4", 0, 2, at=0, track="V2", kind="video")
            ov.clip(d / "talk.mp4", 5, 2, at=Fraction(49, 25), track="V2", kind="video")
            ov.write("o")
            ot = json.loads((d / "ov" / "timeline" / "o.otio").read_text())
            v2 = next(x for x in ot["tracks"]["children"] if x["name"] == "V2")[
                "children"
            ]
            assert [round(x["source_range"]["duration"]["value"]) for x in v2] == [
                50,
                49,
            ], v2
            # EDL: a drop-frame camera keeps drop-frame source timecode
            fake["df.mov"] = {**fake["talk.mp4"], "fps": Fraction(30000, 1001), "df": True,
                              "tc": T.tc_seconds("01:00:00;00", Fraction(30000, 1001))}  # fmt: skip
            (d / "df.mov").write_bytes(b"z")
            dft = T.Timeline("df", Fraction(30000, 1001), 1920, 1080, d / "dfo")
            dft.clip(d / "df.mov", 0, 1)
            dft.write("d")
            assert (
                "01:00:00;00 01:00:01;00"
                in (d / "dfo" / "timeline" / "d.edl").read_text()
            )
            # a second file of the same name never replaces the first in media/
            (d / "other").mkdir()
            (d / "other" / "hold_1.png").write_bytes(b"y")
            two = T.Timeline("two", 25, 1920, 1080, d / "two")
            a = two.clip(d / "hold_1.png", 0, 1)
            b = two.clip(d / "other" / "hold_1.png", 0, 1, at=1)
            assert a.media.path != b.media.path and a.media.path.read_bytes() == b"x", (
                a.media.path,
                b.media.path,
            )
            # what the tool made is kept apart from the owner's footage; relink finds both
            mk = T.Timeline("mk", 25, 1920, 1080, d / "mk")
            c = mk.clip(d / "logo.png", 0, 1, made=True)
            assert c.media.path.parent == d / "mk/timeline/media/made", c.media.path
            mk.write("k")
            moved = T.relink_text(
                (d / "mk/timeline/k.fcpxml").read_text(), "/Users/x/timeline"
            )
            assert "file:///Users/x/timeline/media/made/logo.png" in moved, moved
            # clips starts on the frame ffmpeg starts on
            import prod_clips

            ntsc = Fraction(24000, 1001)
            for t0, rate, exact, frame in (
                (0.067, Fraction(30), False, 2),
                (0.067, Fraction(30), True, 3),
                (0.793, ntsc, False, 20),
                (0.501, ntsc, False, 12),  # 500.5 ms is kept as 501
                (0.0, ntsc, True, 0),
                (1.0, Fraction(30), True, 30),
            ):
                got = prod_clips.first_frame(t0, rate, exact) * rate
                assert got == frame, (t0, rate, exact, got)
            # an MKV says how long its picture is in a tag
            mkv = {"codec_type": "video", "tags": {"DURATION": "00:01:01.500000000"}}
            assert Fraction(T.stream_seconds(mkv)) == Fraction(123, 2)
            assert (
                T.stream_seconds({"tags": {}}) is None
                and T.stream_seconds(None) is None
            )
            os.environ["TIMELINE"] = "0"
            assert (
                T.Timeline("off", 25, 1, 1, d / "off").clip(d / "talk.mp4", 0, 1)
                is None
            )
            del os.environ["TIMELINE"]
            dtd = os.environ.get("FCPXML_DTD")
            if dtd:
                subprocess.run(
                    ["xmllint", "--noout", "--dtdvalid", dtd, str(tdir / "u.fcpxml")],
                    check=True,
                )
    finally:
        T.probe = real_probe
    print("ok: unit (no ffmpeg)")
    return _sh


def test_a_joined_film_plays_everywhere():
    import prod_assemble as pa

    for nvenc in (True, False):
        for final in (True, False):
            args = pa.venc(nvenc, final)
            assert args[args.index("-pix_fmt") + 1] == "yuv420p"


if __name__ == "__main__":
    unit()
    test_a_joined_film_plays_everywhere()
    if shutil_which("ffmpeg") and shutil_which("ffprobe") and has_ass():
        main()
    else:
        print("skipped: the media checks need ffmpeg (with libass) and ffprobe")
