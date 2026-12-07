#!/usr/bin/env bash
# Tell the uptime monitor (Worker solo-empire-monitor) that this Proxmox node is alive.
# Run every 30 min by host-heartbeat.timer. Reports heartbeat $HEARTBEAT_JOB (host-beelink,
# host-asus-pve). ok:false names what is wrong in `failed` ([a-z0-9:-] only, same contract as the
# backup jobs): failed systemd units (unit:<name>) and full disks (disk:<mount>). The monitor alerts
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
