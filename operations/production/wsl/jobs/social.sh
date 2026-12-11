#!/usr/bin/env bash
# Job for prod-run: every image and video in ~/art/inbox/<PROJECT>/ in social formats,
# with the brand's logo and an optional title.
#   prod-run ~/.local/share/prod/jobs/social.sh <job-name> PROJECT=<folder> [KEY=VALUE...]
# From the Mac: prod social <project> [job-name] [KEY=VALUE...]
# Settings:
#   FORMATS=9x16,1x1,4x5,16x9   any of 9x16 (1080x1920), 1x1 (1080x1080), 4x5 (1080x1350),
#                               16x9 (1920x1080)
#   FIT=auto                    crop (fill the frame), blur (whole picture on a blurred copy
#                               of itself) or auto (crop when little would be lost, else blur)
#   TITLE='text'                text near the bottom, Thai and Latin; | starts a new line
#   BRAND=<name>                brand kit in ~/art/brand/<name>/ (default: "default" if it
#                               exists, else no logo); see prod brand
#   LOGO_POS=tr|tl|br|bl        override the brand's logo corner
#   ONLY='<glob>'               only matching file names
#   LOUD=auto|keep              auto: a video whose sound prod qc would flag (outside
#                               -16.5..-11.5 LUFS, or peaks over -1 dBTP) is levelled to
#                               -14 LUFS with peaks under -1.5, raised by at most 12 dB
#                               (more would pull up hiss); keep: sound as it is
# 9:16 keeps the logo and title out of the top 10 % and bottom 22 % (app buttons and captions).
set -euo pipefail
OUT="$1"
: "${PROJECT:?PROJECT=<folder in ~/art/inbox>}"
[[ "$PROJECT" =~ ^[A-Za-z0-9._-]+$ ]] || { echo "PROJECT: letters, digits, . _ - only" >&2; exit 2; }
SRC="$PROD_INBOX/$PROJECT"
[ -d "$SRC" ] || { echo "no folder $SRC" >&2; exit 2; }

# Brand kit: brand.env may set FONT_NAME, COLOR (#RRGGBB), LOGO_POS, LOGO_SIZE (share of width).
BRAND="${BRAND:-default}"
BRAND_DIR="$PROD_ROOT/brand/$BRAND"
FONT_NAME="Noto Sans Thai" COLOR="#FFFFFF" BRAND_LOGO_POS=tr LOGO_SIZE=0.16
if [ -d "$BRAND_DIR" ]; then
  [[ "$BRAND" =~ ^[a-z0-9][a-z0-9._-]*$ ]] || { echo "BRAND: lowercase letters, digits, . _ - only" >&2; exit 2; }
  while IFS='=' read -r k v; do
    case "$k" in FONT_NAME|COLOR|LOGO_SIZE) printf -v "$k" "%s" "${v//,/}" ;; LOGO_POS) BRAND_LOGO_POS="$v" ;; esac
  done < <(grep -E '^[A-Z_]+=' "$BRAND_DIR/brand.env" 2>/dev/null || true)
  echo "brand: $BRAND ($FONT_NAME, $COLOR)"
elif [ "$BRAND" != default ]; then
  echo "no brand kit $BRAND_DIR (add one with: prod brand $BRAND <logo.png> [font.ttf])" >&2; exit 2
else
  echo "brand: none (no ~/art/brand/default)"
fi
LOGO="$BRAND_DIR/logo.png"; [ -f "$LOGO" ] || LOGO=""
LOGO_POS="${LOGO_POS:-$BRAND_LOGO_POS}"
[[ "$LOGO_POS" =~ ^(tr|tl|br|bl)$ ]] || { echo "LOGO_POS must be tr, tl, br or bl" >&2; exit 2; }
[[ "$COLOR" =~ ^#[0-9A-Fa-f]{6}$ ]] || { echo "COLOR must look like #RRGGBB: $COLOR" >&2; exit 2; }
[[ "$LOGO_SIZE" =~ ^0?\.[0-9]+$ ]] || { echo "LOGO_SIZE must be a share of the width, e.g. 0.16" >&2; exit 2; }
ASS_COLOR="&H00${COLOR:5:2}${COLOR:3:2}${COLOR:1:2}"   # ASS colours are &HAABBGGRR
FIT="${FIT:-auto}"
LOUD="${LOUD:-auto}"
[[ "$LOUD" =~ ^(auto|keep)$ ]] || { echo "LOUD must be auto or keep" >&2; exit 2; }
[[ "$FIT" =~ ^(auto|crop|blur)$ ]] || { echo "FIT must be auto, crop or blur" >&2; exit 2; }
TMP="$(mktemp -d)"; trap 'rm -rf "$TMP"' EXIT

mapfile -t files < <(find "$SRC" -maxdepth 1 -type f ! -name '.*' ! -name '_*' \
  \( -iname '*.jpg' -o -iname '*.jpeg' -o -iname '*.png' -o -iname '*.webp' -o -iname '*.tif*' \
     -o -iname '*.mp4' -o -iname '*.mov' -o -iname '*.mkv' -o -iname '*.webm' -o -iname '*.m4v' \) | sort)
if [ -n "${ONLY:-}" ]; then
  keep=(); for f in "${files[@]}"; do [[ "$(basename "$f")" == $ONLY ]] && keep+=("$f"); done
  files=("${keep[@]}")
fi
[ ${#files[@]} -gt 0 ] || { echo "no images or videos in $SRC${ONLY:+ matching $ONLY}" >&2; exit 1; }

if ffmpeg -hide_banner -loglevel error -f lavfi -i color=black:s=256x256 -t 0.2 -c:v h264_nvenc -f null - 2>/dev/null; then
  VENC=(-c:v h264_nvenc -preset p5 -rc vbr -cq 19 -b:v 0)
else
  VENC=(-c:v libx264 -preset slow -crf 18)
fi

# Title as an ASS subtitle: libass shapes Thai and falls back to another font for
# characters the brand font lacks (ffmpeg drawtext cannot).
title_ass() {  # <W> <H> <bottom margin> <file>
  local w=$1 h=$2 mv=$3 longest=0 line text size
  text="$(printf '%s' "$TITLE" | tr -d '{}\\' | sed 's/|/\\N/g')"
  # "|| [ -n ..]": the last line has no newline after it and would be skipped.
  while IFS= read -r line || [ -n "$line" ]; do [ ${#line} -le "$longest" ] || longest=${#line}; done < <(printf '%s' "$TITLE" | tr '|' '\n')
  [ "$longest" -gt 0 ] || longest=1
  # 0.5 em per character on average: fit 88 % of the width, at most 7 % of the short side.
  size=$(awk -v w="$w" -v h="$h" -v n="$longest" 'BEGIN { s = 0.88 * w / (n * 0.5); m = 0.07 * (w < h ? w : h); printf "%d", (s < m ? s : m) }')
  cat >"$4" <<EOF
[Script Info]
ScriptType: v4.00+
PlayResX: $w
PlayResY: $h
WrapStyle: 2
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: T,$FONT_NAME,$size,$ASS_COLOR,$ASS_COLOR,&H50000000,&H78000000,1,0,0,0,100,100,0,0,1,$(( size / 14 + 1 )),$(( size / 18 + 1 )),2,$(( w / 20 )),$(( w / 20 )),$mv,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
Dialogue: 0,0:00:00.00,9:59:59.00,T,,0,0,0,,$text
EOF
}

# Sound for the apps: measure once per video (loudnorm pass 1); if prod qc would flag it,
# level it to -14 LUFS, peaks under -1.5 dBTP (pass 2, linear when it can be). A quiet
# one is raised 12 dB at most: past that the hiss comes up with it.
loud_filter() {  # <file>: prints the audio filter, or nothing to keep the sound as it is
  local m
  ffprobe -v error -select_streams a:0 -show_entries stream=index -of csv=p=0 "$1" | grep -q . || return 0
  m=$(ffmpeg -hide_banner -nostats -i "$1" -vn -af loudnorm=I=-14:TP=-1.5:LRA=11:print_format=json -f null - 2>&1 |
    python3 -c 'import json, sys
t = sys.stdin.read(); d = json.loads(t[t.rindex("{"):t.rindex("}") + 1])
i, tp = float(d["input_i"]), float(d["input_tp"])
if i > -70 and (i < -16.5 or i > -11.5 or tp > -1.0):
    keys = (("measured_I", "input_i"), ("measured_TP", "input_tp"), ("measured_LRA", "input_lra"),
            ("measured_thresh", "input_thresh"), ("offset", "target_offset"))
    to = min(-14.0, i + 12)  # louder ones come down to -14
    print("%.1f %+.1f %.1f I=%.1f:" % (i, tp, to, to) + ":".join(k + "=" + d[v] for k, v in keys))') || return 0
  [ -n "$m" ] || return 0
  read -r li lp to args <<<"$m"
  echo "sound: $li LUFS, peak $lp dBTP -> $to LUFS, peak under -1.5 (LOUD=keep to leave it)" >&2
  echo "loudnorm=TP=-1.5:LRA=11:$args:linear=true,aresample=48000"
}

IFS=',' read -r -a formats <<<"${FORMATS:-9x16,1x1,4x5,16x9}"
n=0
for f in "${files[@]}"; do
  stem="$(basename "${f%.*}")"
  IFS=x read -r iw ih < <(ffprobe -v error -select_streams v:0 -show_entries stream=width,height -of csv=p=0:s=x "$f")
  case "${f,,}" in *.mp4|*.mov|*.mkv|*.webm|*.m4v) video=1 ;; *) video=0 ;; esac
  AF=()
  if [ "$video" = 1 ] && [ "$LOUD" = auto ]; then
    af="$(loud_filter "$f")"; [ -z "$af" ] || AF=(-filter:a "$af")
  fi
  for fmt in "${formats[@]}"; do
    case "$fmt" in
      9x16) W=1080 H=1920 top=$((1920 / 10)) bottom=$((1920 * 22 / 100)) ;;
      1x1)  W=1080 H=1080 top=54 bottom=70 ;;
      4x5)  W=1080 H=1350 top=54 bottom=80 ;;
      16x9) W=1920 H=1080 top=54 bottom=70 ;;
      *) echo "unknown format $fmt (use 9x16, 1x1, 4x5, 16x9)" >&2; exit 2 ;;
    esac
    fit="$FIT"
    if [ "$fit" = auto ]; then   # crop if it keeps at least 80 % of the picture
      fit=$(awk -v a="$iw" -v b="$ih" -v c="$W" -v d="$H" 'BEGIN { r = (a / b) / (c / d); if (r > 1) r = 1 / r; print (r >= 0.8 ? "crop" : "blur") }')
    fi
    if [ "$fit" = crop ]; then
      graph="[0:v]scale=$W:$H:force_original_aspect_ratio=increase,crop=$W:$H,setsar=1[v0]"
    else
      graph="[0:v]split[a][b];[a]scale=$W:$H:force_original_aspect_ratio=increase,crop=$W:$H,boxblur=30:3,eq=brightness=-0.08[bg];"
      graph+="[b]scale=$W:$H:force_original_aspect_ratio=decrease[fg];[bg][fg]overlay=(W-w)/2:(H-h)/2,setsar=1[v0]"
    fi
    last=v0
    inputs=(-i "$f")
    if [ -n "$LOGO" ]; then
      lw=$(awk -v w="$W" -v s="$LOGO_SIZE" 'BEGIN { printf "%d", w * s }')
      m=$((W / 20))
      case "$LOGO_POS" in
        tr) pos="W-w-$m:$top" ;; tl) pos="$m:$top" ;;
        br) pos="W-w-$m:H-h-$bottom" ;; bl) pos="$m:H-h-$bottom" ;;
      esac
      inputs+=(-i "$LOGO")
      graph+=";[1:v]scale=$lw:-1[lg];[$last][lg]overlay=$pos[v1]"
      last=v1
    fi
    if [ -n "${TITLE:-}" ]; then
      mv=$bottom
      case "$LOGO_POS" in br|bl) [ -z "$LOGO" ] || mv=$((bottom + lw / 2 + W / 20)) ;; esac
      title_ass "$W" "$H" "$mv" "$TMP/t_$fmt.ass"
      fontsdir=""; [ ! -d "$BRAND_DIR" ] || fontsdir=":fontsdir=$BRAND_DIR"
      graph+=";[$last]ass=$TMP/t_$fmt.ass$fontsdir[v2]"
      last=v2
    fi
    if [ "$video" = 1 ]; then
      dest="$OUT/${stem}_$fmt.mp4"
      ffmpeg -hide_banner -loglevel error -y "${inputs[@]}" -filter_complex "$graph;[$last]format=yuv420p[vo]" \
        -map "[vo]" -map '0:a?' "${VENC[@]}" "${AF[@]}" -c:a aac -b:a 192k -movflags +faststart "$dest"
    else
      dest="$OUT/${stem}_$fmt.jpg"
      ffmpeg -hide_banner -loglevel error -y "${inputs[@]}" -filter_complex "$graph" -map "[$last]" -frames:v 1 -q:v 2 "$dest"
    fi
    echo "$(basename "$f") -> $(basename "$dest") ($fit)"
    n=$((n + 1))
  done
done
echo "$n file(s) from ${#files[@]} source(s)"
