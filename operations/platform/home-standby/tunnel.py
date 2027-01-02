#!/usr/bin/env python3
"""The Cloudflare tunnel of the home standby. Runs on WSL and never prints a value.

  tunnel.py create            make the tunnel `home-standby`, put its key in CT 160, point board.bookchaowalit.com at it
  tunnel.py config            write the tunnel's list of names again and restart it (the board blinks)
  tunnel.py address <proof>   make the records of identity.bookchaowalit.com, to Railway (once; owner's word first)
  tunnel.py point home        gateway and identity.bookchaowalit.com -> this tunnel
  tunnel.py point railway     both -> Railway, as before
  tunnel.py where             where both go now

Needs: secret run --from /cloudflare:CLOUDFLARE_API_TOKEN,CLOUDFLARE_ACCOUNT_ID -- tunnel.py ...
"""

import base64
import json
import os
import secrets
import sys
import time
import urllib.error
import urllib.request

from setup import ct, tar

NAME = "home-standby"
ZONE = "bookchaowalit.com"
BOARD, GATEWAY, IDENTITY = f"board.{ZONE}", f"gateway.{ZONE}", f"identity.{ZONE}"
# The custom-domain target of each Railway service, and whether Cloudflare stands in front of it there. Identity counts
# token requests by the caller's address, which it would not see behind the proxy; a tunnel always needs the proxy.
RAILWAY = {
    GATEWAY: ("te4pjg73.up.railway.app", True),
    IDENTITY: ("kwet7r4r.up.railway.app", False),
}
FOLDER = "/etc/home-standby/cloudflared"
CONFIG = """tunnel: {id}
credentials-file: /etc/cloudflared/credentials.json
ingress:
  - hostname: {board}
    service: http://relay:8080
  - hostname: {gateway}
    service: http://gateway:8080
  - hostname: {identity}
    service: http://identity-api:8080
  - service: http_status:404
"""


def call(method, path, body=None):
    request = urllib.request.Request(
        "https://api.cloudflare.com/client/v4" + path,
        json.dumps(body).encode() if body else None,
        {
            "Authorization": "Bearer " + os.environ["CLOUDFLARE_API_TOKEN"],
            "Content-Type": "application/json",
        },
        method=method,
    )
    try:
        # nosemgrep: python.lang.security.audit.dynamic-urllib-use-detected.dynamic-urllib-use-detected
        return json.load(urllib.request.urlopen(request, timeout=20))["result"]
    except urllib.error.HTTPError as error:
        codes = [
            (e.get("code"), e.get("message"))
            for e in json.loads(error.read() or b"{}").get("errors", [])
        ]
        raise SystemExit(f"Cloudflare refused {method}: {error.code} {codes}") from None


def zone():
    return call("GET", f"/zones?name={ZONE}")[0]["id"]


def record(zid, name):
    found = call("GET", f"/zones/{zid}/dns_records?name={name}")
    return found[0] if found else None


def tunnel():
    found = call(
        "GET",
        f"/accounts/{os.environ['CLOUDFLARE_ACCOUNT_ID']}/cfd_tunnel?name={NAME}&is_deleted=false",
    )
    return found[0]["id"] if found else None


def names(tid):
    return CONFIG.format(
        id=tid, board=BOARD, gateway=GATEWAY, identity=IDENTITY
    ).encode()


def ready():
    """True when the running tunnel has read a list with every name: the file is right, and older than its start."""
    file = f"{FOLDER}/config.yml"
    if ct("cat", file).encode() != names(tunnel()):
        return False
    look = "docker inspect home-standby-tunnel-1 -f"
    running, written, began = ct(
        "sh",
        "-c",
        f"{look} {{{{.State.Running}}}}; stat -c %Z {file}; date -d $({look} {{{{.State.StartedAt}}}}) +%s",
    ).split()
    return running == "true" and int(began) > int(written)


def config():
    tid = tunnel()
    if not tid:
        raise SystemExit("there is no tunnel; run create first")
    if ready():
        print("the tunnel knows every name already")
        return
    ct("tar", "-x", "-C", FOLDER, data=tar([("config.yml", names(tid), 0o444)]))
    ct("chown", "65532:65532", f"{FOLDER}/config.yml")
    time.sleep(1)  # ready() compares whole seconds
    ct("docker", "restart", "home-standby-tunnel-1")
    print("the tunnel's names were written again")


def address(proof):
    """proof: the value Railway shows for the name; it makes the certificate only after it finds it."""
    if not proof.startswith("railway-verify="):
        raise SystemExit("give the value Railway shows: railway-verify=...")
    zid = zone()
    if record(zid, IDENTITY):
        raise SystemExit(f"{IDENTITY} exists already; nothing changed")
    shown = f"_railway-verify.{IDENTITY}"
    if not record(zid, shown):
        call(
            "POST",
            f"/zones/{zid}/dns_records",
            {
                "type": "TXT",
                "name": shown,
                "content": f'"{proof}"',
                "ttl": 300,
                "comment": "lets Railway serve identity",
            },
        )
    target, proxied = RAILWAY[IDENTITY]
    call(
        "POST",
        f"/zones/{zid}/dns_records",
        {
            "type": "CNAME",
            "name": IDENTITY,
            "content": target,
            "proxied": proxied,
            "ttl": 60,
            "comment": "platform-identity; home-standby/tunnel.py can point it home",
        },
    )
    print(IDENTITY, "goes to railway")


def create():
    account, zid = os.environ["CLOUDFLARE_ACCOUNT_ID"], zone()
    if record(zid, BOARD):
        raise SystemExit("the board's name exists already; nothing changed")
    if record(zid, GATEWAY)["content"] != RAILWAY[GATEWAY][0]:
        raise SystemExit("the gateway does not go to Railway now; nothing changed")
    if (
        old := tunnel()
    ):  # an earlier run stopped half-way; its key is lost, and no name uses it
        call("DELETE", f"/accounts/{account}/cfd_tunnel/{old}")
    secret = base64.b64encode(secrets.token_bytes(32)).decode()
    tid = call(
        "POST",
        f"/accounts/{account}/cfd_tunnel",
        {"name": NAME, "tunnel_secret": secret, "config_src": "local"},
    )["id"]
    key = json.dumps(
        {"AccountTag": account, "TunnelSecret": secret, "TunnelID": tid}
    ).encode()
    ct("mkdir", "-p", "-m", "700", "/etc/home-standby/cloudflared")
    ct(
        "tar",
        "-x",
        "-C",
        "/etc/home-standby/cloudflared",
        data=tar([("credentials.json", key, 0o400), ("config.yml", names(tid), 0o444)]),
    )
    ct(
        "chown", "-R", "65532:65532", "/etc/home-standby/cloudflared"
    )  # the user of the cloudflared image
    call(
        "POST",
        f"/zones/{zid}/dns_records",
        {
            "type": "CNAME",
            "name": BOARD,
            "content": f"{tid}.cfargotunnel.com",
            "proxied": True,
            "comment": "AI Quota board relay at home (home-standby)",
        },
    )
    print("tunnel made;", BOARD, "goes to it")


def point(where):
    zid = zone()
    tid = tunnel()
    if not tid:
        raise SystemExit("there is no tunnel; run create first")
    for name, there in RAILWAY.items():
        now = record(zid, name)
        if not now:  # the other name still has to move: a takeover is half done by now
            print(name, "has no DNS record yet: left out")
            continue
        target, proxied = (
            (f"{tid}.cfargotunnel.com", True) if where == "home" else there
        )
        if (now["content"], now["proxied"]) != (target, proxied):
            call(
                "PATCH",
                f"/zones/{zid}/dns_records/{now['id']}",
                {"content": target, "proxied": proxied, "ttl": 1 if proxied else 60},
            )
        print(name, "goes to", where)


def place():
    """Where each name goes: {"gateway.bookchaowalit.com": "railway", ...}."""
    zid, home = zone(), f"{tunnel()}.cfargotunnel.com"
    told = {}
    for name, (target, _) in RAILWAY.items():
        now = (record(zid, name) or {}).get("content")
        places = {target: "railway", home: "home", None: "nowhere"}
        told[name] = places.get(now, "somewhere else")
    return told


if __name__ == "__main__":
    args = sys.argv[1:]
    if args == ["create"]:
        create()
    elif args == ["config"]:
        config()
    elif args[:1] == ["address"] and len(args) == 2:
        address(args[1])
    elif args in (["point", "home"], ["point", "railway"]):
        point(args[1])
    elif args == ["where"]:
        for name, where in place().items():
            print(name, "goes to", where)
    else:
        sys.exit(__doc__)
