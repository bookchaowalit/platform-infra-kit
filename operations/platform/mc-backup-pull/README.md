# Minecraft world backup copy (beelink)

VM 130 (`beelink-me-mini-minecraft`) backs up its world itself: the container
`mc-pilot-backup` (itzg/mc-backup) runs `save-off`, `save-all flush`, tars the
world to `/home/mc/mc-pilot/backups/world-<time>.tar.gz` every 6 h and deletes
copies older than 7 days. Those files sit on the VM's own disk.

`mc-backup-pull.sh` runs on beelink every day at 05:00 Asia/Bangkok and:

1. pulls the backups with rsync over SSH into `/mnt/backup-vzdump/mc-world-backups`
   (no `--delete`; copies here are kept 30 days);
2. fails when the newest backup is 12 h old or more (the VM's backup stopped)
   or is not a whole gzip file;
3. reports the run as heartbeat `mc-world-backup` (`job-heartbeat`, 26 h window
   in platform-uptime-worker).

At 06:00 `offsite-backup` copies the folder to Google Drive (source `mc-world`).

**Server off on purpose (since 2026-12-10):** when VM 130 is stopped *and* has
`onboot: 0`, the script copies nothing, deletes nothing (the last world never
ages out) and reports ok. A crashed VM still has `onboot: 1`, so it still fails.
The last world before switching off is `world-20261210-005301.tar.gz`.

## Access

The key `/root/.ssh/mc-backup-pull_ed25519` on beelink may only read the
backups folder. Its line in `/home/mc/.ssh/authorized_keys` on VM 130:

```text
restrict,from="192.168.152.10",command="/usr/bin/rrsync -ro /home/mc/mc-pilot/backups" ssh-ed25519 AAAA... mc-backup-pull@beelink
```

## Install (beelink, root)

```bash
ssh-keygen -t ed25519 -N '' -C mc-backup-pull@beelink -f /root/.ssh/mc-backup-pull_ed25519
# add the line above with the .pub key to /home/mc/.ssh/authorized_keys on VM 130
ssh-keyscan -t ed25519 192.168.152.57 >> /root/.ssh/known_hosts
install -m 755 mc-backup-pull.sh /usr/local/bin/
install -m 644 mc-backup-pull.service mc-backup-pull.timer /etc/systemd/system/
echo 'mc-world /mnt/backup-vzdump/mc-world-backups' >> /etc/offsite-backup/sources
systemctl daemon-reload && systemctl enable --now mc-backup-pull.timer
systemctl start mc-backup-pull.service && journalctl -u mc-backup-pull -n 5
```

## Restore

Stop the server (`docker compose stop mc` in `/home/mc/mc-pilot`), extract the
chosen `world-<time>.tar.gz` into the `mc-pilot_data` volume, start it again.
