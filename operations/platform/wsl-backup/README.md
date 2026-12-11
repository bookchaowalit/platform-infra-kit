# WSL home backup

Every night the workstation (`msi-desktop-wsl-ubuntu`, WSL2) backs up its home directory with restic to
beelink (`/mnt/backup-vzdump/wsl-restic`, SFTP as the restricted `wslbackup` user). The repository and
password are described in `../HOMELAB-INVENTORY.md`. This is the only backup of the repository clones
and local state on WSL.

| File | Installed as |
|---|---|
| `wsl-backup.sh` | `~/.local/bin/wsl-backup` |
| `wsl-backup.service`, `wsl-backup.timer` | `~/.config/systemd/user/` |
| `.wslconfig`, `wsl-boot-setup.ps1`, `wol-fix.ps1` | Windows `C:\Users\bookchaowalit\` (copies; the live files are on Windows) |

`~/.local/bin/restic-beelink` (repository, SSH key and password file) and
`~/.config/restic/excludes.txt` stay on the host; they are not in this repository.

## What it does

0. Saves state that lives outside `~` into `~/backups/wsl-system/` (audit WSL-09, 2026-12-11):
   `apt-mark showmanual`, `dpkg --get-selections`, a tar of the readable `/etc` files, and the
   Windows-side `.wslconfig`, `wsl-boot-setup.ps1` and `wol-fix.ps1` (copies kept here too). A missing
   piece is a warning, not a failure. Rebuild: `sudo dpkg --set-selections < dpkg-selections.txt &&
   sudo apt-get dselect-upgrade`.
1. `restic backup ~` with three tries (the first Tailscale connection after idle can time out).
   Exit code 3 (snapshot made, some files unreadable) counts as a success with a warning.
2. `restic forget`: keep 7 daily, 4 weekly, 6 monthly.
3. Sundays: `restic prune` and `restic check`.

Every step runs even when an earlier one failed. The timer runs at 02:30 (up to 15 min later) and
catches up after the machine was off (`Persistent=true`).

## Heartbeat

At the end it posts `{"ok":..,"failed":[..],"warnings":[..]}` to heartbeat `wsl-backup` of the uptime
monitor (`platform-uptime-worker`). `failed` names the step and its exit code, such as
`backup:exit-1` or `check:exit-1`. The token comes from Infisical `/monitoring` through `infisical run`
and is never printed or put on a command line.

The monitor sends Telegram:

- `ok:false`: at once, with the failed steps;
- no report for 50 h (two nights missed): a stale alert. When Windows is off, the `workstation-cron`
  heartbeat alerts first, after 2-4 h.

## Install or update

```bash
install -m 755 wsl-backup.sh ~/.local/bin/wsl-backup
install -m 644 wsl-backup.service wsl-backup.timer ~/.config/systemd/user/
systemctl --user daemon-reload
systemctl --user enable --now wsl-backup.timer
```

Run once by hand and follow the log:

```bash
systemctl --user start wsl-backup.service && journalctl --user -u wsl-backup.service -n 20 --no-pager
```

Tests (fake restic, no heartbeat sent): `bash wsl-backup_test.sh`.
