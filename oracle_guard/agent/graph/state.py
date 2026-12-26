"""Explicit state schema and deterministic Supervisor routing policy.

The model may propose diagnoses, patches and explanations, but this router only
uses Core decisions, persisted evidence, budget counters and human approval
status to choose the next graph node.
"""

from __future__ import annotations

from typing import Annotated, Any, TypedDict

from ..contracts import ExecutionBudget, ModelUsage

APPROVAL_NOT_REQUIRED = "NOT_REQUIRED"
APPROVAL_PENDING = "PENDING"
APPROVAL_APPROVED = "APPROVED"
APPROVAL_REJECTED = "REJECTED"


class GraphNode:
    SUPERVISOR = "supervisor"
    PREFLIGHT = "preflight"
    VERIFY = "verify"
    DIAGNOSE = "diagnose"
    GENERATE_PATCH = "generate_patch"
    REVIEW_PATCH = "review_patch"
    REQUEST_APPROVAL = "request_approval"
    APPLY_REPAIR = "apply_repair"
    REVERIFY = "reverify"
    HUMAN_REQUIRED = "human_required"
    FINALIZE = "finalize"
    END = "__end__"


class GraphStatus:
    RUNNING = "RUNNING"
    AWAITING_APPROVAL = "AWAITING_REPAIR_AUTHORIZATION"
    NEEDS_HUMAN = "NEEDS_HUMAN"
    FAILED = "FAILED"
    REJECTED = "REPAIR_REJECTED"
    BUDGET_EXHAUSTED = "REPAIR_BUDGET_EXHAUSTED"
    COMPLETED = "COMPLETED"
    REPAIR_VERIFIED = "REPAIR_VERIFIED"


HARD_TERMINAL_STATUSES = {
    GraphStatus.COMPLETED,
    GraphStatus.REPAIR_VERIFIED,
    GraphStatus.FAILED,
    GraphStatus.REJECTED,
    GraphStatus.BUDGET_EXHAUSTED,
    GraphStatus.NEEDS_HUMAN,
}


def append_list(left: list[Any] | None, right: list[Any] | None) -> list[Any]:
    return (left or []) + (right or [])


def merge_dict(left: dict[str, Any] | None, right: dict[str, Any] | None) -> dict[str, Any]:
    merged = dict(left or {})
    merged.update(right or {})
    return merged


class AgentGraphState(TypedDict, total=False):
    # Identity and request
    task_id: str
    project_id: str
    repository_path: str
    user_goal: str
    maintenance_request: str

    # Frozen verification references
    baseline_reference: str
    old_test_reference: str
    new_test_reference: str
    manifest_reference: str
    verification_scope: dict[str, Any]

    # Planning and active execution
    current_plan: list[str]
    current_step: str
    active_agent: str
    visited: Annotated[list[str], append_list]
    events: Annotated[list[dict[str, Any]], append_list]

    # Tool and Core evidence
    tool_calls: Annotated[list[dict[str, Any]], append_list]
    tool_results: Annotated[list[dict[str, Any]], append_list]
    verification_result: Annotated[dict[str, Any], merge_dict]
    regression_evidence: list[dict[str, Any]]
    diagnosis: dict[str, Any]

    # Knowledge channels reserved for P1 RAG/memory
    retrieved_knowledge: Annotated[list[dict[str, Any]], append_list]
    recalled_memories: Annotated[list[dict[str, Any]], append_list]

    # Repair, review and human authorization
    repair_candidate: dict[str, Any] | None
    review_result: dict[str, Any] | None
    approval_status: str
    authorized_by: str | None
    authorization_note: str | None
    repair_applied: bool
    repair_result: dict[str, Any] | None
    staged_repair_file: str | None
    reverification_result: dict[str, Any] | None
    repair_round: int

    # Cost, budget and terminal output
    token_usage: Annotated[dict[str, Any], merge_dict]
    execution_budget: Annotated[dict[str, Any], merge_dict]
    errors: Annotated[list[dict[str, Any]], append_list]
    final_status: str | None
    final_report: str | None


def create_initial_state(
    *,
    task_id: str,
    repository_path: str,
    manifest_reference: str,
    user_goal: str = "",
    maintenance_request: str = "",
    project_id: str = "local",
    baseline_reference: str = "",
    old_test_reference: str = "",
    new_test_reference: str = "",
    verification_scope: dict[str, Any] | None = None,
    budget: ExecutionBudget | dict[str, Any] | None = None,
) -> AgentGraphState:
    if budget is None:
        budget_value = ExecutionBudget().model_dump()
    elif isinstance(budget, ExecutionBudget):
        budget_value = budget.model_dump()
    else:
        budget_value = dict(budget)

    return AgentGraphState(
        task_id=task_id,
        project_id=project_id,
        repository_path=repository_path,
        user_goal=user_goal,
        maintenance_request=maintenance_request,
        baseline_reference=baseline_reference,
        old_test_reference=old_test_reference,
        new_test_reference=new_test_reference,
        manifest_reference=manifest_reference,
        verification_scope=verification_scope or {"mode": "frozen_manifest"},
        current_plan=[],
        current_step=GraphNode.SUPERVISOR,
        active_agent=GraphNode.SUPERVISOR,
        visited=[],
        events=[],
        tool_calls=[],
        tool_results=[],
        verification_result={},
        regression_evidence=[],
        diagnosis={},
        retrieved_knowledge=[],
        recalled_memories=[],
        repair_candidate=None,
        review_result=None,
        approval_status=APPROVAL_NOT_REQUIRED,
        authorized_by=None,
        authorization_note=None,
        repair_applied=False,
        repair_result=None,
        staged_repair_file=None,
        reverification_result=None,
        repair_round=0,
        token_usage=ModelUsage().model_dump(),
        execution_budget=budget_value,
        errors=[],
        final_status=None,
        final_report=None,
    )


def _core_result(state: AgentGraphState) -> dict[str, Any]:
    verification = state.get("verification_result") or {}
    core = verification.get("core")
    return core if isinstance(core, dict) else {}


def _decision(core: dict[str, Any]) -> str:
    return str(core.get("decision") or core.get("core_decision") or "").upper()


def _repair_verified(state: AgentGraphState, result: dict[str, Any]) -> bool:
    exit_code = result.get("exit_code", result.get("core_exit_code"))
    decision = _decision(result)
    lost = result.get("lost")
    return exit_code == 0 and decision == "NO_OBSERVED_REGRESSION" and not lost


def route_supervisor(state: AgentGraphState) -> str:
    """Return the next graph node; this function contains no model judgment."""
    final_status = state.get("final_status")
    if final_status in HARD_TERMINAL_STATUSES:
        return GraphNode.END

    approval_status = state.get("approval_status", APPROVAL_NOT_REQUIRED)
    if approval_status == APPROVAL_PENDING:
        return GraphNode.END
    if approval_status == APPROVAL_REJECTED:
        return GraphNode.HUMAN_REQUIRED

    verification = state.get("verification_result") or {}
    preflight = verification.get("preflight")
    if not isinstance(preflight, dict):
        return GraphNode.PREFLIGHT
    if preflight.get("ok") is False:
        return GraphNode.HUMAN_REQUIRED

    core = verification.get("core")
    if not isinstance(core, dict):
        return GraphNode.VERIFY

    decision = _decision(core)
    exit_code = core.get("exit_code", core.get("core_exit_code"))

    if _repair_verified(state, core):
        return GraphNode.FINALIZE

    if decision == "INCONCLUSIVE" or core.get("result_missing"):
        return GraphNode.HUMAN_REQUIRED

    if decision != "REGRESSION" and exit_code != 1:
        return GraphNode.HUMAN_REQUIRED

    budget = state.get("execution_budget") or {}
    max_rounds = int(budget.get("max_repair_rounds", 0))
    repair_round = int(state.get("repair_round", 0))

    if state.get("repair_applied"):
        reverification = state.get("reverification_result")
        if not isinstance(reverification, dict):
            return GraphNode.REVERIFY
        if _repair_verified(state, reverification):
            return GraphNode.FINALIZE
        if repair_round >= max_rounds:
            return GraphNode.HUMAN_REQUIRED
        # The reverify node is responsible for clearing the exhausted candidate.
        return GraphNode.GENERATE_PATCH

    if repair_round >= max_rounds:
        return GraphNode.HUMAN_REQUIRED

    if not state.get("regression_evidence") and core.get("lost"):
        return GraphNode.DIAGNOSE

    candidate = state.get("repair_candidate")
    if not isinstance(candidate, dict):
        return GraphNode.GENERATE_PATCH

    review = state.get("review_result")
    if not isinstance(review, dict):
        return GraphNode.REVIEW_PATCH
    if review.get("approved") is not True:
        return GraphNode.HUMAN_REQUIRED

    if approval_status != APPROVAL_APPROVED:
        return GraphNode.REQUEST_APPROVAL

    return GraphNode.APPLY_REPAIR
