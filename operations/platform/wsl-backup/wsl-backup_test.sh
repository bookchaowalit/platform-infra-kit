#!/usr/bin/env bash
# Tests for wsl-backup.sh with a fake restic-beelink (no network, no restic, no heartbeat sent).
set -u
HERE="$(cd "$(dirname "$0")" && pwd)"; SCRIPT="$HERE/wsl-backup.sh"
T=$(mktemp -d) && [ -d "$T" ] || { echo "cannot create temp dir" >&2; exit 1; }
trap 'rm -rf "$T"' EXIT
fails=0
ok()   { echo "ok   - $1"; }
fail() { echo "FAIL - $1"; fails=$((fails + 1)); }
# The fake answers each restic subcommand with the next exit code listed in $FAKE/<subcommand>.
cat >"$T/restic-beelink" <<'FAKE'
#!/usr/bin/env bash
echo "$1" >>"$FAKE/calls"
f="$FAKE/$1"; [ -s "$f" ] || exit 0
rc=$(head -1 "$f"); tail -n +2 "$f" >"$f.next"; mv "$f.next" "$f"; exit "$rc"
FAKE
chmod +x "$T/restic-beelink"
export FAKE=$T PATH="$T:$PATH" HOME="$T" WSL_BACKUP_DRY_HEARTBEAT=1 WSL_BACKUP_RETRY_SLEEP=0
run() { # $1 weekday, then "<subcommand>=<codes>" pairs; prints "<exit> <body>"
  local day=$1; shift; rm -f "$T"/backup "$T"/forget "$T"/prune "$T"/check "$T"/calls
  for pair; do printf '%s\n' ${pair#*=} | tr , '\n' >"$T/${pair%%=*}"; done
  local out; out=$(WSL_BACKUP_WEEKDAY=$day bash "$SCRIPT" 2>/dev/null); local rc=$?
  echo "$rc $(sed -n 's/^heartbeat (dry run): //p' <<<"$out")"
}
expect() { [ "$2" = "$3" ] && ok "$1" || fail "$1 (got: $2)"; }

expect "clean weekday run" "$(run 3)" '0 {"ok":true,"failed":[],"warnings":[]}'
expect "no prune on a weekday" "$(tr '\n' ' ' <"$T/calls")" 'backup forget '
expect "retry then success" "$(run 3 backup=1,0)" '0 {"ok":true,"failed":[],"warnings":[]}'
expect "three failed tries" "$(run 3 backup=1,1,1)" '1 {"ok":false,"failed":["backup:exit-1"],"warnings":[]}'
expect "unreadable files is a warning" "$(run 3 backup=3)" '0 {"ok":true,"failed":[],"warnings":["backup:some-files-unreadable"]}'
expect "Sunday prune and check" "$(run 7)" '0 {"ok":true,"failed":[],"warnings":[]}'
expect "Sunday calls" "$(tr '\n' ' ' <"$T/calls")" 'backup forget prune check '
expect "check failure reported, others still run" "$(run 7 forget=1 check=1)" '1 {"ok":false,"failed":["forget:exit-1","check:exit-1"],"warnings":[]}'

[ "$fails" = 0 ] && echo && echo "all passed" || { echo; echo "$fails failed"; exit 1; }
