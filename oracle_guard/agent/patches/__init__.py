"""Deterministic patch preparation, validation and review gates."""

from .generator import (
    OfflinePatchRequest,
    build_repair_prompt,
    parse_structured_patch,
)
from .models import (
    PatchCandidate,
    PatchFinding,
    PatchValidationReport,
    ReviewResult,
)
from .reviewer import review_patch
from .validator import prepare_patch_candidate, validate_patch_text

__all__ = [
    "OfflinePatchRequest",
    "PatchCandidate",
    "PatchFinding",
    "PatchValidationReport",
    "ReviewResult",
    "build_repair_prompt",
    "parse_structured_patch",
    "prepare_patch_candidate",
    "review_patch",
    "validate_patch_text",
]
