"""prod-ai selftest: run the quick tools on small made-up files to see that they
still work, after prod update or a driver or package change.

  prod-ai selftest [ONLY=a,b] [KEEP=1]       (from the Mac: prod selftest)

The files are made in a temporary folder: two 4 s test videos with a tone, one
with a subtitle file, a logo, a photo, three drawings and a click track. Each
tool runs as a job would (prod-ai, the same libraries and settings) and passes
when it ends without an error and writes the files it should. qc then checks
the levelled videos. The GPU check only asks the libraries whether they see the
card; no model is loaded, so it does not need the GPU queue.

The tools that load big models (Whisper, SDXL, Wan, ...) are not run: they take
minutes each. About 2 minutes in all on the CPU.

Settings:
  ONLY=loudness,grade   only these checks (names as in the table)
  KEEP=1                keep the folder with the inputs and results
Exit 1 when a check fails.
"""

import os
import pathlib
import shutil
import subprocess
import sys
import tempfile
import time

PROD_AI = pathlib.Path.home() / ".local/bin/prod-ai"
TIMEOUT = 300  # seconds a tool may take

# name, input folder, settings, files it must write (globs)
CHECKS = [
    ("feed", "feed", {}, ["feed_report.csv", "feed_sheet.jpg"]),
    ("tokens", "tok", {}, ["tokens.json", "tokens.css", "styleguide.html"]),
    ("wireframe", "wf", {}, ["prototype.html", "flow.txt"]),
    ("story", "story", {}, ["story.html", "story.twee", "story_map.txt"]),
    ("arview", "m3d", {"POSTER": "0"}, ["ar.zip", "arview.txt"]),
    ("web3d", "m3d", {"VIDEO": "0"}, ["web3d.zip", "web3d/cube/poster.jpg"]),
    ("config3d", "m3d", {}, ["config3d.zip", "pictures/cube/*.jpg"]),
    ("webmotion", "wm", {}, ["webmotion.zip", "webmotion_phone.png"]),
    ("playable", "wm", {"VIDEO": "0"}, ["playable_catch.html"]),
    ("dataclip", "chart", {"DURATION": "4"}, ["sales_clip.mp4", "sales_clip.jpg"]),
    ("ebook", "book", {}, ["book.epub", "book_A5.pdf", "book_cover.jpg"]),
    ("worksheet", "ws", {}, ["worksheet.pdf", "worksheet_key.pdf", "worksheet.png"]),
    ("chart", "chart", {}, ["sales.png", "sales.svg", "dashboard.html"]),
    ("optimize3d", "m3d", {"TRIS": "100"}, ["cube_opt.glb", "optimize3d.txt"]),
    ("export3d", "m3d", {"TO": "glb,stl"}, ["cube.glb", "cube.stl"]),
    (
        "scene",
        "m3d",
        {"SAMPLES": "1", "UNREAL": "1"},
        [
            "s01.png",
            "scene.json",
            "exr/s01.exr",
            "usd/s01/s01.usdc",
            "unreal/scene.json",
        ],
    ),
    (
        "stickman",
        "man",
        {"SAMPLES": "1", "QUALITY": "0.1", "UNSEEN": "1"},
        ["man_stickman.mp4", "captions.ass", "shots/s01.blend", "check.jpg"],
    ),
    (
        "photostory",
        "pho",
        {},
        ["pho_photostory.mp4", "captions.ass", "shots/s02.mp4", "check.jpg"],
    ),
    ("storyboard", "pre", {}, ["storyboard.pdf", "shots.csv"]),
    ("shotlist", "pre", {}, ["shotlist.csv", "callsheet.html"]),
    ("optimize", "img", {}, ["photo.webp", "photo_web.jpg", "optimize.txt"]),
    ("variants", "img", {"TITLES": "หนึ่ง||สอง"}, ["variants.jpg", "variants.txt"]),
    ("abtest", "ab", {}, ["abtest.txt"]),
    ("brandcheck", "img", {"PALETTE": "#000000"}, ["brandcheck.txt"]),
    ("a11y", "img", {}, ["a11y.txt", "photo_colourblind.jpg"]),
    ("keyframe", "kf", {}, ["keyframes.mp4", "keyframes.json"]),
    (
        "logomotion",
        "img",
        {"STYLE": "pop"},
        ["logo_pop.mp4", "logo_pop.json", "logo_pop.gif"],
    ),
    ("lottie", "kf", {}, ["keyframes.json", "keyframes_lottie.html"]),
    (
        "kinetictext",
        "img",
        {"TEXT": "ทดสอบ *ข้อความ* เคลื่อนไหว"},
        ["kinetic.mp4", "kinetic_alpha.mov"],
    ),
    ("explainer", "kf", {}, ["explainer.mp4"]),
    ("character2d", "pup", {"SECONDS": "1"}, ["char_idle.mp4", "char_rig.jpg"]),
    (
        "anime",
        "ani",
        {},
        [
            "c01.mp4",
            "layers/c01/*_rain.mov",
            "psd/c01.psd",
            "sheets/c01.xdts",
            "cels/hero/moods.jpg",
            "acting/c01/hero.csv",
        ],
    ),
    (
        "brandguide",
        "img",
        {"BRAND_NAME": "ทดสอบ"},
        ["brandguide.pdf", "brand_colors.css"],
    ),
    ("moodboard", "img", {"TITLE": "ทดสอบ"}, ["moodboard.jpg", "palette.txt"]),
    ("catalog", "cat", {}, ["catalog.pdf", "catalog_01.png"]),
    (
        "brochure",
        "bro",
        {},
        ["brochure_outside.png", "brochure_inside.png", "brochure.pdf"],
    ),
    ("stationery", "card", {}, ["letterhead.pdf", "letterhead.docx", "signature.html"]),
    (
        "packaging",
        "img",
        {"SIZE": "50x30x80"},
        ["box_dieline.pdf", "box_print.pdf", "box_mockup.jpg"],
    ),
    (
        "iconset",
        "img",
        {},
        ["icons/favicon.ico", "icons/android-512.png", "icons/site.webmanifest"],
    ),
    ("pattern", "img", {"TILE": "400"}, ["pattern_tile.png", "pattern_preview.jpg"]),
    (
        "signage",
        "img",
        {"SIGN": "shelf", "TITLE": "ทดสอบ"},
        ["signage.txt", "*_shelf.jpg"],
    ),
    (
        "grid",
        "img",
        {"GRID": "post"},
        ["grid_post.png", "typescale.png", "typescale.css"],
    ),
    ("contactsheet", "img", {}, ["contactsheet.pdf", "contactsheet.txt"]),
    ("restorephoto", "img", {}, ["photo_restored.jpg", "photo_compare.jpg"]),
    ("mix", "aud", {}, ["mix.wav", "mix.mp3", "mix.txt"]),
    ("master", "aud", {}, ["voice_master.wav", "voice_ab.mp3"]),
    ("eq", "aud", {}, ["voice_eq.wav", "voice_eq_spectrum.png"]),
    ("compressor", "aud", {}, ["voice_comp.wav"]),
    ("deesser", "aud", {}, ["voice_deess.wav"]),
    ("audioalign", "sync", {}, ["align.txt", "b_aligned.wav", "a_synced.mp4"]),
    ("foley", "fol", {}, ["a_foley.mp4", "a_foley.txt"]),
    (
        "soundscape",
        "aud",
        {"SCENE": "rain,wind", "SECONDS": "6"},
        ["soundscape.wav", "soundscape.mp3"],
    ),
    ("midi", "mid", {}, ["jingle.mid", "jingle_preview.wav", "jingle_notes.txt"]),
    ("proxy", "vid", {}, ["a_proxy.mp4", "proxy.txt"]),
    ("scenes", "vid", {}, ["a_scenes.txt", "a_scenes.jpg"]),
    ("chromakey", "key", {}, ["a_key.mov", "a_key_check.jpg"]),
    ("track", "vid", {"BOX": "30,30,60,60"}, ["a_track.csv", "a_track.mp4"]),
    ("composite", "comp", {}, ["a_comp.mp4", "a_comp_check.jpg"]),
    ("restorevideo", "vid", {}, ["a_restored.mp4", "a_compare.mp4"]),
    ("credits", "cred", {}, ["credits.mp4", "credits_alpha.mov", "credits_check.jpg"]),
    ("hdr", "img", {}, ["hdr.jpg"]),
    ("cull", "img", {}, ["cull.txt", "keep"]),
    ("retouch", "img", {}, ["photo_retouch.jpg", "photo_compare.jpg"]),
    (
        "menu",
        "menu",
        {},
        ["menu_a4_01.png", "menu_a4_01_print.pdf", "menu_post_01_4x5.jpg"],
    ),
    ("infographic", "info", {}, ["facts.png", "facts.jpg"]),
    (
        "namecard",
        "card",
        {},
        ["card01_front.png", "card01_back_print.pdf", "namecards.jpg"],
    ),
    (
        "sticker",
        "stick",
        {"CUT": "0"},
        ["line_stickers.zip", "line/01.png", "line/main.png", "whatsapp/01.webp"],
    ),
    ("webtoon", "toon", {}, ["ep_strip.png", "ep_001.jpg", "ep_thumb.jpg", "ep.html"]),
    (
        "slides",
        "deck",
        {},
        ["deck.pptx", "deck.pdf", "deck_01_16x9.jpg", "deck_sheet.jpg"],
    ),
    ("loudness", "vid", {}, ["a_loud.mp4", "b_loud.mp4"]),
    ("stable", "vid", {}, ["a_stable.mp4", "a_compare.mp4"]),
    ("uipop", "vid", {"TEXT": "ทดสอบ"}, ["a_ui.mp4", "a_check.jpg"]),
    (
        "mograph",
        "vid",
        {"TITLE": "ทดสอบ|ภาษาไทย", "PRICE": "99|199", "ALPHA": "0"},
        ["a_mograph.mp4", "mograph_check.jpg"],
    ),
    ("grade", "vid", {"LUT": "film"}, ["a_graded.mp4", "a_grade.cube", "grade.jpg"]),
    ("reframe", "vid", {}, ["a_9x16.mp4"]),
    ("blur", "vid", {}, ["a_blur.mp4", "a_check.jpg"]),
    ("thumb", "vid", {"TITLE": "ทดสอบ"}, ["a_thumb1.jpg"]),
    ("screen", "vid", {}, ["a_screen.mp4", "a_zooms.txt"]),
    (
        "assemble",
        "vid",
        {"TITLE": "ทดสอบ"},
        ["*_edit.mp4", "chapters.txt", "timeline/*_edit.fcpxml", "timeline/*_edit.xml"],
    ),
    ("captions", "cap", {}, ["a_captions.mp4"]),
    (
        "beatcut",
        "beat",
        {"TRACK": "song.wav", "LENGTH": "6"},
        ["*_beatcut.mp4", "timeline/*_beatcut.fcpxml", "timeline/*_beatcut.otio"],
    ),
    ("vector", "img", {}, ["logo.svg", "logo.pdf"]),
    ("lineart", "img", {}, ["logo_lineart.png"]),
    ("print", "img", {}, ["logo_print.pdf", "logo_proof.jpg"]),
    ("layout", "img", {"TITLE": "ทดสอบ"}, ["*_post.jpg"]),
    ("mockup", "img", {"ON": "mug"}, ["logo_mug.jpg"]),
    ("animate", "anim", {"FPS": "6"}, ["*.mp4", "*.gif"]),
]
EXTRA = ["qc", "gpu"]  # checks that are not a tool run


def ff(*args):
    subprocess.run(
        ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", *args], check=True
    )


def make_inputs(base):
    for d in (
        "vid",
        "cap",
        "img",
        "beat",
        "anim",
        "deck",
        "toon",
        "stick",
        "card",
        "info",
        "feed",
        "story",
        "wf",
        "tok",
        "chart",
        "ws",
        "book",
        "m3d",
        "ab",
        "pre",
        "pup",
        "ani",
        "man",
        "pho",
        "kf",
        "bro",
        "cat",
        "mid",
        "fol",
        "sync",
        "aud",
        "cred",
        "comp",
        "key",
        "menu",
    ):
        (base / d).mkdir()
    for name, hz in (("a", 440), ("b", 660)):
        ff("-f", "lavfi", "-i", "testsrc2=s=640x360:r=30:d=4",
           "-f", "lavfi", "-i", f"sine=f={hz}:d=4",
           "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest",
           str(base / "vid" / f"{name}.mp4"))  # fmt: skip
    shutil.copy(base / "vid/a.mp4", base / "cap/a.mp4")
    ff("-f", "lavfi", "-i", "color=c=red@0.5:s=200x200,format=rgba", "-frames:v", "1", str(base / "ani/hero.png"))  # fmt: skip
    (base / "ani/anime.yaml").write_text(
        "size: 320x180\ncels: {hero: {file: hero.png, height: 90, shade: 0.5, joints: {arm: {at: [100, 100], to: [180, 100]}},"
        " face: {eyes: [[70, 70, 30, 16], [130, 70, 30, 16]], mouth: [100, 140, 40]}}}\n"
        "effects: {rain: {kind: rain}}\n"
        "shots: {c01: {seconds: 0.5, use: {hero: {wave: 4, bend: {arm: 20}, face: {mood: joy}}, rain: {}}}}\n",
        encoding="utf-8",
    )
    (base / "man/stickman.yaml").write_text(
        "size: 180x320\nfps: 4\nplace: {kind: studio}\n"
        "character: {outfit: chef, hair: short}\nfriend: {outfit: party, hair: bun, wear: [crown, blush]}\n"
        "third: {body: elder, outfit: casual}\nintro: ทดสอบ\noutro: {title: จบ, button: ติดตาม}\n"
        "shots: {s01: {seconds: 0.5, do: wave, hold: sign, sign: ทดสอบ, say: ทดสอบ}, "
        "s02: {seconds: 0.5, do: type, fx: exclaim, zoom: 0.2, place: {kind: office}}, "
        "s03: {talk: [{who: me, text: ก, seconds: 0.3}, {who: friend, text: ข, seconds: 0.3}]}, "
        "s04: {seconds: 0.5, camera: crowd, crowd: {count: 8, as: grid, groups: [{count: 2, at: 0.2}]}}, "
        "s05: {seconds: 1, camera: above, place: {kind: city}, city: {groups: [{share: 20}]}}, "
        "s06: {seconds: 1, camera: fly, place: {kind: map}, map: {areas: [{name: เชียงใหม่, up: 2, label: เชียงใหม่, people: 2}]}}, "
        "s07: {seconds: 1.5, chart: {title: ทดสอบ, data: [{label: ก, value: 2}, {label: ข, value: 3}]}}, "
        "s08: {seconds: 1.5, chart: {kind: line, data: [2, 3]}}, s09: {seconds: 1.5, chart: {kind: pie, data: [2, 3]}}, "
        "s10: {seconds: 0.8, number: {to: 25, after: คน}}, "
        "s11: {seconds: 0.8, place: {kind: road, time: day}, friend: wave, ride: {kind: motorbike, driver: friend}, traffic: [{kind: taxi, at: 4, speed: 3}]}, "
        "s12: {seconds: 0.8, look: 2d, mood: love, gaze: left, place: {kind: market, time: day}}, "
        "s13: {seconds: 1, look: 2.5d, transition: slide, place: {kind: kitchen}, friend: stand, third: stand, touch: {do: hug, at: 0.4, who: [me, third]}}, "
        "s14: {seconds: 0.8, transition: circle, place: {kind: park, weather: storm}, hold: umbrella, pet: [dog, {kind: chicken, do: call}]}}\n",
        encoding="utf-8",
    )
    (base / "cap/a.srt").write_text(
        "1\n00:00:00,200 --> 00:00:01,800\nสวัสดีครับ\n\n"
        "2\n00:00:02,000 --> 00:00:03,800\nthis is a test\n",
        encoding="utf-8",
    )
    for name in ("a", "b"):
        shutil.copy(base / f"vid/{name}.mp4", base / f"beat/{name}.mp4")
    ff("-f", "lavfi", "-i", "sine=f=880:d=20",
       "-af", "volume='if(lt(mod(t,0.5),0.06),1,0.05)':eval=frame",
       "-ar", "48000", str(base / "beat/song.wav"))  # fmt: skip
    ff("-f", "lavfi",
       "-i", "color=white:s=800x800,drawbox=x=200:y=200:w=400:h=400:color=black:t=fill",
       "-frames:v", "1", str(base / "img/logo.png"))  # fmt: skip
    ff("-f", "lavfi", "-i", "testsrc=s=1200x900", "-frames:v", "1",
       str(base / "img/photo.jpg"))  # fmt: skip
    shutil.copy(base / "img/photo.jpg", base / "deck/photo.jpg")
    # a pushed picture: SDXL is not started
    shutil.copy(base / "img/photo.jpg", base / "pho/photo.jpg")
    (base / "pho/photostory.yaml").write_text(
        "style: mystery\nsize: 360x640\nmusic: none\nshots:\n"
        "  s01: {seconds: 1, file: photo.jpg, say: ทดสอบ}\n  s02: {seconds: 1, file: photo.jpg, move: still}\n",
        encoding="utf-8",
    )
    shutil.copy(base / "img/photo.jpg", base / "toon/p1.jpg")
    shutil.copy(base / "img/logo.png", base / "stick/01.png")
    (base / "stick/stickers.txt").write_text("01.png: สวัสดี\n", encoding="utf-8")
    ff("-f", "lavfi", "-i", "color=0x20c040:s=640x360:r=30:d=3,drawbox=x=220:y=100:w=200:h=160:color=red:t=fill",
       "-c:v", "libx264", "-pix_fmt", "yuv420p", str(base / "key/a.mp4"))  # fmt: skip
    shutil.copy(base / "vid/a.mp4", base / "comp/a.mp4")
    shutil.copy(base / "img/logo.png", base / "comp/a_over.png")
    (base / "cred/credits.txt").write_text(
        "# ทดสอบ\n\n## ทีมงาน\nกำกับ | บุ๊ค\n\nend: ขอบคุณที่รับชม\n", encoding="utf-8"
    )
    ff("-f", "lavfi", "-i", "sine=f=220:d=4", "-f", "lavfi", "-i", "sine=f=3300:d=4",
       "-filter_complex", "[0][1]amix=inputs=2,volume='0.5+0.4*sin(6*t)':eval=frame", str(base / "aud/voice.wav"))  # fmt: skip
    ff(
        "-f",
        "lavfi",
        "-i",
        "anoisesrc=d=12:c=pink:a=0.4:seed=7",
        "-af",
        "lowpass=f=3000",
        str(base / "sync/rec.wav"),
    )
    ff("-f", "lavfi", "-i", "testsrc2=s=320x240:r=25:d=10", "-ss", "2", "-i", str(base / "sync/rec.wav"),
       "-map", "0:v", "-map", "1:a", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest",
       str(base / "sync/a.mp4"))  # fmt: skip
    shutil.move(base / "sync/rec.wav", base / "sync/b.wav")
    shutil.copy(base / "vid/a.mp4", base / "fol/a.mp4")
    ff("-f", "lavfi", "-i", "sine=f=900:d=0.3", str(base / "fol/ding.wav"))
    (base / "fol/a_foley.txt").write_text(
        "1 | ding.wav\n2.5 | ding.wav | gain=-6 | pan=0.5\n", encoding="utf-8"
    )
    (base / "mid/jingle_melody.txt").write_text(
        "BPM 110\nC4/8 E4/8 G4/4 C5/2\n", encoding="utf-8"
    )
    (base / "cat/catalog.txt").write_text(
        "# ทดสอบ\n## หมวด\n- สินค้า | 99.- | คำอธิบาย | photo.jpg | A-1\n- สินค้าสอง | 199.-\n",
        encoding="utf-8",
    )
    shutil.copy(base / "img/photo.jpg", base / "cat/photo.jpg")
    (base / "bro/brochure.md").write_text(
        "# ปก\nsub: ทดสอบ\n---\n## ข้างใน\n- ข้อหนึ่ง\n", encoding="utf-8"
    )
    shutil.copy(base / "img/logo.png", base / "kf/logo.png")
    (base / "kf/keyframes.txt").write_text(
        'size 640x360 fps 15 length 1.5\nlayer logo = logo.png\nlayer t = text "ทดสอบ" size=40\n'
        "0 logo scale=0\n0.8 logo scale=0.3 ease=back\n0.5 t y=80% opacity=0\n1 t opacity=1\n",
        encoding="utf-8",
    )
    (base / "kf/explainer.txt").write_text(
        "1 | หัวข้อ | logo.png | ข้อหนึ่ง\n1 | ฉากสอง\n", encoding="utf-8"
    )
    ff("-f", "lavfi", "-i", "color=c=blue:s=400x600,format=rgba,geq=r=0:g=0:b=255:a='if(between(X,150,250)*between(Y,250,550),255,0)'",
       "-frames:v", "1", str(base / "pup/body.png"))  # fmt: skip
    ff("-f", "lavfi", "-i", "color=c=orange:s=400x600,format=rgba,geq=r=255:g=150:b=0:a='if(between(X,150,250)*between(Y,120,240),255,0)'",
       "-frames:v", "1", str(base / "pup/head.png"))  # fmt: skip
    (base / "pre/shots.csv").write_text(
        "shot,scene,location,seconds,size,angle,move,action,dialogue,text,sound,cast,props\n"
        "1,1,ร้าน,3,wide,eye,static,หน้าร้าน,,,,,\n2,1,ร้าน,2,close,low,pan,ยิ้ม,สวัสดี,,,คน,แก้ว\n",
        encoding="utf-8",
    )
    (base / "ab/abtest.txt").write_text("A 1200 36\nB 1180 51\n", encoding="utf-8")
    (base / "m3d/cube.obj").write_text(
        "v -1 -1 -1\nv 1 -1 -1\nv 1 1 -1\nv -1 1 -1\nv -1 -1 1\nv 1 -1 1\nv 1 1 1\nv -1 1 1\n"
        "f 1 2 3 4\nf 5 8 7 6\nf 1 5 6 2\nf 2 6 7 3\nf 3 7 8 4\nf 5 1 4 8\n",
        encoding="utf-8",
    )
    (base / "book/book.md").write_text(
        "title: ทดสอบ\nauthor: prod\n\n# บทที่ 1\n\nย่อหน้าแรกของหนังสือ\n\n## หัวข้อ\n\n- ข้อหนึ่ง\n\n# บทที่ 2\n\nจบ\n",
        encoding="utf-8",
    )
    (base / "ws/worksheet.txt").write_text(
        "title: ใบงาน\nq: 1+1 | 2\nmc: สีฟ้า | *blue; red\ntf: ฟ้าสีฟ้า | T\nfill: ฟ้า [สีฟ้า]\nmatch: a = ก\nmatch: b = ข\n",
        encoding="utf-8",
    )
    (base / "wm").mkdir()
    shutil.copy(base / "img/photo.jpg", base / "wm/photo.jpg")
    (base / "wm/webmotion.txt").write_text(
        "# ทดสอบ\nข้อความ\n![ภาพ](photo.jpg)\n# ตัวเลข\nstat: 1,200 | ชิ้น\n",
        encoding="utf-8",
    )
    (base / "chart/sales.csv").write_text(
        "month,sales\nJan,10\nFeb,14\nMar,12\nApr,18\n", encoding="utf-8"
    )
    (base / "tok/tokens.txt").write_text("primary: #e2541c\n", encoding="utf-8")
    (base / "wf/wireframe.txt").write_text(
        "# Home\nnav: Home -> Home | Shop -> Shop\nhero: Hi | there | Go -> Shop\n# Shop\ncards: 2\n",
        encoding="utf-8",
    )
    (base / "story/story.txt").write_text(
        "# A\nhello\n[[on -> B]]\n# B\nthe end\n", encoding="utf-8"
    )
    (base / "feed/feed.csv").write_text(
        "image,title,price,size\nlogo.png,Hello,99.-,square\nlogo.png,สวัสดี,,post\n",
        encoding="utf-8",
    )
    shutil.copy(
        base / "img/logo.png", base / "feed/logo.png"
    )  # the product picture of the rows
    (base / "menu/menu.txt").write_text(
        "# ร้านทดสอบ\nsection อาหาร\n- ข้าวผัด | 60 | ทดสอบ ★\n- ต้มยำ | 80\nnote: ราคารวม VAT\n",
        encoding="utf-8",
    )
    (base / "info/facts.txt").write_text(
        "# ทดสอบ\nstat 80% | ลูกค้า\nstep หนึ่ง | สอง\nbar ยอด | ม.ค. 10 | ก.พ. 20\ncheck ผ่าน\n",
        encoding="utf-8",
    )
    (base / "card/namecard.txt").write_text(
        "company: ทดสอบ\nname: สมชาย\nrole: ผู้จัดการ\nphone: 081-234-5678\n",
        encoding="utf-8",
    )
    (base / "toon/ep.txt").write_text(
        "# ตอนที่ 1\np1.jpg\nbox: เช้าวันจันทร์\nsay tl: สวัสดีครับ\nsfx: ปัง!\n",
        encoding="utf-8",
    )
    (base / "deck/deck.md").write_text(
        "# ทดสอบ\n## สไลด์\n---\n## ข้อ\n- หนึ่ง\n- two\n![](photo.jpg)\n---\n## 50%\nตัวเลข\n",
        encoding="utf-8",
    )
    for k in (1, 2, 3):
        ff("-f", "lavfi",
           "-i", f"color=white:s=400x400,drawbox=x={k * 60}:y=150:w=100:h=100:color=black:t=fill",
           "-frames:v", "1", str(base / f"anim/d{k}.png"))  # fmt: skip


def last_line(text):
    lines = [x for x in text.strip().splitlines() if x.strip()]
    return lines[-1][:140] if lines else ""


def run_tool(base, name, folder, env, want):
    out = base / f"out_{name}"
    out.mkdir()
    log = base / f"{name}.log"
    t0 = time.time()
    try:
        p = subprocess.run(
            [str(PROD_AI), name, str(base / folder), str(out)],
            env={**os.environ, **env},
            check=False,
            capture_output=True,
            text=True,
            timeout=TIMEOUT,
        )
    except subprocess.TimeoutExpired:
        return False, time.time() - t0, f"no result after {TIMEOUT}s"
    log.write_text(p.stdout + p.stderr)
    took = time.time() - t0
    if p.returncode:
        return False, took, f"exit {p.returncode}: {last_line(p.stderr or p.stdout)}"
    missing = [g for g in want if not any(f.stat().st_size for f in out.glob(g))]
    if missing:
        return False, took, f"missing {', '.join(missing)}"
    files = sum(1 for f in out.iterdir() if f.is_file())
    return True, took, f"{files} file(s)"


def run_qc(base):
    """The levelled videos must pass qc's loudness and peak checks."""
    src = base / "out_loudness"
    if not any(src.glob("*.mp4")):
        return False, 0.0, "no levelled videos (loudness failed)"
    t0 = time.time()
    p = subprocess.run(
        [str(PROD_AI), "qc", str(src)],
        check=False,
        capture_output=True,
        text=True,
        timeout=120,
    )
    text = p.stdout + p.stderr
    (base / "qc.log").write_text(text)
    bad = [x.strip() for x in text.splitlines() if "FAIL" in x and "LUFS" in x]
    bad += [x.strip() for x in text.splitlines() if "FAIL" in x and "dBTP" in x]
    if "file(s):" not in text:
        return False, time.time() - t0, last_line(text) or f"exit {p.returncode}"
    if bad:
        return False, time.time() - t0, bad[0][:140]
    return True, time.time() - t0, last_line(text)


GPU_PROBE = r"""
import ctranslate2, onnxruntime, torch
print("torch", torch.cuda.is_available(), torch.cuda.get_device_name(0) if torch.cuda.is_available() else "")
print("ctranslate2", ctranslate2.get_cuda_device_count())
print("onnxruntime", "CUDAExecutionProvider" in onnxruntime.get_available_providers())
"""


def run_gpu(base):
    """The card as Whisper (ctranslate2), rembg (onnxruntime) and torch see it,
    with the CUDA libraries prod-ai puts on the path."""
    t0 = time.time()
    venv = pathlib.Path.home() / ".local/share/prod/ai-venv/bin/python"
    site = subprocess.run(
        [str(venv), "-c", "import sysconfig; print(sysconfig.get_paths()['purelib'])"],
        capture_output=True, text=True, check=True,
    ).stdout.strip()  # fmt: skip
    libs = ":".join(str(p) for p in pathlib.Path(site, "nvidia").glob("*/lib"))
    env = {**os.environ, "LD_LIBRARY_PATH": libs}
    p = subprocess.run(
        [str(venv), "-c", GPU_PROBE], env=env, check=False, capture_output=True, text=True,
        timeout=120,
    )  # fmt: skip
    text = p.stdout + p.stderr
    (base / "gpu.log").write_text(text)
    seen = dict(line.split(" ", 1) for line in p.stdout.splitlines() if " " in line)
    problems = []
    if not seen.get("torch", "").startswith("True"):
        problems.append("torch sees no GPU")
    if seen.get("ctranslate2", "0").strip() in ("", "0"):
        problems.append("Whisper (ctranslate2) sees no GPU")
    if seen.get("onnxruntime", "").strip() != "True":
        problems.append("onnxruntime has no CUDA")
    if p.returncode or problems:
        why = "; ".join(problems) or last_line(text)
        return False, time.time() - t0, why
    return True, time.time() - t0, seen["torch"].split(" ", 1)[-1].strip()


def cli(argv):
    for a in argv:
        if "=" not in a:
            sys.exit(__doc__)
        k, v = a.split("=", 1)
        os.environ[k] = v
    names = [c[0] for c in CHECKS] + EXTRA
    only = [x.strip() for x in os.environ.get("ONLY", "").split(",") if x.strip()]
    unknown = [x for x in only if x not in names]
    if unknown:
        sys.exit(f"ONLY: unknown {', '.join(unknown)} (checks: {', '.join(names)})")
    if "qc" in only and "loudness" not in only:
        only.append("loudness")  # qc checks loudness's videos
    keep = os.environ.get("KEEP", "0") == "1"
    # the tools' own settings must not leak in from the caller
    for k in ("ONLY", "KEEP", "LUFS", "TITLE", "TRACK", "LENGTH", "LUT", "ON", "FPS"):
        os.environ.pop(k, None)
    if "TMPDIR" not in os.environ:  # on the disk: /tmp is in memory, and small
        disk = pathlib.Path.home() / ".cache/prod/tmp"
        disk.mkdir(parents=True, exist_ok=True)
        os.environ["TMPDIR"], tempfile.tempdir = str(disk), None
    base = pathlib.Path(tempfile.mkdtemp(prefix="prod-selftest-"))
    fails = 0
    t_all = time.time()
    try:
        make_inputs(base)
        steps = [(c[0], lambda c=c: run_tool(base, *c)) for c in CHECKS] + [
            ("qc", lambda: run_qc(base)),
            ("gpu", lambda: run_gpu(base)),
        ]
        for name, step in steps:
            if only and name not in only:
                continue
            try:
                ok, took, note = step()
            except (OSError, ValueError, KeyError, subprocess.SubprocessError) as e:
                # a broken check is a failed check
                ok, took, note = False, 0.0, f"{type(e).__name__}: {e}"[:140]
            fails += not ok
            print(
                f"{'ok  ' if ok else 'FAIL'} {name:9} {took:5.0f}s  {note}", flush=True
            )
    finally:
        if keep or fails:
            print(f"files and logs: {base}")
        else:
            shutil.rmtree(base, ignore_errors=True)
    total = time.time() - t_all
    if fails:
        print(
            f"{fails} check(s) failed in {total:.0f}s; see <name>.log in the folder above"
        )
        sys.exit(1)
    print(f"all checks passed in {total:.0f}s")
