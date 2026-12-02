"""Transform stage: clean, validate, enrich, and summarize penguin records."""

import pandas as pd

NUMERIC_COLUMNS = ["bill_length_mm", "bill_depth_mm", "flipper_length_mm", "body_mass_g"]
VALID_SPECIES = {"Adelie", "Chinstrap", "Gentoo"}
VALID_ISLANDS = {"Biscoe", "Dream", "Torgersen"}
UNKNOWN_SEX = "unknown"


def convert_types(df: pd.DataFrame) -> pd.DataFrame:
    """Convert text columns to their correct types.

    Measurements become floats. A value that is not a number becomes NaN,
    so the validation step can reject it. Text columns are trimmed, and
    sex is converted to lowercase.
    """
    out = df.copy()
    for col in ["species", "island", "sex"]:
        out[col] = out[col].str.strip()
    out["sex"] = out["sex"].str.lower()
    for col in NUMERIC_COLUMNS:
        out[col] = pd.to_numeric(out[col], errors="coerce")
    out["year"] = pd.to_numeric(out["year"], errors="coerce").astype("Int64")
    return out


def remove_duplicates(df: pd.DataFrame) -> pd.DataFrame:
    """Keep only the first copy of rows that are fully identical."""
    return df.drop_duplicates().reset_index(drop=True)


def validate(df: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Split rows into valid and rejected rows.

    A row is rejected when:
      * species or island is missing or not a known value, or
      * body_mass_g is missing, not a number, or not greater than zero.

    Returns:
        A tuple (valid_rows, rejected_rows). Rejected rows get a
        "reject_reason" column that tells why.
    """
    reasons = pd.Series("", index=df.index, dtype=object)
    reasons[~df["species"].isin(VALID_SPECIES)] = "invalid or missing species"
    reasons[(reasons == "") & ~df["island"].isin(VALID_ISLANDS)] = "invalid or missing island"
    bad_mass = df["body_mass_g"].isna() | (df["body_mass_g"] <= 0)
    reasons[(reasons == "") & bad_mass] = "invalid or missing body_mass_g"

    is_valid = reasons == ""
    valid = df[is_valid].reset_index(drop=True)
    rejected = df[~is_valid].assign(reject_reason=reasons[~is_valid]).reset_index(drop=True)
    return valid, rejected


def fill_missing_sex(df: pd.DataFrame) -> pd.DataFrame:
    """Replace a missing or unrecognized sex value with "unknown"."""
    out = df.copy()
    out.loc[~out["sex"].isin(["male", "female"]), "sex"] = UNKNOWN_SEX
    return out


def add_body_mass_kg(df: pd.DataFrame) -> pd.DataFrame:
    """Add a body_mass_kg column (grams / 1000, rounded to 3 decimals)."""
    out = df.copy()
    out["body_mass_kg"] = (out["body_mass_g"] / 1000).round(3)
    return out


def summarize_mass(df: pd.DataFrame) -> pd.DataFrame:
    """Calculate penguin count and average body mass (kg) by species and island."""
    summary = (
        df.groupby(["species", "island"], as_index=False)
        .agg(penguin_count=("body_mass_kg", "size"), avg_body_mass_kg=("body_mass_kg", "mean"))
        .sort_values(["species", "island"])
        .reset_index(drop=True)
    )
    summary["avg_body_mass_kg"] = summary["avg_body_mass_kg"].round(2)
    return summary


def transform(raw: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Run all transformations in order.

    Returns:
        A tuple (clean_records, summary, rejected_rows).
    """
    typed = convert_types(raw)
    deduped = remove_duplicates(typed)
    valid, rejected = validate(deduped)
    clean = add_body_mass_kg(fill_missing_sex(valid))
    summary = summarize_mass(clean)
    return clean, summary, rejected
