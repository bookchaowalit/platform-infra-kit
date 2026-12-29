# Off-site backup: homelab → Google Drive (encrypted)

The third, off-site copy of the homelab backups. beelink mirrors each source
below to Google Drive every night at 06:00 Asia/Bangkok, encrypted with rclone
`crypt` (file contents and names). Google sees only ciphertext.

| Name on the remote | Source on beelink | What |
|---|---|---|
| `vzdump-beelink` | `/mnt/backup-vzdump/dump` | vzdump of CT 110 and VM 130 |
| `vzdump-s14` | `/mnt/backup-vzdump/from-s14` | vzdump of VM 201 (freelance; owner approved off-site copy 2026-12-07) |
| `wsl-restic` | `/mnt/backup-vzdump/wsl-restic` | restic repository of the WSL home |
| `db-backups` | `/mnt/backup-vzdump/db-backups-mirror` | age-encrypted nightly DB dumps (second copy of R2 `db-backups`) |
| `r2-buckets` | `/mnt/backup-vzdump/r2-buckets-mirror/current` | the 12 other R2 buckets (plain text at home: crypt matters here) |
| `ct110-files` | `/mnt/offsite-snap/ct110-files` | CT 110 `mp0` (`/srv/files`): the Mac mini Time Machine share and `shared`; from a snapshot, see below (added 2026-12-10) |

## How it behaves

- `rclone sync` per source into `<name>/current`. A file that changed or was
  deleted at home moves to `<name>/versions/<run_id>/`; version folders older
  than 35 days (`VERSION_KEEP_DAYS`) are removed, by folder name.
- `OFFSITE_SHORT_KEEP` (`<name>/<folder>:<days>`, set in `ct110-snapshot.conf`) keeps the old
  versions of one folder for fewer days. Time Machine: 3 days since 2026-12-29 (owner decision;
  Drive went from 6% to 44% in 16 days). These are deleted for good, not into the Drive trash.
- A source that is missing, a symlink, or empty fails the run and is not
  touched on the remote (guards against an unmounted backup disk).
- Version folders are pruned only after a run where every source synced.
- Files named `*.dat` / `*.tmp` (vzdump archives still being written) are skipped.
- Sundays (or `FULL_CHECK=1`): `rclone cryptcheck` compares every local file
  with the encrypted copy.
- Upload limit `OFFSITE_BWLIMIT` (default `6M` = 6 MiB/s) so playit/Minecraft
  and the home upstream stay usable.
- Result: journal of `offsite-backup.service`, `/var/lib/offsite-backup/last-run`
  and `last-success` (UTC time of the last fully good run). Each source logs
  `<name>: sent <size>` (what this run uploaded), and the summary line adds
  `minutes=` (run time) and `drive_used=` (Google Drive used of total, from
  `rclone about gdrive:`).
- Also fails the run (so the failure mail goes out) when Drive is at least
  `OFFSITE_DRIVE_MAX_PCT` full (default 80: `drive:<n>%-full`) or the run took
  longer than `OFFSITE_MAX_RUN_HOURS` (default 16: `slow:<n>min`; the Sunday run with the full check took 704 and 735
  minutes in December 2026). The data of
  such a run is still uploaded; the failure is the warning.
- Google Drive deletes go to the Drive trash (emptied by Google after 30 days), except
  `OFFSITE_SHORT_KEEP` folders, which are deleted for good.

## Keys: kept in Infisical

Reading this copy needs three values. `/etc/offsite-backup/rclone.conf` on
beelink holds them, and it burns with the house, so they are also in Infisical
Cloud (project `d0d84520-c3d0-48da-980c-a987c3077122`, env `dev`, folder
`/backup/offsite`):

- `OFFSITE_CRYPT_PASSWORD`: the crypt password. No salt (password2) is set.
  Without it the copy cannot be decrypted.
- `OFFSITE_DRIVE_CLIENT_ID`, `OFFSITE_DRIVE_CLIENT_SECRET`: the owner's own
  Google OAuth client. The scope is `drive.file`, so only this client sees the
  files rclone created; any other client (rclone's built-in one too) sees an
  empty Drive.

Also there: `RESTIC_WSL_PASSWORD`, the password of the `wsl-restic`
repository (the same value as `~/.config/restic/beelink.pass` on WSL), needed
to read that source once it is downloaded.

Tested 2026-12-07: a config built on the Mac from these Infisical values alone, with a
fresh Google sign-in, decrypted the remote and the downloaded files matched
beelink's sha256.

## Install (on beelink, as root)

```bash
install -m 755 offsite-backup.sh /usr/local/bin/offsite-backup.sh
install -m 644 offsite-backup.service offsite-backup.timer /etc/systemd/system/
install -d -m 700 /etc/offsite-backup /var/lib/offsite-backup
install -m 600 sources.example /etc/offsite-backup/sources
systemctl daemon-reload
```

The owner then creates the rclone config (interactive; needs a browser for the
Google sign-in, so run `brew install rclone` on the Mac first):

```bash
rclone config --config /etc/offsite-backup/rclone.conf
```

1. `n` new remote, name `gdrive`, storage `drive`. `client_id` and
   `client_secret`: the owner's Google OAuth client (desktop app). Scope: `drive.file` (rclone sees only the files it
   created). Leave `root_folder_id` and `service_account_file` empty, no
   advanced config. "Use web browser to automatically authenticate?" → `n`;
   run the printed `rclone authorize "drive" "…"` on the Mac, sign in, paste
   the token back. Shared drive → `n`.
2. `n` new remote, name `gdrive-crypt`, storage `crypt`, remote
   `gdrive:homelab-offsite`, `filename_encryption` standard,
   `directory_name_encryption` true. Password: generate (`g`) or type one;
   salt (password2): none. Save the password and the OAuth client ID and
   secret in Infisical `/backup/offsite` (names above) before leaving the screen.
3. `chmod 600 /etc/offsite-backup/rclone.conf`

First run, detached so SSH can drop. It is slow because of the file count, not the
size: Google Drive creates only about 1-2 files a second, so the first copy of
`r2-buckets` (about 53,000 small files) takes most of a day (2026-12-07: 15 h, 01:31-16:33
Bangkok, for about 25 GB; it slowed to about 0.5 files a second near the end). Later runs upload only what changed:

```bash
systemctl start --no-block offsite-backup.service
journalctl -fu offsite-backup.service
```

When it succeeds, enable the schedule:

```bash
systemctl enable --now offsite-backup.timer
```

## Alerts

Mail to root goes through `proxmox-mail-forward`, the notification matcher
`system-mail` and the SMTP target `gmail` to the owner's inbox.

- `offsite-backup.service` has `OnFailure=offsite-backup-alert.service`: a failed
  or timed-out run (20 h limit) mails "off-site backup FAILED" with the last log lines.
- `offsite-backup-check.timer` (daily 12:00 Asia/Bangkok) mails "off-site backup is
  STALE" when the last good run is older than 30 h (`OFFSITE_MAX_AGE_HOURS`), which
  also catches a timer that never ran. A run still in progress is not reported.
  A stale check exits 1, and the unit reports every check to the uptime monitor as
  heartbeat `offsite-backup` (`../job-heartbeat/`; late after 26 h, so a check that
  stops running alerts too). Install `/usr/local/bin/job-heartbeat` first.
- Test: `/usr/local/bin/offsite-backup-alert.sh test`

Install (with the files above):

```bash
install -m 755 offsite-backup-alert.sh /usr/local/bin/
install -m 644 offsite-backup-alert.service offsite-backup-check.service offsite-backup-check.timer /etc/systemd/system/
systemctl daemon-reload
systemctl enable --now offsite-backup-check.timer
```

## CT 110 file disk (Time Machine) from a snapshot

CT 110 `mp0` (`/srv/files`) has `backup=0`, so vzdump skips it. Copying it live while the Mac
writes its hourly Time Machine backup would mix bands from two moments, so a drop-in on
`offsite-backup.service` wraps each run:

- before: `offsite-snapshot.sh mount` takes an LVM thin snapshot of `pve/vm-110-disk-1`
  (instant; it grows only by what changes during the run) and mounts it read-only at
  `/mnt/offsite-snap/ct110-files`. ext4 replays its journal into the snapshot, so the view is
  the disk as after a power cut, which Time Machine handles.
- after (also after a failed or killed run): `offsite-snapshot.sh umount` unmounts and removes
  the snapshot. A leftover from a crashed run is removed by the next `mount`.
- If the snapshot fails, the other sources are still copied, `ct110-files` is reported
  `missing` and the run fails (mail alert).
- Size: 106 GB, and the Mac changed about 67 GB of bands in the 24 h to 2026-12-10 (originals
  were still downloading from iCloud). Changed bands go to `versions/`, kept 3 days (`OFFSITE_SHORT_KEEP`);
  `shared` keeps the normal 35 days. Watch the Drive space
  (`rclone --config /etc/offsite-backup/rclone.conf about gdrive:`).
- Restore: download `ct110-files/current/timemachine/<name>.sparsebundle` whole to a Mac
  (or back into the share) and open it in Finder or Time Machine. For an older state, lay
  `versions/<run_id>/` folders over `current/`, newest first, down to the run wanted.
  Time Machine: only the last 3 days. Older `<run_id>` folders may still exist for `shared`, but
  their bands are gone: never go further back with a sparsebundle, it would mix two moments.
  For older files use the history inside the bundle.
  Bands created after the wanted run are not in `versions/` and stay in `current/`, so an
  overlay is a last resort: prefer `current/` whole.

Install (with the files above):

```bash
install -m 755 offsite-snapshot.sh /usr/local/bin/offsite-snapshot.sh
install -d -m 755 /etc/systemd/system/offsite-backup.service.d
install -m 644 ct110-snapshot.conf /etc/systemd/system/offsite-backup.service.d/
systemctl daemon-reload
```

## Restore

```bash
rclone --config /etc/offsite-backup/rclone.conf lsf gdrive-crypt:
rclone --config /etc/offsite-backup/rclone.conf copy gdrive-crypt:vzdump-beelink/current/<file> /var/tmp/restore/
```

On a new machine (beelink gone): install rclone and take the three values from
Infisical `/backup/offsite`. Create `gdrive` (type `drive`, that `client_id` and
`client_secret`, scope `drive.file`) and `gdrive-crypt` (type `crypt`, remote
`gdrive:homelab-offsite`, that password, no salt), then sign in to Google with
`rclone config reconnect gdrive:` (Shared Drive: `n`) and copy as above.
