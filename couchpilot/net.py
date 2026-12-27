# Copyright 2026 Kanata Juichiro | SmartFront AI. Free for personal use, not for sale: see LICENSE.md and COMMERCIAL.md.
# SPDX-License-Identifier: LicenseRef-PolyForm-Strict-1.0.0
"""Fetching from the internet, with the rules on what a stranger's address may make this Mac do."""

import ipaddress
import socket
import ssl
import urllib.error
import urllib.request
from http.client import HTTPResponse
from urllib.parse import urlsplit

EVERYWHERE = ("user-agent", "referer", "origin")
AT_HOME = ("cookie", "authorization")  # a login goes back to the site it came from, and to no other


def tls() -> ssl.SSLContext:
    import certifi

    return ssl.create_default_context(cafile=certifi.where())


def may_fetch(url: str, origin: str | None) -> bool:
    """A playlist is a stranger's text: it may not send this Mac to addresses inside the home network."""
    u = urlsplit(url)
    if u.scheme not in ("http", "https") or not u.hostname:
        return False
    if u.hostname == origin:
        return True
    try:
        found = {str(info[4][0]) for info in socket.getaddrinfo(u.hostname, None)}
    except OSError:
        return True  # the fetch itself will fail and say so
    return all(ipaddress.ip_address(address.split("%")[0]).is_global for address in found)


def fetch(
    url: str, headers: dict, origin: str | None, span: str | None = None, timeout: float = 20
) -> HTTPResponse:
    """Opens an address as the browser would, with its headers. `span` is a Range header."""

    def request(to: str) -> urllib.request.Request:
        same = urlsplit(to).hostname == origin
        kept = EVERYWHERE + AT_HOME if same else EVERYWHERE
        sent = {k: v for k, v in headers.items() if k.lower() in kept}
        return urllib.request.Request(to, headers=sent | ({"Range": span} if span else {}))

    class Redirects(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, req, fp, code, msg, headers, newurl):
            if not may_fetch(newurl, origin):
                raise urllib.error.URLError("redirected inside the home network")
            return request(newurl)

    if not may_fetch(url, origin):
        raise urllib.error.URLError("not a public address")
    opener = urllib.request.build_opener(Redirects, urllib.request.HTTPSHandler(context=tls()))
    return opener.open(request(url), timeout=timeout)
