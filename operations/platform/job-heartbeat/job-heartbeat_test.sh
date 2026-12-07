#!/usr/bin/env bash
# Tests for job-heartbeat.sh with a fake curl and a fake infisical (no network, no token shown).
set -u
HERE="$(cd "$(dirname "$0")" && pwd)"; SCRIPT="$HERE/job-heartbeat.sh"
T=$(mktemp -d) && [ -d "$T" ] || { echo "cannot create temp dir" >&2; exit 1; }
trap 'rm -rf "$T"' EXIT
fails=0
ok()   { echo "ok   - $1"; }
fail() { echo "FAIL - $1"; fails=$((fails + 1)); }
expect() { [ "$2" = "$3" ] && ok "$1" || fail "$1 (got: $2)"; }
# The fake curl records its stdin config, argv and answers 204.
cat >"$T/curl" <<'FAKE'
#!/usr/bin/env bash
cat >"$FAKE/config"; printf '%s\n' "$@" >"$FAKE/argv"; printf 204
FAKE
# The fake infisical puts a token in the environment and runs the command after "--".
cat >"$T/infisical" <<'FAKE'
#!/usr/bin/env bash
echo infisical >>"$FAKE/calls"
[ -n "${INFISICAL_PROJECT_ID:-}" ] || { echo 'no project' >&2; exit 1; }
while [ "$1" != -- ]; do shift; done; shift
HEARTBEAT_TOKEN=from-infisical exec "$@"
FAKE
chmod +x "$T/curl" "$T/infisical"
printf 'export INFISICAL_PROJECT_ID=proj-test\n' >"$T/profile"
export FAKE=$T PATH="$T:$PATH" JOB_HEARTBEAT_ENV="$T/env" JOB_HEARTBEAT_PROFILE="$T/profile"
run() { rm -f "$T/config" "$T/argv" "$T/calls"; env "$@" bash "$SCRIPT" demo-job 2>&1; echo "rc=$?"; }
body() { grep -A1 '^-d$' "$T/argv" | tail -1; }

out=$(JOB_HEARTBEAT_DRY=1 SERVICE_RESULT=success bash "$SCRIPT" demo-job)
expect "success body" "$out" 'heartbeat (dry run): demo-job {"ok":true,"failed":[]}'
out=$(JOB_HEARTBEAT_DRY=1 SERVICE_RESULT=exit-code EXIT_STATUS=1 bash "$SCRIPT" demo-job)
expect "exit code failure" "$out" 'heartbeat (dry run): demo-job {"ok":false,"failed":["run:exit-code-1"]}'
out=$(JOB_HEARTBEAT_DRY=1 SERVICE_RESULT=signal EXIT_STATUS=TERM bash "$SCRIPT" demo-job)
expect "signal failure" "$out" 'heartbeat (dry run): demo-job {"ok":false,"failed":["run:signal-term"]}'
out=$(JOB_HEARTBEAT_DRY=1 SERVICE_RESULT=timeout bash "$SCRIPT" demo-job)
expect "timeout without status" "$out" 'heartbeat (dry run): demo-job {"ok":false,"failed":["run:timeout"]}'

out=$(run SERVICE_RESULT=success)
expect "plain run exits 0" "$(tail -1 <<<"$out")" "rc=0"
out=$(run HEARTBEAT_TOKEN= SERVICE_RESULT= )
expect "no SERVICE_RESULT sends nothing" "$([ -e "$T/argv" ] && echo sent || echo none)" "none"
out=$(bash "$SCRIPT" 'Bad Job' 2>&1; echo "rc=$?")
expect "bad job name exits 0" "$(tail -1 <<<"$out")" "rc=0"

printf '# comment\nHEARTBEAT_TOKEN="from-file"\nHEARTBEAT_JOB=host-x\n' >"$T/env"
out=$(run SERVICE_RESULT=success)
expect "token from env file" "$(cat "$T/config")" 'header = "Authorization: Bearer from-file"'
expect "url" "$(grep '^https://' "$T/argv")" 'https://monitor.bookchaowalit.com/heartbeat/demo-job'
expect "posted body" "$(body)" '{"ok":true,"failed":[]}'
expect "token not in argv" "$(grep -c from-file "$T/argv")" "0"
expect "token not in output" "$(grep -c from-file <<<"$out")" "0"
expect "infisical not used" "$([ -e "$T/calls" ] && echo used || echo unused)" "unused"

rm -f "$T/env"
out=$(run SERVICE_RESULT=exit-code EXIT_STATUS=2)
expect "token from infisical" "$(cat "$T/config")" 'header = "Authorization: Bearer from-infisical"'
expect "infisical failure body" "$(body)" '{"ok":false,"failed":["run:exit-code-2"]}'
expect "sent line" "$(head -1 <<<"$out")" 'job-heartbeat demo-job: sent {"ok":false,"failed":["run:exit-code-2"]}'

out=$(run HEARTBEAT_TOKEN='bad token' SERVICE_RESULT=success)
expect "malformed token refused" "$(grep -c 'NOT recorded (status bad-token)' <<<"$out")" "1"
printf '#!/usr/bin/env bash\ncat >/dev/null; printf 500\n' >"$T/curl"
out=$(run HEARTBEAT_TOKEN=tok SERVICE_RESULT=success)
expect "server error reported, still rc 0" "$(tr '\n' ' ' <<<"$out")" 'job-heartbeat demo-job: heartbeat NOT recorded (status 500) rc=0 '

[ "$fails" = 0 ] && echo && echo "all passed" || { echo; echo "$fails failed"; exit 1; }
