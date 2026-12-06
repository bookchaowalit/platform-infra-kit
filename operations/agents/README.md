---
title: AI agent manuals
status: evidence
tags: [operations, agents]
updated: 2026-12-06
---

# AI agent manuals

The manuals that AI coding agents (Claude Code, Codex) read on each personal
machine. This folder is the source of truth: edit a manual here, review it in a
pull request, then install it with `install.sh`. No manual holds credentials.
The [homelab inventory](../platform/HOMELAB-INVENTORY.md) section "AI setup"
explains how the pieces fit together.

| File | Installed to | Agents find it through |
|---|---|---|
| `hosts/mac-mini-macos/OPERATOR.md` | Mac mini `~/.config/agents/OPERATOR.md` | symlinks `~/.claude/CLAUDE.md` and `~/.codex/AGENTS.md` |
| `hosts/beelink/AGENTS.md` | beelink `/root/AGENTS.md` | `/root/CLAUDE.md` = `@AGENTS.md` |
| `hosts/asus-pve/AGENTS.md` | S14 `/root/AGENTS.md` | `/root/CLAUDE.md` = `@AGENTS.md` |
| `hosts/fedora/AGENTS.md` | fedora `~bookchaowalit/AGENTS.md` | `~bookchaowalit/CLAUDE.md` = `@AGENTS.md` |

WSL is not listed: its manual is the empire hub's own `AGENTS.md`, kept in the
hub repository.

## Check and install

`install.sh` reaches beelink, asus-pve and fedora over SSH (aliases from
`~/.ssh/config`), so it runs from WSL or the Mac.

```bash
./install.sh                       # check every target, show differences
./install.sh --check fedora        # check one target
./install.sh --install beelink     # copy the repository version to beelink
```

`--install` keeps a dated backup (`*.bak-YYYYMMDD-HHMMSS`) of every file it
replaces. Exit status: `0` all match, `1` differences found, `2` a host was
unreachable or a step failed.

The Mac has no SSH server, so the `mac` target only works when the script runs
on the Mac. From the Mac, copy this folder over from WSL first:

```bash
rsync -a --delete wsl:code/bookchaowalit-empire/repositories/github/bookchaowalit/public/book-apps/tools/platform-infra-kit/operations/agents/ ~/.cache/agents-manuals/ && ~/.cache/agents-manuals/install.sh --check
```

The clone must have this folder checked out (a branch that contains it); otherwise
use the path of a worktree that does.

## When a host copy was edited by hand

`./install.sh --check` shows the change as `-` lines. Copy the change into the
file here and commit it before running `--install`, or the next install
overwrites it (the backup file keeps the old copy).
