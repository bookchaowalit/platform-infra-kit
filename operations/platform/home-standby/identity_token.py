#!/usr/bin/env python3
"""Ask identity for a real short-lived token, as a program does. Runs on WSL; prints no token and no key.

  secret run --from /posture-monitor:POSTURE_IDENTITY_PRIVATE_KEY_PEM -- identity_token.py [address]

The key signs here and stays here: only the signed request, good for one minute and one use, leaves this machine.
"""

import base64
import json
import os
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid

ADDRESS = "https://identity.bookchaowalit.com"
# The name in every token; the services compare it, so it does not move with the address.
ISSUER = "https://identity-api-production-fad1.up.railway.app"
CLIENT = "posture-monitor"


def b64(data):
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def form(address=ADDRESS):
    """The body of POST /v1/token, signed for this address."""
    now = int(time.time())
    claims = {
        "iss": CLIENT,
        "sub": CLIENT,
        "aud": f"{address}/v1/token",
        "iat": now,
        "exp": now + 60,
        "jti": str(uuid.uuid4()),
    }
    head = json.dumps({"alg": "RS256", "typ": "JWT"}).encode()
    unsigned = f"{b64(head)}.{b64(json.dumps(claims).encode())}"
    read, write = os.pipe()  # the key goes to openssl through a pipe, never to a file
    os.write(write, os.environ["POSTURE_IDENTITY_PRIVATE_KEY_PEM"].encode())
    os.close(write)
    signature = subprocess.run(
        ["openssl", "dgst", "-sha256", "-sign", f"/dev/fd/{read}"],
        input=unsigned.encode(),
        capture_output=True,
        check=True,
        pass_fds=[read],
    ).stdout
    os.close(read)
    return urllib.parse.urlencode(
        {
            "grant_type": "client_credentials",
            "client_assertion_type": "urn:ietf:params:oauth:client-assertion-type:jwt-bearer",
            "client_assertion": f"{unsigned}.{b64(signature)}",
            "audience": "security-api",
            "scope": "audit:read",
        }
    )


def issued(answer):
    """True when the answer holds a token that names the issuer the services trust."""
    body = json.loads(answer)["access_token"].split(".")[1]
    claims = json.loads(base64.urlsafe_b64decode(body + "=" * (-len(body) % 4)))
    return claims["iss"] == ISSUER and claims["client_id"] == CLIENT


def exchange(address=ADDRESS, place=None):
    """200 when identity at this address gives a good token, else what went wrong.

    place: "home" or "railway", when it matters who answered. Only home is behind Cloudflare, which marks each answer.
    """
    request = urllib.request.Request(
        f"{address}/v1/token", form(address).encode(), {"User-Agent": "home-standby"}
    )
    try:
        # nosemgrep: python.lang.security.audit.dynamic-urllib-use-detected.dynamic-urllib-use-detected
        answer = urllib.request.urlopen(request, timeout=20)
        if place and place != ("home" if answer.headers.get("cf-ray") else "railway"):
            return "from the old place"
        return answer.status if issued(answer.read()) else "a token of another issuer"
    except urllib.error.HTTPError as error:
        return error.code
    except (OSError, ValueError, KeyError) as error:
        return type(error).__name__


if __name__ == "__main__":
    told = exchange(*sys.argv[1:2])
    print("token exchange:", told)
    sys.exit(told != 200)
