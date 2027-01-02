#!/usr/bin/env python3
"""Move the core services from Railway to the home standby, and back. Runs on WSL; prints no value.

  takeover.py status             who serves now, and which database leads
  takeover.py prepare            newest images and settings in CT 160 (changes nothing that is in use)
  takeover.py home --yes         home takes over while Railway still answers: nothing is lost
  takeover.py home --yes --railway-is-down --railway-writers-are-stopped
                                 the same after Railway stopped: up to an hour of task changes is missing
  takeover.py back --yes         Railway serves again, after a planned takeover (see README for the other case)

`home` and `back` change production (the database that leads, and DNS): only on the owner's word. Both can be given
again after a failure: they look at what is done already and go on from there. Run them through `takeover.sh`, which
asks the secret store for the keys.
"""

import json
import os
import subprocess
import sys
import time
import urllib.error
import urllib.request

import identity_token
import setup
import tunnel

RAILWAY, NEON = "EMPIRE_PG_RAILWAY_URLS", "EMPIRE_PG_NEON_URLS"
TIMER = "empire-standby-copy.timer"
CTL = "/opt/home-standby/standby-ctl"
ON_RAILWAY = {
    "tasks-api-production-4785": "readyz",
    "identity-api-production-fad1": "health",
    "solo-knowledge-api-production": "ready",
    "notifications-api-production-c9d8": "health",
    "goals-api-production-c16e": "health",
    "decisions-api-production-1ef5": "health",
}


def database(*args):
    return subprocess.run(["empire-standby", *args], check=False).returncode


def roles():
    """Which role each database says it has: {"source": "primary", "target": "standby"}; one that is down is left out."""
    told = subprocess.run(
        ["empire-standby", "status", "--source", RAILWAY, "--target", NEON],
        check=False,
        capture_output=True,
        text=True,
    ).stdout
    found = {}
    for line in told.splitlines():
        if line.startswith("{"):
            row = json.loads(line)
            found |= {side: row[side] for side in ("source", "target") if side in row}
    return found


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


def answers(url, token=None):
    headers = {"User-Agent": "home-standby"} | (
        {"Authorization": f"Bearer {token}"} if token else {}
    )
    request = urllib.request.Request(url, headers=headers)
    try:
        # nosemgrep: python.lang.security.audit.dynamic-urllib-use-detected.dynamic-urllib-use-detected
        return urllib.request.urlopen(request, timeout=20).status
    except urllib.error.HTTPError as error:
        return error.code
    except OSError as error:
        return type(error).__name__


def railway_answers():
    return {
        name: answers(f"https://{name}.up.railway.app/{path}")
        for name, path in ON_RAILWAY.items()
    }


def on_railway(name, path):
    """Ask Railway for one of our own names, past the DNS: the name and its certificate must work before it moves."""
    to = f"{name}:443:{tunnel.RAILWAY[name][0]}:443"
    command = [
        "curl",
        "-s",
        "-m",
        "20",
        "-o",
        "/dev/null",
        "-w",
        "%{http_code}",
        "--connect-to",
        to,
        f"https://{name}/{path}",
    ]
    return int(
        subprocess.run(command, check=False, capture_output=True, text=True).stdout or 0
    )


def reads_a_task():
    """What a real read through the public address answers; it goes through the gateway to a service and its database."""
    url = f"https://{tunnel.GATEWAY}/v1/empire-platform/v1/tasks?limit=1"
    code = 0
    for _ in range(6):
        code = answers(url, os.environ["EMPIRE_AUTOMATION_TOKEN_REPORTING_READER"])
        if code == 200:
            break
        time.sleep(5)
    return code


def gives_a_token(place):
    """What a token exchange at the public address answers, once it is this place that answers."""
    code = 0
    # An old DNS answer lives for a minute on the way home, five on the way back.
    for _ in range(36):
        code = identity_token.exchange(place=place)
        if code == 200:
            break
        time.sleep(10)
    return code


def prepare():
    setup.files()
    tunnel.config()
    setup.images()
    setup.env()


def status():
    for name, where in tunnel.place().items():
        print(name, "goes to", where)
    print("a real read answers", reads_a_task())
    print("a token exchange answers", identity_token.exchange())
    database("status", "--source", RAILWAY, "--target", NEON)


def home(down):
    """Uses what `prepare` last put there, so it also works while Railway or GitHub is away."""
    if not tunnel.ready():
        raise SystemExit(
            "the tunnel at home does not know every name; nothing was changed. Run `prepare`"
        )
    led = roles().get("target") == "primary"
    if down and not led and 200 in railway_answers().values():
        raise SystemExit(
            "a service on Railway still answers, so it may still write: use `home --yes`, or stop it first"
        )
    if not led:
        setup.ct(
            CTL, "drill"
        )  # the services first, without their jobs: a fault shows before anything has changed
        if not healthy():
            setup.ct(CTL, "stop")
            raise SystemExit(
                "the services at home are not healthy; nothing was changed. Run `prepare`, then `drill`"
            )
        timer("stop")
        extra = ["--source-is-down", "--services-are-stopped"] if down else []
        failed = database("switch", "--source", RAILWAY, "--target", NEON, *extra)
        if failed and roles().get("target") != "primary":
            setup.ct(CTL, "stop")
            if roles() == {"source": "primary", "target": "standby"}:
                timer("start")  # as before: Railway leads and is copied every hour
                raise SystemExit("the database did not switch; Railway leads as before")
            raise SystemExit(
                f"the database did not switch: see `status`. {TIMER} is stopped; start it when Railway leads"
            )
    timer("stop")
    setup.ct(CTL, "start")
    if not healthy():
        raise SystemExit(
            "the database at Neon leads, but a service at home is not healthy: fix it and run this again"
        )
    tunnel.point("home")
    time.sleep(10)
    if (code := reads_a_task()) != 200:
        raise SystemExit(
            f"home was switched on, but a read through {tunnel.GATEWAY} answers {code}: look before leaving it"
        )
    if (code := gives_a_token("home")) != 200:
        raise SystemExit(
            f"home was switched on, but a token exchange at {tunnel.IDENTITY} answers {code}: look before leaving it"
        )
    print("home serves now; a real read and a token exchange answer 200")


def back():
    wrong = {name: code for name, code in railway_answers().items() if code != 200}
    for name, path in ((tunnel.GATEWAY, "healthz"), (tunnel.IDENTITY, "health")):
        if (code := on_railway(name, path)) != 200:
            wrong[name] = code
    if wrong:
        raise SystemExit(
            f"Railway is not ready, home goes on serving. Start these first: {wrong}"
        )
    now = roles()
    if set(now) != {"source", "target"}:
        raise SystemExit(
            f"not every database says which role it has ({now}), home goes on serving"
        )
    if now == {"source": "primary", "target": "primary"}:
        raise SystemExit(
            "both databases say they lead: see README, 'Back after an outage'"
        )
    if now["source"] != "primary":
        setup.ct(CTL, "stop")
        failed = database("switch", "--source", NEON, "--target", RAILWAY)
        if failed and roles().get("source") != "primary":
            setup.ct(CTL, "start")
            raise SystemExit(
                "the database did not switch, home goes on serving: see README, 'Back after an outage'"
            )
    tunnel.point("railway")
    setup.ct(CTL, "stop")
    timer("start")
    time.sleep(10)
    if (code := reads_a_task()) != 200:
        raise SystemExit(
            f"Railway was switched on, but a read through {tunnel.GATEWAY} answers {code}: look at its gateway"
        )
    if (code := gives_a_token("railway")) != 200:
        raise SystemExit(
            f"Railway was switched on, but a token exchange at {tunnel.IDENTITY} answers {code}: look at identity"
        )
    print("Railway serves again; a real read and a token exchange answer 200")


if __name__ == "__main__":
    args = sys.argv[1:]
    if args == ["status"]:
        status()
    elif args == ["prepare"]:
        prepare()
    elif args in (
        ["home", "--yes"],
        ["home", "--yes", "--railway-is-down", "--railway-writers-are-stopped"],
    ):
        home("--railway-is-down" in args)
    elif args == ["back", "--yes"]:
        back()
    else:
        sys.exit(__doc__)
