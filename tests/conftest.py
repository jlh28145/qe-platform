import os
import shutil
import subprocess
from collections.abc import Iterator
from pathlib import Path
from uuid import uuid4

import pytest
from alembic.config import Config
from sqlalchemy import Engine, create_engine, inspect, text

from alembic import command


def git(repository: Path, *arguments: str) -> str:
    environment = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    environment.update(GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1")
    return subprocess.run(
        [
            "git",
            "-c",
            "core.hooksPath=" + os.devnull,
            "-c",
            "user.name=Synthetic QE",
            "-c",
            "user.email=synthetic@example.invalid",
            "-c",
            "commit.gpgsign=false",
            "-C",
            str(repository),
            *arguments,
        ],
        env=environment,
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip()


@pytest.fixture()
def definition_repo(tmp_path: Path) -> tuple[Path, str]:
    repository = tmp_path / "definitions"
    repository.mkdir()
    git(repository, "init", "--initial-branch=main", "--template=")
    shutil.copytree(Path(__file__).resolve().parents[1] / "examples", repository / "examples")
    git(repository, "add", "examples")
    git(repository, "commit", "-m", "Original fictional Lumen definitions")
    return repository, git(repository, "rev-parse", "HEAD")


@pytest.fixture()
def publication_engine() -> Iterator[Engine]:
    url = os.environ.get("TEST_DATABASE_URL")
    if not url:
        pytest.skip("TEST_DATABASE_URL not set; real PostgreSQL publication test skipped")
    admin = create_engine(url)
    assert admin.dialect.name == "postgresql"
    schema = "qe_publication_" + uuid4().hex
    with admin.begin() as connection:
        connection.execute(text(f"CREATE SCHEMA {schema}"))
    test_url = admin.url.update_query_dict({"options": f"-csearch_path={schema}"})
    engine = create_engine(test_url, isolation_level="READ COMMITTED")
    try:
        with engine.begin() as connection:
            assert not inspect(connection).get_table_names(), "test schema must start empty"
            config = Config("alembic.ini")
            config.attributes["connection"] = connection
            command.upgrade(config, "head")
            command.check(config)
        yield engine
    finally:
        engine.dispose()
        with admin.begin() as connection:
            connection.execute(text(f"DROP SCHEMA {schema} CASCADE"))
        admin.dispose()
