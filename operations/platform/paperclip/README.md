# Paperclip pilot (fedora)

[Paperclip](https://github.com/paperclipai/paperclip) (MIT) shows and runs a team of AI agents: org chart,
tasks, budgets, approvals. Pilot since 2026-12-22, to see whether it can replace the dashboards we would
otherwise build. It owns no goals or tasks: those stay in the Tasks and Goals APIs.

On 2026-12-22 the open tasks were copied in as unassigned backlog. The copies do not follow later changes.
Budgets count dollars only: an agent on a subscription never reaches one.

- Rootless podman user unit on fedora, apart from Docker, the CI runners and the registry.
- Open it on the Mac at <http://localhost:3100>; launchd job `com.bookchaowalit.paperclip-tunnel` keeps an SSH
  tunnel up. The port is bound to fedora's loopback only.
- On the owner's phone (Tailscale on): <https://mac-mini-macos.tailcb0ac1.ts.net>, served by the Mac with
  `tailscale serve --bg --https=443 http://127.0.0.1:3100` (undo: `tailscale serve --https=443 off`). Never `funnel`.
- Sign-up is closed; the owner's account is the only one. On an empty volume, start once with
  `PAPERCLIP_AUTH_DISABLE_SIGN_UP=false`, make the owner's account, then set it back.
- Data (database, hourly dumps kept 7 days) is in the podman volume `paperclip-data`. There is no copy
  off this machine yet: keep nothing in it that matters.

## Rules

- Keep `paperclip.pod` (its `Network=`, `--dns` and `ExecStartPost=` lines), the `Pod=` line and `egress.nft`: they
  keep agents in the container away from our own machines. `Network=` leaves only the Wi-Fi way out; `egress.nft`
  refuses every private address (the LAN, the tailnet) in the pod's network namespace, where the container cannot
  change it. The rules load before Paperclip starts; if they do not load, it does not start.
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
ssh fedora-ts mkdir -p .config/paperclip .config/containers/systemd
scp codex-requirements.toml egress.nft fedora-ts:.config/paperclip/
scp paperclip.pod paperclip.container fedora-ts:.config/containers/systemd/
ssh fedora-ts 'systemctl --user daemon-reload && systemctl --user stop paperclip && systemctl --user restart paperclip-pod && systemctl --user start paperclip'
```

On the Mac, copy the plist to `~/Library/LaunchAgents/` and run
`launchctl bootstrap gui/$(id -u) ~/Library/LaunchAgents/com.bookchaowalit.paperclip-tunnel.plist`.

To update: read the release notes and advisories, take the digest of the image tagged `sha-<release commit>`, check
it with `gh attestation verify oci://ghcr.io/paperclipai/paperclip@<digest> --owner paperclipai`, change `Image=`.

After any change, check from inside the container that our machines (fedora's tailnet and LAN addresses, another
machine on the LAN, the router) are out of reach and the internet is not: four `blocked`, then one `reach`.

```bash
ssh fedora-ts 'podman exec -u node paperclip bash -c "for t in 100.71.56.105/22 192.168.152.12/22 192.168.152.10/22 192.168.152.1/80 github.com/443; do timeout 5 bash -c \"</dev/tcp/\$t\" 2>/dev/null && echo reach \$t || echo blocked \$t; done"'
```

## Remove

On fedora: `systemctl --user stop paperclip paperclip-pod`, delete the two unit files and `~/.config/paperclip/`, then
`systemctl --user daemon-reload`, `podman volume rm paperclip-data` and
`podman secret rm paperclip-better-auth-secret paperclip-tool-signing-secret`.

On the Mac, so that the tunnel does not come back at login and nothing else on port 3100 is served to the tailnet:

```bash
launchctl bootout gui/$(id -u)/com.bookchaowalit.paperclip-tunnel
rm ~/Library/LaunchAgents/com.bookchaowalit.paperclip-tunnel.plist
tailscale serve --https=443 off
tailscale serve status   # shows no proxy to 127.0.0.1:3100
```
