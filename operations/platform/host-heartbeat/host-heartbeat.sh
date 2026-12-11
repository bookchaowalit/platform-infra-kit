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
# USER_UNITS=1 (fedora, run as a user): failed user units too (audit MON-11), e.g. docker-cache-prune.
if [ "${USER_UNITS:-0}" = 1 ]; then
  while read -r unit _; do
    [ -z "$unit" ] && continue
    [ "$unit" = host-heartbeat.service ] && continue
    name="${unit%.service}"
    problems+=("unit:user-${name//[^a-z0-9-]/-}")
  done < <(systemctl --user --failed --no-legend --plain 2>/dev/null)
fi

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

# Host health (audit MON-06, BEE-09, NOD-07, NOD-12). Each check names what is wrong:
#   mem:avail-<pct>        MemAvailable under MEM_MIN_PCT % of total (default 10)
#   swap:<pct>pct          swap use over SWAP_MAX_PCT % (default 50)
#   temp:<sensor>-<C>c     a hwmon reading over TEMP_MAX_C (default 85)
#   thin:<lv>-<data|meta>-<pct>  THIN_POOLS="pve/data" use at or over THIN_MAX_PCT (default 80)
#   reboot:pending-<d>d    /var/run/reboot-required older than REBOOT_MAX_DAYS (default 7)
#   cluster:not-quorate / cluster:no-qdevice   when CHECK_QUORUM=1 (Proxmox nodes)
# The monitor alerts only after two failed runs in a row, so short blips stay quiet.
MEMINFO="${HEARTBEAT_MEMINFO:-/proc/meminfo}"
if [ -r "$MEMINFO" ]; then
  read -r mem_pct swap_pct < <(awk '/^MemTotal:/{t=$2} /^MemAvailable:/{a=$2} /^SwapTotal:/{st=$2} /^SwapFree:/{sf=$2}
    END{printf "%d %d\n", (t ? a*100/t : 100), (st ? (st-sf)*100/st : 0)}' "$MEMINFO")
  [ "$mem_pct" -lt "${MEM_MIN_PCT:-10}" ] && problems+=("mem:avail-${mem_pct}")
  [ "$swap_pct" -gt "${SWAP_MAX_PCT:-50}" ] && problems+=("swap:${swap_pct}pct")
fi
for f in "${HEARTBEAT_HWMON:-/sys/class/hwmon}"/hwmon*/temp*_input; do
  [ -r "$f" ] || continue
  milli="$(cat "$f" 2>/dev/null)"; [ -n "${milli//[^0-9]/}" ] || continue
  c=$(( ${milli//[^0-9-]/} / 1000 ))
  if [ "$c" -gt "${TEMP_MAX_C:-85}" ]; then
    sensor="$(cat "$(dirname "$f")/name" 2>/dev/null)"; sensor="${sensor:-hwmon}"
    problems+=("temp:${sensor//[^a-z0-9-]/-}-${c}c")
  fi
done
for pool in ${THIN_POOLS:-}; do
  read -r d m < <(timeout 20 lvs --noheadings -o data_percent,metadata_percent "$pool" 2>/dev/null)
  name="${pool##*/}"; name="${name//[^a-z0-9-]/-}"
  if [ -z "${d:-}" ]; then problems+=("thin:$name-unreadable"); continue; fi
  [ "${d%.*}" -ge "${THIN_MAX_PCT:-80}" ] && problems+=("thin:$name-data-${d%.*}")
  [ "${m%.*}" -ge "${THIN_MAX_PCT:-80}" ] && problems+=("thin:$name-meta-${m%.*}")
done
REBOOT_FILE="${HEARTBEAT_REBOOT_FILE:-/var/run/reboot-required}"
if [ -e "$REBOOT_FILE" ]; then
  rdays=$(( ($(date +%s) - $(stat -c %Y "$REBOOT_FILE")) / 86400 ))
  [ "$rdays" -gt "${REBOOT_MAX_DAYS:-7}" ] && problems+=("reboot:pending-${rdays}d")
fi
if [ "${CHECK_QUORUM:-0}" = 1 ]; then
  flags="$(timeout 20 pvecm status 2>/dev/null | awk -F: '/^Flags:/{print $2}')"
  case " $flags " in *" Quorate "*) ;; *) problems+=("cluster:not-quorate") ;; esac
  case " $flags " in *" Qdevice "*) ;; *) problems+=("cluster:no-qdevice") ;; esac
fi

# Network link speed (2026-12-11): beelink's cable renegotiates down to 100 or 10 Mb/s on its own.
# LINK_MIN="nic0:1000" reports link:<if>-<speed>mbps below the minimum, link:<if>-down when there is
# no carrier, link:<if>-missing when the interface does not exist.
for spec in ${LINK_MIN:-}; do
  ifc="${spec%%:*}"; min="${spec#*:}"; dir="${HEARTBEAT_SYSNET:-/sys/class/net}/$ifc"
  name="${ifc//[^a-z0-9-]/-}"
  if [ ! -d "$dir" ]; then problems+=("link:$name-missing"); continue; fi
  if [ "$(cat "$dir/carrier" 2>/dev/null)" != 1 ]; then problems+=("link:$name-down"); continue; fi
  speed="$(cat "$dir/speed" 2>/dev/null)"; speed="${speed//[^0-9]/}"
  [ -n "$speed" ] && [ "$speed" -lt "$min" ] && problems+=("link:$name-${speed}mbps")
done

# Home-network services (audit MON-10, MON-04), all off unless set in the env file:
#   EXPECT_CONTAINERS="ci-runner-local solo-empire-registry"  container:<name>-<state>
#   HTTP_CHECKS="registry=https://192.168.152.12:5000/v2/=401" (HTTP_INSECURE=1 for self-signed)  http:<name>-<code> (000 = no answer)
#   QUORUM_VOTES=3        cluster:votes-<n> when fewer votes than that (a node or the QDevice gone)
#   NOTIFY_CHECK=1        notify:send-failed when Proxmox logged a failed mail/notify in 35 min
for c in ${EXPECT_CONTAINERS:-}; do
  st="$(timeout 20 docker inspect -f '{{.State.Status}}' "$c" 2>/dev/null)"
  [ "$st" = running ] || problems+=("container:${c//[^a-z0-9-]/-}-${st:-missing}")
done
for spec in ${HTTP_CHECKS:-}; do
  name="${spec%%=*}"; rest="${spec#*=}"; want="${rest##*=}"; url="${rest%=*}"
  # HTTP_INSECURE=1: LAN services with a self-signed certificate (the fedora registry).
  code="$(curl -s ${HTTP_INSECURE:+-k} -o /dev/null -w '%{http_code}' --max-time 15 "$url" 2>/dev/null)"
  [ "$code" = "$want" ] || problems+=("http:${name//[^a-z0-9-]/-}-${code:-000}")
done
if [ -n "${QUORUM_VOTES:-}" ]; then
  votes="$(${COROSYNC_QUORUMTOOL:-corosync-quorumtool} -s 2>/dev/null | awk -F: '/Total votes/{gsub(/ /,"",$2);print $2}')"
  if [ -z "$votes" ]; then problems+=("cluster:votes-unreadable")
  elif [ "$votes" -lt "$QUORUM_VOTES" ]; then problems+=("cluster:votes-$votes"); fi
fi
if [ "${NOTIFY_CHECK:-0}" = 1 ]; then
  n="$(${JOURNALCTL:-journalctl} --since -35min --no-pager -o cat 2>/dev/null | grep -c 'could not notify via target')"
  [ "${n:-0}" -gt 0 ] && problems+=("notify:send-failed")
fi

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
