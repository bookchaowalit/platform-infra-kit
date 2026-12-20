"""prod tools: what every prod tool does, in one list an AI (or a person) can read.

Each entry says how to call the tool from the Mac, what it does, what it takes
and makes, where it runs and what it costs, so a planner can pick and chain
tools without reading their code. The Thai title, the settings and their
defaults come from prod howto's guides (prod_howto.GUIDES) where a guide exists.

  prod tools                     one line per tool
  prod tools subtitles video     only tools matching every word
  prod tools --json [words]      the same as JSON (for AI agents; MCP prod_tools)

Fields:
  cmd      how to run it from the Mac (<project> is a folder pushed with prod push)
  does     what it does, in plain English
  area     video, image, audio, 3d, text, delivery
  takes    the kinds of file it reads from the project (video, picture, sound,
           text, 3d, prompt = only words)
  makes    the files it writes (<name> = each input's name)
  runs     gpu (a job that waits its turn for the RTX 3050), cpu (no queue: a job that starts
           at once, or a command that is done when it returns), cloud (fal.ai, paid)
  cost     money per use: every cloud tool, and a GPU tool with a paid cloud step
  title    the Thai name (prod howto), settings: KEY -> meaning, defaults
"""

import json
import sys

V, P, S, T, M3, W = "video", "picture", "sound", "text", "3d", "prompt"

# name: (cmd, does, area, takes, makes, runs, cost)
CAPS = {
    # ---- video
    "subs": (
        "prod ai subs <project>",
        "Thai subtitles from speech (Whisper); BURN=1 burns them in",
        "video",
        [V, S],
        ["<name>.srt", "<name>_subs.mp4 (BURN=1)"],
        "gpu",
        None,
    ),
    "burn": (
        "prod burn <project> <file.srt>",
        "checks an edited .srt and burns it into the video",
        "video",
        [V, T],
        ["<name>_subs.mp4"],
        "gpu",
        None,
    ),
    "captions": (
        "prod ai captions <project> [STYLE=karaoke|pop|word]",
        "animated captions burned in, the spoken word in colour",
        "video",
        [V],
        ["<name>_captions.mp4", "<name>.srt", "<name>.vtt"],
        "gpu",
        None,
    ),
    "hdr": (
        "prod ai hdr <project> [GROUP=auto|3]",
        "bracketed shots (dark, normal, bright) into one picture with detail in the shadows and the sky (exposure fusion)",
        "image",
        [P],
        ["hdr.jpg", "hdr_01.jpg ..."],
        "cpu",
        None,
    ),
    "panorama": (
        "prod ai panorama <project> [MODE=panorama|scans]",
        "overlapping shots stitched into one wide picture (or flat scans: documents, walls)",
        "image",
        [P],
        ["panorama.jpg"],
        "cpu",
        None,
    ),
    "focusstack": (
        "prod ai focusstack <project> [ALIGN=1]",
        "shots focused at different depths into one picture sharp from front to back (product and macro photos)",
        "image",
        [P],
        ["focusstack.jpg"],
        "cpu",
        None,
    ),
    "cull": (
        "prod ai cull <project> [BLUR=100] [SAME=6]",
        "sorts a shoot: blurred, near-duplicate, too dark or too bright shots apart from the keepers, with each file's numbers",
        "image",
        [P],
        ["keep/", "blurred/", "duplicates/", "dark/", "bright/", "cull.txt"],
        "cpu",
        None,
    ),
    "retouch": (
        "prod ai retouch <project> [STRENGTH=0.8]",
        "each picture's exposure, white balance and contrast set by itself, a light denoise and sharpening, with a before | after",
        "image",
        [P],
        ["<name>_retouch.jpg", "<name>_compare.jpg"],
        "cpu",
        None,
    ),
    "raw": (
        "prod ai raw <project> [WB=camera|auto] [BRIGHT=1.0]",
        "camera RAW files (CR2, CR3, NEF, ARW, DNG, RAF ...) developed to 16-bit TIFF and JPEG",
        "image",
        [P],
        ["<name>.tif", "<name>.jpg"],
        "cpu",
        None,
    ),
    "proxy": (
        "prod ai proxy <project> [SHORT=540] [FORMAT=mp4|prores]",
        "small copies of big videos for editing on a slow computer or sending (same length, frame rate and sound)",
        "video",
        [V],
        ["<name>_proxy.mp4", "proxy.txt"],
        "cpu",
        None,
    ),
    "scenes": (
        "prod ai scenes <project> [THRESHOLD=0.3] [MIN=1] [SPLIT=1]",
        "finds every cut in a video: a list with times, a contact sheet of each scene's first frame, each scene as its own clip",
        "video",
        [V],
        ["<name>_scenes.txt", "<name>_scenes.jpg", "<name>_scene01.mp4 ..."],
        "cpu",
        None,
    ),
    "chromakey": (
        "prod ai chromakey <project> [COLOR=auto] [SIMILARITY=0.12] [BG=#hex|file]",
        "takes a green or blue screen out: a clip with transparency for Final Cut Pro, or the result over a new background",
        "video",
        [V],
        ["<name>_key.mov", "<name>_keyed.mp4", "<name>_key_check.jpg"],
        "cpu",
        None,
    ),
    "track": (
        "prod ai track <project> BOX=x1,y1,x2,y2 [AT=0] [ATTACH=logo.png] [FOLLOW=all|scale|move]",
        "follows a thing through a video (place, size, turn) and pins a picture to it; the path as a CSV",
        "video",
        [V, P],
        ["<name>_track.csv", "<name>_track.mp4", "<name>_tracked.mp4"],
        "cpu",
        None,
    ),
    "composite": (
        "prod ai composite <project> [POS=..] [SCALE=0.3] [WHEN=a-b] [BLEND=normal|screen|..]",
        "lays pictures and videos over a video (<name>_over.png or a <name>_layers.txt): place, size, time, fade and blend mode",
        "video",
        [V, P, T],
        ["<name>_comp.mp4", "<name>_comp_check.jpg"],
        "cpu",
        None,
    ),
    "restorevideo": (
        "prod ai restorevideo <project> [DENOISE=4] [COLOR=0.7] [DEINTERLACE=auto]",
        "old or poor video cleaned: interlace lines, noise, flicker, banding and faded colour, with a before | after",
        "video",
        [V],
        ["<name>_restored.mp4", "<name>_compare.mp4"],
        "cpu",
        None,
    ),
    "credits": (
        "prod ai credits <project> [ASPECT=16:9] [SECONDS=auto] [BG=#hex|file] [THEME=dark]",
        "rolling end credits from a credits.txt (title, sections, role | name, logos, an end line that holds), with music if pushed",
        "text",
        [T, P, S],
        ["credits.mp4", "credits_alpha.mov", "credits_check.jpg"],
        "cpu",
        None,
    ),
    "mix": (
        "prod ai mix <project> [DUCK=10] [LUFS=-14]",
        "several sound files into one track: level, pan, start, fades, loops; music ducked under voice (a mix.txt)",
        "audio",
        [S, T],
        ["mix.wav", "mix.mp3", "mix.txt"],
        "cpu",
        None,
    ),
    "master": (
        "prod ai master <project> [STYLE=music|podcast|voice] [LUFS=-14] [WIDTH=1]",
        "a finished track made ready to publish: tone, glue compression, width, loudness and peaks under -1 dBTP, with an A/B",
        "audio",
        [S, V],
        ["<name>_master.wav", "<name>_master.mp3", "<name>_ab.mp3"],
        "cpu",
        None,
    ),
    "eq": (
        "prod ai eq <project> [EQ=voice|warm|bright|bass|demud|telephone] [BANDS=Hz:dB:Q,..]",
        "tone shaped with a preset or your own bands, rumble and hiss cut, with a before | after spectrum picture",
        "audio",
        [S, V],
        ["<name>_eq.wav", "<name>_eq_spectrum.png"],
        "cpu",
        None,
    ),
    "compressor": (
        "prod ai compressor <project> [PRESET=voice|music|gentle|heavy] [RATIO=..]",
        "loud and quiet parts brought closer together, the level kept; the loudness range before and after",
        "audio",
        [S, V],
        ["<name>_comp.wav"],
        "cpu",
        None,
    ),
    "deesser": (
        "prod ai deesser <project> [AMOUNT=0.6] [FREQ=0.5]",
        "sharp s, ch and sh sounds softened in speech and singing; how much quieter they got",
        "audio",
        [S, V],
        ["<name>_deess.wav"],
        "cpu",
        None,
    ),
    "audioalign": (
        "prod ai audioalign <project> [REF=name] [SOUND=name]",
        "recordings of the same moment lined up (camera and recorder, several mics), clock drift fixed; a video gets the recorder's sound",
        "audio",
        [S, V],
        ["<name>_aligned.wav", "align.txt", "<video>_synced.mp4"],
        "cpu",
        None,
    ),
    "foley": (
        "prod ai foley <project> [AUTO=cuts] [WHOOSH=whoosh.wav]",
        "sound effects laid on a video at set times from <name>_foley.txt, or a whoosh at every cut",
        "audio",
        [V, S, T],
        ["<name>_foley.mp4", "<name>_foley.txt"],
        "cpu",
        None,
    ),
    "soundscape": (
        "prod ai soundscape <project> [SCENE=rain,wind] [SECONDS=60] [LUFS=-24]",
        "an ambience bed of any length that loops without a seam: built-in rain, wind, ocean, stream, fire, night, city, room, plus your files",
        "audio",
        [S, T],
        ["soundscape.wav", "soundscape.mp3", "soundscape.txt"],
        "cpu",
        None,
    ),
    "midi": (
        "prod ai midi <project> [BPM=120] [QUANT=0|16] [PROGRAM=0]",
        "a hummed or played melody written as MIDI; a .mid played back; a melody typed as text into MIDI",
        "audio",
        [S, T],
        ["<name>.mid", "<name>_notes.txt", "<name>_preview.wav"],
        "cpu",
        None,
    ),
    "brandguide": (
        "prod ai brandguide <project> [BRAND_NAME='..'] [TAGLINE='..'] [ACCENT=#hex]",
        "a brand guideline from the brand kit or a pushed logo: logo use and clear space, don'ts, colours with HEX, RGB, CMYK and contrast, type, examples",
        "image",
        [P],
        [
            "brandguide.pdf",
            "brandguide_01.png ...",
            "brand_colors.css",
            "brand_colors.json",
        ],
        "cpu",
        None,
    ),
    "moodboard": (
        "prod ai moodboard <project> [TITLE='..'] [WORDS='a, b'] [SIZE=wide|A3|square]",
        "the project's pictures laid out as a moodboard with their colour palette (HEX) and keywords",
        "image",
        [P],
        ["moodboard.jpg", "palette.txt", "palette.css"],
        "cpu",
        None,
    ),
    "catalog": (
        "prod ai catalog <project> [COLS=2|3] [ACCENT=#hex]",
        "a product catalog from catalog.txt (sections, name, price, description, picture, code): cover, A4 pages, print files",
        "text",
        [T, P],
        ["catalog.pdf", "catalog_01.png ...", "print/"],
        "cpu",
        None,
    ),
    "brochure": (
        "prod ai brochure <project> [ACCENT=#hex]",
        "a tri-fold A4 brochure from brochure.md (six panels in reading order): outside and inside sheets, fold lines, print files",
        "text",
        [T, P],
        ["brochure_outside.png", "brochure_inside.png", "brochure.pdf", "print/"],
        "cpu",
        None,
    ),
    "stationery": (
        "prod ai stationery <project>",
        "a letterhead (PDF and a Word template), a DL envelope and an email signature from stationery.txt",
        "text",
        [T],
        ["letterhead.pdf", "letterhead.docx", "envelope_dl.pdf", "signature.html"],
        "cpu",
        None,
    ),
    "packaging": (
        "prod ai packaging <project> [SIZE=60x40x120]",
        "a tuck-end box at your size: the dieline (cut red, fold blue), your artwork per side, CMYK print file and a 3D preview",
        "image",
        [P],
        [
            "box_dieline.pdf",
            "box_dieline.svg",
            "box_flat.png",
            "box_print.pdf",
            "box_mockup.jpg",
        ],
        "cpu",
        None,
    ),
    "iconset": (
        "prod ai iconset <project> [BG=#hex|none] [PAD=0.12]",
        "one logo into every app and website icon: favicon.ico, Apple touch, Android and maskable, iOS, macOS .icns, Windows tiles, web manifest",
        "image",
        [P],
        [
            "icons/",
            "icons/favicon.ico",
            "icons/icon.icns",
            "icons/site.webmanifest",
            "icons_sheet.jpg",
        ],
        "cpu",
        None,
    ),
    "pattern": (
        "prod ai pattern <project> [LAYOUT=halfdrop|grid|brick|mirror|scatter] [TILE=1200] [PHOTO=1]",
        "a seamless repeating pattern from motifs (grid, half-drop, brick, mirror, scatter), or photos made to tile; an A3 print sheet",
        "image",
        [P],
        ["pattern_tile.png", "pattern_preview.jpg", "pattern_A3.png"],
        "cpu",
        None,
    ),
    "signage": (
        "prod ai signage <project> [SIGN=rollup,banner,aframe,...] [TITLE='..'] [PRICE=..]",
        "shop signs at real sizes (roll-up, X-stand, vinyl banner, A-frame, poster, window, table tent, shelf talker), laid out and made print-ready",
        "image",
        [P, T],
        ["<name>_<sign>.jpg", "print/<name>_<sign>_print.pdf", "signage.txt"],
        "cpu",
        None,
    ),
    "grid": (
        "prod ai grid <project> [GRID=post,story,web] [BASE=16] [SCALE=major-third]",
        "layout grids to design on (columns, gutters, margins, baseline) as PNG and SVG, and a type scale with CSS",
        "text",
        [T],
        [
            "grid_<name>.png",
            "grid_<name>.svg",
            "grids.txt",
            "typescale.png",
            "typescale.css",
        ],
        "cpu",
        None,
    ),
    "contactsheet": (
        "prod ai contactsheet <project> [COLS=4] [ROWS=5] [TITLE='..']",
        "numbered A4 pages of the project's pictures with their names, for a client to choose by number",
        "image",
        [P],
        ["contactsheet.pdf", "contactsheet_01.jpg", "contactsheet.txt"],
        "cpu",
        None,
    ),
    "restorephoto": (
        "prod ai restorephoto <project> [STRENGTH=0.6] [COLOR=1] [FACE=0]",
        "old photos: scratches, cracks and dust filled, faded colour and contrast brought back, colour cast and noise taken off",
        "image",
        [P],
        ["<name>_restored.jpg", "<name>_mask.png", "<name>_compare.jpg"],
        "cpu",
        None,
    ),
    "keyframe": (
        "prod ai keyframe <project>",
        "layers (pictures, Thai text, shapes) moved by a keyframes.txt: place, size, turn, opacity, reveal, eases; MP4, transparent MOV and Lottie",
        "video",
        [T, P],
        [
            "keyframes.mp4",
            "keyframes_alpha.mov",
            "keyframes.json",
            "keyframes_lottie.html",
        ],
        "cpu",
        None,
    ),
    "logomotion": (
        "prod ai logomotion <project> [STYLE=pop|slide|wipe|spin|drop|fade|all] [TAGLINE='..'] [ASPECT=16:9]",
        "a logo intro or outro in one of six styles (or all to choose from): MP4, transparent MOV, GIF and Lottie",
        "image",
        [P],
        [
            "logo_<style>.mp4",
            "logo_<style>_alpha.mov",
            "logo_<style>.gif",
            "logo_<style>.json",
        ],
        "cpu",
        None,
    ),
    "lottie": (
        "prod ai lottie <project> [STYLE=pop|...]",
        "a Lottie JSON animation for websites and apps from a keyframes.txt or a pushed logo.png, with a page to preview it",
        "text",
        [T, P],
        ["<name>.json", "<name>_lottie.html"],
        "cpu",
        None,
    ),
    "kinetictext": (
        "prod ai kinetictext <project> [STYLE=pop|slide|stack] [WPS=2.5] [ASPECT=9:16]",
        "kinetic typography: words of text.txt pop, slide or stack in time (Thai breaks between words), *marked* words in the accent colour, timed to a pushed voice",
        "text",
        [T, S],
        ["kinetic.mp4", "kinetic_alpha.mov", "kinetic_check.jpg"],
        "cpu",
        None,
    ),
    "explainer": (
        "prod ai explainer <project> [ASPECT=16:9] [MUSIC=file]",
        "an explainer video from explainer.txt scenes (heading, a picture, points) with transitions, stretched to a pushed narration, music under it",
        "text",
        [T, P, S],
        ["explainer.mp4", "explainer_alpha.mov", "explainer_check.jpg"],
        "cpu",
        None,
    ),
    "character2d": (
        "prod ai character2d <project> [MOVE=idle|wave|nod|talk|dance|all] [SECONDS=4]",
        "a 2D character from its layer PNGs (body, head, arms, legs ...): idle, wave, nod, talk (mouth with the voice), dance; blinks",
        "image",
        [P, S],
        ["char_<move>.mp4", "char_<move>_alpha.mov", "char_<move>.gif", "char_rig.jpg"],
        "cpu",
        None,
    ),
    "brief": (
        "prod ai brief <project> [TEXT_LANG=th]",
        "a creative brief from the client's notes (brief.txt): goal, audience, message, tone, what to make with which prod tool, order of work, metrics, and the questions still to ask",
        "text",
        [T],
        ["brief.md", "brief.json", "plan.txt"],
        "gpu",
        None,
    ),
    "storyboard": (
        "prod ai storyboard <project> [ASPECT=16:9] [PER_PAGE=6]",
        "a script split into shots (or a pushed shots.csv) drawn as storyboard pages: a framing sketch or your picture per shot, its action, words, text and sound",
        "text",
        [T, P],
        ["storyboard.pdf", "storyboard_01.png", "shots.csv", "storyboard.txt"],
        "gpu",
        None,
    ),
    "shotlist": (
        "prod ai shotlist <project> [START=09:00] [TAKES=3]",
        "the shots arranged for the shoot day: grouped by place and set-up (wide first), cast, props, kit and times, as a call sheet",
        "text",
        [T],
        ["shotlist.csv", "callsheet.html", "shotlist.txt"],
        "gpu",
        None,
    ),
    "optimize": (
        "prod ai optimize <project> [FOR=web|email|line] [MAXKB=] [MAXMB=10]",
        "pictures and videos made small for the web, email and LINE: WebP, AVIF, progressive JPEG at the best quality that fits, web MP4 with faststart; sizes and SSIM",
        "delivery",
        [P, V],
        [
            "<name>.webp",
            "<name>.avif",
            "<name>_web.jpg",
            "<name>_web.mp4",
            "optimize.txt",
        ],
        "cpu",
        None,
    ),
    "variants": (
        "prod ai variants <project> TITLES='a||b' [STYLES=overlay,split] [SIZE=post]",
        "versions of a design to A/B test: titles x styles laid out by prod ai layout, lettered A, B, C ... in one sheet",
        "delivery",
        [P, T],
        ["A_*.jpg", "B_*.jpg", "variants.jpg", "variants.txt"],
        "cpu",
        None,
    ),
    "abtest": (
        "prod ai abtest <project>",
        "which version won from abtest.txt (name, saw, acted): a two-proportion z-test at 95% confidence, or how many more people it needs",
        "delivery",
        [T],
        ["abtest.txt"],
        "cpu",
        None,
    ),
    "brandcheck": (
        "prod ai brandcheck <project> [PALETTE=#hex,#hex]",
        "pictures and videos checked against the brand kit: off-brand colour share, the logo found or not, the logo too near the edge",
        "delivery",
        [P, V],
        ["brandcheck.txt", "brandcheck.jpg"],
        "cpu",
        None,
    ),
    "a11y": (
        "prod ai a11y <project> [ALT=1]",
        "accessibility: colour-blind views and text contrast for pictures; seizure-risk flashing and subtitles for videos; alt text with ALT=1 (GPU)",
        "delivery",
        [P, V],
        ["<name>_colourblind.jpg", "a11y.txt"],
        "cpu",
        None,
    ),
    "roi": (
        "prod ai roi <project> [DAYS=90] [PROJECT=name]",
        "what a project earned (roi.txt: income, other costs, hours) against its machine cost from prod cost: profit, return and baht per hour",
        "delivery",
        [T],
        ["roi.txt"],
        "cpu",
        None,
    ),
    "menu": (
        "prod ai menu <project> [THEME=light|dark] [COLUMNS=auto|1|2]",
        (
            "a restaurant or cafe menu from menu.txt (sections, dishes, prices, recommended dishes, "
            "pictures on top): A4 with the print-shop files, 4:5 posts and 9:16 stories"
        ),
        "image",
        [T, P],
        [
            "menu_a4_01.png",
            "menu_a4_01_print.pdf",
            "menu_post_01_4x5.jpg",
            "menu_story_01_9x16.jpg",
        ],
        "cpu",
        None,
    ),
    "infographic": (
        "prod ai infographic <project> [ASPECT=4:5|9:16|1:1|A4] [THEME=light|dark]",
        (
            "an infographic from a short outline: big numbers, numbered steps, a bar chart, ticks and "
            "the source, in the brand look; A4 also as a print PDF"
        ),
        "image",
        [T],
        ["<name>.png", "<name>.jpg", "<name>.pdf (A4)"],
        "cpu",
        None,
    ),
    "namecard": (
        "prod ai namecard <project> [STYLE=color|white] [SIZE=card|card-eu]",
        (
            "business cards from namecard.txt in the brand look, front and back, with the print-shop "
            "files (CMYK PDF and TIFF, crop marks, a proof)"
        ),
        "image",
        [T],
        [
            "cardNN_front.png",
            "cardNN_back_print.pdf",
            "cardNN_front_proof.jpg",
            "namecards.jpg",
        ],
        "cpu",
        None,
    ),
    "sticker": (
        "prod ai sticker <project> [OUTLINE=8] [TEXT=bottom|top] [FONT=mali]",
        (
            "a sticker pack from character pictures: cut out, a white die-cut edge, Thai words from "
            "stickers.txt; LINE Creators Market files and zip, Telegram and WhatsApp sets"
        ),
        "image",
        [P, T],
        [
            "line_stickers.zip",
            "line/01.png",
            "telegram/01.png",
            "whatsapp/01.webp",
            "stickers_sheet.jpg",
        ],
        "gpu",
        None,
    ),
    "webtoon": (
        "prod ai webtoon <project> [FONT=mali|itim|sarabun] [WIDTH=800]",
        (
            "an episode as one vertical strip from the panels and a script: Thai speech, thought "
            "and shout bubbles, narration boxes, sound effects; cut into Webtoon pieces"
        ),
        "image",
        [P, T],
        ["<name>_strip.png", "<name>_001.jpg", "<name>_thumb.jpg", "<name>.html"],
        "cpu",
        None,
    ),
    "slides": (
        "prod ai slides <project> [ASPECT=16:9|4:3|1:1|4:5] [THEME=light|dark]",
        (
            "a deck from a Markdown outline (cover, points, picture, big number, quote, section): "
            "an editable .pptx, a .pdf and a picture a slide, in the brand look"
        ),
        "image",
        [T, P],
        ["<name>.pptx", "<name>.pdf", "<name>_01_16x9.jpg", "<name>_sheet.jpg"],
        "cpu",
        None,
    ),
    "mograph": (
        "prod ai mograph <project> [ASPECT=9:16] [AT=top|middle|bottom] [BG=gradient|#hex] [TITLE='..|..'] [PRICE=..] [CTA=..]",
        (
            "motion graphics from mograph.txt (title, words, counting number, struck price, lower third, "
            "button, logo) on a gradient or footage, plus a transparent layer for Final Cut Pro"
        ),
        "video",
        [T, P, V],
        ["mograph.mp4 or <name>_mograph.mp4", "mograph_alpha.mov", "mograph_check.jpg"],
        "cpu",
        None,
    ),
    "uipop": (
        "prod ai uipop <project> [THEME=light|dark] [MOTION=lively|soft]",
        "phone-screen cards (notification, AirDrop-style pop-up with a pointer click, copy menu with a highlight sweep, folder) animated over video at the times in <name>_ui.txt",
        "video",
        [V, T],
        ["<name>_ui.mp4", "<name>_check.jpg"],
        "cpu",
        None,
    ),
    "voiceover": (
        "prod ai voiceover <project> [START=0.5] [MIX=replace|over] [VOICE=name]",
        (
            "a Thai voice-over read from <name>_vo.txt by prod tts and laid over each video, "
            "the video held on its last frame when the voice is longer"
        ),
        "audio",
        [V, T],
        ["<name>_vo.mp4", "<name>_vo.srt", "<name>_vo.wav"],
        "gpu",
        None,
    ),
    "smooth": (
        "prod ai smooth <project> [FPS=60|SLOW=4]",
        "in-between frames: smoother or slow motion",
        "video",
        [V],
        ["<name>_<FPS>fps.mp4 (FPS=60)", "<name>_slow<N>x.mp4 (SLOW=N)"],
        "gpu",
        None,
    ),
    "vupscale": (
        "prod ai vupscale <project> [SCALE=2]",
        "enlarges short video, up to 4K",
        "video",
        [V],
        ["<name>_x2.mp4"],
        "gpu",
        None,
    ),
    "stable": (
        "prod ai stable <project> [SMOOTH=30]",
        "steadies shaky handheld video",
        "video",
        [V],
        ["<name>_stable.mp4", "<name>_compare.mp4"],
        "cpu",
        None,
    ),
    "grade": (
        "prod ai grade <project> [LUT=film|..] [MATCH=ref.jpg]",
        "one colour look over clips and pictures, or matches them to a reference",
        "video",
        [V, P],
        ["<name>_graded.*", "<name>_grade.cube", "grade.jpg"],
        "gpu",
        None,
    ),
    "reframe": (
        "prod ai reframe <project> [ASPECT=9:16|4:5|1:1]",
        "wide video made tall, the crop following the faces",
        "video",
        [V],
        ["<name>_9x16.mp4 (or _4x5, _1x1)"],
        "gpu",
        None,
    ),
    "clips": (
        "prod ai clips <project> [CLIPS=3] [FIT=blur|face|crop]",
        "the best moments of a long video as short 9:16 clips with subtitles",
        "video",
        [V],
        ["<name>_clip01.mp4", "<name>_clip01.srt", "<name>_clips.txt"],
        "gpu",
        None,
    ),
    "jumpcut": (
        "prod ai jumpcut <project> [GAP=0.4] [FILLERS=0]",
        "cuts pauses and filler words out of talking video",
        "video",
        [V],
        ["<name>_cut.mp4", "<name>_cuts.txt"],
        "gpu",
        None,
    ),
    "text": (
        "prod ai text <project>",
        "what is said as numbered lines, to cut by deleting lines",
        "video",
        [V],
        ["<name>_text.txt"],
        "gpu",
        None,
    ),
    "textcut": (
        "prod textcut <project> <name>_text.txt",
        "cuts the video to the edited text",
        "video",
        [V, T],
        ["<name>_textcut.mp4", "<name>_textcuts.txt"],
        "gpu",
        None,
    ),
    "broll": (
        "prod ai broll <project>",
        "lays library footage over a talking video where the words fit",
        "video",
        [V],
        ["<name>_broll.mp4", "<name>_broll.txt"],
        "gpu",
        None,
    ),
    "assemble": (
        "prod ai assemble <project> [TITLE='..'] [ASPECT=9:16]",
        "joins the clips with brand intro/outro, lower thirds and cross-fades, plus chapters",
        "video",
        [V],
        ["<project>_edit.mp4", "chapters.txt", "edit.txt"],
        "gpu",
        None,
    ),
    "multicam": (
        "prod ai multicam <project>",
        "cuts a multi-camera talk to whoever is speaking",
        "video",
        [V, S],
        ["<project>_multicam.mp4", "cuts.txt", "multicam.jpg"],
        "gpu",
        None,
    ),
    "beatcut": (
        "prod ai beatcut <project> [LENGTH=60] [TRACK=..]",
        "cuts clips and pictures to the beat of a pushed song",
        "video",
        [V, P, S],
        ["<project>_beatcut.mp4", "cuts.txt"],
        "gpu",
        None,
    ),
    "screen": (
        "prod ai screen <project> [ZOOM=2]",
        "polishes a screen recording: zooms where you click and type, steadier pointer, background",
        "video",
        [V],
        ["<name>_screen.mp4", "<name>_zooms.txt", "<name>_check.jpg"],
        "gpu",
        None,
    ),
    "eyes": (
        "prod ai eyes <project>",
        "turns the eyes to the camera in talking video",
        "video",
        [V],
        ["<name>_eyes.mp4", "<name>_eyes_check.jpg", "eyes.txt"],
        "gpu",
        None,
    ),
    "blur": (
        "prod ai blur <project> [WHAT=faces,plates]",
        "hides faces and licence plates, followed over time",
        "video",
        [V, P],
        ["<name>_blur.mp4 (or .jpg/.png)", "<name>_check.jpg", "blur.txt"],
        "gpu",
        None,
    ),
    "factory": (
        "prod factory short <project>",
        (
            "finished work by chaining tools in a recipe: short, repurpose, podcast, ad, demo, graphic, "
            "videoad, promo, poster, shop, brand, printable, motionad, gameasset (prod factory list)"
        ),
        "video",
        [V, S, P, T],
        ["the recipe's finished files", "qc.txt", "steps.txt", "factory.txt"],
        "gpu",
        None,
    ),
    "autoedit": (
        "prod ai autoedit <project> [ASPECT=9:16]",
        "talking video ready to post in one job: studio sound, cuts, 9:16, captions, post text, music, qc",
        "video",
        [V],
        [
            "<name>_9x16.mp4",
            "<name>_9x16.srt",
            "<name>_instagram.txt",
            "<name>_tiktok.txt",
            "<name>_facebook.txt",
            "<name>_youtube.txt",
            "<name>_cuts.txt",
        ],
        "gpu",
        None,
    ),
    "motion": (
        "prod motion <project> [MOVE=push,left,orbit] [AI=1]",
        "makes a still picture move (3D camera move; AI=1 moves the scene, slow)",
        "video",
        [P],
        ["<name>_<move>.mp4", "<name>_ai_<seed>.mp4 (AI=1)", "<name>_depth.png"],
        "gpu",
        None,
    ),
    "video": (
        "prod video <project> 'prompt' [SECONDS=2] [ASPECT=9:16]",
        "a short clip from words (Wan2.1, no sound; about 10 min for 2 s)",
        "video",
        [W],
        ["*.mp4"],
        "gpu",
        None,
    ),
    "i2v": (
        "prod ai i2v <project> PROMPT='..'",
        "each picture as a 5-10 s clip (fal.ai)",
        "video",
        [P],
        ["<name>_i2v.mp4", "i2v.txt"],
        "cloud",
        "$0.35 per 5 s",
    ),
    "talk": (
        "prod ai talk <project>",
        "a talking video from a face picture and a Thai script <name>.txt",
        "video",
        [P, V, T],
        ["<script>_talk.mp4", "<script>.wav", "<script>.srt"],
        "gpu",
        "voice free on the GPU, mouth on fal.ai $0.20 up to 40 s",
    ),
    "lipsync": (
        "prod ai lipsync <project>",
        "moves the mouth of a face (video or picture) to a pushed voice (fal.ai)",
        "video",
        [V, P, S],
        ["<name>_lipsync.mp4", "lipsync.txt"],
        "cloud",
        "$0.20 up to 40 s",
    ),
    "dub": (
        "prod ai dub <project> [TO=en]",
        "dubs the video into another language in the speaker's own voice",
        "video",
        [V],
        [
            "<name>_<TO>.mp4 (or .wav)",
            "<name>_<TO>.srt",
            "<name>_<TO>_voice.wav",
            "<name>_<TO>.txt",
        ],
        "gpu",
        None,
    ),
    # ---- image
    "thumb": (
        "prod ai thumb <project> [TITLE='..|..']",
        "1280x720 YouTube thumbnails from the best frames",
        "image",
        [V],
        ["<name>_thumb1.jpg", "<name>_thumbs.txt"],
        "gpu",
        None,
    ),
    "gen": (
        "prod gen <project> 'prompt' [COUNT=4] [ASPECT=1:1] [LORA=name]",
        "new pictures from words (SDXL; Thai prompt works)",
        "image",
        [W],
        ["*.png", "gen.txt"],
        "gpu",
        "free; LORA= of one trained on fal.ai (prod ai lora) draws there, about $0.04 a picture",
    ),
    "sketch": (
        "prod sketch <project> 'prompt' [FOLLOW=loose|strict]",
        "a drawing (even a phone photo of paper) made into a finished picture that keeps its lines",
        "image",
        [P],
        ["<name>_N.png"],
        "gpu",
        None,
    ),
    "lineart": (
        "prod ai lineart <project>",
        "clean black line art from drawings or pictures",
        "image",
        [P],
        ["<name>_lineart.png"],
        "gpu",
        None,
    ),
    "fetch": (
        "prod fetch <project> <first-page-url> [MAX=300]",
        "a web comic's pages saved into a project by following its next links (keeps to robots.txt)",
        "image",
        [W],
        ["0001.jpg ...", "fetch.txt"],
        "cpu",
        None,
    ),
    "manga": (
        "prod ai manga <project> [FROM=ja|en|zh|ko] [SFX=1]",
        "comic or manga pages read, translated into Thai and set back in the bubbles; a .cbz and a reader page",
        "image",
        [P],
        ["<name>_th.<ext>", "<project>_th.cbz", "reader.html", "manga.txt"],
        "gpu",
        None,
    ),
    "edit": (
        "prod ai edit <project> MASK='the car' [PROMPT='..']",
        (
            "erases or redraws part of a picture (MASK= or BOX=), erases a thing from video; "
            "instead of MASK, EXTEND=9:16 draws new sides (prod ai edit <project> EXTEND=9:16)"
        ),
        "image",
        [P, V],
        [
            "<name>_extend_<seed>.png",
            "<name>_edit_<seed>.png",
            "<name>_erase.png",
            "<name>_mask.png",
            "<name>_erase.mp4 (video)",
            "edit.txt",
        ],
        "gpu",
        "free; CLOUD=1 (erasing from video with VOID on fal.ai) $0.05 for every 6.5 s",
    ),
    "product": (
        "prod ai product <project> PROMPT='on a marble counter'",
        "puts each product photo into a new scene, the product's own pixels kept",
        "image",
        [P],
        ["<name>_scene_<seed>.png", "<name>_cutout.png", "product.jpg", "product.txt"],
        "gpu",
        None,
    ),
    "face": (
        "prod ai face <project> [SCALE=2]",
        "sharper, cleaner faces in pictures",
        "image",
        [P],
        ["<name>_face.png", "<name>_face_compare.jpg", "face.txt"],
        "gpu",
        None,
    ),
    "upscale": (
        "prod ai upscale <project> [SCALE=4|2] [MAXSIDE=7200]",
        "pictures enlarged 4x (MAXSIDE caps the longer side)",
        "image",
        [P],
        ["<name>_x4.png (SCALE)"],
        "gpu",
        None,
    ),
    "rmbg": (
        "prod ai rmbg <project> [BG=..] [CLOUD=1]",
        "removes the background of pictures or video (ProRes 4444 with transparency)",
        "image",
        [P, V],
        ["<name>_cutout.png", "<name>_alpha.mov (video)"],
        "gpu",
        "free; CLOUD=1 (video cut-out on fal.ai) is paid: the job prints its estimate",
    ),
    "vector": (
        "prod vector <project> [COLORS=3]",
        "logos and drawings as SVG, PDF and EPS",
        "image",
        [P],
        ["<name>.svg", "<name>.pdf", "<name>.eps", "<name>_check.png", "vector.txt"],
        "gpu",
        None,
    ),
    "mockup": (
        "prod mockup <project> [ON=shirt,mug,frame,phone]",
        "each design on a t-shirt, tote, mug, framed poster, canvas or phone",
        "image",
        [P],
        ["<design>_<scene>.jpg", "mockup_sheet.jpg", "mockup.txt"],
        "gpu",
        None,
    ),
    "layout": (
        "prod layout <project> [TITLE='..|..'] [SIZE=post,story,A4] [STYLE=overlay|split|frame]",
        "posters, posts, banners or a carousel from pictures with Thai text and the brand kit",
        "image",
        [P, T],
        ["<name>_<size>.jpg", "layout_sheet.jpg", "layout.txt"],
        "gpu",
        None,
    ),
    "print": (
        "prod print <project> [SIZE=A3] [PAPER=coated]",
        "print-shop files: CMYK PDF with bleed and crop marks, proof, notes",
        "image",
        [P],
        ["<name>_print.pdf", "<name>_print.tif", "<name>_proof.jpg", "print.txt"],
        "gpu",
        None,
    ),
    "animate": (
        "prod animate <project> [FPS=12] [TWEEN=2]",
        "MP4, GIF and a sprite sheet from numbered drawings",
        "image",
        [P],
        [
            "<project>.mp4",
            "<project>.gif",
            "<project>_sheet.png",
            "<project>_sheet.json",
            "<project>_frames/",
        ],
        "gpu",
        None,
    ),
    "lora-cloud": (
        "prod ai lora <project> NAME=<name>",
        "teaches the picture model from 10-20 photos on fal.ai (free on the GPU: prod lora)",
        "image",
        [P],
        ["LoRA in the library"],
        "cloud",
        "$2 a LoRA",
    ),
    "lora": (
        "prod lora <project> NAME=<name> [STYLE=1]",
        "teaches the picture model a product, person or look from 6-60 pictures (about an hour)",
        "image",
        [P],
        ["<name>.safetensors", "test.jpg"],
        "gpu",
        "free; LOCAL=0 trains it on fal.ai instead ($2, same as prod ai lora)",
    ),
    # ---- audio
    "denoise": (
        "prod ai denoise <project>",
        "cleans speech and evens its level",
        "audio",
        [S, V],
        ["<name>_clean.wav", "<name>_clean.mp4 (video)"],
        "gpu",
        None,
    ),
    "studio": (
        "prod ai studio <project> [MUSIC=keep]",
        "speech made to sound studio-recorded",
        "audio",
        [S, V],
        ["<name>_studio.wav", "<name>_ab.mp3"],
        "gpu",
        None,
    ),
    "loudness": (
        "prod ai loudness <project>",
        "evens loudness to -14 LUFS",
        "audio",
        [S, V],
        ["<name>_loud.wav", "<name>_loud.mp4 (video)"],
        "gpu",
        None,
    ),
    "music": (
        "prod ai music <project> [MOOD='calm piano']",
        "a library track under each video, lower while someone speaks",
        "audio",
        [V],
        ["<name>_music.mp4", "<name>_music.txt (credits)"],
        "gpu",
        None,
    ),
    "stems": (
        "prod ai stems <project> [STEMS=2|4|6]",
        "voice and music taken apart",
        "audio",
        [S, V],
        ["<name>_vocals.wav", "<name>_music.wav", "<name>_vocals.mp4"],
        "gpu",
        None,
    ),
    "tts": (
        "prod tts <project> <script.txt> [VOICE=name]",
        "a Thai voice-over from a script",
        "audio",
        [T],
        ["<script>.wav", "<script>.mp3", "<script>.srt"],
        "gpu",
        None,
    ),
    "voice": (
        "prod voice <name> <sample> 'exact words'",
        "copies a voice from 3-12 s of speech into the library at once (no job, no queue)",
        "audio",
        [S],
        ["~/art/voices/<name>/"],
        "cpu",
        None,
    ),
    "compose": (
        "prod compose <project> 'prompt' [lyrics.txt] [SECONDS=60]",
        "new music from words, instrumental or sung (Thai works)",
        "audio",
        [W, T],
        ["<name>_<seed>.wav", "<name>_<seed>.mp3", "compose.txt"],
        "gpu",
        None,
    ),
    "sound": (
        "prod sfx <project> 'prompt' [SECONDS=5] [LOOP=1]",
        "sound effects from words, free",
        "audio",
        [W],
        ["<words>_<seed>.wav", "<words>_<seed>.mp3", "sfx.txt"],
        "gpu",
        None,
    ),
    "sfx": (
        "prod ai sfx <project> PROMPT='..'",
        "sound effects from words, or made to fit each video (fal.ai)",
        "audio",
        [W, V],
        [
            "<words>_<n>.wav",
            "<words>_<n>.mp3",
            "<name>_sfx.mp4 (video)",
            "<name>_sfx.wav",
            "sfx.txt",
        ],
        "cloud",
        "$0.002 a second; $0.001 a second to fit video",
    ),
    # ---- 3d
    "model3d": (
        "prod model3d <project> [ENGINE=hunyuan]",
        "a 3D model from one picture of an object: .glb, .usdz, .stl, turntable video",
        "3d",
        [P],
        [
            "<name>.glb",
            "<name>.usdz",
            "<name>.stl",
            "<name>_turntable.mp4",
            "<name>_preview.jpg",
        ],
        "gpu",
        None,
    ),
    "rig": (
        "prod rig <project> [MOVE=idle|walk|run]",
        "bones in a 3D model and a looping motion",
        "3d",
        [M3],
        [
            "<name>_rig.glb",
            "<name>_<move>.glb",
            "<name>_<move>.fbx",
            "<name>_<move>.mp4",
            "<name>_bones.jpg",
            "rig.txt",
        ],
        "gpu",
        None,
    ),
    "blend": (
        "prod run <scene.blend> <job> [FRAMES=all] [SAMPLES=n]",
        "renders a Blender scene",
        "3d",
        [M3],
        ["frames/", "*.mp4"],
        "gpu",
        None,
    ),
    "py": (
        "prod run <job.py> <job>",
        "builds and renders a Blender scene from Python",
        "3d",
        [T],
        ["frames/", "*.mp4"],
        "gpu",
        None,
    ),
    "sh": (
        "prod run <job.sh> <job>",
        "runs a shell job in the queue",
        "3d",
        [T],
        ["*"],
        "gpu",
        None,
    ),
    # ---- text
    "posttext": (
        "prod ai posttext <project> [BRIEF='..'] [TONE=friendly]",
        "post text per platform (TikTok, Instagram, Facebook, YouTube title and chapters)",
        "text",
        [V, P],
        [
            "<name>_tiktok.txt",
            "<name>_instagram.txt",
            "<name>_facebook.txt",
            "<name>_youtube.txt",
        ],
        "gpu",
        None,
    ),
    "article": (
        "prod ai article <project> [LENGTH=short|medium|long]",
        "a blog article and a newsletter email from what a video says",
        "text",
        [V, S],
        [
            "<name>_article.md",
            "<name>_article.html",
            "<name>_newsletter.txt",
            "article.txt",
        ],
        "gpu",
        None,
    ),
    # ---- delivery
    "social": (
        "prod social <project> [TITLE='..']",
        "9:16, 1:1, 4:5 and 16:9 versions with the brand logo, ready for prod post",
        "delivery",
        [V, P],
        ["<name>_9x16.mp4|jpg", "<name>_1x1.*", "<name>_4x5.*", "<name>_16x9.*"],
        "gpu",
        None,
    ),
    "footage": (
        "prod footage add <videos|pictures>",
        "adds B-roll to the library, indexed to search by what it shows",
        "delivery",
        [V, P],
        ["library index"],
        "gpu",
        None,
    ),
}

FIELDS = ("cmd", "does", "area", "takes", "makes", "runs", "cost")


def guides():
    try:
        import prod_howto  # noqa: PLC0415 - optional: only for the Thai titles and settings

        return prod_howto.GUIDES
    except Exception:  # noqa: BLE001 - the list works without the guides
        return {}


def registry():
    """Every tool as a dict, sorted by area then name."""
    g = guides()
    out = []
    for name, row in CAPS.items():
        entry = {"name": name, **dict(zip(FIELDS, row, strict=True))}
        base = name.removesuffix("-cloud")
        if name in g:
            entry["title"] = g[name].get("title")
            entry["howto"] = name
            entry["settings"] = g[name].get("keys") or {}
            entry["defaults"] = g[name].get("defaults") or {}
        elif base in g:
            # lora-cloud: lora's guide is the GPU (SDXL) way, not fal.ai's (FLUX): only a title
            entry["title"] = f"{g[base].get('title')} (บน fal.ai, FLUX)"
        out.append(entry)
    order = ["video", "image", "audio", "3d", "text", "delivery"]
    return sorted(out, key=lambda e: (order.index(e["area"]), e["name"]))


def matches(entry, words):
    hay = " ".join(str(v) for v in entry.values()).lower()
    return all(w.lower() in hay for w in words)


def main(argv):
    as_json = "--json" in argv
    words = [a for a in argv if a != "--json"]
    rows = [e for e in registry() if matches(e, words)]
    if as_json:
        print(json.dumps(rows, ensure_ascii=False, indent=1))
        return 0
    if not rows:
        print("no tool matches " + " ".join(words))
        return 1
    area = None
    for e in rows:
        if e["area"] != area:
            area = e["area"]
            print(f"\n{area}")
        runs = e["runs"] + (f", {e['cost']}" if e["cost"] else "")
        print(f"  {e['name']:<10} {e['does']}  [{runs}]")
        print(f"  {'':<10} {e['cmd']}")
    print(
        f"\n{len(rows)} tool(s); --json for everything; prod howto <howto> (from --json)"
        " gives the steps by hand"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
