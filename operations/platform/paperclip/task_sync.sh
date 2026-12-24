#!/bin/bash
# Run task_sync.py on WSL against Paperclip on fedora, through an SSH tunnel that lives as long as the run.
# Arguments go to task_sync.py: none = look only, --apply = change cards, --login = make the key.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
store=(python3 "$HOME/.local/share/bookchaowalit/hub/infra/scripts/agent/secret.py")
conf="$HOME/.config/paperclip-task-sync.conf"
if [[ -r "$conf" ]]; then # the same settings by hand as from the timer
  set -a
  # shellcheck source=/dev/null
  . "$conf"
  set +a
fi
export PAPERCLIP_PORT="${PAPERCLIP_PORT:-3175}"

if (exec 3<>"/dev/tcp/127.0.0.1/$PAPERCLIP_PORT") 2>/dev/null; then
  echo "port $PAPERCLIP_PORT is in use: another run is going" >&2
  exit 1
fi
ssh -N -o BatchMode=yes -o ExitOnForwardFailure=yes -o ConnectTimeout=15 -o ServerAliveInterval=15 \
  -L "127.0.0.1:$PAPERCLIP_PORT:127.0.0.1:3100" fedora-ts &
tunnel=$!
trap 'kill "$tunnel" 2>/dev/null || true' EXIT
for _ in $(seq 40); do
  kill -0 "$tunnel" 2>/dev/null || { echo "no tunnel to fedora" >&2; exit 1; }
  (exec 3<>"/dev/tcp/127.0.0.1/$PAPERCLIP_PORT") 2>/dev/null && break
  sleep 0.5
done

if [[ "${1:-}" == --login ]]; then
  python3 "$here/task_sync.py" --login
  "${store[@]}" put /homelab PAPERCLIP_SYNC_KEY --file "$HOME/.local/state/paperclip-task-sync/new-key"
  exit
fi
"${store[@]}" run --from /homelab:PAPERCLIP_SYNC_KEY \
  --from /empire-platform:EMPIRE_AUTOMATION_TOKEN_CLAUDE_TASK_READER -- python3 "$here/task_sync.py" "$@"
