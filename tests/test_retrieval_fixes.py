
"""Regression tests for Yojana Mitra vocabulary, eligibility and retrieval.

Run from the repository root:
    python tests/test_retrieval_fixes.py

The retrieval tests use a fake Chroma collection.
"""

import importlib
import sys
import types
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]

if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


BASE_PROFILE = {
    "age": 21,
    "state": "Telangana",
    "income": 300000,
    "gender": "Male",
    "social_category": "General",
}

FRONTEND_OCCUPATIONS = [
    "Student",
    "Farmer",
    "Self Employed",
    "Government Employee",
    "Private Employee",
    "Business",
    "Unemployed",
    "Homemaker",
    "Retired",
    "Other",
]


# ----------------------------------------------------------------------
# Vocabulary
# ----------------------------------------------------------------------

def test_frontend_occupations_map_to_csv_vocabulary():
    from backend.rag.vocab import canonical_user_occupation as canonical

    assert canonical("Student") == "student"
    assert canonical("Farmer") == "farmer"
    assert canonical("Self Employed") == "self_employed"
    assert canonical("Government Employee") == "salaried"
    assert canonical("Private Employee") == "salaried"
    assert canonical("Business") == "self_employed"
    assert canonical("Unemployed") == "unemployed"

    for label in ("Homemaker", "Retired", "Other", "", None):
        assert canonical(label) is None


def test_beneficiary_types_are_not_occupations():
    from backend.rag.vocab import occupation_status

    beneficiary_types = (
        "Individual",
        "Family",
        "Business Entity",
        "NGO",
        "Individual, Family",
        "Registered Societies",
        None,
    )

    for cell in beneficiary_types:
        assert occupation_status("Student", cell) == "unknown", cell

    assert occupation_status("Student", "student;daily_wage") == "eligible"
    assert occupation_status("Self Employed", "self_employed") == "eligible"
    assert occupation_status("Farmer", "student") == "not_eligible"


def test_free_text_occupation_detection():
    from backend.rag.vocab import find_occupation_in_text

    assert find_occupation_in_text("I am a student") == "student"
    assert (
        find_occupation_in_text("I am a self-employed trader")
        == "self_employed"
    )
    assert (
        find_occupation_in_text("I work as a daily wage labourer")
        == "daily_wage"
    )


def test_state_normalization():
    from backend.rag.vocab import canonical_state, state_status

    assert canonical_state("Orissa") == "odisha"
    assert canonical_state("Puducherry") == "puducherry"
    assert state_status("Telangana", "All India") == "eligible"
    assert state_status("Telangana", "Kerala") == "not_eligible"


# ----------------------------------------------------------------------
# Eligibility filtering
# ----------------------------------------------------------------------

def test_every_frontend_occupation_keeps_a_reasonable_candidate_pool():
    from backend.rag import eligibility

    for occupation in FRONTEND_OCCUPATIONS:
        candidates = eligibility.get_candidate_schemes(
            dict(BASE_PROFILE, occupation=occupation)
        )

        assert len(candidates) > 200, (
            occupation,
            len(candidates),
        )


def test_individual_schemes_survive_for_students():
    from backend.rag import eligibility

    candidates = eligibility.get_candidate_schemes(
        dict(BASE_PROFILE, occupation="Student")
    )

    names = {
        candidate.get("scheme_name")
        for candidate in candidates
    }

    # The occupation value "Individual" must not automatically
    # exclude this scheme for students.
    assert "Aam Aadmi Bima Yojana" in names


def test_real_mismatches_are_still_excluded():
    from backend.rag import eligibility

    # A female-only scheme must not be treated as eligible for a male user.
    result = eligibility.check_scheme(
        dict(BASE_PROFILE, occupation="Student"),
        {"gender": "female", "state": "All India"},
    )

    assert result["checks"]["gender"] == "not_eligible"
    assert result.get("status", result.get("overall")) == "not_eligible"

    # A scheme restricted to Kerala must not be treated as eligible
    # for a user whose state is Telangana.
    result = eligibility.check_scheme(
        dict(BASE_PROFILE, occupation="Student"),
        {"state": "Kerala"},
    )

    assert result["checks"]["state"] == "not_eligible"
    assert result.get("status", result.get("overall")) == "not_eligible"

    # An unrecognized gender should remain unknown rather than being
    # incorrectly treated as a confirmed mismatch.
    result = eligibility.check_scheme(
        dict(BASE_PROFILE, gender="Other"),
        {"gender": "female"},
    )

    assert result["checks"]["gender"] == "unknown"


# ----------------------------------------------------------------------
# Scheme-name matching
# ----------------------------------------------------------------------

def test_named_scheme_matching():
    from backend.rag.name_match import find_scheme_matches

    def best(query):
        matches = find_scheme_matches(query)
        return matches[0]["scheme_name"] if matches else None

    assert best("Tell me about PM-KISAN") == "PM-KISAN Samman Nidhi"

    assert (
        best("Tell me about PMAY-G")
        == "Pradhan Mantri Awas Yojana - Gramin"
    )

    assert (
        best("Tell me about PM Kisan Maandhan")
        == "Pradhan Mantri Kisan Maandhan Yojana"
    )

    assert (
        best("benefits of PM Kisan Maan-Dhan Yojana")
        == "Pradhan Mantri Kisan Maandhan Yojana"
    )

    assert (
        best("documents for Kisan Credit Card (Pashupalan)")
        == "Kisan Credit Card (Pashupalan)"
    )

    assert best("documents for Kisan Credit Card") == "Kisan Credit Card"

    # Generic questions must not be mistaken for exact scheme names.
    for query in (
        "What is the best scheme for farmers?",
        "schemes for women in Karnataka",
        "scholarships for students",
    ):
        assert best(query) is None, query


def test_did_you_mean_suggestions():
    from backend.rag.name_match import suggest_similar

    assert "Rythu Bima Scheme" in suggest_similar("Rythu Bandhu")


# ----------------------------------------------------------------------
# Current RAG architecture
# ----------------------------------------------------------------------

def test_gemini_module_can_be_imported():
    module = importlib.import_module("api.gemini_llm")
    assert module is not None


def test_rag_pipeline_module_can_be_imported():
    module = importlib.import_module("backend.rag.rag_pipeline")
    assert module is not None


# ----------------------------------------------------------------------
# Fake Chroma collection
# ----------------------------------------------------------------------

class FakeCollection:
    """Mimics the Chroma methods used by personalized retrieval."""

    def __init__(self, n=1000):
        self.ids = [f"id{i}" for i in range(n)]
        self.query_sizes = []

    def count(self):
        return len(self.ids)

    def query(
        self,
        query_embeddings,
        n_results,
        include=None,
        where=None,
    ):
        assert where is None, (
            "must not send a giant $in filter to Chroma"
        )

        self.query_sizes.append(n_results)

        ids = self.ids[:n_results]

        return {
            "ids": [ids],
            "documents": [[f"doc {scheme_id}" for scheme_id in ids]],
            "metadatas": [
                [{"scheme_name": f"name {scheme_id}"} for scheme_id in ids]
            ],
            "distances": [
                [float(index) for index in range(len(ids))]
            ],
        }

    def get(self, ids, include=None):
        selected = [
            str(scheme_id)
            for scheme_id in ids
            if str(scheme_id) in self.ids
        ]

        return {
            "ids": selected,
            "documents": [
                f"doc {scheme_id}" for scheme_id in selected
            ],
            "metadatas": [
                {"scheme_name": f"name {scheme_id}"}
                for scheme_id in selected
            ],
        }


def _load_personalized_retrieval(fake, candidate_ids, named_ids):
    """Load retrieval with mocked Chroma and embeddings."""

    chromadb = types.ModuleType("chromadb")
    chromadb.PersistentClient = lambda path: types.SimpleNamespace(
        get_collection=lambda name: fake
    )

    embeddings = types.ModuleType("backend.rag.embeddings")
    embeddings.create_embeddings = lambda texts: [
        [0.0] * 4 for _ in texts
    ]

    sys.modules["chromadb"] = chromadb
    sys.modules["backend.rag.embeddings"] = embeddings

    sys.modules.pop("backend.rag.personalized_retrieval", None)

    module = importlib.import_module(
        "backend.rag.personalized_retrieval"
    )

    module.get_candidate_schemes = lambda profile: [
        {"scheme_id": scheme_id}
        for scheme_id in candidate_ids
    ]

    module.find_named_scheme_ids = lambda query, limit=2: list(named_ids)

    return module


# ----------------------------------------------------------------------
# Retrieval tests
# ----------------------------------------------------------------------

def test_retrieval_filters_after_vector_search():
    fake = FakeCollection(1000)

    # Only every tenth scheme is allowed for this profile.
    allowed = [
        f"id{i}" for i in range(0, 1000, 10)
    ]

    module = _load_personalized_retrieval(fake, allowed, [])

    result = module.personalized_search(
        {},
        "any question",
        top_k=5,
    )

    assert result["ids"][0] == [
        "id0",
        "id10",
        "id20",
        "id30",
        "id40",
    ]

    assert len(result["documents"][0]) == 5
    assert fake.query_sizes == [300]


def test_retrieval_widens_when_profile_is_narrow():
    fake = FakeCollection(1000)

    # The allowed IDs are outside the first 300 vector results.
    allowed = [
        f"id{i}" for i in (800, 810, 820, 830, 840, 850)
    ]

    module = _load_personalized_retrieval(fake, allowed, [])

    result = module.personalized_search(
        {},
        "any question",
        top_k=3,
    )

    assert result["ids"][0] == [
        "id800",
        "id810",
        "id820",
    ]

    assert fake.query_sizes == [300, 1000]


def test_named_scheme_cannot_bypass_profile_filtering():
    fake = FakeCollection(1000)

    allowed = [
        f"id{i}" for i in range(0, 1000, 10)
    ]

    # id777 is a named match, but is not in the allowed candidate set.
    module = _load_personalized_retrieval(
        fake,
        allowed,
        ["id777"],
    )

    result = module.personalized_search(
        {},
        "tell me about X",
        top_k=3,
    )

    assert "id777" not in result["ids"][0]
    assert result["ids"][0] == ["id0", "id10", "id20"]
    assert len(result["ids"][0]) == 3


def test_empty_candidates_returns_empty_structure():
    fake = FakeCollection(10)

    module = _load_personalized_retrieval(
        fake,
        [],
        [],
    )

    result = module.personalized_search(
        {},
        "q",
        top_k=3,
    )

    assert result["ids"] == [[]]
    assert result["documents"] == [[]]
    assert result["metadatas"] == [[]]
    assert result["distances"] == [[]]


# ----------------------------------------------------------------------
# Test runner
# ----------------------------------------------------------------------

if __name__ == "__main__":
    failures = 0
    total = 0

    for name, function in sorted(globals().items()):
        if not name.startswith("test_") or not callable(function):
            continue

        total += 1

        try:
            function()
            print("PASS", name)

        except Exception as exc:
            failures += 1
            print("FAIL", name, "->", repr(exc))

    print(f"\nTotal: {total} | Passed: {total - failures} | Failed: {failures}")

    sys.exit(1 if failures else 0)
