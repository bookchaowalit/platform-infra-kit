# Off-site backup: homelab → Google Drive (encrypted)

The third, off-site copy of the homelab backups. beelink mirrors each source
below to Google Drive every night at 06:00 Asia/Bangkok, encrypted with rclone
`crypt` (file contents and names). Google sees only ciphertext.

| Name on the remote | Source on beelink | What |
|---|---|---|
| `vzdump-beelink` | `/mnt/backup-vzdump/dump` | vzdump of CT 110 and VM 130 |
| `vzdump-s14` | `/mnt/backup-vzdump/from-s14` | vzdump of VM 201 (freelance; owner approved off-site copy 2026-12-07) |
| `wsl-restic` | `/mnt/backup-vzdump/wsl-restic` | restic repository of the WSL home |
| `db-backups` | `/var/lib/db-backups-mirror` | age-encrypted nightly DB dumps (second copy of R2 `db-backups`) |
| `r2-buckets` | `/var/lib/r2-buckets-mirror/current` | the 12 other R2 buckets (plain text at home: crypt matters here) |

## How it behaves

- `rclone sync` per source into `<name>/current`. A file that changed or was
  deleted at home moves to `<name>/versions/<run_id>/`; version folders older
  than 35 days (`VERSION_KEEP_DAYS`) are removed, by folder name.
- A source that is missing, a symlink, or empty fails the run and is not
  touched on the remote (guards against an unmounted backup disk).
- Version folders are pruned only after a run where every source synced.
- Files named `*.dat` / `*.tmp` (vzdump archives still being written) are skipped.
- Sundays (or `FULL_CHECK=1`): `rclone cryptcheck` compares every local file
  with the encrypted copy.
- Upload limit `OFFSITE_BWLIMIT` (default `6M` = 6 MiB/s) so playit/Minecraft
  and the home upstream stay usable.
- Result: journal of `offsite-backup.service`, `/var/lib/offsite-backup/last-run`
  and `last-success` (UTC time of the last fully good run).
- Google Drive deletes go to the Drive trash (emptied by Google after 30 days).

## Keys: keep them off-site

The crypt password and salt (password2) are the only way to read this copy.
`/etc/offsite-backup/rclone.conf` on beelink holds them only obscured, and it
burns with the house. Store both in the owner's password manager (off-site),
together with the restic password of `wsl-restic`. Without them the off-site
copy is useless.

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

1. `n` new remote, name `gdrive`, storage `drive`. Leave `client_id` and
   `client_secret` empty. Scope: `drive.file` (rclone sees only the files it
   created). Leave `root_folder_id` and `service_account_file` empty, no
   advanced config. "Use web browser to automatically authenticate?" → `n`;
   run the printed `rclone authorize "drive" "…"` on the Mac, sign in, paste
   the token back. Shared drive → `n`.
2. `n` new remote, name `gdrive-crypt`, storage `crypt`, remote
   `gdrive:homelab-offsite`, `filename_encryption` standard,
   `directory_name_encryption` true. Password: generate (`g`) or type one;
   salt (password2): generate too. Save both in the password manager before
   leaving the screen.
3. `chmod 600 /etc/offsite-backup/rclone.conf`

First run, detached so SSH can drop. It is slow because of the file count, not the
size: Google Drive creates only about 1-2 files a second, so the first copy of
`r2-buckets` (about 53,000 small files) takes most of a day (2026-12-07: ~13 h for
25 GB). Later runs upload only what changed:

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
- Test: `/usr/local/bin/offsite-backup-alert.sh test`

Install (with the files above):

```bash
install -m 755 offsite-backup-alert.sh /usr/local/bin/
install -m 644 offsite-backup-alert.service offsite-backup-check.service offsite-backup-check.timer /etc/systemd/system/
systemctl daemon-reload
systemctl enable --now offsite-backup-check.timer
```

## Restore

```bash
rclone --config /etc/offsite-backup/rclone.conf lsf gdrive-crypt:
rclone --config /etc/offsite-backup/rclone.conf copy gdrive-crypt:vzdump-beelink/current/<file> /var/tmp/restore/
```

On a new machine: install rclone, recreate both remotes with the same crypt
password and salt from the password manager (Google sign-in again), then copy.
