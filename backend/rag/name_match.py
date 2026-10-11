"""Match scheme names and common aliases against the master CSV."""

import difflib
import re
from functools import lru_cache

from backend.rag.data import load_master
from backend.rag.vocab import norm


GENERIC = frozenset({
    "yojana", "yojna", "scheme", "schemes", "programme", "program",
    "mission", "abhiyan", "the", "of", "for", "and", "in", "to", "a",
    "an", "under", "by", "with", "from", "on", "benefits",
})


ALIASES = {
    "pm kisan": "PM-KISAN Samman Nidhi",
    "pmkisan": "PM-KISAN Samman Nidhi",
    "pm kisan nidhi": "PM-KISAN Samman Nidhi",
    "kisan samman nidhi": "PM-KISAN Samman Nidhi",

    "pm kisan maandhan": "Pradhan Mantri Kisan Maandhan Yojana",
    "pm kisan maan dhan": "Pradhan Mantri Kisan Maandhan Yojana",
    "pm kisan maan-dhan": "Pradhan Mantri Kisan Maandhan Yojana",
    "kisan maandhan": "Pradhan Mantri Kisan Maandhan Yojana",
    "kisan maan dhan": "Pradhan Mantri Kisan Maandhan Yojana",

    "pmay g": "Pradhan Mantri Awas Yojana - Gramin",
    "pmayg": "Pradhan Mantri Awas Yojana - Gramin",

    "pm jay": "Ayushman Bharat PM-JAY",
    "pmjay": "Ayushman Bharat PM-JAY",

    "kcc": "Kisan Credit Card",
}


def _prep(text):
    """Normalize text and common scheme-name spelling variations."""

    text = norm(text)

    text = re.sub(r"\bpradhan mantri\b", "pm", text)
    text = re.sub(
        r"\b(chief minister|mukhya mantri|mukhyamantri)\b",
        "cm",
        text,
    )

    text = re.sub(r"\bmaan\s+dhan\b", "maandhan", text)

    return re.sub(r"\s+", " ", text).strip()


def _tokens(text):
    """Return normalized tokens without generic words."""

    return [
        token
        for token in _prep(text).split()
        if token not in GENERIC
    ]


def _compact(text):
    """Create a comparison key without spaces or punctuation."""

    return "".join(_tokens(text))


@lru_cache(maxsize=1)
def _index():
    """Index scheme names from the master CSV."""

    master = load_master()
    required = {"scheme_id", "scheme_name"}

    if not required.issubset(master.columns):
        missing = sorted(required - set(master.columns))
        raise ValueError(
            f"Master CSV is missing required columns: {missing}"
        )

    entries = []

    for scheme_id, name in zip(
        master["scheme_id"].astype(str),
        master["scheme_name"].fillna("").astype(str),
    ):
        if not name.strip():
            continue

        tokens = tuple(_tokens(name))

        if not tokens:
            continue

        entries.append({
            "scheme_id": scheme_id,
            "scheme_name": name,
            "prep": _prep(name),
            "tokens": tokens,
            "key": "".join(tokens),
        })

    return entries


def _contains_sequence(haystack, needle):
    """Check whether a sequence of tokens occurs in another sequence."""

    if not needle or len(needle) > len(haystack):
        return False

    return any(
        haystack[i:i + len(needle)] == needle
        for i in range(len(haystack) - len(needle) + 1)
    )


def _resolve_official_name(official_name):
    """Resolve an alias only if the scheme exists in the CSV."""

    target_key = _compact(official_name)

    if not target_key:
        return []

    return [
        entry
        for entry in _index()
        if entry["key"] == target_key
    ]


def find_scheme_matches(query):
    """Return exact named matches, longest and most specific first."""

    query_prep = _prep(query)
    query_tokens = query_prep.split()

    query_no_generic = [
        token
        for token in query_tokens
        if token not in GENERIC
    ]

    query_compact = "".join(query_no_generic)

    if not query_compact:
        return []

    hits = {}

    # Match official scheme names.
    for entry in _index():
        key = entry["key"]

        if len(key) >= 8:
            matched = key in query_compact
        else:
            matched = _contains_sequence(
                query_no_generic,
                list(entry["tokens"]),
            )

        if matched:
            hits[entry["scheme_id"]] = (
                len(key),
                "name",
                entry,
            )

    # Match aliases using the same normalization as scheme names.
    for alias, official_name in ALIASES.items():
        alias_tokens = _tokens(alias)

        if not _contains_sequence(query_no_generic, alias_tokens):
            continue

        for entry in _resolve_official_name(official_name):
            length = len(_compact(alias))
            current = hits.get(entry["scheme_id"])

            if current is None or length > current[0]:
                hits[entry["scheme_id"]] = (
                    length,
                    "alias",
                    entry,
                )

    ranked = sorted(
        hits.values(),
        key=lambda item: (
            -item[0],
            item[2]["scheme_name"].lower(),
        ),
    )

    return [
        {
            "scheme_id": entry["scheme_id"],
            "scheme_name": entry["scheme_name"],
            "match": kind,
            "length": length,
        }
        for length, kind, entry in ranked
    ]


def find_best_scheme_row(query, master=None):
    """Return the master CSV row for the best named match."""

    matches = find_scheme_matches(query)

    if not matches:
        return None

    if master is None:
        master = load_master()

    scheme_id = str(matches[0]["scheme_id"])

    rows = master[
        master["scheme_id"].astype(str) == scheme_id
    ]

    if rows.empty:
        return None

    return rows.iloc[0]


def find_named_scheme_ids(query, limit=2):
    """Return IDs of the best named matches."""

    if limit <= 0:
        return []

    return [
        match["scheme_id"]
        for match in find_scheme_matches(query)[:limit]
    ]


@lru_cache(maxsize=1)
def _token_index():
    """Build an inverted index for suggestion generation."""

    inverted = {}

    for position, entry in enumerate(_index()):
        for token in set(entry["tokens"]):
            inverted.setdefault(token, set()).add(position)

    return inverted


def suggest_similar(phrase, limit=3):
    """Suggest possible scheme names; suggestions are not exact matches."""

    if limit <= 0:
        return []

    phrase_tokens = _tokens(phrase)

    if not phrase_tokens:
        return []

    inverted = _token_index()
    vocabulary = list(inverted)
    scores = {}

    for token in set(phrase_tokens):
        close_matches = difflib.get_close_matches(
            token,
            vocabulary,
            n=3,
            cutoff=0.8,
        )

        for similar in close_matches:
            positions = inverted[similar]
            weight = 1.0 / len(positions)

            for position in positions:
                scores[position] = scores.get(position, 0.0) + weight

    if not scores:
        return []

    entries = _index()

    ranked = sorted(
        scores.items(),
        key=lambda item: (
            -item[1],
            len(entries[item[0]]["tokens"]),
        ),
    )

    names = []

    for position, _score in ranked:
        name = entries[position]["scheme_name"]

        if name not in names:
            names.append(name)

        if len(names) >= limit:
            break

    return names