"""Run the complete ETL pipeline: extract -> transform -> load."""

import argparse
import logging
import time
from pathlib import Path

from penguins_etl.extract import extract
from penguins_etl.load import (
    DB_NAME,
    connect_to_database,
    load,
    load_to_database,
    read_db_config,
    write_metrics,
)
from penguins_etl.transform import transform

DEFAULT_INPUT = Path("data/penguins.csv")
DEFAULT_OUTPUT_DIR = Path("output")

logger = logging.getLogger("penguins_etl")


def run_pipeline(
    input_path: str | Path, output_dir: str | Path, db_config: dict[str, str] | None = None
) -> dict:
    """Run all three stages and return the run metrics.

    The output files are always written. When db_config is given, the
    results are also loaded into MongoDB Atlas.

    The metrics are records read, duplicates removed, records rejected,
    records written, summary rows, database documents written, and elapsed
    time in seconds.
    """
    start = time.perf_counter()

    raw = extract(input_path)
    clean, summary, rejected = transform(raw)
    load(clean, summary, rejected, output_dir)

    metrics = {
        "input_file": str(input_path),
        "records_read": len(raw),
        "duplicates_removed": len(raw) - len(clean) - len(rejected),
        "records_rejected": len(rejected),
        "records_written": len(clean),
        "summary_rows": len(summary),
        "database": "skipped (no MONGODB_ATLAS_* variables)",
    }

    if db_config is not None:
        client, database = connect_to_database(db_config)
        try:
            written = load_to_database(clean, summary, database)
        finally:
            client.close()
        metrics["database"] = f"MongoDB Atlas, database '{DB_NAME}'"
        metrics["database_documents_written"] = written

    metrics["elapsed_seconds"] = round(time.perf_counter() - start, 4)
    write_metrics(metrics, output_dir)
    return metrics


def main() -> None:
    """Parse command-line arguments and run the pipeline."""
    parser = argparse.ArgumentParser(description="Palmer Penguins ETL pipeline")
    parser.add_argument("--input", type=Path, default=DEFAULT_INPUT, help="input CSV file")
    parser.add_argument(
        "--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR, help="folder for output files"
    )
    args = parser.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    db_config = read_db_config()
    metrics = run_pipeline(args.input, args.output_dir, db_config)
    for key, value in metrics.items():
        logger.info("%s: %s", key, value)
    logger.info("Output saved to %s", args.output_dir.resolve())


if __name__ == "__main__":
    main()
