"""Typed contracts for OracleGuard Agent M1.

The model may produce explanations and requested tool calls, but the authoritative
verdict, lost/gained sets and mutation scores always come from OracleGuard Core.
"""

from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum
from typing import Any

from pydantic import BaseModel, Field


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


class TaskStatus(str, Enum):
    CREATED = "CREATED"
    COLLECTING_GIT = "COLLECTING_GIT"
    VERIFYING = "VERIFYING"
    ANALYZING_EVIDENCE = "ANALYZING_EVIDENCE"
    AWAITING_REPAIR_AUTHORIZATION = "AWAITING_REPAIR_AUTHORIZATION"
    REPAIR_RUNNING = "REPAIR_RUNNING"
    REPAIR_VERIFIED = "REPAIR_VERIFIED"
    REPAIR_BUDGET_EXHAUSTED = "REPAIR_BUDGET_EXHAUSTED"
    COMPLETED = "COMPLETED"
    NEEDS_HUMAN = "NEEDS_HUMAN"
    FAILED = "FAILED"


class ModelProvider(str, Enum):
    DETERMINISTIC = "deterministic"
    DEEPSEEK = "deepseek"


class ExecutionBudget(BaseModel):
    verify_timeout_s: int = 300
    git_timeout_s: int = 30
    max_model_calls: int = 4
    max_tool_calls: int = 12
    max_repair_rounds: int = 2


class GitContext(BaseModel):
    available: bool = False
    branch: str | None = None
    status_porcelain: str = ""
    diff_stat: str = ""
    staged_diff_stat: str = ""
    head_commit: str | None = None
    error: str | None = None


class MutantEvidence(BaseModel):
    mutant_id: str
    available: bool = True
    t0_status: str | None = None
    t1_status: str | None = None
    t0_tests: int | None = None
    t1_tests: int | None = None
    t0_failures: int | None = None
    t1_failures: int | None = None
    t0_failure_evidence: list[str] = Field(default_factory=list)
    t1_failure_evidence: list[str] = Field(default_factory=list)
    t0_result_path: str | None = None
    t1_result_path: str | None = None
    t0_junit_error: str | None = None
    t1_junit_error: str | None = None
    error: str | None = None


class ModelUsage(BaseModel):
    model: str | None = None
    calls: int = 0
    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0
    estimated_cost: float | None = None


class AgentExplanation(BaseModel):
    provider: str
    model_status: str = "ok"
    summary: str
    likely_cause: str = ""
    repair_steps: list[str] = Field(default_factory=list)
    needs_human: bool = False
    approval_questions: list[str] = Field(default_factory=list)
    fallback_reason: str | None = None
    usage: ModelUsage = Field(default_factory=ModelUsage)


class Diagnosis(BaseModel):
    schema_version: str = "og.agent_diagnosis.v1"
    task_id: str
    request: str = ""
    created_utc: str = Field(default_factory=utc_now)
    repo_root: str
    manifest_path: str
    core_run_dir: str
    core_exit_code: int | None = None
    core_decision: str | None = None
    mutation_score: dict[str, float] = Field(default_factory=dict)
    lost: list[str] = Field(default_factory=list)
    gained: list[str] = Field(default_factory=list)
    retained: list[str] = Field(default_factory=list)
    excluded: dict[str, Any] = Field(default_factory=dict)
    git: GitContext = Field(default_factory=GitContext)
    evidence: list[MutantEvidence] = Field(default_factory=list)
    explanation: AgentExplanation
    repair_task_path: str | None = None


class TaskState(BaseModel):
    schema_version: str = "og.agent_task.v1"
    task_id: str
    status: TaskStatus = TaskStatus.CREATED
    request: str = ""
    provider: ModelProvider = ModelProvider.DETERMINISTIC
    repo_root: str
    manifest_path: str
    task_dir: str
    core_run_dir: str | None = None
    diagnosis_path: str | None = None
    repair_task_path: str | None = None
    events_path: str
    budget: ExecutionBudget = Field(default_factory=ExecutionBudget)
    model_usage: ModelUsage = Field(default_factory=ModelUsage)
    core_exit_code: int | None = None
    core_decision: str | None = None
    repair_round: int = 0
    last_repair_dir: str | None = None
    error: str | None = None
    created_utc: str = Field(default_factory=utc_now)
    updated_utc: str = Field(default_factory=utc_now)

    def touch(self) -> None:
        self.updated_utc = utc_now()
