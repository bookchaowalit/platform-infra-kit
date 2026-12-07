# Docker build cache cleanup (Fedora)

The two CI runners (`ci-runner-local`, `ci-runner-local-2`) build images with
the host's Docker, and BuildKit keeps every layer as build cache until it is
deleted. On 2026-12-08 the cache was 7.2 GB (2.1 GB unused).

`docker-cache-prune.timer` (user unit, Sunday 04:00 Asia/Bangkok, catch-up)
runs `docker builder prune --force --filter until=168h`: it deletes build cache
not used for 7 days. Images, containers, volumes and the registry
(`solo-empire-registry`, 357 MB on 2026-12-08, no garbage collection needed yet)
are not touched. The next build after a cleanup may be slower.

Nothing reports this job: a failed run only lets the cache grow, and
`host-heartbeat` reports the disk when it passes 90 %.

## Install (Fedora, as the user that runs Docker)

```bash
install -D -m 644 docker-cache-prune.service docker-cache-prune.timer -t ~/.config/systemd/user/
systemctl --user daemon-reload && systemctl --user enable --now docker-cache-prune.timer
systemctl --user start docker-cache-prune.service && journalctl --user -u docker-cache-prune -n 10
```
