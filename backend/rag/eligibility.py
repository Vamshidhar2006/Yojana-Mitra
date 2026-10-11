
"""
Eligibility checking for Yojana Mitra.

Rules:
- Exclude a scheme only when the available data establishes a mismatch.
- Missing or ambiguous eligibility information is "unknown".
- Beneficiary types must not be confused with occupations.
- Eligibility decisions are separate from semantic relevance ranking.
"""

from functools import lru_cache

from backend.rag.data import load_master
from backend.rag.vocab import (
    norm,
    split_multi,
    canonical_state,
    canonical_user_occupation,
    occupation_status,
    state_status,
)


# ---------------------------------------------------------------------
# General helpers
# ---------------------------------------------------------------------

def clean(value):
    """Convert a value to normalized text."""
    return norm(value)


def split_values(value):
    """Split a multi-value field into normalized, non-empty values."""
    return [
        clean(item)
        for item in split_multi(value)
        if clean(item)
    ]


def _number(value):
    """Parse a numeric value, returning None when it is unavailable."""
    if value is None:
        return None

    try:
        text = str(value).strip()
        if not text:
            return None

        text = text.replace(",", "").replace("₹", "").replace("Rs.", "")
        text = text.replace("rs.", "").strip()

        result = float(text)

        if result != result or result in (float("inf"), float("-inf")):
            return None

        return result

    except (TypeError, ValueError):
        return None


def _first_value(profile, *keys):
    """Return the first populated value from a profile dictionary."""
    for key in keys:
        value = profile.get(key)

        if value is not None and str(value).strip():
            return value

    return None


def _find_column(df, *names):
    """Find a dataset column using case-insensitive normalized names."""
    lookup = {
        clean(column).replace(" ", "_"): column
        for column in df.columns
    }

    for name in names:
        key = clean(name).replace(" ", "_")

        if key in lookup:
            return lookup[key]

    return None


# ---------------------------------------------------------------------
# Age
# ---------------------------------------------------------------------

def check_age(user_age, scheme_min_age=None, scheme_max_age=None):
    """Return eligible, not_eligible, or unknown for age."""
    age = _number(user_age)
    minimum = _number(scheme_min_age)
    maximum = _number(scheme_max_age)

    if age is None:
        return "unknown"

    if minimum is not None and age < minimum:
        return "not_eligible"

    if maximum is not None and age > maximum:
        return "not_eligible"

    if minimum is None and maximum is None:
        return "unknown"

    return "eligible"


# ---------------------------------------------------------------------
# Income
# ---------------------------------------------------------------------

def check_income(user_income, scheme_max_income=None, scheme_min_income=None):
    """Check income limits when numeric thresholds are available."""
    income = _number(user_income)
    minimum = _number(scheme_min_income)
    maximum = _number(scheme_max_income)

    if income is None:
        return "unknown"

    if minimum is not None and income < minimum:
        return "not_eligible"

    if maximum is not None and income > maximum:
        return "not_eligible"

    if minimum is None and maximum is None:
        return "unknown"

    return "eligible"


# ---------------------------------------------------------------------
# Social category
# ---------------------------------------------------------------------

_CATEGORY_ALIASES = {
    "general": "general",
    "gen": "general",
    "unreserved": "general",
    "open": "general",
    "sc": "sc",
    "scheduled caste": "sc",
    "st": "st",
    "scheduled tribe": "st",
    "obc": "obc",
    "other backward classes": "obc",
    "other backward class": "obc",
    "ews": "ews",
    "economically weaker section": "ews",
}


def _canonical_category(value):
    text = clean(value)

    if not text:
        return None

    return _CATEGORY_ALIASES.get(text)


def check_category(
    user_value,
    scheme_value=None,
    scheme_name="",
    eligibility_text="",
):
    """
    Check category only when the scheme explicitly identifies a
    recognized category restriction.

    Scheme names and eligibility text are fallback evidence when
    structured category metadata is missing.
    """
    user_category = _canonical_category(user_value)

    if user_category is None:
        return "unknown"

    scheme_category = _canonical_category(scheme_value)

    if scheme_category is not None:
        return (
            "eligible"
            if user_category == scheme_category
            else "not_eligible"
        )

    # Fall back only to clear, explicit category-specific wording.
    text = clean(f"{scheme_name} {eligibility_text}")

    explicit_categories = {
        "sc": [
            "scheduled caste",
            "scheduled castes",
            "sc students",
        ],
        "st": [
            "scheduled tribe",
            "scheduled tribes",
            "st students",
        ],
        "obc": [
            "other backward class",
            "other backward classes",
            "obc students",
        ],
        "ews": [
            "economically weaker section",
            "ews students",
        ],
    }

    for category, phrases in explicit_categories.items():
        if any(phrase in text for phrase in phrases):
            return (
                "eligible"
                if user_category == category
                else "not_eligible"
            )

    return "unknown"


# ---------------------------------------------------------------------
# Gender
# ---------------------------------------------------------------------

def _canonical_gender(value):
    text = clean(value)

    aliases = {
        "male": "male",
        "man": "male",
        "men": "male",
        "female": "female",
        "woman": "female",
        "women": "female",
        "transgender": "transgender",
        "third gender": "transgender",
    }

    return aliases.get(text)


def check_gender(user_gender, scheme_gender=None):
    """Check gender restrictions when explicitly specified."""
    user = _canonical_gender(user_gender)

    if user is None:
        return "unknown"

    text = clean(scheme_gender)

    if not text or text in {"all", "any", "all genders", "both"}:
        return "unknown" if not text else "eligible"

    scheme = _canonical_gender(scheme_gender)

    if scheme is None:
        # A restriction mentioning only one clearly recognized gender
        # may be checked. Ambiguous text remains unknown.
        for gender in ("male", "female", "transgender"):
            if gender in text.split():
                scheme = gender
                break

    if scheme is None:
        return "unknown"

    return "eligible" if user == scheme else "not_eligible"


# ---------------------------------------------------------------------
# Occupation and state
# ---------------------------------------------------------------------

def check_occupation(user_occupation, scheme_occupation):
    """Use the shared vocabulary rules for occupation matching."""
    return occupation_status(user_occupation, scheme_occupation)


def check_state(user_state, scheme_state):
    """Use the shared vocabulary rules for state matching."""
    return state_status(user_state, scheme_state)


# ---------------------------------------------------------------------
# Scheme eligibility
# ---------------------------------------------------------------------

def check_scheme(profile, scheme):
    """
    Evaluate a profile against one scheme dictionary.

    Returns a dictionary containing individual checks and an overall
    status: eligible, not_eligible, or unknown.
    """
    profile = profile or {}
    scheme = scheme or {}

    scheme_name = _first_value(
        scheme,
        "scheme_name",
        "name",
        "title",
    ) or ""

    eligibility_text = _first_value(
        scheme,
        "eligibility",
        "eligibility_criteria",
        "scheme_description",
        "description",
    ) or ""

    min_age = _first_value(
        scheme,
        "min_age",
        "minimum_age",
        "age_min",
    )

    max_age = _first_value(
        scheme,
        "max_age",
        "maximum_age",
        "age_max",
    )

    min_income = _first_value(
        scheme,
        "min_income",
        "minimum_income",
        "income_min",
    )

    max_income = _first_value(
        scheme,
        "max_income",
        "maximum_income",
        "income_max",
    )

    occupation = _first_value(
        scheme,
        "occupation",
        "occupation_type",
        "target_occupation",
    )

    state = _first_value(
        scheme,
        "state",
        "states",
        "state_name",
    )

    category = _first_value(
        scheme,
        "social_category",
        "category",
        "caste_category",
    )

    gender = _first_value(
        scheme,
        "gender",
        "target_gender",
    )

    checks = {
        "age": check_age(
            profile.get("age"),
            min_age,
            max_age,
        ),
        "income": check_income(
            profile.get("income"),
            max_income,
            min_income,
        ),
        "state": check_state(
            profile.get("state"),
            state,
        ),
        "occupation": check_occupation(
            profile.get("occupation"),
            occupation,
        ),
        "gender": check_gender(
            profile.get("gender"),
            gender,
        ),
        "social_category": check_category(
            profile.get("social_category"),
            category,
            scheme_name=scheme_name,
            eligibility_text=eligibility_text,
        ),
    }

    if "not_eligible" in checks.values():
        overall = "not_eligible"
    elif all(value == "eligible" for value in checks.values()):
        overall = "eligible"
    else:
        overall = "unknown"

    
    return {
    "scheme_name": scheme_name,
    "checks": checks,
    "overall": overall,
    "status": overall,
    
}


# ---------------------------------------------------------------------
# Candidate scheme retrieval
# ---------------------------------------------------------------------

@lru_cache(maxsize=1)
def _scheme_records():
    """Cache the master dataset as dictionaries for eligibility checks."""
    df = load_master()
    return df.fillna("").to_dict(orient="records")


def get_candidate_schemes(profile):
    """
    Return schemes without confirmed eligibility contradictions.

    Unknown criteria do not automatically exclude a scheme. This
    function does not rank schemes by semantic relevance; retrieval
    ranking is handled separately.
    """
    profile = profile or {}
    candidates = []

    for scheme in _scheme_records():
        result = check_scheme(profile, scheme)

        if result["overall"] == "not_eligible":
            continue

        candidates.append(scheme)

    return candidates


def clear_eligibility_cache():
    """Clear cached scheme records after an intentional dataset update."""
    _scheme_records.cache_clear()
    load_master.cache_clear()
