# Paperclip pilot (fedora)

[Paperclip](https://github.com/paperclipai/paperclip) (MIT) shows and runs a team of AI agents: org chart,
tasks, budgets, approvals. Pilot since 2026-12-22, to see whether it can replace the dashboards we would
otherwise build. It owns no goals or tasks: those stay in the Tasks and Goals APIs.

On 2026-12-22 the open tasks were copied in as unassigned backlog with `import_tasks.py` (label
`empire-task=<number>`; tasks with the same title become one). The copies do not follow later changes.
Budgets count dollars only: an agent on a subscription never reaches one.

- Rootless podman user unit on fedora, apart from Docker, the CI runners and the registry.
- Open it on the Mac at <http://localhost:3100>; launchd job `com.bookchaowalit.paperclip-tunnel` keeps an SSH
  tunnel up. The port is bound to fedora's loopback only.
- On the owner's phone (Tailscale on): <https://mac-mini-macos.tailcb0ac1.ts.net>, served by the Mac with
  `tailscale serve --bg --https=443 http://127.0.0.1:3100` (undo: `tailscale serve --https=443 off`). Never `funnel`.
- Sign-up is closed; the owner's account is the only one.
- Data (database, hourly dumps kept 7 days) is in the podman volume `paperclip-data`. There is no copy
  off this machine yet: keep nothing in it that matters.

## Rules

- Keep the `Network=` and `DNS=` lines: they keep agents in the container away from our own machines.
- `codex-requirements.toml` is mounted read-only at `/etc/codex/requirements.toml`: Codex cannot use the apps
  connected to the ChatGPT account, such as Gmail (upstream advisory GHSA-gqqj-85qm-8qhf). Keep it; after an image
  update check `podman exec -u node paperclip codex features list` still shows `apps` false.
- The owner connected an OpenAI subscription on 2026-12-22. No `gh` login, home folder, Docker socket or empire
  token goes in until the owner says so.
- Never switch to `local_trusted` mode (GHSA-x8hx-rhr2-9rf7).
- The existing agent jobs (`agent-tasks`, `agent-automerge`) stay in charge; give Paperclip no task they can
  also pick up.

## Install or update

```bash
secret ensure /homelab PAPERCLIP_BETTER_AUTH_SECRET
secret ensure /homelab PAPERCLIP_TOOL_SIGNING_SECRET
secret run --from /homelab:PAPERCLIP_BETTER_AUTH_SECRET,PAPERCLIP_TOOL_SIGNING_SECRET -- bash push-keys.sh
ssh fedora-ts mkdir -p .config/paperclip
scp codex-requirements.toml fedora-ts:.config/paperclip/
scp paperclip.container fedora-ts:.config/containers/systemd/
ssh fedora-ts 'systemctl --user daemon-reload && systemctl --user restart paperclip'
```

On the Mac, copy the plist to `~/Library/LaunchAgents/` and run
`launchctl bootstrap gui/$(id -u) ~/Library/LaunchAgents/com.bookchaowalit.paperclip-tunnel.plist`.

To update: read the release notes and advisories, take the digest of the image tagged `sha-<release commit>`, check
it with `gh attestation verify oci://ghcr.io/paperclipai/paperclip@<digest> --owner paperclipai`, change `Image=`.

After any change, check from inside the container that our machines are out of reach and the internet is not:

```bash
ssh fedora-ts 'podman exec -u node paperclip bash -c "for t in 100.71.56.105/22 192.168.152.12/22 github.com/443; do timeout 5 bash -c \"</dev/tcp/\$t\" 2>/dev/null && echo reach \$t || echo blocked \$t; done"'
```

## Remove

`systemctl --user stop paperclip`, delete the unit file, `podman volume rm paperclip-data`,
`podman secret rm paperclip-better-auth-secret paperclip-tool-signing-secret`, and on the Mac
`launchctl bootout gui/$(id -u)/com.bookchaowalit.paperclip-tunnel`.
