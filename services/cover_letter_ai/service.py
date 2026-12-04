"""Orchestrates one AI cover letter generation: resolve provider, generate,
validate, revise at most once, log usage, return an outcome the UI can
render directly without needing to know anything about LLM providers,
prompts, or validation internals.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from config import LLM_MODEL, LLM_PROVIDER
from services.cover_letter_ai import validator
from services.cover_letter_ai.prompts import build_revision_prompt, build_system_prompt, build_user_prompt
from services.cover_letter_ai.schemas import AICoverLetterResult
from services.llm.base import LLMConfigError, LLMError, LLMProvider
from services.llm.factory import get_llm_provider
from services.usage_logger import log_ai_usage

_FEATURE = "cover_letter_ai"


@dataclass
class AICoverLetterOutcome:
    success: bool
    result: AICoverLetterResult | None = None
    warnings: list[str] = field(default_factory=list)
    error_message: str | None = None


def generate_ai_cover_letter(resume_text: str, job: dict, user_id: str) -> AICoverLetterOutcome:
    try:
        provider = get_llm_provider()
    except LLMConfigError as exc:
        return AICoverLetterOutcome(success=False, error_message=str(exc))

    system_prompt = build_system_prompt()
    user_prompt = build_user_prompt(resume_text, job)

    try:
        result = provider.generate_structured(
            system_prompt=system_prompt, user_prompt=user_prompt, response_schema=AICoverLetterResult,
        )
    except LLMError as exc:
        _log(provider, user_id, success=False, error_type=type(exc).__name__)
        return AICoverLetterOutcome(
            success=False,
            error_message=f"Gemini couldn't generate a letter right now: {exc}",
        )
    _log(provider, user_id, success=True)

    validation = validator.validate(result, resume_text, job)

    if not validation.passed:
        # Exactly one controlled revision -- never an unlimited retry loop.
        # If this also fails to validate, the result is still returned (not
        # discarded), with the remaining problems surfaced as warnings
        # rather than hidden.
        revision_prompt = build_revision_prompt(resume_text, job, result.cover_letter, validation.errors)
        try:
            result = provider.generate_structured(
                system_prompt=system_prompt, user_prompt=revision_prompt, response_schema=AICoverLetterResult,
            )
            _log(provider, user_id, success=True)
            validation = validator.validate(result, resume_text, job)
        except LLMError as exc:
            _log(provider, user_id, success=False, error_type=type(exc).__name__)
            validation.warnings.append(f"A revision attempt was needed but failed, showing the original draft: {exc}")

    combined_warnings = list(result.warnings) + validation.warnings + (validation.errors if not validation.passed else [])
    return AICoverLetterOutcome(success=True, result=result, warnings=combined_warnings)


def _log(provider: LLMProvider, user_id: str, *, success: bool, error_type: str | None = None) -> None:
    log_ai_usage(
        user_id=user_id,
        feature=_FEATURE,
        provider=LLM_PROVIDER,
        model=LLM_MODEL,
        latency_ms=getattr(provider, "last_latency_ms", None),
        success=success,
        input_tokens=getattr(provider, "last_input_tokens", None),
        output_tokens=getattr(provider, "last_output_tokens", None),
        error_type=error_type,
    )
