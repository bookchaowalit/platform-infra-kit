#!/usr/bin/env bash
# Tests for host-heartbeat.sh with fake systemctl, mountpoint, df, qm, pct and curl (no root, no network).
set -u
HERE="$(cd "$(dirname "$0")" && pwd)"; SCRIPT="$HERE/host-heartbeat.sh"
T=$(mktemp -d) && [ -d "$T" ] || { echo "cannot create temp dir" >&2; exit 1; }
trap 'rm -rf "$T"' EXIT
fails=0
ok()   { echo "ok   - $1"; }
fail() { echo "FAIL - $1"; fails=$((fails + 1)); }
mk() { printf '#!/usr/bin/env bash\n%s\n' "$2" >"$T/$1"; chmod +x "$T/$1"; }
mk systemctl 'cat "$FAKE/failed" 2>/dev/null; true'
mk df 'printf "Use%%\n 40%%\n"'
mk qm  'f="$FAKE/vm.$2"; [ -f "$f" ] && echo "status: $(cat "$f")" || { echo "Configuration file does not exist" >&2; exit 2; }'
mk pct 'f="$FAKE/ct.$2"; [ -f "$f" ] && echo "status: $(cat "$f")" || { echo "Configuration file does not exist" >&2; exit 2; }'
mk pvesh 's="${2#*/storage/}"; s="${s%%/*}"; [ -f "$FAKE/store.$s" ] && cat "$FAKE/store.$s" || exit 1'
mk hostname 'echo testnode'
mk curl 'for a; do case "$a" in {*) echo "$a" >"$FAKE/body" ;; esac; done'
export FAKE=$T PATH="$T:$PATH" HOST_HEARTBEAT_ENV="$T/env"
run() { printf 'HEARTBEAT_TOKEN=t\nHEARTBEAT_JOB=host-test\nEXPECT_GUESTS="%s"\n' "$1" >"$T/env"; rm -f "$T/body"; bash "$SCRIPT" >/dev/null 2>&1; cat "$T/body"; }

echo running >"$T/vm.130"; echo running >"$T/ct.110"
[ "$(run 'vm:130 ct:110')" = '{"ok":true,"failed":[]}' ] && ok "running guests are ok" || fail "running guests ($(run 'vm:130 ct:110'))"
echo stopped >"$T/vm.130"
[ "$(run 'vm:130 ct:110')" = '{"ok":false,"failed":["guest:vm130-stopped"]}' ] && ok "stopped VM reported" || fail "stopped VM ($(run 'vm:130 ct:110'))"
[ "$(run 'ct:999')" = '{"ok":false,"failed":["guest:ct999-missing"]}' ] && ok "missing CT reported" || fail "missing CT ($(run 'ct:999'))"
[ "$(run 'lxc:1')" = '{"ok":false,"failed":["guest:bad-config"]}' ] && ok "bad entry reported" || fail "bad entry ($(run 'lxc:1'))"
[ "$(run '')" = '{"ok":true,"failed":[]}' ] && ok "no EXPECT_GUESTS checks nothing" || fail "empty ($(run ''))"
echo "foo.service loaded failed failed Foo" >"$T/failed"; echo running >"$T/vm.130"
[ "$(run 'vm:130')" = '{"ok":false,"failed":["unit:foo"]}' ] && ok "failed unit still reported" || fail "unit ($(run 'vm:130'))"

# Backup freshness (pvesh returns the storage content as JSON; /nodes/<node>/storage/<store>/content is $2, stored as store.<name>).
rm -f "$T/failed"
runb() { printf 'HEARTBEAT_TOKEN=t\nHEARTBEAT_JOB=host-test\nBACKUP_FRESH="%s"\n' "$1" >"$T/env"; rm -f "$T/body"; bash "$SCRIPT" >/dev/null 2>&1; cat "$T/body"; }
n=$(date +%s)
printf '[{"vmid":110,"ctime":%s},{"vmid":110,"ctime":%s},{"vmid":130,"ctime":%s}]' $((n-86400)) $((n-20*86400)) $((n-10*86400)) >"$T/store.bk"
[ "$(runb 'bk:110')" = '{"ok":true,"failed":[]}' ] && ok "fresh backup is ok (newest wins)" || fail "fresh ($(runb 'bk:110'))"
[ "$(runb 'bk:130')" = '{"ok":false,"failed":["backup:bk-130-10d"]}' ] && ok "stale backup reported" || fail "stale ($(runb 'bk:130'))"
[ "$(runb 'bk:110,140')" = '{"ok":false,"failed":["backup:bk-140-missing"]}' ] && ok "missing backup reported" || fail "missing ($(runb 'bk:110,140'))"
[ "$(runb 'gone:110')" = '{"ok":false,"failed":["backup:gone-unreadable"]}' ] && ok "unreadable storage reported" || fail "unreadable ($(runb 'gone:110'))"

[ "$fails" = 0 ] && echo && echo "all passed" || { echo; echo "$fails failed"; exit 1; }
