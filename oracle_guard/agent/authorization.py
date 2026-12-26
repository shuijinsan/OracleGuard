"""Hash-bound human approval tokens for repair execution.

The approval is deliberately *not* a bare boolean.  A token binds together the
task, the repair round, the candidate bytes, the frozen acceptance contract and
an expiry, so an approval taken for round 1 cannot be replayed against round 2,
against a different candidate, or after the contract changed.

This is tamper-evident (a digest over the canonical payload), not a
cryptographic signature: there is no server secret in a local single-user tool.
Anyone who can write the task directory can forge a token, which is exactly the
same trust level as the existing local `authorization.json`.  Do not describe it
as cryptographic approval.
"""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from .guard_tools import AgentToolError, resolve_within
from .storage import read_json

TOKEN_VERSION = "approval.v1"
DEFAULT_TTL_SECONDS = 900


class ApprovalError(Exception):
    """Approval token is missing, stale, replayed or not about this candidate."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(f"{code}: {message}")
        self.code = code
        self.message = message


def _canonical(payload: dict[str, Any]) -> bytes:
    return json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def _sha(payload: dict[str, Any]) -> str:
    return hashlib.sha256(_canonical(payload)).hexdigest()


def _utc_now(now: datetime | None = None) -> datetime:
    value = now or datetime.now(timezone.utc)
    return value if value.tzinfo else value.replace(tzinfo=timezone.utc)


def contract_digest(*, repo_root: str | Path, manifest_reference: str | Path) -> str:
    """Digest of the part of the manifest that defines what "accepted" means.

    Paths, T0/T1 byte hashes, frozen mutant hash and expected mutant ids are
    included; cosmetic fields such as ``created_at_utc`` and ``note`` are not.
    """

    repo = Path(repo_root).resolve()
    try:
        manifest_path = resolve_within(repo, manifest_reference)
        manifest = read_json(manifest_path)
        tests = manifest["tests"]
        payload = {
            "schema_version": manifest.get("schema_version"),
            "baseline": (manifest.get("baseline") or {}).get("sha256_bytes"),
            "t0": {"path": tests["t0"]["path"], "sha256_bytes": tests["t0"]["sha256_bytes"]},
            "t1": {"path": tests["t1"]["path"], "sha256_bytes": tests["t1"]["sha256_bytes"]},
            "expected_mutant_ids": sorted(str(item) for item in manifest.get("expected_mutant_ids") or []),
            "mutants_sha256": (manifest.get("mutants") or {}).get("sha256_bytes"),
        }
    except (OSError, KeyError, TypeError, ValueError, AgentToolError) as exc:
        raise ApprovalError("CONTRACT_UNREADABLE", f"cannot derive the acceptance contract digest: {exc}") from exc
    return _sha(payload)


def issue_approval(
    *,
    task_id: str,
    repair_round: int,
    candidate_sha256: str,
    contract_digest_value: str,
    authorized_by: str,
    note: str = "",
    scope: list[str] | None = None,
    ttl_seconds: int = DEFAULT_TTL_SECONDS,
    now: datetime | None = None,
) -> dict[str, Any]:
    """Create a token for exactly one (task, round, candidate, contract)."""

    identity = str(authorized_by or "").strip()
    if not identity:
        raise ApprovalError("AUTHORIZED_BY_REQUIRED", "authorized_by must identify the approver")
    if not str(candidate_sha256 or "").strip():
        raise ApprovalError("CANDIDATE_SHA_REQUIRED", "candidate_sha256 is required")
    if not str(contract_digest_value or "").strip():
        raise ApprovalError("CONTRACT_DIGEST_REQUIRED", "contract digest is required")
    if int(ttl_seconds) <= 0:
        raise ApprovalError("INVALID_TTL", "ttl_seconds must be positive")

    issued_at = _utc_now(now)
    body: dict[str, Any] = {
        "version": TOKEN_VERSION,
        "task_id": str(task_id),
        "repair_round": int(repair_round),
        "candidate_sha256": str(candidate_sha256),
        "contract_digest": str(contract_digest_value),
        "authorized_by": identity,
        "note": str(note or ""),
        "scope": sorted(str(item) for item in (scope or [])),
        "issued_at": issued_at.isoformat(),
        "expires_at": (issued_at + timedelta(seconds=int(ttl_seconds))).isoformat(),
    }
    body["digest"] = _sha(body)
    body["token_id"] = body["digest"][:16]
    return body


def verify_approval(
    token: dict[str, Any] | None,
    *,
    task_id: str,
    repair_round: int,
    candidate_sha256: str,
    contract_digest_value: str,
    now: datetime | None = None,
) -> dict[str, Any]:
    """Raise :class:`ApprovalError` unless the token is valid for this exact action."""

    if not isinstance(token, dict) or not token:
        raise ApprovalError("APPROVAL_MISSING", "no approval token was supplied")

    expected = dict(token)
    claimed = expected.pop("digest", None)
    expected.pop("token_id", None)
    if not claimed:
        raise ApprovalError("APPROVAL_DIGEST_MISSING", "approval token has no digest")
    if _sha(expected) != claimed:
        raise ApprovalError("APPROVAL_DIGEST_MISMATCH", "approval token payload was modified after issuing")

    if str(token.get("task_id") or "") != str(task_id):
        raise ApprovalError("APPROVAL_TASK_MISMATCH", "approval belongs to a different task")
    if int(token.get("repair_round", -1)) != int(repair_round):
        raise ApprovalError("APPROVAL_ROUND_MISMATCH", "approval belongs to a different repair round")
    if str(token.get("candidate_sha256") or "") != str(candidate_sha256):
        raise ApprovalError("APPROVAL_CANDIDATE_MISMATCH", "approval was issued for different candidate bytes")
    if str(token.get("contract_digest") or "") != str(contract_digest_value):
        raise ApprovalError("APPROVAL_CONTRACT_MISMATCH", "the acceptance contract changed after approval")
    if not str(token.get("authorized_by") or "").strip():
        raise ApprovalError("APPROVAL_AUTHORIZER_MISSING", "approval has no approver identity")

    try:
        expires_at = datetime.fromisoformat(str(token["expires_at"]))
    except (KeyError, ValueError) as exc:
        raise ApprovalError("APPROVAL_EXPIRY_INVALID", "approval token has no readable expiry") from exc
    if _utc_now(now) >= (expires_at if expires_at.tzinfo else expires_at.replace(tzinfo=timezone.utc)):
        raise ApprovalError("APPROVAL_EXPIRED", f"approval expired at {token['expires_at']}")

    return token


def approval_summary(token: dict[str, Any]) -> dict[str, Any]:
    """Small, log-safe view of a token (no note, no free text)."""

    return {
        "token_id": token.get("token_id"),
        "task_id": token.get("task_id"),
        "repair_round": token.get("repair_round"),
        "candidate_sha256": token.get("candidate_sha256"),
        "contract_digest": token.get("contract_digest"),
        "authorized_by": token.get("authorized_by"),
        "expires_at": token.get("expires_at"),
    }
