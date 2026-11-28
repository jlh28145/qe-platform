from typing import Annotated, Any, Literal
from uuid import UUID

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field

from qe_platform.execution.attempt_contracts import Revision
from qe_platform.execution.coverage import RunCoverage
from qe_platform.execution.reports import RunReport
from qe_platform.gates.policy import GateReason
from qe_platform.plans.contracts import PublisherIdentity


class EvaluateGate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    expected_revision: Revision
    policy_id: str = "default-release"
    policy_version: int = Field(default=1, ge=1, strict=True)


class GateCommon(BaseModel):
    evaluation_id: UUID
    run_id: UUID
    sequence: int
    run_revision: int
    submission_id: UUID
    evaluated_at: AwareDatetime
    actor: PublisherIdentity
    client_id: str
    policy: dict[str, Any]
    policy_digest: str
    input_digest: str
    outcome: Literal["pass", "fail", "needs_review"]
    report: RunReport


class LegacyGateView(GateCommon):
    algorithm: Literal["qe-gate-evaluation-v1"]
    reasons: list[GateReason]


class AffectedPair(BaseModel):
    case_id: str
    run_target_id: UUID | None
    asset_id: str | None
    status: Literal["not_run", "passed", "failed", "blocked", "skipped"]


class CoverageGateReason(GateReason):
    affected_pairs: list[AffectedPair]


class CoverageGateView(GateCommon):
    algorithm: Literal["qe-gate-evaluation-v2"]
    reasons: list[CoverageGateReason]
    report_digest: str
    coverage_digest: str
    coverage: RunCoverage


type GateView = Annotated[LegacyGateView | CoverageGateView, Field(discriminator="algorithm")]


class GateSummary(BaseModel):
    evaluation_id: UUID
    sequence: int
    run_revision: int
    outcome: Literal["pass", "fail", "needs_review"]
    policy_id: str
    policy_version: int
    evaluated_at: AwareDatetime


class GatePage(BaseModel):
    items: list[GateSummary]
    next_after_sequence: int | None
