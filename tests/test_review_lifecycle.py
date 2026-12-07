"""Reproductions for the independent review of acb6cb7; synthetic data only."""

import pytest
from sqlalchemy import Engine


@pytest.mark.postgres
def test_application_reuses_pool_and_disposes_once_at_shutdown(
    publication_engine: Engine, monkeypatch: pytest.MonkeyPatch
) -> None:
    from unittest.mock import Mock

    from fastapi.testclient import TestClient

    from qe_platform.api import create_app

    factory = Mock(return_value=publication_engine)
    dispose = Mock(wraps=publication_engine.dispose)
    monkeypatch.setattr("qe_platform.db.create_engine", factory)
    monkeypatch.setattr(publication_engine, "dispose", dispose)
    application = create_app()
    with TestClient(application) as client:
        assert client.get("/ready").status_code == 200
        assert client.get("/ready").status_code == 200
        assert factory.call_count == 1
        assert dispose.call_count == 0
    assert dispose.call_count == 1


@pytest.mark.postgres
def test_application_pools_are_isolated_and_shutdown_cleans_up_after_error(
    publication_engine: Engine, monkeypatch: pytest.MonkeyPatch
) -> None:
    from fastapi.testclient import TestClient

    from qe_platform.api import create_app

    monkeypatch.setenv(
        "QE_DATABASE_URL", publication_engine.url.render_as_string(hide_password=False)
    )
    first, second = create_app(), create_app()
    with TestClient(first) as first_client:
        with pytest.raises(RuntimeError, match="synthetic shutdown"):
            with TestClient(second) as second_client:
                assert first.state.database_engine is not second.state.database_engine
                assert first_client.get("/ready").status_code == 200
                assert second_client.get("/ready").status_code == 200
                raise RuntimeError("synthetic shutdown")
        assert second.state.database_engine is None
        assert first_client.get("/ready").status_code == 200
    assert first.state.database_engine is None
