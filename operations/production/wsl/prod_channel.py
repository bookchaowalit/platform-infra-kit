"""Everything to open a channel with, except the opening itself: pictures, texts and a list of steps.

  prod-ai channelkit <project> <out>     push channel.yaml, and a picture for the face of the channel if there is one

channel.yaml:
  name: ก้านเล่าเรื่อง
  handles: [kanlaorueang, kan.laorueang]    the one wanted, then the others when it is taken
  about: one or two sentences: what it tells, for whom
  short: the same in at most 80 letters
  color: "#168a5b"
  series: kan                 the people of a series (prod series) stand on the pictures; or  picture: face.png
  platforms: [youtube, tiktok, instagram, facebook]
  tagline: under the name on the wide pictures
  first: [the titles of the first clips, in their order]
  start: 2027-01-05           the day of the first one
  every: 2                    days between two clips
  time: "19:00"
  ai_voice: true              the voices are made by a machine: the steps say what follows from that

Makes profile.png (800, for a round frame), youtube_banner.png, facebook_cover.png, watermark.png, cover.png (behind a clip's title),
kit.jpg (all of them as they will be seen), texts.txt (name, handle and about for each platform, counted) and
steps.txt (what the owner does, in order). It opens no account, posts nothing and asks for no password."""

import datetime
import os
import pathlib
import re
import sys
import tempfile

import prod_scene as ps
from prod_3d import fail

KEYS = {"name", "handles", "about", "short", "color", "series", "picture", "platforms", "tagline", "first", "start", "every", "time", "ai_voice"}  # fmt: skip
CALLED = {"youtube": "YouTube", "tiktok": "TikTok", "instagram": "Instagram", "facebook": "เพจ Facebook"}  # fmt: skip
# the most letters of a name, a handle and an about; the app has the last word
MOST = {"youtube": (100, 30, 1000), "tiktok": (30, 24, 80), "instagram": (30, 30, 150), "facebook": (75, 50, 101)}  # fmt: skip
HANDLE = {"youtube": r"[a-z0-9._-]{3,30}", "tiktok": r"[a-z0-9._]{2,24}", "instagram": r"[a-z0-9._]{1,30}", "facebook": r"[a-z0-9.]{5,50}"}  # fmt: skip
BANNER, COVER = (2560, 1440), (1640, 624)
SEEN = (1235, 338)  # of a banner, whatever it is looked at on


def read(text):
    v = ps.table(ps.load_yaml(text, "channel.yaml"), "channel.yaml", KEYS)
    out = {}
    for k in ("name", "about"):
        if not isinstance(v.get(k), str) or not v[k].strip():
            fail(f"channel.yaml: {k}: is missing")
    for k in ("name", "about", "short", "tagline", "series", "picture"):
        if v.get(k) is not None and not isinstance(v[k], str):
            fail(f"channel.yaml: {k}: words, not {v[k]!r}")
        out[k] = (v.get(k) or "").strip()
        if k != "picture":  # the name of a file is as it is
            out[k] = " ".join(out[k].split())
    if bool(out["series"]) == bool(out["picture"]):
        fail("channel.yaml: series: or picture:, one of the two, for the face of the channel")  # fmt: skip
    if "/" in out["picture"] or out["picture"].startswith("."):
        fail("channel.yaml: picture: the name of a pushed file")
    out["color"] = str(v.get("color", "#168a5b"))
    if not re.fullmatch(r"#[0-9A-Fa-f]{6}", out["color"]):
        fail(f"channel.yaml: color: #rrggbb in quotes, not {out['color']}")
    for k, usual in (("handles", []), ("first", []), ("platforms", list(CALLED))):
        rows = v.get(k, usual) or []
        if not isinstance(rows, list) or not all(isinstance(x, str) for x in rows):
            fail(f"channel.yaml: {k}: a list of words")
        out[k] = rows
    if not out["platforms"]:
        fail("channel.yaml: platforms: at least one")
    for x in out["platforms"]:
        if x not in CALLED:
            fail(f"channel.yaml: platforms: {', '.join(CALLED)}, not {x}")
    out["handles"] = [x.lower().lstrip("@") for x in out["handles"]]
    out["every"] = int(ps.number(v.get("every", 2), "channel.yaml: every", 1, 60))
    out["time"] = str(v.get("time", "19:00"))
    if not re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", out["time"]):
        fail(f'channel.yaml: time: "19:00" in quotes, not {out["time"]}')
    out["start"] = v.get("start")
    if out["start"] is not None:
        try:
            out["start"] = datetime.date.fromisoformat(str(out["start"]))
        except ValueError:
            fail(f"channel.yaml: start: a day like 2027-01-05, not {out['start']}")
    out["ai_voice"] = v.get("ai_voice", False)
    if not isinstance(out["ai_voice"], bool):
        fail("channel.yaml: ai_voice: true or false")
    return out


# ---------- texts ----------


def about_for(c, platform):
    most = MOST[platform][2]
    return next((x for x in (c["about"], c["short"]) if x and len(x) <= most), None)


def texts(c):
    out, wrong = [], []
    for p in c["platforms"]:
        name, handle, most = MOST[p]
        out += [f"== {CALLED[p]} ==", f"ชื่อ: {c['name']}  ({len(c['name'])}/{name})"]
        if len(c["name"]) > name:
            wrong.append(f"{CALLED[p]}: ชื่อยาวเกิน {name} ตัว")
        good = [x for x in c["handles"] if re.fullmatch(HANDLE[p], x)]
        out.append(f"ชื่อผู้ใช้: {'  หรือ  '.join('@' + x for x in good) or '-'}  (ไม่เกิน {handle} ตัว ว่างหรือไม่รู้ตอนสมัคร)")  # fmt: skip
        if c["handles"] and not good:
            wrong.append(f"{CALLED[p]}: ชื่อผู้ใช้ที่ให้มาใช้ไม่ได้ (a-z 0-9 จุด ไม่เกิน {handle} ตัว)")  # fmt: skip
        text = about_for(c, p)
        out += [f"คำแนะนำตัว ({len(text)}/{most}):", text, ""] if text else ["คำแนะนำตัว: ยังไม่มี", ""]  # fmt: skip
        if not text:
            wrong.append(f"{CALLED[p]}: ไม่มีคำแนะนำตัวที่สั้นกว่า {most} ตัว: เขียน short: ให้สั้นลง")  # fmt: skip
    return "\n".join([*(f"ต้องแก้: {x}" for x in wrong), *([""] if wrong else []), *out]), wrong  # fmt: skip


def steps(c):
    pictures = {"youtube": "profile.png, youtube_banner.png และลายน้ำ watermark.png", "tiktok": "profile.png", "instagram": "profile.png", "facebook": "profile.png และ facebook_cover.png"}  # fmt: skip
    own = {
        "youtube": ["เข้า YouTube ด้วยบัญชี Google ที่จะใช้กับช่องนี้ แล้วสร้างช่องใหม่ (คนละช่องกับช่องส่วนตัว)", "ยืนยันเบอร์โทรใน YouTube Studio เพื่อใส่ภาพปกเองได้", "กลุ่มผู้ชม: เลือกตามจริงว่าทำเพื่อเด็กหรือไม่ การ์ตูนไม่ได้แปลว่าทำเพื่อเด็กเสมอไป"],
        "tiktok": ["สมัครบัญชีใหม่ในแอป", "เมื่อแอปขอดูรายชื่อในโทรศัพท์ ให้กดไม่อนุญาตถ้าไม่อยากให้คนรู้จักเห็น"],
        "instagram": ["สมัครบัญชีใหม่ในแอป แล้วเปลี่ยนเป็นบัญชีมืออาชีพ", "ตรวจว่าโปรไฟล์ไม่แสดงอีเมลหรือเบอร์โทรส่วนตัว"],
        "facebook": ["สร้างเพจใหม่จากบัญชีของคุณ", "อย่ากดเชิญเพื่อนถ้าไม่อยากให้คนรู้จักเห็น"],
    }  # fmt: skip
    out = [f"เปิดช่อง {c['name']}: ขั้นตอนที่คุณทำเอง", "ระบบไม่สมัครบัญชี ไม่ถามรหัสผ่าน และไม่โพสต์ให้เอง", ""]  # fmt: skip
    i = 1
    for p in c["platforms"]:
        out.append(f"{i}. {CALLED[p]}")
        rows = [*own[p], f"คัดลอกชื่อและคำแนะนำตัวจาก texts.txt แล้วใส่ {pictures[p]}", "เปิดการยืนยันตัวตนสองขั้น"]  # fmt: skip
        out += [f"   [ ] {x}" for x in rows]
        i += 1
    logins = dict.fromkeys("meta" if p in ("instagram", "facebook") else p for p in c["platforms"])  # fmt: skip
    out += [f"{i}. ต่อกับระบบโพสต์ (ทำเมื่ออยากให้ระบบช่วยโพสต์)", *(f"   [ ] เปิด Terminal แล้วรัน  prod post auth {x}" for x in logins), "   [ ] ล็อกอินด้วยบัญชีของช่องนี้ ไม่ใช่บัญชีส่วนตัว",
            "   [ ] ก่อนโพสต์ทุกครั้ง ระบบแสดงแผนให้ดูก่อน และรอคุณอนุมัติ"]  # fmt: skip
    i += 1
    out += [f"{i}. ก่อนลงคลิปแรก", "   [ ] ดูคลิปในโทรศัพท์จริงทั้งเปิดและปิดเสียง", "   [ ] ถ้าแอปถามว่าใช้ AI ทำหรือไม่ ให้ตอบตามจริง"]  # fmt: skip
    if c["ai_voice"]:
        out.append("   [ ] เสียง AI ไทยที่ใช้อยู่ห้ามใช้กับงานหารายได้: ก่อนเปิดรับรายได้หรือรับสปอนเซอร์ ให้เปลี่ยนเป็นเสียงอัดจริง (RECORD=1)")  # fmt: skip
    if c["first"]:
        out += ["", "ลำดับคลิปแรก ๆ" + ("" if c["start"] else " (ใส่ start: เพื่อให้มีวันที่)")]  # fmt: skip
        for k, title in enumerate(c["first"]):
            day = c["start"] + datetime.timedelta(days=k * c["every"]) if c["start"] else None  # fmt: skip
            out.append(f"   {k + 1}. {f'{day.isoformat()} {c['time']}  ' if day else ''}{title}")  # fmt: skip
    out += ["", "ขนาดภาพและจำนวนตัวอักษรของแต่ละแอปเปลี่ยนได้ ถ้าแอปบอกไม่ตรงกับที่นี่ ให้เชื่อแอป"]
    return "\n".join(out) + "\n"


# ---------- pictures ----------


def people(c, src):
    """[picture with a transparent ground, cut to what is in it], the most important first."""
    from PIL import Image, ImageOps

    if c["picture"]:
        f = src / c["picture"]
        if not f.is_file():
            fail(f"channel.yaml: picture: {c['picture']} is not in the project")
        with Image.open(f) as im:
            return [clear(ImageOps.exif_transpose(im).convert("RGBA"))]
    import prod_stickman as sm
    import prod_stickman_series as library

    cast = list(library.load(c["series"])["cast"])[:2]
    out = []
    with tempfile.TemporaryDirectory() as tmp:
        for who, move in zip(cast, ("wave", "stand")):
            # on grey, which none of them wears: the cut is clean
            data, _s = library.expand({"series": c["series"], "cast": [who], "size": "1080x1920", "fps": 24, "place": {"kind": "studio", "color": "#9aa0a6", "time": "day"},
                                       "shots": {"a": {"seconds": 2, "do": move, "mood": "happy", "camera": "front", "tags": False}}})  # fmt: skip
            spec = sm.read_story(data, src)
            folder = pathlib.Path(tmp, who)
            folder.mkdir()
            sm.drawn(spec, "a", folder, f"{who} for the pictures", only=[25])
            with Image.open(folder / "0025.png") as im:
                out.append(clear(im.convert("RGBA")))
            print(f"{who}: drawn", flush=True)
    return out


def clear(im):
    if im.getchannel("A").getextrema()[0] > 250:
        from prod_ai import MODELS

        os.environ.setdefault("U2NET_HOME", str(MODELS / "rembg"))
        from rembg import new_session, remove

        im = remove(im, session=new_session("birefnet-general"))
    box = im.getchannel("A").point(lambda a: 255 * (a > 40)).getbbox()
    if not box:
        fail("nothing is left of the picture without its background: push one that is cut out already")  # fmt: skip
    return im.crop(box)


def tall(im, high):
    from PIL import Image

    return im.resize((max(1, round(im.width * high / im.height)), round(high)), Image.LANCZOS)  # fmt: skip


def profile(one, back, size=800):
    """The head and the shoulders, inside the circle that the apps cut."""
    im = back((size, size))
    top = one.crop((0, 0, one.width, round(min(one.height, one.width * 1.15))))
    k = min(size * 0.86 / top.height, size * 0.8 / top.width)
    top = tall(top, top.height * k)
    im.paste(top, ((size - top.width) // 2, size - top.height), top)
    return im


def wide(cast, c, back, size, seen):
    """The name in the middle, the people beside it; all of it in the part that is always seen."""
    import prod_stickman_cards as cards

    im = back(size)
    w, h = seen
    ink = cards.ink_on(tuple(int(c["color"][i : i + 2], 16) for i in (1, 3, 5)))
    rows = [cards.text_picture(c["name"], round(w * 0.56), round(h * 0.34), 1, ink)]
    if c["tagline"]:
        rows.append(cards.text_picture(c["tagline"], round(w * 0.56), round(h * 0.135), 2, ink))  # fmt: skip
    if None in rows:
        fail("channel.yaml: name: or tagline: does not fit on the wide pictures: fewer words")  # fmt: skip
    gap = round(h * 0.05)
    y = (size[1] - sum(x.height for x in rows) - gap * (len(rows) - 1)) // 2
    for x in rows:
        im.paste(x, ((size[0] - x.width) // 2, y), x)
        y += x.height + gap
    for one, side in zip(cast, (-1, 1)):
        # the head in the part that is seen, beside the name; the body under it as far as the picture goes
        big = tall(one, one.height * min(h * 0.98, w * 0.21) / one.width)
        x = size[0] // 2 + side * (w // 2 - big.width // 2) - big.width // 2
        im.paste(big, (x, (size[1] - round(min(h, big.width * 1.2))) // 2), big)
    return im


def make(src, out):
    from PIL import Image, ImageDraw
    from prod_stickman_cards import ground

    src, out = pathlib.Path(src), pathlib.Path(out)
    f = src / "channel.yaml"
    if not f.is_file():
        fail("push channel.yaml: the name, the handles and the about of the channel (prod howto channelkit)")  # fmt: skip
    c = read(f.read_text(encoding="utf-8-sig"))
    out.mkdir(parents=True, exist_ok=True)
    color = tuple(int(c["color"][i : i + 2], 16) for i in (1, 3, 5))
    words, wrong = texts(c)
    (out / "texts.txt").write_text(words + "\n", encoding="utf-8")
    (out / "steps.txt").write_text(steps(c), encoding="utf-8")
    cast = people(c, src)

    def back(size):
        return ground(size, color)

    face = profile(cast[0], back)
    face.save(out / "profile.png")
    banner = wide(cast, c, back, BANNER, SEEN)
    banner.save(out / "youtube_banner.png")
    cover = wide(cast, c, back, COVER, (1130, 400))
    cover.save(out / "facebook_cover.png")
    mark = Image.new("L", (600, 600), 0)
    ImageDraw.Draw(mark).ellipse((0, 0, 599, 599), fill=255)
    small = face.resize((600, 600), Image.LANCZOS).convert("RGBA")
    small.putalpha(mark)
    small.resize((150, 150), Image.LANCZOS).save(out / "watermark.png")
    behind = back((1080, 1920))
    one = tall(cast[0], 1100)
    behind.paste(one, ((1080 - one.width) // 2, 1920 - 1000), one)
    behind.save(out / "cover.png")
    page = Image.new("RGB", (1500, 1120), "#eef0f3")
    page.paste(small.resize((260, 260), Image.LANCZOS), (40, 40), small.resize((260, 260), Image.LANCZOS))  # fmt: skip
    page.paste(small.resize((80, 80), Image.LANCZOS), (330, 130), small.resize((80, 80), Image.LANCZOS))  # fmt: skip
    shown = banner.resize((960, 540), Image.LANCZOS)
    d = ImageDraw.Draw(shown)
    a, b = (960 - SEEN[0] * 960 / 2560) / 2, (540 - SEEN[1] * 960 / 2560) / 2
    d.rectangle((a, b, 960 - a, 540 - b), outline="white", width=2)
    page.paste(shown, (500, 40))
    page.paste(cover.resize((960, 365), Image.LANCZOS), (500, 620))
    page.paste(behind.resize((394, 700), Image.LANCZOS), (50, 360))
    page.save(out / "kit.jpg", quality=90)
    print("\n".join([*(f"ต้องแก้: {x}" for x in wrong), "profile.png youtube_banner.png facebook_cover.png watermark.png cover.png; read steps.txt: opening the accounts is yours"]), flush=True)  # fmt: skip


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    make(sys.argv[1], sys.argv[2])
