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
mk lvs 'cat "$FAKE/lvs.out" 2>/dev/null'
mk pvecm 'cat "$FAKE/pvecm.out"'
mk curl 'for a; do case "$a" in {*) echo "$a" >"$FAKE/body" ;; esac; done'
export FAKE=$T PATH="$T:$PATH" HOST_HEARTBEAT_ENV="$T/env"
# Host-health inputs are fakes too, so the real machine running the tests cannot change the result.
export HEARTBEAT_MEMINFO="$T/meminfo" HEARTBEAT_HWMON="$T/hw" HEARTBEAT_REBOOT_FILE="$T/reboot"
printf "MemTotal: 1000 kB\nMemAvailable: 500 kB\nSwapTotal: 0 kB\nSwapFree: 0 kB\n" >"$T/meminfo"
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

# Host health: memory, swap, temperature, thin pool, pending reboot, quorum.
runh() { printf 'HEARTBEAT_TOKEN=t\nHEARTBEAT_JOB=host-test\nHEARTBEAT_MEMINFO=%s\nHEARTBEAT_HWMON=%s\nHEARTBEAT_REBOOT_FILE=%s\n%s\n' \
  "$T/meminfo" "$T/hw" "$T/reboot" "$1" >"$T/env"; rm -f "$T/body"; bash "$SCRIPT" >/dev/null 2>&1; cat "$T/body"; }
mkdir -p "$T/hw/hwmon0"; echo k10temp >"$T/hw/hwmon0/name"; echo 60000 >"$T/hw/hwmon0/temp1_input"
printf 'MemTotal: 1000 kB\nMemAvailable: 500 kB\nSwapTotal: 100 kB\nSwapFree: 90 kB\n' >"$T/meminfo"
[ "$(runh '')" = '{"ok":true,"failed":[]}' ] && ok "healthy host is ok" || fail "healthy ($(runh ''))"
printf 'MemTotal: 1000 kB\nMemAvailable: 50 kB\nSwapTotal: 100 kB\nSwapFree: 20 kB\n' >"$T/meminfo"; echo 91000 >"$T/hw/hwmon0/temp1_input"
[ "$(runh '')" = '{"ok":false,"failed":["mem:avail-5","swap:80pct","temp:k10temp-91c"]}' ] && ok "low memory, swap and heat reported" || fail "mem/swap/temp ($(runh ''))"
printf 'MemTotal: 1000 kB\nMemAvailable: 500 kB\nSwapTotal: 0 kB\nSwapFree: 0 kB\n' >"$T/meminfo"; echo 60000 >"$T/hw/hwmon0/temp1_input"
echo "  85.10  12.00" >"$T/lvs.out"
[ "$(runh 'THIN_POOLS=pve/data')" = '{"ok":false,"failed":["thin:data-data-85"]}' ] && ok "full thin pool reported" || fail "thin ($(runh 'THIN_POOLS=pve/data'))"
rm -f "$T/lvs.out"
[ "$(runh 'THIN_POOLS=pve/data')" = '{"ok":false,"failed":["thin:data-unreadable"]}' ] && ok "unreadable thin pool reported" || fail "thin unreadable ($(runh 'THIN_POOLS=pve/data'))"
touch -d '10 days ago' "$T/reboot"
[ "$(runh '')" = '{"ok":false,"failed":["reboot:pending-10d"]}' ] && ok "old pending reboot reported" || fail "reboot ($(runh ''))"
touch "$T/reboot"
[ "$(runh '')" = '{"ok":true,"failed":[]}' ] && ok "fresh pending reboot is ok" || fail "fresh reboot ($(runh ''))"
rm -f "$T/reboot"
printf 'Flags:            Quorate Qdevice \n' >"$T/pvecm.out"
[ "$(runh 'CHECK_QUORUM=1')" = '{"ok":true,"failed":[]}' ] && ok "quorate with qdevice is ok" || fail "quorum ok ($(runh 'CHECK_QUORUM=1'))"
printf 'Flags:            Quorate \n' >"$T/pvecm.out"
[ "$(runh 'CHECK_QUORUM=1')" = '{"ok":false,"failed":["cluster:no-qdevice"]}' ] && ok "lost qdevice reported" || fail "qdevice ($(runh 'CHECK_QUORUM=1'))"

# Link speed.
mkdir -p "$T/net/nic0"; echo 1 >"$T/net/nic0/carrier"; echo 1000 >"$T/net/nic0/speed"
runl() { runh "HEARTBEAT_SYSNET=$T/net
LINK_MIN=\"$1\""; }
[ "$(runl nic0:1000)" = '{"ok":true,"failed":[]}' ] && ok "gigabit link is ok" || fail "link ok ($(runl nic0:1000))"
echo 100 >"$T/net/nic0/speed"
[ "$(runl nic0:1000)" = '{"ok":false,"failed":["link:nic0-100mbps"]}' ] && ok "slow link reported" || fail "slow link ($(runl nic0:1000))"
echo 0 >"$T/net/nic0/carrier"
[ "$(runl nic0:1000)" = '{"ok":false,"failed":["link:nic0-down"]}' ] && ok "link down reported" || fail "link down ($(runl nic0:1000))"
[ "$(runl eth9:1000)" = '{"ok":false,"failed":["link:eth9-missing"]}' ] && ok "missing interface reported" || fail "missing if ($(runl eth9:1000))"

# Votes and notify failures (fake tools).
printf '#!/bin/sh\necho "Total votes:      2"\n' >"$T/qt"; chmod +x "$T/qt"
printf '#!/bin/sh\necho "notification: could not notify via target gmail"\n' >"$T/jc"; chmod +x "$T/jc"
out="$(runh "COROSYNC_QUORUMTOOL=$T/qt
QUORUM_VOTES=3
JOURNALCTL=$T/jc
NOTIFY_CHECK=1")"
[ "$out" = '{"ok":false,"failed":["cluster:votes-2","notify:send-failed"]}' ] && ok "votes and notify reported" || fail "votes/notify ($out)"
printf '#!/bin/sh\necho "Total votes:      3"\n' >"$T/qt"; printf '#!/bin/sh\necho fine\n' >"$T/jc"
out="$(runh "COROSYNC_QUORUMTOOL=$T/qt
QUORUM_VOTES=3
JOURNALCTL=$T/jc
NOTIFY_CHECK=1")"
[ "$out" = '{"ok":true,"failed":[]}' ] && ok "full votes and clean journal are ok" || fail "votes ok ($out)"

[ "$fails" = 0 ] && echo && echo "all passed" || { echo; echo "$fails failed"; exit 1; }
