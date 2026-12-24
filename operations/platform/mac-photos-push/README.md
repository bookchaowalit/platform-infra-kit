# mac-photos-push

Nightly copy of the Mac mini's Photos library originals to beelink, so the photos have a copy at
home that does not depend on Apple, and (through `offsite-backup`) an encrypted copy on Google Drive.

Set up 2026-12-10. iCloud Photos stays the everyday library; Photos on the Mac is set to
"Download Originals to this Mac" so the originals exist on the Mac to be copied.

## How it works

- launchd job `com.bookchaowalit.mac-photos-push` (01:30 daily) runs `/usr/bin/rsync -rtv` on
  `~/Pictures/Photos Library.photoslibrary/originals` to `beelink-photos:.`.
  launchd runs rsync itself, with no shell script, so only `/usr/bin/rsync` needs Full Disk Access
  (System Settings > Privacy & Security > Full Disk Access; added by the owner 2026-12-10).
- The way to beelink is in `ssh_config` (installed to `~/.config/mac-photos-push/ssh_config`, used only by
  this job): user `macphotos` at 192.168.152.10, or at `beelink-me-mini-pve` over Tailscale when port 22 does
  not answer on the LAN within 5 s. That happened on 2026-12-20 to 22: the Mac had a private Wi-Fi address,
  not the pinned 192.168.152.15, and the Proxmox firewall dropped its SSH. `host-config-push` falls back the
  same way.
- Key: `~/.ssh/mac-photos_ed25519` (no passphrase, used only for this).
- beelink user `macphotos` (home `/var/lib/mac-photos`), key line:
  `command="/usr/bin/rrsync -wo -no-del /mnt/backup-vzdump/mac-photos",from="192.168.152.0/24,100.78.89.68",restrict`.
  The key can only add and update files: delete options and other commands are refused (tested).
  A photo deleted on the iPhone therefore stays on beelink.
- `offsite-backup` source `mac-photos /mnt/backup-vzdump/mac-photos` sends the folder to Google Drive
  nightly at 06:00 (encrypted, changed files kept 35 days).

## Check

- Log: `~/Library/Logs/mac-photos-push.log`; last result:
  `launchctl print gui/$(id -u)/com.bookchaowalit.mac-photos-push | grep "last exit"`.
- Which way it takes now: `ssh -F ~/.config/mac-photos-push/ssh_config -G beelink-photos | grep ^hostname`.
- Run now: `launchctl kickstart gui/$(id -u)/com.bookchaowalit.mac-photos-push`.
- On beelink: `du -sh /mnt/backup-vzdump/mac-photos`.

No heartbeat yet: a failure shows only in the log and the exit code.

## Restore

The files are the originals under their Photos UUID names (folders `0`-`F`). Import them back with
Photos > File > Import; dates and places come from the files themselves. Edits made in Photos are
not included.

## Install

1. Copy `ssh_config` to `~/.config/mac-photos-push/` and the plist to `~/Library/LaunchAgents/`, then `launchctl bootstrap gui/$(id -u) <plist>`.
2. Add `/usr/bin/rsync` to Full Disk Access.
3. On beelink create the `macphotos` user, `/mnt/backup-vzdump/mac-photos` (owner macphotos,
   mode 700) and the key line above; add the source line to `/etc/offsite-backup/sources` once the
   folder has files (an empty source fails the off-site run).
