"""Authorized model-backed repair generator.

This is the only place in the repository where a paid model is asked to write a
candidate patch.  It returns the raw assistant message; parsing, path/hash gates,
dangerous-call checks and the deterministic Reviewer all still run afterwards in
``patches.generate_patch_node``.  The generator never claims verification success
and never applies anything itself.
"""

from __future__ import annotations

from typing import Any

from ..diagnosis_agent import ChatClient, DeepSeekChatClient
from .generator import OfflinePatchRequest, build_repair_prompt


class ModelPatchGenerator:
    """Callable patch generator backed by an OpenAI-compatible chat client."""

    def __init__(self, client: ChatClient | None = None, *, label: str = "deepseek") -> None:
        self.client = client or DeepSeekChatClient(max_tokens=4096)
        self.label = label
        self.calls = 0
        self.usage: dict[str, Any] = {}
        self.last_error: str | None = None

    def __call__(self, request: OfflinePatchRequest) -> str:
        messages = build_repair_prompt(request)
        self.calls += 1
        response = self.client.complete(messages, tools=None)
        usage = response.get("usage") or {}
        self.usage = {
            "model": response.get("model") or self.label,
            "calls": self.calls,
            "prompt_tokens": int(usage.get("prompt_tokens") or 0),
            "completion_tokens": int(usage.get("completion_tokens") or 0),
            "total_tokens": int(usage.get("total_tokens") or 0),
        }
        message = response.get("message") or {}
        content = message.get("content")
        if not isinstance(content, str) or not content.strip():
            self.last_error = "model returned an empty message"
            raise ValueError("model returned an empty repair message")
        return content

    def stats(self) -> dict[str, Any]:
        return {"generator": type(self).__name__, "label": self.label, **self.usage}
