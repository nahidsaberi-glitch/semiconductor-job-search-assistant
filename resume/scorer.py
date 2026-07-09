from datetime import datetime, timezone
import re

from config import CAREER_PATHS, COMPANY_BOOSTS, BAY_AREA_TERMS
from utils.text import clean_text, split_keywords


BAY_AREA_LOCATION_BONUS = {
    "san jose": 30,
    "santa clara": 30,
    "sunnyvale": 28,
    "milpitas": 28,
    "mountain view": 25,
    "cupertino": 25,
    "palo alto": 24,
    "fremont": 20,
    "redwood city": 20,
    "menlo park": 20,
    "san mateo": 18,
    "bay area": 15,
    "silicon valley": 15,
    "california": 10,
    "ca": 8,
    "united states": 5,
    "us": 5,
    "usa": 5,
}

INTEL_EXPERIENCE_TERMS = [
    "intel", "xeon", "scan", "scan logic", "atpg", "tatpg", "mbist", "jtag",
    "wafer sort", "sort", "hdmt", "yield", "dppm", "prq", "debug", "silicon debug",
    "product development", "product engineer", "test cost", "pattern reduction",
]

DFT_TEST_PRODUCT_TERMS = [
    "dft", "scan", "atpg", "tatpg", "mbist", "lbist", "jtag", "ijtag",
    "wafer sort", "ate", "test engineer", "test development", "product engineer",
    "product development engineer", "yield engineer", "validation engineer",
    "silicon validation", "post-silicon", "failure analysis", "reliability",
    "npi", "manufacturing",
]

PYTHON_JMP_SQL_TERMS = [
    "python", "sql", "jmp", "data analysis", "automation", "pandas",
    "dashboard", "yield analysis", "statistical analysis", "spc",
]

SENIOR_POSITIVE_TERMS = [
    "senior", "sr.", "sr ", "staff", "principal", "lead", "experienced",
]

SENIOR_NEGATIVE_TERMS = [
    "intern", "internship", "student", "graduate", "new college grad",
    "new grad", "entry level", "entry-level", "junior", "co-op", "coop",
]

DIRECT_SOURCE_TERMS = [
    "native career connector", "workday", "greenhouse", "lever", "official",
]

CORE_SEMICONDUCTOR_ROLE_TERMS = [
    "product development engineer", "product engineer", "product engineering",
    "dft", "scan", "scan diagnostics", "atpg", "mbist", "jtag", "ate",
    "test development", "test engineer", "validation", "post-silicon",
    "silicon debug", "yield", "yield analysis", "failure analysis",
    "reliability", "npi", "manufacturing", "wafer sort", "sort",
]

LOW_RELEVANCE_TITLE_TERMS = [
    "facilities", "facility", "data center facilities", "security engineer",
    "software qa", "media and collateral", "collaterals", "marketing",
    "sales", "finance", "business operations", "human resources", "hr ",
    "legal", "administrative", "technician", "night shift",
]

LOW_RELEVANCE_DESCRIPTION_TERMS = [
    "facilities engineer", "building", "hvac", "electrical infrastructure",
    "data center facilities", "physical security", "collateral development",
]


def default_ranking_preferences() -> dict:
    """Default ranking profile optimized for semiconductor product/test roles."""
    return {
        "bay_area_first": True,
        "intel_experience_weighting": True,
        "dft_test_product_boost": True,
        "python_jmp_sql_boost": True,
        "target_levels": ["Engineer", "Senior Engineer"],
        "recent_postings_boost": False,
        "direct_company_jobs_first": True,
        "location_weight": "Medium",
    }


def build_keywords(selected_paths: list[str], custom_keywords: str) -> list[str]:
    keywords = []
    for path in selected_paths:
        keywords.extend(CAREER_PATHS.get(path, []))
    keywords.extend(split_keywords(custom_keywords))
    return list(dict.fromkeys([k for k in keywords if k]))


def keyword_score(resume_text: str, job_text: str, selected_paths: list[str], custom_keywords: str):
    resume = clean_text(resume_text)
    job = clean_text(job_text)
    keywords = build_keywords(selected_paths, custom_keywords)
    matched, missing = [], []

    for kw in keywords:
        kw_l = kw.lower()
        if kw_l in job:
            if kw_l in resume:
                matched.append(kw)
            else:
                missing.append(kw)

    if not matched and not missing:
        return 0, [], []

    score = int(100 * len(matched) / max(1, len(matched) + len(missing)))
    return score, matched, missing


def company_boost(company: str, title: str = "", description: str = ""):
    text = clean_text(f"{company} {title} {description}")
    for target, boost in COMPANY_BOOSTS.items():
        if target in text:
            return boost, target.title()
    return 0, ""


def work_mode_from_text(job_text: str) -> str:
    text = clean_text(job_text)
    if "remote" in text:
        return "Remote"
    if "hybrid" in text:
        return "Hybrid"
    if "onsite" in text or "on-site" in text or "on site" in text:
        return "Onsite"
    return "Not specified"


def is_bay_area(location: str, description: str = "") -> bool:
    text = clean_text(location + " " + description)
    return any(term in text for term in BAY_AREA_TERMS)


def has_excluded_keywords(job_text: str, exclude_keywords: str) -> bool:
    text = clean_text(job_text)
    excluded = split_keywords(exclude_keywords)
    return any(clean_text(word) in text for word in excluded)


def _contains_any(text: str, terms: list[str]) -> bool:
    clean = clean_text(text)
    return any(clean_text(term) in clean for term in terms)


def _matched_terms(text: str, terms: list[str], limit: int = 8) -> list[str]:
    clean = clean_text(text)
    found = []
    for term in terms:
        if clean_text(term) in clean and term not in found:
            found.append(term)
        if len(found) >= limit:
            break
    return found


def _bay_area_preference_bonus(location: str, description: str, weight: str = "Medium") -> tuple[int, str]:
    text = clean_text(f"{location} {description}")
    best_bonus = 0
    best_reason = ""

    for term, bonus in BAY_AREA_LOCATION_BONUS.items():
        if term in text and bonus > best_bonus:
            best_bonus = bonus
            best_reason = term.title()

    if weight == "Low":
        best_bonus = int(best_bonus * 0.6)
    elif weight == "High":
        best_bonus = int(best_bonus * 1.25)

    return min(best_bonus, 35), best_reason


def _recent_posting_bonus(job: dict) -> tuple[int, str]:
    """Return a freshness bonus if the source provides a recognizable date.

    Many ATS/search sources do not provide posting dates. In those cases, this
    preference safely has no effect.
    """
    raw = str(job.get("created") or job.get("posted_date") or job.get("date_posted") or "").strip()
    if not raw:
        return 0, ""

    # Handle common ISO-ish date formats.
    parsed = None
    for candidate in [raw, raw[:10]]:
        try:
            parsed = datetime.fromisoformat(candidate.replace("Z", "+00:00"))
            break
        except Exception:
            pass

    if not parsed:
        return 0, ""

    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)

    age_days = (datetime.now(timezone.utc) - parsed).days
    if age_days <= 7:
        return 12, "posted within 7 days"
    if age_days <= 14:
        return 8, "posted within 14 days"
    if age_days <= 30:
        return 4, "posted within 30 days"
    return 0, ""



def _role_relevance_adjustment(job: dict, job_text: str) -> tuple[int, list[str]]:
    """Boost semiconductor product/test roles and penalize jobs that are engineering-adjacent
    but not a strong match for DFT/Product/Test/Validation work.

    This keeps generic jobs such as Data Center Facilities Engineer from outranking
    Product Development, DFT, Validation, Yield, and Failure Analysis roles.
    """
    title = clean_text(str(job.get("title", "")))
    description = clean_text(str(job.get("description", "")))
    full_text = clean_text(job_text)

    bonus = 0
    reasons = []

    core_terms = _matched_terms(full_text, CORE_SEMICONDUCTOR_ROLE_TERMS, limit=10)
    if core_terms:
        add = min(35, 8 + 3 * len(core_terms))
        bonus += add
        reasons.append(f"+{add} Core semiconductor role match ({', '.join(core_terms[:6])})")

    title_core_terms = _matched_terms(title, CORE_SEMICONDUCTOR_ROLE_TERMS, limit=6)
    if title_core_terms:
        add = min(20, 8 + 3 * len(title_core_terms))
        bonus += add
        reasons.append(f"+{add} Strong title match ({', '.join(title_core_terms[:5])})")

    low_title_terms = _matched_terms(title, LOW_RELEVANCE_TITLE_TERMS, limit=5)
    if low_title_terms:
        penalty = min(45, 18 + 6 * len(low_title_terms))
        bonus -= penalty
        reasons.append(f"-{penalty} Lower relevance title ({', '.join(low_title_terms[:5])})")

    low_description_terms = _matched_terms(description, LOW_RELEVANCE_DESCRIPTION_TERMS, limit=5)
    if low_description_terms:
        penalty = min(25, 8 + 4 * len(low_description_terms))
        bonus -= penalty
        reasons.append(f"-{penalty} Lower relevance description ({', '.join(low_description_terms[:5])})")

    return bonus, reasons


CAREER_LEVEL_ORDER = {
    "Entry / Junior": 0,
    "Engineer": 1,
    "Senior Engineer": 2,
    "Staff Engineer": 3,
    "Principal Engineer": 4,
    "Director / Manager": 5,
}


def _detect_career_level(title: str) -> str:
    """Classify a job title into a simple career level.

    This is used as a ranking preference only. It never hides jobs.
    """
    t = clean_text(title)

    if any(term in t for term in ["intern", "internship", "student", "graduate", "new grad", "new college grad", "entry level", "entry-level", "junior", "co-op", "coop"]):
        return "Entry / Junior"

    if any(term in t for term in ["director", "manager", "head", "vp", "vice president"]):
        return "Director / Manager"

    if "principal" in t:
        return "Principal Engineer"

    if "staff" in t:
        return "Staff Engineer"

    if any(term in t for term in ["senior", "sr.", "sr "]):
        return "Senior Engineer"

    return "Engineer"


def _career_level_preference_adjustment(job: dict, target_levels: list[str]) -> tuple[int, str]:
    """Score job seniority relative to user's selected target levels.

    For Nahid's current search, Engineer and Senior Engineer are the best targets.
    Staff/Principal are still shown but ranked lower unless the technical match is very strong.
    """
    if not target_levels:
        target_levels = ["Engineer", "Senior Engineer"]

    title = str(job.get("title", ""))
    detected = _detect_career_level(title)
    detected_rank = CAREER_LEVEL_ORDER.get(detected, 1)
    target_ranks = [CAREER_LEVEL_ORDER.get(level, 1) for level in target_levels]

    if detected in target_levels:
        # Favor Engineer a bit more when both Engineer and Senior Engineer are selected.
        if detected == "Engineer":
            return 20, f"+20 Target career level match ({detected})"
        if detected == "Senior Engineer":
            return 10, f"+10 Target career level match ({detected})"
        return 8, f"+8 Target career level match ({detected})"

    closest_distance = min(abs(detected_rank - rank) for rank in target_ranks)

    if closest_distance == 1:
        # Nearby levels remain visible, just slightly adjusted.
        if detected_rank > max(target_ranks):
            return -5, f"-5 Slightly above target level ({detected})"
        return 2, f"+2 Near target level ({detected})"

    if closest_distance == 2:
        return -15, f"-15 Outside preferred career level ({detected})"

    return -30, f"-30 Far outside preferred career level ({detected})"


def _preference_adjustments(job: dict, job_text: str, preferences: dict | None) -> tuple[int, list[str]]:
    prefs = default_ranking_preferences()
    if preferences:
        prefs.update(preferences)

    total_bonus = 0
    reasons = []

    if prefs.get("bay_area_first"):
        bonus, reason = _bay_area_preference_bonus(
            str(job.get("location", "")),
            str(job.get("description", "")),
            prefs.get("location_weight", "Medium"),
        )
        if bonus:
            total_bonus += bonus
            reasons.append(f"+{bonus} Bay Area/location match ({reason})")

    if prefs.get("intel_experience_weighting"):
        terms = _matched_terms(job_text, INTEL_EXPERIENCE_TERMS)
        if terms:
            bonus = min(18, 5 + 2 * len(terms))
            total_bonus += bonus
            reasons.append(f"+{bonus} Intel-like experience match ({', '.join(terms[:5])})")

    if prefs.get("dft_test_product_boost"):
        terms = _matched_terms(job_text, DFT_TEST_PRODUCT_TERMS)
        if terms:
            bonus = min(20, 5 + 2 * len(terms))
            total_bonus += bonus
            reasons.append(f"+{bonus} DFT/Test/Product match ({', '.join(terms[:5])})")

    if prefs.get("python_jmp_sql_boost"):
        terms = _matched_terms(job_text, PYTHON_JMP_SQL_TERMS)
        if terms:
            bonus = min(12, 4 + 2 * len(terms))
            total_bonus += bonus
            reasons.append(f"+{bonus} Python/JMP/SQL/data match ({', '.join(terms[:5])})")

    career_bonus, career_reason = _career_level_preference_adjustment(
        job,
        prefs.get("target_levels", ["Engineer", "Senior Engineer"]),
    )
    if career_bonus:
        total_bonus += career_bonus
        reasons.append(career_reason)

    if prefs.get("recent_postings_boost"):
        bonus, reason = _recent_posting_bonus(job)
        if bonus:
            total_bonus += bonus
            reasons.append(f"+{bonus} Recent posting ({reason})")

    if prefs.get("direct_company_jobs_first"):
        source = clean_text(str(job.get("source", "")))
        if any(term in source for term in DIRECT_SOURCE_TERMS):
            total_bonus += 8
            reasons.append("+8 Official/native company source")

    return total_bonus, reasons


def add_scores(
    job: dict,
    resume_text: str,
    selected_paths: list[str],
    custom_keywords: str,
    ranking_preferences: dict | None = None,
) -> dict:
    job_text = f"{job['title']} {job['company']} {job['location']} {job['description']}"
    base_score, matched, missing = keyword_score(resume_text, job_text, selected_paths, custom_keywords)
    boost, boosted_company = company_boost(job["company"], job["title"], job["description"])
    preference_bonus, score_reasons = _preference_adjustments(job, job_text, ranking_preferences)
    relevance_adjustment, relevance_reasons = _role_relevance_adjustment(job, job_text)

    # Direct career-search links are useful fallbacks, but they are not actual
    # job postings. Keep them visible while preventing them from outranking real
    # ATS postings just because the query text contains strong keywords.
    if job.get("result_type") == "career_search_link":
        base_score = 0
        matched = []
        missing = []
        raw_score = max(0, boost + 20 + max(0, preference_bonus // 3) + relevance_adjustment)
    else:
        raw_score = max(0, base_score + boost + preference_bonus + relevance_adjustment)

    reason_parts = []
    reason_parts.append(f"Base resume/keyword match: {base_score}")
    if boost:
        reason_parts.append(f"+{boost} Company preference ({boosted_company})")
    reason_parts.extend(score_reasons)
    reason_parts.extend(relevance_reasons)
    reason_parts.append(f"Raw score before normalization: {raw_score}")

    job["base_match_score"] = base_score
    job["company_boost"] = boost
    job["preference_bonus"] = preference_bonus
    job["role_relevance_adjustment"] = relevance_adjustment
    job["raw_score"] = raw_score
    job["boosted_company"] = boosted_company
    # final_score is normalized later across the whole result set so the best
    # job becomes 100 and all other jobs are scaled relative to it.
    job["final_score"] = raw_score
    job["score_explanation"] = " | ".join(reason_parts)
    job["work_mode"] = work_mode_from_text(job_text)
    job["bay_area_match"] = "Yes" if is_bay_area(job["location"], job["description"]) else "No"
    job["matched_keywords"] = ", ".join(matched[:15])
    job["missing_keywords"] = ", ".join(missing[:15])
    job["status"] = "Not applied"
    job["notes"] = ""
    return job
