# secrets-export receiver (beelink)

WSL's weekly job `ai-stack-secrets-export` (ai-stack `bin/secrets-export.sh`, Sunday 03:10)
sends an age-encrypted copy of every Infisical secret to beelink. Since 2026-12-12 it no longer
logs in as root: it uses its own key, which can only run `secrets-export-receive`.

| Item | Value |
|---|---|
| User on beelink | `secretsexport` (system user, shell `/bin/bash` because the forced command runs through it; home `/var/lib/secrets-export-home`) |
| Data | `/var/lib/secrets-export/infisical-<stamp>.tar.age`, dir 0700, owned by `secretsexport` (root can read it) |
| Key on WSL | `~/.ssh/secrets_export_ed25519` (no passphrase: the job runs unattended) |
| Key line on beelink | `~secretsexport/.ssh/authorized_keys`: `command="/usr/local/sbin/secrets-export-receive 26",from="192.168.152.13,100.71.56.105",restrict ssh-ed25519 ... secrets-export@msi-desktop-wsl-ubuntu` |
| Keeps | at least the newest 26 (the number in the key line); older ones are deleted only once over 183 days old; at most 100 files |

The key can do one thing: `put <stamp> <sha256>` with the file on stdin. The receiver stores it
only if the bytes match the checksum and start with the age header. A stolen key can add files to
this one folder (50 MiB each, 100 at most) and nothing else: it cannot read, overwrite or push
out an export younger than 183 days.

## Install or reinstall (root on beelink)

```sh
install -m 0755 -o root -g root secrets-export-receive /usr/local/sbin/secrets-export-receive
id secretsexport >/dev/null 2>&1 || useradd --system --create-home --home-dir /var/lib/secrets-export-home \
  --shell /bin/bash --comment 'encrypted Infisical exports from WSL' secretsexport
install -d -m 0700 -o secretsexport -g secretsexport /var/lib/secrets-export
chown secretsexport:secretsexport /var/lib/secrets-export/*.tar.age
install -d -m 0700 -o secretsexport -g secretsexport ~secretsexport/.ssh
# then put the key line above in ~secretsexport/.ssh/authorized_keys (0600, owned by secretsexport)
```

The shell must be a real one (`/bin/bash`): sshd runs the forced command through it, and
`nologin` would refuse. The key line's `command=` and `restrict` still allow nothing else, and the
user has no password, so it cannot log in any other way (same as `hostcfgpush`).

## Check

From WSL: `ssh -i ~/.ssh/secrets_export_ed25519 secretsexport@192.168.152.10 hello` must answer
`usage: put ...`. A real run: `systemctl --user start ai-stack-secrets-export.service`, then
`journalctl --user -u ai-stack-secrets-export -n 3` shows `ok=true`.

## Restore

See the header of ai-stack `bin/secrets-export.sh`. The age private key is not on any machine.
