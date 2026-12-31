"""prod factory: a finished piece of work from the pushed files, by chaining prod tools.

  prod factory list                                  what each factory makes, step by step
  prod factory <name> <project> [job-name] [KEY=VALUE...]

A factory is a fixed recipe of prod tools (prod tools lists them all). Each
main step takes the files the step before made: a step that makes several
(clips: one long video into three short ones) sends all of them on. A side
step (article, post text, thumbnails) runs on the files of that moment and its
results are kept, but the files going on stay as they were. Every factory ends
with prod qc on what it made, so a file that a platform would refuse is named.

Settings: every setting of the tools in the recipe (KEY=VALUE), and
<STEP>_<KEY>=value for one step only (CLIPS_CLIPS=5, CAPTIONS_STYLE=pop). A
factory's own defaults (clips without burned subtitles, so captions can draw
them) are used unless you give that step's setting yourself.
  SKIP=step,step   steps to leave out (a main step left out sends its input on)
Files pushed with the videos (a script <name>.txt, a music track) reach every
step, as with prod ai autoedit. The ad factory takes every pushed picture as a
product (ONLY= picks them); its text comes from TITLE, SUB, PRICE and CTA, not
a pages.txt, and the logo from the brand kit (prod brand, BRAND=<name>).
A video a side step keeps (ad: the moving clips) is checked by qc too, and
named by its shape (<name>_9x16.mp4) so prod post can find it; its post text
is not written by the factory (prod post --caption, or prod ai posttext on it).
A <name>_mask.png (prod ai edit's) is left out: product cuts the product out itself.

Output: the finished files, what the side steps made, qc.txt (the platform
check of every finished file), steps.txt (time per step) and factory.txt (the
recipe, the settings each step got, and which file came from which).
"""

import glob
import json
import os
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile
import time

# the same as prod_ai's (it is imported only to run, so `prod factory list` needs no AI libraries)
VIDEO = {".mp4", ".mov", ".mkv", ".webm", ".m4v"}
AUDIO = {".mp3", ".wav", ".m4a", ".flac", ".aac", ".ogg"}
IMAGE = {".png", ".jpg", ".jpeg", ".webp", ".tif", ".tiff", ".bmp"}
MEDIA = VIDEO | AUDIO | IMAGE
MODELS = {
    ".glb",
    ".gltf",
    ".fbx",
    ".obj",
    ".usdz",
    ".stl",
}  # 3D files: no app checks them


def voice_rank(note):
    """Of two voices in one job, prod rights has to hear of the one with the stricter terms."""
    text = note.read_text(encoding="utf-8")
    return 2 if '"free"' in text else 1 if '"gemini"' in text else 0


def step(
    tool,
    makes=None,
    side=False,
    on="current",
    keep=(),
    env=None,
    optional=False,
    note="",
    needs=None,
    follows=(),
    least=1,
    once=False,
    share=True,
    carry=(),
    gather=False,
    fixed=None,
    same=None,
    script=True,
    media_extras=True,
    tree=False,
):
    """One step of a recipe. makes: the file names it makes for an input <s>
    (a glob; several matches = several files go on). side: its results are
    kept, not sent on. on: current (the files of that moment) or input (the
    pushed files). keep: globs of files to keep in the result. env: the
    factory's defaults for this step. optional: when it makes nothing, the
    input goes on (otherwise the factory stops). needs: (suffix, shared name):
    the step runs only on the files pushed with a <name><suffix> (which goes
    along under the file's name in the chain), or on all when the shared file
    was pushed; the others go on as they were. follows: suffixes of pushed
    files (<name>.srt) that go along under the file's name in the chain while
    it is still the whole recording. once: a step name; this side step runs on
    one file of the files that step made from the same input (layout: a post
    and a story of one picture), and the others get copies of what it made,
    under their names. carry: suffixes of files a main step makes next to its
    result (<result>.srt) that go to the next step with it. gather: a main step
    that makes one file of all of them (prod ai assemble): `makes` is then a
    plain glob, and the one file goes on, named after the factory. fixed:
    settings the step always gets, over the job's and <STEP>_<KEY> (a white
    product picture for a shop gets no headline, whatever TITLE says)."""
    return {"tool": tool, "makes": makes, "side": side, "on": on, "keep": list(keep),
            "env": dict(env or {}), "optional": optional or bool(needs), "note": note,
            "needs": needs, "follows": tuple(follows), "least": least, "once": once, "share": share,
            "carry": tuple(carry), "gather": gather,
            "fixed": dict(fixed or {}), "same": tuple(same or ()), "script": script, "media_extras": media_extras, "tree": tree}  # fmt: skip


# a fixed translation <name>_<lang>.srt goes with the video under its name in the chain
DUB_SRT = tuple(f"_{x}.srt" for x in ("th", "en", "zh", "ja", "ko", "ar", "da", "de", "el", "es", "fi", "fr", "he",
                                       "hi", "it", "ms", "nl", "no", "pl", "pt", "ru", "sv", "sw", "tr"))  # fmt: skip
ARTICLE = (
    "{s}_article.md",
    "{s}_article.html",
    "{s}_newsletter.txt",
    "{s}_meta.txt",
    "{s}_[0-9].jpg",
    "{s}_[0-9][0-9].jpg",
)  # fmt: skip - its pictures too
POSTTEXT = (
    "{s}_tiktok.txt",
    "{s}_instagram.txt",
    "{s}_facebook.txt",
    "{s}_youtube.txt",
    "{s}_hooks.txt",
)

FACTORIES = {
    "short": {
        "media": "video",
        "does": "a long talking video into short 9:16 clips ready to post: studio sound, the best "
        "moments, pauses cut, animated captions, post text for each platform",
        "takes": "a talking video (a script <name>.txt helps the whole-video steps; clips are transcribed)",
        "steps": [
            step("studio", makes="{s}_studio.*", optional=True, note="speech made studio-clean"),
            step("clips", makes="{s}_clip[0-9][0-9].mp4", env={"SUBS": "0"},
                 note="the best moments as 9:16 clips (subtitles left to captions)"),
            step("jumpcut", makes="{s}_cut.*", optional=True, note="pauses and filler words cut"),
            step("captions", makes="{s}_captions.*", note="animated captions burned in"),
            step("posttext", side=True, keep=POSTTEXT, note="post text for each platform"),
        ],
    },
    "repurpose": {
        "media": "video",
        "does": "one long video into a week of content: the short factory's clips, plus a blog "
        "article, a newsletter and YouTube thumbnails from the whole video",
        "takes": "a long video with speech (a talk, a podcast, a lesson)",
        "steps": [
            step("article", side=True, on="input",
                 keep=ARTICLE,
                 note="a blog article and a newsletter from the whole video"),
            step("thumb", side=True, on="input", keep=("{s}_thumb[0-9].jpg", "{s}_thumbs.txt"),
                 note="YouTube thumbnails from the best frames"),
            step("studio", makes="{s}_studio.*", optional=True, note="speech made studio-clean"),
            step("clips", makes="{s}_clip[0-9][0-9].mp4", env={"SUBS": "0"},
                 note="the best moments as 9:16 clips"),
            step("jumpcut", makes="{s}_cut.*", optional=True, note="pauses and filler words cut"),
            step("captions", makes="{s}_captions.*", note="animated captions burned in"),
            step("posttext", side=True, keep=POSTTEXT, note="post text for each clip"),
        ],
    },
    "promo": {
        "media": "image",
        "does": "product photos into one 9:16 video ad: two scenes of each product, the camera "
        "moving through each, joined with soft transitions and the brand's intro and outro, a "
        "phone-style card with the offer, upbeat music, post text",
        "takes": "1 to 5 product photos; PROMPT='the scene', TITLE (the shop: the intro card and the "
        "card's heading) and the offer as SUB, PRICE and/or CTA; MOOD='..' picks the music; a brand "
        "kit (prod brand) gives the intro and outro logo cards",
        "requires": {
            ("product", "PROMPT"): "PROMPT='the scene' (as prod ai product)",
            ("uipop", "TEXT"): "the offer for the card: SUB, PRICE or CTA (or UIPOP_TEXT)",
        },
        "most": ("product", "COUNT", 2, {"motion": 10}),  # 10 scenes of 4 s: a 40 s ad at most
        "refuse": {"ui.txt": "the card says TITLE, SUB, PRICE and CTA (an old ui.txt would show instead)",
                   "order.txt": "the scenes go in name order (prod ai assemble takes an order.txt)"},
        "steps": [
            step("product", makes="{s}_scene_*.png", env={"ASPECT": "9:16", "SIZE": "0.45"},
                 keep=("{s}_scene_*.png",), note="the product in 9:16 scenes (the stills are kept)"),
            step("motion", makes="{s}_*.mp4", env={"MOVE": "push", "SECONDS": "4", "ASPECT": "9:16"},
                 note="the camera moving through each scene, 4 s"),
            step("assemble", makes="*_edit.mp4", gather=True,
                 env={"ASPECT": "9:16", "XFADE": "0.4", "TRANSITION": "smoothleft", "INTRO": "0"},
                 note="the scenes joined into one ad with soft transitions and the brand end card "
                 "(no intro: the first frame is the cover in the apps; ASSEMBLE_INTRO=auto adds it)"),
            step("uipop", makes="{s}_ui.mp4", env={"TEXT": "{SUB}. {PRICE}. {CTA}"},
                 note="a phone-style notification with the offer, TITLE as its heading"),
            step("music", makes="{s}_music.mp4", env={"MOOD": "upbeat energetic", "FADE": "1.5"},
                 keep=("{s}_music.txt",), note="music from the library under the ad"),
            step("posttext", side=True, keep=POSTTEXT, env={"BRIEF": "{TITLE}. {uipop.TEXT|SUB}"},
                 note="post text for the ad"),
        ],
    },
    "motionad": {
        "media": "image",
        "does": "product photos into 9:16 video ads with motion graphics: the product in a new "
        "scene, the camera moving through it, the headline revealed line by line, the old price "
        "struck out and the new one on a badge, a pulsing button and the brand logo, upbeat music, "
        "post text",
        "takes": "product photos; PROMPT='the scene', TITLE='headline|sub', PRICE='new|old' and "
        "CTA='button|line'; a pushed mograph.txt (prod ai mograph) sets the scenes instead; "
        "MOOD='..' picks the music; a brand kit gives the font, colour and logo",
        "requires": {
            ("product", "PROMPT"): "PROMPT='the scene' (as prod ai product)",
            ("mograph", "TITLE"): "TITLE='the headline|a smaller line' (or MOGRAPH_TITLE)",
        },
        "most": ("product", "COUNT", 2, {"motion": 20}),
        "refuse": {"ui.txt": "the graphics say TITLE, PRICE and CTA (motionad has no phone cards)"},
        # a pushed mograph.txt sets the scenes: TITLE is then not needed, and the post text is
        # told the script's words (what the ad shows), not TITLE, PRICE and CTA
        "script": ("mograph.txt", "mograph", "posttext"),
        "steps": [
            step("product", makes="{s}_scene_*.png", env={"ASPECT": "9:16", "SIZE": "0.45"},
                 keep=("{s}_scene_*.png",), note="the product in a 9:16 scene (the stills are kept)"),
            step("motion", makes="{s}_*.mp4", env={"MOVE": "push", "SECONDS": "10", "ASPECT": "9:16"},
                 note="the camera moving through each scene, 10 s"),
            step("mograph", makes="{s}_mograph.mp4", env={"ASPECT": "9:16", "DIM": "0.2", "ALPHA": "0", "AT": "top"},
                 note="motion graphics in the top part (the product stays in view): headline, "
                 "struck price and badge, button, logo"),
            step("music", makes="{s}_music.mp4", env={"MOOD": "upbeat energetic", "FADE": "1.5"},
                 keep=("{s}_music.txt",), note="music from the library under each ad"),
            step("posttext", side=True, keep=POSTTEXT,
                 env={"BRIEF": "{mograph.TITLE}. {mograph.PRICE}. {mograph.CTA}"},
                 note="post text for each ad, told what the graphics say"),
        ],
    },
    "videoad": {
        "media": "image",
        "does": "product photos into short 9:16 video ads: the product in a new scene, the camera "
        "moving through it, a phone-style card with the offer, upbeat music, post text",
        "takes": "product photos; PROMPT='the scene', TITLE (the card's heading, e.g. the shop) and "
        "the offer as SUB, PRICE and/or CTA; MOOD='..' picks the music (prod music library)",
        "requires": {  # step: setting it must get (checked as the step would get it)
            ("product", "PROMPT"): "PROMPT='the scene' (as prod ai product)",
            ("uipop", "TEXT"): "the offer for the card: SUB, PRICE or CTA (or UIPOP_TEXT)",
        },
        "most": ("product", "COUNT", 2, {"motion": 20}),
        "refuse": {"ui.txt": "the card says TITLE, SUB, PRICE and CTA (an old ui.txt would show instead)"},
        "steps": [
            step("product", makes="{s}_scene_*.png", env={"ASPECT": "9:16", "SIZE": "0.45"},
                 keep=("{s}_scene_*.png",), note="the product in a 9:16 scene (the stills are kept)"),
            step("motion", makes="{s}_*.mp4", env={"MOVE": "push", "SECONDS": "8", "ASPECT": "9:16"},
                 note="the camera moving through each scene, 8 s"),
            step("uipop", makes="{s}_ui.mp4", env={"TEXT": "{SUB}. {PRICE}. {CTA}"},
                 note="a phone-style notification with the offer, TITLE as its heading"),
            step("music", makes="{s}_music.mp4", env={"MOOD": "upbeat energetic", "FADE": "1.5"},
                 keep=("{s}_music.txt",),  # the track and its source, for the credits
                 note="music from the library under each ad"),
            step("posttext", side=True, keep=POSTTEXT,
                 env={"BRIEF": "{TITLE}. {uipop.TEXT|SUB}"},  # the card's own words: one price
                 note="post text for each ad"),
        ],
    },
    "ad": {
        "media": "image",
        "does": "product photos into an ad set: the product in a new scene, a 4:5 post and a 9:16 "
        "story with the headline, price and button in the brand kit, a moving 9:16 clip of each "
        "scene for Reels and TikTok, post text for each platform",
        # scenes: prod motion takes 20 pictures at most, prod layout 30
        "most": ("product", "COUNT", 2, {"motion": 20, "layout": 30}),
        "refuse": {
            "pages.txt": "each design gets TITLE, SUB, PRICE and CTA (prod layout takes a pages.txt)",
            "CAROUSEL": "one post and one story per scene (prod layout makes carousels)",
            "LAYOUT_CAROUSEL": "one post and one story per scene (prod layout makes carousels)",
        },
        "takes": "product photos; PROMPT='the scene' and the text as prod layout: TITLE, SUB, PRICE, "
        "CTA (SIZE and ASPECT reach both product and layout, so give them per step: "
        "LAYOUT_SIZE=post, PRODUCT_ASPECT=1:1)",
        "steps": [
            step("product", makes="{s}_scene_*.png", env={"ASPECT": "4:5", "SIZE": "0.45"},
                 note="the product in a new scene drawn around it (its own pixels kept), "
                 "small enough to leave the top for the text"),
            step("motion", side=True, keep=("{s}_*.mp4",), env={"MOVE": "push", "ASPECT": "9:16"},
                 note="each scene as a moving 9:16 clip (Reels, TikTok)"),
            step("layout", makes="{s}_*.*", env={"SIZE": "post,story"}, keep=("print/{s}_*",),  # print: PNG + CMYK files
                 note="a 4:5 post and a 9:16 story with the text and the brand kit"),
            step("posttext", side=True, keep=POSTTEXT, once="layout",
                 env={"BRIEF": "{LAYOUT_TITLE|TITLE}. {LAYOUT_SUB|SUB}. {LAYOUT_PRICE|PRICE}. {LAYOUT_CTA|CTA}"},
                 note="post text for each picture (its post and story share it), told the headline, price "
                 "and button"),
        ],
    },
    "shop": {
        "media": "image",
        "does": "product photos into what an online shop (Shopee, Lazada, a website) needs: the "
        "product alone on white (the main picture, 1:1), the product in new scenes, square and 4:5 "
        "listing banners with the name and price, post text",
        "takes": "product photos; PROMPT='the scene' (as prod ai product), TITLE (the product's "
        "name), PRICE, and SUB and CTA if wanted",
        "requires": {
            ("product", "PROMPT"): "PROMPT='the scene' (as prod ai product)",
            ("layout", "TITLE"): "TITLE='the product name'",
        },
        "refuse": {
            "pages.txt": "every banner gets TITLE, SUB, PRICE and CTA (prod layout takes a pages.txt)",
            "CAROUSEL": "a square and a 4:5 banner per scene (prod layout CAROUSEL=1 makes carousels)",
            "LAYOUT_CAROUSEL": "a square and a 4:5 banner per scene (prod layout CAROUSEL=1 makes carousels)",
        },
        "most": ("product", "COUNT", 2, {"layout": 30}),
        "steps": [
            step("rmbg", makes="{s}_cutout.png", fixed={"BG": "#FFFFFF"}, keep=("{s}_bg.jpg", "{s}_cutout.png"),
                 note="the product cut out, and alone on white, centred, 1:1: the main picture of a listing"),
            step("product", makes="{s}_scene_*.png", env={"ASPECT": "1:1", "SIZE": "0.6"},
                 keep=("{s}_scene_*.png",), note="the product in new scenes, its own pixels kept"),
            step("layout", makes="{s}_*.*", env={"SIZE": "square,post", "ACCENT": "first"},
                 note="square and 4:5 banners with the name and price"),
            step("posttext", side=True, keep=POSTTEXT, once="layout",
                 env={"BRIEF": "{layout.TITLE}. {layout.SUB}. {layout.PRICE}. {layout.CTA}"},
                 note="post text for each scene, told what the banners say"),
        ],
    },
    "printable": {
        "media": "image",
        "does": "artwork into a digital-download pack to sell (Etsy and the like): the picture "
        "enlarged 4x for printing, an A4 print file (CMYK PDF and TIFF, with a proof), the art "
        "framed on a wall and on a canvas, square and 4:5 listing pictures, post text",
        "takes": "artwork (drawings, prod gen pictures, photos); TITLE for the listing pictures "
        "(e.g. 'Printable wall art|A4 · instant download'); PRINT_SIZE=A3 for another paper",
        "requires": {("layout", "TITLE"): "TITLE='the listing headline'"},
        "refuse": {
            "pages.txt": "every listing picture gets TITLE and SUB (prod layout takes a pages.txt)",
            "CAROUSEL": "a square and a 4:5 listing picture per artwork",
            "LAYOUT_CAROUSEL": "a square and a 4:5 listing picture per artwork",
        },
        "most": ("upscale", None, 1, {"layout": 30, "mockup": 20}),
        "steps": [
            step("upscale", makes="{s}_x[24].png", env={"SCALE": "4", "MAXSIDE": "7200"}, keep=("{s}_x[24].png",),
                 note="the picture enlarged for printing (the file a buyer downloads)"),
            step("print", side=True, keep=("{s}_print.pdf", "{s}_print.tif", "{s}_proof.jpg"),
                 env={"SIZE": "A4", "FIT": "contain"},
                 note="an A4 print file (the whole picture, white around): CMYK PDF and TIFF, and a proof"),
            step("mockup", side=True, keep=("{s}_*.jpg",), env={"ON": "frame,canvas"},
                 note="the art framed on a wall and on a canvas, for the listing"),
            step("layout", makes="{s}_*.*", env={"SIZE": "square,post", "STYLE": "frame", "ACCENT": "first", "WHOLE": "1"},
                 note="square and 4:5 listing pictures with the headline, the whole artwork in them"),
            step("posttext", side=True, keep=POSTTEXT, once="layout",
                 env={"BRIEF": "{layout.TITLE}. {layout.SUB}. {layout.PRICE}"},
                 note="post text for each artwork, told the listing headline"),
        ],
    },
    "gameasset": {
        "media": "image",
        "does": "a picture of a character or object into a game-ready 3D asset: the model (.glb "
        "for web and Godot, .usdz, .stl), bones and looping moves (.fbx and .glb for Unity, "
        "Unreal, Godot and Blender), a turntable and a video of each move, the skeleton to check",
        "takes": "one picture per character or object (its whole body, plain background); "
        "RIG_MOVE=idle,walk (or wiggle, hop, run), MODEL3D_ENGINE=hunyuan for a cleaner shape (not in "
        "the EU, UK or South Korea), RIG_FACE=back when it walks the wrong way",
        "most": ("model3d", None, 1, {"rig": 5}),  # about 3 min a model and 3 more a move
        "steps": [
            step("model3d", makes="{s}.glb", keep=("{s}.usdz", "{s}.stl", "{s}_turntable.mp4", "{s}_preview.jpg"),
                 note="the 3D model, a turntable and the cut-out it saw"),
            step("rig", side=True, keep=("{s}_rig.glb", "{s}_*.fbx", "{s}_*.glb", "{s}_*.mp4", "{s}_bones.jpg"),
                 env={"MOVE": "idle,walk"},
                 note="bones and looping moves (.fbx, .glb), a video of each, the skeleton"),
        ],
    },
    "brand": {
        "media": "image",
        "does": "a logo into a brand package: vector files that scale without blur (SVG, PDF, EPS), the logo "
        "on a white and a black t-shirt, a tote, a mug, a framed poster and a phone screen, a brand guideline "
        "PDF (logo use, colours, type), app and website icons, and a logo intro (MP4, transparent MOV, GIF, Lottie)",
        "takes": "a logo (PNG, best on a transparent or plain background); MOCKUP_ON= picks the "
        "things (prod mockup lists them), VECTOR_COLORS=3 the colours of the vector",
        "print": True,  # the logo is passed on as it was: not an app file
        "steps": [
            step("vector", side=True, on="input", keep=("{s}.svg", "{s}.pdf", "{s}.eps", "{s}_check.png"),
                 note="vector files: web and design apps (SVG), print shops and plotters (PDF, EPS)"),
            step("mockup", side=True, on="input", keep=("{s}_*.jpg",),
                 env={"ON": "shirt,shirt-black,tote,mug,frame,phone"},
                 note="the logo on a white and a black t-shirt, a tote, a mug, a frame and a phone"),
            step("brandguide", side=True, on="input",
                 keep=("brandguide.pdf", "brandguide_*.png", "brand_colors.css", "brand_colors.json"),
                 note="a brand guideline: logo use, colours (HEX, RGB, CMYK), type and examples"),
            step("iconset", side=True, on="input", keep=("icons/*", "icons/*/*", "icons_sheet.jpg"),
                 note="app and website icons: favicon, Apple, Android, iOS, macOS, Windows"),
            step("logomotion", side=True, on="input",
                 keep=("logo_*.mp4", "logo_*_alpha.mov", "logo_*.gif", "logo_*.json"), env={"STYLE": "pop"},
                 note="a logo intro: MP4, a transparent MOV for Final Cut Pro, a GIF and Lottie"),
        ],
    },
    "photoshoot": {
        "media": "image",
        "does": "a photo shoot made ready to deliver: every photo retouched (white balance, exposure, a light "
        "denoise and sharpening, a before | after of each), web-sized WebP and JPEG copies, a numbered "
        "contact sheet for the client to choose from, and a report of blurred, too dark and near-duplicate shots",
        "takes": "the shoot's photos (JPEG, PNG; camera RAW: prod ai raw first); RETOUCH_STRENGTH=0.8, "
        "OPTIMIZE_FOR=web|email|line, CONTACTSHEET_TITLE='the client'",
        "most": ("retouch", None, 1, {"retouch": 300}),
        "steps": [
            step("cull", side=True, on="input", keep=("cull.txt",),
                 note="a report of blurred, too dark, too bright and near-duplicate shots (nothing is removed)"),
            step("retouch", makes="{s}_retouch.jpg", keep=("{s}_compare.jpg",),
                 note="each photo retouched, with a before | after"),
            step("optimize", side=True, keep=("{s}.webp", "{s}_web.jpg", "optimize.txt"), env={"FOR": "web"},
                 note="web-sized WebP and JPEG copies (300 KB, 2000 px)"),
            step("contactsheet", side=True, on="input", keep=("contactsheet.pdf", "contactsheet_*.jpg", "contactsheet.txt"),
                 note="numbered A4 pages of the photos under their own names, for the client to choose from"),
        ],
    },
    "restaurant": {
        "media": "image",
        "does": "a restaurant or cafe's set: the food photos retouched, the menu from menu.txt (A4 for print "
        "with the print-shop files, 4:5 posts and 9:16 stories), and a 4:5 post and 9:16 story of each dish "
        "with the headline and price",
        "takes": "food photos and a menu.txt (as prod ai menu); TITLE (the post headline), PRICE, CTA "
        "(as prod layout); MENU_THEME=light|dark",
        "requires": {("layout", "TITLE"): "TITLE='the headline' (as prod layout)"},
        "refuse": {
            "pages.txt": "every post gets TITLE, SUB, PRICE and CTA (prod layout takes a pages.txt)",
            "CAROUSEL": "a post and a story per dish (prod layout CAROUSEL=1 makes carousels)",
            "LAYOUT_CAROUSEL": "a post and a story per dish (prod layout CAROUSEL=1 makes carousels)",
        },
        "most": ("retouch", None, 1, {"layout": 30}),
        "steps": [
            step("retouch", makes="{s}_retouch.jpg", note="each food photo retouched"),
            step("menu", side=True, needs=("_menu.txt", "menu.txt"), once="retouch",
                 keep=("menu_*.png", "menu_*.jpg", "menu_*.pdf", "menu_*.tif", "menu.txt"),
                 note="the menu: A4 with the print-shop files, 4:5 posts and 9:16 stories"),
            step("layout", side=True, keep=("{s}_*.jpg",), env={"SIZE": "post,story", "STYLE": "overlay"},
                 note="a 4:5 post and a 9:16 story of each dish"),
        ],
    },
    "event": {
        "media": "image",
        "does": "an event's print and social set from its key picture: 4:5 posts, 9:16 stories and an A3 "
        "poster (print-shop files), the poster framed on a wall for the client, and a roll-up banner and "
        "an A-frame sign at their real sizes with print files",
        "takes": "a key picture per design; TITLE (the event), SUB, INFO (date, place), CTA, PRICE (as prod "
        "layout); SIGNAGE_SIGN=rollup,aframe,banner,... for other signs",
        "print": True,
        "requires": {("layout", "TITLE"): "TITLE='the event' (as prod layout)"},
        "refuse": {
            "pages.txt": "every design gets TITLE, SUB, INFO and CTA (prod layout takes a pages.txt)",
            "CAROUSEL": "one design per picture (prod layout CAROUSEL=1 makes carousels)",
            "LAYOUT_CAROUSEL": "one design per picture (prod layout CAROUSEL=1 makes carousels)",
        },
        "most": ("layout", None, 1, {"layout": 10}),
        "steps": [
            step("layout", makes="{s}_*.*", env={"SIZE": "post,story,A3", "STYLE": "overlay"},
                 keep=("print/{s}_*",), note="4:5 posts, 9:16 stories and an A3 poster with print-shop files"),
            step("mockup", side=True, once="layout", share=False, keep=("{s}_frame.jpg",), env={"ON": "frame"},
                 note="the design framed on a wall, to show the client"),
            step("signage", side=True, on="input", keep=("{s}_*.jpg", "print/{s}_*", "signage.txt"),
                 env={"SIGN": "rollup,aframe"},
                 same=[(k, "layout") for k in ("TITLE", "SUB", "INFO", "CTA", "PRICE", "STYLE")],
                 note="a roll-up banner and an A-frame sign at their real sizes, with the poster's words"),
        ],
    },
    "poster": {
        "media": "image",
        "does": "pictures into posters ready for a print shop: an A3 poster with 3 mm bleed and the "
        "CMYK files (PDF, TIFF, a proof), a picture of it framed on a wall to show the client, and "
        "a 4:5 post of the same design",
        "takes": "a picture per poster; TITLE, SUB, PRICE, CTA, INFO (date, place, contact) as prod "
        "layout; LAYOUT_SIZE=A2,post or A4,post for another paper, LAYOUT_STYLE=frame|split|overlay",
        "print": True,  # its PNG files are for a print shop, not the apps
        "refuse": {"pages.txt": "every poster gets TITLE, SUB, PRICE, CTA and INFO (prod layout takes a pages.txt)",
            "CAROUSEL": "one poster per picture (prod layout CAROUSEL=1 makes carousels)",
            "LAYOUT_CAROUSEL": "one poster per picture (prod layout CAROUSEL=1 makes carousels)",
        },
        "requires": {("layout", "TITLE"): "TITLE='the headline' (as prod layout)"},
        "most": ("layout", None, 1, {"layout": 30, "mockup": 20}),
        "steps": [
            step("layout", makes="{s}_*.*", env={"SIZE": "A3,post", "STYLE": "frame"},
                 keep=("print/{s}_*",), note="an A3 poster (PNG, 3 mm bleed) and the print-shop files, "
                 "and a 4:5 post of the same design"),
            step("mockup", side=True, once="layout", share=False, keep=("{s}_frame.jpg",), env={"ON": "frame"},
                 note="each design framed on a living-room wall, to show the client"),
        ],
    },
    "graphic": {
        "media": "image",
        "does": "a set of pictures into social posts that look like one series: every picture's "
        "colours matched to the first, a 4:5 post and a 9:16 story of each with the headline, price "
        "and button in the brand kit, post text for each platform",
        "takes": "pictures for a campaign or a feed; TITLE, SUB, PRICE, CTA as prod layout (one text "
        "for every picture). GRADE_LUT=film adds a look; SKIP=grade leaves the colours alone. A "
        "carousel: run prod layout CAROUSEL=1 on the graded pictures",
        "refuse": {
            "pages.txt": "every picture gets TITLE, SUB, PRICE and CTA (prod layout takes a pages.txt)",
            "CAROUSEL": "one post and one story per picture (prod layout CAROUSEL=1 makes carousels)",
            "LAYOUT_CAROUSEL": "one post and one story per picture (prod layout CAROUSEL=1 makes carousels)",
        },
        "most": ("grade", None, 1, {"layout": 30}),
        "steps": [
            step("grade", makes="{s}_graded.*", optional=True, least=2, env={"MATCH": "first", "STRENGTH": "0.7"},
                 note="colours matched to the first picture, so the set looks like one series"),
            step("layout", makes="{s}_*.*", env={"SIZE": "post,story", "ACCENT": "first"}, keep=("print/{s}_*",),
                 note="a 4:5 post and a 9:16 story with the text, one price and button colour"),
            step("posttext", side=True, keep=POSTTEXT, once="layout",
                 env={"BRIEF": "{LAYOUT_TITLE|TITLE}. {LAYOUT_SUB|SUB}. {LAYOUT_PRICE|PRICE}. {LAYOUT_CTA|CTA}"},
                 note="post text for each picture (its post and story share it), told the headline, price "
                 "and button"),
        ],
    },
    "demo": {
        "media": "video",
        "does": "a screen recording of software into a finished demo: zooms where you click and "
        "type, a bigger steadier pointer, the screen on a background, phone-style cards at the times "
        "in <name>_ui.txt, captions where someone speaks, post text and YouTube thumbnails",
        "takes": "a screen recording with the pointer in it; a <name>_ui.txt (or ui.txt) of cards "
        "(prod howto uipop) and a BRIEF='app, what it does, link' help; SCREEN_ASPECT=9:16 makes a "
        "Reel that follows the action",
        "steps": [
            step("screen", makes="{s}_screen.mp4", follows=("_zooms.txt",), env={"ASPECT": "16:9"}, note="zooms at clicks and typing, the pointer redrawn, a background"),
            step("uipop", makes="{s}_ui.mp4", needs=("_ui.txt", "ui.txt"),
                 note="phone-style cards at the times in <name>_ui.txt (left out without one)"),
            step("voiceover", makes="{s}_vo.mp4", needs=("_vo.txt", "vo.txt"), carry=(".srt",),
                 note="a Thai voice-over read from <name>_vo.txt (left out without one); captions "
                 "then follow its script"),
            step("captions", makes="{s}_captions.mp4", optional=True, follows=(".srt", ".vtt"),
                 note="captions where someone speaks (a silent recording goes on as it is)"),
            step("posttext", side=True, keep=POSTTEXT, follows=(".srt", ".vtt"), note="post text for each platform"),
            step("thumb", side=True, keep=("{s}_thumb[0-9].jpg", "{s}_thumbs.txt"),
                 note="YouTube thumbnails from the best frames"),
        ],
    },
    "youtube": {
        "media": "video",
        "does": "a long video made ready for YouTube: studio sound, pauses and filler words cut, "
        "subtitles to upload (SRT and VTT, not burned in), thumbnails from the best frames, and the "
        "title, description and chapters",
        "takes": "a long talking video (a lesson, a review, a vlog); a script <name>.txt helps the "
        "spelling; STUDIO_MUSIC=keep keeps music under the voice, SKIP=jumpcut keeps every pause",
        "steps": [
            step("studio", makes="{s}_studio.*", optional=True, note="speech made studio-clean"),
            step("jumpcut", makes="{s}_cut.*", optional=True, note="pauses and filler words cut"),
            step("subs", side=True, keep=("{s}.srt", "{s}.vtt"), env={"BURN": "0"},
                 note="subtitles of the cut video to upload (not burned in)"),
            step("thumb", side=True, keep=("{s}_thumb[0-9].jpg", "{s}_thumbs.txt"),
                 note="thumbnails from the best frames (THUMB_TITLE='..|..' for words on them)"),
            step("posttext", side=True, keep=POSTTEXT, script=False,
                 note="the YouTube title, description and chapters, timed on the cut video"),
        ],
    },
    "localization": {
        "media": "video",
        "does": "a video or recording dubbed into another language in the speaker's own voice over the "
        "original music, with subtitles in that language and post text written in it",
        "takes": "a video of speech (a recording alone: prod ai dub); DUB_TO=en (th, en, zh, ja, ko, es, fr, de "
        "... as prod ai dub); a fixed translation as <name>_<TO>.srt",
        "steps": [
            step("dub", makes="{s}_[a-z][a-z].*", env={"TO": "en"}, follows=DUB_SRT, media_extras=False, optional=True,
                 keep=("{s}_[a-z][a-z].srt", "{s}_[a-z][a-z].txt"),
                 note="the speech in the other language, in the speaker's voice, over the original music"),
            step("posttext", side=True, keep=POSTTEXT, env={"TEXT_LANG": "{dub.TO}"},
                 note="post text written in the dub's language"),
        ],
    },
    "musicvideo": {
        "media": "video,image",
        "refuse": {"order.txt": "the shots go in name order (grade renames them; prod ai beatcut alone takes order.txt)"},
        "does": "clips and pictures cut to the beat of a pushed song: one colour look over every shot, "
        "cut on the beat from bar to bar (the liveliest part of each clip), post text",
        "takes": "clips and pictures and one song (an audio file); the colours are matched to the first shot "
        "(two shots at least); GRADE_LUT=film GRADE_MATCH= gives every shot that look instead; BEATCUT_LENGTH=60, "
        "BEATCUT_ASPECT=9:16, BEATCUT_EVERY=auto",
        "steps": [
            step("grade", makes="{s}_graded.*", optional=True, env={"MATCH": "first"}, least=2,
                 note="one colour look over every clip and picture (matched to the first, or GRADE_LUT)"),
            step("beatcut", makes="*_beatcut.mp4", gather=True,
                 note="the shots cut to the song's beat, bar to bar"),
            step("posttext", side=True, keep=POSTTEXT, note="post text"),
        ],
    },
    "podcast": {
        "media": "video,audio",
        "does": "a podcast episode cleaned and written up: studio sound at podcast loudness, "
        "subtitles, a show-notes article and a newsletter",
        "takes": "a recording (audio or video) of people talking",
        "steps": [
            step("studio", makes="{s}_studio.*", env={"LUFS": "-16"}, note="studio-clean speech at -16 LUFS"),
            step("subs", side=True, keep=("{s}.srt", "{s}.vtt"), note="subtitles"),
            step("article", side=True,
                 keep=ARTICLE,
                 note="show notes as an article and a newsletter"),
        ],
    },
    "campaign": {
        "media": "image",
        "does": "product photos into a campaign for every channel: the product in a new scene, a 4:5 post, a "
        "9:16 story and a 16:9 banner with the headline, price and button, HTML5 display ads in the standard "
        "sizes (clickTag, under 150 KB), a moving 9:16 clip of each scene, post text for each platform",
        "takes": "product photos (a cut-out PNG makes the best display ads); PROMPT='the scene', TITLE, SUB, "
        "PRICE, CTA (as prod layout) and URL (where the display ads go)",
        "requires": {("product", "PROMPT"): "PROMPT='the scene' (as prod ai product)",
                     ("layout", "TITLE"): "TITLE='the headline' (as prod layout)"},
        "refuse": {
            "pages.txt": "each design gets TITLE, SUB, PRICE and CTA (prod layout takes a pages.txt)",
            "CAROUSEL": "one post, story and banner per scene (prod layout makes carousels)",
            "LAYOUT_CAROUSEL": "one post, story and banner per scene (prod layout makes carousels)",
        },
        "most": ("product", "COUNT", 2, {"motion": 20, "layout": 30}),
        "steps": [
            step("htmlad", side=True, on="input", keep=("{s}_[0-9]*x[0-9]*.zip", "{s}_[0-9]*x[0-9]*.png", "{s}_[0-9]*x[0-9]*/*", "{s}_ads.html", "{s}_htmlad.txt"),
                 same=[(k, "layout") for k in ("TITLE", "PRICE", "CTA")], tree=True,
                 note="HTML5 display ads in the standard sizes from the pushed product picture (clickTag, under 150 KB)"),
            step("product", makes="{s}_scene_*.png", env={"ASPECT": "4:5", "SIZE": "0.45"},
                 note="the product in a new scene, small enough to leave room for the words"),
            step("motion", side=True, keep=("{s}_*.mp4",), env={"MOVE": "push", "ASPECT": "9:16"},
                 note="each scene as a moving 9:16 clip (Reels, TikTok)"),
            step("layout", makes="{s}_*.*", env={"SIZE": "post,story,wide"}, keep=("print/{s}_*",),
                 note="a 4:5 post, a 9:16 story and a 16:9 banner with the words and the brand kit"),
            step("posttext", side=True, keep=POSTTEXT, once="layout",
                 env={"BRIEF": "{LAYOUT_TITLE|TITLE}. {LAYOUT_SUB|SUB}. {LAYOUT_PRICE|PRICE}. {LAYOUT_CTA|CTA}"},
                 note="post text for each scene, told the headline, price and button"),
        ],
    },
    "3dproduct": {
        "media": "image",
        "does": "a product photo into a 3D product set: the model (.glb, .usdz, .stl), studio product shots "
        "and a turntable in post and story shapes, a light web copy, and a web page where it turns and "
        "opens in AR on phones",
        "takes": "one photo per product (the whole product, plain background); MODEL3D_ENGINE=hunyuan for a "
        "cleaner shape (not for the EU, UK or South Korea), PRODUCT3D_ASPECT=4:5,9:16, ARVIEW_LINK='https://..|Buy'",
        "most": ("model3d", None, 1, {"product3d": 5}),  # a few minutes a model, about 11 a set of shots
        "steps": [
            step("model3d", makes="{s}.glb", keep=("{s}.glb", "{s}.usdz", "{s}.stl", "{s}_turntable.mp4", "{s}_preview.jpg"),
                 note="the 3D model from the photo, a quick turntable and the cut-out it saw"),
            step("product3d", side=True, keep=("{s}_*.png", "{s}_*.mp4", "product3d.jpg"),
                 note="studio product shots (front, 3/4, side, top, close) and a turntable"),
            step("optimize3d", makes="{s}_opt.glb", keep=("optimize3d.txt",),
                 note="a light copy for the web and AR (the AR page shows it)"),
            step("arview", side=True, keep=("ar/*", "ar/*/*", "ar.zip", "arview.txt"), tree=True,
                 note="a web page where the model turns and opens in AR (put ar/ on an https site)"),
        ],
    },
    "realestate": {
        "media": "image",
        "does": "property photos into a listing set: every photo retouched, a 4:5 post and a 9:16 story of "
        "each with the headline and price, web-sized copies for the listing site, and a numbered contact "
        "sheet (a floor plan: prod ai floorplan)",
        "takes": "the property's photos; TITLE (e.g. 'บ้านเดี่ยว 3 ห้องนอน'), SUB, PRICE, CTA, INFO (as prod "
        "layout); RETOUCH_STRENGTH=0.8",
        "requires": {("layout", "TITLE"): "TITLE='the listing headline' (as prod layout)"},
        "refuse": {
            "pages.txt": "every photo gets TITLE, SUB, PRICE and CTA (prod layout takes a pages.txt)",
            "CAROUSEL": "a post and a story per photo (prod layout CAROUSEL=1 makes carousels)",
            "LAYOUT_CAROUSEL": "a post and a story per photo (prod layout CAROUSEL=1 makes carousels)",
        },
        "most": ("retouch", None, 1, {"layout": 30}),
        "steps": [
            step("retouch", makes="{s}_retouch.jpg", keep=("{s}_compare.jpg",), note="each photo retouched"),
            step("optimize", side=True, keep=("{s}.webp", "{s}_web.jpg", "optimize.txt"), env={"FOR": "web"},
                 note="web-sized copies for the listing site"),
            step("layout", side=True, keep=("{s}_*.jpg",), env={"SIZE": "post,story", "STYLE": "overlay"},
                 note="a 4:5 post and a 9:16 story of each photo with the headline and price"),
            step("contactsheet", side=True, on="input", keep=("contactsheet.pdf", "contactsheet_*.jpg", "contactsheet.txt"),
                 note="numbered pages of every photo, for the owner to choose from"),
        ],
    },
}  # fmt: skip

# Kits: sets of work made from the project's text files and pictures as a whole (decks, books,
# worksheets, wireframes): each step runs once on the files its pattern finds, into its own folder.
# (tool, pattern, whole, note): whole runs the tool on the folder when the pattern finds a file.
KITS = {
    "course": {
        "does": "a course's material: a slide deck from slides.md, worksheets with answer keys from "
        "worksheet.txt files, and a course book (EPUB, print PDF, store cover) from book.md",
        "takes": "slides.md (prod howto slides), worksheet.txt (prod howto worksheet), book.md (prod howto "
        "ebook); any of them; SLIDES_THEME=dark, EBOOK_SIZE=A4",
        "steps": [
            (
                "slides",
                "slides.md",
                False,
                "a deck: editable .pptx, .pdf and a picture a slide",
            ),
            (
                "worksheet",
                "*worksheet*.txt",
                False,
                "each worksheet and its answer key",
            ),
            ("ebook", "book.md", False, "the course book: EPUB, print PDF and a cover"),
        ],
    },
    "presentation": {
        "does": "a presentation set: the deck from slides.md in the brand look, a chart (PNG, SVG) of each "
        ".csv with a dashboard page, and an infographic from infographic.txt",
        "takes": "slides.md, .csv files (prod howto chart), infographic.txt (prod howto infographic); "
        "SLIDES_ASPECT=16:9, CHART_ASPECT=16:9",
        "steps": [
            ("slides", "slides.md", False, "the deck: .pptx, .pdf, a picture a slide"),
            ("chart", "*.csv", True, "charts for the slides and a dashboard page"),
            ("infographic", "infographic.txt", False, "an infographic"),
        ],
    },
    "uiux": {
        "does": "a UI/UX hand-over: design tokens and a style guide from the brand kit, wireframes of every "
        "screen with a clickable prototype from wireframe.txt, and a prototype from finished screen pictures "
        "with flow.txt",
        "takes": "wireframe.txt (prod howto wireframe); tokens.txt to set colours; screen pictures and flow.txt "
        "(prod howto prototype) for the finished-design prototype",
        "steps": [
            ("tokens", "*", True, "tokens (JSON, CSS, Tailwind) and a style guide"),
            (
                "wireframe",
                "wireframe.txt",
                False,
                "wireframes and a clickable prototype",
            ),
            (
                "prototype",
                "flow.txt",
                True,
                "a clickable prototype from the screen pictures",
            ),
        ],
    },
    "corporate": {
        "does": "a company's document set in its brand: a brand guideline, letterhead (PDF and Word), envelope "
        "and email signature, name cards for print, a tri-fold brochure and a company-profile deck",
        "takes": "logo.png (or a brand kit), stationery.txt, namecard.txt, brochure.md, slides.md: any of them "
        "(prod howto stationery, namecard, brochure, slides)",
        "steps": [
            (
                "brandguide",
                "logo.png|kit",
                True,
                "the brand guideline (a pushed logo.png or the brand kit)",
            ),
            (
                "stationery",
                "stationery.txt",
                True,
                "letterhead, envelope and email signature",
            ),
            ("namecard", "namecard.txt", True, "name cards with the print-shop files"),
            (
                "brochure",
                "brochure.md",
                True,
                "a tri-fold brochure with the print-shop files",
            ),
            ("slides", "slides.md", False, "the company-profile deck"),
        ],
    },
    "comic": {
        "does": "a comic for screen and print from one script: the Webtoon strip cut for Webtoon Canvas, "
        "and printed pages (B5, Thai bubbles, print-shop files)",
        "takes": "the panels and a script .txt as prod ai webtoon takes, with page: lines for the printed pages "
        "(prod howto comicpage)",
        "steps": [
            (
                "webtoon",
                "*.txt",
                True,
                "the vertical strip, its pieces, a thumbnail and a reader page",
            ),
            ("comicpage", "*.txt", True, "printed pages, PDF and print-shop files"),
        ],
    },
}


def brand_kit_set():
    """A brand kit is set: BRAND names one, or ~/art/brand/default exists."""
    root = (
        pathlib.Path(os.environ.get("PROD_ROOT", str(pathlib.Path.home() / "art")))
        / "brand"
    )
    name = (
        os.environ.get("BRANDGUIDE_BRAND", "").strip()
        or os.environ.get("BRAND", "").strip()
        or "default"
    )
    return (root / name).is_dir()


def run_kit(name, src, out):
    """A kit: each step once on the files its pattern finds (or the folder), into out/<tool>/."""
    kit = KITS[name]
    folder = src if src.is_dir() else src.parent
    skip = {x.strip() for x in os.environ.get("SKIP", "").split(",") if x.strip()}
    bad = sorted(skip - {t for t, *_r in kit["steps"]})
    if bad:
        fail(f"SKIP: {', '.join(bad)} is not a step of {name}")
    print(
        f"kit {name}: {' -> '.join(t for t, *_r in kit['steps'] if t not in skip)}",
        flush=True,
    )
    made, left = [], []
    for tool, pattern, whole, note in kit["steps"]:
        if tool in skip:
            continue
        pattern, _, alt = pattern.partition("|")
        found = sorted(
            p
            for p in folder.glob(pattern)
            if p.is_file() and not p.name.startswith((".", "_"))
        )
        if not found and alt == "kit" and brand_kit_set():
            found = [folder]  # no logo pushed, but the brand kit has one
        if not found:
            left.append(f"{tool}: no {pattern}")
            print(f"\n== {tool}: no {pattern} pushed, left out", flush=True)
            continue
        dest = out / tool
        dest.mkdir(parents=True, exist_ok=True)
        env = os.environ.copy()
        prefix = tool.upper() + "_"
        env.update(
            {k[len(prefix) :]: v for k, v in os.environ.items() if k.startswith(prefix)}
        )  # SLIDES_THEME=dark
        for target in [folder] if whole else found:
            code, text = run(tool, target, dest, env)
            if code:
                last = text.strip().splitlines()[-1] if text.strip() else f"exit {code}"
                fail(f"{name}: {tool} stopped on {target.name}: {last}")
        made.append(f"{tool}\t{note}\t{tool}/")
    if not made:
        fail(
            f"{name}: nothing to make; push one of: "
            + ", ".join(pat for _t, pat, *_r in kit["steps"])
        )
    (out / f"{name}.txt").write_text(
        "\n".join(made + [f"left out\t{x}" for x in left]) + "\n", encoding="utf-8"
    )
    print(
        f"\nkit {name}: made {', '.join(m.split(chr(9))[0] for m in made)}"
        + (f"; left out {', '.join(left)}" if left else ""),
        flush=True,
    )


LEAVES_OUT_OWN = {
    "screen",
    "grade",
    "voiceover",
}  # tools that skip an input named like their result
SHEET_TOOLS = {
    "layout",
    "grade",
    "product",
    "mockup",
}  # they write <tool>_sheet.jpg or <tool>.jpg


BUILT_IN = frozenset(FACTORIES)  # a recipe may take a kit's name: the recipe then wins
RECIPES = (
    pathlib.Path(os.environ.get("PROD_ROOT", str(pathlib.Path.home() / "art")))
    / "recipes"
)
RECIPE_KEYS = {"media", "does", "takes", "steps", "requires", "refuse", "most", "print"}
STEP_KEYS = {"fixed",
             "tool", "makes", "side", "on", "keep", "env", "optional", "note", "needs", "follows",
             "least", "once", "share", "carry", "gather"}  # fmt: skip
RESERVED = {"list", "check"}  # words of prod factory itself


class RecipeError(ValueError):
    """What is wrong with a recipe file, in words for its writer."""


def runnable_tools():
    """The tools prod_ai.py runs (a factory step calls prod_ai.py <tool>)."""
    text = pathlib.Path(__file__).with_name("prod_ai.py").read_text(encoding="utf-8")
    table = text.split("\nTOOLS = {\n", 1)[1].split("\n}\n", 1)[0]
    # voice takes one recording to keep as a sample, not a step's folder of files
    return set(re.findall(r'^    "([a-z0-9-]+)":', table, re.MULTILINE)) - {
        "factory",
        "voice",
    }


def paid_tools():
    """Tools that cost money (prod tools: runs cloud): never a recipe step."""
    import prod_tools  # noqa: PLC0415

    return {
        name.removesuffix("-cloud")
        for name, row in prod_tools.CAPS.items()
        if row[5] == "cloud"
    }


def text_list(value, what):
    """A list of text from YAML (one text is a list of one)."""
    if value is None:
        return []
    if isinstance(value, str):
        return [value]
    if isinstance(value, list) and all(isinstance(x, str) for x in value):
        return value
    raise RecipeError(f"{what}: text, or a list of text")


def settings_of(value, what):
    """KEY: value settings from YAML; a key YAML reads as true/false (ON, YES) must be quoted."""
    if value is None:
        return {}
    if not isinstance(value, dict):
        raise RecipeError(f"{what}: a mapping, e.g. {{SIZE: square}}")
    out = {}
    for k, v in value.items():
        if isinstance(k, bool):
            raise RecipeError(
                f"{what}: put a key like ON or YES in quotes ('ON': frame): YAML reads it as {k}"
            )
        if isinstance(v, bool):
            v = "1" if v else "0"
        out[str(k)] = str(v)
    return out


def recipe_step(n, raw, tools):
    """One step of a recipe file, checked."""
    if not isinstance(raw, dict):
        raise RecipeError(f"step {n}: a mapping (tool:, makes: ...)")
    raw = {
        ("on" if k is True else str(k)): v for k, v in raw.items()
    }  # YAML reads on: as true
    bad = sorted(set(raw) - STEP_KEYS)
    if bad:
        raise RecipeError(
            f"step {n}: unknown key {', '.join(bad)} (keys: {', '.join(sorted(STEP_KEYS))})"
        )
    tool = raw.get("tool")
    if tool not in tools:
        raise RecipeError(
            f"step {n}: tool {tool!r} is not one a factory can run (prod ai <tool>)"
        )
    side = bool(raw.get("side", False))
    makes = raw.get("makes")
    if makes is not None and not isinstance(makes, str):
        raise RecipeError(f"step {n} ({tool}): makes is one text ({{s}}_name.mp4)")
    if not side and not makes:
        raise RecipeError(
            f"step {n} ({tool}): a main step says what it makes ({{s}}_name.mp4)"
        )
    keep = text_list(raw.get("keep"), f"step {n} ({tool}) keep")
    if side and not keep:
        raise RecipeError(f"step {n} ({tool}): a side step says what to keep")
    needs = raw.get("needs")
    if needs is not None and not (
        isinstance(needs, list)
        and len(needs) == 2
        and all(isinstance(x, str) for x in needs)
    ):
        raise RecipeError(
            f"step {n} ({tool}): needs: [suffix, shared file], e.g. [_ui.txt, ui.txt]"
        )
    on = str(raw.get("on", "current"))
    if on not in ("current", "input"):
        raise RecipeError(f"step {n} ({tool}): on: current or input")
    if (
        on == "input" and not side
    ):  # its results would be looked for under the names of the moment
        raise RecipeError(f"step {n} ({tool}): on: input is for a side step only")
    if tool in paid_tools():  # each step would start its own CLOUD_MAX from nothing
        raise RecipeError(
            f"step {n} ({tool}): a paid cloud tool runs on its own (prod ai {tool}), not in a recipe"
        )
    once = raw.get("once") or False
    if once is not False and not isinstance(once, str):
        raise RecipeError(f"step {n} ({tool}): once: the name of a step (layout)")
    try:
        least = int(raw.get("least", 1))
    except (TypeError, ValueError):
        raise RecipeError(f"step {n} ({tool}): least is a number") from None
    return step(tool, makes=makes, side=side, on=on, keep=keep,
                env=settings_of(raw.get("env"), f"step {n} ({tool}) env"),
                optional=bool(raw.get("optional", False)), note=str(raw.get("note", "")),
                needs=tuple(needs) if needs else None,
                follows=text_list(raw.get("follows"), f"step {n} ({tool}) follows"),
                least=least, once=once, share=bool(raw.get("share", True)),
                carry=text_list(raw.get("carry"), f"step {n} ({tool}) carry"),
                gather=bool(raw.get("gather", False)),
                fixed=settings_of(raw.get("fixed"), f"step {n} ({tool}) fixed"))  # fmt: skip


def load_recipe(path):
    """(name, factory) from a recipe file (YAML, the keys of a built-in factory);
    ValueError says what is wrong with it."""
    import yaml  # noqa: PLC0415 - only when a recipe file is read

    path = pathlib.Path(path)
    name = path.stem
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]*", name):
        raise RecipeError(
            "name the file with small letters, digits and - (shop-launch.yaml)"
        )
    if name in BUILT_IN or name in RESERVED:
        raise RecipeError(
            f"{name} is taken (a built-in factory or a prod factory word): give yours another name"
        )
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
    except yaml.YAMLError as e:
        raise RecipeError(f"not YAML: {e}") from None
    if not isinstance(data, dict):
        raise RecipeError("it must be a mapping (media:, does:, takes:, steps:)")
    unknown = sorted(set(map(str, data)) - RECIPE_KEYS)
    if unknown:
        raise RecipeError(
            f"unknown key {', '.join(unknown)} (keys: {', '.join(sorted(RECIPE_KEYS))})"
        )
    kinds = str(data.get("media", "")).replace(" ", "")
    if not kinds or set(kinds.split(",")) - {"video", "audio", "image"}:
        raise RecipeError(
            "media: video, audio or image (or two of them, comma-separated)"
        )
    raw_steps = data.get("steps") or []
    if not isinstance(raw_steps, list):
        raise RecipeError("steps: a list")
    tools = runnable_tools()
    steps = [recipe_step(n, raw, tools) for n, raw in enumerate(raw_steps, 1)]
    if not steps:
        raise RecipeError("steps: at least one")
    requires = {}
    for key, why in settings_of(data.get("requires"), "requires").items():
        tool, _, setting_key = key.partition(".")
        if not setting_key:
            raise RecipeError(f"requires: {key} must be tool.SETTING (uipop.TEXT)")
        requires[(tool, setting_key)] = why
    most = data.get("most")
    if most is not None:
        try:
            most = (str(most["tool"]), most.get("key"), int(most.get("default", 1)),
                    {str(k): int(v) for k, v in most["limits"].items()})  # fmt: skip
        except (KeyError, TypeError, ValueError, AttributeError):
            raise RecipeError(
                "most: tool, key, default and limits ({motion: 20})"
            ) from None
    out = {"media": kinds, "does": str(data.get("does", "")), "takes": str(data.get("takes", "")),
           "steps": steps, "source": str(path)}  # fmt: skip
    if requires:
        out["requires"] = requires
    if data.get("refuse"):
        out["refuse"] = settings_of(data["refuse"], "refuse")
    if most:
        out["most"] = most
    if data.get("print"):
        out["print"] = True
    return name, out


def use_recipes(folder=None):
    """Add the recipe files to FACTORIES; returns {file name: what is wrong} for the broken ones."""
    folder = pathlib.Path(folder or RECIPES)
    broken = {}
    files = (
        sorted(folder.glob("*.yaml")) + sorted(folder.glob("*.yml"))
        if folder.is_dir()
        else []
    )
    stems = [f.stem for f in files]
    for path in files:
        if stems.count(path.stem) > 1:  # shop.yaml and shop.yml: which one is meant?
            broken[path.name] = f"two files for {path.stem} (.yaml and .yml): keep one"
            continue
        try:
            name, fac = load_recipe(path)
            FACTORIES[name] = fac
        except Exception as e:  # noqa: BLE001 - one bad file must not stop the other factories
            broken[path.name] = str(e) or type(e).__name__
    return broken


def fail(msg):
    sys.exit(f"factory: {msg}")


def recipe():
    name = os.environ.get("FACTORY", "").strip().lower()
    broken = use_recipes()
    for file, why in broken.items():
        if pathlib.Path(file).stem == name and name not in BUILT_IN:
            fail(f"recipe {RECIPES / file}: {why}")
    if name not in FACTORIES:
        fail(
            f"FACTORY must be one of {', '.join([*FACTORIES, *KITS])} (prod factory list): {name or '(none)'}"
        )
    f = FACTORIES[name]
    skip = {s.strip() for s in os.environ.get("SKIP", "").split(",") if s.strip()}
    tools = [s["tool"] for s in f["steps"]]
    bad = sorted(skip - set(tools))
    if bad:
        fail(
            f"SKIP: {', '.join(bad)} is not a step of {name} (steps: {', '.join(tools)})"
        )
    return name, [s for s in f["steps"] if s["tool"] not in skip]


def join_said(parts):
    """Parts of a text joined as sentences: ". " between them, a space after
    one that already ends in a sign (390.- or ลดราคา!)."""
    out = ""
    for x in parts:
        out = x if not out else out + (" " if out[-1] in ".!?-:…" else ". ") + x
    return out


def setting(key, steps):
    """A job setting, or tool.KEY: what that step of the recipe gets; None when it
    is not set (an empty one is set: LAYOUT_PRICE='' means no price) or the step is skipped."""
    if "." not in key:
        return os.environ.get(key)
    tool, own = key.split(".", 1)
    st = next((x for x in steps if x["tool"] == tool), None)
    return step_env(st, steps).get(own) if st else None


def step_env(s, steps):
    """The job's settings for one step: the factory's defaults for it, the job's
    KEY=VALUE, then <STEP>_<KEY>=value for this step only."""
    env = dict(os.environ)
    prefixes = tuple(f"{t['tool'].upper()}_" for t in steps)
    for key, value in os.environ.items():
        if key.startswith(prefixes):
            del env[key]
    for key, value in s["env"].items():  # the factory's default, unless the job set it
        if key not in os.environ:
            if (
                "{" in value
            ):  # made from the job's settings: posttext is told the ad's text
                parts = re.split(r"(\{[\w|.]+\})", value)
                said = [  # {LAYOUT_PRICE|PRICE}: the first one set; {uipop.TEXT}: what that step gets
                    next(
                        (
                            v
                            for k in x[1:-1].split("|")
                            if (v := setting(k, steps)) is not None
                        ),
                        "",
                    )
                    .replace("|", " ")
                    .strip()
                    for x in parts[1::2]
                ]
                value = join_said([" ".join(x.split()) for x in said if x.strip()])
            if value:
                env[key] = value
    own = f"{s['tool'].upper()}_"
    for key, value in os.environ.items():
        if key.startswith(own):
            env[key[len(own) :]] = value
    for key, tool in s.get(
        "same", ()
    ):  # exactly what that step gets (line breaks kept), set or not
        other = next((x for x in steps if x["tool"] == tool), None)
        if other is not None:
            value = step_env(other, steps).get(key)
            if value is None:
                env.pop(key, None)
            else:
                env[key] = value
    env.update(s.get("fixed", {}))  # what this step always gets
    for key in ("FACTORY", "SKIP"):
        env.pop(key, None)
    return env


def link(target, dest):
    dest = pathlib.Path(dest)
    dest.unlink(missing_ok=True)
    dest.symlink_to(pathlib.Path(target).resolve())


def run(tool, src, out, env):
    """One prod-ai tool in its own process (each frees its GPU memory)."""
    cmd = [
        sys.executable,
        str(pathlib.Path(__file__).with_name("prod_ai.py")),
        tool,
        str(src),
    ]
    if out is not None:
        cmd.append(str(out))
    print(f"\n== {tool}", flush=True)
    r = subprocess.run(
        cmd,
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        check=False,
    )
    text = "\n".join(x for x in r.stdout.splitlines() if "device_discovery.cc" not in x)
    print(text, flush=True)
    return r.returncode, text


def made_for(stem, pattern, folder):
    """The media files (and 3D models) a step made for the input `stem`, by its pattern."""
    pattern = pattern.format(s=glob.escape(stem))
    return sorted(
        p
        for p in folder.glob(pattern)
        if p.is_file() and p.suffix.lower() in MEDIA | MODELS
    )


def factory(src, out):
    from prod_ai import inputs  # noqa: PLC0415 - the AI venv's module, only to run

    src, out = pathlib.Path(src), pathlib.Path(out)
    wanted = os.environ.get("FACTORY", "").strip().lower()
    use_recipes()  # the owner's recipe of the same name comes before a kit
    if wanted in KITS and wanted not in FACTORIES:
        run_kit(wanted, src, out)
        return
    name, steps = recipe()
    kinds = FACTORIES[name]["media"].split(",")
    media = set().union(
        *({"video": VIDEO, "audio": AUDIO, "image": IMAGE}[k] for k in kinds)
    )
    pushed = inputs(
        src, media
    )  # ONLY= picks among the pushed files, here and nowhere after
    helper = lambda p: "image" in kinds and p.stem.endswith("_mask")  # noqa: E731 - product skips masks
    pushed = [p for p in pushed if not helper(p)]
    if not pushed:
        fail("no files to work on (a <name>_mask.png is a mask, not a product)")
    extras = []
    if src.is_dir():
        # never a video (one that ONLY left out, an earlier result): it could take a step's input name.
        # An edited <name>.srt goes along: captions uses it while the clip keeps that name.
        extras = [p for p in sorted(src.iterdir()) if p.is_file() and not p.name.startswith((".", "_"))
                  and p not in pushed and p.suffix.lower() not in VIDEO | MODELS
                  and not (p.suffix.lower() in IMAGE and "image" in kinds)]  # fmt: skip
    same = sorted({p.stem for p in pushed if sum(q.stem == p.stem for q in pushed) > 1})
    if same:  # episode.mp4 and episode.wav would be one file in the chain
        fail(
            "two files share a name, rename one: "
            + ", ".join(p.name for p in pushed if p.stem in same)
        )
    most = FACTORIES[name].get("most")  # stop before hours of work, not after
    running = {x["tool"] for x in steps}
    takers = [n for t, n in most[3].items() if t in running] if most else []
    if (
        most and most[0] in running and takers
    ):  # it runs, and so does a step with a limit
        tool, key, default, limit = *most[:3], min(takers)
        makes = next(x for x in steps if x["tool"] == tool)  # as the step will get it
        n = len(pushed) * int((key and step_env(makes, steps).get(key)) or default)
        if n > limit:
            fail(f"{len(pushed)} files make {n} pictures, the most this factory takes is {limit}: "
                 f"push fewer" + (f", or set {tool.upper()}_{key} lower" if key else ""))  # fmt: skip
    script = FACTORIES[name].get("script")
    pushed_script = (
        src / script[0]
        if script and src.is_dir() and (src / script[0]).is_file()
        else None
    )
    if pushed_script:
        import prod_mograph  # noqa: PLC0415 - only for a recipe with a script

        said = join_said(
            [
                " ".join(s["parts"])
                for s in prod_mograph.parse(
                    pushed_script.read_text(encoding="utf-8-sig")
                )
            ]
        )  # a bad line stops here, before any work
        brief = f"{script[2].upper()}_BRIEF"
        if said and brief not in os.environ:
            os.environ[brief] = said
    for (tool, key), what in FACTORIES[name].get("requires", {}).items():
        if pushed_script and tool == script[1]:
            continue  # the script says what to show
        mine = [x for x in steps if x["tool"] == tool]  # a skipped step needs nothing
        # one of its steps must get it (shop's white picture has TITLE fixed empty, its banners not)
        if mine and not any(step_env(x, steps).get(key, "").strip() for x in mine):
            fail(f"{name} needs {what}")
    for refused, why in FACTORIES[name].get("refuse", {}).items():
        if (src.is_dir() and (src / refused).exists()) or os.environ.get(
            refused, "0"
        ) not in ("", "0"):
            fail(f"{name} does not take {refused}: {why}")
    cues_of = [
        x["needs"] for x in FACTORIES[name]["steps"] if x["needs"]
    ]  # cards, not what is said
    cue_files = {shared for _, shared in cues_of}
    cue_ends = tuple(suffix for suffix, _ in cues_of)
    if cues_of:  # only the step that needs them gets them, under the names in the chain
        extras = [
            e
            for e in extras
            if e.name not in cue_files and not e.name.endswith(cue_ends)
        ]
    scripts = {
        e.stem: e
        for e in extras
        if e.suffix.lower() == ".txt" and e.name not in cue_files
    }
    print(f"factory {name}: {' -> '.join(x['tool'] for x in steps)}; "
          f"files: {', '.join(p.name for p in pushed)}", flush=True)  # fmt: skip
    # a safe name in the chain: tools cut a name at its first dot (talk.v2.mp4 -> talk)
    safe = {p: re.sub(r"[^\w-]", "-", p.stem) for p in pushed}
    clash = sorted(q.name for q in pushed if list(safe.values()).count(safe[q]) > 1)
    if clash:  # "talk 1.mp4" and "talk-1.mp4" are one name in the chain
        fail(
            "these names are one in the chain (spaces and dots become -), rename one: "
            + ", ".join(clash)
        )
    prefix = sorted(
        f"{a} / {b}"
        for a in safe.values()
        for b in safe.values()
        if b.startswith(a + "_")
    )
    # screen leaves out a pushed <name>_screen.mp4, taking it for its own result
    early = []  # the steps a pushed name can reach unchanged
    for x in steps:
        early.append(x["tool"])
        if not x["side"] and not x["optional"]:
            break
    ends = sorted({m.group(1) for x in steps if x["tool"] in LEAVES_OUT_OWN & set(early) and x["makes"]
                   for m in [re.fullmatch(r"\{s\}(_[a-z]+)\.[\w*]+", x["makes"])] if m})  # fmt: skip
    looks = sorted(q.name for q in pushed if q.stem.endswith(tuple(ends)))
    own = sorted(q.name for q in pushed if safe[q] in set(early) & SHEET_TOOLS)
    if own:  # layout.jpg: layout_sheet.jpg would look like one of its designs
        fail(
            "a file is named like a step ("
            + ", ".join(x["tool"] for x in steps)
            + "), rename it: "
            + ", ".join(own)
        )
    if looks:  # screen leaves out a login_screen.mp4: it takes it for its own result
        fail(
            f"a name ends like a step's result ({', '.join(ends)}), rename it: "
            + ", ".join(looks)
        )
    if prefix:  # a step's results for bottle (bottle_*) would take bottle_blue's too
        fail(
            "one name starts another, rename one (bottle and bottle_blue -> bottle-red): "
            + ", ".join(prefix)
        )
    scripts = {safe[q]: scripts[q.stem] for q in pushed if q.stem in scripts}
    current = {safe[q]: q for q in pushed}
    origin = {
        safe[q]: safe[q] for q in pushed
    }  # the pushed file each current one came from
    parent = {}  # the file of the step before that each one was made from
    carried = {}  # pushed file -> (suffix, file) a step made beside it, for every later step (a voice-over's .srt)
    whole = set(
        current
    )  # still a whole pushed video: its script fits it, not a clip of it
    log, record, kept = [], [], []
    source_file = {safe[q]: q.name for q in pushed}
    pushed_stem = {
        safe[q]: q.stem for q in pushed
    }  # a cue file is named after the pushed file
    folder = src if src.is_dir() else src.parent
    work = pathlib.Path(tempfile.mkdtemp(prefix="factory-", dir=out))
    try:
        for i, st in enumerate(steps):
            tool = st["tool"]
            items = (
                {safe[q]: q for q in pushed} if st["on"] == "input" else dict(current)
            )
            twins, twins_of = (
                {},
                {},
            )  # the one that runs -> the others made from the same file
            if st["once"] and st["side"]:
                for stem in sorted(
                    items
                ):  # only what that step made from one file shares
                    made_by = parent.get(stem)
                    group = made_by[1] if made_by and made_by[0] == st["once"] else stem
                    first = next((x for x in twins if twins_of.get(x) == group), None)
                    if first is None:
                        twins[stem], twins_of[stem] = [], group
                    else:
                        twins[first].append(stem)
                items = {stem: items[stem] for stem in twins}
            cues = {}
            got = step_env(
                st, steps
            )  # grade alone still works: a look, or a reference picture
            alone_ok = tool == "grade" and (
                got.get("LUT") or got.get("MATCH", "first").strip() != "first"
            )
            if len(items) < st["least"] and not alone_ok:  # too few files for this step
                print(f"\n== {tool}: needs {st['least']} files, left out", flush=True)
                log.append((tool, 0.0, 0))
                record.append(
                    {"step": tool, "side": st["side"], "settings": {}, "left out": True}
                )
                continue
            if st[
                "needs"
            ]:  # only the files pushed with their cue file (or all, with a shared one)
                suffix, shared = st["needs"]
                for stem in items:
                    cue = (
                        folder
                        / f"{pushed_stem.get(origin.get(stem, stem), stem)}{suffix}"
                    )
                    if cue.is_file() or (folder / shared).is_file():
                        cues[stem] = cue
                items = {stem: f for stem, f in items.items() if stem in cues}
                if not items:
                    print(
                        f"\n== {tool}: no {suffix} or {shared} pushed, left out",
                        flush=True,
                    )
                    log.append((tool, 0.0, 0))
                    record.append(
                        {
                            "step": tool,
                            "side": st["side"],
                            "settings": {},
                            "left out": True,
                        }
                    )
                    continue
            step_in, step_out = work / f"{i:02d}-{tool}-in", work / f"{i:02d}-{tool}"
            step_in.mkdir()
            step_out.mkdir()
            if tool != "studio":  # studio would clean a music track too
                for e in (
                    extras
                ):  # a side step would take a background or a music track for work
                    if (
                        st["side"] or not st.get("media_extras", True)
                    ) and e.suffix.lower() in MEDIA:
                        continue  # a background or a music track is not work for this step
                    if (
                        not st.get("script", True)
                        and e.suffix.lower() == ".txt"
                        and e.stem in pushed_stem.values()
                    ):
                        continue  # a step that hears the video itself gets no script
                    link(e, step_in / e.name)
                for (
                    stem
                ) in items:  # the script follows the whole video, under its new name
                    script = scripts.get(origin.get(stem, stem))
                    if (
                        script
                        and st.get("script", True)
                        and stem in whole
                        and not (step_in / f"{stem}.txt").exists()
                    ):
                        link(script, step_in / f"{stem}.txt")
            for (
                stem,
                cue,
            ) in cues.items():  # the cue follows the file under its name in the chain
                if cue.is_file():
                    link(cue, step_in / f"{stem}{st['needs'][0]}")
            if cues and (folder / st["needs"][1]).is_file():
                link(folder / st["needs"][1], step_in / st["needs"][1])
            for stem in items:  # an edited <name>.srt follows the whole recording too
                for suffix in st["follows"]:
                    own = (
                        folder
                        / f"{pushed_stem.get(origin.get(stem, stem), stem)}{suffix}"
                    )
                    if own.is_file() and stem in whole:
                        link(own, step_in / f"{stem}{suffix}")
            for (
                stem
            ) in items:  # what the step before made beside it (it wins a pushed .srt)
                for suffix, c in carried.get(origin.get(stem, stem), ()):
                    link(c, step_in / f"{stem}{suffix}")
            for stem, f in items.items():  # last: the step's input wins any name
                link(f, step_in / f"{stem}{f.suffix.lower()}")
            env = step_env(st, steps)
            if tool == "contactsheet" and not env.get("TITLE", "").strip():
                env["TITLE"] = folder.resolve().name  # not the step folder
            ref = env.get(
                "MATCH", ""
            ).strip()  # a reference picture ONLY left out still reaches grade
            if (
                ref not in ("", "first")
                and (folder / ref).is_file()
                and not (step_in / ref).exists()
            ):
                link(folder / ref, step_in / ref)
            if len(items) < st["least"] and env.get("MATCH", "").strip() == "first":
                env.pop(
                    "MATCH", None
                )  # one picture with a look: the look alone, nothing to match
            env.pop("ONLY", None)
            t0 = time.time()
            code, _ = run(tool, step_in, step_out, env)
            note = (
                step_out / "_voice.json"
            )  # which model read a script, for prod rights
            if note.is_file() and not (
                (out / note.name).is_file()
                and voice_rank(out / note.name) >= voice_rank(note)
            ):
                shutil.copy2(note, out / note.name)
            log.append((tool, time.time() - t0, code))
            own = f"{tool.upper()}_"
            mine = set(st["env"]) | {
                k[len(own) :] for k in os.environ if k.startswith(own)
            }
            record.append(
                {
                    "step": tool,
                    "side": st["side"],
                    "settings": {k: env.get(k) for k in sorted(mine)},
                }
            )
            # results worth keeping go to the job folder at once: a later failure does not lose them
            for stem in items:
                for pattern in st["keep"]:
                    for f in sorted(step_out.glob(pattern.format(s=glob.escape(stem)))):
                        # tree: a file in a folder keeps its folder (300x250/index.html, ar/duck/...);
                        # flat, every size's index.html would be one file
                        dest = out / (
                            f.relative_to(step_out) if st.get("tree") else f.name
                        )
                        if f.is_file() and not dest.exists():
                            dest.parent.mkdir(parents=True, exist_ok=True)
                            shutil.copy2(f, dest)
                            kept.append(dest)
                        for twin in twins.get(stem, ()) if st["share"] else ():
                            # the story gets the post's text, under its name
                            dest = out / (twin + f.name[len(stem) :])
                            if f.is_file() and not dest.exists():
                                shutil.copy2(f, dest)
                                kept.append(dest)
            if code:
                fail(f"step {tool} failed (exit {code}); the log above says why")
            if st["side"]:
                continue
            nxt = {}
            if st[
                "gather"
            ]:  # every file went in, one comes out: it stands for them all
                made = sorted(
                    p
                    for p in step_out.glob(st["makes"])
                    if p.is_file() and p.suffix.lower() in MEDIA | MODELS
                )
                if len(made) != 1:
                    fail(
                        f"step {tool} made {len(made)} files like {st['makes']}, not one"
                    )
                one = made[0]
                nxt[one.stem] = one
                origin[one.stem] = name
                source_file[name] = ", ".join(
                    sorted(
                        source_file[o] for o in set(source_file) & set(safe.values())
                    )
                )
                parent[one.stem] = (tool, name)
                current = nxt
                continue
            for stem, f in current.items():
                made = made_for(stem, st["makes"], step_out)
                if not made:
                    if not st["optional"]:
                        fail(
                            f"step {tool} made nothing for {f.name} (looked for {st['makes'].format(s=stem)})"
                        )
                    print(
                        f"{tool}: nothing made for {f.name}, it goes on as it was",
                        flush=True,
                    )
                    if (
                        stem in nxt
                    ):  # a pushed talk_studio.mp4 next to the studio result of talk.mp4
                        fail(
                            f"two files end as {f.name} after {tool}; rename the pushed one"
                        )
                    nxt[stem] = f
                    continue
                for made_file in made:
                    # talk.mp4 made talk_studio while a pushed talk_studio.mp4 is in the chain
                    if made_file.stem in nxt or (
                        made_file.stem in current and made_file.stem != stem
                    ):
                        fail(
                            f"two files end as {made_file.name} after {tool}; rename the pushed one"
                        )
                    nxt[made_file.stem] = made_file
                    kept_beside = [(x, step_out / f"{made_file.stem}{x}") for x in st["carry"]
                                   if (step_out / f"{made_file.stem}{x}").is_file()]  # fmt: skip
                    if kept_beside:  # it wins what came before (a pushed .srt timed for the old sound)
                        carried[origin.get(stem, stem)] = kept_beside
                    origin[made_file.stem] = origin.get(stem, stem)
                    parent[made_file.stem] = (tool, stem)
                    if stem in whole and len(made) == 1 and tool != "clips":
                        whole.add(
                            made_file.stem
                        )  # still the whole video, cleaned or cut
            current = nxt
        names = final_names(current, origin, name)
        finals = []
        for stem, f in current.items():
            final = out / names[stem]
            shutil.copy2(f, final)
            finals.append(final)
        moved, moved_path = {}, {}
        for f in kept:  # a side file made for a finished one takes its short name
            if f.parent != out:
                continue  # inside a folder (ar/duck/model.glb): its page names it as it is
            new = f.with_name(renamed(f.name, names))
            shape = shape_of(f) if f.suffix.lower() in VIDEO else ""
            if shape and not new.stem.endswith(
                f"_{shape}"
            ):  # a clip prod post can find
                new = new.with_name(f"{new.stem}_{shape}{new.suffix}")
            if new != f and not new.exists():
                f.rename(new)
                moved_path[f] = new
                if (
                    f.parent == out
                ):  # links in an article or post text name top-level files
                    moved[f.name] = new.name
        for (
            f
        ) in out.iterdir():  # an article links its pictures by name: the links follow
            if moved and f.suffix.lower() in {".md", ".html", ".txt"} and f.is_file():
                text = f.read_text(encoding="utf-8", errors="replace")
                fixed = text
                for old, new_name in sorted(moved.items(), key=lambda kv: -len(kv[0])):
                    fixed = fixed.replace(old, new_name)
                if fixed != text:
                    f.write_text(fixed, encoding="utf-8")
        report = []
        clips = [moved_path.get(f, f) for f in kept if f.suffix.lower() in VIDEO]
        for final in finals + clips:
            if final.suffix.lower() in MODELS:
                report.append(
                    f"{final.name}: a 3D model, not checked against the social apps"
                )
                continue
            if FACTORIES[name].get("print") and final.suffix.lower() == ".png":
                # a print recipe's PNG (an A3 poster with bleed, a logo) is not for the apps
                report.append(
                    f"{final.name}: a print file, not checked against the social apps"
                )
                continue
            _code, text = run(
                "qc", final, None, {k: v for k, v in os.environ.items() if k != "ONLY"}
            )
            report.append(text)
        (out / "qc.txt").write_text("\n".join(report) + "\n", encoding="utf-8")
    finally:
        shutil.rmtree(work, ignore_errors=True)
        lines = [
            f"{t:<9} {d:6.0f} s" + ("" if c == 0 else f"  (exit {c})")
            for t, d, c in log
        ]
        lines.append(f"{'total':<9} {sum(d for _, d, _ in log):6.0f} s")
        (out / "steps.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
    (out / "factory.txt").write_text(json.dumps(
        {"factory": name, "steps": record, "made": {names[stem]: source_file.get(origin.get(stem)) for stem in current}},
        ensure_ascii=False, indent=1) + "\n", encoding="utf-8")  # fmt: skip
    print("\n" + "\n".join(lines))
    for final in finals:
        print(f"made {final.name}")


SHAPES = (("9x16", 9 / 16), ("4x5", 4 / 5), ("1x1", 1.0), ("16x9", 16 / 9))


def shape_of(f):
    """9x16 / 4x5 / 1x1 / 16x9 when a video or picture has that shape, else ''."""
    r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                        "stream=width,height", "-of", "csv=p=0", str(f)],
                       capture_output=True, text=True, check=False)  # fmt: skip
    try:
        w, h = (int(x) for x in r.stdout.strip().split(",")[:2])
    except ValueError:
        return ""
    return next((n for n, ratio in SHAPES if abs(w / h - ratio) < 0.01 * ratio), "")


def final_names(current, origin, factory_name):
    """Short names for the finished files: <source>_<shape>.<ext>, numbered
    (<source>_01_9x16.mp4) when one source gave several; the shape ending is
    what prod post looks for. A file with no such shape (sound) is
    <source>_<factory>.<ext>."""
    by_source = {}
    for stem in current:
        by_source.setdefault(origin.get(stem, stem), []).append(stem)
    names, used = {}, set()
    for source, stems in sorted(by_source.items()):
        for i, stem in enumerate(sorted(stems), 1):
            f = current[stem]
            base = f"{source}_{i:02d}" if len(stems) > 1 else source
            shape = shape_of(f) if f.suffix.lower() in VIDEO | IMAGE else ""
            name, n = f"{base}_{shape or factory_name}{f.suffix.lower()}", 2
            while name.lower() in used:  # another source already took it
                name, n = f"{base}-{n}_{shape or factory_name}{f.suffix.lower()}", n + 1
            used.add(name.lower())
            names[stem] = name
    return names


def renamed(filename, names):
    """A side file made for a finished one gets its short name too
    (<long stem>_tiktok.txt -> <short stem>_tiktok.txt)."""
    for stem, new in sorted(names.items(), key=lambda kv: -len(kv[0])):
        short = pathlib.Path(new).stem
        short = re.sub(
            r"_(9x16|4x5|1x1|16x9)$", "", short
        )  # prod post pairs <name>_9x16 with <name>_*.txt
        for sep in ("_", "."):
            if filename.startswith(stem + sep):
                return short + filename[len(stem) :]
    return filename


def describe(as_json=False):
    broken = use_recipes()
    rows = []
    for name, f in FACTORIES.items():
        rows.append({"name": name, "does": f["does"], "takes": f["takes"], "cmd": f"prod factory {name} <project>",
                     "source": f.get("source", "built-in"),
                     "steps": [{"tool": s["tool"], "side": s["side"], "on": s["on"], "note": s["note"],
                                "defaults": s["env"]} for s in f["steps"]]})  # fmt: skip
    for name, k in KITS.items():
        rows.append({"name": name, "does": k["does"], "takes": k["takes"], "cmd": f"prod factory {name} <project>",
                     "source": "built-in", "kind": "kit",
                     "steps": [{"tool": t, "side": True, "on": "input", "note": note, "defaults": {}}
                               for t, _p, _w, note in k["steps"]]})  # fmt: skip
    if as_json:
        print(json.dumps(rows, ensure_ascii=False, indent=1))
        return
    for r in rows:
        mine = "" if r["source"] == "built-in" else f"  (your recipe: {r['source']})"
        print(f"\n{r['name']}: {r['does']}{mine}")
        print(f"  takes: {r['takes']}")
        for s in r["steps"]:
            mark = "  (side)" if s["side"] else ""
            print(f"  - {s['tool']:<9} {s['note']}{mark}")
        print(f"  run: {r['cmd']} [KEY=VALUE...]")
    for file, why in broken.items():
        print(f"\nrecipe {RECIPES / file} cannot be used: {why}", file=sys.stderr)


def check(path):
    """prod recipe add: a recipe file read as the factory would read it."""
    try:
        name, f = load_recipe(path)
    except (ValueError, OSError) as e:
        sys.exit(f"{path}: {e}")
    print(f"{name}: ok, {len(f['steps'])} step(s): " + " -> ".join(
        s["tool"] + (" (side)" if s["side"] else "") for s in f["steps"]))  # fmt: skip


if __name__ == "__main__":
    if sys.argv[1:2] == ["check"] and len(sys.argv) == 3:
        check(sys.argv[2])
    else:
        describe("--json" in sys.argv[1:])
