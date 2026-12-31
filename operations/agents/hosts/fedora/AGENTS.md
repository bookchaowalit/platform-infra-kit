# Host manual: fedora (`vivobook-flip14-fedora`)

Scope: this file covers **this host only**. For the whole homelab, work from the
Mac mini (`~/.config/agents/OPERATOR.md`) and the homelab inventory in the
`platform-infra-kit` repo (`operations/platform/HOMELAB-INVENTORY.md`).

## What this host is

- Fedora 45 (upgraded from 43 on 2026-12-12) on an ASUS Vivobook Flip 14 (Ryzen 7 4700U, 15 GiB RAM, 477 GB NVMe).
- LAN 192.168.152.12 (Wi-Fi `wlp1s0`), Tailscale `vivobook-flip14-fedora`.
- Security updates install automatically (`dnf5-automatic`, no auto reboot).

## Services

| Service | Detail |
|---|---|
| `solo-empire-registry` (Docker) | private container registry, port 5000 bound to the LAN IP, TLS + login required |
| `ci-runner-local` (Docker) | GitHub Actions self-hosted runners (labels `self-hosted,linux,x64,railway,local`) for the repos/orgs in the container's `RUNNERS` env. The second set (`ci-runner-local-2`, runners `local2-*`) moved to VM 210 on asus-pve (`ssh ci-s14`) on 2026-12-10 to take load off this machine; never start it here as well (same registrations). Memory limit 9 GiB + 6 GiB swap since 2026-12-25 (was 6 + 6: full with 22 jobs, page checks timed out); undo with `docker update --memory 6g --memory-swap 12g ci-runner-local` |
| `paperclip` (rootless podman, user unit) | pilot of the Paperclip agent dashboard since 2026-12-22, loopback port 3100, opened from the Mac at `http://localhost:3100`; rules and removal: `operations/platform/paperclip/` |
| `corosync-qnetd` | Proxmox QDevice (third quorum vote); TCP 5403 only from 192.168.152.10/31 |
| Cockpit 9090 | only over Tailscale (firewalld zone `internal` = `tailscale0`) |

Docker build cache: user timer `docker-cache-prune.timer` (Sunday 04:00) deletes
build cache not used for 7 days; images, volumes and the registry are not touched.
Source: `platform-infra-kit` `operations/platform/docker-cache-prune/`.

Heat guard: user service `heat-guard.service` (since 2026-12-31) pauses `ci-runner-local` for 4 to 8 minutes when
the kernel logs `asus_wmi: Unknown key code 0x6d`; the machine reset itself 2 to 3 minutes after that line, 14 times
in one day. A paused runner container is this guard at work: leave it. Temperatures and pauses:
`~/.local/state/heat-guard/log.jsonl`. Source and off switch: `platform-infra-kit` `operations/platform/heat-guard/`.
The image builds of `ci-docker` are held to 1.5 processor threads for the same reason (`CPUQuota` on
`user-1001.slice`), so they are slow on purpose.

There are no other containers or volumes on purpose (old projects were removed
on 2026-12-06; their source is under `~/book_dev`).

## Rules here

- The owner writes in Thai: reply in Thai, short and in plain words. Lead with
  the answer, use everyday words instead of technical terms, and leave out
  detail the owner did not ask for.
- Short never means incomplete: when the owner asks several things, answer
  every point in their order (numbered to match), and say in one line when one
  cannot be answered yet instead of skipping it.
- Ask the owner before changing firewalld, Docker, runners or the registry.
- Never print the runner tokens or registry credentials (container env, `~/.docker`).
- `sudo` needs the owner's password: hand them the command instead of running it.
- Long jobs (`dnf upgrade` etc.): `sudo systemd-run --unit=<name> --collect ...`
  over the LAN alias `fedora`; a Tailscale package update restarts tailscaled.
- Release upgrades (`dnf system-upgrade download --releasever=N`): add
  `--allowerasing` (orphan packages such as `openhpi` block it) and
  `--disablerepo=packages-microsoft-com-prod` (its .NET 8 packages have no
  digest and fail the offline test). Under `systemd-run` the final `reboot`
  step gets no answer and stops; run `sudo dnf offline reboot -y` afterwards.
