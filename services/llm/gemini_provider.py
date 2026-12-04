"""Gemini implementation of LLMProvider.

Every `google.genai` import in the whole application lives in this one
file -- factory.py only imports GeminiProvider (this class), never the SDK
itself. Business logic (services/cover_letter_ai/*) only ever sees
LLMProvider and the exception types in base.py.

API verified directly against the installed google-genai package (not just
documentation) before writing this: GenerateContentConfig has
system_instruction/response_mime_type/response_schema fields;
GenerateContentResponse has .parsed/.text/.usage_metadata; usage_metadata
has prompt_token_count/candidates_token_count/total_token_count;
google.genai.errors.APIError is the base for ClientError/ServerError.
"""
from __future__ import annotations

import time
from typing import Any, Type

from google import genai
from google.genai import types
from google.genai import errors as genai_errors
from pydantic import BaseModel, ValidationError

from services.llm.base import LLMProvider, LLMRequestError, LLMResponseError


class GeminiProvider(LLMProvider):
    def __init__(self, api_key: str, model: str) -> None:
        self._model = model
        self._client = genai.Client(api_key=api_key)

    def generate_structured(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        response_schema: Type[Any],
    ) -> Any:
        if not (isinstance(response_schema, type) and issubclass(response_schema, BaseModel)):
            raise TypeError("response_schema must be a Pydantic BaseModel subclass")

        response = self._generate(
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            config_kwargs={
                "response_mime_type": "application/json",
                "response_schema": response_schema,
            },
        )

        # .parsed is populated by the SDK whenever response_schema validates
        # cleanly; falling back to manual validation of the raw JSON text
        # covers any case where the SDK couldn't populate it but still
        # returned usable JSON, rather than failing outright.
        parsed = getattr(response, "parsed", None)
        if parsed is not None:
            return parsed
        try:
            return response_schema.model_validate_json(response.text)
        except (ValidationError, ValueError) as exc:
            raise LLMResponseError(f"Gemini response did not match the expected schema: {exc}") from exc

    def generate_text(self, *, system_prompt: str, user_prompt: str) -> str:
        response = self._generate(system_prompt=system_prompt, user_prompt=user_prompt, config_kwargs={})
        return response.text or ""

    def _generate(self, *, system_prompt: str, user_prompt: str, config_kwargs: dict) -> Any:
        started = time.perf_counter()
        try:
            response = self._client.models.generate_content(
                model=self._model,
                contents=user_prompt,
                config=types.GenerateContentConfig(system_instruction=system_prompt, **config_kwargs),
            )
        except genai_errors.APIError as exc:
            # Covers both ClientError (bad request, invalid key, quota) and
            # ServerError (provider-side outage) -- both are "the request
            # failed," which is exactly what LLMRequestError means here.
            raise LLMRequestError(f"Gemini request failed: {exc}") from exc
        except Exception as exc:
            # Anything else (network timeout, connection error, etc.) --
            # still wrapped, never leaked as a raw SDK/network exception.
            raise LLMRequestError(f"Gemini request failed: {exc}") from exc
        finally:
            self.last_latency_ms = (time.perf_counter() - started) * 1000

        usage = getattr(response, "usage_metadata", None)
        self.last_input_tokens = getattr(usage, "prompt_token_count", None) if usage else None
        self.last_output_tokens = getattr(usage, "candidates_token_count", None) if usage else None

        if response.text is None and getattr(response, "parsed", None) is None:
            raise LLMResponseError("Gemini returned an empty response")
        return response
