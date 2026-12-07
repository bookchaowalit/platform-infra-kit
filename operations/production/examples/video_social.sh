#!/usr/bin/env bash
# Example job: vertical social video (1080x1920, 30 fps) from the images in ~/art/inbox/<PROJECT>/.
# Each image gets a slow zoom, clips fade into each other, a title (Thai works) shows at the start,
# audio = first audio file in the inbox folder (else a soft generated pad), loudness -14 LUFS.
# Run:  prod run video_social.sh <job-name>        (edit PROJECT/TITLE below first)
set -euo pipefail
OUT="$1"
PROJECT="${PROJECT:-demo}"
TITLE="${TITLE:-Dusk Sculpture · ประติมากรรมยามเย็น}"
SECONDS_PER_IMAGE=4
SRC="$PROD_INBOX/$PROJECT"
TMP="$(mktemp -d)"; trap 'rm -rf "$TMP"' EXIT

mapfile -t imgs < <(find "$SRC" -maxdepth 1 -type f \( -iname '*.jpg' -o -iname '*.jpeg' -o -iname '*.png' -o -iname '*.webp' -o -iname '*.tif*' \) | sort)
[ ${#imgs[@]} -gt 0 ] || { echo "no images in $SRC"; exit 1; }
echo "images: ${#imgs[@]}"

# GPU encoder if it works here, else x264.
if ffmpeg -hide_banner -loglevel error -f lavfi -i color=black:s=256x256 -t 0.2 -c:v h264_nvenc -f null - 2>/dev/null; then
  VENC=(-c:v h264_nvenc -preset p5 -rc vbr -cq 20 -b:v 0)
  echo "encoder: h264_nvenc (GPU)"
else
  VENC=(-c:v libx264 -preset slow -crf 19)
  echo "encoder: libx264 (CPU)"
fi

frames=$((SECONDS_PER_IMAGE * 30))
fade_out=$(awk "BEGIN{print $SECONDS_PER_IMAGE - 0.5}")
i=0
# One still image in -> exactly $frames frames out (zoompan emits d frames per input frame).
# Clips render in parallel, at most 4 at a time.
for img in "${imgs[@]}"; do
  clip="$TMP/clip_$(printf %03d $i).mp4"
  ffmpeg -hide_banner -loglevel error -y -i "$img" -vf \
"scale=1620:2880:force_original_aspect_ratio=increase,crop=1620:2880,\
zoompan=z='1+0.12*on/$frames':d=$frames:x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':s=1080x1920:fps=30,\
fade=t=in:st=0:d=0.5,fade=t=out:st=$fade_out:d=0.5,format=yuv420p" \
    -frames:v "$frames" -an -c:v libx264 -preset veryfast -crf 14 "$clip" &
  echo "file '$clip'" >> "$TMP/list.txt"
  i=$((i + 1))
  [ $((i % 4)) -eq 0 ] && wait
done
wait
duration=$((i * SECONDS_PER_IMAGE))

audio="$(find "$SRC" -maxdepth 1 -type f \( -iname '*.mp3' -o -iname '*.wav' -o -iname '*.m4a' -o -iname '*.flac' \) | sort | head -1)"
if [ -z "$audio" ]; then
  audio="$TMP/pad.wav"
  sox -n -r 48000 -c 2 "$audio" synth "$duration" sine 220 sine 277.18 sine 329.63 \
    tremolo 0.2 40 reverb 60 fade 1.5 "$duration" 2 gain -n -6
  echo "audio: generated pad"
else
  echo "audio: $(basename "$audio")"
fi

# Waree has Thai and Latin in one file (drawtext uses a single font, no fallback).
font="$(fc-match -f '%{file}' 'Waree:bold')"
printf '%s' "$TITLE" > "$TMP/title.txt"
ffmpeg -hide_banner -loglevel error -y -f concat -safe 0 -i "$TMP/list.txt" -i "$audio" -filter_complex \
"[0:v]drawtext=fontfile='$font':textfile='$TMP/title.txt':fontsize=50:fontcolor=white:\
borderw=3:bordercolor=black@0.35:x=(w-text_w)/2:y=h*0.80:alpha='if(lt(t,0.6),t/0.6,if(lt(t,3),1,if(lt(t,3.8),(3.8-t)/0.8,0)))'[v];\
[1:a]loudnorm=I=-14:TP=-1.5:LRA=11,afade=t=out:st=$((duration - 2)):d=2[a]" \
  -map "[v]" -map "[a]" -t "$duration" "${VENC[@]}" -pix_fmt yuv420p -c:a aac -b:a 192k -ar 48000 \
  -movflags +faststart "$OUT/${PROJECT}_vertical_1080x1920.mp4"

ffmpeg -hide_banner -loglevel error -y -ss 1.5 -i "$OUT/${PROJECT}_vertical_1080x1920.mp4" -frames:v 1 -q:v 2 "$OUT/${PROJECT}_poster.jpg"
ffprobe -v error -show_entries format=duration,size:stream=codec_name,width,height -of compact "$OUT/${PROJECT}_vertical_1080x1920.mp4"
