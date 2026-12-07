#!/usr/bin/env bash
# Mail the owner that a systemd unit failed (used as OnFailure=notify-failure@%n.service).
# Mail to root reaches Gmail through proxmox-mail-forward -> matcher system-mail -> target gmail.
set -uo pipefail
unit="${1:?unit name}"
host="$(hostname)"
{
  printf 'To: root\nSubject: [%s] %s FAILED\n\n' "$host" "$unit"
  printf '%s failed on %s at %s.\n\n' "$unit" "$host" "$(date '+%F %T %z')"
  systemctl status "$unit" --no-pager -n 0 2>/dev/null | head -8
  printf '\nLast log lines:\n'
  journalctl -u "$unit" -n 30 --no-pager -o short-iso 2>/dev/null
} | /usr/sbin/sendmail -t
