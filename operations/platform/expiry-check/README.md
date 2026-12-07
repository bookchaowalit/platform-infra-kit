# Expiry check

Once a week (Monday 09:00 Asia/Bangkok) beelink looks up everything that can
expire and warns before it does. It reports to heartbeat `expiry-check` of
`platform-uptime-worker`: `ok:false` alerts at once, and no report for 8 days
alerts too.

| Kind | Looked up from | Warns | Today (2026-12-07) |
|---|---|---|---|
| `domain` | RDAP (IANA list; `.co` names its server) | 45 d before | bookchaowalit.com 2028-07-07, scanpop.co 2027-07-16 |
| `tls` | the live certificate on port 443 | 14 d before | auto-renewed (Cloudflare, Let's Encrypt): a warning means renewal broke |
| `tailscale` | `tailscale status --json`, untagged nodes of the owner with key expiry on | 30 d before | 12 nodes, first on 2027-05-27 |
| `manual` | a line you write in the items file | 30 d before | 2 tokens, first on 2027-02-24 |

API tokens (Cloudflare, GitHub PATs, Railway, Vercel, Infisical machine
identities) cannot be read without their secrets, so they go in the items file
as `manual` lines, with how to renew them. Add one each time you create a token
with an end date.

On 2026-12-07 every token in Infisical was checked for an end date (GitHub via the
`github-authentication-token-expiration` header, Cloudflare via `tokens/verify`, Vercel via
`user/tokens/current`; values never printed). Two personal tokens have one and are `manual` lines:
`BACKLOG_SYNC_GITHUB_TOKEN` (2027-02-24) and `CLOUDFLARE_PAGES_TOKEN` (2027-02-28). The other GitHub,
Cloudflare and personal Vercel tokens have no end date. Two Cloudflare tokens no longer verified
(`/cloudflare` `CLOUDFLARE_BILLING_API_TOKEN`, `/solo-empire` `CLOUDFLARE_API_TOKEN`); no code read
either (the live token is `/cloudflare` `CLOUDFLARE_API_TOKEN`), so on 2026-12-08 the owner had them
deleted from Infisical `dev` (restorable from the secret's version history).

The same day the rest was checked; none needs a `manual` line:

- Railway account, workspace and project tokens have no end date (the dashboard sets none).
- Neon API keys never expire; they stay valid until revoked (Neon docs, Manage API keys).
- Infisical: both machine identities (`bookchaowalit`, `token-rotate-railway`) use Universal Auth
  client secrets with TTL 0, which never expire (read from the identity API with the owner's CLI
  session; no secret printed). Their access tokens are short-lived and renewed at each login.
- Automation tokens signed by `empire-platform` are renewed by the `token-rotate` Railway cron
  (heartbeat `token-rotate`); `accounts-web` is renewed by hand with
  `platform-accounts-api/scripts/renew-web-token.sh` when `empire-monitor` warns 7 days ahead.

If you create a client secret or token with an end date later, add its `manual` line then.

## What one run does

1. Reads `/etc/expiry-check/items` (format in `items.example`).
2. Looks each item up; one failed lookup does not stop the others and counts
   as `lookup:<kind>:<target>`.
3. Logs one line per item, keeps the result in
   `/var/lib/expiry-check/last-run.json`, and posts
   `{"ok":…,"failed":["manual:github-pat-dispatch",…],"items":[…]}`.

## Install (root, on beelink)

```bash
install -m 755 expiry-check.py /usr/local/bin/
install -m 644 expiry-check.service expiry-check.timer /etc/systemd/system/
install -d -m 700 /etc/expiry-check
install -m 600 env.example /etc/expiry-check/env      # set the token
install -m 644 items.example /etc/expiry-check/items
systemctl daemon-reload && systemctl enable --now expiry-check.timer
```

Heartbeat `expiry-check` must exist in `platform-uptime-worker`
`src/targets.ts`, or the monitor answers `404 Unknown job`.

## Run by hand

```bash
systemctl start expiry-check.service; journalctl -u expiry-check.service -n 40
```

Test without a heartbeat:
`NO_HEARTBEAT=1 EXPIRY_CHECK_ITEMS=<file> EXPIRY_CHECK_STATE=/tmp/x.json python3 expiry-check.py`.

## When it warns

- `domain:…`: renew at the registrar (Cloudflare dashboard → Domain
  Registration, or GoDaddy for scanpop.co), or turn on auto-renew.
- `tls:…`: the automatic renewal is broken; check the Cloudflare SSL/TLS edge
  certificates or the Let's Encrypt client of that host.
- `tailscale:<node>`: re-authenticate that node (`tailscale up --force-reauth`
  on it), or disable key expiry for servers in the admin console.
- `manual:<name>`: renew the token as its note says, put the new secret where
  it is used, then change the date in the items file.
- `lookup:…`: the lookup itself failed (network, RDAP server); read the
  journal. One failed week is usually transient.
