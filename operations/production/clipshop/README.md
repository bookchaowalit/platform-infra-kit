# clipshop: sales clips for an online shop

`clipshop` runs on the Mac and drives the `prod` pipeline on WSL to turn what a shop
already has into short 9:16 sales clips in Thai, ready to post on TikTok Shop, Shopee,
Reels and Shorts. Everything runs on our own GPU queue; nothing is posted or sent.
The shop reviews the clips on a `prod share` page and posts them itself.

| Command | Takes | Gives (in `~/art/clipshop/<shop>/ready/` on WSL) |
|---|---|---|
| `clipshop photos <shop> <product-folder>...` | a folder per product: 1-6 pictures and `script.txt` (the voice-over, Thai, spoken style; a line per picture, spaces where a caption may break), optional `hook.txt` and `cta.txt` | `<product>.mp4`: a fast edit (`photoedit.py`: a cut about every 1.2 s, close-ups that punch in, the hook on top, a caption per phrase, the order line, music ducked under the voice), the best of several Thai voice-over takes (`prod tts`, picked by `voicepick.py`, then made livelier by `voicelift.py`), and `<product>_tiktok.txt` etc. (`prod ai posttext`) |
| `clipshop videos <shop> <video>...` | talking videos | `<name>_9x16.mp4` and post text from `prod ai autoedit` (studio sound, pauses cut, 9:16 on the face, captions, qc) |
| `clipshop live <shop> <live.mp4> [CLIPS=8] [FIX='heard=right,...']` | one long live recording | `<name>_clipNN.mp4` with karaoke captions and a caption `.txt`: one whole product pitch per clip, 25-60 s (`prod ai clips` with a sales-live brief, `MINLEN=25`) |
| `clipshop deliver <shop> [hours]` | | every ready clip copied to the job `<shop>/delivery/vNNN`, checked with `prod qc --to tt,ig,fb`, and a review link (`prod share`, default 168 h) where the shop approves or asks for changes (`prod comments`) |

Settings go after the arguments as `KEY=VALUE`: `BRIEF='shop, product, offer'` (post text),
`VOICE=<name>` (a `prod voice`; only the shop owner's own voice, with consent; default
`lively`, made once by `voicelift.py --make-voice` from the model's own voice read with more
life; `sample` reads as the model does), `LIFT=1.4` (how much wider the chosen take's melody
moves, a little brighter and 4% quicker; `off` keeps it as read),
`TAKES=3` (voice-over takes to pick from), `SPEED=0.9` (voice speed),
`MUSIC=<file in ~/art/music>|off` (default: a random track of the library),
`STYLE=karaoke` (`prod ai captions`, for `live`), `SKIP=music`
(`prod ai autoedit`), `CLIPS=8`, `FIT=face` (`prod ai clips`).

## Captions spelled right

Whisper misspells Thai (เหนอะหนะ heard as เหนอะนะ, ตะกร้า as ตระกร้า). For `photos` the
words are known, so `clipshop` takes Whisper's times (`prod ai subs`) and the script's
own phrases: `srtphrase.py heard.srt script.txt` lines the two texts up letter by letter
(Thai has no spaces between words) and gives each phrase of the script (split by spaces)
its own caption, spelled as written. Test: `python3 srtphrase_test.py` (it also checks
which picture `photoedit.py` shows for each line). `srtfix.py` is the older way, one
caption per Whisper cue. Test: `python3 srtfix_test.py`.

A live has no script, but a shop's product names are misheard the same way every time.
`FIX='ตะมินซี=วิตามินซี,กฎตะกร้า=กดตะกร้า'` adds to the shop's list
(`~/art/clipshop/<shop>/fixes.txt` on WSL, one `heard=right` a line); every `live` run mends
the clips' subtitles and text with it (`wordfix.py`) before the captions are burned in.
Test: `python3 wordfix_test.py`.

## Scores

Every clip can be scored part by part, 0-5 each, so the weakest part gets fixed first:
`clipscore.py` (run on WSL through `clipscore.sh`, which gives it the GPU libraries of the
prod ai-venv) measures length, hook, clarity (Whisper against the script), liveliness
(pitch movement of the voice), pace, cuts, sharpness, foreign text in the picture and
loudness. `voicepick.py` uses two of them to keep the liveliest voice take that is still
heard right; `voicelift.py` then widens its melody (Praat PSOLA: same words, same voice).
`scoreall.sh <samples-folder>` scores every product folder's finished clip.
A high score means the clip follows the rules the edit was built to meet, not that it
sells: compare with views once clips are posted.

## Install on the Mac

The files go side by side:

```bash
mkdir -p ~/.local/share/clipshop
for f in clipshop srtfix.py srtphrase.py wordfix.py photoedit.py voicepick.py voicelift.py clipscore.py clipscore.sh scoreall.sh; do ssh wsl "cd ~/code/bookchaowalit-empire/repositories/github/bookchaowalit/public/book-apps/tools/platform-infra-kit && git show origin/main:operations/production/clipshop/$f" > ~/.local/share/clipshop/$f; done
chmod +x ~/.local/share/clipshop/clipshop ~/.local/share/clipshop/scoreall.sh ~/.local/share/clipshop/voicelift.py
ln -sf ~/.local/share/clipshop/clipshop ~/.local/bin/clipshop
```

## Time and cost

One product from three pictures and a seven-line script (a 12-14 s clip): about 8-12
minutes on the queue when the GPU is free (small photos enlarged, three voice-over takes,
subtitles, the edit, post text). No cloud tool is used, so it costs nothing per clip.
