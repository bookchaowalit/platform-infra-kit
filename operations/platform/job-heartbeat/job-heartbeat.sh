#!/usr/bin/env bash
# Report the result of one systemd run to the uptime monitor (Worker solo-empire-monitor):
#   ExecStopPost=-/usr/local/bin/job-heartbeat <job>
# systemd sets SERVICE_RESULT, EXIT_CODE and EXIT_STATUS for ExecStopPost. The body is
# {"ok":true,"failed":[]} after a good run, else {"ok":false,"failed":["run:<result>-<status>"]}
# (e.g. run:exit-code-1, run:timeout, run:signal-term). The monitor alerts when ok:false repeats
# or when no report arrives within the job's maxAgeHours.
#
# Token (the monitor's HEARTBEAT_TOKEN), first found wins:
#   1. HEARTBEAT_TOKEN in the environment;
#   2. the HEARTBEAT_TOKEN= line of $JOB_HEARTBEAT_ENV (default /etc/host-heartbeat/env), read
#      with sed, never sourced;
#   3. Infisical /monitoring (`infisical run`), when infisical is on PATH (WSL). The project comes from
#      ~/.config/solo-empire/environment.sh (INFISICAL_PROJECT_ID), read as wsl-backup does: a systemd
#      unit has no login shell and no .infisical.json in its working directory.
# The token never reaches argv or the output: curl reads the header from a config on stdin.
# Always exits 0, so a monitor outage never marks the job failed.
# JOB_HEARTBEAT_DRY=1 prints the body instead of sending it (tests).
# Source of truth: platform-infra-kit operations/platform/job-heartbeat/.
set -uo pipefail

job="${1:-}"
if ! [[ "$job" =~ ^[a-z0-9][a-z0-9-]{0,62}$ ]]; then
  echo "usage: job-heartbeat <job>  (job: a-z 0-9 -)" >&2
  exit 0
fi
log() { echo "job-heartbeat $job: $*" >&2; }

result="${SERVICE_RESULT:-}"
if [ -z "$result" ]; then
  log "SERVICE_RESULT is not set (run it from ExecStopPost=); nothing sent"
  exit 0
fi
if [ "$result" = success ]; then
  body='{"ok":true,"failed":[]}'
else
  token="run:$result${EXIT_STATUS:+-$EXIT_STATUS}"
  token="$(printf '%s' "$token" | tr 'A-Z' 'a-z' | tr -c 'a-z0-9:-' '-')"
  body="{\"ok\":false,\"failed\":[\"$token\"]}"
fi
url="${HEARTBEAT_URL:-https://monitor.bookchaowalit.com/heartbeat/$job}"

if [ "${JOB_HEARTBEAT_DRY:-0}" = 1 ]; then
  echo "heartbeat (dry run): $job $body"
  exit 0
fi

# post <url> <body> <job>: prints the HTTP status. Needs HEARTBEAT_TOKEN set.
post() {
  [ -n "${HEARTBEAT_TOKEN:-}" ] || { echo no-token; return; }
  [[ "$HEARTBEAT_TOKEN" =~ ^[A-Za-z0-9._~+/=-]+$ ]] || { echo bad-token; return; }
  printf 'header = "Authorization: Bearer %s"\n' "$HEARTBEAT_TOKEN" |
    curl -q --config - -sS --proto =https --max-redirs 0 --max-time 15 --retry 3 --retry-all-errors \
      -o /dev/null -w '%{http_code}' -X POST "$1" -H 'Content-Type: application/json' \
      -H "User-Agent: job-heartbeat/$3" -d "$2" 2>/dev/null
}

env_file="${JOB_HEARTBEAT_ENV:-/etc/host-heartbeat/env}"
if [ -z "${HEARTBEAT_TOKEN:-}" ] && [ -r "$env_file" ]; then
  HEARTBEAT_TOKEN="$(sed -n 's/^HEARTBEAT_TOKEN=//p' "$env_file" | tail -1 | sed -E "s/^[\"']//; s/[\"']$//")"
fi
if [ -n "${HEARTBEAT_TOKEN:-}" ]; then
  code="$(post "$url" "$body" "$job")"
elif command -v infisical >/dev/null 2>&1; then
  # shellcheck source=/dev/null
  [ -r "${JOB_HEARTBEAT_PROFILE:-$HOME/.config/solo-empire/environment.sh}" ] &&
    . "${JOB_HEARTBEAT_PROFILE:-$HOME/.config/solo-empire/environment.sh}"
  code="$(timeout 60 infisical run --path /monitoring --silent -- bash -c "$(declare -f post); post \"\$@\"" \
    _ "$url" "$body" "$job" 2>/dev/null)"
else
  code=no-token-source
fi
case "$code" in
  2??) echo "job-heartbeat $job: sent $body" ;;
  *) log "heartbeat NOT recorded (status ${code:-none})" ;;
esac
exit 0
