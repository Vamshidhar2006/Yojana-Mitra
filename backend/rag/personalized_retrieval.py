"""Personalized scheme retrieval for Yojana Mitra."""

import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parents[2]

if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

import chromadb
import numpy as np

from backend.rag.embeddings import create_embeddings
from backend.rag.eligibility import check_scheme, get_candidate_schemes
from backend.rag.data import load_master
from backend.rag.name_match import find_named_scheme_ids
from backend.rag.vocab import norm


# --------------------------------------------------
# ChromaDB setup
# --------------------------------------------------

CHROMA_PATH = BASE_DIR / "data" / "chroma"

client = chromadb.PersistentClient(path=str(CHROMA_PATH))
collection = client.get_collection(name="yojana_schemes")

df = load_master()

SCHEME_BY_ID = {
    str(row["scheme_id"]).strip(): row
    for row in df.to_dict("records")
    if row.get("scheme_id") is not None
}

FIRST_PASS = 300


# --------------------------------------------------
# Result helpers
# --------------------------------------------------

def _empty():
    """Return an empty result in the Chroma-compatible format."""
    return {
        "ids": [[]],
        "documents": [[]],
        "metadatas": [[]],
        "distances": [[]],
    }


def _query_all(query_embedding, fetch_n):
    """Query ChromaDB and return flat, consistently sized lists."""
    if fetch_n <= 0:
        return {
            "ids": [],
            "documents": [],
            "metadatas": [],
            "distances": [],
        }

    raw = collection.query(
        query_embeddings=[query_embedding],
        n_results=fetch_n,
        include=["documents", "metadatas", "distances"],
    )

    ids = (raw.get("ids") or [[]])[0]

    if not ids:
        return {
            "ids": [],
            "documents": [],
            "metadatas": [],
            "distances": [],
        }

    documents = (raw.get("documents") or [[]])[0] or []
    metadatas = (raw.get("metadatas") or [[]])[0] or []
    distances = (raw.get("distances") or [[]])[0] or []

    count = len(ids)

    return {
        "ids": [str(value) for value in ids],
        "documents": [
            documents[i] if i < len(documents) else ""
            for i in range(count)
        ],
        "metadatas": [
            metadatas[i] if i < len(metadatas) and metadatas[i] else {}
            for i in range(count)
        ],
        "distances": [
            distances[i] if i < len(distances) and distances[i] is not None
            else float("inf")
            for i in range(count)
        ],
    }


def _safe_text(value):
    """Convert missing values to empty text."""
    if value is None:
        return ""

    try:
        if bool(np.asarray(value).ndim == 0) and bool(
            __import__("pandas").isna(value)
        ):
            return ""
    except (TypeError, ValueError):
        pass

    return str(value).strip()


def _contains_keyword(text, keyword):
    """Match a complete normalized word or phrase, not a substring."""
    normalized_text = norm(_safe_text(text))
    normalized_keyword = norm(_safe_text(keyword))

    if not normalized_text or not normalized_keyword:
        return False

    padded_text = f" {normalized_text} "
    padded_keyword = f" {normalized_keyword} "

    return padded_keyword in padded_text


# --------------------------------------------------
# Query intent
# --------------------------------------------------

INTENT_GROUPS = {
    "scholarship": {
        "scholarship",
        "scholarships",
        "education",
        "student",
        "students",
        "tuition",
        "fees",
    },
    "pension": {
        "pension",
        "retirement",
        "old age",
        "widow",
    },
    "health": {
        "health",
        "healthcare",
        "medical",
        "hospital",
        "treatment",
    },
    "housing": {
        "housing",
        "house",
        "home",
        "shelter",
    },
    "agriculture": {
        "farmer",
        "farmers",
        "farming",
        "agriculture",
        "crop",
    },
    "employment": {
        "employment",
        "job",
        "jobs",
        "skill",
        "training",
        "unemployment",
    },
    "business": {
        "business",
        "enterprise",
        "entrepreneurship",
        "startup",
        "loan",
    },
}

CATEGORY_MAP = {
    "scholarship": {
        "education",
        "scholarship",
        "scholarships",
    },
    "pension": {"pension"},
    "health": {"health", "healthcare", "medical"},
    "housing": {"housing"},
    "agriculture": {"agriculture"},
    "employment": {"employment", "skill development"},
    "business": {
        "business",
        "enterprise",
        "entrepreneurship",
    },
}


def _intent_matches(query, metadata, document):
    """Calculate a transparent relevance score using word boundaries."""
    metadata = metadata or {}

    category = norm(_safe_text(metadata.get("category", "")))
    name = norm(_safe_text(metadata.get("scheme_name", "")))
    text = norm(_safe_text(document))

    requested_groups = {
        group
        for group, keywords in INTENT_GROUPS.items()
        if any(_contains_keyword(query, keyword) for keyword in keywords)
    }

    if not requested_groups:
        return 0

    score = 0

    for group in requested_groups:
        if category in CATEGORY_MAP.get(group, set()):
            score += 4

        if _contains_keyword(name, group):
            score += 3

        keywords = INTENT_GROUPS[group]

        if any(_contains_keyword(name, keyword) for keyword in keywords):
            score += 2

        if any(_contains_keyword(text, keyword) for keyword in keywords):
            score += 1

    return score


# --------------------------------------------------
# Specialized beneficiary restrictions
# --------------------------------------------------

def _restriction_penalty(user_profile, scheme):
    """
    Apply a ranking penalty for possible beneficiary mismatches.

    This heuristic does not establish legal ineligibility.
    Explicit eligibility contradictions are handled separately.
    """
    user_profile = user_profile or {}
    scheme = scheme or {}

    name = norm(_safe_text(scheme.get("scheme_name", "")))
    eligibility = norm(_safe_text(scheme.get("eligibility", "")))
    description = norm(_safe_text(scheme.get("description", "")))
    document = norm(_safe_text(scheme.get("document", "")))

    text = " ".join(
        part
        for part in (name, eligibility, description, document)
        if part
    )

    category = norm(_safe_text(user_profile.get("social_category", "")))
    penalties = 0

    category_restrictions = {
        "sc": (
            "scheduled caste",
            "scheduled castes",
            "sc students",
            "sc category",
        ),
        "st": (
            "scheduled tribe",
            "scheduled tribes",
            "st students",
            "st category",
            "pvtg",
        ),
        "obc": (
            "other backward class",
            "other backward classes",
            "obc students",
            "obc category",
        ),
        "ews": (
            "economically weaker section",
            "economically weaker sections",
            "ews students",
            "ews category",
        ),
    }

    aliases = {
        "general": "general",
        "gen": "general",
        "unreserved": "general",
        "sc": "sc",
        "scheduled caste": "sc",
        "scheduled castes": "sc",
        "st": "st",
        "scheduled tribe": "st",
        "scheduled tribes": "st",
        "obc": "obc",
        "other backward class": "obc",
        "other backward classes": "obc",
        "ews": "ews",
        "economically weaker section": "ews",
        "economically weaker sections": "ews",
    }

    user_category = aliases.get(category, category)

    if user_category in {"general", "sc", "st", "obc", "ews"}:
        for restricted_category, phrases in category_restrictions.items():
            if restricted_category == user_category:
                continue

            if any(_contains_keyword(text, phrase) for phrase in phrases):
                penalties += 8

    disability_phrases = (
        "persons with disabilities",
        "students with disabilities",
        "persons with disability",
        "differently abled",
        "divyang",
        "benchmark disabilities",
    )

    disability_value = norm(
        _safe_text(
            user_profile.get("disability")
            or user_profile.get("disability_status")
            or ""
        )
    )

    disability_yes = {
        "yes",
        "true",
        "1",
        "disabled",
        "person with disability",
        "person with disabilities",
    }

    if any(_contains_keyword(text, phrase) for phrase in disability_phrases):
        if disability_value not in disability_yes:
            penalties += 8

    north_east_phrases = (
        "north eastern region",
        "north east region",
        "north-eastern region",
        "north eastern states",
    )

    north_east_states = {
        "assam",
        "arunachal pradesh",
        "manipur",
        "meghalaya",
        "mizoram",
        "nagaland",
        "sikkim",
        "tripura",
    }

    user_state = norm(_safe_text(user_profile.get("state", "")))

    if (
        any(_contains_keyword(text, phrase) for phrase in north_east_phrases)
        and user_state not in north_east_states
    ):
        penalties += 8

    return penalties


# --------------------------------------------------
# Eligibility scoring
# --------------------------------------------------

def _eligibility_score(user_profile, scheme):
    """Score eligibility checks while preserving unknown results."""
    assessment = check_scheme(user_profile, scheme)
    checks = assessment["checks"]

    confirmed = sum(
        status == "eligible"
        for status in checks.values()
    )

    unknown = sum(
        status == "unknown"
        for status in checks.values()
    )

    return confirmed, -unknown, assessment


# --------------------------------------------------
# Personalized retrieval
# --------------------------------------------------

def personalized_search(user_profile, query, top_k=5):
    """
    Retrieve relevant schemes for a profile.

    A named scheme does not bypass an explicit eligibility conflict.
    """
    if top_k <= 0:
        return _empty()

    user_profile = user_profile or {}
    query = _safe_text(query)

    candidates = get_candidate_schemes(user_profile)

    candidate_ids = {
        str(candidate["scheme_id"]).strip()
        for candidate in candidates
        if candidate.get("scheme_id") is not None
    }

    named_ids = [
        str(scheme_id).strip()
        for scheme_id in find_named_scheme_ids(query, limit=2)
    ]

    # Named schemes must also pass candidate filtering.
    named_ids = [
        scheme_id
        for scheme_id in named_ids
        if scheme_id in candidate_ids
    ]

    if not candidate_ids:
        return _empty()

    query_embedding = np.asarray(
        create_embeddings([query])[0],
        dtype=float,
    ).tolist()

    total = collection.count()

    if total <= 0:
        return _empty()

    fetch_n = min(max(FIRST_PASS, top_k * 10), total)
    raw = _query_all(query_embedding, fetch_n)

    eligible_found = sum(
        scheme_id in candidate_ids
        for scheme_id in raw["ids"]
    )

    # Widen retrieval when too few eligible candidates are found.
    if eligible_found < top_k and fetch_n < total:
        raw = _query_all(query_embedding, total)

    rows = {}

    for i, scheme_id in enumerate(raw["ids"]):
        if scheme_id not in candidate_ids:
            continue

        scheme = SCHEME_BY_ID.get(scheme_id)

        if scheme is None:
            continue

        assessment = check_scheme(user_profile, scheme)

        if assessment["status"] == "not_eligible":
            continue

        checks = assessment["checks"]

        confirmed = sum(
            value == "eligible"
            for value in checks.values()
        )

        unknown = sum(
            value == "unknown"
            for value in checks.values()
        )

        metadata = raw["metadatas"][i] or {}
        document = raw["documents"][i] or ""
        distance = raw["distances"][i]

        intent = _intent_matches(query, metadata, document)

        penalty = _restriction_penalty(user_profile, scheme)

        rows[scheme_id] = {
            "ids": scheme_id,
            "documents": document,
            "metadatas": metadata,
            "distances": distance,
            "_confirmed": confirmed,
            "_unknown": unknown,
            "_intent": intent,
            "_penalty": penalty,
            "_assessment": assessment,
            "_named": scheme_id in named_ids,
        }

    # Retrieve explicitly named eligible schemes if semantic search
    # did not return them.
    missing_named = [
        scheme_id
        for scheme_id in named_ids
        if scheme_id not in rows
    ]

    if missing_named:
        pinned = collection.get(
            ids=missing_named,
            include=["documents", "metadatas"],
        )

        pinned_documents = pinned.get("documents") or []
        pinned_metadatas = pinned.get("metadatas") or []

        for i, raw_id in enumerate(pinned.get("ids", [])):
            scheme_id = str(raw_id).strip()
            scheme = SCHEME_BY_ID.get(scheme_id)

            if scheme is None:
                continue

            assessment = check_scheme(user_profile, scheme)

            if assessment["status"] == "not_eligible":
                continue

            checks = assessment["checks"]

            rows[scheme_id] = {
                "ids": scheme_id,
                "documents": (
                    pinned_documents[i]
                    if i < len(pinned_documents) and pinned_documents[i]
                    else ""
                ),
                "metadatas": (
                    pinned_metadatas[i] or {}
                    if i < len(pinned_metadatas)
                    else {}
                ),
                "distances": 0.0,
                "_confirmed": sum(
                    value == "eligible"
                    for value in checks.values()
                ),
                "_unknown": sum(
                    value == "unknown"
                    for value in checks.values()
                ),
                "_intent": 10,
                "_penalty": _restriction_penalty(user_profile, scheme),
                "_assessment": assessment,
                "_named": True,
            }

    ranked = sorted(
        rows.values(),
        key=lambda row: (
            not row["_named"],
            row["_penalty"],
            -row["_confirmed"],
            row["_unknown"],
            -row["_intent"],
            row["distances"],
        ),
    )

    ranked = ranked[:top_k]

    if not ranked:
        return _empty()

    output = {
        "ids": [],
        "documents": [],
        "metadatas": [],
        "distances": [],
    }

    for row in ranked:
        for field in output:
            output[field].append(row[field])

    return {
        field: [values]
        for field, values in output.items()
    }


# --------------------------------------------------
# Direct testing
# --------------------------------------------------

if __name__ == "__main__":
    user_profile = {
        "age": 21,
        "state": "Telangana",
        "occupation": "Student",
        "income": 300000,
        "gender": "Male",
        "social_category": "General",
    }

    queries = [
        "What scholarships are available for undergraduate B.Tech students in Telangana?",
        "What scholarships can a General category student apply for?",
        "What government schemes can help students with education fees?",
    ]

    for query in queries:
        results = personalized_search(
            user_profile,
            query,
            top_k=10,
        )

        print("\n" + "=" * 80)
        print("Query:", query)
        print("Retrieved schemes:", len(results["ids"][0]))

        for i, metadata in enumerate(results["metadatas"][0]):
            scheme_id = results["ids"][0][i]
            scheme = SCHEME_BY_ID.get(str(scheme_id), {})

            assessment = check_scheme(user_profile, scheme)

            print(
                f"\n{i + 1}. "
                f"{metadata.get('scheme_name', 'Unknown scheme')}"
            )
            print("State:", metadata.get("state", ""))
            print("Category:", metadata.get("category", ""))
            print("Eligibility:", assessment["status"])
            print("Checks:", assessment["checks"])