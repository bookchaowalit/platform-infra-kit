# Media production from the Mac: every `prod` command

Part of the Mac's operator manual (`OPERATOR.md`), kept apart so that only work on media reads it. Installed to
`~/.config/agents/MEDIA.md`. Search it instead of reading it all: `grep -n "prod ai dub" ~/.config/agents/MEDIA.md`.

## Media production (render on WSL, review on this Mac)

3D renders, video edits and photo batches run headless on WSL (RTX 3050) and
are reviewed here in Final Cut Pro, Pixelmator Pro or QuickTime. From this Mac:
`prod push <project> <files>`, `prod run <scene.blend|job.py|job.sh> <job-name>
[FRAMES=all|1-120] [SAMPLES=n] [RES=percent]`,
`prod status`, `prod log <job-name>`, `prod cancel <job-name>`, `prod ls`,
`prod pull [date/job]` (to `~/Production/`). Jobs take turns on the GPU and
send a phone alert (ntfy) when done or failed. Add `--first` to jump the queue,
`--night` to start a heavy job only at night (01:00-07:00) or `--at HH:MM` to
any command that queues a job; `prod first <job-name>` moves a queued job to
the front. Alerts at night make no sound. `prod share <date/job> [hours]
[--compare <date/older-job>]` makes an expiring review link for a client
(default 72 h, max 7 days; anyone with the link can view those files and
leave comments, approve or request changes on the page; `prod comments [job]`
shows them with the approval status and each new one reaches the phone within
5 min). `prod gallery [hours]` opens a private page of
every job and version (previews, search; R2 links 72 h). `prod storage` shows the space used on WSL,
in R2 and here; `prod clean` lists what can go and deletes only with `--yes`
(ask the owner first); `prod restore <job>` brings a cleaned job back from R2.
`prod tether <project>` pushes every shot from a USB camera on this Mac (Canon R50 etc.,
gphoto2) to WSL as you press the shutter; Ctrl-C stops it. `prod howto [job|tool]` tells in
Thai how to do a job by hand in Final Cut Pro, Pixelmator Pro, Blender or a free app (every
finished job also has it as `HOWTO.md`).
`prod post <project> [--to ig,fb,yt,tt] [--caption ...] [--at 'YYYY-MM-DD HH:MM'|--now]`
posts a `prod social` job straight to Instagram, a Facebook Page, YouTube and
TikTok; `--carousel a,b,c|all` makes one Instagram/Facebook post of several pictures, `--story` an
Instagram Story of the 9:16 file; it only shows the plan until `--yes`. Publishing is the owner's call:
show them the plan and send only after their yes. `prod post list` shows the
posts, `prod post cancel <id>` drops a scheduled one, `prod post stats
[--days N]` shows views, likes and comments with the change since the last
check. `prod qc <project|job> [--to ig,tt] [--safe]` checks files against each
platform's limits (codec, length, size, loudness, black start, shape) before posting;
`prod post` runs the same checks and stops on a FAIL (a file holding the GPS position of
where it was made fails; every job's files are cleaned of it before upload, `prod-nometa` on WSL). `prod post auth ...`
is for the owner to run (it asks for their sign-in).
`prod connect` opens a page in the browser to connect Instagram, a Facebook Page, YouTube
and TikTok with buttons; the owner types the app keys into it.
`prod ai <subs|upscale|rmbg> <project>` runs an AI tool on the pushed files:
Thai subtitles (`BURN=1` burns them in), 4x image upscale, background removal.
After editing a `.srt`, `prod burn <project> <file.srt>` checks it and burns it in.
`prod ai denoise|loudness <project>` cleans speech and evens the level (-14 LUFS).
`prod ai studio <project> [MUSIC=keep] [MIX=0.15]` makes speech sound studio-recorded: the
voice is drawn again clean (noise, room echo, a phone microphone fixed; Sidon, MIT);
`<name>_ab.mp3` plays 10 s before, then after; `MUSIC=keep` keeps the music under it.
`prod ai smooth <project> [FPS=60|SLOW=4]` adds in-between frames (smoother motion or
slow motion); `prod ai vupscale <project> [SCALE=2]` enlarges short video (up to 4K).
`prod ai clips <project> [CLIPS=3] [FIT=blur|face|crop]` cuts a long video into short 9:16
clips of its best moments (picked offline by a small model), subtitles burned in.
`prod ai reframe <project> [ASPECT=9:16|4:5|1:1]` makes wide video tall with a crop that
keeps the faces in the picture and follows them.
`prod ai thumb <project> [TITLE='..|..'] [COUNT=3] [AT=12.5]` makes 1280x720 YouTube
thumbnails from the best frames, big title and brand logo; `prod post ... --thumb N`
sets one on the YouTube upload.
`prod music add <audio>... [SOURCE='..']` keeps background tracks in a library on WSL,
tagged by mood and style offline; `prod music find calm piano` searches it;
`prod ai music <project> [MOOD='calm piano'|TRACK=name] [START=end]` lays a track under
each video, lower while someone speaks, with a credits `.txt`.
`prod compose <project> 'prompt' [lyrics.txt] [SECONDS=60] [COUNT=2] [BPM=] [KEY=] [ADD=1]`
makes new music from a description in Thai or English (ACE-Step 1.5 on the GPU, MIT
licence; about 15 s per 45 s instrumental take, up to 2 min per 30 s sung): instrumental, or sung
from a lyrics file (Thai works);
`.wav` and `.mp3` per take, `ADD=1` also puts them in the music library.
`prod sfx <project> 'prompt' [SECONDS=5] [COUNT=2] [LOOP=1]` makes sound effects from words
in Thai or English for free on the GPU (MOSS-SoundEffect v2.0, Apache 2.0; about 45 s a take):
a door, glass breaking, rain; `LOOP=1` loops without a seam. Sound fitted to a video is
`prod ai sfx` (paid).
`prod lora <project> NAME=<name> [WORD=BOTO] [STYLE=1]` teaches the picture model a
product, character or look from 6-60 pushed pictures, free on the GPU (SDXL, about an hour;
`test.jpg` shows four pictures drawn with it); then `prod gen|sketch ... LORA=<name>`
draws with it, free.
`prod sketch <project> 'prompt' [COUNT=2] [FOLLOW=loose|strict]` turns each pushed drawing
(a phone photo of a paper sketch works) into a finished picture that keeps its lines
(SDXL + a T2I-Adapter on the GPU, Thai prompt works); `prod ai lineart <project>
[LINES=bold]` makes clean black line art (and a transparent copy) from drawings or pictures.
`prod animate <project> [FPS=12] [TWEEN=2|3|4] [LOOP=1|0|pingpong]` makes an MP4, a GIF
and a sprite sheet (`.png` + `.json` for game engines) from numbered drawings; TWEEN draws
in-betweens on the GPU.
`prod motion <project> [MOVE=push,left,orbit] [ASPECT=9:16] [LOOP=1]` makes each pushed picture
move: the camera travels through it in 3D (depth map, 1080p, seconds a clip); `AI=1
PROMPT='..'` makes the scene itself move (Wan VACE, 480p, about 13 min for 2 s, `--night`).
`prod vector <project> [COLORS=3] [MODE=bw] [BG=all]` turns logos, drawings and line art
into vector files (`.svg`, `.pdf`, `.eps`) that scale without blur, with a picture | vector
check image; photos come out as a poster of flat colours.
`prod mockup <project> [ON=shirt,mug,frame,phone] [FIT=cover|contain]` shows each pushed
design on a white or black t-shirt, tote, mug, framed poster, wall canvas or phone screen,
the design's pixels kept; push your own photo with a `<name>_area.png` (white where the
design goes) to use it too (`KEEP=1` keeps it for later).
`prod layout <project> [TITLE='..|..'] [SUB=..] [PRICE=..] [CTA=..] [SIZE=post,story,A4]
[STYLE=overlay|split|frame] [CAROUSEL=1]` lays the pushed pictures out as posters, posts,
banners or a carousel with Thai text and the brand kit (a `pages.txt` gives each page its
own text); print sizes also get the print-shop files.
`prod model3d <project> [TEXTURE=2048] [SMOOTH=0.5] [ROUGH=0.8] [METAL=0] [DELIGHT=0]` makes a 3D
model from each pushed picture of an object (TripoSR, MIT): `.glb`, `.usdz` (Quick Look), `.stl` (print,
100 mm), a turntable video and a preview; the back is a guess, check the turntable, or push `<name>_back.png`,
`_left`, `_right`, `_top` too. Shape, colour, roughness and metal are files in `<name>_parts/`: edit one,
push the folder and run it again to rebuild only that.
`ENGINE=hunyuan` gives a cleaner shape (Hunyuan3D-2mini, the picture's colours laid on); its licence
does not allow use in the EU, the UK or South Korea, so keep TripoSR for work going there.
The turntable and preview have real light and shadows (`LIGHT=studio`: quick and flat).
`prod rig <project> [MOVE=idle|wiggle|hop|walk|run] [SECONDS=4]` puts bones in each pushed 3D model
(or the project's latest `prod model3d` models; UniRig, MIT, free on the GPU) and makes it
move in a loop: `.glb`/`.fbx` with the bones and the motion (game engines, Blender), a video
and a picture of the skeleton (a guess: `SEED=<n>` draws another). `walk` and `run` find
the legs (two or four) and step them on the spot, arms and tail swinging; `FACE=back` when
it walks or faces the wrong way; the video has real light and shadows (`LIGHT=studio`: quick
and flat). Acting is not made: pose the `.fbx` in Blender for that.
About 3 minutes a model, then 2.5 a motion.
`prod footage add <videos|pictures>... [SOURCE='..']` keeps B-roll in a library on WSL,
each shot indexed on the GPU (queued job `footage/index`); `prod footage find ชายหาด [--show]`
finds moments by what they show or what is said, in Thai or English (`--show` opens a contact
sheet); `prod footage use <name@start-end>... <project>` cuts them into a project for assemble.
`prod ai captions <project> [STYLE=karaoke|pop|word] [POS=..] [COLOR=#..]` burns animated
captions in, the spoken word in colour; a fixed `<name>.srt` pushed into the project is used
instead of Whisper.
`prod ai jumpcut <project> [GAP=0.4] [PAD=0.12] [FILLERS=0] [WORDS=..]` cuts the pauses and
filler words (เอ่อ, อ่า, อืม; um, uh) out of talking video, with a list of every cut.
`prod ai text <project>` writes what is said as one numbered phrase per line
(`<name>_text.txt`); delete the lines that should go, then `prod textcut <project>
<name>_text.txt` cuts the video to match (`<name>_textcut.mp4` and a list of every cut).
`prod ai broll <project>` lays footage from the library (`prod footage`) over a talking video
where the words fit, with a list of the inserts (`MINSCORE=0.1`, `MAXLEN=4`, `GAP=6`).
`prod ai stems <project> [STEMS=2|4|6] [QUALITY=best]` takes voice and music apart
(`<name>_vocals.wav`, `<name>_music.wav`; 4 or 6 also split drums, bass, guitar, piano).
`prod ai assemble <project> [TITLE='..'] [NAME='name|role'] [ASPECT=9:16] [XFADE=0]` joins
the project's clips (name order or `order.txt`) with the brand intro/outro, lower thirds
and cross-fades into `<project>_edit.mp4`, plus YouTube `chapters.txt`.
`prod ai multicam <project> [MIN=2] [WIDEAFTER=30]` cuts a talk filmed with several cameras
(push them all, and the recorder's sound) into one video that shows whoever is talking:
lined up by sound, talking found from each person's mic (cam1.wav for cam1.mp4) or the faces;
edit `cuts.txt` and push it back to change a cut.
`prod ai eyes <project> [STRENGTH=1] [MAX=0.25]` turns the eyes to the camera in talking video
(reading a script beside the lens): the iris is slid back to the middle of the eye on the
original pixels; side to side well, up and down in part; `<name>_eyes_check.jpg` shows before | after.
`prod ai posttext <project> [BRIEF='shop, offer'] [TONE=friendly] [TEXT_LANG=th]` writes the post text
for each video or picture from what is said and shown (offline): TikTok, Instagram, Facebook,
and a YouTube title and description with chapters; a pushed `<name>.txt` script fixes the spelling;
`prod post <project> --posttext <project>/posttext` sends each platform its own text.
`prod ai blur <project> [WHAT=faces,plates] [STYLE=blur|pixel|black] [KEEP=1]` hides faces and
license plates in videos and pictures, followed from frame to frame (offline); `<name>_check.jpg`
shows what was found. Watch the result: a face from the side or far away can be missed.
`prod ai beatcut <project> [EVERY=auto|1|2|4|8] [LENGTH=60] [ASPECT=9:16] [TRACK=..]` cuts the
project's clips and pictures to the beat of a song pushed with them (beats found offline), the
liveliest part of each, from bar to bar; an edited `cuts.txt` pushed back changes the cut.
`prod ai screen <project> [ZOOM=2] [CURSOR=smooth|keep] [FRAME=1] [BG=..] [ASPECT=..]` polishes a
screen recording: zooms in where you click and type (found in the picture), a bigger steadier
arrow, the screen on a background; an edited `<name>_zooms.txt` pushed back changes the zooms.
`prod ai autoedit <project> [SKIP=music] [ASPECT=9:16] [MOOD=..] [STYLE=..]` makes a talking video
ready to post in one job: studio sound, pauses cut, 9:16 on the faces, captions, post text, music
(with a track), qc; `prod post <project>/autoedit --posttext <project>/autoedit` posts it.
`prod ai article <project> [TEXT_LANG=th] [LENGTH=short|medium|long] [BRIEF='..']` writes a blog
article (Markdown and HTML, pictures from the video, SEO details) and a newsletter email from what
is said in a video or recording (offline); `article.txt` lists numbers that were never said.
`prod gen <project> 'prompt' [COUNT=4] [ASPECT=1:1|16:9|9:16|4:5] [SEED=n]` makes new
pictures from a prompt (Stable Diffusion XL on the GPU; a Thai prompt is put into English
first), PNGs with the prompt and seed in `gen.txt`.
`prod ai edit <project> [EXTEND=9:16|25%] [MASK='the car'|BOX=..] [PROMPT='..']` edits the
pushed pictures: EXTEND draws new sides, MASK/BOX picks a part that is erased, or redrawn as
PROMPT (`STRENGTH=0.75` keeps its shape); a `<name>_mask.png` shows what changed.
It also takes videos: MASK/BOX (followed as it moves; `TRACK=0` keeps a box in place,
`WHEN=0-4` only in that time) takes the thing out of every frame, filled from other frames
or drawn by Wan VACE (slow: `--night`; `FAST=1` quick but smeared; `CLOUD=1` VOID on fal.ai,
$0.05 for every 6.5 s); `<name>_erase.mp4` and a before | after `<name>_check.jpg`.
`prod ai face <project> [STRENGTH=0.8] [SCALE=2|4]` makes faces in pictures sharper and
cleaner (`<name>_face.png` and a before | after sheet; `SCALE` also enlarges the picture).
`prod ai product <project> PROMPT='on a marble counter' [ASPECT=1:1] [SIZE=0.6]` puts each
pushed product photo into a new scene drawn around it (SDXL; the product's own pixels kept;
`POS`, `SHADOW`, `COUNT`; `product.jpg` to compare).
`prod video <project> 'prompt' [SECONDS=2] [ASPECT=16:9|9:16|1:1] [SEED=n]` makes a short clip
from a prompt (Wan2.1 1.3B on the GPU, no sound); slow (about 10 min for 2 s, 26 min for 5 s),
so queue long ones with `--night`.
`prod ai rmbg` also takes videos: `<name>_alpha.mov` (ProRes 4444 with transparency for
Final Cut Pro), `BG=<picture>|blur|#00B140` for a new background.
Cloud tools on fal.ai (paid per use; key in `~/.config/prod/fal.env` on WSL, made by the
owner; they skip the GPU queue): `prod ai i2v <project> PROMPT='..'` makes each picture
a 5-10 s clip ($0.35 per 5 s), `prod ai lipsync <project>` moves a face's mouth to a pushed
voice ($0.20 up to 40 s), `prod ai lora <project> NAME=..` teaches the picture model a
product or look from 10-20 photos ($2; free on the GPU: `prod lora`), then
`prod gen ... LORA=<name>`;
`prod ai talk <project>` makes a talking video from a face picture and a Thai script
`<name>.txt` (voice by prod tts, mouth on fal.ai); `prod ai sfx <project> PROMPT='..'` makes
sound effects ($0.002 a second), or sound that fits each pushed video ($0.001 a second);
`prod ai rmbg ... CLOUD=1` is the cloud backup for video cut-out. Each job prints its estimate and stops above
`CLOUD_MAX=2` dollars. Spending is the owner's call: say the estimate and run a cloud job
only when the owner asked for that work.
`prod ai uipop <project> [THEME=light|dark]` lays phone-screen cards (a notification, an AirDrop-style
pop-up, the copy menu over highlighted text, a folder) over each pushed video at the times in a pushed
`<name>_ui.txt` (`0.5-3 notify App | message`, one card a line; free, CPU): `<name>_ui.mp4`.
`prod ai hdr|panorama|focusstack|cull|retouch|raw <project>` are photo tools (free, CPU): bracketed shots into HDR, a
stitched panorama, a focus stack, a shoot sorted into keep/blurred/duplicates/dark/bright, auto retouching with a
before | after, camera RAW to TIFF and JPEG.
`prod ai proxy|scenes|chromakey|track|composite|restorevideo <project>` are video finishing tools (free, CPU):
proxies, every cut found (list, contact sheet, clips), a green screen taken out (ProRes with transparency), a thing
followed with a picture pinned to it (`BOX=`), layers from `<name>_layers.txt`, old video cleaned;
`prod ai credits <project>` rolls end credits from a pushed `credits.txt`.
`prod ai mix|master|eq|compressor|deesser|audioalign|foley|soundscape|midi <project>` are sound finishing tools
(free, CPU): tracks mixed from `mix.txt` (music ducked under voice), a master (`STYLE=music|podcast|voice`, -1 dBTP),
tone, dynamics, s sounds, recordings lined up (a camera video gets the recorder's sound), sounds laid on a video
from `<name>_foley.txt`, an ambience bed that loops, melodies to and from MIDI.
`prod ai brandguide|moodboard|catalog|brochure|stationery <project>` make brand and print documents (free, CPU):
a brand guideline PDF, a moodboard with its palette, a catalog from `catalog.txt`, a tri-fold brochure from
`brochure.md`, letterhead (PDF and Word), envelope and email signature from `stationery.txt`;
`prod ai packaging|iconset|pattern|signage|grid|contactsheet|restorephoto <project>` make design assets: a box
dieline with artwork (`SIZE=WxDxH` mm), app and web icons, seamless patterns, shop signs at real sizes
(`SIGN=rollup,banner,...`), layout grids and a type scale, contact sheets, old photos restored.
`prod ai keyframe|logomotion|lottie|kinetictext|explainer|character2d <project>` are animation tools (free, CPU):
layers moved by `keyframes.txt` (also as Lottie JSON), logo intros in six styles, Lottie for web and apps, kinetic
typography from `text.txt`, an explainer from `explainer.txt` scenes and a narration, a 2D character moved from
its layer PNGs (idle, wave, nod, talk with a voice, dance).
`prod ai stickman <project> [COLORS=1|PREVIEW=1|WATCH=1|RECORD=1|DRAW=<shot>|ANIMATIC=1|SHEET=1|FILM=1] [INTO=en] [MASTER=1] [HDR=1] [CINEMA=1]` makes a finished clip of a stickman from one pushed `stickman.yaml` (GPU, free),
with a cartoon face (`mood:` calm happy sad angry worried shocked sleepy excited scared confused annoyed smug shy bored love;
`gaze:` camera up down left right me friend third; `face: dots` on the story is the plain one),
drawn as `look: 3d|2.5d|2d` (the same story in any of them; on the story or on a shot):
moves (stand walk run wave cheer shock sit point think talk listen type drink eat give take sleep fall laugh cry dance wai bow clap jump shrug facepalm salute crossed hips kneel yawn show punch kick squat agree refuse look;
own ones as key poses with `moves:`, also in a series), fingers (`hand: open|point|fist|peace|three|four|thumb|together` or 0-5, `fingers: true`),
`effect: fire|smoke|steam|fountain|splash|explosion|sparks|dust|confetti|magic|fireworks` or `{kind: break, thing: vase|glass|plate|egg|heart, at: 1, up: 1}`, `blur: true`,
`RECORD=1` (`record.pdf` to read from; one recording pushed as `take.m4a` is cut into the voices), `WATCH=1` (`watch.txt`: acting, timing, ending; advice only),
`DRAW=<shot>` (sheets to draw on; photos go through `prod ai drawn <project> NAME=wave`, then `drawn: wave` on the shot), `HDR=1`, `CINEMA=1` (for a lab, not a finished DCP),
`prod ai channelkit <project>` (from `channel.yaml`: pictures, texts, steps; the owner opens the accounts),
`INTO=en` (another language: fill in `words.en.yaml`, push, run again), `MASTER=1` (ProRes, sounds apart, 5.1, .srt, press kit), moods,
`hold: phone|money|cup|burger|bag|box|sign|book|key|flower|umbrella|cane|gift|balloon|microphone|trophy`, `fx: exclaim|question|sweat|tears|zzz`, `zoom: <second>`, own sound effects
(`sound: [{at: 1, play: cash}]`), places (street, room, office, cafe, studio; night, dusk, day), cameras, Thai captions (`say`), a `voice` file a shot (the mouth follows what is said; `lips: loud|off`),
two who talk to each other (`talk: [{who: me, text: .., voice: ..}, {who: friend, text: ..}]`: time, mouths, camera and captions follow; `friend:` how the second one looks or what it does),
a crowd (`crowd: 40`, or `{count: 100, as: street|queue|around|grid, groups: [{count: 22, at: 1, color: "#ff8a1f"}]}`; `camera: crowd` sees it from above), a small city or a map (`place: {kind: city}` or `{kind: map, of: thailand|world}`, `camera: above|fly`, `map: {areas: [{name: ภูเก็ต, at: 1, color: "#e23b3b", up: 2, label: "ภูเก็ต"}]}`),
a chart beside the character (`place: {kind: studio}`, `chart: {kind: bars|line|pie, title: .., data: [{label: "2567", value: 462240}]}`) or a number that runs (`number: {to: 392, after: "คนต่อวัน"}`),
in or on a vehicle that drives (`ride: car|taxi|pickup|motorbike|bicycle|tuktuk|bus`, others behind: `traffic: [{kind: taxi, speed: 4}]`, in place street, road or studio),
any camera angle, move, lens, light or technique by name on a shot, a few together (`film: "Close-up · Low Angle · Dolly In · Low Key"`, a list with `at:` and `blend:` for several in one take; `FILM=1` makes library.html, all 300 with pictures in Thai; `cut: j|l` lets a voice run over the cut),
what one sees through their own eyes (`camera: pov` with `friend:` in front, `pov: {hands: [{hold: paper|ticket|phone|money|cup|burger|bowl|box|gift|key|flower|trophy, words: {title, big, sub, lines}}, {at: 2, do: give|take|drink|point|press|wave|open|thumb|wai}], come: 1.2, counter: true, shelf: [fruit, bottle]}`, a plate "POV: .." is `headline:`),
a third one (`third:`, `who: third`), sizes (`body: child|teen|elder|big|tall`), two who touch (`touch: hug|shake|highfive|push`), animals (`pet: dog|cat|rabbit|chicken|buffalo|elephant`),
weather (`place: {kind: street, weather: rain|storm|snow|wind}`), an opening and a closing (`channel: {name, logo}`, `intro: ".."`, `outro: {title, button}`), changes between shots (`transition: fade|slide|wipe|circle|zoom|..`),
voices the owner records (`recorded: true` cleans them; before they exist `PREVIEW=1` writes `record.txt`: what to say into which file),
places also classroom, hospital, market, shop, train, beach, park, road, temple, curve (a road that winds up a hill), kitchen, gym, bank, airport, one who turns into another look in the shot (`morph: suit`, or `{into: {body: elder}, by: melt|sweep}`), `music: {make: ..}` or a pushed song. Run `PREVIEW=1` and look at
`preview.jpg` first; the full render takes about 7 s a frame. Only shots whose picture changed are made again. The format is in the README of `operations/production`.
A channel's people, clothes and places are a series: `prod series` (list), `show <name>`, `get <name>`, `put <file.yaml>`;
a story starts with `series: kan` and `cast: [ton, fah]` and uses the names (`who: fah`, `outfit: gym`, `place: ton_room`,
`episode: {number, title, happened}`). The usual way: `COLORS=1` (colours and moods
of the whole story, and its places; no voices needed), `PREVIEW=1` (looks), `ANIMATIC=1` (all of it as a draft with sound in
about a minute, for the pace), then the full clip. Read `continuity.txt` each time: what does not fit from shot to shot.

`prod ai photostory <project> [PREVIEW=1]` makes a finished documentary or mystery clip from one pushed `photostory.yaml`
(GPU, free): `style: documentary|mystery`, and for each shot `picture:` (words, drawn by SDXL) or `file:` (a pushed photo), `move`,
`say` (Thai captions), `voice`; music is made to fit. `PREVIEW=1` draws the pictures and stops: look at `preview.jpg`, set `pick:` or
change the words, then run it in full (the pictures are kept). A true story needs real photos; say so when pictures are AI (`label:`).
`prod ai anime <project> [LAYERS=0]` puts an anime shot together from parts named in a pushed `anime.yaml` (cels with
their drawings and colour swaps, effects, light and colour, a time sheet, a camera with depth; free, CPU): a video a
shot, and each part as a file (`cels/`, transparent `layers/`, `.psd`, `.cube`, XDTS, a timeline). Change one part and
run it again: only the shots that use it are made again; `anime.json` lists every part. A shot with `sound: voice.wav` moves the
mouth by its loudness, or by the words (`talk: words`), and blinks (`talk`, `blink`). One drawing
bends at its `joints` (`bend`, or `motion: x.bvh`) and changes its `face` (12 moods, or brows, eyes, mouth, gaze, blush, tears,
sweat one by one, over time); every number is in `acting/<shot>/<layer>.csv` to edit and push back. What is not drawn needs a new drawing.
`prod ai brief|storyboard|shotlist <project>` are pre-production (offline language model on the GPU, or a pushed
`shots.csv` on the CPU): a creative brief and prod plan from `brief.txt`, storyboard pages and a shoot-day call
sheet from `script.txt`; `prod ai optimize|variants|abtest|brandcheck|a11y|roi <project>` check and follow up
(free, CPU): web-sized files, versions to test and the statistically sound winner, brand and accessibility
checks, profit and baht per hour of a project.
`prod ai sculpt <project>` (skin, scales, bark, stone, cloth, fur and strokes from `sculpt.yaml`; first run makes `<name>_guide.jpg`) and `prod ai facerig <project>` (a face that blinks, smiles and says a pushed sound; not tried with bones) work on 3D models.
`prod ai optimize3d|lod|retopo|uv|material|light3d|product3d|physics|export3d|texture <project>` are 3D tools on
Blender (headless, Cycles on the GPU): lighter models with Draco, levels of detail for game engines, clean quads
with colours baked, UVs, material presets, lighting set-ups, product shots and a turntable on a seamless
backdrop, a drop simulation video, format conversion, and a seamless PBR material from a photo.
`prod ai scene <project> [PASSES=still|all|0] [USD=0]` puts a 3D scene together from parts named in a pushed
`scene.yaml` (assets, lights, shots with a camera and moves; free, on the GPU): a picture or video a shot, and each part
as a file to edit (`.blend`, USD, multilayer EXR, a timeline). Change one part and run it again: only the shots that
use it are made again; `scene.json` lists every part and what uses it. An asset can be cloth that moves (`shape: cloth`)
or wear it, have `hair:`, and take a person's movement (`motion: x.bvh`); `UNREAL=1` packs the scene for Unreal Engine 5.
`prod ai mocap <project> [PEOPLE=1-4] [CAMERA=moving] [HANDS=1] [FACE=1]` reads how people in a video move into such
`.bvh` files, one a person (free, CPU; whole body in the picture), fingers and a face table (`_face.csv`, for `prod ai anime`
too) if asked, with `<name>_mocap.mp4` to check it; `PARTS=arms,head` and `GAIN='arms=1.2'` tune parts of the `_raw.bvh` again without the video.
`prod ai ebook|magazine|worksheet <project>` are publishing and teaching (free, CPU): an EPUB, a print PDF and a
store cover from `book.md`, an A4 magazine with print-shop files from `magazine.md`, a worksheet and its answer
key from `worksheet.txt`; `prod ai chart <project>` makes charts (PNG, SVG) in the brand look from `.csv` files
and a `dashboard.html` with number tiles from `kpi.txt`.
`prod ai tokens|wireframe|prototype|htmlad|story|arview <project>` are web, UI/UX and interactive (free, CPU):
design tokens and a style guide from the brand kit, grey wireframes with a clickable prototype from
`wireframe.txt`, a prototype from screen pictures and `flow.txt`, HTML5 banner ads in the standard sizes
(clickTag, under 150 KB), an interactive story from `story.txt`, and AR pages for 3D models.
`prod ai web3d <project>` makes an interactive 3D web page per model (Three.js, GSAP; free, CPU): drag to turn, the camera
moves as the reader scrolls the sections of `web3d.txt` (`# heading`, text, `view: front` or `40,15,1.6`), and a clip of it.
`prod ai config3d|webmotion|playable|dataclip <project>` (free, CPU) are a 3D page where the visitor picks colours
and parts (`config3d.txt`; React Three Fiber, Drei), a landing page that moves with the scroll (`webmotion.txt`; GSAP),
a product game in one HTML file for playable ads (`KIND=catch|match`; PixiJS), and each `.csv` as a moving chart clip
(bar, line, race; Remotion, free for companies of up to 3 people).
`prod ai charsheet|comicpage|floorplan <project>` are illustration, comics and architecture (free, CPU): a
character reference sheet, printed comic or manga pages with Thai bubbles from the webtoon script with `page:`
lines, and a coloured floor plan with names, areas, legend, north arrow and scale bar from `rooms.txt`.
`prod ai feed <project> [ADS=1]` makes many versions of one design (posts, stories, banners, HTML5 ads) from a `feed.csv`,
one row per version: picture, headline, price, button, size, style, colour, link.
`prod ai menu <project> [THEME=light|dark]` makes a restaurant or cafe menu from a pushed `menu.txt` (`section ...`,
`- name | price | description ★`, `note:`; free, CPU): A4 with the print-shop files, 4:5 posts and 9:16 stories.
`prod ai infographic <project> [ASPECT=4:5|9:16|1:1|A4]` makes an infographic from each pushed `.txt` outline (`#` title,
`stat 80% | label`, `step`, `bar title | label number ...`, `check`, `source:`; free, CPU), in the brand look.
`prod ai namecard <project> [STYLE=color|white]` makes business cards from a pushed `namecard.txt` (`name: ...`,
`role`, `phone`, `email`, `line`, `web`, `address`; `---` between people; free, CPU): front and back in the brand look,
with prod print's CMYK PDF and TIFF for the print shop.
`prod ai sticker <project> [OUTLINE=8] [TEXT=bottom|top]` makes a sticker pack from pushed character pictures and
`stickers.txt` (`01.png: สวัสดี`): cut out, a white die-cut edge, Thai words; `line_stickers.zip` for LINE Creators
Market (370x320, main, tab), plus Telegram and WhatsApp sets.
`prod ai webtoon <project> [FONT=mali|itim|sarabun]` makes a vertical comic strip from the pushed panels and a
script `.txt` (a panel's picture name, then `say tl: ...`, `think`, `shout`, `box`, `sfx`; free, CPU): Thai bubbles,
cut into Webtoon pieces, a 1080 thumbnail and an `.html` to read it.
`prod ai slides <project> [ASPECT=16:9|4:3|1:1|4:5] [THEME=light|dark]` makes a deck from each pushed `.md` outline
(`---` between slides; `#` cover, `##` with points, a picture, a number, `>` a quote; free, CPU): an editable
`<name>.pptx`, a `.pdf` and a picture a slide, in the brand look.
`prod ai mograph <project> [ASPECT=9:16] [TITLE='..|..'] [PRICE='new|old'] [CTA=..]` makes motion graphics from a
pushed `mograph.txt` (one scene a line: title, words, number, price, lower, cta, logo; free, CPU), on a gradient or
over each pushed picture or video: `mograph.mp4` and a transparent `mograph_alpha.mov` for Final Cut Pro.
`prod ai voiceover <project> [START=0.5] [MIX=replace|over]` reads a pushed `<name>_vo.txt` aloud in Thai
(prod tts) and lays it over the video, held on its last frame when the voice is longer: `<name>_vo.mp4`.
`prod ai stable <project> [SMOOTH=30]` steadies shaky handheld video (free, on the CPU):
`<name>_stable.mp4` and a before | after `<name>_compare.mp4`.
`prod ai grade <project> [LUT=film|teal-orange|..|<name>] [MATCH=ref.jpg|first] [STRENGTH=0.6]`
puts one colour look over the pushed clips and pictures, or matches their colours to a reference
(`<name>_graded`, a `.cube` for Final Cut Pro, `grade.jpg` before | after); `prod lut add <file.cube>`
keeps LUTs in a library on WSL.
`prod ai dub <project> [TO=en|ja|th|..] [MIX=replace|over]` dubs the pushed videos into another
language in the speaker's own voice over the original music (`<name>_<TO>.mp4`, `.srt`, `.txt`
to check); an edited `<name>_<TO>.srt` pushed back is used instead of a new translation.
`prod tts <project> <script.txt> [VOICE=name]` makes a Thai voice-over (.wav, .mp3,
.srt); `prod voice <name> <sample> 'exact words'` copies a voice from 3-12 s of speech.
`prod print <project> [SIZE=A3|card|600x900mm] [PAPER=coated|uncoated] [MARKS=0]` makes files for a
print shop from the pushed pictures or PDFs: CMYK `<name>_print.pdf` with 3 mm bleed and crop marks,
a CMYK `.tif`, `<name>_proof.jpg` (screen | paper | colour shift, cut line and safe area) and
`print.txt` (sharpness, colour check, a line in Thai to send to the shop).
`prod social <project> [TITLE='...']` makes 9:16, 1:1, 4:5 and 16:9 versions
with the brand logo (`prod brand <name> logo.png [font.ttf]` sets up a kit).
A job named `<project>/<shot>` gets a new version folder per run (v001,
v002 ...; `prod versions`); `prod pull acme/poster` takes the latest and
`prod share acme/poster --compare prev` compares it with the one before.
`prod resume [job]` continues a stopped `.blend` animation from the last
finished frame; the failure alert gives the exact command.
Every job is scored by itself when it ends (0-100: sharpness, loudness, qc, and offline AI for
how good it looks and whether it follows the prompt or script; `SCORE=0` skips it).
`prod score [job]` shows it, `prod score report [--days N]` per tool, `prod score rate <job>
<1-5>` keeps the owner's own score beside the AI's, `prod score posts` shows how published
posts did against earlier ones.
Every job uploads to the private R2 bucket `art-renders`. After merging a prod change,
`prod update` installs main's tools on WSL and this Mac where they differ (old copies
kept); `prod check` only shows what differs; `prod rights <job|project>` lists the models and licences a job used (! where commercial use may not
be allowed, as the Thai voice model), its music credits and what to confirm before delivery;
`prod report <project> [--days 30] [--cost]` writes a client report in Thai (one HTML page: the work made with pictures and
scores, how the posts did; `--cost` adds the internal cost, not for the client) to `~/Production/reports/<project>/`;
`prod route [<task>]` shows which models an AI task can use and names one (asked of the central AI Gateway;
starts nothing); paid cloud jobs ask it too and need `PRIVACY=internal` or `public`.
`prod cost [--days 30] [project]` shows what the jobs cost per project (power while they ran and paid
cloud tools, in baht; estimates); `prod project add|set|list|show` keeps each client job's record (client, due date,
price, status; `show` adds its jobs, cost, shares, approvals and posts), `prod audit [--days 30]` lists what
was shared, approved, posted, deleted or changed, `prod models [--unused 60]` the models with their licences
and the space they take; `prod qa <job|project>` checks a job before delivery (automated, AI-assisted,
the client's approval: READY, NEEDS A LOOK or BLOCKED); `prod presence` lists every profile and page of the owner with a score and what is missing
(`show`, `find <profile>` for where a missing item can come from, `check` to read the public pages again; never posts); it also knows every brand and product, whose each account is
(`own`), what should link to what (`map <brand>`, `graph`, `links`), places not used yet (`opps`), the work to do and its
tasks (`gaps`, `task`) and the numbers (`metrics`); a WSL timer looks again every morning and tells only what is new; `prod insights` shows which platform, day, time and
tool did best in the posts; `prod deliver <job|project>` zips the hand-over package (finals, editable
sources, licences, QA, a note) into `~/Production/deliveries/`; `prod jobstats` gives machine minutes and cost per
tool, `prod project stats` baht per hour of your time per type of work (`hours=` and `kind=` on a project); `prod bench [AI=1]` runs the same made-up work through 7 tools
and 2 factories, scores it and names any case that got worse or slower than last time (run it after a tool
change; `prod bench history`); `prod selftest` runs the quick tools
on small made-up files and checks the GPU libraries (about 2 min, ok or FAIL each).
`prod tools [--json] [words]` lists every tool: what it does, its command, what it takes and makes,
GPU, CPU or paid cloud (MCP `prod_tools`); read it before planning a production job.
`prod factory list` shows recipes that chain tools into finished work (short: a long talk into clips
ready to post; repurpose: plus article, newsletter, thumbnails; podcast; ad: product photos into
posts, stories and moving clips with the price and button; videoad: product photos into 9:16 video
ads with a card and music; promo: all of them joined into one ad with intro and outro; demo: a screen recording of software
into a finished demo with zooms, cards, captions and thumbnails; graphic: a set of pictures into
posts and stories in one colour look; poster: print-ready A3 posters with the print-shop files and a
framed preview; shop: an online shop's white main picture, scenes and banners; brand: a logo into vector
files, mockups, a brand guideline, app and web icons and a logo intro; photoshoot: a shoot retouched, web copies,
a contact sheet and a cull report; restaurant: food photos retouched, the menu (print, posts, stories) and dish posts;
event: posts, stories, an A3 poster, a roll-up and an A-frame sign from a key picture; youtube: a long video
with studio sound, pauses cut, subtitles to upload, thumbnails, title, description and chapters; localization: a video
dubbed into another language in the speaker's voice, subtitles and post text in it; musicvideo: clips and pictures
in one colour look cut to a pushed song's beat; printable: artwork into a digital-download pack to sell; motionad: product photos into 9:16 ads with motion
graphics: headline, struck price, button, logo; gameasset: a picture of a character into a rigged, animated 3D model
for game engines; campaign: ad posts, stories, banners and HTML5 display ads; 3dproduct: a product photo into a 3D
model, studio shots and an AR page; realestate: a property listing set; kits run tools on the whole project:
course, presentation, uiux, corporate, comic); `prod factory <name>
<project>` runs one as a job (MCP `prod_factories`). A new factory needs no code: write it as a recipe
file (YAML, README "Your own recipes") and `prod recipe add <file.yaml>` checks it and keeps it on WSL.
How-to, tools and example jobs: `platform-infra-kit` repo, `operations/production/README.md`.
Clothes on `character:` or `friend:`: `outfit:` (casual hoodie office suit student schoolgirl doctor chef rider pajamas sport
party) or `top bottom shoes hair wear extra`, each `{kind, color}` too; `outfit:` on a shot changes them there (names: README).
