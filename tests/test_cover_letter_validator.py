"""Tests for services/cover_letter_ai/validator.py -- plain synthetic
strings, no LLM or network involved.
"""
from __future__ import annotations

from services.cover_letter_ai import validator


def test_find_banned_phrases_detects_listed_phrase():
    letter = "I am a results-oriented professional ready to contribute."
    found = validator.find_banned_phrases(letter)
    assert "results-oriented professional" in found


def test_find_banned_phrases_detects_including_capitalized_word_pattern():
    letter = "I have hands-on experience with tools including SQL and Python."
    found = validator.find_banned_phrases(letter)
    assert any("including" in f for f in found)


def test_find_banned_phrases_empty_for_clean_letter():
    letter = "I built a defect-tracking dashboard that cut triage time in half."
    assert validator.find_banned_phrases(letter) == []


def test_find_conditional_phrases_detects_proven_track_record():
    letter = "I have a proven track record of shipping reliable test software."
    found = validator.find_conditional_phrases(letter)
    assert "proven track record" in found


def test_find_unsupported_metrics_flags_number_not_in_resume():
    letter = "I improved test coverage by 42% last year."
    resume = "Worked on test automation and coverage improvements."
    found = validator.find_unsupported_metrics(letter, resume)
    assert "42%" in found


def test_find_unsupported_metrics_allows_number_present_in_resume():
    letter = "I improved test coverage by 42%."
    resume = "Improved test coverage by 42% over two quarters."
    found = validator.find_unsupported_metrics(letter, resume)
    assert found == []


def test_check_company_and_title_warns_when_company_missing():
    letter = "I'm excited to apply for this Test Engineer role."
    job = {"company": "Acme Semiconductor", "title": "Test Engineer"}
    warnings = validator.check_company_and_title(letter, job)
    assert any("Acme Semiconductor" in w for w in warnings)


def test_check_company_and_title_no_warning_when_both_present():
    letter = "I'm excited to apply for the Test Engineer role at Acme Semiconductor."
    job = {"company": "Acme Semiconductor", "title": "Test Engineer"}
    warnings = validator.check_company_and_title(letter, job)
    assert warnings == []


def test_validate_fails_on_banned_phrase():
    result = _fake_result("I am a highly motivated dynamic professional.")
    outcome = validator.validate(result, resume_text="some resume text", job={"company": "Acme", "title": "Engineer"})
    assert outcome.passed is False
    assert outcome.errors


def test_validate_fails_on_empty_letter():
    result = _fake_result("   ")
    outcome = validator.validate(result, resume_text="resume", job={"company": "Acme", "title": "Engineer"})
    assert outcome.passed is False
    assert any("empty" in e.lower() for e in outcome.errors)


def test_validate_passes_clean_letter_with_only_warnings():
    letter = (
        "I'm excited to apply for the Test Engineer role at Acme. "
        "I built a defect-tracking dashboard that reduced triage time."
    )
    result = _fake_result(letter)
    outcome = validator.validate(result, resume_text="dashboard reduced triage time", job={"company": "Acme", "title": "Test Engineer"})
    assert outcome.passed is True
    assert outcome.errors == []


class _FakeResult:
    def __init__(self, cover_letter: str) -> None:
        self.cover_letter = cover_letter


def _fake_result(cover_letter: str) -> _FakeResult:
    return _FakeResult(cover_letter)
