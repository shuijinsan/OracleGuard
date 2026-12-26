from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from oracle_guard.agent.authorization import (
    ApprovalError,
    contract_digest,
    issue_approval,
    verify_approval,
)
from oracle_guard.agent.execution_gate import ExecutionDenied, authorize_execution

MANIFEST = {
    "schema_version": "test",
    "created_at_utc": "2026-12-26T00:00:00Z",
    "baseline": {"sha256_bytes": "baseline-sha"},
    "tests": {
        "t0": {"path": "fixtures/t0.py", "sha256_bytes": "t0-sha"},
        "t1": {"path": "fixtures/t1.py", "sha256_bytes": "t1-sha"},
    },
    "expected_mutant_ids": ["M012", "M013"],
    "mutants": {"sha256_bytes": "mutants-sha"},
    "note": "cosmetic",
}


def _repo(tmp_path: Path) -> Path:
    (tmp_path / "fixtures").mkdir()
    (tmp_path / "manifest.json").write_text(json.dumps(MANIFEST), encoding="utf-8")
    return tmp_path


def _sha(tmp_path: Path) -> str:
    from oracle_guard.integrity import sha_bytes

    return sha_bytes(b"def test_x():\n    assert True\n")


def test_contract_digest_ignores_cosmetic_fields_and_tracks_expected_ids(tmp_path: Path):
    repo = _repo(tmp_path)
    first = contract_digest(repo_root=repo, manifest_reference="manifest.json")

    changed = dict(MANIFEST)
    changed["created_at_utc"] = "2027-01-01T00:00:00Z"
    changed["note"] = "another note"
    (repo / "manifest.json").write_text(json.dumps(changed), encoding="utf-8")
    assert contract_digest(repo_root=repo, manifest_reference="manifest.json") == first

    changed["expected_mutant_ids"] = ["M012"]
    (repo / "manifest.json").write_text(json.dumps(changed), encoding="utf-8")
    assert contract_digest(repo_root=repo, manifest_reference="manifest.json") != first


def test_contract_digest_fails_closed_when_manifest_is_missing(tmp_path: Path):
    with pytest.raises(ApprovalError) as exc:
        contract_digest(repo_root=tmp_path, manifest_reference="missing.json")
    assert exc.value.code == "CONTRACT_UNREADABLE"


def _token(tmp_path: Path, **overrides):
    repo = _repo(tmp_path) if not (tmp_path / "manifest.json").is_file() else tmp_path
    params = {
        "task_id": "og_t1",
        "repair_round": 1,
        "candidate_sha256": _sha(tmp_path),
        "contract_digest_value": contract_digest(repo_root=repo, manifest_reference="manifest.json"),
        "authorized_by": "reviewer",
        "note": "read the diff",
        "scope": ["fixtures/t1.py"],
    }
    params.update(overrides)
    return issue_approval(**params)


def test_approval_roundtrip_and_summary_is_stable(tmp_path: Path):
    token = _token(tmp_path)
    assert token["token_id"] == token["digest"][:16]

    verified = verify_approval(
        token,
        task_id="og_t1",
        repair_round=1,
        candidate_sha256=_sha(tmp_path),
        contract_digest_value=token["contract_digest"],
    )
    assert verified["authorized_by"] == "reviewer"


def test_approval_is_bound_to_task_round_candidate_and_contract(tmp_path: Path):
    token = _token(tmp_path)
    cases = [
        ({"task_id": "og_other"}, "APPROVAL_TASK_MISMATCH"),
        ({"repair_round": 2}, "APPROVAL_ROUND_MISMATCH"),
        ({"candidate_sha256": "0" * 64}, "APPROVAL_CANDIDATE_MISMATCH"),
        ({"contract_digest_value": "other-digest"}, "APPROVAL_CONTRACT_MISMATCH"),
    ]
    for override, code in cases:
        arguments = {
            "task_id": "og_t1",
            "repair_round": 1,
            "candidate_sha256": _sha(tmp_path),
            "contract_digest_value": token["contract_digest"],
        }
        arguments.update(override)
        with pytest.raises(ApprovalError) as exc:
            verify_approval(token, **arguments)
        assert exc.value.code == code


def test_approval_rejects_tampering_and_expiry(tmp_path: Path):
    token = _token(tmp_path)
    tampered = dict(token)
    tampered["repair_round"] = 2
    with pytest.raises(ApprovalError) as exc:
        verify_approval(
            tampered,
            task_id="og_t1",
            repair_round=2,
            candidate_sha256=_sha(tmp_path),
            contract_digest_value=token["contract_digest"],
        )
    assert exc.value.code == "APPROVAL_DIGEST_MISMATCH"

    expired = issue_approval(
        task_id="og_t1",
        repair_round=1,
        candidate_sha256=_sha(tmp_path),
        contract_digest_value=token["contract_digest"],
        authorized_by="reviewer",
        ttl_seconds=60,
        now=datetime.now(timezone.utc) - timedelta(hours=1),
    )
    with pytest.raises(ApprovalError) as exc:
        verify_approval(
            expired,
            task_id="og_t1",
            repair_round=1,
            candidate_sha256=_sha(tmp_path),
            contract_digest_value=token["contract_digest"],
        )
    assert exc.value.code == "APPROVAL_EXPIRED"


def test_issue_requires_an_identity(tmp_path: Path):
    with pytest.raises(ApprovalError) as exc:
        _token(tmp_path, authorized_by="   ")
    assert exc.value.code == "AUTHORIZED_BY_REQUIRED"


def test_execution_gate_grants_only_for_the_exact_staged_bytes(tmp_path: Path):
    repo = _repo(tmp_path)
    staged = repo / "graph_candidates" / "candidate.py"
    staged.parent.mkdir()
    staged.write_bytes(b"def test_x():\n    assert True\n")
    token = _token(tmp_path)

    grant = authorize_execution(
        repo_root=repo,
        task_id="og_t1",
        repair_round=1,
        candidate_path=staged,
        candidate_sha256=_sha(tmp_path),
        contract_digest_value=token["contract_digest"],
        approval_token=token,
        target_rel_path="fixtures/t1.py",
        max_repair_rounds=2,
    )
    assert grant["granted"] is True
    assert grant["candidate_rel_path"] == "graph_candidates/candidate.py"

    staged.write_bytes(b"def test_x():\n    assert 1\n")
    with pytest.raises(ExecutionDenied) as exc:
        authorize_execution(
            repo_root=repo,
            task_id="og_t1",
            repair_round=1,
            candidate_path=staged,
            candidate_sha256=_sha(tmp_path),
            contract_digest_value=token["contract_digest"],
            approval_token=token,
            target_rel_path="fixtures/t1.py",
        )
    assert exc.value.code == "CANDIDATE_HASH_MISMATCH"


def test_execution_gate_rejects_scope_path_and_budget(tmp_path: Path):
    repo = _repo(tmp_path)
    staged = repo / "graph_candidates" / "candidate.py"
    staged.parent.mkdir()
    staged.write_bytes(b"def test_x():\n    assert True\n")
    token = _token(tmp_path)

    with pytest.raises(ExecutionDenied) as exc:
        authorize_execution(
            repo_root=repo,
            task_id="og_t1",
            repair_round=1,
            candidate_path=staged,
            candidate_sha256=_sha(tmp_path),
            contract_digest_value=token["contract_digest"],
            approval_token=token,
            target_rel_path="fixtures/other.py",
        )
    assert exc.value.code == "SCOPE_VIOLATION"

    with pytest.raises(ExecutionDenied) as exc:
        authorize_execution(
            repo_root=repo,
            task_id="og_t1",
            repair_round=2,
            candidate_path=staged,
            candidate_sha256=_sha(tmp_path),
            contract_digest_value=token["contract_digest"],
            approval_token=token,
            max_repair_rounds=1,
        )
    assert exc.value.code == "BUDGET_EXHAUSTED"


def test_execution_gate_rejects_paths_outside_the_repository(tmp_path: Path):
    repo = _repo(tmp_path)
    outside = tmp_path.parent / "outside_candidate.py"
    outside.write_bytes(b"def test_x():\n    assert True\n")
    token = _token(tmp_path)

    with pytest.raises(ExecutionDenied) as exc:
        authorize_execution(
            repo_root=repo,
            task_id="og_t1",
            repair_round=1,
            candidate_path=outside,
            candidate_sha256=_sha(tmp_path),
            contract_digest_value=token["contract_digest"],
            approval_token=token,
        )
    assert exc.value.code == "PATH_OUT_OF_SCOPE"


def test_execution_gate_requires_a_token(tmp_path: Path):
    repo = _repo(tmp_path)
    staged = repo / "graph_candidates" / "candidate.py"
    staged.parent.mkdir()
    staged.write_bytes(b"def test_x():\n    assert True\n")

    with pytest.raises(ExecutionDenied) as exc:
        authorize_execution(
            repo_root=repo,
            task_id="og_t1",
            repair_round=1,
            candidate_path=staged,
            candidate_sha256=_sha(tmp_path),
            contract_digest_value="whatever",
            approval_token=None,
        )
    assert exc.value.code == "APPROVAL_MISSING"
