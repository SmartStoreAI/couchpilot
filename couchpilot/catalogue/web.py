# Copyright 2026 Kanata Juichiro | SmartFront AI. Free for personal use, not for sale: see LICENSE.md and COMMERCIAL.md.
# SPDX-License-Identifier: LicenseRef-PolyForm-Strict-1.0.0
"""Asking the open catalogues, which need no account."""

import json
import urllib.request
from http.client import HTTPResponse
from typing import Any

from ..net import tls


def visit(url: str, body: Any = None, timeout: float = 8) -> HTTPResponse:
    headers = {"User-Agent": "tv-couch"}
    data = None
    if body is not None:
        data = json.dumps(body).encode()
        headers["Content-Type"] = "application/json"
    request = urllib.request.Request(url, data, headers)
    return urllib.request.urlopen(request, timeout=timeout, context=tls())


def answer(url: str, body: Any = None, timeout: float = 8) -> Any:
    with visit(url, body, timeout) as r:
        return json.load(r)
