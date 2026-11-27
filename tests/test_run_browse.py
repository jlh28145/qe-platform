from collections.abc import Callable
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

import pytest
from sqlalchemy import Engine
from test_attempts_postgres import EXECUTOR, attempt_input, setup
from test_frozen_runs_postgres import run_input
from test_plan_publication_postgres import AUTHOR, author_identity

from qe_platform.errors import DomainError
from qe_platform.execution.attempt_service import AttemptService
from qe_platform.execution.browse import RunBrowser
from qe_platform.identity.tokens import VerifiedIdentity

pytestmark = pytest.mark.postgres


def test_project_browse_pagination_status_and_pinned_profiles(
    publication_engine: Engine, definition_repo: tuple[Path, str]
) -> None:
    repository, commit = definition_repo
    runs, first = setup(publication_engine, repository, commit)
    request = run_input(first["plan_version_id"], None)
    _, second = runs.create(request, AUTHOR)
    AttemptService(publication_engine).submit(
        UUID(first["run_id"]), uuid4(), attempt_input(first), EXECUTOR
    )
    browser = RunBrowser(publication_engine, runs.sources)
    page = browser.runs("lumen-demo", EXECUTOR, 1, None)
    next_page = browser.runs("lumen-demo", EXECUTOR, 1, UUID(page["next_after"]))
    assert next_page["next_after"] is None
    items = page["items"] + next_page["items"]
    assert {item["run_id"] for item in items} == {first["run_id"], second["run_id"]}
    assert (
        next(item for item in items if item["run_id"] == first["run_id"])["status"] == "in_progress"
    )
    assert next(item for item in items if item["run_id"] == first["run_id"])["revision"] == 1
    plans = browser.plans("lumen-demo", EXECUTOR, 25, None)["items"]
    assert plans[0]["case_count"] == 2
    profiles = browser.profiles(UUID(first["plan_version_id"]), author_identity())
    assert profiles["source_commit"] == commit
    assert profiles["environment_profiles"][0]["id"] == "lumen-lab"
    with pytest.raises(DomainError) as denied:
        browser.profiles(UUID(first["plan_version_id"]), EXECUTOR)
    assert denied.value.status == 403
    from conftest import git

    profile_path = repository / "examples/environment.yaml"
    profile_path.write_text(profile_path.read_text().replace("fictional-build-01", "new-example"))
    git(repository, "add", ".")
    git(repository, "commit", "-m", "Change synthetic profile after publication")
    assert browser.profiles(UUID(first["plan_version_id"]), author_identity()) == profiles
    # Historical lists and creation receipt retries do not depend on Git availability.
    repository.rename(repository.with_name("offline"))
    assert browser.runs("lumen-demo", EXECUTOR, 25, None)["items"]
    assert browser.plans("lumen-demo", EXECUTOR, 25, None)["items"] == plans
    assert runs.create(request, AUTHOR)[0] is False
    with pytest.raises(DomainError):
        browser.profiles(UUID(first["plan_version_id"]), author_identity())


def test_browse_never_exposes_another_project(
    publication_engine: Engine, definition_repo: tuple[Path, str]
) -> None:
    repository, commit = definition_repo
    runs, run = setup(publication_engine, repository, commit)
    browser = RunBrowser(publication_engine, runs.sources)
    outsider = VerifiedIdentity(
        "outside",
        EXECUTOR.issuer,
        "qe-browser",
        "human",
        frozenset({"other:viewer"}),
        frozenset({"openid"}),
    )
    actions: list[Callable[[], dict[str, Any]]] = [
        lambda: browser.runs("lumen-demo", outsider, 25, None),
        lambda: browser.plans("lumen-demo", outsider, 25, None),
        lambda: browser.profiles(UUID(run["plan_version_id"]), outsider),
    ]
    for action in actions:
        with pytest.raises(DomainError) as error:
            action()
        assert error.value.status == 403
    with pytest.raises(DomainError) as error:
        browser.runs("lumen-demo", EXECUTOR, 101, None)
    assert error.value.status == 422
