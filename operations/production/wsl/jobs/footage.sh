#!/usr/bin/env bash
# Job for prod-run: index the files waiting in ~/art/footage/_incoming/ and the clips
# marked for indexing again (prod-footage add / reindex queue it as footage/index).
#   prod-run ~/.local/share/prod/jobs/footage.sh footage/index [STEP=3] [SCENE=0.3] [SPEECH=auto|0] [SPEECH_LANG=auto|th|en]
# Writes added.txt and footage_sheet.jpg (one picture per shot) into the job folder.
set -euo pipefail
exec "$HOME/.local/bin/prod-ai" footagelib index "$1"
