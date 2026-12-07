#!/usr/bin/env bash
# Job for prod-run: one AI tool over the files in ~/art/inbox/<PROJECT>/.
#   prod-run ~/.local/share/prod/jobs/ai.sh <job-name> TOOL=subs|upscale|rmbg|burn PROJECT=<folder> [KEY=VALUE...]
# From the Mac: prod ai <subs|upscale|rmbg> <project> [job-name] [KEY=VALUE...]
#               prod burn <project> <edited.srt|.vtt>... [KEY=VALUE...]   (TOOL=burn)
set -euo pipefail
: "${TOOL:?TOOL=subs, upscale, rmbg or burn}" "${PROJECT:?PROJECT=<folder in ~/art/inbox>}"
[[ "$PROJECT" =~ ^[A-Za-z0-9._-]+$ ]] || { echo "PROJECT: letters, digits, . _ - only" >&2; exit 2; }
exec "$HOME/.local/bin/prod-ai" "$TOOL" "$PROD_INBOX/$PROJECT" "$1"
