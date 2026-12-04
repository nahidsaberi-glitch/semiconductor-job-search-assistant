"""Provider-independent LLM abstraction.

No provider SDK (Gemini, OpenAI, Anthropic, ...) is imported here or anywhere
outside its own provider module (see gemini_provider.py). Business logic
depends only on LLMProvider and the exception types below, so swapping or
adding a provider later is a new provider file plus one new branch in
factory.py -- never a change to a service that consumes an LLMProvider.
"""
from __future__ import annotations

from typing import Any, Protocol, Type


class LLMProvider(Protocol):
    def generate_structured(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        response_schema: Type[Any],
    ) -> Any:
        """Return a validated instance of response_schema (a Pydantic model)."""
        ...

    def generate_text(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
    ) -> str:
        """Return plain generated text, no schema."""
        ...


class LLMError(Exception):
    """Base class for all provider-facing failures. Callers should catch this
    (or a specific subclass below) instead of a provider SDK's own exception
    types, which never escape the provider module."""


class LLMConfigError(LLMError):
    """The provider isn't usable as configured -- e.g. no API key set.
    Raised before any network call is attempted."""


class LLMRequestError(LLMError):
    """The request to the provider failed -- network timeout, rate limit,
    quota exhaustion, or a provider-side outage/API error."""


class LLMResponseError(LLMError):
    """The provider responded, but the response couldn't be used -- malformed
    JSON, or it didn't validate against the requested schema."""
