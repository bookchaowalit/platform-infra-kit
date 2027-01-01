"""AI tools for the production pipeline, run on the WSL GPU (RTX 3050, 6 GB).

  prod-ai subs    <input> <out>   subtitles (.srt, .vtt) for each video/audio file
  prod-ai upscale <input> <out>   4x sharper images (Real-ESRGAN)
  prod-ai rmbg    <input> <out>   cut-out PNG with a transparent background
  prod-ai burn    <input> <out>   burn edited subtitles into their videos: each
                                  <name>.srt or .vtt in the folder goes into
                                  <name>.mp4 (or the only video there), giving
                                  <name>_subs.mp4 and a clean .srt/.vtt
  prod-ai denoise <input> <out>   less background noise in speech, then even
                                  loudness: <name>_clean.wav (or the video with
                                  its sound cleaned, picture untouched)
  prod-ai loudness <input> <out>  even loudness only: <name>_loud.wav (or video)
  prod-ai studio  <input> <out>   speech made to sound studio-recorded: noise, room
                                  echo and a bad microphone fixed (Sidon v0.1, MIT;
                                  prod_studio.py; MUSIC=keep, MIX, LUFS)
  prod-ai tts     <input> <out>   Thai voice-over from each <name>.txt (prod_tts.py,
                                  its own venv; settings there)
  prod-ai voice <sample> <folder> make a voice for tts from a 3-12 s recording:
                                  <folder>/voice.wav and voice.txt (what it says,
                                  from VOICE_TEXT or written down by Whisper)
  prod-ai smooth  <input> <out>   smoother motion: new in-between frames (RIFE),
                                  <name>_60fps.mp4, or slow motion <name>_slow2x.mp4
  prod-ai vupscale <input> <out>  sharper, larger video (Real-ESRGAN for video):
                                  <name>_x2.mp4, sound kept, at most 4K (3840x2160)
  prod-ai clips   <input> <out>   short vertical clips of the best moments of a
                                  long video, subtitles burned in (prod_clips.py;
                                  settings there: CLIPS, MINLEN, MAXLEN, FIT, BRIEF)
  prod-ai reframe <input> <out>   wide video made tall (9:16, 4:5 or 1:1) with a
                                  crop that keeps the faces in the picture
                                  (prod_reframe.py; ASPECT=9:16)
  prod-ai thumb   <input> <out>   YouTube thumbnails (1280x720) from the best
                                  frames, with a big title and the brand logo
                                  (prod_thumb.py; TITLE, COUNT=3, AT, STYLE, SIDE)
  prod-ai captions <input> <out>  animated captions burned in, each word lit
                                  up as it is spoken (prod_captions.py; STYLE,
                                  POS, COLOR, SIZE, MAXCHARS, WORDS)
  prod-ai music   <input> <out>   background music under each video or
                                  voice-over, lower while someone speaks
                                  (prod_music.py; TRACK, MOOD, LEVEL, DUCK)
  prod-ai gen     <input> <out>   new pictures from a text prompt (Stable
                                  Diffusion XL; prod_gen.py; PROMPT, COUNT=4,
                                  ASPECT=1:1, STEPS, CFG, SEED, NEG)
  prod-ai edit    <input> <out>   change part of a picture or make it bigger
                                  (SDXL inpainting, CLIPSeg, LaMa; prod_edit.py;
                                  EXTEND, MASK, BOX, PROMPT, COUNT=2, POS, GROW);
                                  videos: the thing taken out of every frame
                                  (SAM 2.1, Wan VACE; prod_vedit.py; WHEN, TRACK,
                                  SCENE, FAST=1, CLOUD=1)
  prod-ai product <input> <out>   each product photo put into a new scene from
                                  PROMPT; the product pixels kept (prod_product.py;
                                  ASPECT, SIZE, POS, SHADOW, SCALE, COUNT=2)
  prod-ai i2v     <input> <out>   each picture made into a 5-10 s clip from PROMPT
                                  (fal.ai cloud, prod_i2v.py; SECONDS, MODEL,
                                  END; prod_cloud.py: key, CLOUD_MAX=2 dollars)
  prod-ai lipsync <input> <out>   a face's mouth moved to fit a pushed voice
                                  (fal.ai cloud, prod_lipsync.py; MODEL)
  prod-ai talk    <input> <out>   a talking video from a face and a script <name>.txt
                                  (prod tts voice, then lipsync on fal.ai; prod_talk.py)
  prod-ai sfx     <input> <out>   sound effects from PROMPT, or sound made to fit each
                                  video (fal.ai cloud, prod_sfx.py; SECONDS, COUNT, MIX)
  prod-ai sound   <input> <out>   sound effects from PROMPT, free on the GPU
                                  (MOSS-SoundEffect v2.0; prod_sound.py; SECONDS=5,
                                  COUNT=2, LOOP=1, SEED, STEPS=50, LUFS)
  prod-ai stable  <input> <out>   shaky video made steady (ffmpeg vid.stab on the CPU,
                                  prod_stable.py; SMOOTH, SHAKY, ZOOM, TRIPOD)
  prod-ai factory <input> <out>   a finished piece by chaining tools: FACTORY=short,
                                  repurpose, podcast, ad, demo, graphic, videoad, promo, poster, shop, brand or
                                  printable, motionad or gameasset (prod_factory.py;
                                  SKIP, <STEP>_<KEY>)
  prod-ai voiceover <input> <out> a Thai voice-over read from <name>_vo.txt (or vo.txt)
                                  by prod tts, laid over each video (prod_voiceover.py;
                                  START, MIX, ORIGINAL, TAIL, VOICE, SPEED)
  prod-ai hdr     <input> <out>   bracketed shots into one picture with detail in shadows and sky
                                  (prod_photo.py; GROUP)
  prod-ai panorama <in> <out>    overlapping shots stitched into one wide picture (prod_photo.py; MODE)
  prod-ai focusstack <in> <out>  shots focused at different depths into one sharp picture (prod_photo.py; ALIGN)
  prod-ai cull    <input> <out>   sort a shoot into keep, blurred, duplicates, dark, bright
                                  (prod_photo.py; BLUR, SAME, DARK, BRIGHT)
  prod-ai retouch <input> <out>   exposure, white balance, contrast, light denoise and sharpening
                                  (prod_photo.py; STRENGTH, DENOISE, WB)
  prod-ai raw     <input> <out>   camera RAW files developed to 16-bit TIFF and JPEG (prod_photo.py;
                                  WB, BRIGHT, JPEG)
  prod-ai proxy   <input> <out>   small copies of big videos for editing (prod_vfx.py; SHORT, FORMAT)
  prod-ai scenes  <input> <out>   every cut found: a list, a contact sheet, clips (prod_vfx.py;
                                  THRESHOLD, MIN, SPLIT)
  prod-ai chromakey <input> <out> a green or blue screen taken out (prod_vfx.py; COLOR, SIMILARITY,
                                  BLEND, SPILL, BG)
  prod-ai track   <input> <out>   a thing followed through a video, a picture pinned to it
                                  (prod_vfx.py; BOX, AT, ATTACH, FOLLOW, SMOOTH)
  prod-ai composite <input> <out> layers over a video from <name>_over.* or <name>_layers.txt
                                  (prod_vfx.py; POS, SCALE, WHEN, OPACITY, BLEND, FADE)
  prod-ai restorevideo <input> <out> old or poor video cleaned (prod_vfx.py; DEINTERLACE, DENOISE,
                                  DEFLICKER, DEBAND, COLOR, SHARPEN)
  prod-ai credits <input> <out>   rolling end credits from credits.txt (prod_credits.py; ASPECT,
                                  SECONDS, BG, THEME, HOLD)
  prod-ai mix     <input> <out>   sound files mixed into one track from mix.txt (prod_audiofx.py;
                                  DUCK, LUFS)
  prod-ai master  <input> <out>   a track mastered for publishing (prod_audiofx.py; STYLE, LUFS, WIDTH)
  prod-ai eq      <input> <out>   tone shaped (prod_audiofx.py; EQ, BANDS, HIGHPASS, LOWPASS)
  prod-ai compressor <input> <out> dynamics evened, level kept (prod_audiofx.py; PRESET, THRESHOLD,
                                  RATIO, ATTACK, RELEASE, KNEE)
  prod-ai deesser <input> <out>   sharp s sounds softened (prod_audiofx.py; AMOUNT, FREQ)
  prod-ai audioalign <input> <out> recordings lined up; a video gets the recorder's sound
                                  (prod_audiofx.py; REF, SOUND, MAX, DRIFT)
  prod-ai foley   <input> <out>   sounds laid on a video at set times (prod_audiofx.py; AUTO, WHOOSH)
  prod-ai soundscape <input> <out> an ambience bed that loops (prod_soundscape.py; SCENE, SECONDS,
                                  LUFS, SEED, LOOP)
  prod-ai midi    <input> <out>   melodies to and from MIDI (prod_midi.py; BPM, QUANT, PROGRAM)
  prod-ai brandguide <input> <out> a brand guideline PDF (prod_design.py; BRAND_NAME, TAGLINE, ACCENT)
  prod-ai moodboard <input> <out> pictures as a moodboard with their palette (prod_design.py;
                                  TITLE, WORDS, SIZE, COLORS)
  prod-ai catalog <input> <out>   a product catalog from catalog.txt (prod_design.py; COLS, ACCENT)
  prod-ai brochure <input> <out>  a tri-fold brochure from brochure.md (prod_design.py; ACCENT)
  prod-ai stationery <input> <out> letterhead, envelope, email signature (prod_design.py)
  prod-ai packaging <input> <out> a box dieline with artwork and a 3D preview (prod_assets.py; SIZE)
  prod-ai iconset <input> <out>   app and website icons from a logo (prod_assets.py; BG, PAD)
  prod-ai pattern <input> <out>   a seamless pattern from motifs (prod_assets.py; LAYOUT, TILE, SCALE,
                                  BG, SEED, PHOTO)
  prod-ai signage <input> <out>   shop signs at real sizes, print-ready (prod_assets.py; SIGN and
                                  prod ai layout's TITLE, SUB, PRICE, CTA, STYLE)
  prod-ai grid    <input> <out>   layout grids and a type scale (prod_assets.py; GRID, BASE, SCALE)
  prod-ai contactsheet <input> <out> numbered pages of pictures to choose from (prod_assets.py;
                                  COLS, ROWS, TITLE)
  prod-ai restorephoto <input> <out> old photos restored (prod_assets.py; STRENGTH, COLOR, FACE)
  prod-ai keyframe <input> <out>  layers animated by keyframes.txt; also Lottie (prod_keyframe.py)
  prod-ai logomotion <input> <out> a logo animation (prod_keyframe.py; STYLE, TAGLINE, ASPECT, BG, HOLD,
                                  OUTRO)
  prod-ai lottie  <input> <out>   Lottie JSON for web and apps (prod_keyframe.py; STYLE)
  prod-ai kinetictext <input> <out> kinetic typography from text.txt (prod_keyframe.py; STYLE, WPS,
                                  ASPECT, BG, COLOR, ACCENT)
  prod-ai explainer <input> <out> an explainer from scenes in explainer.txt (prod_keyframe.py; ASPECT,
                                  BG, ACCENT, MUSIC)
  prod-ai character2d <input> <out> a 2D character moved from its parts (prod_puppet.py; MOVE,
                                  SECONDS, BG)
  prod-ai anime   <input> <out>   an anime shot from cels, effects, looks and a camera (anime.yaml), only
                                  what changed made again (prod_anime.py; LAYERS, FORCE)
  prod-ai brief   <input> <out>   a creative brief and a prod plan from brief.txt (prod_preprod.py)
  prod-ai storyboard <input> <out> storyboard pages from script.txt or shots.csv (prod_preprod.py;
                                  ASPECT, PER_PAGE, KIND)
  prod-ai shotlist <input> <out>  a shooting order and call sheet (prod_preprod.py; START, TAKES)
  prod-ai optimize <input> <out>  files made small for web, email, LINE (prod_check.py; FOR, MAXKB,
                                  MAXSIDE, MAXMB)
  prod-ai variants <input> <out>  versions of a design to test (prod_check.py; TITLES, STYLES, SIZE)
  prod-ai abtest  <input> <out>   which version won, tested properly (prod_check.py)
  prod-ai brandcheck <input> <out> work checked against the brand kit (prod_check.py; PALETTE)
  prod-ai a11y    <input> <out>   accessibility checks (prod_check.py; ALT)
  prod-ai roi     <input> <out>   profit, return and baht per hour of a project (prod_check.py; DAYS,
                                  PROJECT)
  prod-ai optimize3d <input> <out> a model made light: fewer triangles, smaller textures (prod_3d.py;
                                  TRIS, RATIO, TEXMAX, DRACO)
  prod-ai lod     <input> <out>   levels of detail for game engines (prod_3d.py; LEVELS, FBX)
  prod-ai retopo  <input> <out>   clean quads over a scan or AI model, colours baked (prod_3d.py; FACES,
                                  TEXTURE, BAKE)
  prod-ai sculpt  <input> <out>   fine detail on a model: skin, bark, stone, strokes, from sculpt.yaml
                                  (prod_sculpt.py)
  prod-ai facerig <input> <out>   a model's face that blinks, smiles and speaks, as shape keys (prod_facerig.py;
                                  FACE, SUB_LANG, FPS, SIZE, SAMPLES, CLIP)
  prod-ai uv      <input> <out>   new UVs with the layout and a checker render (prod_3d.py; METHOD, ANGLE)
  prod-ai material <input> <out>  a material preset on a model (prod_3d.py; PRESET, COLOR)
  prod-ai light3d <input> <out>   a model rendered under lighting set-ups (prod_3d.py; LIGHT, ASPECT,
                                  SAMPLES, BG)
  prod-ai product3d <input> <out> product shots and a turntable on a seamless backdrop (prod_3d.py;
                                  BG, LIGHT, ASPECT, SAMPLES, TURN)
  prod-ai physics <input> <out>   copies of a model dropped and bouncing, as a video (prod_3d.py; COUNT,
                                  SECONDS, BOUNCE, SEED, ASPECT, FLOOR, SAMPLES)
  prod-ai export3d <input> <out>  a model converted to other 3D formats (prod_3d.py; TO)
  prod-ai scene   <input> <out>   a 3D scene from parts (scene.yaml), only what changed made again
                                  (prod_scene.py; PASSES, USD, UNREAL, SAMPLES, FORCE)
  prod-ai stickman <input> <out>  a story played by a 3D stickman, from stickman.yaml (prod_stickman.py;
                                  OK, COLORS, PREVIEW, SEEN, UNSEEN, WATCH, RECORD, DRAW, HOLD, ANIMATIC, STEP, SHEET, FILM, INTO, MASTER, HDR, CINEMA,
                                  SAMPLES, QUALITY, LUFS, FORCE)
  prod-ai drawn   <input> <out>   drawings made by hand become a clip or a layer of a stickman shot
                                  (prod_drawn.py; NAME, HOLD, FPS, FILL, SIZE)
  prod-ai channelkit <input> <out>  pictures, texts and steps to open a channel, from channel.yaml (prod_channel.py)
  prod-ai photostory <input> <out>  a documentary or mystery story from pictures that move, from
                                  photostory.yaml (prod_photostory.py; PREVIEW, LUFS, FORCE)
  prod-ai mocap   <input> <out>   how people in a video move, as BVH skeletons (prod_mocap.py;
                                  PEOPLE, CAMERA, HANDS, FACE, PARTS, GAIN, SMOOTH, START, LENGTH, FLOOR)
  prod-ai texture <input> <out>   a seamless PBR material from a photo of a surface (prod_3d.py; SIZE,
                                  NORMAL)
  prod-ai ebook   <input> <out>   an EPUB, a print PDF and a store cover from book.md (prod_publish.py;
                                  SIZE, FONT, PT, TITLE, AUTHOR)
  prod-ai magazine <input> <out>  a magazine (A4) from magazine.md (prod_publish.py; COLUMNS, PT, FONT)
  prod-ai worksheet <input> <out> a worksheet and its answer key from worksheet.txt (prod_publish.py)
  prod-ai chart   <input> <out>   charts (PNG, SVG) and a dashboard page from .csv files (prod_chart.py;
                                  ASPECT, THEME, TITLE)
  prod-ai tokens  <input> <out>   design tokens and a style guide from the brand kit (prod_web.py;
                                  tokens.txt: primary, secondary, font, heading, radius, base)
  prod-ai wireframe <input> <out> wireframes and a clickable prototype from wireframe.txt (prod_web.py)
  prod-ai prototype <input> <out> a clickable prototype from screen pictures and flow.txt (prod_web.py)
  prod-ai htmlad  <input> <out>   HTML5 banner ads in the standard sizes (prod_web.py; TITLE, PRICE,
                                  CTA, URL, SIZES)
  prod-ai story   <input> <out>   an interactive story page from story.txt (prod_web.py)
  prod-ai arview  <input> <out>   an AR web page per 3D model (prod_web.py; TITLE, TEXT, LINK, POSTER)
  prod-ai web3d   <input> <out>   an interactive 3D page per model and its clip (prod_web3d.py; web3d.txt,
                                  TITLE, TEXT, LINK, BG, VIDEO, DURATION, ASPECT)
  prod-ai config3d <input> <out>  a 3D page where the visitor picks colours and parts (prod_config3d.py;
                                  config3d.txt, TITLE, TEXT, LINK, BG)
  prod-ai webmotion <input> <out> a landing page that moves with the scroll (prod_webmotion.py;
                                  webmotion.txt, LINK, BG)
  prod-ai playable <input> <out>  a game of product pictures in one HTML file (prod_playable.py; KIND,
                                  TITLE, CTA, URL, TIME, GOAL, ACCENT, BG, ASPECT, VIDEO)
  prod-ai dataclip <input> <out>  each .csv as a moving chart (prod_dataclip.py; ASPECT, DURATION,
                                  THEME, ACCENT)
  prod-ai charsheet <input> <out> a character reference sheet (prod_art.py; character.txt: name, height, notes)
  prod-ai comicpage <input> <out> printed comic pages with Thai bubbles (prod_art.py; SIZE, GUTTER,
                                  FONT, LETTERS, RTL)
  prod-ai floorplan <input> <out> a coloured floor plan with legend, north arrow, scale (prod_art.py;
                                  rooms.txt, GAP, DPI)
  prod-ai feed    <input> <out>   many versions of a design from feed.csv (prod_feed.py; ADS=1, and
                                  the layout settings as defaults)
  prod-ai menu    <input> <out>   a restaurant or cafe menu from menu.txt: A4 with the print-shop
                                  files, and 4:5 and 9:16 pages to post (prod_menu.py; THEME,
                                  ACCENT, COLUMNS, PAPER)
  prod-ai infographic <in> <out> an infographic from each pushed .txt outline (stats, steps,
                                  a bar chart, ticks) in the brand look (prod_infographic.py;
                                  ASPECT, THEME, ACCENT)
  prod-ai namecard <input> <out>  business cards from namecard.txt in the brand look (90x55 mm,
                                  front and back), then the print-shop files by prod print
                                  (prod_namecard.py; STYLE, ACCENT, SIZE, PAPER)
  prod-ai sticker <input> <out>   a sticker pack from character pictures (cut out, a white
                                  edge, words from stickers.txt): LINE Creators Market files
                                  and zip, Telegram and WhatsApp sets (prod_sticker.py;
                                  OUTLINE, TEXT, FONT, INK, CUT)
  prod-ai webtoon <input> <out>   an episode as one vertical strip with Thai speech bubbles
                                  from the pushed panels and a script .txt, cut into
                                  Webtoon pieces (prod_webtoon.py; WIDTH, FONT, SIZE, GUTTER)
  prod-ai slides  <input> <out>   a deck from each pushed .md outline: .pptx (editable),
                                  .pdf and a picture a slide, in the brand look
                                  (prod_slides.py; ASPECT, THEME, ACCENT, NUMBERS)
  prod-ai mograph <input> <out>   motion graphics from mograph.txt (title, words, number,
                                  price, lower third, button, logo), on flat colours or over
                                  each pushed picture or video (prod_mograph.py; ASPECT, BG,
                                  ACCENT, INK, DIM, FPS, ALPHA, TITLE, PRICE, CTA)
  prod-ai uipop   <input> <out>   phone-screen pop-ups over video (notification, AirDrop
                                  style pop-up, copy menu, folder) at the times in
                                  <name>_ui.txt or ui.txt (prod_uipop.py; THEME, ACCENT,
                                  SCALE, TEXT, TITLE)
  prod-ai lora    <input> <out>   teach the picture model a product, person or look
                                  from the pictures (fal.ai cloud, prod_lora.py;
                                  NAME, STYLE, WORD, STEPS); LOCAL=1 trains SDXL on
                                  the GPU, free (prod_loratrain.py); prod gen LORA=<name>
  prod-ai dub     <input> <out>   the speech in another language, in the
                                  speaker's voice (prod_dub.py; TO=en, FROM,
                                  VOICE, MIX=replace|over, MAXSPEED=1.25)
  prod-ai grade   <input> <out>   a colour look (LUT) over the clips and
                                  pictures, or colours matched to one of them
                                  (prod_grade.py; LUT, MATCH, STRENGTH)
  prod-ai lutlist                 the built-in looks and ~/art/luts
  prod-ai compose <input> <out>   new music from a description, instrumental
                                  or sung from a lyrics file (ACE-Step 1.5;
                                  prod_compose.py; PROMPT, SECONDS=60, COUNT=2,
                                  LYRICS, VOCALS, BPM, KEY, SEED, ADD=1)
  prod-ai print   <input> <out>   print-ready CMYK PDF and TIFF with bleed and
                                  crop marks, and a proof (prod_print.py; SIZE=A4,
                                  BLEED=3, DPI=300, FIT, PAPER=coated, MARKS=1)
  prod-ai sketch  <input> <out>   a finished picture that keeps the lines of each
                                  drawing (SDXL + T2I-Adapter; prod_sketch.py;
                                  PROMPT, COUNT=2, FOLLOW=loose|strict, STRENGTH=0.6)
  prod-ai manga <input> <out>     comic or manga pages translated into Thai, set in the bubbles
  prod-ai lineart <input> <out>   clean black line art from a photo of a paper
                                  sketch or from a picture (prod_sketch.py;
                                  LINES=fine|bold, KIND=auto|scan|photo)
  prod-ai animate <folder> <out>  2D animation from numbered drawings: MP4, GIF,
                                  sprite sheet (prod_animate.py; FPS=12, TWEEN=1-4
                                  in-betweens by RIFE, LOOP=1|0|pingpong, BG, WIDTH)
  prod-ai motion  <folder> <out>  still pictures made to move: 3D parallax camera
                                  moves (depth map), or AI=1 with PROMPT for motion
                                  in the scene (Wan VACE 1.3B; prod_motion.py)
  prod-ai vector  <folder> <out>  logos, drawings and line art as SVG, PDF and EPS
                                  (VTracer; prod_vector.py; MODE=auto|color|bw,
                                  COLORS=auto|2-24, BG=auto|drop|all|keep, DETAIL)
  prod-ai mockup  <folder> <out>  designs shown on a shirt, tote, mug, framed
                                  poster, canvas or phone screen, or on your own
                                  photos with a <name>_area.png (prod_mockup.py;
                                  ON=, FIT=cover|contain, SIZE, WHITE=auto|drop|keep)
  prod-ai layout  <folder> <out>  posters, posts, banners and carousels from
                                  pictures and Thai text (prod_layout.py; TITLE,
                                  SUB, PRICE, CTA, INFO, SIZE=post, STYLE=overlay)
  prod-ai model3d <input> <out>   a 3D model from one picture of an object
                                  (TripoSR; prod_model3d.py; TEXTURE=2048,
                                  SMOOTH, FACES, TILT, RELIEF, DELIGHT, ROUGH,
                                  METAL, COAT, DETAIL=256, FILL=0.85, TURN=120)
  prod-ai rig     <input> <out>   bones in a 3D model and a looping motion
                                  (UniRig; prod_rig.py; MOVE=idle|wiggle|hop,
                                  SECONDS=4, STRENGTH=1, SEED, SIZE=720)
  prod-ai video   <input> <out>   short video clips from a text prompt
                                  (Wan2.1 1.3B; prod_video.py; PROMPT, SECONDS=2,
                                  ASPECT=16:9, COUNT=1, STEPS, CFG, SEED, NEG)
  prod-ai jumpcut <input> <out>   talking video with the pauses and filler
                                  words cut out: <name>_cut.mp4 and a list of
                                  the cuts (prod_jumpcut.py; GAP, PAD, FILLERS, WORDS)
  prod-ai broll   <input> <out>   footage from the library over a talking video
                                  where the words fit (prod_broll.py; MINSCORE,
                                  MAXLEN, GAP, START, SHARE)
  prod-ai face    <input> <out>   sharper, cleaner faces in each picture, GFPGAN
                                  (prod_face.py; STRENGTH, SCALE, MINFACE)
  prod-ai stems   <input> <out>   each song or video split into the voice and the
                                  music, Demucs (prod_stems.py; STEMS=2|4|6, QUALITY)
  prod-ai text    <input> <out>   what is said in each video, one phrase per line
                                  with its number and time, to edit (prod_textcut.py)
  prod-ai textcut <input> <out>   the videos cut to match their edited text
                                  (TEXTFILES=a_text.txt, PAD; prod textcut sets it)
  prod-ai textcheck <file>        check an edited text file (no job needed)
  prod-ai assemble <input> <out>  the project's clips joined into one video with
                                  the brand intro/outro, a lower third and soft
                                  transitions (prod_assemble.py; order.txt, ASPECT,
                                  XFADE, TITLE, NAME)
  prod-ai multicam <input> <out>  a talk filmed with several cameras cut into one
                                  video that shows whoever is talking: cameras lined
                                  up by their sound, talking found from each mic or
                                  the faces (Light-ASD, MIT) (prod_multicam.py; MIN,
                                  WIDEAFTER, WIDE, SOUND, cuts.txt)
  prod-ai eyes <input> <out>      eyes turned to the camera in talking video: the
                                  iris slid back toward the middle of the eye
                                  (prod_eyes.py; STRENGTH, MAX, AIM, HEAD)
  prod-ai posttext <input> <out>  the post text for each video or picture, per
                                  platform, from what is said and shown
                                  (prod_posttext.py; TEXT_LANG, BRIEF, TONE, HOOKS)
  prod-ai blur <input> <out>      faces and license plates hidden in videos and
                                  pictures (prod_blur.py; WHAT, STYLE, PAD, HOLD,
                                  KEEP, FACE_SCORE, PLATE_SCORE)
  prod-ai beatcut <input> <out>   the clips cut to the beat of a song
                                  (prod_beatcut.py; TRACK, EVERY, START, LENGTH,
                                  BPM, ASPECT, RES, FPS, FIT, FADE; cuts.txt)
  prod-ai screen <input> <out>    a screen recording polished: zooms, pointer, frame
                                  (prod_screen.py; ZOOM, CURSOR, SIZE, FRAME, BG, PAD,
                                  ASPECT, RES, HOLD, EASE; <name>_zooms.txt)
  prod-ai autoedit <input> <out>  a talking video ready to post in one job: studio,
                                  jumpcut, reframe, captions, posttext, music, qc
                                  (prod_autoedit.py; STEPS, SKIP, <STEP>_<KEY>, and
                                  every setting of those tools)
  prod-ai article <input> <out>   a blog article (Markdown and HTML, pictures from the
                                  video, SEO details) and a newsletter from what is said
                                  (prod_article.py; TEXT_LANG, BRIEF, TONE, LENGTH, KIND,
                                  WITH_PICTURES, SUB_LANG, MODEL)
  prod-ai musiclib [...]          the music library (prod-music)
  prod-ai footagelib [...]        the footage library (prod-footage): add, find
                                  by words (Thai or English), use in a project
  prod-ai subcheck <file.srt|.vtt>  check an edited subtitle file (no job needed)

<input> is a file or a folder (every matching file in it, not subfolders).
Settings come from the environment (prod run / prod ai pass KEY=VALUE):
  ONLY=<glob>        only files whose name matches, e.g. ONLY='*.mp4'
  subs:    SUB_LANG=th (or en, ja, auto), MODEL=large-v3 (or large-v3-turbo,
           medium), BURN=1 also writes <name>_subs.mp4 with the text burned in,
           MAXCHARS=38 characters per subtitle line
  burn:    MAXCHARS=38 (longer edited lines make the text smaller to fit),
           SUBFILES=a.srt/b.srt only these subtitle files (prod burn sets it)
  upscale: SCALE=4 (or 2), TILE=384 tile size (smaller uses less GPU memory),
           MAXSIDE=7200 caps the longer side (0: no cap)
  rmbg:    RMBG_MODEL=birefnet-general (or isnet-general-use, u2net); videos
           too (prod_vmatte.py, isnet-general-use by default):
           BG=#00B140|blur|<file>, SMOOTH=0.4, CLOUD=1; a picture with
           BG=#FFFFFF also gets <name>_bg.jpg: the product centred on that
           colour in a 1:1 square (a shop's main picture), FILL=0.85 of it
  denoise: NR=12 noise reduction in dB (6 gentle - 30 strong), LUFS=-14 (off:
           no loudness change); loudness: LUFS=-14 (-16 podcasts, -23 broadcast)
  smooth:  FPS=60 target frame rate (up to 240; 59.94 works), SLOW=2 (or 4, 8)
           slow motion instead (no sound), SCENE=0.12 how different two frames
           must be to count as a cut (no in-between frame there; 0 = never)
  vupscale: SCALE=2 (or 4), MODEL=general (or anime: drawn or cartoon video)
Models are kept in ~/.cache/prod/models (downloaded on first use).
"""

import fnmatch
import hashlib
import os
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile
import time
from fractions import Fraction
import itertools

MODELS = pathlib.Path.home() / ".cache/prod/models"
VIDEO = {".mp4", ".mov", ".mkv", ".webm", ".m4v"}
AUDIO = {".mp3", ".wav", ".m4a", ".flac", ".aac", ".ogg"}
IMAGE = {".png", ".jpg", ".jpeg", ".webp", ".tif", ".tiff", ".bmp"}
ESRGAN_URL = "https://github.com/xinntao/Real-ESRGAN/releases/download/v0.1.0/RealESRGAN_x4plus.pth"
ESRGAN_SHA256 = "4fa0d38905f75ac06eb49a7951b426670021be3018265fd191d2125df9d682f1"
ESRGAN_REL = "https://github.com/xinntao/Real-ESRGAN/releases/download/v0.2.5.0/"
VIDEO_MODELS = {  # small Real-ESRGAN models made for video (BSD-3-Clause)
    "general": (
        "realesr-general-x4v3.pth",
        "8dc7edb9ac80ccdc30c3a5dca6616509367f05fbc184ad95b731f05bece96292",
    ),
    "anime": (
        "realesr-animevideov3.pth",
        "b8a8376811077954d82ca3fcf476f1ac3da3e8a68a4f4d71363008000a18b75d",
    ),
}
RIFE_URL = "https://github.com/HolyWu/vs-rife/releases/download/model/flownet_v4.26.pkl"
RIFE_SHA256 = "45c7f74156704769dc9f85cfcaf8552e1e926f9399dcfa3a553dee88fac6f53f"
MAX_W, MAX_H = 3840, 2160  # largest video the tools write: 4K UHD, either way up


def inputs(src, kinds):
    src = pathlib.Path(src)
    files = [src] if src.is_file() else sorted(p for p in src.iterdir() if p.is_file())
    only = os.environ.get("ONLY")
    files = [
        p
        for p in files
        if p.suffix.lower() in kinds and not p.name.startswith((".", "_"))
    ]
    if only:
        files = [p for p in files if fnmatch.fnmatch(p.name, only)]
    if not files:
        sys.exit(f"no matching files in {src}" + (f" (ONLY={only})" if only else ""))
    return files


def env_int(name, default, allowed=None):
    raw = os.environ.get(name, str(default))
    try:
        value = int(raw)
    except ValueError:
        sys.exit(f"{name} must be a number: {raw}")
    if allowed and value not in allowed:
        sys.exit(f"{name} must be one of {sorted(allowed)}: {value}")
    return value


# ---------------------------------------------------------------- subtitles


def stamp(t, sep):
    ms = round(t * 1000)
    h, ms = divmod(ms, 3_600_000)
    m, ms = divmod(ms, 60_000)
    s, ms = divmod(ms, 1000)
    return f"{h:02}:{m:02}:{s:02}{sep}{ms:03}"


def phrases(words):
    """Group Whisper tokens into phrases that end at a space. Thai has no spaces
    between words, so Whisper's "words" there are pieces of words: lines must
    break only where the text has a space (or at a pause)."""
    group = []
    for w in words:
        if group and (w.word.startswith(" ") or w.start - group[-1].end >= 0.6):
            yield group
            group = []
        group.append(w)
    if group:
        yield group


def thai_words(pieces):
    """Re-cut Whisper's pieces of words into whole words (PyThaiNLP), timing each
    word by where its characters fall among the pieces. Without PyThaiNLP the
    pieces are returned as they are. Words spelt from English (แซมเพิล,
    ซับสไครบ์) are not in the dictionary and come out in bits; the bits are
    joined again so a line never breaks inside them."""
    try:
        from pythainlp.tokenize import word_tokenize
    except ImportError:
        return pieces
    from types import SimpleNamespace

    marks, pos = [], 0  # (character offset, time) at both edges of every piece
    for p in pieces:
        marks.append((pos, p.start))
        pos += len(p.word)
        marks.append((pos, p.end))

    def at(off):
        for (o1, t1), (o2, t2) in itertools.pairwise(marks):
            if o1 <= off <= o2:
                return t1 if o2 == o1 else t1 + (t2 - t1) * (off - o1) / (o2 - o1)
        return marks[-1][1]

    out, pos = [], 0
    text = "".join(p.word for p in pieces)
    for w in join_bits(word_tokenize(text, engine="newmm", keep_whitespace=True)):
        out.append(SimpleNamespace(word=w, start=at(pos), end=at(pos + len(w))))
        pos += len(w)
    return out


def join_bits(words):
    """Join Thai bits that are not dictionary words to the word before them
    (or after, at the start); a bit of one letter (ส in ซับ|ส|ไค|รบ์) also takes
    the word after it."""
    from pythainlp.corpus import thai_words as dictionary

    known = dictionary()

    def thai(w):
        return bool(w) and not w.isspace() and all("\u0e00" <= c <= "\u0e7f" for c in w)

    out, glue = [], False
    for w in words:
        bit = thai(w) and w not in known
        if out and thai(out[-1]) and thai(w) and (bit or glue):
            out[-1] += w
        else:
            out.append(w)
        glue = bit and len(w.rstrip("\u0e48\u0e49\u0e4a\u0e4b\u0e4c")) <= 1
    if len(out) > 1 and thai(out[0]) and thai(out[1]) and out[0] not in known:
        out[:2] = [out[0] + out[1]]
    return out


def cues(segments, maxchars):
    """Short subtitle cues: up to maxchars per line, a new line after a pause of
    0.6 s or more or sentence punctuation, never in the middle of a phrase
    unless the phrase alone is longer than a line: then between its words."""
    out, cur = [], []

    def text(ws):
        return "".join(w.word for w in ws).strip()

    def flush():
        if cur and text(cur):
            out.append((cur[0].start, cur[-1].end, text(cur)))
        cur.clear()

    for seg in segments:
        for ph in phrases(seg.words or []):
            if cur and (
                len(text(cur + ph)) > maxchars or ph[0].start - cur[-1].end >= 0.6
            ):
                flush()
            if (
                len(text(ph)) > maxchars
            ):  # no space for a long stretch: cut by length, between words
                for w in thai_words(ph):
                    if cur and len(text(cur + [w])) > maxchars:
                        flush()
                    cur.append(w)
            else:
                cur.extend(ph)
            if text(cur)[-1:] in ".?!。？！":
                flush()
        flush()
    return out


def write_subs(cue_list, base):
    srt = [
        f"{i}\n{stamp(a, ',')} --> {stamp(b, ',')}\n{t}\n"
        for i, (a, b, t) in enumerate(cue_list, 1)
    ]
    base.with_suffix(".srt").write_text("\n".join(srt), encoding="utf-8")
    vtt = ["WEBVTT\n"] + [
        f"{stamp(a, '.')} --> {stamp(b, '.')}\n{t}\n" for a, b, t in cue_list
    ]
    base.with_suffix(".vtt").write_text("\n".join(vtt), encoding="utf-8")


def nvenc_ok():
    probe = [
        "ffmpeg",
        "-hide_banner",
        "-loglevel",
        "error",
        "-f",
        "lavfi",
        "-i",
        "color=black:s=256x256",
    ]
    probe += ["-t", "0.2", "-c:v", "h264_nvenc", "-f", "null", "-"]
    return subprocess.run(probe, check=False, capture_output=True).returncode == 0


def burn(video, srt, dest, maxchars):
    # libass scales SRT text by video height (288 units); Thai has no spaces to wrap at,
    # so size the font for a full line of maxchars to fit 85% of the width
    # (Noto Sans Thai Bold averages about 0.33 em per character, marks included).
    probe = [
        "ffprobe",
        "-v",
        "error",
        "-select_streams",
        "v:0",
        "-show_entries",
        "stream=width,height",
    ]
    w, h = map(
        int,
        subprocess.run(
            probe + ["-of", "csv=p=0", str(video)],
            check=True,
            capture_output=True,
            text=True,
        ).stdout.split(",")[:2],
    )
    size = min(17.0, 0.85 * w / (maxchars * 0.33) / (h / 288))
    style = f"FontName=Noto Sans Thai,Bold=1,FontSize={size:.1f},Outline=1.6,Shadow=0,MarginV=24"
    venc = [
        "-c:v",
        "h264_nvenc",
        "-preset",
        "p5",
        "-rc",
        "vbr",
        "-cq",
        "19",
        "-b:v",
        "0",
    ]
    if not nvenc_ok():
        venc = ["-c:v", "libx264", "-preset", "slow", "-crf", "18"]
    with tempfile.TemporaryDirectory() as tmp:
        plain = pathlib.Path(
            tmp, "s.srt"
        )  # libass filter paths: keep them free of special characters
        shutil.copy(srt, plain)
        cmd = ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-i", str(video)]
        cmd += [
            "-vf",
            f"subtitles={plain}:charenc=UTF-8:force_style='{style}',format=yuv420p",
        ]
        cmd += venc + ["-c:a", "copy", "-movflags", "+faststart", str(dest)]
        subprocess.run(cmd, check=True)


TIME_RE = re.compile(r"^(?:(\d+):)?(\d{1,2}):(\d{2})[,.](\d{1,3})$")
SUBS = {".srt", ".vtt"}


def parse_time(s):
    m = TIME_RE.match(s.strip())
    if not m:
        raise ValueError(s.strip())
    h, mi, se, ms = m.groups()
    if int(mi) > 59 or int(se) > 59:
        raise ValueError(s.strip())
    return int(h or 0) * 3600 + int(mi) * 60 + int(se) + int(ms.ljust(3, "0")) / 1000


def read_subs(path):
    """(cues, errors, warnings) of an edited .srt or .vtt. A cue is (start, end, text);
    problems name their line. Reads UTF-8 (with or without BOM), else Thai TIS-620."""
    raw = pathlib.Path(path).read_bytes()
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = raw.decode("cp874")
    lines = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    cues, errors, warnings = [], [], []
    i, prev = 0, None
    while i < len(lines):
        line = lines[i].strip()
        if "-->" not in line and re.match(r"^\d[\d:,.]*\s*[-=]+>?\s*\d", line):
            errors.append(f"line {i + 1}: write the arrow as --> : {line[:40]}")
            i += 1
            while i < len(lines) and lines[i].strip():
                i += 1
            continue
        if "-->" not in line:
            if (
                line
                and not line.isdigit()
                and not line.startswith(("WEBVTT", "NOTE", "STYLE", "REGION"))
            ):
                warnings.append(
                    f"line {i + 1}: not part of a subtitle, ignored: {line[:40]}"
                )
            i += 1
            continue
        n = i + 1
        left, _, right = line.partition("-->")
        right = right.split()[0] if right.split() else ""
        i += 1
        body = []
        while i < len(lines) and lines[i].strip():
            body.append(lines[i].strip())
            i += 1
        try:
            a, b = parse_time(left), parse_time(right)
        except ValueError as e:
            errors.append(f"line {n}: time not understood: {e} (use 00:01:02,500)")
            continue
        if b <= a:
            errors.append(
                f"line {n}: ends before it starts ({left.strip()} --> {right})"
            )
            continue
        if not body:
            errors.append(f"line {n}: no text under the time")
            continue
        if prev is not None and a < prev[0]:
            errors.append(
                f"line {n}: starts before the subtitle above it (out of order)"
            )
            continue
        if prev is not None and a < prev[1]:
            warnings.append(
                f"line {n}: overlaps the subtitle above it (both will show)"
            )
        cue = (a, b, "\n".join(body))
        cues.append(cue)
        prev = cue
    if not cues and not errors:
        errors.append("no subtitles found")
    return cues, errors, warnings


def duration(path):
    out = subprocess.run(
        [
            "ffprobe",
            "-v",
            "error",
            "-show_entries",
            "format=duration",
            "-of",
            "csv=p=0",
            str(path),
        ],
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip()
    try:
        return float(out)
    except ValueError:
        return None


def report_subs(path, cues, errors, warnings):
    name = pathlib.Path(path).name
    if errors:
        print(f"{name}: {len(errors)} problem(s) to fix")
    else:
        end = cues[-1][1]
        print(
            f"{name}: {len(cues)} subtitles, up to {int(end) // 60}:{int(end) % 60:02d}, ok"
        )
    for e in errors:
        print(f"  ERROR {e}")
    for w in warnings:
        print(f"  note  {w}")


def subcheck(path, _out=None):
    cues, errors, warnings = read_subs(path)
    report_subs(path, cues, errors, warnings)
    if errors:
        sys.exit(1)


def burn_edited(src, out):
    src = pathlib.Path(src)
    if not src.is_dir():
        sys.exit("burn needs the project folder (the video and its edited .srt/.vtt)")
    videos = inputs(src, VIDEO)
    subs_files = inputs(src, SUBS)
    if wanted := [n for n in os.environ.get("SUBFILES", "").split("/") if n]:
        subs_files = [f for f in subs_files if f.name in wanted]
        missing = set(wanted) - {f.name for f in subs_files}
        if missing:
            sys.exit("not in the project folder: " + ", ".join(sorted(missing)))
    by_stem = {v.stem: v for v in videos}
    pairs = []
    for sf in subs_files:
        video = by_stem.get(sf.stem)
        if video is None and len(videos) == 1:
            video = videos[0]
        if video is None:
            sys.exit(
                f"{sf.name}: no video named {sf.stem}.mp4 (or similar) in {src}; "
                "name the subtitle file after its video"
            )
        pairs.append((video, sf))
    if len({v for v, _ in pairs}) != len(pairs):
        sys.exit(
            "two subtitle files for the same video; keep one: "
            + ", ".join(s.name for _, s in pairs)
        )
    failed = False
    for video, sf in pairs:
        cues, errors, warnings = read_subs(sf)
        report_subs(sf, cues, errors, warnings)
        if errors:
            failed = True
            continue
        length = duration(video)
        if length and cues[-1][0] >= length:
            print(
                f"  note  the last subtitle starts after the video ends ({length:.0f}s)"
            )
        base = pathlib.Path(out, video.stem)
        write_subs(cues, base)
        longest = max(len(ln) for _, _, t in cues for ln in t.split("\n"))
        maxchars = max(env_int("MAXCHARS", 38), longest)
        t0 = time.time()
        burn(
            video,
            base.with_suffix(".srt"),
            pathlib.Path(out, f"{video.stem}_subs.mp4"),
            maxchars,
        )
        print(
            f"  burned into {video.stem}_subs.mp4 in {time.time() - t0:.0f}s (from {sf.name})"
        )
    if failed:
        sys.exit("fix the subtitle file(s) above, then run prod burn again")


def whisper_model(name="large-v3"):
    """faster-whisper on the GPU in float16: int8 makes Thai worse (on a Thai
    voice-over "ประติมากรรม" came out "ปฏิมกรรม", "มีชิ้น" "มิชชิ้น") for no gain in
    speed. int8 only when float16 does not fit in the GPU's memory."""
    from faster_whisper import WhisperModel

    try:
        return WhisperModel(
            name,
            device="cuda",
            compute_type="float16",
            download_root=str(MODELS / "whisper"),
        )
    except RuntimeError as e:
        if "memory" not in str(e).lower():
            raise
        print(
            f"  (no GPU room for whisper {name} in float16: int8 instead)", flush=True
        )
        return WhisperModel(
            name,
            device="cuda",
            compute_type="int8_float16",
            download_root=str(MODELS / "whisper"),
        )


def load_audio(path):
    """16 kHz mono float32 samples, decoded by ffmpeg (handles any format it reads)."""
    import numpy as np

    cmd = [
        "ffmpeg",
        "-hide_banner",
        "-loglevel",
        "error",
        "-i",
        str(path),
        "-vn",
        "-ac",
        "1",
        "-ar",
        "16000",
    ]
    raw = subprocess.run(
        cmd + ["-f", "f32le", "-"], check=True, capture_output=True
    ).stdout
    return np.frombuffer(raw, dtype=np.float32)


def subs(src, out):
    files = inputs(src, VIDEO | AUDIO)
    lang = os.environ.get("SUB_LANG", "th")
    name = os.environ.get("MODEL", "large-v3")
    maxchars = env_int("MAXCHARS", 38)
    t0 = time.time()
    model = whisper_model(name)
    print(
        f"MODEL whisper {name} on cuda, loaded in {time.time() - t0:.0f}s", flush=True
    )
    for f in files:
        t0 = time.time()
        segments, info = model.transcribe(
            load_audio(f),
            language=None if lang == "auto" else lang,
            beam_size=5,
            word_timestamps=True,
            vad_filter=True,
            condition_on_previous_text=False,
            temperature=0.0,  # one try: retries at higher temperatures doubled the time on Thai, same words
        )
        cue_list = cues(segments, maxchars)
        base = pathlib.Path(out, f.stem)
        write_subs(cue_list, base)
        took = time.time() - t0
        print(
            f"{f.name}: {len(cue_list)} lines, language {info.language}, {info.duration:.0f}s audio in {took:.0f}s"
        )
        if os.environ.get("BURN") == "1" and f.suffix.lower() in VIDEO:
            burn(
                f,
                base.with_suffix(".srt"),
                pathlib.Path(out, f"{f.stem}_subs.mp4"),
                maxchars,
            )
            print(f"  burned in: {f.stem}_subs.mp4")


# ---------------------------------------------------------------- upscale


def fetch_model(path, url, sha256):
    """Download a model file once and check it; return its path."""
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".part")
        print(f"downloading {url}", flush=True)
        subprocess.run(
            ["curl", "-fsSL", "--proto", "=https", "-o", str(tmp), url], check=True
        )
        digest = hashlib.sha256(tmp.read_bytes()).hexdigest()
        if digest != sha256:
            tmp.unlink()
            sys.exit(f"{path.name}: unexpected checksum {digest}")
        tmp.rename(path)
    return path


def esrgan_weights():
    path = MODELS / "realesrgan" / "RealESRGAN_x4plus.pth"
    return fetch_model(path, ESRGAN_URL, ESRGAN_SHA256)


def esrgan_model():
    """Real-ESRGAN x4plus on the GPU (fp16 when it can)."""
    from spandrel import ModelLoader

    model = ModelLoader().load_from_file(str(esrgan_weights()))
    half = model.supports_half
    model = model.cuda().eval()
    if half:
        model.model.half()
    return model, half


def esrgan_run(model, half, img, tile=384, pad=16):
    """A PIL RGB picture made `model.scale` times bigger, in tiles (uint8 array)."""
    import numpy as np
    import torch

    s = model.scale
    rgb = np.asarray(img.convert("RGB"), dtype=np.float32) / 255.0
    h, w, _ = rgb.shape
    x = torch.from_numpy(rgb).permute(2, 0, 1).unsqueeze(0).cuda()
    x = x.half() if half else x
    result = torch.zeros(
        (1, 3, h * s, w * s), dtype=x.dtype
    )  # in RAM: a 4x image can outgrow 6 GB
    with torch.inference_mode():
        for y0 in range(0, h, tile):
            for x0 in range(0, w, tile):
                y1, x1 = min(y0 + tile, h), min(x0 + tile, w)
                ya, xa = max(y0 - pad, 0), max(x0 - pad, 0)
                yb, xb = min(y1 + pad, h), min(x1 + pad, w)
                up = model(x[:, :, ya:yb, xa:xb])
                oy, ox = (y0 - ya) * s, (x0 - xa) * s
                result[:, :, y0 * s : y1 * s, x0 * s : x1 * s] = up[
                    :, :, oy : oy + (y1 - y0) * s, ox : ox + (x1 - x0) * s
                ].cpu()
    arr = (
        (result[0].float().clamp(0, 1).permute(1, 2, 0).numpy() * 255)
        .round()
        .astype(np.uint8)
    )
    del x, result
    torch.cuda.empty_cache()
    return arr


def to_srgb(img):
    """An RGB copy in sRGB: a picture's own colour profile (Display P3, CMYK) turned into sRGB,
    which the tools after it take its numbers as."""
    import io

    from PIL import ImageCms

    icc = img.info.get("icc_profile")
    if not icc:
        return img.convert("RGB")
    try:
        src = ImageCms.ImageCmsProfile(io.BytesIO(icc))
        mode = img.mode if img.mode in ("RGB", "CMYK", "L") else "RGB"
        if mode == "RGB" and src.profile.xcolor_space.strip() == "GRAY":
            mode = "L"  # a grey picture with a grey profile
        return ImageCms.profileToProfile(
            img.convert(mode), src, ImageCms.createProfile("sRGB"), outputMode="RGB"
        )
    except (ImageCms.PyCMSError, OSError, ValueError):
        return img.convert("RGB")  # a broken profile: its numbers as they are


def upscale(src, out):
    import torch
    from PIL import Image, ImageOps

    files = inputs(src, IMAGE)
    scale = env_int("SCALE", 4, {2, 4})
    most = env_int("MAXSIDE", 0)  # 0: no limit; else the longer side at most this
    tile = env_int("TILE", 384)
    model, half = esrgan_model()
    s = model.scale
    print(
        f"MODEL Real-ESRGAN x{s} on {torch.cuda.get_device_name(0)}, fp16={half}, tile {tile}",
        flush=True,
    )
    for f in files:
        t0 = time.time()
        img = ImageOps.exif_transpose(Image.open(f))  # a phone photo, the right way up
        if "transparency" in img.info:  # palette or tRNS: its see-through parts kept
            img = img.convert("RGBA")
        elif img.mode in ("I", "I;16", "I;16B", "I;16L"):  # 16-bit grey: its tones kept
            img = img.convert("I").point(lambda v: v * (1 / 256)).convert("L")
        elif img.mode not in (
            "RGB",
            "RGBA",
            "L",
            "LA",
            "CMYK",
        ):  # palette: shrinks smoothly
            img = img.convert("RGBA" if "A" in img.getbands() else "RGB")
        w, h = img.size
        size = (w * scale, h * scale)
        if most and max(size) > most:  # e.g. a 12 MP photo: 4x would be 192 MP
            k = most / max(size)
            size = (max(1, round(size[0] * k)), max(1, round(size[1] * k)))
            if max(w, h) * s > max(size) * 2:  # never hold a far bigger picture in RAM
                k = max(size) / s / max(w, h)
                # made smaller whole, so hidden colours of see-through pixels do not bleed in
                img = img.resize(
                    (max(1, round(w * k)), max(1, round(h * k))), Image.LANCZOS
                )
        alpha = img.getchannel("A") if "A" in img.getbands() else None
        img = to_srgb(
            img
        )  # a Display P3, CMYK or grey-profile picture: its colours kept
        big = Image.fromarray(esrgan_run(model, half, img, tile))
        if alpha is not None:
            big.putalpha(alpha.resize(big.size, Image.LANCZOS))
        if big.size != size:
            big = big.resize(size, Image.LANCZOS)
        dest = pathlib.Path(out, f"{f.stem}_x{scale}.png")
        big.save(dest, optimize=False, compress_level=6)
        print(
            f"{f.name}: {w}x{h} -> {big.width}x{big.height} in {time.time() - t0:.1f}s",
            flush=True,
        )


# ---------------------------------------------------------------- video: smooth motion, upscale

COPY_AUDIO = {"aac", "mp3", "opus", "ac3", "eac3", "alac"}  # fit in .mp4 as they are


def video_info(f):
    import json

    cmd = ["ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json"]
    data = json.loads(
        subprocess.run(
            [*cmd, str(f)], check=True, capture_output=True, text=True
        ).stdout
    )
    v = next((s for s in data["streams"] if s["codec_type"] == "video"), None)
    if v is None:
        return None
    a = next((s for s in data["streams"] if s["codec_type"] == "audio"), None)
    rate = v.get("avg_frame_rate", "0/0")
    if rate.endswith("/0") or rate == "0/1":
        rate = v.get("r_frame_rate", "0/0")
    fps = Fraction(rate) if not rate.endswith("/0") else Fraction(0)
    w, h = int(v["width"]), int(v["height"])
    rot = next(
        (int(d["rotation"]) for d in v.get("side_data_list", []) if "rotation" in d), 0
    )
    if abs(rot) % 180 == 90:  # phone video: ffmpeg turns the picture upright
        w, h = h, w
    dur = float(v.get("duration") or data["format"].get("duration") or 0)
    return {
        "w": w,
        "h": h,
        "fps": fps,
        "duration": dur,
        "frames": round(dur * fps) if fps else 0,
        "audio": a["codec_name"] if a else None,
    }


def fits_4k(w, h):
    return max(w, h) <= MAX_W and min(w, h) <= MAX_H


def fps_text(fps):
    return f"{float(fps):.3f}".rstrip("0").rstrip(".")


def read_frames(f, info):
    """Yield the frames of f as RGB bytes at a constant frame rate."""
    w, h, fps = info["w"], info["h"], info["fps"]
    cmd = [
        "ffmpeg",
        "-hide_banner",
        "-loglevel",
        "error",
        "-i",
        str(f),
        "-map",
        "0:v:0",
    ]
    cmd += ["-vf", f"fps={fps.numerator}/{fps.denominator}", "-pix_fmt", "rgb24"]
    cmd += ["-f", "rawvideo", "-"]
    size = w * h * 3
    with subprocess.Popen(cmd, stdout=subprocess.PIPE) as proc:
        while True:
            buf = bytearray(size)  # writable, so torch can use it without a copy
            if proc.stdout.readinto(buf) < size:
                break
            yield buf
        proc.stdout.close()
        if proc.wait() not in (0, None):
            sys.exit(f"{f.name}: ffmpeg could not read the video")


def open_writer(dest, w, h, fps, src, audio):
    """ffmpeg reading RGB frames on stdin; adds the sound of src when audio is set."""
    cmd = ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-f", "rawvideo"]
    cmd += ["-pix_fmt", "rgb24", "-s", f"{w}x{h}"]
    cmd += ["-framerate", f"{fps.numerator}/{fps.denominator}", "-i", "-"]
    if audio:
        cmd += ["-i", str(src), "-map", "0:v", "-map", "1:a:0"]
        cmd += (
            ["-c:a", "copy"] if audio in COPY_AUDIO else ["-c:a", "aac", "-b:a", "192k"]
        )
    if nvenc_ok():
        cmd += ["-c:v", "h264_nvenc", "-preset", "p5", "-rc", "vbr", "-cq", "19"]
        cmd += ["-b:v", "0"]
    else:
        cmd += ["-c:v", "libx264", "-preset", "slow", "-crf", "18"]
    cmd += ["-vf", "scale=out_color_matrix=bt709:out_range=tv,format=yuv420p"]
    cmd += ["-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709"]
    cmd += ["-movflags", "+faststart", str(dest)]
    return subprocess.Popen(cmd, stdin=subprocess.PIPE)


def close_writer(proc, dest):
    proc.stdin.close()
    if proc.wait() != 0:
        dest.unlink(missing_ok=True)
        sys.exit(f"{dest.name}: ffmpeg could not write the video")


class Progress:
    """A line in the job log every 15 s while a long video runs."""

    def __init__(self, name, total):
        self.name, self.total = name, max(total, 1)
        self.t0 = self.last = time.time()

    def tick(self, n):
        now = time.time()
        if now - self.last >= 15:
            self.last = now
            rate = n / (now - self.t0)
            left = max(self.total - n, 0) / rate
            print(
                f"{self.name}: {n}/{self.total} frames, {rate:.1f}/s, about {left:.0f}s left",
                flush=True,
            )


def env_fraction(name, default, low, high):
    raw = os.environ.get(name, default)
    try:
        value = Fraction(raw).limit_denominator(1001)
    except (ValueError, ZeroDivisionError):
        sys.exit(f"{name} must be a number: {raw}")
    if not low <= value <= high:
        sys.exit(f"{name} must be between {low} and {high}: {raw}")
    return value


def to_tensor(buf, w, h):
    import numpy as np
    import torch

    arr = np.frombuffer(buf, dtype=np.uint8).reshape(h, w, 3)
    x = torch.from_numpy(arr).cuda().permute(2, 0, 1).unsqueeze(0)
    return x.half() / 255.0


def to_bytes(x):
    import torch

    x = (x[0].float().clamp(0, 1) * 255).round().to(torch.uint8)
    return x.permute(1, 2, 0).contiguous().cpu().numpy().tobytes()


class Frame:
    """A source frame: its bytes, RIFE's prepared tensors, and a tiny grey copy."""

    def __init__(self, buf, rife, w, h):
        import torch.nn.functional as F

        x = to_tensor(buf, w, h)
        self.buf, self.prep = buf, rife.prepare(x)
        self.small = F.interpolate(x.mean(1, keepdim=True).float(), scale_factor=0.125)

    def cut_to(self, other, scene):
        """True when other looks like a new scene (mean difference above scene)."""
        if other is None or not scene:
            return False
        return (self.small - other.small).abs().mean().item() > scene


def smooth_one(f, info, writer, rife, make, scene):
    """Write the frames of f at rate make, made with RIFE; return (frames, cuts)."""
    w, h, fps = info["w"], info["h"], info["fps"]
    step = fps / make  # source frames per output frame
    bar = Progress(f.name, int(info["frames"] * make / fps))
    frames = (Frame(buf, rife, w, h) for buf in read_frames(f, info))
    a, b = next(frames, None), next(frames, None)
    if a is None:
        return 0, 0
    cut = a.cut_to(b, scene)
    ia, n, cuts = 0, 0, int(cut)
    while True:
        pos = n * step
        i = pos.numerator // pos.denominator
        t = pos - i
        while i > ia and b is not None:
            a, b, ia = b, next(frames, None), ia + 1
            cut = a.cut_to(b, scene)
            cuts += cut
        if i > ia:
            return n, cuts
        if t == 0 or b is None:
            writer.stdin.write(a.buf)
        elif cut:  # a scene change: no in-between picture, keep the nearer frame
            writer.stdin.write(a.buf if t < Fraction(1, 2) else b.buf)
        else:
            writer.stdin.write(to_bytes(rife.between(a.prep, b.prep, float(t))))
        n += 1
        bar.tick(n)


def smooth(src, out):
    import torch

    from prod_rife import Rife

    slow = env_int("SLOW", 1, {1, 2, 4, 8})
    target = env_fraction("FPS", "60", 10, 240)
    if abs(target * Fraction(1001, 1000) - round(target * Fraction(1001, 1000))) < 0.01:
        target = Fraction(
            round(target * Fraction(1001, 1000)) * 1000, 1001
        )  # 59.94 etc.
    scene = float(env_fraction("SCENE", "0.12", 0, 1))
    weights = fetch_model(MODELS / "rife" / "flownet_v4.26.pkl", RIFE_URL, RIFE_SHA256)
    print(f"MODEL RIFE v4.26 on {torch.cuda.get_device_name(0)}, fp16", flush=True)
    done = 0
    for f in inputs(src, VIDEO):
        info = video_info(f)
        if info is None or not info["fps"]:
            print(f"{f.name}: no video track, skipped", flush=True)
            continue
        w, h, fps = info["w"], info["h"], info["fps"]
        if slow > 1:  # slow motion: slow x the frames, played at the source rate
            make, play, audio = fps * slow, fps, None
            dest = pathlib.Path(out, f"{f.stem}_slow{slow}x.mp4")
        else:
            make, play, audio = target, target, info["audio"]
            dest = pathlib.Path(out, f"{f.stem}_{fps_text(target)}fps.mp4")
            if target <= fps:
                print(f"{f.name}: already {fps_text(fps)} fps, skipped", flush=True)
                continue
        if not fits_4k(w, h):
            print(f"{f.name}: {w}x{h} is larger than 4K, skipped", flush=True)
            continue
        t0 = time.time()
        # optical flow at half size above 1440p: faster, and better for large motion
        rife = Rife(weights, h, w, scale=0.5 if w * h > 2560 * 1440 else 1.0)
        writer = open_writer(dest, w, h, play, f, audio)
        try:
            n, cuts = smooth_one(f, info, writer, rife, make, scene)
        finally:
            close_writer(writer, dest)
        done += 1
        how = (
            f" played at {fps_text(play)} ({slow}x slower, no sound)"
            if slow > 1
            else ""
        )
        note = f", {cuts} scene cuts kept sharp" if cuts else ""
        print(
            f"{f.name}: {fps_text(fps)} -> {fps_text(make)} fps{how}, {n} frames"
            f" -> {dest.name} in {time.time() - t0:.0f}s{note}",
            flush=True,
        )
        del rife
        torch.cuda.empty_cache()
    if not done:
        sys.exit("nothing to smooth")


def vupscale(src, out):
    import torch
    import torch.nn.functional as F
    from spandrel import ModelLoader

    scale = env_int("SCALE", 2, {2, 4})
    kind = os.environ.get("MODEL", "general")
    if kind not in VIDEO_MODELS:
        sys.exit(f"MODEL must be one of {sorted(VIDEO_MODELS)}: {kind}")
    name, sha = VIDEO_MODELS[kind]
    path = fetch_model(MODELS / "realesrgan" / name, ESRGAN_REL + name, sha)
    model = ModelLoader().load_from_file(str(path)).cuda().eval()
    model.model.half()
    s = model.scale
    print(
        f"MODEL Real-ESRGAN {name} on {torch.cuda.get_device_name(0)}, fp16", flush=True
    )
    done = 0
    for f in inputs(src, VIDEO):
        info = video_info(f)
        if info is None or not info["fps"]:
            print(f"{f.name}: no video track, skipped", flush=True)
            continue
        w, h = info["w"], info["h"]
        ow, oh = w * scale, h * scale
        if not fits_4k(ow, oh):
            print(
                f"{f.name}: {w}x{h} x{scale} = {ow}x{oh} is larger than 4K"
                f" ({MAX_W}x{MAX_H}), skipped"
                + ("; try SCALE=2" if scale == 4 and fits_4k(w * 2, h * 2) else ""),
                flush=True,
            )
            continue
        t0 = time.time()
        dest = pathlib.Path(out, f"{f.stem}_x{scale}.mp4")
        bar = Progress(f.name, info["frames"])
        writer = open_writer(dest, ow, oh, info["fps"], f, info["audio"])
        n = 0
        try:
            with torch.inference_mode():
                for buf in read_frames(f, info):
                    y = model(to_tensor(buf, w, h))
                    if scale != s:
                        y = F.interpolate(
                            y.float(), size=(oh, ow), mode="bicubic", antialias=True
                        )
                    writer.stdin.write(to_bytes(y))
                    n += 1
                    bar.tick(n)
        finally:
            close_writer(writer, dest)
        done += 1
        print(
            f"{f.name}: {w}x{h} -> {ow}x{oh}, {n} frames -> {dest.name}"
            f" in {time.time() - t0:.0f}s",
            flush=True,
        )
        torch.cuda.empty_cache()
    if not done:
        sys.exit("nothing to upscale")


# ---------------------------------------------------------------- background removal


def packshot(cut, colour, fill=0.85):
    """The cut-out (RGBA) centred on one colour in a square: its longer side `fill`
    of the square's, the square at least 1080 px (marketplaces ask for 1:1, 800+)."""
    from PIL import Image  # noqa: PLC0415

    if not 0.3 <= fill <= 1.0:
        sys.exit("FILL must be 0.3 to 1.0")
    box = cut.getchannel("A").point(lambda a: 255 if a > 8 else 0).getbbox() or (
        0,
        0,
        *cut.size,
    )
    thing = cut.crop(box)
    side = max(1080, round(max(thing.size) / fill))
    scale = side * fill / max(thing.size)
    thing = thing.resize((max(1, round(thing.width * scale)), max(1, round(thing.height * scale))),
                         Image.LANCZOS)  # fmt: skip
    rgb = tuple(int(colour.lstrip("#")[i : i + 2], 16) for i in (0, 2, 4))
    canvas = Image.new("RGB", (side, side), rgb)
    canvas.paste(thing, ((side - thing.width) // 2, (side - thing.height) // 2), thing)
    return canvas


def rmbg(src, out):
    os.environ.setdefault("U2NET_HOME", str(MODELS / "rembg"))
    from PIL import Image, ImageOps
    from rembg import new_session, remove

    bg = os.environ.get("BG", "").strip()
    files = [f for f in inputs(src, IMAGE | VIDEO) if f.name != bg]
    name = os.environ.get("RMBG_MODEL", "birefnet-general")
    session = None
    if any(f.suffix.lower() in IMAGE for f in files):
        providers = ["CUDAExecutionProvider", "CPUExecutionProvider"]
        t0 = time.time()
        session = new_session(name, providers=providers)
        used = session.inner_session.get_providers()[0]
        print(
            f"MODEL rembg {name} on {used}, loaded in {time.time() - t0:.0f}s",
            flush=True,
        )
    for f in files:
        if f.suffix.lower() in VIDEO:
            from prod_vmatte import matte

            matte(f, out)
            continue
        t0 = time.time()
        photo = ImageOps.exif_transpose(
            Image.open(f)
        )  # a phone photo, the right way up
        if (
            photo.mode in ("RGBA", "LA", "PA")
            and photo.getchannel("A").getextrema()[0] < 250
        ):
            cut = photo.convert("RGBA")  # already cut out: its own edges, not cut again
        else:
            cut = remove(photo.convert("RGB"), session=session)
        dest = pathlib.Path(out, f"{f.stem}_cutout.png")
        cut.save(dest)
        if re.fullmatch(
            r"#?[0-9A-Fa-f]{6}", bg
        ):  # a shop's main picture: centred on the colour
            packshot(cut, bg, float(os.environ.get("FILL", "0.85"))).save(
                pathlib.Path(out, f"{f.stem}_bg.jpg"), quality=95
            )
        print(
            f"{f.name}: {cut.width}x{cut.height} cut-out in {time.time() - t0:.1f}s",
            flush=True,
        )


# ---------------------------------------------------------------- audio


def env_lufs():
    raw = os.environ.get("LUFS", "-14")
    if raw == "off":
        return None
    try:
        value = float(raw)
    except ValueError:
        sys.exit(f"LUFS must be a number like -14, or off: {raw}")
    if not -30 <= value <= -9:
        sys.exit(f"LUFS must be between -30 and -9: {raw}")
    return value


def measure(path, pre):
    """Integrated loudness (LUFS) of `path` after the `pre` filters, or None if silent."""
    chain = ",".join(x for x in (pre, "ebur128=framelog=quiet") if x)
    err = subprocess.run(
        [
            "ffmpeg",
            "-hide_banner",
            "-nostdin",
            "-i",
            str(path),
            "-vn",
            "-af",
            chain,
            "-f",
            "null",
            "-",
        ],
        check=True,
        capture_output=True,
        text=True,
    ).stderr
    found = re.findall(r"^\s+I:\s+(-?[\d.]+|-inf) LUFS", err, re.MULTILINE)
    if not found or found[-1] == "-inf":
        return None
    return float(found[-1])


CEILING = -1.0  # dBTP the finished file's peaks stay under (what prod qc asks)
# LUFS: a track this quiet is silence (a muted clip, about -70), not sound to bring
# up; speech recorded very quietly (-55) is still levelled
SILENT = -65.0


def true_peak(path):
    """The true peak (dBTP) of `path`'s sound as it is, encoded; None when silent."""
    err = subprocess.run(["ffmpeg", "-hide_banner", "-nostdin", "-i", str(path), "-vn", "-af",
                          "ebur128=peak=true:framelog=quiet", "-f", "null", "-"],
                         check=True, capture_output=True, text=True).stderr  # fmt: skip
    found = re.findall(r"^\s+Peak:\s+(-?[\d.]+|-inf) dBFS", err, re.MULTILINE)
    return None if not found or found[-1] == "-inf" else float(found[-1])


def clean_audio(f, dest, pre, lufs, gate=False):
    """Write `dest`: `f` through the `pre` filters, an optional gate for the pauses,
    then one fixed gain to `lufs` and a -1 dBTP limiter (no compression, so the
    noise in the pauses is not pulled up the way loudnorm's dynamic mode does).
    An encoder (AAC, Opus) can push sharp sounds back over the limit: the result
    is measured, and made once more with the limiter lowered by what it went over."""
    note = _clean_audio(f, dest, pre, lufs, gate, 0.0)
    if lufs is None or pathlib.Path(dest).suffix.lower() not in VIDEO:
        return note  # a PCM .wav keeps the limiter's peaks
    lower, first = 0.0, note
    for _ in range(3):  # each try lowers the limiter by what the encoder still put over
        peak = true_peak(dest)
        if peak is None or peak <= CEILING:
            break
        lower += (
            peak - CEILING + 0.3
        )  # a little more: the encoder moves a bit each time
        note = _clean_audio(f, dest, pre, lufs, gate, lower)
    else:
        peak = true_peak(dest)
    if lower:
        note = first + f", limiter {lower:.1f} dB lower for the encoder"
        if peak is not None and peak > CEILING:
            note += f" (still {peak:.1f} dBTP)"
    return note


def _clean_audio(f, dest, pre, lufs, gate, lower):
    level = measure(f, pre)
    if level is None:
        sys.exit(f"{f.name}: no sound to measure")
    chain, note = [pre] if pre else [], ""
    # bringing silence up 60 dB is only noise: no gain then, but the limiter still holds
    # the peaks (a clip under 0.4 s reads as silent and can still be loud)
    silent = lufs is not None and level < SILENT
    if gate:  # what is 16 dB below the speech level (pauses) drops by up to 20 dB
        thr = 10 ** ((level - 16) / 20)
        chain.append(
            f"agate=threshold={thr:.6f}:ratio=3:range=0.1:attack=10:release=250"
        )
    if lufs is not None:
        chain += [
            f"volume={0.0 if silent else lufs - level:.2f}dB",
            f"aresample=192000,alimiter=limit={0.871 * 10 ** (-lower / 20):.4f}:level=false,aresample=48000",
        ]
        note = (
            f", {level:.0f} LUFS: silent, not brought up"
            if silent
            else f", {level:.0f} -> {lufs:.0f} LUFS"
        )
    chain = ",".join(chain) or "anull"  # nothing to change: the sound as it is
    cmd = [
        "ffmpeg",
        "-hide_banner",
        "-nostdin",
        "-loglevel",
        "error",
        "-y",
        "-i",
        str(f),
    ]
    if f.suffix.lower() in VIDEO:
        acodec = (
            ["-c:a", "libopus", "-b:a", "160k"]
            if f.suffix.lower() == ".webm"
            else ["-c:a", "aac", "-b:a", "192k"]
        )
        cmd += [
            "-map",
            "0:v?",
            "-map",
            "0:a:0",
            "-c:v",
            "copy",
            "-af",
            chain,
            "-ar",
            "48000",
            *acodec,
        ]
        cmd += (
            ["-movflags", "+faststart"]
            if f.suffix.lower() in (".mp4", ".mov", ".m4v")
            else []
        )
    else:
        cmd += ["-vn", "-af", chain, "-ar", "48000", "-c:a", "pcm_s24le"]
    subprocess.run(cmd + [str(dest)], check=True)
    return note


def has_audio(f):
    out = subprocess.run(
        [
            "ffprobe",
            "-v",
            "error",
            "-select_streams",
            "a",
            "-show_entries",
            "stream=index",
            "-of",
            "csv=p=0",
            str(f),
        ],
        check=False,
        capture_output=True,
        text=True,
    ).stdout
    return bool(out.strip())


def level_video(path, lufs):
    """Even out the sound of a finished video in place (clean_audio: one gain to
    `lufs`, a -1 dBTP limiter, the picture copied). Returns a note for the log;
    nothing when `lufs` is None (LUFS=off) or the video has no sound."""
    path = pathlib.Path(path)
    if lufs is None or not has_audio(path) or measure(path, None) is None:
        return ""
    tmp = path.with_name(f"{path.stem}.level{path.suffix}")
    try:
        note = clean_audio(path, tmp, None, lufs)
        tmp.replace(path)
    finally:
        tmp.unlink(missing_ok=True)
    return note


def audio_tool(src, out, tag, pre, gate=False):
    lufs = env_lufs()
    if lufs is None and not pre:
        sys.exit("LUFS=off leaves nothing to do")
    for f in inputs(src, VIDEO | AUDIO):
        if not has_audio(f):
            print(f"{f.name}: no sound track, skipped", flush=True)
            continue
        suffix = f.suffix.lower() if f.suffix.lower() in VIDEO else ".wav"
        dest = pathlib.Path(out, f"{f.stem}_{tag}{suffix}")
        t0 = time.time()
        note = clean_audio(f, dest, pre, lufs, gate)
        print(f"{f.name}: -> {dest.name} in {time.time() - t0:.0f}s{note}", flush=True)


def denoise(src, out):
    nr = env_int("NR", 12)
    if not 6 <= nr <= 30:
        sys.exit(f"NR must be between 6 and 30: {nr}")
    # Rumble below 80 Hz goes; afftdn tracks the noise floor as it changes (tn=1);
    # a gentle gate then lowers what is left in the pauses.
    audio_tool(
        src, out, "clean", f"highpass=f=80,afftdn=nr={nr}:nf=-40:tn=1", gate=True
    )


def loudness(src, out):
    audio_tool(src, out, "loud", "")


def voice(sample, folder):
    """A tts voice: 24 kHz mono voice.wav (silence trimmed) and voice.txt."""
    sample, folder = pathlib.Path(sample), pathlib.Path(folder)
    if sample.suffix.lower() not in AUDIO | VIDEO:
        sys.exit(f"{sample.name}: give an audio or video file")
    folder.mkdir(parents=True, exist_ok=True)
    wav = folder / "voice.wav"
    trim = "silenceremove=start_periods=1:start_threshold=-45dB,areverse,silenceremove=start_periods=1:start_threshold=-45dB,areverse"
    with tempfile.TemporaryDirectory() as tmp:
        tmpwav = pathlib.Path(tmp, "voice.wav")
        subprocess.run(
            [
                "ffmpeg",
                "-hide_banner",
                "-nostdin",
                "-loglevel",
                "error",
                "-y",
                "-i",
                str(sample),
                "-vn",
                "-af",
                f"{trim},loudnorm=I=-20:TP=-2",
                "-ac",
                "1",
                "-ar",
                "24000",
                str(tmpwav),
            ],
            check=True,
        )
        length = duration(tmpwav) or 0
        if not 3 <= length <= 12:
            sys.exit(
                f"{sample.name}: {length:.1f}s of speech; use 3-12 s (5-10 s is best), one person, no music"
            )
        shutil.copy(tmpwav, wav)
    text = os.environ.get("VOICE_TEXT", "").strip()
    if not text:
        model = whisper_model(os.environ.get("MODEL", "large-v3"))
        segments, _info = model.transcribe(
            load_audio(wav),
            language="th",
            beam_size=5,
            vad_filter=False,
            temperature=0.0,
        )
        text = " ".join(s.text.strip() for s in segments).strip()
        if not text:
            sys.exit("Whisper heard no words; give the text with VOICE_TEXT='...'")
        print(
            "Whisper wrote down what the sample says; check it word for word (fix with VOICE_TEXT):"
        )
    (folder / "voice.txt").write_text(text + "\n", encoding="utf-8")
    print(f"voice {folder.name}: {length:.1f}s\n  {text}")


TOOLS = {
    "subs": subs,
    "upscale": upscale,
    "rmbg": rmbg,
    "burn": burn_edited,
    "denoise": denoise,
    "loudness": loudness,
    "voice": voice,
    "smooth": smooth,
    "vupscale": vupscale,
    "clips": lambda src, out: __import__("prod_clips").clips(src, out),
    "reframe": lambda src, out: __import__("prod_reframe").reframe(src, out),
    "thumb": lambda src, out: __import__("prod_thumb").thumb(src, out),
    "music": lambda src, out: __import__("prod_music").music(src, out),
    "captions": lambda src, out: __import__("prod_captions").captions(src, out),
    "gen": lambda src, out: __import__("prod_gen").gen(src, out),
    "edit": lambda src, out: __import__("prod_edit").edit(src, out),
    "product": lambda src, out: __import__("prod_product").product(src, out),
    "i2v": lambda src, out: __import__("prod_i2v").i2v(src, out),
    "lipsync": lambda src, out: __import__("prod_lipsync").lipsync(src, out),
    "lora": lambda src, out: __import__("prod_lora").lora(src, out),
    "talk": lambda src, out: __import__("prod_talk").talk(src, out),
    "sfx": lambda src, out: __import__("prod_sfx").sfx(src, out),
    "stable": lambda src, out: __import__("prod_stable").stable(src, out),
    "uipop": lambda src, out: __import__("prod_uipop").uipop(src, out),
    "mograph": lambda src, out: __import__("prod_mograph").mograph(src, out),
    "slides": lambda src, out: __import__("prod_slides").slides(src, out),
    "webtoon": lambda src, out: __import__("prod_webtoon").webtoon(src, out),
    "sticker": lambda src, out: __import__("prod_sticker").sticker(src, out),
    "namecard": lambda src, out: __import__("prod_namecard").namecard(src, out),
    "hdr": lambda src, out: __import__("prod_photo").hdr(src, out),
    "panorama": lambda src, out: __import__("prod_photo").panorama(src, out),
    "focusstack": lambda src, out: __import__("prod_photo").focusstack(src, out),
    "cull": lambda src, out: __import__("prod_photo").cull(src, out),
    "retouch": lambda src, out: __import__("prod_photo").retouch(src, out),
    "raw": lambda src, out: __import__("prod_photo").raw(src, out),
    "proxy": lambda src, out: __import__("prod_vfx").proxy(src, out),
    "scenes": lambda src, out: __import__("prod_vfx").scenes(src, out),
    "chromakey": lambda src, out: __import__("prod_vfx").chromakey(src, out),
    "track": lambda src, out: __import__("prod_vfx").track(src, out),
    "composite": lambda src, out: __import__("prod_vfx").composite(src, out),
    "restorevideo": lambda src, out: __import__("prod_vfx").restore(src, out),
    "credits": lambda src, out: __import__("prod_credits").credits(src, out),
    "mix": lambda src, out: __import__("prod_audiofx").mix(src, out),
    "master": lambda src, out: __import__("prod_audiofx").master(src, out),
    "eq": lambda src, out: __import__("prod_audiofx").eq(src, out),
    "compressor": lambda src, out: __import__("prod_audiofx").compressor(src, out),
    "deesser": lambda src, out: __import__("prod_audiofx").deesser(src, out),
    "audioalign": lambda src, out: __import__("prod_audiofx").audioalign(src, out),
    "foley": lambda src, out: __import__("prod_audiofx").foley(src, out),
    "soundscape": lambda src, out: __import__("prod_soundscape").soundscape(src, out),
    "midi": lambda src, out: __import__("prod_midi").midi(src, out),
    "brandguide": lambda src, out: __import__("prod_design").brandguide(src, out),
    "moodboard": lambda src, out: __import__("prod_design").moodboard(src, out),
    "catalog": lambda src, out: __import__("prod_design").catalog(src, out),
    "brochure": lambda src, out: __import__("prod_design").brochure(src, out),
    "stationery": lambda src, out: __import__("prod_design").stationery(src, out),
    "packaging": lambda src, out: __import__("prod_assets").packaging(src, out),
    "iconset": lambda src, out: __import__("prod_assets").iconset(src, out),
    "pattern": lambda src, out: __import__("prod_assets").pattern(src, out),
    "signage": lambda src, out: __import__("prod_assets").signage(src, out),
    "grid": lambda src, out: __import__("prod_assets").grid(src, out),
    "contactsheet": lambda src, out: __import__("prod_assets").contactsheet(src, out),
    "restorephoto": lambda src, out: __import__("prod_assets").restorephoto(src, out),
    "keyframe": lambda src, out: __import__("prod_keyframe").keyframe(src, out),
    "logomotion": lambda src, out: __import__("prod_keyframe").logomotion(src, out),
    "lottie": lambda src, out: __import__("prod_keyframe").lottie(src, out),
    "kinetictext": lambda src, out: __import__("prod_keyframe").kinetictext(src, out),
    "explainer": lambda src, out: __import__("prod_keyframe").explainer(src, out),
    "character2d": lambda src, out: __import__("prod_puppet").character2d(src, out),
    "anime": lambda src, out: __import__("prod_anime").anime(src, out),
    "brief": lambda src, out: __import__("prod_preprod").brief(src, out),
    "storyboard": lambda src, out: __import__("prod_preprod").storyboard(src, out),
    "shotlist": lambda src, out: __import__("prod_preprod").shotlist(src, out),
    "optimize": lambda src, out: __import__("prod_check").optimize(src, out),
    "variants": lambda src, out: __import__("prod_check").variants(src, out),
    "abtest": lambda src, out: __import__("prod_check").abtest(src, out),
    "brandcheck": lambda src, out: __import__("prod_check").brandcheck(src, out),
    "a11y": lambda src, out: __import__("prod_check").a11y(src, out),
    "roi": lambda src, out: __import__("prod_check").roi(src, out),
    "optimize3d": lambda src, out: __import__("prod_3d").optimize3d(src, out),
    "lod": lambda src, out: __import__("prod_3d").lod(src, out),
    "retopo": lambda src, out: __import__("prod_3d").retopo(src, out),
    "sculpt": lambda src, out: __import__("prod_sculpt").sculpt(src, out),
    "facerig": lambda src, out: __import__("prod_facerig").facerig(src, out),
    "uv": lambda src, out: __import__("prod_3d").uv(src, out),
    "material": lambda src, out: __import__("prod_3d").material(src, out),
    "light3d": lambda src, out: __import__("prod_3d").light3d(src, out),
    "product3d": lambda src, out: __import__("prod_3d").product3d(src, out),
    "physics": lambda src, out: __import__("prod_3d").physics(src, out),
    "export3d": lambda src, out: __import__("prod_3d").export3d(src, out),
    "scene": lambda src, out: __import__("prod_scene").scene(src, out),
    "stickman": lambda src, out: __import__("prod_stickman").stickman(src, out),
    "drawn": lambda src, out: __import__("prod_drawn").drawn(src, out),
    "channelkit": lambda src, out: __import__("prod_channel").make(src, out),
    "photostory": lambda src, out: __import__("prod_photostory").photostory(src, out),
    "mocap": lambda src, out: __import__("prod_mocap").mocap(src, out),
    "texture": lambda src, out: __import__("prod_3d").texture(src, out),
    "ebook": lambda src, out: __import__("prod_publish").ebook(src, out),
    "magazine": lambda src, out: __import__("prod_publish").magazine(src, out),
    "worksheet": lambda src, out: __import__("prod_publish").worksheet(src, out),
    "chart": lambda src, out: __import__("prod_chart").chart(src, out),
    "tokens": lambda src, out: __import__("prod_web").tokens(src, out),
    "wireframe": lambda src, out: __import__("prod_web").wireframe(src, out),
    "prototype": lambda src, out: __import__("prod_web").prototype(src, out),
    "htmlad": lambda src, out: __import__("prod_web").htmlad(src, out),
    "story": lambda src, out: __import__("prod_web").story(src, out),
    "arview": lambda src, out: __import__("prod_web").arview(src, out),
    "web3d": lambda src, out: __import__("prod_web3d").web3d(src, out),
    "config3d": lambda src, out: __import__("prod_config3d").config3d(src, out),
    "webmotion": lambda src, out: __import__("prod_webmotion").webmotion(src, out),
    "playable": lambda src, out: __import__("prod_playable").playable(src, out),
    "dataclip": lambda src, out: __import__("prod_dataclip").dataclip(src, out),
    "character": lambda src, out: __import__("prod_character").character(src, out),
    "charsheet": lambda src, out: __import__("prod_art").charsheet(src, out),
    "comicpage": lambda src, out: __import__("prod_art").comicpage(src, out),
    "floorplan": lambda src, out: __import__("prod_art").floorplan(src, out),
    "feed": lambda src, out: __import__("prod_feed").feed(src, out),
    "menu": lambda src, out: __import__("prod_menu").menu(src, out),
    "infographic": lambda src, out: __import__("prod_infographic").infographic(
        src, out
    ),
    "voiceover": lambda src, out: __import__("prod_voiceover").voiceover(src, out),
    "factory": lambda src, out: __import__("prod_factory").factory(src, out),
    "dub": lambda src, out: __import__("prod_dub").dub(src, out),
    "grade": lambda src, out: __import__("prod_grade").grade(src, out),
    "compose": lambda src, out: __import__("prod_compose").compose(src, out),
    "print": lambda src, out: __import__("prod_print").print_files(src, out),
    "model3d": lambda src, out: __import__("prod_model3d").model3d(src, out),
    "rig": lambda src, out: __import__("prod_rig").rig(src, out),
    "layout": lambda src, out: __import__("prod_layout").layout(src, out),
    "motion": lambda src, out: __import__("prod_motion").motion(src, out),
    "mockup": lambda src, out: __import__("prod_mockup").mockup(src, out),
    "vector": lambda src, out: __import__("prod_vector").vector(src, out),
    "sound": lambda src, out: __import__("prod_sound").sound(src, out),
    "studio": lambda src, out: __import__("prod_studio").studio(src, out),
    "sketch": lambda src, out: __import__("prod_sketch").sketch(src, out),
    "lineart": lambda src, out: __import__("prod_sketch").lineart(src, out),
    "manga": lambda src, out: __import__("prod_manga").manga(src, out),
    "animate": lambda src, out: __import__("prod_animate").animate(src, out),
    "video": lambda src, out: __import__("prod_video").video(src, out),
    "jumpcut": lambda src, out: __import__("prod_jumpcut").jumpcut(src, out),
    "stems": lambda src, out: __import__("prod_stems").stems(src, out),
    "face": lambda src, out: __import__("prod_face").face(src, out),
    "broll": lambda src, out: __import__("prod_broll").broll(src, out),
    "text": lambda src, out: __import__("prod_textcut").text(src, out),
    "textcut": lambda src, out: __import__("prod_textcut").textcut(src, out),
    "assemble": lambda src, out: __import__("prod_assemble").assemble(src, out),
    "multicam": lambda src, out: __import__("prod_multicam").multicam(src, out),
    "eyes": lambda src, out: __import__("prod_eyes").eyes(src, out),
    "posttext": lambda src, out: __import__("prod_posttext").posttext(src, out),
    "blur": lambda src, out: __import__("prod_blur").blur(src, out),
    "beatcut": lambda src, out: __import__("prod_beatcut").beatcut(src, out),
    "screen": lambda src, out: __import__("prod_screen").screen(src, out),
    "autoedit": lambda src, out: __import__("prod_autoedit").autoedit(src, out),
    "article": lambda src, out: __import__("prod_article").article(src, out),
}


def main():
    if len(sys.argv) >= 2 and sys.argv[1] == "musiclib":
        __import__("prod_music").cli(sys.argv[2:])
        return
    if len(sys.argv) >= 2 and sys.argv[1] == "footagelib":
        __import__("prod_footage").cli(sys.argv[2:])
        return
    if len(sys.argv) >= 2 and sys.argv[1] == "lutlist":
        __import__("prod_grade").cli(sys.argv[2:])
        return
    if len(sys.argv) >= 2 and sys.argv[1] == "qc":
        __import__("prod_qc").cli(sys.argv[2:])
        return
    if len(sys.argv) >= 2 and sys.argv[1] == "selftest":
        __import__("prod_selftest").cli(sys.argv[2:])
        return
    if len(sys.argv) >= 2 and sys.argv[1] == "bench":
        __import__("prod_bench").cli(sys.argv[2:])
        return
    if len(sys.argv) >= 2 and sys.argv[1] in (
        "project",
        "audit",
        "models",
        "qa",
        "insights",
        "deliver",
        "jobstats",
    ):
        hub = __import__("prod_hub")
        {
            "project": hub.project_cli,
            "audit": hub.audit_cli,
            "models": hub.models_cli,
            "qa": hub.qa_cli,
            "insights": hub.insights_cli,
            "deliver": hub.deliver_cli,
            "jobstats": hub.jobstats_cli,
        }[sys.argv[1]](sys.argv[2:])
        return
    if len(sys.argv) >= 2 and sys.argv[1] == "presence":
        __import__("prod_presence").cli(sys.argv[2:])
        return
    if len(sys.argv) >= 2 and sys.argv[1] == "cost":
        __import__("prod_cost").cli(sys.argv[2:])
        return
    if len(sys.argv) >= 2 and sys.argv[1] == "report":
        __import__("prod_report").cli(sys.argv[2:])
        return
    if len(sys.argv) >= 2 and sys.argv[1] == "route":
        __import__("prod_route").cli(sys.argv[2:])
        return
    if len(sys.argv) >= 2 and sys.argv[1] == "rights":
        __import__("prod_rights").cli(sys.argv[2:])
        return
    if len(sys.argv) >= 2 and sys.argv[1] == "score":
        __import__("prod_score").cli(sys.argv[2:])
        return
    if len(sys.argv) == 3 and sys.argv[1] == "textcheck":
        __import__("prod_textcut").textcheck(sys.argv[2])
        return
    if len(sys.argv) == 3 and sys.argv[1] == "subcheck":
        if not pathlib.Path(sys.argv[2]).is_file():
            sys.exit(f"not found: {sys.argv[2]}")
        subcheck(sys.argv[2])
        return
    if len(sys.argv) != 4 or sys.argv[1] not in TOOLS:
        sys.exit(__doc__)
    tool, src, out = sys.argv[1:]
    if not pathlib.Path(src).exists():
        sys.exit(f"input not found: {src}")
    if tool != "voice":
        pathlib.Path(out).mkdir(parents=True, exist_ok=True)
    if tool in (
        "subs",
        "rmbg",
        "voice",
        "clips",
        "captions",
        "jumpcut",
        "text",
        "broll",
        "article",
    ):
        import onnxruntime  # used by rembg and by Whisper's voice detection

        onnxruntime.set_default_logger_severity(
            3
        )  # hide WSL /sys/class/drm device-discovery warnings
    TOOLS[tool](src, out)


if __name__ == "__main__":
    main()
