# Host configuration backup

Nightly copy of each machine's configuration to beelink, so a host can be
rebuilt after a disk failure or a bad change. The guests are covered by vzdump;
this covers the hosts themselves.

## What is copied

`host-config-collect` writes one gzip tar per host with:

- `/etc` (on Proxmox nodes this includes the `/etc/pve` view), `/usr/local`,
  `/root`, cron spools, and `~/.config` of each user;
- a consistent copy of the Proxmox cluster database
  (`/var/lib/pve-cluster/config.db`, via `sqlite3 .backup`) where it exists;
- `backup-info.txt`, the installed package list, and the enabled units.

Caches and large tool folders (`.cache`, `.vscode-server`, `/usr/local/go`)
are left out. **The archives hold secrets** (`/etc/shadow`, SSH host keys,
`/etc/pve/priv`, service tokens): they are root-only (mode 600, folders 700)
and only leave beelink encrypted (off-site source `host-configs`).

## How it runs

- `host-config-backup.timer` on beelink, 22:30 UTC (05:30 Bangkok), runs
  `/usr/local/bin/host-config-backup.sh`, which reads
  `/etc/host-config-backup/hosts` (see `hosts.example`).
- `local` hosts run the collector directly; others over SSH from beelink.
- Output: `/mnt/backup-vzdump/host-configs/<name>/<name>-config-<UTC>.tar.gz`.
  The script refuses to run if `/mnt/backup-vzdump` is not mounted.
- An archive is kept only if the collector succeeded, gzip is intact, and it
  contains `etc/hostname`. Archives older than 30 days are pruned, and only
  after a good new one.
- 30 minutes later the off-site job copies the folder to Google Drive.
- On failure `notify-failure@.service` mails root (forwarded to the owner by
  the cluster notification matcher `system-mail`).

## Access per host

| Host | How beelink reaches it |
|---|---|
| beelink | local |
| asus-pve | `root@192.168.152.11`, the cluster root key |
| fedora | `root@192.168.152.12` with `/root/.ssh/host-config-backup_ed25519`; on Fedora that key is limited to `from="192.168.152.10",command="/usr/local/sbin/host-config-collect",restrict` |

beelink's `/root/.ssh/known_hosts` holds the verified ed25519 keys of
192.168.152.11 and .12 (the cluster-wide known_hosts is stale).

## Install

On beelink (root):

```bash
install -m 755 host-config-collect /usr/local/sbin/
install -m 755 host-config-backup.sh notify-failure.sh /usr/local/bin/
install -m 644 host-config-backup.service host-config-backup.timer notify-failure@.service /etc/systemd/system/
install -d -m 700 /etc/host-config-backup
install -m 600 hosts.example /etc/host-config-backup/hosts
systemctl daemon-reload && systemctl enable --now host-config-backup.timer
```

On asus-pve: install `host-config-collect` to `/usr/local/sbin/`.

On Fedora (owner runs, needs sudo): install `host-config-collect` to
`/usr/local/sbin/` (root, 755) and append the restricted key line to
`/root/.ssh/authorized_keys`, then `restorecon -R /root/.ssh`.

Add `host-configs /mnt/backup-vzdump/host-configs` to
`/etc/offsite-backup/sources`.

## Restore

Unpack into a scratch folder and copy back only what is needed; do not untar
over a running system:

```bash
mkdir -p /root/restore && tar -xzf <archive> -C /root/restore
```

For a Proxmox node, `pve-cluster-config.db` is the cluster database; restoring
it is a cluster-recovery step, follow the Proxmox documentation.
