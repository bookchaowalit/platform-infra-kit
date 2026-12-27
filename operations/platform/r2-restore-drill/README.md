# Restore drill of the R2 data buckets

A backup counts only once it has been restored. The database dumps and the Proxmox guests have their own
monthly drills (`platform-db-backup`, `../guest-restore-drill`). This one covers the files: the R2 buckets
(data lake, media, bot state) that beelink mirrors every night and copies, encrypted, to Google Drive.

It reads the **off-site** copy on purpose. That is the copy left when both the house and the Cloudflare
account are gone, so the drill also proves the Google sign-in and the encryption password on this host.

## What one run does

1. Reads `/var/lib/offsite-backup/last-run`. It fails when that run could not copy the buckets or began more
   than 3 days ago. A run that was only slow is fine: its data is there.
2. For each bucket in `/etc/r2-buckets-mirror/buckets`, picks up to 60 files: the newest 20, the rest at
   random. A smaller bucket is restored whole. Files that changed since the off-site run, and files over
   50 MB, are left out.
3. Downloads them from Google Drive into a private folder under `/var/tmp`, decrypted.
4. Compares each file with the home mirror (SHA-256), then looks whether it is what its name says. JSON and text
   are read whole; Parquet, pictures and PDF are checked by their start and end only. An empty file is fine when
   the original is empty: some are only markers.
5. Removes the folder, writes `/var/lib/r2-restore-drill/last-run.json` and exits 1 on any problem. The unit has
   its own `/var/tmp`, so nothing decrypted stays even when it is killed.

It only reads. It never writes to R2, Google Drive or the mirror. Object names can hold LINE or Telegram ids,
so the log names buckets and counts, never objects.

A failed unit shows up in the `host-beelink` heartbeat within 30 minutes, and that reaches the owner.

First run, 2026-12-28: 325 files from 12 buckets came back in 312 seconds and matched (the 13th, `platform-media`, is empty).

## What it does not prove

- Not every file: a large bucket is sampled. `rclone cryptcheck` compares all of them on Sundays.
- Not that every picture or Parquet file can be decoded: both copies could hold the same broken file.
- Not the way back into R2. To restore for real, copy into a **new** bucket and check it before anything
  uses it (`platform-db-backup` `docs/runbook.md`, "Data buckets").
- Not a bucket that is missing from the list. Compare the list with the account's buckets when one is added.

## Install (beelink, as root)

```bash
install -m 755 r2-restore-drill.py /usr/local/bin/
install -m 644 r2-restore-drill.service r2-restore-drill.timer /etc/systemd/system/
systemctl daemon-reload && systemctl enable --now r2-restore-drill.timer
```

Undo: `systemctl disable --now r2-restore-drill.timer`, then remove the three files.

## Run by hand

```bash
systemctl start --no-block r2-restore-drill.service
journalctl -fu r2-restore-drill.service
```

Tests: `python3 r2_restore_drill_test.py` (made-up buckets, no network).

## When it fails

| It says | Meaning | First step |
|---|---|---|
| `offsite:too-old`, `offsite:no-run` | the nightly copy did not run | `systemctl status offsite-backup.service` |
| `offsite:r2-buckets-failed` | the copy ran but not for the buckets | the journal of `offsite-backup.service` |
| `<bucket>:N-missing` | files the copy should hold are not there | run `FULL_CHECK=1 offsite-backup.sh`; do not prune anything until it is understood |
| `<bucket>:N-different` | the copy is not what home holds | compare both with R2 before trusting either |
| `<bucket>:N-unreadable` | both copies agree and the file is broken | the program that wrote it, then older copies under `versions/` |
| `<bucket>:gone` | it had files in the last run and has none at home now | was it taken off the mirror list on purpose? Else the mirror disk and `versions/` |
| `<bucket>:copy-error`, every bucket missing | Google sign-in or crypt password | `../offsite-backup/README.md`, "Keys: kept in Infisical" |
