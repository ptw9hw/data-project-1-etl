FROM python:3.13-slim

LABEL org.opencontainers.image.title="penguins-etl"
LABEL org.opencontainers.image.description="Containerized ETL pipeline for the Palmer Penguins dataset"
LABEL org.opencontainers.image.licenses="MIT"
LABEL org.opencontainers.image.source="https://github.com/ptw9hw/data-project-1-etl"
LABEL org.opencontainers.image.version="1.0.0"

COPY --from=ghcr.io/astral-sh/uv:0.12.18 /uv /bin/uv

RUN useradd --create-home app

WORKDIR /app

# Install dependencies first so Docker can cache this layer.
# The dev group (pytest) is included so the tests can run in the container.
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-install-project --no-cache

COPY src/ ./src/
COPY tests/ ./tests/
COPY data/ ./data/
COPY expected_output/ ./expected_output/
RUN mkdir -p /app/output && chown app:app /app/output

ENV PATH="/app/.venv/bin:$PATH"
ENV PYTHONPATH="/app/src"
ENV PYTHONDONTWRITEBYTECODE=1

USER app

# Default: run the complete pipeline on data/penguins.csv and write to /app/output.
ENTRYPOINT ["python", "-m", "penguins_etl.pipeline"]
CMD ["--input", "data/penguins.csv", "--output-dir", "output"]
