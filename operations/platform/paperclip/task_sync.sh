#!/bin/bash
# Run task_sync.py on WSL against Paperclip on fedora, through an SSH tunnel that lives as long as the run.
# Arguments go to task_sync.py: none = look only, --apply = change cards, --login = make the key.
# --live: keep the steps of a running task on its card (task_live.py), for ever.
# --live-look: print what that would write now, and send nothing.
# --commands [--look]: carry out the owner's commands in comments (task_commands.py), then start a sync.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
store=(python3 "$HOME/.local/share/bookchaowalit/hub/infra/scripts/agent/secret.py")
conf="$HOME/.config/paperclip-task-sync.conf"
settings() { # the same settings by hand as from the timer
  # task_live.py stops writing as soon as this is not the file any more
  PAPERCLIP_SETTINGS=$(sha256sum 2>/dev/null <"$conf" | cut -d' ' -f1 || true)
  export PAPERCLIP_SETTINGS
  if [[ ! -r "$conf" ]]; then
    [[ "${1:-}" != --live* ]] || unset PAPERCLIP_SYNC_EXCLUDE # nothing is shown without the words that stay out
    return 0
  fi
  [[ "${1:-}" != --live* ]] || unset PAPERCLIP_SYNC_EXCLUDE
  set -a
  # shellcheck source=/dev/null
  . "$conf"
  set +a
}
# (--live goes on for days and reads no settings itself: what is taken out of the file would stay with it)
[[ "${1:-}" == --live ]] || settings "${1:-}"
if [[ "${1:-}" == --live-look ]]; then # what would be written now: no key, no tunnel
  python3 "$here/task_live.py"
  exit
fi
if [[ "${1:-}" == --live-wait ]]; then # one round of --live
  exec python3 "$here/task_live.py" --wait
fi
if [[ "${1:-}" == --live ]]; then
  while true; do
    code=0
    bash "$here/task_sync.sh" --live-wait || code=$?
    [[ "$code" == 11 ]] && continue
    [[ "$code" == 10 ]] || exit "$code"
    # a key that ran out or a machine that is off: not asked again every few seconds
    bash "$here/task_sync.sh" --live-write || sleep 300
  done
fi
# a port of its own: they run side by side
[[ "${1:-}" == --live-write ]] && PAPERCLIP_PORT="${PAPERCLIP_LIVE_PORT:-3177}"
[[ "${1:-}" == --commands ]] && PAPERCLIP_PORT="${PAPERCLIP_COMMANDS_PORT:-3176}"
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
if [[ "${1:-}" == --live-write ]]; then
  "${store[@]}" run --from /homelab:PAPERCLIP_SYNC_KEY -- python3 "$here/task_live.py" --apply
  exit
fi
if [[ "${1:-}" == --commands ]]; then
  # looking needs Paperclip's key only; the key that may change tasks is fetched when there is a command
  code=0
  "${store[@]}" run --from /homelab:PAPERCLIP_SYNC_KEY -- python3 "$here/task_commands.py" || code=$?
  [[ "$code" == 10 && "${2:-}" != --look ]] || exit "$((code == 10 ? 0 : code))"
  "${store[@]}" run --from /homelab:PAPERCLIP_SYNC_KEY --from /empire-platform:EMPIRE_AUTOMATION_TOKEN_OWNER_CLI \
    -- python3 "$here/task_commands.py" --apply
  systemctl --user start --no-block paperclip-task-sync.service # the card shows it at once
  exit
fi
"${store[@]}" run --from /homelab:PAPERCLIP_SYNC_KEY \
  --from /empire-platform:EMPIRE_AUTOMATION_TOKEN_CLAUDE_TASK_READER -- python3 "$here/task_sync.py" "$@"
