# Staging pre-apply evidence

Use this form to review an infrastructure revision for staging. Each run records
whether it was an offline source audit, a scaffold plan with `provision=false`,
or an owner-authorized staging plan with `provision=true`. Record the decision
against the exact revision and target used for the plan.

| Record | Value for this run |
|---|---|
| Source revision and check time (UTC) | Commit SHA, timestamp |
| Owner and reviewer | Accountable staging owner, person who reviewed the plan |
| Target and mode | Staging region, backend type, and provision flag |
| Offline audit | Exit status, pass/fail counts, evidence reference |
| Plan | Exit status, redacted add/change/destroy counts, evidence reference |
| Review | Expected changes and any unexpected replacement or removal |
| State, IAM and network | State encryption and locking check, permission changes, exposure changes |
| Cost and recovery | Owner budget decision, backup and restore drill references |
| Decision | Pending, blocked, or approved for this revision and target |

## Review procedure

1. Record the source revision and run `bash infra/platform/iac/scripts/pre-apply-audit.sh`
   from the repository root. Record the exit status and the `PASS` and `FAIL`
   counts. Address failed checks and rerun.
2. To check the scaffold, run `bash infra/platform/iac/scripts/plan-staging.sh`
   from a clean checkout with a local scaffold backend and no staging backend
   files. Inspect the generated plan with `tofu show`. Expect zero Hetzner
   servers. Record the counts and mark any provider check that remains pending.
3. For a provisioned staging review, confirm the target with the staging owner
   and follow the [staging runbook](../platform/STAGING-INFRA-RUNBOOK.md) for
   the encrypted and locked backend, preflight, and `apply-staging.sh plan`.
   Review replacement and removal, IAM, network exposure and costs with the
   owner before recording a decision.
4. Store the redacted summary in the team's approved evidence location. Keep
   plan binaries, raw state, environment files and credentials out of Git and
   shared summaries. Rerun review if the revision, target, state or IAM changes.

Keep the decision pending when only the offline or scaffold checks have passed.
Use the [state backend guide](../../infra/platform/iac/docs/STATE-BACKEND.md) and
[restore runbook](../runbooks/STAGING-DATA-BACKUP-RESTORE.md) for the referenced
checks.

## Scaffold verification on 2026-12-02 UTC

The isolated OpenTofu 1.9.1 run used the staging IaC in commit
`4a7fa20532a831e0c80df4207b5978fdc3241c28` and its committed provider lockfile.
The offline audit passed 21 checks after this evidence form was restored.
OpenTofu validation passed. With `provision=false`, the plan showed 13 local
additions, zero changes or deletions, and zero Hetzner resources.

The `estimate_within_budget` check warned that the configured estimate of
EUR 105.85 exceeds the EUR 80 limit. The staging decision remains pending
the owner's budget review and a plan against the approved staging backend.
