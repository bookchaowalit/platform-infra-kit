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
# Folders whose old versions are kept for fewer days, as "<name>/<folder>:<days>", separated by
# spaces. Only <name>/versions/<run_id>/<folder> is removed, for good (not into the Drive trash,
# which counts against the quota for 30 days). <name>/current is never touched.
SHORT_KEEP="${OFFSITE_SHORT_KEEP:-}"
BWLIMIT="${OFFSITE_BWLIMIT:-6M}"
# Alert (fail the run) when Google Drive is this full, or when a run takes longer than this.
DRIVE_MAX_PCT="${OFFSITE_DRIVE_MAX_PCT:-80}"
MAX_RUN_HOURS="${OFFSITE_MAX_RUN_HOURS:-16}"
# The plain (not crypt) remote whose quota is checked: the crypt remote has no quota of its own.
QUOTA_REMOTE="${OFFSITE_QUOTA_REMOTE:-gdrive:}"
# Full content check (rclone cryptcheck re-reads every local file): Sundays, or FULL_CHECK=1.
FULL_CHECK="${FULL_CHECK:-$([ "$(date +%u)" = 7 ] && echo 1 || echo 0)}"

run_id="$(date -u +%Y-%m-%dT%H%M%SZ)"
started=$(date +%s)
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

# Check every short-keep rule first: one bad rule fails the run, and then nothing is pruned.
# read -a splits on spaces and newlines without expanding wildcards.
short_rules=()
read -d '' -ra short_input <<<"$SHORT_KEEP"
for rule in ${short_input[@]+"${short_input[@]}"}; do
  if [[ "$rule" =~ ^[a-z0-9][a-z0-9-]{0,62}/[A-Za-z0-9_-]+:[1-9][0-9]{0,2}$ ]]; then
    short_rules+=("$rule")
  else
    problems+=("bad-short-keep")
    log "invalid OFFSITE_SHORT_KEEP rule: $rule"
  fi
done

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
  # --stats 24h: no progress lines, but one final "<sent> / <total>" line for the log.
  out="$STATE/sync-$name.log"
  rc sync "$path" "$dest" --backup-dir "$REMOTE$name/versions/$run_id" \
    --exclude '*.dat' --exclude '*.tmp' --exclude '*.tmp/**' \
    --bwlimit "$BWLIMIT" --transfers 4 --checkers 8 --drive-chunk-size 64M \
    --retries 3 --low-level-retries 10 --log-level NOTICE \
    --stats 24h --stats-one-line --stats-log-level NOTICE 2>&1 | tee "$out"
  sync_rc=${PIPESTATUS[0]}
  sent="$(sed -n 's/^.*NOTICE: *\([0-9.]* [KMGT]*i*B\) \/ .*$/\1/p' "$out" | tail -1)"
  rm -f "$out"
  log "$name: sent ${sent:-unknown}"
  if [ "$sync_rc" != 0 ]; then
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
# --drive-skip-shortcuts: never follow a Drive shortcut to files outside the version folder.
# Sets vlist to the folders below <name>/versions. A missing folder is an empty list; any other
# listing error is a problem and nothing is removed from that list.
list_versions() {
  local name="$1" status=0
  shift
  vlist="$(rc lsf --dirs-only --drive-skip-shortcuts "$@" "$REMOTE$name/versions")" || status=$?
  [ "$status" = 0 ] && return 0
  vlist=""
  [ "$status" = 3 ] && return 0
  problems+=("list:$name")
  return 1
}
if [ "${#problems[@]}" -eq 0 ]; then
  # Short rules first: the 35-day pass below would put the same folders in the Drive trash.
  forever=(--drive-use-trash=false --drive-skip-shortcuts --log-level NOTICE)
  for rule in ${short_rules[@]+"${short_rules[@]}"}; do
    folder="${rule#*/}" name="${rule%%/*}" days="${rule##*:}"
    folder="${folder%:*}"
    [[ " ${names[*]} " == *" $name "* ]] || continue
    cutoff="$(date -u -d "-$days days" +%Y-%m-%dT%H%M%SZ)"
    # One listing for all version folders: those already emptied do not show up again.
    list_versions "$name" -R --max-depth 2 || continue
    while IFS= read -r v; do
      [[ "$v" =~ ^([0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{6}Z)/([A-Za-z0-9_-]+)/$ ]] || continue
      v="${BASH_REMATCH[1]}"
      [ "${BASH_REMATCH[2]}" = "$folder" ] || continue
      if [[ "$v" < "$cutoff" ]]; then
        old="$REMOTE$name/versions/$v/$folder"
        # Google sometimes refuses to delete a whole folder (403 appNotAuthorizedToChild, seen
        # 2026-12-29): then file by file, which reaches only the files this client created.
        if rc purge "$old" "${forever[@]}" --retries 1 ||
          { rc delete "$old" "${forever[@]}" && rc rmdirs "$old" "${forever[@]}"; }; then
          log "$name: removed old version $v/$folder"
        else
          problems+=("prune:$name")
        fi
      fi
    done <<<"$vlist"
  done
fi

# Not after a failed short rule: this pass would put the folders it left in the Drive trash.
if [ "${#problems[@]}" -eq 0 ]; then
  cutoff="$(date -u -d "-$VERSION_KEEP_DAYS days" +%Y-%m-%dT%H%M%SZ)"
  for name in "${names[@]}"; do
    list_versions "$name" || continue
    while IFS= read -r v; do
      v="${v%/}"
      [[ "$v" =~ ^[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{6}Z$ ]] || continue
      if [[ "$v" < "$cutoff" ]]; then
        rc purge "$REMOTE$name/versions/$v" --log-level NOTICE || problems+=("prune:$name")
      fi
    done <<<"$vlist"
  done
fi

# Google Drive fill level (used of total), and how long the run took.
drive_pct=unknown
if about="$(rc about "$QUOTA_REMOTE" --json 2>/dev/null)"; then
  used="$(sed -n 's/^[[:space:]]*"used":[[:space:]]*\([0-9]*\).*/\1/p' <<<"$about")"
  total="$(sed -n 's/^[[:space:]]*"total":[[:space:]]*\([0-9]*\).*/\1/p' <<<"$about")"
  if [ -n "$used" ] && [ -n "$total" ] && [ "$total" -gt 0 ]; then
    drive_pct=$(( used * 100 / total ))
    [ "$drive_pct" -ge "$DRIVE_MAX_PCT" ] && problems+=("drive:${drive_pct}%-full")
  fi
fi
[ "$drive_pct" = unknown ] && log "could not read the Drive quota of $QUOTA_REMOTE"
minutes=$(( ($(date +%s) - started) / 60 ))
[ "$minutes" -gt $(( MAX_RUN_HOURS * 60 )) ] && problems+=("slow:${minutes}min")

if [ "${#problems[@]}" -eq 0 ]; then ok=true; else ok=false; fi
summary="ok=$ok run=$run_id sources=${#names[@]} full_check=$FULL_CHECK minutes=$minutes drive_used=${drive_pct}% failed=[${problems[*]+"${problems[*]}"}]"
log "$summary"
printf '%s\n' "$summary" >"$STATE/last-run"
[ "$ok" = true ] && date -u +%Y-%m-%dT%H:%M:%SZ >"$STATE/last-success"
[ "$ok" = true ]
