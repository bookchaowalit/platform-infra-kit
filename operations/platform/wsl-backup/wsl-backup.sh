#!/usr/bin/env bash
# Nightly backup of the WSL home directory to beelink (run by wsl-backup.timer), then a heartbeat
# `wsl-backup` to the uptime monitor, so a stopped or failing backup alerts on Telegram.
#
# Steps: restic backup (3 tries: the first Tailscale connection after idle can time out), forget
# (7 daily, 4 weekly, 6 monthly), and on Sundays prune + check. Every step runs even when an earlier
# one failed, and the heartbeat says which failed: {"ok":false,"failed":["backup:exit-1"]}.
# Exit code 3 from backup (snapshot made, some files unreadable) counts as ok and is reported in
# "warnings". The script exits 1 when any step failed, so systemd shows the unit as failed too.
#
# The heartbeat token comes from Infisical /monitoring inside `infisical run`. It never reaches argv
# or the output: curl reads the Authorization header from a config on stdin (printf is a builtin).
# WSL_BACKUP_DRY_HEARTBEAT=1 prints the JSON body instead of sending it (tests).
set -uo pipefail
[ -r "$HOME/.config/solo-empire/environment.sh" ] && . "$HOME/.config/solo-empire/environment.sh"
export PATH="$HOME/.local/bin:$PATH:/usr/local/bin:/usr/bin:/bin"

HOST_TAG="${WSL_BACKUP_HOST:-msi-desktop-wsl-ubuntu}"
URL="https://monitor.bookchaowalit.com/heartbeat/${WSL_BACKUP_JOB:-wsl-backup}"
RETRY_SLEEP="${WSL_BACKUP_RETRY_SLEEP:-60}"
failed=() warnings=()

# System state that lives outside $HOME (audit WSL-09, 2026-12-11): package lists, readable /etc files and the
# Windows-side WSL files, written into $HOME so restic carries them to beelink and Google Drive. Best effort.
sysdir="$HOME/backups/wsl-system"
mkdir -p "$sysdir"
apt-mark showmanual >"$sysdir/apt-manual.txt" 2>/dev/null || warnings+=("system:apt-mark")
dpkg --get-selections >"$sysdir/dpkg-selections.txt" 2>/dev/null || warnings+=("system:dpkg")
tar -czf "$sysdir/etc.tar.gz" --ignore-failed-read -C / etc 2>/dev/null; [ -s "$sysdir/etc.tar.gz" ] || warnings+=("system:etc")
for f in /mnt/c/Users/bookchaowalit/.wslconfig /mnt/c/Users/bookchaowalit/wsl-boot-setup.ps1 /mnt/c/Users/bookchaowalit/wol-fix.ps1; do
  [ -r "$f" ] && cp -p "$f" "$sysdir/" 2>/dev/null
done

backup_rc=1
for try in 1 2 3; do
  restic-beelink backup "$HOME" --one-file-system --exclude-caches \
    --exclude-file "$HOME/.config/restic/excludes.txt" --tag nightly --host "$HOST_TAG"
  backup_rc=$?
  [ "$backup_rc" = 0 ] || [ "$backup_rc" = 3 ] && break
  [ "$try" = 3 ] || sleep "$RETRY_SLEEP"
done
case "$backup_rc" in
  0) ;;
  3) warnings+=("backup:some-files-unreadable") ;;
  *) failed+=("backup:exit-$backup_rc") ;;
esac

restic-beelink forget --host "$HOST_TAG" --keep-daily 7 --keep-weekly 4 --keep-monthly 6 || failed+=("forget:exit-$?")
if [ "${WSL_BACKUP_WEEKDAY:-$(date +%u)}" = 7 ]; then
  restic-beelink prune || failed+=("prune:exit-$?")
  restic-beelink check || failed+=("check:exit-$?")
fi

json_list() { local out="" x; for x in "$@"; do out+="${out:+,}\"$x\""; done; printf '[%s]' "$out"; }
ok=true; [ "${#failed[@]}" = 0 ] || ok=false
body="{\"ok\":$ok,\"failed\":$(json_list ${failed[@]+"${failed[@]}"}),\"warnings\":$(json_list ${warnings[@]+"${warnings[@]}"})}"
echo "$(date -Is) wsl-backup: $body"

if [ "${WSL_BACKUP_DRY_HEARTBEAT:-0}" = 1 ]; then
  echo "heartbeat (dry run): $body"
elif ! command -v infisical >/dev/null 2>&1; then
  echo "$(date -Is) wsl-backup: infisical not on PATH, heartbeat not sent" >&2
else
  # Prints the HTTP status; anything but 2xx (a redirect included: none is followed) is a failure.
  code=$(timeout 60 infisical run --path /monitoring --silent -- bash -c '
    [ -n "${HEARTBEAT_TOKEN:-}" ] || { echo "no-token"; exit 0; }
    [[ "$HEARTBEAT_TOKEN" =~ ^[A-Za-z0-9._~+/=-]+$ ]] || { echo "bad-token"; exit 0; }
    printf "header = \"Authorization: Bearer %s\"\n" "$HEARTBEAT_TOKEN" |
      curl -q --config - -sS --proto =https --max-redirs 0 --max-time 15 --retry 3 --retry-all-errors \
        -o /dev/null -w "%{http_code}" -X POST "$1" -H "Content-Type: application/json" \
        -H "User-Agent: wsl-backup" -d "$2"
  ' _ "$URL" "$body" 2>/dev/null)
  case "$code" in
    2??) ;;
    *) echo "$(date -Is) wsl-backup: heartbeat NOT recorded (status ${code:-none})" >&2 ;;
  esac
fi
[ "$ok" = true ]
