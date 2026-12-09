# Mac mini disk tidy

Monthly cleanup on the Mac mini (`mac-mini-macos`). Checked on 2026-12-09:
personal files on the Mac total under 7 GB. Most of the disk goes to macOS
(including a downloaded update waiting to install), applications and System
Data. Moving files to the file server therefore saves little. This job keeps
the caches that rebuild themselves from piling up, and reports the rest.

## What it does

`mac-disk-tidy`, run by launchd agent `com.bookchaowalit.disk-tidy` on the 1st
of each month at 10:00. A Mac that is asleep then runs it when it wakes.

- `brew cleanup -s --prune=all`: removes cached Homebrew downloads; installed
  packages stay.
- `npm cache clean --force`.
- Lists files and folders in `~/Downloads` older than 30 days. **It deletes
  nothing there**: the owner moves them to the file server or deletes them.
- Shows a macOS notification with the space freed and the space left. The text
  starts with `LOW SPACE` when the Data volume is 85% full or more.
- Log: `~/Library/Logs/disk-tidy.log`.

Space freed may not show up in `df` at once: Time Machine local snapshots
(hourly, kept 24 h) hold deleted blocks until they expire.

It leaves `~/.cache` alone (it holds the knowledge snapshots and Codex
runtimes), as well as browser caches and Time Machine snapshots (macOS purges
those itself when space runs low).

## Install

On the Mac mini:

```bash
install -m 755 mac-disk-tidy ~/.local/bin/
sed "s|HOME_DIR|$HOME|g" com.bookchaowalit.disk-tidy.plist > ~/Library/LaunchAgents/com.bookchaowalit.disk-tidy.plist
launchctl bootstrap gui/$(id -u) ~/Library/LaunchAgents/com.bookchaowalit.disk-tidy.plist
```

Run it by hand: `~/.local/bin/mac-disk-tidy`.
