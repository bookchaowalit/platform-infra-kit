"""Cloud models on fal.ai: work the RTX 3050 cannot do, or a backup when it is busy.

Key: ~/.config/prod/fal.env on WSL holds one line FAL_KEY=<key>, made by the owner at
https://fal.ai/dashboard/keys (chmod 600). It is read from that file only, never from
a job setting (those are saved with the job), and never printed.

Inputs: each file is copied to the private R2 bucket under _cloud/<random>/ and fal
gets a link that works for one hour; the copies are deleted when the job ends.
Results are downloaded into the job's folder and go to R2 with the rest of the job.

Money: every call prints its price estimate (from fal's price list) before it is
sent, and is written to ~/.local/state/prod/cloud.tsv (time, job, model, estimate,
request id). CLOUD_MAX=2 (US dollars) per job: a job whose estimates add up to more
stops before that call is sent; raise it for one job, e.g. CLOUD_MAX=5.

The central AI Gateway decides whether paid work may run at all (prod_route.py): fal must be
switched on there, and each call's model and price must pass. The job must also say that its files
may leave this machine: PRIVACY=internal or PRIVACY=public. No answer means no call.
"""

import datetime as dt
import importlib.machinery
import importlib.util
import json
import math
import os
import pathlib
import re
import secrets
import shutil
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

import prod_route

KEY_FILE = pathlib.Path(
    os.environ.get("FAL_KEY_FILE", "~/.config/prod/fal.env")  # tests use another file
).expanduser()
LEDGER = pathlib.Path("~/.local/state/prod/cloud.tsv").expanduser()
SHARE = pathlib.Path("~/.local/bin/prod-share").expanduser()
QUEUE = os.environ.get("FAL_QUEUE", "https://queue.fal.run")  # tests point it elsewhere
LOCAL = {"127.0.0.1", "localhost", "::1"}


def suggest(limit, need):
    """A CLOUD_MAX that covers `need`: double the limit, rounded up to cents
    (whole dollars from $1)."""
    want = max(limit * 2, need)
    return math.ceil(want) if want >= 1 else math.ceil(want * 100) / 100


def checked_url(url, key=False):
    """url if it is safe to open: https, or http on this machine (the test
    stand-in). Never file: or another scheme from a reply. key=True (a call
    that carries the fal key) also needs the queue's own host."""
    u = urllib.parse.urlsplit(url)
    ok = u.scheme == "https" or (u.scheme == "http" and u.hostname in LOCAL)
    if key and ok:
        ok = u.hostname == urllib.parse.urlsplit(QUEUE).hostname
    if not ok:
        sys.exit(f"cloud: refusing to open {url[:120]!r}")
    return url


NO_KEY = (
    "no fal.ai key on WSL. The owner makes one at https://fal.ai/dashboard/keys"
    " (pay as you go) and saves it as ~/.config/prod/fal.env with the line"
    " FAL_KEY=<key> (chmod 600)"
)


def fal_key():
    if KEY_FILE.is_file():
        for line in KEY_FILE.read_text().splitlines():
            name, _, value = line.strip().removeprefix("export ").partition("=")
            if name.strip() == "FAL_KEY" and value.strip().strip("'\""):
                return value.strip().strip("'\"")
    sys.exit(NO_KEY)


def max_usd():
    raw = os.environ.get("CLOUD_MAX", "2")
    try:
        value = float(raw)
    except ValueError:
        sys.exit(f"CLOUD_MAX must be a number of US dollars: {raw}")
    if not 0 < value <= 100:
        sys.exit(f"CLOUD_MAX must be more than 0 and at most 100: {raw}")
    return value


def ready():
    """Stop now, before a slow step, when a paid call could not be made at the end of it."""
    fal_key()
    max_usd()
    prod_route.PaidGate("fal")


def _share():
    """prod-share's R2 helpers (rclone_env, rclone, presign), loaded from its script."""
    loader = importlib.machinery.SourceFileLoader("prod_share", str(SHARE))
    module = importlib.util.module_from_spec(
        importlib.util.spec_from_loader("prod_share", loader)
    )
    loader.exec_module(module)
    return module


class Cloud:
    """with Cloud() as c:
    c.approve(model, usd, what)      # before the first file goes out
    url = c.upload(path)
    out = c.run(model, args, usd, what)
    """

    def __init__(self):
        self.key = fal_key()
        self.max = max_usd()
        self.gate = prod_route.PaidGate("fal")  # before any file is uploaded
        self.spent = 0.0
        self.approved = (
            None  # (model, usd, variant, units), cost: the call that may be sent next
        )
        self.job = os.environ.get("PROD_JOB", "") or os.environ.get("JOB_NAME", "")
        self.prefix = f"_cloud/{secrets.token_hex(8)}"
        self.share = None

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        if self.share is not None:  # inputs were uploaded: take them away again
            try:
                self.share.rclone(
                    self.env, "purge", f"r2art:{self.share.BUCKET}/{self.prefix}"
                )
            except Exception as e:  # noqa: BLE001 - never hide the job's own error
                print(f"cloud: could not delete {self.prefix} in R2: {e}", flush=True)
        if self.spent:
            print(f"cloud: about ${self.spent:.2f} for this job", flush=True)

    def upload(self, path):
        """A link to a copy of path that fal can read for one hour. Only for a call that was
        approved: a no must keep the files here."""
        if self.approved is None:
            sys.exit("cloud: a file was to be uploaded before its call was approved")
        path = pathlib.Path(path)
        if self.share is None:
            self.share = _share()
            self.env = self.share.rclone_env()
        name = re.sub(r"[^A-Za-z0-9._-]+", "_", path.name)
        key = f"{self.prefix}/{secrets.token_hex(3)}_{name}"
        self.share.rclone(
            self.env, "copyto", str(path), f"r2art:{self.share.BUCKET}/{key}"
        )
        return self.share.presign(self.env, "GET", key, 3600)

    def _call(self, method, url, body=None):
        data = json.dumps(body).encode() if body is not None else None
        req = urllib.request.Request(
            checked_url(url, key=True), data=data, method=method
        )
        req.add_header("Authorization", f"Key {self.key}")
        if data is not None:
            req.add_header("Content-Type", "application/json")
        for attempt in range(4):
            try:
                # checked_url: https to the queue host only
                # nosemgrep: python.lang.security.audit.dynamic-urllib-use-detected.dynamic-urllib-use-detected
                with urllib.request.urlopen(req, timeout=120) as r:
                    return json.loads(r.read() or b"{}")
            except urllib.error.HTTPError as e:
                text = e.read().decode(errors="replace")[:600]
                if e.code in (401, 403):
                    sys.exit(f"fal.ai refused the key ({e.code}): {text}\n{NO_KEY}")
                if e.code == 402 or "balance" in text.lower():
                    sys.exit(
                        f"fal.ai: no credit left on the account ({e.code}): {text}"
                    )
                if e.code < 500 or attempt == 3:
                    sys.exit(f"fal.ai {method} {url.split('?')[0]}: {e.code} {text}")
            except (urllib.error.URLError, TimeoutError) as e:
                if attempt == 3:
                    sys.exit(f"fal.ai cannot be reached: {e}")
            time.sleep(5 * (attempt + 1))

    def afford(self, usd, what):
        """Stop before anything is sent when the whole job would cost too much."""
        if usd > self.max + 1e-9:
            sys.exit(
                f"cloud: {what} would cost about ${usd:.2f}, over CLOUD_MAX=${self.max:g}."
                f" Run it again with CLOUD_MAX={suggest(self.max, usd):g} if that is fine"
            )
        print(f"cloud: {what}, about ${usd:.2f} in all", flush=True)

    def approve(self, model, usd, what, variant=None, units=None):
        """Stop when the job's limit or the AI Gateway says no to this call; else the price to
        count for it. Asked once: run() with the same model and price uses this answer.
        variant: which of the model's prices, when the gateway lists several.
        units: the seconds or pictures of this call; needed for a price by the second or picture."""
        key = (model, usd, variant, units)
        if self.approved and self.approved[0] == key:
            return self.approved[1]
        if self.spent + usd > self.max + 1e-9:
            sys.exit(
                f"cloud: {what} would cost about ${usd:.2f}; with ${self.spent:.2f}"
                f" already in this job that is over CLOUD_MAX=${self.max:g}."
                f" Run it again with CLOUD_MAX={suggest(self.max, self.spent + usd):g}"
                " if that is fine"
            )
        cost = self.gate.check(model, usd, self.max - self.spent, variant, units)
        self.approved = (key, cost)
        return cost

    def run(self, model, args, usd, what, variant=None, units=None):
        """Send one request to a fal model and wait for its result (a dict)."""
        usd = self.approve(model, usd, what, variant, units)
        self.approved = None
        print(f"cloud: {model} for {what}, about ${usd:.2f}", flush=True)
        sent = self._call("POST", f"{QUEUE}/{model}", args)
        rid = sent.get("request_id", "?")
        self.spent += usd
        LEDGER.parent.mkdir(parents=True, exist_ok=True)
        with LEDGER.open("a") as f:
            now = dt.datetime.now().isoformat(timespec="seconds")
            project = os.environ.get(
                "PROJECT", ""
            )  # the one it was run for (prod cost)
            f.write(
                f"{now}\t{self.job}\t{model}\t{usd:.3f}\t{rid}\t{what}\t{project}\n"
            )
        status_url = sent.get("status_url") or f"{QUEUE}/{model}/requests/{rid}/status"
        result_url = sent.get("response_url") or f"{QUEUE}/{model}/requests/{rid}"
        wait = float(os.environ.get("CLOUD_WAIT", "3600"))
        t0, shown = time.time(), None
        while True:
            st = self._call("GET", status_url)
            state = st.get("status")
            if state == "COMPLETED":
                if st.get("error"):
                    sys.exit(
                        f"fal.ai {model}: {st.get('error_type', '')} {st['error']}"
                    )
                break
            note = (
                f"in queue (position {st.get('queue_position', '?')})"
                if state == "IN_QUEUE"
                else state
            )
            if note != shown:
                print(f"  {note}", flush=True)
                shown = note
            if time.time() - t0 > wait:
                self._call("PUT", f"{QUEUE}/{model}/requests/{rid}/cancel")
                sys.exit(f"fal.ai {model}: no result after {wait:.0f}s; cancelled")
            time.sleep(4)
        print(f"  done in {time.time() - t0:.0f}s (request {rid})", flush=True)
        return self._call("GET", result_url)

    def fetch(self, url, dest):
        """Download a result file (fal's CDN links need no key)."""
        dest = pathlib.Path(dest)
        if url.startswith("data:"):
            import base64

            dest.write_bytes(base64.b64decode(url.split(",", 1)[1]))
            return dest
        url = checked_url(url)  # https only: never a file: link from a reply
        # nosemgrep: python.lang.security.audit.dynamic-urllib-use-detected.dynamic-urllib-use-detected
        with urllib.request.urlopen(url, timeout=600) as r, dest.open("wb") as f:
            shutil.copyfileobj(r, f)
        return dest


def file_url(result, *names):
    """The url of the first file field present in a fal result."""
    for n in names:
        value = result.get(n)
        if isinstance(value, list) and value:
            value = value[0]
        if isinstance(value, dict) and value.get("url"):
            return value["url"]
    sys.exit(f"fal.ai result has no {' or '.join(names)}: {json.dumps(result)[:400]}")
