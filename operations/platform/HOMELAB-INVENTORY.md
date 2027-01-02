---
title: Homelab inventory
status: evidence
tags: [evidence, operations]
updated: 2026-12-11
---

# Homelab inventory

**Checked:** 2026-12-06
**Method:** read-only SSH inventory over Tailscale and the private LAN, plus
Proxmox `pvesh`/`qm`/`pct` queries
**Boundary:** private LAN only; no credentials, tokens, private keys, or
public addresses are stored here.

## Naming convention

Every machine and guest is named `<physical machine>-<OS or role>`, so a name
says which box it runs on and what it is. The same name is used for the
hostname, the Tailscale device name, the Proxmox guest name, and the SSH alias.
SSH aliases ending in `-lan` connect directly over the LAN; the plain name goes
over Tailscale (MagicDNS).

| Physical machine | Prefix |
|---|---|
| Beelink ME Mini (Intel N150) | `beelink-me-mini-` |
| ASUS Vivobook S14 (Ryzen 5 7535HS) | `vivobook-s14-` |
| ASUS Vivobook Flip 14 (Ryzen 7 4700U) | `vivobook-flip14-` |
| MSI desktop (MS-7D98, Core i5-14400F) | `msi-desktop-` |
| Mac mini | `mac-mini-` |

The Proxmox **node** name `proxmox-laptop-asus-vivobooks14` was kept as-is:
renaming a node in a running cluster is invasive and gives little benefit. Its
hostname alias on Tailscale is `vivobook-s14-pve`.

## Observed hardware and hosts

| Name | Operating system | CPU | RAM | Local disk | Role |
|---|---|---:|---:|---:|---|
| `beelink-me-mini-pve` (`192.168.152.10`) | Proxmox VE 9.3.1 / kernel 7.0.14-32-pve | Intel N150, 4 vCPU | 15 GiB | 931.5 GB NVMe | Proxmox node `beelink`; hosts CT 110, VM 130, and VM 140; backup target |
| `vivobook-s14-pve` (`192.168.152.11`) | Proxmox VE 9.3.1 / kernel 7.0.14-33-pve | AMD Ryzen 5 7535HS, 12 vCPU, boost off (max 3.3 GHz) | 14 GiB | 476.9 GB NVMe | Proxmox node `proxmox-laptop-asus-vivobooks14`; hosts VM 201; off-host backup target for beelink; battery charge capped at 80% (`battery-charge-limit.service`); CPU boost off since 2026-12-11 (`cpu-boost-off.service`; CI load at 3 cores still reached 86 C with boost, 65 C without; undo with `systemctl disable --now cpu-boost-off`) |
| `vivobook-flip14-fedora` (`192.168.152.12`) | Fedora Linux 45 (upgraded 2026-12-12; 43 reached end of life 2026-12-02) | AMD Ryzen 7 4700U, 8 vCPU | 15 GiB | 476.9 GB NVMe | Private container registry, local CI runners, encrypted backup target, Proxmox QDevice (`corosync-qnetd`), Paperclip pilot (`paperclip/`, loopback only) |
| `msi-desktop-win11` (`192.168.152.13` Ethernet, DHCP) | Windows 11 Pro 26H2 (build 26300) with AtlasOS | Intel Core i5-14400F, 16 logical CPU | 61 GiB | 931.5 GB NVMe | Operator/development workstation; NVIDIA GeForce RTX 3050 6 GB (used from WSL for rendering); wired at 1 Gb/s since 2026-12-09 (Wi-Fi was `192.168.152.5`); Wake-on-LAN on in Windows (MAC `34:5A:60:A2:B5:2F`) |
| `msi-desktop-wsl-ubuntu` | Ubuntu 26.04.1 LTS on WSL2 (on `msi-desktop-win11`) | shared | shared | shared | Main development shell; repositories live here |
| `mac-mini-macos` | macOS | Apple M6 | 16 GiB | — | Operator workstation; Time Machine client; never sleeps, restarts after power loss |

The former standalone Ubuntu install on the MSI desktop
(`bookchaowalit-MS-7D98`) was replaced by Windows 11 + WSL Ubuntu. The old
Windows Tailscale device `bookchaowalit` was removed.

## Proxmox guests

| ID | Name | Node | Type | Address | Purpose |
|---|---|---|---|---|---|
| 110 | `beelink-me-mini-files` | `beelink` | LXC | `192.168.152.20` | Samba file share and Time Machine target for the Mac mini |
| 130 | `beelink-me-mini-minecraft` | `beelink` | VM, 6 GiB RAM, 32 GiB disk | `192.168.152.57` (router DHCP reservation) | Minecraft server (Docker) published through playit. **Off** (`onboot 0`; since 2026-12-10, and again since 2027-01-02: nobody joined in the 7 days before): frees 6 GiB on beelink, which had been swapping. Last world `world-20261210-005301.tar.gz` in `/mnt/backup-vzdump/mc-world-backups`; `mc-backup-pull` reports ok while the VM is off on purpose. To play again: check `free -h` first (VM 130 needs 6 GiB; VM 140 now has 4 GiB, CT 150 2 GiB and CT 160 3 GiB; stop CT 150 if memory is short), then `qm set 130 --onboot 1 && qm start 130` and put `vm:130` back in `EXPECT_GUESTS` |
| 140 | `beelink-me-mini-homeassistant` | `beelink` | VM, 2 vCPU, 4 GiB RAM (3 GiB until 2026-12-10, always full), 32 GiB disk | `192.168.152.70` | Home Assistant OS (added 2026-12-09); controls the living-room Hisense VIDAA TV over LAN via the `vidaa_tv` custom integration (mutual-TLS client cert in `/config/certs/`); PS5 linked via the built-in PlayStation Network integration (added 2026-12-10, cloud, read-only: `media_player.living_room_playstation_5` shows power state and current game, plus a PS Plus sensor; no power on/off; the NPSSO token expires about every 2 months and HA asks for a new one); served on port 80 |
| 150 | `beelink-me-mini-pgstandby` | `beelink` | LXC, 2 cores, 2 GiB RAM, 32 GiB disk | `192.168.152.21` (static) | Warm standby PostgreSQL 18 for every Neon database (added 2026-12-10): restored and row-count checked each morning from `db-backups-mirror` (`neon-standby.timer` 04:00, heartbeat `neon-standby`). PostgreSQL only from the Mac (`.15`) and the Windows/WSL PC (`.13`) since 2026-12-11 (ipset `pg_clients` in `150.fw` and `/32` lines in `pg_hba.conf`; add an app host there before a switch-over), TLS + password; holds the data in clear and the age key, so it is left out of vzdump and the off-site copy. Runbook and switch-over: [neon-standby](neon-standby/) |
| 160 | `beelink-me-mini-standby` | `beelink` | LXC, 2 cores, 3 GiB RAM, 24 GiB disk | `192.168.152.22` (static) | Added 2027-01-02. Relay of the AI Quota display, always on, and the home standby of the core Railway services (gateway, tasks, identity, knowledge, notifications, goals, decisions), stopped until a takeover. Inbound only SSH from beelink (`160.fw`); public traffic comes through the Cloudflare tunnel `home-standby`. Runbook: [home-standby](home-standby/) |
| 201 | `vivobook-s14-freelance-dev` | `proxmox-laptop-asus-vivobooks14` | VM, 4 vCPU, 6 GiB RAM (8 GiB until 2026-12-10; used about 1.7), 80 GiB disk | `10.10.10.201` (NAT on `vmbr0`) | Isolated development VM for freelance client work |
| 202 | `vivobook-s14-erp-lab` | `proxmox-laptop-asus-vivobooks14` | VM, 4 vCPU, 6 GiB RAM (balloon min 3 GiB) + 4 GiB swap, 80 GiB disk | `10.10.10.202` (NAT on `vmbr0`; Mac alias `erp-lab` jumps via the host and forwards 8069) | ERP lab for study and consulting portfolio (added 2026-12-08): Odoo 19 (`:8069`, database `demo` with demo data) in Docker; ERPNext v16 was tried and deleted 2026-12-08 (owner tries ERPNext at work instead) under `~/erp-lab/`; random passwords in each `.env`; firewall group `client-dev`; demo data only; backed up by `weekly-guests-s14` (local) and `weekly-s14-to-beelink` (Sun 03:30 / 04:30, keep 4). **Off when not in use** since 2026-12-10 (`onboot 0`; `qm start 202` to study). The node has 16 GiB: stop VM 210 (CI runners) before `qm start 202`, and start 210 again after (`qm shutdown 202 && qm start 210`) |
| 210 | `vivobook-s14-ci-runner` | `proxmox-laptop-asus-vivobooks14` | VM, 6 vCPU capped at 3 cores (`cpulimit 3`, `cpuunits 50`, since 2026-12-11: CI builds at 3.4 cores heated the laptop to 87 C CPU / 85 C NVMe; undo with `qm set 210 --delete cpulimit,cpuunits`), 6 GiB RAM (balloon min 5 GiB), 80 GiB disk | `10.10.10.210` (NAT on `vmbr0`; alias `ci-s14` on the Mac and WSL jumps via the host) | GitHub Actions runners instance 2 (`ci-runner-local-2`, `local2-*`), moved from Fedora 2026-12-10 (added 2026-12-10): user `ci`, Docker from apt, firewall group `client-dev`. The job work folder `/_work` is on the VM's disk since 2026-12-28. From 2026-12-11 it was a 2 GB tmpfs to spare this node's only SSD, but it filled up ("No space left on device") and the VM still wrote about 470 GB a day; `/etc/sysctl.d/90-ci-runner.conf` now delays disk writes instead (SSD: 27 TB written, 7% wear on 2026-12-11; 32.8 TB, 9% on 2026-12-28). Not backed up: it can be rebuilt from `platform-ops-cli` `infra/ci-runner` and re-registered |
| 9000 | `tpl-ubuntu-2404-dev` | `proxmox-laptop-asus-vivobooks14` | VM template | — | Ubuntu 24.04 cloud-image template |

All running guests have `onboot=1`. Cloud-init is disabled inside VMs 130 and
201 (`/etc/cloud/cloud-init.disabled`) so a rename does not trigger a new
instance ID and regenerate SSH host keys.

**Retired guests:** VM 114 (`solo-k3s-server-01`, single-node K3s with
NetBox and demo apps), VM 101, and CT 100 no longer exist. The K3s, NetBox,
and multi-node sections of earlier revisions of this document are historical;
see git history.

## Network

| Host | Observed network design | Impact |
|---|---|---|
| `beelink-me-mini-pve` | `vmbr0` bridges directly to the private LAN; NIC currently links at 100 Mb/s (cable) | Guests get LAN addresses; backup throughput is limited by the link speed |
| `vivobook-s14-pve` | Wi-Fi `192.168.152.11/24`; `vmbr0` is an isolated `10.10.10.0/24` NAT network | VM 201 is reached through Tailscale (`vivobook-s14-freelance-dev`), not the LAN. The old port forwards in `/etc/network/interfaces` (80/443/81 to `.5`, 53/3000 to `.10`, 22201 to VM 201) pointed at guests that no longer exist and were commented out and removed on 2026-12-11; only the outbound MASQUERADE stays (backup `/root/interfaces.bak-2026-12-11`) |
| `vivobook-flip14-fedora` | Private LAN interface plus `wg0` and Docker bridges | Registry and CI runners stay LAN/Tailscale-only |

### Router

| Device | Address | Identity |
|---|---|---|
| Private-LAN gateway/router | `192.168.152.1` | ZTE F6107A |

DHCP bindings are used for guests that must keep their address (the router
limits binding names to 10 characters, e.g. `minecraft`). No router
credentials or configuration are copied into the repository.

### Tailscale

All hosts above, VM 201, and an iPhone are on the personal tailnet under the
names in this document. Server devices have key expiry disabled. The tailnet
ACL defines a host alias per device name and grants SSH only from the operator
workstations. Company devices are deliberately not on this tailnet.

### MSI desktop: WSL starts at boot without sign-in

Set up 2026-12-09, after Windows Update restarted the PC at 07:00 and WSL
stayed down until someone signed in (the older keep-alive tasks run only at
sign-in).

- Scheduled task `WSL Boot (Ubuntu)`: at startup (30 s delay), as
  `bookchaowalit` with logon type S4U ("Do not store password"), runs
  `conhost.exe --headless wsl.exe -d Ubuntu --exec /bin/sleep infinity`;
  no time limit, restarts every minute if it stops. `sshd` and `tailscaled`
  start inside WSL through systemd (`/etc/wsl.conf`: `systemd=true`).
- Tailscale on Windows runs in Unattended Mode (`tailscale set --unattended`,
  `ForceDaemon: true`), so `msi-desktop-win11` stays on the tailnet without a
  signed-in user.
- The older sign-in tasks `WSL Keepalive (Ubuntu)` and
  `WSL Keep-Alive (Claude Remote Control)` are still there; they do the same
  once someone signs in.
- Windows auto sign-in is off (`AutoAdminLogon=0`) on purpose: no password is
  stored on the PC. Sleep and hibernate on AC are set to never (Atlas power
  plan). Windows Update active hours are 09:00-02:00.
- Tested 2026-12-09: restart with nobody signed in; WSL answered SSH about
  1 min after Windows booted.
- Setup script and log: `C:\Users\bookchaowalit\wsl-boot-setup.ps1` and
  `wsl-boot-setup.log`. To undo: delete the task in Task Scheduler and run
  `tailscale set --unattended=false` as administrator.

### MSI desktop: Wake-on-LAN

Works since 2026-12-09 (tested: shut down, woken from the Mac mini, WSL
answered SSH about 1 min 20 s later, nobody signed in).

- On the Mac mini: `wake-msi` (`~/.local/bin/wake-msi`, not in a repository)
  sends the magic packet to MAC `34:5A:60:A2:B5:2F`, then waits up to 5 min
  for `ssh wsl`; `wake-msi --no-wait` only sends. The Mac mini is on Wi-Fi,
  so it also sends the packet from beelink (wired). It works only from the
  home LAN: a powered-off PC is not on Tailscale.
- BIOS: Wake Up Event Setup set to BIOS with Resume By PCI-E Device on
  (this was the missing piece). The network card keeps standby power when
  the PC is off (its link light stays on).
- Windows: Realtek driver has Wake on Magic Packet and Shutdown Wake-On-Lan
  on; in Device Manager the card may turn off and may wake the computer
  (set 2026-12-09 with `C:\Users\bookchaowalit\wol-fix.ps1`, log
  `wol-fix.log`). Fast Startup is off.

## Access and hardening

- Cluster-wide root `authorized_keys` (`/etc/pve/priv/authorized_keys`) holds
  only the two node keys and the operator keys of the Mac mini and WSL.
- Proxmox users: `root@pam` only. `monitor@pve` (read-only `PVEAuditor`, meant for EmpireMonitor) was
  deleted 2026-12-11: it had no password and no API token, so nothing used it (backup
  `/root/user.cfg.bak-2026-12-11` on beelink). To give the app its Homelab tab, re-create it with the
  steps in the platform-monitor-app README "Proxmox".
- EmpireMonitor (repo `bookchaowalit/platform-monitor-app`, clone on the Mac at
  `~/code/platform-monitor-app`): the one-screen status app for the Mac (and iPhone). It reads the
  monitor's `/status` with `MONITOR_TOKEN` (Infisical `/monitoring`). Its Homelab tab (Proxmox) has no
  token and shows nothing until `monitor@pve` is re-created (see above). It runs as a local Debug build
  (`build/dd/Build/Products/Debug/EmpireMonitor.app`, README "Build"); it is not a login item and has
  no notifications, so it shows problems only while open, and alerts still come from the monitor
  (Telegram). It refreshes every 5 minutes at least (each signed-in `/status` call reads about 95
  KV records). The iPhone build, signed with a free Apple ID, must be reinstalled every 7 days.
- SSH is key-only on the Proxmox nodes, Fedora, CT 110, and VMs 130 and 201
  (`/etc/ssh/sshd_config.d/10-key-only.conf`: `PasswordAuthentication no`,
  `KbdInteractiveAuthentication no`, `PermitRootLogin prohibit-password`).
- Tailscale SSH (`RunSSH: true`, checked 2026-12-11) is on for asus-pve, Fedora and WSL, not for
  beelink. Over the tailnet those three accept an SSH session with no key: the tailnet ACL is the
  only gate, so the key-only setting above covers only their OpenSSH (LAN) path.
- WSL: OpenSSH listens on `0.0.0.0:22` with no `sshd_config.d` drop-in (not key-only; reachable only
  from Windows, as WSL sits behind NAT). The Windows host has RDP `3389` open on its LAN address
  `192.168.152.13` and on Tailscale.
- CT 110 has the Proxmox guest firewall on (`policy_in: DROP`): SMB `445`
  from the home LAN, SSH only from beelink.
- Fedora applies security updates automatically through `dnf5-automatic`
  (`upgrade_type = security`, `apply_updates = yes`, `reboot = never`).
- Proxmox nodes use the no-subscription repository on Debian trixie; the
  enterprise and Ceph repositories are disabled.

## Backups

| Job | Schedule | Guests | Storage | Retention |
|---|---|---|---|---|
| `weekly-guests` | Sun 03:30 | 110, 130, 140 | `backup-vzdump` (beelink local disk) | keep-last 4 |
| `weekly-guests-s14` | Sun 03:30 | 201, 202 | `local` on `proxmox-laptop-asus-vivobooks14` | keep-last 4 |
| `weekly-s14-to-beelink` | Sun 04:30 | 201, 202 | `backup-beelink` (NFS 4.2 from beelink `/mnt/backup-vzdump/from-s14`) | keep-last 2 (since 2026-12-11, beelink disk) |
| `weekly-beelink-to-s14` | Sun 05:00 | 110, 130, 140 | `backup-s14` (NFS 4.2 from S14 thin LV `/mnt/backup-from-beelink`, 60 GiB) | keep-last 4 |

All jobs use snapshot mode and zstd compression. Every guest therefore has one
copy on its own node and one on a different physical machine. beelink sets
`tmpdir: /var/tmp` in `/etc/vzdump.conf` because unprivileged CT 110 cannot
write its temporary directory on NFS. The first run of each
job completed successfully on 2026-12-06.

**Restore test (2026-12-06):** VM 130 was restored from `backup-s14` to a
temporary VMID with a new MAC address; `fsck -n` was clean, and the Minecraft
world in the restored disk matched the live server. The temporary VM was then
destroyed.

**Monthly restore drill (from 2026-12-07):** `guest-restore-drill.timer` on
each node (first Wednesday 10:00 Asia/Bangkok) restores the newest **off-host**
archive of each guest to a throwaway ID (`990000 + vmid`, never started),
replays the journal and runs `e2fsck -fn` on every ext4 filesystem, checks
`/etc/hostname` and key paths, destroys it, and reports heartbeats
`restore-drill-beelink` (CT 110, VMs 130 and 140) and `restore-drill-asus-pve`
(VMs 201 and 202). Source: `operations/platform/guest-restore-drill/`.
First run by hand 2026-12-07 (off-host copies of 2026-12-06): CT 110 1 filesystem
clean in 50 s, VM 130 2 filesystems clean with `level.dat` in 208 s, VM 201 2
filesystems clean with `/home/dev` in 927 s (10 GB over NFS at 100 Mb/s).
VMs 140 and 202 added after a manual run on 2026-12-11: VM 140 2 filesystems
clean (hostname `homeassistant`) in 73 s, VM 202 2 filesystems clean in 68 s.
Run of the installed timer service the same day: 49 s, 209 s and 855 s, all
passed. The asus-pve heartbeat was recorded; beelink's was refused (`heartbeat NOT
recorded`, HTTP 404: the job was not yet in the monitor). `restore-drill-beelink` is
in the monitor's targets now; the first recorded beelink run is due 2027-01-06.

**Weekly expiry check (from 2026-12-07):** `expiry-check.timer` on beelink
(Monday 09:00 Asia/Bangkok) looks up domain expiry (RDAP), the live TLS
certificates, the key expiry of every untagged Tailscale node of the owner, and
tokens listed by hand, and reports heartbeat `expiry-check` (`ok:false` when
anything expires within 45/14/30/30 days). Source:
`operations/platform/expiry-check/`; list in `/etc/expiry-check/items`. On
2026-12-07: bookchaowalit.com 2028-07-07, scanpop.co 2027-07-16, first
Tailscale key 2027-05-27; the servers have key expiry disabled.

Other backups:

- Mac mini → Time Machine on CT 110 (`smb://…@192.168.152.20/timemachine`),
  hourly; a file restore was tested successfully on 2026-12-06. CT 110 `mp0`
  (`/srv/files`: this share and `shared`, 106 GB on 2026-12-10) has `backup=0`, so vzdump
  skips it; since 2026-12-10 the off-site job copies it to Google Drive as `ct110-files`,
  from a read-only LVM thin snapshot taken at the start of each run
  (`offsite-snapshot.sh`, `operations/platform/offsite-backup/`).
- Second copy of the cloud backups on beelink (backup disk `/mnt/backup-vzdump`
  since 2026-12-07, before that `pve-root`), both copy-only
  with read-only R2 tokens (details: `platform-db-backup` runbook, "Second
  copy"):
  - `db-backups-mirror.timer`, 03:30 → `/mnt/backup-vzdump/db-backups-mirror`: the
    age-encrypted nightly dumps of 45 database targets that Railway
    `ops-backups/db-backup` writes to R2 `db-backups`.
  - `r2-buckets-mirror.timer`, 04:30 → `/mnt/backup-vzdump/r2-buckets-mirror`: 13 other
    R2 buckets (data lake, media, bot state, art renders; `art-renders` added
    2026-12-07), listed in `/etc/r2-buckets-mirror/buckets`. `current/` shows
    12 folders because `platform-media` is still empty (checked 2026-12-07).
  - Together they grow about 0.5 GB a day (2026-12-06: 3.1 GB + 6.6 GB; root
    filesystem 54 GB free). On 2026-12-07 they moved to the backup disk
    (3.6 GB + 7.1 GB; 125 GB free there), which freed `pve-root`.
- Warm standby of the Neon databases: CT 150 restores each new dump from
  `db-backups-mirror` into PostgreSQL 18 every day at 04:00 and checks every
  table's row count against the backup's manifest (`neon-standby.timer`,
  heartbeat `neon-standby`). If Neon is down the data is ready to move to
  Railway Postgres (or to read at home) without decrypting anything first.
  See [neon-standby](neon-standby/).
- Provider settings: every night at 02:10 WSL exports all Infisical secrets,
  every Railway project (services, build/deploy settings, variables) and the
  Cloudflare DNS zone, Workers and R2 bucket settings, the Vercel projects
  and the Render services, age-encrypted to the
  database-backup key, into `~/backups/platform-config/` (heartbeat
  `platform-config-backup`); `wsl-backup` carries them to beelink and
  Google Drive. See [platform-config-backup](platform-config-backup/).
- `msi-desktop-wsl-ubuntu` home directory → restic repository on beelink
  (`/mnt/backup-vzdump/wsl-restic`, SFTP as a dedicated `wslbackup` user that
  is limited to `internal-sftp` and one restricted key, accepted only from WSL's
  Tailscale address 100.71.56.105 since 2026-12-11; if that address changes, update
  `from=` in `~wslbackup/.ssh/authorized_keys`). A systemd user timer
  runs `~/.local/bin/wsl-backup` nightly at 02:30 (catch-up if missed); caches,
  `node_modules`, virtualenvs, and build output are excluded. Retention: 7
  daily, 4 weekly, 6 monthly; prune and `restic check` run on Sundays. Each run
  reports heartbeat `wsl-backup` to the uptime monitor (ok:false alerts at once,
  none for 50 h alerts as stale); script and units in
  `operations/platform/wsl-backup/`. The
  repository password is kept on WSL (`~/.config/restic/beelink.pass`) and a
  copy is in the Mac mini login Keychain (item "restic: WSL backup on
  beelink") and an off-site copy in Infisical Cloud `/backup/offsite`
  (`RESTIC_WSL_PASSWORD`); without it the backups cannot be read.
- Mac mini Photos originals → beelink `/mnt/backup-vzdump/mac-photos`, nightly 01:30
  (launchd `com.bookchaowalit.mac-photos-push`, user `macphotos` with write-only `rrsync`), and
  from there to Google Drive with the off-site job.
  Details: `operations/platform/mac-photos-push/`.
- Off-site copy (third copy) on Google Drive, from beelink:
  `offsite-backup.timer` nightly 06:00 runs `/usr/local/bin/offsite-backup.sh`,
  which mirrors the vzdump archives of all guests (VM 201 included, owner
  approved 2026-12-07), the WSL restic repository, and both R2 mirrors to the
  owner's Google Drive (5 TiB), encrypted with rclone `crypt` (contents and
  names). Changed or deleted files are kept 35 days under `versions/`.
  Config `/etc/offsite-backup/` (root only); OAuth client
  `rclone-beelink-offsite` in Google Cloud project `homelab-rclone-516918`,
  scope `drive.file`, app published (consent pages:
  `bookchaowalit.github.io/rclone-homelab`). The crypt password is in the
  owner's password manager; without it the copy cannot be read. Source and
  install steps: `operations/platform/offsite-backup/`.
  A failed run mails the owner (`OnFailure=`), and `offsite-backup-check.timer`
  (12:00) mails if the last good run is older than 30 hours.
  Restore drill: `r2-restore-drill.timer` on beelink (first Thursday 20:00) downloads up to 60 files of each R2
  bucket from this copy, compares them with the home mirror and opens them. First run 2026-12-28: 325 files,
  12 buckets, 312 s, all matched. Source: `operations/platform/r2-restore-drill/`.
- Host configurations (beelink, asus-pve, fedora, Mac mini): `host-config-backup.timer`
  on beelink, nightly 05:30, stores a tar of `/etc`, `/usr/local`, `/root`,
  cron, `~/.config`, the package list and the Proxmox cluster database in
  `/mnt/backup-vzdump/host-configs/<host>/`, kept 30 days, and the off-site
  job copies it to Drive. Fedora is reached with a forced-command key
  (`/root/.ssh/host-config-backup_ed25519`). The Mac mini pushes `~/.ssh` and
  `~/.claude` daily at 05:00 (launchd `com.bookchaowalit.host-config-push`) to
  the restricted user `hostcfgpush` on beelink; no push in 36 h fails the job.
  Failures mail the owner.
  Source: `operations/platform/host-config-backup/`.
- Infisical secrets: WSL `ai-stack-secrets-export` (Sunday 03:10) sends an age-encrypted
  export to beelink `/var/lib/secrets-export/` as the restricted user `secretsexport`
  (forced-command key, since 2026-12-12; was root). Keeps at least 26; deletes none
  younger than 183 days. Source: `operations/platform/secrets-export/`.
- Not a live backup: Fedora still holds an archive of encrypted copies of the
  retired local SQLite database under `~bookchaowalit/solo-empire-backups/`
  (ciphertext only, 2026-08-20 to 2026-09-09). The job that wrote them
  (`offhost_backup.py`) was retired with that database on 2026-10-11, and
  nothing writes there now.

## Existing Proxmox cluster

| Item | Observation |
|---|---|
| Cluster name | `homelab` |
| Members | 2 nodes: `beelink`, `proxmox-laptop-asus-vivobooks14` |
| Corosync | Secure auth enabled; 3 votes (2 nodes + QDevice on `vivobook-flip14-fedora`, TCP 5403 allowed only from the nodes); stays quorate with one node down |
| Ceph | Not used |

A two-node cluster is useful for central management but is not an HA
foundation. Do not enable Ceph or rely on it for irreplaceable data.

## AI setup

AI coding agents (Claude Code, Codex) work from the Mac mini, the main entry
point for every personal system. Each machine carries a short manual that the
agents read before acting; no manual holds credentials.

| Machine | Manual | How the agents find it |
|---|---|---|
| `mac-mini-macos` | `~/.config/agents/OPERATOR.md`: overview of all machines, where knowledge lives, owner rules (`MEDIA.md` and `AUTOMATION.md` beside it are opened when needed) | `~/.claude/CLAUDE.md` and `~/.codex/AGENTS.md` are symlinks to it |
| `msi-desktop-wsl-ubuntu` | `AGENTS.md` in the empire hub (`~/code/bookchaowalit-empire`) | the hub's own `CLAUDE.md` |
| `beelink-me-mini-pve` | `/root/AGENTS.md` | `/root/CLAUDE.md` contains `@AGENTS.md` |
| `vivobook-s14-pve` | `/root/AGENTS.md` | `/root/CLAUDE.md` contains `@AGENTS.md` |
| `vivobook-flip14-fedora` | `~bookchaowalit/AGENTS.md` | `~bookchaowalit/CLAUDE.md` contains `@AGENTS.md` |

The manuals are kept in this repository under [`operations/agents/`](../agents/README.md);
edit them there and install them with its `install.sh` (`--check` shows drift).

The Proxmox nodes have no AI tools installed on purpose; agents drive them over
SSH from the Mac mini (`ssh <alias> cat /root/AGENTS.md` to read a manual).

### Knowledge snapshots

- WSL pulls signed snapshots of the knowledge store (`knowledge-base`,
  `architecture-docs`) once a day with the user timer
  `solo-empire-snapshot.timer` (about 05:17). The signing key stays on WSL.
- The Mac mini copies them read-only into `~/.cache/solo-empire/` every two
  hours with the launchd agent `com.bookchaowalit.knowledge-snapshots`
  (script `~/.local/bin/pull-knowledge-snapshots`, rsync over SSH). The same
  job also runs `git pull --ff-only` on the Mac's hub clone; a failed pull is
  logged and skipped.
- Log: `~/Library/Logs/knowledge-snapshots.log`. Snapshot age:
  `python3 ~/code/bookchaowalit-empire/infra/scripts/agent/knowledge_snapshot.py`.

### Cross-model review on the Mac mini

- Every Claude Code session on the Mac runs the hub's
  `codex_review_stop.py` hook (copied to `~/.claude/hooks/`, registered in
  `~/.claude/settings.json`).
- When a session that changed files in a git repository stops, Codex CLI
  (`/opt/homebrew/bin/codex`, from Homebrew, sharing the Codex app's login)
  reviews the diff. Findings rated `[P0]`–`[P2]` block the stop and go back to
  Claude to fix; at most two rounds per repository, then it lets the session end.
- `CODEX_REVIEW_STOP=off` turns the hook off for a session.
- Hooks started by the desktop app do not get the login-shell `PATH`; tools
  they need (for example `node`) are linked into `~/.local/bin`.

### Disk tidy on the Mac mini

- Set up 2026-12-09. The launchd agent `com.bookchaowalit.disk-tidy` runs
  `~/.local/bin/mac-disk-tidy` on the 1st of each month at 10:00. It clears
  the Homebrew and npm caches and lists `~/Downloads` items older than 30 days
  without deleting them. A macOS notification shows the result and says
  `LOW SPACE` at 85% used or more.
- Log: `~/Library/Logs/disk-tidy.log`.
  Source: `operations/platform/mac-disk-tidy/`.

### R2 buckets in Finder on the Mac mini

Set up 2026-12-07. All personal R2 buckets show up read-only in Finder at
`~/R2`, one folder per bucket (15 buckets).

- rclone 1.76.0 from Homebrew, `rclone nfsmount`: it uses macOS's own NFS
  client, so no macFUSE is needed.
- launchd agent `com.bookchaowalit.rclone-r2`
  (`~/Library/LaunchAgents/com.bookchaowalit.rclone-r2.plist`) mounts remote
  `r2-all:` with `--read-only --vfs-cache-mode full` at login and restarts it
  if it stops (`KeepAlive`, 60 s throttle). Log:
  `~/Library/Logs/rclone-r2.log`. Restart a stuck mount with
  `launchctl kickstart -k gui/$(id -u)/com.bookchaowalit.rclone-r2`; stop it
  with `launchctl bootout gui/$(id -u)/com.bookchaowalit.rclone-r2`.
- `r2-all` is an rclone `combine` remote in `~/.config/rclone/rclone.conf`
  (0600). Each bucket goes through a remote whose read-only key can read it;
  the keys were copied from Infisical (project of `bootstrap_machine.py`,
  env `dev`) without being printed:

  | rclone remote | Infisical secrets | Buckets |
  |---|---|---|
  | `r2` | `/db-backup` `MIRROR_R2_*` | `db-backups` |
  | `r2-mirror` | `/homelab` `R2_MIRROR_*` | the 13 buckets of `r2-buckets-mirror` (`platform-media` included) |
  | `r2-finder` | `/homelab` `R2_FINDER_*` | `homelab-files-backup` |

- `R2_FINDER_*` belongs to account API token
  `mac-mini-finder-r2-read (homelab-files-backup, platform-media)`
  (Workers R2 Storage Bucket Item Read on those two buckets only), created
  2026-12-07 for this mount. A test write with it was refused. The mount
  uses it only for `homelab-files-backup`; `platform-media` is read through
  `r2-mirror`.
- No key here can list all buckets, so a new bucket must be added to the
  `upstreams` of `r2-all` (and its key must be able to read it), then the
  agent restarted.
- Left out on purpose: `nexatech-gitlab-backup` (company data stays off
  personal machines). The data lake key in Infisical `/cloudflare`
  (`AWS_*`) sees every bucket and is not stored on the Mac.
- Most backup contents are encrypted (age dumps in `db-backups`, restic in
  `homelab-files-backup`): Finder shows names, sizes and dates only.

### Media production (Blender, ffmpeg, photo tools on WSL)

Set up 2026-12-07. Agents on the Mac mini drive headless jobs on WSL over
SSH; nothing renders on the Mac. Full how-to and scripts:
[`operations/production/`](../production/README.md); Mac command `prod`.

- Blender 5.2.5 LTS, official Linux build (checksum verified), in
  `~/.local/opt/blender-5.2.5-linux-x64/`, linked as `~/.local/bin/blender`.
  Cycles renders on the RTX 3050 through OptiX, with libraries from NVIDIA's
  Linux driver 610.57.04 in `~/.local/lib/nvoptix` (`optix-setup`; the
  Windows driver gives WSL only a stub). After a Windows driver update
  `prod-run` falls back to CUDA until `optix-setup` runs again.
- Video and photo tools from apt: ffmpeg 8.0.1 (NVENC encoders), melt,
  ImageMagick 7, libvips, darktable-cli, Inkscape, sox, Thai fonts.
- `~/.local/bin/prod-run <job.blend|job.py|job.sh> <job-name> [KEY=VALUE...]
  [--detach]` (alias `art-render`): renders a Blender scene file (still or
  frame range to PNG frames plus MP4; helper
  `~/.local/share/prod/blend_render.py`) or runs a Blender or shell job,
  writes to `~/art/renders/<YYYY-MM-DD>/<job-name>/` with the log, then
  uploads. `--detach` runs it as the systemd user unit `prod-<job-name>`
  (log identifier `prod-<job-name>`). Jobs queue for the GPU (one at a
  time; `prod-status`): `--first` jumps the queue, `--night` starts only in
  the night window (`NIGHT=01:00-07:00` by default, `~/.config/prod/queue.env`),
  `--at HH:MM` starts later, `prod-run --bump <job>` moves a queued job to the
  front. `prod-notify` sends done or failed to the owner's phone through an
  ntfy topic in `~/.config/prod/notify.env` (0600), quietly at night.
- `~/.local/bin/prod-share <date/job>`: client review page
  `<job>/_review.html` in R2 with presigned links (72 h default, 7 days max).
  Reviewers' comments, approvals and change requests go to
  `<job>/_comments/NNN.json` through presigned PUT links; user timer
  `prod-comments.timer` (5 min) sends new ones to the phone.
- `~/.local/bin/prod-gallery`: builds the private gallery page (every job
  and version in R2 and `~/art/renders`, previews in `~/.cache/prod/gallery`)
  that `prod gallery` copies to the Mac `~/Production/.gallery/` and opens.
- `~/.local/bin/prod-storage`: storage report and cleanup (WSL copies only
  once they are in R2); user timer `prod-storage.timer` (daily 09:00) alerts
  below 100 GB free on WSL or above 8 GB in R2 (`~/.config/prod/storage.env`).
- `~/.local/bin/prod-post`: posts social jobs straight to the Instagram,
  Facebook Page, YouTube and TikTok APIs and reads their views and likes
  (`prod post stats`; app keys and sign-ins in
  `~/.config/prod/social/`, posts in `~/.local/state/prod/posts/`); user timer
  `prod-post.timer` (every minute) sends scheduled posts and alerts the phone.
  Before sending it checks each file against the platform's limits with
  `~/.local/share/prod/prod_qc.py` (also `prod qc`; results cached in
  `~/.cache/prod/qc/`).
- `~/.local/bin/prod-ai`: AI tools on the GPU (Whisper subtitles and burning
  edited ones, Real-ESRGAN
  upscale of images and video, RIFE in-between frames for smoother motion,
  rembg cut-out, ffmpeg denoise and loudness, short 9:16 clips of a long
  video picked by Qwen3-4B-Instruct in 4-bit, vertical crop that follows
  faces with OpenCV YuNet, YouTube thumbnails from the best frames,
  background music lowered under speech, picked from a library tagged by
  CLAP, animated word-by-word captions from Whisper word times, pauses
  and filler words cut out of talking video (Silero VAD, Whisper), clips
  joined with brand intro/outro, lower thirds and cross-fades, pictures
  from a text prompt with Stable Diffusion XL, pictures extended or partly
  redrawn with the SDXL inpainting model, CLIPSeg and LaMa, short video
  clips from a text prompt with Wan2.1 1.3B) from
  `~/.local/share/prod/ai-venv`, the Thai voice-over (F5-TTS-THAI) from
  `~/.local/share/prod/tts-venv`, and dubbing into 23 other languages
  (Chatterbox Multilingual, with Whisper, Qwen3-4B and Demucs from the AI
  venv) from `~/.local/share/prod/dub-venv` (all installed by `ai-setup`); models in
  `~/.cache/prod/models` (115 GB on 2026-12-11: the clip picker, SDXL, Wan2.1 and the later prod tools' models); voices in
  `~/art/voices/<name>/`, music library in `~/art/music/` (`prod-music`),
  footage/B-roll library in `~/art/footage/` (`prod-footage`: shots
  fingerprinted by SigLIP 2 so400m and speech by Whisper in the queued job
  `footage/index`, searched in Thai or English on the CPU), colour LUT
  library in `~/art/luts/` (`.cube` files for `prod ai grade`).
- `~/.local/share/prod/jobs/social.sh` and `~/.local/bin/prod-brand`: social
  formats (9:16, 1:1, 4:5, 16:9) with logo and title; brand kits in
  `~/art/brand/<name>/`.
- Versioned jobs `<project>/<shot>` write `~/art/renders/<project>/<shot>/vNNN`
  (next free number on WSL and in R2); `~/.local/bin/prod-versions` lists them.
- Each job folder keeps `_job.env` (script, settings, scene SHA-256);
  `prod-run --resume <job>` continues a stopped `.blend` frame range.
- `~/.local/bin/art-upload <folder>`: copies a folder under `~/art/renders`
  to R2 bucket `art-renders` at the same path (copy only, never deletes),
  using rclone 1.76.0 in `~/.local/bin/rclone`.
- R2: private bucket `art-renders` (Asia Pacific) in the personal Cloudflare
  account. Write token `wsl-art-renders-rw` (Object Read & Write, this bucket
  only); its keys are only in `~/.config/rclone/r2art.env` on WSL (0600).
  Second copy on beelink through `r2-buckets-mirror` (see Backups), third copy
  in the off-site Google Drive job.
- The scripts and renders on WSL are covered by the nightly WSL restic backup.

## Open items

- [x] Blender OptiX in WSL: libraries from the Linux driver package (`optix-setup`), 2026-12-07.
- [x] Proxmox notifications: SMTP target `gmail` with matcher `homelab-alerts` (warning + error); built-in `default-matcher` disabled.
      A second matcher `package-updates` emails when the daily update check
      finds new Proxmox packages.
      A third matcher `system-mail` forwards mail sent to root on the nodes
      (cron, smartd) to the same target.
- [x] Node liveness: beelink and asus-pve report heartbeats `host-beelink` and
      `host-asus-pve` to the uptime monitor every 30 min (failed units, full or
      missing backup mounts); a silent node alerts on Telegram after 2-4 h.
      Source: `operations/platform/host-heartbeat/`.
- [x] Fedora liveness (2026-12-07): `vivobook-flip14-fedora` reports `host-fedora`
      the same way from a user timer (no root needed; failed system units and
      the root disk).
- [x] Mac mini liveness (2026-12-07): `host-mac-mini` from launchd agent
      `com.bookchaowalit.host-heartbeat` (failed `com.bookchaowalit.*` jobs,
      Remote Control and R2 mount running, file share mounted, snapshot log fresh, disk,
      Time Machine backup within 26 h).
- [ ] Replace or reseat the beelink network cable to reach 1 Gb/s.
- [x] Proxmox QDevice for a third quorum vote.
- [x] Off-host copies of every guest backup.
- [x] Restore test of a guest backup (VM 130).
- [x] Monthly automated restore drill of every guest (installed 2026-12-07; first scheduled run 2027-01-06; heartbeats `restore-drill-beelink`, `restore-drill-asus-pve`).
- [x] Weekly warning before domains, certificates, Tailscale keys and listed tokens expire (installed 2026-12-07; heartbeat `expiry-check`).
- [x] List every API token that has an end date in `/etc/expiry-check/items` on beelink (`manual` lines):
      2026-12-07, two tokens (first 2027-02-24); see `expiry-check/README.md`.
- [x] Nightly encrypted backup of the WSL home directory.
- [x] WSL on the MSI desktop comes up after a reboot with nobody signed in (2026-12-09).
- [x] MSI desktop Wake-on-LAN from the Mac mini (`wake-msi`), 2026-12-09.
- [ ] MSI desktop BIOS power-on after power loss: the owner set it on 2026-12-09; not tested with a
      power cut yet.
- [x] Router: DHCP reservation for the MSI desktop Ethernet (MAC `34:5A:60:A2:B5:2F` → `192.168.152.13`):
      already there as binding `proxmox-pc` (left from when this PC ran Linux; same network card),
      checked 2026-12-09 on the AIS Fibre ZTE F6107A, Local Network → LAN → DHCP Binding.
      A new address would be blocked by the Proxmox `admin` ipset.
- [x] Every scheduled job is covered by the uptime monitor: its own heartbeat, or watched through another job such as `workstation-cron` (hub `scheduled-jobs.yaml` check, 2026-12-11: 115 jobs, 81 with a heartbeat, 30 watched, 4 exempt, 0 gaps). Added 2026-12-07: `job-heartbeat` for host-config-backup, offsite-backup, prod-storage and solo-empire-snapshot; see `operations/platform/job-heartbeat/`).
- [x] Host firewall rules: NFS/rpcbind only from the other node; netdata
      (`19999`) only over Tailscale.
- [x] Proxmox SSH `22`, web UI `8006` and SPICE proxy `3128` only from the
      LAN devices in ipset `admin` (`cluster.fw`: both nodes, the Mac mini
      `.15`, the MSI desktop `.13` Ethernet and `.5` Wi-Fi; unused `.4`, `.56` and `.150` removed 2026-12-11, backup
      `/root/cluster.fw.bak-2026-12-11` on beelink) and over Tailscale (`ts-input`
      accepts `tailscale0` before the Proxmox chains), 2026-12-08. The host
      policy stays `ACCEPT` for NFS helpers and corosync. To allow a new LAN
      device, add it to `[IPSET admin]`. Backup of the old file:
      `/root/cluster.fw.bak-20261208-131655` on beelink. `.13` added 2026-12-09
      when the MSI desktop moved to Ethernet (WSL reaches the LAN through
      Windows NAT, so it shows up as the Windows address); backup
      `/root/cluster.fw.bak-20261209-110233`. `.15` added 2026-12-10: the Mac
      mini now gets `.15` from DHCP instead of `.55`, so LAN SSH and the web UI
      timed out from it (Tailscale still worked) and `wake-msi` could not send
      from beelink. Backup `/root/cluster.fw.bak-20261210-002756`. 2026-12-11:
      router DHCP binding `mac-mini` pins the Mac's Wi-Fi (`bc:74:ea:e7:19:fb`)
      to `.15`, and `.55` is gone from `cluster.fw`, CT 150 (`150.fw`,
      `pg_hba.conf`) and the `hostcfgpush` key on beelink (backups
      `/root/cluster.fw.bak-20261211-193825`, `/root/150.fw.bak-20261211-193908`,
      `.bak-20261211-193908` beside the other two files). The Mac's Ethernet
      card has another MAC: plugging it in needs a new binding and allow-list entries.
- [x] Fedora: Cockpit `9090` only over Tailscale (`tailscale0` in firewalld
      zone `internal` with ssh + cockpit; removed from LAN zone
      `FedoraServer`). Registry `5000` is LAN-bound and requires TLS + login.
- [x] Router WAN review (2026-12-08, read-only): the WAN address is carrier-grade
      NAT (`100.64.0.0/10`), so nothing on the LAN is reachable from the internet
      by a forward. DMZ off, no port-forwarding or port-trigger rules, router
      firewall level Middle. UPnP is on and holds only the three Tailscale UDP
      mappings (beelink, asus-pve, Mac mini to `41641`). The router reports
      its LAN2 port (beelink) at 100 Mb/s too, so the cable or port is the
      link-speed suspect.
- [x] Watch beelink `pve-root` usage: the R2 mirrors moved to `/mnt/backup-vzdump`
      on 2026-12-07 (units require that mount); watch that disk instead.
- [x] Turn on TOTP two-factor login for the Proxmox web UI: done 2026-12-08,
      root@pam has a TOTP factor ("Apple Passwords"). The cluster shares it, so
      both nodes ask for the code. Recovery keys are not set yet.
- [x] Five archived, nearly empty Neon projects (book-localcrm-prod,
      book-tracking-prod, trading-bot, book-techspace-prod, book-project):
      dumped once on 2026-12-08 (`pg_dump` 17, checked with `pg_restore`,
      age-encrypted with the nightly-backup key) to R2
      `db-backups/archive/neon-retired-2026-12-08/<project>/<db>.dump.age`
      (no lifecycle rule on `archive/`), then deleted from Neon (recoverable
      there until 2026-12-15). productivity-tracking-api (`tracking`) joined
      the nightly backup on 2026-12-06.

See [Homelab Plan](HOMELAB-PLAN.md).
