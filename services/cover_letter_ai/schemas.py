"""Structured response schema for the combined Gemini call.

These sub-objects (fit_analysis, quality_scores) are deliberately shaped
like the separate cached stages the full 4-stage pipeline would eventually
use (candidate/job understanding -> fit analysis -> letter -> review) --
splitting them into standalone cached services later is a refactor of how
this schema gets built, not a rewrite of the schema itself.
"""
from __future__ import annotations

from pydantic import BaseModel, Field


class FitAnalysis(BaseModel):
    overall_fit_score: int = Field(ge=0, le=100)
    strong_matches: list[str] = Field(default_factory=list)
    transferable_matches: list[str] = Field(default_factory=list)
    gaps: list[str] = Field(default_factory=list)
    recommended_positioning: str = ""


class QualityScores(BaseModel):
    personalization: int = Field(ge=0, le=100)
    specificity: int = Field(ge=0, le=100)
    natural_tone: int = Field(ge=0, le=100)
    technical_credibility: int = Field(ge=0, le=100)
    transferable_skill_explanation: int = Field(ge=0, le=100)
    honesty: int = Field(ge=0, le=100)
    readability: int = Field(ge=0, le=100)
    absence_of_cliches: int = Field(ge=0, le=100)


class AICoverLetterResult(BaseModel):
    candidate_identity_summary: str = ""
    job_summary: str = ""
    fit_analysis: FitAnalysis
    cover_letter: str
    quality_scores: QualityScores
    overall_score: int = Field(ge=0, le=100)
    claims_used: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
