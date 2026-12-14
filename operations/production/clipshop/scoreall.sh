#!/usr/bin/env bash
# scoreall.sh <samples-folder>: score every product folder's finished clip (clipscore.py on WSL)
set -euo pipefail
HERE="$(cd "$(dirname "$(readlink -f "$0")")" && pwd)"
cd "$1"
scp -q "$HERE/clipscore.py" "$HERE/clipscore.sh" wsl:clipshop-work/
for dir in */*/; do
  shop="${dir%%/*}"; name="$(basename "$dir")"; p="${shop//_/-}-$name"
  ssh wsl "test -f ~/art/clipshop/$shop/ready/$name.mp4" || { echo "$shop/$name: no clip"; continue; }
  ssh wsl "mkdir -p ~/clipshop-work/score/$name"
  scp -q "$dir/script.txt" "wsl:clipshop-work/score/$name/"
  [ -f "$dir/hook.txt" ] && scp -q "$dir/hook.txt" "wsl:clipshop-work/score/$name/"
  ssh wsl "cd ~/clipshop-work/score/$name; v=\$(ls -d ~/art/renders/$p/tts/v* | sort | tail -1)/$name.wav
    ~/clipshop-work/clipscore.sh ~/clipshop-work/clipscore.py ~/art/clipshop/$shop/ready/$name.mp4 \$v script.txt hook.txt --json 2>/dev/null"
done
