"""Graph adapters for offline/model-backed patch generation and review."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from ..patches import (
    OfflinePatchRequest,
    prepare_patch_candidate,
    review_patch,
)
from ..patches.generator import parse_structured_patch
from ..storage import read_json
from .state import AgentGraphState, GraphStatus


def _t1_binding(state: AgentGraphState) -> tuple[str, str]:
    manifest_path = Path(state["manifest_reference"])
    if not manifest_path.is_absolute():
        manifest_path = Path(state["repository_path"]) / manifest_path
    manifest = read_json(manifest_path)
    t1 = manifest["tests"]["t1"]
    return t1["path"], t1["sha256_bytes"]


def _lost_ids(state: AgentGraphState) -> list[str]:
    core = (state.get("verification_result") or {}).get("core") or {}
    return [str(item) for item in core.get("lost", [])]


def generate_patch_node(state: AgentGraphState, deps: Any) -> dict[str, Any]:
    generator = (getattr(deps, "services", None) or {}).get("patch_generator")
    if generator is None:
        return {
            "final_status": GraphStatus.FAILED,
            "errors": [{"type": "PatchGeneratorNotConfigured", "message": "patch_generator service is not configured"}],
        }

    target_path, original_sha = _t1_binding(state)
    lost_ids = _lost_ids(state)
    target_file = Path(state["repository_path"]) / target_path
    try:
        target_content = target_file.read_bytes().decode("utf-8")
    except OSError as exc:
        return {
            "final_status": GraphStatus.FAILED,
            "errors": [{"type": "TargetFileUnreadable", "message": f"{target_path}: {exc}"}],
        }
    request = OfflinePatchRequest(
        task_id=state["task_id"],
        round_no=int(state.get("repair_round", 0)) + 1,
        target_path=target_path,
        original_sha256=original_sha,
        lost_ids=lost_ids,
        evidence=state.get("regression_evidence") or [],
        user_request=state.get("maintenance_request") or state.get("user_goal", ""),
        target_content=target_content,
    )

    try:
        raw_response = generator(request)
        payload = parse_structured_patch(raw_response)
    except Exception as exc:  # noqa: BLE001 - graph converts generator failure to terminal evidence
        return {
            "final_status": GraphStatus.NEEDS_HUMAN,
            "errors": [{"type": type(exc).__name__, "message": str(exc)[:2000], "node": "generate_patch"}],
        }

    evidence_refs = list(dict.fromkeys([*(payload.get("evidence_refs") or []), *lost_ids]))
    candidate, validation = prepare_patch_candidate(
        task_id=state["task_id"],
        repo_root=state["repository_path"],
        target_path=payload.get("target_path", target_path),
        original_sha256=original_sha,
        candidate_text=payload["candidate_text"],
        repair_goal=payload.get("repair_goal", ""),
        expected_behavior=payload.get("expected_behavior", ""),
        evidence_refs=evidence_refs,
        round_no=request.round_no,
        allowed_paths=[target_path],
        required_evidence_ids=lost_ids,
        impact_scope=payload.get("impact_scope") or [target_path],
        risk_notes=payload.get("risk_notes", ""),
        source=payload.get("source", "model"),
        metadata={"generator": getattr(generator, "__name__", type(generator).__name__)},
    )

    validation_data = validation.model_dump(mode="json")
    if candidate is None:
        return {
            "final_status": GraphStatus.NEEDS_HUMAN,
            "verification_result": {"patch_validation": validation_data},
            "errors": [
                {"type": "PatchValidationFailed", "message": item.message, "code": item.code}
                for item in validation.errors
            ],
        }

    return {
        "repair_candidate": candidate.model_dump(mode="json"),
        "review_result": None,
        "verification_result": {"patch_validation": validation_data},
        "current_step": "generate_patch",
    }


def review_patch_node(state: AgentGraphState, deps: Any) -> dict[str, Any]:
    candidate = state.get("repair_candidate")
    if not isinstance(candidate, dict):
        return {
            "final_status": GraphStatus.NEEDS_HUMAN,
            "errors": [{"type": "MissingPatchCandidate", "message": "review node received no patch candidate"}],
        }

    target_path = candidate["target_path"]
    validation = prepare_patch_candidate(
        task_id=candidate["task_id"],
        repo_root=state["repository_path"],
        target_path=target_path,
        original_sha256=candidate["original_sha256"],
        candidate_text=candidate["candidate_text"],
        repair_goal=candidate.get("repair_goal", ""),
        expected_behavior=candidate.get("expected_behavior", ""),
        evidence_refs=candidate.get("evidence_refs", []),
        round_no=candidate.get("round", 1),
        allowed_paths=[target_path],
        required_evidence_ids=_lost_ids(state),
        impact_scope=candidate.get("impact_scope", [target_path]),
        risk_notes=candidate.get("risk_notes", ""),
        source=candidate.get("source", "unknown"),
        metadata=candidate.get("metadata", {}),
    )[1]

    result = review_patch(
        candidate,
        validation,
        lost_ids=_lost_ids(state),
    )
    return {
        "review_result": result.model_dump(mode="json"),
        "verification_result": {"patch_validation": validation.model_dump(mode="json")},
        "current_step": "review_patch",
    }
