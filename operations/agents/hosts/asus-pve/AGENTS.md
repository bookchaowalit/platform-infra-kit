# Host manual: S14 (`vivobook-s14-pve`)

Scope: this file covers **this host only**. For the whole homelab, work from the
Mac mini (`~/.config/agents/OPERATOR.md`) and the homelab inventory in the
`platform-infra-kit` repo (`operations/platform/HOMELAB-INVENTORY.md`).

## What this host is

- Proxmox VE 9 node `proxmox-laptop-asus-vivobooks14` (node name kept on
  purpose) in cluster `homelab` with `beelink`; QDevice on fedora. ASUS
  Vivobook S14, Ryzen 5 7535HS, 14 GiB RAM, 477 GB NVMe. A laptop: battery
  charge is capped at 80% (`battery-charge-limit.service`).
- CPU boost is off (`cpu-boost-off.service`, max 3.3 GHz) since 2026-12-11:
  with boost, CI load in VM 210 heated the CPU to 86 C; without it, 65 C.
  Undo with `systemctl disable --now cpu-boost-off`.
- Wi-Fi LAN 192.168.152.11; Tailscale `vivobook-s14-pve`. `vmbr0` is an
  isolated NAT network 10.10.10.0/24 for guests.
- No AI tools are installed here on purpose; agents connect from the Mac.

## Guests

| ID | Name | What | Address |
|---|---|---|---|
| 201 | `vivobook-s14-freelance-dev` (VM) | isolated dev VM for freelance client work (user `dev`) | 10.10.10.201 NAT; reach via Tailscale `vivobook-s14-freelance-dev` |
| 202 | `vivobook-s14-erp-lab` (VM) | Odoo study lab. **Off when not in use** since 2026-12-10 (`onboot 0`); start with `qm start 202` | 10.10.10.202 NAT; Mac alias `erp-lab` |
| 210 | `vivobook-s14-ci-runner` (VM, 6 vCPU capped at 3 cores, 6 GiB, balloon min 5 GiB, 80 GiB) | GitHub Actions runners instance 2 (`ci-runner-local-2`, runners `local2-*`), moved here from Fedora 2026-12-10 to use this node's idle CPU. CPU capped at 3 cores (`cpulimit 3`, `cpuunits 50`) since 2026-12-11 after CI builds heated the laptop to 87 C; undo with `qm set 210 --delete cpulimit,cpuunits`. User `ci`, Docker from apt; job work folder `/_work` on the VM's disk since 2026-12-28 (the 2 GB tmpfs before it filled up and failed jobs); `/etc/sysctl.d/90-ci-runner.conf` delays disk writes to spare the SSD (how it works and undo: platform-ops-cli `infra/ci-runner` README); firewall group `client-dev` (internet only, SSH from this host) | 10.10.10.210 NAT; alias `ci-s14` (jumps via this host) |
| 9000 | `tpl-ubuntu-2404-dev` | Ubuntu 24.04 cloud-image template | — |

Client work stays inside VM 201. Do not copy client data to other hosts.

## Storage and backups

- Job `weekly-guests-s14` Sun 03:30: VMs 201 and 202 → `local` (keep 4).
- Job `weekly-s14-to-beelink` Sun 04:30: VMs 201 and 202 → `backup-beelink` (keep 2) (NFS on beelink).
- Thin LV `pve/backup-from-beelink` (60 GiB) at `/mnt/backup-from-beelink`,
  NFS-exported only to 192.168.152.10: holds beelink's off-host guest backups.

## Firewall

`/etc/pve/nodes/proxmox-laptop-asus-vivobooks14/host.fw`: NFS 2049 and
rpcbind 111 only from 192.168.152.10. SSH is key-only.

## Rules here

- Read-only by default. Ask the owner before changing guests, storage, cluster
  or firewall config, and before deleting backups.
- Never print secrets (`/etc/pve/priv/`, notification passwords).
- Long jobs: `systemd-run --unit=<name> --collect ...`.
