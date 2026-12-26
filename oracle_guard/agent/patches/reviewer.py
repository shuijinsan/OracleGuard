"""Deterministic Reviewer gate.

This is not an LLM judge and cannot prove semantic correctness.  It verifies
that the structured candidate passed hard gates and carries enough evidence for
a human authorization decision.  Core same-scope rerun remains authoritative.
"""

from __future__ import annotations

from typing import Any

from .models import PatchCandidate, PatchFinding, PatchValidationReport, ReviewResult


def _model(value: Any, model_type):
    if value is None or isinstance(value, model_type):
        return value
    return model_type.model_validate(value)


def review_patch(
    candidate: PatchCandidate | dict[str, Any],
    validation_report: PatchValidationReport | dict[str, Any],
    *,
    lost_ids: list[str] | None = None,
) -> ReviewResult:
    patch = _model(candidate, PatchCandidate)
    validation = _model(validation_report, PatchValidationReport)
    findings: list[PatchFinding] = []

    if validation is None:
        findings.append(
            PatchFinding(
                severity="error",
                code="MISSING_VALIDATION",
                message="patch validation report is required",
            )
        )
    elif not validation.ok:
        findings.extend(
            PatchFinding(
                severity="error",
                code=f"VALIDATION_{item.code}",
                message=item.message,
                path=item.path,
            )
            for item in validation.errors
        )

    if patch is None:
        findings.append(
            PatchFinding(severity="error", code="MISSING_CANDIDATE", message="structured patch candidate is required")
        )
        return ReviewResult(approved=False, summary="Review blocked: missing candidate.", findings=findings)

    if not patch.repair_goal.strip():
        findings.append(PatchFinding(severity="error", code="MISSING_GOAL", message="repair_goal is required"))
    if not patch.expected_behavior.strip():
        findings.append(
            PatchFinding(severity="error", code="MISSING_EXPECTED_BEHAVIOR", message="expected_behavior is required")
        )
    if not patch.evidence_refs:
        findings.append(
            PatchFinding(severity="error", code="MISSING_EVIDENCE", message="at least one evidence reference is required")
        )

    missing_evidence = sorted(set(lost_ids or []) - set(patch.evidence_refs))
    if missing_evidence:
        findings.append(
            PatchFinding(
                severity="error",
                code="LOST_EVIDENCE_NOT_ADDRESSED",
                message=f"lost mutants absent from evidence_refs: {missing_evidence}",
                path=patch.target_path,
            )
        )

    if patch.impact_scope:
        outside_test_scope = [
            path
            for path in patch.impact_scope
            if not str(path).replace("\\", "/").endswith(".py")
            or str(path).startswith(("fixtures/baselines/", "mutants/", "results/"))
        ]
        if outside_test_scope:
            findings.append(
                PatchFinding(
                    severity="error",
                    code="IMPACT_SCOPE_VIOLATION",
                    message=f"patch impact scope includes frozen/non-test assets: {outside_test_scope}",
                )
            )

    if not patch.risk_notes.strip():
        findings.append(
            PatchFinding(
                severity="warning",
                code="RISK_NOTES_EMPTY",
                message="risk notes are empty; human reviewer should inspect assertion changes manually",
            )
        )

    findings.append(
        PatchFinding(
            severity="info",
            code="CORE_REVERIFY_REQUIRED",
            message="deterministic review does not prove mutation efficacy; same-scope Core rerun is required after authorization",
        )
    )

    errors = [item for item in findings if item.severity == "error"]
    warnings = [item for item in findings if item.severity == "warning"]
    approved = not errors
    if approved:
        summary = (
            f"Patch {patch.candidate_sha256[:12]} passed deterministic scope, syntax and evidence gates; "
            f"{len(warnings)} warning(s). Human authorization and Core reverification remain required."
        )
    else:
        summary = f"Patch rejected by deterministic Reviewer with {len(errors)} blocking finding(s)."

    return ReviewResult(approved=approved, summary=summary, findings=findings)
