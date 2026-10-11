"""
Vocabulary helpers shared by Yojana Mitra's RAG pipeline.

The frontend profile form and scheme CSV may use different terms
for the same occupation or state.

Rules:
- Beneficiary types are not automatically treated as occupations.
- Only recognized occupation values are used for occupation matching.
- Unknown user occupations do not exclude schemes.
- Unknown scheme occupation values do not prove ineligibility.
- Missing or unrecognized state restrictions remain unknown.
"""

import math
import re


# ---------------------------------------------------------------------
# Text normalization
# ---------------------------------------------------------------------

def norm(value):
    """Normalize text for comparisons and alias lookup."""

    if value is None:
        return ""

    try:
        if isinstance(value, float) and math.isnan(value):
            return ""
    except (TypeError, ValueError):
        pass

    text = str(value).lower().replace("&", " and ")
    text = re.sub(r"[^a-z0-9₹]+", " ", text)

    return re.sub(r"\s+", " ", text).strip()


def split_multi(value):
    """
    Split a multi-value CSV cell.

    Examples:
        student;daily_wage
        Bihar, Telangana
        ["Bihar", "Telangana"]
        Individual | Family

    Supports common list wrappers and separators.
    """

    if value is None:
        return []

    try:
        if isinstance(value, float) and math.isnan(value):
            return []
    except (TypeError, ValueError):
        pass

    text = str(value).strip()

    if not text:
        return []

    # Remove common list wrappers and quote characters.
    text = re.sub(r"""[\[\](){}*"']""", "", text)

    # Split values separated by semicolons, commas, pipes, or slashes.
    parts = re.split(r"[;,|/]", text)

    return [
        part.strip()
        for part in parts
        if part.strip()
    ]


# ---------------------------------------------------------------------
# Occupation
# ---------------------------------------------------------------------

CANONICAL_OCCUPATIONS = (
    "student",
    "farmer",
    "self_employed",
    "salaried",
    "daily_wage",
    "unemployed",
)


# Keys are normalized through norm().
OCCUPATION_ALIASES = {
    # Student
    "student": "student",
    "students": "student",
    "school student": "student",
    "college student": "student",
    "scholar": "student",

    # Farmer
    "farmer": "farmer",
    "farmers": "farmer",
    "agriculturist": "farmer",
    "cultivator": "farmer",
    "agricultural": "farmer",

    # Self-employed / business
    "self employed": "self_employed",
    "selfemployed": "self_employed",
    "business": "self_employed",
    "businessman": "self_employed",
    "businesswoman": "self_employed",
    "business owner": "self_employed",
    "entrepreneur": "self_employed",
    "entrepreneurs": "self_employed",
    "artisan": "self_employed",
    "artisans": "self_employed",
    "shopkeeper": "self_employed",
    "trader": "self_employed",

    # Salaried
    "salaried": "salaried",
    "government employee": "salaried",
    "government employees": "salaried",
    "govt employee": "salaried",
    "govt employees": "salaried",
    "private employee": "salaried",
    "private employees": "salaried",
    "employee": "salaried",
    "employees": "salaried",
    "teacher": "salaried",
    "teachers": "salaried",

    # Daily wage
    "daily wage": "daily_wage",
    "daily wages": "daily_wage",
    "daily wager": "daily_wage",
    "wage worker": "daily_wage",
    "wage workers": "daily_wage",
    "labourer": "daily_wage",
    "labourers": "daily_wage",
    "laborer": "daily_wage",
    "laborers": "daily_wage",
    "labour": "daily_wage",
    "worker": "daily_wage",
    "workers": "daily_wage",

    # Unemployed
    "unemployed": "unemployed",
    "jobless": "unemployed",
    "job seeker": "unemployed",
    "job seekers": "unemployed",
}


def canonical_user_occupation(value):
    """
    Map a user-facing occupation to a canonical occupation.

    Returns None for unknown or unsupported occupations.
    Unknown occupations must not be used to exclude schemes.
    """

    text = norm(value)

    if not text:
        return None

    return OCCUPATION_ALIASES.get(text)


def find_occupation_in_text(text):
    """
    Find a recognized occupation in free text.

    The earliest mention wins. If aliases start at the same position,
    the longest alias wins.
    """

    normalized_text = norm(text)

    if not normalized_text:
        return None

    best = None

    for alias, canonical in OCCUPATION_ALIASES.items():
        normalized_alias = norm(alias)

        match = re.search(
            rf"\b{re.escape(normalized_alias)}\b",
            normalized_text,
        )

        if not match:
            continue

        key = (match.start(), -len(normalized_alias))

        if best is None or key < best[0]:
            best = (key, canonical)

    return best[1] if best else None


def scheme_occupations(value):
    """
    Return recognized occupations from a scheme CSV cell.

    Beneficiary types such as Individual, Family, NGO and Business
    Entity are ignored unless explicitly mapped as occupations.
    """

    found = set()

    for piece in split_multi(value):
        normalized_piece = norm(piece)
        canonical = OCCUPATION_ALIASES.get(normalized_piece)

        if canonical:
            found.add(canonical)

    return found


def occupation_status(user_occupation, scheme_occupation_cell):
    """
    Return 'eligible', 'not_eligible', or 'unknown'.

    A mismatch is reported only when both the user's occupation and
    the scheme's allowed occupations are explicitly recognized.
    """

    user = canonical_user_occupation(user_occupation)

    if user is None:
        return "unknown"

    allowed = scheme_occupations(scheme_occupation_cell)

    if not allowed:
        return "unknown"

    if user in allowed:
        return "eligible"

    return "not_eligible"


# ---------------------------------------------------------------------
# State
# ---------------------------------------------------------------------

UNRESTRICTED_STATES = {
    "all india",
    "india",
    "all",
    "all states",
    "national",
    "nationwide",
    "pan india",
}


# Alias keys and values are normalized consistently.
STATE_ALIASES = {
    "orissa": "odisha",
    "pondicherry": "puducherry",
    "new delhi": "delhi",
    "nct of delhi": "delhi",
    "uttaranchal": "uttarakhand",
}


def canonical_state(value):
    """Normalize a state name and apply known aliases."""

    text = norm(value)

    if not text:
        return ""

    return STATE_ALIASES.get(text, text)


def scheme_states(value):
    """Return normalized state names from a scheme CSV cell."""

    states = set()

    for piece in split_multi(value):
        state = canonical_state(piece)

        if state:
            states.add(state)

    return states


def state_status(user_state, scheme_state_cell):
    """
    Return 'eligible', 'not_eligible', or 'unknown'.

    Nationwide schemes are eligible for any specified state.
    Missing or unrecognized restrictions remain unknown.
    """

    user_state = canonical_state(user_state)
    allowed_states = scheme_states(scheme_state_cell)

    if not user_state or not allowed_states:
        return "unknown"

    if allowed_states & {
        canonical_state(state) for state in UNRESTRICTED_STATES
    }:
        return "eligible"

    if user_state in allowed_states:
        return "eligible"

    return "not_eligible"


# ---------------------------------------------------------------------
# Public helpers
# ---------------------------------------------------------------------

__all__ = [
    "norm",
    "split_multi",
    "CANONICAL_OCCUPATIONS",
    "OCCUPATION_ALIASES",
    "canonical_user_occupation",
    "find_occupation_in_text",
    "scheme_occupations",
    "occupation_status",
    "UNRESTRICTED_STATES",
    "STATE_ALIASES",
    "canonical_state",
    "scheme_states",
    "state_status",
]