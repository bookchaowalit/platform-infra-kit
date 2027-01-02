#!/bin/sh
# takeover.py with its keys from the secret store. Usage: takeover.sh status|prepare|home --yes|back --yes|drill
set -eu
export PATH="$HOME/.local/bin:$PATH"
cd "$(dirname "$0")"
if [ "${1:-}" = drill ]; then
  exec secret run --from /empire-platform:EMPIRE_AUTOMATION_TOKEN_REPORTING_READER,EMPIRE_PG_NEON_URLS \
    --from /posture-monitor:POSTURE_IDENTITY_PRIVATE_KEY_PEM -- python3 drill.py
fi
exec secret run --from /railway:RAILWAY_API_TOKEN --from /cloudflare:CLOUDFLARE_API_TOKEN,CLOUDFLARE_ACCOUNT_ID \
  --from /empire-platform:EMPIRE_PG_RAILWAY_URLS,EMPIRE_PG_NEON_URLS,EMPIRE_AUTOMATION_TOKEN_REPORTING_READER \
  --from /posture-monitor:POSTURE_IDENTITY_PRIVATE_KEY_PEM -- python3 takeover.py "$@"
