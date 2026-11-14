FROM python:3.12-slim
WORKDIR /app
COPY pyproject.toml README.md ./
COPY src ./src
RUN pip install --no-cache-dir . && useradd --create-home qe
COPY alembic.ini ./
COPY alembic ./alembic
USER qe
EXPOSE 8000
CMD ["uvicorn", "qe_platform.api:app", "--host", "0.0.0.0", "--port", "8000"]
