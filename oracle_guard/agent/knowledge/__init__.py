"""Cross-task knowledge memory and retrieval for OracleGuard Agent.

Public entry points:

* ``KnowledgeStore`` / ``harvest_all`` — persist and derive knowledge records.
* ``search`` — no-retrieval / keyword / hybrid retrieval over those records.
* ``compare`` — offline recall@k and MRR comparison for the three modes.
"""

from .evaluation import compare, evaluate_mode, load_cases, render_table
from .records import (
    EVIDENCE_HYPOTHESIS,
    EVIDENCE_OBSERVED,
    EVIDENCE_VERIFIED,
    KIND_CORE_RULE,
    KIND_FAILURE_MODE,
    KIND_REPAIR_CASE,
    KnowledgeRecord,
)
from .retrieval import MODE_HYBRID, MODE_KEYWORD, MODE_NONE, MODES, search, tokenize
from .store import KnowledgeStore, harvest_all, harvest_task, load_records

__all__ = [
    "EVIDENCE_HYPOTHESIS",
    "EVIDENCE_OBSERVED",
    "EVIDENCE_VERIFIED",
    "KIND_CORE_RULE",
    "KIND_FAILURE_MODE",
    "KIND_REPAIR_CASE",
    "KnowledgeRecord",
    "KnowledgeStore",
    "MODE_HYBRID",
    "MODE_KEYWORD",
    "MODE_NONE",
    "MODES",
    "compare",
    "evaluate_mode",
    "harvest_all",
    "harvest_task",
    "load_cases",
    "load_records",
    "render_table",
    "search",
    "tokenize",
]
