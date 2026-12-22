#!/bin/bash
# Hands the pilot's two signing keys to podman's secret store on fedora, over stdin. Run it with:
#   secret run --from /homelab:PAPERCLIP_BETTER_AUTH_SECRET,PAPERCLIP_TOOL_SIGNING_SECRET -- bash push-keys.sh
set -euo pipefail
for name in PAPERCLIP_BETTER_AUTH_SECRET PAPERCLIP_TOOL_SIGNING_SECRET; do
  printenv "$name" | tr -d '\n' | ssh -o BatchMode=yes "${PAPERCLIP_HOST:-fedora-ts}" \
    "podman secret create --replace $(echo "$name" | tr 'A-Z_' 'a-z-') - >/dev/null"
done
