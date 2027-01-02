#!/usr/bin/env python3
"""Rehearse a takeover without touching any live data. Prints no content of a task and no key.

A throw-away Postgres in CT 160 (in memory) gets a copy of the Neon standby; the core services start against it, a real
read-only token reads through the home gateway, and everything is removed again. It is a Compose project of its own, so
it cannot touch a standby that is in service. The scheduled jobs do not run.
The other services (goals, decisions, notifications, knowledge) use their own live Neon databases, for reading only.

The identity at home is asked for a token too, with a request addressed to identity.bookchaowalit.com, as programs send.

  secret run --from /empire-platform:EMPIRE_AUTOMATION_TOKEN_REPORTING_READER,EMPIRE_PG_NEON_URLS \\
    --from /posture-monitor:POSTURE_IDENTITY_PRIVATE_KEY_PEM -- drill.py
"""

import json
import os
import secrets
import sys
import time
from urllib.parse import urlsplit

import identity_token
from setup import NEON, ct, quote, tar

WORK = "/run/home-standby-drill"
DB = "home-standby-drill-db"
PROJECT = "home-standby-drill"
OVERRIDE = f"""services:
  tasks-api: {{env_file: [/etc/home-standby/env/tasks-api.env, {WORK}/db.env]}}
  identity-api: {{env_file: [/etc/home-standby/env/identity-api.env, {WORK}/db.env]}}
"""
LOAD = f"""set -eu
. {WORK}/load.env
docker network create --label com.docker.compose.project=home-standby-drill --label com.docker.compose.network=core home-standby-drill_core >/dev/null 2>&1 || true
mkdir {WORK}/tls  # the services refuse a database without TLS
openssl req -x509 -newkey rsa:2048 -nodes -days 2 -subj /CN={DB} -keyout {WORK}/tls/key -out {WORK}/tls/pem 2>/dev/null
chown -R 70:70 {WORK}/tls && chmod 600 {WORK}/tls/key
docker run -d --name {DB} -v {WORK}/tls:/tls:ro --network home-standby-drill_core --tmpfs /var/lib/postgresql/data:size=900m --memory 900m \\
  --env-file {WORK}/pg.env postgres:16-alpine -c fsync=off -c full_page_writes=off \\
  -c ssl=on -c ssl_cert_file=/tls/pem -c ssl_key_file=/tls/key >/dev/null
for i in $(seq 1 40); do docker exec {DB} pg_isready -q -h 127.0.0.1 && break; sleep 1; done
in="docker exec -i -e SOURCE_URL {DB}"
export SOURCE_URL
$in sh -c 'pg_dumpall -d "$SOURCE_URL" --roles-only --no-role-passwords' | sed 's/ GRANTED BY [^;]*;/;/' | $in psql -q -U postgres >/dev/null 2>&1 || true
$in sh -c 'psql -q -U postgres -c "create database $DRILL_NAME"'
$in sh -c 'set -eo pipefail; pg_dump "$SOURCE_URL" | psql -q -v ON_ERROR_STOP=1 -U postgres -d $DRILL_NAME' >/dev/null 2>{WORK}/load.log
rows="select sum((xpath('/row/n/text()', query_to_xml(format('select count(*) as n from %I.%I', schemaname, tablename),
  false, true, '')))[1]::text::bigint) from pg_tables where schemaname not in ('pg_catalog', 'information_schema')"
there=$(echo "$rows" | $in sh -c 'psql -At "$SOURCE_URL"')
here=$(echo "$rows" | $in sh -c 'psql -At -U postgres -d $DRILL_NAME')
[ "$there" = "$here" ] || {{ echo "the copy has $here rows, the standby $there (is its hourly copy running?)" >&2; exit 1; }}
echo "$here rows in"
for r in $ROLES; do $in sh -c "psql -q -U postgres -c \\"alter role $r login password '\\$POSTGRES_PASSWORD'\\""; done
$in sh -c 'psql -At -U postgres -d $DRILL_NAME -c "select count(*) from pg_tables where schemaname not in (\\$\\$pg_catalog\\$\\$, \\$\\$information_schema\\$\\$)"'
"""
INSIDE = """
import json, os, sys, urllib.error, urllib.request
token = sys.stdin.readline().strip()
bad = 0
def call(path, edge=True):
    headers = {"Authorization": "Bearer " + token, "Host": "gateway.bookchaowalit.com"}
    if edge:
        headers["X-Gateway-Edge"] = os.environ["GATEWAY_EDGE_SECRET"]
    try:
        answer = urllib.request.urlopen(urllib.request.Request("http://127.0.0.1:8080/v1/" + path, headers=headers), timeout=25)
        return answer.status, len(answer.read())
    except urllib.error.HTTPError as error:
        return error.code, 0
for path, allowed in (("empire-platform/v1/tasks?limit=3", {200}), ("goals/v1/goals?limit=3", {200, 403})):
    code, size = call(path)
    print(path.split("?")[0], code, size, "bytes")
    bad |= code not in allowed
code, _ = call("empire-platform/v1/tasks?limit=3", edge=False)
print("without the edge header:", code)
bad |= code != 403
print("FAILED" if bad else "passed")
"""

# Asked at the place where the tunnel sends identity.bookchaowalit.com. The token is checked there and never leaves.
TOKEN = f"""
import json, sys, urllib.error, urllib.request
import jwt
base = "http://identity-api:8080"
try:
    asked = urllib.request.Request(base + "/v1/token", sys.stdin.read().strip().encode())
    given = json.load(urllib.request.urlopen(asked, timeout=25))["access_token"]
    key = jwt.PyJWKClient(base + "/.well-known/jwks.json").get_signing_key_from_jwt(given).key
    claims = jwt.decode(given, key, algorithms=["RS256"], audience="security-api", issuer={identity_token.ISSUER!r})
    print("token exchange 200:", claims["client_id"], claims["scope"], claims["exp"] - claims["iat"], "s")
    print("passed")
except urllib.error.HTTPError as error:
    print("token exchange", error.code)
    print("FAILED")
"""


def clean():
    ct(
        "sh",
        "-c",
        f"docker rm -f {DB} >/dev/null 2>&1; cd /opt/home-standby && docker compose -p {PROJECT} --profile core down >/dev/null 2>&1; "
        f"docker network rm {PROJECT}_core >/dev/null 2>&1; rm -rf {WORK}",
    )


def main():
    urls = json.loads(os.environ["EMPIRE_PG_NEON_URLS"])
    password = secrets.token_hex(24)
    name = urlsplit(urls["tasks_api"]).path.strip("/")
    roles = {
        role: f"postgresql://{role}:{password}@{DB}:5432/{name}?sslmode=require"
        for role in set(NEON.values())
    }
    clean()
    try:
        ct("mkdir", "-p", "-m", "700", WORK)
        ct(
            "tar",
            "-x",
            "-C",
            WORK,
            data=tar(
                [
                    (
                        "pg.env",
                        f"POSTGRES_PASSWORD={password}\nDRILL_NAME={name}\n".encode(),
                        0o600,
                    ),
                    (
                        "load.env",
                        f"SOURCE_URL={quote(urls['empire_migrator'])}\nROLES='{' '.join(sorted(roles))}'\n".encode(),
                        0o600,
                    ),
                    (
                        "db.env",
                        "".join(
                            f"{k}={quote(roles[r])}\n" for k, r in NEON.items()
                        ).encode(),
                        0o600,
                    ),
                    ("override.yaml", OVERRIDE.encode(), 0o600),
                ]
            ),
        )
        began = time.monotonic()
        print(
            "tables copied:",
            ct("sh", "-c", LOAD).strip(),
            f"({time.monotonic() - began:.0f} s)",
        )
        began = time.monotonic()
        ct(
            "env",
            f"COMPOSE_PROJECT_NAME={PROJECT}",
            f"COMPOSE_FILE=/opt/home-standby/compose.yaml:{WORK}/override.yaml",
            "/opt/home-standby/standby-ctl",
            "drill",
        )
        for _ in range(3):
            time.sleep(6)
            told = ct(
                "sh",
                "-c",
                f"COMPOSE_PROJECT_NAME={PROJECT} /opt/home-standby/standby-ctl check || true",
            )
            if told.count(": 200") == 6:
                break
        print(told, end="")
        print(f"services up in {time.monotonic() - began:.0f} s")
        token = os.environ["EMPIRE_AUTOMATION_TOKEN_REPORTING_READER"]
        read = ct(
            "docker",
            "exec",
            "-i",
            "home-standby-drill-gateway-1",
            "python3",
            "-c",
            INSIDE,
            data=(token + "\n").encode(),
        )
        print(read, end="")
        given = ct(
            "docker",
            "exec",
            "-i",
            "home-standby-drill-identity-api-1",
            "python3",
            "-c",
            TOKEN,
            data=(identity_token.form() + "\n").encode(),
        )
        print(given, end="")
        if told.count(": 200") == 6 and all(
            answer.endswith("passed\n") for answer in (read, given)
        ):
            return 0
        print(
            "why:",
            ct(
                "sh",
                "-c",
                f"cat {WORK}/load.log | sort | uniq -c | sort -rn | head -5; "
                f"docker logs {DB} 2>&1 | grep -E 'FATAL|ERROR' | sort | uniq -c | sort -rn | cut -c1-200 | head -8; "
                "docker logs home-standby-drill-tasks-api-1 2>&1 | grep -E '^[A-Za-z_.]+(Error|Exception|Transaction|[a-z]):|rror' "
                "| sed 's#//[^@ ]*@#//#g' | cut -c1-240 | sort | uniq -c | sort -rn | head -8",
            ),
        )
        return 1
    finally:
        clean()


if __name__ == "__main__":
    sys.exit(main())
