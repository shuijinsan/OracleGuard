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
from .state import AgentGraphState, GraphStatus, reset_round_fields


def _evidence_audit(model_refs: list[str], required_refs: list[str]) -> dict[str, Any]:
    """Keep the three evidence sets apart instead of silently merging them.

    Previously every lost mutant id was appended to the model's evidence list,
    which made the Reviewer's "lost evidence not addressed" check unreachable:
    the gate always saw full coverage no matter what the model produced.
    """

    model = list(dict.fromkeys(str(item) for item in model_refs))
    required = list(dict.fromkeys(str(item) for item in required_refs))
    missing = [item for item in required if item not in model]
    coverage = 1.0 if not required else round((len(required) - len(missing)) / len(required), 4)
    return {
        "model_refs": model,
        "required_refs": required,
        "missing_required": missing,
        "coverage": coverage,
        "auto_filled": False,
        "confirmed_refs": None,
    }


def _t1_binding(state: AgentGraphState) -> tuple[str, str]:
    manifest_path = Path(state["manifest_reference"])
    if not manifest_path.is_absolute():
        manifest_path = Path(state["repository_path"]) / manifest_path
    manifest = read_json(manifest_path)
    t1 = manifest["tests"]["t1"]
    return t1["path"], t1["sha256_bytes"]


def _latest_reverification(state: AgentGraphState) -> dict[str, Any]:
    history = state.get("repair_history") or []
    if not history:
        return {}
    latest = history[-1] or {}
    reverification = latest.get("reverification")
    return reverification if isinstance(reverification, dict) else {}


def _lost_ids(state: AgentGraphState) -> list[str]:
    """Use the newest Core evidence available, not the first-round snapshot.

    After a failed round the initial ``lost`` list is stale: round 2 must be
    driven by what the same-scope reverification of round 1 actually lost.
    """

    reverification = _latest_reverification(state)
    lost = reverification.get("lost")
    if isinstance(lost, list) and lost:
        return [str(item) for item in lost]
    core = (state.get("verification_result") or {}).get("core") or {}
    return [str(item) for item in core.get("lost", [])]


def _evidence_for_round(state: AgentGraphState, lost_ids: list[str]) -> list[dict[str, Any]]:
    evidence = list(state.get("regression_evidence") or [])
    reverification = _latest_reverification(state)
    if reverification:
        evidence.append(
            {
                "source": "latest_reverification",
                "repair_round": int((state.get("repair_history") or [{}])[-1].get("repair_round", 0)),
                "decision": reverification.get("decision"),
                "lost": list(reverification.get("lost") or []),
                "gained": list(reverification.get("gained") or []),
            }
        )
    known = {str(item.get("mutant_id")) for item in evidence if item.get("mutant_id")}
    for mutant in lost_ids:
        if mutant not in known:
            evidence.append({"mutant_id": mutant, "source": "latest_core"})
    return evidence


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
        evidence=_evidence_for_round(state, lost_ids),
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

    audit = _evidence_audit(payload.get("evidence_refs") or [], lost_ids)
    candidate, validation = prepare_patch_candidate(
        task_id=state["task_id"],
        repo_root=state["repository_path"],
        target_path=payload.get("target_path", target_path),
        original_sha256=original_sha,
        candidate_text=payload["candidate_text"],
        repair_goal=payload.get("repair_goal", ""),
        expected_behavior=payload.get("expected_behavior", ""),
        evidence_refs=audit["model_refs"],
        round_no=request.round_no,
        allowed_paths=[target_path],
        required_evidence_ids=lost_ids,
        impact_scope=payload.get("impact_scope") or [target_path],
        risk_notes=payload.get("risk_notes", ""),
        source=payload.get("source", "model"),
        metadata={"generator": getattr(generator, "__name__", type(generator).__name__)},
    )

    validation_data = validation.model_dump(mode="json")
    round_reset = reset_round_fields(state)
    if candidate is None:
        return {
            **round_reset,
            "final_status": GraphStatus.NEEDS_HUMAN,
            "verification_result": {"patch_validation": validation_data},
            "evidence_audit": audit,
            "errors": [
                {"type": "PatchValidationFailed", "message": item.message, "code": item.code}
                for item in validation.errors
            ],
        }

    return {
        **round_reset,
        "repair_candidate": candidate.model_dump(mode="json"),
        "review_result": None,
        "evidence_audit": audit,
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
    audit = dict(state.get("evidence_audit") or {})
    required = list(audit.get("required_refs") or _lost_ids(state))
    model_refs = list(audit.get("model_refs") or candidate.get("evidence_refs") or [])
    audit["required_refs"] = required
    audit["model_refs"] = model_refs
    audit["confirmed_refs"] = [item for item in required if item in model_refs]
    audit["coverage"] = 0.0 if not required else round(len(audit["confirmed_refs"]) / len(required), 4)
    return {
        "review_result": result.model_dump(mode="json"),
        "evidence_audit": audit,
        "verification_result": {"patch_validation": validation.model_dump(mode="json")},
        "current_step": "review_patch",
    }
