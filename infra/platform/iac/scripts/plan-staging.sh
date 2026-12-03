#!/usr/bin/env bash
# Safe plan-only helper for single-region staging.
# Never runs apply. provision defaults to false.
set -euo pipefail

export PATH="${XDG_BIN_HOME:-$HOME/.local/bin}:$PATH"
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
DIR="$ROOT/envs/staging/fsn1"

cd "$DIR"

if [[ "${1:-}" == "apply" ]]; then
  echo "Refusing apply from plan-staging.sh. Use explicit human-approved process." >&2
  exit 2
fi

echo "==> preflight (structural)"
bash "$ROOT/scripts/preflight-staging.sh"

echo "==> tofu fmt"
tofu fmt -recursive "$ROOT/modules" "$DIR"

echo "==> tofu init (local scaffold; provision=false only)"
# Local state is allowed ONLY for provision=false scaffold.
# provision=true must use: apply-staging.sh (backend.tf + backend.hcl remote).
# Temporarily hide backend.tf if present so scaffold stays local.
hidden_backend=backend.tf.provision-hidden
if [[ -e "$hidden_backend" || -L "$hidden_backend" ]]; then
  echo "Found $hidden_backend from another plan. Resolve it before running again." >&2
  exit 1
fi

restore_backend() {
  if [[ -e backend.tf || -L backend.tf ]]; then
    echo "backend.tf appeared during the plan. The original is still in $hidden_backend." >&2
    exit 1
  fi
  mv -- "$hidden_backend" backend.tf
}

if [[ -f backend.tf ]]; then
  mv -- backend.tf "$hidden_backend"
  trap restore_backend EXIT
  trap 'exit 130' INT
  trap 'exit 143' TERM
fi
rm -f .terraform/terraform.tfstate
tofu init -input=false -reconfigure

echo "==> tofu validate"
tofu validate

echo "==> tofu plan (provision=false)"
# Dummy token is fine when no resources are created.
export HCLOUD_TOKEN="${HCLOUD_TOKEN:-0000000000000000000000000000000000000000000000000000000000000000}"
plan_path="${TMPDIR:-/tmp}/solo-staging-fsn1.tfplan"
tofu plan -input=false -var='provision=false' -out="$plan_path"

echo "Plan written to $plan_path (not applied)."
printf 'To inspect: tofu show %q\n' "$plan_path"
echo "For provision=true: cp backend.tf.example backend.tf && scripts/apply-staging.sh plan"
