# Host manual: beelink (`beelink-me-mini-pve`)

Scope: this file covers **this host only**. For the whole homelab, work from the
Mac mini (`~/.config/agents/OPERATOR.md`) and the homelab inventory in the
`platform-infra-kit` repo (`operations/platform/HOMELAB-INVENTORY.md`).

## What this host is

- Proxmox VE 9 node `beelink` in cluster `homelab` (with
  `proxmox-laptop-asus-vivobooks14`; QDevice on fedora 192.168.152.12 gives the
  third vote). Beelink ME Mini, Intel N150, 15 GiB RAM, 931 GB NVMe.
- LAN 192.168.152.10 (`vmbr0` bridged to the home LAN), Tailscale `beelink-me-mini-pve`.
- No AI tools are installed here on purpose; agents connect from the Mac.

## Guests

| ID | Name | What | Address |
|---|---|---|---|
| 110 | `beelink-me-mini-files` (LXC, unprivileged) | Samba share + Mac Time Machine (`/srv/files`, mp0 not in vzdump); guest firewall: SMB from LAN, SSH from this host only | 192.168.152.20 |
| 130 | `beelink-me-mini-minecraft` (VM) | Minecraft in Docker (`mc-pilot`, world in volume `mc-pilot_data`), published via playit. **Off** (owner decision 2026-12-10, and again 2027-01-02: nobody played for 7 days; frees 6 GiB). To play: check `free -h` first (VM 130 needs 6 GiB; VM 140 now has 4 GiB, CT 150 2 GiB and CT 160 3 GiB; stop CT 150 if memory is short), then `qm set 130 --onboot 1 && qm start 130` and add `vm:130` back to `EXPECT_GUESTS` in `/etc/host-heartbeat/env` | 192.168.152.57 |
| 140 | `beelink-me-mini-homeassistant` (VM) | Home Assistant OS, 4 GiB RAM since 2026-12-10 (was 3, always full) | 192.168.152.70 |
| 150 | `beelink-me-mini-pgstandby` (LXC, unprivileged) | Warm standby PostgreSQL 18 of the Neon databases, refreshed by `neon-standby.timer` 04:00 from `db-backups-mirror` (heartbeat `neon-standby`). Holds the age key and the data in clear: never print `/etc/neon-standby/` (age-identity, passwords). Not in vzdump on purpose. `/etc/neon-standby/promoted` in the CT means apps write there: never remove it or refresh while it exists without the owner | 192.168.152.21 |
| 160 | `beelink-me-mini-standby` (LXC, unprivileged, Docker), 3 GiB | Since 2027-01-02: relay of the AI Quota display (`board.bookchaowalit.com`, always on) and the home standby of the core Railway services (stopped until a takeover). Nothing reaches it from the LAN except SSH from this host; the rest comes through the Cloudflare tunnel. Never print `/etc/home-standby/`. A takeover changes production: owner's word first. Source: `operations/platform/home-standby/` | 192.168.152.22 |

## Storage and backups

- `local-lvm` (thin pool `pve/data`): guest disks.
- `backup-vzdump` = LV mounted at `/mnt/backup-vzdump` (240 GiB since 2026-12-26, was 160 and ran full):
  - `dump/` vzdump archives (job `weekly-guests`, Sun 03:30, 110+130+140, keep 4) — mode 750.
  - `from-s14/` NFS export for the S14 node's VM 201 and 202 backups.
  - `wsl-restic/` restic repo of the WSL home (user `wslbackup`, SFTP only, key accepted only from WSL 100.71.56.105).
- `backup-s14`: NFS from S14 (`/mnt/backup-from-beelink`), job
  `weekly-beelink-to-s14` Sun 05:00 (110+130+140 off-host copy).
- `/etc/vzdump.conf`: `tmpdir: /var/tmp` (CT 110 cannot write tmp on NFS).
- R2 mirrors on the backup disk (since 2026-12-07; were on `pve-root`):
  `db-backups-mirror.timer` 03:30 → `/mnt/backup-vzdump/db-backups-mirror`
  (age-encrypted DB dumps, no key here) and `r2-buckets-mirror.timer` 04:30 →
  `/mnt/backup-vzdump/r2-buckets-mirror`. Both units have
  `RequiresMountsFor=/mnt/backup-vzdump`. They grow ~0.3-0.5 GB/day; watch
  `df -h /mnt/backup-vzdump`. Runbook: `platform-db-backup` repo, "Second copy".
- Off-site copy: `offsite-backup.timer` 06:00 -> Google Drive (rclone `crypt`
  over remote `gdrive`, scope `drive.file`). Sources in
  `/etc/offsite-backup/sources`; result in `/var/lib/offsite-backup/last-run`.
  Never print `/etc/offsite-backup/rclone.conf` (OAuth token, crypt password).
  Source: `platform-infra-kit` `operations/platform/offsite-backup/`.
  Alerts: failure mail via `offsite-backup-alert.service`; daily stale check
  `offsite-backup-check.timer` 12:00 (limit 30 h).
- Host configs: `host-config-backup.timer` 05:30 -> `/mnt/backup-vzdump/host-configs/`
  (beelink, asus-pve, fedora; the Mac mini pushes as user `hostcfgpush`; hosts list
  `/etc/host-config-backup/hosts`). The
  archives hold secrets (shadow, host keys, `/etc/pve/priv`): never extract or
  print them outside a restore. Source: `operations/platform/host-config-backup/`.
- Infisical exports: `/var/lib/secrets-export/` (age ciphertext, owner `secretsexport`), pushed
  weekly by WSL through `/usr/local/sbin/secrets-export-receive`. Source:
  `operations/platform/secrets-export/`.
- Minecraft world: VM 130 backs up its world every 6 h (container `mc-pilot-backup`,
  keeps 7 days); `mc-backup-pull.timer` 05:00 copies those files to
  `/mnt/backup-vzdump/mc-world-backups` (kept 30 days, off-site as `mc-world`) and
  fails when the newest is 12 h old (heartbeat `mc-world-backup`). The key
  `/root/.ssh/mc-backup-pull_ed25519` can only read that folder (rrsync -ro in the VM).
  Source: `operations/platform/mc-backup-pull/`.

## Alerts

Cluster notifications: SMTP target `gmail`; matchers `homelab-alerts`
(warning+error), `package-updates`, `system-mail` (root mail). `default-matcher`
is disabled on purpose.

## Firewall

`/etc/pve/nodes/beelink/host.fw`: NFS 2049 and rpcbind 111 only from
192.168.152.11; netdata 19999 dropped (reach it over Tailscale). Host policy is
still ACCEPT (open item). SSH is key-only.

## Rules here

- Read-only by default. Ask the owner before changing guests, storage, cluster
  or firewall config, and before deleting backups.
- Never print secrets: CT 150 `/etc/neon-standby/` (age key, role passwords), `/etc/db-backups-mirror/env`, `/etc/r2-buckets-mirror/env`,
  `/etc/pve/priv/`, notification SMTP passwords.
- Long jobs: `systemd-run --unit=<name> --collect ...` so an SSH drop cannot kill them.
- Never run `pvecm` changes, `qm destroy`/`pct destroy` or `vzdump` prune by hand without the owner.
