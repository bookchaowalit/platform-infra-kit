#!/usr/bin/env bash
# Stand-in for `infisical run` while Infisical is down: run a command with the secrets of one
# folder taken from the nightly backup (platform-config-backup's infisical.json.age).
#
#   secrets-from-backup [--env dev] --path /monitoring [--backup FILE] -- <command> [args...]
#   secrets-from-backup --list [--env dev] [--backup FILE]        # folder paths, no values
#
# The decryption key is the database-backup age key, which is not in Infisical's reach when
# Infisical is down: give its file in AGE_IDENTITY_FILE (the owner's offline copy), or run this in
# CT 150 on beelink, which holds it at /etc/neon-standby/age-identity. Values go into the
# command's environment only; nothing is printed or written to disk.
# --backup defaults to the newest ~/backups/platform-config/*/infisical.json.age.
set -euo pipefail

env=dev path="" backup="" list=0
while [ "$#" -gt 0 ]; do
  case "$1" in
    --env) env="$2"; shift 2 ;;
    --path) path="$2"; shift 2 ;;
    --backup) backup="$2"; shift 2 ;;
    --list) list=1; shift ;;
    --) shift; break ;;
    *) echo "unknown option $1" >&2; exit 2 ;;
  esac
done
identity="${AGE_IDENTITY_FILE:-/etc/neon-standby/age-identity}"
[ -r "$identity" ] || { echo "no age key: set AGE_IDENTITY_FILE" >&2; exit 2; }
if [ -z "$backup" ]; then
  backup=$(find "$HOME/backups/platform-config" -name infisical.json.age 2>/dev/null | sort | tail -n 1)
fi
[ -s "$backup" ] || { echo "no backup file found (use --backup)" >&2; exit 2; }

json=$(age --decrypt --identity "$identity" "$backup")
if [ "$list" = 1 ]; then
  jq -r --arg e "$env" '.[$e] | to_entries[] | "\(.key)\t\(.value | length) secrets"' <<<"$json"
  exit 0
fi
[ -n "$path" ] && [ "$#" -gt 0 ] || { echo "usage: $0 --path /folder -- command" >&2; exit 2; }
jq -e --arg e "$env" --arg p "$path" '.[$e][$p] | type == "object"' <<<"$json" >/dev/null \
  || { echo "no folder $path in env $env of $backup" >&2; exit 2; }
# NUL-separated KEY=value pairs, read without a subshell so the values never reach argv.
while IFS= read -r -d '' pair; do
  export "${pair?}"
done < <(jq -j --arg e "$env" --arg p "$path" '.[$e][$p] | to_entries[] | "\(.key)=\(.value)\u0000"' <<<"$json")
unset json
exec "$@"
