FROM apache/airflow:3.4.1

USER root

# Copy uv binary from official image
COPY --from=ghcr.io/astral-sh/uv:latest /uv /uvx /bin/

USER airflow

WORKDIR /opt/airflow

# Copy dependency files
COPY --chown=airflow: pyproject.toml uv.lock ./

# Export locked dependencies and install into user site-packages
RUN --mount=type=cache,target=/home/airflow/.cache/uv \
    uv export --frozen --no-dev --no-emit-project -o /tmp/requirements.txt && \
    uv pip install -r /tmp/requirements.txt && \
    rm /tmp/requirements.txt
