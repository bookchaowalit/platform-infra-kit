# Home Assistant add-ons

Our own additions to the homelab Home Assistant (a VM; see `operations/platform/HOMELAB-INVENTORY.md`).

## `p1s_print`: print desk for a Bambu Lab P1S

A dashboard card to pick a sliced file and print it. It uses the connection of the
[`bambu_lab`](https://github.com/greghesp/ha-bambulab) integration (tried with v3.0.2) and stores no
printer code of its own. The card also takes new `.3mf` files.

A print starts only when the server itself has checked all of this:

- a signed-in admin asks for it and confirms that the bed is clear and someone is near the printer;
- the printer is online, not busy, and reports no error;
- the file is sliced for the P1S, for the nozzle that is fitted, and uses one filament;
- the chosen slot holds filament of the type in the file.

Files are kept in `<config>/p1s_print_jobs/`. Not covered: slicing, prints in several colours, more than
one printer or feeder, and deleting files from the card.

Keep the printer's firmware below 01.08.02.00: newer versions refuse outside control unless
Developer Mode is on.

### Install or update

1. Copy `custom_components/p1s_print` into Home Assistant's `custom_components/`.
2. Once: add `p1s_print:` to `configuration.yaml`.
3. Raise `VERSION` in `__init__.py` when `card.js` changed, so browsers load the new one.
4. Run `ha core check`, then restart Home Assistant while nothing is printing.
5. Once: add a card of type `custom:p1s-print-card` to a dashboard.

To remove it, take the line and the card out and restart.

`POST /api/p1s_print/start` with `"dry_run": true` runs every check and starts nothing.

### Test

```bash
python3 -m unittest discover -s operations/home-assistant/tests
```
