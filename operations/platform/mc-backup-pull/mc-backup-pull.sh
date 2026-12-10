#!/usr/bin/env bash
# mc-backup-pull.sh — copy the Minecraft world backups out of VM 130 to the backup disk on beelink, every day.
#
# VM 130 backs up its world itself (container mc-pilot-backup, itzg/mc-backup: every 6 h, keeps 7 days) into
# /home/mc/mc-pilot/backups, on the same disk as the world. This pulls those files to MC_DEST over SSH. The key
# may only read that folder: its authorized_keys line in the VM forces `rrsync -ro` (see README.md).
# offsite-backup then copies MC_DEST to Google Drive (source `mc-world` in /etc/offsite-backup/sources).
#
# Fails (exit 1) when the copy fails, when the newest backup is older than MC_MAX_AGE_HOURS (the VM's own backup
# stopped) or when it is not a whole gzip file. The unit reports every run as heartbeat `mc-world-backup`.
# Copies here are kept MC_KEEP_DAYS days (the VM keeps 7).
set -euo pipefail

MC_HOST="${MC_HOST:-mc@192.168.152.57}"
MC_KEY="${MC_KEY:-/root/.ssh/mc-backup-pull_ed25519}"
MC_DEST="${MC_DEST:-/mnt/backup-vzdump/mc-world-backups}"
MC_MAX_AGE_HOURS="${MC_MAX_AGE_HOURS:-12}"
MC_KEEP_DAYS="${MC_KEEP_DAYS:-30}"

mkdir -p "$MC_DEST"
chmod 750 "$MC_DEST"

# Server switched off on purpose (VM stopped and onboot 0, owner decision 2026-12-10): there is nothing new to
# copy, so report ok and keep every copy here (no pruning, so the last world never ages out). Starting the VM
# again with `qm set <id> --onboot 1` brings back the normal checks.
MC_VMID="${MC_VMID:-130}"
if command -v qm >/dev/null 2>&1 && qm status "$MC_VMID" 2>/dev/null | grep -qx 'status: stopped' \
   && qm config "$MC_VMID" 2>/dev/null | grep -qx 'onboot: 0'; then
  echo "mc-backup-pull: VM $MC_VMID is off on purpose; nothing to copy," \
    "$(find "$MC_DEST" -maxdepth 1 -name 'world-*.tar.gz' | wc -l) copies kept"
  exit 0
fi

# rrsync serves only the backups folder, so the remote path is relative to it. No --delete: the VM prunes
# after 7 days and this copy keeps MC_KEEP_DAYS.
rsync -a --timeout=120 --include='world-*.tar.gz' --exclude='*' \
  -e "ssh -i $MC_KEY -o BatchMode=yes -o ConnectTimeout=15 -o StrictHostKeyChecking=yes" \
  "$MC_HOST:/" "$MC_DEST/"

find "$MC_DEST" -maxdepth 1 -name 'world-*.tar.gz' -mtime "+$MC_KEEP_DAYS" -print -delete

newest=$(find "$MC_DEST" -maxdepth 1 -name 'world-*.tar.gz' -printf '%T@ %p\n' | sort -n | tail -1)
[ -n "$newest" ] || { echo "mc-backup-pull: no world backup in $MC_DEST" >&2; exit 1; }
file="${newest#* }"
age_h=$(( ($(date +%s) - ${newest%%.*}) / 3600 ))
if [ "$age_h" -ge "$MC_MAX_AGE_HOURS" ]; then
  echo "mc-backup-pull: newest backup $(basename "$file") is ${age_h} h old (limit ${MC_MAX_AGE_HOURS} h)" >&2
  exit 1
fi
gzip -t "$file" || { echo "mc-backup-pull: $(basename "$file") is not a whole gzip file" >&2; exit 1; }
echo "mc-backup-pull: ok, $(find "$MC_DEST" -maxdepth 1 -name 'world-*.tar.gz' | wc -l) copies, newest $(basename "$file") (${age_h} h old)"
