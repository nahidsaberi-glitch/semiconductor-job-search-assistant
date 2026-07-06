"""Rule-based career coaching for semiconductor job matches.

No external APIs — uses job metadata and resume text only.
"""
from __future__ import annotations

from typing import Iterable

from utils.text import clean_text

# Focus areas for semiconductor roles referenced in coaching output.
FOCUS_AREAS = {
    "dft": {
        "labels": ["dft", "design for test"],
        "role": "DFT / Test Engineering",
        "strength": "DFT and test methodology experience",
        "gap": "DFT flow ownership (ATPG, scan insertion, coverage closure)",
        "tip": "Highlight scan/ATPG projects, coverage metrics, and tape-out DFT sign-off.",
        "questions": [
            "Walk through how you debugged a scan chain or ATPG coverage gap on a recent project.",
            "How do you trade off test coverage vs. timing/area when inserting scan and MBIST?",
            "Describe your experience with fault models and pattern generation for manufacturing test.",
            "What DFT checks do you run before tape-out, and how do you sign off test readiness?",
            "How have you worked with design, STA, and product teams during DFT closure?",
        ],
    },
    "atpg": {
        "labels": ["atpg", "automatic test pattern generation"],
        "role": "ATPG / Pattern Generation",
        "strength": "ATPG and pattern-generation experience",
        "gap": "ATPG tool flow depth (TetraMAX, Modus, or equivalent)",
        "tip": "Call out pattern types, fault coverage targets, and silicon correlation results.",
        "questions": [
            "Which ATPG tools have you used, and how did you improve coverage or pattern count?",
            "How do you handle low-scan or partial-scan designs during pattern generation?",
            "Explain a time you correlated ATPG results with ATE or silicon failure data.",
            "What strategies do you use to reduce test time while keeping defect detection high?",
            "How do you document and hand off patterns to manufacturing or ATE teams?",
        ],
    },
    "scan": {
        "labels": ["scan", "scan chain", "scan insertion"],
        "role": "Scan / Structural Test",
        "strength": "Scan and structural test knowledge",
        "gap": "End-to-end scan insertion and chain debug experience",
        "tip": "Mention chain length, compression, and any scan-related silicon debug wins.",
        "questions": [
            "Describe your role in scan insertion and how you validated chain integrity.",
            "How do you debug a failing scan chain reported from ATE or bring-up?",
            "What is your experience with scan compression or EDT-style solutions?",
            "How do you coordinate scan constraints with physical design and timing?",
            "Tell me about a structural test issue you resolved close to tape-out.",
        ],
    },
    "product": {
        "labels": ["product engineer", "product engineering", "pe "],
        "role": "Product Engineering",
        "strength": "Product engineering and cross-functional coordination",
        "gap": "Yield ramp, customer failure analysis, or fab interface exposure",
        "tip": "Emphasize yield learning, FA loops, and translating silicon data into product decisions.",
        "questions": [
            "Describe how you supported a new product from first silicon through production ramp.",
            "How do you prioritize issues when yield, reliability, and customer timelines conflict?",
            "Walk through a customer or field failure you drove to root cause and corrective action.",
            "What yield or SPC metrics do you track, and how do you act on excursions?",
            "How do you partner with design, test, and manufacturing during a product launch?",
        ],
    },
    "validation": {
        "labels": ["validation", "silicon validation", "post-silicon"],
        "role": "Validation Engineering",
        "strength": "Silicon validation and bring-up experience",
        "gap": "Structured validation plans, coverage matrices, or regression automation",
        "tip": "Show validation plans, bug/find rates, and tools used for silicon debug.",
        "questions": [
            "How do you build a validation plan for a new chip or IP block?",
            "Describe a silicon bug you found post-tape-out and how you isolated it.",
            "What lab equipment and automation do you use for validation (JTAG, ATE, scopes)?",
            "How do you track validation coverage and communicate risk before release?",
            "Tell me about a schedule-critical validation milestone you met or recovered.",
        ],
    },
    "reliability": {
        "labels": ["reliability", "qual", "htol", "burn-in"],
        "role": "Reliability Engineering",
        "strength": "Reliability and qualification awareness",
        "gap": "Hands-on qualification planning (HTOL, ESD, FA for reliability fails)",
        "tip": "Reference qual standards, failure mechanisms, and corrective actions you drove.",
        "questions": [
            "Which reliability qual flows have you supported (HTOL, ESD, latch-up, etc.)?",
            "Describe a reliability failure and how you worked with FA to identify root cause.",
            "How do you assess whether a process or design change requires re-qualification?",
            "What data do you use to predict field reliability from early silicon results?",
            "How do you balance reliability margin with performance and yield targets?",
        ],
    },
    "yield": {
        "labels": ["yield", "die yield", "wafer sort"],
        "role": "Yield / Manufacturing Test",
        "strength": "Yield analysis or manufacturing test exposure",
        "gap": "Systematic yield learning (Pareto, bin pareto, SPC, excursion response)",
        "tip": "Quantify yield improvements, bin splits, and collaboration with fab/test ops.",
        "questions": [
            "How have you used wafer sort or final test data to drive yield improvements?",
            "Describe a yield excursion and the analysis steps you took to contain it.",
            "What tools (JMP, SQL, Python) do you use for yield data analysis?",
            "How do you connect test bin failures to likely process or design root causes?",
            "Tell me about a yield win that saved cost or accelerated a ramp.",
        ],
    },
    "python": {
        "labels": ["python"],
        "role": "Data / Automation",
        "strength": "Python for automation and data analysis",
        "gap": "Production-quality scripts, parsing ATE/logs, or pipeline maintainability",
        "tip": "List libraries used (pandas, numpy) and concrete scripts that saved engineering time.",
        "questions": [
            "Give an example of a Python tool you built for test data or log analysis.",
            "How do you make scripts reliable for other engineers on your team?",
            "Describe parsing or aggregating large ATE/station logs with Python.",
            "When would you choose Python vs. JMP or SQL for a semiconductor data task?",
            "How do you validate that your automation output matches manual analysis?",
        ],
    },
    "sql": {
        "labels": ["sql"],
        "role": "Data / Reporting",
        "strength": "SQL for querying test and manufacturing databases",
        "gap": "Complex joins across lot, wafer, die, and test program schemas",
        "tip": "Mention databases queried, report types, and decisions driven by SQL pulls.",
        "questions": [
            "Describe a SQL query or dashboard you used to monitor test or yield trends.",
            "How do you handle large manufacturing datasets without slowing production reports?",
            "What schema entities (lot, wafer, die, bin) do you work with most often?",
            "Tell me about a data quality issue you found through SQL analysis.",
            "How do you document queries so operations teams can reuse them?",
        ],
    },
    "jmp": {
        "labels": ["jmp"],
        "role": "Statistical Analysis",
        "strength": "JMP or statistical analysis for semiconductor data",
        "gap": "DOE, multivariate analysis, or SPC chart ownership",
        "tip": "Cite JMP platforms used (Distribution, Graph Builder, DOE) and business outcomes.",
        "questions": [
            "How have you used JMP for yield, reliability, or test correlation studies?",
            "Describe a DOE or regression analysis that changed an engineering decision.",
            "What is your approach to visualizing bin or parametric trends for non-experts?",
            "How do you validate that a statistical finding is actionable on the fab floor?",
            "When do you reach for JMP instead of Python or Excel?",
        ],
    },
    "ate": {
        "labels": ["ate", "automatic test equipment", "test program"],
        "role": "ATE / Manufacturing Test",
        "strength": "ATE program or production test experience",
        "gap": "Test program development, limit setting, or correlation to bench",
        "tip": "Name tester platforms, program ownership, and correlation to characterization.",
        "questions": [
            "Which ATE platforms have you programmed or supported (Advantest, Teradyne, etc.)?",
            "How do you develop limits and guardbands for a new test program?",
            "Describe correlating ATE results with lab bench or characterization data.",
            "What is your process for releasing a test program to production?",
            "How do you debug a test program issue causing false fails or escapes?",
        ],
    },
    "jtag": {
        "labels": ["jtag", "boundary scan", "1149.1"],
        "role": "Debug / JTAG",
        "strength": "JTAG and debug access experience",
        "gap": "On-chip debug architecture or silicon bring-up via JTAG",
        "tip": "Note debug tools, TAP access, and silicon issues isolated through JTAG.",
        "questions": [
            "How have you used JTAG for silicon bring-up or manufacturing debug?",
            "Describe setting up or using boundary scan for board or chip test.",
            "What debug features (PDR, trace, scan dump) have you leveraged on silicon?",
            "How do you troubleshoot JTAG access failures on new hardware?",
            "Explain how JTAG fits into your overall validation or DFT strategy.",
        ],
    },
    "mbist": {
        "labels": ["mbist", "memory bist", "bist"],
        "role": "Memory BIST",
        "strength": "Memory BIST or embedded test knowledge",
        "gap": "BIST insertion, repair, or memory failure analysis",
        "tip": "Highlight memory types, BIST controllers, and repair/yield impact if applicable.",
        "questions": [
            "What memory types and BIST schemes have you worked with?",
            "How do you validate MBIST coverage and diagnose memory failures from test?",
            "Describe coordination between MBIST insertion and physical design constraints.",
            "How does memory repair or redundancy affect your yield analysis?",
            "Tell me about a memory-related silicon issue you helped resolve.",
        ],
    },
}

GENERIC_QUESTIONS = [
    "Why are you interested in this role at {company}, and what relevant experience do you bring?",
    "Describe a complex semiconductor project where you collaborated across design, test, and manufacturing.",
    "How do you prioritize when multiple silicon issues compete for the same schedule window?",
    "Walk me through how you communicate technical risk to managers or customers.",
    "What would you focus on in your first 90 days in this {role} position?",
]


def _parse_keyword_field(value: object) -> list[str]:
    if not value:
        return []
    if isinstance(value, list):
        return [str(v).strip() for v in value if str(v).strip()]
    return [k.strip() for k in str(value).split(",") if k.strip()]


def _resume_has(resume_text: str, terms: Iterable[str]) -> bool:
    resume = clean_text(resume_text)
    return any(clean_text(term) in resume for term in terms)


def _detect_focus_areas(job: dict) -> list[str]:
    blob = clean_text(
        " ".join(
            [
                str(job.get("title", "")),
                str(job.get("source_query", "")),
                str(job.get("matched_keywords", "")),
                str(job.get("description", ""))[:500],
            ]
        )
    )
    hits = []
    for key, meta in FOCUS_AREAS.items():
        if any(label in blob for label in meta["labels"]):
            hits.append(key)
    if not hits:
        if any(term in blob for term in ("engineer", "semiconductor", "silicon", "test")):
            hits.append("product")
    return hits[:4]


def _primary_role(focus_keys: list[str]) -> str:
    for key in focus_keys:
        return FOCUS_AREAS[key]["role"]
    return "Semiconductor Engineering"


def _strengths_from_match(matched: list[str], resume_text: str, focus_keys: list[str]) -> list[str]:
    strengths: list[str] = []
    for kw in matched[:8]:
        strengths.append(f"Resume and job posting both reference **{kw}**.")
    for key in focus_keys:
        meta = FOCUS_AREAS[key]
        if _resume_has(resume_text, meta["labels"] + [key]):
            strengths.append(f"Resume supports **{meta['role']}** focus ({meta['strength']}).")
        elif any(clean_text(kw) in clean_text(meta["labels"][0]) for kw in matched):
            strengths.append(f"Strong keyword alignment for **{meta['role']}**.")
    if resume_text.strip() and not strengths:
        strengths.append("Resume text is available; keyword overlap suggests a baseline skills match.")
    if not strengths:
        strengths.append("General semiconductor engineering background aligns with the posting title and query.")
    return strengths[:5]


def _gaps_from_match(missing: list[str], resume_text: str, focus_keys: list[str]) -> list[str]:
    gaps: list[str] = []
    for kw in missing[:6]:
        gaps.append(f"Job expects **{kw}** — not highlighted in matched keywords.")
    for key in focus_keys:
        meta = FOCUS_AREAS[key]
        if not _resume_has(resume_text, meta["labels"] + [key]):
            gaps.append(f"Consider strengthening **{meta['role']}** evidence ({meta['gap']}).")
    if not gaps:
        gaps.append("No major keyword gaps detected; focus on quantifying impact and silicon outcomes.")
    return gaps[:5]


def _resume_tips(focus_keys: list[str], missing: list[str], company: str) -> list[str]:
    tips: list[str] = []
    for key in focus_keys:
        tips.append(FOCUS_AREAS[key]["tip"])
    if missing:
        tips.append(
            f"If you have exposure to {', '.join(missing[:3])}, add a bullet with tool, scope, and measurable result."
        )
    if company:
        tips.append(
            f"Tailor a summary line for **{company}**: role fit, domain (DFT/PE/validation), and one silicon win."
        )
    tips.append("Lead bullets with action verbs, tape-out/ramp metrics, and cross-functional partners.")
    return tips[:4]


def _interview_questions(focus_keys: list[str], company: str, role: str) -> list[str]:
    pool: list[str] = []
    for key in focus_keys:
        pool.extend(FOCUS_AREAS[key]["questions"])
    pool.extend(q.format(company=company or "this company", role=role) for q in GENERIC_QUESTIONS)

    seen: set[str] = set()
    unique: list[str] = []
    for q in pool:
        norm = clean_text(q)
        if norm not in seen:
            seen.add(norm)
            unique.append(q)
        if len(unique) >= 5:
            break

    while len(unique) < 5:
        unique.append(GENERIC_QUESTIONS[len(unique) % len(GENERIC_QUESTIONS)].format(
            company=company or "this company", role=role
        ))
    return unique[:5]


def _match_summary(job: dict, matched: list[str], focus_keys: list[str], role: str) -> str:
    score = job.get("final_score", "")
    company = job.get("company", "")
    title = job.get("title", "")
    source_query = job.get("source_query", "")
    parts = [
        f"This **{title}** role at **{company or 'the company'}** scored **{score}%** against your resume."
    ]
    if source_query:
        parts.append(f"It surfaced from search query: *{source_query}*.")
    if matched:
        parts.append(f"Strongest overlaps: {', '.join(matched[:6])}.")
    if focus_keys:
        roles = ", ".join(FOCUS_AREAS[k]["role"] for k in focus_keys[:3])
        parts.append(f"The posting reads like a **{role}** opportunity ({roles}).")
    explanation = str(job.get("score_explanation", "") or "")
    if explanation:
        parts.append(explanation.split(" | ")[0] + ".")
    return " ".join(parts)


def generate_career_coach(job: dict, resume_text: str = "") -> dict:
    """Build rule-based coaching content for a single job row."""
    matched = _parse_keyword_field(job.get("matched_keywords"))
    missing = _parse_keyword_field(job.get("missing_keywords"))
    focus_keys = _detect_focus_areas(job)
    role = _primary_role(focus_keys)
    company = str(job.get("company", "") or "")

    return {
        "match_summary": _match_summary(job, matched, focus_keys, role),
        "strengths": _strengths_from_match(matched, resume_text, focus_keys),
        "gaps": _gaps_from_match(missing, resume_text, focus_keys),
        "resume_tips": _resume_tips(focus_keys, missing, company),
        "interview_questions": _interview_questions(focus_keys, company, role),
    }
