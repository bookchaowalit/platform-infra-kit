#!/usr/bin/env bash
# Job for prod-run: one AI tool over the files in ~/art/inbox/<PROJECT>/.
#   prod-run ~/.local/share/prod/jobs/ai.sh <job-name> TOOL=subs|upscale|rmbg|burn|denoise|loudness|studio|tts|smooth|vupscale|clips|reframe|thumb|music|captions|jumpcut|broll|face|stems|text|textcut|assemble|multicam|eyes|posttext|blur|beatcut|screen|autoedit|factory|article|edit|product|i2v|lipsync|lora|talk|sfx|stable|dub|grade|print|compose|model3d|rig|layout|motion|mockup|vector|sound|sketch|lineart|manga|animate|gen|video PROJECT=<folder> [KEY=VALUE...]
# From the Mac: prod ai <subs|upscale|rmbg|denoise|loudness|studio|smooth|vupscale|clips|reframe|thumb|music|captions|jumpcut|broll|face|stems|text|textcut|assemble|multicam|eyes|posttext|blur|beatcut|screen|autoedit|factory|article|edit|product|i2v|lipsync|lora|talk|sfx|stable|dub|grade|lineart|manga> <project> [job-name] [KEY=VALUE...]
#               prod burn <project> <edited.srt|.vtt>... [KEY=VALUE...]   (TOOL=burn)
#               prod textcut <project> <edited_text.txt>... [KEY=VALUE...] (TOOL=textcut)
#               prod gen <project> 'prompt' [KEY=VALUE...]             (TOOL=gen)
#               prod video <project> 'prompt' [KEY=VALUE...]           (TOOL=video)
#               prod tts <project> <script.txt>... [KEY=VALUE...]         (TOOL=tts)
#               prod print <project> [job-name] [KEY=VALUE...]          (TOOL=print)
#               prod model3d <project> [job-name] [KEY=VALUE...]        (TOOL=model3d)
#               prod rig <project> [job-name] [KEY=VALUE...]            (TOOL=rig)
#               prod animate <project> [job-name] [KEY=VALUE...]        (TOOL=animate)
#               prod layout <project> [job-name] [KEY=VALUE...]         (TOOL=layout)
#               prod motion <project> [job-name] [KEY=VALUE...]         (TOOL=motion)
#               prod mockup <project> [job-name] [KEY=VALUE...]         (TOOL=mockup)
#               prod vector <project> [job-name] [KEY=VALUE...]         (TOOL=vector)
#               prod sfx <project> 'prompt' [KEY=VALUE...]              (TOOL=sound)
#               prod lora <project> NAME=<name> [KEY=VALUE...]          (TOOL=lora LOCAL=1)
#               prod sketch <project> 'prompt' [KEY=VALUE...]          (TOOL=sketch)
#               prod compose <project> 'prompt' [lyrics.txt] [KEY=VALUE...]   (TOOL=compose)
set -euo pipefail
: "${TOOL:?TOOL=subs, upscale, rmbg, burn, denoise, loudness, studio, tts, smooth, vupscale, clips, reframe, thumb, music, captions, jumpcut, broll, face, stems, text, textcut, assemble, multicam, eyes, posttext, blur, beatcut, screen, autoedit, factory, article, edit, product, i2v, lipsync, lora, talk, sfx, stable, dub, grade, print, compose, model3d, rig, layout, motion, mockup, vector, sound, sketch, lineart, manga, animate, gen or video}" "${PROJECT:?PROJECT=<folder in ~/art/inbox>}"
[[ "$PROJECT" =~ ^[A-Za-z0-9._-]+$ ]] || { echo "PROJECT: letters, digits, . _ - only" >&2; exit 2; }
exec "$HOME/.local/bin/prod-ai" "$TOOL" "$PROD_INBOX/$PROJECT" "$1"
