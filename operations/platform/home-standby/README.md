# Home standby of the core services (beelink CT 160)

When Railway reaches its hard spending limit it stops everything on the account, the task service included. This
container can run the core services at home until the next billing month. It also runs, all the time, the relay of the
AI Quota desk display, which used to be a Railway service.

| | |
|---|---|
| Guest | CT 160 `beelink-me-mini-standby` (LXC, unprivileged, Docker), 2 cores, 3 GiB, 24 GiB, `onboot 1` |
| Address | `192.168.152.22`; guest firewall: nothing in except SSH from beelink. Everything comes through the Cloudflare tunnel `home-standby` |
| Always on | `relay` (`https://board.bookchaowalit.com`), `tunnel`: about 60 MiB |
| Only in a takeover | gateway, tasks, identity, knowledge, notifications, goals, decisions, and their five scheduled jobs: about 400 MiB |
| Secrets | `/etc/home-standby/` in the CT (settings, tunnel key, TLS key). Never print them |

The services stay stopped in normal times: open connections would use up the free hours of the Neon databases.

## How it fits together

- **Data.** Knowledge, notifications, goals and decisions have their database on Neon, which does not stop with Railway;
  home uses the same ones. Only the task and identity database is on Railway. Its hourly copy on Neon takes over
  through `empire-standby switch` (runbook `docs/runbooks/database-standby.md` in `platform-empire`).
- **Addresses.** Apps call `gateway.bookchaowalit.com` and fetch their short-lived tokens from
  `identity.bookchaowalit.com`. A takeover points both names at the tunnel. The issuer inside a token stays identity's
  Railway name, because the services compare it; identity accepts requests signed for either address
  (`IDENTITY_ALSO_KNOWN_AS`). Identity's name skips the Cloudflare proxy while it goes to Railway, so that identity still
  sees each caller's own address when it counts token requests. On the way back some programs may fail to get a token
  for up to five minutes, until the old DNS answer is forgotten; a token they already hold goes on. Inside the container
  the services still call each other by their Railway names: `names` (Caddy) answers on them with a certificate only
  these containers trust, so no setting differs from production except the database address.

## Use (on WSL, in this folder)

```bash
./takeover.sh status       # who serves, which database leads
./takeover.sh prepare      # newest images and settings; changes nothing in use. Do it after a release of a core service
./takeover.sh drill        # rehearse against a throw-away copy of the database, about one minute
./takeover.sh home --yes   # home takes over with what `prepare` last put there; owner's word first
./takeover.sh back --yes   # Railway serves again; owner's word first
```

Take over **before** the limit is reached: both databases answer then and nothing is lost. After Railway has stopped
use `home --yes --railway-is-down --railway-writers-are-stopped` (true once the limit stopped them; it refuses while
one still answers); what changed since the last hourly copy is then missing until someone compares.
With Railway still up, its own scheduled jobs go on beside the ones at home; stop the Railway services after the move,
which is also what saves the money. Start them again before `back`: it refuses until all six answer. Both commands can be
given again after a failure and go on from where they stopped.

### Back after an outage

After `--railway-is-down` the old database still believes it leads, and `back` refuses. Follow step 4 of "Switch, the
primary is down" in the database runbook (`compare`, then `rejoin`, then `copy`), then run `back --yes`.

## What a takeover does not cover

- The checks in `platform-uptime-worker` look at the Railway names on purpose, except the gateway and identity: during a
  takeover they report the others as down.
- The knowledge tools of `platform-mcp-remote-worker` (switched off today) know only the Railway name of that service.
- Services that are not at home (finance cells, photo, tracking, security and the rest): programs get a token, but the
  service itself is still down.
- Left out on purpose: `token-rotate`, `stripe-reconcile`, `backlog-sync`.
- Customer systems and every other Railway project stay down until the limit is lifted.
- The nightly backup of the task database (`BACKUP_URL_EMPIRE`) reads Railway and misses the days at home.
- Home internet or power: with those gone, home cannot serve.

## Make it again

`compose.yaml`, `Caddyfile`, `make-tls.sh` and `standby-ctl` go to `/opt/home-standby` in the CT.

```bash
python3 setup.py files
ssh beelink pct exec 160 -- /opt/home-standby/make-tls.sh
python3 setup.py images
secret run --from /railway:RAILWAY_API_TOKEN --from /empire-platform:EMPIRE_PG_NEON_URLS -- python3 setup.py env
secret run --from /cloudflare:CLOUDFLARE_API_TOKEN,CLOUDFLARE_ACCOUNT_ID -- python3 tunnel.py create    # once
secret run --from /cloudflare:CLOUDFLARE_API_TOKEN,CLOUDFLARE_ACCOUNT_ID -- python3 tunnel.py address railway-verify=...   # once; Railway shows the value at the domain
ssh beelink pct exec 160 -- sh -c "'cd /opt/home-standby && docker compose up -d relay tunnel'"
```

Tried on 2027-01-02: the drill read tasks and goals through the home gateway with a read-only token, and identity
gave a token at home (55 s in all). `identity.bookchaowalit.com` works on Railway since the same day. The real switch
(database and DNS) has not been done yet.
