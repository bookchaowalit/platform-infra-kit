"""prod-ai route: ask the central AI Gateway which model an AI task should use.

  prod-ai route                                  every task: what it can run on, what is on this machine
  prod-ai route <task> [POLICY=local_only|economy|balanced|premium] [UNITS=<how many>] [MAX=0]
                       [PRIVACY=private|internal|public|restricted] [COMMERCIAL=1]
  prod-ai route <task> OPTION=<option id> ...    only that option, or none
  add --json for the gateway's own answer        (from the Mac: prod route ...)

The gateway (platform-ai-gateway-api, SPEC-007) holds the list of tasks, models, prices and what is
switched on; this machine tells it which local models it has. A plan is only an answer: it starts
nothing and costs nothing.

Local tools never ask the gateway, so they work when it is down. A paid fal.ai call always does
(prod_cloud.py): no answer, or a no, means the call is not sent, and no file leaves this machine.

Token: AI_GATEWAY_API_READ_TOKEN, read-only. When it is not in the environment, the `secret` tool
gives it to this one request; it is never saved or printed.
The line PROD_ROUTE=off in ~/.config/prod/route.env goes back to how paid calls worked before
(CLOUD_MAX alone), for queued jobs too. PROD_ROUTE and PROD_GATEWAY_URL in the environment are for
tests: a job setting cannot be either, prod-run refuses names that start with PROD_.
"""

import json
import math
import os
import pathlib
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request

CONTRACT = "solo-empire.ai-capabilities.v1"
GATEWAY = "https://api.bookchaowalit.com"
TOKEN = "AI_GATEWAY_API_READ_TOKEN"
SECRET = pathlib.Path("~/.local/bin/secret").expanduser()
SWITCH = pathlib.Path("~/.config/prod/route.env").expanduser()
LOCAL_HOSTS = {"127.0.0.1", "localhost", "::1"}
POLICIES = ("local_only", "economy", "balanced", "premium")
PRIVACY = ("public", "internal", "private", "restricted")


def _hub(repo, *files):
    """Files of a Hugging Face model that must be in the cache, in whichever pinned version."""
    folder = "huggingface/hub/models--" + repo.replace("/", "--")
    return [f"{folder}/snapshots/*/{f}" for f in files]


WEIGHTS = "*.safetensors"
SDXL = [
    *_hub(
        "stabilityai/stable-diffusion-xl-base-1.0",
        "unet/" + WEIGHTS,
        "text_encoder_2/" + WEIGHTS,
    ),
    *_hub("madebyollin/sdxl-vae-fp16-fix", WEIGHTS),
]
WAN = _hub(
    "Wan-AI/Wan2.1-T2V-1.3B-Diffusers",
    "transformer/" + WEIGHTS,
    "text_encoder/" + WEIGHTS,
    "vae/" + WEIGHTS,
)
VACE = [*_hub("Wan-AI/Wan2.1-VACE-1.3B-diffusers", "transformer/" + WEIGHTS), *WAN[1:]]
# What must be on disk (under ~/.cache/prod/models, or ~/.local/share/prod for "share:") for each
# local option of the gateway's registry, as globs. An option needs all of its paths.
LOCAL = {
    "local-qwen3-posttext": [
        *_hub("Qwen/Qwen3-4B-Instruct-2507", WEIGHTS),
        *_hub("Qwen/Qwen3-VL-2B-Instruct", WEIGHTS),
    ],
    "local-sdxl": SDXL,
    "local-sdxl-with-lora": SDXL,
    "local-sdxl-inpaint": [
        *_hub("diffusers/stable-diffusion-xl-1.0-inpainting-0.1", "unet/" + WEIGHTS),
        *_hub("CIDAS/clipseg-rd64-refined", WEIGHTS),
        *_hub("Carve/LaMa-ONNX", "*.onnx"),
        *SDXL[1:],
    ],
    "local-real-esrgan": ["realesrgan/RealESRGAN_x4plus.pth"],
    "local-birefnet": ["rembg/**/birefnet-general/*.onnx"],
    "local-isnet-video": ["rembg/**/isnet-general-use/*.onnx"],
    "local-wan21": WAN,
    "local-wan-vace": VACE,
    "local-wan-vace-edit": [*VACE, *_hub("facebook/sam2.1-hiera-base-plus", WEIGHTS)],
    "local-whisper": [
        "whisper/models--Systran--faster-whisper-large-v3/snapshots/*/model.bin"
    ],
    "local-f5-tts-thai": ["f5-tts-thai/model_1000000.pt", "share:tts-venv/bin/python"],
    "local-chatterbox": [
        *_hub("ResembleAI/chatterbox", "t3_mtl" + WEIGHTS),
        "share:dub-venv/bin/python",
    ],
    "local-moss-sfx": ["moss-soundeffect-v2/model_index.json", "share:moss-sfx"],
    "local-ace-step": ["acestep/acestep-v15-turbo", "share:acestep"],
    "local-triposr": ["triposr/model.ckpt", "share:triposr-venv/bin/python"],
    "local-hunyuan3d-mini": ["hunyuan3d/tencent", "share:hunyuan3d"],
    "local-unirig": [*_hub("VAST-AI/UniRig", "skeleton", "skin"), "share:unirig"],
    # prod lora links these into sdxl-train on its first run
    "local-sdxl-lora": [*SDXL, "share:sd-scripts/.venv/bin/python"],
}

WHY = {
    "policy": "outside this policy",
    "not_requested": "not the one asked for",
    "metadata_only": "listed only, never chosen",
    "not_installed": "not on this machine",
    "disabled": "switched off in the gateway",
    "not_configured": "not set up in the gateway",
    "scope": "this token may not use it",
    "privacy": "private data stays on this machine",
    "commercial_use": "licence not cleared for paid work",
    "units": "cannot be made in that amount (UNITS)",
    "no_price": "price depends on the job; its own estimate decides when it runs",
    "over_max_usd": "costs more than MAX allows",
    "budget": "the gateway's monthly budget has no room",
}


class RouteError(Exception):
    """The gateway gave no usable answer."""


def off():
    """The owner's switch: a file, since a queued job does not get the login environment."""
    lines = SWITCH.read_text().splitlines() if SWITCH.is_file() else []
    lines.append("PROD_ROUTE=" + os.environ.get("PROD_ROUTE", ""))
    return any(x.replace(" ", "").lower() == "prod_route=off" for x in lines)


def installed(home=None):
    """The gateway's option ids whose files are on this machine."""
    home = pathlib.Path(home or pathlib.Path.home())
    roots = {True: home / ".local/share/prod", False: home / ".cache/prod/models"}
    return sorted(
        option
        for option, paths in LOCAL.items()
        if all(
            any(roots[p.startswith("share:")].glob(p.removeprefix("share:")))
            for p in paths
        )
    )


def base_url():
    url = os.environ.get("PROD_GATEWAY_URL", GATEWAY).rstrip("/")
    u = urllib.parse.urlsplit(url)
    if not (u.scheme == "https" or (u.scheme == "http" and u.hostname in LOCAL_HOSTS)):
        raise RouteError("PROD_GATEWAY_URL must be https")
    return url


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """A redirect would carry the token to another address."""

    def redirect_request(self, *_args, **_kwargs):
        return None


def _direct(method, path, body):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(base_url() + path, data=data, method=method)
    req.add_header("Authorization", f"Bearer {os.environ[TOKEN]}")
    req.add_header("Accept", "application/json")
    if data is not None:
        req.add_header("Content-Type", "application/json")
    try:
        # base_url: https, or http on this machine
        # nosemgrep: python.lang.security.audit.dynamic-urllib-use-detected.dynamic-urllib-use-detected
        with urllib.request.build_opener(
            urllib.request.ProxyHandler({}),
            _NoRedirect,  # straight there, no job-set proxy
        ).open(req, timeout=15) as r:
            answer = json.loads(r.read(2_000_000))
    except urllib.error.HTTPError as e:
        try:
            error = json.loads(e.read(4000)).get("error")
            code = error.get("code") if isinstance(error, dict) else error
        except (ValueError, AttributeError):
            code = None
        raise RouteError(
            f"the gateway answered {e.code} {code or ''}".strip()
        ) from None
    except (OSError, ValueError) as e:
        raise RouteError(f"the gateway did not answer: {type(e).__name__}") from None
    if not isinstance(answer, dict) or answer.get("contract") != CONTRACT:
        raise RouteError("the gateway's answer is not one this tool knows")
    return answer


def call(method, path, body=None):
    """One request, with the read token from the environment or from `secret`."""
    if os.environ.get(TOKEN):
        return _direct(method, path, body)
    if not SECRET.exists():
        raise RouteError(f"no {TOKEN} and no secret tool here")
    try:
        r = subprocess.run(
            [str(SECRET), "run", "--from", f"/ai-gateway:{TOKEN}", "--",
             sys.executable, str(pathlib.Path(__file__).resolve()), "_call", method, path],
            input=json.dumps(body), capture_output=True, text=True, timeout=60, check=False,
        )  # fmt: skip
        if r.returncode:
            raise RouteError((r.stderr.strip().splitlines() or ["no answer"])[-1][:300])
        return json.loads(r.stdout)
    except (OSError, ValueError, subprocess.TimeoutExpired) as e:
        raise RouteError(
            f"the gateway could not be asked: {type(e).__name__}"
        ) from None


def snapshot():
    return call("GET", "/api/ai/capabilities")


def plan(task, **wants):
    """The gateway's choice for a task.
    wants: policy, option, units, max_usd, estimate_usd, privacy_class, commercial."""
    body = {"task": task, "installed": installed(), **wants}
    answer = call("POST", "/api/ai/capabilities/plan", body)
    chosen = answer.get("selected")
    if answer.get("task") != task or (answer.get("status") == "selected") != bool(
        chosen
    ):
        raise RouteError("the gateway's answer does not fit the question")
    return answer


def _privacy():
    value = os.environ.get("PRIVACY", "").strip() or "private"
    if value not in PRIVACY:
        sys.exit(f"PRIVACY must be one of {', '.join(PRIVACY)}: {value}")
    return value


class PaidGate:
    """The gateway's yes for paid calls to one provider, asked before anything is uploaded.

    gate = PaidGate("fal")            stops the job when paid work is not allowed at all
    gate.check(model, usd, left, units=5)  stops it when this model at this price is not;
                                      returns the price to count, never less than usd
    """

    def __init__(self, provider):
        self.provider = provider
        self.options = {}
        if off():
            print("cloud: PROD_ROUTE=off, the AI Gateway is not asked", flush=True)
            return
        self.privacy = _privacy()
        if self.privacy not in ("public", "internal"):
            sys.exit(
                "cloud: this would send the files to an outside service. Add PRIVACY=internal"
                " (our own work) or PRIVACY=public if they may leave this machine;"
                " client or private files stay on the local tools"
            )
        try:
            tasks = snapshot()["tasks"]
            for t in tasks:
                for o in t["options"]:
                    if o["executor"] == "external" and o["provider"] == provider:
                        self.options.setdefault(o["model"], []).append((t["task"], o))
        except RouteError as e:
            self._stop(str(e))
        except (KeyError, TypeError):
            self._stop("the gateway's list cannot be read")
        if not any(o["state"] == "ready" for e in self.options.values() for _, o in e):
            self._stop(f"paid work on {provider} is switched off in the AI Gateway")

    @staticmethod
    def _stop(why):
        sys.exit(f"cloud: not sent, {why}. This call was not paid")

    def check(self, model, usd, left, variant=None, units=None):
        if off():
            return usd
        entries = self.options.get(model, [])
        if variant is not None and len(entries) > 1:
            entries = [
                e
                for e in entries
                if (e[1].get("settings") or {}).get("MODEL") == variant
            ]
        if len(entries) != 1:
            self._stop(f"{model} is not in the AI Gateway's list")
        task, o = entries[0]
        price = o.get("price") or {}
        if not price.get("usd"):
            self._stop(f"{model} has no price in the AI Gateway")
        # The tool's own count is the least it can cost; the gateway prices the units itself.
        amount = {"estimate_usd": max(usd, 1e-6)}
        if units is not None:
            amount["units"] = units
        elif not price.get("varies"):
            self._stop(
                f"{o['id']} is priced by the {price['unit']} and the job did not say how many"
            )
        try:
            answer = plan(
                task,
                policy="custom",
                option=o["id"],
                **amount,
                # rounding to a millionth of a dollar must not turn a yes into a no
                max_usd=min(left + 1e-5, 100),
                privacy_class=self.privacy,
                commercial=os.environ.get("COMMERCIAL") == "1",
            )
        except RouteError as e:
            self._stop(str(e))
        chosen = answer["selected"]
        if not chosen:
            reason = next(
                (
                    s["reason"]
                    for s in answer.get("skipped", [])
                    if s["option"] == o["id"]
                ),
                "",
            )
            self._stop(
                f"the AI Gateway says no to {o['id']}: {WHY.get(reason, reason)}"
            )
        if chosen.get("option") != o["id"] or chosen.get("model") != model:
            self._stop("the AI Gateway chose another model")
        # The registry's own minimum can be more than prod counted.
        cost = chosen.get("estimated_usd")
        if type(cost) not in (int, float) or not 0 <= cost < math.inf:
            self._stop("the AI Gateway gave no price")
        cost = max(usd, cost)
        if cost > left + 1e-5:
            self._stop(f"{o['id']} costs more than is left of CLOUD_MAX")
        print(f"cloud: the AI Gateway allows {o['id']}", flush=True)
        return cost


# The setting that carries a plan's UNITS. The other tools take the amount from the pushed files.
AMOUNT = {t: "SECONDS" for t in ("i2v", "sfx", "sound", "video", "motion", "compose")}
AMOUNT["gen"] = "COUNT"


def how(option, wants=None):
    """The command that runs an option, with the settings the plan was asked for."""
    if option["executor"] == "gateway":
        return f"AI Gateway {option.get('endpoint', '')}"
    try:
        import prod_tools

        command = prod_tools.CAPS[option["tool"]][0]
    except (ImportError, KeyError):
        command = f"prod tool {option.get('tool', '?')}"
    # what the tool needs to run this very model, even when the command shows it as a choice
    settings = dict(option.get("settings") or {})
    wants = wants or {}
    name = AMOUNT.get(option.get("tool"))
    # a free tool keeps its own default; a paid one makes what was priced
    units = wants.get(
        "units", option.get("units") if option["executor"] == "external" else None
    )
    if name and units:
        settings[name] = f"{units:g}"
        if option["tool"] in ("sfx", "sound"):
            settings["COUNT"] = (
                "1"  # the plan is for one sound; the tool makes two by itself
            )
    if option["executor"] == "external":
        settings["PRIVACY"] = wants.get("privacy_class", "internal")
        settings["CLOUD_MAX"] = f"{wants.get('max_usd', 2):g}"
        if wants.get("commercial"):
            settings["COMMERCIAL"] = "1"
    for k in option.get("needs") or {}:
        if f" {k}=" not in command:
            settings[k] = "<name>"
    return " ".join([command, *(f"{k}={v}" for k, v in settings.items())])


def show_all(data, have):
    for t in data["tasks"]:
        print(f"{t['task']}  ({t['label']})")
        if not t["options"]:
            print("    nothing can run this yet")
        for o in t["options"]:
            state = o["state"]
            if state == "caller_reported":
                state = "on this machine" if o["id"] in have else "not on this machine"
            price = o.get("price")
            cost = (
                f"${price['usd']:g}/{price['unit']}" if price
                else "free" if o["executor"] == "local" else "price unknown"
            )  # fmt: skip
            print(f"    {o['id']:<30} {state:<20} {cost:<16} {o['model']}")


def cli(argv):
    as_json = "--json" in argv
    argv = [a for a in argv if a != "--json"]
    if argv and argv[0] in ("-h", "--help"):
        print(__doc__)
        return
    try:
        if not argv:
            data, have = snapshot(), installed()
            if as_json:
                print(
                    json.dumps(
                        {**data, "installed": have}, ensure_ascii=False, indent=1
                    )
                )
            else:
                show_all(data, have)
            return
        task, wants = argv[0], {}
        for a in argv[1:]:
            key, _, value = a.partition("=")
            try:
                if key == "POLICY" and value in POLICIES:
                    wants["policy"] = value
                elif key == "OPTION" and value:
                    wants["option"] = value
                elif key == "UNITS":
                    wants["units"] = float(value)
                elif key == "MAX":
                    wants["max_usd"] = float(value)
                elif key == "PRIVACY" and value in PRIVACY:
                    wants["privacy_class"] = value
                elif key == "COMMERCIAL" and value in ("0", "1"):
                    wants["commercial"] = value == "1"
                else:
                    raise ValueError
            except ValueError:
                sys.exit(f"route: cannot use {a!r}; see prod-ai route --help")
        if "option" in wants:
            if "policy" in wants:
                sys.exit("route: OPTION or POLICY, not both")
            wants["policy"] = "custom"
        answer = plan(task, **wants)
    except RouteError as e:
        sys.exit(
            f"route: {e}. Local tools still work: prod tools {argv[0] if argv else ''}".rstrip()
        )
    if as_json:
        print(json.dumps(answer, ensure_ascii=False, indent=1))
    elif answer["selected"]:
        s = answer["selected"]
        print(f"{task}: {s['option']}  ({s['model']}, about ${s['estimated_usd']:g})")
        print(f"  run: {how(s, wants)}")
        if s.get("commercial_use") != "yes":
            print(f"  licence to check before paid work: {s.get('licence', '?')}")
        for o in answer["alternatives"]:
            print(
                f"  or:  {o['option']}  (about ${o['estimated_usd']:g})  {how(o, wants)}"
            )
    else:
        print(f"{task}: nothing fits")
    if not as_json:
        for s in answer["skipped"]:
            print(f"  no:  {s['option']}: {WHY.get(s['reason'], s['reason'])}")
    if not answer["selected"]:
        sys.exit(1)


if __name__ == "__main__":
    if sys.argv[1:2] == [
        "_call"
    ]:  # the child of call(), with the token in its environment
        try:
            print(json.dumps(_direct(sys.argv[2], sys.argv[3], json.load(sys.stdin))))
        except (RouteError, KeyError) as e:
            sys.exit(str(e))
    else:
        cli(sys.argv[1:])
