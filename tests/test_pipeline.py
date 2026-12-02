"""Automated tests for the penguins ETL pipeline.

Each test uses a small, fixed input and compares the actual result with a
known expected result. The fixture file tests/data/sample_penguins.csv has
7 rows:
  * 1 exact duplicate (second Adelie female row)
  * 1 row with a missing body mass ("NA")      -> rejected
  * 1 row with an invalid body mass ("abc")    -> rejected
  * 1 row with a missing sex ("NA")            -> sex becomes "unknown"
"""

from pathlib import Path

import pandas as pd
import pytest

from penguins_etl.extract import EXPECTED_COLUMNS, extract
from penguins_etl.load import (
    CLEAN_COLLECTION,
    CLEAN_FILE,
    SUMMARY_COLLECTION,
    SUMMARY_FILE,
    load,
    load_to_database,
    read_db_config,
)
from penguins_etl.pipeline import run_pipeline
from penguins_etl.transform import convert_types, transform, validate

SAMPLE = Path(__file__).parent / "data" / "sample_penguins.csv"


# 1. Extraction ---------------------------------------------------------------
def test_extract_reads_all_seven_rows_with_expected_columns():
    """Input: 7-row fixture. Expected: 7 rows, the 8 expected columns, NA -> missing."""
    df = extract(SAMPLE)

    assert len(df) == 7
    assert list(df.columns) == EXPECTED_COLUMNS
    assert df.loc[0, "species"] == "Adelie"
    assert df.loc[0, "body_mass_g"] == "3750"
    assert pd.isna(df.loc[3, "body_mass_g"])


def test_extract_missing_file_raises_clear_error(tmp_path):
    """Input: a path that does not exist. Expected: FileNotFoundError."""
    with pytest.raises(FileNotFoundError, match="Input file not found"):
        extract(tmp_path / "does_not_exist.csv")


# 2. Transformation -----------------------------------------------------------
def test_transform_converts_grams_to_kg_and_removes_duplicates():
    """Expected: 3750 g -> 3.75 kg, the duplicate is removed, sex NA -> "unknown"."""
    clean, summary, _ = transform(extract(SAMPLE))

    assert len(clean) == 4  # 7 read - 1 duplicate - 2 rejected
    assert clean.loc[0, "body_mass_kg"] == 3.75
    assert clean["body_mass_g"].dtype == "float64"
    assert (clean["species"] == "Adelie").sum() == 2  # duplicate counted once
    gentoo_no_sex = clean[(clean["species"] == "Gentoo") & (clean["body_mass_g"] == 4500)]
    assert gentoo_no_sex["sex"].iloc[0] == "unknown"


def test_transform_summary_has_correct_averages():
    """Expected: Adelie/Torgersen avg 3.80 kg (2 birds), Gentoo/Biscoe avg 5.10 kg (2 birds)."""
    _, summary, _ = transform(extract(SAMPLE))

    expected = pd.DataFrame(
        {
            "species": ["Adelie", "Gentoo"],
            "island": ["Torgersen", "Biscoe"],
            "penguin_count": [2, 2],
            "avg_body_mass_kg": [3.80, 5.10],
        }
    )
    pd.testing.assert_frame_equal(summary, expected)


# 3. Invalid or missing data --------------------------------------------------
def test_missing_or_invalid_body_mass_is_rejected():
    """Input: mass "NA" and mass "abc". Expected: both rows rejected with a reason."""
    _, _, rejected = transform(extract(SAMPLE))

    assert len(rejected) == 2
    assert set(rejected["reject_reason"]) == {"invalid or missing body_mass_g"}
    assert "Chinstrap" in set(rejected["species"])  # the "abc" row


def test_unknown_species_and_negative_mass_are_rejected():
    """Input: species "Emperor" and mass -10. Expected: both rejected, one valid row stays."""
    raw = pd.DataFrame(
        {
            "species": ["Emperor", "Adelie", "Adelie"],
            "island": ["Dream", "Dream", "Dream"],
            "bill_length_mm": ["40", "40", "40"],
            "bill_depth_mm": ["18", "18", "18"],
            "flipper_length_mm": ["190", "190", "190"],
            "body_mass_g": ["3500", "-10", "3600"],
            "sex": ["male", "male", "female"],
            "year": ["2008", "2008", "2008"],
        }
    )
    valid, rejected = validate(convert_types(raw))

    assert len(valid) == 1
    assert valid.loc[0, "body_mass_g"] == 3600.0
    assert list(rejected["reject_reason"]) == [
        "invalid or missing species",
        "invalid or missing body_mass_g",
    ]


# 4. Loading ------------------------------------------------------------------
def test_load_writes_files_with_expected_fields_and_values(tmp_path):
    """Expected: the saved CSV files contain the correct columns and values."""
    clean, summary, rejected = transform(extract(SAMPLE))
    paths = load(clean, summary, rejected, tmp_path, metrics={"records_read": 7})

    saved_summary = pd.read_csv(tmp_path / SUMMARY_FILE)
    assert list(saved_summary.columns) == ["species", "island", "penguin_count", "avg_body_mass_kg"]
    assert saved_summary.loc[0, "avg_body_mass_kg"] == 3.80

    saved_clean = pd.read_csv(tmp_path / CLEAN_FILE)
    assert "body_mass_kg" in saved_clean.columns
    assert len(saved_clean) == 4
    assert paths["metrics"].exists()


# 5. Complete pipeline --------------------------------------------------------
def test_complete_pipeline_on_fixture_produces_expected_output(tmp_path):
    """Run extract -> transform -> load. Expected: the exact summary and metrics."""
    metrics = run_pipeline(SAMPLE, tmp_path)

    assert metrics["records_read"] == 7
    assert metrics["duplicates_removed"] == 1
    assert metrics["records_rejected"] == 2
    assert metrics["records_written"] == 4
    assert (tmp_path / SUMMARY_FILE).read_text() == (
        "species,island,penguin_count,avg_body_mass_kg\n"
        "Adelie,Torgersen,2,3.80\n"
        "Gentoo,Biscoe,2,5.10\n"
    )


def test_complete_pipeline_on_full_sample_matches_expected_output(tmp_path):
    """Run on data/penguins.csv. Expected: same file as expected_output/."""
    root = Path(__file__).parent.parent
    metrics = run_pipeline(root / "data" / "penguins.csv", tmp_path)

    assert metrics["records_read"] == 344
    assert metrics["records_rejected"] == 2
    assert metrics["records_written"] == 342
    expected = (root / "expected_output" / SUMMARY_FILE).read_text()
    assert (tmp_path / SUMMARY_FILE).read_text() == expected


# 6. Optional database load (extra credit) ------------------------------------
class FakeCollection:
    """Minimal stand-in for a pymongo collection (no network needed)."""

    def __init__(self):
        self.docs = [{"old": "document"}]

    def delete_many(self, _filter):
        self.docs = []

    def insert_many(self, docs):
        self.docs.extend(docs)


class FakeDatabase(dict):
    """Returns a FakeCollection for each collection name."""

    def __missing__(self, name):
        self[name] = FakeCollection()
        return self[name]


def test_load_to_database_replaces_documents_with_expected_values():
    """Fixture -> 2 summary docs and 4 clean docs; old docs removed; NaN -> None."""
    clean, summary, _ = transform(extract(SAMPLE))
    db = FakeDatabase()

    written = load_to_database(clean, summary, db)

    assert written == {SUMMARY_COLLECTION: 2, CLEAN_COLLECTION: 4}
    assert db[SUMMARY_COLLECTION].docs[0] == {
        "species": "Adelie",
        "island": "Torgersen",
        "penguin_count": 2,
        "avg_body_mass_kg": 3.80,
    }
    assert {"old": "document"} not in db[CLEAN_COLLECTION].docs
    assert all(doc["body_mass_kg"] is not None for doc in db[CLEAN_COLLECTION].docs)


def test_read_db_config_skips_when_unset_and_rejects_partial_settings():
    """No variables -> None (skip). Only the URL set -> clear ValueError."""
    assert read_db_config({}) is None
    with pytest.raises(ValueError, match="MONGODB_ATLAS_USER"):
        read_db_config({"MONGODB_ATLAS_URL": "mongodb+srv://example.net"})
    config = read_db_config(
        {"MONGODB_ATLAS_URL": "u", "MONGODB_ATLAS_USER": "me", "MONGODB_ATLAS_PWD": "pw"}
    )
    assert config == {"url": "u", "user": "me", "password": "pw"}
