# Palmer Penguins ETL Pipeline

Data Project 1 (DS 2022, Fall 2026): a containerized ETL pipeline.

## Purpose

The pipeline reads the Palmer Penguins CSV file, cleans and validates the
records, converts body mass from grams to kilograms, and saves the
**average body mass (kg) by species and island**. It also saves the cleaned
records, the rejected records, and run metrics. Everything runs in one Docker
container, so you do not need to install Python or any package on the host.

## Architecture

![Architecture diagram](assets/architecture.svg)

| Stage | File | What it does |
|---|---|---|
| Extract | `src/penguins_etl/extract.py` | Reads `data/penguins.csv` as text. `NA` and blank cells become missing values. Checks that the 8 required columns exist. |
| Transform | `src/penguins_etl/transform.py` | 1. Converts measurement columns to numbers (a non-number becomes missing). 2. Removes duplicate rows. 3. Rejects rows with an unknown or missing species/island, or a missing, non-numeric, or non-positive `body_mass_g`. 4. Replaces a missing `sex` with `"unknown"`. 5. Adds `body_mass_kg = body_mass_g / 1000`. 6. Calculates penguin count and average mass by species and island. |
| Load | `src/penguins_etl/load.py` | Writes three CSV files and `run_metrics.json` to the output folder. Optional: also inserts the results into MongoDB Atlas. |
| Orchestration | `src/penguins_etl/pipeline.py` | `run_pipeline()` calls the three stages in order and records the metrics. |

The input folder (`data/`) and the output folder (`output/`) are on the host
and are mounted into the container. The output files stay on the host after
the container exits. The only external service is MongoDB Atlas, and it is
**optional**: the pipeline uses it only when the `MONGODB_ATLAS_*`
environment variables are set (see [Extra credit](#extra-credit)).

## Data source

- **Dataset:** Palmer Penguins: 344 penguins, 8 columns (`species`, `island`,
  `bill_length_mm`, `bill_depth_mm`, `flipper_length_mm`, `body_mass_g`, `sex`,
  `year`). Missing values are written as `NA`.
- **Sample input:** `data/penguins.csv` (a fixed copy of the full dataset is in this repository).
- **Test input:** `tests/data/sample_penguins.csv` (7 rows with one duplicate,
  one missing mass, one invalid mass `abc`, and one missing sex).

## Requirements

- Docker (Docker Desktop, Rancher Desktop, or Docker Engine).
- No other configuration is necessary for the file output.
- Optional (database load only): the three variables in `.env.example`.

## Build

Run this command from the repository root:

```bash
docker build -t penguins-etl .
```

## Run the pipeline (one command)

macOS / Linux:

```bash
docker run --rm --user "$(id -u):$(id -g)" -v "$(pwd)/data:/app/data:ro" -v "$(pwd)/output:/app/output" penguins-etl
```

Windows PowerShell:

```powershell
docker run --rm -v "${PWD}/data:/app/data:ro" -v "${PWD}/output:/app/output" penguins-etl
```

- `-v .../data:/app/data:ro` mounts the sample input (read-only).
- `-v .../output:/app/output` mounts the host `output/` folder, so the results stay after the container stops.
- `--user` makes the output files belong to your host user.

Example log:

```text
INFO records_read: 344
INFO duplicates_removed: 0
INFO records_rejected: 2
INFO records_written: 342
INFO summary_rows: 5
INFO database: skipped (no MONGODB_ATLAS_* variables)
INFO elapsed_seconds: 0.0069
INFO Output saved to /app/output
```

To use a different input file in `data/`, add arguments after the image name:

```bash
docker run --rm --user "$(id -u):$(id -g)" -v "$(pwd)/data:/app/data:ro" -v "$(pwd)/output:/app/output" penguins-etl --input data/my_file.csv --output-dir output
```

## Run the tests

```bash
docker run --rm --entrypoint pytest penguins-etl
```

The command prints `PASSED` or `FAILED` for each test and returns a non-zero
exit status if any test fails. The tests are in `tests/test_pipeline.py`:

| Required case | Test function | Input → expected result |
|---|---|---|
| Extraction | `test_extract_reads_all_seven_rows_with_expected_columns` | 7-row fixture → 7 rows, 8 columns, `NA` is missing |
| Extraction (error) | `test_extract_missing_file_raises_clear_error` | missing file → `FileNotFoundError` |
| Transformation | `test_transform_converts_grams_to_kg_and_removes_duplicates` | 3750 g → 3.75 kg, duplicate removed, sex `NA` → `unknown` |
| Transformation | `test_transform_summary_has_correct_averages` | Adelie/Torgersen = 3.80 kg, Gentoo/Biscoe = 5.10 kg |
| Invalid or missing data | `test_missing_or_invalid_body_mass_is_rejected` | mass `NA` and `abc` → 2 rows rejected with a reason |
| Invalid or missing data | `test_unknown_species_and_negative_mass_are_rejected` | species `Emperor` and mass `-10` → rejected |
| Loading | `test_load_writes_files_with_expected_fields_and_values` | saved CSVs have the expected columns and values |
| Complete pipeline | `test_complete_pipeline_on_fixture_produces_expected_output` | fixture → exact summary CSV and metrics |
| Complete pipeline | `test_complete_pipeline_on_full_sample_matches_expected_output` | `data/penguins.csv` → same file as `expected_output/` |
| Database load (extra) | `test_load_to_database_replaces_documents_with_expected_values` | fake database → 5 + 4 documents with correct values, old documents removed |
| Database config (extra) | `test_read_db_config_skips_when_unset_and_rejects_partial_settings` | no variables → skip; only some variables → clear error |

The database tests use a fake database, so the tests need no network and no credentials.

## Output location

After a run, the host folder `output/` contains:

| File | Contents |
|---|---|
| `mass_by_species_island.csv` | Main result: `species`, `island`, `penguin_count`, `avg_body_mass_kg` |
| `penguins_clean.csv` | 342 cleaned records with the new `body_mass_kg` column |
| `rejected_rows.csv` | Rejected records with a `reject_reason` column |
| `run_metrics.json` | Records read, duplicates removed, rejected, written, database documents written, and elapsed time |

Expected result (`expected_output/mass_by_species_island.csv`):

| species | island | penguin_count | avg_body_mass_kg |
|---|---|---:|---:|
| Adelie | Biscoe | 44 | 3.71 |
| Adelie | Dream | 56 | 3.69 |
| Adelie | Torgersen | 51 | 3.71 |
| Chinstrap | Dream | 68 | 3.73 |
| Gentoo | Biscoe | 123 | 5.08 |

Two rows are rejected because all measurements are missing (one Adelie from
Torgersen and one Gentoo from Biscoe). The full expected files are in
`expected_output/`.

## Extra credit

### Run metrics

Every run writes `output/run_metrics.json` and prints the same values:
records read, duplicates removed, records rejected, records written, summary
rows, database documents written, and elapsed time in seconds.

### Load into a database (MongoDB Atlas)

In addition to the files, the pipeline can load the results into MongoDB
Atlas (as in Class 05). The credentials are read from environment variables.
They are never in the code. The template is `.env.example`:

| Variable | Meaning |
|---|---|
| `MONGODB_ATLAS_URL` | Cluster URL, for example `mongodb+srv://cluster0.xxxxx.mongodb.net` |
| `MONGODB_ATLAS_USER` | Database user name |
| `MONGODB_ATLAS_PWD` | Database user password |

If the three variables are set in your terminal (as in Lab 05), pass them with `-e`:

```bash
docker run --rm --user "$(id -u):$(id -g)" -e MONGODB_ATLAS_URL -e MONGODB_ATLAS_USER -e MONGODB_ATLAS_PWD -v "$(pwd)/data:/app/data:ro" -v "$(pwd)/output:/app/output" penguins-etl
```

Or copy `.env.example` to `.env`, fill in the values, and use `--env-file`:

```bash
docker run --rm --user "$(id -u):$(id -g)" --env-file .env -v "$(pwd)/data:/app/data:ro" -v "$(pwd)/output:/app/output" penguins-etl
```

The pipeline writes to the database `penguins_etl`:

| Collection | Documents |
|---|---|
| `mass_by_species_island` | 5 (the summary) |
| `penguins_clean` | 342 (the cleaned records) |

Each run first deletes the old documents, so a second run does not make
duplicates. The files in `output/` are always written first. If no variables
are set, the database step is skipped. If only some are set, the run stops with
a clear error.

Evidence of a run on Atlas: `results/database_check.txt` (the documents
read back from Atlas after two runs) and `results/run_metrics_with_database.json`.

### Run the published image without a build (GitHub Container Registry)

The image is published on GHCR with the version tag `1.0.0`, for
`linux/amd64` and `linux/arm64`:
https://github.com/ptw9hw/data-project-1-etl/pkgs/container/penguins-etl

You do not need to clone the repository or build the image. Make a folder
with the sample input, then run the image from the registry:

```bash
mkdir -p data output
curl -L -o data/penguins.csv https://raw.githubusercontent.com/ptw9hw/data-project-1-etl/main/data/penguins.csv
docker run --rm --user "$(id -u):$(id -g)" -v "$(pwd)/data:/app/data:ro" -v "$(pwd)/output:/app/output" ghcr.io/ptw9hw/penguins-etl:1.0.0
```

The image also contains the sample data, so this shorter command works too
(it writes only to `output/`):

```bash
docker run --rm --user "$(id -u):$(id -g)" -v "$(pwd)/output:/app/output" ghcr.io/ptw9hw/penguins-etl:1.0.0
```

Run the tests from the published image:

```bash
docker run --rm --entrypoint pytest ghcr.io/ptw9hw/penguins-etl:1.0.0
```

Evidence: `results/ghcr_image.txt` shows the image name, its digest, and both
platforms on the registry.

## Project structure

```text
.
├── Dockerfile
├── pyproject.toml / uv.lock     # dependencies (pandas, pymongo; pytest in the dev group)
├── .env.example                 # optional MongoDB Atlas settings
├── src/penguins_etl/            # extract.py, transform.py, load.py, pipeline.py
├── tests/                       # test_pipeline.py and data/sample_penguins.csv
├── data/penguins.csv            # sample input
├── expected_output/             # expected result files
├── output/                      # pipeline writes here (mounted from the host)
├── results/                     # evidence of the extra-credit runs
├── assets/architecture.svg      # architecture diagram (PNG copy also included)
└── LICENSE
```

## Run without Docker (optional)

```bash
uv sync
PYTHONPATH=src uv run python -m penguins_etl.pipeline
uv run pytest
```

## Credits

- **Data:** Horst AM, Hill AP, Gorman KB (2020). *palmerpenguins: Palmer
  Archipelago (Antarctica) penguin data.* R package version 0.1.0.
  https://allisonhorst.github.io/palmerpenguins/. Data collected by
  Dr. Kristen Gorman and the Palmer Station Long Term Ecological Research
  (LTER) Program. Data license: CC0.
- **Code:** Written for DS 2022 (Fall 2026). Uses
  [pandas](https://pandas.pydata.org/) (BSD-3-Clause),
  [pymongo](https://pymongo.readthedocs.io/) (Apache-2.0),
  [pytest](https://pytest.org/) (MIT), and [uv](https://github.com/astral-sh/uv)
  (Apache-2.0 / MIT). Docker setup follows the DS 2022 Lab 09 pattern.
- **License:** MIT (see `LICENSE`).
