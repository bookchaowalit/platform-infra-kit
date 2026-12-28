#!/usr/bin/env bash
# Monthly restore drill of the Proxmox guest backups on this node.
# For each line of the drill list it takes the newest vzdump archive of the guest from the
# named storage (normally the OFF-HOST copy, so the drill also proves the second copy), restores
# it to a throwaway ID (DRILL_ID_BASE + vmid, named drill-<vmid>), never starts it, then checks:
#   - the archive is at most MAX_AGE_DAYS old,
#   - every ext4 filesystem on the restored root disk passes `e2fsck -fn` (after replaying the
#     journal on the throwaway copy: a snapshot backup can hold an unreplayed journal),
#   - /etc/hostname on the restored root equals the hostname written in the drill list,
#   - every extra path in the drill list exists on the restored root.
# The throwaway guest is always destroyed, also on failure or interruption. Only IDs at
# DRILL_ID_BASE + vmid whose name is drill-<vmid> are ever destroyed.
# Reports heartbeat $HEARTBEAT_JOB (restore-drill-beelink / restore-drill-asus-pve) to the
# uptime monitor and writes the result to $STATE/last-run.json.
# Source of truth: platform-infra-kit operations/platform/guest-restore-drill/.
set -uo pipefail
# No umask 077 here: pct restore of an unprivileged container extracts as the mapped user
# (uid 100000) into a directory this process creates, which must stay reachable for it.

ENV_FILE="${GUEST_DRILL_ENV:-/etc/guest-restore-drill/env}"
# shellcheck source=/dev/null
. "$ENV_FILE" || { echo "cannot read $ENV_FILE" >&2; exit 1; }
LIST="${GUEST_DRILL_LIST:-/etc/guest-restore-drill/guests}"
STATE="${GUEST_DRILL_STATE:-/var/lib/guest-restore-drill}"
DRILL_ID_BASE="${DRILL_ID_BASE:-990000}"
MAX_AGE_DAYS="${MAX_AGE_DAYS:-8}"
TARGET_STORAGE="${TARGET_STORAGE:-local-lvm}"
HEARTBEAT_URL="${HEARTBEAT_URL:-https://monitor.bookchaowalit.com/heartbeat/${HEARTBEAT_JOB:-}}"
NO_HEARTBEAT="${NO_HEARTBEAT:-0}"

log() { printf '%s %s\n' "$(date -u +%Y-%m-%dT%H:%M:%SZ)" "$*"; }
problems=()
results=()
node="$(hostname)"

exec 9>"${GUEST_DRILL_LOCK:-/run/guest-restore-drill.lock}"
flock -n 9 || { log "another drill holds the lock"; exit 1; }
[ -r "$LIST" ] || { log "cannot read $LIST"; exit 1; }
mkdir -p "$STATE" && chmod 700 "$STATE"

# Write last-run.json and send the heartbeat; sets ok.
report() {
  if [ "${#problems[@]}" -eq 0 ]; then ok=true; else ok=false; fi
  failed_json=""; for p in "${problems[@]+"${problems[@]}"}"; do failed_json="$failed_json${failed_json:+,}\"$p\""; done
  guests_json=""; for r in "${results[@]+"${results[@]}"}"; do guests_json="$guests_json${guests_json:+,}$r"; done
  body="{\"ok\":$ok,\"failed\":[$failed_json],\"guests\":[$guests_json]}"
  printf '%s\n' "$body" >"$STATE/last-run.json"
  log "ok=$ok failed=[${problems[*]+"${problems[*]}"}]"
  if [ "$NO_HEARTBEAT" != 1 ]; then
    : "${HEARTBEAT_TOKEN:?HEARTBEAT_TOKEN missing in $ENV_FILE}"
    curl -fsS --max-time 20 --retry 3 --retry-delay 10 --retry-all-errors -X POST \
      -H "Authorization: Bearer $HEARTBEAT_TOKEN" -H 'Content-Type: application/json' \
      --data "$body" "$HEARTBEAT_URL" >/dev/null || { log "heartbeat NOT recorded"; return 1; }
  fi
}

# --- cleanup state: the one throwaway guest of the current step ---------------------------
# Fails, and says so in the failed list, when the throwaway guest is or may be still there afterwards.
cur_id=""; cur_kind=""; cur_made=""; loopdev=""; mnt=""
cleanup_step() {
  if [ -n "$mnt" ]; then umount "$mnt" 2>/dev/null; rmdir "$mnt" 2>/dev/null; mnt=""; fi
  if [ -n "$loopdev" ]; then losetup -d "$loopdev" 2>/dev/null; loopdev=""; fi
  local rc=0
  if [ -n "$cur_id" ]; then
    destroy_drill "$cur_id" "$cur_kind" || rc=1
    if exists "$cur_id"; then rc=1; fi
    if [ "$rc" != 0 ]; then
      log "  drill guest $cur_id could not be deleted: it is still using disk"
      problems+=("leftover:$cur_id")
    fi
  fi
  cur_id=""; cur_kind=""; cur_made=""
  return "$rc"
}
# Destroy only our own throwaway guest: right ID range and name drill-<vmid>. 2 = it is not ours.
destroy_drill() {
  local id="$1" kind="$2" name
  [ "$id" -gt "$DRILL_ID_BASE" ] || return 1
  # A failed restore removes its own guest: nothing left to destroy. A restored one that Proxmox does
  # not show means its tools do not answer: nothing proves it is gone.
  exists "$id" || { [ -z "$cur_made" ]; return; }
  if [ "$kind" = lxc ]; then
    name="$(pct config "$id" 2>/dev/null | sed -n 's/^hostname: //p')"
    [ "$name" = "drill-$((id - DRILL_ID_BASE))" ] || { log "refusing to destroy $id (hostname '$name')"; return 2; }
    pct unmount "$id" >/dev/null 2>&1
    pct destroy "$id" --purge 1 --destroy-unreferenced-disks 1 >/dev/null
  else
    name="$(qm config "$id" 2>/dev/null | sed -n 's/^name: //p')"
    [ "$name" = "drill-$((id - DRILL_ID_BASE))" ] || { log "refusing to destroy $id (name '$name')"; return 2; }
    qm destroy "$id" --purge 1 --destroy-unreferenced-disks 1 >/dev/null
  fi
}
# Stopped half-way: no report, as before, unless something already failed or a guest stays behind.
trap 'cleanup_step; [ "${#problems[@]}" -eq 0 ] || report; exit 130' INT TERM
trap 'cleanup_step' EXIT

exists() { qm config "$1" >/dev/null 2>&1 || pct config "$1" >/dev/null 2>&1; }

# Check one ext4 block device: replay the journal on the throwaway copy, then a read-only full check.
check_fs() {
  local dev="$1" label="$2" out
  e2fsck -E journal_only -p "$dev" >/dev/null 2>&1
  if ! out="$(e2fsck -fn "$dev" 2>&1)"; then
    log "  $label: e2fsck found errors"; printf '%s\n' "$out" | tail -n 5 | sed 's/^/    /'
    return 1
  fi
  return 0
}

# Mount a restored root read-only and check hostname and extra paths.
check_root() {
  local dev="$1" want="$2" paths="$3" got p
  mnt="$(mktemp -d /run/guest-drill-mnt.XXXXXX)"
  mount -o ro "$dev" "$mnt" || { log "  cannot mount $dev"; return 1; }
  got="$(tr -d '[:space:]' <"$mnt/etc/hostname" 2>/dev/null)"
  if [ "$got" != "$want" ]; then log "  hostname '$got', expected '$want'"; return 1; fi
  if [ -n "$paths" ] && [ "$paths" != - ]; then
    while read -r p; do
      [ -n "$p" ] || continue
      [ -e "$mnt/${p#/}" ] || { log "  missing path $p"; return 1; }
    done < <(tr ',' '\n' <<<"$paths")
  fi
  umount "$mnt"; rmdir "$mnt"; mnt=""
  return 0
}

drill_one() {
  local vmid="$1" storage="$2" want="$3" paths="$4"
  local id=$((DRILL_ID_BASE + vmid)) volid kind age start vol dev fsdevs n=0 rootdev=""
  start=$(date +%s)
  # Newest archive of this guest on that storage.
  volid="$(pvesh get "/nodes/$node/storage/$storage/content" --content backup --vmid "$vmid" \
    --output-format json 2>/dev/null | python3 -c '
import json,sys
a=[x for x in json.load(sys.stdin) if x.get("volid")]
a.sort(key=lambda x:x.get("ctime",0))
print("%s %s %s"%(a[-1]["volid"],a[-1].get("ctime",0),a[-1].get("subtype","")) if a else "")')"
  if [ -z "$volid" ]; then log "$vmid: no archive on $storage"; return 1; fi
  read -r volid ctime kind <<<"$volid"
  age=$(( ($(date +%s) - ctime) / 86400 ))
  log "$vmid: $volid (${age} d old, $kind) -> $id"
  if [ "$age" -gt "$MAX_AGE_DAYS" ]; then log "  archive older than $MAX_AGE_DAYS days"; return 1; fi

  if exists "$id"; then
    log "  leftover $id from an earlier run: destroying"
    destroy_drill "$id" "$( pct config "$id" >/dev/null 2>&1 && echo lxc || echo qemu)"
    case $? in
      0) ;;
      2) return 1 ;;
      *) problems+=("leftover:$id"); return 1 ;;
    esac
  fi

  cur_id="$id"; cur_kind="$kind"
  if [ "$kind" = lxc ]; then
    # A failed container restore removes its disk but can leave its (empty) mount directory,
    # with the permissions of that run; a later restore would reuse it. rmdir only: never rm -r.
    if [ -d "/var/lib/lxc/$id" ]; then
      rmdir "/var/lib/lxc/$id/rootfs" 2>/dev/null
      rmdir "/var/lib/lxc/$id" 2>/dev/null || { log "  /var/lib/lxc/$id is left over and not empty"; return 1; }
    fi
    # --rootfs alone: mount points left out of the backup (backup=0) are not recreated.
    pct restore "$id" "$volid" --rootfs "$TARGET_STORAGE:8" --unique 1 --hostname "drill-$vmid" \
      --onboot 0 --start 0 --description "restore drill of $vmid, removed automatically" >/dev/null 2>"$STATE/restore.err" \
      || { log "  restore failed: $(tail -n 2 "$STATE/restore.err" | tr '\n' ' ')"; return 1; }
    vol="$(pct config "$id" | sed -n 's/^rootfs: \([^,]*\).*/\1/p')"
  else
    qmrestore "$volid" "$id" --storage "$TARGET_STORAGE" --unique 1 >/dev/null 2>"$STATE/restore.err" \
      || { log "  restore failed: $(tail -n 2 "$STATE/restore.err" | tr '\n' ' ')"; return 1; }
    qm set "$id" --name "drill-$vmid" --onboot 0 --description "restore drill of $vmid, removed automatically" >/dev/null
    local bootdisk; bootdisk="$(qm config "$id" | sed -n 's/^boot: order=\([^;,]*\).*/\1/p')"
    vol="$(qm config "$id" | sed -n "s/^${bootdisk:-scsi0}: \([^,]*\).*/\1/p")"
  fi
  cur_made=1
  dev="$(pvesm path "$vol" 2>/dev/null)"
  [ -n "$dev" ] && lvchange -ay "$dev" >/dev/null 2>&1
  [ -b "$dev" ] || { log "  restored disk $vol not found"; return 1; }

  if [ "$kind" = lxc ]; then
    fsdevs="$dev"; rootdev="$dev"
  else
    loopdev="$(losetup --find --show --partscan "$dev")" || { log "  losetup failed"; return 1; }
    udevadm settle
    fsdevs="$(lsblk -lnpo NAME,FSTYPE "$loopdev" | awk '$2=="ext4"{print $1}')"
  fi
  [ -n "$fsdevs" ] || { log "  no ext4 filesystem on the restored disk"; return 1; }
  local d rc=0
  for d in $fsdevs; do
    n=$((n + 1))
    check_fs "$d" "$(basename "$d")" || rc=1
    # The root is the ext4 filesystem that has /etc/hostname.
    if [ -z "$rootdev" ] && [ "$rc" = 0 ]; then
      local probe; probe="$(mktemp -d /run/guest-drill-probe.XXXXXX)"
      if mount -o ro "$d" "$probe" 2>/dev/null; then
        [ -f "$probe/etc/hostname" ] && rootdev="$d"
        umount "$probe"
      fi
      rmdir "$probe"
    fi
  done
  [ "$rc" = 0 ] || return 1
  [ -n "$rootdev" ] || { log "  no root filesystem found"; return 1; }
  check_root "$rootdev" "$want" "$paths" || return 1
  log "  OK $n filesystem(s) clean, hostname $want, $(( $(date +%s) - start )) s"
  results+=("{\"vmid\":$vmid,\"archive\":\"${volid##*/}\",\"age_days\":$age,\"filesystems\":$n,\"seconds\":$(( $(date +%s) - start ))}")
  return 0
}

# One guest per line: <vmid> <storage> <hostname> [extra paths, comma-separated]
while read -r vmid storage want paths extra; do
  [ -z "${vmid:-}" ] || [[ "$vmid" == \#* ]] && continue
  if ! [[ "$vmid" =~ ^[0-9]+$ ]] || [ -z "${want:-}" ] || [ -n "${extra:-}" ]; then
    problems+=("bad-line"); log "invalid line: $vmid $storage $want"; continue
  fi
  drill_one "$vmid" "$storage" "$want" "${paths:--}" || problems+=("guest:$vmid")
  cleanup_step
done <"$LIST"

report || exit 1
[ "$ok" = true ]
