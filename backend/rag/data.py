
"""Shared loader for the Yojana Mitra master scheme dataset."""

from functools import lru_cache
from pathlib import Path

import pandas as pd


BASE_DIR = Path(__file__).resolve().parents[2]
CSV_PATH = BASE_DIR / "data" / "csv" / "yojana_mitra_master.csv"


@lru_cache(maxsize=1)
def load_master() -> pd.DataFrame:
    """
    Load the master scheme CSV once and cache the DataFrame.

    Returns:
        pd.DataFrame: The loaded scheme dataset.

    Raises:
        FileNotFoundError: If the master CSV is missing.
        ValueError: If required columns are missing.
    """
    if not CSV_PATH.is_file():
        raise FileNotFoundError(
            f"Yojana Mitra master dataset was not found: {CSV_PATH}"
        )

    dataframe = pd.read_csv(CSV_PATH)

    required_columns = {"scheme_id", "scheme_name"}
    missing_columns = required_columns.difference(dataframe.columns)

    if missing_columns:
        missing = ", ".join(sorted(missing_columns))
        raise ValueError(
            f"The master dataset is missing required columns: {missing}"
        )

    # Keep scheme IDs consistent when they are represented as strings
    # in ChromaDB and other retrieval modules.
    dataframe["scheme_id"] = dataframe["scheme_id"].astype("string").str.strip()

    return dataframe
