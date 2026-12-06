# Host manual: S14 (`vivobook-s14-pve`)

Scope: this file covers **this host only**. For the whole homelab, work from the
Mac mini (`~/.config/agents/OPERATOR.md`) and the homelab inventory in the
`platform-infra-kit` repo (`operations/platform/HOMELAB-INVENTORY.md`).

## What this host is

- Proxmox VE 9 node `proxmox-laptop-asus-vivobooks14` (node name kept on
  purpose) in cluster `homelab` with `beelink`; QDevice on fedora. ASUS
  Vivobook S14, Ryzen 5 7535HS, 14 GiB RAM, 477 GB NVMe. A laptop: battery
  charge is capped at 80% (`battery-charge-limit.service`).
- Wi-Fi LAN 192.168.152.11; Tailscale `vivobook-s14-pve`. `vmbr0` is an
  isolated NAT network 10.10.10.0/24 for guests.
- No AI tools are installed here on purpose; agents connect from the Mac.

## Guests

| ID | Name | What | Address |
|---|---|---|---|
| 201 | `vivobook-s14-freelance-dev` (VM) | isolated dev VM for freelance client work (user `dev`) | 10.10.10.201 NAT; reach via Tailscale `vivobook-s14-freelance-dev` |
| 9000 | `tpl-ubuntu-2404-dev` | Ubuntu 24.04 cloud-image template | — |

Client work stays inside VM 201. Do not copy client data to other hosts.

## Storage and backups

- Job `weekly-guests-s14` Sun 03:30: VM 201 → `local` (keep 4).
- Job `weekly-s14-to-beelink` Sun 04:30: VM 201 → `backup-beelink` (NFS on beelink).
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
