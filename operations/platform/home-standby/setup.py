#!/usr/bin/env python3
"""Fill the home standby (CT 160 on beelink). Runs on WSL and never prints a value.

  setup.py files    copy this folder to the container
  setup.py images [name ...]   build the service images there, from origin/main of each clone
  setup.py env      copy the settings from Railway; the task database's address becomes the Neon standby's

env needs: secret run --from /railway:RAILWAY_API_TOKEN --from /empire-platform:EMPIRE_PG_NEON_URLS -- setup.py env
"""

import io
import json
import os
import shlex
import subprocess
import sys
import tarfile
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from identity_token import ADDRESS

HERE = Path(__file__).resolve().parent
CLONES = Path(
    os.environ.get(
        "SOLO_CLONES", Path.home() / "code/bookchaowalit-empire/repositories/github"
    )
)
CATALOG = (
    Path.home()
    / ".cache/solo-empire/architecture-docs/data/indexes/document-catalog.json"
)
HOST = os.environ.get("HOME_STANDBY_HOST", "beelink")
IMAGES = {
    "empire": "bookchaowalit/public/book-products/platform-empire",
    "notifications": "bookchaowalit/public/book-products/platform-notifications-api",
    "goals": "bookchaowalit/public/book-products/life-goals-api",
    "decisions": "bookchaowalit/public/book-products/life-decisions-api",
    "knowledge": "bookchaowalit/public/book-products/platform-knowledge-api",
    "gateway": "bookchaowalit-backend/public/book-backend/platform-api-gateway",
    "identity": "bookchaowalit-backend/public/book-backend/platform-identity",
    "relay": "bookchaowalit-ai/public/book-ai/platform-ai-usage-display:backend",
}
# Railway project -> the services whose settings the standby needs. token-rotate, stripe-reconcile and backlog-sync
# stay out on purpose: their keys reach other systems, and a few days without them do no harm.
PROJECTS = {
    "f27e2b41-9d2c-40cc-8841-9ab29411442a": [
        "tasks-api",
        "tasks-publisher",
        "recurring-gen",
    ],
    "451cd409-8aa1-437f-b2d3-2f2da7627209": ["gateway"],
    "024d8312-5750-411b-8702-d0634153a765": ["solo-knowledge-api"],
    "7f72bda4-6f6b-48c0-a8d6-28509f701e33": ["identity-api"],
    "1081f118-0ee3-44c9-b46b-6b6f1a6c7eda": [
        "notifications-api",
        "notifications-dispatcher",
    ],
    "425a229a-6442-4367-a0a5-97ae81f61d9a": ["goals-api", "goals-publisher"],
    "48ebef4d-3dfc-45ec-a926-2c1e0cc36c8e": ["decisions-api", "decisions-publisher"],
    "68bdfb9d-e359-4225-b57e-41747fb03846": ["ai-usage-display"],
}
NEON = {
    "EMPIRE_DB_URL_TASKS_API": "tasks_api",
    "EMPIRE_DB_URL_TASKS_PUBLISHER": "tasks_publisher",
    "EMPIRE_DB_URL_GRAPH_API": "graph_api",
    "IDENTITY_DATABASE_URL": "identity_api",
}
PROJECT_QUERY = """query($p:String!){project(id:$p){environments{edges{node{id name}}} services{edges{node{id name}}}}}"""
VALUES_QUERY = """query($p:String!,$e:String!,$s:String!){variables(projectId:$p,environmentId:$e,serviceId:$s)}"""


def ct(*command, data=None):
    """Run a command in the container, with data on its standard input."""
    remote = "pct exec 160 -- " + shlex.join(command)
    done = subprocess.run(
        ["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=10", HOST, remote],
        input=data or b"",
        capture_output=True,
        check=False,
    )
    if done.returncode:
        raise SystemExit(
            f"{command[0]} failed in the container: {done.stderr.decode()[-800:]}"
        )
    return done.stdout.decode()


def tar(files):
    out = io.BytesIO()
    with tarfile.open(fileobj=out, mode="w") as archive:
        for name, data, mode in files:
            info = tarfile.TarInfo(name)
            info.size, info.mode = len(data), mode
            archive.addfile(info, io.BytesIO(data))
    return out.getvalue()


def add(tree, extra):
    """The tar archive with a few more files at its end."""
    out = io.BytesIO(tree)
    with tarfile.open(fileobj=out, mode="a") as archive:
        for name, data in extra.items():
            info = tarfile.TarInfo(name)
            info.size, info.mode = len(data), 0o644
            archive.addfile(info, io.BytesIO(data))
    return out.getvalue()


def files():
    modes = {
        "compose.yaml": 0o644,
        "Caddyfile": 0o644,
        "make-tls.sh": 0o755,
        "standby-ctl": 0o755,
    }
    ct("mkdir", "-p", "/opt/home-standby", "/etc/home-standby")
    ct(
        "tar",
        "-x",
        "-C",
        "/opt/home-standby",
        data=tar([(n, (HERE / n).read_bytes(), m) for n, m in modes.items()]),
    )
    print("files copied")


def git(repo, *args):
    return subprocess.run(
        ["git", "-C", str(repo), *args], check=True, capture_output=True
    ).stdout


def image(item):
    name, where = item
    path, _, sub = where.partition(":")
    repo = CLONES / path
    git(repo, "fetch", "-q", "origin", "main")
    sha = git(repo, "rev-parse", "origin/main").decode().strip()
    tree = git(repo, "archive", f"{sha}:{sub}" if sub else sha)
    if (
        name == "knowledge"
    ):  # its private catalog is not in git; the image needs it, as scripts/deploy_catalog.py does
        tree = add(
            tree,
            {
                "data/document-catalog.json": CATALOG.read_bytes(),
                "data/commit.txt": sha.encode(),
            },
        )
    ct(
        "docker",
        "build",
        "-q",
        "-t",
        f"home-standby/{name}",
        "--label",
        f"commit={sha}",
        "-",
        data=tree,
    )
    print(f"{name}: {sha[:10]}", flush=True)


def images(*names):
    with ThreadPoolExecutor(2) as pool:  # the container has two processor cores
        list(pool.map(image, [(n, IMAGES[n]) for n in names or IMAGES]))


def quote(value):
    """Compose reads '...' as it is, over several lines; \\' is a quote inside it."""
    return "'" + value.replace("'", "\\'") + "'"


def ask(query, **variables):
    request = urllib.request.Request(
        "https://backboard.railway.com/graphql/v2",
        json.dumps({"query": query, "variables": variables}).encode(),
        {
            "Authorization": "Bearer " + os.environ["RAILWAY_API_TOKEN"],
            "Content-Type": "application/json",
            "User-Agent": "home-standby",
        },
    )
    # nosemgrep: python.lang.security.audit.dynamic-urllib-use-detected.dynamic-urllib-use-detected
    answer = json.load(urllib.request.urlopen(request, timeout=30))
    if answer.get("errors"):
        raise SystemExit("Railway refused the question")
    return answer["data"]


def settings(name, values, neon):
    values = {k: str(v) for k, v in values.items() if not k.startswith("RAILWAY_")}
    for key, role in NEON.items():
        if key in values:
            values[key] = neon[role]
    if any("railway.internal" in v or "rlwy.net" in v for v in values.values()):
        raise SystemExit(f"{name}: a setting still points at a Railway database")
    values["PORT"] = "8080"
    if name == "ai-usage-display":
        return "relay", values
    values |= {
        "SSL_CERT_FILE": "/tls/bundle.pem",
        "REQUESTS_CA_BUNDLE": "/tls/bundle.pem",
    }
    if name == "identity-api":  # programs sign for this address, at home as on Railway
        values["IDENTITY_ALSO_KNOWN_AS"] = ADDRESS
    return name, values


def project_settings(item, neon):
    project, wanted = item
    found = ask(PROJECT_QUERY, p=project)["project"]
    environment = next(
        e["node"]["id"]
        for e in found["environments"]["edges"]
        if e["node"]["name"] == "production"
    )
    ids = {s["node"]["name"]: s["node"]["id"] for s in found["services"]["edges"]}
    out = []
    for service in wanted:
        name, values = settings(
            service,
            ask(VALUES_QUERY, p=project, e=environment, s=ids[service])["variables"],
            neon,
        )
        text = "".join(f"{k}={quote(v)}\n" for k, v in sorted(values.items()))
        out.append((name + ".env", text.encode(), 0o600))
    return out


def env():
    neon = json.loads(os.environ["EMPIRE_PG_NEON_URLS"])
    with ThreadPoolExecutor(8) as pool:
        made = [
            f
            for group in pool.map(
                lambda item: project_settings(item, neon), PROJECTS.items()
            )
            for f in group
        ]
    ct("mkdir", "-p", "-m", "700", "/etc/home-standby/env")
    ct("tar", "-x", "-C", "/etc/home-standby/env", data=tar(made))
    print("settings written for:", ", ".join(sorted(name[:-4] for name, _, _ in made)))


if __name__ == "__main__":
    steps = {"files": files, "images": images, "env": env}
    step, *names = sys.argv[1:] or [""]
    if step not in steps or (names and (step != "images" or set(names) - set(IMAGES))):
        sys.exit(__doc__)
    steps[step](*names)
