# Mac mini (mac-mini-macos) jobs and helpers

Copies of the Mac's own launchd jobs and scripts that had no other home in a
repository (audit MAC-12 and DOC-11, 2026-12-11). Jobs that already have their own
folder stay there: `host-heartbeat`, `host-config-backup` (host-config-push),
`mac-disk-tidy`, `mac-photos-push`.

| File | Installed at | What it does |
|---|---|---|
| `pull-knowledge-snapshots` | `~/.local/bin/` | Copies the knowledge store snapshots from WSL every 2 h and pulls the hub clone. Exits 1 (job failed, host-heartbeat reports it) when the WSL copy is stale |
| `com.bookchaowalit.knowledge-snapshots.plist` | `~/Library/LaunchAgents/` | Runs the script above every 2 h. Log `~/Library/Logs/knowledge-snapshots.log` |
| `wake-msi` | `~/.local/bin/` | Wakes the MSI PC with Wake-on-LAN and waits until WSL answers SSH (`--no-wait` to skip waiting). Needs the Mac on the home LAN |
| `com.bookchaowalit.mount-files.plist` | `~/Library/LaunchAgents/` | Mounts the CT 110 SMB share at `/Volumes/files` at login (Keychain holds the password) |
| `com.bookchaowalit.rclone-r2.plist` | `~/Library/LaunchAgents/` | Read-only R2 mount at `~/R2` (`rclone nfsmount r2-all:`, rclone config holds the keys) |
| `com.bookchaowalit.claude-remote-control.plist` | `~/Library/LaunchAgents/` | Keeps `claude remote-control` running. Restarting it ends live remote sessions |

## Rebuild the Mac

1. Restore from Time Machine, or install Homebrew, `claude`, `rclone`, `codex`.
2. Copy the scripts to `~/.local/bin/` and `chmod +x` them.
3. Copy the plists to `~/Library/LaunchAgents/` and run
   `launchctl bootstrap gui/$(id -u) ~/Library/LaunchAgents/<file>.plist` for each.
4. Install the jobs from the other folders listed above.
5. Check: `launchctl list | grep bookchaowalit` shows every job, and
   `~/Library/Logs/*.log` have new lines.
