"""Deterministic validation of a generated cover letter. This never rewrites
the letter itself -- it identifies specific problems and returns them so the
service layer can ask the model for one targeted revision (or, for the
"conditional"/warning-level items, just surface them to the user).
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from services.cover_letter_ai.schemas import AICoverLetterResult

# Hard failures -- always wrong, trigger the one revision attempt.
BANNED_PHRASES = [
    "aligned to", "strongly aligned", "aligns perfectly",
    "brings experience", "bringing my extensive experience",
    "leveraging synergies", "leverage synergies",
    "results-oriented professional", "passionate individual", "passionate about",
    "dynamic professional", "highly motivated", "uniquely qualified",
    "perfect fit", "perfect candidate",
    "a broad range of skills", "i believe i would be an asset",
    "fast-paced environment", "hit the ground running", "think outside the box", "wear many hats",
    "i am writing to express my interest",
]

# Only wrong if *not* supported by evidence, or wrong only when used as an
# empty, unexplained label -- reliably judging that with regex isn't
# feasible, so these are warnings, never hard failures. A false failure here
# would burn the one revision attempt on a non-issue.
CONDITIONAL_PHRASES = ["proven track record", "extensive experience", "transferable skills"]

_MIN_TARGET_WORDS = 350
_MAX_TARGET_WORDS = 450

# Catches the same *class* of bug as "including SQL" generally, not just
# that one literal phrase -- this exact pattern was a real, shipped bug in
# the deterministic generator before it was fixed.
_INCLUDING_PATTERN = re.compile(r"\bincluding\s+[A-Z][A-Za-z]{1,20}\b")

_METRIC_PATTERN = re.compile(r"\d+(?:\.\d+)?%|\$\d[\d,]*|\b\d+x\b")


@dataclass
class ValidationResult:
    passed: bool
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


def find_banned_phrases(letter: str) -> list[str]:
    lowered = letter.lower()
    found = [p for p in BANNED_PHRASES if p in lowered]
    if _INCLUDING_PATTERN.search(letter):
        found.append('an "including <Skill>" construction (e.g. "including SQL")')
    return found


def find_conditional_phrases(letter: str) -> list[str]:
    lowered = letter.lower()
    return [p for p in CONDITIONAL_PHRASES if p in lowered]


def find_unsupported_metrics(letter: str, resume_text: str) -> list[str]:
    """Numbers/percentages claimed in the letter that don't appear anywhere
    in the résumé text. A cheap heuristic, not proof of fabrication (a
    number could coincidentally already differ in formatting), but it
    catches the common case of an invented figure.
    """
    letter_numbers = set(_METRIC_PATTERN.findall(letter))
    resume_numbers = set(_METRIC_PATTERN.findall(resume_text))
    return sorted(letter_numbers - resume_numbers)


def check_length(letter: str) -> str | None:
    """Soft target only -- a genuinely strong letter that's a little short or
    long is better than a padded or truncated one, so this is a warning, not
    a hard failure.
    """
    word_count = len(letter.split())
    if word_count < _MIN_TARGET_WORDS or word_count > _MAX_TARGET_WORDS:
        return f"Letter is {word_count} words (target is roughly {_MIN_TARGET_WORDS}-{_MAX_TARGET_WORDS})"
    return None


def check_company_and_title(letter: str, job: dict) -> list[str]:
    """Loose presence checks -- warnings, not errors, since a good letter
    doesn't always need to restate the full literal title.
    """
    warnings: list[str] = []
    letter_lower = letter.lower()

    company = str(job.get("company", "") or "").strip()
    if company and company.lower() not in letter_lower:
        warnings.append(f"Company name '{company}' does not appear in the letter")

    title = str(job.get("title", "") or "").strip()
    if title:
        significant_words = [w for w in re.findall(r"[A-Za-z]+", title) if len(w) > 3]
        if significant_words and not any(w.lower() in letter_lower for w in significant_words):
            warnings.append(f"Job title '{title}' does not appear to be referenced in the letter")
    return warnings


def validate(result: AICoverLetterResult, resume_text: str, job: dict) -> ValidationResult:
    letter = result.cover_letter
    errors: list[str] = []
    warnings: list[str] = []

    if not letter.strip():
        errors.append("Generated letter is empty")

    banned = find_banned_phrases(letter)
    if banned:
        errors.append("Banned phrase(s) found: " + "; ".join(banned))

    unsupported = find_unsupported_metrics(letter, resume_text)
    if unsupported:
        errors.append("Metric(s) in the letter not found anywhere in the résumé: " + ", ".join(unsupported))

    conditional = find_conditional_phrases(letter)
    if conditional:
        warnings.append(
            "Phrase(s) that should only appear if clearly supported by evidence: " + ", ".join(conditional)
        )

    warnings.extend(check_company_and_title(letter, job))

    length_warning = check_length(letter)
    if length_warning:
        warnings.append(length_warning)

    return ValidationResult(passed=not errors, errors=errors, warnings=warnings)
