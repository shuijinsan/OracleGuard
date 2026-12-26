"""Local-web security policy shared by every dashboard route.

The dashboard is a loopback-only tool that still runs real Core subprocesses and
can approve code changes, so browser-originated requests get four independent
checks:

* ``Host`` must be a loopback name (already enforced before this module).
* ``Origin``/``Referer``, when present, must also be loopback — that stops any
  cross-site page from driving the API.
* Every state-changing request must carry the per-process session token in
  ``X-OracleGuard-Token``; a cross-site form or ``<img>`` cannot set a custom
  header, and a cross-site ``fetch`` would need a CORS preflight we never allow.
* Bodies are size-limited and errors are returned as stable JSON codes.

This is CSRF defence for a single-user local tool, not authentication: anyone
who can read the token from the local process can act. It is documented as such
instead of being presented as a security boundary against local attackers.
"""

from __future__ import annotations

import secrets
from dataclasses import dataclass, field
from typing import Any, Mapping
from urllib.parse import urlparse

LOOPBACK_HOSTS = {"127.0.0.1", "localhost", "::1"}
MAX_BODY_BYTES = 1_000_000
TOKEN_HEADER = "X-OracleGuard-Token"


class SecurityError(Exception):
    """Request refused by the local security policy."""

    def __init__(self, status: int, code: str, message: str) -> None:
        super().__init__(f"{code}: {message}")
        self.status = status
        self.code = code
        self.message = message


@dataclass
class SecurityPolicy:
    token: str = field(default_factory=lambda: secrets.token_urlsafe(32))
    max_body_bytes: int = MAX_BODY_BYTES
    allow_requests_without_token: bool = False

    def session_payload(self) -> dict[str, Any]:
        return {
            "token": self.token,
            "header": TOKEN_HEADER,
            "max_body_bytes": self.max_body_bytes,
            "note": "local single-user CSRF token; not authentication",
        }


def check_host(host_header: str) -> None:
    hostname = urlparse("http://" + host_header).hostname
    if hostname not in LOOPBACK_HOSTS:
        raise SecurityError(403, "HOST_NOT_LOOPBACK", "only loopback Host headers are allowed")


def check_origin(headers: Mapping[str, str]) -> None:
    for name in ("Origin", "Referer"):
        value = headers.get(name)
        if not value:
            continue
        hostname = urlparse(value).hostname
        if hostname not in LOOPBACK_HOSTS:
            raise SecurityError(403, "ORIGIN_NOT_LOOPBACK", f"{name} {value} is not a loopback origin")


def check_token(headers: Mapping[str, str], policy: SecurityPolicy) -> None:
    if policy.allow_requests_without_token:
        return
    supplied = headers.get(TOKEN_HEADER) or ""
    if not supplied:
        raise SecurityError(403, "CSRF_TOKEN_MISSING", f"{TOKEN_HEADER} header is required")
    if not secrets.compare_digest(supplied, policy.token):
        raise SecurityError(403, "CSRF_TOKEN_INVALID", "session token does not match this server")


def check_body_length(length: int, policy: SecurityPolicy) -> int:
    if length < 0:
        raise SecurityError(413, "BODY_LENGTH_INVALID", "Content-Length must be positive")
    if length > policy.max_body_bytes:
        raise SecurityError(413, "BODY_TOO_LARGE", f"request body exceeds {policy.max_body_bytes} bytes")
    return length


def check_write_request(headers: Mapping[str, str], length: int, policy: SecurityPolicy) -> int:
    """All POST checks in one call, in a stable order."""

    check_host(headers.get("Host", ""))
    check_origin(headers)
    check_token(headers, policy)
    return check_body_length(length, policy)


SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
    "Cross-Origin-Resource-Policy": "same-origin",
    "Content-Security-Policy": (
        "default-src 'self'; img-src 'self' data:; "
        "style-src 'self' 'unsafe-inline'; script-src 'self' 'unsafe-inline'; "
        "connect-src 'self'; frame-ancestors 'none'; base-uri 'none'"
    ),
}


def bootstrap_script(policy: SecurityPolicy) -> str:
    """Injected into the dashboard so its own fetches carry the session token."""

    return (
        "<script>\n"
        "(function(){\n"
        f"  var TOKEN = {policy.token!r};\n"
        f"  var HEADER = {TOKEN_HEADER!r};\n"
        "  window.__ORACLEGUARD_TOKEN__ = TOKEN;\n"
        "  var originalFetch = window.fetch.bind(window);\n"
        "  window.fetch = function(input, init){\n"
        "    var options = Object.assign({}, init || {});\n"
        "    var method = (options.method || 'GET').toUpperCase();\n"
        "    if (method !== 'GET' && method !== 'HEAD') {\n"
        "      var headers = new Headers(options.headers || {});\n"
        "      headers.set(HEADER, TOKEN);\n"
        "      options.headers = headers;\n"
        "    }\n"
        "    return originalFetch(input, options);\n"
        "  };\n"
        "})();\n"
        "</script>\n"
    )


def inject_bootstrap(html: str, policy: SecurityPolicy) -> str:
    head = "<head>"
    if head not in html or "__ORACLEGUARD_TOKEN__" in html:
        return html
    return html.replace(head, head + "\n" + bootstrap_script(policy), 1)
