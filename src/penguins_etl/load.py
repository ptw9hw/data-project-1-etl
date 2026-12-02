"""Load stage: save the transformed data as files and, optionally, in MongoDB."""

import json
import os
from collections.abc import Mapping
from pathlib import Path

import pandas as pd
from pymongo import MongoClient

CLEAN_FILE = "penguins_clean.csv"
SUMMARY_FILE = "mass_by_species_island.csv"
REJECTED_FILE = "rejected_rows.csv"
METRICS_FILE = "run_metrics.json"


def load(
    clean: pd.DataFrame,
    summary: pd.DataFrame,
    rejected: pd.DataFrame,
    output_dir: str | Path,
    metrics: dict | None = None,
) -> dict[str, Path]:
    """Write the output files to output_dir and return their paths.

    The directory is created if it does not exist. In Docker, this
    directory is mounted from the host, so the files stay after the
    container stops.
    """
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    paths = {
        "clean": output_dir / CLEAN_FILE,
        "summary": output_dir / SUMMARY_FILE,
        "rejected": output_dir / REJECTED_FILE,
    }
    clean.to_csv(paths["clean"], index=False)
    summary.to_csv(paths["summary"], index=False, float_format="%.2f")
    rejected.to_csv(paths["rejected"], index=False)

    if metrics is not None:
        paths["metrics"] = write_metrics(metrics, output_dir)

    return paths


def write_metrics(metrics: dict, output_dir: str | Path) -> Path:
    """Write the run metrics to run_metrics.json in output_dir."""
    path = Path(output_dir) / METRICS_FILE
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(metrics, indent=2) + "\n")
    return path


# --- Optional database load (MongoDB Atlas) -----------------------------------
# Credentials come from the environment, the same as in Lab 05 and Lab 09.
DB_ENV_VARS = ("MONGODB_ATLAS_URL", "MONGODB_ATLAS_USER", "MONGODB_ATLAS_PWD")
DB_NAME = "penguins_etl"
SUMMARY_COLLECTION = "mass_by_species_island"
CLEAN_COLLECTION = "penguins_clean"


def read_db_config(env: Mapping[str, str] | None = None) -> dict[str, str] | None:
    """Read the MongoDB Atlas settings from environment variables.

    Returns:
        A dict with url, user, and password, or None when no variable is
        set (the database load is then skipped).

    Raises:
        ValueError: if only some of the variables are set.
    """
    env = os.environ if env is None else env
    values = {name: env.get(name, "").strip() for name in DB_ENV_VARS}
    missing = [name for name, value in values.items() if not value]
    if len(missing) == len(DB_ENV_VARS):
        return None
    if missing:
        raise ValueError(f"Missing environment variables: {', '.join(missing)}")
    return {
        "url": values["MONGODB_ATLAS_URL"],
        "user": values["MONGODB_ATLAS_USER"],
        "password": values["MONGODB_ATLAS_PWD"],
    }


def to_documents(df: pd.DataFrame) -> list[dict]:
    """Convert a DataFrame to MongoDB documents; missing values become None."""
    clean = df.astype(object).where(df.notna(), None)
    return clean.to_dict(orient="records")


def load_to_database(clean: pd.DataFrame, summary: pd.DataFrame, database) -> dict[str, int]:
    """Replace the two collections in the database with the new results.

    The old documents are deleted first, so running the pipeline again
    does not create duplicates. Returns the number of documents written
    to each collection.
    """
    written = {}
    for name, df in ((SUMMARY_COLLECTION, summary), (CLEAN_COLLECTION, clean)):
        collection = database[name]
        collection.delete_many({})
        docs = to_documents(df)
        if docs:
            collection.insert_many(docs)
        written[name] = len(docs)
    return written


def connect_to_database(config: dict[str, str]):
    """Connect to MongoDB Atlas and return the penguins_etl database."""
    client = MongoClient(
        config["url"],
        username=config["user"],
        password=config["password"],
        serverSelectionTimeoutMS=10000,
    )
    client.admin.command("ping")  # fail early with a clear error
    return client, client[DB_NAME]
