"""Local LLM access via Ollama through LangChain.

The provider is configurable (OLLAMA_BASE_URL, LLM_MODEL). When no model is
configured, or the Ollama server is unreachable, callers receive an explicit
``LLMUnavailableError`` and workflows degrade to their documented deterministic
fallbacks — agent outputs are never silently simulated.
"""

from __future__ import annotations

import logging
from typing import Any, Optional

import httpx

from app.core.config import get_settings

logger = logging.getLogger(__name__)

_chat_model: Optional[Any] = None
_chat_model_key: Optional[tuple[str, str, float]] = None


class LLMNotInstalledError(RuntimeError):
    """LangChain/Ollama packages are not installed in this environment."""


def _import_chat_ollama() -> Any:
    """Import ChatOllama lazily so the module imports without LangChain."""
    try:
        from langchain_ollama import ChatOllama
    except ImportError as exc:
        raise LLMNotInstalledError(
            "langchain-ollama is required for LLM agents (see requirements.txt)."
        ) from exc
    return ChatOllama


def get_chat_model(force_new: bool = False) -> Any:
    """Return a configured ChatOllama instance (cached per settings tuple).

    Raises:
        LLMNotInstalledError: required packages are missing.
        RuntimeError: LLM_MODEL is not configured.
    """
    global _chat_model, _chat_model_key
    settings = get_settings()
    key = (settings.ollama_base_url, settings.llm_model or "", settings.llm_temperature)

    if not settings.llm_configured:
        raise RuntimeError("LLM_MODEL is not configured; agent execution is unavailable.")

    if not force_new and _chat_model is not None and _chat_model_key == key:
        return _chat_model

    ChatOllama = _import_chat_ollama()
    _chat_model = ChatOllama(
        base_url=settings.ollama_base_url,
        model=settings.llm_model,
        temperature=settings.llm_temperature,
        num_retries=settings.llm_max_retries,
    )
    _chat_model_key = key
    return _chat_model


async def check_llm_availability() -> dict[str, Any]:
    """Probe the Ollama server and report availability explicitly."""
    settings = get_settings()
    result: dict[str, Any] = {
        "configured": settings.llm_configured,
        "available": False,
        "model": settings.llm_model,
        "base_url": settings.ollama_base_url,
        "detail": None,
    }
    if not settings.llm_configured:
        result["detail"] = "LLM_MODEL is not configured; agents use deterministic fallbacks."
        return result

    try:
        async with httpx.AsyncClient(timeout=3.0) as client:
            response = await client.get(f"{settings.ollama_base_url.rstrip('/')}/api/tags")
            response.raise_for_status()
            models = [m.get("name", "") for m in response.json().get("models", [])]
    except (httpx.HTTPError, ValueError) as exc:
        result["detail"] = f"Ollama server unreachable at {settings.ollama_base_url}: {exc}"
        return result

    model_name = settings.llm_model
    if models and model_name and not any(m == model_name or m.startswith(model_name + ":") for m in models):
        result["detail"] = (
            f"Model '{model_name}' is not present on the Ollama server. "
            f"Available: {models}"
        )
        return result

    result["available"] = True
    return result


def reset_chat_model() -> None:
    """Drop the cached chat model (tests/settings changes)."""
    global _chat_model, _chat_model_key
    _chat_model = None
    _chat_model_key = None
