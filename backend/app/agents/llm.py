"""Shared Gemini client helpers: exponential backoff, structured-output retry, and typed errors."""

from __future__ import annotations

import logging
import os
import random
import time
from typing import Any, Callable, TypeVar

from google import genai
from google.genai import errors as genai_errors
from google.genai import types as genai_types
from pydantic import BaseModel

logger = logging.getLogger(__name__)

TModel = TypeVar("TModel", bound=BaseModel)
_RETRYABLE_STATUS_CODES = {429, 500, 502, 503, 504}


class AgentError(Exception):
    """Base typed exception for Raahnuma agent failures."""


class AgentConfigurationError(AgentError):
    """Raised when required Gemini API key or model settings are missing."""


class AgentModelError(AgentError):
    """Raised when Gemini API calls fail after retries or return invalid structured output."""


def resolve_gemini_client(genai_client: Any | None = None) -> Any:
    """Return provided client or initialize one from GEMINI_API_KEY."""
    if genai_client is not None:
        return genai_client
    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    if not api_key:
        raise AgentConfigurationError(
            "GEMINI_API_KEY is not configured; cannot run Gemini agent."
        )
    if api_key.startswith("AQ."):
        return genai.Client(vertexai=True, api_key=api_key)
    return genai.Client(api_key=api_key)


def resolve_gemini_model(gemini_model: str | None = None) -> str:
    """Return explicit model name or read GEMINI_MODEL from environment."""
    model = (gemini_model or os.getenv("GEMINI_MODEL", "")).strip()
    if not model:
        raise AgentConfigurationError(
            "GEMINI_MODEL is not configured; set it in the environment."
        )
    return model


def is_retryable_gemini_error(exc: Exception) -> bool:
    """Return True for rate-limit (429) and transient 5xx or network errors."""
    if isinstance(exc, genai_errors.APIError):
        return exc.code in _RETRYABLE_STATUS_CODES
    status_code = getattr(exc, "status_code", None) or getattr(exc, "code", None)
    if isinstance(status_code, int) and status_code in _RETRYABLE_STATUS_CODES:
        return True
    return isinstance(exc, (TimeoutError, ConnectionError))


def call_with_backoff(
    fn: Callable[[], Any],
    *,
    max_retries: int = 3,
    deadline: float | None = None,
    base_delay: float = 0.5,
) -> Any:
    """Call a Gemini SDK function with exponential backoff on rate-limit and server errors."""
    for attempt in range(max_retries + 1):
        if deadline is not None and time.monotonic() > deadline:
            raise AgentModelError("Agent time budget exceeded before Gemini call.")
        try:
            return fn()
        except Exception as exc:
            err_code = getattr(exc, "code", None) or getattr(exc, "status_code", None)
            if attempt >= max_retries or not is_retryable_gemini_error(exc):
                logger.error(
                    "Gemini request failed (attempt %d/%d): %s code=%s detail=%s",
                    attempt + 1,
                    max_retries + 1,
                    type(exc).__name__,
                    err_code,
                    str(exc)[:200],
                )
                if isinstance(exc, AgentError):
                    raise
                raise AgentModelError(f"Gemini request failed: {type(exc).__name__}") from exc
            logger.warning(
                "Retryable Gemini error (attempt %d/%d): %s code=%s",
                attempt + 1,
                max_retries + 1,
                type(exc).__name__,
                err_code,
            )
            delay = min(16.0, base_delay * (2**attempt)) + random.uniform(0.0, 0.25)
            if deadline is not None:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    raise AgentModelError("Agent time budget exceeded during retry backoff.") from exc
                delay = min(delay, max(0.05, remaining))
            time.sleep(delay)
    raise AgentModelError("Gemini request failed after retries.")


def generate_structured_with_retry(
    *,
    client: Any,
    model: str,
    contents: Any,
    schema: type[TModel],
    system_instruction: str | None = None,
    temperature: float = 0.2,
    max_retries: int = 3,
    deadline: float | None = None,
) -> TModel:
    """Call Gemini expecting JSON matching `schema`, retrying once on Pydantic validation failure."""
    last_error = ""
    for attempt in range(2):
        prompt_contents = contents
        if attempt == 1 and isinstance(contents, str):
            prompt_contents = (
                f"{contents}\n\n"
                f"Your previous JSON output failed schema validation ({last_error}). "
                "Return valid JSON matching the exact schema."
            )

        config = genai_types.GenerateContentConfig(
            system_instruction=system_instruction,
            response_mime_type="application/json",
            response_schema=schema,
            temperature=temperature,
        )
        response = call_with_backoff(
            lambda: client.models.generate_content(
                model=model,
                contents=prompt_contents,
                config=config,
            ),
            max_retries=max_retries,
            deadline=deadline,
        )

        parsed = getattr(response, "parsed", None)
        if isinstance(parsed, schema):
            return parsed
        if isinstance(parsed, BaseModel):
            try:
                return schema.model_validate(parsed.model_dump())
            except Exception as exc:
                last_error = str(exc)
                continue

        raw_text = (getattr(response, "text", None) or "").strip()
        try:
            return schema.model_validate_json(raw_text)
        except Exception as exc:
            last_error = str(exc)
            logger.warning(
                "Structured output validation failed (attempt %d): %s",
                attempt + 1,
                type(exc).__name__,
            )

    raise AgentModelError(
        f"Model failed to produce valid {schema.__name__} JSON after retry: {last_error}"
    )
