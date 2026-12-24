"""Editable timelines for the edit tools: the cut, not only the finished video.

A tool that cuts video (jumpcut, textcut, multicam, beatcut, assemble, broll,
clips) also writes the same cut as a timeline that opens in an editor, every
piece still pointing at the original footage, so a cut can be moved, a shot
changed or the colour done in the editor instead of running the job again:

  timeline/<name>.fcpxml   Final Cut Pro (File > Import > XML), and DaVinci
                           Resolve (File > Import > Timeline)
  timeline/<name>.xml      Premiere Pro (File > Import), DaVinci Resolve,
                           Avid and others (Final Cut Pro 7 XML, "xmeml")
  timeline/<name>.edl      any editor or colour room (CMX 3600, one video
                           track per file: <name>.edl is V1, <name>_V2.edl ...)
  timeline/<name>.otio     OpenTimelineIO (Resolve, Nuke Studio, Hiero, RV ...)
  timeline/media/          the footage the timelines use (hard links on WSL:
                           no extra space there)
  timeline/media/made/     what the tool made for the cut (a lower third, a logo
                           card, a held frame): kept in R2 and delivered with it

Paths inside the files are full paths. prod pull rewrites them to the folder
the job was pulled to on the Mac, and prod relink <folder> does it again after
the folder moved. An editor that cannot find a file asks for it: point it at
timeline/media and it finds the rest.

What a timeline keeps: every cut, its source and its time in the source;
connected footage (b-roll, lower thirds) on the track above; the music on its
own track; markers (beats, chapters). What it leaves to the editor: loudness
levelling, fades and cross-fades, crop-to-face (reframe) and burned captions
(the .srt sits next to the video).

TIMELINE=0 turns it off for a job.
"""

import json
import math
import os
import pathlib
import re
import shutil
import subprocess
import sys
import urllib.parse
from fractions import Fraction
from xml.sax.saxutils import escape, quoteattr

STILL = {".jpg", ".jpeg", ".png", ".tif", ".tiff", ".webp", ".heic", ".bmp"}
FCPXML_VERSION = "1.10"  # Final Cut Pro 10.6 and later, DaVinci Resolve 18 and later


def enabled():
    return os.environ.get("TIMELINE", "1") != "0"


def probe(path):
    """What a timeline needs to know about a media file."""
    path = pathlib.Path(path)
    cmd = ["ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json"]
    data = json.loads(
        subprocess.run([*cmd, str(path)], check=True, capture_output=True).stdout
    )
    streams = data.get("streams", [])
    fmt = data.get("format", {})
    v = next((s for s in streams if s.get("codec_type") == "video"), None)
    a = next((s for s in streams if s.get("codec_type") == "audio"), None)
    still = path.suffix.lower() in STILL
    info = {"still": still, "video": v is not None, "audio": a is not None}
    if v is not None:
        w, h = int(v.get("width") or 0), int(v.get("height") or 0)
        rot = next(
            (
                int(d["rotation"])
                for d in v.get("side_data_list", [])
                if "rotation" in d
            ),
            0,
        )
        if abs(rot) % 180 == 90:
            w, h = h, w
        info.update(w=w, h=h)
        rate = v.get("avg_frame_rate", "0/0")
        if rate.endswith("/0") or rate == "0/1":
            rate = v.get("r_frame_rate", "0/0")
        info["fps"] = None if still or rate.endswith("/0") else Fraction(rate)
    if a is not None:
        info["channels"] = int(a.get("channels") or 2)
        info["rate"] = int(a.get("sample_rate") or 48000)
    # a video file lasts as long as its picture (its sound may run on)
    dur = (stream_seconds(v) if not still else None) or (
        fmt.get("duration") or stream_seconds(v or a) or 0
    )
    info["duration"] = Fraction(str(dur)).limit_denominator(1_000_000)
    if v is not None and not v.get("duration") and info.get("fps"):
        # a length in thousandths (MKV): the whole frames it stands for
        whole = round(info["duration"] * info["fps"]) / info["fps"]
        if abs(whole - info["duration"]) <= Fraction(1, 500):
            info["duration"] = whole
    # its sound on its own (a camera's sound can run past its last frame)
    adur = stream_seconds(a) or fmt.get("duration") or dur
    info["audio_duration"] = max(
        info["duration"], Fraction(str(adur)).limit_denominator(1_000_000)
    )
    tc = (fmt.get("tags") or {}).get("timecode")
    for s in streams:
        tc = tc or (s.get("tags") or {}).get("timecode")
    info["tc"] = tc_seconds(tc, info.get("fps")) if tc else Fraction(0)
    # drop-frame source timecode (29.97/59.94 with ;) stays drop frame
    fps = info.get("fps")
    info["df"] = bool(
        tc and ";" in tc and fps and fps.denominator == 1001 and round(fps) in (30, 60)
    )
    return info


def span(info):
    """How long a source lasts, its sound included (it may run past the picture)."""
    return max(info["duration"], info.get("audio_duration", info["duration"]))


def stream_seconds(s):
    """How long one stream lasts, or None. MKV and WebM say it in a tag (HH:MM:SS.nnn)."""
    if s is None:
        return None
    if s.get("duration"):
        return s["duration"]
    tags = {k.upper(): v for k, v in (s.get("tags") or {}).items()}
    m = re.fullmatch(r"(\d+):(\d\d):(\d\d(?:\.\d+)?)", tags.get("DURATION", ""))
    if not m:
        return None
    return str(
        int(m[1]) * 3600 + int(m[2]) * 60 + Fraction(m[3]).limit_denominator(1_000_000)
    )


def tc_seconds(tc, fps):
    """A file's start timecode (HH:MM:SS:FF, ; for drop frame) in seconds."""
    try:
        parts = [int(x) for x in tc.replace(";", ":").replace(".", ":").split(":")]
        hh, mm, ss, ff = parts
    except ValueError:
        return Fraction(0)
    if not fps:
        return Fraction(hh * 3600 + mm * 60 + ss)
    base = round(fps)
    frames = (hh * 3600 + mm * 60 + ss) * base + ff
    if ";" in tc and base in (
        30,
        60,
    ):  # drop frame: two (four) numbers a minute skipped
        drop = 2 if base == 30 else 4
        minutes = hh * 60 + mm
        frames -= drop * (minutes - minutes // 10)
    return Fraction(frames) / fps


class Media:
    def __init__(self, path, info, key):
        self.path = pathlib.Path(path)
        self.info = info
        self.key = key  # unique id, used for file ids
        self.name = self.path.name


class Clip:
    def __init__(self, media, track, at, src_in, dur, kind, name, src_s=None):
        self.media, self.track = media, track
        self.at, self.src_in, self.dur = at, src_in, dur  # timeline frames
        self.kind, self.name = kind, name
        # the in-point in seconds on the source's own frame grid: a source of
        # another rate (60 fps in a 30 fps cut) can start between timeline
        # frames. FCPXML and OTIO keep it; Final Cut 7 XML and EDL count in
        # timeline frames, so they round it (a limit of those formats).
        self.src_s = src_s

    @property
    def end(self):
        return self.at + self.dur


class Timeline:
    """Clips on tracks, in whole frames of the timeline's rate.

    Tracks: V1, V2 ... for picture (V1 is the main line; a clip of kind "av"
    on V1 brings its sound to A1), A1, A2 ... for sound only (music, a
    recorder). Times given in seconds (numbers or Fractions) are rounded to
    the nearest frame."""

    def __init__(self, name, fps, w, h, out, conform="fit"):
        self.name = name
        self.fps = Fraction(fps)
        if self.fps <= 0:
            raise ValueError("timeline frame rate unknown")
        self.w, self.h = int(w), int(h)
        self.out = pathlib.Path(out)
        self.conform = conform  # fit | fill: a clip of another shape
        self.media = {}  # resolved path -> Media
        self.clips = []
        self.markers = []  # (frame, text, chapter)
        self.on = enabled()

    # ------------------------------------------------------------ building
    def frames(self, seconds):
        return round(Fraction(seconds).limit_denominator(10_000_000) * self.fps)

    def _media(self, path, made=False):
        path = pathlib.Path(path)
        real = path.resolve()
        if real in self.media:
            return self.media[real]
        mdir = self.out / "timeline" / "media"
        if made:
            mdir = mdir / "made"
        mdir.mkdir(parents=True, exist_ok=True)
        used = {m.path.name for m in self.media.values()}
        base = pathlib.Path(path.name.lstrip(".") or "media")  # no hidden files
        name, n = base.name, 2
        while name in used or (mdir / name).exists() and not _same(mdir / name, real):
            name, n = f"{base.stem}_{n}{base.suffix}", n + 1
        dest = mdir / name
        if not dest.exists():
            try:
                os.link(real, dest)
            except OSError:
                shutil.copy2(real, dest)
        m = Media(dest, probe(dest), f"m{len(self.media) + 1}")
        self.media[real] = m
        return m

    def clip(
        self, path, src_in, dur, at=None, track="V1", kind=None, name=None, made=False
    ):
        """Put dur seconds of path, from src_in seconds into it, on a track at
        `at` seconds (None: after the last clip on that track). kind: av
        (picture and its sound), video, audio or still (default from the
        file and the track). made: the tool made this file for the cut, it is
        not the owner's footage (it goes to R2 and to the client)."""
        if not self.on:
            return None
        m = self._media(path, made)
        if kind is None:
            if m.info["still"]:
                kind = "still"
            elif track.startswith("A"):
                kind = "audio"
            elif track == "V1" and m.info["audio"]:
                kind = "av"
            else:
                kind = "video"
        if kind in ("av", "video", "still") and not m.info["video"]:
            kind = "audio"
        n = self.frames(dur)
        exact = Fraction(0)
        if kind != "still":
            exact = Fraction(src_in).limit_denominator(10_000_000)
            sfps = m.info.get("fps") if kind != "audio" else None
            if sfps:  # on one of the source's own frames
                exact = Fraction(round(exact * sfps)) / sfps
        start = self.frames(exact)
        if at is None:
            on = [c.end for c in self.clips if c.track == track]
            at_f = max(on, default=0)
        else:
            at_f = self.frames(at)
        if start < 0:  # the source starts later than the cut: the gap stays empty
            at_f, n, start, exact = at_f - start, n + start, 0, Fraction(0)
        if kind != "still":  # not past the end of the source, from the exact in-point
            end = (
                m.info.get("audio_duration", m.info["duration"])
                if kind == "audio"
                else m.info["duration"]
            )
            # (a probe's length is rounded to microseconds: a thousandth of a frame of slack)
            room = math.floor((end - exact) * self.fps + Fraction(1, 1000))
            n = min(n, room)
        if n <= 0:
            return None
        c = Clip(m, track, at_f, start, n, kind, name or m.path.stem, exact)
        self.clips.append(c)
        return c

    def marker(self, at, text, chapter=False):
        if self.on:
            self.markers.append((self.frames(at), str(text), chapter))

    @property
    def length(self):
        ends = [c.end for c in self.clips] + [f + 1 for f, _, _ in self.markers]
        return max(ends, default=0)

    def tracks(self, prefix):
        names = {c.track for c in self.clips if c.track.startswith(prefix)}
        if prefix == "V":
            names.add("V1")
        return sorted(names, key=lambda t: int(t[1:]))

    def on_track(self, track):
        return sorted((c for c in self.clips if c.track == track), key=lambda c: c.at)

    # ------------------------------------------------------------- writing
    def write(self, stem=None):
        """Write every format into <out>/timeline/. Never stops the job: a
        failure is printed and the video the tool made still stands."""
        if not self.on or not self.clips:
            return []
        stem = stem or self.name
        tdir = self.out / "timeline"
        tdir.mkdir(parents=True, exist_ok=True)
        done = []
        for ext, fn in (
            (".fcpxml", fcpxml),
            (".xml", xmeml),
            (".otio", otio),
            (".edl", edls),
        ):
            try:
                for path, text in fn(self, stem):
                    (tdir / path).write_text(text, encoding="utf-8")
                    done.append(path)
            except Exception as e:  # noqa: BLE001 - a timeline is extra
                print(f"timeline {stem}{ext}: not written ({e})", file=sys.stderr)
        if done:
            write_readme(tdir)
            print(f"timeline: {', '.join(done)} in timeline/ (open in an editor)")
        return done


def _same(a, b):
    try:
        return os.path.samefile(a, b)
    except OSError:
        return False


def file_url(path, localhost=False):
    p = urllib.parse.quote(str(pathlib.Path(path).resolve()))
    return ("file://localhost" if localhost else "file://") + p


# ---------------------------------------------------------------- FCPXML


def rt(frames, fps):
    """Frames as an FCPXML time: a whole number of frame durations."""
    if frames == 0:
        return "0s"
    t = Fraction(frames) / fps
    return (
        f"{t.numerator}s" if t.denominator == 1 else f"{t.numerator}/{t.denominator}s"
    )


def src_seconds(c, fps):
    """A clip's in-point in seconds: exact when known, else its timeline frame."""
    return Fraction(c.src_in) / fps if c.src_s is None else Fraction(c.src_s)


def rts(seconds):
    t = Fraction(seconds).limit_denominator(1_000_000)
    if t == 0:
        return "0s"
    return (
        f"{t.numerator}s" if t.denominator == 1 else f"{t.numerator}/{t.denominator}s"
    )


def fd(fps):
    d = 1 / Fraction(fps)
    return f"{d.numerator}/{d.denominator}s"


def fcpxml(tl, stem):
    fps = tl.fps
    res, ids = [], {}
    res.append(
        f'<format id="r1" frameDuration="{fd(fps)}" width="{tl.w}" height="{tl.h}" '
        'colorSpace="1-1-1 (Rec. 709)"/>'
    )
    n = 1
    for m in tl.media.values():
        i = m.info
        attrs = [f"name={quoteattr(m.path.stem)}"]
        if i["video"]:
            n += 1
            fid = f"r{n}"
            if i["still"] or not i.get("fps"):
                # a picture: timed in the sequence's frames (readers such as
                # OpenTimelineIO need a frame duration on every format)
                res.append(
                    f'<format id="{fid}" frameDuration="{fd(fps)}" '
                    f'width="{i["w"]}" height="{i["h"]}" colorSpace="1-1-1 (Rec. 709)"/>'
                )
            else:
                res.append(
                    f'<format id="{fid}" frameDuration="{fd(i["fps"])}" '
                    f'width="{i["w"]}" height="{i["h"]}" colorSpace="1-1-1 (Rec. 709)"/>'
                )
            attrs.append(f'format="{fid}"')
        n += 1
        ids[m.key] = f"r{n}"
        dur = "0s" if i["still"] else rts(span(i))
        attrs += [f'start="{rts(i["tc"])}"', f'duration="{dur}"']
        attrs.append(f'hasVideo="{1 if i["video"] else 0}"')
        if i["video"]:
            attrs.append('videoSources="1"')
        if i["audio"]:
            attrs += [
                'hasAudio="1"',
                'audioSources="1"',
                f'audioChannels="{i["channels"]}"',
                f'audioRate="{i["rate"]}"',
            ]
        res.append(
            f'<asset id="{ids[m.key]}" {" ".join(attrs)}>'
            f'<media-rep kind="original-media" src={quoteattr(file_url(m.path))}/>'
            "</asset>"
        )

    def src_start(c):
        """Where the clip starts in its asset's own time (the timecode + in)."""
        return src_seconds(c, fps) + c.media.info["tc"]

    def attrs_of(c, offset):
        """offset: a FCPXML time already formatted."""
        a = [
            f'ref="{ids[c.media.key]}"',
            f"offset={quoteattr(offset)}",
            f"name={quoteattr(c.name)}",
        ]
        if c.kind != "still":
            a.append(f'start="{rts(src_start(c))}"')
        else:
            a.append('start="0s"')
        a.append(f'duration="{rt(c.dur, fps)}"')
        return a

    def element(c, offset, lane=None, inner=""):
        a = attrs_of(c, offset)
        if lane is not None:
            a.insert(1, f'lane="{lane}"')
        conform = (
            f'<adjust-conform type="{tl.conform}"/>'
            if tl.conform != "fit" and c.kind != "audio"
            else ""
        )
        if c.kind == "still":  # timed in the sequence's frames
            a.append('format="r1"')
        if c.kind == "audio":
            role = "dialogue" if c.track == "A1" else "music"
            a.append(f'srcEnable="audio" audioRole="{role}"')
        elif c.kind == "video":
            a.append('srcEnable="video"')
        return f'<asset-clip {" ".join(a)} tcFormat="NDF">{conform}{inner}</asset-clip>'

    # the main line (V1, with gaps), then the rest connected to it
    spine, at = [], 0
    for c in tl.on_track("V1"):
        if c.at < at:  # overlap on V1: the later clip starts where the other ends
            cut = at - c.at
            if c.kind != "still":
                c.src_s = src_seconds(c, fps) + Fraction(cut) / fps
            c.at, c.src_in, c.dur = (
                at,
                c.src_in + (0 if c.kind == "still" else cut),
                c.dur - cut,
            )
            if c.dur <= 0:
                continue
        if c.at > at:
            spine.append(
                {"gap": True, "at": at, "dur": c.at - at, "kids": [], "marks": []}
            )
        spine.append(
            {"gap": False, "clip": c, "at": c.at, "dur": c.dur, "kids": [], "marks": []}
        )
        at = c.end
    total = tl.length
    if total > at or not spine:
        spine.append(
            {"gap": True, "at": at, "dur": max(total - at, 1), "kids": [], "marks": []}
        )

    def parent(frame):
        for p in spine:
            if p["at"] <= frame < p["at"] + p["dur"]:
                return p
        return spine[-1] if frame >= spine[-1]["at"] else spine[0]

    def local(p, frame):
        """A sequence frame in the parent's own time, as an FCPXML time."""
        if p["gap"]:
            return rt(frame, fps)  # a gap's start is its offset
        c = p["clip"]
        if c.kind == "still":
            return rt(frame - p["at"], fps)
        return rts(src_start(c) + Fraction(frame - p["at"]) / fps)

    lanes = {t: i for i, t in enumerate(tl.tracks("V")[1:], 1)}
    lanes.update({t: -i for i, t in enumerate(tl.tracks("A"), 1)})
    for c in tl.clips:
        if c.track == "V1":
            continue
        p = parent(c.at)
        p["kids"].append(element(c, local(p, c.at), lanes[c.track]))
    for f, text, chapter in sorted(tl.markers):
        p = parent(f)
        tag = "chapter-marker" if chapter else "marker"
        extra = ' posterOffset="0s"' if chapter else ""
        p["marks"].append(
            f'<{tag} start={quoteattr(local(p, f))} duration="{fd(fps)}" '
            f"value={quoteattr(text)}{extra}/>"
        )
    items = []
    for p in spine:
        inner = "".join(p["kids"]) + "".join(p["marks"])
        if p["gap"]:
            t = rt(p["at"], fps)
            items.append(
                f'<gap name="Gap" offset="{t}" start="{t}" duration="{rt(p["dur"], fps)}">'
                f"{inner}</gap>"
            )
        else:
            items.append(element(p["clip"], rt(p["at"], fps), None, inner))
    seq_len = sum(p["dur"] for p in spine)
    doc = (
        '<?xml version="1.0" encoding="UTF-8"?>\n<!DOCTYPE fcpxml>\n'
        f'<fcpxml version="{FCPXML_VERSION}">\n'
        "<resources>\n" + "\n".join(res) + "\n</resources>\n"
        "<library>\n"
        f"<event name={quoteattr('prod ' + tl.name)}>\n"
        f"<project name={quoteattr(tl.name)}>\n"
        f'<sequence format="r1" duration="{rt(seq_len, fps)}" tcStart="0s" '
        'tcFormat="NDF" audioLayout="stereo" audioRate="48k">\n<spine>\n'
        + "\n".join(items)
        + "\n</spine>\n</sequence>\n</project>\n</event>\n</library>\n</fcpxml>\n"
    )
    return [(f"{stem}.fcpxml", doc)]


# ------------------------------------------------- Final Cut Pro 7 XML (xmeml)


def _rate(fps):
    fps = Fraction(fps)
    ntsc = fps.denominator == 1001
    base = round(fps)
    return f"<rate><timebase>{base}</timebase><ntsc>{'TRUE' if ntsc else 'FALSE'}</ntsc></rate>"


def xmeml(tl, stem):
    fps = tl.fps
    seq_rate = _rate(fps)
    total = tl.length
    written = set()

    def file_el(m):
        fid = f"file-{m.key}"
        if fid in written:
            return f'<file id="{fid}"/>'
        written.add(fid)
        i = m.info
        frate = _rate(i["fps"]) if i.get("fps") else seq_rate
        ffps = i.get("fps") or fps
        dur = 1 if i["still"] else max(1, round(span(i) * ffps))
        media = ""
        if i["video"]:
            media += (
                "<video><samplecharacteristics>"
                f"{frate}<width>{i['w']}</width><height>{i['h']}</height>"
                "<pixelaspectratio>square</pixelaspectratio>"
                "</samplecharacteristics></video>"
            )
        if i["audio"]:
            media += (
                "<audio><samplecharacteristics><depth>16</depth>"
                f"<samplerate>{i['rate']}</samplerate></samplecharacteristics>"
                f"<channelcount>{i['channels']}</channelcount></audio>"
            )
        tcf = round(i["tc"] * ffps)
        df = bool(i.get("df"))
        return (
            f'<file id="{fid}"><name>{escape(m.path.name)}</name>'
            f"<pathurl>{escape(file_url(m.path, localhost=True))}</pathurl>"
            f"{frate}<duration>{dur}</duration>"
            f"<timecode>{frate}<string>{tc_string(tcf, ffps, df)}</string>"
            f"<frame>{tcf}</frame><displayformat>{'DF' if df else 'NDF'}</displayformat>"
            "</timecode>"
            f"<media>{media}</media></file>"
        )

    ids = iter(range(1, 1_000_000))

    def clipitem(c, extra=""):
        n = next(ids)
        if c.kind == "still":
            src_dur, cin = max(c.dur, 1), 0
        else:
            src_dur = max(1, round(span(c.media.info) * fps))
            cin = c.src_in
        return (
            f'<clipitem id="clipitem-{n}"><name>{escape(c.name)}</name>'
            f"<enabled>TRUE</enabled><duration>{src_dur}</duration>{seq_rate}"
            f"<start>{c.at}</start><end>{c.end}</end>"
            f"<in>{cin}</in><out>{cin + c.dur}</out>"
            f"{file_el(c.media)}{extra}</clipitem>"
        )

    vtracks = []
    for t in tl.tracks("V"):
        items = "".join(
            clipitem(c) for c in tl.on_track(t) if c.kind in ("av", "video", "still")
        )
        vtracks.append(
            f"<track>{items}<enabled>TRUE</enabled><locked>FALSE</locked></track>"
        )
    # sound: A1 is the sound of the V1 clips plus clips put on A1; stereo
    # files fill two tracks (left, right) as Final Cut Pro 7 did
    groups = {"A1": [c for c in tl.clips if c.kind == "av"]}
    for t in tl.tracks("A"):
        groups.setdefault(t, []).extend(c for c in tl.on_track(t) if c.kind == "audio")
    atracks = []
    for t in sorted(groups, key=lambda t: int(t[1:])):
        clips = sorted(groups[t], key=lambda c: c.at)
        chans = max([min(c.media.info.get("channels", 2), 2) for c in clips] or [2])
        for ch in range(1, chans + 1):
            items = "".join(
                clipitem(
                    c,
                    "<sourcetrack><mediatype>audio</mediatype>"
                    f"<trackindex>{min(ch, c.media.info.get('channels', 1))}</trackindex>"
                    "</sourcetrack>",
                )
                for c in clips
            )
            out = f"<outputchannelindex>{ch}</outputchannelindex>" if chans == 2 else ""
            atracks.append(
                f"<track>{items}<enabled>TRUE</enabled><locked>FALSE</locked>{out}</track>"
            )
    marks = "".join(
        f"<marker><name>{escape(text)}</name><comment></comment>"
        f"<in>{f}</in><out>-1</out></marker>"
        for f, text, _ in sorted(tl.markers)
    )
    doc = (
        '<?xml version="1.0" encoding="UTF-8"?>\n<!DOCTYPE xmeml>\n'
        '<xmeml version="4">\n'
        f'<sequence id="sequence-1"><name>{escape(tl.name)}</name>'
        f"<duration>{total}</duration>{seq_rate}"
        f"<timecode>{seq_rate}<string>{tc_string(0, fps)}</string><frame>0</frame>"
        "<displayformat>NDF</displayformat></timecode>"
        "<media><video><format><samplecharacteristics>"
        f"{seq_rate}<width>{tl.w}</width><height>{tl.h}</height>"
        "<pixelaspectratio>square</pixelaspectratio>"
        "</samplecharacteristics></format>"
        + "".join(vtracks)
        + "</video><audio><numOutputChannels>2</numOutputChannels>"
        "<format><samplecharacteristics><depth>16</depth><samplerate>48000</samplerate>"
        "</samplecharacteristics></format>"
        + "".join(atracks)
        + f"</audio></media>{marks}</sequence>\n</xmeml>\n"
    )
    return [(f"{stem}.xml", doc)]


# -------------------------------------------------------------- EDL (CMX 3600)


def tc_string(frames, fps, drop=False):
    """Timecode counted at the rounded rate (as editors do); drop=True gives
    drop-frame (HH:MM:SS;FF) for 29.97 and 59.94."""
    base = round(Fraction(fps)) or 25
    frames = int(frames)
    sep = ":"
    if drop and base in (30, 60):
        d = 2 if base == 30 else 4
        per10 = base * 600 - d * 9  # frames in ten minutes
        per1 = base * 60 - d  # frames in a minute after the first of ten
        tens, rest = divmod(frames, per10)
        frames += d * 9 * tens + (d * ((rest - d) // per1) if rest > d else 0)
        sep = ";"
    ff = frames % base
    s = frames // base
    return f"{s // 3600:02}:{s // 60 % 60:02}:{s % 60:02}{sep}{ff:02}"


def edls(tl, stem):
    out = []
    fps = tl.fps
    tracks = [(t, tl.on_track(t)) for t in tl.tracks("V")]
    tracks += [(t, tl.on_track(t)) for t in tl.tracks("A")]
    for t, clips in tracks:
        if not clips:
            continue
        lines = [f"TITLE: {tl.name}" + ("" if t == "V1" else f" {t}")]
        lines += ["FCM: NON-DROP FRAME", ""]
        for n, c in enumerate(clips, 1):
            if c.kind == "av":
                chan = "AA/V"
            elif c.kind == "audio":
                chan = "AA"
            else:
                chan = "V"
            src0 = round(c.media.info["tc"] * fps) + c.src_in
            sfps = c.media.info.get("fps")
            # a drop-frame camera (29.97 / 59.94 with ;) at the cut's rate: its
            # own drop-frame numbers, so a conform finds the same frame
            df = bool(c.media.info.get("df") and sfps and Fraction(sfps) == fps)
            reel = "AX"
            lines.append(
                f"{n:03}  {reel:<8} {chan:<5} C        "
                f"{tc_string(src0, fps, df)} {tc_string(src0 + c.dur, fps, df)} "
                f"{tc_string(c.at, fps)} {tc_string(c.end, fps)}"
            )
            lines.append(f"* FROM CLIP NAME: {c.media.path.name}")
            lines.append(f"* SOURCE FILE: {c.media.path.name}")
            lines.append("")
        if t == "V1":
            for f, text, _ in sorted(tl.markers):
                lines.append(f"* MARKER {tc_string(f, fps)} {text}")
        name = f"{stem}.edl" if t == "V1" else f"{stem}_{t}.edl"
        out.append((name, "\n".join(lines).rstrip() + "\n"))
    return out


# --------------------------------------------------------- OpenTimelineIO


def _rtime(value, rate):
    return {"OTIO_SCHEMA": "RationalTime.1", "rate": float(rate), "value": float(value)}


def _range(start, dur, rate):
    return {
        "OTIO_SCHEMA": "TimeRange.1",
        "start_time": _rtime(start, rate),
        "duration": _rtime(dur, rate),
    }


def _item(schema, name, rng, **extra):
    d = {
        "OTIO_SCHEMA": schema,
        "metadata": {},
        "name": name,
        "source_range": rng,
        "effects": [],
        "markers": [],
        "enabled": True,
    }
    d.update(extra)
    return d


def otio(tl, stem):
    fps = float(tl.fps)

    def ref(m):
        i = m.info
        avail = None
        if not i["still"]:
            tcf = float(i["tc"] * tl.fps)
            avail = _range(tcf, float(span(i) * tl.fps), fps)
        return {
            "OTIO_SCHEMA": "ExternalReference.1",
            "metadata": {},
            "name": m.path.name,
            "available_range": avail,
            "available_image_bounds": None,
            "target_url": file_url(m.path),
        }

    def track(name, kind, clips):
        kids, at = [], 0
        for c in sorted(clips, key=lambda c: c.at):
            # one clip at a time on a track: one that starts before the last
            # ends loses its overlapping start (as on the FCPXML main line)
            cut = max(0, at - c.at)
            if cut >= c.dur:
                continue
            if c.at > at:
                kids.append(_item("Gap.1", "", _range(0, c.at - at, fps)))
            start = (
                0
                if c.kind == "still"
                else float((src_seconds(c, tl.fps) + c.media.info["tc"]) * tl.fps) + cut
            )  # in timeline frames, a fraction when the source frame falls between
            kids.append(
                _item(
                    "Clip.2",
                    c.name,
                    _range(start, c.dur - cut, fps),
                    media_references={"DEFAULT_MEDIA": ref(c.media)},
                    active_media_reference_key="DEFAULT_MEDIA",
                )
            )
            at = c.end
        return _item("Track.1", name, None, children=kids, kind=kind)

    tracks = [
        track(t, "Video", [c for c in tl.on_track(t) if c.kind != "audio"])
        for t in tl.tracks("V")
    ]
    tracks.append(
        track(
            "A1",
            "Audio",
            [
                c
                for c in tl.clips
                if c.kind == "av" or (c.track == "A1" and c.kind == "audio")
            ],
        )
    )
    for t in tl.tracks("A"):
        if t != "A1":
            tracks.append(track(t, "Audio", tl.on_track(t)))
    marks = [
        {
            "OTIO_SCHEMA": "Marker.2",
            "metadata": {},
            "name": text,
            "color": "PURPLE" if chapter else "RED",
            "comment": "",
            "marked_range": _range(f, 0, fps),
        }
        for f, text, chapter in sorted(tl.markers)
    ]
    stack = _item("Stack.1", "tracks", None, children=tracks)
    stack["markers"] = marks
    doc = {
        "OTIO_SCHEMA": "Timeline.1",
        "metadata": {},
        "name": tl.name,
        "global_start_time": _rtime(0, fps),
        "tracks": stack,
    }
    return [(f"{stem}.otio", json.dumps(doc, indent=2, ensure_ascii=False) + "\n")]


# ------------------------------------------------------------------ README

README = """Timelines: the same cut as the video, to change in an editor
==========================================================

Final Cut Pro      File > Import > XML... > <name>.fcpxml
Premiere Pro       File > Import... > <name>.xml
DaVinci Resolve    File > Import > Timeline... > <name>.fcpxml (or .xml, .otio)
Avid, Pro Tools    <name>.xml, or the .edl
Anything else      <name>.edl (one video track per file), <name>.otio

The footage is in media/. If the editor says a file is missing (the folder
moved, or it came from another computer), point it at the media folder:
Final Cut Pro: File > Relink Files; Premiere: Locate; Resolve: Relink Media.
On the Mac, prod relink <folder> fixes the paths in every file at once.

Left to the editor: loudness, fades and cross-fades, crop to face, burned-in
captions (use the .srt next to the video), the colour.

ไทม์ไลน์: งานตัดต่อชุดเดียวกับวิดีโอ แต่เปิดแก้ต่อในโปรแกรมตัดต่อได้
Final Cut Pro: File > Import > XML แล้วเลือก .fcpxml
Premiere: File > Import แล้วเลือก .xml   DaVinci: File > Import > Timeline
ถ้าโปรแกรมหาไฟล์ไม่เจอ ให้ชี้ไปที่โฟลเดอร์ media แล้วมันจะหาไฟล์ที่เหลือเอง
"""


def write_readme(tdir):
    p = pathlib.Path(tdir, "README.txt")
    if not p.exists():
        p.write_text(README, encoding="utf-8")


# ------------------------------------------------------- for the edit tools


def safely(fn, *args, **kw):
    """Run a timeline step; a failure is printed, never stops the job."""
    if not enabled():
        return None
    try:
        return fn(*args, **kw)
    except Exception as e:  # noqa: BLE001 - the video is what the job is for
        print(f"timeline: not written ({type(e).__name__}: {e})", file=sys.stderr)
        return None


def cut_list(path, fps, w, h, pieces, out, stem, conform="fit"):
    """One file cut into pieces, each (first frame, end frame) at fps, joined
    end to end on V1 with their sound (jumpcut, textcut)."""

    def go():
        fps_ = Fraction(fps)
        tl = Timeline(stem, fps_, w, h, out, conform)
        for f0, f1 in pieces:
            tl.clip(path, Fraction(f0) / fps_, Fraction(f1 - f0) / fps_)
        return tl.write()

    return safely(go)


# ---------------------------------------------------------- render helpers


def alpha_overlay(ass, dest, w, h, fps, seconds, fontsdir=None):
    """An .ass file drawn on a transparent picture: a ProRes 4444 .mov that
    sits on the track above, so a lower third stays a separate clip.

    libass leaves the alpha of the picture it draws on as it was, so the text
    is drawn twice, on black and on white: where the two differ the picture
    is see-through by that much (alpha = 1 - (white - black)), and the colour
    is the drawing on black divided by that alpha."""
    fps = Fraction(fps)
    flt = f"ass={_ff_path(ass)}"
    if fontsdir:
        flt += f":fontsdir={_ff_path(fontsdir)}"
    bg = f"s={w}x{h}:r={fps.numerator}/{fps.denominator}:d={seconds:.3f}"
    graph = (
        f"color=c=black:{bg},format=rgb24,{flt},format=gbrp,split[b][b2];"
        f"color=c=white:{bg},format=rgb24,{flt},format=gbrp[w];"
        "[w][b2]blend=all_expr='255-(A-B)',extractplanes=g[a];"
        "[b][a]alphamerge,format=gbrap,unpremultiply=inplace=1,format=yuva444p10le[v]"
    )
    cmd = [
        "ffmpeg", "-hide_banner", "-loglevel", "error", "-nostdin", "-y",
        "-filter_complex", graph, "-map", "[v]",
        "-c:v", "prores_ks", "-profile:v", "4444", "-alpha_bits", "16",
        "-pix_fmt", "yuva444p10le", str(dest),
    ]  # fmt: skip
    subprocess.run(cmd, check=True)
    return dest


def _ff_path(p):
    """A path inside an ffmpeg filter argument."""
    return (
        str(p)
        .replace("\\", "\\\\")
        .replace(":", "\\:")
        .replace("'", "\\'")
        .replace(",", "\\,")
    )


def relink_text(text, folder, localhost_ok=True):
    """Every media path in a timeline's text pointed at <folder>/media/."""
    import re

    url = urllib.parse.quote(str(pathlib.Path(folder).resolve() / "media")) + "/"
    text = re.sub(
        r"(file://(?:localhost)?)/[^\"<>\s]*/media/",  # the last /media/
        lambda m: m.group(1) + url,
        text,
    )
    return text


if __name__ == "__main__":  # prod-relink on WSL: python3 prod_timeline.py relink <dir>
    if len(sys.argv) == 3 and sys.argv[1] == "relink":
        d = pathlib.Path(sys.argv[2])
        for f in d.rglob("*"):
            if f.suffix in (".fcpxml", ".xml", ".otio") and f.parent.name == "timeline":
                f.write_text(
                    relink_text(f.read_text(encoding="utf-8"), f.parent),
                    encoding="utf-8",
                )
                print(f"relinked {f}")
    else:
        sys.exit(__doc__)
