"""Extract stage: read the raw penguins CSV file."""

from pathlib import Path

import pandas as pd

# Columns that the input file must contain.
EXPECTED_COLUMNS = [
    "species",
    "island",
    "bill_length_mm",
    "bill_depth_mm",
    "flipper_length_mm",
    "body_mass_g",
    "sex",
    "year",
]


def extract(path: str | Path) -> pd.DataFrame:
    """Read the raw CSV file and return its rows as text.

    All values are read as strings so that the transform stage controls
    type conversion. The text "NA" and empty cells become missing values.

    Raises:
        FileNotFoundError: if the file does not exist.
        ValueError: if a required column is missing.
    """
    path = Path(path)
    if not path.is_file():
        raise FileNotFoundError(f"Input file not found: {path}")

    df = pd.read_csv(path, dtype=str, na_values=["NA", ""], keep_default_na=False)

    missing = [col for col in EXPECTED_COLUMNS if col not in df.columns]
    if missing:
        raise ValueError(f"Input file is missing required columns: {missing}")

    return df[EXPECTED_COLUMNS]
