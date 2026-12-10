#!/usr/bin/env bash
# Nightly export of the platform settings that live only at a provider, so each provider can be
# replaced if it fails or the account is lost (runs on WSL as the owner, user timer 02:10):
#
#   infisical.json.age   every secret of every environment and folder of the Infisical project
#                        (raw values: references are not expanded, imports not inlined)
#   railway.json.age     every project of the personal Railway workspace: environments, services,
#                        source repo and commit, build/deploy settings (builder, Dockerfile, cron,
#                        replicas, restart policy) and the variables of every service
#   cloudflare.json.age  DNS zones (BIND export + records), Workers (settings and bindings, cron
#                        triggers, custom domains, routes), R2 buckets (CORS, lifecycle rules)
#
# Each file is age-encrypted to the database-backup key (AGE_RECIPIENT, Infisical /db-backup), so
# it opens without Infisical: the owner's offline copy of that key, or CT 150 on beelink.
# Files go to ~/backups/platform-config/<UTC date>/ (kept 30 days here); wsl-backup (restic,
# 02:30) copies them to beelink and offsite-backup on to Google Drive.
#
# Nothing secret is printed: values go from the provider straight into age. The run fails (and
# job-heartbeat platform-config-backup alerts) when a part fails or exports far less than the
# night before (SHRINK_PCT).
# Source of truth: platform-infra-kit operations/platform/platform-config-backup/.
set -uo pipefail
umask 077

OUT=${OUT:-$HOME/backups/platform-config}
KEEP_DAYS=${KEEP_DAYS:-30}
SHRINK_PCT=${SHRINK_PCT:-80}               # fail when a count drops below this % of last night
RAILWAY_WORKSPACE=${RAILWAY_WORKSPACE:-b98db09f-4d8f-4cb5-a4cc-2340f8381662}  # personal only
CF_SKIP_BUCKETS=${CF_SKIP_BUCKETS:-nexatech-gitlab-backup}                  # company data
INFISICAL=${INFISICAL:-$HOME/.local/bin/infisical}
LINKS=${LINKS:-$HOME/.cache/platform-config-backup/railway-links}
PARTS=" ${PARTS:-infisical railway cloudflare} "   # PARTS=railway runs one part (manual checks)

log() { printf '%s %s\n' "$(date -u +%Y-%m-%dT%H:%M:%SZ)" "$*"; }
# shellcheck source=/dev/null
set -a; . "$HOME/.config/solo-empire/environment.sh"; set +a
: "${INFISICAL_PROJECT_ID:?INFISICAL_PROJECT_ID missing}"

day=$(date -u +%F)
dir="$OUT/$day"
work=$(mktemp -d)
trap 'rm -rf -- "$work"' EXIT
mkdir -p "$dir" "$LINKS"
chmod 700 "$OUT" "$dir"
failed=()
counts=()

inf() { "$INFISICAL" "$@" --projectId "$INFISICAL_PROJECT_ID" --silent; }

recipient=$(inf secrets get AGE_RECIPIENT --env dev --path /db-backup --plain 2>/dev/null)
if [[ ! "$recipient" =~ ^age1[a-z0-9]{50,}$ ]]; then
  log "FATAL cannot read AGE_RECIPIENT from Infisical /db-backup"
  exit 2
fi

# Encrypt stdin into $dir/<name>.age; a partial file never stays behind.
seal() {
  local name="$1"
  if age --encrypt --recipient "$recipient" --output "$dir/$name.age.tmp" && [ -s "$dir/$name.age.tmp" ]; then
    mv -f "$dir/$name.age.tmp" "$dir/$name.age"
  else
    rm -f "$dir/$name.age.tmp"
    return 1
  fi
}

# ---- Infisical ---------------------------------------------------------------------------------
# Walk every folder of every environment; one JSON object {env: {path: {KEY: value}}}.
infisical_export() {
  local env path sub
  local -a queue
  printf '{'
  local first_env=1
  for env in dev staging prod; do
    [ $first_env = 1 ] || printf ','
    first_env=0
    printf '%s:{' "$(jq -Rn --arg e "$env" '$e')"
    queue=(/)
    local first_path=1
    while [ "${#queue[@]}" -gt 0 ]; do
      path="${queue[0]}"
      queue=("${queue[@]:1}")
      inf export --env "$env" --path "$path" --format json --expand=false --include-imports=false \
        --secret-overriding=false >"$work/secrets.json" 2>/dev/null || return 1
      jq -e 'type == "array"' "$work/secrets.json" >/dev/null || return 1
      [ $first_path = 1 ] || printf ','
      first_path=0
      printf '%s:' "$(jq -Rn --arg p "$path" '$p')"
      jq -e '[.[] | select(.secretValueHidden == true)] | length == 0' "$work/secrets.json" >/dev/null || return 1
      jq -c 'map(select(.type != "personal") | {(.key): .value}) | add // {}' "$work/secrets.json"
      while IFS= read -r sub; do
        [ -n "$sub" ] && queue+=("${path%/}/$sub")
      done < <(inf secrets folders get --env "$env" --path "$path" -o json 2>/dev/null | jq -r '.[]?.folderName // empty')
    done
    printf '}'
  done
  printf '}\n'
}

if [[ "$PARTS" != *" infisical "* ]]; then :
elif infisical_export >"$work/infisical.json" && jq -e 'type == "object"' "$work/infisical.json" >/dev/null; then
  n=$(jq '[.[] | .[] | length] | add' "$work/infisical.json")
  f=$(jq '[.[] | length] | add' "$work/infisical.json")
  if seal infisical.json <"$work/infisical.json"; then
    counts+=("infisical_secrets=$n" "infisical_folders=$f")
    log "OK infisical: $n secrets in $f folders"
  else
    failed+=("infisical:encrypt")
  fi
else
  log "FAIL infisical: export failed"
  failed+=("infisical")
fi
rm -f "$work/infisical.json" "$work/secrets.json"

# ---- Railway -----------------------------------------------------------------------------------
# Uses the owner's Railway CLI login. Each project is linked in its own fixed folder under $LINKS,
# so the CLI's config does not grow by one entry per night.
railway_export() {
  local pid pdir env sid sname
  railway list --json >"$work/projects.json" 2>/dev/null || return 1
  jq -e 'type == "array" and length > 0' "$work/projects.json" >/dev/null || return 1
  printf '{"projects":['
  local first=1
  while IFS= read -r pid; do
    pdir="$LINKS/$pid"
    mkdir -p "$pdir"
    ( cd "$pdir" && railway link -p "$pid" -e production >/dev/null 2>&1 \
        || railway link -p "$pid" >/dev/null 2>&1 ) || return 1
    ( cd "$pdir" && railway status --json ) >"$work/status.json" 2>/dev/null || return 1
    jq -e '.id' "$work/status.json" >/dev/null || return 1
    # Variables of every service in every environment: {env: {service: {KEY: value}}}
    printf '{}' >"$work/vars.json"
    while IFS=$'\t' read -r env sid sname; do
      if ( cd "$pdir" && railway variables --json -s "$sid" -e "$env" ) >"$work/v.json" 2>/dev/null \
        && jq -e 'type == "object"' "$work/v.json" >/dev/null; then
        jq --arg e "$env" --arg s "$sname" --slurpfile v "$work/v.json" '.[$e][$s] = $v[0]' \
          "$work/vars.json" >"$work/vars.tmp" && mv "$work/vars.tmp" "$work/vars.json"
      else
        return 1
      fi
    done < <(jq -r '.environments.edges[].node as $e | $e.serviceInstances.edges[].node
                    | [$e.name, .serviceId, .serviceName] | @tsv' "$work/status.json")
    [ $first = 1 ] || printf ','
    first=0
    jq -c --slurpfile v "$work/vars.json" '{project: ., variables: $v[0]}' "$work/status.json"
  done < <(jq -r --arg w "$RAILWAY_WORKSPACE" '.[] | select((.workspaceId // .workspace.id) == $w and .deletedAt == null) | .id' "$work/projects.json")
  printf ']}\n'
}

if [[ "$PARTS" != *" railway "* ]]; then :
elif railway_export >"$work/railway.json" && jq -e '.projects | length > 0' "$work/railway.json" >/dev/null; then
  p=$(jq '.projects | length' "$work/railway.json")
  s=$(jq '[.projects[].project.services.edges | length] | add' "$work/railway.json")
  v=$(jq '[.projects[].variables[]?[]? | length] | add // 0' "$work/railway.json")
  if seal railway.json <"$work/railway.json"; then
    counts+=("railway_projects=$p" "railway_services=$s" "railway_variables=$v")
    log "OK railway: $p projects, $s services, $v variables"
  else
    failed+=("railway:encrypt")
  fi
else
  log "FAIL railway: export failed"
  failed+=("railway")
fi
rm -f "$work"/railway.json "$work"/status.json "$work"/vars.json "$work"/v.json

# ---- Cloudflare --------------------------------------------------------------------------------
cloudflare_export() {
  "$INFISICAL" run --projectId "$INFISICAL_PROJECT_ID" --silent --env dev --path /cloudflare \
    -- bash -s -- "$CF_SKIP_BUCKETS" <<'CF'
set -uo pipefail
skip="$1"
api() { curl -fsS --max-time 60 -H "Authorization: Bearer $CLOUDFLARE_API_TOKEN" "https://api.cloudflare.com/client/v4$1"; }
acct="/accounts/$CLOUDFLARE_ACCOUNT_ID"
out='{}'
add() { out=$(jq -c --argjson v "$2" "$1 = \$v" <<<"$out"); }
# A part this token may not read is recorded as {"error": ...} instead of failing the export.
# A setting that is not configured (HTTP 404, e.g. a bucket without CORS) is stored as {"none": true}.
get() {
  local body code
  body=$(curl -sS --max-time 60 -w '\n%{http_code}' -H "Authorization: Bearer $CLOUDFLARE_API_TOKEN" \
    "https://api.cloudflare.com/client/v4$1" 2>/dev/null) || body=$'\n000'
  code=${body##*$'\n'}
  body=${body%$'\n'*}
  case "$code" in
    2??) printf '%s' "$body" ;;
    404) printf '{"none":true}' ;;
    *) printf '{"success":false,"error":"%s","status":%s}' "$1" "$((10#$code))" ;;
  esac
}

zones=$(api "/zones?per_page=50") || exit 1
add '.zones' "$(jq -c '[.result[] | {id, name, status, plan: .plan.name, name_servers}]' <<<"$zones")"
for z in $(jq -r '.result[].id' <<<"$zones"); do
  add ".dns[\"$z\"].records" "$(get "/zones/$z/dns_records?per_page=5000" | jq -c '.result // .')"
  bind=$(api "/zones/$z/dns_records/export" 2>/dev/null) || bind=""
  add ".dns[\"$z\"].bind" "$(jq -Rs . <<<"$bind")"
  add ".dns[\"$z\"].settings" "$(get "/zones/$z/settings" | jq -c '.result // .')"
  add ".dns[\"$z\"].workers_routes" "$(get "/zones/$z/workers/routes" | jq -c '.result // .')"
  add ".dns[\"$z\"].rulesets" "$(get "/zones/$z/rulesets" | jq -c '.result // .')"
done
add '.registrar' "$(get "$acct/registrar/domains" | jq -c '.result // .')"
scripts=$(api "$acct/workers/scripts") || exit 1
add '.workers.scripts' "$(jq -c '[.result[] | {id, created_on, modified_on, usage_model, compatibility_date}]' <<<"$scripts")"
for w in $(jq -r '.result[].id' <<<"$scripts"); do
  add ".workers.settings[\"$w\"]" "$(get "$acct/workers/scripts/$w/settings" | jq -c '.result // .')"
  add ".workers.schedules[\"$w\"]" "$(get "$acct/workers/scripts/$w/schedules" | jq -c '.result // .')"
done
add '.workers.domains' "$(get "$acct/workers/domains" | jq -c '.result // .')"
add '.kv_namespaces' "$(get "$acct/storage/kv/namespaces?per_page=100" | jq -c '.result // .')"
buckets=$(api "$acct/r2/buckets?per_page=100") || exit 1
for b in $(jq -r '.result.buckets[].name' <<<"$buckets"); do
  [[ ",$skip," == *",$b,"* ]] && continue
  add ".r2[\"$b\"].bucket" "$(jq -c --arg b "$b" '.result.buckets[] | select(.name == $b)' <<<"$buckets")"
  add ".r2[\"$b\"].cors" "$(get "$acct/r2/buckets/$b/cors" | jq -c '.result // .')"
  add ".r2[\"$b\"].lifecycle" "$(get "$acct/r2/buckets/$b/lifecycle" | jq -c '.result // .')"
  add ".r2[\"$b\"].domains" "$(get "$acct/r2/buckets/$b/domains/custom" | jq -c '.result // .')"
done
printf '%s\n' "$out"
CF
}

if [[ "$PARTS" != *" cloudflare "* ]]; then :
elif cloudflare_export >"$work/cloudflare.json" 2>/dev/null && jq -e '.zones | length > 0' "$work/cloudflare.json" >/dev/null; then
  z=$(jq '[.dns[].records | arrays | length] | add // 0' "$work/cloudflare.json")
  w=$(jq '.workers.scripts | length' "$work/cloudflare.json")
  b=$(jq '.r2 | length' "$work/cloudflare.json")
  denied=$(jq -r '[.. | objects | select(.success == false and has("error")) | .error
    | sub("^/accounts/[^/]+"; "") | sub("^/zones/[^/]+"; "/zone")] | unique | join(" ")' "$work/cloudflare.json")
  if seal cloudflare.json <"$work/cloudflare.json"; then
    counts+=("cloudflare_dns_records=$z" "cloudflare_workers=$w" "cloudflare_buckets=$b")
    log "OK cloudflare: $z DNS records, $w Workers, $b R2 buckets; not readable with this token: ${denied:-none}"
  else
    failed+=("cloudflare:encrypt")
  fi
else
  log "FAIL cloudflare: export failed"
  failed+=("cloudflare")
fi
rm -f "$work/cloudflare.json"

# ---- Compare with last night, keep 30 days -----------------------------------------------------
prev=$(find "$OUT" -mindepth 2 -maxdepth 2 -name counts -not -path "$dir/*" 2>/dev/null | sort | tail -n 1)
for c in "${counts[@]+"${counts[@]}"}"; do
  key=${c%%=*}
  now=${c#*=}
  before=$( [ -n "$prev" ] && sed -n "s/^$key=//p" "$prev" )
  if [ -n "$before" ] && [ "$before" -gt 0 ] && [ $((now * 100)) -lt $((before * SHRINK_PCT)) ]; then
    log "FAIL $key dropped from $before to $now"
    failed+=("shrink:$key")
  fi
done
[ "$PARTS" = " infisical railway cloudflare " ] && printf '%s\n' "${counts[@]+"${counts[@]}"}" >"$dir/counts"
find "$OUT" -mindepth 1 -maxdepth 1 -type d -name '20??-??-??' -mtime +"$KEEP_DAYS" -exec rm -rf -- {} +

log "DONE failed=${#failed[@]} ${failed[*]+"${failed[*]}"}"
[ "${#failed[@]}" -eq 0 ]
