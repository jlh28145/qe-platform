"""Run only against an explicitly supplied disposable database."""

import os

import pytest
from alembic.config import Config
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.exc import IntegrityError

from alembic import command


@pytest.mark.postgres
def test_migration_roundtrip(monkeypatch: pytest.MonkeyPatch) -> None:
    url = os.environ.get("TEST_DATABASE_URL")
    if not url:
        pytest.skip("TEST_DATABASE_URL not set; PostgreSQL integration requires a disposable DB")
    monkeypatch.setenv("QE_DATABASE_URL", url)
    config = Config("alembic.ini")
    engine = create_engine(url)
    assert not inspect(engine).get_table_names(), "integration test requires an empty database"
    try:
        command.upgrade(config, "head")
        command.check(config)
        with engine.connect() as connection:
            assert (
                connection.execute(text("SELECT slug FROM projects")).scalar_one() == "lumen-demo"
            )
        for slug, name in [("lumen-demo", "duplicate"), ("INVALID!", "invalid"), ("blank", " ")]:
            with pytest.raises(IntegrityError), engine.begin() as connection:
                connection.execute(
                    text(
                        "INSERT INTO projects(id,slug,name) VALUES "
                        "('00000000-0000-4000-8000-000000000002',:slug,:name)"
                    ),
                    {"slug": slug, "name": name},
                )
        command.downgrade(config, "base")
        assert "projects" not in inspect(engine).get_table_names()
        command.upgrade(config, "head")
    finally:
        engine.dispose()
