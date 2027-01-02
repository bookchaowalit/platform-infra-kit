#!/usr/bin/env python3
"""Move the core services from Railway to the home standby, and back. Runs on WSL; prints no value.

  takeover.py status                       who serves now, and which database leads
  takeover.py prepare                      newest images and settings in CT 160 (changes nothing that is in use)
  takeover.py home --yes                   home takes over while Railway still answers: nothing is lost
  takeover.py home --yes --railway-is-down the same after Railway stopped: up to an hour of task changes is missing
  takeover.py back --yes                   Railway serves again, after a planned takeover (see README for the other case)

`home` and `back` change production (the database that leads, and DNS): only on the owner's word. Run it through
`takeover.sh`, which asks the secret store for the keys.
"""

import subprocess
import sys
import time
import urllib.error
import urllib.request

import setup
import tunnel

RAILWAY, NEON = "EMPIRE_PG_RAILWAY_URLS", "EMPIRE_PG_NEON_URLS"
TIMER = "empire-standby-copy.timer"
CTL = "/opt/home-standby/standby-ctl"


def database(*args):
    return subprocess.run(["empire-standby", *args], check=False).returncode


def timer(action):
    subprocess.run(["systemctl", "--user", action, TIMER], check=True)


def healthy():
    for _ in range(6):
        told = setup.ct("sh", "-c", f"{CTL} check || true")
        if told.count(": 200") == 6:
            return True
        time.sleep(5)
    print(told, end="")
    return False


def prepare():
    setup.files()
    setup.images()
    setup.env()


def gateway():
    """What the public address answers. 401 is right: it is up and wants a login."""
    request = urllib.request.Request(
        f"https://{tunnel.GATEWAY}/v1/empire-platform/v1/tasks",
        headers={"User-Agent": "home-standby"},
    )
    try:
        # fixed https host. nosemgrep: python.lang.security.audit.dynamic-urllib-use-detected.dynamic-urllib-use-detected
        return urllib.request.urlopen(request, timeout=15).status
    except urllib.error.HTTPError as error:
        return error.code
    except OSError as error:
        return type(error).__name__


def status():
    print(tunnel.GATEWAY, "goes to", tunnel.place(), "and answers", gateway())
    database("status", "--source", RAILWAY, "--target", NEON)


def home(down):
    prepare()
    setup.ct(
        CTL, "drill"
    )  # the services first, without their jobs: a fault shows before anything has changed
    if not healthy():
        setup.ct(CTL, "stop")
        raise SystemExit("the services at home are not healthy; nothing was changed")
    timer("stop")
    extra = ["--source-is-down", "--services-are-stopped"] if down else []
    if database("switch", "--source", RAILWAY, "--target", NEON, *extra):
        setup.ct(CTL, "stop")
        raise SystemExit(
            f"the database did not switch: run status. {TIMER} is stopped; start it when Railway leads"
        )
    setup.ct(CTL, "start")
    if not healthy():
        raise SystemExit(
            "the database at Neon leads, but a service at home is not healthy: fix it, or `back --yes`"
        )
    tunnel.point("home")
    time.sleep(10)
    print("home serves now; the gateway answers", gateway())


def back():
    setup.ct(CTL, "stop")
    if database("switch", "--source", NEON, "--target", RAILWAY):
        setup.ct(CTL, "start")
        raise SystemExit(
            "the database did not switch, home goes on serving: see README, 'Back after an outage'"
        )
    tunnel.point("railway")
    timer("start")
    time.sleep(10)
    print("Railway serves again; the gateway answers", gateway())


if __name__ == "__main__":
    args = sys.argv[1:]
    if args == ["status"]:
        status()
    elif args == ["prepare"]:
        prepare()
    elif args in (["home", "--yes"], ["home", "--yes", "--railway-is-down"]):
        home("--railway-is-down" in args)
    elif args == ["back", "--yes"]:
        back()
    else:
        sys.exit(__doc__)
