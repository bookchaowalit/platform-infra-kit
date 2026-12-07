#!/usr/bin/env bash
# Example job: batch photo finishing for every image in ~/art/inbox/<PROJECT>/.
# RAW files (CR2/CR3/NEF/ARW/RAF/DNG) are developed with darktable-cli first.
# Per image: auto level, gentle contrast and sharpening, long edge 2048 px, small text watermark,
# export JPEG (quality 90, metadata stripped) and WebP; then one contact sheet of all results.
# Run:  prod run photo_batch.sh <job-name>         (edit PROJECT/WATERMARK below first)
set -euo pipefail
OUT="$1"
PROJECT="${PROJECT:-demo}"
WATERMARK="${WATERMARK:-© bookchaowalit}"
SRC="$PROD_INBOX/$PROJECT"
TMP="$(mktemp -d)"; trap 'rm -rf "$TMP"' EXIT
mkdir -p "$OUT/jpg" "$OUT/webp"

shopt -s nullglob nocaseglob
for raw in "$SRC"/*.{cr2,cr3,nef,arw,raf,dng,orf,rw2}; do
  echo "develop RAW: $(basename "$raw")"
  darktable-cli "$raw" "$TMP/$(basename "${raw%.*}").tif" --core --configdir "$TMP/dt" >/dev/null
done
imgs=("$SRC"/*.{jpg,jpeg,png,webp,tif,tiff,heic} "$TMP"/*.tif)
shopt -u nocaseglob
[ ${#imgs[@]} -gt 0 ] || { echo "no images in $SRC"; exit 1; }

font="$(fc-match -f '%{file}' 'Noto Sans:medium')"
MAGICK="$(command -v magick || command -v convert)"   # ImageMagick 7 or 6
for img in "${imgs[@]}"; do
  base="$(basename "${img%.*}")"
  "$MAGICK" "$img" -auto-orient -colorspace sRGB \
    -auto-level -sigmoidal-contrast 3,50% \
    -resize '2048x2048>' -unsharp 0x0.75+0.75+0.008 \
    -gravity southeast -font "$font" -pointsize 28 -fill 'rgba(255,255,255,0.55)' \
    -annotate +28+22 "$WATERMARK" \
    -strip -quality 90 "$OUT/jpg/$base.jpg"
  cwebp -quiet -q 85 "$OUT/jpg/$base.jpg" -o "$OUT/webp/$base.webp"
  echo "done: $base  $(identify -format '%wx%h' "$OUT/jpg/$base.jpg")"
done

montage "$OUT"/jpg/*.jpg -thumbnail 480x480 -geometry +12+12 -background '#111' \
  -fill '#ddd' -font "$font" -pointsize 16 -set label '%t' "$OUT/contact_sheet.jpg"
du -sh "$OUT/jpg" "$OUT/webp"
