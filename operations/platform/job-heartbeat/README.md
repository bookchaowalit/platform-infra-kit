# Job heartbeat

`job-heartbeat.sh` tells the uptime monitor (Worker `solo-empire-monitor`) how a
systemd job's last run ended. A unit calls it from `ExecStopPost=`, which
systemd runs after every run, good or bad:

```ini
ExecStopPost=-/usr/local/bin/job-heartbeat <job>
```

It posts `{"ok":true,"failed":[]}` when `SERVICE_RESULT` is `success`, and
otherwise `{"ok":false,"failed":["run:<result>-<status>"]}` (for example
`run:exit-code-1`, `run:timeout`, `run:signal-term`) to
`https://monitor.bookchaowalit.com/heartbeat/<job>`. The monitor alerts when a
failed run repeats (`failuresBeforeAlert`) or when no report arrives within the
job's `maxAgeHours` (`src/targets.ts` in platform-uptime-worker). Every job here
must also be in that list, and in the hub registry
`repository-catalog/registries/scheduled-jobs.yaml`.

The script always exits 0, so a monitor outage never marks the job failed. A
job that runs only when a condition holds (`ConditionPathExists=`) sends nothing
when it is skipped: that shows as late, not as failed.

## Token

The monitor's `HEARTBEAT_TOKEN` (Infisical `/monitoring`), first found wins:

1. `HEARTBEAT_TOKEN` in the environment;
2. the `HEARTBEAT_TOKEN=` line of `$JOB_HEARTBEAT_ENV`, default
   `/etc/host-heartbeat/env` (root, mode 600; host-heartbeat already uses it),
   read with `sed`, never sourced;
3. `infisical run --path /monitoring` when `infisical` is on `PATH` (WSL user
   units: `~/.local/bin/infisical`). It first reads
   `~/.config/solo-empire/environment.sh` for `INFISICAL_PROJECT_ID`, as
   wsl-backup does; without it `infisical run` finds no project.

The token never reaches argv or the output: curl reads the header from a config
on stdin.

## Jobs that use it

| Job (heartbeat) | Host | Unit | maxAgeHours |
|---|---|---|---|
| `host-config-backup` | beelink | `host-config-backup.service` (22:30 UTC) | 26 |
| `offsite-backup` | beelink | `offsite-backup-check.service` (05:00 UTC): fails when the last good off-site run is over 30 h old | 26 |
| `prod-storage` | WSL | `prod-storage.service` (user) | 50 |
| `mc-world-backup` | beelink | `mc-backup-pull.service` (22:00 UTC): fails when VM 130's newest world backup is 12 h old or more (`../mc-backup-pull/`) | 26 |
| `neon-standby` | beelink | `neon-standby.service` (21:00 UTC): restores new Neon dumps into CT 150 and checks row counts; fails on a bad target or while the standby is promoted (`../neon-standby/`) | 26 |
| `platform-config-backup` | WSL | `platform-config-backup.service` (user, 02:10 local): encrypted export of Infisical secrets, Railway, Cloudflare, Vercel and Render settings; fails on a failed part or a count below 80 % of the night before (`../platform-config-backup/`) | 50 |
| `solo-empire-snapshot` | WSL | `solo-empire-snapshot.service` (user, from the hub) via the drop-in `solo-empire-snapshot-heartbeat.conf` | 50 |

WSL jobs get 50 h because the machine may be off for a day.

## Install

beelink (root):

```bash
install -m 755 job-heartbeat.sh /usr/local/bin/job-heartbeat
install -m 644 ../host-config-backup/host-config-backup.service /etc/systemd/system/
install -m 644 ../offsite-backup/offsite-backup-check.service /etc/systemd/system/
install -m 755 ../offsite-backup/offsite-backup-alert.sh /usr/local/bin/
systemctl daemon-reload
```

WSL (user):

```bash
install -m 755 job-heartbeat.sh ~/.local/bin/job-heartbeat
install -m 644 ../../production/wsl/systemd/prod-storage.service ~/.config/systemd/user/
install -D -m 644 solo-empire-snapshot-heartbeat.conf \
  ~/.config/systemd/user/solo-empire-snapshot.service.d/heartbeat.conf
systemctl --user daemon-reload
```

Check a unit by hand: `systemctl start <unit>`, then `journalctl -u <unit> -n 5`
shows `job-heartbeat <job>: sent ...`, and the monitor's KV key `hb:<job>` holds
the new report.

## Test

`bash job-heartbeat_test.sh` (fake curl and infisical; no network, no token).
Without sending: `JOB_HEARTBEAT_DRY=1 SERVICE_RESULT=success ./job-heartbeat.sh demo`.
