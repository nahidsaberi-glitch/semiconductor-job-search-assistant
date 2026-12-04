"""Resolves the configured LLM provider. The only place in the app that
knows how config values map to a concrete provider instance -- callers just
do `provider = get_llm_provider()` and never see this branching.
"""
from __future__ import annotations

from config import LLM_PROVIDER, LLM_MODEL
from utils.secrets import get_secret

from services.llm.base import LLMConfigError, LLMProvider


def get_llm_provider() -> LLMProvider:
    """Return the configured LLMProvider, or raise LLMConfigError if it
    isn't usable (missing API key, unknown provider name). Raised before
    any network call is attempted -- callers should catch this and show a
    "not configured" message rather than a failed-request message.
    """
    if LLM_PROVIDER == "gemini":
        api_key = get_secret("GEMINI_API_KEY")
        if not api_key:
            raise LLMConfigError(
                "GEMINI_API_KEY is not set. Add it to .streamlit/secrets.toml "
                "(see .streamlit/secrets.toml.example) to use the AI-assisted "
                "cover letter."
            )
        # Imported lazily so importing this module never requires the
        # google-genai package to be installed unless Gemini is actually
        # the configured provider.
        from services.llm.gemini_provider import GeminiProvider

        return GeminiProvider(api_key=api_key, model=LLM_MODEL)

    raise LLMConfigError(f"Unknown LLM_PROVIDER: {LLM_PROVIDER!r}")
