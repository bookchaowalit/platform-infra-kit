#!/usr/bin/env python3
"""Weekly warning before something expires: domains, TLS certificates,
Tailscale node keys, and hand-listed tokens and keys.

Reads /etc/expiry-check/items (see items.example), looks each one up, and
posts {"ok":..,"failed":[..],"items":[..]} to heartbeat $HEARTBEAT_JOB
(expiry-check) of the uptime monitor. ok is false when anything expires
within its warning window or a lookup fails, so the monitor alerts at once.
Never prints the heartbeat token.
"""

import datetime as dt
import json
import os
import socket
import ssl
import subprocess
import sys
import tempfile

ENV_FILE = os.environ.get("EXPIRY_CHECK_ENV", "/etc/expiry-check/env")
ITEMS_FILE = os.environ.get("EXPIRY_CHECK_ITEMS", "/etc/expiry-check/items")
STATE_FILE = os.environ.get("EXPIRY_CHECK_STATE", "/var/lib/expiry-check/last-run.json")
NO_HEARTBEAT = os.environ.get("NO_HEARTBEAT") == "1"
WARN_DEFAULT = {"domain": 45, "tls": 14, "tailscale": 30, "manual": 30}
UA = "expiry-check/1 (homelab)"
# Lookups that can fail for one item without stopping the others.
LOOKUP_ERRORS = (
    OSError,
    ValueError,
    KeyError,
    IndexError,
    RuntimeError,
    subprocess.SubprocessError,
)


def log(msg):
    print(f"{dt.datetime.now(dt.UTC):%Y-%m-%dT%H:%M:%SZ} {msg}", flush=True)


def read_env(path):
    env = {}
    if os.path.exists(path):
        with open(path) as f:
            for line in f:
                line = line.split("#", 1)[0].strip()
                if "=" in line:
                    k, v = line.split("=", 1)
                    env[k.strip()] = v.strip()
    return env


def http_json(url):
    if not url.startswith("https://"):
        raise ValueError(f"not an https URL: {url}")
    out = subprocess.run(
        [
            "curl",
            "-fsSL",
            "--max-time",
            "20",
            "-A",
            UA,
            "-H",
            "Accept: application/rdap+json, application/json",
            url,
        ],
        capture_output=True,
        text=True,
        timeout=30,
        check=True,
    ).stdout
    return json.loads(out)


def parse_time(s):
    return dt.datetime.fromisoformat(s)


_bootstrap = None


def rdap_base(domain):
    global _bootstrap
    if _bootstrap is None:
        _bootstrap = http_json("https://data.iana.org/rdap/dns.json")["services"]
    tld = domain.rsplit(".", 1)[-1]
    for tlds, urls in _bootstrap:
        if tld in tlds:
            return urls[0]
    raise RuntimeError(f"no RDAP server for .{tld} in the IANA list; add rdap=<url>")


def domain_expiry(domain, opts):
    base = opts.get("rdap") or rdap_base(domain)
    data = http_json(base.rstrip("/") + "/domain/" + domain)
    for ev in data.get("events", []):
        if ev.get("eventAction") == "expiration":
            return parse_time(ev["eventDate"])
    raise RuntimeError("RDAP answer has no expiration date")


def tls_expiry(host, opts):
    port = int(opts.get("port", 443))
    ctx = ssl.create_default_context()
    with (
        socket.create_connection((host, port), timeout=15) as sock,
        ctx.wrap_socket(sock, server_hostname=host) as s,
    ):
        cert = s.getpeercert()
    return dt.datetime.fromtimestamp(ssl.cert_time_to_seconds(cert["notAfter"]), dt.UTC)


def tailscale_nodes(ignore):
    out = subprocess.run(
        ["tailscale", "status", "--json"],
        capture_output=True,
        text=True,
        timeout=30,
        check=True,
    ).stdout
    d = json.loads(out)
    me = d["Self"].get("UserID")
    for p in [d["Self"], *d.get("Peer", {}).values()]:
        # Tagged nodes (exit nodes, servers) never expire; other users' shared nodes are not ours.
        if p.get("Tags") or p.get("UserID") != me or not p.get("KeyExpiry"):
            continue
        name = p.get("HostName") or p.get("DNSName", "?")
        if name in ignore:
            continue
        yield name, parse_time(p["KeyExpiry"])


def parse_items(path):
    items = []
    with open(path) as f:
        for n, raw in enumerate(f, 1):
            line = raw.split("#", 1)[0].strip()
            if not line:
                continue
            words = line.split()
            kind, rest = words[0], words[1:]
            opts = dict(w.split("=", 1) for w in rest if "=" in w)
            args = [w for w in rest if "=" not in w]
            if kind not in WARN_DEFAULT:
                raise SystemExit(f"{path}:{n}: unknown kind '{kind}'")
            items.append((kind, args, opts))
    return items


def main():
    env = {**read_env(ENV_FILE), **os.environ}
    now = dt.datetime.now(dt.UTC)
    results, failed = [], []

    def add(kind, name, expires, warn, note=""):
        days = (expires - now).days
        state = "ok" if days > warn else ("expired" if days < 0 else "soon")
        results.append(
            {
                "kind": kind,
                "name": name,
                "expires": expires.date().isoformat(),
                "days_left": days,
                "warn_days": warn,
                "state": state,
                **({"note": note} if note else {}),
            }
        )
        log(
            f"{state.upper():7} {kind}:{name} expires {expires.date()} ({days} d){' - ' + note if note and state != 'ok' else ''}"
        )
        if state != "ok":
            failed.append(f"{kind}:{name}")

    for kind, args, opts in parse_items(ITEMS_FILE):
        warn = int(opts.get("warn", WARN_DEFAULT[kind]))
        try:
            if kind == "domain":
                add(kind, args[0], domain_expiry(args[0], opts), warn)
            elif kind == "tls":
                add(kind, args[0], tls_expiry(args[0], opts), warn)
            elif kind == "tailscale":
                ignore = set(filter(None, opts.get("ignore", "").split(",")))
                for name, exp in tailscale_nodes(ignore):
                    add(kind, name, exp, warn)
            elif kind == "manual":
                name, date = args[0], args[1]
                add(
                    kind,
                    name,
                    dt.datetime.fromisoformat(date).replace(tzinfo=dt.UTC),
                    warn,
                    " ".join(args[2:]),
                )
        except LOOKUP_ERRORS as e:  # one bad lookup must not hide the others
            target = args[0] if args else "*"
            log(f"ERROR   {kind}:{target}: {e}")
            failed.append(f"lookup:{kind}:{target}")
            results.append(
                {"kind": kind, "name": target, "state": "error", "error": str(e)[:200]}
            )

    ok = not failed
    body = {"ok": ok, "failed": failed, "items": results}
    log(f"ok={str(ok).lower()} failed={failed} checked={len(results)}")
    try:
        os.makedirs(os.path.dirname(STATE_FILE), exist_ok=True)
        with open(STATE_FILE, "w") as f:
            json.dump({"at": now.isoformat(), **body}, f, indent=1)
    except OSError as e:
        log(f"could not write {STATE_FILE}: {e}")

    if not NO_HEARTBEAT:
        job, token = (
            env.get("HEARTBEAT_JOB", "expiry-check"),
            env.get("HEARTBEAT_TOKEN"),
        )
        if not token:
            log(f"HEARTBEAT_TOKEN missing in {ENV_FILE}")
            return 1
        url = env.get(
            "HEARTBEAT_URL", f"https://monitor.bookchaowalit.com/heartbeat/{job}"
        )
        # The token goes to curl on stdin (curl config), never on the command line.
        with tempfile.NamedTemporaryFile("w", suffix=".json") as f:
            json.dump(body, f)
            f.flush()
            res = subprocess.run(
                [
                    "curl",
                    "-fsS",
                    "--max-time",
                    "20",
                    "--retry",
                    "3",
                    "--retry-delay",
                    "10",
                    "--retry-all-errors",
                    "-A",
                    UA,
                    "-H",
                    "Content-Type: application/json",
                    "--data-binary",
                    "@" + f.name,
                    "-K",
                    "-",
                    "-o",
                    "/dev/null",
                    url,
                ],
                input=f'header = "Authorization: Bearer {token}"\n',
                capture_output=True,
                text=True,
                timeout=120,
                check=False,
            )
        if res.returncode != 0:
            log(f"heartbeat NOT recorded: {res.stderr.strip()}")
            return 1
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
