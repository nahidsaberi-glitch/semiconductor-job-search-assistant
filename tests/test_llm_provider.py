"""Tests for the provider-independent LLM abstraction (services/llm/base.py,
services/llm/factory.py). No real API calls -- the Gemini SDK client is
mocked out entirely.
"""
from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest

from services.llm import factory
from services.llm.base import LLMConfigError, LLMProvider


class FakeProvider:
    """Minimal stand-in used to confirm LLMProvider is a structural
    (duck-typed) contract, not a class business logic needs to inherit from.
    """

    def generate_structured(self, *, system_prompt, user_prompt, response_schema):
        return None

    def generate_text(self, *, system_prompt, user_prompt):
        return "fake text"


def test_fake_provider_satisfies_llm_provider_protocol():
    def accepts(provider: LLMProvider) -> LLMProvider:
        return provider

    fake = FakeProvider()
    assert accepts(fake) is fake
    assert fake.generate_text(system_prompt="s", user_prompt="u") == "fake text"


def test_get_llm_provider_raises_config_error_when_key_missing(monkeypatch):
    monkeypatch.setattr(factory, "get_secret", lambda name: "")
    with pytest.raises(LLMConfigError):
        factory.get_llm_provider()


def test_get_llm_provider_raises_config_error_for_unknown_provider(monkeypatch):
    monkeypatch.setattr(factory, "LLM_PROVIDER", "made-up-provider")
    with pytest.raises(LLMConfigError):
        factory.get_llm_provider()


def test_get_llm_provider_returns_gemini_provider_when_key_present(monkeypatch):
    monkeypatch.setattr(factory, "get_secret", lambda name: "fake-key")
    with patch("services.llm.gemini_provider.genai.Client", MagicMock()):
        provider = factory.get_llm_provider()

    from services.llm.gemini_provider import GeminiProvider

    assert isinstance(provider, GeminiProvider)
