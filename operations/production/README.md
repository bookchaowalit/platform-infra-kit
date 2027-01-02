---
title: Media production pipeline (WSL render box, Mac review)
status: evidence
tags: [operations, production, media]
updated: 2026-12-07
---

# Media production pipeline

Heavy media work (3D renders, video edits, photo batches) runs headless on WSL
(`msi-desktop-wsl-ubuntu`, RTX 3050 6 GB). Results upload to the private R2
bucket `art-renders` and are pulled to the Mac mini for review and finishing in
Final Cut Pro, Pixelmator Pro, QuickTime or Preview. This folder is the source
of truth for the scripts; a Thai user guide is installed at `~/art/README.md`
on WSL.

## Layout on WSL

| Path | Contents |
|---|---|
| `~/art/inbox/<project>/` | source files sent from the Mac (`prod push`) |
| `~/art/scenes/` | Blender scene files sent with `prod run <scene.blend>` |
| `~/art/scripts/` | job scripts: `.py` = Blender, `.sh` = shell job |
| `~/art/scripts/examples/` | copies of [`examples/`](examples/) |
| `~/art/renders/<project>/<shot>/v001/` | output of a versioned job `<project>/<shot>`, plus `_job.log` (and `_script.*` for `.py`/`.sh`) and `HOWTO.md` |
| `~/art/renders/<YYYY-MM-DD>/<job>/` | output of a job with a plain name, same contents |
| `~/art/music/` | music library: tracks and `library.json` (`prod music`) |
| `~/.local/share/prod/acestep/` | ACE-Step 1.5 source and its own venv (`prod compose`) |
| `~/.local/share/prod/moss-sfx/` | MOSS-SoundEffect source (`src/`) and its own venv (`prod sfx`) |
| `~/art/scores/` | `scores.jsonl` (every score run) and `ratings.jsonl` (the owner's own scores) (`prod score`) |
| `~/.local/share/prod/sd-scripts/` | kohya-ss sd-scripts and its own venv (`prod lora`) |
| `~/.local/share/prod/unirig/` | UniRig and its own venv (`prod rig`) |
| `~/art/loras/<name>/` | LoRAs: `lora.safetensors` and `info.json`, from `prod lora` (SDXL) or `prod ai lora` (FLUX) |
| `~/art/characters/` | the character library ([CHARACTERS.md](CHARACTERS.md)): `library.db`, `records/`, `files/`, `page/`, `export/` |
| `~/art/series/<name>/` | a series for `prod ai stickman`: `series.yaml`, `history/`, `episodes.json` (`prod series`) |
| `~/art/footage/` | footage/B-roll library: clips, `library.json`, `_index/` (fingerprints), `_thumbs/` (`prod footage`) |

## Commands

On the Mac ([`mac/prod`](mac/prod), installed to `~/.local/bin/prod`; transfers
over SSH alias `wsl`, no cloud keys on the Mac):

```bash
prod push <project> <files...>      # send sources to ~/art/inbox/<project>/
prod tether <project> [KEY=VALUE...] # tether a USB camera on the Mac, auto-push each shot to ~/art/inbox/<project>/
prod run <job> <job-name> [KEY=VALUE...] [--first|--night|--at HH:MM]
                                    # copy a .blend, .py or .sh job to WSL and run it detached
prod versions [project[/shot]]      # projects, shots and versions on WSL
prod check                          # do the tools on WSL and this Mac match main? (changes nothing)
prod update                         # install main's tools on WSL and this Mac where they differ
prod selftest                       # do the quick tools still work? (made-up files, about 2 min)
prod bench [AI=1]                   # is the work as good and as fast as last time? (see below)
prod cost [--days 30] [project]     # what the jobs cost per project: power and cloud (see below)
prod route [<task>]                 # which model a task should use, from the central AI Gateway
prod rights <job|project>           # the models, licences and music a job used (see below)
prod status                         # running and uploading jobs (frames, samples), the queue in start order, scheduled jobs
prod log <job-name>                 # job log so far
prod howto [job|tool|--list]        # how to do the job by hand in an app (Thai; HOWTO.md)
prod cancel <job-name>              # stop a waiting, scheduled or running job
prod first <job-name>               # move a waiting or scheduled job to the front of the queue
prod resume [job]                   # continue a stopped .blend frame range (default: latest)
prod ai <subs|upscale|rmbg|denoise|loudness|studio|smooth|vupscale|clips|reframe|thumb|music|captions|jumpcut|broll|face|stems|text|assemble|multicam|eyes|edit|product|i2v|lipsync|lora|talk|sfx|stable|dub|grade|lineart|manga> <project> [job-name] [KEY=VALUE...]
                                    # AI, audio or video tool over ~/art/inbox/<project> (see below)
prod tts <project> <script.txt>... [VOICE=name] [MOOD='warm'] [KEY=VALUE...]
                                    # Thai voice-over from text (see below)
prod gen <project> 'prompt' [KEY=VALUE...]
                                    # new pictures from a text prompt, Thai or English (see below)
prod video <project> 'prompt' [KEY=VALUE...]
                                    # short video clips from a text prompt (see below)
prod sketch <project> 'prompt' [KEY=VALUE...]
                                    # a finished picture from each pushed drawing (see below)
prod animate <project> [job-name] [KEY=VALUE...]
                                    # MP4, GIF and sprite sheet from numbered drawings (see below)
prod model3d <project> [job-name] [KEY=VALUE...]
                                    # a 3D model from a picture of an object (see below)
prod rig <project> [job-name] [KEY=VALUE...]
                                    # bones in a 3D model and a looping motion (see below)
prod layout <project> [job-name] [KEY=VALUE...]
                                    # posters, posts, banners, carousels with Thai text (see below)
prod motion <project> [job-name] [KEY=VALUE...]
                                    # still pictures made to move: 3D camera or AI (see below)
prod mockup <project> [job-name] [KEY=VALUE...]
                                    # designs shown on a shirt, mug, frame, phone ... (see below)
prod vector <project> [job-name] [KEY=VALUE...]
                                    # logos and line art as SVG, PDF, EPS (see below)
prod voice [<name> <sample> ['what it says']]
                                    # list voices, or make one from a 3-12 s recording
prod burn <project> <edited.srt|.vtt>... [KEY=VALUE...]
                                    # check edited subtitles, then burn them in (see below)
prod textcut <project> <name>_text.txt... [KEY=VALUE...]
                                    # cut a video to match its edited text (see below)
prod print <project> [job-name] [SIZE=A4] [KEY=VALUE...]
                                    # print-ready CMYK PDF and TIFF with bleed and crop marks (see below)
prod social <project> [job-name] [KEY=VALUE...]
                                    # social formats with logo and title (see below)
prod brand [<name> [logo.png] [font.ttf] [KEY=VALUE...]]
                                    # list or set up a brand kit
prod music [add <audio>... [TAGS=a,b] [SOURCE='..'] | find <words> | tag <name> .. | rm <name> | retag]
                                    # the music library (see "Background music")
prod compose <project> 'prompt' [lyrics.txt] [KEY=VALUE...]
                                    # new music from a description (see "New music (compose)")
prod sfx <project> 'prompt' [KEY=VALUE...]
                                    # sound effects from words, free (see "Sound effects")
prod lora <project> NAME=<name> [KEY=VALUE...]
                                    # teach SDXL a product or look, free (see "Teaching the picture model")
prod character [list|show|new|edit|draft|make|check|tasks|review|export|page|help]   # the character library: CHARACTERS.md
prod series [show <name> | put <file.yaml> | get <name>]   # people, places and episodes for prod ai stickman
prod footage [add <files>... [TAGS=..] [SOURCE=..] | find <words> [--show] | use <name@a-b>... <project> | tag | rm | reindex]
                                    # the footage/B-roll library (see "Footage library")
prod lut [add <file.cube>...]       # the built-in colour looks and the LUT library (see "Colour grading")
prod share [job] [hours] [--compare <older job>|prev|v001] [--title T]
                                    # expiring review link for a client (clipboard),
                                    # with a comment form and approve / request changes
                                    # (--no-comments: neither)
prod comments [job|--list]          # comments and approval status of a shared job
                                    # (default: latest share)
prod gallery [hours]                # private page of every job and version, opens in Chrome (see below)
prod storage                        # space used on WSL, in R2 and on the Mac
prod clean [frames|local|inbox|versions|mac] [--days N] [--keep N] [--yes]
                                    # list what can go; deletes only with --yes (see below)
prod restore <job>                  # copy a cleaned job (or its frames) back to WSL from R2
prod polish <project>[/<shot>[/vNNN]] # Gemini (agy, this Mac) rewrites the Thai post text of a posttext
                                    # job; numbers, links, hashtags, @names kept; new version
prod post <project|social job> [--to ig,tiktok,fb,yt] [--caption TEXT|--caption-file FILE|--posttext JOB]
          [--title TEXT] [--thumb N] [--at 'YYYY-MM-DD HH:MM'|--now] [--private] [--ai] [--file STEM]
          [--carousel A,B,...|all] [--story] [--channel NAME] [--yes]
                                    # post a social job; asks first (see below)
prod qc <project|job> [--to ig,fb,yt,tt] [--safe] [--fresh]
                                    # check files against each platform before posting
prod score [job] [--no-ai] [--fresh] # 0-100 score for a job's work (every job gets one by itself)
prod score report [--days N] [--json]  # scores per tool, weakest jobs, AI vs your own scores
prod score rate <job> <1-5> [--file NAME] [--note TEXT]
prod score posts [--days N]        # how each post did at 2 days old vs your earlier posts (0-100, 50 = usual)
                                    # your own score, kept next to the AI's
prod post channels|list [--days N]|cancel <post-id>
prod post stats [--days N] [<post-id>]  # views, likes, comments of published posts
prod post channel NAME [PROJECT...] # accounts of its own for a series; its projects post only there
prod post auth meta|youtube|tiktok [--channel NAME]  # connect an account (the owner, once)
prod studio                         # one page: posts, ads, sales and results (see below)
prod ls [n]                         # latest jobs
prod pull [job]                     # copy output to ~/Production/<same path> (default: latest)
prod relink [folder]                # point a pulled job's timelines at its timeline/media again after it moved (pull does it)
prod handoff [job] [--zip]          # a clean folder for a client or another editor: files, timelines, README (Finder)
```

On WSL ([`wsl/`](wsl/), installed to `~/.local/bin/`):

- `prod-run <job> <job-name> [KEY=VALUE...] [--detach]` (alias `art-render`):
  `.blend` renders the scene file (see below); `.py` runs in Blender headless
  on the GPU with the output folder as the last argument; `.sh` runs with
  `$1`/`PROD_OUT` = output folder, `PROD_INBOX`, `PROD_ROOT`. `KEY=VALUE`
  settings (upper-case names) are exported to the job. `--detach` runs it as
  systemd user unit `prod-<job-name>` with log identifier `prod-<job-name>`
  (`journalctl --user -t prod-<job-name>`; the unit name misses lines from
  short-lived commands). Afterwards it calls `art-upload`.
- `prod-install [--yes] [--mac -] [--print-mac]`: compares the installed
  tools with `origin/main` of the platform-infra-kit clone (fetched first;
  work in progress in the clone never counts) and lists what differs or is
  missing; `--yes` installs those files as the Install section below does,
  keeping the old copies in `~/.local/state/prod/install-backup-<time>/`, runs
  `systemctl --user daemon-reload` when a unit changed, and says when
  `ai-setup` changed (it does not run it: that installs models). `--mac -`
  also compares the Mac's `prod` read on stdin; `--print-mac` prints main's
  `mac/prod`. `prod check` and `prod update` on the Mac call it. Tests
  (`*_test.py`) stay in the repository. Exit 1 when something differs.
- `blend_render.py`, installed to `~/.local/share/prod/`: the Blender side of
  `.blend` jobs; logs a `PROGRESS` line (frame, samples, time left) every 5 s.
- `prod-share <YYYY-MM-DD/job> [--hours N] [--compare <older job>] [--title T]`:
  review page in R2 (see below); prints its link. `--no-comments` leaves out
  the comment form and the approve / request-changes choice.
- `prod-comments [<job>]`, `--list`, `--poll`: prints a shared job's comments
  and approval status and saves them as `_comments.txt` in the job folder; the
  user timer `prod-comments.timer` runs `--poll` every 5 min and sends new
  comments and decisions to the phone.
- `prod-storage`, `clean`, `--check`, `--in-r2 <job>`, `--restore <job>`:
  storage report and cleanup (see below); `prod-storage.timer` runs
  `--check` daily at 09:00.
- `prod-post <job>`, `auth`, `channels`, `list`, `cancel`, `--tick`: posts a
  social job straight to the Instagram, Facebook, YouTube and TikTok APIs (see
  below); `prod-post.timer` runs `--tick` every minute to send scheduled posts.
- `prod-ai <subs|upscale|rmbg|denoise|loudness|studio|tts|smooth|vupscale|clips|reframe|thumb|music|captions|jumpcut|broll|face|stems|text|assemble|multicam|eyes|gen> <file|folder> <out>`:
  AI, audio and video tools (see below), `prod-ai voice <sample> <folder>` makes a voice,
  usually started as job `~/.local/share/prod/jobs/ai.sh` (`TOOL=`, `PROJECT=`).
  `ai-setup` installs or updates them; `ai-setup --check` shows versions and GPU.
  `prod-ai burn <folder> <out>` burns edited subtitles into their videos;
  `prod-ai subcheck <file>` checks an edited `.srt`/`.vtt` without a job;
  `prod-ai textcut <folder> <out>` cuts videos to match their edited text
  (`TEXTFILES=`) and `prod-ai textcheck <file>` checks one without a job.
- `prod-brand [<name> [KEY=VALUE...]]`: lists brand kits or writes a kit's
  `brand.env` (trims the logo's transparent border, reads the font family).
- `prod-music [add|find|tag|rm|retag ...]`: the music library in `~/art/music/`
  (runs `prod-ai musiclib`, so it uses the AI venv for CLAP).
- `prod-footage [add|find|use|tag|rm|reindex|index ...]`: the footage library in
  `~/art/footage/` (runs `prod-ai footagelib`); `add` and `reindex` queue
  `jobs/footage.sh` as the job `footage/index`.
- `prod-versions [<project>[/<shot>]]`, `--latest [n]`, `--resolve <job>`: lists
  projects, shots and versions; the Mac's `ls`, `pull` and `share` use it.
- `prod-status`: running and uploading jobs, then waiting ones in the order
  they will start (`next #1`, `first`), then scheduled ones with their start,
  from `~/.cache/prod/state/` (left-over entries of killed jobs are dropped).
- `prod-notify "<message>"`: phone alert, called by `prod-run` when a job ends
  (`done: <job> (<s>, <n> files)` or `FAILED: <job> ...`). Channel in
  `~/.config/prod/notify.env` (0600): `NTFY_URL=https://ntfy.sh/<secret topic>`
  (ntfy app) and/or `TELEGRAM_BOT_TOKEN` + `TELEGRAM_CHAT_ID`. Without the file
  it does nothing.

Jobs take turns on the GPU: `prod-run` holds `~/.cache/prod/gpu.lock` while it
renders and releases it before the upload, so a second job waits (`prod status`
shows `waiting`) instead of sharing the 6 GB card. A name already waiting or
running is refused. A job cancelled while waiting leaves no folder.

### Queue order, night jobs and start times

Waiting jobs start in order: jobs started with `--first` before the others,
then the oldest. A running job is never stopped; a `--first` job takes the GPU
when the running one ends. Every command that queues a job (`prod run`, `ai`,
`burn`, `tts`, `social`, `resume`) takes these options after its other
arguments:

```bash
prod run scene.blend acme/hero FRAMES=all --night   # heavy render: start at night only
prod ai vupscale clip --at 22:30                    # start at 22:30 or later
prod ai subs talk --first                           # jump the queue
prod first acme/hero                                # move a queued job to the front now
```

- `--night` waits until the night window, 01:00-07:00 by default. Set another
  one with `NIGHT=HH:MM-HH:MM` in `~/.config/prod/queue.env` on WSL (it may
  pass midnight, e.g. `NIGHT=23:00-06:00`). A night job starts only inside the
  window; one that has not started when the window closes waits for the next
  night. Once started, it runs to the end.
- `--at HH:MM` starts at that time or later: today, or tomorrow if the time
  has passed. The time is worked out when the job is queued.
- Until then `prod status` shows the job as `scheduled` with its start, and
  `prod cancel` drops it (no folder is left). `prod first <job-name>`
  (`prod-run --bump` on WSL) puts a waiting or scheduled job at the front and
  drops its night or time limit.
- A job name that is already waiting, scheduled or running is refused with
  "job <name> is already queued or running" (also for `prod resume`); once
  that job ends the same name starts the next version.
- Alerts sent inside the night window are quiet: ntfy priority low, Telegram
  without sound. They are still on the phone in the morning.
- How it works: each waiting job polls every 3 s and takes
  `~/.cache/prod/gpu.lock` only when it is ready and no ready job is ahead of it
  (state files hold `prio`, `queued` and `when`). `prod first` leaves
  `~/.cache/prod/queue/<job>.first` for the job to pick up.
- `art-upload <folder>`: copies a folder under `~/art/renders` to
  `r2art:art-renders/<same path>` (copy only). Keys come from
  `~/.config/rclone/r2art.env` (0600, token `wsl-art-renders-rw`, Object Read &
  Write on `art-renders` only); without it the upload is skipped and the
  output stays local.

## Tethered capture (camera)

`prod tether <project>` drives a USB camera attached to the **Mac** with
[gphoto2](http://gphoto.org/) (`brew install gphoto2`) and, every time you press
the shutter, downloads the shot to `~/Production/tether/<project>/` and pushes it
to `~/art/inbox/<project>/` on WSL - ready for `prod ai`, `prod social`, etc.
Runs in the foreground; press Ctrl-C to stop.

```bash
prod tether shoot1          # shoot; each frame lands in inbox/shoot1 (RAW/JPEG as set on the camera)
```

- Image quality (RAW/JPEG) is whatever the camera is set to; RAW is saved as the
  camera's own file (e.g. Canon `.CR3`).
- Originals also stay on the memory card by default; `KEEP=0` clears each shot
  from the card after it downloads.
- First connect: power the camera on, set it to allow a PC/remote connection, and
  close Canon EOS Utility if it is open (it holds the USB device).
- Tested target: Canon EOS R50 (works with libgphoto2 2.5.31+; shoot one test
  frame to confirm before a real session).

## Tools on WSL

| Work | Tools |
|---|---|
| 3D | Blender 5.2.5 LTS in `~/.local/opt/` (Cycles on OptiX, see below; CUDA when OptiX is not set up) |
| Video | ffmpeg 8.0.1 (apt; `h264_nvenc`, `hevc_nvenc`, `av1_nvenc`, libharfbuzz for Thai text), melt (MLT), Blender VSE |
| Photo | ImageMagick 7, libvips, darktable-cli (RAW), Inkscape |
| Audio | sox, ffmpeg `loudnorm` |
| Delivery | cwebp, optipng, pngquant, jpegoptim, exiftool, mediainfo |
| Fonts | Noto (incl. Noto Sans Thai, CJK), TLWG. ffmpeg `drawtext` takes one font file without fallback: use a font with Thai and Latin (for example `Waree`) for mixed titles |

## Which tool does what (prod tools)

`prod tools` lists every production tool in one place: what it does, the
command to run from the Mac, what it takes and makes, whether it waits for the
GPU, runs on the CPU or is a paid cloud step (with the price), and, from the
howto guides, its Thai name and settings. Words narrow it (`prod tools
subtitles`, `prod tools cloud`); `--json` gives the same for AI agents, and the
`prod` MCP server has it as `prod_tools`, so an agent can plan a job from it
instead of reading the code.

The list is `wsl/prod_tools.py` (`CAPS`). `prod_tools_test.py` fails when a
`prod ai` tool, a top-level tool command or a howto guide has no entry, or when
an entry says CPU or cloud for a tool the Mac script sends to the GPU queue:
add the line when you add a tool.

## Finished work from a recipe (prod factory)

A factory chains prod tools into a finished piece in one job, so neither you
nor an agent has to run and hand over each step. `prod factory list` shows the
recipes; `prod factory <name> <project>` runs one (`--first`, `--night` as for
any job):

| Factory | Steps | Makes |
|---|---|---|
| `short` | studio, clips (no burned subtitles), jumpcut, captions, posttext | 9:16 clips ready to post, with post text |
| `repurpose` | article and thumb on the whole video, then the `short` steps | clips, a blog article, a newsletter, thumbnails |
| `podcast` | studio at -16 LUFS, subs, article | the cleaned episode, subtitles, show notes |
| `youtube` | studio, jumpcut, subs (side: SRT and VTT to upload, not burned in), thumb, posttext (heard from the cut video, so the chapters are timed on it) | from a long talking video: a YouTube-ready edit with subtitles, thumbnails, title, description and chapters |
| `localization` | dub (`DUB_TO=en`: the speaker's own voice over the original music), posttext (written in that language) | from a video (a recording alone: `prod ai dub`): a dubbed version with subtitles and post text in the other language |
| `musicvideo` | grade (matched to the first shot, two shots at least; `GRADE_LUT=film GRADE_MATCH=` for one look on every shot), beatcut (gathers every clip and picture, cut to the pushed song's beat), posttext | from clips, pictures and a song: one video cut on the beat |
| `shop` | rmbg (the cut-out, and the product alone on white, centred, 1:1), product (new scenes), layout (square and 4:5 banners with name and price), posttext | from product photos: an online shop's main picture (`<name>_bg.jpg`), scene pictures, listing banners, post text |
| `printable` | upscale (4x), print (A4 CMYK PDF and TIFF, a proof), mockup (frame, canvas), layout (square and 4:5 listing pictures), posttext | from artwork: a digital-download pack to sell on Etsy and the like: the big PNG a buyer downloads, the print file, wall mockups, listing pictures, post text |
| `gameasset` | model3d (`.glb`, `.usdz`, `.stl`, a turntable), rig (side: bones and looping moves, `RIG_MOVE=idle,walk`: `.fbx` and `.glb` each, a video each, the skeleton) | from a picture of a character or object: a game-ready 3D asset for Unity, Unreal, Godot or Blender; at most 5 pictures (about 3 min a model, 3 more a move); `MODEL3D_ENGINE=hunyuan` for a cleaner shape (its licence leaves out the EU, UK and South Korea) |
| `brand` | vector (SVG, PDF, EPS), mockup (white and black t-shirt, tote, mug, frame, phone), brandguide, iconset, logomotion (pop) | from a logo: vector files, the logo shown on things, a brand guideline PDF, app and web icons and a logo intro: a client's brand package |
| `photoshoot` | cull (side: the report only, nothing removed), retouch (with a before \| after), optimize (web WebP and JPEG), contactsheet | from a shoot's photos: everything to deliver, and a contact sheet for the client to pick from |
| `restaurant` | retouch, menu (side, when a `menu.txt` is pushed: A4 with print files, posts, stories), layout (post and story of each dish, `TITLE` needed) | from food photos and a menu: a restaurant's print and social set |
| `event` | layout (posts, stories, an A3 poster with print files), mockup (framed), signage (roll-up and A-frame, `SIGNAGE_SIGN=` for others) | from a key picture and `TITLE`, `INFO`: an event's print and social set |
| `poster` | layout (A3 with bleed and the print-shop files, and a 4:5 post), mockup (framed on a wall) | from a picture per poster: a print-ready A3 poster, CMYK PDF and TIFF with a proof, a framed preview for the client, a post |
| `graphic` | grade (colours matched to the first picture), layout (post and story), posttext | from a set of pictures: posts and stories that look like one series, with the text and the brand kit, and post text |
| `demo` | screen (zooms, pointer, background), uipop (only with a `<name>_ui.txt` or `ui.txt`), voiceover (only with a `<name>_vo.txt` or `vo.txt`; captions then use its script), captions (optional), posttext, thumb | from a screen recording of software: a finished demo with cards, captions, post text and thumbnails |
| `promo` | product (two 9:16 scenes each), motion (4 s push), assemble (joined, soft transitions, the brand end card; no intro, `ASSEMBLE_INTRO=auto` adds it), uipop (a card with the offer), music, posttext | from 1-5 product photos: one 9:16 video ad, `promo_9x16.mp4`, with post text and `promo.txt` (the music credits) |
| `motionad` | product (9:16 scene), motion (10 s push), mograph (headline, struck old price and the new one on a badge, button, logo; a pushed `mograph.txt` sets the scenes; `DIM=0.2`), music (from the library), posttext | from product photos: 9:16 video ads with motion graphics instead of a phone card, for Reels and TikTok; needs `PROMPT` and `TITLE='headline\|sub'`, with `PRICE='new\|old'` and `CTA='button\|line'` |
| `videoad` | product (9:16 scene), motion (8 s push), uipop (a card with the offer), music (from the library), posttext | from product photos: short 9:16 video ads ready for Reels and TikTok, with post text; `<name>_NN.txt` names each ad's track and its source, for the credits |
| `ad` | product (4:5 scene), motion (9:16 push, side), layout (post and story), posttext | from product photos: ad posts and stories with the headline, price and button, a moving clip of each scene, post text |
| `campaign` | htmlad (side, from the pushed picture: HTML5 display ads in the standard sizes, `URL=` the landing page), product (4:5 scene), motion (9:16, side), layout (post, story and a 16:9 banner), posttext | from product photos: one campaign for every channel; needs `PROMPT` and `TITLE` |
| `3dproduct` | model3d (`.glb`, `.usdz`, `.stl`), product3d (studio shots and a turntable), optimize3d (a light web copy), arview (a web page that turns and opens in AR) | from a product photo: a 3D product set; at most 5 photos |
| `realestate` | retouch, optimize (web copies), layout (post and story with the headline and price), contactsheet | from property photos: a listing set (`TITLE` needed; a floor plan: `prod ai floorplan`) |

**Kits** run each tool once on the project's files as a whole (a deck from `slides.md`, a book from
`book.md`), each into its own folder of the job; a tool whose file was not pushed is left out and named
in `<kit>.txt`:

| Kit | Tools (the file each needs) | Makes |
|---|---|---|
| `course` | slides (`slides.md`), worksheet (`*worksheet*.txt`), ebook (`book.md`) | a course's deck, worksheets with keys and its book |
| `presentation` | slides (`slides.md`), chart (`.csv`), infographic (`infographic.txt`) | a deck with its charts, a dashboard page and an infographic |
| `uiux` | tokens (always), wireframe (`wireframe.txt`), prototype (screen pictures and `flow.txt`) | a UI/UX hand-over: tokens and a style guide, wireframes, prototypes |
| `corporate` | brandguide (`logo.png`), stationery (`stationery.txt`), namecard (`namecard.txt`), brochure (`brochure.md`), slides (`slides.md`) | a company's document set in its brand |
| `comic` | webtoon and comicpage (panels and a script `.txt` with `page:` lines) | one comic for Webtoon and for print |

`prod factory ad shop PROMPT='on a marble counter, morning light' TITLE='ผงรสส้ม|ดื่มง่าย' PRICE='199.-'
CTA='สั่งซื้อ LINE @shop'` makes two scenes per photo, each as a post and a story. `SIZE` and
`ASPECT` mean different things to product and layout, so give them per step (`LAYOUT_SIZE=post,square`).

- A main step takes what the step before made; one that makes several files
  (clips) sends them all on. A side step (article, posttext, thumb, subs)
  keeps its results and sends nothing on. `studio` and `jumpcut` are optional:
  when they make nothing, the file goes on as it was; any other main step that
  makes nothing stops the job.
- Settings: any tool setting (`STYLE=pop`), `<STEP>_<KEY>=value` for one step
  (`CLIPS_CLIPS=5`), `SKIP=studio,jumpcut`. A factory default (clips `SUBS=0`,
  podcast `LUFS=-16`) gives way to yours.
- A script pushed with a video (`<name>.txt`) goes with the whole video
  (studio, jumpcut, the article); clips are transcribed on their own, since
  the whole script would not fit one clip. To post a factory job, give its
  post text the same version: `prod post launch/short/v002 --posttext
  launch/short/v002` (without a version, the latest is read).
- Spaces, dots and other marks in a name become `-` in the chain, so the
  finished files are `<name>_01_9x16.mp4`; two names that become one stop
  the job.
- Every factory ends with `prod qc` on each finished file (`qc.txt`); the job
  also writes `steps.txt` (time per step) and `factory.txt` (the settings each
  step got, and which pushed file each result came from).
- Recipes live in `wsl/prod_factory.py` (`FACTORIES`); `prod_factory_test.py`
  checks every step is a listed tool and runs each recipe on fake tools. The
  `prod` MCP server lists them as `prod_factories`.

## Doing a job by hand (HOWTO.md)

Every job that finishes gets `HOWTO.md` in its folder (`wsl/prod_howto.py`, run
by `prod-run` before the upload), so it travels with the files (`prod pull`,
R2, the gallery). It is in Thai and says:

- what the system did, in plain words, with this job's values filled in;
- the settings the job used (and the defaults it fell back on), with what each
  one means and where the same control is in the app;
- the source files and the files made, and the side files that help to redo it
  exactly (`.cube`, `gen.txt` with prompts and seeds, `_cuts.txt`, `.srt`,
  `chapters.txt`, `_mask.png` ...);
- numbered steps to get the same result yourself in Final Cut Pro, Pixelmator
  Pro or Blender first, then a free app (Audacity, Inkscape, Scribus, Krita,
  Draw Things for the picture models on the Mac, CapCut);
- the command the system ran, or the nearest plain ffmpeg/ImageMagick one, to
  take apart in Terminal;
- what cannot be done by hand (the AI part) and how to check your result
  against the job's.

```bash
prod howto                     # the latest job's guide
prod howto acme/poster         # a job's guide (older jobs get one written now)
prod howto grade               # the general guide for a tool, no job values
prod howto --list              # tools that have a guide
```

A guide that cannot be written never fails the job (`prod-run` notes it in
`_job.log`). A tool without its own guide still gets the settings, files and
log pointers. Guides live in `GUIDES` in `wsl/prod_howto.py`: add one there
when a new tool is added.

## Projects and versions

A job named `<project>/<shot>` is versioned: every run writes a new folder
`~/art/renders/<project>/<shot>/v001`, `v002` ..., uploaded to the same path in
R2. A plain name keeps the dated layout (`<YYYY-MM-DD>/<name>`), so older jobs
and habits keep working. `prod ai` and `prod social` name their jobs
`<project>/<tool>` and `<project>/social`, after the inbox folder.

- The next number is one above the highest version on WSL or in R2, so a
  version deleted on WSL is never overwritten in R2. `mkdir` claims it, so two
  runs started together get different numbers. A failed run keeps its number
  (and its log); one cancelled while waiting gives it back.
- Wherever a job is named (`pull`, `share`), `project/shot` means its latest
  version and `project/shot/v002` a given one. `prod share acme/poster
  --compare prev` compares the latest version with the one before it.
- An animation's video is named `<shot>_v003.mp4`, so it keeps its version
  when it leaves the folder. `.sh` jobs get `PROD_JOB` and `PROD_VERSION`.
- The systemd unit and log identifier write `/` as `--`
  (`prod-acme--poster`); `prod log` and `prod cancel` take the job name.
- A project name must not look like a date. `prod versions` lists what is on
  WSL; versions only in R2 are not listed there.

## Rendering a .blend scene

Build the scene in Blender anywhere, then pack its textures into the file
(File > External Data > Pack Resources) so WSL has everything. Then:

```bash
prod run myscene.blend poster-v1                          # one still of the current frame
prod run myscene.blend turntable-v1 FRAMES=all            # the scene's frame range
prod run myscene.blend shot3-preview FRAMES=1-48 RES=50 SAMPLES=32   # quick check
prod log turntable-v1 && prod pull                        # when it is done
```

The scene's own render settings are used (engine, resolution, samples, camera,
color management); `SAMPLES` and `RES` override samples and resolution scale.
Cycles runs on OptiX (CUDA if OptiX is not set up). A still is saved as
`<scene>.png`; a frame range as PNG frames in `frames/` (the masters, for
Final Cut Pro) plus `<job-name>.mp4` at the scene's frame rate (NVENC H.264).
Textures that are neither packed nor on WSL are listed as `MISSING` in the log
and render pink. File names must be letters, digits, `.`, `_` and `-` only.

Measured 2026-12-07: a 48-frame 480x270 test at 32 samples, 55 s; a 960x540
still at 64 samples, 4 s.

## Resuming a stopped render

A `.blend` frame range that stopped part way (cancelled, Blender crashed, WSL
or Windows restarted) can continue from where it stopped instead of starting
again: `prod resume <job>` (default: the latest job). The failure alert ends
with the exact command, e.g. `prod resume acme/anim/v002`.

- Every new job writes `_job.env` in its folder: the script, the job name, the
  settings and, for a `.blend`, the scene's SHA-256. `prod-run --resume <job
  folder under ~/art/renders>` reads it and queues the same job again, into the
  same folder and version, labelled "(resumed)".
- `blend_render.py` with `PROD_RESUME=1` deletes frames that were cut off while
  being written (a PNG without its `IEND` end marker), keeps the finished ones
  and turns off overwrite, so Blender renders only the missing frames. The mp4
  is then made from all frames.
- A job fails with "Blender stopped before the last frame" when Blender exits
  without reaching the end of the range, so a crash is never uploaded as done.
- Limits: `.blend` jobs only; the scene file must be unchanged (otherwise start
  a new run, which gets a new version); a resume takes no settings; jobs made
  before `_job.env` existed cannot resume.

## AI tools

`prod push <project> <files>` first, then `prod ai <tool> <project>`. The job is
named `<project>-<tool>` unless a name follows the project, queues for the GPU
like any other job, and uploads to R2.

| Tool | Does | Settings | Output |
|---|---|---|---|
| `subs` | Subtitles for each video or audio file, faster-whisper `large-v3` (float16 on the GPU, as every tool that listens: int8 spelled Thai worse; int8 only when float16 does not fit) | `SUB_LANG=th` (default; `en`, `auto` ...), `BURN=1` also burns them into the video, `MAXCHARS=38`, `MODEL=large-v3-turbo` | `<name>.srt`, `<name>.vtt`, `<name>_subs.mp4` |
| `grade` | One colour look over every clip and picture, or their colours matched to a reference (see "Colour grading") | `LUT=film`, `MATCH=ref.jpg\|first`, `STRENGTH=1.0` | `<name>_graded.<ext>`, `<name>_grade.cube`, `grade.jpg` (before \| after), `grade.txt` |
| `dub` | The speech of each video or audio file in another language, in the speaker's own voice, over the original music and sounds (see "Dubbing into another language") | `TO=en`, `FROM=auto`, `VOICE=`, `MIX=replace`, `MAXSPEED=1.25`, `MODEL=large-v3`, `SEED` | `<name>_<TO>.mp4` (or `.wav`), `<name>_<TO>.srt`, `<name>_<TO>_voice.wav`, `<name>_<TO>.txt`, `dub.txt` |
| `edit` | Change part of each pushed picture, or make it bigger; take a thing out of each pushed video (see "Editing pictures" and "Taking things out of videos") | `EXTEND=9:16`, `MASK='the car'`, `BOX=x1,y1,x2,y2`, `PROMPT`, `STRENGTH=0.99`, `COUNT=2`, `POS=center`, `GROW=2`, `THRESHOLD=0.4`, `SEED`; videos: `WHEN=0-3.5`, `TRACK=0`, `SCENE`, `STATIC`, `FAST=1`, `CLOUD=1`, `STEPS=20` | `<name>_extend_<seed>.png`, `<name>_edit_<seed>.png` or `<name>_erase.png`, `<name>_mask.png`; videos: `<name>_erase.mp4`, `<name>_mask.mp4`, `<name>_check.jpg`; `edit.txt` |
| `product` | Each product photo put into a new scene from a prompt: background taken away (BiRefNet), product placed on a new canvas, the scene drawn around it by SDXL inpainting, then the product's own pixels put back (see "Products in a new scene") | `PROMPT` (required), `ASPECT=1:1`, `SIZE=0.6`, `POS=bottom`, `SHADOW=0.5`, `SCALE=1` (or `2`), `COUNT=2`, `SEED`, `STEPS=30`, `CFG=7`, `NEG`, `RMBG_MODEL` | `<name>_scene_<seed>.png`, `<name>_cutout.png`, `product.jpg`, `product.txt` |
| `i2v` | Each picture made into a 5 or 10 s clip, the picture as the first frame and `PROMPT` saying what moves; **cloud** (fal.ai: Kling 2.5 Turbo Pro or Wan 2.2), see "Cloud tools" | `PROMPT` (required), `SECONDS=5` (or `10`), `MODEL=kling` (or `wan`, `wan480`), `END=<picture>`, `NEG`, `SEED` (wan), `CLOUD_MAX=2` | `<name>_i2v.mp4`, `i2v.txt` |
| `lipsync` | A face's mouth moved to fit a pushed voice (a video, or a still face picture, plus `<same name>.wav`); **cloud** (fal.ai: LatentSync or sync.so 2.0) | `MODEL=latentsync` (or `sync`), `CLOUD_MAX=2` | `<name>_lipsync.mp4`, `lipsync.txt` |
| `lora` | Teaches the picture model one product, person or look from 4-60 pushed pictures (captions from `<name>.txt`); **cloud** (fal.ai FLUX.1 dev LoRA trainer), or with `LOCAL=1` free on the GPU (SDXL, as `prod lora`); then `prod gen ... LORA=<name>` | `NAME` (required), `STYLE=1`, `WORD=`, `STEPS=1000`, `REPLACE=1`, `CLOUD_MAX=2` | `<NAME>.safetensors`, `lora.txt`; kept in `~/art/loras/<NAME>/` on WSL |
| `talk` | A talking video from a face (picture or video) and a script `<name>.txt`: Thai voice by `prod tts` on the GPU, then the mouth moved to it on fal.ai (lipsync) | `VOICE`, `SPEED`, `SEED` (as `prod tts`), `MODEL=latentsync` (or `sync`), `CLOUD_MAX=2` | `<name>_talk.mp4`, `<name>.wav`, `<name>.srt`, `talk.txt` |
| `sfx` | Sound effects from words (ElevenLabs), or sound made to fit each pushed video (MMAudio); **cloud** (fal.ai) | `PROMPT` (or a `.txt`, a line per sound), `SECONDS`, `COUNT=2`, `LOOP=1`; videos: `MIX=auto` (`replace`, `over`), `VOL=0.5`, `CLOUD_MAX=2` | `<words>_<n>.wav`/`.mp3`, or `<name>_sfx.mp4` + `<name>_sfx.wav`; `sfx.txt` |
| `stable` | Shaky handheld video made steady, ffmpeg vid.stab on the CPU (two passes, smoothed camera path, zoom that hides the edges); no GPU wait | `SMOOTH=30` (5-60), `SHAKY=5` (1-10), `ZOOM=auto` (`0`, or a percent), `TRIPOD=1` | `<name>_stable.mp4` (sound kept), `<name>_compare.mp4` (before \| after) |
| `gen` | New pictures from a text prompt (`prod gen`, see below) | `PROMPT`, `COUNT=4`, `ASPECT=1:1`, `STEPS=30`, `CFG=6.5`, `SEED`, `NEG`, `TRANSLATE=0`, `LORA=`, `STRENGTH=1` | `<words>_<seed>.png`, `gen.txt` |
| `video` | Short video clips from a text prompt (`prod video`, see below) | `PROMPT`, `SECONDS=2`, `ASPECT=16:9`, `COUNT=1`, `STEPS=30`, `CFG=5`, `SEED`, `NEG`, `TRANSLATE=0` | `<words>_<seed>.mp4`, `video.txt` |
| `captions` | Animated captions burned into each video: short lines, the spoken word in colour (Whisper word times, Thai cut into words by PyThaiNLP); an edited `<name>.srt` in the project is used instead | `STYLE=karaoke` (or `pop`, `word`), `POS=bottom`, `COLOR=#FFD400`, `SIZE=1`, `MAXCHARS=16` (tall) / `30` (wide), `WORDS=5`, `BRAND=`, `LUFS=-14` (or `off`) | `<name>_captions.mp4`, `<name>.srt`, `<name>.vtt` |
| `jumpcut` | Talking video with the pauses and filler words cut out (Silero voice detection for the pauses, Whisper `large-v3-turbo` word times for เอ่อ/อ่า/อืม/um/uh); picture and sound cut at the same frames | `GAP=0.4`, `PAD=0.12`, `FILLERS=1`, `WORDS='แบบว่า|คือแบบ'`, `SUB_LANG=th`, `MODEL=large-v3-turbo`, `LUFS=-14` | `<name>_cut.mp4`, `<name>_cuts.txt` |
| `broll` | Footage from the library (`prod footage`) over a talking video where the words fit: Whisper `large-v3` phrases, put into a few English words by the small language model, matched with SigLIP 2; short fades, the talk's own sound (see "B-roll over a talking video") | `MINSCORE=0.1`, `MAXLEN=4`, `MINLEN=1.5`, `GAP=6`, `START=2`, `SHARE=0.4`, `FADE=0.2`, `TRANSLATE=0`, `SUB_LANG=th`, `MODEL=large-v3`, `LUFS=-14` | `<name>_broll.mp4`, `<name>_broll.txt` |
| `face` | Sharper, cleaner faces in each picture: YuNet finds them, GFPGAN v1.4 (TencentARC, Apache-2.0) redraws each one, and it goes back with a soft edge (see "Repairing faces") | `STRENGTH=0.8`, `SCALE=1` (or `2`, `4`: Real-ESRGAN first), `MINFACE=24` | `<name>_face.png`, `<name>_face_compare.jpg`, `face.txt` |
| `stems` | Each song or video split into the voice (singing or speech) and the music, Demucs (Meta, MIT; see "Voice and music apart") | `STEMS=2` (or `4`: drums, bass, other; `6`: also guitar, piano), `QUALITY=fast` (or `best`) | `<name>_vocals.wav`, `<name>_music.wav` (and each instrument), for video `<name>_vocals.mp4`, `<name>_music.mp4`; `stems.txt` |
| `text` | What is said in each video, one numbered phrase per line with its time, to edit; then `prod textcut` cuts the video to match (see "Editing a video by its text") | `SUB_LANG=th`, `MODEL=large-v3` (`large-v3-turbo` faster) | `<name>_text.txt`; `_<name>_words.json` in the project folder |
| `assemble` | The project's clips (and pictures) joined into one video: brand intro/outro or logo cards, lower thirds, cross-fades, one size and frame rate, even loudness | `order.txt`, `ASPECT=auto`, `RES=1080`, `FIT=blur`, `XFADE=0.3`, `TRANSITION=fade`, `TITLE`, `NAME`, `INTRO=0`, `OUTRO=0`, `STILL=4`, `LUFS=-14`, `BRAND=` | `<project>_edit.mp4`, `chapters.txt`, `edit.txt` |
| `multicam` | A talk filmed with several cameras cut into one video that shows whoever is talking: cameras lined up by their sound, talking found from each person's mic or from the faces (Light-ASD), wide shot when two talk at once or nobody does | `MIN=2`, `WIDEAFTER=30`, `WIDEFOR=4`, `WIDE=`, `SOUND=`, `LUFS=-14`, `cuts.txt` | `<project>_multicam.mp4`, `cuts.txt`, `multicam.jpg`, `multicam.txt` |
| `eyes` | Eyes turned to the camera in talking video: the iris slid back toward the middle of the eye on the original pixels (side to side well, up and down in part) | `STRENGTH=1`, `MAX=0.25`, `AIM=0,0`, `HEAD=1`, `FACES=4` | `<name>_eyes.mp4`, `<name>_eyes_check.jpg`, `eyes.txt` |
| `posttext` | The text for posting each video or picture, written for each platform from what is said and shown (offline) | `TEXT_LANG=th`, `BRIEF='...'`, `TONE=friendly`, `HOOKS=3`, `SUB_LANG=auto` | `<name>_tiktok.txt`, `_instagram.txt`, `_facebook.txt`, `_youtube.txt`, `_hooks.txt`, `posttext.txt` |
| `blur` | Faces and license plates hidden in videos and pictures, followed from frame to frame (offline) | `WHAT=faces,plates`, `STYLE=blur\|pixel\|black`, `PAD=0.25`, `HOLD=0.5`, `KEEP=0`, `FACE_SCORE=0.5`, `PLATE_SCORE=0.35` | `<name>_blur.mp4` or `_blur.jpg`/`.png`, `<name>_check.jpg`, `blur.txt` |
| `beatcut` | The project's clips and pictures cut to the beat of a song: beats and bars found offline, a cut every few beats, the liveliest part of each clip | `TRACK=`, `EVERY=auto\|1\|2\|4\|8`, `START=auto`, `LENGTH=60`, `BPM=`, `ASPECT=9:16`, `RES=1080`, `FPS=30`, `FIT=crop`, `FADE=1.5`, `LUFS=-14`; an edited `cuts.txt` pushed back | `<project>_beatcut.mp4`, `cuts.txt`, `beats.txt` |
| `screen` | A screen recording polished: zoom in where you click and type, the arrow redrawn bigger and steadier, the screen on a background with round corners and a shadow (offline) | `ZOOM=2`, `CURSOR=smooth\|keep`, `SIZE=1.5`, `FRAME=1`, `BG='#1d2b64,#7a4bc2'` (or `blur`, or a picture in the project), `PAD=0.06`, `ASPECT=source`, `RES=1080`, `HOLD=1.5`, `EASE=0.6`; an edited `<name>_zooms.txt` pushed back, `LUFS=-14` | `<name>_screen.mp4`, `<name>_zooms.txt`, `<name>_check.jpg` |
| `autoedit` | A talking video ready to post in one job: studio sound, pauses and fillers cut, 9:16 on the faces, captions, post text, music under it, qc (each step is the tool of that name) | `STEPS=studio,jumpcut,reframe,captions,posttext,music,qc`, `SKIP=music`, `<STEP>_<KEY>=` for one step (`CAPTIONS_MODEL=large-v3`), and every setting of those tools (`ASPECT`, `STYLE`, `GAP`, `BRIEF`, `MOOD`, `TRACK` ...); a pushed `<name>.txt` script and audio file are used | `<name>_9x16.mp4`, `.srt`, `<name>_instagram.txt` (and the other platforms), `<name>_cuts.txt`, `<name>_music.txt`, `<name>_ab.mp3`, `qc.txt`, `steps.txt` |
| `article` | A blog article and a newsletter from what is said in a video or recording (Whisper, then Qwen3-4B, offline); a long talk is summed up part by part first | `TEXT_LANG=th`, `BRIEF='..'`, `TONE=friendly`, `LENGTH=short|medium|long`, `KIND=both|article|newsletter`, `WITH_PICTURES=1`, `SUB_LANG`, `MODEL`, `SHOP=<name>` (the shop's word list from `clipshop live`), `FIX='heard=right,..'`; a pushed `<name>.txt` script or `<name>.srt` is used as what is said, a pushed `fixes.txt` fixes misheard words | `<name>_article.md`, `<name>_article.html`, `<name>_newsletter.txt`, `<name>_meta.txt`, `<name>_1.jpg`..`_3.jpg`, `<name>_said.txt`, `article.txt` |
| `upscale` | 4x sharper images, Real-ESRGAN x4plus (fp16, tiled) | `SCALE=2`, `TILE=384` (lower if the GPU runs out of memory) | `<name>_x4.png` |
| `rmbg` | Transparent cut-out, rembg BiRefNet (onnxruntime on CUDA); videos frame by frame (see "Video without its background") | `RMBG_MODEL=isnet-general-use` (smaller, faster; the default for videos); videos: `BG=#00B140` (or `blur`, or a picture or video in the project), `SMOOTH=0.4` | `<name>_cutout.png`; videos: `<name>_alpha.mov` (ProRes 4444 with alpha), `<name>_matte.mp4`, `<name>_bg.mp4` (with `BG`), `<name>_check.jpg` |
| `denoise` | Less background noise in speech (ffmpeg: 80 Hz high-pass, `afftdn` that follows the noise floor, a soft gate for the pauses), then even loudness | `NR=12` dB (6 gentle - 30 strong), `LUFS=-14` (`off`: keep the level) | `<name>_clean.wav`, or the video with its sound cleaned |
| `studio` | Speech as if recorded in a studio: Sidon v0.1 (MIT) draws the voice again clean at 48 kHz, so noise, room echo, hum, a phone or laptop microphone and clipped peaks go (see "Studio-quality speech") | `MUSIC=keep` (Demucs keeps the music under the voice), `MIX=0` (0-0.5 of the original voice back), `LUFS=-14` | `<name>_studio.wav`, or the video with the new sound; `<name>_ab.mp3`, `studio.txt` |
| `loudness` | Even loudness only: one gain to the target and a -1 dBTP limiter (no compression) | `LUFS=-14` (`-16` podcasts, `-23` broadcast) | `<name>_loud.wav`, or the video |
| `smooth` | Smoother motion: new in-between frames, RIFE v4.26 (fp16); no blend across scene cuts | `FPS=60` (up to 240; `59.94` works), `SLOW=2` (4, 8) slow motion instead, `SCENE=0.12` (`0`: never treat as a cut) | `<name>_60fps.mp4`, `<name>_slow2x.mp4` |
| `vupscale` | Sharper, larger video, Real-ESRGAN models made for video (fp16) | `SCALE=2` (or `4`), `MODEL=anime` for drawn or cartoon video | `<name>_x2.mp4` |
| `clips` | Short 9:16 clips of the best moments of a long video: Whisper, then Qwen3-4B-Instruct (4-bit) picks them, subtitles burned in | `CLIPS=3`, `MINLEN=15`, `MAXLEN=60`, `FIT=blur` (or `face`, `crop`), `BRIEF='...'`, `SUBS=0`, `LUFS=-14` (or `off`) | `<name>_clip01.mp4`, `.srt`, `.txt` (caption), `<name>_clips.txt` |
| `reframe` | Video cropped to 9:16, 4:5 or 1:1 keeping the faces in the picture (wide made tall, or a vertical video made square for a feed) (YuNet face detector, OpenCV, on the CPU) | `ASPECT=9:16` (or `4:5`, `1:1`), `LUFS=-14` (or `off`) | `<name>_9x16.mp4` (1080x1920; `_4x5`, `_1x1`) |
| `thumb` | YouTube thumbnails from the best frames of a video (or from an image), with a big title and the brand logo; the title over a calm photo, or on a solid panel beside a busy frame or a screen recording | `TITLE='...'`, `COUNT=3`, `AT=12.5,40`, `STYLE=auto` (or `panel`, `over`), `SIDE=auto`, `BRAND=` | `<name>_thumb1.jpg` ... (1280x720), `<name>_thumbs.txt` |
| `music` | Background music under each video or voice-over, lower while someone speaks; the track is named or picked from the library by description (CLAP) | `TRACK=`, `MOOD='calm piano'`, `LEVEL=-8`, `DUCK=10`, `START=0` (or `end`), `FADE=3`, `LUFS=-14` | `<name>_music.mp4` (or `.wav`), `<name>_music.txt` (track and source) |

The tools that make a video ready to post (`clips`, `reframe`, `captions`,
`assemble`, `jumpcut`, `textcut`, `broll`, `beatcut`, `screen`) even its sound out to -14 LUFS with peaks under -1 dBTP (one gain
and a limiter, as `loudness`; `level_video` in `prod_ai.py`); `LUFS=off` keeps
the sound as it is.

All tools take `ONLY='<glob>'` to process some files of the folder. Measured on
the RTX 3050: 15 s of speech in 3 s (model load 4 s); 1280x720 to 5120x2880 in
12 s; a 1280x720 cut-out in 2-3 s (model load 3 s).

- Subtitle lines break only at spaces or pauses: Thai has no spaces between
  words and Whisper's word timestamps are pieces of words. A stretch with no
  space that is too long for one line is cut between Thai words (PyThaiNLP);
  words spelt from English (แซมเพิล, ซับสไครบ์, ไลท์ติ้ง) are not in its
  dictionary and come out in bits, which are joined again so a line never
  breaks inside them. Burned-in text uses
  Noto Sans Thai Bold, sized so a full line fits the width (9:16 included).
- Whisper still misspells some Thai words (names, rare words): read the `.srt`
  before burning it in, edit it, and burn the edited file with `prod burn`.

### Burning edited subtitles

`prod pull clip1/subs`, edit `talk.srt` in any text editor, then
`prod burn clip1 ~/Production/clip1/subs/v001/talk.srt`. The command copies
the file to `~/art/inbox/clip1/`, checks it there and, if it is fine, queues
job `clip1/burn` (a new version each time) that writes `talk_subs.mp4`, plus a
clean `talk.srt` and `talk.vtt` made from the edited file.

- The subtitle file pairs with the video of the same name (`talk.srt` →
  `talk.mp4`); with one video in the folder, any name works. The job uses only
  the files given to that `prod burn` (`SUBFILES=`), so older edits in the
  inbox do not get in the way. The video must still be in the inbox (`prod
  clean inbox` removes folders untouched for 30 days; push it again if so).
- The check runs before anything is queued and names the line of each problem:
  a time it cannot read (`00:01:02,500`; `.` instead of `,` is fine), an arrow
  that is not `-->`, a subtitle that ends before it starts or is out of order,
  or a time with no text. Overlaps and stray lines are only noted. The file may
  be UTF-8 with or without BOM, or Thai TIS-620, with any line endings.
- Same style as `BURN=1`: Noto Sans Thai Bold, sized so the longest line fits
  the width (`MAXCHARS=38`, or the longest edited line if longer). NVENC, x264
  when NVENC fails; the audio is copied.
- Video upscaling is `prod ai vupscale` (see "Smoother motion and larger video").

### Animated captions

```bash
prod ai captions talk1                       # karaoke: the line, the spoken word in colour
prod ai captions talk1 STYLE=pop             # the words of a line appear as they are spoken
prod ai captions talk1 STYLE=word SIZE=1.2   # one big word at a time, in the middle
prod pull talk1/captions                     # talk_captions.mp4 and talk.srt
prod push talk1 ~/Production/talk1/captions/v001/talk.srt   # after fixing words in it
prod ai captions talk1                       # again, with the fixed text
```

- Short lines for a phone (`MAXCHARS=16` letters on a tall video, `30` on a
  wide one, Thai marks above and below a letter not counted; at most `WORDS=5`
  words); a new line after a pause of half a second or the end of a sentence.
  Every word keeps its place while the colour moves, so nothing jumps.
- Text size: as large as reads well (12% of the width on a tall video), made
  smaller when the longest lines would not fit 90% of the width (measured with
  the real font); `SIZE=` scales it. On a tall video the text sits above the
  bottom fifth, clear of the app's buttons and caption; `POS=middle` or `top`
  moves it. White text, black outline, the spoken word in `COLOR=` (default:
  the brand kit's colour, yellow if that is white); the font is the brand
  kit's (Noto Sans Thai Bold without one).
- Whisper still gets some Thai words wrong: fix them in `<name>.srt` and push
  it into the project under the video's name. With that file there, Whisper is
  not run: the text and times come from the file, and the words of each
  subtitle are timed by their length (a good enough match within a short
  line). It is checked as for `prod burn`.
- A video with no sound and no `.srt` is skipped. NVENC (x264 when NVENC
  fails); the sound is copied. About 15 s for a minute of 1080p video, plus Whisper.

### Cutting pauses and filler words (jump cut)

```bash
prod push talk1 ~/Movies/talk.mp4
prod ai jumpcut talk1                        # pauses over 0.4 s and filler words out
prod ai jumpcut talk1 GAP=0.8 PAD=0.2        # gentler: only longer pauses, more room
prod ai jumpcut talk1 FILLERS=0              # pauses only
prod ai jumpcut talk1 WORDS='แบบว่า|คือแบบ'   # also cut these words
prod pull talk1/jumpcut                      # talk_cut.mp4 and talk_cuts.txt
```

- Pauses: Silero voice detection (in faster-whisper) finds the speech; a pause
  longer than `GAP` seconds is cut, keeping `PAD` seconds of quiet each side
  so words are not clipped.
- Filler words: Whisper `large-v3-turbo` writes down every word with its time;
  เอ่อ, เอิ่ม, อ่า, อ้า, อืม, อึม and um, uh, erm, hmm, ah (stretched or not) are
  cut, and so is any short piece of sound (under 0.8 s) with no real word in
  it: a breath, a click, a filler Whisper left out or timed too short.
  `MODEL=large-v3` was about 5 times slower in the tests (a 5 minute video:
  6 minutes against 80 s) and found no more fillers.
- The cuts land on whole frames (a steady frame rate first, so phone video
  works); the sound gets a 10 ms fade at each cut so it does not click. NVENC,
  x264 when NVENC fails; AAC sound. A 5 minute 720p video: about 90 s in all.
- `<name>_cuts.txt` lists every cut with its time in the original and why
  (`pause`, `word "อืม"`, `short sound, no word`), to find a cut that went too
  far. Run `captions` or `subs` on the cut video afterwards, not before.

### Repairing faces

```bash
prod push old1 ~/Pictures/old-photo.jpg ~/Pictures/group.png
prod ai face old1                            # faces sharper, picture the same size
prod ai face old1 SCALE=4                    # a small or old photo: 4x bigger too
prod ai face old1 STRENGTH=0.5               # gentler: keep more of the real skin
prod pull old1/face
```

- YuNet (OpenCV) finds every face and its eyes, nose and mouth; each face is
  turned upright into a 512x512 crop, GFPGAN v1.4 redraws it, and it goes
  back in place with a soft oval edge. Nothing outside the faces changes
  (with `SCALE=2` or `4` the whole picture is first enlarged with Real-ESRGAN,
  as `prod ai upscale`).
- `STRENGTH` mixes the redrawn face with the original: `1` is GFPGAN alone,
  `0.5` keeps more of the real skin and likeness.
- `<name>_face_compare.jpg` shows each face before | after; `face.txt` lists
  the faces found and their width. Faces narrower than `MINFACE=24` px are
  left alone (too little to go on); a picture with no face is skipped.
- GFPGAN redraws: on a small or blurred face it invents detail that looks
  right but is a guess (a slightly different eye shape, smoother skin, fewer
  wrinkles). Check the compare sheet before using it for a real person, and
  say so if it is a client's photo. Measured 2026-12-10 on a portrait shrunk
  to a quarter and blurred: `SCALE=4` gave sharp eyes, brows and skin close
  to the original in 1 s; a sharp picture only gets slightly crisper.
- Pictures only, not video.

### Voice and music apart (stems)

```bash
prod push song1 ~/Music/song.wav ~/Movies/talk.mp4
prod ai stems song1                          # voice and music of each file
prod ai stems song1 STEMS=4                  # also drums, bass and the rest apart
prod ai stems song1 STEMS=6                  # also guitar and piano
prod ai stems song1 QUALITY=best             # slower, a little cleaner voice
prod pull song1/stems
```

- Every audio and video file gives `<name>_vocals.wav` (the singing or
  speech) and `<name>_music.wav` (everything else), 24-bit at 44.1 kHz; a
  video also gives `<name>_vocals.mp4` and `<name>_music.mp4`, its picture
  (copied, not re-encoded) with only that sound. Uses: a karaoke or
  instrumental version, a voice to subtitle or dub without the music, the
  music under a video to replace the speech, or a clean voice sample for
  `prod voice`.
- `stems.txt` gives the loudness of each part; "almost no voice found"
  means the file has no singing or speech to take out.
- Demucs `htdemucs` (Meta, MIT licence), the same model `dub` uses. Measured
  2026-12-10 on a voice-over mixed over music: the voice came out 21 dB
  cleaner than the mix and the music track kept the music at its own level
  with the voice gone; a 40 s song took 3 s. `QUALITY=best` (`htdemucs_ft`,
  four models) gave a voice 1.3 dB cleaner in about three times the time.
  `STEMS=6` (`htdemucs_6s`) splits guitar and piano less cleanly than the rest;
  it has no `best`.
- Only for audio you may use: separating a song does not change who owns it.

### Editing a video by its text

Cut a talking video by deleting words from what was said, instead of finding
them on a timeline:

```bash
prod push talk1 ~/Movies/talk.mp4
prod ai text talk1                           # job talk1/text: talk_text.txt
prod pull talk1/text                         # open talk_text.txt and delete what should go
prod textcut talk1 ~/Production/talk1/text/v001/talk_text.txt
prod pull talk1/textcut                      # talk_textcut.mp4 and talk_textcuts.txt
```

`talk_text.txt` has one phrase per line (a new line after a pause or at the
end of a sentence), each starting with its number and time:

```
[002 00:04.7] ประโยคนี้เป็นประโยคที่พูดผิดและควรตัดทิ้งไป
[003 00:08.0] งานชิ้นนี้เรนเดอร์ด้วย Blender บนการ์ดจอที่บ้านใช้เวลาไม่นาน
```

- Delete a whole line to cut the phrase, or delete words inside a line (Thai
  can be cut anywhere: spaces do not count). Keep the `[number]` of every line
  that stays, and the `# video:` line at the top.
- The words left are matched letter by letter against the words heard; a word
  stays when at least half of its letters do, so fixing a misheard letter does
  not cut it. Each run of deleted words is cut out together with the pause
  before it, keeping `PAD=0.08` s of quiet next to the words kept. Deleting
  the first or last words also cuts the quiet before or after them.
- Lines keep their original order (moving them does nothing), and words typed
  in are not in the recording: the check names the line and leaves them out.
- `prod textcut` copies the file to `~/art/inbox/<project>/`, checks it (a line
  without its number or there twice, a number not in the text, everything
  deleted, a video changed since `prod ai text`) and only then queues job
  `<project>/textcut`. The word times are in `_<name>_words.json` in the
  project folder, so the video and that file must still be in the inbox.
- `talk_textcuts.txt` lists every cut with its time in the original and the
  words taken out.
- Whisper `large-v3` by default: the text is for reading, so every word
  should be right (a 5 min video takes about 6 min; `MODEL=large-v3-turbo`
  about 80 s). Run `jumpcut` afterwards for the pauses and filler words, and
  `captions` or `subs` on the cut video.

### Multicam: show whoever is talking

```bash
prod push pod1 ~/Movies/cam1.mp4 ~/Movies/cam2.mp4 ~/Movies/wide.mp4 ~/Music/mix.wav
prod ai multicam pod1                          # lined up, cut to whoever talks
prod ai multicam pod1 MIN=3 WIDEAFTER=0        # calmer: 3 s shots, no wide breaks
prod pull pod1/multicam                        # pod1_multicam.mp4, cuts.txt, multicam.jpg
```

- Push every camera of one recording (two or more) and, if the sound was
  recorded apart, that file too. The cameras need not start together: each is
  lined up to the sound by matching what its own microphone heard, to within a
  few milliseconds, so every camera must have recorded sound.
- The sound of the result: `SOUND=<file>`, else a file named `mix`, `master`,
  `main`, `sound`, `audio` or `recorder`, else the people's mics added together,
  else the wide camera's own sound.
- Who is talking: with one mic per person named like their camera
  (`cam1.wav` for `cam1.mp4`), from the mics (the person's own level, held over
  the gaps between words; the other voice leaking in is ignored). Otherwise from
  the picture: Light-ASD (MIT, 4 MB, fetched on first use) watches each face's
  mouth together with the sound.
- The wide camera: `WIDE=<name>`, a file with `wide` in its name, the one
  camera without a mic, or the camera that sees two or more faces. The edit
  goes wide when two people talk at once for more than about 1.3 s, a second
  into any silence of 3 s or more, and for `WIDEFOR=4` s after `WIDEAFTER=30` s
  on one person (`WIDEAFTER=0`: never). `WIDE=none`: no wide camera.
- Every shot lasts at least `MIN=2` s; a shorter one is stretched or given to a
  neighbour, whichever shows the wrong person for less time. A camera is never
  shown before it started or after it stopped.
- To change the edit: open `cuts.txt` (one shot per line: start time and
  camera), change it, push it back into the project and run again. The cuts
  are then taken from it as they are, and the cameras are still lined up.
- `multicam.jpg` shows who was talking on each camera and which camera was
  shown; `multicam.txt` gives each camera's offset, how sure the match was,
  how long each was shown, and a warning if a camera's clock drifts by more
  than a frame over the recording.
- Tested on a two-person talk made from real interview footage with a known
  answer: each camera found its true start to the millisecond (+1.370, -0.520
  and +2.040 s), and the picture matches the sound to the frame. From the faces
  the right person (or the wide shot for a silence or crosstalk) was shown
  87-91% of the time; from the mics 86%; most cuts landed within 0.25 s of the
  turn. The rest is the second before a silence goes wide, and the start, where
  one camera had not begun recording.
- Speed: about a minute per minute of recording with three cameras (a
  4.4 min test took 4 min 11 s on the RTX 3050), so a one-hour podcast takes
  about an hour: queue it with `--night`.

### Eye contact: eyes turned to the camera

```bash
prod push talk1 ~/Movies/talk.mp4
prod ai eyes talk1                             # iris slid back to the middle of the eye
prod ai eyes talk1 STRENGTH=0.7 MAX=0.15       # gentler; only small turns
prod pull talk1/eyes                           # talk_eyes.mp4, talk_eyes_check.jpg, eyes.txt
```

- For someone reading a script or watching a screen just beside the camera. In
  every frame the iris and pupil of each eye are moved as one piece back toward
  the middle of the eye opening and the white of the eye stretches to fill; the
  corners and lids stay, and nothing is drawn anew, so the eyes keep the
  video's full sharpness and their own reflections.
- Where the eye looks: Google's face mesh with iris points (MediaPipe,
  Apache-2.0, 5 MB, fetched on first use, pinned) finds the eye; the iris is
  then found in the picture itself (the darkest disc in the opening), because
  the mesh alone reads a turned eye as only a third to two thirds of the turn.
  A head turned left, right, up or down is allowed for (`HEAD=0`: the iris is
  simply centred).
- Only small turns are corrected: a turn over `MAX=0.25` eye widths counts as
  looking away on purpose, and blinks and eyes narrowed by a smile are left
  alone, fading in and out over about 0.12 s. `STRENGTH=0.7` takes back 70%.
  `AIM=0,-0.03` puts "the camera" a little higher.
- Side to side is corrected well; up and down only in part (the lids hide the
  top and bottom of the iris, so that is measured less surely). Eyes smaller
  than about 14 pixels wide are left as they are.
- `<name>_eyes_check.jpg` shows the eyes before | after at the moments with the
  biggest change; `eyes.txt` says how often and how far the eyes were moved and
  why they were left alone.
- Tested on real interview footage (1080p): an eye turned 9% of its width to
  the side on purpose came back to within 1.6% (about 80% of the turn taken
  back), with no added shake from frame to frame (0.9-1.1% of an eye width per
  frame, as in the original) and the colours unchanged. An 8 s clip takes about
  5 s on the CPU.

### Post text for each platform

```bash
prod push launch ~/Movies/promo.mp4 ~/Desktop/promo.txt   # the script, if there is one
prod ai posttext launch BRIEF='ร้านกาแฟบ้านสวน เชียงใหม่ เปิด 7:00-18:00' TONE=friendly
prod social launch                                         # the formats
prod post launch --posttext launch/posttext                # each platform its own text
```

- For each video and picture: Whisper writes down what is said, Qwen3-VL-2B
  says what is shown in three frames (black ones skipped), and Qwen3-4B-Instruct
  (4-bit) writes the text, in Thai unless `TEXT_LANG=en` (or another). Offline
  on the GPU with models the other tools already use (Apache-2.0, MIT); nothing
  is sent anywhere.
- Per file: `<name>_tiktok.txt` (1-3 lines, 3-5 hashtags), `_instagram.txt`
  (hook, blank line, short lines, call to action, 3-5 hashtags: Instagram takes 5 at most),
  `_facebook.txt` (longer, 0-3 hashtags), `_youtube.txt` (first line the title,
  then the description; a video of 1.5 minutes or more with speech gets
  chapters, `00:00 ...`) and `_hooks.txt` (other first lines to try).
  `posttext.txt` lists them all with what was heard and seen.
- `BRIEF` gives the facts the post must carry (shop, offer, date, link); the
  writer is told never to invent prices, dates, places or offers. `TONE` is
  `friendly`, `fun`, `pro`, `calm` or `bold`.
- Whisper misspells some Thai words, and the small writer copies them. Push the
  script as `<name>.txt` (or subtitles as `<name>.srt`) with the video and it is
  used instead: on the test ad, น้ำพึ่งป่า, กาแฟริป and โฮเมด became น้ำผึ้งป่า,
  กาแฟดริป and โฮมเมด.
- `prod post ... --posttext <project>/posttext` (latest version, or `/v002`)
  sends each platform its own file and takes the YouTube title from the first
  line of `_youtube.txt`; the plan shows every text before anything is sent.
  The files can be edited and pushed, or one passed with `--caption-file`.
- Read every text before posting. Tested on a 20 s Thai ad, a 2 min Thai
  how-to, a picture and a silent 8 s video: the how-to's 5 chapters landed on
  its topics, the ad kept every fact, and the posts came out in Thai with Thai
  hashtags. The small model still gets things wrong: across runs it called a
  golden monkey head a cat, a wolf and a bird, and it may link a picture to the business in `BRIEF` when
  the picture has nothing to do with it. About 1-2 minutes per file plus model
  loading; Whisper runs without retries (they doubled the time on Thai for the
  same words).

### Hiding faces and license plates

```bash
prod push street ~/Movies/walk.mp4 ~/Pictures/parking.jpg
prod ai blur street                          # faces and plates, blurred
prod ai blur street STYLE=pixel KEEP=1       # squares; the speaker left sharp
prod ai blur street WHAT=plates              # plates only
```

- Faces: YuNet (OpenCV, MIT), the finder the other face tools use, on the
  frame and on a copy twice as big for faces under about 20 pixels (only small
  finds are taken from the big copy: there it also sees faces in walls and
  sky). Plates: a YOLOv9 plate finder from open-image-models (ankandrew, MIT,
  28.6 MB, fetched on first use), on the whole frame and, in a big frame, on
  four overlapping quarters. Offline.
- In a video each face and plate is followed from frame to frame: frames where
  it was lost for a moment are filled from the frames around it, and the blur
  starts `HOLD` seconds before it is first seen and stays `HOLD` after. A find
  seen in fewer than 3 frames is taken for a flicker and left alone, unless the
  finder was very sure of it (0.8).
- `STYLE`: `blur` (strong, no detail comes back), `pixel` (big squares,
  about 10 across) or `black`. `PAD` makes each area bigger (hair, ears, the
  plate's frame). `KEEP=1` leaves the biggest face sharp (in a video, the one on
  screen the most): the speaker in a street interview.
- `<name>_check.jpg` shows the frame with the most found: before, each find
  outlined (red a face, yellow a plate) | after. `blur.txt` gives the counts.
- Watch the whole result before posting. A face seen from the side or far away,
  or a plate at a sharp angle or in the dark, can be missed; lower `FACE_SCORE`
  or `PLATE_SCORE` to find more (and blur more that is not one). A face from
  behind is sometimes blurred too.
- Tested on street and parking pictures with people and Thai-style plates, and
  a 12 s 1080p clip that zooms and pans across them: every plate and every face
  turned toward the camera hidden in each frame checked; on the clip about
  110 s (faces on the CPU with all cores, plates on the GPU), so about 9 s of
  work for each second of 1080p video.

### Cutting clips to the beat of a song

```bash
prod push party ~/Movies/a.mp4 ~/Movies/b.mp4 ~/Pictures/c.jpg ~/Music/song.mp3
prod ai beatcut party                          # 9:16, up to 60 s, a cut about every second
prod ai beatcut party EVERY=1 LENGTH=15        # faster: a cut on every beat
prod ai beatcut party TRACK=<library track> ASPECT=16:9 START=30
```

- The song: the one audio file in the project, or `TRACK=` (a file in the
  project or a `prod music` library track). Its beats are found with no model:
  how sharply the sound changes (spectral flux), the tempo from how that
  repeats, the beats placed by dynamic programming (Ellis 2007, as librosa).
  The bar starts on the beat of four with the most kick drum and the biggest
  change of chord. `BPM=` helps when it takes half or double time.
- The video starts on a bar, cuts every `EVERY` beats (auto: shots of about a
  second) and ends on a bar with the song faded out (`FADE`). Each shot comes
  from the next file in turn (name order, or `order.txt` as `assemble`): from a
  video its liveliest part not shown yet (motion measured on a small copy), a
  picture with a slow zoom, in and out by turns.
- `cuts.txt` lists every shot (when it starts in the song, how long, which
  file, from which second). Change the files or seconds, push it back into the
  project and run again: the cut follows it. `beats.txt` has the tempo, bars
  and beats.
- Tested on click tracks at 75-140 BPM (every beat found, within 12 ms; the
  bar found) and on two `prod compose` songs asked for at 120 and 90 BPM (found
  119.4 and 89.5): in the finished video most cuts sit within 13 ms of a drum
  hit (under half a frame). 18 s of 9:16 from five clips in 14 s. A song with no
  steady beat (speech, free time) stops with a message; one with a tempo change
  is cut on its own beats but the tempo line is an average.

### Polishing a screen recording

```bash
prod push demo ~/Movies/demo.mov
prod ai screen demo                            # zooms, a bigger steadier arrow, on a background
prod ai screen demo ASPECT=9:16 BG=blur        # tall, following the action
prod ai screen demo FRAME=0 CURSOR=keep        # only the zooms
```

- Any recording with the pointer in it (QuickTime, the Screenshot app, OBS);
  nothing to install on the Mac. The arrow is found in the picture: the macOS
  arrow and the classic one (older macOS, Windows), at 1x or Retina size,
  light or dark mode, only where the picture moves or where it last was.
- A click is the arrow (or a hand on a link) stopping and the screen changing
  beside it; a new page or a dialog (a big change anywhere) zooms just far
  enough to show all of it. Typing is small changes in one place while the
  pointer is still or hidden (macOS hides it while you type).
- The view eases in to `ZOOM` (a spring, about `EASE` s), follows the pointer
  while in, and eases out `HOLD` s after the last click or key.
  `<name>_zooms.txt` lists every zoom (start, end, x, y, zoom): edit, delete or
  add lines, push it back into the project and run again.
- `CURSOR=smooth` takes the arrow out of the picture and draws a new one
  `SIZE` times bigger along a steadied path; a hand or a text bar is left as
  recorded. `FRAME=1` puts the screen on a background (`BG`: two colours, one
  colour, `blur` or a picture in the project). A narrow `ASPECT` (9:16) crops
  and follows the pointer.
- `<name>_check.jpg` shows the pointer's path, the clicks in red and the
  typing in yellow. A recording without an arrow (a phone) gets no zooms and
  no new pointer; push a `<name>_zooms.txt` to zoom it by hand.
- Tested on recordings made with macOS's own arrow and hand at Retina size
  (2880x1800) and 1x, light and dark mode, a photo behind the pointer, 30 and
  60 fps: every arrow frame found (tip within 1-2 px), every click, page change
  and the typing found, no false ones; a moving test pattern found no pointer.
  A 24 s Retina recording takes about 40 s (1080p out).

### A talking video ready to post, in one job

```bash
prod push talk1 ~/Movies/talk.mov script.txt          # script.txt is optional (spelling of the post text)
prod ai autoedit talk1                                # studio, jumpcut, reframe, captions, posttext, qc
prod ai autoedit talk1 MOOD='calm piano' ASPECT=4:5   # with library music, 4:5
prod ai autoedit talk1 SKIP=studio,reframe STYLE=pop  # keep the sound and the shape
prod post talk1/autoedit --posttext talk1/autoedit    # shows the plan; --yes --now sends it
```

- One queued job runs the tools of the same name in turn, each on the video
  the one before made: `studio`, `jumpcut`, `reframe`, `captions`,
  `posttext`, `music`, `qc`. Each runs in its own process, so the GPU memory
  is freed between them. Intermediate videos are not kept.
- The result is named for its shape (`<name>_9x16.mp4`), so `prod post`
  takes the job as it takes a social job; `--posttext <project>/autoedit`
  sends each platform its own text from the same job.
- Music runs only with a track: `TRACK=`, `MOOD=` (library), or an audio
  file pushed with the video (used as `TRACK`). Without one the step is
  skipped and the log says so.
- Every setting goes to every step; `<STEP>_<KEY>=value` gives it to one step
  only, e.g. `CAPTIONS_MODEL=large-v3 JUMPCUT_MODEL=large-v3-turbo`.
- A pushed `<name>.srt` is not used (the cuts change its times); a script
  `<name>.txt` fixes the post text's spelling, not the captions'.
- `steps.txt` has the time of each step: a 21 s clip took 108 s (posttext 74 s
  of it), 9:16 out, -14 LUFS, qc passed for every platform.

### An article and a newsletter from a video

```bash
prod push talk1 ~/Movies/talk.mov script.txt        # script.txt is optional (spelled as written)
prod ai article talk1                               # Thai article + newsletter + SEO details
prod ai article talk1 TEXT_LANG=en LENGTH=long BRIEF='Ban Doi Coffee, LINE @bandoi'
prod ai article talk1 KIND=newsletter               # only the email
prod ai article mylive SHOP=bandoi                 # misheard words fixed with the shop's list
```

- Whisper writes down what is said (or the pushed `<name>.txt` / `<name>.srt`
  is used); Qwen3-4B (4-bit, the model of `prod ai posttext`) writes a
  Markdown article: a title, an opening, 3-6 sections with headings and a
  closing, with the brief's call to action. It is told to use only what is
  said and the brief, and to keep every number as said.
- `<name>_article.html` is the same article as a page, to paste into a blog;
  `<name>_1.jpg`..`_3.jpg` are frames from the video (20/50/80 %), placed in
  the article (`WITH_PICTURES=0`: none). `<name>_meta.txt` has an SEO title, a
  URL slug, a meta description and tags. `<name>_newsletter.txt` starts with
  `Subject:` and `Preview:` lines, then a short email.
- `article.txt` ends with any number in the article or email that was never
  said (Thai number words like สิบสอง count as said): check those first.
- A talk of more than about 6,500 characters is summed up in parts of 5,000
  first, then written from the notes, so long talks keep their order and
  details. Audio files (a podcast) work too.
- Times: a 65 s talk took 171 s (Whisper 21 s, writing 136 s); with a pushed
  script and `LENGTH=short` 59 s; written from notes in 4 parts, `LENGTH=long`,
  261 s.

### Joining clips into one video (intro, outro, lower third)

```bash
prod push talk1 ~/Movies/talk.mp4 ~/Movies/broll.mp4 ~/Pictures/slide.png
prod ai assemble talk1                         # name order, brand intro/outro, cross-fades
prod ai assemble talk1 TITLE='ตอนที่ 1|เริ่มต้นตัดต่อ' NAME='Book Chaowalit|ผู้ก่อตั้ง'
prod ai assemble talk1 ASPECT=9:16 XFADE=0 INTRO=0   # tall, straight cuts, no intro
prod pull talk1/assemble                       # talk1_edit.mp4, chapters.txt, edit.txt
```

- Order: file names, or `order.txt` in the project (push it like a clip): one
  file per line, and after it, if wanted, that clip's lower third, `|` between
  its two lines: `talk.mp4 | Book Chaowalit | ผู้ก่อตั้ง`. Lines starting with
  `#` are skipped.
- Intro and outro: `intro.*` / `outro.*` in the project, else `intro.mp4` /
  `outro.mp4` in the brand kit (`~/art/brand/<name>/`), else a 2.5 s card with
  the kit's logo on black (`TITLE` under it on the intro; with no logo the
  title alone, as big as fits, at most 10% of the short side); no logo and no
  `TITLE`: none. `INTRO=0` / `OUTRO=0` leave them out.
- Every piece is fitted to one size and frame rate: `ASPECT=auto` takes the
  shape of the first video (or `16:9`, `9:16`, `1:1`, `4:5`), `RES=1080` the
  short side, `FPS=` the rate (default: the first video's, at most 60). A clip
  of another shape gets `FIT=blur` (whole picture on a blurred copy of itself),
  `crop` or `pad`. A picture stays `STILL=4` s; a clip with no sound gets
  silence.
- Transitions: `XFADE=0.3` s of ffmpeg `xfade` (`TRANSITION=fade`, `fadeblack`,
  `slideleft`, `wipeleft`, `circleopen` ...) with a matching sound cross-fade;
  `XFADE=0` joins with straight cuts.
- Lower third: a dark box with a bar in the brand colour (yellow when the kit
  is white or there is none), the name in white and the second line in the
  colour, sliding in at `LOWER_AT=1` s into the clip for `LOWER_FOR=4` s; on a
  tall video it stays above the bottom fifth (the app's buttons). `NAME=` puts
  one on the first clip without an `order.txt`.
- The sound is evened out to `LUFS=-14` (`off`: as it is). NVENC, x264 when
  NVENC fails.
- `chapters.txt` is ready for a YouTube description: the start of each clip,
  named after its file (rename them), first at 0:00, a clip that starts less
  than 10 s after the last chapter joined to it (YouTube's rules; it shows
  chapters only from 3). `edit.txt` lists every piece, where it starts and its
  length.
- Run `jumpcut` on talking clips first, and `music` or `captions` on the
  joined video afterwards.

### Editable timelines for other editors (Final Cut, Premiere, Resolve, Avid)

Every tool that cuts or joins video also writes the edit as a timeline, so
the cut can be opened and changed in an editor instead of starting again from
the MP4: `jumpcut`, `textcut`, `multicam`, `broll`, `clips`, `beatcut` and
`assemble` put a `timeline/` folder next to their video.

| File | Opens in |
|---|---|
| `<name>.fcpxml` | Final Cut Pro (File > Import > XML), DaVinci Resolve (FCPXML 1.10) |
| `<name>.xml` | Premiere Pro (File > Import), DaVinci Resolve, Avid via Resolve (Final Cut 7 XML) |
| `<name>.otio` | OpenTimelineIO tools; Resolve 18.5+ (File > Import > Timeline) |
| `<name>.edl`, `<name>_V2.edl`, `<name>_A1.edl` ... | Any editor, Avid, colourists and online houses (CMX3600, one file per track) |
| `media/` | The source clips the timeline uses (hardlinks on WSL: no extra space) |
| `README.txt` | How to open each file (English and Thai) |

```bash
prod ai jumpcut talk1 && prod pull talk1/jumpcut   # pull points the timelines at ~/Production/.../timeline/media
prod handoff talk1/jumpcut --zip                   # ~/Production/handoff/talk1+jumpcut(.zip) for a client or editor
prod relink ~/Desktop/talk1+jumpcut                # after moving a pulled folder elsewhere
```

- What is in it: the cuts at the source's own frames and timecode, the
  original clips (not re-encoded), b-roll and lower thirds on the tracks above
  (a lower third is a ProRes 4444 `.mov` with transparency), the music on its
  own audio track, chapter markers (`assemble`) and a marker on every bar
  (`beatcut`). `multicam` puts each camera's shots on V1 and the mixed sound
  on A1; `clips` gives each short clip its own 9:16 timeline (the crop is the
  editor's: the tool's face-following crop is not in it).
- What stays in the MP4 only: cross-fades, the loudness pass, burned-in
  captions, colour grades and the face-following crop. Add them in the editor.
- `prod handoff` copies the job (APFS clones: instant, no extra space), leaves
  out the job's own working files, writes a README for the receiver and points
  the timelines at the copy. Sending it is still the owner's call.
- A source of another frame rate (a 60 fps camera in a 30 fps cut) keeps its own
  in-frame in the FCPXML and the OTIO file. Final Cut 7 XML and EDL count in
  the cut's frames, so there the in-point is rounded to the nearest one.
- `prod deliver` sends the timelines and what the tool made for them
  (`timeline/media/made`: lower thirds, logo cards, held frames), never the
  uncut footage; `prod handoff` is for an editor who needs that too.
- `timeline/media` (the whole, uncut source files) is never uploaded to R2, so
  it is not in `prod gallery` or a share link: it stays on WSL and comes to
  the Mac with `prod pull`. A job brought back with `prod restore` after
  `prod clean` has its timelines but not that folder. `prod clean` says when
  a job holds the last WSL copy of its footage, and `prod clean mac` keeps a
  pulled job whose footage is no longer on WSL.
- `TIMELINE=0` on a job skips the timeline.

### Smoother motion and larger video

`prod push clip1 walk.mp4`, then `prod ai smooth clip1` (30 fps to 60 fps) or
`prod ai vupscale clip1` (2x the size). Both keep the sound (copied; Vorbis and
other sound that does not fit an `.mp4` becomes AAC), write H.264 `.mp4` with
NVENC (x264 when NVENC fails), and turn phone video upright.

- `smooth` makes the frames between the real ones with RIFE; the real frames
  stay as they were. `FPS=` sets the new rate (`FPS=59.94` gives 60000/1001),
  and a clip already at that rate or faster is skipped. `SLOW=4` makes 4x the
  frames and plays them at the source rate: 4x slow motion, without sound.
- Where two frames differ a lot (a cut to another scene), no in-between frame
  is made: the nearer real frame is repeated, so cuts stay sharp. Lower
  `SCENE` if a cut still shows a blend; raise it if fast motion stutters.
- Fast motion, thin objects and text crossing each other can still warp a
  little; check the result before you use it.
- `vupscale` works frame by frame with the small Real-ESRGAN video models
  (`realesr-general-x4v3`; `MODEL=anime` uses `realesr-animevideov3`).
  `SCALE=2` is made at 4x and scaled down. Neither tool writes more than 4K
  (3840x2160, or 2160x3840 upright): larger results are skipped with a note.
- Measured on the RTX 3050, frames written per second: `smooth` 1080x1920 at
  17/s, 3840x2160 at 5/s; `vupscale` 480x270 to 1920x1080 at 15/s, 360x640
  to 720x1280 at 9/s, 1080x1920 to 2160x3840 at about 1/s (4 s of 30 fps
  video took 2 minutes). Keep `vupscale` to short clips: a minute at 4K
  output is about half an hour on the GPU.
- Models (about 30 MB) download on first use into `~/.cache/prod/models`
  (`rife/`, `realesrgan/`), checked by SHA-256. RIFE weights come from the
  vs-rife releases; its network is in `wsl/prod_rife.py` (MIT, Practical-RIFE
  and vs-rife). Real-ESRGAN is BSD-3-Clause.

### Steadier handheld video

`prod push walk walk.mp4`, then `prod ai stable walk`: `walk_stable.mp4` with
the sound as it was, and `walk_compare.mp4`, before and after side by side.
ffmpeg's vid.stab measures the shake in one pass and moves each frame against
it in a second, along a camera path smoothed over `SMOOTH=30` frames each
side. It runs on the CPU (about twice real time for 1080x1920) and does not
wait for the GPU.

- `ZOOM=auto` zooms in just enough that moved frames never show an edge, so a
  little of the sides is lost; `ZOOM=0` keeps the full frame and shows black
  where it moved; `ZOOM=5` zooms a fixed 5%.
- Lower `SMOOTH` keeps more of a deliberate pan or walk; higher is steadier.
  `TRIPOD=1` locks the shot still, for one meant not to move. `SHAKY=8`
  for very shaky footage.
- It follows details in the picture: smooth, dark or blurred shots give it
  less to hold on to. Tested on a still picture shaken by hand-like motion
  (drift, jitter and tilt): frame-to-frame movement (95th percentile) went
  from 14.3 px to 3.9 px, and what is left is the slow drift, kept as camera
  movement; a soft, low-detail render went only from 16 px to 9 px.

### Thai voice-over from a script

`prod push app app.mp4 app_vo.txt`, then `prod ai voiceover app`: the script in
`app_vo.txt` (or `vo.txt` for every video of the project) is read aloud by
`prod tts` and laid over the video from `START=0.5` s, as `app_vo.mp4`. A video
shorter than its voice holds its last frame until the voice ends. `MIX=over`
keeps the video's own sound under the voice at `ORIGINAL=-18` dB; the default
`replace` suits a silent or noisy screen recording. `app_vo.srt` holds what is
said, timed to the video: `prod ai captions` uses it instead of Whisper, so the
captions spell the words as the script does. Videos without a script are left
out. `ENGINE`, `VOICE`, `MOOD`, `SPEED`, `SEED` as `prod tts`.

### Photo tools: HDR, panorama, focus stack, culling, retouching, RAW

Free, on the CPU (OpenCV, `rawpy` for RAW). Push the pictures, then:

| Command | What it does | Output |
|---|---|---|
| `prod ai hdr <project> [GROUP=auto\|3]` | Bracketed shots (dark, normal, bright) into one picture with detail in the shadows and the sky. Hand-held shots are lined up first (AlignMTB), then fused (Mertens). `GROUP=3` makes one picture from every three in name order. | `hdr.jpg` (or `hdr_01.jpg` ...) |
| `prod ai panorama <project> [MODE=panorama\|scans]` | Overlapping shots (about a third each) stitched into one wide picture, the black edges cut off. `MODE=scans` is for flat things shot from above (documents, walls). | `panorama.jpg` |
| `prod ai focusstack <project> [ALIGN=1]` | Shots focused at different depths into one picture sharp from front to back (product and macro photos): each pixel from the shot where it is sharpest. | `focusstack.jpg` |
| `prod ai cull <project> [BLUR=100] [SAME=6]` | Sorts a shoot. Near-duplicates keep only the sharpest. Blurred, too dark (`DARK=25`) and too bright (`BRIGHT=235`) shots go apart. Nothing is deleted: the folders hold links. | `keep/`, `blurred/`, `duplicates/`, `dark/`, `bright/`, `cull.txt` (each file's sharpness and brightness) |
| `prod ai retouch <project> [STRENGTH=0.8]` | Each picture's white balance, exposure and contrast set by itself, a light denoise and sharpening (`DENOISE=0`, `WB=0` to leave either alone). | `<name>_retouch.jpg`, a before / after `<name>_compare.jpg` |
| `prod ai raw <project> [WB=camera\|auto] [BRIGHT=1.0]` | Camera RAW files (CR2, CR3, NEF, ARW, DNG, RAF, ORF, RW2 ...) developed with LibRaw. | `<name>.tif` (16-bit), `<name>.jpg` |

To fix old photos, chain them: `prod ai retouch`, then `prod ai face`, then `prod ai upscale`.

### Video finishing: proxies, scenes, green screen, tracking, layers, old video, credits

Free, on the CPU (ffmpeg and OpenCV). Push the videos, then:

| Command | What it does | Output |
|---|---|---|
| `prod ai proxy <project> [SHORT=540] [FORMAT=mp4\|prores]` | Small copies of big videos for editing on a slow computer or sending to another editor: same length, frame rate and sound, a keyframe every second. | `<name>_proxy.mp4` (or `.mov`), `proxy.txt` |
| `prod ai scenes <project> [THRESHOLD=0.3] [MIN=1] [SPLIT=1]` | Every cut (change of shot): the list with times, a contact sheet of each scene's first frame; scenes under `MIN` seconds join the one before. `SPLIT=1` cuts each scene into its own clip. | `<name>_scenes.txt`, `<name>_scenes.jpg`, `<name>_scene01.mp4` ... |
| `prod ai chromakey <project> [COLOR=auto] [SIMILARITY=0.12] [BLEND=0.08] [SPILL=1] [BG=..]` | A green or blue screen taken out. The screen's colour is read from the frame's edges; the green glow on hair is taken off (`SPILL=0`: not, for yellow things, which it turns orange). `BG=#hex` or a picture or video in the project lays it over a new background. For people in front of any background use `prod ai rmbg` (AI). | `<name>_key.mov` (ProRes 4444 with transparency), `<name>_keyed.mp4`, `<name>_key_check.jpg` |
| `prod ai track <project> BOX=x1,y1,x2,y2 [AT=0] [ATTACH=logo.png] [FOLLOW=all]` | Follows the thing in `BOX` (percent of the frame, at second `AT`) forwards and back: place, size and turn (`FOLLOW=scale` or `move` for less). `ATTACH` pins a picture from the project over it. It follows texture: a plain wall, a fast blur or a thing that leaves the frame is held where it was last seen and drawn red in the check video. | `<name>_track.csv`, `<name>_track.mp4`, `<name>_tracked.mp4` |
| `prod ai composite <project>` | Lays pictures and videos over a video. One layer: push `<name>_over.png` (or `.mov` with transparency, `.mp4`) and set `POS`, `SCALE`, `WHEN`, `OPACITY`, `BLEND`, `FADE`, `MARGIN`. Several: a `<name>_layers.txt`, one layer a line, first at the bottom: `logo.png \| pos=top-right \| scale=0.15`. `pos` is a corner or side, `center`, `fill` or `x,y` in percent; `blend` is normal, screen, add, lighten, multiply, darken, overlay or softlight. | `<name>_comp.mp4`, `<name>_comp_check.jpg` |
| `prod ai restorevideo <project> [DENOISE=4] [COLOR=0.7] [SHARPEN=0.6]` | Old or poor video cleaned: the comb lines of tape video (measured; `DEINTERLACE=1\|0`), noise, flicker (`DEFLICKER=0`), banding (`DEBAND=0`) and faded or tinted colour. Bigger: `prod ai vupscale`. | `<name>_restored.mp4`, `<name>_compare.mp4` |
| `prod ai credits <project> [ASPECT=16:9] [SECONDS=auto] [BG=#101010] [THEME=dark] [HOLD=3]` | Rolling end credits from a pushed `credits.txt`: `# title`, `## section`, `role \| name`, a line on its own, `logo: logo.png`, empty lines for gaps and `end: thanks for watching`, which stops in the middle, holds and fades. It moves whole pixels a frame, so it never judders. A sound file in the project plays under it. | `credits.mp4`, `credits_alpha.mov` (transparent, for Final Cut Pro), `credits_check.jpg` |

### Sound finishing: mixing, mastering, EQ, dynamics, sync, foley, ambience, MIDI

Free, on the CPU (ffmpeg, numpy and scipy). A video keeps its picture (copied as it is); only its sound changes.

| Command | What it does | Output |
|---|---|---|
| `prod ai mix <project> [DUCK=10] [LUFS=-14]` | The project's sound files mixed into one track. A `mix.txt` sets each track, a line each: `voice.wav \| role=voice`, `music.mp3 \| role=music \| gain=-8 \| loop \| fade=2`, `door.wav \| start=12.5 \| pan=0.6` (gain dB, pan -1 to 1, start and fades in seconds, `cut=start-end`). Music dips `DUCK` dB while a voice track speaks. | `mix.wav` (24-bit), `mix.mp3`, `mix.txt` (each track's level) |
| `prod ai master <project> [STYLE=music\|podcast\|voice] [LUFS=-14] [WIDTH=1]` | A finished track made ready to publish: tone, glue compression, stereo width (music), loudness (`-14` for YouTube, Spotify and social, `-16` for podcasts), peaks under -1 dBTP checked at 4x the sample rate. | `<name>_master.wav` and `.mp3` (a video: `_master.mp4`), `<name>_ab.mp3` (10 s before, a beep, 10 s after) |
| `prod ai eq <project> [EQ=voice] [BANDS=100:-3:1,3000:+2:1.5] [HIGHPASS=80] [LOWPASS=]` | Tone: presets voice, warm, bright, bass, demud, telephone, flat, and your own bands (Hz:dB:Q). | `<name>_eq.wav` (a video: `.mp4`), `<name>_eq_spectrum.png` (before grey, after yellow) |
| `prod ai compressor <project> [PRESET=voice\|music\|gentle\|heavy]` | Loud and quiet parts closer together; the level is kept. `THRESHOLD`, `RATIO`, `ATTACK`, `RELEASE`, `KNEE` set it by hand. | `<name>_comp.wav`; the loudness range before and after is printed |
| `prod ai deesser <project> [AMOUNT=0.6] [FREQ=0.5]` | Sharp s, ch and sh sounds softened. | `<name>_deess.wav`; how much quieter the sharpest s sounds got |
| `prod ai audioalign <project> [REF=name] [SOUND=name]` | Recordings of the same moment lined up (a camera and a recorder, several mics), found by cross-correlation; a recorder whose clock runs a little fast or slow is stretched to match (`DRIFT=0`: not). When the reference is a video, it gets the recorder's sound. | `<name>_aligned.wav` each, `align.txt` (offsets, how sure, drift), `<video>_synced.mp4` |
| `prod ai foley <project> [AUTO=cuts] [WHOOSH=whoosh.wav]` | Sounds laid on a video at set times, under its own sound, from `<name>_foley.txt`: `2.5 \| door.wav \| gain=-3 \| pan=0.4`. `AUTO=cuts` puts the whoosh at every cut. Make the sounds with `prod sfx`. | `<name>_foley.mp4`, `<name>_foley.txt` |
| `prod ai soundscape <project> [SCENE=rain,wind] [SECONDS=60] [LUFS=-24] [SEED=1]` | An ambience bed of any length that loops without a seam: built-in rain, wind, ocean, stream, fire, night, city and room (simple synthetic sounds), and your files from a `soundscape.txt`: `cafe.wav \| gain=-12` loops under, `bird.wav \| every=5-12 \| pan=random` plays now and then. | `soundscape.wav`, `soundscape.mp3`, `soundscape.txt` |
| `prod ai midi <project> [BPM=120] [QUANT=0\|16] [PROGRAM=0]` | A hummed, sung or played melody (one note at a time) written as `<name>.mid` for GarageBand, Logic or any DAW; a pushed `.mid` played back; a `melody.txt` (`BPM 100`, `C4/4 E4/8 G4/8 r/4 C4+E4+G4/2.`) made into MIDI. No new packages. | `<name>.mid`, `<name>_notes.txt`, `<name>_preview.wav` |

### Brand and print documents: guideline, moodboard, catalog, brochure, stationery

Free, on the CPU, in the brand look (prod brand); Thai text breaks between words.

| Command | What it does | Output |
|---|---|---|
| `prod ai brandguide <project> [BRAND_NAME='..'] [TAGLINE='..']` | A brand guideline from the kit or a pushed `logo.png`: the logo on light, brand and dark backgrounds, its clear space and smallest size, what not to do with it, the colours (main, secondary, accent, dark, light) with HEX, RGB, a rough CMYK, tints and which text colour reads on each, the type sizes, and a post and a name card as examples. | `brandguide.pdf`, `brandguide_01.png` ..., `brand_colors.css`, `brand_colors.json` |
| `prod ai moodboard <project> [TITLE='..'] [WORDS='a, b'] [SIZE=wide\|A3\|square] [COLORS=6]` | The pictures in columns with their main colours (k-means) and HEX codes. | `moodboard.jpg` (and `.pdf` for A3), `palette.txt`, `palette.css` |
| `prod ai catalog <project> [COLS=2\|3]` | A product catalog from `catalog.txt`: `# title`, `sub:`, `info:`, `## section`, `- name \| price \| description \| picture.jpg \| code`. A cover from the first picture, a page per section's 6 (or 12) products, page numbers. | `catalog.pdf`, `catalog_01.png` ..., `catalog_sheet.jpg`, `print/` (CMYK, 3 mm bleed) |
| `prod ai brochure <project>` | A tri-fold A4 brochure (roll fold) from `brochure.md`: six panels split by `---` in reading order (1 cover, 2-4 inside, 5 the flap seen on opening, 6 the back), each with `# heading`, `sub:`, lines (`- ` for points) and `image:`. The folding-in panel is 3 mm narrower. | `brochure_outside.png`, `brochure_inside.png`, `brochure_preview.jpg` (folds dashed), `brochure.pdf`, `print/` |
| `prod ai stationery <project>` | From `stationery.txt` (the `namecard.txt` lines): an A4 letterhead, a Word template with the same header and footer (Sarabun font), a DL envelope and an email signature. | `letterhead.pdf`, `letterhead.docx`, `envelope_dl.pdf`, `signature.html` |

### Design assets: box, icons, patterns, signs, grids, contact sheets, old photos

| Command | What it does | Output |
|---|---|---|
| `prod ai packaging <project> [SIZE=60x40x120]` | A straight tuck-end box (width x depth x height, mm): the dieline with cut lines red and folds dashed blue, the artwork `front.png`, `back.png`, `left.png`, `right.png`, `top.png`, `bottom.png` on its panels (missing ones in the brand colour, the logo on the front), 3 mm bleed. Print it at full size and fold a sample before ordering. | `box_dieline.svg` and `.pdf`, `box_flat.png`, `box_print.pdf` (CMYK), `box_mockup.jpg` |
| `prod ai iconset <project> [BG=#hex\|none] [PAD=0.12]` | Every icon from one logo (best 1024 px): favicon, Apple touch, Android (and maskable, inside the safe circle), iOS and App Store, macOS (`.icns`), Windows tiles, a web manifest and the `<head>` lines. | `icons/`, `icons_sheet.jpg` |
| `prod ai pattern <project> [LAYOUT=halfdrop] [TILE=1200] [SCALE=0.35]` | A seamless pattern from motifs (PNG with transparency): grid, halfdrop, brick, mirror or scatter (`SEED`). `PHOTO=1` makes each photo a seamless texture instead. | `pattern_tile.png`, `pattern_preview.jpg` (3 x 3), `pattern_A3.png` |
| `prod ai signage <project> SIGN=rollup,banner [TITLE=..] [PRICE=..]` | Shop signs at their real sizes, laid out by `prod ai layout` and made print-ready at the resolution sign shops use: rollup 85x200 cm, xstand 60x160, banner 300x100 (vinyl), aframe A1, poster A2, window 60x90, tabletent 10x15 a side (printed 10x30, folded), shelf 10x7. | `<name>_<sign>.jpg`, `print/`, `signage.txt` |
| `prod ai grid <project> [GRID=post,story,web] [BASE=16] [SCALE=major-third]` | Layout grids (columns, gutters, margins, baseline) for post, story, square, wide, web, mobile and A4, and a type scale in the brand font. | `grid_<name>.png` (transparent) and `.svg`, `grids.txt`, `typescale.png`, `typescale.css` |
| `prod ai contactsheet <project> [COLS=4] [ROWS=5]` | Numbered A4 pages of the pictures with their file names, for a client to answer with numbers. | `contactsheet.pdf`, `contactsheet_01.jpg` ..., `contactsheet.txt` |
| `prod ai restorephoto <project> [STRENGTH=0.6] [COLOR=1] [FACE=0]` | Old photos: scratches, cracks and dust found and filled, faded colour and contrast brought back, a colour cast and noise taken off; a black and white photo stays so. `FACE=1` sharpens faces too (`prod ai face`, GPU). | `<name>_restored.jpg`, `<name>_mask.png`, `<name>_compare.jpg` |

### Animation: keyframes, logo intros, Lottie, kinetic text, explainers, 2D characters

Free, on the CPU. Each writes an MP4 on a background, a transparent ProRes 4444 `.mov` for Final Cut Pro and a check sheet.

| Command | What it does | Output |
|---|---|---|
| `prod ai keyframe <project>` | Layers moved by a pushed `keyframes.txt`: a header (`size 1080x1920 fps 30 length 4 bg #101010`), layers (`layer logo = logo.png`, `layer t = text "สวัสดี" size=120 color=#ffffff bold width=900`, `layer box = rect 600x120 color=#ff5a36 radius=60`) and time lines (`0.6 logo scale=1.1 opacity=1 ease=back`) setting x, y (px or %), scale, rot, opacity and reveal; what a line leaves out keeps its value; eases linear, in, out, inout, back, bounce. A sound file plays under the MP4. | `keyframes.mp4`, `keyframes_alpha.mov`, `keyframes_check.jpg`, `keyframes.json` (Lottie), `keyframes_lottie.html` |
| `prod ai logomotion <project> [STYLE=pop] [TAGLINE='..'] [ASPECT=16:9] [OUTRO=1]` | A logo intro from `logo.png` (or the brand kit): pop, slide, wipe, spin, drop, fade, or `all`. | `logo_<style>.mp4`, `_alpha.mov`, `.gif`, `.json` (Lottie) |
| `prod ai lottie <project> [STYLE=pop]` | Lottie JSON for websites (lottie-web), iOS and Android, from a `keyframes.txt` or a `logo.png`. Pictures are embedded; every value is keyed per frame. `reveal` is not carried (that layer shows whole). | `<name>.json`, `<name>_lottie.html` |
| `prod ai kinetictext <project> [STYLE=pop\|slide\|stack] [WPS=2.5] [ASPECT=9:16]` | Kinetic typography from `text.txt` (a line per screen) or `TEXT='..\|..'`: each word pops, slides or stacks in; Thai breaks between words; words written `*like this*` take the `ACCENT` colour; a pushed voice sets the length and plays under it. | `kinetic.mp4`, `kinetic_alpha.mov`, `kinetic_check.jpg` |
| `prod ai explainer <project> [ASPECT=16:9] [MUSIC=song.mp3]` | An explainer from `explainer.txt`, a scene a line: `4 \| heading \| picture.png \| point \| point` (seconds optional). Headings slide in, the picture pops, points follow, scenes fade; a narration (`narration.*` or the first sound file) stretches the scenes to its length, `MUSIC` lies under it. | `explainer.mp4`, `explainer_alpha.mov`, `explainer_check.jpg` |
| `prod ai character2d <project> [MOVE=idle\|wave\|nod\|talk\|dance\|all] [SECONDS=4]` | A 2D character from its parts exported as full-canvas PNGs (`body.png`, `head.png`, `arm_l.png`, `arm_r.png`, `leg_l.png` ...): pivots at the neck, shoulders and hips are found (or set in `rig.txt`: `head pivot=540,700 parent=body`); `eyes_closed.png` blinks, `mouth_open.png` opens with a pushed voice for `talk`. | `char_<move>.mp4`, `_alpha.mov`, `.gif`, `char_rig.jpg` (the pivots) |
| `prod ai anime <project> [LAYERS=0] [FORCE=1]` | An anime shot from parts named in `anime.yaml` (see below). Change one part: only the shots that use it are made again. | `<shot>.mp4` or `.png`, `<project>_anime.mp4`, `cels/`, `effects/`, `looks/`, `layers/`, `psd/`, `sheets/`, `acting/`, `anime.json`, `anime.txt` |

#### A story played by a stickman (`prod ai stickman`)

`prod ai stickman <project> [OK=1|COLORS=1|PREVIEW=1|SEEN=1|WATCH=1|RECORD=1|DRAW=<shot>|ANIMATIC=1|SHEET=1] [INTO=en] [MASTER=1] [HDR=1] [CINEMA=1] [SAMPLES=40] [QUALITY=0.67] [LUFS=-14] [FORCE=1]` makes a finished
clip from one text file, so a new episode needs words and moves, not new code:

```yaml
# stickman.yaml, pushed to the project (a voice or a song it names goes with it)
size: 1080x1920
place: {kind: street, time: night}     # street, room, office, cafe, city, map, studio (color: "#f2b632"); night, dusk, day
music: {make: "playful quirky ukulele", bpm: 112}   # made by ACE-Step; or music: song.mp3
shots:
  s01: {seconds: 3.5, do: walk, camera: side, say: "วันเงินเดือนออก"}
  s02:
    seconds: 3
    camera: close
    do: [{move: stand, hold: phone}, {at: 1, move: shock, hold: phone}]
    say: [{text: "เช็กยอดสักหน่อย", to: 1}, {at: 1.2, text: "เหลือ 27 บาท?!", color: "#ffd030"}]
  s03: {voice: s03.wav, do: sit, say: "เพิ่งวันที่ 3 เอง..."}   # as long as the voice
  s04: {seconds: 2.4, do: cry, zoom: 1, sound: [{at: 1, play: sad}], say: "ไม่เหลือแล้ว"}
```

- Moves: stand walk run wave cheer shock sit point think talk listen type drink eat give take sleep fall laugh cry
  dance (`type` brings a desk with a laptop, `sleep` a bed). Moods: calm happy sad angry worried shocked sleepy.
  The eyes blink by themselves.
- `hold`: phone money cup burger bag box sign (its words: `sign: "ลดราคา"` on the shot). `fx`: exclaim question
  sweat tears zzz. `zoom: 1.2` jumps in on the face at that second.
- The moves make their own sounds (steps, a fall, keys, ...); `sounds: off` leaves them out. More on a shot:
  `sound: [{at: 1.2, play: cash, level: -3}]` with step thud whoosh pop ding keys sip bite boing cash sad tada, or
  a pushed file. They are computed in `wsl/prod_stickman_sounds.py`, so there is no licence to clear.
  To be afraid of: `creak` (an old door; the place `ruin` has it by itself, softly, in shots over 2.3 s), `whisper` (a voice without words),
  `heart` (one beat), `laugh` (low and slow), `knock` (three times on a door), `breath` (in and out, close to the ear) and `lid` (the tin lid of a dustbin). `every` and `until` play a sound again and again: `{play: heart, every: [1.0, 0.45], until: 6}` is a
  heart that beats faster and faster. What has begun is heard to its end, also into the next shot.
  Cameras: side front close wide. A shot can have its own `place`, and `at` (metres) picks another spot of it.
- `PREVIEW=1` first: three small pictures a shot in `preview.jpg`. The full render takes about 7 s a frame.
- Each shot is a part, as in `prod ai scene`: new words, voice or music do not render any picture again.
- `<project>_stickman.mp4` is the clip; `shots/<shot>.mp4` has no captions, `shots/<shot>.blend` opens in
  Blender with every frame keyed, `captions.ass` holds the words.
- A shot with a `voice` moves its mouth to what is said (Whisper listens, as in `prod ai anime`; `language: en`
  or `ja` when it is not Thai). `words/<voice>.srt` holds what was heard: correct it and push it when the mouth
  is wrong. `lips: loud` goes by the loudness alone, `lips: off` leaves the mouth to the mood.
- Two who talk to each other: `talk:` on a shot lists who says what, in order; the time, both mouths, who listens,
  the cuts of the camera and the captions (a colour for each) follow from it:

  ```yaml
  friend: {skin: "#ffd98a", scarf: "#2f7de1", wear: cap}   # or clothes: outfit: office, hair: short (below)
  shots:
    s01:
      talk:
        - {who: me, voice: a1.wav, text: "ยืมเงินหน่อยสิ", mood: happy}
        - {who: friend, voice: b1.wav, text: "อีกแล้วเหรอ", mood: angry, do: point}
        - {who: me, text: "ครั้งสุดท้ายแล้ว", mood: sad}    # no voice: the mouth moves by itself
    s02: {seconds: 2, do: give, friend: {do: take}}         # no words: friend says what the second one does
  ```

  `pitch: 5` on `friend` (or `character`) makes that voice higher, in semitones: one person can speak both.
  A line can have its own `at`, `seconds`, `do`, `mood`, `hold`, `fx`, `color` and `camera` (me, friend or both).
  `camera: talk` (by itself) shows both, then each who speaks; `close` always who speaks; the others both. Who says
  what and when is in `wsl/prod_stickman_talk.py`.
- A crowd around the characters: `crowd: 40` on a shot, or

  ```yaml
  shots:
    s01: {seconds: 3, do: walk, camera: wide, crowd: 45}                       # they walk past, both ways
    s02: {seconds: 3, do: wave, camera: crowd, crowd: {count: 80, as: street}} # seen from above
    s03: {seconds: 3, camera: side, crowd: {count: 14, as: queue}}             # the character waits in the line
    s04: {seconds: 3, do: dance, camera: wide, crowd: {count: 20, as: around, do: [cheer, laugh]}}
    s05:                                                                       # a share of 100 people
      seconds: 3
      place: {kind: studio, color: "#2a6f97"}
      camera: crowd
      crowd: {count: 100, as: grid, rest: "#9aa3ad", groups: [{count: 22, at: 1, color: "#ff8a1f", do: wave}]}
  ```

  `do` (a move or a list), `mood`, `hold`, `outfit` (a name or a list; mixed by itself), `columns` (10) and `seed`.
  A group turns into its colour at that second, the others into `rest`. At most 300 in a grid, 24 in a queue; when
  there is no room for all, it says for how many there is. They do not speak. They are copies of at most about 24 moving
  bodies (`wsl/prod_stickman_crowd.py`), so 100 people cost little more than 30.
- A small city by a river, and maps the character stands on. `camera: above` looks down on it, `camera: fly`
  comes down from there to the character; the other cameras stay with the character:

  ```yaml
  shots:
    s01: {seconds: 4, place: {kind: city, time: dusk}, camera: fly, do: wave}
    s02:                                                     # one house in five turns red
      seconds: 3
      place: {kind: city, time: day}
      camera: above
      city: {rest: "#9aa3ad", groups: [{share: 20, at: 1, color: "#e23b3b"}]}
    s03:                                                     # of: thailand (77 provinces) or world
      seconds: 3
      place: {kind: map, of: thailand, time: day}
      camera: above
      map: {stand: โคราช, rest: "#9aa3ad", areas: [{name: กรุงเทพ, at: 0.5, up: 6, label: "1 ใน 3"}, {name: เชียงใหม่, people: 12}]}
    s04: {seconds: 4, place: {kind: map, of: world}, camera: fly, map: {stand: ไทย, areas: [{name: ญี่ปุ่น, up: 2}]}}
  ```

  An area has a `name` (Thai, English or its ISO code), and `at` that second its `color` (none keeps the land's own),
  `up` (metres it rises, to 6) and `label`; `people` (as many as fit, to 60, with `do` and `mood`) stand on it. `stand` is where the
  character is, `rest` the colour of all others, `show: [ไทย, ญี่ปุ่น]` brings the camera above close to these.
  A neighbour that is up can hide the character from the cameras near the ground: use `above` for it.
  Two `up` say which is more, not how much: put the figure in the label. The borders are Natural Earth's (public
  domain; the world shows who runs a place and takes no side in a dispute), made small by
  `wsl/prod_stickman_borders.py`; what is where is in `wsl/prod_stickman_city.py` and `wsl/prod_stickman_map.py`.
- Charts and numbers that run:

  ```yaml
  shots:
    s01: {seconds: 3, do: shock, number: {to: 416574, after: "คนเกิดในปี 2568"}}   # over any shot
    s02:                                                     # a chart needs the studio and has its own camera
      seconds: 4
      do: point
      place: {kind: studio}
      chart: {title: "ปี 2568", data: [{label: "เกิด", value: 416574}, {label: "ตาย", value: 559684, color: "#dd2e1a"}]}
    s03:
      seconds: 4
      place: {kind: studio}
      chart: {kind: line, title: "เด็กเกิดต่อปี", data: [{label: "2566", value: 517934}, {label: "2567", value: 462240}]}
  ```

  `kind` is `bars` (to 6), `line` (to 12 points) or `pie` (to 6; the shares are worked out and rounded). The parts grow one
  after another and their numbers run to the exact value; `at` on the chart or on a bar or slice says when. `unit` (after each
  number), `decimals`, `most` (the value at the top) and, for a line, `color` and `least` (where it starts) are optional.
  Bars start at 0, and so does a line without `least`: a line that starts higher makes a small change look large, so say
  it in the title. A long line shows the first and the last value, and the highest where it has room. Words that do not fit are refused before
  the render. `number` takes `from`, `at`, `seconds`, `before`, `after`, `decimals` and `color`; it is laid over the picture, so
  changing it renders nothing again. Say where the figures come from, for example on a `sign`.
  What is where is in `wsl/prod_stickman_chart.py`.
- More places: `classroom`, `hospital`, `market`, `shop`, `train` (a skytrain, the town goes past), `beach`, `park`, `road`
  (a country road, long enough to drive on) and `temple`. To be afraid in: `forest` (bare trees, mist, a moon and eyes
  between the trunks), `ruin_yard` (in front of a house that nobody lives in) and `ruin` (a room of it).
  The door in `ruin` stands ajar; `place: {kind: ruin, door: shut}` closes it (and it no longer creaks), `under: light`
  lets light through below it, `under: feet` shows that somebody stands there, and `keys: 2` hangs keys on the wall
  beside it (0 to 3). `knob: turn`: somebody outside tries the handle, `bed: empty` or `bed: paper` (an old sheet on the
  pillow) puts a bed under the window at `at: 1.75`. `peephole: true` puts a lens in the door, `note: true` a sheet of
  rules on it (`note: 1.4`: until it is taken at that second), `table: empty`, `true` or `2.1` a small table by the bed
  with that sheet on it (from that second on), `knocked: 0.5` shakes the door at that second (the sound is yours to
  add: `sound: [{at: 0.5, play: knock}]`) and `sky: dark` takes the bright moon out of the window. `lit: door` (`keys`, `clock`, `table`, or a list) lets lamp light fall on what a
  viewer has to look at, while the rest of the room stays dark. `ruin_yard` with `watcher: false` has nobody in its window (by day nobody is there anyway); `feet: bare`, `tight`
  (the heel stays out of the first pair) or `fit` (into the last pair) shows the feet of who looks, with `pov: {look: feet}`;
  `bin: shut`, `open` (empty) or `2.5` (a pair drops in and the lid shuts at that second; hold `shoes` and `give` them
  2.7 seconds before; the sound is `lid`) puts a dustbin beside the step, and `prints: true` lets muddy soles with a star
  in the heel go away from the door (`pov: {low: 0.8}` bends down to them). `doorstep` is outside, before that door, with `shoes: 1` pair (0 to
  3) on the mat; `bus_stop` is a shelter at a dark road, made for `camera: pov` and `weather: rain` (its floor stays dry):
  `view: road`, `bench` or `away` says where the eyes look, `bus: coming`, `stops`, `open`, `3.2` (its door is shut at that second) or `leaves`
  what the last bus does, which nobody drives, `woman: bench`, `gone` (only her puddle is left) or `steps` where the one who waits is, with `hand`, `lit` and `says`;
  `prints`, `feet` with `step`, and `sign` (the words of the timetable) are in the docstring of `prod_stickman.py`. `ruin_yard` takes `shoes` too, on a mat before the eyes. `film: {"on": place, through: peephole}`
  looks out through the lens in a door, and `camera: pov, pov: {through: peephole, look: down}` does it with the
  eyes of the one inside.
  None has words or a real brand's mark in it. Beach, park, road, train
  and those to be afraid in have a quiet sound of their own (`sounds: off` leaves it out).
- Vehicles:

  ```yaml
  shots:
    s01: {seconds: 3, place: {kind: road, time: day}, ride: car, do: wave}
    s02: {seconds: 3, ride: {kind: motorbike, driver: friend}, friend: stand, do: talk}   # me on the back seat
    s03: {seconds: 4, ride: {kind: tuktuk, start: 1, stop: 3.8}, friend: cheer, traffic: [{kind: taxi, at: 5, speed: 4}]}
  ```

  `kind`: `car`, `taxi`, `pickup`, `motorbike` (both get a helmet), `bicycle` (one seat), `tuktuk` or `bus` (both are
  passengers). They go in the places `street`, `road` and `studio`, and the camera (`front`, `side`, `wide`, `close`) goes along.
  `speed` is in metres a second, `0` stands still; who drives keeps a hand on the wheel. `traffic` puts others in the far lane:
  `at` metres from the middle, a `speed` below 0 comes the other way. Two that would touch are refused before the render.
  Seats and sizes are in `wsl/prod_stickman_ride.py`, the shapes in `wsl/prod_stickman_vehicles.py` and
  `wsl/prod_stickman_places.py`.
- An opening, a closing and changes between shots:

  ```yaml
  channel: {name: "ชื่อช่อง", logo: logo.png, color: "#1f2a44"}     # on both cards; logo: a pushed picture
  intro: {title: "กลับบ้านปีใหม่", sub: "ในรอบสามปี"}                  # or intro: "words", or intro: true
  outro: {title: "ปีนี้กลับบ้านกันนะ", button: "กดติดตาม", seconds: 2.6}
  transition: slide                                                # for all shots; on a shot: into that one
  ```

  `transition` is `none`, `fade`, `black`, `white`, `slide`, `up`, `wipe`, `circle`, `zoom`, `blur` or `pixel`. It takes
  0.36 s and does not change the length of the clip. Cards and changes are put in at the end, so no shot is rendered again.
- Faces: eyes with whites, pupils and lids, brows, and a mouth with teeth and a tongue. `mood:` is one of `calm`,
  `happy`, `sad`, `angry`, `worried`, `shocked`, `sleepy`, `excited`, `scared`, `confused`, `annoyed`, `smug`, `shy`, `bored`,
  `love` (hearts) and `evil`, on a shot, a move, a line or `friend:`. Two who talk look at each other, one alone looks at the camera,
  who holds a phone or a book and does not talk looks at it; `gaze: camera|up|down|left|right|ahead|me|friend|third` beside a mood says
  otherwise. `face: dots` on the story brings back the plain face of before. What each mood does is a row of numbers in
  `wsl/prod_stickman_feel.py`; the shapes are in `wsl/prod_stickman_face.py`. The mood is in the body too: who stands,
  talks or listens has the posture, the resting hands and the gestures of its mood (`wsl/prod_stickman_manner.py`).
  `style:` changes the body of the whole story: `round` (as usual), `chibi` (a head a little larger than usual with a fringe, small dark
  eyes, thick brows, cheeks and ears, a bold even line, soft shading and a set in paler colours, `wsl/prod_stickman_chibi.py`), `line` (a plain black and white stick figure on
  white) or `block` (made of boxes, `wsl/prod_stickman_block.py`; a design of our own, not of any game).
- What is laid out on the screen (`wsl/prod_stickman_words.py`):

  ```yaml
  headline: "จบพร้อมกัน *เงินไม่เท่ากัน*"        # big, at the top; *..* is a key word in another colour, also in say and text
  character: {outfit: doctor, tag: "หมอ"}        # a name on a plate over the head; tags: false on a shot leaves it out
  friend: {outfit: seller, tag: {text: "แม่ค้า", color: "#d9467a"}}
  shots:
    s01:
      seconds: 3
      split:                                     # two pictures beside each other: the character left, the friend right
        - {do: stand, mood: sad, hold: clipboard, number: {to: 100000, title: "เงินเข้า", after: "บาท"}}   # on a card
        - {do: wave, mood: happy, place: {kind: market}, number: {to: 50000, title: "เงินเข้า", after: "บาท"}}
      say: "คนหนึ่งเหนื่อย *อีกคนยิ้ม*"
  ```

  Work clothes: `outfit: doctor|nurse|engineer|teacher|seller|chef|rider`, `extra: [badge, stethoscope]`,
  `hold: clipboard`, and `wear: tired` for dark rings under the eyes.
- Frightening ones, only with `style: chibi` (`wsl/prod_stickman_scary.py`): under `being:` `eyes` is `blank`, `pinprick`, `glow`,
  `hollow`, `slit`, `button` or `none` (`eye_color` colours them), `maw` (the mouth) `ripped`, `jagged`, `grin`, `stitched`,
  `sewn_smile` or `none`, `extra` takes `veil` (hair over the face), `hood`, `mask`, `scars`, `black_tears` and `claws`, and
  `limbs`, `thin` and `head_size` make arms long, bodies thin and heads small. Moves: `lurk`, `reach`, `twitch`, `crawl`.

  ```yaml
  character: {being: {kind: ghost, eyes: pinprick, maw: ripped, extra: [veil, claws], limbs: 1.4, thin: 0.6, head_size: 0.84}}
  ```
- `say: [{text: "...", where: top}]` puts the words high in the picture, for a shot with something to read lower down.
- `camera: pov` shows what `me` sees ("POV: your first ..."). Nobody sees `me`, only two hands and what they hold;
  `friend` (and `third`) stands in front and looks at the camera, `talk:` works as usual:

  ```yaml
  headline: "POV: สั่งส้มตำ *ครั้งแรก*"
  shots:
    s01:
      seconds: 4
      friend: {do: take, mood: happy}
      pov:
        hands:                                   # one thing after another
          - {hold: paper, words: {title: "ใบสั่ง", big: "ส้มตำ", sub: "เผ็ดน้อย", lines: ["โต๊ะ 4"], color: "#2f6fd0"}}
          - {at: 1.5, do: give}
          - {at: 3, do: wai}
        look: [{to: ahead}, {at: 2, to: down}]   # ahead hands down feet up left right
        come: 1.2                                # seconds it takes to walk up to who stands there
        near: 0                                  # metres further into the place (0 to 4.5), when nobody stands there
        # near: [2.2, 4.3] with come: 1.2 walks from the one to the other, up to the peephole in a door
        through: peephole                        # the lens in a door (or keyhole); then no hands
        # words on a paper take torn: true too: a strip is torn out of it, under the title
        counter: {color: "#d8402f", goods: [fruit, jar]}      # a table between the two (true: an empty one)
        shelf: [fruit, basket, bottle]           # a stall full of things behind them
  ```

  `do`: none hold give take drink point press wave open thumb wai. `hold`: paper, ticket and phone (with `words`),
  money cup burger bowl box gift key flower trophy shoes; `side: right|left|both`. Goods: fruit bottle jar box bowl candle
  garland basket. A thing stays in the hand until `give`. Not with a ride, a crowd, a chart, a map, a split, touches or
  pets. The hands and words are in `wsl/prod_stickman_pov.py`, the shapes in `wsl/prod_stickman_pov_blend.py`; tests:
  `prod_stickman_pov_test.py`.

- Light to be afraid of: `film: {light: chin}` (a torch under the chin, all else dark), `film: {light: moon}` (from behind, cold,
  with a bright edge) and `film: {light: eyes}` (black, only the eyes are left; `face: dots` has none
  to show and is refused, and the holes of a mask stay black). They go with any place and with the villains of the
  character library; the places `forest`, `ruin_yard` and `ruin` are drawn darker than the others at night and at dusk
  (`look: 2d` and `2.5d`).
- `film:` on a shot is the camera of a film: over 300 angles, sizes, moves, lenses, lights and techniques by name, a few of
  them together, in place of `camera:` and `zoom:`

  ```yaml
  s01: {seconds: 4, do: walk, film: "Full Shot · Tracking Shot · Low Angle"}
  s02: {do: talk, friend: listen, voice: a1.wav, cut: j, film: "Over the Shoulder · Shallow Focus"}
  s03:
    seconds: 5
    do: wave
    film: [{use: "Wide Shot"}, {use: "Close-up · Low Key", at: 2.5, blend: 1.5}]   # one take that glides in
  ```

  `FILM=1` makes `library.html`: every name in Thai and English with a picture or a clip of the character in the pushed
  `stickman.yaml`, what it feels like, when to use it, and a shot builder (`FILM=light` one group; what is made is kept in
  `examples/`). A `continuity.txt` warns when the camera crosses the line between two people (180 degrees), when a cut
  hardly changes the picture (30 degrees) and when somebody who walks turns round between two shots. `cut: j` and `cut: l` let a
  voice begin early or go on over the next shot. Not with `HDR=1`, a map or a city; nobody can talk in a shot
  with slow motion or another `time:`. An `effect:` stands to their right: take a wide size, or bring it closer with `x:`. The names are in `wsl/prod_stickman_film_names.py`, the camera in
  `wsl/prod_stickman_film.py`, light and lens in `wsl/prod_stickman_film_blend.py`, what is done to the finished pictures in
  `wsl/prod_stickman_optics.py`; tests: `prod_stickman_film_test.py`.
- `morph:` on a shot turns somebody into another look while the camera runs: `morph: suit`, or
  `{who: friend, into: {body: elder, outfit: pajamas}, at: 1, seconds: 0.9, by: sweep}`. `into:` is an outfit, clothes and a body
  as under `character:` (what is not named stays), or `me`, `friend`, `third` to become that person. `by: melt` goes over softly,
  `sweep` with a line of light from the feet up. A list makes up to five changes after each other: a child, a teenager, a grown-up,
  an old one. The scene is made once with each look, only for the pictures that need it, and the body has the same size in both
  (`wsl/prod_stickman_morph.py`). Not with `ride:`. With `stays: true` the
  shots after it have the new look too; without it the usual one is back, and `continuity.txt` says so.
- `place: {kind: curve}` is a road that winds up a hill behind the character; `film: "S-curve Composition"` shows it as an S.
- `look: 3d|2.5d|2d`, on the story for all shots or on one shot, is how it is drawn. Moves, places, props, voices and
  sounds are the same in all three, so a finished story needs that one line changed:
  - `3d` (usual): soft light and shadows, a camera with depth.
  - `2.5d`: ink lines, each colour in two tones, in a set with depth that the camera goes through.
  - `2d`: ink lines and flat colours, seen straight from the front. A city keeps two tones,
    and `camera: above|crowd|fly` keeps looking down.

  A new drawing also comes where something begins. A saved `.blend` moves in every frame; the clip holds the drawings.
  A frame takes about a second or less (3d: about 7). The code is in `wsl/prod_stickman_flat.py`.
- Three who talk: `third:` looks, speaks (`who: third`) and moves like `friend:`. It stands between the two. There is no
  ride, chart or map with three.
- Bodies: `body: child`, `teen`, `elder` (bent, grey), `big` or `tall` for each of the three, and for a crowd
  (`crowd: {count: 6, as: around, body: child}`).
- Two who touch: `touch: hug` or `{do: hug, at: 1, seconds: 1.6, who: [me, third]}`; `do`: `hug`, `shake`, `highfive` or
  `push` (`by:` who pushes). They come close (0.4 s before `at`)
  and go back (0.45 s after it) by themselves; a shot that starts or stops sooner is a cut into or out of it. Both stand with
  empty hands; a third one between them steps back.
- Animals: `pet: dog`, or a list like `[{kind: cat, do: sleep, at: 0.9}]`; `kind`: `dog`, `cat`, `rabbit`, `chicken`, `buffalo`,
  `elephant`; `do`: `stand`, `sit`, `sleep`, `walk`, `run`, `jump`, `call` (with its voice). They go along with who walks.
- Weather: `place: {kind: street, weather: rain}`; `rain`, `storm` (lightning and thunder), `snow` or `wind`, in the places
  `street`, `market`, `beach`, `park`, `road`, `temple`, `curve`, `forest`, `ruin_yard` and `bus_stop`. It has its own sound, and it stays dry under an umbrella.
- Voices that a person records: write the story first and name files that do not exist yet. `PREVIEW=1` shows the pictures and
  writes `record.txt`: which file, what to say, in what mood, in how long. Push the recordings (a phone is enough) and put
  `recorded: true` in the story: silence at the ends, hum and hiss go, all voices are equally loud (`voices/` has the clean ones).
- Sizes and touches are in `wsl/prod_stickman_body.py`, animals in `prod_stickman_pet.py` (how they move) and
  `prod_stickman_animals.py` (their shapes), weather in `prod_stickman_weather.py`, cards and changes in
  `prod_stickman_cards.py`, recordings in `prod_stickman_voice.py`, the kitchen, gym, bank and airport in
  `prod_stickman_rooms.py`, those to be afraid in in `prod_stickman_dread.py` and `prod_stickman_stop.py`, and the newer things to hold in `prod_stickman_things.py`.
- Clothes, for `character`, `friend` and `third`; on a shot, `outfit:` changes them for that shot:

  ```yaml
  character: {hair: short, outfit: office}
  friend: {hair: ponytail, top: {kind: hoodie, color: "#e23b3b"}, bottom: jeans, shoes: sneakers, wear: glasses}
  shots:
    s01: {seconds: 2}
    s02: {seconds: 2, outfit: pajamas, friend: {outfit: {top: polo, bottom: shorts}}}   # skin stays, hair too unless named
  ```

  | Part | Names |
  |---|---|
  | `outfit` | casual hoodie office suit student schoolgirl doctor chef rider pajamas sport party |
  | `top` | tshirt shirt polo hoodie suit coat vest dress |
  | `bottom` | trousers jeans shorts skirt |
  | `shoes` | sneakers leather boots slippers |
  | `hair` | short long bob ponytail bun spiky curly |
  | `wear` (one or a list) | cap beanie helmet chef crown bow (one of these), glasses sunglasses headphones mustache blush |
  | `extra` (one or a list) | tie bowtie backpack apron belt |

  A piece given beside an outfit takes the place of the outfit's own; `none` takes it away. Who has a top wears no
  scarf unless `scarf:` has a colour. The names and usual colours are in `wsl/prod_stickman_looks.py`, the shapes
  in `wsl/prod_stickman_clothes.py`.
- One who is alone in a shot can be the other one: `who: friend` (its look, tag and voice).
- Anybody of the character library plays in a story, also animals, creatures, robots, ghosts and things:
  `character: {from: somjeed, variant: rain}`, `morph: {into: {from: phan, variant: wolf}, at: 1}`. See [CHARACTERS.md](CHARACTERS.md).
- A series keeps who is who, so that nobody looks different in the next episode. `prod series put series.yaml`:

  ```yaml
  series: kan
  title: ก้านเล่าเรื่อง
  avoid: [รวยเร็ว]                      # words no episode says; about, tone and rules are for who writes
  usual: {style: chibi, look: 2.5d, channel: {name: ก้านเล่าเรื่อง}}    # any line of a stickman.yaml
  cast:
    ton: {name: ต้น, about: ใจร้อน, look: {outfit: casual, hair: short}, outfits: {gym: {outfit: sport}}}
    fah: {name: ฟ้า, look: {outfit: casual, hair: bun, pitch: 4}}
  places:
    ton_room: {kind: room, seed: 5}
  ```

  A story then starts with `series: kan` and `cast: [ton, fah]` (first `character`, then `friend`, then `third`) and
  uses the names: `who: fah`, `outfit: gym`, `place: ton_room` or `place: {is: ton_room, time: night}`. What the story
  says itself goes first. `episode: {number: 3, title: .., happened: ..}` is kept after the full clip, for
  `prod series show kan`. The job has a copy of the series file (`series.yaml`). `SHEET=1` draws it all: `sheet.jpg`.
- `COLORS=1` shows how the story feels before anything is rendered or recorded: `colors.jpg` (the colours of each shot
  along the clip, the moods of each person on the same line, a picture of each shot), `places.jpg` (every place in the
  light the story uses, framed, and in the other times of day; a studio, a city or a map only as in its shot) and `colors.txt` (colour codes, and where colour and
  mood do not go together: it only compares numbers, a person has to look).
- `ANIMATIC=1` is the whole clip as a draft (`<project>_animatic.mp4`): a small picture every half second (`STEP=0.5`)
  with the real voices, captions, sounds and music, and each shot's name and seconds at the foot; `timing.txt` has them
  in a list. 20 s of clip took 37 s, the full one 8 minutes. The music it makes is used by the full clip.
- `SEEN=1` asks whether the pictures show what the words name (`seen.txt`, `seen.jpg`; `wsl/prod_stickman_seen.py`). Each shot with words says
  `see: [a round peephole in the door, two keys on hooks]` or `see: none`, and `hidden: [who knocks]` for what is not shown, or is strange, on purpose. Four pictures of each shot go with the
  words to Claude (the login of Claude Code on WSL, never an API key), which has not seen the story file: what is not there, what else the words name, what goes against them, what
  comes or goes between shots. **The full clip is made only after this has passed for the same pictures and words, and with `OK=1`: the owner has seen the draft and said yes.**
  Other voices, longer shots, music or sounds do not need a new look; a shot that became more than half a second shorter does. No answer is no pass. It does not see captions: look yourself whether one covers the thing it names. `UNSEEN=1` goes past both, for tests or when the owner says so. The pictures leave the machine: for a client's story ask first.
- `continuity.txt` comes with every run and never stops it. From the story: a body, hair or clothes that change
  for no reason, a thing gone from a hand, time that runs back, weather, two who swap sides, one voice for two
  people, captions that differ from what Whisper hears or are too fast to read, and who looks different from the
  series or the episode before. From the pictures: a head cut off by the edge, heads over each other, a caption over a
  face. Shots kept from a version before this check have no measures of their heads. The code is
  `wsl/prod_stickman_check.py`, the series `wsl/prod_stickman_series.py`; tests: `prod_stickman_series_test.py`.
- `effect:` on a shot, one or up to five: `fire` or `{kind: fire, at: 0.5, seconds: 2, x: 1, up: 0, back: 0, size: 1, color: ..}`.
  Kinds: `fire smoke steam fountain splash explosion sparks dust confetti magic fireworks`, and `break` with
  `thing: vase|glass|plate|egg|heart`, which falls from `up:` metres and is in pieces at `at:`. The camera makes room for
  it (not `camera: close`, which stays on the face), each but steam and smoke has its sound. An effect high up or far aside is the writer's to keep in the picture. They are drawn (keyed shapes), not a simulation: where every piece is comes from
  `wsl/prod_stickman_effects.py`, the shapes from `prod_stickman_effects_blend.py`.
- Moves as key poses (`wsl/prod_stickman_library.py`): `wai bow clap jump shrug facepalm salute crossed hips kneel yawn show
  punch kick squat agree refuse look`. A story, or a series for all its episodes, adds its own:
  `moves: {fan: {about: .., keys: [{at: 0}, {at: 0.3, right: [0.34, -0.14, 1.42]}, {at: 0.5}], again: 0}}`, then `do: fan`.
  A key says only what is not as in standing (`left right left_foot right_foot lean nod tilt turn down up sway flare hang
  stretch shut open`). Every bigger move is now begun with a small dip and ends a little too tall.
- `hand:` gives a raised hand fingers: `open point fist peace three four thumb together`, or a number from 0 to 5; `fingers: true`
  on the story picks one for each move. A hand that holds something, or hangs down, is a ball as before; block people have none.
- `blur: true` (story or shot) smears what moves fast. It takes about twice as long.
- `INTO=en` makes the clip in another language: the first run only writes `words.en.yaml` (every text on the screen), fill
  it in, push it and run again. Voices `a1.en.wav` beside `a1.wav`, all or none; with none, only the words change and the
  pictures are taken from the version before, unless a text is part of a picture. Japanese letters on
  cards and signs come from Noto. The code is `wsl/prod_stickman_into.py`.
- `MASTER=1` adds `master/` (ProRes 422 HQ with and without captions, `voice.wav`, `music.wav`, `effects.wav` as they are before the clip is made as loud as `LUFS` and its tops are held down (mix them in 32 bit, they can be over full together), a 5.1 mix at -23 LUFS,
  `.srt`) and `<project>_press.zip` (a picture of each shot, `press.txt` with what only the owner knows left open). There is no HDR
  and no cinema package: the pictures are made in ordinary colours, and a cinema's lab makes its own from the ProRes. The code
  is `wsl/prod_stickman_master.py`; tests of all of these: `prod_stickman_effects_test.py`.
- `HDR=1` makes `<project>_hdr.mp4` too (HEVC 10 bit, Rec.2100 PQ, up to about 1,000 nits): rendered again with bright fire and lights, not stretched from the ordinary clip.
  `CINEMA=1` adds `cinema/` with all of `MASTER=1`: 16 bit X'Y'Z' pictures inside the 2K frame, six sounds, `.srt` and `cinema.txt`. It is what a lab packs into a DCP; the
  packing itself is not done here and nothing was tried in a cinema. `fps: 24` is what every cinema can show. Code: `wsl/prod_stickman_cinema.py`, `prod_stickman_hdr_blend.py`.
- Voices of a person: `RECORD=1` makes `record.pdf`, a page a line, to read from in one go. The one recording, pushed as `take.m4a` (any name that begins with `take`), is
  cut into the voices the story names, on every run while some are missing; a line read twice is taken as it was read last. `takes/takes.txt` says what is good, unclear or missing. Listen to `takes/` once: when a line was left out and another line has nearly the same words, or is its last words, the wrong one can be cut.
  Code: `wsl/prod_stickman_takes.py`. Tried with put-together sounds, not yet with a person.
- `WATCH=1` looks at the acting, the timing and the ending before people do (`watch.txt`, `acting.jpg`; `wsl/prod_stickman_watch.py`): which face reads as another feeling, where nothing new
  comes for 4 seconds, no pause before the last line, an ending that can be guessed and how it was understood. `endings.txt` (a last line on each line) is compared with the one in the story.
  It advises. It cannot tell whether a joke is funny; five questions for real people are at its end.
- Drawn by hand: `DRAW=<shot>` makes `guides/` (an A4 page for each drawing with the shot in pale blue, the same as pictures for a tablet, a time sheet). Photos of the drawn pages go through
  `prod ai drawn <project> NAME=wave [HOLD=2]`, which sets them straight by their corner marks, takes the paper away and numbers them. Push `wave_001.png ...` to the story and write
  `drawn: wave` or `drawn: {files: wave, hold: 2, at: 0, loop: false, over: true}` on the shot; `over: false` shows the drawings alone. Code: `wsl/prod_drawn.py`.
- Tests of these: `prod_stickman_rest_test.py`.
- How the body moves is in `wsl/prod_stickman_moves.py` (plain
  numbers, tested without Blender): add a move there; places, furniture and things to hold are in
  `wsl/prod_stickman_stage.py`. Tests: `prod_stickman_test.py`.

#### Opening a channel (`prod ai channelkit`)

`prod ai channelkit <project>` reads `channel.yaml` (name, handles, about, short, tagline, color, `series:` or `picture:`, platforms, first clips) and makes `profile.png`, `youtube_banner.png`,
`facebook_cover.png`, `watermark.png`, `cover.png`, `kit.jpg` (all as they will be seen), `texts.txt` (counted for each app) and `steps.txt`. It opens no account, asks for no
password and posts nothing. The sizes and limits are those known in 2026-12; the app has the last word. Code and every key: `wsl/prod_channel.py`.

#### A documentary or mystery story (`prod ai photostory`)

`prod ai photostory <project> [PREVIEW=1] [LUFS=-14] [FORCE=1]` makes a finished clip from still pictures the
camera moves through, from one text file. Both styles run the same steps; the style sets how the pictures are
drawn, the light and grain, the captions and the music:

```yaml
# photostory.yaml, pushed to the project (with the photos, voices or song it names)
style: documentary                     # or mystery
shots:
  s01: {seconds: 4, picture: "นักฟุตบอลเดินลงสนามโคลนคนเดียว มองจากข้างหลัง", say: "ไม่มีใครรู้จักชื่อเขา"}
  s02: {seconds: 4, file: boots.jpg, move: left, say: "รองเท้าคู่เดียวที่แม่ซื้อให้"}
  s03: {voice: s03.wav, picture: "a roaring stadium crowd at night", move: pull, pick: 2}
```

- `picture` is drawn by SDXL (Thai is put into English first), `takes: 2` for each shot; the picture judge of
  `prod score` chooses one and `pick` overrules it. `file` is a pushed photo: use real ones for a true story.
- `PREVIEW=1` first: it draws the pictures and stops at `preview.jpg`. The next run keeps them.
- `move`: push pull left right up down orbit still. For the whole story: `size`, `fps`, `look` (other words for
  the style's look), `bw`, `avoid`, `takes`, `seed`, `fade`, `label` (small words in the corner), `music`.
- New words, voice or music draw nothing again; a new picture makes only its own shot again.
- AI pictures are named in `photostory.txt`: tell the viewer when they stand for something that happened.
- A new style is an entry in `STYLES` in `wsl/prod_photostory.py`. Tests: `prod_photostory_test.py`.

#### An anime shot in parts (`prod ai anime`)

```yaml
# anime.yaml, pushed with the pictures it names (pixels; the stack goes from back to front)
size: 1920x1080
fps: 24
cels:
  hill: {file: hill.png, fill: 1.2}                 # fills the frame 1.2 times: room for the camera
  hero:
    files: [hero_01.png, hero_02.png]               # drawings 1, 2 ... (transparent background)
    height: 900
    colors: {"#b03030": "#2f6fd0"}                  # another colour, its shading kept
    shade: 0.6                                      # how much the look's light and shadow draw on it
effects:
  rain: {kind: rain}                                # rain snow petals dust speedlines
looks:
  dusk: {preset: sunset, light: 200}                # day sunset night cold
shots:
  c01:
    seconds: 3
    look: dusk
    camera: {at: [960, 540], to: [1000, 500], zoom: 1, zoom_to: 1.15}
    use:
      hill: {depth: 3}                              # far away: moves less than the camera
      hero: {at: [960, 620], sheet: "1*40 2*4", wave: 6, cast: 0.5}  # drawing*frames
      rain: {}
```

- Without an `anime.yaml` the pushed pictures are stacked in a 4 s shot, and the file that says so
  is in the job. All settings are in the docstring of `wsl/prod_anime.py`.
- `cels/<name>/` has every drawing, and its lines (`line/`) and colours (`color/`) apart. Paint on
  one, push it and name it as that cel's file.
- `layers/<shot>/` has each layer as the camera sees it, transparent, for After Effects, Final Cut
  Pro or DaVinci Resolve. A character's shadow (`_shadow`), the shadow on the ground (`_cast`) and
  the rim of light (`_light`) are layers of their own: set the two shadows to Multiply.
  (With `opacity` under 1 a character's shadow is in the character's own layer.)
  The background (number 0) goes under them all, `looks/<name>.cube` is the colour. Glow and vignette are only in the finished video.
- `sheets/` is the time sheet as a table and as XDTS; `psd/` the middle frame in layers.
- `anime.json` is the register, as in `prod ai scene`: a part whose inputs did not change is taken
  from an earlier version of the job.
- A shot with `sound: voice.wav` is as long as the sound and has it in the video. A layer with
  `talk: true` moves with its loudness (drawing 1 shut, the last one wide open), one with
  `blink: true` shows now and then. Without such drawings the tool draws them:

  ```yaml
  cels:
    mouth: {shape: mouth, width: 60, skin: "#f3d3bf"}     # skin: the face's colour there
    lid:   {shape: eyelid, width: 80, skin: "#f3d3bf"}
  shots:
    c01:
      sound: voice.wav
      use:
        hero:  {at: [960, 620], wave: 6}
        mouth: {with: hero, at: [955, 430], talk: true}
        eye-l: {cel: lid, with: hero, at: [920, 380], blink: true}
        eye-r: {cel: lid, with: hero, at: [990, 380], blink: true}
  ```

- `talk: words` moves the mouth by what is said: six drawings (shut, a, i, u, e, o), your own or
  `mouth: {shape: vowels, width: 60, ...}`. Whisper listens (`language: th`, `en` or `ja` in the
  shot; a word in kanji goes by its loudness: write it in kana) and what it heard is in `words/voice.srt`: correct it, push it to the project, and the next
  run uses it. Quick speech and words heard wrong give a rough mouth, as in hand-made limited animation.
- One drawing can take new poses and change its face. Places are in pixels of the drawing:

  ```yaml
  cels:
    hero:
      file: hero.png
      height: 900
      joints:                                         # each turns what lies from at to to
        chest: {at: [440, 520], to: [470, 200], width: 420}
        head:  {at: [470, 190], to: [470, 20], width: 220, of: chest}   # carried by the chest
        arm:   {at: [565, 250], to: [600, 400], of: chest, bone: LeftArm, area: [[525, 215], [590, 215], [640, 400], [548, 330]]}
      face:                                           # middle x, y, width (and height of an eye)
        eyes: [[447, 235, 62, 34], [527, 240, 46, 30]]
        brows: [[450, 205, 66], [533, 211, 34]]
        mouth: [488, 316, 50]
        skin: "#fbe5da"
  shots:
    c01:
      sound: voice.wav
      use:
        hero:
          bend: {head: 12, arm: "0:0 0.8:-60 2:-50"}  # degrees, or second:degrees
          face: {mood: "0:calm 1.2:joy", strength: 0.8, blush: 1, look_x: "0:0 1:0.5"}
          talk: true                                  # talk and blink move the drawing's own face
          blink: true
          keys: {at: "0:900,500 1:960,480", turn: "0:0 1:5"}
  ```

  | Factor | What it moves |
  |---|---|
  | `mood`, `strength`, `fade` | calm joy smile sad crying angry shout surprised afraid shy sleepy smug, how much of it, how long it takes to come. `cels/<name>/moods.jpg` shows them all on your drawing |
  | `brow`, `brow_tilt`, `eyes` | also one side at a time: `brow_l`, `eyes_r` ... (left and right as seen in the picture) |
  | `smile`, `mouth`, `mouth_wide` | the corners, how open, round or wide |
  | `look_x`, `look_y` | where the eyes look |
  | `blush`, `tears`, `sweat` | drawn over the face |
  | `bend: {<joint>: ..}` | one joint; `motion: dance.bvh` turns the joints that name a `bone`, as `prod ai mocap` read it from a video |
  | `keys: {at, turn, scale, opacity}` | the whole layer |

  A factor named in the shot wins over the mood, the captured face and the voice.
- `acting/<shot>/<layer>.csv` has every number of every frame, face and joints. Change some, push the file and name it in
  `use` (`hero: {acting: hero.csv, ...}`): it has the last word; delete a column to leave that to the shot again. A captured
  face (`acting: clip_face.csv` from `prod ai mocap FACE=1`) goes under the factors the shot names.
- `joint: head` beside `with: hero` fixes a layer (glasses, a sword) to a joint. What a limb covered is not in
  the drawing: `fill` paints it in from the colours around, so give an arm that swings far a cel of its own.
- What bends is what is drawn: the back of a head, a hidden hand or a real turn still needs a new drawing. Brows close to the
  eyes and hair over them leave little room, so a big expression stays smaller there.

### Pre-production: brief, storyboard, shot list

The writing is done offline by Qwen3-4B (4-bit, GPU; the model `prod ai posttext` uses); it uses only what you give it and lists what is missing as questions. A pushed `shots.csv` skips the model, so storyboard and shotlist run on the CPU.

| Command | What it does | Output |
|---|---|---|
| `prod ai brief <project>` | A creative brief from the client's notes in `brief.txt`: goal, audience, key message, tone, the things to make with the prod tool or factory for each, channels, order of work, how to measure it, risks, and the questions still to ask. | `brief.md`, `brief.json`, `plan.txt` (the prod commands) |
| `prod ai storyboard <project> [ASPECT=16:9] [PER_PAGE=6]` | `script.txt` split into shots (or a pushed `shots.csv`: shot, scene, location, seconds, size, angle, move, action, dialogue, text, sound, cast, props), drawn as A4 storyboard pages: a framing sketch for each shot's size, angle and camera move, or a pushed `shot01.png`. | `storyboard.pdf`, `storyboard_01.png` ..., `shots.csv` (edit it in Excel and push it back) |
| `prod ai shotlist <project> [START=09:00] [TAKES=3]` | The shots arranged for the shoot day: grouped by place and set-up, wide first, with cast, props, kit and times. | `shotlist.csv`, `callsheet.html` (print it or send it to the crew), `shotlist.txt` |

### Checks and after publishing: optimize, variants, A/B tests, brand, accessibility, ROI

Free, on the CPU.

| Command | What it does | Output |
|---|---|---|
| `prod ai optimize <project> [FOR=web\|email\|line] [MAXKB=] [MAXMB=10]` | Pictures as WebP, AVIF and progressive JPEG at the best quality that fits the size (web 300 KB, email 200 KB, LINE 1 MB), videos as a two-pass MP4 that plays at once on a web page. | `<name>.webp`, `.avif`, `_web.jpg`, `_web.mp4`, `optimize.txt` (sizes and SSIM) |
| `prod ai variants <project> TITLES='a\|\|b' [STYLES=overlay,split]` | Versions to test, laid out by `prod ai layout`, lettered A, B, C ... | `A_*.jpg` ..., `variants.jpg`, `variants.txt` |
| `prod ai abtest <project>` | Which version won, from `abtest.txt` (`A 1200 36`: name, saw, acted): a two-proportion z-test; a win only at 95% confidence, else the audience each version still needs. | `abtest.txt` |
| `prod ai brandcheck <project> [PALETTE=#hex,#hex]` | Pictures and videos against the brand kit: the share of strong colours far from the brand's (Delta E), the logo found or not, the logo within 4% of the edge. | `brandcheck.txt` (OK or WARN and why), `brandcheck.jpg` |
| `prod ai a11y <project> [ALT=1]` | Pictures: colour-blind views (protanopia, deuteranopia, tritanopia) and the contrast of text-like strokes (WCAG 4.5:1). Videos: flashing over 3 a second (WCAG 2.3.1) and subtitles. `ALT=1` writes alt text with the vision model (GPU). | `<name>_colourblind.jpg`, `a11y.txt` |
| `prod ai roi <project> [DAYS=90]` | Profit, return on money spent and baht per hour, from `roi.txt` (`income 15000`, `ads 1200`, `hours 9.5`) and the machine cost from `prod cost`. | `roi.txt` |

### 3D: lighter models, LODs, retopology, UVs, materials, light, product shots, physics, formats, textures

Blender in the background (`~/.local/bin/blender`); renders use Cycles on the GPU when there is one. Models: `.glb`, `.gltf`, `.fbx`, `.obj`, `.stl`, `.ply`, `.usdz` (`prod model3d` makes one from a picture).

| Command | What it does | Output |
|---|---|---|
| `prod ai optimize3d <project> [TRIS=20000] [TEXMAX=1024] [DRACO=1]` | Duplicate points welded, triangles cut to `TRIS` (or `RATIO`), textures shrunk, Draco compression: for the web, AR and games. | `<name>_opt.glb`, `optimize3d.txt` |
| `prod ai lod <project> [LEVELS=1,0.5,0.25,0.1] [FBX=1]` | Levels of detail named `_LOD0`, `_LOD1` ... as Unity's LOD Group and Unreal read them. | `<name>_LOD0.glb` ..., `<name>_lods.glb`, `<name>_lods.jpg`, `lod.txt` |
| `prod ai sculpt <project>` | Fine detail from `sculpt.yaml`: `surface: {kind: skin\|scales\|bark\|stone\|cloth\|wrinkles\|clay\|fur}` and `strokes:` (inflate, dent, ridge, crease, smooth, flatten, pull) at places read off `<name>_guide.jpg`, which a run without the file makes. | `<name>_sculpt.glb`, `.stl`, `<name>_game.glb` (light, with a normal map), `<name>_sculpt.jpg` |
| `prod ai facerig <project> [FACE=front] [SUB_LANG=th] [CLIP=1]` | A face that blinks, smiles and speaks: 38 shape keys with ARKit's names, a cut mouth with teeth and tongue; says a pushed sound or plays `*_face.csv` of `prod ai mocap FACE=1`. `face.yaml` says where the parts are when no face is found. A model with bones has not been tried. | `<name>_face.glb`, `_shapes.jpg`, `_talk.mp4`, `_talk.glb` |
| `prod ai retopo <project> [FACES=4000] [TEXTURE=1024] [BAKE=1]` | A scan or AI model rebuilt as even quads (a voxel remesh: even quads), its colours baked onto new UVs. | `<name>_retopo.glb`, `<name>_retopo.jpg` (before \| after), `retopo.txt` |
| `prod ai uv <project> [METHOD=smart\|lightmap\|cube]` | New UVs, the layout as a picture, a checker copy rendered to show stretching. | `<name>_uv.glb`, `<name>_uv_uv.png`, `<name>_uv_checker.glb` and renders |
| `prod ai material <project> [PRESET=gold] [COLOR=#hex]` | gold, silver, chrome, copper, plastic, matte, ceramic, rubber, glass or clay, in any colour; glTF keeps it. | `<name>_<preset>.glb`, `<name>_<preset>.jpg` |
| `prod ai light3d <project> [LIGHT=studio\|...\|all] [ASPECT=1:1] [BG=]` | Renders under studio, soft, dramatic, top, neon or outdoor light, transparent or on a backdrop. | `<name>_<light>_<view>.png`, `light3d.jpg` |
| `prod ai product3d <project> [BG=#hex] [ASPECT=4:5,9:16] [TURN=1] [COLOUR=true]` | Product shots on a seamless backdrop (default: a tint of the brand colour): front, 3/4, side, top, close, and a 5 s turntable. `COLOUR=true` stays close to the model's own colours (the default softens strong reds to pink); light and shadow still change them. | `<name>_<aspect>_<view>.png`, `<name>_studio_turntable.mp4`, `product3d.jpg` |
| `prod ai physics <project> [COUNT=6] [SECONDS=4] [BOUNCE=0.35]` | Copies of the model dropped onto a floor, bouncing and settling (rigid bodies). Slow: `--night` for long ones. | `<name>_drop.mp4` |
| `prod ai mocap <project> [PEOPLE=1-4] [CAMERA=still\|moving] [HANDS=1] [FACE=1] [PARTS=arms,head] [GAIN='arms=1.2,head=0.5'] [SMOOTH=0.2] [START=0] [LENGTH=60] [FLOOR=1]` | How people in a video move, as skeletons (BVH) that a scene's model, an anime drawing, Blender or Unreal can use (see below). Free, on the CPU, offline. | `<name>.bvh` (or `<name>_p1.bvh` ...), `<name>_face.csv`, `<name>_raw.bvh`, `<name>_mocap.mp4` (the points found \| the skeleton from the front and the side), `mocap.txt` |
| `prod ai scene <project> [PASSES=still\|all\|0] [USD=0] [UNREAL=1] [SAMPLES=64] [FORCE=1]` | A 3D scene from parts named in `scene.yaml` (see below). Change one part: only the shots that use it are made again. | `<shot>.png` or `.mp4`, `<project>_scene.mp4`, `assets/`, `lights/`, `shots/`, `usd/`, `exr/`, `scene.json`, `scene.txt` |
| `prod ai export3d <project> [TO=glb,fbx,obj,stl,ply,usdz]` | The model in other formats (an OBJ gets its textures beside it). | `<name>.<ext>`, `export3d.txt` |
| `prod ai texture <project> [SIZE=2048] [NORMAL=2]` | A photo of a surface into a seamless PBR material: albedo (shading taken out), OpenGL normal map, roughness, height, and a preview on a sphere and a cube. | `<name>_albedo.png`, `_normal.png`, `_roughness.png`, `_height.png`, `_preview.png` |

#### A scene in parts (`prod ai scene`)

```yaml
# scene.yaml, pushed with the models it names (metres, z up, the camera looks along +y)
size: 1920x1080
fps: 24
background: "#dfe6ee"
tone: exact                                       # colours as given; film: softer highlights
assets:
  hero:  {file: robot.glb, height: 1.8}           # a pushed .glb .fbx .obj .stl .ply .usdz .blend
  floor: {shape: floor, size: 12, color: "#c9c2b8"}  # or a floor, cube or sphere
lights:
  day:   {preset: soft}                           # studio soft dramatic top neon outdoor
  night: {ambient: 0.05, lamps: [{at: [2, -3, 4], power: 300, color: "#88aaff"}]}
shots:
  s01: {lights: day, use: {hero: {turn: 20}, floor: {}}}   # a picture; the camera finds the frame
  s02:
    seconds: 3
    lights: night
    camera: {at: [0, -6, 1.6], look: [0, 0, 1], to: [2, -5, 1.6], lens: 40}
    use: {hero: {to: [1, 0, 0]}, floor: {}, second: {asset: hero, at: [-2, 1, 0]}}
```

- Without a `scene.yaml` the pushed models stand side by side on a floor in one picture, and the
  `scene.yaml` that says so is in the job, ready to change.
- Each asset and light set-up is a `.blend` of its own; a shot's `.blend` links them. Open one in
  Blender, change it, push it and name it as that asset's `file`.
- An asset's size is `height`, `fit` (its longest side) or `scale`.
- `scene.json` is the register: every part's source, version key, files and the shots that use it.
  A part or shot with the same key in an earlier version of the job is taken from there as it is.
- `exr/` has one multilayer EXR a shot (depth, motion, normals, light passes, cryptomatte), so a
  colour or a background can be changed in Nuke, Fusion or After Effects without a new render.
- A model that has its own animation (`prod rig`) plays it. Not made: lip movement and faces.

**Cloth and hair** move by themselves (free: Blender's cloth, a hair solver of our own). As parts of
their own, or on a model:

```yaml
assets:
  flag:  {shape: cloth, size: [1.5, 1], hang: left, wind: [3, 0, 0], color: "#b01c26"}
  sheet: {shape: cloth, size: [2, 2], over: table}      # falls over that asset: use both at one place
  hero:
    file: hero_rig.glb
    height: 1.8
    motion: dance.bvh                                   # or {file: dance.bvh, start: 2, speed: 0.5}
    cloth: {part: Cape, pin: 0.08}                      # an object or a material of the model
    hair: {length: 0.25, above: 0.86, bare: front, color: "#2a1a10"}
```

- `hang`: left (a flag), top (a curtain), corners, or flat. `stiff`: 0 (silk) to 1 (canvas). `wind`:
  metres a second. `settle`: seconds it hangs before the shot. Hair also takes `part`, `count`,
  `thick`, `lift` and `curl`.
- They are worked out once and kept in the part's own `.blend` and in the USD, every frame, so they
  look the same everywhere. That is large: 2 s with hair is some 275 MB of USD (`USD=0` leaves it out).
- They follow the model's own movement, the wind, and a shot's `to` and `turn_to`: a cape flies as
  its hero runs. Each other way through a shot is worked out in an asset of its own, named
  `<asset>_<shot>`; the same way twice is worked out once. A cloth lying flat over an asset rides along.

**Motion** puts a person's movement on a model with a skeleton (`prod rig` gives it one).

```bash
prod push dance clip.mp4            # one person, head to feet in the picture, a camera that stands still
prod ai mocap dance                 # clip.bvh, and clip_mocap.mp4 to look at
prod pull dance/mocap               # then push clip.bvh with the model and name it: motion: clip.bvh
```

- Each part of a performance is a file or a number of its own: `PEOPLE=2` gives a `.bvh` a person (`_p1` on the left at the
  start; `mocap.txt` says where each stands), `HANDS=1` adds finger bones, `FACE=1` writes `<name>_face.csv` with the 52 ARKit
  blendshapes a frame, `CAMERA=moving` takes the camera's own pan, tilt and shake out. `PARTS=arms,head` keeps only those parts and
  `GAIN='arms=1.2,head=0.5'` makes parts move more or less; push the `<name>_raw.bvh` it leaves to tune again in seconds, with no video.
- Limits: the whole body in the frame, a camera about as high as the person. How far one person is behind another is
  guessed from their size, and steps towards the camera are not seen. Two people dressed alike can be swapped if one turns back while hidden. A camera that walks along
  makes the way too short. Hands need about 40 pixels and a face about 60; small or fast hands are missed and rest instead. Look at `<name>_mocap.mp4` before you use it.
- Any `.bvh` works, from mocap or a library. Bones are matched by name (Mixamo, VRM, Unreal, Blender
  and most others) or, without names, by where they are; other lengths and another rest pose are fine.
- Checked against a made-up dance whose bones are known: limbs were 12 degrees off on average, and
  the hips' way aside within 4 cm. Height and sideways come from the picture; steps towards the
  camera do not. Legs that stand straight can come out a little bent.
- Hands' fingers and faces are not followed. A hidden limb is a guess (orange in the check video).

**Unreal Engine 5** (`UNREAL=1`): `unreal/` has every asset in centimetres, `.fbx` with its skeleton
and movement, `.abc` where cloth or hair moves; `scene.json` says where lights, cameras and assets
are on every frame. In Unreal turn on the plugins Python Editor Script Plugin, Editor Scripting
Utilities and Alembic Importer, then Tools > Execute Python Script > `import_in_unreal.py`: it makes
a level and a sequence for each shot. Run it again after a new version: it brings its own things up to
date and leaves alone what you put in the levels. A model used only in still shots comes in its pose,
without a skeleton. The files were compared with the scene point by point; the
script follows Unreal's documented Python API but has not been run in Unreal here. Lights are a start
to work from, and the background colour is not taken.

### Publishing, teaching and data: ebook, magazine, worksheet, chart

Free, on the CPU. Body text is set in Noto Serif or Sans Thai (`FONT=brand` for the kit's font); Thai lines break between words, and nothing is cut: long text takes more pages.

| Command | What it does | Output |
|---|---|---|
| `prod ai ebook <project> [SIZE=A5] [FONT=serif] [PT=11]` | A book from `book.md` (or the only `.md`): `title:`, `subtitle:`, `author:`, `publisher:`, `isbn:`, `lang:` at the top, then `#` chapters, `##` headings, paragraphs, `-` lists, `>` quotes, `![caption](picture.jpg)` and `---` for a new page. A pushed `cover.jpg` is the cover; otherwise one is drawn in the brand colour. | `<name>.epub` (EPUB 3 with a table of contents), `<name>_A5.pdf` (print: title page, chapters on right-hand pages, page numbers, running heads), `<name>_cover.jpg` (1600 x 2560), `ebook.txt` |
| `prod ai magazine <project> [COLUMNS=2] [PT=9.5]` | A magazine from `magazine.md`: `title:` and `issue:`, then each article as `# title`, its first paragraph as the lead, text, `##`, `>` and pictures. The cover is a pushed `cover.jpg` or the first picture, with the masthead and up to four cover lines. | `magazine.pdf` (A4, even page count), `print/` (CMYK, bleed, proof), `magazine.jpg` |
| `prod ai worksheet <project>` | A worksheet from `worksheet.txt`: `title:`, `subject:`, `level:`, `name: 1` (name, class, date line), `note:`, `section:`, and questions `q:` (short), `long:`, `mc: question \| a; *b; c`, `tf: statement \| T`, `fill: ... [answer] ...`, `match: left = right` (lines in a row form a set, the right side shuffled), `pic: file.jpg \| question \| answer`. | `worksheet.pdf`, `worksheet_key.pdf` (answers in red), `worksheet.png` |
| `prod ai chart <project> [ASPECT=1:1] [THEME=light]` | A chart from each `.csv` (header row; labels, then one column per series). `<name>.txt` sets `type:` (bar, hbar, stacked, line, area, pie, donut; otherwise dates make a line, shares of 100 a pie, the rest bars), `title:`, `unit:`, `source:`, `note:`. Long category names switch to a bar list. `kpi.txt` (`label \| value \| change`) adds number tiles to the dashboard. | `<name>.png`, `<name>.svg`, `dashboard.html` (every chart, phone and desktop), `chart.txt` |

### Web, UI/UX, interactive, 3D and AR: tokens, wireframe, prototype, htmlad, story, arview, web3d, config3d, webmotion, playable, dataclip

Free, on the CPU. Pictures of pages come from the headless Chromium on WSL (Playwright's copy); without it the pages are still made.

| Command | What it does | Output |
|---|---|---|
| `prod ai tokens <project>` | Design tokens from the brand kit (or `tokens.txt`: `primary:`, `secondary:`, `font:`, `heading:`, `radius:`, `base:`): colour scales 50-900 with the brand colour at 500, neutral and status colours, a type scale, spacing, radius, shadows, a dark theme whose accent reads at 4.5:1. | `tokens.json` (W3C design tokens), `tokens.css`, `tailwind.tokens.js`, `styleguide.html` (+ `.png`, contrast for each colour) |
| `prod ai wireframe <project>` | Grey wireframes from `wireframe.txt`: `# Screen`, then one component a line (`nav:`, `hero:`, `title:`, `text:`, `image:`, `cards:`, `list:`, `form:`, `button:`, `tabs:`, `search:`, `table:`, `footer:`, `note:`); `label -> Screen` is a link. Links to missing screens stop it. | `prototype.html` (click through), `<screen>_phone.png`, `<screen>_desktop.png`, `flow.txt` |
| `prod ai prototype <project>` | A clickable prototype from finished screen pictures (name order; the first is the start) and `flow.txt`: `home.png 10,80,90,92 -> cart.png` (a box in % of the picture). | `prototype/index.html`, `prototype.zip` |
| `prod ai htmlad <project> TITLE='..' [PRICE=] [CTA=] [URL=] [SIZES=]` | HTML5 banner ads from a product picture in 300x250, 336x280, 728x90, 970x250, 160x600, 300x600, 320x50, 320x100, 468x60: animated, `clickTag` for Google Ads, the words shrunk to fit (it stops if they cannot), each zip under 150 KB. | `<product>_<size>.zip`, `<product>_<size>.png` (backup), `<product>_ads.html`, `<product>_htmlad.txt` (one set per pushed product) |
| `prod ai story <project>` | An interactive story from `story.txt`: `title:`, `# passage`, text, `![](picture.jpg)`, `[[choice -> passage]]`. The first passage starts it; one with no choices is an ending. | `story.html` (one file, offline), `story.twee` (Twine), `story_map.txt` |
| `prod ai arview <project> [TITLE=] [TEXT=] [LINK='https://..\|Buy']` | A web page per 3D model: it turns in the browser and opens in AR on Android and iPhone (model-viewer 3.5, a USDZ made here, a poster render). | `ar/<name>/` (`index.html`, `model.glb`, `model.usdz`, `poster.jpg`), `ar.zip`, `arview.txt` |
| `prod ai web3d <project> [TITLE=] [TEXT=] [LINK='https://..\|Buy'] [BG=#rrggbb] [VIDEO=0] [DURATION=8] [ASPECT=16:9]` | An interactive 3D page per model with Three.js and GSAP. Dragging turns the model. `web3d.txt` tells a story: `title:`, `bg:`, then each section as `# heading`, its text and `view:` (`front`, `back`, `left`, `right`, `top`, `3/4`, or `yaw,pitch,zoom` such as `40,15,1.6`); the camera flies to the next view as the reader scrolls. The libraries are in the folder (no CDN). Without WebGL the poster is shown; with reduced motion set, nothing moves by itself. The clip is the same camera move without the words. | `web3d/<name>/` (`index.html`, `scene.js`, `model.glb`, `lib/`, `poster.jpg`), `<name>_web3d.mp4`, `web3d.zip`, `web3d.txt` |
| `prod ai config3d <project> [TITLE=] [TEXT=] [LINK='https://..\|Order'] [BG=]` | A product configurator per model (React Three Fiber, Drei): the visitor turns the product and picks colours and parts. `config3d.txt`: `title:`, `bg:`, `view: 25,12`, text, `# Body \| material` then one option a line (`Red #b3261e`; without a colour it is the model as it is), `# Handle` with `Round @object` to swap parts, `note: 0,0.6,0.3 \| words`. The choice stays in the address and goes with the button as `?choice=`. | `config3d/<name>/` (page, `source.jsx` for a React app), `pictures/<name>/*.jpg` (every option), `config3d.zip` |
| `prod ai webmotion <project> [LINK=] [BG=]` | A landing page that moves with the scroll (GSAP, ScrollTrigger). `webmotion.txt`: `# heading`, text, `![words](picture.jpg)`, `stat: 1,250 \| shops`. The look of a section follows from what is in it. The page is plain HTML: it reads the same without scripts and stands still when the reader asked for less motion. | `webmotion/` (`index.html`, `app.js`, `source.js`, `img/`), `webmotion.zip`, `webmotion_desktop.png`, `webmotion_phone.png` |
| `prod ai playable <project> [KIND=catch\|match] [TITLE=] [CTA=] [URL=] [TIME=20] [GOAL=10] [ACCENT=] [VIDEO=0]` | A small game from product pictures (PixiJS) for a playable ad: catch the products, or find the pairs. One HTML file under 2 MB that loads nothing; the button uses the exit of Google (ExitApi), Meta (FbPlayableAd) or MRAID. Try it in the network's own checker before a campaign. | `playable_<kind>.html`, `playable_<kind>_google.zip`, `playable_<kind>.mp4`, `LICENSES.txt` |
| `prod ai dataclip <project> [ASPECT=9:16] [DURATION=8] [THEME=light] [ACCENT=]` | Each `.csv` as a moving chart (Remotion): `bar`, `line` or `race`, picked from the data (from three dates on a line or a race; two dates stay bars side by side); `<name>.txt` sets `type:`, `title:`, `sub:`, `unit:`, `source:`, `note:`. Remotion is free for a person or a company of up to 3 people. | `<name>_clip.mp4`, `<name>_clip.jpg` |

These four use the pinned libraries in `wsl/webkit/package-lock.json`. The first job installs them in
`~/.cache/prod/webkit/` (about 500 MB, no install scripts). To update one: change `package.json`, run
`npm install --package-lock-only --ignore-scripts` and `npm audit` in `wsl/webkit/`, then `prod selftest
ONLY=config3d,webmotion,playable,dataclip` after the install.

### Illustration, comics and architecture: charsheet, comicpage, floorplan

Free, on the CPU.

| Command | What it does | Output |
|---|---|---|
| `prod ai character <project>` | A character of the library with everything the work needs, or a new one from `brief.txt`; from the Mac `prod character make <who>`. See [CHARACTERS.md](CHARACTERS.md). | sheets, sprites, parts, `.glb`, `character.yaml`, `missing.txt` |
| `prod ai charsheet <project>` | A character reference sheet (A3 landscape). Pictures named `front`, `three-quarter` (or `34`), `side` and `back` stand on one floor at one scale, with height lines. Any other pictures (expressions, poses, props, up to 10) go in a row below. The palette is taken from the views. `character.txt` sets `name:`, `height:` and notes, one a line. A plain background is cut out. | `<name>_sheet.png`, `<name>_sheet.pdf`, `palette.txt` |
| `prod ai comicpage <project> [SIZE=B5] [GUTTER=4] [LETTERS=1] [RTL=0]` | Printed comic or manga pages from the panels and the webtoon script, with `page:` lines (`page: 1 2 2` sets the panels in each row; otherwise a layout is picked for 1-9 panels). Panels are cropped to fill their frame. Thai bubbles are the same size in every panel. `RTL=1` reads right to left. | `<name>_p01.png` ..., `<name>.pdf`, `print/` (CMYK with bleed, proof), `<name>.jpg` |
| `prod ai floorplan <project> [GAP=5]` | A presentable floor plan from a plan picture and `rooms.txt` (`ห้องนอน 1 \| 30,40 \| 12 ตร.ม.`: a point inside each room, in % of the plan). Each room is coloured by its kind and labelled at its roomiest point. `title:`, `north:` (degrees), and `metre:` (pixels in a metre) or `scale: 1:100` with `DPI=` add a title, a north arrow and a scale bar. A colour that leaks through a doorway stops the tool and names the room (raise `GAP`). | `floorplan.png`, `floorplan.pdf`, `rooms.csv` |

### Many versions from a sheet: feed

`prod ai feed <project> [ADS=1]` makes one design in many versions from a pushed `feed.csv`, one row per version: `id,image,title,sub,price,cta,info,size,style,accent,url` (only `image` and `title` are needed; `size` joins layout sizes with `+`, e.g. `post+story`; an empty cell takes the job's own setting). Use it for many products, languages, prices or headlines at once. Every row is checked before work starts; a row that cannot be made stops only itself. `ADS=1` also makes each row's HTML5 display ads (`url` is the clickTag).

Output: `<id>_<size>.jpg` (print files for paper sizes), `<id>_ads/`, `feed_sheet.jpg` (every version, labelled) and `feed_report.csv` (ok, WARN when a headline was shrunk to fit, or FAILED with why).

### Menus: a restaurant or cafe menu for print and for posting

`prod push baansuan menu.txt dish1.jpg dish2.jpg`, then `prod ai menu baansuan`:

```
# ร้านอาหารบ้านสวน
## เปิดทุกวัน 10:00–21:00 · โทร 053-123-456
section ของทานเล่น
- ปีกไก่ทอดน้ำปลา | 89 | ทอดกรอบ เสิร์ฟพร้อมน้ำจิ้มแจ่ว ★
- เฟรนช์ฟรายส์ | 59
section จานหลัก
- ข้าวผัดปู | 129 | ปูก้อนเต็มคำ
- ต้มยำกุ้งน้ำข้น | 159-199
note: ราคารวม VAT แล้ว · สั่งกลับบ้านได้ทุกเมนู
```

- **The menu file:**
  - `#` is the restaurant and `##` the line under it (hours, phone).
  - `section` starts a heading.
  - Each dish is `- name | price | description`. The price is written as you like (`89`, `159-199`). A `★` marks a recommended dish, shown in the accent colour.
  - `note:` lines are the small print at the bottom.
- **Pictures:** up to three pushed pictures sit in a band on top (two on the posts).
- **The page:** dishes have a dotted leader to a right-aligned price. Sections are split into columns of about equal height (`COLUMNS=auto` uses 2 on A4 when there are more than 10 dishes). A long menu runs to more pages, and a single section taller than a page stops with a message.
- **Output:**
  - `menu_a4_01.png` …: A4 with 3 mm bleed at 300 dpi, the words inside an 8 mm safe margin.
  - prod print's CMYK `menu_a4_01_print.pdf` and `.tif`, `_proof.jpg` and `print.txt`.
  - `menu_post_01_4x5.jpg` … and `menu_story_01_9x16.jpg` … to post (`prod post --carousel` takes the 4:5 pages).
- **Look:** `THEME=light` (cream paper) or `dark`, and `ACCENT`. The brand kit gives the colour and font.
- **Cost:** free, on the CPU, a few seconds.

### Infographics: numbers, steps and a chart from a short outline

`prod push facts coffee.txt`, then `prod ai infographic facts`. Each pushed `.txt` whose first
line is a title (`# ...`) becomes one infographic; other tools' files (`order.txt`, `mograph.txt` ...)
are left alone. The blocks go one under another in the order written:

```
# 5 เรื่องที่ควรรู้ก่อนดื่มกาแฟ
## ข้อมูลจากร้านกาแฟลมเย็น
stat 80% | ลูกค้าสั่งแก้วที่สองภายในสัปดาห์
stat 2 แก้ว | ต่อวัน กำลังดี
step ตื่นนอน | ดื่มน้ำเปล่าก่อน 1 แก้ว
step สาย ๆ | กาแฟแก้วแรกหลังอาหารเช้า
bar ยอดขายต่อเดือน (แก้ว) | ม.ค. 1,200 | ก.พ. 1,500 | มี.ค. 1,800
check ไม่ดื่มหลังบ่าย 3 โมง
source: ข้อมูลสมมติเพื่อแสดงตัวอย่าง
```

- **The blocks:**
  - `#` is the title and `##` the line under it.
  - `stat`: a big number with its label, two or three side by side in cards. The numbers share one size, the biggest at which the longest fits.
  - `step`: numbered circles joined by a line.
  - `bar`: a bar chart, its title then `label number` pairs (`1,200` works).
  - `check`: points with ticks.
  - `text`: a short paragraph.
  - `source:`: small at the bottom, with the brand logo.
- **Fitting:** the type is the biggest that fits the page (up to 140% on a tall page). No text is ever cut off: an outline too long for one page stops and says so.
- **Settings:** `ASPECT=4:5`, `9:16`, `1:1` or `A4` (300 dpi, and a PDF), `THEME=light` or `dark`, and `ACCENT`. The brand kit gives the colour, font and logo.
- **Output:** `<name>.png` and `<name>.jpg`, plus `<name>.pdf` for A4.
- **Cost:** free, on the CPU, under a second.

### Business cards: front and back, ready for the print shop

`prod push cards namecard.txt`, then `prod ai namecard cards`. One card per person, people
split by a line `---`; `company` and `tagline` go on the front, and a later card that leaves
them out takes the first card's:

```
company: ร้านกาแฟลมเย็น
tagline: กาแฟคั่วเองทุกวัน
name: สมชาย ใจดี
role: ผู้จัดการร้าน
phone: 081-234-5678
email: somchai@lomyen.co
line: @lomyen
web: lomyen.co
address: 12 ถนนนิมมานเหมินท์ เชียงใหม่
---
name: สมหญิง ใจงาม
role: บาริสต้า
phone: 089-876-5432
```

- **The card:** 90x55 mm (the Thai size; `SIZE=card-eu` for 85x55), drawn at 300 dpi with 3 mm bleed.
  - Every word sits inside the 5 mm safe area that prod print's proof draws.
  - Long lines shrink to fit.
  - A card with too many contact lines stops with the person's name.
- **`STYLE=color`:** the logo on the brand colour in front, and a white back with a colour edge.
- **`STYLE=white`:** both sides white, with a colour band.
- **The logo:** a logo that would vanish on its side (a white logo on the white back) is drawn in one colour instead.
- **Colour and font:** the brand kit gives the logo, colour and font. `ACCENT` overrides the colour.
- **Output:**
  - `cardNN_front.png` and `cardNN_back.png` (with bleed).
  - The print-shop files from prod print: `cardNN_front_print.pdf` and `.tif` (CMYK, crop marks), `_proof.jpg`, and `print.txt` with a line to send the shop.
  - `namecards.jpg`: every card as cut.
- **Cost:** free, on the CPU, a second a card.

### Stickers: a LINE sticker pack from character pictures

`prod push cat 01.png 02.png ... stickers.txt`, then `prod ai sticker cat`. Push one picture
per sticker: your drawings, or pictures from `prod gen`, `prod sketch` or a `prod lora` of
the character. `stickers.txt` gives the stickers that should say something their words:

```
01.png: สวัสดี
02.png: ขอบคุณนะ
03.png: โอเค!
```

- **Each picture:**
  - It is cut out with BiRefNet (MIT). A picture that is already transparent keeps its own edges; `CUT=0` never cuts, `CUT=1` always does.
  - It gets a white die-cut edge (`OUTLINE=8`, `0` for none) and its words in big letters with a white edge (`TEXT=bottom` or `top`, `FONT=mali`, `INK=#3A2E2A`).
  - It is drawn at 900 px and made small last, so the edges and letters stay clean.
- **Output:**
  - `line/01.png` …: at most 370x320, even sizes, 10 px clear around, transparent, under 1 MB.
  - `line/main.png` (240x240) and `line/tab.png` (96x74), from the first sticker.
  - `line_stickers.zip`: everything LINE Creators Market takes in one upload. A LINE set has 8, 16, 24, 32 or 40 stickers, and the run says how many more a set needs.
  - `telegram/` (512 px on the long side) and `whatsapp/` (512x512 WebP under 100 KB, with `tray.png`). A WhatsApp pack holds 3 to 30, so a bigger set is split into packs of equal size (`whatsapp/pack1/`, `pack2/`).
  - `stickers_sheet.jpg`: every sticker on a chat-blue background, to check the edges.
- **Selling:** LINE checks every set by hand. Use only characters you made, and check a `prod gen` character with `prod rights` first.

### Webtoon: an episode strip with Thai speech bubbles

`prod push ep1 01.png 02.png 03.png ep01.txt`, then `prod ai webtoon ep1`. The panels can
be your own drawings, or pictures from `prod gen` or `prod sketch` (a `prod lora` keeps a
character the same from panel to panel). The script names each panel's picture, then
what goes on it:

```
# ตอนที่ 1 · วันแรกที่ร้าน
01.png
box: เช้าวันจันทร์ ที่ร้านกาแฟเล็ก ๆ
say tl: มีใครอยู่ไหมคะ
think br: ร้านนี้หอมจัง
---
02.png
shout t: ลูกค้ามาแล้ว!
sfx c: ติ๊ง!
```

- **The script:**
  - A line that names a pushed picture starts a panel. `# ...` is the episode title, shown as a title card on top.
  - `---` leaves a longer gap, for a new scene.
  - The kinds are `say` (a round bubble with a tail into the panel), `think` (little circles), `shout` (spiky), `box` (a narration box) and `sfx` (big lettering on the art).
  - Places are `tl`, `t`, `tr`, `l`, `c`, `r`, `bl`, `b` and `br`. A bubble that would cover one placed before moves below it (or above it when there is no room).
- **Settings:**
  - `FONT=mali` (rounded, comic), `itim` (hand-lettered), `sarabun` or `kanit`, or a pushed `.ttf`.
  - `SIZE=1` for the letter size, `GUTTER=120` for the white between panels, `WIDTH=800`.
  - `ACCENT` for the sound-effect colour.
- **Output (per script):**
  - `<name>_strip.png`: the whole strip.
  - `<name>_001.jpg` ...: equal pieces of at most 800x1280 and 2 MB, as Webtoon Canvas takes them.
  - `<name>_thumb.jpg`: 1080x1080 from the first panel, without its bubbles.
  - `<name>.html`: read it on a phone, scrolling down.
- **Cost:** free, on the CPU, and an episode takes seconds.

### Slides: a deck from a short outline

`prod push pitch plan.md team.jpg`, then `prod ai slides pitch`. Each pushed `.md`
file becomes one deck. Slides are split by a line `---`, and what a slide holds sets
its layout:

```
# แผนการตลาดไตรมาส 1
## ร้านเซรั่มโกลว์ · มกราคม 2027
Note: ทักทาย แนะนำทีม

---
## สิ่งที่เราจะทำ
- ทำคอนเทนต์วิดีโอสั้น 12 ชิ้นต่อเดือน
- ยิงโฆษณาไปที่ลูกค้าเดิม
![](team.jpg)

---
## 50%
ลูกค้ากลับมาซื้อซ้ำภายใน 60 วัน

---
> ใช้แล้วผิวใสขึ้นจริง ส่งไวมาก
คุณเอ, ลูกค้าจากกรุงเทพฯ
```

**The layouts**

| What the slide holds | Layout |
|---|---|
| `#` | A cover: the title big and the line under it smaller. A picture on the cover fills it, darkened. |
| `##` with points (`-`, `*`, `1.`) or text | Points, with an accent dot each. With a picture as well, the points sit on the left and the picture on the right (on top on a tall slide). |
| `##` that is a number (`50%`, `1,200+`, `฿99`), with a line under it | The number big, in the accent colour. |
| `>` | A quote, with the next line as who said it. |
| `##` with a picture alone | The picture fills the slide, with the heading on a dark fade. |
| `##` alone | A section slide. |

- `Note: ...` goes into the speaker notes. Pictures are named as pushed.
- **Look:**
  - `ASPECT=16:9`, `4:3`, `1:1` or `4:5`. The last two make square or 4:5 slides for an Instagram carousel (`prod post --carousel`).
  - `THEME=light` or `dark`, and `ACCENT=#2F6BFF`.
  - `NUMBERS=0` drops the page numbers.
  - The brand kit gives the font, colour and logo.
- **Output:**
  - `<name>.pptx`: every word, bar and picture is its own object, editable in PowerPoint, Keynote and Google Slides. The text is in the brand font, Kanit for Thai. The computer that opens it needs that font installed (Kanit is free on Google Fonts).
  - `<name>.pdf` and `<name>_01_16x9.jpg` ...: drawn here, so they look the same everywhere. The
    pictures are named by their shape, so `_1x1` and `_4x5` slides go straight to `prod post --carousel`.
  - `<name>_sheet.jpg`: every slide on one sheet.
- **Cost:** free, on the CPU, and a deck takes seconds.

### Motion graphics: moving text, a price, a button and the logo

`prod push sale mograph.txt [footage...]`, then `prod ai mograph sale`. Each line of
`mograph.txt` is one scene; the scenes play one after another:

```
3    title   ลดราคาใหญ่ | ทุกชิ้นในร้าน
2.5  words   สด ใหม่ ทุกวัน
2.5  number  50% | ส่วนลดสูงสุด
3    price   390.- | 590.-
3    lower   คุณเอ | เจ้าของร้าน
3    cta     สั่งเลย | LINE @shop
2.5  logo    ร้านของเรา
```

- A line is `[seconds] KIND text`, parts split by `|`. Leave out the seconds and the
  scene gets a length that fits its kind. `@top`, `@middle` or `@bottom` at the end
  moves a scene, and `#` starts a comment.
- **What each kind does** (on its own field; over a picture the same type sits on compact blocks):
  - `title`: the headline fills the width, broken between words, and comes up line by
    line; the rest is small, on a block at the foot.
  - `words`: the words come up one by one, stacked at the left (split by `|`, else by
    spaces), the last one in the accent colour.
  - `number`: a number counts up on a block that rises with it; the block of a percentage
    fills that share of the frame. `50%`, `1,200+` and `฿99.50` all keep their shape.
  - `price`: the old price (the second part) is struck through, small at the top, and the
    new one fills the width; a third part is a note under it.
  - `lower`: a name and a role at the bottom left; on its own field, the first letter of the
    name fills the rest, tone on tone.
  - `cta`: a wide button that breathes softly, a line under it.
  - `logo`: the brand logo comes up. With no logo, its words are shown big.
- **Time to read:** the log names a scene that is too short for its text, and gives the
  length it needs.
- **Without a script:** `TITLE='headline|sub'`, `PRICE='new|old'` and `CTA='button|line'`
  make the scenes, followed by the logo when the brand kit has one.
- **The background:**
  - With nothing else pushed, you get one `mograph.mp4`. `BG=blocks` (the default) gives
    each scene a flat field: the accent, a near-black or an off-white, never the same twice
    in a row; the next field sweeping in is the cut. `BG=gradient` is a ramp from the accent
    to a neighbour colour, and `BG=#101820` a plain colour.
  - Each pushed picture (slow zoom) or video gets its own `<name>_mograph.mp4`, dimmed by
    `DIM=0.15`. A video keeps its sound, and holds its last frame when it is shorter than
    the scenes. A longer video keeps its whole length, and the graphics end first.
- **Look:** the brand kit gives the font, the accent colour and the logo (`BRAND=`); Thai
  falls back to Kanit. `ACCENT=#FFC83D` and `INK=#FFFFFF` override the colours. Text is
  dark or light by contrast, at least 4.5:1 on whatever is behind it; the log gives the lowest.
  `ASPECT=9:16`, `1:1`, `4:5` or `16:9`, and `FPS=30`. On 9:16 the type stays clear of
  the app's buttons and caption.
- **Place:** over a picture or video the scenes sit where it is calmest (the log says where),
  so the product stays in view. `AT=top`, `middle` or `bottom` sets it (a line's own `@`
  wins; a lower third stays low).
- **`mograph_alpha.mov`:** the graphics alone with transparency (ProRes 4444), to lay
  over your own footage in Final Cut Pro (`ALPHA=0`: not made).
- **`mograph_check.jpg`:** one frame of each scene.
- **Cost:** free, on the CPU. 20 s at 9:16 takes about 35 s.

### Phone-screen pop-ups over video (digital / iOS core)

`prod push day day.mp4 day_ui.txt`, then `prod ai uipop day`: `day_ui.mp4` with
cards that look like a phone's own screen sliding in over the video at the
times in `day_ui.txt` (or `ui.txt` for every video of the project), and
`day_check.jpg`, the frame in the middle of each card (up to 6):

```
0.5-3   notify   ปฏิทิน | ประชุมทีม 10:30 น.
3-6     popup    AirDrop | ELLA อยากแชร์ "a day in the life" | ปฏิเสธ | ยอมรับ
6-9     select   วันนี้ทำคอนเทนต์ครบ 3 ชิ้นแล้ว
9-12    folder   งานวันนี้
```

- One card a line: `START-END KIND text`, times in seconds or m:ss, parts
  split by `|`. `notify` (title | message) comes in at the top, `popup`
  (title | message | left | right button) and `select` (the copy menu over
  highlighted text on a note card) in the middle, `folder` (name) at the
  bottom left; `@top`, `@middle` or `@bottom` at the end of a line moves it.
  `#` starts a comment.
- Without a file, `TEXT='..'` (and `TITLE='..'`) shows one notification.
- `THEME=dark` for dark cards, `ACCENT=#FF2D55` for the buttons, selection
  and app tile, `SCALE=1.2` for bigger cards. Text is in the brand font
  (`BRAND=`), Thai in Kanit.
- Each kind moves its own way (`MOTION=lively`, the default): a notification
  drops in from above the top edge on a spring and goes back up; a pop-up
  springs up from small, a pointer comes in from the corner and clicks its
  right button (the button darkens), then the pop-up shrinks away (the pointer
  needs a card of 1.6 s or more); the copy menu rises in and the highlight
  sweeps across the text; a folder drops in and bounces. The moves shrink to
  fit a short card. `MOTION=soft` is a short fade and small slide for every card.
- The cards are drawn here (no real app icons or Apple artwork). Free, on
  the CPU, a few seconds a video (frames are drawn only while something
  moves); it does not wait for the GPU.

### Short clips from a long video

`prod push talk1 interview.mp4`, then `prod ai clips talk1`: job
`talk1/clips` writes `interview_clip01.mp4`, `_clip02` ... (best first), each
1080x1920 with its subtitles burned in, plus for each clip a `.srt` (fix it
and re-burn with `prod burn`) and a `.txt` with a suggested title and caption,
`interview_clips.txt` (where each clip is in the source, its length, why it was
chosen) and `interview.srt`/`.vtt` for the whole video.

```bash
prod ai clips talk1                                  # 3 clips of 15-60 s, picture on a blurred copy
prod ai clips talk1 FIT=face                         # crop that keeps the faces in and follows them
prod ai clips talk1 CLIPS=5 MAXLEN=30 FIT=crop       # 5 shorter clips, middle of the picture only
prod ai clips talk1 "BRIEF=tips only, no jokes"      # a wish for the picker
prod ai clips talk1 --night                          # long videos: run it at night
prod ai clips talk1 LUFS=off                         # keep the sound as it is
```

- Each clip's sound is evened out to -14 LUFS with peaks under -1 dBTP (one
  fixed gain and a limiter, as `prod ai loudness` and `assemble`), so a clip
  from a quiet or loud recording is ready to post. `LUFS=-16` picks another
  level; `LUFS=off` keeps the sound as it is.

- Steps: Whisper `large-v3` writes down what is said; Qwen3-4B-Instruct-2507
  (Apache-2.0, 4-bit on the GPU, offline once downloaded) reads the transcript
  in parts of about 4,500 characters and suggests clips that start with a
  hook, end at the end of a thought and make sense alone; overlapping ones are
  dropped and the best by score kept; a second short question to the model
  takes greetings and the closing ("subscribe", "see you next time") off the
  ends of each chosen clip; ffmpeg cuts each one (NVENC, x264 when NVENC fails;
  AAC sound).
- A clip is never stretched into the lines around it to reach `MINLEN`:
  a complete moment down to 60% of `MINLEN` is kept as it is. Clips longer
  than `MAXLEN` lose lines at the end.
- `FIT=blur` puts the whole picture on a blurred, darker copy of itself;
  `FIT=face` crops along the faces, as `reframe` below (a clip with no face
  gets `blur`); `FIT=crop` keeps only the middle (anything at the sides is
  lost). Upright video is only scaled.
- Subtitles in the clips: Noto Sans Thai Bold, `MAXCHARS=22` per line, at
  about a quarter of the height from the bottom, clear of the app buttons.
- Check before posting: the picker can misjudge, and the title and caption
  repeat Whisper's mistakes (a wrong number in the transcript is wrong in the
  caption too). `<name>_clips.txt` says why each clip was chosen.
- First run downloads the model (about 8 GB, pinned to one revision) into
  `~/.cache/prod/models/huggingface`; afterwards it loads in about 8 s.
  Measured on the RTX 3050 with a 1-minute talk: Whisper 64-74 s, picking
  25-40 s, cutting a few seconds per clip. The picker takes about 30 s per
  4,500 characters of transcript (a 20-minute talk: about 5 minutes).

### Vertical video that follows the faces

`prod ai reframe talk1` makes every wide video of the project tall,
`interview_9x16.mp4` (1080x1920, sound kept); `ASPECT=4:5` (1080x1350) or
`ASPECT=1:1` (1080x1080) for feed posts. `prod ai clips ... FIT=face` frames its
clips the same way.

A vertical video (a Reel) made `ASPECT=1:1` or `4:5` loses its top and bottom
instead, framed the same way along the height, with the faces about 40% from
the top. A video already the asked shape is left as it is (the job still ends
well).

- Each shot is framed on its own; a cut (a big change of colour between two
  frames) starts a new one and its framing starts on its first frame.
- Everybody in the shot fits in the frame: the frame stays still, centred on
  them. One person moving, or people too far apart for one frame: it follows
  the face (the biggest, nearest the camera), looking a few frames ahead so a
  walking person stays in the middle, with a dead zone so small head moves
  don't shake it. No
  face, or faces in under 30% of the shot: the middle of the picture.
- The job log lists every shot and how it was framed: check the ones that say
  "follows the biggest" when the wrong person might be the biggest.
- Faces: YuNet (OpenCV `FaceDetectorYN`, MIT licence, 230 KB, downloaded on
  first use from a pinned commit and checked) on a 640-wide copy, 10 looks a
  second, on the CPU. A 24 s 1080p test video took about 6 s in all.
- Not done: following who is speaking (the biggest face wins), and zooming in.

### YouTube thumbnails

```bash
prod ai thumb talk1 TITLE='ปลาหมึกมี|หัวใจ 3 ดวง!'     # 3 thumbnails per video, best first
prod ai thumb talk1 talk1/thumb AT=12.5,40 BRAND=acme   # these seconds, another brand kit
prod post talk1 --to yt --thumb 2 --title '...' --now   # the video with thumbnail 2
```

- Frames are taken across the video (2 a second, the first and last 3 % left
  out) and scored on a small copy: sharp, well lit, with contrast and colour,
  and a big face counts most (YuNet, as `reframe`). The best frames are then
  checked for a line of text already on them (a burned-in title or subtitle;
  PP-OCRv3 text detector, 2.4 MB, downloaded on first use, on the CPU): such a
  frame keeps a third of its score, as the thumbnail title would land on top
  of it. In a test on an 8 s video with a title over its first 3.5 s, 2 of the
  3 thumbnails had that title before and 1 after (the video had no third
  clean moment); `<name>_thumbs.txt` marks it "text already on it". The best
  ones at least a few seconds apart become `<name>_thumb1.jpg`, `_thumb2.jpg` ... (1280x720,
  under 2 MB); `<name>_thumbs.txt` and the job log give each one's second.
  `AT=12.5,40` takes those seconds instead. An image gives one thumbnail.
- With `TITLE` (`|` starts a line; 2-3 short lines read best on a phone) the frame is
  measured, and the title is set one of two ways (`STYLE=panel` or `over` forces one):
  - `panel`: a busy frame, a white page (a screen recording, a document) or a tall
    picture. The title stands on a solid panel in the brand colour, or near-black, and the
    frame is shown clean beside it, cropped to its busiest part.
  - `over`: a photo with a calm side. The title goes on that side, on a soft shade
    just strong enough to read it.
  - `SIDE=left|right|bottom` sets the side. Left out: away from the face (zoomed in
    when small), else the calm side, or a panel at the left.
- The title is as large as its room takes, at least 4.5:1 in contrast, and clear of
  YouTube's time badge at the bottom right. Lines that would be too small on a phone are
  broken again between words; the log says when the title is still too long. Font, colour and
  logo come from the brand kit, as `prod social`; the logo is small, in the panel or in a
  calm corner (left out when there is none). `LOGO=0` leaves it out.
- `prod post ... --thumb N` sets `<name>_thumbN.jpg` from the latest
  `<project>/thumb` job as the YouTube video's thumbnail after the upload
  (`--thumb launch/thumb/v002:1` for another job). The channel must be
  verified (phone) for custom thumbnails; if YouTube refuses it, the video is
  still posted and `prod post list` notes why. YouTube shows custom
  thumbnails on regular videos; Shorts may show a frame instead.
- Runs on the CPU in a few seconds.

### Pictures from a prompt

```bash
prod gen poster 'a red vintage bicycle on a quiet beach at sunrise, film photo'
prod gen poster 'แมวส้มนั่งบนหลังคาวัดตอนพระอาทิตย์ตก' ASPECT=9:16 COUNT=6
prod gen poster 'logo-free product shot of a ceramic mug || the same mug on a desk' SEED=42
prod pull poster/gen                           # PNGs and gen.txt
prod ai upscale poster ... / prod social ...   # push the ones you keep, then as any image
```

- Stable Diffusion XL base 1.0 (CreativeML OpenRAIL++-M: commercial use is
  allowed within its use restrictions) with the fp16-fix VAE (MIT), offline on
  the GPU through diffusers; about 7 GB in `~/.cache/prod/models/huggingface`,
  downloaded on the first job. DPM++ 2M Karras, model CPU offload so it fits
  in 6 GB.
- A Thai prompt is put into English first by the clip picker's model
  (Qwen3-4B-Instruct, 4-bit), since SDXL follows English far better; the job
  log and `gen.txt` show both. `TRANSLATE=0` sends it as written. The small
  model gets colours and Thai things wrong (สีส้ม came out pink or yellow,
  ตุ๊กตุ๊ก a rickshaw, ส้มตำ a pineapple salad), so those in the prompt are
  handed to it with their English (`GLOSSARY` and `COLOURS` in `prod_gen.py`;
  add a word there when one keeps coming out wrong). The same goes for
  `prod video` and `prod ai edit`. An example in the instructions ("แมวส้ม is
  an orange cat") used to put orange cats in pictures that had none:
  "โคมลอยสีส้ม..." gave a golden-orange cat by a lake, a floating market got
  "an orange cat sitting on the boat".
- `COUNT=4` pictures per prompt (1-8), each from its own seed: seed, seed+1 ...
  `SEED=42` repeats a picture exactly with the same settings; without it a
  random start seed is chosen and written in `gen.txt` and in each PNG
  (text chunks `prompt`, `negative`, `settings`).
- `ASPECT=1:1` (1024x1024), `16:9` (1344x768), `9:16` (768x1344), `4:5`
  (896x1152), `3:2`, `2:3`, `21:9`: SDXL's own sizes. For print or 4K, run
  `prod ai upscale` on the ones you keep.
- `STEPS=30` (10-60), `CFG=6.5` (1-15, higher follows the prompt more
  literally), `NEG='...'` adds to a built-in list (blurry, deformed, text,
  watermark ...). `||` separates prompts in one job (at most 20); with no
  prompt the job reads the project's `.txt` files, one prompt per line, `#`
  for comments.
- Files are `<first words of the prompt>_<seed>.png`.
- SDXL does not write readable text and is weak at hands and exact counts;
  put words on afterwards (`prod social TITLE=`, `prod ai thumb`).
- `LORA=<name>` draws with a LoRA: one from `prod lora` here, free, its word
  put in front of the prompt when missing (`STRENGTH=1`, 0.3-1.5); one from
  `prod ai lora` with FLUX.1 dev on fal.ai (paid, see "Cloud tools").

### Editing pictures

```bash
prod push car car.png                                          # any picture, ours or from prod gen
prod ai edit car EXTEND=9:16                                   # taller: new sky and road drawn above and below
prod ai edit car EXTEND=25% POS=bottom                         # 25 % more on every side but the bottom
prod ai edit car MASK='รถสีแดง'                                 # erase the red car (filled from around it)
prod ai edit car MASK='the red car' PROMPT='a blue bicycle'    # put something else in its place
prod ai edit car MASK='red tree' PROMPT='pink cherry blossom tree' STRENGTH=0.75  # same shape, new look
prod ai edit car BOX=0,55,40,90                                # erase a box (percent of width and height)
prod pull car/edit
```

- Every picture in the project is edited the same way (`ONLY=` is not
  supported: push the ones to edit into their own project). Each job leaves
  `<name>_mask.png`, the picture with the changed part in red, and
  `edit.txt` with the settings, prompts and seeds. Pixels outside the
  changed part are the original ones.
- `EXTEND=9:16` (or `16:9`, `4:5`, `1:1` ...) makes the frame that shape
  around the picture; `EXTEND=25%` adds that much on every side. `POS=top`
  keeps the picture at the top (new part below), and so on. The new part is
  drawn by the SDXL inpainting model (`COUNT=2` versions) to continue the
  picture; a `prod gen` picture's own prompt is used, else `PROMPT=`, else a
  neutral "same scene" prompt. The result is at most 4096 px on its long side.
- SDXL draws at about a megapixel. When the area to fill is bigger (EXTEND
  on a big picture, a large MASK), its drawing is enlarged with Real-ESRGAN
  (as `upscale`) rather than plain scaling, so the new part is about as
  sharp as the picture around it (on a 832x1216 poster made 16:9: detail
  1.7 -> 2.35 against the original's 2.8; up to about 3 minutes more per version).
  A faint line can still show where the original ends: the new part
  continues the picture as SDXL saw it at reduced size, so a horizon may
  not meet exactly. Try another `SEED`, extend less (`EXTEND=25%`), or for
  a `prod gen` picture make it in the wanted shape (`ASPECT=16:9`).
- The part to change: `MASK='words'` finds it (CLIPSeg; a Thai description
  is put into English first), widened by `GROW=2` % so edges and shadows go
  too; nothing found stops with a hint (`THRESHOLD=0.3` finds more).
  `BOX=x1,y1,x2,y2` in percent, or a mask painted by hand: push
  `<name>_mask.png` next to `<name>.png` (white = change, black = keep).
- Without `PROMPT` the part is erased by LaMa, made for removing things:
  seconds, on the GPU. A box that cuts through an object stretches the rest
  of it into the gap; cover the whole thing. A shadow outside the mask stays
  (a larger `GROW` or a `BOX`).
- With `PROMPT` (Thai is put into English) SDXL draws it there, about 80 s
  a version on the RTX 3050. `STRENGTH=0.99` draws something new and takes
  its colours from around the part: good for putting a thing in, poor for a
  thing of a very different colour. Under 0.9 it starts from what is there
  and changes its look while keeping its shape (`STRENGTH=0.75`: the red
  tree as a pink cherry tree, a car in another colour). Make 2-4 versions
  and pick: some seeds give ghosts or odd fill.
- Models (on first use, about 6 GB more next to `prod gen`'s SDXL):
  `diffusers/stable-diffusion-xl-1.0-inpainting-0.1` (the UNet, 5.1 GB,
  CreativeML OpenRAIL++-M), `CIDAS/clipseg-rd64-refined` (0.6 GB,
  Apache-2.0), `Carve/LaMa-ONNX` (0.2 GB, Apache-2.0).

### Taking things out of videos

```bash
prod push street walk.mp4
prod ai edit street MASK='คนใส่เสื้อแดง'                 # followed through the clip and taken out
prod ai edit title BOX=1,79,99,84.5 TRACK=0 WHEN=0-4   # a burned-in title, only while it shows
prod ai edit logo                                     # with logo_mask.png pushed next to logo.mp4
prod ai edit street MASK='the man in red' FAST=1      # minutes, not an hour; the fill can smear
prod ai edit street MASK='the man in red' CLOUD=1     # on fal.ai (VOID), $0.05 for every 6.5 s
prod pull street/edit                                 # walk_erase.mp4, walk_mask.mp4, walk_check.jpg
```

- `prod ai edit` takes videos as well as pictures. Without `PROMPT`, the part
  named by `MASK=`, `BOX=` or a pushed `<name>_mask.png` is taken out of
  every frame. `EXTEND` and `PROMPT` are for pictures only.
- The mask: `MASK='words'` is found by CLIPSeg in the frame where it shows
  best (up to five separate things), and SAM 2.1 follows each one through
  the clip, forwards and backwards (about 0.7 s a frame on the RTX 3050).
  `BOX` is followed the same way from its first frame; `TRACK=0` keeps it in
  place (a logo, a title). A `<name>_mask.png` stays in place. `GROW=2` %
  widens it; `WHEN=0-3.5` (seconds, `0-3.5,6-7` for two parts) limits it to
  that time: without it a fixed box is filled in every frame, and where
  nothing was there the drawing can change what was (checked: after the
  title had gone, a drawn box turned a gold shape into a different one).
- The fill, where the camera stands still (measured; `STATIC=1` or `0` to
  say): each hidden pixel comes from the nearest frame that shows it, the
  real background at full sharpness. A red ball rolling across a 5 s
  1080x1920 clip: 100 % from other frames, 2.2 min with the tracking, no
  trace left.
- What no frame shows (or everything, when the camera moves) is drawn by
  Wan2.1 VACE 1.3B in a crop around the hole, about 2.5 s at a time, each
  piece starting from the end of the last so the fill stays steady; `SCENE='a
  brick wall'` says what is behind (Thai into English; default: nothing
  there). Slow: 8 s of 1080x1920 with the title band drawn took 57 min
  (about 7 min per second of 30 fps video): queue it with `--night`. The
  result is clean, the glass edge behind the title continued.
- `FAST=1` fills each frame with LaMa instead: 1.6 min for the same 8 s,
  but the band came out smeared and soft. Good enough for a small logo in a
  corner; not for a large area.
- `CLOUD=1` sends the clip (at most 1280 px) and the mask to fal.ai's VOID
  (it also takes out shadows and reflections inside the mask), in pieces of
  up to 197 frames, $0.05 each ($0.10 with `PASS2=1`, steadier on long
  clips); the job prints the estimate first and keeps to `CLOUD_MAX`. Its
  drawing goes back into the full-size frames.
- Only the masked pixels change; the rest of each frame and the sound are
  the original's. `<name>_mask.mp4` shows what was taken out in red,
  `<name>_check.jpg` before | after at three moments. Up to 60 s and about
  6 GB of frames a video (60 s of 1080p): cut a longer one first.
- Models: `facebook/sam2.1-hiera-base-plus` (0.3 GB, Apache-2.0, on first
  use) and the VACE model `prod motion AI=1` uses (Apache-2.0). Faster
  removal models exist (MiniMax-Remover, ProPainter) but are licensed for
  non-commercial use only, so they are not used.

### Products in a new scene

```bash
prod push soap ~/Pictures/soap-bottle.jpg       # a product photo (any plain background), or a cut-out PNG
prod ai product soap PROMPT='บนเคาน์เตอร์หินอ่อนในห้องน้ำ แสงแดดยามเช้า'
prod ai product soap PROMPT='on a beach towel, summer' ASPECT=9:16 SCALE=2
prod ai product soap PROMPT='..' POS=left SIZE=0.45 SHADOW=0.8 COUNT=4
prod pull soap/product                          # soap_scene_<seed>.png, product.jpg
```

- The background of each photo is taken away with BiRefNet (as `prod ai
  rmbg`); a PNG that is already cut out keeps its own edges. Values from 250
  up count as solid (BiRefNet gives 254 inside a product), so none of the
  new scene shows through.
- The product is placed on a new canvas of `ASPECT` (about a megapixel),
  `SIZE=0.6` of the picture by its longer side, standing at the bottom
  (`POS=bottom`; `left`, `right` stand it to a side, `center` floats it).
  The SDXL inpainting model of `prod ai edit` draws the scene from `PROMPT`
  around it, seeing the product, so the surface, the light and the shadows
  fit; " professional product photography ..." is added to the prompt, and
  "duplicate product, copies, floating objects" to the negative.
- Then the original product pixels go back on top: its label, logo, colours
  and text are never redrawn (checked: 0 difference on every solid product
  pixel). `SHADOW=0.5` darkens a soft patch at its foot; 0 leaves it to the
  model. `SCALE=2` makes the picture twice as big: the scene through
  Real-ESRGAN, the product from its own photo, so it stays sharp.
- Thai prompts go into English first (as `prod gen`); "หินอ่อน" came out
  "soft stone" in the first test, so it is now in the word list (marble).
- Speed: about 2 minutes a picture on the RTX 3050 (3 when another job shares
  the GPU), so `COUNT=2` per product by default; `product.jpg` shows each
  cut-out with its versions.
- Test: an SDXL shampoo bottle and mug on white, in a bathroom and on a white
  marble counter by a window (1:1, and 9:16 at `SCALE=2`, 1536x2736). Light
  and shadows fitted, the edges had no white fringe. In one of four versions
  the model drew a pump on top of the bottle's cap: it extends the product
  past its edge now and then (the product's own pixels stay; pick another
  version or `SEED`).

### Video without its background

```bash
prod push talk ~/Movies/interview.mp4 ~/Pictures/studio.jpg
prod ai rmbg talk                       # interview_alpha.mov (ProRes 4444 with alpha) for Final Cut Pro
prod ai rmbg talk BG=studio.jpg         # also interview_bg.mp4: the person over studio.jpg
prod ai rmbg talk BG=blur               # ... over its own background, blurred
prod ai rmbg talk BG='#00B140'          # ... over green (for editors without alpha)
prod ai rmbg talk CLOUD=1               # matte made on fal.ai: the GPU is busy, or a long video
```

- `prod ai rmbg` takes videos as well as pictures. Every frame goes through
  the same BiRefNet model as a picture (`prod_vmatte.py`). Where the picture
  hardly changes from the frame before, the matte is mixed with the last one
  (`SMOOTH=0.4`, 0 to 0.8), so still edges do not flicker and moving ones stay
  sharp.
- Per video: `<name>_alpha.mov` (ProRes 4444 with transparency and the
  original sound; Final Cut Pro, Premiere and DaVinci read it),
  `<name>_matte.mp4` (white = kept, for editors that take a separate matte),
  `<name>_bg.mp4` with `BG=`, and `<name>_check.jpg`, four frames over a
  checkerboard to look at the edges. A `BG` video is looped or cut to length;
  a `BG` picture or video is pushed into the same project and is not cut out
  itself.
- Videos use IS-Net on the GPU by default: about 4 frames a second for
  1080x1920 (8 s in about a minute). Its edges are rougher than the pictures'
  BiRefNet: on people it can leave faint bits of the background and keeps what
  they sit at. `RMBG_MODEL=birefnet-general` gives finer hair and edges at
  about 10 seconds a frame (it does not fit the 6 GB card; queue it with
  `--night`), or use `CLOUD=1`. The H.264 outputs are encoded on the CPU so
  the GPU memory stays with the model.
- `CLOUD=1` sends the video to fal.ai (BEN v2 video, $0.001 a megapixel: about
  $0.50 for 8 s of 1080x1920 at 30 fps; see "Cloud tools"); the job does not
  wait for the GPU and writes the same files (2.3 frames a second on the CPU
  for 1080x1920).
- Test: a 1080x1920 8 s render (240 frames) in 62 s and a 480x832 talking
  clip (33 frames) in 6 s, with a picture as the new background; ProRes alpha,
  matte and new-background videos with the original sound.

### Which model a task uses (prod route)

`prod route` lists every AI task with the models that can do it: on this machine, on the central
AI Gateway (`platform-ai-gateway-api`, SPEC-007) or paid on fal.ai, with price and state.
`prod route image_generation` asks for one task; the answer names the model and the `prod` command
to run. It starts nothing. The default is `POLICY=local_only`; `economy`, `balanced` and `premium`
may also pick a paid model, but only with `MAX=<dollars>` and `PRIVACY=internal` or `public`, and
only when that provider is switched on in the gateway. `OPTION=<id>` asks for exactly one model.

- Local tools never ask the gateway: they work when it is down.
- Paid calls always ask it, before a file is uploaded and again for each call's model and price.
  No answer or a no stops the job. Three things must be true: `AI_CAPABILITY_EXTERNAL_PROVIDERS`
  on the gateway holds `fal` (empty by default), the job has `PRIVACY=internal` or `public`, and
  the price is within `CLOUD_MAX`.
- Back to the old way (only `CLOUD_MAX`): put the line `PROD_ROUTE=off` in
  `~/.config/prod/route.env` on WSL; it also counts for queued jobs. A job setting cannot do it:
  `prod-run` refuses names that start with `PROD_`.

### Cloud tools (fal.ai)

Every cloud job needs `PRIVACY=internal` (our own work) or `PRIVACY=public`, and fal switched on in the
AI Gateway; see "Which model a task uses" above.

Some work needs a bigger GPU than the RTX 3050: a picture made into video,
lip-sync, training a LoRA. These run on [fal.ai](https://fal.ai) and are paid
per use; the same helper (`prod_cloud.py`) is the backup for a local tool when
the GPU is busy (`prod ai rmbg ... CLOUD=1`).

```bash
# once, on WSL (the owner makes the key at https://fal.ai/dashboard/keys and adds credit):
install -m 600 /dev/null ~/.config/prod/fal.env && nano ~/.config/prod/fal.env   # FAL_KEY=...

prod push shop bottle.jpg
prod ai i2v shop PROMPT='slow push in, light moving across the glass'      # $0.35 for 5 s (Kling)
prod ai i2v shop PROMPT='ภาพหมุนรอบขวดช้าๆ' MODEL=wan480 SECONDS=10         # $0.40, cheaper and open
prod push host host.mp4 host.wav        # a talking video (or a face picture) and the new voice
prod ai lipsync host                    # host_lipsync.mp4, $0.20 up to 40 s
prod push mybottle ~/Pictures/bottle/*.jpg                                  # 10-20 photos of it
prod ai lora mybottle NAME=mybottle     # $2, about 5 minutes; kept in ~/art/loras/mybottle
prod gen ads 'MYBOTTLE on a beach at sunset' LORA=mybottle ASPECT=9:16      # about $0.04 a picture
prod push promo host.jpg host.txt       # a face and what it says (Thai)
prod ai talk promo VOICE=me             # host_talk.mp4: voice by prod tts, mouth on fal.ai
prod ai sfx fx PROMPT='a wooden door creaks open' SECONDS=3                  # 2 takes, about $0.01
prod ai edit street MASK='the man in red' CLOUD=1    # a thing taken out of a video (VOID), $0.05 for every 6.5 s
prod ai sfx clip PROMPT='waves on a beach, gulls'   # clip has videos: sound made for each
# sound effects from words alone are free on the GPU: prod sfx (see "Sound effects")
```

- The key is read from `~/.config/prod/fal.env` only (never from a job
  setting, which is saved with the job), and never printed. With no key, a
  cloud job stops with how to make one.
- Inputs go to the private R2 bucket under `_cloud/<random>/` and fal gets a
  link that works for one hour; the copies are deleted when the job ends.
  Results are downloaded into the job's folder and go to R2 with the job.
- Money: every call prints its estimate from fal's price list before it is
  sent and is written to `~/.local/state/prod/cloud.tsv` (time, job, model,
  dollars, request id). A job stops before it would pass `CLOUD_MAX=2`
  dollars; `CLOUD_MAX=5` raises it for one job. Prices used: Kling 2.5 Turbo
  Pro $0.35 for 5 s, $0.07 a second more; Wan 2.2 $0.08 a second at 720p,
  $0.04 at 480p; LatentSync $0.20 up to 40 s, then $0.005 a second; sync.so
  2.0 $3 a minute; LoRA training $2 per 1000 steps; FLUX.1 dev with a LoRA
  $0.035 a megapixel; BEN video $0.001 a megapixel; ElevenLabs sound effects
  $0.002 a second; MMAudio $0.001 a second. Where the whole job can be
  priced first (`sfx`), it stops before sending anything.
- Cloud jobs do not wait for the GPU: `prod` adds `GPU=0` for `i2v`,
  `lipsync`, `lora`, `sfx`, `gen LORA=` and `rmbg CLOUD=1`, and `prod-run`
  starts those at once (`talk` waits: its voice is made on the GPU). A Thai prompt still needs the GPU for the language model
  that puts it into English; such a job takes the GPU only for that and says
  so (an English prompt never waits).
- `i2v`: the picture is the first frame; `END=<picture>` (pushed too) is the
  last. `MODEL=kling` moves best; `wan` and `wan480` are the open Wan 2.2
  A14B (`SEED` repeats a clip). No sound.
- `lipsync`: the voice is `<same name>.wav|.mp3|.m4a`, or one voice file for
  every video. A face picture is made into a still video as long as the
  voice first. A video shorter than the voice plays forwards and backwards.
- `lora`: 4-60 pictures of one product, person or look (10-20 from different
  sides and light is better); `<picture>.txt` is that picture's caption.
  `WORD` (default: `NAME` in capitals) calls it up in a prompt and is added
  when missing. `STYLE=1` learns a look instead of a thing. Pictures come
  from FLUX.1 dev, not SDXL: the LoRA is made for it. `STRENGTH=1` (0.3-1.5)
  in `prod gen`. Free on the GPU instead: `prod lora` (see "Teaching the
  picture model").
- `talk`: one video per script `<name>.txt`, with the face of the same name
  or the only face pushed. The voice is `prod tts` (Eleven, Gemini, or F5 with a `VOICE=`
  from `prod voice`), so the job takes its turn on the GPU, then the mouth
  is moved on fal.ai as `lipsync`. The `.srt` is ready for `prod burn` or
  `prod ai captions`. Use only faces of people who agreed, and say the
  video is made with AI. Tested with a generated portrait and a 6.8 s Thai
  shop script (voice in 6 s on the RTX 3050) and the stand-in below; the
  mouth itself is only seen on the first real run.
- `sfx`: without videos, `PROMPT` (or each line of a pushed `.txt`) becomes
  `COUNT` takes; `SECONDS` 0.5-22, or the model picks; `LOOP=1` for a sound
  that repeats without a seam. With videos, each gets sound that fits what
  is on screen and `PROMPT`: a video without sound gets it alone, one with
  sound gets it under the original at `VOL` (`MIX=replace|over` to choose).
  Up to 30 s of each video (`SECONDS=`). Good for `prod video` and `i2v`
  clips, which have no sound. A Thai prompt is put into English as a sound
  (no picture words). Licences: local sound-effect models are mostly
  non-commercial, so this one is cloud only.
- Tested without spending: a stand-in for fal's queue API on WSL took every
  request, downloaded each input from its R2 link (the exact file sizes
  arrived) and answered with sample files; all five paths, the budget stop,
  a wrong or missing key and the R2 clean-up worked; later `talk` and both
  `sfx` paths (words, a silent video, a video with sound) the same way. The
  first real run with a key is still to come.

### Video from a prompt

```bash
prod video cat 'an orange cat walks along a temple roof at sunset, the camera slowly follows'
prod video cat 'แมวส้มเดินบนหลังคาวัดตอนพระอาทิตย์ตก กล้องค่อยๆ เลื่อนตาม' SECONDS=5 ASPECT=9:16 --night
prod pull cat/video                            # MP4s and video.txt
```

- Wan2.1 T2V 1.3B (Apache 2.0, commercial use allowed), offline on the GPU
  through diffusers; about 27 GB in `~/.cache/prod/models/huggingface` (the
  UMT5 text encoder is most of it), downloaded on the first job.
- On the 6 GB RTX 3050: the text encoder runs once in 4-bit and is dropped,
  then the video model streams onto the GPU a block at a time (group offload),
  so a clip needs about 2-2.5 GB of GPU memory. Without that it filled the card
  and the driver borrowed system memory, which made it much slower.
- Slow: about 10 minutes for 2 s and 26 minutes for 5 s at 30 steps. The log
  shows the step and the minutes left (`prod log cat/video`); queue long ones
  with `--night`, and try a prompt at `SECONDS=2` before a long one.
- `SECONDS=2` (1-5; 5 s is the model's own length), 16 frames a second, no
  sound. `ASPECT=16:9` (832x480), `9:16` (480x832) or `1:1` (624x624): the
  model's 480p sizes. For a sharper or smoother clip run `prod ai vupscale`
  (2x) and `prod ai smooth` (to 30 or 60 fps) on the ones you keep; add music
  with `prod ai music`.
- Describe the subject, the place, what moves and how the camera moves. A Thai
  prompt is put into English first by the same model as `prod gen`, with
  wording for video; the log and `video.txt` show both. It can still miss a
  word: check the English, and write the prompt in English when a detail
  matters (`TRANSLATE=0` sends Thai as written).
- `COUNT=1` clips per prompt (1-4), seeds seed, seed+1 ...; `SEED=` repeats a
  clip with the same settings. `STEPS=30` (10-50), `CFG=5` (1-10), `NEG='...'`
  adds to the model card's list of faults to avoid. `||` separates prompts;
  with no prompt the project's `.txt` files are read, as `prod gen`.
- Files are `<first words of the English prompt>_<seed>.mp4`. Like any 1.3B
  model it is weak at hands, text and fast action; short, simple scenes come
  out best.

### Moving pictures (motion)

```bash
prod push shop bottle.png room.jpg
prod motion shop                                     # the camera pushes in, 6 s, 1080p, 3D parallax
prod motion shop MOVE=push,left,orbit ASPECT=9:16    # three clips per picture, for Reels and TikTok
prod motion shop MOVE=pull LOOP=1 SECONDS=8          # out and back: loops without a jump
prod motion fest AI=1 PROMPT='โคมลอยขึ้นช้า ๆ น้ำกระเพื่อม' SECONDS=3 --night   # the scene itself moves
```

- Parallax (default): Depth Anything V2 Small (Apache 2.0, 100 MB, pinned) makes
  a depth map. The camera then moves through the picture so near things move
  more than far ones. Moves: `push`, `pull`, `left`, `right`, `up`, `down` and
  `orbit`, one clip each.
  - The picture keeps its full size: 1080 on the short side. `ASPECT=` crops it
    around the subject, as `prod layout` does.
  - `STRENGTH=1` (0.3-2) sets how far the camera travels, and `FPS=30` the
    frame rate.
  - Near the edges of things the background stretches a little rather than
    tearing; at `STRENGTH` above 1 it shows.
  - About 10-30 s a picture.
- `AI=1`: the scene itself moves (water, smoke, hair, leaves, people) the way
  `PROMPT` says, Thai or English. The picture is the first frame.
  - Model: Wan2.1 VACE 1.3B (Apache 2.0, pinned). Its transformer is 7 GB,
    downloaded on first use; the text encoder and VAE are the ones `prod video`
    already has.
  - Output: 832x480, 480x832 or 624x624 (the nearest shape), 16 fps,
    `SECONDS=1-5`.
  - It runs a little slower than `prod video`: about 13 minutes for 2 seconds, so queue
    long ones with `--night`. `prod ai vupscale` and `prod ai smooth` then make
    the clip larger and smoother.
  - `STEPS`, `CFG` and `SEED` work as in `prod video`. Check the clip: faces
    and hands can drift.
- Job `<project>/motion`:
  - parallax: `<name>_<move>.mp4` (H.264, no sound) and `<name>_depth.png` (the
    depth map, white is near);
  - AI: `<name>_ai_<seed>.mp4`;
  - both: `motion.txt`.
- Transparent PNGs are put on white. At most 20 pictures a job.

### Mockups (designs shown on things)

```bash
prod push shop logo.png poster.jpg
prod mockup shop                                   # every design on every scene
prod mockup shop ON=shirt,shirt-black,mug SIZE=0.6 # only these, the design smaller
prod mockup shop ON=frame,canvas FIT=contain       # the whole design, nothing cut off
prod push shop cafe_wall.jpg cafe_wall_area.png    # your own photo: white in _area where it goes
prod mockup shop KEEP=1                            # ... used too, and kept for later projects
```

- Every pushed picture is a design, and each design is put on each scene. The
  design's own pixels are never redrawn, so the client sees the real artwork:
  - it is bent to the print area (in perspective, or round the mug);
  - the scene's light and shadow go over it;
  - on fabric it follows the folds.
- Built-in scenes (`ON=`, default all):

  | Scene | What it shows | Default fit |
  |---|---|---|
  | `shirt`, `shirt-black` | t-shirt laid flat | contain |
  | `tote` | canvas tote bag | contain |
  | `mug` | white mug | contain, round the cup |
  | `frame` | framed poster on a living-room wall | cover |
  | `canvas` | large landscape canvas on a wall | cover |
  | `phone` | a phone in a hand, the design on the screen | cover |

  They were drawn with Stable Diffusion XL for this tool (no stock photos) and
  are kept in the repository (`wsl/mockups/`, installed next to the tools).
- Your own scenes:
  - push a photo with a `<name>_area.png` next to it: the same size, white where
    the design goes and black elsewhere, with four straight sides (paint it in
    Pixelmator Pro);
  - `SURFACE=flat` (paper, wall) by default, `fabric` for folds, `screen` for a
    lit screen;
  - `KEEP=1` copies them to `~/art/mockups/` on WSL, and the name then works in
    `ON=` in any project.
- Settings:
  - `FIT=cover` fills the print area and cuts off what does not fit;
    `FIT=contain` shows the whole design at `SIZE=0.8` of the area, with
    `POS=center` or `top`.
  - `WHITE=auto` takes a plain white background away on fabric and mugs, so only
    the design is printed; white inside the design stays. `WHITE=keep` prints
    the white box, `WHITE=drop` takes the white away everywhere. A PNG with
    transparency prints only its shapes.
  - `SHADE=1` (0-1.5) sets how strongly the light and the folds show.
- Job `<project>/mockup`: `<design>_<scene>.jpg`, `mockup_sheet.jpg` (all side by
  side) and `mockup.txt`. The report gives each print area, what was cut off,
  and designs enlarged so much they may look soft. Offline, no GPU, a few
  seconds a picture; at most 20 designs a job.

### Vector files (logos and line art)

```bash
prod push shop logo.jpg sketch.jpg
prod vector shop                         # SVG, PDF and EPS of each picture
prod vector shop COLORS=3                # exactly three flat colours
prod vector shop MODE=bw INK=#1E3A8A     # one ink colour, e.g. a scanned drawing or a stamp
prod vector shop BG=all                  # letter holes see-through too (for dark shirts)
```

- For logos, drawings, line art, icons and lettering: the result scales to any
  size without blur, for signs, screen printing, cutting plotters and
  embroidery files.
- How it works:
  - Each picture is enlarged (or reduced) to about 2400 px on its long side, and
    JPEG or scan noise is smoothed without softening edges.
  - It is cleaned into the fewest flat colours that still look like it. A small
    patch of its own colour, such as small text, keeps its colour. A colour
    found only on the soft edges between two others is folded into them, so
    shapes get no ragged rims. Each colour is the median of its own pixels, so
    brand colours stay exact.
  - It is traced into smooth curves by VTracer (visioncortex, MIT or Apache
    2.0, in the AI venv). CairoSVG (LGPL 3) writes the PDF and EPS.
- `MODE=auto` traces black-on-white pictures (scans of drawings) as one ink
  colour (`INK=`), and everything else in colour. `MODE=bw` forces one ink:
  dark colours become the ink.
- `COLORS=auto` (2-24), `DETAIL=fine|normal|smooth` (dots and sharp corners, or
  rounder curves without specks).
- `BG=auto` takes a white or near-white background round the edges away.
  `BG=all` also takes away every patch of that colour inside (letter holes and
  white text become see-through), `BG=drop` any background colour round the
  edges, `BG=keep` nothing.
- Job `<project>/vector`: `<name>.svg`, `<name>.pdf`, `<name>.eps`,
  `<name>_check.png` (the picture | the vector) and `vector.txt` (colours in
  hex, shapes, file size, how closely it matches, warnings).
- Photos come out as a poster of flat colours and thousands of shapes; the
  report says so. A very small picture (under 400 px) is traced from an
  enlargement: small text in its own colour can merge into the colour next to
  it, so give `COLORS=` or a bigger file. Offline, no GPU, a few seconds a
  picture; at most 30 pictures a job.

### Background music

```bash
prod music add ~/Music/bg/*.mp3 SOURCE='YouTube Audio Library'   # into the library on WSL
prod music                                    # list: length, tags, singing, source
prod music find calm piano                    # tracks that fit a description, best first
prod ai music talk1 MOOD='calm piano'         # best fitting track under each video
prod ai music talk1 TRACK=sunrise START=end   # this track, ending with the video
prod ai music talk1 TRACK=song.mp3            # an audio file pushed into the project
```

- The library is `~/art/music/` on WSL (backed up with the rest of `~/art`).
  `prod music add` copies the files there; each track is measured (length,
  loudness) and listened to once by CLAP (`laion/clap-htsat-unfused`, about
  600 MB, on the CPU, a few seconds a track) for two or more mood tags (calm,
  upbeat, dramatic ...), style tags (piano, electronic, lo-fi hip hop ...),
  whether it has singing, and a fingerprint that `find` and `MOOD=` match a
  description against. Your own `TAGS=` count a little extra when they match
  a word. A file already in the library (same bytes) is skipped. Names come
  from the file name (Thai names become `track-xxxxxx`; the list shows the
  original). `SOURCE=` records where it is from (licence, credit line); keep
  only music you may use, and the job's `.txt` repeats it for the credits.
- `prod ai music`: the speech level is measured; the music sits `LEVEL=-8` dB
  under it in the pauses and `DUCK=10` dB lower while someone speaks (it goes
  down 0.15 s early, ignores gaps under 0.4 s and comes back over about half a
  second). With no speech (a silent video) the music is the sound. A short
  track repeats with a 2 s crossfade; `START=12` starts later, `START=end`
  uses the track's own ending. 3 s fade-out (`FADE=`), result at `LUFS=-14`;
  the picture is copied, not re-encoded. With speech, tracks with singing are
  left out of `MOOD=` picks unless there is nothing else.
- Audio files in the project (a voice-over) get `<name>_music.wav`; the file
  named in `TRACK=` is not treated as an input.
- `prod music retag` listens to every track again after a change of model or
  tag list. `laion/larger_clap_music` does not load in transformers 5.x (it
  keeps its starting values and matches everything at 0); the tool stops if a
  model loads like that.
- Runs on the CPU: a 20 s video takes about a second once the model is loaded.

### New music (compose)

```bash
prod compose cooking 'calm acoustic guitar and piano, light percussion'   # 2 takes of 60 s
prod compose cooking 'เพลงสนุก ๆ กลองชุด กีตาร์ไฟฟ้า' SECONDS=30 COUNT=4 BPM=120
prod compose jingle 'bright pop, female vocal' ~/Desktop/song.txt          # sung: lyrics file
prod compose cooking 'lo-fi hip hop, soft piano' ADD=1   # also into the music library
prod ai music talk1 MOOD='lo-fi piano'                   # ... then under the videos as usual
```

- ACE-Step 1.5 (MIT licence; its model card says the output may be used
  commercially and the training data was licensed): the 2B turbo model, 8
  steps, INT8 weights, each part on the GPU only while it runs (its own
  setting for 4-6 GB cards), so it fits the 6 GB RTX 3050. Tempo and key come
  from `BPM=` and `KEY=` or are chosen by the model. Instrumental: about 15 s
  per 45 s take once loaded (about 30 s, plus 12 s to put a Thai prompt into
  English). Sung takes also run the 0.6B planning model (ACE-Step's
  `thinking`; peak 5.5 GB): 30 s to 2 min per 30 s take. Without it Thai lyrics
  came out as mumbling; with it Whisper reads most of the words back.
- Job `<project>/compose`: `<first words of the English prompt>_<seed>.wav`
  (48 kHz) and `.mp3` (320 kbps) per take, trailing silence cut, at
  `LUFS=-14` (`off` keeps the model's level), and `compose.txt` (the prompt,
  the English the model got, seed, tempo, key, time per take, licence line).
  `SEED=` makes a take again; the next takes use the next seeds.
- Thai prompts go through the clips language model into English first (shown
  in the log and `compose.txt`; `TRANSLATE=0` sends them as they are).
  `||` separates prompts; each gets `COUNT=` takes (1-8). `SECONDS=` 10-600.
- A `.txt` on the command line is a lyrics file: it is pushed into the
  project and the take is sung (`[Verse]`, `[Chorus]`, `[Bridge]` on their own
  lines help; at most 4000 characters). `VOCALS=th|en|ja|..` is the language
  (default th when the lyrics have Thai letters). Without lyrics the music is
  instrumental.
- `ADD=1` adds the `.mp3` takes to the music library (tagged by CLAP, `SOURCE`
  records the prompt and the licence) so `prod ai music MOOD=` can pick them.
- Listen before using a take: if it sounds like a song you know, do not use it.
- Installed by `ai-setup`: the source at tag v0.1.8 in
  `~/.local/share/prod/acestep` with the `.venv` its `uv.lock` makes (torch
  2.10, 7.6 GB; its pins clash with `ai-venv`), and the turbo model, VAE and
  text encoder (6 GB) and the 0.6B planning model (1.3 GB), pinned revisions,
  in `~/.cache/prod/models/acestep`.
  `prod_compose.py` runs in `ai-venv` and calls `prod_compose_run.py` in that
  venv, offline.

### Sound effects (free, on the GPU)

```bash
prod sfx fx 'a wooden door creaks open'                         # 2 takes of 5 s
prod sfx fx 'เสียงแก้วแตกบนพื้นกระเบื้อง' COUNT=4                 # Thai works
prod sfx fx 'heavy rain on a tin roof' SECONDS=20 LOOP=1        # loops without a seam
prod sfx fx 'footsteps on gravel||a car door slams||birds at dawn' COUNT=1
```

- MOSS-SoundEffect v2.0 (OpenMOSS, Apache 2.0 for the code and the weights, so
  the sounds can go into paid work): a 1.3B DiT with a Qwen3 text encoder and a
  DAC VAE. The 6 GB RTX 3050 cannot hold all three, so `prod_sound_run.py` keeps
  them on the CPU and moves one at a time to the GPU (the DiT in bf16). TIMING
- Job `<project>/sfx`: `<first words of the English prompt>_<seed>.wav` (48 kHz,
  mono) and `.mp3` (320 kbps) per take, silence at both ends cut, the peak at
  -1 dB (`LUFS=-16` sets a loudness instead), and `sfx.txt` (the prompt, the
  English the model got, seed, time per take, licence line). `SEED=` makes a
  take again; the next takes use the next seeds.
- `SECONDS=5` (1-30), `COUNT=2` (1-4), `STEPS=50` (10-100). `LOOP=1` makes
  1 s more and fades the end into the start, so the sound plays round without
  a click (rain, wind, a room hum; the silence is not cut).
- Thai prompts go through the clips language model into English first, with
  the same sound words as `prod ai sfx` (`TRANSLATE=0` sends them as they are).
  `||` separates prompts; without a prompt, each line of a pushed `.txt` is one.
- Listen before using a take: a take can miss the prompt or add a sound it did
  not ask for; try another seed or more words.
- Sound made to fit a video (steps where someone walks) needs the picture:
  that is `prod ai sfx` on fal.ai (paid, see "Cloud tools").
- Installed by `ai-setup`: the MOSS-TTS source at a pinned commit in
  `~/.local/share/prod/moss-sfx/src` with its own `.venv` (torch 2.9,
  transformers 4.57; its pins clash with `ai-venv`), and the model (11 GB,
  pinned revision) in `~/.cache/prod/models/moss-soundeffect-v2`.
  `prod_sound.py` runs in `ai-venv` and calls `prod_sound_run.py` in that venv,
  offline.

### Teaching the picture model (LoRA, free on the GPU)

```bash
prod push boto boto_*.png                                 # 6-60 pictures of one thing
prod lora boto NAME=boto WORD=BOTO --night                # about an hour
prod pull boto/lora                                       # test.jpg, lora.txt, boto.safetensors
prod gen ads 'BOTO on a beach at sunset' LORA=boto        # free, as any prod gen
prod sketch doodles 'BOTO waving, cartoon' LORA=boto      # also with drawings
prod lora looks NAME=inkwash STYLE=1                      # a look: WORD style, ...
```

- Trains a LoRA for Stable Diffusion XL with kohya-ss sd-scripts (Apache 2.0)
  on the 6 GB RTX 3050: the UNet in fp8, gradient checkpointing, captions and
  pictures encoded once before training, AdamW8bit, rank 16. Measured:
  2-3 s a step at the default 768 px, so the default 1200 steps take 40-55
  minutes, then 4 test pictures in about 5 minutes; captions take 5 s a
  picture (16 pictures: 57 minutes in all). `RES=1024` does not fit in the
  card's memory and runs about 8 times slower: a night job.
- Push pictures of one product, character or face from different sides, in
  different light and on different backgrounds (10-20 is a good number); for
  `STYLE=1`, pictures in one look with different content. Each picture is
  captioned by Qwen3-VL-2B (Apache 2.0) on the GPU: with a thing, only what is
  around it ("BOTO, a plain grey backdrop, soft light"), so the word learns the
  thing and the rest stays free in prompts; with a look, only what is shown
  ("BOTO style, an old man fishing"). A pushed `<picture>.txt` is used
  instead; `CAPTION=0` uses the word alone.
- `NAME` (required) names the LoRA; `WORD` (default `NAME` in capitals) calls
  it up in prompts. `STEPS=1200` (300-4000): fewer learns less of its look,
  many more can copy the pictures (backgrounds included). `RANK=16` (4-64).
  `REPLACE=1` trains an existing name again.
- The job: `<NAME>.safetensors` (the LoRA, also kept in `~/art/loras/<NAME>/`
  with `info.json`), `test_1-4.png` and `test.jpg` (four pictures drawn with
  it: kitchen, beach, street at night, forest), `lora.txt` (settings and every
  caption). Look at `test.jpg` first: a thing that does not look like itself
  wants more steps or more pictures; one that brings its background along
  wants fewer steps or more varied pictures.
- Then `prod gen ... LORA=<NAME>` and `prod sketch ... LORA=<NAME>` draw with
  it here, free; `STRENGTH=` (gen) or `LORA_STRENGTH=` (sketch) sets how much
  (1, 0.3-1.5). The base model's licence applies to the pictures (SDXL:
  CreativeML OpenRAIL++-M; commercial use within its restrictions).
- Installed by `ai-setup`: sd-scripts at a pinned tag in
  `~/.local/share/prod/sd-scripts` with its own `.venv` (torch 2.9), the
  caption model, and SDXL's fp16 files (the ones `prod gen` uses), which
  `prod_loratrain.py` links into the layout sd-scripts loads.
- The cloud `prod ai lora` (fal.ai, about $2) trains FLUX.1 dev instead:
  better at fine detail and text on products, and paid for each picture too.

### Drawings to pictures (sketch) and line art

```bash
prod push fox ~/Desktop/fox-sketch.jpg              # a phone photo of a paper sketch is fine
prod sketch fox 'watercolour fox in a snowy forest, soft light'     # 2 takes
prod sketch fox 'แมวส้มใส่หมวก สไตล์การ์ตูน' COUNT=4                  # Thai prompt
prod sketch logo 'gold metal emblem on black' FOLLOW=strict    # keep every inked line
prod ai lineart fox                                  # clean black lines from the photo
prod ai lineart fox LINES=bold                       # thicker strokes, for colouring books
```

- `prod sketch`: Stable Diffusion XL with TencentARC's T2I-Adapters (lineart for
  `strict`, sketch for `loose`; Apache-2.0, 158 MB each, fetched by `ai-setup`,
  pinned). SDXL's UNet is kept in 8 bits so it all stays on the 6 GB GPU. The
  drawing is first cleaned into
  lines (`<drawing>_lines.png` shows what the model followed), then each take
  keeps those lines and fills in the rest from the prompt.
  `FOLLOW=loose` (default) takes the shapes from the drawing and draws a
  finished picture; `FOLLOW=strict` keeps every line as drawn (inked line art,
  logos; the lines tend to stay visible). `STRENGTH=` 0.3-1.2 (how
  hard the lines hold, default 0.6; higher keeps the pen lines visible), `COUNT=` 1-8, `STEPS`, `CFG`, `SEED`, `NEG`
  as `prod gen`. A Thai prompt goes into English first (`sketch.txt` keeps both
  and every seed). The picture keeps the drawing's shape, about one megapixel.
  About 45 seconds a take on the RTX 3050 (much slower while other programs on
  the PC use the graphics card: the log shows the free GPU memory); at most 10
  drawings a job.
- `prod ai lineart`: no model, a second a picture. `KIND=auto` tells a drawing
  on paper (`scan`: the paper, its shadows and grain go, the strokes stay) from
  a photo or render (`photo`: its edges are drawn as pen lines). Output:
  `<name>_lineart.png` (black on white) and `<name>_lineart_clear.png` (black
  lines on transparent, to colour in Procreate, Pixelmator Pro or Krita).

### Comics and manga into Thai (manga)

```bash
prod push book1 ~/Downloads/book1.cbz                # or the pages: 001.jpg, 002.jpg ...
prod ai manga book1                                  # read, translate, set the Thai in the bubbles
prod pull book1/manga                                # book1_th.cbz, reader.html, the pages
# fix a line: edit the Thai after the last " | " in manga.txt, then
prod push book1 ~/Production/<date>/book1/manga/manga.txt && prod ai manga book1
```

- Three steps, all offline and free on the GPU: Qwen3-VL-4B (Apache-2.0, 4-bit,
  pinned) finds every piece of text on a page and reads it; a whole page is
  translated at a time, English by Typhoon Translate 1.5 (SCB 10X, made for
  English <-> Thai; `LLM=qwen` to skip it), other languages by Qwen3-4B; then
  the bubble round each piece is found, every letter in it is wiped (filled in
  from the bubble's own paper, so a tinted bubble stays smooth; text on the art
  is filled in from the art), and the Thai is set following the bubble's round
  shape, broken between words (PyThaiNLP), one letter size for the whole page.
- `FONT=sarabun` (default, the easiest to read), `mali` (rounded, a comic feel),
  `itim` (hand-lettered, narrow) or `kanit`; SIL OFL fonts from google/fonts at a
  pinned commit, fetched by `ai-setup` into `~/.local/share/prod/fonts`; or a
  `.ttf` pushed into the project. `FROM=auto|ja|en|zh|ko` (the reading order for
  the model: right to left for Japanese), `SFX=1` also translates sound effects
  drawn on the art (default: left as drawn), `MINSIZE=14`, `VL=2b|4b|8b` (2b is
  quicker but misses more; 8b reads better but is slow on the 6 GB card),
  `ONLY='<glob>'`. At most 300 pages a job; about 15 seconds a page.
- Works best on closed bubbles (white or tinted paper with an outline, as most
  comics and manga have). A see-through bubble over something as light (a
  window, a sky) is treated as text on the art: its letters are wiped and the
  Thai gets a white edge.
- Output: `<name>_th.<ext>` per page, `<project>_th.cbz` (any comic reader app),
  `reader.html` (the pages one under another in a browser) and `manga.txt`
  (page, box, original, Thai). A `manga.txt` in the project means a fixed
  translation: it is set as written and no model runs. An empty Thai keeps
  that piece as it was.
- `prod fetch <project> <first-page-url>` saves a web comic's pages into the
  project by following its "next" links: the picture inside an element whose
  id or class says "comic" (else the largest), as `0001.jpg` ..., until there is
  no next page or `MAX=300`. It keeps to the site's robots.txt, waits `DELAY=2`
  seconds a page, and carries on where it stopped (`fetch.txt`). `MATCH=` picks
  pictures whose address contains the text, `NEXT=` names an odd next link.
  Only for comics you may read and keep (the author's own site, your purchases).
- `prod ai manga` reads only the pages in the project. Keep it to legal adult content
  for your own reading (no minors, ever), and do not share the translated pages.
  The job's files go to the private `art-renders` bucket like every job; do not
  `prod share` them.

### 2D animation from drawings

```bash
prod push walk ~/Desktop/walk/*.png                  # walk1.png, walk2.png ... walk12.png
prod animate walk                                    # 12 drawings a second, looped
prod animate walk FPS=8 TWEEN=3                      # RIFE draws 2 in-betweens: plays at 24 fps
prod animate walk LOOP=pingpong BG='#fdf6e3' REPEAT=5
```

- Each picture in the project is one frame, in name order with numbers read as
  numbers (`walk2` before `walk10`). Frames of another size are fitted to the
  first. Transparent PNGs stay transparent in the GIF and sprite sheet.
- Job `<project>/animate`: `<project>.mp4` (H.264, over `BG=`, `REPEAT=` times;
  for Final Cut Pro and posting), `<project>.gif` (at most 720 px wide unless
  `WIDTH=`), `<project>_sheet.png` with `<project>_sheet.json` (each frame's
  place, size and the frame rate, for Godot, Unity or Phaser; `COLS=` sets the
  frames per row), `<project>_frames/` (every frame as PNG) and `animate.txt`.
- `TWEEN=2|3|4` draws in-betweens with RIFE (the model `prod ai smooth` uses) on
  the GPU, blended with their transparency. It works when the drawings change a
  little from one to the next; a big jump (a new pose) blurs, so check the
  frames. `LOOP=1` (default) also blends the last drawing back into the first;
  `LOOP=0` plays once; `LOOP=pingpong` plays forward then back.
- Without `TWEEN` the job needs no GPU and takes seconds; at most 2000 frames.

### 3D models from a picture

```bash
prod push teapot ~/Desktop/teapot.jpg               # one object, seen a little from above
prod model3d teapot                                  # .glb, .usdz, .stl, turntable, preview
prod model3d mug TEXTURE=4096 DETAIL=320 TURN=0      # sharper colours, finer grid, no turntable
prod model3d mug METAL=1 ROUGH=0.3 DELIGHT=0.5       # another material, less of the photo's light
prod model3d dog ENGINE=hunyuan                      # a cleaner shape (Hunyuan3D-2mini; not for EU, UK, KR use)
open ~/Production/*/teapot-model3d/*.usdz            # after prod pull: Quick Look turns it
```

- TripoSR (Stability AI and Tripo AI, MIT licence) on the GPU: the object is cut
  out with BiRefNet (as `prod ai rmbg`; `CUTOUT=0` for a ready transparent PNG),
  the model builds its shape in under a minute, and the picture itself is laid on
  the side it shows as a texture (`TEXTURE=2048`, 512-4096, or 0 for colours on
  the mesh corners); the sides it does not show take the model's guess.
  `DETAIL=256` (128-320) is the grid; `FILL=0.85` how much of the picture the
  object fills before it goes in.
- Each part of the look is a setting of its own:

  | Setting | Default | What it changes |
  |---|---|---|
  | `SMOOTH` | 0.5 (Hunyuan 0) | irons the ripples out, the volume kept |
  | `FACES` | 60000 (Hunyuan 100000) | the most faces, after a clean remesh |
  | `TILT` | auto | stands an object photographed from above upright; degrees, or 0 |
  | `DELIGHT` | 0 | takes the photo's own light and shade out of the colours |
  | `ROUGH`, `METAL`, `COAT` | 0.8, 0, 0 | the material |
  | `RELIEF`, `DISPLACE` | 0 | bumps from the picture's detail; the gain is small |

- More sides: push `<name>_back.png`, `_left`, `_right`, `_top` beside
  `<name>.png` (left and right as the viewer sees them) and real pixels replace
  the guess there. The shape still comes from the front picture only, so an edge
  can miss by a little.
- `<name>_material.txt` gives one colour its own material:
  `#c8a860: metal 1, rough 0.25` (`within 20` is how near a colour must be).
- `<name>_parts/` holds `shape.obj`, `color.png`, `normal.png`, `roughness.png`,
  `metallic.png`, `ao.png` and `parts.json`. Edit one, push the folder into a
  project and run `prod model3d` again: the model is put together from the files
  in seconds, with no AI and nothing else changed.
- Job `<project>/model3d`, per picture: `<name>.glb` (Blender, the web, game
  engines), `<name>.usdz` (Quick Look and AR on the Mac and iPhone), `<name>.stl`
  (3D printing, longest side 100 mm; scale it in the slicer), `<name>_turntable.mp4`
  (`TURN=120` frames, 0 for none), `<name>_preview.jpg` (the cut-out and three
  views) and `model3d.txt`. Blender renders the views headless. `LIGHT=real`
  (default) draws them with real light and shadows (Cycles on the GPU, the same
  lights as `prod rig`, `prod_blend_light.py`; about 50 s more a model), with the
  model's true colours; `LIGHT=studio` is the old quick Workbench look. On a
  Hunyuan dog prod score went from 42 to 48.
- `ENGINE=hunyuan`: Hunyuan3D-2mini (Tencent) makes the shape instead: smooth,
  with clean ears, legs and backs where TripoSR's is ridged and lumpy. Its own
  texture model needs more than the 6 GB card, so the picture is laid on the side
  it shows, and TripoSR is run too for the colours of the sides it does not.
  Thin parts can come out as loose pieces. `SEED=12345` draws another shape. It
  takes two to three minutes more a picture.
  Its licence (Tencent Hunyuan 3D 2.0 Community License) does not allow use in
  the EU, the UK or South Korea, and model3d.txt carries its notice: keep
  TripoSR for work going there.
- The back of the object is the model's guess: check the turntable before you
  use or print it. Clear single objects work best; people, scenes and thin parts
  (handles, straps) come out rough. About 5 minutes a picture, most of it the
  turntable (Blender draws it on the CPU); `TURN=0` takes about a minute. At
  most 20 pictures a job.
- Installed by `ai-setup` in its own venv (`~/.local/share/prod/triposr-venv`:
  torch 2.6, transformers 4.44; its pins clash with `ai-venv`), the TripoSR
  source at a pinned commit in `~/.local/share/prod/triposr` and the model
  (1.6 GB, pinned) in `~/.cache/prod/models/triposr`. `prod_model3d.py` runs in
  `ai-venv` and calls `prod_model3d_run.py` in that venv. Its CUDA marching
  cubes is replaced by scikit-image's (no compiler on WSL), and the texture is
  baked on the CPU (`prod_model3d_surface.py`). Hunyuan3D-2 has its
  own `.venv` in `~/.local/share/prod/hunyuan3d` (torch 2.7, transformers 4.48:
  newer ones rename its image encoder's weights), its source at a pinned commit
  in `src/`, and the 2mini turbo shape model (1.6 GB, pinned) in
  `~/.cache/prod/models/hunyuan3d`; `prod_model3d_hy.py` runs there.

### Bones and motion for a 3D model (rig)

```bash
prod model3d fox                                    # a 3D model from a picture first, or ...
prod push fox ~/Desktop/fox.glb                     # ... push your own .glb .gltf .obj .fbx
prod rig fox                                        # bones, a looping idle motion, a video
prod rig fox MOVE=idle,wiggle,hop SECONDS=6         # three motions, 6 s each
prod rig fox SEED=7                                 # another skeleton when one looks wrong
prod rig fox MOVE=walk,run                          # walking and running on the spot
prod rig fox MOVE=walk FACE=back                    # when it walks backwards
```

- UniRig (VAST AI Research and Tsinghua University, MIT licence) on the GPU,
  free: it draws a skeleton that fits the shape (animal, toy, character, plant,
  object) and works out how much each bone moves each part of the surface (skin
  weights). Blender then moves the bones by themselves, so it works on any shape:
  bones further from the body swing more and a little later than their parent,
  and every clip loops. `MOVE=idle` (breathing, a slow sway), `wiggle` (lively:
  tails, ears and legs swing), `hop` (jumps on the spot), `walk` or `run`; a list
  makes one clip each. `SECONDS=4` (2-12), `STRENGTH=1` (0.3-2), `SIZE=720` for
  the video. `LIGHT=real` (default) draws the video with real light: Cycles on
  the GPU, a key, fill and rim light that turn with the camera, soft shadows on
  the floor, about 1.3 s a frame (a 4 s walk took 260 s in all, 244 s with studio). The model's own colours are
  kept (`prod model3d`'s vertex colours are sRGB). `LIGHT=studio` is the old
  quick flat look (Workbench, no shadows). On the same dog prod score went from
  30 (studio) to 48 (real).
- `walk` and `run` (`prod_rig_gait.py`): UniRig's bones have no names, so the
  skeleton is read from its shape. Chains of bones whose tip reaches the floor
  are legs; on two legs, chains from the upper body off to a side are arms;
  chains behind the body are tails; the head is the highest other chain, or on
  four legs the one with the thickest end (a raised tail can stand
  higher than the head, but it is thin). Legs
  swing from the hip, the knee bends while the foot is off the floor, and the
  body bobs twice a step. Two legs step left, right with the arms swinging
  against them; four legs walk in the order a dog does (back left, front left,
  back right, front right) and run as a trot (diagonal pairs). Whole steps only,
  so the clip loops; the model stays on the spot (game engines move it). Forward
  is the way the feet point, else towards the head (on four legs, along the
  body);
  `FACE=back` turns it round, `left`/`right` a quarter. A model without legs
  that reach the floor gets no walk (`rig.txt` says so; its other moves are
  made). rig.txt also says what was found, such as "four legs, 1 tail(s)".
- The video's camera starts on the side the model faces (walk and run: its
  right side, to see the legs). `prod model3d` files face +Y in Blender
  (trimesh writes them that way); other glTF files face -Y, glTF's own rule.
  `FACE=` also turns the camera when a pushed model shows its back.
- Job `<project>/rig`, per model: `<name>_rig.glb` (the bones, no motion),
  `<name>_<move>.glb` and `.fbx` (the bones and the motion: three.js, game
  engines, Blender, Unity, Unreal), `<name>_<move>.mp4` (the motion, the camera
  turning slowly), `<name>_bones.jpg` (the model, and the skeleton over it) and
  `rig.txt`. With no model in the project folder it rigs the `.glb` files of the
  project's latest `prod model3d` run.
- The skeleton is the model's guess: check `<name>_bones.jpg`; `SEED=<n>` draws
  another. One whole object works best (a scene gets one skeleton across it
  all). These are generic motions, not acting: for that, open the `.fbx` in
  Blender and pose the bones. A `prod model3d` fox (110,000 faces) got
  19 bones (back, head, four legs, tail) in under 3 minutes; each motion then
  takes about 2.5 minutes (Blender draws the video on the CPU, without shadows:
  with them it is 25 times slower). At most 10 models a job.
- Installed by `ai-setup`: UniRig at a pinned commit in
  `~/.local/share/prod/unirig` with its own `.venv` (Python 3.11, torch 2.6 +
  CUDA 12.4, bpy 4.2, flash-attn, spconv), and its skeleton and skin
  checkpoints (5.8 GB, pinned) in the Hugging Face cache, linked into
  `experiments/`. The checkpoints keep their settings as `box.Box`: a
  `sitecustomize.py` in that venv lets `torch.load(weights_only=True)` accept
  just that type instead of turning the safe loader off. The skin step draws
  with Mesa's software OpenGL (WSL has no display). `prod_rig.py` runs in
  `ai-venv`, calls UniRig's scripts, then Blender with `prod_rig_blend.py` (and
  `prod_rig_gait.py` for walk and run, `prod_blend_light.py` for the light).

### Footage library

```bash
prod footage add ~/Movies/broll/*.mp4 SOURCE='Pexels, free to use'  # into the library; queues footage/index
prod footage                                   # list: length, shots, tags, speech, source
prod footage find ชายหาด ต้นมะพร้าว              # moments that look like it (Thai or English)
prod footage find กาแฟดริป --show                # ... and a contact sheet of the hits, opened here
prod footage use broll_mix@5.0-11.0 clip-58cab4@1.3-4.6 promo PAD=0.5  # cut into ~/art/inbox/promo
prod ai assemble promo                         # then edit as usual
```

- The library is `~/art/footage/` on WSL (backed up with the rest of `~/art`).
  `prod footage add` copies the files to `_incoming/` and queues the GPU job
  `footage/index` (it alerts the phone when done). Videos and pictures; names
  come from the file names (a Thai name becomes `clip-a1b2c3`, the list shows
  the original). The same file twice is kept once.
- Indexing: shots are cut where the picture changes (`SCENE=0.3`), and in the
  middle of a crossfade (frames 1 s apart that differ a lot, with the frame
  between them a mix of the two; a pan or someone moving is not a mix and
  stays one shot), then a
  fingerprint is taken every 3 s inside each shot (`STEP=3`; at most 1,500 per
  clip) with SigLIP 2 (`google/siglip2-so400m-patch16-256`, about 4.5 GB,
  downloaded on first use, 2.3 GB of GPU memory). Whisper (`large-v3-turbo`,
  voice detection on, `SPEECH_LANG=auto`) writes down what is said; lines that
  look like noise made into words are dropped, `SPEECH=0` skips it. Each shot
  gets a thumbnail and a label for the list (city street, beach, food ...).
  The job folder has `added.txt` and `footage_sheet.jpg`, one picture per
  shot. A 22 s clip of 4 shots took 12 s.
- `find` (CPU, about 5 s): the words are matched against every fingerprint;
  each hit is the best shot of a clip (at most 3 per clip; the 8 s around the
  best moment of a shot longer than 12 s), written `name@start-end`. Your own
  `TAGS` add a little. SigLIP 2 reads Thai directly (no translation); on the
  test, the right shot came first for every Thai and English query, scoring
  about 0.08-0.13 against 0.06 or less for the rest. Under 0.06 it says that
  nothing looks much like the words. "said" lists the speech lines that
  contain all the words; a Thai word of 4+ letters may differ by about a
  quarter, since Whisper often mishears one sound ("กาแฟริบ" for "กาแฟดริป").
  The smaller `siglip2-base` also reads Thai but separated the test pictures
  far less clearly.
- `--show` makes a contact sheet of the hits (the frame each was found at) in
  `~/Production/footage/` on the Mac and opens it.
- `use` cuts each hit into the project (H.264 at quality 18 with NVENC, AAC
  sound; a picture is copied) as `<name>_<start>-<end>.mp4`; `PAD=0.5` adds
  half a second each side. It prints each clip's `SOURCE` for the credits.
- `tag <name> TAGS=a,b SOURCE=..` changes your tags; `rm <name>` deletes the
  clip, its fingerprints and thumbnails; `reindex [name]` indexes again (all
  clips when none is named), e.g. after a change of model or `STEP`.

### B-roll over a talking video

```bash
prod push talk1 ~/Movies/talk.mp4
prod ai broll talk1                      # footage from the library where the words fit
prod ai broll talk1 GAP=3 SHARE=0.6      # more inserts, closer together
prod ai broll talk1 MINSCORE=0.13        # only clear matches
prod pull talk1/broll                    # talk_broll.mp4 and talk_broll.txt
```

- Needs footage in the library first (`prod footage add`, see above); the
  footage itself is not changed, and a shot is used at most once per video.
- Whisper (`large-v3`; turbo heard "ชายหาดไซลขาว" for "ชายหาดทรายขาว") writes
  down what is said, cut into short phrases at pauses (0.25 s) and at the
  spaces between Thai phrases. The small language model of `prod gen` turns
  each phrase into one or two short English noun phrases of what a camera
  could film ("white sand beach"), each looked for on its own. SigLIP 2
  matches those far better than the Thai: on the test footage "white sand
  beach" scored 0.13 and "hot coffee in a small cafe" 0.15 against the right
  picture, while the Thai "ชายหาด" scored 0.05 and "ขอบคุณที่รับชมครับ" (thank
  you for watching) wrongly scored 0.10 against an unrelated clip.
  `TRANSLATE=0` looks for the Thai words themselves.
- The best-matching phrases get footage first, at least `MINSCORE=0.1`
  (unrelated words score 0.00-0.06). Each insert starts with its phrase, lasts
  as long as it is said (`MINLEN=1.5` to `MAXLEN=4` s), fades in and out
  (`FADE=0.2`), fills the frame (cropped to the talk's size), and keeps
  `GAP=6` s of speaker from the next. None in the first `START=2` s, and at
  most `SHARE=0.4` of the video under footage. Sound and length stay the
  talk's own.
- `<name>_broll.txt` lists each insert (time, the words, what was looked for,
  the clip as `name@start-end` and its score) and every phrase left out with
  its best score: change the footage or `MINSCORE` from there, or cut your own
  with `prod footage use` and Final Cut Pro.
- Test: a 20 s Thai voice-over about a beach trip, a coffee and a render, with
  4 pieces of footage. The beach went over "ชายหาดทรายขาว" (0.13) and the
  glass sculpture render over "เรนเดอร์ประติมากรรมแก้ว" (0.12-0.17); the
  greeting, "thank you for watching" and the line on taxes got nothing. The
  coffee was missed: the voice-over ran "น้ำทะเลใสมาก แล้วแวะนั่งดื่มกาแฟ" into
  one phrase, and the language model named the sea and "small café seating".
  Real speech pauses between sentences, which gives cleaner phrases. Whisper,
  the language model and SigLIP took 12 s, rendering 4 s.

### Cleaning up sound

`prod push clip1 talk.mp4` and `prod ai denoise clip1`, or `prod ai loudness
clip1` for the level alone. Audio files come back as 48 kHz 24-bit `.wav`;
videos keep their picture untouched (copied) and get the cleaned sound as AAC
(Opus in `.webm`). Files without a sound track are skipped.

- `denoise` suits steady noise (hiss, fan, air conditioner, hum). It does not
  remove music, voices in the background or sudden sounds. On a test clip the
  noise in the pauses went from 20 dB to 33 dB below the speech, with every
  word still read back correctly by Whisper.
- The gate lowers sound 16 dB or more below the speech level by up to 20 dB,
  so pauses get quieter but never fully silent. Raise `NR` for heavy noise;
  too high makes voices sound watery.
- Loudness is measured (EBU R128) after the cleaning and reached with one
  fixed gain, so quiet passages are not pushed up the way `loudnorm`'s dynamic
  mode would. A limiter keeps peaks at -1 dBTP.

### Studio-quality speech

`prod push talk1 interview.mp4` and `prod ai studio talk1`. Where `denoise`
filters the noise out, `studio` listens to the voice and draws it again clean
(Sidon v0.1 from the University of Tokyo, MIT, on Meta's w2v-BERT 2.0, MIT;
960 MB, fetched on first use, pinned). It fixes what a filter cannot: room
echo, a phone or laptop microphone, a dull voice, clipped peaks, loud street
noise. It works in Thai and the other languages w2v-BERT knows.

```bash
prod ai studio talk1                 # only the voice is kept, -14 LUFS
prod ai studio talk1 MUSIC=keep      # a vlog with music: the music stays under the voice
prod ai studio talk1 MIX=0.15        # a little of the original room back if it sounds too dry
prod ai studio talk1 LUFS=-16        # podcast level
```

- Every audio and video file in the project is done. Audio comes back as
  `<name>_studio.wav` (48 kHz, 24-bit, mono); a video keeps its picture
  (copied) with the new sound. `<name>_ab.mp3` plays the first 10 s before, a
  short beep, then the same 10 s after: listen to it first.
- Without `MUSIC=keep` everything that is not the voice goes, music too. With
  it, Demucs takes the voice out of the music first, only the voice is
  restored, and the music is laid back under it at its old level.
- The voice is read a minute at a time with 2 s overlaps that are cross-faded,
  so long recordings have no seams. About a minute of sound takes a few
  seconds; the job needs 1.5 GB of the GPU.
- The voice is drawn again, not filtered: one person speaking at a time works
  best. Two people talking over each other, singing, or noise louder than the
  voice can come out blurred or with a changed word.
- Tests (20 s of Thai speech, made worse three ways and compared with the
  clean original): the noise in the pauses went from 27, 22 and 6 dB below
  the speech (room echo, phone, street noise at 5 dB) to 41-46 dB below, and
  the sound came much closer to the clean original (log-spectral distance
  2.8 / 3.7 / 4.4 down to 1.6 / 1.5 / 1.7). Whisper's character error rate
  against the script: phone 3.4 % -> 2.7 %, street 19.1 % -> 10.9 %, but room
  5.8 % -> 6.5 %: with heavy echo a few syllables were drawn as different ones
  ("ง่าย" came out like "หน้าไอ"). The clean original scores 5.5 %. The
  output lines up with the input within 4 ms (no lip-sync shift), the joins of
  a 3-minute file are no rougher than the rest of it, a video with music under
  the voice kept its music with `MUSIC=keep`, and 192 s of sound took 18 s.

### Thai voice-over

`prod tts launch script.txt` copies the UTF-8 text to `~/art/inbox/launch/` and
queues job `launch/tts` (a new version each run): `script.wav` (48 kHz, at
`LUFS`), `script.mp3` and `script.srt`. Three engines can read it.

**Eleven v4 (`ENGINE=eleven`, the default since 2026-12-31):** ElevenLabs' `eleven_v4`, first in the owner's blind listening.

- `VOICE=Bella` (a warm woman, the default), `Will` (a relaxed young man), `Jessica` (a playful young woman) and 18 more
  (the list is in `wsl/prod_eleven_voice.py`; a wrong name prints it). `MOOD='teasing, playful'` says how, in English.
  A script can say both for itself in its first lines, as below for Gemini.
- It never goes over the letters of the account's plan (free: 10,000 a month; the mood counts too). It looks at what is
  left first; when the whole job does not fit, nothing is read and the job says so. It never goes on in another voice by
  itself: the owner chooses. The same words, voice, mood and `SEED` are kept and cost no letters twice.
- **What was read on the free plan has no commercial licence.** The sound files say so inside: `prod rights` marks a job
  whose project holds such a voice, and `prod post` warns. On a paid plan the same script is read anew.
- The key is `ELEVENLABS_API_KEY` from the hub's `secret` tool; it is not stored here.

**Gemini (`ENGINE=gemini`, the backup; also taken when all the voices named are Gemini's):** Google's `gemini-3.8-flash-tts` on its free quota.

- `VOICE=Sulafat` (warm, the default), `Achird` (friendly), `Leda` (youthful) and 27 more (the list is in
  `wsl/prod_gemini_voice.py`; a wrong name prints it). `MOOD='teasing, playful'` says how, in English.
- A script can say both for itself in its first lines, so one job reads a whole talk: `voice: Achird`, then
  `mood: disappointed, sighing`, then the words. These lines are not read aloud.
- Only the free quota is meant to be used: the key belongs to a Google project **without billing**. The program cannot
  see that. When the quota is used up the job stops and says so; what was read is kept, so the same job run later goes on
  where it was. The free quota was 10 requests a day on 2026-12-31, counted from midnight in California (14:00 or 15:00 in
  Thailand): `GEMINI_DAY=10`. `SEED=2` asks for another reading of the same words.
- So the lines of one voice in a job go out together, each in its own mood, up to `TOGETHER=8` in a request, and are cut
  apart here: Whisper hears where each line ends, else the long pauses between them say it. A talk of three voices is
  three requests. When neither is sure, the job stops and keeps the sound; `TOGETHER=1` asks for every line on its own.
- **On the free quota Google may read and use the words: never a client's text or anything private.** `ENGINE=f5` for
  those.
- The key is `GEMINI_API_KEY` from the hub's `secret` tool; it is not stored here.
- Numbers, `%` and English words are read as they are written.

**F5 (`ENGINE=f5`, or `VOICE=` a voice made with `prod voice`):** on the GPU of WSL. It uses
[F5-TTS](https://github.com/SWivid/F5-TTS) (MIT code) with the
[F5-TTS-THAI](https://huggingface.co/VIZINTZOR/F5-TTS-THAI) model; Thai and
English words both work. About 10 s of speech takes 6-8 s on the RTX 3050.

- F5: the text is split on blank lines (a 0.6 s pause), lines and spaces into
  pieces of at most `MAXCHARS=100` characters, each read on its own (a 0.2 s
  pause between): the model reads long text badly. Numbers become Thai words
  (`1,500` → หนึ่งพันห้าร้อย; more than 7 digits are read digit by digit, as
  for a phone number), `ๆ` repeats the word before it, and symbols are dropped.
- `SPEED=0.85` by default: at 1.0 a 33 s script came out rushed (about 9
  syllables a second) and Whisper, listening back, got about twice as many
  words wrong ("เต็มหมด" for "เต็มไปหมด", a dropped "เพิ่ม"); 0.85 took 38 s.
  `SPEED=0.8` if words still come out wrong, `1.0` for faster. `SEED=<n>` gives
  the same reading again (each run prints the seed it used). `STEPS=32` and
  `CFG=2.0` rarely need changing.
- It still misreads some words, especially rare ones and tones (in tests
  "ประติมากรรม" and "เสียงพากย์" were heard wrong): listen before using it,
  then rewrite the word the way it sounds, or try another `SEED`.
- License: the code is MIT and the Thai model card says CC-BY-4.0, but the
  F5-TTS base model it was trained from is CC-BY-NC-4.0 (non-commercial).
  Whether it may be used in paid client work is unclear: check before using it
  there.

### Voices

F5 copies a voice from a short recording. With `ENGINE=f5` and no `VOICE=` the job uses the
voice named `default`, else the model's own sample voice.

```bash
prod voice                                             # list the voices
prod voice book ~/Desktop/me.m4a 'ข้อความที่พูดในคลิปนี้ทุกคำ'    # make or replace one
prod tts launch script.txt VOICE=book
```

- The recording: one person, 3-12 s of speech (5-10 s is best), no music or
  echo. Silence at both ends is trimmed; it is kept as
  `~/art/voices/<name>/voice.wav` (24 kHz mono) with `voice.txt`.
- **The text must match the recording word for word.** Leave it out and Whisper
  writes it down, but Whisper is not exact; when the text misses words, the
  voice-over repeats them at the end of a piece (seen in testing). Check the
  printed text and make the voice again with the exact words if needed.
- Only copy voices of people who agreed to it.

### Colour grading

```bash
prod push trip a.mp4 b.mp4 ref.jpg           # clips, plus a picture with the colours wanted
prod ai grade trip MATCH=ref.jpg             # every clip's colours matched to ref.jpg
prod ai grade trip trip/film LUT=film        # a built-in look, as its own job
prod ai grade trip MATCH=first LUT=teal-orange STRENGTH=0.6   # both, held back
prod lut add ~/Downloads/kodak.cube          # a LUT into the library on WSL
prod ai grade trip LUT=kodak                 # ... used by name
```

- Offline on the CPU with numpy and ffmpeg's `lut3d`; seconds per clip plus
  the encode (H.264 quality 18, NVENC when it works; sound copied; pictures
  stay in their own format).
- `LUT=`: a built-in look (`warm`, `cool`, `teal-orange`, `film`, `bw`,
  `vivid`, `fade`; `prod lut` lists them), a `.cube` pushed into the project,
  or one in the library `~/art/luts` (`prod lut add`). 3D `.cube` only, with
  the usual 0-1 domain.
- `MATCH=`: a picture or clip in the project, or `first` (the first file by
  name). Each other file's brightness, contrast, colour cast and saturation
  are moved to the reference's (Reinhard transfer in Lab over 8 frames,
  with clipped blacks and whites left out). The reference itself is left
  as it is. It is held back: lightness moves at most 15 and colour at most
  10 Lab units (`grade.txt` says "held back" when a file wanted more: a
  reference from similar light will match better), and the change fades out
  toward black and white, so blacks, fades and white titles get no cast.
  On the test, two clips made too blue and too yellow came from 12.5 and
  15.1 Lab units away from the reference to about 1.
- With both, the colours are matched first and the look goes on top;
  `STRENGTH=0.1-1.0` uses part of the change.
- Every file gets its own `<name>_grade.cube` (33 points): load it in Final
  Cut Pro (Custom LUT effect) or any editor to get the same result on the
  full-quality original. `grade.jpg` shows before | after for up to 6 files
  (for a clip, the frame with the most detail, not a fade to black).
- It moves colours as a whole: it does not track skin or a sky. For shots
  from very different light, match to a reference from similar light.

### Dubbing into another language

```bash
prod push trip talk.mp4                        # a video with speech (Thai or any language)
prod ai dub trip TO=en                         # English, in the speaker's own voice
prod ai dub trip trip/dub-ja TO=ja             # Japanese, as its own job
prod pull trip/dub                             # talk_en.mp4, .srt, _voice.wav, .txt
# wrong names or words? edit talk_en.srt (text only) and push it back:
prod push trip talk_en.srt && prod ai dub trip TO=en
```

- Steps, offline on the GPU: Whisper `large-v3` writes down the speech line
  by line (`MODEL=large-v3-turbo` is faster but mishears more Thai);
  Qwen3-4B (the `prod gen` translator) translates, asked to keep each line
  about as long to say; Demucs `htdemucs` splits the voice from the music and
  other sounds; a new voice reads each line, copied from 5-12 s of the
  speaker (or `VOICE=`, a voice made with `prod voice`); the voice goes over
  the original background at -14 LUFS, the picture is copied untouched.
- `TO=`: `th` (F5-TTS-THAI, as `prod tts`) or one of the 23 languages of
  Chatterbox Multilingual (MIT): `en zh ja ko ar da de el es fi fr he hi it
  ms nl no pl pt ru sv sw tr`. The setting is `TO`, not `LANG` (the locale).
- Timing: each line starts where the original did. A line that runs long is
  sped up (rubberband, at most `MAXSPEED=1.25`) and only then pushes the next
  one later; `<name>_<TO>.txt` lists every line with the original, the
  translation and how it was fitted ("sped up x1.14", "starts 0.4s late").
  For Thai the length is set for F5 (about 14 letters a second, at most the
  room it has), since F5 guesses it badly after a sample in another language.
- `MIX=replace` (default) drops the original voice; `MIX=over` keeps it 18 dB
  lower under the new one (news-style voice-over); the music stays as it was.
- A fixed translation: push `<name>_<TO>.srt` back to the project (times and
  text as the job wrote them, edited) and the next run reads those lines
  instead of translating. Check names and places in the `.txt` first:
  Whisper and the translator get them wrong most often.
- Speed on the RTX 3050: a 19 s clip took about a minute (models loading
  included). On the test (machine-made Thai speech) English, Japanese and
  Spanish read clearly and in time; Thai from English too, but English
  words left inside a Thai line come out garbled (write them in Thai).
- Chatterbox adds Resemble's inaudible Perth watermark to its voice. Its
  model (`ResembleAI/chatterbox`, about 3.2 GB, MIT) and a 35 MB word list
  for Chinese download on first use; Demucs weights (80 MB) too.
- Only dub people who agreed to have their voice copied.

The dub voices run from a third venv, `~/.local/share/prod/dub-venv`:
`chatterbox-tts==0.1.7` pins torch 2.6.0 (`cu124` index) and transformers
5.2.0, so it gets them alone, installed without its gradio web UI. Demucs
4.1.0 goes into the AI venv.

The voice-over runs from its own venv, `~/.local/share/prod/tts-venv`, because
F5-TTS pins clash with the tools above: torch and torchaudio from the same
`cu129` index, `f5-tts==1.2.0` without its web UI and training extras (its
model package still imports the trainer, hence `accelerate`, `datasets` and
`wandb`), `pythainlp` for Thai text. `torchaudio.load` now needs `torchcodec`,
whose wheels need CUDA 13, so `prod_tts.py` reads audio with `soundfile`.
`ai-setup` also downloads the model files at pinned revisions and checks their
SHA-256 (F5-TTS-THAI 1.3 GB, Vocos 52 MB); both `.pt`/`.bin` files load with
`weights_only=True`.

Installed by `wsl/ai-setup` into `~/.local/share/prod/ai-venv` (Python 3.12
from uv). Everything uses CUDA 12: torch and torchvision from the PyTorch
`cu129` index bring the cuBLAS 12 and cuDNN 9 wheels that ctranslate2 needs;
`onnxruntime-gpu` stays at 1.26 because 1.27 and later need CUDA 13. `prod-ai`
puts those wheel libraries on `LD_LIBRARY_PATH`. Models download on first use
to `~/.cache/prod/models` (Whisper large-v3 3 GB, BiRefNet 1 GB, Real-ESRGAN
64 MB, checked against its SHA-256).

## Layouts (posters, posts, banners, carousels)

```bash
prod push fest lantern.jpg                           # one or more pictures
prod layout fest TITLE='เทศกาลโคมไฟ|ริมน้ำเจ้าพระยา' SUB='ชมโคมลอยนับพันดวง' \
  PRICE='฿299' CTA='จองบัตรเลย' INFO='15-17 พ.ย. · ท่าเรือมหาราช' SIZE=post,story,wide
prod layout fest STYLE=split SIZE=square             # picture and a colour panel
prod layout fest SIZE=A3 TITLE='...'                 # poster: PNG with bleed + print-shop files
prod push shop shampoo_cutout.png                    # a cut-out from prod ai rmbg
prod layout shop STYLE=frame TITLE='แชมพูสมุนไพร' PRICE='฿189' CTA='สั่งซื้อ LINE @shop'
```

- Every picture in the project becomes a design per `SIZE`: `post` (1080x1350),
  `square`, `story` (1080x1920, text kept out of the top 12 % and bottom 20 %),
  `wide` (1920x1080), `cover` (1640x624 Facebook page cover, text kept in the
  middle phones show), `A5`-`A2` (300 dpi, `-l` for landscape) or `WxH` pixels;
  several at once with commas.
- `STYLE=overlay` (default): the picture fills the page and the text sits on the
  calmer side over a dark fade, just strong enough for 4.5:1 contrast. A picture
  whose shape is far from the page's (a square photo on a wide banner) is not
  cropped hard: it stays whole on the side away from the text and blends into a
  blurred copy. `split`: picture and a colour panel; `frame`: the picture inset
  with rounded corners on a light background; `WHOLE=1` keeps all of it, for artwork on sale.
- Crops keep faces in the frame (YuNet, as `prod ai reframe`), else the busiest
  part (`FOCUS=` to choose). A transparent PNG (from `prod ai rmbg`) is placed
  whole with a soft shadow, which suits product posts.
- Colours come from the picture: a vivid accent for the price tag, button and
  line, and a dark panel or light background in its colour family. `ACCENT=`,
  `BG=` and `COLOR=` (text on pictures) override them; the brand kit's `COLOR`,
  logo (`LOGO_POS`, `LOGO_SIZE`) and font are used when there is one
  (`prod brand`). Without a brand font the text is Kanit (Cadson Demak, SIL Open
  Font License; downloaded once at a pinned commit); characters a brand font
  lacks (Thai in a Latin font) are drawn in Kanit.
- `TITLE` breaks Thai lines between words (pythainlp); `|` forces a break, and
  the tool keeps your breaks while the text stays large. Text shrinks to fit;
  `layout.txt` warns when it gets too small for a phone or a picture had to be
  enlarged (run `prod ai upscale` first).
- Carousel: `CAROUSEL=1` makes all pictures pages of one post in name order, the
  text on the first page and page dots on every page. For text per page, push a
  `pages.txt`:

  ```text
  title: 3 เหตุผล|ที่ต้องมางานนี้
  sub: ปัดดูต่อ →
  ---
  image: lantern.jpg
  title: 1. โคมลอยนับพันดวง
  ---
  image: shampoo_cutout.png
  style: split
  title: 2. ของที่ระลึก
  price: ฿189
  ---
  title: 3. เข้าฟรี!
  cta: ลงทะเบียน bit.ly/xxxx
  ```

  A block without `image:` is a page of text on the first picture's colours.
  Files are numbered `01_...`, `02_...` in posting order.
- Job `<project>/layout`: `<name>_<size>.jpg` (print sizes: `.png` at 300 dpi with
  3 mm bleed, and `print/` with the CMYK PDF, TIFF and proof from `prod print`),
  `layout_sheet.jpg` (all designs side by side) and `layout.txt`. No GPU; a few
  seconds a design.

## Print files (posters, cards)

```bash
prod push expo poster.png flyer.pdf         # pictures or PDF pages (from Canva, Affinity ...)
prod print expo SIZE=A3                     # job expo/print: files for the print shop
prod print expo SIZE=card MARKS=0           # name cards, page and bleed only (online printers)
prod print expo SIZE=600x900mm DPI=150 PAPER=uncoated   # big poster on offset paper
prod print expo PROFILE=shop.icc            # the shop's own colour profile, pushed into the project
prod pull expo/print                        # then send <name>_print.pdf and the line from print.txt
```

Each picture (PNG, JPG, TIFF, WebP) or PDF becomes:

| File | What |
|---|---|
| `<name>_print.pdf` | CMYK, the colour profile embedded (also as the output intent), page plus bleed, crop marks outside the bleed, trim and bleed boxes set. A PDF in gives one page per page |
| `<name>_print.tif` | the same page plus bleed as a CMYK TIFF (LZW, profile and DPI set, no marks) for shops that take pictures; `_pN` per PDF page |
| `<name>_proof.jpg` | screen \| paper \| colour shift: the paper view is the CMYK file shown with the paper's white; pink marks what changes colour noticeably; red line = the cut, blue = the safe area for text |
| `print.txt` | per file: size and pixels, the fit, sharpness, colour shift and the most ink, then a line in Thai to send to the shop (size, bleed, marks, profile, DPI) |

- `SIZE=`: the finished size after the cut: `A0`-`A6`, `card` (90x55 mm,
  the Thai name card), `card-eu` (85x55), `postcard` (4x6 in), `letter`,
  `50x70` (cm), or `600x900mm`, `30x40cm`, `18x24in`. Default A4. Each picture
  is laid portrait or landscape like itself (`ORIENT=portrait|landscape` to
  force it).
- `BLEED=3` mm of picture past the cut on each side (what most shops ask);
  `BLEED=0` for none. `SAFE=5` mm is the band inside the cut to keep text out
  of (drawn on the proof only).
- `FIT=auto`: a picture already shaped page-plus-bleed is used whole
  (`cover`); one shaped like the page (a design made without bleed) gets its
  edges mirrored into the bleed (`mirror`), so nothing inside the cut is
  lost; any other shape fills the page and the overflow is cut from the
  middle out (`cover`), and `print.txt` says how much (a warning past 10%).
  `FIT=contain` keeps the whole picture inside the cut with white around.
- `DPI=300` (150-600). `print.txt` gives the picture's own sharpness at that
  size: 250 ppi and up is good, 150-249 is fine for posters seen from a step
  back, under 150 is a warning (run `prod ai upscale` first). A page that
  would pass 120 megapixels (A0 at 300) is made at a lower DPI, and it says so.
- Colour: `PAPER=coated` (FOGRA39, the ISO Coated v2 condition: art paper,
  what most shops print to), `uncoated` (FOGRA29: offset and writing paper),
  `newsprint` (IFRA26), or `PROFILE=<file.icc>` pushed into the project.
  Profiles from the `colord-data` package (`/usr/share/color/icc/colord/`).
  `INTENT=relative` (default, with black point compensation) keeps every
  colour the paper can print exact; `perceptual` eases the whole picture into
  the paper's range, smoother for very vivid pictures. Screen-only colours
  (bright RGB blue, green, orange) always print duller: the proof shows where.
- `MARKS=0` leaves the crop marks out (the PDF page is then page plus bleed),
  for online printers that ask for that.
- Pictures with transparency go on white paper; CMYK pictures are read with
  their own profile (or the paper's when they have none). PDFs are rendered
  by Ghostscript at `DPI` with their bleed box, so text and lines become
  pixels: fine for posters and cards, but send the shop your vector PDF when
  it has small text and they can take it as is.
- Not a full PDF/X check: no font or spot-colour checks, and black text in a
  picture prints in four inks (rich black). For fine body text, ask the shop.
- Offline on the CPU (Pillow with littleCMS, numpy, Ghostscript): an A4 page
  in about a second, A0 in about 20 s.

## Social formats and brand kits

`prod social <project>` turns every image and video in `~/art/inbox/<project>/`
into 9:16 (1080x1920), 1:1 (1080x1080), 4:5 (1080x1350) and 16:9 (1920x1080),
named `<name>_<format>.jpg` or `.mp4` (job `wsl/jobs/social.sh`, installed to
`~/.local/share/prod/jobs/`). Settings:

- `TITLE='ประติมากรรมยามเย็น|Dusk Sculpture'`: text near the bottom, `|` starts
  a new line. Drawn by libass (ASS subtitle), which shapes Thai and falls back
  to another font for characters the brand font lacks; ffmpeg `drawtext`
  cannot. Sized to fit 88 % of the width, at most 7 % of the short side.
- `FORMATS=9x16,1x1`: only some formats.
- `FIT=auto` (default): crop when the crop keeps at least 80 % of the picture,
  else show the whole picture on a blurred, darkened copy of itself. `FIT=crop`
  or `FIT=blur` forces one.
- `BRAND=<name>`, `LOGO_POS=tr|tl|br|bl`, `ONLY='<glob>'`.
- 9:16 keeps the logo and title out of the top 10 % and the bottom 22 %, where
  Reels and TikTok put their buttons and captions.
- Videos encode with NVENC (x264 when NVENC fails). Their sound is measured
  first (ffmpeg `loudnorm`): if `prod qc` would flag it (outside -16.5 to
  -11.5 LUFS, or peaks over -1 dBTP, which crackle after the apps re-encode),
  it is levelled to -14 LUFS with peaks under -1.5 dBTP, and the job log says
  so. A quiet video is raised by 12 dB at most, since more pulls up the hiss
  too (qc then still warns; `prod ai loudness` or a better recording fixes
  it). Sound already in range is copied as it is. `LOUD=keep` leaves every
  video's sound untouched.

A brand kit is `~/art/brand/<name>/`: `logo.png` (transparent background),
optional font files and `brand.env` (`COLOR=#RRGGBB` for the title,
`LOGO_POS`, `LOGO_SIZE=0.16` share of the width, `FONT_NAME`). Set it up from
the Mac: `prod brand <name> logo.png [font.ttf] [COLOR=#FFF3E0] [LOGO_POS=tr]`;
`prod brand` lists the kits. The kit named `default` is used when a job gives
no `BRAND`; without one the job adds no logo and uses Noto Sans Thai.

## Posting to social media

`prod post` sends a `prod social` job straight to each platform's own API
(`wsl/prod-post`, Python standard library only, no third-party service):
Instagram and a Facebook Page through the Meta Graph API, YouTube through the
YouTube Data API, TikTok through its Content Posting API. Scheduling is ours:
a scheduled post waits on WSL and `prod-post.timer` sends it.

### One-time setup (the owner)

The apps, keys and sign-ins are the owner's: create them in the browser, write
the files on WSL, and run `prod post auth ...` in a terminal on the Mac.
`~/.config/prod/social/` holds them (mode 700); `prod-post` refuses a key file
others can read and never prints a key or token.

`ssh -t wsl '~/.local/bin/prod-social-keys meta|youtube|tiktok'` writes each `.env` below for
you: it asks for the id and the secret (hidden), checks their shape and saves
the file with mode 600; nothing is shown or logged.

**Connecting with buttons (`prod connect`).** On the Mac, `prod connect` opens a
page (served by `wsl/prod-connect` on WSL, reached through SSH on ports
8765-8767) that lists Instagram + Facebook Page, YouTube and TikTok with their
state, a field for each app's id and secret, and a Connect button that goes to
the platform's consent page and comes back by itself: no token is copied.
With several Facebook Pages it lists them to pick one. Disconnect keeps the old
sign-in as `<name>.removed`. The page opens only with the key the Mac command
makes, and stops after 30 minutes unused. Each app needs the page's return
address: Meta allows `http://localhost:8767/callback/meta` by itself while the
app is in development mode (a Live app lists it under Facebook Login for
Business > Settings > Valid OAuth Redirect URIs); Google and TikTok use the
same addresses as `prod post auth` (below). A business-type Meta app that
refuses `scope` takes a Login configuration: add `META_CONFIG_ID=<id>` to
`meta.env`.

1. **Meta (Instagram + Facebook Page).** The Instagram account must be a
   professional (business or creator) account linked to the Facebook Page.
   At developers.facebook.com create an app (Business), note App ID and App
   Secret (App settings > Basic) and write `~/.config/prod/social/meta.env`:
   `META_APP_ID=...` and `META_APP_SECRET=...`, then `chmod 600` it.
   `prod post auth meta` explains the rest: in Graph API Explorer pick the app,
   add `pages_show_list`, `pages_read_engagement`, `pages_manage_posts`,
   `read_insights`, `instagram_basic`, `instagram_content_publish`,
   `instagram_manage_insights`, `business_management`,
   Generate Access Token and paste it (input is hidden). It is exchanged for a
   Page token that does not expire; `prod post auth meta --page <id>` picks one of several Pages.
   While the app is in Development mode the posts may be seen only by the app's
   own users: check the first real post and switch the app to Live if needed.
2. **YouTube.** At console.cloud.google.com: a project, enable *YouTube Data
   API v3*, OAuth consent screen (External) set to **In production** (in
   Testing the sign-in expires after 7 days), then Credentials > OAuth client
   ID > *Desktop app*. Write `~/.config/prod/social/youtube.env` with
   `YT_CLIENT_ID=...` and `YT_CLIENT_SECRET=...` (`chmod 600`).
   `prod post auth youtube` prints a Google link; open it on the Mac, sign in
   with the channel's account and allow (Google warns the app is unverified:
   Advanced > continue). The Mac command forwards port 8765 so the sign-in
   comes back to WSL.
3. **TikTok** (only for private tests, see below). At developers.tiktok.com create an app with Login Kit (desktop,
   redirect URI `http://127.0.0.1:8766/callback/`) and the Content Posting API
   with Direct Post, scopes `user.info.basic`, `video.publish` and
   `video.list` (for `prod post stats`). Write
   `~/.config/prod/social/tiktok.env` with `TIKTOK_CLIENT_KEY=...` and
   `TIKTOK_CLIENT_SECRET=...` (`chmod 600`), then `prod post auth tiktok`
   (port 8766 is forwarded the same way). The sign-in lasts a year; the
   24-hour access token is renewed by itself.
4. `prod post channels` shows each account or what is missing.

**Channels: accounts of its own for each series.** What is connected above is the channel
`main`. A series can have its own TikTok, YouTube, Instagram and Page:

```bash
prod post channel my-series 'rule-one*' miss-one-day   # tie its projects (* only at the end)
prod connect --channel my-series                       # the owner signs in to its accounts
prod post channels                                     # every channel, its accounts and projects
prod post rule-one-v5                                  # the plan names the channel
```

- The apps (`*.env`) are shared; the sign-ins of a channel are in
  `~/.config/prod/social/channels/<name>/`, the ties in `channels.json`.
- A project tied to a channel posts only there: `--channel` with another name is refused.
  A project that is not tied goes to `main` unless `--channel` says otherwise, so tie a
  series before its first post. `prod post channel main <project>` unties.
- A channel with no sign-in for a platform cannot post there; it never uses `main`'s.
- An account that one channel has cannot be connected to another: the browser is often
  still signed in to the first account. Sign out there, then connect again.
- `prod post list`, `stats` and `prod score posts` keep the channels apart. `prod studio`
  shows and posts to `main` only. For an AI: `channel` in `prod_post_plan`.

What each platform lets an app like ours do (read on its own pages, 2 January 2027):

- **YouTube** needs no audit: since 2 November 2026 uploads from an unverified API project
  [may be public](https://developers.google.com/youtube/v3/revision_history). An audit is only for more
  than the [default quota](https://developers.google.com/youtube/v3/guides/quota_and_compliance_audits),
  which is 100 uploads a day.
- **TikTok: post by hand in [TikTok Studio](https://www.tiktok.com/tiktokstudio)**, which can also
  schedule. Before its audit an app can only send "only me" posts (`--private`) from an account that is
  itself private, and the audit is not for us: the
  [guidelines](https://developers.tiktok.com/doc/content-sharing-guidelines/) do not accept a tool that
  uploads to the accounts of its own maker or team. So a series needs no TikTok sign-in here; give `--to`
  without `tt`, or leave TikTok out of its channel.

### Posting

```bash
prod social launch TITLE='ประติมากรรมยามเย็น'          # make the formats first
prod post launch --caption-file caption.txt             # only shows the plan
prod post launch --posttext launch/posttext            # each platform its own text (prod ai posttext)
prod post launch --to ig,fb --caption 'Dusk #art' --at '2026-12-08 19:00'
prod post launch/social/v002 --to yt,tt --title 'Dusk Sculpture' --private --now
prod post list                                          # recent and waiting posts
prod post cancel 1208190012ab                           # drop what has not gone out
prod post stats                                         # views and likes, last 30 days
```

- `prod post <project>` is the latest `<project>/social` version; a version or
  another social job can be named. A job with several sources needs
  `--file <name>` (`talk` for `talk_9x16.mp4`). `--to` takes `ig`, `fb`, `yt`,
  `tt` (default: every connected platform).
- It first shows each platform, the file it gets and the caption. With `--now`
  or `--at` (Bangkok time, 2 minutes to 180 days ahead) it then asks `Type yes
  to send it`; without a terminal (or from an agent) it only shows, and `--yes`
  sends. Without `--now`/`--at` it only shows.
- Files: Instagram 9:16 video as a Reel, else 4:5 or 1:1 image; Facebook 16:9
  video (else 4:5, 1:1, 9:16), 4:5 image; YouTube video only, 9:16 as a Short
  when at most 3 minutes, else 16:9; TikTok 9:16 video only.
- `--carousel a,b,c` makes one post of several sources of the job, in that
  order (`all`: every source by name; 2 to 10), from their 4:5 or 1:1 files:
  on Instagram a carousel (videos allowed), on the Facebook Page one post of
  the photos (pictures only). The caption and `--posttext` text are the first
  source's. `prod factory graphic` makes the sources: `--carousel all`.
- Links to our sites get a source for each platform (utm). Our sites are
  `bookchaowalit.com` and its subdomains; more go one per line in
  `~/.config/prod/social/utm-domains.txt`. Each such link gets `utm_source`
  (`instagram`, `facebook`, `youtube` or `tiktok`), `utm_medium=social`,
  `utm_campaign` (default `<job name>_<yyyymm>` of the publish month, e.g.
  `launch_social_202612`; `--campaign NAME` changes it) and `--utm-content NAME`
  when given. A utm value already in the link is kept, and other links are not
  touched. `--no-utm` leaves the links alone. The plan shows each platform's
  final text with its links. The send makes the plan again: give `--campaign`
  when it may be sent in another month than it was planned. The caption
  length is checked after the links grow. YouTube titles are not changed.
- Seeing the result by source: in the analytics of the site (PostHog, Google
  Analytics or similar) group visits by `utm_source` and `utm_campaign`. The
  CRM `source` field gets the value only when the contact or order form of the
  site saves the utm values of the visit into the lead; that form change is
  separate and is not part of `prod post`.
- `--story` posts the 9:16 file (a picture, or a video up to 60 s) as an
  Instagram Story (a Business account only, through the API), which takes no
  caption; the feed shape check does not apply
  to it. `prod factory ad` and `graphic` make these stories.
- Instagram and Facebook fetch the file from R2 through a link valid for 3
  hours, so the job must be in R2 (every job is, unless it failed to upload);
  YouTube and TikTok get the file uploaded from WSL (TikTok in 32 MB parts).
- `--private`: YouTube private, TikTok "only me"; Instagram and Facebook have
  no private posts, so it refuses them. `--ai` sets YouTube's and TikTok's
  AI-generated label. The YouTube title is `--title`, else the caption's first
  line (1-100 characters, no `<` or `>`).
- `--posttext <project>/posttext` (from `prod ai posttext`) instead of a
  caption gives each platform its own text: `<name>_instagram.txt`,
  `_facebook.txt`, `_tiktok.txt` and `_youtube.txt`, whose first line is the
  YouTube title. The source name must match (`promo` for `promo_9x16.mp4`),
  unless the posttext job holds only one.
- Checked before anything is sent: caption length (Instagram and TikTok 2200,
  YouTube 5000, Facebook 60000), at most 5 hashtags on Instagram (its limit since
  December 2025), the YouTube
  title, a file each platform can use, the time, and each file against its
  platform's limits (`prod qc`, below).
- Each platform is tried once and on its own: one failing does not stop the
  others, and nothing is retried by itself. `prod post list` shows each part
  as `queued`, `published` (with the link), `failed` (with the platform's
  error) or `cancelled`. A part found still `sending` (WSL stopped mid-upload)
  is marked failed, never sent again: check the app first.
- Posts are kept as `~/.local/state/prod/posts/<id>.json`. `prod-post.timer`
  (every minute) sends what is due and alerts the phone (`📣` with the link,
  `⚠️` with the error). `prod post cancel <id>` drops the parts not sent yet;
  a published post is deleted in the app.

### Making things from an AI (prod-mcp)

The same MCP server (`wsl/prod-mcp`, registered as in the next section) lets an AI start jobs,
follow them and look at what came out:

| Tool | What it does |
|---|---|
| `prod_run` | Starts one tool or factory as a job: `project`, `tool` or `factory`, `prompt`, `settings` (KEY to value), `files` (text files to write first), `use` (files that finished jobs made), `inputs`, `name`, `when` (`first`, `night`, `HH:MM`). Returns the job name |
| `prod_status` | The queue and the 10 latest jobs; with `job`, its state and the end of its log |
| `prod_result` | A job's files, score and licence warnings; with `file`, a text file, or a small preview of a picture or of a video's last second |
| `prod_cancel` | Stops a job that waits or runs |
| `prod_qa` | `prod qa`: the checks before delivery and the verdict |
| `prod_deliver` | `prod deliver` without `--force`: packs a zip on WSL; nothing is sent |

- It runs the Mac's own `prod` command, which `prod-install` keeps on WSL as
  `~/.local/share/prod/mac-prod`, so a job starts with the same checks as from the terminal.
- It never spends money: the paid tools (`i2v`, `lipsync`, `talk`, `prod ai sfx`, `prod ai lora`)
  and `CLOUD` settings are refused, and every job gets `CLOUD_MAX=0.0001`, which stops
  any fal.ai call. `sfx` and `lora` here are the free ones on the GPU.
- `prod run` (own scripts), `fetch`, `voice`, sharing with a client and deleting stay in a terminal.
- The owner's own pictures, video and sound are still pushed with `prod push`; only text goes through
  `files`. What another job made goes in with `use` (`[{"job": "cafe/gen", "file": "cup.png"}]`);
  it never replaces another file of that name: `as` gives it a new one. `prod rights` and the
  delivery note then name what that file was made with too (`~/.local/state/prod/used.jsonl`). A
  text file that is replaced is kept in `~/.local/state/prod/mcp-replaced/<project>/`.

### One page for posts, ads, sales and results (`prod studio`)

```bash
prod studio          # on the Mac: opens the page; Ctrl-C (or 2 hours unused) stops it
```

`wsl/prod-studio` serves a page (Thai) on WSL's 127.0.0.1:8768, reached through SSH at
`http://studio.localhost:8768` (its own name, so its cookie is not sent to other local servers).
The key in the opening link works once:

- **Overview**: 7, 30 or 90 days: sales, ad spend, sales per baht of ads, views and
  engagement, a chart, a table per channel, and the best posts.
- **Posts**: pick a job with files in a post's shape (`prod social` makes them), write the text, choose platforms and a time. It runs
  the same checks as `prod post`, shows the plan, and sends only after the confirm page.
  Everything goes through `prod-post.timer`, so closing the page never cuts an upload. A queued
  post fails instead of going out when another account was connected in the meantime.
  Below it: what is on each account, also posts made in the apps.
- **Ads**: every Meta campaign (Facebook + Instagram) with spend, views and clicks, a pause
  button, and a boost of a Page post (people in Thailand, chosen ages, for engagement).
  A boost is made **off**; a second page names the total before it starts. No boost may cost
  more than `PROD_ADS_MAX` baht (default 1000), only boosts made here can be started here, and
  one whose budget or ad sets were changed in Ads Manager is refused. TikTok, Google, LINE, Shopee and
  other ads are typed in or pasted as CSV (`date,platform,campaign,spend,impressions,clicks`).
- **Sales**: income from the CRM ledger; mark which channel a sale came from and whether an ad
  brought it. A new sale is written to the ledger, which stays the only record of money, after a
  confirm page that warns of the same amount on the same day.

Connecting ads: press the button on the Ads page. It uses the app in `meta.env`, which needs the
Marketing API product; its return address is `http://localhost:8768/callback/ads` (allowed by
itself while the app is in development mode). The sign-in lasts about 60 days. An app that uses
Facebook Login for Business takes `META_ADS_CONFIG_ID=<id>` in `meta.env`. When Meta says the
beneficiary or payer is missing (Thailand), put the verified identity's number under the Ads
page's advertiser settings.

Facebook lists posts made in the app only with the `pages_read_user_content` permission; without
it the page shows the ones sent by `prod post`. Numbers are read every 6 hours by
`prod-studio-sync.timer` (`systemctl --user enable --now prod-studio-sync.timer`, once) and by
the page's button, and kept in `~/.local/state/prod/studio.db`; TikTok gives its 100 newest
videos, the others 50. Tests: `python3 operations/production/wsl/prod_studio_test.py`.

### Posting from any Claude session (prod-mcp)

`wsl/prod-mcp` is an MCP server (stdio, standard library only) over `prod-post`,
so a Claude session can plan, send and follow posts without the command line.
Register it on the Mac once (it runs on WSL over SSH):

```bash
claude mcp add --scope user prod -- ssh -T -o BatchMode=yes wsl ~/.local/bin/prod-mcp
```

Tools: `prod_channels`, `prod_jobs` (social jobs and their files),
`prod_post_plan`, `prod_post_send`, `prod_post_list`, `prod_post_stats`,
`prod_post_cancel`. `prod_post_plan` runs `prod-post` without `--yes` and
sends nothing; with `now` or `at` and no problems it returns a `plan_id`.
`prod_post_send` takes only that id and sends exactly that plan, once, within
30 minutes (`~/.local/state/prod/mcp-plans/`, mode 600). Show the owner the
plan and send only after their yes. Connecting accounts stays in a terminal
(`prod post auth ...`): the server never sees keys or sign-ins.

### Checking files before posting (QC)

```bash
prod qc launch/social                 # the latest social job: every file, every platform it suits
prod qc talk1                         # the files pushed to ~/art/inbox/talk1
prod qc launch/social --to ig,tt      # by Instagram's and TikTok's rules only
prod qc launch/social --safe          # also ~/Production/qc/launch_social/<name>_safe.jpg
```

- Per file: container and codec (H.264/HEVC, 4:2:0), size in pixels, frame
  rate (Instagram and TikTok 23-60 fps), length (Instagram and TikTok 3 s or
  more; Reels 15 min, TikTok 10 min at most, most TikTok accounts 3 min; a
  9:16 YouTube video over 3 min is not a Short), file size (Reels 300 MB,
  TikTok 4 GB), sound (Instagram: AAC, 48 kHz at most), loudness (-14 LUFS is
  what the apps play at; warns below -16.5 or above -11.5), true peak above
  -1 dBTP, black at the start or end, the index at the start of the file
  (faststart), and that `<name>_9x16.mp4` really is 9:16. Pictures: JPEG, 8 MB
  and 4:5 to 1.91:1 for Instagram, 1080 on the short side.
- A social file is judged for the platforms `prod post` would send it to;
  other files by their shape. `FAIL` = the platform refuses it (or `prod
  post` cannot send it), `WARN` = it goes out but looks or sounds worse. The
  exit code is 1 when anything fails.
- `prod post` runs the same checks on the files it is about to send: a `FAIL`
  stops the post (listed under `not possible:`), warnings are shown under
  `checks` and the post can still go.
- `--safe` makes, for each tall file, three frames with the parts the apps
  cover darkened and edged in red (top 10 %, bottom 22 %, the button column on
  the right); look that no text or face sits there. The tool cannot read text
  in the picture itself.
- Results are kept in `~/.cache/prod/qc` by path, size and time, so `prod post`
  does not measure a file again; `--fresh` measures again. About 2 s for six
  short files (it decodes the whole file once for loudness and black).
- Fix quiet or loud sound with `prod ai loudness <project>` (push the file
  first), then `prod social` again.
- A file that still holds the GPS position of where it was made fails; one
  that names the device (make, model, serial number) warns. See "Location in
  files" below.

### Location in files

Phones and cameras write where a photo or video was made (GPS) and the device
(make, model, serial number) into the file, and ffmpeg copies the position into
every video made from it: a review link, a pulled file or a post would carry it.
`prod-run` therefore runs `prod-nometa` on each job's folder before it uploads
it, so nothing that leaves WSL holds it.

```bash
prod-nometa ~/art/renders/talk1/social/v002          # on WSL: clean a folder (or files)
prod-nometa --check ~/art/renders                    # only list files that still hold it
```

- Removed: every location tag (EXIF GPS, XMP, QuickTime GPSCoordinates,
  Location, ©xyz) and Make, Model, SerialNumber, LensSerialNumber, OwnerName.
  Kept: picture and sound (no re-encode), orientation, colour profile, dates.
  MKV and WebM are copied again by ffmpeg without metadata. `frames/` is
  skipped.
- The files pushed into `~/art/inbox` keep it (they stay on WSL).
- `prod share` cleans a job made before this and uploads it again before it
  makes the link. A job whose local copy was removed by `prod clean` is only
  in R2: `prod restore <job>`, then share it.

### Scoring the work (prod score)

Every job gets a score from 0 to 100 when it ends, before it lets go of the GPU,
so weak work shows before it reaches a client or a post. The score is in the
phone alert (`done: acme/poster (95s, 4 files) · คะแนน 74/100 (ใช้ได้)`), in the
job's `_score.txt` and `_score.json`, and in `~/art/scores/scores.jsonl`.
Everything runs offline on the GPU; nothing is paid.

```bash
prod score                       # the latest job (it is already scored: shows the result)
prod score acme/poster --fresh   # score again (after changing files, or new scoring)
prod score acme/poster --no-ai   # only what is measured, without the GPU
prod score report                # the last 7 days: per tool, weakest jobs, AI vs you
prod score rate acme/poster 4 --note 'สีดี แต่ตัวหนังสือเล็ก'   # your own 1-5
prod score rate acme/poster 2 --file poster_2.png              # one file
prod run job.sh name SCORE=0     # a job that is not scored
prod run job.sh name TEST=1      # a trial run: scored, but left out of the report
prod score test rigq walk-dog/rig/v001   # mark jobs or whole projects as trial runs (--undo)
```

Trial runs (a tool being built or checked) are left out of `prod score report`
and the Monday table, so the numbers are about real work: a job run with
`TEST=1`, a job, shot or project marked with `prod score test` (kept in
`~/art/scores/tests.txt`, so a job already cleaned up can be marked too), or a
folder outside `~/art/renders`. They are still scored, and the report says how
many it left out. A `TEST=1` job that was never scored (`SCORE=0`) and is then
cleaned up leaves nothing behind that says it was a trial: mark it with
`prod score test` if it was posted.

What each file is scored on (each part 0-5):

| Part | Pictures | Videos | Sound |
|---|---|---|---|
| เทคนิค (tech, x1) | sharpness, blown-out or crushed areas (not for designs from `layout`, `mockup`, `vector`, `lineart`, `print`, or a job run with `DESIGN=1` such as `prod social` of a designed graphic: a white card or black frame is meant), size | `prod qc` FAIL/WARN (not for `model3d` and `rig` previews: no sound or a short clip is fine there), frame sharpness | loudness against `LUFS` (default -14), peak, silence |
| ความสวย (quality, x2) | Qwen3-VL-2B: "a high-quality, professional-looking picture?" | the same on 3 frames | - |
| องค์ประกอบ (framing, x1) | "is the main subject clear and well framed?" | 3 frames | - |
| ตรงโจทย์ (brief, x2) | each piece of the prompt asked on its own (the subject counts twice), with SigLIP 2 | SigLIP 2 over the frames | CLAP (English prompts) |
| พูดตรงสคริปต์ (speech, x2) | - | `dub`, `talk`: Whisper vs the `.srt`/`.txt` | `tts`: Whisper vs the script |

A cartoon clip of `prod ai stickman` is scored on other things: a general model likes pictures that look like
photos, and gave flat cartoon clips 0-2 of 5 for beauty, liked or not (`wsl/prod_cartoon_score.py`).

| Part of a cartoon clip | What it is |
|---|---|
| เทคนิค (tech, x1) | as for every video |
| มองออกว่าดูอะไร (clear, x2) | one picture of every shot: is the main subject clear and well framed? The weak shots are named |
| แสงแยกของออก (light, x1) | how far the light parts are from the dark ones, without the rows of the captions. A dark scene is fine when something in it is light |
| ซับอ่านง่าย (text, x1) | letters a second, size, and whether the apps' own buttons lie over the captions |
| ภาพตรงบท (seen, x2) | `SEEN=1` of this very story: passed 5; something missing: under 1.5, so the clip stays under 70; never looked at: no part, and the clip stays under 75 (not ready to post) |

Only the finished clip counts for `stickman` and `photostory`: music, effects, voices, sheets and masters are parts
of it (`left_out` in `_score.json`). Without a full clip the draft (`_animatic.mp4`) is scored; a job with neither has no score. It cannot say whether a story is good or a
drawing beautiful: look yourself, and give your own marks with `prod score rate`. Cartoon scores from before
2027-01-02 are not comparable; `prod score <job>` makes the new one.

- Check images are not scored as the work: masks, before | after, proofs,
  contact sheets, the multicam timeline and the rig's `_bones.jpg`.
- A file's score is the weighted mean x 20, but no higher than its weakest
  part allows (40 + 20 x that part): a sharp, pretty picture of the wrong thing
  is not "very good". The job's score is the mean of its files. 85+ ดีมาก,
  70+ ใช้ได้, 50+ ควรแก้, below 50 ไม่ผ่าน.
- The model's answers are read as how sure it is (log-odds), not a number it
  writes: small models write the same 5/5 for everything. Measured on our
  renders and on blurred, over-compressed, noisy and badly cropped copies of
  them: the copies come out clearly lower.
- `brief` comes from the prompt the tool wrote down (`gen.txt`, `video.txt`,
  `sketch.txt`, `compose.txt`, `sfx.txt`; the English the model got), else the
  job's `PROMPT`. A Thai-only prompt is checked by SigLIP 2 alone (it reads
  Thai); CLAP reads English only. Jobs without a prompt (upscale, rmbg, a
  render) have no `brief`.
- Files are the job's own: not `_*`, `frames/`, or check files (`_mask`,
  `_check`, `_compare`, `_proof`, `_safe`, `grade.jpg`); a `.wav` and its
  `.mp3` count once; at most 24 pictures, 6 videos and 8 sounds (spread over
  the list). `.glb`, `.svg`, `.pdf` are not scored.
- About 2-5 s a picture, 15-30 s a video (Whisper adds about a tenth of the
  speech's length). By hand, `prod score` waits up to 10 minutes for a job on
  the GPU, then measures without the AI. A cloud job (`GPU=0`) is scored with the
  AI only when the GPU is free. A measured-only result reads `คะแนนเทคนิค`: it
  says nothing about the look or the words, so it is left out of the alert and
  the weekly mean, and the report lists the job until `prod score <job>` runs.
- `prod score rate` keeps your own 1-5 (1 = 0, 3 = 50, 5 = 100) in
  `ratings.jsonl`; `prod score report` shows how far the AI is from you and the
  jobs where you differ by 25 or more. That is how the thresholds in
  `prod_score.py` get tuned: rate a few jobs a week.
- Every Monday at 08:30 the week's numbers go to the phone in one table with
  every other kind of work (code, leads): the ai-stack timer
  `ai-stack-work-score` reads `prod score report --json` (media jobs and the
  week's posts). `prod score report --notify` still sends this report alone.
- When nothing went out through `prod post` for 7 days or more (or ever), the
  report says how long, and names up to 3 jobs no post has used yet that
  `prod post` can send as they are (`name_9x16.mp4`, `name_4x5.jpg` ... on
  WSL: prod social and autoedit jobs): AI score 75 or more, files made in the
  last 30 days, the best version of each shot, test runs left out. A post
  cancelled or failed everywhere does not count as used. Each comes with its
  `prod post <project/shot/vNNN> --caption ...` (a plan only until `--yes`; the plan says when `--file` or `--to` is needed). The same data
  is `posting` in `prod score report --json` (null while posting is regular).
  A machine set up before 2026-12-11 still has the old separate send: stop it
  once with `systemctl --user disable --now prod-score.timer && rm
  ~/.config/systemd/user/prod-score.{service,timer}`.

#### How the posts did (prod score posts)

The score above says whether the work looks right; `prod score posts` says
how people took it (`prod_post_score.py`, reading the post files only):

```
prod score posts             # posts of the last 30 days, best first
prod score posts --days 90
```

- Each published part (one platform) is read at the same age: the stats check
  nearest 2 days after it went out (between 36 and 72 hours), skipping checks
  without views or reach. `prod-post-stats.timer` (`prod-post --stats-tick`)
  reads the numbers of posts from the last 4 days every 6 hours for this, so
  nothing needs to be run by hand; it asks the platforms without holding up
  posts that are due.
- It is compared with the median of your earlier posts on the same platform
  (up to the last 20, at the same age): views (reach where there are no views),
  weight 0.6, and likes + comments + shares + saves per view, weight 0.4. Each
  is 0-5 on a log scale: a quarter of usual 0, usual 2.5, four times usual 5.
  A part is 0-100 (50 = your usual; 65+ ดีกว่าปกติ, under 35 ต่ำกว่าปกติ); a post
  is the mean of its parts. When the usual is 0 (no likes yet on that
  platform), any likes count as the most. A platform needs 3 earlier posts before anything
  is compared; until then only the counts are shown.
- The job's own `prod score` (with the AI) is shown beside it. With 8 or more
  posts that have both (one per post, not per platform), the report says how far the AI score and the audience
  go the same way (rank correlation, 1 = same order, 0 = unrelated): the check
  that the AI's idea of good is what people watch.

### Views and likes

`prod post stats` reads the numbers of every post published in the last 30
days (`--days N`, or one post by its id) from each platform's API and prints
them per post and in total:

```
1208190012ab  2026-12-08 19:00  launch/social/v002
    instagram views 1,010 (+10)  reach 810 (+10)  likes 60 (+10)  comments 14 ...
    youtube   views 5,010 (+10)  likes 90  comments 12
```

- What each platform gives: Instagram views, reach, likes, comments, shares,
  saves; Facebook video views, likes, comments (photo: reactions, comments,
  shares); YouTube views, likes, comments; TikTok views, likes, comments,
  shares.
- Each check is kept in the post's file (the last 60), and `(+n)` is the
  change since the check before. `prod-post-stats.timer` also reads the
  posts of the last 4 days every 6 hours, quietly, for `prod score posts`. When
  a platform request fails, each post it did not read is asked again alone, so
  one deleted post does not hide the others.
- Permissions: Instagram views and reach need `instagram_manage_insights`,
  Facebook video views `read_insights`, TikTok `video.list`. An account
  connected before these were asked for gets a note saying which; run
  `prod post auth meta` or `prod post auth tiktok` again. Without
  `instagram_manage_insights`, Instagram still shows likes and comments.
- A TikTok "only me" post has no public video id, so it has no numbers; a
  video deleted in the app shows as not found.

## Sharing a job for review

`prod share 2026-12-07/poster-v2 72 --compare 2026-12-07/poster-v1` builds one
HTML page with the job's images and videos, a before/after slider (images) or
side-by-side players (videos) against the older job, and a download link per
file. The page goes to `<job>/_review.html` in R2 and the command prints a
presigned link to it, copied to the Mac clipboard. Send that link to the client;
it needs no account.

- Every link in the page expires together: default 72 h, at most 168 h (R2's
  7-day limit). After that the page and files stop loading. Run `prod share`
  again for a fresh link.
- The link gives read access to the files on the page only, to anyone who has
  it. Nobody can list or change anything else in the bucket. A link cannot be
  revoked early, short of rotating the `wsl-art-renders-rw` token, so share
  only what the client may keep.
- `frames/` is counted on the page, not linked (send frames separately).
- The files hold no GPS position or device (see "Location in files"); a job
  made before that is cleaned and uploaded again first.

### Comments on the review page

The page ends with a comment form: a name, the file it is about (or the whole
job) and the text. A comment button under each image or video picks that file;
for a video it also takes the moment the video is paused at, shown as `@ 0:12`
and clickable to jump there. The comments made so far are listed above the
form, also for a new share of the same job.

- No server: the page holds presigned PUT links for `<job>/_comments/001.json`
  ... `060.json` (60 comments per job). Each link is signed with
  `Content-Length: 4096` and `If-None-Match: *`, so it only creates its file,
  never overwrites one, and takes nothing but a 4 KB padded JSON body (about
  1,000 Thai characters). The page is on the same R2 host as the links, so no
  CORS rule is needed. Presigned GET links read the comments back.
- Anyone with the link can comment until it expires. The page shows comment
  text only as text, and `prod-comments` removes control characters before it
  prints or sends anything.
- `prod-comments.timer` (every 5 min) checks shares that have not expired, or
  expired less than a day ago (`~/.local/state/prod/shares.tsv`), and sends each
  new comment to the phone (`💬 <job> [file @ 0:12]: name: text`). Seen comments
  are in `~/.local/state/prod/comments-seen`.
- `prod comments [job]` prints them on the Mac (default: the latest share) and
  saves `_comments.txt` into the job folder, so `prod pull` brings it along.
  `prod comments --list` lists shares with their expiry and comment count.
- To answer, comment on the same page (it shows your name), or send a new
  version and share it with `--compare prev`.

### Approve or request changes

Above the comment form the reviewer picks **Comment**, **Approve** or
**Request changes**. Approve needs a name (the text is optional); Request
changes needs the text, and like a comment it can point at a file and a moment
in a video. A bar under the page title shows the job's status: waiting for
approval, approved (green) or changes requested (amber), with who and when.

- A decision is a comment with `"kind": "approve"` or `"changes"`, in the same
  write-once slots, so it cannot be changed or deleted afterwards. The latest
  decision is the status: someone can approve after asking for changes, or the
  other way round. Each version is its own job, so `prod share acme/poster`
  of v004 starts as waiting even if v003 was approved.
- The phone gets `✅ <job> approved by <name>: <text>` or `✏️ <job>: <name>
  asks for changes [file @ 0:12]: <text>` within 5 min.
- `prod comments [job]` prints `status: ✅ APPROVED by <name> <time> (#002)`
  (or `CHANGES REQUESTED`, or `waiting for approval`) above the comments and
  marks each decision; `prod comments --list` adds the status per share.
- Anyone with the link can approve, so the status is a record of what the
  reviewer said, not a proof of who they are. Send the link only to the people
  who decide.

## Gallery page

`prod gallery` builds a private page with every job and version, on WSL or only
in R2, and opens it in Chrome on the Mac. Run it again to bring the page up to
date; it takes a few seconds once the previews exist.

- Each job is a card: date, size, where its files are (WSL, R2, Mac when
  pulled), the script and settings it ran with (`_job.env`), up to 8 previews
  and the other files by name. A project's versions sit together; plain-named
  jobs are grouped by day, newest first.
- Search matches job names, file names, settings and tools (`smooth`,
  `HUE=120`, `.wav`; several words must all match; `/` jumps to the box).
  Images, Video and Audio show only jobs with that kind of file. The search
  stays in the page address, so a bookmark keeps it.
- Clicking a preview opens the file full size: images, video and sound play in
  the page; arrow keys step through the job's files, Esc closes. Buttons copy
  `prod pull`, `prod share` and `prod versions` commands for the job.
- Files already pulled to `~/Production` play from the Mac; the rest load from
  R2 through presigned links valid for 72 h (`prod gallery 168` for the
  7-day maximum). After that the page says so and previews still show; run
  `prod gallery` again for fresh links.
- The page stays private: it is built on WSL (`prod-gallery`, into
  `~/.cache/prod/gallery`) and copied to `~/Production/.gallery/` on the Mac.
  Nothing is uploaded. Anyone who gets a copy of the page can open the files
  until the links expire, so do not send the page itself; use `prod share`.
- Previews are 480 px JPEGs made once per image and video (up to 12 per job),
  from the WSL copy, or read from R2 when the job is only there. Previews of
  jobs gone from both places are removed at the next build.

## Storage and cleanup

`prod storage` shows the WSL disk, renders per project or date (on WSL, how
much of that is `frames/`, and in R2), the inbox, the AI model cache, the R2
total, `~/Production` on the Mac, and what `prod clean` would free.

`prod clean` only lists what it would delete and how much that frees; the same
command with `--yes` deletes it. Rules (default: `frames local inbox`):

| Rule | Deletes | Default age |
|---|---|---|
| `frames` | `frames/` of a job on WSL; the video and the frames stay in R2 | 14 days |
| `local` | a whole job folder on WSL; it stays in R2 | 30 days |
| `inbox` | `~/art/inbox/<project>` folders not changed since | 30 days |
| `versions` | every version of a shot but the newest `--keep` (3), on WSL **and in R2**; only when named | any age |
| `mac` | pulled copies in `~/Production` on the Mac; only when named | 30 days |

- `--days N` overrides the age for the rules given (`0`: any age). Age is the
  newest change in the folder, file ctime included, because `rsync -a` keeps
  old modification times on files pushed today.
- `frames` and `local` delete from WSL only when every file (except `_job.log`
  and `_comments.txt`, which can change after the upload) is in R2 with the same
  size, checked against one listing of the bucket. `mac` deletes only jobs in R2.
- Jobs that are waiting, running or uploading are skipped, and `versions` skips
  versions behind a review link that has not expired. A version that was never
  uploaded is marked "the only copy" in the list.
- `versions` is the only rule that deletes from R2. The beelink mirror
  (`r2-buckets-mirror`) is copy-only, so it keeps a copy of what R2 deletes.
- `prod restore <job>` copies a job back from R2 (for example the frames, to
  edit or resume), and `prod pull <job>` does it by itself when the job is no
  longer on WSL (name the version: `prod pull acme/anim/v002`).
- `prod-storage.timer` (daily 09:00) sends a phone alert when WSL has less than
  100 GB free, R2 holds more than 8 GB, or `prod clean` could free more than
  20 GB. It never deletes. Limits and default ages can be changed in
  `~/.config/prod/storage.env` (`MIN_FREE_GB`, `R2_WARN_GB`, `RECLAIM_WARN_GB`,
  `FRAMES_DAYS`, `LOCAL_DAYS`, `INBOX_DAYS`, `KEEP_VERSIONS`).

## Examples

- [`examples/dusk_sculpture.py`](examples/dusk_sculpture.py): a full Blender
  scene from code; add `preview` after the output folder for a small fast render.
  1920x1080 at 384 samples: about 25 s.
- [`examples/video_social.sh`](examples/video_social.sh): images in the inbox
  → 1080x1920 30 fps video with a slow zoom per image, fades, a title, the first
  audio file in the inbox (or a generated pad), loudness -14 LUFS, NVENC encode,
  poster frame. Two images: about 3 s.
- [`examples/photo_batch.sh`](examples/photo_batch.sh): RAW develop
  (darktable-cli) → auto level, contrast, sharpening, 2048 px long edge,
  watermark → JPEG (metadata stripped) + WebP + contact sheet.

## Install

Apt packages (the owner runs this; it needs the sudo password):

```bash
sudo apt-get install -y ffmpeg melt imagemagick libvips-tools darktable inkscape sox libimage-exiftool-perl mediainfo webp optipng pngquant jpegoptim fonts-noto-core fonts-noto-cjk fonts-thai-tlwg
```

Blender and rclone are official builds in the home directory (checksums
verified against the vendor's published SHA-256 lists), not apt packages.

After a merge, `prod update` on the Mac installs what changed on WSL and the
Mac from main (`prod check` first to see it); then `ai-setup` on WSL if it
says so. `prod selftest` then runs 16 quick tools (loudness, stable, grade,
reframe, blur, thumb, screen, assemble, captions with a pushed `.srt`,
beatcut, vector, lineart, print, layout, mockup, animate) on small made-up
files in a temporary folder, checks the levelled videos with qc, and asks
torch, Whisper (ctranslate2) and onnxruntime whether they see the GPU with
the CUDA libraries `prod-ai` sets. Each check prints ok or FAIL with its
time; a failure keeps the folder with a `<name>.log` per tool. The tools
that load big models are left out (minutes each). `ONLY=grade,qc` runs some
checks, `KEEP=1` keeps the folder. The first time, or by hand, from this folder:

### Your own recipes

A factory of your own needs no code: write it as a recipe file and add it from
the Mac with `prod recipe add shop-square.yaml`. It is checked on WSL (every
tool must be a prod ai tool, a main step must say what it makes, a side step
what it keeps), kept in `~/art/recipes/`, listed by `prod factory list` as
"your recipe", and run like the built-in ones: `prod factory shop-square shop
TITLE='..'`. The keys are those of the built-in factories in `prod_factory.py`:

```yaml
media: image                     # video, audio, image (or two, comma-separated)
does: square shop pictures with the headline
takes: product photos; TITLE (and PRICE, CTA)
requires:
  layout.TITLE: TITLE='the headline'   # stop before any work without it
steps:
  - tool: grade                  # any prod ai tool
    makes: "{s}_graded.*"        # what it makes for the file {s}
    optional: true               # makes nothing: the file goes on as it was
    least: 2                     # left out with fewer files
    env: {MATCH: first}          # its defaults; KEY=.. and GRADE_KEY=.. win
  - tool: layout
    makes: "{s}_*.*"
    env: {SIZE: "square,story", ACCENT: first}
  - tool: posttext
    side: true                   # runs, keeps its results, sends nothing on
    keep: ["{s}_instagram.txt", "{s}_tiktok.txt"]
    once: layout                 # once per picture layout made several of
    env: {BRIEF: "{TITLE}. {PRICE}"}
```

Other keys: `refuse:` (a file or setting the recipe does not take, with why),
`most:` (`{tool: product, key: COUNT, default: 2, limits: {motion: 20}}`),
`print: true` (its PNG files are for a print shop), and per step `on: input`,
`needs: [_ui.txt, ui.txt]`, `follows`, `carry`, `gather: true`, `share: false`.
A recipe cannot take a built-in factory's name. `prod recipe rm <name>` takes
it out.

### What a job used that is not yours

`prod rights shop/videoad` (a job, a shot's newest version, or a whole project)
lists, for each job:

- made with: the models its tools ran (a factory's steps too) and their licence,
  as each tool's docs give it. A licence that may not allow commercial use is
  marked `!`: today the Thai voice of `ENGINE=f5` (the F5-TTS-THAI model card says CC-BY-4.0,
  but it may be trained on from the F5-TTS weights, which are CC-BY-NC-4.0; its
  maker has not said) and `prod model3d ENGINE=hunyuan` (not for use in the EU,
  the UK or South Korea).
  A file that `prod_run` took from another job (`use`) brings that job's models
  along, noted when it was taken, so they stay after `prod clean`. A job does not
  record which project files it read: the line names the file, and counts only
  if the job used it.
- music: the track and its source from the job's credits file.
- confirm before it goes out: the pushed files (yours or the client's, with their
  OK in writing), a copied voice (the speaker's consent), a `!` licence, a paid
  cloud model's terms, a music track with no credits.

It reads the job's settings and `factory.txt`; it is not legal advice. Keep its
output with the client's job when the work is delivered.

### A report for the client

`prod report cafe` writes a report of the project `cafe` for the last 30 days
(`--days 90`): one HTML page in Thai with its pictures inside, copied to
`~/Production/reports/cafe/report-<date>.html`. Send it as it is, or open it in a
browser and print it to PDF.

- **The tiles:** jobs made, videos, pictures, the average quality score, posts published and the views about 48 hours after posting.
- **The work made:** each job's newest version (the one delivered, with how many rounds it took), the kind of work in Thai, the date, how many videos, pictures and files, up to four pictures (a video's frame at 1 s), and its prod score. Check sheets, proofs and other helpers are left out.
- **How the posts did:** every post of the project's jobs that `prod post` published, per platform, with the views and interactions at about 48 hours and the score against the account's usual posts (`prod post stats`).
- **`--cost`** adds the internal cost (`prod cost`): power and paid cloud tools. Leave it out of a report for the client.
- **Nothing is guessed.** A part with no data says so.

### What the work costs

`prod cost` adds up, per project (a client), what the jobs of the last 30 days
cost (`--days 90`, a project name for one, `--json` for a sheet):

```
project                      jobs   hours    power         cloud    total
shop                           12     3.1     3.5฿  $ 0.70    25฿    28.7฿
cafe                            4     0.6~    0.3฿  $ 0.00     0฿     0.3฿
```

- time: `prod-run` writes a line to `~/.local/state/prod/runs.tsv` when a run
  ends, done, failed or cancelled (a resumed job adds a line per run). A job
  from before that, that started, has its time from its files and is marked `~`.
- power: the hours times the whole machine's draw, 250 W on the GPU queue and
  120 W for a job that skips it (`GPU=0`), at 4.5 baht a kWh.
- cloud: `prod_cloud`'s `~/.local/state/prod/cloud.tsv`, a line per paid request
  as it is sent (a cancelled job's too), at 36 baht a dollar.

Both ledgers stay when a job's folder is cleaned away. A job counts for the
project it was run for (`prod ai i2v shop preview` is shop's). These are
estimates: idle power, the owner's time and the internet are not in them. Set
your rates in `~/.config/prod/cost.json` on WSL, e.g. `{"kwh_thb": 4.2,
"gpu_w": 280}` (keys `kwh_thb`, `gpu_w`, `cpu_w`, `usd_thb`), to match the bill.
Put the cost of a job next to its price when quoting.

### Projects, the audit log and the models

`prod project` keeps each client job's record on WSL (`~/.local/state/prod/projects.json`):

```
prod project add acme --client "ร้าน ACME" --due 2027-01-31 --price 15000
prod project set acme status=review          # brief, production, review, delivered, paid, cancelled
prod project list                            # open ones, the nearest due first (LATE when past)
prod project show acme                       # jobs, machine cost, price left over, shares, approvals, posts
```

Use the project's name as its jobs' first part (`prod run acme/poster ...`, `prod ai ... acme`), so
`show` finds them and `prod cost` counts them.

`prod audit [--days 30] [--kind K]` lists what was done that matters later, from
`~/.local/state/prod/audit.jsonl`: `share` (a review link made), `approve` and `changes` (a
reviewer's decision, seen by prod-comments), `post` and `unpost` (a part published or a
scheduled one cancelled), `clean` (files deleted with `--yes`, how many and how much) and
`project` (a project added or changed).

`prod qa <job|project>` is the check before delivery, in three kinds, and one verdict (READY, NEEDS A
LOOK, BLOCKED; exit 1 when blocked):

- automated: every file against the platforms' rules (as `prod qc`; a print file and the picture it was
  made from are not held to them, and another picture a platform would refuse is a WARN unless its
  name says it is a post), the measured parts of its
  `prod score` (sharpness, sound, format), the models whose licence needs checking (`prod rights`)
- AI-assisted: the AI parts of its score (how it looks, framing, whether it follows the brief or
  script) and their notes; "not scored yet" when `prod score` has not run
- human: the client's decision on the review link (`prod share`, `prod comments`): approved,
  changes asked, or waiting

and it lists what to confirm before delivery (the files and voices are yours to use, the music).

It also names the quality level the job can show, from the taste standard (knowledge store,
`knowledge/taste/levels.yaml`): L1 the files work, L2 may go to a client (score 60 or more with the AI look,
no part under 2.5/5). A job score never proves L3 (sell on its own, portfolio): that needs a judge who did not
make it and a blind comparison with two named competitors (skill `taste-and-judgment`). This part is for us and
is left out of the client's `QA.txt`.

`prod deliver <job|project> [--client 'name']` makes the hand-over package and copies its zip to
`~/Production/deliveries/` on the Mac:

- `final/` holds what the client posts, prints or shows.
- `source/` holds what they can edit: SVG, PPTX, DOCX, SRT/VTT, LUT, GLB/FBX/USDZ, Lottie and token JSON, Twine.
- `LICENCES.txt` lists the models, fonts and music credits and what the client confirms.
- `QA.txt` holds the `prod qa` result.
- `README.txt` (Thai and English) says what each file is for.

It stops when `prod qa` says BLOCKED (`--force` hands it over anyway, written in the audit log).

`prod jobstats [--days 90]` gives machine minutes (median and slowest) and baht per run for each tool and
factory. After a job, `prod project set <name> status=paid hours=3.5 kind=shortclips` records your own
hours and the type of work, and `prod project stats` gives the median price, your hours, the machine
cost and **baht per hour of your time** per type of work. Set your prices from that.

`prod insights [--days 90]` groups the published posts' scores (`prod post`'s, 50 = your usual)
by platform, day of the week, time of day and the tool that made them, and names the groups that
did best and worst when each has 3 posts or more and they are 10 points apart.

`prod models [--unused DAYS]` lists the models the tools use with their licences (! = check
before paid work) and the space each model folder takes on WSL with when it was last used;
`--unused 60` names the ones not used for 60 days (a tool downloads its model again when it
needs it; nothing is deleted).

### Every profile: what it has, what is missing, where to get it (`prod presence`)

`prod presence` lists your profiles and pages (freelance sites, LinkedIn, GitHub, websites, SaaS pages,
social accounts) with a score and what is missing. An item nobody has looked at is "not checked", never
"missing"; the score counts only what was looked at, and results older than 90 days are pointed out.

```bash
prod presence brand acme title='Acme' kit=acme repos=acme/public/site   # who owns it, where its files are
prod presence add acme-web platform=website brand=acme url=https://acme.example
prod presence check                      # reads the websites and GitHub profiles by itself
prod presence mark acme-in banner=missing bio=have note='seen 25 Dec'   # pages that need a sign-in or a look
prod presence find acme-in               # where each missing item can come from
prod presence asset add <file on WSL|https link|drive:ID> type=banner brand=acme
prod presence asset approve <id> visibility=public rights='own work'
prod presence platforms                  # the items each platform is checked for
```

`find` looks in this order and never in another brand's files: approved assets, assets waiting for
approval, the brand kit, finished jobs of a project named like the brand, the brand's repositories, then
the `prod` command that makes it. A portrait and a resume are never made: they come from the owner.
Google Drive is not read from WSL; an agent with the Drive connector adds what it finds as `drive:<id>`.
Only an approved asset marked `public` counts as ready, and `private` or `restricted` ones are never
offered. Nothing here changes a profile or posts anything.

The whole picture is one step further: every brand and product, whose each account is, what links to
what, places not used yet, and which task closes each gap.

```bash
prod presence import first.json          # {"root": "example.com", "owner": "ann", "brands": .., "profiles": .., "opportunities": ..}
prod presence sync [--dry-run]           # adds what the hub registry lists: live sites, systems said to be products
                                         # (a live site only its coverage registry has: a gap, until you say what it is)
prod presence system <id> product=acme   # or internal: what a service in the registry is
prod presence own acme-x status=verified evidence='signed in with prod post' connection=connected
prod presence purpose acme-x,acme-in professional   # or personal, artistic, academic, commercial; none takes it off
prod presence disciplines                # each field: the places for it, whether they are used, the works in it
prod presence discipline acme-x photography,film   # what an account shows; none takes it off
prod presence works collection=night-market        # also discipline=, made=human: credit, set, where each is shown
prod presence connect acme crm=missing revenue=have note='Stripe link'
prod presence links                      # opens every link our pages show and names the dead ones
prod presence graph acme                 # what should link to what, and whether it does
prod presence map acme                   # all of one brand
prod presence opps                       # places not used yet, best first; opp <id> state=approval|planned|using|later|rejected
prod presence gaps                       # work to do in groups; task <group> <number> ties a group to its task
prod presence metrics                    # completeness, connectivity, ownership, opportunities, tasks
prod presence updates                    # what the platforms announce; run [--dry-run] reads what is due, matrix is a table
prod presence watch                      # what prod-presence.timer runs every morning
```

- An account is never called ours because its name matches. `verified`: signed in, or on our own domain;
  `claimed`: only our side says so; `unverified`: nothing shown yet. Each needs its evidence.
- What an account is for decides what may be missing on it. `personal`: left alone, its page is not read and
  nothing on it is judged; it counts only in how many accounts there are of each kind. `artistic`, `academic`: only whose it is and dead links; no score, no posts, no links asked for.
  `professional`: a full profile, but not a post every month. `commercial`: everything. Without a purpose an
  account is judged as `commercial`. Our own sites are always judged as sites.
- The fields, the sets and the works are read from `data/ip-register.json` of the private business catalog
  (`SOLO_BUSINESS_CATALOG_ROOT`, else its clone); a new field is a row there, no code. A credit always says how
  the work was made. A place not used is `unassessed`, `known`, `planned` or `not-used`, and never a gap.
- `import` and `sync` only add. A value somebody set stays, and what a person looked at is not undone by
  a program that did not find the words for it.
- A link is dead only when the answer is 404 or 410, or the name does not exist. A site that refuses
  programs (403, 429, 999) is "unknown".
- A brand with `status=planned`, `paused` or `retired` has no gaps: what is not open cannot lack a page.
- Gaps on our own pages can be closed with a pull request. Those on an outside account wait for the
  owner, because they change what the public sees.
- An opportunity has six scores of 1 to 5 where 5 is always the good end (cheap, easy and safe score high).
- `prod-presence.timer` reads everything again each morning, keeps one line of numbers a day in
  `presence-history.jsonl`, and tells the phone only about gaps that were not there the day before.
  Changes are in `prod audit --kind presence`.

- `updates` reads the official status, changelog, terms, fees, end-of-service and eligibility pages of every
  platform in the account registry, each at its own interval (at most 90 pages a day, 3 of one host, 5 seconds
  apart). A page whose terms or `robots.txt` refuse a program is "by hand" and never opened; a platform counts as
  working only after a page of it was read. The first look is the starting point; later only a new sentence about
  an end, a price or new terms goes to the phone, once, by the same `prod-notify`. A page that fails waits longer
  each time. The registry and the list of pages are private documents, read from the copy of the knowledge store
  (`SOLO_KNOWLEDGE_ROOT`); the state is `platform-updates.json`. Off: `PROD_UPDATES=off`.
- In `updates matrix` a profile belongs to one row of the registry: a site by its address, an account by its
  title, then by its platform. So give a shop (`platform=shop`) the title the registry has for it.

Points H2 to H6 of the monitor's report (task #938; the platforms are named in the private report
`work/results/t1152.md`, section 5), as of 2 January 2027:

| Point | State | What was done, or why not |
|---|---|---|
| H2: nine platforms shown without a profile we have | Fixed | The matrix compared only the platform's name, and a shop has its name in its title. All nine now find their profile, and a LINE OA no longer counts as the personal LINE |
| H3: one platform without its links | Fixed | A row that says "see section 4" now takes the links of that section. One feed is read from the next run on. The site's terms restrict programs, so four pages are by hand; the status feed wants a contact address, which the owner has not chosen |
| H4: three platforms never searched | Not done | It needs a web search and a reading of each site's terms, and the job that did this task had no web access. The links belong in the private source list (`work/results/t1150.md`, section 3), one row for each type; the monitor then reads them without a change here. Until then they stay "not searched" |
| H5: pages that were waiting or failed | Fixed in code, one site still to answer | One terms page was read on 29 December. The other site answered 429 for its prices and its terms; they are asked again from 4 and 5 January. A page that answers 429 three times in a row is now "by hand"; it is still asked, at most 30 days apart, and counts again when it answers |
| H6: old lines in the account registry | Not done | The registry is a private document of the knowledge store, not a file of this repository. Its next version needs the three platforms and the monitoring text named in section 3 of the report. Nothing in the code waits for it |

The records are in `~/.local/state/prod/presence.json` on WSL, not in this public repository.
`prod studio` shows them on its page "โปรไฟล์" (read only): the numbers, each brand's map, the accounts by
purpose and field, the fields, the works, the work to do and the places not used yet.

### Benchmark: is the work still as good and as fast?

`prod bench` runs the same made-up work every time (selftest's videos, logo,
photo and click track, and two pictures for a series) through `layout`,
`grade`, `screen`, `captions`, `beatcut`, `uipop`, `mockup` and the `graphic`
and `demo` factories, scores each result with `prod score` (measured only; `AI=1`
adds the AI parts on the GPU) and compares it with the last run of that case:

```
case                    time   (last)  score (last)  note
layout             ok     3.1s    (3s)     74   (74)  2 file(s)
factory-demo       ok    21.4s   (14s)     70   (71)  slower
```

`worse` means a score 5 or more below the last run, `slower` over 1.5 times as
long (and 5 s more), `FAIL` an error or no file; it ends with exit 1 when a case
failed or got worse. Run it after `prod update` or a change to a tool. The runs
are kept in `~/art/scores/bench.jsonl` with a fingerprint of the installed tools
(`prod bench history [CASE]` lists them), and `prod score report` leaves them
out. `ONLY=layout,factory-demo` runs some cases; `KEEP=1` keeps the results.

```bash
install -m 755 wsl/prod-install wsl/prod-run wsl/prod-status wsl/prod-notify wsl/prod-share wsl/prod-ai wsl/ai-setup wsl/prod-brand wsl/prod-music wsl/prod-footage wsl/prod-series wsl/prod-versions wsl/prod-comments wsl/prod-storage wsl/prod-post wsl/prod-gallery wsl/art-upload wsl/optix-setup ~/.local/bin/ && ln -sfn prod-run ~/.local/bin/art-render   # on WSL
install -D -m 644 wsl/blend_render.py ~/.local/share/prod/blend_render.py                                         # on WSL
install -D -m 644 wsl/gallery.html -t ~/.local/share/prod/                                                    # on WSL
install -D -m 644 wsl/prod_*.py wsl/prod_*.json -t ~/.local/share/prod/ && install -D -m 644 wsl/mockups/* -t ~/.local/share/prod/mockups/ && install -D -m 644 wsl/webkit/* -t ~/.local/share/prod/webkit/ && install -D -m 755 wsl/jobs/ai.sh wsl/jobs/social.sh wsl/jobs/footage.sh -t ~/.local/share/prod/jobs/ && ai-setup   # on WSL
install -m 644 wsl/systemd/*.service wsl/systemd/*.timer -t ~/.config/systemd/user/ && systemctl --user daemon-reload && systemctl --user enable --now prod-comments.timer prod-storage.timer prod-post.timer prod-post-stats.timer prod-presence.timer   # on WSL
install -m 755 mac/prod ~/.local/bin/prod                                                             # on the Mac
```

### OptiX in WSL

The Windows driver gives WSL only a stub `libnvoptix.so.1`, so OptiX fails
(error 7804, then 7805). The OptiX libraries come from NVIDIA's Linux driver
package of the nearest version, unpacked, not installed (no root):

```bash
cd ~/.cache && curl -fLO https://download.nvidia.com/XFree86/Linux-x86_64/<ver>/NVIDIA-Linux-x86_64-<ver>.run
sha256sum NVIDIA-Linux-x86_64-<ver>.run      # compare with <same URL>.sha256sum
sh NVIDIA-Linux-x86_64-<ver>.run --extract-only --target nvidia-<ver>
optix-setup ~/.cache/nvidia-<ver>             # -> ~/.local/lib/nvoptix
```

`prod-run` adds `~/.local/lib/nvoptix` to `LD_LIBRARY_PATH` for Blender only,
and only while the WSL driver version matches the one `optix-setup` recorded.
After a Windows driver update it warns and Blender uses CUDA until
`optix-setup` runs again with a matching package. Scripts pick OptiX when
Blender lists an OptiX device (see `examples/dusk_sculpture.py`).

Set up 2026-12-07 with package 610.57.04 for WSL driver 610.57.01:
`dusk_sculpture` at 1920x1080, 384 samples, 21 s on OptiX against 26 s on
CUDA, with the same image.

## Storage and backup

1. WSL `~/art/` is in the nightly WSL restic backup to beelink.
2. R2 `art-renders`, uploaded after every job.
3. beelink `r2-buckets-mirror` (04:30) and the encrypted Google Drive copy (06:00).

Company (nexatech) material never goes into this pipeline.
