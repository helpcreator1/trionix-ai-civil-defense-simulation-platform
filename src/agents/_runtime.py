"""Shared runtime helpers for the four AI AEGIS agent modules."""

from __future__ import annotations

import json
import os
from typing import Any

from openai import OpenAI

from src.config import OPENAI_API_KEY, OPENAI_BASE_URL


AGENT_MODEL = os.getenv("AEGIS_AGENT_MODEL", "gpt-5.5")
AGENT_TIMEOUT_SEC = float(os.getenv("AEGIS_AGENT_TIMEOUT_SEC", "8"))


def api_disabled_reason() -> str | None:
    """Return a reason to skip external API calls, or None when calls are allowed."""
    if os.getenv("AEGIS_ADAPTER_QUIET", "").strip().lower() in {"1", "true", "yes"}:
        return "local fallback requested"
    key = (OPENAI_API_KEY or "").strip()
    if not key or key == "paste-your-NEW-key-here" or key == "your-key-here":
        return "OPENAI_API_KEY missing"
    return None


def make_client() -> OpenAI:
    return OpenAI(
        api_key=OPENAI_API_KEY,
        base_url=OPENAI_BASE_URL,
        timeout=AGENT_TIMEOUT_SEC,
    )


def parse_json_response(response: Any) -> dict:
    content = response.choices[0].message.content
    if not content:
        return {"error": "empty model response"}
    try:
        parsed = json.loads(content)
    except json.JSONDecodeError as exc:
        return {"error": f"invalid JSON from model: {exc}"}
    if not isinstance(parsed, dict):
        return {"error": "model returned non-object JSON"}
    return parsed


def missing_required(result: dict, required: set[str]) -> str | None:
    missing = [key for key in sorted(required) if key not in result or result[key] in (None, "")]
    if missing:
        return ", ".join(missing)
    return None
