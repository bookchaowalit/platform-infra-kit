# Node heartbeat

Every 30 minutes each Proxmox node tells the uptime monitor (Worker
`solo-empire-monitor`, repository `platform-uptime-worker`) that it is alive.
Before this, a dead beelink was noticed only when its daily backup heartbeats
went stale (26-30 h), and nothing noticed a dead asus-pve. The node mails
(Proxmox notifications) cannot report a node that is off or offline, so the
alert has to come from outside.

| Node | Heartbeat | Extra mounts checked | Guests that must run |
|---|---|---|---|
| beelink | `host-beelink` | `/mnt/backup-vzdump`, `/mnt/pve/backup-s14` | CT 110 (files), VM 140 (Home Assistant); VM 130 (Minecraft) left out while it is off on purpose (2026-12-10) |
| asus-pve | `host-asus-pve` | `/mnt/backup-from-beelink`, `/mnt/pve/backup-beelink` | VM 201 (freelance dev), VM 210 (CI runners, since 2026-12-10) |

## What it reports

`host-heartbeat.sh` posts `{"ok":true|false,"failed":[...]}` to
`https://monitor.bookchaowalit.com/heartbeat/<job>`:

- `unit:<name>`: a failed systemd unit (this unit is left out);
- `disk:<mount>-<n>pct`: root or an extra mount at or over `DISK_LIMIT` (90 %);
- `disk:<mount>-not-mounted` / `-unreadable`: a listed mount is missing or hangs (20 s limit);
- `guest:<vm|ct><id>-<state>`: a guest in `EXPECT_GUESTS` is not running (`-stopped`, `-paused`,
  `-missing` when it does not exist on this node; `guest:bad-config` for an entry that is not
  `vm:<id>` or `ct:<id>`). Added 2026-12-07: before, a stopped Minecraft VM alerted nobody and a
  stopped CT 110 showed up only as stale backups after 26 h. Nightly vzdump uses snapshot mode, so
  backups do not stop guests. To stop a guest on purpose, remove it from `EXPECT_GUESTS` first.

Tests (fake systemctl, qm, pct and curl): `bash host-heartbeat_test.sh`.

The monitor sends Telegram:

- `ok:false` two runs in a row (one hour): the failed list; a different list alerts again;
- no report for 2-4 h (node off, network or power down): stale alert, reminder every 6 h;
- a recovery message once it reports ok again.

## Install (root, on each node)

```bash
install -m 755 host-heartbeat.sh /usr/local/bin/
install -m 644 host-heartbeat.service host-heartbeat.timer /etc/systemd/system/
install -d -m 700 /etc/host-heartbeat
install -m 600 env.example /etc/host-heartbeat/env   # then set the token, job and mounts
systemctl daemon-reload && systemctl enable --now host-heartbeat.timer
systemctl start host-heartbeat.service && journalctl -u host-heartbeat.service -n 3
```

The token is the monitor's `HEARTBEAT_TOKEN` (Infisical `/monitoring`). On
beelink it is the same value as `/etc/db-backups-mirror/env`. Never print it.

## Install without root (fedora, `host-fedora`)

`sudo` on fedora needs the owner's password, so there it runs as a user timer
(linger is on, so it runs without a login). `systemctl --failed` still lists
the system units; the user units of the data jobs have their own heartbeats.

```bash
install -m 755 host-heartbeat.sh ~/.local/bin/
install -d -m 700 ~/.config/host-heartbeat
install -m 600 env.example ~/.config/host-heartbeat/env   # HEARTBEAT_JOB=host-fedora, EXTRA_MOUNTS=""
# user units: as host-heartbeat.service/.timer, plus
#   Environment=HOST_HEARTBEAT_ENV=%h/.config/host-heartbeat/env
#   ExecStart=%h/.local/bin/host-heartbeat.sh   and WantedBy=timers.target
systemctl --user daemon-reload && systemctl --user enable --now host-heartbeat.timer
systemctl --user start host-heartbeat.service && journalctl --user -u host-heartbeat.service -n 3
```

## Mac mini (`host-mac-mini`, launchd)

`host-heartbeat-macos.sh` does the same for the Mac mini (no sleep, restarts
after a power cut). It reports, every 30 min from user agent
`com.bookchaowalit.host-heartbeat`:

- `job:<label>`: a `com.bookchaowalit.*` launchd job whose last run exited non-zero;
- `job:<label>-not-running`: a KeepAlive job in `EXPECT_RUNNING` (Remote Control, R2 mount) with no process;
- `job:knowledge-snapshots-stale`: the snapshot log not written for 5 h (`FRESH_LOGS`);
- `disk:root-Npct`, `disk:files-not-mounted`, `disk:r2-not-mounted`.

- `backup:timemachine-stale` (no completed backup for 26 h, `TM_MAX_HOURS`), `-off` (auto backup off), `-unreadable`.
  Read with `defaults read` (through cfprefsd), so no Full Disk Access is needed.

```bash
install -m 755 host-heartbeat-macos.sh ~/.local/bin/host-heartbeat-macos
install -d -m 700 ~/.config/host-heartbeat
# ~/.config/host-heartbeat/env (0600): HEARTBEAT_TOKEN, HEARTBEAT_JOB=host-mac-mini,
#   EXPECT_RUNNING, EXTRA_MOUNTS="/Volumes/files $HOME/R2", FRESH_LOGS="knowledge-snapshots=$HOME/Library/Logs/knowledge-snapshots.log=5"
HOST_HEARTBEAT_DRY_RUN=1 ~/.local/bin/host-heartbeat-macos   # prints the result, sends nothing
cp com.bookchaowalit.host-heartbeat.plist ~/Library/LaunchAgents/
launchctl bootstrap gui/$(id -u) ~/Library/LaunchAgents/com.bookchaowalit.host-heartbeat.plist
tail -2 ~/Library/Logs/host-heartbeat.log
```

## Check and remove

- Last run: `journalctl -u host-heartbeat.service -n 5`; the monitor's view:
  `curl -s -H "Authorization: Bearer $MONITOR_TOKEN" https://monitor.bookchaowalit.com/status`.
- Pause (planned maintenance longer than 2 h): expect one stale alert, or stop
  the timer and remove the job from `src/targets.ts` in the Worker.
- Remove: `systemctl disable --now host-heartbeat.timer`, delete the files above.
