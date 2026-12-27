# Copyright 2026 Kanata Juichiro | SmartFront AI. Free for personal use, not for sale: see LICENSE.md and COMMERCIAL.md.
# SPDX-License-Identifier: LicenseRef-PolyForm-Strict-1.0.0
"""One question to a server of films, and its answer or a refusal in plain words."""

import json
import urllib.error
import urllib.request
from typing import Any
from urllib.parse import urlsplit

from ..net import tls
from ..refusals import Refusal

NAME = "CouchPilot/1.0 (home TV remote)"
LIMIT = 12_000_000


def ask(
    url: str,
    headers: dict | None = None,
    body: Any = None,
    method: str | None = None,
    timeout: float = 8,
    raw: bool = False,
) -> Any:
    """What the server says, read as JSON; or as it comes, with `raw`."""
    data = None if body is None else json.dumps(body).encode()
    sent = {"Accept": "application/json", "User-Agent": NAME}
    if data:
        sent["Content-Type"] = "application/json"
    request = urllib.request.Request(url, data, sent | (headers or {}), method=method)
    context = tls() if url.startswith("https") else None
    try:
        with urllib.request.urlopen(request, timeout=timeout, context=context) as r:
            out = r.read(LIMIT)
    except urllib.error.HTTPError as e:
        if e.code in (401, 403):
            problem = "Media library authorization expired"
            raise Refusal("not_confirmed", problem, "Reconnect it in Settings.") from e
        raise Refusal("site_unreachable", f"Server returned an error ({e.code})") from e
    except (OSError, ValueError) as e:
        hint = f"{urlsplit(url).hostname}: {type(e).__name__}. Make sure the server is online."
        raise Refusal("site_unreachable", "Media server isn't responding", hint) from e
    if raw:
        return out
    try:
        return json.loads(out) if out.strip() else {}
    except ValueError as e:
        problem = "Couldn't read the response from your media server"
        raise Refusal("site_unreachable", problem) from e
