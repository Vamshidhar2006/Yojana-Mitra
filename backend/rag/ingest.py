"""Safely ingest the Yojana Mitra master dataset into ChromaDB."""

from pathlib import Path
import sys

import chromadb
import pandas as pd

BASE_DIR = Path(__file__).resolve().parents[2]

if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from backend.rag.embeddings import create_embeddings


# --------------------------------------------------
# Configuration
# --------------------------------------------------

CSV_PATH = BASE_DIR / "data" / "csv" / "yojana_mitra_master.csv"
CHROMA_PATH = BASE_DIR / "data" / "chroma"

COLLECTION_NAME = "yojana_schemes"
BATCH_SIZE = 100


# --------------------------------------------------
# Load and validate dataset
# --------------------------------------------------

def load_dataset():
    if not CSV_PATH.is_file():
        raise FileNotFoundError(
            f"Scheme dataset not found: {CSV_PATH}"
        )

    df = pd.read_csv(CSV_PATH)

    required_columns = {
        "scheme_id",
        "scheme_name",
        "document",
    }

    missing = required_columns - set(df.columns)

    if missing:
        raise ValueError(
            f"CSV is missing required columns: {sorted(missing)}"
        )

    df = df.copy()

    df["scheme_id"] = (
        df["scheme_id"].fillna("").astype(str).str.strip()
    )

    df["scheme_name"] = (
        df["scheme_name"].fillna("").astype(str).str.strip()
    )

    df["document"] = (
        df["document"].fillna("").astype(str).str.strip()
    )

    df = df[
        (df["scheme_id"] != "")
        & (df["scheme_name"] != "")
        & (df["document"] != "")
    ].copy()

    if df.empty:
        raise ValueError(
            "No valid scheme documents were found in the CSV."
        )

    if df["scheme_id"].duplicated().any():
        duplicates = (
            df.loc[df["scheme_id"].duplicated(), "scheme_id"]
            .unique()
            .tolist()
        )
        raise ValueError(
            f"Duplicate scheme IDs found: {duplicates[:10]}"
        )

    return df


# --------------------------------------------------
# Metadata preparation
# --------------------------------------------------

def metadata_value(row, column):
    value = row.get(column, "")

    if pd.isna(value):
        return ""

    return str(value).strip()


def build_metadata(row):
    """Build metadata while preserving available scheme fields."""

    metadata_columns = [
        "scheme_id",
        "scheme_name",
        "state",
        "category",
        "occupation",
        "gender",
        "social_category",
        "official_source_url",
    ]

    metadata = {}

    for column in metadata_columns:
        if column in row.index:
            metadata[column] = metadata_value(row, column)

    return metadata


# --------------------------------------------------
# Safe batched ingestion
# --------------------------------------------------

def ingest():
    df = load_dataset()

    print("Total valid schemes:", len(df))

    # Connect to the existing database.
    client = chromadb.PersistentClient(
        path=str(CHROMA_PATH)
    )

    # Reuse the collection rather than deleting it.
    # Existing records not present in this CSV are not deleted.
    try:
        collection = client.get_collection(
            name=COLLECTION_NAME
        )
        print("Using existing Chroma collection.")
    except Exception:
        # Only create a collection when it does not exist.
        collection = client.create_collection(
            name=COLLECTION_NAME
        )
        print("Created Chroma collection.")

    ids = df["scheme_id"].tolist()
    documents = df["document"].tolist()

    metadatas = [
        build_metadata(row)
        for _, row in df.iterrows()
    ]

    for start in range(0, len(df), BATCH_SIZE):
        end = min(start + BATCH_SIZE, len(df))

        batch_ids = ids[start:end]
        batch_documents = documents[start:end]
        batch_metadatas = metadatas[start:end]

        print(
            f"Processing schemes {start + 1}–{end} "
            f"of {len(df)}..."
        )

        embeddings = create_embeddings(batch_documents)

        # Upsert updates existing IDs and inserts new IDs.
        collection.upsert(
            ids=batch_ids,
            documents=batch_documents,
            embeddings=embeddings,
            metadatas=batch_metadatas,
        )

    print("Ingestion completed.")
    print("Records in collection:", collection.count())


if __name__ == "__main__":
    ingest()