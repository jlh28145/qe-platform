import json
import logging
from uuid import UUID

import pytest
from fastapi.testclient import TestClient

from qe_platform.api import create_app
from qe_platform.observability import logger


def test_request_diagnostics_never_log_raw_identity_urls_or_bodies(
    caplog: pytest.LogCaptureFixture,
) -> None:
    logger.addHandler(caplog.handler)
    try:
        with TestClient(create_app(), raise_server_exceptions=False) as client:
            response = client.get(
                "/health?code=synthetic-code-secret",
                headers={
                    "Authorization": "Bearer synthetic-token-secret",
                    "X-Request-ID": "synthetic-untrusted-id",
                },
            )
            assert response.status_code == 200
            request_id = response.headers["x-request-id"]
            UUID(request_id)
            assert request_id != "synthetic-untrusted-id"
            client.post(
                "/synthetic-path-secret?code=synthetic-query-secret",
                json={"password": "synthetic-body-secret"},
            )
        records = [
            json.loads(record.message) for record in caplog.records if record.name == logger.name
        ]
        assert records[0]["request_id"] == request_id and records[0]["route"] == "/health"
        assert records[1]["route"] == "unmatched" and records[1]["status"] == 404
        assert all(record["duration_ms"] >= 0 for record in records)
        text = json.dumps(records)
        for secret in [
            "synthetic-code-secret",
            "synthetic-token-secret",
            "synthetic-untrusted-id",
            "synthetic-path-secret",
            "synthetic-query-secret",
            "synthetic-body-secret",
        ]:
            assert secret not in text
    finally:
        logger.removeHandler(caplog.handler)


def test_application_factory_does_not_duplicate_diagnostic_handlers() -> None:
    count = len(logger.handlers)
    create_app()
    create_app()
    assert len(logger.handlers) == count
    assert logger.level == logging.INFO


def test_domain_error_request_id_matches_response_diagnostic() -> None:
    from qe_platform.errors import DomainError

    app = create_app()

    @app.get("/synthetic-domain-error")
    def fail() -> None:
        raise DomainError(409, "SYNTHETIC_CONFLICT", "Original synthetic conflict")

    with TestClient(app) as client:
        response = client.get("/synthetic-domain-error")
    assert response.status_code == 409
    assert response.json()["request_id"] == response.headers["x-request-id"]
