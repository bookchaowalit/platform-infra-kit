#!/usr/bin/env bash
# Runs inside CT 150 (beelink-me-mini-pgstandby). Restores every backup that the host pushed into
# the inbox into this standby PostgreSQL, one database per backup target, and checks each one
# against the row-count manifest written at backup time.
#
# Per target <t> (database name <t>):
#   1. decrypt <dump> and <manifest> with /etc/neon-standby/age-identity;
#   2. render the archive to SQL (a damaged archive fails here, before anything changes);
#   3. restore into a fresh database <t>__new: extensions as postgres, everything else as the
#      owner role <t>_owner, so the app roles can be used as they are after a switch-over;
#   4. compare the row count of every table with the manifest;
#   5. grant the app role <t>_app (LOGIN, NOBYPASSRLS, read/write, member of the policy roles);
#   6. swap: <t> -> <t>__old, <t>__new -> <t>, drop <t>__old.
# A target that fails keeps yesterday's database untouched. Exits non-zero when any target failed.
#
# Never runs when /etc/neon-standby/promoted exists: that file means apps write here now (see the
# runbook), and a refresh would overwrite their data.
#
# Source of truth: platform-infra-kit operations/platform/neon-standby/.
# Needs lib.sh of platform-db-backup at /usr/local/lib/neon-standby/lib.sh.
set -uo pipefail
trap '' PIPE
trap '[ -n "${work:-}" ] && rm -rf -- "$work"' EXIT

CONF=/etc/neon-standby
INBOX=${INBOX:-/var/lib/neon-standby/inbox}
STATE=/var/lib/neon-standby/state
IDENTITY=$CONF/age-identity
PASSWORDS=$CONF/passwords

# shellcheck source=/dev/null
. /usr/local/lib/neon-standby/lib.sh

log() { printf '%s %s\n' "$(date -u +%Y-%m-%dT%H:%M:%SZ)" "$*"; }

if [ -e "$CONF/promoted" ]; then
  log "FATAL $CONF/promoted exists: this standby is in use, refusing to refresh it"
  exit 3
fi
[ -r "$IDENTITY" ] || { log "FATAL no age identity at $IDENTITY"; exit 2; }

# Every psql call (also the ones in lib.sh) runs as the postgres OS user over the local socket.
psql() { runuser -u postgres -- /usr/bin/psql "$@"; }
sql() { psql --no-psqlrc --quiet --set ON_ERROR_STOP=1 "$@"; }

install -d -m 700 "$STATE"
touch "$PASSWORDS" && chmod 600 "$PASSWORDS"

# Password of a login role, generated once and kept in $PASSWORDS ("role<TAB>password").
role_password() {
  local role="$1" pw
  pw="$(awk -F'\t' -v r="$role" '$1 == r {print $2}' "$PASSWORDS")"
  if [ -z "$pw" ]; then
    pw="$(od -An -N24 -tx1 /dev/urandom | tr -d ' \n')"
    printf '%s\t%s\n' "$role" "$pw" >>"$PASSWORDS"
  fi
  printf '%s' "$pw"
}

# Cluster-wide roles for target <t>: <t>_owner owns the objects, <t>_app is what an app uses.
ensure_roles() {
  local owner="$1" app="$2" opw apw
  opw="$(role_password "$owner")"
  apw="$(role_password "$app")"
  sql --dbname=postgres --set owner="$owner" --set app="$app" --set opw="$opw" --set apw="$apw" <<'SQL' >/dev/null
SELECT format('CREATE ROLE %I LOGIN NOSUPERUSER NOBYPASSRLS', :'owner')
  WHERE NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = :'owner') \gexec
SELECT format('CREATE ROLE %I LOGIN NOSUPERUSER NOBYPASSRLS', :'app')
  WHERE NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = :'app') \gexec
SELECT format('ALTER ROLE %I PASSWORD %L', :'owner', :'opw') \gexec
SELECT format('ALTER ROLE %I PASSWORD %L', :'app', :'apw') \gexec
SQL
}

drop_db() {
  sql --dbname=postgres --set db="$1" <<'SQL' >/dev/null 2>&1
SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE datname = :'db';
SELECT format('DROP DATABASE IF EXISTS %I', :'db') \gexec
SQL
}

work=""
restore_target() {
  local t="$1" dir="$INBOX/$1" dump manifest new old owner app
  dump="$(cat "$dir/dump.name")"
  manifest="$dir/manifest.tsv.age"
  new="${t}__new"
  old="${t}__old"
  owner="${t}_owner"
  app="${t}_app"
  work="$(mktemp -d /var/tmp/neon-standby.XXXXXX)"
  chmod 700 "$work"

  if ! age --decrypt --identity "$IDENTITY" --output "$work/backup" "$dir/dump.age" \
    || ! age --decrypt --identity "$IDENTITY" --output "$work/expected.tsv" "$manifest" \
    || ! valid_manifest "$work/expected.tsv"; then
    log "FAIL $t: cannot decrypt or read $dump and its manifest"
    return 1
  fi

  # Extensions (and their comments) need the superuser; everything else is created by the owner.
  pg_restore --list "$work/backup" >"$work/all.list" || { log "FAIL $t: cannot list $dump"; return 1; }
  grep -E '^[0-9]+; [0-9]+ [0-9]+ (EXTENSION|COMMENT - EXTENSION) ' "$work/all.list" >"$work/ext.list"
  grep -vE '^[0-9]+; [0-9]+ [0-9]+ (EXTENSION|COMMENT - EXTENSION) ' "$work/all.list" >"$work/rest.list"
  if ! pg_restore --no-owner --no-privileges --use-list="$work/ext.list" --file="$work/ext.sql" "$work/backup" 2>"$work/err" \
    || ! pg_restore --no-owner --no-privileges --use-list="$work/rest.list" --file="$work/rest.sql" "$work/backup" 2>>"$work/err"; then
    log "FAIL $t: $dump does not render to SQL ($(classify_dump_error "$work/err"))"
    return 1
  fi
  strip_pg_preamble_setting "$work/ext.sql" && strip_neon_column_options "$work/ext.sql"
  strip_pg_preamble_setting "$work/rest.sql" && strip_neon_column_options "$work/rest.sql"
  {
    cat "$work/ext.sql"
    printf 'SET ROLE %s;\n' "\"${owner//\"/\"\"}\""
    cat "$work/rest.sql"
  } >"$work/restore.sql"
  chown -R postgres:postgres "$work"

  ensure_roles "$owner" "$app" || { log "FAIL $t: cannot create roles"; return 1; }
  sql --dbname=postgres --set db="$new" --set owner="$owner" <<'SQL' >/dev/null 2>"$work/err" || { log "FAIL $t: cannot create $new"; return 1; }
SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE datname = :'db';
SELECT format('DROP DATABASE IF EXISTS %I', :'db') \gexec
SELECT format('CREATE DATABASE %I OWNER %I', :'db', :'owner') \gexec
SELECT format('REVOKE ALL ON DATABASE %I FROM PUBLIC', :'db') \gexec
SQL
  # Roles named by row-level security policies live outside the dump.
  ensure_policy_roles "$work/backup" "dbname=$new" "$work" >"$work/policy-roles.log" 2>>"$work/err" \
    || { log "FAIL $t: cannot create policy roles"; return 1; }

  if ! sql --dbname="$new" --single-transaction --file="$work/restore.sql" >/dev/null 2>"$work/err"; then
    log "FAIL $t: restore of $dump failed ($(classify_dump_error "$work/err")): $(grep -m1 ERROR "$work/err" | cut -c1-200)"
    drop_db "$new"
    return 1
  fi

  if ! pg_table_counts "dbname=$new" >"$work/actual.tsv" 2>>"$work/err" || ! valid_manifest "$work/actual.tsv"; then
    log "FAIL $t: cannot count the rows of $new"
    drop_db "$new"
    return 1
  fi
  if ! diff -q "$work/expected.tsv" "$work/actual.tsv" >/dev/null; then
    log "FAIL $t: row counts differ from the manifest of $dump:"
    diff "$work/expected.tsv" "$work/actual.tsv" | head -n 10
    drop_db "$new"
    return 1
  fi

  # The app role: read/write on everything the owner has and will create, no DDL, row-level
  # security applies (NOBYPASSRLS), and it is a member of every policy role of this database.
  sed -n 's/^ensured role //p' "$work/policy-roles.log" >"$work/policy-roles"
  {
    printf 'GRANT CONNECT, TEMPORARY ON DATABASE %s TO %s, %s;\n' "\"$new\"" "\"$owner\"" "\"$app\""
    printf 'SET ROLE %s;\n' "\"$owner\""
    cat <<'SQL'
SELECT format('GRANT USAGE ON SCHEMA %I TO %I', nspname, :'app')
  FROM pg_namespace WHERE nspname NOT LIKE 'pg\_%' AND nspname <> 'information_schema' \gexec
SELECT format('GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA %I TO %I', nspname, :'app')
  FROM pg_namespace WHERE nspname NOT LIKE 'pg\_%' AND nspname <> 'information_schema' AND pg_get_userbyid(nspowner) IN (:'owner', 'pg_database_owner') \gexec
SELECT format('GRANT USAGE, SELECT, UPDATE ON ALL SEQUENCES IN SCHEMA %I TO %I', nspname, :'app')
  FROM pg_namespace WHERE nspname NOT LIKE 'pg\_%' AND nspname <> 'information_schema' AND pg_get_userbyid(nspowner) IN (:'owner', 'pg_database_owner') \gexec
SELECT format('GRANT EXECUTE ON ALL FUNCTIONS IN SCHEMA %I TO %I', nspname, :'app')
  FROM pg_namespace WHERE nspname NOT LIKE 'pg\_%' AND nspname <> 'information_schema' AND pg_get_userbyid(nspowner) IN (:'owner', 'pg_database_owner') \gexec
SELECT format('ALTER DEFAULT PRIVILEGES FOR ROLE %I GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO %I', :'owner', :'app') \gexec
SELECT format('ALTER DEFAULT PRIVILEGES FOR ROLE %I GRANT USAGE, SELECT, UPDATE ON SEQUENCES TO %I', :'owner', :'app') \gexec
RESET ROLE;
SQL
    while IFS= read -r r; do
      [ -n "$r" ] && printf 'GRANT %s TO %s;\n' "\"${r//\"/\"\"}\"" "\"$app\""
    done <"$work/policy-roles"
  } >"$work/grants.sql"
  chown postgres "$work/grants.sql"
  if ! sql --dbname="$new" --set app="$app" --set owner="$owner" --file="$work/grants.sql" >/dev/null 2>"$work/err"; then
    log "FAIL $t: cannot grant $app: $(grep -m1 ERROR "$work/err" | cut -c1-200)"
    drop_db "$new"
    return 1
  fi

  # Swap in one short step. Nothing should be connected to a standby that is not promoted.
  if ! sql --dbname=postgres --set db="$t" --set new="$new" --set old="$old" <<'SQL' >/dev/null 2>"$work/err"; then
SELECT format('DROP DATABASE IF EXISTS %I', :'old') \gexec
SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE datname IN (:'db', :'new');
SELECT format('ALTER DATABASE %I RENAME TO %I', :'db', :'old') WHERE EXISTS (SELECT 1 FROM pg_database WHERE datname = :'db') \gexec
SELECT format('ALTER DATABASE %I RENAME TO %I', :'new', :'db') \gexec
SELECT format('DROP DATABASE %I', :'old') WHERE EXISTS (SELECT 1 FROM pg_database WHERE datname = :'old') \gexec
SQL
    log "FAIL $t: swap failed: $(grep -m1 ERROR "$work/err" | cut -c1-200)"
    return 1
  fi

  tables="$(wc -l <"$work/expected.tsv")"
  rows="$(awk -F'\t' '{s += $2} END {print s + 0}' "$work/expected.tsv")"
  jq -nc --arg t "$t" --arg dump "$dump" --argjson tables "$tables" --argjson rows "$rows" \
    --arg at "$(date -u +%Y-%m-%dT%H:%M:%SZ)" \
    '{target: $t, dump: $dump, tables: $tables, rows: $rows, restored_at: $at}' >"$STATE/$t.json"
  log "OK $t $dump: $tables tables, $rows rows match the manifest"
}

failed=()
passed=0
shopt -s nullglob
for dir in "$INBOX"/*/; do
  t="$(basename "$dir")"
  if [[ ! "$t" =~ ^[a-z0-9][a-z0-9-]{0,40}$ ]] || [ ! -s "$dir/dump.age" ] || [ ! -s "$dir/dump.name" ]; then
    log "FAIL ${t}: incomplete inbox entry"
    failed+=("$t")
  elif restore_target "$t"; then
    passed=$((passed + 1))
  else
    failed+=("$t")
  fi
  [ -n "$work" ] && rm -rf -- "$work"
  work=""
  rm -rf -- "$dir"
done

log "DONE passed=$passed failed=${#failed[@]} ${failed[*]+"${failed[*]}"}"
[ "${#failed[@]}" -eq 0 ]
