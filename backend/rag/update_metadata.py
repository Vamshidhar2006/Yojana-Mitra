"""Update metadata for existing Yojana Mitra ChromaDB records."""

from pathlib import Path

import chromadb
import pandas as pd


# --------------------------------------------------
# Project paths
# --------------------------------------------------

BASE_DIR = Path(__file__).resolve().parents[2]

CSV_PATH = BASE_DIR / "data" / "csv" / "yojana_mitra_master.csv"
CHROMA_PATH = BASE_DIR / "data" / "chroma"

COLLECTION_NAME = "yojana_schemes"
BATCH_SIZE = 500


# --------------------------------------------------
# Metadata helpers
# --------------------------------------------------

METADATA_COLUMNS = [
    "scheme_id",
    "scheme_name",
    "state",
    "central_or_state",
    "category",
    "beneficiary_type",
    "occupation",
    "social_category",
    "gender",
    "min_age",
    "max_age",
    "income_limit",
    "disability_required",
    "bpl_required",
    "residence_requirement",
    "eligibility_verified",
    "data_quality_score",
    "official_source_url",
    "application_url",
]


def metadata_value(row, column):
    """Convert CSV values to strings and handle missing values."""
    value = row.get(column, "")

    if pd.isna(value):
        return ""

    return str(value).strip()


def build_metadata(row):
    """Build ChromaDB-compatible metadata from a CSV row."""
    return {
        column: metadata_value(row, column)
        for column in METADATA_COLUMNS
        if column in row.index
    }


# --------------------------------------------------
# Update existing metadata
# --------------------------------------------------

def update_metadata():
    if not CSV_PATH.is_file():
        raise FileNotFoundError(
            f"Master dataset not found: {CSV_PATH}"
        )

    df = pd.read_csv(CSV_PATH)

    required_columns = {"scheme_id", "scheme_name"}

    missing_columns = required_columns - set(df.columns)

    if missing_columns:
        raise ValueError(
            "The master dataset is missing required columns: "
            + ", ".join(sorted(missing_columns))
        )

    print("Total schemes in CSV:", len(df))

    df = df.copy()
    df["scheme_id"] = df["scheme_id"].fillna("").astype(str).str.strip()

    # Empty IDs cannot be matched safely to existing ChromaDB records.
    df = df[df["scheme_id"] != ""].copy()

    if df["scheme_id"].duplicated().any():
        duplicates = df.loc[
            df["scheme_id"].duplicated(keep=False),
            "scheme_id",
        ].unique()

        raise ValueError(
            "Duplicate scheme IDs found in CSV. "
            "Resolve them before updating metadata. Examples: "
            + ", ".join(duplicates[:10])
        )

    client = chromadb.PersistentClient(path=str(CHROMA_PATH))
    collection = client.get_collection(name=COLLECTION_NAME)

    print("Schemes currently in ChromaDB:", collection.count())

    # Read existing IDs without changing the collection.
    existing_ids = set()
    total_records = collection.count()

    for offset in range(0, total_records, BATCH_SIZE):
        batch = collection.get(
            limit=BATCH_SIZE,
            offset=offset,
            include=[],
        )
        existing_ids.update(str(item) for item in batch.get("ids", []))

    # Update only IDs already present in ChromaDB.
    matching_df = df[df["scheme_id"].isin(existing_ids)].copy()

    missing_ids = sorted(set(df["scheme_id"]) - existing_ids)

    if not matching_df.empty:
        ids = matching_df["scheme_id"].tolist()
        metadatas = [
            build_metadata(row)
            for _, row in matching_df.iterrows()
        ]

        for start in range(0, len(ids), BATCH_SIZE):
            end = min(start + BATCH_SIZE, len(ids))

            collection.update(
                ids=ids[start:end],
                metadatas=metadatas[start:end],
            )

            print(f"Updated metadata for {end}/{len(ids)} matching schemes")

    print("\nMetadata update finished.")
    print("CSV schemes with matching ChromaDB IDs:", len(matching_df))
    print("CSV schemes absent from ChromaDB:", len(missing_ids))
    print("Total schemes in ChromaDB:", collection.count())

    if missing_ids:
        print(
            "\nSome CSV scheme IDs do not exist in ChromaDB. "
            "They were not inserted or modified."
        )
        print("Example missing IDs:", ", ".join(missing_ids[:10]))


if __name__ == "__main__":
    update_metadata()