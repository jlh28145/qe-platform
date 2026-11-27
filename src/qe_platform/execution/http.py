from collections.abc import Callable, Iterator
from typing import Annotated, Any, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Header, Query, Response
from sqlalchemy import Engine, create_engine
from sqlalchemy.exc import SQLAlchemyError

from qe_platform.contexts.contracts import RegisterTarget, TargetList, TargetView
from qe_platform.contexts.service import TargetService
from qe_platform.db import Settings
from qe_platform.errors import DomainError
from qe_platform.execution.attempt_contracts import (
    AttemptPage,
    AttemptView,
    CloseRun,
    ClosureView,
    SubmitAttempt,
)
from qe_platform.execution.attempt_service import AttemptService
from qe_platform.execution.browse import RunBrowser, RunFilters
from qe_platform.execution.comparison import ComparisonService, RunComparison
from qe_platform.execution.comparison_exports import comparison_json, comparison_markdown
from qe_platform.execution.contracts import (
    CreateRun,
    PlanChoicePage,
    RunPage,
    RunProfiles,
    RunView,
)
from qe_platform.execution.coverage import CoverageService, RunCoverage
from qe_platform.execution.reports import ReportService, RunReport, report_json, report_markdown
from qe_platform.execution.service import RunService
from qe_platform.http_errors import SafeValidationRoute
from qe_platform.identity.tokens import VerifiedIdentity
from qe_platform.plans.contracts import ProjectSlug, PublicationSettings


def runs_router(authenticate: Callable[..., VerifiedIdentity]) -> APIRouter:
    router = APIRouter(
        prefix="/api/v1", tags=["runs and contexts"], route_class=SafeValidationRoute
    )
    sources = PublicationSettings()

    def engine_dependency() -> Iterator[Engine]:
        engine = create_engine(
            Settings().database_url,
            connect_args={"connect_timeout": 3},
            isolation_level="READ COMMITTED",
        )
        try:
            yield engine
        except SQLAlchemyError as exc:
            raise DomainError(
                503, "CONTEXT_STORE_UNAVAILABLE", "Context store could not complete request"
            ) from exc
        finally:
            engine.dispose()

    @router.get("/run-comparison", response_model=RunComparison)
    def compare_runs(
        left_run_id: UUID,
        right_run_id: UUID,
        response: Response,
        identity: Annotated[VerifiedIdentity, Depends(authenticate)],
        engine: Annotated[Engine, Depends(engine_dependency)],
        left_revision: Annotated[int | None, Query(ge=0, le=2147483647)] = None,
        right_revision: Annotated[int | None, Query(ge=0, le=2147483647)] = None,
    ) -> dict[str, Any]:
        response.headers["Cache-Control"] = "no-store"
        return ComparisonService(engine).compare(
            left_run_id, right_run_id, identity, left_revision, right_revision
        )

    @router.get("/run-comparison/report")
    def export_comparison(
        left_run_id: UUID,
        right_run_id: UUID,
        identity: Annotated[VerifiedIdentity, Depends(authenticate)],
        engine: Annotated[Engine, Depends(engine_dependency)],
        left_revision: Annotated[int | None, Query(ge=0, le=2147483647)] = None,
        right_revision: Annotated[int | None, Query(ge=0, le=2147483647)] = None,
        format: Literal["json", "markdown"] = "json",
    ) -> Response:
        data = ComparisonService(engine).compare(
            left_run_id, right_run_id, identity, left_revision, right_revision
        )
        extension = "json" if format == "json" else "md"
        filename = (
            f"qe-comparison-{left_run_id}-r{data['left']['run']['revision']}-"
            f"{right_run_id}-r{data['right']['run']['revision']}.{extension}"
        )
        return Response(
            comparison_json(data) if format == "json" else comparison_markdown(data),
            media_type="application/json" if format == "json" else "text/markdown",
            headers={
                "Cache-Control": "no-store",
                "X-Content-Type-Options": "nosniff",
                "Content-Disposition": f'attachment; filename="{filename}"',
            },
        )

    @router.get("/runs/{run_id}/coverage", response_model=RunCoverage)
    def target_coverage(
        run_id: UUID,
        response: Response,
        identity: Annotated[VerifiedIdentity, Depends(authenticate)],
        engine: Annotated[Engine, Depends(engine_dependency)],
        revision: Annotated[int | None, Query(ge=0, le=2147483647)] = None,
    ) -> dict[str, Any]:
        response.headers["Cache-Control"] = "no-store"
        return CoverageService(engine).read(run_id, identity, revision)

    @router.post(
        "/projects/{project}/targets",
        status_code=201,
        response_model=TargetView,
        responses={
            200: {"description": "Existing target registration"},
            409: {"description": "Asset ID conflict"},
        },
    )
    def register(
        project: ProjectSlug,
        request: RegisterTarget,
        response: Response,
        identity: Annotated[VerifiedIdentity, Depends(authenticate)],
        engine: Annotated[Engine, Depends(engine_dependency)],
    ) -> dict[str, Any]:
        principal = identity.for_project(project)
        if principal is None:
            raise DomainError(403, "PERMISSION_DENIED", "Project access denied")
        created, target = TargetService(engine).register(project, request, principal)
        response.status_code = 201 if created else 200
        return target

    @router.get("/projects/{project}/targets", response_model=TargetList)
    def targets(
        project: ProjectSlug,
        identity: Annotated[VerifiedIdentity, Depends(authenticate)],
        engine: Annotated[Engine, Depends(engine_dependency)],
        limit: Annotated[int, Query(ge=1, le=100)] = 50,
        after: UUID | None = None,
    ) -> dict[str, Any]:
        principal = identity.for_project(project)
        if principal is None:
            raise DomainError(403, "PERMISSION_DENIED", "Project access denied")
        return TargetService(engine).list(project, principal, limit, after)

    @router.get("/projects/{project}/runs", response_model=RunPage)
    def browse_runs(
        project: ProjectSlug,
        response: Response,
        identity: Annotated[VerifiedIdentity, Depends(authenticate)],
        engine: Annotated[Engine, Depends(engine_dependency)],
        limit: Annotated[int, Query(ge=1, le=100)] = 25,
        after: UUID | None = None,
        status: Literal["created", "in_progress", "completed", "cancelled"] | None = None,
        plan_version_id: UUID | None = None,
        build_id: Annotated[
            str | None, Query(min_length=1, max_length=200, pattern=r"^[^\x00]*$")
        ] = None,
        target_asset_id: Annotated[
            str | None, Query(min_length=1, max_length=80, pattern=r"^[^\x00]*$")
        ] = None,
        firmware: Annotated[
            str | None, Query(min_length=1, max_length=200, pattern=r"^[^\x00]*$")
        ] = None,
    ) -> dict[str, Any]:
        response.headers["Cache-Control"] = "no-store"
        return RunBrowser(engine, sources).runs(
            project,
            identity,
            limit,
            after,
            RunFilters(
                status=status,
                plan_version_id=plan_version_id,
                build_id=build_id,
                target_asset_id=target_asset_id,
                firmware=firmware,
            ),
        )

    @router.get("/projects/{project}/plans", response_model=PlanChoicePage)
    def browse_plans(
        project: ProjectSlug,
        identity: Annotated[VerifiedIdentity, Depends(authenticate)],
        engine: Annotated[Engine, Depends(engine_dependency)],
        limit: Annotated[int, Query(ge=1, le=100)] = 25,
        after: UUID | None = None,
    ) -> dict[str, Any]:
        return RunBrowser(engine, sources).plans(project, identity, limit, after)

    @router.get("/plans/{plan_id}/profiles", response_model=RunProfiles)
    def creation_profiles(
        plan_id: UUID,
        identity: Annotated[VerifiedIdentity, Depends(authenticate)],
        engine: Annotated[Engine, Depends(engine_dependency)],
    ) -> dict[str, Any]:
        return RunBrowser(engine, sources).profiles(plan_id, identity)

    @router.post(
        "/runs",
        status_code=201,
        response_model=RunView,
        responses={
            200: {"description": "Existing run creation replayed"},
            409: {"description": "Run submission conflict"},
        },
    )
    def create(
        request: CreateRun,
        response: Response,
        identity: Annotated[VerifiedIdentity, Depends(authenticate)],
        engine: Annotated[Engine, Depends(engine_dependency)],
    ) -> dict[str, Any]:
        principal = identity.for_project(request.project_id)
        if principal is None:
            raise DomainError(403, "PERMISSION_DENIED", "Project access denied")
        created, run = RunService(engine, sources).create(request, principal)
        response.status_code = 201 if created else 200
        return run

    @router.get("/runs/{run_id}", response_model=RunView)
    def read(
        run_id: UUID,
        identity: Annotated[VerifiedIdentity, Depends(authenticate)],
        engine: Annotated[Engine, Depends(engine_dependency)],
    ) -> dict[str, Any]:
        return RunService(engine, sources).read(run_id, identity)

    @router.get("/runs/{run_id}/summary", response_model=RunReport)
    def summary(
        run_id: UUID,
        response: Response,
        identity: Annotated[VerifiedIdentity, Depends(authenticate)],
        engine: Annotated[Engine, Depends(engine_dependency)],
        revision: Annotated[int | None, Query(ge=0, le=2147483647)] = None,
    ) -> dict[str, Any]:
        response.headers["Cache-Control"] = "no-store"
        return ReportService(engine).summary(run_id, identity, revision)

    @router.get("/runs/{run_id}/report", response_class=Response)
    def export_report(
        run_id: UUID,
        identity: Annotated[VerifiedIdentity, Depends(authenticate)],
        engine: Annotated[Engine, Depends(engine_dependency)],
        revision: Annotated[int | None, Query(ge=0, le=2147483647)] = None,
        format: Literal["json", "markdown"] = "json",
    ) -> Response:
        report = ReportService(engine).summary(run_id, identity, revision)
        extension = "json" if format == "json" else "md"
        filename = f"qe-run-{run_id}-r{report['run']['revision']}.{extension}"
        return Response(
            report_json(report) if format == "json" else report_markdown(report),
            media_type="application/json" if format == "json" else "text/markdown",
            headers={
                "Cache-Control": "no-store",
                "X-Content-Type-Options": "nosniff",
                "Content-Security-Policy": "default-src 'none'; frame-ancestors 'none'",
                "Content-Disposition": f'attachment; filename="{filename}"',
            },
        )

    @router.post(
        "/runs/{run_id}/attempts",
        status_code=201,
        response_model=AttemptView,
        responses={
            200: {"description": "Original attempt receipt replayed"},
            409: {"description": "Stale run, closed run or conflicting submission"},
        },
    )
    def submit_attempt(
        run_id: UUID,
        request: SubmitAttempt,
        response: Response,
        identity: Annotated[VerifiedIdentity, Depends(authenticate)],
        engine: Annotated[Engine, Depends(engine_dependency)],
        key: Annotated[UUID, Header(alias="Idempotency-Key")],
    ) -> dict[str, Any]:
        created, receipt = AttemptService(engine).submit(run_id, key, request, identity)
        response.status_code = 201 if created else 200
        return receipt

    @router.get("/runs/{run_id}/attempts", response_model=AttemptPage)
    def attempt_history(
        run_id: UUID,
        identity: Annotated[VerifiedIdentity, Depends(authenticate)],
        engine: Annotated[Engine, Depends(engine_dependency)],
        after_revision: Annotated[int, Query(ge=0)] = 0,
        limit: Annotated[int, Query(ge=1, le=100)] = 50,
    ) -> dict[str, Any]:
        return AttemptService(engine).history(run_id, identity, after_revision, limit)

    @router.post(
        "/runs/{run_id}/complete",
        status_code=201,
        response_model=ClosureView,
        responses={200: {"description": "Original completion receipt replayed"}},
    )
    def complete(
        run_id: UUID,
        request: CloseRun,
        response: Response,
        identity: Annotated[VerifiedIdentity, Depends(authenticate)],
        engine: Annotated[Engine, Depends(engine_dependency)],
        key: Annotated[UUID, Header(alias="Idempotency-Key")],
    ) -> dict[str, Any]:
        created, receipt = AttemptService(engine).close(run_id, key, "completed", request, identity)
        response.status_code = 201 if created else 200
        return receipt

    @router.post(
        "/runs/{run_id}/cancel",
        status_code=201,
        response_model=ClosureView,
        responses={200: {"description": "Original cancellation receipt replayed"}},
    )
    def cancel(
        run_id: UUID,
        request: CloseRun,
        response: Response,
        identity: Annotated[VerifiedIdentity, Depends(authenticate)],
        engine: Annotated[Engine, Depends(engine_dependency)],
        key: Annotated[UUID, Header(alias="Idempotency-Key")],
    ) -> dict[str, Any]:
        created, receipt = AttemptService(engine).close(run_id, key, "cancelled", request, identity)
        response.status_code = 201 if created else 200
        return receipt

    return router
