#!/usr/bin/env bash
# Mail the owner about the off-site backup. Mail to root goes through
# proxmox-mail-forward -> notification matcher "system-mail" -> SMTP target "gmail".
#   offsite-backup-alert.sh failed   run by OnFailure= of offsite-backup.service
#   offsite-backup-alert.sh check    run daily by offsite-backup-check.timer:
#                                    mails only if the last good run is too old, then
#                                    exits 1 (heartbeat offsite-backup reports it)
#   offsite-backup-alert.sh test     sends a test mail
# Source of truth: platform-infra-kit operations/platform/offsite-backup/.
set -uo pipefail
STATE="${OFFSITE_STATE_DIR:-/var/lib/offsite-backup}"
MAX_AGE_HOURS="${OFFSITE_MAX_AGE_HOURS:-30}"
mode="${1:-}"
host="$(hostname)"

last_success="$(cat "$STATE/last-success" 2>/dev/null || echo never)"
last_run="$(cat "$STATE/last-run" 2>/dev/null || echo 'no run recorded')"

case "$mode" in
  failed)
    subject="[$host] off-site backup FAILED"
    intro="The nightly off-site backup to Google Drive failed." ;;
  check)
    # A run still in progress is not stale yet: the unit timeout ends a hung run, and that
    # failure mails through OnFailure=.
    [ "$(systemctl is-active offsite-backup.service)" = activating ] && exit 0
    if [ "$last_success" != never ]; then
      age=$(( ($(date +%s) - $(date -d "$last_success" +%s)) / 3600 ))
      [ "$age" -lt "$MAX_AGE_HOURS" ] && exit 0
      intro="The last good off-site backup is ${age} hours old (limit ${MAX_AGE_HOURS} h)."
    else
      intro="No off-site backup has ever completed."
    fi
    subject="[$host] off-site backup is STALE" ;;
  test)
    subject="[$host] off-site backup alert test"
    intro="Test message: off-site backup alerts reach this inbox." ;;
  *)
    echo "usage: $0 failed|check|test" >&2
    exit 2 ;;
esac

{
  printf 'To: root\nSubject: %s\n\n' "$subject"
  printf '%s\n\n' "$intro"
  printf 'Last good run (UTC): %s\nLast run: %s\nTimer: %s, next %s\n\n' "$last_success" "$last_run" \
    "$(systemctl is-enabled offsite-backup.timer 2>/dev/null)" \
    "$(systemctl show offsite-backup.timer -p NextElapseUSecRealtime --value 2>/dev/null)"
  printf 'Last log lines (journalctl -u offsite-backup.service):\n'
  journalctl -u offsite-backup.service -n 25 --no-pager -o short-iso 2>/dev/null
  printf '\nRunbook: platform-infra-kit operations/platform/offsite-backup/README.md\n'
} | /usr/sbin/sendmail -t
# check: the backup is stale, so this run fails (the unit reports it to the uptime monitor).
[ "$mode" = check ] && exit 1
exit 0
