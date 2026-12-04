"""Rule-based Smart Apply package generation.

This module intentionally uses no paid APIs. It only reorganizes and emphasizes
information already present in the uploaded resume and job record.
"""
from __future__ import annotations

from dataclasses import dataclass
from io import BytesIO
import re
from typing import Iterable

from docx import Document

from utils.text import clean_text
from utils.career_coach import generate_career_coach

SKILL_TERMS = [
    "product engineering", "product development", "dft", "scan", "scan logic",
    "atpg", "tatpg", "mbist", "lbist", "jtag", "ijtag", "ate", "wafer sort",
    "yield", "yield analysis", "validation", "post-silicon", "reliability",
    "failure analysis", "npi", "manufacturing", "packaging", "python", "sql",
    "jmp", "automation", "data analysis", "spc", "debug", "root cause",
    "advantest", "teradyne", "hdmt", "xeon", "semiconductor", "silicon",
]

# SKILL_TERMS is all-lowercase for matching purposes, but that same raw
# string used to flow straight into generated prose ("including sql",
# "relevant in sql") -- jarring and unprofessional in a real cover letter.
# Acronyms need an explicit mapping since .title() gets them wrong (would
# produce "Dft", not "DFT"); everything else is a normal multi-word term
# that .title() handles correctly ("root cause" -> "Root Cause").
_ACRONYM_DISPLAY = {
    "dft": "DFT", "atpg": "ATPG", "tatpg": "TATPG", "mbist": "MBIST",
    "lbist": "LBIST", "jtag": "JTAG", "ijtag": "IJTAG", "ate": "ATE",
    "npi": "NPI", "spc": "SPC", "hdmt": "HDMT", "jmp": "JMP", "sql": "SQL",
}


def _display_skill(skill: str) -> str:
    key = skill.strip().lower()
    if key in _ACRONYM_DISPLAY:
        return _ACRONYM_DISPLAY[key]
    return skill.title() if skill.islower() else skill


@dataclass
class SmartApplyPackage:
    title: str
    company: str
    match_score: int | None
    tailored_summary: str
    keywords_to_emphasize: list[str]
    evidence_bullets: list[str]
    possible_gaps: list[str]
    cover_letter: str
    interview_questions: list[str]


def _split_resume_lines(resume_text: str) -> list[str]:
    lines: list[str] = []
    for raw in re.split(r"[\r\n]+", resume_text or ""):
        line = re.sub(r"^[\s•\-*–—]+", "", raw).strip()
        if len(line) >= 18:
            lines.append(line)
    return lines


def _job_blob(job: dict) -> str:
    return clean_text(
        " ".join(
            str(job.get(k, "") or "")
            for k in ("title", "company", "description", "matched_keywords", "source_query")
        )
    )


def _resume_blob(resume_text: str) -> str:
    return clean_text(resume_text or "")


def _matched_skills(job: dict, resume_text: str) -> list[str]:
    job_text = _job_blob(job)
    resume = _resume_blob(resume_text)
    matched: list[str] = []

    explicit = str(job.get("matched_keywords", "") or "")
    for item in [x.strip() for x in explicit.split(",") if x.strip()]:
        if clean_text(item) in resume and item not in matched:
            matched.append(item)

    for skill in SKILL_TERMS:
        # Checked against the *display* form, not the raw lowercase skill --
        # otherwise "DFT" added above via the explicit path wouldn't match
        # "dft" here and could get appended a second time as "DFT" again.
        display = _display_skill(skill)
        if skill in job_text and skill in resume and display not in matched:
            matched.append(display)
    return matched[:12]


def _possible_gaps(job: dict, resume_text: str) -> list[str]:
    job_text = _job_blob(job)
    resume = _resume_blob(resume_text)
    gaps: list[str] = []

    explicit = str(job.get("missing_keywords", "") or "")
    for item in [x.strip() for x in explicit.split(",") if x.strip()]:
        if clean_text(item) not in resume and item not in gaps:
            gaps.append(item)

    for skill in SKILL_TERMS:
        display = _display_skill(skill)
        if skill in job_text and skill not in resume and display not in gaps:
            gaps.append(display)
    return gaps[:8]


def _looks_like_skill_list(line: str) -> bool:
    """True for a comma-separated inventory of skills/tools rather than a
    real accomplishment sentence -- e.g. a resume's "Skills:" line.

    These can win the evidence ranking below on keyword overlap alone
    (they're often literally a list of the same keywords being matched
    against), but read as broken prose when quoted verbatim in a cover
    letter ("One example from my resume is: Python, SQL, JMP, MATLAB...").
    Real accomplishment bullets are typically a sentence or two with few
    commas; a skills line is many short comma-separated fragments.
    """
    segments = [s.strip() for s in line.split(",") if s.strip()]
    if len(segments) < 5:
        return False
    avg_words = sum(len(s.split()) for s in segments) / len(segments)
    return avg_words <= 3.5


def _evidence_bullets(resume_text: str, keywords: Iterable[str]) -> list[str]:
    lines = [line for line in _split_resume_lines(resume_text) if not _looks_like_skill_list(line)]
    cleaned_keywords = [clean_text(k) for k in keywords if k]
    ranked: list[tuple[int, int, str]] = []

    for position, line in enumerate(lines):
        clean_line = clean_text(line)
        overlap = sum(1 for kw in cleaned_keywords if kw and kw in clean_line)
        metric_bonus = 1 if re.search(r"\b\d+(?:\.\d+)?%|\$\d|\b\d+x\b", line) else 0
        action_bonus = 1 if re.match(
            r"(?i)^(led|developed|improved|reduced|increased|automated|analyzed|debugged|supported|optimized|created|implemented|drove|collaborated|delivered)\b",
            line,
        ) else 0
        if overlap or metric_bonus:
            ranked.append((overlap * 5 + metric_bonus * 2 + action_bonus, -position, line))

    ranked.sort(reverse=True)
    bullets: list[str] = []
    seen: set[str] = set()
    for _, _, line in ranked:
        normalized = clean_text(line)
        if normalized in seen:
            continue
        seen.add(normalized)
        bullets.append(line)
        if len(bullets) >= 6:
            break

    if not bullets:
        bullets = lines[:5]
    return bullets


def _summary(job: dict, matched: list[str], evidence: list[str]) -> str:
    title = str(job.get("title", "Semiconductor Engineer") or "Semiconductor Engineer")
    company = str(job.get("company", "the company") or "the company")
    skill_phrase = ", ".join(matched[:6]) if matched else "semiconductor product, test, and data-driven engineering"

    impact = ""
    for bullet in evidence:
        match = re.search(r"[^.]*\b(?:\d+(?:\.\d+)?%|\$\d[^,.;]*|\b\d+x\b)[^.]*", bullet)
        if match:
            impact = match.group(0).strip()
            break

    summary = (
        f"Semiconductor engineer with experience aligned to {title} opportunities, including {skill_phrase}. "
        f"Brings cross-functional product/test execution, silicon debug, and data analysis experience relevant to {company}."
    )
    if impact:
        summary += f" Demonstrated measurable impact: {impact}."
    return summary


_NAME_LINE_RE = re.compile(r"^[A-Z][a-zA-Z.'-]+(?:\s+[A-Z][a-zA-Z.'-]+){1,3}$")
_NON_NAME_HEADERS = {"resume", "curriculum vitae", "cv", "objective", "summary", "profile", "contact"}


def _applicant_name(resume_text: str) -> str:
    """Best-effort applicant name from the résumé's first line, so the
    cover letter signs off with whoever actually uploaded it instead of a
    fixed name -- only used when the line looks confidently like a person's
    name (2-4 capitalized words, no header/contact-info noise); otherwise
    the letter closes with no name rather than guessing wrong.
    """
    # Deliberately not _split_resume_lines: that helper drops anything
    # under 18 characters to filter out noise, which is exactly the length
    # of most names ("Jane Doe", "Nahid Saberi").
    raw_lines = [re.sub(r"^[\s•\-*–—]+", "", line).strip() for line in re.split(r"[\r\n]+", resume_text or "")]
    for candidate in [line for line in raw_lines if line][:3]:
        if candidate.lower() in _NON_NAME_HEADERS:
            continue
        if "@" in candidate or re.search(r"\d", candidate):
            continue
        if _NAME_LINE_RE.match(candidate):
            return candidate
    return ""


def _cover_letter(job: dict, summary: str, matched: list[str], evidence: list[str], gaps: list[str], applicant_name: str) -> str:
    company = str(job.get("company", "Hiring Team") or "Hiring Team")
    title = str(job.get("title", "the position") or "the position")
    skills = ", ".join(matched[:5]) if matched else "semiconductor product and test engineering"
    evidence_sentence = evidence[0] if evidence else "My background includes semiconductor product development, technical debug, and cross-functional execution."

    gap_sentence = ""
    if gaps:
        gap_sentence = (
            f" Where the role requests additional exposure such as {', '.join(gaps[:3])}, "
            "I would approach those areas with a strong learning mindset and adjacent technical experience."
        )

    # No location mention here on purpose -- a posting's structured location
    # field can be flatly wrong (confirmed: a fully-remote role geocoded to
    # a specific city, almost certainly the employer's registered address).
    # A cover letter is a real document sent to a real employer, not a UI
    # label -- naming a wrong city in it is a much higher-stakes mistake
    # than a mislabeled table cell, so this drops the claim entirely rather
    # than risk repeating bad data as fact.
    closing = f"Sincerely,\n{applicant_name}" if applicant_name else "Sincerely,"
    return (
        f"Dear {company} Hiring Team,\n\n"
        f"I am applying for the {title} role. {summary}\n\n"
        f"My background is especially relevant in {skills}. One example from my resume is: {evidence_sentence}\n\n"
        "I would welcome the opportunity to bring this combination of semiconductor engineering, structured problem solving, "
        f"and data-driven execution to {company}.{gap_sentence}\n\n"
        "Thank you for your consideration. I would be pleased to discuss how my experience can support the team.\n\n"
        f"{closing}"
    )


def _match_score(matched: list[str], gaps: list[str]) -> int | None:
    """Keyword-overlap score (0-100), not a fabricated AI confidence number.

    None when the posting mentions too few recognized skill terms either
    way to say anything meaningful -- shown as "not enough information"
    rather than a misleadingly precise score built from almost no signal.
    """
    total = len(matched) + len(gaps)
    if total < 3:
        return None
    return round(100 * len(matched) / total)


def build_smart_apply_package(job: dict, resume_text: str) -> SmartApplyPackage:
    matched = _matched_skills(job, resume_text)
    gaps = _possible_gaps(job, resume_text)
    evidence = _evidence_bullets(resume_text, matched)
    summary = _summary(job, matched, evidence)
    coach = generate_career_coach(job, resume_text)
    applicant_name = _applicant_name(resume_text)
    cover_letter = _cover_letter(job, summary, matched, evidence, gaps, applicant_name)

    return SmartApplyPackage(
        title=str(job.get("title", "Job") or "Job"),
        company=str(job.get("company", "Company") or "Company"),
        match_score=_match_score(matched, gaps),
        tailored_summary=summary,
        keywords_to_emphasize=matched,
        evidence_bullets=evidence,
        possible_gaps=gaps,
        cover_letter=cover_letter,
        interview_questions=coach.get("interview_questions", [])[:5],
    )


def _match_score_text(score: int | None) -> str:
    if score is None:
        return "Not enough recognized skill terms in this posting to compute a score."
    return f"{score}/100 (share of recognized skill terms in this posting also found in your résumé)"


def smart_apply_text(package: SmartApplyPackage) -> str:
    def bullets(items: list[str], empty: str) -> str:
        return "\n".join(f"- {item}" for item in items) if items else f"- {empty}"

    return (
        f"SMART APPLY PACKAGE\n{package.title} — {package.company}\n\n"
        "MATCH SCORE\n"
        f"{_match_score_text(package.match_score)}\n\n"
        "TAILORED PROFESSIONAL SUMMARY\n"
        f"{package.tailored_summary}\n\n"
        "KEYWORDS TO EMPHASIZE\n"
        f"{bullets(package.keywords_to_emphasize, 'No verified overlapping keywords detected.')}\n\n"
        "RESUME EVIDENCE TO PRIORITIZE\n"
        f"{bullets(package.evidence_bullets, 'Review the resume and select the most relevant truthful accomplishments.')}\n\n"
        "POSSIBLE GAPS — DO NOT CLAIM WITHOUT EXPERIENCE\n"
        f"{bullets(package.possible_gaps, 'No major gaps detected from available text.')}\n\n"
        "COVER LETTER DRAFT\n"
        f"{package.cover_letter}\n\n"
        "LIKELY INTERVIEW QUESTIONS\n"
        f"{bullets(package.interview_questions, 'No questions generated.')}\n"
    )


def smart_apply_docx_bytes(package: SmartApplyPackage) -> bytes:
    document = Document()
    document.add_heading("Smart Apply Package", level=0)
    document.add_paragraph(f"{package.title} — {package.company}")

    document.add_heading("Match Score", level=1)
    document.add_paragraph(_match_score_text(package.match_score))

    document.add_heading("Tailored Professional Summary", level=1)
    document.add_paragraph(package.tailored_summary)

    document.add_heading("Keywords to Emphasize", level=1)
    if package.keywords_to_emphasize:
        for item in package.keywords_to_emphasize:
            document.add_paragraph(item, style="List Bullet")
    else:
        document.add_paragraph("No verified overlapping keywords detected.")

    document.add_heading("Resume Evidence to Prioritize", level=1)
    for item in package.evidence_bullets:
        document.add_paragraph(item, style="List Bullet")

    document.add_heading("Possible Gaps", level=1)
    document.add_paragraph("Do not claim these skills unless they are supported by your actual experience.")
    if package.possible_gaps:
        for item in package.possible_gaps:
            document.add_paragraph(item, style="List Bullet")
    else:
        document.add_paragraph("No major gaps detected from available text.")

    document.add_heading("Cover Letter Draft", level=1)
    for paragraph in package.cover_letter.split("\n\n"):
        document.add_paragraph(paragraph)

    document.add_heading("Likely Interview Questions", level=1)
    for question in package.interview_questions:
        document.add_paragraph(question, style="List Number")

    stream = BytesIO()
    document.save(stream)
    return stream.getvalue()


def safe_filename(value: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9._-]+", "_", value.strip())
    return cleaned.strip("_") or "smart_apply"
