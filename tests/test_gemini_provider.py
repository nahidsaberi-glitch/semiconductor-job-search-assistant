"""Tests for services/llm/gemini_provider.py. The google.genai Client is
fully mocked -- no real API calls, no key needed.
"""
from __future__ import annotations

import json
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest
from pydantic import BaseModel

from google.genai import errors as genai_errors

from services.llm.base import LLMRequestError, LLMResponseError
from services.llm.gemini_provider import GeminiProvider


class _Schema(BaseModel):
    value: str


def _make_provider(mock_client_cls):
    mock_client = MagicMock()
    mock_client_cls.return_value = mock_client
    provider = GeminiProvider(api_key="fake-key", model="gemini-3.6-flash")
    return provider, mock_client


@patch("services.llm.gemini_provider.genai.Client")
def test_generate_structured_uses_parsed_when_present(mock_client_cls):
    provider, mock_client = _make_provider(mock_client_cls)
    parsed = _Schema(value="hi")
    mock_client.models.generate_content.return_value = SimpleNamespace(
        parsed=parsed, text=None, usage_metadata=None,
    )

    result = provider.generate_structured(system_prompt="sys", user_prompt="usr", response_schema=_Schema)

    assert result is parsed


@patch("services.llm.gemini_provider.genai.Client")
def test_generate_structured_falls_back_to_text_when_parsed_is_none(mock_client_cls):
    provider, mock_client = _make_provider(mock_client_cls)
    mock_client.models.generate_content.return_value = SimpleNamespace(
        parsed=None, text=json.dumps({"value": "hi"}), usage_metadata=None,
    )

    result = provider.generate_structured(system_prompt="sys", user_prompt="usr", response_schema=_Schema)

    assert result == _Schema(value="hi")


@patch("services.llm.gemini_provider.genai.Client")
def test_generate_structured_wraps_invalid_fallback_json_as_response_error(mock_client_cls):
    provider, mock_client = _make_provider(mock_client_cls)
    mock_client.models.generate_content.return_value = SimpleNamespace(
        parsed=None, text="not valid json", usage_metadata=None,
    )

    with pytest.raises(LLMResponseError):
        provider.generate_structured(system_prompt="sys", user_prompt="usr", response_schema=_Schema)


@patch("services.llm.gemini_provider.genai.Client")
def test_api_error_is_wrapped_as_llm_request_error(mock_client_cls):
    provider, mock_client = _make_provider(mock_client_cls)
    mock_client.models.generate_content.side_effect = genai_errors.ClientError(
        code=429, response_json={"error": {"message": "quota exceeded"}}, response=None,
    )

    with pytest.raises(LLMRequestError):
        provider.generate_structured(system_prompt="sys", user_prompt="usr", response_schema=_Schema)


@patch("services.llm.gemini_provider.genai.Client")
def test_unexpected_exception_is_wrapped_as_llm_request_error(mock_client_cls):
    provider, mock_client = _make_provider(mock_client_cls)
    mock_client.models.generate_content.side_effect = ConnectionError("network down")

    with pytest.raises(LLMRequestError):
        provider.generate_structured(system_prompt="sys", user_prompt="usr", response_schema=_Schema)


@patch("services.llm.gemini_provider.genai.Client")
def test_empty_response_raises_response_error(mock_client_cls):
    provider, mock_client = _make_provider(mock_client_cls)
    mock_client.models.generate_content.return_value = SimpleNamespace(
        parsed=None, text=None, usage_metadata=None,
    )

    with pytest.raises(LLMResponseError):
        provider.generate_structured(system_prompt="sys", user_prompt="usr", response_schema=_Schema)


@patch("services.llm.gemini_provider.genai.Client")
def test_generate_text_returns_response_text(mock_client_cls):
    provider, mock_client = _make_provider(mock_client_cls)
    mock_client.models.generate_content.return_value = SimpleNamespace(
        parsed=None, text="a plain reply", usage_metadata=None,
    )

    result = provider.generate_text(system_prompt="sys", user_prompt="usr")

    assert result == "a plain reply"


@patch("services.llm.gemini_provider.genai.Client")
def test_usage_metadata_is_captured_when_present(mock_client_cls):
    provider, mock_client = _make_provider(mock_client_cls)
    parsed = _Schema(value="hi")
    usage = SimpleNamespace(prompt_token_count=42, candidates_token_count=7, total_token_count=49)
    mock_client.models.generate_content.return_value = SimpleNamespace(parsed=parsed, text=None, usage_metadata=usage)

    provider.generate_structured(system_prompt="sys", user_prompt="usr", response_schema=_Schema)

    assert provider.last_input_tokens == 42
    assert provider.last_output_tokens == 7
