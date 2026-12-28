# Guest restore drill

A backup counts only once it has been restored. Once a month each Proxmox node
restores the newest backup of its guests to a throwaway ID, checks it, and
deletes it again. The database backups have their own monthly drill
(`platform-db-backup`, heartbeat `restore-drill`); this one covers the vzdump
archives of the homelab guests.

| Node | Guests | Archive taken from | Heartbeat |
|---|---|---|---|
| beelink | CT 110 (files), VM 130 (Minecraft), VM 140 (Home Assistant) | `backup-s14` (the copy on the other node) | `restore-drill-beelink` |
| asus-pve | VM 201 (freelance dev), VM 202 (ERP lab) | `backup-beelink` (the copy on the other node) | `restore-drill-asus-pve` |

The drill reads the **off-host** copy on purpose: it proves the second copy
and the NFS path to it, not only the local archive.

## What one run does

For each line of `/etc/guest-restore-drill/guests`
(`<vmid> <storage> <hostname> [extra paths]`):

1. Picks the newest archive of the guest on that storage; fails if it is older
   than `MAX_AGE_DAYS` (8: one weekly run may be missed by a day).
2. Restores it to ID `990000 + vmid` (`990110`, `990130`, `990140`, `990201`, `990202`) named
   `drill-<vmid>`, with new MAC addresses (`--unique`), `onboot 0`, and
   **never starts it**. CT 110 is restored with its root disk only: the 500 GB
   share (`mp0`, `backup=0`) is not in the archive (it goes to R2 through
   `files-backup`).
3. Replays the ext4 journal on the throwaway copy, then runs `e2fsck -fn` on
   every ext4 filesystem of the root disk.
4. Mounts the root read-only and checks `/etc/hostname` and the extra paths
   (Samba config, Minecraft `level.dat`, `/home/dev`).
5. Destroys the throwaway guest, also after a failure or `systemctl stop`.
   It only ever destroys an ID in its own range whose name is `drill-<vmid>`.
   If it is still there afterwards, `leftover:<id>` goes into the failed list and
   the run is not ok: look at that guest, then `qm destroy` or `pct destroy` it.
6. Posts `{"ok":…,"failed":["guest:<vmid>",…],"guests":[…]}` to the heartbeat
   and keeps it in `/var/lib/guest-restore-drill/last-run.json`.

The monitor alerts on `ok:false` at once and when no report arrives within
35 days. The timer runs on the first Wednesday of the month at 10:00
(Asia/Bangkok), away from the Sunday vzdump jobs, with `Persistent=true` so a
node that was off catches up.

Space: a restore needs the guest's disk size as thin space on `local-lvm`
for a few minutes (32 GB for VMs 130 and 140, 80 GB for VMs 201 and 202, 8 GB for CT 110).

## Install (root, on each node)

```bash
install -m 755 guest-restore-drill.sh /usr/local/bin/
install -m 644 guest-restore-drill.service guest-restore-drill.timer /etc/systemd/system/
install -d -m 700 /etc/guest-restore-drill
install -m 600 env.example /etc/guest-restore-drill/env      # set HEARTBEAT_JOB and the token
install -m 644 guests.<node> /etc/guest-restore-drill/guests
systemctl daemon-reload && systemctl enable --now guest-restore-drill.timer
```

The heartbeat names must exist in `platform-uptime-worker` `src/targets.ts`
(`maxAgeHours: 35 * 24`), or the monitor answers `404 Unknown job`.

## Run by hand

```bash
systemctl start --no-block guest-restore-drill.service
journalctl -fu guest-restore-drill.service
```

Test without a heartbeat: `NO_HEARTBEAT=1 GUEST_DRILL_ENV=<env> GUEST_DRILL_LIST=<list> guest-restore-drill.sh`.

## When it fails

- `guest:<vmid>` with "archive older than": the weekly vzdump job or the copy
  to the other node did not run. Check `Datacenter → Backup` and the NFS
  storage (`pvesm status`).
- "restore failed": read the task log; usually no space on `local-lvm`.
- "e2fsck found errors" or a wrong hostname: the archive is damaged or is not
  the guest it should be. Restore the previous archive by hand to compare, and
  do not prune archives until it is understood.
- A leftover `drill-<vmid>` guest after a crash is removed by the next run;
  `qm destroy 990130 --purge` removes it by hand.
