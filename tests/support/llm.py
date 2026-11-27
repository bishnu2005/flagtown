"""Helpers for respx-mocked LLM calls: an OpenAI-compatible completion and a good reply."""

from __future__ import annotations

import json
from typing import Any

import httpx

LLM_URL = "https://llm.test/v1"
FAKE_KEY = "gsk_" + "Tk4Rq8Lm" * 4
FAKE_KEY_2 = "gsk_" + "Zp2Wx6Nc" * 4

GOOD: dict[str, Any] = {
    "glance_thought": "Chai and samosa together, that looks easy.",
    "decision": "add_to_cart",
    "items": ["combo_chai_samosa"],
    "final_thought": "One tap for chai and a samosa within my budget.",
    "reason_tags": ["easy_choice", "fits_budget"],
    "confidence": 0.8,
}


def completion(content: str | dict[str, Any], *, total: int = 120) -> httpx.Response:
    body = content if isinstance(content, str) else json.dumps(content)
    return httpx.Response(
        200,
        json={
            "id": "cmpl-test",
            "object": "chat.completion",
            "created": 0,
            "model": "test-model",
            "choices": [
                {
                    "index": 0,
                    "finish_reason": "stop",
                    "message": {"role": "assistant", "content": body},
                }
            ],
            "usage": {"prompt_tokens": total - 40, "completion_tokens": 40, "total_tokens": total},
        },
    )
