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
- Every run reports heartbeat `host-config-backup` to the uptime monitor
  (`ExecStopPost=` with `../job-heartbeat/`; late after 26 h). Install
  `/usr/local/bin/job-heartbeat` first.

## Access per host

| Host | How beelink reaches it |
|---|---|
| beelink | local |
| asus-pve | `root@192.168.152.11`, the cluster root key |
| fedora | `root@192.168.152.12` with `/root/.ssh/host-config-backup_ed25519`; on Fedora that key is limited to `from="192.168.152.10",command="/usr/local/sbin/host-config-collect",restrict` |

beelink's `/root/.ssh/known_hosts` holds the verified ed25519 keys of
192.168.152.11 and .12 (the cluster-wide known_hosts is stale).

## The Mac mini (push)

The Mac has no SSH server, so it sends its own archive (`~/.ssh` and
`~/.claude`, without caches, plugins and agent sockets; about 37 MB):

- launchd job `com.bookchaowalit.host-config-push` runs
  `~/.local/bin/host-config-push` daily at 05:00 (log
  `~/Library/Logs/host-config-push.log`).
- It connects as `hostcfgpush@192.168.152.10` with
  `~/.ssh/host-config-push_ed25519`. On beelink that unprivileged user (home
  `/var/lib/host-config-push`, password locked) has one key, limited to
  `command="/usr/local/sbin/host-config-receive mac-mini",from="192.168.152.15,100.78.89.68",restrict`.
  The receiver checks the archive (gzip intact, holds `backup-info.txt`,
  at most 2 GiB) and leaves it in `incoming/`.
- When that LAN address cannot be reached (ssh exit 255), the script sends the
  same archive to `hostcfgpush@beelink-me-mini-pve` over Tailscale. This covers
  the Mac getting another Wi-Fi address than the pinned 192.168.152.15, which
  the Proxmox firewall drops. `HOST_CONFIG_PUSH_FALLBACK=` (empty) turns it off.
  With a `HOST_CONFIG_PUSH_TARGET` of your own there is no second way unless
  `HOST_CONFIG_PUSH_FALLBACK` names one, so the archive only goes where you sent it.
- The hosts line `mac-mini push` makes `host-config-backup.sh` move it to
  `host-configs/mac-mini/` (root, 600) at 05:30, and fail (mail) if no archive
  arrived in the last 36 hours.
- Root's `authorized_keys` on the Proxmox nodes is the cluster-wide
  `/etc/pve/priv/authorized_keys`, which is why the Mac uses its own user.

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

For the Mac (receiver on beelink, then the Mac side):

```bash
install -m 755 host-config-receive /usr/local/sbin/
useradd --system --home-dir /var/lib/host-config-push --create-home --shell /bin/bash hostcfgpush
passwd -l hostcfgpush && chmod 700 /var/lib/host-config-push
install -d -m 700 -o hostcfgpush -g hostcfgpush /var/lib/host-config-push/.ssh /var/lib/host-config-push/incoming
# authorized_keys (600, owned by hostcfgpush): the restricted line above
echo "mac-mini push" >> /etc/host-config-backup/hosts
```

```bash
ssh-keygen -t ed25519 -N '' -C host-config-push@mac-mini -f ~/.ssh/host-config-push_ed25519
install -m 755 host-config-push ~/.local/bin/
sed "s|HOME_DIR|$HOME|g" com.bookchaowalit.host-config-push.plist > ~/Library/LaunchAgents/com.bookchaowalit.host-config-push.plist
launchctl bootstrap gui/$(id -u) ~/Library/LaunchAgents/com.bookchaowalit.host-config-push.plist
```

## Restore

Unpack into a scratch folder and copy back only what is needed; do not untar
over a running system:

```bash
mkdir -p /root/restore && tar -xzf <archive> -C /root/restore
```

For a Proxmox node, `pve-cluster-config.db` is the cluster database; restoring
it is a cluster-recovery step, follow the Proxmox documentation.
