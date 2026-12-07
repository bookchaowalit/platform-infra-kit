#!/usr/bin/env bash
# Nightly copy of each host's configuration to beelink (runs on beelink as root).
# Hosts file, one per line:  <name> local
#                            <name> <user@address> [identity file]
#                            <name> push   (the host sends its own archive, e.g. the Mac)
# For each host it runs host-config-collect (locally or over SSH), checks the archive,
# stores it as <DEST>/<name>/<name>-config-<UTC time>.tar.gz and keeps KEEP_DAYS of them.
# The off-site job copies <DEST> to Google Drive (source "host-configs").
# Source of truth: platform-infra-kit operations/platform/host-config-backup/.
set -uo pipefail
umask 077
HOSTS_FILE="${HOST_CONFIG_HOSTS:-/etc/host-config-backup/hosts}"
DEST="${HOST_CONFIG_DEST:-/mnt/backup-vzdump/host-configs}"
KEEP_DAYS="${KEEP_DAYS:-30}"
COLLECT="${HOST_CONFIG_COLLECT:-/usr/local/sbin/host-config-collect}"
PUSH_INCOMING="${HOST_CONFIG_PUSH_INCOMING:-/var/lib/host-config-push/incoming}"
PUSH_MAX_AGE_HOURS="${PUSH_MAX_AGE_HOURS:-36}"
stamp="$(date -u +%Y%m%dT%H%M%SZ)"
log() { printf '%s %s\n' "$(date -u +%Y-%m-%dT%H:%M:%SZ)" "$*"; }
problems=()

[ -r "$HOSTS_FILE" ] || { log "cannot read $HOSTS_FILE"; exit 1; }
# The backup disk must be mounted: never fill the root filesystem by mistake.
if [ "$DEST" = /mnt/backup-vzdump/host-configs ] && ! mountpoint -q /mnt/backup-vzdump; then
  log "/mnt/backup-vzdump is not mounted"; exit 1
fi
mkdir -p "$DEST" && chmod 700 "$DEST"

while read -r name target identity extra; do
  [ -z "${name:-}" ] || [[ "$name" == \#* ]] && continue
  if ! [[ "$name" =~ ^[a-z0-9][a-z0-9-]{0,62}$ ]] || [ -z "${target:-}" ] || [ -n "${extra:-}" ]; then
    problems+=("bad-line"); log "invalid hosts line: $name $target"; continue
  fi
  dir="$DEST/$name"; mkdir -p "$dir"
  if [ "$target" = push ]; then
    # The host pushes its own archive (host-config-push -> host-config-receive); file it
    # here and fail if nothing new arrived within PUSH_MAX_AGE_HOURS.
    for f in "$PUSH_INCOMING"/"$name"-config-*.tar.gz; do
      [ -f "$f" ] || continue
      install -m 600 -o root -g root "$f" "$dir/" && rm -f "$f" && log "$name: received $(basename "$f")"
    done
    newest="$(find "$dir" -maxdepth 1 -name "$name-config-*.tar.gz" -mmin -$((PUSH_MAX_AGE_HOURS * 60)) | sort | tail -n 1)"
    if [ -z "$newest" ]; then
      problems+=("push:$name"); log "$name: no archive pushed in the last $PUSH_MAX_AGE_HOURS h"; continue
    fi
    find "$dir" -maxdepth 1 -name "$name-config-*.tar.gz" -mtime +"$KEEP_DAYS" ! -path "$newest" -delete
    continue
  fi
  out="$dir/$name-config-$stamp.tar.gz"
  part="$out.part"
  if [ "$target" = local ]; then
    "$COLLECT" >"$part"; rc=$?
  else
    ssh_opts=(-o BatchMode=yes -o ConnectTimeout=15 -o ServerAliveInterval=30)
    [ -n "${identity:-}" ] && ssh_opts+=(-i "$identity" -o IdentitiesOnly=yes)
    ssh "${ssh_opts[@]}" "$target" "$COLLECT" </dev/null >"$part"; rc=$?
  fi
  # A good archive: the command succeeded, gzip is intact, and it holds the host's /etc.
  # (grep without -q reads the whole list: with pipefail, an early exit would fail tar.)
  if [ "$rc" -ne 0 ] || ! gzip -t "$part" 2>/dev/null \
    || ! tar -tzf "$part" 2>/dev/null | grep -x 'etc/hostname' >/dev/null; then
    problems+=("collect:$name"); log "$name: collect failed (exit $rc)"; rm -f "$part"; continue
  fi
  mv "$part" "$out"
  log "$name: $(du -h "$out" | cut -f1) $out"
  # Prune only after a good new archive, and never the newest one.
  find "$dir" -maxdepth 1 -name "$name-config-*.tar.gz" -mtime +"$KEEP_DAYS" ! -path "$out" -delete
done <"$HOSTS_FILE"

if [ "${#problems[@]}" -eq 0 ]; then
  log "ok"; exit 0
fi
log "failed: ${problems[*]}"; exit 1
