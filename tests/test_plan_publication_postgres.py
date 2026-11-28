import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Barrier
from typing import Any
from uuid import UUID, uuid4

import pytest
from conftest import git
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi.testclient import TestClient
from sqlalchemy import Engine, func, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from test_identity import ISSUER, claims, jwk, sign

from qe_platform.api import create_app
from qe_platform.identity.config import AuthSettings
from qe_platform.identity.policy import Principal
from qe_platform.identity.tokens import VerifiedIdentity
from qe_platform.plans.contracts import (
    GitSource,
    PublicationError,
    PublicationSettings,
    PublishRequest,
)
from qe_platform.plans.models import PlanItem, PlanVersion, PublicationReceipt
from qe_platform.plans.service import Publisher
from qe_platform.plans.snapshot import canonical_bytes, digest

pytestmark = pytest.mark.postgres
AUTHOR = Principal("synthetic-author", "lumen-demo", "human", frozenset({"author"}), issuer=ISSUER)


def author_identity() -> VerifiedIdentity:
    return VerifiedIdentity(
        AUTHOR.subject,
        ISSUER,
        "qe-browser",
        "human",
        frozenset({"lumen-demo:author"}),
        frozenset({"openid"}),
    )


def make_publisher(engine: Engine, repository: Path) -> Publisher:
    return Publisher(
        engine,
        PublicationSettings(
            sources={
                "lumen-demo": GitSource(source_id="synthetic-definitions", repository=repository)
            }
        ),
    )


def publication_input(commit: str, **updates: Any) -> PublishRequest:
    return PublishRequest.model_validate(
        {
            "project_id": "lumen-demo",
            "plan_id": "smoke",
            "git_commit": commit,
            "submission_id": uuid4(),
            **updates,
        }
    )


def counts(engine: Engine) -> tuple[int, int, int]:
    with Session(engine) as session:
        return (
            session.scalar(select(func.count()).select_from(PlanVersion)) or 0,
            session.scalar(select(func.count()).select_from(PlanItem)) or 0,
            session.scalar(select(func.count()).select_from(PublicationReceipt)) or 0,
        )


def second_commit(repository: Path) -> str:
    path = repository / "examples/TC-SOFT-01.yaml"
    path.write_text(
        path.read_text().replace(
            "Lumen notes preserves a saved draft", "Lumen notes preserves two fictional drafts"
        )
    )
    git(repository, "add", ".")
    git(repository, "commit", "-m", "Revise independent fictional scenario")
    return git(repository, "rev-parse", "HEAD")


def test_historical_snapshot_and_offline_replay(
    publication_engine: Engine, definition_repo: tuple[Path, str]
) -> None:
    repository, commit = definition_repo
    publisher = make_publisher(publication_engine, repository)
    request = publication_input(commit)
    first = publisher.publish(request, AUTHOR)
    assert first.created and first.version["version_number"] == 1
    assert (
        first.version["canonical_digest"]
        == "sha256:7a61c68130a13ec3d3045726c840e88c45fd1bd80f2d150ccca13bb6b5267205"
    )
    assert counts(publication_engine) == (1, 2, 1)
    second = publisher.publish(publication_input(second_commit(repository)), AUTHOR)
    assert second.created and second.version["version_number"] == 2
    assert second.version["canonical_digest"] != first.version["canonical_digest"]
    repository.rename(repository.with_name("source-now-offline"))
    historical = publisher.read_version(UUID(first.version["plan_version_id"]), author_identity())
    assert historical == first.version
    assert not publisher.publish(request, AUTHOR).created
    assert not publisher.publish(publication_input(commit), AUTHOR).created
    assert counts(publication_engine) == (2, 4, 3)


def test_conflicting_retry_is_not_overwritten(
    publication_engine: Engine, definition_repo: tuple[Path, str]
) -> None:
    repository, commit = definition_repo
    publisher = make_publisher(publication_engine, repository)
    request = publication_input(commit)
    first = publisher.publish(request, AUTHOR)
    changed = publication_input(second_commit(repository), submission_id=request.submission_id)
    with pytest.raises(PublicationError) as error:
        publisher.publish(changed, AUTHOR)
    assert error.value.status == 409
    assert error.value.code == "IDEMPOTENCY_CONFLICT"
    assert counts(publication_engine) == (1, 2, 1)
    assert (
        publisher.read_version(UUID(first.version["plan_version_id"]), author_identity())
        == first.version
    )


@pytest.mark.parametrize("same_key", [False, True])
def test_concurrent_replays_publish_once(
    publication_engine: Engine, definition_repo: tuple[Path, str], same_key: bool
) -> None:
    repository, commit = definition_repo
    publisher = make_publisher(publication_engine, repository)
    original = publication_input(commit)
    requests = [original if same_key else publication_input(commit) for _ in range(4)]
    barrier = Barrier(4)

    def publish(request: PublishRequest) -> Any:
        barrier.wait(timeout=10)
        return publisher.publish(request, AUTHOR)

    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(publish, requests))
    assert sum(result.created for result in results) == 1
    assert {result.version["version_number"] for result in results} == {1}
    assert len({result.version["plan_version_id"] for result in results}) == 1
    assert counts(publication_engine) == (1, 2, 1 if same_key else 4)


def test_concurrent_distinct_inputs_allocate_versions(
    publication_engine: Engine, definition_repo: tuple[Path, str]
) -> None:
    repository, first = definition_repo
    second = second_commit(repository)
    publisher = make_publisher(publication_engine, repository)
    barrier = Barrier(2)

    def publish(commit: str) -> Any:
        barrier.wait(timeout=10)
        return publisher.publish(publication_input(commit), AUTHOR)

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(publish, [first, second]))
    assert all(result.created for result in results)
    assert {result.version["version_number"] for result in results} == {1, 2}
    assert {result.version["source_git_commit"] for result in results} == {first, second}
    assert counts(publication_engine) == (2, 4, 2)


@pytest.mark.parametrize(
    "operation",
    [
        "UPDATE plan_versions SET source_id=source_id",
        "DELETE FROM plan_versions",
        "UPDATE plan_items SET revision_digest=revision_digest",
        "DELETE FROM plan_items",
        "UPDATE publication_receipts SET input_digest=input_digest",
        "DELETE FROM publication_receipts",
        "TRUNCATE plan_versions CASCADE",
        "TRUNCATE plan_items CASCADE",
        "TRUNCATE publication_receipts",
    ],
)
def test_database_rejects_history_mutation(
    publication_engine: Engine, definition_repo: tuple[Path, str], operation: str
) -> None:
    repository, commit = definition_repo
    make_publisher(publication_engine, repository).publish(publication_input(commit), AUTHOR)
    with pytest.raises(IntegrityError, match="immutable"), publication_engine.begin() as connection:
        connection.execute(text(operation))
    assert counts(publication_engine) == (1, 2, 1)


def test_cannot_append_to_published_plan(
    publication_engine: Engine, definition_repo: tuple[Path, str]
) -> None:
    repository, commit = definition_repo
    result = make_publisher(publication_engine, repository).publish(
        publication_input(commit), AUTHOR
    )
    case = dict(result.version["snapshot"]["items"][0]["case"], id="TC-LATE")
    content = canonical_bytes(case)
    with pytest.raises(IntegrityError, match="materialization mismatch"):
        with Session(publication_engine) as session, session.begin():
            session.add(
                PlanItem(
                    plan_version_id=UUID(result.version["plan_version_id"]),
                    case_id=case["id"],
                    case_content=case,
                    case_canonical_content=content,
                    revision_digest=digest(content),
                )
            )
    assert counts(publication_engine) == (1, 2, 1)


def test_incomplete_snapshot_cannot_commit(
    publication_engine: Engine, definition_repo: tuple[Path, str]
) -> None:
    repository, commit = definition_repo
    result = make_publisher(publication_engine, repository).publish(
        publication_input(commit), AUTHOR
    )
    with pytest.raises(IntegrityError, match="materialization mismatch"):
        with Session(publication_engine) as session, session.begin():
            original = session.get(PlanVersion, UUID(result.version["plan_version_id"]))
            assert original is not None
            values = {
                column.name: getattr(original, column.name)
                for column in PlanVersion.__table__.columns
            }
            values.update(
                id=uuid4(),
                version_number=2,
                published_label="smoke v2",
                input_digest="sha256:" + "0" * 64,
            )
            session.add(PlanVersion(**values))
    assert counts(publication_engine) == (1, 2, 1)


def test_invalid_definitions_leave_no_partial_publication(
    publication_engine: Engine, definition_repo: tuple[Path, str]
) -> None:
    repository, commit = definition_repo
    path = repository / "examples/smoke.yaml"
    path.write_text(path.read_text().replace("TC-SOFT-01", "TC-MISSING"))
    git(repository, "add", ".")
    git(repository, "commit", "-m", "Broken fictional plan membership")
    publisher = make_publisher(publication_engine, repository)
    with pytest.raises(PublicationError, match="Invalid pinned definitions"):
        publisher.publish(publication_input(git(repository, "rev-parse", "HEAD")), AUTHOR)
    assert counts(publication_engine) == (0, 0, 0)
    assert publisher.publish(publication_input(commit), AUTHOR).version["version_number"] == 1


def test_http_publication_boundary(
    publication_engine: Engine, definition_repo: tuple[Path, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    repository, commit = definition_repo
    monkeypatch.setenv(
        "QE_DATABASE_URL", publication_engine.url.render_as_string(hide_password=False)
    )
    monkeypatch.setenv(
        "QE_PUBLICATION_SOURCES",
        json.dumps(
            {"lumen-demo": {"source_id": "synthetic-definitions", "repository": str(repository)}}
        ),
    )
    app = create_app(AuthSettings(enabled=True, environment="development", issuer=ISSUER))
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    monkeypatch.setattr(app.state.token_verifier.jwks, "fetch_data", lambda: {"keys": [jwk(key)]})

    def headers(role: str, **updates: Any) -> dict[str, str]:
        return {"Authorization": "Bearer " + sign(key, claims(role, **updates))}

    data = publication_input(commit).model_dump(mode="json")
    with TestClient(app, base_url="http://127.0.0.1", client=("127.0.0.1", 50000)) as client:
        assert client.post("/api/v1/plans/publish", json=data).status_code == 401
        for role in ["viewer", "executor"]:
            assert (
                client.post("/api/v1/plans/publish", json=data, headers=headers(role)).status_code
                == 403
            )
        assert (
            client.post(
                "/api/v1/plans/publish",
                json=data,
                headers=headers("ci_ingest", azp="qe-ci", scope="attempts:ingest"),
            ).status_code
            == 403
        )
        response = client.post("/api/v1/plans/publish", json=data, headers=headers("author"))
        assert response.status_code == 201
        version = response.json()
        url = "/api/v1/plans/" + version["plan_version_id"]
        assert client.get(url).status_code == 401
        assert client.get(url, headers=headers("viewer")).json() == version
        assert (
            client.get(
                url,
                headers=headers("viewer", resource_access={"qe-api": {"roles": ["other:viewer"]}}),
            ).status_code
            == 403
        )
        assert (
            client.post("/api/v1/plans/publish", json=data, headers=headers("author")).status_code
            == 200
        )
        invalid = dict(data, git_commit="HEAD")
        assert (
            client.post(
                "/api/v1/plans/publish", json=invalid, headers=headers("author")
            ).status_code
            == 422
        )
        spoofed = dict(data, publisher_subject="admin")
        assert (
            client.post(
                "/api/v1/plans/publish", json=spoofed, headers=headers("author")
            ).status_code
            == 422
        )
        conflict = dict(data, git_commit="0" * 40)
        response = client.post("/api/v1/plans/publish", json=conflict, headers=headers("author"))
        assert response.status_code == 409
        assert response.json()["code"] == "IDEMPOTENCY_CONFLICT"
        assert UUID(response.json()["request_id"])
    assert counts(publication_engine) == (1, 2, 1)


def test_digest_and_receipt_consistency(
    publication_engine: Engine, definition_repo: tuple[Path, str]
) -> None:
    repository, commit = definition_repo
    result = make_publisher(publication_engine, repository).publish(
        publication_input(commit), AUTHOR
    )
    version_id = UUID(result.version["plan_version_id"])
    with Session(publication_engine) as session:
        original = session.get(PlanVersion, version_id)
        assert original is not None
        values = {
            column.name: getattr(original, column.name) for column in PlanVersion.__table__.columns
        }
        project_id = original.project_id
    values.update(
        id=uuid4(),
        version_number=2,
        published_label="smoke v2",
        canonical_digest="sha256:" + "0" * 64,
        input_digest="sha256:" + "1" * 64,
    )
    with pytest.raises(IntegrityError, match="ck_plan_content_digest"):
        with Session(publication_engine) as session, session.begin():
            session.add(PlanVersion(**values))
    with pytest.raises(IntegrityError, match="receipt input mismatch"):
        with Session(publication_engine) as session, session.begin():
            session.add(
                PublicationReceipt(
                    project_id=project_id,
                    submission_id=uuid4(),
                    plan_version_id=version_id,
                    input_digest="sha256:" + "0" * 64,
                    requester_subject=AUTHOR.subject,
                    requester_issuer=AUTHOR.issuer,
                )
            )
    assert counts(publication_engine) == (1, 2, 1)


def test_concurrent_conflicting_keys_fail_cleanly(
    publication_engine: Engine, definition_repo: tuple[Path, str]
) -> None:
    repository, first = definition_repo
    second = second_commit(repository)
    publisher = make_publisher(publication_engine, repository)
    key = uuid4()
    barrier = Barrier(2)

    def publish(commit: str) -> int:
        barrier.wait(timeout=10)
        try:
            publisher.publish(publication_input(commit, submission_id=key), AUTHOR)
            return 201
        except PublicationError as error:
            return error.status

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(publish, [first, second])) == [201, 409]
    assert counts(publication_engine) == (1, 2, 1)


def test_input_fingerprint_preserves_exact_unicode_git_path(
    publication_engine: Engine,
    definition_repo: tuple[Path, str],
) -> None:
    import shutil

    repository, _ = definition_repo
    first_path, second_path = "caf\u00e9", "cafe\u0301"
    for name in [first_path, second_path]:
        shutil.copytree(repository / "examples", repository / name)
    revised = repository / second_path / "TC-SOFT-01.yaml"
    revised.write_text(
        revised.read_text().replace(
            "Lumen notes preserves a saved draft", "Fictional alternate directory scenario"
        )
    )
    git(repository, "add", ".")
    git(repository, "commit", "-m", "Distinct synthetic Unicode definition directories")
    request = publication_input(git(repository, "rev-parse", "HEAD"))
    versions = []
    for name in [first_path, second_path]:
        source = GitSource(
            source_id="synthetic-definitions", repository=repository, definitions_path=name
        )
        publisher = Publisher(
            publication_engine, PublicationSettings(sources={"lumen-demo": source})
        )
        request = publication_input(request.git_commit)
        result = publisher.publish(request, AUTHOR)
        assert result.created
        versions.append(result.version)
    assert versions[0]["input_digest"] != versions[1]["input_digest"]
    assert versions[0]["canonical_digest"] != versions[1]["canonical_digest"]
