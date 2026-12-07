#!/usr/bin/env bash
# Off-site copy (3-2-1) of the homelab backups: Google Drive, encrypted with rclone crypt.
# Each source in the sources file is mirrored to <remote><name>/current. A file that changed or
# disappeared at home is moved to <remote><name>/versions/<run_id>/ instead of being lost, and
# version folders older than VERSION_KEEP_DAYS are removed (by the run_id in their name, not by
# file time: a moved file keeps its old modification time).
# Nothing here can read the data without the crypt passwords: keep them off-site too.
# Source of truth: platform-infra-kit operations/platform/offsite-backup/ (install: README.md).
set -uo pipefail

CONF="${OFFSITE_RCLONE_CONFIG:-/etc/offsite-backup/rclone.conf}"
SOURCES_FILE="${OFFSITE_SOURCES_FILE:-/etc/offsite-backup/sources}"
REMOTE="${OFFSITE_REMOTE:-gdrive-crypt:}"
STATE="${OFFSITE_STATE_DIR:-/var/lib/offsite-backup}"
VERSION_KEEP_DAYS="${VERSION_KEEP_DAYS:-35}"
BWLIMIT="${OFFSITE_BWLIMIT:-6M}"
# Full content check (rclone cryptcheck re-reads every local file): Sundays, or FULL_CHECK=1.
FULL_CHECK="${FULL_CHECK:-$([ "$(date +%u)" = 7 ] && echo 1 || echo 0)}"

run_id="$(date -u +%Y-%m-%dT%H%M%SZ)"
log() { printf '%s %s\n' "$(date -u +%Y-%m-%dT%H:%M:%SZ)" "$*"; }
rc() { rclone --config "$CONF" "$@"; }
problems=()

exec 9>"${OFFSITE_LOCK:-/run/offsite-backup.lock}"
if ! flock -n 9; then
  log "another run holds the lock"
  exit 1
fi

if [ ! -r "$CONF" ]; then
  log "cannot read rclone config $CONF"
  exit 1
fi
mkdir -p "$STATE" && chmod 700 "$STATE"

if [ ! -r "$SOURCES_FILE" ]; then
  log "cannot read sources file $SOURCES_FILE"
  exit 1
fi
# One source per line: <name> <absolute path>. Names become folder names on the remote.
mapfile -t lines < <(grep -v -e '^#' -e '^[[:space:]]*$' "$SOURCES_FILE")
[ "${#lines[@]}" -gt 0 ] || { log "sources file is empty"; exit 1; }

names=()
for line in "${lines[@]}"; do
  read -r name path extra <<<"$line"
  if ! [[ "$name" =~ ^[a-z0-9][a-z0-9-]{0,62}$ ]] || [[ "$path" != /* ]] || [ -n "${extra:-}" ]; then
    problems+=("bad-line")
    log "invalid sources line: $line"
    continue
  fi
  # A missing, linked or empty source usually means an unmounted disk or a broken job. Mirroring
  # it would move the whole off-site copy into versions/: skip it and fail the run instead.
  if [ ! -d "$path" ] || [ -L "$path" ]; then
    problems+=("missing:$name")
    log "$name: $path is not a directory"
    continue
  fi
  if [ -z "$(find "$path" -type f -print -quit 2>/dev/null)" ]; then
    problems+=("empty:$name")
    log "$name: $path has no files"
    continue
  fi
  names+=("$name")

  dest="$REMOTE$name/current"
  # *.dat / *.tmp: vzdump writes an archive under a temporary name and renames it when done.
  if ! rc sync "$path" "$dest" --backup-dir "$REMOTE$name/versions/$run_id" \
    --exclude '*.dat' --exclude '*.tmp' --exclude '*.tmp/**' \
    --bwlimit "$BWLIMIT" --transfers 4 --checkers 8 --drive-chunk-size 64M \
    --retries 3 --low-level-retries 10 --log-level NOTICE; then
    problems+=("sync:$name")
    continue
  fi
  if [ "$FULL_CHECK" = 1 ]; then
    if ! rc cryptcheck "$path" "$dest" --one-way \
      --exclude '*.dat' --exclude '*.tmp' --exclude '*.tmp/**' --checkers 8 --log-level NOTICE; then
      problems+=("check:$name")
    fi
  fi
done

# Prune old version folders only after a run where every source synced, so a broken run never
# shortens history. Folder names are run_ids (UTC), compared as text against the cutoff.
if [ "${#problems[@]}" -eq 0 ]; then
  cutoff="$(date -u -d "-$VERSION_KEEP_DAYS days" +%Y-%m-%dT%H%M%SZ)"
  for name in "${names[@]}"; do
    vlist="$(rc lsf --dirs-only "$REMOTE$name/versions" 2>/dev/null || true)"
    while IFS= read -r v; do
      v="${v%/}"
      [[ "$v" =~ ^[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{6}Z$ ]] || continue
      if [[ "$v" < "$cutoff" ]]; then
        rc purge "$REMOTE$name/versions/$v" --log-level NOTICE || problems+=("prune:$name")
      fi
    done <<<"$vlist"
  done
fi

if [ "${#problems[@]}" -eq 0 ]; then ok=true; else ok=false; fi
summary="ok=$ok run=$run_id sources=${#names[@]} full_check=$FULL_CHECK failed=[${problems[*]+"${problems[*]}"}]"
log "$summary"
printf '%s\n' "$summary" >"$STATE/last-run"
[ "$ok" = true ] && date -u +%Y-%m-%dT%H:%M:%SZ >"$STATE/last-success"
[ "$ok" = true ]
