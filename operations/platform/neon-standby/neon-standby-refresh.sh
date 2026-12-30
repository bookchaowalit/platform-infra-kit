#!/usr/bin/env bash
# Runs on beelink (root). Feeds the warm standby PostgreSQL in CT 150 from the local copy of the
# database backups (db-backups-mirror), then lets the CT restore and check them.
#
# For each target (the mirror's expected list, minus /etc/db-backups-mirror/retired and minus
# /etc/neon-standby/exclude): take the newest daily manifest and the dump beside it, the same
# pair restore-drill.sh picks. A dump the standby already holds is skipped, so a day without new
# backups is a no-op. Files are pushed still age-encrypted; only the CT holds the key.
# Exits non-zero when a target fails; neon-standby.service reports through job-heartbeat.
#
# Source of truth: platform-infra-kit operations/platform/neon-standby/.
set -uo pipefail
CT=${CT:-150}
MIRROR=${MIRROR:-/mnt/backup-vzdump/db-backups-mirror}
EXPECTED=${EXPECTED:-/etc/db-backups-mirror/expected}
RETIRED=${RETIRED:-/etc/db-backups-mirror/retired}
EXCLUDE=${EXCLUDE:-/etc/neon-standby/exclude}
STAGE_ROOT=${STAGE_ROOT:-/var/tmp}
FORCE=${FORCE:-0}   # FORCE=1 restores every target again, even unchanged ones
log() { printf '%s %s\n' "$(date -u +%Y-%m-%dT%H:%M:%SZ)" "$*"; }

if [ "$(pct status "$CT" 2>/dev/null)" != "status: running" ]; then
  log "FATAL CT $CT is not running"
  exit 2
fi
if pct exec "$CT" -- test -e /etc/neon-standby/promoted; then
  log "FATAL the standby is promoted (apps use it): not refreshing. See the runbook to go back"
  exit 3
fi

names() { grep -v '^#' "$1" 2>/dev/null | grep -E '^[a-z0-9][a-z0-9-]*$' || true; }
targets=$(names "$EXPECTED" | sort -u | grep -vxF -f <( (names "$RETIRED"; names "$EXCLUDE"; echo '#none') ) || true)
if [ -z "$targets" ]; then
  log "FATAL no targets"
  exit 2
fi

failed=()
pushed=0
skipped=0
# What the standby already holds: "<target> <dump name>" per line, read in one call.
have=$(pct exec "$CT" -- sh -c 'for f in /var/lib/neon-standby/state/*.json; do [ -e "$f" ] && jq -r "[.target, .dump] | join(\" \")" "$f"; done' || true)
stage=$(mktemp -d "$STAGE_ROOT/neon-standby-stage.XXXXXX")
trap 'rm -rf -- "$stage"' EXIT

# queue <database> <manifest>: stage the manifest and its dump, unless the standby holds that dump.
queue() {
  local db="$1" manifest="$2" dump name
  dump="${manifest%.manifest.tsv.age}.age"
  if [ -z "$manifest" ] || [ ! -s "$dump" ]; then
    log "FAIL $db: no daily dump with a manifest in the mirror"
    failed+=("$db")
    return
  fi
  name=$(basename "$dump")
  if [ "$FORCE" != 1 ] && grep -qxF -- "$db $name" <<<"$have"; then
    skipped=$((skipped + 1))
    return
  fi
  mkdir -m 700 "$stage/$db"
  ln -s "$dump" "$stage/$db/dump.age"
  ln -s "$manifest" "$stage/$db/manifest.tsv.age"
  printf '%s\n' "$name" >"$stage/$db/dump.name"
  pushed=$((pushed + 1))
}

for t in $targets; do
  # Light dumps (<stamp>.light.*) leave big tables out, e.g. knowledge store_versions: restore the
  # newest full dump instead, as the restore drill does (audit NEW-cloud-data-01). Only when no full
  # dump exists is the newest light one used, and the log says so.
  # A target dumped light most weeks (BACKUP_DAYS + BACKUP_SKIP_DATA, e.g. knowledge) keeps its one
  # full dump of the month in monthly/ after the 14-day daily copy expires: take that one before a
  # light one, as restore-drill.sh does, so the standby keeps every table.
  manifest=$(find "$MIRROR/daily/$t" -name '*.manifest.tsv.age' ! -name '*.light.*' 2>/dev/null | sort | tail -n 1)
  if [ -z "$manifest" ]; then
    manifest=$(find "$MIRROR/monthly/$t" -name '*.manifest.tsv.age' ! -name '*.light.*' 2>/dev/null | sort | tail -n 1)
    [ -n "$manifest" ] && log "INFO $t: newest daily dumps are light, restoring the monthly full $(basename "$manifest")"
  fi
  if [ -z "$manifest" ]; then
    manifest=$(find "$MIRROR/daily/$t" -name '*.manifest.tsv.age' 2>/dev/null | sort | tail -n 1)
    [ -n "$manifest" ] && log "WARN $t: only light dumps in the mirror, restoring $(basename "$manifest")"
  fi
  queue "$t" "$manifest"

  # The full dump of such a target can be a month old, while its light dumps are at most a week old
  # and hold every current row. Such a target has a second database, <t>-light, that always holds its
  # newest dump: a light one, or the full one in the days after that was made. It never lags behind
  # <t>, so the runbook can name one database to go back to.
  light=$(find "$MIRROR/daily/$t" -name '*.light.*manifest.tsv.age' 2>/dev/null | sort | tail -n 1)
  if [ -z "$light" ] && ! grep -q -- "^$t-light " <<<"$have"; then
    continue
  fi
  if grep -qxF -- "$t-light" <<<"$targets"; then
    log "FAIL $t: its light copy needs the name $t-light, which is a target of its own"
    failed+=("$t-light")
    continue
  fi
  newest="$manifest"
  if [ -n "$light" ] && [[ "$(basename "$light")" > "$(basename "$manifest")" ]]; then
    newest="$light"
  fi
  [ -n "$newest" ] || continue
  log "INFO $t: full copy is $(basename "$manifest" | cut -c1-10), newest rows are in $t-light ($(basename "$newest" | cut -c1-10))"
  queue "$t-light" "$newest"
done
# One stream into the CT (still encrypted); -h follows the links to the mirror files.
if [ "$pushed" -gt 0 ] && ! tar -C "$stage" -chf - . \
  | pct exec "$CT" -- sh -c 'rm -rf /var/lib/neon-standby/inbox && install -d -m 700 /var/lib/neon-standby/inbox && tar -C /var/lib/neon-standby/inbox --no-same-owner -xf -'; then
  log "FAIL could not copy the backups into CT $CT"
  exit 1
fi
log "pushed=$pushed unchanged=$skipped"

if [ "$pushed" -gt 0 ]; then
  pct exec "$CT" -- env LANG=C.UTF-8 /usr/local/sbin/neon-standby-restore || failed+=("restore")
fi
log "DONE failed=${#failed[@]} ${failed[*]+"${failed[*]}"}"
[ "${#failed[@]}" -eq 0 ]
