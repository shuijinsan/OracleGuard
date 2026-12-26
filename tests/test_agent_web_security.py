from __future__ import annotations

import json
import socket
import threading
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import pytest

from oracle_guard.agent import web
from oracle_guard.agent.web_security import (
    SecurityError,
    SecurityPolicy,
    check_body_length,
    check_origin,
    inject_bootstrap,
)


@pytest.fixture
def client(tmp_path: Path):
    httpd = web.serve(tmp_path, host="127.0.0.1", port=0)
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    host, port = httpd.server_address
    base = f"http://{host}:{port}"
    try:
        yield base, tmp_path
    finally:
        httpd.shutdown()
        httpd.server_close()
        thread.join(timeout=2)


def _raw(base: str, request_line: str) -> str:
    host, port = base.replace("http://", "").split(":")
    with socket.create_connection((host, int(port)), timeout=10) as sock:
        sock.sendall(request_line.encode("utf-8"))
        return sock.recv(8192).decode("utf-8", errors="replace")


def _post(base: str, path: str, payload: dict, headers: dict | None = None):
    merged = {"Content-Type": "application/json"}
    merged.update(headers or {})
    request = Request(base + path, data=json.dumps(payload).encode("utf-8"), headers=merged, method="POST")
    try:
        with urlopen(request, timeout=10) as response:
            return response.status, json.loads(response.read().decode("utf-8"))
    except HTTPError as exc:
        return exc.code, json.loads(exc.read().decode("utf-8"))


def test_post_without_token_is_refused(client):
    base, _ = client
    status, body = _post(base, "/api/preflight", {"manifest": "missing.json"})
    assert status == 403
    assert "X-OracleGuard-Token" in body["error"]


def test_post_with_wrong_token_is_refused(client):
    base, _ = client
    status, body = _post(base, "/api/preflight", {"manifest": "missing.json"}, {"X-OracleGuard-Token": "not-the-token"})
    assert status == 403
    assert "does not match" in body["error"]


def test_foreign_origin_is_refused_even_with_a_valid_token(client):
    base, _ = client
    with urlopen(base + "/api/session", timeout=10) as response:
        token = json.loads(response.read().decode("utf-8"))["token"]

    status, body = _post(
        base,
        "/api/preflight",
        {"manifest": "missing.json"},
        {"X-OracleGuard-Token": token, "Origin": "https://evil.example"},
    )
    assert status == 403
    assert "loopback origin" in body["error"]


def test_oversized_body_is_refused_before_execution(tmp_path: Path):
    policy = SecurityPolicy()
    with pytest.raises(SecurityError) as exc:
        check_body_length(policy.max_body_bytes + 1, policy)
    assert exc.value.code == "BODY_TOO_LARGE"


def test_session_endpoint_publishes_token_and_limits(client):
    base, _ = client
    with urlopen(base + "/api/session", timeout=10) as response:
        payload = json.loads(response.read().decode("utf-8"))
        headers = dict(response.headers)
    assert payload["header"] == "X-OracleGuard-Token"
    assert payload["max_body_bytes"] == 1_000_000
    assert "not authentication" in payload["note"]
    assert headers.get("X-Content-Type-Options") == "nosniff"
    assert headers.get("X-Frame-Options") == "DENY"


def test_dashboard_page_carries_the_fetch_bootstrap(client):
    base, _ = client
    with urlopen(base + "/", timeout=10) as response:
        html = response.read().decode("utf-8")
    assert "__ORACLEGUARD_TOKEN__" in html
    assert html.count("__ORACLEGUARD_TOKEN__") >= 1
    assert "X-OracleGuard-Token" in html


def test_inject_bootstrap_is_idempotent():
    policy = SecurityPolicy(token="t0ken")
    once = inject_bootstrap("<head><title>x</title></head>", policy)
    twice = inject_bootstrap(once, policy)
    assert once == twice
    assert once.count("window.__ORACLEGUARD_TOKEN__") == 1


def test_origin_policy_rejects_cross_site_referer():
    with pytest.raises(SecurityError) as exc:
        check_origin({"Referer": "https://evil.example/app"})
    assert exc.value.code == "ORIGIN_NOT_LOOPBACK"
    check_origin({"Origin": "http://127.0.0.1:8765"})
    check_origin({})


def test_foreign_host_header_is_refused(client):
    base, _ = client
    raw = _raw(
        base,
        "GET /api/health HTTP/1.1\r\nHost: oracleguard.example\r\nConnection: close\r\n\r\n",
    )
    assert "403" in raw.splitlines()[0]
