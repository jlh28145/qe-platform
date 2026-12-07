FROM node:22-slim AS web
WORKDIR /build/web
COPY web/package*.json ./
RUN npm ci --no-audit --no-fund
COPY web ./
RUN npm run check && npm run build

FROM python:3.12-slim
WORKDIR /app
RUN apt-get update && apt-get install -y --no-install-recommends git \
    && rm -rf /var/lib/apt/lists/*
RUN pip install --no-cache-dir uv==0.11.2
COPY pyproject.toml uv.lock README.md ./
COPY src ./src
COPY --from=web /build/src/qe_platform/web_assets ./src/qe_platform/web_assets
RUN uv sync --locked --no-dev --no-editable --no-cache && useradd --create-home qe
ENV PATH="/app/.venv/bin:$PATH"
COPY alembic.ini ./
COPY alembic ./alembic
# Git checkouts may use umask 077; runtime code/config is public, unlike demo secrets.
RUN chmod -R a+rX src alembic \
    && chmod a+r pyproject.toml uv.lock README.md alembic.ini
USER qe
EXPOSE 8000
CMD ["uvicorn", "qe_platform.api:app", "--host", "0.0.0.0", "--port", "8000", "--no-access-log"]
