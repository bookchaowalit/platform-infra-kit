# clipshop: sales clips for an online shop

`clipshop` runs on the Mac and drives the `prod` pipeline on WSL to turn what a shop
already has into short 9:16 sales clips in Thai, ready to post on TikTok Shop, Shopee,
Reels and Shorts. Everything runs on our own GPU queue; nothing is posted or sent.
The shop reviews the clips on a `prod share` page and posts them itself.

| Command | Takes | Gives (in `~/art/clipshop/<shop>/ready/` on WSL) |
|---|---|---|
| `clipshop photos <shop> <product-folder>...` | a folder per product: 1-6 pictures and `script.txt` (the voice-over, Thai, a sentence per line) | `<product>.mp4`: the pictures moving (`prod motion`), a Thai voice-over (`prod tts`), karaoke captions (`prod ai captions`), and `<product>_tiktok.txt` etc. (`prod ai posttext`) |
| `clipshop videos <shop> <video>...` | talking videos | `<name>_9x16.mp4` and post text from `prod ai autoedit` (studio sound, pauses cut, 9:16 on the face, captions, qc) |
| `clipshop live <shop> <live.mp4> [CLIPS=8] [FIX='heard=right,...']` | one long live recording | `<name>_clipNN.mp4` with karaoke captions and a caption `.txt`: one whole product pitch per clip, 25-60 s (`prod ai clips` with a sales-live brief, `MINLEN=25`) |
| `clipshop deliver <shop> [hours]` | | every ready clip copied to the job `<shop>/delivery/vNNN`, checked with `prod qc --to tt,ig,fb`, and a review link (`prod share`, default 168 h) where the shop approves or asks for changes (`prod comments`) |

Settings go after the arguments as `KEY=VALUE`: `BRIEF='shop, product, offer'` (post text),
`VOICE=<name>` (a `prod voice`; only the shop owner's own voice, with consent),
`MOVE=push` (`prod motion`), `STYLE=karaoke` (`prod ai captions`), `SKIP=music`
(`prod ai autoedit`), `CLIPS=8`, `FIT=face` (`prod ai clips`).

## Captions spelled right

Whisper misspells Thai (เหนอะหนะ heard as เหนอะนะ, ตะกร้า as ตระกร้า). For `photos` the
words are known, so `clipshop` takes Whisper's times (`prod ai subs`) and the script's
spelling: `srtfix.py heard.srt script.txt` lines the two texts up letter by letter
(Thai has no spaces between words) and writes the fixed `.srt` into the project, which
`prod ai captions` uses instead of Whisper. Test: `python3 srtfix_test.py`.

A live has no script, but a shop's product names are misheard the same way every time.
`FIX='ตะมินซี=วิตามินซี,กฎตะกร้า=กดตะกร้า'` adds to the shop's list
(`~/art/clipshop/<shop>/fixes.txt` on WSL, one `heard=right` a line); every `live` run mends
the clips' subtitles and text with it (`wordfix.py`) before the captions are burned in.
Test: `python3 wordfix_test.py`.

## Install on the Mac

The three files go side by side:

```bash
mkdir -p ~/.local/share/clipshop
for f in clipshop srtfix.py wordfix.py; do ssh wsl "cd ~/code/bookchaowalit-empire/repositories/github/bookchaowalit/public/book-apps/tools/platform-infra-kit && git show origin/main:operations/production/clipshop/$f" > ~/.local/share/clipshop/$f; done
chmod +x ~/.local/share/clipshop/clipshop
ln -sf ~/.local/share/clipshop/clipshop ~/.local/bin/clipshop
```

## Time and cost

One product from three pictures and a four-line script (12 s clip): about 6-8 minutes
on the queue when the GPU is free (voice-over, motion, subtitles, captions, post text).
No cloud tool is used, so it costs nothing per clip.
