#!/usr/bin/env bash
# Tell the uptime monitor (Worker solo-empire-monitor) that this Proxmox node is alive.
# Run every 30 min by host-heartbeat.timer. Reports heartbeat $HEARTBEAT_JOB (host-beelink,
# host-asus-pve). ok:false names what is wrong in `failed` ([a-z0-9:-] only, same contract as the
# backup jobs): failed systemd units (unit:<name>), full disks (disk:<mount>) and guests that are
# not running (guest:<vm|ct><id>-<state>) and guest backups older than BACKUP_MAX_AGE_DAYS
# (backup:<storage>-<id>-<age>d, or -missing / -unreadable). The monitor alerts
# after two failed runs in a row, and when no report arrives for 2-4 h (node down, network down).
# Source of truth: platform-infra-kit operations/platform/host-heartbeat/.
set -uo pipefail

ENV_FILE="${HOST_HEARTBEAT_ENV:-/etc/host-heartbeat/env}"
# shellcheck source=/dev/null
. "$ENV_FILE" || { echo "cannot read $ENV_FILE" >&2; exit 1; }
: "${HEARTBEAT_TOKEN:?HEARTBEAT_TOKEN missing in $ENV_FILE}"
: "${HEARTBEAT_JOB:?HEARTBEAT_JOB missing in $ENV_FILE}"
HEARTBEAT_URL="${HEARTBEAT_URL:-https://monitor.bookchaowalit.com/heartbeat/$HEARTBEAT_JOB}"
DISK_LIMIT="${DISK_LIMIT:-90}"

problems=()

# Failed units, this unit excluded (a failed earlier run must not report itself forever).
while read -r unit _; do
  [ -z "$unit" ] && continue
  [ "$unit" = host-heartbeat.service ] && continue
  name="${unit%.service}"
  problems+=("unit:${name//[^a-z0-9-]/-}")
done < <(systemctl --failed --no-legend --plain 2>/dev/null)

# Root plus any extra mounts (EXTRA_MOUNTS="/mnt/backup-vzdump" ...). A listed mount that is not
# mounted is a problem too: the backups would land on the root disk.
for m in / ${EXTRA_MOUNTS:-}; do
  label="root"
  [ "$m" != / ] && label="$(basename "$m")"
  label="${label//[^a-z0-9-]/-}"
  if [ "$m" != / ] && ! timeout 20 mountpoint -q "$m"; then
    problems+=("disk:$label-not-mounted")
    continue
  fi
  # timeout: a hung NFS mount must not stop the report.
  use="$(timeout 20 df --output=pcent "$m" 2>/dev/null | tail -1 | tr -dc 0-9)"
  if [ -z "$use" ]; then problems+=("disk:$label-unreadable")
  elif [ "$use" -ge "$DISK_LIMIT" ]; then problems+=("disk:$label-${use}pct"); fi
done

# Guests that must be running (EXPECT_GUESTS="vm:130 ct:110"). A stopped or missing guest is
# guest:<vm|ct><id>-<state>. Nightly vzdump runs in snapshot mode, so backups do not stop guests;
# stopping one on purpose: take it out of EXPECT_GUESTS in the env file first.
for g in ${EXPECT_GUESTS:-}; do
  kind="${g%%:*}" id="${g#*:}"
  case "$kind:$id" in
    vm:[0-9]*) st="$(timeout 20 qm status "$id" 2>/dev/null | awk '{print $2}')" ;;
    ct:[0-9]*) st="$(timeout 20 pct status "$id" 2>/dev/null | awk '{print $2}')" ;;
    *) problems+=("guest:bad-config"); continue ;;
  esac
  [ "$st" = running ] || problems+=("guest:$kind${id//[^0-9]/}-${st:-missing}")
done

# Weekly vzdump archives must be fresh (BACKUP_FRESH="backup-vzdump:110,130,140 backup-s14:110").
# A skipped or failed Sunday run then shows up on Monday instead of weeks later. The storage is
# read through pvesh on this node; an unreadable storage (NFS down, disabled) is a problem too.
BACKUP_MAX_AGE_DAYS="${BACKUP_MAX_AGE_DAYS:-8}"
NODE="${HEARTBEAT_NODE:-$(hostname)}"
now="$(date +%s)"
for spec in ${BACKUP_FRESH:-}; do
  store="${spec%%:*}" ids="${spec#*:}"
  slabel="${store//[^a-z0-9-]/-}"
  if ! content="$(timeout 60 pvesh get "/nodes/$NODE/storage/$store/content" --content backup \
      --output-format json 2>/dev/null)"; then
    problems+=("backup:$slabel-unreadable"); continue
  fi
  for id in ${ids//,/ }; do
    id="${id//[^0-9]/}"; [ -z "$id" ] && continue
    newest="$(printf '%s' "$content" | python3 -c '
import json, sys
vmid = int(sys.argv[1])
try:
    rows = json.load(sys.stdin)
except ValueError:
    rows = []
print(max([int(r.get("ctime", 0)) for r in rows if int(r.get("vmid", -1)) == vmid] or [0]))
' "$id" 2>/dev/null)"
    if [ -z "$newest" ] || [ "$newest" = 0 ]; then
      problems+=("backup:$slabel-$id-missing")
    else
      age=$(( (now - newest) / 86400 ))
      [ "$age" -gt "$BACKUP_MAX_AGE_DAYS" ] && problems+=("backup:$slabel-$id-${age}d")
    fi
  done
done

failed_json=""
for p in "${problems[@]+"${problems[@]}"}"; do failed_json="$failed_json${failed_json:+,}\"$p\""; done
if [ "${#problems[@]}" -eq 0 ]; then ok=true; else ok=false; fi
echo "ok=$ok failed=[${problems[*]+"${problems[*]}"}]"

# Retry a little: one lost run is not an alert, but a report that never arrives is.
if curl -fsS --max-time 20 --retry 3 --retry-delay 10 --retry-all-errors -X POST \
  -H "Authorization: Bearer $HEARTBEAT_TOKEN" -H 'Content-Type: application/json' \
  --data "{\"ok\":$ok,\"failed\":[$failed_json]}" "$HEARTBEAT_URL" >/dev/null; then
  echo "heartbeat: recorded"
else
  echo "heartbeat: NOT recorded" >&2
  exit 1
fi
