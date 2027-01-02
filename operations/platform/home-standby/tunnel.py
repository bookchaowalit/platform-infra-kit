#!/usr/bin/env python3
"""The Cloudflare tunnel of the home standby. Runs on WSL and never prints a value.

  tunnel.py create            make the tunnel `home-standby`, put its key in CT 160, point board.bookchaowalit.com at it
  tunnel.py point home        gateway.bookchaowalit.com -> this tunnel
  tunnel.py point railway     gateway.bookchaowalit.com -> Railway, as before
  tunnel.py where             where gateway.bookchaowalit.com goes now

Needs: secret run --from /cloudflare:CLOUDFLARE_API_TOKEN,CLOUDFLARE_ACCOUNT_ID -- tunnel.py ...
"""

import base64
import json
import os
import secrets
import sys
import urllib.error
import urllib.request

from setup import ct, tar

NAME = "home-standby"
ZONE = "bookchaowalit.com"
BOARD, GATEWAY = f"board.{ZONE}", f"gateway.{ZONE}"
RAILWAY = "te4pjg73.up.railway.app"  # the custom-domain target of the Railway service `gateway`
CONFIG = """tunnel: {id}
credentials-file: /etc/cloudflared/credentials.json
ingress:
  - hostname: {board}
    service: http://relay:8080
  - hostname: {gateway}
    service: http://gateway:8080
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


def create():
    account, zid = os.environ["CLOUDFLARE_ACCOUNT_ID"], zone()
    if record(zid, BOARD):
        raise SystemExit("the board's name exists already; nothing changed")
    if record(zid, GATEWAY)["content"] != RAILWAY:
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
    config = CONFIG.format(id=tid, board=BOARD, gateway=GATEWAY).encode()
    ct("mkdir", "-p", "-m", "700", "/etc/home-standby/cloudflared")
    ct(
        "tar",
        "-x",
        "-C",
        "/etc/home-standby/cloudflared",
        data=tar([("credentials.json", key, 0o400), ("config.yml", config, 0o444)]),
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
    now = record(zid, GATEWAY)
    target = f"{tid}.cfargotunnel.com" if where == "home" else RAILWAY
    if now["content"] != target:
        call("PATCH", f"/zones/{zid}/dns_records/{now['id']}", {"content": target})
    print(GATEWAY, "goes to", where)


def place():
    now = record(zone(), GATEWAY)["content"]
    return (
        "railway"
        if now == RAILWAY
        else "home"
        if now == f"{tunnel()}.cfargotunnel.com"
        else "somewhere else"
    )


if __name__ == "__main__":
    args = sys.argv[1:]
    if args == ["create"]:
        create()
    elif args in (["point", "home"], ["point", "railway"]):
        point(args[1])
    elif args == ["where"]:
        print(GATEWAY, "goes to", place())
    else:
        sys.exit(__doc__)
