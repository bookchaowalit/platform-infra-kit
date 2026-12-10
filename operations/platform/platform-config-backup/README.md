# Platform settings backup (Infisical, Railway, Cloudflare, Vercel, Render)

The databases and R2 data already have copies at home and off-site (`platform-db-backup`,
`r2-buckets-mirror`, [neon-standby](../neon-standby/)). What only existed at the providers was the
setup around them: every secret in Infisical, how each Railway service is built and configured, and
the Cloudflare DNS, Workers and bucket settings, and the Vercel and Render projects. This job exports all of it every night, so a
provider that is down or an account that is lost can be replaced.

| File | Installed as (WSL, owner) |
|---|---|
| `platform-config-backup.sh` | `~/.local/bin/platform-config-backup` |
| `secrets-from-backup.sh` | `~/.local/bin/secrets-from-backup` (and in CT 150 when needed) |
| `platform-config-backup.service`, `.timer` | `~/.config/systemd/user/` (02:10, `Persistent=true`) |

## What it writes

`~/backups/platform-config/<UTC date>/`, kept 30 days there; `wsl-backup` (restic, 02:30) copies it
to beelink and `offsite-backup` (06:00) on to Google Drive.

| File | Content |
|---|---|
| `infisical.json.age` | `{env: {folder: {KEY: value}}}` for every folder of `dev`, `staging`, `prod`: raw values (references not expanded, imports not inlined, personal overrides left out) |
| `railway.json.age` | every project of the personal workspace (not other organizations): environments, services, source repo and deployed commit, build and deploy settings (builder, Dockerfile, cron, replicas, restart policy, region), and `{env: {service: {KEY: value}}}` variables |
| `cloudflare.json.age` | zone `bookchaowalit.com`: DNS records, BIND export, zone settings, rulesets, Worker routes; registrar data; Workers (settings and bindings, cron triggers, custom domains); KV namespaces (names); R2 buckets (CORS, lifecycle, custom domains). `nexatech-gitlab-backup` is left out (company data) |
| `vercel.json.age` | all projects of the Vercel team: settings (framework, build and install commands, root directory, Git link), project domains, env vars, plus the account's domain list. Vercel never returns the value of a `sensitive` env var (89 of 237 on 2026-12-10): those keep name, type and targets, and the value comes from the Infisical backup |
| `render.json.age` | every Render service (settings, env vars, secret files, custom domains), env groups, Postgres and Key Value instances. **Needs a Render API key** in Infisical `/render` as `RENDER_API_KEY`; until then the part logs `SKIP render` and the run still passes |
| `counts` | plain numbers only, compared with the night before |

All three are age-encrypted to the **database-backup key** (`AGE_RECIPIENT`, Infisical `/db-backup`).
Its private key opens them without Infisical: the owner's offline copy (emergency card) or CT 150
on beelink (`/etc/neon-standby/age-identity`).

First run, 2026-12-10: 451 secrets in 96 folders; 61 Railway projects, 102 services, 1,950
variables; 156 DNS records, 7 Workers, 16 buckets; 130 Vercel projects, 237 env vars. All three decrypted in CT 150 and checked.

The run fails (heartbeat `platform-config-backup`, 50 h, alerts on `ok:false`) when a part fails,
when Infisical hides a value, or when a count drops below 80 % of the night before (`SHRINK_PCT`).
`PARTS=railway platform-config-backup` runs one part by hand (it does not update `counts`).

Needs on WSL: the Infisical CLI login, the Railway CLI login (`railway whoami`), `age`, `jq`,
Node from fnm (for the Railway CLI). Tokens come from Infisical: `/cloudflare`, `/vercel`
(`VERCEL_TOKEN`, `VERCEL_TEAM_ID`), `/render` (`RENDER_API_KEY`, still to be added).

## When a provider fails

**Infisical is down (or the account is lost).** Services keep running: Railway and the Workers hold
their own copies of the variables. What stops is `infisical run` in jobs and deploys. Stand-in:

```bash
AGE_IDENTITY_FILE=<offline key file> secrets-from-backup --list            # folders and counts
AGE_IDENTITY_FILE=<offline key file> secrets-from-backup --path /monitoring -- <command>
```

or, in CT 150 (it has the key), copy the newest `infisical.json.age` in and run it there. Values
go into the command's environment only. To move to a new Infisical project (or another secrets
manager), import folder by folder from the same file; set `INFISICAL_PROJECT_ID` to the new project.

**Railway is down or the account is lost.** For each service, from `railway.json.age`: the repo
and commit to deploy, builder and Dockerfile path, cron schedule, replicas, and its variables.
Recreate the project and service (a new Railway workspace, or Render, or Docker on the homelab
fedora host), set the variables (values that were references, such as
`${{Postgres.DATABASE_URL}}`, show their resolved value: replace them with the new reference),
deploy that commit, check `/readyz`. Databases on Railway come back from `db-backups`
(`platform-db-backup`); the Neon ones do not depend on Railway.

**Vercel is down or the account is lost.** Each project's repo, framework, build settings, root
directory and domains are in `vercel.json.age`; env values come from it or, for `sensitive` ones,
from the Infisical backup. Redeploy the repo on a new Vercel team, Cloudflare Pages or Netlify,
set the env vars, then point the domain's DNS record (at Cloudflare) to the new host. No domain is
registered at Vercel, so DNS stays in our hands.

**Render is down or the account is lost.** Seven services (2026-12-10): rebuild each from its
repo, branch, build and start commands and env vars in `render.json.age` on Railway or the homelab.
`scannpop-db` (Postgres, suspended) is not in `platform-db-backup`; its data is not covered here.

**Cloudflare is down or the account is lost.**

- DNS: the zone's BIND export imports into any DNS host. The domain is registered at Cloudflare
  Registrar (expires 2028-07-07, auto-renew), so name servers can only be changed there: with the
  account lost the domain is stuck until Cloudflare support restores access. Moving the
  registration to another registrar removes that single point; that is an owner decision.
- R2: the data is at home (`db-backups-mirror`, `r2-buckets-mirror`) and on Google Drive; lifecycle
  and CORS settings are in the export. `health-raw` (since 2026-12-09) is not mirrored yet: the
  mirror's read-only token must be given that bucket first.
- Workers: code is in Git, settings, bindings, cron triggers and custom domains are in the export,
  secrets are in Infisical. The uptime monitor is itself watched from GitHub Actions
  (`platform-uptime-worker` `watchdog.yml`, Telegram directly), so its outage is still reported.

## Install

```bash
install -m 755 platform-config-backup.sh ~/.local/bin/platform-config-backup
install -m 755 secrets-from-backup.sh ~/.local/bin/secrets-from-backup
install -m 644 platform-config-backup.service platform-config-backup.timer ~/.config/systemd/user/
systemctl --user daemon-reload && systemctl --user enable --now platform-config-backup.timer
systemctl --user start platform-config-backup.service && journalctl --user -u platform-config-backup -n 10 --no-pager
```

Never decrypt a file on a machine that keeps it; check one in CT 150 and delete it afterwards.
