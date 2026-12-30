# Neon standby (beelink CT 150)

A warm standby of every Neon database, kept at home. If Neon is down or the account is lost, the
data is already restored, checked and ready to serve; nothing has to be decrypted or replayed first.

| | |
|---|---|
| Guest | CT 150 `beelink-me-mini-pgstandby` (LXC, unprivileged, Ubuntu 24.04), 2 cores, 2 GiB, 32 GiB on `local-lvm`, `onboot 1` |
| Address | `192.168.152.21:5432` (home LAN only; guest firewall: 5432 from `192.168.152.0/24`, SSH from beelink only, `ssh` service disabled) |
| Server | PostgreSQL 18 (PGDG), UTF8 / `C.UTF-8`, data checksums, pgvector |
| Source | the local copy of the backups, `/mnt/backup-vzdump/db-backups-mirror` (`db-backups-mirror.timer` 03:30) |
| Refresh | `neon-standby.timer` on beelink, 04:00 Asia/Bangkok (21:00 UTC) |
| Heartbeat | `neon-standby` (`job-heartbeat`, 26 h in platform-uptime-worker) |

Backup targets left out (`/etc/neon-standby/exclude` on beelink): `teeparinwat` (client work, work
Railway, not Neon) and `x-intel` (a Supabase schema). Everything else in
`/etc/db-backups-mirror/expected` is a Neon database.

How fresh: the nightly backup (02:00) plus the 04:00 refresh, so at most about a day behind Neon.
`knowledge` and `income-pipeline` are dumped only on some weekdays (`BACKUP_DAYS_<NAME>` in
platform-db-backup, to stay inside the Neon free-plan transfer quota), so their standby copy can
be up to 8 days old (`/etc/db-backups-mirror/fresh-hours`).

`knowledge` has two databases here. `knowledge` is the newest **full** dump, made once a month, so
it can be five weeks old. `knowledge-light` is the newest dump of either kind (at most 8 days old):
every current document, with an empty `store_versions` when that dump is a light one. To put the store back in service use
`knowledge-light` and follow "Restore a light dump" in the platform-db-backup runbook; take older
versions from `knowledge`. (Found 2026-12-31: the standby held only the documents of 2026-12-08
while every nightly run reported success.) Any other target with light dumps gets the same pair.

First run, 2026-12-10: all 43 targets restored and matched their manifests in under a minute
(largest: `empire` 41 tables / 224,724 rows, `income-pipeline` 44,429 rows, `knowledge` 8,795).

## How the refresh works

`neon-standby-refresh.sh` (beelink, root) takes, for each target, the newest daily manifest in the
mirror and the dump beside it (the same pair `restore-drill.sh` uses). A dump the standby already
holds is skipped. New ones go into the CT in one tar stream, still age-encrypted, and the CT runs
`neon-standby-restore.sh`, which for each target `<t>`:

1. decrypts the dump and manifest with `/etc/neon-standby/age-identity` (the CT is the only
   place at home with this key);
2. renders the archive to SQL with the `platform-db-backup` helpers (`lib.sh`: drop the PG17+
   preamble setting and Neon's `pg_attver` column options);
3. restores into a new database `<t>__new`: extensions as `postgres`, everything else as the
   owner role `<t>_owner`;
4. compares the row count of every table with the manifest;
5. grants the app role `<t>_app`: read/write on all tables and sequences, `EXECUTE` on functions,
   default privileges for what `<t>_owner` creates later, membership of the policy roles the dump
   names, `NOBYPASSRLS` (row-level security applies as on Neon);
6. swaps `<t>__new` in for `<t>` and drops the old copy.

A target that fails keeps yesterday's database and the run fails (alert). Results per target:
`/var/lib/neon-standby/state/<t>.json` in the CT (dump name, tables, rows, time).

Roles: `<t>_owner` (owns the objects; use it for migrations) and `<t>_app` (for the app at run
time) per database, `LOGIN` with random passwords in `/etc/neon-standby/passwords` (CT, root,
0600). `CONNECT` on each database is revoked from `PUBLIC`, so a role reaches only its own
database. `postgres` has no password and cannot log in over the network.

## Check it

```bash
ssh beelink 'systemctl list-timers neon-standby.timer; journalctl -u neon-standby -n 60 -o cat | grep -v UPID'
ssh beelink 'pct exec 150 -- sh -c "cat /var/lib/neon-standby/state/*.json"'
```

`FORCE=1 /usr/local/sbin/neon-standby-refresh` restores every target again, even unchanged ones.

## Switch over when Neon is down

The router forwards no ports (by design), so Railway cannot reach the standby at home. There are
two ways to use it.

**A. Move a service to Railway Postgres (the cloud way, for anything on Railway).**

1. Stop the nightly refresh from overwriting anything you change later:
   `ssh beelink 'pct exec 150 -- touch /etc/neon-standby/promoted'` (the refresh then fails on
   purpose every morning, so the alert reminds you to switch back).
2. In the service's Railway project add a PostgreSQL database (Railway dashboard, *New →
   Database → PostgreSQL*), and copy its public `DATABASE_PUBLIC_URL`.
3. Copy the standby database into it, from the CT (it has internet access):

   ```bash
   ssh beelink 'pct exec 150 -- bash -c "read -rs URL; runuser -u postgres -- pg_dump -Fc -d <t> \
     | pg_restore --no-owner --no-privileges --exit-on-error -d \"\$URL\""'
   # paste the Railway URL, then Enter (it is not echoed)
   ```

   Then check the row counts: `pg_table_counts` from `lib.sh` against
   `/var/lib/neon-standby/state/<t>.json`.
   The standby's client is PostgreSQL 18; a target server older than 17 rejects the
   `SET transaction_timeout` line, so for PostgreSQL 16 render to SQL first and drop that line
   (`pg_restore -f - ... | grep -v '^SET transaction_timeout' | psql "$URL"`).
4. Point the service at it: set its `DATABASE_URL` (and any `*_DATABASE_URL`) to the Railway
   reference `${{Postgres.DATABASE_URL}}`, redeploy, check `/readyz`.
5. Run the service's migrations if it applies them at start (Railway's `postgres` user owns the
   objects). Its runtime role on Neon had `NOBYPASSRLS`: on Railway the app runs as the owner, so
   row-level security does not bind it there. Accept that only for the outage.

**B. Use the standby directly (tools and jobs at home, or while Neon is briefly gone).**
Connect to `postgresql://<t>_app@192.168.152.21:5432/<t>?sslmode=require` with the password from
`/etc/neon-standby/passwords` (read it in the CT; never paste it into chat or a log). Touch
`promoted` first if anything will write.

**Back to Neon.** Dump the database that took the writes (Railway or the standby) and restore it
into a new Neon branch, check it, then point the service back and redeploy. Restoring over a
production Neon branch needs a written restore decision (platform-db-backup `docs/runbook.md`).
Then `rm /etc/neon-standby/promoted` in the CT and run `FORCE=1 neon-standby-refresh` once.

## Install (beelink, root)

```bash
pct create 150 local:vztmpl/ubuntu-24.04-standard_24.04-2_amd64.tar.zst \
  --hostname beelink-me-mini-pgstandby --cores 2 --memory 2048 --swap 512 --rootfs local-lvm:32 \
  --unprivileged 1 --features nesting=1 --onboot 1 --tags db-standby --ostype ubuntu \
  --net0 name=eth0,bridge=vmbr0,firewall=1,gw=192.168.152.1,ip=192.168.152.21/24,type=veth --nameserver 1.1.1.1
cp 150.fw /etc/pve/firewall/150.fw && pct start 150
# in the CT (pct enter 150), with LANG=C.UTF-8:
#   apt-get install -y postgresql-common ca-certificates curl jq age
#   /usr/share/postgresql-common/pgdg/apt.postgresql.org.sh -y
#   apt-get install -y postgresql-18 postgresql-18-pgvector
#   pg_dropcluster --stop 18 main && pg_createcluster 18 main --locale=C.UTF-8 --encoding=UTF8 --start -- --data-checksums
#   cp standby.conf /etc/postgresql/18/main/conf.d/
#   echo 'hostssl all all 192.168.152.0/24 scram-sha-256' >> /etc/postgresql/18/main/pg_hba.conf
#   systemctl disable --now ssh.socket ssh; systemctl restart postgresql@18-main
pct exec 150 -- install -d -m 700 /etc/neon-standby
# the age private key (Infisical /db-backup AGE_IDENTITY), piped in, never printed:
#   infisical secrets get AGE_IDENTITY --path /db-backup --plain --silent \
#     | ssh beelink 'pct exec 150 -- sh -c "umask 077; cat > /etc/neon-standby/age-identity"'
pct exec 150 -- install -d -m 755 /usr/local/lib/neon-standby
pct push 150 <platform-db-backup>/scripts/lib.sh /usr/local/lib/neon-standby/lib.sh --perms 644
pct push 150 neon-standby-restore.sh /usr/local/sbin/neon-standby-restore --perms 755
install -m 755 neon-standby-refresh.sh /usr/local/sbin/neon-standby-refresh
install -d /etc/neon-standby && cp exclude /etc/neon-standby/exclude
install -m 644 neon-standby.service neon-standby.timer /etc/systemd/system/
systemctl daemon-reload && systemctl enable --now neon-standby.timer
systemctl start neon-standby.service
```

When `platform-db-backup` changes `scripts/lib.sh`, push the new copy into the CT.

The CT is not in the vzdump jobs: it is rebuilt from the backups every day and holds the same data
as the mirror, in clear. Do not add it to the off-site copy.

## Light dumps

For targets backed up as light dumps on weekdays (`<stamp>.light.dump.age`, e.g. knowledge
without `store_versions`), the refresh restores the newest *full* dump in the mirror: the newest
full one in `daily/`, else the newest full one in `monthly/` (log line `INFO`; the one full dump
of the month stays in `daily/` only 14 days), so the standby can be weeks behind for those
targets. Only when no full dump exists in either does it restore a light one, and the log line
starts with `WARN`.
