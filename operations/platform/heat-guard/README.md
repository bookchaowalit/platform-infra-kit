# Heat guard (Fedora)

On 2026-12-31 the laptop reset itself 14 times. Every reset was started by its keyboard controller
(`KB_RST_L was tripped`), and in all 14 the last `asus_wmi: Unknown key code 0x6d` in the kernel log came
102 to 180 seconds before the log ended. Another ASUS laptop shows the same pattern
([report](https://discuss.cachyos.org/t/asus-ux5406sa-hard-power-offs-preceded-by-wmi-event-0x6d-lid-opening-workaround-observed/37033)),
and a proposed [kernel patch](https://lkml.iu.edu/2603.2/00843.html) names the code a thermal event. ASUS does not
document it, so "heat protection" is the best explanation, not a proven one. Many warnings pass without a reset.

`heat_guard.py` (user service `heat-guard.service`) pauses `ci-runner-local` when that warning comes, for at least
4 minutes and until the processor is at 60 C or below, never more than 8 minutes (GitHub gives a silent runner up
after about 10). Jobs go on where they were. It writes temperature and load every 10 seconds to
`~/.local/state/heat-guard/log.jsonl`. It cannot pause the image builds of the user `ci-docker`.

Those builds are held to 1.5 of the 8 processor threads instead (owner, 2026-12-31; it stays after a restart):
`sudo systemctl set-property user-1001.slice CPUQuota=150%`. Undo: the same command with `CPUQuota=`.

## Install (Fedora, as the user that runs Docker)

```bash
install -D -m 755 heat_guard.py -t ~/.local/bin/
install -D -m 644 heat-guard.service -t ~/.config/systemd/user/
python3 ~/.local/bin/heat_guard.py --test   # pauses the runners for 3 seconds
systemctl --user daemon-reload && systemctl --user enable --now heat-guard.service
grep -v sample ~/.local/state/heat-guard/log.jsonl | tail
```

Off: `systemctl --user disable --now heat-guard.service` (this also releases a pause).
