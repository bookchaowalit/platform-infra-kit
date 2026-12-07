#!/bin/bash
# Tell the uptime monitor (Worker solo-empire-monitor) that the Mac mini is alive: heartbeat
# $HEARTBEAT_JOB (host-mac-mini), every 30 min from launchd agent com.bookchaowalit.host-heartbeat.
# ok:false names what is wrong in `failed` ([a-z0-9:-] only, as host-heartbeat.sh on the Linux hosts):
#   job:<label>              a com.bookchaowalit.* launchd job whose last run exited non-zero
#   job:<label>-not-running  a KeepAlive job in EXPECT_RUNNING with no process
#   job:<name>-stale         a log in FRESH_LOGS ("name=path=hours") not written for that long
#   disk:<label>-Npct / -not-mounted / -unreadable   root data volume or an EXTRA_MOUNTS entry
#   backup:timemachine-off / -stale / -unreadable    Time Machine (TM_MAX_HOURS, default 26; empty = skip)
# The monitor alerts after two failed runs in a row, and when no report arrives for 2-4 h.
# Source of truth: platform-infra-kit operations/platform/host-heartbeat/.
set -uo pipefail
PATH=/usr/bin:/bin:/usr/sbin:/sbin

ENV_FILE="${HOST_HEARTBEAT_ENV:-$HOME/.config/host-heartbeat/env}"
# shellcheck source=/dev/null
. "$ENV_FILE" || { echo "cannot read $ENV_FILE" >&2; exit 1; }
: "${HEARTBEAT_TOKEN:?HEARTBEAT_TOKEN missing in $ENV_FILE}"
: "${HEARTBEAT_JOB:?HEARTBEAT_JOB missing in $ENV_FILE}"
HEARTBEAT_URL="${HEARTBEAT_URL:-https://monitor.bookchaowalit.com/heartbeat/$HEARTBEAT_JOB}"
DISK_LIMIT="${DISK_LIMIT:-90}"
SELF="${SELF_LABEL:-com.bookchaowalit.host-heartbeat}"
DRY_RUN="${HOST_HEARTBEAT_DRY_RUN:-0}"

problems=()
clean() { local s; s="$(printf '%s' "$1" | tr 'A-Z' 'a-z')"; printf '%s' "${s//[^a-z0-9-]/-}"; }

# launchd jobs: "PID Status Label". Status is the last exit code (negative = killed by a signal).
# A running KeepAlive job keeps the code of its previous run, so only jobs without a PID count.
jobs="$(launchctl list 2>/dev/null)"
while read -r pid status label; do
  case "$label" in com.bookchaowalit.*) ;; *) continue ;; esac
  [ "$label" = "$SELF" ] && continue
  if [ "$pid" = "-" ] && [ "$status" != 0 ]; then problems+=("job:$(clean "${label#com.bookchaowalit.}")"); fi
done <<<"$jobs"
for label in ${EXPECT_RUNNING:-}; do
  line="$(awk -v l="$label" '$3 == l' <<<"$jobs")"
  pid="$(awk '{print $1}' <<<"$line")"
  if [ -z "$line" ] || [ "$pid" = "-" ]; then problems+=("job:$(clean "${label#com.bookchaowalit.}")-not-running"); fi
done

# Logs that a periodic job must keep writing: FRESH_LOGS="name=/path/to.log=hours ...".
now="$(date +%s)"
for spec in ${FRESH_LOGS:-}; do
  name="${spec%%=*}"; rest="${spec#*=}"; path="${rest%=*}"; hours="${rest##*=}"
  mtime="$(stat -f %m "$path" 2>/dev/null || echo 0)"
  if [ $(( now - mtime )) -gt $(( hours * 3600 )) ]; then problems+=("job:$(clean "$name")-stale"); fi
done

# Time Machine: newest completed backup (SnapshotDates). `defaults read` goes through cfprefsd, so
# no Full Disk Access is needed (tmutil latestbackup and reading the plist directly need it).
if [ -n "${TM_MAX_HOURS-26}" ]; then
  tm="$(defaults read /Library/Preferences/com.apple.TimeMachine Destinations 2>/dev/null)"
  last="$(awk '/SnapshotDates = /{f=1;next} f&&/\);/{f=0} f' <<<"$tm" | sed -E 's/^ *"([^"]+)".*/\1/' |
    grep -E '^[0-9]{4}-' | sort | tail -1)"
  last_s="$(date -j -u -f '%Y-%m-%d %H:%M:%S +0000' "$last" +%s 2>/dev/null)"
  if [ "$(defaults read /Library/Preferences/com.apple.TimeMachine AutoBackup 2>/dev/null)" != 1 ]; then
    problems+=("backup:timemachine-off")
  elif [ -z "$last_s" ]; then problems+=("backup:timemachine-unreadable")
  elif [ $(( now - last_s )) -gt $(( ${TM_MAX_HOURS:-26} * 3600 )) ]; then problems+=("backup:timemachine-stale"); fi
fi

# Root data volume plus EXTRA_MOUNTS (network shares). timeout: a hung share must not stop the report.
to() { if command -v timeout >/dev/null; then timeout 20 "$@"; elif command -v gtimeout >/dev/null; then gtimeout 20 "$@"; else "$@"; fi; }
for m in /System/Volumes/Data ${EXTRA_MOUNTS:-}; do
  label="root"; [ "$m" != /System/Volumes/Data ] && label="$(clean "$(basename "$m")")"
  if [ "$m" != /System/Volumes/Data ] && ! mount | grep -q " on $m ("; then
    problems+=("disk:$label-not-mounted"); continue
  fi
  use="$(to df -P "$m" 2>/dev/null | awk 'NR==2 {print $5}' | tr -dc 0-9)"
  if [ -z "$use" ]; then problems+=("disk:$label-unreadable")
  elif [ "$use" -ge "$DISK_LIMIT" ]; then problems+=("disk:$label-${use}pct"); fi
done

failed_json=""
for p in "${problems[@]+"${problems[@]}"}"; do failed_json="$failed_json${failed_json:+,}\"$p\""; done
if [ "${#problems[@]}" -eq 0 ]; then ok=true; else ok=false; fi
echo "$(date '+%F %T') ok=$ok failed=[${problems[*]+"${problems[*]}"}]"
[ "$DRY_RUN" = 1 ] && exit 0

if printf 'header = "Authorization: Bearer %s"\n' "$HEARTBEAT_TOKEN" |
  curl -fsS --max-time 20 --retry 3 --retry-delay 10 --retry-all-errors -K - -X POST \
    -H 'Content-Type: application/json' --data "{\"ok\":$ok,\"failed\":[$failed_json]}" \
    "$HEARTBEAT_URL" >/dev/null; then
  echo "heartbeat: recorded"
else
  echo "heartbeat: NOT recorded" >&2
  exit 1
fi
