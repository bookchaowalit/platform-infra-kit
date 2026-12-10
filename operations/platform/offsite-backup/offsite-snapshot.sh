#!/usr/bin/env bash
# Point-in-time, read-only view of CT 110's file disk (mp0: /srv/files, the Time Machine share
# and the shared folder) for the off-site copy. That disk has backup=0, so vzdump skips it and
# this is its only copy away from beelink.
#
# Copying the live disk while the Mac is writing its backup would mix bands from two moments.
# Instead: take an LVM thin snapshot (instant, only grows by what changes during the run), mount
# it read-only and let offsite-backup.sh copy from there; remove it afterwards.
# Called by the offsite-backup.service drop-in (offsite-backup.service.d/ct110-snapshot.conf):
#   offsite-snapshot.sh mount     before the run
#   offsite-snapshot.sh umount    after the run, also after a failed or killed one
# If mount fails, the source folder is missing and offsite-backup.sh fails the run (mail alert);
# the other sources are still copied.
# Source of truth: platform-infra-kit operations/platform/offsite-backup/.
set -uo pipefail

VG="${OFFSITE_SNAP_VG:-pve}"
LV="${OFFSITE_SNAP_LV:-vm-110-disk-1}"
SNAP="${OFFSITE_SNAP_NAME:-offsite-snap-ct110-files}"
MNT="${OFFSITE_SNAP_MNT:-/mnt/offsite-snap/ct110-files}"

log() { printf 'offsite-snapshot: %s\n' "$*" >&2; }

snap_exists() { lvs "$VG/$SNAP" >/dev/null 2>&1; }

do_umount() {
  local rc=0
  if mountpoint -q "$MNT"; then
    umount "$MNT" || { log "cannot unmount $MNT"; rc=1; }
  fi
  if snap_exists; then
    lvremove -qq -y "$VG/$SNAP" || { log "cannot remove $VG/$SNAP"; rc=1; }
  fi
  return "$rc"
}

do_mount() {
  # A leftover from a run that was killed: clear it so the copy is from now, not from then.
  do_umount || return 1
  install -d -m 700 "$MNT"
  if ! lvs "$VG/$LV" >/dev/null 2>&1; then
    log "no volume $VG/$LV"
    return 1
  fi
  # Thin snapshot: no size needed. -K: thin snapshots are created with "skip activation" set.
  if ! lvcreate -qq -s -n "$SNAP" "$VG/$LV" >/dev/null; then
    log "cannot snapshot $VG/$LV"
    return 1
  fi
  if ! lvchange -qq -ay -K "$VG/$SNAP"; then
    log "cannot activate $VG/$SNAP"
    do_umount
    return 1
  fi
  # ro on a writable snapshot: ext4 replays its journal into the snapshot (never the origin),
  # so the view is consistent, as after a power cut.
  if ! mount -o ro "/dev/$VG/$SNAP" "$MNT"; then
    log "cannot mount /dev/$VG/$SNAP"
    do_umount
    return 1
  fi
  log "mounted $VG/$SNAP read-only at $MNT"
}

case "${1:-}" in
  mount) do_mount ;;
  umount) do_umount ;;
  *)
    echo "usage: $0 mount|umount" >&2
    exit 2
    ;;
esac
