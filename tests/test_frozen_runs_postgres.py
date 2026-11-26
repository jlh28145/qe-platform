from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Barrier
from typing import Any
from uuid import UUID, uuid4

import pytest
from sqlalchemy import Engine, func, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from test_plan_publication_postgres import (
    AUTHOR,
    author_identity,
    make_publisher,
    publication_input,
)

from qe_platform.contexts.contracts import RegisterTarget
from qe_platform.contexts.persistence import EnvironmentSnapshot, TargetSnapshot
from qe_platform.contexts.service import TargetService
from qe_platform.errors import DomainError
from qe_platform.execution.contracts import CreateRun
from qe_platform.execution.models import Run, RunCase, RunTarget
from qe_platform.execution.service import RunService

pytestmark = pytest.mark.postgres


def prepare(engine: Engine, repository: Path, commit: str) -> tuple[RunService, str, str]:
    publisher = make_publisher(engine, repository)
    published = publisher.publish(publication_input(commit), AUTHOR)
    _, target = TargetService(engine).register(
        "lumen-demo",
        RegisterTarget(
            asset_id="LUMEN-07", label="Fictional beacon 07", target_type="simulated_device"
        ),
        AUTHOR,
    )
    return (
        RunService(engine, publisher.settings),
        published.version["plan_version_id"],
        target["target_id"],
    )


def run_input(
    plan: str,
    target: str | None,
    build: str = "fictional-build-A",
    firmware: str = "fictional-1.0.0",
    **updates: Any,
) -> CreateRun:
    return CreateRun.model_validate(
        {
            "project_id": "lumen-demo",
            "plan_version_id": plan,
            "submission_id": uuid4(),
            "environment": {
                "profile_id": "lumen-lab",
                "values": {
                    "build_id": build,
                    "platform": "simulated-device" if target else "software",
                },
            },
            "targets": []
            if target is None
            else [
                {
                    "target_id": target,
                    "profile_id": "lumen-beacon",
                    "configuration": {
                        "firmware": firmware,
                        "board_revision": "A",
                        "operating_mode": "simulation",
                    },
                }
            ],
            **updates,
        }
    )


def run_counts(engine: Engine) -> tuple[int, ...]:
    with Session(engine) as session:
        return tuple(
            session.scalar(select(func.count()).select_from(model)) or 0
            for model in (Run, EnvironmentSnapshot, TargetSnapshot, RunTarget, RunCase)
        )


def test_two_runs_capture_independent_contexts(
    publication_engine: Engine, definition_repo: tuple[Path, str]
) -> None:
    repository, commit = definition_repo
    service, plan, target = prepare(publication_engine, repository, commit)
    request = run_input(plan, target)
    _, first = service.create(request, AUTHOR)
    _, second = service.create(
        run_input(plan, target, build="fictional-build-B", firmware="fictional-2.0.0"), AUTHOR
    )
    assert first["run_id"] != second["run_id"]
    assert first["plan_version_id"] == second["plan_version_id"] == plan
    assert first["plan_digest"] == second["plan_digest"]
    assert first["environment"]["snapshot_id"] != second["environment"]["snapshot_id"]
    assert (
        first["targets"][0]["context"]["snapshot_id"]
        != second["targets"][0]["context"]["snapshot_id"]
    )
    assert first["environment"]["snapshot"]["values"]["build_id"] == "fictional-build-A"
    assert second["environment"]["snapshot"]["values"]["build_id"] == "fictional-build-B"
    assert first["targets"][0]["context"]["snapshot"]["values"]["firmware"] == "fictional-1.0.0"
    assert second["targets"][0]["context"]["snapshot"]["values"]["firmware"] == "fictional-2.0.0"
    assert {case["status"] for case in first["cases"]} == {"not_run"}
    assert first["environment"]["snapshot"]["profile"]["version"] == 1
    assert first["environment"]["captured_by"] == {
        "subject": AUTHOR.subject,
        "issuer": AUTHOR.issuer,
    }
    with publication_engine.begin() as connection:
        connection.execute(
            text("UPDATE test_targets SET label=:label WHERE id=:id"),
            {"label": "Current registry label changed", "id": UUID(target)},
        )
    (repository / "examples/environment.yaml").write_text("invalid changed working tree")
    repository.rename(repository.with_name("git-now-unavailable"))
    assert service.read(UUID(first["run_id"]), author_identity()) == first
    assert service.read(UUID(second["run_id"]), author_identity()) == second
    assert service.create(request, AUTHOR) == (False, first)
    assert run_counts(publication_engine) == (2, 2, 2, 2, 4)


def test_software_only_and_new_delivery_create_distinct_runs(
    publication_engine: Engine, definition_repo: tuple[Path, str]
) -> None:
    repository, commit = definition_repo
    service, plan, _ = prepare(publication_engine, repository, commit)
    _, first = service.create(run_input(plan, None), AUTHOR)
    _, second = service.create(run_input(plan, None), AUTHOR)
    assert first["targets"] == second["targets"] == []
    assert first["run_id"] != second["run_id"]
    assert first["environment"]["canonical_digest"] == second["environment"]["canonical_digest"]
    assert first["environment"]["snapshot_id"] != second["environment"]["snapshot_id"]
    assert run_counts(publication_engine) == (2, 2, 0, 0, 4)


@pytest.mark.parametrize(
    "change,code",
    [
        ("environment", "CONTEXT_INVALID"),
        ("configuration", "CONTEXT_INVALID"),
        ("profile", "PROFILE_NOT_FOUND"),
        ("target", "TARGET_NOT_FOUND"),
        ("plan", "PLAN_VERSION_NOT_FOUND"),
    ],
)
def test_invalid_creation_rolls_back(
    publication_engine: Engine, definition_repo: tuple[Path, str], change: str, code: str
) -> None:
    repository, commit = definition_repo
    service, plan, target = prepare(publication_engine, repository, commit)
    body = run_input(plan, target).model_dump(mode="json")
    if change == "environment":
        body["environment"]["values"]["platform"] = "unknown"
    elif change == "configuration":
        body["targets"][0]["configuration"]["board_revision"] = "INVALID"
    elif change == "profile":
        body["targets"][0]["profile_id"] = "missing"
    elif change == "target":
        body["targets"][0]["target_id"] = str(uuid4())
    else:
        body["plan_version_id"] = str(uuid4())
    with pytest.raises(DomainError) as error:
        service.create(CreateRun.model_validate(body), AUTHOR)
    assert error.value.code == code
    assert run_counts(publication_engine) == (0, 0, 0, 0, 0)


@pytest.mark.parametrize("same_delivery", [True, False])
def test_concurrent_run_creation(
    publication_engine: Engine, definition_repo: tuple[Path, str], same_delivery: bool
) -> None:
    repository, commit = definition_repo
    service, plan, target = prepare(publication_engine, repository, commit)
    original = run_input(plan, target)
    requests = [original if same_delivery else run_input(plan, target) for _ in range(4)]
    barrier = Barrier(4)

    def create(request: CreateRun) -> tuple[bool, dict[str, Any]]:
        barrier.wait(timeout=10)
        return service.create(request, AUTHOR)

    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(create, requests))
    expected = 1 if same_delivery else 4
    assert sum(created for created, _ in results) == expected
    assert len({run["run_id"] for _, run in results}) == expected
    assert run_counts(publication_engine) == (expected, expected, expected, expected, expected * 2)


def test_conflicting_run_retry(
    publication_engine: Engine, definition_repo: tuple[Path, str]
) -> None:
    repository, commit = definition_repo
    service, plan, target = prepare(publication_engine, repository, commit)
    request = run_input(plan, target)
    _, original = service.create(request, AUTHOR)
    changed = run_input(plan, target, build="different", submission_id=request.submission_id)
    with pytest.raises(DomainError) as error:
        service.create(changed, AUTHOR)
    assert error.value.status == 409
    assert service.read(UUID(original["run_id"]), author_identity()) == original
    assert run_counts(publication_engine) == (1, 1, 1, 1, 2)


@pytest.mark.parametrize(
    "table", ["test_runs", "environment_snapshots", "target_snapshots", "run_cases", "run_targets"]
)
@pytest.mark.parametrize(
    "operation", ["UPDATE {table} SET id=id", "DELETE FROM {table}", "TRUNCATE {table} CASCADE"]
)
def test_run_history_cannot_be_mutated(
    publication_engine: Engine, definition_repo: tuple[Path, str], table: str, operation: str
) -> None:
    repository, commit = definition_repo
    service, plan, target = prepare(publication_engine, repository, commit)
    service.create(run_input(plan, target), AUTHOR)
    with pytest.raises(IntegrityError, match="immutable"), publication_engine.begin() as connection:
        connection.execute(text(operation.format(table=table)))
    assert run_counts(publication_engine) == (1, 1, 1, 1, 2)


def clone_columns(record: Any) -> dict[str, Any]:
    return {column.name: getattr(record, column.name) for column in record.__table__.columns}


@pytest.mark.parametrize("snapshot_type", [EnvironmentSnapshot, TargetSnapshot])
def test_orphan_snapshots_rejected(
    publication_engine: Engine, definition_repo: tuple[Path, str], snapshot_type: Any
) -> None:
    repository, commit = definition_repo
    service, plan, target = prepare(publication_engine, repository, commit)
    service.create(run_input(plan, target), AUTHOR)
    with pytest.raises(IntegrityError, match="unattached"):
        with Session(publication_engine) as session, session.begin():
            existing = session.scalar(select(snapshot_type))
            values = clone_columns(existing)
            values["id"] = uuid4()
            session.add(snapshot_type(**values))
    assert run_counts(publication_engine) == (1, 1, 1, 1, 2)


def test_incomplete_run_membership_cannot_commit(
    publication_engine: Engine, definition_repo: tuple[Path, str]
) -> None:
    repository, commit = definition_repo
    service, plan, _ = prepare(publication_engine, repository, commit)
    _, original = service.create(run_input(plan, None), AUTHOR)
    with pytest.raises(IntegrityError, match="membership incomplete"):
        with Session(publication_engine) as session, session.begin():
            environment = session.get(
                EnvironmentSnapshot, UUID(original["environment"]["snapshot_id"])
            )
            assert environment is not None
            values = clone_columns(environment)
            values["id"] = uuid4()
            session.add(EnvironmentSnapshot(**values))
            session.flush()
            run = session.get(Run, UUID(original["run_id"]))
            assert run is not None
            fields = clone_columns(run)
            fields.update(id=uuid4(), submission_id=uuid4(), environment_snapshot_id=values["id"])
            session.add(Run(**fields))
    assert run_counts(publication_engine) == (1, 1, 0, 0, 2)


def test_registry_retry_conflicts_and_identity_stability(publication_engine: Engine) -> None:
    request = RegisterTarget(
        asset_id="DEMO-07", label="Fictional test rig", target_type="simulation"
    )
    service = TargetService(publication_engine)
    created, first = service.register("lumen-demo", request, AUTHOR)
    assert created
    assert service.register("lumen-demo", request, AUTHOR) == (False, first)
    with pytest.raises(DomainError) as error:
        service.register("lumen-demo", request.model_copy(update={"label": "Different"}), AUTHOR)
    assert error.value.code == "TARGET_ID_CONFLICT"
    with (
        pytest.raises(IntegrityError, match="identity is immutable"),
        publication_engine.begin() as connection,
    ):
        connection.execute(text("UPDATE test_targets SET asset_id='OTHER'"))
    listing = service.list("lumen-demo", AUTHOR, 1, None)
    assert listing["items"] == [first]
    assert listing["next_after"] is None


def test_multiple_targets_reordered_replay_and_pagination(
    publication_engine: Engine, definition_repo: tuple[Path, str]
) -> None:
    repository, commit = definition_repo
    service, plan, first_target = prepare(publication_engine, repository, commit)
    registry = TargetService(publication_engine)
    _, other = registry.register(
        "lumen-demo",
        RegisterTarget(
            asset_id="LUMEN-08", label="Fictional beacon 08", target_type="simulated_device"
        ),
        AUTHOR,
    )
    body = run_input(plan, first_target).model_dump(mode="json")
    body["targets"].append(dict(body["targets"][0], target_id=other["target_id"]))
    request = CreateRun.model_validate(body)
    _, original = service.create(request, AUTHOR)
    body["targets"].reverse()
    assert service.create(CreateRun.model_validate(body), AUTHOR) == (False, original)
    assert len(original["targets"]) == 2
    page = registry.list("lumen-demo", AUTHOR, 1, None)
    next_page = registry.list("lumen-demo", AUTHOR, 1, UUID(page["next_after"]))
    assert {page["items"][0]["target_id"], next_page["items"][0]["target_id"]} == {
        first_target,
        other["target_id"],
    }
    assert next_page["next_after"] is None


def test_cross_project_target_and_plan_references_rejected(
    publication_engine: Engine, definition_repo: tuple[Path, str]
) -> None:
    from qe_platform.db import Project
    from qe_platform.identity.policy import Principal

    repository, commit = definition_repo
    service, plan, _ = prepare(publication_engine, repository, commit)
    with Session(publication_engine) as session, session.begin():
        session.add(Project(slug="other-project", name="Independent synthetic project"))
    other_author = Principal(
        "other-author", "other-project", "human", frozenset({"author"}), issuer=AUTHOR.issuer
    )
    _, target = TargetService(publication_engine).register(
        "other-project",
        RegisterTarget(
            asset_id="OTHER-07", label="Other fictional project unit", target_type="simulation"
        ),
        other_author,
    )
    with pytest.raises(DomainError) as error:
        service.create(run_input(plan, target["target_id"]), AUTHOR)
    assert error.value.code == "TARGET_NOT_FOUND"
    with pytest.raises(DomainError) as error:
        service.create(run_input(plan, None, project_id="other-project"), other_author)
    assert error.value.code == "PLAN_VERSION_NOT_FOUND"
    assert run_counts(publication_engine) == (0, 0, 0, 0, 0)


def test_late_target_cannot_be_added_to_existing_run(
    publication_engine: Engine, definition_repo: tuple[Path, str]
) -> None:
    repository, commit = definition_repo
    service, plan, target = prepare(publication_engine, repository, commit)
    _, software = service.create(run_input(plan, None), AUTHOR)
    service.create(run_input(plan, target), AUTHOR)
    with pytest.raises(IntegrityError, match="membership incomplete"):
        with Session(publication_engine) as session, session.begin():
            existing = session.scalar(select(TargetSnapshot))
            assert existing is not None
            values = clone_columns(existing)
            values["id"] = uuid4()
            session.add(TargetSnapshot(**values))
            session.flush()
            session.add(
                RunTarget(
                    run_id=UUID(software["run_id"]),
                    project_id=existing.project_id,
                    target_id=existing.target_id,
                    target_snapshot_id=values["id"],
                )
            )
    assert run_counts(publication_engine) == (2, 2, 1, 1, 4)


def test_context_provenance_cannot_switch_pinned_commit(
    publication_engine: Engine, definition_repo: tuple[Path, str]
) -> None:
    import copy

    from qe_platform.contexts.canonical import context_bytes, digest

    repository, commit = definition_repo
    service, plan, _ = prepare(publication_engine, repository, commit)
    _, original = service.create(run_input(plan, None), AUTHOR)
    with pytest.raises(IntegrityError, match="provenance mismatch"):
        with Session(publication_engine) as session, session.begin():
            environment = session.get(
                EnvironmentSnapshot, UUID(original["environment"]["snapshot_id"])
            )
            assert environment is not None
            values = clone_columns(environment)
            payload = copy.deepcopy(values["snapshot_payload"])
            payload["source"]["commit"] = "0" * 40
            content = context_bytes(payload)
            values.update(
                id=uuid4(),
                source_commit="0" * 40,
                snapshot_payload=payload,
                canonical_content=content,
                canonical_digest=digest(content),
            )
            session.add(EnvironmentSnapshot(**values))
            session.flush()
            baseline = session.get(Run, UUID(original["run_id"]))
            assert baseline is not None
            fields = clone_columns(baseline)
            fields.update(id=uuid4(), submission_id=uuid4(), environment_snapshot_id=values["id"])
            session.add(Run(**fields))
            session.flush()
            session.add_all(
                [
                    RunCase(
                        run_id=fields["id"], plan_version_id=UUID(plan), case_id=case["case_id"]
                    )
                    for case in original["cases"]
                ]
            )
    assert run_counts(publication_engine) == (1, 1, 0, 0, 2)


def test_context_profile_metadata_rejects_credentials(
    publication_engine: Engine, definition_repo: tuple[Path, str]
) -> None:
    from conftest import git

    repository, _ = definition_repo
    path = repository / "examples/environment.yaml"
    path.write_text(
        path.read_text().replace(
            "  type: object", "  type: object\n  default: {password: synthetic-private-value}"
        )
    )
    git(repository, "add", ".")
    git(repository, "commit", "-m", "Unsafe synthetic profile metadata negative test")
    service, plan, _ = prepare(publication_engine, repository, git(repository, "rev-parse", "HEAD"))
    with pytest.raises(DomainError) as error:
        service.create(run_input(plan, None), AUTHOR)
    assert error.value.code == "PROFILE_UNSAFE"
    assert "synthetic-private-value" not in str(error.value)
    assert run_counts(publication_engine) == (0, 0, 0, 0, 0)


def test_digest_tampering_and_snapshot_reuse_rejected(
    publication_engine: Engine, definition_repo: tuple[Path, str]
) -> None:
    repository, commit = definition_repo
    service, plan, _ = prepare(publication_engine, repository, commit)
    _, original = service.create(run_input(plan, None), AUTHOR)
    with pytest.raises(IntegrityError, match="ck_context_digest"):
        with Session(publication_engine) as session, session.begin():
            environment = session.get(
                EnvironmentSnapshot, UUID(original["environment"]["snapshot_id"])
            )
            assert environment is not None
            values = clone_columns(environment)
            values.update(id=uuid4(), canonical_digest="sha256:" + "0" * 64)
            session.add(EnvironmentSnapshot(**values))
    with pytest.raises(IntegrityError, match="uq_run_environment"):
        with Session(publication_engine) as session, session.begin():
            baseline = session.get(Run, UUID(original["run_id"]))
            assert baseline is not None
            fields = clone_columns(baseline)
            fields.update(id=uuid4(), submission_id=uuid4())
            session.add(Run(**fields))
    assert run_counts(publication_engine) == (1, 1, 0, 0, 2)


def test_cases_cannot_reference_another_published_plan(
    publication_engine: Engine, definition_repo: tuple[Path, str]
) -> None:
    from conftest import git

    repository, commit = definition_repo
    service, plan, _ = prepare(publication_engine, repository, commit)
    _, original = service.create(run_input(plan, None), AUTHOR)
    for name in ["smoke.yaml", "TC-SOFT-01.yaml"]:
        path = repository / "examples" / name
        path.write_text(path.read_text().replace("TC-SOFT-01", "TC-EXTRA"))
    git(repository, "add", ".")
    git(repository, "commit", "-m", "Add independent synthetic membership test case")
    other = make_publisher(publication_engine, repository).publish(
        publication_input(git(repository, "rev-parse", "HEAD")), AUTHOR
    )
    with pytest.raises(IntegrityError, match="foreign key"):
        with Session(publication_engine) as session, session.begin():
            session.add(
                RunCase(
                    run_id=UUID(original["run_id"]),
                    plan_version_id=UUID(other.version["plan_version_id"]),
                    case_id="TC-EXTRA",
                )
            )
    with pytest.raises(IntegrityError, match="foreign key"):
        with Session(publication_engine) as session, session.begin():
            session.add(
                RunCase(
                    run_id=UUID(original["run_id"]), plan_version_id=UUID(plan), case_id="TC-EXTRA"
                )
            )
    assert run_counts(publication_engine) == (1, 1, 0, 0, 2)


def test_profile_changes_require_version_bump(
    publication_engine: Engine, definition_repo: tuple[Path, str]
) -> None:
    import yaml
    from conftest import git

    repository, commit = definition_repo
    service, plan, _ = prepare(publication_engine, repository, commit)
    _, first = service.create(run_input(plan, None), AUTHOR)
    path = repository / "examples/environment.yaml"
    profile = yaml.safe_load(path.read_text())
    profile["environment_schema"]["properties"]["scenario"] = {"type": "string"}
    path.write_text(yaml.safe_dump(profile))
    git(repository, "add", ".")
    git(repository, "commit", "-m", "Revise fictional profile without version bump")
    publisher = make_publisher(publication_engine, repository)
    second = publisher.publish(publication_input(git(repository, "rev-parse", "HEAD")), AUTHOR)
    with pytest.raises(DomainError) as error:
        service.create(run_input(second.version["plan_version_id"], None), AUTHOR)
    assert error.value.code == "PROFILE_VERSION_CONFLICT"
    assert run_counts(publication_engine) == (1, 1, 0, 0, 2)
    profile["version"] = 2
    path.write_text(yaml.safe_dump(profile))
    git(repository, "add", ".")
    git(repository, "commit", "-m", "Version the revised fictional profile")
    third = publisher.publish(publication_input(git(repository, "rev-parse", "HEAD")), AUTHOR)
    _, revised = service.create(run_input(third.version["plan_version_id"], None), AUTHOR)
    assert revised["environment"]["snapshot"]["profile"]["version"] == 2
    assert first["environment"]["snapshot"]["profile"]["version"] == 1
    assert service.read(UUID(first["run_id"]), author_identity()) == first


def test_database_rejects_profile_version_drift(
    publication_engine: Engine, definition_repo: tuple[Path, str]
) -> None:
    import copy

    from qe_platform.contexts.canonical import context_bytes, digest

    repository, commit = definition_repo
    service, plan, _ = prepare(publication_engine, repository, commit)
    service.create(run_input(plan, None), AUTHOR)
    with pytest.raises(IntegrityError, match="profile version is immutable"):
        with Session(publication_engine) as session, session.begin():
            original = session.scalar(select(EnvironmentSnapshot))
            assert original is not None
            values = clone_columns(original)
            payload = copy.deepcopy(values["snapshot_payload"])
            payload["profile"]["example"]["build_id"] = "fictional-changed-profile"
            profile_content = context_bytes(payload["profile"])
            payload["profile_digest"] = digest(profile_content)
            content = context_bytes(payload)
            values.update(
                id=uuid4(),
                profile_content=profile_content,
                snapshot_payload=payload,
                canonical_content=content,
                canonical_digest=digest(content),
            )
            session.add(EnvironmentSnapshot(**values))


def test_run_migration_rollback_preserves_published_plans(
    publication_engine: Engine, definition_repo: tuple[Path, str]
) -> None:
    from alembic.config import Config

    from alembic import command

    repository, commit = definition_repo
    publisher = make_publisher(publication_engine, repository)
    service, plan, target = prepare(publication_engine, repository, commit)
    before = publisher.read_version(UUID(plan), author_identity())
    service.create(run_input(plan, target), AUTHOR)
    with publication_engine.begin() as connection:
        config = Config("alembic.ini")
        config.attributes["connection"] = connection
        command.downgrade(config, "0002")
    assert publisher.read_version(UUID(plan), author_identity()) == before
    with publication_engine.begin() as connection:
        config.attributes["connection"] = connection
        command.upgrade(config, "head")
        command.check(config)
    assert publisher.read_version(UUID(plan), author_identity()) == before
    assert run_counts(publication_engine) == (0, 0, 0, 0, 0)


def test_context_reads_preserve_json_number_types(
    publication_engine: Engine, definition_repo: tuple[Path, str]
) -> None:
    import math

    import yaml
    from conftest import git

    from qe_platform.contexts.canonical import context_bytes, digest

    repository, _ = definition_repo
    path = repository / "examples/environment.yaml"
    profile = yaml.safe_load(path.read_text())
    profile["environment_schema"]["properties"]["calibration"] = {
        "type": "object",
        "properties": {"zero": {"type": "number"}, "large": {"type": "number"}},
    }
    path.write_text(yaml.safe_dump(profile))
    git(repository, "add", ".")
    git(repository, "commit", "-m", "Synthetic numeric configuration precision regression")
    service, plan, _ = prepare(publication_engine, repository, git(repository, "rev-parse", "HEAD"))
    body = run_input(plan, None).model_dump(mode="json")
    body["environment"]["values"]["calibration"] = {"zero": -0.0, "large": 1e20}
    _, created = service.create(CreateRun.model_validate(body), AUTHOR)
    restored = service.read(UUID(created["run_id"]), author_identity())
    values = restored["environment"]["snapshot"]["values"]["calibration"]
    assert math.copysign(1.0, values["zero"]) == -1.0
    assert isinstance(values["large"], float)
    assert (
        digest(context_bytes(restored["environment"]["snapshot"]))
        == restored["environment"]["canonical_digest"]
    )
